"""Turn one AI reply into the few short messages a person would send.

Also the single place that knows what each chat channel can carry.
Pure functions: no files, no network, no sleeping.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MARK = "[TACH_TIN]"
MAX_BUBBLES = 4  # H14: customers get up to four today
MIN_PAUSE, MAX_PAUSE = 1.2, 1.2  # seconds; one steady pause, as in 1.177.0
READ_SPEED = 18  # characters per second

# Models misspell the mark (accents, escapes, spaces); a customer must never see it.
_CORE = r"\\?\[\s*T(?:A\u0301?|\u00c1)CH\s*\\?[_\s-]\s*TIN\s*\\?\]"
# Emphasis around a standalone mark goes with it; "**a**[TACH_TIN]**b**" keeps its stars.
_MARK_RE = re.compile(rf"(?<!\S)([*_`]{{1,3}}){_CORE}\1(?!\S)|{_CORE}", re.IGNORECASE)
_PUBLIC_THREADS = ("cmt:", "igc:")  # comments: one question gets one public reply


@dataclass(frozen=True)
class Traits:
    """What a channel can do. `safe_len` is in wire_len() units."""
    splits: bool
    safe_len: int
    markup: str = "plain"  # "plain" | "zalo" | "telegram"
    styles: tuple[str, ...] = ()


_CHANNELS = {
    "zalo_personal": Traits(True, 1500, "zalo", ("bold", "italic", "color")),  # as in 1.177.0
    "zalo_oa": Traits(True, 1900),
    "messenger": Traits(True, 1900),  # H15: sent whole today
    "telegram": Traits(True, 3500, "telegram", ("bold", "italic")),
}
_UNKNOWN = Traits(False, min(t.safe_len for t in _CHANNELS.values()))


@dataclass(frozen=True)
class Bubble:
    text: str
    pause: float  # seconds to wait before sending this one


def traits(channel: str) -> Traits:
    return _CHANNELS.get(channel, _UNKNOWN)


def wire_len(text: str) -> int:
    """Length in UTF-16 units: an emoji counts as two, as strict channels count it."""
    return sum(2 if ch > "\uffff" else 1 for ch in text)


def _visible(text: str) -> bool:
    # isprintable() also rejects zero-width characters, which would send as a blank bubble.
    return any(ch.isprintable() and not ch.isspace() for ch in text)


def _parts(text: str) -> list[str]:
    pieces, start = [], 0
    for mark in _MARK_RE.finditer(text):
        pieces.append(text[start:mark.start()])
        start = mark.end()
    if not start:
        return [text]  # no mark: not one character may change
    return [p.strip() for p in (*pieces, text[start:]) if _visible(p)]


def replace_marks(text: str, replacement: str) -> str:
    """Swap every mark for `replacement`; nothing else changes, not even spaces around it."""
    return _MARK_RE.sub(lambda _: replacement, text)


def as_block(text: str) -> str:
    """The reply as one text, for storage and for channels that do not split."""
    return "\n\n".join(_parts(text))


@dataclass(frozen=True)
class Route:
    """Where one reply goes. Use the same Route to brief the AI and to send."""
    channel: str
    thread_id: str
    allowed: bool  # the bot's own split_messages rule

    @property
    def splits(self) -> bool:
        public = str(self.thread_id or "").startswith(_PUBLIC_THREADS)
        return bool(self.allowed) and not public and traits(self.channel).splits

    def ai_note(self) -> str:
        """Text to add to the bot's instructions; empty when replies are not split."""
        if not self.splits:
            return ""
        return (
            f"Nhắn như người thật: câu trả lời có nhiều ý (đáp, giá, hỏi lại) thì đặt {MARK} "
            f"giữa hai ý, mỗi ý thành một tin riêng, tối đa {MAX_BUBBLES} tin. "
            "Chỉ một ý, hoặc danh sách cần đọc liền, thì để một tin, không dùng dấu. "
            "Dòng trống không tách tin. Không đặt dấu ở đầu, ở cuối hay giữa câu, "
            "không nhắc tới dấu này với khách."
        )

    def bubbles(self, text: str) -> list[Bubble]:
        """Messages to send, in order. Empty when there is nothing to say."""
        parts = _parts(text) if self.splits else [as_block(text)]
        while len(parts) > MAX_BUBBLES:
            # Join the shortest neighbours so no bubble turns into a wall of text.
            i = min(range(len(parts) - 1), key=lambda k: len(parts[k]) + len(parts[k + 1]))
            parts[i:i + 2] = ["\n\n".join(parts[i:i + 2])]
        out: list[Bubble] = []
        for part in filter(_visible, parts):
            # Long enough for the customer to finish the previous bubble.
            read = len(out[-1].text) / READ_SPEED if out else 0.0
            out.append(Bubble(part, min(MAX_PAUSE, max(MIN_PAUSE, read)) if out else 0.0))
        return out


def cut_long(text: str, limit: int) -> list[str]:
    """Cut at a paragraph, line, sentence or space; inside a word only if it exceeds limit."""
    out = []
    while wire_len(text) > limit:
        room = used = 0
        while (used := used + wire_len(text[room])) <= limit:
            room += 1
        at = max(1, room)
        # The first three only count in the second half, or they would make tiny messages.
        for pattern, floor in ((r"\n\s*\n", room // 2), (r"\n", room // 2),
                               (r"(?<=[.!?\u2026])\s", room // 2), (r"\s", 0)):
            spots = [m.start() for m in re.finditer(pattern, text[:room + 1])]
            if spots and spots[-1] > floor:
                at = spots[-1]
                break
        out.append(text[:at].rstrip())
        text = text[at:].lstrip()
    return [p for p in (*out, text) if _visible(p)]
