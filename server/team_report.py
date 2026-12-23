"""Report a team's result to the chat that asked for it. Called every few seconds."""
import inspect
import logging
import re
import threading

from team_ports import safe
from team_texts import say

log = logging.getLogger("naota.team")

FIRST_ASK = 1000
FULL_CHARS, SHORT_CHARS = 1500, 400
TITLE_CHARS = 120
WHY_CHARS = 300
MORE = " [...]"
WITH_WHY = ("needs_owner", "acceptance_failed", "blocked", "cancelled")
OWNER_KINDS = ("acceptance_review", "approval_expired", "rejected", "waiting_user")
SILENT = ("checking", "retrying", "running", "queued")
CLOSING = ("cancelled", "done", "done_pass", "done_unverified")
GONE = "team_gone"


def classify(task, outcome):
    """Short code for where a job stands; `outcome()` is asked only when it is done."""
    status, kind = task.get("status"), task.get("block_kind") or ""
    if status == "team_blocked":
        if kind == "acceptance_checking":
            return "checking"
        if kind == "acceptance_failed":
            return "acceptance_failed"
        if kind == "auto_retry":
            return "retrying"
        return "needs_owner" if kind in OWNER_KINDS or "approval" in kind else "blocked"
    if status == "done":
        return {None: "done", True: "done_pass", False: "done_unverified"}[outcome()]
    return {"team_running": "running", "team_queued": "queued",
            "cancelled": "cancelled"}.get(status)


def said_key(code, task):
    kind = "" if code in CLOSING else task.get("block_kind") or ""
    return re.sub(r"\s", "_", f"{code}:{kind}:{task.get('revision') or 1}")


def cut(text, limit):
    text = str(text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + MORE


def unmarked(text):
    """Without the marks that plain channels would show as they are."""
    lines = [re.sub(r"^\s{0,3}#{1,6}\s+", "", line) for line in str(text or "").splitlines()
             if not line.lstrip().startswith("```")]
    return "\n".join(lines).replace("**", "").replace("`", "")


def standing(pick, code, task):
    """The sentence for where a job stands, with the reason when there is one."""
    why = " ".join(unmarked(task.get("reason")).split()) if code in WITH_WHY else ""
    if not why:
        return say(pick, "report." + code)
    if len(why) > WHY_CHARS:
        why = cut(why, WHY_CHARS - len(MORE))
    return say(pick, f"report.{code}_why", why=why)


class TeamReports:
    def __init__(self, service, outcome=lambda task_id: None):
        """`outcome(task_id)`: None, True or False, as Acceptance.outcome answers."""
        self.service = service
        self.ports = service.ports
        self.outcome = outcome
        self._guard = threading.Lock()
        self._sending = set()  # destinations with a sender at work
        self._ready = {}       # reports that could not be sent yet, already worded

    def tick(self):
        """Hand due reports to one sender per destination and return at once."""
        if not self.service.store.exists():  # no store is not the same as a deleted team
            return
        limit, tasks = FIRST_ASK, self.ports.tracked_tasks(FIRST_ASK)
        while len(tasks) >= limit:  # old waiting jobs must never hide a new result
            limit *= 2
            tasks = self.ports.tracked_tasks(limit)
        due = {}
        for task in tasks:
            meta = task.get("metadata") or {}
            if not meta.get("core") or meta.get("core_closed"):
                continue
            if not self.service.store.get(task["team_id"]):
                safe(self.ports.write_core, task["id"], {"core_said": GONE, "core_closed": True})
                continue
            if task.get("status") != "done":
                code = classify(task, None)
                said = str(meta.get("core_said") or "").split()
                if code in SILENT or code is None or said_key(code, task) in said:
                    continue
            due.setdefault(meta["core"].get("report_to") or "", []).append(task)
        for target, jobs in due.items():
            with self._guard:
                if target in self._sending:
                    continue
                self._sending.add(target)
            threading.Thread(target=self._send_all, args=(target, jobs), daemon=True).start()

    def _send_all(self, target, jobs):
        try:
            for task in jobs:
                safe(self._send, target, task)
        finally:
            with self._guard:
                self._sending.discard(target)

    def _send(self, target, task):
        # The list may be older than the last delivery: look again before sending.
        task = self.ports.task(task["id"])
        meta = (task or {}).get("metadata") or {}
        team = self.service.store.get(task["team_id"]) if task else None
        if not team or not meta.get("core") or meta.get("core_closed"):
            return
        state = (task["status"], task.get("block_kind"), task.get("revision"), task.get("reason"))
        ready = self._ready.get(task["id"])
        if not ready or ready[0] != state:
            code = classify(task, lambda: self.outcome(task["id"]))
            if code is None or code in SILENT:
                return
            ready = (state, code, *self.word(task, team, code, meta["core"]))
        code, full, short = ready[1:]
        key, said = said_key(code, task), str(meta.get("core_said") or "").split()
        if key not in said:
            self._ready[task["id"]] = ready
            answer = self.ports.send_report({
                "to": target, "full": full, "short": short, "kind": "report", "label": "Team",
                "source": "team", "brain": meta["core"].get("brain") or team["brain_id"],
                "dedup": f"teamcore:{task['id']}:{key}"})
            if inspect.isawaitable(answer):
                answer = self.ports.wait(answer)
            sent, reason = answer if isinstance(answer, tuple) else (answer, "")
            if not sent:
                log.warning("team report %s not delivered yet: %s", task["id"], reason)
                return
        self.ports.write_core(task["id"], {
            "core_said": " ".join([key, *(old for old in said if old != key)]),
            **({"core_closed": True} if code in CLOSING else {})})
        self._ready.pop(task["id"], None)

    def word(self, task, team, code, core):
        """(full, short) wording of one report."""
        pick = self.ports.pick
        head = [say(pick, "report.head", team=team["name"],
                    title=cut(" ".join(str(task.get("title") or "").split()), TITLE_CHARS)),
                say(pick, "report.id", task=task["id"]), standing(pick, code, task)]
        if code in ("needs_owner", "acceptance_failed"):
            head.append(say(pick, "report.card", team=team["name"]))

        def result(limit):
            text = cut(unmarked(task.get("result")), limit) if code.startswith("done") else ""
            return ["", say(pick, "report.result"), text] if text else []

        tail = ["", say(pick, "report.where", team=team["name"], task=task["id"]),
                say(pick, "report.correlation", id=core.get("correlation_id") or "-")]
        return ("\n".join([*head, *result(FULL_CHARS), *tail]),
                "\n".join([*head, *result(SHORT_CHARS)]))
