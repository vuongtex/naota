"""Bells for the owner. Codes: goi-nguoi-that.md."""
import asyncio
import unittest

from _bot_room import Clock, Gate, run, settle, told, vi
from bot_bells import Bells, gap_minutes, may_leave_to_owner
from bot_profile import FIELD, Place

BOT = {"id": "b1", "name": "Mây"}


class World:
    def __init__(self, **more):
        self.clock, self.rung, self.rows, self.up, self.gone = Clock(0), [], [], True, set()
        self.gate = Gate(self.clock)
        self.bells = Bells(**{**dict(
            notify=self.notify, find_conversation=lambda ch, acc, chat: f"c{chat}", recent=lambda i: self.rows,
            trouble=lambda e: "login" if "login" in e else "", exists=lambda b: b not in self.gone, pick=vi, clock=self.clock, sleep=self.gate.sleep), **more})

    async def notify(self, text, link):
        if self.up is None:
            raise RuntimeError
        if self.up:
            self.rung.append((text, link))
        return self.up


def place(chat="7", bot="b1", private=True, title=""):
    return Place("telegram", "a1", chat, private, title, "Vy", bot)


class Ring(unittest.TestCase):
    def test_h13_names_and_link(self):
        w = World()
        self.assertTrue(run(w.bells.ring(BOT, place(private=False, title="Hội mẹ"), "lý do")))
        self.assertEqual(w.rung, [(told("bell", bot="Mây", who="Vy" + told("broken_where", group="Hội mẹ"), reason="lý do"), "chatbot-chat:c7")])

    def test_h13_no_conversation_or_lookup_error_still_rings(self):
        def boom(*a):
            raise RuntimeError
        for find in (lambda *a: None, boom):
            w = World(find_conversation=find)
            self.assertTrue(run(w.bells.ring(BOT, place(), "x")))
            self.assertEqual(w.rung[0][1], "")

    def test_h13_h14_failure_is_reported_not_raised(self):
        w = World()
        for w.up in (None, False):
            self.assertFalse(run(w.bells.customer_asks(BOT, place(), "gấp")))
        w.up = True
        self.assertTrue(run(w.bells.customer_asks(BOT, place(), "gấp")))
        self.assertIn(told("person_reason") + " gấp", w.rung[0][0])

    def test_deleted_bot_never_rings(self):
        w = World()
        w.gone.add("b1")
        self.assertFalse(run(w.bells.ring(BOT, place(), "x")))
        self.assertFalse(run(w.bells.hard_question(BOT, place(), "x")))
        self.assertEqual(w.rung, [])

    def test_h5_l3_6_words(self):
        b = World().bells
        self.assertEqual(b.need_reason("lời", "hỏi"), "lời")
        self.assertEqual(b.need_reason("", "x" * 300), told("need_default", latest="x" * 200))
        self.assertEqual(b.stuck_reason(2, "x" * 300), told("stuck", count=2, latest="x" * 200))


class Broken(unittest.TestCase):
    def test_h15_one_bell_until_healthy_each_bot_alone(self):
        w = World()

        async def go():
            for i in range(40):
                await w.bells.failed(BOT, place(str(i)), "hết hạn mức " + "x" * 400)
            self.assertEqual(len(w.rung), 1)
            await w.bells.failed({"id": "b2"}, place(bot="b2"), "please login", reached=True)
            w.bells.healthy("b1")
            await w.bells.failed(BOT, place(), "lại hỏng")
        run(go())
        self.assertEqual(len(w.rung), 3)
        self.assertEqual(w.rung[0][0], told("broken", bot="Mây", who="Vy", where="", error=("hết hạn mức " + "x" * 400)[:300], nothing=told("broken_nothing"), fix=""))
        self.assertNotIn("x" * 300, w.rung[0][0])
        self.assertEqual(w.rung[1][0], told("broken", bot="Bot", who="Vy", where="", error="please login", nothing="", fix=told("broken_fix_login")))

    def test_the_bell_names_the_right_fix(self):
        import bot_trouble
        for error, kind in (("Not logged in · Please run /login", "login"), ("HTTP 429: rate limit reached", "quota"),
                            ("You have hit your usage limit", "quota"), ("Bạn đã hết lượt hôm nay", "quota"),
                            ("The model `gpt-x` does not exist or you do not have access", "model"), ("model_not_found", "model"),
                            ("Connection reset by peer", ""), ("AI trả về câu trống.", ""), (None, "")):
            self.assertEqual(bot_trouble.kind(error), kind, error)
        w = World(trouble=bot_trouble.kind)
        run(w.bells.failed(BOT, place(), "HTTP 429"))
        self.assertIn(told("broken_fix_quota"), w.rung[0][0])

    def test_h15_bell_failed_first_time(self):
        w = World()
        w.up = None
        self.assertFalse(run(w.bells.failed(BOT, place(), "x")))
        w.up = True
        self.assertTrue(run(w.bells.failed(BOT, place(), "x")))


class Hard(unittest.TestCase):
    def at(self, w, when):
        return w.gate.to(when * 60)

    def ask(self, w, words="câu", bot=BOT, **where):
        return w.bells.hard_question(bot, place(bot=bot["id"], **where), words, "ghi chú")

    def more(self, words):
        return told("hard_more", count=2, asked=words, note=told("hard_note", note="ghi chú"))

    def test_h9_h10_l3_2_gap(self):
        async def go(answered):
            w = World()
            self.assertTrue(await self.ask(w, "k" * 400))
            self.assertIn(told("hard_one", asked="k" * 300, note=told("hard_note", note="ghi chú")), w.rung[0][0])
            await self.at(w, 2)
            self.assertFalse(await self.ask(w, "hai"))
            await self.at(w, 5)
            self.assertFalse(await self.ask(w, "ba"))
            self.assertTrue(await self.ask(w, chat="8"))
            self.assertTrue(await self.ask(w, bot={"id": "b2"}))
            if answered:
                w.rows = [{"sender_type": "human", "ts": 7 * 60}]
            else:
                w.rows = [{"sender_type": "human", "ts": 4 * 60}, {"sender_type": "human", "ts": 7 * 60, "metadata": {"via": "tool"}}, {"sender_type": "ai", "ts": 480}]
            await self.at(w, 10)
            return w.rung[3:]
        self.assertEqual(run(go(True)), [])
        last = run(go(False))
        self.assertEqual(len(last), 1)
        self.assertIn(self.more("ba"), last[0][0])

    def test_h10_gap_values(self):
        for value, minutes in ((None, 10), ("", 10), (0, 0), ("0", 0), (240, 240), (999, 240), (-1, 10), ("x", 10)):
            self.assertEqual(gap_minutes({"bell_gap_min": value}), minutes, value)

        async def go():
            w = World()
            for _ in range(3):
                self.assertTrue(await self.ask(w, bot={**BOT, "bell_gap_min": 0}))
            await self.at(w, 60)
            return len(w.rung)
        self.assertEqual(run(go()), 3)

    def test_h11_unsure_rings(self):
        async def go():
            w = World(recent=lambda i: 1 / 0)
            await self.ask(w)
            await self.ask(w, "hai")
            await self.at(w, 10)
            return len(w.rung)
        self.assertEqual(run(go()), 2)

    def test_h12_lost_bell_loses_nothing(self):
        async def go():
            w = World()
            w.up = None
            self.assertFalse(await self.ask(w, "một"))
            w.up = True
            self.assertTrue(await self.ask(w, "hai"))
            self.assertIn(self.more("hai"), w.rung[0][0])
            w.up = False
            await self.ask(w, "ba")
            await self.at(w, 10)
            w.up = True
            await self.at(w, 20)
            self.assertIn(told("hard_one", asked="ba", note=told("hard_note", note="ghi chú")), w.rung[1][0])
        run(go())

    def test_two_at_the_same_moment_ring_once(self):
        async def go():
            w = World()
            slow = w.bells.parts.notify

            async def notify(text, link):
                await asyncio.sleep(0)
                return await slow(text, link)
            w.bells.parts.notify = notify
            self.assertEqual(sorted(await asyncio.gather(self.ask(w), self.ask(w))), [False, True])
            await self.at(w, 10)
            return len(w.rung)
        self.assertEqual(run(go()), 2)

    def test_l3_3_too_many_waiting_chats_ring_now(self):
        async def go():
            w = World()
            for i in range(2000):
                await self.ask(w, chat=str(i))
                await self.ask(w, chat=str(i))
            before = len(w.rung)
            for _ in range(2):
                self.assertTrue(await self.ask(w, chat="new"))
            self.assertEqual(len(w.rung), before + 2)
        run(go())

    def test_no_running_loop_between_calls(self):
        w = World()
        run(self.ask(w))
        w.clock.now = 60
        self.assertFalse(run(self.ask(w, "hai")))
        w.clock.now = 700
        self.assertTrue(run(self.ask(w, "ba")))
        self.assertIn(self.more("ba"), w.rung[1][0])

    def test_forget_cancels_the_timer(self):
        async def go():
            w = World()
            await self.ask(w)
            await self.ask(w)
            await settle()
            w.bells.forget("b1")
            await self.at(w, 10)
            self.assertEqual((len(w.rung), w.bells._held), (1, {}))
        run(go())

    def test_h7_l3_1_who_may_stay_silent(self):
        private, group = {"chat_type": "private"}, {"chat_type": "group"}
        auto = {FIELD["speak_when"]: "auto"}
        self.assertFalse(may_leave_to_owner(auto, private))  # off until the owner ticks it (1.183.0)
        self.assertFalse(may_leave_to_owner({}, private))
        self.assertTrue(may_leave_to_owner({"escalate_private": True}, private))
        self.assertFalse(may_leave_to_owner({**auto, "escalate_private": False}, private))
        self.assertFalse(may_leave_to_owner({**auto, "escalate_private": "la"}, private))
        self.assertFalse(may_leave_to_owner({**auto, "escalate_private": True}, group))


if __name__ == "__main__":
    unittest.main()
