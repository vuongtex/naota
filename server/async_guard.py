"""Run one coroutine under a limit, and never leave it running once nobody waits for it."""
import asyncio
import inspect


async def run_bounded(coro, seconds):
    """Result of coro; asyncio.TimeoutError after `seconds`.

    Unlike wait_for, a coroutine that ignores its cancellation cannot hold the caller.
    """
    task = asyncio.ensure_future(coro)
    try:
        done, _ = await asyncio.wait({task}, timeout=max(0.0, seconds))
        if not done:
            raise asyncio.TimeoutError()
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            task.add_done_callback(_swallow)


async def call_port(fn, *args):
    """Call a handed-in function, async or plain. A plain one may be slow, so it runs on a thread."""
    if inspect.iscoroutinefunction(fn):
        return await fn(*args)
    result = await asyncio.to_thread(fn, *args)
    return await result if inspect.isawaitable(result) else result


async def run_until_disconnect(request, coro):
    """Result of coro, or None when the browser hangs up first. The body must already be read."""
    task = asyncio.ensure_future(coro)
    watcher = asyncio.ensure_future(_disconnected(request))
    try:
        await asyncio.wait({task, watcher}, return_when=asyncio.FIRST_COMPLETED)
        return task.result() if task.done() else None
    finally:
        for each in (task, watcher):
            if not each.done():
                each.cancel()
            each.add_done_callback(_swallow)


async def _disconnected(request):
    try:
        while (await request.receive()).get("type") != "http.disconnect":
            pass
    except Exception:  # a server that cannot tell us: the request simply runs to its end
        await asyncio.Event().wait()


def _swallow(task):
    if not task.cancelled():
        task.exception()
