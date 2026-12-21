"""Bundled plugin: tool `naota_core_name`, the name and voice Naota Core uses in one brain.

People should be able to make Naota Core their own. In the first chat it asks what to be called,
then keeps that name and the tone the person likes. `server/naota_core.py` stores it
(`identity`, `set_identity`): the name goes into the same agent file that the Naota Core editor
on the Partners page saves, the style into `Naota/core.json` (`<brain>/Naota/core.json`).

Only the owner gets the tool (it is in `mcp_hub.OWNER_ONLY_TOOLS`): a customer bot must never be
able to rename the owner's assistant.

Operations:
- get: the current name (or none yet), the style, and whether the name was already asked for.
- set name=... style=...: store a new name and/or style; name "" goes back to "Naota Core".
- asked: remember that the name question was asked, so later chats do not ask again.
- reset: drop both the own name and the style.
"""

from __future__ import annotations

try:
    import naota_core
except Exception:  # loaded outside the server process
    naota_core = None

_OPS = ["get", "set", "asked", "reset"]

_ABOUT = (
    "Tên riêng và cách nói chuyện của Naota Core trong brain này, do NGƯỜI DÙNG chọn. Tên này "
    "hiện trên trang Cộng sự và Naota Core dùng nó để tự xưng. op=get: xem hiện tại. "
    "op=set name=... (và/hoặc style=..., một câu ngắn tả giọng điệu người dùng thích): lưu lại; "
    "name rỗng là trở về Naota Core. op=asked: ghi nhận đã hỏi tên rồi để lần sau không hỏi "
    "nữa. op=reset: bỏ cả tên lẫn phong cách riêng. Chỉ đổi khi người dùng chọn hoặc đồng ý, "
    "không tự đặt tên."
)


def _root(ctx) -> str:
    return str(getattr(ctx, "vault_root", "") or "")


def _describe(root) -> str:
    me = naota_core.identity(root)
    name = me["name"] or "chưa đặt (đang là Naota Core)"
    style = me["style"] or "chưa thống nhất"
    asked = "rồi" if me["asked"] else "chưa"
    return f"Tên: {name}. Phong cách: {style}. Đã hỏi tên: {asked}."


def _save(root, a) -> str:
    has_name, has_style = "name" in a, "style" in a
    if not (has_name or has_style):
        return "ERROR: op=set cần name hoặc style."
    name = a.get("name") if has_name else None
    if name is not None and str(name).strip() and not naota_core.clean_name(name):
        return "ERROR: tên không hợp lệ."
    style = a.get("style") if has_style else None
    me = naota_core.set_identity(root, name=name, style=style)
    said = []
    if name is not None:
        if me["name"]:
            said.append(f"Đã đổi tên thành {me['name']}.")
        else:
            said.append("Đã trả lại tên Naota Core.")
    if has_style:
        if me["style"]:
            said.append(f"Đã lưu phong cách: {me['style']}.")
        else:
            said.append("Đã bỏ phong cách riêng.")
    return " ".join(said)


def _mark_asked(root) -> str:
    naota_core.set_identity(root, asked=True)
    return "Đã ghi nhận là đã hỏi tên. Các chat sau không hỏi lại."


def _reset(root) -> str:
    naota_core.set_identity(root, name="", style="")
    return "Đã trả lại tên Naota Core và bỏ phong cách riêng."


def _chay(args, ctx) -> str:
    if naota_core is None:
        return "ERROR: Naota Core chưa sẵn sàng trên máy chủ này."
    root = _root(ctx)
    if not root:
        return "ERROR: lượt này không gắn với brain nào, không lưu được tên."
    a = args or {}
    op = str(a.get("op") or "").strip().lower()
    if op == "get":
        return _describe(root)
    if op == "set":
        return _save(root, a)
    if op == "asked":
        return _mark_asked(root)
    if op == "reset":
        return _reset(root)
    return "ERROR: op phải là get, set, asked hoặc reset."


def register(ctx):
    ctx.register_tool(
        "naota_core_name",
        _ABOUT,
        _chay,
        schema={
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": list(_OPS)},
                "name": {"type": "string", "description": "Tên mới (op=set), dài tối đa 40 ký tự"},
                "style": {
                    "type": "string",
                    "description": "Cách nói chuyện (op=set), gói trong một câu ngắn",
                },
            },
            "required": ["op"],
        },
        min_mode="safe",
        emoji="🪪",
    )
