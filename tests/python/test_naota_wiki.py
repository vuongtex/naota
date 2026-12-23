"""Run: python tests/python/test_naota_wiki.py. Names carry mo-ta.md codes: H-n, L2-n, S<section> for sections 2, 4, 5, 6, 7."""
from _paths import SERVER  # noqa: F401
import builtins
import importlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from unittest import mock

import naota_wiki as nw
import wiki_store as ws

HERE = str(SERVER)
CASES = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="naota-wiki-test-")

TIERS = ("---\ntype: wiki\n# not a section\n---\nGiá theo tầng là cách đặt ba mức giá.\n\n"
         "## Định nghĩa\nBa mức: thường, tốt, cao cấp. Xem [[Biên lợi nhuận]].\n\n"
         "## Khi nào dùng\nDùng khi khách khác nhau về túi tiền.\n\n### Quán nhỏ\nQuán nhỏ chỉ nên có hai tầng.\n\n"
         "## Sai lầm hay gặp\nĐặt tầng giữa quá sát tầng cao.\n")
TIERS_PATH = "wiki/ban-hang/Giá theo tầng.md"
TALK_PATH = "sources/2026-03 Phỏng vấn chị Hạnh.md"


def passage_ids(reply):
    return re.findall(r"^\[\d+\] id (\d+) \|", reply, re.M)


def names_on(reply, label):
    line = next(line for line in reply.split("\n") if line.startswith(label))
    return [name for name in re.sub(r" \(\+\d+ more\)$", "", line.split(": ", 1)[1]).split(", ")]


class Case(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.base = tempfile.mkdtemp(dir=TMP)
        self.brain = os.path.join(self.base, "Trà Lài")
        self.state = os.path.join(self.base, "state")
        os.makedirs(self.brain)
        self.addCleanup(shutil.rmtree, self.base, True)

    def put(self, rel, text="", brain=None):
        path = os.path.join(brain or self.brain, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return path

    def ask(self, brain=None, state=None, **params):
        reply = nw.run(brain or self.brain, params, state or self.state)
        self.assertIsInstance(reply, str)
        self.assertNotRegex(reply, "[\u2013\u2014]")  # S7: no en or em dash in any reply
        return reply

    def tra_lai(self):
        """The example brain of section 8."""
        self.put(TIERS_PATH, TIERS)
        self.put("wiki/Biên lợi nhuận.md", "Biên lợi nhuận gộp là 60%.\nXem [[Giá theo tầng]] và [[Chi phí ẩn]].\n")
        self.put("wiki/Thời vụ hoa lài.md", "Hoa lài rộ từ tháng 5.\n")
        self.put("wiki/index.md", "[[Thời vụ hoa lài]] [[Giá theo tầng]] mucluc\n")
        self.put(TALK_PATH, ("Chị Hạnh kể chuyện bỏ mối cho quán. " * 3 + "\n") * 900)
        self.put("sources/Giá theo tầng.md", "Ghi chép gốc.\n")


class WhichNotes(Case):
    def test_H1_H2_H3_L2_2_notes_that_count(self):
        self.put("wiki/a/b/c/Sâu.md", "tangsau")
        self.put("wiki/.an.md", "fileanh")
        self.put("wiki/.trash/x.md", "thumucan")
        for name in ("index.md", "log.md", "_nhap.md", "sub/Index.md"):
            self.put("wiki/" + name, "danduong")
        for name in ("index.md", "log.md", "_tho.md"):
            self.put("sources/" + name, "tailieugoc")
        self.put("daily/2026-01-01.md", "nhatky")
        self.put("memory/x.md", "kyuc")
        self.put("wiki/data.txt", "khongphaimd")
        self.assertIn("wiki/a/b/c/Sâu.md", self.ask(query="tangsau"))  # H1
        for word in ("fileanh", "thumucan", "danduong", "nhatky", "kyuc", "khongphaimd"):
            self.assertIn("No passage", self.ask(query=word), word)  # H2, H3, L2-2
        self.assertEqual(len(passage_ids(self.ask(query="tailieugoc"))), 3)  # H3: sources keep them

    def test_H4_shortcut_leaving_the_brain_is_never_read(self):
        outside = os.path.join(self.base, "outside")
        self.put("secret.md", "bimatngoai", brain=outside)
        self.put("wiki/Trong.md", "bentrong")
        try:
            os.symlink(os.path.join(outside, "secret.md"), os.path.join(self.brain, "wiki", "lnk.md"))
            os.symlink(outside, os.path.join(self.brain, "wiki", "dir"), target_is_directory=True)
        except (OSError, NotImplementedError):
            try:  # Windows without the symlink right: a junction is the same kind of shortcut
                __import__("_winapi").CreateJunction(outside, os.path.join(self.brain, "wiki", "dir"))
            except Exception:
                self.skipTest("this machine cannot create links or junctions")
        self.assertIn("No passage", self.ask(query="bimatngoai"))
        self.assertIn("1 wiki pages", self.ask(op="map"))
        self.assertTrue(self.ask(op="read", page="secret").startswith("ERROR:"))

    def test_H5_L2_3_5000_notes_all_taken_then_wiki_first(self):
        for n in range(10):
            self.put(f"wiki/W{n}.md", "wikicu")
        for n in range(4990):
            self.put(f"sources/S{n:04d}.md", "x")
        self.put("sources/S4989.md", "nguoncuoi")
        full = self.ask(op="map")
        self.assertIn("10 wiki pages, 4990 source notes", full)  # L2-3: exactly 5000 is complete
        self.assertNotIn("PARTIAL", full)
        self.assertIn("S4989", self.ask(query="nguoncuoi"))
        self.put("wiki/W_moi.md", "wikimoi")
        part = self.ask(op="map")
        self.assertIn("11 wiki pages, 4989 source notes", part)  # H5: wiki kept, a source dropped
        self.assertIn("PARTIAL: 1 notes", part)
        self.assertIn("W_moi", self.ask(query="wikimoi"))
        self.assertIn("No passage", self.ask(query="nguoncuoi"))

    def test_H6_damaged_file_loses_only_itself(self):
        self.put("wiki/Tốt.md", "noidungtot")
        self.put("wiki/Rỗng.md", "")
        with open(self.put("wiki/Hỏng.md"), "wb") as handle:
            handle.write(b"\xff\xfe\x00\x81 conlai \xc3\x28" * 50)
        os.makedirs(os.path.join(self.brain, "wiki", "Thư mục.md"))
        self.assertIn("wiki/Tốt.md", self.ask(query="noidungtot"))
        self.assertIn("3 wiki pages", self.ask(op="map"))
        self.assertTrue(self.ask(op="read", page="Rỗng").startswith("PAGE wiki/Rỗng.md | 0 lines"))

    def test_H7_S6_read_only_and_index_file_in_state_folder(self):
        self.tra_lai()
        snapshot = lambda: sorted((root, name, os.stat(os.path.join(root, name)).st_mtime_ns, os.path.getsize(os.path.join(root, name)))
                                  for root, dirs, files in os.walk(self.brain) for name in files + dirs)
        before = snapshot()
        for params in ({"query": "gia"}, {"op": "map"}, {"op": "read", "page": "Giá theo tầng"}, {"op": "read", "page": TALK_PATH}):
            self.ask(**params)
        self.assertEqual(before, snapshot())
        self.assertTrue(os.path.isfile(os.path.join(self.state, "wiki_recall.db")))  # S6

    def test_L2_1_L2_example_12_folder_names_at_top_level_only(self):
        self.put("wiki/Mới.md", "tuthuhai")
        self.put("07 - Wiki/Cũ.md", "tuthuhai")
        self.put("03. Sources/Bài.md", "tuthuhai")
        self.put("sources/Sách.md", "tuthuhai")
        self.put("2_SOURCES/Lời.md", "tuthuhai")
        for rel in ("notes/wiki/Lồng.md", "wiki-old/X.md", "mywiki/Y.md", "- wiki/Z.md"):
            self.put(rel, "tuthuhai")
        found = self.ask(query="tuthuhai")
        self.assertEqual(len(passage_ids(found)), 5)
        for path in ("wiki/Mới.md", "07 - Wiki/Cũ.md", "03. Sources/Bài.md", "sources/Sách.md", "2_SOURCES/Lời.md"):
            self.assertIn(path, found)
        self.assertIn("2 wiki pages, 3 source notes", self.ask(op="map"))

    def test_S7_decomposed_file_names_equal_composed_text(self):
        self.put("wiki/" + unicodedata.normalize("NFD", "Biên lợi nhuận") + ".md", "sautam")
        self.put("wiki/Khác.md", "Xem [[Biên lợi nhuận]].")
        self.assertIn("PAGE wiki/Biên lợi nhuận.md", self.ask(op="read", page="Biên lợi nhuận"))
        self.assertIn("Broken links, with times seen: none", self.ask(op="map"))
        self.assertIn("Biên lợi nhuận.md", self.ask(query="bien loi nhuan"))


class Search(Case):
    def test_H8_H9_example_1_fields_and_accent_blind(self):
        self.tra_lai()
        self.put("wiki/Giá sỉ.md", "Bán GIÁ SỈ cho đại lý ở đường Lê Lợi.\n")
        reply = self.ask(query="gia theo tang khi nao dung")
        first = reply.split("\n\n")[1]
        self.assertRegex(first, r"^\[1\] id \d+ \| wiki/ban-hang/Giá theo tầng.md > Khi nào dùng \| lines 10-11\n## Khi nào dùng\nDùng khi")
        for query in ("gia si", "GIÁ SỈ", "giá sỉ", "dai ly duong le loi", "Đường"):
            self.assertIn("wiki/Giá sỉ.md", self.ask(query=query).split("\n\n")[1], query)

    def test_H10_filler_words_pull_nothing(self):
        self.put("wiki/Đệm.md", "cái thì the how là của")
        self.put("wiki/Chợ.md", "họp chợ sáng")
        self.put("wiki/Sỉ.md", "bảng giá sỉ")
        reply = self.ask(query="the how cái thì giá sỉ")
        self.assertIn("wiki/Sỉ.md", reply)
        self.assertNotIn("Đệm", reply)
        self.assertIn("wiki/Chợ.md", self.ask(query="chợ"))  # an accented word is not the filler "cho"
        self.assertIn("wiki/Đệm.md", self.ask(query="cái thì"))  # only fillers: use them

    def test_H11_wiki_first_on_a_tie_better_source_still_wins(self):
        self.put("sources/A.md", "phí vận chuyển nội thành")
        self.put("wiki/Z.md", "phí vận chuyển nội thành")
        self.put("sources/T.md", "phí vận chuyển ngoại tỉnh bằng xe tải")
        self.assertIn("wiki/Z.md", self.ask(query="phi van chuyen noi thanh").split("\n\n")[1])
        self.assertIn("sources/T.md", self.ask(query="phi van chuyen ngoai tinh xe tai").split("\n\n")[1])

    def test_H12_one_section_or_page_cannot_take_everything(self):
        para = "matcha matcha matcha " + "uống trà buổi sáng rất tỉnh táo " * 12
        self.put("wiki/Lớn.md", "## A\n" + "\n\n".join([para] * 9) + "\n\n## B\nmatcha một lần\n")
        self.put("wiki/Nhỏ.md", "matcha một lần")
        reply = self.ask(query="matcha")
        self.assertIn("wiki/Lớn.md > B", reply)
        self.assertIn("wiki/Nhỏ.md", reply)
        self.assertEqual(len(passage_ids(reply)), 8)  # the rest is filled from the big section
        self.assertIn("wiki/Nhỏ.md", self.ask(query="matcha", limit=2))

    def test_H13_words_of_page_name_and_heading_find_the_passage(self):
        self.put("wiki/Chính sách đổi trả.md", "Trong bảy ngày.\n\n## Bảo hành\nMười hai tháng.\n")
        self.assertIn("Trong bảy ngày", self.ask(query="doi tra"))
        self.assertIn("> Bảo hành | lines 3-4", self.ask(query="bao hanh").split("\n\n")[1])

    def test_H14_pages_linked_either_way_listed_once(self):
        self.put("wiki/Giữa.md", "tugiua [[Đi]]")
        self.put("wiki/Đi.md", "khac")
        self.put("sources/Đến.md", "khac nua [[Giữa]]")
        self.put("wiki/Xa.md", "khong lien quan")
        tail = self.ask(query="tugiua").split("\n\n")[-1]
        self.assertEqual(tail, "Pages linked with these: Đi, Đến.")
        both = self.ask(query="tugiua khac")
        self.assertNotIn("Pages linked", both)  # already among the results
        self.tra_lai()
        self.assertIn("Pages linked with these: Biên lợi nhuận", self.ask(query="khi nao dung", limit=1))  # example 1

    def test_H15_example_2_nothing_found_says_so(self):
        self.tra_lai()
        reply = self.ask(query="nhượng quyền")
        self.assertFalse(reply.startswith("ERROR"))
        self.assertIn("No passage", reply)
        self.assertIn("op=map", reply)
        self.assertIn("do not make something up", reply)
        self.assertNotRegex(reply, "wiki/|sources/|similar")
        self.put("wiki/Nhượng quyền thương hiệu.md", "")
        self.assertIn("similar name: wiki/Nhượng quyền thương hiệu.md", self.ask(query="nhuong quyen"))

    def test_H16_search_without_words(self):
        self.tra_lai()
        for params in ({}, {"op": "search"}, {"query": None}, {"query": "  "}, {"query": "?!"}):
            self.assertTrue(self.ask(**params).startswith("ERROR: op=search needs query"), params)

    def test_H17_L2_4_S6_limit_default_8_range_1_to_20(self):
        for n in range(30):
            self.put(f"wiki/P{n:02d}.md", "tugioihan")
        for limit, count in ((None, 8), ("", 8), ("ba", 8), (True, 8), (1, 1), (0, 1), (-3, 1), (20, 20), (21, 20), (10 ** 9, 20), ("12", 12), (" 7 ", 7), (3.9, 3)):
            self.assertEqual(len(passage_ids(self.ask(query="tugioihan", limit=limit))), count, repr(limit))
        self.assertEqual(len(passage_ids(self.ask(query="tugioihan", limit="ba", max_chars=-5))), 8)  # example 10


class Read(Case):
    def test_H18_passage_with_its_surroundings(self):
        self.put("sources/Dài.md", "\n\n".join(f"Đoạn số {n} tuso{n} " + "chữ đệm cho đủ dài " * 20 for n in range(40)))
        cid = passage_ids(self.ask(query="tuso20"))[0]
        for budget in (1500, 8000, 24000):
            reply = self.ask(op="read", id=int(cid), max_chars=budget)
            self.assertLessEqual(len(reply), budget)
            self.assertRegex(reply, rf"^PASSAGE id {cid} \| sources/Dài.md \| line 41 \| shown: lines \d+-\d+\n")
            self.assertIn("--- passage (line 41)\nĐoạn số 20 tuso20 " + "chữ đệm cho đủ dài " * 19 + "chữ đệm cho đủ dài", reply)
            self.assertIn("--- before (", reply)
            self.assertIn("--- after (", reply)
            self.assertEqual(re.findall(r"tuso(\d+)", reply), ["19", "20", "21"])  # H18: the cap is not a size to fill
        self.assertRegex(reply, r"earlier text: op=read id=\d+; later text: op=read id=\d+")

    def test_H19_stale_id_is_refused_even_after_a_rebuild(self):
        path = self.put("wiki/Sửa.md", "dòng đầu\n\ncâu cũ tucu\n")
        self.put("wiki/Khác.md", "đoạn khác hẳn")
        cid = passage_ids(self.ask(query="tucu"))[0]
        os.unlink(os.path.join(self.state, "wiki_recall.db"))
        self.assertIn("câu cũ tucu", self.ask(op="read", id=cid))  # rebuilt: same number, same passage
        self.put("wiki/Sửa.md", "thêm một dòng\ndòng đầu\n\ncâu cũ tucu\n")
        for wipe in (False, True):
            if wipe:
                os.unlink(os.path.join(self.state, "wiki_recall.db"))
            reply = self.ask(op="read", id=cid)
            self.assertTrue(reply.startswith("ERROR: no passage has that id"), reply)
            self.assertIn("op=search again", reply)
        self.assertTrue(os.path.exists(path))

    def test_H20_L2_6_page_name_forms(self):
        self.tra_lai()
        for page in ("Giá theo tầng", "giá THEO tầng", "wiki/ban-hang/Giá theo tầng.md", "ban-hang/Giá theo tầng",
                     "[[Giá theo tầng]]", "[[Giá theo tầng|bảng giá]]", "./wiki/ban-hang/Giá theo tầng",
                     "/wiki/ban-hang/Giá theo tầng/", "wiki\\ban-hang\\Giá theo tầng.MD"):
            self.assertTrue(self.ask(op="read", page=page).startswith("PAGE wiki/ban-hang/Giá theo tầng.md |"), page)
        self.assertTrue(self.ask(op="read", page="sources/Giá theo tầng").startswith("PAGE sources/Giá theo tầng.md"))

    def test_H21_L2_7_example_3_one_section_with_its_subsections(self):
        self.tra_lai()
        want = ("SECTION ## Khi nào dùng | wiki/ban-hang/Giá theo tầng.md | lines 10-14 of 17\n## Khi nào dùng\n"
                "Dùng khi khách khác nhau về túi tiền.\n\n### Quán nhỏ\nQuán nhỏ chỉ nên có hai tầng.\n"
                "Links to (1): Biên lợi nhuận\nLinked from (1): Biên lợi nhuận")
        self.assertEqual(self.ask(op="read", page="[[Giá theo tầng#Khi nào dùng]]"), want)
        self.assertEqual(self.ask(op="read", page="Giá theo tầng", section="KHI NAO DUNG"), want)
        self.assertEqual(self.ask(op="read", page="Giá theo tầng#bỏ qua", section="nao dung"), want)  # part of a name
        self.assertTrue(self.ask(op="read", page="Giá theo tầng", section="quan").startswith("SECTION ### Quán nhỏ | wiki/ban-hang/Giá theo tầng.md | lines 13-14"))

    def test_H22_H23_section_ambiguous_missing_or_page_without_sections(self):
        self.tra_lai()
        self.put("wiki/Mã.md", "## Thật\n```\n# trong khối mã\n## Cũng mã\n```\n~~~~\n## ngã\n~~~\n### vẫn mã\n~~~~\n## Thật hai\n")
        many = self.ask(op="read", page="Mã", section="thậ")
        self.assertTrue(many.startswith("ERROR:"))
        self.assertIn("## Thật (line 1); ## Thật hai (line 11)", many)
        none = self.ask(op="read", page="Mã", section="khối mã")  # H23: fenced lines are not headings
        self.assertTrue(none.startswith("ERROR: no section like that"))
        self.assertIn("(2): ## Thật (line 1); ## Thật hai (line 11)", none)
        front = self.ask(op="read", page="Giá theo tầng", section="not a section")  # H23: front matter
        self.assertTrue(front.startswith("ERROR: no section like that"))
        self.assertNotIn("not a section (", front)
        flat = self.ask(op="read", page="Thời vụ hoa lài", section="x")
        self.assertIn("has no sections. Read it without section", flat)

    def test_H24_L2_8_whole_page_or_outline(self):
        self.tra_lai()
        whole = self.ask(op="read", page="Giá theo tầng")
        self.assertIn(TIERS.rstrip("\n"), whole)  # fits: returned as it is
        intro = "\n".join(f"Mở đầu dòng {n} " + "lời dẫn " * 10 for n in range(8))
        body = "".join(f"## Phần {n}\n{'nội dung dài ' * 150}\n### Con {n} ##\nchi tiết\n" for n in range(6))
        self.put("wiki/Dài.md", f"---\ntags: [a]\n---\n\n{intro}\n\n{body}")
        outline = self.ask(op="read", page="Dài", max_chars=6000)
        self.assertLessEqual(len(outline), 6000)
        self.assertIn("NOT shown", outline)
        self.assertRegex(outline, r"max_chars=1\d{4} returns the whole page")
        self.assertIn("Intro (lines 5-12, beginning only):\nMở đầu dòng 0 ", outline)  # L2-8: lead kept short
        shown = outline.split("Intro (")[1].split("\nSections (")[0].split("\n", 1)[1]
        self.assertTrue(100 < len(shown) <= nw.INTRO_MAX and shown.endswith("lời dẫn "))
        self.assertIn("Sections (12 of 12 headings listed", outline)
        self.assertRegex(outline, r"\n## Phần 0 \| lines 14-17 \| \d{4} chars\n### Con 0 ## \| lines 16-17 \| \d+ chars\n")
        self.assertNotIn("nội dung dài nội dung dài", outline)
        need = int(re.search(r"max_chars=(\d+) returns the whole", outline).group(1))
        self.assertLessEqual(len(self.ask(op="read", page="Dài", max_chars=need)), need)  # H35: that cap is enough
        self.assertNotIn("NOT shown", self.ask(op="read", page="Dài", max_chars=need))
        self.assertIn("NOT shown", self.ask(op="read", page="Dài", max_chars=need - 1))

    def test_H24_H35_H36_example_6_long_page_without_headings(self):
        self.tra_lai()
        reply = self.ask(op="read", page="2026-03 Phỏng vấn chị Hạnh", max_chars=3000)
        self.assertTrue(2800 < len(reply) <= 3000, len(reply))
        text, note = reply.split("\n[Cut after line ")
        stop = int(note.split(":")[0])
        self.assertEqual(text.split("\n")[1:], [("Chị Hạnh kể chuyện bỏ mối cho quán. " * 3)] * stop)  # H36: whole lines
        self.assertIn(f'{900 - stop} more lines are not shown. Continue: naota_read_file path="{TALK_PATH}" offset={stop + 1}.', note)
        self.assertIn("no max_chars returns all of it", note)  # H35: 99,000 characters fit no cap
        self.put("sources/Một dòng.md", "tudau " + "chữ " * 20000 + "\ndòng hai\n")
        one = self.ask(op="read", page="Một dòng", max_chars=1500)
        self.assertLessEqual(len(one), 1500)
        self.assertIn("[Cut inside line 1, which alone is longer than max_chars; 1 lines follow", one)  # H36
        self.assertIn("offset=2", one)

    def test_H25_L2_10_S6_ten_names_then_how_many_more(self):
        for n in range(11):
            self.put(f"wiki/Ra {n:02d}.md", "x")
            self.put(f"wiki/Vào {n:02d}.md", "[[Trung tâm]] [[Mười]]" if n < 10 else "[[Trung tâm]]")
        self.put("wiki/Trung tâm.md", " ".join(f"[[Ra {n:02d}]]" for n in range(11)) + " [[Chưa có]]")
        self.put("wiki/Mười.md", " ".join(f"[[Ra {n:02d}]]" for n in range(10)))
        reply = self.ask(op="read", page="Trung tâm")
        self.assertEqual(names_on(reply, "Links to (12)"), ["Chưa có"] + [f"Ra {n:02d}" for n in range(9)])
        self.assertIn("Ra 08 (+2 more)\nLinked from (11): Vào 00, ", reply)
        self.assertTrue(reply.endswith("Vào 09 (+1 more)"))
        exact = self.ask(op="read", page="Mười")
        self.assertEqual(len(names_on(exact, "Links to (10)")), 10)  # exactly ten: nothing left out
        self.assertEqual(len(names_on(exact, "Linked from (10)")), 10)
        self.assertNotIn("more)", exact)

    def test_H26_example_4_same_name_in_several_places(self):
        self.tra_lai()
        reply = self.ask(op="read", page="Giá theo tầng")
        self.assertTrue(reply.startswith("PAGE wiki/ban-hang/Giá theo tầng.md"))
        self.assertTrue(reply.endswith("Same name elsewhere, not shown (1): sources/Giá theo tầng.md"))
        self.put("sources/a/Trùng.md", "motbanA")
        self.put("sources/b/Trùng.md", "motbanB")
        twice = self.ask(op="read", page="Trùng")
        self.assertTrue(twice.startswith("ERROR: several notes have that name"))
        self.assertIn("sources/a/Trùng.md; sources/b/Trùng.md", twice)
        self.assertIn("motbanB", self.ask(op="read", page="sources/b/Trùng.md"))
        self.put("wiki/x/Giá theo tầng.md", "wiki thứ hai")
        self.assertTrue(self.ask(op="read", page="Giá theo tầng").startswith("ERROR: several notes"))

    def test_H27_H28_example_5_missing_page_and_missing_arguments(self):
        self.tra_lai()
        reply = self.ask(op="read", page="Phỏng vấn chị Hạnh")
        self.assertTrue(reply.startswith("ERROR: no page with that name"))
        self.assertIn("Close names: " + TALK_PATH, reply)
        self.assertIn("Close names: wiki/Biên lợi nhuận.md", self.ask(op="read", page="Bien loi nhuan gop"))
        self.assertNotIn("Close names", self.ask(op="read", page="zzz"))
        for params in ({}, {"id": None, "page": ""}, {"id": " ", "section": "x"}):
            self.assertTrue(self.ask(op="read", **params).startswith("ERROR: op=read needs id"), params)  # H28

    def test_L2_6_example_15_id_wins_over_page(self):
        self.tra_lai()
        cid = passage_ids(self.ask(query="hoa lai ro"))[0]
        for value in (cid, int(cid), f" {cid} ", f"#{cid}", float(cid)):
            reply = self.ask(op="read", id=value, page="Giá theo tầng")
            self.assertTrue(reply.startswith(f"PASSAGE id {cid} | wiki/Thời vụ hoa lài.md"), repr(value))
        for bad in ("abc", "41", 0, -1, 10 ** 30, [1]):
            self.assertTrue(self.ask(op="read", id=bad, page="Giá theo tầng").startswith("ERROR: no passage"), repr(bad))


class Repairs(Case):
    """Items N1 to N10 of loi-noi.md."""

    def order(self, query, **params):
        return re.findall(r"^\[\d+\] id \d+ \| (.*?\.md)", self.ask(query=query, **params), re.M)

    def test_N1_L2_8_H24_intro_after_the_page_name(self):
        steps = "".join(f"\n## Bước {n}\n\n{'pha trà cho đều tay ' * 100}\n" for n in range(9))
        line = "Cuốn này dành cho người mới vào quán."
        self.put("wiki/Sổ tay pha trà.md", f"# Sổ tay pha trà\n\n{line}\n{steps}")
        reply = self.ask(op="read", page="Sổ tay pha trà")
        self.assertIn(f"Intro (line 3):\n{line}\nSections (10 of 10", reply)
        self.assertIn("## Bước 8 | ", reply)
        self.put("wiki/Trước.md", f"---\na: khoidau\n---\n{line}\n\n# Trước\n\nsau ten\n{steps}")
        self.assertIn(f"Intro (line 4):\n{line}\nSections", self.ask(op="read", page="Trước"))
        self.put("wiki/Dài dòng.md", "# Dài dòng\n" + f"{line}\n" * 40 + steps)
        self.assertIn("Intro (lines 2-41, beginning only):\n" + line, self.ask(op="read", page="Dài dòng"))
        for name, text in (("Trống", f"---\na: khoidau\n---\n# Trống\n{steps}"), ("Không tên", steps),
                           ("Phẳng", f"# Một\n\nnoi dung muc\n{steps}\n# Hai\n\nx\n")):
            self.put(f"wiki/{name}.md", text)
            reply = self.ask(op="read", page=name)
            self.assertIn("NOT shown", reply)
            self.assertNotRegex(reply, "Intro|khoidau|noi dung muc", name)

    def test_N2_H11_wiki_page_that_answers_comes_before_a_source_that_repeats(self):
        head = "---\ntype: x\n---\n"
        self.put("wiki/Ủ lạnh.md", head + "# Ủ lạnh\n\nCách ngâm trà 12 giờ trong tủ mát.\n\n## Khi nào dùng\n\nMùa nắng, quán đông "
                 "buổi trưa.\n\n## Lưu ý\n\nKhông phải trà nào cũng ngâm đủ 12 giờ.\n")
        self.put("sources/sach-u-lanh-12.md", head + "# Sách ủ lạnh 12 giờ\n\nTóm tắt sách về cách ủ lạnh: ngâm trà 12 giờ thì "
                 "bớt chát. Ghi thêm ở [[Ủ lạnh]].\n")
        for query in ("ủ lạnh 12 giờ", "u lanh 12 gio"):
            self.assertEqual(self.order(query)[0], "wiki/Ủ lạnh.md", query)
        self.assertEqual(self.order("ủ lạnh bớt chát")[0], "sources/sach-u-lanh-12.md")  # only the source has it

    def test_N3_H18_opening_a_passage_shows_only_its_neighbours(self):
        self.put("wiki/Mười hai.md", "\n".join(f"## Mục {n}\n\ntumuc{n} {'chữ cho đủ khổ ' * 33}\n" for n in range(1, 13)))
        reply = self.ask(op="read", id=passage_ids(self.ask(query="tumuc6"))[0])
        self.assertEqual(re.findall(r"tumuc(\d+)", reply), ["5", "6", "7"])
        self.assertLess(len(reply), 2200)
        self.assertRegex(reply, r"earlier text: op=read id=\d+; later text: op=read id=\d+; whole page")

    def test_N4_H8_H9_long_question_accents_and_words_that_stand_together(self):
        self.put("wiki/Đóng hàng.md", "# Đóng hàng\n\n## Dán miệng\n\nCân từng gói trà rồi hãy dán miệng. Thiếu thì bù ngay.\n")
        lines = ("Khách gọi trà lần nào cũng phải có miếng bánh, dân quanh đây quen rồi. Trước cửa cần dán giấy cho khách.",
                 "Trước khi mở quán cần trả gói thuốc cho dân phòng, khách quen không phải gọi lại.",
                 "Có khách trả lại bánh vì miệng cốc bẩn, phải xin lỗi trước. Cần gọi khách quen để hỏi.",
                 "Đàn em phải trả bàn trước tám giờ, khi cần thì gọi khách quen lại phụ.")
        for n in range(8):
            self.put(f"wiki/Ghi chép {n}.md", lines[n % 4] + "\n")
        self.assertIn("wiki/Đóng hàng.md", self.order("có phải cân lại gói trà trước khi dán miệng cho khách quen không")[:3])
        self.assertEqual(set(self.order("cân")), {"wiki/Đóng hàng.md"})  # another accent is another word
        self.assertEqual(len(set(self.order("can"))), 8)  # typed without accents: both
        self.put("wiki/Rời.md", "Trà để hộp. Gói kẹo.")
        self.put("sources/Phiếu.md", "Mỗi gói trà nặng 100 g.")
        found = self.order("gói trà")
        self.assertLess(found.index("sources/Phiếu.md"), found.index("wiki/Rời.md"))  # one thing, not two loose words
        self.assertIn("wiki/Đóng hàng.md", self.order("thiểu"))  # H9: found nowhere as typed, so accents are ignored
        self.put("wiki/Thuỷ.md", "Hoà nước thuỷ tinh.")
        self.put("wiki/Cu.md", "banh cuon nong")
        self.assertEqual(self.order("hòa thủy tinh")[0], "wiki/Thuỷ.md")  # old and new place of the tone mark
        self.assertEqual(self.order("bánh cuốn nóng")[0], "wiki/Cu.md")  # a note written without accents

    def test_N5_N8_H13_H15_page_name_read_out_and_nothing_there(self):
        self.put("wiki/Trong Tủ Có Những Gì.md", "# Trong Tủ Có Những Gì\n\nSữa, bánh flan, siro dâu, chanh muối.\n")
        self.put("wiki/Lau quán.md", "# Lau quán\n\nQuán lau hai lượt. Quán đông thì lau tủ, lau bàn. Tủ kính, tủ gỗ, tủ sách.\n")
        self.put("sources/Họp.md", "Quán đông, quán vắng. Tủ của quán đặt sát tường.\n")
        for query in ("trong tủ của quán có những gì", "trong tu cua quan co nhung gi"):
            self.assertEqual(self.order(query)[0], "wiki/Trong Tủ Có Những Gì.md", query)
        self.assertIn("No passage", self.ask(query="học lái xe tải gần quán mất bao lâu"))  # N8
        self.assertTrue(self.order("học lái xe tải rồi mua siro mất bao lâu"))  # N8: a word of one page only is a lead

    def test_N6_H9_H10_a_word_without_accents_is_not_lost_as_a_filler(self):
        self.put("wiki/Máy đá.md", "# Máy đá\n\nĐá không đông thì xả nước, rút điện máy đá mười phút.\n")
        self.put("wiki/Máy xay.md", "# Máy xay\n\nMáy xay kẹt thì tắt máy. Nước vào máy là máy không chạy, gọi thợ máy.\n")
        self.put("sources/Chép lời.md", "Máy này không chạy, máy kia không chạy, nước chảy ra.\n")
        self.assertEqual(self.order("da khong ra")[0], "wiki/Máy đá.md")
        self.put("wiki/Đã.md", "Đã rồi thì của là ra.")
        self.put("wiki/Cửa.md", "Khoá cửa.")
        self.assertNotIn("wiki/Đã.md", self.order("da khong ra"))  # H10: 'đã' is still a filler
        self.assertEqual(self.order("cua"), ["wiki/Cửa.md"])

    def test_N7_S7_three_loose_files_import_each_other_by_name(self):
        for name in ("naota_wiki.py", "wiki_store.py", "wiki_text.py"):
            shutil.copy(os.path.join(HERE, name), self.base)
            with open(os.path.join(HERE, name), encoding="utf-8") as handle:
                self.assertNotRegex(handle.read(), r"(?m)^\s*from\s+\.|__import__|import_module")
        code = "import naota_wiki, wiki_store; print(naota_wiki.__file__, wiki_store.__file__, sep='\\n')"
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=self.base, capture_output=True, encoding="utf-8")
        self.assertEqual([os.path.dirname(os.path.join(self.base, path)) for path in done.stdout.split("\n")[:2]], [self.base] * 2, done.stderr)

    def test_N10_H25_section_and_passage_tell_what_the_page_is_linked_with(self):
        self.put("wiki/Tâm.md", "## A\nmoilien [[Ra]]\n\n## B\n" + "dòng chữ dài thêm\n" * 200)
        self.put("wiki/Ra.md", "tulien")
        self.put("wiki/Vào.md", "[[Tâm]]")
        self.put("wiki/Lẻ.md", "## Một\ntule")
        both = "\nLinks to (1): Ra\nLinked from (1): Vào"
        cid = passage_ids(self.ask(query="moilien"))[0]
        self.assertTrue(self.ask(op="read", id=cid).endswith(both))
        self.assertTrue(self.ask(op="read", page="Tâm", section="A").endswith("moilien [[Ra]]" + both))
        self.assertTrue(self.ask(op="read", page="Ra").endswith("tulien\nLinked from (1): Tâm"))
        tight = self.ask(op="read", page="Tâm", section="B", max_chars=1500)
        self.assertLessEqual(len(tight), 1500)
        self.assertIn("Linked from (1):", tight)  # cut, yet it says that links exist
        for params in ({"page": "Lẻ", "section": "Một"}, {"id": passage_ids(self.ask(query="tule"))[0]}):
            self.assertNotIn("Link", self.ask(op="read", **params))
        self.put("wiki/Sát.md", "## A\n" + "x" * 1440 + "\n[[Ra]]")
        close = self.ask(op="read", page="Sát", section="A", max_chars=1530)
        self.assertIn("x" * 1440 + "\n[[Ra]]", close)  # the text comes first
        self.assertLessEqual(len(close), 1530)

    def test_H8_search_measurement_keeps_its_floor(self):
        with open(os.path.join(CASES, "naota_wiki_search_cases.json"), encoding="utf-8") as handle:
            data = json.load(handle)
        for path, text in data["pages"].items():
            self.put(path, text)
        ranks = {}
        for item in data["questions"]:
            pages = self.order(item["q"])
            ranks[item["id"]] = pages.index(item["page"]) + 1 if item["page"] in pages else 99
            if item["rank_now"] <= 3:
                self.assertLessEqual(ranks[item["id"]], 3, item["q"])
        for best, floor in ((1, 16), (3, 25), (8, 25)):
            self.assertGreaterEqual(sum(rank <= best for rank in ranks.values()), floor, (best, ranks))


    def test_N11_H9_H10_asking_what_x_is_finds_x_however_it_is_typed(self):
        self.put("wiki/Kombucha.md", "# Kombucha\n\nTrà lên men, vị chua nhẹ, ủ bảy ngày.\n")
        self.put("wiki/Chăm da.md", "# Mùa hanh\n\nChăm sóc da cho khách bằng nước ấm.\n")
        for n in range(10):
            self.put(f"wiki/Việc {n}.md", f"# Việc {n}\n\nGhi lại từ buổi họp (nguồn: 0{n}-tra-sua-la-gi). Chăm sóc khách.\n")
        for n in range(60):
            self.put(f"sources/Chép {n}.md", f"Hôm nay quán có {n} khách, trời mưa to.\n")
        for query in ("kombucha la gi", "KOMBUCHA LA GI", "kombucha nghĩa là gì", "kombucha nghia la gi", "kombucha nhu the nao",
                      "kombucha o dau", "co kombucha khong", "kombucha la gi vay", "the nao la kombucha", "what is kombucha"):
            self.assertEqual(self.order(query)[0], "wiki/Kombucha.md", query)
        self.assertIn("No passage", self.ask(query="kefir la gi"))  # H15: 'la gi' alone answers nothing
        self.assertEqual(self.order("cham soc da")[0], "wiki/Chăm da.md")  # 'da' without accents, next to its word
        self.put("wiki/Lá.md", "Lá rụng sớm vì úng.\n")
        self.assertEqual(self.order("la rung som")[0], "wiki/Lá.md")
        self.put("wiki/Kê.md", "Hàng khô để ở đầu chợ.\n")
        self.assertEqual(self.order("hàng ở đầu chợ")[0], "wiki/Kê.md")  # with accents 'ở đầu' is not 'ở đâu'

    def test_N11_H10_do_la_gi_measurement_keeps_its_floor(self):
        with open(os.path.join(CASES, "naota_wiki_what_is_cases.json"), encoding="utf-8") as handle:
            data = json.load(handle)
        for path, text in data["pages"].items():
            self.put(path, text)
        plain = lambda x: unicodedata.normalize("NFD", x.replace("đ", "d")).encode("ascii", "ignore").decode()
        for form in data["forms"]:
            for word in data["words"]:
                x, k = word["x"], plain(word["x"])
                query = form["q"].format(x=x, X=x.upper(), k=k, K=k.upper())
                self.assertEqual(self.order(query)[:1], [word["page"]], query)  # reached: 46 of 46 first, all 12 forms
        for item in data["content_words"]:
            self.assertEqual(self.order(item["q"])[:1], [item["page"]], item["q"])


class Waiting(Case):
    """N12, H40: a big brain is indexed behind the calls. The wait is set short, reading slow."""

    def setUp(self):
        super().setUp()
        for n in range(30):
            self.put(f"wiki/Trang {n:02d}.md", f"tuchung tu{n} [[Trang {(n + 1) % 30:02d}]]\n")
        self.read, real = [], ws.read_text

        def slow(path):
            self.read.append(os.path.basename(path))
            if "Trang" in path:
                time.sleep(0.02)
            return real(path)

        for name, value in (("WAIT_SECONDS", 0.15), ("BATCH_CHARS", 60), ("read_text", slow)):
            patch = mock.patch.object(ws, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.finish)

    def finish(self, **params):
        for _ in range(500):
            reply = self.ask(**(params or {"op": "map"}))
            if not reply.startswith("NOT SEARCHED YET"):
                return reply
        self.fail("never finished")

    def test_N12_H40_partial_answer_then_the_same_index_without_doing_work_twice(self):
        for params in ({"query": "tuchung"}, {"op": "map"}, {"op": "read", "page": "Trang 01"}):
            started = time.monotonic()
            reply = self.ask(**params)
            self.assertLess(time.monotonic() - started, 0.6)
            self.assertRegex(reply, r"^NOT SEARCHED YET: .* still being indexed, \d+ of 30 notes are ready\. .*few minutes.*naota_search_files\.$")
            self.assertNotRegex(reply, "ERROR|No passage|Trang")
        final = self.finish(query="tuchung")
        self.assertEqual(sorted(self.read), sorted(set(self.read)))  # each note read once, over all calls
        with mock.patch.object(ws, "WAIT_SECONDS", 20):  # contract value: a small brain answers on the first call
            self.assertEqual(self.ask(state=os.path.join(self.base, "s2"), query="tuchung"), final)
        self.assertNotIn("NOT SEARCHED", self.ask(op="map"))

    def test_N12_H40_other_chats_and_other_brains_meanwhile(self):
        other = os.path.join(self.base, "Khác")
        self.put("wiki/Nhỏ.md", "tunho", brain=other)
        self.ask(op="map")
        spent = []

        def chat():
            started = time.monotonic()
            reply = nw.run(self.brain, {"query": "tuchung"}, self.state)
            spent.append((time.monotonic() - started, reply[:16]))

        threads = [threading.Thread(target=chat) for _ in range(4)]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]
        self.assertTrue(all(took < 0.6 and reply == "NOT SEARCHED YET" for took, reply in spent), spent)
        with mock.patch.object(ws, "WAIT_SECONDS", 5):
            self.assertIn("wiki/Nhỏ.md", self.ask(brain=other, query="tunho"))
        self.assertIn("NOT SEARCHED YET", self.ask(op="map"))  # the big one was still at work
        self.finish()
        self.assertEqual(len(self.read), 31)

    def test_N12_H40_H37_edits_and_deletions_while_indexing(self):
        self.ask(op="map")
        self.put("wiki/Trang 00.md", "tumoisua")
        self.put("wiki/Trang 29.md", "tumoisua hai")
        os.unlink(os.path.join(self.brain, "wiki", "Trang 01.md"))
        os.unlink(os.path.join(self.brain, "wiki", "Trang 28.md"))
        self.assertIn("28 wiki pages", self.finish(op="map"))
        self.assertEqual(len(passage_ids(self.finish(query="tumoisua"))), 2)
        for gone in ("tu0", "tu1", "tu28", "tu29"):
            self.assertIn("No passage", self.finish(query=gone))

    def test_N12_H40_a_server_killed_half_way_keeps_what_was_done(self):
        code = ("import sys, os, time, wiki_store as ws, naota_wiki as nw\nreal = ws.read_text\n"
                "def slow(path):\n    time.sleep(0.03)\n    return real(path)\n"
                "ws.read_text, ws.BATCH_CHARS, ws.WAIT_SECONDS = slow, 60, 0.4\n"
                "print(nw.run(sys.argv[1], {'op': 'map'}, sys.argv[2]), flush=True)\nos._exit(1)")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code, self.brain, self.state], cwd=HERE, capture_output=True, encoding="utf-8")
        kept = int(re.search(r"(\d+) of 30", done.stdout).group(1))
        self.assertGreater(kept, 0, done.stdout + done.stderr)
        self.assertIn("30 wiki pages, 0 source notes, 30 links", self.finish(op="map"))
        self.assertLessEqual(len(self.read), 30 - kept)
        self.assertEqual(len(passage_ids(self.finish(query="tuchung", limit=20))), 20)

    def test_N12_H40_one_note_that_repeats_itself_holds_nobody_up(self):
        with mock.patch.object(ws, "WAIT_SECONDS", 20):
            self.put("sources/Lặp.md", "Câu này nói đi nói lại mãi. " * 20000)
            started = time.monotonic()
            self.assertIn("sources/Lặp.md", self.ask(query="noi lai mai"))
            self.assertLess(time.monotonic() - started, 20)


class Map(Case):
    def test_H29_H30_L2_11_L2_12_examples_7_and_13(self):
        self.tra_lai()
        self.put("wiki/Nối ngoài.md", "[[2026-05-01]] [[memory/Ghi nhớ]] [[bang-gia.pdf]] [[Giá theo tầng]] [[Mất]] [[Mất]]")
        self.put("sources/Ảnh quầy.md", "![[quay-1.jpg]] ![[quay-9.png]] ![[Biên lợi nhuận]]")
        self.put("daily/2026-05-01.md", "nhật ký")
        self.put("memory/Ghi nhớ.md", "ký ức")
        self.put("files/bang-gia.pdf", "pdf")
        self.put("attachments/quay-1.jpg", "jpg")
        self.assertEqual(self.ask(op="map").split("\n"), [
            "KNOWLEDGE BASE MAP: 4 wiki pages, 3 source notes, 4 links between notes.",
            "Most linked, with links in (2): Biên lợi nhuận (2), Giá theo tầng (2)",
            "Folders, with notes (3): sources (3), wiki (3), wiki/ban-hang (1)",
            "Wiki pages nothing links to (2): Nối ngoài, Thời vụ hoa lài",  # L2-11: links out do not help
            "Broken links, with times seen (3): Mất (2), Chi phí ẩn (1), quay-9.png (1)",
        ])

    def test_H31_L2_9_L2_10_S6_example_14_names_per_line_follow_max_chars(self):
        for n in range(60):
            self.put(f"wiki/khu/{n % 3}/sau/L{n:02d}.md", "lẻ [[Trục]] [[Hỏng %02d]]" % n)
        self.put("wiki/Trục.md", "x")
        small = self.ask(op="map")
        self.assertLessEqual(len(small), 1500)  # L2-9
        self.assertIn("Most linked, with links in (1): Trục (60)\n", small)  # L2-9: short name and count
        self.assertIn("Folders, with notes (2): wiki/khu (60), wiki (1)\n", small)
        self.assertEqual(names_on(small, "Wiki pages nothing links to (60)"), [f"L{n:02d}" for n in range(12)])  # 12 at 1500
        self.assertIn("L11 (+48 more)\n", small)
        self.assertEqual(len(names_on(small, "Broken links, with times seen (60)")), 12)
        self.assertIn("larger max_chars", small)
        for params in ({"op": "map", "max_chars": 6000}, {"op": " MAP ", "max_chars": "6000"}):  # L2-5
            big = self.ask(**params)
            self.assertLessEqual(len(big), 6000)
            self.assertEqual(len(names_on(big, "Wiki pages nothing links to (60)")), 48)  # 48 at 6000
            self.assertIn("L47 (+12 more)\n", big)
        self.assertNotIn("more)", self.ask(op="map", max_chars=24000))

    def test_H32_example_9_links_inside_code_are_not_links(self):
        self.put("wiki/Lập trình.md", "```sh\nif [[ -f \"$x\" ]]; then\n```\nDùng `[[ -d y ]]` và ``[[z]]`` nhé.\n")
        reply = self.ask(op="map")
        self.assertIn("0 links between notes", reply)
        self.assertIn("Broken links, with times seen: none", reply)


class Budget(Case):
    def test_H33_S6_max_chars_1500_to_24000_and_defaults(self):
        self.put("sources/Dài.md", "dòng chữ đo mức\n" * 20000)
        self.put("wiki/Trang.md", "x")

        def size(value):
            return len(self.ask(op="read", page="Dài", max_chars=value))

        for asked, cap in ((1500, 1500), (1501, 1501), (6000, 6000), (23999, 23999), (24000, 24000), ("6000", 6000), (2500.7, 2500),
                           (1499, 1500), (0, 1500), (-5, 1500), (24001, 24000), (10 ** 12, 24000), (float("inf"), 24000),
                           (None, 8000), ("", 8000), ("nhiều", 8000), (float("nan"), 8000), ([], 8000)):
            self.assertTrue(cap - 100 < size(asked) <= cap, (asked, cap, size(asked)))
        for n in range(30):
            self.put(f"wiki/Z{n:02d}.md", "tumacdinh " + "y" * 580)
        found = self.ask(query="tumacdinh", limit=20).split("\n\nOmitted")[0]
        self.assertTrue(5300 < len(found) <= 6000, len(found))  # search default about 6000
        self.assertEqual(len(passage_ids(self.ask(query="tumacdinh"))), 8)  # 8 full passages fit the default
        self.assertNotIn("Omitted", self.ask(query="tumacdinh"))
        for n in range(200):
            self.put(f"wiki/mồ côi/Trang lẻ có tên rất dài để đo mức chữ mặc định {n:03d}.md", "[[Đường nối hỏng có tên cũng rất dài %03d]]" % n)
        self.assertTrue(1350 < len(self.ask(op="map")) <= 1500)  # map default about 1500, held by characters

    def test_H34_H35_L2_13_search_keeps_the_best_and_names_what_it_dropped(self):
        for n in range(20):
            self.put(f"wiki/Trang {n:02d}.md", "tucat " * (25 - n) + "z" * 400)
        reply = self.ask(query="tucat", limit=20, max_chars=1500)
        kept, notice = reply.split("\n\nOmitted to fit max_chars=1500: ")
        self.assertLessEqual(len(kept), 1500)  # L2-13: only the notice goes over
        self.assertLess(len(notice), 250)  # L2-13: and it is short
        self.assertIn("wiki/Trang 00.md | line 1\n" + "tucat " * 25 + "z" * 400, kept)  # H34: best one whole
        ids = passage_ids(self.ask(query="tucat", limit=20, max_chars=24000))
        shown = len(passage_ids(kept))
        self.assertRegex(notice, rf"^{20 - shown} passages: Trang {shown:02d} \(id {ids[shown]}\), Trang .* and {17 - shown} more\. ")
        need = int(re.search(r"max_chars=(\d+) returns all", notice).group(1))
        enough = self.ask(query="tucat", limit=20, max_chars=need)
        self.assertEqual((len(passage_ids(enough)), "Omitted" in enough, len(enough) <= need), (20, False, True))  # H35
        self.assertIn("Omitted", self.ask(query="tucat", limit=20, max_chars=need - 1))

    def test_S2_one_line_of_tens_of_thousands_of_words(self):
        self.put("sources/Lời.md", "mở " + "lời nói liên tục " * 6000 + "tugiuadong " + "tiếp tục nói " * 6000 + "\n")
        reply = self.ask(query="tugiuadong")
        body = reply.split("\n\n")[1].split("\n", 1)[1]
        self.assertIn("sources/Lời.md | line 1", reply)
        self.assertTrue("tugiuadong" in body and len(body) <= 600)
        self.assertIn("tugiuadong", self.ask(op="read", id=passage_ids(reply)[0], max_chars=1500))


class Fresh(Case):
    def test_H37_example_8_edits_show_on_the_next_call(self):
        self.tra_lai()
        self.assertIn("60%", self.ask(query="bien loi nhuan gop"))
        self.put("wiki/Biên lợi nhuận.md", "Biên lợi nhuận gộp nay là 72 phần trăm.\n")
        changed = self.ask(query="bien loi nhuan gop")
        self.assertIn("72 phần trăm", changed)
        self.assertNotIn("60%", changed)
        self.put("wiki/Thêm.md", "tumoithem")
        self.assertIn("wiki/Thêm.md", self.ask(query="tumoithem"))
        os.rename(os.path.join(self.brain, "wiki", "Thêm.md"), os.path.join(self.brain, "wiki", "Đổi tên.md"))
        self.assertIn("wiki/Đổi tên.md", self.ask(query="tumoithem"))
        self.assertTrue(self.ask(op="read", page="Thêm").startswith("ERROR: no page"))
        os.unlink(os.path.join(self.brain, "wiki", "Đổi tên.md"))
        self.assertIn("No passage", self.ask(query="tumoithem"))
        self.assertIn("3 wiki pages", self.ask(op="map"))

    def test_H38_H39_unchanged_brain_is_not_read_again_and_answers_alike(self):
        self.tra_lai()
        opened = []
        real_open = builtins.open

        def counting(file, *args, **kwargs):
            if str(file).lower().endswith(".md"):
                opened.append(file)
            return real_open(file, *args, **kwargs)

        with mock.patch("builtins.open", counting):
            first = self.ask(query="gia theo tang")
            self.assertEqual(len(opened), 5)
            del opened[:]
            self.assertEqual(self.ask(query="gia theo tang"), first)  # H39
            self.assertEqual(self.ask(op="map"), self.ask(op="map"))
            self.assertEqual(opened, [])  # H38
            real_open(os.path.join(self.brain, "wiki", "Thời vụ hoa lài.md"), "a", encoding="utf-8").close()
            self.put("wiki/Thời vụ hoa lài.md", "Hoa lài rộ từ tháng 6.\n")
            self.ask(query="gia theo tang")
            self.assertEqual(len(opened), 2)  # this test's own write, then the one re-read
        os.unlink(os.path.join(self.state, "wiki_recall.db"))
        self.assertEqual(self.ask(query="gia theo tang"), first)  # H39: same after a rebuild


class Errors(Case):
    def test_S4_empty_brain_is_not_an_error(self):
        self.put("daily/x.md", "gì đó")
        for params in ({"query": "x"}, {"op": "map"}, {"op": "read", "page": "x"}):
            self.assertTrue(self.ask(**params).startswith("The knowledge base is empty"), params)
        os.makedirs(os.path.join(self.brain, "wiki"))
        self.assertTrue(self.ask(op="map").startswith("The knowledge base is empty"))

    def test_S4_missing_brain_folder_and_unknown_op(self):
        self.tra_lai()
        self.ask(query="gia")
        gone = self.ask(brain=os.path.join(self.base, "không có"), query="gia")
        self.assertTrue(gone.startswith("ERROR: the brain folder does not exist"))
        for missing in ("", None):
            self.assertTrue(nw.run(missing, {"query": "gia"}, self.state).startswith("ERROR: the brain folder"))
        for op in ("delete", "tìm", 7):
            self.assertEqual(self.ask(op=op, query="gia"), "ERROR: unknown op. Use op=search, op=read or op=map.")

    def test_L2_5_S2_odd_arguments_never_crash(self):
        self.tra_lai()
        for params in (None, "query=gia", ["gia"], 5):
            self.assertTrue(nw.run(self.brain, params, self.state).startswith("ERROR: op=search needs query"))  # L2-5
        for op in ("SEARCH", " Search ", "", None):
            self.assertIn("passages, best first", self.ask(op=op, query="gia"))  # L2-5; empty op is search
        self.assertIn("passages, best first", self.ask(query=["gia", "tang"], limit=None, max_chars=None, extra=1, id=None))
        self.assertTrue(self.ask(op="READ", page=123).startswith("ERROR: no page"))

    def test_S4_index_that_cannot_be_used_points_to_the_file_tools(self):
        self.tra_lai()
        blocked = self.put("state-is-a-file", "x", brain=self.base)
        reply = self.ask(state=blocked, query="gia")
        self.assertTrue(reply.startswith("ERROR: the wiki index cannot be used"))
        self.assertIn("naota_read_file and naota_search_files", reply)
        self.ask(query="gia")
        other = sqlite3.connect(os.path.join(self.state, "wiki_recall.db"), isolation_level=None)
        other.execute("BEGIN IMMEDIATE")
        with mock.patch.object(ws, "BUSY_SECONDS", 0.2):
            self.assertIn("passages, best first", self.ask(query="gia"))  # unchanged brain: no write, no wait
            self.put("wiki/Mới.md", "phải ghi")
            locked = self.ask(query="gia")
            self.assertTrue(locked.startswith("ERROR: the wiki index cannot be used"), locked)
            self.assertIn("naota_read_file and naota_search_files", locked)
        other.execute("ROLLBACK")
        other.close()
        self.assertIn("wiki/Mới.md", self.ask(query="phai ghi"))

    def test_S4_page_that_cannot_be_read(self):
        self.tra_lai()
        self.ask(op="map")
        with mock.patch.object(ws, "read_text", side_effect=PermissionError("denied")):
            reply = self.ask(op="read", page="Biên lợi nhuận")
        self.assertEqual(reply, 'ERROR: page "wiki/Biên lợi nhuận.md" cannot be read right now.')

    def test_L2_15_S4_example_16_index_from_another_version_is_rebuilt(self):
        self.tra_lai()
        good = self.ask(query="gia theo tang khi nao dung")
        db = os.path.join(self.state, "wiki_recall.db")

        def old_layout():  # as left by an earlier release: other tables, other columns
            conn = sqlite3.connect(db)
            conn.executescript(
                "CREATE TABLE meta(k TEXT, v TEXT); INSERT INTO meta VALUES('version', '1.176');"
                "CREATE TABLE notes(id INTEGER PRIMARY KEY, vault TEXT, path TEXT, mtime REAL, body TEXT);"
                "CREATE TABLE chunks(id INTEGER PRIMARY KEY, note_id INTEGER, text TEXT);"
                "INSERT INTO notes VALUES(1, 'x', 'wiki/Cũ.md', 1.5, 'dulieucu'); PRAGMA user_version=3;")
            conn.close()

        def newer_layout():  # this unit's own file after a later release changed it
            conn = sqlite3.connect(db)
            conn.executescript("UPDATE meta SET value='from-a-later-release' WHERE key='schema';"
                               "ALTER TABLE chunks ADD COLUMN extra TEXT; CREATE TABLE more(x);")
            conn.close()

        def garbage():
            with open(db, "wb") as handle:
                handle.write(b"not a database at all" * 500)

        for damage in (old_layout, newer_layout, garbage, lambda: None):
            os.unlink(db)  # also the plain "customer deleted the file" case
            if damage is newer_layout:
                self.ask(op="map")
            damage()
            self.assertEqual(self.ask(query="gia theo tang khi nao dung"), good, damage.__name__)
            self.assertIn("No passage", self.ask(query="dulieucu"))

    def test_S4_S7_many_chats_at_once_do_not_mix_or_lock(self):
        self.tra_lai()
        other = os.path.join(self.base, "Việc nhà")
        for n in range(40):
            self.put(f"wiki/Nhà {n}.md", "vieccuanha lau don [[Nhà 0]]", brain=other)
        replies = []
        gate = threading.Barrier(12)

        def chat(index):
            gate.wait()
            brain, word = ((self.brain, "gia theo tang"), (other, "vieccuanha"))[index % 2]
            for params in ({"query": word}, {"op": "map"}, {"query": word}):
                replies.append((index % 2, nw.run(brain, params, self.state)))

        threads = [threading.Thread(target=chat, args=(n,)) for n in range(12)]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]
        self.assertEqual(len(replies), 36)
        for which, reply in replies:
            self.assertFalse(reply.startswith("ERROR"), reply)
            self.assertNotIn(("Giá theo tầng", "Nhà")[1 - which], reply)


class Privacy(Case):
    def test_S5_L2_16_example_11_brains_never_see_each_other(self):
        self.tra_lai()
        home = os.path.join(self.base, "Việc nhà")
        self.put("wiki/Giá theo tầng.md", "chuyện nhà khác hẳn", brain=home)
        mine = self.ask(query="tui tien")
        cid = passage_ids(mine)[0]
        self.assertIn("No passage", self.ask(brain=home, query="tui tien"))
        self.assertTrue(self.ask(brain=home, op="read", id=cid).startswith("ERROR: no passage has that id"))  # example 11
        self.assertIn("chuyện nhà khác hẳn", self.ask(brain=home, op="read", page="Giá theo tầng"))
        self.assertIn("1 wiki pages, 0 source notes, 0 links", self.ask(brain=home, op="map"))
        self.assertEqual(os.listdir(self.state), ["wiki_recall.db"])  # L2-16: one shared file
        second = os.path.join(self.base, "state-2")
        self.assertEqual(self.ask(state=second, query="tui tien"), mine)  # L2-16: own folder
        self.assertTrue(os.path.isfile(os.path.join(second, "wiki_recall.db")))

    def test_S5_paths_from_the_model_open_nothing_outside_the_two_folders(self):
        self.tra_lai()
        self.put("memory/Bí mật.md", "matkhauket")
        self.put("secret.md", "ngoainao", brain=self.base)
        for page in ("../memory/Bí mật", "memory/Bí mật.md", "wiki/../memory/Bí mật", "../secret", "../../secret.md",
                     os.path.join(self.base, "secret.md"), "C:/Windows/win.ini", "/etc/passwd", "wiki/index"):
            reply = self.ask(op="read", page=page)
            self.assertTrue(reply.startswith("ERROR: no page"), page)
            self.assertNotRegex(reply, "matkhauket|ngoainao|mucluc")


class Contract(Case):
    def test_S6_switch_is_read_at_call_time(self):
        self.tra_lai()
        with mock.patch.dict(os.environ):
            for value in ("0", "false", "no", "off", "OFF", "False", " No "):
                os.environ[nw.ENV_FLAG] = value
                self.assertFalse(nw.is_enabled(), value)
                self.assertTrue(self.ask(query="gia").startswith("ERROR: naota_wiki is turned off"))
            for value in ("1", "true", "yes", "on", "", "2", "disabled"):
                os.environ[nw.ENV_FLAG] = value
                self.assertTrue(nw.is_enabled(), value)
            del os.environ[nw.ENV_FLAG]
            self.assertTrue(nw.is_enabled())
            self.assertIn("passages", self.ask(query="gia"))

    def test_S6_S7_L2_14_name_parameters_description_import_and_dashes(self):
        self.assertEqual(nw.NAME, "naota_wiki")
        self.assertEqual(nw.run.__code__.co_varnames[:nw.run.__code__.co_argcount], ("brain_dir", "params", "state_dir"))  # L2-14: one language, no language switch
        self.assertEqual(sorted(nw.PARAMETERS["properties"]), ["id", "limit", "max_chars", "op", "page", "query", "section"])
        self.assertEqual(nw.PARAMETERS["properties"]["op"]["enum"], ["search", "read", "map"])
        for word in ("instead of", "Read-only", "op=search", "op=read", "op=map", "query", "id", "page", "max_chars"):
            self.assertIn(word, nw.DESCRIPTION)
        self.assertLess(len(nw.DESCRIPTION), 600)
        self.assertEqual((nw.DEFAULT_CHARS, nw.MIN_CHARS, nw.MAX_CHARS), ({"search": 6000, "read": 8000, "map": 1500}, 1500, 24000))
        opened = []
        with mock.patch("builtins.open", side_effect=opened.append), mock.patch("sqlite3.connect", side_effect=opened.append):
            for module in (ws.wt, ws, nw):
                importlib.reload(module)
        self.assertEqual(opened, [])  # S7: loading opens no file and no database
        for name in ("naota_wiki.py", "wiki_store.py", "wiki_text.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as handle:
                self.assertNotRegex(handle.read(), "[\u2013\u2014]", name)


if __name__ == "__main__":
    unittest.main(verbosity=1)
