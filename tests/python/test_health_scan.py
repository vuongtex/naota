"""Checks for server/health_scan.py and tools/sentinel.py. Run: python tests/run.py health_scan"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import timeit
import unittest.mock
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
from _paths import ROOT  # noqa: E402
import health_scan as health  # noqa: E402

NOW = 1766460000
SECRETS = {  # text: the parts that must vanish
    "Drive said no. Authorization: Bearer eyJhbGciOi.abc-def": ["eyJ", "abc-def"], "login password=Mua2026!": ["Mua", "2026"],
    "call failed api_key=sk-live-9f8e7d6c5b4a, retry": ["9f8e", "sk-live"], "bad token: 7234561:AAH-xyz_abc": ["723", "AAH", "xyz"],
    "GET https://x.vn/a?access_token=abc123&page=2": ["abc123"], "no route to user:matkhau@may-chu": ["matkhau"],
    "postgres://shop:mat/khau@may-chu/db is down": ["mat/", "khau"], "OpenAI sk-proj-AbCdEf123 refused": ["AbCdEf"],
    "Anthropic sk-ant-api03-Xyz-9 refused": ["Xyz"], "Google AIzaSyD-abc_123 refused": ["SyD"],
    "GitHub ghp_16C7e42F refused": ["16C7"], "Slack xoxb-12-ab refused": ["12-ab"],
    "at api.telegram.org/bot7234561:AAHabc/send": ["AAH"], "login --password hunter2 -v": ["hunter2"],
    '{"password": "my secret word", "user": "lan"}': ["my secret", "secret word"], "sai mật khẩu: Mua2026 rồi": ["Mua2026"],
    "refused, client_secret 'abc def' is wrong": ["abc", "def"], "refused client_secret 'abc de": ["abc"],
    "Wrong password password=abcd here": ["abcd"], "refused sk-an": ["sk-an"], "refused ghp_a...": ["ghp_a"],
    "refused AIzaS": ["AIzaS"], "refused 7234561:A": ["7234561:A"], "at https://user:matk": ["matk"], "Bearer eyJ": ["eyJ"]}
HARMLESS = ["Access token has expired, sign in again", "Wrong password for the shop account",
            "Job t_9f3c21ab: Drive refused", "Invalid token: expired", "Unexpected token < in JSON at position 4",
            "token t_9f3c21ab", "Unexpected token 'export'", "http://localhost:8080/a refused", "max tokens: 4096",
            "sai mật khẩu: tài khoản bị khoá"]


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="khám sức khoẻ "))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.state, self.brain = self.home / "state", self.home / "brains" / "Quán Phở"
        self.state.mkdir()
        (self.brain / "Naota").mkdir(parents=True)
        self.ledgers = [self.state / "kanban.sqlite3", self.state / "webhooks.json", self.state / "incidents.json",
                        self.brain / "Naota" / "reminders.json", self.brain / "Naota" / "loop-state.json"]

    def kanban(self, *rows, keep_open=False):
        db = sqlite3.connect(self.state / "kanban.sqlite3")
        db.executescript("PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS tasks (id TEXT, brain_root TEXT, title TEXT,"
                         " status TEXT, block_kind TEXT, block_reason TEXT, updated_at REAL)")
        usual = {"id": "t_1", "brain_root": str(self.brain), "title": "Việc", "status": "failed",
                 "block_kind": "error", "block_reason": "Boom", "updated_at": NOW - 60}
        db.executemany("INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)", [tuple({**usual, **row}.values()) for row in rows])
        db.commit()
        self.addCleanup(db.close) if keep_open else db.close()
        return db

    def write(self, path, data):
        path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def reminders(self, *entries):
        self.write(self.ledgers[3], {"reminders": [{"fired_at": NOW - 60, **e} for e in entries]})

    def webhook(self, *runs, **hook):
        history = [{"at": NOW - 60, "status": "failed", **run} for run in runs]
        self.write(self.state / "webhooks.json", {"hooks": [{"id": "h", "name": "Đơn", "brain": "b", "history": history, **hook}]})

    def scan(self, hours=24, now=NOW):
        return health.scan(self.state, [str(self.brain)], hours, now)

    def errors(self, **options):
        return [issue["error"] for issue in self.scan(**options)["issues"]]

    def example(self):  # section 5 of the description
        self.kanban({"id": "t_9f3c21ab", "title": "Soạn thực đơn tuần", "updated_at": NOW - 10800,
                     "block_reason": "Job t_9f3c21ab: Drive refused the upload, attempt 2 of 5"},
                    {"id": "t_2", "title": "Chọn ảnh bìa", "status": "blocked", "block_kind": "needs_input"})
        self.reminders({"id": "r_77", "label": "Gửi lịch ca", "fired_at": NOW - 10000,
                        "error": "Job r_77: Drive refused the upload, attempt 4 of 5"})
        self.write(self.ledgers[4], {"canh-kho": {"auto_paused_reason": "Google Sheets quota", "last_run": NOW - 3 * 86400}})
        self.webhook({"result": "Drive is full"})

    def run_tool(self, *args, env=None, places=True):
        where = ["--state-dir", str(self.state), "--brains-dir", str(self.brain.parent)] if places else []
        clean = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        done = subprocess.run([sys.executable, str(ROOT / "tools" / "sentinel.py"), *where, *map(str, args)],
                              capture_output=True, env={**clean, **(env or {})}, cwd=self.home, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)  # H15
        return done.stdout.decode("utf-8", "replace").replace("\r\n", "\n"), done.stderr.decode("utf-8", "replace")

    def fingerprint(self):
        return {str(p): (p.stat().st_mtime_ns, p.read_bytes()) if p.is_file() else ""
                for p in self.home.rglob("*") if not p.name.endswith(("-shm", "-wal"))}


# Each limit is written as it holds on an idle desktop; a shared CI runner or a busy machine gets this much more.
SLACK = 4


def best_time(work, limit):
    times = []  # the fastest of many rounds counts: a busy machine slows most of them, seldom all
    while len(times) < 30 and min(times, default=limit) >= limit:
        time.sleep(0.1 if times else 0)
        times.append(timeit.timeit(work, number=1))
    return min(times)


WRITER = """
import sqlite3, sys, time
db, worst, end = sqlite3.connect(sys.argv[1]), 0, time.time() + 2.5
print("go", flush=True)
while time.time() < end:
    time.sleep(.005); start = time.perf_counter()
    db.execute("INSERT INTO tasks (id, status, updated_at, result) VALUES ('t_w', 'done', 1, ?)", ("r" * 2000,))
    db.commit()
    worst = max(worst, time.perf_counter() - start)
print(worst)
"""


class BigLedger(unittest.TestCase):
    """200 MB: half finished tasks with long results, half run logs, and 300 failures spread among them."""
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp(prefix="health big ")
        cls.addClassCleanup(shutil.rmtree, cls.home, True)
        cls.path = os.path.join(cls.home, "kanban.sqlite3")
        db = sqlite3.connect(cls.path)
        db.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=OFF; CREATE TABLE runs (id INTEGER, log TEXT);"
                         "CREATE TABLE tasks (id TEXT, result TEXT, brain_root TEXT, title TEXT, status TEXT,"
                         " block_kind TEXT, block_reason TEXT, updated_at REAL);"
                         "CREATE INDEX tasks_status ON tasks (status, updated_at);")
        db.executemany("INSERT INTO tasks VALUES (?, ?, 'b', 'Việc', ?, 'error', ?, ?)", (
            (f"t_{n}", "r" * 10000, *(("done", None) if n % 33 else ("failed", f"Boom {n}")), NOW - n) for n in range(9900)))
        db.executemany("INSERT INTO runs VALUES (?, ?)", ((n, "l" * 100000) for n in range(1000)))
        db.commit()
        db.close()

    def ask(self):
        self.assertEqual(len(health.failed_tasks(self.home, "b", 0)), 300)

    def test_H7_size_does_not_matter(self):
        self.assertGreater(os.path.getsize(self.path), 200e6)
        for change in ("SELECT 1", "ANALYZE"):  # statistics must not talk SQLite out of the index
            with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
                db.execute(change)
            self.assertLess(best_time(self.ask, 0.05 * SLACK), 0.05 * SLACK)
            self.assertLess(best_time(lambda: health.scan(self.home, [], 24, NOW), 0.1 * SLACK), 0.1 * SLACK)

    def test_H6_app_keeps_writing(self):
        rounds = []
        while len(rounds) < 4 and not any(middle < 0.1 * SLACK and worst <= 0.2 * SLACK for middle, worst in rounds):
            asks = []
            with subprocess.Popen([sys.executable, "-c", WRITER, self.path], stdout=subprocess.PIPE, text=True) as writer:
                writer.stdout.readline()
                while writer.poll() is None:
                    asks.append(timeit.timeit(self.ask, number=1))
                rounds.append((sorted(asks)[len(asks) // 2], float(writer.stdout.read())))
        self.assertTrue(rounds[-1][0] < 0.1 * SLACK and rounds[-1][1] <= 0.2 * SLACK, rounds)


class Core(Case):
    def test_example_H1_H2_contract(self):
        self.example()
        self.write(self.ledgers[2], {"incidents": [7, {}] + [{"status": s} for s in ("open", "retrying", "needs_you", "closed")]})
        report = self.scan()
        self.assertEqual((report["scanned_at"], report["window_h"], report["incidents"], report["counts"]),
                         (NOW, 24, 3, {"kanban": 1, "reminder": 1, "loop": 1, "webhook": 1}))
        self.assertTrue(report["issues"][0].pop("signature"))
        self.assertEqual(report["issues"][0], {
            "count": 2, "error": "Job r_77: Drive refused the upload, attempt 4 of 5", "sources": ["kanban", "reminder"],
            "first_at": NOW - 10800, "last_at": NOW - 10000, "examples": [
                {"source": "reminder", "ref": "r_77", "brain": str(self.brain), "title": "Gửi lịch ca", "at": NOW - 10000},
                {"source": "kanban", "ref": "t_9f3c21ab", "brain": str(self.brain), "title": "Soạn thực đơn tuần",
                 "at": NOW - 10800}]})
        self.assertEqual([i["error"] for i in report["issues"][1:]], ["Drive is full", "Google Sheets quota"])
        self.assertEqual(self.errors(hours=1), ["Drive is full", "Google Sheets quota"])
        self.write(self.state / "kanban.sqlite3", "rubbish " * 200)
        self.assertEqual(len(self.errors()), 3)

    def test_H1_same_or_different_cause(self):
        same = [("Job t_9f3c21ab failed at 6:05", "job  R_77 FAILED at 16:40:12"), ("Drive (403) no", "Drive (12) no"),
                     ("req 9f3c21ab77e0 lost", "req 011CSHoEeqs5C35K2 lost"), ("api_key=abcd1 bad", "api_key=zz bad"),
                     ("file 1BxiMVs0XRA5n-FMdKvBdBZj_gmUUqpt lost", "file 0AbQz9xLk-7PwErT2_yUiOp3sDfG lost"),
                     ("Same\nstack one", "\nSame\nother stack"), ("w " * 25 + "https://a.vn/one", "w " * 25 + "two.docx (new)"),
                     ("id 0b7e1c9a-1111-4222-8333-0123456789ab", "id ffffeeee-aaaa-4bbb-8ccc-abcdefabcdef")]
        different = [("Drive refused the upload", "Drive is full"), ("model gpt-4o gone", "model claude-3 gone"),
                     ("(gpt-4) down", "(grok-4) down"), ("w " * 23 + "one", "w " * 23 + "two"),
                     ("claude-3-5-sonnet-20241022 off", "claude-3-5-haiku-20241022 off")]
        for pair in same + different:
            self.webhook(*({"result": text} for text in pair))
            self.assertEqual(len(self.errors()), 1 if pair in same else 2, pair)

    def test_H2_order_examples_stable(self):
        self.webhook(*({"result": "often", "at": NOW - n} for n in range(100, 105)), {"result": "old", "at": NOW - 9},
                     {"result": "new", "at": NOW - 8})
        self.kanban(*({"id": f"t_{n}", "block_reason": "often", "updated_at": NOW - 200 - n} for n in range(2)))
        report = self.scan()
        self.assertEqual([(i["error"], i["count"]) for i in report["issues"]], [("often", 7), ("new", 1), ("old", 1)])
        self.assertEqual(([e["ref"] for e in report["issues"][0]["examples"]], report), (["h", "t_0", "t_1"], self.scan()))
        self.webhook(*[{"result": "x"}] * 4)
        self.assertEqual([len(i["examples"]) for i in self.scan()["issues"]], [3, 2])

    def test_H3_length(self):
        for text in ("chữ " * 1000, "y" * 300):
            self.webhook({"result": text})
            self.assertEqual(self.errors()[0][:300], text[:300])
            self.assertLessEqual(len(self.errors()[0]), health.MAX_TEXT)

    def test_H4_no_reason(self):
        self.webhook({"result": ""}, {"result": None}, {"result": "  "})
        self.kanban({"block_reason": None, "block_kind": None})
        self.assertEqual([(i["error"], i["count"]) for i in self.scan()["issues"]], [(health.NO_REASON, 4)])

    def test_H5_empty(self):
        for state in (self.state, self.home / "nowhere"):
            self.assertEqual(health.scan(state, [], 24, NOW),
                             {"scanned_at": NOW, "window_h": 24, "incidents": 0, "counts": {}, "issues": [], "unreadable": []})

    def test_H6_read_only_and_fresh(self):
        self.example()
        db = self.kanban({"id": "t_new", "block_reason": "Just now"}, keep_open=True)
        self.assertTrue((self.state / "kanban.sqlite3-wal").stat().st_size)
        before = self.fingerprint()
        self.assertIn("Just now", self.errors())
        self.assertEqual(len(health.failed_tasks(self.state, str(self.brain), 0)), 2)
        self.run_tool("--hours", 99999)
        self.assertEqual(self.fingerprint(), before)
        db.execute("UPDATE tasks SET block_reason = 'Changed' WHERE id = 't_new'")
        self.assertNotIn("Changed", self.errors())  # not committed yet
        db.commit()
        self.assertIn("Changed", self.errors())

    def test_H6_crashed_app_loses_nothing(self):
        self.kanban({"id": "t_1"})
        subprocess.run([sys.executable, "-c", "import os, sqlite3, sys; db = sqlite3.connect(sys.argv[1]);"
                        "db.execute(\"UPDATE tasks SET block_reason = 'Last words'\"); db.commit(); os._exit(0)",
                        str(self.state / "kanban.sqlite3")], check=True)
        self.assertTrue((self.state / "kanban.sqlite3-wal").stat().st_size)
        self.assertEqual(self.errors() + self.errors(), ["Last words"] * 2)
        with closing(sqlite3.connect(self.state / "kanban.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT block_reason FROM tasks").fetchall(), [("Last words",)])

    def test_H18_full_disk(self):
        self.kanban({"id": "t_1"}, keep_open=True)
        side = [self.state / f"kanban.sqlite3-{name}" for name in ("wal", "shm")]
        sizes, real = [f.stat().st_size for f in side], open

        def full(file, mode="r", *args, **more):
            return real(file, mode, *args, **more) if set(mode) <= set("rbt") else no_space()
        no_space = unittest.mock.Mock(side_effect=OSError(28, "No space left on device"))
        with unittest.mock.patch("builtins.open", full), unittest.mock.patch("os.open", no_space), unittest.mock.patch("os.mkdir", no_space):
            report = self.scan()
            self.assertEqual((report["counts"], report["unreadable"]), ({"kanban": 1}, []))
            self.assertEqual(len(health.failed_tasks(self.state, str(self.brain), 0)), 1)
        self.assertEqual([f.stat().st_size for f in side], sizes)  # SQLite itself asked for no room either

    def test_H17_unreadable(self):
        ledgers = self.ledgers
        for path in ledgers:
            self.write(path, "rubbish " * 200)
        names, text = set(map(str, ledgers)), self.run_tool()[0]
        self.assertEqual(set(self.scan()["unreadable"]), names)
        self.assertEqual(set(json.loads(self.run_tool("--json")[0])["unreadable"]), names)
        for path in ledgers:
            self.assertIn(str(path), text)
            path.unlink()
        for junk in ("", "[]", '{"hooks": {}}'):
            self.write(ledgers[1], junk)
            self.assertEqual(self.scan()["unreadable"], [str(ledgers[1])], junk)
        ledgers[1].unlink()
        db = self.kanban({}, keep_open=True)
        db.executescript("PRAGMA journal_mode=DELETE; BEGIN EXCLUSIVE;")
        self.assertEqual(self.scan()["unreadable"], [str(ledgers[0])])

    def test_H7_many_askers_big_ledger(self):
        runs = [{"result": f"Order {n} rejected: " + "the shop server said no " * 9} for n in range(10500)]
        self.webhook(*runs)
        self.kanban({})
        self.assertGreater((self.state / "webhooks.json").stat().st_size, 3e6)
        self.assertLess(best_time(self.scan, 0.5 * SLACK), 0.5 * SLACK)
        self.assertEqual([i["count"] for i in self.scan()["issues"]], [10500, 1])
        self.webhook(*runs[:50])
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(len({json.dumps(r) for r in pool.map(lambda _: self.scan(), range(24))}), 1)

    def test_H8_secrets(self):
        for text, parts in SECRETS.items():
            self.webhook({"result": text}, id="h", name=text)
            self.kanban({"title": text, "block_reason": text})
            self.write(self.ledgers[4], {text: {"fail_streak": 1, "last_summary": text}})
            shown = json.dumps([self.scan(), health.failed_tasks(self.state, str(self.brain), 0)], ensure_ascii=False)
            shown = shown.replace(json.dumps(str(self.brain))[1:-1], "")
            self.assertEqual([part for part in parts if part in shown], [], text)
        self.assertEqual(health.redact("call failed api_key=sk-live-9f8e7d6c5b4a, retry"), "call failed api_key=***, retry")
        self.assertEqual(health.redact("no route to user:matkhau@may-chu"), "no route to user:***@may-chu")
        self.assertEqual([health.redact(text) for text in HARMLESS], HARMLESS)
        for cut in range(330, 420):  # our own cut falls inside the key
            self.webhook({"result": "x " * (cut // 2) + "sk-ant-Secret" + "9Z" * 40})
            self.assertNotIn("ecret", self.errors()[0])

    def test_H9_app_hours(self):
        given = [None, 0, "", "x", float("nan"), 0.5, -3, 1, "6", 336, 337, float("inf")]
        self.assertEqual([health.app_hours(value) for value in given], [24] * 5 + [1, 1, 1, 6, 336, 336, 336])

    def test_H10_failed_tasks(self):
        exact = NOW - 5.123456
        self.kanban({"id": "t_b", "updated_at": exact, "block_reason": "token=abc no", "title": "B"},
                    {"id": "t_a", "updated_at": exact, "block_reason": "", "block_kind": "crash"},
                    {"id": "t_0", "updated_at": NOW - 100}, {"id": "t_old", "updated_at": NOW - 101},
                    {"id": "t_x", "brain_root": str(self.brain) + "/"}, {"id": "t_w", "block_kind": "limit"})
        found = health.failed_tasks(self.state, str(self.brain), NOW - 100)
        self.assertEqual([(t["id"], t["error"]) for t in found[:2]], [("t_0", "Boom"), ("t_a", "crash")])
        self.assertEqual(found[2:], [{"id": "t_b", "title": "B", "error": "token=*** no", "at": exact}])
        self.assertEqual(found, health.failed_tasks(self.state, str(self.brain), NOW - 100))
        self.write(self.ledgers[0], "rubbish " * 200)
        for state in (self.state, self.home / "none"):
            self.assertEqual(health.failed_tasks(state, str(self.brain), 0), [])

    def test_table_kanban(self):
        rows = [("failed", "error", NOW - 86400), ("blocked", None, NOW + 90), ("failed", "error", NOW - 86401),
                ("done", "error", NOW), ("failed", "needs_input", NOW), ("blocked", "limit", NOW),
                ("blocked", "acceptance_failed", NOW), ("failed", "error", "junk"), ("failed", "error", None)]
        self.kanban(*({"id": f"t_{n}", "status": s, "block_kind": k, "updated_at": at} for n, (s, k, at) in enumerate(rows)))
        self.assertEqual([e["ref"] for e in self.scan()["issues"][0]["examples"]], ["t_1", "t_0"])

    def test_table_reminder(self):
        self.reminders({"id": "a", "error": "E", "text": "ă" * 200}, {"id": "b", "label": "ok"},
                       {"id": "c", "error": "E", "fired_at": NOW - 86401}, {"id": "d", "error": "E", "fired_at": "soon"})
        examples = self.scan()["issues"][0]["examples"]
        self.assertEqual([(e["ref"], e["title"][:80]) for e in examples], [("a", "ă" * 80)])

    def test_table_loop_and_old_times(self):
        self.write(self.ledgers[4], {"iso": {"fail_streak": 2, "last_summary": "Slow", "last_run": "2025-12-20T09:00:00Z"},
                    "text": {"fail_streak": "1", "last_summary": "S2", "last_run": str(NOW - 5)},
                    "none": {"fail_streak": 1}, "bad": {"auto_paused_reason": "P", "last_summary": "S", "last_run": "?"},
                    "fine": {"fail_streak": 0, "last_summary": "S"}, "odd": 5})
        found = {i["error"]: i["last_at"] for i in self.scan(hours=1)["issues"]}
        self.assertEqual(found, {"Slow": 1766221200, "S2": NOW - 5, health.LOOP_FAILING: 0, "P": 0})

    def test_table_webhook_and_brains(self):
        self.webhook({}, {"status": "ok"}, {"at": NOW - 86401}, {"at": NOW * 1000})
        self.assertEqual(self.scan()["counts"], {"webhook": 1})
        self.reminders({"id": "a", "error": "E"})
        self.assertEqual(health.scan(self.state, lambda: 1 / 0, 24, NOW)["counts"], {"webhook": 1})
        self.assertEqual(health.scan(self.state, [str(self.brain), self.brain], 24, NOW)["counts"], {"reminder": 1, "webhook": 1})

    def test_dirty_ledgers(self):
        self.kanban({})
        for junk in ("", "{", "[]", "7", "null", '{"hooks": 5, "reminders": {}, "incidents": "x"}', "[" * 99999,
                     '{"hooks": [1, null, {"history": 3}, {"history": [4, {"status": "failed"}]}], "reminders": [null, 1]}'):
            for path in self.ledgers[1:]:
                self.write(path, junk)
            self.assertEqual(self.scan()["counts"], {"kanban": 1}, junk[:40])
        self.write(self.state / "webhooks.json", '\ufeff{"hooks": [{"id": 5, "name": {"a": 1}, "history": ['
                   '{"at": %d, "status": "failed", "result": "\\ud800 odd"}]}]}' % NOW)
        self.assertEqual(self.scan()["counts"], {"kanban": 1, "webhook": 1})
        self.assertTrue(json.dumps(self.scan(), ensure_ascii=False).encode("utf-8"))


class Tool(Case):
    def test_H11_H12_text_and_places(self):
        now = int(time.time())
        self.kanban({"id": "t_9f3c21ab", "title": "Soạn thực đơn", "updated_at": now - 20 * 86400})
        self.write(self.state / "incidents.json", {"incidents": [{"status": "open"}]})
        self.assertRegex(self.run_tool()[0], time.strftime(r"(?s)%Y-%m-%d %H:.*Open incidents: 1.*No failures in the last 24 hours"))
        places = {"NAOTA_STATE_DIR": str(self.state), "BRAINS_DIR": str(self.brain.parent)}
        text = self.run_tool("--hours", 720, env=places, places=False)[0]
        self.assertRegex(text, r"(?s)1 time, from kanban.*Boom.*kanban t_9f3c21ab: Soạn thực đơn")
        self.assertIn("Boom", self.run_tool("--hours", 720, env=dict.fromkeys(places, "none"))[0])  # arguments win
        for hours, used in ((0.5, 0.5), (2160, 2160), (-5, 0.1), ("-1e3", 0.1), (0, 0.1), ("nan", 24)):
            self.assertEqual(json.loads(self.run_tool("--json", "--hours", hours)[0])["window_h"], used)
        self.assertEqual(len(json.loads(self.run_tool("--json", "--hours", "1e300")[0])["issues"]), 1)
        self.assertIn("--state-dir", self.run_tool("--help")[0])

    def test_H13_H14_json_and_save(self):
        self.webhook({"at": int(time.time()), "result": "Hết chỗ"})
        for target in (self.home / "báo cáo" / "mới", self.brain):
            for _ in range(2):
                shown = self.run_tool("--json", "--out", target)[0]
                self.assertEqual(json.loads(shown), json.loads((target / "report.json").read_text(encoding="utf-8")))
                self.assertIn("Hết chỗ", shown)
            self.assertIn("Hết chỗ", (target / "report.md").read_text(encoding="utf-8"))
        self.assertEqual(sorted(os.listdir(self.home / "báo cáo" / "mới")), ["report.json", "report.md"])
        self.assertIn("Hết chỗ", self.run_tool("--out", self.brain)[0])

    def test_H14_refusal(self):
        self.webhook({"at": int(time.time()), "result": "Boom"})
        link = self.home / "link"
        # On Windows a junction, which needs no special rights.
        make = ["cmd", "/c", "mklink", "/J", link, self.state] if os.name == "nt" else ["ln", "-s", self.state, link]
        subprocess.run(list(map(str, make)), capture_output=True, check=True)
        before = self.fingerprint()
        for target in (self.state, self.state / "bao-cao", self.brain / ".." / ".." / "state" / "a" / "b", link / "x"):
            shown, said = self.run_tool("--out", target)
            self.assertTrue("outside the state folder" in said and "Boom" in shown, said + shown)
        self.assertEqual(self.fingerprint(), before)
        os.rmdir(link) if os.name == "nt" else link.unlink()  # before cleanup could follow it

    def test_H16_plain_screen_and_home(self):
        self.kanban({"title": "Soạn thực đơn", "updated_at": int(time.time())})
        for option, part in (("--hours=24", "Boom"), ("--json", "Soạn")):
            self.assertIn(part, self.run_tool(option, env={"PYTHONIOENCODING": "ascii"})[0])
        home = {"HOME": str(self.home), "USERPROFILE": str(self.home)}
        args = ("--state-dir", "~/state", "--brains-dir", "~/brains", "--out", "~/ra ngoài")
        self.assertIn("Boom", self.run_tool(*args, env=home, places=False)[0])
        self.assertTrue((self.home / "ra ngoài" / "report.md").exists())


if __name__ == "__main__":
    unittest.main()
