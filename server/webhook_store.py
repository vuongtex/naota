"""The event store: the only place in the webhook group that opens SQLite."""
import contextlib
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import threading
import time

from webhook_files import private
from webhook_json import BodyError, dumps, loads

DB_NAME = "webhook_events.sqlite3"
SCHEMA_VERSION = 7  # imposed
BUSY_S = 5  # imposed: about 5 seconds, then `store_busy`
FOLD_PAGES = 4000  # 16 MB; a sender should not have to fold the log
HEAD_START_S = 1  # how far the door goes before other writers; well inside BUSY_S
CAP_BYTES = 1024 ** 3  # imposed
RESERVE_BYTES = 128 * 1024 ** 2  # imposed
WARN_RATIO = 0.8  # imposed
MAX_RESULT = 20000  # what an event keeps of its answer
# One action in an error is "<id 32>: <state 16> (<detail>)" and a line break; CLIP is the longest sentence of ours, 140, and
# " Gave up after 10 attempts" behind it. Ten such lines fit, and one message of 600 beside them.
LINE, CLIP = 32 + 2 + 16 + 2 + 1 + 1, 140 + 27
MAX_ERROR = 10 * (LINE + CLIP) + 600
DEDUP_KEEP_S = 8 * 86400  # 7 days imposed, one more so a cleaning round is never early

OPEN = ("received", "queued", "running")
NEEDS_YOU = ("unknown", "waiting", "blocked")
UNFINISHED = OPEN + NEEDS_YOU
CLOSED = ("done", "silent", "cancelled", "filtered", "duplicate")
BROKEN = ("failed", "dead", "invalid")
# What the owner reads for one delivery. "dead" was written by the version before this one.
DELIVERY_STATES = {"pending": "pending", "retry": "retry_wait", "running": "running", "completed": "succeeded", "silent": "succeeded",
                   "accepted": "waiting_result", "waiting": "waiting_approval", "approval": "waiting_approval", "blocked": "blocked",
                   "unknown": "unknown", "failed": "dead", "dead": "dead", "cancelled": "cancelled"}
KEPT_SQL = "status NOT IN ('filtered','invalid','duplicate')"  # what came through the door and was not turned away
RAN_SQL = KEPT_SQL + " AND status NOT IN ('received','queued','cancelled')"

T, I, R = "TEXT NOT NULL DEFAULT ''", "INTEGER NOT NULL DEFAULT 0", "REAL NOT NULL DEFAULT 0"
_OBJ, _LIST, _ONE = "TEXT NOT NULL DEFAULT '{}'", "TEXT NOT NULL DEFAULT '[]'", "INTEGER NOT NULL DEFAULT 1"
_KEY, _AUTO = "TEXT PRIMARY KEY NOT NULL", "INTEGER PRIMARY KEY AUTOINCREMENT"
_PENDING = "TEXT NOT NULL DEFAULT 'pending'"


def _same(kind, names):
    return [(n, kind) for n in names.split()]


# Names, types and defaults are what customers' machines already hold.
TABLES = {
    "meta": ([("k", _KEY), ("v", T)], ""),
    "hooks": ([("id", _KEY), *_same(T, "brain name token_hash"), ("enabled", _ONE), ("paused", I), ("revision", _ONE),
               ("config", _OBJ), ("created_at", R), ("updated_at", R), ("runs", I), ("last_at", R), ("last_status", T),
               ("legacy", I)], ""),
    "hook_revisions": ([("hook_id", T), ("revision", I), ("config", T), ("at", R), ("by", T)], "hook_id, revision"),
    "events": ([("id", _KEY), *_same(T, "hook_id brain"), ("received_at", R), ("content_type", T),
                ("body", "BLOB NOT NULL DEFAULT x''"), *_same(T, "body_sha idem_key"), ("hook_snapshot", _OBJ),
                ("source", "TEXT NOT NULL DEFAULT 'http'"), ("status", T), ("tries", I), ("next_at", R),
                ("lease_owner", T), ("lease_until", R), ("fence", I), *_same(R, "dispatched_at finished_at notified_at"),
                ("notify_tries", I), *_same(T, "result error"), ("trace", _OBJ), ("fields", _OBJ), ("biz_key", T),
                ("biz_ttl", R), ("hook_rev", I), ("headers", _OBJ), ("verified_at", R),
                *_same(T, "key_version correlation provider_id"), ("generation", _ONE), ("size", I), ("reasons", _LIST)], ""),
    "dedup": ([*_same(T, "hook_id idem_key event_id"), ("created_at", R)], "hook_id, idem_key"),
    "receipts": ([("id", _AUTO), *_same(T, "hook_id event_id"), ("at", R), *_same(T, "result idem source")], ""),
    "attempts": ([("event_id", T), ("n", I), ("fence", I), ("worker", T), ("started_at", R), ("ended_at", R),
                  *_same(T, "outcome error late_result")], ""),
    "biz_keys": ([*_same(T, "brain scope bkey event_id hook_id"), ("created_at", R), ("expires_at", R)], "brain, scope, bkey"),
    "deliveries": ([*_same(T, "event_id action_id"), ("generation", _ONE), *_same(T, "kind delivery_id"),
                    ("status", _PENDING), ("tries", I), *_same(R, "next_at dispatched_at finished_at"), ("detail", T),
                    ("receipt", _OBJ), ("result", T), ("approved_at", R), ("safe", I), ("deadline", R), ("depends", _LIST)],
                   "event_id, action_id, generation"),
    "delivery_attempts": ([*_same(T, "event_id action_id"), ("generation", I), ("n", I), ("worker", T), ("fence", I),
                           ("started_at", R), ("ended_at", R), ("request_sha", T), ("http_status", I),
                           *_same(T, "outcome detail"), ("maybe_acted", I)], ""),
    "notifications": ([("id", _AUTO), ("dkey", "TEXT NOT NULL DEFAULT '' UNIQUE"),
                       *_same(T, "hook_id event_id kind chat_id brain text web"), ("viec", _OBJ), ("status", _PENDING),
                       ("tries", I), *_same(R, "next_at created_at sent_at"), ("error", T)], ""),
    "audit": ([("id", _AUTO), ("at", R), *_same(T, "action hook_id event_id detail")], ""),
    "ai_runs": ([*_same(T, "hook_id event_id"), ("at", R)], ""),
    "breakers": ([*_same(T, "hook_id action_id"), ("fails", I), ("open_until", R), ("opens", I), ("updated_at", R)],
                 "hook_id, action_id"),
}
INDEXES = {
    "events_hook_status": "events(hook_id, status, size)", "events_hook_time": "events(hook_id, received_at)",
    "events_time": "events(received_at)",
    "events_finished": "events(finished_at, status, hook_id, received_at)",
    "events_kept": "events(hook_id, received_at) WHERE " + KEPT_SQL,
    "events_due": "events(status, next_at, hook_id, received_at)",
    "events_correlation": "events(correlation) WHERE correlation<>''",
    "events_idem": "events(idem_key) WHERE idem_key<>''", "events_provider": "events(provider_id) WHERE provider_id<>''",
    "dedup_event": "dedup(event_id)", "dedup_time": "dedup(created_at)",
    "receipts_rate": "receipts(hook_id, result, at)", "receipts_event": "receipts(event_id)", "receipts_time": "receipts(at)",
    "attempts_event": "attempts(event_id, fence)", "biz_event": "biz_keys(event_id)",
    "tries_event": "delivery_attempts(event_id, action_id, generation, n)",
    "notices_due": "notifications(status, next_at)", "notices_event": "notifications(event_id)",
    "ai_time": "ai_runs(at)", "audit_time": "audit(at)",
}


class _Turns:
    """The lock around writing, taken in turn. The door is served as if it had come HEAD_START_S earlier: senders go first,
    and yet nobody waits forever."""

    def __init__(self):
        self._change, self._held, self._waiting, self._count = threading.Condition(), False, [], 0

    def acquire(self, timeout, first=False):
        until = time.monotonic() + timeout
        with self._change:
            self._count += 1
            me = until - timeout - (HEAD_START_S if first else 0), self._count
            self._waiting.append(me)
            try:
                while self._held or min(self._waiting) != me:
                    left = until - time.monotonic()
                    if left <= 0:
                        return False
                    self._change.wait(left)
                self._held = True
                return True
            finally:
                self._waiting.remove(me)
                if not self._held:  # gave up: somebody else may be next now
                    self._change.notify_all()

    def release(self):
        with self._change:
            self._held = False
            self._change.notify_all()


class _Order:
    """One sender's event on its way into the store."""

    def __init__(self, hook_id, what):
        self.hook_id, self.what, self.done, self.error, self.ready = hook_id, what, None, None, threading.Event()


class StoreError(Exception):
    """`code` is store_unavailable, store_busy or store_full."""

    def __init__(self, code, text=""):
        super().__init__(text or code)
        self.code = code


class _FoldFirst(Exception):
    """There seems to be no room, but part of what counts may only be the write-ahead log."""


class ConfigError(Exception):
    """A webhook's saved settings cannot be read."""


def marks(values):
    return ",".join("?" * len(values))


def read_config(text):
    try:
        config = loads(text or "{}")
    except BodyError:
        raise ConfigError("saved settings are not readable") from None
    if not isinstance(config, dict):
        raise ConfigError("saved settings are not readable")
    return config


def hook_from(row):
    """A hook as a dict; `cfg` is its parsed settings or None when unreadable."""
    hook = dict(row)
    try:
        hook["cfg"] = read_config(hook["config"])
    except ConfigError:
        hook["cfg"] = None
    return hook


def is_pruned(body, body_sha):
    return not body and bool(body_sha) and body_sha != hashlib.sha256(b"").hexdigest()


def _translate(error):
    text = str(error).lower()
    code = "store_busy" if "locked" in text or "busy" in text else "store_full" if "full" in text else "store_unavailable"
    return StoreError(code, type(error).__name__ + ": " + str(error))


class Store:
    def __init__(self, folder, clock, disk_free=None, cap=CAP_BYTES, reserve=RESERVE_BYTES):
        self.folder, self.clock, self.cap, self.reserve = folder, clock, cap, reserve
        self.path = os.path.join(folder, DB_NAME)
        self._disk_free = disk_free or (lambda: shutil.disk_usage(folder).free)
        self._write = _Turns()
        self._orders, self._led, self._orders_lock = [], False, threading.Lock()
        self._unfolded = False
        self._local = threading.local()
        self._connections = []
        self._closed = False
        self.busy_count = 0
        self.busy_s = BUSY_S

    # ---- opening ----

    def _connect(self):
        con = sqlite3.connect(self.path, timeout=self.busy_s, isolation_level=None, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA synchronous=FULL")
        con.execute("PRAGMA fullfsync=1")  # macOS: a plain fsync may stay in the drive's cache
        con.execute(f"PRAGMA wal_autocheckpoint={FOLD_PAGES}")  # `keep_folded` does it earlier, while nobody waits for it
        return con

    @property
    def _con(self):
        con = getattr(self._local, "con", None)
        if con is None:
            if self._closed:
                raise StoreError("store_unavailable", "the store is closed")
            con = self._local.con = self._connect()
            self._connections.append(con)
        return con

    def open(self):
        """Create or upgrade in place. Nothing is ever dropped before its rows are copied."""
        os.makedirs(self.folder, exist_ok=True)
        if not os.path.exists(self.path):
            os.close(os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600))
        try:
            self._con.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error as error:
            raise _translate(error) from None
        with self.tx() as con:
            for name, (columns, key) in TABLES.items():
                body = ", ".join(f'"{c}" {kind}' for c, kind in columns) + (f", PRIMARY KEY ({key})" if key else "")
                con.execute(f"CREATE TABLE IF NOT EXISTS {name} ({body})")
                have = self.columns(con, name)
                for column, kind in columns:
                    if column not in have:
                        con.execute(f'ALTER TABLE {name} ADD COLUMN "{column}" {kind}')
                        if (name, column) == ("events", "size"):
                            con.execute("UPDATE events SET size=length(body)")
            self._upgrade(con)
            for name, target in INDEXES.items():
                con.execute(f"CREATE INDEX IF NOT EXISTS wh_{name} ON {target}")
        for tail in ("", "-wal", "-shm"):
            private(self.path + tail)

    @staticmethod
    def columns(con, table):
        return [row[1] for row in con.execute(f"PRAGMA table_info({table})")]

    def _upgrade(self, con):
        if self.columns(con, "branches"):
            old, new = self.columns(con, "branches"), self.columns(con, "deliveries")
            shared = ", ".join(c for c in old if c in new and c != "generation")
            con.execute(f"INSERT OR IGNORE INTO deliveries ({shared}, generation) SELECT {shared}, 1 FROM branches")
            con.execute("DROP TABLE branches")
        if not get_meta(con, "dedup_kinds"):
            known = " OR ".join(f"idem_key LIKE '{p}:%'" for p in ("stripe", "github", "shopify", "systeme#_io"))
            known = known.replace("'systeme#_io:%'", "'systeme#_io:%' ESCAPE '#'")
            con.execute("UPDATE OR IGNORE dedup SET idem_key=CASE WHEN " + known + " THEN 'p:' ELSE 'h:' END || idem_key "
                        "WHERE idem_key NOT LIKE 'h:%' AND idem_key NOT LIKE 'p:%'")
            set_meta(con, "dedup_kinds", "1")
        try:
            version = int(get_meta(con, "schema_version") or 0)
        except ValueError:
            version = 0
        if version < SCHEMA_VERSION:
            set_meta(con, "schema_version", str(SCHEMA_VERSION))

    def close(self):
        """Only once no other thread uses this store any more."""
        self._closed = True
        for con in self._connections:
            with contextlib.suppress(sqlite3.Error):
                con.close()
        self._connections.clear()

    # ---- the one door to SQLite ----

    @contextlib.contextmanager
    def tx(self, first=False):
        """A write that is on disk when the block ends, or did not happen at all. `first`: a sender is waiting for it."""
        if not self._write.acquire(self.busy_s, first):
            self.busy_count += 1
            raise StoreError("store_busy")
        try:
            con = self._con
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
                con.execute("COMMIT")
                self._unfolded = True
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
        except sqlite3.Error as error:
            failure = _translate(error)
            self.busy_count += failure.code == "store_busy"
            raise failure from None
        finally:
            self._write.release()

    @contextlib.contextmanager
    def reading(self):
        """A connection to read from, for code that also runs inside `tx()`. Never waits for a writer."""
        try:
            yield self._con
        except sqlite3.Error as error:
            raise _translate(error) from None

    def rows(self, sql, args=()):
        with self.reading() as con:
            return con.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        found = self.rows(sql, args)
        return found[0] if found else None

    def meta(self, key):
        row = self.one("SELECT v FROM meta WHERE k=?", (key,))
        return row["v"] if row else ""

    def hook(self, hook_id):
        row = self.one("SELECT * FROM hooks WHERE id=?", (hook_id,))
        return hook_from(row) if row else None

    def hooks(self):
        return [hook_from(r) for r in self.rows("SELECT * FROM hooks ORDER BY created_at, id")]

    # ---- room ----

    def space(self, con=None):
        con = con or self._con
        size, pages, free = (con.execute(f"PRAGMA {p}").fetchone()[0] for p in ("page_size", "page_count", "freelist_count"))
        try:
            wal = os.path.getsize(self.path + "-wal")
        except OSError:
            wal = 0
        used, disk = (pages - free) * size + wal, self._disk_free()
        full = used >= self.cap or disk + free * size <= self.reserve
        return {"used": used, "cap": self.cap, "disk_free": disk, "reserve": self.reserve, "db_bytes": pages * size,
                "wal_bytes": wal, "reusable": free * size,
                "level": "full" if full else "warn" if used >= self.cap * WARN_RATIO else "ok"}

    def room(self):
        """`space()`, but never says that room is short while the write-ahead log can still be folded into the store."""
        seen = self.space()
        return self.space() if seen["level"] != "ok" and seen["wal_bytes"] and self.fold() else seen

    def fold(self):
        """Move the write-ahead log into the store and give its file back. False when somebody is in the way."""
        if not self._write.acquire(self.busy_s):
            return False
        try:
            return self._con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
        except sqlite3.Error:
            return False
        finally:
            self._write.release()

    def keep_folded(self):
        """Fold what was written lately, beside the writers and without making them wait."""
        if self._unfolded:
            self._unfolded = False
            with self.reading() as con:
                con.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchall()

    def _make_room(self, con, need, folded):
        """Free finished, reported events until `need` bytes fit; quarantined ones only when no other is left.
        Open events are never touched."""
        def fits():
            room = self.space(con)
            return room["used"] + need <= self.cap and (
                need <= room["reusable"] or room["disk_free"] - need >= self.reserve)

        if not folded and not fits() and self.space(con)["wal_bytes"]:
            raise _FoldFirst
        for _ in range(40):  # 4000 of even the smallest events take more room than the largest body
            if fits():
                return True
            old = con.execute(
                f"SELECT id FROM events WHERE status IN ({marks(CLOSED)}) AND notified_at>0 ORDER BY finished_at LIMIT 100",
                CLOSED).fetchall() or con.execute(
                "SELECT id FROM events WHERE status='invalid' AND notified_at>0 ORDER BY finished_at LIMIT 100").fetchall()
            if not old:
                return False
            forget_events(con, [r["id"] for r in old])
        return fits()

    # ---- receiving ----

    def admit(self, hook_id, **what):
        """Store one event durably, or say why not. The result is final once this returns.

        Events that arrive while the store is busy go in together: one write to the disk, and every sender is answered after it.
        """
        order = _Order(hook_id, what)
        with self._orders_lock:
            self._orders.append(order)
            leads, self._led = not self._led, True
        if leads:
            self._serve_orders()
        else:
            order.ready.wait()  # whoever leads always answers, at the latest when its patience ends
        if order.error:
            raise order.error
        return order.done

    def _take_orders(self):
        with self._orders_lock:
            orders, self._orders, self._led = self._orders, [], False
        return orders

    def _serve_orders(self):
        orders = None
        try:
            try:
                with self.tx(first=True) as con:
                    orders = self._take_orders()
                    for order in orders:
                        con.execute("SAVEPOINT one")
                        try:
                            order.done = self._admit(con, order.hook_id, False, **order.what)
                        except sqlite3.Error:
                            raise
                        except Exception as error:  # only this one: the others are stored all the same
                            order.error = error
                            con.execute("ROLLBACK TO one")
                        con.execute("RELEASE one")
            except StoreError as error:
                if orders is None:
                    orders = self._take_orders()
                again = orders if len(orders) > 1 and error.code != "store_busy" else []
                for order in orders:
                    order.done, order.error = None, StoreError(error.code, str(error))
                for order in again:  # one of them may have been the reason
                    self._serve_alone(order, False)
            for order in orders:
                if isinstance(order.error, _FoldFirst):
                    self.fold()
                    self._serve_alone(order, True)
        finally:
            for order in orders if orders is not None else self._take_orders():
                if order.done is None and order.error is None:
                    order.error = StoreError("store_unavailable")
                order.ready.set()

    def _serve_alone(self, order, folded):
        try:
            with self.tx(first=True) as con:
                order.done = self._admit(con, order.hook_id, folded, **order.what)
            order.error = None
        except Exception as error:
            order.done, order.error = None, error

    def _admit(self, con, hook_id, folded, *, body, content_type="", idem="", provider_id="", headers=None, source="http",
               verified_at=0, key_version="", trace=None, token_hash=None):
        from webhook_config import limits_of
        now, need = self.clock(), len(body) + 8192  # rows and index pages around a body
        row = con.execute("SELECT * FROM hooks WHERE id=?", (hook_id,)).fetchone()
        if not row or (source == "http" and not row["enabled"]) or (token_hash and row["token_hash"] != token_hash):
            return {"gone": True}
        if idem:
            seen = con.execute("SELECT event_id FROM dedup WHERE hook_id=? AND idem_key=?", (hook_id, idem)).fetchone()
            if seen:
                if self.space(con)["level"] != "full":
                    _receipt(con, hook_id, seen["event_id"], now, "duplicate", idem, source)
                return {"duplicate": True, "event_id": seen["event_id"]}
        config = read_config(row["config"])
        refusal = self._over_limit(con, hook_id, limits_of(config), len(body), now)
        if refusal:
            return refusal
        if not self._make_room(con, need, folded):
            raise StoreError("store_full")
        event_id = "ev_" + secrets.token_hex(8)
        kept = con.execute("SELECT 1 FROM hook_revisions WHERE hook_id=? AND revision=?", (hook_id, row["revision"])).fetchone()
        insert(con, "events", {
            "id": event_id, "hook_id": hook_id, "brain": row["brain"], "received_at": now, "content_type": content_type[:300],
            "body": body, "body_sha": hashlib.sha256(body).hexdigest(), "idem_key": idem, "size": len(body),
            "hook_snapshot": "{}" if kept else row["config"], "hook_rev": row["revision"], "source": source,
            "status": "received", "headers": dumps(headers or {}), "verified_at": verified_at, "key_version": key_version,
            "provider_id": provider_id, "trace": dumps(trace or {})})
        if idem:
            insert(con, "dedup", {"hook_id": hook_id, "idem_key": idem, "event_id": event_id, "created_at": now})
        _receipt(con, hook_id, event_id, now, "received", idem, source)
        return {"event_id": event_id}

    def _over_limit(self, con, hook_id, limits, size, now):
        windows = (("burst", limits["burst"], 10, "in 10 seconds"), ("rate", limits["per_minute"], 60, "in a minute"),
                   ("hour", limits["per_hour"], 3600, "in the last hour"), ("day", limits["per_day"], 86400, "in the last day"))
        for code, most, window, words in windows:
            if not most:
                continue
            # The most-th newest receipt still inside the window: also tells when room returns. The version before wrote
            # "accepted"; two ordered halves are merged from the index, where IN would sort the whole window.
            row = con.execute("SELECT at FROM receipts WHERE hook_id=? AND result='received' AND at>? UNION ALL "
                              "SELECT at FROM receipts WHERE hook_id=? AND result='accepted' AND at>? ORDER BY at DESC LIMIT 1 OFFSET ?",
                              (hook_id, now - window, hook_id, now - window, most - 1)).fetchone()
            if row:
                return {"limited": code, "error": f"more than {most} events {words}",
                        "retry_after": max(1, min(window, int(row["at"] + window - now) + 1))}
        waiting = con.execute(f"SELECT COUNT(*) n, COALESCE(SUM(size),0) b FROM events WHERE hook_id=? AND status IN "
                              f"({marks(UNFINISHED)})", (hook_id, *UNFINISHED)).fetchone()
        if waiting["n"] >= limits["backlog"]:
            return {"limited": "backlog", "error": "too many events waiting", "retry_after": 30}
        if waiting["b"] + size > limits["backlog_mb"] * 1024 ** 2:
            return {"limited": "backlog_bytes", "error": "too much data waiting", "retry_after": 30}
        return None


def get_meta(con, key):
    row = con.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
    return row["v"] if row else ""


def set_meta(con, key, value):
    con.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, value))


def drop_meta(con, *keys):
    con.execute(f"DELETE FROM meta WHERE k IN ({marks(keys)})", keys)


def insert(con, table, values, or_ignore=False):
    names = ", ".join(f'"{n}"' for n in values)
    word = "INSERT OR IGNORE" if or_ignore else "INSERT"
    return con.execute(f"{word} INTO {table} ({names}) VALUES ({marks(values)})", tuple(values.values())).rowcount


def update(con, table, values, where, args):
    sets = ", ".join(f"{n}=?" for n in values)
    return con.execute(f"UPDATE {table} SET {sets} WHERE {where}", (*values.values(), *args)).rowcount


def audit(con, now, action, hook_id="", event_id="", detail=""):
    insert(con, "audit", {"at": now, "action": action, "hook_id": hook_id, "event_id": event_id, "detail": str(detail)[:MAX_ERROR]})


def _receipt(con, hook_id, event_id, at, result, idem, source):
    insert(con, "receipts", {"hook_id": hook_id, "event_id": event_id, "at": at, "result": result, "idem": idem, "source": source})


def forget_events(con, ids):
    """Remove events and what hangs on them. Duplicate keys, receipts and AI counts stay."""
    for i in range(0, len(ids), 500):  # older SQLite takes at most 999 values in one statement
        part = ids[i:i + 500]
        for table in ("deliveries", "delivery_attempts", "attempts"):
            con.execute(f"DELETE FROM {table} WHERE event_id IN ({marks(part)})", part)
        con.execute(f"DELETE FROM events WHERE id IN ({marks(part)})", part)


def json_or(text, fallback):
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return fallback
    return value if isinstance(value, type(fallback)) else fallback
