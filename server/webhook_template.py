"""Fill a tool's arguments from an event, and write the request handed to the AI."""
import re
from datetime import datetime, timezone

from webhook_json import MISSING, dumps, plain
from webhook_rules import RuleError, as_text, get_all, need, parse_path, with_event
from webhook_words import PROMPT

MAX_ARG_DEPTH = 6  # imposed
MAX_ARG_TEXT = 2000  # imposed
MAX_ARG_NAME = 200  # as for a tool's name
MAX_DATA = 40000  # imposed
_SLOT = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}|\{([^{}.\[\]\x00-\x1f]{1,64})\}")
_ARG_NAME = re.compile(r"[\w.-]{1,200}")  # MAX_ARG_NAME
_LEGACY = {"_delivery_id": ("delivery", "id"), "_event_id": ("event", "id"), "_hook_id": ("event", "hook_id")}
_ROOTS = ("payload", "fields", "event", "delivery")

PROMPT_INTRO = PROMPT["prompt_intro"]


class MissingValue(ValueError):
    def __init__(self, slot):
        super().__init__(f"not sent: {slot} is missing in this event")


def check_args(args, where=""):
    """Refuse argument templates that reach for anything but the event itself."""

    def walk(value, place, level):
        need(level <= MAX_ARG_DEPTH, place, "arg_deep")
        if isinstance(value, dict):
            for key, item in value.items():
                need(0 < len(key) <= MAX_ARG_NAME, place, "arg_key", name=repr(key))
                walk(item, place, level + 1)
        elif isinstance(value, list):
            for item in value:
                walk(item, place, level + 1)
        elif isinstance(value, str):
            need(len(value) <= MAX_ARG_TEXT, place, "arg_long", most=MAX_ARG_TEXT)
            for match in _SLOT.finditer(value):
                if match.group(1) is not None:
                    root = _root(match.group(1))
                    need(root in _ROOTS, place, "slot_unknown", name=root)

    for name, value in args.items():
        need(_ARG_NAME.fullmatch(name), where, "arg_name", name=repr(name))
        walk(value, f"{where}argument {name}: ", 2)
    return args


def _root(path):
    return re.split(r"[.\[]", path, maxsplit=1)[0]


def fill(args, *, doc, fields, event, delivery, known=()):
    """Arguments with every slot filled once; values are never read as templates again."""
    about = {k: v for k, v in event.items() if k != "_event"}

    def look_up(match):
        path, name = match.group(1), match.group(2)
        if name is not None:
            if name in _LEGACY:
                root, key = _LEGACY[name]
                value = (event if root == "event" else delivery).get(key)
            elif name in fields or name in known:
                value = fields.get(name)
            else:
                return MISSING, False
        else:
            root = _root(path)
            source = {"payload": doc, "fields": fields, "event": about, "delivery": delivery}.get(root, MISSING)
            try:
                segments = parse_path(path)[1:]
            except RuleError:  # written wrongly: no event has it
                raise MissingValue(match.group()) from None
            if root == "payload" and segments[:1] == ("_event",):
                source = with_event(doc, event.get("_event"))
            value = get_all(source, segments)
        if value is None or value is MISSING:
            raise MissingValue(match.group())
        return value, True

    def put(match):
        value, known_name = look_up(match)
        return as_text(value) if known_name else match.group()

    def walk(value):
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, str):
            alone = _SLOT.fullmatch(value)
            if alone:
                found, known_name = look_up(alone)
                return plain(found) if known_name else value
            return _SLOT.sub(put, value)
        return plain(value)

    return walk(args)


def _fenced(text):
    # A run of fence marks inside customer data could close the block early.
    text = re.sub(r">{3,}|<{3,}", lambda m: " ".join(m.group()), text)
    cut = PROMPT["prompt_cut"].format(length=len(text), shown=MAX_DATA) if len(text) > MAX_DATA else ""
    return "<<<\n" + text[:MAX_DATA] + "\n>>>" + ("\n" + cut if cut else "")


def data_text(doc, body, kind, indent=0):
    """The body of an event for a reader: indented for the owner, on one line for the AI."""
    if doc is MISSING:
        return body.decode("utf-8", "replace")
    if kind == "form":
        return "\n".join(f"{k}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in doc.items())
    return doc["_text"] if kind == "text" else dumps(doc, indent=indent, spaced=True)


def fields_text(fields):
    """One `name: value` line per field; nothing after the colon when the event did not have it."""
    return "\n".join(f"{name}: " + ("" if value is None else dumps(value, spaced=True) if isinstance(value, (dict, list)) else as_text(value))
                     for name, value in fields.items())


def local_time(at, zone=None):
    moment = datetime.fromtimestamp(at, timezone.utc)
    return moment.astimezone(zone).strftime("%Y-%m-%d %H:%M")


def build_prompt(job, *, hook_name, received_at, zone=None, event_id="", delivery_id="", fields=None,
                 doc=MISSING, body=b"", kind=""):
    """The words for the AI. PROMPT_INTRO is left out: the app puts it in front itself where it is wanted."""
    first = PROMPT["prompt_event"].format(name=hook_name, time=local_time(received_at, zone))
    if event_id and delivery_id:
        first += " " + PROMPT["prompt_ids"].format(event_id=event_id, delivery_id=delivery_id)
    data = data_text(doc, body, kind)
    parts = [first]
    if job.strip():
        parts.append(PROMPT["prompt_job"] + "\n" + job.strip())
    if fields:
        parts.append(PROMPT["prompt_fields"] + "\n" + _fenced(fields_text(fields)))
    parts.append(PROMPT["prompt_data"] + "\n" + _fenced(data if data.strip() else PROMPT["prompt_empty"]))
    return "\n\n".join(parts + [PROMPT["prompt_unattended"]])


def is_silent(answer):
    text = (answer or "").strip()
    return text.startswith("[SILENT]") or text.endswith("[SILENT]")
