"""Background chat turns: kick one off now and collect its answer afterwards.

An ordinary `POST /chat` keeps the HTTP request open the whole turn, and an agent with skills and
web tools often needs 2 to 5 minutes. Serverless callers are billed for that idle time, and a
dropped connection discards an answer Naota had already written. `POST /chat/jobs` runs exactly
the same turn as a background task and replies straight away with a job id; `GET
/chat/jobs/{id}` then gives the status and, when the turn is over, the very payload `/chat`
would have returned.

What this module promises:
- Each job has an `owner` (one API token, or the signed-in owner). Another caller's id yields
  nothing, so the route can answer 404 exactly as for an id that never existed.
- One owner runs at most `MAX_RUNNING_PER_OWNER` jobs at once. `/chat` was bounded by one open
  connection per turn; without a cap a script could fire a hundred agent turns per second.
- A conversation lane (session plus agent) runs a single job at a time, since two turns writing
  one session together would mix up its history.
- Finished jobs stay for `JOB_TTL` seconds and no more than `MAX_STORED` of them, in one JSON file
  under STATE_DIR, so that file cannot keep growing.
- A job still "running" after a restart reads as an error: its task went down with the old
  process, and the caller must send the message once more.

No callback URL, deliberately. Having Naota POST to an address the caller picks is a server-side
request forgery risk that deserves its own review (private ranges, signed bodies); polling does it.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import secrets
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

JOB_TTL = 24 * 3600
MAX_RUNNING_PER_OWNER = 4
MAX_STORED = 500
# Names this server process. A running job carrying a different boot id lost its task to a restart.
BOOT_ID = secrets.token_hex(8)

RESTART_ERROR = 'interrupted by a server restart, send the message again'

# The parts of a successful `/chat` payload a finished job holds on to.
_RESULT_FIELDS = ('text', 'session', 'files', 'ctx_path')
_TERMINAL = ('done', 'error')

Runner = Callable[[], Awaitable[dict]]


def _is_live(entry: dict) -> bool:
    return entry.get('status') == 'running'


def _past_keep(entry: dict, at: float) -> bool:
    """True for a finished job older than its keep time; a running job never ages out."""
    if _is_live(entry):
        return False
    return at - float(entry.get('finished_at') or 0) > JOB_TTL


def _failure(text: str) -> dict:
    return {'status': 'error', 'error': text}


def _outcome(payload) -> dict:
    """What a finished job records, built from the `/chat` payload its runner gave back."""
    usable = isinstance(payload, dict)
    if usable and payload.get('ok'):
        return {'status': 'done', 'result': {name: payload.get(name) for name in _RESULT_FIELDS}}
    if usable:
        # /chat reports a failed turn as 200 with ok=false and the reason in `text`.
        found = _failure(str(payload.get('text') or 'turn failed'))
        found['result'] = {'session': payload.get('session') or ''}
        return found
    raise TypeError('runner returned no payload')


def _decode(raw: str) -> dict:
    data = json.loads(raw) if raw else {}
    if not isinstance(data, dict):
        return {}
    return {name: entry for name, entry in data.items() if isinstance(entry, dict)}


class ChatJobs:
    """The job store and the background tasks that complete its jobs; one per server."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._mutex = threading.Lock()
        # Loaded from disk the first time it is needed.
        self._jobs = None
        # The event loop only keeps weak references to tasks, so they are pinned here until done.
        self._tasks = set()

    # Persistence

    def _from_disk(self) -> dict:
        """Jobs stored on disk; a file that is missing, unreadable or malformed reads as empty."""
        try:
            return _decode(self.path.read_text(encoding='utf-8') if self.path.exists() else '')
        except (OSError, ValueError):
            return {}

    def _table(self) -> dict:
        """The job table, loaded once; jobs a restart orphaned are closed as errors on the way."""
        table = self._jobs
        if table is None:
            table = self._jobs = self._from_disk()
            at = time.time()
            orphaned = [e for e in table.values() if _is_live(e) and e.get('boot') != BOOT_ID]
            for entry in orphaned:
                entry.update(status='error', error=RESTART_ERROR, finished_at=at)
            self._prune(at)
            self._write()
        return table

    def _write(self) -> None:
        """Save via a temporary file, so a crash can never leave a half-written table behind."""
        staging = self.path.with_name(f'{self.path.name}.tmp')
        text = json.dumps(self._jobs or {}, ensure_ascii=False)
        # On failure requests are still served from memory; only a restart would lose these jobs.
        with contextlib.suppress(OSError):
            staging.parent.mkdir(parents=True, exist_ok=True)
            staging.write_text(text, encoding='utf-8')
            os.replace(staging, self.path)

    def _prune(self, at: float) -> None:
        """Drop expired jobs, then the oldest finished ones while over MAX_STORED remain."""
        table = self._jobs or {}
        for name in [name for name, entry in table.items() if _past_keep(entry, at)]:
            table.pop(name)
        overflow = len(table) - MAX_STORED
        if overflow <= 0:
            return
        ranked = sorted(
            (entry.get('finished_at') or 0, name)
            for name, entry in table.items()
            if not _is_live(entry)
        )
        for _finished, name in ranked[:overflow]:
            table.pop(name)

    # Public interface

    def start(self, owner: str, lane: str, runner: Runner):
        """Run `runner` in the background. Gives (job_id, "") or ("", reason).

        `reason` is "busy_owner" when the owner already has the most jobs allowed running, or
        "busy_lane" when this conversation has one running. `runner` produces the `/chat` payload.
        """
        at = time.time()
        with self._mutex:
            table = self._table()
            live = [entry for entry in table.values() if _is_live(entry)]
            refusal = ''
            if sum(entry.get('owner') == owner for entry in live) >= MAX_RUNNING_PER_OWNER:
                refusal = 'busy_owner'
            elif any(entry.get('lane') == lane for entry in live):
                refusal = 'busy_lane'
            if refusal:
                return '', refusal
            job_id = 'cj_' + secrets.token_urlsafe(16)
            table[job_id] = {
                'owner': owner,
                'lane': lane,
                'status': 'running',
                'boot': BOOT_ID,
                'created_at': at,
                'finished_at': None,
            }
            self._prune(at)
            self._write()
        background = asyncio.get_running_loop().create_task(self._run(job_id, runner))
        self._tasks.add(background)
        background.add_done_callback(self._tasks.discard)
        return job_id, ''

    async def _run(self, job_id: str, runner: Runner) -> None:
        try:
            final = _outcome(await runner())
        except asyncio.CancelledError:
            self._close(job_id, _failure('cancelled'))
            raise
        except Exception as error:  # noqa: BLE001 - keep the cause rather than a job left "running"
            final = _failure(f'{type(error).__name__}: {error}')
        self._close(job_id, final)

    def _close(self, job_id: str, update: dict) -> None:
        """Record a job's end state and finish time, unless it was pruned in the meantime."""
        with self._mutex:
            entry = self._table().get(job_id)
            if entry is not None:
                entry.update(update, finished_at=time.time())
                self._write()

    def get(self, owner: str, job_id: str) -> dict | None:
        """The caller's view of a job; None if it is unknown, expired or belongs to someone else."""
        with self._mutex:
            entry = self._table().get(str(job_id or ''))
            visible = bool(entry) and secrets.compare_digest(
                str(entry.get('owner') or ''), str(owner or '')
            )
            if visible and not _past_keep(entry, time.time()):
                return self._view(job_id, entry)
        return None

    @staticmethod
    def _view(job_id: str, entry: dict) -> dict:
        state = entry.get('status')
        shown = {
            'job_id': job_id,
            'status': state,
            'created_at': entry.get('created_at'),
            'finished_at': entry.get('finished_at'),
        }
        if state == 'error':
            shown['error'] = entry.get('error') or ''
        if state in _TERMINAL:
            shown.update(entry.get('result') or {})
        return shown
