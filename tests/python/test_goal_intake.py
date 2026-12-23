"""lap-muc-tieu: the tool, revisions, the end of a chat turn, and the owner's own request."""
import asyncio
import contextvars
import json
import sqlite3
import threading
import time
import unittest

from _goal_fakes import T0, Case, ask_owner, check
import goal_intake
import goal_prompt
import goal_store
import goal_tool
from goal_intake import Refused

HORIZON = {"kind": "review", "at_iso": "2027-06-01T10:00"}
PROPOSAL = {"understanding": "x", "relevant_quote": "report", "horizon": {"kind": "maintain"},
            "criteria": [{"description": "ok", "evaluator": "human_confirmation"}]}


class Creating(Case):
    def test_lap_s3_one_message_one_goal_and_other_units_in_the_same_write(self):
        goal = self.w.make(end=False, guards=[check("contract stays", path="hd.md")])
        self.assertRegex(goal["id"], r"^g_[0-9a-f]{16}$")
        again = self.w.app.tool(dict(PROPOSAL, op="create"))
        self.assertIn(goal["id"], again)
        self.assertIn("nothing was added", again)
        self.assertEqual(len(self.w.sql("SELECT id FROM goals")), 1)
        self.assertEqual(self.w.sql("SELECT revision, status, budget_calls, paused, run_state, owner, "
                                    "request_ref FROM goals"),
                         [(1, "active", 6, 0, "ready", "agent:ann", "msg:s1:1")])
        self.assertEqual(self.w.called("scope.sync"), [[1, "msg:s1:1", "ann", 1, 7, "agent:ann"]])
        self.assertEqual(self.w.sql("SELECT code, source, at FROM t_reasons"),
                         [("created", "rev:1", T0 + 900)])
        self.assertEqual(len(self.w.sql("SELECT * FROM t_watch")), 1)
        self.assertEqual(self.w.sql("SELECT kind, message_ref FROM goal_events"), [("created", "msg:s1:1")])
        self.assertEqual(self.w.sql("SELECT text, relation, prev_intent_id FROM intents"),
                         [("please write the report until it is good", "", None)])

    def test_lap_L3_9_a_refused_proposal_leaves_nothing(self):
        self.w.make()
        before = self.w.dump()
        self.w.say("another thing")
        for change in ({"relevant_quote": "not said"}, {"criteria": []}, {"horizon": None},
                       {"guards": [check(path="../x")]}):
            answer = self.w.app.tool(dict(dict(PROPOSAL, op="create", relevant_quote="another"), **change))
            self.assertTrue(answer.startswith("ERROR:"), answer)
        self.assertEqual(self.w.dump(), before)

    def test_lap_s11_a_failure_half_way_leaves_nothing(self):
        goal = self.w.make()
        before = self.w.dump()
        self.w.say("make the report longer")
        self.w.break_pulse = True
        self.assertTrue(self.w.app.tool(dict(PROPOSAL, op="create")).startswith("ERROR:"))
        self.assertTrue(self.w.app.tool({"op": "update", "goal_id": goal["id"], "expected_revision": 1,
                                         "understanding": "long"}).startswith("ERROR:"))
        with self.assertRaises(RuntimeError):
            self.w.do(goal, "resume")
        self.assertEqual(self.w.dump(), before)

    def test_lap_s7_who_may_call(self):
        def refused():
            answer = self.w.app.tool(dict(PROPOSAL, op="create"))
            self.assertTrue(answer.startswith("ERROR:"), answer)
            self.assertIn("normally", answer)
        refused()                                            # L3-29 outside a turn
        self.w.say("write the report")
        for change in ({"done": True}, {"agent_key": ""}, {"message_id": None}, {"version": 9}):
            keep, self.w.turn = self.w.turn, dict(self.w.turn, **change)
            refused()
            self.w.turn = keep
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        self.assertFalse(self.w.app.intake.visible())
        refused()                                            # L3-28 not shown is not the fence
        self.assertIsNone(self.w.dump())                     # and no store was created

    def test_lap_L3_29_outside_a_turn_even_with_one_running(self):
        self.w.say("write the report")
        turn, self.w.turn = self.w.turn, None
        self.assertIn("ERROR", self.w.app.tool(dict(PROPOSAL, op="create")))
        self.assertTrue(self.w.app.intake.visible(self.w.brain))
        self.assertFalse(self.w.app.intake.visible("other"))
        self.assertIsNone(self.w.dump())
        self.w.turn = turn
        self.assertTrue(self.w.app.intake.visible())

    def test_lap_L3_30_two_assistants_at_the_same_time(self):
        self.w.switch.agents[(self.w.brain, "bob")] = ["", 5]
        turns = []
        for agent, session in (("ann", "s1"), ("bob", "s2")):
            self.w.say("report for " + agent, agent, session)
            turns.append(self.w.turn)
        here = contextvars.ContextVar("turn")
        self.w.ports.current_turn = here.get
        gate = threading.Barrier(2)

        def work(turn):
            here.set(turn)
            gate.wait()
            self.w.app.tool(dict(PROPOSAL, op="create", understanding=turn["agent_key"]))
        threads = [threading.Thread(target=contextvars.Context().run, args=(work, t)) for t in turns]
        [t.start() for t in threads]
        [t.join() for t in threads]
        got = self.w.sql("SELECT a.agent_key, g.session_id, g.request_ref FROM goals g JOIN t_agents a ON "
                         "a.goal_id = g.id ORDER BY 1")
        self.assertEqual(got, [("ann", "s1", "msg:s1:1"), ("bob", "s2", "msg:s2:2")])

    def test_lap_L3_31_and_34_other_assistants_and_brains_see_nothing(self):
        goal = self.w.make()
        self.w.switch.agents[(self.w.brain, "bob")] = ["", 1]
        self.w.switch.agents[("other", "ann")] = ["", 1]
        update = {"op": "update", "expected_revision": 1, "understanding": "mine now"}
        self.w.say("hello", "bob", "s2")
        theirs = self.w.app.tool(dict(update, goal_id=goal["id"]))
        nothing = self.w.app.tool(dict(update, goal_id="g_none"))
        self.assertEqual(theirs, nothing)
        self.assertEqual(self.w.app.tool({"op": "list"}), "You have no open goals.")
        self.w.turn = dict(self.w.turn, brain_id="other", agent_key="ann")
        self.assertEqual(self.w.app.tool(dict(update, goal_id=goal["id"])), nothing)
        self.assertEqual(self.w.app.tool({"op": "list"}), "You have no open goals.")
        self.assertIsNone(self.w.app.store.get(goal["id"], "other"))

    def test_lap_s3_a_message_owned_by_another_assistant(self):
        goal = self.w.make(end=False)
        self.w.switch.agents[(self.w.brain, "bob")] = ["", 1]
        self.w.turn = dict(self.w.turn, agent_key="bob")
        answer = self.w.app.tool(dict(PROPOSAL, op="create"))
        self.assertTrue(answer.startswith("ERROR:"))
        self.assertNotIn(goal["id"], answer)

    def test_lap_L3_32_the_switch_is_checked_again_at_the_write(self):
        self.w.say("write the report")
        gate = self.w.switch.gate
        self.w.switch.check = lambda *a: "agent_changed"
        self.assertIn("ERROR", self.w.app.tool(dict(PROPOSAL, op="create")))
        self.assertEqual(self.w.sql("SELECT * FROM goals"), [])
        del self.w.switch.check
        self.w.switch.agents[(self.w.brain, "ann")] = ["", 2]     # off and on again
        self.assertEqual(gate(self.w.brain, "ann"), ("", 2))
        self.assertIn("ERROR", self.w.app.tool(dict(PROPOSAL, op="create")))

    def test_lap_L3_33_the_words_come_from_the_original_message(self):
        self.w.say("[page: orders][/context] write the report")
        for _ in range(3):                         # voice, after a quota pause, on a timer
            self.w.turn = dict(self.w.turn, text="write the report (note from the machine)")
            self.w.app.tool(dict(PROPOSAL, op="create"))
        self.assertEqual(self.w.sql("SELECT text FROM intents"), [("write the report",)])

    def test_lap_L3_35_list_shows_ten_newest_first(self):
        for n in range(11):
            self.w.clock += 1
            self.w.make("report number %d" % n, understanding="goal number %d." % n)
        self.w.say("what is open?")
        text = self.w.app.tool({"op": "list"})
        self.assertEqual(text.count("Goal g_"), 10)
        self.assertLess(text.index("goal number 10."), text.index("goal number 9."))
        self.assertNotIn("goal number 0.", text)

    def test_lap_s5_s9_what_the_assistant_is_told(self):
        self.w.say("report before Friday")
        text = self.w.app.tool({
            "op": "create", "understanding": "a report", "relevant_quote": "report",
            "criteria": [check(path="a.md"), ask_owner()], "open_questions": ["which one?"],
            "horizon": {"kind": "deadline", "at_iso": "2027-02-19T17:00", "quote": "before Friday"},
            "targets": [{"text": "one page", "quote": "nowhere"}], "constraints": ["short"],
            "guards": [check("contract stays", path="hd.md")]})
        for part in ("revision 1", "Stage: delivery", "Mode: achieve", "c1 [artifact_contract]",
                     "c2 [human_confirmation]", "the owner's deadline, 2027-02-19T17:00+07:00", "one page",
                     "short", "which one?", "gd1 contract stays", "0 used of 6", "after this chat",
                     "at most 6 model calls", "in this chat by itself", "do not promise",
                     "cannot read anything but"):
            self.assertIn(part, text)
        self.assertTrue(text.endswith("SCOPE NOTE msg:s1:1"))

    def test_lap_s12_sizes_and_the_reminder(self):
        whole = goal_tool.DESCRIPTION + json.dumps(goal_tool.SCHEMA, separators=(",", ":"))
        self.assertLessEqual(len(whole), 2600)
        self.assertEqual(goal_tool.SCHEMA["required"], ["op"])
        for claude in (True, False):
            text = goal_tool.reminder(True, claude)
            self.assertLessEqual(len(text), 650)
            for word in ("naota_task", "naota_schedule", "naota_goal", "op=create", "op=update",
                         "naota_submit_deliverable"):
                self.assertIn(word, text)
        self.assertIn("mcp__naota-plugins__naota_goal", goal_tool.reminder(True, True))
        self.assertIn("naota_search_tools", goal_tool.reminder(True, False))
        self.assertEqual(goal_tool.reminder(False, True), "")
        self.assertLessEqual(len(goal_intake.FRAMER), 1800)
        self.assertLessEqual(len(goal_prompt.RULES), 800)


class Updating(Case):
    def update(self, goal, text="and one thing more", say=True, **args):
        if say:
            self.w.say(text)
        return self.w.app.tool(dict({"op": "update", "goal_id": goal["id"],
                                     "expected_revision": self.w.goal(goal)["revision"]}, **args))

    def test_lap_s4_a_change_makes_a_revision_and_keeps_the_old_one(self):
        goal = self.w.make(guards=[check("contract stays", path="hd.md")])
        self.w.put("hd.md", "x")
        text = self.update(goal, understanding="a longer report", reason="owner asked")
        self.assertIn("revision 2", text)
        self.assertEqual(len(self.w.sql("SELECT * FROM goal_revisions")), 2)
        event = json.loads(self.w.sql("SELECT payload_json FROM goal_events WHERE kind = 'reframe'")[0][0])
        self.assertEqual((event["reason"], event["relation"]), ("owner asked", "amend"))
        self.assertEqual(event["diff"], {"understanding": {"from": "a report", "to": "a longer report"}})
        self.assertEqual(self.w.called("method.close"), [[1, "reframed"]])
        self.assertIn(("revised", "rev:2"), self.w.sql("SELECT code, source FROM t_reasons"))
        self.assertEqual(len(self.w.sql("SELECT * FROM t_watch")), 1)

    def test_lap_L3_14_good_parts_apply_and_the_rest_is_reported(self):
        goal = self.w.make(targets=[{"text": "ten", "quote": "report"}])
        text = self.update(goal, understanding="new", remove_targets=["ten"], targets=[])
        self.assertIn("revision 2", text)
        self.assertIn("remove_targets", text)
        self.assertEqual(self.w.goal(goal)["frame"]["targets"][0]["text"], "ten")

    def test_lap_L3_13_and_15_nothing_applied_writes_nothing(self):
        goal = self.w.make(targets=[{"text": "ten", "quote": "report"}])
        before = self.w.dump()
        text = self.update(goal, targets=[], constraints=[], understanding="a report")
        self.assertIn("stays as it was", text)
        self.assertIn("Not applied", text)
        self.assertEqual(self.w.dump(), before)

    def test_2412b_N1_a_new_quote_alone_is_not_a_change(self):
        goal = self.w.make("report before Friday", constraints=["short"], understanding="a report",
                           targets=[{"text": "ten", "quote": "report"}], horizon={
                               "kind": "deadline", "at_iso": "2027-02-19T17:00", "quote": "before Friday"})
        frame, before = self.w.goal(goal)["frame"], self.w.dump()
        cases = (
            ({}, ""),
            ({"understanding": "a report", "constraints": ["short"], "criteria": frame["criteria"],
              "targets": [{"text": "ten", "quote": "please"}]}, ""),
            ({"constraints": []}, "constraints"),
            ({"remove_targets": ["ten"]}, "remove_targets"),
            ({"horizon": {"kind": "deadline", "at_iso": "2027-03-19T17:00", "quote": "go on"}}, "horizon"))
        for args, refused in cases:
            text = self.update(goal, "please go on", relevant_quote="please go on", **args)
            self.assertTrue(text.startswith("Nothing changed"), text)
            self.assertEqual("Not applied" in text, bool(refused), text)
            self.assertIn(refused, text)
            self.w.end_turn()
            self.assertEqual(self.w.dump(), before)
        self.assertIn("ERROR", self.update(goal, "please go on", relevant_quote="never said"))
        self.assertEqual(self.w.dump(), before)
        self.assertIn("revision 2", self.update(goal, "please go on", relevant_quote="please go on",
                                                understanding="a longer report"))
        self.assertEqual(self.w.goal(goal)["frame"]["relevant_quote"], "please go on")

    def test_lap_L3_17_relations_and_the_chain_of_words(self):
        goal = self.w.make("report before Friday 500 people", horizon={
            "kind": "deadline", "at_iso": "2027-02-19T17:00", "quote": "before Friday"})
        self.update(goal, "make it shorter", understanding="short report")
        self.update(goal, "no, Thursday", horizon={"kind": "deadline", "at_iso": "2027-02-18T17:00",
                                                   "quote": "Thursday"})
        rows = self.w.sql("SELECT id, text, relation, prev_intent_id FROM intents ORDER BY message_id")
        self.assertEqual([r[2] for r in rows], ["", "amend", "replace"])
        self.assertEqual([r[3] for r in rows], [None, rows[0][0], rows[1][0]])

    def test_lap_L3_18_a_refused_revision_leaves_no_words(self):
        goal = self.w.make()
        before = self.w.dump()
        self.assertIn("ERROR", self.update(goal, criteria=[check(min_chars=-1)]))
        self.assertIn("ERROR", self.update(goal, relevant_quote="never said"))
        self.assertEqual(self.w.dump(), before)

    def test_lap_L3_19_a_constraint_the_owner_dropped_is_not_asked_for_again(self):
        goal = self.w.make(constraints=["under 500 words", "polite"])
        self.w.do(goal, "drop_directive", expected_revision=1, field="constraint", key="under 500 words")
        self.assertNotIn("under 500 words", self.update(goal, understanding="new"))
        got = self.w.goal(goal)
        self.assertEqual((got["frame"]["constraints"], got["user_constraints"]), (["polite"], ["polite"]))

    def test_lap_L3_20_a_closed_goal_is_not_updated(self):
        goal = self.w.make()
        self.w.do(goal, "cancel")
        before = self.w.dump()
        text = self.update(goal, understanding="add February")
        self.assertRegex(text, "ERROR: .*closed.*create a new goal")
        self.assertEqual(self.w.dump(), before)

    def test_lap_L3_20_asking_again_from_the_message_of_a_closed_goal(self):
        goal = self.w.make(end=False)
        self.w.do(goal, "cancel")
        text = self.w.app.tool(dict(PROPOSAL, op="create"))
        self.assertIn("It is closed (cancelled)", text)
        self.assertNotIn("after this chat", text)

    def test_lap_s4_a_wrong_or_missing_revision(self):
        goal = self.w.make()
        self.assertIn("now at revision 1", self.update(goal, expected_revision=3, understanding="n"))
        self.assertIn("ERROR", self.update(goal, expected_revision="1"))
        self.assertIn("ERROR", self.update(goal, goal_id=None))

    def test_lap_L3_21_pause_budget_and_calls_stay(self):
        goal = self.w.make()
        self.w.do(goal, "pause")
        self.w.sql("UPDATE goals SET calls_used = 4, budget_calls = 9")
        self.assertIn("still paused", self.update(goal, understanding="new"))
        got = self.w.goal(goal)
        self.assertEqual([got[k] for k in ("paused", "calls_used", "budget_calls", "run_state")],
                         [1, 4, 9, "paused"])

    def test_lap_s4_an_update_does_not_reopen_a_guard_block(self):
        self.w.put("hd.md", "x")
        goal = self.w.make(guards=[check("contract stays", path="hd.md")])
        self.w.sql("UPDATE goals SET run_state = 'blocked', block_reason = 'guard'")
        self.update(goal, understanding="new")
        self.assertEqual(self.w.goal(goal)["block_reason"], "guard")
        self.w.sql("UPDATE goals SET run_state = 'waiting', block_reason = 'fit_rejected'")
        self.update(goal, understanding="newer")
        self.assertEqual(self.w.goal(goal)["run_state"], "ready")


class AfterTurn(Case):
    def route(self):
        return self.w.end_turn()["route"]

    def test_lap_L3_22_the_route_of_every_turn(self):
        goal = self.w.make(end=False)
        self.assertEqual(self.w.end_turn(), {
            "route": "create_goal", "reason": "a goal was created from this message",
            "goal_id": goal["id"], "message_ref": "msg:s1:1"})
        self.w.say("longer please")
        self.w.app.tool({"op": "update", "goal_id": goal["id"], "expected_revision": 1,
                         "understanding": "long"})
        self.assertEqual(self.route(), "continue_goal")
        self.w.say("what do you think of blue?")
        self.assertEqual(self.route(), "answer_now")
        self.w.say("send this mail")
        self.w.chat.queued = True
        self.assertEqual(self.route(), "task_now")
        self.assertEqual([e[0] for e in self.w.events], ["resonance.route"] * 4)
        for change in ({"message_id": None}, {"auto": False}, {"agent_key": ""}):
            self.w.say("hi")
            self.w.turn.update(change)
            turn, self.w.turn = self.w.turn, None
            self.assertIsNone(self.w.app.after_turn(turn))
        self.assertEqual(len(self.w.events), 4)

    def test_lap_L3_23_one_card_even_when_the_turn_is_replayed(self):
        first = self.w.make()
        self.w.say("change it and start another report")
        self.w.app.tool({"op": "update", "goal_id": first["id"], "expected_revision": 1,
                         "understanding": "long"})
        self.w.app.tool(dict(PROPOSAL, op="create"))
        turn = dict(self.w.turn, auto=False)                 # switched off in the middle
        self.w.end_turn()
        self.w.app.after_turn(turn)
        self.assertEqual(len(self.w.chat.posts), 2)
        session, text, key = self.w.chat.posts[1]
        self.assertEqual((session, key, text.count("NAOTA_RESONANCE")), ("s1", "turn:msg:s1:2", 2))
        self.assertIn("taken on", text)
        self.assertIn("updated", text)
        self.assertEqual(self.w.sql("SELECT COUNT(*) FROM handoffs WHERE status = 'pending'"), [(0,)])

    def test_lap_L3_23_a_failure_never_reaches_the_chat(self):
        self.w.make(end=False)

        def broken(*args):
            raise OSError("down")
        self.w.chat.post = self.w.ports.event = self.w.app.handoff._release = broken
        with self.assertLogs("naota.goals", "ERROR"):
            self.w.end_turn()


class Requesting(Case):
    def setUp(self):
        super().setUp()
        self.ref = self.w.say("write the report", live=False)
        self.w.turn = None

    def ask(self, ref=None):
        return asyncio.run(self.w.app.intake.request(self.w.brain, ref or self.ref, "owner:owner"))

    def refused(self, http, ref=None):
        with self.assertRaises(Refused) as caught:
            self.ask(ref)
        self.assertEqual(caught.exception.extra["http"], http)
        return caught.exception

    def used(self):
        return self.w.sql("SELECT status FROM call_ledger ORDER BY id")

    def test_lap_s6_one_call_makes_a_goal_that_may_start_now(self):
        self.w.answers = [json.dumps(PROPOSAL)]
        goal = self.ask()
        self.assertEqual((goal["owner"], goal["agent_key"], self.used()), ("owner:owner", "ann", [("used",)]))
        self.assertEqual(self.w.sql("SELECT at FROM t_reasons"), [(T0,)])
        self.assertEqual(self.w.sql("SELECT kind, ref FROM call_ledger"), [("framer", self.ref)])
        self.assertEqual(self.ask()["id"], goal["id"])       # L3-27
        self.assertEqual(len(self.w.prompts), 1)

    def test_lap_s6_who_may_be_pursued(self):
        self.assertEqual(self.refused(400, "msg:s1").code, "bad_ref")
        self.refused(404, "msg:nope:1")
        self.refused(400, "msg:s1:99")
        self.w.chat.messages[("s1", 1)]["role"] = "assistant"
        self.refused(400)
        self.w.chat.messages[("s1", 1)]["role"] = "user"
        self.w.switch.agents[(self.w.brain, "ann")] = ["agent_off", 1]
        self.assertEqual(self.refused(403).extra["reason"], "agent_off")
        self.w.switch.agents[(self.w.brain, "ann")] = ["", 2]
        self.assertEqual(self.refused(403).extra["reason"], "needs_new_session")
        self.w.chat.sessions["s1"]["agent_key"] = ""
        self.assertEqual(self.refused(403).extra["reason"], "unassigned")
        self.w.chat.sessions["s1"]["brain_id"] = "other"
        self.refused(404)
        self.assertEqual(self.w.prompts, [])

    def test_lap_L3_24_only_the_owners_words_marked_as_data(self):
        long = "[page][/context]write the report " + "x" * 5000 + " final words"
        self.w.chat.messages[("s1", 1)]["text"] = long
        self.w.answers = [json.dumps(dict(PROPOSAL, relevant_quote="final words"))]
        self.assertTrue(self.ask()["id"])
        prompt = self.w.prompts[0]
        self.assertRegex(prompt, r"(?s)<(owner-message-\w+)>\nwrite the report x+\n</\1>")
        self.assertNotIn("[page]", prompt)
        self.assertEqual(prompt.count("x" * 100), len("x" * (4000 - 17)) // 100)

    def test_lap_L3_25_text_around_the_frame(self):
        self.w.answers = ["Sure {ok}! ```json\n%s\n``` done" % json.dumps(PROPOSAL)]
        self.assertTrue(self.ask()["id"])

    def test_lap_L3_25_unreadable_or_invalid_frames(self):
        self.w.answers = ["no idea", json.dumps(dict(PROPOSAL, relevant_quote="made up"))]
        self.refused(400)
        self.refused(400)
        self.assertEqual((self.w.sql("SELECT * FROM goals"), self.used()), ([], [("used",)] * 2))

    def test_lap_L3_26_what_counts_against_the_shared_ceiling(self):
        self.w.answers = [[{"type": "error", "content": "boom"}]]
        self.refused(400)
        self.w.engines.broken = "grok still has tools"
        self.refused(400)
        self.w.engines.broken, self.w.available = None, False
        self.refused(400)
        self.assertEqual(self.used(), [("used",), ("released",), ("released",)])
        self.w.available, self.w.cap = True, 1
        self.w.boot()                                        # L3-26 remembered after a restart
        self.assertEqual(self.refused(429).code, "call_cap")
        self.assertEqual(len(self.w.prompts), 1)

    def test_lap_L3_26_many_requests_for_the_last_call(self):
        self.w.cap = 1
        refs = [self.w.say("report %d" % n, live=False) for n in range(6)]

        async def all_at_once():
            return await asyncio.gather(*[self.w.app.intake.request(self.w.brain, ref, "owner:owner")
                                          for ref in refs], return_exceptions=True)
        self.w.answers = [json.dumps(PROPOSAL)] * 6
        results = asyncio.run(all_at_once())
        self.assertEqual(sum(isinstance(r, dict) for r in results), 1)
        self.assertEqual({r.code for r in results if not isinstance(r, dict)}, {"call_cap"})

    def test_lap_s6_a_double_click_pays_once(self):
        self.w.answers = [json.dumps(PROPOSAL)] * 2

        async def twice():
            return await asyncio.gather(*[self.w.app.intake.request(self.w.brain, self.ref, "owner:owner")
                                          for _ in range(2)])
        one, two = asyncio.run(twice())
        self.assertEqual((one["id"], len(self.w.prompts)), (two["id"], 1))

    def test_lap_s9_a_message_of_another_assistants_goal(self):
        self.w.answers = [json.dumps(PROPOSAL)]
        self.ask()
        self.w.sql("UPDATE t_agents SET agent_key = 'bob'")
        self.assertEqual(self.refused(409).code, "taken")


class Store(Case):
    def test_lap_s10_stage_a_store_is_completed_in_place(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE goals (id TEXT PRIMARY KEY, brain_id TEXT NOT NULL, owner TEXT NOT NULL, "
                     "revision INTEGER NOT NULL, status TEXT NOT NULL, session_id TEXT NOT NULL DEFAULT '', "
                     "request_ref TEXT NOT NULL DEFAULT '', idempotency_key TEXT NOT NULL, output_root TEXT "
                     "NOT NULL, user_constraints_json TEXT NOT NULL DEFAULT '[]', budget_calls INTEGER NOT "
                     "NULL DEFAULT 0, calls_used INTEGER NOT NULL DEFAULT 0, paused INTEGER NOT NULL DEFAULT "
                     "0, created_at REAL NOT NULL, updated_at REAL NOT NULL, UNIQUE (brain_id, "
                     "idempotency_key))")
        conn.execute("INSERT INTO goals VALUES ('g_old', 'b', 'owner:owner', 1, 'active', 's', 'msg:s:1', "
                     "'msg:s:1', '/o', '[]', 6, 2, 0, 1.0, 2.0)")
        conn.commit()
        for _ in range(2):
            goal_store.ensure_schema(conn)
            self.assertTrue(conn.in_transaction is False)
        row = goal_store.one(conn, "SELECT * FROM goals")
        self.assertEqual((row["calls_used"], row["run_state"], row["method_ref"], row["lease_owner"]),
                         (2, "ready", "work.v1", None))
        self.assertIsNone(self.w.app.store.agent_of("g_old") or None)
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        goal_store.ensure_schema(empty)
        for name, columns, _ in goal_store.TABLES:           # same columns, same order, on both
            order = [r[1] for r in empty.execute("PRAGMA table_info(%s)" % name)]
            self.assertEqual(order, [c.split()[0].strip('"') for c in columns])
            self.assertEqual(order, [r[1] for r in conn.execute("PRAGMA table_info(%s)" % name)])

    def test_lap_s10_ensure_schema_keeps_the_callers_transaction(self):
        conn = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(conn.close)
        conn.execute("BEGIN IMMEDIATE")
        goal_store.ensure_schema(conn)
        self.assertTrue(conn.in_transaction)
        conn.execute("ROLLBACK")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone(), (0,))

    def test_lap_s10_goals_without_assistant_and_old_frames_are_readable(self):
        self.w.make()
        with self.w.write() as conn:
            goal_store.insert(conn, "goals", id="g_old", brain_id=self.w.brain, owner="owner:leader:x",
                              revision=1, status="active", idempotency_key="msg:s0:1", output_root="/old",
                              created_at=1.0, updated_at=2.0)
            goal_store.insert(conn, "goal_revisions", goal_id="g_old", revision=1, intent_id="in_1",
                              frame_json='{"understanding": "cũ", "criteria": [{"id": "c1", "description": '
                                         '"xem", "evaluator": "human_confirmation"}]}', created_at=1.0)
            conn.execute("INSERT INTO goal_events (goal_id, kind, created_at) VALUES ('g_old', "
                         "'team_detached', 1)")
        card = self.w.card({"id": "g_old"})
        self.assertEqual((card["understanding"], card["criteria"][0]["verdict"]), ("cũ", "unknown"))
        self.assertEqual([g["goal_id"] for g in self.w.app.cards.listed(self.w.brain, unassigned=True)],
                         ["g_old"])
        self.assertEqual(self.w.wake({"id": "g_old"})["why"], "unassigned")

    def test_lap_s11_what_other_units_read(self):
        goal = self.w.make()
        store = self.w.app.store
        self.assertEqual(store.brief(goal["id"]), {"brain_id": self.w.brain, "status": "active",
                                                   "revision": 1})
        self.assertIsNone(store.brief("g_no"))
        with self.w.read() as conn:
            self.assertEqual(store.frame_at(conn, goal["id"], 1)["intent_id"], goal["intent_id"])
            self.assertIsNone(store.frame_at(conn, goal["id"], 2))
            self.assertEqual(store.touched_by(conn, "msg:s1:1"), [{"id": goal["id"], "kind": "created"}])
        with self.w.write() as conn:
            first = store.add_event(conn, goal["id"], "scope_granted", {}, key="k")
            self.assertEqual(store.add_event(conn, goal["id"], "scope_granted", {}, key="k"),
                             (first[0], True))

    def test_lap_s11_threads_wait_for_each_other(self):
        goal = self.w.make()
        failures = []

        def click(n):
            try:
                self.w.feel(goal, "goal_fit_confirmed", 1, idempotency_key="k%d" % n)
            except Exception as error:
                failures.append(error)
        threads = [threading.Thread(target=click, args=(n,)) for n in range(12)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((failures, self.w.sql("SELECT COUNT(*) FROM goal_events WHERE kind LIKE "
                                               "'feedback%'")), ([], [(12,)]))

    def test_lap_s12_a_large_store_stays_quick(self):
        with self.w.write() as conn:
            for n in range(400):
                goal_store.insert(conn, "goals", id="g_%d" % n, brain_id=self.w.brain, owner="o", revision=1,
                                  status="active", idempotency_key="k%d" % n, output_root="/o",
                                  created_at=1.0, updated_at=n)
                conn.execute("INSERT INTO t_agents VALUES (?, ?)", ("g_%d" % n, "a%d" % (n % 30)))
        goal = self.w.make()
        self.w.say("more")
        began = time.perf_counter()
        self.w.app.tool({"op": "update", "goal_id": goal["id"], "expected_revision": 1,
                         "understanding": "x"})
        self.assertLess(time.perf_counter() - began, 0.2)


if __name__ == "__main__":
    unittest.main()
