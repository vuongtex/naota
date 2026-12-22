"""Write-once tables and insert guards for isolated skill views.

These rows never grant the power to run anything or to act with live authority; encrypted
manifests and the host's current authority are verified elsewhere. The triggers here only make
sure that a row's lineage inside the shared store is consistent, and that it cannot change.

The statements are assembled from small helpers, but the text they produce is fixed: once
whitespace is folded it must equal what existing databases already hold, because
`assert_installed` compares the two and treats any difference as a tampered schema. Any change
to a builder below must therefore leave the generated SQL identical.
"""

_SAME_BRAIN = 'id,brain_id'
_VARIANTS = "('baseline','candidate')"


# ------------------------------------------------------------------ column and key pieces


def _texts(*names):
    return [f'{name} TEXT NOT NULL' for name in names]


def _sha_hex(*columns):
    """CHECKs that each column is 64 lowercase hex characters."""
    return [f"CHECK(length({c})=64 AND {c} NOT GLOB '*[^0-9a-f]*')" for c in columns]


def _ref(local, table, remote=_SAME_BRAIN, suffix=''):
    return f'FOREIGN KEY({local}) REFERENCES {table}({remote}){suffix}'


def _owned(column, table):
    """A reference through (column, brain_id) to the (id, brain_id) key of another table."""
    return _ref(f'{column},brain_id', table)


def _table(name, *groups):
    parts = [part for group in groups for part in ([group] if isinstance(group, str) else group)]
    return f'CREATE TABLE {name}(' + ','.join(parts) + ')'


# ------------------------------------------------------------------ query pieces


def _jx(document, path):
    return f"json_extract({document},'$.{path}')"


def _select(source, *where, joins=()):
    """A `(SELECT 1 FROM ...)` subquery: joins first, then every WHERE term ANDed together."""
    joined = ''.join(f' JOIN {join}' for join in joins)
    return f'(SELECT 1 FROM {source}{joined} WHERE ' + ' AND '.join(where) + ')'


def _guard(name, table, condition, error):
    return (
        f'CREATE TRIGGER {name} BEFORE INSERT ON {table} WHEN {condition} '
        f"BEGIN SELECT RAISE(ABORT,'{error}'); END"
    )


# Joins shared by the qualification and effective-view guards.
_EXPERIMENT_OF_P = 'improvement_experiments e ON e.id=p.experiment_id AND e.brain_id=p.brain_id'
_ARM_OF_E = (
    'improvement_experiment_arms a ON a.experiment_id=e.id AND a.brain_id=e.brain_id '
    'AND a.ordinal=p.ordinal'
)
_SAME_TRIAL = 'l.trial_id=NEW.trial_id', 'l.brain_id=NEW.brain_id'


# ------------------------------------------------------------------ tables


_EFFECTIVE_VIEWS = _table(
    'improvement_effective_views',
    'id TEXT PRIMARY KEY',
    _texts('brain_id', 'experiment_id', 'target_id', 'context_id', 'comparison_id'),
    f'variant TEXT NOT NULL CHECK(variant IN {_VARIANTS})',
    _texts('candidate_id', 'base_revision_id', 'base_hash'),
    'base_generation INTEGER NOT NULL CHECK(base_generation>0)',
    _texts('source_authority_hash', 'semantic_receipt_id', 'manifest_hash', 'manifest_blob_hash'),
    'created_at REAL NOT NULL',
    'UNIQUE(id,brain_id)',
    'UNIQUE(comparison_id,brain_id,variant)',
    'CHECK(manifest_hash=manifest_blob_hash)',
    _sha_hex('manifest_hash', 'source_authority_hash'),
    [
        _owned(column, table)
        for column, table in (
            ('experiment_id', 'improvement_experiments'),
            ('target_id', 'improvement_targets'),
            ('context_id', 'improvement_trial_contexts'),
            ('comparison_id', 'improvement_comparisons'),
            ('candidate_id', 'improvement_skill_candidates'),
            ('base_revision_id', 'improvement_revisions'),
            ('semantic_receipt_id', 'improvement_semantic_receipts'),
        )
    ],
)

_VIEW_TRIAL_LINKS = _table(
    'improvement_view_trial_links',
    _texts('comparison_id', 'brain_id', 'experiment_id'),
    'cell_position INTEGER NOT NULL CHECK(cell_position BETWEEN 0 AND 3999)',
    _texts('trial_id', 'request_hash', 'pair_id', 'case_id'),
    'repeat INTEGER NOT NULL CHECK(repeat IN (1,2))',
    f'variant TEXT NOT NULL CHECK(variant IN {_VARIANTS})',
    _texts('view_id', 'view_hash', 'binding_hash'),
    'created_at REAL NOT NULL',
    'PRIMARY KEY(comparison_id,brain_id,cell_position)',
    'UNIQUE(trial_id,brain_id)',
    _sha_hex('view_hash', 'binding_hash'),
    _ref('comparison_id,brain_id', 'improvement_comparison_views', 'comparison_id,brain_id'),
    _owned('experiment_id', 'improvement_experiments'),
    _owned('trial_id', 'improvement_trials'),
    _owned('view_id', 'improvement_effective_views'),
)

_VIEW_ASSETS = _table(
    'improvement_effective_view_assets',
    _texts('view_id', 'brain_id'),
    'position INTEGER NOT NULL CHECK(position=0)',
    _texts('asset_id', 'canonical_ref', 'before_hash', 'content_hash', 'identity', 'authority_hash'),
    f'origin TEXT NOT NULL CHECK(origin IN {_VARIANTS})',
    'PRIMARY KEY(view_id,brain_id,position)',
    _owned('view_id', 'improvement_effective_views'),
)

_COMPARISON_VIEWS = _table(
    'improvement_comparison_views',
    _texts(
        'comparison_id', 'brain_id', 'base_view_id', 'candidate_view_id', 'semantic_receipt_id',
        'binding_hash', 'binding_blob_hash',
    ),
    'created_at REAL NOT NULL',
    'PRIMARY KEY(comparison_id,brain_id)',
    'CHECK(base_view_id!=candidate_view_id)',
    'CHECK(binding_hash=binding_blob_hash)',
    _sha_hex('binding_hash'),
    _owned('comparison_id', 'improvement_comparisons'),
    _owned('base_view_id', 'improvement_effective_views'),
    _owned('candidate_view_id', 'improvement_effective_views'),
    _owned('semantic_receipt_id', 'improvement_semantic_receipts'),
)

_QUALIFICATION_LINKS = _table(
    'improvement_view_qualification_links',
    _texts(
        'comparison_id', 'brain_id', 'experiment_id', 'reservation_id', 'case_set_id',
        'candidate_id', 'selection_event_key', 'reservation_event_key', 'selection_hash',
        'binding_hash', 'pins_hash', 'family_hash',
    ),
    'created_at REAL NOT NULL',
    'PRIMARY KEY(comparison_id,brain_id)',
    'UNIQUE(reservation_id,brain_id)',
    'UNIQUE(experiment_id,brain_id)',
    'CHECK(selection_event_key!=reservation_event_key)',
    _sha_hex('selection_hash', 'binding_hash', 'pins_hash', 'family_hash'),
    _ref('comparison_id,brain_id', 'improvement_comparison_views', 'comparison_id,brain_id'),
    _owned('experiment_id', 'improvement_experiments'),
    _owned('reservation_id', 'improvement_qualification'),
    _owned('case_set_id', 'improvement_case_sets'),
    _owned('candidate_id', 'improvement_skill_candidates'),
    _ref('brain_id,selection_event_key', 'improvement_events', 'brain_id,event_key'),
    _ref(
        'brain_id,reservation_event_key', 'improvement_events', 'brain_id,event_key',
        ' DEFERRABLE INITIALLY DEFERRED',
    ),
)


# ------------------------------------------------------------------ insert guards


def _qualification_guard():
    definition = 'e.definition_json'
    pins = 'q.pins_json'
    # Each reservation pin must equal this value; None means "the same key of the definition".
    pinned = (
        ('experiment_id', 'e.id'),
        ('base_bundle_hash', None),
        ('candidate_bundle_hash', 'a.envelope_hash'),
        ('contract_hash', None),
        ('case_set_hash', 'cs.manifest_hash'),
        ('engine_config_hash', None),
        ('grant_hash', None),
        ('scope_hash', None),
        ('policy_version', None),
    )
    never_reserved = 'NOT EXISTS' + _select(
        'improvement_events old',
        'old.brain_id=q.brain_id',
        "old.operation='qualification_reserve'",
        f"{_jx('old.result_json', 'reservation_id')}=q.id",
    )
    scope = _select(
        'improvement_comparisons p',
        'p.id=NEW.comparison_id', 'p.brain_id=NEW.brain_id', "p.kind='final'",
        'e.id=NEW.experiment_id',
        "s.choice='candidate'", 's.ordinal=p.ordinal', 's.definition_hash=e.definition_hash',
        'p.definition_hash=e.definition_hash', 'p.arm_hash=a.envelope_hash',
        'a.candidate_id=NEW.candidate_id',
        's.event_key=NEW.selection_event_key', "se.operation='experiment_select'",
        f"{_jx('se.result_json', 'experiment_id')}=e.id",
        f"{_jx('se.result_json', 'definition_hash')}=e.definition_hash",
        f"{_jx('se.result_json', 'phase')}='comparing'",
        'b.binding_hash=NEW.binding_hash',
        "q.status='reserved'", 'q.consumed_at IS NULL', 'q.case_set_id=NEW.case_set_id',
        'q.pins_hash=NEW.pins_hash',
        f"cs.id={_jx(definition, 'case_set_id')}",
        f"cs.manifest_hash={_jx(definition, 'case_set_hash')}",
        f"json_type({pins})='object'",
        f'(SELECT count(*) FROM json_each({pins}))=9',
        *(f'{_jx(pins, key)}={_jx(definition, key) if value is None else value}'
          for key, value in pinned),
        never_reserved,
        joins=(
            _EXPERIMENT_OF_P,
            _ARM_OF_E,
            'improvement_experiment_selections s ON s.experiment_id=e.id AND s.brain_id=e.brain_id',
            'improvement_comparison_views b ON b.comparison_id=p.id AND b.brain_id=p.brain_id',
            'improvement_qualification q ON q.id=NEW.reservation_id AND q.brain_id=e.brain_id',
            'improvement_case_sets cs ON cs.id=q.case_set_id AND cs.brain_id=q.brain_id',
            'improvement_events se ON se.brain_id=s.brain_id AND se.event_key=s.event_key',
        ),
    )
    return _guard(
        'improvement_view_qualification_scope', 'improvement_view_qualification_links',
        'NOT EXISTS ' + scope, 'view_qualification_scope_mismatch',
    )


def _effective_view_guard():
    scope = _select(
        'improvement_comparisons p',
        'p.id=NEW.comparison_id', 'p.brain_id=NEW.brain_id', 'e.id=NEW.experiment_id',
        'e.target_id=NEW.target_id', 'e.context_id=NEW.context_id', 'x.experiment_id=e.id',
        'c.id=NEW.candidate_id', 'c.experiment_id=e.id', 'c.context_id=e.context_id',
        'c.target_id=e.target_id',
        *(f'c.{field}=NEW.{field}' for field in ('base_revision_id', 'base_hash', 'base_generation')),
        'r.target_id=e.target_id', 'r.content_hash=c.base_hash',
        'a.envelope_hash=p.arm_hash', 'p.definition_hash=e.definition_hash',
        f"{_jx('a.envelope_json', 'source_authority_hash')}=NEW.source_authority_hash",
        's.experiment_id=e.id', 's.candidate_id=c.id',
        joins=(
            _EXPERIMENT_OF_P,
            _ARM_OF_E,
            'improvement_skill_candidates c ON c.id=a.candidate_id AND c.brain_id=a.brain_id',
            'improvement_revisions r ON r.id=c.base_revision_id AND r.brain_id=c.brain_id',
            'improvement_trial_contexts x ON x.id=e.context_id AND x.brain_id=e.brain_id',
            'improvement_semantic_receipts s ON s.id=NEW.semantic_receipt_id AND s.brain_id=e.brain_id',
        ),
    )
    return _guard(
        'improvement_effective_view_scope', 'improvement_effective_views',
        'NOT EXISTS ' + scope, 'effective_view_scope_mismatch',
    )


def _asset_guard():
    by_origin = (
        "((v.variant='baseline' AND NEW.asset_id=v.base_revision_id AND NEW.content_hash=v.base_hash) "
        "OR (v.variant='candidate' AND NEW.asset_id=c.id AND NEW.content_hash=c.content_hash))"
    )
    scope = _select(
        'improvement_effective_views v',
        'v.id=NEW.view_id', 'v.brain_id=NEW.brain_id', 'NEW.origin=v.variant',
        'NEW.canonical_ref=t.canonical_ref', 'NEW.identity=t.identity',
        'NEW.before_hash=v.base_hash', 'NEW.authority_hash=v.source_authority_hash',
        by_origin,
        joins=(
            'improvement_targets t ON t.id=v.target_id AND t.brain_id=v.brain_id',
            'improvement_skill_candidates c ON c.id=v.candidate_id AND c.brain_id=v.brain_id',
        ),
    )
    return _guard(
        'improvement_effective_view_asset_scope', 'improvement_effective_view_assets',
        'NOT EXISTS ' + scope, 'effective_view_asset_scope_mismatch',
    )


def _comparison_view_guard():
    def first_asset(alias, view):
        return (
            f'improvement_effective_view_assets {alias} ON {alias}.view_id={view}.id '
            f'AND {alias}.brain_id={view}.brain_id AND {alias}.position=0'
        )

    scope = _select(
        'improvement_effective_views b',
        'b.id=NEW.base_view_id', 'c.id=NEW.candidate_view_id', 'b.brain_id=NEW.brain_id',
        'b.comparison_id=NEW.comparison_id', "b.variant='baseline'", "c.variant='candidate'",
        'b.semantic_receipt_id=NEW.semantic_receipt_id',
        'c.semantic_receipt_id=NEW.semantic_receipt_id',
        'b.candidate_id=c.candidate_id', 'b.source_authority_hash=c.source_authority_hash',
        *(f'ba.{field}=ca.{field}' for field in ('canonical_ref', 'identity', 'before_hash')),
        joins=(
            'improvement_effective_views c ON c.comparison_id=b.comparison_id AND c.brain_id=b.brain_id',
            first_asset('ba', 'b'),
            first_asset('ca', 'c'),
        ),
    )
    return _guard(
        'improvement_comparison_view_scope', 'improvement_comparison_views',
        'NOT EXISTS ' + scope, 'comparison_view_scope_mismatch',
    )


def _runtime_fence():
    started = _select(
        'improvement_experiment_trial_links l',
        'l.comparison_id=NEW.comparison_id', 'l.brain_id=NEW.brain_id',
    )
    return _guard(
        'improvement_view_binding_runtime_fence', 'improvement_comparison_views',
        'EXISTS ' + started, 'comparison_runtime_already_started',
    )


def _legacy_trial_fence():
    bound = _select(
        'improvement_comparison_views b', 'b.comparison_id=NEW.comparison_id',
        'b.brain_id=NEW.brain_id',
    )
    linked = _select('improvement_view_trial_links l', *_SAME_TRIAL)
    versioned = _select(
        'improvement_trials t', 't.id=NEW.trial_id', 't.brain_id=NEW.brain_id',
        f"{_jx('t.request_json', 'version')}=4",
    )
    return _guard(
        'improvement_legacy_trial_view_fence', 'improvement_experiment_trial_links',
        f'EXISTS {bound} OR EXISTS{linked} OR EXISTS{versioned}', 'view_trial_version_required',
    )


def _view_trial_guard():
    request = 't.request_json'
    lineage = (
        ('comparison_id', 'p.id'),
        ('definition_hash', 'p.definition_hash'),
        ('matrix_hash', 'p.matrix_hash'),
        ('arm_hash', 'p.arm_hash'),
        ('arm_ordinal', 'p.ordinal'),
        ('context_id', 'v.context_id'),
        ('candidate_id', 'v.candidate_id'),
        ('cell_position', 'NEW.cell_position'),
        ('pair_id', 'NEW.pair_id'),
    )
    frozen = _select(
        'improvement_events ev',
        'ev.brain_id=b.brain_id', "ev.operation='comparison_views_freeze'",
        f"{_jx('ev.result_json', 'comparison_id')}=p.id",
        f"{_jx('ev.result_json', 'binding_hash')}=b.binding_hash",
        *(f"json_extract(ev.result_json,'$.views.'||NEW.variant||'.{key}')={value}"
          for key, value in (('view_id', 'v.id'), ('manifest_hash', 'NEW.view_hash'))),
    )
    scope = _select(
        'improvement_comparison_views b',
        'b.comparison_id=NEW.comparison_id', 'b.brain_id=NEW.brain_id',
        'p.experiment_id=NEW.experiment_id', 'v.experiment_id=NEW.experiment_id',
        'v.variant=NEW.variant', 'v.manifest_hash=NEW.view_hash', 'b.binding_hash=NEW.binding_hash',
        'NEW.cell_position<p.cell_count',
        "v.id=CASE NEW.variant WHEN 'baseline' THEN b.base_view_id ELSE b.candidate_view_id END",
        't.request_hash=NEW.request_hash',
        f"{_jx(request, 'version')}=4",
        f"{_jx(request, 'pins.experiment_id')}=NEW.experiment_id",
        *(f'{_jx(request, "lineage." + key)}={value}' for key, value in lineage),
        *(f'{_jx(request, key)}=NEW.{key}' for key in ('case_id', 'repeat', 'variant')),
        f"{_jx(request, 'view.view_id')}=v.id",
        f"{_jx(request, 'view.view_hash')}=NEW.view_hash",
        f"{_jx(request, 'view.binding_hash')}=b.binding_hash",
        'EXISTS' + frozen,
        joins=(
            'improvement_comparisons p ON p.id=b.comparison_id AND p.brain_id=b.brain_id',
            'improvement_effective_views v ON v.id=NEW.view_id AND v.brain_id=b.brain_id '
            'AND v.comparison_id=p.id',
            'improvement_effective_view_assets a ON a.view_id=v.id AND a.brain_id=v.brain_id '
            'AND a.position=0',
            'improvement_trials t ON t.id=NEW.trial_id AND t.brain_id=b.brain_id',
        ),
    )
    experiment_linked = _select('improvement_experiment_trial_links l', *_SAME_TRIAL)
    preparation_linked = _select('improvement_preparation_trial_links l', *_SAME_TRIAL)
    return _guard(
        'improvement_view_trial_scope', 'improvement_view_trial_links',
        f'NOT EXISTS {scope} OR EXISTS{experiment_linked} OR EXISTS{preparation_linked}',
        'view_trial_scope_mismatch',
    )


# Install order matters: improvement_store runs these one by one.
SCHEMA = (
    _EFFECTIVE_VIEWS,
    _VIEW_TRIAL_LINKS,
    _VIEW_ASSETS,
    _COMPARISON_VIEWS,
    _QUALIFICATION_LINKS,
    _qualification_guard(),
    _effective_view_guard(),
    _asset_guard(),
    _comparison_view_guard(),
    _runtime_fence(),
    _legacy_trial_fence(),
    _view_trial_guard(),
)

# History tables: improvement_store gives each an UPDATE and a DELETE refusal trigger.
IMMUTABLE = (
    'improvement_effective_views',
    'improvement_effective_view_assets',
    'improvement_comparison_views',
    'improvement_view_trial_links',
    'improvement_view_qualification_links',
)


# ------------------------------------------------------------------ install audit


def _squeeze(sql):
    """Collapse whitespace runs to one space and drop a trailing semicolon; None reads as ''."""
    return ' '.join((sql or '').split()).rstrip(';')


def _object_name(statement):
    """Name made by a CREATE TABLE or CREATE TRIGGER statement (third word, before any '(')."""
    return statement.split()[2].split('(', 1)[0]


def _expected():
    """Every statement this block owns, in install order: the schema, then two history
    refusals per immutable table."""
    refusal = "BEGIN SELECT RAISE(ABORT,'immutable_improvement_history'); END"
    statements = list(SCHEMA)
    for table in IMMUTABLE:
        statements += [
            f'CREATE TRIGGER {table}_{verb.lower()} BEFORE {verb} ON {table} {refusal}'
            for verb in ('UPDATE', 'DELETE')
        ]
    return statements


def assert_installed(connection):
    """Refuse with ConflictError('view_schema_changed') unless all tables, triggers and history
    refusals of this block exist with exactly their text.

    Called before any authority is used. It never repairs anything; a drifted schema is only
    refused.
    """
    from improvement_operation_schema import assert_installed as operation_schema_ok
    from improvement_store import ConflictError

    operation_schema_ok(connection)
    present = {
        row['name']: _squeeze(row['sql'])
        for row in connection.execute(
            "SELECT name,sql FROM sqlite_master WHERE name LIKE 'improvement_%'"
        )
    }
    if any(present.get(_object_name(sql)) != _squeeze(sql) for sql in _expected()):
        raise ConflictError('view_schema_changed')
