"""Holds a reply that names a price the bot has not seen anywhere in this turn."""
import json
import math
import os
import re
import threading
import unicodedata
from collections import deque

from bot_text import as_dict, as_text, one_line
from bot_words import say

FLOOR = 1000              # smaller amounts are never a price here
READ_LIMIT = 1_000_000    # characters of one source; past it we let the reply go
CALLS_KEPT = 400
TRIPLES_UP_TO = 1000      # distinct seen prices for which three-item sums are tried
SET_LIMIT = 20_000        # sums held one by one; past it a row of bits is cheaper
BIT_LIMIT = 50_000_000
QTY_FREE, QTY_LIMIT = 20, 999

_NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2}(?!\d))?|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)|\d+(?:[.,]\d+)?"
_END = r"(?![^\W_])"
# Words that may follow a price; anything else means the number counts things.
_AFTER_OK = (r"(?=\s*(?:\Z|[^\w\s]|\n|(?:ạ|a|nha|nhé|nhe|thôi|thoi|ngạn|rồi|roi|luôn|luon|và|va|hoặc|hoac|hay|là|la|thì|thi|"
             r"cho|chưa|chua|nếu|neu|cộng|cong|đến|den|tới|toi|ship|mỗi|moi|một|mot|anh|chị|chi|em|bạn|ban|mình|minh|"
             r"đồng|dong|nữa|nua|trở|tro|đã|da|nhưng|nhung|với|voi|vì|vi|chẵn|chan|rưỡi|ruoi)(?![^\W_])))")
_MONEY = re.compile(
    rf"(?<![^\W_])(?<![\d][.,])(?<!\+)(?P<pre>(?:₫|vnđ|vnd|đ)\s?)?(?P<num>{_NUM})\s?(?:"
    rf"(?:(?P<step>trăm|tram|chục|chuc)\s?)?(?:"
    rf"(?P<big>tỷ|tỉ|triệu|trieu|tr|củ(?={_END}){_AFTER_OK}|cu(?={_END}){_AFTER_OK})"
    rf"|(?P<kilo>nghìn|nghin|ngàn|ngan|k))"
    rf"(?:(?P<tail>\d{{1,3}})(?!\d|[.,]\d)(?P<tailk>\s?(?:nghìn|nghin|ngàn|ngan|k){_END})?{_END}"
    rf"|\s(?P<half>rưỡi|ruoi){_END}"
    rf"|(?(big)\s(?P<far>\d{{1,3}})(?!\d|[.,]\d|\s?(?:tỷ|tỉ|tr|củ|₫|đ|vnd))(?P<fark>\s?(?:nghìn|nghin|ngàn|ngan|k){_END})?{_END}|(?!))|{_END})"
    rf"|(?P<unit>₫|đồng|dong|vnđ|vnd|đ|d){_END})?", re.I)
_FOREIGN = r"(?:us\$|\$|€|£|¥|₩|฿|(?:usdt?|euros?|eur|gbp|yen|yên|jpy|rmb|cny|krw|thb|sgd|aud|cad|won|baht|kip|dollars?|đô|do la|tệ|nhân dân tệ|bảng anh)(?![^\W_]))"
_FOREIGN_AFTER = re.compile(r"\s?(?:la )?" + _FOREIGN, re.I)
_FOREIGN_BEFORE = re.compile(r"(?:\$|€|£|¥|₩|฿|(?<![^\W_])(?:usdt?|eur|gbp|jpy|cny|rmb|krw|thb|sgd|aud|cad))\s?\Z", re.I)
_COUNTED = re.compile(r"\s?(?:lượt|luot|follow\w*|người|nguoi|views?|likes?|subs?|bước|chữ|ký tự|token|mah|uhd|km)" + _END, re.I)
_NOT_K = re.compile(r"(?:tivi|tv|màn hình|man hinh|độ phân giải|video|camera|quay|phim|chuẩn|vàng|vang|gold)\s*\Z", re.I)
_CODE_BEFORE = re.compile(r"(?:(?<![^\W_])(?:mã|ma)(?: đơn| don| số| so| hàng| hang)?|#)\s*:?\s*\Z", re.I)
_CUE = re.compile(
    r"(?<![^\W_])(?:giá|gia|phí|phi|ship|tiền|tien|tổng|tong|tổng cộng|tong cong|cọc|coc|thanh toán|thanh toan|giảm còn|giam con|chỉ còn|chi con)"
    r"(?: (?:là|la|khoảng|khoang|chỉ|chi|tầm|tam|hết|het|bán|ban|đơn|don|của \w+ \w+))*\s?:?\s*\Z", re.I)
_SOURCE_NOT = re.compile(
    r"\s?(?:%|kg|g|gr|gram|cm|mm|m|m2|ml|l|lít|h|giờ|gio|phút|phut|ngày|ngay|tháng|thang|năm|nam|tuổi|tuoi|đôi|doi|cái|cai|"
    r"chiếc|chiec|hộp|hop|bộ|bo|đơn|don|sản phẩm|người|nguoi|lần|lan|món|mon|w|v|inch|gb|tb)" + _END, re.I)
_SOURCE_NOT_BEFORE = re.compile(r"(?<![^\W_])(?:size|cỡ|co|số|so|mã|ma|sl|số lượng|tầng|lầu)\s*:?\s*\Z", re.I)
_HEAD_K = re.compile(r"(?<!\d)(?<!\d )(?:nghìn|nghin|ngàn|ngan)(?: đồng| dong|\s?đ|\s?vnd)?" + _END + r"|\(k\)|000\s?(?:đ|đồng|vnd)\)|[x×]\s?1[.,]?000", re.I)
_HEAD_M = re.compile(r"(?<!\d)(?<!\d )(?:triệu|trieu|tr)\s?(?:đồng|dong|đ|vnd)" + _END, re.I)
_PERCENT = re.compile(r"(?<!\d)(\d{1,2})\s?%")
_WORD_QTY = {"hai": 2, "đôi": 2, "cặp": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8,
             "chín": 9, "mười": 10, "chục": 10, "tá": 12}
_QTY = re.compile(r"(?<![^\W_])(?<!\d[.,])(\d{1,3})(?![.,]?\d)|(?<![^\W_])(" + "|".join(_WORD_QTY) + ")" + _END, re.I)
_QTY_AFTER = re.compile(r"\s*(?:/ ?\w+ ?)?(?:[x×*]|nhân|sl:?|,? ?số lượng:?)\s*(\d{1,3})" + _END, re.I)
# Sums nobody listed are believed only in a sentence that says things are put together:
# with 30 known prices a random number is some sum of three more than half the time.
_TOGETHER = re.compile(r"(?<![^\W_])(?:tổng|tong|cộng|cong|cả|ca|gộp|gop|kèm|kem|gồm|gom|ship|phí|phi|thanh toán|thanh toan|hết|het|combo|total|altogether|(và|va|với|voi|thêm|them|and|plus|with))(?![^\W_])", re.I)
_SPLIT = re.compile(r"[.,]")


def enabled(bot, env=None):
    """The owner turns it on per bot; the operator can turn it off for the machine."""
    if as_text((os.environ if env is None else env).get("NAOTA_PRICE_CHECK")).strip().lower() in ("0", "false", "off"):
        return False
    return as_dict(bot).get("price_check") is True


def _readings(number):
    """(whole, decimal) values of a written number; either can be None."""
    if re.search(r"[ \u00a0\u202f]", number):
        return int(re.sub(r"\D", "", number)), None
    parts = _SPLIT.split(number)
    if len(parts) == 1:
        return int(number), None
    if all(len(p) == 3 for p in parts[1:]):
        return int("".join(parts)), float(".".join(parts)) if len(parts) == 2 else None
    if len(parts) == 2:
        return None, float(".".join(parts))
    return int("".join(parts[:-1])), None


def _amounts(found):
    """Every amount in dong these characters can mean."""
    whole, decimal = _readings(found["num"])
    big, kilo = (found["big"] or "").lower(), found["kilo"]
    if not big and not kilo:
        return {whole} if whole is not None else {int(decimal)}
    base = 1000 if kilo else 10 ** 9 if big in ("tỷ", "tỉ") else 10 ** 6
    step = {"t": 100, "c": 10}.get((found["step"] or " ")[0].lower(), 1)
    values = {round(v * base * step) for v in (whole, decimal) if v is not None}
    tail, with_k = found["tail"] or found["far"], found["tailk"] or found["fark"]
    if found["half"]:
        return {v + base * step // 2 for v in values}
    if tail:
        part = int(tail) * 1000 if with_k else int(tail) * base // 10 ** len(tail)
        longer = {v + part for v in values}
        # "3 trieu 2 cai": the far number may be a quantity, keep both readings.
        return longer if found["tail"] else longer | values
    return values


def _is_phone(number):
    digits = re.sub(r"\D", "", number)
    return (len(digits) > 1 and digits[0] == "0" and not re.match(r"0[.,]", number)) or bool(re.fullmatch(r"84\d{9}", number))


class _Token:
    __slots__ = ("start", "end", "text", "values")

    def __init__(self, start, end, text, values):
        self.start, self.end, self.text, self.values = start, end, text, values


def _scan(text):
    """Yield (match, start, is it money) for every number that is not foreign money or a phone."""
    at = 0
    while True:
        found = _MONEY.search(text, at)
        if not found:
            return
        at, start = found.end(), found.start()
        before = text[max(0, start - 30):start]
        if (_FOREIGN_AFTER.match(text, at) or _FOREIGN_AFTER.match(text, found.end("num"))
                or _FOREIGN_BEFORE.search(before)):
            continue
        if _is_phone(found["num"]):
            # "0912 345 678 d": step over the rest of the phone number as well.
            at = re.compile(r"(?:[ .\-]?\d+)*").match(text, found.end("num")).end()
            continue
        money = bool(found["big"] or found["kilo"] or found["unit"] or found["pre"])
        if money and _COUNTED.match(text, at):
            continue
        if found["kilo"] and found["kilo"].lower() == "k" and _NOT_K.search(before):
            continue
        yield found, start, money


def _in_reply(text):
    """Money the bot says, in order."""
    tokens = []
    for found, start, money in _scan(text):
        before, number, end = text[max(0, start - 40):start], found["num"], found.end()
        if money and (found["unit"] or found["pre"]) and number.isdigit() and _CODE_BEFORE.search(before):
            continue
        if not money:
            whole = _readings(number)[0]
            sure = (whole and whole >= FLOOR and whole % 100 == 0 and _CUE.search(before)
                    and re.compile(_AFTER_OK, re.I).match(text, end))
            if not sure:
                continue
        values = {v for v in _amounts(found) if v >= FLOOR}
        if values:
            if found["far"] and not found["fark"]:
                end = found.end("big")
            tokens.append(_Token(start, end, text[start:found.end()].strip(), values))
    return tokens


class Figures:
    """Amounts read from what the bot had. maybe holds bare numbers read as thousands."""

    __slots__ = ("sure", "maybe", "percents", "cut")

    def __init__(self):
        self.sure, self.maybe, self.percents, self.cut = set(), set(), set(), False

    def read(self, text):
        text = unicodedata.normalize("NFC", re.sub(r"\\[nrt]", " ", as_text(text)))
        self.cut = self.cut or len(text) > READ_LIMIT
        text = text[:READ_LIMIT]
        head_k, head_m = bool(_HEAD_K.search(text)), bool(_HEAD_M.search(text))
        self.percents.update(int(p) for p in _PERCENT.findall(text))
        for found, start, money in _scan(text):
            if money:
                self.sure.update(v for v in _amounts(found) if v >= FLOOR)
                continue
            if len(found["num"]) > 15:
                continue
            whole, decimal = _readings(found["num"])
            if (whole or decimal or 0) >= FLOOR:
                self.sure.add(int(whole or decimal))
            if _SOURCE_NOT.match(text, found.end()) or _SOURCE_NOT_BEFORE.search(text[max(0, start - 12):start]):
                continue
            for value in (whole, decimal):
                if value and (value >= 10 or head_k) and value < 100_000:
                    self.maybe.add(round(value * 1000))
                if value and head_m and value < 100_000:
                    self.maybe.add(round(value * 1_000_000))
        return self

    def merge(self, other):
        self.sure |= other.sure
        self.maybe |= other.maybe
        self.percents |= other.percents
        self.cut = self.cut or other.cut
        return self


def _quantities(text):
    found = {int(m[1]) if m[1] else _WORD_QTY[m[2].lower()] for m in _QTY.finditer(text)}
    return {q for q in found if 2 <= q <= QTY_LIMIT}


def _is_sum(target, items, extras):
    """Is target a sum of some items (each a set of possible amounts), plus one extra or none?"""
    options = [[v for v in item if v <= target] for item in items]
    sums = {0}
    for item in options:
        sums |= {s + v for s in sums for v in item if s + v <= target}
        if len(sums) > SET_LIMIT:
            break
    else:
        return target in sums or any(target - x in sums for x in extras if x <= target)
    unit = math.gcd(target, *(v for item in options for v in item))
    if target // unit > BIT_LIMIT:
        return True  # out of reach: let it go rather than hold a right total
    size = target // unit
    reach, mask = 1, (1 << (size + 1)) - 1
    for item in options:
        now = reach
        for value in item:
            now |= reach << (value // unit)
        reach = now & mask
    if reach >> size & 1:
        return True
    return any((target - x) % unit == 0 and reach >> ((target - x) // unit) & 1
               for x in extras if x < target)


class _Checker:
    def __init__(self, reply, chat, figures):
        self.reply, self.seen = reply, figures
        self.tokens = _in_reply(reply)
        spans = "".join(" " if any(t.start <= i < t.end for t in self.tokens) else c for i, c in enumerate(reply))
        self.quantities = _quantities(spans) | set().union(*(_quantities(as_text(c)[-20_000:]) for c in chat))
        self.base = figures.sure | figures.maybe
        self.lines = figures.sure | {q * s for q in self.quantities for s in figures.sure} if len(figures.sure) < 20_000 else figures.sure

    def _together(self, token):
        """How many prices this sentence may add up: 1, 2 or 3."""
        left = [m.end() for m in re.finditer(r"[!?\n]|\.\s", self.reply[:token.start])]
        right = re.search(r"[!?\n]|\.\s", self.reply[token.end:])
        sentence = self.reply[left[-1] if left else 0:token.end + right.start() if right else None]
        return max([1] + [2 if m[1] else 3 for m in _TOGETHER.finditer(sentence)])

    def known(self, value, together=3):
        """Seen, several of one thing, or a few things in one order with a fee."""
        base = self.base
        if value in base:
            return True
        if any(value % q == 0 and value // q in base for q in self.quantities | set(range(2, QTY_FREE + 1))):
            return True
        if together < 2:
            return False
        fees = self.seen.sure
        if any(value - fee in self.lines for fee in fees if fee < value):
            return True
        if any((value - fee) % q == 0 and (value - fee) // q in base for fee in fees if fee < value for q in self.quantities):
            return True
        if together < 3 or len(self.lines) > TRIPLES_UP_TO:
            return False
        lines = sorted(v for v in self.lines if v < value)
        for i, first in enumerate(lines):
            rest = value - first
            for second in lines[i:]:
                if second >= rest:
                    break
                if rest - second in fees:
                    return True
        return False

    def _line_amounts(self, index):
        """A listed item can stand for its price, or its price times the quantity beside it."""
        token = self.tokens[index]
        left = self.tokens[index - 1].end if index else 0
        before = self.reply[left:token.start].rsplit("\n", 1)[-1]
        after = _QTY_AFTER.match(self.reply, token.end)
        amounts = {q * v for q in _quantities(before) | ({int(after[1])} if after else set()) for v in token.values}
        return token.values | amounts

    def unseen(self):
        good, waiting = {}, []
        for index, token in enumerate(self.tokens):
            together = self._together(token)
            if any(self.known(v, together) for v in token.values):
                good[index] = self._line_amounts(index)
            else:
                waiting.append(index)
        moved = bool(good)
        while moved and waiting:  # an accepted subtotal can carry the next total
            moved = False
            for index in list(waiting):
                if any(self._derived(v, good) for v in self.tokens[index].values):
                    good[index] = set(self.tokens[index].values)
                    waiting.remove(index)
                    moved = True
        names = []
        for index in waiting:
            if self.tokens[index].text not in names:
                names.append(self.tokens[index].text)
        return names

    def _derived(self, value, good):
        items = [good[i] for i in sorted(good)]
        if _is_sum(value, items, self.seen.sure):
            return True
        single = {v for i in good for v in self.tokens[i].values}
        if re.search(r"giảm|giam|trừ|tru|bớt|bot|cọc|coc|còn|con lai|trả trước", self.reply, re.I) and any(value + v in single for v in single):
            return True
        shared = {int(p) for p in _PERCENT.findall(self.reply)} & self.seen.percents
        return any(value * 100 in (v * p, v * (100 - p)) for p in shared for v in single)


def unseen_prices(bot, reply, sources, chat=(), figures=None, env=None):
    """Prices in the reply that no source explains, in the bot's own words.

    sources: list of texts, or a function returning it (called only when needed).
    chat: the customer's words and recent messages; sources too, and proof of quantities.
    figures: list of Figures the tools of this turn gave.
    """
    reply = unicodedata.normalize("NFC", as_text(reply))
    if not enabled(bot, env) or not re.search(r"\d", reply) or not _in_reply(reply):
        return []
    seen = Figures()
    chat = [as_text(c) for c in chat]
    for text in list(sources() if callable(sources) else sources) + chat:
        seen.read(text)
    for extra in figures or ():
        seen.merge(extra)
    names = _Checker(reply, chat, seen).unseen()
    return [] if seen.cut else names


def alert(customer, prices, pick):
    """Why a price is held, for the owner's bell. The bell itself names the bot."""
    more, name = len(prices) - 3, one_line(customer, 60)
    return say("price_held", pick, amounts=", ".join(prices[:3]) + (f" (+{more})" if more > 0 else ""),
               who=say("price_who", pick, name=name) if name else "")


def flatten(result):
    """Text of a tool result of any shape."""
    out, todo, left = [], [result], 200_000
    while todo and left:
        item, left = todo.pop(), left - 1
        if isinstance(item, str):
            if item.lstrip()[:1] in ("{", "["):
                try:
                    todo.append(json.loads(item))
                    continue
                except (ValueError, RecursionError):
                    pass
            out.append(item)
        elif isinstance(item, bytes):
            out.append(item.decode("utf-8", "replace"))
        elif isinstance(item, dict):
            for key, value in item.items():
                plain = value is None or isinstance(value, (str, int, float))
                out.append(f"{key}: {value}") if plain else todo.append(value)
        elif isinstance(item, (list, tuple, set, frozenset)):
            todo.extend(item)
        elif hasattr(item, "__dict__") and vars(item):
            todo.append(dict(vars(item)))
        else:
            out.append(str(item))
    return "\n".join(out)


class ToolFigures:
    """Numbers tool calls gave, kept in memory until the turn they belong to takes them."""

    def __init__(self, keep=CALLS_KEPT):
        self._lock, self._calls, self._count = threading.Lock(), deque(maxlen=keep), 0

    def mark(self):
        """Call at the start of a turn, pass the value to take()."""
        with self._lock:
            return self._count

    def note(self, owner, result):
        """owner: (bot id, chat id) of the running turn, None outside one. Never raises."""
        if not owner:
            return
        try:
            figures = Figures().read(flatten(result))
        except Exception:  # the tool's own result must never suffer from this
            return
        with self._lock:
            self._count += 1
            self._calls.append((self._count, tuple(owner), figures))

    def take(self, owner, since):
        with self._lock:
            mine = [c for c in self._calls if c[1] == tuple(owner) and c[0] > since]
            rest = [c for c in self._calls if c[1] != tuple(owner)]
            self._calls = deque(rest, maxlen=self._calls.maxlen)
        return [c[2] for c in mine]
