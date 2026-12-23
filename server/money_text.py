"""Read prices in dong and US dollars out of text, and write them back.

A price is the tuple (amount, currency): currency is "VND", "USD", or "" for a
threshold typed as a bare number. Misreading something as a cheap price sends a
false alert, so whatever looks like a count, a code or a screen size is dropped.
"""
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

MAX_DIGITS = 15
LOOK_BACK = 17        # "999 999 999 999 " and the character before it

_NUMBER = r"[0-9]+(?:[.,][0-9]+)*"
_GAP = r"[^\S\n]?"
_WON = r"(?:đồng(?!\s+(?:hồ|phục|xu|nghiệp|đội|hành|bộ|minh|hạng|hương|thau))|đ|₫|vnđ|vnd)(?!\w)"
# Group 6 lets a sign sit on the next line, as pages with one tag per piece have it.
_PRICE = re.compile(
    rf"(?:(?<![^\W\d_])(us)?(\$)\s?|(?<![0-9])(?<![0-9]\s)(₫)\s?|(?<![\w.,$])(?<![0-9]/))({_NUMBER})"
    rf"(?:{_GAP}(?:(tỷ|tỉ|triệu|tr|nghìn|ngàn|k)(?=đ(?!\w)|[^đ]|\Z)(?![^\W\d_đ])|{_WON}|(usd|\$(?!\s?[0-9]))(?!\w))"
    rf"|(?P<below>\s{_WON}))?", re.I)
_HAS_WON = re.compile(_GAP + _WON, re.I)
# What may follow a "triệu": "3tr7", "2 triệu rưỡi", "2 triệu 500 nghìn".
_TAIL = re.compile(rf"([0-9]{{1,3}})(?![\w]|[.,][0-9])|{_GAP}(rưỡi)(?!\w)"
                   rf"|{_GAP}([0-9]{{1,3}}){_GAP}(?:nghìn|ngàn|k)(?!\w)"
                   r"|[^\S\n]([0-9])(?![.,]?[0-9])(?!\s?[\w%])", re.I)
_BIG_TAIL = re.compile(rf"{_GAP}({_NUMBER}){_GAP}(?:triệu|tr)(?!\w)", re.I)
_COUNTED = re.compile(
    r"\+|[^\S\n]?(?:lượt|view|người|khách|đơn|đánh giá|nhận xét|bình luận|review|rating|follow|like|"
    r"sub|sold|đã bán|sản phẩm đã|lần|theo dõi|thích|download|tải|rpm|dpi|mah)", re.I)
_SOLD = re.compile(r"(?:đã bán|sold|đã mua|theo dõi|followers?|likes?)\s?:?\s?\(?$", re.I)
_CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]*-$")
_SCREEN = re.compile(r"inch|tivi|\btv\b|màn hình|monitor|display|[uqf]hd|led\b|hdr|camera|webcam|video|"
                     r"quay|phim|phân giải|resolution|fps|\bhz|hdmi|laptop|đầu thu|máy chiếu", re.I)
_PRICED = re.compile(r"giá|chỉ|còn|phí|ship|only|price|from|từ", re.I)
_OTHER_DOLLAR = re.compile(r"\s?(?:aud|cad|sgd|hkd|nzd|twd)(?!\w)", re.I)
_SPACED = re.compile(r"(?<![\w.,])([0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})*)[ \u00a0\u202f]$")
_GROUPED = re.compile(r"([1-9][0-9]{0,2}(?:([.,])[0-9]{3})(?:\2[0-9]{3})*)(?:(?!\2)[.,]([0-9]{1,2}))?")
_PLAIN = re.compile(r"(0|[1-9][0-9]*)(?:[.,]([0-9]{1,3}))?")
_SCALE = {"tỷ": 10**9, "tỉ": 10**9, "triệu": 10**6, "tr": 10**6, "nghìn": 1000, "ngàn": 1000, "k": 1000}


def _number(token, decimals_first=False):
    """Value of a written number, or None when it is a date, a phone number, a version."""
    if len(token) > MAX_DIGITS + 7:
        return None
    grouped = None if decimals_first else _GROUPED.fullmatch(token)
    if grouped:
        whole, cents = re.sub(r"[.,]", "", grouped.group(1)), grouped.group(3)
    else:
        plain = _PLAIN.fullmatch(token)
        if plain is None:
            return _number(token) if decimals_first else None
        whole, cents = plain.group(1), plain.group(2)
    return None if len(whole) > MAX_DIGITS else Decimal(f"{whole}.{cents or 0}")


def _is_screen_size(text, m):
    """"4K" on a TV page is sharpness; "kẹo 5k" is money."""
    if m.group(4) not in ("2", "4", "5", "6", "8", "16") or m.group(5) not in ("k", "K"):
        return False
    near = max(0, m.start() - 60)
    start = max(text.rfind("\n", near, m.start()) + 1, near)
    stop = text.find("\n", m.end(), m.end() + 60)
    around = text[start:stop if stop >= 0 else m.end() + 60]
    if _SCREEN.search(around):
        return True
    return m.group(5) == "K" and m.group(4) in ("2", "4", "8") and not _PRICED.search(around)


def _read(text, m, strict):
    """(amount, currency, end) for one match, or None."""
    token, unit, end = m.group(4), (m.group(5) or "").lower(), m.end()
    if m.group(2) or m.group(6):
        amount = _number(token)
        if amount is None or _OTHER_DOLLAR.match(text, end) or re.match(r"(?!us)[^\W\d_]", text[end:end + 2], re.I):
            return None
        return amount * (_SCALE["k"] if unit == "k" else 1), "USD", end
    before = text[max(0, m.start() - LOOK_BACK):m.start()]
    if not unit:
        if m.group("below") and not _GROUPED.fullmatch(token):
            return None
        spaced = _SPACED.search(before) if re.fullmatch(r"[0-9]{3}", token) else None
        if spaced:                    # "1 690 000 đ"
            token = re.sub(r"\s", "", spaced.group(1)) + token
        if len(token) < 4 and re.match(r"\sđ\.\s?[^\W\d_]", text[m.end(4):end + 3], re.I):
            return None               # a street: "12 Đ. Lê Lợi"
        amount = _number(token)
        return None if amount is None else (amount, "VND", end)
    if strict and (_SOLD.search(before) or _CODE.search(before)):
        return None
    big = _SCALE[unit] >= 10**6
    amount = _number(token, decimals_first=big)
    if amount is None:
        return None
    amount *= _SCALE[unit]
    if _SCALE[unit] == 10**9:
        tail = _BIG_TAIL.match(text, end)
        if tail:
            amount, end = amount + (_number(tail.group(1), True) or 0) * 10**6, tail.end()
    elif big:
        tail = _TAIL.match(text, end)
        if tail:
            digits, half, thousands, single = tail.groups()
            digits = digits or single
            amount += (Decimal(f"0.{digits}") * 10**6 if digits else 500000 if half
                       else int(thousands) * 1000)
            end = tail.end()
    won = _HAS_WON.match(text, end)
    if not won and text[end:end + 1].isalnum() or strict and (
            _COUNTED.match(text, end) or _is_screen_size(text, m)):
        return None
    return amount, "VND", won.end() if won else end


def prices_in(text, strict=True):
    """Every price of a text in reading order, as (amount, currency, start, end)."""
    text = unicodedata.normalize("NFC", text or "")
    found, done = [], 0
    for m in _PRICE.finditer(text):
        if m.start() < done or m.lastindex == 4 and not m.group("below") \
                and not (m.group(2) or m.group(3)) and m.end() == m.end(4):
            continue
        price = _read(text, m, strict)
        if price:
            done = price[2]
            found.append((price[0], price[1], m.start(), done))
    return found


def read_threshold(typed):
    """The price level an owner typed, or None when it cannot be read as one level."""
    typed = unicodedata.normalize("NFC", str(typed or "")).strip()
    if len(typed) > 200:
        return None
    bare = _number(re.sub(r"(?<=[0-9])[ \u00a0\u202f](?=[0-9]{3})", "", typed))
    if bare is not None:
        return (bare, "") if bare > 0 else None
    typed = re.sub(r"(?<=[0-9])\s*đô(?:\s?la)?(?:\s?mỹ)?$", " USD", typed, flags=re.I)
    prices = {(amount, currency) for amount, currency, _, _ in prices_in(typed, strict=False)}
    if len(prices) != 1:
        return None
    price = prices.pop()
    return price if price[0] > 0 else None


def lowest_below(text, level):
    """Lowest price of a text strictly under the level, or None. Never dong against dollars."""
    amount, currency = level
    fits = [(a, c) for a, c, _, _ in prices_in(text) if 0 < a < amount and currency in ("", c)]
    return min(fits) if fits else None


def write_price(price, found=None):
    """"2.390.000đ" or "$1,049.90". A bare threshold takes the currency of the price found."""
    amount, currency = price
    if (currency or (found or ("", ""))[1]) == "USD":
        return f"${amount:,.2f}"
    whole = int(Decimal(amount).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return f"{whole:,}".replace(",", ".") + "đ"
