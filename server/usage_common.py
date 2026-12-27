"""Shared ground of the usage group: what the app hands in, providers, time, identities."""
from __future__ import annotations

import calendar
import hashlib
import json
import math
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

COUNT_LINES = "lines"  # every log line is a turn, as earlier versions counted
COUNT_CALLS = "calls"  # every model call is a turn

_COLUMNS = {
    "antigravity-cli": ("agy", "antigravity-cli"),
    "api": ("anthropic", "anthropic-api", "anthropic-compat", "deepseek", "gemini", "groq", "oauth",
            "ollama", "openai", "openai-compat", "openrouter"),
    "claude": ("anthropic-cli", "claude", "cli"),
    "codex": ("chatgpt", "codex", "openai-oauth"),
    "grok-cli": ("grok", "grok-cli", "grok_cli"),
    "local": ("ollama-local",),
}
_COLUMN_OF = {name: column for column, names in _COLUMNS.items() for name in names}
METERED = frozenset(_COLUMNS["api"]) - {"oauth", "ollama"}

# Largest token count believed. JavaScript and SQLite both hold it exactly.
MAX_COUNT = 2 ** 53


def column_of(provider: Any) -> str | None:
    return _COLUMN_OF.get(str(provider or "").strip().lower())


def is_metered(provider: Any) -> bool:
    return str(provider or "").strip().lower() in METERED


def count(value: Any) -> int:
    """A non negative integer; anything unreadable is 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if isinstance(value, float) and not math.isfinite(value):
        return 0
    return min(max(int(value), 0), MAX_COUNT)


def count_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return count(value)


def amount_or_none(value: Any) -> float | None:
    """A usable amount of money: finite and not negative."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


def short_tokens(tokens: int) -> str:
    """1.5M, 35k: one decimal below ten units, none above."""
    for size, unit in ((10 ** 9, "B"), (10 ** 6, "M"), (10 ** 3, "k")):
        if tokens >= size * 0.9995:  # would round up to a full unit
            value = tokens / size
            return f"{value:.1f}{unit}" if value < 9.95 else f"{value:.0f}{unit}"
    return str(int(tokens))


# ---- time ------------------------------------------------------------------

_ISO = re.compile(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)(:\d\d)?(\.\d+)?\s*(Z|[+-]\d\d:?\d\d)?$", re.I)
_DAY = re.compile(r"\d{4}-\d\d-\d\d$")


def parse_ts(value: Any) -> float | None:
    """Seconds since 1970 from a number or an ISO text; a text without a zone is UTC."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if abs(value) < 1e12 else None
    match = _ISO.match(value.strip()) if isinstance(value, str) else None
    if not match:
        return None
    day, minute, second, fraction, zone = match.groups()
    zone = "+00:00" if not zone or zone in "Zz" else zone
    if len(zone) == 5:
        zone = zone[:3] + ":" + zone[3:]
    try:
        stamp = datetime.fromisoformat(f"{day}T{minute}{second or ':00'}{zone}").timestamp()
    except (ValueError, OverflowError):
        return None
    return stamp + float(fraction or 0)


def is_day(value: Any) -> bool:
    if not isinstance(value, str) or not _DAY.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


class UnknownPeriod(ValueError):
    pass


PERIODS = ("today", "yesterday", "this_week", "last_week", "this_month", "last_month",
           "last_3_months", "this_year")


@dataclass(frozen=True)
class Span:
    start: date
    end: date
    prev_start: date
    prev_end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def prev_days(self) -> int:
        return (self.prev_end - self.prev_start).days + 1


def month_end(day: date) -> date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def span_of(period: str, today: date) -> Span:
    day = timedelta(days=1)
    monday = today - timedelta(days=today.weekday())
    first = today.replace(day=1)
    before = first - day  # last day of the previous month
    if period == "today":
        return Span(today, today, today - day, today - day)
    if period == "yesterday":
        return Span(today - day, today - day, today - 2 * day, today - 2 * day)
    if period in ("this_week", "last_week"):
        start, end = (monday, today) if period == "this_week" else (monday - 7 * day, monday - day)
        return Span(start, end, start - 7 * day, end - 7 * day)
    if period == "this_month":
        return Span(first, today, before.replace(day=1), before.replace(day=min(today.day, before.day)))
    if period == "last_month":
        older = before.replace(day=1) - day
        return Span(before.replace(day=1), before, older.replace(day=1), older)
    if period == "last_3_months":
        start = today - 89 * day
        return Span(start, today, start - 90 * day, start - day)
    if period == "this_year":
        last = today.year - 1
        same = min(today.day, calendar.monthrange(last, today.month)[1])
        return Span(date(today.year, 1, 1), today, date(last, 1, 1), date(last, today.month, same))
    raise UnknownPeriod(str(period)[:40])


# ---- who ran a turn --------------------------------------------------------

def run_of(execution: Mapping) -> Any:
    return execution.get("execution_id") or execution.get("turn_id") or None


def observation_key(row: Mapping) -> str:
    """Identity of one observation. Stored on customers' machines: never change it."""
    execution = row.get("execution")
    execution = execution if isinstance(execution, Mapping) else {}
    parts = [row.get("provider"), row.get("source_id") or row.get("provider"), run_of(execution),
             execution.get("attempt"), row.get("event_id") or row.get("request_id")]
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


def attempt_of(row: Mapping) -> tuple:
    """(owner, run, attempt): the unit whose requests and totals describe the same work."""
    execution = row.get("execution")
    execution = execution if isinstance(execution, Mapping) else {}
    owner = execution.get("experiment_id") or execution.get("team_id") or ""
    return str(owner), str(run_of(execution) or row.get("event_id") or ""), str(execution.get("attempt") or "")


# ---- what the app hands in ---------------------------------------------------

@dataclass
class UsageHost:
    """Everything the group needs from the rest of the app. Callables are asked at every use."""
    state_dir: Path
    pricing_file: Path
    clean_execution: Callable[[Any], dict | None]
    count_mode: str = COUNT_LINES
    clock: Callable[[], float] = time.time
    timezone: Callable[[], tzinfo | None] = lambda: None  # None: the machine's own zone
    pick: Callable[[str, str], str] = lambda vi, en: vi
    # Counting
    session_brains: Callable[[], Mapping[str, str]] = dict
    extra_insight: Callable[[str], dict | None] = lambda period: None
    # Turn ledger
    current_execution: Callable[[], dict | None] = lambda: None
    quota_add: Callable[[str, str, int], Any] = lambda provider, model, tokens: None
    quota_replace: Callable[[str, str, str, list], Any] = lambda provider, model, attempt, entries: None
    # Money page
    read_settings: Callable[[], Mapping] = dict             # the "model" group
    write_settings: Callable[[dict], Any] = lambda patch: None  # merge into the "model" group
    level_costs: Callable[[str], Mapping] = lambda brain: {}
    current_level: Callable[[], str] = lambda: "off"
    level_names: Callable[[], Mapping[str, str]] = dict
    main_price: Callable[[], tuple[float, str]] = lambda: (0.0, "mac_dinh")
    engine_info: Callable[[], Mapping] = dict
    openrouter_balance: Callable[[], Mapping | None] = lambda: None
    phone_channel: Callable[[], tuple[bool, str]] = lambda: (True, "")
    notify: Callable[..., Any] = lambda text, *, kind, source, level, to=None: None

    def __post_init__(self):
        self.state_dir = Path(self.state_dir)
        self.pricing_file = Path(self.pricing_file)
        if self.count_mode not in (COUNT_LINES, COUNT_CALLS):
            raise ValueError("count_mode must be 'lines' or 'calls'")

    @property
    def ledger_file(self) -> Path:
        return self.state_dir / "usage-events.jsonl"

    def local(self, ts: float) -> datetime:
        zone = self.timezone()
        moment = datetime.fromtimestamp(ts, zone or timezone.utc)
        return moment if zone else moment.astimezone()

    def now(self) -> datetime:
        return self.local(self.clock())

    def today(self) -> date:
        return self.now().date()

    def hour_reader(self) -> Callable[[float], tuple[str, str] | None]:
        """ts -> (day, hour) in the owner's zone, fast enough for millions of lines."""
        memo: dict[int, tuple[str, str] | None] = {}

        def read(ts: float) -> tuple[str, str] | None:
            quarter = int(ts // 900)  # zone offsets are whole quarters of an hour
            if quarter not in memo:
                try:
                    hour = self.local(ts).strftime("%Y-%m-%dT%H")
                    memo[quarter] = (hour[:10], hour) if len(hour) == 13 else None
                except (ValueError, OverflowError, OSError):
                    memo[quarter] = None
            return memo[quarter]
        return read


def load_json(text: Any) -> Any:
    """Parsed JSON, or None for anything broken (deep nesting included)."""
    try:
        return json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None


def load_object(text: Any) -> dict:
    value = load_json(text)
    return value if isinstance(value, dict) else {}


def chunks(items: Iterable, size: int = 500):
    """Lists small enough for SQLite's oldest limit of 999 variables."""
    batch: list = []
    for item in items:
        batch.append(item)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch
