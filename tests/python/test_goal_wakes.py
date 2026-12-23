"""When a goal is worked on again (nhip-muc-tieu). N = that file."""
import json
import os
import sqlite3
from datetime import datetime

import _goal_pulse_kit as kit  # first: it puts server/ on the path
from _goal_pulse_kit import DAY, HOUR, MIN, NOW

import goal_policy as policy
import goal_wakes as wakes
from goal_policy import decide, may_retry

IDLE = dict(policy.NO_ATTEMPT)


def due(*codes, at=NOW):
    return [{"code": c, "created_at": at} for c in codes]


def choose(*codes, has_work=True, result="not_met", rounds=5, progress=None, **more):
    d = decide(due(*codes), has_work, result, rounds, dict(IDLE, **(progress or {})), **more)
    return d["decision"], d["code"]


# -- section 2: what opens a round

def test_N2_openers(world):
    for code in ("feedback", "user_schedule", "user_retry", "review_changes"):
        assert choose(code) == ("work", code)
    for code in ("created", "revised", "assigned"):
        assert choose(code, has_work=False) == ("work", code)
        assert choose(code) == ("evaluate", "")
    for code in ("retry_not_met", "error_retry", "recovery"):
        assert choose(code) == ("work", code)
    assert choose("method_followup", holds_round=True) == ("work", "method_followup")
    assert choose("method_followup") == ("evaluate", "")
    assert choose("method_trial", trial_ready=True) == ("trial", "method_trial")
    assert choose("method_trial") == ("evaluate", "")


def test_N2_checks_and_unknown_codes_open_nothing(world):
    for code in ("review", "deadline", "agent_recheck", "guard_recheck", "drift_recheck",
                 "resumed", "handoff_done", "action_recovery", "agent_enabled", "review_due",
                 "review_retry", "odd"):
        assert choose(code, has_work=False) == ("evaluate", "")


def test_N2_met_or_waiting_for_owner_never_opens(world):
    for result in ("met", "waiting_human"):
        assert choose("feedback", "created", has_work=False, result=result)[0] == "evaluate"


def test_L3_1_one_decision_in_order(world):
    everything = ("retry_not_met", "method_trial", "method_followup", "created", "feedback")
    ready = {"trial_ready": True, "holds_round": True}
    assert choose(*everything, has_work=False, **ready)[1] == "feedback"
    assert choose(*everything[:3], **ready)[1] == "method_followup"
    assert choose(*everything[:2], **ready)[1] == "method_trial"


def test_L3_2_out_of_rounds(world):
    assert choose("feedback", rounds=0) == ("exhausted", "feedback")
    assert choose("feedback", rounds=0, holds_round=True) == ("work", "feedback")
    assert choose("created", has_work=False, rounds=0, holds_round=True)[0] == "exhausted"
    assert choose("retry_not_met", rounds=0)[0] == "exhausted"


def test_L3_3_failed_preparation_waits_except_for_new_words(world):
    failed = {"prepare_failed_at": NOW + 5}
    assert choose("created", "feedback", has_work=False, **failed)[0] == "evaluate"
    fresh = decide(due("created") + due("feedback", at=NOW + 6), False, "unknown", 5, IDLE, **failed)
    assert (fresh["decision"], fresh["code"]) == ("work", "feedback")


# -- section 3: limits

def test_N3_example_1_last_round_is_the_owners(world):
    assert may_retry(IDLE, 1) == "reserve" and may_retry(IDLE, 2) == ""
    assert choose("retry_not_met", rounds=1)[0] == "evaluate"
    assert choose("feedback", rounds=1)[0] == "work"


def attempt(w, action, met=None, error=None, **more):
    w.book.ledger.open("g1", 1, action, now=NOW, **more)
    return w.book.ledger.close("g1", 1, action, met_count=met, error=error, now=NOW)


def test_N3_example_2_better_means_above_the_best(world):
    world.goal()
    attempt(world, "act_1", 2)
    assert may_retry(attempt(world, "act_2", 1), 5) == ""
    p = attempt(world, "act_3", 2)
    assert (p["best"], p["stall"]) == (2, 2) and may_retry(p, 5) == "stalled"
    p = attempt(world, "act_4", 3)
    assert (p["best"], p["stall"]) == (3, 0) and may_retry(p, 5) == ""


def test_N3_example_3_three_failures_even_with_a_result_between(world):
    world.goal()
    attempt(world, "act_1", error="network")
    attempt(world, "act_2", 1)
    p = attempt(world, "act_3", error="timeout")
    assert p["fails"] == 2 and may_retry(p, 5) == ""
    p = attempt(world, "act_4", error="odd" * 50)
    assert may_retry(p, 5) == "failed_out" and len(p["last_error"]) == 80


def test_L3_4_every_refusal_is_told_apart(world):
    for code in ("engine_build", "engine_blocked", "budget_exhausted", "output_scope",
                 "invalid_action_id", "too_large", "snapshot_mismatch"):
        assert may_retry(dict(IDLE, last_error=code, fails=1), 5) == "hopeless_error"
    assert may_retry(IDLE, 0) == "exhausted"
    world.goal()
    plan = world.book.plan_retry("g1", 1, "retry_not_met", dict(IDLE, stall=2), 5, now=NOW)
    assert plan == {"why": "stalled", "due_at": None} and world.pending() == []


def test_N3_fresh_start_resets_counts_not_the_best(world):
    world.goal()
    attempt(world, "act_1", 2)
    attempt(world, "act_2", 2)
    attempt(world, "act_3", error="network")
    world.book.ledger.open("g1", 1, "act_4", fresh=True, now=NOW)
    p = world.book.ledger.progress("g1", 1)
    assert (p["best"], p["stall"], p["fails"], p["last_error"]) == (2, 0, 0, "")
    assert world.book.ledger.progress("g1", 2) == IDLE  # a new revision has its own book


def test_N3_held_or_dropped_attempts_do_not_count(world):
    world.goal()
    attempt(world, "act_1", 1)
    world.book.ledger.open("g1", 1, "act_2", now=NOW)
    p = world.book.ledger.close("g1", 1, "act_2", held=True, now=NOW)
    assert (p["stall"], p["fails"]) == (0, 0)
    world.book.ledger.open("g1", 1, "act_3", now=NOW)
    world.book.ledger.drop("g1", 1, "act_3", now=NOW)
    assert world.book.ledger.progress("g1", 1) == p


def test_L3_5_chat_version_is_the_first_attempt(world):
    world.goal()
    p = world.book.ledger.adopt("g1", 1, 2, now=NOW)
    assert (p["best"], p["stall"]) == (2, 0) and may_retry(p, 5) == ""
    assert world.book.ledger.adopt("g1", 1, 2, now=NOW)["stall"] == 0
    assert world.book.facts({"goal_id": "g1"}, now=NOW)["has_work"] is True


def test_L3_6_crash_before_closing_still_counts_once(world):
    world.goal()
    ledger = world.book.ledger
    for n, (status, field) in enumerate((("failed", "fails"), ("succeeded", "stall"),
                                         ("uncertain", "fails"))):
        action = "act_%d" % n
        world.action(action, status="running", receipt='{"error_code": "network"}')
        ledger.open("g1", 1, action, now=NOW)
        before = ledger.progress("g1", 1)
        world.run("UPDATE actions SET status=? WHERE id=?", status, action)
        after = ledger.progress("g1", 1)
        assert after[field] == before[field] + 1
        assert ledger.progress("g1", 1) == after
        ledger.open("g1", 1, "act_x%d" % n, now=NOW)  # persists the lost one
        ledger.close("g1", 1, action, error="late", now=NOW)
        ledger.drop("g1", 1, "act_x%d" % n)
        assert ledger.progress("g1", 1)[field] == after[field]
    world.action("act_9", status="cancelled")
    before = ledger.progress("g1", 1)
    ledger.open("g1", 1, "act_9", now=NOW)
    ledger.open("g1", 1, "act_9", now=NOW)
    assert ledger.progress("g1", 1) == before


def test_L3_6_closing_twice_counts_once_and_shares_the_transaction(world):
    world.goal()
    with world.store.writing() as c:
        opened = world.opened
        world.book.ledger.open("g1", 1, "act_1", conn=c, now=NOW)
        assert world.opened == opened
    for _ in range(3):
        p = world.book.ledger.close("g1", 1, "act_1", error="network", now=NOW)
    assert p["fails"] == 1


def test_N9_5_retry_of_unmet_part_within_15_minutes_then_further(world):
    world.goal()
    waits, now = [], NOW
    for n in range(4):
        plan = world.book.plan_retry("g1", 1, "retry_not_met", IDLE, 5, now=now)
        waits.append(plan["due_at"] - now)
        now = plan["due_at"]
        world.book.serve("g1", [r["id"] for r in world.book.reasons(world.brain, "g1")],
                         "act_%d" % n, "retry_not_met", now=now)
    assert waits[0] <= 15 * MIN and waits == sorted(set(waits)) and max(waits) <= DAY
    world.book.record("g1", "feedback", "fb:1", now=now)
    world.book.serve("g1", [r["id"] for r in world.book.reasons(world.brain, "g1")], "act_9",
                     "feedback", now=now + 1)
    plan = world.book.plan_retry("g1", 1, "retry_not_met", IDLE, 5, now=now + 2)
    assert plan["due_at"] - now - 2 == waits[0]


def test_N9_5_error_retry_times_and_provider_reset(world):
    world.goal()
    waits = [world.book.plan_retry("g1", 1, "error_retry", dict(IDLE, fails=n), 5, now=NOW)
             ["due_at"] - NOW for n in (1, 2)]
    assert waits[0] <= HOUR and waits[0] < waits[1] <= DAY
    plan = world.book.plan_retry("g1", 1, "error_retry", dict(IDLE, fails=1), 5,
                                 reset_at=NOW + 9 * HOUR, now=NOW)
    assert plan["due_at"] > NOW + 9 * HOUR
    assert len(world.pending()) == 1


# -- section 4: routine looks

def test_N4_reviews_thin_out_and_restart_on_change(world):
    world.goal()
    gaps, now = [], NOW
    for _ in range(9):
        nxt = world.book.plan_review("g1", 1, "same", True, now=now)
        assert world.book.plan_review("g1", 1, "same", True, now=now) == nxt  # not pushed away
        gaps.append(nxt - now)
        now = nxt
    assert gaps[0] <= 6 * HOUR and gaps == sorted(gaps) and max(gaps) <= 7 * DAY
    assert gaps[-1] == gaps[-2]
    assert world.book.plan_review("g1", 1, "changed", True, now=now) - now == gaps[0]


def test_N4_deadline_is_looked_at_exactly_and_closer_before(world):
    world.goal()
    end, now, looks = NOW + 6 * DAY + 123, NOW, []
    while now < end:
        now = world.book.plan_review("g1", 1, "same", False, end, now=now)
        looks.append(now)
    assert looks[-1] == end and world.pending() == ["deadline"]
    assert looks[-1] - looks[-2] < looks[1] - looks[0]
    assert world.count("outbox") == 0
    for step in (0, 5, HOUR):
        world.book.plan_review("g1", 1, "x%s" % step, False, end, now=end + step)
    news = world.rows("SELECT * FROM outbox")
    assert len(news) == 1 and news[0]["idem"] == "deadline_passed:1"
    assert json.loads(news[0]["payload_json"]) == {"at": end, "revision": 1}
    assert world.pending() == ["review"]


def test_N4_met_or_broken_deadline_is_not_reported(world):
    world.goal()
    world.book.plan_review("g1", 1, "a", True, NOW - 5, now=NOW)
    for bad in ("soon", "", [], {}, True, float("nan"), float("inf"), "9999-99-99", -4):
        assert policy.read_deadline(bad) is None
        world.book.plan_review("g1", 1, str(bad), False, bad, now=NOW)
    assert world.count("outbox") == 0
    assert policy.read_deadline("2027-01-15T08:00:00Z") == 1_800_000_000.0
    assert datetime.fromtimestamp(policy.read_deadline("2027-01-15")).hour == 23


def test_L3_7_untouched_maintenance_goal_costs_one_round_in_30_days(world):
    world.goal()
    world.book.record("g1", "created", "rev:1", now=NOW)
    now, rounds, looks = NOW, 0, 0
    while now < NOW + 30 * DAY:
        wake = world.claim(now)
        d = decide(wake["reasons"], rounds > 0, "met" if rounds else "unknown", 6 - rounds, IDLE)
        rounds += d["decision"] == "work"
        world.book.serve_decision(wake, d, "act_1", now=now)
        world.book.plan_review("g1", 1, "ok", True, now=now)
        world.book.finish(wake, d["decision"], now=now)
        now, looks = world.due(), looks + 1
    assert rounds == 1 and looks < 12


def test_L3_8_waiting_for_owner_has_no_retry_or_look(world):
    world.goal(guards=["a"])
    world.book.set_timer("g1", "retry_not_met", NOW + 5, now=NOW)
    world.book.set_timer("g1", "deadline", NOW + 5, now=NOW)
    world.book.watch("g1", now=NOW)
    world.book.rest("g1", 1, now=NOW)
    assert world.pending() == ["guard_observe"] and world.due() is None


def test_L3_9_drift_look_thins_out_and_is_not_moved(world):
    world.goal(run_state="waiting", block="source_drift")
    first = world.book.plan_drift("g1", 1, "h1", now=NOW)
    assert first - NOW <= HOUR
    assert world.book.plan_drift("g1", 1, "h2", now=NOW + 60) == first
    world.book.record("g1", "feedback", "fb:1", now=NOW + 60)
    gaps, now = [first - NOW], first
    for _ in range(8):
        nxt = world.book.plan_drift("g1", 1, "h1", now=now)
        gaps.append(nxt - now)
        now = nxt
    assert gaps[1] > gaps[0] and gaps == sorted(gaps) and max(gaps) <= DAY


def test_L3_10_exactly_one_watch(world):
    world.goal(guards=["giữ giá"], paused=1)
    world.book.watch("g1", now=NOW)
    planned = world.due(kind="observe")
    assert NOW < planned <= NOW + HOUR
    world.book.watch("g1", now=NOW + 500)
    world.revise(guards=["giữ giá", "b"])
    world.book.record("g1", "revised", "rev:2", now=NOW + 600)
    assert world.due(kind="observe") == planned and world.pending().count("guard_observe") == 1
    assert world.rows("SELECT slot, wake_kind FROM wake_reasons WHERE code='guard_observe'")[0] \
        == {"slot": "observe", "wake_kind": "observe"}
    world.revise(revision=3)
    world.book.record("g1", "revised", "rev:3", now=NOW + 700)
    assert world.due(kind="observe") is None and "guard_observe" not in world.pending()


# -- section 5: parked goals

def test_N5_parked_goal_keeps_reasons_and_follows_only_checks(world):
    states = [{"paused": 1}, {"run_state": "blocked", "block": "budget"}] + [
        {"run_state": "waiting", "block": b}
        for b in ("source_drift", "handoff", "fit_rejected", "publish_settling")]
    for n, state in enumerate(states):
        g = world.goal("g%d" % n)
        world.book.record(g, "created", "rev:1", now=NOW)
        world.book.set_timer(g, "retry_not_met", NOW + 60, now=NOW)
        world.set_goal(g, **{"block_reason" if k == "block" else k: v for k, v in state.items()})
        world.book.refresh(g, now=NOW)
        assert world.due(g) is None and len(world.pending(g)) == 2
        for code in policy.PARKED_CHECKS:
            world.book.set_timer(g, code, NOW + 90, now=NOW)
            assert world.due(g) == NOW + 90
            world.book.cancel(g, (wakes.slot_of(code),), now=NOW)
        world.set_goal(g, paused=0, run_state="ready", block_reason="")
        world.book.refresh(g, now=NOW)
        assert world.due(g) == NOW


def test_N5_waiting_for_the_owner_is_not_parked(world):
    world.goal(run_state="waiting", block="human")
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    assert world.due() == NOW


def test_N5_news_wakes_a_parked_goal_once_and_is_kept(world):
    world.goal(run_state="blocked", block="budget")
    world.book.set_timer("g1", "agent_recheck", NOW + HOUR, now=NOW)
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    assert world.due() == NOW
    world.book.refresh("g1", now=NOW)
    assert world.due() == NOW
    wake = world.claim()
    assert [r["code"] for r in wake["reasons"]] == ["feedback"]
    world.book.serve_decision(wake, choose_dict("feedback", rounds=0), now=NOW)
    world.book.finish(wake, "blocked", now=NOW)
    assert world.due() == NOW + HOUR and "feedback" in world.pending()
    assert world.claim(NOW + 60) is None


def choose_dict(*codes, **more):
    d = choose(*codes, **more)
    return {"decision": d[0], "code": d[1], "why": ""}


def test_N5_news_arriving_during_the_wake_still_gets_its_look(world):
    world.goal(run_state="blocked", block="budget")
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    wake = world.claim()
    world.book.record("g1", "feedback", "fb:2", now=NOW + 1)
    assert world.claim(NOW + 2) is None  # the wake in progress keeps its claim
    world.book.finish(wake, "blocked", now=NOW + 3)
    assert [r["source_ref"] for r in world.claim(NOW + 3)["reasons"]] == ["fb:1", "fb:2"]


def test_N8_example_7_overdue_retry_runs_once_when_auto_returns(world):
    key = world.agent()["agent_key"]
    world.goal(agent=key)
    world.book.set_timer("g1", "retry_not_met", NOW + 2 * HOUR, now=NOW)
    world.registry.set_enabled(world.owner, "lan", False)
    world.set_goal(run_state="blocked", block_reason="agent_off")
    world.book.refresh("g1", now=NOW + HOUR)
    assert world.claim(NOW + 2.5 * HOUR) is None
    world.registry.set_enabled(world.owner, "lan", True, now=NOW + 3 * HOUR)
    world.set_goal(run_state="ready", block_reason="")
    wake = world.claim(NOW + 3 * HOUR)
    d = decide(wake["reasons"], True, "not_met", 5, IDLE)
    assert (d["decision"], d["code"]) == ("work", "retry_not_met")
    world.book.serve_decision(wake, d, "act_1", now=NOW + 3 * HOUR)
    world.book.finish(wake, "work", now=NOW + 3 * HOUR)
    assert world.pending() == [] and world.due() is None


def test_N5_future_reasons_do_not_run_early_after_unparking(world):
    world.goal(paused=1)
    world.book.set_timer("g1", "retry_not_met", NOW + HOUR, now=NOW)
    world.set_goal(paused=0)
    world.book.record("g1", "resumed", "ev:1", now=NOW)
    wake = world.claim()
    assert [r["code"] for r in wake["reasons"]] == ["resumed"]
    world.book.serve_decision(wake, choose_dict("resumed"), now=NOW)
    world.book.finish(wake, "evaluate", now=NOW)
    assert world.due() == NOW + HOUR


def test_N5_agent_on_wakes_open_goals_but_not_paused_or_guard_stopped(world):
    key = world.agent(on=False)["agent_key"]
    world.goal("open", agent=key)
    world.goal("paused", agent=key, paused=1, guards=["a"])
    world.goal("stopped", agent=key, run_state="blocked", block="guard", guards=["a"])
    world.goal("over", agent=key, status="succeeded")
    world.registry.set_enabled(world.owner, "lan", True, now=NOW)
    assert world.pending("open") == ["agent_enabled"]
    assert world.pending("paused") == ["guard_observe"]  # L3-12
    assert world.due("paused", "observe") == NOW
    assert world.pending("stopped") == world.pending("over") == []
    assert world.book.wake_agent(world.brain, key, now=NOW) == 0  # same switch, same story
    ref = world.rows("SELECT source_ref FROM wake_reasons WHERE goal_id='open'")[0]
    assert ref["source_ref"] == "agent:%s:2" % key


def test_N5_finished_goal_loses_all_but_settle(world):
    world.goal(guards=["a"])
    world.book.record("g1", "created", "rev:1", now=NOW)
    world.book.set_settle("g1", NOW + 50, now=NOW)
    world.book.finish(world.claim(), "evaluate", now=NOW)
    world.set_goal(status="succeeded")
    world.book.end("g1", now=NOW)
    assert world.pending() == [] and world.count("wake_log") == 1
    assert [r["kind"] for r in world.rows("SELECT kind FROM wakeups")] == ["settle"]
    assert world.claim(NOW + 50)["kind"] == "settle"
    world.book.clear_settle("g1")
    assert world.count("wakeups") == 0


def test_N9_4_settle_time(world):
    world.goal()
    world.book.set_settle("g1", NOW + 50, now=NOW)
    world.book.set_settle("g1", NOW + 90, now=NOW)
    assert world.due(kind="settle") == NOW + 50
    world.book.set_settle("g1", NOW + 90, exact=True, now=NOW)
    assert world.due(kind="settle") == NOW + 90


# -- section 6: certainty

def test_N6_an_event_is_written_once_even_after_serving(world):
    world.goal()
    assert world.book.record("g1", "feedback", "fb:1", now=NOW) is True
    assert world.book.record("g1", "feedback", "fb:1", now=NOW) is False
    world.book.serve("g1", [r["id"] for r in world.book.reasons(world.brain, "g1")], "act_1")
    assert world.book.record("g1", "feedback", "fb:1", now=NOW) is False
    assert world.book.state_of("g1", "feedback", "fb:1") == "served"
    assert world.book.state_of("g1", "feedback", "fb:2") is None


def test_N6_timers_replace_only_their_own_class(world):
    world.goal()
    for code in ("retry_not_met", "error_retry", "guard_observe", "trial_recovery",
                 "review_recheck", "prepare_recheck", "review", "drift_recheck", "odd_code"):
        world.book.set_timer("g1", code, NOW + 9, now=NOW)
    assert world.pending() == ["error_retry", "guard_observe", "trial_recovery",
                               "review_recheck", "prepare_recheck", "odd_code"]


def test_N9_1_old_slot_words_are_recognised_by_code(world):
    world.goal()
    world.run("INSERT INTO wake_reasons(goal_id,brain_id,wake_kind,code,origin,slot,revision,"
              "source_ref,due_at,created_at) VALUES('g1',?,'work','recovery','timer','xyz',1,"
              "'old',5,5)", world.brain)
    world.book.set_timer("g1", "retry_not_met", NOW, now=NOW)
    assert world.pending() == ["retry_not_met"]


def test_L3_13_old_revision_never_touches_the_new(world):
    world.goal(revision=2)
    world.book.set_timer("g1", "retry_not_met", NOW + 9, now=NOW)
    assert world.book.set_timer("g1", "review", NOW, revision=1, now=NOW) is None
    world.book.cancel("g1", (wakes.RETRY,), revision=1, now=NOW)
    assert world.book.plan_review("g1", 1, "x", False, now=NOW) is None
    assert world.pending() == ["retry_not_met"] and world.due() == NOW + 9
    world.set_goal(status="failed")
    assert world.book.set_timer("g1", "review", NOW, now=NOW) is None


def test_L3_14_only_reasons_due_at_the_wake(world):
    world.goal()
    world.book.record("g1", "user_schedule", "us:1", due_at=NOW + HOUR, now=NOW)
    world.book.set_timer("g1", "review", NOW, now=NOW)
    wake = world.claim()
    assert [r["code"] for r in wake["reasons"]] == ["review"]
    world.book.serve_decision(wake, choose_dict("review"), now=NOW)
    world.book.finish(wake, "evaluate", now=NOW)
    assert world.pending() == ["user_schedule"] and world.due() == NOW + HOUR


def test_N6_old_revision_reasons_become_superseded(world):
    world.goal()
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    world.revise()
    world.book.record("g1", "revised", "rev:2", now=NOW)
    assert world.pending() == ["revised"]
    assert world.book.state_of("g1", "feedback", "fb:1") == "superseded"


def test_L3_15_opening_serves_all_and_release_returns_exactly_those(world):
    world.goal()
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    world.book.record("g1", "feedback", "fb:2", now=NOW)
    world.book.set_timer("g1", "retry_not_met", NOW, now=NOW)
    wake = world.claim()
    with world.store.writing() as c:
        opened = world.opened
        world.book.serve_decision(wake, choose_dict("feedback"), "act_1", conn=c, now=NOW)
        assert world.opened == opened
    assert world.pending() == []
    assert world.book.withdraw("g1", "feedback", "fb:2", now=NOW) == 0  # L3-16: evidence stays
    assert world.rows("SELECT settled_by FROM wake_reasons WHERE source_ref='fb:2'")[0][
        "settled_by"] == "reaction_changed:act_1"
    world.book.release("g1", "act_1", now=NOW)
    assert world.pending() == ["feedback", "retry_not_met"]
    world.book.finish(wake, "blocked", now=NOW)
    assert world.due() > NOW  # seen, not servable now: no spinning


def test_L3_15_release_keeps_the_newer_timer(world):
    world.goal()
    world.book.set_timer("g1", "review", NOW, now=NOW)
    world.book.serve("g1", [r["id"] for r in world.book.reasons(world.brain, "g1")], "act_1")
    world.book.set_timer("g1", "review", NOW + 9, now=NOW)
    world.book.release("g1", "act_1", now=NOW)
    assert world.pending() == ["review"] and world.due() == NOW + 9


def test_L3_15_blocked_and_evaluate_close_the_right_ones(world):
    for g, blocked, has_work, left in (
            ("g1", True, True, ["created", "retry_not_met", "agent_enabled"]),
            ("g2", False, True, []), ("g3", False, False, ["created"])):
        world.goal(g)
        world.book.record(g, "created", "rev:1", now=NOW)
        world.book.set_timer(g, "retry_not_met", NOW, now=NOW)
        world.book.set_timer(g, "agent_recheck", NOW, now=NOW)
        world.book.record(g, "agent_enabled", "agent:x:1", now=NOW)
        wake = {"goal_id": g, "reasons": world.book.due_reasons(world.brain, g, now=NOW)}
        world.book.serve_decision(wake, {"decision": "evaluate", "code": "", "why": "x"},
                                  has_work=has_work, blocked=blocked, now=NOW)
        assert world.pending(g) == left
    world.book.record("g3", "feedback", "fb:1", now=NOW)
    wake["reasons"] = world.book.due_reasons(world.brain, "g3", now=NOW)
    world.book.serve_decision(wake, {"decision": "evaluate", "code": "", "why": "met"}, now=NOW)
    assert world.pending("g3") == []


def test_L3_15_failed_preparation_does_not_spin(world):
    world.goal()
    world.book.record("g1", "created", "rev:1", now=NOW)
    wake = world.claim()
    world.book.serve_decision(wake, choose_dict("created", has_work=False), "act_1", now=NOW)
    with world.store.writing() as c:
        c.execute("UPDATE goals SET run_state='waiting', block_reason='prepare_error'")
        world.book.release("g1", "act_1", conn=c, now=NOW)
        world.book.set_timer("g1", "prepare_recheck", NOW + 1800, conn=c, now=NOW)
    world.book.finish(wake, "blocked", now=NOW)
    assert world.pending() == ["created", "prepare_recheck"] and world.due() == NOW + 1800
    assert world.book.facts(wake, now=NOW + 5)["prepare_failed_at"] == NOW
    world.book.record("g1", "feedback", "fb:1", now=NOW + 10)
    assert world.due() == NOW + 10  # new words are heard at once
    assert world.book.facts(wake, now=NOW + 1800)["prepare_failed_at"] is None


def test_L3_16_withdraw_pending(world):
    world.goal()
    world.book.record("g1", "feedback", "rx:dm:1", now=NOW)
    assert world.book.withdraw("g1", "feedback", ["rx:dm:1", "rx:dm:2"], now=NOW) == 1
    row = world.rows("SELECT state, settled_by FROM wake_reasons")[0]
    assert row == {"state": "superseded", "settled_by": "reaction_changed"}
    assert world.due() is None


def test_N10_unused_method_reasons_tell_the_holder_in_the_same_transaction(world):
    world.goal()
    world.book.record("g1", "method_followup", "x:1", now=NOW)
    world.book.record("g1", "method_trial", "x:2", now=NOW)
    ids = [r["id"] for r in world.book.reasons(world.brain, "g1")]
    world.book.on_unused = lambda c, g, rows: 1 / 0
    try:
        world.book.serve("g1", ids, "act_1", "method_followup")
        raise AssertionError("must fail together")
    except ZeroDivisionError:
        assert len(world.pending()) == 2
    world.book.on_unused = lambda c, g, rows: world.unused.append([r["code"] for r in rows])
    world.book.serve("g1", ids, "act_1", "method_followup")
    assert world.unused == [["method_trial"]]


def test_N6_one_wake_has_one_taker_and_returns_after_a_crash(world):
    world.goal()
    world.book.record("g1", "created", "rev:1", now=NOW)
    got = kit.together(*[lambda: world.claim(hold=900)] * 4)
    assert len([g for g in got if g]) == 1
    world.book.refresh("g1", now=NOW + 5)
    assert world.claim(NOW + 899) is None
    again = world.claim(NOW + 900)
    assert again and [r["code"] for r in again["reasons"]] == ["created"]
    world.book.finish([g for g in got if g][0], "blocked", now=NOW + 901)  # the dead one, late
    assert world.claim(NOW + 902) is None


def test_N6_log_line_and_200_kept(world):
    world.goal()
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    wake = world.claim()
    world.book.serve_decision(wake, choose_dict("feedback"), "act_1", now=NOW)
    world.book.set_timer("g1", "review", NOW + 77, now=NOW)
    world.book.finish(wake, "work", "w" * 400, "act_1", signature="s", model_calls=1,
                      met_count=2, now=NOW)
    line = world.book.log(world.brain, "g1")[0]
    assert json.loads(line["codes_json"]) == ["feedback"] and len(line["why"]) == 300
    assert line["seen_json"] == line["served_json"] == "[%d]" % wake["reasons"][0]["id"]
    assert (line["next_code"], line["next_due_at"], line["model_calls"]) == ("review", NOW + 77, 1)
    for n in range(205):
        world.book.note("g1", "adopt", why=str(n), now=NOW)
    assert world.count("wake_log") == 200
    assert [r["why"] for r in world.book.log(world.brain, "g1", 2)] == ["203", "204"]
    assert world.book.log("other brain", "g1") == []


def test_N6_broken_log_does_not_spoil_the_wake(world):
    world.goal()
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    wake = world.claim()
    world.run("DROP TABLE wake_log")
    world.book.serve_decision(wake, choose_dict("feedback"), "act_1", now=NOW)
    world.book.finish(wake, "work", now=NOW)
    assert world.count("wakeups") == 0


def test_L3_17_schedule_is_the_earliest_and_can_be_recomputed(world):
    world.goal()
    world.book.set_timer("g1", "retry_not_met", NOW + 60, now=NOW)
    world.book.set_timer("g1", "deadline", NOW + 30, now=NOW)
    assert world.due() == NOW + 30
    world.run("UPDATE wake_reasons SET state='served' WHERE code='deadline'")
    world.book.refresh("g1", now=NOW)
    assert world.due() == NOW + 60
    world.run("UPDATE wake_reasons SET state='served'")
    world.book.refresh("g1", now=NOW)
    assert world.due() is None


def test_N10_record_with_its_own_wake_time(world):
    world.goal()
    world.book.record("g1", "resumed", "ev:1", due_at=NOW, wake_at=NOW + 20, now=NOW)
    assert world.due() == NOW + 20
    world.goal("g2")
    world.book.record("g2", "resumed", "ev:1", due_at=NOW + 90, wake_at=NOW + 20, now=NOW)
    world.book.refresh("g2", now=NOW)
    assert world.due("g2") == NOW + 20 and world.claim(NOW + 20)


def test_N8_example_6_both_wait_through_a_restart(world):
    world.goal()
    world.book.set_timer("g1", "retry_not_met", NOW + 15 * MIN, now=NOW)
    assert world.book.plan_review("g1", 1, "x", False, NOW + 20 * MIN, now=NOW) == NOW + 20 * MIN
    world.prepare()
    assert sorted(world.pending()) == ["deadline", "retry_not_met"]
    world.book.cancel("g1", (wakes.RETRY,), now=NOW)
    wake = world.claim(NOW + 20 * MIN)
    assert decide(wake["reasons"], True, "not_met", 5, IDLE)["decision"] == "evaluate"


# -- section 9: tables and older files

def test_N9_1_tables_match_the_contract(world):
    want = {
        "wake_reasons": "id goal_id brain_id wake_kind code origin slot revision source_ref due_at "
                        "state created_at settled_at settled_by",
        "wakeups": "goal_id brain_id kind due_at reason updated_at",
        "wake_log": "id goal_id brain_id wake_kind policy_version decision revision seen_json "
                    "served_json codes_json why action_id error_code signature next_code "
                    "model_calls chain_start met_count next_due_at created_at",
        "heartbeat_state": "goal_id revision best stall fails last_error open_action updated_at",
        "outbox": "id goal_id kind payload_json created_at delivered_at idem"}
    c = sqlite3.connect(world.path)
    for table, columns in want.items():
        assert {r[1] for r in c.execute("PRAGMA table_info(%s)" % table)} == set(columns.split())
    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    c.close()
    assert {"wake_reasons_event", "wake_reasons_pending", "wakeups_due", "wake_log_goal",
            "outbox_idem", "resonance_agents_live", "goal_agents_key"} <= names


def old_file():
    """A store from before reasons existed: goals, a plain schedule, an early outbox."""
    w = kit.World(prepared=False)
    w.create_app_tables()
    w.run("CREATE TABLE wakeups(goal_id TEXT NOT NULL, brain_id TEXT NOT NULL, kind TEXT NOT NULL,"
          "due_at REAL NOT NULL, reason TEXT DEFAULT '', updated_at REAL NOT NULL,"
          "PRIMARY KEY(goal_id, kind))")
    w.run("CREATE TABLE outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT NOT NULL, "
          "kind TEXT NOT NULL, payload_json TEXT DEFAULT '{}', created_at REAL NOT NULL, "
          "delivered_at REAL)")
    return w


def feedback(w, goal, at, kind="feedback.text", revision=1):
    w.run("INSERT INTO goal_events(goal_id,revision,kind,created_at) VALUES(?,?,?,?)", goal,
          revision, kind, at)


def test_N9_3_rebuild_from_an_old_file(world):
    w = old_file()
    try:
        w.goal("new", at=NOW - 900, guards=["a"])
        w.goal("worked", at=NOW - 900)
        w.action("act_1", "worked", at=NOW - 500)
        feedback(w, "worked", NOW - 600)
        feedback(w, "worked", NOW - 400)
        feedback(w, "worked", NOW - 300, "feedback.goal_fit_rejected")
        feedback(w, "worked", NOW - 300, revision=2)
        w.goal("quiet", at=NOW - 900)
        w.action("act_2", "quiet", at=NOW - 500)
        w.run("INSERT INTO wakeups VALUES('quiet',?,'work',?,'',1)", w.brain, NOW + 44)
        w.goal("over", status="succeeded")
        try:
            with w.store.writing() as c:
                w.registry.prepare(c)
                w.notices.prepare(c)
                w.book.prepare(c, NOW)
                raise RuntimeError("power cut")  # L3-21
        except RuntimeError:
            pass
        w.prepare()
        assert w.pending("new") == ["created", "guard_observe"] and w.due("new") == NOW - 900
        assert w.pending("worked") == ["feedback"]
        assert w.book.state_of("worked", "feedback", "fb:2") == "pending"
        assert w.pending("quiet") == ["review"] and w.due("quiet") == NOW + 44
        assert w.pending("over") == []
        w.prepare()
        assert w.count("wake_reasons") == 4
    finally:
        w.close()


def test_N9_1_goal_stuck_before_the_upgrade_does_not_start_over(world):
    w = old_file()
    try:
        w.goal("g1")
        w.action("act_1")
        w.run("INSERT INTO outbox(goal_id,kind,payload_json,created_at,delivered_at) "
              "VALUES('g1','goal.stalled','{\"revision\": 1}',1,1)")
        w.goal("g2")
        for n in range(3):
            w.action("bad%d" % n, "g2", status="failed")
        w.prepare()
        assert may_retry(w.book.ledger.progress("g1", 1), 5) == "stalled"
        assert may_retry(w.book.ledger.progress("g2", 1), 5) == "failed_out"
    finally:
        w.close()


def test_L3_22_work_done_by_an_older_release(world):
    world.goal()
    world.book.record("g1", "created", "rev:1", now=NOW)
    world.book.record("g1", "feedback", "fb:1", now=NOW + 50)
    world.action("act_old", at=NOW + 10)
    world.action("act_new", at=NOW + 60, intent='{"wake_reasons": []}')
    world.run("UPDATE wakeups SET due_at=?, reason=''", NOW + 5000)
    world.prepare(NOW + 100)
    assert world.pending() == ["feedback"] and world.due() == NOW + 50
    assert world.rows("SELECT settled_by FROM wake_reasons WHERE code='created'")[0][
        "settled_by"] == "act_old"


def test_N9_3_schedule_left_by_an_older_release_becomes_a_look(world):
    world.goal()
    world.run("INSERT INTO wakeups VALUES('g1',?,'work',?,'x',1)", world.brain, NOW + 70)
    world.prepare()
    assert world.pending() == ["review"] and world.due() == NOW + 70


def test_N9_5_imposed_numbers(world):
    assert (policy.RESERVED_ROUNDS, policy.STALL_LIMIT, policy.FAIL_LIMIT) == (1, 2, 3)
    assert policy.RECHECK["handoff_wait"] == 30 and wakes.LOG_KEPT == 200
    assert all(policy.RECHECK[c] <= 6 * HOUR for c in ("agent_recheck", "guard_recheck"))
    assert policy.GUARD_EVERY <= HOUR


def test_N10_reading_is_per_brain_and_never_creates_the_file(world):
    world.goal()
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    assert len(world.book.reasons(world.brain, "g1")) == 1
    assert world.book.reasons("x", "g1") == world.book.schedule("x", "g1") == []
    assert world.book.schedule(world.brain, "g1")[0]["running"] is False
    os.remove(world.path)
    assert world.book.reasons(world.brain, "g1") == [] and not os.path.exists(world.path)


def test_N6_old_timers_are_swept_events_stay(world):
    world.goal()
    world.book.record("g1", "feedback", "fb:1", now=NOW)
    for n in range(5):
        world.book.set_timer("g1", "review", NOW + n, now=NOW + n)
    world.run("UPDATE wake_reasons SET state='served', settled_at=? WHERE origin='event'", NOW)
    world.book.set_timer("g1", "review", NOW, now=NOW + 40 * DAY)
    assert world.count("wake_reasons", "origin='timer'") == 2
    assert world.book.record("g1", "feedback", "fb:1", now=NOW) is False


if __name__ == "__main__":
    kit.main(globals())
