"""Checks for work_log.py and task_stats.py. Run: python tests/python/test_task_stats.py

Each behaviour code of the spec (T1..T28, N1) is named in the test that covers it.
The large ledger is built in a temporary folder at one eighth; NAOTA_FULL_LEDGER=1 runs it at full size.
"Now" is fixed by the fake connector; nothing needs a network or a real account.
"""
import contextlib
import copy
import functools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path

from _paths import SERVER  # noqa: E402  - puts server/ on sys.path

HERE = str(SERVER)
import task_stats as S  # noqa: E402
import work_log  # noqa: E402

TZ = timezone(timedelta(hours=7))


def at(day: str, hm: str = "12:00") -> float:
    return datetime.fromisoformat(f"{day}T{hm}").replace(tzinfo=TZ).timestamp()


class World:
    """One fake brain on disk plus everything the connector would hand in."""

    def __init__(self, now=("2026-08-20", "15:00")):
        self.dir = Path(tempfile.mkdtemp(prefix="stats-test-"))
        self.now = at(*now)
        self.store = {"tasks": [], "projects": [], "prefs": {}, "log": {}}
        self.events, self.board_total, self.reminders = [], 0, []
        self.names = {}
        self.who = {"ok": True, "bots": [], "jobs": {}}
        self.broken, self.calls, self.brains = set(), [], {"main": self.dir}

    def _port(self, name, result):
        def call(*args):
            self.calls.append((name, args))
            if name in self.broken:
                raise RuntimeError(f"{name} is down")
            return result(*args)
        return call

    def _repeat_days(self, task, first, last):
        if "_on" in task:
            return [d for d in map(date.fromisoformat, task["_on"]) if first <= d <= last]
        start = date.fromisoformat(task["date"]) if task.get("date") else first
        return [first + timedelta(days=i) for i in range((last - first).days + 1) if first + timedelta(days=i) >= start]

    def _edit(self, brain, fn):
        fn(self.store)

    def ports(self) -> S.Ports:
        p = self._port
        return S.Ports(
            brain_dir=p("brain_dir", lambda b: self.brains.get(b)),
            read_store=p("read_store", lambda b: self.store),
            edit_store=p("edit_store", self._edit),
            repeat_days=p("repeat_days", self._repeat_days),
            streak=p("streak", lambda t, d: (len(t.get("done_dates") or {}), False)),
            task_tags=p("task_tags", lambda t: t.get("tags", [])),
            board_events=p("board_events", lambda b, a, z: [e for e in self.events if a <= e["ts"] < z]),
            board_done_total=p("board_done_total", lambda b: self.board_total),
            reminders=p("reminders", lambda b: {"reminders": self.reminders}),
            agent_names=p("agent_names", lambda b: self.names),
            who_set=p("who_set", lambda b: self.who),
            tz=lambda: TZ, now=lambda: self.now)

    def stats(self, frm=None, to=None, brain="main", pick=None) -> dict:
        return S.compute_stats(self.ports(), brain, frm, to, pick)

    def count(self, name) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def task(self, **fields) -> dict:
        fields.setdefault("id", f"t{len(self.store['tasks']) + 1}")
        fields.setdefault("title", fields["id"])
        fields.setdefault("kind", "task")
        self.store["tasks"].append(fields)
        return fields

    def run(self, ref, status="ok", day="2026-08-19", hm="10:00", kind="reminder", mode="task", seconds=0, **kw):
        assert work_log.record(self.dir, kind, ref, f"job {ref}", status, seconds, mode, ts=at(day, hm), **kw)

    def loop(self, name, day="2026-08-19", hm="10:00", failed=False):
        folder = self.dir / "Naota" / "loop-log"
        folder.mkdir(parents=True, exist_ok=True)
        body = "Lỗi: không mở được trang" if failed else "Đã chạy xong, không có gì mới."
        with open(folder / f"{day}.md", "a", encoding="utf-8") as f:
            f.write(f"## [{day} {hm}] {name} · loop auto\n{body}\nthêm một dòng\n\n")

    def board(self, job, status="ok", day="2026-08-19", hm="10:00", seconds=0, agent="", agent_name="", **extra):
        self.events.append({"ts": at(day, hm), "status": status, "id": job, "title": f"card {job}",
                            "seconds": seconds, "agent": agent, "agent_name": agent_name, **extra})

    def bot(self, bot_id, name, agent="", jobs=()):
        self.who["bots"].append({"id": bot_id, "name": name, "icon": "", "agent": agent})
        self.who["jobs"].update({key: bot_id for key in jobs})


def agents(answer) -> dict:
    return {row["key"]: row for row in answer["ai"]["agents"]}


class Base(unittest.TestCase):
    def world(self, *args, **kw) -> World:
        w = World(*args, **kw)
        self.addCleanup(shutil.rmtree, w.dir, True)
        return w

    def ledger(self, *lines) -> World:
        w = self.world()
        (w.dir / "Naota").mkdir()
        work_log.log_path(w.dir).write_text("".join(lines), "utf-8", newline="\n")
        return w


class LedgerTests(Base):
    def test_ledger_line_format(self):
        """Section 2 and the work-log.jsonl contract: one appended line, exactly these fields."""
        w = self.world()
        self.assertTrue(work_log.record(w.dir, "reminder", "rem1", "Chào khách buổi sáng", "ok", 12.3456, "task", ts=100.5))
        self.assertTrue(work_log.record(w.dir, "watch", "w1", "Giá đối thủ", "fail"))
        lines = (w.dir / "Naota" / "work-log.jsonl").read_text("utf-8").splitlines()
        self.assertEqual(json.loads(lines[0]), {"ts": 100.5, "kind": "reminder", "ref": "rem1", "title": "Chào khách buổi sáng",
                                                "status": "ok", "seconds": 12.35, "mode": "task"})
        second = json.loads(lines[1])
        self.assertEqual(set(second), {"ts", "kind", "ref", "title", "status", "seconds"})
        self.assertEqual((second["kind"], second["status"], second["seconds"]), ("watch", "fail", 0.0))

    def test_ledger_reads_contract_lines_by_range_and_skips_bad_ones(self):
        w = self.world()
        path = w.dir / "Naota" / "work-log.jsonl"
        path.parent.mkdir(parents=True)
        rows = [
            '{"ts": 1000, "kind": "reminder", "ref": "a", "title": "A", "status": "ok", "seconds": 3, "mode": "notify"}',
            'this line is damaged {',
            '{"ts": 2000, "kind": "party", "ref": "x", "title": "X", "status": "ok", "seconds": 1}',
            '',
            '{"ts": 3000, "kind": "watch", "ref": "b", "title": "B", "status": "stopped", "seconds": 0}',
            '{"ts": 4000, "kind": "reminder", "ref": "c", "title": "C", "status": "retry", "seconds": 9, "mode": "script"}',
        ]
        path.write_text("\n".join(rows) + "\n", "utf-8")
        self.assertEqual([r.ref for r in work_log.read(w.dir)], ["a", "b", "c"])
        self.assertEqual([r.ref for r in work_log.read(w.dir, 1000, 4000)], ["a", "b"])
        first = work_log.read(w.dir)[0]
        self.assertEqual((first.stat_kind, first.seconds, first.mode), ("notify", 3.0, "notify"))
        self.assertEqual(work_log.read(self.world().dir), [])

    def test_ledger_sees_lines_appended_after_a_read(self):
        w = self.world()
        w.run("a")
        self.assertEqual(len(work_log.read(w.dir)), 1)
        w.run("b")
        self.assertEqual([r.ref for r in work_log.read(w.dir)], ["a", "b"])

    def test_ledger_never_breaks_the_caller(self):
        """Section 2: recording must not raise, whatever the disk does."""
        w = self.world()
        blocker = w.dir / "not-a-folder"
        blocker.write_text("x")
        with self.assertLogs("naota.work_log", "WARNING"):
            self.assertFalse(work_log.record(blocker, "reminder", "r", "t", "ok"))
        with self.assertLogs("naota.work_log", "WARNING"):
            self.assertFalse(work_log.record(w.dir, "party", "r", "t", "ok"))
        real_open = work_log.open if hasattr(work_log, "open") else None
        work_log.open = lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device"))
        try:
            with self.assertLogs("naota.work_log", "WARNING"):
                self.assertFalse(work_log.record(w.dir, "reminder", "r", "t", "ok"))
        finally:
            if real_open is None:
                del work_log.open
        self.assertTrue(work_log.record(w.dir, "reminder", "r", "t", "ok"))

    def test_ledger_survives_a_half_written_line(self):
        w = self.world()
        w.run("a")
        with open(w.dir / "Naota" / "work-log.jsonl", "ab") as f:
            f.write(b'{"ts": 5, "kind": "remin')  # power cut in the middle of a line
        w.run("b")
        self.assertEqual([r.ref for r in work_log.read(w.dir)], ["a", "b"])

    def test_ledger_trim_keeps_the_newest_and_the_lifetime_total(self):
        """Section 2: the ledger must stop growing; the lifetime number on the page must not drop."""
        w = self.world()
        for i in range(300):
            w.run(f"r{i}", hm=f"{i // 60:02d}:{i % 60:02d}", max_bytes=6000, keep_bytes=3000)
        path = w.dir / "Naota" / "work-log.jsonl"
        self.assertLess(path.stat().st_size, 6200)
        rows = work_log.read(w.dir)
        self.assertLess(len(rows), 60)
        self.assertEqual(rows[-1].ref, "r299")
        self.assertEqual(len(path.read_bytes().splitlines()), len(rows))  # every kept line is whole
        answer = w.stats()
        self.assertEqual(answer["ai"]["saved_total"], 300 * 10)
        self.assertEqual(answer["ai"]["done"], len(rows))

    def test_ledger_power_cut_during_trim(self):
        """Section 2: a cut between the two steps of a trim leaves a readable ledger, nothing counted twice."""
        w = self.world()
        for i in range(40):
            w.run(f"r{i}", hm=f"00:{i:02d}")
        real_replace, seen = os.replace, []

        def cut_power(src, dst):
            seen.append(dst)
            if str(dst).endswith("work-log.jsonl"):
                raise OSError("power cut")
            return real_replace(src, dst)

        work_log.os.replace = cut_power
        try:
            with self.assertLogs("naota.work_log", "WARNING"):
                self.assertTrue(work_log.record(w.dir, "reminder", "r40", "t", "ok", ts=at("2026-08-19", "00:40"),
                                                max_bytes=2000, keep_bytes=1000))
        finally:
            work_log.os.replace = real_replace
        self.assertEqual(len(seen), 2)  # totals were saved, the log swap was the step that died
        self.assertEqual(len(work_log.read(w.dir)), 41)
        self.assertEqual(w.stats()["ai"]["saved_total"], 41 * 10)
        w.run("r41", hm="00:41", max_bytes=2000, keep_bytes=1000)  # the next run finishes the trim
        self.assertLess(len(work_log.read(w.dir)), 15)
        self.assertEqual(w.stats()["ai"]["saved_total"], 42 * 10)


def garden() -> World:
    """The worked example of the spec: two chatbots, one with an agent this brain has, one without."""
    w = World()
    w.names = {"tu-van": "Tư vấn"}
    w.bot("bot_lan", "Vườn Lan", "tu-van", ["r:rem_lan"])
    w.bot("bot_go", "Xưởng Gỗ", "thu-kho", ["l:kiem-kho", "r:rem_go"])
    for hm in ("08:00", "09:00", "10:00"):
        w.run("rem_lan", hm=hm)
    w.run("rem_lan", "fail", hm="11:00")
    w.loop("kiem-kho", hm="07:00")
    w.loop("kiem-kho", hm="19:00")
    w.run("rem_go", mode="notify", hm="12:00")
    w.run("rem_chu", hm="13:00")
    w.run("rem_chu", "retry", hm="14:00")
    return w


class AgentTests(Base):
    def tearDown(self):
        S._loop_cache.clear()

    def one_bot(self, key) -> World:
        w = self.world()
        w.bot("bot_go", "Xưởng Gỗ", "", [key])
        return w

    def test_t1_board_job_set_by_a_chatbot(self):
        w = self.one_bot("k:card7")
        w.board("card7")
        w.board("card8")
        rows = agents(w.stats())
        self.assertEqual((rows["bot:bot_go"]["n"], rows["bot:bot_go"]["name"], rows["bot:bot_go"]["minutes"]), (1, "Xưởng Gỗ", 20))
        self.assertEqual(rows["core"]["n"], 1)

    def test_t1_reminder_in_the_ledger_set_by_a_chatbot(self):
        w = self.one_bot("r:rem5")
        w.run("rem5")
        self.assertEqual(agents(w.stats())["bot:bot_go"]["n"], 1)
        self.assertNotIn("core", agents(w.stats()))

    def test_t1_notify_only_reminder_set_by_a_chatbot(self):
        w = self.one_bot("r:rem6")
        w.run("rem6", mode="notify")
        answer = w.stats()
        self.assertEqual((agents(answer)["bot:bot_go"]["n"], agents(answer)["bot:bot_go"]["minutes"]), (1, 2))
        self.assertEqual(answer["ai"]["by_kind"]["notify"], {"n": 1, "minutes": 2})

    def test_t1_old_reminder_only_in_the_reminder_store(self):
        w = self.one_bot("r:old1")
        w.who["jobs"]["r:old2"] = "bot_go"
        w.reminders = [
            {"id": "old1", "label": "Nhắc nhập hàng", "text": "", "mode": "task", "fired_at": at("2026-08-18"), "error": None},
            {"id": "old2", "label": "Nhắc đóng quán", "text": "", "mode": "notify", "fired_at": at("2026-08-17"), "error": "timeout"},
            {"id": "old3", "label": "Của chủ", "text": "", "mode": "task", "fired_at": at("2026-08-16"), "error": ""},
            {"id": "never", "label": "Chưa chạy", "text": "", "mode": "task", "fired_at": None, "error": None},
        ]
        answer = w.stats()
        self.assertEqual({k: (r["n"], r["fail"]) for k, r in agents(answer).items()}, {"bot:bot_go": (1, 1), "core": (1, 0)})
        self.assertEqual(answer["ai"]["rel"], {"ok": 2, "retry": 0, "ask": 0, "fail": 1})

    def test_t1_loop_set_by_a_chatbot(self):
        w = self.one_bot("l:kiem-kho")
        w.loop("kiem-kho")
        w.loop("kiem-kho", hm="11:00", failed=True)
        w.loop("viec-cua-chu", hm="12:00")
        rows = agents(w.stats())
        self.assertEqual((rows["bot:bot_go"]["n"], rows["bot:bot_go"]["fail"], rows["bot:bot_go"]["minutes"]), (1, 1, 5))
        self.assertEqual(rows["core"]["n"], 1)

    def test_t1_page_watch_is_never_a_chatbot_job(self):
        w = self.one_bot("r:w1")
        w.who["jobs"].update({"w:w1": "bot_go", "": "bot_go", "k:w1": "bot_go", "l:w1": "bot_go"})
        w.run("w1", kind="watch", mode=None)
        self.assertEqual(list(agents(w.stats())), ["core"])

    def test_t2_chatbot_work_goes_to_its_agent_only_when_the_brain_has_it(self):
        w = garden()
        self.addCleanup(shutil.rmtree, w.dir, True)
        rows = agents(w.stats())
        self.assertEqual(set(rows), {"tu-van", "bot:bot_go", "core"})
        self.assertNotIn("thu-kho", rows)  # an agent this brain does not have never gets a row
        self.assertEqual(rows["tu-van"]["name"], "Tư vấn")
        self.assertEqual(rows["bot:bot_go"]["name"], "Xưởng Gỗ")
        self.assertEqual(rows["core"]["name"], "")

    def test_t3_done_ok_fail_columns_and_order(self):
        w = garden()
        self.addCleanup(shutil.rmtree, w.dir, True)
        answer = w.stats()
        self.assertEqual(answer["ai"]["agents"], [
            {"key": "tu-van", "name": "Tư vấn", "n": 3, "ok": 3, "fail": 1, "minutes": 30},
            {"key": "bot:bot_go", "name": "Xưởng Gỗ", "n": 3, "ok": 3, "fail": 0, "minutes": 12},
            {"key": "core", "name": "", "n": 1, "ok": 1, "fail": 0, "minutes": 10},
        ])
        self.assertEqual(answer["ai"]["rel"], {"ok": 7, "retry": 1, "ask": 0, "fail": 1})
        self.assertEqual(answer["ai"]["done"], 7)

    def test_t3_retry_and_ask_fill_no_column_and_most_done_comes_first(self):
        w = self.world()
        w.board("a", "ask", agent="ke-toan", agent_name="Kế toán")
        w.board("b", "retry", agent="ke-toan", agent_name="Kế toán")
        w.board("c", "fail", agent="viet-bai", agent_name="Viết bài")
        for job in ("d", "e"):
            w.board(job, agent="cskh")
        w.board("f")
        w.names = {"cskh": "Chăm sóc khách"}
        answer = w.stats()
        self.assertEqual([(r["key"], r["name"], r["n"], r["ok"], r["fail"]) for r in answer["ai"]["agents"]],
                         [("cskh", "Chăm sóc khách", 2, 2, 0), ("core", "", 1, 1, 0), ("ke-toan", "Kế toán", 0, 0, 0),
                          ("viet-bai", "Viết bài", 0, 0, 1)])
        self.assertEqual(answer["ai"]["rel"], {"ok": 3, "retry": 1, "ask": 1, "fail": 1})

    def test_t18_a_doer_that_only_waits_for_the_owner_has_a_row_of_zeros(self):
        w = self.world()
        w.names = {"soan-don": "Soạn đơn"}
        w.board("a", "ask", agent="soan-don", seconds=40)
        w.board("b", "ask", agent="soan-don", hm="11:00")
        w.board("c", "retry", agent="thu-lai", agent_name="Thử lại")  # only retries: no row
        w.bot("bot_go", "Xưởng Gỗ", "", ["k:d"])
        w.board("d", "ask", hm="12:00")  # a chatbot's job waiting for the owner shows the chatbot
        for hm in ("06:00", "07:00", "08:00", "09:00"):
            w.run("rem_chu", hm=hm)
        answer = w.stats()
        self.assertEqual(answer["ai"]["agents"], [
            {"key": "core", "name": "", "n": 4, "ok": 4, "fail": 0, "minutes": 40},
            {"key": "bot:bot_go", "name": "Xưởng Gỗ", "n": 0, "ok": 0, "fail": 0, "minutes": 0},
            {"key": "soan-don", "name": "Soạn đơn", "n": 0, "ok": 0, "fail": 0, "minutes": 0}])
        self.assertEqual((answer["ai"]["done"], answer["ai"]["avg_seconds"], sum(answer["ai"]["hours"])), (4, 0, 4))
        w.events = [e for e in w.events if e["id"] == "a"]  # the single board event of the period is an `ask`
        self.assertEqual(agents(w.stats("2026-08-19", "2026-08-19"))["soan-don"],
                         {"key": "soan-don", "name": "Soạn đơn", "n": 0, "ok": 0, "fail": 0, "minutes": 0})
        self.assertNotIn("soan-don", agents(w.stats("2026-08-20", "2026-08-20")))  # outside the period: no row

    def test_agent_of_the_board_wins_over_the_chatbot_that_set_the_job(self):
        w = self.one_bot("k:card1")
        w.board("card1", agent="cskh", agent_name="Chăm sóc khách")
        self.assertEqual(list(agents(w.stats())), ["cskh"])

    def test_agent_names_down_keeps_rows_in_place_with_empty_names(self):
        w = garden()
        self.addCleanup(shutil.rmtree, w.dir, True)
        w.board("card1", agent="cskh")
        w.broken.add("agent_names")
        with self.assertLogs("naota.task_stats", "WARNING"):
            answer = w.stats()
        # The board's own agent keeps its row with an empty name. A chatbot's agent cannot be
        # confirmed for this brain, so its work shows under the chatbot (T2: never an unknown agent row).
        self.assertEqual([(r["key"], r["name"], r["n"], r["fail"]) for r in answer["ai"]["agents"]],
                         [("bot:bot_lan", "Vườn Lan", 3, 1), ("bot:bot_go", "Xưởng Gỗ", 3, 0), ("cskh", "", 1, 0), ("core", "", 1, 0)])
        self.assertEqual((answer["ai"]["done"], answer["ai"]["saved"]), (8, 72))

    def test_t12_answer_in_contract_format_is_asked_once(self):
        w = garden()
        self.addCleanup(shutil.rmtree, w.dir, True)
        w.who = json.loads(json.dumps({  # exactly what GET /tasks/bots returns
            "ok": True,
            "bots": [{"id": "bot_lan", "name": "Vườn Lan", "icon": "🌿", "agent": "tu-van"},
                     {"id": "bot_go", "name": "Xưởng Gỗ", "icon": "🪵", "agent": ""}],
            "jobs": {"r:rem_lan": "bot_lan", "l:kiem-kho": "bot_go", "r:rem_go": "bot_go", "r:rem_chu": "bot_ma"}}))
        rows = agents(w.stats())
        self.assertEqual({k: r["n"] for k, r in rows.items()}, {"tu-van": 3, "bot:bot_go": 3, "core": 1})  # bot_ma is unknown: core
        self.assertEqual(w.count("who_set"), 1)
        self.assertEqual([args for name, args in w.calls if name == "who_set"], [("main",)])

    def test_t12_a_failed_answer_means_no_chatbot_set_anything(self):
        for case in ("raise", {"ok": False, "bots": [], "jobs": {}}, {"ok": True, "bots": [{"id": "bot_lan", "name": "x"}]},
                     {"ok": True, "jobs": {"r:rem_lan": "bot_lan"}}, None, "nonsense"):
            w = garden()
            self.addCleanup(shutil.rmtree, w.dir, True)
            if case == "raise":
                w.broken.add("who_set")
            else:
                w.who = case
            with self.assertLogs("naota.task_stats", "WARNING"):
                answer = w.stats()
            self.assertEqual({k: (r["n"], r["fail"]) for k, r in agents(answer).items()}, {"core": (7, 1)}, case)
            self.assertEqual(answer["ai"]["done"], 7)
            self.assertEqual(answer["ai"]["saved"], 4 * 10 + 2 * 5 + 2)

    def test_t12_not_asked_when_nothing_could_belong_to_a_chatbot(self):
        w = self.world()
        w.board("card1", agent="cskh", agent_name="Chăm sóc khách")
        w.run("w1", kind="watch", mode=None)
        w.stats()
        self.assertEqual(w.count("who_set"), 0)

    def test_t14_one_answer_covers_board_reminder_and_loop_keys(self):
        fields = [f for f in S.Ports.__dataclass_fields__ if "who" in f or "bot" in f or "owner" in f]
        self.assertEqual(fields, ["who_set"])  # the connector has exactly one way to say who set a job
        w = self.world()
        w.bot("b1", "Bot Bảng", "", ["k:card1"])
        w.bot("b2", "Bot Hẹn", "", ["r:rem1"])
        w.bot("b3", "Bot Lặp", "", ["l:vong1"])
        w.board("card1")
        w.run("rem1")
        w.loop("vong1")
        answer = w.stats()
        self.assertEqual({k: r["n"] for k, r in agents(answer).items()}, {"bot:b1": 1, "bot:b2": 1, "bot:b3": 1})
        self.assertEqual(w.count("who_set"), 1)


class NaotaSideTests(Base):
    def tearDown(self):
        S._loop_cache.clear()

    def test_t4_average_seconds_only_from_finished_runs_with_a_run_time(self):
        w = self.world()
        w.board("a", seconds=45)
        w.board("b", seconds=75)
        for i in range(4):
            w.run(f"n{i}", mode="notify")  # finished, no run time recorded
        w.board("c", "fail", seconds=300)
        w.board("d", "fail", seconds=300)
        w.board("e", "retry", seconds=500)
        w.board("f", "ask", seconds=900)
        w.board("g", seconds=None)
        self.assertEqual(w.stats()["ai"]["avg_seconds"], 60)
        empty = self.world().stats()["ai"]["avg_seconds"]
        self.assertEqual((empty, type(empty)), (0, int))

    def test_kinds_hours_night_reliability_and_minutes(self):
        w = self.world()
        w.store["prefs"]["minutes"] = {"kanban": 30}
        w.board("a", hm="23:10")
        w.board("b", hm="06:59")
        w.board("c", hm="07:00")
        w.board("team1", hm="09:00", team=True)   # Team work is not counted here
        w.board("d", "stopped", hm="09:00")       # the owner stopped it
        w.run("w1", kind="watch", mode=None, hm="22:00")
        w.run("w1", "stopped", kind="watch", mode=None, hm="22:30")
        w.run("r1", "retry", hm="03:00")
        w.loop("vong", hm="14:00")
        ai = w.stats()["ai"]
        self.assertEqual(ai["by_kind"], {"kanban": {"n": 3, "minutes": 90}, "reminder": {"n": 0, "minutes": 0},
                                         "notify": {"n": 0, "minutes": 0}, "loop": {"n": 1, "minutes": 5},
                                         "watch": {"n": 1, "minutes": 3}})
        self.assertEqual((ai["done"], ai["saved"], ai["night"]), (5, 98, 3))
        self.assertEqual((ai["hours"][23], ai["hours"][6], ai["hours"][7], ai["hours"][22], ai["hours"][14]), (1, 1, 1, 1, 1))
        self.assertEqual((len(ai["hours"]), sum(ai["hours"])), (24, 5))
        self.assertEqual(ai["rel"], {"ok": 5, "retry": 1, "ask": 0, "fail": 0})

    def test_share_previous_period_and_handoffs(self):
        w = self.world()
        self.assertEqual((w.stats()["ai"]["share"], w.stats()["ai"]["prev_share"]), (0, 0))  # nothing on either side
        w.board("a", day="2026-08-19")
        w.board("b", day="2026-08-10")
        w.board("c", day="2026-08-09")
        w.task(status="done", done_at=at("2026-08-18"))
        for d in ("2026-08-15", "2026-08-16", "2026-08-17"):
            w.task(status="done", done_at=at(d))
        w.task(status="done", done_at=at("2026-08-08"))
        w.store["log"]["handoffs"] = [at("2026-08-14", "00:00"), at("2026-08-20", "23:59"), at("2026-08-13", "23:59"), at("2026-08-01")]
        answer = w.stats()
        self.assertEqual(answer["prev"], {"from": "2026-08-07", "to": "2026-08-13"})
        ai = answer["ai"]
        self.assertEqual((ai["done"], ai["prev_done"], ai["share"], ai["prev_share"]), (1, 2, 20, 67))
        self.assertEqual((ai["saved"], ai["prev_saved"], ai["handoffs"], ai["prev_handoffs"]), (20, 40, 2, 1))
        self.assertEqual((answer["me"]["done"], answer["me"]["prev_done"]), (4, 1))

    def test_ledger_and_reminder_store_are_not_counted_twice(self):
        """Section 3: the two clocks may differ, so the same run is matched by reminder id."""
        w = self.world()
        w.run("rem1", hm="10:00")
        w.run("rem2", "stopped", hm="11:00")
        w.reminders = [
            {"id": "rem1", "label": "A", "text": "", "mode": "task", "fired_at": at("2026-08-19", "09:59") - 7.3, "error": None},
            {"id": "rem2", "label": "B", "text": "", "mode": "task", "fired_at": at("2026-08-19", "11:00"), "error": None},
            {"id": "rem3", "label": "C", "text": "", "mode": "task", "fired_at": at("2026-08-18"), "error": None},
        ]
        ai = w.stats()["ai"]
        self.assertEqual((ai["done"], ai["by_kind"]["reminder"]["n"], ai["saved_total"]), (2, 2, 20))

    def test_lifetime_total_adds_every_source(self):
        w = self.world()
        w.board_total = 1000
        w.loop("vong", day="2024-01-05")
        w.loop("vong", day="2024-01-05", hm="11:00", failed=True)
        w.loop("vong", day="2026-08-19")
        w.run("rem1", day="2025-03-01")
        w.run("rem1", "fail", day="2025-03-02")
        w.run("n1", mode="notify", day="2025-03-03")
        w.run("w1", kind="watch", mode=None, day="2025-03-04")
        w.reminders = [{"id": "xua", "label": "X", "text": "", "mode": "notify", "fired_at": at("2023-05-05"), "error": None}]
        ai = w.stats()["ai"]
        self.assertEqual(ai["saved_total"], 1000 * 20 + 2 * 5 + 10 + 2 + 3 + 2)
        self.assertEqual((ai["done"], ai["saved"]), (1, 5))

    def test_a_broken_source_counts_as_empty_and_is_logged(self):
        w = self.world()
        w.board("a")
        w.run("rem1")
        w.loop("vong")
        w.task(status="done", done_at=at("2026-08-19"))
        for source, left in (("board_events", 2), ("board_done_total", 3), ("reminders", 3), ("read_store", 3)):
            w.broken = {source}
            with self.assertLogs("naota.task_stats", "WARNING") as logs:
                answer = w.stats()
            self.assertTrue(answer["ok"], source)
            self.assertEqual(answer["ai"]["done"], left, source)
            self.assertIn("failed", logs.output[0])
        self.assertEqual(answer["me"]["done"], 0)  # the store was down: the owner side is empty, Naota's is not
        w.broken = set()
        (w.dir / "Naota" / "loop-log" / "2026-08-18.md").mkdir()  # an unreadable day file
        with self.assertLogs("naota.task_stats", "WARNING"):
            self.assertEqual(w.stats()["ai"]["done"], 2)

    def test_other_brains_do_not_leak_in(self):
        w, other = self.world(), self.world()
        w.brains["shop-b"] = other.dir
        other.run("rem9")
        other.loop("vong9")
        w.run("rem1")
        self.assertEqual(w.stats()["ai"]["done"], 1)
        self.assertEqual(w.stats(brain="shop-b")["ai"]["done"], 2)
        self.assertEqual({args[0] for name, args in w.calls if name in ("board_events", "read_store", "who_set")}, {"main", "shop-b"})

    def test_loop_log_contract_lines(self):
        """The loop-log contract: header line, owner's clock, a body starting with 'Lỗi:' is a failed run."""
        w = self.world()
        folder = w.dir / "Naota" / "loop-log"
        folder.mkdir(parents=True)
        (folder / "2026-08-19.md").write_text(
            "# Nhật ký\n\n## [2026-08-19 23:30] don-kho · loop auto · 12s\nĐã dọn 3 mục.\nLỗi: dòng này không phải dòng đầu\n\n"
            "## [2026-08-19 02:15] don-kho · loop auto\n\nLỗi: hết hạn mức\n\n## Ghi chú tay\nLỗi: không phải lượt chạy\n"
            "## [2026-08-19 05:00] soan-bai · loop suggest\n", "utf-8")
        (folder / "ghi-chu.md").write_text("## [2026-08-19 05:00] khac · loop auto\nxong\n", "utf-8")
        ai = w.stats()["ai"]
        self.assertEqual((ai["by_kind"]["loop"]["n"], ai["rel"]["fail"], ai["hours"][23], ai["hours"][5]), (2, 1, 1, 1))


class OwnerSideTests(Base):
    def test_t5_latest_charts_end_on_the_last_day_of_the_period(self):
        w = self.world()  # today is 20/08
        w.task(status="done", done_at=at("2026-07-31", "09:00"))
        w.task(status="done", done_at=at("2026-07-10", "10:00"))
        w.task(status="done", done_at=at("2026-07-01", "11:00"))
        w.task(status="done", done_at=at("2026-08-10", "13:00"))
        w.run("rem1", day="2026-07-31")
        w.run("rem1", day="2026-08-05")
        ticked = [f"2026-07-{d:02d}" for d in range(2, 32, 2)]  # 15 of the 30 days up to 31/07
        w.task(id="h1", habit={"start": "2026-06-01"}, done_dates={d: {"at": at(d, "06:00"), "by": "me"} for d in ticked})
        answer = w.stats("2026-07-01", "2026-07-31")
        heat, weeks = answer["me"]["heat"], answer["weeks"]
        self.assertEqual((len(heat), heat[0]["d"], heat[-1]), (84, "2026-05-09", {"d": "2026-07-31", "n": 1}))
        self.assertEqual(sum(cell["n"] for cell in heat), 3 + 15)
        self.assertEqual((len(weeks), weeks[-1]["from"], weeks[-1]["to"], weeks[0]["from"]), (8, "2026-07-25", "2026-07-31", "2026-06-06"))
        self.assertEqual((weeks[-1]["me"], weeks[-1]["ai"], weeks[-1]["saved"]), (1 + 3, 1, 10))
        self.assertEqual(sum(week["ai"] for week in weeks), 1)
        self.assertEqual((answer["me"]["gold"][9], answer["me"]["gold"][10], answer["me"]["gold"][11], answer["me"]["gold"][13]), (1, 1, 0, 0))
        self.assertEqual(answer["me"]["gold"][6], 14)  # 28 days back from 31/07 start on 04/07
        self.assertEqual(answer["me"]["hours"][11], 1)
        habit = answer["me"]["habits"][0]
        self.assertEqual((habit["id"], habit["rate"], habit["done"], habit["sched"]), ("h1", 50, 15, 30))

    def test_t5_habit_rate_ignores_the_future_and_today_not_yet_ticked(self):
        w = self.world()
        days = [f"2026-08-{d:02d}" for d in range(11, 20)]  # started 11/08, ticked every day up to yesterday
        w.task(id="h1", habit={"start": "2026-08-11"}, done_dates={d: {"at": at(d), "by": "me"} for d in days})
        w.task(id="h2", habit={"start": "2026-08-25"}, done_dates={})
        w.task(id="h3", habit={"start": "2026-08-01", "off": True}, done_dates={})
        w.task(id="h4", habit={"start": "2026-08-18"}, done_dates={"2026-08-20": {"at": at("2026-08-20"), "by": "me"}})
        for to in ("2026-08-20", "2026-08-31"):
            rows = {h["id"]: h for h in w.stats("2026-08-01", to)["me"]["habits"]}
            self.assertEqual(set(rows), {"h1", "h2", "h4"})
            self.assertEqual((rows["h1"]["rate"], rows["h1"]["done"], rows["h1"]["sched"], rows["h1"]["cur"]), (100, 9, 9, 9))
            self.assertEqual((rows["h2"]["rate"], rows["h2"]["sched"]), (None, 0))  # no scheduled day yet: empty, not 0
            self.assertEqual((rows["h4"]["rate"], rows["h4"]["done"], rows["h4"]["sched"], rows["h4"]["frozen"]), (33, 1, 3, False))

    def test_t6_appointments_need_an_end_time_that_has_passed(self):
        w = self.world()  # now is 20/08 15:00
        w.task(kind="appt", date="2026-08-19")                                    # no clock time: never counted
        w.task(kind="appt", date="2026-08-19", time="09:00")                      # start is also the end
        w.task(kind="appt", date="2026-08-20", time="14:00", end="16:00")         # not over yet
        w.task(kind="appt", date="2026-08-20", time="10:00", end="11:00")
        w.task(kind="appt", date="2026-08-20", time="15:30")                      # starts later today
        w.task(kind="appt", date="2026-08-18", time="08:00", end="08:30", repeat="daily")  # 18, 19, 20
        w.task(kind="appt", date="2026-08-18", repeat="daily")                    # repeating, no clock time
        w.task(kind="appt", date="2026-08-17", time="09:00", status="cancelled")
        w.task(kind="appt", date="2026-08-17", time="23:00", end="01:00")         # over at 01:00 on the 18th
        me = w.stats()["me"]
        self.assertEqual((me["appts"], me["done"]), (6, 6))
        self.assertEqual([me["by_day"][d]["appt"] for d in ("2026-08-17", "2026-08-18", "2026-08-19", "2026-08-20")], [0, 2, 2, 2])
        self.assertEqual(me["heat"][-1], {"d": "2026-08-20", "n": 2})

    def test_t7_appointments_are_left_out_of_both_hour_charts(self):
        w = self.world()
        w.task(kind="appt", date="2026-08-19", time="09:00", end="10:00")
        w.task(kind="appt", date="2026-08-01", time="09:00", end="10:00")
        w.task(status="done", done_at=at("2026-08-19", "10:30"))
        w.task(status="done", done_at=at("2026-08-01", "21:05"))
        w.task(repeat="daily", done_dates={"2026-08-18": {"at": at("2026-08-18", "07:45"), "by": "naota"}})
        me = w.stats()["me"]
        self.assertEqual((me["done"], me["appts"], sum(me["hours"]), len(me["hours"])), (3, 1, 2, 24))
        self.assertEqual((me["hours"][10], me["hours"][7], me["hours"][9]), (1, 1, 0))
        self.assertEqual((sum(me["gold"]), me["gold"][21], me["gold"][9], len(me["gold"])), (3, 1, 0, 24))

    def test_t8_old_tick_without_time_or_name_still_counts_on_its_day(self):
        w = self.world()
        w.task(id="h1", habit={"start": "2026-01-01"}, done_dates={"2026-08-18": {}, "2026-08-17": True, "2026-08-16": {"by": "naota"}})
        w.task(id="r1", repeat="weekly", done_dates={"2026-08-18": {}})
        me = w.stats()["me"]
        self.assertEqual((me["done"], me["habit_done"], me["naota_ticks"]), (4, 3, 1))
        self.assertEqual(me["by_day"]["2026-08-18"], {"task": 1, "habit": 1, "appt": 0})
        self.assertEqual(me["by_day"]["2026-08-17"], {"task": 0, "habit": 1, "appt": 0})
        self.assertEqual({c["d"]: c["n"] for c in me["heat"] if c["n"]}, {"2026-08-16": 1, "2026-08-17": 1, "2026-08-18": 2})
        self.assertEqual((me["hours"][14], sum(me["hours"]), me["gold"][14]), (4, 4, 4))  # our choice: early afternoon

    def test_on_time_overdue_and_who_ticked(self):
        w = self.world()
        self.assertEqual((w.stats()["me"]["on_time"], w.stats()["me"]["prev_on_time"]), (None, None))  # nothing to judge: empty
        w.task(status="done", date="2026-08-19", done_at=at("2026-08-19", "23:50"))                # on the day
        w.task(status="done", date="2026-08-25", done_at=at("2026-08-18"), done_by="naota")         # early
        w.task(status="done", date="2026-08-15", done_at=at("2026-08-16", "00:10"))                # late
        w.task(status="done", done_at=at("2026-08-17"))                                             # no due day: not judged
        w.task(status="done", date="2026-08-01", done_at=at("2026-08-12"))                          # previous period, late
        w.task(repeat="daily", date="2026-08-01", done_dates={"2026-08-19": {"at": at("2026-08-20"), "by": "me"}})
        w.task(date="2026-08-19")                           # open and past due
        w.task(date="2026-08-20")                           # due today: not overdue
        w.task(date="2026-08-10", status="cancelled")
        w.task(kind="appt", date="2026-08-10")              # appointments are never overdue
        w.task(repeat="daily", date="2026-08-01")
        me = w.stats()["me"]
        self.assertEqual((me["on_time"], me["prev_on_time"], me["overdue"], me["naota_ticks"], me["done"]), (67, 0, 1, 1, 5))

    def test_tags_count_one_off_tasks_only(self):
        w = self.world()
        w.store["projects"] = [{"id": "p1", "name": "Cửa hàng", "color": "#FCCB1D"}, {"id": "p2", "name": "Nhà", "color": "#009FE3"},
                               {"id": "p3", "name": "Trống", "color": "#000"}]
        w.task(tags=["p1", "p2"], status="done", done_at=at("2020-01-01"))
        w.task(tags=["p1"])
        w.task(tags=["p1"], status="cancelled")
        w.task(tags=["p1"], repeat="daily")
        w.task(tags=["p3"], kind="appt", date="2026-08-19", time="09:00")
        self.assertEqual(w.stats()["me"]["projects"], [{"id": "p1", "name": "Cửa hàng", "color": "#FCCB1D", "done": 1, "total": 2},
                                                       {"id": "p2", "name": "Nhà", "color": "#009FE3", "done": 1, "total": 1}])

    def test_t10_often_moved_tasks_most_moved_first(self):
        w = self.world()
        w.task(id="one", moves=1)
        w.task(id="two", moves=2)
        w.task(id="three", moves=3)
        w.task(id="nine", moves=9)
        w.task(id="done", moves=20, status="done", done_at=at("2026-08-19"))
        w.task(id="gone", moves=20, status="cancelled")
        w.task(id="appt", moves=20, kind="appt", date="2026-08-30", time="09:00")
        w.task(id="again", moves=20, repeat="daily")
        for name in ("c", "a", "b"):
            w.task(id=f"five-{name}", title=f"Việc {name}", moves=5)
        w.task(id="four", moves=4)
        w.task(id="none")
        delayed = w.stats()["me"]["delayed"]
        self.assertEqual([(d["id"], d["moves"]) for d in delayed],
                         [("nine", 9), ("five-a", 5), ("five-b", 5), ("five-c", 5), ("four", 4)])
        self.assertEqual(set(delayed[0]), {"id", "title", "moves"})
        w.store["tasks"] = [t for t in w.store["tasks"] if not t["id"].startswith("five")]
        self.assertEqual([d["id"] for d in w.stats()["me"]["delayed"]], ["nine", "four", "three", "two"])  # 2 moves is the floor

    def test_t16_often_moved_list_holds_up_to_five(self):
        w = self.world()
        for i in range(9):  # nine open tasks, all past the floor
            w.task(id=f"m{i}", moves=S.MOVED_MIN + i)
        self.assertEqual([(d["id"], d["moves"]) for d in w.stats()["me"]["delayed"]],
                         [(f"m{i}", S.MOVED_MIN + i) for i in (8, 7, 6, 5, 4)])
        w.store["tasks"] = w.store["tasks"][:5]
        self.assertEqual(len(w.stats()["me"]["delayed"]), 5)  # exactly five past the floor: all five
        w.store["tasks"] = w.store["tasks"][:4]
        self.assertEqual(len(w.stats()["me"]["delayed"]), 4)

    def test_t11_repeat_idea_counts_only_the_owners_own_ticks(self):
        w = self.world()  # today is 20/08, the 30 days start on 22/07
        mine = {"at": at("2026-08-01"), "by": "me"}
        helped = {"at": at("2026-08-01"), "by": "naota"}
        w.task(id="bao-cao", title="Gửi báo cáo tuần", repeat="weekly",   # two ticks by hand, off schedule, is enough
               done_dates={"2026-07-22": mine, "2026-08-13": {}, "2026-07-21": mine, "2026-08-05": helped, "2026-08-06": helped})
        w.task(id="naota-lam", repeat="weekly", done_dates={"2026-08-01": mine, "2026-08-08": helped, "2026-08-15": helped})
        w.task(id="thoi-quen", habit={"start": "2026-01-01"}, repeat="daily", done_dates={f"2026-08-{d:02d}": mine for d in range(1, 20)})
        w.task(id="lich-hen", kind="appt", repeat="weekly", time="09:00", done_dates={"2026-08-01": mine, "2026-08-08": mine})
        w.task(id="da-huy", repeat="weekly", status="cancelled", done_dates={"2026-08-01": mine, "2026-08-08": mine})
        w.task(id="hay-doi", title="Dọn kho", moves=4)
        ideas = w.stats("2026-06-01", "2026-06-07")["ideas"]  # ideas describe today, whatever period is on screen
        self.assertEqual(ideas, [{"kind": "moved", "id": "hay-doi", "title": "Dọn kho", "n": 4, "minutes": 20},
                                 {"kind": "repeat", "id": "bao-cao", "title": "Gửi báo cáo tuần", "n": 2, "minutes": 5}])
        w.store["prefs"]["minutes"] = {"reminder": 30, "kanban": 45}
        self.assertEqual([i["minutes"] for i in w.stats()["ideas"]], [45, 14])  # 2 ticks x 7/30 x 30 minutes a week

    def test_t17_three_ideas_moved_first_at_most_two_repeats_take_the_rest(self):
        w = self.world()

        def fill(moved: int, repeats: int) -> list:
            w.store["tasks"] = []
            for i in range(moved):
                w.task(id=f"m{i}", moves=3 + i)
            for i in range(repeats):  # each ticked by hand S.REPEAT_MIN + i times in the 30 days
                w.task(id=f"r{i}", repeat="daily", done_dates={f"2026-08-{d:02d}": {} for d in range(1, 1 + S.REPEAT_MIN + i)})
            return [(i["kind"], i["id"], i["n"]) for i in w.stats()["ideas"]]

        self.assertEqual(fill(0, 5), [("repeat", "r4", 6), ("repeat", "r3", 5), ("repeat", "r2", 4)])
        self.assertEqual(fill(0, 4), [("repeat", "r3", 5), ("repeat", "r2", 4), ("repeat", "r1", 3)])  # one over the three boxes
        self.assertEqual(fill(0, 2), [("repeat", "r1", 3), ("repeat", "r0", 2)])
        self.assertEqual(fill(1, 5), [("moved", "m0", 3), ("repeat", "r4", 6), ("repeat", "r3", 5)])
        self.assertEqual(fill(6, 1), [("moved", "m5", 8), ("moved", "m4", 7), ("repeat", "r0", 2)])
        self.assertEqual(fill(6, 5), [("moved", "m5", 8), ("moved", "m4", 7), ("repeat", "r4", 6)])
        self.assertEqual(fill(6, 0), [("moved", "m5", 8), ("moved", "m4", 7)])
        self.assertEqual(fill(0, 0), [])

    def test_n1_by_day_has_every_day_of_the_period(self):
        w = self.world()
        w.task(status="done", done_at=at("2026-08-03"))
        by_day = w.stats("2026-08-01", "2026-08-10")["me"]["by_day"]
        self.assertEqual(list(by_day), [f"2026-08-{d:02d}" for d in range(1, 11)])
        self.assertEqual(by_day["2026-08-03"], {"task": 1, "habit": 0, "appt": 0})
        self.assertEqual(by_day["2026-08-04"], {"task": 0, "habit": 0, "appt": 0})


class RangeAndMinutesTests(Base):
    def test_t13_default_is_seven_days(self):
        w = self.world()
        week = {"from": "2026-08-14", "to": "2026-08-20", "days": 7}
        for frm, to in ((None, None), ("", ""), ("2026-08-01", None), ("01/08/2026", "2026-08-20"), ("2026-02-30", "2026-03-01"),
                        ("2026-08-20", "2026-08-01"), (20260801, 20260820)):
            self.assertEqual(w.stats(frm, to)["range"], week, (frm, to))
        self.assertEqual(w.stats("2026-08-05", "2026-08-05")["range"], {"from": "2026-08-05", "to": "2026-08-05", "days": 1})

    def test_t13_a_whole_year_fits_and_longer_is_cut_with_the_true_range(self):
        w = self.world()
        w.task(status="done", done_at=at("2024-01-01"))
        w.task(status="done", done_at=at("2024-12-31"))
        year = w.stats("2024-01-01", "2024-12-31")  # a leap year, 366 days
        self.assertEqual(year["range"], {"from": "2024-01-01", "to": "2024-12-31", "days": 366})
        self.assertEqual((year["me"]["done"], len(year["me"]["by_day"])), (2, 366))
        long = w.stats("1990-01-01", "2026-08-20")
        first = date(2026, 8, 20) - timedelta(days=S.MAX_DAYS - 1)
        self.assertEqual(long["range"], {"from": first.isoformat(), "to": "2026-08-20", "days": S.MAX_DAYS})
        self.assertEqual(long["prev"], {"from": (first - timedelta(days=S.MAX_DAYS)).isoformat(),
                                        "to": (first - timedelta(days=1)).isoformat()})
        self.assertEqual((long["me"]["done"], long["me"]["prev_done"], len(long["me"]["by_day"])), (0, 1, S.MAX_DAYS))
        self.assertGreaterEqual(S.MAX_DAYS, 366)

    def test_t15_a_span_of_401_days_gives_the_numbers_of_the_whole_span(self):
        w = self.world(now=("2027-03-20", "15:00"))
        w.task(status="done", done_at=at("2026-02-10", "00:05"), date="2026-02-10")  # first day, on time
        w.task(status="done", done_at=at("2026-02-11"), date="2026-02-10")           # second day, late
        w.task(status="done", done_at=at("2027-03-17", "23:50"))                     # last day
        w.task(status="done", done_at=at("2026-02-09", "23:55"))                     # the day before: previous period
        w.task(status="done", done_at=at("2025-01-05", "00:05"))                     # first day of the previous period
        w.task(status="done", done_at=at("2025-01-04", "23:55"))                     # before both
        w.run("rem", day="2026-02-10", hm="00:10")
        w.run("rem", day="2026-02-09", hm="23:50")
        got = w.stats("2026-02-10", "2027-03-17")  # 401 days, both ends included
        self.assertEqual(got["range"], {"from": "2026-02-10", "to": "2027-03-17", "days": 401})
        self.assertEqual(got["prev"], {"from": "2025-01-05", "to": "2026-02-09"})
        me = got["me"]
        self.assertEqual((me["done"], me["prev_done"], me["on_time"], len(me["by_day"])), (3, 2, 50, 401))
        self.assertEqual((me["by_day"]["2026-02-10"]["task"], me["by_day"]["2027-03-17"]["task"]), (1, 1))
        self.assertEqual((got["ai"]["done"], got["ai"]["prev_done"]), (1, 1))
        self.assertGreaterEqual(S.MAX_DAYS, 401)
        self.assertEqual(w.stats("2026-02-11", "2027-03-17")["range"]["days"], 400)

    def test_t9_minutes_saved_one_value_at_a_time(self):
        w = self.world()
        w.task(id="giu-nguyen", moves=1)
        w.store.update(projects=[{"id": "p1", "name": "Tag", "color": "#fff"}], log={"handoffs": [1, 2]},
                       prefs={"theme": "sang", "minutes": {"kanban": 25, "notify": 7, "loop": "abc"}})
        before = copy.deepcopy(w.store)
        body = {"brain": "main", "minutes": {"kanban": 30, "reminder": -1, "loop": 10 ** 9, "watch": "4.5", "sleep": 3}}
        answer = S.save_minutes(w.ports(), body)
        self.assertEqual(answer, {"ok": True, "minutes": {"kanban": 30, "reminder": 10, "notify": 7, "loop": 5, "watch": 3}})
        self.assertEqual(w.store["prefs"]["minutes"], {"kanban": 30, "notify": 7, "loop": "abc"})  # only the valid value was written
        before["prefs"]["minutes"] = w.store["prefs"]["minutes"]
        self.assertEqual(w.store, before)  # tasks, tags, log and other prefs untouched
        self.assertEqual(w.count("edit_store"), 1)
        self.assertEqual(w.stats()["minutes"], answer["minutes"])

    def test_t9_what_counts_as_minutes(self):
        w = self.world()
        good = {"kanban": 0, "reminder": S.MAX_MINUTES, "notify": 6.0, "loop": "15"}
        self.assertEqual(S.save_minutes(w.ports(), {"brain": "main", "minutes": good})["minutes"],
                         {"kanban": 0, "reminder": 1440, "notify": 6, "loop": 15, "watch": 3})
        self.assertTrue(all(type(v) is int for v in w.store["prefs"]["minutes"].values()))
        bad = {"kanban": True, "reminder": S.MAX_MINUTES + 1, "notify": None, "loop": "mười", "watch": float("nan")}
        for fraction in (-0.5, -3.2, S.MAX_MINUTES + 1.5, float("inf"), 1e300):  # still nonsense once the fraction is gone
            self.assertEqual(S.clean_minutes({"loop": fraction}), {}, fraction)
        self.assertEqual(S.clean_minutes(bad), {})
        w.calls.clear()
        self.assertEqual(S.save_minutes(w.ports(), {"brain": "main", "minutes": bad})["minutes"]["kanban"], 0)
        self.assertEqual(w.count("edit_store"), 0)  # nothing valid: the store is not touched
        for stored in ({"kanban": -5, "watch": 99999, "loop": -2.5}, "hỏng", None, [1, 2]):
            w.store["prefs"] = {"minutes": stored}
            self.assertEqual(w.stats()["minutes"], S.DEFAULT_MINUTES, stored)  # nonsense on disk reads as the defaults
        w.store["prefs"] = "hỏng"
        self.assertEqual(S.save_minutes(w.ports(), {"brain": "main", "minutes": {"watch": 4}})["minutes"]["watch"], 4)

    def test_t19_a_fraction_is_cut_to_its_whole_part_and_saved(self):
        w = self.world()
        w.store["prefs"] = {"minutes": {"loop": 9}}
        answer = S.save_minutes(w.ports(), {"brain": "main", "minutes": {"loop": 12.5, "kanban": 33}})
        self.assertEqual(answer, {"ok": True, "minutes": {"kanban": 33, "reminder": 10, "notify": 2, "loop": 12, "watch": 3}})
        self.assertEqual(w.store["prefs"]["minutes"], {"loop": 12, "kanban": 33})
        answer = S.save_minutes(w.ports(), {"brain": "main", "minutes": {"reminder": 7.8, "watch": 4, "notify": 0.9,
                                                                         "kanban": S.MAX_MINUTES + 0.99}})
        self.assertEqual(answer["minutes"], {"kanban": 1440, "reminder": 7, "notify": 0, "loop": 12, "watch": 4})
        self.assertTrue(all(type(v) is int for v in w.store["prefs"]["minutes"].values()))
        self.assertEqual(w.stats()["minutes"], answer["minutes"])

    def test_picker_chooses_the_words_and_none_means_vietnamese(self):
        """The caller's pick(vi, en) decides every sentence; the code never looks at a language code."""
        import inspect
        def second(vi, en): return en
        def first(vi, en): return vi
        made = {}  # sentence key -> the three answers: no picker, a picker of the first text, of the second
        def ask(key, call):
            made[key] = [call(pick)["error"] for pick in (None, first, second)]
        w = self.world()
        ask("no_brain", lambda pick: w.stats(brain="", pick=pick))
        ask("bad_brain", lambda pick: w.stats(brain="khong-co", pick=pick))
        ask("bad_body", lambda pick: S.save_minutes(w.ports(), {"brain": "main"}, pick))
        w.broken.add("edit_store")
        with self.assertLogs("naota.task_stats", "ERROR"):
            ask("save_failed", lambda pick: S.save_minutes(w.ports(), {"brain": "main", "minutes": {"watch": 1}}, pick))
            ports = w.ports()
            ports.tz = lambda: 1 / 0  # nothing can be computed without the owner's clock
            ask("failed", lambda pick: S.compute_stats(ports, "main", None, None, pick))
        self.assertEqual(set(made), set(S.TEXT))  # every sentence the code can produce was produced
        for key, (vi, en) in S.TEXT.items():
            self.assertEqual(made[key], [vi, vi, en], key)
            self.assertNotEqual(vi, en)
        self.assertRegex(S.TEXT["bad_brain"][0], "[ôãạ]")  # the text used without a picker is the Vietnamese one
        self.assertIn("brain", S.TEXT["bad_brain"][1])
        for fn in (S.compute_stats, S.save_minutes, S.make_router, S._fail, S._root):
            self.assertFalse({"lang", "language", "locale"} & set(inspect.signature(fn).parameters), fn.__name__)
        source = Path(S.__file__).read_text("utf-8")
        for word in ("lang", "accept-language", '"en"', '"vi"', "'en'", "'vi'", "locale"):
            self.assertNotIn(word, source.lower(), word)

    def test_errors_come_in_both_languages(self):
        w = self.world()
        vi, en = w.stats(brain="khong-co"), w.stats(brain="khong-co", pick=lambda vi, en: en)
        self.assertEqual((vi["ok"], en["ok"], set(vi)), (False, False, {"ok", "error"}))
        self.assertNotEqual(vi["error"], en["error"])
        self.assertIn("brain", en["error"])
        self.assertFalse(w.stats(brain="")["ok"])
        self.assertFalse(S.save_minutes(w.ports(), {"brain": "main"})["ok"])
        self.assertFalse(S.save_minutes(w.ports(), ["x"])["ok"])
        self.assertFalse(S.save_minutes(w.ports(), {"brain": "khong-co", "minutes": {"watch": 1}})["ok"])
        w.broken.add("edit_store")
        with self.assertLogs("naota.task_stats", "ERROR"):
            self.assertFalse(S.save_minutes(w.ports(), {"brain": "main", "minutes": {"watch": 1}})["ok"])
        for entry in S.TEXT.values():
            self.assertEqual(len(entry), 2)
            self.assertFalse(any(dash in text for text in entry for dash in ("\u2014", "\u2013")))

    def test_answer_shape_matches_the_contract(self):
        answer = self.world().stats()
        self.assertEqual(set(answer), {"ok", "range", "prev", "minutes", "me", "ai", "weeks", "ideas"})
        self.assertEqual(set(answer["me"]), {"done", "prev_done", "by_day", "on_time", "prev_on_time", "overdue", "habit_done", "appts",
                                             "naota_ticks", "heat", "gold", "hours", "habits", "projects", "delayed"})
        self.assertEqual(set(answer["ai"]), {"done", "prev_done", "share", "prev_share", "saved", "prev_saved", "saved_total", "by_kind",
                                             "agents", "hours", "night", "rel", "avg_seconds", "handoffs", "prev_handoffs"})
        self.assertEqual(list(answer["ai"]["by_kind"]), ["kanban", "reminder", "notify", "loop", "watch"])
        self.assertEqual(answer["minutes"], {"kanban": 20, "reminder": 10, "notify": 2, "loop": 5, "watch": 3})
        self.assertEqual(set(answer["weeks"][0]), {"from", "to", "me", "ai", "saved"})
        json.dumps(answer)

    def test_many_tasks_and_a_long_ledger_stay_quick(self):
        """Section 6: a brain with hundreds of thousands of tasks must still answer quickly."""
        w = self.world()
        day0 = date(2019, 1, 1)
        w.store["tasks"] = [{"id": f"t{i}", "title": "x", "kind": "task", "status": "done", "tags": ["p1"],
                             "done_at": at((day0 + timedelta(days=i % 2700)).isoformat())} for i in range(200_000)]
        lines = [json.dumps({"ts": at("2026-08-19") - i * 600, "kind": "watch", "ref": "w", "title": "t", "status": "ok", "seconds": 1})
                 for i in range(100_000)]
        (w.dir / "Naota").mkdir()
        (w.dir / "Naota" / "work-log.jsonl").write_text("\n".join(reversed(lines)) + "\n", "utf-8")
        w.stats()  # the first call reads the ledger once
        started = time.perf_counter()
        answer = w.stats()
        took = time.perf_counter() - started
        self.assertEqual(answer["ai"]["saved_total"], 100_000 * 3)
        self.assertLess(took, 5.0, f"{took:.2f}s")
        print(f"  [speed] 200,000 tasks + 100,000 ledger lines: {took:.2f}s per answer", file=sys.stderr)


class WiringTests(Base):
    def test_loading_the_files_does_nothing(self):
        """Section 6: import opens no network, starts no thread, writes nothing, needs no FastAPI."""
        folder = tempfile.mkdtemp(prefix="stats-import-")
        self.addCleanup(shutil.rmtree, folder, True)
        code = ("import sys, os, threading; sys.path.insert(0, sys.argv[1]); import task_stats, work_log; "
                "print(threading.active_count(), len(os.listdir('.')), 'fastapi' in sys.modules, 'socket' in sys.modules)")
        out = subprocess.run([sys.executable, "-B", "-c", code, HERE], cwd=folder, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.split(), ["1", "0", "False", "False"])

    def test_http_addresses(self):
        try:
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
        except Exception as error:  # FastAPI or its test client is not installed here
            self.skipTest(f"no FastAPI test client: {error}")
        w = garden()
        self.addCleanup(shutil.rmtree, w.dir, True)
        app = FastAPI()
        app.include_router(S.make_router(w.ports()))
        client = TestClient(app)
        english = FastAPI()  # the connector reads the request its own way and hands back the picker
        english.include_router(S.make_router(w.ports(), lambda request: (lambda vi, en: en) if request.query_params.get("who") == "b" else None))
        reader_b = TestClient(english)
        got = client.get("/tasks/stats", params={"brain": "main", "from": "2026-08-14", "to": "2026-08-20"}).json()
        self.assertEqual((got["ok"], got["range"]["days"], got["ai"]["agents"][0]["key"]), (True, 7, "tu-van"))
        self.assertEqual(got, json.loads(json.dumps(w.stats("2026-08-14", "2026-08-20"))))
        self.assertEqual(client.get("/tasks/stats", params={"brain": "main"}).json()["range"]["days"], 7)
        missing = reader_b.get("/tasks/stats", params={"brain": "x", "who": "b"})
        self.assertEqual((missing.status_code, missing.json()), (200, {"ok": False, "error": S.TEXT["bad_brain"][1]}))
        self.assertEqual(reader_b.post("/tasks/stats/minutes", params={"who": "b"}, json={}).json()["error"], S.TEXT["bad_body"][1])
        self.assertEqual(reader_b.get("/tasks/stats", params={"brain": "x"}).json()["error"], S.TEXT["bad_brain"][0])
        no_picker = client.get("/tasks/stats", params={"brain": "x"}, headers={"accept-language": "en-GB,en;q=0.9"}).json()
        self.assertEqual(no_picker["error"], S.TEXT["bad_brain"][0])  # the code reads no language header itself
        saved = client.post("/tasks/stats/minutes", json={"brain": "main", "minutes": {"watch": 8, "loop": -2}}).json()
        self.assertEqual(saved, {"ok": True, "minutes": {"kanban": 20, "reminder": 10, "notify": 2, "loop": 5, "watch": 8}})
        self.assertFalse(client.post("/tasks/stats/minutes", json={"brain": "main"}).json()["ok"])
        import inspect
        routes = S.make_router(w.ports()).routes
        self.assertEqual(sorted(route.path for route in routes), ["/tasks/stats", "/tasks/stats/minutes"])
        self.assertFalse(any(inspect.iscoroutinefunction(route.endpoint) for route in routes))  # plain def: runs off the event loop


SAVED = {  # period -> (done, before, lifetime minutes, at night, average seconds, broken), checksum of the whole answer
    (None, None): ([29, 20, 20363, 9, 216, 2], 3125665893),
    ("2026-07-01", "2026-07-31"): ([105, 104, 20363, 36, 209, 8], 2884095200),
    ("2025-07-16", "2026-08-20"): ([1346, 1341, 20363, 497, 200, 83], 2970193630),
}


class Seaside(tzinfo):
    """UTC-5 with summer time UTC-4 from 8 March to 1 November 2026, so the check needs no zone database."""

    def fromutc(self, moment):
        plain = moment.replace(tzinfo=None)
        summer = datetime(2026, 3, 8, 7) <= plain < datetime(2026, 11, 1, 6)
        again = datetime(2026, 11, 1, 6) <= plain < datetime(2026, 11, 1, 7)
        return (plain - timedelta(hours=4 if summer else 5)).replace(tzinfo=self, fold=int(again))

    def utcoffset(self, moment):
        plain = moment.replace(tzinfo=None, fold=0)
        first = datetime(2026, 11, 1, 1) <= plain < datetime(2026, 11, 1, 2) and moment.fold
        return timedelta(hours=-4 if datetime(2026, 3, 8, 2) <= plain < datetime(2026, 11, 1, 2) and not first else -5)

    def dst(self, moment):
        return self.utcoffset(moment) + timedelta(hours=5)


def line(ts, ref="a", status="ok", title="tên", **extra) -> str:
    return json.dumps({"ts": ts, "kind": "reminder", "ref": ref, "title": title, "status": status, "seconds": 1, **extra}) + "\n"


def status_of(roll: float) -> str:
    return "ok" if roll < .9 else "fail" if roll < .95 else "retry" if roll < .98 else "stopped"


class OfficeTests(Base):
    def test_t20_worked_example_with_the_clock_set_back(self):
        w = self.world()
        w.run("pha-che", day="2026-06-05", hm="09:10")
        w.run("pha-che", "fail", day="2026-06-05", hm="08:40")
        w.run("dong-cua", "stopped", day="2026-06-03", hm="21:00")
        got = work_log.office_view(w.dir, TZ, "2026-06-05", ["pha-che", "dong-cua", "chua-chay"])
        nine, eight, three = at("2026-06-05", "09:10"), at("2026-06-05", "08:40"), at("2026-06-03", "21:00")
        self.assertEqual(got["refs"], {
            "pha-che": {"last": {"ts": eight, "status": "fail"}, "runs": 2, "ok": 1, "fail": 1},
            "dong-cua": {"last": {"ts": three, "status": "stopped"}, "runs": 0, "ok": 0, "fail": 0},
            "chua-chay": {"last": None, "runs": 0, "ok": 0, "fail": 0}})
        self.assertEqual(got["days"], ["2026-06-05", "2026-06-03"])
        self.assertEqual([r["ts"] for r in got["latest"]], [nine, eight, three])
        self.assertEqual(got["day_runs"], [{"ts": eight, "ref": "pha-che", "title": "job pha-che", "status": "fail"},
                                           {"ts": nine, "ref": "pha-che", "title": "job pha-che", "status": "ok"}])

    def test_t20_list_lengths_ties_and_runs_outside_the_list(self):
        noon = at("2026-06-05")
        old = [line(noon - 86400 * i, f"d{i}") for i in range(40, 0, -1)]
        w = self.ledger(*old, *[line(noon + i // 2, f"n{i}", ["retry", "stopped"][i % 2]) for i in range(500)])
        w.run("gia", kind="watch", mode=None, day="2026-06-05", hm="11:00")
        got = work_log.office_view(w.dir, TZ, date(2026, 6, 5), ["gia"])
        self.assertEqual(got["days"], [(date(2026, 6, 5) - timedelta(days=i)).isoformat() for i in range(30)])
        self.assertEqual([r["ref"] for r in got["latest"]], [f"n{i + s}" for i in range(498, 468, -2) for s in (0, 1)])
        self.assertEqual([r["ref"] for r in got["day_runs"]], ["gia"] + [f"n{i}" for i in range(399)])
        self.assertEqual((got["refs"]["gia"]["runs"], got["refs"]["gia"]["last"]["status"]), (1, "ok"))
        self.assertEqual(work_log.office_view(w.dir, TZ, "2026-04-26", [])["day_runs"][0]["ref"], "d40")  # older than the 30 days

    def test_t20_odd_days_and_odd_clocks(self):
        noon, ahead = at("2026-06-05"), at("2031-01-02")
        w = self.ledger(line(noon), line(ahead, "a", "fail"), line(1e14, "a", "retry"), line(-1e300, "b"), line(noon, "c"))
        for day in ("2026-02-31", "2026-06-04", "nonsense", None):
            got = work_log.office_view(w.dir, TZ, day, ["a", "b"])
            self.assertEqual((got["day_runs"], got["refs"]["a"]["runs"], got["refs"]["b"]["last"]), ([], 0, None))
            self.assertEqual(got["refs"]["a"]["last"], {"ts": ahead, "status": "fail"})
            self.assertEqual((got["days"], [r["ref"] for r in got["latest"]]), (["2031-01-02", "2026-06-05"], ["a", "a", "c"]))
        none = work_log.office_view(self.world().dir, TZ, "2026-06-05", ["a"])
        self.assertEqual(none, {"refs": {"a": {"last": None, "runs": 0, "ok": 0, "fail": 0}}, "days": [], "latest": [], "day_runs": []})

    def test_t20_days_follow_the_zone_of_each_question_and_summer_time(self):
        def utc(*parts):
            return datetime(*parts, tzinfo=timezone.utc).timestamp()
        marks = [utc(2026, 3, 8, 4, 59), utc(2026, 3, 8, 5), utc(2026, 3, 9, 3, 59), utc(2026, 3, 9, 4),     # a day of 23 hours
                 utc(2026, 11, 1, 3, 59), utc(2026, 11, 1, 4), utc(2026, 11, 2, 4, 59), utc(2026, 11, 2, 5)]  # and one of 25
        w = self.ledger(*[line(ts, f"m{i}") for i, ts in enumerate(marks)])
        for day, zone, refs in (("2026-03-08", Seaside(), ["m1", "m2"]), ("2026-11-01", Seaside(), ["m5", "m6"]),
                                ("2026-03-08", TZ, ["m0", "m1"]), ("2026-03-09", TZ, ["m2", "m3"])):
            self.assertEqual([r["ref"] for r in work_log.office_view(w.dir, zone, day)["day_runs"]], refs)
        self.assertEqual(work_log.office_view(w.dir, Seaside(), None)["days"],
                         ["2026-11-02", "2026-11-01", "2026-10-31", "2026-03-09", "2026-03-08", "2026-03-07"])


class ChangedLedgerTests(Base):
    """T26: every answer is about the file on disk at that moment, for the Office page and the stats page alike."""
    noon = at("2026-08-19")

    def check(self, w, refs):
        view = work_log.office_view(w.dir, TZ, "2026-08-19", ["a"])
        self.assertEqual(([r["ref"] for r in view["day_runs"]], view["refs"]["a"]["runs"]), (refs, refs.count("a")))
        answer = w.stats()
        self.assertEqual((answer["ai"]["done"], answer["ai"]["saved_total"]), (len(refs), 10 * len(refs)))
        self.assertEqual([r.ref for r in work_log.read(w.dir)], refs)

    def lines(self, *refs) -> str:
        return "".join(line(self.noon + i, ref) for i, ref in enumerate(refs))

    def test_t26_1_appended_by_us_by_others_and_half_written(self):
        w = self.ledger(self.lines("a", "b"))
        self.check(w, ["a", "b"])
        w.run("c", hm="12:01")
        self.check(w, ["a", "b", "c"])
        text = line(self.noon + 90, "d")
        for part, refs in ((text[:30], ["a", "b", "c"]), (text[30:], ["a", "b", "c", "d"])):
            with open(work_log.log_path(w.dir), "a", encoding="utf-8", newline="\n") as f:
                f.write(part)
            self.check(w, refs)
        w.run("e", hm="12:02")
        self.check(w, ["a", "b", "c", "d", "e"])

    def test_t26_2_a_trim_never_lowers_the_lifetime_total_and_the_old_totals_file_still_counts(self):
        w = self.ledger(line(self.noon - 100, "old"), line(self.noon + 1, "x"))
        totals = {"since": self.noon - 900, "upto": self.noon - 50, "ok": {"reminder": 7, "notify": 0, "watch": 0}}
        (w.dir / "Naota" / work_log.TOTALS_NAME).write_text(json.dumps(totals))
        self.assertEqual(w.stats()["ai"]["saved_total"], 80)  # "old" is one of the seven
        w = self.world()
        for i in range(120):  # the clock jumps back again and again, also around every cut
            w.run(f"r{i}", day="2026-08-18", hm=f"10:{(i * 7) % 60:02d}", max_bytes=3000, keep_bytes=1500)
            self.assertEqual(w.stats()["ai"]["saved_total"], 10 * (i + 1))
        self.assertEqual(set(work_log.read_totals(w.dir)), {"since", "upto", "ok"})

    def test_t26_2_trims_while_others_ask_and_record(self):
        w = self.world()
        wrong, stop = [], []

        def ask():
            while not stop:
                view = work_log.office_view(w.dir, TZ, "2026-08-19", ["r"])
                rows, newest = ([int(r["title"]) for r in view[part]] for part in ("day_runs", "latest"))
                whole = list(range(rows[0], rows[0] + len(rows))) if rows else []
                if (rows, newest, view["refs"]["r"]["runs"]) != (whole, whole[::-1][:30], len(whole)):
                    wrong.append((rows, newest))

        askers = [threading.Thread(target=ask) for _ in range(3)]
        list(map(threading.Thread.start, askers))
        for i in range(400):
            work_log.record(w.dir, "reminder", "r", str(i), "ok", ts=self.noon + i, max_bytes=9000, keep_bytes=4000)
        stop.append(True)
        list(map(threading.Thread.join, askers))
        self.assertEqual(wrong, [])
        self.assertEqual(w.stats()["ai"]["saved_total"], 4000)
        self.assertLess(work_log.log_path(w.dir).stat().st_size, 9300)

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to replace an open file")
    def test_t26_2_a_log_held_open_elsewhere_is_trimmed_by_a_later_run(self):
        w = self.world()
        for i in range(30):
            w.run(f"r{i}", hm=f"12:{i:02d}")
        with open(work_log.log_path(w.dir), "rb"), self.assertLogs("naota.work_log", "WARNING"):
            w.run("r30", hm="12:30", max_bytes=2000, keep_bytes=1000)
        self.check(w, [f"r{i}" for i in range(31)])
        w.run("r31", hm="12:31", max_bytes=2000, keep_bytes=1000)
        self.assertLess(len(work_log.read(w.dir)), 10)
        self.assertEqual(w.stats()["ai"]["saved_total"], 320)

    def test_t26_3_replaced_by_another_file(self):
        base, same = [f"b{i}" for i in range(9)], [f"y{i}" for i in range(9)]
        shorter, longer = ["a", "z"], ["a"] + [f"z{i}" for i in range(20)]
        other_machine = base[:5] + [f"q{i}" for i in range(12)]      # same head, different from the middle on
        only_middle = base[:4] + ["zz"] + base[5:] + ["n1", "n2"]    # even the old last lines sit where they were
        for new in (shorter, longer, same, other_machine, only_middle):
            for in_place in (True, False):
                w = self.ledger(self.lines(*base))
                path = work_log.log_path(w.dir)
                self.check(w, base)
                before = path.stat()
                target = path if in_place else path.with_name("copy")
                target.write_text(self.lines(*new), "utf-8", newline="\n")
                os.utime(target, ns=(before.st_mtime_ns, before.st_mtime_ns + 10**7))
                if not in_place:
                    os.replace(target, path)
                with self.subTest(new=new[-1], in_place=in_place):
                    self.check(w, new)
                    w.run("after", hm="12:59")
                    self.check(w, new + ["after"])

    def test_t26_4_5_removed_back_again_empty_and_damaged(self):
        w = self.ledger(self.lines("a", "b"))
        path = work_log.log_path(w.dir)
        self.check(w, ["a", "b"])
        path.unlink()
        self.check(w, [])
        for text, refs in ((self.lines("a", "c", "d"), ["a", "c", "d"]), ("", []), ("{oops\n\n[]\n\x00\xff\n", []),
                           ("oops\n" + self.lines("a") + "{}\n" + line(self.noon + 5, "b") + "7\n", ["a", "b"])):
            path.write_text(text, "utf-8", newline="\n")
            self.check(w, refs)


class SavedAnswerTests(Base):
    def test_t27_numbers_of_a_small_ledger_have_not_moved(self):
        """The saved answer came from the code before the ledger was packed into columns."""
        w, rng = garden(), random.Random(27)
        self.addCleanup(shutil.rmtree, w.dir, True)
        with open(work_log.log_path(w.dir), "a", encoding="utf-8", newline="\n") as f:
            for i in range(3000):
                status = status_of(rng.random())
                f.write(line(round(w.now - (3000 - i) * 23000 - rng.random() * 40000, 6), f"r{int(rng.random() * 30)}",
                             status, kind="watch" if rng.random() < .1 else "reminder", mode="notify" if rng.random() < .25 else "task",
                             seconds=round(rng.random() * 400, 2)))
        w.who["jobs"].update({"r:r3": "bot_go", "r:r4": "bot_lan"})
        for span, saved in SAVED.items():
            answer = w.stats(*span)
            ai = answer["ai"]
            self.assertEqual([ai["done"], ai["prev_done"], ai["saved_total"], ai["night"], ai["avg_seconds"], ai["rel"]["fail"]], saved[0])
            self.assertEqual(zlib.crc32(json.dumps(answer, sort_keys=True).encode()), saved[1])  # every field


# ---------------------------------------------------------------- the full ledger (T21..T25, T28)

FULL = os.environ.get("NAOTA_FULL_LEDGER") == "1"
SHARE = 1 if FULL else 8
LIMITS = dict(zip(("mb", "office", "week", "long", "five"), (60, 0.3, 0.5, 2.0, 0.0) if FULL else (7.5, 0.1, 0.15, 0.35, 0.2)))
PERF_NOW = at("2026-08-20", "15:00")
TODAY = date(2026, 8, 20)
LAST_YEAR = "2025-07-09"
WORDS = "nhắc khách thanh toán đơn giao hàng buổi sáng kiểm tra tồn kho gửi báo cáo doanh thu tuần này".split()


def build_ledger(path: Path, size: int, once: int, seed: int = 8) -> list:
    """Write the busy shop's ledger; return its valid rows (ts, kind, ref, title, status, seconds) as written."""
    rng = random.Random(seed)

    def title():
        text = ""
        while len(text) < 10 or (len(text) < 30 and rng.random() < .7):
            text = f"{text} {rng.choice(WORDS)}".strip()
        return text[:40]
    known = [(f"{rng.getrandbits(40):010x}", title(), "task" if i % 4 else "notify") for i in range(64)]

    def make(ts, single):
        ref, name, mode = (f"{rng.getrandbits(40):010x}", title(), "task") if single else \
            (*rng.choice(known[60:])[:2], None) if rng.random() < .07 else rng.choice(known[:60])
        row = {"ts": ts, "kind": "reminder" if mode else "watch", "ref": ref, "title": name,
               "status": status_of(rng.random()), "seconds": round(rng.random() * 400, 2)}
        return {**row, "mode": mode} if mode else row
    sample = sum(len(json.dumps(make(PERF_NOW - .123456, False), ensure_ascii=False).encode()) + 1 for _ in range(4000))
    count = round(size / (sample / 4000))
    singles, rows, step = set(rng.sample(range(count), once)), [], 850 * 86400 / count
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for i in range(count):
            ts = round(PERF_NOW - (count - i - rng.random()) * step, 6)
            if rng.random() < 300 / count:
                ts = round(ts - rng.uniform(120, 400), 6)
            elif rows and rng.random() < 300 / count:
                ts = rows[-1][0]
            row = make(ts, i in singles)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append((ts, row.get("mode") == "notify" and "notify" or row["kind"], row["ref"], row["title"], row["status"], row["seconds"]))
            if i % 50_000 == 25_000:
                f.write('{"ts": 17, "kind": "remin\n')
    return rows


def expect_view(rows, day: str, refs) -> dict:
    """The Office answer worked out the plainest way there is."""
    def show(picked):
        return [{"ts": r[0], "ref": r[2], "title": r[3], "status": r[4]} for r in picked]
    days = [datetime.fromtimestamp(r[0], TZ).date().isoformat() for r in rows]
    about = {ref: {"last": None, "runs": 0, "ok": 0, "fail": 0} for ref in refs}
    for r, d in zip(rows, days):
        if r[2] in about:
            mine = about[r[2]]
            mine["last"] = {"ts": r[0], "status": r[4]}
            mine["runs"] += d == day
            for status in ("ok", "fail"):
                mine[status] += d == day and r[4] == status
    return {"refs": about, "days": sorted(set(days), reverse=True)[:30], "latest": show(sorted(rows, key=lambda r: -r[0])[:30]),
            "day_runs": show(sorted((r for r, d in zip(rows, days) if d == day), key=lambda r: r[0])[:400])}


def digest(view) -> list:
    """A checksum per part, made in small bites: a whole answer as text would weigh on the memory being measured."""
    return [functools.reduce(lambda crc, item: zlib.crc32(repr(item).encode(), crc), part.items() if name == "refs" else part, 0)
            for name, part in view.items()]


def expect_stats(rows, days: int) -> list:
    start = at((TODAY - timedelta(days=days - 1)).isoformat(), "00:00")
    inside = [r for r in rows if r[0] >= start]
    ok = [r for r in inside if r[4] == "ok"]
    timed = [r[5] for r in ok if r[5] > 0]
    before = sum(1 for r in rows if start - days * 86400 <= r[0] < start and r[4] == "ok")
    return [len(ok), before, {s: sum(r[4] == s for r in inside) for s in ("ok", "retry", "fail")},
            {k: sum(r[1] == k for r in ok) for k in ("reminder", "notify", "watch")},
            [sum(datetime.fromtimestamp(r[0], TZ).hour == h for r in ok) for h in range(24)], round(sum(timed) / len(timed)),
            sum(S.DEFAULT_MINUTES[r[1]] for r in rows if r[4] == "ok")]


def private_bytes() -> int | None:
    """Private memory as the system reports it; None where neither way of asking exists."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        fields = "PeakWorkingSetSize WorkingSetSize a b c d PagefileUsage PeakPagefileUsage PrivateUsage".split()

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in fields]
        ask = ctypes.windll.psapi.GetProcessMemoryInfo
        ask.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        got = Counters(cb=ctypes.sizeof(Counters))
        return got.PrivateUsage if ask(wintypes.HANDLE(-1), ctypes.byref(got), got.cb) else None
    try:
        found = re.search(r"RssAnon:\s+(\d+)", Path("/proc/self/status").read_text())
        return int(found[1]) * 1024 if found else None
    except OSError:
        return None


class Meter:
    """Runs a job in a side thread while the main one naps 5 ms at a time, noting late wake-ups and memory."""

    def __init__(self):
        self.base = private_bytes()
        self.peak, self.gap, self.times = 0, 0.0, {}

    def memory(self) -> float:
        now = (private_bytes() or 0) - (self.base or 0)
        self.peak = max(self.peak, now)
        return now / 2**20

    def run(self, name, *jobs):
        out = [None] * len(jobs)
        together = threading.Barrier(len(jobs) + 1)

        def work(i, job):
            together.wait()
            out[i] = job()
        threads = [threading.Thread(target=work, args=pair) for pair in enumerate(jobs)]
        list(map(threading.Thread.start, threads))
        together.wait()
        started = woke = time.perf_counter()
        while any(t.is_alive() for t in threads):
            time.sleep(0.005)
            now = time.perf_counter()
            self.gap, woke = max(self.gap, now - woke), now
            self.memory()
        self.times[name] = min(self.times.get(name, 1e9), time.perf_counter() - started)
        return out[0] if len(jobs) == 1 else out

    def report(self, **more) -> dict:
        self.memory()
        return {"known": self.base is not None, "peak": self.peak / 2**20, "gap": self.gap, "times": self.times, **more}


def brain_at(folder) -> World:
    w = World(now=("2026-08-20", "15:00"))
    shutil.rmtree(w.dir)
    w.brains["main"] = folder
    return w


def timed_record(*args, **kw) -> float:
    started = time.perf_counter()
    return time.perf_counter() - started if work_log.record(*args, **kw) else 1e9


def child_plain(folder, refs):
    started = time.perf_counter()
    with open(work_log.log_path(folder), "rb") as f:
        for text in f:
            with contextlib.suppress(ValueError):
                json.loads(text)
    return {"plain": time.perf_counter() - started}


def child_office(folder, refs):
    meter, days, got, creep = Meter(), (TODAY.isoformat(), LAST_YEAR), [], 0.0
    meter.run("first", lambda: work_log.office_view(folder, TZ, days[0], refs[:60]))
    for _ in range(3):
        work_log.record(folder, "watch", "new", "mới", "ok", 1, ts=PERF_NOW)  # one new line must not mean reading it all again
        got = [digest(meter.run(f"office {d} {len(r)}", lambda d=d, r=r: work_log.office_view(folder, TZ, d, r))) for d in days for r in (refs[:60], refs)]
    for i in range(50):
        meter.run("office", lambda i=i: work_log.office_view(folder, TZ, TODAY - timedelta(days=i * 16), refs[:60]))
        creep = meter.memory() if i == 9 else creep
    return meter.report(answers=got, creep=meter.memory() - creep)


def child_stats(folder, refs):
    w, meter, got = brain_at(folder), Meter(), {}
    meter.run("first", lambda: w.stats())
    for _ in range(3):
        with open(work_log.log_path(folder), "a", encoding="utf-8") as f:
            f.write("a damaged line from another program\n")
        for name, days in (("week", 7), ("long", 401)):
            a = meter.run(name, lambda d=days: w.stats((TODAY - timedelta(days=d - 1)).isoformat(), TODAY.isoformat()))["ai"]
            got[name] = [a["done"], a["prev_done"], {s: a["rel"][s] for s in ("ok", "retry", "fail")},
                         {k: a["by_kind"][k]["n"] for k in ("reminder", "notify", "watch")}, a["hours"], a["avg_seconds"], a["saved_total"]]
    return meter.report(answers=got)


def child_five(folder, refs):
    meter, days = Meter(), [TODAY - timedelta(days=100 * i) for i in range(5)]

    def ask(day):
        return lambda: work_log.office_view(folder, TZ, day, refs[:60])
    first = meter.run("five", *[ask(TODAY)] * 5)
    apart = meter.run("apart", *map(ask, days))
    return meter.report(same=all(f == first[0] for f in first), answer=first[0],
                        apart=all(got == ask(day)() for got, day in zip(apart, days)))


def child_write(folder, refs):
    small = Path(folder) / "small"
    work_log.record(small, "watch", "s", "s", "ok", ts=PERF_NOW)
    meter, notes = Meter(), {}

    def reading():
        work_log.office_view(folder, TZ, TODAY, [])
        notes["read"] = True

    def writing():
        time.sleep(0.05)
        notes["record"] = timed_record(folder, "reminder", "mid", "giữa chừng", "ok", ts=PERF_NOW + 1)
        notes["other"] = len(work_log.office_view(small, TZ, TODAY, [])["latest"])
        notes["still_reading"] = "read" not in notes
    meter.run("both", reading, writing)
    view = work_log.office_view(folder, TZ, TODAY, ["mid"])
    return meter.report(runs=view["refs"]["mid"]["runs"], newest=view["latest"][0]["ref"], **notes)


def child_trim(folder, refs):
    meter, size = Meter(), work_log.log_path(folder).stat().st_size
    limits = {"ts": PERF_NOW, "max_bytes": size, "keep_bytes": size * 2 // 3}

    def also():
        time.sleep(0.03)  # by now the trim is under way: this run must neither wait for it nor get lost
        meter.times["record"] = timed_record(folder, "watch", "late", "x", "ok", **limits)
    meter.run("trim", lambda: work_log.record(folder, "watch", "new", "mới", "fail", **limits), also)
    return {**meter.report(left=work_log.log_path(folder).stat().st_size / size), "total": brain_at(folder).stats()["ai"]["saved_total"]}


class FullLedgerTests(Base):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="stats-full-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        cls.rows = build_ledger(cls.dir / "ledger", 94_000_000 // SHARE, 20_000 // SHARE)
        cls.size = (cls.dir / "ledger").stat().st_size
        cls.refs = list(dict.fromkeys(r[2] for r in reversed(cls.rows)))[:1999] + ["never"]

    def child(self, job, source="ledger") -> dict:
        folder = Path(tempfile.mkdtemp(dir=self.dir))
        (folder / "Naota").mkdir()
        if source:
            shutil.copyfile(self.dir / source, work_log.log_path(folder))
        (folder / "refs.json").write_text(json.dumps(self.refs))
        done = subprocess.run([sys.executable, "-X", "utf8", __file__, "--measure", job, str(folder)], capture_output=True, text=True, encoding="utf-8")
        shutil.rmtree(folder, True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def measure(self, job, slow, mb=None, source="ledger") -> dict:
        """Memory is judged on the first run; times may try three fresh processes, since the machine may be busy."""
        for turn in range(3):
            got = self.child(job, source)
            if not turn:
                print(f"  [{job}] peak +{got['peak']:.1f} MB, latest wake-up {got['gap'] * 1000:.0f} ms, "
                      + ", ".join(f"{k} {v:.3f}s" for k, v in got["times"].items()), file=sys.stderr)
                if got["known"]:
                    self.assertLessEqual(got["peak"], mb or LIMITS["mb"], "memory")
                else:
                    print(f"  [{job}] memory check SKIPPED: this system reports no private memory", file=sys.stderr)
            late = [name for name, took in {"gap": got["gap"], "record": got.get("record", 0), **got["times"]}.items()
                    for key, limit in {**slow, "gap": 0.1}.items() if name.startswith(key) and took > limit]
            if not late:
                return got
        self.fail(f"{job}: too slow three times over: {late}, {got['times']}, gap {got['gap']:.3f}")

    def test_t21_t22_t23_office_question(self):
        self.assertLess(abs(self.size * SHARE / 94_000_000 - 1), 0.01)
        plain = self.child("plain")["plain"]
        print(f"  [plain] {self.size / 1e6:.1f} MB, {len(self.rows)} runs, bare loop {plain:.2f}s", file=sys.stderr)
        got = self.measure("office", {"first": 3 * plain, "office": LIMITS["office"]})
        self.assertLess(got["creep"], 2)  # keeping the 40 later answers would take about 5 MB
        rows = self.rows + [(PERF_NOW, "watch", "new", "mới", "ok", 1)] * 3
        asked = [(d, r) for d in (TODAY.isoformat(), LAST_YEAR) for r in (self.refs[:60], self.refs)]
        for (day, refs), answer in zip(asked, got["answers"]):
            self.assertEqual(answer, digest(expect_view(rows, day, refs)))

    def test_t21_t22_stats_page(self):
        got = self.measure("stats", {"week": LIMITS["week"], "long": LIMITS["long"]})
        self.assertEqual(got["answers"], {"week": expect_stats(self.rows, 7), "long": expect_stats(self.rows, 401)})

    def test_t24_five_people_at_once(self):
        got = self.measure("five", {"five": 1.5 * self.child("office")["times"]["first"] + LIMITS["five"]})
        self.assertTrue(got["same"] and got["apart"])
        self.assertEqual(got["answer"], expect_view(self.rows, TODAY.isoformat(), self.refs[:60]))

    def test_t24_t25_recording_and_another_brain_do_not_wait_for_a_first_read(self):
        got = self.measure("write", {"record": 0.3} if FULL else {})
        self.assertEqual((got["still_reading"], got["other"], got["runs"], got["newest"]), (True, 1, 1, "mid"))

    def test_t22_t23_t25_trim(self):
        got = self.measure("trim", {"trim": 3 * self.child("plain")["plain"], "record": 0.3})
        self.assertAlmostEqual(got["left"], 2 / 3, 2)
        self.assertEqual(got["total"], expect_stats(self.rows, 7)[-1] + S.DEFAULT_MINUTES["watch"])

    def test_t28_a_small_or_missing_ledger_costs_little(self):
        rows = build_ledger(self.dir / "small", 5_000_000, 1_000)
        self.assertTrue(30_000 < len(rows) < 36_000)
        self.measure("office", {"office": 0.1}, 6, "small")
        # Python takes memory in steps of 1 MB, so one step may fall in here whatever the code does.
        got = self.measure("five", {"five": 0.1}, 2, None)
        self.assertEqual(got["answer"]["latest"], [])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--measure"]:  # one job in a process of its own, answer on stdout
        job, where = sys.argv[2], Path(sys.argv[3])
        print(json.dumps(globals()[f"child_{job}"](where, json.loads((where / "refs.json").read_text()))))
    else:
        unittest.main(verbosity=1)
