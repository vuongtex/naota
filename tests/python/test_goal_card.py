"""the-muc-tieu on the server: the card, the owner's answers and commands, the addresses."""
import asyncio
import json
import os
import sqlite3
import time
import unittest

from _goal_fakes import T0, Case, ask_owner, check
from goal_intake import Refused
from goal_store import insert

try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routes.goals import build_router
except ImportError:
    FastAPI = None

GOOD = "# Report\nRevenue 10"
BOTH = [check(path="out/report.md", must_contain=["Revenue"]), ask_owner()]


class Cards(Case):
    def shown(self, **args):
        """A goal with a product on the disk, waiting for the owner."""
        goal = self.w.make(criteria=BOTH, **args)
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "waiting_human")
        return goal, self.w.card(goal)["artifact_ref"]

    def human(self, goal):
        return self.w.card(goal)["criteria"][1]["verdict"]

    def refused(self, http, fn, *args, **more):
        before = self.w.dump()
        with self.assertRaises(Refused) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.extra["http"], http)
        self.assertEqual(self.w.dump(), before)
        return caught.exception


class Feedback(Cards):
    def test_the_L3_1_the_last_click_wins_and_a_resend_is_not_a_click(self):
        goal, ref = self.shown()
        ids = [self.w.feel(goal, kind, idempotency_key="k%d" % n)["event_id"] for n, kind in enumerate(
            ("goal_fit_confirmed", "goal_fit_rejected", "goal_fit_confirmed"))]
        self.assertEqual(len(set(ids)), 3)
        self.assertEqual(self.w.card(goal)["fit"], "confirmed")
        again = self.w.feel(goal, "goal_fit_rejected", idempotency_key="k1")
        self.assertEqual((again["duplicate"], again["event_id"]), (True, ids[1]))
        self.assertEqual(self.w.card(goal)["fit"], "confirmed")
        for kind, verdict in (("outcome_accepted", "met"), ("outcome_rejected", "not_met"),
                              ("outcome_accepted", "met")):
            self.w.feel(goal, kind, criterion_id="c2", artifact_ref=ref)
            self.assertEqual(self.human(goal), verdict)           # L3-2 at once

    def test_the_s7_what_is_stored(self):
        goal, ref = self.shown()
        self.w.feel(goal, "outcome_rejected", criterion_id="c2", artifact_ref=ref, idempotency_key="a",
                    comment="c" * 501)
        row = self.w.sql('SELECT kind, source, idempotency_key, "by", payload_json FROM goal_events '
                         "ORDER BY id DESC")[0]
        self.assertEqual(row[:4], ("feedback.outcome_rejected", "owner", "fb:a", "owner:owner"))
        payload = json.loads(row[4])
        self.assertEqual((payload["criterion_id"], payload["artifact_ref"], payload["verdict"],
                          len(payload["comment"])), ("c2", ref, "not_met", 500))
        self.assertIn(("feedback", T0), self.w.sql("SELECT code, at FROM t_reasons"))

    def test_the_s2_a_wrong_understanding_stops_the_goal(self):
        goal = self.w.make()
        self.w.feel(goal, "goal_fit_rejected")
        card = self.w.card(goal)
        self.assertEqual((card["run_state"], card["block_reason"], card["fit"]),
                         ("waiting", "fit_rejected", "rejected"))
        self.assertEqual(self.w.sql("SELECT code FROM t_reasons WHERE code = 'feedback'"), [])
        self.assertEqual(len(self.w.called("recompute")), 1)
        answer = self.w.do(goal, "resume")
        self.assertEqual((answer["ok"], answer["status"]), (False, "waiting"))
        self.assertEqual(self.w.wake(goal)["why"], "fit_rejected")

    def test_the_s2_s6_an_old_card_cannot_confirm_a_new_version(self):
        goal, ref = self.shown()
        self.w.put("out/report.md", GOOD + " changed")
        error = self.refused(409, self.w.feel, goal, "outcome_accepted", criterion_id="c2",
                             artifact_ref=ref)
        self.assertNotEqual(error.extra["goal"]["artifact_ref"], ref)
        error = self.refused(409, self.w.feel, goal, "goal_fit_confirmed", 7)
        self.assertEqual(error.extra["goal"]["revision"], 1)

    def test_the_L3_3_nothing_to_approve_yet(self):
        self.w.put("out/report.md", GOOD)
        goal = self.w.make(criteria=BOTH)
        self.assertEqual(self.w.card(goal)["artifact_ref"], "")
        self.refused(400, self.w.feel, goal, "outcome_accepted", criterion_id="c2",
                     artifact_ref=self.w.file_sha("out/report.md"))

    def test_the_s6_bad_requests(self):
        goal, ref = self.shown()
        for kind, more in (("cheer", {}), ("outcome_accepted", {"criterion_id": "c1", "artifact_ref": ref}),
                           ("outcome_accepted", {"criterion_id": "c9", "artifact_ref": ref}),
                           ("outcome_accepted", {"criterion_id": "c2"}),
                           ("goal_fit_confirmed", {"expected_revision": "x"})):
            self.refused(400, self.w.feel, goal, kind, **more)
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        self.assertEqual(self.refused(403, self.w.feel, goal, "goal_fit_confirmed").extra["reason"],
                         "agent_off")

    def test_the_L3_4_only_the_owner(self):
        goal = self.w.make()
        for by in ("agent:ann", "host", "owner:leader:x", "", None):
            self.refused(403, self.w.app.owner.feedback, self.w.brain, goal["id"],
                         {"kind": "goal_fit_confirmed", "expected_revision": 1}, by)
            for command in ("pause", "resume", "cancel", "drop_directive", "approve_scope"):
                self.refused(403, asyncio.run, self.w.app.owner.command(
                    self.w.brain, goal["id"], {"command": command}, by))

    def test_the_L3_5_another_brain(self):
        goal = self.w.make()
        self.assertIsNone(self.w.app.cards.get("other", goal["id"]))
        self.refused(404, self.w.app.owner.feedback, "other", goal["id"],
                     {"kind": "goal_fit_confirmed", "expected_revision": 1}, "owner:owner")


class Commands(Cards):
    def test_the_s3_pause_resume_cancel_ignore_an_old_revision_and_the_switch(self):
        goal = self.w.make()
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        self.assertEqual(self.w.do(goal, "pause", expected_revision=99)["status"], "paused")
        self.assertEqual(self.w.do(goal, "pause")["goal"]["run_state"], "paused")
        self.assertEqual(self.w.do(goal, "resume", idempotency_key="r1")["status"], "resumed")
        self.w.do(goal, "resume", idempotency_key="r1")
        self.assertEqual(self.w.do(goal, "cancel", expected_revision=99)["status"], "cancelled")
        events = self.w.sql("SELECT kind, payload_json FROM goal_events WHERE kind IN ('paused', "
                            "'resumed', 'cancelled')")
        self.assertEqual([e[0] for e in events], ["paused", "resumed", "cancelled"])
        self.assertEqual(json.loads(events[0][1]), {"seen_revision": 99})
        self.assertEqual(self.w.sql("SELECT * FROM t_reasons"), [])
        self.assertEqual(self.w.called("method.close")[-1], [None, "goal_closed"])

    def test_the_L3_11_a_closed_goal(self):
        goal = self.w.make()
        self.w.do(goal, "cancel")
        before, card = self.w.dump(), self.w.card(goal)
        for command in ("pause", "resume", "cancel"):
            answer = self.w.do(goal, command)
            self.assertEqual((answer["ok"], answer["status"], answer["goal"]), (False, "cancelled", card))
            self.assertTrue(answer["reason"])
        self.assertEqual(self.w.dump(), before)

    def test_the_L3_12_resume_while_only_waiting(self):
        goal, _ = self.shown()
        answer = self.w.do(goal, "resume")
        self.assertEqual((answer["ok"], answer["status"], answer["goal"]["block_reason"]),
                         (True, "resumed", "human_confirmation"))
        event_id, = self.w.sql("SELECT MAX(id) FROM goal_events")[0]
        self.assertIn(("resumed", "ev:%d" % event_id), self.w.sql("SELECT code, source FROM t_reasons"))
        self.w.wake(goal)
        self.assertEqual(len(self.w.prompts), 1)
        weak = self.w.make("another report please", criteria=[check(path="b.md", min_chars=9)])
        self.w.answers = [""]
        self.w.wake(weak)
        self.assertEqual(self.w.do(weak, "resume")["status"], "resumed")
        self.assertEqual(self.w.wake(weak)["decision"], "looked")
        self.assertEqual(self.w.card(weak)["block_reason"], "empty_output")

    def test_the_L3_13_probing_the_background_model(self):
        goal = self.w.make()
        self.w.engines.broken = "x" * 300
        self.w.wake(goal)
        answer = self.w.do(goal, "resume")
        self.assertEqual((answer["ok"], answer["code"], len(answer["detail"])), (False, "engine_blocked", 200))
        self.assertIn("Models page", answer["error"])
        self.assertEqual(self.w.sql("SELECT * FROM t_plan"), [])
        self.w.engines.broken, self.w.available = None, False
        self.assertFalse(self.w.do(goal, "resume")["ok"])
        self.w.available = True
        self.w.sql("UPDATE goals SET block_reason = 'engine_build'")      # an older name for the same
        self.assertEqual(self.w.do(goal, "resume")["status"], "retried")
        self.assertEqual(self.w.prompts, [])
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")

    def test_the_s3_resume_that_cannot_open(self):
        full = self.w.put("hd.md", "x")
        goal = self.w.make(guards=[check("contract stays", path="hd.md")])
        os.unlink(full)
        self.w.wake(goal)
        answer = self.w.do(goal, "resume")
        self.assertEqual((answer["ok"], answer["status"]), (False, "blocked"))
        self.assertIn("contract stays (the file is gone)", answer["reason"])
        self.assertEqual(answer["goal"]["observe"]["state"], "stopped")
        self.w.put("hd.md", "x")
        self.assertEqual(self.w.do(goal, "resume")["status"], "resumed")
        self.assertEqual(len(self.w.sql("SELECT * FROM t_watch")), 1)      # L3-10
        self.assertEqual(len(self.w.sql("SELECT * FROM goal_events WHERE kind = 'unblocked'")), 1)
        self.w.sql("UPDATE goals SET run_state = 'blocked', block_reason = 'budget'")
        self.assertEqual(self.w.do(goal, "resume")["status"], "blocked")
        self.w.sql("UPDATE goals SET block_reason = 'grant_revoked'")
        self.w.sql("UPDATE t_scope SET status = 'grant_revoked'")
        self.assertEqual(self.w.do(goal, "resume")["status"], "resumed")
        self.assertEqual(self.w.sql("SELECT status FROM t_scope"), [("",)])

    def test_N1_going_on_gives_the_write_permission_back(self):
        for paused, run_state, reason in ((1, "paused", ""), (0, "blocked", "grant_revoked"),
                                          (0, "blocked", "engine_blocked"), (0, "waiting", "scheduled")):
            goal = self.w.make("report %s %s please" % (run_state, reason))
            self.w.sql("UPDATE goals SET paused = ?, run_state = ?, block_reason = ? WHERE id = ?",
                       paused, run_state, reason, goal["id"])
            self.w.sql("UPDATE t_scope SET status = 'grant_revoked' WHERE goal_id = ?", goal["id"])
            self.w.no_regrant = True
            self.refused(400, self.w.do, goal, "resume", idempotency_key="k")
            self.assertEqual(self.w.goal(goal)["paused"], paused)
            self.w.no_regrant = False
            self.assertTrue(self.w.do(goal, "resume", idempotency_key="k")["ok"])
            self.w.do(goal, "resume", idempotency_key="k")
            self.assertEqual(len(self.w.called("regrant", goal)), 1)
            got = self.w.goal(goal)
            self.assertEqual((got["paused"], got["run_state"] in ("blocked", "paused")), (0, False))

    def test_N1_other_permissions_are_not_given_by_going_on(self):
        for status in ("", "scope_pending"):
            goal = self.w.make("report with '%s' please" % status)
            self.w.sql("UPDATE t_scope SET status = ? WHERE goal_id = ?", status, goal["id"])
            self.w.do(goal, "pause")
            self.assertEqual(self.w.do(goal, "resume")["status"], "resumed")
            self.assertEqual(self.w.called("regrant", goal), [])

    def test_the_s7_commands_of_other_units(self):
        goal = self.w.make()
        self.assertEqual(self.w.do(goal, "approve_scope")["publish"], "succeeded")
        self.assertEqual(self.w.do(goal, "revert_method")["status"], "method_reverted")
        self.assertEqual(self.w.do(goal, "team_detach")["status"], "team_detached")
        self.refused(400, self.w.do, goal, "explode")

    def test_the_L3_14_answers_in_the_owners_language(self):
        goal = self.w.make()
        self.w.ports.pick = lambda vi, en: vi
        self.w.do(goal, "cancel")
        self.assertEqual(self.w.do(goal, "pause")["reason"], "Mục tiêu này đã bỏ.")


class Dropping(Cards):
    def setUp(self):
        super().setUp()
        self.w.put("hd.md", "x")
        self.goal = self.w.make(
            "report before Friday for 500 people", constraints=["short", "polite"],
            horizon={"kind": "deadline", "at_iso": "2027-02-19T17:00", "quote": "before Friday"},
            targets=[{"text": "500 people", "quote": "500 people"}],
            guards=[check("contract", path="hd.md"), check("list", path="hd.md", min_chars=1)])

    def drop(self, field, key="", revision=None):
        return self.w.do(self.goal, "drop_directive", field=field, key=key,
                         expected_revision=revision or self.w.goal(self.goal)["revision"])

    def test_the_L3_6_the_deadline(self):
        before = self.w.goal(self.goal)["frame"]
        answer = self.drop("deadline")
        self.assertEqual((answer["status"], answer["revision"]), ("revised", 2))
        frame = self.w.goal(self.goal)["frame"]
        self.assertEqual(frame["horizon"], {"kind": "review", "from_user": False, "quote": "",
                                            "reason": "", "at": before["horizon"]["at"]})
        self.assertEqual(dict(frame, horizon=0), dict(before, horizon=0))
        payload = json.loads(self.w.sql("SELECT payload_json FROM goal_events WHERE kind = 'reframe'")[0][0])
        self.assertEqual([payload[k] for k in ("relation", "field", "key")], ["replace", "deadline", ""])
        self.assertIn(("revised", "rev:2", T0), self.w.sql("SELECT code, source, at FROM t_reasons"))
        self.assertEqual(self.w.called("method.close"), [[1, "reframed"]])
        self.assertEqual(self.w.called("scope.sync")[-1][5], "owner:owner")

    def test_the_L3_7_constraints_targets_and_guards(self):
        self.drop("constraint", "short")
        self.drop("target", "500 people")
        self.drop("guard", "gd1")
        goal = self.w.goal(self.goal)
        self.assertEqual((goal["user_constraints"], goal["frame"]["constraints"], goal["frame"]["targets"]),
                         (["polite"], ["polite"], []))
        self.assertEqual([g["id"] for g in goal["frame"]["guards"]], ["gd2"])
        self.assertEqual(len(self.w.sql("SELECT * FROM t_watch")), 1)
        self.drop("guard", "gd2")
        self.assertEqual(self.w.sql("SELECT * FROM t_watch"), [])          # L3-10
        self.w.say("watch the price list too")
        self.w.app.tool({"op": "update", "goal_id": goal["id"], "expected_revision": 5,
                         "guards": [check("prices", path="hd.md")]})
        self.assertEqual(self.w.goal(goal)["frame"]["guards"][0]["id"], "gd3")   # L3-9

    def test_the_L3_8_ambiguous_missing_and_stale(self):
        self.refused(400, self.drop, "target", "900 people")
        self.refused(400, self.drop, "colour")
        self.refused(409, self.drop, "deadline", "", 7)
        self.refused(400, self.w.do, self.goal, "drop_directive", field="deadline")
        frame = json.loads(self.w.sql("SELECT frame_json FROM goal_revisions")[0][0])
        frame["guards"][1]["id"] = "gd1"
        self.w.sql("UPDATE goal_revisions SET frame_json = ?", json.dumps(frame))
        self.assertEqual(len(self.w.card(self.goal)["guards"]), 2)
        self.refused(400, self.drop, "guard", "gd1")

    def test_the_s3_dropping_the_guard_that_blocks(self):
        self.w.put("hd.md", "")
        self.w.wake(self.goal)
        self.assertEqual(self.w.card(self.goal)["block_reason"], "guard")
        self.drop("guard", "gd1")
        self.assertEqual(self.w.card(self.goal)["block_reason"], "guard")  # the other one still fails
        self.drop("guard", "gd2")
        self.assertEqual(self.w.card(self.goal)["run_state"], "ready")

    def test_the_s2_a_misunderstood_goal_stays_so(self):
        self.w.feel(self.goal, "goal_fit_rejected")
        self.drop("constraint", "short")
        self.assertEqual(self.w.card(self.goal)["block_reason"], "fit_rejected")
        self.assertEqual(self.w.wake(self.goal)["why"], "fit_rejected")


class Reading(Cards):
    def test_the_s7_every_field_of_the_card(self):
        self.w.put("hd.md", "x")
        goal, ref = self.shown(guards=[check("contract", path="hd.md")], constraints=["short"],
                               targets=[{"text": "ten", "quote": "report"}])
        card = self.w.card(goal)
        self.assertEqual(set(card), set(
            "goal_id revision status run_state block_reason paused stage mode understanding assumptions "
            "constraints targets open_questions horizon guards directives criteria fit artifact_ref "
            "deliverable calls_used budget_calls method learning scope team experiments next_wake observe "
            "wakes_recent source_drift timeline".split()))
        self.assertEqual(card["directives"], [
            {"field": "target", "key": "ten", "text": "ten"},
            {"field": "constraint", "key": "short", "text": "short"},
            {"field": "guard", "key": "gd1", "text": "contract"}])
        self.assertEqual((card["artifact_ref"], card["deliverable"]),
                         (self.w.file_sha("out/report.md"), "out/report.md"))
        self.assertEqual([c["verdict"] for c in card["criteria"]], ["met", "unknown"])
        self.assertEqual(card["timeline"], [{"kind": "work", "status": "succeeded", "revision": 1,
                                             "at": T0, "error_code": ""}])
        self.assertEqual((len(card["wakes_recent"]), len(card["experiments"])), (5, 3))
        self.assertEqual((card["observe"]["state"], card["team"]), ("on", None))
        self.w.sql("DELETE FROM t_watch")
        self.assertEqual(self.w.card(goal)["observe"], {"state": "lost", "next_at": None,
                                                        "lost_reason": "not_scheduled"})
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        self.assertEqual(self.w.card(goal)["observe"]["lost_reason"], "agent_off")

    def test_the_s7_a_broken_part_leaves_the_card_alive(self):
        goal = self.w.make()
        self.w.break_card = True
        card = self.w.card(goal)
        self.assertEqual((card["learning"], card["experiments"], card["method"]["ref"]),
                         (None, [], "work.v1"))

    def test_the_s7_the_product_without_a_path(self):
        goal = self.w.make(criteria=[check(min_chars=3), ask_owner()])
        self.assertEqual(self.w.card(goal)["deliverable"], "")
        self.w.answers = [GOOD]
        self.w.wake(goal)
        self.assertRegex(self.w.card(goal)["deliverable"], r"^Naota/resonance/outputs/g_\w+/act_\w+\.md$")
        self.w.sql("UPDATE goals SET output_root = ?", os.path.join(self.w.root, "elsewhere"))
        self.assertEqual(self.w.card(goal)["deliverable"], "")

    def test_the_s7_criteria_use_the_last_judgement_with_lines(self):
        goal, _ = self.shown()
        with self.w.write() as conn:
            insert(conn, "assessments", goal_id=goal["id"], revision=1, verdict="unknown",
                   payload_json=json.dumps({"criterion_results": [], "guards": []}), created_at=T0 + 9)
        self.assertEqual(self.w.card(goal)["criteria"][0]["verdict"], "met")
        self.w.say("more")
        self.w.app.tool({"op": "update", "goal_id": goal["id"], "expected_revision": 1,
                         "understanding": "more"})
        self.assertEqual({c["verdict"] for c in self.w.card(goal)["criteria"]}, {"unknown"})

    def test_the_s1_reading_changes_nothing_and_creates_nothing(self):
        self.assertEqual(self.w.app.cards.listed(self.w.brain), [])
        self.assertIsNone(self.w.app.cards.get(self.w.brain, "g_1"))
        self.assertFalse(os.path.exists(self.w.db))
        goal, _ = self.shown()
        before = self.w.dump()
        self.w.card(goal)
        self.w.app.cards.listed(self.w.brain, agent_key="ann")
        self.assertEqual((self.w.dump(), len(self.w.prompts)), (before, 1))

    def test_the_s5_lists(self):
        first = self.w.make()
        self.w.clock += 1
        second = self.w.make("second report please")
        self.w.sql("DELETE FROM t_agents WHERE goal_id = ?", first["id"])
        def ids(**more):
            return [g["goal_id"] for g in self.w.app.cards.listed(self.w.brain, **more)]
        self.assertEqual(ids(), [second["id"], first["id"]])
        self.assertEqual((ids(agent_key="ann"), ids(unassigned=True)), ([second["id"]], [first["id"]]))
        self.assertEqual((ids(session_id="s1"), ids(session_id="s2")), ([second["id"], first["id"]], []))
        with self.w.write() as conn:
            for n in range(25):
                insert(conn, "goals", id="g_%d" % n, brain_id=self.w.brain, owner="o", revision=1,
                       status="active", idempotency_key=str(n), output_root="/", created_at=1, updated_at=1)
        self.assertEqual(len(ids()), 20)

    def test_the_s7_the_work_tab(self):
        goals = [self.w.make("report %d please" % n) for n in range(5)]
        for goal in goals[:3]:
            self.w.clock += 1
            self.w.do(goal, "cancel")
        for goal in goals[3:]:
            self.w.do(goal, "pause")
        self.w.review_removed.add(goals[3]["id"])
        self.w.role_reviewer.append(goals[0]["id"])
        self.w.sql("INSERT INTO goal_events (goal_id, kind, created_at) VALUES (?, 'expired', 1)",
                   goals[2]["id"])
        found = self.w.app.store.agent_goals(self.w.brain, "ann", 2)
        self.assertEqual([g["id"] for g in found[2:]], [goals[2]["id"], goals[1]["id"]])
        self.assertEqual({g["id"]: g["reason_code"] for g in found}, {
            goals[3]["id"]: "review_removed", goals[4]["id"]: "paused", goals[2]["id"]: "stuck_closed",
            goals[1]["id"]: ""})
        self.assertEqual({g["role"] for g in found}, {"owner"})
        self.assertEqual(self.w.app.store.agent_goals(self.w.brain, "bob", 5)[0]["role"], "reviewer")
        self.assertEqual(self.w.app.store.agent_of(goals[0]["id"]), "ann")

    def history(self, goal, size):
        with self.w.write() as conn:
            for n in range(size):
                insert(conn, "actions", id="act_%05d" % n, goal_id=goal["id"], revision=1, kind="work",
                       seq=n + 10, status="failed", created_at=n, updated_at=n)
                insert(conn, "assessments", goal_id=goal["id"], revision=1, verdict="unknown",
                       payload_json='{"criterion_results": [], "guards": []}', created_at=n)
                insert(conn, "goal_events", goal_id=goal["id"], revision=1, kind="run.waiting",
                       created_at=n)
                insert(conn, "evidence_links", goal_id=goal["id"], revision=1, evidence_id="old%d" % n,
                       kind="artifact_snapshot", created_at=n)

    def test_the_L3_15_a_long_history_costs_nothing(self):
        goal, _ = self.shown()

        def cost():
            """Virtual machine steps SQLite takes: exact, unlike a clock."""
            steps, connect = [0], self.w._connect

            def counting():
                conn = connect()
                conn.set_progress_handler(lambda: steps.__setitem__(0, steps[0] + 1), 50)
                return conn
            self.w._connect = counting
            self.w.card(goal)
            self.w._connect = connect
            return steps[0]
        short = cost()
        self.history(goal, 800)
        long = cost()
        # Guard rows are skipped inside SQLite: a few steps each, the only part that grows.
        self.assertLess(long - short, 800)
        began = time.perf_counter()
        self.w.card(goal)
        self.assertLess(time.perf_counter() - began, 0.1)

    def test_the_L3_15_the_product_is_hashed_once(self):
        import goal_check
        goal, _ = self.shown()
        real, seen = goal_check.sha, []
        goal_check.sha = lambda data: seen.append(1) or real(data)
        try:
            self.w.card(goal)
        finally:
            goal_check.sha = real
        self.assertEqual(len(seen), 1)


@unittest.skipUnless(FastAPI, "fastapi is not installed")
class Addresses(Cards):
    def setUp(self):
        super().setUp()
        self.by, app = "owner:owner", FastAPI()
        app.include_router(build_router(self.w.app, lambda name: self.w.brain if name == "b" else None,
                                        lambda request: self.by))
        self.api = app
        self.http = TestClient(app)

    def test_the_s7_the_four_addresses(self):
        goal = self.w.make()
        url = "/goals/%s" % goal["id"]
        self.assertEqual(self.http.get(url + "?brain=b").json()["goal"]["goal_id"], goal["id"])
        listed = self.http.get("/resonance/goals?brain=b&agent_key=ann&session_id=s1").json()
        self.assertEqual((listed["ok"], len(listed["goals"])), (True, 1))
        self.assertEqual(self.http.get("/resonance/goals?brain=b&unassigned=1").json()["goals"], [])
        got = self.http.post(url + "/feedback?brain=b", json={"kind": "goal_fit_confirmed",
                                                              "expected_revision": 1}).json()
        self.assertEqual((got["ok"], got["duplicate"], got["goal"]["fit"]), (True, False, "confirmed"))
        form = self.http.post(url + "/commands?brain=b", data={"command": "pause"}).json()   # a form
        self.assertEqual((form["status"], form["goal"]["paused"]), ("paused", True))

    def test_the_s6_errors(self):
        goal = self.w.make()
        url = "/goals/%s" % goal["id"]
        for answer, status in (
                (self.http.get(url + "?brain=zzz"), 404), (self.http.get("/goals/g_no?brain=b"), 404),
                (self.http.post(url + "/feedback?brain=b", content=b"{broken"), 400),
                (self.http.post(url + "/commands?brain=b", json=[1]), 400),
                (self.http.post(url + "/feedback?brain=b", json={"kind": "goal_fit_confirmed",
                                                                 "expected_revision": 9}), 409)):
            self.assertEqual(answer.status_code, status)
            self.assertFalse(answer.json()["ok"])
            self.assertTrue(answer.json()["error"])
        self.assertEqual(answer.json()["goal"]["revision"], 1)
        self.by = "agent:ann"
        self.assertEqual(self.http.post(url + "/commands?brain=b", json={"command": "cancel"}).status_code, 403)
        self.assertEqual(self.http.post("/goal-requests?brain=b", json={}).status_code, 403)

    def test_lap_s9_the_goal_request_address(self):
        ref = self.w.say("write the report", live=False)
        self.w.answers = [json.dumps({"understanding": "x", "relevant_quote": "report", "criteria": [
            ask_owner()], "horizon": {"kind": "maintain"}})]
        got = self.http.post("/goal-requests?brain=b", json={"message_ref": ref}).json()
        self.assertEqual((got["ok"], got["goal"]["mode"]), (True, "maintain"))
        bad = self.http.post("/goal-requests?brain=b", json={"message_ref": "x"})
        self.assertEqual((bad.status_code, bad.json()["ok"]), (400, False))
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        bad = self.http.post("/goal-requests?brain=b", json={"message_ref": ref})
        self.assertEqual((bad.status_code, bad.json()["reason"]), (403, "agent_off"))

    def test_the_s6_a_busy_store_is_said_politely(self):
        goal = self.w.make()

        def locked(*args):
            raise sqlite3.OperationalError("database is locked")
        self.w.app.cards.get = locked
        answer = self.http.get("/goals/%s?brain=b" % goal["id"])
        self.assertEqual(answer.status_code, 503)
        self.assertNotIn("locked", answer.text)

    def test_the_L3_15_five_slow_cards_at_once(self):
        import httpx
        goal = self.w.make()
        self.w.card_wait = 0.2

        async def main():
            worst, late = 0.0, True

            async def tick():
                nonlocal worst
                while late:
                    began = time.perf_counter()
                    await asyncio.sleep(0.01)
                    worst = max(worst, time.perf_counter() - began - 0.01)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.api),
                                         base_url="http://test") as http:
                clock = asyncio.ensure_future(tick())
                began = time.perf_counter()
                got = await asyncio.gather(*[http.get("/goals/%s?brain=b" % goal["id"]) for _ in range(5)])
                spent, late = time.perf_counter() - began, False
                await clock
            return spent, worst, {g.status_code for g in got}
        spent, worst, codes = asyncio.run(main())
        self.assertEqual(codes, {200})
        self.assertLess(spent, 0.8)
        self.assertLess(worst, 0.1)


if __name__ == "__main__":
    unittest.main()
