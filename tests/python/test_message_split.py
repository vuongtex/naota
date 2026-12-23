"""Run: python tests/run.py message_split"""
from _paths import SERVER  # noqa: F401  (puts server/ on the import path)
import re
import unittest

from message_split import (MARK, MAX_BUBBLES, Route, as_block, cut_long, replace_marks, traits,
                           wire_len)

SPLITTING = ("zalo_personal", "zalo_oa", "messenger", "telegram")
THREE = f"Dạ còn ạ\n{MARK}\nSize M 210k\n{MARK}\nChị lấy màu nào?"
BLOCK = "Dạ còn ạ\n\nSize M 210k\n\nChị lấy màu nào?"


def send(text, channel="zalo_oa", thread="u1", allowed=True):
    return [b.text for b in Route(channel, thread, allowed).bubbles(text)]


class SplitTest(unittest.TestCase):
    def test_H1_only_the_mark_splits(self):
        self.assertEqual(send("Ý một\n\nÝ hai"), ["Ý một\n\nÝ hai"])
        self.assertEqual(len(send(THREE)), 3)

    def test_H2_sloppy_marks(self):
        for mark in ("[tach_tin]", " [ tach_tin ] ", "[Tach_Tin]", "[ TACH _ TIN ]", "[TÁCH_TIN]",
                     "[TA\u0301CH_TIN]", "[TACH TIN]", r"\[TACH\_TIN\]", " **[TACH_TIN]** ",
                     "\n`[TACH_TIN]`\n"):
            with self.subTest(mark):
                self.assertEqual(send(f"a{mark}b"), ["a", "b"])
                self.assertEqual(as_block(f"a{mark}b"), "a\n\nb")

    def test_H2_bold_next_to_mark_survives(self):
        self.assertEqual(send(f"**a**{MARK}**b**"), ["**a**", "**b**"])

    def test_H3_no_blank_bubble(self):
        self.assertEqual(send(f"{MARK}a{MARK}{MARK} \n {MARK}\u200b{MARK}b{MARK}"), ["a", "b"])

    def test_H3_too_many_parts_are_joined(self):
        for n in range(1, 40):
            words = [f"phần{i} " + "x" * (i * 7 % 50) for i in range(n)]
            words = [w.strip() for w in words]
            got = send(MARK.join(words))
            self.assertEqual(len(got), min(n, MAX_BUBBLES))
            self.assertEqual("\n\n".join(got), "\n\n".join(words))

    def test_H3_joins_short_neighbours(self):
        long = "dài " * 50 + "hết"
        self.assertEqual(send(MARK.join(["a", "b", long, "c", long])),
                         ["a\n\nb", long, "c", long])

    def test_H4_each_channel_and_its_pauses(self):
        for channel in SPLITTING:
            got = Route(channel, "u1", True).bubbles(THREE)
            self.assertEqual([b.text for b in got], BLOCK.split("\n\n"))
            self.assertEqual(got[0].pause, 0)
        text = MARK.join(["ngắn", "vừa " * 9, "c"])
        short, middle = [b.pause for b in Route("telegram", "1", True).bubbles(text)][1:]
        self.assertEqual((short, middle), (1.2, 1.2))  # one steady pause, as in 1.177.0
        self.assertEqual(Route("telegram", "1", True).bubbles("x" * 999 + MARK + "b")[1].pause, 1.2)

    def test_H5_one_block_elsewhere(self):
        self.assertEqual(as_block(THREE), BLOCK)
        self.assertEqual(send(THREE, "whatsapp"), [BLOCK])

    def test_H6_comments_never_split(self):
        for thread in ("cmt:123_4", "igc:99"):
            for channel in SPLITTING:
                self.assertEqual(send(THREE, channel, thread), [BLOCK])

    def test_H7_unmarked_text_is_untouched(self):
        for text in ("  a \n\n\n b\t\n", "[TACH] [x] giá 5.000", "👍", "[TACH_TIN_2]"):
            self.assertEqual(as_block(text), text)
            for channel in (*SPLITTING, "web"):
                self.assertEqual(send(text, channel), [text])

    def test_H8_only_marks(self):
        for text in (MARK, f" {MARK}\n{MARK} ", ""):
            self.assertEqual(as_block(text), "")
            for channel in ("zalo_oa", "web"):
                self.assertEqual(send(text, channel), [])

    def test_H9_note(self):
        note = Route("messenger", "u1", True).ai_note()
        self.assertLessEqual(len(note), 420)
        self.assertIn("[TACH_TIN]", note)
        self.assertEqual(re.findall(r"tối đa (\d+) tin", note), [str(MAX_BUBBLES)])
        self.assertNotIn("\u2014", note)

    def test_H10_note_matches_sending(self):
        for channel in (*SPLITTING, "whatsapp", "", None):
            for thread in ("u1", "", None, 42, "cmt:1", "igc:1"):
                for allowed in (True, False):
                    with self.subTest(channel=channel, thread=thread, allowed=allowed):
                        many = len(send(THREE, channel, thread, allowed)) > 1
                        self.assertEqual(bool(Route(channel, thread, allowed).ai_note()), many)
                        expected = channel in SPLITTING and allowed and ":" not in str(thread)
                        self.assertEqual(many, expected)

    def test_H11_traits(self):
        self.assertEqual([traits(c).markup for c in SPLITTING],
                         ["zalo", "plain", "plain", "telegram"])
        self.assertEqual(traits("zalo_personal").styles, ("bold", "italic", "color"))
        self.assertEqual(traits("zalo_oa").styles, ())
        self.assertTrue(all(traits(c).splits for c in SPLITTING))

    def test_H12_full_message_still_fits_after_the_channel_adds_its_own(self):
        def body(limit, line):
            return (line * limit)[:limit]
        tele = body(traits("telegram").safe_len, "**" + "chữ " * 8 + "**mm\n")  # 39 per line
        tele = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", tele)
        tele = '<a href="tg://user?id=1234567890">' + "n" * 129 + "</a> " + tele
        self.assertLessEqual(wire_len(tele), 4096)
        for channel, name, limit in (("zalo_oa", 40, 2000), ("messenger", 52, 2000),
                                     ("zalo_personal", 42, 1800)):
            text = "n" * name + body(traits(channel).safe_len, "x" * 38 + "👍\n")
            self.assertLessEqual(wire_len(text), limit, channel)

    def test_H13_unknown_channel(self):
        got = traits("kênh lạ")
        self.assertEqual((got.splits, got.markup), (False, "plain"))
        self.assertEqual(got.safe_len, min(traits(c).safe_len for c in SPLITTING))

    def test_H14_four_parts_are_four_bubbles(self):
        four = ["Dạ còn ạ", "Size M 210k", "Ship 20k", "Chị lấy màu nào?"]
        self.assertEqual(send(MARK.join(four)), four)
        five = send(MARK.join([*four, "Em cảm ơn"]))
        self.assertEqual(len(five), 4)
        self.assertEqual("\n\n".join(five), "\n\n".join([*four, "Em cảm ơn"]))
        self.assertIn("tối đa 4 tin", Route("zalo_oa", "u1", True).ai_note())

    def test_H15_messenger_1900_in_one_message(self):
        safe = traits("messenger").safe_len
        self.assertTrue(1900 <= safe < 2000)
        text = ("Dạ áo này còn đủ màu ạ. " * 80)[:1900]
        self.assertEqual(cut_long(text, safe), [text])
        self.assertEqual(len(cut_long(text + "ạ", safe)), 2 if safe == 1900 else 1)

    def test_N2_replace_marks(self):
        for text in ("  a \n\n b\t", "[TACH] \\1 giá", ""):
            self.assertEqual(replace_marks(text, "|"), text)
        for mark in ("[TACH_TIN]", "[ tach_tin ]", "[TÁCH TIN]", r"\[TACH\_TIN\]", "**[TACH_TIN]**"):
            self.assertEqual(replace_marks(f" a \n{mark} b ", r"\1\n"), " a \n\\1\\n b ")
        self.assertEqual(replace_marks(f"a{MARK}{MARK}b", ""), "ab")

    def test_N1_cut_long(self):
        self.assertEqual(cut_long(" ngắn ", 10), [" ngắn "])
        self.assertEqual(cut_long("một hai\n\nba bốn năm", 14), ["một hai", "ba bốn năm"])
        self.assertEqual(cut_long("Dạ còn ạ. Size M nhé", 14), ["Dạ còn ạ.", "Size M nhé"])
        self.assertEqual(cut_long("👍" * 5, 4), ["👍👍", "👍👍", "👍"])
        self.assertEqual(cut_long("👍a", 1), ["👍", "a"])
        text = " ".join(f"từ{i}" + "\n" * (i % 9 == 0) + "." * (i % 5 == 0) for i in range(900))
        for limit in (30, 101, 1700):
            pieces = cut_long(text, limit)
            self.assertTrue(all(wire_len(p) <= limit for p in pieces))
            self.assertEqual(" ".join(pieces).split(), text.split())


if __name__ == "__main__":
    unittest.main()
