"""Turns that say who ran them (Teams, experiments): gathered from the ledger, shared out correctly."""
from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

from usage_common import (UsageHost, attempt_of, column_of, count, count_or_none, is_day, load_object,
                          observation_key, parse_ts)
from usage_db import (MARK_RUNS, PROJECTION_PREFIX, UsageStore, add_daily, add_hourly, drop_numbers, get_meta,
                         mark_seen, seen, set_meta)

PROJECT = "(improvement)"


# ---- walking the ledger ----

def _fingerprint(path: Path, position: int) -> str:
    """Tells this ledger from a replaced one: its first and its last read kilobyte.

    A kilobyte always holds a whole plain line, whose time stamp is unique.
    """
    with open(path, "rb") as file:
        head = file.read(min(1024, position))
        file.seek(max(position - 1024, 0))
        return hashlib.sha256(head + file.read(min(1024, position))).hexdigest()


def cursor_at(path: Path, position: int, lines: int = 0) -> dict:
    stat = os.stat(path)
    return {"bytes": position, "lines": lines, "size": stat.st_size, "mtime": stat.st_mtime_ns,
            "print": _fingerprint(path, position)}


def where_to_resume(path: Path, cursor: dict) -> int | None:
    """Byte to go on from; -1 when nothing changed, None when the file was cut or replaced."""
    stat = os.stat(path)
    if (stat.st_size, stat.st_mtime_ns) == (cursor["size"], cursor["mtime"]):
        return -1
    if stat.st_size < cursor["bytes"] or _fingerprint(path, cursor["bytes"]) != cursor["print"]:
        return None
    return cursor["bytes"]


def ledger_lines(path: Path, start: int):
    """(row, end position) of every complete line; a broken line gives an empty row."""
    with open(path, "rb") as file:
        file.seek(start)
        for line in file:
            if not line.endswith(b"\n"):
                return
            start += len(line)
            yield load_object(line), start


def moment_of(row: dict, hours) -> tuple[str, str | None] | None:
    """(day, hour) of a ledger row; the day it was written with wins."""
    ts = parse_ts(row.get("ts"))
    when = hours(ts) if ts is not None else None
    if is_day(row.get("day")):
        return row["day"], when[1] if when else None
    return when


def is_projected(row: dict) -> bool:
    """Experiments run by Claude Code are counted here, not with the plain ledger rows."""
    return bool((row.get("execution") or {}).get("experiment_id")) and column_of(row.get("provider")) == "claude"


# ---- observations ----

def sync_runs(conn, host: UsageHost) -> int:
    """Take the new ledger rows that say who ran them. Returns how many observations changed."""
    path = host.ledger_file
    if not path.is_file():
        return 0
    mark, changed = MARK_RUNS + str(path), 0
    with UsageStore.writing(conn):
        known, cursor = seen(conn, mark), get_meta(conn, "ledger_runs")
        start: int | None = 0
        if known and cursor and cursor["bytes"] == known[2]:
            start = where_to_resume(path, cursor)
        elif known:  # written by an earlier version, which kept the position only
            start = known[2] if _ends_a_line(path, known[2]) else None
        if start == -1:
            return 0
        if start is None:
            conn.execute("DELETE FROM usage_observations")
            start = 0
        for row, start in ledger_lines(path, start):
            if row.get("execution"):
                row["execution"] = host.clean_execution(row["execution"])
                if row["execution"]:
                    changed += _keep_latest(conn, row)
        mark_seen(conn, mark, offset=start)
        set_meta(conn, "ledger_runs", cursor_at(path, start))
        if changed:
            set_meta(conn, "projection_dirty", True)
    return changed


def _ends_a_line(path: Path, position: int) -> bool:
    if position == 0:
        return True
    with open(path, "rb") as file:
        file.seek(position - 1)
        return file.read(1) == b"\n"


def _keep_latest(conn, row: dict) -> bool:
    key, who = observation_key(row), row["execution"]
    old = conn.execute("SELECT payload FROM usage_observations WHERE event_key=?", (key,)).fetchone()
    if old:
        first = load_object(old[0])
        row.update({name: first[name] for name in ("ts", "day") if first.get(name)})
        if row == first:
            return False
    conn.execute(
        "INSERT OR REPLACE INTO usage_observations(event_key, team_id, task_id, payload, experiment_id, trial_id, "
        "cli_session_id, operation_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (key, *(_text(who.get(name)) for name in ("team_id", "task_id")), json.dumps(row, ensure_ascii=False),
         *(_text(who.get(name)) for name in ("experiment_id", "trial_id", "cli_session_id", "operation_id"))))
    return True


def _text(value) -> str | None:
    return None if value in (None, "") else str(value)


def _payloads(conn, sql: str, values: tuple) -> list[dict]:
    return [row for (text,) in conn.execute(sql, values) if (row := load_object(text))]


def _session_attempts(conn, session: str) -> set[tuple]:
    rows = _payloads(conn, "SELECT payload FROM usage_observations WHERE cli_session_id=?", (session,))
    return {attempt_of(row) for row in rows}


def _session_requests(conn, session: str) -> list[dict]:
    return _payloads(conn, "SELECT payload FROM usage_cli_requests WHERE session_id=?", (session,))


class RunLookup:
    """Rows and raw requests of one Team or one experiment, ready for `summarize_turns`."""

    def __init__(self, host: UsageHost, store: UsageStore):
        self.host, self.store = host, store

    def team(self, team_id: str, task_id: str | None = None) -> dict:
        if not team_id:
            raise ValueError("team_id is required")
        return self._find({"team_id": team_id, **({"task_id": task_id} if task_id else {})})

    def experiment(self, experiment_id: str, trial_id: str | None = None, operation_id: str | None = None) -> dict:
        if not experiment_id:
            raise ValueError("experiment_id is required")
        if operation_id is None:
            return self._find({"experiment_id": experiment_id, "operation_id": "",
                               **({"trial_id": trial_id} if trial_id else {})})
        if not operation_id or trial_id:
            raise ValueError("operation_id must not be empty and excludes trial_id")
        return self._find({"experiment_id": experiment_id, "operation_id": operation_id, "trial_id": ""})

    def _find(self, wanted: dict) -> dict:
        condition = " AND ".join(f"{name}=?" if value else f"COALESCE({name}, '')=?" for name, value in wanted.items())
        with self.store.reading() as conn:
            sync_runs(conn, self.host)
            rows = _payloads(conn, f"SELECT payload FROM usage_observations WHERE {condition}",
                             tuple(str(value) for value in wanted.values()))
            rows.sort(key=lambda row: parse_ts(row.get("ts")) or 0)
            opened = {str(row["execution"]["cli_session_id"]): None for row in rows
                      if (row.get("execution") or {}).get("cli_session_new") and row["execution"].get("cli_session_id")}
            raw: list[dict] = []
            for session in opened:
                if len(_session_attempts(conn, session)) > 1:
                    raw.append({"session_id": session, "mixed": True})
                else:
                    raw.extend(_session_requests(conn, session))
        return {"rows": rows, "raw_requests": raw}


# ---- experiments inside the daily numbers ----

def project_experiments(conn, host: UsageHost) -> int:
    """Rebuild what experiments add beyond the raw logs. Returns the number of daily rows built."""
    if not get_meta(conn, "projection_dirty"):
        return 0
    hours, built = host.hour_reader(), 0
    with UsageStore.writing(conn):
        attempts: dict[tuple, list[dict]] = defaultdict(list)
        found = [row for row in _payloads(conn, "SELECT payload FROM usage_observations WHERE experiment_id<>''", ())
                 if is_projected(row)]
        found.sort(key=lambda row: parse_ts(row.get("ts")) or 0)
        repeats = _fold_repeats(found)
        for row in found:
            attempts[attempt_of(row)].append(row)
        prefix = (len(PROJECTION_PREFIX), PROJECTION_PREFIX)
        drop_numbers(conn, "substr(path, 1, ?)=?", prefix)
        conn.execute("DELETE FROM usage_projection_gaps WHERE substr(path, 1, ?)=?", prefix)
        for attempt, rows in attempts.items():
            path = PROJECTION_PREFIX + hashlib.sha256(json.dumps(attempt).encode()).hexdigest()
            parts, gaps = _beyond_raw_log(conn, attempt, rows, repeats)
            daily: dict[tuple, list] = defaultdict(lambda: [0] * 5)
            hourly: dict[tuple, list] = defaultdict(lambda: [0, 0])
            for row, numbers in parts:
                when = moment_of(row, hours)
                if when and sum(numbers):
                    key = (when[0], "claude", "naota", "background", str(row.get("model") or "?"), PROJECT)
                    daily[key] = [a + b for a, b in zip(daily[key], (*numbers, 1))]
                    if when[1]:
                        hourly[when[1], "claude"] = [a + b for a, b in
                                                     zip(hourly[when[1], "claude"], (sum(numbers), 1))]
            add_daily(conn, path, daily)
            add_hourly(conn, path, hourly)
            built += len(daily)
            days: dict[str, str] = {}  # one gap a day is enough to call the day partial
            for row, reason in gaps:
                if when := moment_of(row, hours):
                    days.setdefault(when[0], reason)
            conn.executemany("INSERT INTO usage_projection_gaps(path, day, project, reason) VALUES (?, ?, ?, ?)",
                             [(path, day, PROJECT, reason) for day, reason in days.items()])
        set_meta(conn, "projection_dirty", False)
    return built


def _split(row: dict) -> list[int] | None:
    """[fresh, out, read back, written] of a ledger row, None when the row cannot tell them apart."""
    entered, out, read, written = (count_or_none(row.get(name)) for name in ("in", "out", "cache_read", "cache_create"))
    if None in (entered, out, read, written) or entered < read + written:
        return None
    return [entered - read - written, out, read, written]


def _is_request(row: dict) -> bool:
    return row.get("event_kind") not in ("cli_fallback", "execution")


def _fold_repeats(rows: list[dict]) -> set[int]:
    """Give the first record of a request the numbers of its last one, keeping its own time and place.

    The same request has the same provider and request id, in one session or in one attempt.
    Returns the ids (`id()`) of the later records, which count for nothing themselves.
    """
    first: dict[tuple, dict] = {}
    repeats: set[int] = set()
    for row in rows:
        if not _is_request(row) or not row.get("request_id"):
            continue
        name = (str(row.get("provider")), str(row["request_id"]))
        keys = [("attempt", attempt_of(row), *name)]
        if session := row["execution"].get("cli_session_id"):
            keys.append(("session", str(session), *name))
        home = next((first[key] for key in keys if key in first), row)
        if home is not row:
            home.update({**row, **{field: home.get(field) for field in ("ts", "day", "execution", "event_id")}})
            repeats.add(id(row))
        for key in keys:
            first.setdefault(key, home)
    return repeats


def _beyond_raw_log(conn, attempt: tuple, rows: list[dict],
                    repeats: set[int]) -> tuple[list[tuple[dict, list]], list[tuple[dict, str]]]:
    """Parts of an attempt its own raw log does not hold, and (row, reason) of what could not be told."""
    totals = [row for row in rows if row.get("event_kind") == "cli_fallback"]
    requests = [row for row in rows if _is_request(row)]
    raw: dict[str, dict] = {}
    for session in {str(row["execution"]["cli_session_id"]) for row in rows if row["execution"].get("cli_session_id")}:
        found = _session_requests(conn, session)
        mine = _session_attempts(conn, session) == {attempt} and any(
            row["execution"].get("cli_session_new") for row in rows if row["execution"].get("cli_session_id") == session)
        if found and not mine:
            return [], [(rows[-1], "shared_session")]
        raw.update((str(request.get("request_id")), request) for request in found)
    if not totals and not requests and not raw:
        return [], [(rows[-1], "no_numbers")]
    own = [row for row in requests if str(row.get("request_id")) not in raw]
    known = len(raw) + len({(row.get("provider"), row.get("request_id") or observation_key(row)) for row in own})
    expected = max((count(row.get("expected_requests")) for row in rows), default=0)
    short = any(row.get("usage_complete") is False or count(row.get("telemetry_errors")) for row in rows)
    gaps = [(rows[-1], "reported_incomplete")] if short or (not totals and expected > known) else []
    if totals:
        rest = _split(totals[-1])  # an earlier total is only a draft of the last one
        if rest:
            for request in raw.values():
                for index, name in enumerate(("input", "output", "cache_read", "cache_create")):
                    rest[index] -= count(request.get(name))
            return ([], [(totals[-1], "negative_rest")]) if min(rest) < 0 else ([(totals[-1], rest)], gaps)
        gaps.append((totals[-1], "split_unknown"))
    parts = [(row, _split(row)) for row in own if id(row) not in repeats]
    gaps += [(row, "split_unknown") for row, numbers in parts if not numbers]
    return [(row, numbers) for row, numbers in parts if numbers], gaps
