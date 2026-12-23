"""Records as SQLite tables, and one read-only SELECT over them, inside hard limits."""
import contextlib
import math
import re
import sqlite3
import threading
import time
from collections import OrderedDict

import result_reader as reader

SQL_MAX = 8000          # imposed: characters of one statement
SECONDS_MAX = 8         # imposed
ROWS_MAX = 500          # imposed
VALUE_MAX = 4_000_000   # imposed 1,000,000 characters, up to four bytes each
COLUMNS_MAX = 300       # imposed
CHILDREN_MAX = 8        # imposed
NAME_MAX = 60           # imposed
HEAP_MAX = 512 * 1024 * 1024  # see quyet-dinh.md
PATTERN_MAX = 1000      # see quyet-dinh.md
CACHE_CHARS = 40_000_000  # two datasets of the largest size
CACHE_SECONDS = 600     # see quyet-dinh.md


class SqlRefused(Exception):
    """The message is written for the AI."""


# --- Names and rows -------------------------------------------------------------------------

def clean_name(name):
    name = re.sub(r"[^A-Za-z0-9_]+", "_", str(name)).strip("_") or "col"
    return ("c_" + name if name[0].isdigit() else name)[:NAME_MAX]


def _unique(name, taken):
    pick, number = name, 2
    while pick.lower() in taken:
        pick, number = "%s_%d" % (name, number), number + 1
    taken.add(pick.lower())
    return pick


def _name_fields(names, taken):
    """{key: name} for the source's own fields, `names` being {key: clean name} in the order met. The first field
    of a name keeps it plain, as saved statements expect; the others get a number no other field uses."""
    out = {}
    for key, name in names.items():
        if name.lower() not in taken:
            taken.add(name.lower())
            out[key] = name
    for key, name in names.items():
        if key not in out:
            out[key] = _unique(name, taken)
    return out


def sheet_header(rows):
    """The header cells when the first row is proven to be one, else None. The rule is imposed."""
    rows = [row for row in rows if isinstance(row, list)]
    if len(rows) < 2:
        return None
    head, width = rows[0], max(map(len, rows))
    if len(head) < 2 or len(head) < 0.6 * width:
        return None
    if not all(isinstance(cell, str) and cell.strip() and len(cell) <= 60 for cell in head):
        return None
    if len({cell.strip() for cell in head}) < len(head):
        return None
    for at in range(width):
        cells = [row[at] for row in rows[1:] if at < len(row) and not reader.is_blank(row[at])]
        numbers = sum(isinstance(cell, (int, float)) and not isinstance(cell, bool) for cell in cells)
        if cells and numbers >= 0.6 * len(cells):
            return head
    return None


def is_sheet(records):
    return sum(isinstance(record, list) for record in records) * 2 > len(records)


def _cell(value):
    """What a column holds. Blank text of a record stays blank text: saved statements ask for `= ''`."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value if -2 ** 63 <= value < 2 ** 63 else str(value)  # too big: kept exact as text
    if isinstance(value, (dict, list)):
        return reader.dump(value) if value else None
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode()
    return value


def _flatten(record, path=()):
    """(path, value) of every leaf: up to three nested objects, deeper ones stay whole."""
    for key, value in record.items():
        if isinstance(value, dict) and value and len(path) < 3:
            yield from _flatten(value, path + (key,))
        else:
            yield path + (key,), value


class _Table:
    """Column layout of one table. Paths are tuples; ("n", path) marks a count column."""

    def __init__(self, name, first, items, blanks=()):
        self.name, self.first, self.rows = name, first, 0
        order, lists = {}, {}
        for item in items:
            for path, value in _flatten(item) if isinstance(item, dict) else [(("value",), item)]:
                order[path] = True
                if isinstance(value, list):
                    lists[path] = True
        for path in blanks:
            order.setdefault(tuple(path), True)
        # `blanks` knows the order of the source even where a blank field was dropped from the first records.
        met = dict.fromkeys([*map(tuple, blanks), *order])
        taken = {first, "_extra"}
        self.fields = [path[0] for path in met if len(path) == 1]
        names = _name_fields({(key,): clean_name(key) for key in self.fields}, taken)
        for path in order:  # names made here give way to the fields above
            if len(path) > 1:
                names[path] = _unique(clean_name("_".join(map(str, path))), taken)
        columns = []
        for path in order:
            columns.append((path, names[path]))
            if path in lists:
                columns.append((("n", path), None))
        for at, (path, name) in enumerate(columns):
            if name is None:
                columns[at] = path, _unique(clean_name("_".join(map(str, path[1])) + "_count"), taken)
        self._finish(columns)

    def _finish(self, columns):
        self.slots = {path: at for at, (path, _) in enumerate(columns[:COLUMNS_MAX], 1)}
        self.extra = {path for path, _ in columns[COLUMNS_MAX:]}
        self.columns = [self.first] + [name for _, name in columns[:COLUMNS_MAX]] + ["_extra"] * bool(self.extra)

    def row(self, number, leaves):
        out, extra = [None] * len(self.columns), {}
        out[0] = number
        for path, value in leaves:
            slot, cell = self.slots.get(path), _cell(value)
            if slot:
                out[slot] = cell
            elif path in self.extra and cell is not None:
                extra["_".join(map(str, path))] = value
            if isinstance(value, list):  # no list, no count: unknown is not zero
                count = self.slots.get(("n", path))
                if count:
                    out[count] = len(value)
        if extra:
            out[-1] = reader.dump(extra).encode("utf-8", "replace").decode()
        return out

    def create(self, db, rows):
        names = ", ".join('"%s"' % name for name in self.columns)
        db.execute('CREATE TABLE "%s" (%s)' % (self.name, names))
        put = 'INSERT INTO "%s" VALUES (%s)' % (self.name, ",".join("?" * len(self.columns)))
        self.rows = max(0, db.executemany(put, rows).rowcount)


class _Sheet(_Table):
    def __init__(self, rows, header):
        self.name, self.first, self.rows = "records", "_row", 0
        width = max([len(row) for row in rows if isinstance(row, list)] + [1])
        taken, header = {"_row", "_extra"}, header or []
        names = _name_fields({at: clean_name(cell) for at, cell in enumerate(header)}, taken)
        for at in range(len(header), width):
            names[at] = _unique("c%d" % (at + 1), taken)
        self._finish([((at,), names[at]) for at in range(width)])


def _leaves(item):
    return _flatten(item) if isinstance(item, dict) else [(("value",), item)]


def _sheet_leaves(row):
    """A blank cell of a sheet is NULL."""
    return [((at,), None if value == "" else value) for at, value in enumerate(row if isinstance(row, list) else [row])]


class Tables:
    """`records` and its child tables, in memory."""

    def __init__(self, records, blanks=()):
        self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.header = None
        self.db.execute("PRAGMA temp_store=MEMORY")
        self.db.execute("BEGIN")
        if records and is_sheet(records):
            self.header = sheet_header(records)
            rows = records[1:] if self.header else records
            main = _Sheet(records, self.header)
            main.create(self.db, (main.row(at, _sheet_leaves(row)) for at, row in enumerate(rows, 1)))
            self.tables = [main]
        else:
            self.tables = self._object_tables(records, blanks)
        self.db.execute("COMMIT")
        self._lock_down()

    def _object_tables(self, records, blanks):
        main = _Table("records", "_row", records, blanks)
        main.create(self.db, (main.row(at, _leaves(record)) for at, record in enumerate(records, 1)))
        sizes = {}
        for record in records:
            if isinstance(record, dict):
                for key, value in record.items():
                    objects = sum(isinstance(item, dict) for item in value) if isinstance(value, list) else 0
                    if objects:
                        sizes[key] = sizes.get(key, 0) + objects
        tables, chosen = [main], sorted(sizes, key=sizes.get, reverse=True)[:CHILDREN_MAX]
        names = _name_fields({key: ("records_" + clean_name(key))[:NAME_MAX] for key in main.fields if key in chosen}, {"records"})
        for key in chosen:
            def items(key=key):
                for at, record in enumerate(records, 1):
                    found = record.get(key) if isinstance(record, dict) else None
                    for item in found if isinstance(found, list) else ():
                        if isinstance(item, dict):
                            yield at, item
            child = _Table(names[key], "_record", (item for _, item in items()))
            child.create(self.db, (child.row(at, _leaves(item)) for at, item in items()))
            tables.append(child)
        return tables

    def _lock_down(self):
        db = self.db
        db.execute("PRAGMA query_only=ON")
        # Process-wide and never raised again by SQLite: far above what the app's own files need.
        db.execute("PRAGMA hard_heap_limit=%d" % HEAP_MAX)
        with contextlib.suppress(AttributeError):  # Python 3.10 has no setlimit; the heap limit still holds
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, VALUE_MAX)
            db.setlimit(sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, PATTERN_MAX)
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        # Linear-time stand-ins: the built-in ones can spend minutes inside a single step.
        db.create_function("replace", 3, _replace, deterministic=True)
        db.create_function("instr", 2, _instr, deterministic=True)
        db.set_authorizer(_authorize)

    def describe(self, max_chars):
        """[{table, rows, columns}], cut to fit, saying how much is missing."""
        def listing(count):
            return [{"table": table.name, "rows": table.rows, "columns": table.columns[:count],
                     **({"more_columns": len(table.columns) - count} if len(table.columns) > count else {})}
                    for table in self.tables]
        widest = max(len(table.columns) for table in self.tables)
        return listing(reader.most(lambda count: reader.dump(listing(count)), max_chars, 1, widest)[0] or 1)

    def select(self, sql, max_chars):
        """(columns, rows, more rows left?, did the statement filter?)"""
        statement, masked = check(sql)
        db = self.db
        timer = threading.Timer(SECONDS_MAX, db.interrupt)
        timer.daemon = True
        timer.start()
        cursor = None
        try:
            cursor = db.execute(statement)
            columns = [reader.cut(column[0], reader.SHORT_FIELD) for column in cursor.description or ()]  # unnamed: its whole text
            rows, used, more = [], len(reader.dump(columns)), False
            for row in cursor:
                row = [_shown(value) for value in row]
                size = len(reader.dump(row)) + 1
                if len(rows) == ROWS_MAX or (used + size > max_chars and rows):
                    more = True
                    break
                if used + size > max_chars:
                    row, more = _narrow(row, max_chars - used - 1), True
                rows.append(row)
                used += size
            if used > max_chars and not rows:
                raise SqlRefused(_WIDE % len(columns))
            return columns, rows, more, bool(_FILTER.search(masked))
        except MemoryError:
            raise SqlRefused("The query needed too much memory. Group or filter first.") from None
        except (sqlite3.Error, sqlite3.Warning) as problem:
            text = str(problem)
            if "interrupted" in text:
                raise SqlRefused("The query ran longer than %d seconds and was stopped. Simplify it: "
                                 "filter first, avoid joins without a condition." % SECONDS_MAX) from None
            if "not authorized" in text or "prohibited" in text or "readonly" in text:
                raise SqlRefused("Only reading this dataset is allowed: one SELECT over the tables below.") from None
            if "out of memory" in text:
                raise SqlRefused("The query needed too much memory. Group or filter first.") from None
            raise SqlRefused("SQL error: %s." % text) from None
        finally:
            timer.cancel()
            if cursor is not None:
                cursor.close()

    def close(self):
        self.db.close()


# --- The fence ------------------------------------------------------------------------------

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE}
_BANNED = {"load_extension", "zeroblob", "randomblob", "readfile", "writefile", "edit", "fts3_tokenizer"}


def _authorize(action, first, second, *_):
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_DENY if str(second).lower() in _BANNED else sqlite3.SQLITE_OK
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


_QUOTED = re.compile(r"""'(?:[^']|'')*(?:'|\Z)|"(?:[^"]|"")*(?:"|\Z)|`[^`]*(?:`|\Z)|\[[^\]]*(?:\]|\Z)"""
                     r"""|--[^\n]*|/\*.*?(?:\*/|\Z)""", re.S)
_BARE_DATE = re.compile(r"(?<![\w.])(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{4})(?![\w.])")
_FILTER = re.compile(r"\b(where|having|join|on|using|intersect|except)\b", re.I)


def check(sql):
    """(statement without a trailing ";", the same with quotes and comments blanked out)."""
    if not isinstance(sql, str) or not sql.strip():
        raise SqlRefused("`sql` must be one SELECT statement.")
    if len(sql) > SQL_MAX:
        raise SqlRefused("The statement is longer than %d characters." % SQL_MAX)
    masked = _QUOTED.sub(lambda m: (" " if m.group()[0] in "-/" else "\x01") * len(m.group()), sql)
    end = masked.find(";")
    if end >= 0:
        if masked[end:].strip("; \t\r\n"):
            raise SqlRefused("Send exactly one statement.")
        sql, masked = sql[:end], masked[:end]
    if not re.match(r"\s*(select|with)\b", masked, re.I):
        raise SqlRefused("Only reading is allowed: start with SELECT or WITH.")
    date = _BARE_DATE.search(masked)
    if date:
        raise SqlRefused("The date %s has no quotes, so SQL would calculate with it. Write '%s'."
                         % (date.group(), date.group()))
    return sql, masked


def _text(value):
    if isinstance(value, float):
        text = "%.15g" % value
        return text if re.search(r"[.a-z]", text) and "e" not in text else re.sub(r"^([^.e]+)(e|$)", r"\1.0\2", text)
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def _replace(text, old, new):
    if text is None or old is None or new is None:
        return None
    text, old, new = _text(text), _text(old), _text(new)
    if not old:
        return text
    if len(new) > len(old) and len(text) + text.count(old) * (len(new) - len(old)) > VALUE_MAX:
        raise ValueError("too big")
    return text.replace(old, new)


def _instr(text, part):
    return None if text is None or part is None else _text(text).find(_text(part)) + 1


_WIDE = "The result has %d columns, too many to show. Name the few you need."


def _narrow(row, room):
    """One row with its long texts cut until it fits."""
    share = room // len(row)
    while share > 0:
        cut = [reader.cut(cell, share) if isinstance(cell, str) else cell for cell in row]
        if len(reader.dump(cut)) <= room:
            return cut
        share //= 2
    raise SqlRefused(_WIDE % len(row))


def _shown(value):
    if isinstance(value, bytes):
        return "[%d bytes]" % len(value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


# --- Kept for the next question --------------------------------------------------------------

class TableCache:
    """Built tables of the last datasets. Bounded by size, and gone by itself after a while."""

    def __init__(self, clock=time.monotonic):
        self._items, self._lock, self._clock, self._timer = OrderedDict(), threading.Lock(), clock, None

    def get(self, key):
        self.sweep()
        with self._lock:
            item = self._items.get(key)
            if item:
                self._items.move_to_end(key)
                item[2] = self._clock()
            return item[0] if item else None

    def put(self, key, value, chars):
        """False: too big to keep, the caller goes on using it and lets it go."""
        if chars > CACHE_CHARS:
            return False
        with self._lock:
            self._items[key] = [value, chars, self._clock()]
            self._items.move_to_end(key)
            while sum(item[1] for item in self._items.values()) > CACHE_CHARS:
                self._items.popitem(last=False)
            if self._timer is None:
                self._start_timer()
        return True

    def sweep(self):
        with self._lock:
            for key in [key for key, item in self._items.items() if self._clock() - item[2] >= CACHE_SECONDS]:
                del self._items[key]

    def _start_timer(self):
        self._timer = threading.Timer(CACHE_SECONDS, self._tick)
        self._timer.daemon = True
        self._timer.start()

    def _tick(self):
        self.sweep()
        with self._lock:
            self._timer = None
            if self._items:
                self._start_timer()
