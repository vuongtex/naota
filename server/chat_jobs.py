"""Background chat turns: start a /chat turn now, collect the answer later.

`POST /chat` keeps the HTTP request open for the full turn, often 2 to 5 minutes for an agent
using skills and web tools. A caller on a serverless host is billed for that wait, and a dropped
connection throws away an answer Naota had already finished. `POST /chat/jobs` runs the SAME turn
as a background task and replies at once with a job id; `GET /chat/jobs/{id}` gives the status
and, when finished, the same payload `/chat` would have returned.

Rules kept here:
- A job belongs to its starter (`owner`: one API token, or the signed-in owner). Anyone else asking
  for that id gets nothing, which the route answers as 404, exactly like an unknown id.
- No owner runs more than `MAX_RUNNING_PER_OWNER` jobs at once. `/chat` was self-limiting through
  one open connection per turn; without a cap a script could fire a hundred agent turns a second.
- One running job per conversation lane (session plus agent), since two turns writing one session
  together would interleave its history.
- Finished jobs live `JOB_TTL` seconds, `MAX_STORED` at most, in one JSON file under STATE_DIR, so
  the file stays bounded.
- A job still marked running after a restart reads as an error: its task died with the old process
  and the caller must ask again.

There is deliberately no callback URL: having Naota POST to an address the caller picks is a
server-side request forgery risk needing its own review (private ranges, signed bodies). Polling
is enough.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Awaitable, Callable, Optional

JOB_TTL = 24 * 3600
MAX_RUNNING_PER_OWNER = 4
MAX_STORED = 500
# Marks this process: a running job carrying a different boot id was cut off by a restart.
BOOT_ID = secrets.token_hex(8)

RESTART_ERROR = 'interrupted by a server restart, send the message again'

_RESULT_FIELDS = ('text', 'session', 'files', 'ctx_path')

Runner = Callable[[], Awaitable[dict]]


def _is_running(job: dict) -> bool:
    return job.get('status') == 'running'


def _finished_at(job: dict) -> float:
    return float(job.get('finished_at') or 0)


def _outcome(payload) -> dict:
    """Turn a `/chat` payload into the fields a finished job stores."""
    if not isinstance(payload, dict):
        raise TypeError('runner returned no payload')
    if payload.get('ok'):
        return {'status': 'done', 'result': {name: payload.get(name) for name in _RESULT_FIELDS}}
    # /chat reports a failed turn as 200 with ok=false and the reason in `text`.
    return {
        'status': 'error',
        'error': str(payload.get('text') or 'turn failed'),
        'result': {'session': payload.get('session') or ''},
    }


class ChatJobs:
    """Stores the jobs and runs the background tasks that complete them; one per server process."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._jobs = None  # read from the file on first use
        # The event loop only holds weak references, so keep tasks alive here until they finish.
        self._tasks = set()

    # ---- the file ----

    def _read_file(self) -> dict:
        try:
            if not self.path.exists():
                return {}
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {job_id: job for job_id, job in data.items() if isinstance(job, dict)}

    def _loaded(self) -> dict:
        if self._jobs is None:
            self._jobs = self._read_file()
            moment = time.time()
            cut_off = [
                job
                for job in self._jobs.values()
                if _is_running(job) and job.get('boot') != BOOT_ID
            ]
            for job in cut_off:
                job.update(status='error', error=RESTART_ERROR, finished_at=moment)
            self._trim(moment)
            self._persist()
        return self._jobs

    def _persist(self) -> None:
        scratch = self.path.with_suffix(self.path.suffix + '.tmp')
        try:
            scratch.parent.mkdir(parents=True, exist_ok=True)
            scratch.write_text(json.dumps(self._jobs or {}, ensure_ascii=False), encoding='utf-8')
            os.replace(scratch, self.path)
        except OSError:
            # Memory still answers; only a restart would lose these jobs.
            pass

    def _trim(self, now: float) -> None:
        jobs = self._jobs or {}
        expired = [
            job_id
            for job_id, job in jobs.items()
            if not _is_running(job) and now - _finished_at(job) > JOB_TTL
        ]
        for job_id in expired:
            jobs.pop(job_id, None)
        overflow = len(jobs) - MAX_STORED
        if overflow <= 0:
            return
        done = sorted(
            (job.get('finished_at') or 0, job_id)
            for job_id, job in jobs.items()
            if not _is_running(job)
        )
        for _when, job_id in done[:overflow]:
            jobs.pop(job_id, None)

    # ---- public API ----

    def start(self, owner: str, lane: str, runner: Runner):
        """Run `runner` in the background and return (job_id, "") or ("", reason).

        `reason` is "busy_owner" (this owner already has too many running jobs) or "busy_lane"
        (this conversation already has one running). `runner` returns the `/chat` payload dict.
        """
        now = time.time()
        with self._lock:
            jobs = self._loaded()
            active = [job for job in jobs.values() if _is_running(job)]
            if len([job for job in active if job.get('owner') == owner]) >= MAX_RUNNING_PER_OWNER:
                return '', 'busy_owner'
            if any(job.get('lane') == lane for job in active):
                return '', 'busy_lane'
            job_id = 'cj_' + secrets.token_urlsafe(16)
            jobs[job_id] = {
                'owner': owner,
                'lane': lane,
                'status': 'running',
                'boot': BOOT_ID,
                'created_at': now,
                'finished_at': None,
            }
            self._trim(now)
            self._persist()
        task = asyncio.get_running_loop().create_task(self._run(job_id, runner))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job_id, ''

    async def _run(self, job_id: str, runner: Runner) -> None:
        try:
            update = _outcome(await runner())
        except asyncio.CancelledError:
            self._settle(job_id, {'status': 'error', 'error': 'cancelled'})
            raise
        except Exception as exc:  # noqa: BLE001 - report why rather than leave the job "running"
            update = {'status': 'error', 'error': f'{type(exc).__name__}: {exc}'}
        self._settle(job_id, update)

    def _settle(self, job_id: str, update: dict) -> None:
        with self._lock:
            job = self._loaded().get(job_id)
            if job is None:
                return
            job.update(update, finished_at=time.time())
            self._persist()

    def get(self, owner: str, job_id: str) -> Optional[dict]:
        """Public view of a job; None when it is unknown, expired or owned by someone else."""
        with self._lock:
            job = self._loaded().get(str(job_id or ''))
            if not job:
                return None
            if not secrets.compare_digest(str(job.get('owner') or ''), str(owner or '')):
                return None
            if not _is_running(job) and time.time() - _finished_at(job) > JOB_TTL:
                return None
            status = job.get('status')
            view = {
                'job_id': job_id,
                'status': status,
                'created_at': job.get('created_at'),
                'finished_at': job.get('finished_at'),
            }
            if status == 'error':
                view['error'] = job.get('error') or ''
            if status in ('done', 'error'):
                view.update(job.get('result') or {})
            return view
