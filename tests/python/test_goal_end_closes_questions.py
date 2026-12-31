"""A goal that ended asks nothing more: its open scope question is withdrawn and its unsent
questions are dropped.

    python tests/run.py goal_end_closes_questions
"""

import _paths  # noqa: F401  (nạp trước: đưa server/ vào sys.path)
import asyncio, os, sys, tempfile
from pathlib import Path

_STATE = tempfile.mkdtemp(prefix='naota-goal-end-')
os.environ['NAOTA_STATE_DIR'] = _STATE

from fastapi.testclient import TestClient  # noqa: E402
import main, resonance as R, resonance_store as RS, _resonance_agent as RA  # noqa: E402

failed = []


def check(label, passed, info=None):
    tail = f'  ({info})' if not passed and info is not None else ''
    print(f"{'ok  ' if passed else 'FAIL'} {label}{tail}")
    if not passed:
        failed.append(label)


client = TestClient(main.app, base_url='http://127.0.0.1:8080')
BRAIN = str(Path(tempfile.mkdtemp(prefix='brain-goal-')).resolve())
KEY = main._brain_key(BRAIN)
P = RS.Principal('agent', 'naota', KEY)
OWNER = RS.Principal('owner', 'owner', KEY)
store = main._resonance_store()
sessions = main.get_store()
AGENT_CHANNEL = f'agent:{RA.SLUG}'
SID = sessions.create_session(brain=BRAIN, engine='test', model='test', channel=AGENT_CHANNEL)
USER = 'Viết giúp anh ghi chú Inbox/a3api.md có báo cáo quý.'
DELIVERABLE = 'Inbox/a3api.md'
agent_file = Path(BRAIN) / 'agents' / f'{RA.SLUG}.md'
agent_file.parent.mkdir(parents=True, exist_ok=True)
agent_file.write_text(f'---\nname: {RA.SLUG}\n---\nTrợ lý thử\n', encoding='utf-8', newline='\n')


def api(method, path, brain=BRAIN, **kwargs):
    query = {'brain': brain, **kwargs.pop('params', {})}
    response = getattr(client, method)(path, params=query, **kwargs)
    try:
        return response.status_code, response.json()
    except Exception:  # noqa: BLE001
        return response.status_code, {}


status, body = api('post', '/resonance/agents/toggle', json={'slug': RA.SLUG, 'enabled': True})
check(
    'the assistant is switched on through the API', status == 200 and (body.get('agent') or {}).get('enabled') is True
)

GOAL_PROPOSAL = {
    'understanding': 'Ghi chú có báo cáo quý',
    'relevant_quote': 'Viết giúp anh ghi chú',
    'criteria': [
        {
            'description': 'Có báo cáo quý',
            'evaluator': 'artifact_contract',
            'params': {'path': DELIVERABLE, 'must_contain': ['báo cáo quý']},
        }
    ],
    'horizon': {'kind': 'review', 'at_iso': '2027-01-20T09:00:00+07:00'},
    'stage': 'delivery',
}


def make_goal():
    message_id = sessions.append_message(SID, 'user', USER)
    idle = R.GoalDeps(
        engine_factory=lambda spec, task: (None, {}), budget=R.CallBudget(0), store=store
    )
    request = {
        'principal': P,
        'brain_root': KEY,
        'session_id': SID,
        'message_id': message_id,
        'user_text': USER,
        'constraints': [],
        'budget_calls': 4,
        'proposal': GOAL_PROPOSAL,
        **RA.ctx(store.agent(KEY, RA.SLUG)),
    }
    return asyncio.run(R.form_goal(R.message_ref(SID, message_id), request, idle))


def drain():
    asyncio.run(R.drain_outbox(store, main._resonance_notify, already=main._resonance_reported))


def ask(goal, kind):
    store.notice(P, goal.id, kind, {'guards': ['x']}, idem=os.urandom(4).hex())


def scope_status(goal):
    with store._reader() as c:
        rows = c.execute('SELECT status FROM scope_requests WHERE goal_id = ?', (goal.id,)).fetchall()
    return [row[0] for row in rows]


def messages():
    return len(sessions.get_messages(SID))


goal, other = make_goal(), make_goal()
drain()
check('both goals ask where they may write', scope_status(goal) == scope_status(other) == ['pending'])
before = messages()
ask(goal, 'goal.guard')
drain()
check('an open goal does ask', messages() == before + 1)

ask(goal, 'goal.waiting_human')  # queued, not sent yet
status, _body = api(
    'post', f'/goals/{goal.id}/commands', json={'command': 'cancel', 'expected_revision': 1}
)
drain()
check('cancelled through the API', status == 200, status)
check('the scope question is withdrawn', scope_status(goal) == ['withdrawn'], scope_status(goal))
check('a question not sent yet stays unsent', messages() == before + 1)
check('and is off the queue', not store.outbox_pending())
check('another goal keeps its question', scope_status(other) == ['pending'])

ask(other, 'goal.stalled')
finished = store.finish(P, other.id, 1, 'succeeded', {})
drain()
check('a finished goal asks nothing more', finished and scope_status(other) == ['withdrawn'])
check('only its result is reported', messages() == before + 2, messages() - before)

print('\nFAIL:' if failed else '\nALL PASS', failed or '')
sys.exit(1 if failed else 0)
