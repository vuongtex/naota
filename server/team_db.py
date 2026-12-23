"""SQLite plumbing shared by the team stores: lazy open, upgrades, one-time backups."""
import logging
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger("naota.team")

BUSY_S = 5.0


def connect(path, timeout=BUSY_S):
    con = sqlite3.connect(str(path), timeout=timeout, isolation_level=None,
                          check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def columns(con, table):
    return {row[1] for row in con.execute(f'PRAGMA table_info("{table}")')}


def ensure_table(con, table, spec, key=""):
    """Create the table, or add the columns an older one lacks. Returns the added names."""
    have = columns(con, table)
    if not have:
        parts = [f"{name} {kind}" for name, kind in spec] + ([key] if key else [])
        con.execute(f"CREATE TABLE {table} ({', '.join(parts)})")
        return set()
    added = set()
    for name, kind in spec:
        if name not in have:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            added.add(name)
    return added


def backup_before_upgrade(path, suffix, table, column=None, new_table=None):
    """Copy the whole file once, before an upgrade changes it.

    The upgrade is due when `table` exists but lacks `column`, or when it exists and
    `new_table` does not. Returns True when a copy was made. Never raises: a store
    must open even when its safety copy cannot be written.
    """
    path = Path(path)
    target = Path(str(path) + suffix)
    part = Path(f"{target}.part-{secrets.token_hex(4)}")
    try:
        if target.exists() or not path.is_file() or path.stat().st_size == 0:
            return False
        source = connect(path)
        try:
            have = columns(source, table)
            due = bool(have) and ((column is not None and column not in have)
                                  or (new_table is not None and not columns(source, new_table)))
            if not due:
                return False
            copy = connect(part)
            try:
                source.backup(copy)  # reads through the WAL, unlike a file copy
                # One plain file: a renamed WAL database would lose its side files.
                copy.execute("PRAGMA journal_mode=DELETE")
            finally:
                copy.close()
        finally:
            source.close()
        try:
            os.link(part, target)  # atomic, and refuses to overwrite
        except FileExistsError:
            return False
        except OSError:  # a disk without hard links
            if target.exists():
                return False
            os.replace(part, target)
        return True
    except (OSError, sqlite3.Error):
        log.exception("backup before upgrade failed: %s", target)
        return False
    finally:
        for leftover in (part, Path(f"{part}-wal"), Path(f"{part}-shm"),
                         Path(f"{part}-journal")):
            try:
                leftover.unlink()
            except OSError:
                pass


class Db:
    """One store file: opened on first need, once, and used by any thread."""

    def __init__(self, path, migrate, backups=()):
        self.path = Path(path)
        self._migrate = migrate
        self._backups = backups
        self._lock = threading.RLock()
        self._con = None

    def exists(self):
        if self._con is not None:
            return True
        try:
            return self.path.stat().st_size > 0
        except OSError:
            return False

    def _open(self):
        if self._con is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            for options in self._backups:
                backup_before_upgrade(self.path, **options)
            con = connect(self.path)
            try:
                con.execute("PRAGMA journal_mode=WAL")
                con.execute("BEGIN IMMEDIATE")
                self._migrate(con)
                con.execute("COMMIT")
            except BaseException:
                con.close()
                raise
            self._con = con
        return self._con

    @contextmanager
    def write(self):
        """A write transaction. Nested use in one thread joins the outer one."""
        with self._lock:
            con = self._open()
            if con.in_transaction:
                yield con
                return
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
                con.execute("COMMIT")
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise

    def all(self, sql, args=()):
        """Rows, or nothing when the store does not exist yet; reading never creates it."""
        if not self.exists():
            return []
        with self._lock:
            return self._open().execute(sql, args).fetchall()

    def one(self, sql, args=()):
        rows = self.all(sql, args)
        return rows[0] if rows else None

    def close(self):
        with self._lock:
            if self._con is not None:
                self._con.close()
                self._con = None
