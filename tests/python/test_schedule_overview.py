"""Run: python test_schedule_overview.py"""
from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import schedule_overview as so
from schedule_overview import Channel, ScheduleOverview, Wiring, make_router

logging.disable(logging.CRITICAL)
LONG_ERROR = "Conflict: terminated by other getUpdates request; make sure that only one bot instance is running"
GOOD = Channel("Telegram", True, True, True)


def boom(*_):
    raise OSError("broken")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.root = self.tmp / "brains"
        for name in ("shop", "home"):
            (self.root / name).mkdir(parents=True)
        self.settings, self.saves, self.noted = {}, [], []
        self.loops, self.reminders, self.channels, self.lang = {}, [], [GOOD], "vi"

        def save(changes):
            self.saves.append(changes)
            self.settings.update(changes)

        self.w = Wiring(
            brains_root=lambda: self.root, default_brain=lambda: self.root / "shop",
            display_name=lambda p: p.name.title(), resolve_key=lambda k: Path(k) if os.path.isabs(k) else self.root / k,
            loops=lambda p: self.loops.get(p.name, []), reminders=lambda: self.reminders, running_loop=lambda: "",
            note_brain=self.noted.append, read_settings=lambda: self.settings, save_settings=save,
            channels=lambda: self.channels, inbox=lambda: (True, ""), pick=lambda options: options[self.lang])
        self.s = ScheduleOverview(self.w)

    def outside(self, name="far"):
        path = self.tmp / "elsewhere" / name
        path.mkdir(parents=True)
        return path

    def brains(self, service=None):
        return {b["name"]: b for b in (service or self.s).overview()["brains"]}

    def names(self, service=None):
        return sorted(p.name for p in (service or self.s).brains_to_scan())


class Overview(Case):
    def test_h1_every_brain_with_its_rows(self):
        self.loops["shop"] = [{"slug": "report"}]
        self.reminders = [("home", {"id": 1}), ("shop", {"id": 2})]
        got = self.s.overview()["brains"]
        self.assertEqual([b["name"] for b in got], ["Shop", "Home"])  # default first
        self.assertEqual([b["is_default"] for b in got], [True, False])
        shop, home = str(self.root / "shop"), str(self.root / "home")
        self.assertEqual(got[0]["loops"], [{"slug": "report", "brain_name": "Shop", "brain_path": shop}])
        self.assertEqual(got[1]["reminders"], [{"id": 1, "brain_name": "Home", "brain_path": home}])
        self.assertEqual(self.reminders[0][1], {"id": 1})  # the store's own row is left alone

    def test_h1_outside_brain_never_opened(self):
        far = self.outside()
        self.reminders = [(str(far), {"id": 7})]
        self.assertEqual(self.brains()["Far"]["path"], str(far))

    def test_h1_running(self):
        self.assertEqual((self.s.overview()["running"], self.s.overview()["running_slug"]), (False, ""))
        self.w.running_loop = lambda: "report"
        self.assertEqual((self.s.overview()["running"], self.s.overview()["running_slug"]), (True, "report"))

    def test_h1_hung_brain_answers_in_time_without_piling_up(self):
        gate, home = threading.Event(), self.root / "home"
        self.addCleanup(gate.set)
        self.loops = {"shop": [{"slug": "a"}], "home": [{"slug": "b"}]}
        service = ScheduleOverview(self.w, budget_s=0.5)
        self.assertEqual(len(self.brains(service)["Home"]["loops"]), 1)
        self.w.loops = lambda p: (gate.wait() and []) if p == home else [{"slug": "a"}]
        before, start = threading.active_count(), time.monotonic()
        for _ in range(3):
            got = self.brains(service)
        self.assertLess(time.monotonic() - start, 3 * 0.5 + 1)
        self.assertEqual(len(got["Shop"]["loops"]), 1)
        self.assertEqual(len(got["Home"]["loops"]), 1)  # last known rows
        self.assertLessEqual(threading.active_count() - before, 2)

    def test_h1_default_budget_covers_a_slow_first_read(self):
        self.w.loops = lambda p: time.sleep(1.57) or [{"slug": "a"}]  # slowest cold read measured
        self.assertEqual(len(self.brains()["Home"]["loops"]), 1)
        self.assertGreaterEqual(so.BUDGET_S, 2 * 1.57)

    def test_h2_outside_shows_only_with_work(self):
        far = self.outside()
        self.settings[so.OUTSIDE_KEY] = [str(far)]
        self.assertNotIn("Far", self.brains())
        self.loops["far"] = [{"slug": "x"}]
        self.assertIn("Far", self.brains())

    def test_h2_one_folder_once(self):
        far = self.outside()
        odd = [str(far), str(far) + os.sep, str(far / ".." / "far")]
        if sys.platform == "win32":
            odd.append(str(far).upper())
        self.reminders = [(p, {"id": i}) for i, p in enumerate(odd)]
        self.reminders.append((str(self.root / "home" / ".." / "shop"), {"id": 99}))
        got = self.s.overview()["brains"]
        self.assertEqual(len(got), 3)
        by_path = {b["path"]: len(b["reminders"]) for b in got}
        self.assertEqual(by_path[str(self.root / "shop")], 1)
        self.assertIn(len(odd), by_path.values())

    def test_h2_link_to_a_sibling(self):
        try:
            os.symlink(self.root / "shop", self.root / "alias", target_is_directory=True)
        except OSError:
            self.skipTest("this account may not create links")
        self.assertEqual(sorted(self.brains()), ["Home", "Shop"])

    def test_h2_dot_folders_and_files_skipped(self):
        (self.root / ".trash" / "old").mkdir(parents=True)
        (self.root / "note.md").write_text("x")
        hidden = self.outside(".cache")
        self.reminders = [(str(self.root / ".trash"), {}), (str(self.root / ".trash" / "old"), {}), (str(hidden), {})]
        self.assertEqual(sorted(self.brains()), ["Home", "Shop"])
        self.assertEqual(self.names(), ["home", "shop"])

    def test_h3_broken_brain_is_empty_others_stay(self):
        self.loops = {"shop": [{"slug": "a"}], "home": [{"slug": "b"}]}
        self.brains()
        self.w.loops = lambda p: boom() if p.name == "home" else [{"slug": "a"}]
        self.w.display_name = lambda p: boom() if p.name == "home" else "Shop"
        got = self.brains()
        self.assertEqual(got["home"]["loops"], [])
        self.assertEqual(len(got["Shop"]["loops"]), 1)

    def test_h3_bad_key_or_row_spoils_only_itself(self):
        resolve = self.w.resolve_key
        self.w.resolve_key = lambda k: boom() if k == "lost" else resolve(k)
        self.reminders = [("lost", {"id": 1}), ("home", None), ("home", {"id": 2})]
        self.assertEqual([r["id"] for r in self.brains()["Home"]["reminders"]], [2])

    def test_h3_everything_broken_still_answers(self):
        for name in vars(self.w):
            setattr(self.w, name, boom)
        got = self.s.overview()
        self.assertEqual((got["brains"], got["running"], got["notify"]["warn"]), ([], False, ""))

    def test_h3_dead_drive_hides_only_its_own_brain(self):
        gate, far, real = threading.Event(), self.outside(), so._ident
        self.addCleanup(setattr, so, "_ident", real)
        self.addCleanup(gate.set)
        so._ident = lambda p: (gate.wait() and real(p)) if Path(p) == far else real(p)
        self.loops["shop"], self.reminders = [{"slug": "a"}], [(str(far), {"id": 1}), ("home", {"id": 2})]
        got = self.brains(ScheduleOverview(self.w, budget_s=0.5))
        self.assertEqual((len(got["Shop"]["loops"]), len(got["Home"]["reminders"])), (1, 1))

    def test_h3_h4_work_puts_brain_on_the_scan_list(self):
        far = self.outside()
        self.reminders = [(str(far), {"id": 1})]
        self.assertEqual(self.names(), ["home", "shop"])
        self.brains()
        self.assertEqual(self.noted, [far])
        self.assertEqual(self.names(), ["far", "home", "shop"])
        self.assertEqual(self.names(ScheduleOverview(self.w)), ["far", "home", "shop"])  # after a restart
        self.brains()
        self.assertEqual(len(self.saves), 1)  # polling writes nothing more


class Scan(Case):
    def test_h4_remember(self):
        far = self.outside()
        for path in (far, str(far) + os.sep, self.root / "shop"):
            self.s.remember(path)
        self.assertEqual(self.settings[so.OUTSIDE_KEY], [str(far)])

    def test_h4_unreadable_settings_never_overwrite_the_list(self):
        near, far = self.outside("near"), self.outside()
        self.settings[so.OUTSIDE_KEY] = [str(near)]
        read, self.w.read_settings = self.w.read_settings, boom
        self.assertRaises(OSError, self.s.remember, far)
        self.assertEqual(self.saves, [])
        self.assertIn("far", self.names())  # kept for this run
        self.w.read_settings = read
        self.s.remember(far)
        self.assertEqual(self.settings[so.OUTSIDE_KEY], [str(near), str(far)])

    def test_h4_unplugged_brain_returns(self):
        far = self.outside()
        self.s.remember(far)
        far.rmdir()
        self.assertEqual(self.names(), ["home", "shop"])
        far.mkdir()
        self.names()  # H10: a later ask does not wait for the disk, it reports what the ask before it found
        time.sleep(0.2)
        self.assertIn("far", self.names())

    def hang(self, folder):
        gate, real = threading.Event(), so._ident
        self.addCleanup(setattr, so, "_ident", real)
        self.addCleanup(gate.set)
        so._ident = lambda p: (gate.wait() and real(p)) if Path(p) == folder else real(p)

    def timed(self, service):
        start = time.monotonic()
        return self.names(service), time.monotonic() - start

    def test_h10_first_ask_may_wait_once_later_asks_never_do(self):
        far, service = self.outside(), ScheduleOverview(self.w, budget_s=1.0)
        self.settings[so.OUTSIDE_KEY] = [str(far)]
        self.hang(far)  # the drive is dead from the start
        names, took = self.timed(service)
        self.assertEqual(names, ["home", "shop"])
        self.assertLess(took, 1.0 + 0.5)  # the one wait has a limit
        before = threading.active_count()
        for _ in range(3):
            names, took = self.timed(service)
            self.assertEqual(names, ["home", "shop"])
            self.assertLess(took, 0.5)  # half the budget: a wait would take all of it
        time.sleep(0.2)  # lets the quick reads of the last ask end
        self.assertLessEqual(threading.active_count(), before)  # the dead drive still holds one thread only

    def test_h10_silent_drive_counts_as_last_known_and_a_new_brain_is_in_the_next_ask(self):
        far, near, service = self.outside(), self.outside("near"), ScheduleOverview(self.w, budget_s=1.0)
        self.settings[so.OUTSIDE_KEY] = [str(far)]
        self.assertEqual(self.names(service), ["far", "home", "shop"])
        service.remember(near)
        self.hang(far)
        names, took = self.timed(service)
        self.assertEqual(names, ["far", "home", "near", "shop"])
        self.assertLess(took, 0.5)


class Switch(Case):
    def test_h5_default_and_off(self):
        self.assertTrue(self.s.runs_here() and self.s.may_run("loop") and self.s.may_run("reminder"))
        self.assertEqual(self.s.set_runs(False), {"ok": True, "runs": False})
        self.assertIs(self.settings["schedules_off_here"], True)
        self.assertFalse(self.s.may_run("loop") or self.s.may_run("reminder"))
        self.assertTrue(self.s.may_run(so.MY_TASK))
        self.assertFalse(ScheduleOverview(self.w).runs_here())

    def test_h5_faults(self):
        self.s.set_runs(False)
        read, self.w.read_settings = self.w.read_settings, boom
        self.assertFalse(self.s.runs_here())  # last answer holds
        self.assertTrue(ScheduleOverview(self.w).runs_here())
        self.w.read_settings, self.w.save_settings = read, boom
        self.assertEqual(self.s.set_runs(True), {"ok": False, "runs": False})


class Notify(Case):
    def state(self, *channels, lang="vi"):
        self.channels, self.lang = channels, lang
        return self.s.overview()["notify"]

    def test_h6_one_usable_channel_is_enough(self):
        got = self.state(Channel("Zalo", False, False, False), GOOD)
        self.assertEqual(got, {"ok": True, "error": "", "warn": "", "kenh_ngoai": True, "thieu_kenh_ngoai": ""})

    def test_h6_says_what_each_channel_lacks(self):
        channels = Channel("Zalo", False, True, True), Channel("Telegram", True, False, False)
        got = self.state(*channels)
        self.assertFalse(got["kenh_ngoai"])
        self.assertEqual(got["thieu_kenh_ngoai"],
                         "Zalo: chưa bật. Telegram: chưa có mã kết nối, chưa chọn ai được nhận tin.")
        self.assertIn("Zalo: not turned on.", self.state(*channels, lang="en")["thieu_kenh_ngoai"])
        self.assertTrue(self.state()["thieu_kenh_ngoai"])

    def test_h6_inbox_state_passes_through(self):
        self.w.inbox = lambda: (False, "disk full")
        self.assertEqual((self.state(GOOD)["ok"], self.state(GOOD)["error"]), (False, "disk full"))

    def test_h7_failing_channel(self):
        got = self.state(Channel("Telegram", True, True, True, "revoked"), Channel("Zalo", False, True, True, "conflict"))
        self.assertIn("Telegram đang lỗi: mã kết nối", got["warn"])
        self.assertNotIn("Zalo", got["warn"])  # not set up, so not a fault
        self.assertIn("another machine", self.state(Channel("T", True, True, True, "conflict"), lang="en")["warn"])

    def test_h7_raw_error_is_short_and_keeps_no_secret(self):
        secret = "1234567890:" + "Ab3" * 11 + "xy"
        warn = self.state(Channel("T", True, True, True, f"GET /bot{secret}/getMe\nTraceback " + "word " * 80))["warn"]
        self.assertNotIn("Ab3", warn)
        self.assertNotIn("\n", warn)
        self.assertLess(len(warn), so.MAX_ERROR + 20)
        self.assertIn(LONG_ERROR, self.state(Channel("T", True, True, True, LONG_ERROR))["warn"])

    def test_h7_unreadable_settings_raise_no_alarm(self):
        self.w.channels = boom
        got = self.s.overview()["notify"]
        self.assertEqual((got["warn"], got["thieu_kenh_ngoai"]), ("", ""))

    def test_text_has_no_long_dashes(self):
        for options in so.TEXT.values():
            self.assertEqual(len(set(options.values())), 2)
            self.assertFalse({"\u2013", "\u2014"} & set("".join(options.values())))

    def test_words_are_picked_by_the_caller_not_by_a_language_code(self):
        asked = []
        self.w.pick = lambda options: asked.append(set(options)) or "<" + options["en"] + ">"
        self.channels = [Channel("Zalo", False, True, True)]
        self.assertEqual(self.s.outside_channel()["thieu_kenh_ngoai"], "Zalo: <not turned on>.")
        self.assertEqual(asked, [{"vi", "en"}] * len(so.TEXT))
        self.w.pick = boom  # a broken picker falls back to what it last chose, never to a guessed language
        self.assertEqual(self.s.outside_channel()["thieu_kenh_ngoai"], "Zalo: <not turned on>.")
        self.assertTrue(ScheduleOverview(self.w).outside_channel()["thieu_kenh_ngoai"].startswith("Zalo: "))

    def test_h8_error_of_160_characters_is_whole_and_longer_keeps_the_first_160(self):
        exact = ("why it broke " * 13)[:159] + "!"
        self.assertEqual(len(exact), 160)
        self.assertEqual(self.state(Channel("T", True, True, True, exact))["warn"], f"T đang lỗi: {exact}.")
        self.assertEqual(self.state(Channel("T", True, True, True, exact + "x"))["warn"], f"T đang lỗi: {exact}....")
        secret = "1234567890:" + "Ab3" * 11 + "xy"
        self.assertNotIn("Ab3", self.state(Channel("T", True, True, True, exact[:150] + " " + secret))["warn"])

    def test_h9_public_answer_follows_h6_and_reads_no_brain(self):
        for name in ("brains_root", "default_brain", "display_name", "resolve_key", "loops", "reminders",
                     "running_loop", "note_brain", "read_settings", "save_settings", "inbox"):
            setattr(self.w, name, lambda *_: self.fail("H9 must not touch brains or settings"))
        for channels in ([], [GOOD], [Channel("Zalo", False, True, True), Channel("Telegram", True, False, False)]):
            self.channels = channels
            got = self.s.outside_channel()
            self.assertEqual(set(got), {"kenh_ngoai", "thieu_kenh_ngoai"})
            self.assertEqual(got["kenh_ngoai"], bool(channels == [GOOD]))
            self.assertEqual(bool(got["thieu_kenh_ngoai"]), not got["kenh_ngoai"])
        self.w = None

    def test_h9_same_answer_as_the_page(self):
        self.channels = [Channel("Zalo", False, True, True)]
        page = self.s.overview()["notify"]
        self.assertEqual(self.s.outside_channel(), {k: page[k] for k in ("kenh_ngoai", "thieu_kenh_ngoai")})


class Http(Case):
    def test_h1_h5_contract(self):
        app = FastAPI()
        app.include_router(make_router(self.s))
        client, url = TestClient(app), "/schedules/this-machine"
        got = client.get("/viec/all").json()
        self.assertEqual(set(got), {"brains", "running", "running_slug", "notify"})
        self.assertEqual(set(got["brains"][0]), {"name", "path", "is_default", "loops", "reminders"})
        self.assertEqual(client.get(url).json(), {"ok": True, "runs": True})
        for value, runs in (("0", False), ("on", True), ("", False), ("TRUE", True), ("no", False), ("yes", True)):
            self.assertEqual(client.post(url, data={"runs": value}).json(), {"ok": True, "runs": runs})
        self.assertEqual(client.post(url, data={"other": "1"}).status_code, 400)
        self.assertTrue(self.s.runs_here())


if __name__ == "__main__":
    unittest.main()
