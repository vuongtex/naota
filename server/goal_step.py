"""One wake of a goal: at most one piece of work, judged by the machine, never by the model.

`Step.wake` runs its body in a task of its own. Cancelling the caller only sets a flag and stops the
model; the body then settles its books, and only after that does the cancellation go on.
"""
import asyncio
import logging
import os
import secrets

import goal_check
import goal_engine
import goal_prompt
from goal_check import Files
from goal_store import insert, one, rows
from goal_text import dumps, loads
from goal_work import NotOpened

log = logging.getLogger("naota.goals")
HANDOFF_WAIT = 30
PREPARE_WAIT = GUARD_WAIT = DRIFT_FIRST = 600
AGENT_WAIT = 3600
DRIFT_LAST = 86_400
MACHINE_BLOCKS = ("engine_blocked", "engine_build")
OWNER_BLOCKS = MACHINE_BLOCKS + ("budget",)          # only a turn, a result or the owner ends these
RESTING = ("human_confirmation", "discovery_done", "stalled")
AGENT_BLOCKS = ("agent_off", "agent_missing", "agent_retired", "agent_unknown")


def drift_delay(age):
    """Look again after as long as it has already lasted: often at first, then once a day."""
    return min(max(age, DRIFT_FIRST), DRIFT_LAST)


class _Run:
    """What a cancellation has to reach."""

    def __init__(self):
        self.cancelled, self.model = False, None

    def cancel(self):
        self.cancelled = True
        if self.model:
            self.model.cancel()


def _stop(why, state="", reason="", **more):
    """A reason not to act. state '' leaves the goal's state alone. more: code + wait (come back),
    lost (guard watching ends), clear (drop every schedule), notify (kind, key, data)."""
    return dict({"why": why, "state": state, "reason": reason, "code": "", "wait": None, "lost": False,
                 "clear": False, "notify": None}, **more)


class Step:
    def __init__(self, ports, store, work, service=None):
        self.p, self.store, self.work, self.service = ports, store, work, service

    # ------------------------------------------------------------ may Naota act now?

    def standing(self, conn, goal, files, version=None, own_turn=False):
        """None when the goal may act, else the stop. `version`: the assistant's switch as it was
        when this wake began."""
        if goal["status"] != "active":
            return _stop("closed")
        if goal["paused"]:
            return _stop("paused", "paused")
        if not goal["agent_key"]:
            return _stop("unassigned", "blocked", "unassigned", lost=True)
        code, now = self.p.switch.gate(goal["brain_id"], goal["agent_key"])
        if code:
            return _stop(code, "blocked", code, code="agent_recheck", wait=AGENT_WAIT, lost=True)
        if version is not None and now != version:
            return _stop("agent_changed", code="agent_changed", wait=0)
        if goal["run_state"] == "blocked" and goal["block_reason"] == "guard":
            return _stop("guard")                       # only the owner reopens this
        if goal_check.fit(conn, goal) == "rejected":
            return _stop("fit_rejected", "waiting", "fit_rejected")
        if self.p.legacy.needs_review(conn, goal["id"]):
            return _stop("review_pending", "waiting", "review_pending")
        if not own_turn and self.chat_running(conn, goal):
            return _stop("handoff", "waiting", "handoff", code="handoff_wait", wait=HANDOFF_WAIT)
        stop = self.guard_stop(goal, goal_check.judge_guards(goal["frame"], files, self.p.pick))
        if stop:
            return stop
        if goal["path"]:
            code = self.p.scope.standing(conn, goal)
            if code:
                return _stop(code, "blocked", code)
            if self.p.scope.settling(conn, goal):
                return _stop("publish_settling", "waiting", "publish_settling")
        return None

    def guard_stop(self, goal, guards):
        """A guard that no longer holds blocks for good; one that cannot be read is not "fine"."""
        bad = [g for g in guards if g["verdict"] == "triggered"]
        if bad:
            return _stop("guard", "blocked", "guard", clear=True, notify=(
                "goal.guard", "guard:%d" % goal["revision"],
                {"guards": [g["description"] for g in bad]}))
        dark = [g for g in guards if g["verdict"] == "unknown"]
        if dark:
            return _stop("guard_unknown", "blocked", "guard_unknown", code="guard_recheck",
                         wait=GUARD_WAIT, notify=self.blocked_note(goal, "guard_unknown", "; ".join(
                             "%s (%s)" % (g["description"], g["reason"]) for g in dark)))
        return None

    @staticmethod
    def blocked_note(goal, code, detail="", final=False):
        data = {"code": code, "detail": detail}
        if final:
            data["final"] = True
        return "goal.blocked", "blocked:%s:%d" % (code, goal["revision"]), data

    def chat_running(self, conn, goal):
        """Is the chat turn that last created or revised this goal still at work?"""
        row = one(conn, "SELECT message_ref, owner, status FROM handoffs WHERE goal_id = ? "
                        "ORDER BY revision DESC LIMIT 1", (goal["id"],))
        return bool(row and row["status"] != "done" and row["owner"] == self.p.process_mark
                    and self.p.turn_alive(row["message_ref"]))

    def end_dead_handoff(self, conn, goal):
        """The chat turn is over without handing the goal on: background work takes it."""
        row = one(conn, "SELECT message_ref FROM handoffs WHERE goal_id = ? AND revision = ? "
                        "AND status = 'pending'", (goal["id"], goal["revision"]))
        if row:
            conn.execute("UPDATE handoffs SET status = 'expired', updated_at = ? WHERE goal_id = ? "
                         "AND revision = ?", (self.p.now(), goal["id"], goal["revision"]))
            if goal["path"]:
                self.p.scope.seal(conn, goal, row["message_ref"])

    # ------------------------------------------------------------ writing down where a goal stands

    def report(self, conn, goal, note):
        kind, key, data = note
        self.p.notify(conn, goal, kind, key, dict(data, revision=goal["revision"]))

    def state(self, conn, goal, run_state, reason=""):
        """Set the state; a paused goal keeps showing that it is paused."""
        if goal["paused"] and reason != "guard":
            run_state, reason = "paused", ""
        changed = self.store.set_state(conn, goal, run_state, reason)
        if changed and reason in RESTING:
            self.p.pulse.rest(conn, goal)
        return changed

    @staticmethod
    def stuck(conn, goal):
        """The code the goal is stuck on until its owner acts, or ''. An assistant that was off for
        a while hides it but does not solve it."""
        if goal["run_state"] != "blocked":
            return ""
        if goal["block_reason"] not in AGENT_BLOCKS:
            return goal["block_reason"] if goal["block_reason"] in OWNER_BLOCKS else ""
        for row in rows(conn, "SELECT kind, payload_json FROM goal_events WHERE goal_id = ? AND "
                              "revision = ? AND kind LIKE 'run.%' ORDER BY id DESC",
                        (goal["id"], goal["revision"])):
            reason = loads(row["payload_json"]).get("reason")
            if row["kind"] != "run.blocked" or reason not in AGENT_BLOCKS:
                return reason if row["kind"] == "run.blocked" and reason in OWNER_BLOCKS else ""
        return ""

    def apply(self, conn, goal, stop, reasons=()):
        """Record a stop: state, report, schedule. Reasons not served wait for the next look."""
        if stop["state"] and not self.state(conn, goal, stop["state"], stop["reason"]):
            return
        if stop["notify"]:
            self.report(conn, goal, stop["notify"])
        if stop["lost"] and goal["frame"]["guards"]:
            self.p.pulse.watch_lost(conn, goal, stop["why"])
        if stop["clear"]:
            self.p.pulse.clear(conn, goal["id"])
        at = None if stop["wait"] is None else self.p.now() + stop["wait"]
        if at is not None:
            self.p.pulse.schedule(conn, goal, stop["code"], at)
        if reasons:
            self.p.pulse.defer(conn, goal["id"], [r["id"] for r in reasons], at)

    def done(self, goal, decision, why="", action_id="", calls=0, met=None, error="", conn=None,
             kind="work"):
        """The answer of a wake, also written in the wake diary."""
        if conn is not None:
            self.p.pulse.log(conn, goal, kind, decision, why, action_id, calls, met, error)
        return {"goal_id": goal["id"], "decision": decision, "why": why, "action_id": action_id,
                "model_calls": calls, "error": error}

    def _stopped(self, goal, stop, reasons=(), action_id="", calls=0):
        with self.p.open_write() as conn:
            if action_id:
                self.p.pulse.close_attempt(conn, goal, action_id, None, held=True)
            self.apply(conn, goal, stop, reasons)
            return self.done(goal, "stop", stop["why"], action_id, calls, conn=conn)

    # ------------------------------------------------------------ the wake

    async def wake(self, goal_id, kind="work"):
        """kind: work, guard (only look at the guards) or settle (finish a decided publish)."""
        run, stopped = _Run(), False
        task = asyncio.ensure_future(self._wake(run, goal_id, kind))
        while not task.done():
            try:
                await asyncio.wait({task})
            except asyncio.CancelledError:
                stopped = True
                run.cancel()
        if stopped:
            if not task.cancelled() and task.exception():
                log.error("goal %s while stopping", goal_id, exc_info=task.exception())
            raise asyncio.CancelledError()
        return task.result()

    def receive(self, goal_id, event):
        """The owner set a time (only the appointment is written), or reacted to a message (nothing)."""
        if event.get("type") != "user_schedule":
            return False
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal_id)
            if not goal or goal["status"] != "active":
                return False
            self.p.pulse.add_reason(conn, goal_id, goal["brain_id"], "user_schedule",
                                    str(event.get("source") or "at:%s" % event["at"]), event["at"],
                                    goal["revision"])
            return True

    async def _wake(self, run, goal_id, kind):
        goal = await asyncio.to_thread(self.store.get, goal_id)
        if not goal:
            return {"goal_id": goal_id, "decision": "gone", "why": "", "model_calls": 0}
        if kind == "settle":
            return await asyncio.to_thread(self._settle, goal)
        if goal["status"] != "active":
            return self.done(goal, "stop", "closed")
        if kind == "guard":
            return await asyncio.to_thread(self._watch, goal)
        holder = "%s:%s" % (self.p.process_mark, secrets.token_hex(4))
        if not await asyncio.to_thread(self.work.take, goal_id, holder):
            return self.done(goal, "busy", "someone else holds this goal")
        try:
            return await self._step(run, goal, holder)
        finally:
            await asyncio.to_thread(self.work.drop, goal_id, holder)

    def _settle(self, goal):
        result = self.p.scope.settle(goal)
        if goal["status"] == "active" and result.get("status") != "uncertain":
            with self.p.open_write() as conn:
                self.p.pulse.schedule(conn, goal, "retry_not_met", self.p.now())
                return self.done(goal, "settled", result.get("status", ""), conn=conn, kind="settle")
        return self.done(goal, "settled", result.get("status", ""))

    def _watch(self, goal):
        """Look at the guards only; this also happens while the goal is paused."""
        code = (self.p.switch.gate(goal["brain_id"], goal["agent_key"])[0] if goal["agent_key"]
                else "unassigned")
        files = Files(self.p.brain_root(goal["brain_id"]))
        guards = goal_check.judge_guards(goal["frame"], files, self.p.pick)
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal["id"])
            if goal["status"] != "active" or not goal["frame"]["guards"]:
                return self.done(goal, "stop", "closed")
            if code:
                self.p.pulse.watch_lost(conn, goal, code)
                return self.done(goal, "stop", code, conn=conn, kind="guard")
            if goal["block_reason"] == "guard":
                return self.done(goal, "stop", "guard")
            stop = self.guard_stop(goal, guards)
            if stop:
                self.apply(conn, goal, stop)
                return self.done(goal, "stop", stop["why"], conn=conn, kind="guard")
            self.p.pulse.sync_watch(conn, goal["id"], goal["brain_id"], True)
            return self.done(goal, "clear", conn=conn, kind="guard")

    async def _step(self, run, goal, holder):
        recovered = await asyncio.to_thread(self.work.recover, goal)
        broken = [action_id for action_id, outcome in recovered if outcome == "interrupted"]
        if broken:
            return await asyncio.to_thread(self._failed, goal, broken[-1], "interrupted", "", 0)
        plan = await asyncio.to_thread(self._look, goal)
        if plan["decision"] not in ("work", "trial") or run.cancelled:
            return plan
        goal, reasons, version = plan["goal"], plan["reasons"], plan["version"]
        if plan["decision"] == "trial":
            run.model = asyncio.ensure_future(self.p.method.run_trial(goal, self.service))
            try:
                calls = (await run.model or {}).get("calls", 0)
            except asyncio.CancelledError:
                return self.done(goal, "trial", "cancelled")
            finally:
                run.model = None
            # What the trial itself asked for must wait for the next wake.
            plan = await asyncio.to_thread(self._look, goal, [reason["id"] for reason in reasons])
            return dict(plan, model_calls=calls)
        return await self._work(run, goal, holder, version, reasons, plan["method"])

    # ------------------------------------------------------------ looking: no model involved

    def _look(self, goal, served=None):
        """Publish what is ready, judge, and either conclude or ask for one piece of work.
        served: after a trial, the ids of the reasons it was opened for."""
        with self.p.open_read() as conn:
            goal = self.store.load(conn, goal["id"])
            reasons = [reason for reason in self.p.pulse.due(conn, goal["id"])
                       if served is None or reason["id"] in served]
            files = Files(self.p.brain_root(goal["brain_id"]))
            stop = self.standing(conn, goal, files)
            trial = not stop and self.p.method.open_trial(conn, goal)
            version = self.p.switch.gate(goal["brain_id"], goal["agent_key"])[1]
        if stop and stop["why"] == "grant_missing":
            with self.p.open_write() as conn:
                code = self.p.scope.ask(conn, goal)
            stop = _stop(code, "blocked", code) if code else None
        if stop:
            return self._stopped(goal, stop, reasons)
        if trial:
            self.p.method.recover(goal)
        with self.p.open_write() as conn:
            self.end_dead_handoff(conn, goal)
        result = {}
        if goal["path"]:
            with self.p.open_read() as conn:
                output = goal_check.newest_output(conn, goal, goal["revision"])
            if output and output["receipt"].get("to_submit"):    # the app stopped right after saving it
                made = goal_check.read_output(self.p, goal, output)
                if made["state"] == "ok":
                    self._submit(goal, output["id"], made["text"], output["receipt"].get("evidence_ids"))
            with self.p.open_read() as conn:
                drift = self._drift(conn, goal, files)
                ready = "" if drift in ("changed", "existing") else self.p.scope.republishable(conn, goal)
            if ready:
                result = self.p.scope.publish(goal, ready, self.may_act(goal, version))
        return self._conclude(goal, version, reasons, result, spent=served is not None)

    def _submit(self, goal, action_id, text, evidence_ids):
        submission = self.p.scope.submit(goal, action_id, text, (evidence_ids or [""])[0])
        self.work.submitted(action_id)
        return submission

    def _drift(self, conn, goal, files):
        """'changed' or 'missing' when the file is not the version Naota published, 'existing' when
        it is still the owner's file that refused our first publish, else ''."""
        base = self.p.scope.baseline(conn, goal, goal["path"]) if goal["path"] else None
        if not base:
            return "existing" if goal["path"] and self._refused_before(conn, goal, files) else ""
        found = files.read(goal["path"])
        if found["state"] == "missing":
            return "missing"
        return "" if found["sha"] == base["sha256"] else "changed"

    @staticmethod
    def _content(found):
        return "missing" if found["state"] == "missing" else found["sha"] or "unreadable"

    def _refused_before(self, conn, goal, files):
        """Is this the very content that refused the publish, with no word of the owner since?"""
        found = files.read(goal["path"])
        if found["state"] == "missing" or not one(
                conn, "SELECT 1 AS x FROM source_observations WHERE goal_id = ? AND path = ? AND "
                      "sha256 = ?", (goal["id"], goal["path"], self._content(found))):
            return False
        for row in rows(conn, "SELECT kind, payload_json FROM goal_events WHERE goal_id = ? AND "
                              "revision = ? AND (kind = 'run.waiting' OR kind LIKE 'feedback.%') "
                              "ORDER BY id DESC", (goal["id"], goal["revision"])):
            if row["kind"] != "run.waiting":
                return False
            if loads(row["payload_json"]).get("reason") == "source_drift":
                return True
        return False

    def may_act(self, goal, version, own_turn=False):
        """The question the publisher asks again right before it replaces the file. own_turn: asked
        by the chat turn itself, which need not wait for its own end."""
        def ask():
            files = Files(self.p.brain_root(goal["brain_id"]))
            with self.p.open_read() as conn:
                fresh = self.store.load(conn, goal["id"])
                if not fresh or fresh["revision"] != goal["revision"]:
                    return "revised"
                stop = self.standing(conn, fresh, files, version, own_turn)
            return stop["why"] if stop and stop["why"] != "publish_settling" else ""
        return ask

    # ------------------------------------------------------------ concluding

    def _keep_evidence(self, goal, report):
        """Store what was judged. A result whose evidence cannot be kept is not known."""
        kept = {}
        for label, seen in report["snapshots"].items():
            try:
                kept[label] = self.p.evidence.put(goal["id"], label, seen["text"], {"sha256": seen["sha"]})
            except Exception:
                log.exception("evidence for goal %s", goal["id"])
        for item in report["results"]:
            label = item.pop("label", None)
            if label is None and item["evaluator"] == goal_check.HUMAN and item["verdict"] == "met":
                label = goal["path"] or "output"
            if label is None:
                continue
            if label in kept:
                item["evidence_id"] = kept[label]
            else:
                item.update(verdict="unknown", reason=self.p.pick(
                    "chưa lưu được bằng chứng", "the evidence could not be kept"))
        report["verdict"] = goal_check.total(report["results"])
        return kept

    def _same_as_before(self, last, report):
        """Judged the same content with the same result, and that evidence can still be read."""
        def bare(items):
            return [{k: v for k, v in item.items() if k not in ("evidence_id", "label")} for item in items]
        return bool(
            last and bare(last["criterion_results"]) == bare(report["results"])
            and last.get("guards") == report["guards"]
            and last.get("snapshots") == {k: v["sha"] for k, v in report["snapshots"].items()}
            and all(self.p.evidence.get(e) for e in last.get("evidence_ids") or []))

    def _conclude(self, goal, version, reasons, published, action_id="", calls=0, spent=False):
        """Judge what is there now and settle the goal in one write."""
        root, status = self.p.brain_root(goal["brain_id"]), published.get("status", "")
        files = Files(root)
        with self.p.open_read() as conn:
            last = goal_check.last_assessment(conn, goal)
            output = (goal_check.newest_output(conn, goal, goal["revision"]) or {}).get("id")
            held_back = last.get("held_back") or {}
            if status == "guard_blocked":
                held_back = {"action": output, "guards": list(
                    published.get("guards") or [g["id"] for g in goal["frame"]["guards"]])}
            elif not output or held_back.get("action") != output:
                held_back = {}                 # that version has been replaced by a newer one
            report = goal_check.judge(self.p, conn, goal, files, held_back.get("guards") or ())
        same = self._same_as_before(last, report)
        if same:
            evidence = last.get("evidence_ids") or []
            report["verdict"] = last["verdict"]
        else:
            kept = self._keep_evidence(goal, report)
            evidence = list(kept.values())
        again = Files(root)                    # what happened while judging must not slip through
        for guard in goal["frame"]["guards"]:
            again.read(str(guard["params"].get("path") or ""))
        ended = None
        with self.p.open_write() as conn:
            fresh = self.store.load(conn, goal["id"])
            if fresh["status"] != "active" or fresh["revision"] != goal["revision"]:
                if action_id:
                    self.p.pulse.close_attempt(conn, goal, action_id, None)
                return self.done(goal, "stop", "revised", action_id, calls, conn=conn)
            if not same:
                self._write_assessment(conn, fresh, report, kept, action_id, held_back)
            met = sum(item["verdict"] == "met" for item in report["results"])
            stop = self.standing(conn, fresh, again, version)
            if stop:
                if action_id:
                    self.p.pulse.close_attempt(conn, fresh, action_id, None, held=True)
                self.apply(conn, fresh, stop, reasons)
                return self.done(fresh, "stop", stop["why"], action_id, calls, conn=conn)
            if status in ("uncertain", "held", "aborted"):
                if action_id:
                    self.p.pulse.close_attempt(conn, fresh, action_id, None, held=True)
                if status == "uncertain":
                    self.state(conn, fresh, "waiting", "publish_settling")
                else:                          # what stood in the way is gone again
                    self.p.pulse.schedule(conn, fresh, "retry_not_met", self.p.now())
                return self.done(fresh, "stop", status, action_id, calls, conn=conn)
            if report["verdict"] == "met":
                decision, ended = self._reached(conn, fresh, reasons, evidence, action_id, met)
                result = self.done(fresh, decision, "", action_id, calls, met, conn=conn)
            elif status != "conflict" and goal_check.only_human_left(report) \
                    and self._drift(conn, fresh, files) != "existing":
                self._attempted(conn, fresh, action_id, met, reasons)
                self.state(conn, fresh, "waiting", "human_confirmation")
                self.report(conn, fresh, (
                    "goal.waiting_human", "waiting_human:%d" % fresh["revision"],
                    {"deliverable": self.deliverable(conn, fresh),
                     "criteria": [i["description"] for i in report["results"] if i["verdict"] != "met"]}))
                result = self.done(fresh, "waiting_human", "", action_id, calls, met, conn=conn)
            else:
                drift = "changed" if status == "conflict" else self._drift(conn, fresh, files)
                if drift:
                    self._drifted(conn, fresh, files, drift, action_id, reasons)
                    return self.done(fresh, "stop", "source_drift", action_id, calls, met, conn=conn)
                if action_id or spent:
                    self._attempted(conn, fresh, action_id, met, reasons if spent else ())
                    result, ended = self._not_yet(conn, fresh, action_id, calls, met)
                else:
                    result, ended = self._decide(conn, fresh, version, reasons, report, met)
        if ended is not None:
            self._tell_agent(fresh, ended)
        return result

    def _write_assessment(self, conn, goal, report, kept, action_id, held_back):
        lacking = [i["description"] + (" (%s)" % i["reason"] if i["reason"] else "")
                   for i in report["results"] if i["verdict"] != "met"]
        payload = {
            "goal_id": goal["id"], "revision": goal["revision"], "verdict": report["verdict"],
            "criterion_results": report["results"], "guards": report["guards"],
            "evidence_ids": list(kept.values()), "rationale": "; ".join(lacking),
            "evaluated_at": self.p.now(), "evaluator": goal_check.JUDGE,
            "snapshots": {label: seen["sha"] for label, seen in report["snapshots"].items()}}
        if held_back:
            payload["held_back"] = held_back
        insert(conn, "assessments", goal_id=goal["id"], revision=goal["revision"],
               verdict=report["verdict"], payload_json=dumps(payload), created_at=self.p.now())
        for label, evidence_id in kept.items():
            self.store.link_evidence(conn, goal, goal["revision"], evidence_id, "artifact_snapshot",
                                     report["snapshots"][label]["sha"], action_id)

    def deliverable(self, conn, goal):
        """The path the owner sees: the target file, else the newest output inside the brain."""
        if goal["path"]:
            return goal["path"]
        output = goal_check.newest_output(conn, goal)
        if not output:
            return ""
        root = os.path.realpath(self.p.brain_root(goal["brain_id"]))
        full = os.path.realpath(goal_check.output_path(goal, output["id"]))
        try:
            inside = os.path.commonpath([root, full]) == root
        except ValueError:
            inside = False
        return os.path.relpath(full, root).replace("\\", "/") if inside else ""

    def _attempted(self, conn, goal, action_id, met, reasons=()):
        if action_id:
            self.p.pulse.close_attempt(conn, goal, action_id, met)
        self.p.pulse.consume(conn, goal["id"], [r["id"] for r in reasons])

    def _reached(self, conn, goal, reasons, evidence, action_id, met):
        self._attempted(conn, goal, action_id, met, reasons)
        data = {"deliverable": self.deliverable(conn, goal)}
        if goal["frame"]["stage"] == "discovery":
            self.state(conn, goal, "waiting", "discovery_done")
            self.report(conn, goal, ("goal.discovery_done", "discovery_done:%d" % goal["revision"], data))
            return "discovery_done", None
        if goal["frame"]["mode"] == "maintain":
            self.state(conn, goal, "waiting", "healthy")
            self.report(conn, goal, ("goal.maintained", "maintained:%d" % goal["revision"], data))
            self.p.pulse.review(conn, goal)
            return "healthy", None
        if not self.store.close(conn, goal, "succeeded", payload={"evidence_ids": evidence}):
            return "revised", None
        self.report(conn, goal, ("goal.succeeded", "succeeded:%d" % goal["revision"],
                                 dict(data, evidence_ids=evidence)))
        return "succeeded", True

    def calls_left(self, conn, goal):
        return max(goal["budget_calls"] - goal["calls_used"], 0) if self.p.calls_left(conn, 1) else 0

    def _out_of_calls(self, conn, goal):
        changed = self.state(conn, goal, "blocked", "budget")
        self.report(conn, goal, self.blocked_note(goal, "budget", final=True))
        return False if changed == "changed" else None

    def _not_yet(self, conn, goal, action_id, calls, met):
        """Work was done and it is not enough: try again later, or say that it stops here."""
        if not self.calls_left(conn, goal) and not self.p.method.held_call(conn, goal):
            ended = self._out_of_calls(conn, goal)
            return self.done(goal, "not_met", "budget", action_id, calls, met, conn=conn), ended
        if self.p.pulse.retry(conn, goal, "retry_not_met") is not None:
            self.state(conn, goal, "waiting", "scheduled")
            return self.done(goal, "not_met", "scheduled", action_id, calls, met, conn=conn), None
        self._stalled(conn, goal, "no_progress")
        return self.done(goal, "not_met", "stalled", action_id, calls, met, conn=conn), None

    def _stalled(self, conn, goal, why, note=None):
        self.state(conn, goal, "waiting", "stalled")
        self.p.method.propose(conn, goal, why)
        self.report(conn, goal, note or (
            "goal.stalled", "stalled:%d" % goal["revision"],
            {"why": why, "calls_used": goal["calls_used"], "budget_calls": goal["budget_calls"]}))

    def _decide(self, conn, goal, version, reasons, report, met):
        """Nothing was made in this wake yet: does the pulse open the way for a model call?"""
        left, held = self.calls_left(conn, goal), self.p.method.held_call(conn, goal)
        choice = self.p.pulse.decide(conn, goal, {
            "reasons": reasons, "first_time": not goal_check.has_product(conn, goal)
            and not one(conn, "SELECT 1 AS x FROM actions WHERE goal_id = ? AND kind = 'work' AND "
                              "revision = ? AND status IN ('failed', 'uncertain') LIMIT 1",
                        (goal["id"], goal["revision"])),
            "verdict": report["verdict"], "only_human": False, "calls_left": left,
            "held_call": bool(held), "can_trial": self.p.method.can_trial(conn, goal)})
        action, why = choice["action"], choice.get("why", "")
        if action in ("work", "trial") and (left or held):
            plan = self.done(goal, action, why)
            serve = [r for r in reasons if r["id"] not in set(choice.get("seen") or ())]
            self.p.pulse.consume(conn, goal["id"], choice.get("seen") or [])
            plan.update(goal=goal, reasons=serve, version=version,
                        method=self.p.method.current(conn, goal))
            return plan, None
        stuck = self.stuck(conn, goal)
        if stuck:                              # nothing new: the card keeps what the owner must fix
            self.p.pulse.consume(conn, goal["id"], choice.get("seen") or [r["id"] for r in reasons])
            self.state(conn, goal, "blocked", stuck)
            return self.done(goal, "looked", why, met=met, conn=conn), None
        if action != "none":
            self.p.pulse.consume(conn, goal["id"], [r["id"] for r in reasons])
            ended = self._out_of_calls(conn, goal)
            return self.done(goal, "stop", "budget", met=met, conn=conn), ended
        self.p.pulse.consume(conn, goal["id"], choice.get("seen") or [r["id"] for r in reasons])
        planned = self.p.pulse.next_at(conn, goal["id"]) is not None
        known = goal["run_state"] == "waiting" and goal["block_reason"] not in (
            "", "handoff", "source_drift", "publish_settling", "healthy", "human_confirmation")
        if not (known and (planned or goal["block_reason"] == "stalled")):
            self.state(conn, goal, "waiting", "scheduled" if planned else "stalled")
        return self.done(goal, "looked", why, met=met, conn=conn), None

    def _drifted(self, conn, goal, files, drift, action_id, reasons):
        """Someone else's file is there: never overwrite it, say so once, look again less and less."""
        path, now, had = goal["path"], self.p.now(), bool(
            self.p.scope.baseline(conn, goal, goal["path"]))
        found = files.read(path)
        content = self._content(found)
        conn.execute("INSERT OR IGNORE INTO source_observations (goal_id, path, sha256, first_seen_at, "
                     "verdict) VALUES (?, ?, ?, ?, 'not_met')", (goal["id"], path, content, now))
        first = one(conn, "SELECT first_seen_at FROM source_observations WHERE goal_id = ? AND path = ? "
                          "AND sha256 = ?", (goal["id"], path, content))["first_seen_at"]
        if action_id:
            self.p.pulse.close_attempt(conn, goal, action_id, None, held=True)
        self.apply(conn, goal, _stop(
            "source_drift", "waiting", "source_drift", code="drift_recheck",
            wait=drift_delay(now - first),
            notify=("goal.publish_conflict", "publish_conflict:%s:%s" % (path, content[:16]),
                    {"path": path, "had_baseline": had, "drift": drift if had else "existing"})), reasons)

    def _tell_agent(self, goal, met):
        """The assistant's own pulse hears how a goal ended, once per revision, after the commit."""
        try:
            if self.p.switch.gate(goal["brain_id"], goal["agent_key"])[0]:
                return
            with self.p.open_write() as conn:
                again = self.store.add_event(conn, goal["id"], "outcome_reported", {"met": met},
                                             revision=goal["revision"],
                                             key="outcome:%d" % goal["revision"])[1]
            if not again:
                self.p.outcome(goal["id"], goal["revision"], met, goal["agent_key"],
                               "dm:" + goal["agent_key"])
        except Exception:
            log.exception("reporting the end of goal %s", goal["id"])

    # ------------------------------------------------------------ one piece of work

    async def _work(self, run, goal, holder, version, reasons, method):
        thread = asyncio.to_thread
        if not await thread(self.work.workspace, goal, self.p.brain_root(goal["brain_id"])):
            return await thread(self._unready, goal, "", "output_scope", "", reasons)
        engine, info, code, detail = await goal_engine.prepare(self.p, goal_prompt.RULES, "goal-work")
        if code in MACHINE_BLOCKS:
            return await thread(self._no_engine, goal, detail, reasons)
        if code:
            return await thread(self._failed, goal, "", code, detail, 0, None, reasons)
        if run.cancelled:
            return self.done(goal, "stop", "cancelled")
        action_id = ""
        try:
            action_id = await thread(self.work.open, goal, version, reasons, method["ref"])
            prompt, head = await thread(self._compose, goal, method, info)
            if run.cancelled:
                return await thread(self._returned, goal, action_id, "cancelled before the model was called")
            if not await thread(self.work.calling, goal, action_id, holder):
                return self.done(goal, "stop", "closed", action_id)
        except NotOpened as refusal:
            return await thread(self._refused, goal, refusal.code, version, reasons)
        except Exception as error:
            log.exception("preparing work for goal %s", goal["id"])
            return await thread(self._unready, goal, action_id, "prepare_error",
                                "%s: %s" % (type(error).__name__, error), reasons)
        if run.cancelled:
            return await thread(self._returned, goal, action_id, "cancelled before the model was called")
        run.model = asyncio.ensure_future(goal_engine.run(self.p, engine, info, prompt))
        try:
            answer = await run.model
        except asyncio.CancelledError:
            answer = dict(goal_engine.blank(), engine=info, error="cancelled", detail="the app stopped")
        finally:
            run.model = None
        if answer["error"]:
            return await thread(self._failed, goal, action_id, answer["error"], answer["detail"], 1, answer)
        return await thread(self._finish, run, goal, version, action_id, head, answer)

    def _compose(self, goal, method, info):
        files = Files(self.p.brain_root(goal["brain_id"]))
        with self.p.open_read() as conn:
            return goal_prompt.compose(self.p, conn, goal, self.current_text(conn, goal, files),
                                       method.get("text", ""), self.p.engines.input_limit(info))

    def current_text(self, conn, goal, files):
        """What to go on from: the file while it is still Naota's own, else the newest output."""
        if goal["path"]:
            found = files.read(goal["path"])
            if found["state"] == "ok" and not self._drift(conn, goal, files) \
                    and self.p.scope.baseline(conn, goal, goal["path"]):
                return found["text"]
        output = goal_check.newest_output(conn, goal)
        return goal_check.read_output(self.p, goal, output)["text"] if output else ""

    def _receipt(self, answer, **more):
        return dict({"engine": answer["engine"], "usage": answer["usage"],
                     "tool_calls_observed": answer["tool_calls"], "error_code": answer["error"],
                     "error_detail": answer["detail"], "evidence_ids": [],
                     "normalized_em_dash": answer["normalized_em_dash"]}, **more)

    def _finish(self, run, goal, version, action_id, head, answer):
        """Keep the output, then publish and judge it."""
        text = answer["text"]
        if head:
            text = head.rstrip("\n") + "\n\n" + text if head.endswith("\n") else head + text
        try:
            digest = self.work.save(goal, action_id, text)
        except Exception as error:
            log.exception("saving the output of goal %s", goal["id"])
            answer.update(error="write_failed", detail="%s: %s" % (type(error).__name__, error))
            return self._failed(goal, action_id, "write_failed", answer["detail"], 1, answer)
        text = text.rstrip("\n") + "\n"
        try:
            kept = [self.p.evidence.put(goal["id"], action_id, text, {"sha256": digest})]
        except Exception:
            log.exception("evidence for goal %s", goal["id"])
            kept = []
        with self.p.open_write() as conn:
            self.work.finish(conn, goal, action_id, "succeeded", self._receipt(
                answer, output_ref=action_id + ".md", output_sha256=digest,
                output_chars=len(text) - 1, evidence_ids=kept, to_submit=bool(goal["path"])))
            for evidence_id in kept:
                self.store.link_evidence(conn, goal, goal["revision"], evidence_id, "action_output",
                                         digest, action_id)
        if run.cancelled:
            with self.p.open_write() as conn:
                self.p.pulse.close_attempt(conn, goal, action_id, None, held=True)
                self.p.pulse.schedule(conn, goal, "retry_not_met", self.p.now())
                return self.done(goal, "stop", "cancelled", action_id, 1, conn=conn)
        result = {}
        if goal["path"]:
            submission = self._submit(goal, action_id, text, kept)
            code = self.may_act(goal, version)()
            if code:
                result = {"status": "stale" if code == "revised" else "held"}
            elif submission:
                result = self.p.scope.publish(goal, submission, self.may_act(goal, version))
        return self._conclude(goal, version, (), result, action_id, 1)

    # ------------------------------------------------------------ work that did not happen or failed

    def _returned(self, goal, action_id, why):
        with self.p.open_write() as conn:
            self.work.give_back(conn, goal, action_id, why)
            self.state(conn, goal, "ready")
            return self.done(goal, "stop", why, action_id, conn=conn)

    def _refused(self, goal, code, version, reasons):
        """The turn was not opened. Say where the goal stands now."""
        files = Files(self.p.brain_root(goal["brain_id"]))
        with self.p.open_write() as conn:
            fresh = self.store.load(conn, goal["id"])
            if fresh["status"] == "active" and fresh["revision"] == goal["revision"]:
                if code == "budget":
                    self.p.pulse.consume(conn, goal["id"], [r["id"] for r in reasons])
                    self._out_of_calls(conn, fresh)
                else:
                    stop = self.standing(conn, fresh, files, version) or _stop(
                        code, code="agent_changed", wait=0)
                    self.apply(conn, fresh, stop, reasons)
            return self.done(goal, "stop", code, conn=conn)

    def _unready(self, goal, action_id, code, detail, reasons):
        """Nothing reached the model: return the call and look again later. If even that cannot be
        written, the missing mark on the action lets the next start return it."""
        with self.p.open_write() as conn:
            if action_id:
                self.work.give_back(conn, goal, action_id, code)
            note = self.blocked_note(goal, code, detail) if code == "output_scope" else None
            self.apply(conn, goal, _stop(code, "blocked", "prepare_error", code="prepare_recheck",
                                         wait=PREPARE_WAIT, notify=note), reasons)
            return self.done(goal, "stop", code, action_id, error=code, conn=conn)

    def _no_engine(self, goal, detail, reasons):
        with self.p.open_write() as conn:
            self.p.pulse.consume(conn, goal["id"], [r["id"] for r in reasons])
            if goal["block_reason"] in MACHINE_BLOCKS:     # still the same, and already said
                return self.done(goal, "stop", "engine_blocked", error="engine_blocked", conn=conn)
            self.apply(conn, goal, _stop("engine_blocked", "blocked", "engine_blocked",
                                         notify=self.blocked_note(goal, "engine_blocked", detail, True)))
            return self.done(goal, "stop", "engine_blocked", error="engine_blocked", conn=conn)

    def _failed(self, goal, action_id, code, detail, calls, answer=None, reasons=()):
        """A turn that produced nothing. The next try is the pulse's choice; the owner is told."""
        ended = None
        with self.p.open_write() as conn:
            if answer is not None:
                self.work.finish(conn, goal, action_id, "failed", self._receipt(answer))
            if action_id:
                self.p.pulse.close_attempt(conn, goal, action_id, None, error=code)
            fresh = self.store.load(conn, goal["id"])
            result = self.done(goal, "failed", code, action_id, calls, error=code, conn=conn)
            if fresh["status"] != "active" or fresh["revision"] != goal["revision"]:
                return result
            left = self.calls_left(conn, fresh) or self.p.method.held_call(conn, fresh)
            at = self.p.pulse.retry(conn, fresh, "error_retry", code,
                                    (answer or {}).get("retry_at")) if left else None
            if at is not None:
                self.p.pulse.defer(conn, goal["id"], [r["id"] for r in reasons], at)
                self.state(conn, fresh, "waiting", code)
                self.report(conn, fresh, self.blocked_note(fresh, code, detail))
            else:
                self.p.pulse.consume(conn, goal["id"], [r["id"] for r in reasons])
                if left:
                    self._stalled(conn, fresh, code, self.blocked_note(fresh, code, detail, True))
                else:
                    ended = self._out_of_calls(conn, fresh)
        if ended is not None:
            self._tell_agent(goal, ended)
        return result
