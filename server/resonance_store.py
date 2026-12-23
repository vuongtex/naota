"""Goal store for Naota Resonance, kept in its own SQLite file (`NAOTA_STATE_DIR/resonance.sqlite3`).

This is the source of truth for intents, goals, goal revisions, events and the outbox. Every call carries a
`Principal` and is checked against its brain: a path or id coming from a model never grants read access.

Ground rules:
- An intent stores the user's words verbatim. A correction is a new intent; old ones are never rewritten.
- One message yields at most one goal, enforced by an `idempotency_key` that is unique per brain.
- A new revision is written only when `expected_revision` still matches; earlier revisions stay untouched.
  Pause state, budget and used calls belong to the goal rather than to a revision, so re-framing a goal never
  resets them. An agent may never drop a constraint the user stated.
- Events and outbox rows are written in the same transaction as the change they describe; the runner reads
  the outbox to schedule work.
"""

from __future__ import annotations

import json, math, os, secrets, sqlite3, threading, time  # noqa: E401
from contextlib import closing, contextmanager
import dataclasses
from pathlib import Path
from typing import Optional

from config import STATE_DIR
import resonance as R, resonance_grants as G, resonance_learning as L  # noqa: E401
from goal_links import GoalStoreLinks
from goal_policy import RESERVED_ROUNDS

_CEILING_ENV = 'NAOTA_RESONANCE_CALL_CEILING'


def call_ceiling() -> Optional[int]:
    """Store-wide cap on host-level engine turns spent by Resonance, read from NAOTA_RESONANCE_CALL_CEILING.

    Unset means no shared cap (only per-goal budgets apply). The cap covers every Resonance path that reaches an
    engine: background work and trials (goals.calls_used) as well as goal planning that has no goal yet
    (call_ledger). One unit is one host turn, which may hide several SDK requests; it is not a request or token cap.

    The check runs inside the same reserving transaction, so a turn over the cap is never started, and usage lives
    in SQLite so the cap survives restarts for every process that receives the variable. A value that does not
    parse counts as 0 (block everything) rather than as "no cap"."""
    setting = os.environ.get(_CEILING_ENV, '').strip()
    if setting == '':
        return None
    try:
        parsed = int(setting)
    except ValueError:
        return 0
    return parsed if parsed > 0 else 0


# Share of the shared cap kept back for obligations. Spontaneous turns (obligation = 0: batched judging, proactive,
# scans, reviews, reaction review, unblocking) may only reserve up to floor(cap * 0.8); obligations use the full cap.
OBLIGATION_RESERVE = 0.2

_CEILING_COUNTERS = (
    'SELECT COALESCE(SUM(calls_used), 0) FROM goals',
    "SELECT COUNT(*) FROM call_ledger WHERE status = 'used'",
    "SELECT COUNT(*) FROM agent_calls WHERE counted = 1 AND status != 'refunded'",
)


def _ceiling_used(c) -> int:
    """Turns charged against the shared cap, one count shared by every path: summed goal usage, used ledger rows
    and counted agent calls that were not refunded. Reserved, running, ok, error and interrupted calls all count
    because they did or may have reached a model. Goal-turn mirrors carry counted = 0, so nothing is counted twice."""
    return sum(int(c.execute(query).fetchone()[0]) for query in _CEILING_COUNTERS)


def ceiling_limit(cap: int, obligation: bool) -> int:
    """How much of the cap one turn may reach: all of it for an obligation, floor(cap * 0.8) otherwise."""
    whole = int(cap)
    if obligation:
        return whole
    return int(math.floor(whole * (1.0 - OBLIGATION_RESERVE) + 1e-9))


def _under_ceiling(c, n: int, obligation: bool = True) -> bool:
    """Whether `n` more turns still fit. Must run inside the reserving BEGIN IMMEDIATE transaction so the check and
    the write are atomic. Legacy paths (goal turns, trials, planning) are obligations, which keeps their behaviour
    unchanged while `agent_calls` is empty."""
    limit = call_ceiling()
    if limit is None:
        return True
    return int(n) + _ceiling_used(c) <= ceiling_limit(limit, obligation)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS published (
  goal_id TEXT NOT NULL,
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  action_id TEXT NOT NULL,
  created_at REAL NOT NULL,
  PRIMARY KEY (goal_id, path)
);
CREATE TABLE IF NOT EXISTS experiments (
  id TEXT PRIMARY KEY,
  goal_id TEXT NOT NULL,
  revision INTEGER NOT NULL,
  baseline_ref TEXT NOT NULL,
  candidate_ref TEXT NOT NULL,
  status TEXT NOT NULL,
  verdict TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '',
  calls_reserved INTEGER NOT NULL DEFAULT 0,
  payload_json TEXT NOT NULL DEFAULT '{}',
  applied INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS experiments_goal ON experiments (goal_id, created_at);
CREATE TABLE IF NOT EXISTS experiment_agents (
  experiment_id TEXT PRIMARY KEY,
  goal_id TEXT NOT NULL,
  agent_key TEXT NOT NULL,
  agent_config_version INTEGER NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  brain_id TEXT NOT NULL,
  agent_key TEXT NOT NULL,
  agent_config_version INTEGER NOT NULL DEFAULT 0,
  goal_id TEXT NOT NULL,
  revision INTEGER NOT NULL,
  session_id TEXT NOT NULL,
  message_id INTEGER NOT NULL,
  report_key TEXT NOT NULL,
  notice_kind TEXT NOT NULL,
  presentation TEXT NOT NULL DEFAULT 'full',
  content_sha TEXT NOT NULL,
  responder TEXT NOT NULL,
  value TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  seq INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  UNIQUE (brain_id, session_id, message_id, responder)
);
CREATE INDEX IF NOT EXISTS reactions_agent ON reactions (brain_id, agent_key, updated_at);
CREATE TABLE IF NOT EXISTS reaction_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reaction_id INTEGER NOT NULL,
  value TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  nonce TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE (reaction_id, nonce)
);
CREATE TABLE IF NOT EXISTS lessons (
  id TEXT PRIMARY KEY,
  brain_id TEXT NOT NULL,
  agent_key TEXT NOT NULL,
  lane TEXT NOT NULL,
  key TEXT NOT NULL,
  from_value TEXT NOT NULL DEFAULT '',
  to_value TEXT NOT NULL,
  base_lesson_id TEXT NOT NULL DEFAULT '',
  scope TEXT NOT NULL,
  goal_id TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL,
  status_reason TEXT NOT NULL DEFAULT '',
  policy_version TEXT NOT NULL,
  evidence_json TEXT NOT NULL DEFAULT '{}',
  experiment_id TEXT NOT NULL DEFAULT '',
  expires_at REAL,
  decided_by TEXT NOT NULL DEFAULT '',
  decided_at REAL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS lessons_active_one
  ON lessons (brain_id, agent_key, lane, key, goal_id, revision) WHERE status = 'active';
CREATE UNIQUE INDEX IF NOT EXISTS lessons_pending_one
  ON lessons (brain_id, agent_key, lane, key, goal_id, revision)
  WHERE status IN ('proposed', 'trial_pending', 'trialing');
CREATE INDEX IF NOT EXISTS lessons_experiment ON lessons (experiment_id);
CREATE INDEX IF NOT EXISTS lessons_goal ON lessons (goal_id, lane);
CREATE TABLE IF NOT EXISTS lesson_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lesson_id TEXT NOT NULL,
  brain_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  by TEXT NOT NULL DEFAULT '',
  payload_json TEXT NOT NULL DEFAULT '{}',
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS call_holds (
  id TEXT PRIMARY KEY,
  goal_id TEXT NOT NULL,
  revision INTEGER NOT NULL,
  experiment_id TEXT NOT NULL,
  lesson_id TEXT NOT NULL,
  purpose TEXT NOT NULL,
  status TEXT NOT NULL,
  action_id TEXT NOT NULL DEFAULT '',
  gen INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  UNIQUE (experiment_id, purpose)
);
CREATE INDEX IF NOT EXISTS call_holds_goal ON call_holds (goal_id, status);
"""

# T2: one shared call ledger per agent, agent wake reasons, and pulse state per agent x context. These are new
# tables only (0.153.x ignores them) and every column has a default.
T2_BACKUP_SUFFIX = '.pre-t2'
T2_TABLES = (
    'agent_calls',
    'agent_wake_reasons',
    'agent_wake_sources',
    'agent_pulse',
    'ceiling_state',
)
_T2_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_key TEXT NOT NULL DEFAULT '',
  brain_id TEXT NOT NULL DEFAULT '',
  context_ref TEXT NOT NULL DEFAULT '',
  purpose TEXT NOT NULL,
  reason_ref TEXT NOT NULL,
  attempt INTEGER NOT NULL DEFAULT 1,
  engine TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'reserved',
  counted INTEGER NOT NULL DEFAULT 1,
  obligation INTEGER NOT NULL DEFAULT 0,
  tokens_in INTEGER,
  tokens_out INTEGER,
  cost_usd REAL,
  mirror_ref TEXT NOT NULL DEFAULT '',
  engine_at REAL,
  created_at REAL NOT NULL,
  settled_at REAL,
  CHECK (status IN ('reserved', 'running', 'ok', 'error', 'refunded', 'interrupted')),
  CHECK (counted IN (0, 1)),
  CHECK (obligation IN (0, 1))
);
CREATE UNIQUE INDEX IF NOT EXISTS agent_calls_reason_live ON agent_calls (reason_ref)
  WHERE status IN ('reserved', 'running', 'ok');
CREATE INDEX IF NOT EXISTS agent_calls_mirror ON agent_calls (mirror_ref);
CREATE INDEX IF NOT EXISTS agent_calls_open ON agent_calls (status, created_at);
CREATE INDEX IF NOT EXISTS agent_calls_agent ON agent_calls (agent_key, created_at);
CREATE TABLE IF NOT EXISTS agent_wake_reasons (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_key TEXT NOT NULL,
  context_ref TEXT NOT NULL,
  code TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  attempt INTEGER NOT NULL DEFAULT 0,
  ledger_ref TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  CHECK (status IN ('pending', 'claimed', 'served', 'superseded', 'failed'))
);
CREATE UNIQUE INDEX IF NOT EXISTS agent_wake_reasons_pending
  ON agent_wake_reasons (agent_key, context_ref, code) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS agent_wake_reasons_agent ON agent_wake_reasons (agent_key, context_ref, status);
CREATE TABLE IF NOT EXISTS agent_wake_sources (
  reason_id INTEGER NOT NULL,
  source_ref TEXT NOT NULL UNIQUE,
  group_ref TEXT NOT NULL DEFAULT '',
  added_at REAL NOT NULL,
  removed_at REAL,
  consumed_at REAL
);
CREATE INDEX IF NOT EXISTS agent_wake_sources_reason ON agent_wake_sources (reason_id);
CREATE INDEX IF NOT EXISTS agent_wake_sources_group ON agent_wake_sources (group_ref);
CREATE TABLE IF NOT EXISTS agent_pulse (
  agent_key TEXT NOT NULL,
  context_ref TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'awake',
  tier INTEGER NOT NULL DEFAULT 3,
  next_due_at REAL,
  estimate REAL NOT NULL DEFAULT 0,
  confidence REAL NOT NULL DEFAULT 0,
  n_eff REAL NOT NULL DEFAULT 0,
  last_eval_at REAL,
  last_change_dir INTEGER NOT NULL DEFAULT 0,
  last_change_at REAL,
  resumed_at REAL,
  max_tier INTEGER NOT NULL DEFAULT 1,
  scan_counter INTEGER NOT NULL DEFAULT 0,
  policy_version TEXT NOT NULL DEFAULT 'pulse.v1',
  updated_at REAL NOT NULL,
  PRIMARY KEY (agent_key, context_ref)
);
CREATE TABLE IF NOT EXISTS ceiling_state (
  name TEXT PRIMARY KEY,
  value REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ceiling_cursor (
  name TEXT PRIMARY KEY,
  at REAL NOT NULL,
  turn_id TEXT NOT NULL DEFAULT ''
);
"""

# Tables (and their order) that existed before A1. A1 must not change them; tests compare against this tuple.
PRE_A1_TABLES = (
    'intents',
    'goals',
    'goal_revisions',
    'goal_events',
    'outbox',
    'actions',
    'assessments',
    'evidence_links',
    'wakeups',
    'handoffs',
    'published',
    'experiments',
    'call_ledger',
)

# Columns that arrived after M2 on tables M2 already had. CREATE IF NOT EXISTS does not add them to an existing
# file, so they are added with ALTER TABLE (additive only).
#  - method_*: the goal's method ref. method_revision is the revision the method was proven on; any other revision
#    falls back to method_prev_ref (see R.effective_method). method_prev_revision is the revision the fallback ref
#    was really proven on (0 for the default method): reverting never stamps the current revision on an old ref.
#  - explore_used: turns spent on trials.


class ScopeError(Exception):
    """The principal may not touch this record (other brain, or the record does not exist)."""


class ConflictError(Exception):
    """`expected_revision` is stale: someone revised the goal first."""


class AgentStateError(Exception):
    """The agent registry is in a state that forbids this operation (e.g. enabling a `missing` agent)."""


class GrantError(AgentStateError):
    """A4: the goal needs a scope but holds no effective grant (awaiting the owner, revoked, or no revision grant).
    It is an authority refusal like AgentStateError, so every handler of agent-gate errors also frees the turn."""


_BACKUP_A1 = '.pre-a1.bak'
_BACKUP_A2 = '.pre-a2.bak'
_BACKUP_A3 = '.pre-a3.bak'
# Tables that arrived with A3 and A2. Older builds ignore them; the rollback tests run real old code on an
# upgraded file.
A3_TABLES = ('reactions', 'reaction_log', 'lessons', 'lesson_events', 'call_holds')
A2_TABLES = ('wake_reasons', 'wake_log', 'source_observations', 'heartbeat_state')
# A4: root scopes, revision grants, scope requests, turn bindings, submissions and the authority clock. They are
# created in the same transaction that freezes legacy goals, right after the A4 snapshot. Going back to an older
# build is only supported by restoring that snapshot; older builds never read these tables.
A4_BACKUP_SUFFIX = '.pre-a4'
A4_TABLES = (
    'grants',
    'grant_events',
    'scope_requests',
    'bindings',
    'submissions',
    'authority_clock',
)
_A4_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS grants (
      id TEXT PRIMARY KEY,
      kind TEXT NOT NULL,
      parent_id TEXT NOT NULL DEFAULT '',
      parent_generation INTEGER NOT NULL DEFAULT 0,
      brain_id TEXT NOT NULL,
      goal_id TEXT NOT NULL,
      revision INTEGER NOT NULL DEFAULT 0,
      agent_key TEXT NOT NULL,
      agent_config_version INTEGER NOT NULL,
      granted_by TEXT NOT NULL,
      source TEXT NOT NULL,
      source_ref_json TEXT NOT NULL DEFAULT '{}',
      actions_json TEXT NOT NULL,
      write_paths_json TEXT NOT NULL,
      read_paths_json TEXT NOT NULL,
      recipients_json TEXT NOT NULL DEFAULT '[]',
      status TEXT NOT NULL,
      generation INTEGER NOT NULL,
      seq INTEGER NOT NULL DEFAULT 0,
      created_at REAL NOT NULL,
      updated_at REAL NOT NULL)""",
    'CREATE TABLE IF NOT EXISTS authority_clock (id INTEGER PRIMARY KEY CHECK (id = 1), seq INTEGER NOT NULL)',
    'INSERT OR IGNORE INTO authority_clock (id, seq) VALUES (1, 0)',
    """CREATE UNIQUE INDEX IF NOT EXISTS grants_root_active ON grants (goal_id)
      WHERE kind = 'root' AND status = 'active'""",
    """CREATE UNIQUE INDEX IF NOT EXISTS grants_rev_active ON grants (goal_id, revision, parent_id)
      WHERE kind = 'revision' AND status = 'active'""",
    'CREATE INDEX IF NOT EXISTS grants_goal ON grants (goal_id, kind, status)',
    """CREATE TABLE IF NOT EXISTS grant_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      grant_id TEXT NOT NULL,
      kind TEXT NOT NULL,
      by TEXT NOT NULL,
      generation INTEGER NOT NULL,
      payload_json TEXT NOT NULL DEFAULT '{}',
      created_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS scope_requests (
      id TEXT PRIMARY KEY,
      goal_id TEXT NOT NULL,
      revision INTEGER NOT NULL,
      kind TEXT NOT NULL,
      path TEXT NOT NULL,
      agent_key TEXT NOT NULL,
      agent_config_version INTEGER NOT NULL,
      origin_ref TEXT NOT NULL,
      reason TEXT NOT NULL,
      status TEXT NOT NULL,
      decided_by TEXT NOT NULL DEFAULT '',
      decided_submission_id TEXT NOT NULL DEFAULT '',
      created_at REAL NOT NULL,
      decided_at REAL)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS scope_requests_pending ON scope_requests (goal_id)
      WHERE status = 'pending'""",
    'CREATE INDEX IF NOT EXISTS scope_requests_goal ON scope_requests (goal_id, revision)',
    """CREATE TABLE IF NOT EXISTS bindings (
      id TEXT PRIMARY KEY,
      goal_id TEXT NOT NULL,
      revision INTEGER NOT NULL,
      authority TEXT NOT NULL,
      grant_id TEXT NOT NULL DEFAULT '',
      grant_generation INTEGER NOT NULL DEFAULT 0,
      root_id TEXT NOT NULL DEFAULT '',
      root_generation INTEGER NOT NULL DEFAULT 0,
      scope_request_id TEXT NOT NULL DEFAULT '',
      agent_key TEXT NOT NULL,
      agent_config_version INTEGER NOT NULL,
      origin_kind TEXT NOT NULL,
      origin_ref TEXT NOT NULL,
      status TEXT NOT NULL,
      created_at REAL NOT NULL,
      closed_at REAL,
      UNIQUE (goal_id, revision, origin_kind, origin_ref))""",
    'CREATE INDEX IF NOT EXISTS bindings_origin ON bindings (origin_kind, origin_ref, status)',
    'CREATE INDEX IF NOT EXISTS bindings_goal ON bindings (goal_id, status)',
    """CREATE TABLE IF NOT EXISTS submissions (
      id TEXT PRIMARY KEY,
      brain_id TEXT NOT NULL,
      goal_id TEXT NOT NULL,
      revision INTEGER NOT NULL,
      binding_id TEXT NOT NULL,
      source TEXT NOT NULL,
      engine_json TEXT NOT NULL,
      path TEXT NOT NULL,
      draft_ref TEXT NOT NULL,
      sha256 TEXT NOT NULL,
      size INTEGER NOT NULL,
      normalized_em_dash INTEGER NOT NULL DEFAULT 0,
      evidence_id TEXT NOT NULL DEFAULT '',
      idem_key TEXT NOT NULL,
      fingerprint TEXT NOT NULL,
      derived_from TEXT NOT NULL DEFAULT '',
      publish_action_id TEXT NOT NULL DEFAULT '',
      adopted_at REAL,
      status TEXT NOT NULL,
      status_reason TEXT NOT NULL DEFAULT '',
      created_at REAL NOT NULL,
      updated_at REAL NOT NULL,
      hold_attempts INTEGER NOT NULL DEFAULT 0,
      hold_until REAL,
      UNIQUE (goal_id, idem_key))""",
    'CREATE INDEX IF NOT EXISTS submissions_goal ON submissions (goal_id, revision, status)',
    'CREATE INDEX IF NOT EXISTS submissions_binding ON submissions (binding_id, status)',
)
# A5: one maker agent and one reviewer agent per goal. New tables only; older builds ignore them and going back
# is only supported by restoring the A5_BACKUP_SUFFIX snapshot.
A5_BACKUP_SUFFIX = '.pre-a5'
# Fixed reviewers were later removed: an existing file is copied once before open goals lose their team.
REVIEW_REMOVED_BACKUP_SUFFIX = '.pre-review'
REVIEW_REMOVED = 'review_removed'
A5_TABLES = ('team_pairs', 'goal_team', 'team_calls', 'reviews')
TEAM_DEFAULT_CALLS = 8  # total turns of a goal that has a team
TEAM_ROLE_CAPS = (('maker', 4), ('reviewer', 4))
TEAM_MAX_ROUNDS = 2  # the 1st and 2nd valid needs_changes allow a fix, the 3rd blocks
# Review failures found before reserving: never retried automatically, they wait for a person.
REVIEW_FIXED = ('too_large', 'snapshot_mismatch', 'no_accepted')
# Block reasons owned by the team; detaching the team clears them.
TEAM_BLOCKS = (
    'review_rounds',
    'review_unknown',
    'review_input',
    'review_engine',
    'budget_maker',
    'budget_reviewer',
    'reviewer_off',
    'reviewer_missing',
    'reviewer_retired',
    'review_pending',
    'review_changes',
    'review_retry',
)
_A5_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS team_pairs (
      maker_agent_key TEXT PRIMARY KEY,
      brain_id TEXT NOT NULL,
      reviewer_agent_key TEXT NOT NULL,
      enabled INTEGER NOT NULL DEFAULT 1,
      config_version INTEGER NOT NULL DEFAULT 1,
      updated_at REAL NOT NULL,
      by TEXT NOT NULL,
      CHECK (maker_agent_key != reviewer_agent_key))""",
    """CREATE TABLE IF NOT EXISTS goal_team (
      goal_id TEXT PRIMARY KEY,
      maker_agent_key TEXT NOT NULL,
      reviewer_agent_key TEXT NOT NULL,
      reviewer_version_at_attach INTEGER NOT NULL,
      pair_config_version INTEGER NOT NULL,
      max_rounds INTEGER NOT NULL,
      status TEXT NOT NULL CHECK (status IN ('active', 'detached')),
      created_at REAL NOT NULL,
      detached_at REAL,
      detached_by TEXT)""",
    """CREATE TABLE IF NOT EXISTS team_calls (
      goal_id TEXT NOT NULL,
      role TEXT NOT NULL CHECK (role IN ('maker', 'reviewer')),
      cap INTEGER NOT NULL,
      used INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (goal_id, role),
      CHECK (used >= 0 AND used <= cap))""",
    """CREATE TABLE IF NOT EXISTS reviews (
      id TEXT PRIMARY KEY,
      goal_id TEXT NOT NULL,
      revision INTEGER NOT NULL,
      bundle_ref TEXT NOT NULL,
      accepted_ref TEXT NOT NULL,
      artifact_sha TEXT NOT NULL,
      snapshot_evidence_id TEXT NOT NULL,
      criteria_hash TEXT NOT NULL,
      reviewer_agent_key TEXT NOT NULL,
      reviewer_config_version INTEGER NOT NULL,
      action_id TEXT NOT NULL UNIQUE,
      seq INTEGER NOT NULL,
      charged INTEGER NOT NULL DEFAULT 1 CHECK (charged IN (0, 1)),
      status TEXT NOT NULL CHECK (status IN ('running', 'done', 'failed', 'cancelled')),
      verdict TEXT CHECK (verdict IN ('pass', 'needs_changes', 'unknown')),
      reason_code TEXT NOT NULL DEFAULT '',
      criteria_json TEXT,
      fixes TEXT,
      evidence_id TEXT,
      created_at REAL NOT NULL,
      finished_at REAL,
      UNIQUE (bundle_ref, seq))""",
    'CREATE INDEX IF NOT EXISTS reviews_goal_rev ON reviews (goal_id, revision, status)',
    'CREATE INDEX IF NOT EXISTS reviews_bundle_charged ON reviews (bundle_ref, charged)',
)
# Sources the host creates itself (no separate intake): publishing finishes them and stamps `adopted_at` at once.
HOST_SOURCES = ('background_text', 'republish')
# Non-final submission states. A `sealed` binding only closes once none of its submissions is left in one of them.
SUB_OPEN = ('awaiting_scope', 'candidate', 'publishing')


@dataclasses.dataclass(frozen=True)
class Principal:
    """Who is acting: `kind` is owner (the user, authenticated by the host) or agent. Built by the host only."""

    kind: str
    id: str
    brain_id: str

    @property
    def by(self) -> str:
        return self.kind + ':' + self.id


def _new_id(prefix: str) -> str:
    return '%s_%s' % (prefix, secrets.token_hex(6))


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _moment(now: Optional[float]) -> float:
    """The time a caller pinned (tests, replays), or the current time when it pinned none."""
    return time.time() if now is None else float(now)


def _insert(c, table: str, values: dict, conflict: str = ''):
    """INSERT one row given as {column: value}; `conflict` may be 'IGNORE'. Returns the cursor (`lastrowid`,
    `rowcount`)."""
    columns = ', '.join(values)
    marks = ', '.join('?' for _ in values)
    verb = 'INSERT OR ' + conflict if conflict else 'INSERT'
    return c.execute(f'{verb} INTO {table} ({columns}) VALUES ({marks})', tuple(values.values()))


def _one(c, sql: str, *params):
    return c.execute(sql, params).fetchone()


def _all(c, sql: str, *params) -> list:
    return c.execute(sql, params).fetchall()


def _default_db_path() -> Path:
    return Path(STATE_DIR) / 'resonance.sqlite3'


_SHARED: dict = {}
_SHARED_GUARD = threading.Lock()


def shared(path: Optional[Path] = None) -> 'GoalStore':
    """Return the single open store for a file, for callers that would otherwise build `GoalStore()` per call.

    Opening is deliberately expensive (backup, schema, migrations, reconcile passes and several write
    transactions) and should happen once per process. A store whose file vanished (reset, test) is reopened."""
    target = Path(path) if path else _default_db_path()
    cache_key = str(target)
    cached = _SHARED.get(cache_key)
    if cached is not None and target.is_file():
        return cached
    with _SHARED_GUARD:
        cached = _SHARED.get(cache_key)
        if cached is None or not target.is_file():
            cached = GoalStore(target)
            _SHARED[cache_key] = cached
        return cached


# Called with (brain, slug, agent key) right after an assistant got a new key.
AGENT_KEY_HOOKS: list = []


class GoalStore(GoalStoreLinks):
    # New goals get no maker/reviewer team by default; only the legacy A5 tests switch this on.
    attach_reviewer_teams = False

    _UPGRADE_SNAPSHOTS = (
        ('resonance_agents', _BACKUP_A1),
        ('wake_reasons', _BACKUP_A2),
        ('lessons', _BACKUP_A3),
        ('grants', A4_BACKUP_SUFFIX),
        ('team_pairs', A5_BACKUP_SUFFIX),
        ('review_migrations', REVIEW_REMOVED_BACKUP_SUFFIX),
        ('agent_calls', T2_BACKUP_SUFFIX),
    )

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else _default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for marker, suffix in self._UPGRADE_SNAPSHOTS:
            self._backup_before(marker, suffix)
        with self._reader() as c:
            existing = {
                row[0]
                for row in c.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                    " AND name IN ('goals', 'wake_reasons', 'grants')"
                )
            }
            c.executescript(_SCHEMA)
            c.executescript(_T2_SCHEMA)
            # The moment this file reached T2, written once. Ledger reconciliation never rebuilds group turns
            # settled before it, so old group history never counts toward the shared cap.
            c.execute(
                "INSERT OR IGNORE INTO ceiling_state (name, value) VALUES ('t2_migrated_at', ?)",
                (time.time(),),
            )
        with self._Tx(self) as c:
            # Tables of the goal units; the wake book comes further down, once the pulse rows exist.
            self.units.prepare(c)
            self.units.registry.fill_pulse(c)
        # T3 adaptive pulse: its tables and the one-off upgrade (every pulse row back to tier 3 with
        # resumed_at = upgrade time) run right here, before any new reaction can be recorded.
        import agent_pulse

        agent_pulse.ensure(self, force=True)
        had_goals = 'goals' in existing
        self._a4_migrate(freeze=had_goals and 'grants' not in existing)
        with self._Tx(self) as c:
            # A5 only adds tables; goals without a `goal_team` row keep running as in A4.
            for statement in _A5_SCHEMA:
                c.execute(statement)
            # Tables and the reasons rebuilt for goals of an older release come together or not at all.
            self.units.book.prepare(c)
        self._remove_fixed_reviewers()
        self.units.book.after_open()
        # A3: reconcile call holds on every open, including a re-upgrade after an older build ran.
        self.reconcile_holds()


    def _remove_fixed_reviewers(self) -> None:
        """Retire fixed reviewers, exactly once per file (tracked in `review_migrations`).

        Every maker/reviewer pair is switched off (config_version bumped) but kept as history. Each goal whose team
        is still active gets its team detached by 'host:review_removed' and its pending review wake reasons
        superseded. Open goals are PAUSED and lose team-owned blocks (back to `ready`): they neither resume nor finish
        by themselves, because the owner's `team_detach` wakes the goal and that wake may settle it as succeeded with
        nobody reviewing. A migration must never mark work as passed. Nothing is deleted; a `team_detached` event
        (with the previous run state and block) and a `paused` event record what happened, and the owner sees the goal
        under Needs you with Continue, edit, cancel or assign a check."""
        actor = 'host:review_removed'
        now = time.time()
        with self._Tx(self) as c:
            c.execute(
                'CREATE TABLE IF NOT EXISTS review_migrations (name TEXT PRIMARY KEY, done_at REAL NOT NULL, '
                "detail_json TEXT NOT NULL DEFAULT '{}')"
            )
            if _one(c, 'SELECT 1 FROM review_migrations WHERE name = ?', REVIEW_REMOVED):
                return
            disabled = c.execute(
                'UPDATE team_pairs SET enabled = 0, config_version = config_version + 1, updated_at = ?, by = ? '
                'WHERE enabled = 1',
                (now, actor),
            ).rowcount
            touched = []
            for team in _all(c, "SELECT * FROM goal_team WHERE status = 'active'"):
                goal_id = team['goal_id']
                goal = _one(c, 'SELECT * FROM goals WHERE id = ?', goal_id)
                c.execute(
                    "UPDATE goal_team SET status = 'detached', detached_at = ?, detached_by = ? "
                    "WHERE goal_id = ? AND status = 'active'",
                    (now, actor, goal_id),
                )
                if goal is not None:
                    self._unteam_goal(c, goal, team['reviewer_agent_key'], actor, now)
                    touched.append(goal['id'])
            _insert(
                c,
                'review_migrations',
                {
                    'name': REVIEW_REMOVED,
                    'done_at': now,
                    'detail_json': _dump({'pairs_disabled': disabled, 'goals': touched}),
                },
            )

    def _unteam_goal(self, c, goal, reviewer_key: str, actor: str, now: float) -> None:
        """Part of `_remove_fixed_reviewers` for one goal whose team was just detached."""
        before = {
            'reason': REVIEW_REMOVED,
            'prev_status': goal['status'],
            'prev_run_state': goal['run_state'],
            'prev_block': goal['block_reason'],
            'prev_paused': bool(goal['paused']),
            'reviewer_agent_key': reviewer_key,
        }
        _insert(
            c,
            'goal_events',
            {
                'goal_id': goal['id'],
                'revision': int(goal['revision']),
                'kind': 'team_detached',
                'source': 'host',
                'payload_json': _dump(before),
                'by': actor,
                'created_at': now,
            },
        )
        if goal['status'] != 'active':
            return
        c.execute(
            "UPDATE wake_reasons SET state = 'superseded', settled_at = ?, settled_by = 'review_removed' "
            "WHERE goal_id = ? AND state = 'pending' "
            "AND code IN ('review_due', 'review_retry', 'review_recheck')",
            (now, goal['id']),
        )
        team_owned = goal['block_reason'] in TEAM_BLOCKS
        c.execute(
            'UPDATE goals SET paused = 1, run_state = ?, block_reason = ?, updated_at = ? WHERE id = ?',
            (
                'ready' if team_owned else goal['run_state'],
                '' if team_owned else goal['block_reason'],
                now,
                goal['id'],
            ),
        )
        if not goal['paused']:
            _insert(
                c,
                'goal_events',
                {
                    'goal_id': goal['id'],
                    'kind': 'paused',
                    'source': 'host',
                    'payload_json': _dump({'reason': REVIEW_REMOVED}),
                    'by': actor,
                    'created_at': now,
                },
            )
        self._recompute_wake(c, goal['id'])

    def review_removed_goals(self) -> list:
        """Goals whose reviewer was removed by the upgrade, so the UI can explain why they are paused."""
        with self._reader() as c:
            done = _one(
                c, 'SELECT detail_json FROM review_migrations WHERE name = ?', REVIEW_REMOVED
            )
        if not done:
            return []
        return list(json.loads(done['detail_json']).get('goals') or [])

    def _backup_before(self, marker_table: str, suffix: str) -> None:
        """Snapshot an existing file the first time new code opens it, i.e. while it has `goals` but not yet
        `marker_table`, into `resonance.sqlite3<suffix>` next to it for manual recovery. SQLite's backup API also
        captures pages still in the WAL. A snapshot is never overwritten, and a brand-new file is not copied."""
        snapshot = self.path.with_name(self.path.name + suffix)
        if snapshot.exists() or not self.path.is_file():
            return
        if self.path.stat().st_size == 0:
            return
        with closing(sqlite3.connect(str(self.path), timeout=10)) as source:
            tables = [
                row[0]
                for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            ]
            if marker_table in tables or 'goals' not in tables:
                return
            partial = snapshot.with_name(snapshot.name + '.tmp')
            with closing(sqlite3.connect(str(partial))) as target:
                source.backup(target)
            os.replace(partial, snapshot)


    def _conn(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        # The journal mode is persisted in the file, so switch only when it is not WAL yet. Asking for WAL on every
        # connection waited on the write lock whenever someone else was writing, which froze the event loop.
        mode = db.execute('PRAGMA journal_mode').fetchone()[0]
        if str(mode).lower() != 'wal':
            db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def _reader(self):
        """Read-only connection that closes itself when the `with` block ends."""
        return closing(self._conn())

    class _Tx:
        """Write transaction: BEGIN IMMEDIATE on enter, COMMIT on success or ROLLBACK on error, then close.
        Taking the write lock up front keeps two turns from interleaving."""

        def __init__(self, store: 'GoalStore'):
            self.c = store._conn()

        def __enter__(self):
            try:
                self.c.execute('BEGIN IMMEDIATE')
            except BaseException:
                # No transaction was opened, so __exit__ will not run: close the connection here.
                self.c.close()
                raise
            return self.c

        def __exit__(self, exc_type, exc, trace):
            ending = 'ROLLBACK' if exc_type is not None else 'COMMIT'
            try:
                self.c.execute(ending)
            finally:
                self.c.close()
            return False

    @contextmanager
    def _goal_tx(self, p: Principal, goal_id: str):
        """A write transaction yielding the connection, or None when `p` cannot see the goal."""
        with self._Tx(self) as c:
            yield c if self._goal_row(c, p, goal_id) is not None else None

    @contextmanager
    def _owner_goal_tx(self, p: Principal, goal_id: str):
        """An owner-only write transaction on a goal that must exist: yields (connection, goal row)."""
        self._owner_only(p)
        with self._Tx(self) as c:
            yield c, self._require_goal(c, p, goal_id)

    def _read_seen_goal(self, p: Principal, goal_id: str, read, missing):
        """`read(connection)` on a reader when `p` can see the goal; `missing` otherwise."""
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return missing
            return read(c)

    # ---------------------------------------------------------------- agent registry (A1)
    # Agent keys are minted by the host and independent of the slug: a file with the same name inherits neither
    # authority nor goals. Every mutation is owner-only (through host APIs, no tool reaches here); each switch or
    # status change bumps `config_version` and appends a `resonance_agent_events` row.


    @staticmethod
    def _owner_only(p: Principal) -> None:
        if p.kind == 'owner':
            return
        raise PermissionError('chỉ chủ dự án mới đổi được sổ đăng ký agent')


    # ---------------------------------------------------------------- agent file origin, silent restore
    # A Store pack reinstalled after removal used to make every one of its agents ask "same assistant?". The host asks
    # because a file reappearing under an old name might be a different agent inheriting a running Auto. Two cases
    # leave nothing to decide, so the host settles them itself: the same pack put its own file back (`origin`), or
    # Auto is off and no goal is open (nothing can start).


    # ---------------------------------------------------------------- intents


    # ---------------------------------------------------------------- goals

    def _record(self, c, row) -> R.GoalRecord:
        stored = _one(
            c,
            'SELECT * FROM goal_revisions WHERE goal_id = ? AND revision = ?',
            row['id'],
            row['revision'],
        )
        frame = json.loads(stored['frame_json']) if stored else {}

        def listed(name):
            return tuple(frame.get(name) or ())

        return R.GoalRecord(
            id=row['id'],
            brain_id=row['brain_id'],
            owner=row['owner'],
            revision=row['revision'],
            output_root=row['output_root'],
            request_ref=row['request_ref'],
            intent_id=stored['intent_id'] if stored else '',
            session_id=row['session_id'],
            understanding=frame.get('understanding', ''),
            criteria=listed('criteria'),
            assumptions=listed('assumptions'),
            constraints=listed('constraints'),
            targets=listed('targets'),
            open_questions=listed('open_questions'),
            horizon=dict(frame.get('horizon') or {}),
            relevant_quote=frame.get('relevant_quote', ''),
            guards=listed('guards'),
            guard_seq=int(frame.get('guard_seq') or 0),
            stage=frame.get('stage', 'discovery'),
            mode=frame.get('mode', 'achieve'),
            status=row['status'],
            budget_calls=row['budget_calls'],
            calls_used=row['calls_used'],
            paused=bool(row['paused']),
            method_ref=row['method_ref'] or R.DEFAULT_METHOD,
            method_prev_ref=row['method_prev_ref'] or '',
            method_revision=int(row['method_revision'] or 0),
            explore_used=int(row['explore_used'] or 0),
            method_prev_revision=int(row['method_prev_revision'] or 0),
            agent_key=self._goal_agent(c, row['id']),
        )


    def _goal_row(self, c, p: Principal, goal_id: str):
        goal = _one(c, 'SELECT * FROM goals WHERE id = ?', goal_id)
        if goal is not None and goal['brain_id'] == p.brain_id:
            return goal
        return None

    def _require_goal(self, c, p: Principal, goal_id: str):
        goal = self._goal_row(c, p, goal_id)
        if goal is None:
            raise ScopeError('mục tiêu không tồn tại trong brain này')
        return goal

    @staticmethod
    def _goal_by_id(c, goal_id: str):
        return _one(c, 'SELECT * FROM goals WHERE id = ?', goal_id)


    @staticmethod
    def _log_event(c, goal_id: str, kind: str, payload_json: str, by: str, now: float, **extra):
        """Append a goal event; `extra` may carry revision, source, message_ref and idempotency_key."""
        values = {'goal_id': goal_id}
        values.update(extra)
        values.update(kind=kind, payload_json=payload_json, by=by, created_at=now)
        return _insert(c, 'goal_events', values)


    def _review_removed_ids(self, c) -> set:
        has_table = _one(
            c, "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'review_migrations'"
        )
        if not has_table:
            return set()
        done = _one(c, 'SELECT detail_json FROM review_migrations WHERE name = ?', REVIEW_REMOVED)
        if not done:
            return set()
        return set(json.loads(done['detail_json']).get('goals') or [])


    # ---------------------------------------------------------------- events and outbox


    # ================================================================ M3: schedule, run state, actions, evidence


    # ---------------------------------------------------------------- wake schedule
    # `wakeups` is the PHYSICAL schedule: one `work` row and one `observe` row per goal, kept so older builds can
    # still read it. The real source is `wake_reasons`: each reason has an identity, a class, an obligation slot, a
    # source revision and a due time. Events (origin=event) are deduplicated by their `source_ref`; timers
    # (origin=timer) get a fresh id each time and a new timer only replaces a pending one in the same slot. The
    # physical schedule is recomputed from the pending reasons (_recompute_wake).


    # ---------------------------------------------------------------- durable policy chain (A2)
    # Failure and progress streaks decide whether another model call is allowed, so they are NOT rebuilt from the
    # wake log (best effort, trimmed to 200 rows). Each (goal, revision) has one `heartbeat_state` row. A work
    # action's `begin_action` opens it (`open_action`) in the reserving transaction and `settle_attempt` closes it.
    # If the process dies between receipt and settlement the open attempt is FOLDED conservatively: a failed action
    # is one failure, a finished but unsettled one is one attempt without progress. No evidence, no extra turn.


    # ---------------------------------------------------------------- A2 upgrade and reconciliation


    # ---------------------------------------------------------------- run state and turn lease


    # ---------------------------------------------------------------- action ledger

    _SCOPE_REFUSALS = {
        'pending': 'scope_pending',
        'revoked': 'grant_revoked',
        'denied': 'scope_denied',
        'invalid': 'path_rejected',
    }

    @classmethod
    def _scope_refusal(cls, state: str) -> str:
        return cls._SCOPE_REFUSALS.get(state, 'grant_missing')


    # ---------------------------------------------------------------- method trials (M5)

    def begin_experiment(
        self,
        p: Principal,
        goal_id: str,
        revision: int,
        baseline_ref: str,
        candidate_ref: str,
        calls: int,
        explore_cap: int,
        payload: dict,
        now: Optional[float] = None,
        agent: Optional[dict] = None,
        lesson_id: Optional[str] = None,
        wake_reasons: Optional[list] = None,
    ) -> Optional[str]:
        """Record a trial and reserve ALL the turns it needs in the same transaction, within both the goal budget and
        its exploration share. Not enough room: None, nothing written, no trial.

        A1: `agent` = {agent_key, agent_config_version} PINS the authority of the whole trial (experiment_agents).
        Checked in the reserving transaction: the goal belongs to that key, which is active, enabled and at that
        version; otherwise AgentStateError. A goal owned by an assistant is refused when `agent` is missing."""
        now = _moment(now)
        calls = int(calls)
        revision = int(revision)
        with self._Tx(self) as c:
            goal = self._require_goal(c, p, goal_id)
            owner_key = self._goal_agent(c, goal_id)
            if owner_key or agent:
                pinned = agent or {}
                if pinned.get('agent_key') != owner_key:
                    raise AgentStateError(
                        'goal_agent_changed' if pinned else 'agent_intent_missing'
                    )
                refusal = self._agent_block(
                    c, p.brain_id, owner_key, pinned.get('agent_config_version')
                )
                if refusal:
                    raise AgentStateError(refusal)
            if goal['status'] != 'active' or int(goal['revision']) != revision:
                return None
            if self._team_row(c, goal_id) is not None:
                # A5: lane M is off for team goals, enforced here in the store (a trial would reserve outside the role
                # ledger). A lesson waiting for its trial records why.
                if lesson_id:
                    self._lesson_move(
                        c, lesson_id, ('trial_pending',), 'skipped', 'team_goal', 'host', now
                    )
                return None
            # A3: a lesson's trial also holds ONE product turn and needs budget for the whole round (trial, product
            # turn, spare turn), all checked in the reserving transaction.
            held = L.FOLLOWUP_CALLS if lesson_id else 0
            spare = RESERVED_ROUNDS if lesson_id else 0
            if lesson_id:
                lesson = _one(
                    c, 'SELECT * FROM lessons WHERE id = ? AND brain_id = ?', lesson_id, p.brain_id
                )
                if lesson is None or lesson['status'] != 'trial_pending':
                    return None
                if lesson['goal_id'] != goal_id or int(lesson['revision']) != revision:
                    return None
            if not _under_ceiling(c, calls + held):
                return None
            reserved = c.execute(
                'UPDATE goals SET calls_used = calls_used + ?, explore_used = explore_used + ?, updated_at = ? '
                'WHERE id = ? AND calls_used + ? <= budget_calls AND explore_used + ? <= ?',
                (calls + held, calls, now, goal_id, calls + held + spare, calls, int(explore_cap)),
            ).rowcount
            if reserved != 1:
                return None
            experiment_id = _new_id('exp')
            if lesson_id:
                started = self._lesson_move(
                    c,
                    lesson_id,
                    ('trial_pending',),
                    'trialing',
                    'trial_started',
                    'host',
                    now,
                    experiment_id=experiment_id,
                )
                if not started:
                    raise ConflictError('bài học không còn chờ thử')
                _insert(
                    c,
                    'call_holds',
                    {
                        'id': _new_id('hold'),
                        'goal_id': goal_id,
                        'revision': revision,
                        'experiment_id': experiment_id,
                        'lesson_id': lesson_id,
                        'purpose': 'method_followup',
                        'status': 'held',
                        'created_at': now,
                        'updated_at': now,
                    },
                )
                if wake_reasons:
                    self._serve(c, goal_id, wake_reasons, 'trial:' + experiment_id, now)
            _insert(
                c,
                'experiments',
                {
                    'id': experiment_id,
                    'goal_id': goal_id,
                    'revision': revision,
                    'baseline_ref': baseline_ref,
                    'candidate_ref': candidate_ref,
                    'status': 'running',
                    'calls_reserved': calls,
                    'payload_json': _dump(payload or {}),
                    'created_at': now,
                    'updated_at': now,
                },
            )
            if owner_key:
                _insert(
                    c,
                    'experiment_agents',
                    {
                        'experiment_id': experiment_id,
                        'goal_id': goal_id,
                        'agent_key': owner_key,
                        'agent_config_version': int(agent['agent_config_version']),
                        'created_at': now,
                    },
                )
            # A4: a scoped goal's trial pins its revision grant to an `experiment` binding that the trial gate
            # re-checks on every trial turn. No grant: no reservation, no trial.
            scope = self._scope_state(c, goal)['state']
            if scope != 'none':
                if scope != 'granted':
                    raise GrantError(self._scope_refusal(scope))
                binding, refusal = self._open_binding(
                    c,
                    goal,
                    revision,
                    'experiment',
                    experiment_id,
                    owner_key,
                    int((agent or {}).get('agent_config_version') or 0),
                    now,
                )
                if binding is None:
                    raise GrantError(refusal)
            started_note = {
                'experiment_id': experiment_id,
                'baseline_ref': baseline_ref,
                'candidate_ref': candidate_ref,
                'calls': calls,
            }
            self._log_event(
                c,
                goal_id,
                'experiment_started',
                _dump(started_note),
                p.by,
                now,
                revision=revision,
                source='host',
            )
            return experiment_id

    def release_trial_call(self, p: Principal, goal_id: str, n: int = 1) -> None:
        """Return reserved trial turns whose model call never happened (engine blocked, turn never started)."""
        count = max(0, int(n))
        if count == 0:
            return
        with self._Tx(self) as c:
            c.execute(
                'UPDATE goals SET calls_used = MAX(0, calls_used - ?), explore_used = MAX(0, explore_used - ?) '
                'WHERE id = ? AND brain_id = ?',
                (count, count, goal_id, p.brain_id),
            )

    def finish_experiment(
        self,
        p: Principal,
        experiment_id: str,
        verdict: str,
        reason: str,
        payload: dict,
        refund: int = 0,
        apply: bool = False,
    ) -> dict:
        """Settle a trial, including when the candidate loses. Only a running trial is settled (exactly once).
        `refund` returns the turns reserved for trial steps that never started, in the same transaction.

        `apply` (eligible verdicts only) switches the method IN the same transaction after re-checking every run
        condition SQLite can see (_method_change_blocked). If blocked, the trial settles as `inconclusive` (reason
        stopped or goal_reframed) instead of leaving an eligible but unapplied trial behind. Returns {finished,
        verdict, reason, applied, detail}."""
        now = time.time()
        with self._Tx(self) as c:
            trial = _one(
                c,
                'SELECT ex.* FROM experiments AS ex JOIN goals AS g ON g.id = ex.goal_id WHERE ex.id = ? AND g.brain_id = ?',
                experiment_id,
                p.brain_id,
            )
            if trial is None:
                raise ScopeError('phép thử không tồn tại trong brain này')
            if trial['status'] != 'running':
                return {
                    'finished': False,
                    'verdict': trial['verdict'],
                    'reason': trial['reason'],
                    'applied': False,
                }
            goal_id = trial['goal_id']
            applied = False
            detail = ''
            # A3: the lesson tied to this trial, if any, is checked inside the settling transaction before the method
            # changes, so an owner's earlier Dismiss wins over applying.
            lesson = _one(
                c,
                "SELECT * FROM lessons WHERE experiment_id = ? AND lane = 'method'",
                experiment_id,
            )
            if apply and verdict == 'eligible':
                goal = self._goal_by_id(c, goal_id)
                blocked = self._method_change_blocked(
                    c, goal, int(trial['revision']), trial['baseline_ref'], experiment_id
                )
                if blocked:
                    reason, detail = blocked
                    verdict = 'inconclusive'
                elif lesson is not None and not self._lesson_move(
                    c, lesson['id'], ('trialing',), 'active', 'trial_eligible', 'host', now
                ):
                    status_now = _one(c, 'SELECT status FROM lessons WHERE id = ?', lesson['id'])[0]
                    detail = 'bài học đã %s' % status_now
                    verdict = 'inconclusive'
                    reason = 'lesson_dismissed'
                else:
                    self._set_method(
                        c,
                        p,
                        goal,
                        trial['baseline_ref'],
                        trial['candidate_ref'],
                        int(trial['revision']),
                        experiment_id,
                        now,
                    )
                    applied = True
            if lesson is not None and not applied:
                outcome = 'rejected' if verdict == 'rejected' else 'unknown'
                self._lesson_move(c, lesson['id'], ('trialing',), outcome, reason, 'host', now)
            merged = dict(json.loads(trial['payload_json'] or '{}'))
            merged.update(payload or {})
            if detail:
                merged['stop_detail'] = detail
            c.execute(
                "UPDATE experiments SET status = 'finished', verdict = ?, reason = ?, payload_json = ?, applied = ?, "
                'updated_at = ? WHERE id = ?',
                (verdict, reason, _dump(merged), int(applied), now, experiment_id),
            )
            give_back = max(0, int(refund))
            if give_back:
                c.execute(
                    'UPDATE goals SET calls_used = MAX(0, calls_used - ?), explore_used = MAX(0, explore_used - ?) '
                    'WHERE id = ?',
                    (give_back, give_back, goal_id),
                )
            for hold in _all(
                c,
                "SELECT * FROM call_holds WHERE experiment_id = ? AND status = 'held'",
                experiment_id,
            ):
                if applied:
                    # The product turn using the new method: one event reason, run exactly once.
                    self._rearm_hold(c, hold, now)
                else:
                    self._release_hold(c, hold, ('trial_' + str(reason))[:40], now)
            outcome_note = {
                'experiment_id': experiment_id,
                'verdict': verdict,
                'reason': reason,
                'applied': applied,
            }
            self._log_event(
                c,
                goal_id,
                'experiment_finished',
                _dump(outcome_note),
                p.by,
                now,
                revision=trial['revision'],
                source='host',
            )
            return {
                'finished': True,
                'verdict': verdict,
                'reason': reason,
                'applied': applied,
                'detail': detail,
            }

    # The only REAL latch a method change may not cross: a tripped guard, reopened by the user alone. The other flags
    # the gate writes (feature_off, fit_rejected, guard_unknown) are just the last OBSERVATION and may be stale once
    # the switch is back on or the user says "that's right"; their real conditions are re-checked on the spot.
    _HARD_STOPS = ('guard',)
    TRANSIENT_BLOCKS = (
        'feature_off',
        'fit_rejected',
        'guard_unknown',
        'agent_off',
        'agent_changed',
    )

    def clear_transient_block(
        self, p: Principal, goal_id: str, reasons: tuple = TRANSIENT_BLOCKS
    ) -> bool:
        """Sync state after the gate just re-checked current conditions and let the goal pass: clear a stale
        observation flag (compare-and-set on that exact flag) without touching guard latches, pauses, pending user
        approval or an exhausted budget."""
        stale = tuple(flag for flag in reasons if flag in self.TRANSIENT_BLOCKS)
        if not stale:
            return False
        marks = ', '.join('?' for _ in stale)
        with self._Tx(self) as c:
            cleared = c.execute(
                "UPDATE goals SET run_state = 'ready', block_reason = '', updated_at = ? "
                f'WHERE id = ? AND brain_id = ? AND block_reason IN ({marks})',
                (time.time(), goal_id, p.brain_id, *stale),
            )
            return cleared.rowcount == 1

    def experiment_agent(self, p: Principal, experiment_id: str) -> Optional[dict]:
        with self._reader() as c:
            pin = _one(
                c,
                'SELECT ea.* FROM experiment_agents AS ea JOIN goals AS g ON g.id = ea.goal_id '
                'WHERE ea.experiment_id = ? AND g.brain_id = ?',
                experiment_id,
                p.brain_id,
            )
        if pin is None:
            return None
        return {
            'agent_key': pin['agent_key'],
            'agent_config_version': int(pin['agent_config_version']),
        }

    def _method_change_blocked(
        self, c, row, revision: int, baseline_ref: str, experiment_id: Optional[str] = None
    ) -> Optional[tuple]:
        """Why the method may NOT change right now, inside the open transaction: (code, detail) or None. The brain
        switch and guards are files the caller checked just before; this covers the SQLite side using CURRENT state
        rather than old observation flags: still active, same revision, not paused, no guard latch, the revision's
        LATEST fit feedback is not "not what I meant", and the current method is still the trial baseline."""
        if row is None or row['status'] != 'active':
            return 'stopped', 'mục tiêu không còn active'
        if int(revision) != int(row['revision']):
            return 'goal_reframed', 'mục tiêu đã sang revision khác'
        if row['paused']:
            return 'stopped', 'người dùng đang tạm dừng mục tiêu'
        owner_key = self._goal_agent(c, row['id'])
        pin = None
        if experiment_id:
            pin = _one(
                c,
                'SELECT * FROM experiment_agents WHERE experiment_id = ?',
                str(experiment_id or ''),
            )
        if owner_key and (pin is None or pin['agent_key'] != owner_key):
            # A trial without the owning assistant's pinned authority never applies to that assistant's goal.
            return 'stopped', 'phép thử không mang quyền của trợ lý sở hữu'
        refusal = self._agent_block(
            c, row['brain_id'], owner_key, None if pin is None else pin['agent_config_version']
        )
        if refusal:
            # A1: the owning agent must still be active, enabled and at the trial's version right here; switching it
            # off and on during the trial is a new version, so a result under the old authority is not applied.
            return 'stopped', 'trợ lý của mục tiêu chưa cho phép (%s)' % refusal
        if row['block_reason'] in self._HARD_STOPS:
            return 'stopped', 'mục tiêu đang bị chặn: %s' % row['block_reason']
        latest_fit = _one(
            c,
            'SELECT kind FROM goal_events WHERE goal_id = ? AND revision = ? '
            "AND kind IN ('feedback.goal_fit_confirmed', 'feedback.goal_fit_rejected') ORDER BY id DESC LIMIT 1",
            row['id'],
            int(revision),
        )
        if latest_fit is not None and latest_fit['kind'] == 'feedback.goal_fit_rejected':
            return 'stopped', 'người dùng nói cách hiểu chưa đúng'
        if baseline_ref != R.effective_method(self._record(c, row)):
            return 'stopped', 'cách làm hiện tại không còn là baseline của phép thử'
        return None

    def _set_method(
        self,
        c,
        p: Principal,
        row,
        from_ref: str,
        to_ref: str,
        revision: int,
        experiment_id: str,
        now: float,
    ) -> None:
        # The fallback ref keeps exactly the scope it was proven on: 0 (always allowed) for the default method,
        # otherwise its own revision. Its scope is never inferred from the current revision.
        fallback_scope = int(row['method_revision'] or 0) if from_ref != R.DEFAULT_METHOD else 0
        c.execute(
            'UPDATE goals SET method_ref = ?, method_prev_ref = ?, method_revision = ?, method_prev_revision = ?, '
            'updated_at = ? WHERE id = ?',
            (to_ref, from_ref, int(revision), fallback_scope, now, row['id']),
        )
        change = {'from': from_ref, 'to': to_ref, 'experiment_id': experiment_id}
        self._log_event(
            c,
            row['id'],
            'method_changed',
            _dump(change),
            p.by,
            now,
            revision=int(revision),
            source='host',
        )

    @staticmethod
    def _experiment(r) -> dict:
        view = {
            key: r[key]
            for key in (
                'id',
                'goal_id',
                'revision',
                'baseline_ref',
                'candidate_ref',
                'status',
                'verdict',
                'reason',
                'calls_reserved',
            )
        }
        view['applied'] = bool(r['applied'])
        view['payload'] = json.loads(r['payload_json'] or '{}')
        view['created_at'] = r['created_at']
        return view

    def experiments(self, p: Principal, goal_id: str, limit: Optional[int] = None) -> list:
        """The goal's trials, newest first; `limit` keeps only that many (the card shows three)."""
        query = 'SELECT * FROM experiments WHERE goal_id = ? ORDER BY created_at DESC, rowid DESC'
        params: list = [goal_id]
        if limit is not None:
            query += ' LIMIT ?'
            params.append(int(limit))
        return self._read_seen_goal(p, goal_id, lambda c: [self._experiment(row) for row in _all(c, query, *params)], [])

    def apply_method(
        self,
        p: Principal,
        goal_id: str,
        expected_revision: int,
        from_ref: str,
        to_ref: str,
        experiment_id: str,
    ) -> None:
        """Switch the goal's method. An agent may only do so with a finished, eligible, unapplied trial of exactly
        this revision and method pair, while the current method is still that trial's baseline (compare-and-set).
        The old ref is kept for reverting."""
        now = time.time()
        revision = int(expected_revision)
        with self._Tx(self) as c:
            goal = self._require_goal(c, p, goal_id)
            # A1: applying a method acts on the goal, so its owning agent must be active and enabled right here.
            refusal = self._agent_block(c, p.brain_id, self._goal_agent(c, goal_id))
            if refusal:
                raise AgentStateError(refusal)
            trial = _one(
                c, 'SELECT * FROM experiments WHERE id = ? AND goal_id = ?', experiment_id, goal_id
            )
            matches = (
                trial is not None
                and trial['verdict'] == 'eligible'
                and trial['status'] == 'finished'
                and not trial['applied']
                and int(trial['revision']) == revision
                and trial['baseline_ref'] == from_ref
                and trial['candidate_ref'] == to_ref
            )
            if not matches:
                raise R.GoalRejected('không có phép thử eligible khớp để đổi cách làm')
            blocked = self._method_change_blocked(c, goal, revision, from_ref, experiment_id)
            if blocked:
                raise ConflictError(blocked[1])
            self._set_method(c, p, goal, from_ref, to_ref, revision, experiment_id, now)
            c.execute(
                'UPDATE experiments SET applied = 1, updated_at = ? WHERE id = ?',
                (now, experiment_id),
            )

    def revert_method(self, p: Principal, goal_id: str, seen_revision: Optional[int] = None) -> str:
        """Owner goes back to the previous method. The fallback ref keeps EXACTLY the scope it was proven on (the
        current revision is never stamped on it), so when that scope is not the current revision the effective
        method is the default. Returns the effective method afterwards."""
        if p.kind != 'owner':
            raise PermissionError('chỉ người dùng mới quay lại cách làm cũ')
        now = time.time()
        with self._Tx(self) as c:
            goal = self._require_goal(c, p, goal_id)
            fallback = goal['method_prev_ref'] or ''
            if not fallback:
                raise R.GoalRejected('mục tiêu chưa đổi cách làm nào để quay lại')
            c.execute(
                "UPDATE goals SET method_ref = ?, method_prev_ref = '', method_revision = ?, method_prev_revision = 0, "
                'updated_at = ? WHERE id = ?',
                (fallback, int(goal['method_prev_revision'] or 0), now, goal_id),
            )
            note = {'from': goal['method_ref'], 'to': fallback, 'seen_revision': seen_revision}
            self._log_event(
                c,
                goal_id,
                'method_reverted',
                _dump(note),
                p.by,
                now,
                revision=goal['revision'],
                source='owner',
            )
            # A3: lessons behind the dropped method are revoked and their held turns returned.
            dropped = _all(
                c,
                "SELECT id FROM lessons WHERE goal_id = ? AND lane = 'method' AND status = 'active' AND to_value = ?",
                goal_id,
                goal['method_ref'],
            )
            for lesson in dropped:
                for hold in _all(
                    c,
                    "SELECT * FROM call_holds WHERE lesson_id = ? AND status = 'held'",
                    lesson['id'],
                ):
                    self._release_hold(c, hold, 'owner_revert', now)
                self._lesson_move(
                    c, lesson['id'], ('active',), 'revoked', 'owner_revert', p.by, now
                )
            return R.effective_method(self._record(c, self._goal_by_id(c, goal_id)))

    # ---------------------------------------------------------------- ledger of goal-less calls (planner)


    # Bounded reads for the goal card: it only needs the newest action of one kind and the last few timeline rows,
    # so the full history is never loaded and trimmed. Ordering matches actions() (created_at, seq).


    # ---------------------------------------------------------------- evidence, assessments, published output


    def published(self, p: Principal, goal_id: str, path: str) -> Optional[dict]:
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return None
            found = _one(c, 'SELECT * FROM published WHERE goal_id = ? AND path = ?', goal_id, path)
        return dict(found) if found else None

    # ================================================================ chat-turn handoff
    # A revision planned or revised inside a chat turn has ONE handoff row: `pending` until that turn hands over
    # (`done`), or until execution passes to background work (`expired`: the turn is gone or its owning process
    # died). Transitions happen inside transactions, so a handoff arriving after background work took over is
    # refused, and vice versa.


    @staticmethod
    def _handoff_binding(c, goal_id: str, revision: int, message_ref: str):
        return _one(
            c,
            "SELECT * FROM bindings WHERE goal_id = ? AND revision = ? AND origin_kind = 'handoff' AND origin_ref = ?",
            goal_id,
            int(revision),
            str(message_ref),
        )

    def _observed_block(self, c, row, revision: int, message_ref: str, adopt: dict) -> str:
        """Why an in-place Write may NOT be adopted under A4 authority ('' = it may; goals without scope pass)."""
        if self._scope_state(c, row)['state'] == 'none':
            return ''
        binding = self._handoff_binding(c, row['id'], revision, message_ref)
        refusal = self._binding_block(c, binding, finishing=True)
        if refusal:
            return 'binding_' + refusal
        target = G.path_key(row['brain_id'], adopt.get('path')) or ''
        if G.allows(self._binding_grant(c, binding), 'publish', target):
            return ''
        return 'binding_path_not_in_scope'


    def set_published(
        self, p: Principal, goal_id: str, path: str, sha256: str, action_id: str
    ) -> None:
        with self._Tx(self) as c:
            self._require_goal(c, p, goal_id)
            self._set_published_c(c, goal_id, path, sha256, action_id, time.time())


    # ================================================================ M4: user feedback and commands


    # ================================================================ A3: reactions, lessons, call holds
    # Reactions never open a model turn or touch the schedule. A lesson has a source, a scope, a status and a way to
    # be revoked. A turn held for the product step goes held -> attached -> used, or -> released, exactly once.

    @staticmethod
    def _lesson(r) -> dict:
        view = dict(r)
        view['evidence'] = json.loads(view.pop('evidence_json', None) or '{}')
        return view

    @staticmethod
    def _lesson_event(
        c, lesson_id: str, brain_id: str, kind: str, by: str, payload: dict, now: float
    ) -> None:
        _insert(
            c,
            'lesson_events',
            {
                'lesson_id': lesson_id,
                'brain_id': brain_id,
                'kind': kind,
                'by': str(by or ''),
                'payload_json': _dump(payload or {}),
                'created_at': float(now),
            },
        )

    @classmethod
    def _lesson_move(
        cls,
        c,
        lesson_id: str,
        from_statuses: tuple,
        to: str,
        reason: str,
        by: str,
        now: float,
        **cols,
    ) -> bool:
        """Move a lesson by compare-and-set on the set of source statuses; True when exactly one row moved."""
        assignments = ''.join(f', {name} = ?' for name in cols)
        marks = ', '.join('?' for _ in from_statuses)
        moved = c.execute(
            f'UPDATE lessons SET status = ?, status_reason = ?, updated_at = ?{assignments} '
            f'WHERE id = ? AND status IN ({marks})',
            (to, str(reason or '')[:80], float(now), *cols.values(), lesson_id, *from_statuses),
        ).rowcount
        if moved != 1:
            return False
        brain_id = _one(c, 'SELECT brain_id FROM lessons WHERE id = ?', lesson_id)['brain_id']
        cls._lesson_event(
            c, lesson_id, brain_id, to, by, {'reason': reason, 'from': list(from_statuses)}, now
        )
        return True

    def _insert_lesson(
        self,
        c,
        brain_id: str,
        agent_key: str,
        lane: str,
        key: str,
        from_value: str,
        to_value: str,
        status: str,
        now: float,
        *,
        reason: str = '',
        scope: str = 'agent',
        goal_id: str = '',
        revision: int = 0,
        evidence: Optional[dict] = None,
        base_lesson_id: str = '',
        expires_at: Optional[float] = None,
    ) -> Optional[str]:
        """Write a proposal or lesson. The `lessons_pending_one` index keeps at most one pending proposal per key and
        scope; when one already exists nothing is written (None), restarts included."""
        lesson_id = _new_id('ls')
        row = {
            'id': lesson_id,
            'brain_id': brain_id,
            'agent_key': agent_key,
            'lane': lane,
            'key': key,
            'from_value': from_value,
            'to_value': to_value,
            'base_lesson_id': base_lesson_id,
            'scope': scope,
            'goal_id': goal_id,
            'revision': int(revision),
            'status': status,
            'status_reason': str(reason or '')[:80],
            'policy_version': L.POLICY_VERSION,
            'evidence_json': _dump(evidence or {}),
            'expires_at': expires_at,
            'created_at': now,
            'updated_at': now,
        }
        try:
            _insert(c, 'lessons', row)
        except sqlite3.IntegrityError:
            return None
        self._lesson_event(
            c,
            lesson_id,
            brain_id,
            status,
            'host',
            {'reason': reason, 'key': key, 'to': to_value},
            now,
        )
        return lesson_id

    # ---------------------------------------------------------------- call holds

    def _hold_valid(self, c, h) -> str:
        """'' while the hold can still serve the product turn; otherwise why not."""
        goal = self._goal_by_id(c, h['goal_id'])
        if goal is None or goal['status'] != 'active':
            return 'goal_closed'
        if int(h['revision']) != int(goal['revision']):
            return 'reframed'
        trial = _one(c, 'SELECT status, applied FROM experiments WHERE id = ?', h['experiment_id'])
        if trial is None or not trial['applied'] or trial['status'] != 'finished':
            return 'not_applied'
        lesson = _one(c, 'SELECT status, to_value FROM lessons WHERE id = ?', h['lesson_id'])
        if lesson is None:
            return 'lesson_missing'
        if lesson['status'] != 'active':
            return 'lesson_' + lesson['status']
        if lesson['to_value'] != R.effective_method(self._record(c, goal)):
            return 'reverted_outside'
        return ''

    def _valid_hold(self, c, goal_id: str, revision: int):
        candidates = _all(
            c,
            "SELECT * FROM call_holds WHERE goal_id = ? AND revision = ? AND status = 'held' ORDER BY created_at",
            goal_id,
            int(revision),
        )
        return next((hold for hold in candidates if not self._hold_valid(c, hold)), None)

    def _method_notice(self, c, experiment_id: str, extra: dict, now: float) -> None:
        """The mandatory `goal.method_changed` notice, once per trial: after the product turn, or when the hold is
        returned before running. Applied trials only."""
        trial = _one(c, 'SELECT * FROM experiments WHERE id = ?', experiment_id)
        if trial is None or not trial['applied']:
            return
        goal = _one(c, 'SELECT revision FROM goals WHERE id = ?', trial['goal_id'])
        cases = []
        for result in json.loads(trial['payload_json'] or '{}').get('results') or []:
            cases.append(
                {
                    'case_id': result.get('case_id'),
                    'split': result.get('split'),
                    'baseline': (result.get('baseline') or {}).get('verdict'),
                    'candidate': (result.get('candidate') or {}).get('verdict'),
                }
            )
        body = {
            'revision': int(goal['revision'] if goal else trial['revision']),
            'experiment_id': experiment_id,
            'from': trial['baseline_ref'],
            'to': trial['candidate_ref'],
            'cases': cases,
            'trial_calls': int(trial['calls_reserved']),
            **(extra or {}),
        }
        _insert(
            c,
            'outbox',
            {
                'goal_id': trial['goal_id'],
                'kind': 'goal.method_changed',
                'payload_json': _dump(body),
                'created_at': now,
                'idem': 'method_changed:' + experiment_id,
            },
            conflict='IGNORE',
        )

    def _release_hold(self, c, h, why: str, now: float) -> bool:
        """Return a hold EXACTLY once (compare-and-set held -> released), give the turn back and settle its pending
        product reason."""
        at = float(now)
        released = c.execute(
            "UPDATE call_holds SET status = 'released', updated_at = ? WHERE id = ? AND status = 'held'",
            (at, h['id']),
        ).rowcount
        if released != 1:
            return False
        goal_id = h['goal_id']
        c.execute(
            'UPDATE goals SET calls_used = MAX(0, calls_used - 1), updated_at = ? WHERE id = ?',
            (at, goal_id),
        )
        c.execute(
            "UPDATE wake_reasons SET state = 'superseded', settled_at = ?, settled_by = ? "
            "WHERE goal_id = ? AND code = 'method_followup' AND state = 'pending' AND source_ref LIKE ?",
            (at, ('hold_released:' + str(why))[:80], goal_id, 'hold:%s:%%' % h['id']),
        )
        self._method_notice(c, h['experiment_id'], {'result': 'not_run', 'reason': why}, now)
        self._recompute_wake(c, goal_id)
        return True

    def _rearm_hold(self, c, h, now: float) -> None:
        previous = int(h['gen'])
        generation = previous + 1
        bumped = c.execute(
            "UPDATE call_holds SET gen = ?, updated_at = ? WHERE id = ? AND status = 'held' AND gen = ?",
            (generation, float(now), h['id'], previous),
        ).rowcount
        if bumped != 1:
            return
        brain_id = _one(c, 'SELECT brain_id FROM goals WHERE id = ?', h['goal_id'])['brain_id']
        self._reason_event(
            c,
            h['goal_id'],
            brain_id,
            'method_followup',
            'hold:%s:%d' % (h['id'], generation),
            int(h['revision']),
            due_at=float(now),
        )

    def _relabel_lesson(self, c, h, why: str, now: float) -> None:
        """Rewrite a lane-M lesson to match reality once its hold is no longer valid (an older build reverted the
        method or the understanding changed while it ran)."""
        target = {'reframed': 'out_of_scope', 'reverted_outside': 'revoked'}.get(why)
        if target:
            self._lesson_move(c, h['lesson_id'], ('active',), target, why, 'host', now)

    def _close_goal_holds(
        self, c, goal_id: str, why: str, now: float, revision: Optional[int] = None
    ) -> None:
        """The goal ended, was cancelled or moved to a new revision: return every `held` hold (attached ones are
        reconciled once their action settles), skip pending lane-M proposals, and mark the active lesson out of
        scope on a reframe."""
        scope_sql = '' if revision is None else ' AND revision = ?'
        scope_args = () if revision is None else (int(revision),)
        for hold in _all(
            c,
            f"SELECT * FROM call_holds WHERE goal_id = ? AND status = 'held'{scope_sql}",
            goal_id,
            *scope_args,
        ):
            self._release_hold(c, hold, why, now)
        lessons = _all(
            c,
            "SELECT id, status FROM lessons WHERE goal_id = ? AND lane = 'method' "
            f"AND status IN ('trial_pending', 'active'){scope_sql}",
            goal_id,
            *scope_args,
        )
        for lesson in lessons:
            if lesson['status'] == 'trial_pending':
                self._lesson_move(c, lesson['id'], ('trial_pending',), 'skipped', why, 'host', now)
            elif why == 'reframed':
                self._lesson_move(c, lesson['id'], ('active',), 'out_of_scope', why, 'host', now)

    @staticmethod
    def _skip_reason(by: str) -> str:
        if by.startswith('act_'):
            return 'new_feedback'
        if by.startswith('trial_'):
            return by[len('trial_') :][:40]
        return by[:40]

    def _settle_learning_reasons(
        self, c, goal_id: str, ids, by: str, now: float, attached_hold: str = ''
    ) -> None:
        """A `method_followup` or `method_trial` reason was just served by a path that does NOT use it: return the
        hold (the product turn is no longer needed) or skip the trial proposal, in the serving transaction. That way a
        `held` hold always comes with a pending reason, unless an older build served it (rebuilt by reconciliation)."""
        wanted = [int(reason_id) for reason_id in ids or ()]
        if not wanted:
            return
        served_by = str(by)
        marks = ', '.join('?' for _ in wanted)
        rows = _all(
            c,
            f'SELECT code, source_ref FROM wake_reasons WHERE goal_id = ? AND id IN ({marks}) '
            "AND code IN ('method_followup', 'method_trial')",
            goal_id,
            *wanted,
        )
        for row in rows:
            ref = str(row['source_ref'] or '')
            if row['code'] == 'method_followup':
                if not ref.startswith('hold:'):
                    continue
                hold_id = ref.split(':')[1]
                if hold_id == attached_hold:
                    continue
                hold = _one(c, 'SELECT * FROM call_holds WHERE id = ?', hold_id)
                if hold is not None and hold['status'] == 'held':
                    self._release_hold(c, hold, ('served:' + served_by)[:60], now)
            elif row['code'] == 'method_trial':
                if ref.startswith('lesson:') and not served_by.startswith('trial:'):
                    lesson_id = ref.split(':', 1)[1]
                    self._lesson_move(
                        c,
                        lesson_id,
                        ('trial_pending',),
                        'skipped',
                        self._skip_reason(served_by),
                        'host',
                        now,
                    )

    def _reconcile_hold(self, c, h, now: float) -> int:
        """One row of the hold reconciliation table. Work in flight is respected: a `running` action or a `running`
        trial is left alone (A2 reconciliation settles them once the lease expires). Every step is a compare-and-set,
        so repeated runs never refund twice."""
        at = float(now)
        if h['status'] == 'attached':
            action = _one(
                c, 'SELECT status, receipt_json FROM actions WHERE id = ?', h['action_id']
            )
            if action is not None and action['status'] == 'running':
                return 0
            never_ran = action is None or (
                action['status'] == 'cancelled'
                and str(json.loads(action['receipt_json'] or '{}').get('error_code') or '')
                == 'not_run'
            )
            if not never_ran:
                c.execute(
                    "UPDATE call_holds SET status = 'used', updated_at = ? "
                    "WHERE id = ? AND status = 'attached' AND action_id = ?",
                    (at, h['id'], h['action_id']),
                )
                return 1
            c.execute(
                "UPDATE call_holds SET status = 'held', action_id = '', gen = gen + 1, updated_at = ? "
                "WHERE id = ? AND status = 'attached' AND action_id = ?",
                (at, h['id'], h['action_id']),
            )
            h = _one(c, 'SELECT * FROM call_holds WHERE id = ?', h['id'])
        if h['status'] != 'held':
            return 0
        trial = _one(c, 'SELECT status FROM experiments WHERE id = ?', h['experiment_id'])
        if trial is not None and trial['status'] == 'running':
            return 0
        invalid = self._hold_valid(c, h)
        if invalid:
            self._relabel_lesson(c, h, invalid, now)
            return int(self._release_hold(c, h, invalid, now))
        waiting = _one(
            c,
            "SELECT 1 FROM wake_reasons WHERE goal_id = ? AND code = 'method_followup' AND state = 'pending' "
            'AND source_ref LIKE ?',
            h['goal_id'],
            'hold:%s:%%' % h['id'],
        )
        if waiting:
            return 0
        self._rearm_hold(c, h, now)
        return 1

    def reconcile_holds(
        self,
        p: Optional[Principal] = None,
        goal_id: Optional[str] = None,
        now: Optional[float] = None,
    ) -> int:
        """Reconcile call holds: on store open (every held/attached row, including after a re-upgrade) and in the
        prepare phase of each wake (that goal only). There is no background sweep. Returns how many rows changed."""
        now = _moment(now)
        filters = ''
        params: list = []
        if goal_id is not None:
            filters += ' AND g.id = ?'
            params.append(goal_id)
        if p is not None:
            filters += ' AND g.brain_id = ?'
            params.append(p.brain_id)
        changed = 0
        with self._Tx(self) as c:
            holds = _all(
                c,
                'SELECT ch.* FROM call_holds AS ch JOIN goals AS g ON g.id = ch.goal_id '
                f"WHERE ch.status IN ('held', 'attached'){filters} ORDER BY ch.created_at",
                *params,
            )
            for hold in holds:
                changed += self._reconcile_hold(c, hold, now)
            # Pending product reasons whose hold was already used or returned are settled, never run.
            orphans = _all(
                c,
                'SELECT wr.id, wr.goal_id, wr.source_ref FROM wake_reasons AS wr JOIN goals AS g ON g.id = wr.goal_id '
                f"WHERE wr.code = 'method_followup' AND wr.state = 'pending'{filters}",
                *params,
            )
            for reason in orphans:
                parts = str(reason['source_ref'] or '').split(':')
                hold_id = parts[1] if len(parts) > 1 else ''
                hold = _one(c, 'SELECT status FROM call_holds WHERE id = ?', hold_id)
                if hold is not None and hold['status'] not in ('used', 'released'):
                    continue
                c.execute(
                    "UPDATE wake_reasons SET state = 'superseded', settled_at = ?, settled_by = 'hold_closed' "
                    "WHERE id = ? AND state = 'pending'",
                    (now, reason['id']),
                )
                self._recompute_wake(c, reason['goal_id'])
                changed += 1
        return changed

    def holds(self, p: Principal, goal_id: str) -> list:
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return []
            rows = _all(
                c, 'SELECT * FROM call_holds WHERE goal_id = ? ORDER BY created_at', goal_id
            )
        return [dict(row) for row in rows]

    # ---------------------------------------------------------------- lane M: proposals when stalled

    def _propose_method(self, c, row, lesson: dict, now: float) -> Optional[str]:
        """Write a lane-M proposal in the transaction that records `waiting/stalled`. `trial_pending` comes with a
        `method_trial` wake reason; `skipped` only tells the user why nothing is tried."""
        owner_key = self._goal_agent(c, row['id'])
        if not owner_key:
            return None
        status = str(lesson.get('status') or 'skipped')
        lesson_id = self._insert_lesson(
            c,
            row['brain_id'],
            owner_key,
            'method',
            'method',
            str(lesson.get('from_value') or ''),
            str(lesson.get('to_value') or ''),
            status,
            now,
            reason=str(lesson.get('status_reason') or ''),
            scope='goal_revision',
            goal_id=row['id'],
            revision=int(row['revision']),
            evidence=dict(lesson.get('evidence') or {}),
        )
        if lesson_id and lesson.get('status') == 'trial_pending':
            self._reason_event(
                c,
                row['id'],
                row['brain_id'],
                'method_trial',
                'lesson:' + lesson_id,
                int(row['revision']),
                due_at=now,
            )
        return lesson_id

    def method_lessons(self, p: Principal, goal_id: str, revision: Optional[int] = None) -> list:
        query = "SELECT * FROM lessons WHERE goal_id = ? AND lane = 'method'"
        params: list = [goal_id]
        if revision is not None:
            query += ' AND revision = ?'
            params.append(int(revision))
        return self._read_seen_goal(p, goal_id, lambda c: [self._lesson(row) for row in _all(c, query + ' ORDER BY created_at', *params)], [])

    def lesson(self, p: Principal, lesson_id: str) -> Optional[dict]:
        with self._reader() as c:
            found = _one(
                c, 'SELECT * FROM lessons WHERE id = ? AND brain_id = ?', lesson_id, p.brain_id
            )
        return None if found is None else self._lesson(found)

    # ---------------------------------------------------------------- lane P: reactions and presentation lessons

    _PRESENTATION_SQL = (
        "SELECT * FROM lessons WHERE brain_id = ? AND agent_key = ? AND lane = 'presentation' AND "
    )

    def presentation(self, brain_id: str, agent_key: str) -> dict:
        """The presentation an agent currently uses: {key: value} from its `active` lessons (a missing key means the
        default)."""
        if not agent_key:
            return {}
        with self._reader() as c:
            rows = _all(c, self._PRESENTATION_SQL + "status = 'active'", brain_id, agent_key)
        return {row['key']: row['to_value'] for row in rows}


    @staticmethod
    def _still_there(alive, row) -> bool:
        if alive is None:
            return True
        try:
            return bool(alive(row['session_id'], int(row['message_id']), row['content_sha']))
        except Exception:  # noqa: BLE001 - an unreadable message store counts as orphaned, never guessed
            return False

    def _reaction_rows(self, c, brain_id: str, agent_key: str, alive, now: float) -> list:
        since = float(now) - float(L.POLICY['P_WINDOW_S'])
        found = _all(
            c,
            'SELECT * FROM reactions WHERE brain_id = ? AND agent_key = ? AND updated_at >= ?',
            brain_id,
            agent_key,
            since,
        )
        return [
            {
                'message': '%s:%s' % (row['session_id'], row['message_id']),
                'notice_kind': row['notice_kind'],
                'presentation': row['presentation'],
                'value': row['value'],
                'reason': row['reason'],
                'alive': self._still_there(alive, row),
                'updated_at': row['updated_at'],
                'ref': 'reaction:%s@%s' % (row['id'], row['seq']),
                'content_sha': row['content_sha'],
            }
            for row in found
        ]

    def _expire_proposals(self, c, brain_id: str, agent_key: str, rows: list, now: float) -> None:
        for lesson in _all(c, self._PRESENTATION_SQL + "status = 'proposed'", brain_id, agent_key):
            ttl = lesson['expires_at']
            if ttl is not None and float(ttl) <= float(now):
                why = 'ttl'
            elif not L.still_supported(dict(lesson), rows, now):
                why = 'evidence_gone'
            else:
                continue
            self._lesson_move(c, lesson['id'], ('proposed',), 'expired', why, 'host', now)

    def _learn_presentation(
        self, c, brain_id: str, agent_key: str, alive, now: float
    ) -> Optional[str]:
        """The lane-P learner runs as code inside the transaction that writes a reaction. It only PROPOSES: it never
        applies, never calls a model, never touches the schedule. An inactive or disabled agent gets no proposal."""
        rows = self._reaction_rows(c, brain_id, agent_key, alive, now)
        self._expire_proposals(c, brain_id, agent_key, rows, now)
        agent = _one(
            c,
            'SELECT status, enabled FROM resonance_agents WHERE agent_key = ? AND brain_id = ?',
            agent_key,
            brain_id,
        )
        if agent is None or not agent['enabled'] or agent['status'] != 'active':
            return None
        active = {
            row['key']: row
            for row in _all(c, self._PRESENTATION_SQL + "status = 'active'", brain_id, agent_key)
        }
        pending = [
            row['key']
            for row in _all(c, self._PRESENTATION_SQL + "status = 'proposed'", brain_id, agent_key)
        ]
        # Both the owner's Dismiss and Revoke keep the same (key, value) from being proposed again for a while.
        declined = [
            {
                'key': row['key'],
                'to_value': row['to_value'],
                'decided_at': row['decided_at'] or row['updated_at'],
                'status': row['status'],
            }
            for row in _all(
                c,
                self._PRESENTATION_SQL + "status IN ('dismissed', 'revoked')",
                brain_id,
                agent_key,
            )
        ]
        current = {key: row['to_value'] for key, row in active.items()}
        proposal = L.propose(rows, current, pending, declined, now)
        if proposal is None:
            return None
        base = active.get(proposal['key'])
        return self._insert_lesson(
            c,
            brain_id,
            agent_key,
            'presentation',
            proposal['key'],
            proposal['from_value'],
            proposal['to_value'],
            'proposed',
            now,
            reason='reactions',
            evidence={'reactions': proposal['evidence']},
            base_lesson_id='' if base is None else base['id'],
            expires_at=float(now) + float(L.POLICY['P_PROPOSAL_TTL_S']),
        )

    @staticmethod
    def _check_reaction(value: str, reason: str, nonce: str) -> tuple:
        value = str(value or '')
        reason = str(reason or '') if value == 'down' else ''
        if value not in L.REACTION_VALUES:
            raise R.GoalRejected('giá trị phản hồi không hỗ trợ: %s' % value)
        if reason and reason not in L.REACTION_REASONS:
            raise R.GoalRejected('lý do không hỗ trợ: %s' % reason)
        nonce = str(nonce or '').strip()[:120]
        if not nonce:
            raise R.GoalRejected('thiếu nonce của lần bấm')
        return value, reason, nonce

    def record_reaction(
        self,
        p: Principal,
        src: dict,
        value: str,
        reason: str,
        nonce: str,
        alive=None,
        now: Optional[float] = None,
    ) -> dict:
        """Store the owner's reaction on ONE host-written notice. The API sets the value per request (it never
        toggles) and a resent `nonce` writes nothing. It never calls `advance`, writes no wake reason and leaves the
        schedule alone.

        The host builds `src` from the report receipt: session_id, message_id, report_key, goal_id, revision,
        notice_kind, presentation, content_sha. `alive(session_id, message_id, content_sha)` says whether the message
        is still intact."""
        if p.kind != 'owner':
            raise PermissionError('chỉ người dùng mới phản hồi được')
        value, reason, nonce = self._check_reaction(value, reason, nonce)
        now = _moment(now)
        session_id, message_id = str(src['session_id']), int(src['message_id'])
        with self._Tx(self) as c:
            goal = self._require_goal(c, p, src['goal_id'])
            owner_key = self._goal_agent(c, goal['id'])
            agent = self._keyed_agent_row(c, p.brain_id, owner_key) if owner_key else None
            if agent is None:
                raise AgentStateError('unassigned')
            if agent['status'] == 'retired':
                raise AgentStateError('agent_retired')
            existing = _one(
                c,
                'SELECT * FROM reactions WHERE brain_id = ? AND session_id = ? AND message_id = ? AND responder = ?',
                p.brain_id,
                session_id,
                message_id,
                p.by,
            )
            if existing is not None:
                if _one(
                    c,
                    'SELECT 1 FROM reaction_log WHERE reaction_id = ? AND nonce = ?',
                    existing['id'],
                    nonce,
                ):
                    stored = {
                        'value': existing['value'],
                        'reason': existing['reason'],
                        'seq': int(existing['seq']),
                    }
                    return {'reaction': stored, 'proposal': None, 'duplicate': True}
                reaction_id = int(existing['id'])
                seq = int(existing['seq']) + 1
                c.execute(
                    'UPDATE reactions SET value = ?, reason = ?, seq = ?, content_sha = ?, updated_at = ? WHERE id = ?',
                    (value, reason, seq, str(src['content_sha']), now, reaction_id),
                )
            else:
                seq = 1
                reaction_id = _insert(
                    c,
                    'reactions',
                    {
                        'brain_id': p.brain_id,
                        'agent_key': owner_key,
                        'agent_config_version': int(agent['config_version']),
                        'goal_id': goal['id'],
                        'revision': int(src['revision']),
                        'session_id': session_id,
                        'message_id': message_id,
                        'report_key': str(src['report_key']),
                        'notice_kind': str(src['notice_kind']),
                        'presentation': str(src.get('presentation') or 'full'),
                        'content_sha': str(src['content_sha']),
                        'responder': p.by,
                        'value': value,
                        'reason': reason,
                        'seq': seq,
                        'created_at': now,
                        'updated_at': now,
                    },
                ).lastrowid
            _insert(
                c,
                'reaction_log',
                {
                    'reaction_id': reaction_id,
                    'value': value,
                    'reason': reason,
                    'nonce': nonce,
                    'created_at': now,
                },
            )
            proposed_id = self._learn_presentation(c, p.brain_id, owner_key, alive, now)
            proposal = (
                _one(c, 'SELECT * FROM lessons WHERE id = ?', proposed_id) if proposed_id else None
            )
            return {
                'reaction': {'value': value, 'reason': reason, 'seq': seq},
                'proposal': None if proposal is None else self._lesson(proposal),
                'duplicate': False,
            }

    def reaction_of(self, p: Principal, session_id: str, message_id: int) -> Optional[dict]:
        with self._reader() as c:
            found = _one(
                c,
                'SELECT value, reason, seq FROM reactions '
                'WHERE brain_id = ? AND session_id = ? AND message_id = ? AND responder = ?',
                p.brain_id,
                str(session_id),
                int(message_id),
                p.by,
            )
        return dict(found) if found else None

    def agent_lessons(
        self, p: Principal, agent_key: str, alive=None, now: Optional[float] = None
    ) -> dict:
        """Lessons of one agent for its page: proposals (expiry written back), active ones, a short history, evidence
        with orphans marked, and 30-day reaction counts."""
        now = _moment(now)
        with self._Tx(self) as c:
            rows = self._reaction_rows(c, p.brain_id, agent_key, alive, now)
            self._expire_proposals(c, p.brain_id, agent_key, rows, now)
            living = {row['ref'].split('@')[0]: row['alive'] for row in rows}
            lessons = []
            recent = _all(
                c,
                'SELECT * FROM lessons WHERE brain_id = ? AND agent_key = ? ORDER BY updated_at DESC LIMIT 60',
                p.brain_id,
                agent_key,
            )
            for found in recent:
                view = self._lesson(found)
                cited = (view['evidence'] or {}).get('reactions') or []
                view['evidence_missing'] = len(
                    [ref for ref in cited if not living.get(str(ref).split('@')[0], False)]
                )
                lessons.append(view)
            counts = dict.fromkeys(
                ('up', 'down', 'too_long', 'too_often', 'unclear', 'orphaned'), 0
            )
            for row in rows:
                if not row['alive']:
                    counts['orphaned'] += 1
                    continue
                if row['value'] in ('up', 'down'):
                    counts[row['value']] += 1
                if row['reason']:
                    counts[row['reason']] += 1
            return {'lessons': lessons, 'stats': counts}

    def _revert_in_tx(self, c, p: Principal, row, now: float) -> str:
        previous = row['method_prev_ref'] or ''
        if not previous:
            return ''
        c.execute(
            "UPDATE goals SET method_ref = ?, method_prev_ref = '', method_revision = ?, method_prev_revision = 0, "
            'updated_at = ? WHERE id = ?',
            (previous, int(row['method_prev_revision'] or 0), now, row['id']),
        )
        moved = {'from': row['method_ref'], 'to': previous}
        self._log_event(
            c,
            row['id'],
            'method_reverted',
            _dump(moved),
            p.by,
            now,
            revision=row['revision'],
            source='owner',
        )
        return previous

    def lesson_decide(
        self,
        p: Principal,
        lesson_id: str,
        action: str,
        expected_status: Optional[str] = None,
        expected_updated_at: Optional[float] = None,
        now: Optional[float] = None,
        alive=None,
    ) -> dict:
        """The owner decides on a lesson. Returns {ok, lesson} or {ok: False, conflict, lesson}.

        - apply (lane P, `proposed`): compare-and-set on the proposal plus a check of the base setting in the same
          transaction; a changed base makes it `stale`.
        - dismiss (`proposed`, `trial_pending`, `trialing`): compare-and-set on that set; an `active` lesson is a
          conflict so the UI switches to Revoke.
        - revoke (`active`): lane P returns to the default; lane M goes back to the old method and returns the hold,
          in the same transaction."""
        if p.kind != 'owner':
            raise PermissionError('chỉ người dùng mới quyết bài học')
        now = _moment(now)
        with self._Tx(self) as c:
            lesson = _one(
                c, 'SELECT * FROM lessons WHERE id = ? AND brain_id = ?', lesson_id, p.brain_id
            )
            if lesson is None:
                raise ScopeError('bài học không tồn tại trong brain này')
            if action == 'apply':
                refusal = self._apply_lesson(
                    c, p, lesson, expected_status, expected_updated_at, now, alive
                )
            elif action == 'dismiss':
                refusal = self._dismiss_lesson(c, p, lesson, now)
            elif action == 'revoke':
                refusal = self._revoke_lesson(c, p, lesson, now)
            else:
                raise R.GoalRejected('hành động không hỗ trợ: %s' % action)
            latest = self._lesson(_one(c, 'SELECT * FROM lessons WHERE id = ?', lesson_id))
            if refusal:
                return {'ok': False, 'conflict': refusal, 'lesson': latest}
            return {'ok': True, 'lesson': latest}

    def _apply_lesson(
        self, c, p: Principal, lesson, expected_status, expected_updated_at, now: float, alive
    ) -> str:
        lesson_id = lesson['id']
        if lesson['lane'] != 'presentation':
            raise R.GoalRejected(
                'chỉ đề xuất trình bày mới áp dụng tay; cách làm chỉ áp dụng qua phép thử'
            )
        if lesson['status'] != 'proposed' or (
            expected_status and lesson['status'] != expected_status
        ):
            return 'status'
        if (
            expected_updated_at is not None
            and abs(float(lesson['updated_at']) - float(expected_updated_at)) > 1e-6
        ):
            return 'status'
        # Expiry and supporting evidence are checked RIGHT HERE on the host clock, never trusting that someone
        # reloaded the list. Expired or short of evidence: `expired`, and the old setting stays.
        if lesson['expires_at'] is not None and float(lesson['expires_at']) <= float(now):
            self._lesson_move(c, lesson_id, ('proposed',), 'expired', 'ttl', 'host', now)
            return 'expired'
        evidence = self._reaction_rows(c, p.brain_id, lesson['agent_key'], alive, now)
        if not L.still_supported(dict(lesson), evidence, now):
            self._lesson_move(c, lesson_id, ('proposed',), 'expired', 'evidence_gone', 'host', now)
            return 'evidence_gone'
        base = _one(
            c,
            self._PRESENTATION_SQL + "key = ? AND status = 'active'",
            p.brain_id,
            lesson['agent_key'],
            lesson['key'],
        )
        if base is None:
            base_matches = not lesson['base_lesson_id']
        else:
            base_matches = (
                base['id'] == lesson['base_lesson_id'] and base['to_value'] == lesson['from_value']
            )
        if not base_matches:
            self._lesson_move(c, lesson_id, ('proposed',), 'stale', 'base_changed', p.by, now)
            return 'base_changed'
        if base is not None:
            self._lesson_move(
                c, base['id'], ('active',), 'superseded', 'by:' + lesson_id, p.by, now
            )
        self._lesson_move(
            c,
            lesson_id,
            ('proposed',),
            'active',
            'owner_apply',
            p.by,
            now,
            decided_by=p.by,
            decided_at=now,
        )
        return ''

    def _dismiss_lesson(self, c, p: Principal, lesson, now: float) -> str:
        open_states = ('proposed', 'trial_pending', 'trialing')
        if lesson['status'] not in open_states:
            return 'status'
        moved = self._lesson_move(
            c,
            lesson['id'],
            open_states,
            'dismissed',
            'owner_dismiss',
            p.by,
            now,
            decided_by=p.by,
            decided_at=now,
        )
        return '' if moved else 'status'

    def _revoke_lesson(self, c, p: Principal, lesson, now: float) -> str:
        if lesson['status'] != 'active':
            return 'status'
        if lesson['lane'] == 'method':
            goal = _one(
                c,
                'SELECT * FROM goals WHERE id = ? AND brain_id = ?',
                lesson['goal_id'],
                p.brain_id,
            )
            if (
                goal is not None
                and goal['method_ref'] == lesson['to_value']
                and int(goal['method_revision'] or 0) == int(lesson['revision'])
            ):
                self._revert_in_tx(c, p, goal, now)
            for hold in _all(
                c, "SELECT * FROM call_holds WHERE lesson_id = ? AND status = 'held'", lesson['id']
            ):
                self._release_hold(c, hold, 'owner_revert', now)
        self._lesson_move(
            c,
            lesson['id'],
            ('active',),
            'revoked',
            'owner_revoke',
            p.by,
            now,
            decided_by=p.by,
            decided_at=now,
        )
        return ''


    def hold_ready(self, p: Principal, goal_id: str, revision: int) -> bool:
        """Whether a still-valid hold exists for exactly this revision (the out-of-transaction gate of `decide`)."""
        return self._read_seen_goal(p, goal_id, lambda c: self._valid_hold(c, goal_id, int(revision)) is not None, False)


    def method_result(self, p: Principal, hold_id: str, extra: dict) -> None:
        """The turn that used a hold is done: send `goal.method_changed` with the product turn result (once per
        trial)."""
        with self._Tx(self) as c:
            hold = _one(
                c,
                'SELECT ch.* FROM call_holds AS ch JOIN goals AS g ON g.id = ch.goal_id WHERE ch.id = ? AND g.brain_id = ?',
                hold_id,
                p.brain_id,
            )
            if hold is not None:
                self._method_notice(c, hold['experiment_id'], extra, time.time())

    def reaction_row(self, p: Principal, reaction_id: int) -> Optional[dict]:
        with self._reader() as c:
            found = _one(
                c,
                'SELECT * FROM reactions WHERE id = ? AND brain_id = ?',
                int(reaction_id),
                p.brain_id,
            )
        return dict(found) if found else None

    # ================================================================ A4: root scope, revision grants, bindings,
    # submissions
    # Chat text never grants authority. A root scope only comes from the owner pressing Allow on the card
    # (`owner_approved`) or from freezing an existing store during the upgrade (`legacy_frozen`). A revision grant is
    # the intersection of the root and the ONE target that revision needs. A binding pins authority to a single turn,
    # every submission passes through one, and the host publishes in four steps with commit points ordered against
    # revocation. A goal with no product path (or no agent yet) needs no scope: nothing to read or write.

    def _a4_migrate(self, freeze: bool) -> None:
        """Create the A4 tables and, the first time A4 code opens an older store, freeze the legacy scope IN THE SAME
        transaction, before the server takes any call. The legacy root takes the target of the revision STORED at
        upgrade time, never a later model revision. A failure part way leaves no tables, so the next open restarts."""
        now = time.time()
        with self._Tx(self) as c:
            for statement in _A4_SCHEMA:
                c.execute(statement)
            # Stores made by an unreleased A4 build lack the two submission hold columns: add them in place.
            present = {info['name'] for info in _all(c, 'PRAGMA table_info(submissions)')}
            for column, decl in (
                ('hold_attempts', 'INTEGER NOT NULL DEFAULT 0'),
                ('hold_until', 'REAL'),
            ):
                if column not in present:
                    c.execute(f'ALTER TABLE submissions ADD COLUMN {column} {decl}')
            if freeze:
                self._freeze_legacy_scopes(c, now)

    def _freeze_legacy_scopes(self, c, now: float) -> None:
        for goal in _all(c, "SELECT * FROM goals WHERE status = 'active' ORDER BY created_at"):
            revision = int(goal['revision'])
            owner_key = self._goal_agent(c, goal['id'])
            frame = self._frame(c, goal['id'], revision)
            target = G.deliverable_key(goal['brain_id'], frame.get('criteria'))
            if not (owner_key and target):
                continue
            common = {
                'row': goal,
                'agent_key': owner_key,
                'agent_version': self._agent_version(c, owner_key),
                'by': 'host:upgrade',
                'source': 'legacy_frozen',
                'key': target,
                'now': now,
            }
            pinned = {'revision': revision, 'frame_sha256': R._sha(_dump(frame).encode('utf-8'))}
            root = self._insert_grant(
                c, kind='root', revision=0, seq=self._seq_bump(c), source_ref=pinned, **common
            )
            self._insert_grant(c, kind='revision', revision=revision, parent=root, **common)

    # ---------------------------------------------------------------- reading authority

    @staticmethod
    def _seq_bump(c) -> int:
        """The store-issued authority order: bumped inside the very transaction that creates a root, revokes,
        approves or re-grants."""
        c.execute('UPDATE authority_clock SET seq = seq + 1 WHERE id = 1')
        return int(c.execute('SELECT seq FROM authority_clock WHERE id = 1').fetchone()[0])

    def authority_seq(self) -> int:
        """Snapshot of the authority order for an agent turn, read BEFORE the engine runs. -1 on error (fail
        closed)."""
        try:
            with self._reader() as c:
                clock = c.execute('SELECT seq FROM authority_clock WHERE id = 1').fetchone()
        except Exception:  # noqa: BLE001
            return -1
        return -1 if not clock else int(clock[0])

    @staticmethod
    def _frame(c, goal_id: str, revision: int) -> dict:
        stored = _one(
            c,
            'SELECT frame_json FROM goal_revisions WHERE goal_id = ? AND revision = ?',
            goal_id,
            int(revision),
        )
        return {} if stored is None else json.loads(stored['frame_json'] or '{}')

    @staticmethod
    def _agent_version(c, agent_key: str) -> int:
        found = _one(
            c,
            'SELECT config_version FROM resonance_agents WHERE agent_key = ?',
            str(agent_key or ''),
        )
        return 0 if found is None else int(found['config_version'])

    _GRANT_LISTS = ('actions', 'write_paths', 'read_paths', 'recipients')

    @classmethod
    def _grant(cls, r) -> Optional[dict]:
        if r is None:
            return None
        view = dict(r)
        for name in cls._GRANT_LISTS:
            view[name] = json.loads(view.pop(name + '_json') or '[]')
        view['source_ref'] = json.loads(view.pop('source_ref_json') or '{}')
        return view

    def _grant_by_id(self, c, grant_id) -> Optional[dict]:
        return self._grant(_one(c, 'SELECT * FROM grants WHERE id = ?', grant_id))

    def _active_root(self, c, goal_id: str) -> Optional[dict]:
        return self._grant(
            _one(
                c,
                "SELECT * FROM grants WHERE goal_id = ? AND kind = 'root' AND status = 'active'",
                goal_id,
            )
        )

    def _latest_root(self, c, goal_id: str):
        return _one(
            c,
            "SELECT * FROM grants WHERE goal_id = ? AND kind = 'root' ORDER BY created_at DESC LIMIT 1",
            goal_id,
        )

    def _active_rev_grant(self, c, goal_id: str, revision: int) -> Optional[dict]:
        found = _one(
            c,
            "SELECT * FROM grants WHERE goal_id = ? AND kind = 'revision' AND revision = ? AND status = 'active' "
            'ORDER BY created_at DESC LIMIT 1',
            goal_id,
            int(revision),
        )
        return self._grant(found)

    def _insert_grant(
        self,
        c,
        *,
        kind: str,
        row,
        revision: int,
        agent_key: str,
        agent_version: int,
        by: str,
        source: str,
        key: str,
        now: float,
        parent: Optional[dict] = None,
        seq: int = 0,
        source_ref: Optional[dict] = None,
    ) -> dict:
        actions, writes, reads = list(G.ROOT_ACTIONS), [key], [key]
        if parent is not None:
            wanted = {
                'goal_id': row['id'],
                'brain_id': row['brain_id'],
                'actions': actions,
                'write_paths': [key],
                'read_paths': [key],
                'recipients': [],
            }
            narrowed, why = G.narrow(parent, wanted)
            if narrowed is None:
                raise GrantError(why)
            actions, writes, reads = (
                narrowed['actions'],
                narrowed['write_paths'],
                narrowed['read_paths'],
            )
        grant_id = _new_id('gr')
        _insert(
            c,
            'grants',
            {
                'id': grant_id,
                'kind': kind,
                'parent_id': parent['id'] if parent else '',
                'parent_generation': int(parent['generation']) if parent else 0,
                'brain_id': row['brain_id'],
                'goal_id': row['id'],
                'revision': int(revision),
                'agent_key': agent_key,
                'agent_config_version': int(agent_version),
                'granted_by': by,
                'source': source,
                'source_ref_json': _dump(source_ref or {}),
                'actions_json': _dump(actions),
                'write_paths_json': _dump(writes),
                'read_paths_json': _dump(reads),
                'recipients_json': '[]',
                'status': 'active',
                'generation': 1,
                'seq': int(seq),
                'created_at': now,
                'updated_at': now,
            },
        )
        self._grant_event(
            c,
            grant_id,
            'granted',
            by,
            1,
            {'kind': kind, 'source': source, 'path': key, 'revision': int(revision)},
            now,
        )
        return self._grant_by_id(c, grant_id)

    @staticmethod
    def _grant_event(
        c, grant_id: str, kind: str, by: str, generation: int, payload: dict, now: float
    ) -> None:
        _insert(
            c,
            'grant_events',
            {
                'grant_id': grant_id,
                'kind': kind,
                'by': by,
                'generation': generation,
                'payload_json': _dump(payload),
                'created_at': now,
            },
        )

    @staticmethod
    def _supersede_request(c, request_id: str, now: float) -> None:
        c.execute(
            "UPDATE scope_requests SET status = 'superseded', decided_at = ? WHERE id = ?",
            (now, request_id),
        )

    @staticmethod
    def _denied_before(c, goal_id: str, revision: int, key: str) -> bool:
        return bool(
            _one(
                c,
                "SELECT 1 FROM scope_requests WHERE goal_id = ? AND revision = ? AND path = ? AND status = 'denied'",
                goal_id,
                int(revision),
                key,
            )
        )

    def _new_scope_request(
        self,
        c,
        goal_id: str,
        revision: int,
        expand: bool,
        key: str,
        agent: str,
        origin_ref: str,
        reason: str,
        now: float,
    ) -> str:
        request_id = _new_id('sr')
        _insert(
            c,
            'scope_requests',
            {
                'id': request_id,
                'goal_id': goal_id,
                'revision': int(revision),
                'kind': 'expand' if expand else 'create',
                'path': key,
                'agent_key': agent,
                'agent_config_version': self._agent_version(c, agent),
                'origin_ref': origin_ref,
                'reason': reason,
                'status': 'pending',
                'created_at': now,
            },
        )
        return request_id

    def _scope_sync(
        self, c, row, revision: int, frame: dict, now: float, by: str, origin_ref: str = ''
    ) -> dict:
        """Scope for the revision just created, INSIDE the transaction that creates it. Same target as the active
        root: a new revision grant via `narrow`, no question asked. Different target or no root: record a scope
        request waiting for the owner; NOTHING is granted from chat. Older revision grants and requests become
        `superseded`."""
        goal_id = row['id']
        revision = int(revision)
        c.execute(
            "UPDATE grants SET status = 'superseded', updated_at = ? "
            "WHERE goal_id = ? AND kind = 'revision' AND status = 'active' AND revision <> ?",
            (now, goal_id, revision),
        )
        agent = self._goal_agent(c, goal_id)
        criteria = frame.get('criteria')
        key = G.deliverable_key(row['brain_id'], criteria)
        raw = G.deliverable_raw(criteria)
        root = self._active_root(c, goal_id)
        waiting = _one(
            c, "SELECT * FROM scope_requests WHERE goal_id = ? AND status = 'pending'", goal_id
        )
        if waiting is not None and (waiting['path'] != key or int(waiting['revision']) != revision):
            self._supersede_request(c, waiting['id'], now)
            waiting = None
        if not (agent and raw):
            return {'scope': 'none'}
        if not key:
            return {'scope': 'invalid'}
        if root is None:
            last = self._latest_root(c, goal_id)
            if last is not None and last['status'] == 'revoked':
                # While revoked, a model edit must not bring the Allow card back. Re-granting is a separate owner
                # action (Continue), never a side effect of a card.
                return {'scope': 'revoked'}
        elif root['agent_key'] == agent and root['write_paths'] == [key]:
            grant = self._active_rev_grant(c, goal_id, revision)
            if grant is None:
                grant = self._insert_grant(
                    c,
                    kind='revision',
                    row=row,
                    revision=revision,
                    agent_key=agent,
                    agent_version=self._agent_version(c, agent),
                    by=by,
                    source=root['source'],
                    key=key,
                    now=now,
                    parent=root,
                )
            if waiting is not None:
                self._supersede_request(c, waiting['id'], now)
            return {'scope': 'granted', 'grant_id': grant['id']}
        if waiting is not None:
            return {'scope': 'pending', 'request_id': waiting['id']}
        if self._denied_before(c, goal_id, revision, key):
            return {'scope': 'denied'}
        expand = root is not None
        reason = 'đích khác phạm vi đã cho' if expand else 'đích chưa được cho phép'
        request_id = self._new_scope_request(
            c, goal_id, revision, expand, key, agent, str(origin_ref or ''), reason, now
        )
        return {'scope': 'pending', 'request_id': request_id}

    def _retire_old_revision(self, c, goal_id: str, new_revision: int, now: float) -> None:
        """A new revision takes over: unpublished submissions of older revisions become `superseded` and their
        bindings `closed`. A submission already `publishing` cancels itself at the commit point (the revision no
        longer matches); a committed one carries on."""
        newest = int(new_revision)
        c.execute(
            "UPDATE submissions SET status = 'superseded', status_reason = 'revision_changed', hold_until = NULL, "
            "updated_at = ? WHERE goal_id = ? AND revision < ? AND status IN ('candidate', 'awaiting_scope')",
            (now, goal_id, newest),
        )
        c.execute(
            "UPDATE bindings SET status = 'closed', closed_at = ? "
            "WHERE goal_id = ? AND revision < ? AND status IN ('live', 'sealed')",
            (now, goal_id, newest),
        )

    @staticmethod
    def _handoff_turn_drifted(c, goal_id: str, origin_ref: str, root, turn_seq) -> bool:
        """A chat turn pins one root: every earlier binding of the message must use the active root, and the first
        `grant` binding only accepts a root whose `seq` is not newer than the snapshot taken at turn start."""
        earlier = _all(
            c,
            'SELECT authority, root_id, root_generation, status FROM bindings '
            "WHERE goal_id = ? AND origin_kind = 'handoff' AND origin_ref = ?",
            goal_id,
            str(origin_ref),
        )
        pinned = (root['id'], int(root['generation']))
        granted = [item for item in earlier if item['authority'] == 'grant']
        if any(item['status'] == 'dead' for item in earlier):
            return True
        if any((item['root_id'], int(item['root_generation'])) != pinned for item in granted):
            return True
        if not granted and (turn_seq is None or int(root['seq']) > int(turn_seq)):
            return True
        return False

    def _open_binding(
        self,
        c,
        row,
        revision: int,
        origin_kind: str,
        origin_ref: str,
        agent_key: str,
        agent_version: int,
        now: float,
        turn_seq: Optional[int] = None,
        status: str = 'live',
    ) -> tuple:
        """Open (or return) the binding of one turn for exactly this revision. Returns (binding | None, reason).

        The same `(goal, revision, origin)` returns the existing row while it is `live`; it is never REPLACEd. Chat
        turns (`handoff`) pin their root per turn (see `_handoff_turn_drifted`). Without a revision grant but with a
        pending scope request a chat turn gets a `draft` binding (draft submissions only); other turns get none."""
        goal_id = row['id']
        revision = int(revision)
        existing = _one(
            c,
            'SELECT * FROM bindings WHERE goal_id = ? AND revision = ? AND origin_kind = ? AND origin_ref = ?',
            goal_id,
            revision,
            origin_kind,
            str(origin_ref),
        )
        if existing is not None:
            if existing['status'] == 'live':
                return dict(existing), ''
            return None, 'turn_closed'
        grant = self._active_rev_grant(c, goal_id, revision)
        authority = None
        if grant is not None:
            root = _one(c, 'SELECT * FROM grants WHERE id = ?', grant['parent_id'])
            if (
                root is None
                or root['status'] != 'active'
                or int(root['generation']) != int(grant['parent_generation'])
            ):
                return None, 'grant_revoked'
            if origin_kind == 'handoff' and self._handoff_turn_drifted(
                c, goal_id, origin_ref, root, turn_seq
            ):
                return None, 'turn_authority_changed'
            authority = {
                'authority': 'grant',
                'grant_id': grant['id'],
                'grant_generation': int(grant['generation']),
                'root_id': root['id'],
                'root_generation': int(root['generation']),
                'scope_request_id': '',
            }
        elif origin_kind == 'handoff':
            waiting = _one(
                c,
                "SELECT * FROM scope_requests WHERE goal_id = ? AND status = 'pending' AND revision = ?",
                goal_id,
                revision,
            )
            if waiting is not None:
                authority = {
                    'authority': 'draft',
                    'grant_id': '',
                    'grant_generation': 0,
                    'root_id': '',
                    'root_generation': 0,
                    'scope_request_id': waiting['id'],
                }
        if authority is None:
            return None, 'grant_missing'
        binding_id = _new_id('bd')
        _insert(
            c,
            'bindings',
            {
                'id': binding_id,
                'goal_id': goal_id,
                'revision': revision,
                **authority,
                'agent_key': str(agent_key),
                'agent_config_version': int(agent_version or 0),
                'origin_kind': origin_kind,
                'origin_ref': str(origin_ref),
                'status': status,
                'created_at': now,
            },
        )
        return dict(_one(c, 'SELECT * FROM bindings WHERE id = ?', binding_id)), ''

    @staticmethod
    def _grant_drift(c, grant_id, generation) -> bool:
        found = _one(c, 'SELECT status, generation FROM grants WHERE id = ?', grant_id)
        return (
            found is None
            or found['status'] != 'active'
            or int(found['generation']) != int(generation)
        )

    def _binding_block(self, c, b, finishing: bool) -> str:
        """Why the binding may NOT be used; '' means it may. `finishing=False` is `binding_accepts` (a new
        submission, `live` only). `finishing=True` is `binding_may_finish` (completing what the host already got,
        `live` or `sealed`, `grant` authority only). Both are authority checks only; publishing still runs the full
        `_gate`."""
        if b is None:
            return 'no_open_handoff'
        state = b['status']
        early = {'dead': 'grant_revoked', 'closed': 'binding_closed'}.get(state)
        if early:
            return early
        if state == 'sealed' and not finishing:
            return 'turn_closed'
        goal = self._goal_by_id(c, b['goal_id'])
        if goal is None or goal['status'] != 'active':
            return 'goal_closed'
        authority = b['authority']
        if authority == 'grant':
            if self._grant_drift(c, b['root_id'], b['root_generation']):
                return 'grant_revoked'
            if self._grant_drift(c, b['grant_id'], b['grant_generation']):
                return 'revision_changed'
        elif authority == 'draft':
            if finishing:
                return 'draft_only'
            request = _one(c, 'SELECT * FROM scope_requests WHERE id = ?', b['scope_request_id'])
            if (
                request is None
                or request['status'] != 'pending'
                or int(request['revision']) != int(b['revision'])
                or request['agent_key'] != b['agent_key']
            ):
                return 'scope_decided'
        else:
            return 'invalid_binding'
        agent_refusal = self._agent_block(
            c, goal['brain_id'], b['agent_key'], b['agent_config_version']
        )
        if agent_refusal:
            return agent_refusal
        return 'revision_changed' if int(goal['revision']) != int(b['revision']) else ''

    def _binding_grant(self, c, b) -> Optional[dict]:
        if b is None or b['authority'] != 'grant':
            return None
        return self._grant_by_id(c, b['grant_id'])

    def scope_state(self, p: Principal, goal_id: str) -> dict:
        """Scope of the current revision for the gate and the card. `state`: none (no scope needed), granted, pending
        (waiting for the owner), denied, revoked, missing (scope needed but no request: a revision made by older code,
        or a goal just assigned)."""
        with self._reader() as c:
            goal = self._goal_row(c, p, goal_id)
            return {'state': 'none'} if goal is None else self._scope_state(c, goal)

    def _scope_state(self, c, row) -> dict:
        goal_id = row['id']
        revision = int(row['revision'])
        agent = self._goal_agent(c, goal_id)
        criteria = self._frame(c, goal_id, revision).get('criteria')
        key = G.deliverable_key(row['brain_id'], criteria)
        root = self._active_root(c, goal_id)
        last = self._grant(self._latest_root(c, goal_id))
        grant = self._active_rev_grant(c, goal_id, revision)
        waiting = _one(
            c, "SELECT * FROM scope_requests WHERE goal_id = ? AND status = 'pending'", goal_id
        )
        view = {
            'key': key,
            'root': root,
            'grant': grant,
            'request': dict(waiting) if waiting else None,
            'last_root': last,
        }
        if not (agent and G.deliverable_raw(criteria)):
            state = 'none'
        elif not key:
            # A product path exists but is not acceptable (`.`, `..`, odd extension, forbidden folder): scope is
            # still needed and can never be had. Blocked, never treated as a goal with no product.
            state = 'invalid'
        elif (
            grant is not None
            and root is not None
            and grant['parent_id'] == root['id']
            and int(grant['parent_generation']) == int(root['generation'])
        ):
            state = 'granted'
        elif waiting is not None and int(waiting['revision']) == revision:
            state = 'pending'
        elif root is None and last is not None and last['status'] == 'revoked':
            state = 'revoked'
        elif self._denied_before(c, goal_id, revision, key):
            state = 'denied'
        else:
            state = 'missing'
        view['state'] = state
        return view

    def ensure_scope_request(self, p: Principal, goal_id: str) -> dict:
        """Scope needed but no request yet (a revision made by older code after a downgrade and re-upgrade, a goal
        just assigned): record one request waiting for the owner. It only records the request and grants NOTHING."""
        now = time.time()
        with self._Tx(self) as c:
            return self._ask_scope(c, self._require_goal(c, p, goal_id), now)

    def _ask_scope(self, c, goal, now: float) -> dict:
        goal_id = goal['id']
        current = self._scope_state(c, goal)
        if current['state'] != 'missing':
            return current
        agent = self._goal_agent(c, goal_id)
        # A pending request of another revision (older code made a new one) is superseded first: one pending
        # request per goal.
        c.execute(
            "UPDATE scope_requests SET status = 'superseded', decided_at = ? WHERE goal_id = ? AND status = 'pending'",
            (now, goal_id),
        )
        self._new_scope_request(
            c,
            goal_id,
            int(goal['revision']),
            bool(current['root']),
            current['key'],
            agent,
            '',
            'revision chưa có quyền',
            now,
        )
        return self._scope_state(c, goal)

    def _brain_binding(self, c, p: Principal, where: str, *params):
        return _one(
            c,
            f'SELECT b.* FROM bindings AS b JOIN goals AS g ON g.id = b.goal_id WHERE {where} AND g.brain_id = ? '
            'ORDER BY b.created_at DESC LIMIT 1',
            *params,
            p.brain_id,
        )

    def binding_block(
        self, p: Principal, origin_kind: str, origin_ref: str, finishing: bool = False
    ) -> str:
        """Why the binding of one source (trial, background turn) can no longer be used; '' means it can. No
        binding at all (the goal needs no scope) is ''."""
        with self._reader() as c:
            binding = self._brain_binding(
                c, p, 'b.origin_kind = ? AND b.origin_ref = ?', origin_kind, str(origin_ref)
            )
            return '' if binding is None else self._binding_block(c, binding, finishing)

    def turn_binding(
        self, p: Principal, goal_id: str, revision: int, origin_ref: str
    ) -> Optional[dict]:
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return None
            found = self._handoff_binding(c, goal_id, revision, origin_ref)
        return dict(found) if found else None

    def _binding_target(self, c, b) -> str:
        if b['authority'] == 'grant':
            grant = self._binding_grant(c, b)
            paths = grant.get('write_paths') if grant else None
            return paths[0] if paths else ''
        request = _one(c, 'SELECT path FROM scope_requests WHERE id = ?', b['scope_request_id'])
        return request['path'] if request else ''

    def turn_bindings(
        self, p: Principal, origin_ref: str, agent_key: str, agent_version: int
    ) -> list:
        """Every `handoff` binding of EXACTLY the calling turn (any status), with the path key of the target each
        binding points at."""
        with self._reader() as c:
            found = _all(
                c,
                "SELECT b.* FROM bindings AS b JOIN goals AS g ON g.id = b.goal_id WHERE b.origin_kind = 'handoff' "
                'AND b.origin_ref = ? AND b.agent_key = ? AND b.agent_config_version = ? AND g.brain_id = ? '
                'ORDER BY b.created_at',
                str(origin_ref),
                str(agent_key),
                int(agent_version or 0),
                p.brain_id,
            )
            return [
                {**dict(binding), 'target': self._binding_target(c, binding)} for binding in found
            ]

    def seal_turn(self, p: Principal, goal_id: str, origin_ref: str) -> int:
        """A chat turn ended or expired: its `live` bindings become `sealed` (no new submissions, finishing still
        allowed)."""
        with self._goal_tx(p, goal_id) as c:
            if c is None:
                return 0
            sealed = c.execute(
                "UPDATE bindings SET status = 'sealed' "
                "WHERE goal_id = ? AND origin_kind = 'handoff' AND origin_ref = ? AND status = 'live'",
                (goal_id, str(origin_ref)),
            )
            return sealed.rowcount

    # ---------------------------------------------------------------- submissions

    @staticmethod
    def _sub(r) -> Optional[dict]:
        if r is None:
            return None
        view = dict(r)
        view['engine'] = json.loads(view.pop('engine_json') or '{}')
        return view

    def _sub_by_id(self, c, sub_id: str) -> Optional[dict]:
        return self._sub(_one(c, 'SELECT * FROM submissions WHERE id = ?', sub_id))

    def submission(self, p: Principal, sub_id: str) -> Optional[dict]:
        with self._reader() as c:
            return self._sub(
                _one(
                    c,
                    'SELECT * FROM submissions WHERE id = ? AND brain_id = ?',
                    str(sub_id),
                    p.brain_id,
                )
            )

    def submission_by_idem(self, p: Principal, goal_id: str, idem: str) -> Optional[dict]:
        with self._reader() as c:
            found = _one(
                c,
                'SELECT * FROM submissions WHERE goal_id = ? AND idem_key = ? AND brain_id = ?',
                goal_id,
                str(idem),
                p.brain_id,
            )
            return self._sub(found)

    def submissions(
        self,
        p: Principal,
        goal_id: str,
        limit: int = 5,
        statuses: Optional[tuple] = None,
        revision: Optional[int] = None,
    ) -> list:
        query = 'SELECT * FROM submissions WHERE goal_id = ? AND brain_id = ?'
        params: list = [goal_id, p.brain_id]
        if statuses:
            query += ' AND status IN (%s)' % ', '.join('?' for _ in statuses)
            params.extend(statuses)
        if revision is not None:
            query += ' AND revision = ?'
            params.append(int(revision))
        params.append(int(limit))
        with self._reader() as c:
            found = _all(c, query + ' ORDER BY created_at DESC, rowid DESC LIMIT ?', *params)
        return [self._sub(row) for row in found]

    def _sub_set(self, c, sub_id: str, status: str, reason: str, now: float, **cols) -> None:
        # Every status change ends the submission hold (`hold_submission`): the retry duty only applies while it is a
        # held `candidate`.
        cols.setdefault('hold_until', None)
        assignments = ''.join(f', {name} = ?' for name in cols)
        c.execute(
            f'UPDATE submissions SET status = ?, status_reason = ?, updated_at = ?{assignments} WHERE id = ?',
            (status, str(reason or '')[:80], now, *cols.values(), sub_id),
        )
        owner = _one(c, 'SELECT binding_id FROM submissions WHERE id = ?', sub_id)
        if owner is not None:
            self._maybe_close_binding(c, owner['binding_id'], now)

    @staticmethod
    def _maybe_close_binding(c, binding_id: str, now: float) -> None:
        """A `sealed` binding becomes `closed` in the transaction that moves its last submission to a final state."""
        binding = _one(c, 'SELECT status FROM bindings WHERE id = ?', binding_id)
        if binding is None or binding['status'] != 'sealed':
            return
        unfinished = _one(
            c,
            'SELECT 1 FROM submissions WHERE binding_id = ? AND ('
            "status IN ('awaiting_scope', 'candidate', 'publishing') OR (status = 'published' AND adopted_at IS NULL)"
            ') LIMIT 1',
            binding_id,
        )
        if unfinished is None:
            c.execute(
                "UPDATE bindings SET status = 'closed', closed_at = ? WHERE id = ? AND status = 'sealed'",
                (now, binding_id),
            )

    @staticmethod
    def _refusal_status(why: str) -> str:
        return 'superseded' if why == 'revision_changed' else 'stale'

    def insert_submission(
        self,
        p: Principal,
        binding_id: str,
        *,
        sub_id: str,
        key: str,
        sha256: str,
        size: int,
        draft_ref: str,
        evidence_id: str,
        idem: str,
        fingerprint: str,
        source: str,
        engine: Optional[dict] = None,
        em_dash: int = 0,
    ) -> dict:
        """ONE transaction re-checks `binding_accepts` and authority, then inserts the submission. A `grant` binding
        needs `submit` on that target in the revision grant and yields `candidate`. A `draft` binding needs the
        request's own path and yields `awaiting_scope`. A repeated key returns the existing receipt (same
        fingerprint) or `submission_conflict`."""
        now = time.time()
        with self._Tx(self) as c:
            binding = _one(
                c,
                'SELECT b.* FROM bindings AS b JOIN goals AS g ON g.id = b.goal_id WHERE b.id = ? AND g.brain_id = ?',
                str(binding_id),
                p.brain_id,
            )
            if binding is None:
                return {'status': 'rejected', 'reason': 'no_open_handoff'}
            goal_id = binding['goal_id']
            revision = int(binding['revision'])
            earlier = _one(
                c, 'SELECT * FROM submissions WHERE goal_id = ? AND idem_key = ?', goal_id, idem
            )
            if earlier is not None:
                verdict = 'replay' if earlier['fingerprint'] == fingerprint else 'conflict'
                return {'status': verdict, 'submission': self._sub(earlier)}
            refusal = self._binding_block(c, binding, finishing=False)
            if refusal:
                return {'status': 'rejected', 'reason': refusal}
            if binding['authority'] == 'grant':
                in_scope = G.allows(self._binding_grant(c, binding), 'submit', key)
                status = 'candidate'
            else:
                in_scope = self._binding_target(c, binding) == key and bool(
                    _one(
                        c, 'SELECT 1 FROM scope_requests WHERE id = ?', binding['scope_request_id']
                    )
                )
                status = 'awaiting_scope'
            if not in_scope:
                return {'status': 'rejected', 'reason': 'path_not_in_scope'}
            _insert(
                c,
                'submissions',
                {
                    'id': sub_id,
                    'brain_id': p.brain_id,
                    'goal_id': goal_id,
                    'revision': revision,
                    'binding_id': binding['id'],
                    'source': source,
                    'engine_json': _dump(engine or {}),
                    'path': key,
                    'draft_ref': str(draft_ref),
                    'sha256': sha256,
                    'size': int(size),
                    'normalized_em_dash': int(em_dash),
                    'evidence_id': str(evidence_id or ''),
                    'idem_key': idem,
                    'fingerprint': fingerprint,
                    'status': status,
                    'created_at': now,
                    'updated_at': now,
                },
            )
            received = {
                'submission_id': sub_id,
                'status': status,
                'sha256': sha256,
                'source': source,
            }
            self._log_event(
                c,
                goal_id,
                'submission_received',
                _dump(received),
                p.by,
                now,
                revision=revision,
                source='host',
            )
            return {'status': 'accepted', 'submission': self._sub_by_id(c, sub_id)}

    def submission_from_output(
        self,
        p: Principal,
        action_id: str,
        *,
        key: str,
        sha256: str,
        size: int,
        draft_ref: str,
        evidence_id: str,
    ) -> Optional[dict]:
        """A background turn produced output (receipt): its `action`/`followup` binding becomes `sealed`, then a
        `background_text` submission is inserted BEFORE publishing. Pinned authority that is gone makes it `stale`
        or `superseded`, never published. A turn without a binding (no scope needed, or a pre-A4 turn): None."""
        now = time.time()
        with self._Tx(self) as c:
            binding = _one(
                c,
                'SELECT b.* FROM bindings AS b JOIN goals AS g ON g.id = b.goal_id '
                "WHERE b.origin_kind IN ('action', 'followup') AND b.origin_ref = ? AND g.brain_id = ?",
                str(action_id),
                p.brain_id,
            )
            if binding is None:
                return None
            if binding['status'] == 'live':
                c.execute("UPDATE bindings SET status = 'sealed' WHERE id = ?", (binding['id'],))
                binding = _one(c, 'SELECT * FROM bindings WHERE id = ?', binding['id'])
            idem = '%s:%s' % (binding['id'], key)
            earlier = _one(
                c,
                'SELECT * FROM submissions WHERE goal_id = ? AND idem_key = ?',
                binding['goal_id'],
                idem,
            )
            if earlier is not None:
                return self._sub(earlier)
            refusal = self._binding_block(c, binding, finishing=True)
            if not refusal and not G.allows(self._binding_grant(c, binding), 'submit', key):
                refusal = 'path_not_in_scope'
            sub_id = _new_id('sub')
            _insert(
                c,
                'submissions',
                {
                    'id': sub_id,
                    'brain_id': p.brain_id,
                    'goal_id': binding['goal_id'],
                    'revision': int(binding['revision']),
                    'binding_id': binding['id'],
                    'source': 'background_text',
                    'engine_json': '{}',
                    'path': key,
                    'draft_ref': str(draft_ref),
                    'sha256': sha256,
                    'size': int(size),
                    'evidence_id': str(evidence_id or ''),
                    'idem_key': idem,
                    'fingerprint': G.fingerprint(binding['id'], key, sha256, 'background_text'),
                    'status': self._refusal_status(refusal) if refusal else 'candidate',
                    'status_reason': refusal,
                    'created_at': now,
                    'updated_at': now,
                },
            )
            self._maybe_close_binding(c, binding['id'], now)
            return self._sub_by_id(c, sub_id)

    def latest_candidate(
        self,
        p: Principal,
        goal_id: str,
        revision: int,
        binding_id: Optional[str] = None,
        supersede_older: bool = False,
    ) -> Optional[dict]:
        """Newest `candidate` of the revision (or of one binding). `supersede_older`: older ones of the SAME binding
        become `superseded` (the end-of-turn handoff publishes only the newest)."""
        query = "SELECT * FROM submissions WHERE goal_id = ? AND revision = ? AND status = 'candidate' AND brain_id = ?"
        params: list = [goal_id, int(revision), p.brain_id]
        if binding_id:
            query += ' AND binding_id = ?'
            params.append(binding_id)
        now = time.time()
        with self._Tx(self) as c:
            found = _all(c, query + ' ORDER BY created_at DESC, rowid DESC', *params)
            if not found:
                return None
            newest = found[0]
            if supersede_older:
                for older in found[1:]:
                    if older['binding_id'] == newest['binding_id']:
                        self._sub_set(c, older['id'], 'superseded', 'newer_submission', now)
            return self._sub(newest)

    def republish_latest(self, p: Principal, goal_id: str) -> Optional[dict]:
        """Republish: the target file was deleted while the current revision has a published submission. Creates a
        `republish` submission copying the newest published one (same draft file, same sha) under a NEW binding
        pinned to the revision grant IN FORCE; old bindings are never reused. No authority or nothing published:
        None. No model call."""
        now = time.time()
        with self._Tx(self) as c:
            goal = self._goal_row(c, p, goal_id)
            if goal is None or self._scope_state(c, goal)['state'] != 'granted':
                return None
            revision = int(goal['revision'])
            last = _one(
                c,
                "SELECT * FROM submissions WHERE goal_id = ? AND revision = ? AND status = 'published' "
                'ORDER BY updated_at DESC, rowid DESC LIMIT 1',
                goal_id,
                revision,
            )
            if last is None:
                return None
            agent = self._goal_agent(c, goal_id)
            ref = _new_id('rp')
            binding, _refusal = self._open_binding(
                c,
                goal,
                revision,
                'republish',
                ref,
                agent,
                self._agent_version(c, agent),
                now,
                status='sealed',
            )
            if binding is None:
                return None
            sub_id = _new_id('sub')
            copied = {
                name: last[name]
                for name in (
                    'path',
                    'draft_ref',
                    'sha256',
                    'size',
                    'normalized_em_dash',
                    'evidence_id',
                )
            }
            _insert(
                c,
                'submissions',
                {
                    'id': sub_id,
                    'brain_id': p.brain_id,
                    'goal_id': goal_id,
                    'revision': revision,
                    'binding_id': binding['id'],
                    'source': 'republish',
                    'engine_json': '{}',
                    **copied,
                    'idem_key': 'republish:' + ref,
                    'fingerprint': G.fingerprint(
                        binding['id'], last['path'], last['sha256'], 'republish'
                    ),
                    'derived_from': last['id'],
                    'status': 'candidate',
                    'created_at': now,
                    'updated_at': now,
                },
            )
            return self._sub_by_id(c, sub_id)

    # ---------------------------------------------------------------- host publishing in four steps

    def _brain_submission(self, c, p: Principal, sub_id: str):
        return _one(
            c, 'SELECT * FROM submissions WHERE id = ? AND brain_id = ?', str(sub_id), p.brain_id
        )

    @staticmethod
    def _binding_of(c, sub):
        return _one(c, 'SELECT * FROM bindings WHERE id = ?', sub['binding_id'])

    def _insert_publish_action(
        self, c, sub, status: str, lease, intent: dict, receipt: dict, now: float
    ) -> str:
        action_id = 'act_' + secrets.token_hex(8)
        revision = int(sub['revision'])
        _insert(
            c,
            'actions',
            {
                'id': action_id,
                'goal_id': sub['goal_id'],
                'revision': revision,
                'kind': 'publish',
                'seq': self._next_seq(c, sub['goal_id'], revision, 'publish'),
                'status': status,
                'lease_until': lease,
                'intent_json': _dump(intent),
                'receipt_json': _dump(receipt) if receipt else '{}',
                'created_at': now,
                'updated_at': now,
            },
        )
        return action_id

    @staticmethod
    def _adoption_cols(sub, now: float) -> dict:
        return {'adopted_at': now} if sub['source'] in HOST_SOURCES else {}

    def publish_intent(
        self,
        p: Principal,
        sub_id: str,
        rel: str,
        cur_sha: Optional[str],
        extra_intent: dict,
        now: Optional[float] = None,
    ) -> dict:
        """Step 1: check `binding_may_finish`, `publish` authority on that target, pause and guard latch; read the
        baseline. `cur_sha` is the target hash the caller just read (None: no file yet). Target already equal (the
        `same` branch): record the baseline RIGHT in this transaction, after the authority checks. Target holding
        unknown bytes that do not match the baseline: `conflict`. Otherwise write a `publish` action carrying the
        binding and submission, and move the submission to `publishing`. `now` is the wake clock (same clock as
        turns and leases, as in begin_action)."""
        now = _moment(now)
        with self._Tx(self) as c:
            sub = self._brain_submission(c, p, sub_id)
            if sub is None:
                return {'status': 'none'}
            if sub['status'] != 'candidate':
                return {'status': 'not_candidate', 'submission_status': sub['status']}
            binding = self._binding_of(c, sub)
            refusal = self._binding_block(c, binding, finishing=True)
            if not refusal and not G.allows(
                self._binding_grant(c, binding), 'publish', sub['path']
            ):
                refusal = 'path_not_in_scope'
            if refusal:
                self._sub_set(c, sub['id'], self._refusal_status(refusal), refusal, now)
                return {'status': 'stale', 'reason': refusal}
            goal = self._goal_by_id(c, sub['goal_id'])
            held = self._publish_held(c, goal, int(sub['revision']))
            if held:
                return {'status': 'held', 'reason': held}
            baseline = _one(
                c, 'SELECT * FROM published WHERE goal_id = ? AND path = ?', sub['goal_id'], rel
            )
            intent = {
                'path': rel,
                'key': sub['path'],
                'sha256': sub['sha256'],
                'binding_id': sub['binding_id'],
                'submission_id': sub['id'],
                **(extra_intent or {}),
                'before': cur_sha,
            }
            if cur_sha == sub['sha256']:
                receipt = {'same': True, 'commit_at': now, 'sha256': cur_sha}
                action_id = self._insert_publish_action(
                    c, sub, 'succeeded', None, intent, receipt, now
                )
                self._set_published_c(c, sub['goal_id'], rel, sub['sha256'], action_id, now)
                self._sub_set(
                    c,
                    sub['id'],
                    'published',
                    'same',
                    now,
                    publish_action_id=action_id,
                    **self._adoption_cols(sub, now),
                )
                if sub['source'] not in HOST_SOURCES:
                    # A separate adoption step follows: give it a completion schedule in case that step fails.
                    self._wake(
                        c,
                        sub['goal_id'],
                        goal['brain_id'],
                        'settle',
                        now + R.LEASE_EXTRA_S,
                        'tiếp nhận lần đăng đã chốt',
                        keep_earlier=True,
                    )
                return {'status': 'same', 'action_id': action_id, 'sha256': cur_sha}
            if cur_sha is not None and (baseline is None or baseline['sha256'] != cur_sha):
                return self._publish_conflict(c, p, sub, goal, rel, cur_sha, baseline, now)
            lease = now + R.LEASE_EXTRA_S
            action_id = self._insert_publish_action(c, sub, 'running', lease, intent, {}, now)
            self._reason_timer(
                c,
                sub['goal_id'],
                goal['brain_id'],
                'action_recovery',
                lease + 1,
                int(sub['revision']),
                now,
            )
            self._sub_set(c, sub['id'], 'publishing', '', now, publish_action_id=action_id)
            return {'status': 'intent', 'action_id': action_id, 'before': cur_sha}

    def _publish_conflict(
        self, c, p: Principal, sub, goal, rel: str, cur_sha: str, baseline, now: float
    ) -> dict:
        had_baseline = baseline is not None
        self._sub_set(
            c, sub['id'], 'conflict', 'target_changed' if had_baseline else 'no_baseline', now
        )
        idem = 'publish_conflict:%s:%s' % (rel, cur_sha[:16])
        found = {'path': rel, 'found_sha256': cur_sha, 'submission_id': sub['id']}
        _insert(
            c,
            'goal_events',
            {
                'goal_id': sub['goal_id'],
                'revision': int(sub['revision']),
                'kind': 'publish_conflict',
                'source': 'host',
                'payload_json': _dump(found),
                'by': p.by,
                'idempotency_key': idem,
                'created_at': now,
            },
            conflict='IGNORE',
        )
        notice = {'revision': int(goal['revision']), 'path': rel, 'had_baseline': had_baseline}
        _insert(
            c,
            'outbox',
            {
                'goal_id': sub['goal_id'],
                'kind': 'goal.publish_conflict',
                'payload_json': _dump(notice),
                'created_at': now,
                'idem': idem,
            },
            conflict='IGNORE',
        )
        return {'status': 'conflict', 'had_baseline': had_baseline}

    @staticmethod
    def _next_seq(c, goal_id: str, revision: int, kind: str) -> int:
        top = c.execute(
            'SELECT COALESCE(MAX(seq), 0) FROM actions WHERE goal_id = ? AND revision = ? AND kind = ?',
            (goal_id, int(revision), kind),
        ).fetchone()[0]
        return int(top) + 1

    @staticmethod
    def _set_published_c(c, goal_id: str, rel: str, sha: str, action_id: str, now: float) -> None:
        c.execute(
            'INSERT INTO published (goal_id, path, sha256, action_id, created_at) VALUES (?, ?, ?, ?, ?) '
            'ON CONFLICT (goal_id, path) DO UPDATE SET sha256 = excluded.sha256, action_id = excluded.action_id, '
            'created_at = excluded.created_at',
            (goal_id, rel, sha, action_id, now),
        )

    def _publish_rows(self, c, p: Principal, action_id: str) -> tuple:
        action = _one(
            c,
            'SELECT a.* FROM actions AS a JOIN goals AS g ON g.id = a.goal_id WHERE a.id = ? AND g.brain_id = ?',
            str(action_id),
            p.brain_id,
        )
        if action is None:
            raise ScopeError('hành động không tồn tại trong brain này')
        intent = json.loads(action['intent_json'] or '{}')
        sub = _one(
            c, 'SELECT * FROM submissions WHERE id = ?', str(intent.get('submission_id') or '')
        )
        return action, intent, sub

    @staticmethod
    def _receipt(action) -> dict:
        return json.loads(action['receipt_json'] or '{}')

    @staticmethod
    def _close_action(c, action_id: str, status: str, receipt: dict, now: float) -> None:
        c.execute(
            'UPDATE actions SET status = ?, lease_until = NULL, receipt_json = ?, updated_at = ? WHERE id = ?',
            (status, _dump(receipt), now, action_id),
        )

    def publish_commit(self, p: Principal, action_id: str, read_sha) -> dict:
        """Step 3, the commit point, `BEGIN IMMEDIATE` ordered against revocation: re-check `binding_may_finish`,
        pause and guard latch, then re-read the target hash (`read_sha()`, None when there is no file) against the
        step-1 baseline. Pass: record `commit_at`. Fail: the action is cancelled (`aborted`) and the submission goes
        back to `candidate` while its pinned authority holds, otherwise `stale`; a target that changed in between goes
        back to `candidate` so the next publish reports the conflict properly."""
        now = time.time()
        with self._Tx(self) as c:
            action, intent, sub = self._publish_rows(c, p, action_id)
            if sub is None or action['status'] != 'running':
                return {'status': 'gone'}
            committed = self._receipt(action).get('commit_at')
            if committed:
                return {'status': 'committed', 'commit_at': committed}
            refusal = self._binding_block(c, self._binding_of(c, sub), finishing=True)
            goal = self._goal_by_id(c, action['goal_id'])
            stop = refusal or self._publish_held(c, goal, int(sub['revision']))
            if not stop and read_sha() != intent.get('before'):
                stop = 'target_changed'
            if stop:
                self._close_action(
                    c, action_id, 'cancelled', {'error_code': 'aborted', 'reason': stop}, now
                )
                if sub['status'] == 'publishing':
                    after = self._refusal_status(refusal) if refusal else 'candidate'
                    self._sub_set(c, sub['id'], after, stop, now)
                return {'status': 'aborted', 'reason': stop}
            c.execute(
                'UPDATE actions SET receipt_json = ?, updated_at = ? WHERE id = ?',
                (_dump({'commit_at': now}), now, action_id),
            )
            # The effect is now authorised: from here it has its OWN completion schedule, independent of the work
            # schedule (pause, revoke or cancel never lose the way to finish it).
            self._wake(
                c,
                action['goal_id'],
                goal['brain_id'],
                'settle',
                float(action['lease_until'] or now) + 1,
                'hoàn tất lần đăng đã chốt',
            )
            return {'status': 'committed', 'commit_at': now}

    def publish_finish(self, p: Principal, action_id: str, got_sha: Optional[str]) -> dict:
        """Step 4 (committed-effect rule): the target equal to the submission sha records the baseline and marks the
        submission `published`; otherwise `conflict`. Binding and authority are not re-checked: the effect was
        authorised at the commit point."""
        now = time.time()
        with self._Tx(self) as c:
            action, intent, sub = self._publish_rows(c, p, action_id)
            receipt = self._receipt(action)
            if sub is None or action['status'] != 'running':
                return {'status': 'gone'}
            goal_id = action['goal_id']
            if got_sha is not None and got_sha == intent.get('sha256'):
                done = {
                    **receipt,
                    'path': intent.get('path'),
                    'sha256': got_sha,
                    'before': intent.get('before'),
                }
                self._close_action(c, action_id, 'succeeded', done, now)
                self._set_published_c(c, goal_id, intent['path'], got_sha, action_id, now)
                self._sub_set(c, sub['id'], 'published', '', now, **self._adoption_cols(sub, now))
                self._settle_done(c, goal_id)
                return {'status': 'published', 'sha256': got_sha}
            moved = {
                **receipt,
                'path': intent.get('path'),
                'sha256': got_sha,
                'error_code': 'target_changed',
            }
            self._close_action(c, action_id, 'uncertain', moved, now)
            self._sub_set(c, sub['id'], 'conflict', 'target_changed_after_commit', now)
            self._settle_done(c, goal_id)
            return {'status': 'conflict'}

    @staticmethod
    def _publish_held(c, row, revision: int) -> str:
        """User interventions that stop a publish NOT yet past the commit point, read in the caller's transaction:
        pause, guard latch, and the newest fit feedback of exactly this revision being "not what I meant". Switching
        back to "that's right" later lifts it, so the next publish proceeds."""
        if int(row['paused'] or 0):
            return 'paused'
        if row['block_reason'] == 'guard':
            return 'guard'
        newest = _one(
            c,
            'SELECT kind FROM goal_events WHERE goal_id = ? AND revision = ? '
            "AND kind IN ('feedback.goal_fit_confirmed', 'feedback.goal_fit_rejected') ORDER BY id DESC LIMIT 1",
            row['id'],
            int(revision),
        )
        if newest is not None and newest['kind'] == 'feedback.goal_fit_rejected':
            return 'fit_rejected'
        return ''

    _UNADOPTED_SQL = (
        "FROM submissions WHERE goal_id = ? AND status = 'published' AND adopted_at IS NULL "
        "AND source IN ('submit_tool', 'approved_draft')"
    )
    _HELD_SQL = (
        "FROM submissions WHERE goal_id = ? AND status = 'candidate' AND hold_until IS NOT NULL"
    )

    @classmethod
    def _committed_running(cls, c, goal_id: str) -> list:
        rows = _all(
            c,
            "SELECT lease_until, receipt_json FROM actions WHERE goal_id = ? AND kind = 'publish' AND status = 'running'",
            goal_id,
        )
        return [row for row in rows if cls._receipt(row).get('commit_at')]

    @classmethod
    def _settle_left(cls, c, goal_id: str) -> int:
        """Open completion duties of a goal: committed publishes not yet finished, published submissions not yet
        adopted (sources with their own adoption step), and `candidate` submissions held because their draft could
        not be read for a moment (valid, waiting to be republished by code). The `settle` schedule lives until this
        reaches 0."""
        running = len(cls._committed_running(c, goal_id))
        unadopted = c.execute('SELECT COUNT(*) ' + cls._UNADOPTED_SQL, (goal_id,)).fetchone()[0]
        held = c.execute('SELECT COUNT(*) ' + cls._HELD_SQL, (goal_id,)).fetchone()[0]
        return running + int(unadopted) + int(held)

    @classmethod
    def _settle_next(cls, c, goal_id: str, now: float) -> Optional[float]:
        """Earliest time an open completion duty is due again: the lease of a committed publish, a submission hold,
        or a short delay for one not yet adopted. None when nothing is left."""
        due = [float(row['lease_until'] or now) + 1 for row in cls._committed_running(c, goal_id)]
        due += [
            float(row['hold_until']) + 1
            for row in _all(c, 'SELECT hold_until ' + cls._HELD_SQL, goal_id)
        ]
        if _one(c, 'SELECT 1 ' + cls._UNADOPTED_SQL + ' LIMIT 1', goal_id):
            due.append(float(now) + R.LEASE_EXTRA_S)
        return min(due, default=None)

    def _settle_done(self, c, goal_id: str) -> None:
        """No completion duty left: drop the `settle` schedule and lift the `publish_settling` guard so the work
        schedule looks at pending reasons again."""
        duties_left = self._settle_left(c, goal_id)
        if duties_left:
            return
        c.execute("DELETE FROM wakeups WHERE goal_id = ? AND kind = 'settle'", (goal_id,))
        lifted = c.execute(
            "UPDATE goals SET run_state = 'ready', block_reason = '', updated_at = ? "
            "WHERE id = ? AND block_reason = 'publish_settling'",
            (time.time(), goal_id),
        ).rowcount
        if lifted:
            self._recompute_wake(c, goal_id)

    def settle_pending(self, p: Principal, goal_id: str) -> int:
        return self._read_seen_goal(p, goal_id, lambda c: self._settle_left(c, goal_id), 0)

    def ensure_settle(self, p: Principal, goal_id: str, due_at: float) -> None:
        """Make sure a `settle` schedule exists while completion duties remain (an earlier time is kept)."""
        with self._Tx(self) as c:
            goal = self._goal_row(c, p, goal_id)
            if goal is None or not self._settle_left(c, goal_id):
                return
            self._wake(
                c,
                goal_id,
                goal['brain_id'],
                'settle',
                float(due_at),
                'hoàn tất lần đăng đã chốt',
                keep_earlier=True,
            )

    def reject_submission(self, p: Principal, sub_id: str, reason: str) -> None:
        """The draft is missing or its hash is wrong: bytes other than the received sha are never published. The
        submission becomes `rejected` with its OWN reason (not a target conflict); its running publish action (if any)
        ends `failed`."""
        now = time.time()
        with self._Tx(self) as c:
            sub = self._brain_submission(c, p, sub_id)
            if sub is None or sub['status'] not in ('candidate', 'publishing'):
                return
            if sub['publish_action_id']:
                action = _one(c, 'SELECT * FROM actions WHERE id = ?', sub['publish_action_id'])
                if action is not None and action['status'] == 'running':
                    self._close_action(
                        c,
                        action['id'],
                        'failed',
                        {**self._receipt(action), 'error_code': reason},
                        now,
                    )
            self._sub_set(c, sub['id'], 'rejected', reason, now)
            lost = {'submission_id': sub['id'], 'reason': reason}
            self._log_event(
                c,
                sub['goal_id'],
                'submission_draft_lost',
                _dump(lost),
                p.by,
                now,
                revision=int(sub['revision']),
                source='host',
            )
            self._settle_done(c, sub['goal_id'])

    @staticmethod
    def _backoff(attempt: int) -> float:
        """60 seconds, doubling, capped at one hour."""
        return min(3600.0, 60.0 * 2 ** min(attempt - 1, 6))

    def publish_retry(self, p: Principal, action_id: str, now: float) -> dict:
        """A COMMITTED publish could not finish because of a transient read or write error (file open, sharing lock):
        NO conflict is recorded. The action stays `running`, its lease grows with backoff and a `settle` schedule is
        set to reconcile again. A conflict is only recorded once the target is readable and differs from both the
        baseline and the submission."""
        with self._Tx(self) as c:
            action, _intent, _sub = self._publish_rows(c, p, action_id)
            receipt = self._receipt(action)
            if action['status'] != 'running' or not receipt.get('commit_at'):
                return {'status': 'skip'}
            attempt = int(receipt.get('recovery_attempts') or 0) + 1
            until = float(now) + self._backoff(attempt)
            retried = {**receipt, 'recovery_attempts': attempt, 'last_error': 'io_transient'}
            c.execute(
                'UPDATE actions SET lease_until = ?, receipt_json = ?, updated_at = ? WHERE id = ?',
                (until, _dump(retried), time.time(), action_id),
            )
            brain_id = _one(c, 'SELECT brain_id FROM goals WHERE id = ?', action['goal_id'])[
                'brain_id'
            ]
            self._wake(
                c,
                action['goal_id'],
                brain_id,
                'settle',
                until + 1,
                'thử lại hoàn tất lần đăng đã chốt',
            )
            return {'status': 'retry', 'attempts': attempt, 'next_at': until + 1}

    def committed_publishes(self, p: Principal, goal_id: str) -> list:
        """Publishes of one goal that passed the commit point but are not finished (any goal status)."""
        with self._reader() as c:
            rows = _all(
                c,
                'SELECT a.* FROM actions AS a JOIN goals AS g ON g.id = a.goal_id WHERE a.goal_id = ? AND g.brain_id = ? '
                "AND a.kind = 'publish' AND a.status = 'running' ORDER BY a.created_at",
                goal_id,
                p.brain_id,
            )
            return [self._action(row) for row in rows if self._receipt(row).get('commit_at')]

    def settle_cleanup(self, p: Principal, goal_id: str, now: Optional[float] = None) -> None:
        """End of a `settle` wake: no duties left drops the schedule and lifts the guard; otherwise the schedule moves
        to the earliest duty (replacing the tick's claim mark), so a lasting error does not wake it densely."""
        with self._Tx(self) as c:
            goal = self._goal_row(c, p, goal_id)
            if goal is None:
                return
            self._settle_done(c, goal_id)
            upcoming = self._settle_next(c, goal_id, time.time() if now is None else float(now))
            if upcoming is not None:
                self._wake(
                    c, goal_id, goal['brain_id'], 'settle', upcoming, 'hoàn tất lần đăng đã chốt'
                )

    def hold_submission(self, p: Principal, sub_id: str, reason: str, now: float) -> dict:
        """A `candidate` could not be published because its draft was briefly unreadable (I/O error, before the
        commit point): keep the submission and set a `settle` retry with backoff (60 seconds, doubling, capped at one
        hour). Meanwhile the work schedule is guarded by `publish_settling` and no model is called."""
        with self._Tx(self) as c:
            sub = self._brain_submission(c, p, sub_id)
            if sub is None or sub['status'] != 'candidate':
                return {'status': 'skip'}
            attempt = int(sub['hold_attempts'] or 0) + 1
            until = float(now) + self._backoff(attempt)
            c.execute(
                'UPDATE submissions SET hold_attempts = ?, hold_until = ?, status_reason = ?, updated_at = ? WHERE id = ?',
                (attempt, until, str(reason or '')[:80], time.time(), sub['id']),
            )
            brain_id = _one(c, 'SELECT brain_id FROM goals WHERE id = ?', sub['goal_id'])[
                'brain_id'
            ]
            self._wake(
                c,
                sub['goal_id'],
                brain_id,
                'settle',
                until + 1,
                'thử đăng lại bản nộp đã giữ',
                keep_earlier=True,
            )
            return {'status': 'held', 'attempts': attempt, 'next_at': until + 1}

    def held_submissions(self, p: Principal, goal_id: str) -> list:
        with self._reader() as c:
            rows = _all(
                c,
                'SELECT * ' + self._HELD_SQL + ' AND brain_id = ? ORDER BY created_at',
                goal_id,
                p.brain_id,
            )
        return [self._sub(row) for row in rows]

    def release_hold(self, p: Principal, sub_id: str) -> None:
        """The reason to hold is gone (the draft reads again, or this is no longer the one to publish): drop the retry
        duty, the submission stays `candidate`; with no duties left the guard lifts so the work schedule publishes the
        held one before assessing."""
        with self._Tx(self) as c:
            sub = self._brain_submission(c, p, sub_id)
            if sub is None or sub['hold_until'] is None:
                return
            c.execute(
                "UPDATE submissions SET hold_until = NULL, status_reason = '', updated_at = ? WHERE id = ?",
                (time.time(), sub['id']),
            )
            self._settle_done(c, sub['goal_id'])

    def publish_abort(self, p: Principal, action_id: str, reason: str) -> dict:
        """A publish action NOT yet past the commit point is dropped (reconciliation, a write error before the
        commit): cancelled, and the submission goes back to `candidate` while its pinned authority holds, otherwise
        `stale`. A committed action is left alone (committed-effect rule)."""
        now = time.time()
        with self._Tx(self) as c:
            action, _intent, sub = self._publish_rows(c, p, action_id)
            if action['status'] != 'running' or self._receipt(action).get('commit_at'):
                return {'status': 'skip'}
            dropped = {'error_code': 'aborted', 'reason': reason, 'reconciled': True}
            self._close_action(c, action_id, 'cancelled', dropped, now)
            if sub is not None and sub['status'] == 'publishing':
                refusal = self._binding_block(c, self._binding_of(c, sub), finishing=True)
                after = self._refusal_status(refusal) if refusal else 'candidate'
                self._sub_set(c, sub['id'], after, refusal or reason, now)
            return {'status': 'aborted'}

    def adopt_submission(self, p: Principal, sub_id: str) -> str:
        """Adopt a published submission (the split-out half of `finish_handoff`): link `chat_output` evidence, log
        `artifact_adopted` keyed `adopt:<submission_id>`, close the handoff, release the schedule and set
        `adopted_at`. ONE transaction, rerunning never duplicates, and `published` is not written again. Revoked after
        the commit: evidence and event are still written (the effect is real) but the schedule is not released."""
        now = time.time()
        with self._Tx(self) as c:
            sub = self._brain_submission(c, p, sub_id)
            if sub is None or sub['status'] != 'published':
                return 'not_published'
            if sub['adopted_at'] is not None:
                return 'already'
            goal = self._goal_by_id(c, sub['goal_id'])
            binding = self._binding_of(c, sub)
            from_chat = binding is not None and binding['origin_kind'] == 'handoff'
            revision = int(sub['revision'])
            if sub['evidence_id']:
                _insert(
                    c,
                    'evidence_links',
                    {
                        'goal_id': sub['goal_id'],
                        'revision': revision,
                        'action_id': 'sub:' + sub['id'],
                        'evidence_id': sub['evidence_id'],
                        'kind': 'chat_output',
                        'content_hash': sub['sha256'],
                        'created_at': now,
                    },
                    conflict='IGNORE',
                )
            adopted = {name: sub[name] for name in ('path', 'sha256', 'evidence_id')}
            adopted.update(submission_id=sub['id'], source=sub['source'])
            _insert(
                c,
                'goal_events',
                {
                    'goal_id': sub['goal_id'],
                    'revision': revision,
                    'kind': 'artifact_adopted',
                    'source': 'owner_approval' if sub['source'] == 'approved_draft' else 'host',
                    'message_ref': binding['origin_ref'] if from_chat else '',
                    'payload_json': _dump(adopted),
                    'by': p.by,
                    'idempotency_key': 'adopt:' + sub['id'],
                    'created_at': now,
                },
                conflict='IGNORE',
            )
            if from_chat:
                c.execute(
                    "UPDATE handoffs SET status = 'done', updated_at = ? WHERE goal_id = ? AND revision = ? "
                    "AND message_ref = ? AND status IN ('pending', 'expired')",
                    (now, sub['goal_id'], revision, binding['origin_ref']),
                )
            c.execute(
                'UPDATE submissions SET adopted_at = ?, updated_at = ? WHERE id = ?',
                (now, now, sub['id']),
            )
            self._settle_done(c, sub['goal_id'])
            still_live = (
                goal is not None
                and goal['status'] == 'active'
                and not int(goal['paused'] or 0)
                and int(goal['revision']) == revision
                and not self._binding_block(c, binding, finishing=True)
            )
            if still_live:
                if from_chat:
                    ref = 'handoff:%d' % revision
                else:
                    ref = 'approval:%s' % (
                        binding['origin_ref'] if binding is not None else sub['id']
                    )
                self._reason_event(
                    c, sub['goal_id'], goal['brain_id'], 'handoff_done', ref, revision
                )
            if binding is not None:
                self._maybe_close_binding(c, binding['id'], now)
            return 'adopted'

    def unadopted_published(self, p: Principal, goal_id: str) -> list:
        """Published submissions whose adoption never finished (the process died between publishing and adopting)."""
        with self._reader() as c:
            rows = _all(
                c,
                "SELECT * FROM submissions WHERE goal_id = ? AND brain_id = ? AND status = 'published' "
                'AND adopted_at IS NULL ORDER BY created_at',
                goal_id,
                p.brain_id,
            )
        return [self._sub(row) for row in rows]

    def record_observed_write(
        self, c, b, key: str, sha256: str, draft_ref: str, evidence_id: str, now: float
    ) -> None:
        """Ledger row for an `observed_write` adopted in place (called inside the `finish_handoff` transaction)."""
        idem = '%s:observed:%s' % (b['id'], sha256[:16])
        if _one(
            c, 'SELECT 1 FROM submissions WHERE goal_id = ? AND idem_key = ?', b['goal_id'], idem
        ):
            return
        goal = _one(c, 'SELECT brain_id FROM goals WHERE id = ?', b['goal_id'])
        _insert(
            c,
            'submissions',
            {
                'id': _new_id('sub'),
                'brain_id': goal['brain_id'] if goal else '',
                'goal_id': b['goal_id'],
                'revision': int(b['revision']),
                'binding_id': b['id'],
                'source': 'observed_write',
                'engine_json': '{}',
                'path': key,
                'draft_ref': draft_ref,
                'sha256': sha256,
                'size': 0,
                'evidence_id': str(evidence_id or ''),
                'idem_key': idem,
                'fingerprint': G.fingerprint(b['id'], key, sha256, 'observed_write'),
                'status': 'adopted_in_place',
                'adopted_at': now,
                'created_at': now,
                'updated_at': now,
            },
        )

    # ---------------------------------------------------------------- owner commands: allow, deny, revoke, regrant

    @staticmethod
    def _drafts_of_request(c, request_id: str, columns: str = 's.*') -> list:
        return _all(
            c,
            f'SELECT {columns} FROM submissions AS s JOIN bindings AS b ON b.id = s.binding_id '
            "WHERE b.scope_request_id = ? AND s.status = 'awaiting_scope' ORDER BY s.created_at DESC, s.rowid DESC",
            request_id,
        )

    def _approval_staleness(self, c, goal, request, path: str) -> str:
        if request is None or request['status'] != 'pending' or goal['status'] != 'active':
            return 'yêu cầu không còn chờ'
        if int(request['revision']) != int(goal['revision']):
            return 'mục tiêu đã sang revision khác'
        if G.path_key(goal['brain_id'], path) != request['path']:
            return 'đường không khớp yêu cầu'
        agent_changed = self._goal_agent(c, goal['id']) != request[
            'agent_key'
        ] or self._agent_block(
            c, goal['brain_id'], request['agent_key'], request['agent_config_version']
        )
        return 'trợ lý đã đổi' if agent_changed else ''

    def approve_scope(
        self,
        p: Principal,
        goal_id: str,
        request_id: str,
        path: str,
        submission_id: str = '',
        sha256: str = '',
    ) -> dict:
        """The owner Allows ONE specific request. One `BEGIN IMMEDIATE` transaction that checks everything before
        writing: the request is still `pending`, at the current revision, the posted path equals the request's, the
        agent has not changed, and the draft the card showed is still the newest with that sha. Any miss raises
        ConflictError `scope_request_stale` and no root is created.

        On success: a new `owner_approved` root (the old root of an `expand` request becomes `superseded`), a
        revision grant, the request `approved`, the `draft` binding `closed`. With a draft: it becomes `promoted`,
        an `approval` binding (`sealed`, pinned to the new root) and an `approved_draft` submission in `candidate`;
        the caller publishes it without calling a model."""
        with self._owner_goal_tx(p, goal_id) as (c, goal):
            now = time.time()
            request = _one(
                c,
                'SELECT * FROM scope_requests WHERE id = ? AND goal_id = ?',
                str(request_id),
                goal_id,
            )
            stale = self._approval_staleness(c, goal, request, path)
            drafts = [] if stale else self._drafts_of_request(c, request['id'])
            newest = drafts[0] if drafts else None
            if not stale:
                if submission_id:
                    if (
                        newest is None
                        or newest['id'] != submission_id
                        or newest['sha256'] != str(sha256 or '')
                    ):
                        stale = 'bản nháp đã đổi'
                elif newest is not None:
                    stale = 'đã có bản nháp mới'
            if stale:
                raise ConflictError('scope_request_stale: ' + stale)
            revision = int(goal['revision'])
            seq = self._seq_bump(c)
            agent = request['agent_key']
            version = self._agent_version(c, agent)
            previous = self._active_root(c, goal_id)
            if previous is not None:
                c.execute(
                    "UPDATE grants SET status = 'superseded', updated_at = ? WHERE id = ?",
                    (now, previous['id']),
                )
                c.execute(
                    "UPDATE grants SET status = 'superseded', updated_at = ? WHERE parent_id = ? AND status = 'active'",
                    (now, previous['id']),
                )
            common = {
                'row': goal,
                'agent_key': agent,
                'agent_version': version,
                'by': p.by,
                'source': 'owner_approved',
                'key': request['path'],
                'now': now,
            }
            root = self._insert_grant(
                c,
                kind='root',
                revision=0,
                seq=seq,
                source_ref={'scope_request_id': request['id'], 'by': p.by},
                **common,
            )
            grant = self._insert_grant(c, kind='revision', revision=revision, parent=root, **common)
            c.execute(
                "UPDATE scope_requests SET status = 'approved', decided_by = ?, decided_at = ?, decided_submission_id = ? "
                'WHERE id = ?',
                (p.by, now, newest['id'] if newest is not None else '', request['id']),
            )
            for older in drafts[1:]:
                self._sub_set(c, older['id'], 'superseded', 'newer_submission', now)
            result = {'root_id': root['id'], 'grant_id': grant['id'], 'submission_id': ''}
            if newest is not None:
                result['submission_id'] = self._promote_draft(
                    c, p, goal, request, newest, agent, version, now
                )
            c.execute(
                "UPDATE bindings SET status = 'closed', closed_at = ? "
                "WHERE scope_request_id = ? AND authority = 'draft' AND status IN ('live', 'sealed')",
                (now, request['id']),
            )
            if goal['block_reason'] in ('scope_pending', 'grant_missing', 'scope_denied'):
                c.execute(
                    "UPDATE goals SET run_state = 'ready', block_reason = '', updated_at = ? WHERE id = ?",
                    (now, goal_id),
                )
            approved = {'request_id': request['id'], 'path': request['path'], **result}
            self._log_event(
                c,
                goal_id,
                'scope_approved',
                _dump(approved),
                p.by,
                now,
                revision=revision,
                source='owner',
            )
            if newest is None:
                self._reason_event(
                    c, goal_id, p.brain_id, 'scope_granted', 'scope:' + request['id'], revision
                )
            else:
                self._recompute_wake(c, goal_id)
            return result

    def _promote_draft(
        self, c, p: Principal, goal, request, draft, agent: str, version: int, now: float
    ) -> str:
        revision = int(goal['revision'])
        self._sub_set(c, draft['id'], 'promoted', 'owner_approved', now)
        binding, refusal = self._open_binding(
            c, goal, revision, 'approval', request['id'], agent, version, now, status='sealed'
        )
        if binding is None:
            raise GrantError(refusal)
        sub_id = _new_id('sub')
        copied = {
            name: draft[name]
            for name in (
                'engine_json',
                'path',
                'draft_ref',
                'sha256',
                'size',
                'normalized_em_dash',
                'evidence_id',
            )
        }
        _insert(
            c,
            'submissions',
            {
                'id': sub_id,
                'brain_id': p.brain_id,
                'goal_id': goal['id'],
                'revision': revision,
                'binding_id': binding['id'],
                'source': 'approved_draft',
                **copied,
                'idem_key': 'approval:' + request['id'],
                'fingerprint': G.fingerprint(
                    binding['id'], draft['path'], draft['sha256'], 'approved_draft'
                ),
                'derived_from': draft['id'],
                'status': 'candidate',
                'created_at': now,
                'updated_at': now,
            },
        )
        return sub_id

    def deny_scope(self, p: Principal, goal_id: str, request_id: str) -> dict:
        """The owner presses No: request `denied`, draft `rejected`, `draft` binding `closed`. The goal keeps
        waiting; the host never re-creates a request for the same revision and path by itself."""
        with self._owner_goal_tx(p, goal_id) as (c, goal):
            now = time.time()
            request = _one(
                c,
                'SELECT * FROM scope_requests WHERE id = ? AND goal_id = ?',
                str(request_id),
                goal_id,
            )
            if (
                request is None
                or request['status'] != 'pending'
                or int(request['revision']) != int(goal['revision'])
            ):
                raise ConflictError('scope_request_stale: yêu cầu không còn chờ')
            c.execute(
                "UPDATE scope_requests SET status = 'denied', decided_by = ?, decided_at = ? WHERE id = ?",
                (p.by, now, request['id']),
            )
            for draft in self._drafts_of_request(c, request['id'], 's.id'):
                self._sub_set(c, draft['id'], 'rejected', 'owner_denied', now)
            c.execute(
                "UPDATE bindings SET status = 'closed', closed_at = ? WHERE scope_request_id = ? AND status IN ('live', 'sealed')",
                (now, request['id']),
            )
            c.execute(
                "UPDATE goals SET run_state = 'blocked', block_reason = 'scope_denied', updated_at = ? WHERE id = ?",
                (now, goal_id),
            )
            denied = {'request_id': request['id'], 'path': request['path']}
            self._log_event(
                c,
                goal_id,
                'scope_denied',
                _dump(denied),
                p.by,
                now,
                revision=int(goal['revision']),
                source='owner',
            )
            self._recompute_wake(c, goal_id)
            return {'ok': True}

    @classmethod
    def _publish_committed(cls, c, sub) -> bool:
        if sub['status'] != 'publishing' or not sub['publish_action_id']:
            return False
        action = _one(c, 'SELECT receipt_json FROM actions WHERE id = ?', sub['publish_action_id'])
        return action is not None and bool(cls._receipt(action).get('commit_at'))

    def revoke_scope(
        self, p: Principal, goal_id: str, expected_revision: Optional[int] = None
    ) -> dict:
        """Revoke, in one `BEGIN IMMEDIATE` transaction: the root becomes `revoked` with `generation` + 1; revision
        grants `revoked`; `candidate`, `awaiting_scope` and NOT yet committed `publishing` submissions become `stale`
        (committed ones continue under the committed-effect rule); `live`/`sealed` bindings become `dead`; pending
        requests `withdrawn`; the goal is paused."""
        with self._owner_goal_tx(p, goal_id) as (c, goal):
            now = time.time()
            if expected_revision is not None and int(goal['revision']) != int(expected_revision):
                raise ConflictError(
                    'mục tiêu đang ở revision %s, không phải %s'
                    % (goal['revision'], expected_revision)
                )
            root = self._active_root(c, goal_id)
            if root is None:
                return {'ok': False, 'reason': 'no_scope'}
            self._seq_bump(c)
            generation = int(root['generation']) + 1
            c.execute(
                "UPDATE grants SET status = 'revoked', generation = ?, updated_at = ? WHERE id = ?",
                (generation, now, root['id']),
            )
            c.execute(
                "UPDATE grants SET status = 'revoked', generation = generation + 1, updated_at = ? "
                "WHERE parent_id = ? AND status = 'active'",
                (now, root['id']),
            )
            _insert(
                c,
                'grant_events',
                {
                    'grant_id': root['id'],
                    'kind': 'revoked',
                    'by': p.by,
                    'generation': generation,
                    'payload_json': '{}',
                    'created_at': now,
                },
            )
            open_subs = _all(
                c,
                "SELECT * FROM submissions WHERE goal_id = ? AND status IN ('candidate', 'awaiting_scope', 'publishing')",
                goal_id,
            )
            for sub in open_subs:
                if self._publish_committed(c, sub):
                    continue
                c.execute(
                    "UPDATE submissions SET status = 'stale', status_reason = 'grant_revoked', hold_until = NULL, "
                    'updated_at = ? WHERE id = ?',
                    (now, sub['id']),
                )
            c.execute(
                "UPDATE bindings SET status = 'dead', closed_at = ? WHERE goal_id = ? AND status IN ('live', 'sealed')",
                (now, goal_id),
            )
            c.execute(
                "UPDATE scope_requests SET status = 'withdrawn', decided_at = ? WHERE goal_id = ? AND status = 'pending'",
                (now, goal_id),
            )
            c.execute('UPDATE goals SET paused = 1, updated_at = ? WHERE id = ?', (now, goal_id))
            revoked = {'root_id': root['id'], 'generation': generation}
            self._log_event(
                c,
                goal_id,
                'scope_revoked',
                _dump(revoked),
                p.by,
                now,
                revision=int(goal['revision']),
                source='owner',
            )
            self._log_event(c, goal_id, 'paused', '{}', p.by, now, source='owner')
            self._recompute_wake(c, goal_id)
            return {'ok': True, 'root_id': root['id'], 'generation': generation}

    def regrant_scope(self, p: Principal, goal_id: str) -> dict:
        """Re-grant, a separate owner action (Continue while revoked): a NEW `owner_approved` root with the old
        target; a new revision grant when the current revision still has that target, otherwise a scope request.
        Old rows and bindings are never flipped back, and `stale` submissions are not published."""
        with self._owner_goal_tx(p, goal_id) as (c, goal):
            return self._regrant(c, goal, p)

    def _regrant(self, c, goal, p: Principal) -> dict:
        goal_id, now = goal['id'], time.time()
        current = self._scope_state(c, goal)
        if current['state'] != 'revoked':
            return {'ok': False, 'state': current['state']}
        previous = current['last_root']
        seq = self._seq_bump(c)
        agent = self._goal_agent(c, goal_id)
        revision = int(goal['revision'])
        root = self._insert_grant(
            c,
            kind='root',
            row=goal,
            revision=0,
            agent_key=agent,
            agent_version=self._agent_version(c, agent),
            by=p.by,
            source='owner_approved',
            key=previous['write_paths'][0],
            now=now,
            seq=seq,
            source_ref={'regrant_of': previous['id'], 'by': p.by},
        )
        synced = self._scope_sync(
            c, goal, revision, self._frame(c, goal_id, revision), now, p.by
        )
        regranted = {'root_id': root['id'], **synced}
        self._log_event(
            c,
            goal_id,
            'scope_regranted',
            _dump(regranted),
            p.by,
            now,
            revision=revision,
            source='owner',
        )
        return {'ok': True, 'root_id': root['id'], **synced}

    # ================================================================ A5: one agent makes, one agent reviews
    # Pairs are stored by `agent_key` (never by slug or tag). The team is attached inside the `create` transaction,
    # every turn of both roles goes through the role ledger, and a review verdict is bound to its exact bundle and only
    # counts while that bundle still matches at settle time. Tags play no part anywhere.

    @staticmethod
    def _team_row(c, goal_id: str):
        """The goal's `active` team, or None (no team, or detached)."""
        return _one(c, "SELECT * FROM goal_team WHERE goal_id = ? AND status = 'active'", goal_id)

    @staticmethod
    def _enabled_pair(c, maker_key: str, brain_id: str):
        return _one(
            c,
            'SELECT * FROM team_pairs WHERE maker_agent_key = ? AND brain_id = ? AND enabled = 1',
            maker_key,
            brain_id,
        )

    def _attach_team(self, c, goal_id: str, brain_id: str, maker_key: str, now: float) -> bool:
        """Attach a team to a NEW goal inside the `create` transaction. A disabled or missing pair does nothing and the
        goal runs as in A4. A reviewer that cannot work right now is still attached: the review role gate blocks at the
        first wake instead of silently dropping the review."""
        pair = self._enabled_pair(c, maker_key, brain_id)
        if pair is None:
            return False
        reviewer = pair['reviewer_agent_key']
        reviewer_row = self._keyed_agent_row(c, brain_id, reviewer)
        _insert(
            c,
            'goal_team',
            {
                'goal_id': goal_id,
                'maker_agent_key': maker_key,
                'reviewer_agent_key': reviewer,
                'reviewer_version_at_attach': int(reviewer_row['config_version'])
                if reviewer_row
                else 0,
                'pair_config_version': int(pair['config_version']),
                'max_rounds': TEAM_MAX_ROUNDS,
                'status': 'active',
                'created_at': now,
            },
        )
        for role, cap in TEAM_ROLE_CAPS:
            _insert(c, 'team_calls', {'goal_id': goal_id, 'role': role, 'cap': int(cap), 'used': 0})
        c.execute('UPDATE goals SET budget_calls = ? WHERE id = ?', (TEAM_DEFAULT_CALLS, goal_id))
        attached = {
            'maker_agent_key': maker_key,
            'reviewer_agent_key': reviewer,
            'pair_config_version': int(pair['config_version']),
            'budget_calls': TEAM_DEFAULT_CALLS,
            'caps': dict(TEAM_ROLE_CAPS),
            'max_rounds': TEAM_MAX_ROUNDS,
        }
        self._log_event(
            c, goal_id, 'team_attached', _dump(attached), 'host', now, revision=1, source='host'
        )
        return True

    @staticmethod
    def _pair_of(c, maker_key: str):
        return _one(c, 'SELECT * FROM team_pairs WHERE maker_agent_key = ?', maker_key)

    def team_pair_set(
        self, p: Principal, maker_key: str, reviewer_key: Optional[str]
    ) -> Optional[dict]:
        """The owner picks (or clears) the reviewer for one maker agent. Owner only. Both keys must be distinct
        `active` agents of the brain. Every change bumps the pair's `config_version`; changing a pair does NOT affect
        goals that already have a team."""
        self._owner_only(p)
        now = time.time()
        with self._Tx(self) as c:
            maker = self._keyed_agent_row(c, p.brain_id, maker_key)
            if maker is None or maker['status'] != 'active':
                raise AgentStateError('maker_not_active')
            maker_key = maker['agent_key']
            existing = self._pair_of(c, maker_key)
            if not reviewer_key:
                if existing is not None and existing['enabled']:
                    c.execute(
                        'UPDATE team_pairs SET enabled = 0, config_version = config_version + 1, updated_at = ?, by = ? '
                        'WHERE maker_agent_key = ?',
                        (now, p.by, maker_key),
                    )
                cleared = self._pair_of(c, maker_key)
                return dict(cleared) if cleared else None
            reviewer = _one(
                c,
                'SELECT * FROM resonance_agents WHERE agent_key = ? AND brain_id = ?',
                str(reviewer_key),
                p.brain_id,
            )
            if reviewer is None or reviewer['status'] != 'active':
                raise AgentStateError('reviewer_not_active')
            reviewer_key = reviewer['agent_key']
            if reviewer_key == maker_key:
                raise AgentStateError('reviewer_is_maker')
            if existing is None:
                _insert(
                    c,
                    'team_pairs',
                    {
                        'maker_agent_key': maker_key,
                        'brain_id': p.brain_id,
                        'reviewer_agent_key': reviewer_key,
                        'enabled': 1,
                        'config_version': 1,
                        'updated_at': now,
                        'by': p.by,
                    },
                )
            elif existing['reviewer_agent_key'] != reviewer_key or not existing['enabled']:
                c.execute(
                    'UPDATE team_pairs SET reviewer_agent_key = ?, enabled = 1, config_version = config_version + 1, '
                    'updated_at = ?, by = ? WHERE maker_agent_key = ?',
                    (reviewer_key, now, p.by, maker_key),
                )
            return dict(self._pair_of(c, maker_key))

    def team_pair(self, brain_id: str, maker_key: str) -> Optional[dict]:
        with self._reader() as c:
            found = _one(
                c,
                'SELECT * FROM team_pairs WHERE maker_agent_key = ? AND brain_id = ?',
                str(maker_key or ''),
                brain_id,
            )
        return dict(found) if found else None

    def goal_team(self, p: Principal, goal_id: str) -> Optional[dict]:
        """The goal's team (even once detached, so the card and the record can read it) with turns per role. None
        when there is no team."""
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return None
            team = _one(c, 'SELECT * FROM goal_team WHERE goal_id = ?', goal_id)
            if team is None:
                return None
            ledger = _all(c, 'SELECT * FROM team_calls WHERE goal_id = ?', goal_id)
        calls = {
            line['role']: {'cap': int(line['cap']), 'used': int(line['used'])} for line in ledger
        }
        return {**dict(team), 'calls': calls}

    def team_detach(self, p: Principal, goal_id: str) -> bool:
        """The owner drops the review requirement for ONE goal. Owner only; no tool or model path can call it. Spent
        turns stay as record. Team blocks are lifted and one wake is scheduled so the goal settles under the A4/A2
        rules as before."""
        with self._owner_goal_tx(p, goal_id) as (c, goal):
            now = time.time()
            detached = c.execute(
                "UPDATE goal_team SET status = 'detached', detached_at = ?, detached_by = ? "
                "WHERE goal_id = ? AND status = 'active'",
                (now, p.by, goal_id),
            ).rowcount
            if detached != 1:
                return False
            revision = int(goal['revision'])
            self._log_event(
                c, goal_id, 'team_detached', '{}', p.by, now, revision=revision, source='owner'
            )
            if goal['status'] != 'active':
                return True
            if goal['block_reason'] in TEAM_BLOCKS:
                c.execute(
                    "UPDATE goals SET run_state = 'ready', block_reason = '', updated_at = ? WHERE id = ?",
                    (now, goal_id),
                )
            # Nobody serves the review role any more: settle its reasons so they stop pulling the schedule.
            c.execute(
                "UPDATE wake_reasons SET state = 'superseded', settled_at = ?, settled_by = 'team_detached' "
                "WHERE goal_id = ? AND state = 'pending' AND code IN ('review_due', 'review_retry', 'review_recheck')",
                (now, goal_id),
            )
            self._reason_event(
                c, goal_id, goal['brain_id'], 'team_detached', 'td:' + goal_id, revision
            )
            self._recompute_wake(c, goal_id)
            return True

    def team_legacy(self, p: Principal, goal_id: str) -> bool:
        """An older goal assigned via `assign_goal` while its agent already had a pair has no team; the card says
        plainly that nobody reviews it."""
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return False
            assigned = _one(
                c,
                "SELECT payload_json FROM goal_events WHERE goal_id = ? AND kind = 'agent_assigned' ORDER BY id DESC LIMIT 1",
                goal_id,
            )
        if not assigned:
            return False
        return json.loads(assigned['payload_json'] or '{}').get('team') == 'not_attached_legacy'


    @staticmethod
    def _review(r) -> dict:
        view = dict(r)
        view['criteria'] = json.loads(view.pop('criteria_json') or '[]')
        return view


    def reviews(
        self, p: Principal, goal_id: str, revision: Optional[int] = None, limit: int = 20
    ) -> list:
        query = 'SELECT * FROM reviews WHERE goal_id = ?'
        params: list = [goal_id]
        if revision is not None:
            query += ' AND revision = ?'
            params.append(int(revision))
        params.append(int(limit))
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return []
            rows = _all(c, query + ' ORDER BY created_at DESC, rowid DESC LIMIT ?', *params)
        return [self._review(row) for row in rows]

    def review_rounds(self, p: Principal, goal_id: str, revision: int) -> int:
        """VALID `needs_changes` verdicts (neither stale nor mismatched) of the revision: the fix-round counter."""
        with self._reader() as c:
            return self._rounds(c, goal_id, int(revision))

    @staticmethod
    def _rounds(c, goal_id: str, revision: int) -> int:
        counted = c.execute(
            "SELECT COUNT(*) FROM reviews WHERE goal_id = ? AND revision = ? AND status = 'done' "
            "AND verdict = 'needs_changes' AND reason_code = ''",
            (goal_id, int(revision)),
        ).fetchone()[0]
        return int(counted)


    def submission_for_publish(
        self, p: Principal, goal_id: str, publish_action_id: str, sha256: str
    ) -> Optional[dict]:
        """The submission behind the current publish baseline (A4 `publish_action_id`, same sha): the source of the
        review snapshot."""
        with self._reader() as c:
            if self._goal_row(c, p, goal_id) is None:
                return None
            found = _one(
                c,
                'SELECT * FROM submissions WHERE goal_id = ? AND publish_action_id = ? AND sha256 = ? '
                'ORDER BY updated_at DESC LIMIT 1',
                goal_id,
                str(publish_action_id or ''),
                sha256,
            )
            if found is None:
                # Baseline written straight in the intent transaction (target already equal, A4 `same` branch): the
                # submission carries the same sha.
                found = _one(
                    c,
                    "SELECT * FROM submissions WHERE goal_id = ? AND sha256 = ? AND status = 'published' "
                    'ORDER BY updated_at DESC LIMIT 1',
                    goal_id,
                    sha256,
                )
        return dict(found) if found else None

    @staticmethod
    def _reviewer_version(c, agent_key: str):
        found = _one(
            c, 'SELECT config_version FROM resonance_agents WHERE agent_key = ?', agent_key
        )
        return None if found is None else int(found['config_version'])

    def _review_pass_block(self, c, goal_id: str, revision: int, team, review_id: str) -> str:
        """Why a review is NOT enough to settle as passed, read in the caller's transaction; '' means it is."""
        review = _one(c, 'SELECT * FROM reviews WHERE id = ? AND goal_id = ?', review_id, goal_id)
        if review is None:
            return 'no_review'
        if review['reason_code'] or review['status'] != 'done' or review['verdict'] != 'pass':
            return 'not_pass'
        if int(review['revision']) != int(revision):
            return 'revision'
        if review['reviewer_agent_key'] != team['reviewer_agent_key']:
            return 'reviewer'
        if self._reviewer_version(c, team['reviewer_agent_key']) != int(
            review['reviewer_config_version']
        ):
            return 'reviewer_version'
        baselines = _all(c, 'SELECT action_id, sha256 FROM published WHERE goal_id = ?', goal_id)
        if baselines and not any(
            line['action_id'] == review['accepted_ref'] and line['sha256'] == review['artifact_sha']
            for line in baselines
        ):
            return 'accepted_changed'
        return ''

    _DIAG_KEYS = (
        'engine',
        'usage',
        'tool_calls_observed',
        'engine_error_code',
        'engine_error_detail',
    )

    def _brain_action_row(self, c, p: Principal, action_id: str):
        return _one(
            c,
            'SELECT a.* FROM actions AS a JOIN goals AS g ON g.id = a.goal_id WHERE a.id = ? AND g.brain_id = ?',
            action_id,
            p.brain_id,
        )


