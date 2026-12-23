"""T3 review, part P, P2-2: only the OWNER's cancel route may raise the -0.4 "cancelled" signal.

Run with: python tests/run.py t3_fix_pulse_cancel -v

Before the fix, `cancel_job` charged -0.4 to whoever had delivered a result every single time,
including when the cancel came from a team lead's `interrupt` order (one agent signalling against
another, which 6.1 does not allow), or from archiving a team. The team
runner, projector and pulse store below are all real; no engine is called at any point.
"""

from _paths import ROOT  # noqa: F401 - also puts server/ on sys.path
import tempfile
from pathlib import Path

import agent_pulse
import feedback_projector
import resonance_store
import sessions
import task_store
import _team_harness as team_runner
import _team_harness as team_store

WORKDIR = Path(tempfile.mkdtemp(prefix='naota-fix-cancel-'))
failures = []


def check(name, cond, extra=''):
    line = ('ok   ' if cond else 'FAIL ') + name
    if not cond:
        failures.append(name)
        if extra:
            line += '  ' + str(extra)[:400]
    print(line)


# One team with two members: lan leads, minh does the work and delivers results.
goals = resonance_store.GoalStore(WORKDIR / 'resonance.sqlite3')
owner = resonance_store.Principal('owner', 'owner', str(WORKDIR))
agent_keys = {
    slug: goals.agent_set_enabled(owner, slug, True)['agent_key'] for slug in ('lan', 'minh')
}
chats = sessions.SessionStore(db_path=WORKDIR / 'chat.db')
board = task_store.TaskStore(WORKDIR / 'kanban.sqlite3')
teams = team_store.TeamStore(WORKDIR / 'team.sqlite3')

# The projector asks the runner for message views and the runner needs the projector, so the
# projector looks the runner up only when it is called.
built = {}
projector = feedback_projector.FeedbackProjector(
    resonance=lambda: goals,
    sessions=lambda: chats,
    teams=lambda: teams,
    team_view=lambda t, s, m: built['runner'].team_message_view(t, s, m),
)
runner = team_runner.TeamRunner(
    teams=teams,
    tasks=board,
    sessions=chats,
    engine_for=lambda *a: None,
    publish=lambda e: None,
    agent_info=lambda root, key: {'slug': key, 'name': key, 'system': ''},
    projector=projector,
)
built['runner'] = runner

team_id = team_store.new_team_id()
team_session = chats.create_session(brain=str(WORKDIR), channel=f'team:{team_id}')
teams.create_team(str(WORKDIR), 'Đội', '', team_session, team_id=team_id)
for slug, key in agent_keys.items():
    teams.add_member(team_id, key, slug)
teams.set_leader(team_id, agent_keys['lan'])


def delivered_job(number):
    """Submit job `number` and let minh hand in one finished step for it."""
    worker = agent_keys['minh']
    task_id = runner.submit(team_id, f'Việc {number}', as_job=True, client_msg_id=f'j{number}')[
        'task_id'
    ]
    revision = board.get_task(task_id)['team_rev']
    step_id = teams.add_step(task_id, team_id, 'work', worker, revision, '', [])['step_id']
    message_id = chats.append_team_message(
        team_session,
        'assistant',
        f'Kết quả {number}',
        author_kind='agent',
        author_ref=worker,
        task_id=task_id,
        step_id=step_id,
    )[0]
    teams.finish_step(step_id, 'done', message_id, True)
    return task_id


def cancel_signals_for(task_id):
    wanted = f'cancel:{task_id}'
    return [
        signal
        for key in agent_keys.values()
        for signal in agent_pulse.signals(goals, key)
        if signal['source_ref'] == wanted
    ]


# 1. A lead's interrupt cancels the job yet charges nothing to the agent who delivered.
job = delivered_job(1)
check(
    'trưởng nhóm ngắt việc đã có kết quả (cancel_job từ lệnh interrupt): việc huỷ',
    runner.cancel_job(job, 'người điều phối ngắt: đổi hướng') is not None,
)
signals = cancel_signals_for(job)
check('trưởng nhóm ngắt: KHÔNG có tín hiệu -0,4 cho người nộp kết quả', signals == [], signals)

# 2. Archiving the team is not the owner speaking either.
job = delivered_job(2)
claimed = board.claim_team_next(team_id, 'w-test')
status = board.get_task(job)['status']
check('chuẩn bị: việc 2 đang team_running', claimed and status == 'team_running', status)
runner.room.control.archive_jobs(team_id)
status = board.get_task(job)['status']
check('lưu trữ nhóm: việc treo của tiến trình đã tắt bị huỷ', status == 'cancelled', status)
signals = cancel_signals_for(job)
check('lưu trữ nhóm: KHÔNG phạt người đã nộp kết quả', signals == [], signals)

# 3. The owner's own cancel writes exactly one -0.4 row against the deliverer.
job = delivered_job(3)
runner.cancel_job(job, owner_cancel=True)
signals = cancel_signals_for(job)
check(
    'chủ huỷ qua route: -0,4 cho người nộp kết quả, đúng một dòng',
    len(signals) == 1
    and (signals[0]['value'], signals[0]['agent_key']) == (-0.4, agent_keys['minh']),
    signals,
)

if failures:
    print(f'\n{len(failures)} FAIL')
    raise SystemExit(1)
print('\nOK')
