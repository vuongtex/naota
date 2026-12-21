"""The CLI commands, one function each, returning the exit code (0 means done).

One rule runs through all of them: the CLI only calls endpoints the server ALREADY has. No
command here works anything out on the server's behalf, because that is how a second Naota starts
growing inside the terminal.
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

_DEFAULT_URL = "http://127.0.0.1:7777"
_QUIT_WORDS = ("/thoat", "/quit", "/exit")
_SAVING_LEVEL = {"off": "Tắt", "saving": "Tối ưu", "max": "Siêu tiết kiệm"}
_START_TRIES = 60  # every 0.5 s, so 30 s: the first start still loads models and registries


def _profile_of(args) -> dict:
    return cfgmod.ho_so(getattr(args, "profile", "") or "")


def _client(args) -> Client:
    profile = _profile_of(args)
    return Client(profile.get("url") or "", profile.get("token") or "")


def _brain(args) -> str:
    return getattr(args, "brain", "") or _profile_of(args).get("brain") or ""


def _may() -> str:
    try:
        return socket.gethostname()
    except Exception:
        return ""


def _flag(args, name) -> str:
    return (getattr(args, name, "") or "").strip()


# ---------------------------------------------------------------- chat


def hoi(args, cau: str, session: str = "") -> int:
    """One turn. With a terminal attached it streams over SSE to show progress; into a pipe it
    takes the plain synchronous route."""
    client = _client(args)
    payload = {"message": cau, "brain": _brain(args), "session": session, "host": _may()}
    # Optional extras, sent only when asked for so a plain question stays exactly as before:
    # `agent` runs the turn as that agent of the brain (its prompt, skills and model, in its own
    # server session); `project` has the server attach the conversation to that project of the
    # brain before the turn, where it then stays.
    for key in ("agent", "project"):
        value = _flag(args, key)
        if value:
            payload[key] = value
    streaming = sys.stderr.isatty() and not getattr(args, "quiet", False)
    if not streaming:
        return _in_ket_qua(client.post("/chat", payload))
    final = None
    for packet in client.sse("/chat/stream", payload):
        kind = packet.get("type")
        if kind == "status":
            r.trang_thai(packet.get("content") or "")
        elif kind == "response":
            final = packet
        elif kind == "error":
            r.loi(packet.get("content") or "")
            return 1
        # Mọi `type` lạ: BỎ QUA im lặng. The server adding a new packet kind is normal, and an
        # older CLI must not break over it.
    if final is None:
        r.loi("Máy chủ đóng luồng mà chưa trả câu nào.")
        return 1
    return _in_ket_qua(final)


def _in_ket_qua(d: dict) -> int:
    text = d.get("text") or ""
    if not d.get("ok", True):
        r.loi(text or "Lượt chat thất bại.")
        return 1
    r.tra_loi(text)
    for path in d.get("files") or []:
        r.trang_thai("file: " + str(path))
    r.duong_chay(d.get("ctx_path") or "")
    return 0


def chat(args) -> int:
    """Interactive session. One session id is kept for the whole terminal session, so Naota
    keeps the thread."""
    sid = getattr(args, "session", "") or "t" + uuid.uuid4().hex[:8]
    r.tieu_de("Naota - gõ câu hỏi, Ctrl+D hoặc /thoat để ra. Phiên: " + sid)
    while True:
        try:
            line = input("› ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.stderr.write("\n")
            return 0
        if not line:
            continue
        if line in _QUIT_WORDS:
            return 0
        try:
            hoi(args, line, session=sid)
        except LoiNaota as e:
            r.loi(str(e))


# ---------------------------------------------------------------- connecting


def _ask_token():
    """The token typed at the prompt, or None when input ended."""
    r.tieu_de("Tạo token ở dashboard: Tích hợp > Token API, rồi dán vào đây.")
    try:
        return input("Token: ").strip()
    except (EOFError, KeyboardInterrupt):
        sys.stderr.write("\n")
        return None


def login(args) -> int:
    url = (args.url or "").rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    token = args.token or ""
    if not token:
        token = _ask_token()
        if token is None:
            return 1
    # A real call first: a profile that never worked once is not worth saving.
    version = Client(url, token).get("/version")
    name = args.name or "mac-dinh"
    cfgmod.luu(name, url, token, args.brain or "")
    r.tieu_de(f"Đã lưu hồ sơ '{name}' -> {url} (Naota v{version.get('current', '?')})")
    r.trang_thai("Cấu hình: " + str(cfgmod.DUONG_DAN))
    return 0


def _show_diagnostics(client):
    report = client.get("/runtime/diagnostics", {"hours": 24, "limit": 20})
    engine = report.get("engine_hien_tai") or {}
    if engine.get("label"):
        r.tieu_de("Bộ não: " + str(engine.get("label")))
    level = _SAVING_LEVEL.get(report.get("preset"), "")
    if level:
        r.tieu_de("Mức tiết kiệm: " + level)
    measured = report.get("do_duoc") or {}
    if measured.get("du_du_lieu"):
        r.trang_thai(f"24 giờ qua giảm {measured.get('phan_tram')}% token mỗi lượt")


def status(args) -> int:
    client = _client(args)
    version = client.get("/version")
    r.tieu_de(f"Naota v{version.get('current', '?')} · {version.get('mode', '?')}")
    if version.get("update_available"):
        r.nhac(f"Có bản mới: v{version.get('latest')}")
    try:
        _show_diagnostics(client)
    except LoiNaota:
        # A token with only the `chat` scope cannot open diagnostics. Not an error, just less to say.
        r.trang_thai("(token này không xem được chẩn đoán)")
    return 0


def profiles(args) -> int:
    saved = cfgmod.danh_sach()
    if not saved["profiles"]:
        r.nhac("Chưa có hồ sơ nào. Chạy: naota login <địa-chỉ>")
        return 1
    for name, profile in saved["profiles"].items():
        marker = "*" if name == saved["default"] else " "
        brain = profile.get("brain") or "(brain mặc định)"
        r.tra_loi(f"{marker} {name}\t{profile.get('url', '')}\t{brain}")
    return 0


# ---------------------------------------------------------------- jobs, brain, loops


def task_add(args) -> int:
    body = {"title": args.title, "brain": _brain(args), "mode": args.mode or "suggest"}
    reply = _client(args).post("/kanban/task", body)
    if not reply.get("ok", True):
        r.loi(str(reply.get("error") or "Không giao được việc."))
        return 1
    r.tra_loi(str(reply.get("id") or ""))
    r.trang_thai("Đã giao. Xem tiến độ: naota tasks")
    return 0


def tasks(args) -> int:
    board = _client(args).get("/kanban", {"brain": _brain(args)})
    columns = board.get("columns") or board.get("cols") or {}
    if not isinstance(columns, dict):
        r.tra_loi(json.dumps(board, ensure_ascii=False))
        return 0
    for column, jobs in columns.items():
        for job in jobs or []:
            r.tra_loi(f"{column}\t{job.get('id', '')}\t{job.get('title', '')}")
    return 0


def brain_ls(args) -> int:
    query = {"brain": _brain(args) or "brain"}
    if args.path:
        query["path"] = args.path
    listing = _client(args).get("/files/list", query)
    if listing.get("error"):
        r.loi(str(listing["error"]))
        return 1
    for item in listing.get("items") or []:
        mark = "d" if item.get("type") == "dir" else "-"
        r.tra_loi(f"{mark} {item.get('name', '')}")
    return 0


def brain_cat(args) -> int:
    query = {"brain": _brain(args) or "brain", "path": args.path}
    found = _client(args).get("/files/read", query)
    if found.get("error") or found.get("content") is None:
        r.loi(str(found.get("error") or "Không đọc được file."))
        return 1
    r.tra_loi(found["content"])
    return 0


def loops(args) -> int:
    reply = _client(args).get("/loops", {"brain": _brain(args)})
    rows = reply.get("loops") if isinstance(reply, dict) else reply
    for loop in rows or []:
        state = "on " if loop.get("enabled") else "off"
        r.tra_loi(
            f"{state}\t{loop.get('slug', '')}\t{loop.get('mode', '')}\t{loop.get('name', '')}"
        )
    return 0


# ---------------------------------------------------------------- naota up


def _dang_chay(url: str) -> bool:
    try:
        import httpx

        with httpx.Client(timeout=2) as probe:
            return probe.get(url + "/health").status_code < 500
    except Exception:
        return False


def _tim_naota() -> Path:
    """Find the Naota install on this machine. Only a folder with a REAL `server/main.py` counts.

    No guessing: `naota up` starting the wrong thing is the hardest kind of failure to trace.
    """
    places = []
    if os.getenv("NAOTA_HOME"):
        places.append(Path(os.environ["NAOTA_HOME"]))
    here = Path.cwd()
    places.extend([here, here.parent, Path(os.path.expanduser("~")) / "naota"])
    for place in places:
        try:
            if (place / "server" / "main.py").is_file():
                return place
        except Exception:
            continue
    return None


def _start_server(root, args) -> bool:
    python = shutil.which("python3") or shutil.which("python") or sys.executable
    port = str(getattr(args, "port", 7777) or 7777)
    r.tieu_de(f"Đang bật Naota từ {root} ...")
    try:
        subprocess.Popen(
            [
                python,
                "-m",
                "uvicorn",
                "main:app",
                "--app-dir",
                "server",
                "--host",
                "127.0.0.1",
                "--port",
                port,
            ],
            cwd=str(root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        r.loi(f"Không bật được: {type(e).__name__}: {e}")
        return False
    return True


def _wait_until_up(url) -> bool:
    for _ in range(_START_TRIES):
        if _dang_chay(url):
            return True
        time.sleep(0.5)
    return False


def up(args) -> int:
    """Start Naota on this very machine, then point the CLI at it.

    Still ONE server and ONE brain; the CLI only starts it. The CLI package does NOT ship the
    server, so this works only where Naota is already installed, and otherwise says so plainly
    instead of pretending.
    """
    url = (getattr(args, "url", "") or _DEFAULT_URL).rstrip("/")
    if _dang_chay(url):
        r.tieu_de("Naota đã chạy sẵn ở " + url)
    else:
        root = _tim_naota()
        if not root:
            r.loi(
                "Không thấy bản cài Naota trên máy này.\n"
                "naota up chỉ khởi động Naota đã cài sẵn - nó KHÔNG chứa server bên trong.\n"
                "Cách xử lý: đặt NAOTA_HOME trỏ tới thư mục Naota, hoặc chạy lệnh này từ trong "
                "thư mục đó, hoặc dùng `naota login <địa-chỉ>` để nối tới một Naota đang chạy "
                "ở nơi khác."
            )
            return 1
        if not _start_server(root, args):
            return 1
        if not _wait_until_up(url):
            r.loi("Bật rồi nhưng máy chủ chưa trả lời sau 30 giây. Xem log trong thư mục Naota.")
            return 1
        r.tieu_de("Naota đã sẵn sàng ở " + url)

    # Save a localhost profile when there is none, so next time `naota "..."` just works.
    if not cfgmod.ho_so().get("url"):
        cfgmod.luu("local", url, "", "")
        r.trang_thai("Đã lưu hồ sơ 'local'. Chạy thử: naota \"chào\"")
    return 0
