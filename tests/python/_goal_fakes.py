"""A small world around the goal cluster: a real SQLite file and stand-ins for the other units.

The stand-ins write into side tables through the connection they are given, so a test can see that a
failure half way leaves nothing behind. Not a test file itself.
"""
import asyncio
import contextlib
import datetime as dt
import json
import logging
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..", "server"), HERE]
sys.dont_write_bytecode = True

import goal_ports  # noqa: E402
import goal_store  # noqa: E402
from goal_service import GoalService  # noqa: E402
from goal_text import sha  # noqa: E402

logging.getLogger("naota.goals").addHandler(logging.NullHandler())
logging.getLogger("naota.goals").propagate = False
BIRTH = threading.Lock()          # switching a new file to WAL cannot wait for another writer
VN = dt.timezone(dt.timedelta(hours=7))
T0 = 1_800_000_000.0
SIDE = ("CREATE TABLE t_agents (goal_id TEXT PRIMARY KEY, agent_key TEXT)",
        "CREATE TABLE t_reasons (id INTEGER PRIMARY KEY, goal_id TEXT, code TEXT, source TEXT, at REAL, "
        "state TEXT DEFAULT 'waiting', action_id TEXT, UNIQUE (goal_id, code, source))",
        "CREATE TABLE t_plan (goal_id TEXT, code TEXT, at REAL, PRIMARY KEY (goal_id, code))",
        "CREATE TABLE t_watch (goal_id TEXT PRIMARY KEY)",
        "CREATE TABLE t_calls (n INTEGER PRIMARY KEY, name TEXT, goal_id TEXT, data TEXT)",
        "CREATE TABLE t_news (goal_id TEXT, kind TEXT, key TEXT, data TEXT, UNIQUE (goal_id, key))",
        "CREATE TABLE t_scope (goal_id TEXT PRIMARY KEY, status TEXT)",
        "CREATE TABLE t_subs (id TEXT PRIMARY KEY, goal_id TEXT, revision INTEGER, text TEXT, state TEXT, "
        "ref TEXT)",
        "CREATE TABLE t_base (goal_id TEXT, path TEXT, sha TEXT, revision INTEGER, text TEXT, "
        "PRIMARY KEY (goal_id, path))")


def note(conn, name, goal_id, data=None):
    conn.execute("INSERT INTO t_calls (name, goal_id, data) VALUES (?, ?, ?)",
                 (name, goal_id, json.dumps(data)))


class Switch(goal_ports.Switch):
    def __init__(self):
        self.agents = {}

    def gate(self, brain_id, agent_key):
        state = self.agents.get((brain_id, agent_key))
        return ("agent_unknown", 0) if not state else (state[0], state[1])

    def any_enabled(self, brain_id):
        return any(b == brain_id and not s[0] for (b, _), s in self.agents.items())

    def check(self, conn, brain_id, agent_key, version, goal_id=""):
        code, now = self.gate(brain_id, agent_key)
        if goal_id and self.agents_of(conn, [goal_id]).get(goal_id) != agent_key:
            return "not_this_agent"
        return code or ("" if now == version else "agent_changed")

    def bind(self, conn, brain_id, agent_key, version, goal_id):
        conn.execute("INSERT INTO t_agents VALUES (?, ?)", (goal_id, agent_key))
        return ""

    def agents_of(self, conn, goal_ids):
        marks = ",".join("?" * len(goal_ids))
        return dict(tuple(r) for r in conn.execute(
            "SELECT goal_id, agent_key FROM t_agents WHERE goal_id IN (%s)" % marks, goal_ids))


class Scope(goal_ports.Scope):
    """Publishes into the real folder, with the rules the requirement gives to that unit."""

    def __init__(self, world):
        self.w, self.fail, self.before_replace = world, None, None

    def _one(self, conn, sql, *args):
        row = conn.execute(sql, args).fetchone()
        return row and row[0]

    def sync(self, conn, goal, message_ref, agent_key, version, order_mark, by):
        note(conn, "scope.sync", goal["id"], [goal["revision"], message_ref, agent_key, version,
                                              order_mark, by])
        conn.execute("UPDATE t_subs SET state = 'old' WHERE goal_id = ?", (goal["id"],))
        conn.execute("INSERT OR IGNORE INTO t_scope VALUES (?, ?)", (goal["id"], self.w.new_scope))

    def note(self, goal, message_ref):
        return "SCOPE NOTE " + message_ref

    def standing(self, conn, goal):
        return self._one(conn, "SELECT status FROM t_scope WHERE goal_id = ?", goal["id"]) or ""

    def ask(self, conn, goal):
        conn.execute("UPDATE t_scope SET status = 'scope_pending' WHERE goal_id = ?", (goal["id"],))
        note(conn, "scope.ask", goal["id"])
        return "scope_pending"

    def attach(self, conn, goal, action_id):
        return self.standing(conn, goal)

    def submit(self, goal, action_id, text, evidence_id):
        with self.w.write() as conn:
            conn.execute("INSERT INTO t_subs VALUES (?, ?, ?, ?, 'ready', '')",
                         ("s_" + action_id, goal["id"], goal["revision"], text))
        return "s_" + action_id

    def publish(self, goal, submission_id, may_act):
        path = os.path.join(self.w.brain, goal["path"])
        with self.w.read() as conn:
            text = self._one(conn, "SELECT text FROM t_subs WHERE id = ?", submission_id)
            base = self.baseline(conn, goal, goal["path"])
        if self.before_replace:
            self.before_replace()
        if self.fail:
            return {"status": self.fail}
        if may_act():
            return {"status": "held"}
        now = self.w.file_sha(goal["path"])
        if now and (not base or base["sha256"] != now):
            return {"status": "conflict"}
        import goal_check
        for guard in goal["frame"]["guards"]:
            if guard["params"].get("path") == goal["path"] and goal_check.judge_text(
                    text, guard["params"], self.w.ports.pick)[0] != "met":
                with self.w.write() as conn:
                    conn.execute("UPDATE t_subs SET state = 'blocked' WHERE id = ?", (submission_id,))
                return {"status": "guard_blocked", "guards": [guard["id"]]}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as out:
            out.write(text.encode())
        with self.w.write() as conn:
            conn.execute("UPDATE t_subs SET state = 'done' WHERE id = ?", (submission_id,))
            conn.execute("INSERT OR REPLACE INTO t_base VALUES (?, ?, ?, ?, ?)",
                         (goal["id"], goal["path"], sha(text), goal["revision"], text))
        return {"status": "succeeded", "sha256": sha(text)}

    def republishable(self, conn, goal):
        found = self._one(conn, "SELECT id FROM t_subs WHERE goal_id = ? AND revision = ? AND "
                                "state = 'ready' ORDER BY rowid DESC", goal["id"], goal["revision"])
        if found or self.w.file_sha(goal["path"]):
            return found or ""
        return self._one(conn, "SELECT id FROM t_subs WHERE goal_id = ? AND revision = ? AND "
                               "state = 'done' ORDER BY rowid DESC", goal["id"], goal["revision"]) or ""

    def settling(self, conn, goal):
        return self.w.settling

    def settle(self, goal):
        return {"status": "succeeded"}

    def baseline(self, conn, goal, path):
        found = self._one(conn, "SELECT sha FROM t_base WHERE goal_id = ? AND path = ?", goal["id"], path)
        return {"sha256": found} if found else None

    def adopt(self, conn, goal, message_ref, path, sha256, evidence_id):
        if self.standing(conn, goal):
            return "grant_missing"
        conn.execute("INSERT OR REPLACE INTO t_base VALUES (?, ?, ?, ?, '')",
                     (goal["id"], path, sha256, goal["revision"]))
        return ""

    def seal(self, conn, goal, message_ref):
        note(conn, "scope.seal", goal["id"], message_ref)
        return self._one(conn, "SELECT id FROM t_subs WHERE goal_id = ? AND ref = ? AND state = 'ready' "
                               "ORDER BY rowid DESC", goal["id"], message_ref) or ""

    def regrant(self, conn, goal, by):
        note(conn, "regrant", goal["id"])
        if self.w.no_regrant:
            return "path_rejected"
        conn.execute("UPDATE t_scope SET status = '' WHERE goal_id = ?", (goal["id"],))
        return ""

    def command(self, goal, command, body, by):
        return {"ok": True, "status": "scope_approved", "publish": "succeeded"}

    def recover(self, goal, action):
        self.w.recovered.append(("publish", action["id"]))

    def card(self, conn, goal):
        return {"status": self.standing(conn, goal) or "granted", "path": goal["path"]}


class Pulse(goal_ports.Pulse):
    OPENS = ("feedback", "user_retry", "retry_not_met", "error_retry", "user_schedule")

    def __init__(self, world):
        self.w, self.retry_in = world, 60

    def add_reason(self, conn, goal_id, brain_id, code, source, at, revision):
        conn.execute("INSERT OR IGNORE INTO t_reasons (goal_id, code, source, at) VALUES (?, ?, ?, ?)",
                     (goal_id, code, source, at))
        if self.w.break_pulse:
            raise RuntimeError("pulse broke")

    def sync_watch(self, conn, goal_id, brain_id, wanted):
        conn.execute("DELETE FROM t_watch WHERE goal_id = ?", (goal_id,))
        if wanted:
            conn.execute("INSERT INTO t_watch VALUES (?)", (goal_id,))

    def watch_lost(self, conn, goal, code):
        note(conn, "watch_lost", goal["id"], code)

    def recompute(self, conn, goal_id):
        note(conn, "recompute", goal_id)

    def clear(self, conn, goal_id):
        for table in ("t_plan", "t_watch", "t_reasons"):
            conn.execute("DELETE FROM %s WHERE goal_id = ?" % table, (goal_id,))

    def due(self, conn, goal_id):
        now = self.w.now()
        planned = [{"id": "p:" + r[0], "code": r[0], "source": ""} for r in conn.execute(
            "SELECT code FROM t_plan WHERE goal_id = ? AND at <= ?", (goal_id, now))]
        return planned + [{"id": r[0], "code": r[1], "source": r[2]} for r in conn.execute(
            "SELECT id, code, source FROM t_reasons WHERE goal_id = ? AND state = 'waiting' AND at <= ? "
            "ORDER BY id", (goal_id, now))]

    def defer(self, conn, goal_id, reason_ids, at):
        for reason in reason_ids:
            if isinstance(reason, int) and at is not None:
                conn.execute("UPDATE t_reasons SET at = ? WHERE id = ?", (at, reason))

    def consume(self, conn, goal_id, reason_ids, state="done", action_id=None):
        for reason in reason_ids:
            if isinstance(reason, int):
                conn.execute("UPDATE t_reasons SET state = ?, action_id = ? WHERE id = ?",
                             (state, action_id, reason))
            else:
                conn.execute("DELETE FROM t_plan WHERE goal_id = ? AND code = ? AND at <= ?",
                             (goal_id, reason[2:], self.w.now()))

    def schedule(self, conn, goal, code, at):
        conn.execute("INSERT OR REPLACE INTO t_plan VALUES (?, ?, ?)", (goal["id"], code, at))

    def retry(self, conn, goal, code, error="", at=None):
        if self.retry_in is None:
            return None
        at = at or self.w.now() + self.retry_in
        self.schedule(conn, goal, code, at)
        return at

    def review(self, conn, goal):
        self.schedule(conn, goal, "review", self.w.now() + 86400)

    def rest(self, conn, goal):
        note(conn, "rest", goal["id"])
        conn.execute("DELETE FROM t_plan WHERE goal_id = ? AND code IN ('retry_not_met', 'error_retry', "
                     "'review')", (goal["id"],))

    def next_at(self, conn, goal_id):
        return conn.execute("SELECT MIN(at) FROM t_plan WHERE goal_id = ?", (goal_id,)).fetchone()[0]

    def decide(self, conn, goal, situation):
        self.w.situations.append(situation)
        opens = situation["first_time"] or any(r["code"] in self.OPENS for r in situation["reasons"])
        if not opens:
            return {"action": "none", "why": "nothing new"}
        if not situation["calls_left"] and not situation["held_call"]:
            return {"action": "exhausted", "why": "budget"}
        return {"action": "trial" if situation["can_trial"] else "work", "why": "open"}

    def open_attempt(self, conn, goal, action_id, reason_ids, recover_at):
        self.consume(conn, goal["id"], reason_ids, "serving", action_id)
        self.schedule(conn, goal, "recovery", recover_at)
        if self.w.break_open:
            raise sqlite3.OperationalError("database is locked")

    def _over(self, conn, goal):
        conn.execute("DELETE FROM t_plan WHERE goal_id = ? AND code = 'recovery'", (goal["id"],))

    def release_attempt(self, conn, goal, action_id):
        self._over(conn, goal)
        conn.execute("UPDATE t_reasons SET state = 'waiting' WHERE action_id = ?", (action_id,))

    def close_attempt(self, conn, goal, action_id, met, error="", held=False):
        self._over(conn, goal)
        conn.execute("UPDATE t_reasons SET state = 'done' WHERE action_id = ?", (action_id,))
        note(conn, "attempt", goal["id"], [met, error, held])

    def log(self, conn, goal, kind, decision, why, action_id="", model_calls=0, met=None, error=""):
        note(conn, "log", goal["id"], [kind, decision, why, model_calls, error])

    def card(self, conn, goal):
        if self.w.card_wait:
            import time
            time.sleep(self.w.card_wait)
        watch = conn.execute("SELECT 1 FROM t_watch WHERE goal_id = ?", (goal["id"],)).fetchone()
        at = self.next_at(conn, goal["id"])
        return {"next_wake": at and {"at": at, "reason": "", "code": "review"},
                "watch_at": self.w.now() + 60 if watch else None,
                "wakes_recent": [{"at": n, "codes": ["review"], "decision": "looked", "kind": "work",
                                  "model_calls": 0} for n in range(7)]}


class Method(goal_ports.Method):
    def __init__(self, world):
        self.w, self.hold, self.trial, self.left_open = world, "", False, False
        self.during_trial = None

    def current(self, conn, goal):
        return {"ref": "work.v2", "text": "Start with a table."}

    def held_call(self, conn, goal):
        return self.hold

    def use_held(self, conn, goal, hold_id, action_id):
        note(conn, "use_held", goal["id"], hold_id)
        return True

    def return_held(self, conn, goal, hold_id):
        note(conn, "return_held", goal["id"], hold_id)

    def spend_held(self, conn, goal, hold_id):
        note(conn, "spend_held", goal["id"], hold_id)

    def can_trial(self, conn, goal):
        return self.trial

    def open_trial(self, conn, goal):
        return self.left_open

    def recover(self, goal, action=None):
        self.left_open = False
        self.w.recovered.append(("trial", action and action["id"]))

    async def run_trial(self, goal, service):
        self.w.recovered.append(("run_trial", goal["id"]))
        if self.during_trial:
            self.during_trial()
        return {"calls": 1}

    def propose(self, conn, goal, why):
        note(conn, "propose", goal["id"], why)

    def close(self, conn, goal_id, revision, why):
        note(conn, "method.close", goal_id, [revision, why])

    def revert(self, goal, by):
        return {"ok": True, "status": "method_reverted"}

    def card(self, conn, goal):
        if self.w.break_card:
            raise RuntimeError("method card broke")
        return {"experiments": [1, 2, 3, 4], "learning": {"status": "unknown"}}


class Legacy(goal_ports.Legacy):
    def __init__(self, world):
        self.w = world

    def needs_review(self, conn, goal_id):
        return goal_id in self.w.reviewed

    def recover(self, goal, action):
        self.w.recovered.append(("review", action["id"]))

    def detach(self, goal, by):
        self.w.reviewed.discard(goal["id"])
        return {"ok": True, "status": "team_detached"}

    def reviewed_by(self, conn, brain_id, agent_key):
        return list(self.w.role_reviewer)

    def review_removed(self, conn, goal_ids):
        return [g for g in goal_ids if g in self.w.review_removed]


class Chat(goal_ports.Chat):
    def __init__(self):
        self.messages, self.sessions, self.posts, self.queued = {}, {}, [], False

    def message(self, session_id, message_id):
        return self.messages.get((session_id, message_id))

    def session(self, session_id):
        return self.sessions.get(session_id)

    def strip_context(self, text):
        return text.split("[/context]")[-1]

    def post(self, session_id, text, key):
        self.posts.append((session_id, text, key))

    def tasks_queued(self, brain_id, session_id, since):
        return self.queued


class Evidence(goal_ports.Evidence):
    def __init__(self):
        self.kept, self.broken = {}, False

    def put(self, goal_id, label, text, meta):
        if self.broken:
            raise OSError("disk full")
        key = "ev%d" % (len(self.kept) + 1)
        self.kept[key] = (text, sha(text))
        return key

    def get(self, evidence_id):
        return self.kept.get(evidence_id)


class Engine:
    """Plays the scripted answers one after another; an answer is a text, a list of events or a
    function called while the model runs."""

    def __init__(self, world):
        self.w = world

    def is_available(self):
        if isinstance(self.w.available, Exception):
            raise self.w.available
        return self.w.available

    async def query(self, prompt):
        self.w.prompts.append(prompt)
        answer = self.w.answers.pop(0) if self.w.answers else "Done."
        if callable(answer):
            answer = answer()
            if asyncio.iscoroutine(answer):
                answer = await answer
        if isinstance(answer, str):
            answer = [{"type": "final", "content": answer}]
        for item in answer:
            if isinstance(item, Exception):
                raise item
            yield item


class Engines(goal_ports.Engines):
    def __init__(self, world):
        self.w, self.built, self.broken, self.limit = world, 0, None, None

    def build(self, system, label):
        self.built += 1
        self.w.systems.append(system)
        if isinstance(self.broken, Exception):
            raise self.broken
        if self.broken:
            return None, {"blocked": self.broken}
        return Engine(self.w), {"provider": "claude", "model": "m1", "text_only": True}

    def provider_message(self, text):
        return "engine_auth" if "Please log in" in text else ""

    def quota_reset(self, text):
        return self.w.now() + 7777 if "resets" in text else None

    def input_limit(self, info):
        return self.limit


class World:
    """One brain, one assistant with Auto on, one chat, one owner message at a time."""

    def __init__(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="goals-"))
        self.brain = os.path.join(self.root, "brain")
        os.mkdir(self.brain)
        self.db = os.path.join(self.root, "resonance.sqlite3")
        self.clock, self.turn, self.alive = T0, None, set()
        self.answers, self.prompts, self.systems, self.situations = [], [], [], []
        self.available, self.cap, self.new_scope = True, 10 ** 6, ""
        self.no_regrant = self.settling = self.break_pulse = self.break_open = self.break_card = False
        self.card_wait, self.recovered, self.reviewed = 0, [], set()
        self.role_reviewer, self.review_removed = [], set()
        self.outcomes, self.events, self.traced, self.opened_reads = [], [], None, 0
        self.switch, self.scope, self.pulse = Switch(), Scope(self), Pulse(self)
        self.method, self.legacy, self.chat = Method(self), Legacy(self), Chat()
        self.evidence, self.engines = Evidence(), Engines(self)
        self.switch.agents[(self.brain, "ann")] = ["", 1]
        self.message_id = 0
        self.boot()

    def boot(self):
        """Start the app (again): a new process mark, nothing kept in memory."""
        self.ports = goal_ports.Ports(
            self.read, self.write, switch=self.switch, scope=self.scope, pulse=self.pulse,
            method=self.method, legacy=self.legacy, chat=self.chat, evidence=self.evidence,
            engines=self.engines, now=self.now, pick=lambda vi, en: en, tz=lambda: VN,
            current_turn=lambda: self.turn, turn_alive=lambda ref: ref in self.alive,
            calls_left=self.calls_left, notify=self.notify,
            outcome=lambda *a: self.outcomes.append(a), event=lambda *a: self.events.append(a))
        self.app = GoalService(self.ports)
        return self.app

    def now(self):
        return self.clock

    def _connect(self):
        conn = sqlite3.connect(self.db, timeout=20, isolation_level=None)
        if self.traced is not None:
            conn.set_trace_callback(self.traced.append)
        return conn

    @contextlib.contextmanager
    def read(self):
        self.opened_reads += 1
        if not os.path.exists(self.db):
            yield None
            return
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextlib.contextmanager
    def write(self):
        with BIRTH:
            if not os.path.exists(self.db):
                with contextlib.closing(self._connect()) as conn:
                    conn.execute("PRAGMA journal_mode = WAL")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'goals'").fetchone():
                goal_store.ensure_schema(conn)
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 't_agents'").fetchone():
                for sql in SIDE:
                    conn.execute(sql)
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            conn.close()

    def calls_left(self, conn, wanted):
        used = conn.execute("SELECT (SELECT COUNT(*) FROM call_ledger WHERE status = 'used') + "
                            "(SELECT COALESCE(SUM(calls_used), 0) FROM goals)").fetchone()[0]
        return used + wanted <= self.cap

    def notify(self, conn, goal, kind, key, data):
        conn.execute("INSERT OR IGNORE INTO t_news VALUES (?, ?, ?, ?)",
                     (goal["id"], kind, key, json.dumps(data)))

    # ---- shortcuts for tests

    def say(self, text, agent="ann", session="s1", live=True):
        """The owner sends a message and the assistant's turn begins."""
        self.message_id += 1
        ref = "msg:%s:%d" % (session, self.message_id)
        self.chat.messages[(session, self.message_id)] = {"role": "user", "text": text}
        self.chat.sessions.setdefault(session, {"brain_id": self.brain, "agent_key": agent, "version": 1})
        state = self.switch.agents.get((self.brain, agent), ["", 0])
        self.turn = {"brain_id": self.brain, "session_id": session, "message_id": self.message_id,
                     "agent_key": agent, "version": state[1], "order_mark": 7, "auto": True,
                     "started_at": self.clock}
        if live:
            self.alive.add(ref)
        return ref

    def end_turn(self):
        turn, self.turn = self.turn, None
        self.alive.discard("msg:%s:%d" % (turn["session_id"], turn["message_id"]))
        return self.app.after_turn(turn)

    def make(self, text="please write the report until it is good", end=True, **args):
        """A goal from a chat turn; returns its record."""
        ref = self.say(text)
        args.setdefault("criteria", [check(path="out/report.md", must_contain=["Revenue"])])
        given = dict({"op": "create", "understanding": "a report", "relevant_quote": text[:20],
                      "horizon": {"kind": "review", "at_iso": "2027-06-01T10:00"}}, **args)
        answer = self.app.tool(given)
        assert answer.startswith("Goal saved"), answer
        with self.read() as conn:
            goal = self.app.store.by_message(conn, self.brain, ref)
        if end:
            self.end_turn()
        return goal

    def wake(self, goal, kind="work"):
        return asyncio.run(self.app.wake(goal["id"], kind))

    def goal(self, goal):
        return self.app.store.get(goal["id"])

    def card(self, goal):
        return self.app.cards.get(self.brain, goal["id"])

    def sql(self, text, *args):
        with self.write() as conn:
            return [tuple(r) for r in conn.execute(text, args)]

    def dump(self):
        """Every row of every table, to prove that nothing changed."""
        if not os.path.exists(self.db):
            return None
        with self.read() as conn:
            names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
            return {n: [tuple(r) for r in conn.execute("SELECT * FROM %s" % n)] for n in names}

    def news(self, goal):
        return [(k, key) for k, key in self.sql("SELECT kind, key FROM t_news WHERE goal_id = ? "
                                                "ORDER BY rowid", goal["id"])]

    def called(self, name, goal=None):
        return [json.loads(d) for g, d in self.sql(
            "SELECT goal_id, data FROM t_calls WHERE name = ? ORDER BY n", name)
            if goal is None or g == goal["id"]]

    def put(self, path, text):
        full = os.path.join(self.brain, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as out:
            out.write(text if isinstance(text, bytes) else text.encode())
        return full

    def text(self, path):
        with open(os.path.join(self.brain, path), encoding="utf-8") as handle:
            return handle.read()

    def file_sha(self, path):
        try:
            with open(os.path.join(self.brain, path), "rb") as handle:
                return sha(handle.read())
        except OSError:
            return ""

    def do(self, goal, command, **body):
        return asyncio.run(self.app.owner.command(
            self.brain, goal["id"], dict(body, command=command), "owner:owner"))

    def feel(self, goal, kind, revision=None, **body):
        body.setdefault("expected_revision", revision or self.goal(goal)["revision"])
        return self.app.owner.feedback(self.brain, goal["id"], dict(body, kind=kind), "owner:owner")

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


def check(text="the report is complete", evaluator="artifact_contract", **params):
    return {"description": text, "evaluator": evaluator, "params": params}


def ask_owner(text="the owner likes it"):
    return check(text, "human_confirmation")


class Case(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.addCleanup(self.w.close)
