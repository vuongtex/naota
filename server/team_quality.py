"""Quality settings for team jobs: an opt-in policy, and owner templates kept as frozen versions."""

from __future__ import annotations

import json, math, sqlite3, time  # noqa: E401
from contextlib import closing
from pathlib import Path

import localefmt, team_acceptance, team_migration  # noqa: E401

# The three quality tables, one (name, column definitions) pair each. The SQL script below is built
# from this list; column names, types and constraints are what existing databases already hold.
_SCHEMA = (
    ('team_quality_policy', (
        'team_id TEXT PRIMARY KEY',
        'body TEXT NOT NULL',
        'updated_at REAL NOT NULL',
    )),
    ('team_quality_templates', (  # one frozen row per (team, version)
        'team_id TEXT NOT NULL',
        'version INTEGER NOT NULL',
        'body TEXT NOT NULL',
        'created_at REAL NOT NULL',
        'PRIMARY KEY(team_id, version)',
    )),
    ('team_quality_policy_history', (  # every saved policy, oldest first by id
        'id INTEGER PRIMARY KEY',
        'team_id TEXT NOT NULL',
        'body TEXT NOT NULL',
        'at REAL NOT NULL',
    )),
)
_TABLES = ''.join(
    f'CREATE TABLE IF NOT EXISTS {table}({", ".join(columns)});\n' for table, columns in _SCHEMA
)

_UPSERT_POLICY = (
    'INSERT INTO team_quality_policy VALUES(?,?,?) ON CONFLICT(team_id) DO UPDATE SET '
    'body=excluded.body, updated_at=excluded.updated_at'
)
_LOG_POLICY = 'INSERT INTO team_quality_policy_history(team_id,body,at) VALUES(?,?,?)'
_NEWEST_TEMPLATE = (
    'SELECT version,body FROM team_quality_templates WHERE team_id=? ORDER BY version DESC LIMIT 1'
)
_TOP_VERSION = 'SELECT COALESCE(MAX(version),0) FROM team_quality_templates WHERE team_id=?'

_ALLOWED_MIGRATIONS = ('retain', 'observe')
_OWNER_FIELDS = ('enabled', 'limit_migration', 'reference_usd')
_ONLY_COST_MODE = 'observe_only'


class QualityError(ValueError):
    """A refused change. `code` never changes; the text is in the UI language."""

    def __init__(self, code, text_vi, text_en):
        super().__init__(localefmt.chu(text_vi, text_en))
        self.code = code


def _fresh_policy():
    """What a team gets before its owner has ever saved a policy."""
    return dict(
        enabled=False,
        cost_behavior=_ONLY_COST_MODE,
        limit_migration='retain',
        reference_usd=None,
        limit_migration_selected=False,
    )


def _valid_reference(amount):
    """True for None or a finite real number of zero or more; a bool never counts."""
    if amount is None:
        return True
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        return False
    try:
        finite = math.isfinite(amount)
    except ArithmeticError:  # an int too big to become a float is refused as well
        return False
    return finite and amount >= 0


def _first_problem(saved, change):
    """The (code, vi, en) of the first rule `change` breaks, checked in the order the UI shows."""
    if 'enabled' in change and type(change['enabled']) is not bool:
        return ('invalid_enabled', 'Trạng thái phải là bật hoặc tắt', 'Enabled must be a boolean')
    if change.get('enabled') and not saved['enabled'] and 'limit_migration' not in change:
        return (
            'limit_migration_required',
            'Chọn giữ hoặc chuyển các giới hạn cũ một lần',
            'Choose whether to retain or observe legacy limits once',
        )
    if change.get('cost_behavior', _ONLY_COST_MODE) != _ONLY_COST_MODE:
        return (
            'invalid_cost_behavior',
            'Chi phí chỉ dùng để theo dõi',
            'Cost behavior must be observe_only',
        )
    migration = change.get('limit_migration', saved['limit_migration'])
    if migration not in _ALLOWED_MIGRATIONS:
        return (
            'invalid_limit_migration',
            'Cách chuyển giới hạn không hợp lệ',
            'Invalid limit migration',
        )
    if 'reference_usd' in change and not _valid_reference(change['reference_usd']):
        return (
            'invalid_reference',
            'Mức tham khảo phải là số hữu hạn không âm',
            'Reference must be a finite non-negative number',
        )
    return None


def _latest_event(db, team_id):
    """Id of the team's newest event; 0 while the events table has not been created."""
    tables = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_events'")
    if tables.fetchone() is None:
        return 0
    row = db.execute('SELECT COALESCE(MAX(id),0) FROM team_events WHERE team_id=?', (team_id,))
    return row.fetchone()[0]


class QualityStore:
    """Policy and template rows, stored next to the team tables in the same SQLite file."""

    def __init__(self, path, clock=time.time, changed=None):
        self.path = Path(path)
        self.clock = clock
        self.changed = changed
        self.path.parent.mkdir(parents=True, exist_ok=True)
        team_migration.snapshot_before_table(
            self.path, 'teams', 'team_quality_policy', '.pre-acceptance'
        )
        with closing(self._open()) as db:
            db.executescript(_TABLES)

    def _open(self):
        db = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _stored_policy(db, team_id):
        row = db.execute(
            'SELECT body FROM team_quality_policy WHERE team_id=?', (team_id,)
        ).fetchone()
        return None if row is None else json.loads(row['body'])

    def policy(self, team_id):
        with closing(self._open()) as db:
            saved = self._stored_policy(db, team_id)
        if saved is not None:
            saved.setdefault('limit_migration_selected', True)
            return saved
        return _fresh_policy()

    def _merged(self, db, team_id, saved, change):
        """The policy after `change`, stamped when enabling or switching the migration mode."""
        merged = dict(saved)
        for field in _OWNER_FIELDS:
            if field in change:
                merged[field] = change[field]
        picked_before = saved.get('limit_migration_selected')
        merged['limit_migration_selected'] = bool(picked_before or 'limit_migration' in change)
        turned_on = not saved['enabled']
        mode_changed = merged['limit_migration'] != saved['limit_migration']
        if merged['enabled'] and (turned_on or mode_changed):
            merged['limit_migrated_at'] = self.clock()
            merged['limit_migrated_event'] = _latest_event(db, team_id)
        merged['cost_behavior'] = _ONLY_COST_MODE
        return merged

    def set_policy(self, team_id, body):
        change = body if isinstance(body, dict) else None
        if change is None:
            raise QualityError(
                'invalid_policy', 'Chính sách không hợp lệ', 'Invalid quality policy'
            )
        with closing(self._open()) as db:
            db.execute('BEGIN IMMEDIATE')
            saved = self._stored_policy(db, team_id)
            if saved is None:
                saved = _fresh_policy()
            problem = _first_problem(saved, change)
            if problem is not None:
                raise QualityError(*problem)
            merged = self._merged(db, team_id, saved, change)
            payload = json.dumps(merged, sort_keys=True)
            db.execute(_UPSERT_POLICY, (team_id, payload, self.clock()))
            db.execute(_LOG_POLICY, (team_id, payload, self.clock()))
            db.commit()
        notify = self.changed
        if notify:
            notify(team_id, merged)
        return merged

    def template(self, team_id):
        with closing(self._open()) as db:
            row = db.execute(_NEWEST_TEMPLATE, (team_id,)).fetchone()
        if row is None:
            return None
        content = json.loads(row['body'])
        content.update(version=row['version'], template_id=team_id)
        return content

    def set_template(self, team_id, body):
        seen = body.get('expected_version') if isinstance(body, dict) else None
        if type(seen) is bool or not isinstance(seen, int):
            raise QualityError(
                'expected_version_required',
                'Cần phiên bản mẫu đang xem',
                'Expected template version is required',
            )
        clean = team_acceptance
        frozen = {
            'criteria': clean.clean_criteria(body.get('criteria')),
            'expected_outputs': clean.clean_outputs(body.get('expected_outputs', [])),
            'source_refs': clean.clean_outputs(body.get('source_refs', [])),
            'fix_rounds': clean.clean_fix_rounds(body.get('fix_rounds')),
        }
        with closing(self._open()) as db:
            db.execute('BEGIN IMMEDIATE')
            top = db.execute(_TOP_VERSION, (team_id,)).fetchone()[0]
            if seen != top:
                raise QualityError(
                    'version_conflict',
                    'Mẫu đã thay đổi, hãy tải lại',
                    'Template changed, reload it',
                )
            stamp = self.clock()
            db.execute(
                'INSERT INTO team_quality_templates VALUES(?,?,?,?)',
                (team_id, top + 1, json.dumps(frozen, ensure_ascii=False), stamp),
            )
            db.commit()
        return self.template(team_id)
