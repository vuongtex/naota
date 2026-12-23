"""What the goal units borrow from the parts of the app that keep their own modules.

One class per port of `goal_ports`. Write permission, publishing, trying another method and the
retired fixed reviewers live in `resonance.py` and `resonance_store.py`; the wake book, the switch
and the notices are the goal units' own. `goal_host.Units` builds these and hands itself in."""
import asyncio
import json
import os
import secrets
import time
import types

import goal_check
import goal_policy as policy
import goal_ports
import goal_wakes
import resonance as R
import resonance_grants as G
import resonance_store as RS
from agent_roster import has_file
from goal_base import Actor, Refused
from goal_notices import LOST
from goal_text import marker, markers
from goal_wakes import CHECK, OBSERVE, PREPARE, RETRY, REVIEW, WORK, guard_text, slot_of
from goal_words import say

ASKED_NOTHING = -1    # no reason has this id: "looked at nothing", which is not "looked at all"
CHAT = "web:"
BACK_ON = {"agent_changed", "agent_enabled", "assigned", "resumed", "scope_granted"}


def principal(brain, kind="agent", who="naota"):
    return RS.Principal(kind, who, brain)


def principal_of(by, brain):
    kind, _, who = str(by or "agent:naota").partition(":")
    return principal(brain, kind, who or "owner")


class Switch(goal_ports.Switch):
    def __init__(self, units):
        self.u = units

    def gate(self, brain_id, agent_key):
        # Reading only: a step asks this while it holds the write lock.
        agent, code = self.u.registry.gate_on(None, brain_id, agent_key)
        if not code and not has_file(brain_id, agent["slug"]):
            code = "agent_missing"
        return code, agent["config_version"] if agent else 0

    def any_enabled(self, brain_id):
        return any(a["enabled"] and a["status"] == "active" for a in self.u.registry.all(brain_id))

    def check(self, conn, brain_id, agent_key, version, goal_id=""):
        code = self.u.registry.gate_on(conn, brain_id, agent_key, version)[1]
        if not code and goal_id and self.u.registry.goal_owner(goal_id, conn) != agent_key:
            return "agent_changed"
        return code

    def bind(self, conn, brain_id, agent_key, version, goal_id):
        try:
            return self.u.registry.bind_goal(conn, Actor("agent", agent_key, brain_id), goal_id,
                                             agent_key, version)
        except Refused as refused:
            return refused.code

    def agents_of(self, conn, goal_ids):
        ids = list(goal_ids)
        if not ids:
            return {}
        return {row[0]: row[1] for row in conn.execute(
            "SELECT goal_id, agent_key FROM goal_agents WHERE goal_id IN (%s)"
            % ",".join("?" * len(ids)), ids)}


class Scope(goal_ports.Scope):
    """Write permission and publishing."""

    def __init__(self, units):
        self.u = units

    def _parts(self, goal):
        db, deps = self.u.db(), self.u.deps(goal["brain_id"])
        return db, deps, db.get(deps.principal, goal["id"])

    def sync(self, conn, goal, message_ref, agent_key, version, order_mark, by):
        db, now = self.u.db(), time.time()
        row = db._goal_by_id(conn, goal["id"])
        db._retire_old_revision(conn, goal["id"], goal["revision"], now)
        db._scope_sync(conn, row, goal["revision"], goal["frame"], now, by, origin_ref=message_ref)
        waiting = conn.execute(
            "SELECT 1 FROM handoffs WHERE goal_id=? AND revision=? AND status='pending'",
            (goal["id"], goal["revision"])).fetchone()
        if message_ref and waiting:
            db._open_binding(conn, row, goal["revision"], "handoff", message_ref, agent_key,
                             int(version or 0), now, turn_seq=order_mark)

    def note(self, goal, message_ref):
        db, deps, record = self._parts(goal)
        return R.scope_note(db, deps.principal, record, message_ref) if record else ""

    def _state(self, conn, goal):
        db = self.u.db()
        return db._scope_state(conn, db._goal_by_id(conn, goal["id"]))["state"]

    def standing(self, conn, goal):
        state = self._state(conn, goal)
        return "" if state in ("none", "granted") else R.SCOPE_BLOCKS.get(state, "grant_missing")

    def ask(self, conn, goal):
        db = self.u.db()
        db._ask_scope(conn, db._goal_by_id(conn, goal["id"]), time.time())
        return self.standing(conn, goal)

    def attach(self, conn, goal, action_id):
        db, code = self.u.db(), self.standing(conn, goal)
        if code or self._state(conn, goal) == "none":
            return code
        intent = json.loads(conn.execute("SELECT intent_json FROM actions WHERE id=?",
                                         (action_id,)).fetchone()[0] or "{}")
        binding, refusal = db._open_binding(
            conn, db._goal_by_id(conn, goal["id"]), goal["revision"],
            "followup" if intent.get("hold_id") else "action", action_id, intent.get("agent_key") or "",
            int(intent.get("agent_config_version") or 0), time.time())
        return "" if binding is not None else refusal or "grant_missing"

    def submit(self, goal, action_id, text, evidence_id):
        _, deps, record = self._parts(goal)
        if record is None:
            return ""
        made = R._output_submission(record, deps, action_id, text,
                                    goal_check.output_path(goal, action_id), evidence_id)
        return made["id"] if made else ""

    def publish(self, goal, submission_id, may_act):
        code = may_act()
        if code:
            return {"status": "stale" if code == "revised" else "held", "reason": code, "sha256": ""}
        db, deps, record = self._parts(goal)
        sub = db.submission(deps.principal, submission_id)
        if record is None or sub is None or record.revision != goal["revision"]:
            return {"status": "stale", "reason": "revised", "sha256": ""}
        result = dict({"reason": "", "sha256": sub["sha256"]},
                      **R.host_publish(record, sub, deps, time.time(), source_action=submission_id))
        if result.get("guard_id"):
            result["guards"] = [result["guard_id"]]
        return result

    def republishable(self, conn, goal):
        db, deps, record = self._parts(goal)
        found = db.latest_candidate(deps.principal, goal["id"], goal["revision"])
        if found is None and record is not None:
            target = R._brain_file(goal["brain_id"], goal["path"])
            if target is not None and not target.exists():
                found = db.republish_latest(deps.principal, goal["id"])
        return found["id"] if found else ""

    def settling(self, conn, goal):
        return bool(self.u.db()._settle_left(conn, goal["id"]))

    def settle(self, goal):
        db, deps, record = self._parts(goal)
        if record is None:
            return {"status": "none", "reason": "", "sha256": ""}
        R._settle_committed(record, deps, time.time())
        left = db.settle_pending(deps.principal, goal["id"])
        return {"status": "uncertain" if left else "succeeded", "reason": "", "sha256": ""}

    def baseline(self, conn, goal, path):
        row = conn.execute("SELECT sha256 FROM published WHERE goal_id=? AND path=?",
                           (goal["id"], path)).fetchone()
        return {"sha256": row[0]} if row else None

    def adopt(self, conn, goal, message_ref, path, sha256, evidence_id):
        db, now = self.u.db(), time.time()
        code = db._observed_block(conn, db._goal_by_id(conn, goal["id"]), goal["revision"], message_ref,
                                  {"path": path})
        if code:
            return code
        db._set_published_c(conn, goal["id"], path, sha256, "chat:" + message_ref, now)
        binding = db._handoff_binding(conn, goal["id"], goal["revision"], message_ref)
        if binding is not None:
            db.record_observed_write(conn, binding, G.path_key(goal["brain_id"], path) or "", sha256,
                                     path, evidence_id, now)
        return ""

    def seal(self, conn, goal, message_ref):
        conn.execute("UPDATE bindings SET status='sealed' WHERE goal_id=? AND origin_kind='handoff' "
                     "AND origin_ref=? AND status='live'", (goal["id"], message_ref))
        found = conn.execute(
            "SELECT s.id FROM submissions s JOIN bindings b ON b.id=s.binding_id WHERE s.goal_id=? "
            "AND s.revision=? AND s.status='candidate' AND b.origin_kind='handoff' AND b.origin_ref=? "
            "ORDER BY s.created_at DESC, s.rowid DESC",
            (goal["id"], goal["revision"], message_ref)).fetchall()
        for older in found[1:]:
            self.u.db()._sub_set(conn, older[0], "superseded", "newer_submission", time.time())
        return found[0][0] if found else ""

    def regrant(self, conn, goal, by):
        db = self.u.db()
        done = db._regrant(conn, db._goal_by_id(conn, goal["id"]), principal_of(by, goal["brain_id"]))
        return "" if done.get("ok") else "grant_revoked"

    def command(self, goal, command, body, by):
        db, brain = self.u.db(), goal["brain_id"]
        owner = principal_of(by, brain)
        if command == "approve_scope":
            return self.u.owner_call(goal, R._approve_scope, db, owner, goal["id"], body, brain)
        if command == "deny_scope":
            self.u.owner_call(goal, db.deny_scope, owner, goal["id"], str(body.get("request_id") or ""))
            return {"status": "scope_denied"}
        seen = body.get("expected_revision")
        done = self.u.owner_call(goal, db.revoke_scope, owner, goal["id"],
                                 None if seen in (None, "") else int(seen))
        if done.get("ok"):
            return {"status": "revoked", "generation": done.get("generation")}
        return {"ok": False, "status": "no_scope", "reason": say(
            "mục tiêu chưa có phạm vi nào để thu hồi", "this goal has no write permission to take back")}

    def recover(self, goal, action):
        _, deps, record = self._parts(goal)
        if record is None:
            return
        action = dict(action, receipt=json.loads(action.get("receipt_json") or "{}"))
        if action["intent"].get("submission_id"):
            R._reconcile_publish(record, action, deps, time.time())
        else:
            R._reconcile_legacy_publish(record, action, deps)

    def adopt_leftovers(self, goal):
        """Published submissions whose adoption was cut short: adopt each once."""
        db, deps = self.u.db(), self.u.deps(goal["brain_id"])
        for sub in db.unadopted_published(deps.principal, goal["id"]):
            R._adopt_if_needed(sub, deps)

    def card(self, conn, goal):
        db, deps, record = self._parts(goal)
        view = R._scope_view(db, deps.principal, record)
        asked, draft = view.get("request"), view.get("draft") or {}
        # The older names stay beside the new ones for pages still open from the last release.
        card = dict(view, status=view.get("state") or "none", drafts_waiting=view.get("pending_publish") or 0,
                    draft_conflict=bool(view.get("conflict")))
        if asked:
            card["request"] = dict(asked, request_id=asked["id"], sha256=draft.get("sha256") or "",
                                   submission_id=draft.get("submission_id") or "", bytes=draft.get("size") or 0)
        return card


class Pulse(goal_ports.Pulse):
    """The wake book, spoken to in the words of the part that does the work."""

    def __init__(self, units):
        self.u = units
        self._failed = {}    # the write that has just closed a failed attempt -> its goal

    @property
    def book(self):
        return self.u.book

    def add_reason(self, conn, goal_id, brain_id, code, source, at, revision):
        held = code in policy.FIRST_STEPS and at > time.time()
        # A goal made in a chat turn is due now and only its wake waits: the end of the turn starts it.
        self.book.record(goal_id, code, source, revision, None if held else at, at if held else None, conn)

    def sync_watch(self, conn, goal_id, brain_id, wanted):
        planned = conn.execute("SELECT 1 FROM wake_reasons WHERE goal_id=? AND slot='observe' "
                               "AND state='pending'", (goal_id,)).fetchone()
        if bool(wanted) != bool(planned):
            self.book.watch(goal_id, conn=conn)

    def watch_lost(self, conn, goal, code):
        key = goal["agent_key"]
        agent = self.u.registry.get(goal["brain_id"], key, conn) if key else None
        self.book.cancel(goal["id"], (OBSERVE,), conn=conn)
        self.u.notices.post(
            goal["id"], LOST, {"reason": code, "guards": guard_text(goal["frame"]["guards"])},
            "monitoring_lost:%s:%d:%s" % (key or "-", agent["config_version"] if agent else 0, code),
            goal["revision"], conn)

    def rest(self, conn, goal):
        self.book.rest(goal["id"], goal["revision"], conn)

    def recompute(self, conn, goal_id):
        self.book.refresh(goal_id, conn)

    def clear(self, conn, goal_id):
        self.book.end(goal_id, conn)

    def _rows(self, conn, goal_id, ids=None):
        found = self.book._pending(conn, goal_id, WORK)
        return found if ids is None else [r for r in found if r["id"] in set(ids)]

    def due(self, conn, goal_id):
        now = time.time()
        return [{"id": r["id"], "code": r["code"], "source": r["source_ref"]}
                for r in self._rows(conn, goal_id) if r["due_at"] <= now]

    def defer(self, conn, goal_id, reason_ids, at):
        rows = self._rows(conn, goal_id, reason_ids)
        # A parked goal keeps its reasons as they are: only its recheck may pull it.
        if at is None or not rows or self.book._held(
                self.book._goal(conn, goal_id), self._rows(conn, goal_id), time.time()):
            return
        conn.executemany("UPDATE wake_reasons SET due_at=MAX(due_at, ?) WHERE id=?",
                         [(at, r["id"]) for r in rows])
        self.book.refresh(goal_id, conn)

    def consume(self, conn, goal_id, reason_ids):
        ids = [i for i in reason_ids if i != ASKED_NOTHING]
        if ids:
            self.book.serve(goal_id, ids, self.u.method.why_not.pop(goal_id, "looked"), conn=conn)

    def schedule(self, conn, goal, code, at):
        self.book.set_timer(goal["id"], code, at, goal["revision"], conn)

    def _look(self, conn, goal, met):
        """The routine look. It also wakes the goal at its deadline and tells when that has passed."""
        last = goal_check.last_assessment(conn, goal)
        mark = [last.get("verdict"), last.get("snapshots"),
                [r.get("verdict") for r in last.get("criterion_results") or []]]
        horizon = goal["frame"]["horizon"]
        deadline = horizon.get("at") if horizon.get("kind") == "deadline" else None
        self.book.plan_review(goal["id"], goal["revision"], json.dumps(mark, sort_keys=True), met,
                              deadline, conn)

    def retry(self, conn, goal, code, error="", at=None):
        goal_id, revision, ledger = goal["id"], goal["revision"], self.book.ledger
        if error and self._failed.pop(id(conn), None) != goal_id:
            # The model was not even reachable, so no attempt was opened: count this one all the same.
            blank = "none_" + secrets.token_hex(4)
            ledger.open(goal_id, revision, blank, conn=conn)
            ledger.close(goal_id, revision, blank, error=error, conn=conn)
        left = conn.execute("SELECT budget_calls-calls_used FROM goals WHERE id=?",
                            (goal_id,)).fetchone()[0]
        planned = self.book.plan_retry(goal_id, revision, code, ledger.progress(goal_id, revision, conn),
                                       left, at, conn)
        if planned["due_at"] is None:
            self.book.rest(goal_id, revision, conn)
            return None
        self._look(conn, goal, False)
        return planned["due_at"]

    def review(self, conn, goal):
        self._look(conn, goal, True)

    def next_at(self, conn, goal_id):
        return conn.execute("SELECT MIN(due_at) FROM wake_reasons WHERE goal_id=? AND state='pending' "
                            "AND wake_kind='work' AND due_at>?", (goal_id, time.time())).fetchone()[0]

    def decide(self, conn, goal, situation):
        now, goal_id = time.time(), goal["id"]
        pending = self._rows(conn, goal_id)
        due = [r for r in pending if r["due_at"] <= now]
        has_work = not situation["first_time"]
        choice = policy.decide(
            due, has_work, policy.HUMAN if situation["only_human"] else situation["verdict"],
            situation["calls_left"], self.book.ledger.progress(goal_id, goal["revision"], conn),
            bool(situation["held_call"]), situation["can_trial"],
            self.book._prepare_failed(self.book._goal(conn, goal_id), pending, now))
        kind, why = choice["decision"], choice["why"]
        if kind == policy.EVALUATE and situation["verdict"] == policy.NOT_MET \
                and situation["calls_left"] <= 0 and not situation["held_call"]:
            kind = policy.EXHAUSTED     # whatever woke it, only the owner can move this goal now
        if kind != policy.EVALUATE:
            return {"action": kind, "why": why, "seen": []}
        if why == policy.PREPARE_WAIT:
            seen = [r["id"] for r in due if slot_of(r["code"]) in (CHECK, REVIEW, PREPARE)
                    and r["origin"] == "timer"]
        else:
            keep = policy.OWNER_WORDS + policy.REVIEWER + (() if has_work else policy.FIRST_STEPS)
            seen = [r["id"] for r in due if r["code"] not in keep]
            if goal["block_reason"] not in ("stalled", "human_confirmation", "discovery_done"):
                self._go_on(conn, goal, has_work and situation["verdict"] == policy.NOT_MET, due)
        return {"action": "none", "why": why, "seen": seen or [ASKED_NOTHING]}

    def _go_on(self, conn, goal, unmet, due):
        """Nothing opened a round now. An unmet goal that is allowed another try gets it planned: at once
        when what it made could not be used because the switch or the owner stood in the way."""
        goal_id, revision = goal["id"], goal["revision"]
        if unmet and not self.book._timers(conn, goal_id, (RETRY,)):
            left = goal["budget_calls"] - goal["calls_used"]
            planned = self.book.plan_retry(goal_id, revision, "retry_not_met", self.book.ledger.progress(
                goal_id, revision, conn), left, conn=conn)
            if planned["due_at"] is None:
                return
            if {r["code"] for r in due} & BACK_ON:
                self.book.set_timer(goal_id, "retry_not_met", time.time(), revision, conn)
        self._look(conn, goal, False)

    def open_attempt(self, conn, goal, action_id, reason_ids, recover_at):
        goal_id, ids = goal["id"], list(reason_ids)
        hold = json.loads(conn.execute("SELECT intent_json FROM actions WHERE id=?",
                                       (action_id,)).fetchone()[0]).get("hold_id")
        if hold:      # the round that takes the held call also answers the reason that came with it
            ids += [r["id"] for r in self._rows(conn, goal_id) if r["code"] == "method_followup"
                    and r["source_ref"].startswith("hold:%s:" % hold)]
        codes = {r["code"] for r in self._rows(conn, goal_id, ids)}
        self.book.serve(goal_id, ids, action_id, "method_followup" if hold else "", conn)
        self.book.ledger.open(goal_id, goal["revision"], action_id,
                              bool(codes & set(policy.FRESH_START)), conn)
        self.book.set_timer(goal_id, "recovery", recover_at + 1, goal["revision"], conn)

    def release_attempt(self, conn, goal, action_id):
        self.book.cancel(goal["id"], (RETRY,), goal["revision"], conn)
        self.book.ledger.drop(goal["id"], goal["revision"], action_id, conn)
        self.book.release(goal["id"], action_id, conn)

    def close_attempt(self, conn, goal, action_id, met, error="", held=False):
        self.book.cancel(goal["id"], (RETRY,), goal["revision"], conn)
        self.book.ledger.close(goal["id"], goal["revision"], action_id, met, error or None,
                               held or (met is None and not error), conn)
        if error:
            self._failed = {id(conn): goal["id"]}
        elif met is not None:
            self.u.method.tell_result(conn, goal, action_id, met)
        elif not conn.execute("SELECT paused FROM goals WHERE id=?", (goal["id"],)).fetchone()[0]:
            # The product could not replace the owner's file: the new method is in effect all the same.
            results = goal_check.last_assessment(conn, goal).get("criterion_results") or []
            self.u.method.tell_result(conn, goal, action_id, sum(r.get("verdict") == "met" for r in results))

    def log(self, conn, goal, kind, decision, why, action_id="", model_calls=0, met=None, error=""):
        shown = ("observe" if kind == "guard" else "trial" if decision == "trial"
                 else "work" if model_calls else "blocked" if decision in ("stop", "failed")
                 else "evaluate")
        wake = self.u.current_wake()
        if wake is None or wake["goal_id"] != goal["id"] or wake["logged"]:
            self.book.refresh(goal["id"], conn)
        else:
            self.book.finish(wake, shown, why or decision, action_id, error, "", model_calls, met, conn)

    def card(self, conn, goal):
        def first(kind):
            return conn.execute(
                "SELECT due_at, code FROM wake_reasons WHERE goal_id=? AND state='pending' AND "
                "wake_kind=? ORDER BY due_at, id LIMIT 1", (goal["id"], kind)).fetchone()

        planned = {r["kind"]: r for r in self.book.schedule(goal["brain_id"], goal["id"])}
        wake, observe, following = planned.get(WORK), first(OBSERVE), None
        if wake is not None:
            nearest = first(WORK)
            code = "" if wake["running"] else wake["reason"].replace(goal_wakes.NEWS, "")
            code = code or (nearest["code"] if nearest else "")
            following = {"at": time.time() if wake["running"] else wake["due_at"], "reason": code,
                         "code": code}
        return {"next_wake": following, "watch_at": observe["due_at"] if observe else None,
                "wakes_recent": [{
                    "at": r["created_at"], "codes": json.loads(r["codes_json"] or "[]"),
                    "decision": r["decision"], "kind": r["wake_kind"],
                    "model_calls": r["model_calls"] or 0}
                    for r in self.book.log(goal["brain_id"], goal["id"], 5)]}


class Method(goal_ports.Method):
    """Trying another way of working."""

    def __init__(self, units):
        self.u = units
        self.why_not = {}        # goal -> why its trial did not start, kept on the skipped lesson

    def _record(self, conn, goal):
        db = self.u.db()
        return db._record(conn, db._goal_by_id(conn, goal["id"]))

    def current(self, conn, goal):
        ref = R.effective_method(self._record(conn, goal))
        return {"ref": ref, "text": R.METHODS[ref]["addendum"]}

    def held_call(self, conn, goal):
        hold = self.u.db()._valid_hold(conn, goal["id"], goal["revision"])
        return hold["id"] if hold else ""

    @staticmethod
    def _move_hold(conn, hold_id, was, now, action_id=None):
        return conn.execute(
            "UPDATE call_holds SET status=?, action_id=COALESCE(?, action_id), updated_at=? "
            "WHERE id=? AND status=?", (now, action_id, time.time(), hold_id, was)).rowcount == 1

    def use_held(self, conn, goal, hold_id, action_id):
        return self._move_hold(conn, hold_id, "held", "attached", action_id)

    def return_held(self, conn, goal, hold_id):
        if self._move_hold(conn, hold_id, "attached", "held", ""):
            conn.execute("UPDATE call_holds SET gen=gen+1 WHERE id=?", (hold_id,))

    def spend_held(self, conn, goal, hold_id):
        self._move_hold(conn, hold_id, "attached", "used")

    def tell_result(self, conn, goal, action_id, met):
        """The round that used a held call is judged: the owner hears what the new method brought."""
        row = conn.execute("SELECT experiment_id FROM call_holds WHERE action_id=?",
                           (action_id,)).fetchone()
        if row:
            total = len(goal["frame"]["criteria"])
            self.u.db()._method_notice(conn, row[0], {
                "result": "done", "met": met, "total": total,
                "verdict": "met" if met >= total else "not_met"}, time.time())

    def _ready(self, conn, goal):
        """(trial plan or None, why not) of the oldest due proposal."""
        row = conn.execute("SELECT * FROM wake_reasons WHERE goal_id=? AND code='method_trial' AND "
                           "state='pending' AND due_at<=? ORDER BY id LIMIT 1",
                           (goal["id"], time.time())).fetchone()
        if row is None:
            return None, ""
        ok, why, plan = R._trial_ready(self._record(conn, goal), dict(row), self.u.deps(goal["brain_id"]))
        return (plan if ok else None), why

    def can_trial(self, conn, goal):
        plan, why = self._ready(conn, goal)
        if plan is None and why:
            self.why_not[goal["id"]] = "trial_" + why
        return plan is not None

    def open_trial(self, conn, goal):
        return conn.execute("SELECT 1 FROM experiments WHERE goal_id=? AND status='running'",
                            (goal["id"],)).fetchone() is not None

    def recover(self, goal, action=None):
        db, me = self.u.db(), principal(goal["brain_id"])
        if action is not None:
            db.finish_action(me, action["id"], "failed", {
                "reconciled": True, "error_code": "interrupted",
                "error_detail": "the trial round was cut off; it is not judged and not run again"})
            return
        for trial in db.experiments(me, goal["id"]):
            if trial["status"] == "running":
                started = db.trial_rounds_started(goal["id"], trial["id"])
                db.finish_experiment(me, trial["id"], "inconclusive", "interrupted",
                                     {"interrupted_after_runs": started},
                                     refund=max(0, int(trial["calls_reserved"]) - started))
        db.reconcile_holds(me, goal["id"])

    async def run_trial(self, goal, service):
        def plan():
            with self.u.open_read() as conn:
                return self._record(conn, goal), self._ready(conn, goal)[0]

        record, trial = await asyncio.to_thread(plan)
        if trial is None:
            return {"calls": 0}
        run = types.SimpleNamespace(goal=record, trial=trial, log={}, owner="")
        await R._trial_step(run, self.u.deps(goal["brain_id"]), time.time())
        return {"calls": run.log.get("model_calls") or 0}

    def propose(self, conn, goal, why):
        progress = self.u.book.ledger.progress(goal["id"], goal["revision"], conn)
        if progress["stall"] < policy.STALL_LIMIT:
            return
        if conn.execute("SELECT 1 FROM lessons WHERE goal_id=? AND revision=? AND lane='method' AND "
                        "status_reason='storage_error'", (goal["id"], goal["revision"])).fetchone():
            return      # the disk failed once for this frame: do not propose the same trial in a loop
        lesson = R._method_proposal(self._record(conn, goal), types.SimpleNamespace(**progress),
                                    self.u.deps(goal["brain_id"]))
        if lesson:
            db = self.u.db()
            db._propose_method(conn, db._goal_by_id(conn, goal["id"]), lesson, time.time())

    def close(self, conn, goal_id, revision, why):
        self.u.db()._close_goal_holds(conn, goal_id, why, time.time(), revision)

    def revert(self, goal, by):
        db = self.u.db()
        ref = self.u.owner_call(goal, db.revert_method, principal_of(by, goal["brain_id"]), goal["id"])
        return {"status": "method_reverted", "method": ref}

    def card(self, conn, goal):
        db, me = self.u.db(), principal(goal["brain_id"])
        record = self._record(conn, goal)
        ref, view = R.effective_method(record), R._learning_view(db, me, record)
        shown = ("id", "revision", "baseline_ref", "candidate_ref", "status", "verdict", "reason", "applied")
        return {"method": {"ref": ref, "label": R._t(*R._method_label(ref)),
                           "prev_ref": record.method_prev_ref,
                           "checked_revision": record.method_revision or None},
                "learning": view and dict(view, to=view["to_label"]),
                "experiments": [dict({k: e[k] for k in shown}, at=e["created_at"])
                                for e in db.experiments(me, goal["id"], limit=3)]}


class Legacy(goal_ports.Legacy):
    """Goals that still carry a fixed reviewer from an old release."""

    def __init__(self, units):
        self.u = units

    def needs_review(self, conn, goal_id):
        return self.u.db()._team_row(conn, goal_id) is not None

    def recover(self, goal, action):
        self.u.db().finish_action(principal(goal["brain_id"]), action["id"], "failed", {
            "reconciled": True, "error_code": "interrupted"})

    def detach(self, goal, by):
        db = self.u.db()
        done = self.u.owner_call(goal, db.team_detach, principal_of(by, goal["brain_id"]), goal["id"])
        return {"ok": bool(done), "status": "team_detached" if done else "no_team"}

    def card(self, conn, goal):
        db, me = self.u.db(), principal(goal["brain_id"])
        view = R._team_view(db, me, db._record(conn, db._goal_by_id(conn, goal["id"])))
        if view is None or view.get("legacy"):
            return view
        return dict(view, detached=view["status"] != "active" and {"by": view["detached_by"]})

    def reviewed_by(self, conn, brain_id, agent_key):
        return [r[0] for r in conn.execute(
            "SELECT t.goal_id FROM goal_team t JOIN goals g ON g.id=t.goal_id WHERE g.brain_id=? "
            "AND t.reviewer_agent_key=? AND t.status='active' AND g.status='active'",
            (brain_id, agent_key))]

    def review_removed(self, conn, goal_ids):
        return set(self.u.db()._review_removed_ids(conn)) & set(goal_ids)


class Chat(goal_ports.Chat):
    def __init__(self, units):
        self.u = units

    def message(self, session_id, message_id):
        from luot_dang_chay import loi_cua_luot

        brain = self.u.calling_brain()
        words = loi_cua_luot(CHAT + str(session_id), message_id, brain) if brain else None
        if words is not None:
            return {"role": "user", "text": words}
        store = self.u.host.sessions()
        for row in (store.get_messages(session_id) if store else ()):
            if int(row.get("id") or 0) == int(message_id):
                return {"role": row.get("role"), "text": row.get("content") or ""}
        return None

    def session(self, session_id):
        found = self.u.chat_session(session_id)
        if found is None:
            return None
        known = self.u.registry.find(found["brain"], found["slug"]) if found["slug"] else None
        mine = self.u.sessions.agent_of(found) if known else None
        agent = mine or known
        return {"brain_id": found["brain"], "agent_key": agent["agent_key"] if agent else "",
                "version": agent["config_version"] if agent else 0, "ready": mine is not None}

    def strip_context(self, text):
        import speech_words

        return speech_words.split_lead(text)[1]

    def post(self, session_id, text, key):
        words = text.split("<!--", 1)[0].strip()
        for found in markers(text):
            self.u.host.post(session_id, words,
                             marker(found["goal_id"], found["revision"], found["report"]))

    def tasks_queued(self, brain_id, session_id, since):
        return any(str(t.get("chat_id") or "") == CHAT + str(session_id)
                   and float(t.get("created_at") or 0) >= float(since or 0)
                   for t in self.u.host.tasks(brain_id) or ())


class Evidence(goal_ports.Evidence):
    def __init__(self, units):
        self.u = units

    def put(self, goal_id, label, text, meta):
        shelf = self.u.shelf()
        if shelf is None:
            raise OSError("no evidence store")
        with self.u.open_read() as conn:
            goal = self.u.db()._goal_by_id(conn, goal_id)
        kept = shelf.put(types.SimpleNamespace(id=goal_id, brain_id=goal["brain_id"],
                                               session_id=goal["session_id"], revision=goal["revision"]),
                         label, text, dict(meta, goal_id=goal_id, revision=goal["revision"]))
        if not kept:
            raise OSError("evidence not kept")
        return str(kept)

    def get(self, evidence_id):
        shelf = self.u.shelf()
        found = shelf.valid(evidence_id) if shelf else None
        return (found["text"], found["content_hash"]) if found else None


class Engines(goal_ports.Engines):
    def __init__(self, units):
        self.u = units

    def build(self, system, label):
        engine, info = self.u.engine_factory()(system, label)
        if engine is not None:
            try:
                engine.max_wall_s = 600     # the engine stops itself before the caller has to
            except AttributeError:
                pass
        return engine, info

    def provider_message(self, text):
        import aux_engine

        return "engine_auth" if text and aux_engine.final_loi_dang_nhap(text) else ""

    def quota_reset(self, text):
        try:
            import limit_glue

            limit = limit_glue.plan_limit(text, now=time.time())
            return float(getattr(limit, "reset_epoch", 0) or 0) or None
        except Exception:
            return None


def turn_alive(message_ref):
    """Is the chat turn of this message still running in this process?"""
    try:
        import luot_dang_chay

        session, row = str(message_ref)[len("msg:"):].rsplit(":", 1)
        return bool(luot_dang_chay.dang_chay(CHAT + session, int(row)))
    except Exception:
        return False


def current_turn(brain):
    """The chat turn behind a tool call, in the words of goal_intake; None outside a turn."""
    import turn_context
    from luot_dang_chay import loi_cua_luot

    turn = turn_context.current()
    if turn is None:
        return None
    agent, session = turn.get("agent") or {}, str(turn.get("session_id") or "")
    message = int(turn.get("message_id") or 0)
    return {"brain_id": brain, "session_id": session, "message_id": message if session else 0,
            "agent_key": agent.get("key") or "", "version": int(agent.get("config_version") or 0),
            "order_mark": agent.get("authority_seq", turn.get("authority_seq")),
            "done": loi_cua_luot(CHAT + session, message, brain) is None}


def folder_opens(brain):
    return os.path.isdir(brain)
