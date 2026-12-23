"""Taking over a file the assistant already wrote in the chat turn, and ending that turn's hold.

`ChatWrites` watches the tool events of a turn. A file counts as the assistant's only when the
machine saw the write succeed and saw nothing afterwards that might have touched it. Any doubt means
"not ours": taking a file of the owner by mistake is worse than one more model call.
"""
import logging
import os
import threading

import goal_check
from goal_store import one
from goal_text import lf, sha

log = logging.getLogger("naota.goals")

# Whole names only: a foreign connection may offer a tool whose name merely ends like one of these.
READ_ONLY = frozenset(
    ["Read", "Glob", "Grep", "LS", "ToolSearch", "WebFetch", "WebSearch", "TodoWrite"]
    + ["mcp__naota-plugins__" + name for name in ("naota_goal", "naota_now", "naota_date_add")]
    + ["mcp__naota__" + name for name in ("naota_search_tools", "naota_read_file", "naota_list_dir",
                                          "naota_connections", "naota_use_skill")]
    # Hands a draft to the publisher, which touches no file before the turn has ended.
    + ["mcp__naota-plugins__naota_submit_deliverable"])
BACKGROUND = frozenset(["Task", "Agent"])


def _place(path):
    return os.path.normcase(os.path.realpath(path))


class ChatWrites:
    """In memory on purpose: after a restart nothing is known, so nothing is taken over."""

    def __init__(self, ports):
        self.p, self._turns, self._lock = ports, {}, threading.Lock()

    def see(self, brain_id, message_ref, event):
        """One tool event of a running turn, in order."""
        kind = event.get("type")
        if kind not in ("tool_call", "tool_result"):
            return
        with self._lock:
            key = (brain_id, message_ref)
            if key not in self._turns:
                for old in [k for k in self._turns if not self.p.turn_alive(k[1])]:
                    del self._turns[old]
                self._turns[key] = {"written": {}, "pending": {}, "unsafe": set(), "background": False,
                                    "wrote": False}
            turn = self._turns[key]
            if kind == "tool_call":
                self._call(turn, brain_id, event)
            else:
                self._result(turn, event)

    def _call(self, turn, brain_id, event):
        name, call_id = event.get("name"), event.get("id")
        given = event.get("input") if isinstance(event.get("input"), dict) else {}
        if name in BACKGROUND or given.get("run_in_background"):
            turn["background"] = True
        if name == "Write":
            turn["wrote"] = True
            path, content = given.get("file_path"), given.get("content")
            if isinstance(path, str) and isinstance(content, str) and call_id:
                full = path if os.path.isabs(path) else os.path.join(self.p.brain_root(brain_id), path)
                # A command still running beside this write may touch the file after it.
                turn["pending"][call_id] = (_place(full), sha(lf(content)), bool(turn["unsafe"]))
        elif name not in READ_ONLY:
            turn["unsafe"].add(call_id)
            turn["written"].clear()
            turn["pending"] = {k: (place, digest, True)
                               for k, (place, digest, _) in turn["pending"].items()}

    @staticmethod
    def _result(turn, event):
        call_id = event.get("tool_use_id")
        turn["unsafe"].discard(call_id)
        place, digest, doubtful = turn["pending"].pop(call_id, (None, "", False))
        if not place or event.get("is_error"):
            return                              # a failed write leaves the earlier version standing
        if doubtful:
            turn["written"].pop(place, None)
        else:
            turn["written"][place] = digest

    def written(self, brain_id, message_ref, path):
        """(sha of the text with LF line ends, "") or ("", why not)."""
        with self._lock:
            turn = self._turns.get((brain_id, message_ref))
            if not turn or not turn["wrote"]:
                return "", "no_write"
            if turn["background"]:
                return "", "background_work"
            root = _place(self.p.brain_root(brain_id))
            place = _place(os.path.join(root, path))
            if os.path.commonpath([root, place]) != root:
                return "", "outside"
            digest = turn["written"].get(place)
            return (digest, "") if digest else ("", "not_certain")

    def forget(self, brain_id, message_ref):
        with self._lock:
            self._turns.pop((brain_id, message_ref), None)


class Handoff:
    def __init__(self, ports, store, step, writes):
        self.p, self.store, self.step, self.writes = ports, store, step, writes

    def _row(self, conn, goal, message_ref):
        """The hold of this very turn on this very revision, taken by this run of the app."""
        return one(conn, "SELECT h.*, a.agent_key, a.agent_config_version FROM handoffs h LEFT JOIN "
                         "handoff_agents a ON a.goal_id = h.goal_id AND a.revision = h.revision "
                         "WHERE h.goal_id = ? AND h.revision = ? AND h.message_ref = ? AND h.owner = ? "
                         "AND h.status = 'pending'",
                   (goal["id"], goal["revision"], message_ref, self.p.process_mark))

    def finish(self, goal_id, message_ref):
        """End of a chat turn for one goal. Returns a code for the log; background work may start."""
        with self.p.open_read() as conn:
            goal = self.store.load(conn, goal_id)
            if not goal or goal["status"] != "active":
                return "no_goal"
            row = self._row(conn, goal, message_ref)
        if not row:
            return "not_this_turn"
        submission, code = "", "released"
        if goal["path"]:
            with self.p.open_write() as conn:
                submission = self.p.scope.seal(conn, goal, message_ref)
            try:
                code = self._adopt(goal, row, message_ref)
            except Exception:
                log.exception("taking over the chat file of goal %s", goal_id)
                code = "error"
            if submission:
                code = self._publish(goal, row, submission)
        with self.p.open_write() as conn:
            self._release(conn, goal, message_ref)
        return code

    def _release(self, conn, goal, message_ref):
        changed = conn.execute(
            "UPDATE handoffs SET status = 'done', updated_at = ? WHERE goal_id = ? AND revision = ? AND "
            "message_ref = ? AND status = 'pending'",
            (self.p.now(), goal["id"], goal["revision"], message_ref)).rowcount
        if changed:
            self.p.pulse.add_reason(conn, goal["id"], goal["brain_id"], "handoff_done",
                                    "turn:" + message_ref, self.p.now(), goal["revision"])

    def _publish(self, goal, row, submission):
        try:
            result = self.p.scope.publish(goal, submission,
                                          self._may_act(goal, row["agent_config_version"]))
        except Exception:
            log.exception("publishing the submission of goal %s", goal["id"])
            result = {"status": "failed"}
        status = result.get("status") or "none"
        return "submission_published" if status in ("succeeded", "same") else "submission_" + status

    def _may_act(self, goal, version):
        """The usual question, except that our own chat turn is not a reason to wait."""
        return self.step.may_act(goal, version, own_turn=True)

    def _adopt(self, goal, row, message_ref):
        """Take the file the chat wrote as this goal's own version, or say why not."""
        digest, why = self.writes.written(goal["brain_id"], message_ref, goal["path"])
        if why:
            return why
        found = goal_check.Files(self.p.brain_root(goal["brain_id"])).read(goal["path"])
        if found["state"] != "ok" or sha(lf(found["text"])) != digest:
            return "file_changed"
        if row["agent_key"] != goal["agent_key"]:
            return "agent_changed"
        code = self._may_act(goal, row["agent_config_version"])()
        if code:
            return code
        try:
            evidence_id = self.p.evidence.put(goal["id"], "chat", found["text"], {"sha256": found["sha"]})
        except Exception:
            log.exception("evidence for goal %s", goal["id"])
            return "no_evidence"
        with self.p.open_write() as conn:
            fresh = self.store.load(conn, goal["id"])
            if fresh["status"] != "active" or fresh["paused"] or not self._row(conn, fresh, message_ref):
                return "not_this_turn"
            code = (self.p.switch.check(conn, goal["brain_id"], row["agent_key"],
                                        row["agent_config_version"], goal["id"])
                    or self.p.scope.adopt(conn, fresh, message_ref, goal["path"], found["sha"],
                                          evidence_id))
            if code:
                return code
            self.store.link_evidence(conn, fresh, fresh["revision"], evidence_id, "chat_output",
                                     found["sha"])
            self.store.add_event(conn, goal["id"], "artifact_adopted", {
                "path": goal["path"], "sha256": found["sha"], "evidence_id": evidence_id},
                revision=fresh["revision"], message_ref=message_ref,
                key="adopt:%d:%s" % (fresh["revision"], found["sha"]))
        return "adopted"
