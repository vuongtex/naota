"""Schema 8: a composition carries an authorization of its own and is never a third proposal.

Schemas 1 to 7 keep their literal text. Four tables only learn an explicit compose value, in an
enum or in a transport slot; neither their columns nor their existing rows change. The rebuild
follows SQLite's documented create, copy, drop and rename recipe inside GoalStore's serialized
transaction, with foreign keys turned off for that single connection. The output_hash of a
composition points at the operation's existing result-report blob, so a publisher still has to
authenticate the raw artifact and the parsed decisions itself.
"""

from __future__ import annotations

import importlib
import re
from contextlib import closing, contextmanager

# Tables the migration recreates so that their definitions can hold the compose slot.
REBUILT = (
    'improvement_operations',
    'improvement_skill_candidates',
    'improvement_experiment_arms',
    'improvement_experiment_selections',
)
_CREATED_OBJECT = re.compile(r'CREATE (?:UNIQUE )?(?:TABLE|INDEX|TRIGGER) "?([a-z_][a-z_0-9]*)"?')
_FROZEN_BODY = "BEGIN SELECT RAISE(ABORT,'immutable_improvement_history'); END"

# Tables of the base schema whose rows are write-once.
_BASE_IMMUTABLE = (
    'improvement_revisions',
    'improvement_bundles',
    'improvement_bundle_assets',
    'improvement_events',
)
# Older schema layers in the order they shipped; each lives in improvement_<layer>_schema.
_BLOCKS = ('case', 'trial', 'candidate', 'experiment', 'operation', 'view')

# Verified (before, after) swaps that teach the historical definitions about compose.
_OPERATION_EDITS = (
    (
        "kind IN ('propose','repair','semantic')",
        "kind IN ('propose','repair','semantic','compose')",
    ),
    (
        "OR (kind='semantic' AND role='semantic_reviewer' AND purpose='improve_evaluate'"
        ' AND candidate_id IS NOT NULL))',
        "OR (kind='semantic' AND role='semantic_reviewer' AND purpose='improve_evaluate'"
        ' AND candidate_id IS NOT NULL) '
        "OR (kind='compose' AND role='composer' AND purpose='improve_compose' AND candidate_id IS NULL))",
    ),
)
_THIRD_ORDINAL = (('ordinal IN (1,2)', 'ordinal IN (1,2,3)'),)
_SCOPE_EDITS = (
    (
        "OR (NEW.kind='semantic' AND e.phase IN ('proposing','probing','comparing'))))",
        "OR (NEW.kind='semantic' AND e.phase IN ('proposing','probing','comparing')) "
        "OR (NEW.kind='compose' AND e.phase IN ('probing','comparing'))))",
    ),
)


def _name(statement):
    """Name of the object that a CREATE statement makes."""
    match = _CREATED_OBJECT.match(statement)
    if not match:
        raise ValueError('invalid_compose_schema_statement')
    return match.group(1)


def _replace(statement, before, after):
    """Substitute `before` exactly once; zero or several hits mean a frozen text has drifted."""
    hits = statement.count(before)
    if hits == 1:
        return statement.replace(before, after)
    raise ValueError('historical_compose_schema_changed')


def _immutable(tables):
    """One BEFORE UPDATE and one BEFORE DELETE refusal trigger for each table, in that order."""
    return tuple(
        f'CREATE TRIGGER {table}_{event.lower()} BEFORE {event} ON {table} {_FROZEN_BODY}'
        for table in tables
        for event in ('UPDATE', 'DELETE')
    )


def historical_statements():
    """All statements of schemas 1 to 7, byte for byte as they were installed."""
    from improvement_store import _SCHEMA

    layers = [importlib.import_module(f'improvement_{block}_schema') for block in _BLOCKS]
    gathered = list(_SCHEMA) + list(_immutable(_BASE_IMMUTABLE))
    for layer in layers:
        gathered.extend(layer.SCHEMA)
        gathered.extend(_immutable(layer.IMMUTABLE))
    return tuple(gathered)


def _edits_for(name):
    if name == 'improvement_operations':
        return _OPERATION_EDITS
    if name == 'improvement_operation_scope':
        return _SCOPE_EDITS
    return _THIRD_ORDINAL if name in REBUILT else ()


def overlay(statement):
    """Return `statement` with the compose additions applied as small verified swaps.

    The historical text itself is never touched; a new string comes back."""
    object_name = _name(statement)
    result = statement
    if object_name in REBUILT:
        # Quoting the table name is what tells the new definition apart from the frozen one.
        plain, quoted = f'CREATE TABLE {object_name}(', f'CREATE TABLE "{object_name}"('
        result = _replace(result, plain, quoted)
    for before, after in _edits_for(object_name):
        result = _replace(result, before, after)
    return result


SCHEMA = (
    (
        'CREATE TABLE improvement_compose_authorizations('
        'id TEXT PRIMARY KEY,'
        'brain_id TEXT NOT NULL,'
        'experiment_id TEXT NOT NULL,'
        'context_id TEXT NOT NULL,'
        'definition_hash TEXT NOT NULL,'
        'input_hash TEXT NOT NULL,'
        'basis_hash TEXT NOT NULL,'
        'context_generation INTEGER NOT NULL CHECK(context_generation>0),'
        'policy_version INTEGER NOT NULL CHECK(policy_version>=0),'
        'actor TEXT NOT NULL,'
        'created_at REAL NOT NULL,'
        'UNIQUE(id,brain_id),'
        'FOREIGN KEY(experiment_id,brain_id) REFERENCES improvement_experiments(id,brain_id),'
        'FOREIGN KEY(context_id,brain_id) REFERENCES improvement_trial_contexts(id,brain_id))'
    ),
    (
        'CREATE TABLE improvement_compose_grants('
        'authorization_id TEXT PRIMARY KEY,'
        'brain_id TEXT NOT NULL,'
        'generation INTEGER NOT NULL,'
        "status TEXT NOT NULL CHECK(status IN ('active','revoked')),"
        'revoked_at REAL,'
        "CHECK((status='active' "
        'AND generation=1 '
        'AND revoked_at IS NULL) '
        "OR (status='revoked' "
        'AND generation=2 '
        'AND revoked_at IS NOT NULL)),'
        'FOREIGN KEY(authorization_id,brain_id) REFERENCES improvement_compose_authorizations(id,brain_id))'
    ),
    (
        'CREATE TABLE improvement_compositions('
        'id TEXT PRIMARY KEY,'
        'brain_id TEXT NOT NULL,'
        'experiment_id TEXT NOT NULL,'
        'operation_id TEXT NOT NULL,'
        'result_id TEXT NOT NULL,'
        'authorization_id TEXT NOT NULL,'
        'input_hash TEXT NOT NULL,'
        'basis_hash TEXT NOT NULL,'
        'output_hash TEXT NOT NULL,'
        'decisions_hash TEXT NOT NULL,'
        'decisions_blob_hash TEXT NOT NULL,'
        "outcome TEXT NOT NULL CHECK(outcome IN ('keep_base','candidate')),"
        'candidate_id TEXT,'
        'content_hash TEXT,'
        'patch_hash TEXT,'
        'provenance_hash TEXT,'
        'created_at REAL NOT NULL,'
        'UNIQUE(id,brain_id),'
        'UNIQUE(experiment_id,brain_id),'
        'UNIQUE(operation_id,brain_id),'
        'CHECK(decisions_hash=decisions_blob_hash),'
        "CHECK((outcome='keep_base' "
        'AND candidate_id IS NULL '
        'AND content_hash IS NULL '
        'AND patch_hash IS NULL '
        'AND provenance_hash IS NULL) '
        "OR (outcome='candidate' "
        'AND candidate_id IS NOT NULL '
        'AND content_hash IS NOT NULL '
        'AND patch_hash IS NOT NULL '
        'AND provenance_hash IS NOT NULL)),'
        'FOREIGN KEY(experiment_id,brain_id) REFERENCES improvement_experiments(id,brain_id),'
        'FOREIGN KEY(operation_id,brain_id) REFERENCES improvement_operations(id,brain_id),'
        'FOREIGN KEY(result_id,brain_id) REFERENCES improvement_operation_results(id,brain_id),'
        'FOREIGN KEY(authorization_id,brain_id) REFERENCES improvement_compose_authorizations(id,brain_id),'
        'FOREIGN KEY(candidate_id,brain_id) REFERENCES improvement_skill_candidates(id,brain_id) DEFERRABLE INITIALLY DEFERRED)'
    ),
    (
        'CREATE UNIQUE INDEX improvement_one_composer ON improvement_operations(experiment_id,brain_id) '
        "WHERE kind='compose'"
    ),
    (
        'CREATE TRIGGER improvement_compose_authorization_scope BEFORE INSERT ON improvement_compose_authorizations '
        'WHEN NOT EXISTS (SELECT 1 FROM improvement_experiments e '
        'JOIN improvement_trial_context_grants g ON g.context_id=e.context_id '
        'AND g.brain_id=e.brain_id '
        'WHERE e.id=NEW.experiment_id '
        'AND e.brain_id=NEW.brain_id '
        'AND e.context_id=NEW.context_id '
        'AND e.definition_hash=NEW.definition_hash '
        "AND e.phase IN ('probing','comparing') "
        "AND g.status='active' "
        'AND g.generation=NEW.context_generation '
        'AND NOT EXISTS(SELECT 1 FROM improvement_experiment_selections s '
        'WHERE s.experiment_id=e.id '
        'AND s.brain_id=e.brain_id) '
        'AND COALESCE((SELECT mode FROM improvement_policies '
        "WHERE brain_id=e.brain_id),'suggest')='suggest' "
        'AND COALESCE((SELECT version FROM improvement_policies '
        'WHERE brain_id=e.brain_id),0)=NEW.policy_version) '
        "BEGIN SELECT RAISE(ABORT,'compose_authorization_scope_mismatch'); END"
    ),
    (
        'CREATE TRIGGER improvement_compose_grant_update BEFORE UPDATE ON improvement_compose_grants '
        "WHEN OLD.status!='active' "
        "OR NEW.status!='revoked' "
        'OR NEW.generation!=OLD.generation+1 '
        'OR NEW.authorization_id IS NOT OLD.authorization_id '
        'OR NEW.brain_id IS NOT OLD.brain_id '
        'OR NEW.revoked_at IS NULL '
        "BEGIN SELECT RAISE(ABORT,'immutable_compose_permission'); END"
    ),
    (
        'CREATE TRIGGER improvement_compose_grant_delete BEFORE DELETE ON improvement_compose_grants '
        "BEGIN SELECT RAISE(ABORT,'immutable_compose_permission'); END"
    ),
    (
        'CREATE TRIGGER improvement_composer_permission BEFORE INSERT ON improvement_operations '
        "WHEN NEW.kind='compose' "
        'AND NOT EXISTS (SELECT 1 FROM improvement_compose_authorizations a '
        'JOIN improvement_compose_grants g ON g.authorization_id=a.id '
        'AND g.brain_id=a.brain_id '
        'JOIN improvement_trial_context_grants cg ON cg.context_id=a.context_id '
        'AND cg.brain_id=a.brain_id '
        "WHERE a.id=json_extract(NEW.request_json,'$.compose_authorization_id') "
        'AND a.brain_id=NEW.brain_id '
        'AND a.experiment_id=NEW.experiment_id '
        'AND a.context_id=NEW.context_id '
        'AND a.input_hash=NEW.input_hash '
        "AND a.definition_hash=json_extract(NEW.request_json,'$.definition_hash') "
        "AND g.status='active' "
        'AND g.generation=1 '
        "AND cg.status='active' "
        'AND cg.generation=a.context_generation '
        'AND NOT EXISTS(SELECT 1 FROM improvement_experiment_selections s '
        'WHERE s.experiment_id=a.experiment_id '
        'AND s.brain_id=a.brain_id) '
        'AND COALESCE((SELECT mode FROM improvement_policies '
        "WHERE brain_id=a.brain_id),'suggest')='suggest' "
        'AND COALESCE((SELECT version FROM improvement_policies '
        'WHERE brain_id=a.brain_id),0)=a.policy_version) '
        "BEGIN SELECT RAISE(ABORT,'compose_permission_required'); END"
    ),
    (
        'CREATE TRIGGER improvement_composition_scope BEFORE INSERT ON improvement_compositions '
        'WHEN NOT EXISTS (SELECT 1 FROM improvement_operations o '
        'JOIN improvement_operation_results r ON r.operation_id=o.id '
        'AND r.brain_id=o.brain_id '
        'JOIN improvement_operation_attempts t ON t.operation_id=o.id '
        'AND t.brain_id=o.brain_id '
        'AND t.attempt=o.attempt '
        'JOIN agent_calls c ON c.id=t.call_id '
        'JOIN improvement_compose_authorizations a ON a.id=NEW.authorization_id '
        'AND a.brain_id=o.brain_id '
        'JOIN improvement_compose_grants g ON g.authorization_id=a.id '
        'AND g.brain_id=a.brain_id '
        'JOIN improvement_trial_context_grants cg ON cg.context_id=a.context_id '
        'AND cg.brain_id=a.brain_id '
        'JOIN improvement_experiments e ON e.id=o.experiment_id '
        'AND e.brain_id=o.brain_id '
        'WHERE o.id=NEW.operation_id '
        'AND o.brain_id=NEW.brain_id '
        'AND o.experiment_id=NEW.experiment_id '
        "AND o.kind='compose' "
        "AND o.status='completed' "
        'AND r.id=NEW.result_id '
        'AND r.attempt=o.attempt '
        'AND r.blob_hash=NEW.output_hash '
        "AND t.status='completed' "
        'AND t.engine_at IS NOT NULL '
        'AND c.engine_at=t.engine_at '
        "AND c.status='ok' "
        'AND c.brain_id=o.brain_id '
        "AND c.purpose='improve_compose' "
        'AND c.attempt=t.attempt '
        "AND c.context_ref='improvement:'||o.experiment_id "
        "AND c.mirror_ref='improvement_operation:'||o.id "
        "AND c.reason_ref='improvement_operation:'||o.id||':attempt:'||t.attempt "
        'AND a.experiment_id=o.experiment_id '
        'AND a.context_id=o.context_id '
        "AND a.id=json_extract(o.request_json,'$.compose_authorization_id') "
        'AND a.input_hash=o.input_hash '
        'AND a.input_hash=NEW.input_hash '
        'AND a.basis_hash=NEW.basis_hash '
        'AND a.definition_hash=e.definition_hash '
        "AND e.phase IN ('probing','comparing') "
        'AND NOT EXISTS(SELECT 1 FROM improvement_experiment_selections s '
        'WHERE s.experiment_id=e.id '
        'AND s.brain_id=e.brain_id) '
        "AND g.status='active' "
        'AND g.generation=1 '
        "AND cg.status='active' "
        'AND cg.generation=a.context_generation '
        'AND COALESCE((SELECT mode FROM improvement_policies '
        "WHERE brain_id=a.brain_id),'suggest')='suggest' "
        'AND COALESCE((SELECT version FROM improvement_policies '
        'WHERE brain_id=a.brain_id),0)=a.policy_version) '
        'OR (NEW.candidate_id IS NOT NULL '
        'AND EXISTS(SELECT 1 FROM improvement_skill_candidates '
        'WHERE id=NEW.candidate_id)) '
        "BEGIN SELECT RAISE(ABORT,'composition_scope_mismatch'); END"
    ),
    (
        'CREATE TRIGGER improvement_composed_candidate_scope BEFORE INSERT ON improvement_skill_candidates '
        'WHEN (NEW.ordinal=3 '
        'AND (NEW.authority_id IS NOT NULL '
        'OR NOT EXISTS (SELECT 1 FROM improvement_compositions p '
        'JOIN improvement_compose_authorizations a ON a.id=p.authorization_id '
        'AND a.brain_id=p.brain_id '
        'WHERE p.experiment_id=NEW.experiment_id '
        'AND p.brain_id=NEW.brain_id '
        "AND p.outcome='candidate' "
        'AND p.candidate_id=NEW.id '
        'AND a.context_id=NEW.context_id '
        'AND p.content_hash=NEW.content_hash '
        'AND p.patch_hash=NEW.patch_hash '
        'AND p.provenance_hash=NEW.provenance_hash))) '
        'OR (NEW.ordinal!=3 '
        'AND EXISTS(SELECT 1 FROM improvement_compositions '
        'WHERE candidate_id=NEW.id '
        'AND brain_id=NEW.brain_id)) '
        "BEGIN SELECT RAISE(ABORT,'composed_candidate_provenance_required'); END"
    ),
)
IMMUTABLE = ('improvement_compose_authorizations', 'improvement_compositions')


def _compose_additions():
    return SCHEMA + _immutable(IMMUTABLE)


def statements():
    """The whole of schema 8: overlaid historical statements followed by the compose ones."""
    return tuple(overlay(sql) for sql in historical_statements()) + _compose_additions()


def _normalized(sql):
    return ' '.join((sql or '').split()).rstrip(';')


def _assert_statements(connection, expected, *, error):
    """Raise `error` as soon as one expected statement is missing or differs beyond spacing."""
    listing = connection.execute(
        "SELECT name,sql FROM sqlite_master WHERE name LIKE 'improvement_%'"
    )
    on_disk = {entry['name']: _normalized(entry['sql']) for entry in listing}
    for wanted in expected:
        if on_disk.get(_name(wanted)) != _normalized(wanted):
            raise error('compose_schema_changed')


def assert_historical(connection):
    from improvement_store import SchemaError

    history = historical_statements()
    _assert_statements(connection, history, error=SchemaError)
    # A trigger or index nobody declared could hang off a table that is about to be rebuilt.
    # Dropping it would be wrong and so would trusting it, so the migration refuses to go on.
    declared = set(map(_name, history))
    attached = connection.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('trigger','index') "
        'AND sql IS NOT NULL AND tbl_name IN (?,?,?,?)',
        REBUILT,
    )
    if any(entry['name'] not in declared for entry in attached):
        raise SchemaError('unknown_compose_migration_dependency')


def assert_installed(connection):
    from improvement_store import ConflictError as Conflict

    _assert_statements(connection, statements(), error=Conflict)


def assert_roles_installed(connection):
    """Verify only the role authority; consumers of the views report their own problems."""
    from improvement_operation_schema import IMMUTABLE as ROLE_HISTORY
    from improvement_operation_schema import SCHEMA as ROLES
    from improvement_store import ConflictError as Conflict

    role_statements = [overlay(sql) for sql in (*ROLES, *_immutable(ROLE_HISTORY))]
    _assert_statements(connection, (*role_statements, *_compose_additions()), error=Conflict)


@contextmanager
def migration_transaction(store):
    tx = store._Tx(store)
    # _Tx issues BEGIN IMMEDIATE, COMMIT and ROLLBACK itself. Closing the connection here also
    # covers a failing PRAGMA or BEGIN, after which Python never calls _Tx.__exit__.
    with closing(tx.c):
        tx.c.execute('PRAGMA foreign_keys=OFF')
        with tx as db:
            yield db


def _rebuild_table(connection, name, sql):
    """Create, copy, drop and rename `name`, keeping every row in its rowid order."""
    temporary = f'{name}_compose_migration'
    connection.execute(_replace(sql, f'CREATE TABLE "{name}"(', f'CREATE TABLE {temporary}('))
    column_info = connection.execute(f'PRAGMA table_info("{name}")')
    column_list = ','.join('"' + column['name'] + '"' for column in column_info)
    copy = (
        f'INSERT INTO {temporary} ({column_list}) SELECT {column_list} FROM "{name}" ORDER BY rowid'
    )
    connection.execute(copy)
    connection.execute(f'DROP TABLE "{name}"')
    connection.execute(f'ALTER TABLE {temporary} RENAME TO "{name}"')


def _is_trigger(sql):
    return sql.startswith('CREATE TRIGGER ')


def _indexes_a_rebuilt_table(sql):
    if 'INDEX ' not in sql:
        return False
    return any(f' ON {table}(' in sql for table in REBUILT)


def _frozen_table(history, name):
    prefix = f'CREATE TABLE {name}('
    return next(sql for sql in history if sql.startswith(prefix))


def migrate(connection):
    from improvement_store import SchemaError

    assert_historical(connection)
    foreign_keys_flag = connection.execute('PRAGMA foreign_keys').fetchone()[0]
    if foreign_keys_flag != 0:
        raise SchemaError('compose_migration_requires_owned_connection')
    history = historical_statements()
    # A rename makes SQLite re-parse the triggers of unrelated tables, so every known guard is
    # dropped in this same transaction and recreated from its exact text further down.
    for trigger_sql in filter(_is_trigger, history):
        connection.execute(f'DROP TRIGGER {_name(trigger_sql)}')
    for table in REBUILT:
        _rebuild_table(connection, table, overlay(_frozen_table(history, table)))
    restored = [sql for sql in history if _is_trigger(sql) or _indexes_a_rebuilt_table(sql)]
    for statement in restored:
        connection.execute(overlay(statement))
    for statement in _compose_additions():
        connection.execute(statement)
    assert_installed(connection)
    if connection.execute('PRAGMA foreign_key_check').fetchone():
        raise SchemaError('compose_migration_foreign_key_violation')
