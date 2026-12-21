"""Việc chạy ngầm mà engine để lại sau một lượt: Naota theo dõi, báo khi xong và làm tiếp phần còn lại.

Chuyện đã xảy ra
================
Chủ nhờ làm video. Naota đáp "đang render nền, xong mình ghép tiếng và gửi" rồi không nói gì
nữa. Video xong lúc 14:57, nhưng phải đến 16:14 chủ hỏi lại thì Naota mới biết.

Lý do: các engine có shell (Codex, Grok Build, Antigravity) hay bật một lệnh dài chạy ngầm
(`cmd &`, `nohup cmd &`) rồi kết thúc lượt. Trước đây chỉ việc Kanban, loop và nhắc hẹn mới tự
báo kết quả. Một tiến trình engine tự bật thì Naota không hay biết, nên khi nó xong chẳng có gì
gọi khung chat dậy. Câu "xong mình gửi" chỉ là lời của model.

Cách giải
=========
Engine CLI chạy với `start_new_session=True`. Mọi tiến trình con của nó, kể cả con chạy ngầm,
thuộc cùng một NHÓM tiến trình mang mã bằng pid của engine. Engine đã thoát mà nhóm còn sống
tức là còn việc chạy ngầm. Đây là điều đọc thẳng từ hệ điều hành, không phải đoán qua lời model.

  1. Engine ghi lại pid theo tag của lượt (`ghi_nhom`).
  2. Hết lượt, `nhan_nuoi_theo_tag` nhận theo dõi những nhóm còn sống.
  3. Vòng lặp nền hỏi hệ điều hành vài giây một lần. Nhóm chết hết là việc xong: gọi hàm main
     đăng ký (`dat_khi_xong`) để báo về khung chat, hòm thư, thông báo đẩy, và khi cần thì mở một
     lượt nối tiếp trong cùng phiên để làm nốt (ghép tiếng, kiểm tra, gửi file).

Lượt nối tiếp được mở khi model đã dặn bằng tool `naota_job` op=then, hoặc khi câu trả lời của
lượt trước có hứa làm tiếp (bộ bắt lời hứa trong background_status). Lời hứa nhờ vậy được giữ.

Những giới hạn biết trước
=========================
- Chỉ chạy trên POSIX. Windows không có nhóm tiến trình kiểu này, mọi hàm ở đó không làm gì.
- Tiến trình tự gọi `setsid` để ra khỏi nhóm thì không theo dõi được (hiếm với render, build).
- Không có mã thoát của tiến trình được nhận nuôi vì nó không phải con của máy chủ. Báo cáo kê
  file mới trong thư mục làm việc, là thứ người dùng thật sự cần.
- Mỗi việc chỉ được theo dõi tối đa `TRAN_THEO_DOI` giây, sau đó báo "vẫn chạy, ngừng theo dõi"
  (một dev server bị bỏ lại sẽ không bao giờ tự thoát). Lúc đó sổ ghi dấu từng tiến trình của
  nhóm (pid và thời điểm khởi động) để sau này vẫn dừng được đúng nhóm ấy (issue 2139), không
  dừng nhầm một nhóm khác tình cờ dùng lại mã nhóm cũ.
- Chuỗi lượt nối tiếp có trần `TRAN_NOI_TIEP`: một lượt nối tiếp lại bật việc nền là chuyện
  thường (render xong thì ghép tiếng), nhưng không được thành vòng lặp không dứt.

Module không import main hay FastAPI, chỉ dùng os và asyncio, để test bằng tiến trình thật.
"""

import asyncio
import contextlib
import json
import os
import re
import signal
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any


def _state_dir() -> Path:
    try:
        import config

        return Path(config.STATE_DIR)
    except Exception:  # một test nạp riêng module này, không có config
        return Path(os.getenv('NAOTA_STATE_DIR', str(Path(__file__).parent)))


_STATE_DIR = _state_dir()

POSIX = os.name != 'nt'

# Nhịp hỏi hệ điều hành, tính bằng giây. Người dùng chờ cả phút nên nhanh hơn cũng vô ích.
NHIP_GIAY = 3.0
# Một việc chỉ được theo dõi lâu nhất chừng này giây; render dài thường chỉ vài chục phút.
TRAN_THEO_DOI = 6 * 3600
# Một chuỗi lượt nối tiếp dài nhất là chừng này lượt.
TRAN_NOI_TIEP = 3
# Lời dặn "xong thì làm gì" chưa gắn vào việc nào thì bỏ sau chừng này giây.
TUOI_LOI_DAN = 3600
# Báo cáo liệt kê nhiều nhất chừng này file mới.
TRAN_FILE_MOI = 6

_LEDGER = _STATE_DIR / 'tien_trinh_nen.json'
# Mọi sổ trong bộ nhớ dùng chung một khoá. Nơi khác còn gọi nó bằng tên cũ _KHOA.
_LOCK = _KHOA = threading.Lock()
# Sổ ghi theo tag chỉ giữ chừng này tag mới nhất.
_TAG_LIMIT = 200
_DEFAULT_LABEL = 'tiến trình nền'
_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

# tag của lượt -> pid các engine của lượt đó (pid cũng là mã nhóm)
_NHOM_THEO_TAG: dict[str, list[int]] = {}
# mã việc -> bản ghi việc, được lưu xuống _LEDGER
_VIEC: dict[str, dict] = {}
# chat_id -> {"text", "ts"}: lời dặn naota_job op=then đang đợi một việc để gắn vào
_LOI_DAN: dict[str, dict] = {}
_on_finish: Callable[[dict], Any] | None = None
_watcher: asyncio.Task | None = None
# Loop của máy chủ, nơi vòng theo dõi chạy. Khi việc được đăng ký từ luồng phụ (naota_terminal
# background=true chạy trong asyncio.to_thread), việc bật vòng được đẩy về loop này.
_server_loop: asyncio.AbstractEventLoop | None = None


# ---- hỏi hệ điều hành về tiến trình ----
def _proc_available() -> bool:
    return Path('/proc').is_dir()


def nhom_con_song(pgid: int) -> bool:
    """Nhóm `pgid` còn ít nhất một tiến trình thật sự đang chạy hay không.

    Gửi tín hiệu 0 bằng killpg chỉ là hỏi. Nhưng zombie (trạng thái Z, đã chết mà chưa được dọn)
    vẫn làm câu hỏi đó thành công. Thường PID 1 (tini, systemd, launchd) dọn zombie; container
    chạy thẳng uvicorn làm PID 1 thì không, và việc đã xong trông như chạy mãi. Nên có /proc thì
    xét thêm trạng thái của từng thành viên.
    """
    if not (POSIX and pgid):
        return False
    try:
        os.killpg(int(pgid), 0)
    except PermissionError:
        pass  # nhóm có thật, chỉ thuộc người dùng khác
    except Exception:  # gồm cả ProcessLookupError: nhóm không còn
        return False
    if not _proc_available():
        return True
    members = _thanh_vien(pgid)
    return not members or any(member.get('state') != 'Z' for member in members)


def _stat_fields(stat: str) -> list[str]:
    # stat là "pid (comm) state ppid pgrp ...", mà comm có thể chứa cả dấu cách lẫn ngoặc, nên
    # các trường được đếm từ sau dấu ")" cuối cùng.
    after_name = stat[stat.rindex(')') + 2 :]
    return after_name.split()


def _command_and_cwd(proc_dir: Path, stat: str) -> tuple:
    argv_bytes = (proc_dir / 'cmdline').read_bytes()
    command = argv_bytes.replace(b'\0', b' ').decode('utf-8', 'replace').strip()
    if not command:
        # Mới fork, chưa exec nên cmdline rỗng: dùng tên nằm trong ngoặc của stat.
        command = stat[stat.index('(') + 1 : stat.rindex(')')]
    workdir = ''
    with contextlib.suppress(Exception):
        workdir = os.readlink(str(proc_dir / 'cwd'))
    return command, workdir


def _process_dirs():
    return (child for child in Path('/proc').iterdir() if child.name.isdigit())


def _ps_rows(*options: str) -> list[str]:
    listing = subprocess.run(
        ['ps', '-A', *options],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=_NO_WINDOW,
    )
    return listing.stdout.splitlines()


def _members_from_proc(pgid) -> list[dict]:
    members = []
    for proc_dir in _process_dirs():
        try:
            stat = (proc_dir / 'stat').read_text()
            fields = _stat_fields(stat)
            if int(fields[2]) == int(pgid):
                command, workdir = _command_and_cwd(proc_dir, stat)
                members.append(
                    dict(
                        pid=int(proc_dir.name),
                        cmd=command,
                        cwd=workdir,
                        state=fields[0],
                        ppid=int(fields[1]),
                        start=fields[19],
                    )
                )
        except Exception:
            pass  # tiến trình vừa biến mất hoặc không đọc được: bỏ qua nó
    return members


def _members_from_ps(pgid) -> list[dict]:
    members = []
    with contextlib.suppress(Exception):
        for row in _ps_rows('-o', 'pid=,pgid=,command='):
            columns = row.split(None, 2)
            in_group = len(columns) >= 2 and columns[1].isdigit() and int(columns[1]) == int(pgid)
            if in_group:
                command = columns[2] if len(columns) > 2 else ''
                members.append(dict(pid=int(columns[0]), cmd=command, cwd=''))
    return members


def _thanh_vien(pgid: int) -> list[dict]:
    """Các tiến trình của nhóm (pid, lệnh, thư mục làm việc), lấy được tới đâu hay tới đó.

    Linux, kể cả container tối giản không có `ps`, thì đọc /proc; macOS thì hỏi `ps`. Hỏng cả hai
    thì danh sách rỗng: thông tin này chỉ để mô tả, việc theo dõi không dựa vào nó.
    """
    if _proc_available():
        return _members_from_proc(pgid)
    return _members_from_ps(pgid)


# Những lớp bọc bên ngoài lệnh thật: shell, nohup, env, timeout, sleep.
_WRAPPER = re.compile(r'^(/\S*/)?(sh|bash|zsh|dash|nohup|env|timeout|sleep)$')


def _is_wrapper(word: str) -> bool:
    return _WRAPPER.match(word) is not None


def _unwrap_claude_shell(command: str) -> str:
    # Bash tool của Claude Code gói lệnh thành "bash -c source <snapshot> ... eval '<cmd>' ...";
    # lấy lại <cmd>. Bên trong eval, mỗi dấu ' bị viết thành '"'"' hoặc '\'', nên đổi về như cũ.
    if _CLAUDE_SHELL.search(command) is None:
        return command
    found = _EVAL_INNER.search(command)
    inner = found.group(1).strip() if found else ''
    if not inner:
        return command
    for escaped in ("'\"'\"'", "'\\''"):
        inner = inner.replace(escaped, "'")
    return inner


def _more_real(candidate: str, current: str) -> bool:
    # Lệnh đầu tiên luôn được nhận; sau đó chỉ thay khi đang giữ một lớp bọc mà gặp lệnh thật.
    if not current:
        return True
    return _is_wrapper(current.split()[0]) and not _is_wrapper(candidate.split()[0])


def mo_ta_lenh(members: list[dict]) -> str:
    """Một dòng cho người đọc: lệnh thật nhất trong nhóm, bỏ qua các lớp bọc như sh, nohup."""
    chosen = ''
    for member in members:
        command = _unwrap_claude_shell(str(member.get('cmd') or '').strip())
        if command and _more_real(command, chosen):
            chosen = command
    chosen = re.sub(r'\s+', ' ', chosen)
    return chosen if len(chosen) <= 160 else chosen[:157] + '...'


_SCRATCH_FILE = re.compile(r'\.(tmp|part|lock|log)$', re.I)


def _visible_file(path: Path) -> bool:
    hidden = path.name.startswith('.')
    return not hidden and path.is_file() and _SCRATCH_FILE.search(path.name) is None


def file_moi(thu_muc: str, tu_luc: float, tran: int = TRAN_FILE_MOI) -> list[str]:
    """File được ghi từ mốc `tu_luc` trong thư mục làm việc và các thư mục con ngay dưới nó,
    mới nhất đứng đầu. File, thư mục ẩn và file tạm của trình render bị bỏ qua: người dùng chỉ
    cần biết video nằm ở đâu."""
    if not thu_muc:
        return []
    root = Path(str(thu_muc))
    if not root.is_dir():
        return []
    recent = []
    try:
        top_level = list(root.iterdir())
        candidates = list(top_level)
        for child in top_level:
            if child.is_dir() and not child.name.startswith('.'):
                candidates += child.iterdir()
        for path in candidates:
            if not _visible_file(path):
                continue
            try:
                modified = path.stat().st_mtime
            except Exception:
                continue
            if modified >= tu_luc - 1:
                recent.append((modified, str(path)))
    except Exception:
        return []
    recent.sort(reverse=True)
    return [path for _modified, path in recent[:tran]]


# ---- sổ việc lưu trên đĩa ----
def _save_ledger() -> None:
    # Sổ chỉ dùng để nối lại sau khi máy chủ khởi động lại, nên ghi hỏng thì bỏ qua.
    with contextlib.suppress(Exception):
        _LEDGER.parent.mkdir(parents=True, exist_ok=True)
        temporary = _LEDGER.with_suffix('.tmp')
        temporary.write_text(
            json.dumps(list(_VIEC.values()), ensure_ascii=False, indent=1), encoding='utf-8'
        )
        os.replace(temporary, _LEDGER)


def _nap() -> None:
    try:
        saved = json.loads(_LEDGER.read_text(encoding='utf-8'))
    except Exception:
        return
    for record in saved if isinstance(saved, list) else ():
        if isinstance(record, dict) and record.get('id'):
            _VIEC[str(record['id'])] = record


def _trim_oldest(book: dict) -> None:
    # Tag của việc Kanban, quy trình... không đi qua bước nhận nuôi của khung chat, nên sổ theo
    # tag phải có trần, kẻo cứ phình theo thời gian máy chủ chạy.
    while len(book) > _TAG_LIMIT:
        del book[next(iter(book))]


def ghi_nhom(tag: str, pid: int) -> None:
    """Engine CLI vừa bật: ghi pid của nó, cũng là mã nhóm, vào sổ theo tag của lượt."""
    if not (POSIX and tag and pid):
        return
    with _LOCK:
        known = _NHOM_THEO_TAG.setdefault(str(tag), [])
        group = int(pid)
        if group not in known:
            known.append(group)
        _trim_oldest(_NHOM_THEO_TAG)


# ---- engine sống tiếp sau khi hết lượt (Claude Code) ----
# Có lần một việc render bật từ khung chat chạy xong mà không ai được báo, cả chat lẫn chuông.
# Phép xét nhóm tiến trình ở trên không thấy việc của Claude Code: Naota giữ `claude` sống giữa
# các lượt nên nó không thoát, SDK bật nó không kèm session riêng, còn Bash tool của nó cho mỗi
# lệnh một session MỚI. Vì thế `nohup ffmpeg ... &` mà Claude Code bỏ lại không bao giờ được nhận
# nuôi, và lời dặn `naota_job op=then` mất đi khi hết lượt.
#
# Cách làm thay thế: engine được bật với ENV_MARK=<dấu> trong môi trường. Mọi tiến trình nó sinh ra
# đều mang theo biến này (Claude Code chỉ lọc CLAUDE_CODE_* và BUN_* khỏi shell của nó), nên hết
# lượt thì tiến trình nào có dấu là việc của cuộc trò chuyện ấy. Nhóm bị coi là bỏ lại khi một
# tiến trình gốc của nó mồ côi (cha không còn mang dấu vì shell sinh ra nó đã thoát), hoặc khi tiến
# trình gốc là lệnh Bash tool của Claude Code vẫn đang chạy nền. Chính engine, các máy chủ MCP của
# nó và những gì một engine còn sống đang giữ thì không tính.
ENV_MARK = 'NAOTA_BG_MARK'
_MARKS_BY_TAG: dict[str, list[str]] = {}
# Antigravity: lượt đóng ngay khi agy in kết quả, trong khi agy còn mất 2-3 giây để tắt language
# server. Nhận nuôi lúc đó thì nhóm của chính agy trông như việc bị bỏ lại, nên lượt ghi ở đây
# event mà bộ đọc đặt khi agy đã thoát hẳn, và bước nhận nuôi đợi nó trước.
_EXITING_BY_TAG: dict[str, list[threading.Event]] = {}
_CLAUDE_SHELL = re.compile(r'shell-snapshots/snapshot-|pwd -P >\| \S*claude-[0-9a-f]+-cwd')
_EVAL_INNER = re.compile(r"\beval '(.*?)'(?: < /dev/null)?(?: && pwd -P|$)", re.S)
_SHELL_DASH_C = re.compile(r'^(/\S*/)?(sh|bash|zsh|dash)\s+(-\S+\s+)*-c\b')


def _engine_shell(cmd: str) -> bool:
    """Lệnh shell tool của engine còn đang chạy (tác vụ nền của Claude Code), không phải máy chủ."""
    return bool(_CLAUDE_SHELL.search(cmd) or _SHELL_DASH_C.match(cmd))


def _clean_mark(mark) -> str:
    unsafe_replaced = re.sub(r'[^\w:.-]', '_', str(mark or ''))
    return unsafe_replaced[:120]


def env_mark(mark) -> dict:
    """Biến môi trường gắn cho engine, nhờ đó về sau tìm lại được những việc nó đã bật."""
    cleaned = _clean_mark(mark)
    return {ENV_MARK: cleaned} if POSIX and cleaned else {}


def mark_for(tag) -> str:
    """Dấu của cuộc trò chuyện chứa lượt `tag`.

    Tag dashboard "chat:<sid>:<lượt>" thành "chat:<sid>", vì engine giữ ấm giữa các lượt mang
    mãi dấu của lúc nó được bật. Tag khác (telegram:<id>, một việc) giữ nguyên.
    """
    text = str(tag or '')
    head, *rest = text.split(':')
    if head == 'chat' and len(rest) >= 2:
        return f'{head}:{rest[0]}'
    return text


def mark_env(env, tag):
    """Môi trường bật engine cho lượt `tag`: `env` (None là môi trường của máy chủ) cộng thêm
    dấu của cuộc trò chuyện; dấu cũng được ghi cho lượt để nhận nuôi việc engine bỏ lại.

    Mọi engine CLI đều qua đây, không riêng Claude Code: shell tool nào chạy lệnh trong session
    riêng cũng giấu chúng khỏi phép xét nhóm. Ngoài POSIX thì trả `env` y nguyên.
    """
    mark = mark_for(tag)
    addition = env_mark(mark)
    if not addition:
        return env
    note_mark(tag, mark)
    merged = dict(os.environ if env is None else env)
    merged.update(addition)
    return merged


def note_mark(tag: str, mark) -> None:
    """Lượt `tag` chạy trên engine được bật với env_mark(mark): sẽ nhận nuôi việc nó để lại."""
    cleaned = _clean_mark(mark)
    if not (POSIX and tag and cleaned):
        return
    with _LOCK:
        known = _MARKS_BY_TAG.setdefault(str(tag), [])
        if cleaned not in known:
            known.append(cleaned)
        _trim_oldest(_MARKS_BY_TAG)


def _proc_entry(proc_dir: Path) -> dict | None:
    try:
        stat = (proc_dir / 'stat').read_text()
        fields = _stat_fields(stat)
        command, workdir = _command_and_cwd(proc_dir, stat)
        return dict(
            pid=int(proc_dir.name),
            state=fields[0],
            ppid=int(fields[1]),
            pgid=int(fields[2]),
            cmd=command,
            cwd=workdir,
        )
    except Exception:
        return None


def _marked_from_proc(needle: str) -> list[dict]:
    wanted = needle.encode('utf-8')
    found = []
    for proc_dir in _process_dirs():
        try:
            variables = (proc_dir / 'environ').read_bytes().split(b'\0')
        except Exception:
            continue
        if wanted in variables:
            parsed = _proc_entry(proc_dir)
            if parsed:
                found.append(parsed)
    return found


def _marked_from_ps(needle: str) -> list[dict]:
    found = []
    with contextlib.suppress(Exception):
        for row in _ps_rows('-E', '-ww', '-o', 'pid=,ppid=,pgid=,stat=,command='):
            columns = row.split(None, 4)
            if len(columns) == 5 and needle in columns[4].split():
                found.append(
                    dict(
                        pid=int(columns[0]),
                        ppid=int(columns[1]),
                        pgid=int(columns[2]),
                        state=columns[3][:1],
                        cmd=columns[4].split(f' {ENV_MARK}=')[0],
                        cwd='',
                    )
                )
    return found


def _marked(mark: str) -> list[dict]:
    """Tiến trình còn sống có ENV_MARK=mark trong môi trường: Linux đọc /proc, macOS `ps -E`."""
    needle = f'{ENV_MARK}={mark}'
    if _proc_available():
        return _marked_from_proc(needle)
    return _marked_from_ps(needle)


def _watched_groups() -> set:
    watching = ('run', 'bo_theo_doi')
    with _LOCK:
        return {
            int(job.get('pgid') or 0) for job in _VIEC.values() if job.get('trang_thai') in watching
        }


def _left_behind(members: list[dict], marked_pids: set) -> bool:
    member_pids = {proc['pid'] for proc in members}
    return any(
        root['ppid'] not in marked_pids or _engine_shell(str(root.get('cmd') or ''))
        for root in members
        if root['ppid'] not in member_pids
    )


def groups_left_by_mark(mark) -> list[int]:
    """Nhóm tiến trình mà engine mang dấu `mark` để lại (xem ENV_MARK).

    Không tính nhóm đang được theo dõi, nhóm của chính máy chủ và nhóm có tiến trình do máy chủ bật.
    """
    cleaned = _clean_mark(mark)
    if not (POSIX and cleaned):
        return []
    alive = [proc for proc in _marked(cleaned) if proc.get('state') != 'Z']
    if not alive:
        return []
    marked_pids = {proc['pid'] for proc in alive}
    own_group = -1
    with contextlib.suppress(Exception):
        own_group = os.getpgrp()
    own_pid = os.getpid()
    skipped = _watched_groups()
    skipped.add(own_group)
    groups: dict[int, list[dict]] = {}
    for proc in alive:
        groups.setdefault(int(proc['pgid']), []).append(proc)
    abandoned = [
        pgid
        for pgid, members in groups.items()
        if pgid > 1
        and pgid not in skipped
        and all(proc['ppid'] != own_pid for proc in members)
        and _left_behind(members, marked_pids)
    ]
    return sorted(abandoned)


# ---- lời dặn "xong thì làm tiếp" ----
def dat_loi_dan(chat_id: str, text: str) -> None:
    """Model dặn (tool naota_job op=then): việc nền của lượt này xong thì làm tiếp `text`."""
    chat = str(chat_id or '').strip()
    instruction = str(text or '').strip()
    if chat and instruction:
        with _LOCK:
            _LOI_DAN[chat] = dict(text=instruction[:2000], ts=time.time())


def _lay_loi_dan(chat_id: str) -> str:
    with _LOCK:
        pending = _LOI_DAN.pop(str(chat_id or ''), None)
    expired = not pending or time.time() - float(pending.get('ts') or 0) > TUOI_LOI_DAN
    return '' if expired else str(pending.get('text') or '')


def _started_at(job: dict) -> float:
    return float(job.get('bat_dau') or 0)


def _running_in(job: dict, chat: str) -> bool:
    return job.get('chat_id') == chat and job.get('trang_thai') == 'run'


def gan_loi_dan_cho_viec_dang_chay(chat_id: str, text: str) -> dict | None:
    """Gắn lời dặn "xong thì..." vào việc ĐANG được theo dõi (model nhớ ra ở lượt sau): việc mới
    nhất còn chạy của khung chat. Không có việc nào thì trả None để người gọi giữ làm lời dặn chờ.
    """
    chat = str(chat_id or '')
    with _LOCK:
        running = [job for job in _VIEC.values() if _running_in(job, chat)]
        if not running:
            return None
        newest = max(running, key=_started_at)
        newest.update(sau_khi_xong=str(text or '')[:2000], noi_tiep=True)
    _save_ledger()
    return dict(newest)


def _followup_of_stopped_turn(job: dict, chat: str, since) -> bool:
    return (
        _running_in(job, chat)
        and _started_at(job) >= float(since)
        and bool(job.get('noi_tiep') or job.get('sau_khi_xong'))
    )


def drop_stopped_followups(chat_id: str, since: float | None = None) -> int:
    """Chủ bấm Dừng trong khung chat: phần "làm tiếp" mà lượt bị dừng đã hẹn không tự mở lượt nữa.

    Chỉ hai thứ bị bỏ:
    - lời dặn chờ (naota_job op=then) của khung chat. Lượt bị dừng không tới bước nhận nuôi nên
      chẳng bao giờ trao nó cho việc nào; giữ lại thì nó gắn nhầm vào việc của lượt sau trong tối
      đa TUOI_LOI_DAN giây;
    - phần làm tiếp của việc còn chạy được bật trong lượt bị dừng (`bat_dau >= since`, với
      `since` là lúc lượt đó bắt đầu; None nghĩa là không có lượt nào chạy, không việc nào bị đụng).

    Việc bật từ lượt trước giữ nguyên phần làm tiếp, và mọi việc vẫn chạy, vẫn báo khi xong: Dừng
    là dừng lượt, không dừng việc nền. Trả về số phần làm tiếp đã bỏ.
    """
    chat = str(chat_id or '').strip()
    if not chat:
        return 0
    cleared = 0
    with _LOCK:
        pending_dropped = int(_LOI_DAN.pop(chat, None) is not None)
        for job in _VIEC.values() if since is not None else ():
            if _followup_of_stopped_turn(job, chat, since):
                job['noi_tiep'], job['sau_khi_xong'] = False, ''
                cleared += 1
    if cleared:
        _save_ledger()
    return pending_dropped + cleared


# ---- nhận theo dõi ----
def _new_job(pgid, label, workdir, brain_root, chat_id, followup, continues, depth) -> dict:
    return dict(
        id=f'j{uuid.uuid4().hex[:8]}',
        pgid=int(pgid),
        mo_ta=label,
        cwd=workdir,
        brain_root=str(brain_root or ''),
        chat_id=str(chat_id or ''),
        bat_dau=time.time(),
        trang_thai='run',
        sau_khi_xong=followup,
        noi_tiep=continues,
        do_sau=depth,
    )


def _register(jobs: list[dict]) -> None:
    with _LOCK:
        _VIEC.update((job['id'], job) for job in jobs)
    _save_ledger()
    _dam_bao_vong()


def _only_wrappers(members: list[dict]) -> bool:
    return all(_is_wrapper(str(member.get('cmd') or 'x').split()[0]) for member in members)


def _first_cwd(members: list[dict]) -> str:
    return next((member['cwd'] for member in members if member.get('cwd')), '')


def _adoptable_members(pgid) -> list[dict] | None:
    """Thành viên của một nhóm đáng nhận nuôi, hoặc None khi nhóm chỉ là tiến trình phụ."""
    members = _thanh_vien(pgid)
    if is_engine_helper(members):
        return None
    if mo_ta_lenh(members) and not _only_wrappers(members):
        return members
    # Vừa fork mà chưa exec: chờ một chút rồi đọc lại. Thứ nó exec thành cũng có thể là tiến
    # trình phụ.
    time.sleep(0.15)
    members = _thanh_vien(pgid) or members
    return None if is_engine_helper(members) else members


def nhan_nuoi_theo_tag(
    tag: str, brain_root: str, chat_id: str, *, hua: bool = False, do_sau: int = 0
) -> list[dict]:
    """Hết lượt: nhận theo dõi những nhóm tiến trình của engine còn sống.

    `hua` là câu trả lời của lượt có hứa làm tiếp: việc nền xong sẽ mở lượt nối tiếp dù model
    không dặn. Trả về các việc vừa nhận (rỗng là không có gì chạy ngầm). Lời dặn chờ của khung
    chat luôn bị lấy ra khỏi hàng, vì không có việc thì nó chẳng để làm gì.
    """
    key = str(tag or '')
    with _LOCK:
        pids = list(_NHOM_THEO_TAG.pop(key, []))
        marks = _MARKS_BY_TAG.pop(key, [])
    followup = _lay_loi_dan(chat_id)
    adopted: list[dict] = []
    if not POSIX:
        return adopted
    for mark in marks:
        for group in groups_left_by_mark(mark):
            if group not in pids:
                pids.append(group)
    for pgid in pids:
        if not nhom_con_song(pgid):
            continue
        members = _adoptable_members(pgid)
        if members is None:
            continue
        adopted.append(
            _new_job(
                pgid,
                mo_ta_lenh(members) or _DEFAULT_LABEL,
                _first_cwd(members) or str(brain_root or ''),
                brain_root,
                chat_id,
                followup,
                bool(followup) or bool(hua),
                int(do_sau or 0),
            )
        )
    if adopted:
        _register(adopted)
    return [dict(job) for job in adopted]


def theo_doi_nhom(pgid: int, mo_ta: str, cwd: str, brain_root: str, chat_id: str) -> str:
    """Theo dõi NGAY một nhóm do chính Naota bật (terminal của engine API).

    Khác `nhan_nuoi_theo_tag`: mã nhóm đã biết chắc nên không phải đợi hết lượt mới dò. Trả về mã
    việc, hoặc chuỗi rỗng khi không theo dõi được.
    """
    if not POSIX or not pgid or not chat_id:
        return ''
    followup = _lay_loi_dan(chat_id)
    label = str(mo_ta or _DEFAULT_LABEL)[:200]
    job = _new_job(pgid, label, str(cwd or ''), brain_root, chat_id, followup, bool(followup), 0)
    _register([job])
    return job['id']


def ngung_theo_doi(job_id: str) -> None:
    """Gỡ một việc khỏi sổ mà không báo: model vừa tự dừng nó, báo nữa là thừa."""
    with _LOCK:
        _VIEC.pop(str(job_id or ''), None)
    _save_ledger()


# Máy chủ MCP stdio của engine có khi nán lại một lúc sau khi engine thoát. Đó không phải việc của
# người dùng, nhận nuôi nó là báo sai "việc đã xong sau 3 giây: node mcp-server...". Nhóm chỉ có
# loại tiến trình này thì bỏ qua.
_ENGINE_HELPER = re.compile(r'(\bmcp\b|mcp-server|modelcontextprotocol|mcp_hub|codex mcp)', re.I)

# Tiến trình phụ một CÔNG CỤ giữ cho riêng nó sau khi lệnh đã xong: HyperFrames giữ trình duyệt
# ấm 5 phút (`node .../hyperframes/dist/warmCheck.js 300000`), công cụ build giữ daemon cho lần
# sau (service của esbuild, daemon Gradle và Kotlin, node tái dùng của MSBuild). Từng có lúc nhận
# nuôi chúng mở ra một lượt nối tiếp vô nghĩa ("[Background job finished] warmCheck.js 300000")
# hoặc giữ việc ở trạng thái chạy tới hết thời gian theo dõi. Chỉ tiến trình GỐC bị xét (xem
# is_engine_helper), nên `gradle build` vẫn là việc.
_TOOL_HELPER = re.compile(
    r'(hyperframes[/\\]dist[/\\]warmCheck\.js'
    r'|\besbuild\b.*\s--service='
    r'|org\.gradle\.launcher\.daemon\.bootstrap\.GradleDaemon'
    r'|KotlinCompileDaemon'
    r'|MSBuild\.dll\b.*[/-]nodemode:)',
    re.I,
)


def is_tool_helper(command: str) -> bool:
    """Dòng lệnh thuộc tiến trình phụ của một công cụ (_TOOL_HELPER), không phải việc của chủ."""
    return bool(_TOOL_HELPER.search(str(command or '')))


def _is_helper_command(command: str) -> bool:
    return bool(_ENGINE_HELPER.search(command)) or is_tool_helper(command)


def is_engine_helper(members: list[dict]) -> bool:
    """Nhóm chỉ có tiến trình phụ: mọi tiến trình GỐC (cha ở ngoài nhóm, tức thứ còn lại khi engine
    hay công cụ đã thoát) đều là máy chủ MCP hoặc tiến trình phụ của công cụ. Con của chúng thì
    tên gì cũng được."""
    alive = [member for member in members if member.get('state') != 'Z']
    alive_pids = {member.get('pid') for member in alive}
    roots = [member for member in alive if member.get('ppid') not in alive_pids]
    return bool(roots) and all(_is_helper_command(str(root.get('cmd') or '')) for root in roots)


def co_nhom_song(tag: str) -> bool:
    """Tag còn nhóm nào sống không, mà KHÔNG lấy khỏi sổ. Người gọi dựa vào đó để quyết có chờ
    một nhịp trước khi nhận nuôi."""
    key = str(tag or '')
    with _LOCK:
        pids = list(_NHOM_THEO_TAG.get(key, []))
        marks = list(_MARKS_BY_TAG.get(key, []))
    return any(map(nhom_con_song, pids)) or any(map(groups_left_by_mark, marks))


def bo_tag(tag: str) -> None:
    """Lượt không tới được bước nhận nuôi (lỗi, bị dừng): quên tag để sổ khỏi phình."""
    key = str(tag or '')
    with _LOCK:
        for book in (_NHOM_THEO_TAG, _MARKS_BY_TAG, _EXITING_BY_TAG):
            book.pop(key, None)


def note_engine_exiting(tag: str, gone: threading.Event) -> None:
    """Engine của lượt `tag` đã trả lời và đang thoát; `gone` được đặt khi nó thoát hẳn."""
    if not POSIX or not tag or gone is None:
        return
    with _LOCK:
        _EXITING_BY_TAG.setdefault(str(tag), []).append(gone)
        _trim_oldest(_EXITING_BY_TAG)


def wait_engine_exit(tag: str, timeout: float = 30.0) -> None:
    """Đợi mọi engine đã ghi cho `tag` thoát hẳn, tổng cộng không quá `timeout` giây."""
    with _LOCK:
        exits = _EXITING_BY_TAG.pop(str(tag or ''), [])
    deadline = time.monotonic() + max(0.0, timeout)
    for exited in exits:
        exited.wait(max(0.0, deadline - time.monotonic()))


# ---- tra cứu và dừng việc ----
def dang_chay(chat_id: str = '', brain_root: str = '') -> list[dict]:
    with _LOCK:
        snapshot = [dict(job) for job in _VIEC.values() if job.get('trang_thai') == 'run']
    selected = [
        job
        for job in snapshot
        if (not chat_id or job.get('chat_id') == chat_id)
        and (not brain_root or job.get('brain_root') == brain_root)
    ]
    selected.sort(key=_started_at)
    return selected


def gan_day(chat_id: str = '', tran: int = 10) -> list[dict]:
    with _LOCK:
        matching = [job for job in _VIEC.values() if not chat_id or job.get('chat_id') == chat_id]
        latest = sorted(matching, key=_started_at, reverse=True)[:tran]
        changed = _settle_unwatched(latest)
        copies = [dict(job) for job in latest]
    if changed:
        _save_ledger()
    return copies


def _member_ids(members: list[dict]) -> list[str]:
    """Dấu nhận ra một nhóm: "pid:thời điểm khởi động" của từng thành viên còn sống (không có
    /proc thì thời điểm để trống)."""
    ids = set()
    for member in members:
        if member.get('state') != 'Z':
            ids.add(f'{member.get("pid")}:{member.get("start") or ""}')
    return sorted(ids)


def _unwatched_state(job: dict) -> str:
    """Tình trạng của việc đã quá thời gian theo dõi.

    "ours": nhóm vẫn đúng là nhóm Naota từng theo dõi; "gone": không còn; "unknown": nhóm sống
    mà không có dấu nhận ra (ngừng theo dõi trước khi có dấu). Sau khi ngừng theo dõi, mã nhóm có
    thể chết rồi bị một nhóm khác dùng lại (container khởi động lại là pid đếm lại từ đầu), nên mã
    còn sống là chưa đủ: phải còn ít nhất một thành viên đã ghi dấu. Dấu được cập nhật luôn.
    """
    pgid = int(job.get('pgid') or 0)
    if not nhom_con_song(pgid):
        return 'gone'
    # Không có thời điểm khởi động (không /proc, như macOS) thì dấu chỉ là "pid:", và trưởng nhóm
    # của một nhóm dùng lại mã cũ cũng khớp, nên không kết luận được.
    if all(item.endswith(':') for item in job.get('ids') or ()):
        return 'unknown'
    current = _member_ids(_thanh_vien(pgid))
    if set(job['ids']).isdisjoint(current):
        return 'gone'
    job['ids'] = current
    return 'ours'


def _settle_unwatched(jobs: list[dict]) -> bool:
    """Việc quá thời gian theo dõi mà nhóm đã mất thì chuyển sang "gone", để danh sách không báo
    là còn chạy."""
    changed = False
    for job in jobs:
        if job.get('trang_thai') == 'bo_theo_doi' and _unwatched_state(job) == 'gone':
            job['trang_thai'] = 'gone'
            changed = True
    return changed


def huy(job_id: str) -> dict | None:
    """Dừng một việc bằng TERM gửi cả nhóm; vòng theo dõi thấy nhóm chết thì báo như thường.

    Việc đã quá thời gian theo dõi (bo_theo_doi) vẫn dừng được khi nhóm của chính nó còn sống:
    nó được theo dõi lại từ lúc này để lần dừng cũng được báo như mọi việc khác.
    """
    with _LOCK:
        job = _VIEC.get(str(job_id or ''))
        if not job:
            return None
        status = job.get('trang_thai')
        if status == 'bo_theo_doi':
            verdict = _unwatched_state(job)
            if verdict == 'gone':
                job['trang_thai'] = 'gone'
                _save_ledger()
            if verdict != 'ours':
                return None
            job.update(trang_thai='run', watch_from=time.time())
            job.pop('ket_thuc', None)
        elif status != 'run':
            return None
        job['huy'] = True
    with contextlib.suppress(Exception):
        os.killpg(int(job['pgid']), signal.SIGTERM)
    _save_ledger()
    _dam_bao_vong()
    return dict(job)


def thoi_luong(giay: float) -> str:
    seconds = max(0, int(giay))
    minutes, leftover = divmod(seconds, 60)
    if minutes == 0:
        return f'{seconds} giây'
    if seconds >= 3600:
        return f'{seconds // 3600} giờ {minutes % 60} phút'
    if leftover and seconds < 600:
        return f'{minutes} phút {leftover} giây'
    return f'{minutes} phút'


# ---- vòng theo dõi ----
def dat_khi_xong(cb: Callable[[dict], Any]) -> None:
    global _on_finish
    _on_finish = cb


def _needs_better_label(label) -> bool:
    return label in ('', _DEFAULT_LABEL) or _is_wrapper(str(label or '').split(' ')[0])


def _drop(job: dict) -> None:
    with _LOCK:
        _VIEC.pop(job.get('id'), None)


def _check_job(job: dict, moment: float) -> str:
    """Xét một việc đang chạy ở một nhịp: 'drop' (bỏ lặng lẽ), 'ended' (vừa kết thúc) hoặc ''."""
    if is_tool_helper(job.get('mo_ta')):
        # Tiến trình phụ của công cụ (nhận nuôi trước khi nó exec, hoặc bởi bản cũ chưa có phép
        # xét này): bỏ theo dõi lặng lẽ, vì báo ra là mở một lượt nối tiếp vô nghĩa.
        return 'drop'
    pgid = job.get('pgid') or 0
    if not nhom_con_song(pgid):
        job['trang_thai'] = 'huy' if job.get('huy') else 'xong'
        job['ket_thuc'] = moment
        workdir = job.get('cwd') or job.get('brain_root') or ''
        job['file_moi'] = file_moi(workdir, float(job.get('bat_dau') or moment))
        return 'ended'
    # Lúc nhận nuôi lệnh có khi mới fork (chỉ thấy vỏ "sh"); tới giờ nó đã exec thành lệnh thật,
    # nên mô tả và thư mục được cập nhật cho báo cáo cuối dễ đọc.
    if _needs_better_label(job.get('mo_ta')):
        members = _thanh_vien(pgid)
        if is_engine_helper(members):
            return 'drop'
        label = mo_ta_lenh(members)
        if label and label != job.get('mo_ta'):
            job['mo_ta'] = label
            workdir = _first_cwd(members)
            if workdir:
                job['cwd'] = workdir
    watched_since = float(job.get('watch_from') or job.get('bat_dau') or moment)
    if moment - watched_since <= TRAN_THEO_DOI:
        return ''
    job.update(trang_thai='bo_theo_doi', ket_thuc=moment)
    # Dấu của nhóm, để về sau vẫn dừng được đúng nhóm này.
    job['ids'] = _member_ids(_thanh_vien(pgid))
    return 'ended'


def kiem_mot_luot(now: float = 0.0) -> list[dict]:
    """Một nhịp của vòng theo dõi, để riêng cho test gọi thẳng. Trả về các việc vừa KẾT THÚC."""
    moment = float(now) or time.time()
    with _LOCK:
        running = [job for job in _VIEC.values() if job.get('trang_thai') == 'run']
    ended = []
    dropped_any = False
    for job in running:
        verdict = _check_job(job, moment)
        if verdict == 'drop':
            _drop(job)
            dropped_any = True
        elif verdict == 'ended':
            ended.append(job)
    if ended or dropped_any:
        _save_ledger()
    return [dict(job) for job in ended]


async def _goi_khi_xong(job: dict) -> None:
    callback = _on_finish
    if callback is None:
        return
    try:
        result = callback(job)
        if asyncio.iscoroutine(result):
            await result
    except Exception as exc:
        print(f'[tien trinh nen] báo xong lỗi: {type(exc).__name__}: {exc}')


async def _report_finished() -> None:
    try:
        for job in kiem_mot_luot():
            await _goi_khi_xong(job)
    except Exception as exc:
        print(f'[tien trinh nen] vòng theo dõi lỗi: {type(exc).__name__}: {exc}')


async def _watch_loop() -> None:
    # Hết việc thì vòng tự dừng; việc mới đăng ký sẽ bật lại nó.
    await _report_finished()
    while dang_chay():
        await asyncio.sleep(NHIP_GIAY)
        await _report_finished()


def _remember_loop() -> asyncio.AbstractEventLoop | None:
    """Loop đang chạy của luồng gọi (None ở luồng phụ); nhận nó làm loop máy chủ khi loop máy chủ
    đã biết không còn chạy hoặc chưa có."""
    global _server_loop
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        return None
    if _server_loop is None or not _server_loop.is_running():
        _server_loop = running
    return running


def _dam_bao_vong() -> None:
    """Giữ đúng một vòng theo dõi chạy trên loop máy chủ, gọi từ luồng nào cũng vậy.

    `theo_doi_nhom` được `coding_terminal.chay_nen` gọi, mà hub chạy trong `asyncio.to_thread`,
    một luồng không có loop. Trước kia vì thế vòng không bao giờ bật và việc cứ "đang chạy" tới
    lần máy chủ khởi động lại. Giờ việc bật vòng được chuyển về loop máy chủ bằng
    `call_soon_threadsafe`; hàm này chạy lại ở đó và bật vòng.
    """
    global _watcher
    here = _remember_loop()
    server = _server_loop
    if server is None or server.is_closed() or not server.is_running():
        return  # chưa có loop máy chủ sống: khoi_dong() sẽ lo các việc này ở lần bật sau
    if here is not server:
        with contextlib.suppress(RuntimeError):  # loop vừa đóng giữa chừng: như trên
            server.call_soon_threadsafe(_dam_bao_vong)
        return
    stale = _watcher is None or _watcher.done() or _watcher.get_loop() is not server
    if stale:
        _watcher = server.create_task(_watch_loop())


def khoi_dong() -> None:
    """Máy chủ vừa bật: nạp sổ cũ và theo dõi tiếp những việc còn "run".

    Engine chạy trong session riêng nên việc nền sống qua lần máy chủ khởi động lại. Nhóm đã chết
    thì nhịp đầu của vòng theo dõi báo "xong", kèm file mới như mọi khi.
    """
    _remember_loop()  # đang ở loop máy chủ, nhớ nó để luồng phụ đẩy việc bật vòng về đây
    _nap()
    if dang_chay():
        _dam_bao_vong()
