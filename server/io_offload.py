"""Keeps blocking I/O (SQLite, files) off the event loop by handing it to worker threads.

``run_io`` was first written inside ``team_runner`` and moved here during the T3 performance
pass, so that ``agent_judge`` and the layer-3 pulse can use it without importing
``team_runner``. ``team_runner.run_io`` remains the very same function.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import threading
from collections.abc import Callable
from typing import Any


async def _ride_out_cancels(work: asyncio.Future) -> bool:
    """Wait until `work` is done, absorbing cancels; True when at least one cancel arrived."""
    was_cancelled = False
    while not work.done():
        try:
            await asyncio.shield(work)
        except asyncio.CancelledError:
            if work.cancelled():
                # The worker task was cancelled itself (a closing loop cancels every task), so
                # there is nothing left to wait for: shielding it again would raise immediately.
                raise
            was_cancelled = True
        except BaseException:  # noqa: BLE001 - the work failed; the caller reads its result
            return was_cancelled
    return was_cancelled


async def run_io(fn: Callable, *args, undo: Callable[[Any], Any] | None = None, **kwargs) -> Any:
    """Run one blocking piece of I/O on a worker thread, leaving the event loop free.

    A cancel (or several) that lands while the thread is still writing never abandons it. The
    call waits for the thread, then runs ``undo(result)`` if one was passed (to give back a slot
    it just reserved, say, or release a lock it just took), and only after that raises
    CancelledError. Nothing is left half written, no lock goes before its write is over, and no
    reserved slot is left without an owner.
    """
    work = asyncio.ensure_future(asyncio.to_thread(fn, *args, **kwargs))
    if not await _ride_out_cancels(work):
        return work.result()
    # The caller was cancelled: the outcome only matters for undoing it, and the cancel wins.
    if work.exception() is None and undo is not None:
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await run_io(undo, work.result())
    raise asyncio.CancelledError()


async def run_io_quiet(fn: Callable, *args, **kwargs) -> Any:
    """``run_io`` for clean-up work on a cancel or error path, such as handing a slot back.

    Another cancel still waits for the write to finish, but CancelledError is swallowed so the
    caller can raise its own original error. A cancelled call returns None.
    """
    outcome = None
    with contextlib.suppress(asyncio.CancelledError):
        outcome = await run_io(fn, *args, **kwargs)
    return outcome


def _wants_the_loop(hook) -> bool:
    """True for a coroutine function, or an object whose ``__call__`` is one."""
    if inspect.iscoroutinefunction(hook):
        return True
    return inspect.iscoroutinefunction(getattr(hook, '__call__', None))


async def call_hook(fn: Callable, *args, **kwargs) -> Any:
    """Call a hook the host supplied (a sender, a handler) without holding up the event loop.

    Coroutine functions run on the loop. Plain functions, which tend to do I/O, go to a worker
    thread, and if one of them hands back an awaitable it is awaited on the loop.
    """
    if _wants_the_loop(fn):
        pending = fn(*args, **kwargs)
    else:
        pending = await run_io(fn, *args, **kwargs)
        if not inspect.isawaitable(pending):
            return pending
    return await pending


async def _finish_quietly(pending: asyncio.Future) -> None:
    """Keep waiting for `pending` through further cancels; if it fails the wait simply ends."""
    # a failure leaves `pending` done, so the loop ends; a cancel just goes round again
    while not pending.done():
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await asyncio.shield(pending)


async def _await_mark(pending: asyncio.Future) -> None:
    """Wait for a mark write. A failed write is ignored so the ledger row can still settle; a
    cancel lets the write end first and is then passed on."""
    with contextlib.suppress(Exception):
        try:
            await asyncio.shield(pending)
        except asyncio.CancelledError:
            await _finish_quietly(pending)
            raise


class LoopMarker:
    """Writes a mark (``ledger.mark_engine``, for one) from the SYNCHRONOUS callback an engine
    fires just before it calls the model, without stalling the event loop.

    Called on the loop's own thread, the write is sent to a worker thread and its future kept;
    called from any other thread, it is written on the spot. Callers ``await marker.wait()``
    before settling the ledger row, so the mark always lands before the settle.
    """

    def __init__(self, write: Callable[[], Any]):
        self._writer = write
        self.marked = False
        self._pending: asyncio.Future | None = None
        loop = None
        with contextlib.suppress(RuntimeError):
            loop = asyncio.get_running_loop()
        # Remember where the marker was built: that loop and the thread running it.
        self._origin = None if loop is None else (loop, threading.get_ident())

    def __call__(self) -> None:
        # only the first call writes
        if not self.marked:
            self.marked = True
            self._dispatch()

    def _dispatch(self) -> None:
        origin = self._origin
        if origin is not None and threading.get_ident() == origin[1]:
            self._pending = origin[0].run_in_executor(None, self._writer)
        else:
            self._writer()

    async def wait(self) -> None:
        if self._pending is not None:
            await _await_mark(self._pending)
