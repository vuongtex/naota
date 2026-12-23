"""The `naota_goal` tool as an assistant sees it: its description, its answers, and the reminder
that goes into the instructions of an assistant with Auto on."""
import datetime
import logging

from goal_frame import FrameError
from goal_intake import Refused

log = logging.getLogger("naota.goals")
NAME, MIN_MODE = "naota_goal", "safe"

DESCRIPTION = (
    "Keep a goal the owner hands over: a result to follow to its end after this chat, checked and "
    "retried in the background. NOT for: questions or advice, work you can finish in this reply, one background job that "
    "runs once (naota_task), a reminder or fixed time (naota_schedule).\n"
    "create: needs relevant_quote, criteria, horizon. One message makes one goal.\n"
    "update: goal_id, expected_revision and only what changes. The deadline, targets, constraints and "
    "guards already set can only be added to; to remove one the owner presses Drop on the goal card. "
    "Tell the owner about every part reported as not applied.\n"
    "list: your open goals.\n"
    "Background work sees only the owner's words and this frame: gather other data in this turn. "
    "An answer starting with ERROR: changed nothing: fix it, or answer normally.")


def _text(description=""):
    return {"type": "string", "description": description} if description else {"type": "string"}


def _list(item, description=""):
    out = {"type": "array", "items": item}
    return dict(out, description=description) if description else out


_CHECK = {"type": "object", "properties": {
    "description": _text(), "evaluator": _text(),
    "params": {"type": "object", "properties": {
        "path": _text(), "min_chars": {"type": "integer"}, "must_contain": _list(_text())}}}}

SCHEMA = {"type": "object", "required": ["op"], "properties": {
    "op": {"type": "string", "enum": ["create", "update", "list"]},
    "understanding": _text("the result, one sentence; empty if unclear"),
    "relevant_quote": _text("word for word from the owner's message"),
    "criteria": _list(_CHECK, "evaluator artifact_contract (checked by machine: path inside the brain, "
                              "min_chars, must_contain) or human_confirmation (no params)"),
    "horizon": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": ["deadline", "review", "event", "maintain"]},
        "at_iso": _text(), "from_user": {"type": "boolean"}, "quote": _text(), "event": _text(),
        "reason": _text()},
        "description": "deadline needs the owner's quote; review: a time you choose"},
    "stage": {"enum": ["discovery", "delivery"]}, "mode": {"enum": ["achieve", "maintain"]},
    "assumptions": _list(_text()), "constraints": _list(_text(), "the owner's demands"),
    "targets": _list({"type": "object", "properties": {"text": _text(), "quote": _text()}},
                     "figures the owner named, with quotes"),
    "open_questions": _list(_text(), "at most 3"),
    "guards": _list({"type": "object"}, "like criteria; must stay true, at most 5"),
    "user_unsure": {"type": "boolean"}, "goal_id": _text(),
    "expected_revision": {"type": "integer"}, "reason": _text("why")}}

REMINDER = (
    "Auto is on. Work you can finish now: do it now. One background job: naota_task. A reminder or fixed "
    "time: naota_schedule. A result to follow after this chat: naota_goal op=create; more about it later: "
    "op=update. Questions and advice: just answer, no goal. Hand in a finished file whole with "
    "naota_submit_deliverable. ")


def reminder(auto, claude_code):
    """The paragraph for the instructions of an assistant with Auto on; '' for every other chat."""
    if not auto:
        return ""
    where = ("ToolSearch with mcp__naota-plugins__naota_goal" if claude_code
             else "naota_search_tools with naota_goal")
    return REMINDER + "Tool not loaded? Find it with %s." % where


class GoalTool:
    def __init__(self, ports, intake):
        self.p, self.intake = ports, intake

    def __call__(self, args):
        """One call from a model. Always text; a refusal starts with ERROR: and changed nothing."""
        args = args if isinstance(args, dict) else {}
        try:
            op = args.get("op")
            if op == "create":
                return self._created(*self.intake.create(args))
            if op == "update":
                return self._updated(*self.intake.update(args))
            if op == "list":
                goals = self.intake.mine()
                return "\n\n".join(map(self.describe, goals)) if goals else "You have no open goals."
            return "ERROR: op must be create, update or list."
        except FrameError as error:
            return "ERROR: %s. Nothing was saved. Fix this and call again, or answer normally." % error
        except Refused as error:
            tail = "" if error.code in ("closed", "stale", "not_found", "bad_request") \
                else " Nothing was saved. Answer the owner normally."
            return "ERROR: %s.%s" % (str(error).rstrip("."), tail)
        except Exception:
            log.exception("naota_goal")
            return "ERROR: the goal store could not be used. Nothing was saved. Answer the owner normally."

    def describe(self, goal):
        frame = goal["frame"]
        out = ["Goal %s, revision %d. Stage: %s. Mode: %s." % (
            goal["id"], goal["revision"], frame["stage"], frame["mode"]),
            "Understanding: " + (frame["understanding"] or "(not clear yet)"), "Criteria:"]
        out += ["- %s [%s] %s%s" % (c["id"], c["evaluator"], c["description"],
                                    " " + str(c["params"]) if c["params"] else "")
                for c in frame["criteria"]]
        out.append("Horizon: " + self._horizon(frame["horizon"]))
        for name, items in (("Owner's targets", [t["text"] for t in frame["targets"]]),
                            ("Assumptions", frame["assumptions"]), ("Constraints", frame["constraints"]),
                            ("Open questions", frame["open_questions"]),
                            ("Guards", ["%s %s" % (g["id"], g["description"]) for g in frame["guards"]])):
            if items:
                out.append("%s: %s" % (name, "; ".join(items)))
        out.append("Model calls: %d used of %d." % (goal["calls_used"], goal["budget_calls"]))
        return "\n".join(out)

    def _horizon(self, horizon):
        when = ""
        if horizon.get("at") is not None:
            when = datetime.datetime.fromtimestamp(horizon["at"], self.p.tz()).isoformat(
                timespec="minutes")
        return {
            "deadline": "the owner's deadline, %s (\"%s\")" % (when, horizon.get("quote") or ""),
            "review": "internal review point, %s; not a deadline of the owner" % when,
            "event": "waiting for: %s" % (horizon.get("event") or ""),
            "maintain": "kept up until the owner stops it",
        }.get(horizon.get("kind"), "none")

    def _tail(self, turn, goal):
        note = self.p.scope.note(goal, turn["ref"]) if goal["path"] else ""
        return "\n" + note if note else ""

    def _created(self, turn, goal, created, notes):
        head = "Goal saved." if created else "This message already has this goal; nothing was added."
        if notes:
            head += "\nNote: " + "\nNote: ".join(notes)
        if goal["status"] != "active":
            return "%s\n%s\nIt is closed (%s) and no longer runs: do not tell the owner that work goes " \
                   "on." % (head, self.describe(goal), goal["status"])
        return "%s\n%s\n%s%s" % (head, self.describe(goal), (
            "Tell the owner truthfully: work goes on after this chat, within at most %d model calls; news "
            "will appear in this chat by itself; do not promise when it will be done. Background work "
            "starts once this turn ends and cannot read anything but the owner's words and this frame, so "
            "do the parts that need other data now." % goal["budget_calls"]), self._tail(turn, goal))

    def _updated(self, turn, goal, refused, notes, changed):
        head = ("Goal updated to revision %d." % goal["revision"] if changed
                else "Nothing changed: the goal stays as it was.")
        if refused:
            head += "\nNot applied, tell the owner:\n- " + "\n- ".join(refused)
        if notes:
            head += "\nNote: " + "\nNote: ".join(notes)
        if goal["paused"]:
            head += "\nThe goal is still paused; only the owner resumes it."
        return "%s\n%s%s" % (head, self.describe(goal), self._tail(turn, goal))
