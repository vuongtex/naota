"""After a restart, Team work picks itself up again (owner request, 16/11/2026).

    python tests/python/test_team_resume_after_restart.py

The owner asked: "sau mỗi lần cập nhật thì các team tự khởi động lại để tiếp tục công việc".
It used to be that a job whose step was mid-conversation with the model when the server went
down sat blocked as `interrupted` until someone pressed Continue, and a chat reply cut the same
way offered "Retry". Both now restart on their own. Only two situations still stop and ask: an
outside action of the step may already have been sent (once_ledger), or the same step has been
cut by restarts more than CUTS_ALLOWED times. Real stores on temporary SQLite, a fake engine, no
model call.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-resume-')
os.environ.pop('NAOTA_RESUME_AFTER_RESTART', None)
STATE_DIR = Path(os.environ['NAOTA_STATE_DIR'])

import once_ledger, sessions, task_store, team_plan, turn_context  # noqa: E402
from team_loop import CUTS_ALLOWED  # noqa: E402
import _team_harness as team_store, _team_harness as TR  # noqa: E402

failures = []


def check(name, cond, extra=''):
    detail = f'  {str(extra)[:500]}' if extra and not cond else ''
    print(f"{'ok   ' if cond else 'FAIL '}{name}{detail}")
    if not cond:
        failures.append(name)


MEMBERS = {'ag_lan': ('lan', 'Lan'), 'ag_minh': ('minh', 'Minh'), 'ag_hoa': ('hoa', 'Hoa')}


class RecordingEngine:
    def __init__(self):
        self.calls = []

    def engine_for(self, team, agent_key, role):
        async def reply(request):
            self.calls.append(request)
            return {'text': f'{agent_key} {role} xong', 'tokens_in': 11, 'tokens_out': 7}

        return 'fake', 'fake-model', reply


def member_info(brain, key):
    slug, name = MEMBERS[key]
    return {'slug': slug, 'name': name, 'system': ''}


def build_world(name):
    """Fresh stores and a runner for one team of three led by Lan."""
    folder = STATE_DIR / name
    folder.mkdir()
    w = SimpleNamespace(
        chats=sessions.SessionStore(db_path=folder / 'sessions.db'),
        tasks=task_store.TaskStore(folder / 'kanban.sqlite3'),
        teams=team_store.TeamStore(folder / 'team.sqlite3'),
        engine=RecordingEngine(),
    )
    w.runner = TR.TeamRunner(
        teams=w.teams,
        tasks=w.tasks,
        sessions=w.chats,
        engine_for=w.engine.engine_for,
        agent_info=member_info,
    )
    team_id = team_store.new_team_id()
    session_id = w.chats.create_session(brain='B', channel=f'team:{team_id}', title=name)
    w.teams.create_team('B', name, '', session_id, team_id=team_id)
    for key, (slug, _) in MEMBERS.items():
        w.teams.add_member(team_id, key, slug)
    w.teams.set_leader(team_id, 'ag_lan')
    w.team = w.teams.get(team_id)
    w.team_id = team_id
    return w


def open_turn_on(w, task_id, step_id, agent_key):
    """Reserve a Work turn and mark it as having reached the engine."""
    turn_id = w.teams.reserve_turn(w.team_id, task_id, step_id, agent_key, 'work')
    w.teams.mark_engine(turn_id, 'fake', 'fake-model')
    return turn_id


def job_cut_mid_turn(w, text, number, member='ag_minh'):
    """A job whose Work step had reached the model when the server died: its turn is still open."""
    sent = w.runner.submit(
        w.team_id, text, mentions=[member], as_job=True, client_msg_id=f'cut-{number}'
    )
    task_id = sent['task_id']
    w.tasks.claim_team_next(w.team_id, 'old-worker')
    step = w.teams.add_step(task_id, w.team_id, 'work', member, 1, text, [sent['message_id']])
    w.teams.claim_step(step['step_id'])
    return task_id, step, open_turn_on(w, task_id, step['step_id'], member)


def system_lines(w):
    page = w.chats.get_team_messages_page(w.team['session_id'], limit=200)['messages']
    return [m['content'] for m in page if m['author_kind'] == 'system']


def queued_steps(w, task_id):
    return [s for s in w.teams.steps(task_id) if s['status'] == 'queued']


def restart(w):
    """The first thing a new server process does, before it takes any job."""
    asyncio.run(w.runner.recover())


def status_of(w, task_id):
    return w.tasks.get_task(task_id)['status']


# A step cut by the restart runs again by itself.
w = build_world('resume')
task_id, step, turn_id = job_cut_mid_turn(w, 'Viết bài', 1)
restart(w)
steps = w.teams.steps(task_id)
check(
    'the cut turn is settled once and its step is marked interrupted',
    w.teams.turn(turn_id)['status'] == 'interrupted'
    and w.teams.step(step['step_id'])['status'] == 'interrupted',
)
check(
    'the job is not blocked: it is handed back to run on',
    status_of(w, task_id) == 'team_queued',
    status_of(w, task_id),
)
rerun = [s for s in steps if s['status'] == 'queued']
check(
    'a new step waits for the same member with the same brief',
    len(rerun) == 1
    and rerun[0]['agent_key'] == step['agent_key']
    and rerun[0]['kind'] == step['kind']
    and rerun[0]['brief'] == step['brief'],
    steps,
)
check(
    'the team chat says in one line that the job carries on',
    any('khởi động lại' in line and 'tự làm tiếp' in line for line in system_lines(w)),
    system_lines(w),
)
asyncio.run(w.runner.dispatch_once())
check(
    'and the job runs to its end with no press from the owner',
    status_of(w, task_id) == 'done'
    and [(call['agent_key'], call['role']) for call in w.engine.calls] == [(step['agent_key'], 'work')],
    (status_of(w, task_id), len(w.engine.calls)),
)

# A clean stop: the turn was settled, but the step was left saying "running".
w = build_world('clean')
task_id, step, turn_id = job_cut_mid_turn(w, 'Dịch bài', 2)
w.teams.settle_turn(turn_id, 'interrupted')
check(
    'setup: no open turn, the step still says running',
    not w.teams.turn_table.open_turns() and w.teams.step(step['step_id'])['status'] == 'running',
)
restart(w)
check(
    'a step left running by a clean stop is picked up the same way',
    status_of(w, task_id) == 'team_queued'
    and w.teams.step(step['step_id'])['status'] == 'interrupted'
    and [s['status'] for s in w.teams.steps(task_id)].count('queued') == 1,
    w.teams.steps(task_id),
)

# An outside action that may or may not have gone out: stop and ask.
w = build_world('outside')
task_id, step, turn_id = job_cut_mid_turn(w, 'Gửi báo giá', 3)
once_key = team_plan.step_key(task_id, w.teams.step(step['step_id']))


async def never_returns(args):
    raise asyncio.CancelledError()


async def send_and_die_midway():
    token = turn_context.bind(turn_context.make('team', chat_id=w.team_id, job=once_key))
    try:
        await once_ledger.run(
            'zalo_send_message', {'threadId': '42', 'message': 'Báo giá'}, never_returns
        )
    except asyncio.CancelledError:
        pass
    finally:
        turn_context.reset(token)


asyncio.run(send_and_die_midway())
check(
    'setup: the ledger holds one uncertain outside action for this step',
    len(once_ledger.unknowns(once_key)) == 1,
    once_ledger.unknowns(once_key),
)
w.engine.calls.clear()
restart(w)
asyncio.run(w.runner.dispatch_once())
task = w.tasks.get_task(task_id)
check(
    'the job stops and asks instead of risking a second send',
    task['status'] == 'team_blocked'
    and task['block_kind'] == 'interrupted'
    and 'ra ngoài' in task['block_reason']
    and '42' in task['block_reason']
    and w.engine.calls == [],
    task,
)
stored_step = w.teams.step(step['step_id'])
check(
    'the once key is the same for a retry of the step and different for another step',
    team_plan.step_key(task_id, dict(stored_step, step_id='other')) == once_key
    and team_plan.step_key(task_id, dict(stored_step, brief='việc khác')) != once_key
    and once_key.startswith(f'team:{task_id}:'),
)

# A restart loop: one cut past the limit stops and asks.
w = build_world('loop')
task_id, step, turn_id = job_cut_mid_turn(w, 'Tổng hợp số liệu', 4)
for n in range(CUTS_ALLOWED):
    restart(w)
    waiting = queued_steps(w, task_id)
    check(
        f'cut {n + 1}: carries on by itself',
        status_of(w, task_id) == 'team_queued' and len(waiting) == 1,
        (status_of(w, task_id), waiting),
    )
    w.tasks.claim_team_next(w.team_id, 'old-worker')
    w.teams.claim_step(waiting[0]['step_id'])
    turn_id = open_turn_on(w, task_id, waiting[0]['step_id'], waiting[0]['agent_key'])
restart(w)
task = w.tasks.get_task(task_id)
check(
    'one cut more than the limit stops the job with the reason',
    task['status'] == 'team_blocked'
    and task['block_kind'] == 'interrupted'
    and str(CUTS_ALLOWED + 1) in task['block_reason'],
    task,
)
check(
    'Continue still works on such a job',
    w.runner.unblock(task_id, 'retry') and status_of(w, task_id) != 'team_blocked',
)
asyncio.run(w.runner.dispatch_once())
check('and the job then runs to its end', status_of(w, task_id) == 'done', status_of(w, task_id))

# Switched off: the behaviour from before this change.
w = build_world('off')
task_id, step, turn_id = job_cut_mid_turn(w, 'Soạn email', 5)
os.environ['NAOTA_RESUME_AFTER_RESTART'] = '0'
try:
    restart(w)
    asyncio.run(w.runner.dispatch_once())
finally:
    os.environ.pop('NAOTA_RESUME_AFTER_RESTART', None)
check(
    'NAOTA_RESUME_AFTER_RESTART=0: the job waits for the owner as before',
    w.tasks.get_task(task_id)['block_kind'] == 'interrupted' and w.engine.calls == [],
    w.tasks.get_task(task_id),
)

# A chat reply cut by the restart is answered again.
w = build_world('reply')
message_id = w.runner.submit(w.team_id, 'Chào cả nhóm', client_msg_id='hello')['message_id']
DEAD_TURN = "UPDATE team_replies SET turn_id='tu_00112233445566aa' WHERE team_id=?"  # of a process long gone
w.teams._change(DEAD_TURN, w.team_id)
os.environ['NAOTA_RESUME_AFTER_RESTART'] = '0'
restart(w)
os.environ.pop('NAOTA_RESUME_AFTER_RESTART', None)
check(
    'left to the owner, its line says the restart cut it',
    [row['reason'] for row in w.teams.replies_of(w.team_id, message_id)] == ['restart']
    and w.engine.calls == [],
    w.teams.replies_of(w.team_id, message_id),
)

w = build_world('reply-again')
message_id = w.runner.submit(w.team_id, 'Chào cả nhóm', client_msg_id='hello')['message_id']
w.teams._change(DEAD_TURN, w.team_id)


async def restart_and_answer():
    await w.runner.recover()
    await w.runner.wait_background()


asyncio.run(restart_and_answer())
reply_row = w.teams.replies_of(w.team_id, message_id)[0]
check(
    'the leader answers without the owner pressing Retry',
    reply_row['status'] == 'done'
    and [(call['agent_key'], call['role']) for call in w.engine.calls] == [('ag_lan', 'leader_reply')],
    reply_row,
)

if failures:
    print('\nFAILED ' + str(len(failures)))
    raise SystemExit(1)
print('\nALL OK')
