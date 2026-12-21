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
    import notify_policy as NP
    import inbox
except Exception:  # loaded outside the server process
    NP = None
    inbox = None

_BY_OWNER = "Bạn nói trong chat."
_SETTER_NOTE = {"core": " (Naota Core chỉnh)", "owner": " (bạn chọn)"}


def _group(text: str) -> str:
    """The group key from a key or a shown name (Vietnamese or English, any letter case)."""
    wanted = " ".join(str(text or "").lower().split())
    if wanted in NP.GROUPS:
        return wanted
    if not wanted:
        return ""
    for key, (vi, en) in NP.GROUP_NAMES.items():
        names = (vi.lower(), en.lower())
        if wanted in names or any(wanted in name for name in names):
            return key
    return ""


def _status() -> str:
    snap = NP.status(10)
    lines = ["Chế độ từng nhóm (mặc định: " + NP.mode_name(snap["default"]) + "):"]
    for grp in snap["groups"]:
        who = _SETTER_NOTE.get(grp["set_by"], "")
        lines.append(f"- {grp['name']} [{grp['group']}]: {NP.mode_name(grp['mode'])}{who}")
    if snap["rules"]:
        lines.append("Loại tin có luật riêng:")
        for rule in snap["rules"][:20]:
            effect = "lọc" if rule.get("rule") == "mute" else "luôn báo"
            title = rule.get("label") or rule["sig"]
            lines.append(f"- {title} ({NP.group_name(rule['group'])}): {effect}")
    if snap["changes"]:
        lines.append("Thay đổi gần đây (mã để hoàn tác):")
        for change in snap["changes"][:10]:
            undone = " (đã hoàn tác)" if change.get("undone") else ""
            lines.append(f"- {change['id']}{undone}: {NP.describe(change)}")
    return "\n".join(lines)


def _find_item(text: str):
    """The newest notification whose title matches `text` (by signature, numbers and ids aside)."""
    needle = NP.signature(text)
    if not needle:
        return None
    for item in inbox.danh_sach(300):
        sig = item.get("sig") or NP.signature(item.get("title") or "")
        if needle in sig or needle in NP.signature(item.get("body") or ""):
            return item
    return None


def _set(a) -> str:
    key = _group(a.get("group"))
    mode = str(a.get("mode") or "").strip().lower()
    if not key:
        known = ", ".join(f"{k} ({NP.group_name(k)})" for k in NP.GROUPS)
        return "ERROR: không rõ nhóm. Nhóm có: " + known
    if mode not in NP.MODES:
        return "ERROR: mode phải là all, important, urgent hoặc off."
    change = NP.set_mode(key, mode, set_by="owner", reason=_BY_OWNER)
    name, mode_name = NP.group_name(key), NP.mode_name(mode)
    if change:
        return f"Đã đặt nhóm {name}: {mode_name}. Mã hoàn tác: {change['id']}."
    return f"Nhóm {name} đã ở chế độ {mode_name}."


def _unmute(text) -> str:
    rules = NP.find_rules(text)
    if not rules:
        return f'Không có luật riêng nào khớp "{text}".'
    changed = [
        NP.set_rule(
            rule["group"],
            rule["sig"],
            None,
            set_by="owner",
            label=rule.get("label") or "",
            reason=_BY_OWNER,
        )
        for rule in rules
    ]
    if not any(changed):
        return "Không có gì để đổi."
    titles = "; ".join(rule.get("label") or rule["sig"] for rule in rules)
    return "Đã bỏ luật riêng cho: " + titles + ". Các loại tin này giờ theo chế độ của nhóm."


def _mute(text) -> str:
    item = _find_item(text)
    if item is None:
        return (
            f'Chưa thấy thông báo nào khớp "{text}" trong chuông. Có thể tắt cả nhóm bằng op=set '
            "(xem op=status để biết tên nhóm)."
        )
    key = item.get("group")
    if key not in NP.GROUPS:
        key = NP.group_of(source=item.get("source") or "", kind=item.get("kind") or "")
    sig = item.get("sig") or NP.signature(item.get("title") or "")
    title = item.get("title")
    change = NP.set_rule(key, sig, "mute", set_by="owner", label=title or sig, reason=_BY_OWNER)
    if not change:
        return f'Các thông báo kiểu "{title}" đã đang bị lọc.'
    return (
        f'Đã lọc các thông báo kiểu "{title}" ({NP.group_name(key)}): vẫn giữ trong ngăn Đã lọc '
        f"của chuông, không báo nữa. Mã hoàn tác: {change['id']}."
    )


def _undo(a) -> str:
    change = NP.undo(str(a.get("id") or "").strip())
    if not change:
        return "ERROR: không thấy thay đổi nào mang mã này (xem op=status)."
    return "Đã hoàn tác: " + NP.describe(change, hint=False)


def _chay(args, ctx) -> str:
    if NP is None:
        return "ERROR: chỉ huy thông báo chưa sẵn sàng trên máy chủ này."
    a = args or {}
    op = str(a.get("op") or "").strip().lower()
    if op == "status":
        return _status()
    if op == "set":
        return _set(a)
    if op in ("mute", "unmute"):
        text = str(a.get("text") or "").strip()
        if not text:
            return "ERROR: thiếu text - một đoạn chữ trong tiêu đề của loại thông báo cần đổi."
        return _unmute(text) if op == "unmute" else _mute(text)
    if op == "undo":
        return _undo(a)
    return "ERROR: op phải là status, set, mute, unmute hoặc undo."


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


def register(ctx):
    ctx.register_tool(
        "naota_notify",
        _ABOUT,
        _chay,
        schema={
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["status", "set", "mute", "unmute", "undo"]},
                "group": {
                    "type": "string",
                    "description": "Nhóm (op=set): khoá hoặc tên đang hiện, ví dụ connection, Kết nối",
                },
                "mode": {"type": "string", "enum": ["all", "important", "urgent", "off"]},
                "text": {
                    "type": "string",
                    "description": "Chữ có trong tiêu đề của loại thông báo (op=mute/unmute)",
                },
                "id": {"type": "string", "description": "Mã của thay đổi (op=undo)"},
            },
            "required": ["op"],
        },
        min_mode="safe",
        emoji="🔔",
    )
