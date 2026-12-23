"""What the owner, and the units outside the room, do to a job."""

import asyncio

from team_job_run import Halt
from team_jobs import CARD_KINDS, LEADER_KINDS, copy_spec
from team_kit import Refused
from team_plan import BRIEF_MAX
from team_turn_store import STEP_OPEN

ANSWERABLE = ("failed", "no_progress", "interrupted", "auto_retry")
ENDED = ("done", "cancelled")
EXTRA = {"task_turns": 6, "daily_turns": 6, "task_steps": 4}
STORED_BRIEF, SHOWN_ANSWER, REASON_IN_BRIEF = 8000, 8000, 500


class JobControl:
    def __init__(self, kit, jobs, chat):
        self.kit, self.ports, self.jobs, self.chat = kit, kit.ports, jobs, chat

    def find(self, team_id, task_id, brain=None):
        team, task = self.chat.team(team_id, brain), self.ports.jobs.get(task_id)
        if not task or task.get("team_id") != team_id:
            raise Refused(404, self.kit.say("job_missing"))
        return team, task

    def _go(self, task):
        run = self.jobs.runs.get(task["id"])
        if run:
            self.kit.on_loop(run.wake.set)
        self.jobs.changed(task["team_id"], task["id"])
        self.jobs.wake()

    # the owner's buttons

    async def cancel(self, team_id, task_id, brain=None, by_owner=True):
        self.kit.bind()
        done, run = await self.kit.io(self.cancel_now, team_id, task_id, brain, by_owner)
        if run and run.task:
            await asyncio.wait({run.task})  # no hold is left when the owner reads "cancelled"
        return done

    def cancel_now(self, team_id, task_id, brain=None, by_owner=True):
        """For callers on a worker thread, such as a leader interrupting a job. Returns (answer, the run being cut)."""
        with self.kit.lock:
            _, task = self.find(team_id, task_id, brain)
            shares = self.contributors(task) if by_owner else {}
            run = self.jobs.runs.get(task_id)
            dropped = self.jobs.drop(task)
            if not dropped:
                raise Refused(409, self.kit.say("job_ended"))
        self._unsatisfied(task, shares)
        self.jobs.wake()
        return {"ok": True, **dropped}, run

    def amend(self, team_id, task_id, text, brain=None, by_owner=True):
        text = str(text or "").strip()
        if not text:
            raise Refused(400, self.kit.say("amend_empty"))
        with self.kit.lock:
            _, task = self.find(team_id, task_id, brain)
            shares = self.contributors(task) if by_owner else {}
            revision = None if task["status"] in ENDED else self.ports.jobs.amend(task_id, text)
            if not revision:
                raise Refused(409, self.kit.say("job_ended"))
            self.jobs.steps.cancel_open(task_id, before_revision=revision)
            self.kit.quiet("approval", "expire", task_id)
            self.kit.quiet("acceptance", "expire", task_id)
            self.ports.jobs.unblock(task_id)
        self._unsatisfied(task, shares)
        self._go(task)
        return {"ok": True, "revision": revision}

    def prioritize(self, team_id, task_id, on, version, brain=None):
        self.find(team_id, task_id, brain)
        done = self.ports.jobs.prioritize(team_id, task_id, bool(on), version)
        if done == "gone":
            raise Refused(409, self.kit.say("not_queued"))
        if done == "changed":
            raise Refused(409, self.kit.say("queue_changed"), code="queue_changed")
        self.kit.push_state(team_id)
        self.jobs.wake()

    def _blocked(self, team_id, task_id, brain):
        team, task = self.find(team_id, task_id, brain)
        if task["status"] != "team_blocked":
            raise Refused(409, self.kit.say("not_blocked"))
        if task["block_kind"] in CARD_KINDS:
            raise Refused(409, self.kit.say("card_decides"))
        return team, task

    def unblock(self, team_id, task_id, action, brain=None):
        if action not in ("retry", "resume"):
            raise Refused(400, self.kit.say("bad_action"))
        with self.kit.lock:
            team, task = self._blocked(team_id, task_id, brain)
            if not self.ports.jobs.unblock(task_id, (task["block_kind"],)):
                raise Refused(409, self.kit.say("not_blocked"))
            if task["block_kind"] == "cap_reached":
                self._add_refused(task, self._refused(task), force=False)
            elif task["block_kind"] == "failed":
                self._unstick(task)
        self._go(task)
        return {"ok": True}

    def _unstick(self, task):
        """Steps waiting for something that will never come run now; without this, pressing again changes nothing."""
        steps = self.jobs.current(task)
        opened = [s for s in steps if s["status"] in STEP_OPEN]
        if opened and all(s["status"] in ("held", "waiting") for s in opened) and not any(s["status"] == "failed" for s in steps):
            for step in opened:
                self.jobs.steps.update(step["step_id"], status="queued")

    def answer(self, team_id, task_id, answer, text="", client_msg_id="", brain=None):
        kit, ports, jobs = self.kit, self.ports, self.jobs
        answer = str(answer or "").strip()[:BRIEF_MAX]
        if not answer:
            raise Refused(400, kit.say("answer_empty"))
        if not client_msg_id:
            raise Refused(400, kit.say("no_client_id"))
        with kit.lock:
            team, task = self.find(team_id, task_id, brain)
            known = ports.sessions.by_client(team["session_id"], client_msg_id)
            if known:
                return {"ok": True, "message_id": known["id"], "created": False}
            if task["status"] != "team_blocked" or task["block_kind"] not in ANSWERABLE:
                raise Refused(409, kit.say("not_waiting"))
            step = self._stopped_step(task)
            agent = (step["agent_key"] if step else next(iter(jobs.assignees(task)), "")) or jobs.leader(team)
            if not agent:
                raise Refused(409, kit.say("retry_no_leader"))
            message_id = kit.post(team_id, "owner", (str(text or "").strip() or answer)[:SHOWN_ANSWER], task_id=task_id,
                                  meta={"kind": "job_answer", "task_id": task_id, "agent_key": agent}, client_msg_id=client_msg_id)
            # New words from the owner make this new work, with its own do-once key.
            more = f"\n\nBước này đã dừng vì: {(task.get('block_reason') or '')[:REASON_IN_BRIEF]}\nChủ trả lời (tin #{message_id}): {answer}"
            if step:
                spec = copy_spec(step, agent=agent)
            else:
                spec = jobs._plan_spec(task, team, jobs.current(task))
                if jobs.assignees(task):
                    spec.update(kind="work", agent=agent, brief="")
            spec.update(brief=(spec["brief"][:STORED_BRIEF - len(more)] + more).strip(), inputs=[*spec["inputs"], message_id],
                        note=f"continues:{step['step_id']}" if step else "", held=False)
            jobs._add(None, task, [spec], force=True)
            if step:
                jobs.steps.update(step["step_id"], status="continued")
            ports.jobs.unblock(task_id, ANSWERABLE)
        kit.quiet("teams", "owner_seen", team_id, message_id)
        self._go(task)
        return {"ok": True, "message_id": message_id, "created": True}

    def _stopped_step(self, task):
        steps = self.jobs.current(task)
        failed = [s for s in steps if s["status"] == "failed"]
        if task["block_kind"] == "auto_retry":
            last = self.ports.teams.events(task["team_id"], "auto_retry_scheduled", task_id=task["id"], limit=1)
            planned = (last[0].get("after") or {}).get("step_id") if last else None
            failed = [s for s in steps if s["step_id"] == planned and s["status"] in STEP_OPEN] or failed
        waiting = [s for s in steps if s["status"] in ("queued", "held", "waiting")]
        cut = [s for s in steps if s["status"] == "interrupted"]
        return failed[-1] if failed else waiting[0] if waiting else cut[-1] if cut else None

    # more room

    def extend(self, team_id, task_id, brain=None):
        kit, ports = self.kit, self.ports
        with kit.lock:
            team, task = self.find(team_id, task_id, brain)
            if task["status"] != "team_blocked" or task["block_kind"] != "cap_reached":
                raise Refused(409, kit.say("not_capped"))
            event = self._refused(task)
            used, now = self._usage(team, task, len((event or {}).get("specs") or ()))
            cap = (event or {}).get("cap") or next((c for c in EXTRA if now[c] is not None and used[c] >= now[c]), None)
            over = cap and now[cap] is not None and (used[cap] > now[cap] if cap == "task_steps" and event else used[cap] >= now[cap])
            if not ports.jobs.unblock(task_id, ("cap_reached",)):
                raise Refused(409, kit.say("not_capped"))
            answer = {"ok": True, "cap": None, "added": 0, "value": None}
            if over:
                value = max(now[cap], used[cap]) + EXTRA[cap]
                ports.teams.raise_limit(team_id, cap, value)
                answer.update(cap=cap, added=value - now[cap], value=value)
                ports.teams.log(team_id, "caps_extended", "owner", None,
                                {"task_id": task_id, "cap": cap, "added": answer["added"], "value": value})
                text = kit.say(f"caps_extended_{cap}", title=task["title"], added=answer["added"], value=value)
                kit.attempt(lambda: kit.post(team_id, "system", text, meta={"kind": "caps_extended"}))
            self._add_refused(task, event, force=True)
        self._go(task)
        return answer

    def _usage(self, team, task, coming):
        """What the job has used, and the limits in force, per kind of limit."""
        jobs, limits = self.jobs, self.ports.teams.limits(team["id"])
        used = {"task_turns": jobs.turns.store.used_by_task(task["id"]), "task_steps": jobs.steps_used(task["id"]) + coming,
                "daily_turns": jobs.turns.store.used_today(team["id"], self.kit.day_start())}
        return used, {"task_turns": jobs.turns.task_cap(team, task, limits), "task_steps": limits.get("task_steps"),
                      "daily_turns": limits.get("daily_turns")}

    def _refused(self, task):
        """The last cap this job hit, unless it has been dealt with since."""
        last = self.ports.teams.events(task["team_id"], "cap_blocked", task_id=task["id"], limit=1)
        raised = self.ports.teams.events(task["team_id"], "caps_extended", task_id=task["id"], limit=1)
        if not last or (raised and raised[0]["created_at"] > last[0]["created_at"]):
            return None
        return last[0].get("after") or None

    def _add_refused(self, task, event, force):
        """Put back exactly the steps that did not fit, unless the job makes them again by itself."""
        jobs, specs = self.jobs, []
        steps = {s["step_id"]: s for s in jobs.current(task)}
        for spec in (event or {}).get("specs") or ():
            rebuilt = spec.get("kind") in LEADER_KINDS or not steps
            if spec.get("rev") in (None, task["team_rev"]) and spec.get("kind") and spec.get("agent") and (force or not rebuilt):
                specs.append(dict(spec, after=spec.get("after") or []))
        parent = steps.get((event or {}).get("continues"))
        if parent and (not force or parent["status"] != "waiting"):
            return
        if specs and jobs._add(None, task, specs, force=force) and parent:
            jobs.steps.update(parent["step_id"], status="continued")

    # signals

    def contributors(self, task):
        """{agent key: share} of the current result; empty when there is none."""
        steps = self.jobs.current(task)
        base, works = self.jobs.results(steps)
        final = base or (works[-1] if works else None)
        if not final:
            return {}
        makers = list(dict.fromkeys(s["agent_key"] for s in steps if s["status"] == "done" and s["applied"] and s["kind"] == "work"))
        if base and base["kind"] == "synthesize":
            split = self.kit.quiet("split_shares", "", base["result_msg_id"], base["agent_key"], makers)
            if split:
                return split
        makers = makers or [final["agent_key"]]
        return {key: 1 / len(makers) for key in makers}

    def _unsatisfied(self, task, shares):
        if shares:
            self.kit.quiet("signals", "emit", False, shares, f"job:{task['id']}:{task['team_rev']}", task["team_id"])

    # doors for the units outside the room; all callable from a worker thread

    def add_steps(self, task_id, specs):
        """"added", or "stopped" when the job has no steps left to give."""
        with self.kit.lock:
            task = self.ports.jobs.get(task_id)
            clean = [dict(s, after=s.get("after") or [], held=bool(s.get("held") or s.get("after"))) for s in specs]
            added = self.jobs._add(None, task, clean)
        self._go(task)
        return "added" if added else "stopped"

    def set_step(self, step_id, status=None, note=None, applied=None):
        fields = {k: v for k, v in (("status", status), ("note", note), ("applied", applied)) if v is not None}
        with self.kit.lock:
            return self.jobs.steps.update(step_id, **fields)

    def block_job(self, task_id, kind, reason, line=True, letter=True):
        with self.kit.lock:
            task = self.ports.jobs.get(task_id)
            self.jobs.block(task, Halt(kind, reason, task["team_rev"]), owner=None, line=line, letter=letter)

    def release_job(self, task_id, kinds=None):
        with self.kit.lock:
            task = self.ports.jobs.get(task_id)
            freed = self.ports.jobs.unblock(task_id, kinds)
        self._go(task)
        return freed

    def member_left(self, team_id, agent_key):
        with self.kit.lock:
            for task in self.jobs.unfinished(team_id):
                self.jobs.person_left(task, agent_key)
        self.jobs.wake()

    def leader_changed(self, team_id):
        """Jobs stopped for want of a leader go back to their place in the queue."""
        with self.kit.lock:
            for task in self.ports.jobs.by_status("team_blocked", team_id):
                if task["block_kind"] == "no_leader" and self.ports.teams.get(team_id).get("leader_key"):
                    self.ports.jobs.unblock(task["id"], ("no_leader",))
        self.team_changed(team_id)

    def team_changed(self, team_id):
        """The team was paused or resumed: running jobs look again now, waiting ones may start."""
        for run in list(self.jobs.runs.values()):
            if run.team_id == team_id:
                self.kit.on_loop(run.wake.set)
        self.kit.push_state(team_id)
        self.jobs.wake()

    def archive_jobs(self, team_id):
        """After the team was archived; jobs still running here end themselves at their next resting point."""
        with self.kit.lock:
            for task in self.jobs.unfinished(team_id):
                if task["id"] not in self.jobs.runs and not (
                        task["status"] == "team_running" and self.kit.process.owner_alive(task.get("claimed_by"))):
                    self.jobs.drop(task)
        self.team_changed(team_id)
