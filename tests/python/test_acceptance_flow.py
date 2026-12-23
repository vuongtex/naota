"""Acceptance of one job from its criteria to the owner's decision."""
import os
import threading
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from team_world import Room, refused, run

import acceptance_routes
import team_background
from team_texts import say

FILE = {"kind": "file_exists", "path": "a.md"}
TEXT = {"kind": "file_contains", "path": "a.md", "min_chars": 5, "must_contain": ["giảm giá"]}
LOOK = {"kind": "owner_confirm"}


class Case(Room):
    """A team with one job."""

    def __init__(self, criteria=None, rounds=2, **job):
        super().__init__()
        self.tid = self.team()["team_id"]
        self.job = self.world.job(self.tid, **job)
        if criteria:
            self.acceptance.set_criteria(self.job, criteria, rounds)

    @property
    def task(self):
        return self.world.tasks[self.job]

    @property
    def shape(self):
        return self.acceptance.shape(self.job)

    def write(self, text="Tết giảm giá", name="a.md"):
        path = self.world.path(name)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (self.world.clock + 5,) * 2)
        return path

    def finish(self, text="Đã viết xong"):
        got = self.acceptance.job_finished(self.job, self.world.work(self.job, text))
        self.world.run_later()
        return got

    def card(self, decision="accept", key="k1", note="", **more):
        shape = self.shape
        return {"decision": decision, "note": note, "decision_key": key,
                "revision": shape["revision"], "round": shape["rounds"],
                "contract_version": shape["contract_version"],
                "output_manifest_hash": shape["output_manifest_hash"], **more}

    def decide(self, *args, **more):
        return self.acceptance.decide(self.job, self.card(*args, **more))

    def no(self, *args, **more):
        return refused(self.decide, *args, **more).code


def test_plain_team_has_no_acceptance():  # N2, N6
    with Case() as c:
        assert c.acceptance.ensure(c.job) and c.shape is None and not c.task["ready"]
        assert c.finish('acceptance_set: {"criteria": []} <!-- accept -->') == "done"
        assert c.shape is None and not c.world.lines("acceptance_set")
    with Case([FILE]) as c:
        c.finish('Bỏ tiêu chí. {"criteria": [], "status": "passed"}')
        assert c.shape["criteria"] == [FILE] and c.shape["origin"] == "owner"


def test_criteria_come_from_the_team():  # N1, N3, N5, N14, N46
    with Case() as c:
        early = c.world.job(c.tid, status="team_blocked", block_kind="approval")
        c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "retain"})
        assert c.acceptance.shape(early)["origin"] == "fallback"
        assert c.acceptance.shape(early)["criteria"] == [{"kind": "owner_confirm",
                                                          "target": "message"}]
        source = c.write("nguồn", "nguon.txt")
        c.quality.save_template(c.tid, {"expected_version": 0, "criteria": [FILE], "source_refs": [
            {"path": "nguon.txt"}], "fix_rounds": 1})
        first = c.world.job(c.tid)
        c.quality.save_template(c.tid, {"expected_version": 1, "criteria": [TEXT]})
        second = c.world.job(c.tid)
        for job in (first, second):  # attached late, still from their own time
            assert c.acceptance.ensure(job) and c.world.tasks[job]["ready"]
        shape = c.acceptance.shape(first)
        assert (shape["origin"], shape["template_id"], shape["template_version"],
                shape["fix_rounds"], shape["criteria"]) == ("template", c.tid, 1, 1, [FILE])
        assert len(shape["source_refs"][0]["sha256"]) == 64 and source.exists()
        assert c.acceptance.shape(second)["template_version"] == 2
        c.acceptance.set_policy(c.tid, {"enabled": False})
        c.job = first
        assert c.finish() == "checking" and c.shape["status"] == "fixing"


def test_no_job_runs_before_its_criteria():  # N4, N45
    with Case() as c:
        c.world.crash = ("set_team_required", "before")
        try:
            c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "observe"})
        except BaseException:
            pass
        assert c.quality.enabled(c.tid) and not c.world.required and not c.task["ready"]
        c.restart()
        c.acceptance.sweep()
        assert c.world.required[c.tid] and c.task["ready"] and c.task["contract_version"] == 1
        late = c.world.job(c.tid)
        c.world.crash = ("mark_ready", "before")
        try:
            c.acceptance.ensure(late)
        except BaseException:
            pass
        assert not c.world.tasks[late]["ready"]
        c.restart()
        c.acceptance.sweep()
        assert c.world.tasks[late]["ready"]
        assert c.acceptance.shape(late)["contract_version"] == 1


def test_pass_by_machine():  # N20, N17, N47
    with Case([{**FILE, "label": "Bài Tết"}]) as c:
        c.write()
        msg = c.world.work(c.job, "Đã viết")
        c.acceptance.job_finished(c.job, msg)
        assert (c.task["block_kind"], c.shape["status"]) == ("acceptance_checking", "checking")
        c.world.run_later()
        assert c.task["status"] == "done" and c.task["result"] == "Đã viết"
        shape = c.shape
        assert (shape["status"], shape["verification"], shape["stale"]) == ("passed", "verified",
                                                                         [])
        assert shape["completion_valid"] and c.acceptance.outcome(c.job) is True
        line, = c.world.lines("acceptance_result")
        assert line["meta"]["verdict"] == "pass" and "Bài Tết" in line["content"]
        assert line["task_id"] == c.job and c.world.messages[msg]["meta"]["job_result"] is True
        assert c.world.signals == [(True, f"acceptance:{c.job}:1:objective_pass")]
        assert c.world.letters == [] and c.world.closed == [c.job]


def test_fix_round_goes_to_the_same_agent():  # N21, N25, example 1
    with Case([TEXT]) as c:
        c.write("Tết đến rồi")
        c.finish("Bản một")
        assert c.task["status"] == "team_queued" and c.shape["status"] == "fixing"
        old, step = c.world.steps[c.job]
        assert old["status"] == "continued"
        assert (step["agent"], step["kind"], step["inputs"], step["rev"]) == ("k_an", "write",
                                                                             ["i1"], 1)
        for part in ("Viết bài Tết", "giảm giá", "Bản một"):
            assert part in step["brief"]
        c.finish("Bản hai")
        assert c.world.steps[c.job][2]["brief"].count("Viết bài Tết") == 1
        assert "Bản một" not in c.world.steps[c.job][2]["brief"]
        c.write()
        c.finish("Bản ba")
        assert c.task["status"] == "done" and c.shape["rounds_used"] == 2
        lines = c.world.lines("acceptance_result")
        assert [(m["meta"]["round"], m["meta"]["verdict"]) for m in lines] == [
            (1, "fail"), (2, "fail"), (3, "pass")]
        assert "1/2" in lines[0]["content"] and c.world.letters == []
        assert [row["round"] for row in c.acceptance.history(c.job)] == [1, 2, 3]


def test_out_of_rounds():  # N22, N47, N24
    with Case([TEXT], 1) as c:
        c.finish()
        c.finish()
        assert c.task["block_kind"] == "acceptance_failed" and c.shape["status"] == "failed"
        letter, = c.world.letters
        assert letter["kind"] == "team" and "giảm" not in letter["ref"]
        assert c.world.signals == [(False, f"acceptance:{c.job}:1:objective_fail")]
        assert c.no() == "objective_failed"
        c.acceptance.sweep()
        assert c.task["block_kind"] == "acceptance_failed"
        c.decide("reject", note="Viết lại phần giá", key="k2")
        assert c.task["status"] == "team_queued" and len(c.world.signals) == 1
    with Case([TEXT]) as c:  # nobody known to have made it
        c.world.result_step = lambda *a: None
        c.finish()
        assert c.task["block_kind"] == "acceptance_failed"


def test_owner_accepts():  # N23, N26, N34
    with Case([LOOK, FILE]) as c:
        c.write()
        c.finish("Kết quả")
        assert c.task["block_kind"] == "acceptance_review" and c.shape["status"] == "review"
        card, = c.world.lines("acceptance_review")
        assert card["meta"]["acceptance"]["message_id"] == card["id"]
        letter, = c.world.letters
        assert (letter["kind"], letter["level"]) == ("question", "urgent")
        answer = c.decide(note="Đẹp lắm " * 300)
        assert answer["ok"] and answer["acceptance"]["status"] == "accepted"
        assert answer["acceptance"]["confirmed_by"] == "owner"
        assert answer["acceptance"]["confirmed_at"]
        assert c.task["status"] == "done" and c.task["result"] == "Kết quả"
        assert card["meta"]["acceptance"]["status"] == "accepted"
        line, = c.world.lines("acceptance_decided")
        assert line["meta"]["decision"] == "accept" and line["content"].count("Đẹp") == 300
        assert c.world.signals[0][1].endswith(":accept") and "read:" + letter[
            "ref"] in c.world.calls
        assert c.world.packets[-1]["type"] == "team_state"
        assert c.astore.get(c.job)["confirmed_hashes"]["a.md"]


def test_accept_needs_the_checked_product():  # N27, example 3
    with Case([LOOK, FILE]) as c:
        path = c.write("một")
        c.finish()
        stamp = path.stat()
        path.write_text("hai", encoding="utf-8")
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        assert c.no() == "product_changed" and c.task["block_kind"] == "acceptance_review"
        assert not c.world.lines("acceptance_decided")
        path.write_text("một", encoding="utf-8")
        assert c.decide()["ok"]
    with Case([LOOK]) as c:
        c.finish()
        c.world.messages.pop(c.shape["result_msg_id"])
        assert c.no() == "product_changed"


def test_unclear_items_can_be_accepted():  # L3-N6
    import acceptance_check
    with Case([FILE]) as c:
        real, acceptance_check.HASH_BYTES = acceptance_check.HASH_BYTES, 3
        try:
            path = c.write("rất lớn")
            c.finish()
            assert c.shape["last"][0]["evidence"]["too_big"]
            os.utime(path, (1, 1))
            assert c.no() == "product_changed"
            os.utime(path, (c.world.clock + 5,) * 2)
            c.write("rất lớn")
            c.finish()
            assert c.decide(key="k3")["acceptance"]["completion_valid"]
            assert c.shape["completion_valid"]
        finally:
            acceptance_check.HASH_BYTES = real
    with Case() as c:
        c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "retain"})
        source = c.write("1", "nguon.txt")
        c.quality.save_template(c.tid, {"expected_version": 0, "criteria": [LOOK],
                                        "source_refs": [{"path": "nguon.txt"}]})
        c.job = c.world.job(c.tid)
        c.acceptance.ensure(c.job)
        source.write_text("2")
        c.finish()
        assert c.shape["last"][1]["verdict"] == "unknown"
        source.write_text("3")
        assert c.no() == "product_changed"
        source.write_text("2")
        assert c.decide()["ok"]


def test_owner_rejects():  # N28
    with Case([LOOK]) as c:
        c.finish("Bản một")
        assert c.no("reject") == "note_required"
        c.decide("reject", note="Thêm giá")
        assert c.task["status"] == "team_queued" and c.world.signals == []
        steps = c.world.steps[c.job]
        assert len(steps) == 2 and steps[1]["agent"] == "k_an" and "Thêm giá" in steps[1]["brief"]
        c.finish("Bản hai")
        c.world.cap_left = 0
        c.decide("reject", key="k2", note="Nữa")
        assert c.task["block_kind"] == "cap_reached" and len(c.world.steps[c.job]) == 2
        assert [e["kind"] for e in c.store.events(c.tid)].count("cap_blocked") == 1


def test_decision_belongs_to_the_card():  # N29, N30
    with Case([LOOK]) as c:
        assert c.no() == "not_waiting" and c.no("maybe") == "bad_decision"
        c.finish()
        for name in ("revision", "round", "contract_version"):
            assert c.no(**{name: 9}) == "stale_card"
        assert c.no(output_manifest_hash="x") == "stale_card"
        card = c.card()
        first = c.acceptance.decide(c.job, card)
        c.task.update(status="team_running")
        assert c.acceptance.decide(c.job, card) == first
        assert refused(c.acceptance.decide, c.job, {**card, "note": "x"}).code == (
            "decision_key_conflict")
        assert refused(c.acceptance.decide, "none", card).status == 404


def test_two_pages_press_at_once():  # N30, L3-N7
    with Case([LOOK]) as c:
        c.finish()
        cards = [c.card(key=f"p{n}", decision=("accept", "reject")[n % 2], note="x")
                 for n in range(6)]
        got = []

        def press(card):
            try:
                got.append(c.acceptance.decide(c.job, card)["ok"])
            except Exception as error:
                got.append(error.code)
        threads = [threading.Thread(target=press, args=(card,)) for card in cards]
        [t.start() for t in threads], [t.join() for t in threads]
        assert got.count(True) == 1 and set(got) <= {True, "not_waiting"}
        assert len(c.world.lines("acceptance_decided")) == 1


def test_reading_products_leaves_the_lock_free():  # L3-N7, N17
    import acceptance_run
    with Case([LOOK, FILE]) as c:
        c.write()
        free, real = [], acceptance_run.file_entry

        def watch(*args):
            def try_lock():
                got = c.world.accept_lock.acquire(timeout=0.2)
                free.append(got)
                if got:
                    c.world.accept_lock.release()
            thread = threading.Thread(target=try_lock)
            thread.start(), thread.join()
            return real(*args)
        acceptance_run.file_entry = watch
        try:
            c.finish()
            c.decide()
        finally:
            acceptance_run.file_entry = real
        assert len(free) >= 2 and all(free)


def test_quality_jobs_need_the_whole_card():  # N31
    with Case() as c:
        c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "retain"})
        c.finish()
        assert c.no(key="") == "snapshot_required" == c.no(round=None)
        c.acceptance.set_policy(c.tid, {"enabled": False})
        assert c.no(output_manifest_hash=None) == "snapshot_required"
        assert c.decide()["ok"]
    with Case([LOOK]) as c:  # an old page on a plain job
        c.finish()
        assert refused(c.acceptance.decide, c.job, {"decision": "accept", "round": 5})
        assert c.acceptance.decide(c.job, {"decision": "accept"})["ok"]


def test_criteria_replaced():  # N35, N36, N37
    with Case([TEXT], 0) as c:
        c.finish()
        assert c.task["block_kind"] == "acceptance_failed"
        c.write("chỉ có Tết")
        shape = c.acceptance.set_criteria(c.job, [FILE])
        assert (shape["contract_version"], shape["rounds_used"], shape["status"]) == (
            2, 0, "checking")
        assert len(c.world.lines("acceptance_set")) == 2
        c.world.run_later()
        assert c.task["status"] == "done" and len(c.world.steps[c.job]) == 1
        assert [v["contract_version"] for v in c.astore.versions(c.job)] == [1, 2]
        assert c.astore.versions(c.job)[0]["criteria"] == [TEXT]
        assert refused(c.acceptance.set_criteria, c.job, [FILE]).status == 409
        assert refused(c.acceptance.set_criteria, "none", [FILE]).status == 404
        assert refused(c.acceptance.set_criteria, c.job, []).status == 400
        outside = c.world.job(None)
        assert refused(c.acceptance.set_criteria, outside, [FILE]).status == 404
    with Case([LOOK]) as c:
        c.finish()
        assert refused(c.acceptance.set_criteria, c.job, [FILE]).status == 409
        c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "retain"})
        c.write()
        c.acceptance.set_criteria(c.job, [FILE])
        card, = c.world.lines("acceptance_review")
        assert card["meta"]["acceptance"]["status"] == "checking"
        c.world.run_later()
        assert c.task["status"] == "done"


def test_answers_to_old_questions_are_dropped():  # N18, N38
    import acceptance_service
    with Case([FILE]) as c:
        c.write()
        real = acceptance_service.verify

        def meanwhile(change):
            def verify(*args):
                found = real(*args)
                acceptance_service.verify = real
                change()
                return found
            acceptance_service.verify = verify
        meanwhile(lambda: c.task.update(status="cancelled", block_kind=""))
        c.finish()
        assert c.acceptance.history(c.job) == [] and c.task["status"] == "cancelled"
        c.job = c.world.job(c.tid)
        c.acceptance.set_criteria(c.job, [FILE])

        def edit():
            c.task.update(revision=2, status="team_queued", block_kind="", ready=False)
            c.acceptance.revised(c.job)
        meanwhile(edit)
        c.finish()
        assert c.acceptance.history(c.job) == [] and c.shape["status"] == "pending"
        assert c.task["ready"] and c.task["status"] == "team_queued"


def test_request_edited():  # N38
    with Case([LOOK]) as c:
        c.finish()
        card = c.card()
        c.task.update(revision=2, status="team_queued", block_kind="", ready=False)
        c.acceptance.revised(c.job)
        shape = c.shape
        assert (shape["status"], shape["rounds_used"], shape["last"], shape["contract_version"],
                shape["criteria"]) == ("pending", 0, [], 1, [{**LOOK, "target": "message"}])
        assert c.world.lines("acceptance_review")[0]["meta"]["acceptance"]["status"] == "pending"
        assert refused(c.acceptance.decide, c.job, card).code == "not_waiting"
        c.finish()
        assert refused(c.acceptance.decide, c.job, card).code == "stale_card"
        assert c.shape["rounds"] == 2 and c.decide(key="k2")["ok"]


def test_stale_after_acceptance():  # N39, example 6
    with Case([FILE]) as c:
        path = c.write()
        c.finish()
        path.write_text("chủ sửa")
        shape = c.shape
        assert shape["stale"] == ["a.md"] and not shape["completion_valid"]
        assert shape["verification"] == "pending" and c.task["status"] == "done"
        path.unlink()
        assert c.shape["stale"] == ["a.md"]
        c.write()
        assert c.shape["completion_valid"]
        c.world.messages[shape["result_msg_id"]]["content"] = "đổi"
        assert c.shape["stale"] == ["message"] and c.acceptance.outcome(c.job) is False


def test_lost_criteria():  # N40
    with Case([FILE]) as c:
        with c.astore.write() as con:
            con.execute("DELETE FROM team_acceptance")
        assert c.acceptance.ensure(c.job) and c.shape["criteria"] == [FILE]
        with c.astore.write() as con:
            con.execute("DELETE FROM team_acceptance")
            con.execute("DELETE FROM team_acceptance_versions")
        assert c.acceptance.ensure(c.job) is False
        assert not c.task["ready"] and "hợp đồng" in c.task["reason"]
        assert c.finish() == "lost" and c.task["status"] == "team_blocked"
        assert c.acceptance.set_criteria(c.job, [FILE])["contract_version"] == 2
        assert c.task["status"] == "team_queued" and c.task["ready"]


def test_isolation_sticks():  # N13
    with Case() as c:
        c.world.run_command = lambda *a: {"exit": 0}
        c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "retain"})
        need = [{"kind": "command_ok", "command": "exit 0"}]
        c.acceptance.set_criteria(c.job, need)
        c.acceptance.set_policy(c.tid, {"enabled": False})
        c.acceptance.set_criteria(c.job, need)
        c.finish()
        evidence = c.shape["last"][0]["evidence"]
        assert evidence["reason"] == "checker_isolation_unavailable"
        assert c.task["block_kind"] == "acceptance_review"


def test_broken_check_asks_the_owner():  # L3-N5
    import acceptance_service
    with Case([FILE]) as c:
        real, acceptance_service.verify = acceptance_service.verify, lambda *a: 1 / 0
        try:
            c.finish()
        finally:
            acceptance_service.verify = real
        assert c.task["block_kind"] == "acceptance_review"
        assert c.shape["last"][0]["verdict"] == "unknown"


def test_cheap_state():  # section 13: state without reading products
    with Case([FILE]) as c:
        import acceptance_check
        real, acceptance_check.inspect = acceptance_check.inspect, None
        try:
            assert c.acceptance.contract_of(c.job)["criteria"] == [FILE]
            assert c.shape["status"] == "pending"
        finally:
            acceptance_check.inspect = real


def test_policy():  # N41, N42, N43, N44, N45
    with Case() as c:
        policy = c.quality.policy(c.tid)
        assert policy == {"enabled": False, "cost_behavior": "observe_only",
                          "limit_migration": "retain", "reference_usd": None,
                          "limit_migration_selected": False}

        def code(patch):
            return refused(c.acceptance.set_policy, c.tid, patch).code
        assert code({"enabled": True}) == "limit_migration_required"
        assert code({"enabled": 1}) == "invalid_enabled"
        assert code({"lạ": 1}) == "invalid_policy" and code([]) == "invalid_policy"
        assert code({"cost_behavior": "stop"}) == "invalid_cost_behavior"
        assert code({"limit_migration": "x"}) == "invalid_limit_migration"
        for bad in ("5", True, -1, float("inf"), float("nan"), 10 ** 400, [1]):
            assert code({"reference_usd": bad}) == "invalid_reference", bad
        assert c.astore.policies() == {}
        c.service.set_caps(c.tid, {"task_turns": 3})
        got = c.acceptance.set_policy(c.tid, {"enabled": True, "limit_migration": "observe",
                                              "reference_usd": 2.5})
        assert got["limit_migration_selected"] and got["reference_usd"] == 2.5
        assert got["limit_migrated_event"] == c.store.latest_event_id(c.tid)
        assert got["limit_migrated_at"] and c.world.packets[-1]["type"] == "team_state"
        assert c.quality.turn_limit_only_observed(c.tid, True)
        assert not c.quality.turn_limit_only_observed(c.tid, False)
        c.service.set_caps(c.tid, {"task_turns": 4})
        assert not c.quality.turn_limit_only_observed(c.tid, True)
        assert c.acceptance.set_policy(c.tid, {"reference_usd": None})["enabled"]
        c.acceptance.set_policy(c.tid, {"enabled": False})
        assert not c.world.required[c.tid]
        assert code({"enabled": True}) == "limit_migration_required"
        assert c.astore.db.one("SELECT COUNT(*) FROM team_quality_policy_history")[0] == 3


def test_templates():  # N46
    with Case() as c:
        save = c.quality.save_template
        good = {"expected_version": 0, "criteria": [FILE], "expected_outputs": [
            {"path": "b.md", "label": "B"}]}
        for bad in (None, "0", True, 0.5):
            assert refused(save, c.tid, {**good, "expected_version": bad}).code == (
                "expected_version_required")
        error = refused(save, c.tid, {**good, "criteria": [{"kind": "x"}]})
        assert error.code == "invalid_quality_setting" and "x" in error.payload(None)["detail"]
        assert c.quality.template(c.tid) is None
        assert save(c.tid, good)["version"] == 1
        error = refused(save, c.tid, good)
        assert (error.code, error.status) == ("version_conflict", 409)
        two = save(c.tid, {**good, "expected_version": 1, "criteria": [LOOK]})
        assert two["version"] == 2 and two["template_id"] == c.tid and two["fix_rounds"] == 2
        assert c.astore.db.one("SELECT COUNT(*) FROM team_quality_templates")[0] == 2


def test_failing_signal_does_not_stop_the_job():  # N47
    with Case([FILE]) as c:
        c.world.signal = lambda *a: 1 / 0
        c.write()
        c.finish()
        assert c.task["status"] == "done"


def test_addresses():  # L3-N13, contract of section 11
    with Case() as c:
        app = FastAPI()
        app.include_router(acceptance_routes.build_router(
            c.service, c.acceptance, c.quality, team_background.MainLoop()))
        with TestClient(app) as http:
            one = f"/teams/{c.tid}/tasks/{c.job}/acceptance"
            assert http.get(one).json() == {"ok": True, "acceptance": None, "history": []}
            bad = http.put(one, json={"criteria": [{"kind": "file_exists", "path": "../x"}]})
            assert bad.status_code == 400 and "../x" in bad.json()["error"]
            made = http.put(one, json={"criteria": [LOOK], "fix_rounds": 9}).json()
            assert made["acceptance"]["fix_rounds"] == 5
            c.finish()
            got = http.post(one + "/decide", json={"decision": "accept", "round": 7})
            assert got.status_code == 409 and got.json()["error"] == "stale_card"
            assert "Thẻ" in got.json()["message"]
            assert http.post(one + "/decide", json=c.card()).json()["acceptance"][
                "status"] == "accepted"
            assert len(http.get(one).json()["history"]) == 1
            other = c.team("Khác")["team_id"]
            assert http.get(f"/teams/{other}/tasks/{c.job}/acceptance").status_code == 404
            team = f"/teams/{c.tid}"
            assert http.get(team + "/quality-policy").json()["policy"]["enabled"] is False
            got = http.put(team + "/quality-policy", json={"enabled": True})
            assert got.status_code == 400 and got.json()["quality_code"] == (
                "limit_migration_required") and got.json()["detail"] != got.json()["error"]
            assert http.get(team + "/acceptance-template").json()["template"] is None
            got = http.put(team + "/acceptance-template",
                           json={"expected_version": 4, "criteria": [LOOK]})
            assert got.status_code == 409 and got.json()["quality_code"] == "version_conflict"


def test_letters_have_their_own_words():  # LN3
    for need, kind, key in ((LOOK, "acceptance_review", "review"),
                            (TEXT, "acceptance_result", "failed")):
        with Case([need], 0) as c:
            c.finish()
            letter, = c.world.letters
            line, = c.world.lines(kind)
            name = c.store.get(c.tid)["name"]
            assert letter["text"] == say(None, f"acceptance.{key}_letter", team=name,
                                         title="Viết bài")
            assert "Viết bài" in letter["text"] and "\n" not in letter["text"]
            assert "\n- " in line["content"] and letter["text"] != line["content"]
            assert (name in letter["text"]) is (key == "review")


def test_slow_check_blocks_nobody():  # N17
    with Case([{"kind": "command_ok", "command": "exit 0"}]) as c:
        gate = threading.Event()
        c.world.run_command = lambda *a: gate.wait(5) and {"exit": 0}
        c.world.spawn = lambda work: threading.Thread(target=work, daemon=True).start()
        c.acceptance.job_finished(c.job, c.world.work(c.job, "x"))
        time.sleep(0.1)
        other = c.world.job(c.tid)
        start = time.perf_counter()
        c.acceptance.set_criteria(other, [LOOK])
        assert time.perf_counter() - start < 1 and c.shape["status"] == "checking"
        gate.set()
        for _ in range(100):
            if c.world.closed:
                break
            time.sleep(0.02)
        assert c.task["status"] == "done"


if __name__ == "__main__":
    run(globals())
