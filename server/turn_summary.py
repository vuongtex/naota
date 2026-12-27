"""Adds up turns that say who ran them, without counting a CLI total and its details twice."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Mapping

from usage_common import amount_or_none, attempt_of, count, count_or_none, observation_key

_KINDS = {"provider_reported": "reported_usd", "estimated": "estimated_usd",
          "subscription_equivalent": "subscription_equivalent_usd"}


class _Entry:
    """One request or one CLI total."""
    __slots__ = ("entered", "out", "money")

    def __init__(self, entered, out, money: Mapping):
        self.entered, self.out, self.money = entered, out, money

    @property
    def known(self) -> bool:
        return self.entered is not None and self.out is not None


def _identity(row: Mapping) -> tuple[str, str]:
    """(provider as written, CLI session) of a row."""
    execution = row.get("execution") if isinstance(row.get("execution"), Mapping) else {}
    return str(row.get("provider") or ""), str(execution.get("cli_session_id") or "")


class _Attempt:
    def __init__(self):
        self.total: _Entry | None = None  # only the last CLI total speaks for the attempt
        self.requests: dict[tuple, _Entry] = {}
        self.recorded: set[str] = set()  # sessions any row names
        self.opened: set[str] = set()
        self.expected = self.errors = 0
        self.incomplete = self.mixed = False
        self.statuses: list[str] = []
        self.provider = self.session = ""  # of the row that speaks for the attempt, see `take`
        self._rank = 0

    def take(self, event: str, row: Mapping) -> None:
        kind = row.get("event_kind") or "request"
        provider, session = _identity(row)
        # The last total names provider and session, without one the last request, else the last row.
        rank = {"cli_fallback": 2, "execution": 0}.get(kind, 1)
        if rank >= self._rank:
            self.provider, self.session, self._rank = provider, session, rank
        if session:
            self.recorded.add(session)
            if row["execution"].get("cli_session_new"):
                self.opened.add(session)
        self.errors = max(self.errors, count(row.get("telemetry_errors")))
        if kind in ("execution", "cli_fallback"):
            self.statuses.append(str(row.get("status") or "unknown"))
        if kind == "execution":
            self.expected = max(self.expected, count(row.get("expected_requests")))
            self.incomplete |= row.get("usage_complete") is False
            return
        money = row.get("money") if isinstance(row.get("money"), Mapping) else {}
        entry = _Entry(count_or_none(row.get("in")), count_or_none(row.get("out")), money)
        if kind == "cli_fallback":
            self.total = entry
        elif row.get("request_id"):
            self.requests[provider, session, str(row["request_id"])] = entry
        else:
            self.requests[event,] = entry

    def take_raw(self, request: Mapping) -> None:
        """A request read from the raw log beats the recorded one, but knows no money."""
        name = request.get("request_id")
        key = (self.provider, self.session, str(name)) if name else ("raw", len(self.requests))
        entered = sum(count(request.get(part)) for part in ("input", "cache_read", "cache_create"))
        self.requests[key] = _Entry(entered, count(request.get("output")), {})


def _known_sum(values: Iterable) -> int | None:
    """Sum of what is known; None when nothing is, which is not the same as 0."""
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _settle(attempt: _Attempt) -> dict:
    """Tokens, requests and money rows of one attempt."""
    requests, total = list(attempt.requests.values()), attempt.total
    entered, out = _known_sum(entry.entered for entry in requests), _known_sum(entry.out for entry in requests)
    all_known = all(entry.known for entry in requests)
    matched, known = bool(requests), all_known
    if total:
        matched = matched and all_known and total.known and (entered, out) == (total.entered, total.out)
        known = total.known
        if total.known:
            entered, out = total.entered, total.out
        else:  # half a total: whatever is larger, side by side
            entered, out = (max((value for value in pair if value is not None), default=None)
                            for pair in ((total.entered, entered), (total.out, out)))
    missing = max(attempt.expected - len(requests), 0)
    return {
        "in": entered, "out": out, "paid": [total] if total else requests, "known": known,
        "seen": len(requests) if matched else 0, "missing": missing,
        "unresolved": (0 if matched else len(requests)) + attempt.mixed,
        "unobserved": attempt.incomplete or (not total.known if total else not requests),
        "requests_known": matched and not (attempt.mixed or missing or attempt.incomplete),
    }


def _gather(rows: Iterable[Mapping], raw_requests: Iterable[Mapping]) -> dict[tuple, _Attempt]:
    latest: dict[str, Mapping] = {}  # a corrected observation replaces its earlier version
    for index, row in enumerate(rows):
        if isinstance(row, Mapping):
            latest[observation_key(row) if row.get("event_id") or row.get("request_id") else f"#{index}"] = row
    attempts: dict[tuple, _Attempt] = defaultdict(_Attempt)
    for event, row in latest.items():
        key = attempt_of(row)
        attempts[key if key[1] else (key[0], event, key[2])].take(event, row)
    users: dict[str, list[_Attempt]] = defaultdict(list)
    recorded: dict[str, int] = defaultdict(int)
    for attempt in attempts.values():
        for session in attempt.recorded:
            recorded[session] += 1
        if attempt.session:
            users[attempt.session].append(attempt)
    raw: dict[str, list[Mapping]] = defaultdict(list)
    mixed = {session for session, times in recorded.items() if times > 1}
    for request in raw_requests:
        session = str(request.get("session_id") or "")
        if request.get("mixed"):
            mixed.add(session)
        elif session in users:
            raw[session].append(request)
    for session, owners in users.items():
        if session in mixed:  # nobody can say whose requests these are
            for attempt in owners:
                attempt.mixed = True
        elif session in owners[0].opened:
            for request in raw[session]:
                owners[0].take_raw(request)
    return attempts


def _add_money(entries: Iterable[_Entry]) -> dict:
    sums = {name: None for name in _KINDS.values()}
    unknown = plan = local = 0
    for entry in entries:
        kind, amount = entry.money.get("provenance"), amount_or_none(entry.money.get("amount"))
        plan += entry.money.get("billing_mode") == "subscription"
        local += entry.money.get("billing_mode") == "local"
        if amount is not None and entry.money.get("currency") == "USD" and kind in _KINDS:
            sums[_KINDS[kind]] = (sums[_KINDS[kind]] or 0) + amount
        elif kind != "local":
            unknown += 1
    return {"currency": "USD", **{name: None if value is None else round(value, 8) for name, value in sums.items()},
            "unknown_requests": unknown, "subscription_requests": plan, "local_requests": local}


def summarize_turns(rows: Iterable[Mapping], raw_requests: Iterable[Mapping] = (), telemetry_errors: int = 0) -> dict:
    """One answer for a group of ledger rows. `raw_requests` may be a one-pass iterator."""
    attempts = _gather(rows, raw_requests)
    parts = [_settle(attempt) for attempt in attempts.values()]
    money = _add_money(entry for part in parts for entry in part["paid"])
    errors = max(count(telemetry_errors), sum(attempt.errors for attempt in attempts.values()))
    unobserved, unresolved, missing = (sum(part[name] for part in parts)
                                       for name in ("unobserved", "unresolved", "missing"))
    requests_complete = bool(parts) and not errors and all(part["requests_known"] for part in parts)
    tokens_complete = (bool(parts) and all(part["known"] for part in parts)
                       and not (unobserved or missing or unresolved or errors))
    money_complete = bool(parts) and not (unobserved or missing or errors or money["unknown_requests"])
    observed = tokens_complete and requests_complete and not money["unknown_requests"]
    statuses: dict[str, int] = defaultdict(int)
    for attempt in attempts.values():
        for status in attempt.statuses:
            statuses[status] += 1
    return {
        "attempts": len(parts),
        "requests": sum(part["seen"] for part in parts) if requests_complete else None,
        "tokens_in": _known_sum(part["in"] for part in parts), "tokens_out": _known_sum(part["out"] for part in parts),
        "money": money,
        "coverage": {
            "status": "unknown" if not parts else "observed" if observed else "partial",
            "observed_requests": sum(part["seen"] for part in parts), "unobserved_attempts": unobserved,
            "unresolved_events": unresolved, "missing_requests": missing, "telemetry_errors": errors,
            "tokens_complete": tokens_complete, "money_complete": money_complete,
            "requests_complete": requests_complete,
            "scope": "instrumented_executions", "cli_detail": "linked_and_reconciled_only"},
        "statuses": dict(statuses), "cost_behavior": "observe_only",
    }
