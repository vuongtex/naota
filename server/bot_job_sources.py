"""Hands bot_jobs.py what it needs from the rest of the app.

bot_jobs.py works out which chatbot placed which reminder, loop or board job, and knows nothing
about where those are kept. Each reader here fetches one kind for one brain. A reader that cannot
read raises instead of returning an empty list: empty means "this brain has none", and bot_jobs
would then drop what it remembers about them.
"""

from __future__ import annotations

import json
import threading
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


# What bot_jobs.py reads of a board job (its hand-over note lists exactly these).
_JOB_FIELDS = ('id', 'created_by', 'chat_id', 'created_at')


class BoardMemory:
    """The board jobs of each brain, read again only after that board changed.

    The Tasks page asks on every refresh, and a full read builds every job of the board (up to
    the board's own ceiling of 5000) with its text and result. The board's cheap fingerprint
    changes whenever a job is added, removed or edited, so while it stands still the rows kept
    from the last read are the answer. Only the four fields above are kept. The fingerprint is
    taken BEFORE the read: a job added in between makes the next call read again.
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._kept: dict[str, tuple] = {}  # resolved brain folder -> (board, fingerprint, rows)

    def jobs(self, board: Any, folder: Any) -> list:
        root = str(Path(folder).resolve())
        mark = board.board_rev(root)
        with self._guard:
            held = self._kept.get(root)
        if held is not None and held[0] is board and held[1] == mark:
            return [dict(row) for row in held[2]]
        rows = [{name: job.get(name) for name in _JOB_FIELDS} for job in board_jobs(board, root)]
        with self._guard:
            self._kept[root] = (board, mark, rows)
        return [dict(row) for row in rows]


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
    board_memory = BoardMemory()
    jobs = bot_jobs.BotJobs(
        bot_jobs.Sources(
            folder=brain_folder,
            bots=lambda: bots_with_a_brain(list_bots),
            bot_log=lambda bot_id: reply_turns(log_file, read_log, bot_id),
            reminders=lambda brain: saved_reminders(brain_folder(brain)),
            tasks=lambda brain: board_memory.jobs(board(), brain_folder(brain)),
            loops=lambda brain: loops(brain_folder(brain)) or [],
            owner_tz=owner_tz,
        )
    )
    app.include_router(bot_jobs.make_router(jobs))
    return jobs
