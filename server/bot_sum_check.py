"""Is an amount in a finished bot reply backed by the shop's sources, or plain arithmetic on them?

`bot_quote` lets Naota do the sums, but a model often adds in its head anyway. A correct sum must go out
untouched; only a wrong or invented one may be sent back. So this module redoes what the reply says it did:
price times quantity, the lines of an order added up, a percentage off, a deposit, what is left to pay. An
amount reached that way, to the đồng, is fine. Nothing here calls a model or reads a file."""

from __future__ import annotations

import re
import unicodedata
from fractions import Fraction
from itertools import product as combinations
from typing import Any, Iterable, List

import price_check

_TOTAL = re.compile(
    r'(?:tong|thanh toan|tat ca|\bhet\b|\bcong\b|phai tra|can tra|total|altogether)[^.!?\n]{0,60}$'
)
_MINUS = re.compile(
    r'\b(?:giam|tru|bot|coc|chuyen|nhan|tam ung|dat truoc|tra truoc|voucher|uu dai|tiet kiem|discount|deposit)\b'
)
_SHIP = re.compile(r'\b(?:ship|giao|van chuyen|cod|delivery)\b')
_NOT_ADDED = re.compile(r'\b(?:chua|khong tinh|khong gom|rieng|tinh sau|not included)\b')
# "Đơn trên 500k freeship": a condition, not a line of this order.
_ASIDE = re.compile(r'\b(?:từ|trên|dưới|nếu|hơn|tối thiểu|đơn hàng nào|over|from|if)\b')
_CLAUSE_END = re.compile(r'(?<!\d),|,(?!\d)|[;\n!?+=•()]|\.(?!\d)|\s(?:va|voi|and)\s')
_QTY = re.compile(
    r'(?<![\w.,/-])(?P<head>(?:size|sz|so|co|ma|gia|ngay|thang|thu|no|mau|chi)\s*[:.]?\s*)?[x*×]?\s*'
    r'(?P<num>\d{1,3}(?:[.,]\d{1,2})?)(?![\d.,]*\d)\s*'
    r'(?P<unit>k|tr|trieu|cu|nghin|ngan|ng|d|vnd|dong|h|g|gio|phut|cm|mm|m|ml|tuoi|thang|ngay|nam|%|:|/)?(?![a-z])'
)
_WORD_QTY = {
    'một': 1, 'hai': 2, 'ba': 3, 'bốn': 4, 'năm': 5, 'sáu': 6, 'bảy': 7, 'tám': 8, 'chín': 9,
    'mười': 10, 'đôi': 2, 'cặp': 2,
}  # fmt: skip
# "1.500 sản phẩm", "100k lượt xem": a count, not money.
_COUNTED = re.compile(
    r'\s*(?:follow\w*|theo doi|luot|view\w*|sub\w*|like\w*|nguoi|khach|don hang|danh gia|thanh vien|hoc vien'
    r'|km|m2|calo|kcal|mah)\b'
)
_COUNTED_BARE = re.compile(r'\s*(?:cai|chiec|san pham|mau|don|suat|kg|gram|g|ml|lit|cuon|hop|goi|diem|trang)\b')
_PERCENT = re.compile(r'(\d+(?:[.,]\d+)?)\s*%')
_DULL = {
    'gia', 'dong', 'vnd', 'mot', 'chiec', 'cai', 'da', 'em', 'chi', 'anh', 'ben', 'cua', 'la', 'va', 'cho',
    'khach', 'co', 'nha', 'nhe', 'shop', 'ban', 'con', 'moi', 'minh', 'bao', 'nhieu', 'tong', 'het',
}  # fmt: skip
_LINE_CHARS = 400
_MAX_TRIES = 20_000


class _Spot:
    """One amount written in the reply."""

    __slots__ = ('at', 'value', 'shown', 'total', 'clause', 'spoken', 'ok', 'used', 'derived')

    def __init__(self, at, value, shown):
        self.at, self.value, self.shown = at, value, shown
        self.total = self.ok = self.used = self.derived = False
        self.clause = self.spoken = ''


def _spots(reply: Any) -> List[_Spot]:
    shown_text, folded = price_check._fold(reply)
    ends = [0] + [m.end() for m in _CLAUSE_END.finditer(folded)] + [len(folded)]
    found = []
    for value, shown in price_check.reply_amounts(reply):
        words = price_check._fold(shown)[1]
        bare = not re.search(r'[a-z]', words)
        for hit in re.finditer(r'(?<![\w.,])' + re.escape(words) + r'(?![a-z0-9])', folded):
            after = folded[hit.end() :]
            if words.endswith('d') and not bare:
                pass  # "đ" is always money
            elif _COUNTED.match(after) or (bare and _COUNTED_BARE.match(after)):
                continue
            spot = _Spot(hit.start(), value, shown)
            spot.total = bool(_TOTAL.search(folded[max(0, hit.start() - 80) : hit.start()]))
            begin = max(e for e in ends if e <= hit.start())
            end = min(e for e in ends if e >= hit.end())
            spot.clause = folded[begin:end]
            spot.spoken = unicodedata.normalize('NFC', shown_text[begin:end]).lower()
            found.append(spot)
    return sorted(found, key=lambda spot: spot.at)


def _digits(folded: str) -> set:
    found = set()
    for hit in _QTY.finditer(folded):
        if hit.group('head') or hit.group('unit'):
            continue
        number = Fraction(hit.group('num').replace(',', '.'))
        if 0 < number <= 1000:
            found.add(number)
    return found


def _spoken(text: str) -> set:
    words = re.findall(r'\w+', unicodedata.normalize('NFC', str(text or '')).lower())
    return {Fraction(_WORD_QTY[word]) for word in words if word in _WORD_QTY}


def _whole(number: Fraction) -> set:
    return {int(number), int(number + Fraction(1, 2))}


def _item_words(folded: str) -> set:
    return {w for w in re.findall(r'[a-z]{2,}', folded) if w not in _DULL}


def prices_of(texts: Iterable[Any], context: str) -> set:
    """Prices on the source lines about the goods named in `context`."""
    about = _item_words(price_check._fold(context)[1])
    lines = []
    for text in texts:
        for line in str(text or '').splitlines():
            if not re.search(r'\d', line) or len(line) > _LINE_CHARS:
                continue
            folded = price_check._fold(line)[1]
            item = _item_words(re.split(r'\d', folded, maxsplit=1)[0])
            shared = len(_item_words(folded) & about)
            if shared:
                lines.append((shared, bool(item) and item <= about, line))
    most = max((shared for shared, _all, _line in lines), default=0)
    found: set = set()
    for shared, all_named, line in lines:
        if all_named or shared == most:
            found |= {value for value in price_check.source_amounts([line]) if value >= 1000}
    return found


def _times(spot: _Spot, alone: bool, asked: set, texts: list) -> set:
    """How many pieces the line of `spot` may stand for."""
    if spot.derived:
        return {Fraction(1)}
    written = _digits(spot.clause)
    if written:
        # "Combo 3 áo 450k": the source names the same count next to the price, so it is included.
        for text in texts:
            for line in str(text or '').splitlines():
                if len(line) <= _LINE_CHARS and spot.value in price_check.source_amounts([line]):
                    if written & _digits(price_check._fold(line)[1]):
                        return written | {Fraction(1)}
        return written
    counts = {Fraction(1)} | _spoken(spot.spoken)
    return counts | asked if alone else counts


def _adds_up(target: _Spot, lines: List[_Spot], reply: str, asked: set, texts: list) -> bool:
    if not lines or len(lines) > 12:
        return False
    goods = [s for s in lines if not _SHIP.search(s.clause) and not _MINUS.search(s.clause)]
    choices = []
    for spot in lines:
        if _MINUS.search(spot.clause):
            choices.append({Fraction(-1)})
        elif _SHIP.search(spot.clause):
            left_out = {Fraction(0)} if _NOT_ADDED.search(reply) else set()
            choices.append({Fraction(1)} | left_out)
        else:
            choices.append(_times(spot, len(goods) == 1, asked, texts))
    for tries, counts in enumerate(combinations(*choices)):
        if tries > _MAX_TRIES:
            return False
        if target.value in _whole(sum(n * s.value for n, s in zip(counts, lines))):
            return True
    return False


def _reached(spot: _Spot, spots: List[_Spot], folded: str, asked: str, units: set, texts: list, cuts: set):
    """The spots `spot` was worked out from, or None when no arithmetic of the reply gives it."""
    good = [s for s in spots if s.ok and s is not spot]
    order = _digits(price_check._fold(asked)[1]) | _spoken(asked)
    counts = order | _digits(folded) | _spoken(spot.spoken)
    values = units | {s.value for s in good}
    from_value = lambda value: [s for s in good if s.value == value]  # noqa: E731
    for value in values:
        for count in counts:
            if count > 1 and (spot.value in _whole(value * count) or spot.value * count == value):
                return from_value(value)
        for cut in cuts:
            part = value * cut / 100
            if spot.value in _whole(part) | _whole(value - part):
                return [] if spot.value in _whole(part) else from_value(value)
    for less in good:
        if _MINUS.search(less.clause) and spot.value + less.value in values:
            return from_value(spot.value + less.value) + [less]
    free = [s for s in good if not s.used and not _ASIDE.search(s.spoken)]
    for lines in ([s for s in free if s.at < spot.at], [s for s in free if s.at > spot.at]):
        if _adds_up(spot, lines, folded, order, texts):
            return lines
    return None


def unbacked(
    reply: Any, known: set, by_customer: set, asked: str = '', texts: Iterable[Any] = (), recent: Iterable[Any] = ()
) -> List[tuple]:
    """Amounts of `reply` neither stated by a source nor following from one, as (value, words, is a total).

    `known`: every number of the sources. `by_customer`: numbers only the customer wrote; repeating one is
    fine, presenting it as a total is not. `texts`: the sources nearest to this question. `recent`: the shop's
    last messages, whose prices count for "lấy 3 cái nha"."""
    spots = _spots(reply)
    for spot in spots:
        spot.ok = spot.value in known or (spot.value in by_customer and not spot.total)
    if all(spot.ok for spot in spots):
        return []
    texts, folded = list(texts), price_check._fold(reply)[1]
    units = prices_of(texts, f'{asked}\n{reply}')
    units |= {value for text in recent for value, _shown in price_check.reply_amounts(text)}
    allowed = {m.group(1).replace(',', '.') for text in texts for m in _PERCENT.finditer(str(text or ''))}
    cuts = {Fraction(p.group(1).replace(',', '.')) for p in _PERCENT.finditer(folded)
            if p.group(1).replace(',', '.') in allowed}  # fmt: skip
    moved = True
    while moved:
        moved = False
        for spot in spots:
            if spot.ok:
                continue
            origin = _reached(spot, spots, folded, asked, units, texts, cuts)
            if origin is not None:
                spot.ok = spot.derived = moved = True
                for source in origin:
                    source.used = True
    left, seen = [], set()
    for spot in spots:
        if not spot.ok and spot.value not in seen:
            seen.add(spot.value)
            left.append((spot.value, spot.shown, spot.total and spot.value not in by_customer))
    return left
