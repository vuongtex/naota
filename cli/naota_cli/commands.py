"""What each `naota` subcommand does. Every function returns the process exit code (0 = ok).

The CLI is a thin client: it only calls endpoints the server ALREADY exposes and never decides
anything on the server's behalf. Logic that creeps in here would slowly grow a second Naota
inside the terminal, so it stays out.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

from . import config as cfgmod
from . import render as r
from .client import Client, LoiNaota

LOCAL_URL = "http://127.0.0.1:7777"
EXIT_WORDS = {"/thoat", "/quit", "/exit"}
SAVING_NAMES = {"off": "Tắt", "saving": "Tối ưu", "max": "Siêu tiết kiệm"}
# Polled every half second for 30 s: a first start still loads models and registries.
POLLS, POLL_GAP = 60, 0.5

# Words the user reads, gathered in one place.
MSG_STREAM_EMPTY = "Máy chủ đóng luồng mà chưa trả câu nào."
MSG_TURN_FAILED = "Lượt chat thất bại."
MSG_TOKEN_HINT = "Tạo token ở dashboard: Tích hợp > Token API, rồi dán vào đây."
MSG_NO_DIAGNOSTICS = "(token này không xem được chẩn đoán)"
MSG_NO_PROFILES = "Chưa có hồ sơ nào. Chạy: naota login <địa-chỉ>"
MSG_TASK_FAILED = "Không giao được việc."
MSG_READ_FAILED = "Không đọc được file."
MSG_NOT_INSTALLED = (
    "Không thấy bản cài Naota trên máy này.\n"
    "naota up chỉ khởi động Naota đã cài sẵn - nó KHÔNG chứa server bên trong.\n"
    "Cách xử lý: đặt NAOTA_HOME trỏ tới thư mục Naota, hoặc chạy lệnh này từ trong "
    "thư mục đó, hoặc dùng `naota login <địa-chỉ>` để nối tới một Naota đang chạy "
    "ở nơi khác."
)
MSG_SLOW_START = "Bật rồi nhưng máy chủ chưa trả lời sau 30 giây. Xem log trong thư mục Naota."


# ---------------------------------------------------------------- shared helpers


def _fail(message) -> int:
    r.loi(str(message))
    return 1


def _option(args, name) -> str:
    return (getattr(args, name, "") or "").strip()


def _profile(args) -> dict:
    return cfgmod.ho_so(getattr(args, "profile", "") or "")


def _client(args) -> Client:
    chosen = _profile(args)
    return Client(chosen.get("url") or "", chosen.get("token") or "")


def _brain(args) -> str:
    return getattr(args, "brain", "") or _profile(args).get("brain") or ""


def _hostname() -> str:
    try:
        return socket.gethostname()
    except Exception:
        return ""


def _read_line(prompt):
    """One stripped line from the keyboard; None once input ends (Ctrl+D or Ctrl+C)."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        sys.stderr.write("\n")
        return None


# ---------------------------------------------------------------- talking to Naota


def _chat_payload(args, question, session) -> dict:
    body = {"message": question, "brain": _brain(args), "session": session, "host": _hostname()}
    # Extras ride along only when given, so an ordinary question is sent exactly as before.
    # `agent` makes the turn run as that agent of the brain (its prompt, skills and model, in a
    # server session of its own); `project` has the server file the conversation under that
    # project of the brain before the turn, and it stays there afterwards.
    for extra in ("agent", "project"):
        if _option(args, extra):
            body[extra] = _option(args, extra)
    return body


class _StreamFailure(LoiNaota):
    """The stream ended in an `error` packet, or closed without an answer."""


def _streamed_answer(client, body):
    """The final `response` packet of a streamed turn; an `error` packet or none at all fails."""
    answer = None
    for packet in client.sse("/chat/stream", body):
        kind = packet.get("type")
        if kind == "error":
            raise _StreamFailure(packet.get("content") or "")
        if kind == "status":
            r.trang_thai(packet.get("content") or "")
        elif kind == "response":
            answer = packet
        # Mọi `type` lạ: BỎ QUA im lặng. New packet kinds from a newer server are expected,
        # and an older CLI must keep working when it meets one.
    if answer is None:
        raise _StreamFailure(MSG_STREAM_EMPTY)
    return answer


def hoi(args, cau: str, session: str = "") -> int:
    """Ask one question. On a terminal the turn is streamed (SSE) so progress shows; into a
    pipe the plain synchronous endpoint is used."""
    client = _client(args)
    body = _chat_payload(args, cau, session)
    if not sys.stderr.isatty() or getattr(args, "quiet", False):
        return _show_answer(client.post("/chat", body))
    try:
        answer = _streamed_answer(client, body)
    except _StreamFailure as problem:
        # Only what the stream itself reported becomes exit 1; transport errors propagate.
        return _fail(problem)
    return _show_answer(answer)


def _show_answer(reply: dict) -> int:
    text = reply.get("text") or ""
    if not reply.get("ok", True):
        return _fail(text or MSG_TURN_FAILED)
    r.tra_loi(text)
    for attached in reply.get("files") or []:
        r.trang_thai("file: " + str(attached))
    r.duong_chay(reply.get("ctx_path") or "")
    return 0


def chat(args) -> int:
    """Keep asking until the user leaves. One session id lasts the whole terminal session, so
    Naota follows the thread."""
    session = getattr(args, "session", "") or "t" + uuid.uuid4().hex[:8]
    r.tieu_de("Naota - gõ câu hỏi, Ctrl+D hoặc /thoat để ra. Phiên: " + session)
    while True:
        line = _read_line("› ")
        if line is None or line in EXIT_WORDS:
            return 0
        if not line:
            continue
        try:
            hoi(args, line, session=session)
        except LoiNaota as problem:
            r.loi(str(problem))


# ---------------------------------------------------------------- profiles and health


def login(args) -> int:
    address = (args.url or "").rstrip("/")
    if not address.startswith(("http://", "https://")):
        address = "https://" + address
    token = args.token or ""
    if not token:
        r.tieu_de(MSG_TOKEN_HINT)
        token = _read_line("Token: ")
        if token is None:
            return 1
    # Prove the pair works before saving it; a profile that never connected is useless.
    about = Client(address, token).get("/version")
    profile_name = args.name or "mac-dinh"
    cfgmod.luu(profile_name, address, token, args.brain or "")
    shown = about.get("current", "?")
    r.tieu_de(f"Đã lưu hồ sơ '{profile_name}' -> {address} (Naota v{shown})")
    r.trang_thai("Cấu hình: " + str(cfgmod.DUONG_DAN))
    return 0


def _print_diagnostics(client) -> None:
    report = client.get("/runtime/diagnostics", {"hours": 24, "limit": 20})
    label = (report.get("engine_hien_tai") or {}).get("label")
    if label:
        r.tieu_de("Bộ não: " + str(label))
    saving = SAVING_NAMES.get(report.get("preset"), "")
    if saving:
        r.tieu_de("Mức tiết kiệm: " + saving)
    measured = report.get("do_duoc") or {}
    if measured.get("du_du_lieu"):
        r.trang_thai(f"24 giờ qua giảm {measured.get('phan_tram')}% token mỗi lượt")


def status(args) -> int:
    client = _client(args)
    about = client.get("/version")
    r.tieu_de(f"Naota v{about.get('current', '?')} · {about.get('mode', '?')}")
    if about.get("update_available"):
        r.nhac(f"Có bản mới: v{about.get('latest')}")
    try:
        _print_diagnostics(client)
    except LoiNaota:
        # A chat-only token may not read diagnostics; that just means less to show.
        r.trang_thai(MSG_NO_DIAGNOSTICS)
    return 0


def profiles(args) -> int:
    known = cfgmod.danh_sach()
    if not known["profiles"]:
        r.nhac(MSG_NO_PROFILES)
        return 1
    for profile_name, saved in known["profiles"].items():
        star = "*" if profile_name == known["default"] else " "
        where = saved.get("url", "")
        brain = saved.get("brain") or "(brain mặc định)"
        r.tra_loi(f"{star} {profile_name}\t{where}\t{brain}")
    return 0


# ---------------------------------------------------------------- tasks, files, loops


def task_add(args) -> int:
    body = {"title": args.title, "brain": _brain(args), "mode": args.mode or "suggest"}
    created = _client(args).post("/kanban/task", body)
    if not created.get("ok", True):
        return _fail(created.get("error") or MSG_TASK_FAILED)
    r.tra_loi(str(created.get("id") or ""))
    r.trang_thai("Đã giao. Xem tiến độ: naota tasks")
    return 0


def tasks(args) -> int:
    board = _client(args).get("/kanban", {"brain": _brain(args)})
    lanes = board.get("columns") or board.get("cols") or {}
    if isinstance(lanes, dict):
        rows = [
            f"{lane}\t{job.get('id', '')}\t{job.get('title', '')}"
            for lane, jobs in lanes.items()
            for job in jobs or []
        ]
    else:
        rows = [json.dumps(board, ensure_ascii=False)]
    for row in rows:
        r.tra_loi(row)
    return 0


def _vault(args) -> str:
    return _brain(args) or "brain"


def brain_ls(args) -> int:
    query = {"brain": _vault(args)}
    if args.path:
        query["path"] = args.path
    listing = _client(args).get("/files/list", query)
    if listing.get("error"):
        return _fail(listing["error"])
    for item in listing.get("items") or []:
        kind = "d" if item.get("type") == "dir" else "-"
        r.tra_loi(f"{kind} {item.get('name', '')}")
    return 0


def brain_cat(args) -> int:
    found = _client(args).get("/files/read", {"brain": _vault(args), "path": args.path})
    content = found.get("content")
    if found.get("error") or content is None:
        return _fail(found.get("error") or MSG_READ_FAILED)
    r.tra_loi(content)
    return 0


def loops(args) -> int:
    reply = _client(args).get("/loops", {"brain": _brain(args)})
    listed = reply.get("loops") if isinstance(reply, dict) else reply
    for loop in listed or []:
        switch = "on " if loop.get("enabled") else "off"
        slug, mode, name = (loop.get(key, "") for key in ("slug", "mode", "name"))
        r.tra_loi(f"{switch}\t{slug}\t{mode}\t{name}")
    return 0


# ---------------------------------------------------------------- naota up


def _dang_chay(url: str) -> bool:
    """Whether something answers /health at the URL with a status below 500."""
    try:
        import httpx

        with httpx.Client(timeout=2) as http:
            return http.get(url + "/health").status_code < 500
    except Exception:
        return False


def _candidate_roots():
    if os.getenv("NAOTA_HOME"):
        yield Path(os.environ["NAOTA_HOME"])
    here = Path.cwd()
    yield here
    yield here.parent
    yield Path(os.path.expanduser("~")) / "naota"


def _tim_naota():
    """The Naota install on this machine, or None. A folder counts only if it holds a REAL
    `server/main.py`.

    Never a guess: `naota up` launching the wrong program is the hardest failure to trace.
    """
    for root in _candidate_roots():
        try:
            if (root / "server" / "main.py").is_file():
                return root
        except Exception:
            continue
    return None


def _launch(root, args) -> bool:
    interpreter = shutil.which("python3") or shutil.which("python") or sys.executable
    port = str(getattr(args, "port", 7777) or 7777)
    command = [interpreter, "-m", "uvicorn", "main:app", "--app-dir", "server"]
    command += ["--host", "127.0.0.1", "--port", port]
    r.tieu_de(f"Đang bật Naota từ {root} ...")
    try:
        subprocess.Popen(
            command,
            cwd=str(root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        r.loi(f"Không bật được: {type(e).__name__}: {e}")
        return False
    return True


def _came_up(url) -> bool:
    for _attempt in range(POLLS):
        if _dang_chay(url):
            return True
        time.sleep(POLL_GAP)
    return False


def _start_here(url, args) -> int:
    """Launch the local install and wait for it; 0 once it answers."""
    root = _tim_naota()
    if not root:
        return _fail(MSG_NOT_INSTALLED)
    if not _launch(root, args):
        return 1
    if not _came_up(url):
        return _fail(MSG_SLOW_START)
    r.tieu_de("Naota đã sẵn sàng ở " + url)
    return 0


def up(args) -> int:
    """Start Naota on this machine and point the CLI at it.

    There is still ONE server and ONE brain; the CLI merely starts it. The CLI package does NOT
    ship the server, so this only works where Naota is installed, and says so plainly instead
    of pretending otherwise.
    """
    url = (getattr(args, "url", "") or LOCAL_URL).rstrip("/")
    if _dang_chay(url):
        r.tieu_de("Naota đã chạy sẵn ở " + url)
    else:
        code = _start_here(url, args)
        if code:
            return code
    # With no profile yet, remember this local one so a plain `naota "..."` works next time.
    if not cfgmod.ho_so().get("url"):
        cfgmod.luu("local", url, "", "")
        r.trang_thai("Đã lưu hồ sơ 'local'. Chạy thử: naota \"chào\"")
    return 0
