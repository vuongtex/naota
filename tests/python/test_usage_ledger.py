"""The ledger of turns and the sum of a group of runs (S1 to S24)."""
import hashlib
import json
import math
import threading
import time

from usage_kit import equal, run  # first: it sets the import path

import usage_ledger
from turn_summary import summarize_turns

TEAM = {"team_id": "T", "task_id": "K", "turn_id": "t1", "attempt": 1}
OTHER = {"role": "x", "turn_id": "u1", "attempt": 1}
TRIAL = {"experiment_id": "E", "trial_id": "R", "execution_id": "x1", "attempt": 1}


def rows(m):
    path = m.state / "usage-events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def totals(m):
    return json.loads((m.state / "usage.json").read_text(encoding="utf-8"))


def cell(m, key):
    return totals(m)["total"].get(key)


def test_s1_what_is_recorded(m):
    ledger = m.service().ledger
    ledger.record("openai", "gpt-5", 0, 0)
    ledger.record("openai", "gpt-5", -4, None, cost=math.inf)
    equal(rows(m), [])
    ledger.record("", None, 5, -1, cost=-3)
    row = rows(m)[0]
    equal({key: row[key] for key in ("provider", "model", "in", "out", "day", "cost")},
          {"provider": "?", "model": "?", "in": 5, "out": 0, "day": "2026-06-10", "cost": 0})
    equal(set(row), {"ts", "day", "provider", "model", "in", "out", "cost"})
    ledger.record("cli", "claude-x", 0, 0, cost=0.5)
    equal(cell(m, "cli|claude-x"), {"in": 0, "out": 0, "turns": 1, "cost": 0.5})


def test_s2_money_of_a_turn(m):
    ledger = m.service().ledger
    for given, wanted in ((("deepseek", "deepseek", 10 ** 6, 500_000), 0.28), (("deepseek", "deepseek", 1, 1, 0.7), 0.7),
                          (("openai", "nobody", 5, 5), None), (("openrouter", "nobody:free", 5, 5), 0),
                          (("cli", "claude-opus-5", 5, 5), 0), (("deepseek", "deepseek", 10 ** 6, 0, 0), 0.14),
                          (("deepseek", "deepseek", 1, 0), 1.4e-07)):
        ledger.record(*given)
        equal(rows(m)[-1]["cost"], wanted, str(given))
    equal(cell(m, "openai|nobody")["cost"], 0)


def test_s3_context_and_quota_book(m):
    heard = []
    s = m.service(current_execution=lambda: TEAM, quota_add=lambda *given: heard.append(given))
    s.ledger.record("openai", "gpt-5", 7, 3, event_id="e")
    s.ledger.record("openai", "gpt-5", 7, 3, event_id="e")
    s.ledger.record("openai", "gpt-5", 9, 3, event_id="e")
    s.ledger.record("openai", "gpt-5", 1, None, event_id="f")
    equal(heard, [("openai", "gpt-5", 10), ("openai", "gpt-5", 2), ("openai", "gpt-5", 1)])
    equal(rows(m)[0]["execution"], TEAM)

    def broken(*_):
        raise RuntimeError
    m.service(quota_add=broken).ledger.record("openai", "gpt-5", 1, 1)
    equal(len(rows(m)), 5)


def test_s3_rejected_execution_is_a_plain_turn(m):
    m.service().ledger.record("openai", "gpt-5", 7, 3, execution={"prompt": "secret"})
    equal((set(rows(m)[0]) & {"execution", "schema"}, cell(m, "openai|gpt-5")["turns"]), (set(), 1))


def test_s4_threads_and_speed(m):
    ledger = m.service().ledger

    def many():
        for _ in range(40):
            ledger.record("openai", "gpt-5", 1, 1)
    threads = [threading.Thread(target=many) for _ in range(5)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    equal((len(rows(m)), cell(m, "openai|gpt-5")["turns"]), (200, 200))
    size = (m.state / "usage.json").stat().st_size
    for index in range(300):
        ledger.record("openai", "gpt-5", 1, 1, execution=TEAM, event_id=str(index))
    assert (m.state / "usage.json").stat().st_size - size < 20, "Team calls must not grow the totals"
    started = time.perf_counter()
    for index in range(50):
        ledger.record("openai", "gpt-5", 1, 1, execution=TEAM, event_id=f"b{index}")
    print(f"  one turn {(time.perf_counter() - started) * 20:.1f} ms")


def test_s5_s15_broken_disk(m):
    ledger = m.service().ledger
    ledger.record("openai", "gpt-5", 5, 5)
    before, real = (m.state / "usage.json").read_bytes(), usage_ledger.os.replace

    def broken(*_):
        raise OSError(28, "disk full")
    usage_ledger.os.replace = broken
    try:
        ledger.record("openai", "gpt-5", 1, 1, execution=TEAM)
        ledger.record("openai", "gpt-5", 1, 1)
    finally:
        usage_ledger.os.replace = real
    equal((m.state / "usage.json").read_bytes(), before)
    equal([path.name for path in m.state.iterdir() if path.suffix == ".tmp"], [])
    ledger.note_error({"experiment_id": "E", "trial_id": "R", "execution_id": "x"})
    ledger.note_error({"experiment_id": "E", "operation_id": "O"})
    ledger.note_error(None)
    ledger.note_error("nonsense")
    equal([ledger.errors(team_id="T"), ledger.errors(team_id="T", task_id="K", execution_id="t1"),
           ledger.errors(team_id="T", task_id="other"), ledger.errors(experiment_id="E"),
           ledger.errors(experiment_id="E", trial_id="R", execution_id="x"), ledger.errors(experiment_id="E", operation_id="O")],
          [1, 1, 0, 2, 1, 1])
    ledger.record("openai", "gpt-5", 1, 1)
    equal(cell(m, "openai|gpt-5")["turns"], 4)  # what memory still had reached the disk


def test_s6_s7_observations(m):
    ledger = m.service().ledger
    ledger.record("openai", "gpt-5", 100, 0, execution=OTHER, event_id="e", source_id="src")
    m.at("2026-06-11T09:00")
    ledger.record("openai", "gpt-5", 100, 0, execution=OTHER, event_id="e", source_id="src")
    equal(cell(m, "openai|gpt-5")["in"], 100)
    ledger.record("openai", "gpt-5", 130, 0, execution=OTHER, event_id="e", source_id="src")
    found = totals(m)
    equal((found["total"]["openai|gpt-5"]["in"], found["total"]["openai|gpt-5"]["turns"]), (130, 1))
    equal(found["days"], {"2026-06-10": {"openai|gpt-5": found["total"]["openai|gpt-5"]}})
    key = hashlib.sha256(json.dumps(["openai", "src", "u1", 1, "e"]).encode()).hexdigest()
    equal(list(found["event_snapshots"]), [f"execution:{key}"])
    ledger.record("openai", "gpt-5", 130, 0, execution={**OTHER, "turn_id": "u2"}, event_id="e", source_id="src")
    equal(cell(m, "openai|gpt-5")["turns"], 2)


def test_s8_how_long_marks_live(m):
    ledger = m.service().ledger
    for who in (TEAM, OTHER, TRIAL):
        ledger.record("openai", "gpt-5", 10, 0, execution=who, event_id="e")
        ledger.record("openai", "gpt-5", 10, 0, execution=who, event_id="e")
    equal((cell(m, "openai|gpt-5")["turns"], len(totals(m)["event_snapshots"])), (3, 2))
    again = m.service().ledger
    for who in (OTHER, TRIAL):
        again.record("openai", "gpt-5", 10, 0, execution=who, event_id="e")
    equal(cell(m, "openai|gpt-5")["turns"], 3)
    m.at("2026-07-10T09:00")
    again.record("openai", "gpt-5", 1, 0)
    equal(len(totals(m)["event_snapshots"]), 2)
    m.at("2026-07-11T09:00")
    again.record("openai", "gpt-5", 1, 0)
    equal(len(totals(m)["event_snapshots"]), 1)
    equal(usage_ledger.RECENT_KEPT, 20_000)
    real, usage_ledger.RECENT_KEPT = usage_ledger.RECENT_KEPT, 3
    try:
        for index in range(9):
            again.record("openai", "gpt-5", 1, 0, execution=TEAM, event_id=str(index))
        equal(len(again._recent), 3)
    finally:
        usage_ledger.RECENT_KEPT = real


def test_s9_unknown_is_written_as_unknown(m):
    ledger = m.service().ledger
    ledger.record("openai", "gpt-5", 100, None, execution=TEAM)
    ledger.record("cli", "claude-opus-5", 5, 5, execution=TEAM, event_kind="cli_detail")
    ledger.record("cli", "claude-opus-5", execution=TEAM, event_kind="execution", status="done", usage_complete=False)
    found = rows(m)
    equal([(row["in"], row["out"], row["tokens_known"]) for row in found], [(100, None, False), (5, 5, True), (None, None, False)])
    equal((found[2]["status"], found[2]["usage_complete"], found[0]["usage_complete"], found[0]["schema"]), ("done", False, None, 1))
    assert not (m.state / "usage.json").exists() or not totals(m)["total"]


def test_s10_money_block(m):
    ledger = m.service().ledger
    version = f"usage_pricing.json:{int(m.prices.stat().st_mtime)}"
    for given, more, wanted in (
            (("openai", "gpt-5", 1, 1, 0.5), {}, (0.5, "provider_reported", "api", None)),
            (("openai", "gpt-5", 1, 1, 0), {}, (0, "provider_reported", "api", None)),
            (("deepseek", "deepseek", 10 ** 6, 0), {}, (0.14, "estimated", "api", version)),
            (("openai", "nobody", 1, 1), {}, (None, "unknown", "api", None)),
            (("cli", "claude-opus-5", 1, 1, 2), {}, (2, "subscription_equivalent", "subscription", None)),
            (("cli", "nobody", 1, 1), {}, (None, "subscription", "subscription", None)),
            (("cli", "claude-opus-5", 1_200_000, 0), {"cache_read": 10 ** 6, "cache_create": 100_000},
             (0.5 + 0.625 + 0.5, "subscription_equivalent", "subscription", version)),
            (("cli", "claude-opus-5", 1, 1, 2), {"billing_mode": "api"}, (2, "provider_reported", "api", None)),
            (("ollama-local", "llama", 1, 1), {}, (0, "local", "local", None))):
        ledger.record(*given, execution=TEAM, **more)
        money = rows(m)[-1]["money"]
        equal((money["amount"], money["provenance"], money["billing_mode"], money["price_version"]), wanted, str(given))
        equal(money["currency"], "USD")


def test_s11_experiment_by_claude_code(m):
    books = []
    ledger = m.service(quota_replace=lambda *given: books.append(given)).ledger

    def tell(when, kind, new, out, model="claude-opus-5", **more):
        m.at(when)
        ledger.record("cli", model, new, out, execution=TRIAL, event_kind=kind, **more)
        cells = totals(m)["total"]
        return {key: (row["in"], row["out"], row["turns"], row["cost"]) for key, row in cells.items()}
    main = "cli|claude-opus-5"
    equal(tell("2026-06-10T09:00", "cli_detail", 100, 15, "claude-haiku", request_id="r1", cost=0.5),
          {"cli|claude-haiku": (100, 15, 1, 0.5)})
    equal(tell("2026-06-10T10:00", "cli_fallback", 300, 30, cost=2, event_id="sum"), {main: (300, 30, 1, 2)})
    equal([tokens for _, tokens in books[-1][3]], [115, 215])
    equal(tell("2026-06-11T10:00", "cli_detail", 200, 15, request_id="r2"), {main: (300, 30, 2, 2)})
    equal(books[-1][3], [(m.ts("2026-06-10T09:00"), 115), (m.ts("2026-06-11T10:00"), 215)])
    equal(list(totals(m)["days"]), ["2026-06-10"])
    ledger = m.service(quota_replace=lambda *given: books.append(given)).ledger  # after a restart
    equal(tell("2026-06-12T10:00", "cli_fallback", 250, 25, cost=1, event_id="sum"), {main: (250, 25, 1, 1)})
    equal((books[-1][:2], books[-1][3]), (("cli", "claude-opus-5"), [(m.ts("2026-06-10T09:00"), 275)]))
    equal(len({book[2] for book in books}), 1)
    equal(len(totals(m)["event_snapshots"]), 1)
    equal(tell("2026-06-12T11:00", "cli_fallback", 400, None, cost=1, event_id="sum")[main][:2], (400, 30))
    equal(sum(tokens for _, tokens in books[-1][3]), 430)


def test_s12_days_kept_and_broken_files(m):
    s = m.service()
    for index in range(32):
        m.now = m.ts("2026-01-01T09:00") + index * 2 * 86400
        s.ledger.record("openai", "a|b", 1, 1)
    found = totals(m)
    equal((len(found["days"]), min(found["days"]), found["total"]["openai|a|b"]["turns"]), (30, "2026-01-05", 32))
    equal(s.ledger.snapshot()["today"]["items"][0]["model"], "a|b")
    (m.state / "usage.json").write_text('{"days": [1], "total": {"x|y": 3', encoding="utf-8")
    equal(s.ledger.snapshot()["all_time"]["total"]["turns"], 0)
    s.ledger.record("openai", "gpt-5", 1, 1)
    equal(cell(m, "openai|gpt-5")["turns"], 1)


def test_s13_notes_of_earlier_versions(m):
    row = {"provider": "cli", "source_id": "cli", "event_id": "sum", "execution": TRIAL}
    seen = hashlib.sha256(json.dumps(["openai", "openai", "u1", 1, "e"]).encode()).hexdigest()
    attempt = hashlib.sha256(json.dumps(["cli", "claude-opus-5", "E", "x1", 1], separators=(",", ":")).encode()).hexdigest()
    old = {"days": {"2026-06-09": {"openai|gpt-5": {"in": 100, "out": 0, "turns": 1, "cost": 0},
                                   "cli|claude-opus-5": {"in": 300, "out": 30, "turns": 1, "cost": 2}}},
           "total": {"openai|gpt-5": {"in": 100, "out": 0, "turns": 1, "cost": 0},
                     "cli|claude-opus-5": {"in": 300, "out": 30, "turns": 1, "cost": 2}},
           "event_snapshots": {f"{index:064x}": {"in": 1} for index in range(500)} | {
               f"execution:{seen}": {"day": "2026-06-09", "in": 100, "out": 0, "cost": 0},
               f"improvement:{attempt}": {"day": "2026-06-09", "in": 300, "out": 30, "cost": 2, "turns": 1,
                                          "observations": {"summary": {**row, "in": 300, "out": 30, "money": {
                                              "amount": 2, "provenance": "subscription_equivalent"}}}}}}
    (m.state / "usage.json").write_text(json.dumps(old), encoding="utf-8")
    ledger = m.service().ledger
    equal(ledger.purge_stale(), 500)
    equal((ledger.purge_stale(), len(totals(m)["event_snapshots"]), totals(m)["total"]), (0, 2, old["total"]))
    ledger.record("openai", "gpt-5", 130, 0, execution=OTHER, event_id="e")
    ledger.record("cli", "claude-opus-5", 300, 30, cost=2, execution=TRIAL, event_kind="cli_fallback", event_id="sum")
    equal((totals(m)["days"]["2026-06-09"]["openai|gpt-5"]["in"], cell(m, "openai|gpt-5")["turns"]), (130, 1))
    equal(cell(m, "cli|claude-opus-5"), {"in": 300, "out": 30, "turns": 1, "cost": 2})
    (m.state / "usage.json").write_text(json.dumps(old), encoding="utf-8")
    m.service().ledger.record("openai", "gpt-5", 1, 1)
    equal(len(totals(m)["event_snapshots"]), 2, "the first turn cleans up too")


def test_s14_whole_lines(m):
    (m.state / "usage-events.jsonl").write_bytes(b'{"cut": ')
    m.service().ledger.record("openai", "gpt-5 ế", 1, 1)
    lines = (m.state / "usage-events.jsonl").read_bytes().split(b"\n")
    equal((lines[0], json.loads(lines[1])["model"], lines[2]), (b'{"cut": ', "gpt-5 ế", b""))


def turn(new=None, out=None, kind="request", who=TEAM, money=("provider_reported", 1), **more):
    return {"provider": "cli", "in": new, "out": out, "event_kind": kind, "execution": who,
            "money": {"currency": "USD", "provenance": money[0], "amount": money[1]} if money else None, **more}


EQUIVALENT = ("subscription_equivalent", 2)


def test_s17_example(m):
    whole = turn(300, 30, "cli_fallback", money=EQUIVALENT, event_id="sum")
    found = summarize_turns([whole])
    equal((found["requests"], found["tokens_in"], found["coverage"]["status"], found["attempts"]), (None, 300, "partial", 1))
    parts = [turn(100, 15, "cli_detail", request_id="a"), turn(200, 15, "cli_detail", request_id="b")]
    found = summarize_turns([whole, *parts])
    equal((found["requests"], found["tokens_in"], found["tokens_out"], found["coverage"]["unresolved_events"]), (2, 300, 30, 0))
    equal((found["money"]["subscription_equivalent_usd"], found["money"]["reported_usd"], found["cost_behavior"]), (2, None, "observe_only"))
    found = summarize_turns([whole, parts[0]])
    equal((found["requests"], found["tokens_in"], found["coverage"]["unresolved_events"], found["coverage"]["status"]),
          (None, 300, 1, "partial"))
    found = summarize_turns([turn(300, None, "cli_fallback", event_id="sum"), *parts])
    equal((found["tokens_in"], found["tokens_out"], found["coverage"]["tokens_complete"]), (300, 30, False))


RAW = {"session_id": "s", "request_id": "a", "input": 10, "output": 5, "cache_read": 80, "cache_create": 10}
OPENED = {**TEAM, "cli_session_id": "s", "cli_session_new": True}


def test_s16_same_request_once(m):
    found = summarize_turns([turn(1, 1, who=OPENED, request_id="a"), turn(2, 2, who=OPENED, request_id="a"),
                             turn(2, 2, who=OPENED), turn(2, 2, who=OPENED)], iter([RAW]))
    equal((found["requests"], found["tokens_in"], found["tokens_out"], found["money"]["reported_usd"]), (3, 104, 9, 2))
    equal(found["money"]["unknown_requests"], 1, "2: a raw request takes the money away too")
    equal(summarize_turns([turn(1, 1), turn(1, 1, who={**TEAM, "attempt": 2}), turn(1, 1, who=None)])["attempts"], 3)


def test_s18_sessions_that_cannot_be_shared_out(m):
    second = {**OPENED, "turn_id": "t2", "cli_session_new": False}
    shared = [turn(1, 1, who=OPENED), turn(1, 1, who=second)]
    for given, raw in ((shared, [RAW, {**RAW, "request_id": "b"}]), (shared, []),
                       ([turn(1, 1, who=OPENED)], [RAW, {"session_id": "s", "mixed": True}])):
        found = summarize_turns(given, raw)
        equal((found["requests"], found["tokens_in"], found["coverage"]["unresolved_events"]), (None, len(given), len(given)))
    found = summarize_turns([turn(1, 1, who=second)], [RAW])  # not opened here: not joined, but nobody shares it
    equal((found["requests"], found["tokens_in"], found["coverage"]["unresolved_events"]), (1, 1, 0))
    found = summarize_turns([turn(1, 1, "cli_fallback"), turn(1, 1, who=OPENED), turn(1, 1, who=second)])
    equal(found["coverage"]["unresolved_events"], 1, "6: the total's row says which session an attempt used")


def test_s19_unknown_is_not_zero(m):
    equal(summarize_turns([turn()])["tokens_in"], None)
    equal(summarize_turns([turn(), turn(0, 0)])["tokens_in"], 0)
    found = summarize_turns([turn(1, 1, money=("provider_reported", 1)), turn(1, 1, money=("estimated", 2)),
                             turn(1, 1, money=("unknown", None)), 
                             {**turn(1, 1), "money": {"provenance": "local", "amount": 0, "billing_mode": "local"}},
                             {**turn(1, 1), "money": {"provenance": "subscription", "amount": None, "billing_mode": "subscription"}}])
    equal(found["money"], {"currency": "USD", "reported_usd": 1, "estimated_usd": 2, "subscription_equivalent_usd": None,
                           "unknown_requests": 2, "subscription_requests": 1, "local_requests": 1})
    equal((found["coverage"]["tokens_complete"], found["coverage"]["money_complete"]), (True, False))


def test_s20_when_it_is_complete(m):
    good = turn(1, 1, event_id="e", status="ok")
    found = summarize_turns([good])
    equal(found["coverage"], {"status": "observed", "observed_requests": 1, "unobserved_attempts": 0, "unresolved_events": 0,
                              "missing_requests": 0, "telemetry_errors": 0, "tokens_complete": True, "money_complete": True,
                              "requests_complete": True, "scope": "instrumented_executions",
                              "cli_detail": "linked_and_reconciled_only"})
    equal((found["statuses"], summarize_turns([])["coverage"]["status"], summarize_turns([])["tokens_in"]), ({}, "unknown", None))
    done = turn(kind="execution", money=None, status="failed", event_id="x")
    for change, name, wanted in (({"expected_requests": 3}, "missing_requests", 2), ({"telemetry_errors": 2}, "telemetry_errors", 2),
                                 ({"usage_complete": False}, "unobserved_attempts", 1)):
        found = summarize_turns([good, {**done, **change}], (), 1 if name == "telemetry_errors" else 0)
        cover = found["coverage"]
        equal((cover["status"], cover[name], found["requests"], cover["requests_complete"], cover["tokens_complete"],
               cover["money_complete"]), ("partial", wanted, None, False, False, False), name)
    cover = summarize_turns([{**good, "expected_requests": 3, "usage_complete": False}])["coverage"]
    equal(cover["status"], "observed", "7, 8: only an execution row can say so")
    equal(summarize_turns([good], (), 4)["coverage"]["telemetry_errors"], 4)
    equal(summarize_turns([good, done])["statuses"], {"failed": 1})
    equal(summarize_turns([good, done])["coverage"]["status"], "observed")


def cover_of(*rows, raw=(), errors=0):
    found = summarize_turns(rows, raw, errors)
    return found, found["coverage"]


def test_a1_provider_is_part_of_a_request(m):
    found, _ = cover_of(turn(1, 1, request_id="a", provider="deepseek"), turn(2, 2, request_id="a", provider="openrouter"))
    equal((found["requests"], found["tokens_in"]), (2, 3))
    for speaker in ({"event_kind": "cli_fallback"}, {"event_kind": "cli_detail"}):  # the last total, else the last request
        given = [turn(1, 1, who=OPENED, request_id="a", provider="claude"),
                 {**turn(100, 5, who=OPENED, provider="claude", event_id="z"), **speaker},
                 turn(kind="execution", who=OPENED, money=None, provider="other", event_id="x")]
        if speaker["event_kind"] == "cli_detail":
            given.pop(0)
            given[0]["request_id"] = "a"
        found, cover = cover_of(*given, raw=[RAW])
        equal((found["requests"], found["tokens_in"], cover["unresolved_events"]), (1, 100, 0))
    found, _ = cover_of(turn(kind="execution", who=OPENED, money=None, event_id="x"), raw=[RAW])  # else the last row
    equal((found["requests"], found["tokens_in"]), (1, 100))


def test_a3_last_total_and_every_request(m):
    first, last = (turn(new, 10, "cli_fallback", money=("subscription_equivalent", usd), event_id=name)
                   for new, usd, name in ((50, 1, "one"), (100, 2, "two")))
    alone = turn(60, 5, request_id="p")
    found, cover = cover_of(first, last, alone, turn(40, 5, "cli_detail", request_id="q"))
    equal((found["tokens_in"], found["tokens_out"], found["requests"], cover["observed_requests"], cover["status"]),
          (100, 10, 2, 2, "observed"))
    equal((found["money"]["subscription_equivalent_usd"], found["money"]["reported_usd"]), (2, None))
    found, cover = cover_of(last, alone)
    equal((found["tokens_in"], found["tokens_out"], found["requests"], cover["unresolved_events"], cover["observed_requests"],
           cover["unobserved_attempts"], cover["money_complete"]), (100, 10, None, 1, 0, 0, True))
    equal(found["money"]["reported_usd"], None)
    half = {**last, "in": 30, "out": None}  # the side it does know is too small as well
    found, cover = cover_of(half, alone)
    equal((found["tokens_in"], found["tokens_out"], cover["unobserved_attempts"], cover["unresolved_events"]), (60, 5, 1, 1))
    found, _ = cover_of(half)
    equal((found["tokens_in"], found["tokens_out"]), (30, None))


def test_a4_a5_without_a_total(m):
    found, cover = cover_of(turn(5, None, event_id="a"), turn(1, 1, event_id="b"))
    equal((found["tokens_in"], found["tokens_out"], found["requests"]), (6, 1, 2))
    equal((cover["unobserved_attempts"], cover["tokens_complete"], cover["requests_complete"], cover["money_complete"],
           cover["status"]), (0, False, True, True, "partial"))
    found, cover = cover_of(turn(kind="execution", money=None, event_id="x", usage_complete=False))
    equal((found["requests"], found["tokens_in"], cover["unobserved_attempts"]), (None, None, 1), "8: not counted twice")


def test_a7_missing_requests_with_a_total(m):
    done = turn(kind="execution", money=None, event_id="x", expected_requests=2)
    whole, part = turn(5, 5, "cli_fallback", event_id="sum"), turn(5, 5, "cli_detail", event_id="d", request_id="a")
    found, cover = cover_of(whole, part, {**part, "event_id": "d2"}, done)
    equal((cover["missing_requests"], cover["observed_requests"], found["requests"]), (1, 1, None))
    equal(cover_of(whole, done)[1]["missing_requests"], 2)


def test_a13_money_row_by_row(m):
    def paid(**money):
        return {**turn(1, 1), "money": money}
    found, _ = cover_of(paid(currency="USD", amount=2, provenance="subscription_equivalent", billing_mode="subscription"),
                        paid(currency="USD", amount=1, provenance="estimated", billing_mode="local"),
                        paid(currency="VND", amount=9, provenance="provider_reported", billing_mode="api"),
                        paid(currency="USD", amount=None, provenance="local", billing_mode="api"))
    equal(found["money"], {"currency": "USD", "reported_usd": None, "estimated_usd": 1, "subscription_equivalent_usd": 2,
                           "unknown_requests": 1, "subscription_requests": 1, "local_requests": 1})


def test_a14_a15_statuses_and_failed_writes(m):
    given = [turn(1, 1, "cli_fallback", event_id="s", status="ok", telemetry_errors=2),
             turn(kind="execution", money=None, event_id="x", status="ok", telemetry_errors=3),
             turn(kind="execution", money=None, event_id="y", who={**TEAM, "attempt": 2}, telemetry_errors=1)]
    found, cover = cover_of(*given, errors=1)
    equal((found["statuses"], cover["telemetry_errors"]), ({"ok": 2, "unknown": 1}, 4))
    equal(cover_of(*given, errors=9)[1]["telemetry_errors"], 9)


def test_s21_many_attempts(m):
    given = [turn(1, 1, who={**OPENED, "turn_id": f"t{i // 5}", "cli_session_id": f"s{i // 5}"}, event_id=f"e{i}",
                  request_id=f"r{i}") for i in range(15000)]
    started = time.perf_counter()
    found = summarize_turns(given, ({**RAW, "session_id": f"s{i // 2}", "request_id": f"q{i}"} for i in range(6000)))
    spent = time.perf_counter() - started
    print(f"  3,000 attempts, 21,000 rows: {spent * 1000:.0f} ms")
    equal((found["attempts"], found["requests"]), (3000, 21000))
    assert spent < 1


def test_s22_s23_s24_quick_reading(m):
    s = m.service()
    m.at("2026-06-08T09:00")
    s.ledger.record("deepseek", "deepseek", 10 ** 6, 0)
    m.at("2026-06-10T09:00")
    s.ledger.record("openai", "gpt-5", 5, 5, cost=0.25)
    s.ledger.record("cli", "claude-opus-5", 50, 50, cost=3)
    s.ledger.record("ollama", "llama", 1, 1)
    found = s.ledger.snapshot()
    equal((found["day"], [item["provider"] for item in found["today"]["items"]]), ("2026-06-10", ["cli", "openai", "ollama"]))
    equal(found["today"]["items"][1], {"provider": "openai", "model": "gpt-5", "in": 5, "out": 5, "turns": 1, "cost": 0.25})
    equal(found["all_time"]["total"], {"in": 1000056, "out": 56, "turns": 4, "cost": 3.39})
    days = s.ledger.last_days(3)
    equal(days[:2], [{"day": "2026-06-08", "in": 10 ** 6, "out": 0, "cost": 0.14, "turns": 1},
                     {"day": "2026-06-09", "in": 0, "out": 0, "cost": 0, "turns": 0}])
    equal((len(s.ledger.last_days()), days[2]["turns"]), (14, 3))
    equal(s.ledger.cash_of_day(), {"cost": 0.25, "turns": 1, "plan_turns": 2})
    equal(s.ledger.cash_of_day("2026-06-10", claude_on_key=True), {"cost": 3.25, "turns": 2, "plan_turns": 1})
    equal(s.ledger.cash_of_day("2026-06-09"), {"cost": 0, "turns": 0, "plan_turns": 0})


if __name__ == "__main__":
    run(globals())
