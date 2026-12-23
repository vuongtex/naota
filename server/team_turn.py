"""One turn of one team member: admission, waiting, running, accepting, accounting."""

import asyncio
import contextlib
import inspect
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import team_directives as directives
from team_context import HISTORY, ContextBuilder
from team_engine import Answer, ModelRunner, slot_limits, timeout_s
from team_kit import log, sha_text
from team_turn_store import LEASE_S, TurnStore

HEAD_POLL_S, LINE_POLL_S = 1, 5
HELD_LESSONS = 5
OTHERS_SHOWN = 3
NOT_OWNER_JOB = ("leader:", "pulse:", "mandate:")
LEARN_LINE = re.compile(r"^[ \t>*-]*NAOTA_(?:LESSON|RULE)\b.*$\n?", re.MULTILINE)


@dataclass
class TurnRequest:
    team_id: str
    agent_key: str
    role: str
    instruction: Any  # text, or a function called once the assistant is free
    query: str = ""  # the request in its own words, for skills and memories
    message_ids: list = field(default_factory=list)
    reply_to: Any = None
    task: Any = None
    step: Any = None
    once_key: str = ""
    owner_asked: bool = False  # answering a message the owner wrote
    turn_id: Any = None
    effects: Any = None  # before_post(result) and after_post(result), inside the shared lock
    still_mine: Any = None  # does this process still own the job
    on_start: Any = None  # (provider, model)
    on_wait: Any = None  # (holder row)
    on_answer: Any = None  # () the moment a usable answer exists
    result: Any = None

    @property
    def with_tools(self):
        return self.role in directives.TOOL_ROLES and bool(self.task)

    @property
    def task_id(self):
        return self.task["id"] if self.task else None

    @property
    def step_id(self):
        return self.step["step_id"] if self.step else None


@dataclass
class TurnResult:
    turn_id: str
    status: str = "error"
    reason: str = ""  # which cap, why the lease was lost, or gate_model: this model cannot ask the owner
    cap: Any = None  # the number of that cap
    applied: bool = False
    message_id: Any = None
    text: str = ""
    sha: str = ""
    ops: list = field(default_factory=list)
    bad_blocks: int = 0
    report: Any = None
    notes: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    gate_report: Any = None
    kind: str = ""  # timeout, auth, internal or empty
    error: str = ""
    touched: bool = False
    provider: str = ""
    model: str = ""
    tools: Any = 0
    limit: Any = None
    authority_id: Any = None
    spent: Any = None  # numbers of the last model call that reported any


class Veto(Exception):
    """The turn stopped being wanted right before the model was called."""


class TurnService:
    def __init__(self, kit):
        self.kit, self.ports = kit, kit.ports
        self.store = TurnStore(kit)
        self.runner = ModelRunner(kit)
        self.context = ContextBuilder(kit)
        self._lines, self._typing = {}, {}
        self.keep_every_s = LEASE_S / 3

    async def run(self, req):
        kit = self.kit
        kit.bind()
        # Join the queue before the first wait, so a slow store cannot reorder arrivals.
        line, ticket = self._lines.setdefault(req.agent_key, {}).setdefault(req.team_id, []), asyncio.Event()
        line.append(ticket)
        try:
            return await self._run(req, line, ticket)
        finally:
            self._leave_line(line, ticket)

    async def _run(self, req, line, ticket):
        kit = self.kit
        req.turn_id = req.turn_id or await kit.io(kit.process.turn_id)
        result = req.result = TurnResult(req.turn_id)
        answer, held = Answer(), False
        try:
            admitted = await kit.io(self._admit, req, result)
            if not admitted:
                return result
            held = True
            result.status = await self._wait_free(req, result, line, ticket)
            if result.status:
                return result
            lost = {}
            keeper = asyncio.get_running_loop().create_task(self._keep(req, lost))
            try:
                answer = await self._model(req, result, admitted, lost)
                if not answer.ok:
                    result.status = "error"
                else:
                    await kit.io(self._commit, req, result, admitted, lost)
                    await kit.io(self._announce, req, result)
            finally:
                keeper.cancel()
        except Veto as veto:
            result.status, result.touched = str(veto), False
        except asyncio.CancelledError:
            if not answer.ok:
                answer = result.spent or answer
            answer.cut = True
            raise
        except Exception as exc:
            log.exception("team turn failed")
            result.status, result.applied, result.kind, result.error = "error", False, "internal", str(exc) or type(exc).__name__
        finally:
            await kit.io(self._close, req, result, answer, held)
        return result

    # may it run

    def _admit(self, req, result):
        """(team, agent, members) when a place was taken; otherwise the result says why not."""
        ports, kit = self.ports, self.kit
        with kit.lock:
            result.status = self._no_longer(req, result, touched=False)
            if result.status:
                return None
            team, agent = ports.teams.get(req.team_id), ports.agents.get(req.agent_key)
            limits = ports.teams.limits(req.team_id, req.agent_key)
            leader = req.role in directives.LEADER_ROLES and team.get("leader_key") == req.agent_key
            caps = {"task_turns": self.task_cap(team, req.task, limits) if req.task else None, "daily_turns": limits.get("daily_turns")}
            cap, result.authority_id = self.store.reserve(
                req.turn_id, req.team_id, req.agent_key, req.role, req.task_id, req.step_id,
                task_cap=caps["task_turns"], day_cap=caps["daily_turns"], day_start=kit.day_start(), leader=leader)
        if cap:
            result.status, result.reason, result.cap = "cap", cap, caps[cap]
            return None
        if ports.ledger:
            try:
                room = ports.ledger.reserve(req.turn_id, req.team_id, req.agent_key, kit.now())
            except Exception as exc:
                log.warning("server turn ledger failed: %s", exc)
                # Unknown whether a ceiling is set counts as set: silently passing it costs the owner money.
                room = None if kit.quiet("ledger", "capped", default=True) else True
            if not room:
                self.store.refund(req.turn_id)
                if room is None:
                    result.status, result.kind, result.error = "error", "internal", kit.say("ceiling_unknown")
                else:
                    result.status, result.reason = "cap", "server_ceiling"
                return None
        return team, dict(agent, key=req.agent_key), ports.teams.members(req.team_id)

    def task_cap(self, team, task, limits=None):
        """The turn limit in force for a job, None when unlimited."""
        teams = self.ports.teams
        limits = limits or teams.limits(team["id"])
        quality = team.get("quality") or {}
        by_owner = task.get("created_by") in ("owner", "user") and not str(task.get("source_ref") or "").startswith(NOT_OWNER_JOB)
        if quality.get("enabled") and quality.get("mode") == "observe" and by_owner:
            if "task_turns" not in teams.caps_reset_since(team["id"], quality.get("chosen_at") or 0):
                return teams.authority_cap(team["id"], "task_turns")
        return limits.get("task_turns")

    def _no_longer(self, req, result, touched, lost=None):
        """Why the turn is not wanted any more, or an empty string."""
        ports = self.ports
        team = ports.teams.get(req.team_id)
        if not team or not ports.teams.is_member(req.team_id, req.agent_key) or not ports.agents.get(req.agent_key):
            return "member_left"
        if req.task:
            task = ports.jobs.get(req.task_id)
            if not task or task["status"] == "cancelled":
                return "late_cancelled"
            if req.still_mine and not req.still_mine():
                if task["status"] != "team_running":
                    return "late"
                result.reason = "job_lost"
                return "lease_lost"
            if task["status"] != "team_running":
                return "late"
            if req.step and task.get("team_rev") != req.step["job_revision"]:
                return "old_revision"
        elif not touched and team.get("status") != "active":
            return "team_paused"
        if req.role in directives.LEADER_ROLES and team.get("leader_key") != req.agent_key:
            return "leader_changed"
        if lost:
            result.reason = lost["why"]
            return "lease_lost"
        return ""

    # one assistant, one turn at a time

    @staticmethod
    def _leave_line(line, ticket):
        if ticket in line:
            line.remove(ticket)
            if line:
                line[0].set()

    async def _wait_free(self, req, result, line, me):
        """Wait for the assistant, first come first served. Returns "" once held, else the outcome."""
        kit, outside_since = self.kit, None
        while True:
            me.clear()
            row = {"team_id": req.team_id, "whole": False}
            if line[0] is me:
                row = await kit.io(self.store.take, req.agent_key, req.team_id, req.turn_id)
                if row is None:
                    return ""
            await call(req.on_wait, row)
            pause = HEAD_POLL_S if line[0] is me else LINE_POLL_S
            if row["whole"]:
                outside_since = outside_since or time.monotonic()
                limits = await kit.io(self.ports.teams.limits, req.team_id, req.agent_key)
                left = (limits.get("busy_wait_s") or 0) - (time.monotonic() - outside_since)
                if left <= 0:
                    return "busy_long"
                pause = min(pause, left)
            else:
                outside_since = None
            gone = await kit.io(self._no_longer, req, result, False)
            if gone:
                return gone
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(me.wait(), pause)

    def _wake_lines(self, agent_key):
        for line in self._lines.get(agent_key, {}).values():
            if line:
                line[0].set()

    async def _keep(self, req, lost):
        """Renew the hold; only a rival or a whole lease without one success counts as lost."""
        last = self.kit.now()
        while not lost:
            await asyncio.sleep(self.keep_every_s)
            try:
                if await self.kit.io(self.store.renew, req.agent_key, req.team_id, req.turn_id):
                    last = self.kit.now()
                else:
                    lost["why"] = "busy_taken"
            except Exception as exc:
                log.warning("renewing a team hold failed: %s", exc)
                if self.kit.now() - last >= LEASE_S:
                    lost["why"] = "store_error"

    def hold_agent(self, agent_key, team_id, turn_id):
        """For an assistant looking around or reviewing itself: hold it in every team, only if free now."""
        return self.store.take(agent_key, team_id, turn_id, whole=True) is None

    def release_agent(self, agent_key, team_id, turn_id):
        self.store.release(agent_key, team_id, turn_id, whole=True)
        self.kit.on_loop(self._wake_lines, agent_key)

    # the model

    async def _model(self, req, result, admitted, lost):
        kit, ports = self.kit, self.ports
        team, agent, members = admitted
        with_tools = req.with_tools
        choice = await kit.io(self.runner.choose, agent, with_tools)
        result.provider, result.model = choice.provider, choice.model
        tools, box = None, f"team:{req.team_id}:{req.agent_key}"
        system, prompt, peer_notes = await kit.io(self.context.build, team, agent, members, req, result.authority_id)
        req.peer_notes = peer_notes
        opened = {}

        def spent(numbers):
            result.spent = numbers
        try:
            if with_tools:
                try:
                    tools = await kit.io(self._workplace, team, req, choice, opened)
                except Exception as exc:
                    result.error = str(exc)
                    return Answer()
                tools["steerable"] = bool(ports.steer and await kit.io(kit.quiet, "steer", "accepts", choice.provider))

            async def started(provider, model):
                if not result.touched:
                    gone = await kit.io(self._enter, req, result, provider, model, lost)
                    if gone:
                        raise Veto(gone)
                    result.touched = True
                    if tools and tools["steerable"]:
                        await kit.io(kit.quiet, "steer", "open", box, req.turn_id, lambda texts: self.on_steered(req.team_id, req.agent_key, texts))
                    self._set_typing(req, {"agent_key": req.agent_key, "role": req.role, "engine_at": kit.now()})
                await call(req.on_start, provider, model)

            def scope():
                facts = {"team_id": req.team_id, "agent_key": req.agent_key, "task_id": req.task_id, "step_id": req.step_id,
                         "turn_id": req.turn_id, "gate_id": opened.get("gate"), "once_key": req.once_key, "brain": team.get("brain")}
                return ports.tool_scope(facts) if ports.tool_scope and tools else contextlib.nullcontext()

            answer = await self.runner.run(
                choice, system, prompt, req.turn_id, tools=tools, timeout=timeout_s(req.role in directives.REPLY_ROLES),
                on_start=started, on_end=lambda a: a.ok and req.on_answer and req.on_answer(), scope=scope, on_spent=spent,
                record={"team_id": req.team_id, "agent_key": req.agent_key, "role": req.role, "task_id": req.task_id,
                        "step_id": req.step_id, "turn_id": req.turn_id})
        finally:
            self._set_typing(req, None)
            if tools and tools.get("steerable"):
                await kit.io(kit.quiet, "steer", "close", box, req.turn_id)
            if opened.get("gate"):
                result.gate_report = await kit.io(kit.quiet, "gate", "close", opened["gate"])
        result.notes += answer.notes
        result.tools, result.limit, result.kind, result.error = answer.tools, answer.limit, answer.kind, answer.error
        result.text = answer.text
        return answer

    def on_steered(self, team_id, agent_key, texts):
        """A running step has read these relayed messages; the reply side replaces this."""

    def _workplace(self, team, req, choice, opened):
        """Working folder and gate of a step with tools; raises with a reason the owner can read."""
        kit, gate = self.kit, self.ports.gate
        brain, pinned = Path(team["brain"]), team.get("folder")
        pinned = Path(pinned) if pinned and Path(pinned).is_dir() else None
        cwd, gated = pinned or brain, team.get("authority") == "gated"
        if gated:
            can, why = gate.can_gate(choice.provider) if gate else (False, kit.say("gate_nobody"))
            if not can:
                others = ", ".join(list(gate.usable() or ())[:OTHERS_SHOWN]) if gate else ""
                req.result.reason = "gate_model"
                raise RuntimeError(kit.say("gate_ask_others" if others else "gate_ask_none", name=kit.name_or_gone(req.agent_key),
                                           used=self.runner.shown(choice.provider, choice.model), why=why, others=others))
            if choice.provider == "openai-oauth" and not pinned:
                # Codex reads settings from its folder; keep an approved step away from the brain's own.
                cwd = brain / "teams" / Path(req.team_id).name
                cwd.mkdir(parents=True, exist_ok=True)
            try:
                opened["gate"] = gate.open(team, req.task, req.step, req.turn_id)
            except Exception as exc:
                raise RuntimeError(kit.say("gate_failed", why=exc)) from exc
            if not opened["gate"]:
                raise RuntimeError(kit.say("gate_failed", why=kit.say("gate_nobody")))
        return {"cwd": str(cwd), "brain": str(brain), "folder_key": str(pinned or brain), "gate_id": opened.get("gate")}

    def _enter(self, req, result, provider, model, lost):
        with self.kit.lock:
            gone = self._no_longer(req, result, False, lost)
            if gone:
                return gone
            at = self.store.start(req.turn_id, provider, model)
        self.kit.quiet("ledger", "mark", req.turn_id, at)
        return ""

    def _set_typing(self, req, entry):
        rows = self._typing.setdefault(req.team_id, {})
        if entry:
            rows[req.turn_id] = entry
        elif rows.pop(req.turn_id, None) is None:
            return
        self.kit.push({"type": "team_typing", "team_id": req.team_id, "typing": self.typing(req.team_id)})

    # accepting the answer

    def _commit(self, req, result, admitted, lost):
        """Judge, post and apply in one go, under the lock the owner's changes also take."""
        kit, ports, agent = self.kit, self.ports, admitted[1]
        raw = result.text
        result.sha = sha_text(raw)
        clean, ops, result.bad_blocks = directives.split_blocks(raw)
        clean, learned, rules = self._learned(clean)
        with kit.lock:
            gone = self._no_longer(req, result, True, lost)
            allowed, gate_notes = directives.gate_ops(ops, req.role, req.turn_id, admin=result.authority_id is not None,
                                                      judge=ports.judge is not None)
            result.notes += [kit.say(key, **slots) for key, slots in gate_notes]
            if result.bad_blocks:
                result.notes.append(kit.say("bad_block"))
            if gone and ops:
                result.notes.append(kit.say("ops_not_applied"))
            result.status, result.applied = gone or "done", not gone
            result.ops = [] if gone else self._name_peers(req, result, allowed)
            result.report = directives.read_report(allowed)
            result.text = clean or kit.say("blocks_only")
            result.meta = {"role": req.role, "turn_id": req.turn_id, "sha": result.sha, "malformed_directives": result.bad_blocks}
            if req.task:
                result.meta["revision"] = (req.step or {}).get("job_revision") or req.task.get("team_rev")
            if result.report:
                result.meta["report"] = result.report
            if not gone and req.effects:
                req.effects.before_post(result)
            if gone:
                self._hold_back(result, learned)
            result.meta.update(status=result.status, applied=result.applied, notes=list(result.notes))
            result.message_id = kit.post(req.team_id, "agent", result.text, req.agent_key, req.reply_to, req.task_id, req.step_id,
                                         dict(result.meta), f"turn:{req.turn_id}")
            before = dict(result.meta, notes=list(result.notes))
            try:
                kept = False
                if not gone and req.effects:
                    verdict = req.effects.after_post(result)
                    if verdict == "kept":  # a good answer the job did not take: its lessons wait on the message
                        kept, result.applied = True, False
                    elif verdict:
                        result.status, result.applied, result.meta["superseded"] = verdict, False, True
                if result.applied:
                    self._learn(req, result, agent, learned, rules)
                elif not gone:
                    self._hold_back(result, learned)
                self._social(req, result, allowed, live=result.applied or kept)
            except BaseException:
                kit.patch_message(req.team_id, result.message_id, {"applied": False, "status": "error"})
                raise
            result.meta.update(status=result.status, applied=result.applied, notes=list(result.notes))
            changed = {k: v for k, v in result.meta.items() if before.get(k) != v}
            if changed:
                kit.patch_message(req.team_id, result.message_id, changed)

    def _name_peers(self, req, result, ops):
        """Turn the person each `ask_peer` names into a member's key; drop those that name nobody else."""
        kept = []
        for op in ops:
            if op["op"] == "ask_peer":
                who = directives.text_of(op.get("agent_key"), 200) or directives.text_of(op.get("agent"), 200)
                key = self.kit.find_member(req.team_id, who)
                if not key or key == req.agent_key:
                    result.notes.append(self.kit.say("ask_peer_self") if key else self.kit.say("ask_peer_gone", who=who[:60] or "?"))
                    continue
                op = dict(op, agent_key=key)
            kept.append(op)
        return kept

    def _hold_back(self, result, learned):
        if learned:
            result.meta["held_lessons"] = learned[:HELD_LESSONS]
        if result.status == "lease_lost":
            result.meta["lease_lost"] = result.reason

    def _learned(self, text):
        found = self.kit.quiet("lessons", "extract", text)
        clean, learned, rules = found or (text, [], [])
        return re.sub(r"\n{3,}", "\n\n", LEARN_LINE.sub("", clean)).strip(), list(learned), list(rules)

    def _learn(self, req, result, agent, learned, rules):
        """Write this turn's lessons once, and only for the profile that really ran."""
        kit, port = self.kit, self.ports.lessons
        if not port or not (learned or rules):
            return
        now = self.ports.agents.get(req.agent_key)
        if not now or now.get("slug") != agent.get("slug") or not self.store.commit_lessons(req.turn_id):
            return
        try:
            facts = {"agent_key": req.agent_key, "slug": agent.get("slug"), "team_id": req.team_id, "turn_id": req.turn_id,
                     "task_id": req.task_id, "step_id": req.step_id, "message_id": result.message_id}
            by_owner = req.role in directives.REPLY_ROLES and req.owner_asked
            rules = rules if by_owner else [r for r in rules if port.has_evidence(r, facts)]
            if learned or rules:
                port.save(learned, rules, facts)
        except Exception as exc:
            log.warning("saving team lessons failed: %s", exc)
            self.store.undo_commit(req.turn_id)
            result.notes.append(kit.say("lesson_failed"))

    def _social(self, req, result, ops, live):
        """Reactions, peer notes and the leader's own powers."""
        kit, port = self.kit, self.ports.feedback
        for op in ops:
            if op["op"] not in ("react", "peer_feedback") or (op["op"] == "react" and not live):
                continue
            target = self._target(req, op)
            if not target:
                result.notes.append(kit.say("op_bad_target", op=op["op"]))
                continue
            facts = {"team_id": req.team_id, "agent_key": req.agent_key, "to": target.get("author_ref"), "message_id": target["id"],
                     "turn_id": req.turn_id, "nonce": op["nonce"]}
            try:
                if op["op"] == "react":
                    reasons = [directives.text_of(r, 200) for r in op["reasons"]] if isinstance(op.get("reasons"), list) else []
                    port.react(facts, directives.text_of(op.get("value"), 40), [r for r in reasons if r],
                               directives.text_of(op.get("comment"), 1000))
                else:
                    port.peer_note(facts, directives.text_of(op.get("note"), 1000), live)
            except Exception as exc:
                log.warning("team %s failed: %s", op["op"], exc)
                # A ValueError is a refusal written for people; anything else is an accident.
                words = str(exc).strip() if isinstance(exc, ValueError) else ""
                result.notes.append(words or kit.say("op_failed", op=op["op"]))
        admin = [op for op in ops if op.get("admin")]
        if live and admin:
            said = kit.quiet("leader_ops", "run", req.team_id, req.agent_key, req.turn_id, result.authority_id, admin)
            result.notes += [str(note) for note in said] if said is not None else [
                kit.say("op_failed", op=", ".join(dict.fromkeys(op["op"] for op in admin)))]

    def _target(self, req, op):
        try:
            message = self.ports.sessions.get(int(op.get("message_id")))
        except (TypeError, ValueError, OverflowError):
            return None
        team = self.ports.teams.get(req.team_id)
        if not self.ports.feedback or not message or message.get("session_id") != team["session_id"]:
            return None
        if message.get("author_ref") == req.agent_key or (op["op"] == "peer_feedback" and message.get("author_kind") != "agent"):
            return None
        return message

    def _announce(self, req, result):
        kit = self.kit
        if result.applied and getattr(req, "peer_notes", None):
            kit.quiet("context", "notes_delivered", req.agent_key, req.team_id, req.peer_notes, req.turn_id)
        asks = list(dict.fromkeys(op["agent_key"] for op in result.ops if op["op"] == "ask_peer"))
        kit.quiet("judge", "posted", {
            "team_id": req.team_id, "message_id": result.message_id, "agent_key": req.agent_key, "role": req.role,
            "task_id": req.task_id, "step_id": req.step_id, "reply_to": req.reply_to, "applied": result.applied, "asks": asks})

    # the books

    def _close(self, req, result, answer, held):
        """Settle or refund once, then free the assistant."""
        kit = self.kit
        try:
            if held and result.touched:
                status = "ok" if answer.ok else "interrupted" if answer.cut else "error"
                if self.store.settle(req.turn_id, status, answer.tokens_in, answer.tokens_out, answer.cost_usd):
                    kit.quiet("ledger", "settle", req.turn_id, status)
                    kit.quiet("lessons", "log_run", {
                        "agent_key": req.agent_key, "team_id": req.team_id, "role": req.role, "task_id": req.task_id, "turn_id": req.turn_id,
                        "status": status, "message_id": result.message_id, "error": result.error})
            elif self.store.refund(req.turn_id, never_called=True):
                kit.quiet("ledger", "refund", req.turn_id)
        except Exception as exc:  # recovery and reconciliation settle what is left open
            log.warning("closing a team turn failed: %s", exc)
        finally:
            if held:
                kit.attempt(self.store.release, req.agent_key, req.team_id, req.turn_id)
                kit.on_loop(self._wake_lines, req.agent_key)

    def clean_old(self):
        """After a restart: refund, settle and free whatever dead processes left."""
        kit, alive = self.kit, {}

        def dead(turn_id):
            token = str(turn_id)[:11]
            if token not in alive:
                alive[token] = kit.process.turn_alive(turn_id)
            return not alive[token]

        for turn in self.store.open_turns():
            if not dead(turn["turn_id"]):
                continue
            if turn["engine_at"] is None and turn["status"] == "reserved":
                if self.store.refund(turn["turn_id"]):
                    kit.quiet("ledger", "refund", turn["turn_id"])
            elif self.store.settle(turn["turn_id"], "interrupted", turn["tokens_in"], turn["tokens_out"], turn["cost_usd"]):
                kit.quiet("ledger", "settle", turn["turn_id"], "interrupted")
        if kit.db.exists():
            self.store.free_dead_holds(dead)

    # questions from other units

    def usage_today(self, team_id):
        return {"today": self.store.used_today(team_id, self.kit.day_start()),
                "cap": self.ports.teams.limits(team_id).get("daily_turns")}

    def typing(self, team_id):
        return list(self._typing.get(team_id, {}).values())

    def busy_elsewhere(self, team_id, members):
        """{agent key: team id} for members whose holder really stops them from working in this team."""
        holds, found = self.store.holds(), {}
        for member in members:
            for row in holds.get(member["agent_key"], ()):
                if row["whole"]:
                    found[member["agent_key"]] = row["team_id"]
        return found

    def agent_busy(self, agent_key):
        return agent_key in self.store.holds()

    def busy_agents(self):
        return sorted(self.store.holds())

    def limits(self):
        """The real numbers behind the owner's table of limits."""
        return {"slots": slot_limits(), "lease_s": LEASE_S, "history": HISTORY, "admin_ops": directives.ADMIN_MAX,
                "turn_timeout_s": timeout_s(True), "step_timeout_s": timeout_s(False)}


async def call(fn, *args):
    """Tell the caller something; a broken listener never costs the turn."""
    if fn:
        try:
            told = fn(*args)
            if inspect.isawaitable(told):
                await told
        except Exception as exc:
            log.warning("team turn listener failed: %s", exc)
