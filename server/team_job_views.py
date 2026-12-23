"""What the Jobs tab reads. Never one store read per job."""

from team_kit import Refused, log, one_line

RECENT, ARCHIVE_DEPTH = 30, 500
CARD_STEPS, CARD_BRIEF, CARD_RESULT = 20, 240, 4000


class JobViews:
    def __init__(self, kit, control, turns, chat):
        self.kit, self.ports, self.turns, self.chat = kit, kit.ports, turns, chat
        self.control, self.jobs = control, control.jobs

    def _steps(self, task_ids):
        try:
            return self.jobs.steps.of_tasks(task_ids)
        except Exception as exc:  # the job itself must stay on the page
            log.warning("reading team steps failed: %s", exc)
            return {}

    @staticmethod
    def _card(steps):
        return [{"agent_key": s["agent_key"], "kind": s["kind"], "status": s["status"], "brief": one_line(s["brief"], CARD_BRIEF)}
                for s in steps[-CARD_STEPS:]]

    def queue(self, team_id, brain=None):
        self.chat.team(team_id, brain)
        found = self.ports.jobs.queue(team_id)
        with_steps = self._steps([t["id"] for t in found["running"] + found["blocked"]])

        def shown(task):
            return dict(task, task_id=task["id"], steps=self._card(with_steps.get(task["id"], [])))

        busy = self.turns.busy_elsewhere(team_id, self.ports.teams.members(team_id))
        finished, archived = self._ended(team_id)
        return {"ok": True, "team_id": team_id, "version": found["version"], "running": [shown(t) for t in found["running"]],
                "waiting": [dict(t, task_id=t["id"]) for t in found["waiting"]], "blocked": [shown(t) for t in found["blocked"]],
                "busy": busy, "finished": finished, "archived": archived}

    def prioritize(self, team_id, task_id, on, version, brain=None):
        try:
            self.control.prioritize(team_id, task_id, on, version, brain)
        except Refused as no:
            if no.extra.get("code") == "queue_changed":
                no.extra["queue"] = self.queue(team_id)
            raise
        return {"ok": True, "queue": self.queue(team_id)}

    def _ended(self, team_id):
        marks = self.kit.quiet("marks", "of_team", team_id) or {}
        finished, archived = [], []
        for task in self.ports.jobs.ended(team_id, ARCHIVE_DEPTH):
            mark = marks.get(task["id"])
            if mark != "deleted":
                (archived if mark else finished).append(task)
        finished = finished[:RECENT]
        steps = self._steps([t["id"] for t in finished + archived])

        def light(task):
            return {"id": f"team:{task['id']}", "task_id": task["id"], "title": task["title"], "bucket": "done", "status": task["status"],
                    "cancelled": task["status"] == "cancelled", "created_at": task["created_at"], "updated_at": task["updated_at"]}

        return ([dict(light(t), result=(t.get("result") or "")[:CARD_RESULT], steps=self._card(steps.get(t["id"], []))) for t in finished],
                [dict(light(t), agents=list(dict.fromkeys(s["agent_key"] for s in steps.get(t["id"], [])))) for t in archived])

    def one(self, team_id, task_id, brain=None):
        _, task = self.control.find(team_id, task_id, brain)
        messages = self.chat.dress(team_id, self.ports.sessions.of_task(task_id, after_id=0))
        acceptance, valid = self.kit.quiet("acceptance", "view", task_id) or (None, task["status"] == "done")
        return {"ok": True, "task": dict(task, task_id=task["id"]), "steps": self.jobs.steps.of_task(task_id), "messages": messages,
                "acceptance": acceptance, "completion_valid": valid,
                "usage": {"turns": self.turns.store.used_by_task(task_id), "steps": self.jobs.steps_used(task_id),
                          **(self.kit.quiet("usage", "for_task", task_id) or {})}}
