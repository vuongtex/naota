"""naota_mytask joined to the real task store: loaded by the plugin host, run against a list saved by 1.176.0.

    python tests/run.py mine_tool_wiring
"""

from _paths import ROOT  # noqa: F401
import asyncio, json, os, tempfile
from datetime import date, timedelta
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='mine-wiring-')

import memory_layout, my_tasks, plugins_host, turn_context  # noqa: E402

failures = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  {note}' if note and not passed else ''))
    if not passed:
        failures.append(label)


def day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


# As older versions left it: a task with one `project` and no `tags`, tasks missing most fields.
SAVED = {
    'rev': 4,
    'projects': [{'id': 'p1', 'name': 'Khách sỉ', 'color': '#123456'}],
    'tasks': [
        {'id': 'm_habit', 'title': 'Tưới vườn rau', 'date': day(-5), 'repeat': {'unit': 'day', 'n': 1},
         'habit': {'start': day(-5), 'remind': 'auto', 'at': '21:00'},
         'done_dates': {day(-1): {'at': 1.7e9, 'by': 'me'}, day(-2): {'at': 1.7e9, 'by': 'me'}},
         'skip_dates': {day(2): 1.7e9}},
        {'id': 'm_plain', 'title': 'Gọi thợ điện'},
        {'id': 'm_tagged', 'title': 'In tem', 'project': 'p1', 'date': day(-2), 'status': 'open'},
        {'id': 'm_appt', 'title': 'Họp xưởng', 'kind': 'appt', 'date': day(1), 'time': '09:00', 'end': '10:30',
         'remind': '30', 'location': 'Xưởng'},
    ],
}
store = my_tasks.MyTasks(
    my_tasks.MyTasksDeps(brain_root=lambda b: str(b), atomic_write_text=memory_layout.atomic_write_text)
)
my_tasks._FEATURE = store
brain = ''


def start():
    """A brain holding the saved list."""
    global brain
    brain = tempfile.mkdtemp(prefix='mine-wiring-brain-')
    path = Path(brain) / 'Naota' / my_tasks.STORE
    path.parent.mkdir()
    path.write_text(json.dumps(SAVED, ensure_ascii=False), encoding='utf-8')


def say(turn=None, **args):
    _, route = plugins_host.plugin_tools('full', brain)
    token = turn_context.bind(turn)
    try:
        return str(asyncio.run(route['naota_mytask']['call'](args)))
    finally:
        turn_context.reset(token)


def saved(task_id):
    return next((t for t in store.load(brain)['tasks'] if t['id'] == task_id), None)


def newest():
    return store.load(brain)['tasks'][-1]


def tag_names():
    return [p['name'] for p in store.load(brain)['projects']]


# ---- the saved list reads and changes ----
start()
reply = say(op='list', scope='all')
check('every saved item is listed, the old single tag by name',
      all(t['title'] in reply for t in SAVED['tasks']) and 'Khách sỉ' in reply, reply)
reply = say(op='check', name='tuoi vuon')
check('ticking the saved habit continues its streak, by naota',
      reply.startswith('OK') and '3 ngày' in reply and saved('m_habit')['done_dates'][day(0)]['by'] == 'naota', reply)
say(op='skip', id='m_habit', date=day(3))
check('a new skip keeps the saved one and its time', saved('m_habit')['skip_dates'].get(day(2)) == 1.7e9
      and day(3) in saved('m_habit')['skip_dates'])
say(op='update', id='m_habit', habit=False)
say(op='update', id='m_habit', habit=True)
check('a habit switched off and on keeps its start and hour', saved('m_habit')['habit'] == SAVED['tasks'][0]['habit'],
      saved('m_habit')['habit'])
say(op='update', id='m_tagged', title='In tem mới')
check('an edit leaves the old tag alone', saved('m_tagged')['tags'] == ['p1'])
say(op='update', id='m_appt', time='14:00')
check('moving a saved appointment keeps its length', saved('m_appt')['end'] == '15:30')
check('the saved plain task can be deleted', say(op='delete', name='gọi thợ').startswith('OK') and not saved('m_plain'))

# ---- whose turn ----
job = turn_context.make('kanban', chat_id='web:s1', job='kanban:t1')
check('a background job is refused and may still list', say(job, op='add', title='x').startswith('REFUSED')
      and not say(job, op='list').startswith(('REFUSED', 'ERROR')))
owner = turn_context.make('dashboard', chat_id='s1', la_chu=True, session_id='s1')
check('the owner may add', say(owner, op='add', title='Mua dây').startswith('OK') and newest()['title'] == 'Mua dây')

# ---- arguments left empty by the AI count as not given ----
EMPTY = {'date': '', 'time': '', 'end': '', 'duration': 0, 'repeat': '', 'every': 0, 'days': '', 'habit': False,
         'location': '', 'notes': '', 'tags': '', 'star': False}
for label, extra in (('all fields empty', EMPTY), ('days empty', {'days': ''}), ('every=1 alone', {'every': 1})):
    start()
    reply = say(op='add', title='Mua dây', **extra)
    check(f'add with {label} makes a plain task', reply.startswith('OK') and newest()['title'] == 'Mua dây'
          and not newest()['repeat'], reply)
start()
say(op='add', title='Hẹn thợ', kind='appt', date=day(1), time='10:00', duration=0)
check('duration=0 on a new appointment is one hour', newest().get('end') == '11:00', newest())
say(op='update', id='m_appt', title='Họp xưởng mới', duration=0)
check('duration=0 on an edit keeps the length', saved('m_appt')['end'] == '10:30', saved('m_appt'))
reply = say(op='add', title='Mua sơn', tags=['Khách sỉ', 'Mới'])
check('tags given as a list are the same as a comma text', tag_names() == ['Khách sỉ', 'Mới'], tag_names())
reply = say(op='add', title='Mua chổi', remind='none')
check('remind=none on a task is accepted', reply.startswith('OK'), reply)

say(op='add', title='Gọi nhanh', kind='appt', date=day(1), time='10:00', duration=10)
check('a ten minute appointment stays ten minutes', newest()['end'] == '10:10', newest())
say(op='add', title='Gọi rất nhanh', kind='appt', date=day(1), time='10:00', duration=1)
check('the shortest appointment is five minutes', newest()['end'] == '10:05', newest())
start()
say(op='update', id='m_appt', title='Họp kho', notes='', location='', tags='', remind='')
check('empty fields beside a real change erase nothing',
      (saved('m_appt')['title'], saved('m_appt')['location'], saved('m_appt')['remind']) == ('Họp kho', 'Xưởng', '30'),
      saved('m_appt'))

# ---- ticks the page allows too: a skipped day, a day outside the repeat ----
reply = say(op='check', id='m_habit', date=day(2))
check('a skipped day can still be ticked', reply.startswith('OK') and day(2) in saved('m_habit')['done_dates'], reply)
reply = say(op='check', id='m_habit', date=day(-9))
check('a day outside the repeat is ticked and leaves the streak alone', reply.startswith('OK')
      and day(-9) in saved('m_habit')['done_dates']
      and my_tasks.habit_state(saved('m_habit'), day(0))['cur'] == 2, reply)
start()
reply = say(op='check', name='tưới vườn rau xong rồi')
check('a whole sentence finds the one task named in it', reply.startswith('OK')
      and day(0) in saved('m_habit')['done_dates'], reply)

# ---- a long list is shown whole ----
data = store.load(brain)
data['tasks'] = [{'id': f'm_{n}', 'title': f'Đơn {n:03d}', 'date': day(0)} for n in range(300)]
store.save(brain, data)
for scope in ('today', 'upcoming', 'all'):
    reply = say(op='list', scope=scope)
    check(f'300 tasks: scope={scope} shows every one', all(f'Đơn {n:03d}' in reply for n in range(300)), reply[-200:])

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
