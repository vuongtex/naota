"""Exact JSON for webhooks: numbers keep every digit, hostile bodies fail fast."""
import json
import re
from decimal import ROUND_HALF_EVEN, Context, Decimal
from urllib.parse import parse_qsl

MAX_DEPTH = 64  # imposed
_ROUND28 = Context(prec=28, rounding=ROUND_HALF_EVEN)
_TOKENS = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.S)
_HALF_PAIR = re.compile(r"\\u[dD][89a-fA-F]")


class _Missing:
    def __bool__(self):
        return False

    def __repr__(self):
        return "MISSING"


MISSING = _Missing()


class RawNumber(str):
    """A number kept as the characters the sender wrote."""


class BodyError(ValueError):
    def __init__(self, code, why=""):
        super().__init__(code)
        self.code, self.why = code, why


def too_deep(text, limit=MAX_DEPTH):
    if text.count("[") + text.count("{") <= limit:
        return False
    depth = 0
    for match in _TOKENS.finditer(text):
        mark = match.group()[0]
        if mark in "[{":
            depth += 1
            if depth > limit:
                return True
        elif mark in "]}":
            depth -= 1
    return False


def _decimal(text):
    try:
        number = Decimal(text)
    except (ArithmeticError, ValueError):
        raise BodyError("number_out_of_range") from None
    if not number.is_finite():
        raise BodyError("number_out_of_range")
    if not number:
        # 0e999999 is a plain zero; do not carry its exponent around.
        return number if -324 <= number.as_tuple().exponent <= 0 else Decimal(0)
    if not -324 <= number.adjusted() <= 308:  # the range of a double, as every sender's JSON library
        raise BodyError("number_out_of_range")
    return number


def _integer(text):
    if len(text) > 310:
        raise BodyError("number_out_of_range")
    return int(text)


def _constant(_text):
    raise BodyError("number_out_of_range")


def parse_number(text):
    """An exact number from text, or MISSING when it is not written as a JSON number."""
    text = text.strip()
    if len(text) > 4000 or not re.fullmatch(r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?", text, re.A):
        return MISSING
    try:
        number = _decimal(text)
    except BodyError:
        return MISSING
    return int(text) if re.fullmatch(r"[+-]?\d+", text) else number


def loads(text, raw_numbers=False):
    if too_deep(text):
        raise BodyError("payload_too_deep")
    kinds = (
        {"parse_int": RawNumber, "parse_float": RawNumber}
        if raw_numbers
        else {"parse_int": _integer, "parse_float": _decimal, "parse_constant": _constant}
    )
    try:
        value = json.loads(text, **kinds)
    except BodyError:
        raise
    except (ValueError, RecursionError) as error:
        raise BodyError("invalid_json", str(error)) from None
    if _HALF_PAIR.search(text):
        _refuse_half_characters(value)
    return value


def _refuse_half_characters(value):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(item)
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str):
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                raise BodyError("invalid_utf8") from None


def _quote(text, ascii_only, slash):
    if ascii_only:  # PHP leaves DEL alone, Python escapes it
        out = "\x7f".join(json.dumps(part)[1:-1] for part in text.split("\x7f"))
    else:
        out = json.dumps(text, ensure_ascii=False)[1:-1]
    if slash:
        out = out.replace("/", "\\/")
    return '"' + out + '"'


def dumps(value, ascii_only=False, slash=False, indent=0, line_escapes=False, spaced=False):
    """Compact JSON that writes exact numbers as they are. `spaced` puts a blank after ',' and ':' for easier reading."""
    comma, colon = (", ", ": ") if spaced else (",", ":")
    if not (ascii_only or slash or line_escapes):
        try:
            if indent:
                return json.dumps(value, ensure_ascii=False, indent=indent, allow_nan=False)
            return json.dumps(value, ensure_ascii=False, separators=(comma, colon), allow_nan=False)
        except TypeError:
            pass  # exact numbers inside: write them by hand

    def write(item, level):
        if isinstance(item, RawNumber):
            return str(item)
        if isinstance(item, str):
            return _quote(item, ascii_only, slash)
        if isinstance(item, Decimal):
            return str(item)
        if isinstance(item, (dict, list, tuple)):
            is_map = isinstance(item, dict)
            if is_map:
                gap = ": " if indent else colon
                parts = [_quote(str(k), ascii_only, slash) + gap + write(v, level + 1) for k, v in item.items()]
            else:
                parts = [write(v, level + 1) for v in item]
            left, right = "{}" if is_map else "[]"
            if not parts or not indent:
                return left + comma.join(parts) + right
            pad = "\n" + " " * indent * (level + 1)
            return left + pad + ("," + pad).join(parts) + "\n" + " " * indent * level + right
        return json.dumps(item, allow_nan=False)

    out = write(value, 0)
    if line_escapes:
        out = out.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return out


def is_number(value):
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def kind_of(value):
    if value is MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if is_number(value):
        return "number"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, (list, tuple)) else "object"


def as_decimal(value):
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(value)


def whole(value):
    """The int behind 42 or 42.0, else None."""
    if not is_number(value):
        return None
    if isinstance(value, int):
        return value
    number = as_decimal(value)
    return int(number) if number == number.to_integral_value() else None


def number_text(value):
    """Every digit, no exponent, no idle zeros; long fractions round to 28 digits."""
    integer = whole(value)
    if integer is not None:
        return str(integer)
    text = format(_ROUND28.plus(as_decimal(value)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def plain(value):
    """Ordinary Python values for tools, plugins and storage, without losing digits."""
    if isinstance(value, Decimal):
        integer = whole(value)
        if integer is not None:
            return integer
        if len(value.normalize(Context(prec=max(1, len(value.as_tuple().digits)))).as_tuple().digits) > 15:
            return format(value, "f")
        return float(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def body_kind(content_type, body):
    main = (content_type or "").split(";")[0].strip().lower()
    if "json" in main:
        return "json"
    if main == "application/x-www-form-urlencoded":
        return "form"
    if main == "text/plain":
        return "text"
    if not main and body.lstrip()[:1] in (b"{", b"["):
        return "json"
    return "other"


def parse_body(body, content_type):
    """Return the document behind a body. A sender's own `_event` never survives."""
    kind = body_kind(content_type, body)
    if kind == "other":
        raise BodyError("unsupported_content_type")
    try:
        text = body.decode("utf-8-sig" if kind == "json" else "utf-8")
        if kind == "text":
            return {"_text": text}
        if kind == "json":
            doc = loads(text)
        else:
            doc = {}
            for key, value in parse_qsl(text, keep_blank_values=True, errors="strict"):
                if key not in doc:
                    doc[key] = value
                elif isinstance(doc[key], list):
                    doc[key].append(value)
                else:
                    doc[key] = [doc[key], value]
    except UnicodeDecodeError:
        raise BodyError("invalid_utf8") from None
    if isinstance(doc, dict):
        doc.pop("_event", None)
    return doc
