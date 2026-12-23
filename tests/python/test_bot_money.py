"""Price check. Codes are those of kiem-gia.md."""
import asyncio
import threading
import time
import unittest

from _bot_room import told, vi
import bot_money as M

ON = {"price_check": True}
DOC = "Đèn bàn Lụa: 320.000đ. Đèn ngủ Sao: 185k. Ship nội thành 25k."


def held(reply, *sources, chat=(), figures=None):
    return M.unseen_prices(ON, reply, list(sources) or [DOC], chat, figures, env={})


def amounts(text):
    return [sorted(t.values) for t in M._in_reply(text)]


class Reading(unittest.TestCase):
    def test_h1_every_way_to_write_money(self):
        for text, value in {
            "320.000đ": 320000, "320,000 ₫": 320000, "320000 đồng": 320000, "320000 dong": 320000, "320.000 VND": 320000,
            "320k": 320000, "320K ạ": 320000, "320 nghìn": 320000, "320 NGHIN": 320000, "320 ngàn": 320000, "320 ngan": 320000,
            "2 triệu": 2000000, "2 trieu": 2000000, "2tr": 2000000, "2 củ": 2000000, "2 cu thoi": 2000000, "3tr8": 3800000,
            "3tr85": 3850000, "1tr25 ạ": 1250000, "2,4 triệu": 2400000, "2.4tr": 2400000, "1k5": 1500, "₫220.000": 220000,
            "3 triệu rưỡi": 3500000, "3tr800k": 3800000, "2 trăm nghìn": 200000, "5 chục k": 50000, "1.250.000đ/bộ": 1250000,
            "**220k**": 220000, "220000vnđ": 220000, "1 250 000đ": 1250000, "1.250.000,00đ": 1250000,
        }.items():
            with self.subTest(text):
                self.assertIn([value], amounts(text))
        self.assertEqual(amounts("3 triệu 2 cái"), [[3000000, 3200000]])
        self.assertIn(3800000, amounts("3 triệu 800 nghìn")[0])

    def test_h2_bare_number_only_after_a_price_word(self):
        self.assertEqual(amounts("Phí ship 30.000"), [[30000]])
        self.assertEqual(amounts("giá 30000 ạ"), [[30000]])
        for text in ("còn 1.500 cái", "tổng 2.500 chữ", "năm 2026", "shop có 30.000 khách", "giá 2026 cái"):
            with self.subTest(text):
                self.assertEqual(amounts(text), [])

    def test_h3_l3_5_not_money(self):
        for text in ("Chị gọi 0912 345 678 nhé, size 42 còn 3 đôi", "nặng 2kg thôi ạ", "mã đơn 123456", "mã 123456đ", "0912345678đ",
                     "0912 345 678 đ", "0912.345.678d", "+84912345678d", "84912345678d", "20/10/2026 lúc 9h30", "999đ", "ảnh 3D", "SP220k",
                     "tivi 4k", "vàng 18k", "2 củ khoai", "5 củ sạc", "10k follow", "3 nghìn người", "220"):
            with self.subTest(text):
                self.assertEqual(amounts(text), [])
        self.assertEqual(amounts("1.000đ"), [[1000]])

    def test_h4_l3_8_foreign_money(self):
        for text in ("Giá khoảng 20$", "$20.000", "USD 20000đ", "20k USD", "300 nghìn yên", "2 triệu won", "20.000 USD", "€1.500"):
            with self.subTest(text):
                self.assertEqual(amounts(text), [])
        self.assertEqual(held("Dạ 320k ạ", "giá $320 thôi"), ["320k"])


class Seen(unittest.TestCase):
    def test_examples_and_h6_h7_h10(self):
        for reply, want in {
            "Dạ đèn Lụa 320k ạ": [],
            "Hai cái đèn Sao là 370k, thêm ship 25k nữa là 395.000đ": [],
            "Đèn Lụa đang giảm còn 290k": ["290k"],
            "Giá khoảng 20$": [], "Phí ship 30.000": ["30.000"],
            "Đèn Lụa 320k, hai đèn Sao 370k, ship 25k, tổng 715k": [],
            "Đèn Lụa 320k, hai đèn Sao 370k, ship 25k, tổng 750k": ["750k"],
            "Đèn Lụa 320k, tặng kèm chụp đèn 90k, tổng 410k": ["90k", "410k"],
            "Một đèn Lụa với một đèn Sao là 505k": [], "Cả hai món kèm ship là 530k": [],
            "Đèn Lụa 320k ship 25k là 345k": [],
        }.items():
            with self.subTest(reply):
                self.assertEqual(held(reply), want)

    def test_h6_customer_and_history_are_sources(self):
        self.assertEqual(held("Dạ 300k thì shop chưa bán được ạ", chat=["bớt còn 300k được không"]), [])
        self.assertEqual(held("Dạ 300k thì chưa được", chat=["300 được không"]), [])

    def test_h8_h9_table_in_thousands_and_two_spellings(self):
        table = "| Món | Giá (nghìn đồng) |\n| Áo | 220 |\n| Kẹo | 5 |"
        self.assertEqual(held("Áo 220k ạ", table), [])
        self.assertEqual(held("Kẹo 5k ạ", table), [])
        self.assertEqual(held("Tủ 3,8 triệu", "Đơn vị: triệu đồng\nTủ\t3,8"), [])
        self.assertEqual(held("220.000đ", "220k"), [])
        self.assertEqual(held("42k ạ", "size 42, nặng 42 kg"), ["42k"])

    def test_l3_1_totals_up_to_ten_lines(self):
        prices = [111, 127, 139, 151, 163, 177, 189, 201, 213, 227]
        doc = "\n".join(f"Món {chr(65 + i)}: {p}.000đ" for i, p in enumerate(prices)) + "\nship 19k"
        for size in range(2, 11):
            lines = [f"- 2 món {chr(65 + i)}, giá {p}k" for i, p in enumerate(prices[:size])]
            good = 2 * sum(prices[:size]) + 19
            with self.subTest(size):
                self.assertEqual(held("\n".join(lines) + f"\nShip 19k\nTổng {good}.000đ", doc), [])
                self.assertEqual(held("\n".join(lines) + f"\nTổng {good}.000đ đã gồm ship", doc), [])
                self.assertEqual(held("\n".join(lines) + f"\nTổng {good}.500đ", doc), [f"{good}.500đ"])
        self.assertEqual(held("Lụa 320k x 3, Sao 185k, tạm tính 1.145.000đ, ship 25k, tổng 1.170.000đ"), [])

    def test_l3_2_l3_3_only_strange_numbers_once_in_order(self):
        self.assertEqual(held("Lụa 320k, chụp 90k, bóng 71k, chụp 90k"), ["90k", "71k"])

    def test_l3_4_twenty_of_one_thing(self):
        for n in range(2, 21):
            self.assertEqual(held(f"Tổng {185 * n}k"), [], n)
        self.assertEqual(held("30 đèn Sao là 5.550.000đ"), [])

    def test_discount_the_reply_shows(self):
        self.assertEqual(held("Lụa 320k, đã cọc 25k, còn 295k"), [])
        self.assertEqual(held("Giảm 10% còn 288k, giá cũ 320k", DOC + " Khách quen giảm 10%"), [])
        self.assertEqual(held("Giảm 10% còn 288k, giá cũ 320k"), ["288k"])

    def test_h5_l3_6_nothing_read_when_not_needed(self):
        def boom():
            raise AssertionError("read a source")
        for bot, reply in ((ON, "Dạ shop mở 9h ạ"), (ON, ""), ({}, "giá 999k"), ({"price_check": 1}, "giá 999k")):
            self.assertEqual(M.unseen_prices(bot, reply, boom, env={}), [])

    def test_h15_switches(self):
        self.assertFalse(M.enabled({}, {}))
        self.assertTrue(M.enabled(ON, {}))
        self.assertTrue(M.enabled(ON, {"NAOTA_PRICE_CHECK": "1"}))
        for off in ("0", "false", "off", "OFF"):
            self.assertFalse(M.enabled(ON, {"NAOTA_PRICE_CHECK": off}))

    def test_long_sources_fast_and_never_cut_silently(self):
        filler = "\n".join(f"Hàng số lô {i}, giá {1000 * i + 137}đ, " + "mô tả " * 8 for i in range(7, 3007))
        doc = (filler + " " * 200_000)[:199_980] + " áo 777.777đ"
        start = time.perf_counter()
        self.assertEqual(held("Áo 777.777đ, quần 1.234.501.003đ", doc), ["1.234.501.003đ"])
        self.assertLess(time.perf_counter() - start, 1.0)
        self.assertEqual(held("quần 1.234.501.003đ", "x " * 600_000 + "1.234.501.003đ"), [])


class Tools(unittest.TestCase):
    def test_h11_h13_numbers_belong_to_one_turn(self):
        box = M.ToolFigures()
        box.note(("b", "1"), "giá 540000")
        since = box.mark()
        box.note(("b", "1"), {"gia_ban": 1250000})
        box.note(("b", "2"), "giá 777k")
        box.note(None, "giá 888k")
        mine = box.take(("b", "1"), since)
        self.assertEqual(held("1tr25 ạ", figures=mine), [])
        self.assertEqual(held("540k", figures=mine), ["540k"])
        self.assertEqual(held("777k và 888k", figures=mine), ["777k", "888k"])
        self.assertEqual(box.take(("b", "1"), since), [])
        self.assertEqual(len(box.take(("b", "2"), since)), 1)

    def test_h12_any_shape_never_raises(self):
        class Block:
            def __init__(self):
                self.text = 'Giá\n220.000đ'

        class Bad:
            def __str__(self):
                raise RuntimeError
            __slots__ = ()
        box = M.ToolFigures()
        for item in ([Block()], '{"a": [{"gia": "330k"}]}', ("x", 440000), b"550k", "Gi\\n660k", Bad(), None):
            box.note(("b", "1"), item)
        got = box.take(("b", "1"), 0)
        self.assertEqual(held("220k 330k 440k 550k 660k", figures=got), [])

    def test_two_hundred_calls_kept_and_threads(self):
        box = M.ToolFigures()
        jobs = [threading.Thread(target=lambda n=n: [box.note(("b", str(n)), f"{n * 50 + i + 1000}k") for i in range(50)]) for n in range(4)]
        [j.start() for j in jobs]
        [j.join() for j in jobs]
        self.assertEqual([len(box.take(("b", str(n)), 0)) for n in range(4)], [50] * 4)
        for _ in range(1000):
            box.note(("b", "1"), "1k")
        self.assertEqual(len(box.take(("b", "1"), 0)), M.CALLS_KEPT)

    def test_h11_interleaved_turns(self):
        box = M.ToolFigures()

        async def turn(chat, price):
            since = box.mark()
            await asyncio.sleep(0)
            box.note(("b", chat), f"{price}k")
            await asyncio.sleep(0)
            return held("211k 322k", figures=box.take(("b", chat), since))

        async def both():
            return await asyncio.gather(turn("1", 211), turn("2", 322))
        self.assertEqual(asyncio.run(both()), [["322k"], ["211k"]])


class Alert(unittest.TestCase):
    def test_h14(self):
        self.assertEqual(M.alert("V" * 80, ["1k", "2k", "3k", "4k", "5k"], vi),
                         told("price_held", amounts="1k, 2k, 3k (+2)", who=told("price_who", name="V" * 60)))
        self.assertEqual(M.alert("", ["9k"], vi), told("price_held", amounts="9k", who=""))


if __name__ == "__main__":
    unittest.main()
