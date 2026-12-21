"""Measured input size of the latest model request on a native (Codex app-server) thread.

The figure sits in its own small table so the `sessions` schema stays as it is. A row is written
only from a real per-request measurement, never copied from the per-turn totals kept in
`sessions.last_input_tokens`, and it is removed whenever its native thread is swapped or dropped,
so no number outlives the thread it describes."""

from __future__ import annotations

_TABLE = 'subscription_request_context'

_CREATE = (
    f'CREATE TABLE IF NOT EXISTS {_TABLE} ('
    ' session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,'
    " provider TEXT NOT NULL DEFAULT '',"
    ' input_tokens INTEGER NOT NULL DEFAULT 0)'
)

_DELETE_ONE = f'DELETE FROM {_TABLE} WHERE provider=? AND session_id=?'


def migrate(db):
    """Make sure the table exists; a table that is already there is not touched."""
    db.execute(_CREATE)


def clear(db, session_id, provider):
    """Drop what `provider` measured for `session_id`, if anything."""
    db.execute(_DELETE_ONE, (provider, session_id))
