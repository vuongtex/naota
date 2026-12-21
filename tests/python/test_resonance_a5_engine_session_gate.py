"""Resonance A5 on current main: the REAL work and review engine over a FAKE SDK, plus an old session store being upgraded.

Run it with `python tests/run.py resonance_a5_engine_session_gate`.

Nothing here needs a model, the Claude CLI or a sign-in. It covers two spots where main moved
underneath A5 while no Resonance file changed:

1. `claude_sdk_engine._mcp_servers`: a session with `allowed_tools` now receives plugin tools
   whenever that list NAMES `mcp__naota-plugins__<name>`. `main._resonance_engine` builds an A5
   background turn with an empty folder, a strict empty MCP, `allowed_tools` holding a single
   sentinel name that matches no tool, a swap to the background model, `strip_tools` and
   `pick_text_only_link`. This file walks EXACTLY that path for the work and the review system
   prompts, replaces `ClaudeSDKClient` with a fake that captures the real `options` the engine
   passes to the SDK, and asserts: no hub, no plugins, no native tools, a `can_use_tool` gate
   that refuses every tool call, no fallback chain and no quiet provider switch. As a control, a
   session that names a REAL plugin tool does get the plugin server, which shows the check
   would notice an A5 leak.
2. `sessions`: the `cli_session_history` table arrived and `set_cli_session_id` writes to it.
   A store from before that change (no such table) must open and upgrade while keeping the
   agent's session row (channel `agent:<slug>`, where A5 reads its identity). CI fetches a
   single shallow base commit, so the old store is produced by dropping exactly the new table;
   that is the only schema difference the change made to `sessions.py`.
"""

import _paths  # noqa: F401  - puts server/ on sys.path
import asyncio
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

STATE_DIR = tempfile.mkdtemp(prefix='naota-a5-engine-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR
CLAUDE_SONNET = {'provider': 'anthropic-cli', 'model': 'sonnet'}
START_SETTINGS = {'model': {'auxiliary': CLAUDE_SONNET, 'main': CLAUDE_SONNET}, 'setup_done': True}
Path(STATE_DIR, 'settings.json').write_text(json.dumps(START_SETTINGS), encoding='utf-8')

import main  # noqa: E402
import aux_engine  # noqa: E402
from plugins_host import PLUGIN_SERVER, granted_plugin_tools, plugin_tools  # noqa: E402
from resonance import REVIEW_SYSTEM  # noqa: E402
from sessions import SessionStore  # noqa: E402
from workflow_chat import persona_cua_phien  # noqa: E402
import claude_agent_sdk  # noqa: E402
from claude_agent_sdk import PermissionResultDeny, ResultMessage  # noqa: E402
import claude_cli  # noqa: E402
from claude_sdk_engine import ClaudeSDK  # noqa: E402

SENTINEL = 'naota_reply_policy_khong_cong_cu'
NATIVE_TOOLS = (
    'Bash',
    'Write',
    'Edit',
    'Read',
    'WebFetch',
    'WebSearch',
    'Task',
    'Skill',
    'NotebookEdit',
)
AGENT_CHANNEL = 'agent:nguoi-lam-tom-tat'
SESSION_COLUMNS = 'SELECT id, brain, channel, cli_session_id, created_at FROM sessions ORDER BY id'
HISTORY_TABLE_EXISTS = "SELECT 1 FROM sqlite_master WHERE name='cli_session_history'"

failures = []
# The ClaudeAgentOptions each fake client was built with, oldest first.
captured_options = []


def check(name, cond, extra=''):
    detail = f' ({extra})' if extra and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + detail)
    if not cond:
        failures.append(name)


async def _do_nothing(*_args):
    return None


class FakeSDKClient:
    """Takes the place of ClaudeSDKClient: never spawns `claude`, keeps the options, answers once."""

    connect = query = interrupt = disconnect = _do_nothing

    def __init__(self, options=None):
        captured_options.append(options)

    def receive_response(self):
        async def single_result():
            yield ResultMessage(
                subtype='success',
                duration_ms=1,
                duration_api_ms=1,
                is_error=False,
                num_turns=1,
                session_id='s-fake',
                result='BAN_CHU',
            )

        return single_result()


def run_query(engine, prompt='x'):
    async def gather_events():
        return [event async for event in engine.query(prompt)]

    return asyncio.run(gather_events())


def names_a_leak_could_use(plugin_names):
    """Every shape of tool name that could slip through: native, hub, plugin (full, bare, server)."""
    if not plugin_names:
        return ['Bash']
    plugin = plugin_names[0]
    hub_and_plugin = [
        'mcp__naota__naota_goal',
        'mcp__naota__pos_order',
        f'mcp__naota-plugins__{plugin}',
        plugin,
        'mcp__naota-plugins',
    ]
    return list(NATIVE_TOOLS) + hub_and_plugin


def refused_by_gate(options, names):
    """The names, in order, that the `can_use_tool` gate answers with a deny."""
    refused = []
    for name in names:
        verdict = asyncio.run(options.can_use_tool(name, {}, None))
        if isinstance(verdict, PermissionResultDeny):
            refused.append(name)
    return refused


def turn_answered_in_text(events, options_seen_before):
    finals = [event for event in events if event.get('type') == 'final']
    return (
        len(captured_options) == options_seen_before + 1
        and any(event.get('content') == 'BAN_CHU' for event in finals)
        and not any(event.get('type') == 'error' for event in events)
    )


def check_text_only_role(role, system_prompt, plugin_names):
    engine, info = main._resonance_engine(system_prompt, 'resonance')
    is_sdk = isinstance(engine, ClaudeSDK)
    check(
        f'{role}: engine Claude SDK, không chuỗi dự phòng',
        is_sdk and not isinstance(engine, aux_engine._FallbackChain),
        type(engine).__name__,
    )
    picked_as_chosen = (
        info.get('requested_provider') == 'anthropic-cli'
        and info.get('provider') == 'anthropic-cli'
        and info.get('model') == 'sonnet'
        and info.get('text_only') is True
    )
    check(
        f'{role}: đúng provider và model đã chọn, chỉ chữ',
        picked_as_chosen,
        json.dumps(info, ensure_ascii=False),
    )
    if not is_sdk:
        return

    options_seen_before = len(captured_options)
    events = run_query(engine)
    check(
        f'{role}: lượt chạy qua SDK giả, trả chữ, không lỗi',
        turn_answered_in_text(events, options_seen_before),
        json.dumps(events, ensure_ascii=False)[:300],
    )

    options = captured_options[-1]
    mcp_servers = getattr(options, 'mcp_servers', None)
    no_servers_strict = (
        isinstance(mcp_servers, dict)
        and not mcp_servers
        and getattr(options, 'strict_mcp_config', False) is True
    )
    check(
        f'{role}: không hub, không plugin (MCP rỗng, strict)',
        no_servers_strict,
        repr(mcp_servers)[:200],
    )
    gate_on = (
        list(options.allowed_tools or []) == [SENTINEL]
        and options.permission_mode == 'default'
        and options.can_use_tool is not None
    )
    check(f'{role}: chỉ tên canh gác trong allowed_tools, cổng từng lần gọi bật', gate_on)
    check(
        f'{role}: không nạp settings máy người dùng', not getattr(options, 'setting_sources', None)
    )
    natives_blocked = set(main.BOT_CAM_NATIVE) <= set(options.disallowed_tools or [])
    check(f'{role}: công cụ native bị cấm sẵn', natives_blocked, repr(options.disallowed_tools))

    probe_names = names_a_leak_could_use(plugin_names)
    refused = refused_by_gate(options, probe_names)
    check(
        f'{role}: cổng từ chối mọi lời gọi công cụ ({len(probe_names)} tên)',
        refused == probe_names,
        f'lọt: {sorted(set(probe_names) - set(refused))}',
    )


def check_control_session(plugin_names):
    """Only a session that NAMES a real plugin tool should make the SDK load the plugin server."""
    if not plugin_names:
        return
    control = claude_cli.claude_engine(
        system_prompt='x',
        cwd=STATE_DIR,
        tag='a5-ctl',
        allowed_tools=[f'mcp__{PLUGIN_SERVER}__{plugin_names[0]}'],
    )
    control.mcp_config = main._empty_mcp_file()
    control.mcp_strict = True
    run_query(control)
    loaded_servers = getattr(captured_options[-1], 'mcp_servers', None) or {}
    check(
        'đối chứng: nêu đích danh plugin thì có server plugin (cách kiểm thấy được rò rỉ)',
        PLUGIN_SERVER in loaded_servers,
    )


def check_no_silent_provider_switch():
    # With the background model's provider not ready, the swap would land on Claude instead,
    # so A5 has to refuse to run at all.
    unready_spec = {'provider': 'openrouter', 'model': 'khong/co-khoa'}
    with patch.object(aux_engine, 'read_spec', lambda settings=None: unready_spec):
        engine, info = main._resonance_engine(REVIEW_SYSTEM, 'resonance')
    check(
        'provider đã chọn chưa sẵn sàng: không chạy thay bằng provider khác',
        engine is None
        and info.get('text_only') is False
        and info.get('requested_provider') == 'openrouter',
        json.dumps(info, ensure_ascii=False),
    )


def check_engine_part():
    available_names = sorted(
        tool['fn'] for tool in plugin_tools('full', None, scope_vault=False)[0]
    )
    check('có plugin tool thật trên máy test (nếu A5 bị rò thì thấy được)', bool(available_names))
    check(
        'tên canh gác của A5 không cấp plugin tool nào', granted_plugin_tools([SENTINEL]) == set()
    )

    work_prompt = 'Bạn là trợ lý nguoi-lam-tom-tat. Soạn đúng bản được giao.'
    for role_label, system_prompt in (('vai làm', work_prompt), ('vai review', REVIEW_SYSTEM)):
        check_text_only_role(role_label, system_prompt, available_names)

    check_control_session(available_names)
    check_no_silent_provider_switch()


# ---- 1. The engine behind the work and review turns ----
with (
    patch.object(claude_agent_sdk, 'ClaudeSDKClient', FakeSDKClient),
    patch.object(ClaudeSDK, 'is_available', lambda self: True),
):
    check_engine_part()


# ---- 2. A store from before the history table gets upgraded ----
def read_store(db_path):
    """(history table present, session rows) as the raw database sees them."""
    with sqlite3.connect(db_path) as db:
        present = bool(db.execute(HISTORY_TABLE_EXISTS).fetchone())
        return present, db.execute(SESSION_COLUMNS).fetchall()


old_db = Path(STATE_DIR) / 'sessions-old.db'
first_store = SessionStore(db_path=old_db)
agent_session = first_store.create_session(
    brain='Brain Default',
    engine='cli',
    title='Phiên agent cũ',
    channel=AGENT_CHANNEL,
    cli_session_id='cli-cu-1',
)
web_session = first_store.create_session(
    brain='Brain Default', channel='web', cli_session_id='cli-web-1'
)
with sqlite3.connect(old_db) as db:
    db.execute('DROP TABLE cli_session_history')  # the one schema difference, nothing more
del first_store
had_history, rows_before = read_store(old_db)
check('kho kiểu cũ: không có bảng cli_session_history', not had_history)

reopened = SessionStore(db_path=old_db)
has_history, rows_after = read_store(old_db)
check('mã mới mở kho cũ: tạo bảng mới', has_history)
check(
    'dòng phiên cũ giữ nguyên (id, brain, kênh, phiên CLI, thời điểm tạo)',
    rows_before == rows_after and len(rows_after) == 2,
)
agent_row = reopened.get_session(agent_session) or {}
check(
    'phiên agent cũ vẫn ra đúng danh tính agent (nguồn danh tính A5)',
    persona_cua_phien(agent_row) == ('agent', 'nguoi-lam-tom-tat')
    and agent_row.get('brain') == 'Brain Default',
)
web_row = reopened.get_session(web_session) or {}
check('phiên web không thành phiên agent', persona_cua_phien(web_row) is None)

reopened.set_cli_session_id(agent_session, 'cli-moi-2')
with sqlite3.connect(old_db) as db:
    history = db.execute('SELECT cli_session_id, session_id FROM cli_session_history').fetchall()
    agent_now = db.execute(
        'SELECT channel, cli_session_id FROM sessions WHERE id=?', (agent_session,)
    ).fetchone()
check(
    'gắn phiên CLI mới: ghi lịch sử, dòng phiên giữ kênh agent',
    history == [('cli-moi-2', agent_session)] and agent_now == (AGENT_CHANNEL, 'cli-moi-2'),
    f'{history} {agent_now}',
)

verdict = 'OK' if not failures else 'FAIL'
print(f'\n{verdict}: {len(failures)} kiểm hỏng')
raise SystemExit(1 if failures else 0)
