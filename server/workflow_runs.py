"""Every workflow run, recorded in a SQLite file under NAOTA_STATE_DIR.

Until this existed, pressing Run on the Workflows page streamed into a throwaway drawer that
disappeared when closed, and Naota had no record of how a workflow went last time. Now each run
is written down no matter who started it (Partners page, Kanban, a reminder, a loop), since the
recording sits around `execute_workflow` in main.py instead of inside every caller.

The data lives apart from kanban.sqlite3 by design. Tasks form a queue with its own rules for
moving between states; run history is only ever appended to. Two files keep either one from
pulling the other along."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from config import STATE_DIR
import localefmt

TRANG_THAI = ('running', 'done', 'error', 'waiting')
NHAN_TRANG_THAI = {'running': 'đang chạy', 'done': 'xong', 'error': 'lỗi', 'waiting': 'chờ duyệt'}
NHAN_TRANG_THAI_EN = {
    'running': 'running',
    'done': 'done',
    'error': 'error',
    'waiting': 'awaiting review',
}

# Length caps in characters. Tool results are fed straight back into the chat context (API
# engines stop at 8000), so only enough to read back is kept, never the whole text.
TRAN_INPUT = 4000
TRAN_TASK = 2000
TRAN_OUT_BUOC = 4000  # output of one step, and any error text
TRAN_OUT_CUOI = 20000  # the run's final output
TRAN_TOM_TAT = 200  # preview of the output shown in lists

_TABLE = 'workflow_runs'
# One plain literal, because tests run it as is to create an identical database.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS workflow_runs (
    id TEXT PRIMARY KEY, brain TEXT NOT NULL, slug TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '', session_id TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'other', input TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'running',
    started_at REAL NOT NULL, finished_at REAL NOT NULL DEFAULT 0,
    steps_json TEXT NOT NULL DEFAULT '[]', output TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '', task_id TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_wfruns_brain_started ON workflow_runs(brain, started_at DESC);
CREATE INDEX IF NOT EXISTS ix_wfruns_session ON workflow_runs(session_id);
CREATE INDEX IF NOT EXISTS ix_wfruns_task ON workflow_runs(task_id);
"""
_COLUMNS = (
    'id',
    'brain',
    'slug',
    'name',
    'session_id',
    'source',
    'input',
    'status',
    'started_at',
    'finished_at',
    'steps_json',
    'output',
    'error',
    'task_id',
)

# Text fields of a step that ghi_buoc accepts, each with its length cap.
_STEP_TEXT_CAPS = {'task': TRAN_TASK, 'output': TRAN_OUT_BUOC, 'error': TRAN_OUT_BUOC}
_STEP_IDENTITY_KEYS = ('agent_slug', 'agent_key')
_OPEN_STATUSES = ('running', 'waiting')
_FINISHED_STATUSES = ('done', 'error')


def _clip(value: Any, limit: int) -> str:
    return str(value or '')[:limit]


def _blank_step(index: int) -> dict[str, Any]:
    return {'i': index, 'agent': '', 'task': '', 'output': '', 'verified': None, 'error': ''}


def _like_literal(text: str) -> str:
    """Escape the LIKE wildcards in `text` so it matches only itself (used with ESCAPE '\\')."""
    for special in ('\\', '%', '_'):
        text = text.replace(special, '\\' + special)
    return text


def _status_label(status: str) -> str:
    return localefmt.chu(
        NHAN_TRANG_THAI.get(status, status), NHAN_TRANG_THAI_EN.get(status, status)
    )


def _step_summary(step: dict) -> dict[str, Any]:
    return {
        'i': step.get('i'),
        'agent': step.get('agent'),
        'verified': step.get('verified'),
        'error': bool(step.get('error')),
    }


def _as_dict(r: sqlite3.Row, day_du: bool) -> dict[str, Any]:
    """One row as a dict, either complete (`day_du`) or the short list form with a preview."""
    record = {column: r[column] for column in _COLUMNS}
    steps = json.loads(record.pop('steps_json') or '[]')
    record['steps'] = steps
    record['nhan'] = _status_label(record['status'])
    if not day_du:
        record['output_tom_tat'] = _clip(record.pop('output'), TRAN_TOM_TAT)
        record['steps'] = [_step_summary(step) for step in steps]
    return record


def _merge_step(step: dict, fields: dict) -> None:
    """Apply the fields ghi_buoc was given to one step dict, in a fixed order."""
    if 'agent' in fields:
        step['agent'] = str(fields['agent'] or '')
    step.update({key: str(fields[key]) for key in _STEP_IDENTITY_KEYS if fields.get(key)})
    step.update(
        {key: _clip(fields[key], cap) for key, cap in _STEP_TEXT_CAPS.items() if key in fields}
    )
    if 'verified' in fields:
        step['verified'] = fields['verified']


class WorkflowRunStore:
    def __init__(self, path: Path):
        location = Path(path)
        location.parent.mkdir(parents=True, exist_ok=True)
        self.path = location
        self._lock = threading.RLock()
        db = sqlite3.connect(str(location), check_same_thread=False)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA busy_timeout=5000')
        self._db = db
        with self._session(commit=False) as conn:
            conn.executescript(_SCHEMA)

    @contextlib.contextmanager
    def _session(self, commit: bool):
        """The connection, held under the lock; committed afterwards when `commit` is set."""
        with self._lock:
            yield self._db
            if commit:
                self._db.commit()

    def _write(self, sql: str, params) -> None:
        with self._session(commit=True) as conn:
            conn.execute(sql, params)

    def _fetch_one(self, sql: str, params):
        with self._session(commit=False) as conn:
            return conn.execute(sql, params).fetchone()

    def _fetch_all(self, sql: str, params) -> list:
        with self._session(commit=False) as conn:
            return conn.execute(sql, params).fetchall()

    def _one_full(self, sql: str, params) -> dict[str, Any] | None:
        found = self._fetch_one(sql, params)
        return _as_dict(found, True) if found is not None else None

    # ---- writes ----

    def bat_dau(
        self, *, brain: str, slug: str, name: str, input: str, source: str, session_id: str = ''
    ) -> str:
        """Start a run in state `running` and return the new id."""
        run_id = uuid.uuid4().hex
        row = {
            'id': run_id,
            'brain': str(brain),
            'slug': str(slug),
            'name': str(name or slug),
            'session_id': str(session_id or ''),
            'source': str(source or 'other'),
            'input': _clip(input, TRAN_INPUT),
            'status': 'running',
            'started_at': time.time(),
        }
        names = ', '.join(row)
        marks = ','.join('?' * len(row))
        self._write(f'INSERT INTO {_TABLE} ({names}) VALUES ({marks})', tuple(row.values()))
        return run_id

    def ghi_buoc(self, run_id: str, i: int, **fields: Any) -> None:
        """Fold `fields` into step `i`, adding any steps that do not exist yet.

        Known fields: agent, agent_slug, agent_key, task, output, verified, error. `agent` is the
        name shown on screen, while `agent_slug` and `agent_key` say WHICH assistant ran the step,
        so the Jobs tab on the Partners page can list the run (old runs carry only the name)."""
        index = int(i)
        with self._session(commit=False) as conn:
            found = conn.execute(
                f'SELECT steps_json FROM {_TABLE} WHERE id=?', (run_id,)
            ).fetchone()
            if found is None:
                return
            steps = json.loads(found['steps_json'] or '[]')
            while len(steps) <= index:
                steps.append(_blank_step(len(steps)))
            _merge_step(steps[index], fields)
            encoded = json.dumps(steps, ensure_ascii=False)
            self._write(f'UPDATE {_TABLE} SET steps_json=? WHERE id=?', (encoded, run_id))

    def ket_thuc(
        self, run_id: str, status: str, *, output: str = '', error: str = '', task_id: str = ''
    ) -> None:
        """Finish a run. Leaving `output` or `task_id` empty keeps what is already stored."""
        text = _clip(output, TRAN_OUT_CUOI)
        task = str(task_id or '')
        params = (
            status if status in TRANG_THAI else 'error',
            time.time(),
            text,
            text,
            _clip(error, TRAN_OUT_BUOC),
            task,
            task,
            run_id,
        )
        sql = (
            f'UPDATE {_TABLE} SET status=?, finished_at=?, '
            "output=CASE WHEN ?<>'' THEN ? ELSE output END, error=?, "
            "task_id=CASE WHEN ?<>'' THEN ? ELSE task_id END WHERE id=?"
        )
        self._write(sql, params)

    def close_cut(self, before: float, error: str) -> list[dict[str, Any]]:
        """Mark as `error` each run still `running` that began before `before`.

        `before` is when this process started: whatever was running those runs no longer exists,
        so rather than show "running" for ever they end as `error` with the reason. The rows that
        were closed are returned in full so the host can tell the owner. `waiting` runs (held for
        approval) are not running and stay as they are."""
        cutoff = float(before)
        reason = _clip(error, TRAN_OUT_BUOC)
        with self._lock:
            closed = [
                _as_dict(row, True)
                for row in self._fetch_all(
                    f"SELECT * FROM {_TABLE} WHERE status='running' AND started_at<? "
                    'ORDER BY started_at',
                    (cutoff,),
                )
            ]
            if closed:
                self._write(
                    f"UPDATE {_TABLE} SET status='error', finished_at=?, error=? "
                    "WHERE status='running' AND started_at<?",
                    (time.time(), reason, cutoff),
                )
        return closed

    # ---- reads ----

    def lay(self, run_id: str) -> dict[str, Any] | None:
        """A single run in full form, or None."""
        return self._one_full(f'SELECT * FROM {_TABLE} WHERE id=?', (run_id,))

    def gan_nhat(
        self,
        brain: str,
        *,
        slug: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Most recent runs of one brain in short form, optionally narrowed by slug, session or
        status."""
        filters = {'brain': str(brain)}
        filters.update(
            (column, value)
            for column, value in (('slug', slug), ('session_id', session_id), ('status', status))
            if value
        )
        where = ' AND '.join(f'{column}=?' for column in filters)
        rows = self._fetch_all(
            f'SELECT * FROM {_TABLE} WHERE {where} ORDER BY started_at DESC, rowid DESC LIMIT ?',
            [*filters.values(), int(limit)],
        )
        return [_as_dict(row, False) for row in rows]

    def dem_theo_phien(self, session_id: str) -> int:
        """Number of runs started from one chat session."""
        total = self._fetch_one(f'SELECT COUNT(*) FROM {_TABLE} WHERE session_id=?', (session_id,))
        return int(total[0]) if total else 0

    def tim_theo_task(self, task_id: str) -> dict[str, Any] | None:
        """The latest run tied to a Kanban task, in full form, or None."""
        sql = f'SELECT * FROM {_TABLE} WHERE task_id=? ORDER BY started_at DESC LIMIT 1'
        return self._one_full(sql, (task_id,)) if task_id else None

    def runs_of_agent(
        self, brain: str, agent_slug: str, *, finished_limit: int = 30, open_limit: int = 50
    ) -> list[dict[str, Any]]:
        """Runs where `agent_slug` handled at least one step, full form, newest first.

        Open runs (running, waiting) are listed first, at most `open_limit`, followed by up to
        `finished_limit` finished ones (done, error). The assistant's Jobs tab uses this."""
        slug = str(agent_slug or '')
        groups = [
            (statuses, cap)
            for statuses, cap in (
                (_OPEN_STATUSES, open_limit),
                (_FINISHED_STATUSES, finished_limit),
            )
            if cap > 0
        ]
        if not slug or not groups:
            return []
        pattern = f'%"agent_slug": "{_like_literal(slug)}"%'
        sql = (
            f'SELECT * FROM {_TABLE} WHERE brain=? AND status IN (?,?) '
            "AND steps_json LIKE ? ESCAPE '\\' "
            'ORDER BY started_at DESC, rowid DESC LIMIT ?'
        )
        out: list[dict[str, Any]] = []
        with self._lock:
            for statuses, cap in groups:
                rows = self._fetch_all(sql, (str(brain), *statuses, pattern, int(cap)))
                out += [_as_dict(row, True) for row in rows]
        return out

    def moc_moi_nhat_theo_slug(self, brain: str) -> dict[str, float]:
        """When the newest run of each workflow slug in a brain started."""
        rows = self._fetch_all(
            f'SELECT slug, MAX(started_at) AS m FROM {_TABLE} WHERE brain=? GROUP BY slug',
            (str(brain),),
        )
        return {row['slug']: float(row['m'] or 0) for row in rows}


# Module attribute on purpose: the trial service and its tests swap it for a store of their own.
_STORE: WorkflowRunStore | None = None
_open_lock = threading.Lock()


def get_store() -> WorkflowRunStore:
    """The single store for this process, opened the first time it is needed."""
    global _STORE
    with _open_lock:
        store = _STORE
        if store is None:
            store = _STORE = WorkflowRunStore(Path(STATE_DIR) / 'workflow_runs.sqlite3')
        return store
