"""The limits of a team: the table every part of the server reads, and its checks."""
import json
import math

from team_texts import TeamError

# The largest whole number a browser reads back unchanged from JSON.
MAX_SAFE = 2 ** 53 - 1

# name: (default, may be unlimited, ceiling)
CAPS = {
    "auto_jobs": (5, False, 50),
    "busy_wait_s": (1800, False, MAX_SAFE),
    "help_depth": (2, True, MAX_SAFE),
    "judge_daily": (40, True, MAX_SAFE),
    "judge_off_batch": (1, False, 1),
    "mentions": (3, False, MAX_SAFE),
    "react_k": (2, False, 8),
    "reply_parallel": (1, False, 1),
    "task_steps": (8, True, MAX_SAFE),
    "task_turns": (12, True, MAX_SAFE),
    "volunteer_k": (1, False, 5),
}
FIXED = {"daily_turns": None, "running_jobs": None, "no_progress": 2}
IGNORED = ("daily_turns",)  # old pages still send it
FRACTIONAL = ("busy_wait_s",)
NEW_TEAM = {"task_turns": None, "task_steps": None}


def clean_value(name, raw):
    if name not in CAPS:
        raise TeamError("caps.unknown", name=str(name)[:80])
    _default, unlimited, ceiling = CAPS[name]
    if raw is None or (isinstance(raw, dict) and raw.get("unlimited") is True):
        if unlimited:
            return None
        raise TeamError("caps.no_unlimited", name=name)
    number = None
    if isinstance(raw, (int, float, str)) and not isinstance(raw, bool):
        try:
            number = float(raw)
        except (ValueError, OverflowError):
            number = None
    if number is None or not math.isfinite(number):
        raise TeamError("caps.not_number", name=name)
    value = number if name in FRACTIONAL and number != int(number) else int(number)
    if number < 0 or value > ceiling:
        raise TeamError("caps.range", name=name, top=ceiling)
    return value


def clean(raw):
    """Checked values of the limits that were sent; raises before anything is stored."""
    if not isinstance(raw, dict):
        raise TeamError("caps.not_object")
    return {name: clean_value(name, value) for name, value in raw.items()
            if name not in IGNORED}


def stored(text):
    """The saved limits of a row; a damaged value counts as never saved."""
    try:
        data = json.loads(text or "{}")
    except (TypeError, ValueError):
        return {}
    good = {}
    for name, value in (data.items() if isinstance(data, dict) else ()):
        try:
            good[name] = clean_value(name, value)
        except TeamError:
            pass
    return good


def effective(saved):
    """Every limit as it applies now."""
    return {**{name: spec[0] for name, spec in CAPS.items()}, **saved, **FIXED}
