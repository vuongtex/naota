"""The work behind each `naota` subcommand. Each handler takes the parsed args and returns the
exit code for the process: 0 when it worked, 1 when it did not.

Thin client, on purpose: these handlers only call endpoints the server already has and never
make a decision that belongs to the server. Logic added here would slowly turn into a second,
weaker Naota living in the terminal.
"""

import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import config
from . import render as r
from .client import Client, NaotaError

DEFAULT_PORT = 7777
QUIT_WORDS = ("/thoat", "/quit", "/exit")
SAVING_LEVEL = {"off": "Tắt", "saving": "Tối ưu", "max": "Siêu tiết kiệm"}
# `naota up` waits up to 30 s (60 checks, half a second apart): a cold start still has to load
# models and registries before it answers.
START_CHECKS = 60
START_CHECK_GAP = 0.5

# Sentences shown to the user.
TEXT = {
    "stream_empty": "Máy chủ đóng luồng mà chưa trả câu nào.",
    "turn_failed": "Lượt chat thất bại.",
    "token_hint": "Tạo token ở dashboard: Tích hợp, tab Token API, rồi dán vào đây.",
    "no_diagnostics": "(token này không xem được chẩn đoán)",
    "no_profiles": "Chưa có hồ sơ nào. Chạy: naota login <địa-chỉ>",
    "task_failed": "Không giao được việc.",
    "read_failed": "Không đọc được file.",
    "not_installed": (
        "Không thấy bản cài Naota trên máy này.\n"
        "naota up chỉ khởi động Naota đã cài sẵn - nó KHÔNG chứa server bên trong.\n"
        "Cách xử lý: đặt NAOTA_HOME trỏ tới thư mục Naota, hoặc chạy lệnh này từ trong "
        "thư mục đó, hoặc dùng `naota login <địa-chỉ>` để nối tới một Naota đang chạy "
        "ở nơi khác."
    ),
    "slow_start": "Bật rồi nhưng máy chủ chưa trả lời sau 30 giây. Xem log trong thư mục Naota.",
}


# ================================================================ small shared pieces


def _failed(message) -> int:
    r.error(str(message))
    return 1


def _flag(args, name: str) -> str:
    return (getattr(args, name, "") or "").strip()


def _profile(args) -> dict:
    return config.active_profile(getattr(args, "profile", "") or "")


def _client(args) -> Client:
    profile = _profile(args)
    return Client(profile.get("url") or "", profile.get("token") or "")


def _brain(args) -> str:
    """--brain when given, else the profile's brain, else empty (the server's default)."""
    return getattr(args, "brain", "") or _profile(args).get("brain") or ""


def _prompt(label: str):
    """A stripped line typed by the user, or None when input is closed (Ctrl+D, Ctrl+C)."""
    try:
        typed = input(label)
    except (EOFError, KeyboardInterrupt):
        sys.stderr.write("\n")
        return None
    return typed.strip()


# ================================================================ asking Naota


class _TurnFailed(NaotaError):
    """The stream sent an `error` packet, or ended without any answer."""


def _turn_form(args, question: str, session: str) -> dict:
    form = {
        "message": question,
        "brain": _brain(args),
        "session": session,
        "host": platform.node(),
    }
    # agent: the turn is answered by that agent of the brain (its prompt, skills and model, in a
    # server session of its own). project: the server files the conversation under that project
    # of the brain first, and it stays there. Both are sent only when given, so a plain question
    # goes out exactly as it always has.
    for field in ("agent", "project"):
        value = _flag(args, field)
        if value:
            form[field] = value
    return form


def _listen(client: Client, form: dict) -> dict:
    """Follow /chat/stream: show status packets as they come, return the `response` packet."""
    final = None
    for packet in client.sse("/chat/stream", form):
        kind = packet.get("type")
        if kind == "status":
            r.note(packet.get("content") or "")
        elif kind == "response":
            final = packet
        elif kind == "error":
            raise _TurnFailed(packet.get("content") or "")
        # Mọi `type` lạ: BỎ QUA im lặng. A newer server may send packet kinds this CLI has never
        # heard of; that must not break an older CLI.
    if final is None:
        raise _TurnFailed(TEXT["stream_empty"])
    return final


def _print_reply(reply: dict) -> int:
    text = reply.get("text") or ""
    if not reply.get("ok", True):
        return _failed(text or TEXT["turn_failed"])
    r.tra_loi(text)
    for attached in reply.get("files") or []:
        r.note(f"file: {attached}")
    r.duong_chay(reply.get("ctx_path") or "")
    return 0


def hoi(args, cau: str, session: str = "") -> int:
    """Send one question. A person at a terminal gets the streamed turn, so progress shows up
    while Naota works; a pipe, a script or --quiet gets the plain /chat call and only the answer.
    """
    client = _client(args)
    form = _turn_form(args, cau, session)
    watched = sys.stderr.isatty() and not getattr(args, "quiet", False)
    if not watched:
        return _print_reply(client.post("/chat", form))
    try:
        final = _listen(client, form)
    except _TurnFailed as failure:
        # Only a failure the stream itself reported ends here; network errors travel up.
        return _failed(failure)
    return _print_reply(final)


def chat(args) -> int:
    """A back-and-forth session until the user leaves. The whole run shares one session id, so
    Naota keeps the thread of the conversation."""
    session = getattr(args, "session", "") or f"t{secrets.token_hex(4)}"
    r.heading(f"Naota - gõ câu hỏi, Ctrl+D hoặc /thoat để ra. Phiên: {session}")
    while True:
        line = _prompt("› ")
        if line is None or line in QUIT_WORDS:
            return 0
        if line:
            try:
                hoi(args, line, session=session)
            except NaotaError as problem:
                r.error(str(problem))


# ================================================================ profiles, version, health


def save_login(args) -> int:
    address = (args.url or "").rstrip("/")
    if not address.startswith(("http://", "https://")):
        address = "https://" + address
    token = args.token or ""
    if not token:
        r.heading(TEXT["token_hint"])
        token = _prompt("Token: ")
        if token is None:
            return 1
    # Try the address and token together before keeping them: a profile that never once
    # connected only causes confusion later.
    version = Client(address, token).get("/version")
    name = args.name or "mac-dinh"
    config.save_profile(name, address, token, args.brain or "")
    r.heading(f"Đã lưu hồ sơ '{name}' -> {address} (Naota v{version.get('current', '?')})")
    r.note(f"Cấu hình: {config.CONFIG_PATH}")
    return 0


def _show_diagnostics(client: Client) -> None:
    report = client.get("/runtime/diagnostics", {"hours": 24, "limit": 20})
    engine = (report.get("engine_hien_tai") or {}).get("label")
    if engine:
        r.heading(f"Bộ não: {engine}")
    level = SAVING_LEVEL.get(report.get("preset"), "")
    if level:
        r.heading(f"Mức tiết kiệm: {level}")
    measured = report.get("do_duoc") or {}
    if measured.get("du_du_lieu"):
        r.note(f"24 giờ qua giảm {measured.get('phan_tram')}% token mỗi lượt")


def show_status(args) -> int:
    client = _client(args)
    version = client.get("/version")
    r.heading(f"Naota v{version.get('current', '?')} · {version.get('mode', '?')}")
    if version.get("update_available"):
        r.warn(f"Có bản mới: v{version.get('latest')}")
    try:
        _show_diagnostics(client)
    except NaotaError:
        # A token limited to chat may not read diagnostics. Less to show, not a failure.
        r.note(TEXT["no_diagnostics"])
    return 0


def list_profiles(args) -> int:
    default_name, saved = config.all_profiles()
    if not saved:
        r.warn(TEXT["no_profiles"])
        return 1
    for name, profile in saved.items():
        marker = "*" if name == default_name else " "
        brain = profile.get("brain") or "(brain mặc định)"
        r.tra_loi(f"{marker} {name}\t{profile.get('url', '')}\t{brain}")
    return 0


# ================================================================ Kanban, brain files, loops


def add_task(args) -> int:
    form = {"title": args.title, "brain": _brain(args), "mode": args.mode or "suggest"}
    created = _client(args).post("/kanban/task", form)
    if not created.get("ok", True):
        return _failed(created.get("error") or TEXT["task_failed"])
    r.tra_loi(str(created.get("id") or ""))
    r.note("Đã giao. Xem tiến độ: naota tasks")
    return 0


def list_tasks(args) -> int:
    board = _client(args).get("/kanban", {"brain": _brain(args)})
    columns = board.get("columns") or board.get("cols") or {}
    if not isinstance(columns, dict):
        # A board shape this CLI does not know: print it raw rather than guess.
        r.tra_loi(json.dumps(board, ensure_ascii=False))
        return 0
    for column, cards in columns.items():
        for card in cards or []:
            r.tra_loi(f"{column}\t{card.get('id', '')}\t{card.get('title', '')}")
    return 0


def _vault(args) -> str:
    return _brain(args) or "brain"


def list_dir(args) -> int:
    query = {"brain": _vault(args)}
    if args.path:
        query["path"] = args.path
    listing = _client(args).get("/files/list", query)
    if listing.get("error"):
        return _failed(listing["error"])
    for entry in listing.get("items") or []:
        marker = "d" if entry.get("type") == "dir" else "-"
        r.tra_loi(f"{marker} {entry.get('name', '')}")
    return 0


def print_file(args) -> int:
    found = _client(args).get("/files/read", {"brain": _vault(args), "path": args.path})
    body = found.get("content")
    if found.get("error") or body is None:
        return _failed(found.get("error") or TEXT["read_failed"])
    r.tra_loi(body)
    return 0


def list_loops(args) -> int:
    reply = _client(args).get("/loops", {"brain": _brain(args)})
    loops = reply.get("loops") if isinstance(reply, dict) else reply
    for loop in loops or []:
        state = "on " if loop.get("enabled") else "off"
        fields = [loop.get(key, "") for key in ("slug", "mode", "name")]
        r.tra_loi("\t".join([state, *map(str, fields)]))
    return 0


# ================================================================ naota up


def _answers_health(url: str) -> bool:
    """True when something at `url` answers /health with a status under 500."""
    try:
        with httpx.Client(timeout=2) as http:
            return http.get(f"{url}/health").status_code < 500
    except Exception:
        return False


def _places_to_look():
    env_home = os.getenv("NAOTA_HOME")
    if env_home:
        yield Path(env_home)
    cwd = Path.cwd()
    yield from (cwd, cwd.parent, Path.home() / "naota")


def _find_install():
    """The folder of the Naota installed on this machine, or None.

    A folder only counts when it really holds server/main.py. No guessing: `naota up` starting
    the wrong program would be the hardest failure of all to track down.
    """
    for folder in _places_to_look():
        try:
            if (folder / "server" / "main.py").is_file():
                return folder
        except OSError:
            continue
    return None


def _local_target(args) -> tuple:
    """(address to wait on, port to start on), always the same port. --port wins, then the port
    inside --url, then NAOTA_PORT, then 7777."""
    url = (getattr(args, "url", "") or "").rstrip("/")
    port = getattr(args, "port", None)
    if not port and url:
        try:
            port = urlsplit(url).port
        except ValueError:
            port = None
    if not port:
        configured = os.getenv("NAOTA_PORT", "").strip()
        port = int(configured) if configured.isascii() and configured.isdigit() else DEFAULT_PORT
    return url or f"http://127.0.0.1:{port}", port


def _server_python(folder: Path) -> str:
    """The install's own .venv first: that is where the server's libraries are."""
    own = folder / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if own.is_file():
        return str(own)
    return shutil.which("python3") or shutil.which("python") or sys.executable


def _spawn_server(folder: Path, port: int) -> bool:
    r.heading(f"Đang bật Naota từ {folder} ...")
    try:
        subprocess.Popen(
            [_server_python(folder), "-m", "uvicorn", "main:app", "--app-dir", "server",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(folder),
            # The server restarts itself after an update on the port it finds here.
            env={**os.environ, "NAOTA_PORT": str(port)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as exc:
        r.error(f"Không bật được: {exc.__class__.__name__}: {exc}")
        return False
    return True


def _wait_until_up(url: str) -> bool:
    for _ in range(START_CHECKS):
        if _answers_health(url):
            return True
        time.sleep(START_CHECK_GAP)
    return False


def start_local(args) -> int:
    """Start the Naota installed on this machine (if it is not already up) and point the CLI at it.

    There is still exactly one server and one brain; the CLI only switches it on. The CLI package
    does not carry the server, so this works only where Naota is installed, and it says so plainly
    when it is not.
    """
    url, port = _local_target(args)
    if _answers_health(url):
        r.heading(f"Naota đã chạy sẵn ở {url}")
    else:
        folder = _find_install()
        if folder is None:
            return _failed(TEXT["not_installed"])
        if not _spawn_server(folder, port):
            return 1
        if not _wait_until_up(url):
            return _failed(TEXT["slow_start"])
        r.heading(f"Naota đã sẵn sàng ở {url}")
    # No profile yet: remember this local server, so a bare `naota "..."` works next time.
    if not config.active_profile().get("url"):
        config.save_profile("local", url, "", "")
        r.note("Đã lưu hồ sơ 'local'. Chạy thử: naota \"chào\"")
    return 0
