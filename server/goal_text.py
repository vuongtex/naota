"""Text helpers shared by every goal module. No I/O, no imports from the app."""
import hashlib
import json
import re
import secrets
import unicodedata

EM_DASH = "\u2014"
MAX_REPORT = 300


def norm(text):
    """One comparable form: case, spacing and composed/decomposed accents do not matter."""
    folded = unicodedata.normalize("NFC", str(text or "")).casefold()
    return " ".join(unicodedata.normalize("NFC", folded).split())


def has_quote(message, quote):
    """True when the owner's message really holds the quote. Pure punctuation proves nothing."""
    wanted = norm(quote)
    return any(ch.isalnum() for ch in wanted) and wanted in norm(message)


def clip(text, limit, mark="..."):
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - len(mark)].rstrip() + mark


def one_line(text, limit):
    return clip(" ".join(str(text or "").split()), limit)


def lf(text):
    return str(text).replace("\r\n", "\n").replace("\r", "\n")


def sha(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


def loads(raw, kind=dict):
    """Stored JSON may be damaged or of another shape: that reads as empty, never as a crash."""
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except (ValueError, RecursionError):
        value = None
    return value if isinstance(value, kind) else kind()


def data_block(label, text, mark=""):
    """Fence text the model must treat as data. The random tag cannot be closed from inside.
    mark: use this secret instead, so that the same text is fenced the same way again."""
    tag = "%s-%s" % (label, sha(mark + label + text)[:8] if mark else secrets.token_hex(4))
    return "<%s>\n%s\n</%s>" % (tag, text, tag)


def first_json(text):
    """The JSON object inside a chatty answer: the biggest one that parses, or None."""
    decoder, best, at = json.JSONDecoder(), None, 0
    text = str(text or "")
    while True:
        at = text.find("{", at)
        if at < 0:
            return best[1] if best else None
        try:
            value, end = decoder.raw_decode(text, at)
        except (ValueError, RecursionError):
            at += 1
            continue
        if isinstance(value, dict) and (best is None or end - at > best[0]):
            best = (end - at, value)
        at = end


_MARK = re.compile(r"<!--\s*NAOTA_RESONANCE:(.*?)-->", re.S)
_ID = re.compile(r"[A-Za-z0-9_\-]{1,80}\Z")


def marker(goal_id, revision, report=""):
    """The hidden mark a chat message carries. It holds an id only, never the goal's state."""
    body = {"goal_id": str(goal_id), "revision": int(revision)}
    if report:
        body["report"] = str(report)
    # "-->" inside a value would end the comment early.
    return "<!-- NAOTA_RESONANCE: %s -->" % dumps(body).replace(">", "\\u003e").replace("<", "\\u003c")


def markers(text):
    """Every readable mark in a text. Broken marks, or marks with no goal id, are skipped."""
    found = []
    for hit in _MARK.finditer(str(text or "")):
        body = loads(hit.group(1).strip())
        goal_id = body.get("goal_id")
        if isinstance(goal_id, str) and _ID.match(goal_id):
            revision, report = body.get("revision"), body.get("report")
            found.append({
                "goal_id": goal_id,
                "revision": revision if type(revision) is int else 0,
                "report": report if isinstance(report, str) else "",
            })
    return found


def is_marker(text):
    """True only for exactly one mark and nothing else, so the chat store takes no free text."""
    hit = _MARK.fullmatch(str(text or ""))
    body = loads(hit.group(1).strip()) if hit else {}
    goal_id, report = body.get("goal_id"), body.get("report", "")
    return (
        set(body) <= {"goal_id", "revision", "report"}
        and isinstance(goal_id, str) and bool(_ID.match(goal_id))
        and type(body.get("revision")) is int and body["revision"] > 0
        and isinstance(report, str) and len(report) <= MAX_REPORT
    )
