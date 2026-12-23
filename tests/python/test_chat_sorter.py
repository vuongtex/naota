"""Behaviour tests for chat_sorter. Run: python tests/run.py chat_sorter

Each test names the behaviours of the spec it covers (H1..H31, "ca loi", "rieng tu").
Only the public interface and the two contract files are used.
"""
from _paths import ROOT  # noqa: F401  (puts server/ on the path)
import copy
import json
import random
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from pathlib import Path

from chat_sorter import ChatSorter, Ports

LOG = "project_assign_log.jsonl"
SEEN = "project_match_seen.json"


class Store:
    """In-memory stand-in for the app, with switches to make parts of it fail."""

    def __init__(self, auto=True):
        self.projects, self.chats, self.messages = {}, {}, {}
        self.settings = {"chat": {"auto_project": auto}}
        self._temp = tempfile.TemporaryDirectory(prefix="sorter-", ignore_cleanup_errors=True)
        self.folder = Path(self._temp.name)
        self.calls = []
        self.fail = set()
        self.save_ok = True
        self.english = False
        self.first = False
        self.before_place = None
        self.clock = 0

    # -- content --
    def project(self, pid, name, brain="tiem", **more):
        self.projects[pid] = {"id": pid, "name": name, "brain": brain, "instructions": "",
                              "notes": [], "files": [], "links": [], "repos": [], **more}

    def chat(self, cid, title="", *said, brain="tiem", project="", **more):
        self.clock += 1
        self.messages[cid] = [{"role": "user", "content": t} for t in said]
        self.chats[cid] = {"id": cid, "title": title, "brain": brain, "project_id": project,
                           "msg_count": len(said), "channel": "web", "updated_at": time.time() + self.clock,
                           "preview": (said[0] if said else "")[:80], **more}

    def say(self, cid, text, role="user"):
        self.messages[cid].append({"role": role, "content": text})
        self.chats[cid]["msg_count"] += 1

    # -- ports --
    def _hit(self, name, arg=None):
        self.calls.append((name, arg))
        if name in self.fail or (name, arg) in self.fail:
            raise OSError(name)

    def list_projects(self):
        self._hit("list_projects")
        return [{k: p[k] for k in ("id", "name", "brain")} for p in self.projects.values()]

    def get_project(self, pid):
        self._hit("get_project", pid)
        return copy.deepcopy(self.projects.get(pid))

    def list_chats(self, limit=100, project_id=None, unfiled=False, brain=None):
        self._hit("list_chats", project_id)
        rows = [c for c in self.chats.values()
                if (not project_id or c["project_id"] == project_id)
                and (not unfiled or not c["project_id"])
                and (brain is None or c["brain"] == brain)]
        rows.sort(key=lambda c: -c["updated_at"])
        return [dict(r) for r in rows[:limit]]

    def get_chat(self, cid):
        self._hit("get_chat", cid)
        return dict(self.chats[cid]) if cid in self.chats else None

    def get_messages(self, cid):
        self._hit("get_messages", cid)
        return list(self.messages[cid])

    def first_messages(self, cid, limit):
        return [m for m in self.messages[cid] if m["role"] == "user"][:limit]

    def set_project(self, cid, pid):
        self._hit("set_project", cid)
        if not self.save_ok:
            return False
        self.chats.setdefault(cid, {"id": cid, "brain": "", "title": ""})["project_id"] = pid
        return True

    def place_if_unfiled(self, cid, pid):
        if self.before_place:
            self.before_place()
        self._hit("place", cid)
        if not self.save_ok or self.chats[cid]["project_id"]:
            return False
        self.chats[cid]["project_id"] = pid
        return True

    @staticmethod
    def same_brain(stored, brain):
        return bool(stored) and stored.lower().rsplit("/", 1)[-1] == brain.lower().rsplit("/", 1)[-1]

    def sorter(self, atomic=True):
        return ChatSorter(Ports(
            list_projects=self.list_projects, get_project=self.get_project, list_chats=self.list_chats,
            get_chat=self.get_chat, get_messages=self.get_messages, set_project=self.set_project,
            same_brain=self.same_brain, read_settings=lambda: self.settings,
            state_dir=lambda: self.folder, pick_text=lambda vi, en: en if self.english else vi,
            place_if_unfiled=self.place_if_unfiled if atomic else None,
            first_messages=self.first_messages if self.first else None))

    def log(self):
        path = self.folder / LOG
        return [json.loads(x) for x in path.read_text("utf-8").splitlines()] if path.exists() else []

    def seen(self):
        path = self.folder / SEEN
        return json.loads(path.read_text("utf-8")) if path.exists() else {}


def shop():
    s = Store()
    s.project("cafe", "Cà phê Gió Đồi", instructions="Rang và bán cà phê hạt cho quán. Khách hàng là chủ quán.",
              notes=[{"text": "robusta honey", "kind": "term", "source": "owner"}])
    s.project("studio", "Studio Mây", instructions="Chụp ảnh cưới và ảnh gia đình. Khách hàng đặt lịch trước.",
              files=[{"name": "bang-gia-anh-cuoi.pdf", "path": "x/bang-gia-anh-cuoi.pdf", "description": ""}])
    s.project("club", "English Club", instructions="Weekly speaking class for beginners. Worksheets and homework.")
    s.project("tax", "Thuế 2026")
    s.chat("t1", "Kê khai thuế quý 1", "Kê khai thuế quý 1 thế nào", project="tax")
    s.chat("t2", "Hoá đơn điện tử bị sai", "Hoá đơn điện tử bị sai thì làm sao", project="tax")
    s.chat("t3", "Thuế khoán hộ kinh doanh", "Thuế khoán hộ kinh doanh tính sao", project="tax")
    return s


def judge(store, title, *said):
    """(level, project) for one new chat, through the read-only list."""
    store.chat("probe", title, *said)
    rows = [r for r in store.sorter().suggest("tiem", limit=50) if r.chat_id == "probe"]
    del store.chats["probe"]
    return (rows[0].level, rows[0].project_id) if rows else (None, None)


CAFE_CHAT = ("Lịch rang Gió Đồi tuần này", "Lên lịch rang robusta honey cho 3 quán")
OPEN, CLOSE = "<!-- NAOTA_DOI: ", " -->"


def block_of(notice):
    assert notice.block.startswith(OPEN) and notice.block.endswith(CLOSE), notice.block
    inner = notice.block[len(OPEN):-len(CLOSE)]
    assert "-->" not in inner and "\n" not in inner
    return json.loads(inner)


class OnRequest(unittest.TestCase):
    def test_file_and_previous_place(self):  # H1, H5
        s = shop()
        s.chat("c", "x", "y")
        out = s.sorter().file_chat("c", "cafe", "tiem", by="assistant", reason="chủ bảo")
        self.assertTrue(out.ok and out.changed)
        self.assertEqual((out.code, out.previous_id, out.project_name), ("filed", "", "Cà phê Gió Đồi"))
        self.assertEqual(s.chats["c"]["project_id"], "cafe")
        row, = s.log()
        self.assertEqual(set(row), {"at", "session_id", "from", "to", "by", "reason"})
        self.assertIs(type(row["at"]), int)
        self.assertEqual([row[k] for k in ("session_id", "from", "to", "by", "reason")],
                         ["c", "", "cafe", "assistant", "chủ bảo"])

    def test_move_needs_consent(self):  # H2, H5, example 11
        s = shop()
        s.chat("c", "x", "y", project="club")
        out = s.sorter().file_chat("c", "studio", "tiem")
        self.assertEqual((out.ok, out.code, out.previous_id, out.previous_name),
                         (False, "in_other_project", "club", "English Club"))
        self.assertEqual((s.chats["c"]["project_id"], s.log()), ("club", []))
        out = s.sorter().file_chat("c", "studio", "tiem", move=True)
        self.assertEqual((out.code, out.previous_id), ("filed", "club"))
        self.assertEqual([(r["from"], r["to"], r["by"]) for r in s.log()], [("club", "studio", "owner")])

    def test_unfile_and_stay_out(self):  # H2, H3
        s = shop()
        s.chat("c", *CAFE_CHAT, project="cafe")
        out = s.sorter().unfile_chat("c", "tiem")
        self.assertEqual((out.code, out.previous_id, out.previous_name), ("unfiled", "cafe", "Cà phê Gió Đồi"))
        s.say("c", "robusta honey Gió Đồi nữa nhé")
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))
        self.assertEqual(s.chats["c"]["project_id"], "")

    def test_drag_out_in_interface(self):  # H3
        s = shop()
        s.chat("c", *CAFE_CHAT)
        s.sorter().owner_touched("c")
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))

    def test_nothing_to_change(self):  # H4
        s = shop()
        s.chat("c", "x", "y", project="cafe")
        s.chat("d", "x", "y")
        for out in (s.sorter().file_chat("c", "cafe", "tiem"), s.sorter().unfile_chat("d", "tiem")):
            self.assertEqual((out.ok, out.changed, out.code), (True, False, "unchanged"))
        self.assertEqual(s.log(), [])

    def test_target_must_exist_here(self):  # H6, rieng tu
        s = shop()
        s.project("secret", "Bí mật", brain="nha")
        s.chat("c", "x", "y")
        for pid in ("ghost", "", None, "secret"):
            out = s.sorter().file_chat("c", pid, "tiem")
            self.assertEqual(out.code, "no_project")
            self.assertNotIn("Bí mật", repr(out))
        self.assertEqual((len(s.projects), s.chats["c"]["project_id"], s.log()), (5, "", []))

    def test_refusals_are_distinct(self):  # ca loi: khong co chat, khac bo nao, khong luu duoc
        s = shop()
        s.chat("h", "x", "y", brain="nha")
        s.chat("c", "x", "y")
        sorter = s.sorter()
        for cid in ("ghost", "", None, "  "):
            self.assertEqual(sorter.file_chat(cid, "cafe", "tiem").code, "no_chat")
            self.assertEqual(sorter.unfile_chat(cid, "tiem").code, "no_chat")
        self.assertNotIn("ghost", s.chats)
        self.assertEqual(sorter.file_chat("h", "cafe", "tiem").code, "other_brain")
        self.assertEqual(sorter.unfile_chat("h", "tiem").code, "other_brain")
        s.save_ok = False
        self.assertEqual(sorter.file_chat("c", "cafe", "tiem").code, "not_saved")
        s.save_ok, s.fail = True, {"place", "set_project"}
        self.assertEqual(sorter.file_chat("c", "cafe", "tiem").code, "not_saved")
        self.assertEqual(s.log(), [])

    def test_brain_spelling(self):  # muc 2: ask, never compare names
        s = shop()
        s.chat("c", "x", "y", brain="/data/Tiem")
        self.assertTrue(s.sorter().file_chat("c", "cafe", "tiem").ok)

    def test_log_failure_is_not_a_filing_failure(self):  # ca loi: nhat ky
        s = shop()
        (s.folder / LOG).mkdir()
        s.chat("c", "x", "y")
        self.assertTrue(s.sorter().file_chat("c", "cafe", "tiem").ok)

    def test_log_is_append_only_and_short(self):  # H5, rieng tu
        s = shop()
        old = '{"at":1,"session_id":"z","from":"","to":"q","by":"auto","reason":""}\n{"at":2,"sess'
        (s.folder / LOG).write_bytes(old.encode())
        s.chat("c", "x", "y")
        s.sorter().file_chat("c", "cafe", "tiem", by="robot", reason="dài\n" * 500)
        text = (s.folder / LOG).read_bytes().decode("utf-8")
        self.assertTrue(text.startswith(old))
        last = json.loads(text.splitlines()[-1])
        self.assertEqual(last["by"], "owner")
        self.assertLessEqual(len(last["reason"]), 244)


class AfterTurn(unittest.TestCase):
    def test_switch(self):  # H7
        for settings in ({}, None, {"chat": None}, {"chat": {}}, *(
                {"chat": {"auto_project": v}} for v in (False, 1, "true", "yes", None, [1]))):
            s = shop()
            s.settings = settings
            s.chat("c", *CAFE_CHAT)
            self.assertFalse(s.sorter().auto_enabled())
            self.assertIsNone(s.sorter().after_turn("c", "tiem"))
            self.assertEqual((s.calls, list(s.folder.iterdir())), ([], []))
        self.assertTrue(shop().sorter().auto_enabled())

    def test_sure_is_filed(self):  # H8, H13, example 1, khoi an
        for atomic in (True, False):
            s = shop()
            s.chat("c", *CAFE_CHAT)
            note = s.sorter(atomic).after_turn("c", "tiem", "KEY")
            self.assertEqual((note.act, s.chats["c"]["project_id"]), ("moved", "cafe"))
            self.assertEqual(block_of(note), {"brain": "KEY", "items": [
                {"kind": "chat_project", "id": "c", "pid": "cafe", "title": "Cà phê Gió Đồi", "act": "moved"}]})
            row, = s.log()
            self.assertEqual((row["by"], row["from"], row["to"]), ("auto", "", "cafe"))
            self.assertIn("robusta honey", row["reason"])
            self.assertIs(type(s.seen()["c"]), int)

    def test_maybe_is_suggested(self):  # H9, H11, H13, example 5
        s = shop()
        s.chat("c", "Homework ideas", "Any fun homework for kids?")
        note = s.sorter().after_turn("c", "tiem")
        self.assertEqual((note.act, note.project_id, s.chats["c"]["project_id"]), ("suggest", "club", ""))
        self.assertEqual(block_of(note)["items"][0]["act"], "suggest")
        self.assertEqual(s.log(), [])
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))

    def test_sentences(self):  # H13
        texts = set()
        for english in (False, True):
            for said in (CAFE_CHAT, ("", "robusta honey")):
                s = shop()
                s.english = english
                s.chat("c", *said)
                text = s.sorter().after_turn("c", "tiem").text
                self.assertIn("Cà phê Gió Đồi", text)
                texts.add(text)
        self.assertEqual(len(texts), 4)

    def test_silent_then_clear(self):  # H10, example 13
        s = shop()
        s.chat("c", "", "hi")
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))
        self.assertEqual(s.seen(), {})
        s.say("c", "Hello! Robusta honey Gió Đồi?", role="assistant")
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))
        s.say("c", "help me plan English Club speaking homework")
        self.assertEqual(s.sorter().after_turn("c", "tiem").project_id, "club")

    def test_undo_is_final(self):  # H11, example 10
        s = shop()
        s.chat("c", *CAFE_CHAT)
        self.assertIsNotNone(s.sorter().after_turn("c", "tiem"))
        s.chats["c"]["project_id"] = ""          # the button writes straight to the store
        for _ in range(3):
            s.say("c", "robusta honey Gió Đồi")
            self.assertIsNone(s.sorter().after_turn("c", "tiem"))  # a new sorter is a restart
        self.assertEqual(s.chats["c"]["project_id"], "")

    def test_filed_chat_is_left_alone(self):  # H12
        s = shop()
        s.chat("c", *CAFE_CHAT, project="studio")
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))
        self.assertEqual((s.chats["c"]["project_id"], s.seen()), ("studio", {}))

    def test_other_brain_or_missing(self):  # rieng tu, ca loi, example 14
        s = shop()
        s.chat("h", *CAFE_CHAT, brain="nha")
        self.assertIsNone(s.sorter().after_turn("h", "tiem"))
        self.assertIsNone(s.sorter().after_turn("h", "nha"))     # that brain has no project
        self.assertIsNone(s.sorter().after_turn("ghost", "tiem"))
        self.assertIsNone(s.sorter().after_turn("", "tiem"))
        self.assertNotIn("ghost", s.chats)

    def test_save_failure_can_retry(self):  # ca loi: luu khong duoc
        s = shop()
        s.chat("c", *CAFE_CHAT)
        s.save_ok = False
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))
        self.assertEqual((s.log(), s.seen()), ([], {}))
        s.save_ok = True
        self.assertEqual(s.sorter().after_turn("c", "tiem").act, "moved")

    def test_owner_wins_race(self):  # ca loi: chu tu keo giua chung
        s = shop()
        s.chat("c", *CAFE_CHAT)
        s.before_place = lambda: s.chats["c"].update(project_id="studio")
        self.assertIsNone(s.sorter().after_turn("c", "tiem"))
        self.assertEqual((s.chats["c"]["project_id"], s.log()), ("studio", []))

    def test_owner_wins_race_on_request(self):  # H2 with a drag in between
        s = shop()
        s.chat("c", "x", "y")
        s.before_place = lambda: s.chats["c"].update(project_id="studio")
        self.assertEqual(s.sorter().file_chat("c", "cafe", "tiem").code, "in_other_project")

    def test_odd_seen_book(self):  # H11, ca loi: so hong
        cases = {b"": "moved", b"{": "moved", b"[1,2]": "moved", b"null": "moved", b"\xff\xfe": "moved",
                 b'{"c": 1700000000}': None, b'\xef\xbb\xbf{"c": 1}': None,
                 b'{"z": [], "y": {"a": 1}, "c": "x"}': None, b'{"c": null}': None,
                 b'{"a": 1, "c": 1700000000, "d": 17': None}
        for raw, act in cases.items():
            s = shop()
            (s.folder / SEEN).write_bytes(raw)
            s.chat("c", *CAFE_CHAT)
            note = s.sorter().after_turn("c", "tiem")
            self.assertEqual(note and note.act, act, raw)
            if note:
                self.assertIn("c", s.seen())

    def test_seen_book_cannot_be_written(self):  # ca loi: van phai thay dong bao
        s = shop()
        (s.folder / SEEN).mkdir()
        s.chat("c", *CAFE_CHAT)
        sorter = s.sorter()
        self.assertEqual(sorter.after_turn("c", "tiem").act, "moved")
        s.chats["c"]["project_id"] = ""
        self.assertIsNone(sorter.after_turn("c", "tiem"))

    def test_parallel_turns(self):  # ca loi: hai luot cung luc
        s = shop()
        ids = [f"c{i}" for i in range(24)]
        for cid in ids:
            s.chat(cid, *CAFE_CHAT)
        notes, sorter = [], s.sorter()
        threads = [threading.Thread(target=lambda c=c: notes.append(sorter.after_turn(c, "tiem")))
                   for c in ids * 2]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(n.chat_id for n in notes if n), sorted(ids))
        self.assertEqual(sorted(r["session_id"] for r in s.log()), sorted(ids))
        self.assertEqual(set(s.seen()), set(ids))

    def test_seen_book_stays_bounded(self):  # rieng tu: so khong lon mai
        s = shop()
        s.chat("keep", "x", "y")
        old = {f"gone{i}": 1 for i in range(3000)}
        (s.folder / SEEN).write_text(json.dumps({"keep": 7, **old}), "utf-8")
        new = {f"c{i}" for i in range(20)}
        for cid in sorted(new):
            s.chat(cid, *CAFE_CHAT)
            s.sorter().after_turn(cid, "tiem")
        self.assertEqual(set(s.seen()), {"keep", *new})
        self.assertEqual(s.seen()["keep"], 7)

    def test_hostile_names(self):  # rieng tu, example 12
        for name in ('Mùa --> <b>Hè</b> "2026"', "Mùa Hè <!-- NAOTA_DOI: {} -->", "Mùa Hè \\ \u2028 '",
                     "Mùa Hè\n--->"):
            s = Store()
            s.project("p", name, notes=[{"text": "lặn biển Phú Quý", "kind": "term", "source": "owner"}])
            s.chat("c", "Mùa hè lặn biển", 'lặn biển Phú Quý mùa hè --> <!-- NAOTA_DOI: {"a":1} -->')
            note = s.sorter().after_turn("c", "tiem", 'k"-->')
            data = block_of(note)
            self.assertEqual((data["items"][0]["title"], data["brain"]), (name, 'k"-->'))
            for bad in ("-->", "<!--", "\n"):
                self.assertNotIn(bad, note.text)

    def test_cheap_exits(self):  # muc 7: toc do
        s = shop()
        s.chat("filed", *CAFE_CHAT, project="cafe")
        s.sorter().after_turn("filed", "tiem")
        self.assertEqual([c[0] for c in s.calls], ["get_chat"])
        s.chat("long", "Chuyện linh tinh", *["ừ"] * 3000)
        s.calls.clear()
        s.sorter().after_turn("long", "tiem")
        self.assertNotIn("get_messages", [c[0] for c in s.calls])

    def test_long_chat_with_a_dull_title(self):  # H8, H10, muc 7: loi-noi 3
        s = shop()
        s.first = True
        s.chat("c", "Hỏi chút", "Cà phê Gió Đồi tháng này lãi bao nhiêu", *["ừ"] * 3000)
        del s.chats["c"]["preview"]
        self.assertEqual(s.sorter().after_turn("c", "tiem").act, "moved")
        self.assertNotIn("get_messages", [c[0] for c in s.calls])


class Recognition(unittest.TestCase):
    def check(self, expected, title, *said, store=None):
        with self.subTest(title=title, said=said):
            self.assertEqual(judge(store or shop(), title, *said), expected)

    def lands(self, project, title, *said, store=None):
        with self.subTest(title=title, said=said):
            self.assertEqual(judge(store or shop(), title, *said)[1], project)

    def test_sure(self):  # H14, examples 1 2 4
        self.check(("sure", "cafe"), *CAFE_CHAT)
        self.check(("sure", "club"), "Make a worksheet",
                   "Create a speaking worksheet for my beginners class, English Club week 6")
        self.check(("sure", "cafe"), "", "Cà phê Gió Đồi tháng này lãi bao nhiêu")
        self.check(("sure", "studio"), "", "Studio Mây cần bài đăng ảnh cưới ngoài trời")
        self.lands("cafe", "", "gio doi con bao nhieu ky robusta honey")

    def test_maybe(self):  # H15, H19, examples 5 6
        self.check(("maybe", "club"), "Homework ideas", "Any fun homework for kids?")
        self.lands("tax", "Nộp tờ khai quý 2", "Kê khai thuế quý 2 cho hộ kinh doanh cần giấy tờ gì")

    def test_no_fit(self):  # H10, H16, examples 3 8
        for title, *said in (
                ("Trả lời khách hàng", "Viết giúp câu xin lỗi khách hàng vì trễ hẹn"),
                ("What time is it in Tokyo?", "What time is it in Tokyo?"),
                ("", "hi"), ("", ""), ("Chat mới", "alo"), ("", "?!"),
                ("", "Hôm nay thời tiết Hà Nội thế nào"),
                ("Lịch nghỉ lễ", "Năm nay nghỉ lễ mấy ngày, gia đình đi chơi đâu"),
                ("", "Viết bài đăng Facebook bán hàng cho khách hàng mới"),
                ("", "Báo cáo doanh thu tuần này so với tuần trước"),
                ("", "Dịch giúp email này sang tiếng Anh"),
                ("", "Fix this python error in my code"),
                ("", "Đặt vé máy bay đi Đà Nẵng cho hai người"),
                ("", "Tính lương nhân viên tháng này"),
                ("Quán ăn ngon", "Tìm quán ăn ngon gần nhà"),
                ("", "Nấu phở bò cần nguyên liệu gì")):
            self.check((None, None), title, *said)

    def test_two_projects_or_everyone(self):  # H17, example 7
        self.assertNotEqual(judge(shop(), "Ảnh cưới ở Gió Đồi",
                                  "Studio Mây chụp ảnh cưới tại quán cà phê Gió Đồi được không")[0], "sure")
        s = shop()
        for p in s.projects.values():
            p["instructions"] += " Mã đối soát vận đơn GHTK mỗi tối."
        self.check((None, None), "Đối soát vận đơn", "Đối soát vận đơn GHTK mỗi tối", store=s)
        twins = Store()
        twins.project("a", "Vườn Lan Hồ Điệp")
        twins.project("b", "Vườn Lan Hồ Điệp")
        self.assertNotEqual(judge(twins, "", "Vườn Lan Hồ Điệp tưới mấy lần")[0], "sure")

    def test_terms(self):  # H18
        for term, said in (("SPX", "đơn spx hôm nay tới chưa"), ("K4", "lịch học k4 thế nào"),
                           ("trà chanh sả", "tra chanh sa giá bao nhiêu"), ("1688", "đặt 1688 sao cho rẻ"),
                           ("bưởi da xanh, xoài cát", "xoài cát chín chưa"),
                           ("Zeta: gói cao cấp nhất", "khách hỏi zeta"), ("sỉ", "báo giá sỉ")):
            s = shop()
            self.lands(None, "", said, store=s)
            s.projects["studio"]["notes"] = [{"text": term, "kind": "term", "source": "owner"}]
            self.lands("studio", "", said, store=s)

    def test_bare_project_learns_from_its_chats(self):  # H19
        s = Store()
        s.project("p", "Nhà Q7")
        said = "Thợ sơn chống thấm sân thượng báo giá bao nhiêu"
        self.lands(None, "", said, store=s)
        for i, t in enumerate(("Chống thấm sân thượng", "Thợ sơn chống thấm tường", "Lát gạch sân thượng")):
            s.chat(f"m{i}", t, t, project="p")
        self.lands("p", "", said, store=s)

    def test_short_names(self):  # H20
        s = Store()
        s.project("ai", "AI", instructions="Thử prompt, so sánh chatgpt với gemini.")
        s.project("ao", "Áo", instructions="Áo thun in hình, vải cotton, xưởng may Tân Bình.")
        for said in ("Ai là người phát minh ra bóng đèn", "ai rảnh tối nay", "ảo thuật cho trẻ em",
                     "ao cá sau nhà bị cạn", "báo cáo tháng này", "mặc áo gì đi đám cưới"):
            self.check((None, None), "", said, store=s)
        self.lands("ao", "", "Áo thun cotton in hình ở xưởng may nào rẻ", store=s)
        self.lands("ai", "Viết prompt", "Viết prompt cho gemini", store=s)
        self.lands("ai", "", "thêm việc vào dự án AI giúp", store=s)

    def test_spelling_variants(self):  # H21
        plain = "len lich rang robusta honey cho gio doi"
        full = "Lên lịch rang robusta honey cho Gió Đồi"
        for said in (plain, full, plain.upper(), full.upper(), unicodedata.normalize("NFD", full)):
            self.check(("sure", "cafe"), "", said)
        s = shop()
        s.projects["cafe"]["name"] = "ca phe gio doi"
        self.check(("sure", "cafe"), "", full, store=s)
        s = Store()
        s.project("h", "Tiệm Hoá Mỹ Phẩm Thuỷ")
        self.check(("sure", "h"), "", "Tiệm hóa mỹ phẩm Thủy nhập gì", store=s)

    def test_same_answer_every_time(self):  # H22
        base = None
        for seed in range(6):
            s = shop()
            s.chat("a", *CAFE_CHAT)
            s.chat("b", "Homework ideas", "Any fun homework for kids?")
            items = list(s.projects.items())
            random.Random(seed).shuffle(items)
            s.projects = dict(items)
            rows = s.sorter().suggest("tiem")
            base = base or rows
            self.assertEqual(rows, base)

    def test_long_paste_does_not_collect_points(self):  # H14, H16
        self.check((None, None), "Summarize",
                   "Summarize: quarterly turbine inspection revealed corrosion around cooling pipes near speaking "
                   "platform engineers recommended homework replacement valves coatings pumps bearings gaskets "
                   "seals housing flanges rotors stators exciters governors breakers relays")

    def test_code_and_hidden_blocks_ignored(self):  # H16
        self.check((None, None), "", "sửa lỗi này ```\nrobusta honey Gió Đồi\n``` <!-- English Club homework -->")

    def test_name_of_digits(self):  # H20: loi-noi 1
        s = Store()
        s.project("p", "9-90")
        s.project("q", "Studio Mây")
        self.lands("p", "9-90: việc cần làm", "9-90 tới đâu rồi", store=s)
        self.lands("p", "", "Lên kế hoạch cho 9-90 tháng này", store=s)
        self.lands("p", "", "dự án 9-90", store=s)
        for said in ("Giảm 9% cho 90 khách", "còn 9, 90 hay 900", "ngày 9 có 90 đơn"):
            self.lands(None, "", said, store=s)

    def test_full_names_are_treated_alike(self):  # H14: loi-noi 2
        for name in ("Trà Sữa Nhà Làm", "Câu Lạc Bộ Cờ Vây", "Nha Khoa Cười", "Tạp Hoá Năm Sao",
                     "Nước Mắm Chính Gốc", "Bún Bò Huế", "Tiếng Anh Cho Bé", "Bất động sản Long An"):
            s = Store()
            s.project("p", name)
            s.project("q", "Studio Mây")
            self.check(("sure", "p"), f"Menu {name}", f"{name} tháng này bán được mấy ly?", store=s)
            self.check(("sure", "p"), "", f"{name.lower()} mai mở cửa lúc mấy giờ", store=s)
            self.check(("maybe", "p"), "", f"{name} chụp hình ở Studio Mây", store=s)
        s = Store()
        s.project("p", "Chăm sóc khách hàng")      # everyday words are not a name
        self.assertNotEqual(judge(s, "", "chăm sóc khách hàng sao cho tốt")[0], "sure")

    def test_nested_names(self):  # H14
        s = Store()
        s.project("a", "Shop Áo Dài")
        s.project("b", "Shop Áo Dài Cưới Mai")
        self.lands("b", "", "shop áo dài cưới Mai cần thêm mẫu", store=s)


class Suggestions(unittest.TestCase):
    def full_shop(self):
        s = shop()
        s.chat("maybe", "Homework ideas", "Any fun homework for kids?")
        s.chat("sure", *CAFE_CHAT)
        s.chat("both", "Ảnh cưới ở Gió Đồi", "Studio Mây chụp ảnh cưới tại quán cà phê Gió Đồi được không")
        s.chat("none", "", "hi")
        s.chat("filed", *CAFE_CHAT, project="cafe")
        return s

    def test_rows(self):  # H23, H24, H25
        rows = self.full_shop().sorter().suggest("tiem")
        self.assertEqual(rows[0].chat_id, "sure")
        self.assertEqual(sorted(r.chat_id for r in rows), ["both", "maybe", "sure"])
        levels = [r.level for r in rows]
        self.assertEqual(levels, sorted(levels, reverse=True))
        for level in ("sure", "maybe"):
            scores = [r.score for r in rows if r.level == level]
            self.assertEqual(scores, sorted(scores, reverse=True))
        top = rows[0]
        self.assertEqual((top.chat_title, top.project_id, top.project_name),
                         (CAFE_CHAT[0], "cafe", "Cà phê Gió Đồi"))
        self.assertIn("robusta honey", top.reason)
        self.assertTrue(all(r.reason and r.chat_title and isinstance(r.score, int) for r in rows))

    def test_filter(self):  # H26
        s = self.full_shop()
        self.assertEqual([r.chat_id for r in s.sorter().suggest("tiem", project_id="club")], ["maybe"])
        self.assertEqual(s.sorter().suggest("tiem", project_id="ghost"), [])

    def test_limits(self):  # H27
        s = shop()
        for i in range(120):
            s.chat(f"c{i}", *CAFE_CHAT)
        self.assertEqual(len(s.sorter().suggest("tiem", limit=3)), 3)
        self.assertEqual(len(s.sorter().suggest("tiem", limit=20)), 20)
        for odd in (0, -5, None, "x", float("nan")):
            self.assertEqual(len(s.sorter().suggest("tiem", limit=odd)), 20, odd)

    def test_asked_rows_up_to_100(self):  # H31, with H25 and H30 on a long list
        s = shop()
        for i in range(90):
            s.chat(f"m{i}", "Homework ideas", "Any fun homework for kids?")
        for i in range(30):
            s.chat(f"s{i}", *CAFE_CHAT)
        ask = lambda **how: s.sorter().suggest("tiem", **how)
        self.assertEqual(len(ask()), 20)
        for asked, got in ((51, 51), (99, 99), (100, 100), (101, 100), (10**12, 100), (float("inf"), 100)):
            self.assertEqual(len(ask(limit=asked)), got, asked)
        rows = ask(limit=100)
        self.assertEqual(len({r.chat_id for r in rows}), 100)
        self.assertEqual([r.level for r in rows], ["sure"] * 30 + ["maybe"] * 70)
        for level in ("sure", "maybe"):
            scores = [r.score for r in rows if r.level == level]
            self.assertEqual(scores, sorted(scores, reverse=True))
        rest = ask(limit=100, skip=[r.chat_id for r in rows])
        self.assertEqual(len(rest), 20)
        self.assertFalse({r.chat_id for r in rest} & {r.chat_id for r in rows})
        for i in range(60):
            del s.chats[f"m{i}"]
        self.assertEqual(len(ask(limit=100)), 60)   # fewer fit than asked: all of them, no padding

    def test_empty(self):  # H28, example 14
        s = Store()
        self.assertEqual(s.sorter().suggest("tiem"), [])
        s.chat("c", *CAFE_CHAT)
        self.assertEqual(s.sorter().suggest("tiem"), [])
        s.project("p", "Vườn lan")
        self.assertEqual(s.sorter().suggest("tiem"), [])

    def test_read_only(self):  # H29
        s = self.full_shop()
        before = copy.deepcopy(s.chats)
        s.sorter().suggest("tiem")
        self.assertEqual((s.chats, list(s.folder.iterdir())), (before, []))
        self.assertEqual(s.sorter().after_turn("sure", "tiem").act, "moved")

    def test_skip(self):  # H30
        rows = self.full_shop().sorter().suggest("tiem", skip=["sure", "ghost"])
        self.assertEqual({r.chat_id for r in rows}, {"maybe", "both"})

    def test_brains_apart(self):  # rieng tu, H23, example 9
        s = shop()
        s.project("home", "Cà phê Gió Đồi", brain="nha")
        s.chat("a", *CAFE_CHAT)
        s.chat("b", *CAFE_CHAT, brain="nha")
        self.assertEqual([(r.chat_id, r.project_id, r.level) for r in s.sorter().suggest("tiem")],
                         [("a", "cafe", "sure")])
        self.assertEqual([(r.chat_id, r.project_id) for r in s.sorter().suggest("nha")], [("b", "home")])
        self.assertEqual(s.sorter().suggest("tiem", project_id="home"), [])

    def test_quiet_brain_and_odd_spelling(self):  # H23
        s = shop()
        s.chat("old", *CAFE_CHAT)
        s.chat("odd", *CAFE_CHAT, brain="D:/kho/Tiem")
        for i in range(3000):
            s.chat(f"n{i}", "Việc nhà", "đi chợ", brain="nha")
        self.assertEqual({r.chat_id for r in s.sorter().suggest("tiem")}, {"old", "odd"})

    def test_topic_said_later(self):  # H23: the preview does not tell all
        s = shop()
        s.chat("c", "", "hi", "help me plan English Club speaking homework", "ok")
        self.assertEqual([r.project_id for r in s.sorter().suggest("tiem")], ["club"])

    def test_partial_failures(self):  # ca loi: khong doc duoc
        s = self.full_shop()
        s.chat("c", "", "hi", "English Club homework", "x")
        s.fail = {("get_messages", "c"), ("list_chats", "tax"), ("get_project", "studio")}
        self.assertIn("sure", {r.chat_id for r in s.sorter().suggest("tiem")})

    def test_blank_fields(self):  # ca loi: truong trong, thieu, None
        s = shop()
        for key in ("instructions", "notes", "files", "links", "repos"):
            s.projects["tax"][key] = None
        s.projects["club"]["notes"] = [None, {}, {"text": None, "kind": "term"}, "x"]
        s.projects["club"]["repos"] = ["me/club-site", {"full_name": None}, 5]
        s.projects["none"] = {"id": "none", "name": None, "brain": "tiem"}
        s.chat("sure", *CAFE_CHAT)
        s.chats["sure"].update(preview=None, msg_count=None)
        s.chats["bad"] = {"id": "bad", "title": None, "brain": "tiem", "project_id": None, "msg_count": None,
                          "preview": None, "updated_at": 0}
        s.messages["bad"] = [{"role": "user", "content": None}, None, {}]
        self.assertEqual([r.chat_id for r in s.sorter().suggest("tiem")], ["sure"])

    def test_speed(self):  # muc 7: toc do
        s, rng = Store(), random.Random(1)
        vocab = [a + b + c for a in ("b", "ch", "kh", "th", "tr", "ng", "l", "m") for b in ("a", "o", "ie", "u")
                 for c in ("", "n", "ng", "c", "t")]

        def text(n):
            return " ".join(rng.choice(vocab) for _ in range(n))

        for i in range(40):
            s.project(f"p{i}", text(3), instructions=text(800), notes=[
                {"text": text(8), "kind": "fact", "source": "owner"} for _ in range(60)])
        for i in range(1500):
            s.chat(f"c{i}", text(6), text(30), text(400), project=f"p{i % 40}" if i % 3 == 0 else "")
        start = time.perf_counter()
        s.sorter().suggest("tiem", limit=100)   # H31: the longest list costs the same scan
        took = time.perf_counter() - start
        start = time.perf_counter()
        s.sorter().after_turn("c1", "tiem")
        turn = time.perf_counter() - start
        print(f"\nlist, 40 projects and 1000 unfiled chats: {took:.2f}s; one turn: {turn:.2f}s", file=sys.stderr)
        self.assertLess(took, 5)
        self.assertLess(turn, 1)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
