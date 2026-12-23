"""Turning the pages of a read-only tool into one dataset, and knowing whether it is complete."""
import asyncio
import json
import re
import time
from collections import deque

import result_reader as reader
from result_shaping import FOLLOW_UP, read_by

RECORDS_MAX = 250_000       # imposed
CHARS_MAX = 20_000_000      # imposed
SECONDS_MAX = 240           # imposed: the AI is waiting
SAID_MAX = 300              # words of a source kept in the note, see quyet-dinh.md

# Imposed words, compared without case, "-" and "_".
_ARGUMENTS = (
    ("page", {"page", "pageno", "pagenum", "pagenumber"}),
    ("offset", {"offset", "skip", "start"}),
    ("cursor", {"after", "cursor", "nextcursor", "nextpagetoken", "pagetoken", "startingafter"}),
)
_READ_WORDS = set("""analytics browse check count describe export fetch find get history list lookup query read
report search show stat statistic statistics stats summary view xem""".split())


# How to know an empty page of a list from a document that has an empty list among its fields.
_LISTS = ("data", "results", "records", "rows")
_COUNTS = reader.MARK_NAMES | {"code", "count", "limit", "offset", "ok", "pagesize", "perpage", "status", "statuscode",
                               "success", "successful"}
_SERVICE = {"nextcursor", "nextpagetoken", "endcursor", "after", "before", "next", "previous", "prev", "first", "last",
            "self", "requestid", "timestamp"}
_FINE = {"ok", "success", "list"}


def may_replay(tool, args, declared, looks_write):
    """Q-1. May NAOTA repeat this call on its own? Anything not proven to read is a no.

    `declared(tool, args)`: True or False when the service template says so, None when it says nothing.
    `looks_write(tool, args)`: the app's common classifier."""
    try:
        if not tool or not tool.get("conn_id"):
            return False
        said = declared(tool, args)
        if said is not None:
            return said is True
        name = tool.get("tool") or tool["name"].split("__", 1)[-1]
        return bool(_READ_WORDS & set(re.split(r"[-_.]", name.lower()))) and not looks_write(tool, args)
    except Exception:
        return False


class Dataset:
    """What came back: `records` (a list), or `text` when the tool gave no list."""

    def __init__(self, tool):
        self.tool, self.path, self.records, self.text = tool, "", [], None
        self.pages, self.complete, self.total, self.notes = 0, False, None, []
        self.blanks = {}
        self.error = ""

    def meta(self):
        return {"source_tool": self.tool, "pages_read": self.pages, "records": len(self.records),
                "complete": self.complete, "reported_total": self.total, "note": " ".join(self.notes)}

    def as_json(self, fetched_at):
        """The stored form; earlier versions wrote the same shape without `path` and `blanks`."""
        extra = {"fetched_at": fetched_at, "path": self.path, "blanks": [list(path) for path in self.blanks]}
        return reader.dump({"naota_dataset": {**self.meta(), **extra}, "records": self.records})


def _blank_paths(record, seen, path=()):
    """Blank fields, which the dataset drops, and every field directly in a record: the order met decides its name."""
    for key, value in record.items():
        if isinstance(value, dict) and value and len(path) < 3:
            _blank_paths(value, seen, path + (key,))
        elif not path or reader.is_blank(value):
            seen.setdefault(path + (key,), True)


def _paging_argument(schema, args, wanted):
    """(name with dots, kind); name is "" when the tool has no such argument."""
    names, queue = [], deque([((schema or {}).get("properties") or {}, "", 0)])
    while queue:
        properties, prefix, depth = queue.popleft()
        for name, spec in properties.items():
            names.append(prefix + name)
            if depth < 2 and isinstance(spec, dict) and isinstance(spec.get("properties"), dict):
                queue.append((spec["properties"], prefix + name + ".", depth + 1))
    names += [name for name in args if name not in names]
    for kind, words in _ARGUMENTS:
        for name in ([wanted] if wanted else names):
            if reader.plain_name(name.rsplit(".", 1)[-1]) in words:
                return name, kind
    return wanted or "", ""


def _dig(args, name):
    for part in name.split("."):
        args = args.get(part) if isinstance(args, dict) else None
    return args


def _with(args, name, value):
    head, _, rest = name.partition(".")
    inner = args.get(head)
    return {**args, head: _with(inner if isinstance(inner, dict) else {}, rest, value) if rest else value}


def _default(schema, name):
    for part in name.split("."):
        schema = ((schema or {}).get("properties") or {}).get(part)
    return reader.as_count((schema or {}).get("default"))


def _page(text, path, first):
    """(parsed, records or None, path of the list) of one page."""
    parsed = reader.read(text)
    if parsed is None:
        return None, None, path
    if path or not first:
        found = reader.follow(parsed.value, path)
        if isinstance(found, list):
            return parsed, found, path
        if first:
            return parsed, None, path
        if found is None or parsed.value == {}:
            return parsed, [], path
    found = reader.find_records(parsed.value)
    if found:
        return parsed, found[1], found[0]
    if isinstance(parsed.value, list):
        return parsed, parsed.value, ""
    name = _empty_list(parsed.value)
    return (parsed, None, path) if name is None else (parsed, [], "/" + reader.escape(name))


def _empty_list(value):
    """The list of {"data": [], "total": 0}, which is an answer without records. None for a document: the AI must see it."""
    strays = list(_strays(value))
    if not any(isinstance(stray, str) and (len(stray) > reader.SHORT_FIELD or "\n" in stray) for stray in strays):
        for name in _LISTS:
            if value.get(name) == []:
                return name
    empty = [key for key, child in value.items() if child == []]
    if strays or not empty:
        return None
    return "items" if "items" in empty else empty[0] if len(empty) == 1 else None


def _strays(envelope):
    """Values that say more than paging and "it went well"."""
    for key, value in envelope.items():
        name = reader.plain_name(key)
        if isinstance(value, dict):
            yield from _strays(value)
        elif not (reader.is_blank(value) or name in _SERVICE or isinstance(value, str) and value.strip().lower() in _FINE
                  or name in _COUNTS and (isinstance(value, bool) or reader.as_count(value) is not None)):
            yield value


async def gather(name, call, schema, args, pages, page_param, path, work, clock=time.monotonic):
    """Read up to `pages` pages. `call(args)` is the tool as the AI would call it, permissions included;
    `work(function, *args)` runs slow reading off the event loop."""
    data = Dataset(name)
    data.path = path
    argument, kind = _paging_argument(schema, args, page_param)
    deadline = clock() + SECONDS_MAX
    position = first_position = None
    chars, before, now_args = 0, None, args
    note = data.notes.append

    while True:
        try:
            with read_by(FOLLOW_UP):
                text = await asyncio.wait_for(call(now_args), max(0, deadline - clock()))
            text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
            parsed, records, found_path = await work(_page, text, data.path, not data.pages)
            failed = reader.says_error(text) or bool(parsed) and reader.value_is_error(parsed.value)
        except (asyncio.TimeoutError, TimeoutError):
            text, parsed, records, failed = "ERROR: the source took too long.", None, None, True
        except Exception as problem:
            text, parsed, records, failed = "ERROR: %s" % (str(problem) or type(problem).__name__), None, None, True
        if failed and not records:
            if not data.pages:
                data.error = text
                return data
            note("Stopped after page %d, the source said: %s" % (data.pages, _said(text, parsed)))
            return data
        if records is None:
            if data.pages:
                note("Stopped after page %d: the next answer had no list." % data.pages)
                return data
            data.text, data.pages = text, 1
            return data

        marks = reader.page_marks(parsed.value)
        data.total = marks.get("total", data.total)
        if not kind and argument:
            kind = "cursor" if "cursor" in marks and "page" not in marks else "page"
        if position is None:
            given = _dig(args, argument) if argument else None
            position = given if kind == "cursor" else reader.as_count(given)
            if position is None and kind == "page":
                position = marks.get("page", _default(schema, argument))
                position = 1 if position is None else position
            position = position or (0 if kind == "offset" else position)
            first_position = position
        if data.pages and not records:
            data.complete = _enough(data, kind, first_position)
            return data
        kept = await work(_keep, records, data.blanks)
        size = await work(lambda: len(json.dumps(kept, ensure_ascii=False)))
        if data.pages and kept == before:
            note('The source returned the same records again, so "%s" does not turn its pages; '
                 'name the right argument in page_param.' % argument)
            return data
        if data.pages and (chars + size > CHARS_MAX or len(data.records) + len(kept) > RECORDS_MAX):
            note("Stopped: the dataset is as large as it may get. Narrow the period or the filters.")
            return data
        chars += size
        data.path = found_path
        data.records.extend(kept)
        data.pages += 1
        before = kept

        following = _next(kind, position, marks, records, argument)
        total_pages = marks.get("total_pages")
        ended = marks.get("has_more") is False
        goes_on = marks.get("has_more") is True
        if total_pages is not None and (kind == "page" or not kind):
            last = position >= total_pages - (first_position == 0) if kind else total_pages <= 1
            ended, goes_on = ended or last, goes_on or not last
        if data.total is not None and not goes_on:  # a "total" beside "has more" only counts this page
            ended = ended or len(data.records) >= data.total or (
                kind == "offset" and position + len(records) >= data.total)
        if kind == "cursor" and following is None and not ended:
            if goes_on or data.pages == 1:
                note("The source gave no next cursor and does not say that this is everything.")
                return data
            ended = True
        if ended or not records:
            data.complete = _enough(data, kind, first_position)
            return data
        if not kind:
            hint = " Only one page could be read: no paging argument was recognised, name it in page_param." * (pages > 1)
            note("The source does not say that this is everything." + hint)
            return data
        if data.pages >= pages:
            note("Stopped at the %d page(s) asked for; ask for more pages to get the rest." % pages)
            return data
        if clock() >= deadline:
            note("Stopped after %d seconds; narrow the period or read fewer pages." % SECONDS_MAX)
            return data
        if following == position:
            note("Stopped: the source keeps giving the same cursor.")
            return data
        position = following
        now_args = _with(args, argument, position)


def _keep(records, blanks):
    for record in records:
        if isinstance(record, dict):
            _blank_paths(record, blanks)
    return reader.drop_empty(records)


def _enough(data, kind, first_position):
    late = {"page": (0, 1, None), "offset": (0, None), "cursor": (None, "", 0)}.get(kind)
    if late and first_position not in late:
        data.notes.append("Reading started at %s, earlier records are not included." % json.dumps(first_position))
        return False
    if data.total is not None and data.total > len(data.records):
        data.notes.append("The source reports %d records, only %d arrived." % (data.total, len(data.records)))
        return False
    return True


def _next(kind, position, marks, records, argument):
    if kind == "page":
        return position + 1
    if kind == "offset":
        return position + len(records)
    if kind == "cursor":
        if "cursor" in marks:
            return marks["cursor"]
        last = records[-1] if records else None
        if marks.get("has_more") and isinstance(last, dict) and "after" in reader.plain_name(argument):
            return last.get("id")  # "starting after this record" style
    return None


def _said(text, parsed):
    return (reader.error_words(parsed.value, SAID_MAX) if parsed else "") or text[:SAID_MAX]
