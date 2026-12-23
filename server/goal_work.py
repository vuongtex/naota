"""The books of one piece of work: lease, action rows, counted calls, output files, crash recovery.

Functions with `conn` first take part in the caller's write and never commit.
"""
import os
import tempfile

import goal_check
from goal_store import insert, new_id, one, rows
from goal_text import dumps, loads, sha

LEASE = 900


class NotOpened(Exception):
    """The action was not opened and nothing was written. `code` says why."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Work:
    def __init__(self, ports, store):
        self.p, self.store = ports, store

    # ------------------------------------------------------------ lease

    def take(self, goal_id, holder, seconds=LEASE):
        """Hold the goal for one wake. False while someone else holds it."""
        now = self.p.now()
        with self.p.open_write() as conn:
            return bool(conn.execute(
                "UPDATE goals SET lease_owner = ?, lease_until = ? WHERE id = ? AND (lease_owner IS NULL "
                "OR lease_owner = ? OR lease_until IS NULL OR lease_until <= ?)",
                (holder, now + seconds, goal_id, holder, now)).rowcount)

    def extend(self, goal_id, seconds=LEASE):
        """A long trial keeps the goal that this process already holds."""
        with self.p.open_write() as conn:
            return bool(conn.execute(
                "UPDATE goals SET lease_until = ? WHERE id = ? AND lease_owner LIKE ?",
                (self.p.now() + seconds, goal_id, self.p.process_mark + ":%")).rowcount)

    def drop(self, goal_id, holder):
        with self.p.open_write() as conn:
            conn.execute("UPDATE goals SET lease_owner = NULL, lease_until = NULL WHERE id = ? "
                         "AND lease_owner = ?", (goal_id, holder))

    # ------------------------------------------------------------ actions of any kind

    def open_action(self, conn, goal, kind, intent, seconds=LEASE):
        """Add a running action and return its id. The caller has checked that it may."""
        now, action_id = self.p.now(), new_id("act")
        seq = one(conn, "SELECT COALESCE(MAX(seq), 0) + 1 AS n FROM actions WHERE goal_id = ? AND "
                        "revision = ? AND kind = ?", (goal["id"], goal["revision"], kind))["n"]
        insert(conn, "actions", id=action_id, goal_id=goal["id"], revision=goal["revision"], kind=kind,
               seq=seq, status="running", lease_until=now + seconds, intent_json=dumps(intent),
               created_at=now, updated_at=now)
        return action_id

    def close_action(self, conn, action_id, status, receipt, intent=None):
        """Close a running action. False when it is closed already: a late result changes nothing."""
        row = self.running(conn, action_id)
        if not row:
            return False
        body = {"action_id": action_id, "goal_id": row["goal_id"], "revision": row["revision"],
                "status": status, "started_at": row["created_at"], "finished_at": self.p.now()}
        body.update(receipt)
        conn.execute("UPDATE actions SET status = ?, lease_until = NULL, receipt_json = ?, "
                     "intent_json = ?, updated_at = ? WHERE id = ?",
                     (status, dumps(body), dumps(dict(row["intent"], **(intent or {}))), self.p.now(),
                      action_id))
        return True

    def running(self, conn, action_id):
        row = one(conn, "SELECT * FROM actions WHERE id = ? AND status = 'running'", (action_id,))
        return row and dict(row, intent=loads(row["intent_json"]))

    def count_call(self, conn, goal):
        """Take one call from the goal and the machine, or say what is missing."""
        row = one(conn, "SELECT budget_calls - calls_used AS left_over FROM goals WHERE id = ?",
                  (goal["id"],))
        if row["left_over"] <= 0 or not self.p.calls_left(conn, 1):
            raise NotOpened("budget")
        conn.execute("UPDATE goals SET calls_used = calls_used + 1 WHERE id = ?", (goal["id"],))

    # ------------------------------------------------------------ one turn of work

    def open(self, goal, version, reasons, method_ref):
        """Reserve one call and open a work action, or raise NotOpened having written nothing."""
        with self.p.open_write() as conn:
            now = self.store.load(conn, goal["id"])
            if not now or now["status"] != "active" or now["revision"] != goal["revision"]:
                raise NotOpened("revised")
            if now["paused"]:
                raise NotOpened("paused")
            code = self.p.switch.check(conn, goal["brain_id"], goal["agent_key"], version, goal["id"])
            if code:
                raise NotOpened(code)
            hold = self.p.method.held_call(conn, now)
            intent = {"agent_key": goal["agent_key"], "agent_config_version": version,
                      "wake_reasons": [reason["code"] for reason in reasons], "engine_mark": 1,
                      "method": method_ref}
            if hold:
                intent["hold_id"] = hold
            else:
                self.count_call(conn, goal)
            action_id = self.open_action(conn, goal, "work", intent)
            if hold and not self.p.method.use_held(conn, now, hold, action_id):
                raise NotOpened("budget")
            code = self.p.scope.attach(conn, now, action_id) if goal["path"] else ""
            if code:
                raise NotOpened(code)
            self.p.pulse.open_attempt(conn, now, action_id, [reason["id"] for reason in reasons],
                                      self.p.now() + LEASE)
            return action_id

    def calling(self, goal, action_id, holder):
        """The durable "about to call" mark. False when the action was closed meanwhile."""
        with self.p.open_write() as conn:
            row = self.running(conn, action_id)
            if not row:
                return False
            now = self.p.now()
            conn.execute("UPDATE actions SET intent_json = ?, lease_until = ?, updated_at = ? WHERE id = ?",
                         (dumps(dict(row["intent"], engine_at=now)), now + LEASE, now, action_id))
            conn.execute("UPDATE goals SET lease_until = ? WHERE id = ? AND lease_owner = ?",
                         (now + LEASE, goal["id"], holder))
            self.store.set_state(conn, goal, "running")
            return True

    def give_back(self, conn, goal, action_id, why):
        """The model was never reached: the call and the reasons return. Twice returns it once."""
        row = self.running(conn, action_id)
        if not row or not self.close_action(conn, action_id, "cancelled",
                                            {"error_code": "not_run", "not_run_reason": why},
                                            {"refunded": True}):
            return False
        if row["intent"].get("hold_id"):
            self.p.method.return_held(conn, goal, row["intent"]["hold_id"])
        else:
            conn.execute("UPDATE goals SET calls_used = MAX(calls_used - 1, 0) WHERE id = ?",
                         (row["goal_id"],))
        self.p.pulse.release_attempt(conn, goal, action_id)
        return True

    def finish(self, conn, goal, action_id, status, receipt):
        """Close a turn whose model was called: the call stays counted whatever came out."""
        row = self.running(conn, action_id)
        if not row or not self.close_action(conn, action_id, status, receipt):
            return False
        if row["intent"].get("hold_id"):
            self.p.method.spend_held(conn, goal, row["intent"]["hold_id"])
        return True

    def submitted(self, action_id):
        """The output reached the publisher; without this it is handed over at the next look."""
        with self.p.open_write() as conn:
            row = one(conn, "SELECT receipt_json FROM actions WHERE id = ?", (action_id,))
            receipt = loads(row["receipt_json"])
            receipt.pop("to_submit", None)
            conn.execute("UPDATE actions SET receipt_json = ? WHERE id = ?", (dumps(receipt), action_id))

    # ------------------------------------------------------------ output files

    @staticmethod
    def workspace(goal, brain_root):
        """Make sure the folder for outputs exists. False when it cannot be used."""
        root = goal["output_root"]
        inside = os.path.normcase(root).startswith(os.path.normcase(brain_root))
        if inside and not os.path.isdir(brain_root):
            return False                    # never bring a deleted brain back as an empty folder
        try:
            os.makedirs(root, exist_ok=True)
        except OSError:
            return False
        return os.access(root, os.W_OK)

    @staticmethod
    def save(goal, action_id, text):
        """Write the output whole or not at all; one file per action. Returns its sha256."""
        target = goal_check.output_path(goal, action_id)
        data = (text.rstrip("\n") + "\n").encode("utf-8")
        handle, draft = tempfile.mkstemp(prefix=".", suffix=".tmp", dir=goal["output_root"])
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            if os.path.exists(target):
                raise FileExistsError(target)
            os.replace(draft, target)
        except BaseException:
            try:
                os.unlink(draft)
            except OSError:
                pass
            raise
        return sha(data)

    # ------------------------------------------------------------ after a crash

    def recover(self, goal):
        """Match every action a dead process left running with what is really there. Called while
        holding the goal, so its former worker is gone. Returns [(action_id, outcome)]."""
        with self.p.open_read() as conn:
            left = rows(conn, "SELECT * FROM actions WHERE goal_id = ? AND status = 'running' "
                              "ORDER BY created_at", (goal["id"],))
        done = []
        for row in left:
            row["intent"] = loads(row["intent_json"])
            other = {"publish": self.p.scope, "trial": self.p.method, "review": self.p.legacy}
            if row["kind"] in other:
                other[row["kind"]].recover(goal, row)
            elif row["kind"] == "work":
                done.append((row["id"], self._recover_work(goal, row)))
        return done

    def _recover_work(self, goal, row):
        try:
            with open(goal_check.output_path(goal, row["id"]), "rb") as handle:
                data = handle.read()
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            data = None
        if data:
            receipt = {"reconciled": True, "to_submit": bool(goal["path"]), "output_ref": row["id"] + ".md", "output_sha256": sha(data),
                       "output_chars": len(text.rstrip("\n")), "evidence_ids": []}
            try:
                receipt["evidence_ids"] = [self.p.evidence.put(goal["id"], row["id"], text, {})]
            except Exception:
                pass                        # judging will say "unknown" until it can be kept
        with self.p.open_write() as conn:
            if data:
                self.finish(conn, goal, row["id"], "succeeded", receipt)
                for evidence_id in receipt["evidence_ids"]:
                    self.store.link_evidence(conn, goal, row["revision"], evidence_id, "action_output",
                                             receipt["output_sha256"], row["id"])
                return "succeeded"
            if row["intent"].get("engine_mark") == 1 and not row["intent"].get("engine_at"):
                self.give_back(conn, goal, row["id"], "stopped before the model was called")
                return "returned"
            self.finish(conn, goal, row["id"], "failed",
                        {"reconciled": True, "error_code": "interrupted",
                         "error_detail": "the app stopped while the model may have been running"})
            return "interrupted"
