"""Run: python tests/python/test_agent_mute.py. Test names carry the behaviour codes of mo-ta.md."""
from _paths import SERVER  # noqa: F401
import asyncio
import ctypes
import json
import os
import tempfile
import threading
import time
import timeit
import unittest
from datetime import datetime, timedelta, timezone, tzinfo
from itertools import product
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

import agent_mute as am

VN, T, OLD = timezone(timedelta(hours=7)), 1797955800, 1766300000.0


class NewYork(tzinfo):
    BACK, FORWARD = 1793512800, 1805007600  # by hand, no tzdata here: 01/11/2026 06:00Z, 14/03/2027 07:00Z

    dst = lambda self, when: None
    _hours = lambda self, unix: -5 if self.BACK <= unix < self.FORWARD else -4

    def utcoffset(self, when):
        wall = when.replace(tzinfo=timezone.utc, fold=0).timestamp()
        fits = [h for h in (-4, -5) if self._hours(wall - h * 3600) == h] or [-5]
        return timedelta(hours=fits[min(when.fold, len(fits) - 1)])

    def fromutc(self, when):
        return when + timedelta(hours=self._hours(when.replace(tzinfo=timezone.utc).timestamp()))


def hold(path, readable):
    """Another program keeps the file; returns the release function."""
    if os.name == "nt":
        k32 = ctypes.WinDLL("kernel32")
        k32.CreateFileW.restype = ctypes.c_void_p
        handle = k32.CreateFileW(str(path), 0x80000000, int(readable), None, 3, 0, None)
        return lambda: k32.CloseHandle(ctypes.c_void_p(handle))
    patches = [mock.patch("os.replace", side_effect=PermissionError)]
    readable or patches.append(mock.patch.object(Path, "read_bytes", side_effect=PermissionError))
    [p.start() for p in patches]
    return lambda: [p.stop() for p in patches]


class Clock:
    """Stands in for the module's `time`: only its own waits count, so a loaded machine cannot eat a deadline."""
    def __init__(self, release):
        self.now, self.release, self.waiting, self.resume = 0, release, threading.Event(), threading.Event()

    def sleep(self, seconds):
        if not self.waiting.is_set():  # freeze the click in its first wait
            self.waiting.set()
            self.resume.wait(30)
        assert self.now < 9, "never gives up"
        time.sleep(seconds)
        self.now = round(self.now + seconds, 6)
        self.now >= 1 and self.release()

    monotonic = perf_counter = time = lambda self: self.now


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "agent_notify.json"
        self.now, self.zone, self.packets, self.on_packet = T, VN, [], lambda: None
        self.chats = {"agents": {}, "workflows": {}}
        self.log, self.rows = mock.Mock(), lambda: json.loads(self.path.read_text())
        self.restart()

    def restart(self):
        self.mutes = am.AgentMutes(self.path, lambda b: "/nha/b1" if b == "brain" else b,
                                   lambda: self.zone, lambda: self.now, self.log)

        async def broadcast(packet):
            self.packets.append(packet)
            self.on_packet()

        def counts(brain, skip):
            self.asked = (brain, skip)
            return self.chats(skip) if callable(self.chats) else self.chats
        app = FastAPI()
        app.include_router(am.make_router(self.mutes, counts, broadcast, lambda vi, en: en))
        self.web = TestClient(app)

    def post(self, choice, slug="ke-toan", brain="brain", where="mute"):
        return self.web.post(f"/agents/{where}", data={"brain": brain, "slug": slug, "choice": choice})

    def put(self, rows):
        self.path.write_text(rows if isinstance(rows, str) else json.dumps(rows))

    def muted(self, slug="ke-toan", brain="brain"):
        return self.mutes.is_muted(f"agent:{slug}", brain)

    def page(self, **query):
        return self.web.get("/agents/unread", params=query).json()

    def assertCheap(self, step, limit):
        """Processor time, which other programs cannot use up. That nobody waits is checked in H13."""
        self.assertLess(timeit.timeit(step, number=20, timer=time.process_time) / 20, limit)

    def assertUntil(self, table):
        for clicked, choice, wake in table:
            self.now = clicked
            self.assertEqual(self.post(choice).json(), {"ok": True, "muted_until": wake}, (clicked, choice))
            for self.now, want in ((wake - 1, True), (wake, False)):
                self.assertIs(self.muted(), want, (clicked, choice))

    def test_H1_H3_vietnam_table(self):
        self.assertUntil([
            (1797955800, "8am", 1797987600), (1798009500, "1h", 1798013100), (1797980400, "8am", 1797987600),
            (1797987540, "8am", 1797987600), (1797987600, "8am", 1798074000), (1798039800, "4h", 1798054200),
            (1798729200, "8am", 1798765200)])

    def test_H1_forever_off_and_last_click_wins(self):
        self.assertEqual(self.post("forever").json()["muted_until"], -1)
        self.now += 10**9
        self.assertEqual((self.muted(), self.post("1h").json()["muted_until"]), (True, self.now + 3600))
        self.assertEqual((self.post("off").json(), self.muted()), ({"ok": True, "muted_until": 0}, False))

    def test_H2_new_york_table(self):
        self.zone = NewYork()
        self.assertEqual(datetime.fromtimestamp(1793514600, self.zone).strftime("%H:%M"), "01:30")
        self.assertUntil([
            (1793498400, "8am", 1793538000), (1804993200, "8am", 1805025600), (1805005800, "1h", 1805009400),
            (1793511000, "1h", 1793514600), (1793502000, "4h", 1793516400)])

    def test_H4_same_slug_in_two_brains(self):
        self.post("forever", "cham-soc")
        self.assertEqual((self.muted("cham-soc"), self.muted("cham-soc", "/nha/b2")), (True, False))
        self.assertEqual(self.page(brain="/nha/b2")["agents"], {})

    def test_H5_rejected(self):
        self.post("forever")
        before, _ = self.path.read_bytes(), self.packets.clear()
        for where, choice, slug in [("mute", c, "ke-toan") for c in ("2h", "mai", "", " ")] + [
                (w, "off", s) for w in ("mute", "opened") for s in ("", "  ", "a|b", "|")]:
            told = self.post(choice, slug, where=where)
            self.assertEqual((told.status_code, told.json()), (400, {"ok": False, "error": mock.ANY}), (choice, slug))
        self.assertEqual((self.path.read_bytes(), self.packets), (before, []))

    def test_H6_table(self):
        self.post("forever", "san-deal")
        for channel, brain, want in [
                ("agent:san-deal", "brain", True), ("agent:san-deal", "/nha/b1", True),
                ("agent:san-deal", "", True), ("agent:san-deal", None, True),
                ("agent:san-deal", "/nha/b2", False), ("agent:ke-toan", "brain", False), ("web", "brain", False)]:
            self.assertIs(self.mutes.is_muted(channel, brain), want, (channel, brain))

    def test_H7_doubt_means_ringing(self):
        self.post("forever")
        for channel, brain in [(None, None), ("", ""), ("agent:", "brain"), (5, 5), ("agent:x", [])]:
            self.assertIs(self.mutes.is_muted(channel, brain), False)
        for broken in (b"", b"{", b"[]", b"null", b'{"/nha/b1|ke-toan": {"muted_until": -1}', b"[" * 99999, b"\xff\xfe\0"):
            self.path.write_bytes(broken)
            self.assertIs(self.muted(), False, broken[:50])

    def test_H7_steady_and_light_while_clicks_are_saving(self):
        self.post("forever", "san-deal")
        clicker = threading.Thread(target=lambda: [self.mutes.mute("", "x", c) for c in ("1h", "off") * 40])
        clicker.start()
        while clicker.is_alive():
            self.assertTrue(self.muted("san-deal"))
            time.sleep(0.0005)
        self.assertCheap(lambda: self.muted("san-deal"), 0.005)

    def test_H8_list(self):
        self.chats = {"agents": {"ke-toan": {"n": 5, "chats": 2, "last_at": 1766458800.5},
                                 "san-deal": {"n": 0, "chats": 0, "last_at": None}},
                      "workflows": {"bao-cao": {"n": 1, "chats": 1}}}
        self.put({"/nha/b1|ke-toan": {"muted_until": -1}, "/nha/b1|dich-thuat": {"muted_until": -1},
                  "/nha/b1|hong": 7, "la": None, "/nha/b1|inf": {"muted_until": float("inf")},
                  "/nha/b1|chu": {"muted_until": "x"}, "/nha/b2|khac": {"muted_until": -1}})
        self.assertEqual(self.page(brain=" "), {"ok": True, "workflows": {"bao-cao": {"n": 1, "chats": 1}}, "agents": {
            "ke-toan": {"n": 5, "chats": 2, "last_at": 1766458800.5, "muted_until": -1},
            "san-deal": {"n": 0, "chats": 0, "last_at": 0, "muted_until": 0},
            "dich-thuat": {"n": 0, "chats": 0, "last_at": 0, "muted_until": -1}}})

    def test_H9_skip_reaches_the_chat_store(self):
        self.chats = lambda skip: {"agents": {"ke-toan": {"n": 1 if skip else 5}}, "workflows": {}}
        seen = self.page(skip="c1,c2")["agents"]["ke-toan"]["n"]
        self.assertEqual((seen, self.asked), (1, ("brain", "c1,c2")))
        self.assertEqual(self.page()["agents"]["ke-toan"]["n"], 5)

    def test_H10_fast_and_off_the_event_loop(self):
        self.put({f"/nha/b1|a{i}": {"read_at": OLD, "muted_until": -1} for i in range(300)})
        self.assertEqual(len(self.page()["agents"]), 300)
        self.assertCheap(self.page, 0.05)
        # Raises only off the loop; also shows that a failing chat store is told, not hidden.
        self.chats = lambda skip: asyncio.get_running_loop() and {"agents": {}, "workflows": {}}
        self.assertEqual((self.page()["ok"], self.log.exception.called), (False, True))

    def test_H11_tabs_told_after_saving(self):
        seen = []
        self.on_packet = lambda: seen.append(self.muted())
        [self.post(choice, where=where) for choice, where in (("forever", "mute"), ("off", "mute"), ("", "opened"))]
        packet = {"type": "agent_read", "slug": "ke-toan", "brain": "/nha/b1"}
        self.assertEqual((self.packets, seen), ([packet] * 3, [True, False, False]))
        self.on_packet = lambda: 1 / 0
        self.assertTrue(self.post("forever").json()["ok"] and self.muted() and self.log.exception.called)

    @mock.patch.object(am, "GIVE_UP_AFTER", 60)  # twelve saves in a row may be slow under load
    def test_H12_clicks_at_once(self):
        clicks = [threading.Thread(target=self.mutes.mute, args=("", f"a{i}", "forever")) for i in range(12)]
        [step() for name in ("start", "join") for step in [getattr(c, name) for c in clicks]]
        self.assertEqual(len(self.rows()), 12)

    def test_H13_disk_full_or_crash_keeps_old_marks(self):
        self.post("forever", "san-deal")
        before, _ = self.path.read_bytes(), self.packets.clear()
        for broken, where in product(("os.fsync", "os.replace"), ("mute", "opened")):
            with mock.patch(broken, side_effect=OSError(28, "disk full")):
                self.assertFalse(self.post("forever", where=where).json()["ok"])
        self.assertEqual((self.path.read_bytes(), self.packets, self.log.exception.call_count), (before, [], 4))
        self.assertEqual((self.muted(), os.listdir(self.path.parent)), (False, [self.path.name]))

    def test_H13_busy_file(self):
        for readable, warm, busy in product((True, False), repeat=3):
            with self.subTest(readable=readable, warm=warm, busy=busy):
                self.put({"/nha/b1|san-deal": {"read_at": OLD, "muted_until": -1}})
                self.restart()
                warm and self.muted()
                release, answer = hold(self.path, readable), []
                with mock.patch.object(am, "time", Clock(release if busy else lambda: None)) as clock:
                    click = threading.Thread(target=lambda: answer.append(self.post("forever").json()["ok"]))
                    self.assertTrue((click.start(), clock.waiting.wait(30))[1])
                    ask = lambda: self.assertTrue((self.muted("san-deal"), self.page()["ok"])[1])
                    # One quick try is enough: load slows some tries, waiting for the click slows them all.
                    self.assertTrue(any(timeit.timeit(ask, number=1) < 0.2 for _ in range(50)))
                    self.assertEqual(clock.now, 0)  # nobody waited while the click was frozen
                    clock.resume.set()
                    click.join()
                self.assertEqual((answer, clock.now < 2), ([busy], True))
                busy or release()
                saved = "/nha/b1|ke-toan" in self.rows()
                self.assertEqual((self.muted(), saved, self.muted("san-deal")), (busy, busy, True))

    def test_H14_read_at_table_and_other_rows(self):
        for (before, wants), (choice, until) in product([
                ({"read_at": OLD, "muted_until": 0.0, "la": [1]}, [OLD]), (None, [T]),
                ({"muted_until": -1}, [T]), ({"read_at": "x"}, [T]), ("hong", [T]),
                ({"read_at": 0, "muted_until": 0}, [0, T])], (("forever", -1), ("off", 0))):
            others = {"/nha/b1|cham-soc": {"muted_until": -1}, "/nha/b2|ke-toan": {"read_at": 5, "x": 1}, "la": 3}
            self.put({**others, **({"/nha/b1|ke-toan": before} if before else {})})
            self.restart()
            rows = self.post(choice).json()["ok"] and self.rows()
            row = rows.pop("/nha/b1|ke-toan")
            self.assertEqual((rows, row["read_at"] in wants), (others, True))
            kept = [1] if row["read_at"] == OLD else None
            self.assertEqual((row["muted_until"], row.get("la"), self.muted("cham-soc")), (until, kept, True))

    def test_H14_missing_empty_or_damaged_file_accepts_clicks(self):
        for content in (None, "", "{oops", "[1]"):
            self.path.unlink(missing_ok=True) if content is None else self.put(content)
            done = self.post("forever").json()["ok"], self.rows()
            self.assertEqual(done, (True, {"/nha/b1|ke-toan": {"read_at": T, "muted_until": -1}}))

    def test_contract_opened_and_loose_input(self):
        self.assertEqual(self.post(" 8AM ", " Ke-Toan ", "").json(), {"ok": True, "muted_until": 1797987600})
        self.now += 5
        self.assertEqual(self.post("", " Ke-Toan", where="opened").json(), {"ok": True, "read_at": T + 5})
        self.assertEqual(self.rows(), {"/nha/b1|Ke-Toan": {"read_at": T + 5, "muted_until": 1797987600}})
        self.assertEqual(self.post("off", "moi").json(), {"ok": True, "muted_until": 0})


if __name__ == "__main__":
    unittest.main()
