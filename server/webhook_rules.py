"""Rules a hook applies to an incoming event before any action starts (webhook platform, M2).

The optional `rules` object of a hook is pure data. Every key may be left out:

    schema       {"fields": {"data.order.id": {"type": "string", "required": true}}}
    filter       {"all": [{"path": "status", "op": "eq", "value": 1},
                          {"path": "items[*].name", "op": "contains", "quantifier": "any",
                           "value": "TRỢ LÝ AI NAOTA", "case_sensitive": false,
                           "reason": "product_not_found"}]}
    mapping      {"order_id": "data.order.id",
                  "paid": {"path": "data.order.paid", "type": "number", "default": 0},
                  "title": {"template": "Đơn {order_id}"}}
    dedup        {"policy_version": 1, "missing": "quarantine", "ttl_s": 604800,
                  "business_paths": ["shop_id", "id", "status"]}
    correlation  "id"

`evaluate` runs the same steps in the same order for the worker and for a simulation:

  1. the body is read into a document: JSON, a form, or {"_text": ...} for anything else. A hook
     with rules treats a body it cannot read (broken JSON, JSON outside UTF-8, a content type it
     does not know) as `invalid`, shown to the owner as quarantined;
  2. the schema checks required fields and their types (`invalid` on failure);
  3. the filter decides whether the event matters (`filtered`, with reason codes, when not);
  4. the mapping picks named, typed fields that the run receives as DATA;
  5. dedup builds a business key from `business_paths`: the typed values are serialised and only
     their hash is kept, in the hook's own key space or in a namespace shared on purpose, for
     `ttl_s` seconds.

Comparisons are strict (spec section 5): `1` is not `"1"`, an absent field is neither null nor 0
nor "", `contains` on an array needs a `quantifier`, and objects are never turned into text to be
compared. `"as": "number"` on a condition asks for a numeric string to be read as a number. The
stored trace keeps which condition passed, the type seen and the reason code, but not the value
(the body already holds it); only a simulation (`reveal=True`) shows values.

The M2 `business_key` block (namespace, entity, one path or field, a typed normaliser) still works
and gives the same kind of hashed key.

Nothing here runs payload content as code or as a pattern. Templates replace `{name}` with a plain
scan that cannot reach attributes, and nesting, size and work all have limits. Rules only read the
payload, which therefore cannot alter the hook's level, target or instruction. The module has no
access to storage, the network or a model.
"""

from __future__ import annotations

import hashlib
import json
import math
import operator
import re
import unicodedata
from contextlib import suppress
from decimal import Decimal, InvalidOperation
from itertools import accumulate
from typing import Any, Optional
from urllib.parse import parse_qs

# ---- limits -------------------------------------------------------------------------------------

RULES_MAX_BYTES = 16 * 1024
PATH_MAX, PATH_SEGMENTS_MAX = 200, 12
# Groups and conditions together in one filter (spec section 5); CONDITIONS_MAX is the old name.
NODES_MAX = CONDITIONS_MAX = 100
DEPTH_MAX = 8
FIELDS_MAX = 40
VALUE_MAX = 2000  # longest mapped value, longest string compared
LIST_MAX = 50  # longest `in` list
ARRAY_SCAN_MAX = 500  # array items one condition inspects
TRACE_VALUE_MAX = 120  # longest value printed in a simulation trace
TTL_MIN_S, TTL_MAX_S = 60, 366 * 86400
# Spec 6.2 default; a block written in the older business_key form keeps 30 days.
TTL_DEFAULT_S, LEGACY_TTL_DEFAULT_S = 7 * 86400, 30 * 86400
# Exponents above this are refused: building an int from 1e999999 alone takes seconds.
NUM_EXP_MAX = 100
NUM_DIGITS_MAX = 60  # longest integer literal still accepted as a number
DEPTH_PAYLOAD_MAX = 64  # payloads nested deeper are invalid
# JSON size of a single mapped field (an object or list mapped as `any`), and of all of them.
FIELD_JSON_MAX, FIELDS_JSON_MAX = 4000, 32000
KEY_PATHS_MAX = 6
CORRELATION_MAX = 120

_ORDERING_OPS = ('gt', 'gte', 'lt', 'lte')
_TEXT_OPS = ('contains', 'starts_with', 'ends_with')
PRESENCE_OPS = ('exists', 'missing', 'empty', 'not_empty')
OPS = ('eq', 'ne', 'in', 'not_in', *PRESENCE_OPS[:2], *_ORDERING_OPS, *_TEXT_OPS, *PRESENCE_OPS[2:])
TYPES = ('string', 'number', 'integer', 'boolean', 'object', 'array', 'any')
KEY_TYPES = ('string', 'integer', 'email', 'phone')
AS_TYPES = ('number', 'integer', 'string', 'boolean')
# Text steps, then type conversions, then list steps.
TRANSFORMS = ('trim', 'lower', 'upper', 'digits', 'string', 'number', 'integer', 'boolean', 'first')
TRANSFORMS += ('join', 'length')
COND_KEYS = {'path', 'op', 'value', 'quantifier', 'case_sensitive', 'case', 'as', 'reason'}
# A mapped field's name; `{name}` in a template refers to it.
NAME_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,39}$')
NS_RE = re.compile(r'^[a-z0-9][a-z0-9_.-]{0,39}$')
CODE_RE = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
_PATH_PIECE = re.compile(r'^([^\[\]]*)((?:\[(?:\d{1,4}|\*)\])*)$')
_PATH_INDEX = re.compile(r'\[(\d{1,4}|\*)\]')
# One JSON string, closed or running to the end of the text (a trailing lone backslash included).
_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*(?:"|\\?\Z)', re.S)
_NOT_CODE_CHAR = re.compile(r'[^a-z0-9_]')
_SURROGATE = re.compile('[\ud800-\udfff]')
WILD = '*'
_MISSING = object()


class RuleError(ValueError):
    """Something is wrong in the rules; the owner sees this message on save."""


class TemplateError(ValueError):
    """A `{{...}}` value has nothing to fill it (absent field, object in text): skip the action."""


# ---- paths --------------------------------------------------------------------------------------


def _piece_segments(piece: str, original) -> list:
    found = _PATH_PIECE.match(piece)
    if not piece or found is None:
        raise RuleError(f'bad path: {original!r}')
    key, brackets = found.groups()
    head = [key] if key else []
    return head + [WILD if ix == '*' else int(ix) for ix in _PATH_INDEX.findall(brackets)]


def parse_path(path: str, wild: bool = True) -> list:
    """Keys and indexes of a dotted path.

    `data.items[0].sku` is ['data', 'items', 0, 'sku']; `items[*].name` is ['items', '*', 'name'].
    An optional `$.` prefix is dropped, and `$` alone is the whole document. A key holding a dot
    cannot be addressed, on purpose. `wild=False` refuses `[*]`.
    """
    stripped = str(path or '').strip()
    if stripped == '$':
        return []
    body = stripped[2:] if stripped.startswith('$.') else stripped
    if not body or len(body) > PATH_MAX:
        raise RuleError(f'bad path: {path!r}')
    segments = [seg for piece in body.split('.') for seg in _piece_segments(piece, path)]
    for broken, complaint in (
        (len(segments) > PATH_SEGMENTS_MAX, 'path too deep'),
        (not wild and WILD in segments, '`[*]` is not allowed here'),
        (segments.count(WILD) > 1, 'at most one `[*]` in a path'),
    ):
        if broken:
            raise RuleError(f'{complaint}: {path!r}')
    return segments


def _step_into(node: Any, segment: Any) -> Any:
    if isinstance(segment, int):
        reachable = isinstance(node, list) and 0 <= segment < len(node)
    else:
        reachable = isinstance(node, dict) and segment in node
    return node[segment] if reachable else _MISSING


def get_path(doc: Any, path) -> Any:
    """What sits at `path`, else _MISSING; no payload shape can make it raise.

    Through `[*]` the answer is a list holding each item's value at the remaining path (_MISSING
    for an item without one), or _MISSING when no array is found there.
    """
    segments = parse_path(path) if isinstance(path, str) else path
    node = doc
    for index, segment in enumerate(segments):
        if segment == WILD:
            if not isinstance(node, list):
                return _MISSING
            tail = segments[index + 1 :]
            return [get_path(item, tail) for item in node[:ARRAY_SCAN_MAX]]
        node = _step_into(node, segment)
        if node is _MISSING:
            break
    return node


# ---- reading the body ---------------------------------------------------------------------------


def _bounded(d: Decimal) -> bool:
    return d.is_finite() and (d.is_zero() or abs(d.adjusted()) <= NUM_EXP_MAX)


class _NumberOutOfRange(ValueError):
    """A JSON number outside any business use (`1e999999`, 400 digits, NaN, Infinity).

    It is refused rather than kept as text: as text, `eq "1e999"` could match it, and 1 would no
    longer differ from '1' (spec section 5). Such a payload is `bad_number`.
    """


def _parse_float(s: str):
    """An exact Decimal for a JSON float, refused when its size is unreasonable (slow, overflow)."""
    with suppress(InvalidOperation):
        exact = Decimal(s)
        if _bounded(exact):
            return exact
    raise _NumberOutOfRange(s[:40])


def _parse_whole(s: str):
    if len(s.lstrip('-')) > NUM_DIGITS_MAX:
        raise _NumberOutOfRange(s[:40])
    return int(s)


def _refuse_constant(name: str):
    raise _NumberOutOfRange(name)


def _held(text: str, kind: str) -> tuple:
    return {'_text': text[:VALUE_MAX]}, kind


def _utf8_safe(doc: Any) -> bool:
    """False when a lone surrogate survived parsing (UTF-8 cannot encode one)."""
    return _SURROGATE.search(json.dumps(doc, ensure_ascii=False, default=str)) is None


def _decode_json(text: str) -> tuple:
    """(document, kind) of text known to be UTF-8 and shallow enough.

    An escaped lone surrogate (`\\ud800`) parses, yet cannot be stored or passed on as UTF-8, so
    the payload is `bad_utf8`, the same as bytes that fail to decode.
    """
    doc = json.loads(
        text, parse_float=_parse_float, parse_int=_parse_whole, parse_constant=_refuse_constant
    )
    escaped = '\\u' in text or '\\U' in text
    if escaped and not _utf8_safe(doc):
        return _held(text, 'bad_utf8')
    return doc, 'json'


def _too_deep(text: str) -> bool:
    """Whether [ and { outside strings nest past DEPTH_PAYLOAD_MAX (the parser would recurse)."""
    brackets = _JSON_STRING.sub('', text)
    moves = (1 if ch in '[{' else -1 for ch in brackets if ch in '[]{}')
    return any(level > DEPTH_PAYLOAD_MAX for level in accumulate(moves))


SUPPORTED_CT = ('json', 'x-www-form-urlencoded', 'text/plain')
_FORM_CT = 'x-www-form-urlencoded'


def _form_fields(text: str) -> Optional[dict]:
    with suppress(ValueError):
        parsed = parse_qs(text, keep_blank_values=True)
        return {name: got[0] if len(got) == 1 else got for name, got in parsed.items()}
    return None


def _try_json(raw: bytes, text: str, fail_kind: Optional[str]) -> Optional[tuple]:
    """Read the body as JSON.

    With `fail_kind` the body is declared (or bare) JSON and every problem is final: bytes outside
    UTF-8, nesting too deep, a number out of range, or a parse error, reported as `fail_kind`.
    Without it this is only a guess, so anything but an out-of-range number gives None.
    """
    problem = 'bad_utf8'
    with suppress(UnicodeDecodeError):
        raw.decode('utf-8')
        problem = ''
    if not problem and _too_deep(text):
        problem = 'too_deep'
    if not problem:
        try:
            return _decode_json(text)
        except _NumberOutOfRange:
            return _held(text, 'bad_number')
        except (ValueError, RecursionError):
            problem = fail_kind or ''
    return _held(text, problem) if fail_kind else None


def parse_payload(body: bytes, content_type: str) -> tuple:
    """(document, kind) for a request body; never raises.

    JSON objects and arrays are kept as they are, a form gives {key: value} (a list for a repeated
    key), and anything else gives {"_text": text}. kind is json, form or text, or else too_deep
    (past DEPTH_PAYLOAD_MAX), bad_json (declared JSON that fails to parse), bad_utf8 (JSON outside
    UTF-8, RFC 8259), bad_number, or unsupported (a content type rules cannot read).
    """
    raw = bytes(body or b'')
    text = raw.decode('utf-8', 'replace')
    ctype = (content_type or '').lower()
    if text.strip():
        brace_first = text.lstrip()[:1] in ('{', '[')
        says_json = 'json' in ctype
        if says_json or (brace_first and not ctype):
            return _try_json(raw, text, 'bad_json' if says_json else 'text')
        if brace_first and _FORM_CT not in ctype and 'multipart' not in ctype:
            # JSON sent as text/plain or under some other label is still read when it parses.
            guessed = _try_json(raw, text, None)
            if guessed is not None:
                return guessed
    form = _form_fields(text) if _FORM_CT in ctype else None
    if form is not None:
        return form, 'form'
    known = ctype.startswith('text/') or any(label in ctype for label in SUPPORTED_CT)
    return {'_text': text}, 'unsupported' if ctype and not known else 'text'


# ---- value types --------------------------------------------------------------------------------

# bool is checked before int: Python counts True as an int, a payload calls it a boolean.
_TYPE_NAMES = (
    (bool, 'boolean'),
    (int, 'integer'),
    ((float, Decimal), 'number'),
    (str, 'string'),
    (list, 'array'),
    (dict, 'object'),
)


def type_of(v: Any) -> str:
    if v is None or v is _MISSING:
        return 'null' if v is None else 'missing'
    return next((name for kinds, name in _TYPE_NAMES if isinstance(v, kinds)), 'unknown')


def _number_from(v: Any) -> Optional[Decimal]:
    if isinstance(v, (Decimal, int)):
        usable = isinstance(v, Decimal) or abs(v) < 10**NUM_DIGITS_MAX
        return Decimal(v) if usable else None
    if isinstance(v, float):
        return Decimal(repr(v)) if math.isfinite(v) else None
    cleaned = v.strip().replace('_', '') if isinstance(v, str) else ''
    if cleaned and len(cleaned) <= 60:
        with suppress(InvalidOperation):
            return Decimal(cleaned)
    return None


def _as_decimal(v: Any) -> Optional[Decimal]:
    """Decimal of a JSON number or a numeric string ("150000", "1.5e3"), or None.

    Booleans do not count, NaN and Infinity are refused. The mapping's conversions and `as: number`
    use it; plain comparisons never do (spec section 5: 1 is not "1").
    """
    if v is None or isinstance(v, bool):
        return None
    number = _number_from(v)
    return number if number is not None and _bounded(number) else None


def _is_numeric(v: Any) -> bool:
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)


def _real_number(v: Any) -> Optional[Decimal]:
    """A true JSON number only; a string that looks numeric gives None."""
    return _as_decimal(v) if _is_numeric(v) else None


def _matches_type(v: Any, t: str) -> bool:
    seen = type_of(v)
    if t == 'integer' and seen == 'number':
        whole = _as_decimal(v)
        return whole is not None and whole == whole.to_integral_value()
    return t in ('any', seen) or (t == 'number' and seen == 'integer')


def _plain_decimal(d: Decimal) -> Any:
    if _bounded(d):
        if d == d.to_integral_value() and abs(d) < Decimal(10) ** 15:
            return int(d)
        if abs(d.adjusted()) <= 15 and len(d.as_tuple().digits) <= 15:
            return float(d)
    return str(d)


def _plain(v: Any, depth: int = 0) -> Any:
    """A copy safe for JSON, used by traces, fields and prompts.

    A Decimal turns into an int, into a float when no precision is lost, or else into its exact
    text, so no inf or NaN reaches a JSON answer and two big numbers never round to one.
    """
    if depth > DEPTH_PAYLOAD_MAX:
        return '…'
    below = depth + 1
    if isinstance(v, (dict, list)):
        if isinstance(v, dict):
            return {str(name): _plain(item, below) for name, item in v.items()}
        return [_plain(item, below) for item in v]
    if isinstance(v, float):
        return v if math.isfinite(v) else str(v)
    return _plain_decimal(v) if isinstance(v, Decimal) else v


def _preview(v: Any) -> Any:
    """A value cut down to fit in a simulation trace."""
    shown = _plain(None if v is _MISSING else v)
    if isinstance(shown, str):
        written = shown
    elif isinstance(shown, (dict, list)):
        written = json.dumps(shown, ensure_ascii=False)
    else:
        return shown
    return written[:TRACE_VALUE_MAX] + '…' if len(written) > TRACE_VALUE_MAX else shown


# ---- checking rules when the owner saves them ---------------------------------------------------

_RULE_PARTS = {'schema', 'filter', 'mapping', 'business_key', 'dedup', 'correlation'}


def _rules_object(rules: Any) -> Any:
    if not isinstance(rules, str):
        return rules
    try:
        return json.loads(rules)
    except ValueError as e:
        raise RuleError(f'rules are not valid JSON: {e}')


def _require_object(value: Any, label: str) -> None:
    if not isinstance(value, dict):
        raise RuleError(f'{label} must be an object')


def validate(rules: Any) -> dict:
    """Normalised rules, or a RuleError naming the broken part. None, '' and {} mean no rules."""
    if rules is None or rules in ('', {}):
        return {}
    rules = _rules_object(rules)
    _require_object(rules, 'rules')
    if len(json.dumps(rules, ensure_ascii=False).encode('utf-8')) > RULES_MAX_BYTES:
        raise RuleError(f'rules larger than {RULES_MAX_BYTES} bytes')
    strange = set(rules) - _RULE_PARTS
    if strange:
        raise RuleError(f'unknown rule part: {sorted(strange)[0]}')
    if rules.get('business_key') and rules.get('dedup'):
        raise RuleError('use `dedup` or the older `business_key`, not both')
    clean: dict = {}
    for part, check in (
        ('schema', _v_schema),
        ('filter', validate_condition),
        ('mapping', _check_mapping),
    ):
        if rules.get(part):
            clean[part] = check(rules[part])
    names = clean.get('mapping', {})
    if rules.get('dedup'):
        clean['dedup'] = _check_dedup(rules['dedup'], names)
    elif rules.get('business_key'):
        clean['dedup'] = _check_legacy_key(rules['business_key'], names)
    linked = rules.get('correlation')
    if linked:
        if not isinstance(linked, str):
            raise RuleError('correlation is the path of one value (for example an order id)')
        parse_path(linked, wild=False)
        clean['correlation'] = linked
    return clean


def _check_node(node: Any, depth: int, budget: list) -> dict:
    if depth > DEPTH_MAX:
        raise RuleError(f'filter nested deeper than {DEPTH_MAX}')
    if not isinstance(node, dict):
        raise RuleError('a filter condition must be an object')
    budget[0] -= 1
    if budget[0] < 0:
        raise RuleError(f'filter has more than {NODES_MAX} nodes')
    group = next((word for word in ('all', 'any', 'not') if word in node), None)
    if group is None:
        return _check_leaf(node)
    if set(node) != {group}:
        raise RuleError(f'`{group}` stands alone in its object')
    inner = node[group]
    if group == 'not':
        return {'not': _check_node(inner, depth + 1, budget)}
    if not isinstance(inner, list) or not inner:
        raise RuleError(f'`{group}` needs a non-empty list')
    return {group: [_check_node(member, depth + 1, budget) for member in inner]}


def validate_condition(c: Any) -> dict:
    """Normalise a filter (or the `when` of an action); raises RuleError."""
    return _check_node(c, 1, [NODES_MAX])


def _checked_value(op: str, wanted: Any, fault) -> Any:
    if op in ('in', 'not_in'):
        if not isinstance(wanted, list) or not wanted or len(wanted) > LIST_MAX:
            raise fault(f'`{op}` needs a list of 1 to {LIST_MAX} values')
        if any(isinstance(item, (dict, list)) for item in wanted):
            raise fault('list values must be plain')
    elif isinstance(wanted, (dict, list)):
        raise fault('the value must be plain')
    elif op in _ORDERING_OPS and _real_number(wanted) is None:
        raise fault(f'`{op}` needs a number')
    elif op in _TEXT_OPS and not isinstance(wanted, str):
        raise fault(f'`{op}` compares text: the value must be a string')
    if isinstance(wanted, str) and len(wanted) > VALUE_MAX:
        raise fault('value too long')
    return wanted


def _check_leaf(c: dict) -> dict:
    strange = set(c) - COND_KEYS
    if strange:
        raise RuleError(f'unknown key in a filter condition: {sorted(strange)[0]}')
    op = str(c.get('op') or 'eq')
    if op not in OPS:
        raise RuleError(f'unknown filter op: {op}')
    path = str(c.get('path') or '')
    segments = parse_path(path)

    def fault(text: str) -> RuleError:
        return RuleError(f'filter on {path}: {text}')

    leaf: dict = {'path': path, 'op': op}
    quantifier = c.get('quantifier')
    if quantifier is not None:
        if quantifier not in ('any', 'all'):
            raise fault('quantifier is any or all')
        leaf['quantifier'] = quantifier
    elif WILD in segments and op not in ('exists', 'missing'):
        raise fault('a `[*]` path needs quantifier any or all')
    if 'as' in c:
        if c['as'] not in AS_TYPES:
            raise fault(f'`as` is one of {", ".join(AS_TYPES)}')
        leaf['as'] = c['as']
    code = c.get('reason')
    if code is not None:
        if not (isinstance(code, str) and CODE_RE.match(code)):
            raise fault('reason is a short code (a-z, 0-9, _)')
        leaf['reason'] = code
    sensitive = c.get('case_sensitive')
    if sensitive is not None and not isinstance(sensitive, bool):
        raise fault('case_sensitive is true or false')
    if sensitive is False or c.get('case') == 'insensitive':
        leaf['case_sensitive'] = False
    if op not in PRESENCE_OPS:
        if 'value' not in c:
            raise fault(f'`{op}` needs a value')
        leaf['value'] = _checked_value(op, c['value'], fault)
    return leaf


def _field_table(table: Any, label: str, not_table: str) -> dict:
    """A dict of at most FIELDS_MAX entries, else RuleError (`not_table` when it is no dict)."""
    if not isinstance(table, dict):
        raise RuleError(not_table)
    if len(table) > FIELDS_MAX:
        raise RuleError(f'{label} has more than {FIELDS_MAX} fields')
    return table


def _schema_field(path, spec: Any) -> dict:
    parse_path(path, wild=False)
    if isinstance(spec, str):
        spec = {'type': spec}
    elif not isinstance(spec, dict):
        raise RuleError(f'schema field {path}: expected an object')
    kind = str(spec.get('type') or 'any')
    if kind not in TYPES:
        raise RuleError(f'schema field {path}: unknown type {kind}')
    return {'type': kind, 'required': bool(spec.get('required', False))}


def _v_schema(s: Any) -> dict:
    declared = s.get('fields') if isinstance(s, dict) else None
    table = _field_table(declared, 'schema', 'schema needs a `fields` object')
    return {'fields': {path: _schema_field(path, spec) for path, spec in table.items()}}


_TRANSFORM_LIST = ', '.join(TRANSFORMS)


def _field_source(name, spec: dict, earlier: dict) -> dict:
    """Where one mapped field takes its value from: a template, a path or a constant."""
    if 'template' in spec:
        pattern = str(spec['template'])
        if len(pattern) > VALUE_MAX:
            raise RuleError(f'mapping {name}: template too long')
        for ref in _brace_names(pattern):
            if ref not in earlier:
                raise RuleError(
                    f'mapping {name}: template uses {{{ref}}}, which is not a field mapped above it'
                )
        return {'template': pattern}
    if 'path' in spec:
        parse_path(spec['path'])
        return {'path': str(spec['path'])}
    if 'value' not in spec:
        raise RuleError(f'mapping {name}: needs `path`, `template` or `value`')
    if isinstance(spec['value'], (dict, list)):
        raise RuleError(f'mapping {name}: a constant must be plain')
    return {'value': spec['value']}


def _check_field(name, spec: Any, earlier: dict) -> dict:
    if not NAME_RE.match(str(name)):
        raise RuleError(f'mapping name {name!r}: use letters, digits and _ (max 40)')
    if isinstance(spec, str):
        spec = {'path': spec}
    elif not isinstance(spec, dict):
        raise RuleError(f'mapping {name}: expected a path or an object')
    rule = _field_source(name, spec, earlier)
    kind = str(spec.get('type') or 'any')
    if kind not in TYPES:
        raise RuleError(f'mapping {name}: unknown type {kind}')
    rule['type'] = kind
    steps = spec.get('transform') or []
    if isinstance(steps, str):
        steps = [steps]
    usable = isinstance(steps, list) and len(steps) <= 6
    if not usable or any(str(step) not in TRANSFORMS for step in steps):
        raise RuleError(f'mapping {name}: transforms are {_TRANSFORM_LIST} (at most 6)')
    rule['transform'] = [str(step) for step in steps]
    if 'default' in spec:
        if isinstance(spec['default'], (dict, list)):
            raise RuleError(f'mapping {name}: the default must be plain')
        rule['default'] = spec['default']
    rule['required'] = bool(spec.get('required', False))
    return rule


def _check_mapping(m: Any) -> dict:
    table = _field_table(m, 'mapping', 'mapping must be an object of name -> path or spec')
    checked: dict = {}
    for name in table:
        checked[str(name)] = _check_field(name, table[name], checked)
    return checked


def _ttl_seconds(raw, fallback: int) -> int:
    try:
        seconds = int(raw) if raw is not None else fallback
    except (TypeError, ValueError):
        raise RuleError('dedup ttl_s must be a number of seconds')
    if not TTL_MIN_S <= seconds <= TTL_MAX_S:
        raise RuleError(f'dedup ttl_s between {TTL_MIN_S} and {TTL_MAX_S}')
    return seconds


def _namespace(raw: Any, label: str) -> str:
    shared = str(raw or '').strip().lower()
    if shared and NS_RE.match(shared) is None:
        raise RuleError(f'{label} namespace: lowercase letters, digits, . _ - (max 40)')
    return shared


_DEDUP_KEYS = {'policy_version', 'business_paths', 'ttl_s', 'missing', 'namespace', 'fields'}


def _check_dedup(d: Any, mapping: dict) -> dict:
    """Spec 6.2 block: policy_version, business_paths (or mapped `fields`), ttl_s, missing, and an
    optional namespace that shares the key space with other hooks of the brain."""
    _require_object(d, 'dedup')
    strange = set(d) - _DEDUP_KEYS
    if strange:
        raise RuleError(f'unknown key in dedup: {sorted(strange)[0]}')
    paths, named = d.get('business_paths') or [], d.get('fields') or []
    if not isinstance(paths, list) or not isinstance(named, list) or not (paths or named):
        raise RuleError(
            'dedup needs business_paths (a list of paths) or fields (mapped field names)'
        )
    if len(paths) + len(named) > KEY_PATHS_MAX:
        raise RuleError(f'dedup: at most {KEY_PATHS_MAX} parts in a key')
    for path in paths:
        parse_path(path, wild=False)
    for name in named:
        if name not in mapping:
            raise RuleError(f'dedup field {name!r} is not a mapped field')
    version = d.get('policy_version', 1)
    whole = isinstance(version, int) and not isinstance(version, bool)
    if not (whole and 1 <= version <= 9999):
        raise RuleError('dedup policy_version is a whole number from 1')
    on_gap = str(d.get('missing') or 'quarantine')
    if on_gap not in ('quarantine', 'accept'):
        raise RuleError('dedup missing: quarantine or accept')
    shared = _namespace(d.get('namespace'), 'dedup')
    return {
        'parts': [{'path': str(p)} for p in paths] + [{'field': str(f)} for f in named],
        'policy_version': version,
        'ttl_s': _ttl_seconds(d.get('ttl_s'), TTL_DEFAULT_S),
        'missing': on_gap,
        'namespace': shared,
    }


def _check_legacy_key(b: Any, mapping: dict) -> dict:
    """The M2 `business_key` block in the `dedup` shape: one part with a typed normaliser, and
    an entity."""
    _require_object(b, 'business_key')
    shared = _namespace(b.get('namespace'), 'business_key')
    entity = str(b.get('entity') or '').strip().lower()
    if NS_RE.match(entity) is None:
        raise RuleError('business_key needs an `entity` (for example order, contact, payment)')
    if not b.get('field'):
        parse_path(b.get('path') or '', wild=False)
        part = {'path': str(b.get('path'))}
    elif str(b['field']) in mapping:
        part = {'field': str(b['field'])}
    else:
        raise RuleError(f'business_key field {b["field"]!r} is not a mapped field')
    part['normalize'] = str(b.get('type') or 'string')
    if part['normalize'] not in KEY_TYPES:
        raise RuleError(f'business_key type: one of {", ".join(KEY_TYPES)}')
    absent = str(b.get('on_missing') or 'accept')
    if absent not in ('accept', 'reject'):
        raise RuleError('business_key on_missing: accept or reject')
    return {
        'parts': [part],
        'policy_version': 1,
        'entity': entity,
        'ttl_s': _ttl_seconds(b.get('ttl_s'), LEGACY_TTL_DEFAULT_S),
        'missing': 'quarantine' if absent == 'reject' else 'accept',
        'namespace': shared,
    }


# ---- evaluating conditions ----------------------------------------------------------------------


def _folded(v: str, case_sensitive: bool) -> str:
    """Text in the form it is compared: NFC, so "ợ" as one code point equals o plus two marks
    (spec section 15, Unicode rows), and case folded unless case matters."""
    composed = unicodedata.normalize('NFC', v[:VALUE_MAX])
    return composed.casefold() if not case_sensitive else composed


def _equal(a: Any, b: Any, case_sensitive: bool) -> bool:
    """Equality without conversion: numbers match numbers (1 == 1.0), text text, booleans
    booleans, null null. Values of different kinds never match."""
    if _is_numeric(a) and _is_numeric(b):
        left, right = _as_decimal(a), _as_decimal(b)
        return left is not None and right is not None and left == right

    def both(kind) -> bool:
        return isinstance(a, kind) and isinstance(b, kind)

    if both(str):
        return _folded(a, case_sensitive) == _folded(b, case_sensitive)
    return a == b if both(bool) else a is None and b is None


def _read_number(v: Any) -> Any:
    number = _as_decimal(v)
    return _MISSING if number is None else number


def _read_integer(v: Any) -> Any:
    number = _as_decimal(v)
    if number is None or number != number.to_integral_value():
        return _MISSING
    return int(number)


def _read_string(v: Any) -> Any:
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(_plain(v)) if _is_numeric(v) else _MISSING


_BOOLEAN_WORDS = {'1': True, 'true': True, 'yes': True, 'on': True}
_BOOLEAN_WORDS.update({'0': False, 'false': False, 'no': False, 'off': False})


def _read_boolean(v: Any) -> Any:
    if not isinstance(v, str):
        return v if isinstance(v, bool) else _MISSING
    return _BOOLEAN_WORDS.get(v.strip().casefold(), _MISSING)


# What `as` asks for; a reader gives _MISSING when the value cannot be read that way.
_AS_READERS = {
    'number': _read_number,
    'integer': _read_integer,
    'string': _read_string,
    'boolean': _read_boolean,
}


def _coerce(v: Any, as_type: str) -> Any:
    reader = _AS_READERS.get(as_type)
    return v if reader is None else reader(v)


_ORDERING = {'gt': operator.gt, 'gte': operator.ge, 'lt': operator.lt, 'lte': operator.le}
_TEXT_TESTS = {
    'contains': lambda hay, needle: needle in hay,
    'starts_with': str.startswith,
    'ends_with': str.endswith,
}


def _test_one(op: str, v: Any, want: Any, case_sensitive: bool) -> Optional[bool]:
    """A single value tested against one condition; None when the types do not compare."""
    if op in ('eq', 'ne', 'in', 'not_in'):
        choices = want if op in ('in', 'not_in') else (want,)
        hit = any(_equal(v, choice, case_sensitive) for choice in choices)
        return hit if op in ('eq', 'in') else not hit
    if op in _ORDERING:
        pair = (_real_number(v), _real_number(want))
        return None if None in pair else _ORDERING[op](*pair)
    # Numbers and objects are never turned into text for these (spec section 5).
    if op in _TEXT_TESTS and isinstance(v, str) and isinstance(want, str):
        return _TEXT_TESTS[op](_folded(v, case_sensitive), _folded(want, case_sensitive))
    return None


def _is_blank(v: Any) -> bool:
    return v is _MISSING or v is None or (isinstance(v, (str, list, dict)) and not v)


def _failure_code(cond: dict, why: str) -> str:
    """Code of a failed condition: the owner's own `reason`, else `why` (missing_field,
    type_mismatch, empty_array, quantifier_required), else `<field>_mismatch` (spec section 5)."""
    chosen = cond.get('reason') or why
    if chosen:
        return chosen
    names = [seg for seg in parse_path(cond['path']) if isinstance(seg, str) and seg != WILD]
    last = names[-1] if names else 'value'
    stem = _NOT_CODE_CHAR.sub('_', last.lower())[:30].strip('_') or 'value'
    return f'{stem}_mismatch'


def _presence(cond: dict, op: str, v: Any, wild: bool) -> tuple:
    """`exists` and `missing`."""
    if wild and v is not _MISSING:
        found = [item is not _MISSING for item in v]
        present = bool(found) and all(found) if cond.get('quantifier') == 'all' else any(found)
    else:
        present = v is not _MISSING
    wanted = op == 'exists'
    if present == wanted:
        return True, v, '', ''
    return False, v, 'missing_field' if wanted else 'field_present', ''


def _blankness(cond: dict, op: str, v: Any, wild: bool) -> tuple:
    """`empty` and `not_empty`."""
    want_blank = op == 'empty'
    if not wild or v is _MISSING:
        return (want_blank if wild else _is_blank(v) == want_blank), v, '', ''
    quantifier = cond.get('quantifier')
    if not quantifier:
        return False, v, '', 'quantifier_required'
    hits = [_is_blank(item) == want_blank for item in v]
    passed = bool(hits) and (all(hits) if quantifier == 'all' else any(hits))
    return passed, v, '' if v else 'empty_array', ''


_SHAPE_TESTS = {
    'exists': _presence,
    'missing': _presence,
    'empty': _blankness,
    'not_empty': _blankness,
}


def _judge_item(item: Any, cond: dict) -> Optional[bool]:
    if item is not _MISSING and cond.get('as'):
        item = _coerce(item, cond['as'])
    if item is _MISSING:
        return None
    return _test_one(cond['op'], item, cond.get('value'), cond.get('case_sensitive', True))


def eval_leaf(cond: dict, doc: Any) -> tuple:
    """(passed, actual, why, error) of a single condition.

    `why` is empty or the code of the failure. `error` reports a rule that does not fit this
    payload (`quantifier_required`): the event is quarantined, neither a match nor a miss.
    """
    segments = parse_path(cond['path'])
    actual = get_path(doc, segments)
    wild = WILD in segments
    shape_test = _SHAPE_TESTS.get(cond['op'])
    if shape_test is not None:
        return shape_test(cond, cond['op'], actual, wild)
    if actual is _MISSING:
        return False, actual, 'missing_field', ''
    quantifier = cond.get('quantifier')
    if not (wild or isinstance(actual, list)):
        items = [actual]
    elif not quantifier:
        return False, actual, '', 'quantifier_required'
    else:
        items = actual if wild else actual[:ARRAY_SCAN_MAX]
        if not items:
            return False, actual, 'empty_array', ''
    verdicts = [_judge_item(item, cond) for item in items]
    unread = [item for item, verdict in zip(items, verdicts) if verdict is None]
    if quantifier == 'all':
        passed = all(verdict is True for verdict in verdicts)
        settled = any(verdict is False for verdict in verdicts)
    else:
        passed = settled = any(verdict is True for verdict in verdicts)
    # While unreadable items could still flip the answer (`any` without a True, `all` without a
    # False) the leaf is unknown, never a plain False, and a `not` around it stays unknown.
    if passed or settled or not unread:
        return passed, actual, '', ''
    why = 'missing_field' if all(item is _MISSING for item in unread) else 'type_mismatch'
    return passed, actual, why, ''


# A leaf whose field is absent or of another type is UNKNOWN, not false, and `not` keeps it so:
# `not (status eq 4)` on a payload without `status` is filtered as missing_field, never a match
# (spec section 5, strict types). Results are True, False or None (unknown); only True passes.
_UNDECIDED_REASONS = ('missing_field', 'type_mismatch')


class _Judge:
    """Walks a condition tree over one document, collecting trace steps and rule faults."""

    def __init__(self, doc: Any, reveal: bool):
        self.doc, self.reveal = doc, reveal
        self.steps: list = []
        self.faults: list = []

    def run(self, cond: dict) -> Optional[bool]:
        if 'all' in cond:
            return self._group(cond['all'], False)
        if 'any' in cond:
            return self._group(cond['any'], True)
        if 'not' in cond:
            return self._negate(cond)
        return self._leaf(cond)

    def _group(self, members: list, decisive: bool) -> Optional[bool]:
        unknown = False
        for member in members:
            verdict = self.run(member)
            if verdict is decisive:
                return decisive
            if verdict is None:
                unknown = True
        return None if unknown else not decisive

    def _negate(self, cond: dict) -> Optional[bool]:
        inner = self.run(cond['not'])
        if inner is None:
            return None
        if inner:
            # The wrapped condition held, so `not` fails; name it, or no reason would remain.
            code = cond.get('reason') or 'excluded_by_not'
            self.steps.append(
                {'path': '(not)', 'op': 'not', 'pass': False, 'type': '', 'code': code}
            )
        return not inner

    def _leaf(self, cond: dict) -> Optional[bool]:
        passed, actual, why, fault = eval_leaf(cond, self.doc)
        step = {'path': cond['path'], 'op': cond['op'], 'pass': passed, 'type': type_of(actual)}
        if not passed:
            step['code'] = fault or _failure_code(cond, why)
        if fault:
            self.faults.append(f'{cond["path"]}: {fault}')
        if self.reveal:
            step['actual'] = _preview(actual)
            if 'value' in cond:
                step['value'] = _preview(cond['value'])
        self.steps.append(step)
        decided = passed or fault or why not in _UNDECIDED_REASONS
        return passed if decided or cond['op'] in PRESENCE_OPS else None


def eval_condition(cond: dict, doc: Any) -> tuple:
    """(passed, reason_code, error) of a validated condition such as an action's `when`; never
    raises."""
    judge = _Judge(doc, False)
    try:
        verdict = judge.run(cond)
    except Exception as e:
        # Fail closed: the action does not run when something unexpected breaks.
        return False, 'evaluation_error', type(e).__name__
    if judge.faults:
        return False, 'quantifier_required', judge.faults[0]
    if verdict is True:
        return True, '', ''
    codes = [step['code'] for step in judge.steps if not step['pass'] and step.get('code')]
    return False, codes[0] if codes else 'condition_failed', ''


# ---- transforms and text ------------------------------------------------------------------------


def _as_text(v: Any) -> str:
    """Scalar text for templates and transforms (objects are refused before this)."""
    if isinstance(v, str):
        return v[:VALUE_MAX]
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, Decimal):
        return format(v, 'f') if _bounded(v) else str(v)
    return '' if v is None else str(_plain(v))


def _as_json_text(v: Any) -> str:
    return json.dumps(_plain(v), ensure_ascii=False)


def _text_or_json(v: Any) -> str:
    return _as_json_text(v) if isinstance(v, (dict, list)) else _as_text(v)


def _word_boolean(text: str) -> Optional[bool]:
    word = text.strip().lower()
    if word in ('0', 'false', 'no', 'off', 'n', ''):
        return False
    return word in ('1', 'true', 'yes', 'on', 'y') or None


def _to_boolean(v: Any) -> Optional[bool]:
    return v if isinstance(v, bool) else _word_boolean(_as_text(v))


def _to_integer(v: Any) -> Optional[int]:
    number = _as_decimal(v)
    return int(number.to_integral_value()) if number is not None else None


def _first_item(v: Any) -> Any:
    return (v[0] if v else None) if isinstance(v, list) else v


def _joined(v: Any) -> Any:
    """A list's scalars joined with commas (objects in it are skipped); anything else unchanged."""
    if not isinstance(v, list):
        return v
    return ', '.join(_as_text(item) for item in v[:LIST_MAX] if not isinstance(item, (dict, list)))


def _text_only(change):
    return lambda v: change(v) if isinstance(v, str) else v


_TRANSFORM_STEPS = {
    'trim': _text_only(str.strip),
    'lower': _text_only(str.lower),
    'upper': _text_only(str.upper),
    'digits': lambda v: ''.join(filter(str.isdigit, _as_text(v))),
    'string': _text_or_json,
    'number': _as_decimal,
    'integer': _to_integer,
    'boolean': _to_boolean,
    'first': _first_item,
    'join': _joined,
    'length': lambda v: len(v) if isinstance(v, (str, list, dict)) else None,
}


def _apply_transform(v: Any, name: str) -> Any:
    step = _TRANSFORM_STEPS.get(name)
    return v if v is None or step is None else step(v)


_BRACE_NAME = r'\{([A-Za-z_][A-Za-z0-9_]{0,39})\}'
_BRACE = re.compile(_BRACE_NAME)
_LONE_BRACE_NAME = re.compile(r'(?<!\{)' + _BRACE_NAME + r'(?!\})')


def _brace_names(template: str) -> list:
    return _LONE_BRACE_NAME.findall(template)


def render_template(tpl: str, fields: dict) -> str:
    """Swap each `{name}` for the text of that mapped field and read nothing else (no attributes,
    no format spec, no nesting). Names that are not fields stay as written."""

    def swap(hit) -> str:
        name = hit.group(1)
        if name not in fields:
            return hit.group(0)
        return '' if fields[name] is None else _text_or_json(fields[name])

    return _BRACE.sub(swap, tpl)[:VALUE_MAX]


_EXPRESSION = re.compile(
    r'\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,39})((?:\.[A-Za-z0-9_\-]+|\[(?:\d{1,4}|\*)\])*)\s*\}\}'
)
TEMPLATE_ROOTS = ('payload', 'fields', 'event', 'delivery')
DEPTH_TEMPLATE_MAX = 6


def template_refs(value: Any) -> list:
    """(root, rest) of every `{{root.path}}` in a value, checked when an action is saved."""
    return [hit.groups() for hit in _EXPRESSION.finditer(value)] if isinstance(value, str) else []


def validate_template(value: Any, where: str) -> None:
    allowed = ', '.join(TEMPLATE_ROOTS)
    for root, rest in template_refs(value):
        if root not in TEMPLATE_ROOTS:
            raise RuleError(f'{where}: {{{{{root}...}}}} is not one of {allowed}')
        if rest:
            parse_path(rest.lstrip('.'))


def _resolve(ctx: dict, root: str, rest: str) -> Any:
    start = ctx.get(root, _MISSING)
    if start is _MISSING:
        raise TemplateError(f'{{{{{root}}}}} is not available')
    found = get_path(start, parse_path(rest.lstrip('.'))) if rest else start
    holes = isinstance(found, list) and any(item is _MISSING for item in found)
    if found is _MISSING or found is None or holes:
        raise TemplateError(f'{{{{{root}{rest}}}}} is missing in this event')
    return found


def _expression_text(ctx: dict, hit) -> str:
    resolved = _resolve(ctx, hit.group(1), hit.group(2))
    if isinstance(resolved, (dict, list)):
        return json.dumps(_plain(resolved), ensure_ascii=False, separators=(',', ':'))
    return _as_text(resolved)


def _old_style_filler(ctx: dict):
    """Replacer for the older `{name}` form: run ids first, then mapped fields."""
    event = ctx.get('event') or {}
    ids = {
        '_delivery_id': (ctx.get('delivery') or {}).get('id'),
        '_event_id': event.get('id'),
        '_hook_id': event.get('hook_id'),
    }
    mapped = ctx.get('fields') or {}

    def fill(hit) -> str:
        name = hit.group(1)
        if ids.get(name):
            return str(ids[name])
        if name not in mapped:
            return hit.group(0)  # not a field: literal text
        held = mapped[name]
        if held is None:
            raise TemplateError(f'{{{name}}} is missing in this event')
        if isinstance(held, (dict, list)):
            raise TemplateError(f'{{{name}}} is an object or a list')
        return _as_text(held)

    return fill


def render_value(value: Any, ctx: dict) -> Any:
    """Fill a single tool argument (spec 8.3).

    `{{payload.bill_full_name}}` only reads a data path: no function, import or secret. A value
    that is exactly ONE expression keeps its type (a list stays a list); inside longer text an
    object or list is written as compact JSON. A missing field raises TemplateError, so no
    recipient, amount or id goes out empty. The older `{name}` form reads a mapped field, and
    `{_delivery_id}`, `{_event_id}`, `{_hook_id}` read the ids of the run.
    """
    return _render_text(value, ctx) if isinstance(value, str) else value


def _render_text(value: str, ctx: dict) -> Any:
    alone = _EXPRESSION.fullmatch(value) if value == value.strip() else None
    if alone:
        return _plain(_resolve(ctx, alone.group(1), alone.group(2)))
    fill = _old_style_filler(ctx)
    # `{name}` is only looked for in the template's own text, never in a value already filled in,
    # so a field holding "{phone}" keeps that exact text.
    out, done = [], 0
    for hit in _EXPRESSION.finditer(value):
        out += [_LONE_BRACE_NAME.sub(fill, value[done : hit.start()]), _expression_text(ctx, hit)]
        done = hit.end()
    out.append(_LONE_BRACE_NAME.sub(fill, value[done:]))
    return ''.join(out)[:VALUE_MAX]


def render_tree(value: Any, ctx: dict, depth: int = 0) -> Any:
    """render_value applied through a JSON template of objects and lists.

    The template is parsed JSON before anything is filled in, so event text only ever lands as a
    value: it can neither add a key nor end a string.
    """
    if depth > DEPTH_TEMPLATE_MAX:
        raise TemplateError('the arguments are nested too deep')
    if not isinstance(value, (dict, list)):
        return render_value(value, ctx)
    below = depth + 1
    if isinstance(value, dict):
        return {key: render_tree(item, ctx, below) for key, item in value.items()}
    return [render_tree(item, ctx, below) for item in value]


# ---- mapping ------------------------------------------------------------------------------------


def _source_value(spec: dict, doc: Any, fields: dict) -> Any:
    if 'template' in spec:
        return render_template(spec['template'], fields)
    return get_path(doc, spec['path']) if 'path' in spec else spec.get('value')


def _typed(v: Any, kind: str) -> Any:
    """Convert a transformed value to its declared type when that is safe."""
    if kind == 'string':
        return v if isinstance(v, (dict, list)) else _as_text(v)
    if kind in ('number', 'integer'):
        number = _as_decimal(v) if isinstance(v, str) else None
        v = v if number is None else number
        if kind == 'integer' and isinstance(v, Decimal) and v == v.to_integral_value():
            v = int(v)
    return v


def _map_one(name: str, spec: dict, doc: Any, fields: dict, problems: list) -> tuple:
    """(JSON-safe value, source label) of one mapped field; problems are appended."""
    value = _source_value(spec, doc, fields)
    source = 'ok'
    if value is _MISSING:
        source = 'missing'
        if 'default' in spec:
            value, source = spec['default'], 'default'
    if value is not _MISSING:
        for transform in spec.get('transform') or []:
            value = _apply_transform(value, transform)
        if isinstance(value, str):
            value = value[:VALUE_MAX]
        kind = spec.get('type', 'any')
        if kind != 'any' and value is not None:
            value = _typed(value, kind)
            if not _matches_type(value, kind):
                problems.append(f'{name}: expected {kind}, got {type_of(value)}')
                source = 'type_error'
    required = spec.get('required')
    if value is _MISSING or (value is None and required):
        if required:
            problems.append(f'{name}: required field missing')
        value = None
    if isinstance(value, list):
        value = [item for item in value if item is not _MISSING]
    safe = _plain(value)
    if (
        isinstance(safe, (dict, list))
        and len(json.dumps(safe, ensure_ascii=False)) > FIELD_JSON_MAX
    ):
        problems.append(
            f'{name}: value larger than {FIELD_JSON_MAX} characters (map a smaller part)'
        )
        return None, 'too_large'
    return safe, source


def _map_fields(mapping: dict, doc: Any, trace: list, reveal: bool) -> tuple:
    """(fields, errors) of the mapping, with one trace step per field."""
    mapped, problems = {}, []
    for name in mapping:
        safe, source = _map_one(name, mapping[name], doc, mapped, problems)
        mapped[name] = safe
        step = {'field': name, 'source': source, 'type': type_of(safe)}
        trace.append(dict(step, value=_preview(safe)) if reveal else step)
    return mapped, problems


# ---- business key -------------------------------------------------------------------------------


def _phone_digits(text: str) -> Any:
    digits = ''.join(filter(str.isdigit, text))
    # +84 912... and 0912... are one Vietnamese number.
    if len(digits) >= 11 and digits.startswith('84'):
        digits = '0' + digits[2:]
    return digits if 6 <= len(digits) <= 15 else _MISSING


def _email_text(text: str) -> Any:
    lowered = text.lower()
    return lowered if '@' in lowered and len(lowered) <= 254 else _MISSING


def _legacy_normalise(v: Any, kind: str) -> Any:
    """The older typed normalisers: `"A-001 "` and `"a-001"` merge only where the type says so.
    _MISSING when nothing usable is left."""
    if kind == 'integer':
        return _read_integer(v)
    text = _as_text(v).strip()
    reader = {'phone': _phone_digits, 'email': _email_text}.get(kind)
    if reader is not None:
        return reader(text)
    return text if text else _MISSING


def _number_text(v: Any) -> str:
    number = _as_decimal(v)
    if number is None:
        return str(v)
    if number == number.to_integral_value():
        return str(int(number))
    return format(number.normalize(), 'f')


def _typed_part(v: Any) -> list:
    """[type, text] for one key part: the TYPED form that is hashed (spec 6.2: `1+23` differs from
    `12+3`, and `1` from `"1"`)."""
    if isinstance(v, bool):
        return ['boolean', 'true' if v else 'false']
    if isinstance(v, int):
        # 1 and 1.0 give one key, as `eq` finds them equal.
        return ['number', str(v)]
    if isinstance(v, (Decimal, float)):
        return ['number', _number_text(v)]
    # Texts that `eq` finds equal give one key.
    return ['string', unicodedata.normalize('NFC', str(v))]


def _key_part_value(part: dict, doc: Any, fields: dict) -> tuple:
    """(value, why) of one key part; why is '' or the code that stops the key."""
    if 'field' in part:
        value = fields.get(part['field'], _MISSING)
    else:
        value = get_path(doc, part['path'])
    if value is _MISSING or value is None:
        return None, 'missing_key_field'
    if isinstance(value, (dict, list)):
        return None, 'key_not_scalar'
    if part.get('normalize'):
        value = _legacy_normalise(value, part['normalize'])
        if value is _MISSING:
            return None, 'missing_key_field'
    return value, ''


def business_key(spec: dict, doc: Any, fields: dict) -> tuple:
    """(key, why).

    key is None or {"shared": namespace or "", "policy": n, "hash": sha256 hex, "ttl_s": n,
    "parts": [...]}; why is '' or a code (missing_key_field, key_not_scalar). Only types and paths
    come back in `parts`, never the values, so the hash is all that gets stored.
    """
    typed_parts, shape = [], []
    for part in spec['parts']:
        value, why = _key_part_value(part, doc, fields)
        if why:
            return None, why
        typed = _typed_part(value)
        typed_parts.append(typed)
        shape.append({'part': part.get('path') or part.get('field'), 'type': typed[0]})
    version = int(spec.get('policy_version') or 1)
    material = [[spec.get('entity') or '', version], typed_parts]
    digest = hashlib.sha256(
        json.dumps(material, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    ).hexdigest()
    key = {
        'shared': spec.get('namespace') or '',
        'policy': version,
        'hash': digest,
        'ttl_s': int(spec['ttl_s']),
        'parts': shape,
    }
    return key, ''


# ---- the whole pipeline -------------------------------------------------------------------------

_UNREADABLE_BODY = {
    'too_deep': f'payload_too_deep (nested deeper than {DEPTH_PAYLOAD_MAX})',
    'bad_json': 'invalid_json',
    'bad_utf8': 'invalid_utf8',
    'bad_number': 'number_out_of_range',
    'unsupported': 'unsupported_content_type',
}


def _schema_problems(schema: dict, doc: Any, trace: dict) -> list:
    steps, problems = [], []
    for path, spec in schema['fields'].items():
        value = get_path(doc, path)
        if value is _MISSING:
            ok = not spec['required']
            note = 'absent' if ok else 'missing'
        else:
            ok = _matches_type(value, spec['type'])
            note = 'ok' if ok else f'expected {spec["type"]}, got {type_of(value)}'
        steps.append({'path': path, 'pass': ok, 'why': note})
        if not ok:
            problems.append(f'{path}: {note}')
    trace['schema'] = steps
    return problems


class _Pass:
    """One trip of an event through the rules; each stage returns a stopping verdict or None."""

    def __init__(self, rules: dict, parsed: tuple, extra: Optional[dict], reveal: bool):
        doc, kind = parsed
        # Such as `_event` from the provider adapter (M4); the payload cannot set it itself.
        self.doc = dict(doc, **extra) if extra and isinstance(doc, dict) else doc
        self.rules, self.reveal = rules, reveal
        self.trace: dict = {'parse': kind}
        self.result = {
            'decision': 'run',
            'reason': '',
            'reasons': [],
            'fields': {},
            'business_key': None,
            'correlation': '',
            'trace': self.trace,
        }

    def stop(self, verdict: tuple) -> dict:
        decision, reason, reasons = verdict
        self.result.update(decision=decision, reason=reason, reasons=reasons)
        return self.result

    def body(self) -> Optional[tuple]:
        unreadable = _UNREADABLE_BODY.get(self.trace['parse'])
        return ('invalid', unreadable, [unreadable.split(' ')[0]]) if unreadable else None

    def schema(self) -> Optional[tuple]:
        problems = _schema_problems(self.rules['schema'], self.doc, self.trace)
        joined = '; '.join(problems[:5])
        return ('invalid', 'schema: ' + joined, ['schema_mismatch']) if problems else None

    def filter(self) -> Optional[tuple]:
        judge = _Judge(self.doc, self.reveal)
        matched = judge.run(self.rules['filter']) is True
        self.trace['filter'] = judge.steps
        if judge.faults:
            # A rule that does not fit this payload (an array where one value was expected) is
            # neither a match nor a miss: quarantine, with the reason (spec section 5).
            return 'invalid', 'filter: ' + '; '.join(judge.faults[:3]), ['quantifier_required']
        if matched:
            return None
        codes = [step['code'] for step in judge.steps if not step['pass'] and step.get('code')]
        if not codes:
            return 'filtered', 'filter_mismatch', ['filter_mismatch']
        return 'filtered', codes[0], list(dict.fromkeys(codes))[:10]

    def mapping(self) -> Optional[tuple]:
        steps: list = []
        fields, problems = _map_fields(self.rules['mapping'], self.doc, steps, self.reveal)
        self.trace['mapping'] = steps
        self.result['fields'] = fields
        if not problems and len(json.dumps(fields, ensure_ascii=False)) > FIELDS_JSON_MAX:
            problems.append(f'mapped fields larger than {FIELDS_JSON_MAX} characters together')
            self.result['fields'] = {}
        joined = '; '.join(problems[:5])
        return ('invalid', 'mapping: ' + joined, ['mapping_error']) if problems else None

    def correlation(self) -> None:
        found = get_path(self.doc, self.rules['correlation'])
        if found is _MISSING or found is None or isinstance(found, (dict, list)):
            return
        self.result['correlation'] = _as_text(found)[:CORRELATION_MAX]

    def dedup(self) -> Optional[tuple]:
        spec = self.rules['dedup']
        key, why = business_key(spec, self.doc, self.result['fields'])
        if key is None:
            self.trace['business_key'] = {'value': None, 'missing': spec['missing'], 'code': why}
            return ('invalid', why, [why]) if spec['missing'] == 'quarantine' else None
        self.result['business_key'] = key
        shown = {
            'policy': key['policy'],
            'hash': key['hash'][:16],
            'ttl_s': key['ttl_s'],
            'parts': key['parts'],
            'shared': key['shared'],
        }
        if self.reveal:
            fields = self.result['fields']
            shown['values'] = [_preview(fields_get(self.doc, fields, p)) for p in spec['parts']]
        self.trace['business_key'] = shown
        return None


def evaluate(
    rules: dict, body: bytes, content_type: str, extra: Optional[dict] = None, reveal: bool = False
) -> dict:
    """Parse, then schema, filter, mapping and the dedup key; pure and deterministic.

    The result has:
      decision      "run", "invalid" or "filtered"
      reason        a reason code (missing_field, status_mismatch...) or the schema/mapping problem
      reasons       codes of all failing conditions
      fields        the mapped fields (JSON-safe), {} without a mapping
      business_key  None or {"shared", "policy", "hash", "ttl_s", "parts"}
      correlation   the value at rules.correlation (an order id to find in the log), else ""
      trace         {"parse": kind, "schema": [...], "filter": [...], "mapping": [...],
                     "business_key": {...}}
    `reveal`, for simulations only, adds the values seen to the trace; stored traces never have
    them.
    """
    if not rules:
        rules = {}
    trip = _Pass(rules, parse_payload(body, content_type), extra, reveal)
    for wanted, stage in (
        (bool(rules), trip.body),
        (bool(rules.get('schema')), trip.schema),
        (bool(rules.get('filter')), trip.filter),
        (bool(rules.get('mapping')), trip.mapping),
    ):
        verdict = stage() if wanted else None
        if verdict:
            return trip.stop(verdict)
    if rules.get('correlation'):
        trip.correlation()
    verdict = trip.dedup() if rules.get('dedup') else None
    return trip.stop(verdict) if verdict else trip.result


def fields_get(doc: Any, fields: dict, part: dict) -> Any:
    return fields.get(part['field']) if 'field' in part else get_path(doc, part['path'])


def fields_text(fields: dict) -> str:
    """`name: value` lines, one per mapped field, for the run's prompt (inside the DATA block)."""

    def line(name, value) -> str:
        if isinstance(value, (dict, list)):
            shown = json.dumps(value, ensure_ascii=False)
        else:
            shown = _as_text(value)
        return f'{name}: {shown[:VALUE_MAX]}'

    return '\n'.join(line(name, value) for name, value in (fields or {}).items())
