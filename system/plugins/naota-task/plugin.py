"""Bundled plugin: tool `naota_task`, queue Kanban jobs and check on them from EVERY engine.

Why this tool exists
====================
`CLAUDE.md` and `docs/10-models-va-engine.md` both promise every brain the same toolkit, Kanban
jobs included, with shell commands as the only difference.

Until this version that promise was FALSE. The only way to queue a job was `POST /kanban/task`,
which needs Bash and curl, so only Claude Code and Codex could do it and the five API engines
were left out. Worse, `CLAUDE.md` itself tells Naota "never say you cannot do tasks, that is
false", so an API engine would CONFIDENTLY accept the job and then do nothing: the worst kind of
failure, because the owner waits for work that never runs.

There were two fixes: bring the docs down to the code, or bring the code up to the docs. The
second was chosen. Queuing work is used for real, and leaving it on two engines would break the
"swap brains freely without losing anything" promise exactly where it hurts most.

Called DIRECTLY, not over HTTP
==============================
`naota-schedule` can POST to `/reminders` because that route is DELIBERATELY open to localhost
without sign-in (`main._AUTH_LOCAL_EXACT`). `/kanban/task` is not, and the only way to reach it
over HTTP would be adding it to that exemption list, letting any process on the server queue
work for Naota with no credential. Not worth it when the plugin already runs IN-PROCESS:
`tasks.current()` hands over the real queue and opens no new door.

Permission level
================
- Default `full`: the job performs REAL outside actions (create orders, pay, run ads, send
  messages) just as when the owner is chatting. The old "never hand money/orders/posts/customer
  messages to automation" rule is gone; this tool used to refuse `mode="full"` outright and
  default to `suggest`. For a lighter job pass `mode="auto"` (draft files) or `"suggest"` (read).

Two rules stay, because they are about running on the RIGHT brain and reporting to the RIGHT
person, not about permission:
- Empty `vault_root` gives a clear error and NEVER silently falls back to Brain Default. A job
  on the wrong brain runs on someone else's data.
- Empty `chat_id` gives a WARNING in the reply instead of being swallowed: the result would go
  to the first Telegram ID in the whitelist, and with no Telegram wired it VANISHES. The model
  must take the session id from the "KÊNH HỘI THOẠI HIỆN TẠI" block and pass it.

Scope: `add`, `list`, `answer`, `accept`, `fix` and `cancel`. Moving columns and approving jobs
waiting for approval stay on the Tasks page, since those need the board in view; the tool
description says so plainly instead of leaving the model to guess.

`cancel`: cancels a job through `TasksFeature.cancel`, the same path as the Tasks page button,
so a running job has its worker stopped and the job log gets the line the page writes, plus the
owner's reason. Always by `id`: cancelling cannot be undone, so a missing id is never guessed.
`fix` also takes `note`, the owner's extra instruction for the redo; it lands in the job's Q&A
log as a follow-up the next run reads.

`answer`: a background job that stops to ask (`[[NEEDS_INPUT]]`) sends its question to the chat
of whoever queued it. They answer RIGHT THERE (web, Telegram, Zalo), the model passes the answer
here verbatim and the job resumes with it. Without `id`, when the brain has exactly ONE job
waiting that job is used; with more, the list goes back so the model asks again, NEVER guessing.

`accept` / `fix`: a finished job whose self check still fails after one self repair stops at
`acceptance_failed` and messages the chat. There is no question to answer, only two choices:
take the result, or send it back for a redo. The owner picks right in chat instead of opening
the Tasks page. Same picking rule as `answer`: without `id`, one waiting job is used, several
give back a list to ask about.

`route`: `auto` or `wf:<slug>` of a workflow that EXISTS. Before this version the tool had no
such argument while `naota_workflow`'s description said "use naota_task with route wf:<slug>",
so chat had no way to queue a real workflow run. Once a job went out with route auto, the
workflow name only in its description, and the workflow's six agents were never called. Now a
wrong slug is refused clearly, and route auto on a job whose text names exactly one real
workflow returns a warning so the model can queue it again correctly.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import tasks as tasks_mod
import workflow_graph

try:
    from skill_router import read_frontmatter_only
except Exception:  # loaded on its own, outside the server
    read_frontmatter_only = None

try:
    import luot_dang_chay
except Exception:  # outside the server (a lone test): no ledger, so no guessing
    luot_dang_chay = None

# Cap on how many jobs a listing shows. A tool result goes straight into the chat turn, and API
# engines also cut it at 8000 characters (engine._clip_tool_result); listing 200 jobs would push
# the important part of the question out.
_LIST_MAX = 40

# Columns worth reporting, in the order the owner cares about: running first, finished last.
_COT = [
    ("running", "đang chạy"),
    ("review", "chờ duyệt"),
    ("blocked", "kẹt"),
    ("ready", "sẵn sàng"),
    ("todo", "chờ tới lượt"),
    ("triage", "mới nhận"),
    ("done", "xong"),
]

_MODE_CHO_PHEP = ("suggest", "auto", "full")
_MODE_MAC_DINH = "full"
_MODE_LABEL = {
    "suggest": "chỉ đọc và đề xuất",
    "auto": "được ghi file nháp trong brain",
    "full": "toàn quyền, tự thao tác ra ngoài",
}

# Only orchestration level "auto" has a dispatcher that takes jobs off the queue
# (`tasks.TaskRunner._dispatch`). "off" (the default of EVERY new brain) and "manual" leave jobs
# sitting forever.
_CANH_BAO_DIEU_PHOI = (
    'LƯU Ý QUAN TRỌNG: điều phối việc nền của brain này đang ở mức "{muc}" nên việc chỉ nằm '
    "xếp hàng, KHÔNG tự chạy và sẽ không có kết quả nào tự về. Phải nói thẳng điều này với "
    'người dùng và bảo họ bật "AI tự vận hành" ở trang Nhiệm vụ, đừng hứa là việc đang chạy.'
)

_NO_QUEUE = (
    "ERROR: hàng đợi việc chưa sẵn sàng (máy chủ đang khởi động?). "
    "Thử lại sau vài giây, hoặc giao việc ở trang Nhiệm vụ trên dashboard."
)


def _arg(args, key) -> str:
    return str((args or {}).get(key) or "").strip()


def _dieu_phoi_chay(muc) -> bool:
    return str(muc or "").strip().lower() == "auto"


def _off_warning(level) -> str:
    return _CANH_BAO_DIEU_PHOI.format(muc=str(level or "off"))


def _meta_of(path) -> dict:
    if read_frontmatter_only is None:
        return {}
    try:
        return read_frontmatter_only(path)[0] or {}
    except Exception:
        return {}


def _workflows(f, vault_root) -> dict:
    """{slug: (name, status)} for the brain's workflows; empty when they cannot be read."""
    try:
        folder = Path(f.deps.workflows_dir(vault_root))
    except Exception:
        return {}
    try:
        files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    except OSError:
        files = []
    found = {}
    for path in files:
        meta = _meta_of(path)
        found[path.stem] = (
            str(meta.get("name") or path.stem),
            workflow_graph.workflow_status(meta),
        )
    return found


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def _workflow_nhac_toi(wfs: dict, title: str, intent: str) -> list:
    """Slugs of the workflows the job text names, by slug or by display name."""
    text = _norm(title + " " + intent)
    named = []
    for slug, (name, _status) in wfs.items():
        by_slug = len(slug) >= 6 and slug.lower() in text
        by_name = len(_norm(name)) >= 6 and _norm(name) in text
        if by_slug or by_name:
            named.append(slug)
    return named


def _feature():
    f = tasks_mod.current()
    if f is None:
        return None, _NO_QUEUE
    return f, ""


def _known_workflows(wfs) -> str:
    return ", ".join(sorted(wfs)) or "(chưa có quy trình nào)"


def _check_route(route, wfs, title, intent):
    """(route, warning, error) for the requested route; error is "" when the job may go out."""
    if route == "auto":
        named = _workflow_nhac_toi(wfs, title, intent)
        if not named:
            return route, "", ""
        warning = (
            "CẢNH BÁO: việc này nhắc tới quy trình "
            + ", ".join(f"wf:{s}" for s in named)
            + " nhưng được giao với route auto, nên MỘT worker chung sẽ làm hết thay vì chạy "
            "đúng các agent của quy trình. Nếu người dùng muốn chạy quy trình đó thì giao lại "
            "với route=wf:<slug> (đặt tên việc khác đi, vì tên trùng sẽ bị từ chối)."
        )
        return route, warning, ""
    slug = route[3:].strip() if route.startswith("wf:") else ""
    if not slug:
        return (
            route,
            "",
            (
                "ERROR: route chỉ nhận 'auto' hoặc 'wf:<slug>' của một quy trình có thật. "
                "Quy trình đang có: " + _known_workflows(wfs) + "."
            ),
        )
    if slug not in wfs:
        return (
            route,
            "",
            (
                f"ERROR: không có quy trình '{slug}' trong brain này nên chưa giao việc. "
                "Quy trình đang có: "
                + _known_workflows(wfs)
                + ". Hỏi lại người dùng nếu không chắc quy trình nào."
            ),
        )
    warning = ""
    if wfs[slug][1] != "active":
        warning = (
            f"LƯU Ý: quy trình '{wfs[slug][0]}' đang TẮT, nên việc này sẽ dừng "
            "chờ ngay khi tới lượt chạy. Bảo người dùng bật quy trình ở trang Cộng "
            "sự, rồi chạy lại việc ở trang Nhiệm vụ."
        )
    return f"wf:{slug}", warning, ""


def _recipient(args, vault_root):
    """(chat_id, auto_attached). When the model forgot chat_id, ask the running-turn ledger:
    exactly one chat asking on this brain is the person who queued the job. Unsure means it
    stays empty, as before, and the reply warns."""
    chat_id = _arg(args, "chat_id")
    if chat_id or luot_dang_chay is None:
        return chat_id, False
    try:
        chat_id = luot_dang_chay.doan_chat_id(vault_root)
    except Exception:
        return "", False
    return chat_id, bool(chat_id)


def _creator() -> str:
    # A dedicated chatbot's turn stamps the job with that bot ("bot:<id>"), so the Tasks page
    # shows it under the bot's assistant instead of Naota Core. The host sets the bot in
    # turn_context, never the model.
    try:
        import turn_context

        bot = str((turn_context.current() or {}).get("bot_id") or "").strip()
    except Exception:
        return "chat"
    return f"bot:{bot}" if bot else "chat"


def _acceptance(args) -> list:
    """Done-criteria handed in with the job: a list, or one criterion per line."""
    raw = (args or {}).get("acceptance")
    if isinstance(raw, str):
        raw = raw.splitlines()
    items = raw if isinstance(raw, list) else []
    cleaned = [str(x).strip()[:500] for x in items if str(x).strip()]
    return cleaned[: getattr(tasks_mod, "MAX_FIXED_ACCEPTANCE", 20)]


def _duplicate_of(f, tid, tieu_de) -> str:
    # The store HANDS BACK the old job when the title matches a live one (stuck or waiting for
    # review included) rather than creating a new one. The old tool still said "Đã giao việc"
    # with the old id and the owner waited for a job that never ran. Say it plainly so they
    # rename it or deal with the old job.
    try:
        old = f.store.get_task(tid) or {}
    except Exception:
        old = {}
    if not old or (time.time() - float(old.get("created_at") or time.time())) <= 5:
        return ""
    return (
        f"CHƯA TẠO việc mới: đã có việc trùng tên \"{tieu_de}\" (mã {tid}) đang ở trạng thái "
        f"{old.get('status')}. Hãy nói rõ với người dùng, rồi hoặc đặt tên việc khác đi, "
        "hoặc xử lý việc cũ ở trang Nhiệm vụ (chạy lại / huỷ) trước khi giao lại."
    )


def _them(args, ctx) -> str:
    if not ctx.vault_root:
        return (
            "ERROR: chưa biết đang làm việc trên brain nào nên không giao việc được. "
            "Giao ở trang Nhiệm vụ trên dashboard, ở đó brain đã xác định rõ."
        )
    tieu_de = _arg(args, "title")
    if not tieu_de:
        return "ERROR: thiếu title - việc phải có tên thì người dùng mới theo dõi được."

    mode = str((args or {}).get("mode") or _MODE_MAC_DINH).strip().lower()
    if mode not in _MODE_CHO_PHEP:
        # An unknown level (a typo, or a made-up name) is clamped to the default instead of
        # leaving enqueue to deal with it.
        mode = _MODE_MAC_DINH

    f, loi = _feature()
    if loi:
        return loi

    wfs = _workflows(f, ctx.vault_root)
    asked_route = str((args or {}).get("route") or "auto").strip() or "auto"
    intent = str((args or {}).get("intent") or "")
    route, canh_bao_route, refused = _check_route(asked_route, wfs, tieu_de, intent)
    if refused:
        return refused

    chat_id, tu_gan = _recipient(args, ctx.vault_root)
    deps = [d.strip() for d in str((args or {}).get("deps") or "").split(",") if d.strip()]
    nguoi_tao = _creator()
    acceptance = _acceptance(args)
    extra = {"acceptance": acceptance} if acceptance else {}
    try:
        tid = f.enqueue(
            ctx.vault_root,
            tieu_de,
            intent.strip() or tieu_de,
            route,
            2,
            deps,
            False,
            nguoi_tao,
            chat_id,
            "auto",
            mode,
            "",
            **extra,
        )
    except Exception as e:
        return f"ERROR: không giao được việc ({type(e).__name__}: {e})."

    duplicate = _duplicate_of(f, tid, tieu_de)
    if duplicate:
        return duplicate

    ra = [f"Đã giao việc: {tieu_de}", f"Mã việc: {tid}", f"Mức quyền: {mode} ({_MODE_LABEL[mode]})"]
    if route != "auto":
        shown = wfs.get(route[3:], (route[3:], ""))[0]
        ra.append(f"Chạy quy trình: {route} ({shown}), từng bước do đúng agent của quy trình làm.")
    if canh_bao_route:
        ra.append(canh_bao_route)
    if deps:
        ra.append("Chờ xong: " + ", ".join(deps))
    if acceptance:
        ra.append(f"Fixed done-criteria: {len(acceptance)} (the intent is kept as written).")
    if tu_gan:
        ra.append(f"Người nhận kết quả: tự gắn khung chat đang hỏi ({chat_id}).")
    if not chat_id:
        # Not swallowed: this is the number one reason for "I queued it and saw nothing".
        ra.append(
            "CẢNH BÁO: chưa gắn người nhận (chat_id), nên kết quả sẽ về ID Telegram đầu "
            "tiên trong whitelist - máy chưa đấu Telegram thì mất hút. Lần sau hãy truyền "
            "chat_id lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
        )

    # The number two reason, and the QUIETEST one: orchestration is OFF by default on every new
    # brain, so "queued" and "running" are two very different things. The old tool always ended
    # with "Việc chạy nền. Kết quả tự về", a false promise the model had no way to spot, which
    # it then relayed word for word.
    muc = "off"
    try:
        muc = f.board_view(ctx.vault_root).get("orchestration") or "off"
    except Exception:
        pass
    if _dieu_phoi_chay(muc):
        ra.append("Việc chạy nền. Kết quả tự về, tiến độ xem ở trang Nhiệm vụ.")
    else:
        ra.append(_CANH_BAO_DIEU_PHOI.format(muc=muc))
    return "\n".join(ra)


def _job_line(label, t) -> str:
    line = f"[{label}] {t.get('id', '')} · {t.get('title', '')}"
    question = _cau_hoi(t)
    if question:
        line += f" · CHỜ TRẢ LỜI: {question[:200]}"
    pick = _acceptance_reason(t)
    if pick is not None:
        line += f" · MÁY TỰ KIỂM CHƯA QUA, CHỜ CHỌN (op=accept hoặc op=fix): {pick[:200]}"
    return line


def _liet_ke(args, ctx) -> str:
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không xem được danh sách việc."
    f, loi = _feature()
    if loi:
        return loi
    try:
        view = f.board_view(ctx.vault_root)
    except Exception as e:
        return f"ERROR: không đọc được bảng việc ({type(e).__name__}: {e})."

    columns = view.get("columns") or {}
    lines, hidden = [], 0
    for key, label in _COT:
        for t in columns.get(key) or []:
            if len(lines) >= _LIST_MAX:
                hidden += 1
            else:
                lines.append(_job_line(label, t))
    if not lines:
        return "Chưa có việc nào trong hàng đợi."
    if hidden:
        lines.append(f"…(+{hidden} việc nữa, xem đủ ở trang Nhiệm vụ)")

    # With orchestration OFF jobs sit forever without one error line. Say it here, since this is
    # where the model looks when the owner asks "how far along is it".
    #
    # `board_mode` returns the STRING "off"/"manual"/"auto", not a bool, so a plain falsy test
    # was wrong: "off" is a non-empty string, always truthy, and this warning never printed once
    # after it was written. The correct gate compares with "auto": only that level has a
    # dispatcher taking jobs off the queue (see `tasks.TaskRunner._dispatch`).
    if not _dieu_phoi_chay(view.get("orchestration")):
        lines.append(_off_warning(view.get("orchestration")))
    return "\n".join(lines)


def _cau_hoi(t: dict) -> str:
    """The question a job is waiting on the owner for, "" when none (same rule as tasks)."""
    return tasks_mod.TasksFeature._cau_hoi_dang_cho(t)


def _blocked(f, vault_root) -> list:
    try:
        columns = f.board_view(vault_root).get("columns") or {}
    except Exception:
        return []
    return columns.get("blocked") or []


def _dang_cho(f, vault_root) -> list:
    """This brain's jobs stopped and waiting for the owner's answer."""
    return [t for t in _blocked(f, vault_root) if _cau_hoi(t)]


def _acceptance_reason(t: dict):
    """The checker's reason for a job waiting on the owner's accept/fix pick, None otherwise."""
    waiting = str(t.get("status") or "") == "blocked"
    failed = str(t.get("block_kind") or "") == "acceptance_failed"
    if not (waiting and failed):
        return None
    return str(t.get("block_reason") or "").strip()


def _acceptance_waiting(f, vault_root) -> list:
    """This brain's jobs whose result failed the acceptance check and wait for accept or fix."""
    return [t for t in _blocked(f, vault_root) if _acceptance_reason(t) is not None]


def _pick_waiting(args, waiting, none_text, many_head, describe):
    """(job id, reply). The reply is set when no single job can be chosen."""
    tid = _arg(args, "id")
    if tid:
        return tid, ""
    if len(waiting) == 1:
        return str(waiting[0].get("id") or ""), ""
    if not waiting:
        return "", none_text
    listed = "\n".join(f"- {t.get('id')} · {t.get('title')}: {describe(t)[:160]}" for t in waiting)
    return "", "ERROR: có " + str(len(waiting)) + many_head + listed


def _ids(jobs) -> set:
    return {str(t.get("id") or "") for t in jobs}


async def _resolve_acceptance(args, ctx, decision: str) -> str:
    """op=accept / op=fix: the owner's pick, said in chat, for a job the acceptance check failed."""
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không chọn được cho việc."
    f, loi = _feature()
    if loi:
        return loi
    waiting = _acceptance_waiting(f, ctx.vault_root)
    tid, reply = _pick_waiting(
        args,
        waiting,
        "Không có việc nào của brain này đang chờ chọn chấp nhận hay sửa lại.",
        " việc đang chờ chọn, chưa biết người dùng nói việc "
        "nào. Hỏi lại người dùng rồi gọi lại với id:\n",
        _acceptance_reason,
    )
    if reply:
        return reply
    if tid not in _ids(waiting):
        return (
            f"ERROR: việc {tid} không thuộc brain này hoặc không còn chờ chọn. "
            "Gọi op=list để xem việc nào MÁY TỰ KIỂM CHƯA QUA."
        )
    note = _arg(args, "note") if decision == "fix" else ""
    kq = await f.resolve_acceptance(tid, decision, note=note)
    if not kq.get("ok"):
        return f"ERROR: {kq.get('error') or 'không ghi được lựa chọn'}."
    if decision == "accept":
        tail = "đã xong." if kq.get("status") == "done" else "xong, đang chờ duyệt như cũ."
        return f"Đã chấp nhận kết quả của việc {tid}: việc được đánh dấu " + tail
    with_note = ", kèm lời dặn thêm của người dùng" if note else ""
    lines = [
        f"Đã trả việc {tid} về cho người làm sửa đúng chỗ máy chấm chưa đạt"
        + with_note
        + "; kết quả tự về khung chat này."
    ]
    if not _dieu_phoi_chay(kq.get("orchestration")):
        lines.append(_off_warning(kq.get("orchestration")))
    return "\n".join(lines)


async def _cancel(args, ctx) -> str:
    """op=cancel: cancel one job of this brain the way the Tasks page does."""
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không huỷ được việc."
    tid = _arg(args, "id")
    if not tid:
        return (
            "ERROR: thiếu id. Huỷ không hoàn tác được nên không đoán: gọi op=list để lấy mã việc, "
            "chưa chắc việc nào thì hỏi lại người dùng."
        )
    f, loi = _feature()
    if loi:
        return loi
    why = str((args or {}).get("reason") or "")
    kq = await f.cancel(tid, brain=ctx.vault_root, reason=why, by="chat")
    if kq.get("ok"):
        if kq.get("stopped"):
            return f"Đã dừng và huỷ việc {tid} đang chạy. Phần việc đã làm dở không được làm tiếp."
        return f"Đã huỷ việc {tid}: việc rời hàng đợi và sẽ không chạy."
    code = kq.get("code")
    if code == "not_found":
        return f"ERROR: không có việc {tid} trong brain này. Gọi op=list để xem đúng mã việc."
    if code == "finished":
        return (
            f"ERROR: việc {tid} đã kết thúc (trạng thái {kq.get('status')}), không còn gì để huỷ."
        )
    return f"ERROR: {kq.get('error') or 'không huỷ được việc'}."


async def _tra_loi(args, ctx) -> str:
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không chuyển câu trả lời được."
    tra_loi = _arg(args, "answer")
    if not tra_loi:
        return "ERROR: thiếu answer - chép nguyên văn câu trả lời của người dùng vào đây."
    f, loi = _feature()
    if loi:
        return loi
    waiting = _dang_cho(f, ctx.vault_root)
    tid, reply = _pick_waiting(
        args,
        waiting,
        "Không có việc nào của brain này đang chờ câu trả lời.",
        " việc đang chờ trả lời, chưa biết câu này cho việc "
        "nào. Hỏi lại người dùng rồi gọi lại với id:\n",
        _cau_hoi,
    )
    if reply:
        return reply
    if tid not in _ids(waiting):
        return (
            f"ERROR: việc {tid} không thuộc brain này hoặc không còn chờ câu trả lời. "
            "Gọi op=list để xem việc nào đang CHỜ TRẢ LỜI."
        )
    kq = await f.answer(tid, tra_loi, by="chat")
    if not kq.get("ok"):
        return f"ERROR: {kq.get('error') or 'không chuyển được câu trả lời'}."
    lines = [
        f"Đã chuyển câu trả lời cho việc {tid}. Việc quay lại hàng đợi và chạy tiếp với câu trả "
        "lời đó; kết quả tự về khung chat này."
    ]
    if not _dieu_phoi_chay(kq.get("orchestration")):
        lines.append(_off_warning(kq.get("orchestration")))
    return "\n".join(lines)


_ABOUT = (
    "Đưa một việc nền vào hàng đợi Kanban, hoặc xem các việc đang chạy tới đâu. "
    "CHỈ op=add khi NGƯỜI DÙNG bảo làm một việc cụ thể mà lượt này không làm xong được. "
    "KHÔNG giao việc cho kế hoạch hay 'bước tiếp theo' do chính bạn vừa nghĩ ra mà người dùng "
    "chưa đồng ý (ví dụ 'áp dụng kế hoạch vừa trình bày', 'cập nhật timeline', 'theo dõi rồi "
    "nhắc lại'): việc nào cũng bắn thông báo về chuông và về khung chat khi xong hoặc kẹt. "
    "op=add: cần title; nên kèm chat_id (lấy ở khối KÊNH HỘI THOẠI HIỆN TẠI) để kết quả về đúng "
    "người, và intent khi cần tả kỹ hơn tiêu đề. mode=full (mặc định: toàn quyền, tự thao tác "
    "ra ngoài như lúc chat), auto (chỉ ghi file nháp trong brain) hoặc suggest (chỉ đọc và đề "
    "xuất); chỉ hạ mức khi người dùng muốn. deps='id1,id2' để việc này chờ các việc kia xong. "
    "route: 'auto' (mặc định, một worker chung làm) hoặc 'wf:<slug>' để chạy ĐÚNG một quy trình "
    "có thật, mỗi bước do agent của quy trình làm; muốn chạy quy trình thì PHẢI đặt route, chép "
    "tên quy trình vào intent không làm nó chạy. "
    "op=list: liệt kê việc theo cột; việc đang dừng để hỏi có ghi CHỜ TRẢ LỜI. "
    "op=answer: người dùng trả lời câu hỏi của một việc nền đang chờ -> truyền id và answer "
    "(chép nguyên văn); việc chạy tiếp với câu trả lời đó. "
    "op=accept / op=fix: việc MÁY TỰ KIỂM CHƯA QUA đang chờ người dùng chọn -> họ bảo cứ dùng kết "
    "quả đó thì accept, bảo làm lại cho đạt thì fix; truyền id, và note nếu họ dặn thêm cách sửa. "
    "op=cancel: CHỈ khi người dùng bảo huỷ một việc cụ thể -> truyền id (lấy từ op=list), reason "
    "nếu họ nói lý do; việc đang chạy dừng ngay, không hoàn tác được. "
    "Chuyển cột và duyệt việc chờ phê duyệt thì làm ở trang Nhiệm vụ, tool này không làm. "
    "acceptance (op=add): fixed done-criteria, one per item; the intent is then kept word for word "
    "and checked against exactly these. A job whose answer opens or ends with [SILENT] finishes "
    "quietly."
)


def _params() -> dict:
    def text(description):
        return {"type": "string", "description": description}

    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": ["add", "list", "answer", "accept", "fix", "cancel"]},
            "id": text("Mã việc (op=answer, accept, fix, cancel)"),
            "note": text("Lời dặn thêm của người dùng cho lần sửa (op=fix)"),
            "reason": text("Lý do huỷ, nếu người dùng có nói (op=cancel)"),
            "answer": text("Câu trả lời nguyên văn của người dùng (op=answer)"),
            "title": text("Tên việc, ngắn gọn (op=add)"),
            "intent": text("Mô tả kỹ hơn khi tiêu đề chưa đủ"),
            "mode": {"type": "string", "enum": list(_MODE_CHO_PHEP)},
            "chat_id": text("Người nhận kết quả, ví dụ web:<mã phiên>"),
            "deps": text("Mã các việc phải xong trước, ngăn bằng dấu phẩy"),
            "route": text("auto, hoặc wf:<slug> để chạy một quy trình có thật"),
            "acceptance": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Fixed done-criteria (op=add), for jobs handed out the same way "
                "each time",
            },
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_task",
        _ABOUT,
        _chay,
        schema=_params(),
        min_mode="safe",
        emoji="🗂",
    )


async def _chay(args, ctx) -> str:
    op = _arg(args, "op").lower()
    if op == "add":
        return _them(args, ctx)
    if op == "list":
        return _liet_ke(args, ctx)
    if op == "answer":
        return await _tra_loi(args, ctx)
    if op in ("accept", "fix"):
        return await _resolve_acceptance(args, ctx, op)
    if op == "cancel":
        return await _cancel(args, ctx)
    return (
        "ERROR: op phải là 'add' (giao việc), 'list' (xem việc đang có), 'answer' "
        "(chuyển câu trả lời cho việc đang chờ), 'accept' hoặc 'fix' (chọn cho việc máy tự kiểm "
        "chưa qua), 'cancel' (huỷ một việc)."
    )
