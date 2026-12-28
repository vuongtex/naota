"""Webhook rules: check them before saving, then judge one event. Pure computation."""
import functools
import hashlib
import re
import unicodedata
from decimal import Decimal

from webhook_json import (
    MISSING, BodyError, as_decimal, body_kind, dumps, is_number, kind_of, loads, number_text,
    parse_body, parse_number, plain, whole,
)
from webhook_words import config_error

# All imposed by the rule format customers already have on disk.
MAX_RULE_BYTES = 16 * 1024
MAX_PATH, MAX_SEGMENTS, MAX_NODES, MAX_LEVELS, MAX_IN = 200, 12, 100, 8, 50
MAX_FIELDS, MAX_TRANSFORMS, MAX_KEY_PARTS, MAX_ITEMS = 40, 6, 6, 500
MAX_TEXT, MAX_BLOCK, MAX_ALL_FIELDS = 2000, 4000, 32000
MAX_SHOWN = 120  # a value in the trace
EXACT_DIGITS = 15  # a computed number longer than this is delivered as text, or a receiver would round it
TTL_RANGE = (60, 31622400)

TYPES = ("string", "number", "integer", "boolean", "object", "array", "any")
PRESENCE = ("exists", "missing", "empty", "not_empty")
ORDERED = ("gt", "gte", "lt", "lte")
TEXTUAL = ("contains", "starts_with", "ends_with")
OPS = ("eq", "ne", "in", "not_in") + PRESENCE + ORDERED + TEXTUAL
TRANSFORMS = ("trim", "lower", "upper", "digits", "string", "number", "integer", "boolean", "first", "join", "length")
NORMALIZE = ("string", "integer", "email", "phone")
_BLOCKS = ("schema", "filter", "mapping", "dedup", "business_key", "correlation")
_NAME = re.compile(r"[^.\[\]]+")
_INDEX = re.compile(r"\[(\d{1,9}|\*)\]")
_FIELD_NAME = re.compile(r"\w{1,40}")
_SLUG = re.compile(r"[a-z0-9._-]{1,40}")
FIELD_SLOT = re.compile(r"\{([^{}.\[\]\x00-\x1f]{1,64})\}")


class RuleError(ValueError):
    """Something in the settings is wrong. `key` names a sentence in webhook_words.CONFIG_ERROR, `where` opens it."""

    def __init__(self, where, key, **slots):
        self.where, self.key, self.slots = where, key, slots
        super().__init__(where + config_error(key, **slots))


def need(ok, where, key, **slots):
    if not ok:
        raise RuleError(where, key, **slots)


def is_bool(value):
    return isinstance(value, bool)


def is_plain(value):
    return not isinstance(value, (dict, list))


def loads_strict(text, key):
    """Settings may arrive as the text of a JSON document."""
    try:
        return loads(text)
    except BodyError as error:
        why = error.why or str(error)
    except (RecursionError, UnicodeEncodeError) as error:
        why = type(error).__name__
    raise RuleError("", key, error=why)


# ---- paths ----

@functools.lru_cache(maxsize=4096)
def _segments(text):
    if text == "$":
        return ()
    rest = text[2:] if text.startswith("$.") else text[1:] if text.startswith("$[") else text
    out, pos = [], 0
    while pos < len(rest):
        if rest[pos] == "[":
            match = _INDEX.match(rest, pos)
            token = match and (None if match.group(1) == "*" else int(match.group(1)))
        else:
            if out:
                if rest[pos] != ".":
                    return None
                pos += 1
            match = _NAME.match(rest, pos)
            token = match and match.group()
        if not match:
            return None
        out.append(token)
        pos = match.end()
    return tuple(out)


def parse_path(raw, where="", star=True):
    """Segments of a path: names, indexes, and None for the one allowed [*]."""
    segments = _segments(raw.strip()) if isinstance(raw, str) and len(raw.strip()) <= MAX_PATH else None
    need(segments is not None and (segments or raw.strip() == "$"), where, "path_bad", path=repr(raw))
    need(len(segments) <= MAX_SEGMENTS, where, "path_deep", path=repr(raw))
    need(segments.count(None) <= 1 or not star, where, "path_one_star", path=repr(raw))
    need(star or None not in segments, where, "path_no_star", path=repr(raw))
    return segments


def get(doc, segments):
    """The value at a path without [*]."""
    for part in segments:
        if isinstance(part, str):
            if not isinstance(doc, dict) or part not in doc:
                return MISSING
        elif not isinstance(doc, list) or part >= len(doc):
            return MISSING
        doc = doc[part]
    return doc


def _spread(doc, segments):
    """Values under [*]: (problem, list)."""
    at = segments.index(None)
    array = get(doc, segments[:at])
    if array is MISSING:
        return "missing_field", []
    if not isinstance(array, list):
        return "type_mismatch", []
    return "", [get(item, segments[at + 1:]) for item in array[:MAX_ITEMS + 1]]


def get_all(doc, segments):
    """The value at any path; [*] gives the list of what is there."""
    if None not in segments:
        return get(doc, segments)
    problem, many = _spread(doc, segments)
    return MISSING if problem else [v for v in many if v is not MISSING]


# ---- types and conversions ----

def _has_type(value, want):
    if want == "any":
        return True
    if want == "integer":
        return whole(value) is not None
    return kind_of(value) == want


def _convert(value, want):
    """Turn a scalar into another type, or MISSING when that would be a guess."""
    kind = kind_of(value)
    if want == "string":
        if kind == "number":
            return str(value) if isinstance(value, int) else format(as_decimal(value), "f")
        return ("true" if value else "false") if kind == "boolean" else value if kind == "string" else MISSING
    if want in ("number", "integer"):
        number = value if kind == "number" else parse_number(value) if kind == "string" else MISSING
        if want == "number" or number is MISSING:
            return number
        integer = whole(number)
        return MISSING if integer is None else integer
    if kind == "string":
        value = value.strip().lower()
        return True if value in ("true", "1") else False if value in ("false", "0", "") else MISSING
    return value if kind == "boolean" else MISSING


def _fold(text, strict_case):
    text = unicodedata.normalize("NFC", text)
    return text if strict_case else unicodedata.normalize("NFC", text.casefold())


# ---- checking ----

def _known(block, allowed, where, key, **slots):
    for name in block:
        need(name in allowed, where, key, name=name, **slots)


def check_schema(raw):
    """Canonical form of a schema, or RuleError. Also used for schemas plugins declare, some without the word `fields`."""
    if isinstance(raw, dict) and raw and "fields" not in raw and all(isinstance(spec, dict) for spec in raw.values()):
        raw = {"fields": raw}
    need(isinstance(raw, dict) and isinstance(raw.get("fields"), dict), "", "schema_fields")
    _known(raw, ("fields",), "", "part_unknown", part="schema")
    need(len(raw["fields"]) <= MAX_FIELDS, "", "fields_many", part="schema", most=MAX_FIELDS)
    out = {}
    for path, spec in raw["fields"].items():
        where = f"schema field {path}: "
        parse_path(path, star=False)
        spec = {"type": spec} if isinstance(spec, str) else spec
        need(isinstance(spec, dict), where, "object_expected")
        _known(spec, ("type", "required"), where, "key_unknown")
        kind = spec.get("type", "any")
        need(isinstance(kind, str) and kind in TYPES, where, "type_unknown", name=kind)
        need(is_bool(spec.get("required", False)), where, "true_false", name="required")
        out[path] = {"type": kind, "required": spec.get("required", False)}
    return {"fields": out}


_LEAF = ("path", "op", "value", "quantifier", "case_sensitive", "case", "as", "reason")


def _check_leaf(node, lead, lenient):
    _known(node, _LEAF, lead, "condition_unknown")
    op = node.get("op", "eq")
    need(isinstance(op, str) and op in OPS, lead, "op_unknown", name=op)
    segments = parse_path(node.get("path", ""), lead)
    where = f"{lead}filter on {node['path']}: "
    quantifier, cast, reason = node.get("quantifier"), node.get("as"), node.get("reason")
    need(quantifier or None not in segments or lenient, where, "quantifier_needed")
    need(quantifier in (None, "", "any", "all"), where, "quantifier")
    need(cast in (None, "", "number", "integer", "string", "boolean"), where, "as")
    need(reason in (None, "") or (isinstance(reason, str) and re.fullmatch(r"[a-z0-9_]{1,64}", reason)), where, "reason")
    strict_case = node.get("case_sensitive", True)
    need(is_bool(strict_case), where, "true_false", name="case_sensitive")
    need(node.get("case") in (None, "sensitive", "insensitive"), where, "case")
    out = {"path": node["path"], "op": op, **({"quantifier": quantifier} if quantifier else {})}
    if op not in PRESENCE:
        need("value" in node, where, "value_needed", op=op)
        value = out["value"] = node["value"]
        if op in ("in", "not_in"):
            need(isinstance(value, list) and 0 < len(value) <= MAX_IN, where, "value_list", op=op, most=MAX_IN)
            need(all(is_plain(v) for v in value), where, "values_plain")
        else:
            need(is_plain(value), where, "value_plain")
        if op in ORDERED:
            need(is_number(value), where, "value_number", op=op)
        elif op in TEXTUAL:
            need(isinstance(value, str), where, "value_text", op=op)
        need(all(len(v) <= MAX_TEXT for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)), where, "value_long")
    out["case_sensitive"] = strict_case and node.get("case") != "insensitive"
    if cast:
        out["as"] = cast
    if reason:
        out["reason"] = reason
    return out


def check_filter(raw, lead="", lenient=False):
    count = [0]

    def walk(node, level):
        count[0] += 1
        need(count[0] <= MAX_NODES, lead, "nodes_many", most=MAX_NODES)
        need(level <= MAX_LEVELS, lead, "levels_many", most=MAX_LEVELS)
        need(isinstance(node, dict), lead, "condition_object")
        for join in ("all", "any", "not"):
            if join not in node:
                continue
            need(len(node) == 1, lead, "stands_alone", name=join)
            if join == "not":
                return {"not": walk(node["not"], level + 1)}
            need(isinstance(node[join], list) and node[join], lead, "list_needed", name=join)
            return {join: [walk(n, level + 1) for n in node[join]]}
        return _check_leaf(node, lead, lenient)

    return walk(raw, 1)


def _check_mapping(raw):
    need(isinstance(raw, dict), "", "mapping_object")
    need(len(raw) <= MAX_FIELDS, "", "fields_many", part="mapping", most=MAX_FIELDS)
    out = {}
    for name, spec in raw.items():
        need(_FIELD_NAME.fullmatch(name), "", "field_name", name=repr(name))
        where = f"mapping {name}: "
        spec = {"path": spec} if isinstance(spec, str) else spec
        need(isinstance(spec, dict), where, "path_or_object")
        _known(spec, ("path", "template", "value", "type", "transform", "default", "required"), where, "key_unknown")
        sources = [k for k in ("path", "template", "value") if k in spec]
        need(len(sources) == 1, where, "source_needed")
        row = {sources[0]: spec[sources[0]]}
        if sources[0] == "path":
            parse_path(spec["path"])
        elif sources[0] == "value":
            need(is_plain(spec["value"]), where, "constant_plain")
        else:
            need(isinstance(spec["template"], str), where, "template_text")
            need(len(spec["template"]) <= MAX_TEXT, where, "template_long")
            for used in FIELD_SLOT.findall(spec["template"]):
                need(used in out, where, "template_order", name=used)
        row["type"] = spec.get("type", "any")
        need(isinstance(row["type"], str) and row["type"] in TYPES, where, "type_unknown", name=row["type"])
        steps = spec.get("transform") or []
        steps = [steps] if isinstance(steps, str) else steps
        need(isinstance(steps, list) and len(steps) <= MAX_TRANSFORMS and all(isinstance(s, str) and s in TRANSFORMS for s in steps),
             where, "transforms", names=", ".join(TRANSFORMS), most=MAX_TRANSFORMS)
        row["transform"] = list(steps)
        if "default" in spec:
            need(is_plain(spec["default"]), where, "default_plain")
            row["default"] = spec["default"]
        row["required"] = spec.get("required", False)
        need(is_bool(row["required"]), where, "true_false", name="required")
        out[name] = row
    return out


def _slug(raw, part, name):
    text = raw.strip().lower() if isinstance(raw, str) else raw or ""
    need(text == "" or (isinstance(text, str) and _SLUG.fullmatch(text)), "", "slug", part=part, name=name)
    return text


def _key_field(name, part, mapping):
    need(isinstance(name, str) and name in mapping, "", "key_field", part=part, name=repr(name))
    return name


def _old_key(raw, mapping):
    """The older `business_key` block, written as `dedup` parts."""
    part = "business_key"
    need(isinstance(raw, dict), "", "part_object", part=part)
    _known(raw, ("namespace", "entity", "path", "field", "type", "ttl_s", "on_missing"), "", "part_unknown", part=part)
    entity = _slug(raw.get("entity"), part, "entity")
    need(entity, "", "entity_needed")
    need(not (raw.get("path") and raw.get("field")), "", "path_and_field")
    if raw.get("field"):
        source = {"field": _key_field(raw["field"], part, mapping)}
    else:
        parse_path(raw.get("path", ""), star=False)
        source = {"path": raw["path"]}
    need(raw.get("type", "string") in NORMALIZE, "", "key_type", names=", ".join(NORMALIZE))
    need(raw.get("on_missing", "accept") in ("accept", "reject"), "", "on_missing")
    return {"parts": [{**source, "normalize": raw.get("type", "string")}], "policy_version": 1, "entity": entity,
            "ttl_s": _ttl(raw.get("ttl_s", 2592000)), "missing": "quarantine" if raw.get("on_missing") == "reject" else "accept",
            "namespace": _slug(raw.get("namespace"), part, "namespace")}


def _ttl(raw):
    need(is_number(raw), "", "ttl_number")
    need(whole(raw) is not None and TTL_RANGE[0] <= raw <= TTL_RANGE[1], "", "ttl_range", low=TTL_RANGE[0], high=TTL_RANGE[1])
    return whole(raw)


def _check_dedup(raw, mapping):
    need(isinstance(raw, dict), "", "part_object", part="dedup")
    _known(raw, ("policy_version", "business_paths", "fields", "parts", "ttl_s", "missing", "namespace", "entity"), "", "part_unknown", part="dedup")
    parts = raw.get("parts")
    if parts is None:
        lists = [raw.get(k) or [] for k in ("business_paths", "fields")]
        need(all(isinstance(x, list) for x in lists) and any(lists), "", "key_needed")
        parts = [{"path": p} for p in lists[0]] + [{"field": f} for f in lists[1]]
    need(isinstance(parts, list) and parts and not (raw.get("parts") and (raw.get("business_paths") or raw.get("fields"))), "", "key_needed")
    need(len(parts) <= MAX_KEY_PARTS, "", "key_parts", most=MAX_KEY_PARTS)
    clean = []
    for part in parts:
        need(isinstance(part, dict) and ("path" in part) != ("field" in part) and set(part) <= {"path", "field", "normalize"}, "", "key_needed")
        if "path" in part:
            parse_path(part["path"], star=False)
        else:
            _key_field(part["field"], "dedup", mapping)
        need(part.get("normalize", "string") in NORMALIZE, "", "key_type", names=", ".join(NORMALIZE))
        clean.append(dict(part))
    version = whole(raw.get("policy_version", 1))
    need(version is not None and 1 <= version <= 9999, "", "policy_version")
    out = {"parts": clean, "policy_version": version}
    if raw.get("entity") is not None:
        out["entity"] = _slug(raw["entity"], "dedup", "entity")
    out["ttl_s"] = _ttl(raw.get("ttl_s", 604800))
    out["missing"] = raw.get("missing", "quarantine")
    need(out["missing"] in ("quarantine", "accept"), "", "dedup_missing")
    out["namespace"] = _slug(raw.get("namespace"), "dedup", "namespace")
    return out


def _slim(rules):
    """Rules without the cells saving fills in, so a stored set is never refused for its size."""
    def leaf(node):
        if isinstance(node, dict):
            return {k: leaf(v) for k, v in node.items() if not (k == "case_sensitive" and v is True)}
        return [leaf(n) for n in node] if isinstance(node, list) else node

    out = dict(rules)
    if "schema" in out:
        out["schema"] = {"fields": {p: s if s["required"] else s["type"] for p, s in out["schema"]["fields"].items()}}
    if "filter" in out:
        out["filter"] = leaf(out["filter"])
    if "mapping" in out:
        idle = {"type": "any", "transform": [], "required": False}
        out["mapping"] = {
            n: s["path"] if s == {"path": s.get("path"), **idle}
            else {k: v for k, v in s.items() if k not in idle or idle[k] != v}
            for n, s in out["mapping"].items()
        }
    return out


def normalize(raw, lenient=False):
    """The stored form of a rule set. `lenient` is for rules already on disk."""
    if raw is None or raw == "":
        return {}
    try:
        text = raw if isinstance(raw, str) else dumps(raw)
        size = len(text.encode("utf-8"))
    except (RecursionError, UnicodeEncodeError, TypeError, ValueError) as error:
        raise RuleError("", "rules_json", error=type(error).__name__) from None
    need(size <= 4 * MAX_RULE_BYTES, "", "rules_large", kb=MAX_RULE_BYTES // 1024)
    if isinstance(raw, str):
        raw = loads_strict(raw, "rules_json")
    if raw is None:
        return {}
    need(isinstance(raw, dict), "", "part_object", part="rules")
    _known(raw, _BLOCKS, "", "rule_unknown")
    need(not (raw.get("dedup") and raw.get("business_key")), "", "two_keys")
    # An empty block means "not used"; anything else of the wrong shape is a mistake to point out.
    given = {name: block for name, block in raw.items() if block not in (None, {}, "")}
    out = {}
    if "schema" in given:
        out["schema"] = check_schema(given["schema"])
    if "filter" in given:
        out["filter"] = check_filter(given["filter"], lenient=lenient)
    if "mapping" in given:
        out["mapping"] = _check_mapping(given["mapping"])
    if "dedup" in given:
        out["dedup"] = _check_dedup(given["dedup"], out.get("mapping", {}))
    if "business_key" in given:
        out["dedup"] = _old_key(given["business_key"], out.get("mapping", {}))
    if "correlation" in given:
        need(isinstance(given["correlation"], str), "", "correlation")
        parse_path(given["correlation"], star=False)
        out["correlation"] = given["correlation"]
    if size > MAX_RULE_BYTES:
        need(len(dumps(_slim(out)).encode("utf-8")) <= MAX_RULE_BYTES, "", "rules_large", kb=MAX_RULE_BYTES // 1024)
    return out


@functools.lru_cache(maxsize=256)
def _stored(text):
    return normalize(text, lenient=True)


# ---- judging ----

def _kind(value):
    """The type as the owner reads it: whole numbers apart from other numbers."""
    return "integer" if isinstance(value, int) and not is_bool(value) else kind_of(value)


def _bare(value):
    """A value for the page and the receiver, without the entries that lack the field asked for."""
    if isinstance(value, list):
        return [plain(v) for v in value if v is not MISSING]
    if value is MISSING:
        return None
    value, text = plain(value), number_text(value) if isinstance(value, Decimal) else ""
    return text if isinstance(value, int) and len(text.strip("-0")) > EXACT_DIGITS else value


def _shown(value):
    """A value in the trace, short enough for one line."""
    value = _bare(value)
    text = value if isinstance(value, str) else dumps(value, spaced=True) if isinstance(value, (dict, list)) else ""
    return text[:MAX_SHOWN] + "\u2026" if len(text) > MAX_SHOWN else value


def with_event(doc, event):
    """The document a path walks through: the body, and what the signature says about it."""
    return {**doc, "_event": event or {"provider": "none", "type": "", "id": "", "occurred_at": ""}} if isinstance(doc, dict) else doc


def _same(value, want, strict_case):
    """Two values of different kinds can be compared: they differ."""
    if value is MISSING or want is MISSING or kind_of(value) != kind_of(want):
        return False
    if isinstance(want, str):
        return _fold(value, strict_case) == _fold(want, strict_case)
    return as_decimal(value) == as_decimal(want) if is_number(want) else value == want


def _there(value, node):
    return value is not MISSING


def _hollow(value, node):
    return value is MISSING or value is None or value == "" or (isinstance(value, (list, dict)) and not value)


def _among(value, node):
    want = node["value"]
    return any(_same(value, w, node["case_sensitive"]) for w in (want if isinstance(want, list) else [want]))


def _distance(value, node):
    """-1, 0 or 1: below, at or above the number of the rule."""
    if not is_number(value):
        return None
    value, want = as_decimal(value), as_decimal(node["value"])
    return (value > want) - (value < want)


def _place_in_text(value, node):
    """Where the text of the rule stands in the value: any of "in", "start", "end"."""
    if not isinstance(value, str):
        return None
    value, want = _fold(value, node["case_sensitive"]), _fold(node["value"], node["case_sensitive"])
    return {name for name, holds in (("in", want in value), ("start", value.startswith(want)), ("end", value.endswith(want))) if holds}


# What each operator looks at, and which findings satisfy it. A look that gives None cannot tell.
_LOOKS = {
    "exists": (_there, True.__eq__), "missing": (_there, False.__eq__), "empty": (_hollow, True.__eq__), "not_empty": (_hollow, False.__eq__),
    "eq": (_among, True.__eq__), "in": (_among, True.__eq__), "ne": (_among, False.__eq__), "not_in": (_among, False.__eq__),
    "gt": (_distance, {1}.__contains__), "gte": (_distance, {0, 1}.__contains__),
    "lt": (_distance, {-1}.__contains__), "lte": (_distance, {-1, 0}.__contains__),
    "contains": (_place_in_text, lambda found: "in" in found), "starts_with": (_place_in_text, lambda found: "start" in found),
    "ends_with": (_place_in_text, lambda found: "end" in found),
}
_CODES = {"exists": "missing_field", "missing": "field_present"}


def _test_one(node, value, last):
    """One condition on one value: (True, False or None for unknown; reason code)."""
    op, cast = node["op"], node.get("as")
    look, fits = _LOOKS[op]
    if op not in PRESENCE:
        if value is MISSING:
            return None, "missing_field"
        if cast:  # only what arrived is converted; the value in the rule keeps its own type
            blank = cast == "boolean" and isinstance(value, str) and not value.strip()
            value = MISSING if blank else _convert(value, cast)
    found = None if value is MISSING and op not in PRESENCE else look(value, node)
    if found is None:
        return None, "type_mismatch"
    return fits(found), _CODES.get(op) or (f"{last}_mismatch" if last else "filter_mismatch")


def _test_many(node, many, last):
    """The same on a list, by its quantifier."""
    op, quantifier = node["op"], node.get("quantifier")
    if not quantifier:
        return False, "quantifier_required"
    if not many and op == "missing":
        return True, ""
    if not many:
        return False, "missing_field" if op == "exists" else "empty_array"
    found = [_test_one(node, v, last) for v in many[:MAX_ITEMS]]
    if len(many) > MAX_ITEMS:
        found.append((None, "evaluation_error"))  # the rest was not looked at: do not guess
    deciding = quantifier == "any"
    return next((f for f in found if f[0] is deciding), next((f for f in found if f[0] is None), (not deciding, found[0][1])))


def _judge_leaf(node, doc, rows, values):
    segments = parse_path(node["path"])
    last = next((s for s in reversed(segments) if isinstance(s, str)), "")
    if None in segments:
        problem, seen = _spread(doc, segments)
        seen = MISSING if problem else seen
    else:
        seen = get(doc, segments)
    if isinstance(seen, list) and (None in segments or node["op"] not in PRESENCE):
        state, code = _test_many(node, seen, last)
    else:
        state, code = _test_one(node, seen, last)
    row = {"path": node["path"], "op": node["op"], "pass": state is True, "type": _kind(seen)}
    if state is not True:
        row["code"] = node["reason"] if node.get("reason") and code not in BROKEN else code
    if values:
        if "value" in node:
            row["value"] = node["value"]
        row["actual"] = _shown(seen)
    rows.append(row)
    return state


BROKEN = ("quantifier_required", "evaluation_error")  # the rule could not be judged: never run, whatever the rest says


def _judge(node, doc, rows, values):
    """True, False, or None for unknown. `rows` tells every step looked at; the first one that settles a list ends it."""
    if "not" in node:
        state = _judge(node["not"], doc, rows, values)
        if state is True:
            rows.append({"path": "(not)", "op": "not", "pass": False, "type": "", "code": "excluded_by_not"})
        return None if state is None else not state
    if "op" in node:
        return _judge_leaf(node, doc, rows, values)
    join, unknown = "all" if "all" in node else "any", False
    for part in node[join]:
        state = _judge(part, doc, rows, values)
        if state is (join == "any"):
            return state
        unknown |= state is None
    return None if unknown else join == "all"


def _codes(rows):
    return list(dict.fromkeys(row["code"] for row in rows if "code" in row))


def matches(condition, doc, event=None):
    """Judge one condition tree (an action's `when`): (runs, reason codes)."""
    rows = []
    state = _judge(check_filter(condition, lenient=True), with_event(doc, event), rows, False)
    codes = _codes(rows)
    broken = [code for code in codes if code in BROKEN]
    return state is True and not broken, broken or ([] if state is True else codes)


def schema_rows(schema, doc, event=None):
    rows, doc = [], with_event(doc, event)
    for path, spec in schema["fields"].items():
        segments = parse_path(path)
        found = _spread(doc, segments)[1] if None in segments else [get(doc, segments)]
        found = [v for v in found[:MAX_ITEMS] if v is not MISSING]
        wrong = next((v for v in found if not _has_type(v, spec["type"])), MISSING)
        why = f"expected {spec['type']}, got {_kind(wrong)}" if wrong is not MISSING else \
            "ok" if found else "missing" if spec["required"] else "absent"
        rows.append({"path": path, "pass": why in ("ok", "absent"), "why": why})
    return rows


def _transform(value, step):
    """One step. A value the step has nothing to do with stays as it is; a failed conversion gives None."""
    kind = kind_of(value)
    if step in ("trim", "lower", "upper"):
        return value if kind != "string" else value.strip() if step == "trim" else value.lower() if step == "lower" else value.upper()
    if step == "first":
        return value if kind != "array" else value[0] if value else None
    if step == "length":
        return len(value) if kind in ("string", "array", "object") else None
    if step == "join":
        return ", ".join(_spelled(v) for v in value if v is not MISSING and is_plain(v)) if kind == "array" else value
    if step in ("string", "digits"):
        text = _spelled(value)
        return text if step == "string" else "".join(c for c in text if c in "0123456789")
    if step == "integer":
        number = _convert(value, "number")
        return None if number is MISSING else int(number)
    if step == "number":
        return None if (number := _convert(value, "number")) is MISSING else as_decimal(number)
    if step == "boolean" and kind == "number":
        return bool(value) if value in (0, 1) else None
    out = _convert(value, step)
    return None if out is MISSING else out


def _map_one(spec, doc, fields):
    """(value, where it comes from)."""
    if "template" in spec:
        return FIELD_SLOT.sub(lambda m: _spelled(fields.get(m.group(1))), spec["template"]), "ok"
    value, source = spec.get("value"), "ok"
    if "path" in spec:
        segments = parse_path(spec["path"])
        problem, value = _spread(doc, segments) if None in segments else ("", get(doc, segments))
        value = MISSING if problem else value
    if value is MISSING or (value is None and "path" not in spec):
        value, source = (spec["default"], "default") if "default" in spec else (None, "missing")
    for step in spec["transform"]:
        if value is not None and value is not MISSING:
            value = _transform(value, step)
    as_words = spec["type"] == "string" and (is_number(value) or is_bool(value))
    if as_words or (spec["type"] in ("number", "integer") and isinstance(value, str)):
        fitting = _convert(value, spec["type"])
        fitting = as_decimal(fitting) if spec["type"] == "number" and fitting is not MISSING else fitting
        value = value if fitting is MISSING else fitting
    return value, source  # MISSING: a list whose first entry lacks the field


def _trouble(value, spec):
    """What is wrong with a mapped value, in the order the owner reads it."""
    out = []
    if value is not None and not _has_type(value, spec["type"]):
        out.append(f"expected {spec['type']}, got {_kind(value)}")
    if spec["required"] and (value is None or value is MISSING):
        out.append("required field missing")
    if isinstance(value, (dict, list)):
        if isinstance(value, list) and len(value) > MAX_ITEMS:
            out.append(f"more than {MAX_ITEMS} entries, map a smaller part")
        elif len(dumps(_bare(value))) > MAX_BLOCK:
            out.append(f"longer than {MAX_BLOCK} characters, map a smaller part")
    return out


def _spelled(value):
    """A value as part of a text the owner composes."""
    if value is None or value is MISSING:
        return ""
    return dumps(_bare(value), spaced=True) if isinstance(value, (dict, list)) else as_text(value)


def as_text(value):
    """A value placed inside a sentence."""
    if isinstance(value, str):
        return value
    text = _convert(value, "string")
    return dumps(value) if text is MISSING else text


def _legacy_key(value, how):
    text = _convert(value, "string").strip()
    if how == "integer":
        number = whole(value) if is_number(value) else whole(parse_number(text))
        return None if number is None else ("number", str(number))
    if how == "email":
        text = text.lower()
        return ("string", text) if "@" in text and len(text) <= 254 else None
    if how == "phone":
        text = "".join(c for c in text if c in "0123456789")
        if len(text) >= 11 and text.startswith("84"):
            text = "0" + text[2:]
        return ("string", text) if 6 <= len(text) <= 15 else None
    return ("string", text) if text else None


def business_key(dedup, doc, fields, hook_id, test=False):
    """(problem code, {"scope", "key", "ttl_s", "types", "values"} or None)."""
    parts, raw = [], []
    for part in dedup["parts"]:
        value = get(doc, parse_path(part["path"])) if "path" in part else fields.get(part["field"], MISSING)
        if isinstance(value, (dict, list)):
            return "key_not_scalar", None
        pair = None
        if value is not None and value is not MISSING:
            if part.get("normalize"):
                pair = _legacy_key(value, part["normalize"])
            elif isinstance(value, str):
                pair = ("string", unicodedata.normalize("NFC", value))
            elif isinstance(value, bool):
                pair = ("boolean", "true" if value else "false")
            else:
                pair = ("number", number_text(value))
        if pair is None:
            return "missing_key_field", None
        parts.append([pair[0], unicodedata.normalize("NFC", pair[1])])
        raw.append(value)
    version, space = dedup["policy_version"], dedup.get("namespace")
    scope = f"ns:{space}:v{version}" if space else f"hook:{hook_id}:v{version}"
    seed = dumps([[dedup.get("entity") or "", version], parts])
    return "", {"scope": ("test:" if test else "") + scope,
                "key": hashlib.sha256(seed.encode("utf-8")).hexdigest(), "ttl_s": dedup["ttl_s"],
                "types": [kind for kind, _ in parts], "values": raw}


def _verdict(decision, reasons, reason="", **more):
    out = {"decision": decision, "reason": reason or (reasons[0] if reasons else ""), "reasons": reasons, "fields": {},
           "trace": {}, "business_key": None, "correlation": "", "doc": MISSING}
    out.update(more)
    return out


_BAD_BODY = {"invalid_json": "bad_json", "number_out_of_range": "bad_number", "invalid_utf8": "bad_utf8", "payload_too_deep": "bad_depth"}


def evaluate(rules, body, content_type, hook_id="", event=None, test=False, values=False):
    """Judge one event. Any trouble quarantines it (`invalid`), never runs it."""
    trace = {}
    try:
        rules = _stored(dumps(rules) if rules else "")
        if rules:
            trace["parse"] = body_kind(content_type, body) if body.strip() else "text"
        try:
            doc = parse_body(body, content_type)
        except BodyError as error:
            if not rules:
                return _verdict("run", [])
            if body.strip():
                trace["parse"] = _BAD_BODY.get(error.code, trace["parse"])
                return _verdict("invalid", [error.code], trace=trace)
            doc = MISSING
        return _evaluate(rules, doc, trace, hook_id, event, test, values)
    except Exception:  # hostile data or a broken rule: keep the event for the owner
        return _verdict("invalid", ["evaluation_error"], trace=trace)


def _evaluate(rules, given, trace, hook_id, event, test, values):
    seen, doc = {"trace": trace, "doc": given}, with_event({} if given is MISSING else given, event)
    if "correlation" in rules:
        text = _convert(get(doc, parse_path(rules["correlation"])), "string")
        seen["correlation"] = "" if text is MISSING else text[:120]
    if "schema" in rules:
        trace["schema"] = schema_rows(rules["schema"], given if given is not MISSING else {}, event)
        wrong = [f"{row['path']}: {row['why']}" for row in trace["schema"] if not row["pass"]]
        if wrong:
            return _verdict("invalid", ["schema_mismatch"], "schema: " + "; ".join(wrong), **seen)
    if "filter" in rules:
        rows = trace["filter"] = []
        state, codes = _judge(rules["filter"], doc, rows, values), _codes(rows)
        broken = [row for row in rows if row.get("code") in BROKEN]
        if broken:
            return _verdict("invalid", _codes(broken), "filter: " + "; ".join(f"{r['path']}: {r['code']}" for r in broken), **seen)
        if state is not True:
            return _verdict("filtered", codes or ["filter_mismatch"], **seen)
    fields = seen["fields"] = {}
    if "mapping" in rules:
        wrong = _map_all(rules["mapping"], doc, fields, trace, values)
        if wrong:
            return _verdict("invalid", ["mapping_error"], "mapping: " + "; ".join(wrong), **{**seen, "correlation": ""})
    if "dedup" in rules:
        dedup = rules["dedup"]
        problem, key = business_key(dedup, doc, fields, hook_id, test)
        if problem:
            trace["business_key"] = {"value": None, "missing": dedup["missing"], "code": problem}
            if dedup["missing"] != "accept":
                return _verdict("invalid", [problem], **seen)
        else:
            types, given = key.pop("types"), key.pop("values")
            trace["business_key"] = {
                "policy": dedup["policy_version"], "hash": key["key"][:16], "ttl_s": dedup["ttl_s"], "shared": dedup.get("namespace") or "",
                "parts": [{"part": p.get("path", p.get("field")), "type": kind} for p, kind in zip(dedup["parts"], types)],
                **({"values": [_shown(v) for v in given]} if values else {})}
            seen["business_key"] = key
    return _verdict("run", [], **seen)


def _map_all(mapping, doc, fields, trace, values):
    """Fill `fields`, tell each one in the trace, and return what is wrong."""
    wrong, total, trace["mapping"] = [], 0, []
    for name, spec in mapping.items():
        value, source = _map_one(spec, doc, fields)
        trouble = _trouble(value, spec)
        value = None if value is MISSING else value
        cut = isinstance(value, (dict, list)) and any("map a smaller part" in t for t in trouble)
        fields[name] = None if cut else value[:MAX_TEXT] if isinstance(value, str) else _bare(value)
        if value is not None and not trouble:
            total += len(as_text(fields[name]))
            if total > MAX_ALL_FIELDS:
                trouble, fields[name] = [f"all fields together pass {MAX_ALL_FIELDS} characters, map smaller parts"], None
        if trouble and trouble != ["required field missing"]:
            source = "type_error"
        # A declared field is always delivered, so the receiver sees every column.
        row = {"field": name, "source": source, "type": _kind(value if cut else fields[name])}
        trace["mapping"].append({**row, "value": _shown(fields[name])} if values else row)
        wrong += [f"{name}: {t}" for t in trouble]
    return wrong
