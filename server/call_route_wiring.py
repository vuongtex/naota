"""Joins the call path chooser (`call_route`, which knows nothing of the app) to the app.

It answers the chooser's questions from the Codex command line, the ChatGPT accounts, the usage
order and the voice brains. The mic button, the Voice card, a Live call and "hear this voice" all
ask here.
"""

from __future__ import annotations

from typing import Any, Optional

import call_route
import codex_realtime
import plan_accounts
import routing_book
import voice_brain

_CHATGPT = 'openai-oauth'


def _machine(settings: dict) -> call_route.Machine:
    model = settings.get('model') or {}

    def live_status() -> str:
        usable, why_not = codex_realtime.realtime_available(settings)
        return call_route.READY if usable else why_not

    return call_route.Machine(
        live_status=live_status,
        usable_account=lambda: plan_accounts.pick(model, _CHATGPT),
        chatgpt_is_main_brain=lambda: routing_book.head(model) == _CHATGPT,
        has_extra_account=lambda: plan_accounts.has_extra(model, _CHATGPT),
        has_fast_brain=lambda: bool(voice_brain.config_from_settings(settings).get('provider')),
    )


def current(settings: Optional[dict]) -> dict[str, str]:
    """The path a call takes right now, asked afresh each time: accounts come and go."""
    settings = settings or {}
    return call_route.choose_route(settings, _machine(settings))


def live_settings(settings: Optional[dict], call: dict[str, str]) -> dict[str, Any]:
    """The settings to open a Live call with, for the path `current` gave. Read only."""
    return call_route.settings_for_route(settings, call)
