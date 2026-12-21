"""Schema version 15 (M6): skill bundles for agents, added without touching version 14.

- improvement_bundle_activations: the owner's pointer applying a set of existing overlays to one
  assistant. Content columns are frozen; the state runs applying -> active or failed, then
  active -> reverted or suspended.
- improvement_bundle_members: which overlay pointer belongs to which bundle, each written once."""

import re

_IMMUTABLE = "BEGIN SELECT RAISE(ABORT,'immutable_improvement_history'); END"
_STATES = ('applying', 'active', 'failed', 'reverted', 'suspended')
_STATE_LIST = ','.join(f"'{state}'" for state in _STATES)
# Bundle columns frozen after insert, in the order the update trigger compares them.
_FROZEN = (
    'id',
    'brain_id',
    'agent_key',
    'agent_slug',
    'manifest_json',
    'manifest_hash',
    'actor',
    'created_at',
)


def _guard(timing: str, table: str, trigger: str) -> str:
    return f'CREATE TRIGGER {trigger} {timing} ON {table} {_IMMUTABLE}'


_ACTIVATIONS = (
    'CREATE TABLE improvement_bundle_activations('
    'id TEXT PRIMARY KEY,brain_id TEXT NOT NULL,agent_key TEXT NOT NULL,agent_slug TEXT NOT NULL,'
    'manifest_json TEXT NOT NULL,manifest_hash TEXT NOT NULL,'
    f'state TEXT NOT NULL CHECK(state IN ({_STATE_LIST})),'
    'reason TEXT NOT NULL,generation INTEGER NOT NULL CHECK(generation>0),actor TEXT NOT NULL,'
    'created_at REAL NOT NULL,updated_at REAL NOT NULL,'
    'UNIQUE(id,brain_id))'
)
# The only legal moves: applying to applying, active or failed; active to reverted or suspended.
_MOVE_ALLOWED = (
    "(OLD.state='applying' AND NEW.state IN ('applying','active','failed')) "
    "OR (OLD.state='active' AND NEW.state IN ('reverted','suspended'))"
)
_FROZEN_CHECKS = ''.join(f'OR NEW.{name} IS NOT OLD.{name} ' for name in _FROZEN)
_ACTIVATION_UPDATE = (
    'CREATE TRIGGER improvement_bundle_update BEFORE UPDATE ON improvement_bundle_activations '
    f'WHEN NOT ({_MOVE_ALLOWED}) '
    f'OR NEW.generation<>OLD.generation+1 {_FROZEN_CHECKS}'
    "BEGIN SELECT RAISE(ABORT,'bundle_transition_invalid'); END"
)
_MEMBERS = (
    'CREATE TABLE improvement_bundle_members('
    'bundle_id TEXT NOT NULL,brain_id TEXT NOT NULL,member_key TEXT NOT NULL,'
    "kind TEXT NOT NULL CHECK(kind IN ('skill','procedure')),pointer_id TEXT NOT NULL,"
    'PRIMARY KEY(bundle_id,member_key),UNIQUE(brain_id,kind,pointer_id),'
    'FOREIGN KEY(bundle_id,brain_id) REFERENCES improvement_bundle_activations(id,brain_id))'
)

SCHEMA = (
    _ACTIVATIONS,
    # At most one bundle per assistant may be applying or live at a time.
    'CREATE UNIQUE INDEX improvement_bundle_live ON '
    "improvement_bundle_activations(brain_id,agent_key) WHERE state IN ('applying','active')",
    'CREATE TRIGGER improvement_bundle_insert BEFORE INSERT ON improvement_bundle_activations '
    "WHEN NEW.state<>'applying' OR NEW.generation<>1 "
    "BEGIN SELECT RAISE(ABORT,'bundle_must_start_applying'); END",
    _ACTIVATION_UPDATE,
    _guard('BEFORE DELETE', 'improvement_bundle_activations', 'improvement_bundle_delete'),
    _MEMBERS,
    _guard('BEFORE UPDATE', 'improvement_bundle_members', 'improvement_bundle_member_update'),
    _guard('BEFORE DELETE', 'improvement_bundle_members', 'improvement_bundle_member_delete'),
)


_CREATED_NAME = re.compile(r'CREATE (?:UNIQUE )?(?:TABLE|TRIGGER|INDEX) ([^\s(]+)')
_NAMES = tuple(_CREATED_NAME.match(statement).group(1) for statement in SCHEMA)
_LOOKUP = f'SELECT name,sql FROM sqlite_master WHERE name IN ({",".join("?" * len(_NAMES))})'


def _schema_error(code):
    from improvement_store import SchemaError

    return SchemaError(code)


def _present(db):
    """Map each of this layer's object names found in sqlite_master to its stored SQL."""
    return dict(db.execute(_LOOKUP, _NAMES))


def assert_absent(db):
    if _present(db):
        raise _schema_error('unexpected_bundle_schema')


def assert_installed(db):
    if _present(db) != dict(zip(_NAMES, SCHEMA)):
        raise _schema_error('bundle_schema_changed')


def migrate(db):
    version_row = db.execute('SELECT version FROM improvement_schema WHERE id=1').fetchone()
    owns_fourteen = db.in_transaction and version_row and version_row[0] == 14
    if not owns_fourteen:
        raise _schema_error('bundle_migration_requires_owned_fourteen_transaction')
    assert_absent(db)
    for statement in SCHEMA:
        db.execute(statement)
    assert_installed(db)
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise _schema_error('bundle_migration_foreign_key_violation')
