"""The Tasks page statistics joined to the app: real My Tasks store, real board, real routes.

What this pins down:
  - a brain written by the release this wiring replaces (1.176.0) is read whole: its ledger with a
    damaged last line, its stored minutes, reminders older than the ledger, ticks of old shapes;
  - the two addresses keep their place, their names and their answers, and run off the event loop;
  - board jobs arrive with the right outcome and the assistant that ran them, other brains and
    Team jobs stay out, and the lifetime total is the board's own count;
  - what the page shows today stays: a picked period of 401 days, five often-moved rows, three
    ideas, a zero row for an assistant that only waits for the owner, 12.5 minutes saved as 12;
  - a reminder that ran leaves its line in the ledger, whatever its stored mode;
  - the Office page reads the same ledger.

Run:
    python tests/python/test_task_stats_wiring.py
"""

import _paths  # noqa: F401  - puts server/ on sys.path
import ast
import asyncio
import json
import logging
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-stats-wiring-state-'))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import my_tasks  # noqa: E402
import office  # noqa: E402
import task_stats  # noqa: E402
import task_stats_wiring  # noqa: E402
import work_log  # noqa: E402
from task_store import TaskStore  # noqa: E402

logging.disable(logging.CRITICAL)  # sources broken on purpose below would fill the output
failures = []


def check(label, passed, detail=''):
    suffix = f'  [{detail}]' if detail != '' and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


VN = timezone(timedelta(hours=7))
WORKER = 'w1'


def write_file(target, content):
    destination = Path(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding='utf-8')


def new_brain(prefix):
    folder = Path(tempfile.mkdtemp(prefix=prefix))
    (folder / 'Naota').mkdir()
    return folder


def english(vi, en):
    return en


def wire(folder, *, now=time.time, board=None, pick=None, names=None, who_set=None):
    """The wiring over one brain folder; any other brain name is unknown."""
    owner = my_tasks.MyTasks(
        my_tasks.MyTasksDeps(
            brain_root=lambda _b: str(folder), atomic_write_text=write_file, tz=lambda: VN
        )
    )

    def brain_folder(name):
        if name not in ('brain', 'shop'):
            raise FileNotFoundError(name)
        return str(folder)

    site = FastAPI()
    wiring = task_stats_wiring.connect(
        site,
        brain_folder=brain_folder,
        my_tasks=lambda: owner,
        board=(lambda: board) if board is not None else None,
        agent_names=(lambda _b: names) if names is not None else None,
        who_set=who_set,
        tz=lambda: VN,
        pick=pick,
        now=now,
    )
    return wiring, owner, TestClient(site)


# ---- 1. A brain written by release 1.176.0 ----
print('1. a brain the replaced release wrote')
# Every string below was written by the real 1.176.0 modules (ledger append, minutes route, My
# Tasks store) run at OLD_NOW; ANSWER_OF_1_176 is what that release answered for the same week.
OLD_NOW = 1797753600.0  # 2026-12-20 15:00 +07
LEDGER_OF_1_176 = (
    '{"ts": 1797746400.0, "kind": "reminder", "ref": "r_report", "title": "Báo cáo sáng", "status": "ok", "seconds": 41.3, "mode": "task"}\n'
    '{"ts": 1797660000.0, "kind": "reminder", "ref": "r_report", "title": "Báo cáo sáng", "status": "fail", "seconds": 7.0, "mode": "task"}\n'
    '{"ts": 1797742800.0, "kind": "reminder", "ref": "r_note", "title": "Nhắc uống nước", "status": "ok", "seconds": 0.0, "mode": "notify"}\n'
    '{"ts": 1797573600.0, "kind": "reminder", "ref": "r_script", "title": "Sao lưu", "status": "ok", "seconds": 180.0, "mode": "script"}\n'
    '{"ts": 1797570000.0, "kind": "reminder", "ref": "r_report", "title": "Báo cáo sáng", "status": "retry", "seconds": 3.4, "mode": "task"}\n'
    '{"ts": 1797566400.0, "kind": "reminder", "ref": "r_report", "title": "Báo cáo sáng", "status": "stopped", "seconds": 1.0, "mode": "task"}\n'
    '{"ts": 1797735600.0, "kind": "watch", "ref": "w_price", "title": "Giá đối thủ", "status": "ok", "seconds": 0.0}\n'
    '{"ts": 1797645600.0, "kind": "watch", "ref": "w_price", "title": "Giá đối thủ", "status": "fail", "seconds": 0.0}\n'
    '{"ts": 1796976000.0, "kind": "reminder", "ref": "r_report", "title": "Báo cáo sáng", "status": "ok", "seconds": 30.0, "mode": "task"}\n'
    '{"ts": 1797739200.0, "kind": "reminder", "ref": "r_odd", "title": "Kiểu lạ", "status": "ok", "seconds": 2.0, "mode": "later"}\n'
    '{"ts": 12, "kind": "reminder"\n'  # a power cut left half a line
)
REMINDERS_OF_1_176 = (
    '{"reminders": [{"id": "r_before", "label": "Có trước sổ", "mode": "task", "fired_at": 1797732000.0}, '
    '{"id": "r_report", "label": "Báo cáo sáng", "mode": "task", "fired_at": 1797746400.0}, '
    '{"id": "r_never", "label": "Chưa chạy", "mode": "task"}]}'
)
MY_TASKS_OF_1_176 = json.dumps(
    {
        'tasks': [
            {
                'id': 'm1',
                'title': 'Gọi nhà cung cấp',
                'kind': 'task',
                'date': '2026-12-19',
                'status': 'done',
                'done_at': 1797649200.0,
                'done_by': 'me',
                'project': 'p1',
                'tags': ['p1'],
            },
            {
                'id': 'm2',
                'title': 'Đọc sách',
                'kind': 'task',
                'date': '2026-11-20',
                'repeat': {'unit': 'day', 'n': 1},
                'habit': {'start': '2026-11-20'},
                'tags': [],
                'done_dates': {
                    '2026-12-19': {'at': 1797634800.0, 'by': 'me'},
                    '2026-12-18': {},
                    '2026-12-17': True,
                },
            },
            {
                'id': 'm3',
                'title': 'Họp',
                'kind': 'appt',
                'date': '2026-12-19',
                'time': '09:00',
                'end': '10:00',
                'tags': [],
            },
            {
                'id': 'm4',
                'title': 'Dời mãi',
                'kind': 'task',
                'date': '2026-12-22',
                'moves': 4,
                'tags': ['p1'],
            },
        ],
        'projects': [{'id': 'p1', 'name': 'Cửa hàng', 'color': '#f00'}],
        'prefs': {'minutes': {'kanban': 45, 'watch': 7}},
        'log': {'handoffs': [1797753500.0]},
        'rev': 1,
    },
    ensure_ascii=False,
)
ANSWER_OF_1_176 = {
    'minutes': {'kanban': 45, 'reminder': 10, 'notify': 2, 'loop': 5, 'watch': 7},
    'range': {'from': '2026-12-14', 'to': '2026-12-20', 'days': 7},
    'ai': {
        'done': 6,
        'prev_done': 1,
        'saved': 49,
        'prev_saved': 10,
        'by_kind': {
            'kanban': {'n': 0, 'minutes': 0},
            'reminder': {'n': 4, 'minutes': 40},
            'notify': {'n': 1, 'minutes': 2},
            'loop': {'n': 0, 'minutes': 0},
            'watch': {'n': 1, 'minutes': 7},
        },
        'rel': {'ok': 6, 'retry': 1, 'ask': 0, 'fail': 2},
        'avg_seconds': 74,
        'handoffs': 1,
        'agents': [{'key': 'core', 'name': '', 'n': 6, 'ok': 6, 'fail': 2, 'minutes': 49}],
    },
    'me': {
        'done': 5,
        'habit_done': 3,
        'appts': 1,
        'overdue': 0,
        'on_time': 100,
        'projects': [{'id': 'p1', 'name': 'Cửa hàng', 'color': '#f00', 'done': 1, 'total': 2}],
        'delayed': [{'id': 'm4', 'title': 'Dời mãi', 'moves': 4}],
    },
    'ideas': [{'kind': 'moved', 'id': 'm4', 'title': 'Dời mãi', 'n': 4, 'minutes': 45}],
}
old_brain = new_brain('naota-stats-wiring-old-')
(old_brain / 'Naota' / 'work-log.jsonl').write_text(LEDGER_OF_1_176, encoding='utf-8')
(old_brain / 'Naota' / 'reminders.json').write_text(REMINDERS_OF_1_176, encoding='utf-8')
(old_brain / 'Naota' / 'my-tasks.json').write_text(MY_TASKS_OF_1_176, encoding='utf-8')
wiring, owner, http = wire(old_brain, now=lambda: OLD_NOW)
answer = wiring.compute('brain', '2026-12-14', '2026-12-20')
check('the old brain answers', answer.get('ok') is True, answer)
for part in ('minutes', 'range'):
    check(
        f'{part}: as the replaced release answered',
        answer.get(part) == ANSWER_OF_1_176[part],
        answer.get(part),
    )
for side in ('ai', 'me'):
    for field, was in ANSWER_OF_1_176[side].items():
        check(
            f'{side}.{field}: as the replaced release answered',
            answer[side][field] == was,
            (was, answer[side][field]),
        )
check('ideas: as the replaced release answered', answer['ideas'] == ANSWER_OF_1_176['ideas'])
# The replaced release answered 69: it also gave ten minutes to "r_never", which never ran.
check(
    'the lifetime total counts every finished run once, and no reminder that never ran',
    answer['ai']['saved_total'] == 59,
    answer['ai']['saved_total'],
)
page = office.build(old_brain, OLD_NOW, VN, '2026-12-20')
check('the Office page finds the same ledger', page['files']['work_log'] is True)
check(
    'and lists its runs newest first, the damaged line left out',
    [item['job'] for item in page['feed']][:3] == ['r_report', 'r_note', 'r_odd']
    and len(page['feed']) == 10
    and page['feed'][0]['result'] == 'ok',
    [(item['job'], item['result']) for item in page['feed']],
)
check(
    'the Office page knows the days the ledger covers',
    {'2026-12-20', '2026-12-19', '2026-12-18', '2026-12-11'} <= set(page['days']),
    page['days'],
)
work_log.record(
    str(old_brain), 'reminder', 'r_report', 'Báo cáo sáng', 'ok', 12, 'task', ts=OLD_NOW - 60
)
lines = (old_brain / 'Naota' / 'work-log.jsonl').read_text(encoding='utf-8').splitlines()
check(
    'a new run goes on its own line after the damaged one',
    json.loads(lines[-1])['ref'] == 'r_report' and len(lines) == 12,
    len(lines),
)
check('and is counted', wiring.compute('brain', '2026-12-14', '2026-12-20')['ai']['done'] == 7)
check(
    'and the Office page shows it without being restarted',
    office.build(old_brain, OLD_NOW, VN, '2026-12-20')['feed'][0]['ts'] == OLD_NOW - 60,
)

# ---- 2. The two addresses ----
print('2. the two addresses')
shop = new_brain('naota-stats-wiring-shop-')
wiring, owner, http = wire(shop)
today = datetime.now(VN).date()


def day(offset):
    return (today + timedelta(days=offset)).isoformat()


def stats(client=None, **params):
    return (client or http).get('/tasks/stats', params=params).json()


kept = owner.create('brain', {'title': 'Việc phải còn nguyên', 'date': day(0)})['task']['id']
week = {'from': day(-6), 'to': day(0), 'days': 7}
check('no brain named: the default brain, the last seven days', stats().get('range') == week)
check(
    'both days given: that period',
    stats(brain='brain', **{'from': day(-40), 'to': day(-11)})['range']
    == {'from': day(-40), 'to': day(-11), 'days': 30},
)
check(
    'only the last day: the week that ends on it',
    stats(to=day(-30))['range'] == {'from': day(-36), 'to': day(-30), 'days': 7},
)
check(
    'only the first day: from it to today',
    stats(**{'from': day(-30)})['range'] == {'from': day(-30), 'to': day(0), 'days': 31},
)
check(
    'the two days the wrong way round: swapped',
    stats(**{'from': day(0), 'to': day(-9)})['range']
    == {'from': day(-9), 'to': day(0), 'days': 10},
)
reply = http.get('/tasks/stats', params={'from': 'x', 'to': '2026-13-45'})
check(
    'days that are no days: the last seven days, no server error',
    reply.status_code == 200 and reply.json().get('range') == week,
    reply.text[:200],
)
check(
    'a picked period of 401 days comes back whole',
    stats(**{'from': day(-400), 'to': day(0)})['range']
    == {'from': day(-400), 'to': day(0), 'days': 401},
)
body = stats(brain='brain')
check(
    'the answer has the parts the page draws',
    set(body) == {'ok', 'range', 'prev', 'minutes', 'me', 'ai', 'weeks', 'ideas'}
    and len(body['weeks']) == 8
    and len(body['me']['heat']) == 84
    and len(body['me']['by_day']) == 7,
    sorted(body),
)
reply = http.get('/tasks/stats', params={'brain': 'nowhere'})
check(
    'an unknown brain: an answer the page can show, in Vietnamese unless told otherwise',
    reply.status_code == 200
    and reply.json() == {'ok': False, 'error': task_stats.TEXT['bad_brain'][0]},
    reply.text[:200],
)
_wiring, _owner, http_english = wire(shop, pick=english)
check(
    'the words follow the picker main.py hands in',
    stats(http_english, brain='nowhere')['error'] == task_stats.TEXT['bad_brain'][1],
)


def save(minutes, **more):
    return http.post('/tasks/stats/minutes', json={'minutes': minutes, **more}).json()


saved = save({'loop': 12.5, 'kanban': 33}, brain='brain')
check(
    '12.5 minutes typed and saved: 12 is stored and shown',
    saved.get('ok') is True and saved['minutes']['loop'] == 12 and saved['minutes']['kanban'] == 33,
    saved,
)
stored = json.loads((shop / 'Naota' / 'my-tasks.json').read_text(encoding='utf-8'))
check(
    'the minutes are in the My Tasks file, the tasks beside them untouched',
    stored['prefs']['minutes'] == {'loop': 12, 'kanban': 33}
    and [task['id'] for task in stored['tasks']] == [kept],
    stored['prefs'],
)
saved = save({'watch': 7})
check(
    'no brain named when saving: the default brain; kinds not sent keep their value',
    saved.get('ok') is True
    and saved['minutes'] == {'kanban': 33, 'reminder': 10, 'notify': 2, 'loop': 12, 'watch': 7},
    saved,
)
saved = save({'loop': 'abc', 'notify': -1}, brain='brain')
check(
    'values that are no minutes change nothing',
    saved['minutes']['loop'] == 12 and saved['minutes']['notify'] == 2,
    saved,
)
check('the saved minutes come back with the numbers', stats()['minutes']['loop'] == 12)


async def two_saves_at_once():
    import httpx

    transport = httpx.ASGITransport(app=http.app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        first = client.post('/tasks/stats/minutes', json={'minutes': {'kanban': 21}})
        second = client.post('/tasks/stats/minutes', json={'minutes': {'reminder': 11}})
        return await asyncio.gather(first, second)


replies = asyncio.run(two_saves_at_once())
stored = json.loads((shop / 'Naota' / 'my-tasks.json').read_text(encoding='utf-8'))
check(
    'two saves at the same moment both land',
    all(reply.json().get('ok') for reply in replies)
    and stored['prefs']['minutes']['kanban'] == 21
    and stored['prefs']['minutes']['reminder'] == 11,
    stored['prefs'],
)
check(
    'saving outside a request works too',
    wiring.save_minutes({'minutes': {'loop': 9}})['minutes']['loop'] == 9,
)

names = sorted(
    route.name
    for route in _paths.moi_route(http.app)
    if str(getattr(route, 'path', '')).startswith('/tasks/stats')
)
check('the two routes keep their names', names == ['tasks_stats', 'tasks_stats_minutes'], names)
wiring_source = (_paths.SERVER / 'task_stats_wiring.py').read_text(encoding='utf-8')
handlers = {
    node.name: node
    for node in ast.walk(ast.parse(wiring_source))
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}
check(
    'the numbers are worked out on a worker thread, one page of a brain at a time',
    'await brain_turn.run(' in ast.get_source_segment(wiring_source, handlers['tasks_stats']),
)
check(
    'saving hands its work to a thread too',
    'to_thread' in ast.get_source_segment(wiring_source, handlers['tasks_stats_minutes']),
)

# ---- 3. The board ----
print('3. the task board')
board_brain = new_brain('naota-stats-wiring-board-')
board_key = str(board_brain.resolve())
board = TaskStore(Path(tempfile.mkdtemp(prefix='naota-stats-wiring-kb-')) / 'kanban.sqlite3')
board.ensure_board(board_key)


def take(title, brain_key=board_key, **more):
    job = board.enqueue(brain_key, title, 'x', status='ready', **more)
    board.claim(job, WORKER)
    return job


helper = {'slug': 'kho', 'name': 'Trợ lý Kho'}
board.complete(take('Tổng hợp đơn'), WORKER, 'xong', metadata={'run_seconds': 120, 'agent': helper})
board.ask(take('Viết bài đăng', idempotency_key='agent:k:but:1'), WORKER, 'Bài dài bao nhiêu chữ?')
again = take('Đồng bộ kho')
board.block(again, WORKER, 'transient', 'mạng chậm', transient=True)
board.claim(again, WORKER)
board.complete(again, WORKER, 'xong', metadata={'run_seconds': 60})
board.block(take('Gửi báo giá'), WORKER, 'error', 'hỏng hẳn')
by_bot = take('Chăm khách')
board.complete(by_bot, WORKER, 'xong')
elsewhere = str(new_brain('naota-stats-wiring-else-').resolve())
board.complete(take('Việc bộ não khác', elsewhere), WORKER, 'xong')
report = {
    'ok': True,
    'bots': [{'id': 'bot_shop', 'name': 'Shop', 'icon': '', 'agent': ''}],
    'jobs': {f'k:{by_bot}': 'bot_shop'},
}
asked = []


def who_set(brain):
    asked.append(brain)
    return report


wiring, owner, http = wire(
    board_brain, board=board, names={'kho': 'Trợ lý Kho', 'but': 'Cây Bút'}, who_set=who_set
)
ai = stats(brain='shop')['ai']
check(
    'finished, asked, retried and broken jobs are each told apart',
    ai['rel'] == {'ok': 3, 'retry': 1, 'ask': 1, 'fail': 1},
    ai['rel'],
)
check(
    'three board jobs done; the other brain stays out',
    ai['by_kind']['kanban'] == {'n': 3, 'minutes': 60},
    ai['by_kind'],
)
rows = {row['key']: row for row in ai['agents']}
check(
    'the named assistant has its row',
    (rows.get('kho') or {}).get('n') == 1 and rows['kho']['name'] == 'Trợ lý Kho',
    rows,
)
check(
    'an assistant that only waits for the owner still has its row, all zero',
    rows.get('but') == {'key': 'but', 'name': 'Cây Bút', 'n': 0, 'ok': 0, 'fail': 0, 'minutes': 0},
    rows,
)
check(
    "a chatbot's board job goes to the chatbot's row",
    (rows.get('bot:bot_shop') or {}).get('name') == 'Shop',
    rows,
)
check('"who set it" is asked once, by brain name', asked == ['shop'], asked)
check(
    'Naota Core keeps the rest: one done after its retry, one broken',
    (rows['core']['n'], rows['core']['fail']) == (1, 1),
    rows.get('core'),
)
check(
    'the average run time comes from the finished runs that kept one',
    ai['avg_seconds'] == 90,
    ai['avg_seconds'],
)
check(
    "the lifetime total is the board's own count of finished jobs",
    board.done_event_count(board_key) == 3 and ai['saved_total'] == 3 * 20,
    ai['saved_total'],
)
team_job = board.enqueue(board_key, 'Việc của Nhóm', 'x', status='ready')
with board._lock:
    board._db.execute("UPDATE tasks SET lane = 'team' WHERE id = ?", (team_job,))
    board._db.commit()
board.claim(team_job, WORKER)
board.complete(team_job, WORKER, 'xong')
check('a Team job is not counted here', stats(brain='shop')['ai']['by_kind']['kanban']['n'] == 3)
_wiring, _owner, http_no_board = wire(board_brain)
quiet = stats(http_no_board)
check(
    'without a board the rest still answers',
    quiet['ok'] and quiet['ai']['by_kind']['kanban']['n'] == 0,
)

# ---- 4. What the page shows today ----
print('4. what the owner sees today stays')


def add_chores(store_owner, count):
    for number in range(count):
        spec = {'title': f'Việc lặp {number}', 'date': day(-20), 'repeat': {'unit': 'day', 'n': 1}}
        chore = store_owner.create('brain', spec)['task']['id']
        for offset in range(-4 - number, 0):
            store_owner.check('brain', chore, day(offset), 'me', True)


busy = new_brain('naota-stats-wiring-busy-')
wiring, owner, http = wire(busy)
for moves in range(2, 9):
    task = owner.create('brain', {'title': f'Dời {moves} lần', 'date': day(1)})['task']['id']
    for step in range(moves):
        owner.update('brain', {'id': task, 'date': day(2 + step)})
add_chores(owner, 4)
body = stats()
check(
    '"often postponed" prints five rows, the most moved first',
    [row['moves'] for row in body['me']['delayed']] == [8, 7, 6, 5, 4],
    body['me']['delayed'],
)
check(
    'three ideas: at most two often-moved tasks first, then a repeat done by hand',
    [idea['kind'] for idea in body['ideas']] == ['moved', 'moved', 'repeat'],
    body['ideas'],
)
calm = new_brain('naota-stats-wiring-calm-')
wiring, owner, http = wire(calm)
add_chores(owner, 4)
habit_spec = {
    'title': 'Đọc sách',
    'date': day(-3),
    'repeat': {'unit': 'day', 'n': 1},
    'habit': {'start': day(-3)},
}
reading = owner.create('brain', habit_spec)['task']['id']
for offset in range(-3, 1):
    owner.check('brain', reading, day(offset), 'me', True)
body = stats()
check(
    'with no often-moved task all three ideas are repeats',
    [idea['kind'] for idea in body['ideas']] == ['repeat'] * 3,
    body['ideas'],
)
habit = (body['me']['habits'] or [{}])[0]
check(
    'a habit kept four days running: four of four, streak four',
    (habit.get('done'), habit.get('sched'), habit.get('rate'), habit.get('cur')) == (4, 4, 100, 4),
    habit,
)
check(
    'a brain without a ledger: the Office page says so',
    office.build(calm, time.time(), VN)['files']['work_log'] is False,
)
far = new_brain('naota-stats-wiring-far-')
wiring, owner, http = wire(far)
for back in (400, 399, 200, 1):
    morning = datetime.combine(today - timedelta(days=back), datetime.min.time(), VN)
    work_log.record(
        str(far), 'reminder', f'r{back}', 'Báo cáo', 'ok', 5, 'task', ts=morning.timestamp() + 32400
    )
body = stats(**{'from': day(-400), 'to': day(0)})
check(
    'a 401-day period counts the work of its very first day',
    body['ai']['done'] == 4 and len(body['me']['by_day']) == 401 and day(-400) in body['me']['by_day'],
    body['ai']['done'],
)

# ---- 5. The place that writes the ledger for reminders ----
print('5. a fired reminder writes the ledger')
import reminders as reminders_mod  # noqa: E402

fired = new_brain('naota-stats-wiring-fired-')


async def capture(chat_id, text, **_card):
    return True, ''


feature = reminders_mod.RemindersFeature(
    reminders_mod.RemindersDeps(
        brain_root=lambda _b: str(fired),
        atomic_write_text=write_file,
        send_telegram=capture,
        build_system_prompt=lambda _b: '',
        aux_model=lambda: None,
        safe_tools=[],
        readonly_tools=[],
        scheduler_brains=lambda: [],
    )
)


async def fire_two():
    note = {'id': 'r_note', 'mode': 'notify', 'text': 'Uống thuốc', 'chat_id': '1'}
    await feature._fire('brain', note)
    # A mode no release names: the reminder still fires, as a plain note, so its run still counts.
    odd = {'id': 'r_odd', 'mode': 'later', 'text': 'Kiểu lạ', 'label': 'Kiểu lạ', 'chat_id': '1'}
    await feature._fire('brain', odd)


asyncio.run(fire_two())
runs = work_log.read(str(fired))
check(
    'each fired reminder leaves one line',
    [(run.ref, run.status) for run in runs] == [('r_note', 'ok'), ('r_odd', 'ok')],
    [(run.ref, run.status, run.mode) for run in runs],
)
check(
    'a note is a note; a reminder of an unknown mode is kept, as a reminder',
    [run.stat_kind for run in runs] == ['notify', 'reminder'],
    [run.stat_kind for run in runs],
)
wiring, owner, http = wire(fired)
kinds = stats()['ai']['by_kind']
check('both runs are on the page', (kinds['notify']['n'], kinds['reminder']['n']) == (1, 1), kinds)

# ---- 6. The loop log ----
print('6. loop runs come from the day files')
looped = new_brain('naota-stats-wiring-loop-')
log_dir = looped / 'Naota' / 'loop-log'
log_dir.mkdir()
(log_dir / f'{day(-3)}.md').write_text(f'## [{day(-3)} 08:30] tong-hop · loop\nok\n', encoding='utf-8')
(log_dir / f'{day(-1)}.md').write_text(f'## [{day(-1)} 09:15] tong-hop · loop\nLỗi: x\n', encoding='utf-8')
(log_dir / 'notes.md').write_text(f'## [{day(-1)} 10:00] ghi-chu · loop\nok\n', encoding='utf-8')
wiring, owner, http = wire(looped)
began = time.perf_counter()
rel = stats()['ai']['rel']
check('only day files are read: one run done, one failed', (rel['ok'], rel['fail']) == (1, 1), rel)
check('and quickly', time.perf_counter() - began < 0.5)
rel = stats(**{'from': day(-2), 'to': day(0)})['ai']['rel']
check('a shorter period keeps only its own days', (rel['ok'], rel['fail']) == (0, 1), rel)

print('\n%d failed' % len(failures) if failures else '\nall ok')
raise SystemExit(1 if failures else 0)
