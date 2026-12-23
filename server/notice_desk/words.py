"""Everything a person reads, as (Vietnamese, English) pairs.

`say` comes from the app: it takes such a pair and returns the sentence for the interface.
"""
from __future__ import annotations

from typing import Callable

Say = Callable[[str, str], str]

GROUP_NAMES = {
    "job": ("Kết quả việc", "Job results"),
    "reminder": ("Nhắc lịch", "Reminders"),
    "question": ("Câu hỏi chờ bạn", "Questions for you"),
    "agent": ("Trợ lý chủ động", "Assistants reaching out"),
    "suggest": ("Gợi ý của trợ lý", "Assistant suggestions"),
    "team": ("Nhóm làm việc", "Teams"),
    "incident": ("Sự cố", "Incidents"),
    "connection": ("Kết nối và đăng nhập", "Connections and sign-in"),
    "chatbot": ("Chatbot và khách", "Chatbot and customers"),
    "cost": ("Chi phí", "Costs"),
    "update": ("Cập nhật", "Updates"),
    "answer": ("Câu trả lời chat", "Chat answers"),
    "other": ("Khác", "Other"),
}
MODE_NAMES = {
    "all": ("Tất cả", "Everything"),
    "important": ("Đáng chú ý trở lên", "Important and up"),
    "urgent": ("Chỉ tin khẩn", "Urgent only"),
    "off": ("Tắt", "Off"),
}
_LINES = {
    "group": ('Em vừa chuyển nhóm {name} từ {old} sang {new}.{why}',
              'I moved the group {name} from {old} to {new}.{why}'),
    "group_kept": ('{who} giữ nhóm "{name}" ở mức "{new}", kể cả tin khẩn{why}.',
                   '{who} kept "{name}" at "{new}", urgent notices included{why}.'),
    "group_owned": ('{who} giữ nhóm "{name}" ở mức "{new}", từ nay đó là lựa chọn của bạn{why}.',
                    '{who} kept "{name}" at "{new}", from now on as your own choice{why}.'),
    "mute": ('Em sẽ lọc các tin kiểu "{name}".{why}',
             'I will filter notices like "{name}".{why}'),
    "always": ('Em sẽ luôn báo các tin kiểu "{name}".{why}',
               'I will always ring for notices like "{name}".{why}'),
    "": ('Em bỏ luật riêng cho các tin kiểu "{name}".{why}',
         'I removed the rule for notices like "{name}".{why}'),
    "hint": (" Muốn trả lại như cũ thì bấm Hoàn tác trong bộ lọc ở chuông.",
             " To go back, press Undo in the bell's filter."),
    "undone_group": ('Đã hoàn tác: nhóm "{name}" trở về "{old}".',
                     'Undone: "{name}" is back to "{old}".'),
    "undone_mute": ('Đã hoàn tác: loại tin "{name}" lại vào Đã lọc.',
                    'Undone: notices like "{name}" are filtered again.'),
    "undone_always": ('Đã hoàn tác: loại tin "{name}" lại luôn được báo.',
                      'Undone: notices like "{name}" always ring again.'),
    "undone_": ('Đã hoàn tác: loại tin "{name}" không còn luật riêng.',
                'Undone: notices like "{name}" have no special rule now.'),
    "owner": ("Bạn đã", "You"),
    "core": ("NAOTA đã tự", "NAOTA"),
    "digest": ("{total} tin đáng xem trong chuông", "{total} notices worth a look in the bell"),
    "digest_one": ("1 tin đáng xem trong chuông", "1 notice worth a look in the bell"),
}
# Reasons are stored as a code plus figures, so old changes follow the language of the day.
_REASONS = {
    "not_needed": ("Bạn bấm Không cần báo.", "You pressed Not needed."),
    "needed": ("Bạn bấm Nên báo lên một tin đã lọc.", "You pressed Needed on a filtered notice."),
    "chat": ("Bạn nói trong chat.", "You said so in chat."),
    "disliked": ("Điểm phản hồi của nhóm là {0} (nhiều tin bạn thấy không cần).",
                 "The group's feedback score is {0} (many notices you found unneeded)."),
    "liked": ("Bạn đánh giá tốt {0} điểm trên các tin đã lọc của nhóm.",
              "You rated the group's filtered notices {0} points up."),
    "streak": ("{0} lần gần nhất tin này báo lên điện thoại, bạn đều không mở.",
               "You did not open the last {0} of these on your phone."),
    "unopened": ("Bạn chỉ mở {1}/{0} lần tin này báo lên điện thoại.",
                 "You opened only {1} of {0} of these on your phone."),
}


def group_name(group: str, say: Say) -> str:
    return say(*GROUP_NAMES[group])


def _why(reason: str, say: Say) -> str:
    code, *figures = reason.split(":")
    if code in _REASONS:
        try:
            return " " + say(*_REASONS[code]).format(*figures)
        except IndexError:
            return ""
    # An earlier version or a caller may have stored a sentence; a bare code helps nobody.
    return " " + reason.strip() if " " in reason.strip() else ""


def describe(change: dict, say: Say) -> str:
    """One plain sentence: what changed, why, and where to undo it."""
    old, new, is_group = change["from"], change["to"], change["kind"] == "group"
    if is_group:
        name = group_name(change["target"], say)
        line = "group" if old != new else "group_kept" if new == "off" else "group_owned"
        old, new = say(*MODE_NAMES[old]), say(*MODE_NAMES[new])
    else:
        name, line = change["label"] or change["target"].partition("|")[2], new
    if change["undone"]:
        line = "undone_" + ("group" if is_group else old)
        return say(*_LINES[line]).format(name=name, old=old)
    who = say(*_LINES["core" if change.get("set_by") == "core" else "owner"])
    text = say(*_LINES[line]).format(
        who=who, name=name, old=old, new=new, why=_why(change["reason"], say))
    return text + say(*_LINES["hint"])


def digest_text(counts: dict[str, int], say: Say) -> tuple[str, str]:
    total = sum(counts.values())
    title = say(*_LINES["digest" if total > 1 else "digest_one"]).format(total=total)
    ranked = sorted(counts.items(), key=lambda item: -item[1])
    return title, ", ".join(f"{group_name(group, say)} {count}" for group, count in ranked)
