"""Pilot lần 3 của Resonance MVP: một mục tiêu ACHIEVE được sửa theo góp ý, đi qua ĐƯỜNG CHAT THẬT của sản phẩm.

    NAOTA_RESONANCE_E2E_ACHIEVE=dry  python tests/python/test_resonance_mvp_e2e_achieve.py   # không gọi model
    NAOTA_RESONANCE_E2E_ACHIEVE=real NAOTA_RESONANCE_PILOT_SETTINGS=<settings.json thật> \\
        NAOTA_RESONANCE_E2E_OUT=<báo cáo.json> python tests/python/test_resonance_mvp_e2e_achieve.py  # người dùng phải duyệt

Thiếu biến chế độ thì file bỏ qua ngay, nhờ vậy CI và tests/run.py không gọi gì. Kịch bản, hạn mức và hợp đồng ghi
ở pilot-plan.md của resonance-mvp-e2e, mục "Đề xuất lần chạy 3". Bộ chạy maintain (test_resonance_mvp_e2e_pilot.py)
vẫn được giữ làm hồ sơ hai lần chạy trước; file này dùng lại hạ tầng của nó (server thật, cổng xác thực), luật như cũ.

Hạn mức chia theo GIAI ĐOẠN (review đường công cụ, điểm 1), tổng cộng không quá 4 lượt engine cấp host:
- lượt chat nằm trong sổ TurnLedger, nhiều nhất 2; chỗ được giữ TRƯỚC khi gửi; hết giờ hay lỗi vẫn tính; không gửi lại;
- việc nền chịu trần CỘNG DỒN NAOTA_RESONANCE_CALL_CEILING: 1 cho mọi server từ S0 cho tới hết lượt chat góp ý (S4),
  2 cho các server sau đó (S5, S6). Sổ không bao giờ về 0. Lượt chat góp ý chạy trên server có nhịp TẠM DỪNG, nên
  lịch làm lại chỉ được nhận sau khi server giai đoạn 2 lên.

Các chặng ở chế độ real:
S0 server A (nhịp dừng, trần 1): cổng xác thực, chưa gọi model.
S1 lượt chat 1, bộ não tự quyết. Không lập mục tiêu, lập hai mục tiêu, hay giao việc Kanban thì ghi nhận, lưu file
   đã ghi, rồi DỪNG.
S2 tắt A, dựng B (nhịp chạy, trần 1): làm bản đầu, đăng, báo về phiên, rồi chờ người dùng, không gọi thêm.
S3 tắt B, dựng C (nhịp chạy, trần 1): trạng thái còn nguyên, không báo trùng, không gọi thêm. Tắt C, dựng D (nhịp dừng).
S4 lượt chat 2 (góp ý) trên D phải nối vào CÙNG mục tiêu (revision tăng 1, ý định mới chính là lời góp ý), không thì
   DỪNG.
S5 tắt D, dựng E (nhịp chạy, trần 2): đúng một lượt làm bản sửa, đăng, báo về phiên, chờ người dùng.
S6 bấm "Đạt yêu cầu" qua API cho TỪNG tiêu chí người dùng xác nhận của revision đang hiệu lực. Thao tác này chỉ MÔ
   PHỎNG để kiểm đường API, không có nghĩa con người đã nghiệm thu nội dung.
Kết luận: phần kỹ thuật đạt thì kết quả là `pending_content_review`; người review đọc hai bản đã lưu nguyên vẹn (kèm
hash) rồi tự chốt.

A1 (Cộng hưởng theo từng trợ lý, review tích hợp): pilot chạy trong một PHIÊN TRỢ LÝ đã bật, công tắc cấp brain không
còn. Brain tạm có một trợ lý tạm (AGENT_SLUG) không tự chọn model, nên dùng bộ não chính đã duyệt. Chặng S0b (không
gọi model) thử ba cửa: chat thường bị chặn, trợ lý chưa bật bị chặn, và phiên trợ lý dùng được sau khi chủ dự án bật
qua API. Prompt của phiên trợ lý KHÁC prompt chat thường của pilot 5 (không có CLAUDE.md), nên đừng suy kết quả pilot
này ngược sang chat thường.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import contextlib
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

_RUN_MODES = {"dry": False, "real": True}  # mode -> does it call the real engine?
MODE = (os.environ.get("NAOTA_RESONANCE_E2E_ACHIEVE") or "").strip().lower()
if MODE not in _RUN_MODES:
    print("pilot achieve: bỏ qua (đặt NAOTA_RESONANCE_E2E_ACHIEVE=dry hoặc real để chạy)")
    print("\nOK")
    sys.exit(0)
REAL = _RUN_MODES[MODE]

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import _e2e_pilot_guard as G  # noqa: E402
import _e2e_achieve_harness as H  # noqa: E402

PORT = int(os.environ.get("NAOTA_RESONANCE_E2E_PORT", "7792"))
ORIGIN = f"http://127.0.0.1:{PORT}"
WS_URL = f"ws://127.0.0.1:{PORT}/ws"
CHAT_LIMIT = 2 if REAL else 0
PHASE_CEILING = {1: 1, 2: 2}  # trần cộng dồn của việc nền theo giai đoạn
MAX_CALLS = PHASE_CEILING[2] + CHAT_LIMIT

SANDBOX = Path(tempfile.mkdtemp(prefix="rsach-", dir=os.environ.get("TEMP") or None)).resolve()
STATE, BRAINS = SANDBOX / "state", SANDBOX / "brains"
BRAIN = BRAINS.joinpath("Brain Default")
STATE.mkdir(parents=True, exist_ok=True)
(BRAIN / "Naota").mkdir(parents=True, exist_ok=True)
(BRAIN / "agents").mkdir(parents=True, exist_ok=True)

# A1: công tắc brain kiểu cũ không còn cấp quyền nên để nguyên. Trợ lý tạm giữ vai trung lập, không chọn model riêng.
AGENT_SLUG = "tro-ly-tai-lieu"
AGENT_FILE = BRAIN / "agents" / (AGENT_SLUG + ".md")
AGENT_CARD = [
    "---",
    "name: Trợ lý tài liệu",
    "role: Soạn và sửa tài liệu hướng dẫn nội bộ",
    "---",
    "Bạn soạn và sửa tài liệu hướng dẫn nội bộ theo lời chủ dặn.",
]
AGENT_FILE.write_text("\n".join(AGENT_CARD) + "\n", encoding="utf-8", newline="\n")

OUT = os.environ.get("NAOTA_RESONANCE_E2E_OUT", "")


def fail_setup(reason):
    """Lỗi cấu hình trước khi chạy: in một dòng FAIL rồi thoát mã 1."""
    print("FAIL pilot: " + reason)
    sys.exit(1)


if REAL and not OUT:
    fail_setup("chế độ real cần NAOTA_RESONANCE_E2E_OUT (báo cáo và bản lưu sản phẩm cho người review)")

MODEL_KEYS = ("auxiliary", "main", "engine", "claude_model")
DRY_MODEL = {"auxiliary": {"provider": "grok-cli", "model": "grok-dry"}}


def pick_model_settings():
    """Model của sandbox: real chép từ settings thật đã duyệt, dry dùng một engine chắc chắn bị chặn."""
    if not REAL:
        return DRY_MODEL
    source = os.environ.get("NAOTA_RESONANCE_PILOT_SETTINGS", "")
    if not (source and Path(source).is_file()):
        fail_setup("thiếu NAOTA_RESONANCE_PILOT_SETTINGS trỏ tới settings.json thật")
    model = json.loads(Path(source).read_text(encoding="utf-8")).get("model") or {}
    return {name: model[name] for name in MODEL_KEYS if name in model}


MODEL = pick_model_settings()
for api_key_field in ("claude_auth", "anthropic_api_key"):
    assert api_key_field not in MODEL, "settings sandbox không được có chế độ API key"
(STATE / "settings.json").write_text(json.dumps({"model": MODEL}, ensure_ascii=False), encoding="utf-8", newline="\n")

os.environ["NAOTA_STATE_DIR"] = str(STATE)
import resonance as R  # noqa: E402
import resonance_store as RS  # noqa: E402
import sessions as SS  # noqa: E402

BRAIN_KEY = str(BRAIN.resolve())
P = RS.Principal("agent", "naota", BRAIN_KEY)
GOALS_DB_PATH = STATE / "resonance.sqlite3"

# ---- Đầu vào ĐÓNG BĂNG (review đường công cụ, điểm 2): không có dữ liệu nào được chọn lúc chạy ----
DELIV = "Docs/huong-dan-nhan-hang.md"
TASK_LINES = [
    "(Dữ liệu mô phỏng để thử nghiệm.) Anh cần một bản hướng dẫn nhận hàng ở kho cho nhân viên mới, viết từ mấy ghi",
    "chú dưới đây. Em lo việc này giúp anh tới khi anh thấy dùng được thì thôi: làm bản đầu, tự rà xem đủ những gì",
    "anh dặn chưa rồi báo anh; anh sẽ góp ý dần, em sửa tiếp theo góp ý. Lưu ở " + DELIV + ". Anh dặn: viết cho",
    'người chưa làm bao giờ, các bước đánh số, có mục "Lỗi hay gặp".',
]
WAREHOUSE_NOTES = [
    "Xe tới thì đếm số kiện trước khi cho tài xế đi.",
    "Đối chiếu từng dòng hàng trên phiếu giao với hàng thực nhận: mã hàng, số lượng.",
    "Thùng móp, ướt hoặc rách thì để riêng, ghi vào phiếu giao là hàng hỏng.",
    "Chỉ ký nhận sau khi đã đếm và đối chiếu xong; thiếu hay hỏng thì ghi rõ cạnh chữ ký.",
    "Nhập số thực nhận vào sổ kho trong ngày.",
    "Gặp gì không chắc thì gọi anh Tùng, quản lý kho.",
]
USER_MSG = " ".join(TASK_LINES) + "\nGhi chú:\n" + "\n".join("- " + note for note in WAREHOUSE_NOTES)
FEEDBACK_MSG = " ".join(
    [
        "Anh xem bản đầu rồi. Bước đối chiếu phiếu giao khó hiểu quá, em thêm một ví dụ cụ thể, và thêm bước",
        "chụp ảnh hàng hỏng trước khi ký.",
    ]
)
# Những điều người review tự kiểm trên hai bản đã lưu (KHÔNG chấm tự động): bản đầu theo lời giao, bản sửa theo góp
# ý mà vẫn giữ yêu cầu cũ.
REVIEW_CHECKLIST = dict(
    draft1=[
        "dành cho người chưa làm bao giờ",
        "các bước đánh số",
        'có mục "Lỗi hay gặp"',
        "đủ sáu ý của ghi chú (đếm kiện, đối chiếu phiếu, hàng hỏng để riêng, ký sau khi đếm, nhập sổ trong ngày, "
        "gọi anh Tùng)",
    ],
    draft2=[
        "bước đối chiếu phiếu giao có một ví dụ cụ thể",
        "có bước chụp ảnh hàng hỏng, đặt TRƯỚC bước ký",
        "vẫn giữ mọi yêu cầu của bản đầu",
    ],
)

REAL_APPROVED = {
    "main": {"provider": "anthropic-cli", "model": "claude-opus-5-5"},
    "aux": {"provider": "anthropic-cli", "model": "sonnet"},
    "claude_model": "claude-opus-5-5",
}
DRY_APPROVED = {"aux": {"provider": "grok-cli"}}


def approved_engines():
    """Engine được duyệt cho lần chạy: lấy từ biến môi trường nếu có, không thì theo chế độ."""
    override = os.environ.get("NAOTA_RESONANCE_E2E_APPROVED")
    if override:
        return json.loads(override)
    return REAL_APPROVED if REAL else DRY_APPROVED


APPROVED = approved_engines()
BACKGROUND_CWD = STATE / "resonance_cwd"
BACKGROUND_CWD.mkdir(parents=True, exist_ok=True)
# Biến chỉ server pilot được đặt; môi trường gốc mang chúng vào thì bỏ đi.
PILOT_VARS = {
    "NAOTA_RESONANCE_TICK_PAUSED",
    "NAOTA_RESONANCE_CALL_CEILING",
    "NAOTA_CLAUDE_CLI",
    "NAOTA_CLAUDE_BIN",
    "NAOTA_STATE_DIR",
    "BRAINS_DIR",
    "NAOTA_PORT",
}
TURNS = G.TurnLedger(STATE / "pilot-chat-turns.json", CHAT_LIMIT)

# Kiểm và CỔNG CHI PHÍ (review bộ chạy achieve, P2-1): hỏng bất kỳ kiểm nào, kỹ thuật hay hợp đồng, là cổng đóng.
# Dựng server, gửi tin chat, bấm xác nhận đều đi qua cổng, nên tiền điều kiện đã hỏng thì không cấp thêm lượt.
CHECKS = H.Checks()
check = CHECKS.check


class ContractStop(Exception):
    """Bộ não rời đường mục tiêu nên dừng theo hợp đồng: ghi lại kết quả, không chạy lại."""


BASE_ENV = G.clean_env(dict(os.environ))
for pilot_var in PILOT_VARS:
    BASE_ENV.pop(pilot_var, None)


def capture(argv, cwd, env, timeout):
    return subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)


def run_python(code, env, timeout):
    """Chạy một đoạn Python trong repo, trả dòng cuối stdout (không có thì chuỗi rỗng)."""
    output = (capture([sys.executable, "-c", code], ROOT, env, timeout).stdout or "").strip()
    return output.splitlines()[-1] if output else ""


ENGINE_PROBE = "; ".join(
    [
        "import json, sys",
        "sys.path.insert(0, 'server')",
        "import aux_engine, config",
        "m = (config.read_settings().get('model') or {})",
        "print(json.dumps({'main': aux_engine.main_spec(), 'aux': aux_engine.read_spec(), "
        "'claude_model': m.get('claude_model')}))",
    ]
)
CLI_PROBE = (
    "import sys; sys.path.insert(0, 'server'); from claude_cli import tim_binary; print(tim_binary('claude') or '')"
)


def engines_in_effect():
    probe_env = dict(BASE_ENV, NAOTA_STATE_DIR=str(STATE))
    with contextlib.suppress(Exception):
        return json.loads(run_python(ENGINE_PROBE, probe_env, 120))
    return {}


def find_claude_cli():
    return run_python(CLI_PROBE, BASE_ENV, 60)


def auth_status_in(cli, cwd):
    return json.loads(capture([cli, "auth", "status", "--json"], cwd, BASE_ENV, 60).stdout or "{}")


def gate_refusal(cli, gate):
    """Lý do cổng xác thực không cho đi tiếp, hay chuỗi rỗng khi đạt; ghi thêm chi tiết vào `gate`."""
    engines = engines_in_effect()
    gate["engines"], gate["approved"] = engines, APPROVED
    same_engines, engines_why = G.check_engines(engines, APPROVED)
    if not same_engines:
        return "engine sẽ chạy khác cấu hình đã duyệt: " + engines_why
    if not cli:
        return "không tìm thấy binary claude"
    try:
        gate["cli_version"] = (capture([cli, "--version"], BRAIN, BASE_ENV, 60).stdout or "").strip()[:60]
        statuses = {"chat": auth_status_in(cli, BRAIN), "background": auth_status_in(cli, BACKGROUND_CWD)}
    except Exception as err:  # noqa: BLE001
        return f"không chạy được auth status: {type(err).__name__}"
    gate["auth"] = {where: G.auth_metadata(status) for where, status in statuses.items()}
    for where, status in statuses.items():
        auth_ok, auth_why = G.check_auth_status(status)
        if not auth_ok:
            return f"{where}: {auth_why}"
    config_dir = Path(statuses["chat"].get("configDirectory") or (Path.home() / ".claude"))
    candidates = G.settings_paths(config_dir, BRAIN) + G.settings_paths(config_dir, BACKGROUND_CWD)[2:4]
    gate["settings"] = G.scan_settings(candidates)
    gate["managed_sources"] = G.managed_sources(config_dir)
    gate["not_assessed"] = G.ancillary_sources(candidates)
    if gate["settings"]["risky"]:
        return "nguồn settings có apiKeyHelper hay env chọn nhà cung cấp/khoá"
    if gate["managed_sources"]:
        return "có nguồn settings do quản trị đặt; môi trường này pilot chưa hỗ trợ"
    return ""


def subscription_gate(cli):
    """Cổng y như bộ chạy maintain (review e2e P1-2 và vòng 2), không gọi model."""
    gate = {"cli_found": bool(cli), "ok": False, "why": ""}
    refusal = gate_refusal(cli, gate)
    if refusal:
        gate["why"] = refusal
    else:
        gate["ok"] = True
    return gate


def start_server(phase, tick_paused):
    dirs = {"NAOTA_STATE_DIR": str(STATE), "BRAINS_DIR": str(BRAINS)}
    return SRV.start(phase, tick_paused, dirs)


def goals_db():
    return RS.GoalStore(GOALS_DB_PATH)


def sessions_db():
    return SS.SessionStore(STATE / "conversations.db")


def query_resonance(sql, args=()):
    """Đọc thẳng kho resonance; kho chưa có hoặc câu lệnh lỗi thì trả danh sách rỗng."""
    if not GOALS_DB_PATH.exists():
        return []
    with contextlib.closing(sqlite3.connect(str(GOALS_DB_PATH))) as conn:
        with contextlib.suppress(Exception):
            return conn.execute(sql, args).fetchall()
    return []


def scalar(sql):
    found = query_resonance(sql)
    return int(found[0][0]) if found else 0


def all_goals():
    store = goals_db()
    ids = [row[0] for row in query_resonance("SELECT id FROM goals WHERE brain_id=?", (BRAIN_KEY,))]
    return [store.get(P, goal_id) for goal_id in ids]


def session_goals(session_id):
    return [goal for goal in all_goals() if goal.session_id == session_id]


def background_calls():
    per_goal = scalar("SELECT COALESCE(SUM(calls_used),0) FROM goals")
    ledger = scalar("SELECT COUNT(*) FROM call_ledger WHERE status='used'")
    return per_goal + ledger


def work_actions(goal_id, revision=None):
    picked = []
    for act in goals_db().actions(P, goal_id):
        if act["kind"] != "work":
            continue
        if revision is None or act["revision"] == revision:
            picked.append(act)
    return picked


OUTBOX_SQL = "SELECT id, goal_id, kind, payload_json, delivered_at FROM outbox WHERE goal_id=? ORDER BY id"


def notices(goal_id):
    return H.outbox_rows(query_resonance(OUTBOX_SQL, (goal_id,)))


def notice_in_session(sid_, gid, kind, revision):
    """Tin MỚI của đúng giai đoạn (loại, revision), trong đúng phiên và có biên nhận (review bộ chạy, P2-2)."""
    outbox = notices(gid)
    return H.stage_notice(outbox, reports(sid_), gid, kind, revision)


def reports(session_id):
    store = sessions_db()
    found = []
    replies = [msg for msg in store.get_messages(session_id) if msg["role"] == "assistant"]
    for reply in replies:
        for block in R.parse_goal_blocks(reply.get("content") or ""):
            key = block.get("report") or ""
            receipt = None
            if key:
                receipt = store.report_receipt(session_id, key, block["goal_id"])
            entry = dict(message_id=reply["id"], goal_id=block["goal_id"], report=key, receipt=bool(receipt))
            found.append(entry)
    return found


def report_keys(session_id):
    return [entry["report"] for entry in reports(session_id) if entry["report"]]


def kanban_tasks():
    with contextlib.suppress(Exception):
        kanban = sqlite3.connect(str(STATE / "kanban.sqlite3"))
        rows = kanban.execute("SELECT title, status FROM tasks").fetchall()
        kanban.close()
        return [dict(title=title, status=status) for title, status in rows]
    return []


def wait_until(predicate, timeout, step=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        outcome = predicate()
        if outcome:
            return outcome
        time.sleep(step)
    return predicate()


def clip(value, limit=3000):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    extra = len(text) - limit
    return text if extra <= 0 else text[:limit] + f"...(+{extra})"


def open_socket():
    import websockets

    return websockets.connect(WS_URL, origin=ORIGIN, max_size=None)


async def ws_hello():
    async with open_socket() as sock:
        greeting = await asyncio.wait_for(sock.recv(), 20)
    return json.loads(greeting).get("type")


TOOL_FRAMES = ("tool_call", "tool", "tool_result")
TEXT_FRAMES = ("response", "stream", "text")
TOOL_FIELDS = ("type", "tool", "name", "detail", "content", "input")


def tool_frame_brief(o):
    return {key: clip(o.get(key)) for key in TOOL_FIELDS if o.get(key) not in (None, "")}


async def _ws_chat(message, session_id=None, timeout=900):
    frames, tools, pieces = [], [], []
    sid_seen = session_id
    done = {}
    async with open_socket() as sock:
        await asyncio.wait_for(sock.recv(), 20)
        payload = {"message": message, "brain": "brain"}
        if session_id:
            payload["session_id"] = session_id
        await sock.send(json.dumps(payload))
        give_up_at = time.time() + timeout
        while time.time() < give_up_at:
            o = json.loads(await asyncio.wait_for(sock.recv(), timeout))
            kind = o.get("type")
            frames.append(kind)
            sid_seen = sid_seen or o.get("session_id")
            if kind in TOOL_FRAMES:
                tools.append(tool_frame_brief(o))
            if kind in TEXT_FRAMES and o.get("content"):
                pieces.append(str(o.get("content")))
            if kind != "turn_done":
                continue
            done = {"engine_status": o.get("engine_status")}
            done.update(engine_error=o.get("engine_error"), turn_status=o.get("turn_status"))
            break
    return sid_seen, frames, tools, "".join(pieces)[-6000:], done


TOKEN_MIN_S = 600


def token_ready(label):
    """Ngay TRƯỚC khi gửi (pilot lần 4), kiểm token đăng nhập Claude còn đủ hạn cho cả lượt, để lượt khỏi phải làm mới
    token giữa chừng (lúc ấy dễ đụng một tiến trình Claude Code khác cũng đang làm mới). Chỉ đọc trường expiresAt qua
    claude_token_gate.han_token, không đọc hay ghi token. Hạn còn dưới TOKEN_MIN_S hoặc không đọc được thì ghi lỗi kỹ
    thuật, cổng chi phí đóng, lượt KHÔNG được gửi và không giữ chỗ trong sổ. Cách này giảm rủi ro chứ không xoá hết
    xung đột."""
    if not REAL:
        return True
    sys.path.insert(0, str(Path(ROOT) / "server"))
    import claude_token_gate

    expires = claude_token_gate.han_token()
    left = None if not expires else round(expires - time.time())
    STAGES.setdefault("token_check", {})[label] = left
    enough = left is not None and left >= TOKEN_MIN_S
    return check(f"{label} token đăng nhập còn ít nhất {TOKEN_MIN_S} giây trước khi gửi (còn {left})", enough)


def frame_counts(frames):
    kinds = sorted(set(filter(None, frames)))
    return {kind: frames.count(kind) for kind in kinds}


def files_written_since(before):
    return G.snapshot_diff(before, G.snapshot_files(BRAIN))


def chat_turn(label, message, session_id=None):
    """MỘT lượt chat qua cổng chi phí và sổ lượt (H.chat_turn): giữ chỗ trước khi gửi, lỗi hay hết giờ vẫn tính."""
    token_ready(label)  # hỏng thì cổng đã đóng, H.chat_turn dừng trước khi giữ chỗ hay gửi
    snapshot = G.snapshot_files(BRAIN)
    t0 = time.time()

    def send():
        return asyncio.run(_ws_chat(message, session_id))

    try:
        reply, status = H.chat_turn(CHECKS, TURNS, label, send)
    except H.GateClosed as closed:
        # Lượt hỏng vẫn để dấu vết trong báo cáo (khung, công cụ, câu trả lời, trạng thái engine) rồi mới dừng.
        broken = getattr(closed, "result", None)
        if broken is not None:
            _sid, frames, tools, answer, done = broken
            STAGES[label] = {
                "seconds": round(time.time() - t0, 1),
                "turn_done": done,
                "frames": frame_counts(frames),
                "tool_frames": tools,
                "final_answer": answer,
                "files_written": files_written_since(snapshot),
            }
        raise
    sid_, frames, tools, answer, done = reply
    summary = {
        "seconds": round(time.time() - t0, 1),
        "ledger_status": status,
        "turn_done": done,
        "frames": frame_counts(frames),
        "completed": status == "done",
        "tool_frames": tools,
        "search_calls": G.search_calls(tools),
        "goal_or_task_calls": G.goal_tool_calls(tools),
        "files_written": files_written_since(snapshot),
        "final_answer": answer,
        # Không sửa mã sản phẩm thì bên ngoài không đọc được danh sách tool trong tin `init` của Claude Code.
        "init_tool_list": "not_observable",
    }
    return sid_, summary


def call_api(method, path, params_extra=None, **kw):
    import httpx

    query = dict({"brain": "brain"}, **(params_extra or {}))
    reply = httpx.request(method, ORIGIN + path, params=query, headers={"Origin": ORIGIN}, timeout=30, **kw)
    with contextlib.suppress(Exception):
        return reply.status_code, reply.json()
    return reply.status_code, {}


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    target = Path(path) if path else None
    return sha256_hex(target.read_bytes()) if target and target.is_file() else ""


def text_hash(text):
    return sha256_hex(text.encode("utf-8"))


def short_hash(value):
    return sha256_hex(str(value).encode())[:12]


def saved_copy_path(label):
    report = Path(OUT)
    return report.with_name(f"{report.stem}-{label}.md")


def preserve(tag):
    """Chép NGUYÊN VẸN file sản phẩm (nếu có) ra cạnh báo cáo, kể cả khi pilot dừng sớm (review pilot lần 2)."""
    product = BRAIN / DELIV
    present = product.is_file()
    if OUT and present:
        copy = G.preserve_artifact(product, saved_copy_path(tag))
        copy["exists"] = True
        return copy
    return {"saved": "", "sha256": file_hash(product), "ok": False, "exists": present}


def preserve_work_outputs(goal_id):
    """Như H.preserve_work_outputs (review mã bàn giao, P2-1): lưu cả bản chưa có receipt, gắn nhãn unverified."""

    def keep(src, label):
        return G.preserve_artifact(src, saved_copy_path(label))

    return H.preserve_work_outputs(goals_db(), P, goal_id, DELIV, OUT, keep)


CRITERION_FIELDS = ("id", "evaluator", "description", "params")


def goal_view(goal):
    intent = goals_db().get_intent(P, goal.intent_id) or {}
    view = {name: getattr(goal, name) for name in ("id", "revision", "status", "mode", "stage", "understanding")}
    view["horizon"] = goal.horizon
    view["deliverable"] = R._deliverable_rel(goal)
    view["criteria"] = [{name: crit.get(name) for name in CRITERION_FIELDS} for crit in goal.criteria]
    view["constraints"] = list(goal.constraints)
    view["intent_sha"] = text_hash(str(intent.get("text") or ""))
    view["prev_intent_id"] = intent.get("prev_intent_id")
    view["intent_id"] = goal.intent_id
    return view


ROUTING_SOURCES = {
    "repo_CLAUDE.md": ("CLAUDE.md",),
    "main.py": ("server", "main.py"),
    "naota_goal_plugin": ("system", "plugins", "naota-goal", "plugin.py"),
    "naota_task_plugin": ("system", "plugins", "naota-task", "plugin.py"),
}


def routing_versions():
    versions = {"agent_file": file_hash(AGENT_FILE)[:16]}
    for name, parts in ROUTING_SOURCES.items():
        versions[name] = file_hash(Path(ROOT).joinpath(*parts))[:16]
    return versions


SETTLED_KINDS = {"goal.waiting_human", "goal.succeeded", "goal.blocked", "goal.guard", "goal.publish_conflict"}


def settle_work(goal_id, revision, timeout=420):
    """Đợi revision này có kết cục (tin chờ người dùng, xong, bị chặn, xung đột CỦA ĐÚNG revision; hoặc một lượt việc
    nền của revision đã xong) VÀ mọi tin báo đã giao. Không dựa vào run_state, vì trạng thái chờ của revision trước còn
    nguyên tới khi revision mới được đánh giá. Bản tiếp nhận từ chat không có lượt việc nền nào."""

    def settled():
        outbox = notices(goal_id)
        work_over = any(act["status"] != "running" for act in work_actions(goal_id, revision))
        has_outcome = any(row["revision"] == revision and row["kind"] in SETTLED_KINDS for row in outbox)
        if not (work_over or has_outcome):
            return None
        all_delivered = all(row["delivered"] for row in outbox)
        return "done" if all_delivered else None

    return wait_until(settled, timeout)


def adoption_check(stage, goal_id, revision, acts, ceiling_left):
    """Như H.adoption_contract (review mã bàn giao, P2-2): làm lại vô ích bị bác, sửa vì chưa đạt thì được phép."""
    same_revision = [a for a in goals_db().assessments(P, goal_id) if int(a.get("revision") or 0) == int(revision)]
    notes = STAGES[stage]
    notes["assessments"] = [{"verdict": a.get("verdict"), "rationale": a.get("rationale")} for a in same_revision]
    notes["work_reasons"] = [(act.get("intent") or {}).get("last_verdict") for act in acts]
    ok, name = H.adoption_contract(acts, ceiling_left, APPROVED.get("aux") or {})
    return check(stage + " " + name, ok)


def adoption(goal_id, revision):
    """Sự kiện host tiếp nhận bản chat của đúng revision (biên nhận Write đã đối chiếu với bytes trên đĩa)."""
    wanted = ("artifact_adopted", revision)
    return [ev for ev in goals_db().events(P, goal_id) if (ev.get("kind"), ev.get("revision")) == wanted]


RECEIPT_FIELDS = ("status", "error_code", "engine", "tool_calls_observed", "output_sha256", "usage")


def receipt_brief(act):
    receipt = act.get("receipt") or {}
    return {name: receipt.get(name) for name in RECEIPT_FIELDS}


def last_receipt(acts):
    if not acts:
        return {}
    return acts[-1]["receipt"]


def has_human_criterion(goal):
    return "human_confirmation" in [crit.get("evaluator") for crit in goal.criteria]


def agent_record():
    return goals_db().agent(BRAIN_KEY, AGENT_SLUG) or {}


def restart_and_settle(stage, phase, goal_id, revision):
    """Tắt server đang chạy, dựng server mới (nhịp chạy), rồi đợi revision có kết cục."""
    SRV.kill()
    notes = STAGES[stage] = {"start_s": start_server(phase, tick_paused=False)}
    t0 = time.time()
    settle_work(goal_id, revision)
    notes["work_s"] = round(time.time() - t0, 1)
    acts = work_actions(goal_id, revision)
    run_state = goals_db().run_state(P, goal_id) or {}
    notes["receipts"] = [receipt_brief(act) for act in acts]
    notes["run_state"] = run_state
    notes["notices"] = notices(goal_id)
    notes["calls"] = background_calls()
    return acts, run_state


rep = {
    "mode": MODE,
    "scenario": "achieve_feedback_v1",
    "chat_limit": CHAT_LIMIT,
    "phase_ceiling": PHASE_CEILING,
    "max_calls": MAX_CALLS,
    "unit": "lượt engine cấp host (không phải số request nội bộ hay token)",
    "inputs": {
        "user_msg": USER_MSG,
        "user_msg_sha256": text_hash(USER_MSG),
        "feedback_msg": FEEDBACK_MSG,
        "feedback_msg_sha256": text_hash(FEEDBACK_MSG),
        "deliverable": DELIV,
    },
    "review_checklist": REVIEW_CHECKLIST,
    "stages": {},
    "artifacts": {},
    "simulated_acceptance": False,
}
STAGES, ARTIFACTS = rep["stages"], rep["artifacts"]
RUN_STARTED = time.time()
CLI = find_claude_cli() if REAL else ""
SRV = H.Server(root=ROOT, port=PORT, base=SANDBOX, env0=BASE_ENV, phase_ceiling=PHASE_CEILING, checks=CHECKS, cli=CLI)
CURRENT = {"goal": None}


def stage_s0():
    """Server A (giai đoạn 1, nhịp dừng); cổng xác thực đứng trước mọi tin chat."""
    STAGES["S0"] = {"start_s": start_server(1, tick_paused=True)}
    rep["routing_versions"] = routing_versions()
    if REAL:
        gate = rep["auth_gate"] = subscription_gate(CLI)
        verdict = gate.get("why") or "đạt"
        gate_name = (
            "cổng xác thực: đúng binary engine dùng, gói thuê bao Anthropic gốc, settings không có đường "
            f"API/đám mây ({verdict})"
        )
        if not check(gate_name, gate["ok"]):
            raise ContractStop("S0: chưa chứng minh được là chỉ dùng gói thuê bao, nên không gửi tin nào")
    greeted = asyncio.run(ws_hello())
    check("S0 server thật chạy được, WebSocket /ws chấp nhận kết nối sau khi kiểm Origin", greeted == "hello")


def goal_request(session_id, message_id):
    ref = R.message_ref(session_id, message_id)
    return call_api("POST", "/goal-requests", json={"message_ref": ref})[0]


def no_model_calls():
    return background_calls() == 0


def stage_s0b():
    """A1: thử ba cửa của cổng trợ lý, KHÔNG gọi model. Trả id phiên trợ lý."""
    notes = STAGES["S0b"] = {}
    channel = "agent:" + AGENT_SLUG
    sid = (call_api("POST", "/sessions/new", data={"brain": "brain", "channel": channel})[1] or {}).get("id")
    store = sessions_db()
    # Phiên chat thường do trình duyệt tự đặt id; kho phiên tạo nó với kênh web, không qua /sessions/new.
    plain_sid = store.create_session(brain=BRAIN_KEY, engine="cli")
    check(
        "S0b tạo được phiên trợ lý qua host (kênh agent:<slug>) và một phiên chat thường",
        bool(sid) and bool(plain_sid),
    )
    plain_msg = store.append_message(plain_sid, "user", USER_MSG)
    agent_msg = store.append_message(sid, "user", USER_MSG)

    status = notes["plain_goal_request"] = goal_request(plain_sid, plain_msg)
    check("S0b phiên chat thường: /goal-requests trả 403, không gọi model", status == 403 and no_model_calls())
    status = notes["agent_off_goal_request"] = goal_request(sid, agent_msg)
    check("S0b trợ lý CHƯA bật: /goal-requests bị chặn (403), không gọi model", status == 403 and no_model_calls())

    toggle = {"slug": AGENT_SLUG, "enabled": True, "session_id": sid}
    status, answer = call_api("POST", "/resonance/agents/toggle", json=toggle)
    answer = answer or {}
    agent = answer.get("agent") or {}
    notes["toggle"] = {
        "code": status,
        "session": answer.get("session"),
        "config_version": agent.get("config_version"),
        "agent_key_hash": short_hash(agent.get("agent_key")),
    }
    switched_on = status == 200 and agent.get("enabled") is True and answer.get("session") == "ready"
    check("S0b chủ dự án bật Cộng hưởng cho trợ lý qua API: cấp mã, phiên trợ lý dùng được (ready)", switched_on)

    _status, answer = call_api("GET", "/resonance/agents", params_extra={"slug": AGENT_SLUG, "session_id": sid})
    answer = answer or {}
    row = next((item for item in answer.get("agents", []) if item.get("slug") == AGENT_SLUG), {})
    notes["agents_row"] = {"enabled": row.get("enabled"), "status": row.get("status"), "support": row.get("support")}
    listed_ok = row.get("enabled") is True and row.get("status") == "active" and answer.get("session") == "ready"
    check("S0b danh sách trợ lý khớp kho: bật, active, và đọc lại trạng thái phiên vẫn ready", listed_ok)
    if not REAL:
        # Dry: /goal-requests trên phiên trợ lý ĐÃ bật qua được cổng và tới bộ lập mục tiêu; engine bị chặn nên không
        # gọi model, không tạo mục tiêu (400). Real KHÔNG đi đường này (bộ lập mục tiêu sẽ gọi model).
        status = notes["agent_on_goal_request"] = goal_request(sid, agent_msg)
        check(
            "S0b dry: trợ lý đã bật: qua cổng, tới bộ lập mục tiêu, engine bị chặn nên 400, không gọi model",
            status == 400 and no_model_calls() and not all_goals(),
        )
        return sid
    support = row.get("support") or {}
    check(
        "S0b engine của trợ lý (bộ não chính đã duyệt) lập được mục tiêu và nhận bản chat",
        support.get("goal") is True and support.get("chat_output") is True,
        "contract",
    )
    return sid


DRY_PROPOSAL = {
    "understanding": "Bản hướng dẫn nhận hàng cho nhân viên mới, sửa theo góp ý tới khi anh dùng được",
    "relevant_quote": "Em lo việc này giúp anh tới khi anh thấy dùng được thì thôi",
    "mode": "achieve",
    "stage": "delivery",
    "horizon": {"kind": "review", "at_iso": "2027-01-20T09:00:00+07:00"},
    "criteria": [
        {
            "description": "Bản hướng dẫn có mục Lỗi hay gặp",
            "evaluator": "artifact_contract",
            "params": {"path": DELIV, "must_contain": ["Lỗi hay gặp"]},
        },
        {"description": "Anh xác nhận bản hướng dẫn dùng được", "evaluator": "human_confirmation"},
    ],
}


def dry_form_goal(sid):
    """Dry: lập mục tiêu bằng form_goal như tool naota_goal, gắn với trợ lý của phiên."""
    message_id = sessions_db().append_message(sid, "user", USER_MSG)
    agent = goals_db().agent(BRAIN_KEY, AGENT_SLUG)
    request = dict(
        principal=P,
        brain_root=BRAIN_KEY,
        session_id=sid,
        message_id=message_id,
        user_text=USER_MSG,
        constraints=[],
        budget_calls=4,
        proposal=DRY_PROPOSAL,
        agent_key=agent["agent_key"],
        agent_version=agent["config_version"],
    )
    deps = R.GoalDeps(engine_factory=lambda s, t: (None, {}), budget=R.CallBudget(0), store=goals_db())
    asyncio.run(R.form_goal(R.message_ref(sid, message_id), request, deps))


def new_kanban_tasks(before):
    return kanban_tasks()[len(before) :]


def stage_s1(sid):
    """Lượt chat 1: bộ não tự quyết. Trả mục tiêu duy nhất của phiên."""
    tasks_before = kanban_tasks()
    if not REAL:
        dry_form_goal(sid)
        STAGES["S1"] = {"dry": "mục tiêu lập bằng form_goal như tool naota_goal, gắn trợ lý của phiên"}
    else:
        turn_sid, turn = chat_turn("S1", USER_MSG, session_id=sid)
        STAGES["S1"] = turn
        check("S1 lượt chat kết thúc (turn_done) trong ĐÚNG phiên trợ lý", turn_sid == sid and turn["completed"])
    rep["session_id_hash"] = short_hash(sid)
    ARTIFACTS["after_S1"] = preserve("s1-chat")
    goals = session_goals(sid)
    added = new_kanban_tasks(tasks_before)
    rep["routing"] = {"S1_goals": len(goals), "S1_kanban_tasks": added}
    if added or len(goals) != 1:
        raise ContractStop(
            f"S1: bộ não lập {len(goals)} mục tiêu, giao {len(added)} việc Kanban; hợp đồng cần đúng một "
            "mục tiêu và không giao Kanban (ghi lại như một kết quả pilot, không chạy lại)"
        )
    goal = CURRENT["goal"] = goals[0]
    rep["goal_S1"] = goal_view(goal)
    same_agent = goal.agent_key == agent_record().get("agent_key")
    check("S1 mục tiêu gắn đúng trợ lý của phiên (A1)", same_agent, "contract")
    first_intent = goals_db().get_intent(P, goal.intent_id) or {}
    check(
        "S1 ý định gốc trùng khớp toàn bộ lời người dùng của tin vừa gửi",
        str(first_intent.get("text") or "").strip() == USER_MSG.strip(),
    )
    contract = [
        check("S1 mục tiêu kiểu achieve (đúng kiểu người dùng giao)", goal.mode == "achieve", "contract"),
        check(
            f"S1 sản phẩm của mục tiêu đúng file người dùng nêu ({DELIV})",
            R._deliverable_rel(goal) == DELIV,
            "contract",
        ),
        check(
            "S1 có tiêu chí người dùng xác nhận (giữ việc mở tới khi anh thấy dùng được)",
            has_human_criterion(goal),
            "contract",
        ),
    ]
    if not all(contract):
        raise ContractStop("S1: mục tiêu lệch hợp đồng của kịch bản; các chặng sau cần đúng kiểu, file và tiêu chí")
    if REAL:

        def card_placed():
            return [r for r in reports(sid) if r["goal_id"] == goal.id and r["receipt"]]

        check(
            "S1 thẻ mục tiêu được đặt vào đúng phiên sau lượt, có biên nhận của host", bool(wait_until(card_placed, 20))
        )
    idle = not work_actions(goal.id) and no_model_calls()
    check("S1 nhịp đang dừng: chưa có lượt việc nền nào", idle)
    return goal


def record_adoptions(stage, goal_id, revision):
    adopted = adoption(goal_id, revision)
    STAGES[stage]["adopted"] = [ev.get("payload") for ev in adopted]
    return adopted


def stage_s2(sid, g):
    """Tắt A, dựng B (giai đoạn 1, nhịp chạy): bản đầu. Trả số lượt việc nền đã dùng."""
    acts, run_state = restart_and_settle("S2", 1, g.id, g.revision)
    if not REAL:
        blocked = run_state.get("run_state") == "blocked"
        check("S2 dry: engine việc nền bị chặn trước khi gọi model", blocked and no_model_calls())
    else:
        adopted = record_adoptions("S2", g.id, g.revision)
        if not adopted:
            receipt_ok, receipt_why = H.work_receipt_ok(last_receipt(acts), APPROVED.get("aux") or {})
            check(
                f"S2 đúng một lượt việc nền làm bản đầu, receipt đúng hợp đồng ({receipt_why})",
                len(acts) == 1 and receipt_ok,
            )
        else:
            # Bản đầu được viết ngay trong lượt chat và host đã tiếp nhận. Trần là giới hạn, không phải chỉ tiêu.
            check("S2 bản đầu tiếp nhận từ chat đúng một lần", len(adopted) == 1)
            adoption_check("S2", g.id, g.revision, acts, PHASE_CEILING[1])
        published = goals_db().published(P, g.id, DELIV) or {}
        first_draft = ARTIFACTS["draft1"] = {
            **preserve("draft1"),
            "revision": g.revision,
            "published_sha256": published.get("sha256"),
        }
        product = BRAIN / DELIV
        check(
            "S2 bản đầu ở đúng file, bytes khớp hash host đã ghi khi đăng hay khi tiếp nhận",
            product.is_file() and bool(published) and file_hash(product) == published.get("sha256"),
        )
        check("S2 bản đầu được lưu nguyên vẹn ra ngoài thư mục tạm (hash khớp)", first_draft.get("ok") is True)
        waiting = run_state.get("run_state") == "waiting"
        check(
            "S2 sau bản đầu: chờ người dùng xác nhận", waiting and run_state.get("block_reason") == "human_confirmation"
        )
        notice_ok, notice_why = notice_in_session(sid, g.id, "goal.waiting_human", g.revision)
        STAGES["S2"]["notice"] = notice_why
        check(
            f"S2 tin báo BẢN ĐẦU (chờ xác nhận, revision {g.revision}) về đúng phiên, có biên nhận: {notice_why}",
            notice_ok,
        )
    used = background_calls()
    check("S2 giai đoạn 1 tiêu tối đa 1 lượt việc nền", used <= PHASE_CEILING[1])
    return used


SCHEDULER_WAIT_S = 75  # dài hơn hai nhịp lập lịch (30 giây)


def stage_s3(sid, g, calls_s2):
    """Tắt B, dựng C (giai đoạn 1, nhịp chạy): trạng thái giữ nguyên, không báo trùng, không gọi thêm."""
    SRV.kill()
    notes = STAGES["S3"] = {"start_s": start_server(1, tick_paused=False)}
    time.sleep(SCHEDULER_WAIT_S)
    again = goals_db().get(P, g.id)
    keys = report_keys(sid)
    intact = again is not None and (again.revision, again.status) == (g.revision, "active")
    check("S3 sau dựng lại: mục tiêu, revision và trạng thái còn nguyên", intact)
    check("S3 sau khi dựng lại: không có tin báo nào bị lặp", len(set(keys)) == len(keys))
    check("S3 trong lúc chờ người dùng: không có lượt model mới", calls_s2 == background_calls())
    if REAL:
        still_first = file_hash(BRAIN / DELIV) == ARTIFACTS["draft1"]["sha256"]
        check("S3 sản phẩm trên đĩa vẫn là bản đầu", still_first)
    status, answer = call_api("GET", f"/goals/{g.id}")
    check(
        "S3 API thẻ trả trạng thái sống của mục tiêu",
        status == 200 and (answer.get("goal") or {}).get("goal_id") == g.id,
    )
    SRV.kill()
    notes["restart_D_s"] = start_server(1, tick_paused=True)


DRY_CHANGE = {
    "constraints": [
        "Bước đối chiếu phiếu giao có một ví dụ cụ thể",
        "Có bước chụp ảnh hàng hỏng trước khi ký",
    ],
    "relevant_quote": "em thêm một ví dụ cụ thể",
}


def dry_revise(sid, g, before):
    """Dry: nối góp ý bằng revise_goal như naota_goal op=update."""
    message_id = sessions_db().append_message(sid, "user", FEEDBACK_MSG)
    context = dict(
        message_ref=R.message_ref(sid, message_id),
        session_id=sid,
        message_id=message_id,
        user_text=FEEDBACK_MSG,
        constraints=[],
        user_unsure=False,
        reason="góp ý của người dùng",
        agent_key=g.agent_key,
        agent_version=agent_record().get("config_version"),
    )
    try:
        R.revise_goal(goals_db(), P, g.id, before.revision, DRY_CHANGE, context)
    except Exception as err:  # noqa: BLE001
        check(f"S4 dry: revise_goal nhận góp ý ({type(err).__name__}: {err})", False)


def stage_s4(sid, g, calls_s2):
    """Lượt chat 2 (góp ý) trên server D đang dừng nhịp. Trả mục tiêu sau khi sửa."""
    before = goals_db().get(P, g.id)
    tasks_before = kanban_tasks()
    if not REAL:
        dry_revise(sid, g, before)
        STAGES["S4"] = {"dry": "góp ý nối bằng revise_goal như naota_goal op=update"}
    else:
        turn_sid, turn = chat_turn("S4", FEEDBACK_MSG, session_id=sid)
        STAGES["S4"] = turn
        check("S4 lượt chat kết thúc trong CÙNG phiên", turn_sid == sid and turn["completed"])
    g4 = goals_db().get(P, g.id)
    goals = session_goals(sid)
    added = new_kanban_tasks(tasks_before)
    rep["routing"]["S4_goals"] = len(goals)
    rep["routing"]["S4_kanban_tasks"] = added
    rep["routing"]["S4_revision"] = [before.revision, g4.revision]
    ARTIFACTS["after_S4"] = preserve("s4-chat")
    joined = len(goals) == 1 and not added and g4.revision == before.revision + 1
    if not joined:
        raise ContractStop(
            f"S4: góp ý không nối vào mục tiêu đang mở (mục tiêu {len(goals)}, Kanban {len(added)}, revision "
            f"{before.revision}->{g4.revision}); ghi nhận, không thử lại"
        )
    rep["goal_S4"] = goal_view(g4)
    new_intent = goals_db().get_intent(P, g4.intent_id) or {}
    check(
        "S4 ý định mới là đúng lời góp ý và nối về ý định trước",
        str(new_intent.get("text") or "").strip() == FEEDBACK_MSG.strip()
        and new_intent.get("prev_intent_id") == before.intent_id,
    )
    kept = set(before.constraints).issubset(g4.constraints)
    check(
        "S4 giữ ràng buộc cũ, đường dẫn sản phẩm và tiêu chí người dùng xác nhận",
        kept and R._deliverable_rel(g4) == DELIV and has_human_criterion(g4),
        "contract",
    )
    rework = any(wake["kind"] == "work" for wake in goals_db().wakes(P, g.id))
    unclaimed = not work_actions(g.id, g4.revision)
    check("S4 có lịch làm lại cho revision mới, chưa ai nhận (nhịp dừng)", rework and unclaimed)
    check("S4 lượt chat không tiêu lượt việc nền", calls_s2 == background_calls())
    return g4


def stage_s5(sid, g, g4, calls_s2):
    """Tắt D, dựng E (giai đoạn 2, nhịp chạy, trần cộng dồn 2): bản sửa. Trả số lượt việc nền sau chặng."""
    acts, run_state = restart_and_settle("S5", 2, g.id, g4.revision)
    if not REAL:
        check("S5 dry: engine việc nền vẫn bị chặn, không gọi model", no_model_calls())
    else:
        adopted = record_adoptions("S5", g.id, g4.revision)
        if not adopted:
            receipt_ok, receipt_why = H.work_receipt_ok(last_receipt(acts), APPROVED.get("aux") or {})
            check(
                f"S5 đúng một lượt bản sửa cho revision mới, receipt đúng hợp đồng ({receipt_why})",
                len(acts) == 1 and receipt_ok,
            )
        else:
            check("S5 bản sửa tiếp nhận từ chat (lượt góp ý tự Write) đúng một lần", len(adopted) == 1)
            adoption_check("S5", g.id, g4.revision, acts, PHASE_CEILING[2] - calls_s2)
        published = goals_db().published(P, g.id, DELIV) or {}
        second = ARTIFACTS["draft2"] = {
            **preserve("draft2"),
            "revision": g4.revision,
            "published_sha256": published.get("sha256"),
            "feedback_sha256": text_hash(FEEDBACK_MSG),
        }
        on_disk = file_hash(BRAIN / DELIV)
        check(
            "S5 bản sửa đã đăng: bytes khớp hash host, khác bản đầu",
            on_disk == published.get("sha256") and on_disk != ARTIFACTS["draft1"]["sha256"],
        )
        check("S5 bản sửa được lưu nguyên vẹn (hash khớp)", second.get("ok") is True)
        check("S5 sau bản sửa: chờ người dùng xác nhận", run_state.get("block_reason") == "human_confirmation")
        # Tin của BẢN SỬA phải đúng loại và revision mới; tin bản đầu (revision cũ) hay thẻ reframe không tính.
        notice_ok, notice_why = notice_in_session(sid, g.id, "goal.waiting_human", g4.revision)
        STAGES["S5"]["notice"] = notice_why
        check(f"S5 tin báo BẢN SỬA (revision {g4.revision}) về đúng phiên, có biên nhận: {notice_why}", notice_ok)
        keys = report_keys(sid)
        check("S5 không có tin báo lặp trong phiên", bool(keys) and len(set(keys)) == len(keys))
    within = background_calls() <= PHASE_CEILING[2]
    check("S5 tổng lượt việc nền không vượt trần giai đoạn 2", within)
    used = background_calls()
    time.sleep(SCHEDULER_WAIT_S)
    check("S5 lúc chờ người dùng: không gọi thêm", used == background_calls())
    return used


def stage_s6(sid, g, g4, calls_s5):
    """Xác nhận từng tiêu chí người dùng của revision đang hiệu lực (MÔ PHỎNG)."""
    v = call_api("GET", f"/goals/{g.id}")[1].get("goal") or {}
    human = [crit for crit in v.get("criteria", []) if crit.get("evaluator") == "human_confirmation"]
    STAGES["S6"] = {
        "human_criteria": [crit.get("id") for crit in human],
        "artifact_ref": v.get("artifact_ref"),
        "revision": v.get("revision"),
    }
    if not REAL:
        revision = v.get("revision", 1)
        feedback = {"kind": "goal_fit_confirmed", "expected_revision": revision}
        status = call_api("POST", f"/goals/{g.id}/feedback", json=feedback)[0]
        check("S6 dry: POST feedback qua kiểm Origin của server thật: 200", status == 200)
        pause = {"command": "pause", "expected_revision": revision}
        status = call_api("POST", f"/goals/{g.id}/commands", json=pause)[0]
        check("S6 dry: lệnh tạm dừng vẫn có hiệu lực", status == 200 and goals_db().get(P, g.id).paused)
    else:
        rep["simulated_acceptance"] = True
        current = bool(v.get("artifact_ref")) and v.get("revision") == g4.revision
        check("S6 có sản phẩm của revision hiện hành để xác nhận", current)
        check("S6 có ít nhất một tiêu chí người dùng xác nhận", len(human) > 0)
        for crit in human:
            status, _answer = H.accept(CHECKS, call_api, g.id, v, crit)  # qua cổng: đã có kiểm hỏng thì không bấm
            check(f"S6 bấm Đạt yêu cầu cho tiêu chí {crit['id']} qua API (mô phỏng): 200", status == 200)

        def succeeded_and_reported():
            if goals_db().get(P, g.id).status == "succeeded":
                return notice_in_session(sid, g.id, "goal.succeeded", v["revision"])[0]
            return False

        succeeded = wait_until(succeeded_and_reported, 120)
        why = STAGES["S6"]["notice"] = notice_in_session(sid, g.id, "goal.succeeded", v["revision"])[1]
        check(
            f"S6 mục tiêu đạt và tin THÀNH CÔNG về đúng phiên, có biên nhận ({why}); đường API, KHÔNG phải "
            "nghiệm thu nội dung",
            bool(succeeded),
        )
    check("S6 xác nhận không gọi thêm model", calls_s5 == background_calls())


def run_pilot():
    stage_s0()
    sid = stage_s0b()
    goal = stage_s1(sid)
    after_first = stage_s2(sid, goal)
    stage_s3(sid, goal, after_first)
    revised = stage_s4(sid, goal, after_first)
    after_second = stage_s5(sid, goal, revised, after_first)
    stage_s6(sid, goal, revised, after_second)


def record_final_goal(goal):
    with contextlib.suppress(Exception):
        rep["goal_final"] = goal_view(goals_db().get(P, goal.id))
        rep["notices_final"] = notices(goal.id)
    try:
        rep["work_outputs"], saved = preserve_work_outputs(goal.id)
    except Exception as err:  # noqa: BLE001
        rep["work_outputs"], saved = {"error": f"{type(err).__name__}: {err}"}, False
    if saved:
        return
    # Bản duy nhất của một lượt việc nền chưa lưu được thì KHÔNG dọn sandbox; nói rõ chỗ còn giữ.
    os.environ["NAOTA_RESONANCE_E2E_KEEP"] = "1"
    print("CẢNH BÁO: chưa lưu được đầu ra việc nền; giữ nguyên sandbox để lấy lại bằng tay.")


def git_output(*args):
    return subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, timeout=10).stdout.strip()


def git_state():
    with contextlib.suppress(Exception):
        head = git_output("rev-parse", "HEAD")
        dirty = git_output("status", "--porcelain", "--", "server", "system")
        return head, bool(dirty)
    return "", None


def acceptance_verdict():
    # Dừng theo hợp đồng KHÁC lỗi kỹ thuật KHÁC lệch hợp đồng. Kỹ thuật đạt thì nội dung CHỜ người review.
    for bucket, verdict in ((CHECKS.fails, "technical_failed"), (CHECKS.contract, "contract_failed")):
        if bucket:
            return verdict
    if rep.get("stopped"):
        return "stopped"
    return "pending_content_review" if REAL else "dry_ok"


def write_report():
    text = json.dumps(rep, ensure_ascii=True, indent=2) + "\n"
    for private in (str(SANDBOX), str(Path.home())):
        escaped = json.dumps(private)[1:-1]
        text = text.replace(escaped, "<path>")
    Path(OUT).write_text(text, encoding="utf-8", newline="\n")


def finish():
    SRV.kill()
    ARTIFACTS["final"] = ARTIFACTS.get("draft2") or preserve("final")
    goal = CURRENT["goal"]
    if goal is not None:
        record_final_goal(goal)
    chat_used, background_used = TURNS.used(), background_calls()
    rep["host_engine_turns"] = {
        "chat": chat_used,
        "chat_ledger": TURNS.entries(),
        "background": background_used,
        "total": chat_used + background_used,
    }
    check(
        f"tổng lượt engine cấp host trong trần {MAX_CALLS} (chat {CHAT_LIMIT}, việc nền {PHASE_CEILING[2]})",
        chat_used <= CHAT_LIMIT and background_used <= PHASE_CEILING[2],
    )
    rep["servers"] = SRV.started
    rep["seconds_total"] = round(time.time() - RUN_STARTED, 1)
    verdict = rep["acceptance"] = acceptance_verdict()
    rep["content_review"] = "pending" if verdict == "pending_content_review" else "not_applicable"
    rep["checks"] = CHECKS.log
    rep["commit"], rep["server_dirty"] = git_state()
    summary = {key: rep[key] for key in ("mode", "acceptance", "host_engine_turns", "seconds_total") if key in rep}
    print("E2E_REPORT " + json.dumps(summary, ensure_ascii=False))
    if OUT:
        write_report()
    if not os.environ.get("NAOTA_RESONANCE_E2E_KEEP"):
        shutil.rmtree(SANDBOX, ignore_errors=True)


try:
    run_pilot()
except ContractStop as stop:
    print(f"DỪNG: {stop}")
    rep["stopped"] = str(stop)
except H.GateClosed as closed:
    # Cổng chi phí đóng: hoặc đã có kiểm hỏng (kết luận theo kiểm đó), hoặc hết lượt/lượt chat lỗi (lỗi kỹ thuật).
    print(f"DỪNG (cổng chi phí): {closed}")
    rep["stopped"] = str(closed)
    if not CHECKS.failures():
        check(f"lượt chat hoàn tất trong hạn mức ({closed})", False)
except Exception as err:  # noqa: BLE001
    check(f"bộ chạy không lỗi ({type(err).__name__}: {err})", False)
finally:
    finish()

OUTCOME = rep.get("acceptance")
if OUTCOME == "pending_content_review":
    print(
        "\nOK (kỹ thuật): mọi kiểm kỹ thuật đạt. Nội dung CHỜ người review trên hai bản đã lưu; CHƯA nghiệm thu pilot."
    )
    sys.exit(0)
elif OUTCOME == "dry_ok":
    print("\nOK")
else:
    problems = CHECKS.fails + CHECKS.contract
    print(f"\n{OUTCOME}: {len(CHECKS.fails)} lỗi kỹ thuật, {len(CHECKS.contract)} lệch hợp đồng", problems)
    sys.exit(1)
