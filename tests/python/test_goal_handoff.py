"""lam-muc-tieu section 5: taking over the file the assistant wrote in the chat turn."""
import json
import os
import unittest

from _goal_fakes import T0, Case, check

GOOD = "Revenue\n10"
REF = "msg:s1:1"


class Chat(Case):
    def setUp(self):
        super().setUp()
        self.n = 0
        self.goal = self.w.make(end=False)

    def call(self, name, _error=False, _answer=True, _id=None, **given):
        self.n += 1
        self.w.app.see_tool(self.w.brain, REF, {"type": "tool_call", "id": "t%d" % self.n, "name": name,
                                                "input": given})
        if _answer:
            self.w.app.see_tool(self.w.brain, REF, {
                "type": "tool_result", "tool_use_id": _id or "t%d" % self.n, "is_error": _error})

    def write(self, text=GOOD, path="out/report.md", disk=True, **more):
        full = os.path.join(self.w.brain, path)
        if disk:
            self.w.put(path, text)
        self.call("Write", file_path=full, content=text, **more)

    def finish(self):
        return self.w.app.handoff.finish(self.goal["id"], REF)

    def adopted(self):
        return len(self.w.sql("SELECT * FROM goal_events WHERE kind = 'artifact_adopted'"))

    def test_lam_L3_26_a_certain_write_is_taken_once(self):
        self.write()
        self.w.put("out/report.md", GOOD.replace("\n", "\r\n"))       # other line ends are the same text
        self.assertEqual(self.finish(), "adopted")
        self.assertEqual(self.finish(), "not_this_turn")
        self.assertEqual(self.adopted(), 1)
        payload, = self.w.sql("SELECT payload_json FROM goal_events WHERE kind = 'artifact_adopted'")[0]
        self.assertEqual(set(json.loads(payload)), {"path", "sha256", "evidence_id"})
        self.assertEqual(self.w.sql("SELECT kind FROM evidence_links"), [("chat_output",)])
        self.assertEqual(self.w.sql("SELECT status FROM handoffs"), [("done",)])
        self.assertIn(("handoff_done", T0), self.w.sql("SELECT code, at FROM t_reasons"))
        self.w.end_turn()
        got = self.w.wake(self.goal)
        self.assertEqual((got["decision"], self.w.prompts), ("succeeded", []))

    def test_lam_L3_27_failed_or_unanswered_writes(self):
        self.write(_error=True)
        self.assertEqual(self.finish(), "not_certain")
        self.setUp()
        self.write(_answer=False)
        self.assertEqual(self.finish(), "not_certain")
        self.setUp()
        self.write(_id="another")
        self.assertEqual(self.finish(), "not_certain")

    def test_lam_L3_28_anything_uncertain_afterwards(self):
        for name in ("Bash", "Edit", "mcp__abc__Write", "mcp__abc__Read", "mcp__abc__naota_read_file",
                     "naota_read_file", "read"):
            self.setUp()
            self.write()
            self.call(name, command="ls")
            self.assertEqual(self.finish(), "not_certain", name)
            self.assertEqual(self.adopted(), 0)

    def test_lam_L3_28_a_command_still_running_beside_the_write(self):
        self.call("Bash", _answer=False, command="sleep 1; rm x")
        self.write()
        self.assertEqual(self.finish(), "not_certain")
        self.setUp()
        self.write(_answer=False)
        self.call("Bash", command="ls")
        self.w.app.see_tool(self.w.brain, REF, {"type": "tool_result", "tool_use_id": "t%d" % (self.n - 1)})
        self.assertEqual(self.finish(), "not_certain")

    def test_lam_L3_29_background_work_spoils_the_whole_turn(self):
        for name, given in (("Task", {}), ("Agent", {}), ("Bash", {"run_in_background": True})):
            for first in (True, False):
                self.setUp()
                if first:
                    self.call(name, **given)
                self.write()
                if not first:
                    self.call(name, **given)
                self.assertEqual(self.finish(), "background_work")

    def test_lam_L3_30_commands_before_and_reading_after(self):
        self.call("Bash", command="ls")
        self.write()
        self.call("Read", file_path="x")
        self.call("mcp__naota-plugins__naota_goal", op="list")
        self.call("mcp__naota__naota_read_file", path="x")
        self.write("other", "notes.md")
        self.assertEqual(self.finish(), "adopted")

    def test_lam_L3_31_the_second_write_fails(self):
        self.write()
        self.write("newer", disk=False, _error=True)
        self.assertEqual(self.finish(), "adopted")
        self.setUp()
        self.write("older")
        self.write(GOOD)
        self.assertEqual(self.finish(), "adopted")

    def test_lam_L3_32_not_the_right_file(self):
        self.write()
        self.w.put("out/report.md", GOOD + "!")
        self.assertEqual(self.finish(), "file_changed")
        self.setUp()
        self.w.put("out/report.md", GOOD)
        self.write(path="../elsewhere.md")
        self.assertEqual(self.finish(), "not_certain")
        self.setUp()
        self.write()
        self.assertEqual(self.w.app.writes.written(self.w.brain, "msg:s1:9", "out/report.md"),
                         ("", "no_write"))
        self.assertEqual(self.w.app.handoff.finish(self.goal["id"], "msg:s1:9"), "not_this_turn")

    def test_lam_L3_33_the_goal_may_not_act(self):
        def off():
            self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]

        def flipped():
            self.w.switch.agents[(self.w.brain, "ann")] = ["", 2]

        def full_disk():
            self.w.evidence.broken = True

        def no_grant():
            self.w.sql("UPDATE t_scope SET status = 'grant_missing'")
        for spoil, code in ((off, "agent_off"), (flipped, "agent_changed"), (full_disk, "no_evidence"),
                            (no_grant, "grant_missing"), (lambda: self.w.do(self.goal, "pause"), "paused")):
            self.setUp()
            self.write()
            spoil()
            self.assertEqual(self.finish(), code)
            self.assertEqual((self.adopted(), self.w.sql("SELECT * FROM t_base")), (0, []))
            self.assertEqual(self.w.sql("SELECT status FROM handoffs"), [("done",)])
        self.setUp()
        self.write()
        self.w.say("another turn")
        self.w.app.tool({"op": "update", "goal_id": self.goal["id"], "expected_revision": 1,
                         "understanding": "new"})
        self.assertEqual(self.finish(), "not_this_turn")

    def test_lam_L3_34_a_restart_in_the_middle(self):
        self.write()
        self.w.boot()
        self.assertEqual(self.finish(), "not_this_turn")
        self.assertEqual(self.w.app.writes.written(self.w.brain, REF, "out/report.md")[1], "no_write")

    def test_lam_L3_35_submissions_of_the_turn(self):
        self.w.sql("INSERT INTO t_subs VALUES ('s1', ?, 1, 'Revenue 11', 'ready', ?)", self.goal["id"], REF)
        self.write()
        self.call("mcp__naota-plugins__naota_submit_deliverable", path="out/report.md")
        self.assertEqual(self.finish(), "submission_published")
        self.assertEqual((self.adopted(), self.w.text("out/report.md")), (1, "Revenue 11"))
        self.setUp()
        self.w.scope.fail = "conflict"
        self.w.sql("INSERT INTO t_subs VALUES ('s1', ?, 1, 'Revenue 11', 'ready', ?)", self.goal["id"], REF)
        self.assertEqual(self.finish(), "submission_conflict")

    def test_lam_L3_35_nothing_to_take(self):
        self.assertEqual(self.finish(), "no_write")
        self.assertIn(("handoff_done", T0), self.w.sql("SELECT code, at FROM t_reasons"))
        self.assertEqual(self.w.app.handoff.finish("g_none", REF), "no_goal")
        self.w.say("a summary")
        self.goal = None
        self.w.app.tool({"op": "create", "understanding": "x", "relevant_quote": "summary",
                         "criteria": [check(min_chars=5)], "horizon": {"kind": "maintain"}})
        goal_id, = self.w.sql("SELECT id FROM goals ORDER BY rowid DESC")[0]
        self.assertEqual(self.w.app.handoff.finish(goal_id, "msg:s1:%d" % self.w.message_id), "released")

    def test_lam_s5_an_adopted_version_that_is_not_enough_is_improved(self):
        self.write("Draft without numbers")
        self.assertEqual(self.finish(), "adopted")
        self.w.end_turn()
        self.assertEqual(self.w.wake(self.goal)["decision"], "looked")
        self.assertFalse(self.w.situations[0]["first_time"])        # the chat version was the first try
        self.w.feel(self.goal, "goal_fit_confirmed")
        self.w.answers = [GOOD]
        self.assertEqual(self.w.wake(self.goal)["decision"], "succeeded")
        self.assertIn("Draft without numbers", self.w.prompts[0])

    def test_lam_s5_memory_of_dead_turns_is_let_go(self):
        self.write()
        self.w.alive.clear()
        self.w.alive.add("msg:s1:2")
        self.w.app.see_tool(self.w.brain, "msg:s1:2", {"type": "tool_call", "id": "x", "name": "Read"})
        self.assertEqual(list(self.w.app.writes._turns), [(self.w.brain, "msg:s1:2")])


if __name__ == "__main__":
    unittest.main()
