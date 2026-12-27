"""Records every model turn: running totals, one ledger line, the per minute quota book."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
import uuid
from collections import Counter, OrderedDict
from datetime import timedelta
from typing import Any, Mapping

from turn_summary import summarize_turns
from usage_common import (UsageHost, amount_or_none, column_of, count, count_or_none, is_day,
                          is_metered, load_json, observation_key, parse_ts)
from usage_pricing import PriceTable

log = logging.getLogger("naota.usage")

DAYS_KEPT = 30
RECENT_KEPT = 20_000  # observations of Teams remembered while the server runs
_ATTEMPT, _RUN = "improvement:", "execution:"  # snapshot keys found on customers' machines
_ERROR_IDS = ("team_id", "task_id", "experiment_id", "trial_id", "operation_id")


def _digest(parts: list) -> str:
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode("utf-8")).hexdigest()


def _cell(value: Any = None) -> dict:
    value = value if isinstance(value, Mapping) else {}
    return {"in": count(value.get("in")), "out": count(value.get("out")), "turns": count(value.get("turns")),
            "cost": amount_or_none(value.get("cost")) or 0.0}


def _cells(value: Any) -> dict[str, dict]:
    return {str(key): _cell(cell) for key, cell in value.items()} if isinstance(value, Mapping) else {}


class TurnLedger:
    def __init__(self, host: UsageHost, prices: PriceTable):
        self.host, self.prices = host, prices
        self.totals_file = host.state_dir / "usage.json"
        self.ledger_file = host.ledger_file
        self._lock = threading.RLock()
        self._data: dict = {"days": {}, "total": {}, "event_snapshots": {}}
        self._stamp: Any = ()        # what the totals file looked like when it was last read or written
        self._runs: dict[str, str] = {}  # attempt -> its snapshot key
        self._stale = 0
        self._recent: OrderedDict[str, dict] = OrderedDict()
        self._quota_seen: OrderedDict[str, int] = OrderedDict()
        self._errors: Counter = Counter()

    # ---- recording ----

    def record(self, provider: str, model: str, tokens_in: int | None = None, tokens_out: int | None = None,
               cost: float | None = None, *, execution: Mapping | None = None, event_id: str | None = None,
               request_id: str | None = None, source_id: str | None = None, event_kind: str = "request",
               status: str | None = None, billing_mode: str | None = None, price_version: str | None = None,
               cache_read: int | None = None, cache_create: int | None = None, expected_requests: int | None = None,
               telemetry_errors: int = 0, usage_complete: bool | None = None) -> None:
        """Record one turn. Never raises: a broken disk must not break an answer."""
        who = None
        try:
            raw = execution or self.host.current_execution()
            who = (self.host.clean_execution(raw) or None) if raw else None
            provider, model = str(provider or "?"), str(model or "?")
            reported = amount_or_none(cost)
            row = {"ts": self.host.clock(), "day": self.host.today().isoformat(), "provider": provider, "model": model}
            if not who:
                row.update({"in": count(tokens_in), "out": count(tokens_out)})
                if not (row["in"] or row["out"] or reported):
                    return
                row["cost"] = self._cost(row, reported)
            else:
                row.update({
                    "in": count_or_none(tokens_in), "out": count_or_none(tokens_out), "schema": 1,
                    "event_id": event_id or request_id or uuid.uuid4().hex, "request_id": request_id,
                    "source_id": source_id or provider, "event_kind": event_kind or "request", "status": status,
                    "execution": who, "cache_read": count_or_none(cache_read),
                    "cache_create": count_or_none(cache_create), "expected_requests": count_or_none(expected_requests),
                    "telemetry_errors": count(telemetry_errors),
                    "usage_complete": usage_complete if isinstance(usage_complete, bool) else None})
                row["tokens_known"] = row["in"] is not None and row["out"] is not None
                row["cost"] = self._cost(row, reported)
                row["money"] = self._money(row, reported, billing_mode, price_version)
            self._keep(row)
        except Exception as error:
            log.warning("turn not recorded: %s", type(error).__name__)
            self.note_error(who)

    def _estimate(self, row: dict) -> float | None:
        """USD by the price table; `in` of a run row includes what was read from and written to the cache."""
        if row["in"] is None or row["out"] is None:
            return None
        read, written = count(row.get("cache_read")), count(row.get("cache_create"))
        return self.prices.cost(row["model"], max(row["in"] - read - written, 0), row["out"], read, written)

    def _cost(self, row: dict, reported: float | None) -> float | None:
        if reported:
            return round(reported, 8)
        if not is_metered(row["provider"]):
            return 0
        estimate = self._estimate(row)
        return None if estimate is None else round(estimate, 8)

    def _money(self, row: dict, reported: float | None, mode: str | None, version: str | None) -> dict:
        column = column_of(row["provider"])
        mode = mode or ("api" if is_metered(row["provider"]) else "local" if column == "local" else "subscription")
        amount = reported
        if mode == "local":
            amount, kind = 0, "local"
        elif reported is not None:
            kind = "provider_reported" if mode == "api" else "subscription_equivalent"
        else:
            amount = self._estimate(row)
            if amount is None:
                kind = "unknown" if mode == "api" else "subscription"
            else:
                kind = "estimated" if mode == "api" else "subscription_equivalent"
                version = version or self.prices.version()
        return {"currency": "USD", "amount": None if amount is None else round(amount, 8), "provenance": kind,
                "billing_mode": mode, "price_version": version}

    def _keep(self, row: dict) -> None:
        who, failure = row.get("execution"), None
        with self._lock:
            for step in (self._append, self._total):  # one failing must not stop the other
                try:
                    step(row)
                except Exception as error:
                    failure = error
            quota = self._quota_tokens(row)
        try:
            if who and self._is_cli_experiment(row):
                self.host.quota_replace(*self._quota_entries(row))
            elif quota:
                self.host.quota_add(row["provider"], row["model"], quota)
        except Exception as error:
            log.warning("quota book not updated: %s", type(error).__name__)
        if failure:
            raise failure

    def _append(self, row: dict) -> None:
        line = json.dumps(row, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
        self.ledger_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.ledger_file, "ab+") as file:
            if file.seek(0, os.SEEK_END):
                file.seek(-1, os.SEEK_END)
                if file.read(1) != b"\n":  # a line cut short by a crash must not swallow this one
                    line = b"\n" + line
            file.write(line)

    # ---- running totals ----

    @staticmethod
    def _is_cli_experiment(row: dict) -> bool:
        return bool((row.get("execution") or {}).get("experiment_id")) and column_of(row["provider"]) == "claude"

    def _total(self, row: dict) -> None:
        self._load()
        key, who = f"{row['provider']}|{row['model']}", row.get("execution")
        if not who:
            self._apply(row["day"], key, _numbers(row, 1), 1)
        elif self._is_cli_experiment(row):
            self._total_attempt(row)
        elif row["event_kind"] in ("cli_detail", "execution") or not row["tokens_known"]:
            return
        else:
            self._total_observation(row, key, who)
        self._save()

    def _total_observation(self, row: dict, key: str, who: dict) -> None:
        """Add a new observation, or only the difference when it was seen before."""
        name, snapshots = _RUN + observation_key(row), self._data["event_snapshots"]
        old = snapshots.get(name) or self._recent.get(name)
        old = old if isinstance(old, Mapping) else None
        day = old["day"] if old and is_day(old.get("day")) else row["day"]
        if old:
            self._apply(day, str(old.get("key") or key), _numbers(old, 1), -1)
        note = {"day": day, "in": row["in"], "out": row["out"], "cost": row["cost"] or 0, "key": key}
        self._apply(day, key, _numbers(note, 1), 1)
        if who.get("team_id") and not who.get("experiment_id") and name not in snapshots:
            _remember(self._recent, name, note)
        else:
            if not who.get("experiment_id"):
                note["temp"] = True  # forgotten after 30 days; an experiment's note never is
            snapshots[name] = note

    def _attempt_snapshot(self, row: dict) -> str:
        """Snapshot key of an attempt. Models may differ inside one attempt, so it is found by the attempt."""
        owner, run, attempt = self._attempt_ids(row)
        known = self._runs.get(_digest([row["provider"], owner, run, attempt]))
        return known or _ATTEMPT + _digest([row["provider"], row["model"], owner, run, attempt])

    @staticmethod
    def _attempt_ids(row: dict) -> tuple:
        who = row["execution"]
        return (who.get("experiment_id") or who.get("team_id"),
                who.get("execution_id") or who.get("turn_id") or row["event_id"], who.get("attempt"))

    def _total_attempt(self, row: dict) -> None:
        """An experiment run by Claude Code: its total always equals the summary of all its observations."""
        name, key = self._attempt_snapshot(row), f"{row['provider']}|{row['model']}"
        old = self._data["event_snapshots"].get(name)
        note = dict(old) if isinstance(old, Mapping) else {"day": row["day"]}
        seen = dict(note["observations"]) if isinstance(note.get("observations"), Mapping) else {}
        slot = observation_key(row)
        if row["event_kind"] == "cli_fallback":
            before = seen.get("summary")
            if not isinstance(before, Mapping) or before.get("event_id") in (None, row["event_id"]):
                slot = "summary"
        elif row["event_kind"] != "execution" and row["request_id"]:
            slot = f"request:{row['request_id']}"
        first = seen.get(slot)
        seen[slot] = {**row, **({"ts": first["ts"]} if isinstance(first, Mapping) and first.get("ts") else {})}
        answer = summarize_turns(self._as_attempt(row, seen))
        money = answer["money"]
        tokens = answer["tokens_in"] is not None or answer["tokens_out"] is not None
        new = {"in": answer["tokens_in"] or 0, "out": answer["tokens_out"] or 0,
               "cost": sum(money[kind] or 0 for kind in
                           ("reported_usd", "estimated_usd", "subscription_equivalent_usd")),
               "turns": answer["requests"] if answer["requests"] is not None else int(tokens)}
        if old:
            self._apply(note["day"], str(note.get("key") or key), _numbers(note), -1)
        total = seen.get("summary")
        if isinstance(total, Mapping) and total.get("model"):
            key = f"{row['provider']}|{total['model']}"
        owner, run, attempt = self._attempt_ids(row)
        note.update(new, observations=seen, key=key, run=_digest([row["provider"], owner, run, attempt]))
        self._apply(note["day"], key, _numbers(note), 1)
        self._data["event_snapshots"][name] = note
        self._runs[note["run"]] = name

    @staticmethod
    def _as_attempt(row: dict, seen: Mapping) -> list[dict]:
        """Observations as rows of one attempt; notes of earlier versions may lack most fields."""
        rows = []
        for slot, note in seen.items():
            if isinstance(note, Mapping):
                kind = "cli_fallback" if slot == "summary" else note.get("event_kind")
                rows.append({**note, "execution": row["execution"], "provider": row["provider"],
                             "event_id": note.get("event_id") or slot,
                             "event_kind": kind if kind in ("cli_fallback", "execution") else "cli_detail"})
        return rows

    def _apply(self, day: str, key: str, numbers: tuple, sign: int) -> None:
        days = self._data["days"]
        places = [self._data["total"]]
        if day in days or len(days) < DAYS_KEPT or day > min(days):
            places.append(days.setdefault(day, {}))
        for place in places:
            cell = place.setdefault(key, _cell())
            for name, value in zip(("in", "out", "turns"), numbers):
                cell[name] = max(cell[name] + sign * value, 0)
            cell["cost"] = max(round(cell["cost"] + sign * numbers[3], 10), 0.0)
            if not any(cell.values()):
                del place[key]

    # ---- quota book ----

    def _quota_tokens(self, row: dict) -> int:
        """Tokens of a turn the quota book has not heard of yet."""
        tokens = count(row["in"]) + count(row["out"])
        if not row.get("execution"):
            return tokens
        if row["event_kind"] in ("cli_detail", "execution"):
            return 0
        key = observation_key(row)
        before = self._quota_seen.get(key, 0)
        _remember(self._quota_seen, key, max(tokens, before))
        return max(tokens - before, 0)

    def _quota_entries(self, row: dict) -> tuple[str, str, str, list]:
        """The attempt as (time, tokens): each request at its own time, a total adds only what is unexplained."""
        with self._lock:
            name = self._attempt_snapshot(row)
            note = self._data["event_snapshots"].get(name) or {}
            rows = self._as_attempt(row, note.get("observations") or {})
        entries, totals, details = [], [], [0, 0]
        for item in rows:
            moment = parse_ts(item.get("ts")) or row["ts"]
            if item["event_kind"] == "cli_fallback":
                totals.append((moment, item))
            elif item["event_kind"] == "cli_detail" and (tokens := count(item.get("in")) + count(item.get("out"))):
                entries.append((moment, tokens))
                details[0] += count(item.get("in"))
                details[1] += count(item.get("out"))
        if totals:
            whole = 0
            for index, side in enumerate(("in", "out")):
                known = [count(item[side]) for _, item in totals if item.get(side) is not None]
                whole += sum(known) if len(known) == len(totals) else max(sum(known), details[index])
            rest = whole - sum(details)
            if rest > 0:
                entries.append((totals[0][0], rest))
            elif rest < 0:
                entries = [(min(moment for moment, _ in entries), whole)]
        return row["provider"], str(note.get("key") or row["model"]).split("|", 1)[-1], name, sorted(entries)

    # ---- the totals file ----

    def _file_stamp(self) -> tuple | None:
        try:
            stat = os.stat(self.totals_file)
        except FileNotFoundError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def _load(self) -> None:
        """Take over the file when it is not what we last saw. A file we may not read is an error, not empty."""
        stamp = self._file_stamp()
        if stamp == self._stamp:
            return
        text = ""
        if stamp:
            with open(self.totals_file, encoding="utf-8", errors="replace") as file:
                text = file.read()
        data = load_json(text)
        data = data if isinstance(data, dict) else {}
        days, notes = data.get("days"), data.get("event_snapshots")
        notes = notes if isinstance(notes, dict) else {}
        kept = {key: note for key, note in notes.items() if key.startswith((_ATTEMPT, _RUN))}
        self._stale = len(notes) - len(kept)  # what earlier versions left behind for every Team call
        self._data = {"days": {day: _cells(cells) for day, cells in days.items() if is_day(day)}
                      if isinstance(days, dict) else {},
                      "total": _cells(data.get("total")), "event_snapshots": kept}
        self._runs = {note["run"]: key for key, note in kept.items() if isinstance(note, dict) and note.get("run")}
        self._stamp = stamp

    def _save(self) -> None:
        data = self._data
        for day in sorted(data["days"])[:-DAYS_KEPT]:
            del data["days"][day]
        oldest = (self.host.today() - timedelta(days=DAYS_KEPT)).isoformat()
        for key in [key for key, note in data["event_snapshots"].items()
                    if isinstance(note, dict) and note.get("temp") and str(note.get("day")) < oldest]:
            del data["event_snapshots"][key]
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        self.totals_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.totals_file.with_name(f"usage.json.{os.getpid()}.tmp")
        try:
            temporary.write_bytes(text.encode("utf-8", "replace"))
            _replace(temporary, self.totals_file)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        self._stamp, self._stale = self._file_stamp(), 0

    def purge_stale(self) -> int:
        """Drop notes earlier versions kept for every Team call. Run it on a side thread at start."""
        try:
            with self._lock:
                self._load()
                stale = self._stale
                if stale:
                    self._save()
                return stale
        except Exception as error:
            log.warning("usage totals not cleaned: %s", type(error).__name__)
            return 0

    # ---- failed writes ----

    def note_error(self, execution: Mapping | None) -> None:
        """One turn of this run may be missing from the ledger. Other writers may report theirs too."""
        try:
            if execution:
                ids = [execution.get(name) for name in _ERROR_IDS]
                ids.append(execution.get("execution_id") or execution.get("turn_id"))
                with self._lock:
                    self._errors[tuple(str(value or "") for value in ids)] += 1
        except Exception:
            log.warning("failed write not counted")

    def errors(self, *, team_id=None, task_id=None, experiment_id=None, trial_id=None, operation_id=None,
               execution_id=None) -> int:
        """Failed writes since the server started, for whatever ids are given."""
        wanted = [None if value is None else str(value)
                  for value in (team_id, task_id, experiment_id, trial_id, operation_id, execution_id)]
        with self._lock:
            return sum(times for ids, times in self._errors.items()
                       if all(value is None or value == own for value, own in zip(wanted, ids)))

    # ---- quick reading ----

    def _days(self) -> tuple[dict, dict]:
        """Copies of (days, total); the last known numbers when the file cannot be read."""
        with self._lock:
            try:
                self._load()
            except Exception as error:
                log.warning("usage totals unreadable: %s", type(error).__name__)
            copy = lambda cells: {key: dict(cell) for key, cell in cells.items()}
            return {day: copy(cells) for day, cells in self._data["days"].items()}, copy(self._data["total"])

    def snapshot(self) -> dict:
        """{day, today, all_time} for the chat, /usage and the prompt."""
        day = self.host.today().isoformat()
        days, total = self._days()
        return {"day": day, "today": _block(days.get(day, {})), "all_time": _block(total)}

    def last_days(self, days: int = 14) -> list[dict]:
        """Oldest first, a day without use is a row of zeros."""
        known, today = self._days()[0], self.host.today()
        wanted = [(today - timedelta(days=back)).isoformat() for back in range(days - 1, -1, -1)]
        return [{"day": day, **_sum(known.get(day, {}))} for day in wanted]

    def cash_of_day(self, day: str | None = None, claude_on_key: bool = False) -> dict:
        """Money really charged on a day. A plan's `cost` is only what it would have been worth."""
        cells = self._days()[0].get(day or self.host.today().isoformat(), {})
        answer = {"cost": 0.0, "turns": 0, "plan_turns": 0}
        for key, cell in cells.items():
            provider = key.split("|", 1)[0]
            if is_metered(provider) or (claude_on_key and column_of(provider) == "claude"):
                answer["cost"] = round(answer["cost"] + cell["cost"], 8)
                answer["turns"] += cell["turns"]
            else:
                answer["plan_turns"] += cell["turns"]
        return answer


def _numbers(note: Mapping, turns: int | None = None) -> tuple:
    return (count(note.get("in")), count(note.get("out")), count(note.get("turns")) if turns is None else turns,
            amount_or_none(note.get("cost")) or 0.0)


def _remember(memory: OrderedDict, key: str, value: Any) -> None:
    memory[key] = value
    memory.move_to_end(key)
    while len(memory) > RECENT_KEPT:
        memory.popitem(last=False)


def _replace(source, target) -> None:
    """Swap the file in; Windows refuses for the moment a reader has it open."""
    for attempt in range(10):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.002)


def _sum(cells: Mapping) -> dict:
    return {"in": sum(cell["in"] for cell in cells.values()), "out": sum(cell["out"] for cell in cells.values()),
            "cost": round(sum(cell["cost"] for cell in cells.values()), 8),
            "turns": sum(cell["turns"] for cell in cells.values())}


def _block(cells: Mapping) -> dict:
    items = []
    for key, cell in cells.items():
        provider, _, model = key.partition("|")
        items.append({"provider": provider, "model": model, **cell, "cost": round(cell["cost"], 8)})
    items.sort(key=lambda item: (-(item["in"] + item["out"]), item["provider"], item["model"]))
    return {"items": items, "total": _sum(cells)}
