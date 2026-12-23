"""The team room's part of team.sqlite3: connection, schema, process liveness.

The team manager owns the file. This module only makes sure the four tables written
by this room exist with every column, and never creates the file on a read.
"""

import itertools
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

BUSY_WAIT_S = 20

TABLES = {
    "team_turns": """turn_id TEXT PRIMARY KEY, team_id TEXT NOT NULL, agent_key TEXT NOT NULL, role TEXT NOT NULL,
        task_id TEXT, step_id TEXT, engine TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'reserved', engine_at REAL, tokens_in INTEGER, tokens_out INTEGER, cost_usd REAL,
        created_at REAL NOT NULL, settled_at REAL, committed_at REAL, authority_id INTEGER""",
    "agent_busy": "agent_key TEXT PRIMARY KEY, team_id TEXT NOT NULL, turn_id TEXT NOT NULL, lease_until REAL NOT NULL",
    "team_replies": """team_id TEXT NOT NULL, message_id INTEGER NOT NULL, agent_key TEXT NOT NULL,
        seq INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'queued', reason TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '', attempt INTEGER NOT NULL DEFAULT 1, turn_id TEXT, result_msg_id INTEGER,
        engine TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL,
        PRIMARY KEY (team_id, message_id, agent_key)""",
    "team_steps": """step_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, team_id TEXT NOT NULL, seq INTEGER NOT NULL,
        kind TEXT NOT NULL, agent_key TEXT NOT NULL, job_revision INTEGER NOT NULL, brief TEXT NOT NULL DEFAULT '',
        input_refs_json TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'queued', parent_step TEXT,
        result_msg_id INTEGER, applied INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '',
        part TEXT NOT NULL DEFAULT '', after_json TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL,
        UNIQUE (task_id, seq)""",
}
# Columns the first released stores lack.
ADDED = {
    "team_turns": (("committed_at", "REAL"), ("authority_id", "INTEGER")),
    "team_steps": (("part", "TEXT NOT NULL DEFAULT ''"), ("after_json", "TEXT")),
}
INDEXES = """
CREATE INDEX IF NOT EXISTS team_turns_team ON team_turns(team_id, created_at);
CREATE INDEX IF NOT EXISTS team_turns_task ON team_turns(task_id);
CREATE INDEX IF NOT EXISTS team_turns_created ON team_turns(created_at, turn_id);
CREATE INDEX IF NOT EXISTS team_turns_settled ON team_turns(settled_at);
CREATE INDEX IF NOT EXISTS team_turns_status ON team_turns(status);
CREATE INDEX IF NOT EXISTS team_replies_open ON team_replies(status);
CREATE INDEX IF NOT EXISTS team_steps_team ON team_steps(team_id, created_at);
"""


def ensure_schema(con):
    for name, columns in TABLES.items():
        con.execute(f"CREATE TABLE IF NOT EXISTS {name} ({columns})")
    for name, columns in ADDED.items():
        have = {row[1] for row in con.execute(f"PRAGMA table_info({name})")}
        for column, kind in columns:
            if column not in have:
                try:
                    con.execute(f"ALTER TABLE {name} ADD COLUMN {column} {kind}")
                except sqlite3.OperationalError as exc:  # another process added it first
                    if "duplicate column" not in str(exc):
                        raise
    for statement in INDEXES.strip().split(";\n"):
        con.execute(statement)


class TeamDb:
    """Short-lived connections, so any thread can use it and Windows can move the file."""

    def __init__(self, path):
        self._path = path if callable(path) else (lambda: path)
        self._ready = None
        self._gate = threading.Lock()

    @property
    def path(self):
        return Path(self._path())

    def exists(self):
        return self.path.exists()

    def _open(self):
        path = self.path
        con = sqlite3.connect(str(path), timeout=BUSY_WAIT_S, isolation_level=None)
        con.row_factory = sqlite3.Row
        try:
            with self._gate:
                info = os.stat(path)
                mark = (str(path), info.st_ino, info.st_dev)
                # An empty file is a fresh or restored store: check it again.
                if self._ready != mark or info.st_size == 0:
                    ensure_schema(con)
                    self._ready = mark
        except BaseException:
            con.close()
            raise
        return con

    def rows(self, sql, args=()):
        if not self.exists():
            return []
        con = self._open()
        try:
            return [dict(row) for row in con.execute(sql, tuple(args))]
        finally:
            con.close()

    def row(self, sql, args=()):
        found = self.rows(sql, args)
        return found[0] if found else None

    @contextmanager
    def write(self):
        """One all-or-nothing change; the write lock is taken before the first read."""
        con = self._open()
        try:
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            con.execute("COMMIT")
        finally:
            con.close()

    def change(self, sql, args=()):
        with self.write() as con:
            return con.execute(sql, tuple(args)).rowcount


def marks(values):
    return ",".join("?" * len(values))


def _lock_file(handle):
    """Take an exclusive lock that the system drops when the process dies."""
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


class Process:
    """Names this run of the server, and tells whether another run is still alive.

    Turn ids start with the run's name, so every row on disk says which run made it.
    """

    def __init__(self, folder):
        self._folder = folder  # called late: the data folder may not exist yet
        self.token = secrets.token_hex(4)
        self._count = itertools.count(1)
        self._handle = None
        self._gate = threading.Lock()

    def announce(self):
        with self._gate:
            if self._handle is None:
                folder = Path(self._folder()) / "team-alive"
                folder.mkdir(parents=True, exist_ok=True)
                handle = open(folder / f"{self.token}.lock", "a+b")
                _lock_file(handle)
                self._handle = handle

    def owner_name(self):
        self.announce()
        return f"team:{self.token}"

    def turn_id(self):
        self.announce()
        return f"tu_{self.token}{next(self._count):08x}"

    def alive(self, token):
        if token == self.token:
            return True
        path = Path(self._folder()) / "team-alive" / f"{token}.lock"
        if not path.is_file():
            return False
        try:
            with open(path, "a+b") as handle:
                _lock_file(handle)
        except OSError:
            return True
        try:
            path.unlink()
        except OSError:
            pass
        return False

    def turn_alive(self, turn_id):
        text = str(turn_id or "")
        return text.startswith("tu_") and len(text) == 19 and self.alive(text[3:11])

    def owner_alive(self, name):
        prefix, _, token = str(name or "").partition(":")
        return prefix == "team" and token.isalnum() and self.alive(token)

    def close(self):
        with self._gate:
            if self._handle:
                self._handle.close()
                self._handle = None
