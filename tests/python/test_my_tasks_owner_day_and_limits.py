"""Own tasks: ticks land on the owner's day, nothing open is ever cut, and chat never half-saves.

Run:
    python tests/python/test_my_tasks_owner_day_and_limits.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, importlib.util, os, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-mine-day-state-')

import memory_layout, my_tasks, plugins_host  # noqa: E402,E401

failures = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


# A zone whose date differs from this machine's right now, as on a VPS that runs on UTC.
here = datetime.now().astimezone()
shift = 14 if here.hour >= 12 else -14
zone = timezone(here.utcoffset() + timedelta(hours=shift)) if abs(here.utcoffset() + timedelta(hours=shift)) < timedelta(hours=24) else timezone(timedelta(hours=-10))
owner_day = datetime.now(zone).date().isoformat()

brains = {name: Path(tempfile.mkdtemp(prefix=f'naota-mine-day-{name}-')) for name in ('a', 'b', 'default')}


def root_of(name):
    return str(brains.get(name) or (name if os.path.isabs(str(name)) else brains['default']))


mine = my_tasks.MyTasks(
    my_tasks.MyTasksDeps(
        brain_root=root_of, atomic_write_text=memory_layout.atomic_write_text, tz=lambda: zone
    )
)
my_tasks._FEATURE = mine

expect('the test zone is on another day', owner_day != here.date().isoformat())
habit = mine.create('a', {'title': 'đọc sách', 'repeat': {'unit': 'day', 'n': 1}, 'date': '2026-01-01'})['task']
ticked = mine.check('a', habit['id'])['task']
expect('a tick without a date lands on the owner\'s day', list(ticked['done_dates']) == [owner_day], ticked['done_dates'])

# ---- moving ----
one = mine.create('a', {'title': 'gọi thợ'})['task']
moved = mine.move('a', '', one['id'])
expect('a move with no target brain is refused', not moved['ok'])
expect('and the task stays where it was', any(t['id'] == one['id'] for t in mine.load('a')['tasks']))

# ---- the cap ----
cap, my_tasks.MAX_TASKS = my_tasks.MAX_TASKS, 5
for n in range(3):
    done = mine.create('b', {'title': f'xong {n}'})['task']
    mine.check('b', done['id'])
for n in range(4):
    mine.create('b', {'title': f'mở {n}'})
titles = [t['title'] for t in mine.load('b')['tasks']]
expect('over the cap the oldest finished tasks go first', titles == ['xong 2', 'mở 0', 'mở 1', 'mở 2', 'mở 3'], titles)
for n in range(4, 7):
    mine.create('b', {'title': f'mở {n}'})
titles = [t['title'] for t in mine.load('b')['tasks']]
expect('an open task is never cut', titles == [f'mở {n}' for n in range(7)], titles)
my_tasks.MAX_TASKS = cap

# ---- the chat tool ----
folder = ROOT / 'system' / 'plugins' / 'naota-mine'
spec = importlib.util.spec_from_file_location('mine_day_under_test', folder / 'plugin.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
context = plugins_host.PluginContext('naota-mine', 'bundled', folder, str(brains['a']))
module.register(context)


def say(**args):
    return asyncio.run(context._tools[0]['handler'](args, context))


def stored():
    return next(t for t in mine.load('a')['tasks'] if t['id'] == habit['id'])


before = stored()
reply = say(op='check', id=habit['id'], date='hôm qua')
expect('a day the tool cannot read is refused, not taken as today', reply.startswith('ERROR') and stored() == before, reply)
reply = say(op='update', id=habit['id'], title='đọc báo', status='done')
expect('an edit that is refused saves nothing', reply.startswith('ERROR') and stored()['title'] == 'đọc sách', reply)

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
