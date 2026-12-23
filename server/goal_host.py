"""Puts the goal units together for one goal store file.

`Units` holds the assistants' Auto registry and sessions, the wake book with its attempt ledger, the
notices, the background beat and the goal service (framing, working, cards). What they borrow from
the rest of the app is in `goal_lend`; what only the running server has comes in through `configure`.

Everything is reached at call time, so a `Units` can exist before the store file does."""
import asyncio
import contextvars
import json
import secrets
import time
from contextlib import contextmanager

import agent_pulse
import goal_engine
import goal_ports
import localefmt
import resonance as R
import resonance_learning as L
import resonance_store as RS
from agent_registry import AgentRegistry
from agent_sessions import AgentSessions
from goal_base import AGENT_STATE, CHANGED, NOT_FOUND, NOT_OWNER, Store
from goal_heart import GoalHeart
from goal_intake import Refused as GoalRefused
from goal_lend import (Chat, Engines, Evidence, Legacy, Method, Pulse, Scope, Switch, current_turn,
                       folder_opens, principal, turn_alive)
from goal_service import GoalService
from goal_store import ensure_schema
from goal_text import marker, markers
from goal_wakes import WakeBook
from goal_words import Notices, say

PROCESS = secrets.token_hex(8)   # one mark per run of the app: tells a live chat turn from a dead one
ROUND_SECONDS = 630              # the longest model turn plus the time it gets to stop

# The wake being run, so the diary line written deep inside a step frees the right claim.
_WAKE = contextvars.ContextVar("naota_goal_wake", default=None)
# The brain a tool call came from; chat turns do not carry it.
_BRAIN = contextvars.ContextVar("naota_goal_brain", default="")
_TRACE = contextvars.ContextVar("naota_goal_trace", default=None)


class Host:
    """What only the running server can supply. Tests and tools leave the defaults."""

    engine_factory = staticmethod(lambda system, tag="resonance": (None, {"blocked": "no engine here"}))
    evidence = staticmethod(lambda: None)                 # .put(goal, action, text, meta), .valid(id)
    sessions = staticmethod(lambda: None)                 # the chat session store
    brain_key = staticmethod(lambda brain: str(brain or ""))
    open_store = staticmethod(lambda: RS.shared())
    send = staticmethod(lambda message: False)            # one notice to the owner, plain or async
    post = staticmethod(lambda session, text, card: None)
    tasks = staticmethod(lambda brain: [])                # the brain's Kanban tasks
    event = staticmethod(lambda trace, name, data: None)
    ensure_core = staticmethod(lambda brain: None)
    provider_of = staticmethod(lambda brain, slug: "")


HOST = Host()


def configure(**parts):
    for name, value in parts.items():
        if not hasattr(Host, name):
            raise TypeError("unknown host part: %s" % name)
        setattr(HOST, name, value)


@contextmanager
def calling_from(brain, trace=None):
    """The brain, and the run being traced, of the call made inside this block."""
    marks = _BRAIN.set(str(brain or "")), _TRACE.set(trace)
    try:
        yield
    finally:
        _BRAIN.reset(marks[0])
        _TRACE.reset(marks[1])


# ---------------------------------------------------------------- text-only engines

def _codex_text_only(engine):
    try:
        from claude_cli import codex_is_text_only

        return bool(codex_is_text_only(engine))
    except Exception:
        return False


def pick_text_only_link(engine, bare, requested, chain_type=None):
    """`goal_engine.pick` for the engines aux_engine builds. `bare` is the Claude sandbox."""
    providers, wanted = {"CodexCLI": "openai-oauth", "GrokCLI": "grok-cli"}, requested or {}

    def chained(item):
        return chain_type is not None and isinstance(item, chain_type)

    def describe(item):
        if chained(item):
            return {"links": list(item._all())}
        kind, model = type(item).__name__, str(getattr(item, "model", "") or "")
        if item is bare:
            return {"provider": "anthropic-cli", "model": model, "kind": "claude_code",
                    "gated": bool(getattr(item, "allowed_tools", None))}
        tools_off = getattr(item, "no_tools", False) is True
        return {"provider": getattr(item, "provider", "") or providers.get(kind) or kind, "model": model,
                "tools_off": tools_off,
                "kind": "api" if tools_off else "codex" if kind == "CodexCLI" else kind}

    if chained(engine) and not list(engine._all()):
        engine = None
    choice = str(wanted.get("provider") or "anthropic-cli"), str(wanted.get("model") or "")
    return goal_engine.pick(engine, bare, choice, describe, _codex_text_only)


# ---------------------------------------------------------------- the units of one store file

class Units:
    """`open_store()` opens the GoalStore; `exists()` tells whether its file is there yet.
    `evidence` and `engine_factory` replace the server's own when a caller brings some."""

    def __init__(self, open_store, exists=lambda: True, evidence=None, engine_factory=None):
        self.db, self.exists, self.host = open_store, exists, HOST
        self._evidence, self._engine_factory = evidence, engine_factory
        base = Store(lambda: self.db()._reader(), self._write, exists)
        self.notices = Notices(base, say, self._describe, self._style, self._receipt, markers,
                               marker, self._method_sentence)
        self.book = WakeBook(base, self.notices.post, self._unused)
        self.registry = AgentRegistry(base, self.book, agent_pulse.INIT_TIER,
                                      lambda tier: agent_pulse.TIERS[tier], self._sync_rights)
        self.registry.on_new_key(self._new_key)
        self.sessions = AgentSessions(self.registry, lambda brain: HOST.ensure_core(brain),
                                      lambda brain, key: self.db().authority_seq(),
                                      lambda brain, slug: HOST.provider_of(brain, slug))
        self.method, self.scope = Method(self), Scope(self)
        self.ports = goal_ports.Ports(
            self.open_read, self._write, switch=Switch(self), scope=self.scope, pulse=Pulse(self),
            method=self.method, legacy=Legacy(self), chat=Chat(self), evidence=Evidence(self),
            engines=Engines(self), pick=say, tz=localefmt.tz, now=lambda: time.time(),
            current_turn=lambda: current_turn(_BRAIN.get()), turn_alive=turn_alive,
            calls_left=lambda conn, wanted: RS._under_ceiling(conn, wanted), notify=self._notify,
            outcome=self._outcome, process_mark=PROCESS,
            event=lambda name, data: HOST.event(_TRACE.get(), name, data))
        self.service = GoalService(self.ports)
        self.heart = GoalHeart(
            self.book, self.notices, self.registry, self._work, self._settle, self._measure, self._stop,
            self._keep, lambda message: HOST.send(message), self._release_rounds, folder_opens,
            lambda: ROUND_SECONDS)

    current_wake = staticmethod(_WAKE.get)
    calling_brain = staticmethod(_BRAIN.get)

    @staticmethod
    def _new_key(brain, slug, agent_key):
        for listener in list(RS.AGENT_KEY_HOOKS):
            listener(brain, slug, agent_key)

    # -- the store

    def _write(self):
        db = self.db()
        return db._Tx(db)

    @contextmanager
    def open_read(self):
        if not self.exists():
            yield None
            return
        with self.db()._reader() as conn:
            yield conn

    def prepare(self, conn):
        """Tables of every unit but the wake book, on the connection that is opening the store."""
        ensure_schema(conn)
        self.registry.prepare(conn)
        self.notices.prepare(conn)

    def shelf(self):
        return self._evidence or HOST.evidence()

    def engine_factory(self):
        return self._engine_factory or HOST.engine_factory

    def deps(self, brain):
        """What the permission and trial parts ask for."""
        return R.GoalDeps(engine_factory=self.engine_factory(), store=self.db(),
                          principal=principal(brain), brain_root=brain, evidence=self.shelf(), units=self)

    def chat_session(self, session_id):
        """A stored chat session as {id, brain, slug, opened_at}, or None."""
        import naota_core

        store = HOST.sessions()
        row = store.get_session(session_id) if store and session_id else None
        if not row:
            return None
        channel = str(row.get("channel") or "")
        slug = naota_core.SLUG if naota_core.is_core_channel(channel) else (
            channel[len("agent:"):] if channel.startswith("agent:") else "")
        return {"id": str(session_id), "brain": HOST.brain_key(row.get("brain") or ""), "slug": slug,
                "opened_at": row.get("created_at") or 0}

    def owner_call(self, goal, work, *args):
        """Run a command of the older parts, turning its refusals into answers of the page."""
        try:
            return work(*args)
        except RS.ScopeError as error:
            raise GoalRefused("not_found", say("Không tìm thấy mục tiêu này.", "This goal was not found."),
                              http=404) from error
        except RS.ConflictError as error:
            raise GoalRefused("stale", say(
                "Mục tiêu đã đổi, bạn xem lại thẻ mới nhé.",
                "The goal has changed, please look at the new card."), http=409,
                goal=self.service.cards.get(goal["brain_id"], goal["id"])) from error
        except R.GoalRejected as error:
            raise GoalRefused("bad_request", str(error), http=400) from error
        except PermissionError as error:
            raise GoalRefused("not_owner", str(error), http=403, reason="not_owner") from error

    # -- notices

    def _record_of(self, goal_id):
        with self.open_read() as conn:
            row = self.db()._goal_by_id(conn, goal_id) if conn else None
            return self.db()._record(conn, row) if row else None

    def _describe(self, goal_id):
        goal = self._record_of(goal_id)
        return goal and {"understanding": goal.understanding, "quote": goal.relevant_quote,
                         "deliverable": R._deliverable_rel(goal), "criteria_count": len(goal.criteria)}

    def _style(self, brain, agent_key, kind):
        return L.presentation_for(kind, self.db().presentation(brain, agent_key))

    @staticmethod
    def _receipt(session_id, report, goal_id):
        store = HOST.sessions()
        return store.report_receipt(session_id, report, goal_id) if store else None

    def _method_sentence(self, goal_id, payload):
        goal = self._record_of(goal_id)
        return R._method_changed_text(goal, payload, goal.understanding or goal.relevant_quote or goal.id)

    def _notify(self, conn, goal, kind, key, data):
        self.notices.post(goal["id"], kind, data, key, goal["revision"], conn)

    def _outcome(self, goal_id, revision, met, agent_key, context):
        agent = self.db().agent_any(agent_key)
        if not agent or agent["status"] != "active" or not agent["enabled"]:
            return      # an assistant with Auto off is not scored
        agent_pulse.record_objective(self.db(), goal_id=goal_id, revision=revision, passed=bool(met),
                                     agents={agent_key: 1.0}, context_ref=context)

    # -- shared transactions

    def _unused(self, conn, goal_id, rows):
        by = conn.execute("SELECT settled_by FROM wake_reasons WHERE id=?",
                          (rows[0]["id"],)).fetchone()[0]
        self.db()._settle_learning_reasons(conn, goal_id, [r["id"] for r in rows], by, time.time())

    def _sync_rights(self, conn, goal_id):
        db = self.db()
        goal = db._goal_by_id(conn, goal_id)
        db._scope_sync(conn, goal, goal["revision"], db._frame(conn, goal_id, goal["revision"]),
                       time.time(), "owner:owner")

    def _release_rounds(self, conn, goal_id):
        self.db()._close_goal_holds(conn, goal_id, "goal_closed", time.time())

    # -- the beat

    def _set_right(self, wake):
        """Before a goal is looked at: is its assistant's file still there, and has a dead process left a
        published copy unadopted or a held call loose?"""
        goal_id, brain = wake["goal_id"], wake["brain_id"]
        key = self.registry.goal_owner(goal_id)
        if key:
            self.registry.gate(brain, key)
        goal = self.service.store.get(goal_id, brain)
        if goal and goal["status"] == "active":
            self.scope.adopt_leftovers(goal)
            self.db().reconcile_holds(principal(brain), goal_id)

    async def run(self, wake, kind="work"):
        await asyncio.to_thread(self._set_right, wake)
        mark = _WAKE.set(wake)
        try:
            return await self.service.wake(wake["goal_id"], kind)
        finally:
            _WAKE.reset(mark)

    async def _work(self, wake):
        await self.run(wake)

    async def _settle(self, wake):
        await self.run(wake, "settle")

    def _measure(self, goal_id, brain):
        goal = self.service.store.get(goal_id, brain)
        guards = self.service.guards(goal) if goal else []
        verdicts = {g["verdict"] for g in guards}
        status = "broken" if "triggered" in verdicts else "unknown" if "unknown" in verdicts else "ok"
        return {"status": status, "guards": guards}

    def _stop(self, goal_id, brain, measured):
        step = self.service.step
        with self._write() as conn:
            goal = self.service.store.load(conn, goal_id, brain)
            if goal and goal["status"] == "active":
                stop = step.guard_stop(goal, measured["guards"])
                if stop:
                    step.apply(conn, goal, stop)

    def _keep(self, goal_id, brain, measured):
        with self._write() as conn:
            goal = self.service.store.load(conn, goal_id, brain)
            if goal:
                seen = {"goal_id": goal_id, "revision": goal["revision"], "verdict": "unknown",
                        "guards": measured["guards"], "evaluated_at": time.time(),
                        "evaluator": "guard-watch"}
                conn.execute(
                    "INSERT INTO assessments(goal_id,revision,verdict,payload_json,created_at) "
                    "VALUES(?,?,'unknown',?,?)",
                    (goal_id, goal["revision"], json.dumps(seen, ensure_ascii=False), time.time()))


# The units the running server uses: the shared store, opened by the first one that needs it.
_SERVER = []


def server_units():
    if not _SERVER:
        _SERVER.append(Units(lambda: HOST.open_store(), lambda: RS._default_db_path().is_file()))
    return _SERVER[0]


def store_error(refused):
    """A refusal of the registry as the exception the older callers catch."""
    kinds = {NOT_OWNER: PermissionError, NOT_FOUND: RS.ScopeError, CHANGED: RS.ConflictError,
             AGENT_STATE: RS.AgentStateError}
    return kinds.get(refused.kind, RS.AgentStateError)(refused.code)
