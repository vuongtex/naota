"""Team jobs: claiming, choosing the next steps, applying what each step brought back.

A job is decided in one place, `JobService.advance`, from what is on disk. Every step that
ends just wakes it, so a restart, a pause or the owner's change needs no special path.
"""

import secrets

import team_plan as plan
import team_prompts as prompts
from team_directives import text_of
from team_job_run import Halt, JobRun, StepEffects
from team_kit import TEXT_KEEP, env_number, log, one_line
from team_turn import TurnRequest
from team_turn_store import LEASE_S, STEP_OPEN, StepStore

LOST_HOLD_RETRIES = 3
SETTLE_ROUNDS = 200  # more stages than a job can pass without starting a step; only a bug gets there
CARD_KINDS = ("waiting_user", "rejected", "approval_expired", "acceptance_checking", "acceptance_review", "acceptance_failed")
MACHINE_NOTES = ("continues:", "resynth", "approval:")
DECIDED_NOTES = ("rejected:", "changes:", "revoked:", "acceptance_rejected")
FREE_STEPS = ("cancelled", "interrupted")  # do not count towards task_steps
LEADER_KINDS = ("plan", "synthesize")
REPLAN = "replan"  # on a dropped step: the work must be divided again, once there is a leader to do it
WORDS_PAGE = 200
RESET_KEEP = 80


def job_limits():
    """The numbers the server's owner has set; None is unlimited."""
    return {"teams": env_number("NAOTA_TEAM_PARALLEL", 0, 0, 64) or None, "jobs": env_number("NAOTA_TEAM_JOBS", 0, 0, 64) or None,
            "steps": env_number("NAOTA_TEAM_JOB_PARALLEL", 3, 1, 64), "auto_retries": env_number("NAOTA_TEAM_AUTO_RETRIES", 3, 0, 10)}


def same_work(step):
    return step["kind"], step["agent_key"], step["brief"], step["job_revision"]


def copy_spec(step, **changes):
    """A step like this one, as the input of `_add`."""
    spec = {"kind": step["kind"], "agent": step["agent_key"], "brief": step["brief"], "inputs": step["input_refs"],
            "part": step["part"], "after": step["after"], "parent": step["parent_step"],
            "note": step["note"] if step["note"].startswith(MACHINE_NOTES) else ""}
    return dict(spec, **changes)


class JobService:
    def __init__(self, kit, turns):
        self.kit, self.ports, self.turns = kit, kit.ports, turns
        self.steps = StepStore(kit)
        self.runs = {}
        self.wake = lambda: None  # the loop plugs in its alarm
        turns.context.steps_of = self.steps.of_task

    @property
    def owner(self):
        return self.kit.process.owner_name()

    # claiming

    async def claim_ready(self):
        """Start every waiting job there is room for."""
        for team_id in await self.kit.io(self.ports.jobs.waiting_teams):
            try:
                while True:
                    task = await self.kit.io(self._claim_one, team_id)
                    if not task:
                        break
                    self.start(task)
            except Exception:
                log.exception("claiming jobs of team %s failed", team_id)

    def start(self, task):
        run = self.runs[task["id"]] = JobRun(self, task)
        run.task = self.kit.spawn(run.main(), f"team-job-{task['id']}")

    def _claim_one(self, team_id):
        ports, limits = self.ports, job_limits()
        with self.kit.lock:
            team = ports.teams.get(team_id)
            if not team or team.get("status") != "active":
                return None
            if not ports.sessions.exists(team["session_id"]):
                self.close_team_without_session(team)
                return None
            queue = ports.jobs.queue(team_id)
            if not queue["waiting"]:
                return None
            head = queue["waiting"][0]
            alone = plan.says_in_order(head.get("intent"))
            if alone and queue["running"]:
                return None  # and nothing behind it may overtake
            task = ports.jobs.claim(head["id"], self.owner, LEASE_S, max_teams=limits["teams"], max_jobs=limits["jobs"], alone=alone,
                                    version=queue["version"])
        if task:
            self.changed(team_id, task["id"])
        return task

    def close_team_without_session(self, team):
        self.ports.teams.archive(team["id"])
        self.ports.teams.log(team["id"], "session_missing", "host", None, {"session_id": team["session_id"]})
        for task in self.unfinished(team["id"]):
            self.drop(task)

    def unfinished(self, team_id):
        return [t for status in ("team_queued", "team_running", "team_blocked") for t in self.ports.jobs.by_status(status, team_id)]

    def changed(self, team_id, task_id):
        self.kit.push_state(team_id)
        self.kit.quiet("judge", "event", team_id, "job_changed", {"task_id": task_id})

    # deciding what happens next

    def current(self, task):
        return [s for s in self.steps.of_task(task["id"]) if s["job_revision"] == task["team_rev"]]

    def advance(self, run):
        """The steps to start now, an empty list to wait for running ones, or None when this run is over."""
        with self.kit.lock:
            for _ in range(SETTLE_ROUNDS):
                answer = self._advance(run)
                if answer != "again":
                    return answer
            raise RuntimeError("the job does not settle")

    def _advance(self, run):
        ports = self.ports
        task = ports.jobs.get(run.task_id)
        if not task or task["status"] != "team_running" or not ports.jobs.owns(run.task_id, self.owner):
            return None
        team = ports.teams.get(run.team_id)
        if run.halt and run.halt.revision != task["team_rev"]:
            run.halt = None  # it was about a request the owner has since changed
        if not team or team.get("status") == "archived":
            return [] if run.active else self.drop(task)
        if run.halt:
            return [] if run.active else self.block(task, run.halt)
        if team.get("status") == "paused":
            if not run.active:
                ports.jobs.release(task["id"], self.owner)
                self.changed(team["id"], task["id"])
            return [] if run.active else None
        steps = self.current(task)
        if not steps:
            return self._dispatch(run, task, team)
        if self._revive(task, steps):
            return "again"
        opened = [s for s in steps if s["status"] in STEP_OPEN]
        if self._replan_due(steps):
            if not self.leader(team):
                return self._no_leader(run, task)
            self._add(run, task, [self._plan_spec(task, team, steps, [s for s in opened if s["status"] == "running"])], force=True)
            return "again"
        for step in opened:
            if (step["kind"] not in LEADER_KINDS and step["step_id"] not in run.active
                    and not ports.teams.is_member(team["id"], step["agent_key"])):
                self.person_left(task, step["agent_key"])
                return "again"
        if not self._leader_steps(run, task, team, opened):
            return "again"
        if any(s["status"] == "waiting_owner" for s in opened):
            run.halt = Halt("waiting_user", self.kit.say("why_waiting_owner"), task["team_rev"])
            return "again"
        if self._release_ready(run, task, steps) or run.halt:
            return "again"
        room, busy, starts = job_limits()["steps"] - len(run.active), set(run.agents.values()), []
        for step in opened:
            if room > 0 and step["status"] == "queued" and step["step_id"] not in run.active and step["agent_key"] not in busy:
                starts.append(step)
                busy.add(step["agent_key"])
                room -= 1
        if starts or (opened and run.active):
            return starts
        if opened:
            run.halt = Halt("failed", self.kit.say("why_steps_left", n=len(opened)), task["team_rev"])
            return "again"
        return self._finish(run, task, team, steps)

    def _revive(self, task, steps):
        """The job runs again, so steps that failed, or were left behind, run again too."""
        moved = False
        for step in steps:
            lost = step["status"] == "running" and not self._on_it(task["id"], step["step_id"])
            if step["status"] not in ("failed", "interrupted") and not lost or step["note"].startswith(DECIDED_NOTES):
                continue
            if step["status"] == "interrupted":
                if any(s["seq"] > step["seq"] and same_work(s) == same_work(step) for s in steps):
                    continue
                self._add(None, task, [copy_spec(step)], force=True)
            else:
                self.steps.update(step["step_id"], status="queued")
            moved = True
        return moved

    def _on_it(self, task_id, step_id):
        run = self.runs.get(task_id)
        return bool(run and step_id in run.active)

    def assignees(self, task):
        """The people the owner named, active or not; empty when the leader should divide the work."""
        source = self.source_message(task, any_kind=False)
        meta = (source or {}).get("meta") or {}
        if meta.get("mention_all"):
            return [m["agent_key"] for m in self.ports.teams.members(task["team_id"])]
        return list(meta.get("mentions") or ()) or ([task["assignee_key"]] if task.get("assignee_key") else [])

    def source_message(self, task, any_kind=True):
        """The chat message the job came from. any_kind: also a proposal or an assistant's own job."""
        source = str(task.get("source_ref") or "")
        tail = source.rpartition(":")[2]
        if not tail.isdecimal() or not (any_kind or source.startswith("msg:")):
            return None
        message, team = self.ports.sessions.get(int(tail)), self.ports.teams.get(task["team_id"])
        return message if message and team and message.get("session_id") == team["session_id"] else None

    def _starting_refs(self, task, steps):
        source = self.source_message(task)
        return ([source["id"]] if source else []) + [s["result_msg_id"] for s in steps if s["applied"] and s["result_msg_id"]]

    def leader(self, team):
        """The leader's key, or "" when there is nobody to plan or merge."""
        key = team.get("leader_key") or ""
        return key if key and self.ports.teams.is_member(team["id"], key) else ""

    def _no_leader(self, run, task):
        run.halt = Halt("no_leader", self.kit.say("why_no_leader"), task["team_rev"])
        return "again"

    def _plan_spec(self, task, team, steps, running=()):
        """Dividing the work, after everything still running is back. The request is its brief: the job card shows it."""
        return {"kind": "plan", "agent": self.leader(team), "brief": task["intent"][:plan.BRIEF_MAX],
                "inputs": self._starting_refs(task, steps), "held": bool(running), "after": None if running else []}

    @staticmethod
    def _replan_due(steps):
        marked = max((s["seq"] for s in steps if s["note"] == REPLAN), default=None)
        return marked is not None and not any(s["kind"] == "plan" and s["seq"] > marked for s in steps)

    def _dispatch(self, run, task, team):
        """The first steps of a job, or of a changed request."""
        ports, named = self.ports, self.assignees(task)
        if not named and not self.leader(team):
            return self._no_leader(run, task)
        if ports.acceptance and not ports.acceptance.prepare(task):
            return None  # acceptance has parked the job itself
        before = self.steps.of_task(task["id"])
        if named:
            inputs = self._starting_refs(task, before)
            here = [k for k in named if ports.teams.is_member(team["id"], k)]
            if not here:
                run.halt = Halt("assignee_removed", self.kit.say("why_assignee_removed"), task["team_rev"])
                return "again"
            in_order = plan.says_in_order(task["intent"])
            brief = plan.split_intent(task["intent"])[0][:plan.BRIEF_MAX]
            specs = [{"kind": "work", "agent": k, "brief": brief, "inputs": inputs, "part": f"part-{n}" if in_order else "",
                      "after": [f"part-{n - 1}"] if in_order and n > 1 else [], "held": in_order and n > 1}
                     for n, k in enumerate(here, 1)]
        else:
            specs = [self._plan_spec(task, team, before)]
        self._add(run, task, specs)
        return "again"

    def _leader_steps(self, run, task, team, opened):
        """Plans and merges belong to whoever leads now. False when something had to change."""
        leader, fine = self.leader(team), True
        for step in opened:
            if step["kind"] not in LEADER_KINDS or step["step_id"] in run.active:
                continue
            if not leader:
                self._no_leader(run, task)
                return False
            if step["agent_key"] != leader:
                self.steps.update(step["step_id"], agent_key=leader)
                fine = False
            before = task.get("coordinator_key") or ""
            if before != leader:
                self.ports.jobs.set_coordinator(task["id"], leader)
                self.ports.teams.log(team["id"], "coordinator_changed", "host", {"task_id": task["id"], "coordinator_key": before},
                                     {"task_id": task["id"], "coordinator_key": leader})
                task = dict(task, coordinator_key=leader)
        return fine

    def _release_ready(self, run, task, steps):
        """Hold no longer what has all it waited for; continue whoever got help. True when anything moved."""
        follower = {s["note"][10:]: s for s in steps if s["note"].startswith("continues:")}

        def last(step):
            while step["status"] == "continued" and step["step_id"] in follower:
                step = follower[step["step_id"]]
            return step

        moved = False
        for step in steps:
            if step["status"] == "held":
                results = self._waited_for(step, steps, last)
                if results is not None:
                    moved = self.steps.update(step["step_id"], status="queued",
                                              input_refs=list(dict.fromkeys(step["input_refs"] + results)))
            elif step["status"] == "waiting":
                helpers = [s for s in steps if s["parent_step"] == step["step_id"] and s["kind"] == "help"]
                helper = last(helpers[-1]) if helpers else None
                if helper is None or helper["status"] == "cancelled":
                    moved = self.steps.update(step["step_id"], status="queued")
                elif helper["status"] == "done":
                    moved = True
                    more = copy_spec(step, note=f"continues:{step['step_id']}", inputs=step["input_refs"] + [helper["result_msg_id"]])
                    if not self._add(run, task, [more], continues=step["step_id"]):
                        break
                    self.steps.update(step["step_id"], status="continued")
        return moved

    @staticmethod
    def _waited_for(step, steps, last):
        """Result messages of everything this step waits for, or None while something is missing."""
        def missing(some):
            return any(s["status"] in STEP_OPEN or s["status"] == "failed" for s in some)

        if step["after"] is None:
            before = [last(s) for s in steps if s["seq"] < step["seq"]]
            return None if missing(before) else [s["result_msg_id"] for s in before if s["applied"] and s["result_msg_id"]]
        results = []
        for name in step["after"]:
            same = [s for s in steps if s["part"] == name and s["status"] not in FREE_STEPS]
            if missing(same):
                return None
            results += [s["result_msg_id"] for s in same if s["status"] == "done" and s["result_msg_id"]][-1:]
        return results

    # adding steps

    def _add(self, run, task, specs, force=False, continues=None):
        """Add steps if the job may still have them; otherwise stop it and remember what was refused."""
        cap = self.ports.teams.limits(task["team_id"]).get("task_steps")
        if not force and cap is not None and self.steps_used(task["id"]) + len(specs) > cap:
            self.ports.teams.log(task["team_id"], "cap_blocked", "host", None, {
                "task_id": task["id"], "cap": "task_steps", "continues": continues, "specs": [dict(s, rev=task["team_rev"]) for s in specs]})
            self.halt(task, "cap_reached", self.kit.say("why_cap_task_steps", limit=cap), run)
            return False
        with self.kit.db.write() as con:
            for spec in specs:
                self.steps.insert(con, "st_" + secrets.token_hex(8), task["id"], task["team_id"], spec, task["team_rev"])
        return True

    def steps_used(self, task_id):
        return sum(s["status"] not in FREE_STEPS for s in self.steps.of_task(task_id))

    def halt(self, task, kind, reason, run=None):
        """Stop a job: at its next resting point if it is running here, otherwise now."""
        run = run or self.runs.get(task["id"])
        if not run:
            return self.block(task, Halt(kind, reason, task["team_rev"]), owner=None)
        if not run.halt or run.halt.kind == "auto_retry" or run.halt.revision != task["team_rev"]:
            run.halt = Halt(kind, reason, task["team_rev"])
        self.kit.on_loop(run.wake.set)
        return None

    # one step

    async def do_step(self, run, step):
        request = await self.kit.io(self._begin, run, step)
        if request:
            result = await self.turns.run(request)
            await self.kit.io(self._after, run, step["step_id"], result)

    def _begin(self, run, step):
        kit, ports, step_id = self.kit, self.ports, step["step_id"]
        with kit.lock:
            task, team = ports.jobs.get(run.task_id), ports.teams.get(run.team_id)
            if not task or not team or not self.steps.update(step_id, only=("queued",), status="running"):
                return None
            step = self.steps.get(step_id)
        source = self.source_message(task)
        kit.push_state(run.team_id)

        def instruction():
            beside = sorted({kit.name_or_gone(s["agent_key"]) for s in self.current(task)
                             if s["status"] == "running" and s["agent_key"] != step["agent_key"]})
            return prompts.step_prompt(step["kind"], beside, kit.quiet("approval", "prompt", team, step) or "")

        return TurnRequest(
            run.team_id, step["agent_key"], step["kind"] if step["kind"] != "reply" else "work", instruction,
            query=f"{task['intent']}\n{step['brief']}", task=task, step=step, once_key=plan.step_key(task["id"], step),
            reply_to=source["id"] if source and source["id"] in step["input_refs"] else None,
            still_mine=lambda: ports.jobs.owns(run.task_id, self.owner), effects=StepEffects(self, run, step_id))

    def apply(self, run, step_id, result):
        """Take a good answer into the job. Runs inside the turn's commit, under the shared lock.

        Returns "" when the message stands, "kept" when it stays only as evidence, or why it came too late.
        """
        kit, ports, store = self.kit, self.ports, self.steps
        task, step, team = ports.jobs.get(run.task_id), store.get(step_id), ports.teams.get(run.team_id)
        if not step or step["status"] != "running":
            return "late"
        report, name = result.report, kit.name_or_gone(step["agent_key"])
        store.update(step_id, result_msg_id=result.message_id)
        if step["note"].startswith("continues:") and self._same_answer(step["note"][10:], result.sha):
            return self._fail(run, task, step, "no_progress", kit.say("why_no_progress", name=name))
        if report and report["outcome"] == "failed":
            words = report["summary"] or one_line(result.text, 500)
            return self._fail(run, task, step, "failed", kit.say("why_reported", name=name, text=words))
        parts = []
        if step["kind"] == "plan":
            parts, broken = self._parts(task, team, result)
            if broken:
                return self._fail(run, task, step, "failed", kit.say("why_plan_broken"))
        if ports.approval:
            asks = [op for op in result.ops if op["op"] == "ask_approval"]
            card = ports.approval.review(team, task, step, result.message_id, result.text, asks, result.gate_report, parts)
            if card:
                store.update(step_id, status="waiting_owner", note=f"awaiting:{card}")
                self.halt(task, "waiting_user", kit.say("why_waiting_owner"), run)
                return ""  # the words stand; the step counts as a result only once the owner agrees
        asked = self._help_spec(task, team, step, result)
        if asked:
            store.update(step_id, status="waiting")
            self._add(run, task, [asked])
            return ""
        newer = self._newer_words(team, step, result.message_id) if step["kind"] == "synthesize" and step["note"] != "resynth" else []
        if newer:
            store.update(step_id, status="done")
            self._add(run, task, [copy_spec(step, note="resynth", inputs=step["input_refs"] + newer)], force=True)
            return "kept"
        final = {"note": "final"} if step["kind"] == "plan" and not parts and not step["note"] else {}
        store.update(step_id, status="done", applied=1, **final)
        if parts:
            self._add(run, task, parts)
        if step["note"].startswith("approval:"):
            kit.quiet("approval", "step_done", step["note"][9:], step)
        self.changed(run.team_id, run.task_id)
        return ""

    def _same_answer(self, step_id, sha):
        before = self.steps.get(step_id)
        message = self.ports.sessions.get(before["result_msg_id"]) if before and before["result_msg_id"] else None
        return bool(message) and (message.get("meta") or {}).get("sha") == sha

    def _parts(self, task, team, result):
        """(specs of the parts a plan hands out, is the plan broken)."""
        assigns = [op for op in result.ops if op["op"] == "assign"]
        taken = [s["part"] for s in self.current(task) if s["part"]]
        parts, notes = plan.build_parts(assigns, lambda who: self.kit.find_member(team["id"], who), plan.says_in_order(task["intent"]), taken)
        result.notes += [self.kit.say(key, **slots) for key, slots in notes]
        return [dict(part, inputs=[result.message_id]) for part in parts], not parts and bool(assigns or result.bad_blocks)

    def _help_spec(self, task, team, step, result):
        asks = [op for op in result.ops if op["op"] == "request_help"]
        if not asks:
            return None
        kit, steps = self.kit, {s["step_id"]: s for s in self.current(task)}
        who, question = kit.find_member(team["id"], asks[0].get("agent")), text_of(asks[0].get("question"), plan.BRIEF_MAX)
        chain, at = [step["agent_key"]], step
        while at.get("parent_step") in steps:
            at = steps[at["parent_step"]]
            chain.append(at["agent_key"])
        depth = self.ports.teams.limits(team["id"]).get("help_depth")
        refusal = ("help_refused_empty" if not question else "help_refused_gone" if not who else
                   "help_refused_self" if who == step["agent_key"] else "help_refused_loop" if who in chain else
                   "help_refused_depth" if depth is not None and len(chain) > depth else "")
        if refusal:
            result.notes.append(kit.say(refusal, max=depth))
            return None
        if len(asks) > 1:
            result.notes.append(kit.say("op_extra", op="request_help", max=1))
        return {"kind": "help", "agent": who, "brief": question, "parent": step["step_id"], "after": [], "inputs": [result.message_id]}

    def _newer_words(self, team, step, own_message):
        """What the authors of the merged messages said anywhere in the team chat while the merge was running."""
        sessions, given = self.ports.sessions, max(step["input_refs"], default=0)
        people = {m.get("author_ref") for m in sessions.many(step["input_refs"]) if m.get("author_kind") == "agent"} - {step["agent_key"]}
        found, cursor = [], {}
        while people:
            page = sessions.page(team["session_id"], limit=WORDS_PAGE, **cursor)
            for message in page:
                meta = message.get("meta") or {}
                if (given < message["id"] < own_message and message.get("author_kind") == "agent" and message.get("author_ref") in people
                        and not meta.get("superseded") and meta.get("applied") is not False):
                    found.append(message["id"])
            if len(page) < WORDS_PAGE or page[0]["id"] <= given:
                break
            cursor = {"before_ts": page[0]["ts"], "before_id": page[0]["id"]}
        return sorted(found)

    def _fail(self, run, task, step, kind, reason):
        """This step stops the job, unless another one already does; then it just runs again later."""
        first = not run.halt or run.halt.kind == "auto_retry"
        note = {} if step["note"].startswith(MACHINE_NOTES) else {"note": reason}
        self.steps.update(step["step_id"], status="failed" if first else "queued", applied=0, **note)
        self.halt(task, kind, reason, run)
        return "kept"

    def _after(self, run, step_id, result):
        """A turn that brought nothing into the job: requeue, retry later, or stop."""
        kit, store = self.kit, self.steps
        with kit.lock:
            task, step = self.ports.jobs.get(run.task_id), store.get(step_id)
            if not step or step["status"] != "running" or not task or task["status"] != "team_running":
                return
            if result.reason == "job_lost" or not self.ports.jobs.owns(run.task_id, self.owner):
                return  # the step is somebody else's now
            name, status = kit.name_or_gone(step["agent_key"]), result.status
            if status == "error":
                return self._errored(run, task, step, result, name)
            if status == "lease_lost":
                run.lost_holds[step_id] += 1
                if run.lost_holds[step_id] > LOST_HOLD_RETRIES:
                    self._fail(run, task, step, "failed", kit.say("why_lost_hold", name=name))
                    return
            store.update(step_id, status="queued")
            if status == "cap" and result.reason == "server_ceiling":
                self.halt(task, "server_ceiling", kit.say("why_ceiling"), run)
            elif status == "cap":
                self.ports.teams.log(run.team_id, "cap_blocked", "host", None,
                                     {"task_id": run.task_id, "cap": result.reason, "specs": [], "continues": None})
                self.halt(task, "cap_reached", kit.say(f"why_cap_{result.reason}", limit=result.cap), run)
            elif status == "busy_long":
                self.halt(task, "agent_busy_long", kit.say("why_busy", name=name), run)

    def _errored(self, run, task, step, result, name):
        kit, now, most = self.kit, self.kit.now(), job_limits()["auto_retries"]
        text = kit.say("timed_out", minutes=result.error) if result.kind == "timeout" else result.error or kit.say("no_answer")
        text = text[:TEXT_KEEP]
        tries = sum((e.get("after") or {}).get("step_id") == step["step_id"]
                    for e in self.ports.teams.events(run.team_id, "auto_retry_scheduled", task_id=run.task_id))
        again = plan.retry_at({"kind": result.kind, "text": result.error, "touched": result.touched, "limit": result.limit,
                               "tools": 0 if step["kind"] in LEADER_KINDS else result.tools}, tries, most, now)
        if not again:
            own_words = result.reason == "gate_model"  # that sentence already names the assistant
            self._fail(run, task, step, "failed", text if own_words else kit.say("why_error", name=name, text=text))
            return
        self.steps.update(step["step_id"], status="queued")
        if not run.halt:
            at, kind = again
            slots = {"name": name, "title": task["title"], "n": tries + 1, "max": most, "at": kit.when(at)}
            if kind == "limit":
                reason = kit.say("retry_wait_plan", plan=self.turns.runner.label(result.provider),
                                 reset=one_line(result.limit.get("text"), RESET_KEEP), **slots).strip()
            else:
                reason = kit.say("retry_wait", text=one_line(text, 200), **slots)
            run.halt = Halt("auto_retry", reason, task["team_rev"],
                            {"step_id": step["step_id"], "at": at, "kind": kind, "attempt": tries + 1})

    # stopping and ending

    def block(self, task, halt, owner=True, line=True, letter=True):
        """Park the job, say why in the chat, and write to the owner when they must act. Returns None."""
        kit, ports, retry = self.kit, self.ports, halt.retry
        if not ports.jobs.block(task["id"], halt.kind, halt.reason, owner=self.owner if owner else None, not_before=retry["at"] if retry else 0):
            return None
        meta = {"kind": "job_blocked", "block_kind": halt.kind}
        if retry:
            ports.teams.log(task["team_id"], "auto_retry_scheduled", "host", None, dict(retry, task_id=task["id"]))
            meta.update(kind="job_retry_wait", retry_at=retry["at"])
            kit.attempt(lambda: kit.post(task["team_id"], "system", halt.reason, task_id=task["id"], meta=meta))
        elif halt.kind not in CARD_KINDS:
            slots = {"title": task["title"], "reason": halt.reason}
            if line:
                text = kit.say("job_blocked_line", **slots)
                kit.attempt(lambda: kit.post(task["team_id"], "system", text, task_id=task["id"], meta=meta))
            if letter:
                kit.tell_owner(ports.teams.get(task["team_id"]) or {}, kit.say("job_blocked_letter", **slots), "note", f"job:{task['id']}")
        self.changed(task["team_id"], task["id"])
        return None

    def crashed(self, run, exc):
        with self.kit.lock:
            task = self.ports.jobs.get(run.task_id)
            if not task or task["status"] != "team_running" or not self.ports.jobs.owns(run.task_id, self.owner):
                return
            for step in self.current(task):
                self.steps.update(step["step_id"], only=("running",), status="queued")
            why = self.kit.say("why_internal", text=one_line(str(exc) or type(exc).__name__, 500))
            self.block(task, Halt("failed", why, task["team_rev"]))

    def drop(self, task):
        """End a job nobody will continue. Returns what it was, or None when it had ended already."""
        before = self.ports.jobs.cancel(task["id"])
        if before:
            self.steps.cancel_open(task["id"])
            self.kit.quiet("approval", "expire", task["id"])
            run = self.runs.get(task["id"])
            if run:
                self.kit.on_loop(run.cut)
            self.changed(task["team_id"], task["id"])
        return None if not before else {"previous": before}

    def results(self, steps):
        """(the step whose message already sums the job up or None, results that came after it)."""
        good = [s for s in steps if s["status"] == "done" and s["applied"] and s["result_msg_id"]
                and not s["note"].startswith("acceptance_rejected")]
        base = next((s for s in reversed(good) if s["kind"] == "synthesize" or (s["kind"] == "plan" and s["note"] == "final")), None)
        works = [s for s in good if s["kind"] in ("work", "reply") and (not base or s["seq"] > base["seq"])]
        if not base and all(s["kind"] == "plan" for s in steps):  # accepted before plans were marked as final
            base = next((s for s in reversed(good) if s["kind"] == "plan"), None)
        return base, works

    def _finish(self, run, task, team, steps):
        """No open step is left: this is the result, or the leader merges, or there is nothing."""
        base, works = self.results(steps)
        if not base and not works:
            run.halt = Halt("failed", self.kit.say("why_no_result"), task["team_rev"])
            return "again"
        if len(works) == 1 and (not base or base["agent_key"] == works[0]["agent_key"]):
            base, works = works[0], []
        if works and (team.get("leader_key") or not self.assignees(task)):
            if not self.leader(team):
                return self._no_leader(run, task)
            inputs = ([base["result_msg_id"]] if base else []) + [s["result_msg_id"] for s in works]
            self._add(run, task, [{"kind": "synthesize", "agent": self.leader(team), "inputs": inputs, "after": []}])
            return "again"
        final = works[-1] if works else base
        said = {m["id"]: m for m in self.ports.sessions.many([s["result_msg_id"] for s in works or [final]])}
        texts = [(s, (said.get(s["result_msg_id"]) or {}).get("content") or "") for s in works or [final]]
        # Named people and no leader to merge them: keep every result, each under its name.
        text = "\n\n".join(f"{self.kit.name_or_gone(s['agent_key'])}: {t}" for s, t in texts) if works else texts[0][1]
        return self._close(task, final["result_msg_id"], text)

    def _close(self, task, message_id, text):
        ports = self.ports
        if ports.acceptance and ports.acceptance.on_result(task, message_id, text) == "held":
            self.changed(task["team_id"], task["id"])
            return None
        if ports.jobs.finish(task["id"], task["team_rev"], text, self.owner):
            self.job_done(task, message_id)
            return None
        now = ports.jobs.get(task["id"])
        if now and now["status"] == "team_running" and now["team_rev"] == task["team_rev"]:
            return None  # another process owns it now
        why = "late_cancelled" if not now or now["status"] == "cancelled" else "old_revision"
        self.kit.patch_message(task["team_id"], message_id, {"applied": False, "superseded": True, "status": why})
        return "again"

    def job_done(self, task, message_id):
        """Mark the result and tell whoever acts on finished jobs. Acceptance calls it too."""
        self.kit.attempt(self.kit.patch_message, task["team_id"], message_id, {"job_result": True})
        self.changed(task["team_id"], task["id"])
        done = self.ports.jobs.get(task["id"]) or task
        for hook in self.ports.on_job_done:
            self.kit.spawn(self.kit.io(self.kit.attempt, hook, done, message_id))

    # people leaving

    def person_left(self, task, agent_key):
        """Their unfinished part no longer counts; the job goes back to where work is handed out."""
        ports, store, steps = self.ports, self.steps, self.current(task)
        opened = [s for s in steps if s["status"] in STEP_OPEN]
        mine = [s for s in opened if s["agent_key"] == agent_key and s["kind"] not in LEADER_KINDS]
        if not mine:
            return
        dropped, replan = mine, False
        if self.assignees(task):
            if any(s["kind"] != "help" for s in mine):
                self.halt(task, "assignee_removed", self.kit.say("why_assignee_removed"))
        else:
            running = [s for s in opened if s["status"] == "running" and s not in mine]
            dropped = [s for s in opened if s not in running]
            team = ports.teams.get(task["team_id"])
            replan = not self.leader(team)
            if not replan:
                self._add(None, task, [self._plan_spec(task, team, steps, running)], force=True)
        for step in dropped:
            store.update(step["step_id"], status="cancelled")
        if any(s["status"] == "waiting_owner" for s in dropped):
            self.kit.quiet("approval", "expire", task["id"])
            ports.jobs.unblock(task["id"], ("waiting_user",))
        if replan:  # after the card has expired, for its unit reads the note too
            store.update(dropped[-1]["step_id"], note=REPLAN)
        run = self.runs.get(task["id"])
        if run:
            self.kit.on_loop(run.wake.set)
        self.changed(task["team_id"], task["id"])
