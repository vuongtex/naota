"""Blocking work (SQLite, file writes) pushed onto worker threads so the event loop stays free.

The helpers began life inside ``team_runner``. During the T3 performance pass they moved to this
small module, which lets ``agent_judge`` and the layer-3 pulse share them without pulling in all
of ``team_runner``; that module still re-exports ``run_io`` under its old name.

Four tools live here:

- ``run_io``: one blocking call on a thread. A cancel never strands a half-finished write.
- ``run_io_quiet``: the same for clean-up paths, where a cancel must not mask the real error.
- ``call_hook``: calls a host-supplied callback whether it is sync or async.
- ``LoopMarker``: lets a synchronous engine callback record a mark without blocking the loop.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import threading
from collections.abc import Callable
from typing import Any


async def _wait_through_cancels(job: asyncio.Future) -> int:
    """Stay with ``job`` until it is finished and report how many cancels hit us meanwhile.

    A cancel aimed at the caller is counted and then ignored, because the thread behind ``job``
    keeps running regardless and walking away would leave its write half done. The one cancel we
    let through is the job's own: a closing loop cancels every task, and shielding a cancelled
    future again would only raise straight back.
    """
    cancels = 0
    while not job.done():
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            if job.cancelled():
                raise
            cancels += 1
        except BaseException:  # noqa: BLE001 - the job itself failed; its owner reads the error
            break
    return cancels


async def run_io(fn: Callable, *args, undo: Callable[[Any], Any] | None = None, **kwargs) -> Any:
    """Call ``fn(*args, **kwargs)`` on a worker thread and hand back what it returns.

    When the caller gets cancelled, the thread is still allowed to finish. If it succeeded and an
    ``undo`` was given, ``undo(result)`` runs next (also on a thread), so a slot that was just
    reserved goes back or a lock that was just taken is released. Only then does the cancel
    surface as CancelledError. The result: no torn writes, no lock dropped mid-write, no orphaned
    reservation.
    """
    job = asyncio.ensure_future(asyncio.to_thread(fn, *args, **kwargs))
    if await _wait_through_cancels(job) == 0:
        return job.result()
    if undo is not None and job.exception() is None:
        # Best effort: whatever happens here, the cancel below is what the caller must see.
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await run_io(undo, job.result())
    raise asyncio.CancelledError()


async def run_io_quiet(fn: Callable, *args, **kwargs) -> Any:
    """Like ``run_io`` but a cancel ends in ``None`` instead of an exception.

    Meant for tidy-up steps on a failure or cancel path (giving a slot back, for example): the
    write still completes, and the caller stays free to re-raise the error it was handling.
    """
    value = None
    with contextlib.suppress(asyncio.CancelledError):
        value = await run_io(fn, *args, **kwargs)
    return value


def _runs_on_loop(hook: Any) -> bool:
    """A coroutine function, or a callable object whose ``__call__`` is one."""
    candidates = (hook, getattr(hook, '__call__', None))
    return any(inspect.iscoroutinefunction(item) for item in candidates)


async def call_hook(fn: Callable, *args, **kwargs) -> Any:
    """Invoke a callback from the host (a sender, a handler) without stalling the loop.

    Async callbacks are awaited directly. Sync ones usually touch disk or network, so they run on
    a worker thread; should a sync callback return an awaitable, that is awaited here as well.
    """
    # Either way `produced` may be awaitable: the coroutine of an async hook, or whatever a sync
    # hook handed back.
    produced = fn(*args, **kwargs) if _runs_on_loop(fn) else await run_io(fn, *args, **kwargs)
    return (await produced) if inspect.isawaitable(produced) else produced


async def _let_write_finish(job: asyncio.Future) -> None:
    """Hold on until ``job`` is done, swallowing both further cancels and its failure."""
    while not job.done():
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await asyncio.shield(job)


class LoopMarker:
    """Records a mark (for instance ``ledger.mark_engine``) from an engine's synchronous
    "about to call the model" callback, without blocking the event loop.

    On the thread that runs the loop the marker was built on, the write is handed to the default
    executor and its future remembered. On any other thread there is no loop to protect, so the
    write simply happens inline. Before settling the ledger row, callers ``await marker.wait()``,
    which guarantees the mark is stored first. Only the first call writes; ``marked`` tells
    whether that happened and callers may set it themselves.
    """

    def __init__(self, write: Callable[[], Any]):
        self._writer = write
        self.marked = False
        self._future: asyncio.Future | None = None
        self._home_loop = None
        with contextlib.suppress(RuntimeError):
            self._home_loop = asyncio.get_running_loop()
        self._home_loop_thread = threading.get_ident() if self._home_loop is not None else None

    def _on_loop_thread(self) -> bool:
        return self._home_loop is not None and threading.get_ident() == self._home_loop_thread

    def __call__(self) -> None:
        first_time = not self.marked
        self.marked = True
        if first_time and self._on_loop_thread():
            self._future = self._home_loop.run_in_executor(None, self._writer)
        elif first_time:
            self._writer()

    async def wait(self) -> None:
        """Block until the mark write is over.

        A failed write is ignored so the ledger row can still settle. A cancel waits for the
        write to end, then propagates.
        """
        job = self._future
        if job is not None:
            await _await_mark(job)


async def _await_mark(job: asyncio.Future) -> None:
    # A lost mark must not block the settle, so a failed write is dropped here.
    with contextlib.suppress(Exception):
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            await _let_write_finish(job)
            raise
