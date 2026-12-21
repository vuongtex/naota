"""Bundled plugin: tool `naota_job`, the "when it finishes, do this next" note, plus a way to list
and stop background work.

Why it exists: Naota once said "Đang render nền, xong mình ghép tiếng và gửi video" and then went
quiet; the video was done but the owner had to ask three times to find out. The server now picks
up by ITSELF every background command an engine leaves running when its turn ends
(`server/tien_trinh_nen.py`), with no help from the model. The only thing the server cannot guess
is what should happen once the work is done, and that is what this tool lets the model say.

The tool does NOT run commands. Handing API engines a shell through this side door would open
exactly what CLAUDE.md says they lack. Engines that have a shell start background commands
themselves as usual (`cmd > log 2>&1 &`); watching them is the server's job.

Operations:
- then: leave the next step for when THIS turn's background work completes. Call it in the turn
  that started the command. If the chat already has a watched job from an earlier turn, the note
  is attached to that job instead.
- list: recent background jobs of the chat (running, done, stopped).
- cancel: stop one job by its id.
"""

from __future__ import annotations

import time

try:
    import tien_trinh_nen
except Exception:  # loaded outside the server process
    tien_trinh_nen = None
try:
    import luot_dang_chay
except Exception:
    luot_dang_chay = None

_TEN_TRANG_THAI = {
    "run": "đang chạy",
    "xong": "xong",
    "huy": "đã dừng",
    "bo_theo_doi": "ngừng theo dõi (vẫn chạy, vẫn dừng được)",
    "gone": "đã tắt sau khi ngừng theo dõi",
}

_NO_CHAT = (
    "ERROR: không xác định được khung chat đang hỏi, nên không có chỗ để làm tiếp. "
    "Truyền chat_id lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
)
_NOTE_SAVED = (
    "Đã ghi lời dặn. Hết lượt này, lệnh chạy ngầm nào của lượt còn sống sẽ được Naota theo "
    "dõi; xong là tự báo về khung chat này rồi mở một lượt mới để làm tiếp đúng lời dặn. "
    "Nếu hết lượt mà KHÔNG còn lệnh ngầm nào chạy thì lời dặn bị bỏ - hãy chắc lệnh đã "
    "được bật ngầm (vd `cmd > out.log 2>&1 &`) trước khi kết thúc lượt. Có thể nói với "
    "người dùng là kết quả sẽ tự về đây."
)
_NO_WINDOWS = (
    "ERROR: theo dõi việc chạy nền chưa hỗ trợ Windows. Hãy chạy lệnh trong lượt này "
    "(không chạy ngầm) để trả kết quả ngay, hoặc giao việc Kanban."
)


def _arg(args, key) -> str:
    return str((args or {}).get(key) or "").strip()


def _chat(args, ctx) -> str:
    """The chat to report to: the given chat_id, else the one running in this brain, else ''."""
    chat = _arg(args, "chat_id")
    if chat or luot_dang_chay is None or not ctx.vault_root:
        return chat
    try:
        return luot_dang_chay.doan_chat_id(ctx.vault_root) or ""
    except Exception:
        return ""


def _then(args, ctx) -> str:
    note = _arg(args, "text")
    if not note:
        return "ERROR: thiếu text - nói rõ việc cần làm khi việc chạy nền xong."
    chat = _chat(args, ctx)
    if not chat:
        return _NO_CHAT
    job = tien_trinh_nen.gan_loi_dan_cho_viec_dang_chay(chat, note)
    if not job:
        tien_trinh_nen.dat_loi_dan(chat, note)
        return _NOTE_SAVED
    return (
        f"Đã gắn lời dặn vào việc đang chạy {job['id']} (`{job.get('mo_ta', '')}`). Xong là "
        "Naota tự báo về khung chat này và làm tiếp đúng lời dặn."
    )


def _job_line(job, now) -> str:
    started = float(job.get("bat_dau") or now)
    ended = float(job.get("ket_thuc") or now)
    took = tien_trinh_nen.thoi_luong(ended - started)
    state = job.get("trang_thai")
    line = f"{job['id']} · {_TEN_TRANG_THAI.get(state, state)} · {took} · {job.get('mo_ta', '')}"
    if job.get("sau_khi_xong"):
        line += f" · làm tiếp: {job['sau_khi_xong']}"
    return line


def _list(args, ctx) -> str:
    chat = _chat(args, ctx)
    if chat:
        jobs = tien_trinh_nen.gan_day(chat)
    else:
        jobs = tien_trinh_nen.dang_chay(brain_root=ctx.vault_root or "")
    if not jobs:
        return "Không có việc chạy nền nào của khung chat này."
    now = time.time()
    return "\n".join(_job_line(job, now) for job in jobs)


def _cancel(args, ctx) -> str:
    job_id = _arg(args, "id")
    if not job_id:
        return "ERROR: thiếu id của việc cần dừng (xem op=list)."
    job = tien_trinh_nen.huy(job_id)
    if not job:
        return f"Không có việc đang chạy nào mang mã {job_id}."
    return (
        f"Đã gửi lệnh dừng cho {job_id} (`{job.get('mo_ta', '')}`). Naota sẽ báo khi nó dừng hẳn."
    )


_OPS = {"then": _then, "list": _list, "cancel": _cancel}


def _chay(args, ctx) -> str:
    if tien_trinh_nen is None:
        return "ERROR: bộ theo dõi việc chạy nền chưa sẵn sàng trên máy chủ này."
    if not tien_trinh_nen.POSIX:
        return _NO_WINDOWS
    handler = _OPS.get(_arg(args, "op").lower())
    if handler is None:
        return "ERROR: op phải là then, list hoặc cancel."
    return handler(args, ctx)


_ABOUT = (
    "Việc chạy nền mà chính bạn đã bật ngầm bằng shell (render video, build, tải file lớn). "
    "Khi hết lượt, Naota TỰ theo dõi mọi lệnh ngầm còn chạy và báo về khung chat lúc xong, nên "
    "bạn không cần hứa 'xong em báo'. "
    "op=then: dặn việc phải làm khi việc nền xong (ví dụ 'ghép tiếng vào video, kiểm 8 khung "
    "hình, gửi file'); Naota sẽ mở một lượt mới để làm đúng việc đó. Gọi ngay trong lượt đã bật "
    "lệnh ngầm. op=list: xem các việc chạy nền của khung chat. op=cancel id=...: dừng một việc. "
    "Tool này không tự chạy lệnh."
)


def register(ctx):
    ctx.register_tool(
        "naota_job",
        _ABOUT,
        _chay,
        schema={
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["then", "list", "cancel"]},
                "text": {
                    "type": "string",
                    "description": "Việc phải làm khi việc nền xong (op=then)",
                },
                "id": {"type": "string", "description": "Mã của việc (op=cancel)"},
                "chat_id": {
                    "type": "string",
                    "description": "Khung chat, ví dụ web:<mã phiên>; bỏ trống để tự nhận",
                },
            },
            "required": ["op"],
        },
        min_mode="safe",
        emoji="⏳",
    )
