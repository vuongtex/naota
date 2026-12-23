"""Judging a goal on evidence: files in the brain, outputs of turns, the owner's confirmations."""
import errno
import os

import goal_frame
from goal_frame import HUMAN, MACHINE
from goal_store import one, rows
from goal_text import loads, norm, sha

JUDGE = "goal-check.v2"
PRODUCT_LINKS = ("chat_output", "submission")
OUTCOMES = ("feedback.outcome_accepted", "feedback.outcome_rejected")


class Files:
    """Files of one brain, each read once in the life of this object."""

    def __init__(self, root):
        self.root, self._seen = os.path.realpath(root), {}

    def read(self, path):
        """{state: ok|missing|unreadable, text, sha}. A path that leaves the brain is unreadable."""
        if path not in self._seen:
            self._seen[path] = self._read(path)
        return self._seen[path]

    def _read(self, path):
        bad = {"state": "unreadable", "text": "", "sha": ""}
        try:
            full = os.path.realpath(os.path.join(self.root, goal_frame.clean_path(path)))
            if os.path.commonpath([full, self.root]) != self.root:
                return bad
            with open(full, "rb") as handle:
                data = handle.read()
        except OSError as error:
            gone = error.errno in (errno.ENOENT, errno.ENOTDIR)
            return dict(bad, state="missing") if gone else bad
        except ValueError:              # a bad path, or another drive
            return bad
        try:
            return {"state": "ok", "text": data.decode("utf-8-sig"), "sha": sha(data)}
        except UnicodeDecodeError:
            return dict(bad, sha=sha(data))


def judge_text(text, params, pick):
    """(met|not_met, reason) of one text against min_chars and must_contain."""
    body = text.strip()
    if not body:
        return "not_met", pick("nội dung đang trống", "it is empty")
    short = params.get("min_chars") or 0
    if len(goal_frame.unicodedata.normalize("NFC", body)) < short:
        return "not_met", pick("mới có %d trên %d ký tự", "%d of %d characters so far") % (len(body), short)
    plain = norm(body)
    lacking = [phrase for phrase in goal_frame._items(params.get("must_contain"))
               if norm(phrase) not in plain]
    if lacking:
        return "not_met", pick("thiếu: ", "missing: ") + ", ".join(map(str, lacking))
    return "met", ""


def judge_guards(frame, files, pick):
    """[{id, description, verdict: clear|triggered|unknown, reason}]"""
    out = []
    for guard in frame["guards"]:
        verdict, reason, params = "unknown", "", guard["params"]
        if guard["evaluator"] != MACHINE or not params.get("path"):
            reason = pick("Naota chưa biết cách kiểm điều này", "Naota cannot check this yet")
        else:
            found = files.read(params["path"])
            if found["state"] == "missing":
                verdict, reason = "triggered", pick("file không còn", "the file is gone")
            elif found["state"] != "ok":
                reason = pick("không đọc được file", "the file cannot be read")
            else:
                met, reason = judge_text(found["text"], params, pick)
                verdict = "clear" if met == "met" else "triggered"
        out.append({"id": guard["id"], "description": guard["description"], "verdict": verdict,
                    "reason": reason})
    return out


def newest_output(conn, goal, revision=None):
    """The newest finished `work` action, of one revision or of any, as {id, receipt} or None."""
    sql, args = "", [goal["id"]]
    if revision is not None:
        sql, args = " AND revision = ?", args + [revision]
    row = one(conn, "SELECT id, revision, receipt_json FROM actions WHERE goal_id = ? AND kind = 'work' "
                    "AND status = 'succeeded'%s ORDER BY revision DESC, created_at DESC, seq DESC LIMIT 1"
              % sql, args)
    return row and {"id": row["id"], "revision": row["revision"], "receipt": loads(row["receipt_json"])}


def output_path(goal, action_id):
    return os.path.join(goal["output_root"], action_id + ".md")


def read_output(ports, goal, output):
    """{state, text, sha} of one finished turn: its file, else its evidence, only if unchanged."""
    receipt = output["receipt"]
    wanted, found = receipt.get("output_sha256") or "", None
    try:
        with open(output_path(goal, output["id"]), "rb") as handle:
            data = handle.read()
        found = (data.decode("utf-8"), sha(data))
    except (OSError, UnicodeDecodeError):
        pass
    if found is None or (wanted and found[1] != wanted):
        found = None
        for evidence_id in receipt.get("evidence_ids") or []:
            kept = ports.evidence.get(evidence_id)
            if kept and wanted and sha(kept[0]) == wanted:
                found = (kept[0], wanted)
    if found is None:
        return {"state": "unreadable", "text": "", "sha": ""}
    return {"state": "ok", "text": found[0], "sha": found[1]}


def has_product(conn, goal):
    """Did this revision make anything yet: a finished turn, or a version taken from the chat?"""
    if newest_output(conn, goal, goal["revision"]):
        return True
    return bool(one(conn, "SELECT 1 AS x FROM evidence_links WHERE goal_id = ? AND revision = ? "
                          "AND kind IN (?, ?) LIMIT 1", (goal["id"], goal["revision"]) + PRODUCT_LINKS))


def product(ports, conn, goal, files):
    """{state, text, sha, output}: what the owner can look at for this revision. state 'none' while
    this revision has made nothing, even when an older file is on the disk."""
    output = newest_output(conn, goal, goal["revision"])
    if not (output or has_product(conn, goal)):
        return {"state": "none", "text": "", "sha": "", "output": None}
    if goal["path"]:
        return dict(files.read(goal["path"]), output=output)
    if not output:
        return {"state": "none", "text": "", "sha": "", "output": None}
    return dict(read_output(ports, goal, output), output=output)


def confirmation(conn, goal, criterion_id, artifact):
    """The owner's last word on this criterion for exactly this content.
    (verdict, comment, by, older): `older` is True when they only judged another content."""
    older = False
    cursor = conn.execute(
        'SELECT kind, payload_json, "by" FROM goal_events WHERE goal_id = ? AND kind IN (?, ?) '
        "AND revision = ? ORDER BY id DESC", (goal["id"],) + OUTCOMES + (goal["revision"],))
    for kind, raw, by in cursor:                 # stops at the first match, so old clicks cost nothing
        payload = loads(raw)
        if payload.get("criterion_id") != criterion_id:
            continue
        if artifact and payload.get("artifact_ref") == artifact:
            met = "met" if kind == OUTCOMES[0] else "not_met"
            return met, str(payload.get("comment") or ""), by, False
        older = True
    return "unknown", "", "", older


def human_result(conn, goal, criterion, artifact, pick):
    verdict, comment, by, older = confirmation(conn, goal, criterion["id"], artifact)
    if verdict == "not_met":
        reason = pick("bạn nói chưa được", "you said not yet") + (": " + comment if comment else "")
    elif verdict == "met":
        reason = ""
    elif older:
        reason = pick("lần xác nhận trước là cho bản cũ", "the earlier answer was for an older version")
    elif artifact:
        reason = pick("chờ bạn xem", "waiting for you to look")
    else:
        reason = pick("chưa có sản phẩm để xem", "there is nothing to look at yet")
    result = {"id": criterion["id"], "evaluator": HUMAN, "description": criterion["description"],
              "verdict": verdict, "reason": reason}
    if by:
        result["confirmed_by"] = by
    return result


def total(results):
    verdicts = {item["verdict"] for item in results}
    if not verdicts or verdicts == {"met"}:
        return "met" if verdicts else "unknown"
    return "not_met" if "not_met" in verdicts else "unknown"


def judge(ports, conn, goal, files, extra=()):
    """Judge the open revision. Writes nothing; `snapshots` are the texts still to be kept as
    evidence. `extra`: guard ids whose publish was refused for this version."""
    pick, results, snapshots = ports.pick, [], {}
    made = product(ports, conn, goal, files)
    for item in goal["frame"]["criteria"]:
        if item["evaluator"] == HUMAN:
            results.append(human_result(conn, goal, item, made["sha"], pick))
            continue
        verdict, reason, seen = "unknown", "", None
        if item["evaluator"] != MACHINE:
            reason = pick("Naota chưa biết cách kiểm điều này", "Naota cannot check this yet")
        elif item["params"].get("path"):
            seen, label = files.read(item["params"]["path"]), item["params"]["path"]
            if seen["state"] == "missing":
                verdict, reason = "not_met", pick("chưa có file", "there is no file yet")
        else:
            label = "output"
            seen = made if not goal["path"] else _output(ports, conn, goal)
            if seen["state"] == "none":
                reason = pick("chưa làm ra bản nào", "nothing has been made yet")
        if seen and seen["state"] == "ok":
            verdict, reason = judge_text(seen["text"], item["params"], pick)
            snapshots[label] = seen
        elif seen and seen["state"] == "unreadable":
            reason = pick("không đọc được file", "the file cannot be read")
        results.append({"id": item["id"], "evaluator": item["evaluator"],
                        "description": item["description"], "verdict": verdict, "reason": reason,
                        **({"label": label} if seen and seen["state"] == "ok" else {})})
    guards = judge_guards(goal["frame"], files, pick)
    names = {guard["id"]: guard["description"] for guard in guards}
    for guard_id in extra:
        results.append({"id": "guard:" + guard_id, "evaluator": "guard",
                        "description": names.get(guard_id, guard_id), "verdict": "not_met",
                        "reason": pick("bản mới làm hỏng điều này nên chưa được dùng",
                                       "the new version breaks this, so it was not used")})
    if made["state"] == "ok":
        snapshots.setdefault(goal["path"] or "output", made)
    return {"verdict": total(results), "results": results, "guards": guards, "snapshots": snapshots,
            "artifact": made["sha"], "made": made["state"] != "none"}


def _output(ports, conn, goal):
    output = newest_output(conn, goal, goal["revision"])
    return read_output(ports, goal, output) if output else {"state": "none", "text": "", "sha": ""}


def only_human_left(report):
    """Everything a machine checks is met and the owner has not answered about a real product."""
    left = [item for item in report["results"] if item["verdict"] != "met"]
    return bool(left and report["artifact"]
                and all(i["evaluator"] == HUMAN and i["verdict"] == "unknown" for i in left))


def last_assessment(conn, goal, revision=None):
    """The newest judgement of a revision that has criterion lines, as a payload dict."""
    # Guard watching adds rows without criterion lines; SQLite skips those faster than Python can.
    for row in conn.execute("SELECT payload_json FROM assessments WHERE goal_id = ? AND revision = ? "
                            "AND payload_json LIKE '%\"criterion_results\"%' AND payload_json NOT LIKE "
                            "'%\"criterion_results\": []%' "
                            "ORDER BY id DESC", (goal["id"], revision or goal["revision"])):
        payload = loads(row[0])
        if payload.get("criterion_results"):
            return payload
    return {}


def comments(conn, goal, limit):
    """The owner's latest remarks on this revision, oldest first."""
    found = rows(conn, "SELECT payload_json FROM goal_events WHERE goal_id = ? AND kind IN "
                       "('feedback.goal_fit_confirmed', 'feedback.goal_fit_rejected', ?, ?) "
                       "AND revision = ? ORDER BY id DESC LIMIT ?",
                 (goal["id"],) + OUTCOMES + (goal["revision"], limit))
    said = [str(loads(row["payload_json"]).get("comment") or "").strip() for row in found]
    return [text for text in reversed(said) if text]


def fit(conn, goal):
    """confirmed, rejected or unknown: the owner's last word on how the goal was understood."""
    row = one(conn, "SELECT MAX(CASE WHEN kind = 'feedback.goal_fit_confirmed' THEN id END) AS yes, "
                    "MAX(CASE WHEN kind = 'feedback.goal_fit_rejected' THEN id END) AS no "
                    "FROM goal_events WHERE goal_id = ? AND revision = ? AND kind IN "
                    "('feedback.goal_fit_confirmed', 'feedback.goal_fit_rejected')",
              (goal["id"], goal["revision"]))
    yes, no = row["yes"] or 0, row["no"] or 0
    return "unknown" if not (yes or no) else "confirmed" if yes > no else "rejected"
