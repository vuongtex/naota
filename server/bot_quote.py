"""Exact money totals for customer bots, on every brain and at every access level.

A model adds in its head and is sometimes a few thousand off. So it never adds: when a reply needs
a computed amount it writes one marker with the prices, quantities, discounts and delivery fee it
read, `[[TINH_TIEN {...}]]`. Naota works the sum out in whole đồng and asks the model again with
the result (`chatbot_runtime.compose_reply`). A text marker instead of a tool, because a bot at the
default level has no tools and some brains cannot be given any.

Each price must stand in the bot's own sources, never only in the customer's words, or the sum is
refused and the model is told why. `loose` finds the amounts of a finished reply that came from
nowhere, so a sum done in the head is caught too."""

from __future__ import annotations

import json
import re
from fractions import Fraction
from typing import Any, Iterable, List, Optional

import price_check

MAX_LINES = 60
_OPEN = re.compile(r'(?:`{1,3}\w*\s*)?\[\[\s*TINH[ _-]?TIEN\s*:?\s*', re.IGNORECASE)
_CLOSE = re.compile(r'\s*\]{0,2}\s*`{0,3}')
_CHUNK = 1_500  # characters read at once: price_check keeps a limited count of numbers per call
_TOTAL_WORD = re.compile(
    r'(?:tong|thanh toan|tat ca|\bhet\b|\bcong\b|phai tra|can tra|total|altogether)[^.!?\n]{0,60}$'
)

PROMPT_HINT = """
## Money sums

Never add, multiply or take a percentage yourself. When your answer needs an amount not written as it is in your
documents, tools or this chat (a total, several pieces, a discount), answer with ONLY this line; Naota does the sum
and asks you again with the exact result:
[[TINH_TIEN {"lines":[{"item":"Áo A","price":150000,"qty":2,"off":"10%"}],"off":20000,"ship":30000}]]
price: of one piece, exactly as your source states it for that quantity. off: a discount from your source, "10%" or
đồng; on a line per piece, outside for the whole order; "off_max" caps a percentage. ship: delivery fee, 0 when free.
Leave out what does not apply or you do not know. Item, quantity or price unclear: ask the customer, never guess.
"""


class QuoteError(ValueError):
    """What the model has to put right, in words it can act on."""


def pick(text: Any) -> tuple:
    """(the request as a dict, {} when unreadable, None without a marker; the text minus markers)."""
    source = str(text or '')
    request = None
    kept = []
    at = 0
    while (opening := _OPEN.search(source, at)) is not None:
        kept.append(source[at : opening.start()])
        try:
            value, end = json.JSONDecoder().raw_decode(source, opening.end())
        except ValueError:
            value = {}
            close = source.find(']]', opening.end())
            end = close if close >= 0 else len(source)
        if request is None:
            request = value if isinstance(value, dict) else {}
        at = _CLOSE.match(source, end).end()
    kept.append(source[at:])
    return request, (''.join(kept).strip() if request is not None else source)


# ---------------------------------------------------------------- the sum
def _half_up(value: Fraction) -> int:
    return int(value + Fraction(1, 2))  # never negative here


def money(raw: Any, what: str) -> int:
    """Whole đồng from 150000, "150.000đ" or "150k"."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        value = Fraction(str(raw))
    else:
        found = price_check._scan(str(raw or ''))
        if len(found) != 1:
            raise QuoteError(f'{what}: "{raw}" không phải một số tiền')
        value = Fraction(found[0][0])
    if value < 0 or value.denominator != 1:
        raise QuoteError(f'{what}: "{raw}" không phải một số tiền chẵn đồng')
    return int(value)


def _quantity(raw: Any, item: str) -> Fraction:
    try:
        qty = Fraction(str(1 if raw is None else raw).strip().replace(',', '.'))
    except (ValueError, ZeroDivisionError):
        qty = Fraction(0)
    if not 0 < qty <= 100_000:
        raise QuoteError(f'{item}: số lượng "{raw}" không hợp lệ')
    return qty


def _percent(raw: Any) -> Optional[Fraction]:
    text = str(raw).strip()
    if not text.endswith('%'):
        return None
    try:
        share = Fraction(text[:-1].strip().replace(',', '.'))
    except (ValueError, ZeroDivisionError):
        share = Fraction(-1)
    if not 0 <= share <= 100:
        raise QuoteError(f'mức giảm "{raw}" không hợp lệ')
    return share


def _cut(rule: dict, amount: int, pieces: Fraction, what: str, used: list) -> int:
    """How much `rule`'s discount takes off `amount`. Numbers it relies on are added to `used`."""
    raw = rule.get('off')
    if raw in (None, '', 0, '0'):
        return 0
    share = _percent(raw)
    if share is None:
        each = money(raw, f'{what}: giảm giá')
        used.append((each, f'mức giảm {vnd(each)}'))
        cut = _half_up(each * pieces)
    else:
        used.append((share, f'mức giảm {raw}'))
        cut = _half_up(amount * share / 100)
        if rule.get('off_max') not in (None, ''):
            most = money(rule['off_max'], f'{what}: giảm tối đa')
            used.append((most, f'mức giảm tối đa {vnd(most)}'))
            cut = min(cut, most)
    if cut > amount:
        raise QuoteError(f'{what}: giảm nhiều hơn số tiền')
    return cut


def vnd(amount: int) -> str:
    return f'{amount:,}'.replace(',', '.') + 'đ'


def calculate(request: dict) -> dict:
    """{'rows': [sentence], 'total', 'amounts': every number worked out, 'used': [(number, words)],
    'prices': [(item, price)]}. Raises QuoteError when something is missing or makes no sense."""
    lines = request.get('lines')
    if not isinstance(lines, list) or not lines or len(lines) > MAX_LINES:
        raise QuoteError('thiếu "lines": danh sách món, mỗi món có item, price, qty')
    rows, amounts, used, prices = [], set(), [], []
    goods = 0
    for line in lines:
        if not isinstance(line, dict):
            raise QuoteError('mỗi món trong "lines" phải có item, price, qty')
        item = ' '.join(str(line.get('item') or '').split())[:120] or 'món'
        price = money(line.get('price'), item)
        qty = _quantity(line.get('qty'), item)
        used.append((price, f'giá {vnd(price)} của "{item}"'))
        prices.append((item, price))
        full = _half_up(price * qty)
        cut = _cut(line, full, qty, item, used)
        shown = str(qty.numerator) if qty.denominator == 1 else f'{float(qty):g}'.replace('.', ',')
        row = f'{item}: {shown} x {vnd(price)} = {vnd(full)}'
        if cut:
            row += f', giảm {vnd(cut)}, còn {vnd(full - cut)}'
        rows.append(row)
        amounts |= {price, full, cut, full - cut}
        goods += full - cut
    total = goods
    order_cut = _cut(request, goods, Fraction(1), 'cả đơn', used)
    if len(lines) > 1 or order_cut:
        rows.append(f'tiền hàng: {vnd(goods)}')
    if order_cut:
        total -= order_cut
        rows.append(f'giảm cả đơn {vnd(order_cut)}, còn {vnd(total)}')
        amounts |= {order_cut, total}
    if request.get('ship') in (None, ''):
        rows.append(f'TỔNG CHƯA GỒM PHÍ GIAO: {vnd(total)}')
    else:
        ship = money(request['ship'], 'phí giao')
        if ship:
            used.append((ship, f'phí giao {vnd(ship)}'))
        total += ship
        rows.append(f'phí giao: {vnd(ship)}')
        rows.append(f'TỔNG PHẢI TRẢ: {vnd(total)}')
        amounts.add(ship)
    amounts |= {goods, total}
    return dict(rows=rows, total=total, amounts=amounts - {0}, used=used, prices=prices)


# ---------------------------------------------------------------- where the numbers come from
def numbers_in(texts: Iterable[Any]) -> set:
    """Every number written in `texts`."""
    found: set = set()
    for text in texts:
        block: List[str] = []
        size = 0
        for line in [*str(text or '').splitlines(), None]:
            if line is None or size + len(line) > _CHUNK:
                found |= price_check.source_amounts(['\n'.join(block)])
                block, size = [], 0
            if line is not None:
                block.append(line)
                size += len(line) + 1
    return found


def _words(text: str) -> set:
    return set(re.findall(r'[a-z0-9]+', price_check._fold(text)[1]))


def _other_price(item: str, price: int, texts: Iterable[Any]) -> str:
    """The source line naming `item` with amounts none of which is `price`, or ''."""
    wanted = _words(item)
    against = ''
    for text in texts:
        for line in str(text or '').splitlines():
            if not wanted or not wanted <= _words(line):
                continue
            stated = {value for value, unit, _before, _shown in price_check._scan(line) if unit}
            stated |= {value for value in price_check.source_amounts([line]) if value >= 1000}
            if price in stated:
                return ''
            if stated and not against:
                against = ' '.join(line.split())[:200]
    return against


def answer(request: dict, texts: list, numbers: set, doubted: set, trusted: bool = False) -> tuple:
    """(model-only note for the next pass, amounts worked out) for one marker.

    `texts` are the bot's sources, `numbers` what its tools returned. `doubted` remembers a price
    questioned once because the item's own line states another: named again, it stands (a price by
    quantity is often on a line of its own). `trusted`: a full-access bot also reads with tools
    Naota cannot see, so a number missing from the sources is accepted."""
    try:
        result = calculate(request)
        known = numbers | numbers_in(texts)
        missing = [words for value, words in result['used'] if value not in known]
        if missing and not trusted:
            raise QuoteError(
                'không thấy ' + ', '.join(missing[:5]) + ' trong tài liệu, công cụ hay lời của shop'
            )
        for item, price in result['prices']:
            line = '' if (item, price) in doubted else _other_price(item, price, texts)
            if line:
                doubted.add((item, price))
                raise QuoteError(f'"{item}" giá {vnd(price)} khác dòng này trong tài liệu: {line}')
    except QuoteError as problem:
        return (
            f'[Ghi chú của Naota: chưa tính được tiền, {problem}. Xem lại nguồn rồi viết lại dòng '
            'TINH_TIEN cho đúng; không có thông tin thì hỏi khách hoặc nói chưa rõ, không tự tính.]',
            set(),
        )
    return (
        '[Ghi chú của Naota: đã tính xong cho tin dưới đây, khách chưa thấy gì. Trả lời khách và '
        'dùng ĐÚNG các số này, không tính lại, không nhắc tới ghi chú: ' + '; '.join(result['rows'])
        + '.]',
        result['amounts'],
    )


# ---------------------------------------------------------------- sums done in the head
def loose(reply: Any, known: set, said_by_customer: set) -> tuple:
    """(amounts to ask about once, amounts that may not go out) as [(value, words)].

    The first: found neither in the sources nor in a sum of Naota, or a total only the customer
    stated. The second: those stated as a total, by nobody at all."""
    folded = price_check._fold(reply)[1]
    ask, stop = [], []
    for value, shown in price_check.reply_amounts(reply):
        if value in known:
            continue
        at = folded.find(price_check._fold(shown)[1])
        as_total = bool(_TOTAL_WORD.search(folded[max(0, at - 80) : at]))
        if value in said_by_customer and not as_total:
            continue
        ask.append((value, shown))
        if as_total and value not in said_by_customer:
            stop.append((value, shown))
    return ask, stop


def press(amounts: List[tuple]) -> str:
    """Model-only note sending back a reply whose amounts came from nowhere."""
    shown = ', '.join(words for _value, words in amounts[:5])
    return (
        f'[Ghi chú của Naota: câu trả lời vừa rồi có {shown} không thấy trong nguồn nào, nên chưa '
        'gửi cho khách. Đó là số tự tính thì viết dòng TINH_TIEN để Naota tính. Là giá thì chỉ dùng '
        'giá có trong nguồn; không có thì nói chưa rõ. Trả lời lại tin dưới đây.]'
    )
