"""The background beat of the team room: recovery after a restart, starting jobs, periodic work."""

import asyncio
import contextlib
import inspect
import time

from team_directives import TOOL_ROLES
from team_job_run import Halt
from team_jobs import copy_spec, same_work
from team_kit import log, resume_enabled
from team_plan import step_key

BEAT_S = 5
STUCK_S = 900
SWEEP_S, REMIND_SWEEP_S, REMIND_AFTER_S = 60, 600, 86400
CUTS_ALLOWED = 2


class Periodic:
    def __init__(self, name, every_s, fn, first, beside):
        self.name, self.every_s, self.fn, self.first, self.beside = name, every_s, fn, first, beside
        self.due, self.started, self.task = 0.0, 0.0, None


class RoomLoop:
    def __init__(self, kit, turns, replies, jobs):
        self.kit, self.ports = kit, kit.ports
        self.turns, self.replies, self.jobs = turns, replies, jobs
        self._alarm, self._recovered = None, False
        self._periodic = []
        jobs.wake = self.wake
        self.register("orphans", SWEEP_S, self.resume_orphans, first=True)
        self.register("remind", REMIND_SWEEP_S, self.remind)
        if self.ports.ledger:
            self.register("ledger", SWEEP_S, lambda: self.ports.ledger.reconcile(turns.store), beside=True)

    def register(self, name, every_s, fn, first=False, beside=False):
        """Work done on the beat. fn is a plain function (run on a pool thread) or a coroutine function.

        first: before new jobs are claimed. beside: may take long, so it runs alongside, never on top of itself.
        """
        self._periodic.append(Periodic(name, every_s, fn, first, beside))

    def wake(self):
        """Callable from any thread."""
        if self._alarm:
            self.kit.on_loop(self._alarm.set)

    def start(self):
        self.kit.bind()
        self._alarm = asyncio.Event()
        return self.kit.spawn(self._main(), "team-loop")

    async def _main(self):
        await self.recover()
        while True:
            self._alarm.clear()
            try:
                await self.tick()
            except Exception:
                log.exception("team beat failed")
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._alarm.wait(), BEAT_S)

    async def tick(self):
        if not self.kit.db.exists():
            return  # no team yet: leave the disk untouched
        await self._due(first=True)
        await self.kit.io(self.kit.attempt, self._due_retries)
        await self.jobs.claim_ready()
        await self._due(first=False)

    async def _due(self, first):
        for work in self._periodic:
            now = time.monotonic()
            if work.first != first or now < work.due:
                continue
            if work.beside and work.task and not work.task.done():
                if now - work.started < STUCK_S:
                    continue
                work.task.cancel()
            work.due, work.started = now + work.every_s, now
            if work.beside:
                work.task = self.kit.spawn(self._do(work), f"team-{work.name}")
            else:
                await self._do(work)

    async def _do(self, work):
        try:
            if inspect.iscoroutinefunction(work.fn):
                await work.fn()
            elif work.beside:  # its own thread: a stuck one must not eat the pool that turns depend on
                await asyncio.get_running_loop().run_in_executor(None, work.fn)
            else:
                await self.kit.io(work.fn)
        except Exception:
            log.exception("team periodic work %s failed", work.name)

    def _due_retries(self):
        for task in self.ports.jobs.due_retries(self.kit.now()):
            if self.ports.jobs.unblock(task["id"], ("auto_retry",)):
                self.jobs.changed(task["team_id"], task["id"])

    def remind(self):
        """One letter per stop that the owner has left for a day."""
        kit, ports = self.kit, self.ports
        for task in ports.jobs.by_status("team_blocked"):
            at = task["updated_at"]
            if task["block_kind"] in ("auto_retry", "acceptance_checking") or at > kit.now() - REMIND_AFTER_S:
                continue
            told = ports.teams.events(task["team_id"], "blocked_reminder", task_id=task["id"])
            if any((event.get("after") or {}).get("blocked_at") == at for event in told):
                continue
            team = ports.teams.get(task["team_id"])
            if team:
                ports.teams.log(team["id"], "blocked_reminder", "host", None, {"task_id": task["id"], "blocked_at": at})
                kit.tell_owner(team, kit.say("remind", title=task["title"], team=team.get("name") or "", reason=task["block_reason"]),
                               "waiting", f"job:{task['id']}")

    # after a restart

    async def recover(self):
        """Once per start of the server, before any new job is taken."""
        if self._recovered:
            return
        self._recovered = True
        if not self.kit.db.exists():
            return  # nothing to recover, and a store made later in this run is not an old one
        for stage in (self.turns.clean_old, self._lost_sessions, self.resume_orphans):
            await self.kit.io(self.kit.attempt, stage)
        try:
            await self.replies.recover()
        except Exception:
            log.exception("recovering team replies failed")
        await self.kit.io(self.kit.quiet, "acceptance", "resume")
        await self.kit.io(self.kit.quiet, "ledger", "reconcile", self.turns.store)

    def _lost_sessions(self):
        for team_id in self.ports.teams.open_ids():
            team = self.ports.teams.get(team_id)
            if team and not self.ports.sessions.exists(team["session_id"]):
                self.jobs.close_team_without_session(team)

    def resume_orphans(self):
        """Jobs marked as running with nobody on them go back to the queue, or stop with a reason."""
        for task in self.ports.jobs.by_status("team_running"):
            owner = task.get("claimed_by") or ""
            mine = owner == self.jobs.owner
            if (mine and task["id"] in self.jobs.runs) or (not mine and self.kit.process.owner_alive(owner)):
                continue
            self.kit.attempt(self._resume, task["id"], owner)

    def _resume(self, task_id, owner):
        kit, ports, store = self.kit, self.ports, self.jobs.steps
        with kit.lock:
            task = ports.jobs.get(task_id)
            if not task or task["status"] != "team_running" or (task.get("claimed_by") or "") != owner:
                return
            steps, again, stop = self.jobs.current(task), [], None
            for step in [s for s in steps if s["status"] == "running"]:
                turn = self.turns.store.last_of_step(task_id, step["step_id"])
                if turn and turn["status"] == "refunded":
                    store.update(step["step_id"], status="queued")  # the model was never reached
                    continue
                store.update(step["step_id"], status="interrupted")
                self.jobs._add(None, task, [copy_spec(step)], force=True)
                copy = store.of_task(task_id)[-1]
                if step["note"].startswith("approval:"):
                    kit.quiet("approval", "carry", step["note"][9:], step["step_id"], copy["step_id"])
                again.append(copy["step_id"])
                stop = stop or self._must_ask(task, step, steps)
            if stop:
                self.jobs.block(task, Halt("interrupted", stop, task["team_rev"]), owner=None)
                return
            ports.jobs.release(task_id, owner)
            if again:
                ports.teams.log(task["team_id"], "job_resumed_after_restart", "host", None, {"task_id": task_id, "steps": again})
                kit.attempt(lambda: kit.post(task["team_id"], "system", kit.say("job_resumed", title=task["title"]), task_id=task_id,
                                             meta={"kind": "job_resumed"}))
            self.jobs.changed(task["team_id"], task_id)

    def _must_ask(self, task, step, steps):
        """Why a cut step may not simply run again, or None."""
        kit = self.kit
        if not resume_enabled():
            return kit.say("why_restart_off")
        if step["kind"] in TOOL_ROLES and self.ports.once:
            unclear = self.ports.once.unclear(step_key(task["id"], step))
            if unclear:
                return kit.say("why_restart_unclear", actions=", ".join(unclear))
        cuts = 1 + sum(s["status"] == "interrupted" and same_work(s) == same_work(step) for s in steps)
        if cuts > CUTS_ALLOWED:
            return kit.say("why_restart_often", name=kit.name_or_gone(step["agent_key"]), n=cuts)
        return None
