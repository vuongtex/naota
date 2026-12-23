"""Decide which route a voice call takes right now, and why.

Reads settings and local answers only: no network, no writes, no cache.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

# Legal values of voice.call_engine; the settings page validates against this.
CALL_ENGINES = ("auto", "chatgpt", "api", "basic")

# What Machine.live_status answers when ChatGPT Live can run here.
READY = "ready"
_BLOCKERS = ("no_cli", "old_cli", "no_login", "locked")

# Key-based providers and the model.* entry each one needs. The order is the
# preference when the owner's own provider has no key.
_PROVIDER_KEYS = {
    "gemini": "gemini_api_key",
    "openai": "openai_api_key",
    "gpt-live": "openai_api_key",
}


@dataclass(frozen=True)
class Machine:
    """Questions the rest of the app answers locally. Any of them may raise."""

    live_status: Callable[[], str]  # READY, or one of _BLOCKERS
    usable_account: Callable[[], Any]  # falsy when every account is resting or off
    chatgpt_is_main_brain: Callable[[], Any]
    has_extra_account: Callable[[], Any]
    has_fast_brain: Callable[[], Any]


def choose_route(settings: Any, machine: Machine) -> dict[str, str]:
    """Return the seven string fields that GET /voice/call serves."""
    voice, model = _group(settings, "voice"), _group(settings, "model")
    setting = _owner_choice(voice)
    # Worked out for every choice: the chat page may need it in mid-call.
    detail = _chatgpt_problem(setting, model, machine)
    provider = _pick_provider(setting, not detail, voice, model)
    engine = "chatgpt" if provider == "chatgpt" else "api" if provider else "basic"
    basic_mode = _basic_mode(voice, machine)
    return {
        "engine": engine,
        "live_provider": provider,
        "voice_mode": "live" if provider else basic_mode,
        "basic_mode": basic_mode,
        "setting": setting,
        "reason": _reason(setting, engine),
        "detail": detail,
    }


def settings_for_route(settings: Any, route: Mapping[str, str]) -> dict[str, Any]:
    """Settings for the live-call opener, naming the provider just chosen.

    Only the two levels that change are copied; everything below is shared with
    the real settings, so treat the result as read-only.
    """
    root = dict(settings) if isinstance(settings, Mapping) else {}
    root["voice"] = {**_group(settings, "voice"), "live_provider": route["live_provider"]}
    return root


def _group(settings: Any, name: str) -> Mapping[str, Any]:
    group = settings.get(name) if isinstance(settings, Mapping) else None
    return group if isinstance(group, Mapping) else {}


def _filled(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _ask(question: Callable[[], Any], if_broken: bool) -> bool:
    try:
        return bool(question())
    except Exception:  # a broken answer must never block the call
        return if_broken


def _owner_choice(voice: Mapping[str, Any]) -> str:
    choice = voice.get("call_engine")
    if choice in CALL_ENGINES:
        return choice
    # Older installs chose a live call through mode plus provider. Without
    # mode "live" the provider is only a shipped default, not a choice.
    if voice.get("mode") == "live":
        provider = voice.get("live_provider")
        if provider == "chatgpt":
            return "chatgpt"
        if provider in tuple(_PROVIDER_KEYS):
            return "api"
    return "auto"


def _chatgpt_problem(setting: str, model: Mapping[str, Any], machine: Machine) -> str:
    """The one thing to fix before ChatGPT Live works; empty when it works."""
    try:
        status = machine.live_status()
    except Exception:
        status = "no_cli"
    if status != READY:
        return status if status in _BLOCKERS else "no_cli"
    if not _ask(machine.usable_account, if_broken=True):
        return "quota"
    # A Codex session the owner never connected is used only when asked for.
    if setting == "auto" and not _connected(model, machine):
        return "no_login"
    return ""


def _connected(model: Mapping[str, Any], machine: Machine) -> bool:
    login = _group(model, "openai_oauth")
    return (
        _filled(login.get("access_token"))
        or _filled(login.get("refresh_token"))
        or _ask(machine.chatgpt_is_main_brain, if_broken=False)
        or _ask(machine.has_extra_account, if_broken=False)
    )


def _pick_provider(
    setting: str, chatgpt_works: bool, voice: Mapping[str, Any], model: Mapping[str, Any]
) -> str:
    """The live provider to call, or empty for the basic route."""
    if setting == "basic":
        return ""
    if chatgpt_works and setting != "api":
        return "chatgpt"
    usable = [name for name, key in _PROVIDER_KEYS.items() if _filled(model.get(key))]
    wanted = voice.get("live_provider")
    if wanted in usable:
        return wanted
    return usable[0] if usable else ""


def _basic_mode(voice: Mapping[str, Any], machine: Machine) -> str:
    if voice.get("mode") == "standard":
        return "standard"
    return "fast" if _ask(machine.has_fast_brain, if_broken=False) else "standard"


def _reason(setting: str, engine: str) -> str:
    if setting == "auto":
        return "auto" if engine == "chatgpt" else f"auto_{engine}"
    return "chosen" if engine == setting else "chosen_unavailable"
