"""Bundled plugin: tool `naota_notify`, the owner tells the notification commander what to do.

Decision: Naota Core is the one that switches notifications on and off, so "tắt thông báo đăng
nhập Zalo" is all the owner has to say. The rules and the data live in `server/notify_policy.py`;
this tool only reads and writes through it, always with `set_by="owner"` (the owner said it, as
opposed to Core's own judge adjusting things). Spec: naota-core-chi-huy-thong-bao, section 4.4.

Operations:
- status: the mode of each group, message kinds filtered or always shown, recent changes (with
  the id that undoes each one).
- set group=... mode=...: the mode of one group (all, important, urgent, off).
- mute text=...: filter one kind of message, found by words in the titles of recent notifications.
- unmute text=...: drop that kind's own rule so it follows its group's mode again.
- undo id=...: revert one change.
"""

from __future__ import annotations

try:
    import inbox
    import notify_policy as NP
except Exception:  # imported by a test or a tool outside the server: no policy store here
    inbox = NP = None

OPS = ("status", "set", "mute", "unmute", "undo")
MODES = ("all", "important", "urgent", "off")

_OWNER = {"set_by": "owner", "reason": "Bạn nói trong chat."}
_SETTER_NOTE = {"core": " (Naota Core chỉnh)", "owner": " (bạn chọn)"}


def _squash(value) -> str:
    return " ".join(str(value or "").lower().split())


def _group(text) -> str:
    """Group key for a key or a shown name, Vietnamese or English, any case, or '' if none."""
    wanted = _squash(text)
    if not wanted or wanted in NP.GROUPS:
        return wanted
    for key, shown in NP.GROUP_NAMES.items():
        if any(wanted in name.lower() for name in shown):
            return key
    return ""


def _rule_line(rule: dict) -> str:
    effect = "lọc" if rule.get("rule") == "mute" else "luôn báo"
    return f"- {rule.get('label') or rule['sig']} ({NP.group_name(rule['group'])}): {effect}"


def _change_line(change: dict) -> str:
    flag = " (đã hoàn tác)" if change.get("undone") else ""
    return f"- {change['id']}{flag}: {NP.describe(change)}"


def _status(_args=None) -> str:
    snap = NP.status(10)
    out = [f"Chế độ từng nhóm (mặc định: {NP.mode_name(snap['default'])}):"]
    out += [
        f"- {g['name']} [{g['group']}]: {NP.mode_name(g['mode'])}{_SETTER_NOTE.get(g['set_by'], '')}"
        for g in snap["groups"]
    ]
    if snap["rules"]:
        out.append("Loại tin có luật riêng:")
        out += [_rule_line(rule) for rule in snap["rules"][:20]]
    if snap["changes"]:
        out.append("Thay đổi gần đây (mã để hoàn tác):")
        out += [_change_line(change) for change in snap["changes"][:10]]
    return "\n".join(out)


def _signature_of(item: dict, field: str = "title") -> str:
    return NP.signature(item.get(field) or "")


def _find_item(text: str):
    """Newest bell notification matching `text` by signature (numbers and ids ignored)."""
    needle = NP.signature(text)
    if needle:
        for item in inbox.danh_sach(300):
            own = item.get("sig") or _signature_of(item)
            if needle in own or needle in _signature_of(item, "body"):
                return item
    return None


def _set(args: dict) -> str:
    key = _group(args.get("group"))
    if not key:
        names = ", ".join(f"{k} ({NP.group_name(k)})" for k in NP.GROUPS)
        return "ERROR: không rõ nhóm. Nhóm có: " + names
    mode = _squash(args.get("mode"))
    if mode not in NP.MODES:
        return "ERROR: mode phải là all, important, urgent hoặc off."
    label, mode_label = NP.group_name(key), NP.mode_name(mode)
    change = NP.set_mode(key, mode, **_OWNER)
    if not change:
        return f"Nhóm {label} đã ở chế độ {mode_label}."
    return f"Đã đặt nhóm {label}: {mode_label}. Mã hoàn tác: {change['id']}."


def _text_arg(args: dict):
    text = str(args.get("text") or "").strip()
    if text:
        return text, None
    return "", "ERROR: thiếu text - một đoạn chữ trong tiêu đề của loại thông báo cần đổi."


def _mute(args: dict) -> str:
    text, problem = _text_arg(args)
    if problem:
        return problem
    item = _find_item(text)
    if item is None:
        return (
            f'Chưa thấy thông báo nào khớp "{text}" trong chuông. Có thể tắt cả nhóm bằng op=set '
            "(xem op=status để biết tên nhóm)."
        )
    key = item.get("group")
    if key not in NP.GROUPS:
        key = NP.group_of(source=item.get("source") or "", kind=item.get("kind") or "")
    title = item.get("title")
    sig = item.get("sig") or _signature_of(item)
    change = NP.set_rule(key, sig, "mute", label=title or sig, **_OWNER)
    if not change:
        return f'Các thông báo kiểu "{title}" đã đang bị lọc.'
    return (
        f'Đã lọc các thông báo kiểu "{title}" ({NP.group_name(key)}): vẫn giữ trong ngăn Đã lọc '
        f"của chuông, không báo nữa. Mã hoàn tác: {change['id']}."
    )


def _unmute(args: dict) -> str:
    text, problem = _text_arg(args)
    if problem:
        return problem
    rules = NP.find_rules(text)
    if not rules:
        return f'Không có luật riêng nào khớp "{text}".'
    results = [
        NP.set_rule(rule["group"], rule["sig"], None, label=rule.get("label") or "", **_OWNER)
        for rule in rules
    ]
    if not any(results):
        return "Không có gì để đổi."
    names = "; ".join(rule.get("label") or rule["sig"] for rule in rules)
    return f"Đã bỏ luật riêng cho: {names}. Các loại tin này giờ theo chế độ của nhóm."


def _undo(args: dict) -> str:
    change = NP.undo(str(args.get("id") or "").strip())
    if change:
        return "Đã hoàn tác: " + NP.describe(change, hint=False)
    return "ERROR: không thấy thay đổi nào mang mã này (xem op=status)."


_HANDLERS = {"status": _status, "set": _set, "mute": _mute, "unmute": _unmute, "undo": _undo}


def _chay(args, ctx) -> str:
    if NP is None:
        return "ERROR: chỉ huy thông báo chưa sẵn sàng trên máy chủ này."
    given = args or {}
    handler = _HANDLERS.get(_squash(given.get("op")))
    if handler is None:
        return "ERROR: op phải là status, set, mute, unmute hoặc undo."
    return handler(given)


_ABOUT = (
    "Bộ chỉ huy thông báo của Naota Core: quyết định thông báo nào được báo ra (chấm đỏ trên "
    "chuông, đẩy lên điện thoại, Telegram của chủ). Mỗi thông báo thuộc một nhóm (job, "
    "reminder, question, agent, team, incident, connection, chatbot, cost, update, other) và "
    "mang mức info, important hoặc urgent. Mỗi nhóm có một chế độ: all, important, urgent (mặc "
    "định, chỉ tin khẩn) hoặc off. Tin chưa đủ mức vẫn nằm trong chuông, ở ngăn Đã lọc. "
    "op=status: xem chế độ, các luật riêng và những thay đổi gần đây. op=set group=... "
    "mode=...: đặt chế độ cho một nhóm. op=mute text=...: lọc một loại tin (tìm theo chữ trong "
    "tiêu đề các thông báo gần đây). op=unmute text=...: bỏ luật riêng đó. op=undo id=...: hoàn "
    "tác một thay đổi. Gọi khi người dùng nói những câu như 'tắt thông báo đăng nhập Zalo', "
    "'đừng báo việc chạy xong nữa', 'báo hết cho tôi'."
)


def _params() -> dict:
    def text(hint):
        return {"type": "string", "description": hint}

    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": [*OPS]},
            "group": text("Nhóm (op=set): khoá hoặc tên đang hiện, ví dụ connection, Kết nối"),
            "mode": {"type": "string", "enum": [*MODES]},
            "text": text("Chữ có trong tiêu đề của loại thông báo (op=mute/unmute)"),
            "id": text("Mã của thay đổi (op=undo)"),
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_notify",
        _ABOUT,
        _chay,
        schema=_params(),
        min_mode="safe",
        emoji="🔔",
    )
