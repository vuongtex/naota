"""Team mandates, through the engine's public face. Numbers in brackets name sections of the requirement."""
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

from _case_runner import case, raises, run_cases
from _fake_mandate_team import ALL, DAY, START, Died, World, body
from mandate_engine import MandateEngine
from said_error import SaidError


@contextmanager
def world(**kw):
    w = World(**kw)
    try:
        yield w, w.engine()
    finally:
        w.close()


def opps(engine, team="t1"):
    return engine.view(team)["opportunities"]


def put(engine, sources, team="t1", **more):
    return engine.save(team, body(sources, **more))


def one_card(w, e, **more):
    """A folder source that has just produced one proposal."""
    w.write("kho/a.txt")
    put(e, ["folder:kho"], autonomy={"propose": ALL}, **more)
    w.look(e)
    w.write("kho/b.txt")
    w.look(e, 61)
    return opps(e)[0]


# -- what may be written

@case("2, L3-1 limits at their edge")
def limits():
    with world() as (w, e):
        fits = {"outcome": "a" * 1000, "scope": "s" * 1000, "metrics": ["m" * 300] * 12,
                "sources": ["test:" + "x" * 395] + [f"folder:f{i}" for i in range(19)]}
        assert len(e.save("t1", fits)["mandate"]["sources"]) == 20
        for field, value, word in (
                ("outcome", "a" * 1001, "outcome"), ("scope", "s" * 1001, "scope"),
                ("metrics", ["m"] * 13, "metrics"), ("metrics", ["m" * 301], "metrics"),
                ("sources", ["test:" + "x" * 396], "sources"), ("sources", [f"folder:f{i}" for i in range(21)], "sources"),
                ("outcome", " ", "outcome"), ("sources", [], ""), ("sources", ["kanban:x"], "kanban:x"), ("sources", ["kanban:"], "kanban:"), ("sources", ["ftp:x"], "ftp:x"),
                ("sources", ["folder:../x"], "../x"), ("sources", ["folder:/etc"], "/etc"),
                ("sources", ["folder:C:\\x"], "C:"), ("sources", ["folder:a\\..\\b"], ".."),
                ("sources", ["folder:\\\\srv\\x"], "srv"), ("sources", ["folder:"], "folder"),
                ("budget", {"jobs_per_day": "ba"}, "jobs_per_day"), ("cadence_min", "x", ""), ("cadence_min", float("nan"), ""),
                ("stop", {"max_open_jobs": []}, ""), ("stop", {"max_open_jobs": float("inf")}, ""), ("status", "revoked", "")):
            err = raises(SaidError, e.save, "t1", {**fits, field: value})
            assert err.status == 400 and word in err.vi and word in err.en, (field, err.vi)
        assert raises(SaidError, e.save, "t1", None).status == 400


@case("2 defaults, clamps, autonomy")
def defaults():
    with world() as (w, e):
        m = e.save("t1", {"outcome": "x", "sources": ["kanban", "kanban", "folder:a/", "folder:a"]})["mandate"]
        assert (m["budget"], m["cadence_min"], m["stop"], m["status"], m["version"]) == (
            {"observe_per_day": 48, "jobs_per_day": 3}, 60, {}, "off", 1)
        assert len(m["sources"]) == 2
        m = put(e, ["kanban"], budget={"observe_per_day": 5000, "jobs_per_day": -4}, cadence_min=1,
                autonomy={"act": ["job_failed", "nonsense"], "propose": ["job_failed", "test_failing"]},
                stop={"max_open_jobs": 2})["mandate"]
        assert m["budget"] == {"observe_per_day": 1000, "jobs_per_day": 0} and m["cadence_min"] == 5
        assert m["autonomy"] == {"act": ["job_failed"], "approve": [], "propose": ["test_failing"]}
        assert m["stop"] == {"max_open_jobs": 2}
        assert put(e, ["kanban"], cadence_min=99999)["mandate"]["cadence_min"] == 7 * 24 * 60
        assert put(e, ["kanban"], cadence_min=0)["mandate"]["cadence_min"] == 60


# -- status

@case("3 status, versions, chat lines; 7 refusals")
def statuses():
    with world() as (w, e):
        assert raises(SaidError, e.set_status, "t1", "revoked").status == 409
        assert raises(SaidError, e.set_status, "t1", "on").status == 400
        put(e, ["kanban"], status="paused")
        assert put(e, ["kanban"], status=None)["mandate"]["status"] == "paused"
        view = e.set_status("t1", "active")
        assert view["mandate"]["version"] == 2 and view["cancelled"] == [] and len(view["versions"]) == 2
        assert w.kinds() == ["mandate_edited", "mandate_edited", "mandate_status"]
        e.set_status("t1", "revoked")
        assert raises(SaidError, e.set_status, "t1", "active").status == 409
        assert raises(SaidError, e.set_status, "t1", "revoked").status == 409
        assert put(e, ["kanban"], status=None)["mandate"]["status"] == "off"


@case("3 revoke clears everything waiting; example 4")
def revoke():
    with world() as (w, e):
        put(e, ["kanban"], autonomy={"approve": ALL}, budget={"jobs_per_day": 1000})
        w.failed = [{"id": f"f{i}", "title": "việc", "error": "x", "at": START - 5} for i in range(70)]
        for _ in range(4):
            w.look(e, 61)
        assert len(w.jobs) == 70 and all(j["status"] == "team_blocked" for j in w.jobs.values())
        w.jobs["job1"]["status"] = "running"
        w.jobs["job2"]["status"] = "team_queued"  # approved, not started
        done = e.set_status("t1", "revoked")
        assert len(done["cancelled"]) == 69 and w.jobs["job1"]["status"] == "running"
        assert all(a["status"] == "closed" for a in w.approvals.values() if a["task_id"] != "job1")
        w.look(e, 61)
        assert len(w.jobs) == 70


@case("3 revoke closes cards and jobs the owner accepted")
def revoke_accepted():
    with world() as (w, e):
        opp = one_card(w, e)
        task = e.decide("t1", opp["opp_id"], "accept")["task_id"]
        w.write("kho/c.txt")
        w.look(e, 61)
        assert opps(e)[0]["status"] == "proposed"
        assert e.set_status("t1", "revoked")["cancelled"] == [task]
        assert opps(e)[0]["status"] == "dismissed"
        assert w.patches[-1][1]["opportunity"]["status"] == "dismissed"
        assert raises(SaidError, e.decide, "t1", opps(e)[0]["opp_id"], "accept").code == "already_decided"


@case("3 revoke finishes later what failed or died")
def revoke_retry():
    with world() as (w, e):
        put(e, ["kanban"], autonomy={"act": ALL})
        w.failed = [{"id": f"f{i}", "title": "v", "error": "x", "at": START} for i in range(3)]
        w.look(e)
        w.breaks["cancel_job"] = RuntimeError("busy")
        assert e.set_status("t1", "revoked")["cancelled"] == []
        w.breaks.clear()
        w.look(w.engine())
        assert {j["status"] for j in w.jobs.values()} == {"cancelled"}


@case("3, 8 revoke while a check runs answers within 2 s and stops the rest")
def revoke_during_look():
    with world() as (w, e):
        gate, inside = threading.Event(), threading.Event()

        def slow(cmd, cwd):
            inside.set()
            gate.wait(20)
            return {"ran": True, "exit": 1, "output": "hỏng", "error": ""}
        w.command = slow
        put(e, ["test:a", "test:b"], autonomy={"act": ALL})
        e.tick()
        assert inside.wait(5)
        start = time.perf_counter()
        e.set_status("t1", "revoked")
        assert time.perf_counter() - start < 2
        gate.set()
        assert e.wait(10)
        assert not w.jobs and not opps(e) and w.commands == ["a"]


@case("L3-3 an edit is looked at next tick and still counts against the day")
def edit_looks_now():
    with world() as (w, e):
        put(e, ["test:a"], budget={"observe_per_day": 2})
        w.look(e)
        w.look(e, 1)
        assert w.commands == ["a"]
        put(e, ["test:b"], budget={"observe_per_day": 2})
        w.look(e)
        assert w.commands == ["a", "b"]
        put(e, ["test:c"], budget={"observe_per_day": 2})
        w.look(e)
        w.look(e, 60)
        assert w.commands == ["a", "b"]
        w.look(e, 24 * 60)
        assert w.commands == ["a", "b", "c"]


@case("L3-4 paused and off")
def paused_off():
    with world() as (w, e):
        opp = one_card(w, e)
        e.set_status("t1", "paused")
        w.write("kho/c.txt")
        w.look(e, 120)
        assert len(opps(e)) == 1
        assert e.decide("t1", opp["opp_id"], "accept")["status"] == "enqueued"
        e.set_status("t1", "active")
        w.look(e)
        assert opps(e)[0]["evidence"] == ["kho/c.txt"]
        e.set_status("t1", "off")
        assert raises(SaidError, e.decide, "t1", opps(e)[0]["opp_id"], "accept").code == "mandate_off"
        assert e.decide("t1", opps(e)[0]["opp_id"], "reject")["status"] == "rejected"


@case("L3-5 two teams in one brain")
def two_teams():
    with world() as (w, e):
        w.write("kho/a.txt")
        put(e, ["folder:kho"], autonomy={"act": ALL}, budget={"jobs_per_day": 1})
        put(e, ["folder:kho"], team="t2", autonomy={"propose": ALL})
        w.look(e)
        w.write("kho/b.txt")
        w.look(e, 61)
        mine, theirs = opps(e)[0], opps(e, "t2")[0]
        assert (mine["status"], theirs["status"]) == ("enqueued", "proposed")
        assert raises(SaidError, e.decide, "t1", theirs["opp_id"], "reject").status == 404
        e.set_status("t1", "revoked")
        assert opps(e, "t2")[0]["status"] == "proposed"


# -- looking

@case("4, example 1: folder baseline, change, rejection, deletion")
def folder_flow():
    with world() as (w, e):
        for name in ("a", "b", ".hidden", ".git/x"):
            w.write(f"kho/phieu-nhap/{name}")
        put(e, ["folder:kho/phieu-nhap"], autonomy={"propose": ["file_changed"]})
        w.look(e)
        assert not opps(e) and e.view("t1")["sources"][0]["state"] == "ok"
        w.write("kho/phieu-nhap/c")
        w.write("kho/phieu-nhap/sub/d")
        w.look(e, 60)
        opp = opps(e)[0]
        assert opp["evidence"] == ["kho/phieu-nhap/c", "kho/phieu-nhap/sub/d"] and "khách nhận hàng" in opp["reason"]
        assert w.chat[-1]["meta"]["opportunity"]["opp_id"] == opp["opp_id"]
        e.decide("t1", opp["opp_id"], "reject")
        w.look(e, 120)
        assert len(opps(e)) == 1
        os.remove(os.path.join(w.root, "kho/phieu-nhap/a"))
        w.write("kho/phieu-nhap/b", "longer")
        w.write("kho/phieu-nhap/.hidden", "longer")
        w.look(e, 60)
        assert opps(e)[0]["evidence"] == ["kho/phieu-nhap/a (đã xoá)", "kho/phieu-nhap/b"]


@case("4, example 6: one an hour, what was held back is not lost")
def hourly():
    with world() as (w, e):
        w.write("kho/0")
        put(e, ["folder:kho"], autonomy={"propose": ALL}, cadence_min=5)
        w.look(e)
        w.write("kho/A")
        w.look(e, 5)
        w.write("kho/B")
        w.look(e, 15)
        w.write("kho/C")
        w.look(e, 44)  # 59 minutes after the card
        assert len(opps(e)) == 1
        w.look(e, 5)
        assert len(opps(e)) == 2
        assert opps(e)[0]["evidence"] == ["kho/B", "kho/C"]


@case("4, example 5: healthy again then broken with the same words is a new matter")
def connection_flow():
    with world() as (w, e):
        up = {"known": True, "ok": True, "label": "Kho hàng", "error": ""}
        down = {**up, "ok": False, "error": "hết giờ chờ"}
        w.connections["kho"] = down
        put(e, ["mcp:kho", "mcp:la"], autonomy={"propose": ALL})
        w.look(e)
        assert len(opps(e)) == 1 and opps(e)[0]["evidence"] == ["mcp:kho hết giờ chờ"]
        w.look(e, 90)
        assert len(opps(e)) == 1
        w.connections["kho"] = up
        w.look(e, 60)
        w.connections["kho"] = down
        w.look(e, 60)
        assert len(opps(e)) == 2
        state = e.view("t1")["sources"][1]
        assert state["state"] == "missing" and "la" in state["missing"]


@case("4, 5, example 2: test source, daily job budget")
def test_flow():
    with world() as (w, e):
        w.command = lambda c, d: {"ran": True, "exit": 1, "output": f"1 failed in 0.{int(w.time) % 7}s", "error": ""}
        put(e, ["test:python kiem/link.py"], autonomy={"act": ALL}, budget={"jobs_per_day": 1})
        w.look(e)
        assert opps(e)[0]["status"] == "enqueued" and w.kicks == 1
        w.look(e, 61)  # only the duration differs
        assert len(opps(e)) == 1
        w.command = lambda c, d: {"ran": True, "exit": 1, "output": "khác hẳn", "error": ""}
        w.look(e, 61)
        assert (opps(e)[0]["status"], len(w.jobs)) == ("proposed", 1)
        w.command = lambda c, d: {"ran": False, "error": "no such file"}
        w.look(e, 61)
        assert "no such file" in e.view("t1")["sources"][0]["missing"] and len(opps(e)) == 2
        w.command = lambda c, d: {"ran": True, "exit": None, "output": "", "error": "quá 120 giây"}
        w.look(e, 61)
        assert "quá 120 giây" in opps(e)[0]["evidence"]


@case("4, L3-6 many failed jobs, the day before switching on")
def kanban_flow():
    with world() as (w, e):
        put(e, ["kanban"], status="off", autonomy={"propose": ALL})
        w.time += 3 * DAY
        now = w.time
        w.failed = [{"id": f"j{i}", "title": f"Việc {i}", "error": "hỏng", "at": now - 100 + i} for i in range(45)]
        w.failed += [{"id": "old", "title": "cũ", "error": "x", "at": now - DAY - 1},
                     {"id": "edge", "title": "vừa kịp", "error": "x", "at": now - DAY + 1}]
        e.set_status("t1", "active")
        w.look(e)
        assert len(opps(e)) >= 20
        for _ in range(3):
            w.look(e, 60)
        refs = [o["ref"] for o in e.store.opportunities("t1")]
        assert sorted(refs) == sorted([f"j{i}" for i in range(45)] + ["edge"])
        w.failed[7]["at"] = w.time + 60  # ran again, failed again with the same words
        w.look(e, 60)
        assert e.view("t1")["opportunities"][0]["ref"] == "j7"


@case("4 a source or a mandate that breaks leaves the others alone; example 3")
def isolation():
    with world() as (w, e):
        w.breaks["connection"] = OSError("hub down")
        w.failed = [{"id": "x", "title": "x", "error": "", "at": START}]
        put(e, ["mcp:kho", "folder:khong-co", "kanban"], autonomy={"propose": ALL})
        put(e, ["kanban"], team="t2", autonomy={"propose": ALL})
        with sqlite3.connect(w.db) as db:
            db.execute("UPDATE team_mandates SET sources_json='{broken', budget_json='' WHERE team_id='t1'")
        db.close()
        w.look(e)
        assert len(opps(e, "t2")) == 1 and e.view("t1")["sources"] == []
        put(e, ["mcp:kho", "folder:khong-co", "kanban"], autonomy={"propose": ALL})
        w.look(e)
        assert [s["state"] for s in e.view("t1")["sources"]] == ["missing", "missing", "ok"] and len(opps(e)) == 1
        w.teams.pop("t1")
        w.teams["t2"]["active"] = False
        n = len(w.chat)
        w.look(e, 500)
        assert len(w.chat) == n


@case("L3-7 a folder that goes and comes back")
def folder_returns():
    with world() as (w, e):
        w.write("kho/a")
        put(e, ["folder:kho"], autonomy={"propose": ALL})
        w.look(e)
        os.rename(os.path.join(w.root, "kho"), os.path.join(w.root, "away"))
        w.look(e, 60)
        assert e.view("t1")["sources"][0]["state"] == "missing"
        os.rename(os.path.join(w.root, "away"), os.path.join(w.root, "kho"))
        w.look(e, 60)
        assert not opps(e)
        w.write("kho/b")
        w.look(e, 60)
        assert opps(e)[0]["evidence"] == ["kho/b"]


@case("4 a huge folder: at least 300 files, cut at a stable place")
def huge_folder():
    with world() as (w, e):
        for i in range(1005):
            w.write(f"kho/{i // 100}/{i:05}")
        put(e, ["folder:kho"], autonomy={"propose": ALL})
        w.look(e)
        row = e.store.latest("t1", "folder", "kho")
        assert row["summary"]["truncated"] and row["summary"]["files"] >= 300
        w.look(e, 60)
        w.write("kho/0/00000a")  # pushes the last listed file out: that one was not deleted
        w.look(e, 60)
        assert len(opps(e)) == 1 and opps(e)[0]["evidence"] == ["kho/0/00000a"]


@case("2 links and junctions do not count")
def links():
    with world() as (w, e):
        outside = os.path.join(w.tmp.name, "outside")
        os.makedirs(os.path.join(outside, "deep"))
        w.write("kho/a")

        def link(at):
            path = os.path.join(w.root, *at.split("/"))
            if sys.platform == "win32":
                subprocess.run(["cmd", "/c", "mklink", "/J", path, outside], check=True, capture_output=True)
            else:
                os.symlink(outside, path)
        link("kho/lien-ket")
        link("tron")
        open(os.path.join(outside, "secret"), "w").close()
        put(e, ["folder:kho", "folder:tron", "folder:tron/deep"])
        w.look(e)
        assert e.store.latest("t1", "folder", "kho")["summary"]["listing"].keys() == {"a"}
        assert [s["state"] for s in e.view("t1")["sources"]] == ["ok", "missing", "missing"]


# -- acting

@case("5 levels: nothing named means watch only")
def watch_only():
    with world() as (w, e):
        w.failed = [{"id": "x", "title": "x", "error": "", "at": START}]
        put(e, ["kanban"])
        n = len(w.chat)
        w.look(e)
        assert (opps(e)[0]["status"], opps(e)[0]["decision"], len(w.chat)) == ("watched", "watch", n)


@case("5 job content and marks")
def job_marks():
    with world() as (w, e):
        w.failed = [{"id": "x", "title": "Giao đơn", "error": "kẹt", "at": START}]
        put(e, ["kanban"], autonomy={"approve": ALL}, scope="chỉ kho Hà Nội")
        w.look(e)
        opp, job = opps(e)[0], w.jobs["job1"]
        assert job["source_ref"] == f"mandate:{opp['opp_id']}" and job["created_by"] == "mandate:t1"
        assert all(part in job["body"] for part in ("chỉ kho Hà Nội", "kẹt", opp["reason"], opp["benefit"], "mục tiêu v1"))
        assert w.approvals["ap1"]["requested_by"] == "mandate:v1" and w.approvals["ap1"]["evidence"] == ["kanban:x kẹt"]
        assert (opp["status"], opp["decision"], opp["approval_id"]) == ("asked", "ask", "ap1")
        assert w.chat[-1]["meta"]["kind"] == "mandate_job" and "chờ bạn duyệt" in w.chat[-1]["text"]


@case("5 no approval card means the job is cancelled; no approval store leaves it waiting")
def approval_failures():
    with world() as (w, e):
        w.failed = [{"id": "x", "title": "x", "error": "", "at": START}]
        w.breaks["ask_approval"] = RuntimeError("no store")
        put(e, ["kanban"], autonomy={"approve": ALL})
        w.look(e)
        assert w.jobs["job1"]["status"] == "cancelled" and opps(e)[0]["status"] == "dismissed"
        w.breaks["ask_approval"] = None
        w.do_ask_approval = lambda *a, **k: ""
        e = w.engine()
        w.failed = [{"id": "y", "title": "y", "error": "", "at": w.time}]
        w.look(e, 60)
        assert w.jobs["job2"]["status"] == "team_blocked" and opps(e)[0]["status"] == "asked"


@case("5 stop at max_open_jobs; rejected and finished jobs do not count")
def stop_level():
    with world() as (w, e):
        put(e, ["kanban"], autonomy={"act": ALL}, budget={"jobs_per_day": 100}, stop={"max_open_jobs": 1})
        w.failed = [{"id": f"j{i}", "title": "x", "error": "", "at": START + i} for i in range(2)]
        w.look(e)
        assert sorted(o["status"] for o in opps(e)) == ["enqueued", "proposed"]
        for n, state in enumerate((("done", ""), ("team_blocked", "rejected"), ("cancelled", ""))):
            for job in w.jobs.values():
                job["status"], job["block_kind"] = state
            w.failed.append({"id": f"k{n}", "title": "x", "error": "", "at": w.time})
            w.look(e, 60)
            assert opps(e)[0]["status"] == "enqueued", state


@case("5 the day's jobs count when opened, not when accepted from a card")
def job_budget():
    with world() as (w, e):
        opp = one_card(w, e, budget={"jobs_per_day": 1})
        e.decide("t1", opp["opp_id"], "accept")
        put(e, ["folder:kho", "kanban"], autonomy={"act": ALL}, budget={"jobs_per_day": 1})
        w.failed = [{"id": "f1", "title": "x", "error": "", "at": w.time}, {"id": "f2", "title": "x", "error": "", "at": w.time}]
        w.look(e)
        assert sorted(o["status"] for o in opps(e)[:2]) == ["enqueued", "proposed"]
        w.failed = [{"id": "f3", "title": "x", "error": "", "at": w.time + DAY}]
        w.look(e, 24 * 60)
        assert opps(e)[0]["status"] == "enqueued"


@case("5 a mandate does not feed on its own failed jobs")
def no_self_feeding():
    with world() as (w, e):
        put(e, ["kanban"], autonomy={"act": ALL})
        w.failed = [{"id": "f1", "title": "x", "error": "", "at": START}]
        w.look(e)
        w.failed = [{"id": "job1", "title": "x", "error": "", "at": w.time}]
        w.look(e, 60)
        assert (opps(e)[0]["ref"], opps(e)[0]["status"]) == ("job1", "proposed")


@case("5 a card lives 48 hours; 8 two pages, one winner")
def card_life():
    with world() as (w, e):
        opp = one_card(w, e)
        assert opp["expires_at"] == w.time + 48 * 3600
        w.look(e, 48 * 60 - 1)
        assert opps(e)[-1]["status"] == "proposed"
        w.look(e, 1)
        assert opps(e)[-1]["status"] == "expired"
        assert w.patches[-1][1]["opportunity"]["status"] == "expired"
        assert raises(SaidError, e.decide, "t1", opp["opp_id"], "accept").code == "already_decided"
        w.write("kho/z")
        w.look(e, 60)
        opp, results = opps(e)[0], []

        def click(choice):
            try:
                results.append(e.decide("t1", opp["opp_id"], choice)["status"])
            except SaidError as err:
                results.append(err.code)
        threads = [threading.Thread(target=click, args=(c,)) for c in ("accept", "reject") * 4]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert results.count("already_decided") == 7


@case("5, 7 accept: failure returns the card, refusals carry their code")
def accept_errors():
    with world() as (w, e):
        opp = one_card(w, e)
        w.breaks["open_job"] = RuntimeError("đĩa đầy")
        err = raises(SaidError, e.decide, "t1", opp["opp_id"], "accept")
        assert "đĩa đầy" in err.vi and opps(e)[0]["status"] == "proposed"
        assert w.patches[-1][1]["opportunity"]["status"] == "proposed"
        w.breaks.clear()
        assert raises(SaidError, e.decide, "t1", opp["opp_id"], "maybe").code == "bad_decision"
        assert raises(SaidError, e.decide, "t1", "op_none", "accept").code == "not_found"
        w.teams["t1"]["active"] = False
        assert raises(SaidError, e.decide, "t1", opp["opp_id"], "accept").code == "team_inactive"
        w.teams["t1"]["active"] = True
        done = e.decide("t1", opp["opp_id"], "accept")
        assert (done["status"], done["decided_by"], done["decision"]) == ("enqueued", "owner", "propose")
        assert w.kicks == 1 and w.jobs[done["task_id"]]["status"] == "team_queued"


@case("L3-8 the app dies at any port call: one job, and never a forgotten opportunity")
def deaths():
    for level, ports in (("act", ("open_job", "post", "kick")), ("approve", ("open_job", "ask_approval", "post")),
                         ("propose", ("post",))):
        for port in ports:
            for before in (True, False):
                with world() as (w, e):
                    w.failed = [{"id": "x", "title": "x", "error": "", "at": START}]
                    put(e, ["kanban"], autonomy={level: ALL})
                    real = getattr(w, "do_" + port)

                    def dying(*a, **k):
                        if not before:
                            real(*a, **k)
                        raise Died()
                    setattr(w, "do_" + port, dying)
                    e = w.engine()
                    hook, threading.excepthook = threading.excepthook, lambda args: None
                    try:
                        w.look(e)
                    finally:
                        threading.excepthook = hook
                    setattr(w, "do_" + port, real)
                    e = w.engine()
                    w.look(e)
                    rest = {"act": "enqueued", "approve": "asked", "propose": "proposed"}[level]
                    assert [o["status"] for o in opps(e)] == [rest], (level, port, before, opps(e))
                    assert len(w.jobs) == (level != "propose") and len(w.approvals) == (level == "approve")


@case("L3-8 dies while accepting, or before a job is known and the mandate is then paused or revoked")
def deaths_then_change():
    with world() as (w, e):
        opp = one_card(w, e)
        real = w.do_open_job

        def dying(*a, **k):
            real(*a, **k)
            raise Died()
        w.do_open_job = dying
        raises(Died, w.engine().decide, "t1", opp["opp_id"], "accept")
        w.do_open_job = real
        e = w.engine()
        w.look(e)
        assert opps(e)[0]["status"] == "enqueued" and len(w.jobs) == 1
    for status in ("paused", "revoked"):
        with world() as (w, e):
            w.failed = [{"id": "x", "title": "x", "error": "", "at": START}]
            put(e, ["kanban"], autonomy={"act": ALL})
            real = w.do_open_job
            w.do_open_job = dying_after(real)
            hook, threading.excepthook = threading.excepthook, lambda args: None
            w.look(w.engine())
            threading.excepthook = hook
            w.do_open_job = real
            e = w.engine()
            e.set_status("t1", status)
            w.look(e)
            if status == "paused":
                assert opps(e)[0]["status"] == "proposed"
                e.decide("t1", opps(e)[0]["opp_id"], "reject")
            assert [j["status"] for j in w.jobs.values()] == ["cancelled"]


def dying_after(real):
    def port(*a, **k):
        real(*a, **k)
        raise Died()
    return port


# -- time and threads

@case("8 no two looks at once; one stuck for 15 minutes gives way and does nothing when it wakes")
def stuck_look():
    with world() as (w, e):
        gates = [threading.Event(), threading.Event()]
        gates[1].set()

        def command(cmd, cwd):
            gates[min(len(w.commands) - 1, 1)].wait(20)
            return {"ran": True, "exit": 1, "output": f"lần {len(w.commands)}", "error": ""}
        w.command = command
        put(e, ["test:a"], autonomy={"act": ALL}, cadence_min=5)
        put(e, ["test:b"], team="t2", status="off")
        e.tick()
        until(lambda: w.commands == ["a"])
        w.time += 14 * 60
        e.tick()
        time.sleep(0.1)
        assert w.commands == ["a"]
        e.set_status("t2", "active")  # another team does not wait for the stuck one
        e.tick()
        until(lambda: "b" in w.commands)
        w.time += 61
        e.tick()
        until(lambda: w.commands.count("a") == 2)
        until(lambda: len(w.jobs) == 1)
        gates[0].set()
        assert e.wait(10)
        assert len(w.jobs) == 1 and len(opps(e)) == 1


def until(test):
    end = time.time() + 10
    while not test():
        assert time.time() < end, "waited too long"
        time.sleep(0.01)


@case("8, 10 a tick with 50 idle teams under 20 ms, the detail page under 50 ms")
def speed():
    teams = [f"t{i}" for i in range(50)]
    with world(teams=teams) as (w, e):
        for t in teams:
            put(e, ["kanban", "folder:kho"], team=t)
        for _ in range(15):
            w.look(e)
        w.look(e)
        took = []
        for _ in range(5):
            start = time.perf_counter()
            e.tick()
            e.wait(20)
            took.append(time.perf_counter() - start)
        assert min(took) < 0.02, took
        start = time.perf_counter()
        page = e.overview("t3")
        assert time.perf_counter() - start < 0.05
        assert page["observing"] and [s["state"] for s in page["sources_state"]] == ["ok", "missing"]
        assert e.overview("nobody") is None


@case("7 a server that does not watch")
def not_watching():
    with world() as (w, e):
        opp = one_card(w, e)
        e = w.engine(watching=False)
        view = put(e, ["folder:kho"], autonomy={"propose": ALL})
        assert view["observing"] is False
        w.look(e, 60)
        assert raises(SaidError, e.decide, "t1", opp["opp_id"], "accept").status == 409
        assert e.trace("t1", opp["opp_id"])["job"] is None
        assert e.decide("t1", opp["opp_id"], "reject")["status"] == "rejected"
        e.set_status("t1", "revoked")


# -- tracing and stored data

@case("6 trace, with the mandate as it was then")
def tracing():
    with world() as (w, e):
        opp = one_card(w, e, scope="bản đầu")
        t = e.trace("t1", opp["opp_id"])
        assert t["job"] is None and t["approvals"] == [] and t["steps"] == [] and t["acceptance"] is None
        for i in range(3):
            put(e, ["folder:kho"], scope=f"bản {i}")
        task = e.decide("t1", opp["opp_id"], "accept")["task_id"]
        for _ in range(5):
            w.look(e, 12 * 60)  # old looks are thinned out meanwhile
        t = e.trace("t1", opp["opp_id"])
        assert (t["mandate"]["version"], t["mandate"]["snapshot"]["scope"]) == (1, "bản đầu")
        assert set(t["mandate"]) == {"team_id", "version", "snapshot", "by", "at"}
        assert t["observation"]["version_key"] == opp["version_key"] and "b.txt" in t["observation"]["summary"]["listing"]
        assert t["job"]["id"] == task and t["steps"][0]["step_id"] == "s1"
        assert t["decision"] == t["opportunity"]["decision"] == "propose"
        assert raises(SaidError, e.trace, "t2", opp["opp_id"]).status == 404


@case("10 looks do not pile up for ever")
def looks_are_trimmed():
    with world() as (w, e):
        w.write("kho/a")
        put(e, ["folder:kho"], cadence_min=5, budget={"observe_per_day": 1000})
        for _ in range(60):
            w.look(e, 60)
        with sqlite3.connect(w.db) as db:
            rows = db.execute("SELECT COUNT(*), SUM(summary_json LIKE '%listing%') FROM mandate_observations").fetchone()
        db.close()
        assert rows[0] <= 26 and rows[1] <= 2, rows


def old_database(w):
    """team.sqlite3 as an earlier version left it, built by hand from section 10."""
    db = sqlite3.connect(w.db)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
      CREATE TABLE teams (id TEXT); INSERT INTO teams VALUES ('t1');
      CREATE TABLE team_mandates (team_id TEXT PRIMARY KEY, version INTEGER NOT NULL, status TEXT NOT NULL,
        outcome TEXT NOT NULL, metrics_json TEXT NOT NULL, sources_json TEXT NOT NULL, scope TEXT NOT NULL,
        budget_json TEXT NOT NULL, cadence_min INTEGER NOT NULL, autonomy_json TEXT NOT NULL, stop_json TEXT NOT NULL,
        updated_by TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL, last_observed_at REAL);
      CREATE TABLE team_mandate_versions (team_id TEXT, version INTEGER, snapshot_json TEXT NOT NULL,
        "by" TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY (team_id, version));
      CREATE TABLE team_mandate_events (id INTEGER PRIMARY KEY AUTOINCREMENT, team_id TEXT NOT NULL,
        kind TEXT NOT NULL, "by" TEXT NOT NULL, detail_json TEXT NOT NULL, at REAL NOT NULL);
      CREATE TABLE mandate_observations (id INTEGER PRIMARY KEY AUTOINCREMENT, team_id TEXT NOT NULL,
        mandate_version INTEGER NOT NULL, source TEXT NOT NULL, ref TEXT NOT NULL, version_key TEXT NOT NULL,
        ok INTEGER NOT NULL, summary_json TEXT NOT NULL, observed_at REAL NOT NULL);
      CREATE TABLE mandate_opportunities (opp_id TEXT PRIMARY KEY, team_id TEXT NOT NULL,
        mandate_version INTEGER NOT NULL, source TEXT NOT NULL, ref TEXT NOT NULL, version_key TEXT NOT NULL,
        kind TEXT NOT NULL, reason TEXT NOT NULL, benefit TEXT NOT NULL, evidence_json TEXT NOT NULL,
        decision TEXT NOT NULL, status TEXT NOT NULL, task_id TEXT NOT NULL, approval_id TEXT NOT NULL,
        observation_id INTEGER NOT NULL, message_id INTEGER NOT NULL, created_at REAL NOT NULL,
        expires_at REAL NOT NULL, decided_by TEXT NOT NULL, updated_at REAL NOT NULL,
        UNIQUE (team_id, source, ref, version_key));""")
    past = START - 7200
    sources = ["folder:kho", "kanban", "mcp:kho", "mcp:moi", "test:kiem"]
    db.execute("INSERT INTO team_mandates VALUES ('t1',4,'active','giữ khách','',?,'','',60,?,'','owner',?,?,?)",
               (json.dumps(sources), json.dumps({"act": ALL}), past - 9 * DAY, past - 9 * DAY, past))
    db.execute("INSERT INTO team_mandate_versions VALUES ('t1',4,?,'owner',?)", (json.dumps({"status": "active"}), past))
    db.execute("INSERT INTO team_mandate_events (team_id,kind,by,detail_json,at) VALUES ('t1','status','owner','',?)".replace(
        ",by,", ',"by",'), (past,))
    seen = [("folder", "kho", "abc123", 1, {"files": 1, "listing": {"a": [1, int(START)]}, "truncated": False}),
            ("folder", "kho", "zzz", 1, {"files": 0, "listing": {}, "truncated": False, "suppressed": True}),
            ("kanban", "kanban", "k9", 1, {"failed": 2}), ("mcp", "kho", "down:77aa", 1, {"label": "Kho", "ok": False}),
            ("mcp", "moi", "ok", 1, {"label": "Mới", "ok": True}), ("test", "kiem", "exit:2:99ff", 1, {"exit": 2})]
    for source, ref, key, ok, summary in seen:
        db.execute("INSERT INTO mandate_observations (team_id,mandate_version,source,ref,version_key,ok,summary_json,"
                   "observed_at) VALUES ('t1',4,?,?,?,?,?,?)", (source, ref, key, ok, json.dumps(summary), past))
    db.execute("INSERT INTO mandate_opportunities VALUES ('op_old','t1',4,'kanban','j1','oldkey','job_failed','r','b',"
               "'','enqueue','enqueued','job_old','',3,12,?,?,'',?)", (past, past + 2 * DAY, past))
    db.commit()
    db.close()


@case("10 data of an earlier version: read, and the first look raises nothing")
def old_data():
    with world() as (w, e):
        old_database(w)
        w.write("kho/a")
        w.failed = [{"id": "j1", "title": "x", "error": "e", "at": START - 7300},
                    {"id": "j2", "title": "x", "error": "e", "at": START - 7400}]
        w.connections = {"kho": {"known": True, "ok": False, "label": "Kho", "error": "tắt"},
                         "moi": {"known": True, "ok": True, "label": "Mới", "error": ""}}
        w.command = lambda c, d: {"ran": True, "exit": 2, "output": "hỏng", "error": ""}
        view = e.view("t1")
        assert view["mandate"]["metrics"] == [] and view["opportunities"][0]["evidence"] == []
        w.look(e)
        assert [s["state"] for s in e.view("t1")["sources"]] == ["ok"] * 5
        assert len(opps(e)) == 1, opps(e)
        w.look(e, 60)
        assert len(opps(e)) == 1
        w.write("kho/b")
        w.connections["moi"]["ok"] = False
        w.failed.append({"id": "j3", "title": "x", "error": "e", "at": w.time})
        w.command = lambda c, d: {"ran": True, "exit": 3, "output": "hỏng", "error": ""}
        w.look(e, 60)
        assert sorted(o["source"] for o in opps(e)) == ["folder", "kanban", "kanban", "mcp", "test"]
        w.jobs["job_old"] = {"status": "team_queued", "title": "x"}
        assert "job_old" in e.set_status("t1", "revoked")["cancelled"]
        with sqlite3.connect(w.db) as db:
            assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            assert db.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 1
        db.close()


# -- the addresses

@case("10 routes; 7 status codes")
def routes():
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from mandate_routes import make_mandate_router
    import asyncio
    with world() as (w, e):
        async def run_in_team(team_id, brain, work):
            if team_id not in w.teams or brain != "brain":
                raise HTTPException(404, "no team")
            return await asyncio.to_thread(work)
        app = FastAPI()
        app.include_router(make_mandate_router(e, run_in_team))
        web = TestClient(app)
        at = "/teams/t1/mandate"
        empty = web.get(at).json()
        assert empty == {"ok": True, "mandate": None, "sources": [], "opportunities": [], "versions": [], "observing": True}
        assert web.get("/teams/t9/mandate").status_code == 404 and web.get(at + "?brain=x").status_code == 404
        bad = web.put(at, json={"sources": ["kanban"]})
        assert bad.status_code == 400 and "outcome" in bad.json()["error"]
        assert web.put(at, content=b"\xff{").status_code == 400
        assert web.post(at + "/status", json={"status": "active"}).status_code == 409
        w.write("kho/a")
        got = web.put(at, json=body(["folder:kho"], autonomy={"propose": ALL})).json()
        assert got["sources"] == [{"source": "folder:kho", "state": "never", "missing": "", "observed_at": None}]
        assert set(got["mandate"]) == set("team_id version status outcome metrics sources scope budget cadence_min autonomy "
                                          "stop updated_by created_at updated_at last_observed_at".split())
        assert web.post(at + "/status", json=["x"]).status_code == 400
        w.look(e)
        w.write("kho/b")
        w.look(e, 60)
        opp = web.get(at).json()["opportunities"][0]
        assert set(opp) == set("opp_id team_id mandate_version source ref version_key kind reason benefit evidence decision "
                               "status task_id approval_id created_at expires_at decided_by".split())
        assert (opp["source"], opp["ref"]) == ("folder", "kho")
        decide = f"{at}/opportunities/{opp['opp_id']}/decide"
        assert web.post(decide, json={"decision": "x"}).json()["error"] == "bad_decision"
        assert web.post(f"/teams/t2/mandate/opportunities/{opp['opp_id']}/decide", json={"decision": "accept"}).status_code == 404
        assert web.post(decide, json={"decision": "accept"}).json()["opportunity"]["status"] == "enqueued"
        assert web.post(decide, json={"decision": "accept"}).status_code == 409
        assert web.get(f"{at}/trace/{opp['opp_id']}").json()["trace"]["job"]["status"] == "team_queued"
        assert web.get(f"{at}/trace/op_x").json()["error"] == "not_found"
        assert web.post(at + "/status", json={"status": "revoked"}).json()["cancelled"] == ["job1"]


# -- what the owner is used to (loi-noi.md, part A)

GOAL = "Gắn với mục tiêu: khách nhận hàng đúng hẹn"


@case("A1 the job board is 'kanban' in both columns, in old rows and in new ones")
def board_row():
    with world() as (w, e):
        old_database(w)
        assert [s for s in e.view("t1")["sources"] if s["source"] == "kanban"][0]["state"] == "ok"
        w.failed = [{"id": "j9", "title": "x", "error": "e", "at": START}]
        w.look(e)
        with sqlite3.connect(w.db) as db:
            assert db.execute("SELECT DISTINCT ref FROM mandate_observations WHERE source='kanban'").fetchall() == [("kanban",)]
        db.close()
        opp = opps(e)[0]
        assert (opp["source"], opp["ref"]) == ("kanban", "j9")
        assert e.trace("t1", opp["opp_id"])["observation"]["ref"] == "kanban"


@case("A2 versions go out oldest first")
def version_order():
    with world() as (w, e):
        for _ in range(3):
            view = put(e, ["kanban"])
        assert [v["version"] for v in view["versions"]] == [1, 2, 3]


@case("A3 the decision in a trace is the word itself")
def decision_word():
    for level, want in ((None, "watch"), ("propose", "propose"), ("approve", "ask"), ("act", "enqueue")):
        with world() as (w, e):
            w.failed = [{"id": "x", "title": "x", "error": "", "at": START}]
            put(e, ["kanban"], autonomy={level: ALL} if level else {})
            w.look(e)
            assert e.trace("t1", opps(e)[0]["opp_id"])["decision"] == want


@case("A4 only the five codes stand bare in `error`; anything else is a sentence")
def bare_codes():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from mandate_routes import make_mandate_router
    with world() as (w, e):
        async def run_in_team(team_id, brain, work):
            return work()
        app = FastAPI()
        app.include_router(make_mandate_router(e, run_in_team))
        web, at = TestClient(app), "/teams/t1/mandate"

        def error(answer, status):
            got = answer.json()
            assert answer.status_code == status and got["ok"] is False and got["message"], got
            return got["error"]
        assert error(web.post(at + "/status", json={"status": "active"}), 409) == "nhóm chưa có mục tiêu"
        assert error(web.post(at + "/status", json={"status": "on"}), 400) == "Trạng thái không hợp lệ"
        assert error(web.put(at, json={}), 400) == "Mục tiêu chưa hợp lệ: thiếu mục tiêu (outcome)"
        opp = one_card(w, e)
        decide = f"{at}/opportunities/{opp['opp_id']}/decide"
        assert error(web.post(at + "/opportunities/op_x/decide", json={"decision": "accept"}), 404) == "not_found"
        assert error(web.post(decide, json={"decision": "x"}), 409) == "bad_decision"
        w.teams["t1"]["active"] = False
        assert error(web.post(decide, json={"decision": "accept"}), 409) == "team_inactive"
        w.teams["t1"]["active"] = True
        w.breaks["open_job"] = RuntimeError("đĩa đầy")
        assert error(web.post(decide, json={"decision": "accept"}), 500).startswith("Không mở được việc")
        e.set_status("t1", "off")
        assert error(web.post(decide, json={"decision": "accept"}), 409) == "mandate_off"
        web.post(decide, json={"decision": "reject"})
        assert error(web.post(decide, json={"decision": "reject"}), 409) == "already_decided"
        e.set_status("t1", "revoked")
        assert error(web.post(at + "/status", json={"status": "off"}), 409) == (
            "mục tiêu đã thu hồi; viết lại mục tiêu mới để dùng tiếp")


@case("A5 reasons, benefits and evidence of the four kinds, word for word")
def kind_sentences():
    with world() as (w, e):
        w.write("kho/nhap/a")
        w.failed = [{"id": "j1", "title": "Giao đơn", "error": "hết giờ", "at": START}]
        w.connections["pos"] = {"known": True, "ok": False, "label": "Kho hàng", "error": "mất mạng"}
        w.command = lambda c, d: {"ran": True, "exit": 2, "output": "dòng 1\ndòng 2\n", "error": ""}
        put(e, ["folder:kho/nhap", "kanban", "mcp:pos", "test:python kiem.py"], autonomy={"propose": ALL})
        w.look(e)
        os.remove(os.path.join(w.root, "kho/nhap/a"))
        for i in range(12):
            w.write(f"kho/nhap/b{i:02}")
        w.look(e, 61)
        got = {o["kind"]: (o["reason"], o["benefit"], o["evidence"]) for o in opps(e)}
        assert got == {
            "file_changed": (f"tài liệu trong thư mục được giao thay đổi: 13 tệp trong 'kho/nhap' thay đổi. {GOAL}",
                             "cập nhật kịp theo dữ liệu mới",
                             ["kho/nhap/a (đã xoá)"] + [f"kho/nhap/b{i:02}" for i in range(9)]),
            "job_failed": (f'việc Kanban của bộ não bị lỗi hay bị chặn: việc "Giao đơn" đang lỗi: hết giờ. {GOAL}',
                           "gỡ việc đang kẹt trước khi ảnh hưởng tiếp", ["kanban:j1 hết giờ"]),
            "test_failing": (f"lệnh kiểm tra đang báo lỗi: lệnh kiểm tra `python kiem.py` trả mã 2. {GOAL}",
                             "sửa lỗi trước khi tới tay khách", ["test:python kiem.py exit 2", "dòng 1", "dòng 2"]),
            "connection_down": (f"kết nối được giao đang lỗi: kết nối Kho hàng đang lỗi. {GOAL}",
                                "khôi phục nguồn dữ liệu của nhóm", ["mcp:pos mất mạng"])}
        assert any(m["text"] == f"Cơ hội theo mục tiêu: {got['job_failed'][0]}" for m in w.chat)
    with world() as (w, e):  # long values are cut, and a file never loses its "(đã xoá)"
        e.save("t1", {"outcome": "k" * 1000, "sources": ["kanban"], "status": "active"})
        w.failed = [{"id": "j1", "title": "t" * 900, "error": "e" * 9000, "at": START}]
        w.look(e)
        assert len(opps(e)[0]["reason"]) < 900 and len(opps(e)[0]["evidence"][0]) < 300


@case("A5 the job: title, body, chat line, the reason of a cancelled one")
def job_sentences():
    for level, tail in (("act", ""), ("approve", " (chờ bạn duyệt)")):
        with world() as (w, e):
            w.failed = [{"id": "j1", "title": "Giao đơn", "error": "hết giờ", "at": START}]
            put(e, ["kanban"], autonomy={level: ALL}, scope="" if level == "act" else "chỉ kho Hà Nội")
            w.look(e)
            opp, job = opps(e)[0], w.jobs["job1"]
            title = "[Mục tiêu] Việc Kanban của bộ não bị lỗi hay bị chặn: j1"
            look = e.trace("t1", opp["opp_id"])["observation"]["id"]
            assert job["title"] == title
            assert job["body"] == (
                f"{opp['reason']}\n\nLợi ích dự kiến: gỡ việc đang kẹt trước khi ảnh hưởng tiếp.\n"
                f"Phạm vi được giao: {'(theo mục tiêu)' if level == 'act' else 'chỉ kho Hà Nội'}\n"
                f"Bằng chứng:\n- kanban:j1 hết giờ\n\nDấu vết: mục tiêu v1 -> quan sát #{look} -> cơ hội "
                f"{opp['opp_id']} (kanban:j1 @ {opp['version_key']}).")
            assert w.chat[-1]["text"] == f'Mục tiêu phòng ban mở việc "{title}"{tail}. Lý do: {opp["reason"]}'
            e.set_status("t1", "revoked")
            assert job["cancel_reason"] == "mục tiêu phòng ban đã thu hồi"


@case("A5 chat lines about the mandate, missing sources, refusals")
def other_sentences():
    with world() as (w, e):
        w.command = lambda c, d: {"ran": False, "error": "không thấy python" if c == "a" else ""}
        put(e, ["folder:kho", "mcp:pos", "test:a", "test:b"])
        w.look(e)
        assert [s["missing"] for s in e.view("t1")["sources"]] == [
            "không có thư mục 'kho' trong bộ não", "chưa có kết nối 'pos'", "không thấy python", "lệnh không chạy được"]
        for status in ("paused", "active", "off", "revoked"):
            e.set_status("t1", status)
        assert [m["text"] for m in w.chat] == ["Chủ nhóm đã cập nhật mục tiêu phòng ban (bản 1)."] + [
            f"Chủ nhóm đã {word} mục tiêu phòng ban." for word in ("tạm dừng", "bật", "tắt", "thu hồi")]
        for change, said in (
                ({"outcome": ""}, "thiếu mục tiêu (outcome)"), ({"sources": ["ftp:x"]}, "nguồn không hợp lệ: ftp:x"),
                ({"sources": ["folder:../x"]}, "nguồn không hợp lệ: folder:../x"),
                ({"sources": []}, "cần ít nhất một nguồn được giao"),
                ({"budget": {"observe_per_day": "x"}}, "ngân sách observe_per_day phải là số"),
                ({"cadence_min": "x"}, "chu kỳ quan sát phải là số phút"),
                ({"stop": {"max_open_jobs": "x"}}, "giới hạn việc mở phải là số"),
                ({"status": "revoked"},
                 "sửa mục tiêu chỉ đặt được trạng thái tắt, bật hay tạm dừng; thu hồi dùng nút Thu hồi")):
            assert raises(SaidError, e.save, "t1", {**body(["kanban"]), **change}).vi == "Mục tiêu chưa hợp lệ: " + said


@case("7 every sentence exists in both languages, chosen by pick alone")
def both_languages():
    with world() as (w, e):
        e.pick = e.ports["pick"] = lambda vi, en: en
        opp = one_card(w, e)
        assert "1 file(s) in 'kho' changed" in opp["reason"] and opp["evidence"] == ["kho/b.txt"]
        assert isinstance(e, MandateEngine) and w.chat[-1]["text"].startswith("Opportunity for the mandate")


if __name__ == "__main__":
    run_cases()
