"""Connectors: start, stop, status, what they are handed. Codes: vong-doi-bot.md."""
import asyncio
import time
import unittest

from _bot_room import run, settle, told, vi
from bot_gate import Gate
from bot_profile import FIELD
from bot_runner import Runner
from bot_waiting import WaitingList


class Link:
    """A connector as the contract describes it. readers proves nobody shares a key."""

    readers, made = {}, []

    def __init__(self, token, allowed, answer, command, **extras):
        self.token, self.allowed, self.answer, self.command, self.extras = token, allowed, answer, command, extras
        self.status, self.last_error, self._task, self.bot_id = "off", "", None, None
        self.doc_moi_tin_nhom, self.loi_danh_tinh, self.loi_menu_lenh, self.kept = None, "", "", None
        Link.made.append(self)

    def keep_updates(self, account_id):
        self.kept = account_id

    def start(self):
        if self.token.startswith("bad"):
            raise ValueError("khoá sai dạng")
        self.status = "starting"
        self._task = asyncio.get_running_loop().create_task(self._read())

    async def _read(self):
        assert not Link.readers.get(self.token), "two readers on one key"
        Link.readers[self.token] = True
        try:
            self.status = "polling"
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            Link.readers[self.token] = False

    def stop(self):
        self._task.cancel()
        self.status, task, self._task = "stopped", self._task, None
        if self.token.startswith("rude"):
            self._task = task
            raise RuntimeError("no")


class Hook(Link):
    def start(self):
        self.status, self.webhook_active = "polling", True

    def stop(self):
        self.webhook_active = False


class World:
    def __init__(self, bots, **more):
        Link.readers, Link.made = {}, []
        self.bots, self.owner, self.seen, self.resumed, self.forgotten = {b["id"]: b for b in bots}, [], [], [], []
        self.gate = Gate(WaitingList(lambda: 1), get_bot=self.bots.get, pick=vi, exception_for=lambda b, p: b.get("ex"),
                         record_staff=lambda b, info: self.seen.append((b, info)))
        self.runner = Runner(self.gate)
        self.parts = dict(
            get_bot=self.bots.get, all_bots=lambda: list(self.bots.values()), accounts=lambda b: b["acc"], owner_tokens=lambda: self.owner,
            connector={"telegram": Link, "zalo": Link, "zalo_personal": Link, "messenger": Hook}.get, brain_dir=lambda b: "/brain",
            answer=self.answer, quiet_wait=lambda b, m: (b[FIELD["level"]], m["account_id"]), zalo_policy=lambda b, a: (b, a),
            resume_staff=self.resumed.append, forgotten=[self.forgotten.append], pick=vi, clock=lambda: 77)
        self.runner.wire(**{**self.parts, **more})

    async def answer(self, bot_id, text, meta, progress, alive):
        self.seen.append((bot_id, text, meta))
        await asyncio.sleep(0)
        return {"text": "dạ", "files": [], "alive": alive()}


def acc(account, token, channel="telegram"):
    return {"account_id": account, "channel": channel, "token": token}


def bot(bot_id="b", *accounts, **more):
    return {"id": bot_id, "enabled": True, "acc": list(accounts) or [acc("t", bot_id + "T")], **more}


class StartStop(unittest.TestCase):
    def test_h1_l3_1_reasons(self):
        async def go():
            w = World([bot("b", acc("t", "T"), acc("n", " "), acc("z", "bad", "zalo")), bot("none", acc("t", "")), bot("bad", acc("t", "bad1"), acc("w", "W", "fax"))])
            ok, why = w.runner.start("b")
            self.assertTrue(ok)
            self.assertIn("khoá sai dạng", why)
            self.assertNotIn("(n)", why)
            self.assertEqual(len(w.runner.status("b")["accounts"]), 2)
            reasons = [Runner(w.gate).start("b"), w.runner.start("la"), w.runner.start("none"), w.runner.start("bad")]
            self.assertEqual([r[0] for r in reasons], [False] * 4)
            self.assertEqual(len({r[1] for r in reasons}), 4)
            self.assertIn("fax", reasons[3][1])
            self.assertIn("khoá sai dạng", reasons[3][1])
            w.bots["b"]["acc"] = []
            self.assertFalse(w.runner.start("b")[0])
            self.assertTrue(w.runner.is_running("b"))
        run(go())

    def test_h2_restart_never_two_readers(self):
        async def go():
            w = World([bot()])
            w.runner.start("b")
            await settle()
            w.runner.start("b")
            self.assertEqual(w.runner.status("b")["state"], "starting")
            w.runner.start("b")
            w.runner.stop("b")
            self.assertTrue(w.runner.start("b")[0])
            await settle()
            self.assertEqual((w.runner.status("b")["state"], Link.readers), ("running", {"bT": True}))
            self.assertEqual(sum(x.status == "polling" for x in Link.made), 1)
        run(go())

    def test_h2_same_key_in_two_bots(self):
        async def go():
            w = World([bot("a", acc("t", "K")), bot("b", acc("t", "K"), acc("t2", "K2"))])
            w.runner.start("a")
            ok, why = w.runner.start("b")
            self.assertTrue(ok and why)
            await settle()
            w.runner.stop("a")
            self.assertEqual(w.runner.start("b"), (True, ""))
            await settle()
        run(go())

    def test_h3_owner_key(self):
        async def go():
            w = World([bot("b", acc("t", "T"), acc("z", "Z", "zalo"))])
            w.owner = ["T"]
            ok, why = w.runner.start("b")
            self.assertTrue(ok)
            self.assertIn(told("owner_key", channel="telegram"), why)
            w.owner = []
            w.runner.start("b")
            await settle()
            self.assertEqual(w.runner.release_key("T"), ["b"])
            self.assertEqual(w.runner.release_key("T") + w.runner.release_key(""), [])
            status = w.runner.status("b")
            self.assertEqual((status["running"], status["state"], [a["running"] for a in status["accounts"]]), (True, "error", [False, True]))
            w = World([bot()], owner_tokens=lambda: 1 / 0)
            self.assertTrue(w.runner.start("b")[0])
        run(go())

    def test_h4_h5_sync(self):
        async def go():
            w = World([bot("on"), bot("off", enabled=False), bot("sick", acc("t", "bad")), bot("rude", acc("t", "rude"), acc("u", "U"))])
            w.runner.start("off")
            w.runner.start("rude")
            self.assertEqual(w.runner.sync(), {"running": 2, "errors": {"sick": "telegram (t): khoá sai dạng"}})
            await settle()
            made = len(Link.made)
            w.runner.sync()
            self.assertEqual(len(Link.made), made + 1)  # only the sick one is tried again
            w.runner.stop("rude")
            await settle()
            self.assertEqual((w.runner.status("rude")["state"], Link.readers["U"], Link.readers["rude"]), ("off", False, False))
            del w.bots["on"]
            w.runner.sync()
            self.assertFalse(w.runner.is_running("on"))
            w.runner.stop_all()
        run(go())

    def test_h7_forget_and_l3_2(self):
        async def go():
            w = World([bot(staff_contact={"account_id": "a", "chat_id": "9"})])
            w.runner.start("b")
            await settle()
            self.assertEqual(w.resumed, ["b"])
            w.gate.waiting.seen("b", "-5", "Nhóm")
            w.runner.stop("b")
            w.runner.start("b")
            self.assertEqual(len(w.gate.waiting.rows("b")), 1)
            w.runner.forget("b")
            self.assertEqual((w.gate.waiting.rows("b"), w.forgotten, w.runner.is_running("b")), ([], ["b"], False))
        run(go())

    def test_l3_3_stopped_connector_sends_nothing(self):
        async def go():
            w = World([bot()])
            w.runner.start("b")
            await settle()
            link = Link.made[0]
            self.assertTrue((await link.answer("chào", {"chat_id": "1"}))["alive"])
            job = asyncio.ensure_future(link.answer("chào", {"chat_id": "1"}))
            await asyncio.sleep(0)
            w.runner.stop("b")
            self.assertEqual((await job)["text"], "")
            self.assertEqual((await link.answer("x", {}))["im_lang"], True)
            self.assertEqual((link.extras["precheck_fn"]("x", {}), await link.command("help")), ({}, {"reply": ""}))
        run(go())


class Wiring(unittest.TestCase):
    """loi-noi.md, the N codes."""

    OFF = {"running": False, "state": "off", "last_error": "", "answered": 0, "accounts": []}

    def test_n16_nothing_could_start(self):
        async def go():
            w = World([bot("b", acc("t", "T"), acc("z", "bad", "zalo"))], channel_name=lambda c: c.upper())
            w.runner.start("b")
            await settle()
            self.assertEqual([a["state"] for a in w.runner.status("b")["accounts"]], ["running", "error"])
            w.owner = ["T"]
            ok, why = w.runner.start("b")
            self.assertFalse(ok)
            self.assertIn("TELEGRAM (t): " + told("owner_key", channel="TELEGRAM"), why)
            self.assertIn("ZALO (z): khoá sai dạng", why)
            await settle()
            self.assertEqual((w.runner.status("b"), Link.readers["T"]), (self.OFF, False))
        run(go())

    def test_n16_owner_takes_the_last_key(self):
        async def go():
            w = World([bot("b", acc("t", "T"), acc("z", "bad", "zalo"))])
            w.runner.start("b")
            await settle()
            self.assertEqual(w.runner.release_key("T"), ["b"])
            self.assertEqual(w.runner.status("b"), self.OFF)
        run(go())

    def test_n17_stop_says_if_it_was_running(self):
        async def go():
            w = World([bot()])
            w.runner.start("b")
            self.assertEqual([w.runner.stop("b"), w.runner.stop("b"), w.runner.stop("lạ")], [True, False, False])
        run(go())

    def test_n11_unknown_keys_travel_on(self):
        async def go():
            w = World([bot()])
            w.runner.start("b")
            await Link.made[0].answer("❤", {"chat_id": "1", "react_to": "m9", "reaction": "❤", "la": {"x": 1}})
            self.assertEqual({k: w.seen[0][2][k] for k in ("react_to", "reaction", "la")}, {"react_to": "m9", "reaction": "❤", "la": {"x": 1}})
        run(go())

    def test_n25_words_of_turning_on(self):
        class Dead(Link):
            def start(self):
                raise OSError("mạng đứt")

        class Mute(Link):
            def start(self):
                self.status = "error"

        async def go():
            w = World([bot("k", {"account_id": "z", "channel": "zalo", "token": ""}), bot("f", acc("x", "X", "fax")), bot("d", acc("d", "D", "dead")),
                       bot("m", acc("m", "M", "mute"))], connector={"dead": Dead, "mute": Mute}.get)
            self.assertEqual(Runner(w.gate).start("k")[1], told("not_ready"))
            self.assertEqual(w.runner.start("lạ")[1], told("no_bot"))
            self.assertEqual(w.runner.start("k")[1], told("no_key", channel="zalo"))
            self.assertIn(told("no_connector", channel="fax"), w.runner.start("f")[1])
            self.assertIn(told("start_failed", channel="dead") + " mạng đứt", w.runner.start("d")[1])
            self.assertIn(told("start_failed", channel="mute"), w.runner.start("m")[1])
        run(go())


class Handed(unittest.TestCase):
    def test_what_a_connector_gets(self):
        async def go():
            b = bot("b", acc("t", "T"), acc("zb", "ZB", "zalo"), acc("zp", "ZP", "zalo_personal"), acc("m", "M", "messenger"))
            w = World([b])
            w.runner.start("b")
            tele, zbot, zper, mess = Link.made
            self.assertEqual((tele.allowed, tele.account_id, tele.naota_bot_id, tele.bot_id, tele.kept), ([], "t", "b", None, "t"))
            self.assertEqual(sorted(set(tele.extras) - {"callback_fn"}), ["commands", "download_dir", "event_fn", "giau_trang_thai", "precheck_fn"])
            self.assertIsNone(tele.extras["callback_fn"])
            self.assertIs(tele.extras["giau_trang_thai"], True)
            self.assertEqual([c["command"] for c in tele.extras["commands"]], ["help", "nhanvien", "id"])
            self.assertEqual(tele.extras["download_dir"]("1").parts[-3:], ("brain", "inbox", "khach"))
            self.assertEqual((zbot.kept, zper.extras["policy"], "policy" in zbot.extras, "cfg_fn" in mess.extras), (None, ("b", "zp"), False, False))
            w.bots["b"] = {**b, "name": "mới", "ex": {"muc_quyen": "auto"}}
            self.assertEqual(zbot.extras["cfg_fn"]()["name"], "mới")
            self.assertEqual(tele.quiet_wait_fn("9", {}), ("auto", "t"))
            meta = {"chat_id": "1", "chat_type": "private"}
            await zbot.answer("hỏi", meta)
            self.assertEqual((w.seen[0][2]["account_id"], w.seen[0][2]["_kenh"], len(meta)), ("zb", "zalo", 2))
            await mess.extras["event_fn"]("staff_sent", {"chat_id": "1"})
            self.assertEqual(w.seen[1][1]["account_id"], "m")
            self.assertIsNone(tele.extras["precheck_fn"]("x", meta))
            del w.bots["b"]
            self.assertEqual((zbot.extras["cfg_fn"](), tele.extras["precheck_fn"]("x", meta), tele.quiet_wait_fn("9")), ({}, {}, 0))
        run(go())


class Status(unittest.TestCase):
    def test_h8_h9_h10(self):
        async def go():
            w = World([bot("b", acc("t", "T"), acc("z", "Z", "zalo"), acc("m", "M", "messenger"))])
            off = {"running": False, "state": "off", "last_error": "", "answered": 0, "accounts": []}
            self.assertEqual(w.runner.status("b"), off)
            w.runner.start("b")
            self.assertEqual(w.runner.status("b")["state"], "starting")
            await settle()
            tele, zalo, hook = Link.made
            tele.bot_id, tele.doc_moi_tin_nhom, tele.loi_menu_lenh = 123, False, "menu"
            w.runner.note_answer("b")
            s = w.runner.status("b")
            self.assertEqual((s["running"], s["state"], s["raw"], s["doc_moi_tin_nhom"], s["da_hoi_telegram"], s["loi_menu_lenh"], s["loi_danh_tinh"]),
                             (True, "running", "polling", False, True, "menu", ""))
            self.assertEqual((s["answered"], s["started_at"], s["last_at"], len(s["accounts"])), (1, 77, 77, 3))
            self.assertEqual(set(s["accounts"][0]), {"account_id", "running", "state", "raw", "last_error", "doc_moi_tin_nhom", "da_hoi_telegram", "loi_danh_tinh", "loi_menu_lenh"})
            zalo.status, tele.last_error = "conflict", "chữ của Telegram"
            s = w.runner.status("b")
            self.assertEqual((s["running"], s["state"], s["raw"], s["last_error"]), (True, "error", "conflict", "chữ của Telegram"))
            zalo.last_error = "khoá bị thu hồi"
            self.assertEqual(w.runner.status("b")["last_error"], "khoá bị thu hồi")
            zalo.status = "polling"
            tele._task.cancel()
            await settle()
            self.assertEqual([a["state"] for a in w.runner.status("b")["accounts"]], ["error", "running", "running"])
            hook.webhook_active = False
            self.assertEqual(w.runner.status("b")["accounts"][2]["state"], "error")
            zalo.status = "error"
            self.assertFalse(w.runner.is_running("b"))
            w.runner.stop("b")
            self.assertEqual(w.runner.status("b"), off)
        run(go())

    def test_l3_5_a_hundred_bots(self):
        async def go():
            w = World([bot(f"b{i}") for i in range(100)])
            w.runner.sync()
            await settle()
            w.runner.parts.get_bot = w.runner.parts.accounts = None
            start = time.perf_counter()
            self.assertTrue(all(w.runner.status(f"b{i}")["running"] for i in range(100)))
            self.assertLess(time.perf_counter() - start, 0.1)
            w.runner.stop_all()
        run(go())


if __name__ == "__main__":
    unittest.main()
