"""What a Claude turn does while the container has no Claude Code yet.

On the first start of a Docker image there is no `claude` for a few minutes (docker/entrypoint.sh
downloads it), or for longer when the server cannot reach the source. Everything that runs Claude ends
in `ClaudeSDK.query`, so the answer lives there, once, and "not there yet" is never "not installed":

- Somebody is waiting for the answer (chat, a bot, a channel): the turn says what is going on, waits
  (cli_autoinstall.claude_wait_s) and then answers. When the install has given up for now, it says what
  is blocked and what to do, at once.
- Work that has its own schedule (reminders, Kanban, loops) runs under `may_come_back()`: it does not
  wait, because waiting would hold the one lane those jobs share. The turn ends at once with
  cli_autoinstall.not_yet_text, and the caller puts the job off (cli_autoinstall.put_off). Nothing of
  the job has run by then, so coming back later cannot do anything twice.

Put on by `claude_cli.claude_engine`, like the other wrappers. It wraps from outside because the
engine's `_options` is checked by digest in improvement_trial_selection.py, and because trial profiles
have to keep the unwrapped behaviour."""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import time

import cli_autoinstall
import localefmt

POLL_S = 2.0

_COMES_BACK = contextvars.ContextVar('naota_claude_job_comes_back', default=False)


@contextlib.contextmanager
def may_come_back():
    """Claude turns inside this block belong to a job that is put off rather than kept waiting."""
    token = _COMES_BACK.set(True)
    try:
        yield
    finally:
        _COMES_BACK.reset(token)


def this_job_comes_back() -> None:
    """The same for a job that has an asyncio task of its own: until that task ends."""
    _COMES_BACK.set(True)


def waiting(engine) -> bool:
    """True when this Claude engine cannot run yet, but the container goes on getting Claude Code."""
    # Read from the object, not its type: a plan card with several accounts wraps its engine.
    if not getattr(engine, '_waits_for_install', False):
        return False  # not a Claude engine
    if getattr(engine, 'trial_profile', None) is not None:
        return False  # a qualified trial names its own binary
    return cli_autoinstall.claude_pending()


class _Waiter:
    """A turn that has no `claude` process yet, in the place where every Stop button looks for running
    turns (claude_sdk_engine._ACTIVE). `cancel_all` calls `interrupt()` on it as on a real client."""

    def __init__(self):
        self.stopped = asyncio.Event()

    async def interrupt(self) -> None:
        self.stopped.set()


def comes_back() -> bool:
    """True inside a job that is put off rather than kept waiting."""
    return _COMES_BACK.get()


def needs_claude(engine) -> bool:
    """True when nothing but the missing Claude Code could answer for this engine. A chain of brains
    needs it only when no other link is ready."""
    links = engine._all() if hasattr(type(engine), '_ordered_links') else [engine]
    waits = [waiting(link) for link in links]
    return any(waits) and not any(
        link.is_available() for link, waits_here in zip(links, waits) if not waits_here
    )


async def arrived(limit: float | None = None, waiter: _Waiter | None = None) -> bool:
    """Wait until Claude Code is there. False when it was stopped, when the install gave up for now
    or when the limit passed."""
    waiter = waiter or _Waiter()
    give_up = time.monotonic() + (cli_autoinstall.claude_wait_s() if limit is None else limit)
    while await asyncio.to_thread(cli_autoinstall.claude_missing_yet):
        if time.monotonic() >= give_up:
            return False
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(waiter.stopped.wait(), timeout=POLL_S)
        if waiter.stopped.is_set():
            return False
    return await asyncio.to_thread(cli_autoinstall.claude_there)


def _stopped_event() -> dict:
    return {
        'type': 'error',
        'stopped': True,
        'content': localefmt.chu('Đã dừng theo lệnh của bạn.', 'Stopped as you asked.'),
    }


async def _wait_or_explain(waiter: _Waiter):
    """Status events while the install runs, and an error event when there is no Claude in the end."""
    if not _COMES_BACK.get() and await asyncio.to_thread(cli_autoinstall.claude_missing_yet):
        yield {'type': 'status', 'content': cli_autoinstall.waiting_text()}
        if await arrived(waiter=waiter):
            return
    elif await asyncio.to_thread(cli_autoinstall.claude_there):
        return  # it came in between
    if not waiter.stopped.is_set():
        yield {'type': 'error', 'content': cli_autoinstall.not_yet_text()}


async def _start_unless_stopped(source, waiter: _Waiter):
    """The first event of `source`, or None when Stop is pressed first. The real client joins the list
    of running turns only once it is connected, so the waiter answers for the turn until then."""
    if waiter.stopped.is_set():
        return None
    first = asyncio.ensure_future(source.__anext__())
    stop = asyncio.ensure_future(waiter.stopped.wait())
    try:
        await asyncio.wait({first, stop}, return_when=asyncio.FIRST_COMPLETED)
        if waiter.stopped.is_set():
            return None
        return first.result()
    finally:
        stop.cancel()
        if not first.done():
            first.cancel()
        with contextlib.suppress(BaseException):
            await asyncio.gather(first, stop, return_exceptions=True)


def install() -> bool:
    """Wrap ClaudeSDK.is_available and ClaudeSDK.query, once."""
    import claude_sdk_engine

    engine_class = claude_sdk_engine.ClaudeSDK
    if getattr(engine_class, '_waits_for_install', False):
        return True
    ready_now, run_now = engine_class.is_available, engine_class.query

    @functools.wraps(ready_now)
    def is_available(self) -> bool:
        return ready_now(self) or (claude_sdk_engine._SDK_OK and waiting(self))

    @functools.wraps(run_now)
    async def query(self, prompt):
        source = None
        try:
            if await asyncio.to_thread(waiting, self):
                waiter = _Waiter()
                claude_sdk_engine._track(waiter, self.tag, asyncio.get_running_loop())
                try:
                    async for event in _wait_or_explain(waiter):
                        yield event
                        if event['type'] == 'error':
                            return
                    source = run_now(self, prompt)
                    try:
                        first = await _start_unless_stopped(source, waiter)
                    except StopAsyncIteration:
                        return
                    if first is None:
                        yield _stopped_event()
                        return
                finally:
                    claude_sdk_engine._untrack(waiter)
                yield first
            source = source or run_now(self, prompt)
            async for event in source:
                yield event
        finally:
            if source is not None:
                await source.aclose()  # a stopped turn ends its `claude` now, not at garbage collection

    engine_class.is_available, engine_class.query = is_available, query
    engine_class._waits_for_install = True
    return True
