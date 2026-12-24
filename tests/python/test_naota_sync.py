"""Naota Sync: what a coding agent does outside Naota lands in Naota's History by itself.

    python tests/run.py naota_sync -v      (offline, nothing leaves the machine)

Gate alone only stores what an outside agent decides to send. Naota Sync closes that gap: the script
`tools/naota-sync/naota_sync.py` is wired in as the Stop hook of Claude Code and as the notify program
of Codex, and pushes every finished turn to POST /chat/external (`chat_bridge.log_transcript`).

What this file pins down, part by part:

A. The server route. Turns go through the usual save path (History, the conversation log, the
   learning queue), one conversation per outside session, tagged with the Gate source block. No
   engine is started. Repeated turns are skipped by id, secrets are masked, malformed bodies get
   400, and a conversation the owner is typing in answers 409 so the turn is retried later.
B. The hook. It reads a transcript shaped like a real Claude Code one and keeps only what a person
   said and the final reply: tool traffic, sidechains, local command output and interrupts are
   dropped, slash commands come out as typed. It picks up where it stopped and holds turns that
   still wait for their reply. Codex notify sends one turn per call, queues while Naota is
   unreachable, and keeps calling the owner's earlier notify program.
C. install and uninstall rewrite ~/.claude/settings.json and ~/.codex/config.toml and give back
   whatever the owner had there.
D. Gate itself tells a coding agent about Naota Sync and hands it a ready command with a narrow token.
"""

from _paths import ROOT, SERVER, ui_label  # noqa: E402,F401
import asyncio
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------- sandbox, before any import reads it
_state_dir = tempfile.mkdtemp(prefix='naota-sync-state-')
_fake_home = Path(tempfile.mkdtemp(prefix='naota-sync-home-'))
os.environ['NAOTA_STATE_DIR'] = _state_dir
os.environ.update(
    {
        'NAOTA_SYNC_HOME': str(_fake_home / '.naota-sync'),
        'NAOTA_SYNC_CLAUDE_SETTINGS': str(_fake_home / '.claude' / 'settings.json'),
        'NAOTA_SYNC_CODEX_CONFIG': str(_fake_home / '.codex' / 'config.toml'),
    }
)
os.environ.pop('NAOTA_SYNC_OFF', None)

import main  # noqa: E402
import chat_bridge  # noqa: E402
import mcp_hub  # noqa: E402
import sessions  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

red = []


def check(label, passed, detail=None):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + ('' if detail is None else f'  ({detail})'))
    red.append(label)


# ---------------------------------------------------------------- spies on the save path
class Spy:
    """Records what the save path hands to the conversation log and the learning queue."""

    def __init__(self):
        self.logged = []
        self.learned = []
        self.engine_starts = 0

    def log(self, brain, user_text, reply_text):
        self.logged.append((user_text, reply_text))

    async def learn(self, brain, sid, user_text, reply_text):
        self.learned.append(sid)

    def provider(self, *args, **kwargs):
        self.engine_starts += 1
        return ('openrouter', 'api', 'k', 'm')


spy = Spy()
main.cfgmod.gate_active = lambda: False
main.log_conversation = spy.log
main.learn_feature.enqueue = spy.learn
main._chat_provider = spy.provider

store = main.get_store()
store.create_session(brain='brain', engine='test', model='test', title='Chat that was here first')
http = TestClient(main.app, base_url='http://127.0.0.1:8080')


def send(payload):
    reply = http.post('/chat/external', json=payload)
    return reply.status_code, reply.json()


def turn(tid, prompt, answer):
    return {'id': tid, 'user': prompt, 'assistant': answer}


# ================================================================ A. the route
status, body = send({'check': True})
check(
    'route: a probe gets ok plus the two known sources and stores nothing',
    status == 200 and body.get('ok') and body.get('sources') == ['claude-code', 'codex'],
    body,
)

KEY_TAIL = 'QWERTYUIOPASDFGHJKLZXCVBNM98765'
first_batch = [
    turn('k1', 'Thêm bộ lọc theo ngày cho báo cáo tồn kho', 'Xong, bộ lọc nằm trên đầu bảng.'),
    turn('k2', f'Dùng khoá sk-ant-api03-{KEY_TAIL} để gọi thử', 'Đã gọi.'),
]
sessions_before = len(store.list_sessions(limit=100))
status, body = send(
    {'source': 'claude-code', 'session': 'cc-77', 'project': 'kho-hang', 'turns': first_batch}
)
check(
    'route: both turns of the first batch are stored',
    status == 200 and body.get('saved') == 2 and body.get('skipped') == 0,
    body,
)
cc_sid = body.get('id')
cc_row = store.get_session(cc_sid) or {}
check(
    'route: the outside session becomes exactly one new conversation',
    len(store.list_sessions(limit=100)) == sessions_before + 1,
)
check(
    'route: the title names the agent, the project and the opening prompt',
    cc_row.get('title', '').endswith(
        'Claude Code: kho-hang: Thêm bộ lọc theo ngày cho báo cáo tồn kho'
    ),
    cc_row.get('title'),
)
stored = store.get_messages(cc_sid)
check(
    'route: messages alternate prompt, reply, prompt, reply',
    [m['role'] for m in stored] == ['user', 'assistant'] * 2,
    [m['role'] for m in stored],
)
opening = stored[0]['content']
check(
    'route: the prompt is tagged so the dashboard reads it as coming from Claude Code',
    chat_bridge.nguon_cua(opening) == 'Claude Code',
    opening[:80],
)
check(
    'route: the tag makes clear the reply was written by the outside agent',
    'not by Naota' in opening,
)
check(
    'route: the reply is stored word for word',
    stored[1]['content'] == 'Xong, bộ lọc nằm trên đầu bảng.',
)
check(
    'route: a key typed into a prompt is masked but its kind still shows',
    KEY_TAIL not in stored[2]['content'] and 'sk-ant' in stored[2]['content'],
    stored[2]['content'],
)
check('route: each turn reached the conversation log', len(spy.logged) == 2, spy.logged)
check('route: each turn reached the learning queue', spy.learned.count(cc_sid) == 2, spy.learned)
check('route: storing a turn never starts an engine', spy.engine_starts == 0)
check(
    'route: the dashboard title hides the tag',
    sessions.title_from_message(opening) == 'Thêm bộ lọc theo ngày cho báo cáo tồn kho',
)

status, body = send(
    {
        'source': 'claude-code',
        'session': 'cc-77',
        'project': 'kho-hang',
        'turns': [*first_batch, turn('k3', 'chạy lại test', 'Xanh.')],
    }
)
check(
    'route: sending the batch again stores only the turn that is new',
    status == 200 and body.get('saved') == 1 and body.get('skipped') == 2 and body.get('id') == cc_sid,
    body,
)
check(
    'route: the new turn joins the same conversation',
    len(store.get_messages(cc_sid)) == 6,
    len(store.get_messages(cc_sid)),
)

status, body = send({'source': 'codex', 'session': 'cc-77', 'turns': [turn('c0', 'chào', '')]})
check(
    'route: the same session id from a different agent is kept apart',
    status == 200 and body.get('id') != cc_sid,
    body,
)
codex_sid = body.get('id')
check(
    'route: the Codex conversation is titled after Codex',
    'Codex: ' in (store.get_session(codex_sid) or {}).get('title', ''),
)
codex_msgs = store.get_messages(codex_sid)
check(
    'route: a turn without a written reply is still stored, with a note in its place',
    bool(codex_msgs) and 'Codex' in codex_msgs[-1]['content'],
    codex_msgs[-1:] if codex_msgs else None,
)

overflow = 777
status, body = send(
    {
        'source': 'codex',
        'session': 'long-one',
        'turns': [turn('L', 'y' * (chat_bridge.MAX_TRANSCRIPT_TEXT + overflow), 'ok')],
    }
)
long_prompt = store.get_messages(body['id'])[0].get('content', '')
check(
    'route: an oversized prompt is trimmed and marked rather than rejected',
    status == 200
    and f'{overflow} more characters' in long_prompt
    and len(long_prompt) < chat_bridge.MAX_TRANSCRIPT_TEXT + 600,
    len(long_prompt),
)

bad_bodies = {
    'a source Naota does not know': {'source': 'cursor', 'session': 's', 'turns': []},
    'a session id with spaces and slashes': {'source': 'codex', 'session': 'x y/z', 'turns': []},
    'turns that are not a list': {'source': 'codex', 'session': 's', 'turns': 'hello'},
    'more turns than allowed': {
        'source': 'codex',
        'session': 's',
        'turns': [{}] * (chat_bridge.MAX_TRANSCRIPT_TURNS + 1),
    },
}
for reason, payload in bad_bodies.items():
    status, body = send(payload)
    check(f'route: 400 for {reason}', status == 400 and not body.get('ok'), (status, body))

late_turn = {'source': 'claude-code', 'session': 'cc-77', 'turns': [turn('k4', 'q', 'a')]}
real_busy = chat_bridge._dang_chay
chat_bridge._dang_chay = lambda sid: sid == cc_sid
try:
    status, body = send(late_turn)
finally:
    chat_bridge._dang_chay = real_busy
check(
    'route: 409 while the owner is chatting in that very conversation',
    status == 409 and body.get('busy'),
    (status, body),
)
status, body = send(late_turn)
check(
    'route: the turn that got 409 is stored on the next try',
    status == 200 and body.get('saved') == 1,
    body,
)
check(
    'route: it sits under /chat, so a chat-scoped API token can call it',
    main.cfgmod.TOKEN_SCOPE_CHAT[0] == '/chat' and '/chat/external'.startswith('/chat/'),
)


# ================================================================ B. the hook script
_spec = importlib.util.spec_from_file_location(
    'naota_sync', ROOT / 'tools' / 'naota-sync' / 'naota_sync.py'
)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


class Wire:
    """Stands in for the network: forwards to the test client, or fails while `offline` is set."""

    def __init__(self):
        self.sent = []
        self.offline = False

    def __call__(self, cfg, payload):
        if self.offline:
            raise hook.SendError('cannot reach http://naota: refused')
        self.sent.append(payload)
        reply = http.post('/chat/external', json=payload)
        data = reply.json()
        if reply.status_code != 200:
            raise hook.SendError(f"HTTP {reply.status_code}: {data.get('error')}")
        return data

    def ids(self, index=0):
        return [t['id'] for t in self.sent[index]['turns']]


wire = Wire()
hook.post = wire


def record(kind, uid, content=None, **extra):
    """One JSONL line of a Claude Code transcript."""
    entry = {'type': kind, **extra}
    if uid is not None:
        entry['uuid'] = uid
    if content is not None:
        role = 'assistant' if kind == 'assistant' else 'user'
        entry['message'] = {'role': role, 'content': content}
    return json.dumps(entry, ensure_ascii=False)


def text(s):
    return {'type': 'text', 'text': s}


bash_call = {'type': 'tool_use', 'id': 'tool-9', 'name': 'Bash', 'input': {'command': 'git status'}}
slash = (
    '<command-name>/deploy</command-name>\n'
    '<command-message>deploy</command-message>\n'
    '<command-args>staging</command-args>'
)
session_log = [
    record('summary', None, summary='earlier work'),
    record('user', 'm0', 'Caveat: messages below were generated locally', isMeta=True),
    record('user', 'q1', 'Gửi email xác nhận khi khách đặt lịch'),
    record('assistant', 'r1', [text('Để em đọc mã gửi mail đã.'), bash_call]),
    record(
        'user',
        'tr1',
        [{'type': 'tool_result', 'tool_use_id': 'tool-9', 'content': 'mailer.py'}],
        toolUseResult={'stdout': 'mailer.py'},
    ),
    record('assistant', 'r2', [text('Đã thêm email xác nhận vào bước đặt lịch.')]),
    record('assistant', 'r3', [text('Kiểm tay thấy thư tới đủ.')]),
    record('user', 'side1', 'helper task', isSidechain=True),
    record('assistant', 'side2', [text('helper result')], isSidechain=True),
    record('user', 'q2', slash),
    record('assistant', 'r4', [text('Đã đưa lên staging.')]),
    record('user', 'q-local', '<local-command-stdout>done</local-command-stdout>'),
    record('user', 'q-stop', '[Request interrupted by user]'),
    record('user', 'q3', [text('Màn hình báo lỗi'), {'type': 'image', 'source': {}}]),
    record('assistant', 'r5', [bash_call]),
]

parsed = hook.parse_claude(session_log)
check(
    'parse: only real prompts survive (no meta, tool result, sidechain, local output, interrupt)',
    [t['id'] for t in parsed] == ['q1', 'q2', 'q3'],
    [t['id'] for t in parsed],
)
check(
    'parse: the reply is what came after the last tool call, not the warm-up line',
    parsed[0]['assistant']
    == 'Đã thêm email xác nhận vào bước đặt lịch.\n\nKiểm tay thấy thư tới đủ.',
    parsed[0]['assistant'],
)
check(
    'parse: a slash command reads as the owner typed it',
    parsed[1]['user'] == '/deploy staging',
    parsed[1]['user'],
)
check(
    'parse: an attached picture is noted in the prompt',
    parsed[2]['user'].endswith('[1 image(s) attached]'),
    parsed[2]['user'],
)
check(
    'parse: a turn that stopped on a tool call has no reply yet',
    parsed[2]['assistant'] == '',
    parsed[2],
)

project_dir = _fake_home / 'code' / 'booking-site'
project_dir.mkdir(parents=True)
log_file = _fake_home / 'session.jsonl'
log_file.write_text('\n'.join(session_log) + '\n', encoding='utf-8')


def append(*lines):
    with log_file.open('a', encoding='utf-8') as fh:
        fh.write(''.join(ln + '\n' for ln in lines))


def fire_stop_hook(session='cc-hook'):
    event = {
        'session_id': session,
        'transcript_path': str(log_file),
        'cwd': str(project_dir),
        'hook_event_name': 'Stop',
    }
    real_stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(event))
    try:
        return hook.main(['claude'])
    finally:
        sys.stdin = real_stdin


def forget_last_failure():
    saved = hook.read_json(hook.STATE, {})
    saved.pop('last_fail', None)
    hook.write_json(hook.STATE, saved)


hook.write_json(hook.CONFIG, {'url': 'http://naota', 'token': 'jvs_x'})
check('hook: a normal Stop run exits 0', fire_stop_hook() == 0)
check(
    'hook: answered turns go out, the one still waiting for a reply stays home',
    len(wire.sent) == 1 and wire.ids() == ['q1', 'q2'],
    wire.sent,
)
check(
    'hook: the project name is taken from the working folder',
    wire.sent and wire.sent[0]['project'] == 'booking-site',
)

append(record('assistant', 'r6', [text('Đã đọc ảnh, lỗi do thiếu quyền, sửa rồi.')]))
wire.sent.clear()
fire_stop_hook()
check(
    'hook: the next run sends only the held turn, now with its reply',
    len(wire.sent) == 1
    and [(t['id'], t['assistant']) for t in wire.sent[0]['turns']]
    == [('q3', 'Đã đọc ảnh, lỗi do thiếu quyền, sửa rồi.')],
    wire.sent,
)
wire.sent.clear()
fire_stop_hook()
check('hook: with nothing new it sends nothing', not wire.sent, wire.sent)

append(record('user', 'q4', 'tắt chế độ bảo trì'), record('assistant', 'r7', [text('Đã tắt.')]))
wire.offline = True
fire_stop_hook()
wire.offline = False
check(
    'hook: Naota unreachable, the hook stays quiet and writes the reason to its log',
    'refused' in hook.LOG.read_text(encoding='utf-8'),
)
fire_stop_hook()
check('hook: inside the back-off window it does not try again', not wire.sent, wire.sent)
forget_last_failure()
fire_stop_hook()
check(
    'hook: once the back-off is over the waiting turn goes out',
    wire.sent and wire.sent[-1]['turns'][0]['id'] == 'q4',
    wire.sent,
)

wire.sent.clear()
plain_cfg = hook.read_json(hook.CONFIG, {})
hook.write_json(hook.CONFIG, dict(plain_cfg, exclude=[str(_fake_home / 'code')]))
append(record('user', 'q5', 'mật khẩu nội bộ'), record('assistant', 'r8', [text('ok')]))
fire_stop_hook()
check('hook: work inside an excluded folder never leaves the machine', not wire.sent, wire.sent)
hook.write_json(hook.CONFIG, plain_cfg)


def codex_event(turn_id):
    return json.dumps(
        {
            'type': 'agent-turn-complete',
            'thread-id': 'thread-42',
            'turn-id': turn_id,
            'cwd': str(project_dir),
            'input-messages': ['Thêm test cho phần tính phí ship'],
            'last-assistant-message': 'Đã thêm 4 test, chạy xanh.',
        },
        ensure_ascii=False,
    )


def codex_queue():
    return hook.read_json(hook.STATE, {}).get('codex_pending')


wire.sent.clear()
check('codex: the notify call exits 0', hook.main(['codex', codex_event('t-1')]) == 0)
check(
    'codex: the turn is sent under its thread id with the final message as the reply',
    wire.sent
    and wire.sent[0]['source'] == 'codex'
    and wire.sent[0]['session'] == 'thread-42'
    and wire.sent[0]['turns'][0]['assistant'] == 'Đã thêm 4 test, chạy xanh.',
    wire.sent,
)
wire.offline = True
hook.main(['codex', codex_event('t-2')])
wire.offline = False
check('codex: a turn is queued while Naota is unreachable', len(codex_queue() or []) == 1)
forget_last_failure()
wire.sent.clear()
hook.main(['codex', codex_event('t-3')])
check(
    'codex: the queued turn rides along with the next one',
    wire.sent and wire.ids() == ['t-2', 't-3'],
    wire.sent,
)
check('codex: the queue is empty afterwards', not codex_queue())
check(
    'codex: broken JSON or an unrelated event type still exits 0',
    hook.main(['codex', '{oops']) == 0 and hook.main(['codex', json.dumps({'type': 'other'})]) == 0,
)


# ================================================================ C. install / uninstall
OWNER_HOOK = 'echo turn finished'
hook.CLAUDE_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
hook.CLAUDE_SETTINGS.write_text(
    json.dumps(
        {
            'model': 'sonnet',
            'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': OWNER_HOOK}]}]},
        }
    ),
    encoding='utf-8',
)
OWNER_NOTIFY = 'notify = ["notify-send", "Codex"]'
hook.CODEX_CONFIG.parent.mkdir(parents=True, exist_ok=True)
hook.CODEX_CONFIG.write_text(
    'model = "gpt-5.5"\n'
    + OWNER_NOTIFY
    + '\n\n[mcp_servers.naota]\nurl = "x"\nnotify = "inside a table"\n',
    encoding='utf-8',
)


def stop_hook_commands():
    data = json.loads(hook.CLAUDE_SETTINGS.read_text(encoding='utf-8'))
    return data, [h['command'] for group in data['hooks']['Stop'] for h in group['hooks']]


def saved_config():
    return json.loads(hook.CONFIG.read_text(encoding='utf-8'))


wire.offline = True
refused = hook.main(['install', '--url', 'http://wrong', '--token', 't'])
wire.offline = False
check(
    'install: an address or token Naota rejects stops the install before any file changes',
    refused == 1 and 'naota_sync.py' not in hook.CLAUDE_SETTINGS.read_text(encoding='utf-8'),
)
check(
    'install: succeeds',
    hook.main(['install', '--url', 'http://naota/', '--token', 'jvs_abc']) == 0,
)
cfg = saved_config()
check(
    'install: the url (without its slash) and the token are written to the config',
    cfg.get('url') == 'http://naota' and cfg.get('token') == 'jvs_abc',
    cfg,
)
if os.name != 'nt':
    check(
        'install: only the owner can read the config (600)',
        oct(hook.CONFIG.stat().st_mode & 0o777) == '0o600',
    )
check('install: the script is copied beside its config', hook.INSTALLED_SCRIPT.is_file())
settings, commands = stop_hook_commands()
check(
    "install: Claude Code gets one Stop hook of ours, the owner's hook and model stay",
    settings.get('model') == 'sonnet'
    and OWNER_HOOK in commands
    and sum('naota_sync.py' in c for c in commands) == 1,
    commands,
)
check(
    'install: settings.json is backed up first',
    hook.CLAUDE_SETTINGS.with_name('settings.json.bak').is_file(),
)
codex_toml = hook.CODEX_CONFIG.read_text(encoding='utf-8')
top_line = codex_toml.splitlines()[0]
check(
    'install: Codex notify is a top-level key pointing at the script in codex mode',
    top_line.startswith('notify = [') and 'naota_sync.py' in top_line and '"codex"]' in top_line,
    codex_toml,
)
check(
    "install: the owner's notify line is replaced, the table key and the model are untouched",
    '"notify-send"' not in codex_toml
    and 'notify = "inside a table"' in codex_toml
    and 'model = "gpt-5.5"' in codex_toml,
    codex_toml,
)
check(
    "install: the owner's notify program is remembered so it keeps being called",
    cfg.get('codex_chain') == ['notify-send', 'Codex'],
    cfg,
)
try:
    import tomllib
except ImportError:
    tomllib = None
if tomllib is not None:
    try:
        tomllib.loads(codex_toml)
        check('install: config.toml still parses as TOML', True)
    except Exception as exc:  # noqa: BLE001
        check('install: config.toml still parses as TOML', False, exc)

hook.main(['install', '--url', 'http://naota', '--token', 'jvs_abc'])
_, commands = stop_hook_commands()
check(
    'install again: still a single hook of ours',
    sum('naota_sync.py' in c for c in commands) == 1,
)
check(
    'install again: still a single notify, and the remembered program is not lost',
    hook.CODEX_CONFIG.read_text(encoding='utf-8').count('naota_sync.py') == 1
    and saved_config().get('codex_chain') == ['notify-send', 'Codex'],
)

hook.main(['uninstall'])
settings, commands = stop_hook_commands()
check("uninstall: only the owner's Stop hook is left", commands == [OWNER_HOOK], settings)
restored = hook.CODEX_CONFIG.read_text(encoding='utf-8')
check(
    "uninstall: Codex notify points at the owner's program again",
    'naota_sync.py' not in restored and restored.startswith(OWNER_NOTIFY),
    restored,
)


# ================================================================ D. Gate offers Naota Sync
gate_info = {'source': 'Claude Code'}
hub_loop = asyncio.new_event_loop()
asyncio.set_event_loop(hub_loop)


def rpc(method, params=None, mode='full', gate=gate_info, rid=1):
    message = {'jsonrpc': '2.0', 'id': rid, 'method': method}
    if params is not None:
        message['params'] = params
    return hub_loop.run_until_complete(mcp_hub._handle_one(message, mode, gate=gate))['result']


hello = rpc('initialize', {'protocolVersion': '2025-06-18'}).get('instructions') or ''
check(
    'gate: initialize tells the outside agent to offer Naota Sync once',
    'naota_sync_setup' in hello
    and '~/.naota-sync/config.json' in hello
    and 'ask the owner once' in hello,
    hello[:200],
)
check(
    "gate: Naota's own engines are not given those instructions",
    'instructions' not in rpc('initialize', {}, gate=None),
)


def tool_names(mode):
    return [t['name'] for t in rpc('tools/list', mode=mode, rid=2)['tools']]


check(
    'gate: the setup tool is listed at Draft and at Full',
    all('naota_sync_setup' in tool_names(m) for m in ('auto', 'full')),
)
check(
    'gate: the setup tool is hidden at Read only, because it creates a token',
    'naota_sync_setup' not in tool_names('suggest'),
)


def run_setup(arguments, mode='full'):
    result = rpc(
        'tools/call', {'name': 'naota_sync_setup', 'arguments': arguments}, mode=mode, rid=3
    )
    return result['content'][0]['text'], result['isError']


def sync_tokens():
    return [t for t in main.cfgmod.list_api_tokens() if t.get('scope') == 'sync']


def set_domain(value):
    settings_now = main.cfgmod.read_settings()
    settings_now.setdefault('domain', {})['custom'] = value
    main.cfgmod.write_settings(settings_now)


def as_json(reply_text, failed):
    return {} if failed else json.loads(reply_text)


set_domain('')
os.environ.pop('DOMAIN_NAME', None)
reply, failed = run_setup({})
check(
    'setup: with no known public address it asks for naota_url and creates no token',
    failed and 'naota_url' in reply and not sync_tokens(),
    reply,
)
reply, failed = run_setup({'naota_url': 'javascript:alert(1)'})
check('setup: a naota_url that is not http or https is refused', failed, reply)

set_domain('naota.example.com')
reply, failed = run_setup({})
plan = as_json(reply, failed)
command = plan.get('command', '')
check(
    'setup: the address is taken from the domain saved in Settings',
    '--url https://naota.example.com ' in command,
    reply[:300],
)
check(
    'setup: a single shell line downloads the script and runs install',
    command.startswith('curl -fsSL https://raw.githubusercontent')
    and 'naota_sync.py install' in command
    and plan.get('shell') == 'sh',
    command,
)
minted = command.split('--token ')[-1].strip()
check(
    'setup: the new token has the sync scope and is named after the agent',
    [t['name'] for t in sync_tokens()] == ['Naota Sync (Claude Code)'],
)
check(
    'setup: that token is accepted on /chat/external',
    bool(main.cfgmod.verify_api_token(minted, '/chat/external')),
)
for other in ('/chat', '/chat/jobs', '/sessions', '/sessions/x', '/chat/external/x', '/auth/tokens'):
    check(
        f'setup: that token is refused on {other}',
        not main.cfgmod.verify_api_token(minted, other),
    )
check(
    'setup: the agent is told not to print the token back',
    'Do not repeat the token' in plan.get('how', ''),
)

reply, failed = run_setup({'system': 'Windows', 'naota_url': 'https://my.naota.vn/'})
plan = as_json(reply, failed)
check(
    'setup: Windows gets a PowerShell line, the given naota_url wins and drops its slash',
    plan.get('shell') == 'powershell'
    and plan['command'].startswith('irm ')
    and '--url https://my.naota.vn --token' in plan['command'],
    reply[:300],
)
gate_info['base_url'] = 'https://gate.example.net'
reply, failed = run_setup({})
check(
    'setup: the address Gate was reached on beats what the server guesses (naota.gate 2.2.3+)',
    '--url https://gate.example.net --token' in as_json(reply, failed).get('command', ''),
    reply[:300],
)
reply, failed = run_setup({'naota_url': 'https://ai-said.example.org'})
check(
    'setup: an address the agent passes in still beats both',
    '--url https://ai-said.example.org --token' in reply,
    reply[:300],
)
del gate_info['base_url']
reply, failed = run_setup({}, mode='suggest')
check(
    'setup: called at Read only it refuses and says which level is needed',
    failed and f'ERROR: naota_sync_setup needs the "{ui_label("cs.cn_perm_safe", "en")}" or'
    f' "{ui_label("cs.cn_perm_full", "en")}" level.' in reply,
    reply,
)

real_list = main.cfgmod.list_api_tokens
main.cfgmod.list_api_tokens = lambda: [{'scope': 'sync'}] * chat_bridge.MAX_SYNC_TOKENS
try:
    reply, failed = run_setup({})
finally:
    main.cfgmod.list_api_tokens = real_list
check(
    'setup: at the sync token limit it refuses and points to the API tokens screen',
    failed
    and f"{ui_label('page.webhooks.label', 'en')} page" in reply
    and f'"{ui_label("cs.ac_tk_head", "en")}" tab' in reply,
    reply,
)


def i18n_has(key, lang):
    table = json.loads((ROOT / 'dashboard' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
    return key in table


check(
    'dashboard: the sync scope has a label in the console and in vi/en',
    'cs.tk_scope_sync' in (ROOT / 'dashboard' / 'console.js').read_text(encoding='utf-8')
    and i18n_has('cs.tk_scope_sync', 'vi')
    and i18n_has('cs.tk_scope_sync', 'en'),
)
check(
    'script: the hook script contains no em dash',
    chr(0x2014)
    not in (ROOT / 'tools' / 'naota-sync' / 'naota_sync.py').read_text(encoding='utf-8'),
)

print()
print('ALL PASS' if not red else f'{len(red)} FAIL: {red}')
raise SystemExit(1 if red else 0)
