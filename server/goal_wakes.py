"""Why and when a goal wakes: reasons, timers, the real schedule, the wake log.

A `wakeups` row doubles as the claim on a wake in progress (`running:<token>`, due
when the claim lapses) and marks news that reached a parked goal (`news:<code>`)."""
import hashlib
import logging
import sqlite3
import uuid

import goal_policy as policy
from goal_base import batches, clock, has_table, marks, open_json, to_json

log = logging.getLogger(__name__)

WORK, OBSERVE, SETTLE = "work", "observe", "settle"
RUNNING, NEWS = "running:", "news:"
LOG_KEPT = 200
# The next four are computed in thu_con_so.py.
IDLE_HOLD = 36 * policy.MINUTE  # a reason seen but not servable must not spin
SETTLE_AGAIN = 5 * policy.MINUTE
OLD_TIMER = 30 * policy.DAY
ROWS_A_CLAIM = 20  # stale rows one claim may clear: ten goals, work and observe
PARKED_WAITS = ("source_drift", "handoff", "fit_rejected", "publish_settling")

RETRY, TRIAL, REVIEW, PREPARE, CHECK = "retry", "trial", "review_check", "prepare", "check"
_SLOTS = dict.fromkeys(policy.RETRIES, RETRY)
_SLOTS.update(guard_observe=OBSERVE, trial_recovery=TRIAL, review_recheck=REVIEW,
              prepare_recheck=PREPARE)

_TABLES = (
    """CREATE TABLE IF NOT EXISTS wake_reasons(
        id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT NOT NULL, brain_id TEXT NOT NULL,
        wake_kind TEXT NOT NULL, code TEXT NOT NULL, origin TEXT NOT NULL,
        slot TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL, source_ref TEXT NOT NULL,
        due_at REAL NOT NULL, state TEXT NOT NULL DEFAULT 'pending', created_at REAL NOT NULL,
        settled_at REAL, settled_by TEXT NOT NULL DEFAULT '')""",
    """CREATE UNIQUE INDEX IF NOT EXISTS wake_reasons_event
        ON wake_reasons(goal_id, code, source_ref) WHERE origin='event'""",
    """CREATE INDEX IF NOT EXISTS wake_reasons_pending
        ON wake_reasons(goal_id, state, due_at)""",
    """CREATE TABLE IF NOT EXISTS wakeups(
        goal_id TEXT NOT NULL, brain_id TEXT NOT NULL, kind TEXT NOT NULL, due_at REAL NOT NULL,
        reason TEXT DEFAULT '', updated_at REAL NOT NULL, PRIMARY KEY(goal_id, kind))""",
    "CREATE INDEX IF NOT EXISTS wakeups_due ON wakeups(due_at)",
    """CREATE TABLE IF NOT EXISTS wake_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT NOT NULL, brain_id TEXT NOT NULL,
        wake_kind TEXT NOT NULL, policy_version TEXT NOT NULL, decision TEXT NOT NULL,
        revision INTEGER NOT NULL, seen_json TEXT DEFAULT '[]', served_json TEXT DEFAULT '[]',
        codes_json TEXT DEFAULT '[]', why TEXT DEFAULT '', action_id TEXT DEFAULT '',
        error_code TEXT DEFAULT '', signature TEXT DEFAULT '', next_code TEXT DEFAULT '',
        model_calls INTEGER DEFAULT 0, chain_start INTEGER DEFAULT 0, met_count INTEGER,
        next_due_at REAL, created_at REAL NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS wake_log_goal ON wake_log(goal_id, id)",
)


def slot_of(code):
    return _SLOTS.get(code, CHECK)


def guard_text(guards):
    """The guards in words, for a notice."""
    words = []
    for guard in guards:
        if isinstance(guard, dict):
            guard = next((guard[k] for k in ("text", "label", "title", "name", "description")
                          if isinstance(guard.get(k), str)), "")
        if isinstance(guard, str) and guard.strip():
            words.append(guard.strip())
    return "; ".join(words)


def _sign(mark):
    return hashlib.sha256(str(mark).encode("utf-8", "replace")).hexdigest()


def _timer_ref(step=0, sign=""):
    """How far a repeating timer has backed off lives in its own source_ref, so a lost
    or trimmed log changes nothing."""
    return "t:%d:%s:%s" % (step, sign, uuid.uuid4().hex)


def _read_ref(ref):
    """(step, sign); an older release's reference reads as the first step."""
    parts = ref.split(":")
    if len(parts) == 4 and parts[0] == "t" and parts[1].isdigit():
        return int(parts[1]), parts[2]
    return 0, None


class WakeBook:
    """`post` is `GoalNotices.post`. `on_unused(conn, goal_id, rows)` runs inside the
    transaction whenever method_followup or method_trial reasons are closed unused.
    `guard_blocks` are the block_reason values meaning "stopped for good by a guard"."""

    def __init__(self, store, post, on_unused=None, guard_blocks=("guard",)):
        self.store, self.post = store, post
        self.on_unused = on_unused or (lambda conn, goal_id, rows: None)
        self.guard_blocks = guard_blocks
        self.ledger = policy.Ledger(store)

    # -- setup

    def prepare(self, conn=None, now=None):
        """Tables, plus reasons for goals from before there were any."""
        now = clock(now)
        with self.store.writing(conn) as c:
            fresh = not has_table(c, "wake_reasons")
            for sql in _TABLES:
                c.execute(sql)
            self.ledger.prepare(c)
            if fresh and has_table(c, "goals"):
                self._rebuild(c, now)

    def _rebuild(self, c, now):
        goals = self.store.rows("SELECT * FROM goals WHERE status='active'", (), c)
        last_work = {a["goal_id"]: a["created_at"] for a in policy.work_actions(
            self.store, [g["id"] for g in goals], c) if a["status"] != "cancelled"}
        words = {}
        for word in self.store.rows(
                "SELECT e.id, e.goal_id, e.created_at FROM goal_events e JOIN goals g "
                "ON g.id=e.goal_id AND g.revision=e.revision WHERE g.status='active' "
                "AND e.kind LIKE 'feedback.%' AND e.kind<>'feedback.goal_fit_rejected' "
                "ORDER BY e.id", (), c):
            words.setdefault(word["goal_id"], []).append(word)
        for goal in goals:
            worked = last_work.get(goal["id"])
            if worked is None:
                self._insert(c, goal, "created", "event", "rev:%d" % goal["revision"],
                             goal["created_at"], goal["created_at"])
            for word in words.get(goal["id"], ()):
                if worked is None or word["created_at"] > worked:
                    self._insert(c, goal, "feedback", "event", "fb:%d" % word["id"],
                                 word["created_at"], word["created_at"])
            self._adopt_schedule(c, goal, now)
            self._arm(c, goal, now + policy.GUARD_EVERY, now)
            self.refresh(goal["id"], c, now)

    def _adopt_schedule(self, c, goal, now):
        """A schedule nobody can explain becomes a plain look."""
        row = self._schedule_row(c, goal["id"], WORK)
        if row and not row["reason"].startswith(RUNNING) and not self._pending(c, goal["id"], WORK):
            self._insert(c, goal, "review", "timer", _timer_ref(), row["due_at"], now)

    def after_open(self, conn=None, now=None):
        """Each time the store opens: settle what an older release worked on without
        saying so, then recompute every schedule."""
        now = clock(now)
        with self.store.writing(conn) as c:
            events = self.store.rows(
                "SELECT r.* FROM wake_reasons r JOIN goals g ON g.id=r.goal_id "
                "WHERE g.status='active' AND r.state='pending' AND r.origin='event' "
                "ORDER BY r.id", (), c)
            works = {}
            for action in policy.work_actions(self.store, {e["goal_id"] for e in events}, c):
                if "wake_reasons" not in open_json(action["intent_json"]):
                    works.setdefault((action["goal_id"], action["revision"]), []).append(action)
            for event in events:
                arrived = max(event["created_at"], event["due_at"])
                server = next((a["id"] for a in works.get((event["goal_id"], event["revision"]), ())
                               if a["created_at"] > arrived), None)
                if server:
                    self._settle(c, event["goal_id"], [event], "served", server, now,
                                 event["code"])
            for goal in self.store.rows(
                    "SELECT * FROM goals WHERE status='active' OR id IN "
                    "(SELECT goal_id FROM wakeups WHERE kind<>'settle')", (), c):
                if goal["status"] == "active":
                    self._adopt_schedule(c, goal, now)
                self.refresh(goal["id"], c, now)

    # -- events and timers

    def record(self, goal_id, code, source_ref, revision=None, due_at=None, wake_at=None,
               conn=None, now=None):
        """Something happened. True when new, False for a repeat or a closed goal.
        `wake_at` wakes the goal at another time than the reason falls due."""
        now = clock(now)
        with self.store.writing(conn) as c:
            goal = self._open_goal(c, goal_id, None)
            if goal is None or self._event(c, goal_id, code, source_ref):
                return False
            due = now if due_at is None else float(due_at)
            self._insert(c, goal, code, "event", source_ref, due, now, revision)
            if code in policy.FIRST_STEPS:
                at_once = code == "assigned"
                self._arm(c, goal, now if at_once else now + policy.GUARD_EVERY, now, at_once)
            self.refresh(goal_id, c, now)
            row = self._schedule_row(c, goal_id, WORK)
            busy = row and row["reason"].startswith(RUNNING) and row["due_at"] > now
            held = self._held(goal, self._pending(c, goal_id, WORK), now)
            if not busy and wake_at is not None:
                self._put(c, goal, WORK, float(wake_at), NEWS + code, now)
            elif not busy and held and (row is None or due < row["due_at"]):
                self._put(c, goal, WORK, due, NEWS + code, now)
            return True

    def set_timer(self, goal_id, code, due_at, revision=None, conn=None, now=None, source_ref=""):
        """Set the one timer of this code's class. None, and nothing written, unless the
        goal is open and still at `revision` (default: whatever it is now)."""
        now = clock(now)
        with self.store.writing(conn) as c:
            goal = self._open_goal(c, goal_id, revision)
            if goal is None:
                return None
            self._settle(c, goal_id, self._timers(c, goal_id, (slot_of(code),)), "superseded",
                         "replaced", now)
            made = self._insert(c, goal, code, "timer", source_ref or _timer_ref(), due_at, now)
            c.execute("DELETE FROM wake_reasons WHERE goal_id=? AND origin='timer' "
                      "AND state<>'pending' AND settled_at<? AND id NOT IN (SELECT MAX(id) FROM "
                      "wake_reasons WHERE goal_id=? AND origin='timer' GROUP BY code)",
                      (goal_id, now - OLD_TIMER, goal_id))
            self.refresh(goal_id, c, now)
            return made

    def cancel(self, goal_id, slots, revision=None, conn=None, now=None):
        """Drop pending timers of these classes (RETRY, OBSERVE, TRIAL, REVIEW, PREPARE, CHECK)."""
        now = clock(now)
        with self.store.writing(conn) as c:
            if self._open_goal(c, goal_id, revision):
                self._settle(c, goal_id, self._timers(c, goal_id, slots), "superseded",
                             "cancelled", now)
                self.refresh(goal_id, c, now)

    def rest(self, goal_id, revision, conn=None, now=None):
        """Waiting for the owner, or stuck: no retry and no routine look remains."""
        self.cancel(goal_id, (RETRY, CHECK), revision, conn, now)

    def plan_retry(self, goal_id, revision, code, progress, rounds_left, reset_at=None,
                   conn=None, now=None):
        """Set the next automatic attempt if allowed. Returns {why, due_at}; `why` is
        empty when it is set. `reset_at`: when the provider's quota comes back."""
        now = clock(now)
        why = policy.may_retry(progress, rounds_left)
        if why:
            return {"why": why, "due_at": None}
        with self.store.writing(conn) as c:
            step = 0
            if code == "retry_not_met":
                step = self._retry_step(c, goal_id, revision)
                due = now + policy.backoff(policy.RETRY_FIRST, step, policy.RETRY_MAX)
            else:
                due = now + policy.error_delay(progress["fails"])
                if reset_at is not None:
                    due = max(due, float(reset_at) + policy.QUOTA_MARGIN)
            made = self.set_timer(goal_id, code, due, revision, c, now, _timer_ref(step))
        return {"why": "" if made else "changed", "due_at": due if made else None}

    def _retry_step(self, c, goal_id, revision):
        """One more than the retry that opened the last round, 0 after a fresh start."""
        last = self.store.row(
            "SELECT * FROM wake_reasons WHERE goal_id=? AND revision=? AND origin='timer' "
            "AND code='retry_not_met' AND state='served' AND settled_by LIKE 'act@_%' ESCAPE '@' "
            "ORDER BY id DESC LIMIT 1", (goal_id, revision), c)
        if last is None or self.store.row(
                "SELECT 1 FROM wake_reasons WHERE goal_id=? AND revision=? AND origin='event' "
                "AND state='served' AND settled_at>=? AND code IN (%s)"
                % marks(policy.FRESH_START),
                (goal_id, revision, last["settled_at"]) + policy.FRESH_START, c):
            return 0
        return _read_ref(last["source_ref"])[0] + 1

    def plan_review(self, goal_id, revision, mark, met, deadline=None, conn=None, now=None):
        """Set the next routine look; `mark` stands for the judgement and the file, and a
        new one starts close looks again. Reports a passed deadline once. Returns the time."""
        now, deadline = clock(now), policy.read_deadline(deadline)
        with self.store.writing(conn) as c:
            if self._open_goal(c, goal_id, revision) is None:
                return None
            if deadline is not None and deadline <= now and not met:
                self.post(goal_id, "goal.deadline_passed", {"at": deadline},
                          "deadline_passed:%d" % revision, revision, c, now)
            planned, step = self._next_step(c, goal_id, revision, ("review", "deadline"),
                                            _sign(mark), now)
            if planned:
                return planned
            due, code = policy.next_look(now, step, deadline)
            self.set_timer(goal_id, code, due, revision, c, now, _timer_ref(step, _sign(mark)))
            return due

    def plan_drift(self, goal_id, revision, mark="", conn=None, now=None):
        """The owner edited the product: look again, ever less often. A look already
        planned stays where it is."""
        now = clock(now)
        with self.store.writing(conn) as c:
            planned, step = self._next_step(c, goal_id, revision, ("drift_recheck",),
                                            _sign(mark), now, keep_any=True)
            if planned:
                return planned
            due = now + policy.backoff(policy.DRIFT_FIRST, step, policy.DRIFT_MAX)
            made = self.set_timer(goal_id, "drift_recheck", due, revision, c, now,
                                  _timer_ref(step, _sign(mark)))
            return due if made else None

    def _next_step(self, c, goal_id, revision, codes, sign, now, keep_any=False):
        """(time already planned or None, back-off step for a new timer)."""
        last = self.store.row(
            "SELECT * FROM wake_reasons WHERE goal_id=? AND revision=? AND origin='timer' "
            "AND code IN (%s) ORDER BY id DESC LIMIT 1" % marks(codes),
            (goal_id, revision) + codes, c)
        if last is None:
            return None, 0
        step, was = _read_ref(last["source_ref"])
        if last["state"] == "pending" and last["due_at"] > now and (keep_any or was == sign):
            return last["due_at"], 0
        return None, (step + (last["due_at"] <= now) if was == sign else 0)

    # -- guard watch

    def watch(self, goal_id, at=None, conn=None, now=None):
        """An open goal with guards keeps exactly one planned observation; one already
        planned stays, unless `at` is earlier. No guards, no watch."""
        now = clock(now)
        with self.store.writing(conn) as c:
            goal = self._open_goal(c, goal_id, None)
            if goal:
                self._arm(c, goal, now + policy.GUARD_EVERY if at is None else at, now,
                          pull=at is not None)
                self.refresh(goal_id, c, now)

    def _arm(self, c, goal, at, now, pull=False):
        planned = self._pending(c, goal["id"], OBSERVE)
        if not self.guards(goal["id"], goal["revision"], c):
            self._settle(c, goal["id"], planned, "superseded", "no_guards", now)
        elif planned:
            self._settle(c, goal["id"], planned[1:], "superseded", "replaced", now)
            due = min(planned[0]["due_at"], at) if pull else planned[0]["due_at"]
            c.execute("UPDATE wake_reasons SET revision=?, due_at=? WHERE id=?",
                      (goal["revision"], due, planned[0]["id"]))
        else:
            self._insert(c, goal, "guard_observe", "timer", _timer_ref(), at, now)

    def guards(self, goal_id, revision, conn=None):
        row = self.store.row("SELECT frame_json FROM goal_revisions WHERE goal_id=? "
                             "AND revision=?", (goal_id, revision), conn)
        found = open_json(row["frame_json"]).get("guards") if row else None
        return found if isinstance(found, list) else []

    # -- closing and returning reasons

    def serve(self, goal_id, ids, by, opened="", conn=None, now=None):
        """Mark reasons served by `by`. `opened` is the code that opened the round.
        Returns the rows this call really closed."""
        now, ids = clock(now), set(ids)
        with self.store.writing(conn) as c:
            rows = [r for r in self._pending(c, goal_id) if r["id"] in ids]
            self._settle(c, goal_id, rows, "served", by, now, opened)
            self.refresh(goal_id, c, now)
            return rows

    def serve_decision(self, wake, decision, by="", has_work=True, blocked=False,
                       conn=None, now=None):
        """Close what this wake's outcome really answered, and only that. `blocked`
        when the goal could not go on whatever `decide` said."""
        kind, why, rows = decision["decision"], decision["why"], wake["reasons"]
        if blocked or kind == policy.EXHAUSTED or why == policy.PREPARE_WAIT:
            rows = [r for r in rows if r["origin"] == "timer"
                    and slot_of(r["code"]) in (CHECK, REVIEW, PREPARE)]
        elif kind == policy.EVALUATE and why not in (policy.MET, policy.HUMAN):
            keep = policy.OWNER_WORDS + policy.REVIEWER
            if not has_work:
                keep += policy.FIRST_STEPS
            rows = [r for r in rows if r["code"] not in keep]
        return self.serve(wake["goal_id"], [r["id"] for r in rows], by or kind,
                          "" if blocked else decision["code"], conn, now)

    def release(self, goal_id, action, conn=None, now=None):
        """The round never reached the model: what it had taken waits again."""
        now = clock(now)
        with self.store.writing(conn) as c:
            taken = self.store.rows("SELECT * FROM wake_reasons WHERE goal_id=? AND settled_by=? "
                                    "AND state='served'", (goal_id, action), c)
            newer = {slot_of(r["code"]) for r in self._pending(c, goal_id)
                     if r["origin"] == "timer"}
            back = [r["id"] for r in taken
                    if r["origin"] == "event" or slot_of(r["code"]) not in newer]
            for part in batches(back):
                c.execute("UPDATE wake_reasons SET state='pending', settled_at=NULL, "
                          "settled_by='' WHERE id IN (%s)" % marks(part), part)
            self.refresh(goal_id, c, now)
            return len(back)

    def withdraw(self, goal_id, code, source_refs, conn=None, now=None):
        """The owner took a reaction back. Pending sources go; one already serving a
        round stays as evidence but can no longer return. Returns how many went."""
        now, gone = clock(now), 0
        refs = [source_refs] if isinstance(source_refs, str) else source_refs
        with self.store.writing(conn) as c:
            for ref in refs:
                row = self._event(c, goal_id, code, ref)
                if row and row["state"] == "pending":
                    self._settle(c, goal_id, [row], "superseded", "reaction_changed", now)
                    gone += 1
                elif row and row["state"] == "served" \
                        and not row["settled_by"].startswith("reaction_changed"):
                    c.execute("UPDATE wake_reasons SET settled_by=? WHERE id=?",
                              (("reaction_changed:" + row["settled_by"])[:80], row["id"]))
            self.refresh(goal_id, c, now)
        return gone

    def end(self, goal_id, conn=None, now=None):
        """The goal is over: no reasons, no schedule. A publish being settled stays."""
        now = clock(now)
        with self.store.writing(conn) as c:
            self._settle(c, goal_id, self._pending(c, goal_id), "superseded", "goal_closed", now)
            c.execute("DELETE FROM wakeups WHERE goal_id=? AND kind<>'settle'", (goal_id,))

    def _settle(self, c, goal_id, rows, state, by, now, opened=""):
        for part in batches([r["id"] for r in rows]):
            c.execute("UPDATE wake_reasons SET state=?, settled_at=?, settled_by=? "
                      "WHERE id IN (%s)" % marks(part), [state, now, str(by)[:80]] + part)
        unused = [r for r in rows if r["code"] in policy.METHODS and r["code"] != opened]
        if unused:
            self.on_unused(c, goal_id, unused)

    # -- the real schedule

    def refresh(self, goal_id, conn=None, now=None, done=None):
        """Recompute the schedule from the reasons. `done` is the wake being finished;
        without it a wake in progress keeps its claim. Returns {kind: (due, code)}."""
        now, planned = clock(now), {}
        with self.store.writing(conn) as c:
            goal = self._open_goal(c, goal_id, None)
            if goal is None:
                self.end(goal_id, c, now)
                return planned
            pending = self._pending(c, goal_id)
            if any(r["revision"] != goal["revision"] for r in pending
                   if r["wake_kind"] == OBSERVE):
                self._arm(c, goal, now, now)
            self._settle(c, goal_id, [r for r in pending if r["wake_kind"] != OBSERVE
                                      and r["revision"] < goal["revision"]],
                         "superseded", "old_revision", now)
            pending = self._pending(c, goal_id)
            for kind in (WORK, OBSERVE):
                row = self._schedule_row(c, goal_id, kind)
                mine = done if done and done["kind"] == kind else None
                running = row and row["reason"].startswith(RUNNING)
                if running and row["due_at"] > now \
                        and not (mine and row["reason"] == RUNNING + mine["token"]):
                    continue
                best = self._earliest(goal, [r for r in pending if r["wake_kind"] == kind],
                                      None if running else row, mine, now)
                if best:
                    self._put(c, goal, kind, best[0], best[1], now)
                    planned[kind] = best[0], best[1].replace(NEWS, "")
                elif row:
                    c.execute("DELETE FROM wakeups WHERE goal_id=? AND kind=?", (goal_id, kind))
        return planned

    def _earliest(self, goal, rows, row, done, now):
        """(due, text) of the first thing allowed to pull this goal, or None."""
        held = bool(rows) and rows[0]["wake_kind"] == WORK and self._held(goal, rows, now)
        seen = {r["id"] for r in done["reasons"]} if done else ()
        pulls = [(now + IDLE_HOLD if r["id"] in seen and r["due_at"] <= now else r["due_at"],
                  r["code"]) for r in rows if not held or r["code"] in policy.PARKED_CHECKS]
        events = [r for r in rows if r["origin"] == "event"]
        if row and any(NEWS + r["code"] == row["reason"] for r in events):
            pulls.append((row["due_at"], row["reason"]))
        if done and held:  # what arrived while the wake ran still deserves its look
            pulls += [(now, NEWS + r["code"]) for r in events
                      if r["id"] > done["last_id"] and r["due_at"] <= now]
        return min(pulls) if pulls else None

    @staticmethod
    def _held(goal, rows, now):
        """Parked, or waiting out a failed preparation: only checks pull the schedule."""
        return bool(goal["paused"] or goal["run_state"] in ("blocked", "paused")
                    or (goal["run_state"] == "waiting" and goal["block_reason"] in PARKED_WAITS)
                    or WakeBook._prepare_failed(goal, rows, now) is not None)

    @staticmethod
    def _prepare_failed(goal, rows, now):
        """When preparation failed, while its recheck is still ahead; else None."""
        if goal["block_reason"] != "prepare_error":
            return None
        return next((r["created_at"] for r in rows
                     if r["code"] == "prepare_recheck" and r["due_at"] > now), None)

    def set_settle(self, goal_id, due_at, exact=False, conn=None, now=None):
        """Plan the completion of a committed publish; an earlier time wins unless `exact`."""
        with self.store.writing(conn) as c:
            goal, row = self._goal(c, goal_id), self._schedule_row(c, goal_id, SETTLE)
            if goal:
                due = due_at if exact or row is None else min(row["due_at"], due_at)
                self._put(c, goal, SETTLE, due, SETTLE, clock(now))

    def clear_settle(self, goal_id, conn=None):
        with self.store.writing(conn) as c:
            c.execute("DELETE FROM wakeups WHERE goal_id=? AND kind='settle'", (goal_id,))

    # -- one wake

    def claim(self, now, hold, ready, skip=()):
        """Take the wake that is due longest among brains `ready(brain)` accepts, for
        `hold` seconds. None when there is nothing to take."""
        due = self.store.rows("SELECT brain_id, MIN(due_at) AS first FROM wakeups "
                              "WHERE due_at<=? GROUP BY brain_id ORDER BY first", (now,))
        for part in batches(r["brain_id"] for r in due if ready(r["brain_id"])):
            wake = self._claim_in(part, now, hold, skip)
            if wake:
                return wake
        return None

    def _claim_in(self, brains, now, hold, skip):
        with self.store.writing() as c:
            for row in self.store.rows(
                    "SELECT * FROM wakeups WHERE due_at<=? AND brain_id IN (%s) "
                    "ORDER BY due_at, goal_id, kind LIMIT ?" % marks(brains),
                    [now] + brains + [len(skip) + ROWS_A_CLAIM], c):
                goal_id, kind = row["goal_id"], row["kind"]
                if (goal_id, kind) in skip:
                    continue
                goal, reasons = self._goal(c, goal_id), []
                if goal is None:
                    c.execute("DELETE FROM wakeups WHERE goal_id=?", (goal_id,))
                    continue
                if kind != SETTLE:
                    if goal["status"] == "active":
                        reasons = [r for r in self._pending(c, goal_id, kind)
                                   if r["due_at"] <= now and r["revision"] == goal["revision"]]
                        if (row["reason"] or "").startswith(NEWS):
                            reasons = reasons or [None]
                    if not reasons:
                        self.refresh(goal_id, c, now)
                        continue
                token = uuid.uuid4().hex
                self._put(c, goal, kind, now + hold, RUNNING + token, now)
                last = self.store.row("SELECT MAX(id) AS id FROM wake_reasons", (), c)["id"]
                return {"goal_id": goal_id, "brain_id": goal["brain_id"], "kind": kind,
                        "revision": goal["revision"], "reasons": [r for r in reasons if r],
                        "token": token, "last_id": last or 0, "logged": False}
        return None

    def finish(self, wake, decision, why="", action_id="", error_code="", signature="",
               model_calls=0, met_count=None, conn=None, now=None):
        """One log line for a wake, then the schedule, freeing the claim. A log that
        cannot be written never spoils the wake."""
        now, goal_id = clock(now), wake["goal_id"]
        with self.store.writing(conn) as c:
            following = self.refresh(goal_id, c, now, wake).get(wake["kind"], (None, ""))
            try:
                seen = [r["id"] for r in wake["reasons"]]
                waiting = {r["id"] for r in self._pending(c, goal_id)}
                last = self.store.row("SELECT signature FROM wake_log WHERE goal_id=? "
                                      "ORDER BY id DESC LIMIT 1", (goal_id,), c)
                c.execute(
                    "INSERT INTO wake_log(goal_id,brain_id,wake_kind,policy_version,decision,"
                    "revision,seen_json,served_json,codes_json,why,action_id,error_code,signature,"
                    "next_code,model_calls,chain_start,met_count,next_due_at,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (goal_id, wake["brain_id"], wake["kind"], policy.POLICY, decision,
                     wake["revision"], to_json(seen), to_json([i for i in seen if i not in waiting]),
                     to_json(sorted({r["code"] for r in wake["reasons"]})), str(why)[:300],
                     action_id, error_code, signature, following[1], int(model_calls),
                     int(last is None or last["signature"] != signature), met_count,
                     following[0], now))
                c.execute("DELETE FROM wake_log WHERE goal_id=? AND id<=(SELECT id FROM wake_log "
                          "WHERE goal_id=? ORDER BY id DESC LIMIT 1 OFFSET ?)",
                          (goal_id, goal_id, LOG_KEPT))
            except (sqlite3.Error, TypeError, ValueError):
                log.exception("wake log not written for goal %s", goal_id)
        wake["logged"] = True

    def note(self, goal_id, decision, conn=None, now=None, **fields):
        """A log line outside any wake, such as adopting a version written in chat."""
        with self.store.writing(conn) as c:
            goal = self._goal(c, goal_id)
            if goal:
                self.finish({"goal_id": goal_id, "brain_id": goal["brain_id"], "kind": WORK,
                             "revision": goal["revision"], "reasons": [], "token": "",
                             "last_id": float("inf")}, decision, conn=c, now=now, **fields)

    def settle_again(self, wake, now=None):
        """A publish the authority part neither finished nor moved is tried again soon."""
        with self.store.writing() as c:
            c.execute("UPDATE wakeups SET due_at=?, reason='settle' WHERE goal_id=? "
                      "AND kind='settle' AND reason=?",
                      (clock(now) + SETTLE_AGAIN, wake["goal_id"], RUNNING + wake["token"]))

    def wake_agent(self, brain, key, conn=None, now=None):
        """Auto came on, or the agent came back: look at its open goals at once."""
        now, woken = clock(now), 0
        with self.store.writing(conn) as c:
            for goal in self.store.rows(
                    "SELECT g.*, r.config_version FROM goals g JOIN goal_agents a "
                    "ON a.goal_id=g.id JOIN resonance_agents r ON r.agent_key=a.agent_key "
                    "WHERE a.agent_key=? AND g.brain_id=? AND g.status='active' "
                    "ORDER BY g.created_at", (key, brain), c):
                if goal["run_state"] == "blocked" and goal["block_reason"] in self.guard_blocks:
                    continue  # only the owner reopens what a guard stopped
                self.watch(goal["id"], now, c, now)
                if not goal["paused"]:
                    woken += self.record(goal["id"], "agent_enabled", "agent:%s:%d" % (
                        key, goal["config_version"]), conn=c, now=now)
        return woken

    # -- reading

    def facts(self, wake, conn=None, now=None):
        """What `decide` needs from the store: has_work, rounds_left, progress,
        prepare_failed_at. The rest comes from the part that does the work."""
        now, goal_id = clock(now), wake["goal_id"]
        with self.store.reading(conn) as c:
            goal = self._goal(c, goal_id)
            progress = self.ledger.progress(goal_id, goal["revision"], c)
            done = any(a["status"] != "cancelled"
                       for a in policy.work_actions(self.store, [goal_id], c))
            return {"has_work": done or progress["best"] >= 0,
                    "rounds_left": (goal["budget_calls"] or 0) - (goal["calls_used"] or 0),
                    "progress": progress, "prepare_failed_at": self._prepare_failed(
                        goal, self._pending(c, goal_id, WORK), now)}

    def state_of(self, goal_id, code, source_ref, conn=None):
        row = self._event(conn, goal_id, code, source_ref)
        return row and row["state"]

    def reasons(self, brain, goal_id, state="pending"):
        return self._read(brain, "SELECT * FROM wake_reasons WHERE goal_id=? AND state=? "
                          "ORDER BY due_at, id", (goal_id, state))

    def due_reasons(self, brain, goal_id, kind=WORK, now=None):
        return [r for r in self.reasons(brain, goal_id)
                if r["wake_kind"] == kind and r["due_at"] <= clock(now)]

    def schedule(self, brain, goal_id):
        """The goal's `wakeups` rows, `running` telling a wake in progress."""
        return [dict(r, running=(r["reason"] or "").startswith(RUNNING)) for r in self._read(
            brain, "SELECT * FROM wakeups WHERE goal_id=? ORDER BY due_at", (goal_id,))]

    def log(self, brain, goal_id, limit=LOG_KEPT, revision=None):
        return self._read(brain, "SELECT * FROM wake_log WHERE goal_id=? AND (? IS NULL OR "
                          "revision=?) ORDER BY id DESC LIMIT ?",
                          (goal_id, revision, revision, limit))[::-1]

    def _read(self, brain, sql, args):
        """Rows of this brain only: anyone else's goal reads as empty."""
        return [r for r in self.store.rows(sql, args) if r["brain_id"] == brain]

    # -- small pieces

    def _goal(self, c, goal_id):
        return self.store.row("SELECT * FROM goals WHERE id=?", (goal_id,), c)

    def _open_goal(self, c, goal_id, revision):
        goal = self._goal(c, goal_id)
        if goal and goal["status"] == "active" and revision in (None, goal["revision"]):
            return goal
        return None

    def _pending(self, c, goal_id, kind=None):
        rows = self.store.rows("SELECT * FROM wake_reasons WHERE goal_id=? AND state='pending' "
                               "ORDER BY due_at, id", (goal_id,), c)
        return [r for r in rows if kind in (None, r["wake_kind"])]

    def _timers(self, c, goal_id, slots):
        return [r for r in self._pending(c, goal_id)
                if r["origin"] == "timer" and slot_of(r["code"]) in slots]

    def _event(self, c, goal_id, code, ref):
        return self.store.row("SELECT * FROM wake_reasons WHERE goal_id=? AND code=? "
                              "AND source_ref=? AND origin='event'", (goal_id, code, ref), c)

    def _schedule_row(self, c, goal_id, kind):
        row = self.store.row("SELECT * FROM wakeups WHERE goal_id=? AND kind=?",
                             (goal_id, kind), c)
        return row and dict(row, reason=row["reason"] or "")

    @staticmethod
    def _put(c, goal, kind, due, reason, now):
        c.execute("INSERT OR REPLACE INTO wakeups(goal_id,brain_id,kind,due_at,reason,updated_at) "
                  "VALUES(?,?,?,?,?,?)",
                  (goal["id"], goal["brain_id"], kind, due, reason[:200], now))

    @staticmethod
    def _insert(c, goal, code, origin, ref, due, now, revision=None):
        kind = OBSERVE if code == "guard_observe" else WORK
        return c.execute(
            "INSERT INTO wake_reasons(goal_id,brain_id,wake_kind,code,origin,slot,revision,"
            "source_ref,due_at,state,created_at) VALUES(?,?,?,?,?,?,?,?,?,'pending',?)",
            (goal["id"], goal["brain_id"], kind, code, origin,
             slot_of(code) if origin == "timer" else "",
             goal["revision"] if revision is None else revision, ref, float(due), now)).lastrowid
