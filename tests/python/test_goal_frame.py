"""The frame rules of lap-muc-tieu sections 3, 4, 9 and 10, without a store."""
import unicodedata
import unittest

from _goal_fakes import VN, ask_owner, check
import goal_frame as f
from goal_text import is_marker, marker, markers

SAID = "Lo giúp tôi báo cáo THÁNG 3,\n  trước 17 giờ thứ Sáu, đủ 500 khách và 20 đơn"
REF = "msg:s1:1"


def pick(vi, en):
    return en


def build(message=SAID, **args):
    base = {"relevant_quote": "báo cáo tháng 3", "understanding": "a report",
            "criteria": [check(path="a.md")], "horizon": {"kind": "maintain"}}
    base.update(args)
    return f.build(base, message, REF, VN, pick)


def frame(**args):
    return build(**args)[0]


def revise(old, message="thêm một ý", ref="msg:s1:2", standing=(), **args):
    return f.revise(old, args, message, ref, VN, pick, standing)


class Create(unittest.TestCase):
    def bad(self, word, **args):
        with self.assertRaises(f.FrameError) as caught:
            build(**args)
        self.assertIn(word, str(caught.exception))

    def test_lap_L3_1_quotes_ignore_case_spacing_and_accent_encoding(self):
        frame(relevant_quote="tháng 3, trước   17 GIỜ")
        frame(relevant_quote=unicodedata.normalize("NFD", "báo cáo tháng 3"))
        build(message=unicodedata.normalize("NFD", SAID))
        for quote in ("", "   ", ",", None, "báo cáo tháng 4"):
            self.bad("relevant_quote", relevant_quote=quote)

    def test_lap_L3_2_bad_criteria_are_skipped_and_ids_stay_in_a_row(self):
        got, notes = build(criteria=[check(evaluator="magic"), check(path="a.md"), check(text=" "),
                                     "nonsense", ask_owner()])
        self.assertEqual([c["id"] for c in got["criteria"]], ["c1", "c2"])
        self.assertEqual(len(notes), 3)
        self.bad("do not say what to check", criteria=[check(text="", path="a.md"), check()])
        self.bad("no checkable criterion", criteria=[check(evaluator="magic")])
        self.bad("no checkable criterion", criteria=[])

    def test_lap_L3_3_wrong_params_reject_the_whole_proposal_by_name(self):
        for params in ({"path": "../x.md"}, {"path": "C:/x.md"}, {"path": "/x.md"}, {"path": "a/./b.md"},
                       {"path": "a//b.md"}, {"path": "a./b.md"}, {"path": 5}, {"min_chars": -1},
                       {"min_chars": 1.5}, {"min_chars": True}, {"must_contain": ["ok", " "]},
                       {"must_contain": [3]}, {"colour": "red"}, "text", ["list"]):
            item = {"description": "Doc ready", "evaluator": f.MACHINE, "params": params}
            self.bad("criterion 2 (Doc ready)", criteria=[check(path="a.md"), item])
            self.bad("guard 1 (Doc ready)", guards=[item])
        self.bad("takes no params", criteria=[check(evaluator=f.HUMAN, path="a.md")])
        self.bad("needs params.path", guards=[check(min_chars=5)])

    def test_lap_L3_4_backslashes_and_a_bare_phrase_are_accepted(self):
        params = frame(criteria=[check(path="a\\b\\c.md", must_contain="Tổng")])["criteria"][0]["params"]
        self.assertEqual(params, {"path": "a/b/c.md", "must_contain": ["Tổng"]})

    def test_lap_L3_5_horizons_need_their_time_or_event(self):
        for horizon in (None, {}, {"kind": "soon"}, {"kind": "deadline"}, {"kind": "event"},
                        {"kind": "review", "at_iso": "next week"}, {"kind": "event", "event": " "}):
            self.bad("horizon", horizon=horizon)
        self.assertEqual(frame(horizon={"kind": "event", "event": "contract signed"})["horizon"]["event"],
                         "contract signed")

    def test_lap_L3_6_times_without_offset_are_the_owners(self):
        def at(text):
            return frame(horizon={"kind": "review", "at_iso": text})["horizon"]["at"]
        self.assertEqual(at("2027-02-19T17:00"), at("2027-02-19T10:00Z"))
        self.assertEqual(at("2027-02-19T17:00"), at("2027-02-19T17:00:00+07:00"))
        self.assertEqual(at("2027-02-19"), at("2027-02-19T23:59:59"))

    def test_lap_s3_a_deadline_needs_the_owners_words(self):
        given = {"kind": "deadline", "at_iso": "2027-02-19T17:00", "from_user": True,
                 "quote": "trước 17 giờ thứ Sáu"}
        kept = frame(horizon=given)["horizon"]
        self.assertEqual((kept["kind"], kept["from_user"], kept["source"]), ("deadline", True, REF))
        for change in ({"quote": "31/03"}, {"quote": ""}, {"from_user": False}):
            got, notes = build(horizon=dict(given, **change))
            self.assertEqual((got["horizon"]["kind"], got["horizon"]["at"]), ("review", kept["at"]))
            self.assertTrue(notes)

    def test_lap_s3_targets_without_words_become_assumptions(self):
        got = frame(targets=[{"text": "500 customers", "quote": "500 khách"},
                             {"text": "9 shops", "quote": "9 cửa hàng"}, {"text": "bare"}])
        self.assertEqual(got["targets"], [{"text": "500 customers", "quote": "500 khách", "source": REF}])
        self.assertEqual(got["assumptions"], ["9 shops", "bare"])

    def test_lap_s3_an_unsure_owner_starts_small_and_is_not_questioned(self):
        got = frame(user_unsure=True, stage="delivery", open_questions=["why?"])
        self.assertEqual((got["stage"], got["open_questions"]), ("discovery", []))
        self.assertIn("small step", got["assumptions"][0])

    def test_lap_s2_stage_and_mode_are_worked_out(self):
        self.assertEqual(frame()["stage"], "delivery")
        self.assertEqual(frame(understanding="")["stage"], "discovery")
        self.assertEqual(frame(mode="achieve")["mode"], "maintain")
        self.bad("stage", stage="later")

    def test_lap_L3_7_unknown_guards_are_kept(self):
        guard = frame(guards=[check("price is stable", "price_feed", feed="x")])["guards"][0]
        self.assertEqual((guard["id"], guard["evaluator"], guard["params"]),
                         ("gd1", "price_feed", {"feed": "x"}))

    def test_lap_L3_8_repeats_count_once(self):
        got = frame(constraints=["No jargon", "no  JARGON"], assumptions=["a", "A"],
                    targets=[{"text": "500", "quote": "500 khách"}, {"text": "500 ", "quote": "20 đơn"}])
        self.assertEqual((got["constraints"], got["assumptions"], len(got["targets"])),
                         (["No jargon"], ["a"], 1))

    def test_lap_s9_limits_at_their_edge(self):
        big = "báo cáo " + "x" * 400
        got = build(message=big, relevant_quote=big, understanding="u" * 501,
                    criteria=[check("d" * 301, path="p" * 260, min_chars=200_000,
                                    must_contain=["m" * 200] * 10)],
                    constraints=["c%d" % n for n in range(20)], assumptions=["a%d" % n for n in range(25)],
                    open_questions=list("abcd"), guards=[check("g%d" % n, path="a.md") for n in range(5)])[0]
        self.assertEqual((len(got["understanding"]), len(got["relevant_quote"])), (500, 300))
        self.assertEqual(len(got["criteria"][0]["description"]), 300)
        self.assertEqual([len(got[n]) for n in ("constraints", "assumptions", "open_questions", "guards")],
                         [20, 20, 3, 5])
        self.assertEqual(len(frame(understanding="u" * 500)["understanding"]), 500)
        self.bad("260", criteria=[check(path="p" * 261)])
        self.bad("200000", criteria=[check(min_chars=200_001)])
        self.bad("up to 10", criteria=[check(must_contain=["m"] * 11)])
        self.bad("1 to 200", criteria=[check(must_contain=["m" * 201])])
        self.bad("20 constraints", constraints=["c%d" % n for n in range(21)])
        self.bad("5 guards", guards=[check("g%d" % n, path="a.md") for n in range(6)])


class Update(unittest.TestCase):
    def setUp(self):
        self.old = frame(horizon={"kind": "deadline", "at_iso": "2027-02-19T17:00",
                                  "quote": "trước 17 giờ thứ Sáu"},
                         targets=[{"text": "500 customers", "quote": "500 khách"}],
                         constraints=["No jargon"], guards=[check("contract stays", path="hd.md")])

    def test_lap_L3_10_restated_directives_keep_their_first_source(self):
        new, refused, _ = revise(
            self.old, "nhớ trước 17 giờ thứ Sáu, 500 khách nhé",
            horizon={"kind": "deadline", "at_iso": "2027-02-19T17:00", "quote": "trước 17 giờ thứ Sáu"},
            targets=[{"text": "500 CUSTOMERS", "quote": "500 khách"}])
        self.assertEqual((f.difference(self.old, new), refused), ({}, []))

    def test_2412b_N1_parts_sent_back_as_shown_are_not_a_change(self):
        day = {"kind": "deadline", "at_iso": "2027-02-19", "quote": "trước 17 giờ thứ Sáu"}
        for given, back in (
                (day, dict(day, at_iso="2027-02-19T23:59", quote="tiếp")),       # shown to the minute
                ({"kind": "review", "at_iso": "2027-02-19", "reason": "a week"},
                 {"kind": "review", "at_iso": "2027-02-19T23:59"}),
                ({"kind": "event", "event": "stock in", "reason": "why"}, {"kind": "event", "event": "stock in"})):
            old = dict(self.old, horizon=f.clean_horizon(given, "trước 17 giờ thứ Sáu", "m", VN)[0],
                       assumptions=["first", "300 customers"])
            new, refused, _ = revise(old, "làm tiếp đi", relevant_quote="làm tiếp", horizon=back,
                                     targets=[{"text": "300 customers", "quote": "không có"}])
            self.assertEqual((f.difference(old, new), refused), ({}, []))
            if given["kind"] == "review":
                new = revise(old, horizon=dict(back, at_iso="2027-02-19T23:58"))[0]
                self.assertEqual(set(f.difference(old, new)), {"horizon"})

    def test_lap_L3_11_an_old_quote_cannot_carry_a_new_target(self):
        for message in ("làm tiếp đi", "vẫn 500 khách nhé"):
            new, _, notes = revise(self.old, message, targets=[{"text": "300 customers",
                                                                "quote": "500 khách"}])
            self.assertEqual(new["targets"], self.old["targets"])
            self.assertEqual(new["assumptions"], ["300 customers"])
            self.assertTrue(notes)

    def test_lap_L3_12_a_blocked_horizon_drags_nothing_along(self):
        new, refused, _ = revise(self.old, horizon={"kind": "maintain"}, mode="maintain", stage="discovery")
        self.assertEqual((f.difference(self.old, new), len(refused)), ({}, 1))

    def test_lap_s4_a_deadline_moves_only_sooner_and_with_the_owners_words(self):
        def ask(when, quote="thứ Năm"):
            return revise(self.old, "thôi thứ Năm nhé", horizon={"kind": "deadline", "at_iso": when,
                                                                "quote": quote})
        new, refused, _ = ask("2027-02-18T17:00")
        self.assertEqual((new["horizon"]["source"], refused), ("msg:s1:2", []))
        self.assertEqual(f.relation(self.old, new), "replace")
        self.assertTrue(ask("2027-02-25T17:00")[1])
        self.assertTrue(ask("2027-02-18T17:00", "không có câu này")[1])

    def test_lap_L3_13_empty_lists_remove_nothing(self):
        new, refused, _ = revise(self.old, targets=[], constraints=[], guards=[])
        self.assertEqual((f.difference(self.old, new), len(refused)), ({}, 3))

    def test_lap_L3_16_the_old_remove_field_is_only_refused(self):
        new, refused, _ = revise(self.old, remove_targets=["500 customers"])
        self.assertEqual(f.difference(self.old, new), {})
        self.assertIn("remove_targets", refused[0])

    def test_lap_s4_additions_and_guard_ids(self):
        new, refused, _ = revise(self.old, understanding="a longer report", constraints=["In Vietnamese"],
                                 guards=[check("contract stays", path="hd.md"), check("two", path="b.md")])
        self.assertEqual([g["id"] for g in new["guards"]], ["gd1", "gd2"])
        self.assertEqual((new["constraints"], refused), (["No jargon", "In Vietnamese"], []))
        self.assertEqual(set(f.difference(self.old, new)),
                         {"understanding", "constraints", "guards", "guard_seq"})
        self.assertEqual(f.relation(self.old, new), "amend")
        five = [check("n%d" % n, path="b.md") for n in range(6)]
        self.assertEqual(len(revise(self.old, guards=five)[0]["guards"]), 5)
        self.assertEqual(len(revise(self.old, guards=five)[1]), 2)

    def test_the_L3_9_a_dropped_guard_id_is_never_given_again(self):
        new = f.drop(self.old, [], "guard", "gd1")[0]
        self.assertEqual(revise(new, guards=[check("next", path="b.md")])[0]["guards"][0]["id"], "gd2")


class Stored(unittest.TestCase):
    def test_lap_s10_frames_of_earlier_versions(self):
        self.assertEqual(f.read(None)["criteria"], [])
        self.assertEqual(f.read({"guards": "?", "targets": 5, "horizon": "x"})["horizon"], {})
        got = f.read({"understanding": "x", "targets": ["500"],
                      "horizon": {"kind": "deadline", "at_iso": "2027-02-19T17:00"},
                      "guards": [{"id": "gd4", "description": "a"}, {"id": "gd4", "description": "b"}]}, VN)
        self.assertEqual(got["guard_seq"], 4)
        self.assertEqual(got["targets"], [{"text": "500", "quote": "", "source": ""}])
        at = f.parse_time("2027-02-19T17:00", VN)
        self.assertEqual(got["horizon"]["at"], at)
        for text in (str(at), "2027-02-19T10:00:00Z"):
            self.assertEqual(f.read({"horizon": {"kind": "review", "at": text}}, VN)["horizon"]["at"], at)
        self.assertEqual((got["stage"], got["mode"]), ("delivery", "achieve"))

    def test_the_s5_markers(self):
        text = marker("g_1", 2, "outbox:41")
        self.assertEqual(text, '<!-- NAOTA_RESONANCE: {"goal_id": "g_1", "revision": 2, '
                               '"report": "outbox:41"} -->')
        self.assertEqual(markers("hi %s <!-- NAOTA_RESONANCE: {bad} --> <!-- NAOTA_RESONANCE: "
                                 '{"revision": 1} --> <!-- NAOTA_GOAL: {} -->' % text),
                         [{"goal_id": "g_1", "revision": 2, "report": "outbox:41"}])
        self.assertTrue(is_marker(text) and is_marker(marker("g_1", 1)))
        for bad in ("x" + text, text + "\n" + text, "", "<!-- NAOTA_RESONANCE: {} -->",
                    '<!-- NAOTA_RESONANCE: {"goal_id": "g_1", "revision": 1, "x": 1} -->'):
            self.assertFalse(is_marker(bad), bad)
        self.assertEqual(markers(marker("g_1", 1, "a-->b"))[0]["report"], "a-->b")


if __name__ == "__main__":
    unittest.main()
