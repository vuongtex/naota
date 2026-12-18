"""A conversation's project applies on every channel, not only on the web chat.

    python tests/run.py cli_project        (no network, scratch brains, fake engines)

Bug seen: a project with three rules was obeyed on the web chat (3/3) and
ignored through the CLI (POST /chat, session already in the project) and
Telegram (0/3). Then a Telegram/CLI conversation idle for 12 hours rotated to a
new stored session that was in no project at all.

What is pinned, through the real /chat endpoint and the real non-WebSocket shell
(`_tg_answer`), with only the model engines faked:
  1. An API engine on the CLI or Telegram sees the project's rules on the turn
     after the conversation was put in the project. Before, the system prompt
     was built once per RAM session (`sess["or"]`), so a project attached later
     never reached the model until a restart.
  2. The Claude Code engine sees them too (it already did; kept as a guard).
  3. `project` on POST /chat and /chat/stream attaches the conversation before
     the first turn, by id or name of a project of the resolved brain; a project
     of another brain, a brain that does not exist, an unknown project and
     `project` with `agent` are a 400 and no turn runs.
  4. A rotation after 12 h idle (or 200 messages) keeps the project; a deleted
     project is not revived; a conversation in no project stays in none.
  5. The fast path (whose capsule has no project block) is skipped for a project
     with rules, and still offered to a conversation without one.
  6. `naota --project X "..."` sends the `project` field; without it no field is
     sent.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-cli-project-')
os.environ['BRAINS_DIR'] = tempfile.mkdtemp(prefix='naota-cli-project-brains-')

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    ...

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

_breaks = list()


def verify(label, predicate, specifics='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + ('' if predicate else f'  [{str(specifics)[:300]!r}]')
    )
    if not predicate:
        _breaks.append(label)


RULE_val = 'START WITH LABEL [EXECUTION BLOCK]'

# == fakes ==
PROMPTS_val = list()  # the system prompt every engine call saw, in order


class FakeClaude:
    def __init__(self, **kw) -> None:
        self.system_prompt = kw.get('system_prompt') or ''
        self.cwd = kw.get('cwd')
        self.model = None
        self.session_id = None

    def reset_session(self) -> None:
        self.session_id = None

    async def query(self, prompt):
        PROMPTS_val.append(self.system_prompt)
        yield {
            'type': 'final',
            'content': 'ok',
            'session_id': 'fake-1',
            'tokens_in': 1,
            'tokens_out': 1,
            'cost_usd': 0,
        }


async def stub_interface_flow(prov, key, model, msgs, *a, **k):
    PROMPTS_val.append(msgs[0]['content'] if msgs and msgs[0].get('role') == 'system' else '')

    async def producer():
        yield {'type': 'text', 'content': 'ok'}

    return producer()


class Recorder:
    """Stand-in for the fast path and the adaptive context: counts calls, never
    takes the turn."""

    def __init__(self) -> None:
        self.calls = 0

    def prepare(self, *a, **k):
        self.calls += 1
        return SimpleNamespace(action='skip', system_prompt='')


async def _none_fn(*a, **k) -> None:
    return


async def _empty_fn(*a, **k):
    return ''


driver = {'kind': 'api'}


def _supplier(mcfg):
    if driver['kind'] == 'api':
        return ('deepseek', 'api', 'test-key', 'deepseek-chat')
    return ('anthropic-cli', 'cli', '', 'opus')


speedy, ADAPTIVE_val = Recorder(), Recorder()
main._FAST_PATH = speedy
main._get_adaptive_context = lambda: ADAPTIVE_val
main.claude_engine = lambda **kw: FakeClaude(**kw)
main._api_stream_mcp = stub_interface_flow
main._tg_compact_bg = lambda *a, **k: None
main._apply_mcp = lambda *a, **k: None
main._chat_provider = _supplier
main.usage_store.record = lambda *a, **k: None
main.channel_context.collect_turn_files = lambda *a, **k: []
main._schedule_cancel_action = _none_fn
main.learn_feature.enqueue = _none_fn
main._nhan_nuoi_tien_trinh = _empty_fn
main._canh_bao_hua_suong = _empty_fn

ch = TestClient(main.app, base_url='http://127.0.0.1:8080')
st_val = main.get_store()

fallback2 = str(main._default_brain_dir())
alternate = tempfile.mkdtemp(prefix='naota-cli-project-other-')
proc_id = st_val.create_project('Execution Block', brain='brain')
st_val.update_project(proc_id, instructions=RULE_val)
alternate_proc_id = st_val.create_project('Other brain project', brain=alternate)
st_val.update_project(alternate_proc_id, instructions='OTHER BRAIN RULE')


def dialog(path='/chat', **data):
    data.setdefault('message', 'write the weekly report')
    return ch.post(path, data=data)


def sess_id_of(key):
    return main._TG_SID_MAP.get(key) or (main._TG_SESS.get(key) or {}).get('sid')


def last_cue():
    return PROMPTS_val[-1] if PROMPTS_val else ''


# ------------------------------------ 1. API engine, CLI: the project
# attached after the first turn reaches the next turn
# ------------------------------------
driver['kind'] = 'api'
ret = dialog(session='late-api')
verify(
    'API/CLI: a turn before any project runs',
    ret.status_code == 200 and ret.json().get('ok'),
    ret.text,
)
verify('API/CLI: no project yet, no rule in the prompt', RULE_val not in last_cue())
sess_id = sess_id_of('cli:late-api')
st_val.set_project(sess_id, proc_id)  # what the dashboard's project panel does
dialog(session='late-api', message='and now?')
verify(
    'API/CLI: the turn after the conversation joined the project sees its rules',
    RULE_val in last_cue(),
    last_cue()[-300:],
)
dialog(session='late-api', message='once more')
verify('API/CLI: and the turn after that still does', RULE_val in last_cue())
st_val.set_project(sess_id, '')
dialog(session='late-api', message='out of the project')
verify(
    'API/CLI: taken out of the project, the rules leave the prompt too', RULE_val not in last_cue()
)

# ------------------------------------ 2. API engine, Telegram: same shell,
# same fix ------------------------------------
asyncio.run(main._tg_answer('hello', meta={'chat_id': '9001'}, channel='telegram'))
telegram_sess_id = sess_id_of('9001')
verify('API/Telegram: a stored session exists', bool(telegram_sess_id))
verify('API/Telegram: no project yet, no rule', RULE_val not in last_cue())
st_val.set_project(telegram_sess_id, proc_id)
asyncio.run(main._tg_answer('next', meta={'chat_id': '9001'}, channel='telegram'))
verify(
    "API/Telegram: the session's project rules reach the model",
    RULE_val in last_cue(),
    last_cue()[-300:],
)

# ------------------------------------ 3. Claude Code engine (guard: it
# already got the prompt every turn) ------------------------------------
driver['kind'] = 'cli'
dialog(session='late-claude')
st_val.set_project(sess_id_of('cli:late-claude'), proc_id)
dialog(session='late-claude', message='and now?')
verify("Claude/CLI: the session's project rules reach the model", RULE_val in last_cue())

# ------------------------------------ 4. `project` on POST /chat attaches the
# conversation before the first turn ------------------------------------
driver['kind'] = 'api'
ret = dialog(session='first-id', project=proc_id)
verify('project by id: 200', ret.status_code == 200 and ret.json().get('ok'), ret.text)
verify('project by id: the FIRST turn already sees the rules', RULE_val in last_cue())
verify(
    'project by id: the conversation is stored in the project',
    (st_val.get_session(sess_id_of('cli:first-id')) or {}).get('project_id') == proc_id,
)
dialog(session='first-id', message='no field this time')
verify(
    'project stays on the conversation for later turns without the field', RULE_val in last_cue()
)

ret = dialog(session='first-name', project='execution block')
verify(
    'project by name (case-insensitive): 200',
    ret.status_code == 200 and ret.json().get('ok'),
    ret.text,
)
verify(
    'project by name: stored in the right project',
    (st_val.get_session(sess_id_of('cli:first-name')) or {}).get('project_id') == proc_id,
)

ret = ch.post(
    '/chat/stream', data={'message': 'stream', 'session': 'first-stream', 'project': proc_id}
)
verify(
    '/chat/stream takes the field too',
    ret.status_code == 200 and '"response"' in ret.text,
    ret.text[:300],
)
verify(
    '/chat/stream: stored in the project',
    (st_val.get_session(sess_id_of('cli:first-stream')) or {}).get('project_id') == proc_id,
)

num = len(PROMPTS_val)
ret = dialog(session='bad-1', project='no-such-project')
verify('unknown project: 400', ret.status_code == 400 and 'no-such-project' in ret.text, ret.text)
ret = dialog(session='bad-2', project=alternate_proc_id)
verify('project of ANOTHER brain: 400 (its rules belong there)', ret.status_code == 400, ret.text)
ret = dialog(session='bad-3', project=alternate_proc_id, brain=alternate)
verify(
    'the same project with its own brain: 200',
    ret.status_code == 200 and ret.json().get('ok'),
    ret.text,
)
num = len(PROMPTS_val)
ret = dialog(session='bad-4', project=proc_id, brain='/no/such/brain/folder')
verify(
    'brain that does not exist: 400 (no fallback to the default brain)',
    ret.status_code == 400,
    ret.text,
)
Path(fallback2, 'agents').mkdir(parents=True, exist_ok=True)
Path(fallback2, 'agents', 'helper.md').write_text(
    '---\ntype: agent\nname: helper\n---\nHELPER\n', encoding='utf-8'
)
ret = dialog(session='bad-5', project=proc_id, agent='helper')
verify('project together with agent: 400', ret.status_code == 400, ret.text)
ret = ch.post('/chat/stream', data={'message': 'x', 'session': 'bad-6', 'project': 'nope'})
verify('/chat/stream checks before the stream opens: 400', ret.status_code == 400, ret.text)
verify('no rejected request ran a turn', len(PROMPTS_val) == num, (len(PROMPTS_val), num))
verify(
    'no rejected request created a stored conversation',
    not any(sess_id_of(f'cli:bad-{idx}') for idx in (1, 2, 4, 5, 6)),
)

ret = dialog(session='plain')
verify('no field: the old plain turn', ret.status_code == 200 and RULE_val not in last_cue())
verify(
    'no field: the conversation is in no project',
    not (st_val.get_session(sess_id_of('cli:plain')) or {}).get('project_id'),
)

# ------------------------------------ 5. Rotation after 12 h idle keeps the
# project (code 20) ------------------------------------


def elapsed_age(sess_id, secs) -> None:
    st_val._write(
        lambda conn: conn.execute(
            'UPDATE sessions SET updated_at = ? WHERE id = ?', (time.time() - secs, sess_id)
        )
    )


prior = sess_id_of('cli:first-id')
elapsed_age(prior, main._TG_CONV_IDLE_S + 60)
dialog(session='first-id', message='the next morning')
created2 = sess_id_of('cli:first-id')
verify(
    'idle 12 h: the conversation rotated to a new stored session',
    created2 and created2 != prior,
    (prior, created2),
)
verify(
    'idle 12 h: the new session keeps the project',
    (st_val.get_session(created2) or {}).get('project_id') == proc_id,
)
verify('idle 12 h: and the rules still reach the model', RULE_val in last_cue())
verify(
    'idle 12 h: the old session keeps its project too',
    (st_val.get_session(prior) or {}).get('project_id') == proc_id,
)

prior = sess_id_of('cli:plain')
elapsed_age(prior, main._TG_CONV_IDLE_S + 60)
dialog(session='plain', message='the next morning')
created2 = sess_id_of('cli:plain')
verify(
    'rotation without a project: the new session is in no project',
    created2 != prior and not (st_val.get_session(created2) or {}).get('project_id'),
)

vanished = st_val.create_project('Short lived', brain='brain')
dialog(session='gone', project=vanished)
prior = sess_id_of('cli:gone')
st_val.delete_project(vanished)
st_val._write(
    lambda conn: conn.execute('UPDATE sessions SET project_id = ? WHERE id = ?', (vanished, prior))
)
elapsed_age(prior, main._TG_CONV_IDLE_S + 60)
dialog(session='gone', message='later')
verify(
    'rotation does not revive a deleted project',
    not (st_val.get_session(sess_id_of('cli:gone')) or {}).get('project_id'),
)

elapsed_age(telegram_sess_id, main._TG_CONV_IDLE_S + 60)
asyncio.run(main._tg_answer('good morning', meta={'chat_id': '9001'}, channel='telegram'))
telegram_created = sess_id_of('9001')
verify(
    'Telegram idle 12 h: rotated and kept the project',
    telegram_created != telegram_sess_id
    and (st_val.get_session(telegram_created) or {}).get('project_id') == proc_id,
    (telegram_sess_id, telegram_created),
)

# ------------------------------------ 6. Fast path: skipped for a project
# with rules, offered otherwise ------------------------------------
speedy.calls = 0
dialog(session='first-id', message='hi')
verify('project with rules: the fast path is not offered', speedy.calls == 0, speedy.calls)
dialog(session='plain', message='hi')
verify('no project: the fast path is still offered', speedy.calls == 1, speedy.calls)
EMPTY = st_val.create_project('No rules', brain='brain')
dialog(session='norules', project=EMPTY)
verify('project without rules: the fast path is still offered', speedy.calls == 2, speedy.calls)

_code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
verify(
    'CANARY: the dashboard API Phase 8 base carries the project instructions',
    '_project_block(_row0.get("project_id") or "", chi_huong_dan=True)' in _code_text,
)
verify(
    'CANARY: both dashboard fast-path offers check the project',
    _code_text.count('not _project_has_rules(_row0.get("project_id") or "")') == 2,
)

# ------------------------------------ 7. The CLI client: --project sends the
# field ------------------------------------
sys.path.insert(0, str(ROOT / 'cli'))
import naota_cli.__main__ as cli_main  # noqa: E402
import naota_cli.commands as cli_cmd  # noqa: E402

_observed = dict()
_initial_value_hoi, _initial_value_dialog = cli_main.cmd.hoi, cli_main.cmd.chat
cli_main.cmd.hoi = (
    lambda args, cau, session='': _observed.update(cau=cau, project=getattr(args, 'project', None))
    or 0
)
cli_main.cmd.chat = lambda args: _observed.update(chat_project=getattr(args, 'project', None)) or 0
cli_main.main(['--project', 'Execution Block', 'write the report'])
verify(
    '--project before the question: the value goes to the option, not into the question',
    _observed.get('project') == 'Execution Block' and _observed.get('cau') == 'write the report',
    _observed,
)
cli_main.main(['chat', '--project', 'p1'])
verify('naota chat --project keeps the project', _observed.get('chat_project') == 'p1', _observed)
cli_main.main(['--project', 'p2', 'chat'])
verify('naota --project X chat keeps the project', _observed.get('chat_project') == 'p2', _observed)
cli_main.cmd.hoi, cli_main.cmd.chat = _initial_value_hoi, _initial_value_dialog


class _FakeClient:
    sent = list()

    def post(self, path, data):
        _FakeClient.sent.append((path, dict(data)))
        return {'ok': True, 'text': 'ok'}


cli_cmd._client = lambda args: _FakeClient()
cli_cmd.sys.stderr.isatty = lambda: False
cli_cmd.r.tra_loi = lambda *a, **k: None
cli_cmd.r.duong_chay = lambda *a, **k: None
cli_cmd.hoi(cli_main._parser().parse_args(['-q', '--project', 'p3']), 'q')
cli_cmd.hoi(cli_main._parser().parse_args(['-q']), 'q')
verify(
    '--project is sent as the `project` form field of /chat',
    _FakeClient.sent and _FakeClient.sent[0][1].get('project') == 'p3',
    _FakeClient.sent,
)
verify(
    'without --project no `project` field is sent',
    len(_FakeClient.sent) == 2 and 'project' not in _FakeClient.sent[1][1],
    _FakeClient.sent,
)

print('')
if _breaks:
    print(f'FAIL {len(_breaks)}: ' + '; '.join(_breaks))
    raise SystemExit(1)
print('ALL PASS')
