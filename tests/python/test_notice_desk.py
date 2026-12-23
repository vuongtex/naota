"""Run with: python test_notice_desk.py. The codes in names and comments are the spec's."""
import asyncio
import importlib.util
import json
import logging
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from _paths import ROOT, SERVER  # noqa: E402  (puts server/ on the import path)
sys.dont_write_bytecode = True
VN = timezone(timedelta(hours=7))
MINUTE, HOUR, DAY = 60, 3600, 86400


def at(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=VN).timestamp()


before = threading.active_count(), sorted(os.listdir(SERVER))
from notice_desk import (BadValue, NotFound, Notice, Phone, RuleBook, desk,  # noqa
                         rules as rules_module, signature)
from notice_desk.words import GROUP_NAMES  # noqa
LOAD_WAS_QUIET = before == (threading.active_count(), sorted(os.listdir(SERVER)))


def load_plugin(name="chat_plugin"):
    spec = importlib.util.spec_from_file_location(name, ROOT / "system/plugins/naota-notify/__init__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tmp-test-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.now = at("2026-03-10 09:00")
        self.lang, self.settings, self.read = "vi", {}, {}  # read: sid -> when
        self.rules, self.phone = self.new_rules(), self.new_phone()

    def say(self, vi, en):
        return en if self.lang == "en" else vi

    def new_rules(self):
        return RuleBook(self.dir, self.say, lambda: self.now)

    def new_phone(self):
        return Phone(self.dir, self.settings.get, lambda: VN, self.say,
                     lambda kind, sid, rung_at: self.read.get(sid, 0) > rung_at,
                     lambda: self.now)

    def write(self, name, content):
        text = content if isinstance(content, str) else json.dumps(content)
        (self.dir / name).write_text(text, encoding="utf-8")

    def saved(self, name="notify_policy.json"):
        return json.loads((self.dir / name).read_text(encoding="utf-8"))

    def ask(self, title="Quét đơn", group="job", level="important", record=True, **more):
        verdict = self.rules.decide(Notice(title, group, level, **more), record)
        return verdict.action, verdict.reason

    def mode(self, group):
        return next((r["mode"], r["set_by"]) for r in self.rules.view()["groups"]
                    if r["group"] == group)

    def message(self, title="Quét đơn", group="job", level="important", filtered=False, **more):
        return {"title": title, "body": "", "group": group, "level": level,
                "filtered": filtered, **more}


class Deciding(Case):
    def test_h1_group(self):
        def group(**fields):
            return self.rules.decide(Notice("x", **fields), False).group
        table = {"reminder": "reminder mytask", "job": "job webhook github goal loop",
                 "connection": "watch engine connections zalo", "agent": "pulse resonance",
                 "team": "team", "incident": "incident", "cost": "cost", "update": "store",
                 "chatbot": "chatbot reply-policy zalo-group"}
        for wanted, sources in table.items():
            for source in sources.split():
                self.assertEqual(group(source=source), wanted, source)
        self.assertEqual(group(source="job", status="hoi"), "question")
        self.assertEqual(group(source="loop", dedupe="ask:12"), "question")
        for result in ({"kind": "answer"}, {"kind": "report"}, {"job_kind": "task"}):
            self.assertEqual(group(**result), "job", result)  # what the inbox stores
        for other in ({}, {"kind": "job"}, {"kind": "task"}, {"job_kind": "report"}):
            self.assertEqual(group(**other), "other", other)
        for result in ({"kind": "answer"}, {"kind": "report"}, {"job_kind": "task"}):
            self.assertEqual(group(source="something new", **result), "job", result)
        self.assertEqual(group(source="something new"), "other")
        self.assertEqual(group(group="cost", source="job", status="hoi"), "cost")

    def test_h2_k4_level_when_the_sender_gives_none(self):
        def level(**fields):
            return self.rules.decide(Notice("x", **fields), False).level
        for silent in (False, True):  # a reminder the owner set reaches the phone regardless
            self.assertEqual(level(group="reminder", silent=silent), "urgent")
            self.assertEqual(level(source="mytask", silent=silent), "urgent")
            self.assertEqual(level(group="question", silent=silent), "urgent")
            self.assertEqual(level(source="job", status="hoi", silent=silent), "urgent")
        self.assertEqual(level(group="job", silent=True), "info")
        self.assertEqual(level(group="job"), "important")
        self.assertEqual(level(group="reminder", level="info"), "info")

    def test_k1_k2_k3_default_modes(self):
        wanted = dict.fromkeys(GROUP_NAMES, "urgent")
        wanted |= {"suggest": "important", "answer": "all", "update": "all"}
        view = self.rules.view()
        self.assertEqual({r["group"]: r["mode"] for r in view["groups"]}, wanted)
        self.assertEqual({r["set_by"] for r in view["groups"]}, {"default"})
        self.assertEqual(len(wanted), 13)
        self.assertEqual((view["default"], view["modes"]),
                         ("urgent", ["all", "important", "urgent", "off"]))
        # K1: an untouched group lets urgent through and nothing below it.
        self.assertEqual(self.ask("Tiền", "cost", "important"), ("filter", "mode"))
        self.assertEqual(self.ask("Tiền", "cost", "urgent"), ("ring", ""))
        # K2: suggestions ring from important up.
        self.assertEqual(self.ask("Gợi ý", "suggest", "info"), ("filter", "mode"))
        self.assertEqual(self.ask("Gợi ý", "suggest", "important"), ("ring", ""))
        # K3: a new version and a chat answer ring at any level.
        self.assertEqual(self.ask("Có bản mới", "update", "info"), ("ring", ""))
        self.assertEqual(self.ask("Trả lời", "answer", "info"), ("ring", ""))

    def test_h3_owner_off_drops_and_counts(self):
        self.rules.set_group("job", "off")
        self.assertEqual(self.ask(), ("drop", "off"))
        self.assertEqual(self.ask(level="urgent"), ("drop", "off"))
        self.rules.set_rule("job|quét đơn", "always")
        self.assertEqual(self.ask(record=False), ("drop", "off"))
        row = next(r for r in self.new_rules().view()["groups"] if r["group"] == "job")
        self.assertEqual(row["dropped"], 2)

    def test_h3_core_off_lets_urgent_through(self):
        self.rules.set_group("job", "off", by="core")
        self.assertEqual(self.ask(), ("filter", "mode"))  # kept readable, not thrown away
        self.assertEqual(self.ask(level="info"), ("filter", "mode"))
        self.assertTrue(self.phone.hold("m1", "job", "Tin", "important", "mode"))  # H17
        self.assertEqual(self.ask(level="urgent"), ("ring", ""))
        self.assertEqual(self.saved()["dropped"].get("job", 0), 0)
        self.rules.set_group("job", "off")  # the owner confirms: now urgent stays quiet too
        self.assertEqual(self.ask(level="urgent"), ("drop", "off"))
        self.assertEqual(self.ask(), ("drop", "off"))
        self.assertEqual(self.saved()["dropped"]["job"], 2)

    def test_h4_mute(self):
        self.rules.set_group("job", "all")
        self.rules.set_rule("job|quét đơn", "mute", by="core")
        self.assertEqual(self.ask(), ("filter", "muted"))
        self.assertEqual(self.ask(level="urgent"), ("ring", ""))
        self.assertIsNotNone(self.rules.set_rule("job|quét đơn", "mute"))
        self.assertEqual(self.ask(level="urgent"), ("filter", "muted"))

    def test_h5_always_beats_the_mode_but_not_the_pace(self):
        self.rules.set_rule("job|quét đơn", "always")
        for by in ("owner", "core"):
            self.rules.set_group("job", "urgent" if by == "owner" else "off", by=by)
            for _ in range(3):
                self.assertEqual(self.ask(level="info"), ("ring", "always"))
            self.assertEqual(self.ask(), ("filter", "repeat"))
            self.assertEqual(self.ask(level="urgent"), ("ring", "always"))
            self.now += 6 * HOUR
        self.assertTrue(self.phone.hold("m1", "job", "Quét đơn", "important", "repeat"))

    def test_h6_mode_threshold(self):
        rings = {"all": "info important urgent", "important": "important urgent",
                 "urgent": "urgent"}
        for mode, loud in rings.items():
            self.rules.set_group("cost", mode)
            for level in ("info", "important", "urgent"):
                wanted = ("ring", "") if level in loud.split() else ("filter", "mode")
                self.assertEqual(self.ask("Tiền", "cost", level, record=False), wanted)

    def rings_at(self, times, **more):
        start, rang = at("2026-03-10 00:00"), []
        for minute in times:
            self.now = start + minute * MINUTE
            if self.ask(f"Quét đơn lỗi, lần {minute}", **more)[0] == "ring":
                rang.append(minute)
        return rang

    def test_h7_k5_k6_the_two_examples(self):
        self.rules.set_group("job", "all")
        self.assertEqual(self.rings_at([0, 120, 240, 300, 360, 479, 480]), [0, 120, 240, 360, 480])
        self.assertEqual(self.ask("Quét đơn lỗi, lần 99"), ("filter", "repeat"))
        self.assertEqual(self.ask("Gửi báo cáo lỗi, lần 1"), ("ring", ""))
        self.rules = RuleBook(self.dir / "other", self.say, lambda: self.now)
        self.rules.set_group("job", "all")
        rang = self.rings_at(range(0, 24 * 60, 15))
        self.assertEqual((rang[:6], len(rang)), ([0, 15, 30, 360, 375, 390], 12))

    def test_k6_ends_at_exactly_six_hours_and_not_at_midnight(self):
        self.rules.set_group("job", "all")
        self.now = start = at("2026-03-10 20:00")
        self.assertEqual([self.ask()[0] for _ in range(4)], ["ring"] * 3 + ["filter"])
        for later, wanted in ((4 * HOUR + 60, "filter"), (6 * HOUR - 1, "filter"),
                              (6 * HOUR, "ring")):
            self.now = start + later
            self.assertEqual(self.ask()[0], wanted, later)

    def test_k5_how_rings_are_counted(self):
        for group in ("job", "cost"):
            self.rules.set_group(group, "all")
        for _ in range(3):  # urgent always rings, and counts
            self.assertEqual(self.ask(level="urgent"), ("ring", ""))
        self.assertEqual(self.ask(), ("filter", "repeat"))
        self.assertEqual(self.ask(level="urgent"), ("ring", ""))
        self.assertEqual(self.ask(group="cost"), ("ring", ""))  # each group for itself
        self.settings["push.daily_budget"] = 1  # rings count though the phone stays silent
        self.phone.ring("job|x", "X")
        self.assertEqual(self.phone.refusal(), "budget")
        self.assertEqual([self.ask("Mới")[0] for _ in range(4)], ["ring"] * 3 + ["filter"])
        self.rules.set_group("job", "off")  # dropped, filtered and asked ones do not count
        self.ask("Khác")
        self.rules.set_group("job", "urgent")
        self.ask("Khác")
        self.rules.set_group("job", "all")
        self.ask("Khác", record=False)
        self.assertEqual([self.ask("Khác")[0] for _ in range(4)], ["ring"] * 3 + ["filter"])

    def test_h7_answers_are_not_one_repeating_kind(self):
        for number in range(10):
            self.assertEqual(self.ask(f"Trả lời {number}", "answer"), ("ring", ""))

    def test_h8_signature_contract(self):
        self.assertEqual(signature("Quét đơn lỗi, lần 3"), signature("Quét đơn lỗi, lần 4"))
        self.assertNotEqual(signature("Quét đơn lỗi"), signature("Quét kho lỗi"))
        for title, wanted in {
            "Đơn #12 (10:30) xong!": "đơn ## # # xong",
            "Xem https://a.vn/x?id=9 nhé": "xem nhé", "HTTP://A.vn/b xong": "xong",
            "Vào www.abc.vn/don xem": "vào www abc vn don xem",  # no scheme, so not an address
            "Café ĐÃ mở": "café đã mở",
            "Bản a1b2c3d4 và abcdef": "bản # và #",
            "xabcdefz abc12 don't a_b": "xabcdefz abc# don't a_b",
            "  Hai \n dòng\t": "hai dòng", "": "",
        }.items():
            self.assertEqual(signature(title), wanted)
        self.assertEqual(signature("từ " * 60), ("từ " * 60)[:100])
        answer = self.rules.decide(Notice("Bất kỳ", "answer"), False)
        self.assertEqual(answer.key, "answer|chat answer")

    def test_h9_asking_does_not_count(self):
        self.rules.set_group("job", "all")
        for _ in range(8):
            self.assertEqual(self.ask(record=False), ("ring", ""))
        self.assertEqual(self.ask(), ("ring", ""))
        self.assertEqual(len(self.saved()["loud"]["job|quét đơn"]), 1)

    def test_h10_damaged_file_decides_like_a_new_machine(self):
        copies = []
        for content in ("{not json", "[1, 2]", "", "{not json"):
            self.write("notify_policy.json", content)
            self.rules = self.new_rules()
            self.assertEqual(self.ask(), ("filter", "mode"))
            self.assertEqual(self.ask("Gợi ý", "suggest"), ("ring", ""))
            self.assertEqual(self.ask(level="urgent"), ("ring", ""))
            self.assertTrue(self.rules.view()["broken"])
            self.rules.set_group("cost", "all")
            self.assertFalse(self.rules.view()["broken"])
            copies.append(content)
            kept = {path.read_text(encoding="utf-8") for path in self.dir.glob("*.bad*")}
            self.assertEqual(kept, set(copies))  # no copy ever replaces an earlier one

    def test_spec8_no_copy_no_overwrite(self):
        self.write("notify_policy.json", "{not json")
        self.rules = self.new_rules()
        with mock.patch.object(Path, "read_bytes", side_effect=PermissionError):
            self.assertIsNotNone(self.rules.set_group("cost", "all"))
        self.assertEqual((self.dir / "notify_policy.json").read_text(encoding="utf-8"), "{not json")
        self.ask()  # the next question writes what could not be written
        self.assertEqual(self.saved()["groups"]["cost"]["mode"], "all")

    def test_h10_any_failure_rings(self):
        with mock.patch.object(self.rules, "_judge", side_effect=RuntimeError):
            self.assertEqual(self.ask(level="info"), ("ring", ""))

    def test_h10_locked_file(self):
        self.rules.set_group("job", "off")
        self.ask("Gợi ý", "suggest")
        self.phone.ring("job|x", "X")
        self.rules, self.phone = self.new_rules(), self.new_phone()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError):
            self.assertEqual(self.ask(), ("filter", "mode"))  # like a new machine
            self.assertEqual(self.ask(level="urgent"), ("ring", ""))
            self.assertEqual(self.ask("Gợi ý", "suggest"), ("ring", ""))
            ring = self.phone.ring("job|x", "X")
            self.phone.hold("m1", "job", "Tin", "important", "mode")
            self.phone.judge_claim("việc", True, "error")
            with self.assertRaises(OSError):
                self.rules.set_group("cost", "all")
        self.assertEqual(self.ask(), ("drop", "off"))
        # What was counted meanwhile is added to what the file said.
        self.assertEqual(self.ask("Gợi ý", "suggest"), ("ring", ""))
        self.assertEqual(self.ask("Gợi ý", "suggest"), ("filter", "repeat"))
        self.assertEqual(self.phone.stats()["today"], 2)
        self.phone.engage(ring.nid, "open")
        saved = self.saved("push_policy.json")
        self.assertEqual((len(saved["sent"]), saved["act"], len(saved["digest"]["queue"])),
                         (2, {"việc": [1]}, 1))

class Changing(Case):
    def test_h11_no_change_no_write(self):
        path = self.dir / "notify_policy.json"
        self.assertIsNone(self.rules.set_group("job", "urgent"))
        self.assertIsNone(self.rules.set_rule("job|x", ""))
        self.assertFalse(path.exists())
        self.rules.set_group("job", "all")
        self.rules.set_rule("job|x", "mute")
        stamp = path.read_bytes()
        self.now += 5
        self.assertIsNone(self.rules.set_group("job", "all"))
        self.assertIsNone(self.rules.set_rule("job|x", "mute"))
        self.assertEqual(path.read_bytes(), stamp)
        self.assertEqual(self.rules.set_rule("job|x", "")["from"], "mute")
        self.assertEqual(self.rules.view()["rules"], [])

    def test_h11_bad_values(self):
        for call in (lambda: self.rules.set_group("nope", "all"),
                     lambda: self.rules.set_group("job", "loud"),
                     lambda: self.rules.set_rule("job|x", "never"),
                     lambda: self.rules.set_rule("digest", "mute"),
                     lambda: self.rules.react(self.message(), "meh"),
                     lambda: self.rules.react(self.message(), "needed"),  # a button is an axis
                     lambda: self.rules.react(self.message(), "like", "sad"),
                     lambda: self.rules.react(self.message(), "", ""),
                     lambda: self.rules.react(self.message(), 5),
                     lambda: self.phone.engage("x", "tap")):
            self.assertRaises(BadValue, call)

    def test_h12_log_and_undo_once(self):
        change = self.rules.set_group("job", "off", by="core", reason="disliked:5")
        stored = self.saved()["changes"][0]
        self.assertLessEqual({"id": change["id"], "ts": int(self.now), "kind": "group",
                              "target": "job", "from": "urgent", "to": "off", "set_by": "core",
                              "reason": "disliked:5", "undone": False}.items(), stored.items())
        self.assertTrue(self.rules.undo(change["id"])["undone"])
        self.assertEqual(self.mode("job"), ("urgent", "owner"))
        self.assertRaises(NotFound, self.rules.undo, change["id"])
        self.assertRaises(NotFound, self.rules.undo, "zzz")

    def test_h12_undo_rules(self):
        first = self.rules.set_rule("job|x", "mute", "X", by="core")
        second = self.rules.set_rule("job|x", "always", "X")
        self.rules.undo(second["id"])
        rule = self.new_rules().view()["rules"][0]
        self.assertEqual((rule["rule"], rule["set_by"], rule["label"]), ("mute", "owner", "X"))
        self.rules.undo(first["id"])
        self.assertEqual(self.rules.view()["rules"], [])

    def test_h11_owner_confirming_naotas_mode_is_a_change(self):
        for mode in ("important", "off"):
            self.rules.set_group("team", mode, by="core")
            change = self.rules.set_group("team", mode)
            self.assertEqual((change["from"], change["to"], change["set_by"]),
                             (mode, mode, "owner"))
            self.assertIn("Nhóm làm việc", change["text"])
            said = "kể cả tin khẩn" if mode == "off" else "lựa chọn của bạn"
            self.assertIn(said, change["text"])  # H14
            self.assertEqual(self.mode("team"), (mode, "owner"))
            self.assertEqual(self.saved()["changes"][-1]["id"], change["id"])
            self.assertIsNone(self.rules.set_group("team", mode))  # theirs already
        self.assertEqual(self.ask("Họp", "team", "urgent"), ("drop", "off"))  # H3 follows

    def test_h12_undo_is_the_owners_choice_never_naotas(self):
        self.rules.set_rule("job|quét đơn", "mute", by="core")
        change = self.rules.set_rule("job|quét đơn", "mute")
        self.rules.undo(change["id"])
        self.assertEqual(self.rules.view()["rules"][0]["set_by"], "owner")
        self.assertEqual(self.ask(level="urgent"), ("filter", "muted"))
        self.rules.set_group("cost", "off", by="core")
        lowered = self.rules.set_group("cost", "important", by="core")
        self.rules.undo(lowered["id"])  # back to off, now as the owner's own
        self.assertEqual(self.mode("cost"), ("off", "owner"))
        self.assertEqual(self.ask("Tiền", "cost", "urgent"), ("drop", "off"))

    def test_h13_buttons(self):
        self.rules.react(self.message(), axis="not_needed")
        self.assertEqual(self.ask(), ("filter", "muted"))
        self.assertEqual(self.ask(level="urgent"), ("ring", ""))
        self.rules.react(self.message(level="urgent"), "", "not_needed")
        self.assertEqual(self.ask(level="urgent"), ("filter", "muted"))
        out = self.rules.react(self.message(filtered=True), axis="needed")
        self.assertEqual(out["changes"][0]["to"], "always")
        self.assertEqual(out["messages"], [out["changes"][0]["text"]])
        self.assertEqual(self.ask(), ("ring", "always"))
        self.assertEqual(self.rules.react(self.message("Khác"), axis="needed")["changes"], [])
        stored = self.saved()["feedback"][-1]  # the stored shape of the contract
        self.assertLessEqual({"group": "job", "sig": "khác", "value": "", "axis": "needed",
                              "filtered": False, "ts": int(self.now)}.items(), stored.items())

    def test_h13_old_message_without_group_or_sig(self):
        self.rules.react({"title": "Đơn 12 lỗi", "source": "loop"}, axis="not_needed")
        self.assertIn("job|đơn # lỗi", self.saved()["signatures"])
        self.rules.react({"title": "Tên mới", "group": "job", "sig": "tên cũ"}, axis="not_needed")
        self.assertIn("job|tên cũ", self.saved()["signatures"])

    def feel(self, value, times, **more):
        changes = []
        reaction = {"axis" if "needed" in value else "value": value}
        for number in range(times):
            title = "Việc " + chr(97 + number) * 3
            changes += self.rules.react(self.message(title, **more), **reaction)["changes"]
        return [c for c in changes if c["kind"] == "group"]

    def test_h13_dislikes_lower_one_step(self):
        self.rules.set_group("job", "all")
        self.assertEqual(self.feel("sad", 3) + self.feel("haha", 20), [])
        change, = self.feel("angry", 1)
        self.assertEqual((change["from"], change["to"], change["set_by"]),
                         ("all", "important", "core"))
        self.assertEqual(self.feel("sad", 3), [])  # starts again from nothing
        self.assertEqual(self.feel("sad", 1)[0]["to"], "urgent")
        self.assertEqual(self.feel("sad", 4)[0]["to"], "off")
        self.assertEqual(self.feel("sad", 9), [])

    def test_h13_likes_raise_only_when_filtered(self):
        self.assertEqual(self.feel("love", 9), [])
        self.assertEqual(self.feel("like", 3, filtered=True), [])
        self.assertEqual(self.feel("wow", 1, filtered=True)[0]["to"], "important")

    def test_h13_buttons_weigh_more_and_votes_expire(self):
        self.assertEqual(self.feel("not_needed", 1), [])
        self.assertEqual(self.feel("not_needed", 1)[0]["to"], "off")
        self.feel("sad", 3, group="cost")
        self.now += 30 * DAY
        self.assertEqual(self.feel("sad", 1, group="cost"), [])

    def test_h13_one_message_one_vote(self):
        for _ in range(8):
            for value in ("like", "sad"):
                out = self.rules.react(self.message(id="m1"), value)
                self.assertEqual(out["changes"], [])
        self.rules.react(self.message(id="m1"), axis="not_needed")
        vote, = self.saved()["feedback"]  # the button joins the feeling
        self.assertEqual((vote["value"], vote["axis"]), ("sad", "not_needed"))

    def test_h14_sentences(self):
        self.rules.set_group("job", "all")
        text = self.feel("sad", 4)[0]["text"]
        for part in ("Em vừa chuyển nhóm", "Kết quả việc", "Tất cả", "Đáng chú ý trở lên", "-4",
                     "Hoàn tác", "bộ lọc"):
            self.assertIn(part, text)
        change = self.rules.set_rule("job|x", "mute", "Đơn mới", by="core", reason="unopened:14:1")
        self.assertIn("Bạn chỉ mở 1/14 lần tin này báo lên điện thoại.", change["text"])
        self.lang = "en"
        texts = [c["text"] for c in self.rules.view()["changes"]]
        self.assertIn("You opened only 1 of 14 of these on your phone.", texts[0])
        self.assertIn("Job results", texts[1])
        undone = self.rules.undo(change["id"])["text"]
        self.assertTrue(undone.startswith("Undone") and "Đơn mới" in undone)


class Phoning(Case):
    def buzz(self, title="Đơn mới", level="important", **more):
        return self.phone.ring("job|" + signature(title), title, level, **more)

    def test_h15_k7_default_budget_is_8(self):
        self.now = at("2026-03-10 20:00")
        self.assertEqual(self.phone.stats()["budget"], 8)  # nothing saved yet
        self.assertTrue(all(self.buzz().ok for _ in range(8)))
        self.assertEqual(self.buzz().reason, "budget")  # the 9th stays quiet
        self.assertTrue(self.buzz(level="urgent").ok)
        self.assertTrue(self.phone.ring("test", "Thử").ok)
        self.assertEqual(self.phone.stats()["today"], 9)
        self.phone = self.new_phone()  # a restart does not refill it
        self.assertFalse(self.buzz().ok)

    def test_h15_asking_first_records_nothing(self):
        path = self.dir / "push_policy.json"
        self.assertEqual(self.phone.refusal(), "")
        self.assertEqual(self.phone.refusal("important", "answer", "c1"), "")
        self.assertFalse(path.exists())
        for _ in range(8):
            self.buzz()
        stamp = path.read_bytes()
        self.assertEqual(self.phone.refusal(), "budget")
        self.assertEqual(self.phone.refusal("info"), "budget")
        self.assertEqual(self.phone.refusal(kind="answer", sid="c1"), "budget")
        self.assertEqual(self.phone.refusal("urgent"), "")
        self.assertEqual(path.read_bytes(), stamp)
        self.now += DAY
        self.assertEqual(self.phone.refusal(), "")
        self.assertEqual(self.phone.stats()["today"], 0)

    def test_h15_every_recorded_ring_counts_today(self):
        self.phone.ring("", "Trả lời", kind="answer", sid="c1")
        self.phone.hold("m1", "job", "Tin", "important", "mode")
        self.now = at("2026-03-10 11:30")
        self.assertIsNotNone(self.phone.digest(True))
        self.buzz(level="urgent")
        self.assertEqual(self.phone.stats()["today"], 3)
        self.assertEqual(self.saved("push_policy.json")["day"],
                         {"date": "2026-03-10", "count": 3})

    def test_k8_saved_budget_is_read_as_it_is(self):
        table = ((0, 0), ("0", 0), (1, 1), (5, 5), ("12", 12), (20, 20), (37, 37), (50, 50),
                 (50.0, 50), (None, 8), ("abc", 8), ("", 8), (-1, 8), (51, 8), (10 ** 9, 8),
                 (7.5, 8), (True, 8), (False, 8), ([], 8), ("9" * 5000, 8))
        for value, wanted in table:  # unreadable never turns into "no limit"
            self.settings["push.daily_budget"] = value
            self.assertEqual(self.phone.stats()["budget"], wanted, repr(value)[:20])
        self.settings["push.daily_budget"] = 50
        self.assertTrue(all(self.buzz().ok for _ in range(50)))
        self.assertEqual(self.buzz().reason, "budget")
        self.assertEqual(self.phone.stats()["today"], 50)
        self.settings["push.daily_budget"] = 0  # no limit
        self.assertTrue(all(self.buzz().ok for _ in range(60)))

    def test_k9_count_returns_to_zero_at_the_owners_midnight(self):
        self.now = at("2026-03-10 23:59")  # 16:59 UTC: the day is the owner's, not UTC's
        self.assertTrue(all(self.buzz().ok for _ in range(8)))
        self.assertFalse(self.buzz().ok)
        self.assertEqual(self.phone.stats()["today"], 8)
        self.now = at("2026-03-11 00:00")
        self.assertEqual(self.phone.stats()["today"], 0)
        self.assertTrue(self.buzz().ok)
        self.assertEqual(self.saved("push_policy.json")["day"],
                         {"date": "2026-03-11", "count": 1})

    def test_h16_chat_answers(self):
        def answer(chat):
            return self.phone.ring("", "Trả lời", kind="answer", sid=chat)
        self.assertTrue(answer("a").ok)
        self.now += 10 * MINUTE - 1  # K12: one ring per chat in ten minutes
        self.assertEqual(self.phone.refusal(kind="answer", sid="a"), "repeat")
        self.assertEqual(answer("a").reason, "repeat")
        self.assertTrue(answer("b").ok)  # another chat counts for itself
        self.now += 1
        self.assertTrue(answer("a").ok)
        saved = self.saved("push_policy.json")
        self.assertEqual(saved["sent"][0]["key"], "answer|chat answer")
        self.assertEqual((saved["sent"][0]["sid"], saved["chat_last"]["a"]), ("a", int(self.now)))

    def test_h17_digest_twice_a_day(self):
        for number, group in enumerate(("job", "job", "incident")):
            self.assertTrue(self.phone.hold(f"m{number}", group, "Tin", "important", "mode"))
        self.assertIsNone(self.phone.digest(True))
        self.now = at("2026-03-10 11:30")
        digest = self.phone.digest(True)
        self.assertEqual(digest.title, "3 tin đáng xem trong chuông")
        self.assertEqual(digest.body, "Kết quả việc 2, Sự cố 1")
        self.assertEqual(self.saved("push_policy.json")["digest"]["last_slot"], "2026-03-10 11:30")
        self.phone.engage(digest.nid, "open")
        self.now += MINUTE
        self.phone.hold("m9", "cost", "Tiền", "important", "repeat")
        self.assertIsNone(self.phone.digest(True))
        self.now, self.lang = at("2026-03-10 17:31"), "en"
        self.assertEqual(self.phone.digest(True).title, "1 notice worth a look in the bell")
        self.assertIsNone(self.new_phone().digest(True))

    def test_h17_what_is_queued(self):
        for args in (("a", "job", "T", "info", "mode"), ("b", "job", "T", "important", "muted"),
                     ("c", "job", "T", "important", "off"), ("g", "job", "T", "important", "always"),
                     ("d", "answer", "T", "important", "budget")):
            self.assertFalse(self.phone.hold(*args))
        self.assertTrue(self.phone.hold("e", "job", "T", "important", "mode"))
        self.assertFalse(self.phone.hold("e", "job", "T", "important", "mode"))
        self.settings["push.daily_budget"] = 1
        self.buzz()
        self.buzz(sid="f")  # refused for lack of budget, so it waits by itself
        queue = self.saved("push_policy.json")["digest"]["queue"]
        self.assertEqual([e["id"] for e in queue], ["e", "f"])
        self.read["e"] = at("2026-03-10 10:00")  # filtered ones are stored as read: no matter
        self.now = at("2026-03-10 12:00")
        self.assertEqual(self.phone.digest(True).title, "2 tin đáng xem trong chuông")  # despite the budget

    def test_h17_nobody_to_push_to(self):
        self.phone.hold("m1", "job", "Tin", "important", "mode")
        self.now = at("2026-03-10 11:30")
        self.assertIsNone(self.phone.digest(False))
        self.assertEqual(self.phone.stats()["today"], 0)  # H15: no push, no ring
        self.assertEqual(self.saved("push_policy.json")["sent"], [])
        self.assertIsNone(self.phone.digest(True))  # the slot has passed
        self.phone.hold("m2", "job", "Tin", "important", "mode")
        self.now = at("2026-03-10 17:30")
        self.assertEqual(self.phone.digest(True).title, "1 tin đáng xem trong chuông")  # m1 does not pile up

    def test_h17_after_the_evening_slot(self):
        self.now = at("2026-03-10 17:31")
        self.phone.hold("m1", "job", "Tin", "important", "mode")
        self.now = at("2026-03-11 17:29")  # the noon digest, as late as it can be
        self.assertEqual(self.phone.digest(True).slot, "2026-03-11 11:30")

    def test_k10_digest_at_1130_and_1730(self):
        for day, minute, wanted in (("10", "11:29", None), ("10", "11:30", "2026-03-10 11:30"),
                                    ("10", "17:29", None), ("10", "17:30", "2026-03-10 17:30"),
                                    ("11", "11:29", None), ("11", "11:30", "2026-03-11 11:30")):
            self.phone.hold(f"m{day}{minute}", "job", "Tin", "important", "mode")
            self.now = at(f"2026-03-{day} {minute}")
            digest = self.phone.digest(True)
            self.assertEqual(digest and digest.slot, wanted, minute)
        self.assertEqual(self.phone.stats()["digest_times"], ["11:30", "17:30"])

    def test_k11_digest_is_on_unless_saved_off(self):
        for value, on in ((None, True), ("on", True), ("", True), ("0", True), ("off", False)):
            self.settings["push.digest"] = value
            self.assertEqual(self.phone.stats()["digest"], on, value)
            self.assertEqual(self.phone.hold(f"m{value}", "job", "Tin", "important", "mode"), on)

    def test_h17_machine_was_off(self):
        self.now = at("2026-03-10 16:30")
        self.phone.hold("m1", "job", "Tin", "important", "mode")
        self.now = at("2026-03-10 17:31")
        self.phone.hold("m2", "job", "Tin", "important", "mode")  # after the evening slot
        self.now = at("2026-03-11 08:00")
        self.phone = self.new_phone()
        self.assertIsNone(self.phone.digest(True))  # yesterday's slot is not made up for
        self.now = at("2026-03-11 16:00")  # on again after noon: that slot once, with both
        digest = self.phone.digest(True)
        self.assertEqual((digest.slot, digest.title), ("2026-03-11 11:30", "2 tin đáng xem trong chuông"))
        self.assertIsNone(self.phone.digest(True))
        self.phone.hold("m3", "job", "Tin", "important", "mode")
        self.now = at("2026-03-13 09:00")
        self.assertIsNone(self.phone.digest(True))
        self.now = at("2026-03-13 11:30")
        self.assertIsNone(self.phone.digest(True))  # m3 went cold

    def test_h17_off_and_wrong_clock(self):
        self.phone.hold("m1", "job", "Tin", "important", "mode")
        self.settings["push.digest"] = "off"
        self.now = at("2026-03-10 11:30")
        self.assertIsNone(self.phone.digest(True))
        self.assertFalse(self.phone.hold("m2", "job", "Tin", "important", "mode"))
        self.assertFalse(self.phone.stats()["digest"])
        self.settings.clear()
        self.write("push_policy.json", {"digest": {"last_slot": "2031-01-01 11:30", "queue": [
            {"id": "q", "group": "job", "title": "T", "ts": self.now - 60}]}})
        self.assertIsNotNone(self.new_phone().digest(True))

    def rung(self, times, opened=0, title="Đơn mới", **more):
        """Rings `times` times an hour apart; `opened` is how many, or which ones (from 0)."""
        which = range(opened) if isinstance(opened, int) else opened
        self.count = getattr(self, "count", 0)
        for number in range(times):
            self.now += HOUR
            self.count += 1
            ring = self.buzz(title, sid=f"{title}{self.count}", **more)
            if number in which:
                self.phone.engage(ring.nid, "open")
        self.now += DAY

    def test_h18_k13_five_latest_rings_unopened(self):
        self.settings["push.daily_budget"] = 0
        self.rung(4)
        self.assertEqual(self.phone.suggest_mutes(), [])  # four is not yet five
        self.buzz()
        self.assertEqual(self.phone.suggest_mutes(), [])  # the 5th may still be opened
        self.now += 24 * HOUR - 1
        self.assertEqual(self.phone.suggest_mutes(), [])
        self.now += 1
        found, = self.phone.suggest_mutes()
        self.assertEqual(found, {"key": "job|đơn mới", "label": "Đơn mới", "sent": 5, "opened": 0,
                                 "reason": "streak:5:0"})
        change = self.rules.set_rule(found["key"], "mute", found["label"], "core", found["reason"])
        self.assertIn("5 lần gần nhất tin này báo lên điện thoại, bạn đều không mở.", change["text"])
        self.assertEqual(self.phone.suggest_mutes(), [])
        self.rung(4)
        self.assertEqual(self.phone.suggest_mutes(), [])  # only fresh rings count
        self.rung(1)
        self.assertEqual(len(self.phone.suggest_mutes()), 1)
        self.assertEqual(self.saved("push_policy.json")["learned"], {"job|đơn mới": int(self.now)})

    def test_h18_k13_one_open_among_the_five_spares_it(self):
        self.settings["push.daily_budget"] = 0
        self.rung(5, opened=[2], title="Giữa")  # 1 of 5 is 20%, not under it
        self.rung(5, opened=[0, 1, 2, 3], title="Vừa bỏ")  # only the latest one unopened
        self.assertEqual(self.phone.suggest_mutes(), [])
        self.rung(5, title="Xưa hay mở", opened=5)
        self.rung(5, title="Xưa hay mở")  # 5 of 10 opened, yet the latest five all ignored
        found, = self.phone.suggest_mutes()
        self.assertEqual((found["label"], found["sent"], found["opened"]), ("Xưa hay mở", 5, 0))
        ring = self.buzz("Gạt đi")
        for _ in range(4):
            self.phone.engage(self.buzz("Gạt đi").nid, "close")  # swiped away counts at once
        self.assertEqual(self.phone.suggest_mutes(), [])  # the first is still waiting
        self.phone.engage(ring.nid, "close")
        self.assertEqual([f["label"] for f in self.phone.suggest_mutes()], ["Gạt đi"])

    def test_h18_k14_opened_under_20_percent(self):
        self.settings["push.daily_budget"] = 0
        self.rung(9, opened=[8], title="Sớm quá")  # 1 of 9, but too few to judge a rate
        self.rung(15, opened=[1, 5, 14], title="Vừa đủ")  # 3 of 15 = 20%: not under
        self.rung(12, opened=[6, 11], title="Mười hai")  # 2 of 12 = 16.7%
        found = {f["label"]: f for f in self.phone.suggest_mutes()}
        self.assertEqual(set(found), {"Mười hai"})
        found = found["Mười hai"]
        self.assertEqual((found["sent"], found["opened"], found["reason"]), (12, 2, "unopened:12:2"))
        self.lang = "en"
        change = self.rules.set_rule(found["key"], "mute", found["label"], "core", found["reason"])
        self.assertIn("You opened only 2 of 12 of these on your phone.", change["text"])

    def test_h18_read_elsewhere_means_after_that_ring(self):
        self.settings["push.daily_budget"] = 0
        for _ in range(5):
            self.phone.ring("", "Trả lời", kind="answer", sid="c1")
            self.now += HOUR
        self.now += DAY
        self.read["c1"] = self.now  # the chat was read after all five
        self.assertEqual(self.phone.suggest_mutes(), [])
        self.read["c1"] = at("2026-03-10 08:00")  # before all five: says nothing about them
        self.assertEqual([f["key"] for f in self.phone.suggest_mutes()], ["answer|chat answer"])

    def test_h18_a_late_open_still_counts(self):
        rings = [self.buzz() for _ in range(5)]
        self.now += 3 * DAY
        self.phone.engage(rings[0].nid, "open")
        self.assertEqual(self.phone.suggest_mutes(), [])

    def test_h18_never_suggested(self):
        self.settings["push.daily_budget"] = 0
        self.rung(20, level="urgent")
        self.rung(20, opened=20, title="Khách nhắn")
        self.read = {f"Đọc trên máy{n}": self.now + 99 * DAY for n in range(99)}
        self.rung(20, title="Đọc trên máy")
        for _ in range(20):
            self.phone.ring("test", "Thử")
            self.phone.ring("digest", "Tóm tắt", kind="digest")
        self.now += 2 * DAY
        self.assertEqual(self.phone.suggest_mutes(), [])

    def test_h18_never_over_the_owner(self):
        self.rules.set_rule("job|x", "always")
        self.assertIsNone(self.rules.set_rule("job|x", "mute", by="core"))

    def test_h19_opened_stays_opened(self):
        def event():
            return self.saved("push_policy.json")["sent"][-1]["ev"]
        ring = self.buzz()
        self.phone.engage(ring.nid, "close")
        self.phone.engage(ring.nid, "open")
        self.phone.engage(ring.nid, "close")
        self.assertEqual(event(), "open")
        self.assertRaises(NotFound, self.phone.engage, "gone", "open")

    def test_h20_urgent_claims(self):
        judge = self.phone.judge_claim
        for reason in ("error", "money", "customer", "question", "deadline"):
            self.assertEqual(judge("new " + reason, True, reason), "urgent")
        self.assertEqual(judge("vague", True, "because"), "important")
        self.assertEqual(judge("vague", True), "important")
        said = [judge("noisy", True, "error") for _ in range(7)]
        self.assertEqual(said, ["urgent"] * 5 + ["important"] * 2)  # judged from the sixth run
        for _ in range(7):
            judge("noisy", False)
        self.assertEqual(judge("noisy", True, "error"), "urgent")
        for _ in range(8):
            judge("calm", False)
        self.assertEqual(judge("calm", True, "money"), "urgent")

    def test_h20_k15_urgent_in_more_than_half_of_recent_runs(self):
        def after(runs):
            job = "".join(map(str, runs))
            for claimed in runs:
                self.phone.judge_claim(job, bool(claimed), "error")
            return self.phone.judge_claim(job, True, "error")
        self.assertEqual(after([1, 0, 1, 0]), "urgent")  # exactly half keeps its word
        self.assertEqual(after([1, 1, 0, 1, 0, 0]), "important")  # 4 of 7, this claim counted
        self.assertEqual(after([1, 1, 0, 1, 0]), "important")  # 3 of 5
        self.assertEqual(after([1, 1, 1, 0]), "urgent")  # five runs: too new to conclude
        self.assertEqual(after([1, 1, 1]), "urgent")  # too new to conclude
        self.write("push_policy.json", {"act": {"cũ": [1, 1, 1, 0, 1], "hiền": [0, 1, 0, 1]}})
        self.phone = self.new_phone()  # the stored record of an earlier version decides at once
        self.assertEqual(self.phone.judge_claim("cũ", True, "money"), "important")
        self.assertEqual(self.phone.judge_claim("hiền", True, "money"), "urgent")

    def test_h21_stats(self):
        self.settings["push.daily_budget"] = 0
        self.rung(3, title="Cũ")
        self.now += 8 * DAY
        self.rung(5, 1, "Ít mở")
        self.rung(4, 0, "Không mở")
        self.rung(4, 4, "Hay mở")
        self.phone.ring("test", "Thử")
        for _ in range(2):
            self.buzz("Lẻ")  # rung too few times to be named: under three, as released
        stats = self.phone.stats()
        self.assertEqual((stats["days"], stats["sent"], stats["opened"], stats["today"]),
                         (7, 15, 5, 2))
        self.assertEqual(stats["open_rate"], 5 / 15)
        self.assertEqual([r["label"] for r in stats["least_opened"]], ["Không mở", "Ít mở", "Hay mở"])
        self.assertEqual(set(stats["least_opened"][0]), {"key", "label", "sent", "opened"})
        self.assertEqual(stats["digest_times"], ["11:30", "17:30"])
        self.phone.ring("digest", "Tóm tắt", kind="digest")
        self.phone.ring("digest", "Tóm tắt", kind="digest")
        stats = self.phone.stats()  # digests count as rings but are never named as a kind
        self.assertEqual((stats["sent"], len(stats["least_opened"])), (17, 3))
        for number in range(4):
            self.rung(4, 0, f"Loại {'abcd'[number]}")
        self.assertEqual(len(self.phone.stats()["least_opened"]), 3)

    def test_h21_k16_figures_cover_seven_days(self):
        self.settings["push.daily_budget"] = 0
        start = self.now
        opened = self.buzz("Tuần trước")
        self.phone.engage(opened.nid, "open")
        self.now = start + 60
        self.buzz("Trong tuần")
        self.now = start + 7 * DAY - 1
        stats = self.phone.stats()
        self.assertEqual((stats["days"], stats["sent"], stats["opened"], stats["open_rate"]),
                         (7, 2, 1, 0.5))
        self.now = start + 7 * DAY  # the first ring is now a full week old
        stats = self.phone.stats()
        self.assertEqual((stats["sent"], stats["opened"], stats["open_rate"]), (1, 0, 0))


class ChatTool(Case):
    def setUp(self):
        super().setUp()
        self.plugin = load_plugin()
        self.inbox = [self.message("Đơn huỷ #12", id="1"), self.message("Đơn huỷ #11", id="2"),
                      self.message("Bản cũ", "update", body="có bản 2"),
                      {"title": "Kết nối Zalo rớt", "source": "zalo"}]
        desk.connect(self.rules, self.phone, lambda: self.inbox, self.say)
        self.addCleanup(desk.disconnect)

    def tool(self, op, **args):
        return asyncio.run(self.plugin.naota_notify({"op": op, **args}, None))

    def last_id(self):
        return self.rules.view()["changes"][0]["id"]

    def test_registration(self):
        ctx = mock.Mock()
        self.plugin.register(ctx)
        (name, text, _), options = ctx.register_tool.call_args
        self.assertEqual((name, options["min_mode"]), ("naota_notify", "safe"))
        self.assertEqual(set(options["schema"]["properties"]), {"op", "group", "mode", "text", "id"})
        self.assertTrue(text and options["emoji"])
        self.assertEqual(self.plugin.GROUPS, rules_module.GROUPS)
        self.assertEqual(self.plugin.MODES, rules_module.MODES)
        manifest = (ROOT / "system/plugins/naota-notify/plugin.yaml").read_text(encoding="utf-8")
        fields = {line.split(":")[0] for line in manifest.splitlines() if ":" in line}
        self.assertEqual(fields, set("slug name name_en version author min_mode enabled tools "
                                     "hooks description description_en".split()))

    def test_set_by_key_or_name(self):
        for name, mode in (("team", "all"), ("Nhóm làm việc", "off"), ("teams", "important"),
                           ("nhom lam viec", "urgent")):
            self.assertTrue(self.tool("set", group=name, mode=mode).startswith("Em "))
            self.assertEqual(self.mode("team"), (mode, "owner"))
        self.assertTrue(self.tool("set", group="gì đó", mode="all").startswith("ERROR:"))
        self.assertTrue(self.tool("set", group="team", mode="x").startswith("ERROR:"))
        self.assertFalse(self.tool("set", group="team", mode="urgent").startswith("ERROR:"))

    def test_spec6_part_of_a_group_name(self):
        for said, group in {"kết nối": "connection", "Câu  HỎI": "question", "đăng nhập":
                            "connection", "khách": "chatbot", "khác": "other", "sign-in":
                            "connection", "Chi phi": "cost", "remind": "reminder"}.items():
            self.assertEqual(self.rules.find_groups(said), [group], said)
        said = self.tool(" SET ", group="trợ lý", mode="all")
        self.assertTrue(said.startswith("ERROR:"))
        self.assertTrue("[agent]" in said and "[suggest]" in said and "[job]" not in said)
        self.assertEqual(self.rules.view()["changes"], [])  # no guessing
        self.assertTrue(self.tool("Set", group=" KẾT  nối ", mode=" All ").startswith("Em "))
        self.assertEqual(self.mode("connection"), ("all", "owner"))

    def test_spec6_mute_despite_figures_times_and_punctuation(self):
        self.inbox = [self.message("Tin khác"), self.message("'Dọn kho' xong, lần 9"),
                      self.message("Đồng bộ (giá) lúc 14:05: lỗi!"), self.message("Dọn kho xong")]
        for text, key in (("dọn kho xong lần 3", "job|'dọn kho' xong lần #"),
                          ("đồng bộ giá lúc 9h30 lỗi", "job|đồng bộ giá lúc # # lỗi"),
                          ("DONG BO gia luc 7 giờ", "job|đồng bộ giá lúc # # lỗi")):
            self.assertIn("Em sẽ lọc", self.tool("mute", text=text))
            self.assertEqual([r["key"] for r in self.rules.view()["rules"]], [key])
            self.assertIn("Em bỏ luật riêng", self.tool("unmute", text=text))
        self.assertTrue(self.tool("mute", text="12:30").startswith("ERROR:"))

    def test_spec8_loading_the_plugin_again(self):
        for name in ("chat_plugin", "another name", "chat_plugin"):
            module = load_plugin(name)
            self.assertNotIn(name, sys.modules)
            self.assertIn("[job]", asyncio.run(module.naota_notify({"op": "status"})))
        with mock.patch.dict(sys.modules, {"notice_desk": None}):  # no package at all
            module = load_plugin("alone")
            module.register(mock.Mock())
            self.assertTrue(asyncio.run(module.naota_notify({"op": "status"})).startswith("ERROR:"))
        source = (ROOT / "system/plugins/naota-notify/__init__.py").read_text(encoding="utf-8")
        self.assertFalse("@dataclass" in source or "from ." in source)

    def test_spec8_any_language_the_app_adds(self):
        def shout(vi, en):
            return en.upper().replace("{", "<").replace("}", ">") if "{" in en else "XX " + en
        rules = RuleBook(self.dir / "fr", shout, lambda: self.now)
        self.assertEqual(rules.view()["groups"][0]["name"], "XX Job results")
        self.assertEqual(rules.find_groups("xx job results"), ["job"])
        for path in [*SERVER.glob("notice_desk/*.py"), ROOT / "system/plugins/naota-notify/__init__.py"]:
            source = path.read_text(encoding="utf-8")
            self.assertFalse('"en"' in source or '"vi"' in source or "'en'" in source, path.name)

    def test_mute_unmute_undo(self):
        said = self.tool("mute", text="đơn hủy")  # other spelling of the same word
        self.assertIn(self.last_id(), said)
        self.assertEqual(self.ask("Đơn huỷ #99", level="urgent"), ("filter", "muted"))
        self.assertIn("ĐƠN HUỶ".lower(), self.tool("unmute", text="Đơn huỷ").lower())
        self.assertEqual(self.rules.view()["rules"], [])
        self.tool("mute", text="CÓ BẢN")
        self.assertEqual(self.rules.view()["rules"][0]["key"], "update|bản cũ")
        self.assertIn("Đã hoàn tác", self.tool("undo", id=self.last_id()))
        self.tool("mute", text="zalo")
        self.assertEqual(self.rules.view()["rules"][0]["key"], "connection|kết nối zalo rớt")

    def test_errors(self):
        self.assertIn("mode=off", self.tool("mute", text="không hề có"))
        for args in ({"op": "mute", "text": "không hề có"}, {"op": "mute"}, {"op": "unmute"},
                     {"op": "unmute", "text": "zzz"}, {"op": "undo", "id": "x"}, {"op": "dance"},
                     {"op": "undo"}, {}):
            answer = asyncio.run(self.plugin.naota_notify(args, None))
            self.assertTrue(answer.startswith("ERROR:"), args)
        desk.disconnect()
        self.assertTrue(self.tool("status").startswith("ERROR:"))

    def test_status(self):
        self.tool("mute", text="đơn huỷ")
        self.tool("set", group="cost", mode="off")
        self.ask("x", "cost")
        text = self.tool("status")
        for part in ("Chi phí [cost]: off (bạn đặt; đã bỏ 1 tin)", "Đơn huỷ #12", self.last_id(),
                     "ngân sách ngày 8"):
            self.assertIn(part, text)
        for number in range(8):
            self.rules.set_rule("job|" + "abcdefgh"[number], "mute")
        self.assertIn("và 2 mục nữa", self.tool("status"))  # 9 rules
        self.lang = "en"
        self.assertIn("Job results [job]: urgent (default)", self.tool("status"))


class Files(Case):
    def test_old_files_still_work(self):
        self.write("notify_policy.json", {
            "version": 1, "groups": {"job": {"mode": "all", "set_by": "owner", "since": 5}},
            "signatures": {"job|quét đơn #": {"rule": "mute", "set_by": "owner", "label": "Q",
                                              "at": 5}},
            "feedback": [{"ts": self.now, "group": "cost", "sig": "a", "score": 99,
                          "filtered": True, "value": "like", "axis": "a"}],
            "changes": [{"id": "old1", "ts": 5, "kind": "group", "target": "job", "from": "urgent",
                         "to": "all", "reason": "x", "set_by": "owner", "undone": False}],
            "dropped": {"team": 4}, "extra": {"kept": 1}})
        self.rules = self.new_rules()
        self.assertEqual(self.ask("Quét đơn 7", level="urgent"), ("filter", "muted"))
        self.assertEqual(self.ask("Khác"), ("ring", ""))
        self.assertEqual(self.rules.react(self.message("b", "cost"), "like")["changes"], [])
        self.rules.undo("old1")
        self.assertEqual(self.mode("job"), ("urgent", "owner"))
        self.assertEqual(self.saved()["extra"], {"kept": 1})

    def test_partly_damaged(self):
        self.write("notify_policy.json", {
            "groups": {"job": {"mode": "all"}, "cost": 5, "team": {"mode": []}, "zzz": {}},
            "signatures": [1], "feedback": {"a": 1}, "loud": {"job|quét đơn": ["x", None], "b": 3},
            "changes": [None, {"id": 1}, {"id": "a", "target": "cost", "kind": "group"}],
            "dropped": {"job": "many"}})
        self.write("push_policy.json", {
            "day": 7, "sent": [1, {"id": "k", "ts": "x"}, {"id": "ok", "ts": self.now, "key": "a|b"}],
            "digest": {"queue": "no", "last_slot": 5}, "act": {"j": "x"}, "chat_last": [],
            "learned": {"a": "b"}})
        self.rules, self.phone = self.new_rules(), self.new_phone()
        self.assertEqual(self.ask(), ("ring", ""))
        self.assertEqual(self.mode("cost"), ("urgent", "default"))
        self.assertTrue((self.dir / "notify_policy.json.bad").exists())
        self.phone.engage("ok", "open")
        self.assertEqual(self.phone.stats()["opened"], 1)
        self.assertEqual(self.phone.judge_claim("j", True, "error"), "urgent")
        self.assertIsNone(self.phone.digest(True))

    def test_cannot_write(self):
        self.rules.set_group("job", "all")
        with mock.patch("notice_desk.store.os.replace", side_effect=PermissionError):
            with self.assertLogs("notice_desk", "WARNING"):
                self.assertEqual(self.ask(), ("ring", ""))
                self.rules.set_group("job", "off")
                self.assertTrue(self.phone.ring("job|x", "X").ok)
        self.assertEqual(self.ask(), ("drop", "off"))
        self.assertEqual(self.saved()["groups"]["job"]["mode"], "off")

    def test_threads(self):
        self.rules.set_group("job", "off")
        self.settings["push.daily_budget"] = 5
        rung = []

        def work(number):
            for turn in range(5):
                self.ask()
                self.rules.set_rule(f"cost|x{number}y{turn}", "mute")
                rung.append(self.phone.ring("job|x", "X").ok)
        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        saved = self.saved()
        self.assertEqual((saved["dropped"]["job"], len(saved["signatures"])), (40, 40))
        self.assertEqual(sum(rung), 5)

    def test_limits_keep_owner_rules(self):
        self.write("notify_policy.json", {"signatures": {
            f"job|{by}{n}": {"rule": "mute", "set_by": by, "label": "", "at": n}
            for by in ("owner", "core") for n in range(700)}})
        self.write("push_policy.json", {
            "sent": [{"id": str(n), "ts": self.now, "key": "job|a"} for n in range(1500)],
            "act": {str(n): [1] for n in range(1500)}})
        self.rules, self.phone = self.new_rules(), self.new_phone()
        self.rules.set_rule("job|last", "mute", by="core")
        self.phone.ring("job|a", "A", "urgent")
        self.phone.judge_claim("last", False)
        saved, phone = self.saved(), self.saved("push_policy.json")
        self.assertEqual(len(saved["signatures"]), 1401)  # H23: no rule is ever pushed out
        self.assertEqual((len(phone["sent"]), len(phone["act"])), (1008, 1440))
        self.assertIn("last", phone["act"])
        for n in range(105):
            self.rules.set_group("job", ("all", "urgent")[n % 2])
        self.assertEqual(len(self.saved()["changes"]), 80)

    def test_k16_history_holds_a_week_at_the_largest_budget(self):
        self.settings["push.daily_budget"] = 50
        start = at("2026-03-10 00:00")
        for day in range(8):
            for number in range(102):  # 50 ordinary, 2 digests, and as many urgent again
                self.now = start + day * DAY + number * 60
                if number in (50, 51):
                    self.phone.ring("digest", "Tóm tắt", kind="digest")
                else:
                    self.phone.ring("job|a", "A", "urgent" if number > 51 else "important")
        self.assertEqual(self.phone.stats()["sent"], 7 * 102)  # nothing of the week was lost

    def test_speed_and_quiet_import(self):
        self.assertTrue(LOAD_WAS_QUIET)
        started = time.perf_counter()
        for _ in range(1000):
            self.ask()  # filtered by the default mode: no disk involved
        self.assertLess(time.perf_counter() - started, 1)

    def test_no_long_dashes(self):
        for path in [*SERVER.glob("notice_desk/*.py"), Path(__file__),
                     *(ROOT / "system/plugins/naota-notify").glob("*.*")]:
            text = path.read_text(encoding="utf-8")
            self.assertFalse({chr(0x2013), chr(0x2014)} & set(text), path.name)


class Updating(Case):
    """H22, H23: the new version on the two files a customer already has."""

    def setUp(self):
        super().setUp()
        self.now = now = at("2026-03-10 12:00")
        old = now - 400 * DAY
        self.write("notify_policy.json", {
            "version": 1,
            "groups": {"team": {"mode": "off", "set_by": "core", "since": old},
                       "cost": {"mode": "all", "set_by": "owner", "since": old}},
            "signatures": {
                "job|đơn # lỗi": {"rule": "mute", "set_by": "owner", "label": "Đơn 5 lỗi", "at": old},
                "job|báo cáo ngày": {"rule": "mute", "set_by": "core", "label": "Báo cáo", "at": 9},
                "job|khách nhắn": {"rule": "always", "set_by": "owner", "label": "", "at": old + 5}},
            "feedback": [
                {"ts": now - DAY, "group": "agent", "sig": "a", "score": 0.5, "filtered": False,
                 "value": "", "axis": "not_needed"},
                {"ts": now - HOUR, "group": "agent", "sig": "b", "score": 0.5, "filtered": False,
                 "value": "", "axis": "not_needed"}],
            "loud": {"cost|tiền điện tháng #": [now - 7 * HOUR, now - 5 * HOUR, now - 2 * HOUR,
                                                now - HOUR],
                     "job|khách nhắn": [now - 3, now - 2, now - 1],
                     "cost|tiền nước tháng #": [now - 9 * HOUR, now - 6 * HOUR, now - 60]},
            "changes": [{"id": f"c{n}", "ts": old + n, "kind": "group", "target": "cost",
                         "from": ("urgent", "all")[n % 2], "to": ("all", "urgent")[n % 2],
                         "reason": "", "set_by": "owner", "label": "", "undone": n == 3}
                        for n in range(11)],
            "dropped": {"chatbot": 3}})
        sent = [{"id": f"s{n}", "ts": now - (9 - n) * DAY, "key": "job|tin vặt", "kind": "bell",
                 "label": "Tin vặt", "sid": f"m{n}", "level": "important", "ev": "", "ev_ts": 0}
                for n in range(5)]
        told = [dict(e, id="t" + e["id"], key="job|đã nói rồi") for e in sent]
        seen = [dict(e, id="o" + e["id"], key="job|hay xem", ev="open", ev_ts=1) for e in sent]
        self.write("push_policy.json", {
            "version": 1, "day": {"date": "2026-03-10", "count": 8}, "sent": sent + told + seen,
            "chat_last": {"chat-1": now - 5 * MINUTE},
            "digest": {"queue": [{"id": "q1", "group": "job", "title": "Chờ", "ts": now - 60}],
                       "last_slot": "2026-03-10 11:30"},
            "act": {"hay kêu": [1, 1, 0, 1]}, "learned": {"job|đã nói rồi": now - DAY}})
        self.rules, self.phone = self.new_rules(), self.new_phone()

    def test_h22_rules_and_modes_decide_as_before(self):
        self.assertEqual(self.ask("Đơn 77 lỗi", level="urgent"), ("filter", "muted"))
        self.assertEqual(self.ask("Báo cáo ngày"), ("filter", "muted"))
        self.assertEqual(self.ask("Báo cáo ngày", level="urgent"), ("ring", ""))
        self.assertEqual(self.ask("Khách nhắn"), ("filter", "repeat"))  # K5 holds for it too
        self.now += 6 * HOUR
        self.assertEqual(self.ask("Khách nhắn", level="info"), ("ring", "always"))
        self.assertEqual(self.ask("Họp", "team", "urgent"), ("ring", ""))  # NAOTA's off
        self.assertEqual(self.ask("Họp", "team"), ("filter", "mode"))
        self.assertEqual(self.ask("Tiền nước", "cost", "info"), ("ring", ""))
        view = self.rules.view()
        self.assertEqual([r["key"] for r in view["rules"]],
                         ["job|khách nhắn", "job|đơn # lỗi", "job|báo cáo ngày"])  # newest first
        chatbot = next(r for r in view["groups"] if r["group"] == "chatbot")
        self.assertEqual((chatbot["dropped"], chatbot["mode"]), (3, "urgent"))
        self.assertFalse((self.dir / "notify_policy.json.bad").exists())

    def test_h22_stored_ring_times_are_still_used(self):
        self.assertEqual(self.ask("Tiền điện tháng 3", "cost"), ("filter", "repeat"))
        self.assertEqual([self.ask("Tiền nước tháng 3", "cost")[0] for _ in range(3)],
                         ["ring", "ring", "filter"])  # one ring of the three was recent
        self.now += HOUR  # 5 hours have become 6
        self.assertEqual(self.ask("Tiền điện tháng 3", "cost"), ("ring", ""))

    def test_h22_stored_button_votes_still_weigh(self):
        out = self.rules.react(self.message("Tin c", "agent"), "sad", "not_needed")  # 2 + 2 + 3
        self.assertEqual([(c["target"], c["to"], c["set_by"]) for c in out["changes"][1:]],
                         [("agent", "off", "core")])

    def test_h22_phone_carries_on(self):
        stats = self.phone.stats()
        self.assertEqual((stats["today"], stats["budget"]), (8, 8))
        self.assertEqual(self.phone.ring("job|x", "X").reason, "budget")  # the count stayed
        self.assertEqual(self.phone.ring("", "Trả lời", kind="answer", sid="chat-1").reason,
                         "repeat")
        self.assertIsNone(self.phone.digest(True))  # the noon digest went out before the update
        self.assertEqual(self.phone.judge_claim("hay kêu", True, "error"), "urgent")  # five runs only
        found, = self.phone.suggest_mutes()  # judged at once from the stored history
        self.assertEqual((found["key"], found["sent"], found["opened"]), ("job|tin vặt", 5, 0))
        self.phone.engage("s4", "open")
        self.assertEqual(self.saved("push_policy.json")["sent"][4]["ev"], "open")
        self.now = at("2026-03-10 17:30")  # the stored one and the one refused above
        self.assertEqual(self.phone.digest(True).title, "2 tin đáng xem trong chuông")

    def test_h23_k19_k20_old_rules_and_changes_stay(self):
        changes = self.rules.view()["changes"]
        self.assertEqual([c["id"] for c in changes[:10]], [f"c{n}" for n in range(10, 0, -1)])
        self.assertTrue(all(c["text"] for c in changes))
        self.assertRaises(NotFound, self.rules.undo, "c3")  # K20: undone once already
        for change in changes[:10]:
            if change["id"] != "c3":
                self.assertTrue(self.rules.undo(change["id"])["undone"])
                self.assertRaises(NotFound, self.rules.undo, change["id"])
        listed = self.new_rules().view()["changes"]  # K20: still listed, marked undone
        self.assertEqual([(c["id"], c["undone"]) for c in listed[:10]],
                         [(f"c{n}", True) for n in range(10, 0, -1)])
        self.now += 3000 * DAY  # H23: age removes neither rules nor changes
        self.rules = self.new_rules()
        self.rules.set_group("other", "all")
        self.assertEqual(len(self.rules.view()["rules"]), 3)
        self.assertEqual(self.ask("Đơn 78 lỗi", level="urgent"), ("filter", "muted"))
        self.assertTrue(self.rules.undo("c0")["undone"])

    def test_k19_newest_changes_first(self):
        made = [self.rules.set_group("job", ("all", "urgent")[n % 2])["id"] for n in range(12)]
        made.append(self.rules.set_rule("job|x", "mute", "X")["id"])
        self.assertEqual([c["id"] for c in self.rules.view()["changes"][:13]], made[::-1])
        self.assertGreaterEqual(rules_module.MAX_CHANGES, 10)


if __name__ == "__main__":
    logging.getLogger("notice_desk").addHandler(logging.NullHandler())
    logging.getLogger("notice_desk").propagate = False
    unittest.main()
