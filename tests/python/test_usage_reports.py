"""Answers of the index: periods, prices, reasons, advice, hours, addresses (N21 to N25, N30 to N37)."""
import json
import os
import threading
import time
from datetime import date

from usage_kit import PRICES, equal, run  # first: it sets the import path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from usage import build_usage_router
from usage_common import METERED, UnknownPeriod, is_metered, parse_ts, short_tokens, span_of


def client(service):
    app = FastAPI()
    app.include_router(build_usage_router(service))
    return TestClient(app)


def test_periods(m):
    day = date.fromisoformat
    for period, today, *wanted in (
            ("today", "2026-06-10", "2026-06-10", "2026-06-10", "2026-06-09", "2026-06-09"),
            ("yesterday", "2026-06-10", "2026-06-09", "2026-06-09", "2026-06-08", "2026-06-08"),
            ("this_week", "2026-06-10", "2026-06-08", "2026-06-10", "2026-06-01", "2026-06-03"),
            ("last_week", "2026-06-10", "2026-06-01", "2026-06-07", "2026-05-25", "2026-05-31"),
            ("this_month", "2026-03-31", "2026-03-01", "2026-03-31", "2026-02-01", "2026-02-28"),
            ("last_month", "2026-01-15", "2025-12-01", "2025-12-31", "2025-11-01", "2025-11-30"),
            ("last_3_months", "2026-06-10", "2026-03-13", "2026-06-10", "2025-12-13", "2026-03-12"),
            ("this_year", "2028-02-29", "2028-01-01", "2028-02-29", "2027-01-01", "2027-02-28")):
        span = span_of(period, day(today))
        equal([span.start, span.end, span.prev_start, span.prev_end], [day(text) for text in wanted], period)
    try:
        span_of("someday", day("2026-06-10"))
        raise AssertionError
    except UnknownPeriod:
        pass


def test_time_texts(m):
    for text in ("2026-06-10T02:00:00Z", "2026-06-10T02:00:00", "2026-06-10T09:00:00+07:00", "2026-06-10 09:00+0700",
                 "2026-06-10T02:00:00.0Z"):
        equal(parse_ts(text), 1781056800.0, text)
    equal([parse_ts(value) for value in ("yesterday", None, True, "2026-13-10T00:00:00Z", [])], [None] * 5)
    equal([short_tokens(n) for n in (850, 35000, 1500000, 24000000, 999960, 2 * 10 ** 9)],
          ["850", "35k", "1.5M", "24M", "1.0M", "2.0B"])


def test_n21_summary_example(m):
    m.log("a.jsonl", m.line(new=100, out=50, read=800, write=50))
    m.log("old.jsonl", m.line(when="2026-05-03T09:00", new=700, out=0, read=0, session="old"))
    m.event(new=300, out=100)
    api = client(m.service())
    found = api.get("/usage/summary").json()
    known = {"tokens": 1400, "tokens_prev": 700, "delta_pct": 100.0, "sessions": 2, "cache_hit": 0.64, "turns": 2,
             "avg_per_turn": 700, "avg_per_session": 700, "per_day_avg": 140.0, "input": 400, "output": 150,
             "cache_read": 800, "cache_create": 50, "out_in_ratio": 0.375}
    equal({name: found["kpi"][name] for name in known}, known)
    # 100*5 + 50*25 + 800*.5 + 50*6.25 for Claude, 300*.55 + 100*2.19 for the other, per million
    equal(found["kpi"]["cost_est"], round((500 + 1250 + 400 + 312.5 + 165 + 219) / 1e6, 4))
    equal((found["range"], found["range_prev"]), (["2026-06-01", "2026-06-10"], ["2026-05-01", "2026-05-10"]))
    equal(set(found), {"period", "range", "range_prev", "filter", "coverage", "kpi", "by_provider", "by_source",
                       "by_activity", "by_model", "by_project", "timeseries", "waste"})
    equal([row["key"] for row in found["by_provider"]], ["claude", "api"])
    equal((len(found["timeseries"]), found["timeseries"][0]),
          (10, {"day": "2026-06-01", "claude": 0, "codex": 0, "api": 0, "total": 0, "turns": 0}))
    equal(found["timeseries"][-1], {"day": "2026-06-10", "claude": 1000, "codex": 0, "api": 400, "total": 1400, "turns": 2})
    equal(found["coverage"]["improvement"], {"status": "no_known_gaps", "unresolved_observations": 0,
                                             "totals": "observed", "scope": "improvement_projection"})
    equal(api.get("/usage/summary?provider=api").json()["kpi"]["tokens"], 400)
    equal(api.get("/usage/summary?project=shop").json()["kpi"]["tokens"], 1000)


def test_n21_empty_and_unknown(m):
    api = client(m.service())
    kpi = api.get("/usage/summary?period=today").json()["kpi"]
    equal([kpi[name] for name in ("tokens", "delta_pct", "out_in_ratio", "cache_hit", "avg_per_turn")], [0, None, None, 0, 0])
    for place in ("summary", "insights", "tong-quan"):
        reply = api.get(f"/usage/{place}?period=someday")
        equal((reply.status_code, "error" in reply.json()), (400, True))
    m.event(model="", new=5, out=0)
    equal(api.get("/usage/summary").json()["by_model"][0]["key"], "(?)")


def test_n21_refresh_flag(m):
    api = client(m.service())
    m.log("a.jsonl", m.line())
    equal(api.get("/usage/summary?refresh=0").json()["kpi"]["tokens"], 0)
    equal(api.get("/usage/insights").json(), {"items": []})
    equal(api.get("/usage/summary").json()["kpi"]["tokens"], 115)


def test_n22_same_question_once(m):
    m.log("a.jsonl", m.line())
    s = m.service()
    s.scanner.refresh()
    real, runs = s.reports._compute, []

    def slow(*given):
        runs.append(1)
        time.sleep(0.05)
        return real(*given)
    s.reports._compute = slow
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(s.reports.summary())) for _ in range(6)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    equal((len(runs), len(answers)), (1, 6))
    answers[0]["kpi"]["tokens"] = answers[0]["by_model"].clear()
    equal((s.reports.summary()["kpi"]["tokens"], len(runs)), (115, 1))
    m.sql("UPDATE file_daily SET input=input+1000")  # somebody else wrote
    equal(s.reports.summary()["kpi"]["tokens"], 1115)
    before = s.reports.summary()["kpi"]["cost_est"]
    m.prices.write_text(json.dumps({"prices": {"claude": {"in": 1000}}}))
    assert s.reports.summary()["kpi"]["cost_est"] > before


def test_n23_refresh_address(m):
    s = m.service()
    api = client(s)
    m.log("a.jsonl", m.line())
    m.event()
    equal(api.post("/usage/refresh").json(),
          {"claude_files": 1, "codex_files": 0, "api_events": 1, "improvement_events": 0, "quet_lai": False})
    equal(api.post("/usage/refresh").json()["claude_files"], 0)
    s.scanner._scan = lambda: 1 / 0
    reply = api.post("/usage/refresh")
    equal((reply.status_code, reply.json()), (200, {}))


def codes(s, period="this_month"):
    s.scanner.refresh()
    return [(item["code"], item["level"]) for item in s.reports.insights(period)]


def test_n24_background_opus_and_cache_thresholds(m):
    m.log("a.jsonl", m.line(new=0, out=250, read=0), m.line(entry="cli", session="s2", call="b", new=0, out=250, read=0),
          m.line(entry="cli", session="s2", call="c", new=0, out=500, read=0, model="claude-haiku"))
    s = m.service()
    equal(codes(s), [("background_heavy", "warn"), ("expensive_model", "info")])
    m.log("a.jsonl", m.line(entry="cli", session="s2", call="d", new=0, out=1, read=0, model="claude-haiku"))
    equal(codes(s), [])
    m.log("b.jsonl", m.line(entry="cli", session="s3", new=100001, out=0, read=99999, model="claude-haiku"))
    equal(codes(s), [("cache_low", "warn")])
    m.log("b.jsonl", m.line(entry="cli", session="s3", call="e", new=0, out=0, read=2, model="claude-haiku"))
    equal(codes(s), [])


def test_n24_bloat_and_spike(m):
    m.log("a.jsonl", m.line(entry="cli", new=0, out=10 ** 6, read=999_999, model="x"))
    m.log("may.jsonl", m.line(when="2026-05-02T09:00", entry="cli", new=0, out=1333333, read=0, model="x"))
    s = m.service()
    equal(codes(s), [])  # one short of a million sent, a hair under one and a half times
    m.log("a.jsonl", m.line(entry="cli", call="m2", new=0, out=1, read=1, model="x"))
    equal(codes(s), [("session_bloat", "warn"), ("spike", "warn")])
    text = s.reports.insights("this_month")
    assert "1.0M" in text[0]["detail"] and "50%" in text[1]["title"], text


def waste(s, period="this_month", **asked):
    found = s.reports.summary(period, **asked)["waste"]
    return {name: (found[name]["count"], found[name]["tokens"]) for name in ("cold", "model_switch", "long")}


def test_n25_reasons_example_and_advice(m):
    m.log("a.jsonl", m.line("2026-06-10T09:00", "1", new=0, out=1, read=0, write=50000),
          m.line("2026-06-10T10:30", "2", new=0, out=1, read=0, write=90000),
          m.line("2026-06-10T10:35", "side", new=0, out=1, read=0, write=70000, side=True, model="z"),
          m.line("2026-06-10T10:40", "3", new=0, out=1, read=0, write=95000, model="claude-haiku"))
    s = m.service()
    found = dict(codes(s))
    equal(waste(s), {"cold": (1, 90000), "model_switch": (1, 95000), "long": (0, 0)})
    block = s.reports.summary()["waste"]
    equal((block["requests"], block["input_tokens"], block["cold"]["pct"], block["rules"]),
          (3, 235000, 38.3, {"min_rewrite_tokens": 20000, "cold_gap_min": 60, "long_context_tokens": 200000}))
    assert {"cache_cold", "cache_model_switch"} <= found.keys(), found
    cold = next(item for item in s.reports.insights() if item["code"] == "cache_cold")
    cold = f"{cold['title']} {cold['detail']}"
    assert "38%" in cold and "90k" in cold and "1 lần" in cold, cold
    equal(waste(s, provider="codex"), {"cold": (0, 0), "model_switch": (0, 0), "long": (0, 0)})
    equal(s.reports.summary(project="nope")["waste"]["requests"], 0)
    equal(client(m.service(pick=lambda vi, en: en)).get("/usage/insights").json()["items"][0]["title"],
          "Low cache hit (0%)")


def test_n25_limits(m):
    m.log("a.jsonl", m.line("2026-06-10T09:00", "1", new=200000, out=0, read=0, write=0),
          m.line("2026-06-10T10:00", "2", new=0, out=0, read=0, write=20000),       # exactly one hour
          m.line("2026-06-10T11:00:01", "3", new=0, out=0, read=0, write=19999),    # one short
          m.line("2026-06-10T12:00:02", "4", new=1, out=0, read=180000, write=20000))
    s = m.service()
    s.scanner.refresh()
    equal(waste(s), {"cold": (1, 20000), "model_switch": (0, 0), "long": (1, 200001)})


def test_n25_first_request_of_the_period(m):
    m.log("a.jsonl", m.line("2026-06-09T00:10", "1", write=1), m.line("2026-06-10T09:00", "2", write=30000))
    m.log("b.jsonl", m.line("2026-06-08T23:50", "3", session="s2"), m.line("2026-06-10T09:00", "4", session="s2", write=40000))
    s = m.service()
    s.scanner.refresh()
    equal(waste(s, "today")["cold"], (1, 30000))
    m.sql("UPDATE usage_cli_requests SET payload='{broken' WHERE request_key LIKE '%:4'")
    m.sql("UPDATE usage_cli_requests SET payload=replace(payload, '30000', '\"x\"') WHERE request_key LIKE '%:2'")
    equal(s.reports.summary("today")["waste"]["requests"], 1)


def test_n24_outside_advice(m):
    def broken(period):
        raise RuntimeError
    m.log("a.jsonl", m.line(new=0, out=5, read=0))
    s = m.service(extra_insight=lambda period: {"level": "warn", "title": period})
    s.scanner.refresh()
    equal(client(s).get("/usage/insights").json()["items"][-1], {"level": "warn", "title": "this_month"})
    equal(len(s.reports.insights()), 2)
    equal(len(client(m.service(extra_insight=broken)).get("/usage/insights").json()["items"]), 2)


def test_n30_n31_n32_prices(m):
    prices = m.service().prices
    for model, key in (("claude-opus-5-5-x", "claude-opus-5-5"), ("anthropic/claude-opus-5", "claude-opus-5"),
                       ("deepseek/deepseek-r1", "deepseek-r1"), ("deepseek/other", "deepseek"), ("Claude-Opus-4", "claude-opus")):
        equal(prices.rates(model)["in"], PRICES[key]["in"], model)
    equal(prices.cost("claude-opus-5", 100_000, 10_000, 1_000_000), 1.25)
    equal((prices.cost("deepseek/x:free", 10 ** 6, 5), prices.cost("nobody", 10 ** 6, 5), prices.rates("_note")), (0, None, None))
    m.prices.write_text("{broken")
    equal(prices.rates("claude-opus-5"), None)
    m.prices.unlink()
    equal(prices.rates("claude-opus-5"), None)
    equal(METERED, {"anthropic", "anthropic-api", "anthropic-compat", "deepseek", "gemini", "groq", "openai",
                    "openai-compat", "openrouter"})
    equal((is_metered("OpenRouter"), is_metered("ollama"), is_metered("oauth")), (True, False, False))


def test_n33_n34_window_and_peak(m):
    for hour, tokens in (("2026-06-10T10:00", 1), ("2026-06-10T14:05", 2), ("2026-06-10T09:59", 50),
                         ("2026-06-01T08:00", 30), ("2026-06-01T12:00", 30), ("2026-06-01T13:00", 29),
                         ("2026-04-01T12:00", 10 ** 6)):
        m.event(new=tokens, out=0, when=hour)
    s = m.service()
    s.scanner.refresh()
    equal(s.reports.window(), {"tokens": 3, "turns": 2, "gio": 5.0, "tu": "2026-06-10T10", "den": "2026-06-10T14",
                               "moc_reset": "2026-06-10T15:00:00+07:00"})
    equal(s.reports.peak(), {"tokens": 60, "hour": "2026-06-01T12", "gio": 5.0})
    equal(m.service(state_dir=m.dir / "empty").reports.peak(), {"tokens": 0, "hour": "", "gio": 5.0})


def test_n35_by_hour(m):
    m.event("codex", new=8, out=0, when="2026-06-10T14:00")
    m.event("grok", new=3, out=0, when="2026-06-09T15:00")
    m.event("grok", new=100, out=0, when="2026-06-09T13:00")
    m.event("grok", new=50, out=0, when="2026-06-03T13:00")
    m.event("grok", new=900, out=0, when="2026-06-02T13:00")
    api = client(m.service())
    api.post("/usage/refresh")
    found = api.get("/usage/theo-gio").json()
    first, last = found["gio_24"][0], found["gio_24"][-1]
    equal((len(found["gio_24"]), len(found["cua_so"]), found["gio_cua_so"]), (24, 24, 5))
    equal(first, {"hour": "2026-06-09T15", "gio": 15, "claude": 0, "codex": 0, "api": 3, "total": 3, "turns": 1})
    equal((last["gio"], last["codex"]), (14, 8))
    equal([row["tokens"] for row in found["cua_so"][:5]], [103, 103, 103, 3, 3])
    equal((found["nhiet_7"]["so_ngay"], found["nhiet_7"]["tb_moi_gio"][13], found["nhiet_7"]["tb_moi_gio"][14]), (2, 75, 0))
    equal(found["moc"], {"tokens": 900, "loai": "dinh", "luc": "2026-06-02T13"})
    m.settings["tran_5h"] = 5000
    equal(api.get("/usage/theo-gio").json()["moc"], {"tokens": 5000, "loai": "tran", "luc": ""})


def test_n36_n37_rhythm_and_app_turns(m):
    m.log("a.jsonl", m.line(), m.line(call="2"), m.line(call="3", side=True), m.line(call="4", entry="cli"),
          m.line("2026-06-08T09:00", "5"))
    m.event("ollama-local", 10, 0, "llama")
    s = m.service()
    s.scanner.refresh()
    rows = s.reports.engine_rhythm()
    equal({(row["provider"], row["activity"]): row["turns"] for row in rows},
          {("claude", "background"): 3, ("claude", "subagent"): 1, ("claude", "manual"): 1, ("local", "chat"): 1})
    equal(rows[0]["cost_moi_luot"], 0.000225)
    equal((rows[0]["moi_luot"], rows[-1]["provider"]), (115, "local"))
    equal(s.reports.app_turns(), [{"day": "2026-06-08", "turns": 1}, {"day": "2026-06-10", "turns": 3}])


def test_point1_rhythm_most_tokens_a_turn_first(m):
    m.event("openrouter", 100, 0, "claude-opus-5")
    m.event("ollama-local", 900, 0, "llama")
    m.event("codex", 100, 0, "llama")
    m.event("codex", 100, 0, "llama")
    s = m.service()
    s.scanner.refresh()
    equal([(row["moi_luot"], row["turns"]) for row in s.reports.engine_rhythm()], [(900, 1), (100, 2), (100, 1)])


def test_speed(m):
    """Section 11, with slack for a busy machine: the measured numbers are in quyet-dinh.md."""
    s = m.service()
    with s.store.reading() as conn, s.store.writing(conn):
        conn.executemany("INSERT INTO file_daily VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
            (f"f{i % 4000}", f"2026-{i % 5 + 1:02d}-{i % 28 + 1:02d}", "claude", "naota", "chat", f"claude-opus-5-{i % 40}",
             f"p{i % 50}", 1, 2, 3, 4, 1) for i in range(15000)])
    started = time.perf_counter()
    equal(s.reports.summary("this_year")["kpi"]["tokens"], 150000)
    first, started = time.perf_counter() - started, time.perf_counter()
    s.reports.summary("this_year")
    again = time.perf_counter() - started
    print(f"  15,000 rows {first * 1000:.0f} ms, again {again * 1000:.1f} ms")
    assert first < 0.6 and again < 0.05


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    run(globals())
