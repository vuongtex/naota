"""Hold a bot reply whose price was never seen in the shop's own sources (radar weapon 4, part A).

A customer bot that says "this one is 350k" when the price list says 450k costs the shop real
money: the customer screenshots the message and holds the shop to it. The grounding block
(chatbot_grounding.py) tells the model to answer from the documents, yet a model can still write
a number from memory, mix two rows or round a price, and the reply reads just as sure of itself.

So, when the owner turns it on for a bot (`price_check` on the bot record, OFF by default,
because it changes how the bot answers), every money amount in a finished reply is compared with
what the bot really had in front of it during that turn:

  - the bot's whole prompt (Agent file, owner rules, the documents found, the customer profile),
  - what its tools returned in this turn (a POS product lookup, a price sheet, a document read),
  - the recent messages of the chat (a price said before, an amount the customer typed).

An amount counts as seen when it equals a number in those sources, a whole multiple of one (2 x
450k = 900k), or such a multiple plus one more number (900k + 30k shipping). Anything else is "unseen": the reply
is not sent, it is kept as a draft on the conversation for the owner to approve or edit, and the
owner is told which amounts could not be found.

What it never does:

  - It never changes the reply text. The owner sees exactly what the bot wanted to send.
  - It never calls a model, so it costs nothing per message.
  - It reads only amounts that look like money (a currency mark or unit: d, VND, k, nghin,
    trieu, tr, $), so phone numbers, order codes and quantities are not taken for prices.

Tool results are kept in memory only, bounded, for the bot turn that read them (as
order_receipt.py does). Learned from respond.io's AI answer checks (idea only, no code).
"""

from __future__ import annotations

import os
import re
import threading
import time
import unicodedata
from collections import deque
from typing import Any, Awaitable, Callable, Iterable, List, Optional

SWITCH_KEY = 'price_check'
MAX_KEPT = 200  # tool results held for bot turns, all bots together
RESULT_CHARS = 200_000  # characters of one tool result that are read for numbers
MAX_SOURCE_AMOUNTS = 3000  # distinct numbers kept from one turn's sources
MAX_SUM_LINES = 10  # lines of one reply added up when checking its total
MAX_MULTIPLE = 20  # "2 x 450k" up to 20 items is still a seen price
MIN_AMOUNT = 1000  # under 1,000 VND is not a price in this sense
SHOWN_MAX = 3  # unseen amounts named in the owner's note

_lock = threading.Lock()
_kept: deque = deque(maxlen=MAX_KEPT)

# One number as people write it: 450.000 / 1,250,000 / 450000 / 1,5 / 1.2
_NUMBER = r'\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?'
# Units after a number that make it money. Order matters: longer words first.
_UNIT = r'trieu|tr|cu|nghin|ngan|ng|k|vnd|dong|d|usd'
# "1tr2" = 1,200,000 and "2tr5" = 2,500,000: a million followed by tenths of it.
_MILLION_TAIL = re.compile(r'(?<![\w.,])(\d{1,4})\s*(?:tr|trieu|cu)\s*(\d{1,3})(?!\w|[.,]\d)')
_AMOUNT = re.compile(
    r'(?<![\w.,])(?P<cur>\$\s*)?(?P<num>' + _NUMBER + r')\s*(?P<unit>' + _UNIT + r')?(?![a-z0-9])'
)
_PRICE_WORD = re.compile(r'(?:gia|price|phi|ship|tong|total|thanh toan|chi con|con co)\W{0,3}$')


def _fold_char(ch: str) -> str:
    if ch in 'đĐ₫':
        return 'd'
    base = unicodedata.normalize('NFD', ch)[:1].lower()
    return base if len(base) == 1 else ch


def _fold(text: Any) -> tuple:
    """(text in NFC, the same lower case without Vietnamese marks), one character for one, so
    "đồng", "triệu", "₫" read like "dong", "trieu", "d" and a match points back at the words."""
    shown = unicodedata.normalize('NFC', str(text or ''))
    return shown, ''.join(_fold_char(ch) for ch in shown)


def _number_value(raw: str) -> Optional[float]:
    """450.000 -> 450000, 1,250,000 -> 1250000, 1,5 -> 1.5, 1.2 -> 1.2."""
    s = raw.strip()
    grouped = re.fullmatch(r'\d{1,3}(?:([.,])\d{3})+(?:[.,]\d+)?', s)
    if grouped:
        sep = grouped.group(1)
        head = s
        tail = ''
        last = max(s.rfind('.'), s.rfind(','))
        # A different mark at the end is the decimal part: 1.250.000,5 or 1,250,000.5
        if last > 0 and s[last] != sep and not s[last + 1 :].count(sep):
            head, tail = s[:last], s[last + 1 :]
        digits = re.sub(r'[.,]', '', head)
        try:
            return float(digits + ('.' + tail if tail else ''))
        except ValueError:
            return None
    try:
        return float(s.replace(',', '.'))
    except ValueError:
        return None


_SCALE = {
    'trieu': 1_000_000,
    'tr': 1_000_000,
    'cu': 1_000_000,
    'nghin': 1000,
    'ngan': 1000,
    'ng': 1000,
    'k': 1000,
}


def _scan(text: Any) -> List[tuple]:
    """(value in VND, has a money unit, text before it, the words as written) for each number."""
    shown_text, folded = _fold(text)
    found = []
    taken = []
    for m in _MILLION_TAIL.finditer(folded):
        head, tail = m.group(1), m.group(2)
        value = int(head) * 1_000_000 + int(tail) * 10 ** (6 - len(tail))
        before = folded[max(0, m.start() - 16) : m.start()]
        found.append((m.start(), value, True, before, shown_text[m.start() : m.end()]))
        taken.append((m.start(), m.end()))
    for m in _AMOUNT.finditer(folded):
        if any(a <= m.start() < b for a, b in taken):
            continue
        number = _number_value(m.group('num'))
        if number is None:
            continue
        unit = m.group('unit') or ''
        if m.group('cur') or unit == 'usd':
            continue  # foreign money is outside this check; it is never held for it
        value = number * _SCALE.get(unit, 1)
        before = folded[max(0, m.start() - 16) : m.start()]
        found.append(
            (m.start(), int(round(value)), bool(unit), before, shown_text[m.start() : m.end()])
        )
    return [item[1:] for item in sorted(found)]


def reply_amounts(text: Any) -> List[tuple]:
    """Money amounts a reply states, as (value, words as written), first seen first.

    A bare number counts only when it is grouped in thousands right after a price word
    ("giá 450.000"); otherwise it needs a unit, so "2 cái", "size 39" and phone numbers stay out."""
    out, seen = [], set()
    for value, has_unit, before, shown in _scan(text):
        if value < MIN_AMOUNT:
            continue
        digits = re.sub(r'\D', '', shown)
        if not has_unit:
            grouped = bool(re.search(r'\d[.,]\d{3}', shown))
            if not grouped or not _PRICE_WORD.search(before):
                continue
        elif len(digits) >= 9 and digits.startswith('0'):
            continue  # a phone number with a stray "d" after it
        if value not in seen:
            seen.add(value)
            out.append((value, shown.strip()))
    return out


def source_amounts(texts: Iterable[Any]) -> set:
    """Every number in the turn's sources, read generously.

    A bare number under 100,000 also counts in thousands: price sheets often write "450" in a column
    headed "giá (nghìn)". Generous on this side only makes the check let more through, never hold more."""
    out: set = set()
    for text in texts:
        for value, has_unit, _before, _shown in _scan(str(text or '')[:RESULT_CHARS]):
            if value <= 0:
                continue
            out.add(value)
            if not has_unit and value < 100_000:
                out.add(value * 1000)
            if len(out) >= MAX_SOURCE_AMOUNTS:
                return out
    return out


def unseen(reply: Any, sources: Iterable[Any], seen: Optional[set] = None) -> List[tuple]:
    """Amounts of `reply` not found in `sources` (texts) nor in `seen` (numbers), as (value, words)."""
    known = set(seen or ()) | source_amounts(sources)
    stated = reply_amounts(reply)
    if not stated:
        return []
    multiples = set()
    for value in known:
        for q in range(1, MAX_MULTIPLE + 1):
            multiples.add(value * q)
    # Lines the reply itself lists, each one a known amount: their total is arithmetic, not a new price.
    lines = [value for value, _shown in stated if value in multiples][:MAX_SUM_LINES]
    totals = {0}
    for line in lines:
        totals |= {total + line for total in totals}
    out = []
    for value, shown in stated:
        if value in multiples or value in totals:
            continue
        if any((value - part) in known for part in multiples if part < value):
            continue
        out.append((value, shown))
    return out


# ---------------------------------------------------------------- what tools returned in a bot turn
def _turn() -> dict:
    try:
        import turn_context

        return turn_context.current() or {}
    except Exception:  # noqa: BLE001 - the record must never cost the tool its result
        return {}


def _note(result: Any) -> None:
    turn = _turn()
    bot = str(turn.get('bot_id') or '')
    if not bot:
        return
    remember(
        bot, turn.get('chat_id'), source_amounts([result if isinstance(result, str) else repr(result)])
    )


def remember(bot_id: Any, chat_id: Any, numbers: set) -> None:
    """Count `numbers` as seen by this bot's turn in this chat."""
    if not numbers:
        return
    with _lock:
        _kept.append(
            {
                'at': time.time(),
                'bot_id': str(bot_id or ''),
                'chat_id': str(chat_id or ''),
                'numbers': set(numbers),
            }
        )


def take(bot_id: Any, chat_id: Any, since: float) -> set:
    """Numbers the tools of a bot's turn returned in `chat_id` since `since`, and forget them."""
    bot, chat = str(bot_id or ''), str(chat_id or '')
    out: set = set()
    rest = []
    with _lock:
        for e in _kept:
            if e['bot_id'] == bot and e['chat_id'] == chat and e['at'] >= since:
                out |= e['numbers']
            else:
                rest.append(e)
        _kept.clear()
        _kept.extend(rest)
    return out


def seen_in_turn(bot_id: Any, chat_id: Any, since: float) -> set:
    """The same numbers as `take`, left in place."""
    bot, chat = str(bot_id or ''), str(chat_id or '')
    out: set = set()
    with _lock:
        for e in _kept:
            if e['bot_id'] == bot and e['chat_id'] == chat and e['at'] >= since:
                out |= e['numbers']
    return out


def wrap(call: Callable[[Any], Awaitable[Any]]) -> Callable[[Any], Awaitable[Any]]:
    """A route's `call` that notes the numbers its result holds. The result goes back untouched."""

    async def _call(args):
        result = await call(args)
        try:
            _note(result)
        except Exception:  # noqa: BLE001
            pass
        return result

    return _call


# ---------------------------------------------------------------- the switch and the owner's note
def allowed() -> bool:
    """`NAOTA_PRICE_CHECK=0` turns the check off for every bot of this machine."""
    return str(os.environ.get('NAOTA_PRICE_CHECK', '1')).strip().lower() not in {
        '0',
        'false',
        'off',
    }


def on(bot: Optional[dict]) -> bool:
    return allowed() and bool((bot or {}).get(SWITCH_KEY))


def owner_note(amounts: List[tuple], customer: str = '') -> str:
    """Bell text: which amounts were not found, and that the reply waits as a draft."""
    import localefmt

    shown = ', '.join(words for _value, words in amounts[:SHOWN_MAX])
    if len(amounts) > SHOWN_MAX:
        shown += ', ...'
    who = str(customer or '').strip()[:60]
    return localefmt.chu(
        f'Bot định báo giá {shown}'
        + (f' cho {who}' if who else '')
        + ' nhưng không thấy số này trong tài liệu, công cụ hay tin nhắn trước. '
        'Câu trả lời đang chờ bạn duyệt trong Hộp thư.',
        f'The bot was about to quote {shown}'
        + (f' to {who}' if who else '')
        + ' but this number is not in its documents, tools or earlier messages. '
        'The reply is waiting for your approval in the Inbox.',
    )
