"""Run: python tests/run.py test_turn_changes.py   (each test name carries its behaviour code)"""
import builtins
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import turn_changes as tc

CHAT = "web:abc"
PATHS = {"loop": "Naota/loops/%s.md", "agent": "agents/%s.md",
         "workflow": "workflows/%s.md", "skill": "skills/%s/SKILL.md"}


def vi(a, b):
    return a


def en(a, b):
    return b


def parse(text):
    """Read the block the way the page does: up to the first '-->', straight JSON."""
    assert text.startswith(tc.MARK), text
    return json.loads(text[len(tc.MARK):text.index("-->")])


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="não ta ")  # accents and a space in the path
        self.addCleanup(shutil.rmtree, self.root, True)

    def path(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def write(self, rel, text="", raw=None):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "wb") as f:
            f.write(raw if raw is not None else text.encode("utf-8"))

    def thing(self, kind, slug, name=None, owner=None, body="x"):
        head = "".join("%s: %s\n" % kv for kv in (("name", name), ("owner_chat", owner)) if kv[1])
        self.write(PATHS[kind] % slug, "---\n" + head + "---\n" + body)

    def reminders(self, rows):
        self.write("Naota/reminders.json", json.dumps({"reminders": rows}, ensure_ascii=False))

    def turn(self, act, chat=CHAT, busy=None):
        before = tc.snapshot(self.root)
        act()
        return tc.changes(self.root, before, chat, busy)


def rem(rid, status="pending", chat=CHAT, text="gọi xưởng", at=1000, **more):
    return dict(id=rid, status=status, chat_id=chat, text=text, created_at=at, **more)


class Finding(Base):
    def test_H1_H6_words_without_disk_change_give_nothing(self):
        # example 2: the skill was written to the wrong place
        got = self.turn(lambda: self.write("Naota/skills/bao-gia/SKILL.md", "---\nname: X\n---\n"))
        self.assertEqual(got, [])
        self.assertEqual(tc.message("b", got, vi), "")

    def test_H2_new_updated_removed_for_four_file_kinds(self):
        for kind in PATHS:
            self.thing(kind, "old")
            self.thing(kind, "gone")

        def act():
            for kind in PATHS:
                self.thing(kind, "fresh")
                self.thing(kind, "old", body="longer body")
                os.remove(self.path(PATHS[kind] % "gone"))
        got = self.turn(act, chat=None)
        acts = {(r["kind"], r["id"]): r["act"] for r in got}
        self.assertEqual([acts[("loop", s)] for s in ("fresh", "old", "gone")], ["new", "updated", "removed"])
        self.assertEqual(len(got), tc.MAX_ROWS)  # 12 changes, capped
        before = tc.snapshot(self.root)
        for kind in ("agent", "workflow", "skill"):
            self.thing(kind, "old", body="third")
            os.remove(self.path(PATHS[kind] % "fresh"))
        self.assertEqual([(r["kind"], r["act"]) for r in tc.changes(self.root, before)],
                         [(k, a) for k in ("agent", "workflow", "skill") for a in ("updated", "removed")])

    def test_H2_reminder_only_new_or_removed(self):
        self.reminders([rem("r1"), rem("r2")])
        got = self.turn(lambda: self.reminders(
            [rem("r1", text="đổi chữ"), rem("r2", "cancelled"), rem("r3", text="mới")]))
        self.assertEqual([(r["id"], r["act"]) for r in got], [("r3", "new"), ("r2", "removed")])

    def test_H3_ran_or_paused_reminder_is_not_removed(self):
        # example 6: the reminder fired while another chat's turn was running
        self.reminders([rem("r1"), rem("r2"), rem("r3", "cancelled")])
        got = self.turn(lambda: self.reminders([rem("r1", "done"), rem("r2", "paused")]), chat="web:zzz")
        self.assertEqual(got, [])  # r3 was already cancelled: purging it is no change

    def test_H3_skill_switched_off_and_on_is_neither_removed_nor_new(self):
        self.thing("skill", "ke-toan", "Kế toán")
        live, off = self.path("skills/ke-toan"), self.path("skills/.disabled/ke-toan")
        os.makedirs(self.path("skills/.disabled"))
        self.assertEqual(self.turn(lambda: os.rename(live, off)), [])
        self.assertEqual(self.turn(lambda: os.rename(off, live)), [])

    def test_H4_H13_ownership_rules_in_order(self):
        asked = []

        def busy(root, moment):
            asked.append((root, moment))
            return True

        def act():
            self.reminders([rem("mine"), rem("other", chat="web:khac"), rem("job", chat="", at=4242),
                            rem("tele", chat=555)])
            self.thing("loop", "cua-toi", owner=CHAT)
            self.thing("loop", "cua-chat-khac", owner='"web:khac"')
            self.thing("agent", "viec-nen")
        got = self.turn(act, busy=busy)  # rule 1 wins even while a job runs
        self.assertEqual([r["id"] for r in got], ["mine", "cua-toi"])
        self.assertIn((self.root, 4242.0), asked)  # reminder birth is created_at
        mtime = os.stat(self.path("agents/viec-nen.md")).st_mtime
        self.assertTrue(any(abs(m - mtime) < 0.001 for _, m in asked))  # file birth is its mtime

    def test_H13_rule3_idle_broken_probe_and_no_chat_id(self):
        def act():
            self.reminders([rem("a", chat=""), rem("b", chat="tg:7"), rem("c", chat="web:khac")])
        broken = mock.Mock(side_effect=RuntimeError("probe down"))
        self.assertEqual([r["id"] for r in self.turn(act, busy=lambda r, m: False)], ["a", "b"])
        self.reminders([])
        self.assertEqual([r["id"] for r in self.turn(act, busy=broken)], ["a", "b"])
        self.reminders([])
        self.assertEqual([r["id"] for r in self.turn(act, chat=None)], ["a", "b", "c"])  # only rule 3 left
        self.reminders([])
        self.assertEqual(self.turn(act, chat=None, busy=lambda r, m: True), [])  # example 3

    def test_H5_H17_title_from_file_without_quotes_else_slug(self):
        def act():
            self.thing("skill", "bao-gia", '"Soạn báo giá"')
            self.thing("agent", "vy", "'Vy lễ tân'")
            self.write("agents/tho.md", "no leading block\nname: Sai\n")
            self.reminders([rem("r1", label="Nhãn", text="chữ"), rem("r2", text="gọi xưởng"), rem("r3", text="")])
        titles = {r["id"]: r["title"] for r in self.turn(act)}
        self.assertEqual(titles, {"r1": "Nhãn", "r2": "gọi xưởng", "r3": "r3", "vy": "Vy lễ tân",
                                  "tho": "tho", "bao-gia": "Soạn báo giá"})

    def test_H6_H16_order_and_six_row_ceiling(self):
        self.thing("loop", "z-cu")
        self.reminders([rem("r0")])

        def act():
            os.remove(self.path("Naota/loops/z-cu.md"))
            self.reminders([rem("r1")])
            self.thing("skill", "s1"), self.thing("workflow", "w1"), self.thing("agent", "a1")
            self.thing("loop", "l1")
        got = self.turn(act)
        self.assertEqual([r["id"] for r in got], ["r1", "r0", "l1", "z-cu", "a1", "w1"])  # 7th dropped
        self.assertEqual(len(tc.changes(self.root, tc.snapshot(self.root))), 0)

    def test_H16_reminders_keep_file_order(self):
        got = self.turn(lambda: self.reminders([rem("r_z"), rem("r_a")]))
        self.assertEqual([r["id"] for r in got], ["r_z", "r_a"])
        self.reminders([rem("z"), rem("m"), rem("a")])  # removed: order of the "before" picture
        got = self.turn(lambda: self.reminders([rem("a", "cancelled"), rem("n"), rem("z", "cancelled")]))
        self.assertEqual([r["id"] for r in got], ["n", "z", "m", "a"])

    def test_H7_damaged_files_and_missing_folders_do_not_stop_the_turn(self):
        self.assertEqual(self.turn(lambda: None), [])  # empty brain, no folder at all

        def act():
            self.write("agents/hong.md", raw=b"---\nname: \xff\xfe\x00\n")
            self.write("skills/khong-phai-ky-nang/readme.txt", "x")
            self.write("workflows/ghi-chu.txt", "x")
            self.write("agents/.an.md", "---\nname: Ẩn\n---\n")  # dot entries do not count
        self.assertEqual([r["id"] for r in self.turn(act)], ["hong"])
        self.write("Naota/loops", "a file where a folder should be")
        self.assertEqual(self.turn(lambda: self.thing("agent", "moi")), [dict(kind="agent", id="moi", title="moi", act="new")])

    def test_H7_folder_gone_afterwards_is_not_a_mass_removal(self):
        for n in range(3):
            self.thing("skill", "s%d" % n)
        self.assertEqual(self.turn(lambda: shutil.rmtree(self.path("skills"))), [])

    def test_H8_snapshot_reads_one_file_even_with_300_skills(self):
        for n in range(300):
            self.thing("skill", "ky-nang-%03d" % n, "Kỹ năng %d" % n)
        self.thing("agent", "vy", "Vy lễ tân")
        self.reminders([rem("r%d" % n, "done") for n in range(2000)])
        with mock.patch.object(builtins, "open", wraps=open) as opened, \
                mock.patch.object(os, "stat", wraps=os.stat) as stats, \
                mock.patch.object(os, "scandir", wraps=os.scandir) as lists:
            before = tc.snapshot(self.root)
            self.assertEqual(opened.call_count, 1)  # imposed: only the reminder file
            self.assertEqual(stats.call_count, 300)  # one stat per skill, nothing else
            self.assertLessEqual(lists.call_count, 8)  # four folders and their .disabled
        self.thing("agent", "vy", "Vy lễ tân", body="sửa lời chào")  # example 4
        with mock.patch.object(builtins, "open", wraps=open) as opened:
            got = tc.changes(self.root, before, CHAT)
            self.assertEqual(opened.call_count, 2)  # reminders plus the one changed file
        self.assertEqual(got, [dict(kind="agent", id="vy", title="Vy lễ tân", act="updated")])

    def test_H12_empty_before_gives_empty_list(self):
        self.reminders([rem("r1")])
        self.thing("agent", "a")
        for before in (None, {}, [], "x"):
            self.assertEqual(tc.changes(self.root, before, CHAT), [])

    def test_H14_removed_titles(self):
        self.reminders([rem("r1", text="gọi xưởng"), rem("r2", text="họp", chat="web:khac"),
                        rem("r3", text="thuế", chat="web:khac"), rem("r4", text="lương", chat="tg:1")])
        self.thing("agent", "vy", "Vy lễ tân")

        def act():
            self.reminders([rem("r3", "cancelled", chat="web:khac"), rem("r4", "cancelled", chat="tg:1", text="đã đổi")])
            os.remove(self.path("agents/vy.md"))
        got = [(r["id"], r["title"], r["act"]) for r in self.turn(act)]
        self.assertEqual(got, [("r1", "gọi xưởng", "removed"), ("r2", "họp", "removed"),
                               ("r4", "lương", "removed"), ("vy", "vy", "removed")])

    def test_H14_only_a_living_reminder_can_be_removed(self):
        full = [rem("d%d" % n, "done", chat="web:khac") for n in range(500)]  # a full book drops its oldest
        mixed = [rem(s, s) for s in ("pending", "paused", "done", "failed", "cancelled", "chữ lạ")]
        gone = [("pending", "removed"), ("paused", "removed")]
        for old, new, want in ((full, full[1:] + [rem("moi")], [("moi", "new")]), (mixed, [], gone),
                               (mixed, [dict(r, status="cancelled") for r in mixed], gone)):
            self.reminders(old)
            got = self.turn(lambda: self.reminders(new))
            self.assertEqual([(r["id"], r["act"]) for r in got], want)

    def test_H15_unreadable_reminder_file_concludes_nothing(self):
        self.reminders([rem("r1"), rem("r2")])
        for raw in (b'{"reminders": [{"id": "r1"', b'{"reminders": {}}', b"[]"):
            def act():
                self.write("Naota/reminders.json", raw=raw)
                self.thing("agent", "moi")
            self.assertEqual([r["id"] for r in self.turn(act)], ["moi"])
            os.remove(self.path("agents/moi.md"))
            self.reminders([rem("r1"), rem("r2")])
        self.assertEqual(self.turn(lambda: os.remove(self.path("Naota/reminders.json"))), [])
        self.write("Naota/reminders.json", raw=b"\x00half")  # unreadable before, fine after
        self.assertEqual(self.turn(lambda: self.reminders([rem("r9")])), [])

    def test_H15_non_table_entries_are_skipped(self):
        got = self.turn(lambda: self.reminders(["text", 7, None, [], {"status": "pending"}, rem("ok")]))
        self.assertEqual([r["id"] for r in got], ["ok"])

    def test_old_data_files_written_by_earlier_versions_are_read(self):
        # Built by hand from section 3: BOM, CRLF, extra keys, numeric id, no chat_id.
        def act():
            self.write("Naota/reminders.json", raw=("\ufeff" + '{"version": 1, "reminders": [\r\n'
                       '{"id": 17, "status": "pending", "label": "", "text": "Nhắc đóng thuế",'
                       ' "created_at": 1790000000, "cron": "0 7 * * 1", "muc_quyen": "full"}]}').encode("utf-8"))
            self.write("Naota/loops/quet ton.md", raw=("\ufeff---\r\nmode: full\r\nenabled: false\r\n"
                       "steps:\r\n  name: bước con\r\nowner_chat: web:abc\r\nname: 'Quét tồn'\r\n---\r\n"
                       "# Việc\r\nname: thân bài\r\n").encode("utf-8"))
        self.assertEqual(self.turn(act, busy=lambda r, m: m == 1790000000), [dict(kind="loop", id="quet ton", title="Quét tồn", act="new")])
        self.reminders([])
        self.assertEqual(self.turn(act)[0], dict(kind="reminder", id="17", title="Nhắc đóng thuế", act="new"))


def row(kind="reminder", ident="r1", title="gọi xưởng", act="new"):
    return dict(kind=kind, id=ident, title=title, act=act)


class Writing(unittest.TestCase):
    def test_H9_contract_block_shape(self):
        text = tc.message("não chính", [row()], vi)
        self.assertTrue(text.startswith("<!-- NAOTA_DOI: {"))
        block = text.split("\n")[0]
        self.assertTrue(block.endswith("} -->"))
        self.assertEqual(block, tc.block("não chính", [row()]))  # rebuilt the same after a reload
        self.assertIn('"title": "gọi xưởng"', block)  # Vietnamese kept as typed
        data = parse(text)
        self.assertEqual(list(data), ["brain", "items"])
        self.assertEqual(data, {"brain": "não chính", "items": [row()]})
        self.assertEqual(list(data["items"][0]), ["kind", "id", "title", "act"])

    def test_contract_every_kind_and_act_is_written(self):
        items = [row(k, "x", "T", a) for k, a in zip(tc.KINDS, tc.ACTS + ("new", "removed"))]
        self.assertEqual(parse(tc.block("b", items))["items"], items)
        self.assertEqual(tc.KINDS, ("reminder", "loop", "agent", "workflow", "skill"))
        self.assertEqual(tc.ACTS, ("new", "updated", "removed"))

    def test_H10_H19_every_kind_and_act_in_both_languages(self):
        verbs = {"new": ("Đã tạo", "Created"), "updated": ("Đã sửa", "Edited"), "removed": ("Đã gỡ", "Removed")}
        nouns = {"reminder": ("lịch", "schedule"), "loop": ("việc lặp", "loop"), "agent": ("cộng sự", "assistant"),
                 "workflow": ("quy trình", "workflow"), "skill": ("kỹ năng", "skill")}
        for kind, noun in nouns.items():
            for act, verb in verbs.items():
                for side, pick in enumerate((vi, en)):
                    self.assertEqual(tc.plain([row(kind, "x", "Tên", act)], pick), verb[side] + " " + noun[side] + ": Tên")

    def test_H19_three_changes_one_exact_line(self):
        items = [row(), row("agent", "vy", "Vy lễ tân", "updated"), row("skill", "viet-email", "viet-email", "removed")]
        self.assertEqual(tc.plain(items, vi), "Đã tạo lịch: gọi xưởng \u00b7 Đã sửa cộng sự: Vy lễ tân \u00b7 Đã gỡ kỹ năng: viet-email")
        self.assertEqual(tc.plain(items, en), "Created schedule: gọi xưởng \u00b7 Edited assistant: Vy lễ tân \u00b7 Removed skill: viet-email")
        self.assertEqual(tc.message("b", items, en), tc.block("b", items) + "\n" + tc.plain(items, en))
        self.assertEqual(tc.plain([], vi), "")

    def test_H19_name_kept_verbatim(self):
        for name in ('gọi "xưởng" (gấp)', '"cả câu"', "dòng 1\ndòng  2", " lề --> "):
            self.assertEqual(tc.plain([row(title=name)], vi), "Đã tạo lịch: " + name)

    def test_H11_H20_odd_text_cannot_break_the_block(self):
        # example 5
        odd = 'xong --> rồi <!-- NAOTA_DOI: {"a": 1} --> </script> "nháy" \\ \n dòng 2 --!>'
        text = tc.message("b<>", [row(title=odd, ident="id-->x")], vi)
        block = text.split("\n")[0]
        self.assertEqual(block.count("-->"), 1)
        self.assertEqual(block.count("<"), 1)  # only the opening marker
        self.assertEqual(parse(text), {"brain": "b<>", "items": [row(title=odd, ident="id-->x")]})
        tc.message("b", [row(title="vỡ \ud800 đôi")], vi).encode("utf-8")  # lone surrogate must not raise

    def test_H18_caller_edited_rows(self):
        long = "ă" * 121
        items = parse(tc.block("b", [row(act="deleted"), row(act=None), row(title=long), row(title=long[:120]),
                                     row("skill", long, "T"), row("skill", long[:120], "T")]))["items"]
        self.assertEqual([i["act"] for i in items[:2]], ["updated", "updated"])
        self.assertEqual((items[2]["title"], items[3]["title"]), (long[:120], long[:120]))
        self.assertEqual((items[4]["id"], items[4]["act"]), (long[:120], "updated"))  # cut id: no undo
        self.assertEqual((items[5]["id"], items[5]["act"]), (long[:120], "new"))
        self.assertEqual(tc.plain([row("agent", "vy", "  ")], vi), "Đã tạo cộng sự: vy")
        self.assertEqual(tc.plain([row("agent", "vy", "Vy (claude-fable-5-2)")], vi), "Đã tạo cộng sự: Vy (claude-fable-5-2)")

    def test_contract_six_rows_at_most_when_writing(self):
        many = [row(ident="r%d" % n) for n in range(7)]
        self.assertEqual(len(parse(tc.block("b", many[:6]))["items"]), 6)
        self.assertEqual([i["id"] for i in parse(tc.block("b", many))["items"]], ["r%d" % n for n in range(6)])
        self.assertEqual(tc.plain(many, vi).count(" \u00b7 "), 5)

    def test_H21_rows_of_other_units_are_not_written(self):
        mixed = [row("chat_project", "p1", "Dự án"), "junk", None, row()]
        self.assertEqual(parse(tc.block("b", mixed))["items"], [row()])
        self.assertEqual(tc.message("b", [row("chat_project", "p1", "Dự án")], vi), "")
        self.assertEqual(tc.message("b", None, vi), "")


if __name__ == "__main__":
    unittest.main(verbosity=1)
