"""Connects the usage group (usage_service.py) to main.py: its hooks, its addresses, its background check."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter

import config as cfgmod
import usage_store
from routes.usage import build_usage_router

_ANSWER_WAIT = 120  # seconds a side thread waits for the server loop

# Names the addresses are listed under in route_table.json.
_COUNTING = {"/usage/summary": "usage_summary", "/usage/insights": "usage_insights", "/usage/refresh": "usage_refresh"}
_MONEY = {"/usage/tong-quan": "usage_tong_quan", "/usage/ngan-sach": "usage_ngan_sach",
          "/usage/bao-cao": "usage_bao_cao"}
_HOURS = {"/usage/theo-gio": "usage_theo_gio"}


@dataclass
class UsageGlueDeps:
    """What main.py knows. Looked up at every call, so a test swapping main.<name> still counts."""
    main_loop: Callable[[], Any]                 # the server's running loop, or None
    tool_output_insight: Callable[[], dict | None]
    estimate_savings: Callable[[str], Any]       # async
    openrouter_credits: Callable[[dict], Any]    # async
    current_preset: Callable[[dict], str]
    presets: Callable[[], dict]
    main_model_name: Callable[[dict], str]
    input_price: Callable[[str, dict], tuple]
    engine_view: Callable[[dict], dict]
    channel_gap: Callable[[], tuple]
    notify_owner: Callable[..., Any]             # async


def _model_settings() -> dict:
    return cfgmod.read_settings().get("model") or {}


def _runtime_settings() -> dict:
    return cfgmod.read_settings().get("context_runtime") or {}


def _run(deps: UsageGlueDeps, coroutine):
    """Run a coroutine from a side thread: on the server's loop when it runs, else on one of its own."""
    loop = deps.main_loop()
    if loop is None or not loop.is_running():
        return asyncio.run(coroutine)
    return asyncio.run_coroutine_threadsafe(coroutine, loop).result(_ANSWER_WAIT)


def wire(deps: UsageGlueDeps) -> None:
    def notify(text, *, kind, source, level, to=None):
        _run(deps, deps.notify_owner(to or "", text, kind=kind, source=source, level=level))

    usage_store.hooks.update(
        extra_insight=lambda period: deps.tool_output_insight(),
        read_settings=_model_settings,
        write_settings=lambda patch: cfgmod.update_settings({"model": patch}),
        level_costs=lambda brain: _run(deps, deps.estimate_savings(brain)),
        current_level=lambda: deps.current_preset(_runtime_settings()),
        level_names=lambda: {level: row.get("nhan") for level, row in deps.presets().items()},
        main_price=lambda: deps.input_price(deps.main_model_name(_model_settings()), _model_settings()),
        engine_info=lambda: deps.engine_view(_runtime_settings()),
        openrouter_balance=lambda: _run(deps, deps.openrouter_credits(_model_settings())),
        phone_channel=lambda: deps.channel_gap(),
        notify=notify)


# ---- addresses: mounted in three places, as route_table.json lists them ----

def _part(names: dict[str, str]) -> APIRouter:
    router = APIRouter()
    addresses = {route.path: route for route in build_usage_router(usage_store.service()).routes}
    for path, name in names.items():
        router.add_api_route(path, addresses[path].endpoint, methods=list(addresses[path].methods), name=name)
    return router


def mount_counting(app) -> None:
    app.include_router(_part(_COUNTING))


def mount_money(app) -> None:
    app.include_router(_part(_MONEY))


def mount_hours(app) -> None:
    for route in _part(_HOURS).routes:
        app.add_api_route(route.path, route.endpoint, methods=list(route.methods), name=route.name)


# ---- work done off the page ----

async def scan() -> dict:
    """Bring the numbers up to date; a scan already running is shared, not repeated."""
    return await asyncio.to_thread(usage_store.service().scanner.refresh)


async def check_budget(tell: bool = True) -> dict:
    return await asyncio.to_thread(usage_store.service().money.check_budget, tell) or {}


async def weekly_report() -> bool:
    return await asyncio.to_thread(usage_store.service().letter.send_if_due)


def paid_work_on_hold() -> bool:
    """True once the monthly cap is spent and the owner asked for the brake. Reads memory only."""
    return bool(usage_store.service().money.brake()["bat"])


def note_change(kind: str, before, after, label: str) -> None:
    """Remember a switch of saving level ("muc") or model ("model") for the charts of the page."""
    usage_store.service().marks.add(kind, before, after, label)
