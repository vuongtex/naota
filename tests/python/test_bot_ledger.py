"""Turn log and its page. Codes: goi-nguoi-that.md."""
import asyncio
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from _bot_room import vi
import bot_ledger as L
from routes import bot_log


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.log = L.TurnLog(self.temp.name, clock=lambda: 50.5)

    def raw(self, *lines, bot="b1"):
        path = Path(self.temp.name) / "chatbot-logs" / f"{bot}.jsonl"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"".join(x if isinstance(x, bytes) else json.dumps(x, ensure_ascii=False).encode() + b"\n" for x in lines))
        return path


class Writing(Base):
    def test_h17_h24_contract_fields_and_lengths(self):
        self.assertTrue(self.log.record("b1", chat_id="7", chat_type="private", user_name="n" * 99, hoi="h" * 2500, dap="d" * 2500, loi="l" * 600,
                                        canh_bao="c" * 600, nguon=["s" * 300] * 12, bo_qua="q" * 60, muc_quyen="read_docs", bi=1, co_tai_lieu=True))
        line = json.loads((Path(self.temp.name) / "chatbot-logs" / "b1.jsonl").read_text("utf-8"))
        self.assertEqual(list(line), ["ts", "chat_id", "chat_type", "user_name", "hoi", "dap", "loi", "co_tai_lieu", "nguon", "chuyen_nguoi", "bi", "muc_quyen", "canh_bao", "bo_qua"])
        self.assertEqual([len(line[k]) for k in ("user_name", "hoi", "dap", "loi", "canh_bao", "bo_qua", "nguon")], [80, 2000, 2000, 500, 500, 40, 8])
        self.assertEqual((len(line["nguon"][0]), line["ts"], line["bi"], line["muc_quyen"]), (200, 50.5, True, "read_docs"))

    def test_h17_failure_is_quiet(self):
        with mock.patch("builtins.open", side_effect=OSError):
            self.assertFalse(self.log.record("b1", hoi="x"))
        self.assertTrue(self.log.record("b1", hoi="lone \ud800 surrogate"))

    def test_h18_trim_keeps_two_thousand(self):
        with mock.patch.object(os, "fsync"):
            for i in range(L.TRIM_AT + 1):
                self.log.record("b1", ts=i + 1, hoi=str(i))
        rows = self.log.rows("b1")
        self.assertEqual((len(rows), rows[-1]["hoi"], rows[0]["hoi"]), (2000, "2500", "501"))

    def test_l3_8_power_cut_while_trimming_keeps_the_old_log(self):
        self.raw(*[{"ts": i, "hoi": str(i)} for i in range(L.TRIM_AT)])
        with mock.patch.object(L.os, "replace", side_effect=PermissionError):
            self.assertTrue(self.log.record("b1", hoi="new"))
        self.assertEqual(len(self.log.rows("b1")), L.TRIM_AT + 1)

    def test_h18_half_line_only_loses_itself(self):
        self.raw({"hoi": "a"}, b'{"hoi": "b')
        self.log.record("b1", hoi="c")
        self.assertEqual([r["hoi"] for r in self.log.rows("b1")], ["a", "c"])

    def test_l3_7_strange_ids_stay_inside(self):
        for bad in ("../x", "a/b", "a\\b", "", "C:x", "x\n"):
            self.assertFalse(self.log.record(bad, hoi="x"))
            self.assertEqual(self.log.rows(bad), [])
            self.assertIsNone(self.log.path(bad))
        self.assertFalse((Path(self.temp.name) / "x.jsonl").exists())
        self.log.drop("b1")
        self.log.drop("b1")

    def test_h25_deleted_bot_log_does_not_come_back(self):
        alive = {"b1"}
        log = L.TurnLog(self.temp.name, exists=lambda b: b in alive)
        log.record("b1", hoi="x")
        alive.clear()
        log.drop("b1")
        self.assertFalse(log.record("b1", hoi="late"))
        self.assertFalse(log.path("b1").exists())

    def test_h25_forget_one_customer(self):
        path = self.raw({"chat_id": 7, "hoi": "old"}, {"chat_id": "8", "hoi": "other"}, b"broken 7\n", {"chat_id": "7", "hoi": "x"})
        self.assertEqual(self.log.forget_chat("b1", ""), 0)
        self.assertEqual(self.log.forget_chat("b1", "7"), 2)
        self.assertEqual(path.read_bytes().split(b"\n")[1], b"broken 7")
        self.assertEqual([r["hoi"] for r in self.log.rows("b1")], ["other"])

    def test_l3_8_threads(self):
        def write(chat):
            for i in range(60):
                self.log.record("b1", chat_id=chat, hoi=str(i))
        jobs = [threading.Thread(target=write, args=(c,)) for c in ("1", "2", "3")]
        [j.start() for j in jobs]
        gone = 0
        while any(j.is_alive() for j in jobs):
            gone += self.log.forget_chat("b1", "3")
            self.log.report("b1")
        gone += self.log.forget_chat("b1", "3")
        self.assertEqual((gone, len(self.log.rows("b1"))), (60, 120))


class Reading(Base):
    def test_old_rows_written_by_earlier_versions(self):
        self.raw({"ts": 1, "hoi": "cũ", "la": 5}, {"ts": None, "hoi": None, "nguon": "x", "bi": None}, [1], b"\xff\xfe\n")
        rows = self.log.rows("b1")
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["muc_quyen"], rows[0]["bi"], rows[0]["dap"], rows[0]["nguon"], rows[0]["la"]), ("suggest", False, "", [], 5))
        self.assertEqual((rows[1]["ts"], rows[1]["hoi"], rows[1]["nguon"]), (0.0, "", []))

    def test_h19_h20_gaps(self):
        self.raw({"ts": 1, "hoi": "Có ship Côn Đảo không?", "bi": True}, {"ts": 5, "hoi": "co ship con dao khong", "bi": True, "chuyen_nguoi": True},
                 {"ts": 9, "hoi": "Có ship Côn Đảo ko?", "bi": True}, {"ts": 9, "hoi": "Bảo hành?", "bi": True}, {"ts": 9, "hoi": "lỗi", "bi": True, "loi": "API"},
                 {"ts": 9, "hoi": "ổn"}, {"ts": 5, "hoi": "CÓ SHIP Côn đảo không", "bi": True}, {"ts": 2, "hoi": "để chủ", "bi": True, "bo_qua": "bot_bao_chu"})
        gaps = self.log.report("b1")["gaps"]
        self.assertEqual(gaps[0], {"hoi": "CÓ SHIP Côn đảo không", "lan": 3, "lan_cuoi": 5.0, "chuyen_nguoi": 1})
        self.assertEqual([g["hoi"] for g in gaps[1:]], ["Bảo hành?", "Có ship Côn Đảo ko?", "để chủ"])

    def test_p7_how_many_times_the_owner_was_told(self):
        for told in (True, False, True):
            self.log.record("b1", hoi="có ship không", bi=True, chuyen_nguoi=told)
        self.log.record("b1", hoi="giá sỉ", bi=True)
        counts = [g["chuyen_nguoi"] for g in self.log.report("b1")["gaps"]]
        self.assertEqual((counts, [type(c) for c in counts]), ([2, 0], [int, int]))

    def test_h22_summary(self):
        self.raw(*[{"ts": i, "bi": i < 5} for i in range(20)], *[{"ts": 30, "bo_qua": "khong_goi_ten"}] * 12)
        self.assertEqual(self.log.report("b1")["tom_tat"], {"luot": 20, "bi": 5, "chuyen_nguoi": 0, "ty_le_bi": 25.0, "lan_cuoi": 30.0, "bo_qua": 12})
        self.assertEqual(self.log.report("none")["tom_tat"], {"luot": 0, "bi": 0, "chuyen_nguoi": 0, "ty_le_bi": 0.0, "lan_cuoi": 0.0, "bo_qua": 0})

    def test_h23_card_questions_look_at_the_last_turn(self):
        self.log.record("b1", hoi="a", loi="hết hạn mức", bi=True)
        self.log.record("b1", hoi="b", bo_qua="khong_co_tai_lieu")
        self.assertEqual((self.log.last_error("b1"), self.log.last_warning("b1")), ("hết hạn mức", ""))
        self.log.record("b1", hoi="c", canh_bao="không gọi được công cụ")
        self.assertEqual((self.log.last_error("b1"), self.log.last_warning("b1")), ("", "không gọi được công cụ"))
        self.log.record("b1", hoi="d", bo_qua="loi_tu_dong", loi="API")
        self.assertEqual(self.log.last_error("b1"), "API")
        self.log.record("b1", hoi="e", bo_qua="bot_tu_im")
        self.assertEqual(self.log.last_error("b1") + self.log.last_error("none"), "")
        self.raw({"loi": "xa"}, *[{"bo_qua": "khong_goi_ten", "hoi": "x" * 500}] * 400)
        self.assertEqual(self.log.last_error("b1"), "xa")

    def test_l3_9_speed_of_the_biggest_log(self):
        self.raw(*[{"ts": i, "chat_id": str(i % 90), "hoi": f"câu {i % 700} " + "x" * 500, "dap": "y" * 600, "bi": i % 3 == 0} for i in range(2500)])
        start = time.perf_counter()
        self.log.report("b1")
        self.assertLess(time.perf_counter() - start, 0.3)
        start = time.perf_counter()
        for i in range(100):
            self.log.record("b1", hoi="x")
        self.assertLess((time.perf_counter() - start) / 100, 0.005)


class Route(Base):
    def ask(self, bot, **query):
        routes = {}

        class Router:
            def get(self, path):
                return lambda fn: routes.setdefault(path, fn)
        bot_log.attach(Router(), self.log, lambda b: b == "b1", vi, lambda body, status: (status, body))
        return asyncio.run(routes["/chatbots/{bot_id}/log"](bot, **query))

    def test_contract(self):
        self.raw(*[{"ts": i, "hoi": f"q{i}", "bi": True, "thu": i} for i in range(600)])
        status, body = self.ask("b1")
        self.assertEqual((status, body["ok"], len(body["turns"]), body["turns"][0]["thu"], len(body["gaps"])), (200, True, 50, 599, 30))
        self.assertEqual([len(self.ask("b1", limit=x)[1]["turns"]) for x in ("0", "1", "500", "501", "abc")], [1, 1, 500, 500, 50])
        status, body = self.ask("other")
        self.assertEqual((status, body["ok"], bool(body["error"])), (404, False, True))


if __name__ == "__main__":
    unittest.main()
