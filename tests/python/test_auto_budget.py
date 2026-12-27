"""Run: python tests/python/test_auto_budget.py. Test names carry the B code or section (S) of mo-ta.md."""
from _paths import SERVER
import os, sqlite3, subprocess, sys, time, traceback
from datetime import datetime

import auto_budget as ab

os.environ["PYTHONPATH"] = str(SERVER)  # the child process of the 23 and 25 hour test

NOW = datetime(2027, 1, 31, 12).timestamp()  # local noon: a day either side is safe
DAY = 86400
EN, VI = (lambda vi, en: en), (lambda vi, en: vi)
# The two tables other units own, built from mo-ta.md B1 and B2.
LEDGER = ("CREATE TABLE agent_calls (id INTEGER PRIMARY KEY, agent_key TEXT, purpose TEXT, "
          "context_ref TEXT, reason_ref TEXT, status TEXT, created_at INTEGER, settled_at INTEGER)",
          "CREATE TABLE agent_wake_reasons (id INTEGER PRIMARY KEY, agent_key TEXT, code TEXT)")


def fresh(ledger=True, cap=6):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    for statement in LEDGER if ledger else ():
        conn.execute(statement)
    store = ab.Store(lambda: conn, lambda: conn)  # a connection is its own `with` block
    if cap != 6:
        ab.set_cap("k", cap, EN, store=store)
    return store, conn


def turn(conn, purpose, status="done", ref="", ctx="", at=NOW, key="k", n=1):
    for _ in range(n):
        conn.execute("INSERT INTO agent_calls (agent_key, purpose, context_ref, reason_ref, status, "
                     "created_at, settled_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (key, purpose, ctx, ref, status, at, at))


def ask(store, kind, ref="", need=1, now=NOW):
    return ab.can_run("k", kind, ref, need, store=store, now=now)


def used(store, now=NOW):
    return ab.usage("k", store, now)["used"]


def marks(conn):
    return [(r["reason_ref"], r["day"]) for r in conn.execute("SELECT * FROM agent_budget_waits ORDER BY day, reason_ref")]


def refused(value, by="owner", pick=EN, store=None):
    try:
        ab.set_cap("k", value, pick, by, store=store or fresh()[0])
    except ab.BudgetError as exc:
        return exc.status, exc.error


def test_B1_statuses_and_day_window():
    store, conn = fresh()
    for status in ("reserved", "running", "done", "failed", None, "refunded"):
        turn(conn, "scan", status)
    turn(conn, "chat")  # owner message: never part of this budget
    turn(conn, "scan", key="other")
    assert used(store) == 5
    start = ab.day_start(NOW)
    for at in (start - 1, start, start + DAY - 1, start + DAY):
        turn(conn, "review", at=at)
    assert used(store) == 7  # only the two rows inside today


def test_B2_dm_judge_rows_are_labelled():
    store, conn = fresh()
    conn.executemany("INSERT INTO agent_wake_reasons VALUES (?, ?, ?)",
                     [(1, "k", "related_review"), (2, "k", "wait_unblocked"), (3, "other", "related_review")])
    for ref in ("wr:1", "wr:2", "wr:3", "wr:1x", ""):
        turn(conn, "judge_batch", ref=ref, ctx="dm:k")
    turn(conn, "judge_batch", ref="wr:1", ctx="team:9")  # counted by the team limit instead
    turn(conn, "scan")
    budget = ab.usage("k", store, NOW)
    assert budget["by_purpose"] == {"related_review": 1, "proactive_judge": 4, "scan": 1}
    assert budget["reserved_used"] == 1 and budget["used"] == 6
    conn.execute("DROP TABLE agent_wake_reasons")  # sibling table missing: plain judge turns
    assert ab.usage("k", store, NOW)["by_purpose"] == {"proactive_judge": 5, "scan": 1}


def test_B3_card_numbers_and_S6_budget_keys():
    store, conn = fresh()
    turn(conn, "reaction_review", n=2)
    turn(conn, "scan", n=5)
    budget = ab.usage("k", store, NOW)
    assert budget == {"agent_key": "k", "cap": 6, "used": 7, "reserved_used": 2, "left": 0, "reserved": 2,
                      "by_purpose": {"reaction_review": 2, "scan": 5}, "day_start": ab.day_start(NOW)}
    ab.set_cap("k", 8, EN, store=store)
    assert ab.usage("k", store, NOW)["left"] == 1
    ab.set_cap("k", "unlimited", EN, store=store)
    budget = ab.usage("k", store, NOW)
    assert budget["cap"] is None and budget["left"] is None and budget["used"] == 7


def test_B4_day_start_is_local_midnight():
    start = ab.day_start(NOW)
    assert start == datetime(2027, 1, 31).timestamp() and isinstance(start, int)
    assert ab.day_start(start) == start and ab.day_start(start - 1) == start - DAY
    assert ab.day_start(start + DAY - 1) == start and ab.day_start(start + 25 * 3600) == datetime(2027, 2, 1).timestamp()
    assert ab.day_name(NOW) == "2027-01-31" and ab.day_name(start - 1) == "2027-01-30"
    assert ab.day_start() == ab.day_start(time.time())


def test_B4_days_of_23_and_25_hours():
    # A child process, because Windows cannot change its time zone in place.
    code = ("from datetime import datetime; import auto_budget as ab\n"
            "for d in ((2027, 3, 14), (2027, 11, 7)):\n"
            "    m = int(datetime(*d).timestamp())\n"
            "    print(ab.day_start(m + 25 * 3600) - m, ab.day_start(m + 3600) - m)")
    out = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, TZ="EST5EDT,M3.2.0,M11.1.0"),
                         capture_output=True, text=True, check=True).stdout.split()
    if out[0] == out[2]:
        return "SKIP: this platform ignores TZ, season change not exercised"
    assert out == [str(23 * 3600), "0", str(25 * 3600), "0"], out


def test_B5_B6_cap_6_scans_first_then_two_reactions():
    store, conn = fresh()
    turn(conn, "scan", n=3)
    assert ask(store, "scan") == (True, "") and ask(store, "made_up_kind")[0]  # the fourth fits
    turn(conn, "scan")
    assert ask(store, "scan") == (False, "agent_daily_calls") == (False, ab.DENY_CAP)
    assert not ask(store, "wait_unblocked")[0] and not ask(store, "made_up_kind")[0]  # S6: ordinary
    assert ask(store, "reaction_review")[0] and ask(store, "related_review", need=2)[0]
    turn(conn, "reaction_review")
    assert ask(store, "reaction_review", need=2) == (False, "agent_daily_calls")  # B7: 5 used
    assert ask(store, "reaction_review", need=1) == (True, "") == ask(store, "reaction_review", need=0)
    turn(conn, "reaction_review")
    assert used(store) == 6 and ask(store, "reaction_review") == (False, "agent_daily_calls")


def test_B6_cap_6_reactions_first_frees_the_reserve():
    store, conn = fresh()
    turn(conn, "reaction_review")
    turn(conn, "scan", n=4)
    assert not ask(store, "scan")[0]  # 5 used, one reserved turn is still kept
    conn.executescript("DELETE FROM agent_calls WHERE id = 5; INSERT INTO agent_wake_reasons VALUES (1, 'k', 'related_review')")
    turn(conn, "judge_batch", ref="wr:1", ctx="dm:k")  # the second reserved kind
    assert ask(store, "scan")[0] and ask(store, "review")[0]  # 5 used, the sixth is open
    turn(conn, "scan")
    assert not ask(store, "scan")[0] and used(store) == 6


def test_B6_cap_1_and_S2_cap_0():
    store, _ = fresh(cap=1)
    assert not ask(store, "scan")[0] and not ask(store, "proactive")[0]
    assert ask(store, "reaction_review") == (True, "")
    ab.set_cap("k", 3, EN, store=store)  # 3 minus the reserve of 2 leaves one
    assert ask(store, "scan")[0] and not ask(store, "scan", need=2)[0]
    ab.set_cap("k", 0, EN, store=store)
    assert [ask(store, kind) for kind in ab.PRIORITY + ab.SELF_STARTED] == [(False, "agent_daily_calls")] * 7


def test_B8_refusal_leaves_one_wait_mark_a_day():
    store, conn = fresh(cap=0)
    assert not ask(store, "reaction_review", "wr:5")[0] and not ask(store, "reaction_review", "wr:5")[0]
    assert not ask(store, "scan")[0]  # no story given: nothing to mark
    assert marks(conn) == [("wr:5", "2027-01-31")]
    assert tuple(conn.execute("SELECT agent_key, at FROM agent_budget_waits").fetchone()) == ("k", int(NOW))
    assert not ask(store, "reaction_review", "wr:5", now=NOW + DAY)[0]  # waits a second day
    assert marks(conn) == [("wr:5", "2027-01-31"), ("wr:5", "2027-02-01")]


def test_B8_B9_backlog_once_on_later_days_even_unlimited():
    store, conn = fresh(cap=0)
    ask(store, "reaction_review", "wr:5")
    ab.set_cap("k", 6, EN, store=store)
    for later in (NOW + DAY, NOW + 3 * DAY):  # still one a day, also after a gap
        assert ask(store, "reaction_review", "wr:5", now=later) == (True, "")
        turn(conn, "reaction_review", "refunded", ref="wr:5", at=later)
        assert ask(store, "reaction_review", "wr:5", now=later)[0]  # a refunded turn is no turn
        turn(conn, "reaction_review", "failed", ref="wr:5", at=later)
        assert ask(store, "reaction_review", "wr:5", now=later) == (False, "backlog_once")
        assert ask(store, "reaction_review", "wr:6", now=later) == (True, "")
    ab.set_cap("k", None, EN, store=store)  # B9: unlimited lets everything through but the backlog
    turn(conn, "scan", n=300, at=later)
    assert all(ask(store, kind, need=50, now=later) == (True, "") for kind in ab.PRIORITY + ab.SELF_STARTED + ("anything",))
    assert ask(store, "reaction_review", "wr:5", now=later) == (False, "backlog_once")


def test_B8_marks_expire_and_are_pruned():
    store, conn = fresh(cap=0)
    ask(store, "scan", "wr:5")
    ab.set_cap("k", 6, EN, store=store)
    last, gone = NOW + ab.WAIT_KEEP_DAYS * DAY, NOW + (ab.WAIT_KEEP_DAYS + 1) * DAY
    for at in (last, gone):
        turn(conn, "scan", ref="wr:5", at=at)
        turn(conn, "scan", n=4, at=at)
    assert ask(store, "scan", "wr:5", now=last) == (False, "backlog_once")
    assert not ask(store, "scan", "wr:8", now=last)[0] and len(marks(conn)) == 2  # old mark kept
    assert ask(store, "scan", "wr:5", now=gone)[1] == "agent_daily_calls"  # too old to throttle
    assert marks(conn) == [("wr:8", ab.day_name(last)), ("wr:5", ab.day_name(gone))]  # and pruned


def test_B10_missing_pieces_answer_yes():
    store, conn = fresh(cap=0)
    for provider in (None, lambda: None):  # not wired, or wired to nothing
        ab.set_default_store(provider)
        assert ab.can_run("k", "scan") == (True, "") and ab.list_runs("k", 5) == []
    ab.set_default_store(lambda: store)
    got = ab.can_run("", "scan"), ab.can_run("k", "scan"), ab.read_cap("k"), ab.usage("k")["cap"]
    ab.set_default_store(None)
    assert got == ((True, ""), (False, "agent_daily_calls"), 0, 0)  # default store, machine clock


def ordered(*stories):
    return [r["id"] for r in ab.order_reasons([{"code": code, "id": n} for code, n in stories])]


def test_B11_five_tiers_and_the_example():
    assert ordered(("scan", 7), ("review", 4), ("proactive_judge", 6), ("reaction_review", 9), ("proactive", 5)) == [9, 4, 5, 6, 7]
    assert ordered(("odd", 1), ("scan", 2), ("wait_unblocked", 8), ("wait_unblocked", 3), ("related_review", 5),
                   ("related_review", 4), ("reaction_review", 7), ("reaction_review", 6)) == [6, 7, 4, 5, 3, 8, 2, 1]
    assert ab.order_reasons([]) == [] and ab.order_reasons(None) == []


def test_B11_self_started_kinds_go_oldest_first():
    assert ordered(("scan", 9), ("scan", 5), ("proactive", 8), ("proactive_judge", 7), ("proactive", 6), ("review", 4)) == [4, 5, 6, 7, 8, 9]
    assert ordered(("review", 7), ("review", 5), ("scan", 4), ("review", 6)) == [4, 5, 6, 7]


def test_B11_newest_reaction_first_and_unknown_codes_last():
    assert ordered(("odd", 2), ("review", 3), ("scan", 4), ("weird", 1), ("proactive", 5), ("proactive_judge", 6),
                   ("reaction_review", 99)) == [99, 3, 4, 5, 6, 1, 2]


def test_B12_runs_for_the_tasks_tab():
    store, conn = fresh()
    turn(conn, "scan", "done", at=NOW - 9 * DAY)             # id 1: old, still listed
    turn(conn, "review", "running", at=NOW - 2 * DAY)        # id 2
    turn(conn, "scan", "reserved", at=NOW)                   # id 3
    turn(conn, "scan", "refunded", at=NOW)                   # id 4: absent
    turn(conn, "judge_batch", "failed", ctx="dm:k", at=NOW)  # id 5
    turn(conn, "proactive", "done", at=NOW)                  # id 6: same second as 5
    turn(conn, "judge_batch", "done", ctx="team:1", at=NOW)  # id 7: team, absent
    turn(conn, "scan", "running", at=NOW, key="other")       # id 8: another agent
    assert [r["id"] for r in ab.list_runs("k", 2, store)] == [3, 2, 6, 5]
    assert [r["id"] for r in ab.list_runs("k", 9, store)] == [3, 2, 6, 5, 1]
    assert [r["id"] for r in ab.list_runs("k", 0, store)] == [3, 2]
    assert " ".join(ab.list_runs("k", 1, store)[0]) == "id purpose context_ref reason_ref status created_at settled_at"
    assert ab.list_runs("", 5, store) == []


def test_B13_team_limits_row():
    row = {"key": "agent_daily_calls", "category": "owner", "value": 6, "unit": "count", "unlimited_ok": True, "reserved": 2}
    store, _ = fresh()
    assert ab.team_limit_row() == row and ab.team_limit_row(store, "k") == row
    ab.set_cap("k", 20, EN, store=store)
    assert ab.team_limit_row(store, "k") == dict(row, value=20) and ab.team_limit_row(store) == row
    ab.set_cap("k", "none", EN, store=store)
    assert ab.team_limit_row(store, "k") == dict(row, value=None)

    assert ab.team_limit_row(ab.Store(None, None), "k") == row  # unreadable store: still 6


def test_B14_values_accepted_and_refused():
    store, _ = fresh()
    for value, want in ((0, 0), (200, 200), ("10", 10), (" 200 ", 200), (7.0, 7), ("unlimited", None),
                        ("  UNLIMITED ", None), ("None", None), (None, None)):
        assert ab.set_cap("k", value, EN, store=store) == {"daily_calls": want}, value
        assert ab.read_cap("k", store) == want


    for value in ("", "   ", "abc", "1.5", 1.5, True, [], {}, -1, 201, "-1", "201", "9" * 5000):
        assert refused(value)[0] == 400 and refused(value)[1], value
    assert refused("", pick=VI) == (400, "hạn mức đang để trống")
    assert refused(201, pick=VI)[1] == "hạn mức phải trong 0 tới 200" and refused(-1)[1] == "the budget must be from 0 to 200"
    store, conn = fresh(cap=4)
    assert [refused(10, by=by, store=store)[0] for by in ("lead", "self_learning", "")] == [403] * 3
    assert refused("junk", store=store)[0] == 400 and ab.read_cap("k", store) == 4  # nothing written
    assert conn.execute("SELECT COUNT(*) FROM agent_budget").fetchone()[0] == 1


def test_B15_stored_row_and_S2_damaged_rows():
    store, conn = fresh()
    assert ab.read_cap("k", store) == 6  # no row yet
    ab.set_cap("k", 10, EN, store=store, now=NOW)
    assert tuple(conn.execute("SELECT * FROM agent_budget").fetchone()) == ("k", 10, 0, "owner", int(NOW))
    ab.set_cap("k", None, EN, store=store, now=NOW + 5)
    assert [tuple(r) for r in conn.execute("SELECT * FROM agent_budget")] == [("k", None, 1, "owner", int(NOW) + 5)]
    for calls, unlimited, want in (("junk", 0, 6), (-3, 0, 6), (2.5, 0, 6), (999, 0, 200), (None, 7, 6),
                                   (None, "yes", 6), (5, 1, 5), ("junk", 1, 6)):
        conn.execute("UPDATE agent_budget SET daily_calls = ?, unlimited = ?", (calls, unlimited))
        assert ab.read_cap("k", store) == want, (calls, unlimited)  # S2: damage is never unlimited


def test_B15_rows_written_by_1_175_and_1_176_still_read():
    store, conn = fresh()
    # Built by hand from mo-ta.md section 6 and B15; no key constraint assumed.
    conn.execute('CREATE TABLE agent_budget (agent_key, daily_calls, unlimited, "by", updated_at)')
    conn.execute("CREATE TABLE agent_budget_waits (agent_key, reason_ref, day, at)")
    conn.executemany("INSERT INTO agent_budget VALUES (?, ?, ?, 'owner', 1790000000)",
                     [("ten", 10, 0), ("zero", 0, 0), ("free", None, 1), ("blank", None, 0)])
    conn.execute("INSERT INTO agent_budget_waits VALUES ('ten', 'wr:5', '2027-01-30', 1)")
    assert [ab.read_cap(key, store) for key in ("ten", "zero", "free", "blank", "nobody")] == [10, 0, None, 6, 6]
    turn(conn, "scan", ref="wr:5", key="ten")
    assert ab.can_run("ten", "scan", "wr:5", store=store, now=NOW) == (False, "backlog_once")
    ab.set_cap("ten", 0, EN, store=store)
    for _ in range(2):  # writes into the old tables without doubling rows
        assert ab.can_run("ten", "scan", "wr:6", store=store, now=NOW)[0] is False
    count = "SELECT (SELECT COUNT(*) FROM agent_budget), (SELECT COUNT(*) FROM agent_budget_waits)"
    assert tuple(conn.execute(count).fetchone()) == (4, 2)


def test_B16_address_without_http():
    store, _ = fresh()
    target = ab.Target("k", store, "owner", VI)
    for body in ({}, None, [], "x", {"calls": 3}):
        assert ab.apply_request(body, target) == (400, {"ok": False, "error": "thiếu hạn mức"})
    assert ab.apply_request({}, target._replace(pick=EN))[1]["error"] == "missing budget"
    assert ab.apply_request({"daily_calls": ""}, target)[0] == 400 and ab.apply_request({}, target._replace(by="lead"))[0] == 403
    view = lambda t: {"budget": ab.usage(t.agent_key, t.store)}
    status, body = ab.apply_request({"daily_calls": "20"}, target, view)
    assert (status, body["ok"], body["result"]) == (200, True, {"daily_calls": 20}) and body["view"]["budget"]["cap"] == 20
    assert ab.apply_request({"daily_calls": None}, target)[1] == {"ok": True, "result": {"daily_calls": None}, "view": None}
    assert ab.apply_request({"daily_calls": 2}, target, lambda t: 1 / 0)[1]["ok"] is True


def test_B16_address_over_http():
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
    except Exception as exc:
        return f"SKIP: FastAPI test client unavailable ({exc})"
    store, _ = fresh()
    codes = {"ghost": 404, "keyless": 409, "guest": 403}

    def resolve(slug, brain, request):
        if slug in codes:
            raise ab.BudgetError(codes[slug], slug)
        return ab.Target(f"{brain}:{slug}", store, "owner", EN)
    app = FastAPI()
    app.include_router(ab.make_router(resolve, lambda t: {"budget": ab.usage(t.agent_key, t.store)}))
    client = TestClient(app)
    reply = client.post("/agents/mai/budget?brain=b1", json={"daily_calls": "unlimited"})
    assert reply.status_code == 200 and reply.json()["result"] == {"daily_calls": None} and ab.read_cap("b1:mai", store) is None
    assert reply.json()["ok"] is True and reply.json()["view"]["budget"]["agent_key"] == "b1:mai"
    bad = client.post("/agents/mai/budget?brain=b1", content=b"{not json")
    assert bad.status_code == 400 and bad.json() == {"ok": False, "error": "missing budget"}
    for slug, code in codes.items():
        assert client.post(f"/agents/{slug}/budget", json={"daily_calls": 1}).status_code == code


def test_S2_asking_changes_nothing_refunds_show_and_S3_raise_runs_today():
    store, conn = fresh()
    turn(conn, "scan", n=4)
    before = conn.total_changes
    answers = [ask(store, kind, need=n)[0] for kind, n in (("scan", 1), ("reaction_review", 2)) * 3]
    assert answers == [False, True] * 3 and conn.total_changes == before and used(store) == 4
    conn.execute("UPDATE agent_calls SET status = 'refunded' WHERE id = 4")
    assert used(store) == 3 and ask(store, "scan") == (True, "")
    turn(conn, "scan", n=3)
    assert ask(store, "wait_unblocked", "wr:5") == (False, "agent_daily_calls")
    ab.set_cap("k", 10, EN, store=store)
    assert ask(store, "wait_unblocked", "wr:5") == (True, "")  # S3, example 4: no wait for tomorrow




def test_S5_three_places_one_turn_each_the_next_day():
    store, conn = fresh()
    turn(conn, "scan", n=6, at=NOW - DAY)
    places = ("wr:1", "wr:2", "wr:3")
    for ref in places * 3:  # nine reactions over three places, all refused
        assert not ask(store, "reaction_review", ref, now=NOW - DAY)[0]
    for ref in places:
        assert ask(store, "reaction_review", ref)[0]
        turn(conn, "reaction_review", ref=ref)
    assert [ask(store, "reaction_review", ref)[1] for ref in places] == ["backlog_once"] * 3


def test_S6_own_tables_are_made_on_first_use_without_a_ledger():
    store, conn = fresh(ledger=False)
    assert ab.can_run("k", "scan", "wr:1", store=store, now=NOW) == (True, "")
    assert ab.list_runs("k", 5, store) == [] and used(store) == 0
    columns = lambda table: " ".join(r["name"] for r in conn.execute(f"PRAGMA table_info({table})"))
    assert columns("agent_budget") == "agent_key daily_calls unlimited by updated_at"
    assert columns("agent_budget_waits") == "agent_key reason_ref day at"


if __name__ == "__main__":
    failed, tests = 0, [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        try:
            print("ok  ", name, fn() or "")
        except Exception:
            failed += 1
            print("FAIL", name, traceback.format_exc())
    print(f"{len(tests)} tests, {failed} failed")
    sys.exit(1 if failed else 0)
