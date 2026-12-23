"""Handing a job to a team from any chat, and the report that comes back."""
import asyncio
import threading
import time

from team_world import run
from test_team_tool import OWNER, Desk

from team_dispatch import clean_correlation, report_target
from team_report import TeamReports, classify, said_key
from team_texts import say


def test_dispatch():  # G16, G17, G21, G22, G23, G32, G33, example 2
    with Desk() as desk:
        tid = desk.team("Tiệm bánh", ["an", "binh"], "an")["team_id"]
        got = desk("dispatch", team="tiệm bánh", objective="Tính giá vốn", request_id="a b/é:1")
        task = desk.world.tasks["t1"]
        core = task["metadata"]["core"]
        assert core["correlation_id"] == "ab:1" and core["report_to"] == "web:web1"
        assert set(core) == {"correlation_id", "report_to", "kenh", "brain", "at"}
        assert desk.world.sent["core:ab:1"] == ("t1", "Tính giá vốn", None, {
            "correlation_id": "ab:1", "kenh": "dashboard"})
        assert all(word in got for word in ("t1", "ab:1", "team_queued", "web:web1"))
        assert "CHƯA phải là đạt" not in got
        desk.world.turn = {**OWNER, "kenh": "telegram", "chat_id": "99"}
        again = desk("dispatch", team=tid, objective="khác", request_id="ab:1")
        assert "không tạo việc thứ hai" in again and "web:web1" in again
        assert len(desk.world.tasks) == 1 and core["report_to"] == "web:web1"
        desk("dispatch", team=tid, description="Việc B", slug="binh")
        assert list(desk.world.sent.values())[-1][2] == desk.world.key("binh")
        desk.acceptance.set_policy(tid, {"enabled": True, "limit_migration": "retain"})
        assert "CHƯA phải là đạt" in desk("dispatch", team=tid, objective="Việc C")


def test_note_lost_in_a_crash_is_written_later():  # G22, G33
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        real, desk.world.write_core = desk.world.write_core, lambda *a: 1 / 0
        assert desk("dispatch", team="Bánh", objective="x").startswith("ERROR")
        desk.world.write_core = real
        assert "không tạo việc thứ hai" in desk("dispatch", team="Bánh", objective="x")
        assert len(desk.world.tasks) == 1 and desk.world.tasks["t1"]["metadata"]["core"]


def test_dispatch_refusals():  # G17, G18, G19
    with Desk() as desk:
        tid = desk.team("Bánh", ["an", "binh"])["team_id"]
        give = {"team": "Bánh", "objective": "x"}
        assert "trưởng nhóm" in desk("dispatch", **give)
        assert desk("dispatch", **give, assignee="chi").startswith("ERROR:")
        desk.service.remove_member(tid, "binh")
        assert desk("dispatch", **give, assignee="binh").startswith("ERROR:")
        for text in ("", "  ", "x" * 8001):
            assert desk("dispatch", team="Bánh", objective=text, assignee="an").startswith("ERROR")
        assert not desk.world.tasks
        assert not desk("dispatch", team="Bánh", objective="x" * 8000,
                        assignee=desk.world.key("an")).startswith("ERROR")
        desk.service.update(tid, {"status": "paused"})
        assert "tạm dừng" in desk("dispatch", **give, assignee="an")
        desk.service.update(tid, {"status": "archived"})
        assert "lưu trữ" in desk("dispatch", **give, assignee="an")
        assert desk.store.get(tid)["status"] == "archived" and len(desk.world.tasks) == 2


def test_who_may_dispatch():  # G20, G7, example 4
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        for turn in ({}, {"kenh": "zalo", "la_chu": False}, {"kenh": "team", "la_chu": True},
                     {"kenh": "dashboard", "la_chu": True, "team_gate": "g"},
                     {"kenh": "reminder", "team_gate": "g"}):
            desk.world.turn = turn
            got = desk("dispatch", team="Bánh", objective="x")
            assert got.startswith("ERROR:")
            assert got == desk("dispatch", team="không có", objective="x"), turn
        desk.world.turn = {"kenh": "zalo", "la_chu": False}
        assert desk("list").startswith("ERROR:")
        for channel in ("reminder", "kanban", "pulse"):
            desk.world.turn = {"kenh": channel, "job": "j", "chat_id": "zalo:5"}
            assert desk("dispatch", team="Bánh", objective=channel).startswith("Đã giao")
        assert desk.world.tasks["t1"]["metadata"]["core"]["report_to"] == "zalo:5"


def test_automatic_correlation():  # G21, G32
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        desk.team("Kho", leader="an")

        def give(team="Bánh", text="Việc", **turn):
            desk.world.turn = {**OWNER, **turn}
            desk("dispatch", team=team, objective=text)
            return len(desk.world.tasks)
        assert [give(), give(), give(text="Khác"), give(team="Kho"), give(message_id="m2"),
                give(message_id="m2")] == [1, 1, 2, 3, 4, 4]
        for task in desk.world.tasks.values():
            correlation = task["metadata"]["core"]["correlation_id"]
            assert clean_correlation(correlation) == correlation
        assert clean_correlation("x" * 99) == "x" * 80


def test_window_without_message_id():  # L3-G3
    with Desk() as desk:
        desk.team("Bánh", leader="an")

        def give(at, **turn):
            desk.world.clock = at
            desk.world.turn = {"kenh": "telegram", "la_chu": True, "chat_id": "7", **turn}
            desk("dispatch", team="Bánh", objective="Việc")
            return len(desk.world.tasks)
        hour = 3600.0 * 600000
        assert [give(hour - 2), give(hour + 3)] == [1, 1]  # across the hour
        assert give(hour - 2 + 1798) == 1                  # half an hour later
        assert give(hour + 3 + 3600) == 2                  # over an hour: wanted again
        assert give(hour + 3 + 3601, chat_id="8") == 3
        assert give(hour + 3 + 3602, job="j1") == 4


def test_report_place():  # G22, G34
    for turn, place in (({"kenh": "dashboard", "session_id": "s"}, "web:s"),
                        ({"kenh": "dashboard"}, ""), ({"kenh": "telegram", "chat_id": 5}, "5"),
                        ({"kenh": "zalo", "chat_id": "zalo:9"}, "zalo:9"),
                        ({"kenh": "terminal", "chat_id": "default"}, ""), ({}, "")):
        assert report_target(turn) == place
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        desk.world.turn = {"kenh": "terminal", "la_chu": True, "chat_id": "default"}
        assert "hòm thư" in desk("dispatch", team="Bánh", objective="x")
        seen = []
        desk.world.current_turn = lambda: seen.append(threading.current_thread()) or OWNER
        desk("list")
        assert seen == [threading.current_thread()]


def test_job():  # G24, G31, L3-G1
    with Desk() as desk:
        tid = desk.team("Bánh", leader="an")["team_id"]
        desk.team("Kho")
        task = desk.given()
        correlation = task["metadata"]["core"]["correlation_id"]
        task.update(status="done", result="r" * 4005)
        desk.world.task_steps = lambda t, j: [{"agent": "An", "kind": "write",
                                               "status": f"s{n}"} for n in range(25)]
        got = desk("job", team="Bánh", request_id=correlation)
        assert got == desk("job", team="Bánh", task="t1") and correlation in got
        assert got.count("- An") == 20 and "s24" in got and "r" * 4000 in got and "còn 5" in got
        assert "không bật" in got
        assert desk("job", team="Kho", task="t1").startswith("ERROR:")
        desk.world.task_steps = lambda *a: 1 / 0
        desk.acceptance.outcome = lambda task_id: False
        got = desk("job", team=tid, task="t1")
        assert "CHƯA xác nhận đạt" in got and "r" * 4000 in got
        desk.acceptance.outcome = lambda task_id: True
        assert "ĐẠT" in desk("job", team=tid, task="t1")


TABLE = [  # status, kind of block or outcome, code, reported, closed
    ("team_blocked", "acceptance_checking", "checking", False, False),
    ("team_blocked", "acceptance_failed", "acceptance_failed", True, False),
    ("team_blocked", "auto_retry", "retrying", False, False),
    ("team_blocked", "acceptance_review", "needs_owner", True, False),
    ("team_blocked", "approval_expired", "needs_owner", True, False),
    ("team_blocked", "rejected", "needs_owner", True, False),
    ("team_blocked", "waiting_user", "needs_owner", True, False),
    ("team_blocked", "gate_approval", "needs_owner", True, False),
    ("team_blocked", "no_leader", "blocked", True, False),
    ("team_running", "", "running", False, False),
    ("team_queued", "", "queued", False, False),
    ("cancelled", "", "cancelled", True, True),
    ("done", None, "done", True, True),
    ("done", True, "done_pass", True, True),
    ("done", False, "done_unverified", True, True),
]


def test_report_table():  # G25, G26, G28
    wordings = set()
    for status, kind, code, told, closed in TABLE:
        with Desk() as desk:
            desk.team("Bánh", leader="an")
            task = desk.given()
            outcome = kind if status == "done" else None
            task.update(status=status, block_kind=kind if status == "team_blocked" else "")
            desk.reports.outcome = lambda task_id: outcome
            assert classify(task, lambda: outcome) == code
            desk.tick()
            desk.tick()
            assert len(desk.world.reports) == int(told), code
            meta = task["metadata"]
            assert bool(meta.get("core_closed")) is closed
            if not told:
                continue
            report, = desk.world.reports
            key = f"{code}:{task['block_kind']}:1"
            assert meta["core_said"] == key and report["dedup"] == f"teamcore:t1:{key}"
            assert (report["kind"], report["label"], report["source"], report["to"],
                    report["brain"]) == ("report", "Team", "team", "web:web1", desk.world.brain)
            if code == "needs_owner":
                assert "trang Nhóm" in report["short"] and task["status"] == status
            wordings.add((code, report["short"].splitlines()[2]))
    assert len({text for _code, text in wordings}) == 7 == len(wordings)


def test_each_state_is_told_once():  # G26
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        task = desk.given()
        for kind in ("no_leader", "waiting_user", "no_leader", "waiting_user"):
            task.update(status="team_blocked", block_kind=kind)
            desk.tick()
        assert len(desk.world.reports) == 2
        task["revision"] = 2
        desk.tick()
        assert len(desk.world.reports) == 3
        assert said_key("done", {"revision": 4}) == "done::4"


def test_failed_delivery_is_retried():  # G27, G30
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        task = desk.given()
        task["status"] = "done"
        for answer in (False, (False, "chưa nối"), None):
            desk.world.report_answer = answer
            desk.tick()
            assert "core_said" not in task["metadata"]
        real, desk.world.write_core = desk.world.write_core, lambda *a: 1 / 0
        desk.world.report_answer = (True, "")
        desk.tick()  # sent, but the machine died before the note
        desk.world.write_core = real
        desk.reports = TeamReports(desk.service)
        desk.tick()
        assert task["metadata"]["core_closed"] and len(desk.world.reports) == 5
        assert len({report["dedup"] for report in desk.world.reports}) == 1


def test_wording():  # G29, example 3
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        task = desk.given("Tính giá")
        task.update(status="done", result="# Kết quả\n**Giá** là `5`\n" + "x" * 9000)
        desk.tick()
        report, = desk.world.reports
        for text, least in ((report["full"], 1500), (report["short"], 400)):
            assert all(word in text for word in ("Bánh", "Tính giá", "t1", "chưa có ai xác nhận"))
            assert text.count("x") >= least - 40 and "[...]" in text
            assert not set("*`#") & set(text)
        assert "Xem đủ" in report["full"]
        assert task["metadata"]["core"]["correlation_id"] in report["full"]
        assert len(report["short"]) < len(report["full"])
        desk.world.pick = lambda vi, en: en
        full, _short = desk.reports.word(task, {"name": "Bánh"}, "done_pass", {})
        assert "PASSED acceptance" in full


def test_deleted_team_and_old_jobs():  # G30, G33
    with Desk() as desk:
        tid = desk.team("Bánh", leader="an")["team_id"]
        task, other = desk.given(), desk.given("Hai", message_id="m2")
        other["metadata"]["core_said"] = "blocked:no_leader:1"  # told by an older version
        other.update(status="team_blocked", block_kind="no_leader")
        desk.tick()
        assert desk.world.reports == []
        desk.service.update(tid, {"status": "archived"})
        desk.service.delete(tid)
        desk.tick()
        assert desk.world.reports == []
        assert task["metadata"]["core_said"] == "team_gone" and task["metadata"]["core_closed"]


def test_slow_channel_holds_nobody():  # L3-G4
    with Desk() as desk:
        desk.team("Bánh", leader="an")
        slow = desk.given("A")
        quick = desk.given("B", kenh="telegram", chat_id="7")
        gate, real = threading.Event(), desk.world.send_report

        def send(item):
            if item["to"] == "web:web1":
                gate.wait(5)
            return real(item)
        desk.world.send_report = send
        slow["status"] = quick["status"] = "done"
        start = time.perf_counter()
        for _ in range(3):
            desk.reports.tick()
        assert time.perf_counter() - start < 0.5
        time.sleep(0.1)
        assert [item["to"] for item in desk.world.reports] == ["7"]
        gate.set()
        time.sleep(0.1)
        assert len(desk.world.reports) == 2


def test_async_channel():  # G27
    async def scene():
        with Desk() as desk:
            desk.loop.bind()
            desk.world.wait = desk.loop.wait

            async def send(item):
                await asyncio.sleep(0.01)
                desk.world.reports.append(item)
                return True
            desk.world.send_report = send
            desk.team("Bánh", leader="an")
            await desk.tool.call({"op": "dispatch", "team": "Bánh", "objective": "x"},
                                 desk.world.brain)
            desk.world.tasks["t1"]["status"] = "done"
            desk.reports.tick()
            await asyncio.sleep(0.2)
            assert len(desk.world.reports) == 1
            assert desk.world.tasks["t1"]["metadata"]["core_closed"]
    asyncio.run(scene())


def test_many_waiting_jobs():  # L3-G5, L3-G6
    with Desk() as desk:
        tid = desk.team("Bánh", leader="an")["team_id"]
        for _ in range(1200):
            desk.world.job(tid, status="team_blocked", block_kind="waiting_user", metadata={
                "core": {"report_to": "web:web1"}, "core_said": "needs_owner:waiting_user:1"})
        last = desk.world.job(tid, status="done", metadata={"core": {"report_to": "web:web1"}})
        desk.tick()
        assert [item["dedup"] for item in desk.world.reports] == [f"teamcore:{last}:done::1"]
        desk.reports.outcome = lambda task_id: 1 / 0  # never asked when nothing is done
        every = desk.world.tracked_tasks
        desk.world.tracked_tasks = lambda limit: every(limit)[:200]
        start = time.perf_counter()
        desk.reports.tick()
        assert time.perf_counter() - start < 0.25 and not desk.reports._sending


def test_reason_is_told():  # LN2
    for status, kind, code in (("team_blocked", "no_leader", "blocked"),
                               ("team_blocked", "waiting_user", "needs_owner"),
                               ("cancelled", "", "cancelled"),
                               ("team_blocked", "acceptance_failed", "acceptance_failed")):
        for reason in ("", "Thiếu {giá} vốn", "x" * 300, "x" * 301):
            with Desk() as desk:
                desk.team("Bánh", leader="an")
                desk.given().update(status=status, block_kind=kind, reason=reason)
                desk.tick()
                report, = desk.world.reports
                seen = desk("job", team="Bánh", task="t1")
                shown = reason if len(reason) <= 300 else "x" * 294 + " [...]"
                line = (say(None, f"report.{code}_why", why=shown) if reason
                        else say(None, "report." + code))
                for text in (report["full"], report["short"], seen):
                    assert line in text.splitlines(), (code, reason)
                assert not reason or shown in seen
    with Desk() as desk:  # states without trouble never show an old reason
        desk.team("Bánh", leader="an")
        desk.given().update(status="team_running", reason="chuyện cũ")
        assert "chuyện cũ" not in desk("job", team="Bánh", task="t1")


if __name__ == "__main__":
    run({name: call for name, call in globals().items()
         if getattr(call, "__module__", "") == __name__})
