"""Run: python test_bot_jobs.py. Codes in the names (H1..H9, HD, N) are those of mo-ta.md:
HD is the contract section, N the section on wiring, failures and background."""
from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio
import json
import logging
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bot_jobs
from bot_jobs import BotJobs, Sources, make_router, stamp

logging.disable(logging.CRITICAL)
VN = timezone(timedelta(hours=7))


def at(hour, minute=0, second=0, day=10):
    return datetime(2026, 12, day, hour, minute, second, tzinfo=VN).timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.shop = Path(room.name, "shop")
        self.other = Path(room.name, "other")
        self.shop.mkdir()
        self.other.mkdir()
        self.memory = self.shop / "Naota" / "bot-jobs.json"
        self.folders = {"": self.shop, "Shop": self.shop, "shop cu": self.shop, "Other": self.other}
        self.bots = [self.bot("bot_a"), self.bot("bot_b")]
        self.logs = {"bot_a": [], "bot_b": []}
        self.reminders, self.tasks, self.loops = [], [], []
        self.zone = VN
        self.now = at(9, day=20)     # long after the jobs, so findings are final
        self.reads = []
        self.restart()

    def bot(self, ident, **more):
        return {"id": ident, "name": str(ident).upper(), "slug": "s", "icon": "x", "brain": "Shop",
                "agent": {"slug": "sale"}} | more

    def give(self, name):
        value = getattr(self, name)
        if isinstance(value, Exception):
            raise value
        return value

    def read_log(self, bot):
        self.reads.append(bot)
        value = self.logs[bot]
        if isinstance(value, Exception):
            raise value
        return list(value)

    def restart(self):
        self.app = BotJobs(Sources(
            folder=self.folders.get, bots=lambda: self.give("bots"), bot_log=self.read_log,
            reminders=lambda b: self.give("reminders"), tasks=lambda b: self.give("tasks"),
            loops=lambda b: self.give("loops"), owner_tz=lambda: self.give("zone"),
        ), clock=lambda: self.now)

    def jobs(self, brain="Shop"):
        return self.app.report(brain)["jobs"]

    def turn(self, bot, ts, chat="123", **more):
        self.logs[bot].append({"ts": ts, "chat_id": chat, "bo_qua": False, "loi": "",
                               "dap": "ok"} | more)

    def remind(self, ident, made, chat="zalo:123", **more):
        self.reminders.append({"id": ident, "bot_id": "", "created_by": "", "chat_id": chat,
                               "created_at": made} | more)

    def task(self, ident, made, by="chat", chat=""):
        self.tasks.append({"id": ident, "created_by": by, "chat_id": chat, "created_at": made})

    def loop(self, slug, updated, chat="123", **more):
        self.loops.append({"slug": slug, "owner_chat": chat, "updated": updated} | more)

    def saved(self):
        return json.loads(self.memory.read_text(encoding="utf-8"))


class Listing(Base):
    def test_H1_bots_of_this_brain_only(self):
        self.bots = [self.bot("bot_a", name="Zalo chị Hạnh"), self.bot("bot_b", brain="shop cu"),
                     self.bot("bot_c", brain="Other"), self.bot("bot_d", brain="lost")]
        self.assertEqual(self.app.report("Shop")["bots"], [
            {"id": "bot_a", "name": "Zalo chị Hạnh", "icon": "x", "agent": "sale"},
            {"id": "bot_b", "name": "BOT_B", "icon": "x", "agent": "sale"}])
        self.assertEqual([b["id"] for b in self.app.report("Other")["bots"]], ["bot_c"])

    def test_HD_a_nameless_bot_still_has_a_name_and_agent_is_text(self):
        self.bots = [self.bot("bot_a", name=" ", slug="le-tan", agent=None),
                     {"id": "bot_b", "brain": "Shop", "agent": {"slug": 5}, "icon": ["?"]}]
        first, second = self.app.report("Shop")["bots"]
        self.assertEqual((first["name"], first["agent"]), ("le-tan", ""))
        self.assertEqual(second, {"id": "bot_b", "name": "bot_b", "icon": "", "agent": "5"})

    def test_HD_odd_bot_ids_are_ignored(self):
        self.bots = [self.bot(i) for i in ("bot_", "a", "bot_é", "bot_a b", None, 7, ["bot_a"])]
        self.bots += ["junk", None, self.bot("bot_X-1_y")]
        self.assertEqual([b["id"] for b in self.app.report("Shop")["bots"]], ["bot_X-1_y"])

    def test_HD_unknown_brain(self):
        self.assertEqual(self.app.report("nope"), {"ok": False, "bots": [], "jobs": {}})


class Recorded(Base):
    def test_H2_new_jobs_are_trusted_without_reading_logs(self):
        self.remind("1", at(8), bot_id="bot_a")
        self.loop("quet-don", "2026-12-10", bot_id="bot_b")
        self.task("t1", at(8), by="bot:bot_a")
        self.assertEqual(self.jobs(), {"r:1": "bot_a", "l:quet-don": "bot_b", "k:t1": "bot_a"})
        self.assertEqual(self.reads, [])

    def test_H2_the_record_beats_the_logs(self):
        self.turn("bot_b", at(14, 3))
        self.remind("1", at(14, 2), bot_id="bot_a")
        self.assertEqual(self.jobs(), {"r:1": "bot_a"})

    def test_H2_stamp_writes_what_report_reads(self):
        self.remind("1", at(8), **stamp("r", "bot_a"))
        self.loop("x", "2026-12-10", **stamp("l", "bot_a"))
        self.tasks = [{"id": 3} | stamp("k", "bot_a")]
        self.assertEqual(self.jobs(), dict.fromkeys(["r:1", "l:x", "k:3"], "bot_a"))
        self.assertEqual(stamp("k", "Hạnh"), {})

    def test_HD_an_odd_recorded_id_is_ignored(self):
        self.remind("1", at(8), bot_id="hanh")
        self.task("t", at(8), by="bot:hanh")
        self.assertEqual(self.jobs(), {})


class Matching(Base):
    def test_H3_example_from_the_spec(self):
        self.turn("bot_a", at(14, 3))
        self.remind("giao", at(14, 2), "zalo:123")
        self.assertEqual(self.jobs(), {"r:giao": "bot_a"})

    def test_H3_any_moment_of_a_long_turn_but_not_long_before_or_after(self):
        self.turn("bot_a", at(14, 0))
        for name, made in (("start", at(13, 46)), ("end", at(14, 0)),
                           ("before", at(13, 44)), ("after", at(14, 0, 2))):
            self.remind(name, made)
            self.task(name, made)
        self.assertEqual(set(self.jobs()), {"r:start", "r:end", "k:start", "k:end"})

    def test_H3_log_time_cut_to_whole_seconds(self):
        self.turn("bot_a", at(14, 0))
        self.remind("1", at(14, 0) + 0.7)
        self.assertEqual(self.jobs(), {"r:1": "bot_a"})

    def test_H3_a_recipient_must_be_the_same_chat(self):
        self.turn("bot_a", at(14, 3), "123")
        self.turn("bot_a", at(14, 4), None)
        for name, chat in (("same", "123"), ("number", 123), ("other", "zalo:9123"),
                           ("tail", "zalo:23"), ("odd", ["123"]), ("none", None)):
            self.remind(name, at(14, 2), chat)
        self.assertEqual(set(self.jobs()), {"r:same", "r:number", "r:none"})

    def test_HD_channel_prefix(self):
        self.turn("bot_a", at(14, 3), "Zalo:123")
        for chat in ("123", "zalo:123", "telegram:123"):
            self.remind(chat, at(14, 2), chat)
        self.assertEqual(set(self.jobs()), {"r:123", "r:zalo:123"})

    def test_H3_loops_go_by_the_owner_day_and_need_a_recipient(self):
        self.turn("bot_a", at(1, 0))            # still 9 December in UTC
        self.loop("same-day", "2026-12-10")
        self.loop("day-before", "2026-12-09")
        self.loop("nobody", "2026-12-10", "")
        self.loop("other-chat", "2026-12-10", "zalo:9")
        self.loop("no-date", None)
        self.assertEqual(self.jobs(), {"l:same-day": "bot_a"})

    def test_H3_loop_saved_just_before_midnight(self):
        self.turn("bot_a", at(0, 5))
        self.loop("late", datetime(2026, 12, 9).date())   # a YAML header gives a date object
        self.assertEqual(self.jobs(), {"l:late": "bot_a"})

    def test_H4_two_bots_fit(self):
        self.turn("bot_a", at(14, 3), "123")
        self.turn("bot_b", at(14, 4), "456")
        self.remind("no-chat", at(14, 2), "")
        self.remind("chat", at(14, 2), "zalo:456")
        self.assertEqual(self.jobs(), {"r:chat": "bot_b"})

    def test_H4_loop_two_bots_in_one_group_that_day(self):
        self.turn("bot_a", at(8))
        self.turn("bot_b", at(20))
        self.loop("x", "2026-12-10")
        self.assertEqual(self.jobs(), {})

    def test_H4_stays_undecided_after_one_log_is_trimmed(self):
        self.turn("bot_a", at(14, 3))
        self.turn("bot_b", at(14, 4))
        self.remind("1", at(14, 2), "")
        self.assertEqual(self.jobs(), {})
        self.logs["bot_b"] = []
        self.restart()
        self.assertEqual(self.jobs(), {})

    def test_H4_waits_for_a_second_bot_that_is_still_replying(self):
        self.turn("bot_a", at(14, 3))
        self.remind("no-chat", at(14, 2), "")
        self.remind("chat", at(14, 2))
        self.now = at(14, 4)
        self.assertEqual(self.jobs(), {"r:chat": "bot_a"})
        self.assertFalse(self.memory.exists())
        self.turn("bot_b", at(14, 8))
        self.now = at(14, 20)
        self.assertEqual(self.jobs(), {})
        self.assertEqual(set(self.saved()["unsure"]), {"r:chat", "r:no-chat"})

    def test_H5_turns_that_never_ran(self):
        self.turn("bot_a", at(14, 3), bo_qua=True, dap="")
        self.turn("bot_a", at(14, 4), loi="timeout", dap=" ")
        self.remind("1", at(14, 2))
        self.assertEqual(self.jobs(), {})

    def test_H5_an_error_that_still_answered_counts(self):
        self.turn("bot_a", at(14, 3), loi="slow", dap="Dạ xong ạ")
        self.turn("bot_b", at(14, 3), bo_qua=True, dap="")   # and does not make it unclear
        self.remind("1", at(14, 2))
        self.assertEqual(self.jobs(), {"r:1": "bot_a"})

    def test_H6_jobs_the_owner_made(self):
        self.turn("bot_a", at(14, 3))
        self.remind("page", at(14, 2), created_by="dashboard")
        self.task("page", at(14, 2), by="dashboard")
        self.task("none", at(14, 2), by="")
        self.task("chat", at(14, 2))
        self.assertEqual(self.jobs(), {"k:chat": "bot_a"})

    def test_H6_even_when_an_old_memory_says_otherwise(self):
        self.memory.parent.mkdir()
        self.memory.write_text('{"jobs": {"r:1": "bot_a"}}')
        self.remind("1", at(14, 2), created_by="dashboard")
        self.assertEqual(self.jobs(), {})


class Memory(Base):
    def test_H7_outlives_the_log_and_is_not_worked_out_again(self):
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        self.loop("đơn", "2026-12-10")
        self.jobs()
        self.assertEqual(self.saved()["jobs"], {"r:1": "bot_a", "l:đơn": "bot_a"})
        self.logs = {"bot_a": [], "bot_b": []}
        self.turn("bot_b", at(14, 3))
        self.restart()
        self.reads.clear()
        self.assertEqual(self.jobs(), {"r:1": "bot_a", "l:đơn": "bot_a"})
        self.assertEqual(self.reads, [])

    def test_HD_file_already_on_the_customer_machine(self):
        self.memory.parent.mkdir()
        self.memory.write_text(json.dumps({"v": 1, "jobs": {
            "r:1": "bot_a", "k:2": "bot_b", "z:3": "bot_a", "r:4": "", "r:5": {}, "r:6": "x"}}),
            encoding="utf-8-sig")
        self.remind("1", at(8))
        self.assertEqual(self.jobs(), {"r:1": "bot_a", "k:2": "bot_b"})
        self.turn("bot_a", at(14, 3))
        self.remind("7", at(14, 2))
        self.now += 100
        self.jobs()
        self.assertEqual(self.saved(), {"v": 1, "unsure": [], "jobs": {
            "r:1": "bot_a", "k:2": "bot_b", "r:7": "bot_a"}})

    def test_H8_bot_deleted_or_moved_then_back(self):
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        self.remind("2", at(8), bot_id="bot_a")
        self.assertEqual(len(self.jobs()), 2)
        for bots in ([self.bot("bot_b")], [self.bot("bot_a", brain="Other"), self.bot("bot_b")]):
            self.bots = bots
            self.logs["bot_b"] = list(self.logs["bot_a"])
            self.now += 100
            self.assertEqual(self.jobs(), {})
        self.bots = [self.bot("bot_a")]
        self.assertEqual(self.jobs(), {"r:1": "bot_a", "r:2": "bot_a"})

    def test_H7_a_reused_loop_name_does_not_inherit_the_bot(self):
        self.turn("bot_a", at(14, 3))
        self.loop("x", "2026-12-10")
        self.assertEqual(self.jobs(), {"l:x": "bot_a"})
        self.loops = OSError("disk")             # a failed read is not a deletion
        self.assertEqual(self.jobs(), {"l:x": "bot_a"})
        self.loops = []
        self.jobs()
        self.loop("x", "2026-12-19")
        self.assertEqual(self.jobs(), {})

    def test_N_memory_is_capped(self):
        old, bot_jobs.MEMORY_CAP = bot_jobs.MEMORY_CAP, 3
        self.addCleanup(setattr, bot_jobs, "MEMORY_CAP", old)
        self.turn("bot_a", at(14, 3))
        for i in range(5):
            self.remind(i, at(14, 2))
        self.assertEqual(len(self.jobs()), 5)
        self.assertEqual(list(self.saved()["jobs"]), ["r:0", "r:1", "r:2"])
        before = self.memory.stat().st_mtime_ns
        self.assertEqual(len(self.jobs()), 5)
        self.assertEqual(self.memory.stat().st_mtime_ns, before)
        self.reminders = self.reminders[2:]       # gone jobs make room
        self.jobs()
        self.assertEqual(list(self.saved()["jobs"]), ["r:2", "r:3", "r:4"])

    def test_H9_a_file_of_5000_jobs_is_read_kept_and_still_grows(self):
        held = {f"r:old{i}": "bot_a" if i % 2 else "bot_b" for i in range(5000)}
        self.memory.parent.mkdir()
        self.memory.write_text(json.dumps({"jobs": held}), encoding="utf-8")
        self.assertEqual(self.jobs(), held)       # all there, though the reminders are gone
        self.turn("bot_a", at(14, 3))
        self.remind("new", at(14, 2))
        self.now += 100
        self.assertEqual(self.jobs(), held | {"r:new": "bot_a"})
        self.assertEqual(self.saved()["jobs"], held | {"r:new": "bot_a"})
        self.assertGreaterEqual(bot_jobs.MEMORY_CAP, 5000)

    def test_N_memory_cannot_be_written(self):
        (self.shop / "Naota").write_text("a file where the folder should be")
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        self.assertEqual(self.jobs(), {"r:1": "bot_a"})
        self.logs["bot_a"] = []
        (self.shop / "Naota").unlink()
        self.assertEqual(self.jobs(), {"r:1": "bot_a"})
        self.assertEqual(self.saved()["jobs"], {"r:1": "bot_a"})

    def test_N_damaged_memory_is_put_aside(self):
        self.memory.parent.mkdir()
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        for text in ('{"jobs": {"r:9"', "[]", '{"jobs": [1], "unsure": {"a": 1}}'):
            self.memory.write_text(text)
            self.restart()
            self.assertEqual(self.jobs(), {"r:1": "bot_a"}, text)
            self.assertEqual(self.saved()["jobs"], {"r:1": "bot_a"})
        self.assertEqual(self.memory.with_name("bot-jobs.json.bad").read_text(), "[]")


class Background(Base):
    def test_N_one_failed_source_leaves_the_others(self):
        self.turn("bot_a", at(14, 3))
        for broken in ("reminders", "tasks", "loops"):
            self.reminders, self.tasks, self.loops = [], [], []
            self.remind("1", at(14, 2))
            self.task("1", at(14, 2))
            self.loop("1", "2026-12-10")
            setattr(self, broken, OSError("disk"))
            self.memory.unlink(missing_ok=True)
            self.restart()
            self.assertEqual(len(self.jobs()), 2, broken)
        self.zone = "No/Where"
        self.memory.unlink()
        self.restart()
        self.assertEqual(set(self.jobs()), {"r:1", "k:1"})
        self.bots = OSError("disk")
        self.assertEqual(self.app.report("Shop"), {"ok": True, "bots": [], "jobs": {}})

    def test_N_a_failed_log_is_skipped_but_nothing_is_remembered(self):
        self.logs["bot_b"] = OSError("disk")
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        self.assertEqual(self.jobs(), {"r:1": "bot_a"})
        self.assertFalse(self.memory.exists())
        self.logs["bot_b"] = []
        self.turn("bot_b", at(14, 4))
        self.now += 100
        self.assertEqual(self.jobs(), {})

    def test_N_missing_and_odd_fields(self):
        self.logs["bot_a"] = [None, {}, {"ts": "x"}, {"ts": True}, {"ts": float("nan")},
                              {"ts": 10 ** 400}, {"ts": [1]}, {"ts": str(at(14, 3)), "chat_id": 123}]
        odd = [None, {}, {"id": None, "slug": None}]
        self.reminders, self.tasks, self.loops = list(odd), list(odd), list(odd)
        for i, made in enumerate((None, "x", -5, float("inf"), 10 ** 400, at(14, 2) * 1000, [])):
            self.remind(f"odd{i}", made)
        self.loop("odd", "9999-12-31")
        self.loop("odd2", "10/12/2026")
        self.reminders.append({"id": "bare", "created_at": at(14, 2)})
        self.assertEqual(self.jobs(), {"r:bare": "bot_a"})
        json.dumps(self.app.report("Shop"), allow_nan=False)

    def test_N_logs_are_not_read_on_every_poll(self):
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        self.remind("never", at(3))
        for _ in range(50):
            self.jobs()
            self.now += 3
        self.assertEqual(sorted(self.reads), ["bot_a", "bot_b"])
        self.reads.clear()
        self.remind("fresh", self.now)            # may still be claimed: read now and then
        for _ in range(100):
            self.jobs()
            self.now += 3
        self.assertLessEqual(len(self.reads), 2 * (300 / bot_jobs.LOG_REST + 1))

    def test_N_two_brain_names_share_one_state(self):
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        self.assertEqual(self.jobs("Shop"), self.jobs("shop cu"))
        self.assertEqual(len(self.reads), 2)

    def test_N_many_polls_at_once(self):
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        seen = []
        crowd = [threading.Thread(target=lambda: seen.append(self.jobs())) for _ in range(12)]
        for thread in crowd:
            thread.start()
        for thread in crowd:
            thread.join()
        self.assertEqual(seen, [{"r:1": "bot_a"}] * 12)
        self.assertEqual(len(self.reads), 2)
        self.assertEqual(os.listdir(self.memory.parent), ["bot-jobs.json"])

    def test_HD_route_answers_off_the_event_loop(self):
        from fastapi import FastAPI
        self.turn("bot_a", at(14, 3))
        self.remind("1", at(14, 2))
        ran_on, sent = [], []
        self.app._src.folder = lambda b: ran_on.append(threading.get_ident()) or self.folders.get(b)
        web = FastAPI()
        web.include_router(make_router(self.app))
        scope = {"type": "http", "method": "GET", "path": "/tasks/bots", "headers": [],
                 "query_string": b"brain=shop%20cu", "http_version": "1.1", "scheme": "http",
                 "server": ("x", 80), "client": ("x", 1), "root_path": ""}

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)
        asyncio.run(web(scope, receive, send))
        body = json.loads(b"".join(m.get("body", b"") for m in sent))
        self.assertEqual((sent[0]["status"], body["ok"], body["jobs"]), (200, True, {"r:1": "bot_a"}))
        self.assertNotIn(threading.get_ident(), ran_on)


if __name__ == "__main__":
    unittest.main()
