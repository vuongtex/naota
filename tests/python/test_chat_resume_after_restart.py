"""A chat turn a restart cut short answers again by itself (owner, 16/11/2026).

    python tests/python/test_chat_resume_after_restart.py      (no network, fake Claude engine over the real WebSocket)

Owner: "Những việc nào đang dang dở kể cả ở cộng sự, ở chat hay team và
workflow, khởi động lại server sau khi update cũng phải khởi động lại tất cả các
tiến trình". Before this the question of a turn that was still answering when
the server stopped sat in the chat with no answer and no notice. Now the turn is
on disk while it runs (turn_ledger.py) and the first page back after the restart
runs it again. It is not run again when it had already done something outside,
or when restarts cut the same question too many times: the chat then gets one
stored line saying why."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import tempfile
import time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-chat-resume-')
os.environ['BRAINS_DIR'] = tempfile.mkdtemp(prefix='naota-chat-resume-brains-')
os.environ.pop('NAOTA_RESUME_AFTER_RESTART', None)

import turn_ledger as TL  # noqa: E402
from chat_runtime import ChatRuntime  # noqa: E402

breaks = []


def verify(name, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + (('  [' + str(additional)[:500] + ']') if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(name)


def prior_startup(session_id=None) -> None:
    """Make rows look like they were written by a process that is gone."""
    if session_id:
        TL._conn().execute("UPDATE turns SET boot='gone' WHERE session_id=?", (session_id,))
    else:
        TL._conn().execute("UPDATE turns SET boot='gone'")
    TL._conn().commit()


# == the ledger ==
TL.configure(Path(tempfile.mkdtemp(prefix='naota-turn-ledger-')) / 'turns.sqlite3')
TL.begin('s1', 11, 'Câu hỏi 1', 'câu 1', 'brain')
TL.begin('s2', 21, 'Câu hỏi 2', None, 'brain')
verify(
    'a running turn is on disk with the exact text it was given',
    [
        (ret['session_id'], ret['user_mid'], ret['user_message'], ret['user_text'])
        for ret in TL.rows()
    ]
    == [('s1', 11, 'Câu hỏi 1', 'câu 1'), ('s2', 21, 'Câu hỏi 2', None)],
    TL.rows(),
)
verify('turns of this process are not cut turns', TL.take_cut() == [])
TL.end('s2')
verify('a turn that ended leaves nothing', [ret['session_id'] for ret in TL.rows()] == ['s1'])
TL.mark_acted('s1')
TL.mark_acted('nobody')
verify(
    'a turn that acted outside is marked; a session with no turn is ignored',
    [ret['acted'] for ret in TL.rows()] == [1],
)
prior_startup()
trimmed = TL.take_cut()
verify(
    'after a restart the row is a cut turn, handed out with what it needs',
    len(trimmed) == 1
    and trimmed[0]['session_id'] == 's1'
    and trimmed[0]['user_mid'] == 11
    and trimmed[0]['acted'] == 1
    and trimmed[0]['resumes'] == 0
    and trimmed[0]['brain'] == 'brain',
    trimmed,
)
verify('it is handed out once: a second page gets nothing', TL.take_cut() == [])
TL.begin('s1', 11, 'Câu hỏi 1', 'câu 1', 'brain')
verify(
    'the same question running again keeps its count of cuts and starts clean of the outside mark',
    [(ret['resumes'], ret['acted']) for ret in TL.rows()] == [(1, 0)],
    TL.rows(),
)
prior_startup()
verify('a second cut reports one earlier resume', [ret['resumes'] for ret in TL.take_cut()] == [1])
TL.begin('s1', 12, 'Câu khác', None, 'brain')
verify(
    'a new question of the same chat starts from zero',
    [(ret['user_mid'], ret['resumes']) for ret in TL.rows()] == [(12, 0)],
    TL.rows(),
)
TL.closing = True
TL.end('s1')
verify(
    'during shutdown a cancelled turn keeps its row for the next process',
    [ret['session_id'] for ret in TL.rows()] == ['s1'],
)
TL.closing = False
TL._conn().execute("UPDATE turns SET boot='gone', started_at=?", (time.time() - TL.MAX_AGE_S - 60,))
TL._conn().commit()
verify(
    'a cut turn too old to answer is dropped, not handed out',
    TL.take_cut() == [] and TL.rows() == [],
    TL.rows(),
)
TL.begin('s3', 0, 'tiếp tục việc nền', None, 'brain')
TL.drop('s3')
verify('drop forgets a row', TL.rows() == [])
os.environ['NAOTA_RESUME_AFTER_RESTART'] = '0'
verify('the switch reads NAOTA_RESUME_AFTER_RESTART', TL.resume_on() is False)
os.environ.pop('NAOTA_RESUME_AFTER_RESTART', None)
verify('and is on by default', TL.resume_on() is True)

# == the runtime tells the host when a job is over ==
over_val = []


async def jobs_fn():
    rt_obj = ChatRuntime()
    rt_obj.on_finish = over_val.append

    async def rapid():
        return 1

    async def sluggish() -> None:
        await asyncio.sleep(0.2)

    t1_val = asyncio.create_task(rapid())
    rt_obj.register_job('a', t1_val, 'tag-a')
    await asyncio.sleep(0.05)
    t2_val = asyncio.create_task(sluggish())
    rt_obj.register_job('b', t2_val, 'tag-b-old')
    t3_val = asyncio.create_task(sluggish())
    rt_obj.register_job(
        'b', t3_val, 'tag-b-new'
    )  # a newer turn of the same chat while the old one still runs
    t2_val.cancel()
    await asyncio.sleep(0.05)
    observed_while_created_runs = list(over_val)
    await t3_val
    await asyncio.sleep(0.05)
    return observed_while_created_runs


observed = asyncio.run(jobs_fn())

launched = []


async def begin_callback() -> None:
    rt_obj = ChatRuntime()
    rt_obj.on_start = lambda sid, turn: launched.append((sid, turn['user_mid']))

    async def rapid():
        return 1

    rt_obj.register_job('with-turn', asyncio.create_task(rapid()), 't1', turn={'user_mid': 7})
    rt_obj.register_job('no-turn', asyncio.create_task(rapid()), 't2')
    await asyncio.sleep(0.05)


asyncio.run(begin_callback())
verify(
    'a job registered with its question reports it; a job without one (follow-up, voice lane) does not',
    launched == [('with-turn', 7)],
    launched,
)
verify('a finished job reports its session', observed == ['a'], observed)
verify(
    "an old job ending under a newer one of the same chat does not close the newer turn's row",
    over_val == ['a', 'b'],
    over_val,
)

# == over the real WebSocket ==
import main  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

TL.configure(Path(os.environ['NAOTA_STATE_DIR']) / 'turn_ledger.sqlite3')
main.cfgmod.gate_active = lambda: False
caller = TestClient(main.app, base_url='http://127.0.0.1')
repo = main.get_store()
invocations = []
program_text = {'turns': []}
top = {'host': '127.0.0.1:7777', 'origin': 'http://127.0.0.1:7777'}


class FakeClaude:
    def __init__(self, **kw) -> None:
        self.system_prompt, self.model, self.session_id, self.effort = (
            kw.get('system_prompt'),
            None,
            None,
            None,
        )
        self.mcp_config = None

    def reset_session(self) -> None:
        self.session_id = None

    def __getattr__(self, name) -> None:
        return None

    async def query(self, prompt):
        invocations.append(prompt if isinstance(prompt, str) else str(prompt))
        for ev_val in program_text['turns'].pop(0) if program_text['turns'] else []:
            yield dict(ev_val)


main.claude_engine = lambda **kw: FakeClaude(**kw)
main._apply_mcp = lambda *a, **k: None


def last2(text_val):
    return {
        'type': 'final',
        'content': text_val,
        'session_id': 'cs-1',
        'tokens_in': 5,
        'tokens_out': 1,
        'cost_usd': 0,
    }


def attach(await_for_done=True, secs=20):
    received = []
    with caller.websocket_connect('/ws', headers=top) as sock:
        sock.send_text(json.dumps({'action': 'ping'}))
        t0_val = time.time()
        while time.time() - t0_val < secs:
            mat = json.loads(sock.receive_text())
            received.append(mat)
            if mat.get('type') == ('turn_done' if await_for_done else 'pong'):
                break
    return received


def trimmed_dialog(text_val, did2=0, resumes_val=0, replied=False):
    sid = repo.create_session(brain='brain', channel='web')
    mid = repo.append_message(sid, 'user', text_val)
    if replied:
        repo.append_message(sid, 'assistant', 'Đã trả lời rồi.')
    TL.begin(sid, mid, text_val, text_val, 'brain')
    TL._conn().execute(
        "UPDATE turns SET boot='gone', acted=?, resumes=? WHERE session_id=?",
        (did2, resumes_val, sid),
    )
    TL._conn().commit()
    return sid


def last_fn(sid):
    return (repo.get_messages(sid) or [{}])[-1]


sid = repo.create_session(brain='brain', channel='web')
program_text['turns'] = [[{'type': 'text', 'content': 'Chào anh.'}, last2('Chào anh.')]]
with caller.websocket_connect('/ws', headers=top) as sock:
    sock.send_text(json.dumps({'message': 'chào', 'brain': 'brain', 'session_id': sid}))
    t0_val = time.time()
    while time.time() - t0_val < 20:
        if json.loads(sock.receive_text()).get('type') == 'turn_done':
            break
time.sleep(0.3)
verify(
    'a turn that ran to its end is not in the ledger any more',
    not [ret for ret in TL.rows() if ret['session_id'] == sid],
    TL.rows(),
)

invocations.clear()
sid = trimmed_dialog('Tóm tắt doanh thu tuần này')
program_text['turns'] = [
    [{'type': 'text', 'content': 'Tuần này 12 triệu.'}, last2('Tuần này 12 triệu.')]
]
received = attach()
verify(
    'the cut question reaches the engine again without anyone typing',
    any('Tóm tắt doanh thu tuần này' in ch2 for ch2 in invocations),
    invocations,
)
verify(
    'the page is told what is happening',
    any(
        mat.get('type') == 'system'
        and mat.get('session_id') == sid
        and 'khởi động lại' in str(mat.get('content'))
        for mat in received
    ),
    [mat for mat in received if mat.get('type') == 'system'],
)
stored_val = repo.get_messages(sid)
verify(
    'the answer is stored right under the question, which is not stored twice',
    [(mat['role'], mat['content']) for mat in stored_val[:2]]
    == [('user', 'Tóm tắt doanh thu tuần này'), ('assistant', 'Tuần này 12 triệu.')]
    and sum(1 for mat in stored_val if mat['role'] == 'user') == 1,
    stored_val,
)
time.sleep(0.3)
verify(
    'and its row is closed', not [ret for ret in TL.rows() if ret['session_id'] == sid], TL.rows()
)

invocations.clear()
sid = trimmed_dialog('Gửi báo giá cho khách A', did2=1)
received = attach(await_for_done=False)
verify(
    'a turn that already did something outside does NOT run again', invocations == [], invocations
)
verify(
    'the chat keeps one line saying why, and the row is gone',
    last_fn(sid).get('role') == 'assistant'
    and 'ra ngoài' in last_fn(sid).get('content', '')
    and not [ret for ret in TL.rows() if ret['session_id'] == sid],
    last_fn(sid),
)

invocations.clear()
sid = trimmed_dialog('Câu làm máy chủ chết', resumes_val=TL.MAX_RESUMES)
attach(await_for_done=False)
verify(
    'a question restarts keep cutting stops being run again, with the reason stored',
    invocations == [] and 'nhiều lần' in last_fn(sid).get('content', ''),
    last_fn(sid),
)

invocations.clear()
sid = trimmed_dialog('Câu đã có trả lời', replied=True)
attach(await_for_done=False)
verify(
    'a question that is no longer the last message is left alone',
    invocations == []
    and last_fn(sid).get('content') == 'Đã trả lời rồi.'
    and not [ret for ret in TL.rows() if ret['session_id'] == sid],
    last_fn(sid),
)

invocations.clear()
sid = trimmed_dialog('Câu khi tắt tự chạy lại')
os.environ['NAOTA_RESUME_AFTER_RESTART'] = '0'
try:
    attach(await_for_done=False)
finally:
    os.environ.pop('NAOTA_RESUME_AFTER_RESTART', None)
verify(
    'NAOTA_RESUME_AFTER_RESTART=0: nothing runs again, as before',
    invocations == [] and last_fn(sid).get('role') == 'user',
    last_fn(sid),
)

# == wiring ==
center = (SERVER / 'mcp_hub.py').read_text(encoding='utf-8')
code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
verify(
    'the hub marks a chat turn before any call that is not a read',
    center.index('turn_ledger.mark_acted(') < center.index('result = await once_ledger.run(')
    and 'if cls == "read":'
    in center[
        center.index('turn_ledger.mark_acted(') - 400 : center.index('turn_ledger.mark_acted(')
    ],
)
import mcp_hub  # noqa: E402
import once_ledger  # noqa: E402
import turn_context  # noqa: E402

dispatched = []


async def dispatch_image(args):
    dispatched.append(dict(args))
    return 'đã gửi'


async def plugin_invocations():
    invoke = mcp_hub._outside_plugin_call('zalo_send_image', dispatch_image)
    TL.begin('chat-plugin', 5, 'gửi ảnh', None, 'brain')
    cred = turn_context.bind(
        turn_context.make('dashboard', chat_id='chat-plugin', la_chu=True, session_id='chat-plugin')
    )
    try:
        initial = await invoke({'threadId': '1', 'path': 'a.png'})
        again_val = await invoke({'threadId': '1', 'path': 'a.png'})
    finally:
        turn_context.reset(cred)
    cred = turn_context.bind(turn_context.make('team', chat_id='tm', job='team:t1:abc'))
    try:
        squad_initial = await invoke({'threadId': '2', 'path': 'b.png'})
        squad_again = await invoke({'threadId': '2', 'path': 'b.png'})
    finally:
        turn_context.reset(cred)
    return initial, again_val, squad_initial, squad_again


initial, again_val, squad_initial, squad_again = asyncio.run(plugin_invocations())
verify(
    'a chat turn that calls an outside plugin tool is marked, and the call itself goes straight through each time',
    [ret['acted'] for ret in TL.rows() if ret['session_id'] == 'chat-plugin'] == [1]
    and initial == again_val == 'đã gửi'
    and [a['threadId'] for a in dispatched[:2]] == ['1', '1'],
    (TL.rows(), dispatched),
)
verify(
    'a team step records it once: the step running again gets the old result instead of sending twice',
    squad_initial == 'đã gửi'
    and squad_again.startswith(once_ledger.DONE_NOTE)
    and [a['threadId'] for a in dispatched] == ['1', '1', '2'],
    (squad_again, dispatched),
)
TL.drop('chat-plugin')
verify(
    'the hub wraps only plugin tools whose strongest level is full',
    'if route[fn].get("effect") == "danger" and route[fn].get("call"):' in center,
)
execute_round_code_text = code_text[
    code_text.index('        async def run_turn(') : code_text.index(
        '        async def run_workflow_turn('
    )
]
verify(
    'a question and its rerun write their row where the turn is created, the runtime closes it, shutdown keeps it',
    'turn=_turn_row,' in code_text
    and '_CHAT_RUNTIME.on_start = lambda sid, turn: turn_ledger.begin(' in code_text
    and 'turn_ledger.begin(sid, int(row["user_mid"]), row["user_message"], row["user_text"], row["brain"])'
    in code_text
    and '_CHAT_RUNTIME.on_finish = turn_ledger.end' in code_text
    and 'turn_ledger.closing = True' in code_text,
)
continued_code_text = code_text[
    code_text.index('        async def _start_resumed_turn(') : code_text.index(
        '        async def _resume_cut_turns('
    )
]
cycle_code_text = code_text[
    code_text.index('            raw = await _real_ws.receive_text()') : code_text.index(
        '@app.websocket("/ws/terminal")'
    )
]
verify(
    'run_turn, _start_resumed_turn and the receive loop do not name the ledger (other tests run them on their own, with stubs)',
    'turn_ledger' not in execute_round_code_text
    and 'turn_ledger' not in continued_code_text
    and 'turn_ledger' not in cycle_code_text,
)
verify('no em dash in this file', chr(0x2014) not in open(__file__, encoding='utf-8').read())

if breaks:
    print(f'\nFAILED {len(breaks)}: ' + '; '.join(breaks))
    raise SystemExit(1)
print('\nALL OK')
