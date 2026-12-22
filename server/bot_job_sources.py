"""Hands bot_jobs.py what it needs from the rest of the app.

bot_jobs.py works out which chatbot placed which reminder, loop or board job, and knows nothing
about where those are kept. Each reader here fetches one kind for one brain. A reader that cannot
read raises instead of returning an empty list: empty means "this brain has none", and bot_jobs
would then drop what it remembers about them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import bot_jobs


def bots_with_a_brain(list_bots: Callable[[], Any]) -> list[dict]:
    """The bots that say which brain they live in. One that names none belongs to no page."""
    found = []
    for bot in list_bots() or []:
        if isinstance(bot, dict) and isinstance(bot.get('brain'), str) and bot['brain'].strip():
            found.append(bot)
    return found


def saved_reminders(folder: Any) -> list:
    """Every reminder kept in a brain folder; a brain that never had one gives []."""
    try:
        text = Path(folder, 'Naota', 'reminders.json').read_text(encoding='utf-8')
    except FileNotFoundError:
        return []
    kept = json.loads(text)
    if not isinstance(kept, dict):
        raise ValueError('reminders.json does not hold an object')
    rows = kept.get('reminders') or []
    if not isinstance(rows, list):
        raise ValueError('reminders.json has no list of reminders')
    return rows


def board_jobs(board: Any, folder: Any) -> list:
    """The board jobs of a brain, team work left out. The board files them under the resolved path."""
    return board.mirror_tasks(str(Path(folder).resolve()))


def reply_turns(log_file: Callable[[str], Any], read_log: Callable[[str], Any], bot_id: str) -> list:
    """The turns a bot logged. A log that exists but cannot be opened raises; `read_log` alone
    would report it as empty."""
    try:
        with open(log_file(bot_id), 'rb'):
            pass
    except FileNotFoundError:
        return []
    return read_log(bot_id) or []


def connect(
    app: Any,
    *,
    brain_folder: Callable[[str], Any],
    list_bots: Callable[[], Any],
    log_file: Callable[[str], Any],
    read_log: Callable[[str], Any],
    board: Callable[[], Any],
    loops: Callable[[str], Any],
    owner_tz: Callable[[], Any],
) -> bot_jobs.BotJobs:
    """Build the one BotJobs of the app and serve GET /tasks/bots from it."""
    jobs = bot_jobs.BotJobs(
        bot_jobs.Sources(
            folder=brain_folder,
            bots=lambda: bots_with_a_brain(list_bots),
            bot_log=lambda bot_id: reply_turns(log_file, read_log, bot_id),
            reminders=lambda brain: saved_reminders(brain_folder(brain)),
            tasks=lambda brain: board_jobs(board(), brain_folder(brain)),
            loops=lambda brain: loops(brain_folder(brain)) or [],
            owner_tz=owner_tz,
        )
    )
    app.include_router(bot_jobs.make_router(jobs))
    return jobs
