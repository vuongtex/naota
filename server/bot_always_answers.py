"""A customer in a private chat always gets an answer, unless the owner asked the bot to keep quiet.

An Agent can hand a message to the owner with [BAO_CHU] or NAOTA_NEED_HUMAN. Naota used to send the
customer nothing whenever [BAO_CHU] appeared, even with a finished answer written in front of it and
even on a bot whose "keep quiet and tell me" tick was off. Seen in the field: a menu with its
pictures and an answer about opening hours went into the owner's bell, and the customer waited.

Now what the Agent wrote for the customer is always sent, and the note still reaches the owner. When
the Agent wrote only the note, silence is the owner's choice (`escalate_private`, off by default):
with it off the customer gets a short line saying the shop is checking (`holding_text` on the bot, the
owner may reword it), once per `REPEAT_S` in a chat.

Personal Zalo carries the owner's own name and friends write there, so it never gets the holding line.
"""

from __future__ import annotations

import re
import time
from typing import Any, Optional

import bot_split
import localefmt

FIELD = 'holding_text'
TEXT_MAX = 300  # characters
REPEAT_S = 600  # the same chat is not told "we are checking" again sooner than this
_KEPT_MAX = 2000

_MARKERS = re.compile(r'\[(?:BAO_CHU|IM_LANG)\]', re.I)
_OWNER_MARK = re.compile(r'\[BAO_CHU\]', re.I)
# A line meant for the owner, whichever side of the marker: "HỎI TÈO: ...", "Khách hỏi ...".
_OWNER_LINE = re.compile(
    r'^\s*(?:hỏi\s+[^:\n]{1,24}:|báo\s+[^:\n]{1,24}:|sự kiện\s*:|ghi chú[^:\n]{0,20}:'
    r'|khách(?:\s+hàng)?\s+(?:hỏi|xin|muốn|gửi|cần|nhắn|đòi|phàn nàn|yêu cầu)\b'
    r'|the customer\b|customer (?:asks|wants|needs)\b|note\s*:)',
    re.I,
)
# Agent files label their notes in capitals: "ĐẶT BÀN: ...", "KHIẾU NẠI: ...".
_OWNER_LABEL = re.compile(r'^\s*[A-ZÀ-ỸĐ][A-ZÀ-ỸĐ0-9 ]{2,30}:')
# After the marker a line is the customer's only when it talks to them ("[BAO_CHU] Dạ em ghi lại ...").
_TO_CUSTOMER = re.compile(
    r'^\s*(?:(?:dạ|vâng|chào|xin chào|cảm ơn|xin lỗi|em chào|em xin|em cảm ơn'
    r'|hi|hello|thanks|thank you|sorry|yes|sure)\b|!\[)',
    re.I,
)
_told: dict = {}  # (bot id, chat id) -> when the holding line was last sent


def is_private(meta: Optional[dict]) -> bool:
    return str((meta or {}).get('chat_type') or 'private') == 'private'


def may_hold(cfg: Optional[dict]) -> bool:
    """May the bot say "we are checking"? Not when the owner asked for silence (`_bao_chu`)."""
    return not (cfg or {}).get('_bao_chu')


def clean_text(value: Any) -> str:
    return ' '.join(str(value or '').split())[:TEXT_MAX]


def default_text() -> str:
    return localefmt.chu(
        'Dạ em nhận được rồi ạ. Em hỏi lại cho chắc rồi trả lời mình ngay nha.',
        'Thanks, I have your message. Let me check and get right back to you.',
    )


def _customer_lines(part: str, talking: bool) -> tuple:
    """(the lines of `part` meant for the customer, still talking to them). `talking` says whether an
    unmarked line counts: yes before the owner's marker, only once the Agent addressed them after it."""
    kept = []
    for line in part.splitlines():
        if _OWNER_LABEL.match(line) or _OWNER_LINE.match(line):
            talking = False
        elif _TO_CUSTOMER.match(line):
            talking = True
        if talking:
            kept.append(line)
    return '\n'.join(kept).strip(), talking


def for_customer(reply: Any) -> str:
    """What the Agent wrote for the customer in an answer that also carries a marker."""
    text = str(reply or '')
    mark = _OWNER_MARK.search(text)
    sides = [(text[: mark.start()], True), (text[mark.end() :], False)] if mark else [(text, True)]
    kept = []
    for side, talking in sides:
        for part in _MARKERS.sub('', side).split(bot_split.SPLIT_MARK):
            words, talking = _customer_lines(part.strip(), talking)
            if words:
                kept.append(words)
    return bot_split.SPLIT_MARK.join(kept)


def holding_line(
    cfg: Optional[dict], channel: str, chat_id: Any, now: Optional[float] = None, note: bool = True
) -> str:
    """The "we are checking" line for this chat, '' when it was sent lately or does not fit the channel.
    `note=False` only reads it (a trial must not count as told)."""
    if channel == 'zalo_personal':
        return ''
    moment = time.time() if now is None else float(now)
    key = (str((cfg or {}).get('id') or ''), str(chat_id or ''))
    last = _told.get(key)
    if note and last is not None and moment - last < REPEAT_S:
        return ''
    if note:
        if len(_told) >= _KEPT_MAX:
            _told.clear()
        _told[key] = moment
    return clean_text((cfg or {}).get(FIELD)) or default_text()
