"""The machine dies at every seam between the three stores; and data of older versions."""
import json
import sqlite3

from test_acceptance_flow import FILE, LOOK, TEXT, Case
from team_world import Crash, refused, run

import acceptance_store

PORTS = ("finish_task", "requeue_task", "block_task", "add_repair_step", "post_system",
         "edit_meta", "signal")
STORE = ("save", "add_checks", "add_intent", "mark_intent", "close_intent")
SEAMS = [(name, when) for name in PORTS + STORE for when in ("before", "after")]


def arm(case, name, when, skip):
    """Make the case die at the (skip+1)-th call of a port or a store write."""
    owner = case.world if name in PORTS else case.astore
    real, left = getattr(owner, name), [skip]

    def dying(*args, **more):
        if left[0]:
            left[0] -= 1
            return real(*args, **more)
        delattr(owner, name)
        if when == "after":
            real(*args, **more)
        raise Crash(name)
    setattr(owner, name, dying)


def disarm(case):
    for name in PORTS:
        case.world.__dict__.pop(name, None)


def crash_everywhere(make, act, verify):
    """Run `act` dying at every seam; `verify(case, died)` after the machine came back."""
    count = 0
    for name, when in SEAMS:
        for skip in range(4):
            with make() as case:
                arm(case, name, when, skip)
                died = False
                try:
                    act(case)
                except Crash:
                    died = True
                disarm(case)
                if not died:
                    break
                case.restart()
                for _ in range(2):  # mending twice changes nothing more
                    case.acceptance.sweep()
                    case.world.run_later()
                assert case.astore.pending_intent(case.job) is None, (name, when, skip)
                verify(case, (name, when, skip))
                count += 1
    return count


def waiting():
    case = Case([LOOK, FILE])
    case.write()
    case.finish("Kết quả")
    return case


def pressed(decision):
    def act(case):
        case.sent = case.card(decision, note="ghi chú")
        case.acceptance.decide(case.job, case.sent)
    return act


def test_accept_survives():  # N32, example 5
    def verify(c, seam):
        started = c.task["status"] == "done"
        if not started:  # died before the decision was written down
            assert c.shape["status"] == "review" and not c.world.lines("acceptance_decided"), seam
        answer = c.acceptance.decide(c.job, c.sent)
        assert answer["ok"] and answer == c.acceptance.decide(c.job, c.sent), seam
        assert c.task["status"] == "done" and c.shape["status"] == "accepted", seam
        assert c.shape["completion_valid"], seam
        assert len(c.world.lines("acceptance_decided")) == 1, seam
        assert c.world.calls.count("finish_task") == 1, seam
        assert c.world.signals == [(True, f"acceptance:{c.job}:1:accept")], seam
        assert len(c.world.letters) == 1 and len(c.world.phones) == 1, seam
        assert c.world.lines("acceptance_review")[0]["meta"]["acceptance"]["status"] == (
            "accepted"), seam
        assert c.world.messages[c.shape["result_msg_id"]]["meta"]["job_result"], seam
    assert crash_everywhere(waiting, pressed("accept"), verify) >= 16


def test_reject_survives():  # N32, N28
    def verify(c, seam):
        c.acceptance.decide(c.job, c.sent)
        assert c.task["status"] == "team_queued" and c.shape["status"] == "fixing", seam
        assert [s["status"] for s in c.world.steps[c.job]] == ["continued", "waiting"], seam
        assert len(c.world.lines("acceptance_decided")) == 1 and c.world.signals == [], seam
        assert c.world.calls.count("requeue_task") == 1 and len(c.world.letters) == 1, seam
    assert crash_everywhere(waiting, pressed("reject"), verify) >= 12


def test_reject_at_the_cap_survives():  # N28, N32
    def make():
        case = waiting()
        case.world.cap_left = 0
        return case

    def verify(c, seam):
        c.acceptance.decide(c.job, c.sent)
        assert c.task["block_kind"] == "cap_reached" and len(c.world.steps[c.job]) == 1, seam
        logged = [e for e in c.store.events(c.tid) if e["kind"] == "cap_blocked"]
        assert len(logged) == 1, seam
    crash_everywhere(make, pressed("reject"), verify)


def check_case(criteria, rounds=2):
    def make():
        case = Case(criteria, rounds)
        case.write()
        case.message = case.world.work(case.job, "Kết quả")
        return case

    def act(case):
        case.acceptance.job_finished(case.job, case.message)
        case.world.run_later()

    def mended(verify):
        def again(case, seam):
            if case.task["status"] == "team_running":  # the job itself never reached us
                act(case)
            verify(case, seam)
        return again
    return make, act, mended


def test_machine_pass_survives():  # N32, N33, N19
    make, act, mended = check_case([TEXT])

    def verify(c, seam):
        assert c.task["status"] == "done" and c.shape["status"] == "passed", seam
        line, = c.world.lines("acceptance_result")
        assert line["meta"]["verdict"] == "pass", seam
        assert c.world.calls.count("finish_task") == 1 and c.world.letters == [], seam
        assert c.world.signals == [(True, f"acceptance:{c.job}:1:objective_pass")], seam
    assert crash_everywhere(make, act, mended(verify)) >= 14


def test_failed_check_survives():  # N19, N21, N22, N23
    lacking = {**TEXT, "must_contain": ["voucher"]}
    make, act, mended = check_case([lacking])

    def fixing(c, seam):
        assert c.task["status"] == "team_queued" and c.shape["rounds_used"] == 1, seam
        assert len(c.world.steps[c.job]) == 2, seam
        assert len(c.world.lines("acceptance_result")) == 1 and c.world.letters == [], seam
    assert crash_everywhere(make, act, mended(fixing)) >= 8
    make, act, mended = check_case([lacking], 0)

    def failed(c, seam):
        assert c.task["block_kind"] == "acceptance_failed" and len(c.world.letters) == 1, seam
        assert len(c.world.lines("acceptance_result")) == 1 == len(c.world.signals), seam
    crash_everywhere(make, act, mended(failed))
    make, act, mended = check_case([LOOK])

    def review(c, seam):
        assert c.task["block_kind"] == "acceptance_review" and len(c.world.letters) == 1, seam
        card, = c.world.lines("acceptance_review")
        assert c.shape["message_id"] == card["id"] and c.decide()["ok"], seam
    crash_everywhere(make, act, mended(review))


def die_before_finish(case):
    arm(case, "finish_task", "before", 0)
    try:
        case.decide()
    except Crash:
        pass
    disarm(case)
    case.restart()


def test_product_or_request_changed_while_down():  # N33
    with waiting() as c:
        card = c.card()
        die_before_finish(c)
        c.write("khác hẳn")
        c.acceptance.sweep()
        assert c.task["block_kind"] == "acceptance_review" and c.shape["status"] == "review"
        assert not c.world.lines("acceptance_decided")
        assert refused(c.acceptance.decide, c.job, card).code == "product_changed"
        c.write()
        assert c.decide(key="k2")["ok"]
    with waiting() as c:
        die_before_finish(c)
        c.task.update(revision=2, status="team_queued", block_kind="", ready=False)
        c.acceptance.revised(c.job)
        assert c.shape["status"] == "pending" and not c.world.lines("acceptance_decided")


def test_machine_pass_looks_again_when_the_file_moved():  # N33
    with Case([FILE]) as c:
        c.write()
        arm(c, "finish_task", "before", 0)
        try:
            c.finish()
        except Crash:
            pass
        disarm(c)
        c.restart()
        c.write("mới")
        c.acceptance.sweep()
        c.world.run_later()
        shape = c.shape
        assert c.task["status"] == "done" and shape["rounds"] == 2 and shape["completion_valid"]


def test_mended_before_anything_else():  # N32
    for touch in (lambda c: c.acceptance.ensure(c.job),
                  lambda c: refused(c.acceptance.set_criteria, c.job, [FILE]),
                  lambda c: refused(c.acceptance.decide, c.job, c.card(key="other")),
                  lambda c: c.acceptance.run_check(c.job)):
        with waiting() as c:
            die_before_finish(c)
            touch(c)
            assert c.task["status"] == "done" and c.shape["status"] == "accepted"


# ---- older data

OLD = """CREATE TABLE team_acceptance(task_id TEXT PRIMARY KEY, team_id TEXT NOT NULL,
 criteria_json TEXT NOT NULL, fix_rounds INTEGER NOT NULL DEFAULT 2,
 rounds_used INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'pending',
 revision INTEGER, confirmed_by TEXT NOT NULL DEFAULT '', confirmed_at REAL,
 confirmed_hashes_json TEXT NOT NULL DEFAULT '{}', set_by TEXT NOT NULL DEFAULT 'owner',
 result_msg_id INTEGER, message_id INTEGER, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE team_acceptance_checks(id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
 revision INTEGER NOT NULL, round INTEGER NOT NULL, idx INTEGER NOT NULL, kind TEXT NOT NULL,
 verdict TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '{}', at REAL NOT NULL);
"""


def old_case(status, block_kind, revision=1, hashes="{}"):
    """A job from the first version of acceptance, put in the file by hand."""
    case = Case(status="done" if status == "accepted" else "team_blocked", block_kind=block_kind,
                revision=revision)
    path = case.write("cũ")
    case.stop()
    import hashlib
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    message = case.world.work(case.job, "Kết quả cũ")
    case.task.update(status="done" if status == "accepted" else "team_blocked",
                     block_kind=block_kind)
    con = sqlite3.connect(case.store.db.path)
    con.executescript(OLD)
    con.execute("INSERT INTO team_acceptance(task_id, team_id, criteria_json, status, revision,"
                " confirmed_hashes_json, result_msg_id, message_id, created_at, updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,1,1)",
                (case.job, case.tid, json.dumps([{**LOOK, "path": "a.md"}]), status, revision,
                 hashes.replace("SHA", sha), message, message))
    con.execute("INSERT INTO team_acceptance_checks(task_id, revision, round, idx, kind, verdict,"
                " evidence_json, at) VALUES(?,?,1,0,'owner_confirm','unknown',?,1)",
                (case.job, revision, json.dumps({"path": "a.md", "exists": True, "sha256": sha})))
    con.commit()
    con.close()
    case.start()
    return case


def test_old_tables_are_upgraded():  # L3-N9
    with old_case("accepted", "") as c:
        assert c.shape["contract_version"] == 1 and c.shape["origin"] == "owner"
        copy = sqlite3.connect(str(c.store.db.path) + ".pre-acceptance")
        columns = [row[1] for row in copy.execute("PRAGMA table_info(team_acceptance)")]
        copy.close()
        assert columns[-1] == "updated_at"
        row = c.astore.db.one("SELECT * FROM team_acceptance_checks")
        assert (row["contract_version"], row["output_manifest_hash"]) == (1, "")
        with c.astore.write() as con:
            con.execute("INSERT INTO team_quality_policy VALUES(?,?,1)",
                        (c.tid, '{"enabled": true}'))
        assert c.quality.policy(c.tid)["limit_migration_selected"] is True
        before = [tuple(r) for r in c.astore.db.all("SELECT sql FROM sqlite_master")]
        c.restart()
        assert before == [tuple(r) for r in c.astore.db.all("SELECT sql FROM sqlite_master")]


def test_tables_live_without_the_others():  # section 11: each table on its own
    with Case() as c:
        store = acceptance_store.AcceptanceStore(c.folder / "rieng.sqlite3")
        assert store.get("x") is None and not (c.folder / "rieng.sqlite3").exists()
        store.save_policy("t", {"enabled": False})
        names = {row[0] for row in store.db.all("SELECT name FROM sqlite_master")}
        assert "teams" not in names and "team_acceptance_one_intent" in names
        assert not list(c.folder.glob("rieng*pre*"))
        store.close()


def test_old_finished_job():  # L3-N10
    for hashes in ('{"a.md": "SHA"}', "{}"):
        with old_case("accepted", "", hashes=hashes) as c:
            shape = c.shape
            assert shape["verification"] == "legacy_unverified" and shape["stale"] == []
            assert not shape["completion_valid"] and len(shape["last"]) == 1
            c.write("sửa")
            assert c.shape["stale"] == ["a.md"]


def test_old_waiting_card():  # L3-N10
    with old_case("review", "acceptance_review", revision=3) as c:
        c.acceptance.sweep()
        assert c.acceptance.ensure(c.job) and c.shape["status"] == "review"
        path = c.write("khác")
        assert refused(c.acceptance.decide, c.job, {"decision": "accept"}).code == (
            "product_changed")
        path.write_text("cũ", encoding="utf-8")
        got = c.acceptance.decide(c.job, {"decision": "accept", "round": 1, "revision": 3})
        assert got["acceptance"]["completion_valid"] and c.task["result"] == "Kết quả cũ"


def old_intent(case, body, key="cu"):
    with case.astore.write() as con:
        con.execute("INSERT INTO team_acceptance_intents(task_id, decision_key, payload_hash,"
                    " body, created_at) VALUES(?,?,'h',?,1)", (case.job, key, json.dumps(body)))


def test_old_pending_intent():  # L3-N11
    with waiting() as c:
        shape = c.shape
        body = {"team_id": c.tid, "decision": "accept", "note": "", "by": "owner", "at": 5.0,
                "revision": 1, "round": 1, "contract_version": 1, "result_content": "Kết quả",
                "output_manifest_hash": shape["output_manifest_hash"],
                "output_manifest": shape["output_manifest"],
                "result_msg_id": shape["result_msg_id"], "confirmed_hashes": {}}
        old_intent(c, body)
        c.acceptance.sweep()
        assert c.task["status"] == "done" and c.shape["confirmed_at"] == 5.0
    for bad in ({}, {"decision": "accept"}, {"decision": "nhận"},
                {"team_id": "x", "decision": "reject", "revision": 1, "contract_version": 1,
                 "repair": {"kind": "write"}}):
        with waiting() as c:
            old_intent(c, bad)
            c.acceptance.sweep()
            assert c.astore.pending_intent(c.job) is None, bad
            assert c.shape["status"] == "review" and c.decide()["ok"], bad


if __name__ == "__main__":
    run({name: call for name, call in globals().items() if getattr(call, "__module__", "")
         == __name__})
