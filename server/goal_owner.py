"""What the owner does on a goal card: two kinds of answers, and the commands."""
import asyncio

import goal_check
import goal_engine
import goal_frame
import goal_prompt
from goal_check import HUMAN, Files
from goal_frame import FrameError
from goal_intake import Refused
from goal_step import MACHINE_BLOCKS
from goal_store import one
from goal_text import clip, one_line

OWNER = "owner:owner"
FIT = ("goal_fit_confirmed", "goal_fit_rejected")
OUTCOME = ("outcome_accepted", "outcome_rejected")
COMMENT, DETAIL = 500, 200
SCOPE_COMMANDS = ("approve_scope", "deny_scope", "revoke_grant")


def whole(value):
    """An int from JSON or from a form field, else None."""
    if type(value) is int:
        return value
    if isinstance(value, str) and value.strip().isdecimal():
        return int(value)
    return None


def plain(value):
    return value.strip() if isinstance(value, str) else ""


class Owner:
    def __init__(self, ports, store, intake, step, cards):
        self.p, self.store, self.intake = ports, store, intake
        self.step, self.cards = step, cards

    # ------------------------------------------------------------ shared checks

    def _load(self, brain_id, goal_id, by):
        if by != OWNER:
            raise Refused("not_owner", self.p.pick("Chỉ chủ mới bấm được phần này.",
                                                   "Only the owner can do this."),
                          http=403, reason="not_owner")
        goal = self.store.get(goal_id, brain_id)
        if not goal:
            raise Refused("not_found", self.p.pick("Không tìm thấy mục tiêu này.",
                                                   "This goal was not found."), http=404)
        return goal

    def _bad(self, vi, en):
        return Refused("bad_request", self.p.pick(vi, en), http=400)

    def _stale(self, brain_id, goal_id, vi="Mục tiêu đã đổi, bạn xem lại thẻ mới nhé.",
               en="The goal has changed, please look at the new card."):
        return Refused("stale", self.p.pick(vi, en), http=409, goal=self.cards.get(brain_id, goal_id))

    # ------------------------------------------------------------ feedback

    def feedback(self, brain_id, goal_id, body, by):
        goal = self._load(brain_id, goal_id, by)
        kind, comment = body.get("kind"), clip(plain(body.get("comment")), COMMENT)
        code = "unassigned"
        if goal["agent_key"]:
            code = self.p.switch.gate(brain_id, goal["agent_key"])[0]
        if code:
            raise Refused(code, self.p.pick(
                "Trợ lý này đang tắt Auto nên chưa nhận góp ý. Bạn bật Auto rồi gửi lại nhé.",
                "Auto is off for this assistant, so it cannot take feedback. Turn it on and send again."),
                http=403, reason=code)
        if kind not in FIT + OUTCOME:
            raise self._bad("Loại góp ý không đúng.", "Unknown kind of feedback.")
        expected = whole(body.get("expected_revision"))
        if expected is None:
            raise self._bad("Thiếu số bản của thẻ.", "The card's revision is missing.")
        key = "fb:" + plain(body.get("idempotency_key")) if plain(body.get("idempotency_key")) else None
        payload = {"comment": comment}
        if kind in OUTCOME:
            payload.update(criterion_id=plain(body.get("criterion_id")),
                           artifact_ref=plain(body.get("artifact_ref")),
                           verdict="met" if kind == OUTCOME[0] else "not_met")
        with self.p.open_read() as conn:
            made = goal_check.product(self.p, conn, goal, Files(self.p.brain_root(brain_id)))
        stale = None
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal_id, brain_id)
            old = key and one(conn, "SELECT id FROM goal_events WHERE goal_id = ? AND "
                                               "idempotency_key = ?", (goal_id, key))
            if old:
                event_id, again = old["id"], True
            elif goal["status"] != "active":
                raise self._bad("Mục tiêu này đã đóng.", "This goal is closed.")
            elif goal["revision"] != expected:
                stale = True
            else:
                if kind in OUTCOME:
                    self._check_outcome(goal, payload, made["sha"])
                    stale = payload["artifact_ref"] != made["sha"]
                if not stale:
                    event_id, again = self.store.add_event(
                        conn, goal_id, "feedback." + kind, payload, by, goal["revision"], "owner", key)
                    self._after_feedback(conn, goal, kind, event_id)
        if stale:
            raise self._stale(brain_id, goal_id)
        return {"ok": True, "event_id": event_id, "duplicate": again,
                "goal": self.cards.get(brain_id, goal_id)}

    def _check_outcome(self, goal, payload, current):
        criterion = [c for c in goal["frame"]["criteria"] if c["id"] == payload["criterion_id"]]
        if not criterion or criterion[0]["evaluator"] != HUMAN:
            raise self._bad("Tiêu chí này không phải loại do bạn xác nhận.",
                            "This criterion is not one that you confirm.")
        if not current:
            raise self._bad("Chưa có sản phẩm nào để xác nhận.", "There is nothing to confirm yet.")
        if not payload["artifact_ref"]:
            raise self._bad("Thiếu dấu của bản bạn đang xem.", "The version you are looking at is missing.")

    def _after_feedback(self, conn, goal, kind, event_id):
        if kind == "goal_fit_rejected":
            if goal["block_reason"] != "guard":
                self.step.state(conn, goal, "waiting", "fit_rejected")
            self.p.pulse.recompute(conn, goal["id"])
            return
        if goal["block_reason"] == "fit_rejected":
            self.step.state(conn, goal, "ready")
        self.p.pulse.add_reason(conn, goal["id"], goal["brain_id"], "feedback", "fb:%d" % event_id,
                                self.p.now(), goal["revision"])

    # ------------------------------------------------------------ commands

    async def command(self, brain_id, goal_id, body, by):
        goal = await asyncio.to_thread(self._load, brain_id, goal_id, by)
        name = body.get("command")
        if name == "resume" and goal["status"] == "active" \
                and goal["run_state"] == "blocked" and goal["block_reason"] in MACHINE_BLOCKS:
            answer = await self._retry_engine(goal, body, by)
        else:
            simple = {"pause": self._pause, "resume": self._resume, "cancel": self._cancel,
                      "drop_directive": self._drop}
            if name in simple:
                answer = await asyncio.to_thread(simple[name], goal, body, by)
            elif name in SCOPE_COMMANDS:
                answer = await asyncio.to_thread(self.p.scope.command, goal, name, body, by)
            elif name == "revert_method":
                answer = await asyncio.to_thread(self.p.method.revert, goal, by)
            elif name == "team_detach":
                answer = await asyncio.to_thread(self.p.legacy.detach, goal, by)
            else:
                raise self._bad("Lệnh không đúng.", "Unknown command.")
        card = await asyncio.to_thread(self.cards.get, brain_id, goal_id)
        return dict({"ok": True}, **answer, goal=card)

    @staticmethod
    def _key(body):
        """One click, one write, also when the page sends it again. (request_id is something else:
        the write-permission question a scope command answers.)"""
        click = plain(body.get("idempotency_key"))
        return "cmd:" + click if click else None

    def _closed(self, goal):
        text = {
            "succeeded": self.p.pick("Mục tiêu này đã xong.", "This goal is already done."),
            "cancelled": self.p.pick("Mục tiêu này đã bỏ.", "This goal was already dropped."),
        }.get(goal["status"], self.p.pick("Mục tiêu này đã đóng.", "This goal is closed."))
        return {"ok": False, "status": goal["status"], "reason": text}

    def _seen(self, goal, body):
        return {"seen_revision": whole(body.get("expected_revision")) or goal["revision"]}

    def _pause(self, goal, body, by):
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal["id"])
            if goal["status"] != "active":
                return self._closed(goal)
            if not goal["paused"]:
                conn.execute("UPDATE goals SET paused = 1 WHERE id = ?", (goal["id"],))
                goal["paused"] = 1
                self.store.set_state(conn, goal, "paused", "", by)
                self.store.add_event(conn, goal["id"], "paused", self._seen(goal, body), by,
                                     goal["revision"], "owner", self._key(body))
                self.p.pulse.recompute(conn, goal["id"])
        return {"status": "paused"}

    def _cancel(self, goal, body, by):
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal["id"])
            if not self.store.close(conn, goal, "cancelled", by, self._seen(goal, body), self._key(body)):
                return self._closed(goal)
        return {"status": "cancelled", "reason": self.p.pick(
            "Đã bỏ mục tiêu. Những gì đã làm vẫn còn nguyên.",
            "The goal was dropped. What was already made is still there.")}

    def _resume(self, goal, body, by):
        """Go on. Never opens a model call by itself: the goal is looked at once more."""
        pick, files = self.p.pick, Files(self.p.brain_root(goal["brain_id"]))
        guards = goal_check.judge_guards(goal["frame"], files, pick)
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal["id"])
            if goal["status"] != "active":
                return self._closed(goal)
            key, blocked = self._key(body), goal["block_reason"] if goal["run_state"] == "blocked" else ""
            if key and one(conn, "SELECT 1 AS x FROM goal_events WHERE goal_id = ? AND "
                                            "idempotency_key = ?", (goal["id"], key)):
                return {"status": "resumed"}
            by_guard = blocked in ("guard", "guard_unknown")
            bad = [g for g in guards if g["verdict"] == "triggered"
                   or (by_guard and g["verdict"] == "unknown")]
            if bad:
                return {"ok": False, "status": "blocked", "reason": pick(
                    "Chưa làm tiếp được vì điều cần giữ chưa ổn: ",
                    "Cannot go on yet, because something to protect is not right: ") + "; ".join(
                        "%s (%s)" % (g["description"], g["reason"]) for g in bad)}
            if blocked == "budget":
                return {"ok": False, "status": "blocked", "reason": pick(
                    "Mục tiêu này đã dùng hết số lượt AI được phép.",
                    "This goal has used all of its AI calls.")}
            if not goal["paused"] and goal_check.fit(conn, goal) == "rejected":
                return {"ok": False, "status": "waiting", "reason": pick(
                    "Bạn đã nói Naota hiểu chưa đúng. Bạn nhắn thêm trong chat để Naota hiểu lại nhé.",
                    "You said Naota misunderstood. Please explain a little more in the chat.")}
            self._regrant(conn, goal, by)
            kind, payload = "resumed", self._seen(goal, body)
            if by_guard:
                kind, payload = "unblocked", {"reason": blocked}
            if goal["paused"]:
                conn.execute("UPDATE goals SET paused = 0 WHERE id = ?", (goal["id"],))
                goal["paused"], blocked = 0, blocked or "paused"
            if blocked:
                self.store.set_state(conn, goal, "ready", "", by)
            event_id = self.store.add_event(conn, goal["id"], kind, payload, by, goal["revision"],
                                            "owner", key)[0]
            self._wake_up(conn, goal, "resumed", event_id)
        return {"status": "resumed"}

    def _regrant(self, conn, goal, by):
        """Going on after taking the write permission back means giving it again."""
        if goal["path"] and self.p.scope.standing(conn, goal) == "grant_revoked":
            code = self.p.scope.regrant(conn, goal, by)
            if code:
                raise Refused(code, self.p.pick("Chưa cấp lại quyền ghi được.",
                                                "Write permission could not be given back."), http=400)

    def _wake_up(self, conn, goal, code, event_id):
        self.p.pulse.add_reason(conn, goal["id"], goal["brain_id"], code, "ev:%d" % event_id,
                                self.p.now(), goal["revision"])
        self.p.pulse.sync_watch(conn, goal["id"], goal["brain_id"], bool(goal["frame"]["guards"]))

    async def _retry_engine(self, goal, body, by):
        """Is the background model usable now? Built as for real work, but never called."""
        engine, info, code, detail = await goal_engine.prepare(self.p, goal_prompt.RULES, "goal-work")
        if code:
            text = self.p.pick(
                "AI đang chọn cho việc nền chưa chạy được. Bạn vào trang Models chọn AI khác rồi bấm lại.",
                "The AI chosen for background work cannot run. Pick another one on the Models page, "
                "then try again.")
            return {"ok": False, "status": "blocked", "code": "engine_blocked", "reason": text,
                    "error": text, "detail": one_line(detail, DETAIL)}
        return await asyncio.to_thread(self._engine_works, goal, body, by)

    def _engine_works(self, goal, body, by):
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal["id"])
            if goal["status"] != "active":
                return self._closed(goal)
            if goal["block_reason"] in MACHINE_BLOCKS:      # a second click finds it open already
                self._regrant(conn, goal, by)
                event_id = self.store.add_event(conn, goal["id"], "unblocked",
                                                {"reason": goal["block_reason"]}, by, goal["revision"],
                                                "owner", self._key(body))[0]
                self.store.set_state(conn, goal, "ready", "", by)
                self._wake_up(conn, goal, "user_retry", event_id)
        return {"status": "retried"}

    def _drop(self, goal, body, by):
        """The owner takes back one of their own directives: a new revision of the frame."""
        expected = whole(body.get("expected_revision"))
        if expected is None:
            raise self._bad("Thiếu số bản của thẻ.", "The card's revision is missing.")
        if goal["status"] != "active":
            return self._closed(goal)
        field, key = plain(body.get("field")), body.get("key") if isinstance(body.get("key"), str) else ""
        files = Files(self.p.brain_root(goal["brain_id"]))
        guards = goal_check.judge_guards(goal["frame"], files, self.p.pick)
        with self.p.open_write() as conn:
            goal = self.store.load(conn, goal["id"])
            if goal["status"] != "active":
                return self._closed(goal)
            if goal["revision"] == expected:
                try:
                    frame, kept, text = goal_frame.drop(goal["frame"], goal["user_constraints"], field, key)
                except FrameError as error:
                    raise self._drop_error(str(error)) from None
                blocked = goal["block_reason"]
                rejected = goal_check.fit(conn, goal) == "rejected"
                # No switch check here: the owner may do this while Auto is off.
                self.intake.next_revision(
                    conn, goal, frame, kept, goal["intent_id"], by,
                    {"field": field, "key": key, "text": text}, key=self._key(body))
                still = {g["id"] for g in frame["guards"]}
                if blocked in ("guard", "guard_unknown") and not any(
                        g["id"] in still and g["verdict"] != "clear" for g in guards):
                    self.store.add_event(conn, goal["id"], "unblocked", {"reason": blocked}, by,
                                         goal["revision"], "owner")
                    if not goal["paused"]:
                        self.store.set_state(conn, goal, "ready", "", by)
                if rejected:              # still misunderstood until the owner explains in the chat
                    self.store.add_event(conn, goal["id"], "feedback.goal_fit_rejected", {"comment": ""},
                                         by, goal["revision"], "owner")
                    if goal["block_reason"] != "guard":
                        self.step.state(conn, goal, "waiting", "fit_rejected")
                    self.p.pulse.recompute(conn, goal["id"])
                return {"status": "revised", "revision": goal["revision"]}
        raise self._stale(goal["brain_id"], goal["id"])

    def _drop_error(self, code):
        if code == "ambiguous_directive":
            return self._bad("Có hai điều trùng mã nên Naota không dám bỏ. Bạn nhắn trong chat để làm rõ.",
                             "Two entries share this id, so nothing was dropped. Please say in the chat "
                             "which one you mean.")
        if code == "bad_field":
            return self._bad("Không rõ bạn muốn bỏ điều gì.", "It is not clear what to drop.")
        return self._bad("Điều này không còn trong mục tiêu.", "This is no longer part of the goal.")
