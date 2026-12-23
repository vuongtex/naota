"""The background beat: hand due goals to the part that works, watch guards, close
stuck goals, deliver news."""
import asyncio
import inspect
import logging

import goal_policy as policy
from goal_notices import EXPIRE_DAYS, LOST, PENDING, tick_paused
from goal_wakes import OBSERVE, SETTLE, WORK, guard_text
from goal_base import HOST, clock, to_json

log = logging.getLogger(__name__)

GOALS_A_BEAT = 3  # this and the next two: thu_con_so.py
SWEEP_EVERY = 10 * policy.MINUTE - policy.QUEUE
CLAIM_MARGIN = policy.QUEUE
STUCK_AFTER = EXPIRE_DAYS * policy.DAY
STUCK_BLOCKS = ("engine_blocked", "engine_build", "budget", "budget_maker", "budget_reviewer")


async def call(fn, *args):
    """Await `fn`, sending blocking functions to a thread."""
    if inspect.iscoroutinefunction(fn):
        return await fn(*args)
    result = await asyncio.to_thread(fn, *args)
    return await result if inspect.isawaitable(result) else result


class GoalHeart:
    """`registry` answers the gate. Handed in, plain or async:
    `work(wake)` runs one due goal and ends with `book.finish(wake, ...)`;
    `settle(wake)` completes a committed publish;
    `measure(goal_id, brain)` gives {"status": "ok" | "broken" | "unknown", ...};
    `stop(goal_id, brain, measured)` blocks a goal for good;
    `keep(goal_id, brain, measured)` stores a measurement;
    `send(message)` posts one notice, True once the owner has it.
    Plain only: `release_rounds(conn, goal_id)` returns held rounds inside a transaction;
    `brain_ready(brain)` tells whether a brain opens now;
    `round_seconds()` is the longest a round may take."""

    def __init__(self, book, notices, registry, work, settle, measure, stop, keep, send,
                 release_rounds, brain_ready, round_seconds):
        self.store, self.book, self.notices, self.registry = book.store, book, notices, registry
        self.work, self.settle, self.send = work, settle, send
        self.measure, self.stop, self.keep = measure, stop, keep
        self.release_rounds, self.brain_ready = release_rounds, brain_ready
        self.round_seconds = round_seconds
        self._busy, self._swept = False, None

    async def beat(self, now=None):
        """One beat, every 30 seconds. Skipped while the previous one still runs."""
        if self._busy or tick_paused():
            return
        self._busy = True
        try:
            await self._beat(now)
        finally:
            self._busy = False

    async def _beat(self, now):
        if not await call(self.store.exists):
            return
        if self._swept is None or not 0 <= clock(now) - self._swept < SWEEP_EVERY:
            self._swept = clock(now)
            await self._guarded(call(self.close_stuck, now))
        look = await self._deliver(now)
        if look["due"] is None or look["due"] > clock(now):
            return
        done, opens = set(), {}

        def ready(brain):
            if brain not in opens:
                try:
                    opens[brain] = bool(self.brain_ready(brain))
                except Exception:
                    opens[brain] = False
            return opens[brain]

        while len(done) < GOALS_A_BEAT:
            # One claim at a time: a claim must not age while other goals run.
            wake = await call(self.book.claim, clock(now),
                              self.round_seconds() + CLAIM_MARGIN, ready, frozenset(done))
            if wake is None:
                break
            done.add((wake["goal_id"], wake["kind"]))
            await self._run(wake, now)
            await self._deliver(now)

    async def _deliver(self, now):
        """The single question an idle beat costs, then any news."""
        look = await call(self.store.row, "SELECT (SELECT MIN(due_at) FROM wakeups) AS due, "
                          "EXISTS(%s) AS mail" % PENDING)
        if look["mail"]:
            await self._guarded(self.notices.deliver(self.send, call, now))
        return look

    @staticmethod
    async def _guarded(step):
        try:
            await step
        except Exception:
            log.exception("a step of the goal beat failed")

    async def _run(self, wake, now):
        kind, error = wake["kind"], ""
        try:
            await call({WORK: self.work, OBSERVE: self.observe, SETTLE: self.settle}[kind],
                       *((wake, now) if kind == OBSERVE else (wake,)))
        except Exception as problem:
            error = type(problem).__name__
            log.exception("%s of goal %s failed", kind, wake["goal_id"])
        if kind == SETTLE:
            await self._guarded(call(self.book.settle_again, wake, now))
        elif not wake["logged"]:
            decision = OBSERVE if kind == OBSERVE else "blocked" if error else policy.EVALUATE
            await self._guarded(call(lambda: self.book.finish(
                wake, decision, "stopped by an error" if error else "no result given",
                error_code=error, now=now)))

    # -- guards

    async def observe(self, wake, now=None):
        """Look at a goal's guards once. Never runs a model, never touches work reasons."""
        goal_id, brain = wake["goal_id"], wake["brain_id"]
        key = await call(self.registry.goal_owner, goal_id)
        _, code = await call(self.registry.gate, brain, key, None, now)
        guards = await call(self.book.guards, goal_id, wake["revision"])
        seen = "no guards"
        if guards and not code:
            measured = await call(self.measure, goal_id, brain)
            seen = str(measured.get("status") or policy.UNKNOWN)
            await call(self.stop if seen == "broken" else self.keep, goal_id, brain, measured)
        await call(self._observed, wake, key, bool(guards and code), guards, seen, now)

    def _observed(self, wake, key, lost, guards, seen, now):
        goal_id = wake["goal_id"]
        with self.store.writing() as c:
            self.book.serve(goal_id, [r["id"] for r in wake["reasons"]], OBSERVE, conn=c, now=now)
            # Asked again here: Auto may have come back since, and with it the watch.
            agent, code = self.registry.gate_on(c, wake["brain_id"], key)
            if lost and code:
                seen = code
                self.book.cancel(goal_id, (OBSERVE,), conn=c, now=now)
                self.notices.post(
                    goal_id, LOST, {"reason": code, "guards": guard_text(guards)},
                    "monitoring_lost:%s:%d:%s" % (
                        key or "-", agent["config_version"] if agent else 0, code),
                    wake["revision"], c, now)
            elif seen != "broken":
                self.book.watch(goal_id, conn=c, now=now)
            self.book.finish(wake, OBSERVE, seen, conn=c, now=now)

    # -- goals stuck for good

    def close_stuck(self, now=None):
        """Close goals blocked for days on something Naota cannot fix. Returns how many."""
        now, closed = clock(now), 0
        sql = ("SELECT * FROM goals WHERE status='active' AND paused=0 AND run_state='blocked' "
               "AND block_reason IN (?,?,?,?,?) AND updated_at<?")
        limits = STUCK_BLOCKS + (now - STUCK_AFTER,)
        for found in self.store.rows(sql, limits):
            try:
                with self.store.writing() as c:
                    goal = self.store.row(sql + " AND id=?", limits + (found["id"],), c)
                    if goal:
                        self._close(c, goal, now)
                closed += goal is not None
            except Exception:
                log.exception("stuck goal %s not closed", found["id"])
        return closed

    def _close(self, c, goal, now):
        goal_id, revision = goal["id"], goal["revision"]
        told = {"reason": goal["block_reason"], "days": EXPIRE_DAYS}
        idem = "expired:%s:%d" % (goal_id, revision)
        c.execute("UPDATE goals SET status='cancelled', run_state='dormant', block_reason='', "
                  "updated_at=? WHERE id=?", (now, goal_id))
        self.release_rounds(c, goal_id)
        self.book.end(goal_id, c, now)
        c.execute("INSERT INTO goal_events(goal_id,revision,kind,source,message_ref,payload_json,"
                  "by,idempotency_key,created_at) VALUES(?,?,'expired',?,'',?,?,?,?)",
                  (goal_id, revision, HOST, to_json(told), HOST, idem, now))
        self.notices.post(goal_id, "goal.expired", told, idem, revision, c, now)
