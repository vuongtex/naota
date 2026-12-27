"""Scanning: what is counted, and that the index stays right while logs change (N1 to N20, N26 to N29)."""
import json
import logging
import os
import shutil
import sqlite3
import threading
from datetime import timezone

from usage_kit import Machine, equal, run  # first: it sets the import path

import usage_scan
import usage_sources
from usage_common import observation_key
from usage_sources import RESTORED_CHAT
from usage_db import MARK_EVENTS, MARK_RUNS, MARK_SCHEMA, UsageStore

QUIET = {"claude_files": 0, "codex_files": 0, "api_events": 0, "improvement_events": 0, "quet_lai": False}


def kpi(service, period="this_month", **asked):
    return service.reports.summary(period, **asked)["kpi"]


def keys(service, name, **asked):
    return {row["key"]: row["tokens"] for row in service.reports.summary("this_month", **asked)[name]}


def hours(m):
    return {row[0]: row[1] for row in m.sql("SELECT hour, SUM(tokens) FROM file_hourly GROUP BY hour")}


class Logged(logging.Handler):
    def __enter__(self):
        self.lines = []
        logging.getLogger("naota.usage").addHandler(self)
        return self

    def __exit__(self, *_):
        logging.getLogger("naota.usage").removeHandler(self)

    def emit(self, record):
        self.lines.append(record.getMessage())


def test_n1_only_answers_with_tokens(m):
    m.log("p/a.jsonl", m.line(), m.line(call="m2", model="<synthetic>"), m.line(call="m3", model=None),
          m.line(call="m4", new=0, out=0, read=0), {**m.line(call="m5"), "type": "user"}, "not json",
          m.line(call="m6", new=-5, out="x", read=0, write=7))
    s = m.service()
    equal(s.scanner.refresh(), {**QUIET, "claude_files": 1})
    equal((kpi(s)["tokens"], kpi(s)["turns"]), (122, 2))


def test_n2_n3_source_and_activity(m):
    conn = sqlite3.connect(m.state / "conversations.db")
    conn.executescript("CREATE TABLE sessions(cli_session_id TEXT); INSERT INTO sessions VALUES('chat1');"
                       "CREATE TABLE cli_session_history(cli_session_id TEXT);"
                       "INSERT INTO cli_session_history VALUES('chat0')")
    conn.close()
    m.log("a.jsonl", m.line(session="chat1", new=1, out=0, read=0), m.line(session="chat0", new=2, out=0, read=0),
          m.line(session="job", new=4, out=0, read=0), m.line(entry="cli", session="chat1", new=8, out=0, read=0),
          m.line(entry=None, side=True, new=16, out=0, read=0), m.line(side=True, session="chat1", new=32, out=0, read=0))
    s = m.service()
    s.scanner.refresh()
    equal(keys(s, "by_activity"), {"chat": 3, "background": 4, "manual": 8, "subagent": 48})
    equal(keys(s, "by_source"), {"naota": 39, "manual": 24})


def test_n4_restored_chat_also_in_a_later_scan_and_without_history_table(m):
    conn = sqlite3.connect(m.state / "conversations.db")
    conn.execute("CREATE TABLE sessions(cli_session_id TEXT)")
    conn.commit()
    conn.close()
    start = {"type": "user", "sessionId": "s1", "message": {"content": [
        {"type": "image"}, {"type": "text", "text": RESTORED_CHAT + " ..."}]}}
    m.log("a.jsonl", start, m.line(new=1, out=0, read=0))
    m.log("b.jsonl", {**start, "sessionId": "s2", "message": {"content": "x " + RESTORED_CHAT}}, m.line(session="s2"))
    s = m.service()
    s.scanner.refresh()
    equal(keys(s, "by_activity"), {"chat": 1, "background": 115})
    # An index of an earlier version has no list of such sessions: the start of the file still tells.
    m.sql("DELETE FROM usage_chat_sessions")
    m.log("a.jsonl", m.line(call="m2", new=2, out=0, read=0))
    m.service().scanner.refresh()
    equal(keys(s, "by_activity"), {"chat": 3, "background": 115})
    # The first words may arrive after the numbers.
    m.log("b.jsonl", {**start, "sessionId": "s2"})
    s.scanner.refresh()
    equal(keys(s, "by_activity"), {"chat": 118})


def test_n4_broken_conversations(m):
    (m.state / "conversations.db").write_bytes(b"not a database at all, just text")
    m.log("a.jsonl", m.line())
    s = m.service()
    s.scanner.refresh()
    equal(keys(s, "by_activity"), {"background": 115})


def test_n5_both_choices_at_once_and_in_two_scans(m):
    for mode, wanted in (("lines", (345, 3, 345)), ("calls", (115, 1, 115))):
        for split in (False, True):
            m2 = Machine(count_mode=mode)
            s = m2.service()
            m2.log("a.jsonl", m2.line(), m2.line(when="2026-06-10T09:59"))
            if split:
                s.scanner.refresh()
            m2.log("a.jsonl", m2.line(when="2026-06-10T10:01"))
            s.scanner.refresh()
            found = kpi(s)
            equal((found["tokens"], found["turns"], sum(hours(m2).values())), wanted, f"{mode} {split}")
            equal(s.reports.summary()["waste"]["requests"], 1)
            m2.close()


def test_n5_once_across_files_takes_fullest_and_first(m):
    m.handed["count_mode"] = "calls"
    s = m.service()
    m.log("b.jsonl", m.line(when="2026-06-09T10:00", out=50))
    s.scanner.refresh()
    m.log("a.jsonl", m.line(when="2026-06-09T08:00", out=2, write=7), m.line(when="2026-06-09T08:01", call=None, uuid=None),
          m.line(when="2026-06-09T08:02", call=None, uuid=None), m.line(when="2026-06-09T08:02", call=None, uuid="z"),
          m.line(when="2026-06-09T08:03", call=None, uuid="z"))
    s.scanner.refresh()
    equal(kpi(s)["tokens"], 167 + 3 * 115)
    equal(kpi(s)["turns"], 4)
    equal(hours(m), {"2026-06-09T08": 167 + 3 * 115})
    m.log("a.jsonl", m.line(when="2026-06-09T08:01", call="other", new=1, out=0, read=0), mode="w")  # the file shrank
    s.scanner.refresh()
    equal((kpi(s)["tokens"], kpi(s)["turns"]), (161, 2))
    equal(hours(m), {"2026-06-09T10": 160, "2026-06-09T08": 1})


def test_n6_projects(m):
    m.log("a.jsonl", m.line(session="b", new=1, out=0, read=0), m.line(cwd="C:\\Users\\me\\Web Shop\\", new=2, out=0, read=0),
          m.line(cwd="/srv/app/", new=4, out=0, read=0), m.line(cwd=None, new=8, out=0, read=0))
    s = m.service(session_brains=lambda: {"b": "D:\\brains\\Main"})
    s.scanner.refresh()
    equal(keys(s, "by_project"), {"Main": 1, "Web Shop": 2, "app": 4, "(unknown)": 8})


def usage(total, new, cached, out):
    return {"total_tokens": total, "input_tokens": new, "cached_input_tokens": cached, "output_tokens": out}


def test_n7_codex_session(m):
    path = m.rollout("rollout-1.jsonl", ("2026-06-08T09:00", usage(400, 380, 100, 20)), ("2026-06-08T10:00", None),
                     ("2026-06-08T11:00", usage(1080, 1000, 300, 80)), ("2026-06-08T12:00", usage(1080, 1000, 300, 80)))
    m.rollout("rollout-2.jsonl", ("2026-06-08T09:00", None))
    (path.parent / "other.jsonl").write_text(path.read_text())
    s = m.service()
    equal(s.scanner.refresh()["codex_files"], 2)
    found = s.reports.summary()["by_provider"][0]
    equal([found[name] for name in ("key", "input", "cache_read", "output", "turns", "sessions")],
          ["codex", 700, 300, 80, 3, 1])
    equal(hours(m), {"2026-06-08T12": 1080})
    equal((keys(s, "by_project"), keys(s, "by_activity"), keys(s, "by_model")),
          ({"shop": 1080}, {"chat": 1080}, {"gpt-5": 1080}))
    equal(s.scanner.refresh(), QUIET)


def test_n8_n9_ledger_columns(m):
    wanted = {"antigravity-cli": ["agy", "antigravity-cli"], "claude": ["anthropic-cli", "claude", "CLI"],
              "api": ["anthropic", "anthropic-api", "anthropic-compat", "deepseek", "gemini", "groq", "oauth", "ollama",
                      "openai", "openai-compat", "OpenRouter"], "codex": ["chatgpt", "codex", "openai-oauth"],
              "grok-cli": ["grok", "grok-cli", "grok_cli"], "local": ["ollama-local"]}
    for names in wanted.values():
        for name in names:
            m.event(name, 1, 0)
    m.event("newcomer", 5, 5)
    m.event("newcomer", 5, 5)
    m.event("openai", 0, 0)
    s = m.service()
    with Logged() as log:
        equal(s.scanner.refresh()["api_events"], 23)
        equal([line for line in log.lines if "newcomer" in line].__len__(), 1)
    equal(keys(s, "by_provider"), {column: len(names) for column, names in wanted.items()})
    equal(keys(s, "by_project"), {"(api)": 11, "(local)": 1, "(events)": 11})
    equal((keys(s, "by_source"), keys(s, "by_activity"), kpi(s)["sessions"]), ({"naota": 23}, {"chat": 23}, 1))


def test_n10_raw_log_beats_ledger_by_day_and_hour(m):
    m.log("a.jsonl", m.line(when="2026-06-10T13:00", new=1000, out=0, read=0))
    m.event("cli", 1000, 0, "claude-opus-5", "2026-06-10T13:00")
    m.event("cli", 70, 0, "claude-opus-5", "2026-06-09T13:00")
    m.event("codex", 5, 0, "gpt-5", "2026-06-10T13:00")
    s = m.service()
    s.scanner.refresh()
    equal(kpi(s)["tokens"], 1075)
    equal(kpi(s, "today")["tokens"], 1005)
    equal(s.reports.window()["tokens"], 1005)


def test_n11_reads_only_what_changed(m):
    path = m.log("p/q/r/a.jsonl", m.line())
    s = m.service()
    s.scanner.refresh()
    opened, real = [], usage_sources.ClaudeLog.read

    def spy(self, offset):
        opened.append(offset)
        return real(self, offset)
    usage_sources.ClaudeLog.read = spy
    try:
        equal(s.scanner.refresh(), QUIET)
        equal(opened, [])
        size = path.stat().st_size
        m.log("p/q/r/a.jsonl", m.line(call="m2"))
        equal(s.scanner.refresh()["claude_files"], 1)
        equal((opened, kpi(s)["tokens"]), ([size], 230))
        text = path.read_text(encoding="utf-8").replace('"input_tokens": 10', '"input_tokens": 90')
        path.write_text(text, encoding="utf-8", newline="\n")
        os.utime(path, (1, 1))  # same size, another time
        s.scanner.refresh()
        equal((opened[-1], kpi(s)["tokens"], kpi(s)["turns"]), (0, 390, 2))
        m.log("p/q/r/a.jsonl", m.line(new=3, out=0, read=0), mode="w")
        s.scanner.refresh()
        equal((kpi(s)["tokens"], kpi(s)["turns"]), (3, 1))
    finally:
        usage_sources.ClaudeLog.read = real


def test_n12_unfinished_last_line(m):
    for mode in ("lines", "calls"):
        m2 = Machine(count_mode=mode)
        s = m2.service()
        m2.log("a.jsonl", m2.line(), m2.line(call="m2"), tail="")
        s.scanner.refresh()
        equal(kpi(s)["tokens"], 230, "counted while unfinished")
        equal(s.scanner.refresh(), QUIET)
        m2.log("a.jsonl", "", m2.line(call="m3"))
        s.scanner.refresh()
        equal((kpi(s)["tokens"], kpi(s)["turns"]), (345, 3))
        with open(m2.claude / "a.jsonl", "ab") as file:
            file.write(b'{"type":"assistant","usage" \xff\xfe broken\n' + b"[" * 200000 + b'"usage"\n')
            file.write(json.dumps(m2.line(call="m4")).encode() + b"\n")
        s.scanner.refresh()
        equal(kpi(s)["tokens"], 460)
        with open(m2.state / "usage-events.jsonl", "ab") as file:
            file.write(b'\xff nonsense\n{"provider":"openai","in":7,"day":"2026-06-10"}')
        equal(s.scanner.refresh()["api_events"], 0)
        with open(m2.state / "usage-events.jsonl", "ab") as file:
            file.write(b"\n")
        equal((s.scanner.refresh()["api_events"], kpi(s)["tokens"]), (1, 467))
        m2.close()


def test_n13_ledger_cut_or_replaced(m):
    ledger = m.state / "usage-events.jsonl"
    m.event(new=10, out=0)
    m.event(new=20, out=0, when="2026-06-10T10:00")
    s = m.service()
    s.scanner.refresh()
    m.event(new=40, out=0)
    s.scanner.refresh()
    equal((kpi(s)["tokens"], sum(hours(m).values())), (70, 70))
    ledger.unlink()
    m.event(new=5, out=0)
    s.scanner.refresh()
    equal((kpi(s)["tokens"], sum(hours(m).values())), (5, 5))
    ledger.unlink()
    for _ in range(9):  # replaced by a longer one
        m.event(new=1, out=0, model="gpt-5")
    s.scanner.refresh()
    equal((kpi(s)["tokens"], sum(hours(m).values())), (9, 9))


def test_n14_deleted_log_keeps_numbers(m):
    path = m.log("a.jsonl", m.line())
    s = m.service()
    s.scanner.refresh()
    path.unlink()
    equal(s.scanner.refresh(), QUIET)
    equal(kpi(s)["tokens"], 115)


def test_n15_one_bad_source_and_many_callers(m):
    m.log("a.jsonl", m.line())
    m.event()
    s = m.service()
    real, starts = usage_scan.read_codex, []

    def broken(*_):
        starts.append(1)
        raise OSError("secret text")
    m.rollout("rollout-1.jsonl", ("2026-06-08T09:00", usage(9, 9, 0, 0)))
    usage_scan.read_codex = broken
    try:
        with Logged() as log:
            results = []
            threads = [threading.Thread(target=lambda: results.append(s.scanner.refresh())) for _ in range(8)]
            [thread.start() for thread in threads]
            [thread.join() for thread in threads]
    finally:
        usage_scan.read_codex = real
    equal((kpi(s)["tokens"], len(results)), (515, 8))
    assert any("OSError" in line for line in log.lines) and "secret" not in str(log.lines)
    real_scan = s.scanner._scan
    s.scanner._scan = lambda: 1 / 0
    equal(s.scanner.refresh(), {})
    s.scanner._scan = real_scan
    s.scanner.refresh()
    equal(kpi(s)["tokens"], 524)


def test_n15_two_processes_never_add_twice(m):
    for index in range(30):
        m.log(f"{index}.jsonl", m.line(call=f"c{index}"))
    m.event()
    services = [m.service() for _ in range(4)]  # separate locks, as separate processes would have
    threads = [threading.Thread(target=s.scanner.refresh) for s in services]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    equal(kpi(services[0])["tokens"], 30 * 115 + 400)


def test_n16_interrupted_scan_goes_on(m):
    for index in range(4):
        m.log(f"{index}.jsonl", m.line(call=f"c{index}"))
    s, real, done = m.service(), usage_sources.ClaudeLog.read, []

    def stops(self, offset):
        done.append(self.path)
        if len(done) == 3:
            raise KeyboardInterrupt
        return real(self, offset)
    usage_sources.ClaudeLog.read = stops
    try:
        s.scanner.refresh()
    except KeyboardInterrupt:
        pass
    finally:
        usage_sources.ClaudeLog.read = real
    again = m.service()
    equal(again.scanner.refresh()["claude_files"], 2)
    equal(kpi(again)["tokens"], 460)


def test_n17_time_zone_asked_every_time(m):
    m.log("a.jsonl", m.line(when="2026-06-10T03:00"))
    s = m.service()
    s.scanner.refresh()
    m.zone = timezone.utc
    m.log("b.jsonl", m.line(when="2026-06-10T03:00", call="m2"))
    m.event(when="2026-06-10T03:00")
    s.scanner.refresh()
    days = {row["day"]: row["total"] for row in s.reports.summary()["timeseries"] if row["total"]}
    equal(days, {"2026-06-10": 515, "2026-06-09": 115})


OLD = """CREATE TABLE files_seen(path TEXT PRIMARY KEY, size INTEGER, mtime REAL, offset INTEGER DEFAULT 0);
CREATE TABLE file_daily(path TEXT, day TEXT, provider TEXT, source TEXT, activity TEXT, model TEXT, project TEXT,
  input INTEGER, output INTEGER, cache_read INTEGER, cache_create INTEGER, turns INTEGER DEFAULT 0);
CREATE TABLE file_hourly(path TEXT, hour TEXT, provider TEXT, tokens INTEGER, turns INTEGER);
CREATE TABLE usage_cli_requests(request_key TEXT PRIMARY KEY, session_id TEXT, payload TEXT, path TEXT);
CREATE TABLE usage_observations(event_key TEXT PRIMARY KEY, team_id TEXT, task_id TEXT, payload TEXT,
  experiment_id TEXT, trial_id TEXT, cli_session_id TEXT, operation_id TEXT);
CREATE TABLE usage_daily_events(event_key TEXT PRIMARY KEY, payload TEXT);
CREATE TABLE usage_projection_gaps(path TEXT, day TEXT, project TEXT, reason TEXT);"""


def old_index(m, script=OLD, marks=(MARK_EVENTS, MARK_SCHEMA)):
    """An index an earlier version left: a lost log, a log on disk, the ledger."""
    path = m.log("a.jsonl", m.line(), m.line())
    ledger = m.state / "usage-events.jsonl"
    m.event(new=30, out=0)
    conn = sqlite3.connect(m.state / "usage_index.db")
    conn.executescript(script)
    stat = path.stat()
    turns = ", turns" if "turns INTEGER DEFAULT" in script else ""
    rows = [(str(m.claude / "lost.jsonl"), "2026-06-01", "claude", "manual", "manual", "claude-opus-5", "old", 1, 2, 3, 4),
            (str(m.claude / "lost.jsonl"), "2026-06-01", "claude", "manual", "manual", "claude-opus-5", "old", 1, 2, 3, 4),
            (str(path), "2026-06-10", "claude", "naota", "background", "claude-opus-5", "shop", 20, 10, 200, 0),
            (str(ledger), "2026-06-10", "api", "naota", "chat", "deepseek-r1", "(api)", 30, 0, 0, 0)]
    for row in rows:
        values = row + ((2,) if turns else ())
        conn.execute(f"INSERT INTO file_daily(path, day, provider, source, activity, model, project, input, output, "
                     f"cache_read, cache_create{turns}) VALUES ({','.join('?' * len(values))})", values)
    conn.execute("INSERT INTO files_seen VALUES (?, ?, ?, ?)", (str(path), stat.st_size, stat.st_mtime, stat.st_size))
    conn.execute("INSERT INTO files_seen VALUES (?, 0, 0, 1)", (str(ledger),))
    for mark in marks:
        conn.execute("INSERT INTO files_seen VALUES (?, 0, 0, 0)", (mark,))
    conn.commit()
    conn.close()
    return path


def test_n18_n19_current_index_is_used_as_it_is(m):
    old_index(m)
    s = m.service()
    equal(kpi(s)["tokens"], 20 + 230 + 30)
    equal(s.scanner.refresh(), QUIET)
    m.log("a.jsonl", m.line(call="m9"))
    m.event(new=4, out=0)
    equal(s.scanner.refresh(), {**QUIET, "claude_files": 1, "api_events": 1})
    equal((kpi(s)["tokens"], kpi(s)["turns"]), (399, 10))


def test_n12_old_offset_below_size_means_read_again(m):
    path = old_index(m)
    m.sql("UPDATE files_seen SET offset=5 WHERE path=?", str(path))
    m.log("a.jsonl", m.line())
    s = m.service()
    s.scanner.refresh()
    equal(kpi(s)["tokens"], 20 + 345 + 30)


VERY_OLD = """CREATE TABLE files_seen(path TEXT PRIMARY KEY, size INTEGER, mtime REAL, offset INTEGER DEFAULT 0);
CREATE TABLE file_daily(path TEXT, day TEXT, provider TEXT, source TEXT, activity TEXT, model TEXT, project TEXT,
  input INTEGER, output INTEGER, cache_read INTEGER, cache_create INTEGER);
CREATE TABLE usage_cli_requests(request_key TEXT PRIMARY KEY, session_id TEXT, payload TEXT);
CREATE TABLE usage_observations(event_key TEXT PRIMARY KEY, team_id TEXT, task_id TEXT, payload TEXT);"""


def test_n18_very_old_index_is_rebuilt_once(m):
    old_index(m, VERY_OLD, ())
    s = m.service()
    equal((kpi(s)["tokens"], kpi(s)["turns"]), (280, 0), "opens before the scan")
    equal(s.scanner.refresh(), {**QUIET, "claude_files": 1, "api_events": 1, "quet_lai": True})
    equal((kpi(s)["tokens"], kpi(s)["turns"]), (280, 3))
    equal(sum(hours(m).values()), 260)
    equal(m.service().scanner.refresh(), QUIET)
    equal(len(m.sql("SELECT 1 FROM files_seen WHERE path IN (?, ?)", MARK_EVENTS, MARK_SCHEMA)), 2)


def test_n18_missing_first_mark_reloads_only_the_ledger(m):
    old_index(m, marks=(MARK_SCHEMA,))
    m.sql("UPDATE file_daily SET input=999 WHERE provider='api'")
    s = m.service()
    equal(s.scanner.refresh(), {**QUIET, "api_events": 1, "quet_lai": True})
    equal(kpi(s)["tokens"], 280)
    equal(s.scanner.refresh(), QUIET)


def test_n18_runs_are_read_again_without_their_mark(m):
    m.event("openai", 5, 0, execution={"team_id": "T", "turn_id": "x"}, event_id="e")
    s = m.service()
    s.scanner.refresh()
    m.sql("DELETE FROM usage_observations")
    m.sql("DELETE FROM files_seen WHERE path LIKE ?", MARK_RUNS + "%")
    before = kpi(s)["tokens"]
    s = m.service()
    s.scanner.refresh()
    equal((len(s.runs.team("T")["rows"]), kpi(s)["tokens"]), (1, before))
    equal(m.sql("SELECT offset FROM files_seen WHERE path LIKE ?", MARK_RUNS + "%"),
          [((m.state / "usage-events.jsonl").stat().st_size,)])


def test_n19_changing_the_choice(m):
    old_index(m)
    for index in range(3):
        m.log(f"n{index}.jsonl", m.line(call=f"n{index}"), m.line(call=f"n{index}"))
    s = m.service()
    s.scanner.refresh()
    equal(kpi(s)["tokens"], 280 + 690)
    real, reads = usage_sources.ClaudeLog.read, []

    def stops(self, offset):
        reads.append(self.path)
        if len(reads) == 3:
            raise KeyboardInterrupt
        return real(self, offset)
    usage_sources.ClaudeLog.read = stops
    once = m.service(count_mode="calls")
    try:
        once.scanner.refresh()
    except KeyboardInterrupt:
        pass
    finally:
        usage_sources.ClaudeLog.read = real
    equal(kpi(once)["tokens"], 970 - 230, "half way: still answers")
    found = m.service(count_mode="calls").scanner.refresh()
    equal((found["claude_files"], found["quet_lai"], found["codex_files"], found["api_events"]), (2, True, 0, 0))
    equal((kpi(once)["tokens"], kpi(once)["turns"]), (20 + 30 + 4 * 115, 4 + 2 + 4))
    equal(m.service(count_mode="calls").scanner.refresh(), QUIET)
    back = m.service()
    equal(back.scanner.refresh(), QUIET, "going back counts nothing again")
    m.log("a.jsonl", m.line(), m.line())
    equal(back.scanner.refresh()["quet_lai"], False)
    equal(kpi(back)["tokens"], 510 + 230)


def test_n19_queued_log_deleted_before_its_turn(m):
    path = old_index(m)
    s = m.service(count_mode="calls")
    with s.store.reading() as conn:
        conn.execute("INSERT INTO usage_rescan VALUES (?)", (str(path),))
        conn.execute("INSERT INTO usage_meta VALUES ('count_mode', '\"calls\"')")
    path.unlink()
    equal(s.scanner.refresh()["quet_lai"], True)
    equal(s.scanner.refresh()["quet_lai"], False)
    equal(kpi(s)["tokens"], 280)


def test_n20_reading_while_writing_and_first_opening(m):
    errors, stop = [], threading.Event()
    stores = [UsageStore(m.state) for _ in range(6)]

    def first(store):
        try:
            store.connect().close()
        except Exception as error:
            errors.append(error)
    threads = [threading.Thread(target=first, args=(store,)) for store in stores]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    for index in range(60):
        m.log(f"{index}.jsonl", m.line(call=f"c{index}"))
    s = m.service()

    def reader():
        while not stop.is_set():
            try:
                kpi(s)
            except Exception as error:
                errors.append(error)
    thread = threading.Thread(target=reader)
    thread.start()
    s.scanner.refresh()
    stop.set()
    thread.join()
    equal((errors, kpi(s)["tokens"]), ([], 60 * 115))


def test_n20_drive_without_the_parallel_journal(m):
    class Drive(sqlite3.Connection):
        def execute(self, sql, *values):
            if "journal_mode=WAL" in sql:
                raise sqlite3.OperationalError("disk I/O error")
            return super().execute(sql, *values)
    real = sqlite3.connect
    sqlite3.connect = lambda *a, **k: real(*a, **{**k, "factory": Drive})
    try:
        m.log("a.jsonl", m.line())
        s = m.service()
        s.scanner.refresh()
        equal(kpi(s)["tokens"], 115)
        equal(m.sql("PRAGMA journal_mode"), [("delete",)])
    finally:
        sqlite3.connect = real


TEAM = {"team_id": "T", "task_id": "K", "turn_id": "t1", "attempt": 1}
TRIAL = {"experiment_id": "E", "trial_id": "R", "execution_id": "x1", "attempt": 1, "cli_session_id": "s1",
         "cli_session_new": True}


def test_n26_rows_and_raw_requests_of_a_run(m):
    m.log("a.jsonl", m.line(), m.line(), m.line(call="m2"), m.line(session="s2", call="m3"))
    s = m.service()
    s.scanner.refresh()
    m.event("cli", 9, 9, event_id="1", execution={**TEAM, "cli_session_id": "s1", "cli_session_new": True})
    m.event("cli", 9, 9, event_id="2", execution={**TEAM, "task_id": "K2", "turn_id": "t2", "cli_session_id": "s2"})
    m.event("cli", 9, 9, event_id="3", execution=TRIAL | {"cli_session_id": "s9"})
    m.event("cli", 9, 9, event_id="4", execution={"experiment_id": "E", "operation_id": "O", "turn_id": "o"})
    team = s.runs.team("T")
    equal(([row["event_id"] for row in team["rows"]], [row["request_id"] for row in team["raw_requests"]]),
          (["1", "2"], ["m1", "m2"]))
    equal(s.runs.team("T", "K2")["raw_requests"], [])
    equal([row["event_id"] for row in s.runs.experiment("E")["rows"]], ["3"])
    equal([row["event_id"] for row in s.runs.experiment("E", trial_id="R")["rows"]], ["3"])
    equal([row["event_id"] for row in s.runs.experiment("E", operation_id="O")["rows"]], ["4"])
    for wrong in ({"operation_id": ""}, {"operation_id": "O", "trial_id": "R"}):
        try:
            s.runs.experiment("E", **wrong)
        except ValueError:
            continue
        raise AssertionError(wrong)
    m.event("cli", 9, 9, event_id="5", execution={**TEAM, "team_id": "T2", "cli_session_id": "s1"})
    equal(s.runs.team("T")["raw_requests"], [{"session_id": "s1", "mixed": True}])


def test_n27_corrected_observation(m):
    first = m.event("openai", 100, 0, event_id="e", execution=TEAM, when="2026-06-09T08:00")
    s = m.service()
    s.scanner.refresh()
    m.event("openai", 100, 0, event_id="e", execution=TEAM)
    equal(s.scanner.refresh()["api_events"], 0)
    m.event("openai", 120, 0, event_id="e", execution=TEAM)
    m.event("openai", 7, 0, event_id="d", execution=TEAM, event_kind="cli_detail")
    m.event("openai", 7, 0, event_id="f", execution=TEAM, event_kind="execution")
    s.scanner.refresh()
    equal((kpi(s)["tokens"], kpi(s)["turns"], hours(m)), (120, 1, {"2026-06-09T08": 120}))
    row = next(row for row in s.runs.team("T")["rows"] if row["event_id"] == "e")
    equal((row["in"], row["ts"], row["day"]), (120, first["ts"], "2026-06-09"))
    equal(m.sql("SELECT COUNT(*) FROM usage_observations WHERE event_key=?", observation_key(first)), [(1,)])


def improvement(s):
    row = next((row for row in s.reports.summary()["by_project"] if row["key"] == "(improvement)"), None)
    return row and (row["tokens"], row["turns"], row["input"], row["cache_read"])


def total(m, new, out, read=0, write=0, **more):
    m.event("cli", new, out, "claude-opus-5", event_id="sum", event_kind="cli_fallback", cache_read=read,
            cache_create=write, **{"execution": TRIAL, **more})


def test_n28_experiment_adds_only_what_the_raw_log_lacks(m):
    m.log("chat.jsonl", m.line(session="other", call="z"))
    total(m, 250, 12, read=200)
    s = m.service()
    s.scanner.refresh()
    equal((improvement(s), kpi(s)["tokens"]), ((262, 1, 50, 200), 377), "another chat that day does not hide it")
    m.log("run.jsonl", m.line(), m.line(), m.line(call="m2"))
    s.scanner.refresh()
    equal(improvement(s), (32, 1, 30, 0), "each call is taken off once")
    row = next(row for row in s.reports.summary()["by_provider"] if row["key"] == "claude")
    equal(row["tokens"], 115 + 345 + 32)
    equal(s.reports.summary()["coverage"]["improvement"]["status"], "no_known_gaps")
    total(m, 220, 10, read=200)
    s.scanner.refresh()
    equal(improvement(s), None, "nothing left, no turn")


def test_n28_requests_without_a_total(m):
    m.log("run.jsonl", m.line())
    for call in ("m1", "m2", "m3"):
        m.event("cli", 110, 5, "claude-opus-5", event_id=call, request_id=call, event_kind="cli_detail", cache_read=100,
                cache_create=0, execution=TRIAL)
    s = m.service()
    s.scanner.refresh()
    equal(improvement(s), (230, 2, 20, 200))


def test_n28_gaps_are_named_not_guessed(m):
    cases = [("split_unknown", dict(cache_create=None)), ("negative_rest", dict(new=20, out=1, read=5)),
             ("reported_incomplete", dict(usage_complete=False)), ("no_numbers", dict(event_kind="execution"))]
    for reason, change in cases:
        m2 = Machine()
        if reason == "negative_rest":
            m2.log("run.jsonl", m2.line())
        given = {"new": 50, "out": 5, "read": 10, **change}
        m2.event("cli", given.pop("new"), given.pop("out"), "claude-opus-5", event_id="sum", execution=TRIAL,
                 **{"event_kind": "cli_fallback", "cache_read": given.pop("read"), "cache_create": 0, **given})
        s = m2.service()
        s.scanner.refresh()
        equal(m2.sql("SELECT reason FROM usage_projection_gaps"), [(reason,)])
        equal(improvement(s), (55, 1, 40, 10) if reason == "reported_incomplete" else None)
        found = s.reports.summary()["coverage"]["improvement"]
        equal((found["status"], found["unresolved_observations"], found["totals"]), ("partial", 1, "known_lower_bound"))
        equal(s.reports.summary(project="shop")["coverage"]["improvement"]["status"], "no_known_gaps")
        equal(s.reports.summary(provider="codex")["coverage"]["improvement"]["unresolved_observations"], 0)
        m2.close()
    m.log("run.jsonl", m.line())
    total(m, 250, 12, read=200)
    m.event("cli", 1, 1, event_id="q", execution={**TEAM, "cli_session_id": "s1"})
    s = m.service()
    s.scanner.refresh()
    equal((improvement(s), m.sql("SELECT reason FROM usage_projection_gaps")), (None, [("shared_session",)]))


def detail(m, call, new, out, when, provider="cli", **more):
    m.event(provider, new, out, "claude-opus-5", when=when, **{"event_id": call, "request_id": call, "execution": TRIAL,
                                                            "event_kind": "cli_detail", "cache_read": 0, "cache_create": 0, **more})


def by_day(m):
    return m.sql("SELECT day, SUM(input), SUM(output), SUM(turns) FROM file_daily WHERE project='(improvement)' "
                 "GROUP BY day ORDER BY day")


def gaps(m):
    return m.sql("SELECT day, reason FROM usage_projection_gaps ORDER BY day")


def test_b16_total_that_cannot_be_split_gives_way_to_requests(m):
    detail(m, "a", 100, 10, "2026-06-08T09:00")
    total(m, None, None, None, None, when="2026-06-09T09:00")
    m.event("cli", None, None, event_id="x", event_kind="execution", execution=TRIAL)
    s = m.service()
    s.scanner.refresh()
    equal((by_day(m), gaps(m)), ([("2026-06-08", 100, 10, 1)], [("2026-06-09", "split_unknown")]))
    equal((improvement(s), s.reports.summary()["coverage"]["improvement"]["status"]), ((110, 1, 100, 0), "partial"))
    m.log("run.jsonl", m.line(call="a"))
    s.scanner.refresh()
    equal((by_day(m), len(gaps(m))), ([], 1), "a request of the raw log is not added again")


def test_b17_only_the_last_total(m):
    total(m, 50, 5, when="2026-06-08T09:00")
    total(m, 80, 8, when="2026-06-09T09:00", source_id="again")
    s = m.service()
    s.scanner.refresh()
    equal((by_day(m), gaps(m)), ([("2026-06-09", 80, 8, 1)], []))


def test_b18_request_recorded_again(m):
    other = {**TRIAL, "trial_id": "R2", "execution_id": "x2"}
    for who, session in ((TRIAL, "s1"), (other, "s1"), (TRIAL, "")):  # same session, or same attempt without one
        m2 = Machine()
        detail(m2, "a", 100, 1, "2026-06-08T09:00")
        detail(m2, "a", 120, 2, "2026-06-09T10:00", event_id="later", execution={**who, "cli_session_id": session})
        m2.service().scanner.refresh()
        equal((by_day(m2), gaps(m2), hours(m2)), ([("2026-06-08", 120, 2, 1)], [], {"2026-06-08T09": 122}))
        m2.close()
    detail(m, "a", 100, 1, "2026-06-08T09:00")
    detail(m, "a", 120, 2, "2026-06-09T10:00", provider="claude")
    m.service().scanner.refresh()
    equal(len(by_day(m)), 2, "another provider name is another request")


def test_b19_one_unsplittable_request(m):
    detail(m, "a", 100, 1, "2026-06-08T09:00")
    detail(m, "b", 100, 1, "2026-06-09T09:00", cache_read=None)
    detail(m, "c", 30, 3, "2026-06-10T09:00")
    m.service().scanner.refresh()
    equal((by_day(m), gaps(m)), ([("2026-06-08", 100, 1, 1), ("2026-06-10", 30, 3, 1)], [("2026-06-09", "split_unknown")]))


def test_n29_lost_index_comes_back_from_the_ledger(m):
    m.log("run.jsonl", m.line())
    total(m, 250, 12, read=200)
    s = m.service()
    equal(s.scanner.refresh()["improvement_events"], 1)
    before = s.reports.summary()
    s.close()
    for path in m.state.glob("usage_index.db*"):
        path.unlink()
    s = m.service()
    s.scanner.refresh()
    equal(s.reports.summary(), before)


def test_no_chat_text_reaches_the_index(m):
    m.log("a.jsonl", {"type": "user", "sessionId": "s1", "message": {"content": RESTORED_CHAT + " SECRET"}}, m.line())
    s = m.service()
    s.scanner.refresh()
    s.close()
    assert all(b"SECRET" not in path.read_bytes() for path in m.state.glob("usage_index.db*"))


def test_unreadable_folders_and_missing_ones(m):
    shutil.rmtree(m.claude)
    shutil.rmtree(m.codex)
    equal(m.service().scanner.refresh(), QUIET)


if __name__ == "__main__":
    run(globals())
