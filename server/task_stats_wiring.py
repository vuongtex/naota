"""Connects the Tasks page statistics (task_stats.py, work_log.py) to the app's own stores.

task_stats.py imports nothing of the app; this file builds its `Ports` from the My Tasks store,
the task board, the reminder file and the chatbot report, and declares the two addresses:

    GET  /tasks/stats?brain&from=YYYY-MM-DD&to=YYYY-MM-DD
    POST /tasks/stats/minutes {brain, minutes: {kind: n}}

The reader's language is not decided here either: main.py hands in `pick(vi, en)`.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from fastapi import APIRouter, Body, Query

import brain_turn
import my_tasks as my_tasks_mod
import task_stats

DEFAULT_BRAIN = 'brain'
# A board stop of one of these kinds waits for the owner; any other stop is a failure.
_WAITS_FOR_OWNER = ('needs_input', 'capability', 'acceptance_failed')
# The stop event and the question it asks are stored a moment apart.
_QUESTION_GAP_S = 5
# TODO(bang-viec): the board has no public "events of a span" read yet, so this file asks the
# database itself, under the board's own lock. Replace when that unit offers the read.
_BOARD_EVENTS_SQL = (
    'SELECT e.created_at AS at, e.event_type AS what, e.metadata_json AS meta, t.id AS id, '
    't.title AS title, t.status AS state, t.block_kind AS block_kind, t.idempotency_key AS key '
    'FROM task_events e JOIN tasks t ON t.id = e.task_id '
    "WHERE t.brain_root = ? AND COALESCE(t.lane, '') <> 'team' "
    'AND e.created_at >= ? AND e.created_at < ? '
    "AND e.event_type IN ('completed', 'blocked', 'retry_scheduled')"
)
# The event loop serving the request, for the one write that needs the My Tasks lock.
_serving_loop: contextvars.ContextVar = contextvars.ContextVar('task_stats_serving_loop', default=None)


def _json_object(raw) -> dict:
    try:
        found = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _board_status(row: dict, meta: dict) -> str:
    if row['what'] == 'completed':
        return 'ok'
    if row['what'] == 'retry_scheduled':
        return 'retry'
    questions = [entry for entry in (meta.get('qa') or []) if isinstance(entry, dict)]
    just_asked = bool(questions) and (
        abs(float(questions[-1].get('asked_at') or 0) - float(row['at'])) < _QUESTION_GAP_S
    )
    waiting = row['state'] == 'blocked' and row['block_kind'] in _WAITS_FOR_OWNER
    return 'ask' if just_asked or waiting else 'fail'


def _agent_of_key(key) -> str:
    parts = str(key or '').split(':')  # "agent:<agent key>:<slug>:<nonce>"
    return parts[2] if len(parts) >= 3 and parts[0] == 'agent' else ''


def _iso_day(text) -> Optional[date]:
    try:
        return date.fromisoformat(text) if isinstance(text, str) and len(text) == 10 else None
    except ValueError:
        return None


class TaskStatsWiring:
    def __init__(
        self,
        *,
        brain_folder: Callable[[str], Any],
        my_tasks: Callable[[], Any],
        board: Optional[Callable[[], Any]] = None,
        agent_names: Optional[Callable[[str], dict]] = None,
        who_set: Optional[Callable[[str], dict]] = None,
        tz: Optional[Callable[[], Any]] = None,
        pick: Optional[Callable[[str, str], str]] = None,
        now: Callable[[], float] = time.time,
    ):
        self._brain_folder = brain_folder
        self._my_tasks = my_tasks
        self._board = board
        self._tz = tz
        self._pick = pick
        self._now = now
        self.ports = task_stats.Ports(
            brain_dir=self.root_of,
            read_store=lambda brain: self._my_tasks().load(brain),
            edit_store=self._edit_store,
            repeat_days=self._repeat_days,
            streak=self._streak,
            task_tags=my_tasks_mod.task_tags,
            board_events=self._board_events,
            board_done_total=self._board_done_total,
            reminders=self._reminders,
            agent_names=agent_names or (lambda brain: {}),
            who_set=who_set or (lambda brain: {'ok': True, 'bots': [], 'jobs': {}}),
            tz=self._zone,
            now=now,
        )
        self.router = APIRouter()
        self._add_routes(self.router)

    # ---- what task_stats asks for ----

    def root_of(self, brain: str) -> str:
        return str(Path(self._brain_folder(brain)).resolve())

    def _zone(self):
        return self._tz() if self._tz else None

    def _today(self) -> date:
        return datetime.fromtimestamp(self._now(), self._zone()).date()

    def _edit_store(self, brain: str, change: Callable[[dict], None]) -> None:
        feature = self._my_tasks()

        async def under_the_store_lock():
            async with feature._io:
                store = feature.load(brain)
                change(store)
                feature.save(brain, store)

        loop = _serving_loop.get()
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(under_the_store_lock(), loop).result()
        else:  # called outside a request (a script, a test): nobody else holds the lock
            asyncio.run(under_the_store_lock())

    def _repeat_days(self, task: dict, first: date, last: date) -> Iterable[date]:
        habit = task.get('habit') if isinstance(task.get('habit'), dict) else {}
        fallback = first if task.get('kind') == 'appt' else self._today()
        anchor = task.get('date') or habit.get('start') or fallback.isoformat()
        day = first
        while day <= last:
            if my_tasks_mod.occurs_on(task.get('repeat'), anchor, day.isoformat()):
                yield day
            day += timedelta(days=1)

    def _streak(self, task: dict, _day: date) -> tuple:
        # The habit card shows the streak as it stands today, whichever period is open.
        state = my_tasks_mod.habit_state(task, self._today().isoformat())
        return state['cur'], state['frozen']

    def _board_events(self, brain: str, start: float, end: float) -> list:
        store = self._board() if self._board else None
        if store is None:
            return []
        with store._lock:
            cursor = store._db.execute(_BOARD_EVENTS_SQL, (self.root_of(brain), start, end))
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        events = []
        for row in rows:
            meta = _json_object(row['meta'])
            agent = meta.get('agent') if isinstance(meta.get('agent'), dict) else {}
            events.append(
                {
                    'ts': float(row['at']),
                    'status': _board_status(row, meta),
                    'id': row['id'],
                    'title': row['title'] or '',
                    'seconds': float(meta.get('run_seconds') or 0),
                    'agent': agent.get('slug') or _agent_of_key(row['key']),
                    'agent_name': agent.get('name') or '',
                }
            )
        return events

    def _board_done_total(self, brain: str) -> int:
        store = self._board() if self._board else None
        return store.done_event_count(self.root_of(brain)) if store is not None else 0

    def _reminders(self, brain: str) -> dict:
        try:
            text = (Path(self.root_of(brain)) / 'Naota' / 'reminders.json').read_text(encoding='utf-8')
        except FileNotFoundError:
            return {}
        found = json.loads(text)
        return found if isinstance(found, dict) else {'reminders': found}

    # ---- answers ----

    def span(self, first: str = '', last: str = '') -> tuple:
        """The two days to ask for. One end alone is completed the way callers have relied on:
        only an end means the week closing on it, only a start runs up to today, and two ends
        given the wrong way round are swapped."""
        start, end = _iso_day(first), _iso_day(last)
        if start and end and start > end:
            start, end = end, start
        elif end and not start:
            start = end - timedelta(days=task_stats.DEFAULT_DAYS - 1)
        elif start and not end:
            end = max(start, self._today())
        if not (start and end):
            return None, None
        return start.isoformat(), end.isoformat()

    def compute(self, brain: str, first: str = '', last: str = '') -> dict:
        """The whole answer of GET /tasks/stats. Blocking: call it off the event loop."""
        start, end = self.span(first, last)
        return task_stats.compute_stats(self.ports, brain or DEFAULT_BRAIN, start, end, self._pick)

    def save_minutes(self, body) -> dict:
        """The answer of POST /tasks/stats/minutes. Blocking: call it off the event loop."""
        if isinstance(body, dict) and not body.get('brain'):
            body = {**body, 'brain': DEFAULT_BRAIN}
        return task_stats.save_minutes(self.ports, body, self._pick)

    def _add_routes(self, router: APIRouter) -> None:
        # The numbers read logs and SQLite synchronously: a worker thread does it, one page of a
        # brain at a time (brain_turn.py), and whoever waits holds no thread.
        @router.get('/tasks/stats')
        async def tasks_stats(
            brain: str = Query(DEFAULT_BRAIN),
            from_: str = Query('', alias='from'),
            to: str = Query(''),
        ):
            return await brain_turn.run(brain or DEFAULT_BRAIN, self.compute, brain, from_, to)

        @router.post('/tasks/stats/minutes')
        async def tasks_stats_minutes(payload: Any = Body(None)):
            # The save itself runs on a worker thread; it comes back to this loop only to take
            # the My Tasks lock, so a save from another page cannot interleave with it.
            _serving_loop.set(asyncio.get_running_loop())
            return await asyncio.to_thread(self.save_minutes, payload)


def connect(app, **sources) -> TaskStatsWiring:
    wiring = TaskStatsWiring(**sources)
    app.include_router(wiring.router)
    return wiring
