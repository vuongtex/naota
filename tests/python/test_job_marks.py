"""Tests for job_marks.py, through its public face only. Run: python tests/python/test_job_marks.py"""
from _paths import SERVER  # noqa: F401
import itertools, sqlite3, tempfile, unittest  # noqa: E401 (compact imports and helpers: this file has a size ceiling)
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from job_marks import DB_NAME, MAX_IDS_PER_REQUEST, JobMarks, split_jobs


def key(name): return name.replace("\\", "/").rstrip("/").split("/")[-1].lower()  # the caller's name-to-key conversion
def en(vi, en): return en
def done(*ids): return [{"id": job_id, "bucket": "done"} for job_id in ids]
def ids_of(jobs): return [job["id"] for job in jobs]


class JobMarksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "state"  # does not exist yet: a new machine
        ticks = itertools.count(1000)
        self.marks = JobMarks(self.dir, key, now=lambda: next(ticks))

    def post(self, **body):
        return self.marks.handle(body, en)

    def sql(self, statement):
        self.dir.mkdir(exist_ok=True)
        with closing(sqlite3.connect(self.dir / DB_NAME)) as conn, conn:
            return conn.execute(statement).fetchall()

    def test_B1_revived_job_shows_again_and_old_mark_returns(self):
        self.marks.set("brain", ["kanban:k7"], "deleted")
        self.marks.set("brain", ["team:q4"], "archived")
        marks = self.marks.read()
        live = [{"id": "kanban:k7", "bucket": "waiting"}, {"id": "team:q4", "bucket": "running"}]
        self.assertEqual((split_jobs(live, marks), self.marks.read()), ((live, []), marks))  # shown, marks not lifted
        visible, archive = split_jobs(done("kanban:k7", "team:q4"), marks)
        self.assertEqual((visible, ids_of(archive), archive[0]["archived_at"]), ([], ["team:q4"], 1001))

    def test_B2_visible_keeps_caller_order(self):
        jobs = done("p", "q") + [{"id": "r", "bucket": "running"}] + done("s")
        marks = {"q": {"state": "archived", "at": 5}, "r": {"state": "archived", "at": 6}}
        self.assertEqual(ids_of(split_jobs(jobs, marks)[0]), ["p", "r", "s"])

    def test_B3_marking_again_takes_a_new_time(self):
        for job_id, state in (("a", "archived"), ("b", "archived"), ("a", ""), ("a", "archived")):
            self.marks.set("brain", [job_id], state)
        self.assertEqual(ids_of(split_jobs(done("b", "a"), self.marks.read())[1]), ["a", "b"])
        self.marks.set("brain", ["b"], "deleted")
        self.assertEqual(self.marks.read()["b"], {"state": "deleted", "at": 1003})

    def test_B4_archive_size_default_50_or_callers_number(self):
        marks = {f"j{n}": {"state": "archived", "at": n} for n in range(501)}
        jobs, team = done(*marks), split_jobs(done(*marks), marks, 500)[1]
        self.assertEqual(ids_of(split_jobs(jobs[:51], marks)[1]), [f"j{n}" for n in range(50, 0, -1)])
        self.assertEqual(len(split_jobs(jobs, marks, None)[1]), 50)
        self.assertEqual((len(team), team[0]["id"], team[-1]["id"]), (500, "j500", "j1"))

    def test_B5_one_send_of_500_is_written_whole_and_ceiling_cuts_the_rest(self):
        ids = [f"team:q{n}" for n in range(500)]
        self.assertEqual(self.post(ids=ids, state="deleted"), (200, {"ok": True, "changed": 500}))
        self.assertEqual(split_jobs(done(*ids), self.marks.read(), 500), ([], []))  # example 3: gone everywhere
        huge = [f"run:{n}" for n in range(MAX_IDS_PER_REQUEST + 1)]
        changed, stored = self.post(brain="big", ids=huge, state="archived")[1]["changed"], self.marks.read("big")
        self.assertEqual((changed, len(stored), huge[-2] in stored, huge[-1] in stored, MAX_IDS_PER_REQUEST >= 500),
                         (MAX_IDS_PER_REQUEST, MAX_IDS_PER_REQUEST, True, False, True))

    def test_B6_brain_defaults_and_goes_through_the_callers_key(self):
        self.post(ids=["goal:g1"], state="archived")
        self.post(brain="/data/Shop/", ids=["goal:g2"], state="archived")
        self.assertEqual(self.sql("SELECT brain, job_id FROM job_marks ORDER BY 2"), [("brain", "goal:g1"), ("shop", "goal:g2")])
        # Two spellings give one set; and (section 2) each brain has its own marks.
        self.assertEqual((list(self.marks.read("C:\\data\\shop")), list(self.marks.read())), (["goal:g2"], ["goal:g1"]))

    def test_B7_number_ids_become_text_and_blank_only_is_not_an_error(self):
        self.assertEqual(self.post(ids=[17, "", "  ", None], state="archived")[1], {"ok": True, "changed": 1})
        marks = self.marks.read()
        self.assertEqual((list(marks), ids_of(split_jobs(done(17), marks)[1])), (["17"], [17]))
        self.assertEqual(self.post(ids=["", "   "], state="deleted"), (200, {"ok": True, "changed": 0}))

    def test_B8_changed_counts_written_ids_or_marks_really_lifted(self):
        first, again = (self.marks.set("brain", ids, "archived") for ids in (["a", "b"], ["a", "b", "c"]))
        self.assertEqual((first, again), (2, 3))  # ids that already carry the mark still count
        self.assertEqual(self.post(ids=["a", "never-marked"], state="")[1], {"ok": True, "changed": 1})
        self.assertEqual(self.post(ids=["never-marked"])[1], {"ok": True, "changed": 0})  # section 2: no error

    def test_B9_missing_id_and_unknown_state_stay_visible_archive_keeps_fields(self):
        jobs = [{"bucket": "done", "title": "no id"}, {"id": "x", "bucket": "done"}, {"id": "y", "bucket": "done"},
                {"id": "z", "bucket": "done", "title": "Report", "extra": [1]}]
        marks = {"x": {"state": "pinned", "at": 1}, "y": "archived", "z": {"state": "archived", "at": 9}}
        self.assertEqual(split_jobs(jobs, marks), (jobs[:3], [{**jobs[3], "archived_at": 9}]))
        self.assertNotIn("archived_at", jobs[3])  # section 7: the caller's job is never edited

    def test_B10_new_machine_and_stores_written_by_earlier_versions(self):
        self.assertEqual((self.marks.read(), self.dir.exists()), ({}, False))  # reading creates nothing
        self.sql("CREATE TABLE job_marks (brain TEXT, job_id TEXT, state TEXT, at INTEGER, PRIMARY KEY (brain, job_id))")
        self.sql("CREATE TABLE someone_else AS SELECT 'keep' AS x")
        self.sql("INSERT INTO job_marks VALUES ('brain','workflow:w1','archived',1766400000), ('brain','run:8','deleted',1766400060)")
        old = {"workflow:w1": {"state": "archived", "at": 1766400000}, "run:8": {"state": "deleted", "at": 1766400060}}
        self.assertEqual(self.marks.read(), old)
        self.assertEqual(ids_of(split_jobs(done("run:8", "workflow:w1", "kanban:t91"), old)[0]), ["kanban:t91"])
        changed = self.post(ids=["run:8", "kanban:t91"], state="archived")[1]["changed"]
        self.assertEqual((changed, len(self.marks.read())), (2, 3))  # one row replaced, one added, no migration
        self.assertEqual(self.sql("SELECT x FROM someone_else"), [("keep",)])  # other units' tables untouched

    def test_s3_bad_requests_get_400_in_the_owners_language(self):
        for body in ({"state": "archived"}, {"ids": [], "state": "archived"}, {"ids": "kanban:t91", "state": "archived"},
                     {"ids": ["a"], "state": "pinned"}, None, "not json"):
            said_vi, said_en = (self.marks.handle(body, pick) for pick in (lambda vi, en: vi, en))
            self.assertEqual((said_en[0], said_en[1]["ok"], said_vi != said_en), (400, False, True), body)
        self.assertFalse((self.dir / DB_NAME).exists())  # nothing was written
        self.assertEqual(self.post(ids=["", "a"], state="archived")[1]["changed"], 1)  # blank id skipped

    def test_s3_a_batch_is_written_whole_or_not_at_all(self):
        self.marks.set("brain", ["seed"], "archived")
        self.sql("CREATE TRIGGER stop BEFORE INSERT ON job_marks WHEN NEW.job_id='boom' BEGIN SELECT RAISE(ABORT, 'x'); END")
        status, payload = self.post(ids=["a", "boom", "c"], state="deleted")
        self.assertEqual((status, payload["ok"], list(self.marks.read())), (500, False, ["seed"]))

    def test_s5_broken_store_reads_as_no_marks(self):
        self.dir.mkdir()
        (self.dir / DB_NAME).write_bytes(b"this is not a database" * 100)
        self.assertEqual(split_jobs(done("team:q1"), self.marks.read()), (done("team:q1"), []))
        self.assertEqual(self.post(ids=["team:q1"], state="archived")[0], 500)

    def test_s5_post_jobs_marks_route(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app = FastAPI()
        app.include_router(self.marks.router(en))
        reply = TestClient(app).post("/jobs/marks", json={"brain": "Shop", "ids": ["kanban:t91"], "state": "archived"})
        self.assertEqual((reply.status_code, reply.json()), (200, {"ok": True, "changed": 1}))
        reply = TestClient(app).post("/jobs/marks", content=b"{not json")
        self.assertEqual((reply.status_code, reply.json()["ok"], list(self.marks.read("shop"))), (400, False, ["kanban:t91"]))

    def test_tech_many_threads_write_the_same_store(self):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: self.marks.set("brain", [f"t{n}:{i}" for i in range(50)], "archived"), range(8)))
        self.assertEqual(len(self.marks.read()), 400)


if __name__ == "__main__":
    unittest.main()
