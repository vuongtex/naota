"""Read-only Google Calendar events through third-party MCP servers, whose tools and parameters
are inferred because each server names them its own way. Must never call a tool that could write."""
import asyncio
import hashlib
import inspect
import json
import re
from datetime import datetime, timedelta

MAX_EVENTS, SOURCE_TIMEOUT = 300, 15.0  # 300: floor set by H9
MAX_TITLE, MAX_PLACE, MAX_ID, MAX_ERROR = 300, 300, 1024, 160  # title 300: floor set by H10
MAX_NESTING, MAX_BAD_JSON = 3, 200

LISTING = {"list", "search", "find", "query", "browse"}
READING = LISTING | {"get", "fetch", "read", "show", "view", "retrieve"}
MANY = {"events", "agenda"}
# Conjunctions are here because they announce a second verb (get_or_create_events).
WRITING = set("""create add insert update edit modify patch change set delete remove cancel clear purge move reschedule
    respond reply rsvp accept decline invite send import write save copy duplicate merge manage upsert replace post
    put quick trash restore share subscribe watch stop drop archive sync and or then""".split())
# After the read verb only these words may follow: an unknown word could be a write verb.
HARMLESS = set("""calendar calendars cal gcal google primary my user all upcoming next today tomorrow day week month
    range date dates time between by in on for from to the with within scheduled recent current filter text tool event""".split())

_T = "(?:events?|search|query|filter|range|window|period|datetime|date|day|time|iso|utc|timestamp|bound|at)*"
_EDGE = "(?:starts?|starting|ends?|ending)?"
# Whole-name patterns, so that updatedMin or attendee_email never match. A bare "max" is a count.
NAME_PATTERNS = {
    "limit": r"(max|maximum|num|numberof|total)(results?|events?|items?|count)|max|top|count"
             r"|(results?|events?|page|max)?(limit|size|count)|(results|events|items)?perpage",
    "start": rf"{_T}({_EDGE}{_T}(min|minimum|from|since|after|earliest|lower)|starts?|starting|begins?|beginning){_T}",
    "end": rf"(?!today){_T}({_EDGE}{_T}(max|maximum|to|until|till|before|latest|upper)|ends?|ending|finish){_T}",
    "calendar": r"(google|g|target)?cal(endar)?s?(ids?|identifiers?)?",
    "email": r"(user|google|account|owner|my)*email(address)?",
    "expand": r"singleevents?|expand(ed)?(recurring|recurrences?|instances)?(events?|instances)?",
}
# Descriptions are trusted only by how they open; further in they mention everything.
_LEAD = r"(?:the |inclusive |optional |required |only |rfc ?3339 |iso ?8601 )*"
TEXT_PATTERNS = {
    "limit": r"(max(imum)? (number|count)|how many)\b",
    "start": r"(start|beginning|lower bound|earliest)\b(?!.*(modif|updat|creat))",
    "end": r"(end|upper bound|latest)\b(?!.*(modif|updat|creat))",
    "calendar": r"((id|identifier) of the (google )?calendar|(google )?calendar (id|identifier))\b",
    "email": r"((user|account|google|owner|your)('s)? )+e-?mail\b",
    "expand": r"(whether to |if true,? )?(expand|split)\b.*recurr",
}

TITLE_KEYS = ("summary", "title", "name", "subject", "eventname", "eventtitle")
START_KEYS = ("start", "startdatetime", "starttime", "startat", "startsat", "starts", "begin", "startdate")
END_KEYS = ("end", "enddatetime", "endtime", "endat", "endsat", "ends", "finish", "enddate")
LINK_KEYS = ("htmllink", "link", "url", "eventlink", "eventurl", "weblink")
LIST_KEYS = ("events", "items", "results", "data")
WRAPPER_KEYS = ("text", "result", "content", "output", "data", "response")

# Greedy title: one that imitates the tail cannot replace the real tail. The lookbehind rejects lines of JSON.
TEXT_LINE = re.compile(
    r'^[ \t]*(?:[-*•]|\d+[.)])?[ \t]*"(.*)(?<!\\)" \(Starts: ([^,\n]*), Ends: ([^)\n]*)\)'
    r'(?:[ \t]*ID: ([^|\s]+))?(?:[ \t]*\|[ \t]*Link: (.*?))?[ \t]*\r?$', re.M)
NOTHING_FOUND = re.compile(r"\b(?:no|0|zero) (?:(?:upcoming|matching|calendar|scheduled|more) )*(?:events?|results?)\b"
                           r"|không (?:có|tìm thấy) sự kiện", re.I)


class SourceError(Exception):
    """One connection could not be read; the message is meant for the owner."""


def _squash(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _clean(value, size):
    """Third-party text: one line, no control or text-direction characters, bounded."""
    text = " ".join(str(value).split()) if isinstance(value, (str, int)) else ""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", text)[:size]


def _label(conn):
    return next((_clean(conn[k], 80) for k in ("label", "name", "slug", "connector_id") if conn.get(k)), "?")


def is_calendar(conn):
    kind = conn.get("connector_id")
    named = " ".join(str(conn.get(k) or "") for k in ("label", "name", "url")).lower()
    return conn.get("enabled") is not False and (
        kind in ("google-calendar", "google-workspace") or kind == "custom" and bool(re.search("calendar|gcal", named)))


def _words(name):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(name))
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text).lower()
    text = re.sub(r"(?<![a-z])(list|search|find|get|fetch)(calendar)?(events?)(?![a-z])", r"\1 \2 \3", text)
    return re.findall(r"[a-z0-9]+", text)


def lists_events(name):
    """True only for a name that plainly means listing or searching events."""
    words = _words(name)
    first = next((i for i, w in enumerate(words) if w in READING | MANY | {"event"}), len(words))
    tail = {w for w in words[first:] if not re.fullmatch(r"v?\d+", w)}
    if WRITING.intersection(words) or tail - READING - MANY - HARMLESS:
        return False
    # get_event fetches one known event; list_event and get_event_list still list.
    return bool(tail & MANY and tail & READING or "event" in tail and tail & LISTING)


def _resolve(spec, root, hops=5):
    """Flatten $ref and unions into one plain schema whose "type" is a set."""
    spec = dict(spec) if isinstance(spec, dict) else {}
    if hops and str(spec.get("$ref")).startswith("#/"):
        target = root
        for part in spec.pop("$ref")[2:].split("/"):
            target = target.get(part, {})
        return _resolve({**target, **spec}, root, hops - 1)
    declared = spec.get("type") or []
    types, merged = set(declared if isinstance(declared, list) else [declared]), {}
    for variant in (spec.get("anyOf") or spec.get("oneOf") or spec.get("allOf") or []) if hops else []:
        variant = _resolve(variant, root, hops - 1)
        types |= variant["type"]
        merged = {**variant, **merged}
    return {**merged, **spec, "type": types - {"null"}}


def _concept(name, spec):
    flat, text = _squash(name)[:60], str(spec.get("description") or "").strip().lower()
    return next((c for c, p in NAME_PATTERNS.items() if re.fullmatch(p, flat)), None) or next(
        (c for c, p in TEXT_PATTERNS.items() if re.match(_LEAD + p, text)), None)


def _moment_arg(name, spec, when, is_end):
    text, flat, declared = str(spec.get("description") or "").lower(), _squash(name), spec.get("format")
    named_date = re.search(r"yyyy-mm-dd|\d{4}-\d\d-\d\d", text) or (
        "date" in flat and "time" not in flat and "8601" not in text)
    if declared != "date" and (declared or not named_date or re.search(r"rfc ?3339|date-?time|hh|\d\d:\d\d", text)):
        return when.isoformat(timespec="seconds")
    # Ask for the whole last day; what falls outside the range is filtered afterwards.
    partial = is_end and (when.hour or when.minute or when.second)
    return (when + timedelta(days=1 if partial else 0)).date().isoformat()


def _value(concept, name, spec, have):
    """What NAOTA holds for this parameter, in the declared type, or None."""
    value, enum = have.get(concept), spec.get("enum")
    types = spec["type"] or {"string", "integer", "boolean"}
    if concept in ("start", "end"):
        # A plain number called "start" is a paging offset, not a moment.
        value = _moment_arg(name, spec, value, concept == "end") if "string" in types else None
    elif concept == "limit":
        value = min(value, int(spec.get("maximum") or value))
        value = value if types & {"integer", "number"} else str(value) if "string" in types else None
    elif concept == "expand":
        value = value if "boolean" in types else None
    elif value and "string" not in types:
        value = [value] if "array" in types else None
    return value if value and (not enum or value in enum) else None


def _fill(schema, root, have, depth=0):
    """Return (arguments, required names we cannot fill, concepts filled)."""
    args, missing, known, required = {}, [], set(), schema.get("required") or []
    properties = schema.get("properties") or {}
    for name, raw in properties.items():
        spec = _resolve(raw, root)
        concept = _concept(name, spec)
        value = _value(concept, name, spec, have) if concept else None
        if value is not None:
            known.add(concept)
        elif spec.get("properties") and depth < MAX_NESTING:
            inner, lacking, inner_known = _fill(spec, root, have, depth + 1)
            if not lacking and (inner or name in required):
                value, known = inner, known | inner_known
        if value is None and name in required:
            value = spec.get("default", spec.get("const"))
        if value is not None:
            args[name] = value
        elif name in required:
            missing.append(name)
    return args, missing + [r for r in required if r not in properties], known


def _choose(tools, have):
    options, blocked = [], "không có công cụ nào để đọc sự kiện"
    for tool in tools:
        if not lists_events(tool.get("name")):
            continue
        name, root = tool["name"], tool.get("inputSchema") or {}
        args, missing, known = _fill(_resolve(root, root), root, have)
        words = set(_words(name))
        rank = (len(known & {"start", "end"}), bool(words & {"calendar", "gcal"}), "search" not in words)
        if missing:
            blocked = f'công cụ "{name}" đòi {", ".join(missing)} mà NAOTA không có'
        else:
            options.append((rank, name, args))
    if not options:
        raise SourceError(blocked)
    return max(options, key=lambda option: option[0])[1:]


def _embedded_json(text):
    docs, at, failures = [], 0, 0
    while failures < MAX_BAD_JSON and (hit := re.compile(r"[\[{]").search(text, at)):
        try:
            doc, at = json.JSONDecoder().raw_decode(text, hit.start())
            if isinstance(doc, dict) or all(isinstance(item, dict) for item in doc):
                docs.append(doc)
        except (ValueError, RecursionError):
            failures, at = failures + 1, hit.start() + 1
    return docs


def _walk(docs, depth):
    """Collect event-shaped objects at any level; a stack, since nesting can be hostile."""
    found, trouble, stack = [], "", list(docs)
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        if not isinstance(node, dict):
            continue
        fields = {_squash(k): v for k, v in node.items()}
        holds_list = any(isinstance(fields.get(k), (list, dict)) for k in LIST_KEYS)
        if not holds_list and any(k in fields for k in START_KEYS) and any(k in fields for k in (*TITLE_KEYS, "id")):
            found.append(fields)
            continue
        if problem := fields.get("error") or fields.get("errors"):
            trouble = str(problem.get("message") or problem if isinstance(problem, dict) else problem)
        stack.extend(node.values())
        for key in WRAPPER_KEYS:
            if isinstance(fields.get(key), str) and not holds_list and depth < MAX_NESTING:
                try:
                    found.extend(_raw_events(fields[key], depth + 1))
                except SourceError as exc:
                    trouble = trouble or str(exc)
    if trouble and not found:
        raise SourceError(trouble)
    return found


def _raw_events(text, depth=0):
    text = text.strip()
    if text.startswith("ERROR:"):
        raise SourceError(text[6:])
    try:
        doc = json.loads(text or "[]")
    except (ValueError, RecursionError):
        doc = text
    if doc != text:
        return _walk([{"text": doc} if isinstance(doc, str) else doc], depth)
    if lines := TEXT_LINE.findall(text):
        return [dict(zip(("summary", "start", "end", "id", "link"), line)) for line in lines]
    if docs := _embedded_json(text):
        return _walk(docs, depth)
    if NOTHING_FOUND.search(text):
        return []
    # Often "please sign in again": showing an empty calendar would mislead the owner.
    raise SourceError(f"trả lời không đọc được: {text}")


def _moment(fields, keys, tz):
    """First readable moment as (text, aware datetime, is date only), or None."""
    for value in (fields.get(k) for k in keys):
        if isinstance(value, dict):
            value = value.get("dateTime") or value.get("date_time") or value.get("date")
        try:
            when = datetime.fromisoformat(value.strip())
            when = when if when.tzinfo else when.replace(tzinfo=tz)
            when - timedelta(days=1), when + timedelta(days=1)  # later arithmetic must not overflow
        except (ValueError, AttributeError, OverflowError):
            continue
        return value.strip(), when, bool(re.fullmatch(r"\d{4}-\d\d-\d\d", value.strip()))


def _day(when, tz):
    # Local midnight is often written in UTC, where the date is the day before.
    return (when if (when.hour, when.minute) == (0, 0) else when.astimezone(tz)).date().isoformat()


def _event(fields, source, since, until):
    """Return (sort key, event), or None when it must not be shown."""
    tz = since.tzinfo
    title = next((t for k in TITLE_KEYS if (t := _clean(fields.get(k), MAX_TITLE))), "")
    start, end = _moment(fields, START_KEYS, tz), _moment(fields, END_KEYS, tz)
    if str(fields.get("status")).lower() in ("cancelled", "canceled") or not title or not start:
        return None
    all_day = start[2] or fields.get("allday") is True or fields.get("isallday") is True
    begins = start[1]
    finishes = max(end[1] if end else begins, begins + timedelta(days=int(all_day)))
    if begins >= until or (finishes <= since and begins < since):
        return None
    place, links = fields.get("location"), (fields.get(k) for k in LINK_KEYS)
    event = {
        "id": _clean(fields.get("id") or fields.get("eventid"), MAX_ID), "title": title,
        "start": _day(begins, tz) if all_day else start[0],
        "end": "" if not end else _day(end[1], tz) if all_day else end[0],
        "all_day": all_day, "location": _clean(place.get("name") if isinstance(place, dict) else place, MAX_PLACE),
        "link": next((u for u in links if isinstance(u, str) and re.fullmatch(r"(?i)https?://[^\s\"<>]+", u)), ""),
        "source": source,
    }
    if not event["id"]:
        seed = "\n".join((title, event["start"], event["end"], event["location"]))
        event["id"] = "auto-" + hashlib.sha256(seed.encode("utf-8", "replace")).hexdigest()[:16]
    return (begins, not all_day, title), event


async def _read_source(conn, since, until, list_tools, call_tool, limit):
    tools, env = list_tools(conn), conn.get("env") or {}
    name, args = _choose(await tools if inspect.isawaitable(tools) else tools, {
        "start": since, "end": until, "calendar": "primary", "limit": limit, "expand": True,
        "email": env.get("USER_GOOGLE_EMAIL") or env.get("GOOGLE_EMAIL")})
    raw = _raw_events(await call_tool(conn, name, args))
    return [row for fields in raw if (row := _event(fields, _label(conn), since, until))]


def _explain(exc, conn):
    text = str(exc) or type(exc).__name__  # server errors like to quote addresses and keys
    for secret in (conn.get("env") or {}).values():
        text = text.replace(str(secret), "[ẩn]") if len(str(secret)) >= 6 else text
    return _clean(re.sub(r"https?://\S+", "[địa chỉ]", text), MAX_ERROR)


async def read_events(connections, start, end, list_tools, call_tool, *, max_events=MAX_EVENTS, timeout=SOURCE_TIMEOUT):
    """Merge the events of every calendar connection between two ISO moments with offsets.

    list_tools(conn) gives [{name, inputSchema}]; await call_tool(conn, name, args) gives text.
    Raises ValueError when the range itself is wrong; a broken connection never raises.
    """
    since, until = datetime.fromisoformat(start), datetime.fromisoformat(end)
    if not since.tzinfo or not until.tzinfo or until <= since:
        raise ValueError("start and end need a UTC offset, and end must come after start")
    chosen = [conn for conn in connections if is_calendar(conn)]
    result = {"ok": True, "connected": bool(chosen), "events": [], "sources": [], "error": ""}
    if not chosen:
        return result
    tasks = [asyncio.create_task(_read_source(c, since, until, list_tools, call_tool, max_events)) for c in chosen]
    try:
        await asyncio.wait(tasks, timeout=timeout)  # wait_for would hang on a server that ignores cancellation
    finally:
        unfinished = [task for task in tasks if task.cancel()]
    rows, errors = {}, []
    for conn, task in zip(chosen, tasks):
        if task in unfinished or task.cancelled():
            errors.append(f"{_label(conn)}: không trả lời kịp")
        elif exc := task.exception():
            errors.append(f"{_label(conn)}: {_explain(exc, conn)}")
        else:
            result["sources"].append(_label(conn))
            for key, event in task.result():  # the same account may be connected twice: first one wins
                rows.setdefault((event["id"], key), event)
    result["events"] = [rows[k] for k in sorted(rows, key=lambda k: k[1])][:max_events]
    result["ok"], result["error"] = bool(result["sources"]), "; ".join(errors)
    return result
