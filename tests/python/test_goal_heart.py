"""The background beat, guard watch and closing of stuck goals (nhip-muc-tieu 4, 5, 7)."""
import asyncio
import json
import math
import os
import sqlite3
import time

import _goal_pulse_kit as kit  # first: it puts server/ on the path
from _goal_pulse_kit import DAY, HOUR, NOW

import goal_heart
import goal_policy as policy
from goal_base import SQL_BATCH


def ready_goal(w, goal="g1", at=NOW, **more):
    w.goal(goal, **more)
    w.book.set_timer(goal, "review", at, now=NOW)


def test_N7_no_store_or_paused_process_does_nothing(world):
    ready_goal(world)
    os.environ["NAOTA_RESONANCE_TICK_PAUSED"] = "1"
    try:
        world.beat()
    finally:
        del os.environ["NAOTA_RESONANCE_TICK_PAUSED"]
    assert world.ran == []
    os.remove(world.path)
    world.beat()
    assert not os.path.exists(world.path)


def test_N7_idle_beat_asks_once(world):
    ready_goal(world, at=NOW + HOUR)
    world.beat()
    del world.asked[:]
    world.beat(NOW + 30)
    assert len(world.asked) == 1 and world.ran == []


def test_N7_questions_for_a_wake_do_not_grow_with_goals(world):
    counts = []
    for more in (0, 60):
        for n in range(more):
            world.goal("x%d" % n)
            world.book.set_timer("x%d" % n, "review", NOW + 9e6, now=NOW)
        ready_goal(world, "g%d" % more)
        world.heart._swept = NOW
        del world.asked[:]
        world.beat()
        counts.append(len(world.asked))
    assert counts[0] == counts[1]


def test_N7_ten_goals_in_four_beats_oldest_first(world):
    for n in range(10):
        ready_goal(world, "g%d" % n, at=NOW - n)
    for beat in range(4):
        world.beat(NOW + 30 * beat)
        assert len(world.ran) < 10 or beat == 3
    assert world.ran == ["g%d" % n for n in range(9, -1, -1)]


def test_L3_18_example_8_unplugged_brain_takes_no_place(world):
    usb = world.new_brain("usb")
    for n in range(8):
        ready_goal(world, "a%d" % n, at=NOW - DAY, brain=usb)
    ready_goal(world, "b")
    world.away.add(usb)
    world.beat()
    assert world.ran == ["b"] and world.due("a0") == NOW - DAY
    world.away.clear()
    world.beat(NOW + 30)
    assert len(world.ran) == 1 + goal_heart.GOALS_A_BEAT


def test_L3_19_one_failing_goal_spoils_nothing(world):
    ready_goal(world, "bad", at=NOW - 5)
    ready_goal(world, "good")
    fine = world.heart.work
    world.heart.work = lambda wake: 1 / 0 if wake["goal_id"] == "bad" else fine(wake)
    world.beat()
    assert world.ran == ["good"]
    line = world.book.log(world.brain, "bad")[0]
    assert (line["decision"], line["error_code"]) == ("blocked", "ZeroDivisionError")
    assert NOW < world.due("bad") <= NOW + HOUR  # not every beat


def test_L3_19_cancel_stops_the_beat(world):
    ready_goal(world, "g1")
    ready_goal(world, "g2")
    ran = []

    async def stopped(wake):
        ran.append(wake["goal_id"])
        raise asyncio.CancelledError
    world.heart.work = stopped
    try:
        world.beat()
    except asyncio.CancelledError:
        assert len(ran) == 1
        return
    raise AssertionError("cancel must pass through")


def test_N7_overlapping_beats_are_skipped(world):
    ready_goal(world)
    calls = []

    async def slow(wake):
        calls.append(1)
        await asyncio.sleep(0.1)

    async def both():
        await asyncio.gather(world.heart.beat(NOW), world.heart.beat(NOW))
    world.heart.work = slow
    asyncio.run(both())
    assert calls == [1]
    assert world.book.log(world.brain, "g1")[0]["decision"] == "evaluate"


def test_L3_20_slow_store_does_not_hold_the_loop(world):
    ready_goal(world)
    world.notices.post("g1", "goal.failed", now=NOW)
    plain = world.store._write

    def slow():
        time.sleep(0.16)
        return plain()
    world.store._write = slow
    world.now = NOW

    async def run():
        return await kit.worst_lag(world.heart.beat(NOW))
    lag, _ = asyncio.run(run())
    assert world.ran == ["g1"] and len(world.sent) == 1
    assert lag < 0.06, lag


def test_N7_settle_runs_in_every_state_and_is_tried_again(world):
    for n, state in enumerate(({"paused": 1}, {"status": "cancelled"}, {"status": "succeeded"})):
        world.goal("g%d" % n, **state)
        world.book.set_settle("g%d" % n, NOW, now=NOW)
    world.beat()
    assert sorted(world.settled) == ["g0", "g1", "g2"]
    assert NOW < world.due("g0", "settle") <= NOW + HOUR
    world.heart.settle = lambda wake: world.book.clear_settle(wake["goal_id"])
    world.beat(NOW + HOUR)
    assert world.count("wakeups") == 0


# -- guards

def guarded(w, on=True, **more):
    key = w.agent(on=on)["agent_key"]
    w.goal(guards=["giữ giá", {"text": "không gửi tin"}], agent=key, **more)
    w.book.watch("g1", at=NOW, now=NOW - HOUR)
    return key


def test_L3_11_watch_keeps_result_and_plans_the_next(world):
    guarded(world, paused=1)
    world.book.record("g1", "feedback", "fb:1", now=NOW - 9)
    world.book.finish(world.claim(NOW - 5), "blocked", now=NOW - 5)
    for status in ("ok", "unknown"):
        world.measured = {"status": status}
        now = world.due(kind="observe")
        world.beat(now)
        assert now < world.due(kind="observe") <= now + HOUR
    assert world.kept == ["g1", "g1"] and world.stopped == [] and world.ran == []
    assert world.pending() == ["feedback", "guard_observe"]
    line = world.book.log(world.brain, "g1")[-1]
    assert (line["decision"], line["why"], line["model_calls"]) == ("observe", "unknown", 0)
    assert line["next_code"] == "guard_observe"


def test_L3_11_broken_guard_stops_for_good(world):
    guarded(world)
    world.measured = {"status": "broken"}
    world.beat()
    assert world.stopped == ["g1"] and world.count("wakeups") == 0
    world.registry.set_enabled(world.owner, "lan", False, now=NOW)
    world.registry.set_enabled(world.owner, "lan", True, now=NOW)
    assert world.pending() == []  # L3-12: only the owner reopens it


def test_L3_11_example_3_each_loss_is_told_once(world):
    key = guarded(world)
    for n in range(3):
        now = NOW + n * HOUR
        world.registry.set_enabled(world.owner, "lan", False, now=now)
        world.beat(max(now, world.due(kind="observe")))
        world.beat(now + 90)
        assert world.due(kind="observe") is None
        world.registry.set_enabled(world.owner, "lan", True, now=now + 100)
        assert world.due(kind="observe") == now + 100
    rows = world.rows("SELECT * FROM outbox WHERE kind='goal.monitoring_lost'")
    assert [r["idem"] for r in rows] == ["monitoring_lost:%s:%d:agent_off" % (key, v)
                                         for v in (2, 4, 6)]
    assert json.loads(rows[0]["payload_json"])["guards"] == "giữ giá; không gửi tin"
    assert json.loads(rows[0]["payload_json"])["reason"] == "agent_off"


def test_L3_11_no_owner_and_no_guards(world):
    for g in ("g1", "g2"):
        world.goal(g, guards=["a"])
        world.book.watch(g, NOW, now=NOW)
    world.run("UPDATE goal_revisions SET frame_json='{}' WHERE goal_id='g2'")
    world.beat()
    assert [r["idem"] for r in world.rows("SELECT idem FROM outbox")] == [
        "monitoring_lost:-:0:unassigned"]
    assert world.due("g2", "observe") is None


def test_L3_11_failing_measure_is_tried_again(world):
    guarded(world)
    world.heart.measure = lambda g, b: 1 / 0
    world.beat()
    assert NOW < world.due(kind="observe") <= NOW + HOUR and world.pending() == ["guard_observe"]


# -- closing

def test_N5_stuck_goal_closes_once_after_three_days(world):
    for code in goal_heart.STUCK_BLOCKS:
        world.goal(code, run_state="blocked", block=code, at=NOW)
    world.goal("paused", run_state="blocked", block="budget", paused=1, at=NOW)  # example 4
    world.goal("other", run_state="blocked", block="guard", at=NOW)
    world.goal("busy", run_state="waiting", block="budget", at=NOW)
    world.book.record("budget", "feedback", "fb:1", now=NOW)
    assert world.heart.close_stuck(NOW + 3 * DAY) == 0
    assert world.heart.close_stuck(NOW + 3 * DAY + 1) == 5
    assert world.heart.close_stuck(NOW + 9 * DAY) == 0
    goal = world.rows("SELECT * FROM goals WHERE id='budget'")[0]
    assert (goal["status"], goal["run_state"], goal["block_reason"]) == ("cancelled", "dormant", "")
    event = world.rows("SELECT * FROM goal_events WHERE goal_id='budget'")[0]
    assert (event["kind"], event["source"], event["by"]) == ("expired", "host", "host")
    assert json.loads(event["payload_json"]) == {"reason": "budget", "days": 3}
    news = world.rows("SELECT * FROM outbox WHERE goal_id='budget'")
    assert [n["idem"] for n in news] == ["expired:budget:1"]
    assert json.loads(news[0]["payload_json"]) == {"reason": "budget", "days": 3, "revision": 1}
    assert sorted(world.released) == sorted(goal_heart.STUCK_BLOCKS)
    assert world.pending("budget") == [] and world.count("goals", "status='active'") == 3


def test_N5_closing_is_all_or_nothing(world):
    world.goal(run_state="blocked", block="budget")
    world.heart.release_rounds = lambda c, g: 1 / 0
    assert world.heart.close_stuck(NOW + 4 * DAY) == 0
    assert world.rows("SELECT status FROM goals")[0]["status"] == "active"
    assert world.count("goal_events") == world.count("outbox") == 0


def test_N7_sweep_comes_round_within_ten_minutes(world):
    world.beat()
    world.goal(run_state="blocked", block="budget", at=NOW - 3 * DAY + 5)
    for beat in range(1, 21):
        world.beat(NOW + 30 * beat)
    assert world.rows("SELECT status FROM goals")[0]["status"] == "cancelled"
    assert [m["kind"] for m in world.sent] == ["goal.expired"]


def test_N8_example_5_after_a_night_off(world):
    for n in range(5):
        ready_goal(world, "g%d" % n, at=NOW + n)
    for beat in range(3):
        world.beat(NOW + 8 * HOUR + 30 * beat)
    assert world.ran == ["g0", "g1", "g2", "g3", "g4"]


def test_N2_whole_round_with_a_worker(world):
    """One goal from creation to met, driven only through the public face."""
    world.goal()
    world.book.record("g1", "created", "rev:1", now=NOW)
    judged = iter([1, 3])

    def work(wake):
        now, book = world.now, world.book
        facts = book.facts(wake, now=now)
        d = policy.decide(wake["reasons"], facts["has_work"], "unknown", facts["rounds_left"],
                          facts["progress"], prepare_failed_at=facts["prepare_failed_at"])
        assert d["decision"] == "work"
        action = "act_%d" % now
        with world.store.writing() as c:
            c.execute("INSERT INTO actions VALUES(?,'g1',1,'work','running','{}','{}',?)",
                      (action, now))
            c.execute("UPDATE goals SET calls_used=calls_used+1")
            book.serve_decision(wake, d, action, conn=c, now=now)
            book.ledger.open("g1", 1, action, d["code"] in policy.FRESH_START, c, now)
        met = next(judged)
        world.run("UPDATE actions SET status='succeeded'")
        progress = book.ledger.close("g1", 1, action, met_count=met, now=now)
        if met < 3:
            assert book.plan_retry("g1", 1, "retry_not_met", progress, 5, now=now)["why"] == ""
        else:
            book.plan_review("g1", 1, "met", True, now=now)
        book.finish(wake, d["decision"], action_id=action, model_calls=1, met_count=met, now=now)
    world.heart.work = work
    world.beat()
    assert world.pending() == ["retry_not_met"]
    world.beat(world.due())
    assert world.pending() == ["review"]
    log = world.book.log(world.brain, "g1")
    assert [(r["decision"], r["model_calls"]) for r in log] == [("work", 1), ("work", 1)]



def test_noi_N1_waits_grow_and_turn_round_at_the_deadline(world):
    for first, longest in ((policy.RETRY_FIRST, policy.RETRY_MAX),
                           (policy.REVIEW_FIRST, policy.REVIEW_MAX),
                           (policy.DRIFT_FIRST, policy.DRIFT_MAX)):
        waits = [policy.backoff(first, n, longest) for n in range(60)]
        assert waits[0] == first and waits[-1] == longest == policy.backoff(first, 9999, longest)
        assert all(math.isclose(b, min(policy.GROWTH * a, longest))
                   for a, b in zip(waits, waits[1:]))
    end = NOW + DAY
    now, left = NOW, []
    while now < end:
        left.append(end - now)
        now, code = policy.next_look(now, 60, end)
    assert now == end and code == "deadline"
    for a, b in zip(left, left[1:]):  # a share of what is left, never denser than asked
        assert math.isclose(a - b, max(a * policy.DEADLINE_SHARE, policy.NEAR_DEADLINE))


def test_noi_N1_marks_have_no_length_of_our_own(world):
    world.goal()
    world.book.plan_review("g1", 1, "mark", False, now=NOW)
    ref = world.rows("SELECT source_ref FROM wake_reasons")[0]["source_ref"].split(":")
    assert ref[:2] == ["t", "0"] and (len(ref[2]), len(ref[3])) == (64, 32)


def test_noi_N1_full_batches_fit_an_old_sqlite(world):
    world.goal()
    with world.store.writing() as c:
        if hasattr(c, "setlimit"):  # Python 3.11 and later can play an old SQLite
            c.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        for n in range(SQL_BATCH + 1):
            world.book._insert(c, {"id": "g1", "brain_id": world.brain, "revision": 1},
                               "feedback", "event", "fb:%d" % n, NOW, NOW)
        ids = [r["id"] for r in world.store.rows("SELECT id FROM wake_reasons", (), c)]
        assert len(world.book.serve("g1", ids, "act_1", conn=c, now=NOW)) == SQL_BATCH + 1
        assert world.book.release("g1", "act_1", c, NOW) == SQL_BATCH + 1


if __name__ == "__main__":
    kit.main(globals())
