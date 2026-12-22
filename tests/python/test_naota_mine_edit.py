"""naota-mine from chat: every change the owner can make on the Tasks page can also be asked of Naota.

What this file pins down:
  - op=update switches a repeating task to an appointment (a start time is required, the end comes
    from duration or defaults to one hour later) and back again; it edits date, time, repeat (on,
    off, weekdays), place, reminder, notes, tags, habit on/off, star and status;
  - stars belong to one-off tasks only, habits never sit on an appointment;
  - op=skip drops one occurrence of a repeat (the coming one unless a date is given) and leaves the
    schedule alone;
  - op=delete removes a single item, op=uncheck reopens a ticked one;
  - op=add can create an appointment; op=list with scope=upcoming / all shows appointments and repeats;
  - a name that matches several items asks back and changes nothing.

    python tests/python/test_naota_mine_edit.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import importlib.util
import tempfile
from datetime import date, timedelta
from pathlib import Path

import my_tasks  # noqa: E402
import plugins_host  # noqa: E402

PLUGIN_DIR = ROOT / 'system' / 'plugins' / 'naota-mine'
BRAIN = Path(tempfile.mkdtemp(prefix='naota-mine-edit-'))
TODAY = date.today()

red = []


def check(label, passed, shown=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed or not shown else f'  {shown}'))
    if not passed:
        red.append(label)


def _write_file(target, content):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding='utf-8')


def _load_plugin():
    """Wire my_tasks to the temp brain, then load the bundled plugin the way the host does."""
    store = my_tasks.MyTasks(
        my_tasks.MyTasksDeps(brain_root=lambda b: str(b), atomic_write_text=_write_file)
    )
    my_tasks._FEATURE = store
    spec = importlib.util.spec_from_file_location('mine_edit_under_test', PLUGIN_DIR / 'plugin.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    context = plugins_host.PluginContext('naota-mine', 'bundled', PLUGIN_DIR, str(BRAIN))
    module.register(context)
    return store, context, context._tools[0]['handler']


STORE, CTX, HANDLER = _load_plugin()


def say(**args):
    """One chat request to the tool; returns its text answer."""
    return asyncio.run(HANDLER(args, CTX))


def everything():
    return STORE.load(str(BRAIN))


def item(title):
    return next(t for t in everything()['tasks'] if t['title'] == title)


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def is_ok(answer):
    return answer.startswith('OK')


def is_error(answer):
    return answer.startswith('ERROR')


# ===== a weekly meeting turns into an appointment and back =====
MEETING = 'Họp team nội dung'
say(op='add', title=MEETING, repeat='week', days='T2')

reply = say(op='update', name='họp team', kind='appt')
check('appointment without a start time: the tool asks for the time', is_error(reply) and 'giờ' in reply, reply)
check('...and the item is still a plain task', item(MEETING).get('kind', 'task') == 'task')

reply = say(op='update', name='họp team', kind='appt', time='9:30', location='Văn phòng')
m = item(MEETING)
check(
    'with a time it becomes an appointment and the weekly repeat stays',
    is_ok(reply) and m['kind'] == 'appt' and m['repeat']['unit'] == 'week',
    reply,
)
check(
    '9:30 is stored as 09:30, ends at 10:30, place saved, default reminder 15',
    (m['time'], m['end'], m['location'], m['remind']) == ('09:30', '10:30', 'Văn phòng', '15'),
    m,
)

reply = say(op='update', name=MEETING, duration=90)
check('a 90 minute duration pushes the end to 11:00', item(MEETING)['end'] == '11:00', reply)

say(op='update', name=MEETING, time='14:00')
check('moving the start keeps the 90 minutes (ends 15:30)', item(MEETING)['end'] == '15:30', item(MEETING))

reply = say(op='update', name=MEETING, days='T2, T4')
check('only the weekdays change: Monday and Wednesday', item(MEETING)['repeat']['days'] == [1, 3], reply)

reply = say(op='update', name=MEETING, kind='task')
check('kind=task turns it back into a task', item(MEETING)['kind'] == 'task', reply)

# ===== a one-off task: date, time, star, tags, notes, status =====
QUOTE = 'Gửi báo giá chị Lan'
say(op='add', title=QUOTE, date=day(0))
reply = say(
    op='update',
    name='báo giá',
    date=day(1),
    time='10:00',
    star=True,
    tags='Bán hàng, Khách sỉ',
    notes='kèm bảng giá',
)
q = item(QUOTE)
check(
    'one update moves the date, sets time, star and notes',
    q['date'] == day(1) and q['time'] == '10:00' and q['star'] is True and q['notes'] == 'kèm bảng giá',
    reply,
)
tag_name = {p['id']: p['name'] for p in everything()['projects']}
check(
    'tag names given in chat become tags, created when they did not exist',
    [tag_name[i] for i in q['tags']] == ['Bán hàng', 'Khách sỉ'],
    q['tags'],
)

reply = say(op='update', name='báo giá', date='none')
check("date='none' clears the date", item(QUOTE)['date'] is None, reply)

reply = say(op='update', name='báo giá', status='done')
check(
    'status=done ticks the task and records Naota as the one who ticked it',
    (item(QUOTE)['status'], item(QUOTE)['done_by']) == ('done', 'naota'),
    reply,
)
reply = say(op='uncheck', name='báo giá')
check('op=uncheck makes it open again', item(QUOTE)['status'] == 'open', reply)

reply = say(op='update', name='báo giá', date='05/11')
check('a date not in ISO form is refused', is_error(reply), reply)

# ===== what a repeat may and may not carry =====
RECON = 'Đối soát đơn hàng'
say(op='add', title=RECON, repeat='day')

reply = say(op='update', name='đối soát', star=True)
check('a repeating task cannot get a star', is_error(reply) and item(RECON).get('star') is not True, reply)

reply = say(op='update', name='đối soát', habit=True)
check(
    'habit=True turns the repeat into an active habit',
    bool(item(RECON)['habit']) and not item(RECON)['habit'].get('off'),
    reply,
)
reply = say(op='update', name='đối soát', habit=False)
check('habit=False switches the habit off', item(RECON)['habit'].get('off') is True, reply)

reply = say(op='update', name='đối soát', repeat='none')
check("repeat='none' ends the repeat", item(RECON)['repeat'] is None, reply)

reply = say(op='update', name='đối soát')
check('an update with no field to change answers with an error', is_error(reply), reply)

# ===== skipping one time, deleting one item =====
REVIEW = 'Tổng kết doanh thu'
say(op='add', title=REVIEW, repeat='day', date=day(-3))

reply = say(op='skip', name='tổng kết')
check(
    'skip without a date skips the coming occurrence (today)',
    is_ok(reply) and day(0) in item(REVIEW)['skip_dates'],
    reply,
)

reply = say(op='skip', name='tổng kết', date=day(2))
r = item(REVIEW)
check(
    'skip with a date skips that day and the daily repeat is untouched',
    day(2) in r['skip_dates'] and r['repeat']['unit'] == 'day',
    reply,
)

reply = say(op='skip', name='báo giá')
check('a task that does not repeat has nothing to skip', is_error(reply), reply)

say(op='add', title='Dọn Drive')
reply = say(op='delete', name='dọn drive')
check(
    'op=delete removes exactly that item',
    is_ok(reply) and not any(t['title'] == 'Dọn Drive' for t in everything()['tasks']),
    reply,
)

# ===== creating an appointment, listing =====
reply = say(
    op='add',
    title='Gặp chị Hoa',
    kind='appt',
    date=day(1),
    time='10:00',
    duration=45,
    location='Quán Mộc',
    remind='30',
)
h = item('Gặp chị Hoa')
check(
    'op=add with kind=appt: 45 minutes from 10:00 ends at 10:45, reminder 30',
    is_ok(reply) and h['kind'] == 'appt' and h['end'] == '10:45' and h['remind'] == '30',
    reply,
)
check(
    'op=add of an appointment with no start time is refused',
    is_error(say(op='add', title='X', kind='appt', date=day(1))),
)

reply = say(op='list', scope='upcoming', days=7)
check(
    'the next 7 days show the appointment and the weekly meeting',
    'Gặp chị Hoa' in reply and MEETING in reply,
    reply,
)

reply = say(op='list', scope='all', name='báo giá')
check(
    'scope=all with a name only lists matching items',
    QUOTE in reply and 'Gặp chị Hoa' not in reply,
    reply,
)

# ===== a name that fits two tasks =====
say(op='add', title='Gọi khách A')
say(op='add', title='Gọi khách B')
reply = say(op='update', name='gọi khách', date=day(3))
check(
    'two tasks match: the tool asks which one and neither changes',
    'HỎI LẠI' in reply and item('Gọi khách A')['date'] is None,
    reply,
)

print(f'\n{len(red)} failed' if red else '\nall passed')
raise SystemExit(1 if red else 0)
