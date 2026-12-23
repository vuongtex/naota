"""May a message go on, the waiting list, customer commands. Codes: vong-doi-bot.md."""
import copy
import time
import unittest

from _bot_room import run, told, vi
import bot_profile as P
from bot_gate import REPORTED_ROOM, Gate
from bot_waiting import ROOM, TOLD_ROOM, WaitingList


class World:
    def __init__(self, **bot):
        self.bot = {"id": "b", "name": "Sen", **{P.FIELD.get(k, k): v for k, v in bot.items()}}
        self.off, self.mode, self.duty, self.tag, self.exc, self.bell = False, "ai", True, False, None, True
        self.inbox, self.bells, self.pictures, self.saved, self.staff, self.choice = [], [], [], [], [], {}
        self.waiting = WaitingList(lambda: 5)
        self.gate = Gate(
            self.waiting, get_bot=lambda b: self.bot if b == "b" else None, exception_for=lambda b, p: self.exc, chat_choices=lambda p, m: self.choice,
            chat_off=lambda b, p: self.off, chat_mode=lambda p: self.mode, tagged=lambda b, m: self.tag, on_duty=lambda b, now: self.duty,
            name_called=lambda b, t, m: "Sen ơi" in t and not m.get("react_to"), write_customer=lambda b, m, t: self.inbox.append(("khách", m["account_id"], t)),
            write_bot=lambda b, m, t: self.inbox.append(("bot", m["account_id"], t)), save_groups=lambda b, ids: self.saved.append(ids),
            staff_reply=lambda b, t, m: t == "trả lời nội bộ", saw_picture=lambda b, t, m: self.pictures.append(t),
            bell_customer=self.ring, record_staff=lambda b, i: self.staff.append(i), pick=vi, clock=lambda: 9)

    def ring(self, bot, place, words):
        self.bells.append((place.chat, words))
        return self.bell

    def check(self, text="hỏi", chat="-5", private=False, channel="telegram", **meta):
        kind = "private" if private else "group"
        return self.gate.check("b", text, {"chat_id": chat, "chat_type": kind, "account_id": "a", "_kenh": channel, "user_name": "Vy", "user_id": "u", "chat_title": "Hội mẹ", **meta})

    def why(self, **meta):
        return self.gate.why_silent(self.gate.applied(self.bot, meta), {"chat_type": "group", "chat_id": "-5", **meta})

    def rows(self):
        return [(r["chat_id"], r["lan"]) for r in self.waiting.rows("b")]


class Scope(unittest.TestCase):
    def test_scope_table(self):
        for scope, private_ok, group_ok in (("all", True, True), ("nhom", True, False), (None, True, False), ("chon", False, False), ("lạ", False, False)):
            w = World(scope=scope)
            self.assertEqual(w.check(private=True, chat="1") is None, private_ok, scope)
            self.assertEqual(w.check(mentioned=True) is None, group_ok, scope)
        w = World(scope="chon", people=["u"], groups=["-5"])
        self.assertIsNone(w.check(private=True, chat="1"))
        self.assertIsNone(w.check(mentioned=True))

    def test_raised_person_is_chosen(self):
        w = World(scope="chon", level="read_docs")
        for level, ok in (("auto", True), ("suggest", False), ("read_docs", False)):
            w.exc = {"muc_quyen": level, "ten": "x"}
            self.assertEqual(w.check(private=True, chat="1") is None, ok, level)

    def test_when_the_bot_speaks_and_h12(self):
        for when, plain in (("mention", False), ("always", True), ("auto", True), ("lạ", False)):
            w = World(scope="all", speak_when=when)
            self.assertEqual(w.check() is None, plain, when)
            self.assertEqual(w.check(reply_to_bot=True) is None, when != "lạ", when)
        w = World(scope="all")
        w.choice = {"speak_when": {"value": "always", "bot_id": "b"}}
        self.assertIsNone(w.check())
        w.choice["speak_when"]["bot_id"] = "khác"
        self.assertEqual(w.check(), {})

    def test_h21_both_forms_of_a_group_id(self):
        self.assertTrue(P.chat_in("-1004455", ["-4455"]) and P.chat_in("-4455", [{"chat_id": "-1004455"}]) and P.chat_in(-4455, [-4455]))
        self.assertFalse(P.chat_in("-1004455", ["-4456"]) or P.chat_in("4455", ["-4455"]) or P.chat_in("", [""]))
        w = World(groups=["-1", "-4455", "-9"])
        run(w.gate.event("b", "nhom_nang_cap", {"chat_id": "-4455", "chat_id_moi": "-1004455"}))
        self.assertEqual(w.saved, [["-1", "-1004455", "-9"]])
        w = World(groups=["-4455", "-1007"])
        run(w.gate.event("b", "nhom_nang_cap", {"chat_id": "-4455", "chat_id_moi": "-1007"}))
        self.assertEqual(w.saved, [["-1007"]])


class Results(unittest.TestCase):
    def test_h13_chat_off_beats_everything(self):
        w = World(scope="all")
        w.off = w.tag = True
        w.duty = False
        self.assertEqual((w.check(mentioned=True), w.why(), len(w.inbox)), ({}, "chat_tat", 1))
        w.check()
        self.assertEqual(len(w.inbox), 1)
        w = World()
        w.off = True
        w.check(mentioned=True)
        self.assertEqual((w.inbox, w.rows()), ([], []))

    def test_h15_person_not_chosen(self):
        w = World(scope="chon")
        w.duty, w.tag = False, True
        w.check("cho hỏi" + "x" * 300, "77", True)
        row = w.waiting.rows("b")[0]
        self.assertEqual({k: row[k] for k in ("chat_id", "loai", "ten", "ts", "lan")}, {"chat_id": "77", "loai": "private", "ten": "Vy", "ts": 5, "lan": 1})
        self.assertEqual((len(row["cau"]), w.inbox, w.why(chat_type="private", chat_id="77")), (200, [], "nguoi_chua_chon"))

    def test_h16_h17_example_3(self):
        w = World()
        self.assertEqual((w.check("chuyện phiếm"), w.rows()), ({}, [("-5", 0)]))
        self.assertIn("reply", w.check("@Sen còn sữa không", mentioned=True))
        self.assertEqual([w.check(mentioned=True), w.check("Sen ơi")], [{}, {}])
        self.assertEqual((w.rows(), w.why(), w.inbox), ([("-5", 3)], "nhom_chua_bat", []))
        w = World(speak_when="auto")
        self.assertEqual((w.check(), w.rows()), ({}, [("-5", 0)]))
        self.assertEqual(World().check(mentioned=True, channel="zalo_personal"), {})  # L3-6

    def test_not_called(self):
        w = World(scope="all")
        self.assertEqual((w.check(), w.why(), w.rows(), w.inbox), ({}, "khong_goi_ten", [], []))
        self.assertIsNone(w.check("Sen ơi giá sao"))  # H19

    def test_h14_label(self):
        w = World()
        w.tag = True
        self.assertEqual((w.check(private=True, chat="1"), w.why(chat_type="private"), w.inbox), ({}, "tag_bo_qua", []))
        w.exc = {"muc_quyen": "suggest"}
        self.assertIsNone(w.check(private=True, chat="1"))

    def test_h13b_off_hours(self):
        w = World(scope="all")
        w.duty = False
        self.assertEqual((w.check("mai mấy giờ mở", "1", True), w.why(mentioned=True)), ({}, "ngoai_gio_truc"))
        self.assertEqual(w.inbox, [("khách", "a", "mai mấy giờ mở")])
        w.check()
        self.assertEqual(len(w.inbox), 1)
        seen = []
        w.gate.parts.on_duty = lambda b, now: seen.append(now) or True
        w.gate.why_silent(w.bot, {"chat_type": "private"}, now=123)
        self.assertEqual(seen, [123])

    def test_h18_someone_joined(self):
        self.assertIsNone(World(scope="all").check(member_join=True))
        w = World()
        self.assertEqual((w.check(member_join=True), w.rows()), ({}, [("-5", 0)]))

    def test_h20_staff_reply_goes_first(self):
        w = World(scope="chon", staff={"account_id": "a", "chat_id": "9"})
        w.off = True
        self.assertEqual((w.check("trả lời nội bộ", private=True), w.rows(), w.inbox), ({}, [], []))
        w = World(staff={"account_id": "a", "chat_id": "9"})
        w.gate.parts.staff_reply = lambda *a: 1 / 0
        self.assertIsNone(w.check("trả lời nội bộ", private=True))
        self.assertIsNone(World().check("trả lời nội bộ", private=True))

    def test_h22_pictures(self):
        w = World(scope="all")
        w.check("ảnh nè")  # N-9: the picture may be inside the words, so every message is told
        w.check("ảnh", mentioned=True)
        w.check("ảnh", private=True, chat="1")
        w.check("vào", member_join=True)
        self.assertEqual(w.pictures, ["ảnh nè"])
        w.gate.parts.saw_picture = lambda *a: 1 / 0
        self.assertEqual(w.check("a"), {})

    def test_l3_7_l3_8_and_speed(self):
        w = World()
        self.assertEqual(w.gate.check("xoá", "a", {"chat_type": "private"}), {})
        meta = {"chat_id": "1"}
        start = time.perf_counter()
        for _ in range(500):
            self.assertIsNone(w.gate.check("b", "hỏi", {"chat_type": "private", **meta}))
        self.assertLess((time.perf_counter() - start) / 500, 0.002)


class Waiting(unittest.TestCase):
    def test_h23_h24_events(self):
        w = World()
        for kind in ("vao_nhom", "thay_nhom"):
            run(w.gate.event("b", kind, {"chat_id": "-5", "chat_title": kind + "n" * 90}))
        row = w.waiting.rows("b")[0]
        self.assertEqual((row["lan"], row["ten"][:4], len(row["ten"]), row["loai"], row["cau"]), (0, "thay", 80, "group", ""))
        run(w.gate.event("b", "lạ", {"chat_id": "-6"}))
        run(w.gate.event("b", "staff_sent", {"chat_id": "1"}))
        self.assertEqual((w.rows(), w.staff), ([("-5", 0)], [{"chat_id": "1"}]))
        w = World(scope="all")
        run(w.gate.event("b", "vao_nhom", {"chat_id": "-5"}))
        self.assertEqual(w.rows(), [])

    def test_h25_order_and_room(self):
        q = WaitingList(lambda: 1)
        for i in range(ROOM):
            q.called("b", f"-{i + 1}", "group", "n", "c")
        q.seen("b", "-1", "tên mới")
        self.assertEqual((q.rows("b")[0]["chat_id"], q.rows("b")[-1]["ten"]), (f"-{ROOM}", "tên mới"))
        q.seen("b", "-900", "mới")
        ids = [r["chat_id"] for r in q.rows("b")]
        self.assertEqual((len(ids), "-900" in ids, "-1" in ids, "-2" in ids), (ROOM, True, False, True))
        q.seen("b", "-901", "mới")
        ids = [r["chat_id"] for r in q.rows("b")]
        self.assertEqual(("-901" in ids, "-900" in ids, "-2" in ids), (True, False, True))
        self.assertGreaterEqual(ROOM, 20)

    def test_h26_dismiss_and_come_back(self):
        q = WaitingList(lambda: 1)
        for c in ("-1", "-2", "-3", "-4"):
            q.called("b", c, "group", "n", "c")
        q.remove("b", "-1001")
        q.remove("b", ["-2", "-3"])
        self.assertEqual([r["chat_id"] for r in q.rows("b")], ["-4"])
        q.called("b", "-2", "group", "n", "c")
        self.assertEqual(q.rows("b")[0]["lan"], 1)
        q.remove("b")
        self.assertEqual(q.rows("b"), [])

    def test_h26_left_and_invited_again(self):
        w = World()
        self.assertIn("reply", w.check(mentioned=True))
        run(w.gate.event("b", "roi_nhom", {"chat_id": "-1005"}))
        self.assertEqual(w.rows(), [])
        self.assertIn("reply", w.check(mentioned=True))
        w.waiting.moved("b", "-5", "-1009")
        self.assertEqual((w.rows(), w.waiting.tell_once("b", "-9")), ([("-1009", 1)], False))

    def test_h27_told_groups_do_not_grow(self):
        q = WaitingList(lambda: 1)
        self.assertTrue(all(q.tell_once("b", f"-{i}") for i in range(1, TOLD_ROOM + 50)))
        self.assertEqual(len(q._told["b"]), TOLD_ROOM)
        self.assertFalse(q.tell_once("b", f"-{TOLD_ROOM}"))


class Commands(unittest.TestCase):
    def do(self, w, cmd, arg="", private=True, channel="telegram", account=None, **meta):
        meta = {"chat_type": "private" if private else "group", "account_id": "a2", "_kenh": channel, **meta}
        return run(w.gate.command("b", cmd, arg, "7" if private else "-5", meta, account))["reply"]

    def test_h28_h29_help(self):
        w = World()
        self.assertEqual([c["command"] for c in w.gate.menu()], ["help", "nhanvien", "id"])
        self.assertTrue(self.do(w, "/START@SenBot") == self.do(w, "Help"))
        self.assertIn("Sen", self.do(w, "help"))
        w.bot["name"] = ""
        self.assertEqual(self.do(w, "help"), told("hello", name=told("no_name")))

    def test_h30_h33_person(self):
        w = World()
        for cmd in ("nhanvien", "nhan_vien", "HUMAN"):
            told = self.do(w, cmd, "gấp ạ")
        self.assertEqual(w.bells, [("7", "gấp ạ")] * 3)
        self.assertEqual(w.inbox[-2:], [("khách", "a2", "/human gấp ạ"), ("bot", "a2", told)])
        w.bell = False
        self.assertNotEqual(self.do(w, "human"), told)

    def test_h31_id(self):
        w = World()
        self.assertEqual(self.do(w, "id"), told("chat_id", chat="7"))
        deaf = self.do(w, "id", private=False, account={"doc_moi_tin_nhom": False, "da_hoi_telegram": False})
        self.assertEqual(deaf, "\n\n".join([told("chat_id", chat="-5"), told("group_closed"), told("no_identity")]))
        w.bot[P.FIELD["groups"]] = ["-1005"]
        hidden = self.do(w, "id", private=False, account={"doc_moi_tin_nhom": False, "da_hoi_telegram": True})
        self.assertEqual(hidden, "\n\n".join([told("chat_id", chat="-5"), told("group_open"), told("privacy_on"), told("privacy_fix")]))
        fine = self.do(w, "id", private=False, account={"doc_moi_tin_nhom": True, "da_hoi_telegram": True})
        self.assertEqual(fine, told("chat_id", chat="-5") + "\n\n" + told("group_open"))
        zalo = self.do(w, "id", private=False, channel="zalo_personal", account={"doc_moi_tin_nhom": False})
        self.assertEqual(zalo, fine)

    def test_h32_other_commands(self):
        w = World()
        self.assertEqual(len({self.do(w, c) for c in ("model", "stop", "agent", "")}), 1)

    def test_l3_9_l3_10_quiet_but_an_object(self):
        for name, value in (("mode", "human"), ("off", True)):
            w = World()
            setattr(w, name, value)
            self.assertEqual([self.do(w, c) for c in ("help", "nhanvien", "model", "id")], [""] * 4)
            self.assertEqual((len(w.bells), [r[0] for r in w.inbox]), (1, ["khách"] * 4))
            self.assertIn("-5", self.do(w, "id", private=False))
        self.assertEqual(run(w.gate.command("xoá", "help", "", "7", {})), {"reply": ""})


class Wiring(unittest.TestCase):
    """loi-noi.md, the N codes."""

    def test_n1_field_names(self):
        self.assertEqual(P.FIELD, {"id": "id", "name": "name", "icon": "icon", "agent": "agent", "enabled": "enabled", "level": "muc_quyen",
                                   "source": "nguon_tra_loi", "channel": "channel", "accounts": "accounts", "scope": "audience", "people": "people",
                                   "groups": "groups", "speak_when": "reply_when", "staff": "staff_contact"})
        self.assertEqual(P.SPEAK_VALUES, ("mention", "always", "auto"))
        for staff, has in (({}, False), (None, False), ({"account_id": "a", "chat_id": ""}, False), ({"account_id": "a", "chat_id": "9"}, True)):
            self.assertEqual(P.has_staff({"staff_contact": staff}), has, staff)

    def test_n2_channel_names(self):
        self.assertEqual((P.TELEGRAM, P.ZALO_PERSONAL, P.ZALO_BOT), ("telegram", "zalo_personal", "zalo"))

    def test_n3_no_chat_type_is_private(self):
        for value, private in ((None, True), ("", True), ("private", True), ("group", False), ("supergroup", False), ("lạ", False)):
            self.assertEqual((P.is_private({"chat_type": value}), P.place_of({"id": "b"}, {"chat_type": value}).private), (private, private), value)
        self.assertTrue(P.is_private({}))

    def test_n4_exception_of_one_account_one_private_chat(self):
        w = World(scope="chon")
        w.tag = True
        w.gate.parts.exception_for = lambda b, p: {"muc_quyen": "auto"} if (p.account, p.chat, p.meta["user_id"]) == ("a", "7", "u") else None
        self.assertIsNone(w.check(private=True, chat="7"))
        self.assertEqual(w.check(private=True, chat="7", account_id="a2"), {})
        self.assertEqual(w.check(private=True, chat="8"), {})
        w.gate.parts.exception_for = lambda b, p: self.fail("asked for a group")
        w.check(mentioned=True)

    def test_n5_place_carries_a_copy(self):
        meta = {"chat_id": "7", "user_id": "u", "received_at": 5, "seq_cuoi": 3, "ad": {"tags": [1]}, "_on_compose": print, "deep": [{"f": print, "x": 1}]}
        place = P.place_of({"id": "b"}, meta)
        self.assertEqual(place.meta, {"chat_id": "7", "user_id": "u", "received_at": 5, "seq_cuoi": 3, "ad": {"tags": [1]}, "deep": [{"x": 1}]})
        place.meta["ad"]["tags"].append(2)
        meta["ad"]["tags"].append(3)
        self.assertEqual(place.meta["ad"], {"tags": [1]})

    def test_n6_a_reaction_with_the_name_is_no_call(self):
        w = World(scope="all")
        self.assertIsNone(w.check("Sen ơi"))
        self.assertEqual(w.check("Sen ơi", react_to="m1"), {})

    def test_n9_told_messages_do_not_grow(self):
        w = World(scope="all")
        for i in range(REPORTED_ROOM + 9):
            w.check("a", message_id=str(i))
        self.assertEqual((len(w.pictures), len(w.gate._reported)), (REPORTED_ROOM + 9, REPORTED_ROOM))
        w.gate.forget("b")
        self.assertEqual(w.gate._reported, {})


class Profile(unittest.TestCase):
    """mot-luot-bot.md H2 and the account rule."""

    def test_h2_choices(self):
        bot = {"id": "b", "agent": {"brain": "B", "slug": "own"}, P.FIELD["level"]: "read_docs"}
        kept = copy.deepcopy(bot)
        meta, pick = {"chat_type": "group"}, {"agent": {"slug": "khac", "bot_id": "b"}, "speak_when": {"value": "auto", "bot_id": "b"}}
        exc = {"muc_quyen": "full", "ten": "Bác"}
        once = P.for_chat(bot, meta, pick, exc)
        self.assertEqual((once[P.FIELD["agent"]], P.speak_when(once), P.level_of(once), once["_raised"]["level"], once["_colleague"]), ({"brain": "B", "slug": "khac"}, "auto", "full", "full", {"brain": "B", "slug": "khac"}))
        self.assertEqual(P.for_chat(once, meta, pick, exc), once)
        self.assertEqual(bot, kept)
        for choice, exists in (({"slug": "khac", "bot_id": "z"}, None), ({"slug": "../x", "bot_id": "b"}, None), ({"slug": "own", "bot_id": "b"}, None),
                               ({"slug": "khac", "bot_id": "b"}, lambda s: False), ("rác", None)):
            self.assertEqual(P.for_chat(bot, meta, {"agent": choice}, None, exists)["agent"], kept["agent"], choice)
        asked = []
        P.for_chat(bot, meta, pick, None, asked.append)
        self.assertEqual(asked, [{"brain": "B", "slug": "khac"}])
        self.assertEqual(P.speak_when(P.for_chat(bot, {"chat_type": "private"}, pick)), "mention")
        self.assertEqual(P.speak_when(P.for_chat(bot, meta, {"speak_when": {"value": "lạ", "bot_id": "b"}})), "mention")

    def test_place(self):
        bot = {"id": "b", P.FIELD["channel"]: "zalo", "accounts": [{"account_id": "a1", "channel": "messenger"}, {"account_id": "a2", "channel": "zalo_oa"}]}
        key = lambda b, **m: P.place_of(b, {"chat_id": 7, **m}).key
        self.assertEqual(key(bot), ("messenger", "a1", "7"))
        self.assertEqual(key(bot, account_id="a2"), ("zalo_oa", "a2", "7"))
        self.assertEqual(key(bot, account_id="a2", _kenh="api"), ("api", "a2", "7"))
        self.assertEqual(key({**bot, "accounts": []}), ("zalo", "b", "7"))
        self.assertEqual(key({**bot, "accounts": ["z9"]}), ("zalo", "z9", "7"))
        self.assertEqual(key({**bot, "accounts": [{"id": "z8", "channel": "messenger"}]}), ("messenger", "z8", "7"))
        self.assertEqual(key({"id": "b"}), ("telegram", "b", "7"))

    def test_levels(self):
        self.assertEqual([P.is_above(a, b) for a, b in (("read_docs", "read_docs"), ("auto", "read_docs"), ("lạ", "full"), ("suggest", "lạ"))], [False, True, True, True])


if __name__ == "__main__":
    unittest.main()
