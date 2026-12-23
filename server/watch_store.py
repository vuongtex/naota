"""The table of watched pages. Only the watch desk reads and writes it.

Column names and meanings are a contract with data already on customers' machines, and an
older NAOTA may open the same file again: never change a meaning, never add a column it
would have to fill."""
import os
import sqlite3
import threading
import uuid

FILE_NAME = "web_watch.sqlite3"
FAR_AHEAD = 8 * 86400         # longer than the longest interval: the clock was set back

_TEXT, _INT, _REAL = "TEXT NOT NULL DEFAULT ''", "INTEGER NOT NULL DEFAULT 0", "REAL NOT NULL DEFAULT 0"
COLUMNS = {
    "id": "TEXT PRIMARY KEY", "brain": _TEXT, "title": _TEXT, "url": _TEXT, "cond": _TEXT, "value": _TEXT,
    "interval_min": "INTEGER NOT NULL DEFAULT 60", "owner_chat": _TEXT, "summarize": _INT,
    "status": "TEXT NOT NULL DEFAULT 'active'", "next_at": _REAL, "last_at": _REAL, "last_hash": _TEXT,
    "timeless_hash": _TEXT, "lines_json": "TEXT NOT NULL DEFAULT '[]'", "matched": _INT, "alert_seq": _INT,
    "failures": _INT, "fail_streak": _INT, "last_error": _TEXT, "last_alert": _TEXT, "last_alert_at": _REAL,
    "checks": _INT, "created_at": _REAL, "login_id": _TEXT}
VIEW = [name for name in COLUMNS if name != "lines_json"]


def _clean(row):
    """A row as a dict, with the holes an old or damaged file may have filled in."""
    item = dict(row)
    for name, value in item.items():
        kind = COLUMNS[name]
        if kind.startswith("TEXT"):
            item[name] = "" if value is None else str(value)
        else:
            try:
                item[name] = float(value or 0) if kind.startswith("REAL") else int(value or 0)
            except (TypeError, ValueError, OverflowError):
                item[name] = 0
    return item


class WatchStore:
    """One SQLite file shared by many threads. Opened on first use."""

    def __init__(self, folder):
        self._folder = folder
        self._lock = threading.RLock()
        self._db = None

    def path(self):
        folder = self._folder() if callable(self._folder) else self._folder
        return os.path.join(str(folder), FILE_NAME)

    def _open(self):
        if self._db is None:
            os.makedirs(os.path.dirname(self.path()), exist_ok=True)
            db = sqlite3.connect(self.path(), timeout=10, check_same_thread=False, isolation_level=None)
            try:
                db.row_factory = sqlite3.Row
                body = ", ".join(f"{name} {kind}" for name, kind in COLUMNS.items())
                db.execute(f"CREATE TABLE IF NOT EXISTS watches ({body})")
                have = {row["name"] for row in db.execute("PRAGMA table_info(watches)")}
                for name in COLUMNS.keys() - have:
                    db.execute(f"ALTER TABLE watches ADD COLUMN {name} {COLUMNS[name]}")
            except BaseException:
                db.close()
                raise
            self._db = db
        return self._db

    def close(self):
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    def _rows(self, columns, rest="", args=()):
        with self._lock:
            found = self._open().execute(f"SELECT {', '.join(columns)} FROM watches {rest}", args).fetchall()
        return [_clean(row) for row in found]

    def _change(self, work):
        """Run work(db) in one write transaction."""
        with self._lock:
            db = self._open()
            db.execute("BEGIN IMMEDIATE")
            try:
                result = work(db)
                db.execute("COMMIT")
                return result
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def list(self, brain=None):
        where, args = ("WHERE brain = ?", (brain,)) if brain is not None else ("", ())
        return self._rows(VIEW, f"{where} ORDER BY created_at DESC, rowid DESC", args)

    def get(self, watch_id, lines=False):
        rows = self._rows(list(COLUMNS) if lines else VIEW, "WHERE id = ?", (str(watch_id or ""),))
        return rows[0] if rows else None

    def due(self, now, limit):
        """Active watches whose time has come, longest waiting first."""
        return self._rows(VIEW, "WHERE status = 'active' AND (next_at <= ? OR next_at > ?) ORDER BY next_at LIMIT ?",
                          (now, now + FAR_AHEAD, limit))

    def add(self, fields, is_same):
        """Insert unless an equal watch exists: (row, True) or (that row, False)."""
        def work(db):
            twins = db.execute(f"SELECT {', '.join(VIEW)} FROM watches WHERE brain = ? AND cond = ?",
                               (fields["brain"], fields["cond"])).fetchall()
            for twin in map(_clean, twins):
                if is_same(twin):
                    return twin, False
            row = {"id": f"w_{uuid.uuid4().hex[:12]}", **fields}
            db.execute(f"INSERT INTO watches ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                       list(row.values()))
            return self.get(row["id"]), True
        return self._change(work)

    def update(self, watch_id, decide):
        """Read a row and write decide(row) back in one step. None from decide writes nothing.

        Returns the row as it is afterwards, or None when it is gone or decide declined."""
        def work(db):
            row = self.get(watch_id)
            fields = decide(row) if row else None
            if fields is None:
                return None
            if fields:
                db.execute(f"UPDATE watches SET {', '.join(f'{name} = ?' for name in fields)} WHERE id = ?",
                           [*fields.values(), row["id"]])
            return {**row, **fields}
        return self._change(work)

    def delete(self, watch_id):
        return self._change(lambda db: db.execute("DELETE FROM watches WHERE id = ?", (watch_id,)).rowcount > 0)
