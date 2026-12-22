"""Bundled plugin `naota-core-name`: let the owner give Naota Core its own name and voice.

On the first chat in a brain, Naota Core asks what it should be called and how it should talk,
and the answer has to outlive that chat. The tool below is how it is kept. Storage belongs to
`server/naota_core.py` (`identity` to read, `set_identity` to write): the name lands in the same
agent file the Naota Core editor on the Partners page saves, the style in `<brain>/Naota/core.json`.

What each op does:
- get    shows the name (or that none is set), the style, and whether the question was asked.
- set    stores `name` and/or `style`; an empty name goes back to "Naota Core".
- asked  records that the question was put, so later chats leave it alone.
- reset  forgets both the name and the style.

Renaming the owner's assistant is the owner's call alone, so the tool is listed in
`mcp_hub.OWNER_ONLY_TOOLS` and a customer bot never sees it.
"""

from __future__ import annotations

try:
    import naota_core
except Exception:  # imported by a test or a tool that runs outside the server
    naota_core = None

TOOL_NAME = "naota_core_name"
DEFAULT_NAME = "Naota Core"

DESCRIPTION = (
    "Tên riêng và cách nói chuyện của Naota Core trong brain này, do NGƯỜI DÙNG chọn. Tên này "
    "hiện trên trang Cộng sự và Naota Core dùng nó để tự xưng. op=get: xem hiện tại. "
    "op=set name=... (và/hoặc style=..., một câu ngắn tả giọng điệu người dùng thích): lưu lại; "
    "name rỗng là trở về Naota Core. op=asked: ghi nhận đã hỏi tên rồi để lần sau không hỏi "
    "nữa. op=reset: bỏ cả tên lẫn phong cách riêng. Chỉ đổi khi người dùng chọn hoặc đồng ý, "
    "không tự đặt tên."
)


def _show(root: str, _request: dict) -> str:
    current = naota_core.identity(root)
    parts = (
        "Tên: " + (current["name"] or f"chưa đặt (đang là {DEFAULT_NAME})"),
        "Phong cách: " + (current["style"] or "chưa thống nhất"),
        "Đã hỏi tên: " + ("rồi" if current["asked"] else "chưa"),
    )
    return ". ".join(parts) + "."


def _store(root: str, request: dict) -> str:
    # A key that is absent means "leave it", a key that is present but empty means "clear it".
    wants_name = "name" in request
    wants_style = "style" in request
    if not (wants_name or wants_style):
        return "ERROR: op=set cần name hoặc style."
    new_name = request.get("name") if wants_name else None
    new_style = request.get("style") if wants_style else None
    if new_name is not None and str(new_name).strip() and not naota_core.clean_name(new_name):
        return "ERROR: tên không hợp lệ."
    saved = naota_core.set_identity(root, name=new_name, style=new_style)
    notes = []
    if new_name is not None:
        if saved["name"]:
            notes.append(f"Đã đổi tên thành {saved['name']}.")
        else:
            notes.append(f"Đã trả lại tên {DEFAULT_NAME}.")
    if wants_style:
        if saved["style"]:
            notes.append(f"Đã lưu phong cách: {saved['style']}.")
        else:
            notes.append("Đã bỏ phong cách riêng.")
    return " ".join(notes)


def _note_asked(root: str, _request: dict) -> str:
    naota_core.set_identity(root, asked=True)
    return "Đã ghi nhận là đã hỏi tên. Các chat sau không hỏi lại."


def _clear(root: str, _request: dict) -> str:
    naota_core.set_identity(root, name="", style="")
    return f"Đã trả lại tên {DEFAULT_NAME} và bỏ phong cách riêng."


_ACTIONS = {"get": _show, "set": _store, "asked": _note_asked, "reset": _clear}


def _handle(args, ctx) -> str:
    if naota_core is None:
        return "ERROR: Naota Core chưa sẵn sàng trên máy chủ này."
    root = str(getattr(ctx, "vault_root", "") or "")
    if not root:
        return "ERROR: lượt này không gắn với brain nào, không lưu được tên."
    request = args or {}
    action = _ACTIONS.get(str(request.get("op") or "").strip().lower())
    if action is None:
        return "ERROR: op phải là get, set, asked hoặc reset."
    return action(root, request)


def _arguments() -> dict:
    fields = {
        "op": {"type": "string", "enum": list(_ACTIONS)},
        "name": {"type": "string", "description": "Tên mới (op=set), dài tối đa 40 ký tự"},
        "style": {"type": "string", "description": "Cách nói chuyện (op=set), gói trong một câu ngắn"},
    }
    return {"type": "object", "properties": fields, "required": ["op"]}


def register(ctx):
    ctx.register_tool(
        TOOL_NAME, DESCRIPTION, _handle, schema=_arguments(), min_mode="safe", emoji="🪪"
    )
