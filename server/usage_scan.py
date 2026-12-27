"""One scan: bring the index up to date with every log, touching only what changed."""
from __future__ import annotations

import json
import logging
import os
import threading
from collections import defaultdict
from concurrent.futures import Future

from usage_common import COUNT_CALLS, UsageHost, chunks, column_of, count, load_object, observation_key
from usage_runs import (cursor_at, is_projected, ledger_lines, moment_of, project_experiments, sync_runs,
                        where_to_resume)
from usage_sources import ClaudeLog, chat_sessions, claude_root, codex_root, last_folder, list_logs, read_codex
from usage_db import (LEDGER_NAME, MARK_EVENTS, MARK_SCHEMA, UsageStore, add_daily, add_hourly, drop_numbers,
                         get_meta, mark_seen, seen, set_meta)

log = logging.getLogger("naota.usage")

_LEDGER_PROJECT = {"api": "(api)", "local": "(local)"}
_CALL_ABOUT = ("ts", "day", "hour", "source", "activity", "model", "project")
_CALL_SUMS = ("input", "output", "cache_read", "cache_create")
_CALL_COLUMNS = ", ".join(("request_key", "path", *_CALL_ABOUT, *_CALL_SUMS))


def _plain(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


class UsageScanner:
    def __init__(self, host: UsageHost, store: UsageStore):
        self.host, self.store = host, store
        self._gate = threading.Lock()
        self._running: Future | None = None

    def refresh(self) -> dict:
        """Scan once. Callers arriving meanwhile get the result of the scan already running."""
        with self._gate:
            running, mine = self._running, None
            if running is None:
                running = self._running = mine = Future()
        if mine:
            result: dict = {}
            try:
                result = self._scan()
            except Exception as error:
                log.warning("usage scan failed: %s", type(error).__name__)
            finally:
                with self._gate:
                    self._running = None
                mine.set_result(result)
        return dict(running.result())

    def _scan(self) -> dict:
        result = {"claude_files": 0, "codex_files": 0, "api_events": 0, "improvement_events": 0}
        with self.store.reading() as conn:
            self.conn = conn
            self.claude = self._listing(claude_root(), "")
            self.codex = self._listing(codex_root(), "rollout-")
            self.hours, self.chats = self.host.hour_reader(), None
            rebuilding = self._plan()
            result["quet_lai"] = rebuilding
            steps = (("claude_files", self._claude), ("codex_files", self._codex), ("api_events", self._ledger),
                     ("", lambda: sync_runs(conn, self.host)),
                     ("improvement_events", lambda: project_experiments(conn, self.host)))
            whole = True
            for name, step in steps:
                try:
                    done = step()
                    if name:
                        result[name] = done
                except Exception as error:  # one bad source must not take the others down
                    whole = False
                    log.warning("usage source %s failed: %s", name or "runs", type(error).__name__)
            if whole:
                self._finish()
        return result

    # ---- what kind of scan this is ----

    def _listing(self, root, prefix: str) -> dict[str, tuple]:
        failed = []
        found = list_logs(root, prefix, failed.append)
        if failed:
            log.warning("usage: %d log locations unreadable, first: %s", len(failed), type(failed[0]).__name__)
        known = {_plain(path): path for (path,) in self.conn.execute("SELECT path FROM files_seen")}
        return {known.get(_plain(path), path): stat for path, stat in found.items()}

    def _plan(self) -> bool:
        """Decide what must be counted again; True when anything must."""
        conn, wanted = self.conn, self.host.count_mode
        with self.store.writing(conn):
            marks = {row[0] for row in conn.execute("SELECT path FROM files_seen WHERE path IN (?, ?)",
                                                    (MARK_EVENTS, MARK_SCHEMA))}
            files = {row[0] for row in conn.execute("SELECT path FROM files_seen")} - marks
            if not files and not conn.execute("SELECT 1 FROM file_daily LIMIT 1").fetchone():
                mark_seen(conn, MARK_EVENTS)
                mark_seen(conn, MARK_SCHEMA)
                set_meta(conn, "count_mode", wanted)
                return False
            if MARK_SCHEMA not in marks:
                if not get_meta(conn, "rebuilding"):
                    self._queue([path for path in (*self.claude, *self.codex) if path in files])
                    set_meta(conn, "rebuilding", True)
                    set_meta(conn, "ledger_again", True)
            elif MARK_EVENTS not in marks:
                set_meta(conn, "ledger_again", True)
            before = get_meta(conn, "count_mode", "lines")
            if before != wanted:
                if wanted == COUNT_CALLS:
                    self._queue([path for path in self.claude if path in files])
                elif not get_meta(conn, "rebuilding"):
                    conn.execute("DELETE FROM usage_rescan")
                set_meta(conn, "count_mode", wanted)
            queued = conn.execute("SELECT 1 FROM usage_rescan LIMIT 1").fetchone()
            return bool(queued or get_meta(conn, "ledger_again") or get_meta(conn, "rebuilding"))

    def _queue(self, paths: list[str]) -> None:
        for path in paths:
            self.conn.execute("INSERT OR IGNORE INTO usage_rescan(path) VALUES (?)", (path,))
            self.conn.execute("DELETE FROM claude_calls WHERE path=?", (path,))

    def _finish(self) -> None:
        conn = self.conn
        waiting = conn.execute("SELECT path FROM usage_rescan").fetchall()
        if not waiting and not get_meta(conn, "rebuilding") and seen(conn, MARK_EVENTS):
            return
        with self.store.writing(conn):
            # Files deleted since they were queued keep the numbers they have.
            for (path,) in waiting:
                if path not in self.claude and path not in self.codex:
                    conn.execute("DELETE FROM usage_rescan WHERE path=?", (path,))
            if not conn.execute("SELECT 1 FROM usage_rescan LIMIT 1").fetchone():
                mark_seen(conn, MARK_EVENTS)
                mark_seen(conn, MARK_SCHEMA)
                set_meta(conn, "rebuilding", False)

    # ---- files ----

    def _changed(self, listing: dict, one_file) -> int:
        """Run `one_file(path, seen row, whole)` for every file that is new, changed or queued."""
        conn, done, failed = self.conn, 0, []
        known = {row[0]: row[1:] for row in conn.execute("SELECT path, size, mtime, offset FROM files_seen")}
        queued = {row[0] for row in conn.execute("SELECT path FROM usage_rescan")}
        for path, (size, mtime) in listing.items():
            row = known.get(path)
            if row and path not in queued and row[0] == size and row[1] == mtime:
                continue
            # Only a file that grew after a complete last line can be continued.
            whole = not row or path in queued or size <= (row[0] or 0) or row[2] != row[0]
            try:
                done += one_file(path, row, whole)
            except Exception as error:
                failed.append(error)
        if failed:
            log.warning("usage: %d log files skipped, first: %s", len(failed), type(failed[0]).__name__)
        return done

    def _unmoved(self, path: str, row) -> bool:
        """Inside the transaction: nobody else recorded this file since we looked."""
        now = self.conn.execute("SELECT size, mtime, offset FROM files_seen WHERE path=?", (path,)).fetchone()
        return now == (tuple(row) if row else None)

    def _record(self, path: str, size: int, mtime: float, offset: int) -> None:
        mark_seen(self.conn, path, size, mtime, offset)
        self.conn.execute("DELETE FROM usage_rescan WHERE path=?", (path,))

    def _claude(self) -> int:
        return self._changed(self.claude, self._claude_file)

    def _claude_file(self, path: str, row, whole: bool) -> int:
        conn, by_call = self.conn, self.host.count_mode == COUNT_CALLS
        if self.chats is None:  # asked once, and only when some file changed
            self.chats = chat_sessions(self.host.state_dir)
            self.chats.update(row[0] for row in conn.execute("SELECT session_id FROM usage_chat_sessions"))
            self.brains = {str(key): value for key, value in (self.host.session_brains() or {}).items()}
        found = ClaudeLog(path, self.hours, by_call)
        if whole or not found.read(row[2]) or found.restored - self.chats:
            # A chat recognised only now also changes what was counted before.
            whole, found = True, ClaudeLog(path, self.hours, by_call)
            found.read(0)
        elif not {about[4] for about in self._abouts(found)} <= self.chats:
            found.restored_at_start()
        self.chats |= found.restored

        with self.store.writing(conn):
            if not self._unmoved(path, row):
                return 0
            conn.executemany("INSERT OR IGNORE INTO usage_chat_sessions(session_id) VALUES (?)",
                             [(session,) for session in found.restored])
            if whole:
                drop_numbers(conn, "path=?", (path,))
                conn.execute("DELETE FROM usage_cli_requests WHERE path=?", (path,))
            changes: dict[tuple, list] = defaultdict(lambda: [0] * 5)
            for about, numbers in found.lines.items():
                _add(changes[(path, *self._bucket(about))], numbers)
            if by_call or whole:
                self._credit_calls(path, found.calls, whole, changes)
            self._write(changes)
            conn.executemany(
                "INSERT OR REPLACE INTO usage_cli_requests(request_key, session_id, payload, path) VALUES (?, ?, ?, ?)",
                [(key, request["about"][4], self._payload(request), path) for key, request in found.requests.items()])
            if found.requests:
                set_meta(conn, "projection_dirty", True)
            self._record(path, found.size, found.mtime, found.offset)
        return 1

    @staticmethod
    def _abouts(found: ClaudeLog):
        yield from found.lines
        yield from (call["about"] for call in found.calls.values())

    def _bucket(self, about: tuple) -> tuple:
        """(day, hour, source, activity, model, project) of a counted line."""
        day, hour, source, side, session, model, folder = about
        if side:
            activity = "subagent"
        elif source == "manual":
            activity = "manual"
        else:
            activity = "chat" if session in self.chats else "background"
        return day, hour, source, activity, model, last_folder(self.brains.get(session)) or folder or "(unknown)"

    def _payload(self, request: dict) -> str:
        day, _, source, activity, model, project = self._bucket(request["about"])
        return json.dumps({"ts": request["ts"], "day": day, "model": model, "project": project,
                           "session_id": request["about"][4], "request_id": request["id"], "activity": activity,
                           "source": source, **dict(zip(_CALL_SUMS, request["numbers"]))}, ensure_ascii=False)

    def _write(self, changes: dict[tuple, list]) -> None:
        """Changes are keyed (path, day, hour, source, activity, model, project)."""
        daily: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: [0] * 5))
        hourly: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        for (path, day, hour, source, activity, model, project), numbers in changes.items():
            _add(daily[path][day, "claude", source, activity, model, project], numbers)
            _add(hourly[path][hour, "claude"], (sum(numbers[:4]), numbers[4]))
        for path in daily:
            add_daily(self.conn, path, daily[path])
            add_hourly(self.conn, path, hourly[path])

    def _credit_calls(self, path: str, calls: dict[str, dict], whole: bool, changes: dict) -> None:
        """Count a call once however many lines, scans and files repeat it.

        Every file keeps its own view of the call. The earliest view owns the turn and its hour, the
        largest numbers win, and only the difference to what was credited before is written.
        """
        conn = self.conn
        touched = set(calls)
        if whole:
            touched.update(row[0] for row in conn.execute("SELECT request_key FROM claude_calls WHERE path=?", (path,)))
        for keys in chunks(touched):
            views: dict[str, dict[str, tuple]] = defaultdict(dict)
            for key, place, *view in conn.execute(
                    f"SELECT {_CALL_COLUMNS} FROM claude_calls WHERE request_key IN ({','.join('?' * len(keys))})", keys):
                views[key][place] = tuple(view)
            for key in keys:
                known = views[key]
                before = _credit(known)
                if whole and known.pop(path, None):
                    conn.execute("DELETE FROM claude_calls WHERE request_key=? AND path=?", (key, path))
                call = calls.get(key)
                if call:
                    view = (call["ts"], *self._bucket(call["about"]), *call["numbers"])
                    mine = known.get(path)
                    if mine:
                        view = (*mine[:7], *map(max, mine[7:], view[7:]))
                    known[path] = view
                    conn.execute(f"INSERT OR REPLACE INTO claude_calls({_CALL_COLUMNS}) "
                                 f"VALUES ({', '.join('?' * 13)})", (key, path, *view))
                after = _credit(known)
                if before != after:
                    # The file's own rows were already dropped when it is read whole.
                    if before and not (whole and before[0][0] == path):
                        _add(changes[before[0]], [-value for value in before[1]])
                    if after:
                        _add(changes[after[0]], after[1])
                elif after and whole and after[0][0] == path:
                    _add(changes[after[0]], after[1])

    def _codex(self) -> int:
        return self._changed(self.codex, self._codex_file)

    def _codex_file(self, path: str, row, whole: bool) -> int:
        """Codex reports running totals, so its (small) files are always read whole."""
        stat = os.stat(path)
        session = read_codex(path, self.hours)
        with self.store.writing(self.conn):
            if not self._unmoved(path, row):
                return 0
            drop_numbers(self.conn, "path=?", (path,))
            if session:
                key = (session["day"], "codex", "naota", "chat", session["model"], session["folder"] or "(unknown)")
                add_daily(self.conn, path, {key: [*session["numbers"], session["turns"]]})
                add_hourly(self.conn, path, {(session["hour"], "codex"): [sum(session["numbers"]), session["turns"]]})
            self._record(path, stat.st_size, stat.st_mtime, 0)
        return 1

    # ---- the ledger of turns ----

    def _ledger(self) -> int:
        """Daily and hourly numbers of the ledger. Its recorded offset counts lines."""
        conn, path = self.conn, self.host.ledger_file
        if not path.is_file():
            with self.store.writing(conn):
                set_meta(conn, "ledger_again", False)  # nothing to load again: its numbers stay
            return 0
        name, unknown, loaded = str(path), set(), 0
        with self.store.writing(conn):
            known, cursor = seen(conn, name), get_meta(conn, "ledger_daily")
            lines, start = 0, None
            if known and not get_meta(conn, "ledger_again"):
                lines = known[2]
                if cursor and cursor["lines"] == lines:
                    start = where_to_resume(path, cursor)
                else:
                    start = _skip_lines(path, lines)
            if start == -1:
                return 0
            if start is None:
                lines = start = 0
                conn.execute("DELETE FROM usage_daily_events")
                conn.execute("DELETE FROM file_daily WHERE path LIKE ?", ("%" + LEDGER_NAME,))
                conn.execute("DELETE FROM file_hourly WHERE path LIKE ?", ("%" + LEDGER_NAME,))
            daily: dict[tuple, list] = defaultdict(lambda: [0] * 5)
            hourly: dict[tuple, list] = defaultdict(lambda: [0, 0])
            for row, start in ledger_lines(path, start):
                lines += 1
                loaded += self._ledger_row(row, daily, hourly, unknown)
            add_daily(conn, name, daily)
            add_hourly(conn, name, hourly)
            mark_seen(conn, name, offset=lines)
            set_meta(conn, "ledger_daily", cursor_at(path, start, lines))
            set_meta(conn, "ledger_again", False)
        if unknown:
            log.warning("usage ledger: providers not counted: %s", ", ".join(sorted(unknown)))
        return loaded

    def _ledger_row(self, row: dict, daily: dict, hourly: dict, unknown: set) -> int:
        if row.get("execution"):
            row["execution"] = self.host.clean_execution(row["execution"])
        counted = {"in": count(row.get("in")), "out": count(row.get("out"))}
        when = moment_of(row, self.hours)
        if not when or (row.get("execution") and (is_projected(row)
                                                  or row.get("event_kind") in ("execution", "cli_detail"))):
            return 0
        column = column_of(row.get("provider"))
        if column is None:
            if row.get("provider") and sum(counted.values()):
                unknown.add(repr(str(row["provider"])[:40]))
            return 0
        event = {"day": when[0], "hour": when[1], "provider": column, "model": str(row.get("model") or ""), **counted}
        if row.get("execution"):
            key = observation_key(row)
            old = self.conn.execute("SELECT payload FROM usage_daily_events WHERE event_key=?", (key,)).fetchone()
            if old:
                first = load_object(old[0])
                if not {"day", "in", "out"} <= first.keys():
                    return 0  # counted by a version whose note we cannot read: never count it twice
                first = {**event, **first}
                event.update(day=first["day"], hour=first["hour"])
                if event == first:
                    return 0
                _put(first, daily, hourly, -1)
            self.conn.execute("INSERT OR REPLACE INTO usage_daily_events(event_key, payload) VALUES (?, ?)",
                              (key, json.dumps(event, ensure_ascii=False)))
        elif not sum(counted.values()):
            return 0
        _put(event, daily, hourly, 1)
        return 1


def _put(event: dict, daily: dict, hourly: dict, sign: int) -> None:
    entered, out, column = count(event["in"]), count(event["out"]), event["provider"]
    turn = sign if entered + out else 0
    project = _LEDGER_PROJECT.get(column, "(events)")
    _add(daily[event["day"], column, "naota", "chat", event["model"], project],
         (sign * entered, sign * out, 0, 0, turn))
    if event["hour"]:
        _add(hourly[event["hour"], column], (sign * (entered + out), turn))


def _add(total: list, numbers) -> None:
    for index, value in enumerate(numbers):
        total[index] += value


def _credit(views: dict[str, tuple]) -> tuple | None:
    """((path, day, hour, source, activity, model, project), numbers and turn) of one call."""
    if not views:
        return None
    path, first = min(views.items(), key=lambda item: (item[1][0], item[0]))
    return (path, *first[1:7]), [*(max(values) for values in zip(*(view[7:] for view in views.values()))), 1]


def _skip_lines(path, lines: int) -> int | None:
    """Byte position after so many lines, None when the file is shorter than that."""
    position = 0
    if lines:
        for _, position in ledger_lines(path, 0):
            lines -= 1
            if not lines:
                break
    return position if not lines else None
