"""One heavy page at a time per brain, and whoever waits holds no worker thread (server/brain_turn.py).

Run:
    python tests/python/test_brain_turn.py
"""

import _paths
import ast
import asyncio
import gc
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import brain_turn

failures = 0


def check(label, passed):
    global failures
    print(('ok   ' if passed else 'FAIL ') + label)
    failures += not passed


class Page:
    """A build that stays on its thread until told to finish."""

    def __init__(self):
        self.finish = threading.Event()
        self.guard = threading.Lock()
        self.now = self.most = self.built = 0

    def build(self, answer):
        with self.guard:
            self.now += 1
            self.most = max(self.most, self.now)
        self.finish.wait(10)
        with self.guard:
            self.now -= 1
            self.built += 1
        return answer


async def scenario():
    # the smallest useful pool: with two threads, two waiting callers would already be too many
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(2))

    page = Page()
    callers = [asyncio.create_task(brain_turn.run('shop', page.build, i)) for i in range(5)]
    await asyncio.sleep(0.05)
    other = await asyncio.wait_for(asyncio.to_thread(lambda: 'free'), 5)
    check('five people on one page leave a thread for other work', other == 'free' and page.now == 1)
    second = Page()
    second.finish.set()
    check(
        'another brain does not wait',
        await asyncio.wait_for(brain_turn.run('home', second.build, 'home'), 5) == 'home',
    )
    page.finish.set()
    check('each gets its own answer', await asyncio.gather(*callers) == [0, 1, 2, 3, 4])
    check('never two at once', page.most == 1 and page.built == 5)

    page = Page()
    gone = asyncio.create_task(brain_turn.run('shop', page.build, 'gone'))
    await asyncio.sleep(0.05)
    gone.cancel()
    await asyncio.gather(gone, return_exceptions=True)
    later = asyncio.create_task(brain_turn.run('shop', page.build, 'later'))
    await asyncio.sleep(0.05)
    check('a caller who left keeps the turn until the thread is done', page.now == 1 and page.built == 0)
    page.finish.set()
    check('then the next one goes', await asyncio.wait_for(later, 5) == 'later' and page.most == 1)

    def broken():
        raise ValueError('no such day')

    try:
        await brain_turn.run('shop', broken)
        raised = False
    except ValueError:
        raised = True
    check('a failing page tells its caller', raised)
    check(
        'and gives the turn back',
        await asyncio.wait_for(brain_turn.run('shop', second.build, 'next'), 5) == 'next',
    )


asyncio.run(scenario())
gc.collect()  # the failed page's traceback held its lock
check('nothing is remembered once nobody asks', len(brain_turn._turns) == 0)

for file, handler in (('routes/office_page.py', 'office_get'), ('task_stats_wiring.py', 'tasks_stats')):
    source = (_paths.SERVER / file).read_text(encoding='utf-8')
    bodies = [
        ast.get_source_segment(source, node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.AsyncFunctionDef) and node.name == handler
    ]
    check(f'{handler} takes its turn', len(bodies) == 1 and 'await brain_turn.run(' in bodies[0])

sys.exit(1 if failures else 0)
