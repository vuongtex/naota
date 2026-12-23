"""The server's one resume book, joined to the web chat.

resume_book.py keeps the question a chat could not finish because the plan ran out, and decides
when it is asked again. This file owns the single book of the process and gives it the two things
only the chat has: how a question is really asked again, and how a message reaches the open pages.

What the chat hands the book as `payload` is a function that takes the attempt number and starts
the turn as an ordinary chat job (every page watches it, Stop works, it is saved like any turn).
The book wants to hear when that turn is over, so the job is awaited here.

main.py calls `wire()` once with a function returning the chat runtime in use; it is read on each
call, so a test that swaps `main._CHAT_RUNTIME` is followed.
"""
from __future__ import annotations

import asyncio
import logging

from resume_book import BUSY, HORIZON_SECONDS, MARGIN_SECONDS, MAX_ATTEMPTS, ResumeBook  # noqa: F401

log = logging.getLogger(__name__)


_runtime = [lambda: None]   # returns the chat runtime, or None before main.py wired it
_loop = [None]              # the server loop, remembered for messages made on a worker thread
_sending = set()            # the loop keeps only weak references to tasks


def wire(current_runtime) -> None:
    _runtime[0] = current_runtime


def _sent(task) -> None:
    _sending.discard(task)
    if not task.cancelled() and task.exception() is not None:
        log.error('resume message not delivered: %s', type(task.exception()).__name__)


def _deliver(message: dict) -> None:
    runtime = _runtime[0]()
    if runtime is None:
        return
    task = asyncio.get_running_loop().create_task(runtime.publish(message))
    _sending.add(task)
    task.add_done_callback(_sent)


def _publish(message: dict) -> None:
    """Queue one message for every open page. The book calls this while locked, from any thread,
    so nothing here waits."""
    try:
        _loop[0] = asyncio.get_running_loop()
    except RuntimeError:
        loop = _loop[0]
        try:
            if loop is not None:
                loop.call_soon_threadsafe(_deliver, message)
        except RuntimeError:   # the loop closed meanwhile: nobody is left to tell
            pass
        return
    _deliver(message)


def _chat_busy(session_id: str) -> bool:
    """Whether another turn runs in that chat right now (often background work reporting back)."""
    runtime = _runtime[0]()
    return runtime is not None and bool(runtime.get_job(session_id))


async def _ask_again(session_id: str, start_turn, attempt: int):
    """Start the turn again and stay until it is over, so the book knows a retry is in progress.

    A chat that is busy is not asked on top of its running turn: the book hears BUSY, keeps the
    question and the booking, and looks again shortly; that try is not counted."""
    if _chat_busy(session_id):
        return BUSY
    runtime = _runtime[0]()
    await start_turn(attempt)
    job = runtime.get_job(session_id) if runtime is not None else None
    task = getattr(job, 'task', None)
    if task is not None:
        await asyncio.wait([task])


BOOK = ResumeBook(run=_ask_again, publish=_publish, busy=_chat_busy)
