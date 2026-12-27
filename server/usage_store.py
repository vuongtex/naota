"""The app's door to the turn ledger: which folder it lives in and who may ask it what.

Every engine records its turns through `record`, screens read `summary`, `daily` and `billed_day`.
The work is done by usage_ledger.TurnLedger; this module binds it to the app (state folder, time zone,
language, quota book) and hands out the UsageService the usage page is built on.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

import localefmt
import quota_scheduler
import session_brain
import turn_context
from config import STATE_DIR
from usage_ledger import _block, _cells
from usage_common import UsageHost
from usage_service import UsageService

# The totals file. Its folder decides where the ledger, the index and the marks are read and written,
# so a test moves the whole group by pointing this at a temporary folder.
_PATH = STATE_DIR / "usage.json"
_PRICING = Path(__file__).with_name("usage_pricing.json")

# Answers only main.py can give (settings, prices, notifications): usage_glue.wire fills them in.
# Asked at every use, so the order in which modules load does not matter.
hooks: dict = {}
_LATE = ("extra_insight", "read_settings", "write_settings", "level_costs", "current_level", "level_names",
         "main_price", "engine_info", "openrouter_balance", "phone_channel", "notify")

_services: dict[Path, UsageService] = {}
_services_lock = threading.Lock()


def _late(name: str):
    fallback = UsageHost.__dataclass_fields__[name].default
    return lambda *args, **kwargs: hooks.get(name, fallback)(*args, **kwargs)


def _host(folder: Path) -> UsageHost:
    # count_mode stays at its default: customers keep the numbers they had before this version.
    return UsageHost(
        state_dir=folder, pricing_file=_PRICING,
        clean_execution=lambda raw: turn_context.execution_metadata(raw),
        clock=lambda: time.time(), timezone=lambda: localefmt.tz(), pick=lambda vi, en: localefmt.chu(vi, en),
        session_brains=lambda: session_brain.mapping(),
        current_execution=lambda: (turn_context.current() or {}).get("execution"),
        quota_add=lambda provider, model, tokens: quota_scheduler.observe(provider, model, tokens),
        quota_replace=lambda provider, model, attempt, points:
            quota_scheduler.observe_snapshot(provider, model, attempt, points),
        **{name: _late(name) for name in _LATE})


def service() -> UsageService:
    """The usage group of the current state folder."""
    folder = Path(_PATH).parent
    with _services_lock:
        if folder not in _services:
            _services[folder] = UsageService(_host(folder))
        return _services[folder]


# ---- writing ----

def record(provider, model, tin=0, tout=0, cost=None, *, cache_read=0, cache_create=0, **about) -> None:
    """Add one model turn. Unknown token counts are None, unlike 0; see TurnLedger.record."""
    service().ledger.record(provider, model, tin, tout, cost, cache_read=cache_read, cache_create=cache_create,
                            **about)


def note_telemetry_error(execution=None) -> None:
    """One turn of this run (the running one when not given) may be missing from the ledger."""
    service().ledger.note_error(execution or (turn_context.current() or {}).get("execution"))


def compact() -> int:
    """Drop what earlier versions kept for every Team call; run once at start, on a side thread."""
    return service().ledger.purge_stale()


# ---- reading ----

def telemetry_errors(team_id, task_id=None, execution_id=None) -> int:
    return service().ledger.errors(team_id=team_id, task_id=task_id, execution_id=execution_id)


def improvement_telemetry_errors(experiment_id, trial_id=None, execution_id=None) -> int:
    """Failed writes of trials; those of operations are asked for by operation."""
    return service().ledger.errors(experiment_id=experiment_id, trial_id=trial_id, operation_id="",
                                   execution_id=execution_id)


def operation_telemetry_errors(experiment_id, operation_id, execution_id=None) -> int:
    return service().ledger.errors(experiment_id=experiment_id, operation_id=operation_id,
                                   execution_id=execution_id)


def team_runs(team_id, task_id=None) -> tuple[list, list]:
    """(ledger rows, requests from the raw logs) of a Team, ready for turn_summary.summarize_turns."""
    found = service().runs.team(team_id, task_id)
    return found["rows"], found["raw_requests"]


def experiment_runs(experiment_id, trial_id=None, *, operation_id=None) -> tuple[list, list]:
    """The same for an improvement experiment, one of its trials or one of its operations."""
    found = service().runs.experiment(experiment_id, trial_id, operation_id)
    return found["rows"], found["raw_requests"]


def _today() -> str:
    return service().host.today().isoformat()


def _load() -> dict:
    """The running totals as {"days", "total"}."""
    days, total = service().ledger._days()
    return {"days": days, "total": total}


def _rollup(bucket: dict) -> dict:
    """{"provider|model": numbers} as rows, heaviest first, and their total."""
    return _block(_cells(bucket))


def summary() -> dict:
    return service().ledger.snapshot()


def daily(days: int = 14) -> list[dict]:
    return service().ledger.last_days(days)


def billed_day(day: str, claude_on_api_key: bool = False) -> dict:
    """Money really charged on a day. `turns` counts every turn, `plan_turns` those without a charge."""
    found = service().ledger.cash_of_day(day, claude_on_api_key)
    return {"cost": round(found["cost"], 4), "turns": found["turns"] + found["plan_turns"],
            "plan_turns": found["plan_turns"]}
