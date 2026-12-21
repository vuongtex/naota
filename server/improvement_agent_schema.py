"""Schema version 14 (M5): agent procedure candidates plus overlays scoped to chosen surfaces.

Purely additive on top of version 13.

- improvement_agent_procedures: an immutable, owner-approved procedure text for one assistant.
- improvement_agent_overlays: the owner's pointer applying a procedure to the picked surfaces
  (dm, team, kanban, workflow). Content columns are frozen; the state only moves from active to
  reverted or suspended, and every move bumps the generation by one."""

import re

_IMMUTABLE = "BEGIN SELECT RAISE(ABORT,'immutable_improvement_history'); END"
# Overlay columns that may never change after insert, listed in the order the trigger checks them.
_OVERLAY_FROZEN = (
    'id',
    'brain_id',
    'agent_key',
    'procedure_id',
    'surfaces_json',
    'owner_rules_hash',
    'actor',
    'created_at',
)


def _guard(timing: str, table: str, trigger: str) -> str:
    return f'CREATE TRIGGER {trigger} {timing} ON {table} {_IMMUTABLE}'


_PROCEDURES = (
    'CREATE TABLE improvement_agent_procedures('
    'id TEXT PRIMARY KEY,brain_id TEXT NOT NULL,agent_key TEXT NOT NULL,agent_slug TEXT NOT NULL,'
    'text TEXT NOT NULL,text_hash TEXT NOT NULL,owner_rules_hash TEXT NOT NULL,'
    "source TEXT NOT NULL CHECK(source IN ('owner','learn','review')),"
    'actor TEXT NOT NULL,created_at REAL NOT NULL,'
    'UNIQUE(id,brain_id),UNIQUE(brain_id,agent_key,text_hash,owner_rules_hash))'
)
_OVERLAYS = (
    'CREATE TABLE improvement_agent_overlays('
    'id TEXT PRIMARY KEY,brain_id TEXT NOT NULL,agent_key TEXT NOT NULL,procedure_id TEXT NOT NULL,'
    'surfaces_json TEXT NOT NULL,owner_rules_hash TEXT NOT NULL,'
    "state TEXT NOT NULL CHECK(state IN ('active','reverted','suspended')),reason TEXT NOT NULL,"
    'generation INTEGER NOT NULL CHECK(generation>0),actor TEXT NOT NULL,'
    'created_at REAL NOT NULL,updated_at REAL NOT NULL,'
    'UNIQUE(id,brain_id),'
    'FOREIGN KEY(procedure_id,brain_id) REFERENCES improvement_agent_procedures(id,brain_id))'
)
_FROZEN_CHECKS = ''.join(f'OR NEW.{name} IS NOT OLD.{name} ' for name in _OVERLAY_FROZEN)
_OVERLAY_UPDATE = (
    'CREATE TRIGGER improvement_agent_overlay_update BEFORE UPDATE ON improvement_agent_overlays '
    "WHEN OLD.state<>'active' OR NEW.state NOT IN ('reverted','suspended') "
    f'OR NEW.generation<>OLD.generation+1 {_FROZEN_CHECKS}'
    "BEGIN SELECT RAISE(ABORT,'agent_overlay_transition_invalid'); END"
)

SCHEMA = (
    _PROCEDURES,
    _guard('BEFORE UPDATE', 'improvement_agent_procedures', 'improvement_agent_procedure_update'),
    _guard('BEFORE DELETE', 'improvement_agent_procedures', 'improvement_agent_procedure_delete'),
    _OVERLAYS,
    # One live procedure per assistant: changing its surfaces or text means revert, then re-apply.
    'CREATE UNIQUE INDEX improvement_agent_overlay_live ON '
    "improvement_agent_overlays(brain_id,agent_key) WHERE state='active'",
    'CREATE TRIGGER improvement_agent_overlay_insert BEFORE INSERT ON improvement_agent_overlays '
    "WHEN NEW.state<>'active' OR NEW.generation<>1 "
    "BEGIN SELECT RAISE(ABORT,'agent_overlay_must_start_active'); END",
    _OVERLAY_UPDATE,
    _guard('BEFORE DELETE', 'improvement_agent_overlays', 'improvement_agent_overlay_delete'),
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
        raise _schema_error('unexpected_agent_schema')


def assert_installed(db):
    if _present(db) != dict(zip(_NAMES, SCHEMA)):
        raise _schema_error('agent_schema_changed')


def migrate(db):
    version_row = db.execute('SELECT version FROM improvement_schema WHERE id=1').fetchone()
    owns_thirteen = db.in_transaction and version_row and version_row[0] == 13
    if not owns_thirteen:
        raise _schema_error('agent_migration_requires_owned_thirteen_transaction')
    assert_absent(db)
    for statement in SCHEMA:
        db.execute(statement)
    assert_installed(db)
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise _schema_error('agent_migration_foreign_key_violation')
