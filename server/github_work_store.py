"""github_work.db: every job, the steps already done, the queue of next jobs, the numbers."""
import contextlib
import json
import os
import sqlite3
import threading
import time

from github_common import load_json

_TEXT = ("brain", "branch", "worktree", "base_branch", "head_sha", "pr_url", "pr_node_id", "exec", "ci", "integ",
         "stuck_reason", "merged_sha", "post_merge", "title", "engine", "model", "notified")
_NUMBERS = ("pr_number", "fix_rounds", "rerun_used")
_TIMES = ("pushed_at", "created_at", "updated_at")
_JSON = {"merge_block": list, "checks_summary": list, "gate": dict}
_MOVES = ("head_sha", "exec", "ci", "integ", "pr_number", "fix_rounds", "rerun_used")      # a job that moved on differs here
ASKED = 500          # imposed: chats asked about at once, and rows of numbers
_TABLES = """
CREATE TABLE IF NOT EXISTS work (sid TEXT NOT NULL, full_name TEXT NOT NULL, PRIMARY KEY (sid, full_name));
CREATE TABLE IF NOT EXISTS steps (key TEXT PRIMARY KEY, done_at REAL, result TEXT);
CREATE TABLE IF NOT EXISTS checks (full_name TEXT, sha TEXT, name TEXT, status TEXT, conclusion TEXT, url TEXT,
  job_id INTEGER, seen_at REAL, PRIMARY KEY (full_name, sha, name));
CREATE TABLE IF NOT EXISTS queue (id INTEGER PRIMARY KEY AUTOINCREMENT, sid TEXT, text TEXT, state TEXT,
  created_at REAL, started_at REAL);
CREATE TABLE IF NOT EXISTS metrics (id INTEGER PRIMARY KEY AUTOINCREMENT, sid TEXT, full_name TEXT, engine TEXT,
  model TEXT, first_push_green INTEGER, fix_rounds INTEGER, review_findings INTEGER, seconds REAL, outcome TEXT, at REAL);
"""


class WorkStore:
    """One connection, one lock. Every call may wait for the disk or for another process: never call it on the event loop."""

    def __init__(self, path, clock=time.time):
        self._path, self._clock, self._lock, self._db = path, clock, threading.RLock(), None
        self._gone = set()              # chats deleted while a job of theirs may still be running

    def _open(self):
        if self._db is None:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            db = sqlite3.connect(self._path, check_same_thread=False, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(_TABLES)
            have = {r["name"] for r in db.execute("PRAGMA table_info(work)")}
            kinds = {**dict.fromkeys(_TEXT, "TEXT DEFAULT ''"), **dict.fromkeys(_NUMBERS, "INTEGER DEFAULT 0"),
                     **dict.fromkeys(_TIMES, "REAL DEFAULT 0"), **dict.fromkeys(_JSON, "TEXT DEFAULT ''")}
            for name, kind in kinds.items():
                if name not in have:
                    db.execute(f"ALTER TABLE work ADD COLUMN {name} {kind}")
            self._db = db
        return self._db

    def close(self):
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    @contextlib.contextmanager
    def together(self):
        """What is inside is written whole or not at all, and nobody reads or writes in between."""
        with self._lock:
            db = self._open()
            if db.in_transaction:                # inside another one already
                yield
                return
            db.execute("BEGIN IMMEDIATE")
            try:
                yield
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def _all(self, sql, args=()):
        with self._lock:
            return [dict(r) for r in self._open().execute(sql, args)]

    def _do(self, sql, args=()):
        with self._lock:
            return self._open().execute(sql, args)

    @staticmethod
    def _row(raw):
        row = {**raw, **{k: raw.get(k) or "" for k in _TEXT}, **{k: raw.get(k) or 0 for k in (*_NUMBERS, *_TIMES)}}
        row.update({k: load_json(raw.get(k), kind) for k, kind in _JSON.items()})
        return row

    # TL1
    def row(self, sid, name):
        found = self._all("SELECT * FROM work WHERE sid=? AND full_name=? COLLATE NOCASE", (str(sid), str(name)))
        return self._row(found[0]) if found else None

    def rows(self, sids):
        sids = [str(s) for s in ([sids] if isinstance(sids, (str, int)) else sids)][:ASKED]
        marks = ",".join("?" * len(sids))
        return [self._row(r) for r in self._all(f"SELECT * FROM work WHERE sid IN ({marks}) ORDER BY rowid", sids)]

    def every(self, where="1", args=()):
        return [self._row(r) for r in self._all(f"SELECT * FROM work WHERE {where}", args)]

    def begin(self, sid, name, **fields):
        """The only place a job row is made, so a deleted chat stays deleted."""
        with self.together():
            if str(sid) in self._gone:
                return None
            if not self.row(sid, name):
                self._do("INSERT INTO work (sid, full_name, exec, ci, integ, created_at, updated_at) "
                         "VALUES (?,?,'idle','none','no_pr',?,?)", (str(sid), name, self._clock(), self._clock()))
            return self.save(sid, name, **fields)

    def save(self, sid, name, gate=None, **fields):
        """Write fields; gate holds changed cells only, None drops a cell. Returns the row, None when it is gone."""
        with self._lock:
            row = self.row(sid, name)
            if row is None:
                return None
            if gate:
                cells = {**row["gate"], **gate}
                fields["gate"] = {k: v for k, v in cells.items() if v is not None}
            fields["updated_at"] = self._clock()
            values = [json.dumps(v, ensure_ascii=False) if k in _JSON else v for k, v in fields.items()]
            self._do(f"UPDATE work SET {', '.join(k + '=?' for k in fields)} WHERE sid=? AND full_name=?",
                     (*values, row["sid"], row["full_name"]))
            return self.row(sid, name)

    def save_if(self, seen, gate=None, **fields):
        """save, unless the job moved on since `seen` was read: then None, and nothing is written."""
        with self.together():
            now = self.row(seen["sid"], seen["full_name"])
            if not now or any(now[k] != seen[k] for k in _MOVES):
                return None
            return self.save(seen["sid"], seen["full_name"], gate, **fields)

    # steps already done
    def claim(self, key, result=""):
        """True for the first caller only, also after a restart."""
        with self._lock:
            if self.step(key) is not None:
                return False
            self._do("INSERT INTO steps (key, done_at, result) VALUES (?,?,?)", (key, self._clock(), result))
            return True

    def step(self, key):
        found = self._all("SELECT result FROM steps WHERE key=?", (key,))
        return (found[0]["result"] or "") if found else None

    def mark(self, key, result):
        self._do("UPDATE steps SET result=? WHERE key=?", (result, key))

    def release(self, key):
        self._do("DELETE FROM steps WHERE key=?", (key,))

    def half_done(self, prefix):
        return [r["key"] for r in self._all("SELECT key FROM steps WHERE result='started' AND substr(key,1,?)=?",
                                            (len(prefix), prefix))]

    # checks of a commit
    def keep_checks(self, name, sha, items):
        with self.together():
            now = self._clock()
            for item in items:
                key = (name, sha, item["name"])
                self._do("DELETE FROM checks WHERE full_name=? AND sha=? AND name=?", key)
                self._do("INSERT INTO checks (full_name, sha, name, status, conclusion, url, job_id, seen_at) "
                         "VALUES (?,?,?,?,?,?,?,?)", (*key, item["status"], item["conclusion"], item["url"],
                                                      item["job_id"] or 0, now))

    # the queue
    def queue_add(self, sid, text):
        return self._do("INSERT INTO queue (sid, text, state, created_at, started_at) VALUES (?,?,'waiting',?,0)",
                        (str(sid), text, self._clock())).lastrowid

    def queue_waiting(self, sid):
        return self._all("SELECT id, text, created_at FROM queue WHERE sid=? AND state='waiting' ORDER BY id", (str(sid),))

    def queue_sids(self):
        return [r["sid"] for r in self._all("SELECT DISTINCT sid FROM queue WHERE state='waiting'")]

    def queue_move(self, sid, item, state):
        """waiting -> started or cancelled, once."""
        return self._do("UPDATE queue SET state=?, started_at=? WHERE id=? AND sid=? AND state='waiting'",
                        (state, self._clock() if state == "started" else 0, item, str(sid))).rowcount == 1

    def queue_back(self, sid, item):
        self._do("UPDATE queue SET state='waiting', started_at=0 WHERE id=? AND sid=? AND state='started'", (item, str(sid)))

    def queue_last_started(self, sid):
        found = self._all("SELECT text FROM queue WHERE sid=? AND state='started' ORDER BY started_at DESC, id DESC LIMIT 1",
                          (str(sid),))
        return found[0]["text"] if found else ""

    # numbers, and the end of a chat
    def add_metric(self, row, first_green, rounds, findings, seconds):
        self._do("INSERT INTO metrics (sid, full_name, engine, model, first_push_green, fix_rounds, review_findings, "
                 "seconds, outcome, at) VALUES (?,?,?,?,?,?,?,?,'merged',?)",
                 (row["sid"], row["full_name"], row["engine"], row["model"], int(first_green), rounds, findings, seconds,
                  self._clock()))

    def metrics(self, name=""):
        return self._all("SELECT * FROM metrics WHERE ?='' OR full_name=? COLLATE NOCASE ORDER BY id DESC LIMIT ?",
                         (name, name, ASKED))

    def forget(self, sid):
        with self.together():
            self._gone.add(str(sid))
            self._do("DELETE FROM work WHERE sid=?", (str(sid),))
            self._do("DELETE FROM queue WHERE sid=?", (str(sid),))
