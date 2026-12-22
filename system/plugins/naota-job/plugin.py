"""System plugin `naota_job`: say what to do after a background command ends, see those commands,
stop one.

The story behind it: an engine once promised "Đang render nền, xong mình ghép tiếng và gửi video"
and then nothing happened. The video had finished long before the owner, on the third question,
found out. Since then the server adopts every shell command an engine leaves alive at the end of
a turn (`server/tien_trinh_nen.py`) and reports when it stops, without the model doing anything.
What the server cannot know is the follow-up, and this tool is how the model writes it down.

Running commands is deliberately NOT part of this tool. API engines have no native shell, and a
"run this for me" op here would hand them one by the back door. Engines with a shell keep starting
their own background work (`cmd > log 2>&1 &`); the server keeps watching it.

Ops:
- then: attach the follow-up to the background work of the current turn. If an earlier turn of
  the same chat already has a job being watched, the note goes onto that job.
- list: the chat's recent background jobs, whatever their state.
- cancel: stop one job, given its id.
"""

from __future__ import annotations

import importlib
import time


def _server_module(name):
    """Import a server module, or None when the plugin is loaded on its own."""
    try:
        return importlib.import_module(name)
    except Exception:
        return None


tien_trinh_nen = _server_module("tien_trinh_nen")
luot_dang_chay = _server_module("luot_dang_chay")

# Words shown for each job state the watcher records.
_STATE_WORDS = {
    "run": "đang chạy",
    "xong": "xong",
    "huy": "đã dừng",
    "bo_theo_doi": "ngừng theo dõi (vẫn chạy, vẫn dừng được)",
    "gone": "đã tắt sau khi ngừng theo dõi",
}

_MSG_NO_TRACKER = "ERROR: bộ theo dõi việc chạy nền chưa sẵn sàng trên máy chủ này."
_MSG_WINDOWS = (
    "ERROR: theo dõi việc chạy nền chưa hỗ trợ Windows. Hãy chạy lệnh trong lượt này "
    "(không chạy ngầm) để trả kết quả ngay, hoặc giao việc Kanban."
)
_MSG_BAD_OP = "ERROR: op phải là then, list hoặc cancel."
_MSG_NO_TEXT = "ERROR: thiếu text - nói rõ việc cần làm khi việc chạy nền xong."
_MSG_NO_ID = "ERROR: thiếu id của việc cần dừng (xem op=list)."
_MSG_EMPTY = "Không có việc chạy nền nào của khung chat này."
_MSG_NO_CHAT = (
    "ERROR: không xác định được khung chat đang hỏi, nên không có chỗ để làm tiếp. "
    "Truyền chat_id lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
)
_MSG_PARKED = (
    "Đã ghi lời dặn. Hết lượt này, lệnh chạy ngầm nào của lượt còn sống sẽ được Naota theo "
    "dõi; xong là tự báo về khung chat này rồi mở một lượt mới để làm tiếp đúng lời dặn. "
    "Nếu hết lượt mà KHÔNG còn lệnh ngầm nào chạy thì lời dặn bị bỏ - hãy chắc lệnh đã "
    "được bật ngầm (vd `cmd > out.log 2>&1 &`) trước khi kết thúc lượt. Có thể nói với "
    "người dùng là kết quả sẽ tự về đây."
)


def _text(args, key: str) -> str:
    value = (args or {}).get(key)
    return str(value).strip() if value else ""


def _target_chat(args, ctx) -> str:
    """Where results go: an explicit chat_id wins, otherwise the chat this brain is running now."""
    given = _text(args, "chat_id")
    if given:
        return given
    if luot_dang_chay is None or not ctx.vault_root:
        return ""
    try:
        return luot_dang_chay.doan_chat_id(ctx.vault_root) or ""
    except Exception:
        return ""


def _describe(job: dict, now: float) -> str:
    """One line per job: id, state, how long it ran (or has been running), command, follow-up."""
    began = float(job.get("bat_dau") or now)
    finished = float(job.get("ket_thuc") or now)
    state = job.get("trang_thai")
    parts = [
        job["id"],
        _STATE_WORDS.get(state, state),
        tien_trinh_nen.thoi_luong(finished - began),
        job.get("mo_ta", ""),
    ]
    follow_up = job.get("sau_khi_xong")
    if follow_up:
        parts.append(f"làm tiếp: {follow_up}")
    # str(): a record read back from disk may hold None in a field; one bad job must not break
    # the whole list.
    return " · ".join(str(part) for part in parts)


def _op_then(args, ctx) -> str:
    note = _text(args, "text")
    if not note:
        return _MSG_NO_TEXT
    chat = _target_chat(args, ctx)
    if not chat:
        return _MSG_NO_CHAT
    running = tien_trinh_nen.gan_loi_dan_cho_viec_dang_chay(chat, note)
    if running:
        return (
            f"Đã gắn lời dặn vào việc đang chạy {running['id']} (`{running.get('mo_ta', '')}`). "
            "Xong là Naota tự báo về khung chat này và làm tiếp đúng lời dặn."
        )
    # Nothing is being watched yet: park the note until this turn ends and its jobs get adopted.
    tien_trinh_nen.dat_loi_dan(chat, note)
    return _MSG_PARKED


def _op_list(args, ctx) -> str:
    chat = _target_chat(args, ctx)
    if chat:
        jobs = tien_trinh_nen.gan_day(chat)
    else:
        jobs = tien_trinh_nen.dang_chay(brain_root=ctx.vault_root or "")
    if not jobs:
        return _MSG_EMPTY
    now = time.time()
    return "\n".join(_describe(job, now) for job in jobs)


def _op_cancel(args, ctx) -> str:
    wanted = _text(args, "id")
    if not wanted:
        return _MSG_NO_ID
    stopped = tien_trinh_nen.huy(wanted)
    if not stopped:
        return f"Không có việc đang chạy nào mang mã {wanted}."
    return (
        f"Đã gửi lệnh dừng cho {wanted} (`{stopped.get('mo_ta', '')}`). "
        "Naota sẽ báo khi nó dừng hẳn."
    )


_HANDLERS = {"then": _op_then, "list": _op_list, "cancel": _op_cancel}


def _chay(args, ctx) -> str:
    if tien_trinh_nen is None:
        return _MSG_NO_TRACKER
    if not tien_trinh_nen.POSIX:
        return _MSG_WINDOWS
    handler = _HANDLERS.get(_text(args, "op").lower())
    return handler(args, ctx) if handler else _MSG_BAD_OP


_ABOUT = (
    "Việc chạy nền mà chính bạn đã bật ngầm bằng shell (render video, build, tải file lớn). "
    "Khi hết lượt, Naota TỰ theo dõi mọi lệnh ngầm còn chạy và báo về khung chat lúc xong, nên "
    "bạn không cần hứa 'xong em báo'. "
    "op=then: dặn việc phải làm khi việc nền xong (ví dụ 'ghép tiếng vào video, kiểm 8 khung "
    "hình, gửi file'); Naota sẽ mở một lượt mới để làm đúng việc đó. Gọi ngay trong lượt đã bật "
    "lệnh ngầm. op=list: xem các việc chạy nền của khung chat. op=cancel id=...: dừng một việc. "
    "Tool này không tự chạy lệnh."
)

_SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(_HANDLERS)},
        "text": {"type": "string", "description": "Việc phải làm khi việc nền xong (op=then)"},
        "id": {"type": "string", "description": "Mã của việc (op=cancel)"},
        "chat_id": {
            "type": "string",
            "description": "Khung chat, ví dụ web:<mã phiên>; bỏ trống để tự nhận",
        },
    },
    "required": ["op"],
}


def register(ctx):
    ctx.register_tool("naota_job", _ABOUT, _chay, schema=_SCHEMA, min_mode="safe", emoji="⏳")
