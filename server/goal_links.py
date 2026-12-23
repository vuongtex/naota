"""The names other modules know `GoalStore` by, each handed on to the goal units.

`resonance_store.GoalStore` is the store object teams, pulses, jobs, workflows and the permission,
lesson and trial parts hold. What moved into units of its own keeps answering here, one line each;
a caller rewritten against the units drops its line."""
import json
import time

from goal_base import Actor, Refused
from goal_text import loads


def _actor(p):
    return Actor(p.kind, p.id, p.brain_id)


class GoalStoreLinks:
    _units = None

    @property
    def units(self):
        if self._units is None:
            from goal_host import Units

            self._units = Units(lambda: self)
        return self._units

    def _ask(self, work, *args, **more):
        """Run a registry call; its refusals leave as the exceptions older callers catch."""
        from goal_host import store_error

        try:
            return work(*args, **more)
        except Refused as refused:
            raise store_error(refused) from refused

    # -- assistants

    def agent(self, brain_id, slug):
        return self.units.registry.find(brain_id, str(slug or ""))

    def agent_by_key(self, brain_id, agent_key):
        return self.units.registry.get(brain_id, str(agent_key or ""))

    def agent_any(self, agent_key):
        return self.units.registry.get_any(str(agent_key or ""))

    def agents_by_keys(self, brain_id, agent_keys):
        keys = [str(k) for k in agent_keys or () if k]
        return self.units.registry.get_many(brain_id, keys) if keys else {}

    def agents(self, brain_id, include_retired=False):
        return self.units.registry.all(brain_id, include_retired)

    def agent_events(self, brain_id, agent_key, limit=200):
        return self.units.registry.history(brain_id, agent_key)[:limit]

    def agent_register(self, p, slug):
        return self._ask(self.units.registry.grant_key, _actor(p), slug)["agent"]

    def agent_set_enabled(self, p, slug, enabled):
        """The switch alone: whether the file is there, and waking the goals, is the caller's part."""
        registry = self.units.registry
        with self._Tx(self) as c:
            change = self._ask(registry.set_enabled, _actor(p), slug, enabled, conn=c)
        change["wake"] = False
        return registry.follow_up(change)["agent"]

    def agent_retire(self, p, slug, reason="deleted"):
        return self._ask(self.units.registry.retire, _actor(p), slug, reason)

    def agent_mark_missing(self, brain_id, agent_key, by="host"):
        return self.units.registry.mark_missing(brain_id, agent_key)

    def agent_confirm(self, p, agent_key, same):
        return self._ask(self.units.registry.confirm, _actor(p), agent_key, same)["agent"]

    def assign_goal(self, p, goal_id, agent_key, expected_revision):
        return self._ask(self.units.registry.assign_goal, _actor(p), goal_id, agent_key,
                         int(expected_revision))

    def session_agent(self, brain_id, session_id, slug, session_created_at, pin=True):
        session = {"id": str(session_id or "").strip(), "brain": brain_id, "slug": slug,
                   "opened_at": session_created_at or 0}
        return self.units.sessions.agent_of(session, not pin) if session["id"] else None

    def session_pin(self, session_id):
        return self.units.sessions.pin(str(session_id or ""))

    def session_pins(self, session_ids):
        return self.units.sessions.pinned_keys([str(s) for s in session_ids or () if s])

    def resumed_at(self, agent_key, context_ref="*"):
        return self.units.registry.last_on(str(agent_key or ""), str(context_ref or "*"))

    def wake_agent_goals(self, brain_id, agent_key, note=""):
        return self.units.book.wake_agent(brain_id, agent_key)

    # -- goals

    def get(self, p, goal_id):
        with self._reader() as c:
            row = self._goal_row(c, p, goal_id)
            return None if row is None else self._record(c, row)

    def list_open(self, p, session_id=None, agent_key=None, unassigned=False):
        with self._reader() as c:
            found = self.units.service.store.listed(c, p.brain_id, session_id or "", agent_key or "",
                                                    unassigned, limit=None)
            return [self._record(c, self._goal_by_id(c, goal["id"])) for goal in found]

    def goal_brain(self, goal_id):
        """{brain_id, status, revision} of a goal, for routing a reaction to it; None when it is unknown."""
        return self.units.service.store.brief(goal_id)

    def goal_agent_key(self, p, goal_id):
        return self.units.service.store.agent_of(goal_id) if self.get(p, goal_id) else ""

    def agent_goal_rows(self, p, agent_key, limit=40):
        return self.units.service.store.agent_goals(p.brain_id, str(agent_key or ""), max(0, int(limit)))

    def run_state(self, p, goal_id):
        with self._reader() as c:
            row = self._goal_row(c, p, goal_id)
            return {} if row is None else {
                "run_state": row["run_state"], "block_reason": row["block_reason"]}

    def revision_record(self, p, goal_id, revision):
        with self._reader() as c:
            row = self._goal_row(c, p, goal_id) and c.execute(
                "SELECT * FROM goal_revisions WHERE goal_id=? AND revision=?",
                (goal_id, int(revision))).fetchone()
            return dict(row, frame=loads(row["frame_json"])) if row else None

    def append_event(self, p, goal_id, kind, payload=None, idempotency_key=None, revision=None,
                     source="host", message_ref=""):
        with self._Tx(self) as c:
            self._require_goal(c, p, goal_id)
            return self.units.service.store.add_event(
                c, goal_id, kind, payload, p.by, revision, source, idempotency_key, message_ref)[0]

    def outbox_row(self, outbox_id):
        row = self.units.notices.read(int(outbox_id))
        return row if row and row["brain_id"] else None

    # -- why a goal wakes

    def add_reason_event(self, p, goal_id, code, source_ref, due_at=None):
        with self._Tx(self) as c:
            self._require_goal(c, p, goal_id)
            return self.units.book.record(goal_id, code, source_ref, due_at=due_at, conn=c)

    def supersede_reason_events(self, goal_id, code, source_refs):
        return self.units.book.withdraw(goal_id, code, list(source_refs))

    def reason_event_state(self, goal_id, code, source_ref):
        return self.units.book.state_of(goal_id, code, source_ref)

    def add_timer(self, p, goal_id, code, due_at, now=None, revision=None):
        return self.units.book.set_timer(goal_id, code, due_at, revision, now=now)

    def serve_reasons(self, p, goal_id, ids, by, now=None):
        return [r["id"] for r in self.units.book.serve(goal_id, ids, by, now=now)]

    def reasons(self, p, goal_id, state="pending"):
        states = (state,) if state else ("pending", "served", "superseded")
        return [r for s in states for r in self.units.book.reasons(p.brain_id, goal_id, s)]

    def recompute_wake(self, p, goal_id):
        self.units.book.refresh(goal_id)

    # Inside the transactions of the permission, lesson and trial parts:

    def _reason_event(self, c, goal_id, brain_id, code, source_ref, revision, due_at=None, wake_at=None):
        return self.units.book.record(goal_id, code, source_ref, revision, due_at, wake_at, c)

    def _reason_timer(self, c, goal_id, brain_id, code, due_at, revision, now=None):
        return self.units.book.set_timer(goal_id, code, due_at, revision, c, now)

    def _recompute_wake(self, c, goal_id):
        self.units.book.refresh(goal_id, c)

    def _serve(self, c, goal_id, ids, by, now=None):
        opened = "method_trial" if str(by).startswith("trial:") else ""
        return [r["id"] for r in self.units.book.serve(goal_id, ids, by, opened, c, now)]

    def _wake(self, c, goal_id, brain_id, kind, due_at, reason="", keep_earlier=False):
        """Only the completion of a committed publish is planned from outside the wake book."""
        self.units.book.set_settle(goal_id, due_at, not keep_earlier, c)

    def _goal_agent(self, c, goal_id):
        return self.units.registry.goal_owner(goal_id, c)

    def _agent_block(self, c, brain_id, agent_key, version=None):
        return self.units.registry.gate_on(c, brain_id, agent_key, version)[1]

    def _keyed_agent_row(self, c, brain_id, agent_key):
        return self.units.registry.get(brain_id, str(agent_key or ""), c)

    # -- rounds of the trial part

    def begin_action(self, p, goal_id, revision, kind, lease_until, now=None, intent=None, wake=True):
        """Write down a trial round before it runs. Its call was counted when the trial began."""
        import resonance_store as RS

        store, spec = self.units.service.store, dict(intent or {})
        with self._Tx(self) as c:
            goal = store.load(c, goal_id, p.brain_id)
            if goal is None:
                raise RS.ScopeError("goal_unknown")
            if goal["revision"] != int(revision):
                raise RS.ConflictError("revision_changed")
            if goal["agent_key"] != spec.get("agent_key", ""):
                raise RS.AgentStateError("goal_agent_changed")
            code = self._agent_block(c, p.brain_id, goal["agent_key"], spec.get("agent_config_version"))
            if code:
                raise RS.AgentStateError(code)
            action = self.units.service.work.open_action(
                c, goal, kind, spec, max(1, float(lease_until) - (time.time() if now is None else now)))
        return {"id": action, "goal_id": goal_id, "revision": int(revision), "kind": kind}

    def finish_action(self, p, action_id, status, receipt=None):
        with self._Tx(self) as c:
            return self.units.service.work.close_action(c, action_id, status, dict(receipt or {}))

    def trial_rounds_started(self, goal_id, experiment_id):
        """How many rounds of a trial may have reached the model."""
        with self._reader() as c:
            rows = c.execute("SELECT intent_json, receipt_json FROM actions WHERE goal_id=? AND "
                             "kind='trial'", (goal_id,)).fetchall()
        return sum(loads(r[0]).get("experiment_id") == experiment_id
                   and loads(r[1]).get("error_code") != "not_run" for r in rows)

    def _action(self, r):
        return {**dict(r), "intent": json.loads(r["intent_json"] or "{}"),
                "receipt": json.loads(r["receipt_json"] or "{}")}

    def claim_lease(self, p, goal_id, owner, until, now):
        return self.units.service.work.take(goal_id, owner, max(1, float(until) - float(now)))

    def release_lease(self, p, goal_id, owner):
        self.units.service.work.drop(goal_id, owner)

    def extend_lease(self, p, goal_id, owner, until):
        return self.units.service.work.extend(goal_id, max(1, float(until) - time.time()))
