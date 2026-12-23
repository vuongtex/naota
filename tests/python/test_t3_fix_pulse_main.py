"""T3 review, part P: the spontaneous post, propose and enqueue paths of main.py stay in scope.

Run with: python tests/run.py t3_fix_pulse_main -v

- P P2-1: `_pulse_post`, `_pulse_propose`, `_pulse_enqueue`, `_learn_send` and the judge's send
  hook (`_judge_send`) may only post into an ACTIVE team that the agent CURRENTLY belongs to.
  Before the fix, an agent that had left a team, or whose team was paused or archived, could
  keep posting proactive messages there.

No model runs at any point: should any path try to build a real engine, a guard STOPS the test.
"""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import os
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-fix-pm-')
os.environ.pop('NAOTA_RESONANCE_CALL_CEILING', None)
BRAIN_DIR = Path(tempfile.mkdtemp(prefix='naota-fix-pm-brain-'))
(BRAIN_DIR / 'agents').mkdir()
(BRAIN_DIR / 'agents' / 'lan.md').write_text(
    '---\nname: Lan\nrole: Trợ lý\n---\nBạn là Lan.\n', encoding='utf-8', newline='\n'
)

import main  # noqa: E402
import resonance_store  # noqa: E402
import _team_harness as team_store  # noqa: E402

failures = []


def check(name, cond, extra=''):
    line = ('ok   ' if cond else 'FAIL ') + name
    if not cond:
        failures.append(name)
        if extra:
            line += '  ' + str(extra)[:400]
    print(line)


class RealEngineBuilt(AssertionError):
    """Signals that some code path reached for a real model engine."""


def refuse_real_engine(*args, **kwargs):
    raise RealEngineBuilt('test tried to build a REAL engine')


team_engines = main._TEAM_API.room.kit.ports.engines
team_engines.build_text = team_engines.build_tools = refuse_real_engine
for engine_hook in ('claude_engine', 'CodexCLI', '_pulse_engine_for', '_team_engine_for'):
    setattr(main, engine_hook, refuse_real_engine)

# One brain, the agent lan switched on, and a team whose only member is lan.
BRAIN_KEY = main._brain_key(str(BRAIN_DIR))
owner = resonance_store.Principal('owner', 'owner', BRAIN_KEY)
AGENT = main._resonance_store().agent_set_enabled(owner, 'lan', True)['agent_key']

chats = main.get_store()
team_db = team_store.TeamStore(main._TEAM_API.teams().path)
TEAM_ID = team_store.new_team_id()
TEAM_SESSION = chats.create_session(brain=BRAIN_KEY, channel=f'team:{TEAM_ID}')
team_db.create_team(BRAIN_KEY, 'Đội A', '', TEAM_SESSION, team_id=TEAM_ID)
team_db.add_member(TEAM_ID, AGENT, 'lan')
TEAM_CONTEXT = f'team:{TEAM_ID}'
PROACTIVE = {'proactive': True}
JOB = {'title': 'Việc', 'brief': 'b'}
REVISE = {'reply_to': 1, 'review': 'revise'}


def team_messages():
    return chats.team_messages_after(TEAM_SESSION, 0, 500)


def pulse_post(text='x'):
    return main._pulse_post(AGENT, TEAM_CONTEXT, text, PROACTIVE)


def send_revision():
    return main._learn_send(AGENT, TEAM_CONTEXT, 'Bản sửa', REVISE)


posted = pulse_post('Tin chủ động khi còn là thành viên')
check(
    'còn là thành viên của nhóm đang hoạt động: đăng được',
    posted and posted.get('message_id'),
    posted,
)

# Once lan has left the team, nothing may land in it. Every path is called first, then checked.
team_db.remove_member(TEAM_ID, AGENT)
count_before = len(team_messages())
judge_context = {'agent_key': AGENT, 'context_ref': TEAM_CONTEXT, 'decision_id': 1}
after_leaving = [
    ('rời nhóm: _pulse_post không đăng', pulse_post()),
    (
        'rời nhóm: _pulse_propose không đăng',
        main._pulse_propose(AGENT, TEAM_CONTEXT, JOB, 'task:1'),
    ),
    (
        'rời nhóm: _pulse_enqueue không xếp việc',
        main._pulse_enqueue(AGENT, TEAM_CONTEXT, JOB, 'task:1'),
    ),
    ('rời nhóm: _learn_send không đăng', send_revision()),
    (
        'rời nhóm: hàm gửi của phán xử không đăng',
        main._judge_send(judge_context, {'draft': 'Nháp'}, 'send'),
    ),
]
for label, outcome in after_leaving:
    check(label, outcome is None)
new_messages = len(team_messages()) - count_before
check('rời nhóm: không có tin mới nào trong nhóm', new_messages == 0, new_messages)
check(
    'rời nhóm: không được enqueue (can_enqueue)',
    main._pulse_can_enqueue(AGENT, TEAM_CONTEXT) is False,
)

# Back in the team, but the team itself is paused or archived.
team_db.add_member(TEAM_ID, AGENT, 'lan')
for status in ('paused', 'archived'):
    team_db.update(TEAM_ID, status=status)
    count_before = len(team_messages())
    check(f'nhóm {status}: _pulse_post không đăng', pulse_post() is None)
    check(f'nhóm {status}: _learn_send không đăng', send_revision() is None)
    check(f'nhóm {status}: không có tin mới', len(team_messages()) == count_before)
team_db.update(TEAM_ID, status='active')
check('nhóm hoạt động trở lại: đăng được', pulse_post('y') is not None)

# P P3: a job queued by a sweep leaves the same admin trail that open_job leaves.
team_db.set_leader(TEAM_ID, AGENT)
queued = main._pulse_enqueue(AGENT, TEAM_CONTEXT, {'title': 'Rà việc cũ', 'brief': 'b'}, 'task:9')
opened_events = [event for event in team_db.events(TEAM_ID) if event.get('kind') == 'job_opened']


def is_job_opened_notice(message):
    meta = message.get('meta') or {}
    return message.get('author_kind') == 'system' and meta.get('kind') == 'job_opened'


notices = [message for message in team_messages() if is_job_opened_notice(message)]
check(
    'lượt quét xếp việc: ghi team_events job_opened (nguồn pulse) và tin hệ thống',
    queued and opened_events and notices and 'Rà việc cũ' in notices[-1]['content'],
    (queued, opened_events[-1:], notices[-1:]),
)

# L P2-2: a revision in a private chat goes back to the SOURCE session with reply_to and review.
source_session = chats.create_session(brain=BRAIN_KEY, channel='agent:lan')
report_session = chats.create_session(brain=BRAIN_KEY, channel='agent:lan')
main._pulse_dm_session = lambda key: (report_session, 'lan')
answered_id = chats.append_message(source_session, 'assistant', 'Câu trả lời bị phản hồi')
revision_meta = {
    'session_id': source_session,
    'reply_to': answered_id,
    'review': 'revise',
    'source_ref': 'wr:5',
    'decision_id': 9,
}
delivered = main._learn_send(AGENT, f'dm:{AGENT}', 'Bản sửa ngắn hơn', revision_meta)
check(
    'bản sửa chat riêng vào đúng phiên nguồn (không phải phiên báo cáo)',
    delivered and delivered['session_id'] == source_session,
    delivered,
)
stored = chats.team_message(source_session, int(delivered['message_id'])) if delivered else None
check(
    'bản sửa chat riêng có reply_to tới tin bị phản hồi',
    stored and int(stored.get('reply_to') or 0) == answered_id,
    stored,
)
stored_meta = (stored or {}).get('meta') or {}
check(
    'bản sửa chat riêng mang dấu lượt xem xét (meta review, decision_id)',
    stored and (stored_meta.get('review'), stored_meta.get('decision_id')) == ('revise', 9),
    stored,
)
web_session = chats.create_session(brain=BRAIN_KEY, channel='web')
delivered = main._learn_send(
    AGENT, f'dm:{AGENT}', 'Bản sửa 2', {'session_id': web_session, **REVISE}
)
check(
    'phiên nguồn không phải chat riêng của trợ lý: về phiên báo cáo, không đăng vào phiên lạ',
    delivered and delivered['session_id'] == report_session,
    delivered,
)

if failures:
    print(f'\n{len(failures)} FAIL')
    raise SystemExit(1)
print('\nOK')
