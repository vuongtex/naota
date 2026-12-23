"""The live card of a goal. Reading only: no model, no write, no store created.

Every query asks for a fixed number of rows, so a goal that ran for months opens as fast as a new one.
"""
import logging

import goal_check
from goal_check import Files
from goal_store import one, rows
from goal_text import loads

log = logging.getLogger("naota.goals")
TIMELINE, WAKES, TRIALS = 8, 5, 3


def _part(name, fallback, fn, *args):
    """What another unit adds to the card. When it fails, its place is empty; the card stays."""
    try:
        value = fn(*args)
    except Exception:
        log.exception("goal card: %s", name)
        value = None
    return fallback if value is None else value


def directives(goal):
    """What the owner fixed and may drop: [{field, key, text}]"""
    frame, out = goal["frame"], []
    if frame["horizon"].get("kind") == "deadline":
        out.append({"field": "deadline", "key": "", "text": frame["horizon"].get("quote") or ""})
    out += [{"field": "target", "key": t["text"], "text": t["text"]} for t in frame["targets"]]
    out += [{"field": "constraint", "key": c, "text": c} for c in frame["constraints"]]
    out += [{"field": "guard", "key": g["id"], "text": g["description"]} for g in frame["guards"]]
    return out


class Cards:
    def __init__(self, ports, store, step):
        self.p, self.store, self.step = ports, store, step

    def view(self, conn, goal, files=None):
        files = files or Files(self.p.brain_root(goal["brain_id"]))
        frame = goal["frame"]
        made = goal_check.product(self.p, conn, goal, files)
        pulse = _part("pulse", {}, self.p.pulse.card, conn, goal)
        method = _part("method", {}, self.p.method.card, conn, goal)
        return {
            "goal_id": goal["id"], "revision": goal["revision"], "status": goal["status"],
            "run_state": goal["run_state"], "block_reason": goal["block_reason"],
            "paused": bool(goal["paused"]), "stage": frame["stage"], "mode": frame["mode"],
            "understanding": frame["understanding"], "assumptions": frame["assumptions"],
            "constraints": frame["constraints"], "targets": [t["text"] for t in frame["targets"]],
            "open_questions": frame["open_questions"], "horizon": frame["horizon"],
            "guards": [{"id": g["id"], "description": g["description"]} for g in frame["guards"]],
            "directives": directives(goal), "criteria": self._criteria(conn, goal, made["sha"]),
            "fit": goal_check.fit(conn, goal), "artifact_ref": made["sha"],
            "deliverable": self.step.deliverable(conn, goal),
            "calls_used": goal["calls_used"], "budget_calls": goal["budget_calls"],
            "method": method.get("method") or {
                "ref": goal["method_ref"], "label": "", "prev_ref": goal["method_prev_ref"],
                "checked_revision": goal["method_revision"]},
            "learning": method.get("learning"),
            "experiments": (method.get("experiments") or [])[:TRIALS],
            "scope": _part("scope", {"status": "none"}, self.p.scope.card, conn, goal)
            if goal["path"] else {"status": "none"},
            "team": _part("team", None, self.p.legacy.card, conn, goal),
            "next_wake": pulse.get("next_wake") if goal["status"] == "active" else None,
            "observe": self._observe(goal, pulse.get("watch_at")),
            "wakes_recent": (pulse.get("wakes_recent") or [])[-WAKES:],
            "source_drift": self._drift(conn, goal), "timeline": self._timeline(conn, goal),
        }

    def _criteria(self, conn, goal, artifact):
        last = {item.get("id"): item for item in
                goal_check.last_assessment(conn, goal).get("criterion_results", [])
                if isinstance(item, dict)}
        out = []
        for item in goal["frame"]["criteria"]:
            if item["evaluator"] == goal_check.HUMAN:
                found = goal_check.human_result(conn, goal, item, artifact, self.p.pick)
            else:
                found = last.get(item["id"], {})
            verdict = found.get("verdict")
            out.append({"id": item["id"], "description": item["description"],
                        "evaluator": item["evaluator"],
                        "verdict": verdict if verdict in ("met", "not_met") else "unknown",
                        "reason": found.get("reason") or ""})
        return out

    def _observe(self, goal, watch_at):
        def state(name, lost="", at=None):
            return {"state": name, "next_at": at, "lost_reason": lost}
        if goal["status"] != "active" or not goal["frame"]["guards"]:
            return state("none")
        if goal["block_reason"] == "guard":
            return state("stopped", "guard")
        code = "unassigned"
        if goal["agent_key"]:
            code = self.p.switch.gate(goal["brain_id"], goal["agent_key"])[0]
        if code or watch_at is None:
            return state("lost", code or "not_scheduled")
        return state("on", at=watch_at)

    @staticmethod
    def _drift(conn, goal):
        if goal["status"] != "active" or goal["block_reason"] != "source_drift":
            return None
        row = one(conn, "SELECT path, first_seen_at FROM source_observations WHERE goal_id = ? AND "
                        "path = ? ORDER BY first_seen_at DESC LIMIT 1", (goal["id"], goal["path"]))
        return row and {"path": row["path"], "since": row["first_seen_at"]}

    @staticmethod
    def _timeline(conn, goal):
        found = rows(conn, "SELECT kind, status, revision, created_at, receipt_json FROM actions "
                           "WHERE goal_id = ? ORDER BY created_at DESC, seq DESC LIMIT ?",
                     (goal["id"], TIMELINE))
        return [{"kind": row["kind"], "status": row["status"], "revision": row["revision"],
                 "at": row["created_at"], "error_code": loads(row["receipt_json"]).get("error_code") or ""}
                for row in reversed(found)]

    # ------------------------------------------------------------ for the pages

    def get(self, brain_id, goal_id):
        with self.p.open_read() as conn:
            goal = self.store.load(conn, goal_id, brain_id)
            return self.view(conn, goal) if goal else None

    def listed(self, brain_id, session_id="", agent_key="", unassigned=False):
        with self.p.open_read() as conn:
            found = self.store.listed(conn, brain_id, session_id, agent_key, unassigned)
            files = Files(self.p.brain_root(brain_id))
            return [self.view(conn, goal, files) for goal in found]
