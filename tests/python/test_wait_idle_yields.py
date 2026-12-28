"""The incident desk's drain() has to return even when a task is already finished but still sits in its task set.

A done callback takes a task off the set one loop pass after it ends. From Python 3.12 on, gathering
only finished tasks never yields to the loop, so a wait that loops over the set would spin forever.
A loop that never yields cannot time itself out, so a watchdog thread kills the process instead.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, tempfile, threading, time
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-wait-idle-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
os.environ['NAOTA_NO_REAL_JUDGE_ENGINE'] = '1'

import incident_desk as idk  # noqa: E402
import localefmt, memory_layout, store_guard  # noqa: E402,E401

failures = []
HANG_LIMIT_S = 20
SHORT_RUN_S = 0.05
current_step = {'label': 'start'}


def check(name, cond, more=''):
    if cond:
        print('ok   ' + name, flush=True)
        return
    print('FAIL ' + name + (f'  [{more}]' if more else ''), flush=True)
    failures.append(name)


def kill_if_hung():
    time.sleep(HANG_LIMIT_S)
    print(
        f'FAIL {current_step["label"]}: still waiting after {HANG_LIMIT_S} s'
        ' (a loop that never gives the event loop a pass)',
        flush=True,
    )
    os._exit(1)


threading.Thread(target=kill_if_hung, daemon=True).start()


def enter_step(label):
    current_step['label'] = label


def track(tasks: set, coro):
    """Start `coro` as a task registered in `tasks` the same way the desk does it."""
    task = asyncio.get_running_loop().create_task(coro)
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return task


async def finish_at_once():
    return None


async def done_but_still_listed(tasks: set):
    """Return a task that finished in this loop pass, before its done callback could unlist it."""
    task = track(tasks, finish_at_once())
    await asyncio.sleep(0)  # the task runs first, then we resume, all within one pass
    return task


async def incident_desk_waits():
    incident_desk = idk.IncidentDesk(
        STATE, store_guard.read_json, memory_layout.atomic_write_text, localefmt.chu
    )

    enter_step('incident desk drain with a finished task in the set')
    task = await done_but_still_listed(incident_desk._tasks)
    check(
        'incident desk: the task is done and still in the set',
        task.done() and task in incident_desk._tasks,
    )
    await incident_desk.drain()
    check('incident desk drain returns with only a finished task left', True)

    enter_step('incident desk drain with a running task')
    finished_marks = []

    async def short_job():
        await asyncio.sleep(SHORT_RUN_S)
        finished_marks.append(1)

    track(incident_desk._tasks, short_job())
    await incident_desk.drain()
    check(
        'incident desk drain still waits for a running task',
        finished_marks == [1],
    )


asyncio.run(incident_desk_waits())
print()
print('FAIL' if failures else 'PASS', f'({len(failures)} failed)')
raise SystemExit(1 if failures else 0)
