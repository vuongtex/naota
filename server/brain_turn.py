"""One heavy page at a time for each brain.

Building the Office page or the Tasks page numbers reads the brain's logs on a worker thread. A small
server has only a handful of those threads, so a few people opening the same page would hold them all
while they wait for the very same first read, and every other blocking job of the app would stop with
them. Here the later callers wait on the event loop, which costs no thread.
"""

from __future__ import annotations

import asyncio
import weakref

# (event loop, brain) -> its lock. Weak, so a brain nobody is asking about leaves nothing behind.
_turns: weakref.WeakValueDictionary = weakref.WeakValueDictionary()


async def run(brain: str, build, *args):
    """`build(*args)` on a worker thread, after the pages of the same brain asked for earlier."""
    key = (id(asyncio.get_running_loop()), brain)
    turn = _turns.get(key)
    if turn is None:
        turn = _turns[key] = asyncio.Lock()
    await turn.acquire()
    work = asyncio.ensure_future(asyncio.to_thread(build, *args))
    # A caller who gives up does not stop the thread, so the turn ends with the thread's work.
    work.add_done_callback(lambda _done: turn.release())
    return await asyncio.shield(work)
