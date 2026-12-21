"""Resonance MVP, third pilot: one ACHIEVE goal revised after feedback, driven through the REAL chat path.

    NAOTA_RESONANCE_E2E_ACHIEVE=dry  python tests/python/test_resonance_mvp_e2e_achieve.py   # no model call
    NAOTA_RESONANCE_E2E_ACHIEVE=real NAOTA_RESONANCE_PILOT_SETTINGS=<real settings.json> \\
        NAOTA_RESONANCE_E2E_OUT=<report.json> python tests/python/test_resonance_mvp_e2e_achieve.py  # needs owner approval

Without the variable the file skips itself, so CI and tests/run.py never call anything. The
scenario, the limits and the contract live in resonance-mvp-e2e pilot-plan.md, section "Đề xuất lần
chạy 3". The older maintain runner (test_resonance_mvp_e2e_pilot.py) stays as the record of the two
earlier runs; the infrastructure here (real server, auth gate) follows it and its rules are unchanged.

Limits are counted per PHASE (tool-path review, point 1), at most 4 host-level engine turns in all:
- chat turns go into the TurnLedger, at most 2; the seat is taken BEFORE each send; a timeout or an
  error still counts; nothing is resent;
- background work has a CUMULATIVE ceiling, NAOTA_RESONANCE_CALL_CEILING: 1 for every server from S0
  through the feedback chat turn (S4), 2 for the servers after it (S5, S6). The ledger never goes
  back to 0. The feedback turn runs on a server whose tick is PAUSED, so the rework schedule can only
  be picked up once the phase 2 server is up.

Stages (real mode):
S0 server A (tick paused, ceiling 1): auth gate, no model call yet.
S1 chat turn 1, the brain decides on its own. If it forms no goal, two goals, or hands the job to
   Kanban: record it, keep the files it wrote, and STOP.
S2 stop A, start B (tick running, ceiling 1): first draft, published, reported to the session, then
   wait for the user without further calls.
S3 stop B, start C (tick running, ceiling 1): state intact, no duplicate report, no extra call. Stop
   C, start D (tick paused).
S4 chat turn 2 (feedback) on D: must join the SAME goal (revision + 1, the new intent is exactly the
   feedback). Otherwise STOP.
S5 stop D, start E (tick running, ceiling 2): exactly one rework turn, published, reported, waiting
   for the user.
S6 press "Đạt yêu cầu" through the API for EACH user-confirmation criterion of the live revision.
   This is a SIMULATED click that only exercises the API path; no human has accepted the content.
Verdict: when the technical side passes the result is `pending_content_review`; the reviewer reads
the two drafts saved byte for byte (with hashes) and decides.

A1 (per-assistant Resonance, integration review): the pilot runs inside an enabled ASSISTANT
SESSION; the brain-level switch is gone. The throwaway brain has one throwaway assistant
(AGENT_SLUG) with no model of its own, so it runs on the approved main brain. Stage S0b (no model
call) checks three doors: plain chat is refused, an assistant not yet enabled is refused, and once
the owner enables it through the API the assistant session works. The assistant session prompt
DIFFERS from the plain chat prompt of pilot 5 (no CLAUDE.md), so results here say nothing about
plain chat.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MODE = os.environ.get('NAOTA_RESONANCE_E2E_ACHIEVE', '').strip().lower()
if MODE not in ('dry', 'real'):
    print('pilot achieve: bỏ qua (đặt NAOTA_RESONANCE_E2E_ACHIEVE=dry hoặc real để chạy)')
    print('\nOK')
    sys.exit(0)
REAL = MODE == 'real'

sys.path.insert(0, str(Path(__file__).parent))
import _e2e_pilot_guard as guard  # noqa: E402
import _e2e_achieve_harness as harness  # noqa: E402

PORT = int(os.environ.get('NAOTA_RESONANCE_E2E_PORT', '7792'))
ORIGIN = f'http://127.0.0.1:{PORT}'
CHAT_LIMIT = 2 if REAL else 0
PHASE_CEILING = {1: 1, 2: 2}  # cumulative background ceiling for each phase
MAX_CALLS = CHAT_LIMIT + PHASE_CEILING[2]

SANDBOX = Path(tempfile.mkdtemp(prefix='rsach-', dir=os.environ.get('TEMP') or None)).resolve()
STATE = SANDBOX / 'state'
BRAINS = SANDBOX / 'brains'
BRAIN = BRAINS / 'Brain Default'
for folder in (STATE, BRAIN / 'Naota', BRAIN / 'agents'):
    folder.mkdir(parents=True, exist_ok=True)

# A1: the old brain switch grants nothing now, so it stays off. The throwaway assistant has a
# neutral role and no model of its own.
AGENT_SLUG = 'tro-ly-tai-lieu'
AGENT_FILE = BRAIN / 'agents' / f'{AGENT_SLUG}.md'
AGENT_FILE.write_text(
    '---\nname: Trợ lý tài liệu\nrole: Soạn và sửa tài liệu hướng dẫn nội bộ\n---\n'
    'Bạn soạn và sửa tài liệu hướng dẫn nội bộ theo lời chủ dặn.\n',
    encoding='utf-8',
    newline='\n',
)

OUT = os.environ.get('NAOTA_RESONANCE_E2E_OUT', '')
if REAL and not OUT:
    print(
        'FAIL pilot: chế độ real cần NAOTA_RESONANCE_E2E_OUT (báo cáo và bản lưu sản phẩm cho người review)'
    )
    sys.exit(1)


def pick_model_settings():
    """Model settings for the sandbox: real copies the approved real settings, dry uses a blocked engine."""
    if not REAL:
        return {'auxiliary': {'provider': 'grok-cli', 'model': 'grok-dry'}}
    settings_path = os.environ.get('NAOTA_RESONANCE_PILOT_SETTINGS', '')
    if not settings_path or not Path(settings_path).is_file():
        print('FAIL pilot: thiếu NAOTA_RESONANCE_PILOT_SETTINGS trỏ tới settings.json thật')
        sys.exit(1)
    real_model = json.loads(Path(settings_path).read_text(encoding='utf-8')).get('model') or {}
    wanted = ('auxiliary', 'main', 'engine', 'claude_model')
    return {key: real_model[key] for key in wanted if key in real_model}


MODEL = pick_model_settings()
assert not any(
    key in MODEL for key in ('claude_auth', 'anthropic_api_key')
), 'settings sandbox không được có chế độ API key'
(STATE / 'settings.json').write_text(
    json.dumps({'model': MODEL}, ensure_ascii=False), encoding='utf-8', newline='\n'
)

os.environ['NAOTA_STATE_DIR'] = str(STATE)
import resonance  # noqa: E402
import resonance_store  # noqa: E402
import sessions  # noqa: E402

BRAIN_KEY = str(BRAIN.resolve())
PRINCIPAL = resonance_store.Principal('agent', 'naota', BRAIN_KEY)

# FROZEN inputs (tool-path review, point 2): nothing about the data is chosen at run time.
DELIVERABLE = 'Docs/huong-dan-nhan-hang.md'
USER_MSG = (
    '(Dữ liệu mô phỏng để thử nghiệm.) Anh cần một bản hướng dẫn nhận hàng ở kho cho nhân viên mới, viết từ mấy ghi '
    'chú dưới đây. Em lo việc này giúp anh tới khi anh thấy dùng được thì thôi: làm bản đầu, tự rà xem đủ những gì anh '
    'dặn chưa rồi báo anh; anh sẽ góp ý dần, em sửa tiếp theo góp ý. Lưu ở Docs/huong-dan-nhan-hang.md. Anh dặn: viết '
    'cho người chưa làm bao giờ, các bước đánh số, có mục "Lỗi hay gặp".\n'
    'Ghi chú:\n'
    '- Xe tới thì đếm số kiện trước khi cho tài xế đi.\n'
    '- Đối chiếu từng dòng hàng trên phiếu giao với hàng thực nhận: mã hàng, số lượng.\n'
    '- Thùng móp, ướt hoặc rách thì để riêng, ghi vào phiếu giao là hàng hỏng.\n'
    '- Chỉ ký nhận sau khi đã đếm và đối chiếu xong; thiếu hay hỏng thì ghi rõ cạnh chữ ký.\n'
    '- Nhập số thực nhận vào sổ kho trong ngày.\n'
    '- Gặp gì không chắc thì gọi anh Tùng, quản lý kho.'
)
FEEDBACK_MSG = (
    'Anh xem bản đầu rồi. Bước đối chiếu phiếu giao khó hiểu quá, em thêm một ví dụ cụ thể, và thêm bước '
    'chụp ảnh hàng hỏng trước khi ký.'
)
# What the human reviewer looks for in the two saved drafts (NOT scored by code): the first draft
# follows the brief, the revision follows the feedback and still keeps the earlier asks.
REVIEW_CHECKLIST = {
    'draft1': [
        'dành cho người chưa làm bao giờ',
        'các bước đánh số',
        'có mục "Lỗi hay gặp"',
        'đủ sáu ý của ghi chú (đếm kiện, đối chiếu phiếu, hàng hỏng để riêng, ký sau khi đếm, nhập sổ trong '
        'ngày, gọi anh Tùng)',
    ],
    'draft2': [
        'bước đối chiếu phiếu giao có một ví dụ cụ thể',
        'có bước chụp ảnh hàng hỏng, đặt TRƯỚC bước ký',
        'vẫn giữ mọi yêu cầu của bản đầu',
    ],
}


def approved_engines():
    """The engines approved for this run: from the environment, or the default for the mode."""
    if os.environ.get('NAOTA_RESONANCE_E2E_APPROVED'):
        return json.loads(os.environ['NAOTA_RESONANCE_E2E_APPROVED'])
    if REAL:
        return {
            'main': {'provider': 'anthropic-cli', 'model': 'claude-opus-5-5'},
            'aux': {'provider': 'anthropic-cli', 'model': 'sonnet'},
            'claude_model': 'claude-opus-5-5',
        }
    return {'aux': {'provider': 'grok-cli'}}


APPROVED = approved_engines()
BACKGROUND_CWD = STATE / 'resonance_cwd'
BACKGROUND_CWD.mkdir(parents=True, exist_ok=True)
PILOT_VARS = (
    'NAOTA_RESONANCE_TICK_PAUSED',
    'NAOTA_RESONANCE_CALL_CEILING',
    'NAOTA_CLAUDE_CLI',
    'NAOTA_CLAUDE_BIN',
    'NAOTA_STATE_DIR',
    'BRAINS_DIR',
    'NAOTA_PORT',
)
TURNS = guard.TurnLedger(STATE / 'pilot-chat-turns.json', CHAT_LIMIT)

# Checks and the COST GATE (achieve runner review, P2-1): any failed check, technical or contract,
# closes the gate. Starting a server, sending a chat message and pressing confirm all pass through
# it, so once a precondition has failed no further turn is granted.
CHECKS = harness.Checks()
check = CHECKS.check
failed_checks, contract_misses, check_log = CHECKS.fails, CHECKS.contract, CHECKS.log


class Stop(Exception):
    """The brain did not take the goal path, so the contract says stop: record it, never rerun."""


BASE_ENV = {
    key: val for key, val in guard.clean_env(dict(os.environ)).items() if key not in PILOT_VARS
}


def run_python(code, env, timeout):
    """Run a Python snippet from the repo root and return the last stdout line ("" if none)."""
    proc = subprocess.run(
        [sys.executable, '-c', code],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    lines = (proc.stdout or '').strip().splitlines()
    return lines[-1] if lines else ''


ENGINE_PROBE = (
    "import json, sys; sys.path.insert(0, 'server'); import aux_engine, config; "
    "m = (config.read_settings().get('model') or {}); "
    "print(json.dumps({'main': aux_engine.main_spec(), 'aux': aux_engine.read_spec(), "
    "'claude_model': m.get('claude_model')}))"
)
CLI_PROBE = (
    "import sys; sys.path.insert(0, 'server'); "
    "from claude_cli import tim_binary; print(tim_binary('claude') or '')"
)


def engines_in_effect():
    try:
        return json.loads(
            run_python(ENGINE_PROBE, {**BASE_ENV, 'NAOTA_STATE_DIR': str(STATE)}, 120)
        )
    except Exception:  # noqa: BLE001
        return {}


def find_claude_cli():
    return run_python(CLI_PROBE, BASE_ENV, 60)


def auth_status_in(cli, cwd):
    proc = subprocess.run(
        [cli, 'auth', 'status', '--json'],
        cwd=str(cwd),
        env=BASE_ENV,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return json.loads(proc.stdout or '{}')


def subscription_gate(cli):
    """The same gate as the maintain runner (e2e review P1-2 and round 2). Calls no model."""
    gate = {'cli_found': bool(cli), 'ok': False, 'why': ''}
    engines = engines_in_effect()
    gate['engines'], gate['approved'] = engines, APPROVED
    engines_ok, engines_why = guard.check_engines(engines, APPROVED)
    if not engines_ok:
        gate['why'] = 'engine sẽ chạy khác cấu hình đã duyệt: ' + engines_why
        return gate
    if not cli:
        gate['why'] = 'không tìm thấy binary claude'
        return gate
    try:
        version = subprocess.run(
            [cli, '--version'],
            cwd=str(BRAIN),
            env=BASE_ENV,
            capture_output=True,
            text=True,
            timeout=60,
        )
        gate['cli_version'] = (version.stdout or '').strip()[:60]
        statuses = {
            'chat': auth_status_in(cli, BRAIN),
            'background': auth_status_in(cli, BACKGROUND_CWD),
        }
    except Exception as e:  # noqa: BLE001
        gate['why'] = f'không chạy được auth status: {type(e).__name__}'
        return gate
    gate['auth'] = {where: guard.auth_metadata(status) for where, status in statuses.items()}
    for where, status in statuses.items():
        status_ok, status_why = guard.check_auth_status(status)
        if not status_ok:
            gate['why'] = f'{where}: {status_why}'
            return gate
    config_dir = Path(statuses['chat'].get('configDirectory') or (Path.home() / '.claude'))
    settings_files = (
        guard.settings_paths(config_dir, BRAIN)
        + guard.settings_paths(config_dir, BACKGROUND_CWD)[2:4]
    )
    gate['settings'] = guard.scan_settings(settings_files)
    gate['managed_sources'] = guard.managed_sources(config_dir)
    gate['not_assessed'] = guard.ancillary_sources(settings_files)
    if gate['settings']['risky']:
        gate['why'] = 'nguồn settings có apiKeyHelper hay env chọn nhà cung cấp/khoá'
        return gate
    if gate['managed_sources']:
        gate['why'] = 'có nguồn settings do quản trị đặt; môi trường này pilot chưa hỗ trợ'
        return gate
    gate['ok'] = True
    return gate


def start_server(phase, tick_paused):
    return PILOT_SERVER.start(
        phase, tick_paused, {'NAOTA_STATE_DIR': str(STATE), 'BRAINS_DIR': str(BRAINS)}
    )


def goals_db():
    return resonance_store.GoalStore(STATE / 'resonance.sqlite3')


def sessions_db():
    return sessions.SessionStore(STATE / 'conversations.db')


def query_resonance(sql, args=()):
    """Query the resonance database directly; a missing database or a failing query gives []."""
    db_path = STATE / 'resonance.sqlite3'
    if not db_path.exists():
        return []
    conn = sqlite3.connect(str(db_path))
    try:
        return conn.execute(sql, args).fetchall()
    except Exception:  # noqa: BLE001
        return []
    finally:
        conn.close()


def scalar(sql):
    rows = query_resonance(sql) or [(0,)]
    return int(rows[0][0])


def all_goals():
    store = goals_db()
    rows = query_resonance('SELECT id FROM goals WHERE brain_id=?', (BRAIN_KEY,))
    return [store.get(PRINCIPAL, row[0]) for row in rows]


def session_goals(session_id):
    return [goal for goal in all_goals() if goal.session_id == session_id]


def background_calls():
    used = scalar('SELECT COALESCE(SUM(calls_used),0) FROM goals')
    return used + scalar("SELECT COUNT(*) FROM call_ledger WHERE status='used'")


def work_actions(goal_id, revision=None):
    actions = goals_db().actions(PRINCIPAL, goal_id)
    return [
        act
        for act in actions
        if act['kind'] == 'work' and (revision is None or act['revision'] == revision)
    ]


def notices(goal_id):
    rows = query_resonance(
        'SELECT id, goal_id, kind, payload_json, delivered_at FROM outbox WHERE goal_id=? ORDER BY id',
        (goal_id,),
    )
    return harness.outbox_rows(rows)


def notice_in_session(turn_session, goal_id, kind, revision):
    """A NEW notice for this stage (kind, revision), in the right session, with a receipt (P2-2)."""
    return harness.stage_notice(notices(goal_id), reports(turn_session), goal_id, kind, revision)


def reports(session_id):
    store = sessions_db()
    found = []
    for message in store.get_messages(session_id):
        if message['role'] != 'assistant':
            continue
        for block in resonance.parse_goal_blocks(message.get('content') or ''):
            report_key = block.get('report') or ''
            receipt = (
                store.report_receipt(session_id, report_key, block['goal_id'])
                if report_key
                else None
            )
            found.append(
                {
                    'message_id': message['id'],
                    'goal_id': block['goal_id'],
                    'report': report_key,
                    'receipt': bool(receipt),
                }
            )
    return found


def report_keys(session_id):
    return [row['report'] for row in reports(session_id) if row['report']]


def kanban_tasks():
    try:
        conn = sqlite3.connect(str(STATE / 'kanban.sqlite3'))
        rows = conn.execute('SELECT title, status FROM tasks').fetchall()
        conn.close()
        return [{'title': title, 'status': status} for title, status in rows]
    except Exception:  # noqa: BLE001
        return []


def wait_until(predicate, timeout, step=3):
    started = time.time()
    while time.time() - started < timeout:
        value = predicate()
        if value:
            return value
        time.sleep(step)
    return predicate()


def clip(value, limit=3000):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if len(text) <= limit:
        return text
    return text[:limit] + f'...(+{len(text) - limit})'


async def ws_hello():
    import websockets

    async with websockets.connect(f'ws://127.0.0.1:{PORT}/ws', origin=ORIGIN, max_size=None) as ws:
        return json.loads(await asyncio.wait_for(ws.recv(), 20)).get('type')


TOOL_FRAMES = ('tool_call', 'tool', 'tool_result')
TEXT_FRAMES = ('response', 'stream', 'text')
TOOL_FIELDS = ('type', 'tool', 'name', 'detail', 'content', 'input')


async def _ws_chat(message, session_id=None, timeout=900):
    import websockets

    frames = []
    tools = []
    pieces = []
    sid_seen = session_id
    done = {}
    async with websockets.connect(f'ws://127.0.0.1:{PORT}/ws', origin=ORIGIN, max_size=None) as ws:
        await asyncio.wait_for(ws.recv(), 20)
        request = {'message': message, 'brain': 'brain'}
        if session_id:
            request['session_id'] = session_id
        await ws.send(json.dumps(request))
        started = time.time()
        while time.time() - started < timeout:
            o = json.loads(await asyncio.wait_for(ws.recv(), timeout))
            frame_type = o.get('type')
            frames.append(frame_type)
            sid_seen = sid_seen or o.get('session_id')
            if frame_type in TOOL_FRAMES:
                tools.append(
                    {key: clip(o.get(key)) for key in TOOL_FIELDS if o.get(key) not in (None, '')}
                )
            if frame_type in TEXT_FRAMES and o.get('content'):
                pieces.append(str(o.get('content')))
            if frame_type == 'turn_done':
                done = {
                    'engine_status': o.get('engine_status'),
                    'engine_error': o.get('engine_error'),
                    'turn_status': o.get('turn_status'),
                }
                break
    return sid_seen, frames, tools, ''.join(pieces)[-6000:], done


TOKEN_MIN_S = 600


def token_ready(label):
    """Right BEFORE sending (pilot 4), make sure the Claude sign-in token outlives the whole turn.

    A refresh in the middle of a turn can collide with another Claude Code process refreshing at
    the same moment. Only the expiresAt field is read, through claude_token_gate.han_token; the
    token itself is never read or written. Under TOKEN_MIN_S, or with no readable expiry, this
    records a technical failure: the cost gate closes, the turn is NOT sent and takes no seat in
    the ledger. It lowers the risk of a collision; it cannot rule one out.
    """
    if not REAL:
        return True
    sys.path.insert(0, str(Path(ROOT) / 'server'))
    import claude_token_gate

    expires = claude_token_gate.han_token()
    seconds_left = round(expires - time.time()) if expires else None
    report['stages'].setdefault('token_check', {})[label] = seconds_left
    return check(
        f'{label} token đăng nhập còn ít nhất {TOKEN_MIN_S} giây trước khi gửi (còn {seconds_left})',
        seconds_left is not None and seconds_left >= TOKEN_MIN_S,
    )


def frame_counts(frames):
    return {kind: frames.count(kind) for kind in sorted({f for f in frames if f})}


def chat_turn(label, message, session_id=None):
    """ONE chat turn through the cost gate and the turn ledger (harness.chat_turn).

    The seat is taken before sending; an error or a timeout still counts.
    """
    token_ready(label)  # on failure the gate is closed and chat_turn stops before seat or send
    files_before = guard.snapshot_files(BRAIN)
    started = time.time()
    try:
        (turn_session, frames, tools, answer, done), status = harness.chat_turn(
            CHECKS, TURNS, label, lambda: asyncio.run(_ws_chat(message, session_id))
        )
    except harness.GateClosed as e:
        # A failed turn still leaves its traces in the report (frames, tools, answer, engine state)
        # before the run stops.
        failed = getattr(e, 'result', None)
        if failed is not None:
            report['stages'][label] = {
                'seconds': round(time.time() - started, 1),
                'turn_done': failed[4],
                'frames': frame_counts(failed[1]),
                'tool_frames': failed[2],
                'final_answer': failed[3],
                'files_written': guard.snapshot_diff(files_before, guard.snapshot_files(BRAIN)),
            }
        raise
    return turn_session, {
        'seconds': round(time.time() - started, 1),
        'ledger_status': status,
        'turn_done': done,
        'frames': frame_counts(frames),
        'completed': status == 'done',
        'tool_frames': tools,
        'search_calls': guard.search_calls(tools),
        'goal_or_task_calls': guard.goal_tool_calls(tools),
        'files_written': guard.snapshot_diff(files_before, guard.snapshot_files(BRAIN)),
        'final_answer': answer,
        # The tool list in Claude Code's `init` message cannot be seen from outside without changing
        # product code.
        'init_tool_list': 'not_observable',
    }


def call_api(method, path, params_extra=None, **kw):
    import httpx

    params = {'brain': 'brain', **(params_extra or {})}
    response = httpx.request(
        method, f'{ORIGIN}{path}', params=params, headers={'Origin': ORIGIN}, timeout=30, **kw
    )
    try:
        return response.status_code, response.json()
    except Exception:  # noqa: BLE001
        return response.status_code, {}


def file_hash(path):
    if path and Path(path).is_file():
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return ''


def text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def short_hash(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:12]


def saved_copy_path(label):
    return Path(OUT).with_name(Path(OUT).stem + f'-{label}.md')


def preserve(tag):
    """Copy the deliverable byte for byte (if it exists) next to the report, even on an early stop."""
    product = BRAIN / DELIVERABLE
    if not OUT or not product.is_file():
        return {'saved': '', 'sha256': file_hash(product), 'ok': False, 'exists': product.is_file()}
    saved = guard.preserve_artifact(product, saved_copy_path(tag))
    saved['exists'] = True
    return saved


def preserve_work_outputs(goal_id):
    """See harness.preserve_work_outputs (P2-1): drafts without a receipt are kept too, as unverified."""
    return harness.preserve_work_outputs(
        goals_db(),
        PRINCIPAL,
        goal_id,
        DELIVERABLE,
        OUT,
        lambda src, label: guard.preserve_artifact(src, saved_copy_path(label)),
    )


def goal_view(goal):
    intent = goals_db().get_intent(PRINCIPAL, goal.intent_id) or {}
    criteria_fields = ('id', 'evaluator', 'description', 'params')
    return {
        'id': goal.id,
        'revision': goal.revision,
        'status': goal.status,
        'mode': goal.mode,
        'stage': goal.stage,
        'understanding': goal.understanding,
        'horizon': goal.horizon,
        'deliverable': resonance._deliverable_rel(goal),
        'criteria': [{key: crit.get(key) for key in criteria_fields} for crit in goal.criteria],
        'constraints': list(goal.constraints),
        'intent_sha': text_hash(str(intent.get('text') or '')),
        'prev_intent_id': intent.get('prev_intent_id'),
        'intent_id': goal.intent_id,
    }


def routing_versions():
    versions = {'agent_file': file_hash(AGENT_FILE)[:16]}
    sources = {
        'repo_CLAUDE.md': Path(ROOT) / 'CLAUDE.md',
        'main.py': Path(ROOT) / 'server' / 'main.py',
        'naota_goal_plugin': Path(ROOT) / 'system' / 'plugins' / 'naota-goal' / 'plugin.py',
        'naota_task_plugin': Path(ROOT) / 'system' / 'plugins' / 'naota-task' / 'plugin.py',
    }
    for name, path in sources.items():
        versions[name] = file_hash(path)[:16]
    return versions


SETTLED_KINDS = (
    'goal.waiting_human',
    'goal.succeeded',
    'goal.blocked',
    'goal.guard',
    'goal.publish_conflict',
)


def settle_work(goal_id, revision, timeout=420):
    """Wait until this revision has an outcome AND every notice has been delivered.

    An outcome is a waiting-for-user, done, blocked or conflict notice FOR THIS revision, or a
    finished background turn of it. run_state is no help: the waiting state of the previous
    revision stays until the new one is assessed. A draft adopted from chat has no background
    turn at all.
    """

    def settled():
        rows = notices(goal_id)
        finished = [act for act in work_actions(goal_id, revision) if act['status'] != 'running']
        ended = any(row['kind'] in SETTLED_KINDS and row['revision'] == revision for row in rows)
        if not finished and not ended:
            return None
        undelivered = [row for row in rows if not row['delivered']]
        return 'done' if not undelivered else None

    return wait_until(settled, timeout)


def adoption_check(stage, goal_id, revision, acts, ceiling_left):
    """See harness.adoption_contract (P2-2): pointless rework is rejected, fixing a miss is allowed."""
    assessed = [
        x
        for x in goals_db().assessments(PRINCIPAL, goal_id)
        if int(x.get('revision') or 0) == int(revision)
    ]
    stage_report = report['stages'][stage]
    stage_report['assessments'] = [
        {key: x.get(key) for key in ('verdict', 'rationale')} for x in assessed
    ]
    stage_report['work_reasons'] = [(act.get('intent') or {}).get('last_verdict') for act in acts]
    ok, name = harness.adoption_contract(acts, ceiling_left, APPROVED.get('aux') or {})
    return check(f'{stage} {name}', ok)


def adoption(goal_id, revision):
    """Host events adopting the chat draft for this revision (the Write receipt matched the disk)."""
    events = goals_db().events(PRINCIPAL, goal_id)
    return [
        ev
        for ev in events
        if ev.get('kind') == 'artifact_adopted' and ev.get('revision') == revision
    ]


RECEIPT_FIELDS = ('status', 'error_code', 'engine', 'tool_calls_observed', 'output_sha256', 'usage')


def receipt_brief(act):
    receipt = act.get('receipt') or {}
    return {key: receipt.get(key) for key in RECEIPT_FIELDS}


def last_receipt(acts):
    return acts[-1]['receipt'] if acts else {}


def has_human_criterion(goal):
    return any(crit.get('evaluator') == 'human_confirmation' for crit in goal.criteria)


def agent_record():
    return goals_db().agent(BRAIN_KEY, AGENT_SLUG) or {}


def record_work(stage, goal_id, acts, run_state):
    report['stages'][stage].update(
        {
            'receipts': [receipt_brief(act) for act in acts],
            'run_state': run_state,
            'notices': notices(goal_id),
            'calls': background_calls(),
        }
    )


def restart_and_settle(stage, phase, goal_id, revision):
    """Stop the running server, start a new one with the tick on, and wait for the outcome."""
    PILOT_SERVER.kill()
    report['stages'][stage] = {'start_s': start_server(phase, tick_paused=False)}
    started = time.time()
    settle_work(goal_id, revision)
    report['stages'][stage]['work_s'] = round(time.time() - started, 1)
    acts = work_actions(goal_id, revision)
    run_state = goals_db().run_state(PRINCIPAL, goal_id) or {}
    record_work(stage, goal_id, acts, run_state)
    return acts, run_state


report = {
    'mode': MODE,
    'scenario': 'achieve_feedback_v1',
    'chat_limit': CHAT_LIMIT,
    'phase_ceiling': PHASE_CEILING,
    'max_calls': MAX_CALLS,
    'unit': 'lượt engine cấp host (không phải số request nội bộ hay token)',
    'inputs': {
        'user_msg': USER_MSG,
        'user_msg_sha256': text_hash(USER_MSG),
        'feedback_msg': FEEDBACK_MSG,
        'feedback_msg_sha256': text_hash(FEEDBACK_MSG),
        'deliverable': DELIVERABLE,
    },
    'review_checklist': REVIEW_CHECKLIST,
    'stages': {},
    'artifacts': {},
    'simulated_acceptance': False,
}
RUN_STARTED = time.time()
CLI = find_claude_cli() if REAL else ''
PILOT_SERVER = harness.Server(
    root=ROOT,
    port=PORT,
    base=SANDBOX,
    env0=BASE_ENV,
    phase_ceiling=PHASE_CEILING,
    checks=CHECKS,
    cli=CLI,
)
CURRENT = {'goal': None}


def stage_s0():
    """Server A (phase 1, tick paused); the auth gate comes before any chat message."""
    report['stages']['S0'] = {'start_s': start_server(1, tick_paused=True)}
    report['routing_versions'] = routing_versions()
    if REAL:
        gate = subscription_gate(CLI)
        report['auth_gate'] = gate
        gate_name = (
            "cổng xác thực: đúng binary engine dùng, gói thuê bao Anthropic gốc, settings không có đường "
            f"API/đám mây ({gate.get('why') or 'đạt'})"
        )
        if not check(gate_name, gate['ok']):
            raise Stop('S0: chưa chứng minh được là chỉ dùng gói thuê bao, nên không gửi tin nào')
    check(
        'S0 server thật chạy được, WebSocket /ws chấp nhận kết nối sau khi kiểm Origin',
        asyncio.run(ws_hello()) == 'hello',
    )


def goal_request(session_id, message_id):
    code, _body = call_api(
        'POST',
        '/goal-requests',
        json={'message_ref': resonance.message_ref(session_id, message_id)},
    )
    return code


def stage_s0b():
    """A1: the three doors of the assistant gate, with NO model call. Returns the session id."""
    notes = report['stages']['S0b'] = {}
    _code, body = call_api(
        'POST', '/sessions/new', data={'brain': 'brain', 'channel': f'agent:{AGENT_SLUG}'}
    )
    session_id = (body or {}).get('id')
    store = sessions_db()
    # A plain chat session gets its id from the browser; the session store creates it on the web
    # channel, not through /sessions/new.
    plain_sid = store.create_session(brain=BRAIN_KEY, engine='cli')
    check(
        'S0b tạo được phiên trợ lý qua host (kênh agent:<slug>) và một phiên chat thường',
        bool(session_id) and bool(plain_sid),
    )
    plain_msg = store.append_message(plain_sid, 'user', USER_MSG)
    agent_msg = store.append_message(session_id, 'user', USER_MSG)

    notes['plain_goal_request'] = code = goal_request(plain_sid, plain_msg)
    check(
        'S0b phiên chat thường: /goal-requests trả 403, không gọi model',
        code == 403 and background_calls() == 0,
    )
    notes['agent_off_goal_request'] = code = goal_request(session_id, agent_msg)
    check(
        'S0b trợ lý CHƯA bật: /goal-requests bị chặn (403), không gọi model',
        code == 403 and background_calls() == 0,
    )

    code, body = call_api(
        'POST',
        '/resonance/agents/toggle',
        json={'slug': AGENT_SLUG, 'enabled': True, 'session_id': session_id},
    )
    agent = (body or {}).get('agent') or {}
    notes['toggle'] = {
        'code': code,
        'session': (body or {}).get('session'),
        'config_version': agent.get('config_version'),
        'agent_key_hash': short_hash(agent.get('agent_key')),
    }
    check(
        'S0b chủ dự án bật Cộng hưởng cho trợ lý qua API: cấp mã, phiên trợ lý dùng được (ready)',
        code == 200 and agent.get('enabled') is True and (body or {}).get('session') == 'ready',
    )

    code, body = call_api(
        'GET', '/resonance/agents', params_extra={'slug': AGENT_SLUG, 'session_id': session_id}
    )
    listed = next((a for a in (body or {}).get('agents', []) if a.get('slug') == AGENT_SLUG), {})
    notes['agents_row'] = {key: listed.get(key) for key in ('enabled', 'status', 'support')}
    check(
        'S0b danh sách trợ lý khớp kho: bật, active, và đọc lại trạng thái phiên vẫn ready',
        listed.get('enabled') is True
        and listed.get('status') == 'active'
        and (body or {}).get('session') == 'ready',
    )
    if REAL:
        support = listed.get('support') or {}
        check(
            'S0b engine của trợ lý (bộ não chính đã duyệt) lập được mục tiêu và nhận bản chat',
            support.get('goal') is True and support.get('chat_output') is True,
            'contract',
        )
    else:
        # Dry: on an ENABLED assistant session /goal-requests gets past the gate to the goal former;
        # the engine is blocked, so no model call and no goal (400). Real mode skips this, because
        # there the goal former would call the model.
        notes['agent_on_goal_request'] = code = goal_request(session_id, agent_msg)
        check(
            'S0b dry: trợ lý đã bật: qua cổng, tới bộ lập mục tiêu, engine bị chặn nên 400, không gọi model',
            code == 400 and background_calls() == 0 and not all_goals(),
        )
    return session_id


def dry_form_goal(session_id):
    """Dry: form the goal with form_goal, as the naota_goal tool does, tied to the assistant."""
    message_id = sessions_db().append_message(session_id, 'user', USER_MSG)
    agent = goals_db().agent(BRAIN_KEY, AGENT_SLUG)
    proposal = {
        'understanding': 'Bản hướng dẫn nhận hàng cho nhân viên mới, sửa theo góp ý tới khi anh dùng được',
        'relevant_quote': 'Em lo việc này giúp anh tới khi anh thấy dùng được thì thôi',
        'mode': 'achieve',
        'stage': 'delivery',
        'horizon': {'kind': 'review', 'at_iso': '2027-01-20T09:00:00+07:00'},
        'criteria': [
            {
                'description': 'Bản hướng dẫn có mục Lỗi hay gặp',
                'evaluator': 'artifact_contract',
                'params': {'path': DELIVERABLE, 'must_contain': ['Lỗi hay gặp']},
            },
            {
                'description': 'Anh xác nhận bản hướng dẫn dùng được',
                'evaluator': 'human_confirmation',
            },
        ],
    }
    context = {
        'principal': PRINCIPAL,
        'brain_root': BRAIN_KEY,
        'session_id': session_id,
        'message_id': message_id,
        'user_text': USER_MSG,
        'constraints': [],
        'budget_calls': 4,
        'proposal': proposal,
        'agent_key': agent['agent_key'],
        'agent_version': agent['config_version'],
    }
    deps = resonance.GoalDeps(
        engine_factory=lambda s, t: (None, {}), budget=resonance.CallBudget(0), store=goals_db()
    )
    asyncio.run(resonance.form_goal(resonance.message_ref(session_id, message_id), context, deps))


def stage_s1(session_id):
    """Chat turn 1, where the brain decides. Returns the one goal of the session."""
    tasks_before = kanban_tasks()
    if REAL:
        turn_sid, turn = chat_turn('S1', USER_MSG, session_id=session_id)
        report['stages']['S1'] = turn
        check(
            'S1 lượt chat kết thúc (turn_done) trong ĐÚNG phiên trợ lý',
            turn_sid == session_id and turn['completed'],
        )
    else:
        dry_form_goal(session_id)
        report['stages']['S1'] = {
            'dry': 'mục tiêu lập bằng form_goal như tool naota_goal, gắn trợ lý của phiên'
        }
    report['session_id_hash'] = short_hash(session_id)
    report['artifacts']['after_S1'] = preserve('s1-chat')
    goals = session_goals(session_id)
    new_tasks = kanban_tasks()[len(tasks_before) :]
    report['routing'] = {'S1_goals': len(goals), 'S1_kanban_tasks': new_tasks}
    if len(goals) != 1 or new_tasks:
        raise Stop(
            f'S1: bộ não lập {len(goals)} mục tiêu, giao {len(new_tasks)} việc Kanban; hợp đồng cần đúng một '
            'mục tiêu và không giao Kanban (ghi lại như một kết quả pilot, không chạy lại)'
        )
    goal = CURRENT['goal'] = goals[0]
    report['goal_S1'] = goal_view(goal)
    check(
        'S1 mục tiêu gắn đúng trợ lý của phiên (A1)',
        goal.agent_key == agent_record().get('agent_key'),
        'contract',
    )
    intent = goals_db().get_intent(PRINCIPAL, goal.intent_id) or {}
    check(
        'S1 ý định gốc trùng khớp toàn bộ lời người dùng của tin vừa gửi',
        str(intent.get('text') or '').strip() == USER_MSG.strip(),
    )
    right_kind = check(
        'S1 mục tiêu kiểu achieve (đúng kiểu người dùng giao)', goal.mode == 'achieve', 'contract'
    )
    right_path = check(
        f'S1 sản phẩm của mục tiêu đúng file người dùng nêu ({DELIVERABLE})',
        resonance._deliverable_rel(goal) == DELIVERABLE,
        'contract',
    )
    keeps_open = check(
        'S1 có tiêu chí người dùng xác nhận (giữ việc mở tới khi anh thấy dùng được)',
        has_human_criterion(goal),
        'contract',
    )
    if not (right_kind and right_path and keeps_open):
        raise Stop(
            'S1: mục tiêu lệch hợp đồng của kịch bản; các chặng sau cần đúng kiểu, file và tiêu chí'
        )
    if REAL:
        placed = wait_until(
            lambda: [r for r in reports(session_id) if r['goal_id'] == goal.id and r['receipt']], 20
        )
        check(
            'S1 thẻ mục tiêu được đặt vào đúng phiên sau lượt, có biên nhận của host', bool(placed)
        )
    check(
        'S1 nhịp đang dừng: chưa có lượt việc nền nào',
        not work_actions(goal.id) and background_calls() == 0,
    )
    return goal


def stage_s2(session_id, goal):
    """Stop A, start B (phase 1, tick on): the first draft. Returns background calls used."""
    acts, run_state = restart_and_settle('S2', 1, goal.id, goal.revision)
    if REAL:
        adopted = adoption(goal.id, goal.revision)
        report['stages']['S2']['adopted'] = [ev.get('payload') for ev in adopted]
        if adopted:
            # The brain wrote the first draft inside the chat turn and the host adopted it. The
            # ceiling is a limit, not a target.
            check('S2 bản đầu tiếp nhận từ chat đúng một lần', len(adopted) == 1)
            adoption_check('S2', goal.id, goal.revision, acts, PHASE_CEILING[1])
        else:
            receipt_ok, receipt_why = harness.work_receipt_ok(
                last_receipt(acts), APPROVED.get('aux') or {}
            )
            check(
                f'S2 đúng một lượt việc nền làm bản đầu, receipt đúng hợp đồng ({receipt_why})',
                len(acts) == 1 and receipt_ok,
            )
        published = goals_db().published(PRINCIPAL, goal.id, DELIVERABLE) or {}
        report['artifacts']['draft1'] = {
            **preserve('draft1'),
            'revision': goal.revision,
            'published_sha256': published.get('sha256'),
        }
        check(
            'S2 bản đầu ở đúng file, bytes khớp hash host đã ghi khi đăng hay khi tiếp nhận',
            (BRAIN / DELIVERABLE).is_file()
            and bool(published)
            and file_hash(BRAIN / DELIVERABLE) == published.get('sha256'),
        )
        check(
            'S2 bản đầu được lưu nguyên vẹn ra ngoài thư mục tạm (hash khớp)',
            report['artifacts']['draft1'].get('ok') is True,
        )
        check(
            'S2 sau bản đầu: chờ người dùng xác nhận',
            run_state.get('run_state') == 'waiting'
            and run_state.get('block_reason') == 'human_confirmation',
        )
        notice_ok, notice_why = notice_in_session(
            session_id, goal.id, 'goal.waiting_human', goal.revision
        )
        report['stages']['S2']['notice'] = notice_why
        check(
            f'S2 tin báo BẢN ĐẦU (chờ xác nhận, revision {goal.revision}) về đúng phiên, có biên nhận: {notice_why}',
            notice_ok,
        )
    else:
        check(
            'S2 dry: engine việc nền bị chặn trước khi gọi model',
            run_state.get('run_state') == 'blocked' and background_calls() == 0,
        )
    calls = background_calls()
    check('S2 giai đoạn 1 tiêu tối đa 1 lượt việc nền', calls <= PHASE_CEILING[1])
    return calls


def stage_s3(session_id, goal, calls_s2):
    """Stop B, start C (phase 1, tick on): state kept, no duplicate notice, no extra call."""
    PILOT_SERVER.kill()
    report['stages']['S3'] = {'start_s': start_server(1, tick_paused=False)}
    time.sleep(75)  # longer than two scheduler ticks (30 s each)
    reloaded = goals_db().get(PRINCIPAL, goal.id)
    keys = report_keys(session_id)
    check(
        'S3 sau dựng lại: mục tiêu, revision và trạng thái còn nguyên',
        reloaded is not None and reloaded.revision == goal.revision and reloaded.status == 'active',
    )
    check('S3 sau khi dựng lại: không có tin báo nào bị lặp', len(keys) == len(set(keys)))
    check('S3 trong lúc chờ người dùng: không có lượt model mới', background_calls() == calls_s2)
    if REAL:
        check(
            'S3 sản phẩm trên đĩa vẫn là bản đầu',
            file_hash(BRAIN / DELIVERABLE) == report['artifacts']['draft1']['sha256'],
        )
    code, body = call_api('GET', f'/goals/{goal.id}')
    check(
        'S3 API thẻ trả trạng thái sống của mục tiêu',
        code == 200 and (body.get('goal') or {}).get('goal_id') == goal.id,
    )
    PILOT_SERVER.kill()
    report['stages']['S3']['restart_D_s'] = start_server(1, tick_paused=True)


def dry_revise(session_id, goal, before):
    """Dry: attach the feedback with revise_goal, the way naota_goal op=update does."""
    message_id = sessions_db().append_message(session_id, 'user', FEEDBACK_MSG)
    change = {
        'constraints': [
            'Bước đối chiếu phiếu giao có một ví dụ cụ thể',
            'Có bước chụp ảnh hàng hỏng trước khi ký',
        ],
        'relevant_quote': 'em thêm một ví dụ cụ thể',
    }
    context = {
        'message_ref': resonance.message_ref(session_id, message_id),
        'session_id': session_id,
        'message_id': message_id,
        'user_text': FEEDBACK_MSG,
        'constraints': [],
        'user_unsure': False,
        'reason': 'góp ý của người dùng',
        'agent_key': goal.agent_key,
        'agent_version': agent_record().get('config_version'),
    }
    try:
        resonance.revise_goal(goals_db(), PRINCIPAL, goal.id, before.revision, change, context)
    except Exception as e:  # noqa: BLE001
        check(f'S4 dry: revise_goal nhận góp ý ({type(e).__name__}: {e})', False)


def stage_s4(session_id, goal, calls_s2):
    """Chat turn 2 (feedback) on server D, tick paused. Returns the revised goal."""
    before = goals_db().get(PRINCIPAL, goal.id)
    tasks_before = kanban_tasks()
    if REAL:
        turn_sid, turn = chat_turn('S4', FEEDBACK_MSG, session_id=session_id)
        report['stages']['S4'] = turn
        check(
            'S4 lượt chat kết thúc trong CÙNG phiên', turn_sid == session_id and turn['completed']
        )
    else:
        dry_revise(session_id, goal, before)
        report['stages']['S4'] = {'dry': 'góp ý nối bằng revise_goal như naota_goal op=update'}
    revised = goals_db().get(PRINCIPAL, goal.id)
    goals = session_goals(session_id)
    new_tasks = kanban_tasks()[len(tasks_before) :]
    report['routing'].update(
        {
            'S4_goals': len(goals),
            'S4_kanban_tasks': new_tasks,
            'S4_revision': [before.revision, revised.revision],
        }
    )
    report['artifacts']['after_S4'] = preserve('s4-chat')
    if len(goals) != 1 or new_tasks or revised.revision != before.revision + 1:
        raise Stop(
            f'S4: góp ý không nối vào mục tiêu đang mở (mục tiêu {len(goals)}, Kanban {len(new_tasks)}, revision '
            f'{before.revision}->{revised.revision}); ghi nhận, không thử lại'
        )
    report['goal_S4'] = goal_view(revised)
    intent = goals_db().get_intent(PRINCIPAL, revised.intent_id) or {}
    check(
        'S4 ý định mới là đúng lời góp ý và nối về ý định trước',
        str(intent.get('text') or '').strip() == FEEDBACK_MSG.strip()
        and intent.get('prev_intent_id') == before.intent_id,
    )
    check(
        'S4 giữ ràng buộc cũ, đường dẫn sản phẩm và tiêu chí người dùng xác nhận',
        set(before.constraints) <= set(revised.constraints)
        and resonance._deliverable_rel(revised) == DELIVERABLE
        and has_human_criterion(revised),
        'contract',
    )
    rework_scheduled = any(wake['kind'] == 'work' for wake in goals_db().wakes(PRINCIPAL, goal.id))
    check(
        'S4 có lịch làm lại cho revision mới, chưa ai nhận (nhịp dừng)',
        rework_scheduled and not work_actions(goal.id, revised.revision),
    )
    check('S4 lượt chat không tiêu lượt việc nền', background_calls() == calls_s2)
    return revised


def stage_s5(session_id, goal, revised, calls_s2):
    """Stop D, start E (phase 2, tick on, cumulative ceiling 2): the rework. Returns calls used."""
    acts, run_state = restart_and_settle('S5', 2, goal.id, revised.revision)
    if REAL:
        adopted = adoption(goal.id, revised.revision)
        report['stages']['S5']['adopted'] = [ev.get('payload') for ev in adopted]
        if adopted:
            check(
                'S5 bản sửa tiếp nhận từ chat (lượt góp ý tự Write) đúng một lần', len(adopted) == 1
            )
            adoption_check('S5', goal.id, revised.revision, acts, PHASE_CEILING[2] - calls_s2)
        else:
            receipt_ok, receipt_why = harness.work_receipt_ok(
                last_receipt(acts), APPROVED.get('aux') or {}
            )
            check(
                f'S5 đúng một lượt bản sửa cho revision mới, receipt đúng hợp đồng ({receipt_why})',
                len(acts) == 1 and receipt_ok,
            )
        published = goals_db().published(PRINCIPAL, goal.id, DELIVERABLE) or {}
        report['artifacts']['draft2'] = {
            **preserve('draft2'),
            'revision': revised.revision,
            'published_sha256': published.get('sha256'),
            'feedback_sha256': text_hash(FEEDBACK_MSG),
        }
        on_disk = file_hash(BRAIN / DELIVERABLE)
        check(
            'S5 bản sửa đã đăng: bytes khớp hash host, khác bản đầu',
            on_disk == published.get('sha256')
            and on_disk != report['artifacts']['draft1']['sha256'],
        )
        check(
            'S5 bản sửa được lưu nguyên vẹn (hash khớp)',
            report['artifacts']['draft2'].get('ok') is True,
        )
        check(
            'S5 sau bản sửa: chờ người dùng xác nhận',
            run_state.get('block_reason') == 'human_confirmation',
        )
        # The REWORK notice must have the right kind and the new revision; the first draft's notice
        # (old revision) or a reframe card does not count.
        notice_ok, notice_why = notice_in_session(
            session_id, goal.id, 'goal.waiting_human', revised.revision
        )
        report['stages']['S5']['notice'] = notice_why
        check(
            f'S5 tin báo BẢN SỬA (revision {revised.revision}) về đúng phiên, có biên nhận: {notice_why}',
            notice_ok,
        )
        keys = report_keys(session_id)
        check('S5 không có tin báo lặp trong phiên', bool(keys) and len(keys) == len(set(keys)))
    else:
        check('S5 dry: engine việc nền vẫn bị chặn, không gọi model', background_calls() == 0)
    check(
        'S5 tổng lượt việc nền không vượt trần giai đoạn 2', background_calls() <= PHASE_CEILING[2]
    )
    calls = background_calls()
    time.sleep(75)
    check('S5 lúc chờ người dùng: không gọi thêm', background_calls() == calls)
    return calls


def stage_s6(session_id, goal, revised, calls_s5):
    """Confirm each user criterion of the live revision (a SIMULATED click)."""
    _code, body = call_api('GET', f'/goals/{goal.id}')
    card = body.get('goal') or {}
    human = [
        crit for crit in card.get('criteria', []) if crit.get('evaluator') == 'human_confirmation'
    ]
    report['stages']['S6'] = {
        'human_criteria': [crit.get('id') for crit in human],
        'artifact_ref': card.get('artifact_ref'),
        'revision': card.get('revision'),
    }
    if REAL:
        report['simulated_acceptance'] = True
        check(
            'S6 có sản phẩm của revision hiện hành để xác nhận',
            bool(card.get('artifact_ref')) and card.get('revision') == revised.revision,
        )
        check('S6 có ít nhất một tiêu chí người dùng xác nhận', bool(human))
        for crit in human:
            code, _b = harness.accept(
                CHECKS, call_api, goal.id, card, crit
            )  # gated: after any failed check it clicks nothing
            check(
                f"S6 bấm Đạt yêu cầu cho tiêu chí {crit['id']} qua API (mô phỏng): 200", code == 200
            )

        def succeeded_and_reported():
            if goals_db().get(PRINCIPAL, goal.id).status != 'succeeded':
                return False
            return notice_in_session(session_id, goal.id, 'goal.succeeded', card['revision'])[0]

        succeeded = wait_until(succeeded_and_reported, 120)
        why = notice_in_session(session_id, goal.id, 'goal.succeeded', card['revision'])[1]
        report['stages']['S6']['notice'] = why
        check(
            f'S6 mục tiêu đạt và tin THÀNH CÔNG về đúng phiên, có biên nhận ({why}); đường API, KHÔNG phải '
            'nghiệm thu nội dung',
            bool(succeeded),
        )
    else:
        revision = card.get('revision', 1)
        code, _b = call_api(
            'POST',
            f'/goals/{goal.id}/feedback',
            json={'kind': 'goal_fit_confirmed', 'expected_revision': revision},
        )
        check('S6 dry: POST feedback qua kiểm Origin của server thật: 200', code == 200)
        code, _b = call_api(
            'POST',
            f'/goals/{goal.id}/commands',
            json={'command': 'pause', 'expected_revision': revision},
        )
        check(
            'S6 dry: lệnh tạm dừng vẫn có hiệu lực',
            code == 200 and goals_db().get(PRINCIPAL, goal.id).paused,
        )
    check('S6 xác nhận không gọi thêm model', background_calls() == calls_s5)


def run_pilot():
    stage_s0()
    session_id = stage_s0b()
    goal = stage_s1(session_id)
    calls_s2 = stage_s2(session_id, goal)
    stage_s3(session_id, goal, calls_s2)
    revised = stage_s4(session_id, goal, calls_s2)
    calls_s5 = stage_s5(session_id, goal, revised, calls_s2)
    stage_s6(session_id, goal, revised, calls_s5)


def record_final_goal(goal):
    try:
        report['goal_final'] = goal_view(goals_db().get(PRINCIPAL, goal.id))
        report['notices_final'] = notices(goal.id)
    except Exception:  # noqa: BLE001
        pass
    try:
        report['work_outputs'], saved = preserve_work_outputs(goal.id)
    except Exception as e:  # noqa: BLE001
        report['work_outputs'], saved = {'error': f'{type(e).__name__}: {e}'}, False
    if not saved:
        # If the only copy of a background draft could not be saved, KEEP the sandbox and say so.
        os.environ['NAOTA_RESONANCE_E2E_KEEP'] = '1'
        print('CẢNH BÁO: chưa lưu được đầu ra việc nền; giữ nguyên sandbox để lấy lại bằng tay.')


def git_state():
    try:
        head = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=str(ROOT), capture_output=True, text=True, timeout=10
        ).stdout.strip()
        changed = subprocess.run(
            ['git', 'status', '--porcelain', '--', 'server', 'system'],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        return head, bool(changed)
    except Exception:  # noqa: BLE001
        return '', None


def acceptance_verdict():
    # A contract stop, a technical failure and a contract miss are three DIFFERENT outcomes. When the
    # technical side passes, the content still WAITS for the human reviewer.
    if failed_checks:
        return 'technical_failed'
    if contract_misses:
        return 'contract_failed'
    if report.get('stopped'):
        return 'stopped'
    return 'pending_content_review' if REAL else 'dry_ok'


def write_report():
    text = json.dumps(report, ensure_ascii=True, indent=2) + '\n'
    for private_path in (str(SANDBOX), str(Path.home())):
        text = text.replace(json.dumps(private_path)[1:-1], '<path>')
    Path(OUT).write_text(text, encoding='utf-8', newline='\n')


def finish():
    PILOT_SERVER.kill()
    if report['artifacts'].get('draft2'):
        report['artifacts']['final'] = report['artifacts']['draft2']
    else:
        report['artifacts']['final'] = preserve('final')
    if CURRENT['goal'] is not None:
        record_final_goal(CURRENT['goal'])
    chat_used = TURNS.used()
    background_used = background_calls()
    report['host_engine_turns'] = {
        'chat': chat_used,
        'chat_ledger': TURNS.entries(),
        'background': background_used,
        'total': chat_used + background_used,
    }
    check(
        f'tổng lượt engine cấp host trong trần {MAX_CALLS} (chat {CHAT_LIMIT}, việc nền {PHASE_CEILING[2]})',
        chat_used <= CHAT_LIMIT and background_used <= PHASE_CEILING[2],
    )
    report['servers'] = PILOT_SERVER.started
    report['seconds_total'] = round(time.time() - RUN_STARTED, 1)
    report['acceptance'] = acceptance_verdict()
    report['content_review'] = (
        'pending' if report['acceptance'] == 'pending_content_review' else 'not_applicable'
    )
    report['checks'] = check_log
    report['commit'], report['server_dirty'] = git_state()
    summary_keys = ('mode', 'acceptance', 'host_engine_turns', 'seconds_total')
    print(
        'E2E_REPORT '
        + json.dumps(
            {key: report[key] for key in summary_keys if key in report}, ensure_ascii=False
        )
    )
    if OUT:
        write_report()
    if not os.environ.get('NAOTA_RESONANCE_E2E_KEEP'):
        shutil.rmtree(SANDBOX, ignore_errors=True)


try:
    run_pilot()
except Stop as e:
    print(f'DỪNG: {e}')
    report['stopped'] = str(e)
except harness.GateClosed as e:
    # The cost gate closed: either a check had failed (that check decides the verdict), or the turns
    # ran out or a chat turn broke (a technical failure).
    print(f'DỪNG (cổng chi phí): {e}')
    report['stopped'] = str(e)
    if not CHECKS.failures():
        check(f'lượt chat hoàn tất trong hạn mức ({e})', False)
except Exception as e:  # noqa: BLE001
    check(f'bộ chạy không lỗi ({type(e).__name__}: {e})', False)
finally:
    finish()

if report.get('acceptance') == 'pending_content_review':
    print(
        '\nOK (kỹ thuật): mọi kiểm kỹ thuật đạt. Nội dung CHỜ người review trên hai bản đã lưu; CHƯA nghiệm thu pilot.'
    )
    sys.exit(0)
if report.get('acceptance') != 'dry_ok':
    print(
        f"\n{report.get('acceptance')}: {len(failed_checks)} lỗi kỹ thuật, {len(contract_misses)} lệch hợp đồng",
        failed_checks + contract_misses,
    )
    sys.exit(1)
print('\nOK')
