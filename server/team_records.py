"""What the leader is trusted with and how messages were received, kept in `team.sqlite3`.

Teams, members, the log and limits belong to `team_store.TeamStore` (here `book`); turns, holds,
replies and steps to the team room (`team_turn_store`). This module keeps the two parts that have no
store of their own yet, full authority and reactions, and answers the reading questions the pulse,
the Office page, the work lists and the shared call ledger ask about teams, so those callers hold
one object. Several stores share the file: the safety copy is taken before anyone changes a table.
"""

from __future__ import annotations

import json, secrets, sqlite3, time  # noqa: E401
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Optional

import team_store
from reaction_values import (
    AXES as REACTION_AXES,
    COMMENT_MAX,
    REACTIONS,
    REASONS as REACTION_REASONS,
    SOURCE_KINDS,
    STATUSES as REACTION_STATUSES,
)
from team_db import backup_before_upgrade
from team_room_db import TeamDb
from team_texts import TeamError
from team_turn_store import StepStore, TurnStore

T2_SNAPSHOT_SUFFIX = '.pre-t2'
_NO_TEAM = 'không có nhóm này'

_SCHEMA = """
CREATE TABLE IF NOT EXISTS team_reactions(
  session_id TEXT NOT NULL,
  message_id INTEGER NOT NULL,
  reactor TEXT NOT NULL,
  team_id TEXT NOT NULL,
  agent_key TEXT NOT NULL,
  task_id TEXT,
  value TEXT,
  reasons_json TEXT NOT NULL DEFAULT '[]',
  comment TEXT NOT NULL DEFAULT '',
  content_sha TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  PRIMARY KEY(session_id, message_id, reactor)
);
CREATE INDEX IF NOT EXISTS team_reactions_agent ON team_reactions(team_id, agent_key, updated_at);

CREATE TABLE IF NOT EXISTS team_authority(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  team_id TEXT NOT NULL,
  leader_key TEXT NOT NULL,
  grant_json TEXT NOT NULL DEFAULT '{}',
  granted_by TEXT NOT NULL DEFAULT '',
  granted_at REAL NOT NULL,
  revoked_at REAL,
  revoke_reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS team_authority_team ON team_authority(team_id, revoked_at);

CREATE TABLE IF NOT EXISTS team_reaction_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL,
  message_id INTEGER NOT NULL,
  reactor TEXT NOT NULL,
  team_id TEXT NOT NULL,
  value TEXT,
  reasons_json TEXT NOT NULL DEFAULT '[]',
  comment TEXT NOT NULL DEFAULT '',
  content_sha TEXT NOT NULL DEFAULT '',
  nonce TEXT NOT NULL UNIQUE,
  created_at REAL NOT NULL
);
"""

_T2_REACTION_COLS = (
    ('team_reactions', 'source_kind', "TEXT NOT NULL DEFAULT 'owner'"),
    ('team_reactions', 'axis', "TEXT NOT NULL DEFAULT ''"),
    ('team_reactions', 'status', "TEXT NOT NULL DEFAULT 'received'"),
    ('team_reactions', 'status_reason', "TEXT NOT NULL DEFAULT ''"),
    ('team_reactions', 'seen_sha', 'TEXT'),
    ('team_reactions', 'stale', 'INTEGER NOT NULL DEFAULT 0'),
    ('team_reactions', 'revision', 'INTEGER NOT NULL DEFAULT 0'),
    ('team_reactions', 'log_id', 'INTEGER'),
    ('team_reaction_log', 'agent_key', 'TEXT'),
    ('team_reaction_log', 'task_id', 'TEXT'),
    ('team_reaction_log', 'source_kind', "TEXT NOT NULL DEFAULT 'owner'"),
    ('team_reaction_log', 'axis', "TEXT NOT NULL DEFAULT ''"),
    ('team_reaction_log', 'prev_json', 'TEXT'),
    ('team_reaction_log', 'effect_state', "TEXT NOT NULL DEFAULT 'done'"),
    ('team_reaction_log', 'effect_refs_json', 'TEXT'),
)
_INDEXES_AFTER_REACTIONS = (
    'CREATE INDEX IF NOT EXISTS team_reaction_log_effect ON team_reaction_log(effect_state)',
    # T4: a team's reactions not reviewed yet, for the long history block.
    'CREATE INDEX IF NOT EXISTS team_reactions_status ON team_reactions(team_id, status, updated_at)',
    'CREATE INDEX IF NOT EXISTS team_reaction_log_pair '
    'ON team_reaction_log(session_id, message_id, reactor, id)',
)


class TeamRefusal(TeamError):
    """A refusal whose sentence is written where it happens, not looked up by key."""

    def __init__(self, text: str, status: int = 400):
        super().__init__(text, status)

    def text(self, pick=None) -> str:
        return self.key


class NonceConflict(TeamRefusal):
    """The `nonce` was already used for another message (409, never "saved" for an unchanged one)."""


def _j(value: Any) -> str:
    """Stable JSON text for storage."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _marks(count: int) -> str:
    return ','.join('?' * count)


def _opt(row, name: str, default: Any = None) -> Any:
    """A column that older stores may lack."""
    return row[name] if name in row.keys() else default


def _column_names(conn, table: str) -> set:
    return {info[1] for info in conn.execute(f'PRAGMA table_info({table})').fetchall()}


def _ensure_columns(conn, additions: Iterable[tuple]) -> list:
    """Add each missing (table, column, declaration); returns the columns that were added."""
    added = []
    for table, column, declaration in additions:
        if column not in _column_names(conn, table):
            conn.execute(f'ALTER TABLE {table} ADD COLUMN {column} {declaration}')
            added.append((table, column))
    return added


@contextmanager
def _immediate(store):
    """BEGIN IMMEDIATE ... COMMIT on a fresh connection, ROLLBACK when the block raises."""
    conn = store._conn()
    conn.execute('BEGIN IMMEDIATE')
    try:
        yield conn
    except BaseException:
        try:
            conn.execute('ROLLBACK')
        finally:
            conn.close()
        raise
    try:
        conn.execute('COMMIT')
    finally:
        conn.close()


class TeamRecords:
    # Other stores and tests open transactions as `store._Tx(store)`.
    _Tx = staticmethod(_immediate)

    def __init__(self, path: Path, book: Optional[team_store.TeamStore] = None, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Taken first: the other parts of the file add their columns when they open it below.
        backup_before_upgrade(self.path, T2_SNAPSHOT_SUFFIX, 'team_reactions', column='axis')
        self.book = book or team_store.TeamStore(self.path, clock)
        with self.book.write():
            pass  # creates or upgrades the tables of teams
        tables = SimpleNamespace(db=TeamDb(self.path), now=clock, process=None)
        self.turn_table, self.step_table = TurnStore(tables), StepStore(tables)
        tables.db.rows('SELECT 1')  # the same for turns, holds, replies and steps
        with closing(self._conn()) as conn:
            conn.executescript(_SCHEMA)
            _ensure_columns(conn, _T2_REACTION_COLS)
            for statement in _INDEXES_AFTER_REACTIONS:
                conn.execute(statement)

    def close(self) -> None:
        self.book.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA journal_mode=WAL')
        return conn

    def _read(self, sql: str, args: Iterable = ()) -> list:
        with closing(self._conn()) as conn:
            return conn.execute(sql, tuple(args)).fetchall()

    def _read_one(self, sql: str, args: Iterable = ()):
        with closing(self._conn()) as conn:
            return conn.execute(sql, tuple(args)).fetchone()

    @staticmethod
    def _event(
        conn, team_id: str, kind: str, by: str, before: Any = None, after: Any = None
    ) -> None:
        conn.execute(
            'INSERT INTO team_events(team_id, kind, by, before_json, after_json, created_at) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (team_id, kind, by, _j(before or {}), _j(after or {}), time.time()),
        )

    @staticmethod
    def _team_row(conn, team_id: str, columns: str = '*'):
        row = conn.execute(f'SELECT {columns} FROM teams WHERE team_id=?', (team_id,)).fetchone()
        if row is None:
            raise TeamRefusal(_NO_TEAM)
        return row

    @staticmethod
    def _member_row(conn, team_id: str, agent_key: str, active_only: bool = False):
        sql = 'SELECT * FROM team_members WHERE team_id=? AND agent_key=?'
        if active_only:
            sql += " AND status='active'"
        return conn.execute(sql, (team_id, agent_key)).fetchone()

    # ---- teams and members, read from the book --------------------------------------------------

    def get(self, team_id: str) -> Optional[dict]:
        return self.book.get(str(team_id or ''))

    def by_session(self, session_id: str) -> Optional[dict]:
        return self.book.by_session(str(session_id or '').strip()) if session_id else None

    def list_teams(self, brain_id: str, limit: int = 50) -> list:
        """A brain's open teams, pinned ones first."""
        return self.book.page(brain_id, None, max(1, min(int(limit), 200)))[0]

    def members(self, team_id: str, include_removed: bool = False) -> list:
        return self.book.members(team_id, gone=include_removed)

    def member(self, team_id: str, agent_key: str) -> Optional[dict]:
        return self.book.member(team_id, agent_key)

    def is_active_member(self, team_id: str, agent_key: str) -> bool:
        return self.book.is_active(team_id, agent_key)

    def active_team_ids(self, agent_key: str) -> set:
        return self.book.teams_of(str(agent_key or ''))

    def teams_of_agent(self, agent_key: str) -> list:
        return self.teams_of_agents([agent_key]).get(agent_key) or []

    def teams_of_agents(self, agent_keys: list) -> dict:
        return self.book.teams_ever([key for key in agent_keys if key])

    def log_event(
        self, team_id: str, kind: str, by: str, before: Any = None, after: Any = None
    ) -> None:
        self.book.add_event(team_id, kind, by, before, after)

    def events(self, team_id: str, limit: int = 200) -> list:
        return self.book.events(team_id, limit)

    # ---- steps, turns and holds, read from the room's tables ------------------------------------

    def step(self, step_id: str) -> Optional[dict]:
        return self.step_table.get(step_id)

    def add_step(self, task: dict, spec: dict) -> dict:
        new_id = 'st_' + secrets.token_hex(8)
        with self.step_table.db.write() as conn:
            self.step_table.insert(conn, new_id, task['id'], task['team_id'], spec, int(task['team_rev']))
        return self.step(new_id)

    def set_step_status(self, step_id: str, status: str, note: str = '') -> None:
        self.step_table.update(step_id, status=status, note=note)

    def steps(self, task_id: str) -> list:
        return self.step_table.of_task(task_id)

    def steps_of(self, task_ids: list) -> dict:
        return self.step_table.of_tasks(task_ids)

    def steps_between(self, team_id: str, since: float, until: float, limit: int = 400) -> list:
        return self.step_table.created_between(team_id, since, until, limit)

    def steps_running(self, team_id: str) -> list:
        return self.step_table.running_in(team_id)

    def active_turns(self, team_id: str) -> list:
        """Turns a model is answering now, oldest first: [{agent_key, role, engine_at}]."""
        found = [
            {name: row[name] for name in ('agent_key', 'role', 'engine_at')}
            for row in self.turn_table.open_turns()
            if row['team_id'] == team_id and row['status'] == 'running'
        ]
        return sorted(found, key=lambda row: row['engine_at'] or 0)

    def turn(self, turn_id: str) -> Optional[dict]:
        return self.turn_table.get(turn_id)

    def turns_for_reconcile(
        self, after_at: float, after_id: str, until: float, floor: float, settled_since: float,
        limit: int = 2000,
    ) -> tuple:
        """What the shared call ledger compares itself with: the next turns after its cursor, and
        the ones that may have moved behind it (still open, or settled lately)."""
        table = self.turn_table
        moved = [*table.open_turns(), *table.settled_across(floor), *table.settled_since(settled_since)]
        return (
            table.created_after(after_at, after_id, until, limit),
            list({row['turn_id']: row for row in moved}.values()),
        )

    def busy_of(self, agent_key: str) -> Optional[dict]:
        held = self.turn_table.holds().get(agent_key)
        return dict(held[0], agent_key=agent_key) if held else None

    def busy_keys(self) -> set:
        return set(self.turn_table.holds())

    def acquire_busy(self, agent_key: str, team_id: str, turn_id: str, lease_s: float = 0) -> bool:
        """Hold the whole assistant for a look around or a review; False when it is at work."""
        return self.turn_table.take(agent_key, team_id, turn_id, whole=True) is None

    def release_busy(self, agent_key: str, turn_id: str) -> None:
        self.turn_table.release(agent_key, '', turn_id, whole=True)

    # ---- Full authority (T3, spec 13) -----------------------------------------------------------

    @staticmethod
    def _authority(row) -> dict:
        return {
            'id': int(row['id']),
            'team_id': row['team_id'],
            'leader_key': row['leader_key'],
            'grant': json.loads(row['grant_json'] or '{}'),
            'granted_by': row['granted_by'],
            'granted_at': row['granted_at'],
            'revoked_at': row['revoked_at'],
            'revoke_reason': row['revoke_reason'],
        }

    @staticmethod
    def _active_authority_row(conn, team_id: str):
        return conn.execute(
            'SELECT * FROM team_authority WHERE team_id=? AND revoked_at IS NULL '
            'ORDER BY id DESC LIMIT 1',
            (team_id,),
        ).fetchone()

    def grant_authority(self, team_id: str, grant: dict, by: str = 'owner') -> dict:
        """The owner turns on (or edits) Full authority for the CURRENT leader. A row still in force
        is revoked in the same transaction (reason `regranted`), so a team has at most one live
        row. A team without a leader cannot get it."""
        now = time.time()
        with self._Tx(self) as conn:
            leader = self._team_row(conn, team_id, 'leader_key, status')['leader_key']
            if not leader:
                raise TeamRefusal('nhóm chưa có trưởng nhóm, không bật được quyền tự quyết')
            live = self._active_authority_row(conn, team_id)
            if live is not None:
                conn.execute(
                    "UPDATE team_authority SET revoked_at=?, revoke_reason='regranted' WHERE id=?",
                    (now, live['id']),
                )
            new_id = conn.execute(
                'INSERT INTO team_authority(team_id, leader_key, grant_json, granted_by, granted_at) '
                'VALUES (?, ?, ?, ?, ?)',
                (team_id, leader, _j(grant), by, now),
            ).lastrowid
            conn.execute(
                "UPDATE teams SET leader_mode='full', updated_at=? WHERE team_id=?", (now, team_id)
            )
            self._event(
                conn, team_id, 'authority_granted', by, None, {'leader_key': leader, 'grant': grant}
            )
            row = conn.execute('SELECT * FROM team_authority WHERE id=?', (new_id,)).fetchone()
            return self._authority(row)

    def revoke_authority(self, team_id: str, by: str = 'owner', reason: str = '') -> bool:
        """Revoke Full authority (sets `revoked_at`). False when no row is in force."""
        with self._Tx(self) as conn:
            return self._revoke_in(conn, team_id, by, reason or 'owner')

    def _revoke_in(self, conn, team_id: str, by: str, reason: str) -> bool:
        live = self._active_authority_row(conn, team_id)
        if live is None:
            return False
        conn.execute(
            'UPDATE team_authority SET revoked_at=?, revoke_reason=? WHERE id=?',
            (time.time(), reason, live['id']),
        )
        conn.execute("UPDATE teams SET leader_mode='limited' WHERE team_id=?", (team_id,))
        self._event(
            conn,
            team_id,
            'authority_revoked',
            by,
            {'leader_key': live['leader_key']},
            {'reason': reason},
        )
        return True

    def active_authority(self, team_id: str) -> Optional[dict]:
        """The Full authority row in force for the CURRENT leader; None in limited mode."""
        with closing(self._conn()) as conn:
            live = self._active_authority_row(conn, team_id)
            if live is None:
                return None
            team = conn.execute(
                'SELECT leader_key FROM teams WHERE team_id=?', (team_id,)
            ).fetchone()
        if team is None or team['leader_key'] != live['leader_key']:
            return None
        return self._authority(live)

    def update_authority_caps(
        self, authority_id: int, caps: dict, by: str, ceilings: Optional[dict] = None
    ) -> bool:
        """The leader changes caps within the ceilings (the caller checked them). Compare and set on
        a row still in force: a revoked row changes nothing and gives False. `ceilings` is the
        owner's alone (the "Cho thêm lượt" button lifts the ceiling too when needed)."""
        with self._Tx(self) as conn:
            row = conn.execute(
                'SELECT * FROM team_authority WHERE id=? AND revoked_at IS NULL',
                (int(authority_id),),
            ).fetchone()
            if row is None:
                return False
            grant = json.loads(row['grant_json'] or '{}')
            previous = dict(grant.get('caps') or {})
            grant['caps'] = dict(previous, **caps)
            if ceilings:
                grant['ceilings'] = dict(grant.get('ceilings') or {}, **ceilings)
            conn.execute(
                'UPDATE team_authority SET grant_json=? WHERE id=?', (_j(grant), int(authority_id))
            )
            self._event(conn, row['team_id'], 'caps_changed', by, previous, grant['caps'])
            return True

    def set_managed(self, team_id: str, agent_key: str, on: bool, by: str = 'owner') -> None:
        """Mark the agent as managed by this team (spec 13.3); an agent has at most one."""
        with self._Tx(self) as conn:
            if self._member_row(conn, team_id, agent_key, active_only=True) is None:
                raise TeamRefusal('không phải thành viên đang hoạt động')
            if on:
                elsewhere = conn.execute(
                    'SELECT team_id FROM team_members WHERE agent_key=? AND managed_by_team=1 '
                    "AND status='active' AND team_id != ?",
                    (agent_key, team_id),
                ).fetchone()
                if elsewhere is not None:
                    raise TeamRefusal('agent này đã do một nhóm khác quản lý')
            conn.execute(
                'UPDATE team_members SET managed_by_team=? WHERE team_id=? AND agent_key=?',
                (int(bool(on)), team_id, agent_key),
            )
            kind = 'managed_set' if on else 'managed_unset'
            self._event(conn, team_id, kind, by, None, {'agent_key': agent_key})

    def teams_with_member(self, agent_key: str) -> list:
        """(id, name) of the teams the agent is an active member of, to name the teams affected
        when a shared setting changes."""
        rows = self._read(
            'SELECT t.team_id, t.name FROM team_members m JOIN teams t ON t.team_id=m.team_id '
            "WHERE m.agent_key=? AND m.status='active'",
            (agent_key,),
        )
        return [dict(row) for row in rows]

    # ---- reactions (T2, spec 14) ----------------------------------------------------------------

    @staticmethod
    def _reaction(row) -> dict:
        state = {
            'session_id': row['session_id'],
            'message_id': int(row['message_id']),
            'reactor': row['reactor'],
            'team_id': row['team_id'],
            'agent_key': row['agent_key'],
            'task_id': row['task_id'],
            'value': row['value'],
            'reasons': json.loads(row['reasons_json'] or '[]'),
            'comment': row['comment'],
            'content_sha': row['content_sha'],
            'created_at': row['created_at'],
            'updated_at': row['updated_at'],
            'axis': _opt(row, 'axis', ''),
            'source_kind': _opt(row, 'source_kind', 'owner'),
            'status': _opt(row, 'status', 'received'),
            'status_reason': _opt(row, 'status_reason', ''),
            'seen_sha': _opt(row, 'seen_sha'),
        }
        keys = row.keys()
        state['stale'] = bool(row['stale']) if 'stale' in keys else False
        state['revision'] = int(row['revision'] or 0) if 'revision' in keys else 0
        state['log_id'] = _opt(row, 'log_id')
        return state

    @staticmethod
    def _reaction_snapshot(row) -> Optional[dict]:
        """State recorded as `prev_json` in the reaction log."""
        if row is None:
            return None
        return {
            'value': row['value'],
            'reasons': json.loads(row['reasons_json'] or '[]'),
            'axis': row['axis'],
            'comment': row['comment'],
            'content_sha': row['content_sha'],
            'source_kind': row['source_kind'],
        }

    _PAIR = 'session_id=? AND message_id=? AND reactor=?'

    def set_reaction(self, **kw) -> Optional[dict]:
        """Set the reactor's full state on a message (see `set_reaction_ex`); returns that state."""
        return self.set_reaction_ex(**kw)['state']

    def set_reaction_ex(
        self,
        *,
        team_id: str,
        session_id: str,
        message_id: int,
        agent_key: str,
        task_id: Optional[str],
        content_sha: str,
        value: Optional[str],
        reasons: Optional[list] = None,
        comment: str = '',
        nonce: str,
        reactor: str = 'owner',
        axis: str = '',
        seen_sha: Optional[str] = None,
        source_kind: str = 'owner',
    ) -> dict:
        """Set the reactor's whole state on one message: emoji (or "none"), reasons, speak/silent
        axis and comment. Returns {"state": current state (None once everything is cleared),
        "log_id": this change's log row, "replayed": a resend}.

        - The same `nonce` for the SAME message and reactor changes nothing and returns the current
          state (a resend after a network drop); for another message it raises `NonceConflict`.
        - Each change is appended to `team_reaction_log` with the previous state (`prev_json`),
          agent, job, source and `effect_state = 'pending'` (an outbox the feedback projector
          applies later, design 3.5).
        - A `seen_sha` (content hash the page saw) that differs from `content_sha` sets
          `stale = 1`; the change is still accepted."""
        emoji = None if value in (None, '', 'none') else str(value)
        if emoji is not None and emoji not in REACTIONS:
            raise TeamRefusal('reaction không hợp lệ')
        reasons = list(dict.fromkeys(str(reason) for reason in reasons or []))
        if any(reason not in REACTION_REASONS for reason in reasons):
            raise TeamRefusal('lý do không hợp lệ')
        axis = str(axis or '').strip()
        if axis not in REACTION_AXES:
            raise TeamRefusal('trục nói/im không hợp lệ')
        comment = str(comment or '').strip()
        if len(comment) > COMMENT_MAX:
            raise TeamRefusal(f'góp ý tối đa {COMMENT_MAX} ký tự')
        nonce = str(nonce or '').strip()
        if not nonce or len(nonce) > 100:
            raise TeamRefusal('nonce không hợp lệ')
        if source_kind not in SOURCE_KINDS:
            raise TeamRefusal('nguồn phản hồi không hợp lệ')
        seen_sha = str(seen_sha).strip()[:128] if seen_sha else None
        stale = int(bool(seen_sha and seen_sha != content_sha))
        now = time.time()
        pair = (session_id, int(message_id), reactor)
        with self._Tx(self) as conn:
            earlier = conn.execute(
                'SELECT id, session_id, message_id, reactor FROM team_reaction_log WHERE nonce=?',
                (nonce,),
            ).fetchone()
            if earlier is not None:
                if (earlier['session_id'], int(earlier['message_id']), earlier['reactor']) != pair:
                    # A nonce from another send: never answer "saved" for a message that did not change.
                    raise NonceConflict('nonce đã dùng cho một tin khác')
                log_id = int(earlier['id'])
            else:
                previous = conn.execute(
                    f'SELECT * FROM team_reactions WHERE {self._PAIR}', pair
                ).fetchone()
                prev_json = _j(self._reaction_snapshot(previous)) if previous is not None else None
                log_id = int(
                    conn.execute(
                        'INSERT INTO team_reaction_log(session_id, message_id, reactor, team_id, '
                        'value, reasons_json, comment, content_sha, nonce, created_at, agent_key, '
                        'task_id, source_kind, axis, prev_json, effect_state) '
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')",
                        (
                            *pair,
                            team_id,
                            emoji,
                            _j(reasons),
                            comment,
                            content_sha,
                            nonce,
                            now,
                            agent_key,
                            task_id,
                            source_kind,
                            axis,
                            prev_json,
                        ),
                    ).lastrowid
                )
                revision = int(
                    conn.execute(
                        f'SELECT COUNT(*) FROM team_reaction_log WHERE {self._PAIR}', pair
                    ).fetchone()[0]
                )
                if emoji is None and not reasons and not comment and not axis:
                    conn.execute(f'DELETE FROM team_reactions WHERE {self._PAIR}', pair)
                else:
                    self._upsert_reaction(
                        conn,
                        (*pair, team_id, agent_key, task_id, emoji, _j(reasons), comment),
                        (content_sha, now, now, source_kind, axis, 'received', ''),
                        (seen_sha, stale, revision, log_id),
                    )
            current = conn.execute(
                f'SELECT * FROM team_reactions WHERE {self._PAIR}', pair
            ).fetchone()
            return {
                'state': self._reaction(current) if current else None,
                'log_id': log_id,
                'replayed': earlier is not None,
            }

    @staticmethod
    def _upsert_reaction(conn, head: tuple, middle: tuple, tail: tuple) -> None:
        conn.execute(
            'INSERT INTO team_reactions(session_id, message_id, reactor, team_id, agent_key, '
            'task_id, value, reasons_json, comment, content_sha, created_at, updated_at, '
            'source_kind, axis, status, status_reason, seen_sha, stale, revision, log_id) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) '
            'ON CONFLICT(session_id, message_id, reactor) DO UPDATE SET '
            'value=excluded.value, reasons_json=excluded.reasons_json, comment=excluded.comment, '
            'content_sha=excluded.content_sha, updated_at=excluded.updated_at, '
            'source_kind=excluded.source_kind, axis=excluded.axis, status=excluded.status, '
            'status_reason=excluded.status_reason, seen_sha=excluded.seen_sha, '
            'stale=excluded.stale, revision=excluded.revision, log_id=excluded.log_id',
            head + middle + tail,
        )

    # ---- reaction outbox (feedback projector, T2) -----------------------------------------------

    @staticmethod
    def _log(row) -> dict:
        entry = dict(row)
        entry['reasons'] = json.loads(entry.pop('reasons_json', None) or '[]')
        entry['prev'] = json.loads(entry['prev_json']) if entry.get('prev_json') else None
        refs = entry.get('effect_refs_json')
        entry['effect_refs'] = json.loads(refs) if refs else {}
        return entry

    def reaction_log_row(self, log_id: int) -> Optional[dict]:
        row = self._read_one('SELECT * FROM team_reaction_log WHERE id=?', (int(log_id),))
        return self._log(row) if row else None

    def pending_reaction_logs(self, limit: int = 200) -> list:
        """Log rows still `effect_state = 'pending'` (the projector has not applied them), oldest
        first."""
        rows = self._read(
            "SELECT * FROM team_reaction_log WHERE effect_state='pending' ORDER BY id LIMIT ?",
            (int(limit),),
        )
        return [self._log(row) for row in rows]

    def pair_logs(self, session_id: str, message_id: int, reactor: str) -> list:
        """Every log row of one (message, reactor) pair, in log id order."""
        rows = self._read(
            f'SELECT * FROM team_reaction_log WHERE {self._PAIR} ORDER BY id',
            (session_id, int(message_id), reactor),
        )
        return [self._log(row) for row in rows]

    def mark_reaction_effects(self, log_ids: list, state: str, refs: Optional[dict] = None) -> None:
        ids = [int(log_id) for log_id in log_ids or []]
        if not ids:
            return
        refs_json = _j(refs) if refs is not None else None
        with self._Tx(self) as conn:
            conn.execute(
                'UPDATE team_reaction_log SET effect_state=?, '
                'effect_refs_json=COALESCE(?, effect_refs_json) '
                f'WHERE id IN ({_marks(len(ids))})',
                [state, refs_json, *ids],
            )

    def set_reaction_status(
        self,
        session_id: str,
        message_id: int,
        reactor: str,
        log_id: Optional[int],
        status: str,
        reason: str = '',
    ) -> Optional[dict]:
        """The host records how a reaction is shown (projector, review turn). Written only while the
        reaction is still at change `log_id` (a newer change owns its own status). Returns the new
        state, or None when nothing was written."""
        if status not in REACTION_STATUSES:
            raise TeamRefusal('trạng thái reaction không hợp lệ')
        pair = (session_id, int(message_id), reactor)
        sql = f'UPDATE team_reactions SET status=?, status_reason=? WHERE {self._PAIR}'
        args = [status, str(reason or '')[:300], *pair]
        if log_id is not None:
            sql += ' AND log_id=?'
            args.append(int(log_id))
        with self._Tx(self) as conn:
            if conn.execute(sql, args).rowcount != 1:
                return None
            row = conn.execute(f'SELECT * FROM team_reactions WHERE {self._PAIR}', pair).fetchone()
            return self._reaction(row) if row else None

    def _reactions_in_status(self, columns: str, statuses, limit: int) -> list:
        wanted = [str(status) for status in statuses or []]
        if not wanted:
            return []
        return self._read(
            f'SELECT {columns} FROM team_reactions WHERE log_id IS NOT NULL '
            f'AND status IN ({_marks(len(wanted))}) ORDER BY updated_at LIMIT ?',
            [*wanted, int(limit)],
        )

    def open_reaction_logs(self, statuses, limit: int = 200) -> list:
        """Change ids (`log_id`) of reactions in one of `statuses` (the projector writes status back)."""
        return [int(row[0]) for row in self._reactions_in_status('log_id', statuses, limit)]

    def open_reaction_rows(self, statuses, limit: int = 200) -> list:
        """Like `open_reaction_logs` but returns the reactions themselves in one read, so the
        projector's tick reconciles statuses in a batch instead of reading each one again."""
        return [self._reaction(row) for row in self._reactions_in_status('*', statuses, limit)]

    def reaction_log_rows(self, log_ids: list) -> dict:
        """{log_id: log row} for many ids in one read."""
        ids = sorted({int(log_id) for log_id in log_ids or []})
        if not ids:
            return {}
        rows = self._read(f'SELECT * FROM team_reaction_log WHERE id IN ({_marks(len(ids))})', ids)
        return {int(row['id']): self._log(row) for row in rows}

    def agent_reactions_for(self, session_id: str, message_ids: list) -> dict:
        """{message_id: [agent reactions]} (reactor `agent:<key>`, source leader/member) for a page
        of messages."""
        ids = [int(message_id) for message_id in message_ids or []]
        if not ids:
            return {}
        rows = self._read(
            "SELECT * FROM team_reactions WHERE session_id=? AND reactor LIKE 'agent:%' "
            f'AND message_id IN ({_marks(len(ids))}) ORDER BY updated_at',
            [session_id, *ids],
        )
        grouped: dict = {}
        for row in rows:
            grouped.setdefault(int(row['message_id']), []).append(self._reaction(row))
        return grouped

    def reaction_of(
        self, session_id: str, message_id: int, reactor: str = 'owner'
    ) -> Optional[dict]:
        row = self._read_one(
            f'SELECT * FROM team_reactions WHERE {self._PAIR}',
            (session_id, int(message_id), reactor),
        )
        return self._reaction(row) if row else None

    def reactions_for(self, session_id: str, message_ids: list, reactor: str = 'owner') -> dict:
        """{message_id: state} for a page of messages."""
        ids = [int(message_id) for message_id in message_ids or []]
        if not ids:
            return {}
        rows = self._read(
            'SELECT * FROM team_reactions WHERE session_id=? AND reactor=? '
            f'AND message_id IN ({_marks(len(ids))})',
            [session_id, reactor, *ids],
        )
        return {int(row['message_id']): self._reaction(row) for row in rows}

    def reaction_log(self, session_id: str, message_id: int) -> list:
        rows = self._read(
            'SELECT * FROM team_reaction_log WHERE session_id=? AND message_id=? ORDER BY id',
            (session_id, int(message_id)),
        )
        return [dict(row) for row in rows]

    def recent_feedback(
        self,
        team_id: str,
        agent_key: str,
        since: float,
        limit: int = 5,
        reactor: Optional[str] = 'owner',
        feedback_only: bool = False,
    ) -> list:
        """Feedback still in force on `agent_key`'s messages in exactly team `team_id`, newest first
        (spec 14.4 point 3). By default only the owner's; `reactor=None` takes everyone, and
        `reactor="agent:%"` (LIKE) only agents."""
        sql = 'SELECT * FROM team_reactions WHERE team_id=? AND agent_key=? AND updated_at >= ?'
        args: list = [team_id, agent_key, float(since)]
        if reactor is not None:
            sql += ' AND reactor LIKE ?' if '%' in reactor else ' AND reactor=?'
            args.append(reactor)
        if feedback_only:
            # Reasons or a comment, not a bare emoji, so frequent emoji never push a real review out.
            sql += " AND (reasons_json != '[]' OR comment != '')"
        sql += ' ORDER BY updated_at DESC, message_id DESC LIMIT ?'
        args.append(int(limit))
        return [self._reaction(row) for row in self._read(sql, args)]

    def unconsumed_feedback(self, team_id: str, statuses, limit: int = 12) -> list:
        """The OWNER's feedback in team `team_id` still in a not-yet-reviewed status (T4), newest
        first. One query on the `team_reactions_status` index, with a row cap."""
        wanted = [str(status) for status in statuses or ()]
        if not wanted:
            return []
        rows = self._read(
            f'SELECT * FROM team_reactions WHERE team_id=? AND status IN ({_marks(len(wanted))}) '
            "AND reactor='owner' ORDER BY updated_at DESC LIMIT ?",
            [str(team_id), *wanted, max(1, min(200, int(limit)))],
        )
        return [self._reaction(row) for row in rows]

    def _set_reaction_time(self, session_id: str, message_id: int, ts: float) -> None:
        """Tests only: move a reaction's update time back."""
        with self._Tx(self) as conn:
            conn.execute(
                'UPDATE team_reactions SET updated_at=? WHERE session_id=? AND message_id=?',
                (float(ts), session_id, int(message_id)),
            )
