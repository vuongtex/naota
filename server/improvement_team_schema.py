"""Version16 (M7): ghim trial của Team, báo cáo trial Team và chuyển công thức. Chỉ thêm, không sửa
gì của version15.

- improvement_team_pins: ảnh chụp bất biến những gì một nhánh Team chạy cùng (danh sách thành viên,
  vai trò, trưởng nhóm, prompt từng thành viên kể cả lớp phủ trên bề mặt team, model, hợp đồng nghiệm thu).
- improvement_team_trials: một báo cáo bất biến so hai bản ghim; không bao giờ đụng việc thật của team.
- improvement_transfers: một công thức đề xuất cho trợ lý, team hay engine khác; ở nơi mới luôn là
  chưa thử."""

import re

_HISTORY_TABLES = ('improvement_team_pins', 'improvement_team_trials', 'improvement_transfers')
_VERDICTS = ('win', 'tie', 'loss', 'unknown', 'incomparable')
_ABORT = "SELECT RAISE(ABORT,'immutable_improvement_history');"


def _frozen_triggers():
    """Mỗi bảng lịch sử có hai trigger: một chặn UPDATE, một chặn DELETE."""
    return tuple(
        f'CREATE TRIGGER {table}_{verb.lower()} BEFORE {verb} ON {table} BEGIN {_ABORT} END'
        for table in _HISTORY_TABLES
        for verb in ('UPDATE', 'DELETE')
    )


_PINS = (
    'CREATE TABLE improvement_team_pins('
    'id TEXT PRIMARY KEY,brain_id TEXT NOT NULL,team_id TEXT NOT NULL,'
    'manifest_json TEXT NOT NULL,manifest_hash TEXT NOT NULL,'
    'actor TEXT NOT NULL,created_at REAL NOT NULL,'
    'UNIQUE(id,brain_id),UNIQUE(brain_id,manifest_hash))'
)
_TRIALS = (
    'CREATE TABLE improvement_team_trials('
    'id TEXT PRIMARY KEY,brain_id TEXT NOT NULL,'
    'baseline_pin_id TEXT NOT NULL,candidate_pin_id TEXT NOT NULL,'
    'change_json TEXT NOT NULL,report_json TEXT NOT NULL,'
    'verdict TEXT NOT NULL CHECK(verdict IN (' + ','.join(f"'{v}'" for v in _VERDICTS) + ')),'
    'actor TEXT NOT NULL,created_at REAL NOT NULL,UNIQUE(id,brain_id),'
    'FOREIGN KEY(baseline_pin_id,brain_id) REFERENCES improvement_team_pins(id,brain_id),'
    'FOREIGN KEY(candidate_pin_id,brain_id) REFERENCES improvement_team_pins(id,brain_id))'
)
_TRANSFERS = (
    'CREATE TABLE improvement_transfers('
    'id TEXT PRIMARY KEY,brain_id TEXT NOT NULL,recipe_id TEXT NOT NULL,'
    'source_scope_hash TEXT NOT NULL,target_json TEXT NOT NULL,target_hash TEXT NOT NULL,'
    'actor TEXT NOT NULL,created_at REAL NOT NULL,'
    'UNIQUE(id,brain_id),UNIQUE(brain_id,recipe_id,target_hash),'
    'FOREIGN KEY(recipe_id,brain_id) REFERENCES improvement_recipes(id,brain_id))'
)

_SCOPE_INDEX = (
    'CREATE INDEX improvement_transfer_scope ON improvement_transfers(brain_id,target_hash)'
)
SCHEMA = (_PINS, _TRIALS, _TRANSFERS, _SCOPE_INDEX) + _frozen_triggers()

_OBJECT_NAME = re.compile(r'CREATE (?:UNIQUE )?(?:TABLE|TRIGGER|INDEX) ([^\s(]+)')
_NAMES = tuple(_OBJECT_NAME.match(statement).group(1) for statement in SCHEMA)
_LOOKUP = 'SELECT name,sql FROM sqlite_master WHERE name IN ({})'.format(
    ','.join('?' * len(_NAMES))
)


def _schema_error(code):
    from improvement_store import SchemaError

    return SchemaError(code)


def _present(db):
    return dict(db.execute(_LOOKUP, _NAMES))


def assert_absent(connection):
    if _present(connection):
        raise _schema_error('unexpected_team_schema')


def assert_installed(connection):
    if _present(connection) != dict(zip(_NAMES, SCHEMA)):
        raise _schema_error('team_schema_changed')


def _create_all(connection):
    """Run every team DDL statement in order: tables and index, then the freeze triggers."""
    for ddl in SCHEMA:
        connection.execute(ddl)


def migrate(connection):
    version = connection.execute('SELECT version FROM improvement_schema WHERE id=1').fetchone()
    owned = connection.in_transaction and version and version[0] == 15
    if not owned:
        raise _schema_error('team_migration_requires_owned_fifteen_transaction')
    assert_absent(connection)
    _create_all(connection)
    assert_installed(connection)
    if connection.execute('PRAGMA foreign_key_check').fetchone():
        raise _schema_error('team_migration_foreign_key_violation')
