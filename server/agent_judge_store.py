"""Storage behind the per-agent judge (T3 part J; design of 2026-10-15 section 7.1, team-chat T3 contract).

Everything lives in its own file, `agent_judge.sqlite3`. It is internal data and deliberately apart from the
Zalo customer reply-policy store (`chatbot_reply_policy_store`). The file is created the first time a host
opens it, and every table uses CREATE TABLE IF NOT EXISTS, so an older build that does not know the file simply
ignores it and a downgrade needs no repair. The restore tool sets this file aside the same way it treats
`team.sqlite3`, which did not exist before the upgrade either.

Tables (section 7.1, plus a few provenance columns; nothing in the design was narrowed):
- `profiles`: one row per agent with its role text, eagerness and where that eagerness came from.
- `decisions`: every speak / wait / silent call, including silences with no message, with the address
  (certain or none), the source event, the ledger reference and any label given later.
- `offsets`: threshold offset per (agent, context), clamped to +-0.25 and fading with a 14 day half-life.
- `cases`: learned examples per (agent, context). A case is only ever read inside its own context.
- `waits`: wait decisions with what releases them; each (agent, root message) is re-judged at most once.
- `changes`: before and after of every policy change (threshold labels, `offset_set`, `eagerness_set`).
- `review_state`: when each agent last reviewed itself (used by part L).
- `chains`: message chains inside a group, used to cap depth and stop A->B->A ping-pong.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path
from typing import Any

STORE_NAME = 'agent_judge.sqlite3'
OFFSET_LIMIT = 0.25
OFFSET_HALF_LIFE_S = 14 * 86400.0
EAGERNESS = ('low', 'medium', 'high')
DEFAULT_EAGERNESS = 'medium'
VERDICTS = ('speak', 'wait', 'silent')
KINDS = ('direct', 'message', 'related', 'wait', 'proactive', 'clarify')
LABELS = ('should_speak', 'should_silent')
WAIT_KINDS = ('owner_message', 'speaker_done', 'job_change')
WAIT_STATUSES = ('waiting', 'released', 'expired', 'rejudged', 'cancelled')

# Kinds of decision that may exist only once per (agent, context, source event); a repeat returns the old row.
_ONE_PER_EVENT = ('direct', 'message', 'related')

# Every table and index the judge needs, one column per line. Each statement is IF NOT EXISTS, so an
# old database keeps its stored layout and only a fresh file is created from this text.
_SCHEMA = """
  CREATE TABLE IF NOT EXISTS profiles (
    agent_key TEXT PRIMARY KEY,
    role_text TEXT NOT NULL DEFAULT '',
    eagerness TEXT NOT NULL DEFAULT 'medium',
    role_hash TEXT NOT NULL DEFAULT '',
    eagerness_source TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
  );
  CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_key TEXT NOT NULL,
    context_ref TEXT NOT NULL,
    source_event TEXT NOT NULL,
    root_ref TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'message',
    verdict TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT 'none',
    score REAL,
    threshold REAL,
    reason TEXT NOT NULL DEFAULT '',
    silence_code TEXT NOT NULL DEFAULT '',
    wait_until_json TEXT NOT NULL DEFAULT '{}',
    ask_clarify TEXT NOT NULL DEFAULT '',
    volunteer INTEGER NOT NULL DEFAULT 0,
    ledger_ref TEXT NOT NULL DEFAULT '',
    message_ref TEXT NOT NULL DEFAULT '',
    features_json TEXT NOT NULL DEFAULT '{}',
    excerpt TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT '',
    label_source TEXT NOT NULL DEFAULT '',
    label_at REAL,
    label_effect TEXT NOT NULL DEFAULT '',
    label_delta REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
  );
  CREATE TABLE IF NOT EXISTS offsets (
    agent_key TEXT NOT NULL,
    context_ref TEXT NOT NULL,
    offset REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL,
    PRIMARY KEY(agent_key, context_ref)
  );
  CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_key TEXT NOT NULL,
    context_ref TEXT NOT NULL,
    text_sha TEXT NOT NULL DEFAULT '',
    features_json TEXT NOT NULL DEFAULT '{}',
    label TEXT NOT NULL,
    weight REAL NOT NULL DEFAULT 1,
    decision_id INTEGER,
    source TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
  );
  CREATE TABLE IF NOT EXISTS waits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id INTEGER NOT NULL UNIQUE,
    agent_key TEXT NOT NULL,
    context_ref TEXT NOT NULL,
    root_ref TEXT NOT NULL DEFAULT '',
    source_event TEXT NOT NULL DEFAULT '',
    until_kinds TEXT NOT NULL DEFAULT '[]',
    until_ts REAL NOT NULL,
    job_refs_json TEXT NOT NULL DEFAULT '[]',
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'waiting',
    rejudged INTEGER NOT NULL DEFAULT 0,
    reason_id INTEGER,
    release_event TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
  );
  CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_key TEXT NOT NULL,
    context_ref TEXT NOT NULL DEFAULT '*',
    kind TEXT NOT NULL,
    before_json TEXT NOT NULL DEFAULT '{}',
    after_json TEXT NOT NULL DEFAULT '{}',
    source TEXT NOT NULL DEFAULT '',
    source_ref TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
  );
  CREATE TABLE IF NOT EXISTS review_state (
    agent_key TEXT PRIMARY KEY,
    last_review_at REAL
  );
  CREATE TABLE IF NOT EXISTS chains (
    context_ref TEXT NOT NULL,
    message_id INTEGER NOT NULL,
    root_ref TEXT NOT NULL,
    depth INTEGER NOT NULL,
    author_key TEXT NOT NULL DEFAULT '',
    via_key TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    PRIMARY KEY(context_ref, message_id)
  );
  CREATE INDEX IF NOT EXISTS decisions_agent
    ON decisions(agent_key, context_ref, id);
  CREATE INDEX IF NOT EXISTS decisions_root
    ON decisions(context_ref, root_ref, kind);
  CREATE INDEX IF NOT EXISTS decisions_msg
    ON decisions(message_ref);
  CREATE UNIQUE INDEX IF NOT EXISTS decisions_once
    ON decisions(agent_key, context_ref, source_event, kind) WHERE kind IN ('direct', 'message', 'related');
  CREATE INDEX IF NOT EXISTS cases_ctx
    ON cases(agent_key, context_ref, id);
  CREATE INDEX IF NOT EXISTS waits_open
    ON waits(status, context_ref);
  CREATE INDEX IF NOT EXISTS changes_agent
    ON changes(agent_key, id);
"""

_OFFSET_ROW_SQL = 'SELECT offset, updated_at FROM offsets WHERE agent_key=? AND context_ref=?'
_OFFSET_WRITE_SQL = (
    'INSERT INTO offsets(agent_key,context_ref,offset,updated_at) VALUES(?,?,?,?) '
    'ON CONFLICT(agent_key,context_ref) DO UPDATE SET '
    'offset=excluded.offset, updated_at=excluded.updated_at'
)


_dump = json.JSONEncoder(ensure_ascii=False, sort_keys=True).encode


def _j(v: Any) -> str:
    """A stored JSON column: None is written as {}, keys come out sorted, accents stay readable."""
    return _dump({} if v is None else v)


def _now(now: float | None) -> float:
    return time.time() if now is None else float(now)


def _parsed(text, fallback_text: str, fallback):
    """Read a JSON column back. Empty means `fallback_text`; text that will not parse means
    `fallback`."""
    source = text or fallback_text
    try:
        value = json.loads(source)
    except ValueError:
        value = fallback
    return value


def _placeholders(count: int) -> str:
    return ','.join(['?'] * count)


def decay(value: float, updated_at: float, now: float) -> float:
    """Let an offset fade toward zero: it halves every 14 days counted from its last update.

    With the clock running backwards the age is taken as zero.
    """
    age = max(0.0, float(now) - float(updated_at))
    return float(value) * 0.5 ** (age / OFFSET_HALF_LIFE_S)


def clamp_offset(v: float) -> float:
    value = float(v)
    return max(-OFFSET_LIMIT, min(OFFSET_LIMIT, value))


def _row_offset(row, now: float) -> float:
    """The faded value of a stored offsets row."""
    return decay(float(row['offset']), float(row['updated_at']), now)


def _filters(where: str, params: list, pairs) -> tuple:
    """Add ` AND <column>=?` for each (column, value) pair to a WHERE clause and its params."""
    for column, value in pairs:
        where += f' AND {column}=?'
        params = [*params, value]
    return where, params


def _without_suffix(column: str) -> str:
    return column.removesuffix('_json')


# What `profile` reports for an agent that has no row yet (after its `agent_key`).
_BLANK_PROFILE = dict(
    role_text='', eagerness=DEFAULT_EAGERNESS, role_hash='', eagerness_source='', updated_at=None
)

# Each entry: (column, text that empty reads as, maker of the value broken JSON gives).
_DECISION_JSON = (('wait_until_json', '{}', dict), ('features_json', '{}', dict))
_CASE_JSON = (('features_json', '{}', dict),)
_WAIT_JSON = (('job_refs_json', '[]', list), ('payload_json', '{}', dict))
_CHANGE_JSON = (('before_json', '{}', dict), ('after_json', '{}', dict))


def _decode_columns(record: dict, columns) -> dict:
    """Swap each `<name>_json` column for `<name>`, decoded (empty or broken gives the default)."""
    for column, empty_text, make_empty in columns:
        stored = record.pop(column, None)
        record[_without_suffix(column)] = _parsed(stored, empty_text, make_empty())
    return record


class JudgeStore:
    """Reads and writes `agent_judge.sqlite3`. Every write runs inside `_Tx` (BEGIN IMMEDIATE)."""

    def __init__(self, path: Path):
        folder = Path(path)
        folder.parent.mkdir(parents=True, exist_ok=True)
        self.path = folder
        self._lock = threading.RLock()
        with closing(self._conn()) as conn:
            conn.executescript(_SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        """A new connection in autocommit and WAL mode whose rows index by column name."""
        link = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        link.row_factory = sqlite3.Row
        link.execute('PRAGMA journal_mode=WAL')
        return link

    class _Tx:
        """A write transaction on a connection of its own; commits when the block ends cleanly and
        rolls back when it raises."""

        def __init__(self, store: 'JudgeStore'):
            self.c = store._conn()

        def __enter__(self):
            self.c.execute('BEGIN IMMEDIATE')
            return self.c

        def __exit__(self, et, ev, tb):
            link = self.c
            try:
                link.execute('COMMIT' if et is None else 'ROLLBACK')
            finally:
                link.close()
            return False

    def _query(self, sql: str, params, many: bool):
        with closing(self._conn()) as conn:
            cursor = conn.execute(sql, params)
            return cursor.fetchall() if many else cursor.fetchone()

    def _write(self, sql: str, params) -> sqlite3.Cursor:
        """Run one statement in its own write transaction; the cursor still carries `rowcount` and
        `lastrowid` afterwards."""
        with self._Tx(self) as conn:
            return conn.execute(sql, params)

    def _fetch_one(self, sql: str, params):
        return self._query(sql, params, many=False)

    def _fetch_all(self, sql: str, params) -> list:
        return self._query(sql, params, many=True)

    # Agent profiles

    def profile(self, agent_key: str) -> dict:
        """The agent's profile, or the defaults when it has none yet (nothing is written)."""
        key = str(agent_key)
        row = self._fetch_one('SELECT * FROM profiles WHERE agent_key=?', (key,))
        return {'agent_key': key, **_BLANK_PROFILE} if row is None else dict(row)

    def upsert_profile(
        self,
        agent_key: str,
        *,
        role_text: str | None = None,
        role_hash: str | None = None,
        eagerness: str | None = None,
        source: str = '',
        now: float | None = None,
    ) -> dict:
        """Change only the fields given; the rest keep their stored (or default) values."""
        stamp = _now(now)
        current = self.profile(agent_key)
        new_role = current['role_text'] if role_text is None else str(role_text)[:2000]
        new_hash = current['role_hash'] if role_hash is None else str(role_hash)
        new_eagerness = current['eagerness'] if eagerness is None else str(eagerness)
        if new_eagerness not in EAGERNESS:
            raise ValueError('eagerness không hợp lệ')
        # The source only changes together with the eagerness it explains.
        new_source = current['eagerness_source'] if eagerness is None else str(source or '')
        self._write(
            'INSERT INTO profiles(agent_key,role_text,eagerness,role_hash,eagerness_source,updated_at) '
            'VALUES(?,?,?,?,?,?) ON CONFLICT(agent_key) DO UPDATE SET '
            'role_text=excluded.role_text, eagerness=excluded.eagerness, role_hash=excluded.role_hash, '
            'eagerness_source=excluded.eagerness_source, updated_at=excluded.updated_at',
            (str(agent_key), new_role, new_eagerness, new_hash, new_source, stamp),
        )
        return self.profile(agent_key)

    # Decisions

    @staticmethod
    def _decision(r) -> dict | None:
        """One decisions row as a dict: JSON columns decoded, `volunteer` turned into a bool."""
        if r is not None:
            record = _decode_columns(dict(r), _DECISION_JSON)
            record['volunteer'] = bool(record.get('volunteer'))
            return record
        return None

    def add_decision(self, d: dict, now: float | None = None) -> int:
        """Record one decision and return its id.

        `direct`, `message` and `related` decisions exist at most once per (agent, context, source event,
        kind): recording one again returns the existing row, so a replay is harmless.
        """
        if d.get('verdict') not in VERDICTS:
            raise ValueError('verdict không hợp lệ')
        kind = str(d.get('kind') or 'message')
        if kind not in KINDS:
            raise ValueError('loại quyết định không hợp lệ')
        stamp = _now(d.get('created_at') if now is None else now)
        with self._Tx(self) as conn:
            if kind in _ONE_PER_EVENT:
                existing = conn.execute(
                    'SELECT id FROM decisions WHERE agent_key=? AND context_ref=? AND source_event=? AND kind=?',
                    (d['agent_key'], d['context_ref'], d['source_event'], kind),
                ).fetchone()
                if existing is not None:
                    return int(existing['id'])
            columns = (
                ('agent_key', str(d['agent_key'])),
                ('context_ref', str(d['context_ref'])),
                ('source_event', str(d['source_event'])),
                ('root_ref', str(d.get('root_ref') or '')),
                ('kind', kind),
                ('verdict', d['verdict']),
                ('address', str(d.get('address') or 'none')),
                ('score', d.get('score')),
                ('threshold', d.get('threshold')),
                ('reason', str(d.get('reason') or '')[:300]),
                ('silence_code', str(d.get('silence_code') or '')[:40]),
                ('wait_until_json', _j(d.get('wait_until') or {})),
                ('ask_clarify', str(d.get('ask_clarify') or '')[:300]),
                ('volunteer', 1 if d.get('volunteer') else 0),
                ('ledger_ref', str(d.get('ledger_ref') or '')),
                ('message_ref', str(d.get('message_ref') or '')),
                ('features_json', _j(d.get('features') or {})),
                ('excerpt', str(d.get('excerpt') or '')[:240]),
                ('created_at', stamp),
            )
            names = ','.join(name for name, _ in columns)
            inserted = conn.execute(
                f'INSERT INTO decisions({names}) VALUES({_placeholders(len(columns))})',
                tuple(value for _, value in columns),
            )
            return int(inserted.lastrowid)

    def get_decision(self, decision_id: int) -> dict | None:
        row = self._fetch_one('SELECT * FROM decisions WHERE id=?', (int(decision_id),))
        return self._decision(row)

    def decision_by_message(self, message_ref: str) -> dict | None:
        """The newest decision that produced message `message_ref`."""
        row = self._fetch_one(
            'SELECT * FROM decisions WHERE message_ref=? ORDER BY id DESC LIMIT 1',
            (str(message_ref),),
        )
        return self._decision(row)

    def find_decision(
        self, agent_key: str, context_ref: str, source_event: str, kind: str
    ) -> dict | None:
        row = self._fetch_one(
            'SELECT * FROM decisions WHERE agent_key=? AND context_ref=? AND source_event=? AND kind=? '
            'ORDER BY id DESC LIMIT 1',
            (agent_key, context_ref, source_event, kind),
        )
        return self._decision(row)

    def decisions(
        self,
        agent_key: str | None = None,
        context_ref: str | None = None,
        limit: int = 50,
        kinds: Iterable[str] | None = None,
    ) -> list:
        """Newest decisions first, narrowed by agent, context and kinds when given (1 to 500 rows)."""
        pairs = [
            (column, str(value))
            for column, value in (('agent_key', agent_key), ('context_ref', context_ref))
            if value is not None
        ]
        where, params = _filters('1=1', [], pairs)
        if kinds:
            wanted = list(kinds)
            where += f' AND kind IN ({_placeholders(len(wanted))})'
            params += wanted
        rows = self._fetch_all(
            f'SELECT * FROM decisions WHERE {where} ORDER BY id DESC LIMIT ?',
            [*params, max(1, min(500, int(limit)))],
        )
        return [self._decision(row) for row in rows]

    def root_decisions(self, context_ref: str, root_ref: str, kinds: Iterable[str]) -> list:
        wanted = list(kinds)
        sql = (
            'SELECT * FROM decisions WHERE context_ref=? AND root_ref=? '
            f'AND kind IN ({_placeholders(len(wanted))}) ORDER BY id'
        )
        rows = self._fetch_all(sql, [context_ref, root_ref, *wanted])
        return [self._decision(row) for row in rows]

    def latest_silent(
        self, context_ref: str, agent_key: str | None = None, since: float = 0.0
    ) -> dict | None:
        """The newest unaddressed silent or wait decision in a context since `since`."""
        where, params = _filters(
            "context_ref=? AND verdict IN ('silent','wait') AND address='none' AND created_at>=?",
            [context_ref, float(since)],
            [('agent_key', agent_key)] if agent_key else [],
        )
        row = self._fetch_one(
            f'SELECT * FROM decisions WHERE {where} ORDER BY id DESC LIMIT 1', params
        )
        return self._decision(row)

    def set_message(self, decision_id: int, message_ref: str) -> None:
        self._write(
            'UPDATE decisions SET message_ref=? WHERE id=?',
            (str(message_ref), int(decision_id)),
        )

    def set_outcome(
        self,
        decision_id: int,
        verdict: str,
        silence_code: str = '',
        reason: str | None = None,
        volunteer: bool | None = None,
    ) -> None:
        """Downgrade a decision to what really happened (say a volunteer turn that got blocked).

        The row is updated, never deleted. `reason` and `volunteer` stay as they were when None.
        """
        if verdict not in VERDICTS:
            raise ValueError('verdict không hợp lệ')
        new_reason = None if reason is None else str(reason)[:300]
        new_volunteer = None if volunteer is None else int(bool(volunteer))
        self._write(
            'UPDATE decisions SET verdict=?, silence_code=?, reason=COALESCE(?, reason), '
            'volunteer=COALESCE(?, volunteer) WHERE id=?',
            (
                verdict,
                str(silence_code or '')[:40],
                new_reason,
                new_volunteer,
                int(decision_id),
            ),
        )

    def merge_features(self, decision_id: int, extra: dict) -> None:
        """Add keys to a decision's `features`, for instance `volunteer_origin` when a volunteer turn is
        downgraded. A missing decision is left alone."""
        with self._Tx(self) as conn:
            row = conn.execute(
                'SELECT features_json FROM decisions WHERE id=?', (int(decision_id),)
            ).fetchone()
            if row is not None:
                merged = {**_parsed(row['features_json'], '{}', {}), **(extra or {})}
                conn.execute(
                    'UPDATE decisions SET features_json=? WHERE id=?',
                    (_j(merged), int(decision_id)),
                )

    def set_label(
        self, decision_id: int, label: str, source: str, at: float, effect: str, delta: float
    ) -> None:
        values = (
            str(label or ''),
            str(source or ''),
            float(at),
            str(effect or ''),
            float(delta),
            int(decision_id),
        )
        self._write(
            'UPDATE decisions SET label=?, label_source=?, label_at=?, label_effect=?, label_delta=? '
            'WHERE id=?',
            values,
        )

    def count_labels_after(self, agent_key: str, since: float) -> int:
        """How many labels on this agent's decisions took effect at or after `since`."""
        row = self._fetch_one(
            "SELECT COUNT(*) FROM decisions WHERE agent_key=? AND label<>'' AND label_at>=? "
            "AND label_effect='applied'",
            (agent_key, float(since)),
        )
        return int(row[0])

    def prune(self, max_age_s: float = 90 * 86400.0, now: float | None = None) -> int:
        """Delete old silent decisions that carry nothing worth keeping.

        A row survives when it has a label, produced a message, or still backs an open wait.
        Returns how many rows went.
        """
        cutoff = _now(now) - float(max_age_s)
        return self._write(
            "DELETE FROM decisions WHERE created_at<? AND label='' AND message_ref='' "
            "AND id NOT IN (SELECT decision_id FROM waits WHERE status='waiting')",
            (cutoff,),
        ).rowcount

    # Threshold offsets

    def get_offset(self, agent_key: str, context_ref: str, now: float | None = None) -> float:
        row = self._fetch_one(_OFFSET_ROW_SQL, (str(agent_key), str(context_ref)))
        return 0.0 if row is None else _row_offset(row, _now(now))

    def adjust_offset(
        self, agent_key: str, context_ref: str, delta: float, now: float | None = None
    ) -> tuple:
        """Add `delta` to the offset after letting it fade, clamp to +-0.25, return (before, after)."""
        stamp = _now(now)
        key = (str(agent_key), str(context_ref))
        with self._Tx(self) as conn:
            row = conn.execute(_OFFSET_ROW_SQL, key).fetchone()
            old = _row_offset(row, stamp) if row else 0.0
            new = clamp_offset(old + float(delta))
            conn.execute(_OFFSET_WRITE_SQL, (*key, new, stamp))
        return old, new

    def set_offset(
        self, agent_key: str, context_ref: str, value: float, now: float | None = None
    ) -> tuple:
        """Overwrite the offset (clamped). Returns (faded value before, value now)."""
        stamp = _now(now)
        old = self.get_offset(agent_key, context_ref, stamp)
        new = clamp_offset(value)
        self._write(_OFFSET_WRITE_SQL, (str(agent_key), str(context_ref), new, stamp))
        return old, new

    def offsets(self, agent_key: str, now: float | None = None) -> dict:
        """context_ref -> faded offset, for every context this agent has one in."""
        stamp = _now(now)
        rows = self._fetch_all(
            'SELECT context_ref, offset, updated_at FROM offsets WHERE agent_key=?',
            (str(agent_key),),
        )
        return {row['context_ref']: _row_offset(row, stamp) for row in rows}

    # Learned cases

    def add_case(
        self,
        agent_key: str,
        context_ref: str,
        *,
        text_sha: str,
        features: dict,
        label: str,
        weight: float,
        decision_id: int | None,
        source: str,
        now: float | None = None,
    ) -> int:
        return int(
            self._write(
                'INSERT INTO cases(agent_key,context_ref,text_sha,features_json,label,weight,decision_id,'
                'source,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (
                    str(agent_key),
                    str(context_ref),
                    str(text_sha),
                    _j(features),
                    str(label),
                    float(weight),
                    decision_id,
                    str(source or ''),
                    _now(now),
                ),
            ).lastrowid
        )

    def delete_cases_by_decision(self, decision_id: int) -> int:
        with self._Tx(self) as conn:
            deleted = conn.execute('DELETE FROM cases WHERE decision_id=?', (int(decision_id),))
            return deleted.rowcount

    def cases(self, agent_key: str, context_ref: str, limit: int = 3) -> list:
        """Cases of exactly this (agent, context), newest first. Other contexts are never read."""
        rows = self._fetch_all(
            'SELECT * FROM cases WHERE agent_key=? AND context_ref=? ORDER BY id DESC LIMIT ?',
            (str(agent_key), str(context_ref), max(1, int(limit))),
        )
        return [_decode_columns(dict(row), _CASE_JSON) for row in rows]

    # Waits

    @staticmethod
    def _wait(r) -> dict | None:
        """One waits row as a dict; `until_kinds` is decoded in place, `job_refs` and `payload`
        replace their *_json columns."""
        if r is not None:
            record = dict(r)
            record['until_kinds'] = _parsed(record.get('until_kinds'), '[]', [])
            return _decode_columns(record, _WAIT_JSON)
        return None

    def add_wait(
        self,
        *,
        decision_id: int,
        agent_key: str,
        context_ref: str,
        root_ref: str,
        source_event: str,
        until_kinds: list,
        until_ts: float,
        job_refs: list,
        payload: dict,
        rejudged: bool = False,
        now: float | None = None,
    ) -> int:
        """Open a wait for a decision and return its id; a decision that already has one gets that id."""
        stamp = _now(now)
        with self._Tx(self) as conn:
            existing = conn.execute(
                'SELECT id FROM waits WHERE decision_id=?', (int(decision_id),)
            ).fetchone()
            if existing is not None:
                return int(existing['id'])
            inserted = conn.execute(
                'INSERT INTO waits(decision_id,agent_key,context_ref,root_ref,source_event,until_kinds,'
                'until_ts,job_refs_json,payload_json,status,rejudged,created_at,updated_at) '
                "VALUES(?,?,?,?,?,?,?,?,?,'waiting',?,?,?)",
                (
                    int(decision_id),
                    agent_key,
                    context_ref,
                    root_ref,
                    source_event,
                    json.dumps(list(until_kinds)),
                    float(until_ts),
                    json.dumps(list(job_refs)),
                    _j(payload),
                    1 if rejudged else 0,
                    stamp,
                    stamp,
                ),
            )
            return int(inserted.lastrowid)

    def get_wait(self, wait_id: int) -> dict | None:
        return self._wait(self._fetch_one('SELECT * FROM waits WHERE id=?', (int(wait_id),)))

    def open_waits(self, context_ref: str | None = None) -> list:
        """Waits still pending, oldest first; '*' or nothing means every context."""
        narrow = context_ref and context_ref != '*'
        return self._waits_where(
            "status='waiting'", [], [('context_ref', context_ref)] if narrow else []
        )

    def stale_released(self, before: float) -> list:
        """Waits released before `before` that were never re-judged."""
        return self._waits_where("status='released' AND updated_at<?", [float(before)], [])

    def waits_of(self, agent_key: str, context_ref: str | None = None) -> list:
        extra = [('context_ref', context_ref)] if context_ref else []
        return self._waits_where('agent_key=?', [agent_key], extra)

    def _waits_where(self, where: str, params: list, pairs) -> list:
        """Waits matching the clause, oldest first."""
        clause, values = _filters(where, params, pairs)
        rows = self._fetch_all(f'SELECT * FROM waits WHERE {clause} ORDER BY id', values)
        return [self._wait(row) for row in rows]

    def move_wait(
        self,
        wait_id: int,
        status: str,
        *,
        frm: str = 'waiting',
        release_event: str = '',
        reason_id: int | None = None,
        now: float | None = None,
    ) -> bool:
        """Compare-and-set a wait's status from `frm`. True only for the one caller that made the move.

        An empty `release_event` and a None `reason_id` keep the stored values.
        """
        if status not in WAIT_STATUSES:
            raise ValueError('trạng thái chờ không hợp lệ')
        moved = self._write(
            'UPDATE waits SET status=?, '
            "release_event=CASE WHEN ?='' THEN release_event ELSE ? END, "
            'reason_id=COALESCE(?, reason_id), updated_at=? WHERE id=? AND status=?',
            (status, release_event, release_event, reason_id, _now(now), int(wait_id), frm),
        )
        return moved.rowcount == 1

    def wait_by_reason(self, reason_id: int) -> dict | None:
        row = self._fetch_one(
            'SELECT * FROM waits WHERE reason_id=? ORDER BY id DESC LIMIT 1', (int(reason_id),)
        )
        return self._wait(row)

    # Policy change log

    def add_change(
        self,
        agent_key: str,
        context_ref: str,
        kind: str,
        before: Any,
        after: Any,
        source: str,
        source_ref: str = '',
        now: float | None = None,
    ) -> int:
        record = (
            agent_key,
            context_ref or '*',
            kind,
            _j(before),
            _j(after),
            str(source or ''),
            str(source_ref or ''),
        )
        return int(
            self._write(
                'INSERT INTO changes(agent_key,context_ref,kind,before_json,after_json,source,source_ref,'
                'created_at) VALUES(?,?,?,?,?,?,?,?)',
                (*record, _now(now)),
            ).lastrowid
        )

    def changes(self, agent_key: str, limit: int = 20) -> list:
        """The agent's newest policy changes, with `before` and `after` decoded."""
        rows = self._fetch_all(
            'SELECT * FROM changes WHERE agent_key=? ORDER BY id DESC LIMIT ?',
            (agent_key, max(1, int(limit))),
        )
        return [_decode_columns(dict(row), _CHANGE_JSON) for row in rows]

    # Self-review bookkeeping (part L)

    def last_review_at(self, agent_key: str) -> float | None:
        row = self._fetch_one(
            'SELECT last_review_at FROM review_state WHERE agent_key=?', (agent_key,)
        )
        if not row or row['last_review_at'] is None:
            return None
        return float(row['last_review_at'])

    def set_review_at(self, agent_key: str, at: float | None = None) -> None:
        self._write(
            'INSERT INTO review_state(agent_key,last_review_at) VALUES(?,?) '
            'ON CONFLICT(agent_key) DO UPDATE SET last_review_at=excluded.last_review_at',
            (agent_key, _now(at)),
        )

    # Message chains inside a group

    def set_chain(
        self,
        context_ref: str,
        message_id: int,
        root_ref: str,
        depth: int,
        author_key: str = '',
        via_key: str = '',
        now: float | None = None,
    ) -> None:
        """Remember where a group message sits in its chain; the first record of a message wins."""
        link = (context_ref, int(message_id), root_ref, int(depth), author_key, via_key)
        self._write(
            'INSERT OR IGNORE INTO chains'
            '(context_ref,message_id,root_ref,depth,author_key,via_key,created_at) '
            'VALUES(?,?,?,?,?,?,?)',
            (*link, _now(now)),
        )

    def chain(self, context_ref: str, message_id: int) -> dict | None:
        row = self._fetch_one(
            'SELECT * FROM chains WHERE context_ref=? AND message_id=?',
            (context_ref, int(message_id)),
        )
        return dict(row) if row else None
