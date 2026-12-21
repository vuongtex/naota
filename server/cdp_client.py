"""Small Chrome DevTools Protocol layer behind the Browser page (browser_panel.py).

Playwright is left out deliberately. The page uses only a handful of CDP commands (tabs,
screencast, input, cookies), Naota does not depend on the Python Playwright package, and the
Playwright MCP the AI drives is supposed to be a separate browser
(docs/dev/2026-12-trinh-duyet-tren-naota-spec.txt, D1 and D6).

Two ways into Chromium:
- PipeTransport (Linux, macOS), launched with `--remote-debugging-pipe`. Commands are written to
  fd 3 and replies read from fd 4, each message being JSON text ended by a NUL byte. No network
  port is opened, so no other local process can attach and lift the profile's cookies.
- WebSocketTransport (Windows, where a child cannot inherit fd 3 and 4), launched with
  `--remote-debugging-port=0` on 127.0.0.1; the port is read from DevToolsActivePort in the
  profile folder.

One CdpConnection carries all tabs in "flat" mode, each tab's messages tagged with a sessionId.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
from collections.abc import Awaitable, Callable

# Largest message accepted. A 2x phone screencast frame is a few hundred KB of base64; dumping
# every cookie of a busy profile can reach a few MB.
MAX_MESSAGE = 64 << 20
DEFAULT_TIMEOUT: float = 20.0

_GONE = 'connection closed'


class CdpError(Exception):
    """Raised when a CDP command fails: an error reply, a timeout, or a dropped connection."""

    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code: int = code


def _noop(*_unused) -> None:
    """Default callback, replaced once a CdpConnection takes over the transport."""


class _NulFramedReader(asyncio.Protocol):
    """Splits the reply pipe's byte stream into messages at each NUL byte."""

    def __init__(self, deliver: Callable[[bytes], None], hang_up: Callable[[], None]) -> None:
        self._partial = bytearray()
        self._deliver = deliver
        self._hang_up = hang_up

    def data_received(self, chunk: bytes) -> None:
        if b'\0' in chunk:
            *complete, tail = (bytes(self._partial) + chunk).split(b'\0')
            self._partial = bytearray(tail)
            for message in filter(None, complete):
                self._deliver(message)
        else:
            # Still inside one message: keep collecting.
            self._partial += chunk
        if len(self._partial) > MAX_MESSAGE:
            # A peer this far past a terminator is broken, not sending a big frame; discard.
            self._partial = bytearray()

    def connection_lost(self, exc: Exception | None) -> None:
        self._hang_up()


class PipeTransport:
    """Talks to a Chromium started with --remote-debugging-pipe over two OS pipes."""

    def __init__(self, read_fd: int, write_fd: int) -> None:
        self._pipe_fds = (read_fd, write_fd)
        self._cmd_pipe = None
        self._reply_pipe = None
        self.on_message: Callable[[bytes], None] = _noop
        self.on_close: Callable[[], None] = _noop

    def _protocol(self) -> _NulFramedReader:
        # Resolved per call, since the connection sets the callbacks after this object exists.
        return _NulFramedReader(lambda raw: self.on_message(raw), lambda: self.on_close())

    async def start(self) -> None:
        fd_in, fd_out = self._pipe_fds
        inbound = os.fdopen(fd_in, 'rb', buffering=0)
        outbound = os.fdopen(fd_out, 'wb', buffering=0)
        event_loop = asyncio.get_running_loop()
        self._reply_pipe, _ = await event_loop.connect_read_pipe(self._protocol, inbound)
        self._cmd_pipe, _ = await event_loop.connect_write_pipe(asyncio.Protocol, outbound)

    async def send(self, payload: str) -> None:
        pipe = self._cmd_pipe
        if pipe is None or pipe.is_closing():
            raise CdpError(_GONE)
        pipe.write(payload.encode('utf-8') + b'\0')

    async def close(self) -> None:
        # Either end may already be shut by the child, so errors here are ignored.
        for end in (self._cmd_pipe, self._reply_pipe):
            if end is not None:
                with contextlib.suppress(Exception):
                    end.close()


class WebSocketTransport:
    """Talks to a Chromium started with --remote-debugging-port=0, as done on Windows."""

    def __init__(self, url: str) -> None:
        self._ws_url = url
        self._socket_conn = None
        self._pump: asyncio.Task | None = None
        self.on_message: Callable[[bytes], None] = _noop
        self.on_close: Callable[[], None] = _noop

    async def start(self) -> None:
        import websockets

        options = {'max_size': MAX_MESSAGE, 'ping_interval': None, 'open_timeout': 10}
        self._socket_conn = await websockets.connect(self._ws_url, **options)
        self._pump = asyncio.create_task(self._pump_messages())

    async def _pump_messages(self) -> None:
        # However the socket stops, it means the browser is gone; on_close fires either way.
        try:
            with contextlib.suppress(Exception):
                async for incoming in self._socket_conn:
                    raw = incoming.encode('utf-8') if isinstance(incoming, str) else incoming
                    self.on_message(raw)
        finally:
            self.on_close()

    async def send(self, payload: str) -> None:
        sock = self._socket_conn
        if sock is None:
            raise CdpError(_GONE)
        try:
            await sock.send(payload)
        except Exception as exc:  # noqa: BLE001
            raise CdpError(f'{_GONE}: {type(exc).__name__}') from exc

    async def close(self) -> None:
        sock = self._socket_conn
        if sock is not None:
            with contextlib.suppress(Exception):
                await sock.close()
        if self._pump is not None:
            self._pump.cancel()


EventHandler = Callable[[str, dict, str], Awaitable[None] | None]


def _log(text: str) -> None:
    print(f'[browser] {text}', file=sys.stderr)


class CdpConnection:
    """Matches each reply to its command by id and passes every event to a single callback.

    `on_event(method, params, session_id)` gets events in arrival order. If it returns a
    coroutine, it is scheduled as a task of its own, so a slow handler never blocks reading."""

    def __init__(self, transport, on_event: EventHandler | None = None) -> None:
        self._transport = transport
        self._next_id = 0
        self._waiting: dict = {}
        self._event_cb = on_event
        self._running: set = set()
        self.closed = asyncio.Event()
        transport.on_message = self._on_frame
        transport.on_close = self._on_hang_up

    async def start(self) -> None:
        await self._transport.start()

    def _on_frame(self, raw: bytes) -> None:
        try:
            frame = json.loads(raw)
        except ValueError:
            return  # unparseable, nothing to route
        if frame.get('id') is not None:
            future = self._waiting.pop(frame.get('id'), None)
            if future is not None and not future.done():
                future.set_result(frame)
        elif frame.get('method') and self._event_cb is not None:
            params = frame.get('params') or {}
            self._dispatch(frame.get('method'), params, frame.get('sessionId') or '')

    def _dispatch(self, method: str, params: dict, session_id: str) -> None:
        result = None
        try:
            result = self._event_cb(method, params, session_id)
        except Exception as exc:  # noqa: BLE001 - one faulty event must not halt the reader
            _log(f'event {method} failed: {type(exc).__name__}: {exc}')
        if asyncio.iscoroutine(result):
            job = asyncio.ensure_future(result)
            self._running.add(job)
            job.add_done_callback(self._handler_finished)

    def _handler_finished(self, job: asyncio.Task) -> None:
        self._running.discard(job)
        error = None if job.cancelled() else job.exception()
        # CdpError from a handler just means the tab closed in the meantime.
        if error is not None and not isinstance(error, CdpError):
            _log(f'event handler failed: {type(error).__name__}: {error}')

    def _on_hang_up(self) -> None:
        if not self.closed.is_set():
            self._reject_waiting()

    def _reject_waiting(self) -> None:
        """Mark the connection closed and fail every command still waiting for its reply."""
        self.closed.set()
        orphans = list(self._waiting.values())
        self._waiting = {}
        for future in orphans:
            if not future.done():
                future.set_exception(CdpError(_GONE))

    async def call(
        self,
        method: str,
        params: dict | None = None,
        session: str = '',
        timeout: float = DEFAULT_TIMEOUT,
    ) -> dict:
        if self.closed.is_set():
            raise CdpError(_GONE)
        self._next_id += 1
        request_id = self._next_id
        tag = {'sessionId': session} if session else {}
        request = {'id': request_id, 'method': method, 'params': params or {}, **tag}
        future = asyncio.get_running_loop().create_future()
        self._waiting[request_id] = future
        try:
            await self._transport.send(json.dumps(request, ensure_ascii=False))
            answer = await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError as exc:
            raise CdpError(f'{method}: no answer in {timeout:g}s') from exc
        finally:
            self._waiting.pop(request_id, None)
        error = answer.get('error')
        if error:
            reason = error.get('message') or error
            raise CdpError(f'{method}: {reason}', int(error.get('code') or 0))
        return answer.get('result') or {}

    async def call_quiet(
        self,
        method: str,
        params: dict | None = None,
        session: str = '',
        timeout: float = DEFAULT_TIMEOUT,
    ) -> dict | None:
        """Like call(), but None on failure; for commands that fail only once the tab is gone."""
        outcome = None
        with contextlib.suppress(CdpError):
            outcome = await self.call(method, params, session, timeout)
        return outcome

    async def close(self) -> None:
        await self._transport.close()
        self._on_hang_up()
        for job in list(self._running):
            job.cancel()


# Run by a fresh interpreter between the fork and Chromium. It first copies both pipe ends to fd
# numbers of 10 or above, so moving one onto fd 3 or 4 cannot overwrite the other, closes the
# originals, then replaces itself with the browser.
_FD_SHIM = '\n'.join(
    [
        'import fcntl, os, sys',
        'src_in, src_out = int(sys.argv[1]), int(sys.argv[2])',
        'hi_in = fcntl.fcntl(src_in, fcntl.F_DUPFD, 10)',
        'hi_out = fcntl.fcntl(src_out, fcntl.F_DUPFD, 10)',
        'os.dup2(hi_in, 3)',
        'os.dup2(hi_out, 4)',
        'for spare in {src_in, src_out, hi_in, hi_out} - {3, 4}:',
        '    os.close(spare)',
        'os.execv(sys.argv[3], sys.argv[3:])',
        '',
    ]
)


def pipe_launch_args(executable: str, flags: list) -> tuple[list, int, int, int, int]:
    """argv plus the four pipe ends for a --remote-debugging-pipe launch, with no preexec_fn.

    Chromium wants its pipes on fd 3 and fd 4 exactly. Without preexec_fn, which is unsafe in a
    threaded server, Python cannot pick fd numbers in the child, so a tiny Python shim arranges
    them and then execs Chromium; the browser keeps the shim's pid and inherits nothing more. A
    shell one-liner will not do: dash, /bin/sh on Debian and Ubuntu, rejects fd numbers above 9
    ("Bad fd number") as soon as the server has a few files open.

    Result: (argv, child_read, child_write, parent_read, parent_write). The caller puts the two
    child ends in pass_fds and closes them after the child has started."""
    # Parent writes commands into the child's fd 3; the child answers from fd 4 to the parent.
    to_child_read, to_child_write = os.pipe()
    from_child_read, from_child_write = os.pipe()
    trampoline = [sys.executable, '-I', '-S', '-c', _FD_SHIM]
    argv = [*trampoline, str(to_child_read), str(from_child_write), executable, *flags]
    return argv, to_child_read, from_child_write, from_child_read, to_child_write
