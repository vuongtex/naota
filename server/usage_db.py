"""The usage index: one SQLite file that outlives the logs it was read from."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

LEDGER_NAME = "usage-events.jsonl"
PROJECTION_PREFIX = "__improvement_usage_v1__:"
MARK_EVENTS = "__events_migrate_v2__"
MARK_SCHEMA = "__schema_v6_improvement_projection__"
MARK_RUNS = "__execution_events_v3__:"

LOCK_WAIT = 30.0  # seconds; see "Con số" in quyet-dinh.md

# The first seven tables are on customers' machines already: columns may be added, never changed.
_TABLES = {
    "files_seen": "path TEXT PRIMARY KEY, size INTEGER, mtime REAL, offset INTEGER DEFAULT 0",
    "file_daily": "path TEXT, day TEXT, provider TEXT, source TEXT, activity TEXT, model TEXT, project TEXT, "
                  "input INTEGER, output INTEGER, cache_read INTEGER, cache_create INTEGER, turns INTEGER DEFAULT 0",
    "file_hourly": "path TEXT, hour TEXT, provider TEXT, tokens INTEGER, turns INTEGER",
    "usage_cli_requests": "request_key TEXT PRIMARY KEY, session_id TEXT, payload TEXT, path TEXT",
    "usage_observations": "event_key TEXT PRIMARY KEY, team_id TEXT, task_id TEXT, payload TEXT, "
                          "experiment_id TEXT, trial_id TEXT, cli_session_id TEXT, operation_id TEXT",
    "usage_daily_events": "event_key TEXT PRIMARY KEY, payload TEXT",
    "usage_projection_gaps": "path TEXT, day TEXT, project TEXT, reason TEXT",
    "usage_meta": "name TEXT PRIMARY KEY, value TEXT",
    "usage_rescan": "path TEXT PRIMARY KEY",
    "usage_chat_sessions": "session_id TEXT PRIMARY KEY",
    # What each file says about each model call; only filled when calls are counted once.
    "claude_calls": "request_key TEXT, path TEXT, ts REAL, day TEXT, hour TEXT, source TEXT, activity TEXT, "
                    "model TEXT, project TEXT, input INTEGER, output INTEGER, cache_read INTEGER, "
                    "cache_create INTEGER, PRIMARY KEY (request_key, path)",
}
REQUEST_DAY = "CASE WHEN json_valid(payload) THEN json_extract(payload, '$.day') END"
_INDEXES = {
    "usage_ix_daily_path": "file_daily(path, day)",
    "usage_ix_daily_day": "file_daily(day)",
    "usage_ix_hourly_path": "file_hourly(path, hour)",
    "usage_ix_hourly_hour": "file_hourly(hour)",
    "usage_ix_requests_session": "usage_cli_requests(session_id)",
    "usage_ix_requests_path": "usage_cli_requests(path)",
    "usage_ix_requests_day": f"usage_cli_requests({REQUEST_DAY})",
    "usage_ix_runs_team": "usage_observations(team_id)",
    "usage_ix_runs_experiment": "usage_observations(experiment_id)",
    "usage_ix_runs_session": "usage_observations(cli_session_id)",
    "usage_ix_calls_path": "claude_calls(path)",
}


def _columns(ddl: str) -> dict[str, str]:
    parts = (part.strip() for part in ddl.split(", PRIMARY KEY (")[0].split(","))
    return {part.split(" ", 1)[0]: part for part in parts}


class UsageStore:
    def __init__(self, state_dir: Path):
        self.path = Path(state_dir) / "usage_index.db"
        self._probe: sqlite3.Connection | None = None
        self._probe_file: tuple | None = None
        self._probe_serial = 0
        self._lock = threading.Lock()

    # ---- opening ----

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.path), timeout=LOCK_WAIT, isolation_level=None, check_same_thread=False)
        try:
            self._prepare(conn)
        except BaseException:
            conn.close()
            raise
        return conn

    @contextmanager
    def reading(self):
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    @staticmethod
    @contextmanager
    def writing(conn: sqlite3.Connection):
        """One short transaction, taken before anything is read so two processes never both add."""
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")

    def _prepare(self, conn: sqlite3.Connection) -> None:
        # Changing the journal mode ignores the busy timeout, so two first openings need this loop.
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                ready = conn.execute("SELECT count(*) FROM sqlite_master WHERE name IN (?, ?)",
                                     ("claude_calls", list(_INDEXES)[-1])).fetchone()[0] == 2
                if not ready:
                    self._use_parallel_journal(conn)
                    with self.writing(conn):
                        self._create(conn)
                conn.execute("PRAGMA synchronous=NORMAL")
                return
            except sqlite3.OperationalError as error:
                if not any(word in str(error) for word in ("locked", "busy")) or time.monotonic() > deadline:
                    raise
                time.sleep(0.02)

    @staticmethod
    def _use_parallel_journal(conn: sqlite3.Connection) -> None:
        """Readers and a writer side by side; a network drive that cannot do it keeps the plain journal."""
        try:
            conn.execute("PRAGMA journal_mode=WAL").fetchone()
            conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except sqlite3.OperationalError as error:
            if any(word in str(error) for word in ("locked", "busy")):
                raise
            conn.execute("PRAGMA journal_mode=DELETE").fetchone()

    @staticmethod
    def _create(conn: sqlite3.Connection) -> None:
        for table, ddl in _TABLES.items():
            conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({ddl})")
            present = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, column in _columns(ddl).items():
                if name not in present:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
        for name, target in _INDEXES.items():
            conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {target}")

    # ---- has anything changed ----

    def version(self) -> tuple:
        """Changes after any commit by anyone, this process or another."""
        with self._lock:
            try:
                stat = self.path.stat()
                file = (stat.st_dev, stat.st_ino)
            except OSError:
                file = None
            if self._probe is None or file != self._probe_file:
                if self._probe is not None:
                    self._probe.close()
                self._probe = self.connect()
                stat = self.path.stat()
                self._probe_file = (stat.st_dev, stat.st_ino)
                self._probe_serial += 1
            return self._probe_serial, self._probe.execute("PRAGMA data_version").fetchone()[0]

    def close(self) -> None:
        with self._lock:
            if self._probe is not None:
                self._probe.close()
            self._probe = None


# ---- small helpers used inside a transaction ----

def get_meta(conn, name: str, default=None):
    row = conn.execute("SELECT value FROM usage_meta WHERE name=?", (name,)).fetchone()
    return json.loads(row[0]) if row else default


def set_meta(conn, name: str, value) -> None:
    conn.execute("INSERT OR REPLACE INTO usage_meta(name, value) VALUES (?, ?)", (name, json.dumps(value)))


def seen(conn, path: str) -> tuple | None:
    """(size, mtime, offset) of a file or mark, None when never recorded."""
    row = conn.execute("SELECT size, mtime, offset FROM files_seen WHERE path=?", (path,)).fetchone()
    return (row[0] or 0, row[1] or 0, row[2] or 0) if row else None


def mark_seen(conn, path: str, size: int = 0, mtime: float = 0, offset: int = 0) -> None:
    conn.execute("INSERT OR REPLACE INTO files_seen(path, size, mtime, offset) VALUES (?, ?, ?, ?)",
                 (path, size, mtime, offset))


DAILY_KEY = ("day", "provider", "source", "activity", "model", "project")
DAILY_SUMS = ("input", "output", "cache_read", "cache_create", "turns")
HOURLY_KEY = ("hour", "provider")
HOURLY_SUMS = ("tokens", "turns")


def _merge(conn, table: str, path: str, keys: tuple, sums: tuple, changes: dict) -> None:
    where = " AND ".join(f"{name} IS ?" for name in keys)
    for key, delta in changes.items():
        if not any(delta):
            continue
        row = conn.execute(f"SELECT rowid FROM {table} WHERE path=? AND {where} LIMIT 1", (path, *key)).fetchone()
        if row:
            conn.execute(f"UPDATE {table} SET " + ", ".join(f"{name}=COALESCE({name}, 0)+?" for name in sums)
                         + " WHERE rowid=?", (*delta, row[0]))
            conn.execute(f"DELETE FROM {table} WHERE rowid=? AND " + " AND ".join(f"{name}=0" for name in sums), row)
        else:
            names = ("path", *keys, *sums)
            conn.execute(f"INSERT INTO {table}({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
                         (path, *key, *delta))


def add_daily(conn, path: str, changes: dict) -> None:
    """Add (possibly negative) differences to a file's daily rows."""
    _merge(conn, "file_daily", path, DAILY_KEY, DAILY_SUMS, changes)


def add_hourly(conn, path: str, changes: dict) -> None:
    _merge(conn, "file_hourly", path, HOURLY_KEY, HOURLY_SUMS, changes)


def drop_numbers(conn, condition: str, values: tuple) -> None:
    for table in ("file_daily", "file_hourly"):
        conn.execute(f"DELETE FROM {table} WHERE {condition}", values)
