"""A ledger that makes each outside action of a Kanban background job happen only once.

Why this file exists
====================
When a Kanban job runs again, it starts over from the beginning. Transient errors allow up to 3
tries, a server restart in the middle of a job puts it back in the queue, and the owner can press
Retry. Every time, the worker repeats the same tool calls, including those that send a Zalo
message, publish a post or create an order. Jobs default to the `full` level, so a customer could
receive one message two or three times.

The approach is taken from OpenMuse (CopilotKit, MIT licence). Every action of a job gets a
fingerprint (job id + tool name + normalised arguments) that is recorded BEFORE the call and
updated AFTER it.

- A fingerprint already `succeeded` is not called again; the earlier result is returned with a note.
- A fingerprint left at `started` (the server died during the call), or an error such as a timeout
  or a dropped connection, means nobody knows whether the action arrived. It becomes `unknown` and
  is NOT retried by itself: the job stops and asks the owner (tasks.py, the question flow).
- A plain `failed` (the service answered with an error) may be called again.

Only turns whose `turn_context` carries a `job` (set when a Kanban job runs) are affected. Ordinary
chat has no `job` and passes straight through as before. Loops need none of this: a failed
iteration is never rerun, and the next iteration is fresh work.

Arguments are hashed the way `capability_executor.arguments_hash` does it (json sort_keys), and the
status names match the Adaptive Runtime write ledger (STARTED/SUCCEEDED/UNKNOWN). The table is a
separate one, though: that ledger depends on the lease, trace and registry of a canary branch that
is disabled, and dragging all of it into every background job would be a big risk for a small
change.
"""

import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from collections.abc import Awaitable, Callable
from functools import wraps
from pathlib import Path
from typing import Any

import turn_context

STARTED = 'started'
SUCCEEDED = 'succeeded'
FAILED = 'failed'
UNKNOWN = 'unknown'
# Unique to this process: a `started` row stamped by an EARLIER process is a call that a dying
# server cut short, not one that is still in progress.
BOOT = secrets.token_hex(8)

_RESULT_LIMIT = 2000
_KEEP_FOR_S = 30 * 24 * 3600
# Error wording that cannot tell whether the action landed (it went out, then the reply was lost).
_UNSURE_ERROR = re.compile(
    'timeout|timed out|time-out|TimeoutError|CancelledError'
    '|connection (?:reset|aborted|closed|lost)|RemoteProtocolError|ReadError'
    '|ServerDisconnected|BrokenPipe|hết (?:thời )?giờ|quá thời gian',
    re.IGNORECASE,
)
# Argument names that usually name the receiver: shown to the owner, never used to block anything.
_RECIPIENT_FIELDS = tuple(
    'threadId thread_id chat_id chatId to recipient email phone user_id userId page_id channel'
    ' customer order_id'.split()
)
_BODY_FIELDS = ('message', 'text', 'content', 'body', 'caption', 'subject', 'title')
_PREVIEW_CHARS = 80

DONE_NOTE = (
    '[Naota] Thao tác này ĐÃ làm xong ở một lần chạy trước của chính việc này nên không làm lại '
    '(tránh gửi trùng). Kết quả lần đó:\n'
)
UNKNOWN_NOTE = (
    'ERROR: Thao tác này có thể ĐÃ được thực hiện ở lần chạy trước (máy chủ dừng hoặc mất kết '
    'nối đúng lúc đang gọi), nên Naota KHÔNG làm lại để tránh gửi trùng. Đừng tìm cách khác để '
    'làm cùng việc này. Làm nốt phần còn lại rồi kết thúc; Naota sẽ hỏi chủ.'
)
BUSY_NOTE = (
    'ERROR: Đúng thao tác này đang được gọi ở một nhánh khác của việc, chờ nó xong, đừng gọi lại.'
)
_OWNER_CONFIRMED = 'Chủ xác nhận thao tác này đã được thực hiện.'

_TABLE = """
CREATE TABLE IF NOT EXISTS writes (
    fp TEXT PRIMARY KEY,
    job TEXT NOT NULL,
    tool TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '',
    boot TEXT NOT NULL DEFAULT '',
    started_at REAL NOT NULL,
    finished_at REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_writes_job ON writes(job, status);
"""
_CLAIM = (
    'INSERT INTO writes(fp, job, tool, target, status, boot, started_at) VALUES (?,?,?,?,?,?,?) '
    'ON CONFLICT(fp) DO UPDATE SET status=excluded.status, boot=excluded.boot, '
    "started_at=excluded.started_at, finished_at=0, result=''"
)
_LOOKUP = 'SELECT status, result, boot FROM writes WHERE fp=?'
_EXPIRE = 'DELETE FROM writes WHERE finished_at > 0 AND finished_at < ?'
_ORPHANS = 'UPDATE writes SET status=?, finished_at=? WHERE job=? AND status=? AND boot<>?'
_LIST_UNSURE = (
    'SELECT fp, tool, target, started_at FROM writes WHERE job=? AND status=? ORDER BY started_at'
)
_CONFIRM = 'UPDATE writes SET status=?, result=?, finished_at=? WHERE job=? AND status=?'
_FORGET = 'DELETE FROM writes WHERE job=? AND status=?'

_guard = threading.RLock()
# Fingerprints whose call is running right now in this process.
_running: set = set()


class _Store:
    """Where the ledger lives and its open connection, if any."""

    connection: sqlite3.Connection | None = None
    location: Path | None = None


def _locked(function):
    @wraps(function)
    def holding_lock(*args, **kwargs):
        with _guard:
            return function(*args, **kwargs)

    return holding_lock


@_locked
def configure(path) -> None:
    """Point the ledger at another file (for tests).

    The current connection is closed and the next use opens the new location.
    """
    previous, _Store.connection = _Store.connection, None
    if previous is not None:
        previous.close()
    _Store.location = Path(path)
    _running.clear()


def _default_path() -> Path:
    import config

    return Path(config.STATE_DIR) / 'once_ledger.sqlite3'


def _open(location: Path) -> sqlite3.Connection:
    location.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(location), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('PRAGMA busy_timeout=5000')
    connection.executescript(_TABLE)
    connection.commit()
    return connection


def _conn() -> sqlite3.Connection:
    if _Store.connection is None:
        _Store.location = _Store.location or _default_path()
        _Store.connection = _open(_Store.location)
    return _Store.connection


def current_job() -> str:
    """The background job id of the turn in progress ("kanban:<id>"); "" outside such jobs."""
    return str((turn_context.current() or {}).get('job') or '')


def fingerprint(job: str, tool: str, args: Any) -> str:
    payload = {'job': job, 'tool': tool, 'args': args}
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str
    ).encode('utf-8', errors='replace')
    return hashlib.sha256(encoded).hexdigest()


def _first_recipient(fields: dict) -> str:
    found = next((key for key in _RECIPIENT_FIELDS if fields.get(key) not in (None, '')), None)
    return '' if found is None else f'tới {fields[found]}'


def _preview(value: str) -> str:
    collapsed = ' '.join(value.split())
    ellipsis = '...' if len(collapsed) > _PREVIEW_CHARS else ''
    return f'"{collapsed[:_PREVIEW_CHARS]}{ellipsis}"'


def _first_body(fields: dict) -> str:
    texts = (fields.get(key) for key in _BODY_FIELDS)
    found = next((text for text in texts if isinstance(text, str) and text.strip()), None)
    return '' if found is None else _preview(found)


def describe(tool: str, args: Any) -> str:
    """A one-line summary for the owner: the tool, who it goes to, how the content begins."""
    fields = args if isinstance(args, dict) else {}
    parts = (str(tool), _first_recipient(fields), _first_body(fields))
    return ' '.join(filter(None, parts))[:240]


def _update(fp: str, **columns) -> None:
    setters = ', '.join(f'{column}=?' for column in columns)
    connection = _conn()
    connection.execute(f'UPDATE writes SET {setters} WHERE fp=?', [*columns.values(), fp])
    connection.commit()


def _refusal_for(fp: str, earlier, now: float) -> str | None:
    """The note to answer with when an earlier record forbids a new call, else None."""
    status = earlier['status']
    if status == SUCCEEDED:
        return DONE_NOTE + str(earlier['result'] or '')
    if status == STARTED and fp in _running:
        return BUSY_NOTE
    if status not in (STARTED, UNKNOWN):
        return None
    _update(fp, status=UNKNOWN, finished_at=now)
    return UNKNOWN_NOTE


@_locked
def _admit(fp: str, job: str, tool: str, args: Any, now: float) -> str | None:
    """Claim the fingerprint for a new call, or give the note to reply with in its place."""
    connection = _conn()
    earlier = connection.execute(_LOOKUP, (fp,)).fetchone()
    refusal = None if earlier is None else _refusal_for(fp, earlier, now)
    if refusal is None:
        claim = (fp, job, str(tool), describe(tool, args), STARTED, BOOT, now)
        connection.execute(_CLAIM, claim)
        connection.execute(_EXPIRE, (now - _KEEP_FOR_S,))
        connection.commit()
        _running.add(fp)
    return refusal


@_locked
def _settle(fp: str, status: str, **extra) -> None:
    _running.discard(fp)
    _update(fp, status=status, **extra, finished_at=time.time())


def _outcome_status(text: str) -> str:
    if text.startswith('ERROR:'):
        return UNKNOWN if _UNSURE_ERROR.search(text) else FAILED
    return SUCCEEDED


async def _call_recorded(fp: str, call, args):
    finished = False
    try:
        result = await call(args)
        finished = True
    finally:
        if not finished:
            # Interrupted or crashed DURING the call, so whether it landed cannot be known.
            _settle(fp, UNKNOWN)
    shown = str(result)
    _settle(fp, _outcome_status(shown), result=shown[:_RESULT_LIMIT])
    return result


async def run(
    tool: str, args: Any, call: Callable[[Any], Awaitable[Any]], job: str | None = None
) -> Any:
    """Run `call(args)` only once per (job, tool, arguments); a plain call outside background jobs."""
    job_id = job if job is not None else current_job()
    if not job_id:
        return await call(args)
    fp = fingerprint(job_id, tool, args)
    refusal = _admit(fp, job_id, tool, args, time.time())
    if refusal is None:
        return await _call_recorded(fp, call, args)
    return refusal


@_locked
def _unsure_rows(job: str) -> list[dict]:
    connection = _conn()
    connection.execute(_ORPHANS, (UNKNOWN, time.time(), job, STARTED, BOOT))
    connection.commit()
    return list(map(dict, connection.execute(_LIST_UNSURE, (job, UNKNOWN)).fetchall()))


def unknowns(job: str) -> list[dict]:
    """Actions of the job whose arrival is uncertain.

    `started` rows left by an earlier process (the server died mid-call) are turned into
    `unknown` here first.
    """
    return _unsure_rows(job) if job else []


@_locked
def resolve(job: str, done: bool) -> int:
    """Apply the owner's check: `done=True` marks them done (skipped from now on); `False` drops
    them from the ledger so they run again."""
    connection = _conn()
    statement, values = (
        (_CONFIRM, (SUCCEEDED, _OWNER_CONFIRMED, time.time(), job, UNKNOWN))
        if done
        else (_FORGET, (job, UNKNOWN))
    )
    changed = connection.execute(statement, values)
    connection.commit()
    return int(changed.rowcount or 0)


# How the owner answers "was it sent?". A rerun is allowed only when the reply BEGINS with "not
# yet / do it again"; anything else counts as done. Leaning towards "done" can at worst skip one
# message the owner sends by hand; leaning towards "not yet" gives the customer two, which is the
# very thing this ledger is here to prevent.
_RERUN_REPLY = re.compile(
    r'^\s*(chua|no\b|not\b|nope|lam lai|gui lai|chay lai|dang lai|redo|resend)'
)


def _fold(text: str) -> str:
    """Lowercased, Vietnamese diacritics removed (đ becomes d too), whitespace collapsed."""
    plain = str(text or '').replace('đ', 'd').replace('Đ', 'D').casefold()
    marks_split = unicodedata.normalize('NFKD', plain)
    letters = (char for char in marks_split if not unicodedata.combining(char))
    return ' '.join(''.join(letters).split())


def answer_means_redo(text: str) -> bool:
    return _RERUN_REPLY.search(_fold(text)) is not None
