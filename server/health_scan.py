"""What failed lately, and what to fix first. Only reads the ledgers other parts of NAOTA write.
Standard library only, no app imports: tools/sentinel.py loads this file when the app is down."""
import hashlib
import json
import math
import os
import re
import sqlite3
import time
import unicodedata
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import quote

DEFAULT_HOURS, MIN_HOURS, MAX_HOURS = 24, 1, 14 * 24
SOURCES = ("kanban", "reminder", "loop", "webhook")
WAITING_KINDS = ("needs_input", "limit", "acceptance_failed")
OPEN_INCIDENTS = ("open", "retrying", "needs_you")
MASK, NO_REASON, LOOP_FAILING = "***", "(no reason recorded)", "The loop keeps failing and left no message"
MAX_TEXT, MAX_TITLE_FROM_BODY, MAX_RAW = 400, 120, 4000
CAUSE_WORDS, MAX_EXAMPLES, LOCK_WAIT = 25, 3, 1.0
TASK_FIELDS = ("id", "brain_root", "title", "block_kind", "block_reason", "updated_at")
LAST_TIME = 32503680000  # year 3000: later moments break local time on Windows

_END = r"(?=\s*(?:\.\.|…|$))"  # a key cut short by whoever stored the message sits at the very end
_BARE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*-----|\Z)|(?<=hooks\.slack\.com/services/)[\w/]+"
    r"|(?<!\d)\d{6,12}:(?:AA[\w-]*|[\w-]{30,}|A" + _END + r")"
    r"|(?<![A-Za-z0-9])(?:sk-(?:(?:proj|ant|live|test|svcacct|admin|or)-[\w-]*|[\w-]{8,}|[\w-]+" + _END + r")"
    r"|(?:AIza|ya29\.|GOCSPX-|gh[pousr]_|github_pat_|glpat-|xox[a-z]-|xapp-|eyJ)[\w.-]+"
    r"|[srp]k_(?:live|test)_\w+|1//0[\w-]{10,}|AKIA[A-Z0-9]{12,}|(?:gsk_|hf_|xai-)\w{16,}|EAA[A-Za-z0-9]{20,})")
_URL_LOGIN = re.compile(  # digits after the colon are a port, not a password
    r"(://[^\s:/@\[\"'<>]*:)(?!\d{1,5}(?:[/?#\s\"',;)]|\.\s|\.*$))"
    r"(?:[^\s/?#\"'<>]+(?=@)|[^\s@\"'<>]+(?=@)|[^\s@/\"'<>]+" + _END + r")")
_PLAIN_LOGIN = re.compile(
    r"(?<![\w.+/-])(?!(?:[\w-]*-)?(?:mailto|e?mail|to|from|cc|bcc|reply|sip|contact|owner"
    r"|sender|recipient):)([a-z][\w.+-]{0,63}:)[^\s@/\"'<>]+(?=@(?!sha\d+:)[\w-])", re.I)
_VIETNAMESE = "mật khẩu|khoá api|khóa api"
_NAME = (r"(?:(?:api|access|secret|private|auth|encryption|signing)[ _-]?key|secret|token|pass(?:word|wd|phrase|code)"
         r"|[_-]pass|(?<![a-z])pass(?==)|pwd(?![:=]\s*/)|cookie|credential|mat ?khau|"
         + _VIETNAMESE + "|" + unicodedata.normalize("NFD", _VIETNAMESE) + r")(?:[_-]?\d{1,3})?")
_NAMED = re.compile(
    r"(?P<head>authorization(?:\\*[\"'])?[ \t]*[:=][ \t]*(?:\\*[\"'])?(?:(?:bearer|basic|digest|token|bot|key|oauth)[ \t]+)?"
    r"|\bbearer[ \t]+|--[\w-]{0,30}?" + _NAME + r"[ \t]+|[?&](?:key|sig|signature|auth)="
    r"|" + _NAME + r"(?:\\*[\"'])?(?:[ \t]+(?:is|was|provided|given|used|là))?[ \t]*(?:[:=]>?|>|%3[AD])[ \t]*"
    r"|(?P<loose>(?<!unexpected )" + _NAME + r"(?:[ \t]+(?:is|was|là))?[ \t]+))"
    r"(?:(?P<quote>\\*[\"'])(?P<quoted>(?:\\.|[^\\\n])*?)(?=(?P=quote)|\\?$)"
    r"|(?P<plain>(?:(?!\\[nrt\"']|</)[^\s\"'&,;]|[\"'](?=\w)|[&,;](?!\s|$|[\w.-]+[\"']?[:=]))+))", re.I | re.M)
# One of these is part of every name above; looking for them first keeps a busy ledger fast.
_STEMS = "auth bearer key secret token pass pwd cookie credential kha khẩu sig api".split()
_NOTHING = frozenset("null none nil undefined true false empty".split())
# Words that follow "token:" or "Bearer" in a sentence about a key.
_PROSE = _NOTHING | frozenset("""a access account after again all an and are at auth authentication authorization bad
bearer been before but by can cannot check contact could denied did does error expected expired failed failure for from
get has have header if in incorrect insufficient invalid is it key login malformed may mismatch missing must need needs no
not of on or permission please provide refresh rejected renew required reset revoked session set should sign the this to
token too try unable unauthorized unknown unset update use user was we were when will with wrong you your sai""".split())


def _mask_value(match):
    """The text to put in place of a named secret, or None when a sentence merely talks about one."""
    head, value = match["head"], match["quoted"] or match["plain"] or ""
    core = value.rstrip(".)]}>:,;")
    words = re.fullmatch(r"([^\W\d_]+)(?:[_'-][^\W\d_]+)*", core)
    first = words[1].lower() if words else ""
    # The longest Vietnamese syllable has 7 letters. After "=" stands a value, not a sentence.
    prose = first in _PROSE or (not first.isascii() and len(first) <= 7)
    if (core == MASK or (len(core) < 4 and not re.search(r"\w", core))
            or first in _NOTHING or (prose and not head.rstrip().endswith("="))):
        return None
    # Without ":" or "=" only quotes, or letters mixed with digits, tell a secret from the next word.
    if match["loose"] and (re.match(r"[a-z]_[0-9a-z]+$|\d{4}-\d\d", core) or not (
            match["quote"] or re.fullmatch(r"(?=.*\d)(?=.*[A-Za-z])[\w.+=!@#$%^*~-]{6,}", core))):
        return None
    return head + (match["quote"] or "") + MASK + value[len(core):]


def redact(text):
    """Hide keys and passwords inside a sentence, leaving the rest readable."""
    text = _URL_LOGIN.sub(r"\1" + MASK, _BARE.sub(lambda m: MASK + m[0][len(m[0].rstrip(".")):], text))
    text = _PLAIN_LOGIN.sub(r"\1" + MASK, text) if "@" in text else text
    lowered, done, at = text.lower(), "", 0
    if not any(stem in lowered for stem in _STEMS):
        return text
    while match := _NAMED.search(text, at):
        masked = _mask_value(match)  # when declined, go on right after the name: the value may be another name
        done += text[at:match.start()] + (masked or match["head"])
        at = match.end() if masked else match.end("head")
    return done + text[at:]


def _text(value):
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    # A lone surrogate from a JSON escape would break every later UTF-8 write.
    return str(value).encode("utf-8", "replace").decode("utf-8").strip()


def _clean(value, limit=MAX_TEXT):
    text = redact(_text(value)[:MAX_RAW])  # mask before cutting, or half a key could remain
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _time(value):
    """Unix seconds as float, or 0 when the value cannot be read as a time."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        try:  # older loop ledgers may hold ISO dates
            number = datetime.fromisoformat(re.sub(r"[zZ]$", "+00:00", value.strip())).timestamp()
        except (AttributeError, ValueError, OverflowError, OSError):
            return 0.0
    return number if 0 < number <= LAST_TIME and value is not True else 0.0


def _read_json(path, key, unreadable):
    """The dicts in the list under `key` of a ledger, or the whole ledger when key is None. Empty if unreadable."""
    try:
        with open(path, "rb") as handle:
            data = json.loads(handle.read().decode("utf-8-sig", "replace"))
        found = data.items() if key is None else data.get(key, [])
        if key is not None and not isinstance(found, list):
            raise TypeError("not a list")
        return dict(found) if key is None else [entry for entry in found if isinstance(entry, dict)]
    except (FileNotFoundError, NotADirectoryError):
        pass
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        unreadable.append(_text(path))
    return {} if key is None else []


def _failure(source, ref, brain, title, error, at):
    return {"source": source, "ref": _text(ref), "brain": brain if isinstance(brain, str) else "",
            "title": _text(title) or _text(ref), "error": error, "at": _time(at)}


def _kanban(state_dir, unreadable):
    path, rows = os.path.join(state_dir, "kanban.sqlite3"), []
    try:
        # Never open() this file: closing it would drop the locks SQLite holds for the app in this process (POSIX).
        os.stat(path)
        # A plain read-only connection: sees what the app just committed, blocks no writer, needs no disk space.
        address = quote(os.fsencode(os.path.abspath(path).replace(os.sep, "/")), safe="/:")
        address = "file://" + ("" if address.startswith("/") else "/") + address + "?mode=ro"
        with closing(sqlite3.connect(address, uri=True, timeout=LOCK_WAIT)) as db:
            db.text_factory = lambda raw: raw.decode("utf-8", "replace")
            known = [column[0] for column in db.execute("SELECT * FROM tasks LIMIT 0").description]
            names = [name for name in TASK_FIELDS if name in known]  # other columns can be huge
            # Named outright: after ANALYZE, SQLite may prefer to read the whole ledger.
            index = db.execute("SELECT list.name FROM pragma_index_list('tasks') list, pragma_index_info(list.name) part"
                               " WHERE part.seqno = 0 AND part.name = 'status' AND NOT list.partial").fetchone()
            hint = 'INDEXED BY "%s"' % index[0].replace('"', '""') if index else ""
            for values in db.execute(f"SELECT {', '.join(names)} FROM tasks {hint} WHERE status IN ('blocked', 'failed')"):
                rows.append(dict(zip(names, values)))
    except (FileNotFoundError, NotADirectoryError):
        pass
    except (sqlite3.Error, OSError):
        unreadable.append(_text(path))
    for row in rows:
        if row.get("block_kind") not in WAITING_KINDS:
            yield _failure("kanban", row.get("id"), row.get("brain_root"), row.get("title"),
                           _text(row.get("block_reason")) or row.get("block_kind"), row.get("updated_at"))


def _reminders(brain, unreadable):
    for entry in _read_json(os.path.join(brain, "Naota", "reminders.json"), "reminders", unreadable):
        if entry.get("error"):
            title = _text(entry.get("label")) or _clean(entry.get("text"), MAX_TITLE_FROM_BODY)
            yield _failure("reminder", entry.get("id"), brain, title, entry["error"], entry.get("fired_at"))


def _loops(brain, unreadable):
    for name, state in _read_json(os.path.join(brain, "Naota", "loop-state.json"), None, unreadable).items():
        state = state if isinstance(state, dict) else {}
        reason = state.get("auto_paused_reason")
        if reason or _time(state.get("fail_streak")):  # any positive number, also when written as text
            error = _text(reason) or _text(state.get("last_summary")) or LOOP_FAILING
            yield _failure("loop", name, brain, name, error, state.get("last_run"))


def _webhooks(state_dir, unreadable):
    for hook in _read_json(os.path.join(state_dir, "webhooks.json"), "hooks", unreadable):
        history = hook.get("history")
        for run in history if isinstance(history, list) else ():
            if isinstance(run, dict) and run.get("status") == "failed":
                yield _failure("webhook", hook.get("id"), hook.get("brain"), hook.get("name"), run.get("result"),
                               run.get("at"))


def _brain_list(brains):
    """Full paths of the brains, each folder once."""
    found = {}
    try:
        for brain in (brains() if callable(brains) else brains) or ():
            path = os.fspath(brain if os.path.isabs(brain) else os.path.abspath(brain))
            found.setdefault(os.path.normcase(os.path.realpath(path)), path)
    except Exception:  # the list is the app's code: whatever it raises, the rest is still reported
        pass
    return list(found.values())


def find_brains(folder):
    """Brains inside a folder, or the folder itself: a brain has a `Naota` subfolder."""
    paths = [folder] + [os.path.join(folder, name) for name in sorted(os.listdir(folder))]
    return [path for path in paths if os.path.isdir(os.path.join(path, "Naota"))]


def _fold_long(match):
    """Fold an opaque code such as a Drive file id, but not a name like Claude-3-5-Sonnet."""
    kinds = ["d" if c.isdigit() else "u" if c.isupper() else "l" for c in match[0] if c.isalnum()]
    changes = sum(a != b for a, b in zip(kinds, kinds[1:]))
    return "#" if changes >= 0.45 * len(kinds) else match[0]


def _fold_code(match):
    word, changes = match[0], len(re.findall(r"\d+|\D+", match[0])) - 1
    is_code = changes >= 3 or (changes == 2 and len(word) >= 8) or (changes and re.fullmatch(r"[0-9a-f]+", word))
    return "#" if is_code else word


_FOLDS = [(re.compile(pattern), new) for pattern, new in (
    (r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|\b0x[0-9a-f]+\b", "#"),
    (r"(?<![0-9a-z_])[a-z]_(?:(?=[a-z]*\d)[0-9a-z]+|[a-f]{6,})(?![0-9a-z_])", "#"),  # t_9f3c21ab
    (r"(?<![0-9a-z])(?=[a-z]*\d)[0-9a-z]{6,}", _fold_code),
    # A short code alone in brackets, unless it spells something: (ab12) but not (gpt-4).
    (r"([(\[])(?=[^\s()\[\]]*\d)(?:[a-z]{0,2}[\d#._-])+[a-z]{0,2}([)\]])", r"\1#\2"),
    (r"\d+", "#"), (r"#(?:[.,:/_-]?#)+", "#"), (r"(?<![^\s(=:])[-+]#|#\s?[ap]m\b", "#"))]


def _cause(text, ref):
    """What stays the same when one cause hits different jobs at different times."""
    line = next((part for part in text.splitlines() if part.strip()), "")
    line = " ".join(unicodedata.normalize("NFC", line).replace(MASK, "#").split()[:CAUSE_WORDS])
    if ref and re.search(r"\d", ref):
        line = re.sub(r"(?<!\w)" + re.escape(ref) + r"(?!\w)", "#", line)
    line = re.sub(r"[A-Za-z0-9_-]{20,}", _fold_long, line).casefold()
    for pattern, new in _FOLDS:
        line = pattern.sub(new, line)
    return line


def _job(item):
    return item["source"], item["brain"], item["ref"]


def _group(failures):
    groups, masked, issues = {}, {}, []
    failures.sort(key=lambda f: (-f["at"], SOURCES.index(f["source"]), _job(f)))
    for item in failures:
        raw = _text(item["error"])[:MAX_RAW] or NO_REASON
        if raw not in masked:  # a busy webhook repeats one sentence thousands of times
            masked[raw] = redact(raw)
        groups.setdefault(_cause(masked[raw], item["source"] != "loop" and item["ref"]), []).append(item)
    for cause, items in groups.items():
        times = [item["at"] for item in items if item["at"]] or [0]
        # Different jobs make better examples than repeats of one, so repeats rank after every first showing.
        first = {_job(item): n for n, item in reversed(list(enumerate(items)))}
        ranked = sorted(range(len(items)), key=lambda n: (first[_job(items[n])] != n, n))
        examples = [{"source": item["source"], "ref": _clean(item["ref"]), "brain": _text(item["brain"]), "at": int(item["at"]),
                     "title": _clean(item["title"])} for item in (items[n] for n in sorted(ranked[:MAX_EXAMPLES]))]
        issues.append((-len(items), -max(times), hashlib.sha256(cause.encode()).hexdigest()[:16], {
            "count": len(items), "error": _clean(items[0]["error"]) or NO_REASON,
            "sources": [source for source in SOURCES if any(item["source"] == source for item in items)],
            "first_at": int(min(times)), "last_at": int(max(times)), "examples": examples}))
    return [{"signature": signature, **issue} for _, _, signature, issue in sorted(issues, key=lambda i: i[:3])]


def app_hours(value):
    """The window the app allows: 1 hour to 14 days, 24 hours when missing or zero."""
    try:
        hours = float(value or 0)
    except (TypeError, ValueError, OverflowError):
        hours = 0
    return min(max(hours, MIN_HOURS), MAX_HOURS) if hours and not math.isnan(hours) else DEFAULT_HOURS


def scan(state_dir, brains=(), hours=DEFAULT_HOURS, now=None):
    """The whole report. `brains`: paths, or a function returning them. Any window; the app uses app_hours()."""
    now = time.time() if now is None else now
    # The report states the window with one decimal, so the rounded window is the one used.
    hours = DEFAULT_HOURS if math.isnan(hours) else round(min(max(hours, 0.1), math.floor(now / 360) / 10), 1)
    since, state_dir, unreadable = now - hours * 3600, os.path.abspath(state_dir), []
    failures = [*_kanban(state_dir, unreadable), *_webhooks(state_dir, unreadable)]
    for brain in _brain_list(brains):
        failures += [*_reminders(brain, unreadable), *_loops(brain, unreadable)]
    failures = [item for item in failures if item["source"] == "loop" or 0 < item["at"] >= since]
    incidents = _read_json(os.path.join(state_dir, "incidents.json"), "incidents", unreadable)
    kinds = [item["source"] for item in failures]
    return {"scanned_at": int(now), "window_h": int(hours) if hours == int(hours) else hours,
            "incidents": sum(entry.get("status") in OPEN_INCIDENTS for entry in incidents),
            "counts": {source: kinds.count(source) for source in SOURCES if source in kinds},
            "issues": _group(failures), "unreadable": unreadable}


def failed_tasks(state_dir, brain_root, since):
    """Every Kanban task of one brain that failed since a moment, oldest first. Never raises."""
    found = [{"id": item["ref"], "title": _clean(item["title"]), "error": _clean(item["error"]) or NO_REASON,
              "at": item["at"]} for item in _kanban(os.fspath(state_dir), [])
             if item["brain"] == str(brain_root) and 0 < item["at"] >= _time(since)]
    return sorted(found, key=lambda task: (task["at"], task["id"]))


def _when(at):
    return datetime.fromtimestamp(at, timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def _line(text):  # one line, without control characters that a terminal would obey
    return "".join(c if c.isprintable() else " " for c in " ".join(text.split()))


def as_text(report):
    """The report for a person to read; also valid Markdown."""
    hours = f"{report['window_h']} hour" + ("" if report["window_h"] == 1 else "s")
    lines = ["# NAOTA health report", "", f"Scanned {_when(report['scanned_at'])}, looking back {hours}."]
    if report["incidents"]:
        lines += ["", f"Open incidents: {report['incidents']}"]
    if not report["issues"]:
        lines += ["", f"No failures in the last {hours}."]
    for number, issue in enumerate(report["issues"], 1):
        times = "1 time" if issue["count"] == 1 else f"{issue['count']} times"
        lines += ["", f"## {number}. {times}, from {', '.join(issue['sources'])}", "", _line(issue["error"]), ""]
        if issue["last_at"]:
            lines += [f"First {_when(issue['first_at'])}, last {_when(issue['last_at'])}", ""]
        lines += [f"- {item['source']} {_line(item['ref'])}: {_line(item['title'])}" for item in issue["examples"]]
    if report["unreadable"]:
        lines += ["", "Could not read these, so failures in them may be missing:", ""]
        lines += [f"- {_line(path)}" for path in report["unreadable"]]
    return "\n".join(lines) + "\n"
