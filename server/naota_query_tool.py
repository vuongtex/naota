"""The `naota_query` tool: read on, search and calculate over data too large for the chat."""
import asyncio
import datetime
import functools
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import result_reader as reader
from brain_path import canonical_brain
from dataset_pages import gather, may_replay
from result_shaping import THREADS
from dataset_sql import ROWS_MAX, SqlRefused, TableCache, Tables, is_sheet, sheet_header

NAME = "naota_query"
CHARS = (1000, 7000, 30_000)    # imposed: least, default, most characters of an answer
RECORDS = (50, 1000)            # imposed: default, most records
LINES = (80, 5000)              # imposed: default, most lines
CONTEXT = 1                     # lines shown before and after a match

DESCRIPTION = (
    "Read, search or calculate over data too large for the chat. Give `ref` (tr_..., from a shortened result), or `tool` "
    "+ `args` to call a read-only connection tool; `pages` fetches many pages into one dataset. For any total, count, "
    "average or ranking ALWAYS use `sql`, never add up by eye. Tables: `records` (_row; nested fields as parent_child) and "
    "`records_<list>` (_record = records._row). Unsure of the columns: `describe`. Quote dates: '2026-10-05'. "
    "Otherwise read on with `offset`, `limit`, `fields`; for text use `search`. `path` is a JSON pointer to a list, text "
    "or object inside. Tell the owner when the answer says the data is not complete.")

_TYPES = {"ref": "string", "tool": "string", "args": "object", "pages": "integer", "page_param": "string",
          "path": "string", "sql": "string", "fields": "array", "offset": "integer", "limit": "integer",
          "search": "string", "describe": "boolean", "max_chars": "integer"}
SCHEMA = {"type": "object", "properties": {name: {"type": kind} for name, kind in _TYPES.items()}}
SCHEMA["properties"]["fields"]["items"] = {"type": "string"}


_CUT = "Only the first %d rows are shown. Group, filter, or select fewer columns."
_CHECK = ("Nothing matched the condition. The data may write it differently (date form, case, accents, spaces): look at "
          "real values with select distinct before saying there is none.")


class Refused(Exception):
    """The message goes to the AI."""


class _Source:
    """One opened piece of data: kind is records, text or document."""

    def __init__(self, kind, value, ref="", meta=None, path="", blanks=(), chars=0, marks=None):
        self.kind, self.value, self.ref, self.meta, self.path = kind, value, ref, meta, path
        self.blanks, self.chars, self.marks = blanks, chars, marks or {}
        self.header = sheet_header(value) if kind == "records" and value and is_sheet(value) else None

    def rows(self):
        return self.value[1:] if self.header else self.value

    def head(self):
        """What every answer says about where the data came from and whether it is all of it."""
        head = {"ref": self.ref} if self.ref else {"ref": None, "ref_note": "Not kept; ask the source again next time."}
        if self.meta:
            head["source"] = {key: self.meta.get(key) for key in
                              ("source_tool", "pages_read", "complete", "reported_total", "note") if self.meta.get(key) is not None}
        elif self.kind == "records" and self.marks:
            total, more = self.marks.get("total"), self.marks.get("has_more")
            count = len(self.rows())
            if (total or 0) > count or more or (self.marks.get("total_pages") or 1) > 1:
                head["source"] = {"complete": False, "reported_total": total,
                                  "note": "One page only. Use `tool`, `args` and `pages` to gather all of it."}
            elif total == count or more is False:
                head["source"] = {"complete": True}
        if self.header:
            head["header_row"] = "The first row was used as column names and is not a record."
        elif self.kind == "records" and self.value and is_sheet(self.value):
            head["header_row"] = "No header row was recognised: columns are c1, c2..., every row is a record."
        return head


def _whole(args, name, default, low, high=None):
    value = args.get(name)
    if value is None or value == "":
        return default
    number = reader.as_count(value)
    if number is None:
        raise Refused("`%s` must be a whole number, 0 or more." % name)
    return max(low, number) if high is None else min(high, max(low, number))


class QueryTool:
    """`tools()` gives the final tool table when it is asked, not before: {name: {"name", "tool", "conn_id",
    "label", "schema", "call": async args -> result}}. `shaper` is the ResultShaper of the app."""

    def __init__(self, shaper, brain, tools, declared, looks_write, on_answer=None, env=os.environ, cache=None):
        self._shaper, self._brain, self._tools = shaper, brain, tools
        self._declared, self._looks_write, self._on_answer, self._env = declared, looks_write, on_answer, env
        self._cache = cache or _shared_cache

    def entry(self):
        """The row for the tool table."""
        return {"name": NAME, "description": DESCRIPTION, "schema": SCHEMA, "call": self.call, "conn_id": ""}

    async def call(self, args):
        """The answer as text; every failure is a text that starts with ERROR:."""
        args = args if isinstance(args, dict) else {}
        used = {"tool": "", "ref": ""}
        try:
            answer = await self._answer(args, used)
        except (Refused, SqlRefused) as problem:
            answer = "ERROR: %s" % problem
        except Exception as problem:
            print("naota: naota_query failed (%s)" % type(problem).__name__, file=sys.stderr)
            answer = "ERROR: naota_query could not read this data. Call the source tool directly."
        self._shaper.sizes.add(NAME, 0, len(answer), "query", "naota-query")
        if self._on_answer:
            try:
                self._on_answer(used["tool"], len(answer), args, used["ref"])
            except Exception as problem:
                print("naota: naota_query report failed (%s)" % type(problem).__name__, file=sys.stderr)
        return answer

    async def _answer(self, args, used):
        size = reader.as_count(args.get("max_chars"))
        size = CHARS[1] if size is None else min(CHARS[2], max(CHARS[0], size))
        path = args.get("path") or ""
        if not isinstance(path, str):
            raise Refused("`path` must be a JSON pointer such as /data/orders.")
        sql = args.get("sql")
        ref = args.get("ref")
        if ref:
            used["ref"] = ref = str(ref).strip()
            if sql:
                key = (canonical_brain(self._brain), ref, path)
                return await _run(_sql_pool, self._sql, sql, size, key, None, used)
            source = await _run(_read_pool, self._open_ref, ref, path, args, used)
        elif args.get("tool"):
            source = await self._open_tool(args, path, used)
            if isinstance(source, str):
                return source
            if sql:
                key = (canonical_brain(self._brain), source.ref, path) if source.ref else None
                return await _run(_sql_pool, self._sql, sql, size, key, source, used)
        else:
            raise Refused("Give `ref` (a tr_... reference) or `tool` with `args`.")
        return await _run(_read_pool, self._view, source, args, size)

    # --- Opening ---

    def _kept(self, ref):
        kept = self._shaper.store.get(ref, self._brain)
        if kept is None:
            raise Refused("No stored result for this ref. Results are kept about %d hours: call the source tool again, "
                          "or use `tool` and `args` here." % self._shaper.store.hours())
        return kept

    def _open_ref(self, ref, path, args, used):
        kept = self._kept(ref)
        source = _open(kept.text, path, ref, _wants_records(args))
        used["tool"] = (source.meta or {}).get("source_tool") or kept.tool
        return source

    async def _open_tool(self, args, path, used):
        name, table = str(args["tool"]), self._tools()
        used["tool"] = name
        if name == NAME:
            raise Refused("naota_query cannot call itself. Name a read-only tool of a connection, or give `ref`.")
        tool = table.get(name)
        if not tool:
            near = [other for other in table if name.split("__")[-1].lower() in other.lower()]
            raise Refused("There is no tool %r. Use the exact name from the tool list.%s"
                          % (reader.cut(name, reader.SHORT_FIELD),
                             " Similar: %s." % ", ".join(reader.names_within(near, CHARS[0] // reader.SIDE)) if near else ""))
        given = args.get("args")
        if isinstance(given, str):
            try:
                given = json.loads(given)
            except ValueError:
                given = None
        given = given if isinstance(given, dict) else {}
        if not may_replay(tool, given, self._declared, self._looks_write):
            raise Refused("%s is not known to be read-only, so NAOTA will not call it by itself. Call it directly, then "
                          "use the tr_... reference of its result here." % name)
        most = reader.as_count(self._env.get("NAOTA_QUERY_MAX_PAGES") or 200)
        most = 200 if most is None else min(500, max(1, most))
        pages = _whole(args, "pages", 1, 1, most)
        data = await gather(name, tool["call"], tool.get("schema"), given, pages, str(args.get("page_param") or ""),
                            path, functools.partial(_run, _read_pool))
        if data.error:
            return data.error[:CHARS[2]]
        if data.text is not None:
            store = functools.partial(self._shaper.store.put, data.text, self._brain, name, tool.get("conn_id", ""), "page")
            ref = await _run(_read_pool, store)
            used["ref"] = ref
            return await _run(_read_pool, _open, data.text, path, ref, _wants_records(args))

        def keep():
            text = data.as_json(datetime.datetime.now().replace(microsecond=0).isoformat())
            return self._shaper.store.put(text, self._brain, name, tool.get("conn_id", ""), "dataset"), len(text)
        ref, chars = await _run(_read_pool, keep)
        used["ref"] = ref
        return _Source("records", data.records, ref, data.meta(), path, list(data.blanks), chars)

    # --- Calculating ---

    def _sql(self, sql, size, key, source, used):
        ready = self._cache.get(key) if key else None
        if ready is None or (ready[2] is not None and self._shaper.store.now() >= ready[2]):
            if source is None:
                kept = self._kept(key[1])
                source = _open(kept.text, key[2], key[1], True)
                source_tool, expires = (source.meta or {}).get("source_tool") or kept.tool, kept.expires_at
            else:
                source_tool, expires = used["tool"], None
            if source.kind != "records":
                raise Refused(_NOT_RECORDS)
            ready = (Tables(source.value, source.blanks), source.head(), expires, source_tool)
            if key:
                self._cache.put(key, ready, source.chars)
        tables, head, _, used["tool"] = ready
        try:
            head = {**head, "total_records": tables.tables[0].rows}
            frame = {"naota_query": {**head, "check": max(_CUT % ROWS_MAX, _CHECK, key=len)}, "columns": [], "rows": []}
            columns, rows, more, filtered = tables.select(sql, size - len(reader.dump(frame)))
        except SqlRefused as problem:
            text = "%s Tables: " % problem
            raise SqlRefused(text + reader.dump(tables.describe(size - len("ERROR: " + text)))) from None
        if more:
            head["cut"] = _CUT % len(rows)
        empty = not rows or (len(rows) == 1 and all(cell in (None, 0) for cell in rows[0]))
        if empty and filtered:
            head["check"] = _CHECK
        return reader.dump({"naota_query": head, "columns": columns, "rows": rows})

    # --- Reading ---

    def _view(self, source, args, size):
        if source.kind == "text":
            if args.get("fields"):
                raise Refused("This is text, it has no fields. Use `search`, or `offset` and `limit` for lines.")
            offset = _whole(args, "offset", 0, 0)
            limit = _whole(args, "limit", LINES[0], 1, LINES[1])
            words = args.get("search")
            view = functools.partial(_search, words=str(words)) if words else _lines
            return view(source, offset, limit, size)
        if args.get("search"):
            raise Refused("`search` is for text. This is JSON data: use `sql` with LIKE on the records, or `path` to a long text.")
        if source.kind == "document":
            if _wants_records(args):
                raise Refused(_NOT_RECORDS)
            head = {**source.head(), "kind": "document", "characters": source.chars}
            whole = reader.dump({"naota_query": head, "document": source.value})
            if len(whole) <= size:
                return whole
            head["note"] = "An outline: [brackets] stand for what was left out. Read a part with `path`, e.g. /key/0/key."
            room = size - len(reader.dump({"naota_query": head, "document": ""}))
            return reader.dump({"naota_query": head, "document": reader.outline(source.value, room)})
        if args.get("describe"):
            tables = Tables(source.value, source.blanks)
            try:
                out = {"naota_query": {**source.head(), "total_records": tables.tables[0].rows}, "tables": ""}
                return reader.dump({**out, "tables": tables.describe(size - len(reader.dump(out)))})
            finally:
                tables.close()
        return _records(source, args, size)


_NOT_RECORDS = ("There is no list of records here, so `sql`, `fields` and `describe` do not apply. Text: use `search`, or "
                "`offset` and `limit`. A document: give `path` to a list inside.")


def _wants_records(args):
    return bool(args.get("sql") or args.get("fields") or args.get("describe"))


def _open(text, path, ref, want_records):
    """Understand a stored result, optionally only the part at `path`."""
    parsed = reader.read(text)
    if parsed is None:
        if path:
            raise Refused("This is plain text, `path` does not apply. Leave it out.")
        return _Source("text", text, ref, chars=len(text))
    value = parsed.value
    info = value.get("naota_dataset") if isinstance(value, dict) else None
    if isinstance(info, dict) and isinstance(value.get("records"), list):
        found = value["records"] if path in ("", info.get("path"), "/records") else reader.follow(value["records"], path)
        if found is reader.MISSING:
            found = reader.follow(value, path)
        if found is value["records"]:
            return _Source("records", found, ref, info, path, info.get("blanks") or (), len(text))
    elif path:
        found = reader.follow(value, path)
        if found is reader.MISSING and not path.startswith("/"):
            found = reader.follow(value, "/" + path.replace(".", "/"))
    else:
        found = reader.find_records(value)
        if found:
            return _Source("records", found[1], ref, path=found[0], chars=len(text), marks=reader.page_marks(value))
        found, path = value, ""
    if found is reader.MISSING:
        raise Refused("There is nothing at path %r. Call again without `path` to see what is inside."
                      % reader.cut(path, reader.SHORT_FIELD))
    if isinstance(found, list):
        return _Source("records", found, ref, path=path, chars=len(text),
                       marks=reader.page_marks(value) if len(found) else None)
    if isinstance(found, dict):
        inner = reader.find_records(found) if want_records else None
        if inner:
            return _Source("records", inner[1], ref, path=path + inner[0], chars=len(text))
        return _Source("document", found, ref, path=path, chars=len(reader.dump(found)))
    if isinstance(found, str) and (len(found) > reader.SHORT_FIELD or "\n" in found):
        return _Source("text", found, ref, path=path, chars=len(found))
    raise Refused("The value at %s is just %s. Leave out `path` for the whole result." % (path, reader.dump(found)))


_NONE = object()


def _pick(record, name):
    """A field by its own name first, then as parent.child."""
    if not isinstance(record, dict):
        return _NONE
    if name in record:
        return record[name]
    head, dot, rest = name.partition(".")
    while dot:
        if isinstance(record.get(head), dict):
            found = _pick(record[head], rest)
            if found is not _NONE:
                return found
        more, dot, rest = rest.partition(".")
        head += "." + more
    return _NONE


def _records(source, args, size):
    rows, header = source.rows(), source.header
    total = len(rows)
    wanted = args.get("fields") or []
    if not isinstance(wanted, list) or not all(isinstance(name, str) for name in wanted):
        raise Refused('`fields` must be a list of names, like ["id", "customer.name"].')
    offset = _whole(args, "offset", 0, 0)
    limit = _whole(args, "limit", RECORDS[0], 1, RECORDS[1])
    if source.value and is_sheet(source.value):
        width = max(len(row) for row in source.value if isinstance(row, list))
        names = [str(name) for name in header or []]
        names += ["c%d" % (at + 1) for at in range(len(names), width)]
    else:
        names = reader.field_names(rows)[0]
        names += [".".join(path) for path in source.blanks if len(path) == 1 and path[0] not in names]
    head = {**source.head(), "total_records": total, "offset": offset, "returned": 0}

    def view(record):
        if isinstance(record, list) and wanted:
            record = dict(zip(names, record))
        if not wanted or not isinstance(record, dict):
            return record
        found = ((name, _pick(record, name)) for name in wanted)
        return {name: value for name, value in found if value is not _NONE}

    side = size // reader.SIDE  # both lists of names share it
    if wanted:
        known = {name for name in wanted if name in names or any(view_has(row, name) for row in rows)}
        unknown = [name for name in wanted if name not in known]
        if unknown and not known and rows:
            raise Refused("No record has %s. Fields: %s" % (", ".join(reader.names_within(unknown, CHARS[0] // reader.SIDE)),
                                                            reader.dump(reader.names_within(names, side))))
        if unknown:
            head["unknown_fields"] = reader.names_within(unknown, side)
            side -= len(reader.dump(head["unknown_fields"]))
    if source.path:
        head["path"] = source.path
    head["fields"] = reader.names_within(names, side)

    def room(**more):
        return size - len(reader.dump({"naota_query": {**head, "returned": limit, "next_offset": total, **more}, "records": []}))
    shown, used, budget = [], 0, room()
    for row in rows[offset:offset + limit]:
        row = view(row)
        length = len(reader.dump(row)) + 1
        if used + length > budget:
            if not shown:
                head["record_too_big"] = "This record alone has %d characters. Pick `fields`." % length
                shown.append(reader.outline(row, room()))
            break
        shown.append(row)
        used += length
    head["returned"] = len(shown)
    if offset + len(shown) < total:
        head["next_offset"] = offset + len(shown)
    return reader.dump({"naota_query": head, "records": shown})


def view_has(row, name):
    return _pick(row, name) is not _NONE


def _text_head(source, lines, words, tail="]\n"):
    """First line of a text answer. What is known about the source is cut so that any line still fits in the smallest answer."""
    head = "[naota_query ref=%s | %s | the text has %d lines" % (source.ref or "none", words, lines)
    if source.meta or not source.ref:
        about = " | " + reader.dump({key: value for key, value in source.head().items() if key != "ref"})
        longest = reader.PIECE_MAX + len("%d: \n" % reader.READ_MAX)
        head += about[:max(0, CHARS[0] - longest - len(head) - len(tail))]
    return head + tail


def _lines(source, offset, limit, size):
    """Whole lines from `offset`. Everything after the first line of the answer is the exact text."""
    lines = reader.split_lines(source.value, True)
    words, more = "lines %d-%d", " | next offset %d]\n"
    total = len(lines)
    room = size - len(_text_head(source, total, words % (total, total), more % total))
    shown = []
    for line in lines[offset:offset + limit]:
        room -= len(line)
        if room < 0:
            break
        shown.append(line)
    end = offset + len(shown)
    return _text_head(source, total, words % (offset + 1, end) if shown else "no lines at this offset",
                      more % end if end < total else " | end of the text]\n") + "".join(shown)


def _search(source, offset, limit, size, words):
    lines = reader.split_lines(source.value)
    wanted = list(dict.fromkeys(re.findall(r"\w+", words.casefold()))) or [words.casefold().strip()]
    scores = [sum(word in line for word in wanted) for line in map(str.casefold, lines)]
    best = max(scores, default=0)
    if not best:
        return _text_head(source, len(lines), "no line has any of these words")
    hits = [at for at, score in enumerate(scores) if score == best]
    words = "%d lines match" % len(hits)
    if best < len(wanted):
        words = "PARTIAL match only: no line has all %d words, %d lines have %d of them" % (len(wanted), len(hits), best)

    def head(shown, start):
        tail = " | more matches: offset %d]\n" % (start + shown) if start + shown < len(hits) else "]\n"
        return _text_head(source, len(lines), words + ", showing %d from match %d" % (shown, start + 1), tail)
    room = size - len(_text_head(source, len(lines), words + ", showing %d from match %d" % (len(hits), len(hits)),
                                 " | more matches: offset %d]\n" % len(hits)))
    out, shown, last, hit = [], 0, -1, set(hits)
    for at in hits[offset:offset + limit]:
        block = ["%d%s %s\n" % (near + 1, ":" if near in hit else "-", lines[near])
                 for near in range(max(last + 1, at - CONTEXT), min(len(lines), at + CONTEXT + 1))]
        if out and at - CONTEXT > last + 1:
            block.insert(0, "--\n")
        if sum(map(len, block)) > room:
            if not shown:
                out, shown = ["%d: %s\n" % (at + 1, lines[at])], 1
            break
        room -= sum(map(len, block))
        out += block
        last, shown = max(last, at + CONTEXT), shown + 1
    return head(shown, offset) + "".join(out)


# --- Threads: reading beside the event loop, and one heavy SQL at a time ----------------------

_read_pool, _sql_pool = {"size": THREADS}, {"size": 1}  # SQL waits in line
_pool_lock = threading.Lock()
_shared_cache = TableCache()


async def _run(pool, function, *args):
    with _pool_lock:
        if "pool" not in pool:
            pool["pool"] = ThreadPoolExecutor(pool["size"], thread_name_prefix="naota-query")
    return await asyncio.get_running_loop().run_in_executor(pool["pool"], functools.partial(function, *args))
