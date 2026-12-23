"""What the goal units share: borrowed connections, who is acting, refusals."""
import json
import time
from collections import namedtuple
from contextlib import contextmanager

HOST = "host"
SQL_BATCH = 999 - 3  # older SQLite stops at 999 parameters; a statement adds at most three

NOT_OWNER = "not_owner"
NOT_FOUND = "not_found"
CHANGED = "changed"
AGENT_STATE = "agent_state"
INVALID = "invalid"


class Refused(Exception):
    """A request turned down; nothing was written. `kind` groups, `code` says why."""

    def __init__(self, kind, code="", agent=None):
        super().__init__("%s: %s" % (kind, code))
        self.kind, self.code, self.agent = kind, code, agent


class Actor(namedtuple("Actor", "kind id brain")):
    __slots__ = ()

    @property
    def by(self):
        return "%s:%s" % (self.kind, self.id)


def require_owner(actor):
    if actor.kind != "owner":
        raise Refused(NOT_OWNER, "owner_only")


class Store:
    """`read` and `write` return context managers giving a connection whose rows
    are addressed by column name. `exists` says whether the file is there."""

    def __init__(self, read, write, exists):
        self._read, self._write, self.exists = read, write, exists

    @contextmanager
    def writing(self, conn=None):
        if conn is not None:
            yield conn
        else:
            with self._write() as own:
                yield own

    @contextmanager
    def reading(self, conn=None):
        if conn is not None:
            yield conn
        else:
            with self._read() as own:
                yield own

    def rows(self, sql, args=(), conn=None):
        if conn is None and not self.exists():
            return []  # asking must never create the file
        with self.reading(conn) as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def row(self, sql, args=(), conn=None):
        found = self.rows(sql, args, conn)
        return found[0] if found else None


def has_table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (name,)).fetchone() is not None


def batches(items):
    items = list(items)
    for start in range(0, len(items), SQL_BATCH):
        yield items[start:start + SQL_BATCH]


def marks(items):
    return ",".join("?" * len(items))


def open_json(text, empty=dict):
    """Stored JSON of the expected shape, or an empty one."""
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return empty()
    return value if isinstance(value, empty) else empty()


def to_json(value):
    return json.dumps(value, ensure_ascii=False)


def clock(now):
    return time.time() if now is None else float(now)
