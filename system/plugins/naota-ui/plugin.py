"""Bundled plugin: tool `naota_ui`, which asks the open dashboard to show a page, file or task,
expand the sidebar, or scroll.

It is a TOOL rather than a `<!-- NAOTA_UI -->` block inside the answer for three reasons: a tool
gets its result back within the same turn (the dashboard answers "opened" or "no tab is open"),
it goes through the hub so every engine calls it the same way, and the three permission levels
are enforced in code. A block in the answer gets stripped with every other `NAOTA_*` marker
before saving and has no way to report back. See appendix A6 of voice-call-spec.

Round trip: handler -> ui_bridge.request() -> `ui_action` frame over /ws -> the dashboard acts
and replies `ui_result` -> ui_bridge.resolve() -> the handler gets the outcome. This file never
imports main; main attaches its runtime to ui_bridge at startup.

Targets are checked on BOTH sides. The server checks first so the model gets a clear error now
instead of a 4 second wait; the dashboard checks again because it is the one acting and does not
blindly trust the server.
"""

from __future__ import annotations

import ui_bridge

# The page and group tables live in server/ui_targets.py and are shared with the voice shortcut
# (main.py, the NAOTA_UI: line). They used to be defined here, which left that shortcut unable to
# look them up, so any page named in Vietnamese came back as "page does not exist". The names
# stay importable from this module because tests and older callers reach them through it.
from ui_targets import (  # noqa: F401  (re-exported)
    ALIASES,
    GROUP_ALIASES,
    GROUPS,
    PAGES,
    SCROLL_TARGETS,
    normalize_target,
    resolve_group,
    resolve_page,
    resolve_scroll,
)
from ui_targets import khong_dau as _khong_dau

ACTIONS = ("open_page", "open_file", "open_task", "scroll", "open_group", "sidebar")

_SIDEBAR_WORDS = ("open", "close", "mo", "dong", "bung", "thu", "thu gon")
_OPENED_KIND = {"open_page": "trang", "open_file": "file", "open_task": "việc"}


def _unsafe_path(target: str) -> bool:
    """True when `target` is not a plain relative path inside the brain."""
    path = target.replace("\\", "/")
    parts = path.split("/")
    return path.startswith(("/", "~")) or ":" in parts[0] or ".." in parts


def _why_page(raw, t):
    if resolve_page(t):
        return ""
    return f"không có trang '{raw}'. Trang hợp lệ: {', '.join(PAGES)}."


def _why_file(raw, t):
    if not t:
        return "thiếu target: đường dẫn file tương đối trong brain."
    if _unsafe_path(t):
        return (
            "target phải là đường dẫn TƯƠNG ĐỐI trong brain "
            "(không '..', không tuyệt đối, không scheme)."
        )
    return ""


def _why_task(raw, t):
    return "" if t else "thiếu target: mã việc Kanban (lấy từ naota_task op=list)."


def _why_scroll(raw, t):
    if resolve_scroll(t):
        return ""
    return (
        "scroll nhận target: " + " | ".join(SCROLL_TARGETS) + " (hoặc tiếng Việt như "
        "'xuống dưới', 'cuộn trang này lên', 'cuộn khung chat xuống')."
    )


def _why_group(raw, t):
    if resolve_group(t):
        return ""
    return f"không có nhóm '{raw}'. Nhóm hợp lệ: {', '.join(GROUPS)}."


def _why_sidebar(raw, t):
    if _khong_dau(t) in _SIDEBAR_WORDS:
        return ""
    return "sidebar chỉ nhận target 'open' (bung thanh bên) hoặc 'close' (thu gọn)."


_CHECKS = {
    "open_page": _why_page,
    "open_file": _why_file,
    "open_task": _why_task,
    "scroll": _why_scroll,
    "open_group": _why_group,
    "sidebar": _why_sidebar,
}


def check_target(action: str, target: str) -> str:
    """Why `target` is refused for `action`, or '' when it is fine (then see `normalize_target`)."""
    if action not in ACTIONS:
        return f"action '{action}' không có. Chọn một trong: {', '.join(ACTIONS)}."
    return _CHECKS[action](target, str(target or "").strip())


def _done_text(action, target, detail):
    """The '[done] ...' line once the dashboard tab has acknowledged the action."""
    if action == "scroll":
        # `detail` names what the dashboard REALLY scrolled ("nội dung trang" or "khung chat").
        # Do not guess it here: target 'bottom' leaves the choice to the page that is open.
        where = "lên đầu" if target.endswith("top") else "xuống cuối"
        return f"[done] Đã cuộn {detail or 'khung chat'} {where}."
    if action == "sidebar":
        if target == "open":
            return "[done] Đã bung thanh bên."
        return "[done] Đã thu gọn thanh bên."
    if action == "open_group":
        return f"[done] Đã bung nhóm {target} trên thanh bên."
    tail = f" {detail}" if detail else ""
    return f"[done] Đã mở {_OPENED_KIND[action]} {target} trên dashboard." + tail


async def _ui(args, ctx) -> str:
    given = args or {}
    action = str(given.get("action") or "").strip().lower()
    raw_target = str(given.get("target") or "")
    refusal = check_target(action, raw_target)
    if refusal:
        return "ERROR: [failed] " + refusal
    target = normalize_target(action, raw_target)
    session = str(given.get("session_id") or "").strip().removeprefix("web:")
    outcome = await ui_bridge.request(action, target, session_id=session)
    if not outcome.get("ok"):
        return "ERROR: [failed] " + (outcome.get("detail") or "dashboard không thực hiện được")
    return _done_text(action, target, outcome.get("detail") or "")


def _description() -> str:
    return (
        "Điều khiển DASHBOARD Naota mà người dùng đang mở trên trình duyệt: mở trang, mở file, "
        "mở việc, bung nhóm, cuộn. Gọi khi người dùng nói hoặc gõ những câu như 'mở trang "
        "Việc', 'mở file X', 'cho xem việc vừa giao', 'cuộn xuống'. "
        "action=open_page (target: id trang - " + ", ".join(PAGES) + " - hoặc ĐÚNG tên tiếng "
        "Việt đang hiện trên thanh bên: 'việc cần làm', 'tài liệu', 'cài đặt', 'trợ lý' và 'quy trình' "
        "= workspace (trang Cộng sự), 'kỹ năng' = skills, 'công cụ' = plugins); "
        "open_file (target: đường dẫn tương đối trong brain); "
        "open_task (target: mã việc Kanban); "
        "scroll (cuộn THỨ NGƯỜI DÙNG ĐANG XEM - target: top | bottom để dashboard tự chọn theo "
        "trang đang mở, page_top | page_bottom khi họ nói rõ 'cuộn trang này', chat_top | "
        "chat_bottom khi họ nói rõ 'cuộn khung chat'); "
        "open_group (BUNG một nhóm đang gập trên thanh bên mà KHÔNG chuyển trang, dùng khi người "
        "dùng nói 'mở mục Đội ngũ', 'bung nhóm Kết nối', 'cho xem phần ẩn trong menu' - target: "
        + ", ".join(GROUPS)
        + " hoặc tên tiếng Việt như 'đội ngũ'); "
        "sidebar (target: open để bung cả thanh bên, close để thu lại chỉ còn icon). "
        "session_id: mã phiên web ghi trong khối KÊNH HỘI THOẠI HIỆN TẠI (để đúng tab đó làm; "
        "bỏ trống thì mọi tab đang mở đều làm). Kết quả là '[done] Đã mở ...' khi dashboard xác "
        "nhận, hoặc 'ERROR: [failed] ...' khi không có tab nào mở hay trang không tồn tại."
    )


_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": [*ACTIONS]},
        "target": {"type": "string", "description": "trang, file, mã việc, nhóm hay hướng cuộn"},
        "session_id": {"type": "string", "description": "mã phiên web; bỏ trống là mọi tab"},
    },
    "required": ["action", "target"],
}


def register(ctx):
    ctx.register_tool(
        name="naota_ui",
        description=_description(),
        handler=_ui,
        schema=_SCHEMA,
        min_mode="safe",
    )
