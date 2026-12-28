"""Hide customers' details. Only cells known to be harmless are shown; anything unfamiliar is hidden."""
import functools
import re
import unicodedata
from typing import NamedTuple

from webhook_json import is_number

MAX_NAME = 200  # as long as the longest path a rule may use
SECRET = "••••"
MAX_DOTS = 12  # imposed
_w = lambda text: frozenset(text.split())  # noqa: E731

# Three lists are looked for anywhere in a name (`_IN`), the others as whole words of it.
_SECRET_IN = _w("access_key api_key apikey authorization cookie passwd password private secret signature token")
_PERSON_IN = _w(
    "address bill_ birth buyer cccd cmnd contact customer dia_chi diachi dob email facebook first_name full_name fullname ho_ten "
    "ho_va_ten hoten hovaten id_card khach last_name mobile national_id nguoi_gui nguoi_nhan nguoinhan note passport phone receiver "
    "recipient sdt sender shipping surname telegram ten_kh tenkh viber whatsapp zalo")
_PERSON = _w("tel ten by agent assigned assignee author care cashier creator editor employee marketer mkter owner seller shipper "
             "staff user users")
_IDENTITY_IN = _w(
    "account_n account_no accountn accountno bank_account bankaccount birth cccd cmnd conversation_id conversationid dien_thoai "
    "dienthoai dob facebook fb_id fbid giay_to giayto id_card id_number mobile mst national_id passport phone psid sdt stk tai_khoan "
    "taikhoan tax_code tax_id tax_n tax_no taxcode taxid taxn taxno viber whatsapp zalo")
_IDENTITY = _w("tel card cccd citizen cmnd cmt exp identity licence license national nric passport ssn")
_IDENTITY_WITH_ID = _w("card number no personal tax")
_LINKS = _w("href link links pdf uri url urls")
_MONEY = _w("amount cod cost count discount fee fees gia luong orders paid phi price qty quantity subtotal tien total weight")
_TIME = _w("at created date inserted time updated")
_STATUS = _w("action channel event kind method state status topic type")
_TEXT = _TIME | _STATUS | _w("currency id ids platform sku test uuid version")
_NUMBER = _MONEY | _TEXT | _w("day enabled has invoice is month no number ok order page ref reference shop source store success "
                              "warehouse year")
_GOODS_LIST = _w("items lines product products variations")  # a list under one of these holds goods
_GOODS_PART = _w("option options product sku variant variation variations")  # a block of one of these is still about the goods
_GOODS_NAMES = _w("variation_info order_items line_items products_info")
_GOODS_CELL = _w("barcode brand category color colour name product size sku title unit variation")
_SECRET_IN_RECEIPT = _w("otp cvv pin pwd credential credentials")

# The look-behind keeps a megabyte without spaces from being scanned again at every letter.
_EMAIL = re.compile(r"(?<![\w.+-])([\w.+-])[\w.+-]*@([\w-]+(?:\.[\w-]+)+)")
# The address in a network error and a date like 05-12-2026 have to stay readable.
_NOT_PHONE = r"(?!(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)|\d{1,2}([-.])\d{1,2}\1\d{4}(?!\d))"
# After 84 without a plus at least nine digits must follow, or 840.000.000 of money would be hidden as a phone.
_PHONE = re.compile(r"(?=[\d+(])" + _NOT_PHONE + r"(?<![\w.])(?:84(?:[\s().-]?\d){9,12}|(?:\+84|\(?0)(?:[\s().-]{0,2}\d){7,12})(?!\w)|"
                    r"(?<!\w)\+\d(?:[\s().-]?\d){7,13}(?!\w)|(?<![\w.])\d{9,19}(?!\w)")
# A key named as one, a login after its scheme, or a value that starts the way well-known services start their keys.
_SECRET_SAID = re.compile(
    r"((?<![^\W_])(?:token|secret|password|passwd|pwd|api[_-]?key|signature|authorization|otp|cvv|mật khẩu|mat khau)[\"']?\s*[=:]\s*[\"']?)"
    r"(?:(?:bearer|basic)\s+)?[^\s\"'&,;<>]+|\b((?:bearer|basic)\s+)[\w.~+/=-]{8,}|\b(?:sk|pk|rk|nwh|ghp|whsec|xox[a-z])[-_][\w-]{12,}", re.I)
# Looking for these first spares most sentences the slow search above.
_SECRET_HINTS = ("token", "secret", "passw", "pwd", "api", "signature", "authorization", "otp", "cvv", "mật khẩu", "mat khau",
                 "bearer", "basic", "sk", "pk", "rk", "nwh", "ghp", "xox")
# Naota's own codes have no beginning to know them by, only their shape: 32 signs, capitals and small letters mixed.
_OWN_CODE_SHAPE = re.compile(r"(?<![\w-])[\w-]{32}(?![\w-])", re.A)
# In a cell that is shown, any run of seven digits may be somebody's number, unless the whole cell is a moment.
_RUN = re.compile(r"(?<!\w)\d(?:[\s().-]?\d){6,}(?!\d)", re.A)
_VN_PHONE_INSIDE = re.compile(r"(?<!\d)(?:\+?84|0)[35789]\d{8}(?!\d)", re.A)
_ISO = re.compile(r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?\s?(?:Z|[+-]\d\d:?\d\d)?)?", re.A)
_TIME_LIKE = re.compile(r"[\d\s:./+TZ-]{4,40}", re.A)
_LINK_START = re.compile(r"://|www\.", re.I)


def words_of(name):
    """Lower-case words of a cell name, whichever way they are joined."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", name))
    return [w for w in re.split(r"[_\-.\s\[\]]+", text.lower()) if w]


def _bare(name):
    """Without Vietnamese accents: what hides a cell counts with them or without, what shows it only as written."""
    text = unicodedata.normalize("NFD", name).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in text if not unicodedata.combining(c))


class _Cell(NamedTuple):
    """What the name of a cell says."""
    words: frozenset
    secret: bool = False
    person: bool = False  # also because of the word `name`, which goods have too
    person_of_goods: bool = False  # the same without `name`
    identity: bool = False
    goods_list: bool = False
    goods_part: bool = False


@functools.lru_cache(maxsize=4096)
def _known(name):
    """The same few names come back in every event of a page."""
    listed, name = words_of(name), _bare(name)
    plain = words_of(name)
    words, every = frozenset(listed), frozenset(listed + plain)
    spellings = (name.lower(), "_".join(plain), "".join(plain))

    def holds(pieces):
        return any(piece in text for text in spellings for piece in pieces)
    of_goods = holds(_PERSON_IN) or bool(every & _PERSON)
    return _Cell(
        words, any(piece in spellings[0] for piece in _SECRET_IN), of_goods or holds(("name",)),
        of_goods and every != {"editor", "name"},  # `editorName` of goods has always been shown
        holds(_IDENTITY_IN) or bool(every & _IDENTITY) or ("id" in every and bool(every & _IDENTITY_WITH_ID)),
        bool(words & _GOODS_LIST) or spellings[1] in _GOODS_NAMES, bool(words & _GOODS_PART) or spellings[1] == "variation_info")


def _cell(name):
    name = str(name)
    # Nobody names a cell with more than this: nothing under it is shown.
    return _known(name) if len(name) <= MAX_NAME else _Cell(frozenset(), person=True, person_of_goods=True, identity=True)


def _last_digits(text):
    digits = re.sub(r"\D", "", text)
    return "•" * (len(digits) - 3) + digits[-3:]


def mask_scalar_text(text):
    """A hidden text the owner can still tell apart: its first letter, and about how long it is."""
    text = str(text).strip()
    return text[:1] + "•" * min(max(len(text) - 1, 1), MAX_DOTS)


def mask_number(value):
    """A hidden number: its last three signs, or nothing at all when it is that short."""
    text = str(value)
    return "•" * len(text) if len(text) <= 3 else "•" * (len(text) - 3) + text[-3:]


def mask_text(text):
    """A sentence the owner reads to learn what happened: only emails, long numbers and keys are hidden inside it."""
    text = str(text)
    low = text.lower()
    if any(hint in low for hint in _SECRET_HINTS):
        text = _SECRET_SAID.sub(lambda m: (m.group(1) or m.group(2) or "") + SECRET, text)
    if len(text) >= 32:
        text = _OWN_CODE_SHAPE.sub(lambda m: SECRET if m.group() not in (m.group().lower(), m.group().upper()) else m.group(), text)
    if "@" in text:
        text = _EMAIL.sub(r"\1***@\2", text)
    return _PHONE.sub(lambda m: _last_digits(m.group()), text)


def _mask_shown(text):
    """A text that may be seen, without what could still point to a person inside it."""
    if _ISO.fullmatch(text.strip()):
        return text
    text = _RUN.sub(lambda m: _last_digits(m.group()), mask_text(text))
    return _VN_PHONE_INSIDE.sub(lambda m: _last_digits(m.group()), text)


def _has_query(text):
    """Does it hold a link with something after `?` or `#`? Such a link may open an order or a login."""
    links = ((word, _LINK_START.search(word)) for word in text.split())
    return any(start and ("?" in word[start.end():] or "#" in word[start.end():]) for word, start in links)


class _Place(NamedTuple):
    """What stands above a cell."""
    person: bool = False
    identity: bool = False
    goods: bool = False  # the cell belongs to an entry of a list of goods


def _under(place, cell, goods):
    return _Place(place.person or cell.person, place.identity or cell.identity, goods)


def _shown(cell, value, place):
    """May this single number or text be seen?"""
    if place.identity or cell.identity or cell.words & _LINKS:
        return False
    if place.goods and cell.words & _GOODS_CELL and not (place.person or cell.person_of_goods):
        return True
    if is_number(value):
        return bool(cell.words & (_MONEY if place.person or cell.person else _NUMBER))
    found = cell.words & _TEXT
    if place.person or cell.person or not found or _has_query(value):
        return False
    if found <= _TIME:
        return bool(_TIME_LIKE.fullmatch(value))
    return not found <= _STATUS or (len(value) <= 40 and not re.search(r"\s", value))


def _secret_in_receipt(name):
    words = words_of(_bare(str(name)[:MAX_NAME]))
    return any(piece in text for text in ("_".join(words), "".join(words)) for piece in _SECRET_IN | {"matkhau"}) or bool(
        _SECRET_IN_RECEIPT & set(words))


class Masker:
    """Masks one event: its body, fields, trace and arguments by the names of their cells, its sentences by what they hold."""

    def value(self, name, value, place=_Place()):
        cell = _cell(name)
        if cell.secret:
            return SECRET
        if isinstance(value, dict):
            return self._box(value, _under(place, cell, place.goods and cell.goods_part))
        if isinstance(value, (list, tuple)):
            return self._list(name, cell, value, place)
        if value is None or value == "" or isinstance(value, bool):
            return value
        if not _shown(cell, value, place):
            return mask_number(value) if is_number(value) else mask_scalar_text(value)
        return _mask_shown(value) if isinstance(value, str) else value if isinstance(value, int) else str(value)

    def _box(self, box, place):
        return {mask_text(k): self.value(k, v, place) for k, v in box.items()}

    def _list(self, name, cell, entries, place):
        inside, loose = _under(place, cell, cell.goods_list), place._replace(goods=False)
        return [self._box(v, inside) if isinstance(v, dict) else self._list(name, cell, v, place) if isinstance(v, (list, tuple))
                else self.value(name, v, loose) for v in entries]

    def document(self, doc):
        return self.value("$", doc)

    def at_path(self, path, value):
        """One value taken from a known place in the document."""
        steps = re.findall(r"[^.\[\]]+|\[[^\]]*\]", str(path).removeprefix("$"))
        name, listed, place = "$", False, _Place()
        for step in steps:
            if step.startswith("["):
                listed = True
                continue
            cell = _cell(name)
            if cell.secret:
                return SECRET
            place = _under(place, cell, cell.goods_list if listed else place.goods and cell.goods_part)
            name, listed = step, False
        if listed and not isinstance(value, list):
            out = self.value(name, [value], place)
            return out[0] if isinstance(out, list) else out
        if "[*]" in steps and not listed and isinstance(value, list):  # one value from each entry
            return [self.value(name, v, place) for v in value]
        return self.value(name, value, place)

    def fields(self, fields):
        """Fields taken out by the rules, judged by the names the owner gave them."""
        return self.value("", fields)

    def text(self, text):
        return mask_text(text)

    def receipt(self, receipt):
        """What a receiver answered: read like a sentence, so nothing but emails, long numbers and keys is hidden."""
        def read(value):
            if isinstance(value, dict):
                return {mask_text(k): SECRET if _secret_in_receipt(k) and v not in (None, "") else read(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [read(v) for v in value]
            if value is None or isinstance(value, bool):
                return value
            hidden = mask_text(value)
            return value if hidden == str(value) else hidden
        return read(receipt)
