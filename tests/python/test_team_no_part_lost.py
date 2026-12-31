"""A leader handing out several parts at once loses none of them, "go on" opens the job at once and keeps what is
finished, and an approval card says which assistant each command belongs to.

    python tests/run.py team_no_part_lost

Real stores on temporary SQLite, a scripted engine, no model call.
"""

import _paths  # noqa: F401
import asyncio
import collections
import json
import os
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-no-part-lost-')
TEMP = Path(tempfile.mkdtemp(prefix='naota-no-part-lost-w-'))

import sessions  # noqa: E402
import task_store  # noqa: E402
import team_approval  # noqa: E402
import team_runner as TR  # noqa: E402
import team_store  # noqa: E402

AGENTS = {'ag_lan': 'Lan', 'ag_minh': 'Minh', 'ag_hoa': 'Hoa Mai'}
fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  {str(extra)[:600]}' if not cond else ''))
    if not cond:
        fails.append(name)


def block(body):
    return f'\n<!-- NAOTA_TEAM: {body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)} -->'


def give(agent, brief, **more):
    return dict(op='assign', agent=agent, brief=brief, **more)


class World:
    def __init__(self, name):
        folder = TEMP / name
        folder.mkdir()
        self.ss = sessions.SessionStore(db_path=folder / 's.db')
        self.ts = task_store.TaskStore(folder / 'k.sqlite3')
        self.tm = team_store.TeamStore(folder / 't.sqlite3')
        self.say, self.calls = collections.defaultdict(collections.deque), []
        self.runner = TR.TeamRunner(
            teams=self.tm,
            tasks=self.ts,
            sessions=self.ss,
            engine_for=self.engine_for,
            agent_info=lambda root, key: (
                {'slug': key[3:], 'name': AGENTS[key], 'system': 'x'} if key in AGENTS else None
            ),
        )
        self.tid = team_store.new_team_id()
        sid = self.ss.create_session(brain='B', channel=f'team:{self.tid}')
        self.tm.create_team('B', name, '', sid, team_id=self.tid)
        for key in AGENTS:
            self.tm.add_member(self.tid, key, key[3:])
        self.tm.set_leader(self.tid, 'ag_lan')
        self.n = 0

    def engine_for(self, team, key, role):
        async def answer(req):
            self.calls.append((key, role, req['prompt']))
            queue = self.say[(key, role)]
            text = queue.popleft() if queue else f'{key} {role} xong'
            if isinstance(text, Exception):
                raise text
            return {'text': text}

        return 'aux', 'fake', answer

    def send(self, text, **more):
        self.n += 1
        return self.runner.submit(self.tid, text, client_msg_id=f'c{self.n}', **more)

    def drain(self):
        asyncio.run(self.runner.dispatch_once(wait=True))

    def plan(self, text, intent='Việc'):
        self.say[('ag_lan', 'plan')].append(text)
        job = self.send(intent, as_job=True)['task_id']
        self.drain()
        return [
            (s['agent_key'], s['brief']) for s in self.tm.steps(job) if s['kind'] == 'work'
        ], job


# ---- every part of the plan reaches somebody ----
w = World('parts')
got, _ = w.plan('Chia.' + block([give('minh', 'viết bài'), give('Hoa Mai', 'làm ảnh')]))
check('several parts in one block, as a list', got == [('ag_minh', 'viết bài'), ('ag_hoa', 'làm ảnh')], got)

two = json.dumps(give('minh', 'a')) + '\n' + json.dumps(give('hoa', 'b'))
got, _ = w.plan('Chia.' + block(two))
check('several parts in one block, one after another', got == [('ag_minh', 'a'), ('ag_hoa', 'b')], got)

got, _ = w.plan('Chia.' + block(give('Minh và Hoa Mai', 'đọc tài liệu')))
check('one part for two people', got == [('ag_minh', 'đọc tài liệu'), ('ag_hoa', 'đọc tài liệu')], got)

got, job = w.plan(
    'Chia.'
    + block(give(['minh', 'hoa'], 'thu số', id='so'))
    + block(give('lan', 'viết báo cáo', id='bc', after=['so']))
)
check('a part given to two people is awaited from both', len(got) == 3 and w.calls[-2][0:2] == ('ag_lan', 'work'), w.calls[-5:])

got, _ = w.plan('Chia.' + block(give('minh', 'a')) + block(give('Tuấn', 'chạy quảng cáo')))
check('a part meant for nobody in the team goes to the leader', got == [('ag_minh', 'a'), ('ag_lan', 'chạy quảng cáo')], got)

broken = '{"op": "assign", "agent": "hoa", "brief": "làm "ảnh" bìa"'
got, _ = w.plan('Chia.' + block(give('minh', 'a')) + block(broken))
check('a part in a broken block is still handed out', got == [('ag_minh', 'a'), ('ag_hoa', 'làm "ảnh" bìa')], got)

got, job = w.plan('Chia.' + block(broken))
check('nothing but a broken block still stops the job', not got and w.ts.get_task(job)['status'] == 'team_blocked', got)
w.runner.cancel_job(job)
got, job = w.plan('Chia.' + block(give('Tuấn', 'x')))
check('a plan for strangers only still stops the job', not got and w.ts.get_task(job)['status'] == 'team_blocked', got)

# ---- several jobs opened in one chat answer ----
w = World('chat')
w.say[('ag_lan', 'leader_reply')].append(
    'Em mở.'
    + block(dict(op='open_job', title='Viết bài', brief='500 chữ'))
    + block(dict(op='open_job', title='Làm ảnh', brief='Ảnh vuông'))
)
asyncio.run(w.runner.run_replies(w.send('Viết bài rồi làm ảnh giúp anh')))
opened = w.ts.team_queue(w.tid)['waiting']
intent = w.ts.get_task(opened[0]['id'])['intent'] if opened else ''
check(
    'two jobs opened for one message become one job with both parts',
    len(opened) == 1 and all(t in intent for t in ('Viết bài', '500 chữ', 'Làm ảnh', 'Ảnh vuông')),
    (opened, intent),
)

# ---- "go on" ----
w = World('go-on')
first = w.send('làm tiếp')
check('nothing to go on with: the leader just answers', first['replies'] == ['ag_lan'] and not first['task_id'], first)
got, job = w.plan('Chia.' + block(give('minh', 'viết bài')) + block(give('hoa', 'làm ảnh')), 'Ra mắt áo mới')
check('the first job ended', w.ts.get_task(job)['status'] == 'done')
again = w.send('ok làm tiếp đi em')
fresh = w.ts.get_task(again['task_id']) if again['task_id'] else {}
check(
    '"go on" after a finished job opens a job at once, no reply turn',
    fresh and again['task_id'] != job and not again['replies'],
    again,
)
check(
    'it is told what is finished',
    'Ra mắt áo mới' in fresh.get('title', '')
    and 'KHÔNG làm lại' in fresh.get('intent', '')
    and 'Minh: viết bài' in fresh['intent']
    and 'Hoa Mai: làm ảnh' in fresh['intent'],
    fresh,
)
said = [m['content'] for m in w.ss.get_team_messages_page(w.tm.get(w.tid)['session_id'], limit=200)['messages'] if m['author_kind'] == 'owner']
check("the owner's bubble keeps the owner's words", said[-1] == 'ok làm tiếp đi em', said)
busy = w.send('tiếp tục nhé')
check('while that job waits, "go on" opens no second one', not busy['task_id'], busy)
w.drain()

# a stopped job runs again from where it stopped
w = World('stopped')
w.say[('ag_hoa', 'work')].append(RuntimeError('hỏng'))
got, job = w.plan('Chia.' + block(give('minh', 'viết bài')) + block(give('hoa', 'làm ảnh')))
row = w.ts.get_task(job)
if row['status'] != 'team_blocked':
    w.ts.team_block(job, 'failed', 'x')
w.calls.clear()
again = w.send('Làm tiếp')
w.drain()
who = [(k, r) for k, r, _ in w.calls]
check('"go on" runs the stopped job itself', again['task_id'] == job and w.ts.get_task(job)['status'] == 'done', (row['status'], row['block_kind'], again, w.ts.get_task(job)['status']))
check('only the part that failed runs again', ('ag_hoa', 'work') in who and ('ag_minh', 'work') not in who, who)

# an approval is never given by those words
w.ts.enqueue_team('B', w.tid, 'Chờ duyệt', 'x', source_ref='t:1', coordinator_key='ag_lan', chat_id='')
waiting = w.ts.team_queue(w.tid)['waiting'][0]['id']
w.ts.team_block(waiting, 'waiting_user', 'Chờ duyệt')
again = w.send('làm tiếp')
check('a job waiting for approval is left alone', not again['task_id'] and w.ts.get_task(waiting)['block_kind'] == 'waiting_user', again)

for text, wanted in {
    'làm tiếp': True, 'Tiếp tục đi em': True, 'cả nhóm làm tiếp nhé!': True, 'continue': True,
    'Làm tiếp giúp anh': True, 'làm tiếp phần ảnh, đổi sang màu đỏ': False, 'đừng làm tiếp': False,
    'làm tiếp không?': False,
}.items():
    check(f'"{text}" -> {wanted}', bool(TR.GO_ON_RE.fullmatch(TR.fold_text(text).strip())) == wanted)

# ---- the card names the assistant of each command ----
store = team_approval.ApprovalStore(TEMP / 'ap.sqlite3')
entry = lambda fp, who: dict(fp=fp, label=fp, call=fp, who=who)  # noqa: E731
card = store.create(
    team_id='t', task_id='j', step_id='s1', team_rev=1, requested_by='ag_minh', kind='action',
    title='x', action='y', fingerprints=[entry('a', 'Minh'), entry('b', 'Minh')],
)
card = store.join(
    card['approval_id'], step_id='s2', requested_by='ag_hoa', who='Hoa Mai', action='z',
    fingerprints=[entry('b', 'Hoa Mai'), entry('c', 'Hoa Mai')],
)
seen = [(a['call'], a['who']) for a in team_approval.view(card)['actions']]
check('each command carries its assistant', seen == [('a', 'Minh'), ('b', 'Minh, Hoa Mai'), ('c', 'Hoa Mai')], seen)

print('FAIL' if fails else 'PASS', len(fails))
raise SystemExit(1 if fails else 0)
