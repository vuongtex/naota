"""Decides in which form a tool result reaches the AI, keeping the full original first."""
import asyncio
import contextlib
import contextvars
import functools
import json
import os
import sys
import threading
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import result_reader as reader
from result_stats import SizeLog
from result_store import ResultStore, new_ref

SHORT = 1200            # imposed: below this a result passes untouched
HOW_MAX = 500           # imposed: longest advice inside a shaped result
SETTINGS_SECONDS = 1.0  # settings are re-read this often at most
WHOLE_ENOUGH = 3        # imposed: with fewer whole records than this, shortened ones may tell more
THREADS = 2             # see quyet-dinh.md

SOFTWARE, AI, FOLLOW_UP = "software", "ai", "follow_up"
_reading = contextvars.ContextVar("naota_result_reader", default=SOFTWARE)

Gate = namedtuple("Gate", "on inline preview")
Delivered = namedtuple("Delivered", "value changed ref to_ai")

_ON, _OFF = {"1", "true", "on", "yes"}, {"0", "false", "off", "no"}


# --- K-14: who is reading -------------------------------------------------------------------

def who_reads():
    return _reading.get()


@contextlib.contextmanager
def read_by(who):
    """Nested use is fine; the previous reader is back afterwards, errors included."""
    before = _reading.get()
    _reading.set(who)
    try:
        yield
    finally:
        _reading.set(before)


def carry(function):
    """Wrap work handed to a bare thread or executor; asyncio.to_thread already does this."""
    context = contextvars.copy_context()
    return lambda *args, **kwargs: context.copy().run(function, *args, **kwargs)


# --- K-9: settings --------------------------------------------------------------------------

def _number(env, name, default, low, high):
    try:
        return min(high, max(low, int(float(env.get(name) or default))))
    except (TypeError, ValueError, OverflowError):
        return default


def store_limits(env=os.environ):
    """(hours a result is kept, megabytes of the store)."""
    return (_number(env, "NAOTA_TOOL_RESULT_TTL_HOURS", 24, 1, 336),
            _number(env, "NAOTA_TOOL_RESULT_STORE_MB", 256, 8, 8192))


def _switch(value):
    word = str(value).strip().lower()
    return True if word in _ON else False if word in _OFF else None


def _is_on(settings, env):
    forced = _switch(env.get("NAOTA_TOOL_RESULT_SHAPING"))
    if forced is not None:
        return forced
    try:
        settings = settings()
        chosen = _switch((settings.get("mcp") or {}).get("result_shaping"))
        if chosen is not None:
            return chosen
        preset = (settings.get("context_runtime") or {}).get("preset_choice") or {}
        return not (preset.get("source") == "user" and preset.get("level") == "off")
    except Exception:  # unreadable settings count as on
        return True


# --- Compact forms --------------------------------------------------------------------------

def _plan(objects):
    """{field: None | ("object", plan) | ("list", plan)}; mixed fields stay plain JSON."""
    values = {}
    for item in objects:
        for key, value in item.items():
            values.setdefault(key, []).append(value)
    plan = {}
    for key, found in values.items():
        plan[key] = None
        if all(isinstance(value, dict) for value in found):
            plan[key] = ("object", _plan(found))
        elif all(isinstance(value, list) for value in found):
            items = [item for value in found for item in value]
            if items and all(isinstance(item, dict) for item in items):
                plan[key] = ("list", _plan(items))
    return plan


def _fields(plan):
    return [key if nested is None else {key: _fields(nested[1]) if nested[0] == "object" else [_fields(nested[1])]}
            for key, nested in plan.items()]


def _row(item, plan):
    row = []
    for key, nested in plan.items():
        value = item.get(key)
        if value is not None and nested:
            value = (_row(value, nested[1]) if nested[0] == "object"
                     else [_row(child, nested[1]) for child in value])
        row.append(value)
    while row and row[-1] is None:
        row.pop()
    return row


def _without_list(value, path, mark):
    """A copy of the envelope with the record list replaced by a mark."""
    if not path:
        return None
    head, _, rest = path[1:].partition("/")
    key = head.replace("~1", "/").replace("~0", "~")
    return {**value, key: _without_list(value[key], "/" + rest, mark) if rest else mark}


HOW_ROWS = ('`rows` follow `fields` in order: {"x":["a","b"]} is an object x with a and b, {"x":[["a"]]} a list of '
            'such objects; null or missing cells were blank. ')
HOW_PLAIN = "Records are whole. "
HOW_ALL = 'Nothing is missing, do not call the source again. Totals and ranking: naota_query {"ref":"%s","sql":"select ... from records"}.'
HOW_PART = ('This is a PART; do not call the source again for the rest. Next: naota_query {"ref":"%s","offset":%d}. '
            'Totals, counts, ranking over all: same ref with "sql":"select ... from records".')
HOW_SHORT = ('These records are SHORTENED: [brackets] tell how long a field really is. Do not call the source again. One field in '
             'full: naota_query {"ref":"%s","path": like long_field_path}. More records: "offset":%d. Totals, ranking: '
             '"sql":"select ... from records".')
HOW_OUTLINE = ('This is an OUTLINE: text in [brackets] stands for what was left out. Do not call the source again. Read one '
               'part: naota_query {"ref":"%s","path":"/key/0/key"}. For record lists add "fields", "offset" or "sql".')


def _names(records):
    """(names of the fields that have a value somewhere, how many are blank in every record)."""
    valued, every = {}, {}
    for record in records:
        if isinstance(record, dict):
            for key, value in record.items():
                every[key] = True
                if key not in valued and reader.has_value(value):
                    valued[key] = True
    return [name for name in every if name in valued], len(every) - len(valued)


def _shorten(record, cap, sizes):
    """The record with every field name and every field up to `cap` characters; longer ones say their length."""
    def small(value):
        if isinstance(value, str):
            return reader.cut(value, cap)
        if isinstance(value, (dict, list)):
            if id(value) not in sizes:  # measured once: a field may have megabytes
                sizes[id(value)] = len(reader.dump(value))
            return reader.outline(value, cap) if sizes[id(value)] > cap else value
        return value
    if isinstance(record, dict):
        return {key: small(value) for key, value in record.items()}
    return [small(value) for value in record] if isinstance(record, list) else small(record)


def _long_field(records, short, path):
    """JSON pointer of the first field that was shortened."""
    for at, (record, brief) in enumerate(zip(records, short)):
        pairs = record.items() if isinstance(record, dict) else enumerate(record) if isinstance(record, list) else ()
        for key, value in pairs:
            if brief[key] != value:
                return "%s/%d/%s" % (path, at, reader.escape(str(key)))
    return "%s/0" % path


def _records_form(parsed, path, records, ref, length, limit, whole, error):
    """The most records that fit in `limit`, as text; all of them or None when `whole`.

    Whole records are preferred. When fewer than three fit, records with their long fields shortened
    are sent instead, if that shows at least twice as many."""
    total, shown, sizes = len(records), [], {}
    envelope = _without_list(parsed.value, path, "[%d records: see below]" % total)
    marks = {}
    if envelope is not None and not whole and len(reader.dump(envelope)) > limit // reader.SIDE:
        envelope, marks = reader.outline(envelope, limit // reader.SIDE), reader.page_marks(parsed.value)
    names, blank = _names(records)

    def render(count, cap=0):
        if len(shown) < count:
            shown.extend(reader.drop_empty(records[len(shown):count]))
        some = full = shown[:count]
        if cap:
            some = [_shorten(record, cap, sizes) for record in full]
        plain, body, how = {"records": some}, None, HOW_PLAIN * (not cap)
        if all(isinstance(item, dict) for item in some):
            plan = _plan(some)
            body = {"fields": _fields(plan), "rows": [_row(item, plan) for item in some]}
        if body is not None and len(reader.dump(body)) < len(reader.dump(plain)) - len(HOW_ROWS):
            how = HOW_ROWS
        else:
            body = plain
        how += HOW_SHORT % (ref, count) if cap else HOW_ALL % ref if count == total else HOW_PART % (ref, count)
        head = {"ref": ref, "showing": ("all %d records" % total if count == total
                                        else "first %d of %d records" % (count, total)) + ", SHORTENED" * bool(cap),
                "original_chars": length, "blank_fields_removed": full != records[:count], "how": how}
        if path:
            head["records_path"] = path
        if cap:
            head["long_field_path"] = _long_field(full, some, path)
        out = {"naota_stored_result": head, **error}
        if parsed.lead:
            out["text_before"] = parsed.lead
        if marks:
            out["source_reports"] = marks
        if envelope is not None:
            out["envelope"] = envelope
        seen = set().union(*(item for item in full if isinstance(item, dict)))
        others = [name for name in names if name not in seen]
        if others:
            out["fields_not_shown"] = reader.names_within(others, limit // reader.SIDE)
        if blank:
            out["fields_always_blank"] = blank
        return reader.dump({**out, **body})

    count, text = reader.most(render, limit, 1, total)
    if whole:
        return text if count == total else None
    if count < WHOLE_ENOUGH:
        more = reader.most(lambda n: render(n, reader.SHORT_FIELD), limit, 1, total)[0]
        if more >= 2 * max(1, count):  # then let the fields grow into the room that is left
            return reader.most(lambda cap: render(more, cap), limit, reader.SHORT_FIELD, limit)[1]
    return text


def _outline_form(parsed, found, ref, length, limit, error):
    head = {"ref": ref, "showing": "outline", "original_chars": length, "how": HOW_OUTLINE % ref}
    out = {"naota_stored_result": head, **error}
    if parsed.lead:
        out["text_before"] = parsed.lead
    marks = reader.page_marks(parsed.value)
    if marks:
        out["source_reports"] = marks
    if found:
        head["records_path"], head["record_count"] = found[0], len(found[1])
        names, blank = _names(found[1])
        if names:
            out["record_fields"] = reader.names_within(names, limit // reader.SIDE)
        if blank:
            out["fields_always_blank"] = blank
    out["outline"] = reader.outline(parsed.value, limit - len(reader.dump(out)) - len(',"outline":'))
    return reader.dump(out)


TEXT_NOTE = ('[naota_stored_result ref=%s | PART of a text: %d lines, %d characters. Do not call the source again. '
             'Read on: naota_query {"ref":"%s","offset":%d} (offset = lines to skip). Find words: naota_query '
             '{"ref":"%s","search":"words"}]\n')
TEXT_MARK, TEXT_GAP = "[lines %d-%d]\n", "[lines %d-%d not shown]\n"


def text_form(text, ref, max_chars):
    """K-15. First and last lines of a long text; "" when not even one of each fits."""
    lines = reader.split_lines(text, True)
    total = len(lines)

    def note(offset):
        return TEXT_NOTE % (ref, total, len(text), ref, offset, ref)
    room = max_chars - len(note(total)) - len((TEXT_MARK * 2 + TEXT_GAP) % ((total,) * 6)) - len("\n")
    first, last, used = 0, total, 0
    while last > 0 and (used + len(lines[last - 1]) <= room // 2 or not "".join(lines[last:]).strip()):
        last -= 1
        used += len(lines[last])
    while first < last and used + len(lines[first]) <= room:
        used += len(lines[first])
        first += 1
    if used > room or not first or last == total:
        return ""
    out = [note(first), TEXT_MARK % (1, first), *lines[:first]]
    if first < last:
        out += ["" if lines[first - 1].endswith("\n") else "\n", TEXT_GAP % (first + 1, last), TEXT_MARK % (last + 1, total)]
    return "".join(out + lines[last:])


# --- The unit itself ------------------------------------------------------------------------

class ResultShaper:
    def __init__(self, store, sizes, read_settings=dict, env=os.environ, clock=time.monotonic):
        self.store, self.sizes = store, sizes
        self._read_settings, self._env, self._clock = read_settings, env, clock
        self._settings, self._settings_at = {}, None
        self._pool, self._pool_lock = None, threading.Lock()

    def _recent_settings(self):
        now = self._clock()
        if self._settings_at is None or now - self._settings_at >= SETTINGS_SECONDS:
            self._settings, self._settings_at = self._read_settings(), now
        return self._settings

    def gate(self):
        """K-9. The common switch, the size limit and the preview size."""
        inline = _number(self._env, "NAOTA_TOOL_RESULT_INLINE_CHARS", 8000, 2000, 200_000)
        preview = _number(self._env, "NAOTA_TOOL_RESULT_PREVIEW_CHARS", 6000, 1500, 100_000)
        return Gate(_is_on(self._recent_settings, self._env), inline, min(preview, inline - 1))

    async def deliver(self, result, tool="", conn_id="", label="", brain="", can_query=True, as_answer=False):
        """What the current reader gets for this result. Never raises for a reason of its own.

        `as_answer`: the AI looks at a part of something kept, so it is logged like naota_query."""
        who = who_reads()
        if who == SOFTWARE:
            return Delivered(result, False, "", False)
        if isinstance(result, str) and len(result) < SHORT and who == AI and not as_answer:
            self.sizes.small(len(result))
            return Delivered(result, False, "", True)
        with self._pool_lock:
            if self._pool is None:  # two: big results wait for each other instead of for the web pages
                self._pool = ThreadPoolExecutor(THREADS, thread_name_prefix="naota-results")
        work = functools.partial(self.deliver_now, result, tool, conn_id, label, brain, can_query, as_answer, who)
        return await asyncio.get_running_loop().run_in_executor(self._pool, work)

    def deliver_now(self, result, tool="", conn_id="", label="", brain="", can_query=True, as_answer=False, who=None):
        """The same for callers that are already on a worker thread."""
        who = who or who_reads()
        if who == SOFTWARE:
            return Delivered(result, False, "", False)
        try:
            text = result if isinstance(result, str) else _as_text(result)
            if who == FOLLOW_UP:
                self.sizes.add(tool, len(text), 0, "raw", conn_id, label)
                return Delivered(result, False, "", False)
            sent, ref, shape = text, "", "whole"
            gate = self.gate()
            if gate.on and len(text) >= SHORT:
                sent, ref, shape = self._shape(text, tool, conn_id, brain, can_query, gate)
            if as_answer:
                self.sizes.add("naota_query", 0, len(sent), "query", "naota-query")
            elif len(text) < SHORT:
                self.sizes.small(len(text))
            else:
                self.sizes.add(tool, len(text), len(sent), shape, conn_id, label)
            changed = sent != text
            return Delivered(sent if changed else result, changed, ref, True)
        except Exception as problem:
            print("naota: result shaping skipped (%s)" % type(problem).__name__, file=sys.stderr)
            return Delivered(result, False, "", who == AI)

    def _shape(self, text, tool, conn_id, brain, can_query, gate):
        if reader.says_error(text):
            return text, "", "whole"
        parsed = reader.read(text)
        packed = text
        if parsed:
            if len(text) <= gate.inline and reader.value_is_error(parsed.value):
                return text, "", "whole"
            # Cheap floor first: a megabyte result never gets short enough by losing spaces.
            if not can_query or len(text) <= gate.inline or len("".join(text.split())) <= gate.inline:
                packed = reader.minify(text, parsed.start)
        small = (packed, "", "minified") if len(packed) < len(text) else (text, "", "whole")
        if len(small[0]) <= gate.inline or not can_query:
            return small
        if len(text) > reader.READ_MAX or not self.store.available():
            return text, "", "whole"
        ref = new_ref()
        try:
            made, shape = _make(text, parsed, ref, gate)
        except Exception as problem:
            print("naota: no short form for a result (%s)" % type(problem).__name__, file=sys.stderr)
            made = ""
        if made and len(made) <= gate.inline and len(made) < len(text):
            if self.store.put(text, brain, tool, conn_id, "json" if parsed else "text", ref):
                return made, ref, shape
            return text, "", "whole"
        packed = reader.minify(text, parsed.start) if parsed else text
        return (packed, "", "minified") if len(packed) < len(text) else (text, "", "whole")


def _make(text, parsed, ref, gate):
    if parsed is None:
        return text_form(text, ref, gate.preview), "text"
    error = {}
    if reader.value_is_error(parsed.value):
        error["source_error"] = reader.error_words(parsed.value, gate.preview // reader.SIDE)
    found = reader.find_records(parsed.value)
    if found:
        for limit, whole, shape in ((gate.inline, True, "table"), (gate.preview, False, "part")):
            made = _records_form(parsed, *found, ref, len(text), limit, whole, error)
            if made:
                return made, shape
    return _outline_form(parsed, found, ref, len(text), gate.preview, error), "outline"


def _as_text(result):
    try:
        return json.dumps(result, ensure_ascii=False) if isinstance(result, (dict, list, tuple)) else str(result)
    except (TypeError, ValueError):
        return str(result)


def build(data_dir, encrypt, decrypt, can_encrypt, read_settings=dict, old_shape=None, env=os.environ):
    """One shaper with its store and its size log, wired for the app."""
    store = ResultStore(data_dir, encrypt, decrypt, can_encrypt, lambda: store_limits(env))
    sizes = SizeLog(data_dir, old_shape) if old_shape else SizeLog(data_dir)
    return ResultShaper(store, sizes, read_settings, env)
