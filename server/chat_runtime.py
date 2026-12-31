"""Web chat turns whose life does not depend on the WebSocket.

The server owns each chat turn as a job, and a WebSocket is just an onlooker fed its events, so
closing the tab or hitting F5 never cancels a job that is running.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import private_keys

Writer = Callable[[dict], Awaitable[None]]

# Fan-out to open pages. `publish` once awaited the send to every page, so a page whose socket
# died quietly (phone asleep, Wi-Fi dropped, a frozen tab) stalled on its send until TCP gave up,
# and took the running turn and all other pages with it. Today a send slower than SEND_WAIT_S
# continues in the background, later events for that page line up in its own backlog (in order),
# and a page stuck beyond STUCK_S or with BACKLOG_MAX events waiting is let go: its socket is
# closed, and the page reconnects and catches up from `hello`.
SEND_WAIT_S = 2.0
STUCK_S = 20.0
BACKLOG_MAX = 500

STEPS_KEPT = 30  # steps of a running turn remembered for the turn after a "Send now"
_TEXT_EVENTS = ('stream', 'response')


def _shape(event: dict) -> dict:
    """The event minus its `content`, which is all that tells two stream pieces apart."""
    return {name: item for name, item in event.items() if name != 'content'}


def _xep_hang(backlog: deque, event: dict) -> None:
    """Queue `event` for a busy page; a `stream` piece is folded into a stream piece right before it.

    Engines stream answers a few characters at a time. A page that falls behind (a phone, a laptop
    busy painting) used to queue every single piece, hit BACKLOG_MAX in seconds, be dropped,
    reconnect and fall behind once more. Two queued pieces of one answer differ only in
    `content`, so delivering them as one event loses nothing. The queued dict is swapped for a
    new one rather than edited, since that same dict may also wait in another page's backlog.
    """
    last = backlog[-1] if backlog else None
    if (
        event.get('type') != 'stream'
        or not isinstance(last, dict)
        or last.get('type') != 'stream'
        or _shape(last) != _shape(event)
    ):
        backlog.append(event)
        return
    merged = str(last.get('content') or '') + str(event.get('content') or '')
    backlog[-1] = {**last, 'content': merged}


@dataclass
class _Page:
    # An open page: its sender, its closer, the send under way with its start time, and the
    # events lined up behind that send.
    send_fn: Writer
    closer: Callable[[], None] | None = None
    sending: asyncio.Future | None = None
    sending_since: float = 0.0
    waiting: deque = field(default_factory=deque)

    def busy(self) -> bool:
        return self.sending is not None or bool(self.waiting)

    def abandon(self) -> None:
        self.waiting.clear()
        current = self.sending
        if current is not None and not current.done():
            current.cancel()


@dataclass
class ChatJob:
    task: asyncio.Task
    tag: str
    text: str = ''
    runtime_task_id: str = ''
    runtime_step_id: str = ''
    # When it was registered, and whether Stop cancelled it (cancel_session, cancel_matching).
    # Both sit on the job itself: anyone holding it (a message queued behind it, the Stop
    # handler) reads them, and nothing per session outlives the job.
    started: float = field(default_factory=time.time)
    stopped: bool = False
    # "Send now" (chat_socket): the turn was cut only to read what the owner just typed, so the
    # messages waiting behind it (`cut_for`, in case the dying turn still grabs them) run at once
    # instead of being dropped, and `steps` (what it had called) tells the next turn where to go on.
    cut: bool = False
    cut_for: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    asked: list = field(default_factory=list)  # the owner's requests still open when it was cut

    def cut_short(self, waiting: list) -> None:
        self.cut = True
        self.cut_for = waiting
        if not self.task.done():
            self.task.cancel()

    def halt(self) -> None:
        self.stopped = True
        if not self.task.done():
            self.task.cancel()


def _call_hook(hook: Callable | None, *args) -> None:
    # Host hooks only keep books; nothing they raise may reach the runtime or the event loop.
    if hook is not None:
        with contextlib.suppress(Exception):
            hook(*args)


class ChatRuntime:
    """Memory-only registry of chat jobs and of the pages that watch them."""

    # From 16/11/2026 `on_finish(session_id)` fires once for each registered job, whatever way it
    # ended (answer, error, Stop, cancel); with it the host closes the turn's turn_ledger.py row.
    on_finish: Callable[[str], None] | None = None
    # `on_start(session_id, turn)`: a job got registered with the question it answers (`turn=` of
    # register_job: user_mid, user_message, user_text, brain). The host writes the row that
    # on_finish closes later.
    on_start: Callable[[str, dict], None] | None = None

    def __init__(self) -> None:
        self._clients: dict[str, _Page] = {}
        self._jobs: dict[str, ChatJob] = {}

    def add_client(
        self, client_id: str, writer: Writer, on_drop: Callable[[], None] | None = None
    ) -> None:
        """`on_drop()` shuts the page's socket when the runtime gives up on it (stuck sends)."""
        self._clients[client_id] = _Page(writer, on_drop)

    def remove_client(self, client_id: str) -> None:
        page = self._clients.pop(client_id, None)
        if page is not None:
            page.abandon()

    def _let_go(self, client_id: str, page: _Page) -> None:
        if self._clients.get(client_id) is page:
            self.remove_client(client_id)
            # The page is lost anyway, so a close hook that fails changes nothing.
            _call_hook(page.closer)

    def _send_next(self, client_id: str, page: _Page, finished: asyncio.Future) -> None:
        if not finished.cancelled():
            # Read the error, so a dead socket is not logged as "exception never retrieved".
            finished.exception()
        if self._clients.get(client_id) is page and page.sending is finished:
            page.sending = None
            if page.waiting:
                self._push(client_id, page, page.waiting.popleft())

    def _push(self, client_id: str, page: _Page, event: dict) -> asyncio.Future:
        ticker = asyncio.get_running_loop()
        future = asyncio.ensure_future(page.send_fn(event))
        page.sending = future
        page.sending_since = ticker.time()
        future.add_done_callback(lambda done: self._send_next(client_id, page, done))
        return future

    def register_job(
        self,
        session_id: str,
        task: asyncio.Task,
        tag: str,
        runtime_task_id: str = '',
        runtime_step_id: str = '',
        turn: dict | None = None,
    ) -> None:
        self._jobs[session_id] = ChatJob(
            task=task, tag=tag, runtime_task_id=runtime_task_id, runtime_step_id=runtime_step_id
        )
        # No await happened since the task was made, so it has not run: the ledger row exists
        # before the job can possibly end.
        if turn is not None:
            _call_hook(self.on_start, session_id, turn)
        task.add_done_callback(lambda done: self._after_job(session_id, done))

    def _after_job(self, session_id: str, task: asyncio.Task) -> None:
        """Report that a job ended, except when a NEWER job of the session is running already:
        the ledger row is that newer turn's, and the old turn has to leave it open."""
        latest = self._jobs.get(session_id)
        if latest is None or latest.task is task or latest.task.done():
            _call_hook(self.on_finish, session_id)

    def get_job(self, session_id: str) -> ChatJob | None:
        held = self._jobs.get(session_id)
        if held is not None and held.task.done():
            # A job that has finished leaves the registry the first time someone asks for it.
            del self._jobs[session_id]
            held = None
        return held

    def finish_job(self, session_id: str, task: asyncio.Task) -> None:
        """Forget the job only while it is still this task, so a stale callback of an older job
        never removes a newer job of the same session."""
        held = self._jobs.get(session_id)
        if held is not None and held.task is task:
            self._jobs.pop(session_id)

    def cancel_session(self, session_id: str) -> str | None:
        found = self.get_job(session_id)
        if found is None:
            return None
        found.halt()
        return found.tag

    def cancel_matching(self, tag_prefix: str) -> list[str]:
        """Cancel each job whose tag begins with the prefix and give the tags back, so the caller
        can kill the matching subprocesses."""
        chosen = [job for job in self._jobs.values() if job.tag.startswith(tag_prefix)]
        for job in chosen:
            job.halt()
        # Entries remain until each job's finally block runs, so pages still receive turn_done.
        return [job.tag for job in chosen]

    @staticmethod
    def _row(sid: str, found: ChatJob) -> dict:
        row = {'session_id': sid, 'text': found.text}
        for name, link in (('task_id', found.runtime_task_id), ('step_id', found.runtime_step_id)):
            if link:
                row[name] = link
        return row

    def snapshot(self) -> list[dict]:
        live = [(sid, self.get_job(sid)) for sid in tuple(self._jobs)]
        return [self._row(sid, found) for sid, found in live if found]

    def _track_text(self, event: dict) -> None:
        # Keep the job's text up to date, so a page that reconnects sees the answer so far.
        sid = str(event.get('session_id') or '')
        job = self.get_job(sid) if sid else None
        kind = event.get('type')
        if job and kind == 'tool_call':
            name, detail = str(event.get('tool') or ''), str(event.get('detail') or '')
            step = ' '.join(f'{name} {detail}'.split())[:200]
            if step:
                job.steps = [*job.steps, step][-STEPS_KEPT:]
        if job and kind in _TEXT_EVENTS:
            piece = str(event.get('content') or '')
            if kind == 'stream':
                job.text = job.text + piece
            elif piece:
                job.text = piece

    @staticmethod
    def _stalled(page: _Page, instant: float) -> bool:
        overdue = not page.sending.done() and instant - page.sending_since > STUCK_S
        return overdue or len(page.waiting) >= BACKLOG_MAX

    async def publish(self, event: dict) -> None:
        """Refresh the snapshot, then pass the event to each page; writers eat dead-socket errors."""
        for shown in private_keys.STREAM.frames(event):
            await self._publish(shown)

    async def _publish(self, event: dict) -> None:
        self._track_text(event)
        if not self._clients:
            return
        instant = asyncio.get_running_loop().time()
        fresh = []
        for client_id, page in tuple(self._clients.items()):
            # A busy page is still on an earlier event (`sending` clears only once the next
            # backlog item is taken, which keeps the order): line up behind it, or let it go.
            if not page.busy():
                fresh.append(self._push(client_id, page, event))
            elif self._stalled(page, instant):
                self._let_go(client_id, page)
            else:
                _xep_hang(page.waiting, event)
        if fresh:
            # A healthy page finishes far inside the wait, so the caller still sees its event
            # delivered by the time this returns.
            await asyncio.wait(fresh, timeout=SEND_WAIT_S)
