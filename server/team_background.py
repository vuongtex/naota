"""Work that outlives the request that started it."""
import asyncio
import inspect
import logging
import threading

from team_texts import TeamError

log = logging.getLogger("naota.team")


class MainLoop:
    """Gives any thread a way onto the server's main event loop."""

    def __init__(self):
        self._loop = None
        self._running = set()  # asyncio itself keeps only weak references

    def bind(self, loop=None):
        self._loop = loop or asyncio.get_running_loop()

    def spawn(self, work):
        """A function gets its own thread; an awaitable runs on the main loop."""
        if not inspect.isawaitable(work):
            threading.Thread(target=self._guard, args=(work,), daemon=True).start()
        elif self._loop is None or self._loop.is_closed():
            log.error("dropped background work: the main loop is not ready")
            if inspect.iscoroutine(work):
                work.close()
        else:
            self._loop.call_soon_threadsafe(self._start, work)

    def wait(self, awaitable):
        """Run an awaitable on the main loop from a worker thread; returns its result."""
        return asyncio.run_coroutine_threadsafe(self._await(awaitable), self._loop).result()

    async def off_loop(self, call, *args):
        """Run blocking work in a thread. A caller that goes away does not cut it short."""
        return await asyncio.shield(self._keep(asyncio.ensure_future(
            asyncio.to_thread(call, *args))))

    @staticmethod
    async def _await(awaitable):
        return await awaitable

    @staticmethod
    def _guard(work):
        try:
            work()
        except Exception as error:
            MainLoop._note(error)

    def _start(self, awaitable):
        self._keep(self._loop.create_task(self._await(awaitable)))

    def _keep(self, task):
        self._running.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task):
        self._running.discard(task)
        if not task.cancelled() and task.exception():
            self._note(task.exception())

    @staticmethod
    def _note(error):
        """A refusal is a normal answer: one line, no trace that looks like a fault."""
        if isinstance(error, TeamError):
            log.info("background work refused: %s", error.key)
        else:
            log.error("background work failed", exc_info=error)
