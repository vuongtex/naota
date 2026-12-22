"""naota_task: giao việc nền vào hàng chờ Kanban và theo dõi nó, dùng được trên MỌI engine.

Vì sao phải có
==============
CLAUDE.md và docs/10-models-va-engine.md hứa mọi bộ não có chung một bộ đồ nghề, kể cả giao việc
Kanban; khác nhau chỉ ở lệnh shell. Trước bản này lời hứa đó sai: muốn xếp việc phải gọi
POST /kanban/task bằng curl, nên chỉ Claude Code và Codex làm được, năm engine API thì không. Tệ
hơn, CLAUDE.md lại dặn "đừng bao giờ nói không giao việc được", nên engine API vui vẻ nhận việc
rồi chẳng có gì chạy, chủ ngồi chờ một việc không tồn tại. Cách sửa được chọn là nâng mã lên cho
khớp tài liệu, vì đổi bộ não mà mất tính năng giao việc là hỏng đúng chỗ đau nhất.

Gọi thẳng trong tiến trình, không qua HTTP
==========================================
naota-schedule gọi được /reminders vì đường đó cố ý miễn đăng nhập cho localhost. /kanban/task
thì không, và mở miễn cho nó là để mọi tiến trình trên máy chủ xếp việc cho Naota không cần
quyền. Plugin vốn đã chạy trong tiến trình server, nên tasks.current() đưa thẳng hàng chờ thật mà
không mở thêm cửa nào.

Mức quyền và hai luật giữ lại
=============================
Mặc định full: việc được làm thao tác thật ra ngoài (tạo đơn, trả tiền, chạy quảng cáo, nhắn
khách) như khi chủ đang chat. Luật cũ cấm giao những việc đó cho tự động đã bỏ; muốn nhẹ hơn thì
truyền mode="auto" (ghi nháp) hoặc "suggest" (chỉ đọc). Hai luật còn giữ vì chúng nói về chạy
ĐÚNG brain và báo ĐÚNG người, không phải chuyện quyền:
* vault_root rỗng thì báo lỗi rõ, không bao giờ lặng lẽ dùng Brain Default (việc chạy trên dữ
  liệu của người khác).
* chat_id rỗng thì câu trả lời mang CẢNH BÁO: kết quả sẽ về ID Telegram đầu whitelist, chưa nối
  Telegram là mất hẳn. Model phải lấy id phiên ở khối "KÊNH HỘI THOẠI HIỆN TẠI".

Các op
======
* add: xếp việc. route là 'auto' hoặc 'wf:<slug>' của một quy trình CÓ THẬT; slug sai bị từ chối.
  Trước đây không có tham số này nên chat không chạy nổi một quy trình: việc đi route auto, tên
  quy trình chỉ nằm trong mô tả, sáu agent của quy trình không ai được gọi. Giờ route auto mà
  lời việc nêu đúng một quy trình thì trả cảnh báo để model giao lại cho đúng.
* list: các việc theo cột, việc đang chờ hỏi hay chờ chọn được đánh dấu.
* answer: việc nền dừng lại hỏi ([[NEEDS_INPUT]]) gửi câu hỏi tới chat của người giao. Họ trả lời
  ngay ở đó, model chuyển nguyên văn vào đây, việc chạy tiếp.
* accept / fix: việc xong mà máy tự kiểm vẫn trượt sau một lần tự sửa thì dừng ở
  acceptance_failed. Không có câu hỏi, chỉ hai lựa chọn: lấy kết quả, hoặc trả về làm lại (fix
  nhận thêm note, lời dặn ghi vào nhật ký hỏi đáp cho lần chạy sau đọc).
* cancel: huỷ qua TasksFeature.cancel, cùng đường nút trên trang Nhiệm vụ (dừng worker, ghi nhật
  ký kèm lý do). Luôn cần id: huỷ không hoàn tác được nên không bao giờ đoán.

Với answer, accept, fix: thiếu id mà brain có đúng MỘT việc đang chờ thì dùng việc đó; nhiều việc
thì trả danh sách để model hỏi lại, không đoán. Chuyển cột và duyệt việc chờ phê duyệt vẫn làm ở
trang Nhiệm vụ vì cần nhìn cả bảng; mô tả tool nói thẳng điều đó.
"""

from __future__ import annotations

import time
from pathlib import Path

import tasks as tasks_mod
import workflow_graph

try:
    from skill_router import read_frontmatter_only
except Exception:  # chạy lẻ ngoài server
    read_frontmatter_only = None

try:
    import luot_dang_chay
except Exception:  # test lẻ không có sổ lượt: không đoán người nhận
    luot_dang_chay = None


# Kết quả tool đi thẳng vào lượt chat (engine API còn cắt ở 8000 ký tự), nên chỉ kể tối đa chừng
# này việc; kể 200 việc là đẩy mất phần chủ đang hỏi.
_LIST_MAX = 40

# Cột đáng kể, theo thứ tự chủ quan tâm: đang chạy trước, đã xong sau cùng.
_COT = (
    ("running", "đang chạy"),
    ("review", "chờ duyệt"),
    ("blocked", "kẹt"),
    ("ready", "sẵn sàng"),
    ("todo", "chờ tới lượt"),
    ("triage", "mới nhận"),
    ("done", "xong"),
)

_MODE_CHO_PHEP = ("suggest", "auto", "full")
_MODE_MAC_DINH = "full"
_MODE_LABEL = {
    "suggest": "chỉ đọc và đề xuất",
    "auto": "được ghi file nháp trong brain",
    "full": "toàn quyền, tự thao tác ra ngoài",
}

# Chỉ mức điều phối "auto" có bộ phân việc lấy việc ra khỏi hàng chờ (tasks.TaskRunner._dispatch).
# "off" (mặc định của mọi brain mới) và "manual" để việc nằm yên mãi.
_CANH_BAO_DIEU_PHOI = (
    'LƯU Ý QUAN TRỌNG: điều phối việc nền của brain này đang ở mức "{muc}" nên việc chỉ nằm '
    "xếp hàng, KHÔNG tự chạy và sẽ không có kết quả nào tự về. Phải nói thẳng điều này với "
    'người dùng và bảo họ bật "AI tự vận hành" ở trang Nhiệm vụ, đừng hứa là việc đang chạy.'
)

_NO_QUEUE = (
    "ERROR: hàng đợi việc chưa sẵn sàng (máy chủ đang khởi động?). "
    "Thử lại sau vài giây, hoặc giao việc ở trang Nhiệm vụ trên dashboard."
)


# ================================================================================ tiện ích chung
def _arg(args, key) -> str:
    return str((args or {}).get(key) or "").strip()


def _no_brain(what: str) -> str:
    return f"ERROR: chưa biết đang làm việc trên brain nào nên {what}"


def _dieu_phoi_chay(muc) -> bool:
    """Chỉ mức "auto" là có người lấy việc ra chạy. board_mode trả CHUỖI ("off" cũng truthy), nên
    phải so đúng chữ, không thử truthy."""
    return str(muc or "").strip().lower() == "auto"


def _off_warning(level) -> str:
    return _CANH_BAO_DIEU_PHOI.format(muc=str(level or "off"))


def _feature():
    """(TasksFeature đang chạy, lỗi). Tra lúc gọi để test thay được."""
    f = tasks_mod.current()
    if f is None:
        return None, _NO_QUEUE
    return f, ""


# ===================================================================================== quy trình
def _workflows(f, vault_root) -> dict:
    """{slug: (tên, trạng thái)} các quy trình của brain; đọc không được thì rỗng."""
    try:
        folder = Path(f.deps.workflows_dir(vault_root))
        files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    except OSError:
        files = []
    except Exception:
        return {}
    out = {}
    for fp in files:
        meta = {}
        if read_frontmatter_only is not None:
            try:
                meta = read_frontmatter_only(fp)[0] or {}
            except Exception:
                meta = {}
        out[fp.stem] = (str(meta.get("name") or fp.stem), workflow_graph.workflow_status(meta))
    return out


def _gon(text) -> str:
    """Chữ thường, mọi khoảng trắng gộp về một dấu cách."""
    return " ".join(str(text or "").lower().split())


def _workflow_nhac_toi(wfs: dict, title: str, intent: str) -> list:
    """Slug các quy trình mà lời việc nhắc tới, theo slug hay tên hiển thị (ít nhất 6 ký tự)."""
    haystack = _gon(f"{title} {intent}")
    hits = []
    for slug, (shown, _state) in wfs.items():
        name = _gon(shown)
        if (len(slug) >= 6 and slug.lower() in haystack) or (len(name) >= 6 and name in haystack):
            hits.append(slug)
    return hits


def _known_workflows(wfs) -> str:
    return ", ".join(sorted(wfs)) or "(chưa có quy trình nào)"


def _check_route(route, wfs, title, intent):
    """(route dùng thật, cảnh báo, lỗi). Lỗi rỗng nghĩa là được giao."""
    if route == "auto":
        named = _workflow_nhac_toi(wfs, title, intent)
        if not named:
            return route, "", ""
        listed = ", ".join("wf:" + s for s in named)
        return route, (
            f"CẢNH BÁO: việc này nhắc tới quy trình {listed} nhưng được giao với route auto, nên "
            "MỘT worker chung sẽ làm hết thay vì chạy đúng các agent của quy trình. Nếu người "
            "dùng muốn chạy quy trình đó thì giao lại với route=wf:<slug> (đặt tên việc khác đi, "
            "vì tên trùng sẽ bị từ chối)."
        ), ""
    slug = route[3:].strip() if route.startswith("wf:") else ""
    have = _known_workflows(wfs)
    if not slug:
        return route, "", (
            "ERROR: route chỉ nhận 'auto' hoặc 'wf:<slug>' của một quy trình có thật. "
            f"Quy trình đang có: {have}."
        )
    if slug not in wfs:
        return route, "", (
            f"ERROR: không có quy trình '{slug}' trong brain này nên chưa giao việc. Quy trình "
            f"đang có: {have}. Hỏi lại người dùng nếu không chắc quy trình nào."
        )
    shown, state = wfs[slug]
    warning = "" if state == "active" else (
        f"LƯU Ý: quy trình '{shown}' đang TẮT, nên việc này sẽ dừng chờ ngay khi tới lượt chạy. "
        "Bảo người dùng bật quy trình ở trang Cộng sự, rồi chạy lại việc ở trang Nhiệm vụ."
    )
    return f"wf:{slug}", warning, ""


# =================================================================================== op=add
def _recipient(args, vault_root):
    """(chat_id, tool tự gắn hay không). Model quên chat_id thì hỏi sổ lượt đang chạy: brain có
    đúng một khung chat đang hỏi thì đó là người giao việc. Không chắc thì để trống và cảnh báo."""
    given = _arg(args, "chat_id")
    if given or luot_dang_chay is None:
        return given, False
    try:
        guessed = luot_dang_chay.doan_chat_id(vault_root)
    except Exception:
        return "", False
    return guessed, bool(guessed)


def _creator() -> str:
    """"bot:<id>" khi lượt thuộc một chatbot riêng (host gắn trong turn_context, model không đặt
    được), để trang Nhiệm vụ xếp việc dưới trợ lý của bot thay vì Naota Core; còn lại "chat"."""
    try:
        import turn_context

        bot = str((turn_context.current() or {}).get("bot_id") or "").strip()
    except Exception:
        return "chat"
    return "bot:" + bot if bot else "chat"


def _acceptance(args) -> list:
    """Tiêu chí xong giao kèm việc: một danh sách, hoặc chuỗi mỗi dòng một tiêu chí."""
    given = (args or {}).get("acceptance")
    rows = given.splitlines() if isinstance(given, str) else given
    if not isinstance(rows, list):
        return []
    limit = getattr(tasks_mod, "MAX_FIXED_ACCEPTANCE", 20)
    return [str(r).strip()[:500] for r in rows if str(r).strip()][:limit]


def _duplicate_of(f, tid, title) -> str:
    """Kho trả lại việc CŨ khi tên trùng một việc còn sống thay vì tạo mới. Tool cũ vẫn nói "Đã
    giao việc" với mã cũ và chủ chờ một việc chẳng bao giờ chạy; giờ nói thẳng."""
    try:
        old = f.store.get_task(tid) or {}
    except Exception:
        old = {}
    now = time.time()
    if not old or now - float(old.get("created_at") or now) <= 5:
        return ""
    return (
        f"CHƯA TẠO việc mới: đã có việc trùng tên \"{title}\" (mã {tid}) đang ở trạng thái "
        f"{old.get('status')}. Hãy nói rõ với người dùng, rồi hoặc đặt tên việc khác đi, "
        "hoặc xử lý việc cũ ở trang Nhiệm vụ (chạy lại / huỷ) trước khi giao lại."
    )


def _them(args, ctx) -> str:
    args = args or {}
    if not ctx.vault_root:
        return _no_brain(
            "không giao việc được. Giao ở trang Nhiệm vụ trên dashboard, ở đó brain đã xác định rõ."
        )
    title = _arg(args, "title")
    if not title:
        return "ERROR: thiếu title - việc phải có tên thì người dùng mới theo dõi được."
    # Mức lạ (gõ nhầm, tự bịa) thì kéo về mặc định ngay ở đây.
    mode = str(args.get("mode") or _MODE_MAC_DINH).strip().lower()
    mode = mode if mode in _MODE_CHO_PHEP else _MODE_MAC_DINH

    f, loi = _feature()
    if loi:
        return loi
    wfs = _workflows(f, ctx.vault_root)
    intent = str(args.get("intent") or "")
    route, canh_bao_route, refused = _check_route(
        str(args.get("route") or "auto").strip() or "auto", wfs, title, intent
    )
    if refused:
        return refused

    chat_id, tu_gan = _recipient(args, ctx.vault_root)
    deps = [d.strip() for d in str(args.get("deps") or "").split(",") if d.strip()]
    acceptance = _acceptance(args)
    extra = {"acceptance": acceptance} if acceptance else {}
    try:
        # Thứ tự tham số của TasksFeature.enqueue: brain, tên, ý định, route, ưu tiên, deps,
        # cần duyệt, người tạo, người nhận, engine, mức quyền, workspace.
        tid = f.enqueue(
            ctx.vault_root, title, intent.strip() or title, route, 2, deps, False,
            _creator(), chat_id, "auto", mode, "", **extra,
        )
    except Exception as e:
        return f"ERROR: không giao được việc ({type(e).__name__}: {e})."
    duplicate = _duplicate_of(f, tid, title)
    if duplicate:
        return duplicate

    ra = [f"Đã giao việc: {title}", f"Mã việc: {tid}", f"Mức quyền: {mode} ({_MODE_LABEL[mode]})"]
    if route != "auto":
        wf_slug = route[3:]
        wf_name = wfs.get(wf_slug, (wf_slug, ""))[0]
        ra.append(f"Chạy quy trình: {route} ({wf_name}), từng bước do đúng agent của quy trình làm.")
    ra += [canh_bao_route] if canh_bao_route else []
    ra += ["Chờ xong: " + ", ".join(deps)] if deps else []
    if acceptance:
        ra.append(f"Fixed done-criteria: {len(acceptance)} (the intent is kept as written).")
    if tu_gan:
        ra.append(f"Người nhận kết quả: tự gắn khung chat đang hỏi ({chat_id}).")
    if not chat_id:
        # Lý do số một của "giao rồi mà chẳng thấy gì", nên không nuốt.
        ra.append(
            "CẢNH BÁO: chưa gắn người nhận (chat_id), nên kết quả sẽ về ID Telegram đầu tiên "
            "trong whitelist - máy chưa đấu Telegram thì mất hút. Lần sau hãy truyền chat_id "
            "lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
        )

    # Lý do số hai, và kín nhất: brain mới để điều phối TẮT, nên "đã xếp" khác xa "đang chạy".
    # Tool cũ luôn kết bằng "Việc chạy nền. Kết quả tự về", lời hứa sai mà model chép nguyên văn.
    try:
        muc = f.board_view(ctx.vault_root).get("orchestration") or "off"
    except Exception:
        muc = "off"
    if _dieu_phoi_chay(muc):
        ra.append("Việc chạy nền. Kết quả tự về, tiến độ xem ở trang Nhiệm vụ.")
    else:
        ra.append(_CANH_BAO_DIEU_PHOI.format(muc=muc))
    return "\n".join(ra)


# ================================================================================== op=list
def _cau_hoi(t: dict) -> str:
    """Câu hỏi việc đang chờ chủ trả lời, rỗng khi không có (cùng luật với tasks)."""
    return tasks_mod.TasksFeature._cau_hoi_dang_cho(t)


def _acceptance_reason(t: dict):
    """Lý do máy chấm trượt của việc đang chờ chủ chọn accept/fix; None nếu không phải việc đó."""
    if str(t.get("status") or "") == "blocked" and t.get("block_kind") == "acceptance_failed":
        return str(t.get("block_reason") or "").strip()
    return None


def _job_line(label, t) -> str:
    line = f"[{label}] {t.get('id', '')} · {t.get('title', '')}"
    hoi = _cau_hoi(t)
    if hoi:
        line += f" · CHỜ TRẢ LỜI: {hoi[:200]}"
    why = _acceptance_reason(t)
    if why is not None:
        line += f" · MÁY TỰ KIỂM CHƯA QUA, CHỜ CHỌN (op=accept hoặc op=fix): {why[:200]}"
    return line


def _liet_ke(args, ctx) -> str:
    if not ctx.vault_root:
        return _no_brain("không xem được danh sách việc.")
    f, loi = _feature()
    if loi:
        return loi
    try:
        view = f.board_view(ctx.vault_root)
    except Exception as e:
        return f"ERROR: không đọc được bảng việc ({type(e).__name__}: {e})."

    columns = view.get("columns") or {}
    jobs = [(label, t) for key, label in _COT for t in (columns.get(key) or [])]
    if not jobs:
        return "Chưa có việc nào trong hàng đợi."
    lines = [_job_line(label, t) for label, t in jobs[:_LIST_MAX]]
    if len(jobs) > _LIST_MAX:
        lines.append(f"…(+{len(jobs) - _LIST_MAX} việc nữa, xem đủ ở trang Nhiệm vụ)")
    # Chủ hỏi "tới đâu rồi" là model nhìn vào đây, nên nói luôn khi điều phối đang tắt.
    level = view.get("orchestration")
    if not _dieu_phoi_chay(level):
        lines.append(_off_warning(level))
    return "\n".join(lines)


# ==================================================== việc đang chờ chủ: answer, accept, fix
def _blocked(f, vault_root) -> list:
    try:
        return (f.board_view(vault_root).get("columns") or {}).get("blocked") or []
    except Exception:
        return []


def _pick_waiting(args, waiting, none_text, many_head, describe):
    """(mã việc, câu trả lời). Câu trả lời có nội dung khi không chọn được đúng một việc."""
    tid = _arg(args, "id")
    if tid:
        return tid, ""
    if len(waiting) == 1:
        return str(waiting[0].get("id") or ""), ""
    if not waiting:
        return "", none_text
    rows = [f"- {t.get('id')} · {t.get('title')}: {describe(t)[:160]}" for t in waiting]
    return "", f"ERROR: có {len(waiting)}{many_head}" + "\n".join(rows)


def _belongs(tid, waiting) -> bool:
    return tid in {str(t.get("id") or "") for t in waiting}


def _then_warning(kq, first_line: str) -> str:
    """Câu báo sau answer/fix, kèm cảnh báo khi điều phối đang tắt (việc sẽ không chạy tiếp)."""
    level = kq.get("orchestration")
    return first_line if _dieu_phoi_chay(level) else first_line + "\n" + _off_warning(level)


async def _resolve_acceptance(args, ctx, decision: str) -> str:
    """op=accept / op=fix: lựa chọn của chủ, nói trong chat, cho việc máy tự kiểm chưa qua."""
    if not ctx.vault_root:
        return _no_brain("không chọn được cho việc.")
    f, loi = _feature()
    if loi:
        return loi
    waiting = [t for t in _blocked(f, ctx.vault_root) if _acceptance_reason(t) is not None]
    tid, reply = _pick_waiting(
        args,
        waiting,
        "Không có việc nào của brain này đang chờ chọn chấp nhận hay sửa lại.",
        " việc đang chờ chọn, chưa biết người dùng nói việc nào. Hỏi lại người dùng rồi gọi lại "
        "với id:\n",
        _acceptance_reason,
    )
    if reply:
        return reply
    if not _belongs(tid, waiting):
        return (
            f"ERROR: việc {tid} không thuộc brain này hoặc không còn chờ chọn. "
            "Gọi op=list để xem việc nào MÁY TỰ KIỂM CHƯA QUA."
        )
    note = _arg(args, "note") if decision == "fix" else ""
    kq = await f.resolve_acceptance(tid, decision, note=note)
    if not kq.get("ok"):
        return f"ERROR: {kq.get('error') or 'không ghi được lựa chọn'}."
    if decision == "accept":
        done = kq.get("status") == "done"
        tail = "đã xong." if done else "xong, đang chờ duyệt như cũ."
        return f"Đã chấp nhận kết quả của việc {tid}: việc được đánh dấu {tail}"
    with_note = ", kèm lời dặn thêm của người dùng" if note else ""
    return _then_warning(
        kq,
        f"Đã trả việc {tid} về cho người làm sửa đúng chỗ máy chấm chưa đạt{with_note}; kết quả "
        "tự về khung chat này.",
    )


async def _tra_loi(args, ctx) -> str:
    """op=answer: chuyển nguyên văn câu trả lời của chủ cho việc nền đang dừng chờ hỏi."""
    if not ctx.vault_root:
        return _no_brain("không chuyển câu trả lời được.")
    loi_dap = _arg(args, "answer")
    if not loi_dap:
        return "ERROR: thiếu answer - chép nguyên văn câu trả lời của người dùng vào đây."
    f, loi = _feature()
    if loi:
        return loi
    waiting = [t for t in _blocked(f, ctx.vault_root) if _cau_hoi(t)]
    tid, reply = _pick_waiting(
        args,
        waiting,
        "Không có việc nào của brain này đang chờ câu trả lời.",
        " việc đang chờ trả lời, chưa biết câu này cho việc nào. Hỏi lại người dùng rồi gọi lại "
        "với id:\n",
        _cau_hoi,
    )
    if reply:
        return reply
    if not _belongs(tid, waiting):
        return (
            f"ERROR: việc {tid} không thuộc brain này hoặc không còn chờ câu trả lời. "
            "Gọi op=list để xem việc nào đang CHỜ TRẢ LỜI."
        )
    kq = await f.answer(tid, loi_dap, by="chat")
    if not kq.get("ok"):
        return f"ERROR: {kq.get('error') or 'không chuyển được câu trả lời'}."
    return _then_warning(
        kq,
        f"Đã chuyển câu trả lời cho việc {tid}. Việc quay lại hàng đợi và chạy tiếp với câu trả "
        "lời đó; kết quả tự về khung chat này.",
    )


# ================================================================================ op=cancel
async def _cancel(args, ctx) -> str:
    """op=cancel: huỷ một việc của brain này, đúng như nút Huỷ trên trang Nhiệm vụ."""
    if not ctx.vault_root:
        return _no_brain("không huỷ được việc.")
    tid = _arg(args, "id")
    if not tid:
        return (
            "ERROR: thiếu id. Huỷ không hoàn tác được nên không đoán: gọi op=list để lấy mã việc, "
            "chưa chắc việc nào thì hỏi lại người dùng."
        )
    f, loi = _feature()
    if loi:
        return loi
    kq = await f.cancel(tid, brain=ctx.vault_root, reason=str((args or {}).get("reason") or ""), by="chat")
    if kq.get("ok"):
        if kq.get("stopped"):
            return f"Đã dừng và huỷ việc {tid} đang chạy. Phần việc đã làm dở không được làm tiếp."
        return f"Đã huỷ việc {tid}: việc rời hàng đợi và sẽ không chạy."
    reasons = {
        "not_found": f"ERROR: không có việc {tid} trong brain này. Gọi op=list để xem đúng mã việc.",
        "finished": (
            f"ERROR: việc {tid} đã kết thúc (trạng thái {kq.get('status')}), không còn gì để huỷ."
        ),
    }
    return reasons.get(kq.get("code")) or f"ERROR: {kq.get('error') or 'không huỷ được việc'}."


# ================================================================ mô tả cho model, đăng ký
_ABOUT = (
    "Đưa một việc nền vào hàng đợi Kanban, hoặc xem các việc đang chạy tới đâu. "
    "CHỈ op=add khi NGƯỜI DÙNG bảo làm một việc rõ ràng mà trong lượt này không xong kịp. "
    "KHÔNG giao việc cho kế hoạch hay 'bước tiếp theo' do chính bạn vừa nghĩ ra mà người dùng "
    "chưa đồng ý (ví dụ 'áp dụng kế hoạch vừa trình bày', 'cập nhật timeline', 'theo dõi rồi "
    "nhắc lại'): việc nào cũng bắn thông báo về chuông và về khung chat khi xong hoặc kẹt. "
    "op=add: cần title; nên kèm chat_id (lấy ở khối KÊNH HỘI THOẠI HIỆN TẠI) để kết quả về đúng "
    "người, và intent khi cần tả kỹ hơn tiêu đề. mode=full (mặc định: toàn quyền, tự thao tác "
    "ra ngoài như lúc chat), auto (chỉ ghi file nháp trong brain) hoặc suggest (chỉ đọc và đề "
    "xuất); chỉ hạ mức khi người dùng muốn. deps='id1,id2' để việc này chờ các việc kia xong. "
    "route: 'auto' (mặc định: một worker chung lo hết) hoặc 'wf:<slug>' để chạy ĐÚNG một quy "
    "trình có thật, mỗi bước do agent của quy trình làm; muốn chạy quy trình thì PHẢI đặt route, "
    "chép tên quy trình vào intent không làm nó chạy. "
    "op=list: liệt kê việc theo cột; việc đang dừng để hỏi có ghi CHỜ TRẢ LỜI. "
    "op=answer: khi người dùng đáp câu hỏi của một việc nền đang chờ -> truyền id và answer "
    "(chép đúng nguyên văn), việc sẽ chạy tiếp với câu đáp đó. "
    "op=accept / op=fix: việc MÁY TỰ KIỂM CHƯA QUA đang chờ người dùng chọn -> họ bảo cứ dùng kết "
    "quả đó thì accept, bảo làm lại cho đạt thì fix; truyền id, và note nếu họ dặn thêm cách sửa. "
    "op=cancel: CHỈ khi người dùng bảo huỷ một việc cụ thể -> truyền id (lấy từ op=list), reason "
    "nếu họ nói lý do; việc đang chạy dừng ngay, không hoàn tác được. "
    "Chuyển cột và duyệt việc chờ phê duyệt thì làm ở trang Nhiệm vụ, tool này không làm. "
    "acceptance (op=add): fixed done-criteria, one item each; with it the intent stays word for "
    "word and is checked against exactly these. A job whose answer opens or ends with [SILENT] "
    "finishes quietly."
)

_OPS = ("add", "list", "answer", "accept", "fix", "cancel")


def _params() -> dict:
    def text(doc):
        return {"type": "string", "description": doc}

    props = {
        "op": {"type": "string", "enum": list(_OPS)},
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
            "description": "Fixed done-criteria (op=add), for jobs handed out the same way each time",
        },
    }
    return {"type": "object", "properties": props, "required": ["op"]}


def register(ctx):
    ctx.register_tool("naota_task", _ABOUT, _chay, schema=_params(), min_mode="safe", emoji="🗂")


async def _chay(args, ctx) -> str:
    """Điểm vào của tool: chuyển sang đúng việc theo op. add và list chạy đồng bộ."""
    op = _arg(args, "op").lower()
    if op == "add":
        return _them(args, ctx)
    if op == "list":
        return _liet_ke(args, ctx)
    waiting_ops = {
        "answer": lambda: _tra_loi(args, ctx),
        "accept": lambda: _resolve_acceptance(args, ctx, "accept"),
        "fix": lambda: _resolve_acceptance(args, ctx, "fix"),
        "cancel": lambda: _cancel(args, ctx),
    }
    job = waiting_ops.get(op)
    if job is not None:
        return await job()
    return (
        "ERROR: op phải là 'add' (giao việc), 'list' (xem việc đang có), 'answer' "
        "(chuyển câu trả lời cho việc đang chờ), 'accept' hoặc 'fix' (chọn cho việc máy tự kiểm "
        "chưa qua), 'cancel' (huỷ một việc)."
    )
