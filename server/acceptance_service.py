"""Acceptance of a team's work: criteria, checks, fix rounds and the owner's decision.

Three stores take part: jobs, this team store and the chat. A decision is first written
down as a pending intent; every later stage may be repeated without a second effect, so a
crash anywhere is mended by running the same path again (`settle`). State changes happen
under the accept lock; reading products and running commands happen outside it.
"""
import logging
import threading

import acceptance_check as check
from acceptance_run import changed_names, digest, manifest_of, pin, sources_of, verify
from team_ports import safe
from team_texts import TeamError, say

log = logging.getLogger("naota.team")

CHECKING, REVIEW, FAILED = "acceptance_checking", "acceptance_review", "acceptance_failed"
BLOCKED = "team_blocked"
OVER = ("done", "cancelled")
FINISHED = ("passed", "accepted")
CARD = ("revision", "round", "contract_version", "output_manifest_hash")
# Splits a step's own brief from what acceptance added, so that rounds do not pile up.
MARK = "\n\n--- acceptance ---\n"
SHAPE = ("task_id", "criteria", "fix_rounds", "rounds_used", "status", "revision",
         "confirmed_by", "confirmed_at", "message_id", "contract_version", "contract_hash",
         "origin", "template_id", "template_version", "output_manifest", "output_manifest_hash",
         "source_snapshot_hash", "expected_outputs", "source_refs", "result_msg_id")


class DecisionError(TeamError):
    """A refused decision: a code for programs and a sentence for the owner."""

    def __init__(self, code):
        super().__init__("decide." + code, 404 if code == "not_found" else 409)
        self.code = code

    def payload(self, pick):
        return {"ok": False, "error": self.code, "message": self.text(pick)}


class CriteriaRefused(TeamError):
    def __init__(self, error):
        super().__init__("acceptance.refused")
        self.error = error

    def text(self, pick=None):
        return self.error.text(pick)


def last_round(contract, checks):
    """The newest round, if it still speaks about this contract and this request."""
    if not checks:
        return []
    rows = [row for row in checks if row["round"] == checks[-1]["round"]]
    current = (rows[0]["contract_version"] == contract["contract_version"]
               and rows[0]["revision"] == contract["revision"])
    return rows if current else []


def entry_of(evidence):
    """What the evidence of one check says about a file, shaped like a manifest entry."""
    entry = {"target": "file", "path": evidence["path"], "sha256": evidence.get("sha256") or ""}
    if evidence.get("exists") is False:
        entry["missing"] = True
    return {**entry, **{name: evidence[name] for name in ("size", "mtime")
                        if not entry["sha256"] and name in evidence}}


def by_hashes(hashes):
    return [{"target": "file", "path": path, "sha256": sha} for path, sha in hashes.items()]


def baseline(contract, rows):
    """The product as it was last checked; older rows kept it in other places."""
    return contract["output_manifest"] or [
        entry_of(row["evidence"]) for row in rows
        if row["evidence"].get("path") and row["kind"] != "source_snapshot"]


class Acceptance:
    def __init__(self, store, quality, teams):
        self.store = store
        self.quality = quality
        self.teams = teams
        self.ports = teams.ports
        self._guard = threading.Lock()
        self._running, self._again = set(), set()

    # ---- reading

    def contract_of(self, task_id):
        """The stored contract (team_id, criteria, status, ...) or None. Reads no product."""
        return self.store.get(task_id)

    def history(self, task_id):
        return self.store.checks(task_id)

    def shape(self, task_id, stale=None):
        """What pages are given. `stale` spares reading the products when it is known."""
        contract = self.store.get(task_id)
        if not contract:
            return None
        checks = self.store.checks(task_id)
        rows = last_round(contract, checks)
        finished = contract["status"] in FINISHED
        if not finished:
            stale = []
        elif stale is None:
            stale = self._stale(contract, rows)
        proven = bool(contract["output_manifest"])
        valid = finished and proven and not stale
        shape = {name: contract[name] for name in SHAPE}
        shape.update(
            last=[{name: row[name] for name in ("idx", "kind", "verdict", "evidence")}
                  for row in rows],
            rounds=checks[-1]["round"] if checks else 0, stale=stale, completion_valid=valid,
            verification="verified" if valid else
            "legacy_unverified" if finished and not proven else "pending")
        return shape

    def outcome(self, task_id):
        """For a finished job: None without criteria, else whether it still counts as passed."""
        shape = self.shape(task_id)
        return shape["completion_valid"] if shape else None

    def _stale(self, contract, rows):
        base = (contract["output_manifest"] or by_hashes(contract["confirmed_hashes"])
                or baseline(contract, rows))
        team = self.teams.store.get(contract["team_id"])
        if not team:
            return []
        files = {"criteria": [], "expected_outputs": [
            {"path": entry["path"]} for entry in base if entry["target"] == "file"]}
        message_id = next((entry["message_id"] for entry in base
                           if entry["target"] == "message"), None)
        return changed_names(base, manifest_of(team["brain_id"], files, message_id,
                                               self._message(message_id)))

    def _root(self, team_id):
        return self.teams.team(team_id)["brain_id"]

    def _message(self, message_id):
        return None if message_id is None else self.ports.message(message_id)

    def _row(self, task_id):
        """The contract; one that was lost is put back from its saved copy."""
        row = self.store.get(task_id)
        copies = [] if row else self.store.versions(task_id)
        return self.store.save(copies[-1]) if copies else row

    # ---- giving a job its criteria

    def ensure(self, task_id):
        """Make a job ready to be claimed; call when it is created and before a claim.

        Returns False only when its criteria are lost: such a job must not run.
        """
        self.settle(task_id)
        task = self.ports.task(task_id)
        if not task or not task.get("team_id") or task["status"] in OVER:
            return True
        if not self._row(task_id):
            if task.get("contract_version"):
                self._report_lost(task)
                return False
            draft = self._from_team(task)
            if draft is None:
                return True
            with self.ports.accept_lock:
                if not self.store.get(task_id):
                    self.store.save(draft)
        with self.ports.accept_lock:
            row, task = self.store.get(task_id), self.ports.task(task_id)
            if task["revision"] not in (row["job_revision"], row["revision"]):
                self._revise(row, task)
            elif not task.get("ready") or task.get("contract_version") != row["contract_version"]:
                self.ports.mark_ready(task_id, task["revision"], row["contract_version"])
        return True

    def _report_lost(self, task):
        with self.ports.accept_lock:
            self.ports.mark_ready(task["id"], task["revision"], task["contract_version"], False)
            if (task["status"], task.get("block_kind")) != (BLOCKED, FAILED):
                # A new key each time: the job may have been started again in between.
                self.ports.block_task(task["id"], FAILED, say(self.ports.pick, "acceptance.lost"),
                                      task["revision"], f"lost:{self.ports.now()}")

    def _from_team(self, task):
        """Criteria from the team's settings as they were when the job was created."""
        team_id, born = task["team_id"], task["created_at"]
        if not self.quality.enabled(team_id):
            return None
        was_on = bool((self.store.policy_at(team_id, born) or {}).get("enabled"))
        # A job older than the switch had no template of its own time: the newest applies.
        template = self.store.template(team_id, born if was_on else None)
        if template:
            return self._draft(task, template["criteria"], template["expected_outputs"],
                               template["source_refs"], template["fix_rounds"], "template",
                               "host", template)
        return self._draft(task, [{"kind": "owner_confirm", "target": "message"}], [], [],
                           check.ROUNDS_DEFAULT, "fallback", "host")

    def _draft(self, task, criteria, outputs, sources, rounds, origin, set_by, template=None):
        """A new contract version. Reads files, so it is made outside the lock."""
        copies = self.store.versions(task["id"])
        isolate = self.quality.enabled(task["team_id"]) or any(
            item.get("requires_isolated_checker") for copy in copies for item in copy["criteria"])
        draft = {
            "task_id": task["id"], "team_id": task["team_id"],
            "criteria": [dict(item) for item in criteria], "fix_rounds": rounds,
            "expected_outputs": outputs, "source_refs": [dict(ref) for ref in sources],
            "origin": origin, "set_by": set_by, "job_revision": task["revision"],
            "template_id": template["template_id"] if template else "",
            "template_version": template["version"] if template else None,
            "contract_version": max([copy["contract_version"] for copy in copies],
                                    default=task.get("contract_version") or 0) + 1,
        }
        if isolate:
            for item in draft["criteria"]:
                if item["kind"] == "command_ok":
                    item["requires_isolated_checker"] = True
        pin(self._root(task["team_id"]), draft)
        draft["contract_hash"] = digest([draft[name] for name in (
            "criteria", "expected_outputs", "source_refs", "fix_rounds")])
        return draft

    def _open_task(self, task_id):
        task = self.ports.task(task_id)
        if not task or not task.get("team_id"):
            raise TeamError("task.missing", 404)
        if task["status"] in OVER:
            raise TeamError("acceptance.over", 409)
        return task

    def set_criteria(self, task_id, criteria, fix_rounds=None):
        """The owner sets or replaces the criteria of a job that is not over."""
        try:
            criteria, rounds = check.clean_criteria(criteria), check.clean_rounds(fix_rounds)
        except check.CriteriaError as error:
            raise CriteriaRefused(error) from error
        self.settle(task_id)
        task, old = self._open_task(task_id), self._row(task_id)
        draft = self._draft(task, criteria, old["expected_outputs"] if old else [],
                            old["source_refs"] if old else [], rounds, "owner", "owner")
        with self.ports.accept_lock:
            task, old = self._open_task(task_id), self.store.get(task_id)
            stopped = task["block_kind"] if task["status"] == BLOCKED else ""
            if stopped in (CHECKING, REVIEW) and not self.quality.enabled(task["team_id"]):
                raise TeamError("acceptance.decide_first", 409)
            draft["job_revision"] = task["revision"]
            again = False
            if old:
                draft["contract_version"] = max(draft["contract_version"],
                                                old["contract_version"] + 1)
                draft.update({name: old[name] for name in
                              ("result_msg_id", "message_id", "created_at")})
                again = old["result_msg_id"] is not None and stopped in (CHECKING, REVIEW, FAILED)
            version = draft["contract_version"]
            if again:  # there is a product: check it again rather than make it again
                draft.update(status="checking", revision=task["revision"])
                self.ports.block_task(task_id, CHECKING, say(self.ports.pick, "acceptance.busy"),
                                      task["revision"], f"recheck:{version}")
            self.store.save(draft)
            self.ports.mark_ready(task_id, task["revision"], version)
            if not again and stopped == FAILED:
                self.ports.requeue_task(task_id, task["revision"], f"criteria:{version}")
            self._post(task, say(self.ports.pick, "acceptance.set", count=len(criteria)),
                       {"kind": "acceptance_set"}, f"set:{version}")
            self._refresh_card(task_id)
            self.teams.changed(task["team_id"])
        if again:
            self.start_check(task_id)
        return self.shape(task_id)

    def revised(self, task_id):
        """The owner changed the job's request: old evidence is void, the criteria stay."""
        self.ensure(task_id)

    def _revise(self, row, task):
        row.update(status="pending", rounds_used=0, revision=None, confirmed_by="",
                   confirmed_at=None, confirmed_hashes={}, result_msg_id=None, output_manifest=[],
                   output_manifest_hash="", source_snapshot_hash="",
                   job_revision=task["revision"])
        self.store.save(row)
        self.ports.mark_ready(task["id"], task["revision"], row["contract_version"])
        self._refresh_card(task["id"])

    def set_policy(self, team_id, patch):
        policy, changed = self.quality.save_policy(team_id, patch)
        self.ports.set_team_required(team_id, policy["enabled"])
        self._cover_waiting(team_id, policy)
        if changed:
            self.teams.changed(team_id)
        return policy

    def _cover_waiting(self, team_id, policy):
        if policy.get("enabled"):
            for task_id in safe(self.ports.waiting_tasks, team_id, default=[]):
                safe(self.ensure, task_id)

    def sweep(self):
        """Mend what a crash left: at start-up, and before jobs are handed out."""
        for task_id in self.store.pending_tasks():
            safe(self.settle, task_id)
        for team_id, policy in self.store.policies().items():
            if self.teams.store.get(team_id):
                enabled = bool(policy.get("enabled"))
                if bool(safe(self.ports.team_required, team_id, default=False)) != enabled:
                    safe(self.ports.set_team_required, team_id, enabled)
                self._cover_waiting(team_id, policy)
        for task_id in safe(self.ports.checking_tasks, default=[]):
            with self._guard:
                running = task_id in self._running
            if not running:
                self.start_check(task_id)

    # ---- checking

    def job_finished(self, task_id, message_id):
        """The team's last step is done and `message_id` is its result.

        "done": no criteria, the caller closes the job. "checking": acceptance has it now.
        "lost": its criteria are lost, the job was stopped.
        """
        if not self.ensure(task_id):
            return "lost"
        with self.ports.accept_lock:
            row, task = self.store.get(task_id), self.ports.task(task_id)
            if not row:
                return "done"
            row.update(status="checking", result_msg_id=message_id, revision=task["revision"])
            self.store.save(row)
            self.ports.block_task(task_id, CHECKING, say(self.ports.pick, "acceptance.busy"),
                                  task["revision"], f"check:{message_id}")
        self.start_check(task_id)
        return "checking"

    def start_check(self, task_id):
        self.ports.spawn(lambda: self.run_check(task_id))

    def run_check(self, task_id):
        """Check a job now, in this thread. A second call during a check runs one more."""
        with self._guard:
            if task_id in self._running:
                self._again.add(task_id)
                return
            self._running.add(task_id)
        while True:
            try:
                self._check_once(task_id)
            except BaseException:
                with self._guard:
                    self._running.discard(task_id)
                    self._again.discard(task_id)
                raise
            with self._guard:
                if task_id not in self._again:
                    self._running.discard(task_id)
                    return
                self._again.discard(task_id)

    def _being_checked(self, task_id):
        """(task, contract) while the job waits for a verdict, else (None, None)."""
        task = self.ports.task(task_id)
        if not task or (task["status"], task["block_kind"]) != (BLOCKED, CHECKING):
            return None, None
        row = self._row(task_id)
        if not row:
            self._report_lost(task)
            return None, None
        return task, row

    def _check_once(self, task_id):
        self.settle(task_id)
        with self.ports.accept_lock:
            task, row = self._being_checked(task_id)
            if not task:
                return
            if row["revision"] == task["revision"] and row["status"] in ("fixing", "review",
                                                                         "failed"):
                self._deliver(task, row)  # died after the verdict was stored
                return
            if row["status"] != "checking" or row["revision"] != task["revision"]:
                row.update(status="checking", revision=task["revision"])
                row = self.store.save(row)
            asked = self._question(task, row)
        try:
            message = self._message(row["result_msg_id"])
            found = verify(self._root(row["team_id"]), row, row["result_msg_id"], message,
                           task["created_at"], self.quality.enabled(row["team_id"]),
                           self.ports.run_command, self.ports.pick)
        except Exception:
            log.exception("acceptance check failed")
            message, found = None, {"manifest": [], "sources": [], "rows": [
                {"idx": n, "kind": item["kind"], "verdict": "unknown",
                 "evidence": {"detail": say(self.ports.pick, "check.broken")}}
                for n, item in enumerate(row["criteria"])]}
        with self.ports.accept_lock:
            task, row = self._being_checked(task_id)
            if task and self._question(task, row) == asked:
                self._record(task, row, found, message)

    @staticmethod
    def _question(task, row):
        """What a check was asked; an answer to anything else is thrown away."""
        return (task["revision"], row["status"], row["contract_version"], row["contract_hash"],
                row["result_msg_id"])

    def _record(self, task, row, found, message):
        checks = self.store.checks(task["id"])
        number = (checks[-1]["round"] if checks else 0) + 1
        row.update(output_manifest=found["manifest"],
                   output_manifest_hash=digest(found["manifest"]) if found["manifest"] else "",
                   source_snapshot_hash=digest(found["sources"]) if found["sources"] else "")
        verdicts = {item["verdict"] for item in found["rows"]}
        needs_owner = any(item["kind"] == "owner_confirm" for item in row["criteria"])
        step = outcome = None
        if "fail" in verdicts:
            if row["rounds_used"] < row["fix_rounds"]:
                step = safe(self.ports.result_step, task["id"], row["result_msg_id"])
            row["status"] = "fixing" if step else "failed"
            row["rounds_used"] += 1 if step else 0
        elif "unknown" in verdicts or needs_owner:
            row["status"] = "review"
        else:
            body = self._body(task, row, number, "objective_pass", "host", found["manifest"],
                              (message or {}).get("content"))
            body["lines"] = self._lines(row, found["rows"])
            with self.store.write():
                self.store.save(row)
                self.store.add_checks(row, number, found["rows"])
                intent = self.store.add_intent(
                    task["id"], f"auto:{row['contract_version']}:{number}", digest(body), body)
            self._drive(intent, found["manifest"])
            return
        with self.store.write() as con:
            self.store.save(row)
            self.store.add_checks(row, number, found["rows"])
            if step:
                outcome = self._add_fix(con, task, row, number, step, found["rows"], message)
        self._deliver(task, self.store.get(task["id"]), outcome)

    def _add_fix(self, con, task, row, number, step, rows, message):
        failed = self._lines(row, [item for item in rows if item["verdict"] == "fail"])
        repair = self._repair(task, step, say(self.ports.pick, "acceptance.fix_brief",
                                              lines=failed), message)
        return self.ports.add_repair_step(con, task["id"], step["step_id"],
                                          f"fix_{task['id']}_{number}", repair)

    def _repair(self, task, step, order, message):
        text = str((message or {}).get("content") or "")
        brief = (str(step.get("brief") or "").split(MARK)[0] + MARK + order + "\n\n"
                 + say(self.ports.pick, "acceptance.last_result") + "\n" + text)
        return {"kind": step.get("kind"), "agent": step.get("agent"), "rev": task["revision"],
                "brief": brief, "inputs": step.get("inputs"), "parent": step.get("parent")}

    def _deliver(self, task, row, outcome=None):
        """Tell everyone the verdict of the last round. Safe to repeat after a crash.

        The job changes last: as long as it has not, `sweep` comes back here."""
        rows = last_round(row, self.store.checks(task["id"]))
        number, pick = rows[-1]["round"], self.ports.pick
        task_id, revision = task["id"], task["revision"]
        key = f"round:{row['contract_version']}:{number}"
        values = {"title": task.get("title") or task_id, "lines": self._lines(row, rows),
                  "round": row["rounds_used"], "rounds": row["fix_rounds"]}
        if row["status"] == "fixing":
            if outcome is None:
                message = self._message(row["result_msg_id"])
                step = self.ports.result_step(task_id, row["result_msg_id"])
                with self.store.write() as con:
                    outcome = (self._add_fix(con, task, row, number, step, rows, message)
                               if step else "exists")
            self._post(task, say(pick, "acceptance.fixing", **values),
                       {"kind": "acceptance_result", "verdict": "fail", "round": number}, key)
            if outcome == "cap":
                self.ports.block_task(task_id, "cap_reached", say(pick, "acceptance.cap"),
                                      revision, key)
            else:
                self.ports.requeue_task(task_id, revision, key)
        elif row["status"] == "review":
            row["message_id"] = self._post(
                task, say(pick, "acceptance.review", **values),
                {"kind": "acceptance_review", "acceptance": self.shape(task_id)}, key)
            self.store.save(row)
            self._refresh_card(task_id)
            team = self.teams.store.get(row["team_id"]) or {"name": ""}
            self.teams.notify_owner(row["team_id"], say(
                pick, "acceptance.review_letter", team=team["name"], title=values["title"]), True,
                                    self._ref(task_id, row["contract_version"], number))
            self.ports.block_task(task_id, REVIEW, say(pick, "acceptance.wait"), revision, key)
        else:
            self._post(task, say(pick, "acceptance.failed", **values),
                       {"kind": "acceptance_result", "verdict": "fail", "round": number}, key)
            self.teams.notify_owner(row["team_id"], say(
                pick, "acceptance.failed_letter", title=values["title"]),
                                    False, self._ref(task_id, row["contract_version"], number))
            self._signal(row["team_id"], task_id, revision, "objective_fail")
            self.ports.block_task(task_id, FAILED, say(pick, "acceptance.failed_short"),
                                  revision, key)
        self.teams.changed(row["team_id"])

    @staticmethod
    def _ref(task_id, version, number):
        return f"acceptance:{task_id}:{version}:{number}"

    def _signal(self, team_id, task_id, revision, kind):
        safe(self.ports.signal, team_id, task_id, kind, kind != "objective_fail",
             f"acceptance:{task_id}:{revision}:{kind}")

    def _lines(self, row, rows):
        pick, lines = self.ports.pick, []
        for item in rows:
            criterion = row["criteria"][item["idx"]] if item["idx"] < len(row["criteria"]) else {}
            evidence = item["evidence"]
            name = (criterion.get("label") or criterion.get("command") or evidence.get("path")
                    or criterion.get("path") or say(pick, "acceptance.the_message"))
            detail = f": {evidence['detail']}" if evidence.get("detail") else ""
            lines.append(f"- {name} ({say(pick, 'verdict.' + item['verdict'])}){detail}")
        return "\n".join(lines)

    def _post(self, task, text, meta, key):
        team = self.teams.store.get(task["team_id"])
        return self.ports.post_system(
            team["session_id"], text, meta, f"acceptance:{task['id']}:{key}",
            task["id"]) if team else None

    def _refresh_card(self, task_id):
        """Show the present state on the card; its buttons follow from that."""
        row = self.store.get(task_id)
        if row and row["message_id"]:
            safe(self.ports.edit_meta, row["message_id"],
                 {"acceptance": self.shape(task_id, stale=[])})

    # ---- deciding

    def decide(self, task_id, sent, by="owner"):
        """The owner's Accept or Reject. Returns the answer, or raises DecisionError."""
        decision, note = sent.get("decision"), str(sent.get("note") or "").strip()
        key = str(sent.get("decision_key") or "").strip()
        card = {name: sent.get(name) for name in CARD}
        if decision not in ("accept", "reject"):
            raise DecisionError("bad_decision")
        stamp = digest([decision, note, [str(value) for value in card.values()]])
        self.settle(task_id)
        old = self._replay(task_id, key, stamp)
        if old:
            return old
        with self.ports.accept_lock:
            task, row = self._judge(task_id, decision, note, key, card)
        fresh = sources = message = None
        if decision == "accept":  # read the products before taking the lock again
            root = self._root(row["team_id"])
            message = self._message(row["result_msg_id"])
            fresh = manifest_of(root, row, row["result_msg_id"], message)
            sources = sources_of(root, row)
        seen = (row["contract_version"], row["result_msg_id"], row["output_manifest_hash"])
        with self.ports.accept_lock:
            old = self._replay(task_id, key, stamp)
            if old:
                return old
            task, row = self._judge(task_id, decision, note, key, card)
            if seen != (row["contract_version"], row["result_msg_id"],
                        row["output_manifest_hash"]):
                raise DecisionError("stale_card")
            checks = self.store.checks(task_id)
            rows = last_round(row, checks)
            number = checks[-1]["round"] if checks else 0
            if decision == "accept":
                known = [entry_of(item["evidence"]) for item in rows
                         if item["kind"] == "source_snapshot" and item["evidence"].get("path")]
                if (message is None or changed_names(baseline(row, rows), fresh)
                        or changed_names(known, sources)):
                    raise DecisionError("product_changed")
                body = self._body(task, row, number, decision, by, fresh, message["content"])
            else:
                body = self._reject_body(task, row, number, note, by)
            body["note"] = note
            # Pages too old to send a key get one of our own.
            intent = self.store.add_intent(task_id, key or f"card:{number}:{stamp[:32]}", stamp,
                                           body)
            return self._answer(self._drive(intent, fresh))

    def _replay(self, task_id, key, stamp):
        old = self.store.decision(task_id, key)
        if not old:
            return None
        if old["payload_hash"] != stamp:
            raise DecisionError("decision_key_conflict")
        return self._answer(old["result"])

    @staticmethod
    def _answer(answer):
        if not answer.get("ok"):
            raise DecisionError(answer["error"])
        return answer

    def _judge(self, task_id, decision, note, key, card):
        """Whether this decision fits what is waiting now."""
        task = self.ports.task(task_id)
        row = self._row(task_id) if task else None
        if not row:
            raise DecisionError("not_found")
        strict = row["origin"] in ("template", "fallback") or self.quality.enabled(row["team_id"])
        if strict and (not key or any(value is None for value in card.values())):
            raise DecisionError("snapshot_required")
        if task["status"] != BLOCKED or task["block_kind"] not in (REVIEW, FAILED):
            raise DecisionError("not_waiting")
        checks = self.store.checks(task_id)
        now = {"revision": task["revision"], "round": checks[-1]["round"] if checks else 0,
               "contract_version": row["contract_version"],
               "output_manifest_hash": row["output_manifest_hash"]}
        if row["revision"] not in (None, task["revision"]) or any(
                value is not None and str(value) != str(now[name])
                for name, value in card.items()):
            raise DecisionError("stale_card")
        if decision == "reject" and not note:
            raise DecisionError("note_required")
        if decision == "accept" and any(item["verdict"] == "fail"
                                        for item in last_round(row, checks)):
            raise DecisionError("objective_failed")
        return task, row

    def _body(self, task, row, number, decision, by, manifest, content):
        return {"team_id": row["team_id"], "decision": decision, "note": "", "by": by,
                "at": self.ports.now(), "revision": task["revision"], "round": number,
                "contract_version": row["contract_version"], "output_manifest": manifest,
                "output_manifest_hash": digest(manifest) if manifest else "",
                "result_msg_id": row["result_msg_id"], "result_content": content or "",
                "confirmed_hashes": {entry["path"]: entry["sha256"] for entry in manifest
                                     if entry["target"] == "file" and entry["sha256"]}}

    def _reject_body(self, task, row, number, note, by):
        message = self._message(row["result_msg_id"])
        body = self._body(task, row, number, "reject", by, row["output_manifest"],
                          (message or {}).get("content"))
        step = self.ports.result_step(task["id"], row["result_msg_id"])
        if step:
            body.update(old_step_id=step["step_id"], repair_id=f"redo_{task['id']}_{number}",
                        repair=self._repair(task, step, say(
                            self.ports.pick, "acceptance.reject_brief", note=note), message))
        return body

    # ---- carrying a decision through

    def settle(self, task_id):
        """Finish a decision that a crash cut short. Does nothing when there is none."""
        intent = self.store.pending_intent(task_id)
        if not intent:
            return
        body, fresh = intent["body"], None
        if not intent["team_applied"] and body.get("decision") in ("accept", "objective_pass"):
            row = self._row(task_id)
            team = self.teams.store.get(body.get("team_id"))
            if row and team:
                message_id = body.get("result_msg_id")
                fresh = manifest_of(team["brain_id"], row, message_id, self._message(message_id))
        with self.ports.accept_lock:
            again = self.store.pending_intent(task_id)
            if again and again["decision_key"] == intent["decision_key"]:
                self._drive(again, fresh)

    def _drive(self, intent, fresh):
        """Run a decision to its end from wherever it stopped; returns the answer."""
        task_id, body = intent["task_id"], intent["body"]
        try:
            refusal = (self._send_back(intent) if body["decision"] == "reject"
                       else self._close(intent, fresh))
        except (KeyError, TypeError, ValueError, AttributeError):
            log.exception("a stored decision cannot be finished")
            refusal = "stale_card"
        if refusal:
            answer = {"ok": False, "error": refusal}
            self.store.close_intent(intent, answer)
            if self._being_checked(task_id)[0]:
                self.start_check(task_id)  # the product moved: look at it again
            return answer
        self._announce(intent)
        answer = {"ok": True, "acceptance": self.shape(task_id, stale=[])}
        self.store.close_intent(intent, answer)
        self.teams.changed(body["team_id"])
        return answer

    def _obstacle(self, intent, waiting):
        """Why a decision that has not touched the job yet no longer fits it, or None."""
        body, task_id = intent["body"], intent["task_id"]
        task, row = self.ports.task(task_id), self._row(task_id)
        if not task or not row:
            return "not_found"
        if (body["revision"], body["contract_version"]) != (task["revision"],
                                                            row["contract_version"]):
            return "stale_card"
        if task["status"] != BLOCKED or task["block_kind"] not in waiting:
            return "not_waiting"
        return None

    def _close(self, intent, fresh):
        """Accepted, or passed by the machine: the job closes first, then our row."""
        body, task_id, key = intent["body"], intent["task_id"], intent["decision_key"]
        if intent["team_applied"]:
            return None
        accepted = {"accept": True, "objective_pass": False}[body["decision"]]
        manifest = body.get("output_manifest") or by_hashes(body.get("confirmed_hashes") or {})
        if not self.ports.decision_applied(task_id, key):
            obstacle = self._obstacle(intent, (REVIEW, FAILED) if accepted else (CHECKING,))
            if obstacle:
                return obstacle
            if changed_names(manifest, fresh or []):
                return "product_changed"
            if not self.ports.finish_task(task_id, body.get("result_content") or "",
                                          body["revision"], key):
                return "not_waiting"
        row = self._row(task_id)
        row.update(status="accepted" if accepted else "passed", revision=body["revision"],
                   confirmed_by=body.get("by") or "owner", confirmed_at=body.get("at"),
                   confirmed_hashes=body.get("confirmed_hashes") or {}, output_manifest=manifest,
                   output_manifest_hash=body.get("output_manifest_hash") or digest(manifest))
        with self.store.write():
            self.store.save(row)
            self.store.mark_intent(intent, team_applied=1)
        return None

    def _send_back(self, intent):
        """Rejected: the new step first, or the job would be claimed with nothing to do."""
        body, task_id, key = intent["body"], intent["task_id"], intent["decision_key"]
        applied = self.ports.decision_applied(task_id, key)
        if not intent["team_applied"]:
            obstacle = None if applied else self._obstacle(intent, (REVIEW, FAILED))
            if obstacle:
                return obstacle
            row = self._row(task_id)
            with self.store.write() as con:
                if body.get("repair"):
                    outcome = self.ports.add_repair_step(con, task_id, body["old_step_id"],
                                                         body["repair_id"], body["repair"])
                    body["cap_blocked"] = outcome == "cap"
                row["status"] = "fixing"
                self.store.save(row)
                self.store.mark_intent(intent, team_applied=1, body=body)
        if not applied:
            if body.get("cap_blocked"):
                self.ports.block_task(task_id, "cap_reached",
                                      say(self.ports.pick, "acceptance.cap"),
                                      body["revision"], key)
            else:
                self.ports.requeue_task(task_id, body["revision"], key)
        return None

    def _announce(self, intent):
        """The chat line, the card, the signal; every one of them at most once."""
        body, task_id, pick = intent["body"], intent["task_id"], self.ports.pick
        decision, team_id = body["decision"], body["team_id"]
        if decision == "objective_pass":
            text = say(pick, "acceptance.passed", lines=body.get("lines") or "")
            meta = {"kind": "acceptance_result", "verdict": "pass", "round": body.get("round")}
        else:
            text = say(pick, "acceptance." + decision)
            text += "\n" + body["note"] if body.get("note") else ""
            meta = {"kind": "acceptance_decided", "decision": decision}
        self._post({"id": task_id, "team_id": team_id}, text, meta,
                   "decided:" + intent["decision_key"])
        self._refresh_card(task_id)
        self.teams.settle_notices(self._ref(task_id, body.get("contract_version"),
                                            body.get("round")))
        if decision == "reject":
            return
        if body.get("result_msg_id") is not None:
            safe(self.ports.edit_meta, body["result_msg_id"], {"job_result": True})
        if not intent["signal_claimed"]:
            self._signal(team_id, task_id, body["revision"], decision)
            self.store.mark_intent(intent, signal_claimed=1)
        safe(self.ports.task_closed, task_id)
