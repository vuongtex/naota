"""A small stand-in for the app: its tables, its store, and the parts handed in."""
import asyncio
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
from contextlib import contextmanager

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, "server"), ROOT]

import logging  # noqa: E402

from agent_registry import AgentRegistry  # noqa: E402
from agent_sessions import AgentSessions  # noqa: E402
from goal_heart import GoalHeart  # noqa: E402
from goal_notices import GoalNotices  # noqa: E402
from goal_wakes import WakeBook  # noqa: E402
from goal_base import Actor, Refused, Store  # noqa: E402

logging.disable(logging.CRITICAL)
NOW = 1_800_000_000.0
MIN, HOUR, DAY = 60.0, 3600.0, 86400.0

APP_TABLES = """
CREATE TABLE goals(id TEXT PRIMARY KEY, brain_id TEXT, status TEXT, revision INTEGER,
  session_id TEXT, paused INTEGER DEFAULT 0, run_state TEXT, block_reason TEXT DEFAULT '',
  budget_calls INTEGER, calls_used INTEGER, created_at REAL, updated_at REAL);
CREATE TABLE goal_revisions(goal_id TEXT, revision INTEGER, frame_json TEXT);
CREATE TABLE goal_events(id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT, revision INTEGER,
  kind TEXT, source TEXT, message_ref TEXT, payload_json TEXT, by TEXT, idempotency_key TEXT,
  created_at REAL, UNIQUE(goal_id, idempotency_key));
CREATE TABLE actions(id TEXT PRIMARY KEY, goal_id TEXT, revision INTEGER, kind TEXT, status TEXT,
  intent_json TEXT, receipt_json TEXT, created_at REAL);
CREATE TABLE agent_pulse(agent_key TEXT, context_ref TEXT, state TEXT DEFAULT 'awake',
  tier INTEGER DEFAULT 3, max_tier INTEGER, next_due_at REAL, last_change_at REAL,
  last_change_dir INTEGER DEFAULT 0, resumed_at REAL, updated_at REAL NOT NULL,
  score REAL DEFAULT 0.5, PRIMARY KEY(agent_key, context_ref));
"""


class World:
    def __init__(self, prepared=True):
        self.dir = tempfile.mkdtemp(prefix="goal-kit-")
        self.path = os.path.join(self.dir, "resonance.sqlite3")
        self.brain = self.new_brain("brain")
        self.opened, self.asked = 0, []
        self.store = Store(self.read, self.write, lambda: os.path.exists(self.path))
        self.released, self.synced, self.unused = [], [], []
        self.marks_ok, self.receipts, self.styles = True, {}, {}
        self.sent, self.send_result = [], True
        self.ran, self.measured = [], {"status": "ok"}
        self.stopped, self.kept, self.settled = [], [], []
        self.away = set()
        self.faces = {}
        self.notices = GoalNotices(
            self.store, lambda vi, en: vi, self.describe, self.style,
            lambda s, r, g: self.receipts.get((s, r, g)),
            lambda content: content if isinstance(content, list) else [],
            lambda g, rev, report: [{"goal_id": g, "revision": rev, "report": report}],
            lambda g, payload: "Đổi cách làm " + g)
        self.book = WakeBook(self.store, self.notices.post,
                             lambda c, g, rows: self.unused.append([r["code"] for r in rows]))
        self.registry = AgentRegistry(self.store, self.book, 3, lambda tier: tier * HOUR,
                                      lambda c, g: self.synced.append(g))
        self.sessions = AgentSessions(self.registry, lambda b: None, lambda b, k: 7,
                                      lambda b, s: "openai")
        self.heart = GoalHeart(
            self.book, self.notices, self.registry, work=self.work,
            settle=lambda w: self.settled.append(w["goal_id"]),
            measure=lambda g, b: self.measured,
            stop=self.stop, keep=lambda g, b, m: self.kept.append(g), send=self.send,
            release_rounds=lambda c, g: self.released.append(g),
            brain_ready=lambda b: b not in self.away, round_seconds=lambda: 600)
        self.owner = Actor("owner", "owner", self.brain)
        if prepared:
            self.create_app_tables()
            self.prepare()

    def create_app_tables(self):
        c = sqlite3.connect(self.path)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(APP_TABLES)
        c.close()

    def prepare(self, now=NOW):
        with self.store.writing() as c:
            self.registry.prepare(c)
            self.notices.prepare(c)
            self.book.prepare(c, now)
            self.registry.fill_pulse(c, now)
            self.book.after_open(c, now)

    def new_brain(self, name):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.join(path, "agents"))
        return path

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    # -- store

    def connect(self):
        c = sqlite3.connect(self.path, timeout=20, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.set_trace_callback(self.asked.append)
        self.opened += 1
        return c

    @contextmanager
    def read(self):
        c = self.connect()
        try:
            yield c
        finally:
            c.close()

    @contextmanager
    def write(self):
        c = self.connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")
        finally:
            c.close()

    def rows(self, sql, *args):
        return self.store.rows(sql, args)

    def run(self, sql, *args):
        with self.write() as c:
            c.execute(sql, args)

    def count(self, table, where="1=1", *args):
        return self.rows("SELECT COUNT(*) AS n FROM %s WHERE %s" % (table, where), *args)[0]["n"]

    # -- the app's own data

    def goal(self, goal_id="g1", brain=None, status="active", revision=1, session="s1", paused=0,
             run_state="ready", block="", budget=6, used=0, at=NOW, guards=(), agent=None):
        import json
        brain = brain or self.brain
        self.run("INSERT INTO goals VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", goal_id, brain, status,
                 revision, session, paused, run_state, block, budget, used, at, at)
        self.run("INSERT INTO goal_revisions VALUES(?,?,?)", goal_id, revision,
                 json.dumps({"guards": list(guards)}))
        if agent:
            self.run("INSERT INTO goal_agents VALUES(?,?,?,?,?)", goal_id, brain, agent, "", at)
        return goal_id

    def set_goal(self, goal_id="g1", **fields):
        for name, value in fields.items():
            self.run("UPDATE goals SET %s=? WHERE id=?" % name, value, goal_id)

    def revise(self, goal_id="g1", revision=2, guards=()):
        import json
        self.set_goal(goal_id, revision=revision)
        self.run("INSERT INTO goal_revisions VALUES(?,?,?)", goal_id, revision,
                 json.dumps({"guards": list(guards)}))

    def action(self, action_id, goal_id="g1", revision=1, kind="work", status="succeeded",
               at=NOW, intent="{}", receipt="{}"):
        self.run("INSERT INTO actions VALUES(?,?,?,?,?,?,?,?)", action_id, goal_id, revision,
                 kind, status, intent, receipt, at)

    def agent_file(self, slug, brain=None):
        path = os.path.join(brain or self.brain, "agents", slug + ".md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(slug)
        return path

    def agent(self, slug="lan", on=True, now=NOW):
        self.agent_file(slug)
        if on:
            return self.registry.set_enabled(self.owner, slug, True, now=now)["agent"]
        return self.registry.grant_key(self.owner, slug, now=now)["agent"]

    # -- handed-in parts

    def describe(self, goal_id):
        return self.faces.get(goal_id, {"understanding": "Bản tin", "deliverable": "tin/a.md"})

    def style(self, brain, key, kind):
        return self.styles.get(key, {"detail": "full", "quiet": False})

    def send(self, message):
        result = self.send_result(message) if callable(self.send_result) else self.send_result
        if result:
            self.sent.append(message)
        return result

    def stop(self, goal_id, brain, measured):
        self.stopped.append(goal_id)
        self.set_goal(goal_id, run_state="blocked", block_reason="guard")
        self.book.end(goal_id)

    def work(self, wake):
        """Checks only, like the real part does when nothing opens a round."""
        self.ran.append(wake["goal_id"])
        self.book.serve_decision(wake, {"decision": "evaluate", "code": "", "why": ""},
                                 now=self.now)
        self.book.finish(wake, "evaluate", now=self.now)

    now = NOW

    def beat(self, now=NOW):
        self.now = now
        asyncio.run(self.heart.beat(now))

    # -- shortcuts

    def pending(self, goal_id="g1"):
        return [r["code"] for r in self.rows("SELECT code FROM wake_reasons WHERE goal_id=? AND "
                                             "state='pending' ORDER BY id", goal_id)]

    def due(self, goal_id="g1", kind="work"):
        found = self.rows("SELECT due_at FROM wakeups WHERE goal_id=? AND kind=?", goal_id, kind)
        return found[0]["due_at"] if found else None

    def claim(self, now=NOW, hold=900):
        return self.book.claim(now, hold, lambda b: b not in self.away)

    def deliver(self, now=NOW):
        from goal_heart import call
        return asyncio.run(self.notices.deliver(self.send, call, now))


def refused(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Refused as r:
        return r
    raise AssertionError("not refused")


def together(*jobs):
    """Run jobs at the same moment in threads; re-raise what they raise."""
    gate, problems, results = threading.Barrier(len(jobs)), [], [None] * len(jobs)

    def go(i, job):
        try:
            gate.wait()
            results[i] = job()
        except Exception as e:
            problems.append(e)
    threads = [threading.Thread(target=go, args=(i, j)) for i, j in enumerate(jobs)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    if problems:
        raise problems[0]
    return results


async def worst_lag(step, every=0.01):
    """The longest a 10 ms counter was held up while `step` ran."""
    worst, done = 0.0, False

    async def tick():
        nonlocal worst
        while not done:
            start = time.perf_counter()
            await asyncio.sleep(every)
            worst = max(worst, time.perf_counter() - start - every)
    counter = asyncio.create_task(tick())
    await asyncio.sleep(0.05)
    result = await step
    done = True
    await counter
    return worst, result


def main(names):
    """Run every test_* function, each in a fresh World."""
    bad, tests = 0, [(n, f) for n, f in list(names.items()) if n.startswith("test_")]
    for name, fn in tests:
        world = World()
        try:
            fn(world)
        except Exception:
            bad += 1
            print("FAIL", name)
            traceback.print_exc()
        finally:
            world.close()
    print("%d/%d passed" % (len(tests) - bad, len(tests)))
    sys.exit(1 if bad else 0)
