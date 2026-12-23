"""Chat tool: the owner decides by talking which notices may ring."""
from __future__ import annotations

import asyncio

GROUPS = ("job", "reminder", "question", "agent", "suggest", "team", "incident", "connection",
          "chatbot", "cost", "update", "answer", "other")
MODES = ("all", "important", "urgent", "off")
SHOWN = 7  # rules, and changes: the longest status still fits one chat message

DESCRIPTION = (
    "Control which of NAOTA's own notices ring the bell, phone and Telegram of the owner. "
    "Use it when the owner says a notice is annoying, wants to hear about something again, or "
    "asks why nothing rings. op=status shows modes, special rules and recent changes with undo "
    "ids. op=set changes a whole group. op=mute silences one kind of notice, found by words "
    "from a recent one, urgent ones included. op=unmute removes special rules matching the "
    "words. op=undo reverts one change. Tell the owner what changed and the undo id.")
SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["status", "set", "mute", "unmute", "undo"]},
        "group": {"type": "string", "description": "For set: a key (" + ", ".join(GROUPS)
                  + "), the name shown in the app or part of it."},
        "mode": {"type": "string", "enum": list(MODES),
                 "description": "For set: how much of the group rings."},
        "text": {"type": "string", "description": "For mute and unmute: words that appear in "
                 "the title or body of the notice."},
        "id": {"type": "string", "description": "For undo: id of the change."},
    },
    "required": ["op"],
}
_WORDS = {
    "bad_op": ("ERROR: không có thao tác này. Dùng status, set, mute, unmute hoặc undo.",
               "ERROR: unknown op. Use status, set, mute, unmute or undo."),
    "bad_group": ("ERROR: không có nhóm này. Các nhóm: {list}.",
                  "ERROR: no such group. Groups: {list}."),
    "many_groups": ("ERROR: chữ này khớp nhiều nhóm, hỏi lại chủ là nhóm nào: {list}.",
                    "ERROR: that fits several groups, ask the owner which one: {list}."),
    "bad_mode": ("ERROR: mode phải là một trong: {list}.", "ERROR: mode must be one of: {list}."),
    "no_text": ("ERROR: cần vài chữ có trong tin.", "ERROR: a few words of the notice are needed."),
    "no_notice": ('ERROR: không thấy tin gần đây nào có "{text}". Có thể tắt cả nhóm bằng '
                  "op=set, mode=off.",
                  'ERROR: no recent notice contains "{text}". You can turn off its whole group '
                  "with op=set, mode=off."),
    "no_rule": ('ERROR: không có luật riêng nào khớp "{text}".',
                'ERROR: no special rule matches "{text}".'),
    "no_change": ("ERROR: không thấy thay đổi này, hoặc nó đã được hoàn tác.",
                  "ERROR: that change is gone or already undone."),
    "disk": ("ERROR: chưa mở được file luật nên chưa đổi gì, thử lại sau ít phút.",
             "ERROR: the rules file cannot be opened, so nothing changed. Try again soon."),
    "same": ("Đang như vậy sẵn rồi, không đổi gì.", "It is already set that way; nothing changed."),
    "undo_id": ("mã hoàn tác", "undo id"),
    "modes": ("Các nhóm tin:", "Groups:"),
    "rules": ("Luật riêng:", "Special rules:"),
    "changes": ("Thay đổi gần đây:", "Recent changes:"),
    "owner": ("bạn đặt", "set by you"),
    "core": ("NAOTA tự đặt", "set by NAOTA"),
    "default": ("mặc định", "default"),
    "mute": ("lọc", "filtered"),
    "always": ("luôn báo", "always rings"),
    "dropped": ("đã bỏ {n} tin", "{n} dropped"),
    "more": ("và {n} mục nữa", "and {n} more"),
    "phone": ("Điện thoại hôm nay đã rung {today} lần, ngân sách ngày {budget} "
              "(0 là không giới hạn).",
              "The phone rang {today} times today, daily budget {budget} (0 means no limit)."),
    "broken": ("Không đọc được file luật nên đang dùng các mức mặc định. File cũ vẫn được giữ.",
               "The rules file cannot be read, so the defaults apply. The old file is kept."),
}
# No choice of language yet at that point, so both.
NOT_READY = "ERROR: phần thông báo chưa sẵn sàng. / Notices are not ready yet."


def _connected():
    """The app's desk, asked for on every call: this file may be loaded again at any time."""
    try:
        from notice_desk import desk
        return desk.current()
    except Exception:  # the package is missing or half installed
        return None


def _say(desk, name: str, **values) -> str:
    return desk.say(*_WORDS[name]).format(**values)


def _done(desk, change: dict | None) -> str:
    if change is None:
        return _say(desk, "same")
    return f"{change['text']} ({_say(desk, 'undo_id')}: {change['id']})"


def _listed(desk, title: str, entries: list, line) -> list[str]:
    if not entries:
        return []
    lines = [_say(desk, title), *("- " + line(entry) for entry in entries[:SHOWN])]
    if len(entries) > SHOWN:
        lines.append("- " + _say(desk, "more", n=len(entries) - SHOWN))
    return lines


def _status(desk, args: dict) -> str:
    view, stats = desk.rules.view(), desk.phone.stats()
    lines = [_say(desk, "broken")] if view["broken"] else []
    lines.append(_say(desk, "modes"))
    for row in view["groups"]:
        extra = "; " + _say(desk, "dropped", n=row["dropped"]) if row["dropped"] else ""
        lines.append(f"- {row['name']} [{row['group']}]: {row['mode']} "
                     f"({_say(desk, row['set_by'])}{extra})")
    lines += _listed(desk, "rules", view["rules"], lambda rule: (
        f"\"{rule['label'] or rule['sig']}\": {_say(desk, rule['rule'])} "
        f"({_say(desk, rule['set_by'])})"))
    lines += _listed(desk, "changes", view["changes"], lambda change: (
        change["text"] if change["undone"] else _done(desk, change)))
    lines.append(_say(desk, "phone", today=stats["today"], budget=stats["budget"]))
    return "\n".join(lines)


def _set(desk, args: dict) -> str:
    groups = desk.rules.find_groups(args["group"])
    if len(groups) != 1:
        names = {row["group"]: row["name"] for row in desk.rules.view()["groups"]}
        return _say(desk, "many_groups" if groups else "bad_group",
                    list=", ".join(f"{names[group]} [{group}]" for group in groups or GROUPS))
    if args["mode"] not in MODES:
        return _say(desk, "bad_mode", list=", ".join(MODES))
    return _done(desk, desk.rules.set_group(groups[0], args["mode"], reason="chat"))


def _mute(desk, args: dict) -> str:
    from notice_desk.rules import find_message, kind_of
    message = find_message(args["text"], desk.recent())
    if message is None:
        return _say(desk, "no_notice", text=args["text"])
    return _done(desk, desk.rules.set_rule("|".join(kind_of(message)), "mute",
                                           str(message.get("title") or ""), reason="chat"))


def _unmute(desk, args: dict) -> str:
    changes = desk.rules.clear_rules(args["text"], reason="chat")
    return ("\n".join(_done(desk, change) for change in changes)
            or _say(desk, "no_rule", text=args["text"]))


def _undo(desk, args: dict) -> str:
    try:
        return desk.rules.undo(args["id"])["text"]
    except LookupError:
        return _say(desk, "no_change")


_OPS = {"status": _status, "set": _set, "mute": _mute, "unmute": _unmute, "undo": _undo}


def _run(args: dict) -> str:
    desk = _connected()
    if desk is None:
        return NOT_READY
    args = {name: " ".join(str((args or {}).get(name) or "").split())
            for name in SCHEMA["properties"]}
    op, args["mode"] = args["op"].lower(), args["mode"].lower()
    if op not in _OPS:
        return _say(desk, "bad_op")
    if op in ("mute", "unmute") and not any(map(str.isalpha, args["text"])):
        return _say(desk, "no_text")
    try:
        return _OPS[op](desk, args)
    except OSError:
        return _say(desk, "disk")


async def naota_notify(args, ctx=None) -> str:
    # Off the event loop: the inbox and the rules file live on disk.
    return await asyncio.to_thread(_run, args)


def register(ctx) -> None:
    ctx.register_tool("naota_notify", DESCRIPTION, naota_notify, schema=SCHEMA,
                      min_mode="safe", emoji="🔔")
