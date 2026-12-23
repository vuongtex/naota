"""Staff messages from the channel's app. Codes: bot-nho-mach-chat.md H16 to H21."""
import unittest

from _bot_room import run, told, vi
import bot_memory
from bot_staff import StaffInbox


class Staff(unittest.TestCase):
    def setUp(self):
        self.rows, self.yields, self.ids, self.order = [], [], set(), []

    def write(self, row):
        self.order.append("write")
        if row["message_id"] and row["message_id"] in self.ids:
            return False
        self.ids.add(row["message_id"])
        self.rows.append(row)
        return True

    def inbox(self, **more):
        return StaffInbox(**{**dict(
            get_bot=lambda b: {"id": b} if b == "b" else None, write=self.write, read_file=lambda p, k, words: (True, f"nội dung {p}"),
            last_customer_ts=lambda *k: self.order.append("last") or 5, yielded=lambda b, m, last: self.yields.append(last), pick=vi), **more})

    def send(self, bot="b", inbox=None, **message):
        base = {"chat_id": "7", "account_id": "a", "platform": "zalo_oa", "text": "gửi chị", "message_id": "m", "ts": 9, "customer_name": "K" * 300}
        return run((inbox or self.inbox()).record(bot, {**base, **message}))

    def test_h16_h19_h20(self):
        self.assertEqual(self.send(), 1)
        row = self.rows[0]
        self.assertEqual((row["sender_type"], row["sender_name"], row["metadata"], row["sent_at"], len(row["chat_title"])),
                         ("human", told("staff_name"), {"staff_app": "Zalo OA"}, 9.0, 200))
        self.assertEqual((self.order, self.yields), (["last", "write"], [5]))
        self.send(platform="messenger", message_id="m2")
        self.assertEqual(self.rows[1]["metadata"]["staff_app"], "Messenger")

    def test_h17_files(self):
        files = [{"path": f"/srv/f{i}.pdf", "kind": "file", "name": f"báo [giá]{i}.pdf"} for i in range(12)]
        self.assertEqual(self.send(files=files), 10)
        self.assertEqual([r["message_id"] for r in self.rows[:3]], ["m", "m#2", "m#3"])
        self.assertEqual(self.rows[0]["text"], told("staff_file", app="Zalo OA", path="/srv/f0.pdf") + "\ngửi chị")
        self.assertEqual(self.rows[1]["metadata"], {"staff_app": "Zalo OA", "file_name": "báo (giá)1.pdf", "file_read": True, "file_content": "nội dung /srv/f1.pdf"})
        rows = [{**r, "id": i} for i, r in enumerate(self.rows)]
        told_ai = bot_memory.ChatMemory(recent=lambda *k: (rows, 9), after=lambda *k: [], pick=vi).history(("zalo_oa", "a", "7"))[0]["content"]
        self.assertIn("nội dung", told_ai)
        self.assertNotIn("/srv/f0.pdf]", told_ai)

    def test_h17_unreadable(self):
        self.assertEqual(self.send(inbox=self.inbox(read_file=lambda p, k, words: 1 / 0), files=[{"path": "/x/a.png"}], text=""), 1)
        self.assertEqual((self.rows[0]["metadata"]["file_read"], self.rows[0]["metadata"]["file_name"]), (False, "a.png"))

    def test_n10_words_reach_the_reader_and_kinds(self):
        seen = []

        def read(path, kind, words):
            seen.append(words)
            return (True, "bảng giá") if path.endswith("pdf") else (False, "ảnh mờ quá")
        self.send(inbox=self.inbox(read_file=read), files=[{"path": "/srv/a.PNG"}, {"path": "/srv/b", "kind": "image"}, {"path": "/srv/c.pdf"}])
        self.send(message_id="z")
        self.assertEqual(seen, ["gửi chị"] * 3)
        self.assertEqual([r["kind"] for r in self.rows], ["image", "image", "file", "text"])
        self.assertEqual([(r["metadata"]["file_read"], r["metadata"]["file_content"]) for r in self.rows[:3]], [(False, "ảnh mờ quá")] * 2 + [(True, "bảng giá")])
        for shape in ("chữ", None, (True,)):  # a reader that breaks the agreement read nothing
            self.send(inbox=self.inbox(read_file=lambda *a, got=shape: got), files=[{"path": "/x.pdf"}], message_id=str(shape))
            self.assertEqual((self.rows[-1]["metadata"]["file_read"], self.rows[-1]["metadata"]["file_content"]), (False, ""))

    def test_h18_repeat(self):
        self.send()
        self.assertEqual(self.send(), 0)
        self.assertEqual((len(self.rows), len(self.yields)), (1, 1))

    def test_h21_nothing_to_write_or_broken(self):
        for kw in ({"text": " "}, {"bot": "lạ"}, {"chat_id": ""}, {"inbox": self.inbox(write=lambda r: 1 / 0)}):
            self.assertEqual(self.send(**kw), 0, kw)
        self.assertEqual(self.yields, [])
        self.assertEqual(self.send(inbox=self.inbox(yielded=lambda *a: 1 / 0)), 1)


if __name__ == "__main__":
    unittest.main()
