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
* chat_id rỗng thì câu trả lời nói rõ kết quả không về khung chat đang hỏi mà vào khung chat Naota
  Core của brain và chuông. Model nên lấy id phiên ở khối "KÊNH HỘI THOẠI HIỆN TẠI".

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

import tasks as tasks_mod
import workflow_graph

import time
from pathlib import Path


# Kết quả tool đi thẳng vào lượt chat (engine API còn cắt ở 8000 ký tự), nên chỉ kể tối đa chừng
# này việc; kể 200 việc là đẩy mất phần chủ đang hỏi.
_LIST_LIMIT = 40

# Cột đáng kể, theo thứ tự chủ quan tâm: đang chạy trước, đã xong sau cùng.
_COLUMN_ORDER = ("running", "review", "blocked", "ready", "todo", "triage", "done")
_COLUMN_LABEL = {
    "running": "đang chạy",
    "review": "chờ duyệt",
    "blocked": "kẹt",
    "ready": "sẵn sàng",
    "todo": "chờ tới lượt",
    "triage": "mới nhận",
    "done": "xong",
}

# Mức quyền của việc, từ nhẹ tới nặng (enum của schema đi theo thứ tự này).
_MODE_WORDS = {
    "suggest": "chỉ đọc và đề xuất",
    "auto": "được ghi file nháp trong brain",
    "full": "toàn quyền, tự thao tác ra ngoài",
}
_DEFAULT_MODE = "full"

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


def _lower(value) -> str:
    return str(value or "").strip().lower()


def _no_brain(what: str) -> str:
    return f"ERROR: chưa biết đang làm việc trên brain nào nên {what}"


def _crash(what: str, exc: BaseException) -> str:
    """Câu lỗi khi hàng đợi ném ngoại lệ: việc gì không làm được, kèm kiểu và lời của lỗi."""
    return f"ERROR: {what} ({type(exc).__name__}: {exc})."


def _refused(kq: dict, fallback: str) -> str:
    """Câu lỗi khi hàng đợi trả ok=false: lời của hàng đợi, không có thì câu dự phòng."""
    return f"ERROR: {kq.get('error') or fallback}."


def _dieu_phoi_chay(muc) -> bool:
    """Chỉ mức "auto" là có người lấy việc ra chạy. board_mode trả CHUỖI ("off" cũng truthy), nên
    phải so đúng chữ, không thử truthy."""
    return _lower(muc) == "auto"


def _off_warning(level) -> str:
    return _CANH_BAO_DIEU_PHOI.format(muc=str(level or "off"))


def _feature():
    """(TasksFeature đang chạy, lỗi). Tra lúc gọi để test thay được."""
    live = tasks_mod.current()
    return (live, "") if live is not None else (None, _NO_QUEUE)


def _open_queue(ctx, what: str, *problems: str):
    """(hàng đợi, lỗi) cho một op. Kiểm lần lượt: đã biết brain chưa, các lỗi tham số do op tự
    soạn (chuỗi rỗng là không lỗi), rồi tới hàng đợi. Lỗi đầu tiên gặp được trả về."""
    if not ctx.vault_root:
        return None, _no_brain(what)
    first = next((p for p in problems if p), "")
    if first:
        return None, first
    return _feature()


def _orchestration_level(queue, vault_root) -> str:
    """Mức điều phối của brain; đọc bảng hỏng thì coi như "off"."""
    try:
        view = queue.board_view(vault_root)
    except Exception:
        return "off"
    return view.get("orchestration") or "off"


# ===================================================================================== quy trình
def _frontmatter(fp: Path) -> dict:
    """Frontmatter của một file quy trình; chạy lẻ ngoài server hay đọc hỏng thì rỗng."""
    try:
        from skill_router import read_frontmatter_only
    except Exception:
        return {}
    try:
        return read_frontmatter_only(fp)[0] or {}
    except Exception:
        return {}


def _workflows(f, vault_root) -> dict:
    """{slug: (tên, trạng thái)} các quy trình của brain; đọc không được thì rỗng."""
    try:
        folder = Path(f.deps.workflows_dir(vault_root))
        files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    except Exception:  # thư mục lạ hay hỏng: coi như brain chưa có quy trình nào
        files = []
    found = {}
    for fp in files:
        meta = _frontmatter(fp)
        found[fp.stem] = (str(meta.get("name") or fp.stem), workflow_graph.workflow_status(meta))
    return found


def _gon(text) -> str:
    """Chữ thường, mọi khoảng trắng gộp về một dấu cách."""
    return " ".join(str(text or "").lower().split())


def _workflows_named_in(wfs: dict, title: str, intent: str) -> list:
    """Slug các quy trình mà lời việc nhắc tới, theo slug hay tên hiển thị (ít nhất 6 ký tự)."""
    haystack = _gon(f"{title} {intent}")

    def mentioned(slug: str, shown: str) -> bool:
        name = _gon(shown)
        return (len(slug) >= 6 and slug.lower() in haystack) or (len(name) >= 6 and name in haystack)

    return [slug for slug, (shown, _state) in wfs.items() if mentioned(slug, shown)]


def _known_workflows(wfs) -> str:
    return ", ".join(sorted(wfs)) or "(chưa có quy trình nào)"


def _check_route(route, wfs, title, intent):
    """(route dùng thật, cảnh báo, lỗi). Lỗi rỗng nghĩa là được giao."""
    if route == "auto":
        named = _workflows_named_in(wfs, title, intent)
        if not named:
            return route, "", ""
        listed = ", ".join("wf:" + s for s in named)
        return route, (
            f"CẢNH BÁO: việc này nhắc tới quy trình {listed} nhưng được giao với route auto, nên "
            "MỘT worker chung sẽ làm hết thay vì chạy đúng các agent của quy trình. Nếu người "
            "dùng muốn chạy quy trình đó thì giao lại với route=wf:<slug> (đặt tên việc khác đi, "
            "vì tên trùng sẽ bị từ chối)."
        ), ""
    kind, _sep, rest = route.partition(":")
    slug = rest.strip() if kind == "wf" else ""
    have = _known_workflows(wfs)
    if slug == "":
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
        "Bảo người dùng bật quy trình ở trang Trợ lý, rồi chạy lại việc ở trang Nhiệm vụ."
    )
    return f"wf:{slug}", warning, ""


# =================================================================================== op=add
def _recipient(args, vault_root):
    """(chat_id, tool tự gắn hay không). Model quên chat_id thì hỏi sổ lượt đang chạy: brain có
    đúng một khung chat đang hỏi thì đó là người giao việc. Không chắc thì để trống và cảnh báo."""
    given = _arg(args, "chat_id")
    if given:
        return given, False
    try:
        from luot_dang_chay import doan_chat_id
    except Exception:  # test lẻ không có sổ lượt: không đoán người nhận
        return "", False
    try:
        guessed = doan_chat_id(vault_root) or ""
    except Exception:
        guessed = ""
    return guessed, bool(guessed)


def _creator() -> str:
    """"bot:<id>" khi lượt thuộc một chatbot riêng (host gắn trong turn_context, model không đặt
    được), để trang Nhiệm vụ xếp việc dưới trợ lý của bot thay vì Naota Core; còn lại "chat"."""
    try:
        from turn_context import current

        bot = str((current() or {}).get("bot_id") or "").strip()
    except Exception:
        bot = ""
    return f"bot:{bot}" if bot else "chat"


def _acceptance(args) -> list:
    """Tiêu chí xong giao kèm việc: một danh sách, hoặc chuỗi mỗi dòng một tiêu chí."""
    given = (args or {}).get("acceptance")
    rows = given.splitlines() if isinstance(given, str) else given
    if not isinstance(rows, list):
        return []
    limit = getattr(tasks_mod, "MAX_FIXED_ACCEPTANCE", 20)
    return [str(r).strip()[:500] for r in rows if str(r).strip()][:limit]


def _duplicate_of(queue, tid, title) -> str:
    """Kho trả lại việc CŨ khi tên trùng một việc còn sống thay vì tạo mới. Tool cũ vẫn nói "Đã
    giao việc" với mã cũ và chủ chờ một việc chẳng bao giờ chạy; giờ nói thẳng."""
    try:
        old = queue.store.get_task(tid) or {}
    except Exception:
        old = {}
    now = time.time()
    fresh = not old or now - float(old.get("created_at") or now) <= 5
    if fresh:
        return ""
    return (
        f"CHƯA TẠO việc mới: đã có việc trùng tên \"{title}\" (mã {tid}) đang ở trạng thái "
        f"{old.get('status')}. Việc đó đang kẹt và người dùng muốn giao lại thì gọi lại op=add với "
        f"replaces={tid}. Không thì nói rõ với người dùng, rồi hoặc đặt tên việc khác đi, "
        "hoặc xử lý việc cũ ở trang Nhiệm vụ (chạy lại / huỷ) trước khi giao lại."
    )


def _them(args, ctx) -> str:
    args = args or {}
    title = _arg(args, "title")
    queue, loi = _open_queue(
        ctx,
        "không giao việc được. Giao ở trang Nhiệm vụ trên dashboard, ở đó brain đã xác định rõ.",
        "" if title else "ERROR: thiếu title - việc phải có tên thì người dùng mới theo dõi được.",
    )
    if loi:
        return loi
    # Mức lạ (gõ nhầm, tự bịa) thì kéo về mặc định ngay ở đây.
    mode = _lower(args.get("mode") or _DEFAULT_MODE)
    if mode not in _MODE_WORDS:
        mode = _DEFAULT_MODE

    wfs = _workflows(queue, ctx.vault_root)
    intent = str(args.get("intent") or "")
    asked_route = str(args.get("route") or "auto").strip() or "auto"
    route, canh_bao_route, refused = _check_route(asked_route, wfs, title, intent)
    if refused:
        return refused

    chat_id, tu_gan = _recipient(args, ctx.vault_root)
    deps = [d.strip() for d in str(args.get("deps") or "").split(",") if d.strip()]
    acceptance = _acceptance(args)
    extra = {"acceptance": acceptance} if acceptance else {}
    old_id = _arg(args, "replaces")
    if old_id:
        old = queue.store.get_task(old_id) or {}
        if old.get("status") not in ("blocked", "cancelled"):
            return (f"ERROR: việc {old_id} không kẹt nên không thay được, chưa giao gì. "
                    "Gọi op=list để xem đúng mã việc.")
        extra["replaces"] = old_id
    try:
        # Thứ tự tham số của TasksFeature.enqueue: brain, tên, ý định, route, ưu tiên, deps,
        # cần duyệt, người tạo, người nhận, engine, mức quyền, workspace.
        job_id = queue.enqueue(
            ctx.vault_root, title, intent.strip() or title, route, 2, deps, False,
            _creator(), chat_id, "auto", mode, "", **extra,
        )
    except Exception as e:
        return _crash("không giao được việc", e)
    duplicate = _duplicate_of(queue, job_id, title)
    if duplicate:
        return duplicate

    ra = [f"Đã giao việc: {title}", f"Mã việc: {job_id}", f"Mức quyền: {mode} ({_MODE_WORDS[mode]})"]
    if route.startswith("wf:"):
        wf_slug = route[3:]
        wf_name = wfs.get(wf_slug, (wf_slug, ""))[0]
        ra.append(f"Chạy quy trình: {route} ({wf_name}), từng bước do đúng agent của quy trình làm.")
    optional = (
        canh_bao_route,
        "Chờ xong: " + ", ".join(deps) if deps else "",
        f"Việc cũ {old_id} đã rời bảng; việc nào chờ nó thì nay chờ việc mới này." if old_id else "",
        f"Fixed done-criteria: {len(acceptance)} (the intent is kept as written)." if acceptance else "",
        f"Người nhận kết quả: tự gắn khung chat đang hỏi ({chat_id})." if tu_gan else "",
        # Lý do số một của "giao rồi mà chẳng thấy gì", nên không nuốt.
        "" if chat_id else (
            "CẢNH BÁO: chưa gắn người nhận (chat_id), nên kết quả KHÔNG về khung chat đang hỏi mà "
            "vào khung chat Naota Core của brain này và chuông (kèm Telegram của chủ nếu đã nối). "
            "Lần sau hãy truyền chat_id lấy từ khối KÊNH HỘI THOẠI HIỆN TẠI."
        ),
    )
    ra += [line for line in optional if line]

    # Lý do số hai, và kín nhất: brain mới để điều phối TẮT, nên "đã xếp" khác xa "đang chạy".
    # Tool cũ luôn kết bằng "Việc chạy nền. Kết quả tự về", lời hứa sai mà model chép nguyên văn.
    # tests/python/test_viec_nen_hien_ra.py đọc đúng bốn dòng dưới.
    muc = _orchestration_level(queue, ctx.vault_root)
    if _dieu_phoi_chay(muc):
        ra.append("Việc chạy nền. Kết quả tự về, tiến độ xem ở trang Nhiệm vụ.")
    else:
        ra += [_CANH_BAO_DIEU_PHOI.format(muc=muc)]
    return "\n".join(ra)


# ================================================================================== op=list
def _question_of(t: dict) -> str:
    """Câu hỏi việc đang chờ chủ trả lời, rỗng khi không có (cùng luật với tasks)."""
    return tasks_mod.TasksFeature._cau_hoi_dang_cho(t)


def _failed_check_reason(t: dict):
    """Lý do máy chấm trượt của việc đang chờ chủ chọn accept/fix; None nếu không phải việc đó."""
    stuck_on_check = t.get("status") == "blocked" and t.get("block_kind") == "acceptance_failed"
    return str(t.get("block_reason") or "").strip() if stuck_on_check else None


def _job_line(label, t) -> str:
    parts = [f"[{label}] {t.get('id', '')} · {t.get('title', '')}"]
    question = _question_of(t)
    if question:
        parts.append(f"CHỜ TRẢ LỜI: {question[:200]}")
    why = _failed_check_reason(t)
    if why is not None:
        parts.append(f"MÁY TỰ KIỂM CHƯA QUA, CHỜ CHỌN (op=accept hoặc op=fix): {why[:200]}")
    return " · ".join(parts)


def _liet_ke(args, ctx) -> str:
    queue, loi = _open_queue(ctx, "không xem được danh sách việc.")
    if loi:
        return loi
    try:
        view = queue.board_view(ctx.vault_root)
    except Exception as e:
        return _crash("không đọc được bảng việc", e)

    columns = view.get("columns") or {}
    jobs = [(_COLUMN_LABEL[key], t) for key in _COLUMN_ORDER for t in (columns.get(key) or [])]
    if len(jobs) == 0:
        return "Chưa có việc nào trong hàng đợi."
    lines = [_job_line(label, t) for label, t in jobs[:_LIST_LIMIT]]
    hidden = len(jobs) - _LIST_LIMIT
    if hidden > 0:
        lines.append(f"…(+{hidden} việc nữa, xem đủ ở trang Nhiệm vụ)")
    # Chủ hỏi "tới đâu rồi" là model nhìn vào đây, nên nói luôn khi điều phối đang tắt.
    level = view.get("orchestration")
    if not _dieu_phoi_chay(level):
        lines.append(_off_warning(level))
    return "\n".join(lines)


# ==================================================== việc đang chờ chủ: answer, accept, fix
def _blocked(queue, vault_root) -> list:
    try:
        columns = queue.board_view(vault_root).get("columns") or {}
    except Exception:
        columns = {}
    return columns.get("blocked") or []


def _pick_waiting(args, waiting, none_text, many_head, describe):
    """(mã việc, câu trả lời). Câu trả lời có nội dung khi không chọn được đúng một việc."""
    tid = _arg(args, "id")
    if tid:
        return tid, ""
    if not waiting:
        return "", none_text
    if len(waiting) > 1:
        rows = [f"- {t.get('id')} · {t.get('title')}: {describe(t)[:160]}" for t in waiting]
        return "", f"ERROR: có {len(waiting)}{many_head}" + "\n".join(rows)
    return str(waiting[0].get("id") or ""), ""


def _then_warning(kq, first_line: str) -> str:
    """Câu báo sau answer/fix, kèm cảnh báo khi điều phối đang tắt (việc sẽ không chạy tiếp)."""
    level = kq.get("orchestration")
    return first_line if _dieu_phoi_chay(level) else first_line + "\n" + _off_warning(level)


async def _on_waiting_job(args, ctx, *, what, precheck, is_waiting, describe, texts, act):
    """Khung chung của answer, accept và fix: mở hàng đợi, chọn đúng một việc đang chờ của brain
    này (theo id hoặc việc duy nhất), rồi giao cho `act(hàng đợi, mã việc)`.

    texts = (không có việc nào chờ, đầu câu khi có nhiều việc, việc không còn chờ)."""
    queue, loi = _open_queue(ctx, what, precheck)
    if loi:
        return loi
    waiting = [t for t in _blocked(queue, ctx.vault_root) if is_waiting(t)]
    none_text, many_head, gone = texts
    tid, reply = _pick_waiting(args, waiting, none_text, many_head, describe)
    if reply:
        return reply
    if tid not in {str(t.get("id") or "") for t in waiting}:
        return gone.format(tid=tid)
    return await act(queue, tid)


async def _resolve_acceptance(args, ctx, decision: str) -> str:
    """op=accept / op=fix: lựa chọn của chủ, nói trong chat, cho việc máy tự kiểm chưa qua."""
    note = _arg(args, "note") if decision == "fix" else ""

    async def act(queue, tid):
        kq = await queue.resolve_acceptance(tid, decision, note=note)
        if not kq.get("ok"):
            return _refused(kq, "không ghi được lựa chọn")
        if decision == "accept":
            tail = "đã xong." if kq.get("status") == "done" else "xong, đang chờ duyệt như cũ."
            return f"Đã chấp nhận kết quả của việc {tid}: việc được đánh dấu {tail}"
        with_note = ", kèm lời dặn thêm của người dùng" if note else ""
        return _then_warning(
            kq,
            f"Đã trả việc {tid} về cho người làm sửa đúng chỗ máy chấm chưa đạt{with_note}; kết "
            "quả tự về khung chat này.",
        )

    return await _on_waiting_job(
        args,
        ctx,
        what="không chọn được cho việc.",
        precheck="",
        is_waiting=lambda t: _failed_check_reason(t) is not None,
        describe=_failed_check_reason,
        texts=(
            "Không có việc nào của brain này đang chờ chọn chấp nhận hay sửa lại.",
            " việc đang chờ chọn, chưa biết người dùng nói việc nào. Hỏi lại người dùng rồi gọi "
            "lại với id:\n",
            "ERROR: việc {tid} không thuộc brain này hoặc không còn chờ chọn. "
            "Gọi op=list để xem việc nào MÁY TỰ KIỂM CHƯA QUA.",
        ),
        act=act,
    )


async def _tra_loi(args, ctx) -> str:
    """op=answer: chuyển nguyên văn câu trả lời của chủ cho việc nền đang dừng chờ hỏi."""
    owner_words = _arg(args, "answer")

    async def act(queue, tid):
        kq = await queue.answer(tid, owner_words, by="chat")
        if not kq.get("ok"):
            return _refused(kq, "không chuyển được câu trả lời")
        return _then_warning(
            kq,
            f"Đã chuyển câu trả lời cho việc {tid}. Việc quay lại hàng đợi và chạy tiếp với câu "
            "trả lời đó; kết quả tự về khung chat này.",
        )

    return await _on_waiting_job(
        args,
        ctx,
        what="không chuyển câu trả lời được.",
        precheck="" if owner_words else (
            "ERROR: thiếu answer - chép nguyên văn câu trả lời của người dùng vào đây."
        ),
        is_waiting=lambda t: bool(_question_of(t)),
        describe=_question_of,
        texts=(
            "Không có việc nào của brain này đang chờ câu trả lời.",
            " việc đang chờ trả lời, chưa biết câu này cho việc nào. Hỏi lại người dùng rồi gọi "
            "lại với id:\n",
            "ERROR: việc {tid} không thuộc brain này hoặc không còn chờ câu trả lời. "
            "Gọi op=list để xem việc nào đang CHỜ TRẢ LỜI.",
        ),
        act=act,
    )


# ================================================================================ op=cancel
async def _cancel(args, ctx) -> str:
    """op=cancel: huỷ một việc của brain này, đúng như nút Huỷ trên trang Nhiệm vụ."""
    tid = _arg(args, "id")
    queue, loi = _open_queue(
        ctx,
        "không huỷ được việc.",
        "" if tid else (
            "ERROR: thiếu id. Huỷ không hoàn tác được nên không đoán: gọi op=list để lấy mã việc, "
            "chưa chắc việc nào thì hỏi lại người dùng."
        ),
    )
    if loi:
        return loi
    kq = await queue.cancel(tid, brain=ctx.vault_root, reason=_arg(args, "reason"), by="chat")
    if not kq.get("ok"):
        why = {
            "not_found": f"ERROR: không có việc {tid} trong brain này. Gọi op=list để xem đúng mã việc.",
            "finished": (
                f"ERROR: việc {tid} đã kết thúc (trạng thái {kq.get('status')}), không còn gì để huỷ."
            ),
        }
        return why.get(kq.get("code")) or _refused(kq, "không huỷ được việc")
    if not kq.get("stopped"):
        return f"Đã huỷ việc {tid}: việc rời hàng đợi và sẽ không chạy."
    return f"Đã dừng và huỷ việc {tid} đang chạy. Phần việc đã làm dở không được làm tiếp."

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
    "Giao LẠI một việc đang kẹt thì truyền replaces=<mã việc cũ>: việc cũ rời bảng, việc chờ nó "
    "chuyển sang chờ việc mới. "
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
        "mode": {"type": "string", "enum": list(_MODE_WORDS)},
        "chat_id": text("Người nhận kết quả, ví dụ web:<mã phiên>"),
        "deps": text("Mã các việc phải xong trước, ngăn bằng dấu phẩy"),
        "replaces": text("Mã việc đang kẹt mà việc này thay thế (op=add)"),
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
    op = _lower(_arg(args, "op"))
    if op == "add" or op == "list":
        return (_them if op == "add" else _liet_ke)(args, ctx)
    # Dựng bảng mỗi lần gọi để test thay được từng hàm của module.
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
