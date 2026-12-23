"""The one-day memory for full results: encrypted, bounded, separate per brain."""
import base64
import contextlib
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import zlib
from collections import namedtuple

from brain_path import canonical_brain

FILE_NAME = "tool_results.sqlite3"
TEXT_MAX = 24_000_000   # imposed: longest text kept
LAYOUT = 7301           # user_version of this layout; any other file is thrown away
PAGE = 4096             # SQLite's own page size
ROOTS = 4               # first page, the table, its key, the index by age: there even when empty

Kept = namedtuple("Kept", "text tool conn_id kind saved_at expires_at")


def new_ref():
    return "tr_" + secrets.token_hex(12)


def valid_ref(ref):
    return isinstance(ref, str) and re.fullmatch(r"tr_[0-9a-f]{24}", ref) is not None


class ResultStore:
    """`encrypt` and `decrypt` take and return str. `limits()` gives (hours kept, megabytes)."""

    def __init__(self, data_dir, encrypt, decrypt, can_encrypt, limits=lambda: (24, 256), clock=time.time):
        self.path = os.path.join(os.fspath(data_dir), FILE_NAME)
        self._encrypt, self._decrypt, self._can_encrypt = encrypt, decrypt, can_encrypt
        self._limits, self._clock = limits, clock
        self._lock = threading.RLock()

    def available(self):
        try:
            return bool(self._can_encrypt())
        except Exception:
            return False

    def hours(self):
        """K-12."""
        return self._limits()[0]

    def now(self):
        return self._clock()

    def put(self, text, brain, tool="", conn_id="", kind="", ref=""):
        """K-10. The reference, or "" when the text could not be kept safely."""
        if not isinstance(text, str) or len(text) > TEXT_MAX or not self.available():
            return ""
        ref = ref or new_ref()
        try:
            head = json.dumps([str(tool), str(conn_id), str(kind)])
            packed = zlib.compress((head + "\n" + text).encode("utf-8", "surrogatepass"))
            plain = base64.b64encode(packed).decode("ascii")
            sealed = self._encrypt(plain)
            hours, megabytes = self._limits()
            # Four bytes of every overflow page point to the next; a part page, the row's own page, its index.
            size = (len(sealed) // (PAGE - 4) + 3) * PAGE
            room = _room(megabytes)
            if not isinstance(sealed, str) or plain in sealed or size > room:
                return ""
            now = self._clock()
            with self._open() as db:
                db.execute("DELETE FROM results WHERE expires <= ?", (now,))
                self._trim(db, room - size)
                db.execute("INSERT INTO results(ref, vault, saved, expires, size, body) VALUES (?,?,?,?,?,?)",
                           (ref, _vault(brain), now, now + hours * 3600, size, sealed))
            return ref
        except Exception:  # full disk, no key after all, locked file: the caller sends the original
            return ""

    def get(self, ref, brain):
        """K-11. Kept, or None: wrong, expired, foreign and unreadable all look the same."""
        if not valid_ref(ref) or not os.path.exists(self.path):
            return None
        try:
            with self._open() as db:
                row = db.execute("SELECT body, saved, expires FROM results WHERE ref=? AND vault=? AND expires>?",
                                 (ref, _vault(brain), self._clock())).fetchone()
            if not row:
                return None
            packed = zlib.decompress(base64.b64decode(self._decrypt(row[0])))
            head, _, text = packed.decode("utf-8", "surrogatepass").partition("\n")
            return Kept(text, *json.loads(head), row[1], row[2])
        except Exception:
            return None

    def drop(self, ref):
        self._quietly("DELETE FROM results WHERE ref=?", (ref,))

    def sweep(self):
        """Called when the server starts: expired results, and a file of an older layout, go."""
        self._quietly("DELETE FROM results WHERE expires <= ?", (self._clock(),))

    def _quietly(self, sql, values):
        if os.path.exists(self.path):
            with contextlib.suppress(Exception), self._open() as db:
                db.execute(sql, values)
                self._trim(db, _room(self._limits()[1]))

    @staticmethod
    def _trim(db, room):
        over = db.execute("SELECT coalesce(sum(size), 0) FROM results").fetchone()[0] - room
        if over <= 0:
            return
        gone = []
        for ref, size in db.execute("SELECT ref, size FROM results ORDER BY saved, rowid"):
            gone.append((ref,))
            over -= size
            if over <= 0:
                break
        db.executemany("DELETE FROM results WHERE ref=?", gone)

    @contextlib.contextmanager
    def _open(self):
        with self._lock:
            db = self._connect()
            try:
                with db:
                    yield db
            finally:
                db.close()

    def _connect(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        for attempt in (1, 2):
            if not os.path.exists(self.path):
                os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
            db = sqlite3.connect(self.path)
            try:
                if os.name != "nt":
                    os.chmod(self.path, 0o600)
                layout = db.execute("PRAGMA user_version").fetchone()[0]
                tables = db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
                if layout == LAYOUT:
                    return db
                if not tables:
                    db.execute("PRAGMA auto_vacuum=FULL")  # the file shrinks when rows go
                    db.executescript(
                        "CREATE TABLE results(ref TEXT PRIMARY KEY, vault TEXT, saved REAL, expires REAL,"
                        " size INTEGER, body TEXT);"
                        "CREATE INDEX by_age ON results(saved, size, ref);"
                        "PRAGMA user_version=%d;" % LAYOUT)
                    return db
                db.close()
            except sqlite3.OperationalError:  # locked or full: not a reason to throw the file away
                db.close()
                raise
            except sqlite3.DatabaseError:     # not a database, or damaged
                db.close()
            if attempt == 1:
                for tail in ("", "-wal", "-shm", "-journal"):
                    with contextlib.suppress(FileNotFoundError):
                        os.remove(self.path + tail)
        raise sqlite3.OperationalError("cannot rebuild the result store")


def _room(megabytes):
    """Bytes for rows in a file of that size: auto_vacuum keeps five bytes about every page in map pages."""
    pages = megabytes * 1024 * 1024 // PAGE
    return (pages - pages * 5 // PAGE - 1 - ROOTS) * PAGE


def _vault(brain):
    return hashlib.sha256(canonical_brain(brain).encode("utf-8", "surrogatepass")).hexdigest()
