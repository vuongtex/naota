"""lam-muc-tieu: one wake of a goal, from the gates to the conclusion, crashes and cancellations."""
import asyncio
import json
import os
import sqlite3
import time
import unittest

from _goal_fakes import T0, Case, ask_owner, check
import goal_check
import goal_step
from goal_store import insert

GOOD, WEAK = "# Report\nRevenue 10", "# Report\nnothing yet"


class Wakes(Case):
    def setUp(self):
        super().setUp()
        self.ready = lambda **args: self.w.make(**args)

    def state(self, goal):
        got = self.w.goal(goal)
        return got["run_state"], got["block_reason"]

    def calls(self, goal):
        return self.w.goal(goal)["calls_used"]

    def actions(self, goal):
        return self.w.sql("SELECT status, receipt_json, intent_json FROM actions WHERE goal_id = ? "
                          "ORDER BY created_at, seq", goal["id"])

    def verdicts(self, goal):
        return {c["id"]: (c["verdict"], c["reason"]) for c in self.w.card(goal)["criteria"]}


class Working(Wakes):
    def test_lam_s1_s3_a_weak_try_then_a_good_one(self):
        goal = self.ready()
        self.w.answers = [WEAK, GOOD]
        got = self.w.wake(goal)
        self.assertEqual((got["decision"], got["why"], got["model_calls"]), ("not_met", "scheduled", 1))
        self.assertEqual(self.state(goal), ("waiting", "scheduled"))
        self.assertEqual(self.verdicts(goal)["c1"], ("not_met", "missing: Revenue"))
        self.w.clock += 60
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertIn("missing: Revenue", self.w.prompts[1])
        self.assertIn(WEAK, self.w.prompts[1])
        self.assertEqual(self.w.text("out/report.md"), GOOD + "\n")
        self.assertEqual((self.w.goal(goal)["status"], self.state(goal)), ("succeeded", ("dormant", "")))
        self.assertEqual(self.w.news(goal), [("goal.succeeded", "succeeded:1")])
        self.assertEqual(self.w.outcomes, [(goal["id"], 1, True, "ann", "dm:ann")])
        self.assertEqual(self.w.sql("SELECT * FROM t_plan"), [])
        self.assertEqual(self.w.called("method.close")[-1], [None, "goal_closed"])

    def test_lam_s9_receipt_intent_and_files(self):
        goal = self.ready()
        self.w.answers = [[{"type": "final", "content": GOOD + "\u2014", "input_tokens": 5}]]
        self.w.wake(goal)
        action_id, = self.w.sql("SELECT id FROM actions")[0]
        status, receipt, intent = self.actions(goal)[0]
        receipt, intent = json.loads(receipt), json.loads(intent)
        self.assertRegex(action_id, r"^act_[0-9a-f]{16}$")
        folder = os.path.join(self.w.brain, "Naota", "resonance", "outputs", goal["id"])
        self.assertEqual(os.listdir(folder), [action_id + ".md"])
        self.assertEqual(receipt["output_sha256"], self.w.file_sha("out/report.md"))
        self.assertEqual((receipt["usage"]["tokens_in"], receipt["usage"]["cost_usd"]), (5, None))
        self.assertTrue(receipt["normalized_em_dash"])
        self.assertLessEqual({"action_id", "goal_id", "revision", "status", "started_at", "finished_at",
                              "engine", "output_ref", "output_chars", "tool_calls_observed", "error_code",
                              "error_detail", "evidence_ids"}, set(receipt))
        self.assertEqual([intent[k] for k in ("agent_key", "agent_config_version", "engine_mark", "method",
                                              "wake_reasons")], ["ann", 1, 1, "work.v2", ["handoff_done"]])
        self.assertEqual(intent["engine_at"], T0)
        payload = json.loads(self.w.sql("SELECT payload_json FROM assessments ORDER BY id DESC")[0][0])
        self.assertLessEqual({"goal_id", "revision", "verdict", "criterion_results", "guards",
                              "evidence_ids", "rationale", "evaluated_at", "evaluator"}, set(payload))
        self.assertIn("evidence_id", payload["criterion_results"][0])
        self.assertEqual({r[0] for r in self.w.sql("SELECT kind FROM evidence_links")},
                         {"action_output", "artifact_snapshot"})

    def test_lam_L3_7_the_models_word_proves_nothing(self):
        goal = self.ready()
        self.w.answers = ["All done, everything is perfect!"]
        self.assertEqual(self.w.wake(goal)["decision"], "not_met")
        bare = self.ready(text="another report please", criteria=[check(min_chars=3)])
        self.assertEqual(self.verdicts(bare)["c1"][0], "unknown")
        self.w.answers = ["long enough"]
        self.w.evidence.broken = True
        self.assertEqual(self.w.wake(bare)["decision"], "not_met")
        self.assertEqual(self.verdicts(bare)["c1"][0], "unknown")

    def test_lam_L3_7_changed_evidence_is_unknown(self):
        goal = self.ready(criteria=[check(min_chars=3), ask_owner()])
        self.w.answers = ["long enough"]
        self.assertEqual(self.w.wake(goal)["decision"], "waiting_human")
        folder = self.w.goal(goal)["output_root"]
        with open(os.path.join(folder, os.listdir(folder)[0]), "w") as out:
            out.write("tampered text")
        self.assertTrue(self.w.card(goal)["artifact_ref"])        # the kept evidence still proves it
        self.w.evidence.kept.clear()                              # expired
        self.assertEqual(self.w.card(goal)["artifact_ref"], "")

    def test_lam_s3_not_enough_calls_and_no_progress(self):
        goal = self.ready()
        self.w.sql("UPDATE goals SET budget_calls = 1")
        self.w.answers = [WEAK]
        self.assertEqual(self.w.wake(goal)["why"], "budget")
        self.assertEqual(self.state(goal), ("blocked", "budget"))
        self.assertEqual(self.w.news(goal), [("goal.blocked", "blocked:budget:1")])
        self.assertEqual(self.w.outcomes, [(goal["id"], 1, False, "ann", "dm:ann")])
        self.w.wake(goal)
        self.assertEqual((len(self.w.prompts), len(self.w.outcomes)), (1, 1))
        other = self.ready(text="second report please", criteria=[check(path="b.md", min_chars=900)])
        self.w.pulse.retry_in = None
        self.assertEqual(self.w.wake(other)["why"], "stalled")
        self.assertEqual((self.state(other), self.w.news(other)),
                         (("waiting", "stalled"), [("goal.stalled", "stalled:1")]))
        self.assertEqual(self.w.called("propose", other), ["no_progress"])

    def test_lam_s8_the_shared_ceiling_opens_nothing(self):
        goal = self.ready()
        self.w.cap = 0
        self.assertEqual(self.w.wake(goal)["why"], "budget")
        self.assertEqual((self.calls(goal), self.actions(goal), self.w.prompts), (0, [], []))

    def test_lam_s3_discovery_and_maintain(self):
        goal = self.ready(understanding="")
        self.w.answers = [GOOD, GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "discovery_done")
        self.assertEqual((self.state(goal), self.w.news(goal)[0]),
                         (("waiting", "discovery_done"), ("goal.discovery_done", "discovery_done:1")))
        kept = self.ready(text="keep the price list fresh", horizon={"kind": "maintain"},
                          criteria=[check(path="p.md", must_contain="Revenue")])
        self.assertEqual(self.w.wake(kept)["decision"], "healthy")
        rows = len(self.w.sql("SELECT * FROM assessments"))
        self.w.clock += 86400
        self.assertEqual(self.w.wake(kept)["decision"], "healthy")
        self.assertEqual(self.w.news(kept), [("goal.maintained", "maintained:1")])
        self.assertEqual(len(self.w.sql("SELECT * FROM assessments")), rows)
        self.assertEqual(len(self.w.prompts), 2)

    def test_lam_L3_9_an_old_file_on_the_disk(self):
        self.w.put("out/report.md", "Revenue from last year")
        goal = self.ready()
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual(self.w.prompts, [])
        asked = self.ready(text="and one I approve", criteria=[
            check(path="out/report.md", must_contain="Revenue"), ask_owner()])
        self.assertEqual(self.w.card(asked)["artifact_ref"], "")
        self.w.answers = [GOOD]
        self.w.wake(asked)                                       # works; never asks about the old file
        self.assertEqual(len(self.w.prompts), 1)
        self.assertNotIn("goal.waiting_human", [n[0] for n in self.w.news(asked)])

    def test_lam_L3_10_11_the_owner_confirms_one_content(self):
        goal = self.ready(criteria=[check(path="out/report.md", must_contain="Revenue"), ask_owner()])
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "waiting_human")
        self.assertEqual((self.state(goal), self.w.news(goal)),
                         (("waiting", "human_confirmation"), [("goal.waiting_human", "waiting_human:1")]))
        ref = self.w.card(goal)["artifact_ref"]
        self.w.feel(goal, "outcome_accepted", criterion_id="c2", artifact_ref=ref)
        full = self.w.put("out/report.md", GOOD + "!")            # one character after the approval
        self.assertEqual(self.verdicts(goal)["c2"], ("unknown", "the earlier answer was for an older version"))
        self.assertEqual(self.w.wake(goal)["decision"], "waiting_human")
        with open(full, "wb") as out:
            out.write((GOOD + "\n").encode())
        self.w.clock += 1
        self.w.feel(goal, "goal_fit_confirmed")
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")

    def test_lam_L3_11_a_yes_does_not_cover_a_machine_check(self):
        goal = self.ready(criteria=[check(path="out/report.md", must_contain="Revenue"), ask_owner()])
        self.w.answers = [WEAK]
        self.w.wake(goal)
        self.w.feel(goal, "outcome_accepted", criterion_id="c2",
                    artifact_ref=self.w.card(goal)["artifact_ref"])
        self.w.wake(goal)
        self.assertEqual(self.w.goal(goal)["status"], "active")

    def test_lam_s3_a_no_with_a_comment_leads_to_better_work(self):
        goal = self.ready(criteria=[check(path="out/report.md"), ask_owner()])
        self.w.answers = [WEAK, GOOD]
        self.w.wake(goal)
        self.w.feel(goal, "outcome_rejected", criterion_id="c2", comment="add revenue",
                    artifact_ref=self.w.card(goal)["artifact_ref"])
        self.assertEqual(self.w.wake(goal)["decision"], "waiting_human")
        self.assertIn("you said not yet: add revenue", self.w.prompts[1])

    def test_lam_L3_12_a_version_that_breaks_a_guard_is_held_back(self):
        guard = check("keep Article 7", path="out/report.md", must_contain="Article 7")
        self.w.answers = ["Article 7", "Revenue only", "Revenue and Article 7"]
        first = self.ready(text="first version please", criteria=[check(path="out/report.md")])
        self.w.wake(first)
        goal = self.ready(guards=[guard])
        self.w.sql("INSERT INTO t_base SELECT ?, path, sha, 1, text FROM t_base", goal["id"])
        self.assertEqual(self.w.wake(goal)["decision"], "not_met")
        self.assertEqual(self.w.text("out/report.md"), "Article 7\n")
        self.assertEqual(self.w.news(goal), [])
        self.w.clock += 60
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertIn("the new version breaks this", self.w.prompts[2])

    def test_lam_L3_13_a_newer_revision_is_not_closed_by_the_old_one(self):
        goal = self.ready()

        def revise():
            self.w.say("longer", live=False)
            self.w.app.tool({"op": "update", "goal_id": goal["id"], "expected_revision": 1,
                             "understanding": "long"})
            self.w.end_turn()
            return GOOD
        self.w.answers = [revise]
        plan = self.w.sql("SELECT * FROM t_plan")
        self.assertEqual(self.w.wake(goal)["why"], "revised")
        got = self.w.goal(goal)
        self.assertEqual((got["status"], got["revision"], got["calls_used"]), ("active", 2, 1))
        self.assertEqual(self.w.file_sha("out/report.md"), "")
        self.assertEqual(self.w.sql("SELECT * FROM t_plan"), plan)
        self.assertEqual(self.actions(goal)[0][0], "succeeded")
        self.w.wake(goal)
        self.assertIn(GOOD, self.w.prompts[1])                   # L3-21 the newest output of any revision

    def test_lam_L3_14_reasons_follow_the_owners_language(self):
        goal = self.ready()
        self.w.ports.pick = lambda vi, en: vi
        self.w.answers = [WEAK]
        self.w.wake(goal)
        self.assertEqual(self.verdicts(goal)["c1"][1], "thiếu: Revenue")

    def test_lam_s2_a_product_finished_while_the_owner_paused(self):
        goal = self.ready()

        def pause():
            self.w.app.owner._pause(self.w.goal(goal), {}, "owner:owner")
            return GOOD
        self.w.answers = [pause]
        self.assertEqual(self.w.wake(goal)["why"], "paused")
        self.assertEqual((self.state(goal)[0], self.w.file_sha("out/report.md")), ("paused", ""))
        self.w.do(goal, "resume")
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual((self.calls(goal), len(self.w.prompts)), (1, 1))

    def test_lam_L3_3_the_switch_goes_off_and_on_while_the_model_runs(self):
        goal = self.ready()

        def flip():
            self.w.switch.agents[(self.w.brain, "ann")] = ["", 2]
            return GOOD
        self.w.answers = [flip]
        self.assertEqual(self.w.wake(goal)["why"], "agent_changed")
        self.assertEqual(self.w.file_sha("out/report.md"), "")
        self.assertIn(("agent_changed", T0), self.w.sql("SELECT code, at FROM t_plan"))
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual(self.calls(goal), 1)

    def test_lam_s2_a_guard_broken_by_the_publish_itself(self):
        self.w.put("hd.md", "Article 7")
        goal = self.ready(guards=[check("contract", path="hd.md", must_contain="Article 7")])
        self.w.answers = [GOOD]
        publish = self.w.scope.publish

        def clumsy(*args):
            result = publish(*args)
            self.w.put("hd.md", "gone")
            return result
        self.w.scope.publish = clumsy
        self.assertEqual(self.w.wake(goal)["why"], "guard")
        self.assertEqual((self.w.goal(goal)["status"], self.state(goal)), ("active", ("blocked", "guard")))

    def test_lam_s8_trials_and_held_calls(self):
        goal = self.ready()
        self.w.method.trial = True
        got = self.w.wake(goal)
        self.assertEqual((got["model_calls"], self.w.recovered), (1, [("run_trial", goal["id"])]))
        self.w.method.trial, self.w.method.hold = False, "h1"
        self.w.sql("UPDATE goals SET calls_used = budget_calls")
        self.w.clock += 60
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual((self.calls(goal), self.w.called("spend_held")), (6, ["h1"]))

    def test_lam_s1_other_events(self):
        goal = self.ready()
        step = self.w.app.step
        self.assertFalse(step.receive(goal["id"], {"type": "reaction"}))
        self.assertTrue(step.receive(goal["id"], {"type": "user_schedule", "at": T0 + 5}))
        self.assertTrue(step.receive(goal["id"], {"type": "user_schedule", "at": T0 + 5}))
        self.assertEqual(self.w.sql("SELECT at FROM t_reasons WHERE code = 'user_schedule'"), [(T0 + 5,)])
        self.assertEqual(self.w.wake(goal, "settle")["decision"], "settled")
        self.assertEqual(self.w.wake({"id": "g_no"})["decision"], "gone")


class Stopping(Wakes):
    def stop(self, goal, why, state, news=(), code=None, wait=None):
        got = self.w.wake(goal)
        self.assertEqual((got["decision"], got["why"], got["model_calls"]), ("stop", why, 0))
        self.assertEqual(self.state(goal), state)
        self.assertEqual(self.w.news(goal), list(news))
        self.assertEqual(self.w.prompts, [])
        if code:
            self.assertIn((code, self.w.clock + wait), self.w.sql("SELECT code, at FROM t_plan"))

    def test_lam_s2_the_table_of_stops(self):
        goal = self.ready()
        self.w.app.owner._pause(self.w.goal(goal), {}, "owner:owner")
        self.stop(goal, "paused", ("paused", ""))
        self.w.do(goal, "resume")
        self.w.feel(goal, "goal_fit_rejected")
        self.stop(goal, "fit_rejected", ("waiting", "fit_rejected"))
        self.w.feel(goal, "goal_fit_confirmed")
        for code in ("agent_off", "agent_missing", "agent_retired", "agent_unknown"):
            self.w.switch.agents[(self.w.brain, "ann")] = [code, 1]
            self.stop(goal, code, ("blocked", code), code="agent_recheck", wait=3600)
        self.w.switch.agents[(self.w.brain, "ann")] = ["", 1]
        for code in ("scope_pending", "scope_denied", "grant_revoked", "path_rejected"):
            self.w.sql("UPDATE t_scope SET status = ?", code)
            self.stop(goal, code, ("blocked", code))
        self.w.sql("UPDATE t_scope SET status = ''")
        self.w.settling = True
        self.stop(goal, "publish_settling", ("waiting", "publish_settling"))
        self.w.settling = False
        self.w.reviewed.add(goal["id"])
        self.stop(goal, "review_pending", ("waiting", "review_pending"))        # L3-5
        self.w.do(goal, "team_detach")
        self.w.answers = [GOOD]
        self.w.sql("UPDATE t_reasons SET at = 0")
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")            # L3-1

    def test_lam_L3_1_a_missing_question_is_created_by_its_unit(self):
        self.w.new_scope = "grant_missing"
        goal = self.ready()
        self.stop(goal, "scope_pending", ("blocked", "scope_pending"))
        self.assertEqual(len(self.w.called("scope.ask")), 1)

    def test_lam_L3_2_a_new_assistant_of_the_same_name(self):
        goal = self.ready()
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_retired", 1]
        self.w.switch.agents[(self.w.brain, "ann-2")] = ["", 1]
        self.stop(goal, "agent_retired", ("blocked", "agent_retired"), code="agent_recheck", wait=3600)

    def test_lam_s2_watching_ends_with_the_assistant(self):
        self.w.put("hd.md", "x")
        goal = self.ready(guards=[check("contract", path="hd.md")])
        self.w.sql("DELETE FROM t_agents")
        self.stop(goal, "unassigned", ("blocked", "unassigned"))
        self.assertEqual(self.w.called("watch_lost"), ["unassigned"])

    def test_lam_s2_a_broken_guard_blocks_for_good(self):
        full = self.w.put("hd.md", "Article 7")
        goal = self.ready(guards=[check("contract", path="hd.md", must_contain="Article 7")])
        self.w.put("hd.md", "nothing")
        self.stop(goal, "guard", ("blocked", "guard"), [("goal.guard", "guard:1")])
        self.assertEqual(self.w.sql("SELECT * FROM t_plan") + self.w.sql("SELECT * FROM t_watch"), [])
        with open(full, "w") as out:
            out.write("Article 7")
        self.stop(goal, "guard", ("blocked", "guard"), [("goal.guard", "guard:1")])

    def test_lam_L3_4_what_cannot_be_read_is_not_fine(self):
        self.w.put("bin.md", b"\xff\xfe\x00\x81")
        guards = [check("feed", "price_feed"), check("binary", path="bin.md"),
                  check("folder", path="Naota")]
        os.mkdir(os.path.join(self.w.brain, "Naota"))
        goal = self.ready(guards=guards)
        self.stop(goal, "guard_unknown", ("blocked", "guard_unknown"),
                  [("goal.blocked", "blocked:guard_unknown:1")], "guard_recheck", 600)
        got = self.w.app.guards(self.w.goal(goal))
        self.assertEqual([g["verdict"] for g in got], ["unknown"] * 3)
        self.assertTrue(all(g["reason"] for g in got))
        gone = self.ready(text="other report please", guards=[check("gone", path="no.md")])
        self.assertEqual(self.w.app.guards(self.w.goal(gone))[0]["verdict"], "triggered")

    def test_lam_s1_the_guard_wake(self):
        self.w.put("hd.md", "x")
        goal = self.ready(guards=[check("contract", path="hd.md")])
        self.assertEqual(self.w.wake(goal, "guard")["decision"], "clear")
        self.w.do(goal, "pause")
        os.unlink(os.path.join(self.w.brain, "hd.md"))
        self.assertEqual(self.w.wake(goal, "guard")["why"], "guard")
        self.assertEqual((self.state(goal), self.w.news(goal)),
                         (("blocked", "guard"), [("goal.guard", "guard:1")]))
        self.assertFalse(self.w.do(goal, "resume")["ok"])
        self.w.put("hd.md", "x")
        self.assertEqual(self.w.do(goal, "resume")["status"], "resumed")

    def test_lam_L3_6_an_unfinished_trial_is_closed_first(self):
        goal = self.ready()
        self.w.method.left_open, self.w.answers = True, [GOOD]
        self.w.wake(goal)
        self.assertEqual(self.w.recovered, [("trial", None)])

    def test_lam_L3_8_a_link_out_of_the_brain(self):
        outside = os.path.join(self.w.root, "secret")
        os.mkdir(outside)
        with open(os.path.join(outside, "a.md"), "w") as out:
            out.write("Revenue")
        link = os.path.join(self.w.brain, "out")
        try:
            os.symlink(outside, link, target_is_directory=True)
        except OSError:
            import subprocess
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", link, outside],
                                                 capture_output=True).returncode:
                self.skipTest("this machine allows no links")
        files = goal_check.Files(self.w.brain)
        for path in ("out/a.md", "../secret/a.md", "C:/x", os.path.join(outside, "a.md")):
            self.assertEqual(files.read(path)["state"], "unreadable", path)

    def test_lam_s5_waiting_for_the_chat_turn(self):
        goal = self.ready(end=False)
        self.w.clock += 5 * 3600                              # a very long turn still holds the goal
        self.stop(goal, "handoff", ("waiting", "handoff"), code="handoff_wait", wait=30)
        self.w.alive.clear()                                  # it died without handing over
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual(self.w.called("scope.seal"), ["msg:s1:1"])
        self.assertEqual(self.w.app.handoff.finish(goal["id"], "msg:s1:1"), "no_goal")

    def test_lam_s5_after_a_restart_the_chat_turn_is_over(self):
        goal = self.ready(end=False)
        self.w.boot()
        self.w.clock += 900
        self.w.answers = [WEAK]
        self.assertEqual(self.w.wake(goal)["decision"], "not_met")
        self.assertEqual(self.w.app.handoff.finish(goal["id"], "msg:s1:1"), "not_this_turn")


class Failing(Wakes):
    def test_lam_s4_an_engine_that_cannot_work_text_only(self):
        goal = self.ready()
        self.w.engines.broken = "grok cannot run without tools"
        self.assertEqual(self.w.wake(goal)["why"], "engine_blocked")
        self.w.engines.broken = ValueError("no key")
        self.w.sql("UPDATE t_reasons SET state = 'waiting'")
        self.w.wake(goal)
        self.assertEqual((self.state(goal), self.calls(goal), self.actions(goal)),
                         (("blocked", "engine_blocked"), 0, []))
        self.assertEqual(self.w.news(goal), [("goal.blocked", "blocked:engine_blocked:1")])

    def test_lam_s4_a_failed_call_counts_and_is_retried(self):
        goal = self.ready()
        self.w.answers = [[{"type": "usage", "input": 8}, {"type": "error", "content": "resets at 5"}], GOOD]
        self.assertEqual(self.w.wake(goal)["error"], "engine_error")
        status, receipt, _ = self.actions(goal)[0]
        receipt = json.loads(receipt)
        self.assertEqual((status, receipt["error_code"], receipt["usage"]["tokens_in"]),
                         ("failed", "engine_error", 8))
        self.assertEqual((self.calls(goal), self.state(goal)), (1, ("waiting", "engine_error")))
        self.assertEqual(self.w.sql("SELECT code, at FROM t_plan"), [("error_retry", T0 + 7777)])
        self.assertEqual(self.w.news(goal), [("goal.blocked", "blocked:engine_error:1")])
        self.assertEqual(os.listdir(self.w.goal(goal)["output_root"]), [])
        self.w.clock += 7777
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")

    def test_lam_s8_the_last_failure_is_final(self):
        goal = self.ready()
        self.w.pulse.retry_in, self.w.answers = None, [""]
        self.w.wake(goal)
        self.assertEqual(self.state(goal), ("waiting", "stalled"))
        data = json.loads(self.w.sql("SELECT data FROM t_news")[0][0])
        self.assertEqual((data["code"], data["final"], data["revision"]), ("empty_output", True, 1))

    def test_lam_s4_an_engine_that_is_not_ready_costs_nothing(self):
        goal = self.ready()
        self.w.available = False
        self.assertEqual(self.w.wake(goal)["error"], "engine_unavailable")
        self.assertEqual((self.calls(goal), self.state(goal)), (0, ("waiting", "engine_unavailable")))

    def test_lam_L3_23_no_workspace_no_call(self):
        goal = self.ready()
        self.w.put("Naota", "in the way")
        self.assertEqual(self.w.wake(goal)["error"], "output_scope")
        self.assertEqual((self.calls(goal), self.w.prompts, self.state(goal)),
                         (0, [], ("blocked", "prepare_error")))

    def test_lam_L3_25_a_store_error_before_the_call(self):
        goal = self.ready()
        reasons = self.w.sql("SELECT id, state FROM t_reasons")
        self.w.break_open = True
        self.assertEqual(self.w.wake(goal)["error"], "prepare_error")
        self.assertEqual((self.calls(goal), self.actions(goal), self.w.prompts), (0, [], []))
        self.assertEqual(self.w.sql("SELECT id, state FROM t_reasons"), reasons)
        self.assertEqual(self.w.sql("SELECT code, at FROM t_plan"), [("prepare_recheck", T0 + 600)])
        self.w.break_open, self.w.answers = False, [GOOD]
        self.w.feel(goal, "goal_fit_confirmed")                  # a new word is tried at once
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")

    def test_lam_L3_25_an_error_after_opening_returns_the_call(self):
        goal = self.ready()
        broken = self.w.app.work.calling

        def fail(*args):
            raise sqlite3.OperationalError("disk I/O error")
        self.w.app.work.calling = fail
        self.assertEqual(self.w.wake(goal)["error"], "prepare_error")
        status, receipt, intent = self.actions(goal)[0]
        self.assertEqual((status, json.loads(receipt)["error_code"], json.loads(intent)["refunded"]),
                         ("cancelled", "not_run", True))
        self.assertEqual((self.calls(goal), self.w.prompts), (0, []))
        give_back = self.w.app.work.give_back
        self.w.app.work.give_back = fail                         # even returning it fails
        self.w.clock += 600
        with self.assertRaises(sqlite3.OperationalError):
            self.w.wake(goal)
        self.assertEqual(self.calls(goal), 1)
        self.w.app.work.calling, self.w.app.work.give_back = broken, give_back
        self.w.answers = [GOOD]
        self.w.boot()
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual(self.calls(goal), 1)

    def test_lam_s8_closed_actions_stay_closed(self):
        goal = self.ready()
        work, action_id = self.w.app.work, None
        action_id = work.open(self.w.goal(goal), 1, [], "m")
        with self.w.write() as conn:
            self.assertTrue(work.give_back(conn, goal, action_id, "x"))
            self.assertFalse(work.give_back(conn, goal, action_id, "x"))
            self.assertFalse(work.finish(conn, goal, action_id, "succeeded", {}))
        self.assertFalse(work.calling(goal, action_id, "me"))
        self.assertEqual((self.calls(goal), self.actions(goal)[0][0]), (0, "cancelled"))


class Cancelling(Wakes):
    def cancel(self, goal, when, times=1):
        """Cancel the wake when `when` is reached; it must still settle its books."""
        async def main():
            reached = asyncio.Event()
            loop = asyncio.get_running_loop()
            when(lambda: loop.call_soon_threadsafe(reached.set))
            task = asyncio.ensure_future(self.w.app.wake(goal["id"]))
            await asyncio.wait_for(reached.wait(), 5)
            for _ in range(times):
                task.cancel()
                await asyncio.sleep(0)
            with self.assertRaises(asyncio.CancelledError):
                await task
        asyncio.run(main())
        self.assertEqual(set(self.w.sql("SELECT lease_owner FROM goals")), {(None,)})

    def slow(self, name, part):
        """Make one blocking step report itself and take a moment."""
        real = getattr(part, name)

        def when(tell):
            def step(*args, **more):
                tell()
                time.sleep(0.05)
                return real(*args, **more)
            setattr(part, name, step)
        return when

    def test_lam_L3_24_before_the_model(self):
        for name in ("open", "calling"):
            goal = self.ready(text="report %s please" % name)
            before = self.w.sql("SELECT state FROM t_reasons WHERE goal_id = ?", goal["id"])
            real = getattr(self.w.app.work, name)
            self.cancel(goal, self.slow(name, self.w.app.work), times=3)
            setattr(self.w.app.work, name, real)
            self.assertEqual((self.calls(goal), self.w.prompts), (0, []))
            self.assertEqual(self.actions(goal)[0][0], "cancelled")
            self.assertEqual(self.w.sql("SELECT state FROM t_reasons WHERE goal_id = ?", goal["id"]), before)

    def test_lam_L3_24_while_the_model_runs(self):
        goal = self.ready()

        def when(tell):
            async def forever():
                tell()
                await asyncio.sleep(60)
            self.w.answers = [forever]
        self.cancel(goal, when, times=2)
        status, receipt, _ = self.actions(goal)[0]
        self.assertEqual((status, json.loads(receipt)["error_code"], self.calls(goal)),
                         ("failed", "cancelled", 1))
        self.assertEqual(self.w.sql("SELECT code FROM t_plan"), [("error_retry",)])

    def test_lam_L3_24_while_saving(self):
        goal = self.ready()
        self.w.answers, save = [GOOD], self.w.app.work.save
        self.cancel(goal, self.slow("save", self.w.app.work))
        self.w.app.work.save = save
        status, receipt, _ = self.actions(goal)[0]
        self.assertEqual((status, json.loads(receipt)["output_ref"][:4], self.calls(goal)),
                         ("succeeded", "act_", 1))
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual(self.calls(goal), 1)

    def test_lam_L3_24_saving_fails_while_cancelled(self):
        goal = self.ready()

        def when(tell):
            def save(*args):
                tell()
                time.sleep(0.05)
                raise OSError("disk full")
            self.w.app.work.save = save
        self.cancel(goal, when)
        self.assertEqual(json.loads(self.actions(goal)[0][1])["error_code"], "write_failed")

    def test_lam_L3_24_while_publishing(self):
        goal = self.ready()
        self.w.answers = [GOOD]
        self.cancel(goal, self.slow("publish", self.w.scope))
        self.assertEqual((self.calls(goal), self.actions(goal)[0][0], len(self.actions(goal))),
                         (1, "succeeded", 1))
        self.assertEqual(self.w.goal(goal)["status"], "succeeded")


class Restarting(Wakes):
    def left(self, goal, intent, output=None, kind="work"):
        """An action a dead process left running."""
        with self.w.write() as conn:
            insert(conn, "actions", id="act_dead01", goal_id=goal["id"], revision=goal["revision"],
                   kind=kind, seq=1, status="running", lease_until=T0 - 1, intent_json=json.dumps(intent),
                   created_at=T0 - 700, updated_at=T0 - 700)
            conn.execute("UPDATE goals SET calls_used = 1, run_state = 'running', lease_owner = 'dead', "
                         "lease_until = ? WHERE id = ?", (T0 + 10, goal["id"]))
        if output:
            os.makedirs(goal["output_root"], exist_ok=True)
            with open(os.path.join(goal["output_root"], "act_dead01.md"), "wb") as out:
                out.write(output.encode())

    def test_lam_L3_37_the_lease(self):
        goal = self.ready()
        self.left(goal, {})
        plan = self.w.sql("SELECT * FROM t_plan"), self.w.sql("SELECT * FROM t_reasons")
        self.assertEqual(self.w.wake(goal)["decision"], "busy")
        self.assertEqual((self.w.sql("SELECT * FROM t_plan"), self.w.sql("SELECT * FROM t_reasons")), plan)
        self.w.clock += 11
        self.assertEqual(self.w.wake(goal)["error"], "interrupted")
        from goal_engine import RUN_SECONDS, STOP_SECONDS
        from goal_work import LEASE
        self.assertGreater(LEASE, RUN_SECONDS + STOP_SECONDS)

    def test_lam_s8_a_long_trial_extends_its_own_lease(self):
        goal, work = self.ready(), self.w.app.work
        self.assertFalse(work.extend(goal["id"], 5000))
        self.assertTrue(work.take(goal["id"], self.w.ports.process_mark + ":1"))
        self.assertTrue(work.extend(goal["id"], 5000))
        self.w.clock += 4000
        self.assertFalse(work.take(goal["id"], "other:1"))
        self.w.clock += 1000
        self.assertTrue(work.take(goal["id"], "other:1"))

    def test_lam_L3_36_what_a_left_action_means(self):
        for intent, status, calls, prompts in (
                ({"engine_mark": 1, "engine_at": 5}, "failed", 1, 0), ({}, "failed", 1, 0),
                ({"engine_mark": 1}, "cancelled", 1, 1)):      # returned, then one new call
            self.setUp()
            goal = self.ready()
            self.left(goal, intent)
            self.w.clock += 11
            self.w.answers = [WEAK]
            self.w.wake(goal)
            self.assertEqual((self.actions(goal)[0][0], self.calls(goal), len(self.w.prompts)),
                             (status, calls, prompts))

    def test_lam_L3_39_a_finished_output_is_used_without_a_new_call(self):
        goal = self.ready()
        self.left(goal, {"engine_mark": 1, "engine_at": 5}, GOOD + "\n")
        self.w.clock += 11
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        receipt = json.loads(self.actions(goal)[0][1])
        self.assertTrue(receipt["reconciled"])
        self.assertEqual((self.calls(goal), self.w.prompts), (1, []))

    def test_lam_L3_39_a_recovered_output_still_passes_the_gates_and_is_published(self):
        goal = self.ready()
        self.left(goal, {"engine_mark": 1, "engine_at": 5}, GOOD + "\n")
        self.w.clock += 11
        self.w.app.owner._pause(self.w.goal(goal), {}, "owner:owner")
        self.assertEqual(self.w.wake(goal)["why"], "paused")
        self.assertEqual(self.w.file_sha("out/report.md"), "")
        self.w.do(goal, "resume")
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual((self.w.text("out/report.md"), self.w.prompts), (GOOD + "\n", []))

    def test_lam_L3_38_actions_of_other_units_go_to_them(self):
        for kind in ("publish", "trial", "review"):
            self.setUp()
            goal = self.ready()
            self.left(goal, {}, kind=kind)
            self.w.clock += 11
            self.w.wake(goal)
            self.assertIn((kind, "act_dead01"), self.w.recovered)
            self.assertEqual(self.actions(goal)[0][0], "running")


class Drifting(Wakes):
    def published(self, answer=WEAK):
        goal = self.ready()
        self.w.answers = [answer]
        self.w.wake(goal)
        self.w.clock += 60
        return goal

    def test_lam_s7_L3_42_43_44_the_owner_edited_the_file(self):
        goal = self.published()
        full = os.path.join(self.w.brain, "out", "report.md")
        stat = os.stat(full)
        self.w.put("out/report.md", WEAK.replace("yet", "YET") + "\n")
        os.utime(full, (stat.st_atime, stat.st_mtime))            # same size, same time
        base = self.w.sql("SELECT sha FROM t_base")
        self.w.feel(goal, "goal_fit_confirmed", comment="try again")
        self.assertEqual(self.w.wake(goal)["why"], "source_drift")
        self.assertEqual(self.state(goal), ("waiting", "source_drift"))
        sha = self.w.file_sha("out/report.md")
        self.assertEqual(self.w.news(goal), [("goal.publish_conflict",
                                              "publish_conflict:out/report.md:" + sha[:16])])
        self.assertEqual(self.w.card(goal)["source_drift"], {"path": "out/report.md", "since": T0 + 60})
        self.assertEqual(self.w.sql("SELECT sha FROM t_base"), base)
        at, = self.w.sql("SELECT at FROM t_plan WHERE code = 'drift_recheck'")[0]
        self.assertEqual(at, T0 + 60 + 600)
        self.w.clock = at
        self.w.put("out/report.md", WEAK + "\n")                  # put back
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertEqual(len(self.w.prompts), 2)

    def test_lam_s7_an_edit_that_still_meets_the_goal_is_fine(self):
        goal = self.published()
        self.w.put("out/report.md", "Revenue, written by the owner")
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")

    def test_lam_s7_a_deleted_file_is_put_back(self):
        goal = self.published()
        os.unlink(os.path.join(self.w.brain, "out", "report.md"))
        self.w.pulse.OPENS = ()
        self.w.wake(goal)
        self.assertEqual((self.w.text("out/report.md"), len(self.w.prompts)), (WEAK + "\n", 1))

    def test_lam_s7_a_deleted_file_that_cannot_be_put_back(self):
        goal = self.published()
        os.unlink(os.path.join(self.w.brain, "out", "report.md"))
        self.w.sql("DELETE FROM t_subs")
        self.assertEqual(self.w.wake(goal)["why"], "source_drift")
        self.assertEqual(self.w.news(goal)[-1][1], "publish_conflict:out/report.md:missing")
        self.assertEqual(self.w.sql("SELECT sha256 FROM source_observations"), [("missing",)])

    def test_lam_L3_45_a_file_that_was_there_before(self):
        self.w.put("out/report.md", "the owner's own notes")
        goal = self.ready()
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["why"], "source_drift")
        data = json.loads(self.w.sql("SELECT data FROM t_news")[0][0])
        self.assertEqual((data["had_baseline"], data["drift"]), (False, "existing"))
        self.assertEqual(self.w.text("out/report.md"), "the owner's own notes")

    def test_lam_s7_looks_get_rarer(self):
        self.assertEqual([goal_step.drift_delay(a) for a in (0, 600, 5000, 10 ** 7)],
                         [600, 600, 5000, 86400])


    def refused_once(self):
        """The first publish met the owner's own file; the pulse then opens work at every look."""
        self.w.put("out/report.md", "the owner's own notes")
        goal = self.ready()
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(goal)["why"], "source_drift")
        self.w.sql("UPDATE t_subs SET state = 'conflict'")
        self.w.pulse.OPENS += ("drift_recheck", "agent_recheck", "agent_enabled")
        return goal

    def next_look(self, goal):
        self.w.clock, = self.w.sql("SELECT MAX(at) FROM t_plan")[0]
        return self.w.wake(goal)

    def test_N3_the_same_foreign_file_opens_no_more_turns(self):
        goal, waits = self.refused_once(), []
        for _ in range(4):
            self.assertEqual(self.next_look(goal)["why"], "source_drift")
            self.assertEqual(self.state(goal), ("waiting", "source_drift"))
            waits.append(self.w.sql("SELECT MAX(at) FROM t_plan")[0][0] - self.w.clock)
        self.assertEqual(waits, sorted(waits))
        self.assertGreater(waits[-1], waits[0])
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]      # off and on changes nothing
        self.w.wake(goal)
        self.w.switch.agents[(self.w.brain, "ann")] = ["", 1]
        self.assertEqual(self.next_look(goal)["why"], "source_drift")
        self.assertEqual((len(self.w.prompts), self.calls(goal), len(self.w.news(goal))), (1, 1, 1))

    def test_N3_what_ends_it(self):
        def feedback(goal):
            self.w.feel(goal, "goal_fit_confirmed", comment="try again")

        def revise(goal):
            self.w.do(goal, "drop_directive", expected_revision=1, field="constraint", key="short")

        def edit(goal):
            self.w.put("out/report.md", "other notes")

        def delete(goal):
            os.unlink(os.path.join(self.w.brain, "out", "report.md"))
        for change, news in ((feedback, 1), (revise, 1), (edit, 2), (delete, 1)):
            self.setUp()
            make = self.ready
            self.ready = lambda **args: make(constraints=["short"], **args)
            goal = self.refused_once()
            change(goal)
            self.w.answers = [GOOD]
            self.next_look(goal)
            self.assertEqual((len(self.w.prompts), len(self.w.news(goal))),
                             (2, news + (change is delete)), change.__name__)
            if change is not delete:
                self.assertEqual(self.next_look(goal)["why"], "source_drift")      # refused again: still
                self.assertEqual(len(self.w.prompts), 2)
        goal = self.refused_once()
        self.w.put("out/report.md", "Revenue by the owner")
        self.assertEqual(self.next_look(goal)["decision"], "succeeded")

    def test_N3_the_owner_is_not_asked_to_approve_their_own_file(self):
        self.w.put("out/report.md", "Revenue by the owner")
        goal = self.ready(criteria=[check(path="out/report.md", must_contain="Revenue"), ask_owner()])
        self.w.answers = [GOOD]
        self.w.wake(goal)
        self.w.sql("UPDATE t_subs SET state = 'conflict'")
        self.assertEqual(self.next_look(goal)["why"], "source_drift")


class OwnerWaits(Wakes):
    def test_N2_a_look_that_opens_nothing_leaves_the_block_alone(self):
        for reason in ("engine_blocked", "engine_build", "budget"):
            goal = self.ready(text="report %s please" % reason)
            self.w.sql("UPDATE goals SET run_state = 'blocked', block_reason = ?, updated_at = ? "
                       "WHERE id = ?", reason, T0 - 50, goal["id"])
            decide = self.w.pulse.decide
            for action in ("none", "exhausted"):
                self.w.pulse.decide = lambda *a: {"action": action, "why": "nothing new"}
                self.w.wake(goal)
            self.w.pulse.decide = decide
            if reason != "budget":                   # it tried, and the engine is still not usable
                self.w.engines.broken = "no tools"
                self.w.wake(goal)
                self.w.engines.broken = None
            self.assertEqual(self.state(goal), ("blocked", reason))
            self.assertEqual(self.w.goal(goal)["updated_at"], T0 - 50)
            self.assertEqual(self.w.news(goal), [])
            self.assertEqual((self.w.prompts, self.w.outcomes), ([], []))

    def test_N2_an_assistant_switched_off_and_on(self):
        goal = self.ready()
        self.w.engines.broken = "no tools"
        self.w.wake(goal)
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        self.w.wake(goal)
        self.assertEqual(self.state(goal), ("blocked", "agent_off"))
        self.w.switch.agents[(self.w.brain, "ann")] = ["", 1]
        self.w.pulse.decide = lambda *a: {"action": "none"}
        self.w.wake(goal)
        self.assertEqual(self.state(goal), ("blocked", "engine_blocked"))
        self.assertEqual(len(self.w.news(goal)), 1)

    def test_N2_something_new_still_moves_it(self):
        goal = self.ready()
        self.w.sql("UPDATE goals SET run_state = 'blocked', block_reason = 'budget'")
        self.w.put("out/report.md", "Revenue")
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")

    def test_N5_a_reason_born_during_the_trial_survives_it(self):
        goal = self.ready()
        self.w.feel(goal, "goal_fit_confirmed")

        def follow_up():
            with self.w.write() as conn:
                self.w.pulse.add_reason(conn, goal["id"], self.w.brain, "method_followup", "t1",
                                        self.w.clock, 1)
        self.w.method.trial, self.w.method.during_trial = True, follow_up
        self.w.wake(goal)
        self.assertEqual(self.w.sql("SELECT code FROM t_reasons WHERE state = 'waiting' AND "
                                     "at <= ?", self.w.clock),
                         [("method_followup",)])
        self.w.method.trial, self.w.answers = False, [GOOD]
        self.w.pulse.OPENS += ("method_followup",)
        self.assertEqual(self.w.wake(goal)["decision"], "succeeded")
        self.assertIn("method_followup", json.loads(self.actions(goal)[0][2])["wake_reasons"])

    def test_N6_waiting_for_the_owner_plans_nothing(self):
        human = [check(path="a.md", must_contain="Revenue"), ask_owner()]
        for reason, args, retry in (("human_confirmation", {"criteria": human}, 60),
                                    ("discovery_done", {"understanding": ""}, 60), ("stalled", {}, None)):
            self.setUp()
            self.w.put("hd.md", "x")
            goal = self.ready(guards=[check("contract", path="hd.md")], **args)
            with self.w.write() as conn:
                for code in ("retry_not_met", "review"):
                    self.w.pulse.schedule(conn, goal, code, T0 + 9999)
            self.w.pulse.retry_in = retry
            self.w.answers = [WEAK if reason == "stalled" else GOOD]
            self.w.wake(goal)
            self.assertEqual(self.state(goal), ("waiting", reason))
            self.assertTrue(self.w.called("rest", goal))
            self.assertIsNone(self.w.card(goal)["next_wake"])
            self.assertEqual(len(self.w.sql("SELECT * FROM t_watch")), 1)


class Loads(Wakes):
    def test_lam_L3_41_other_goals_add_no_queries(self):
        def queries():
            goal = self.ready(text="one more report please")
            self.w.answers, self.w.traced = [GOOD], []
            self.w.wake(goal)
            count, self.w.traced = len(self.w.traced), None
            os.unlink(os.path.join(self.w.brain, "out", "report.md"))
            return count
        alone = queries()
        for n in range(30):
            self.ready(text="extra report %d" % n)
        self.assertEqual(queries(), alone)

    def test_lam_L3_40_the_event_loop_stays_free(self):
        big = "Revenue words " * 75_000                            # about 1 MB each
        for n in range(3):
            self.w.put("big%d.md" % n, big)
        goal = self.ready(criteria=[check(path="big%d.md" % n, must_contain="Revenue") for n in range(3)])
        real = self.w.evidence.put

        def slow(*args):
            time.sleep(0.2)
            return real(*args)
        self.w.evidence.put = slow

        async def main():
            worst, done = 0.0, asyncio.ensure_future(self.w.app.wake(goal["id"]))
            while not done.done():
                began = time.perf_counter()
                await asyncio.sleep(0.005)
                worst = max(worst, time.perf_counter() - began - 0.005)
            return worst, done.result()
        worst, got = asyncio.run(main())
        self.assertEqual(got["decision"], "succeeded")
        self.assertLess(worst, 0.05)


if __name__ == "__main__":
    unittest.main()
