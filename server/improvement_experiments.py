"""Persistent metadata for the experiments an owner proposes.

This module never starts an engine, never captures a source and never recovers by itself. Each
state change is written through the owner's event log, so repeating a request with the same event
key hands back the answer it got the first time.
"""

from __future__ import annotations

import json
import time
from contextlib import closing

import improvement_cases as IC
import improvement_store as IM
from improvement_trial_records import _brain
from improvement_experiment_protocol import definition as _definition
from improvement_experiment_schema import TERMINAL_PHASES

# Blockers the host itself observed that may park an experiment in the `blocked` phase.
_BLOCKERS = {
    'source_unavailable',
    'runtime_unavailable',
    'quota_unavailable',
    'candidate_unavailable',
    'cleanup_unavailable',
    'reviewer_unavailable',
}
# Accepted reasons for the owner (or the host) to ask an experiment to stop.
_STOP_REASONS = {
    'owner_requested',
    'source_changed',
    'policy_changed',
    'candidate_rejected',
    'evidence_incomplete',
    'keep_base',
}

_SELECT_ONE = 'SELECT * FROM improvement_experiments WHERE id=? AND brain_id=?'
_CONTEXT_PINS = ('binding_hash', 'engine_config_hash', 'grant_hash', 'scope_hash', 'policy_version')
_ASSOCIATION_PINS = ('context_id', 'experiment_id', 'contract_id', 'contract_hash', 'grant_hash')
_REVISION_MANIFEST_KEYS = ('id', 'target_id', 'manifest_hash', 'content_hash')
# Public view key -> experiment column. Only the experiment id is renamed.
_PUBLIC_COLUMNS = (('experiment_id', 'id'),) + tuple(
    (column, column)
    for column in (
        'context_id',
        'target_id',
        'definition_hash',
        'phase',
        'generation',
        'verdict',
        'resume_from',
        'blocker_hash',
        'stop_kind',
        'created_at',
        'updated_at',
    )
)
_NOT_FINISHED = "AND phase NOT IN ('completed','rejected','inconclusive','cancelled','stale')"
_MANAGED_OWNERSHIP = ('user_managed', 'user_protected')


def _generation(value):
    """Accept only a positive int small enough for a signed 64-bit column."""
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError('invalid_experiment_generation')


def _identifier(value):
    """Hand back `value` if it is a well-formed record id; raise ValueError otherwise."""
    well_formed = type(value) is str and IC._ID.fullmatch(value)
    if not well_formed:
        raise ValueError('invalid_experiment_identifier')
    return value


def _stale_for_change(row, expected_generation):
    """Whether the row has moved past `expected_generation` or already finishes or stops."""
    if row['generation'] != expected_generation:
        return True
    return row['phase'] in TERMINAL_PHASES or row['phase'] == 'stopping'


def _context_drifted(context, grant, value, expected_context_generation):
    checks = (
        lambda: context['id'] != value['context_id'],
        lambda: grant['generation'] != expected_context_generation,
        lambda: grant['generation'] != value['context_generation'],
        lambda: json.loads(context['target_generations_json'])
        != {value['target_id']: value['base_generation']},
        lambda: context['context_hash'] != value['baseline_context_hash'],
    )
    if any(check() for check in checks):
        return True
    return any(context[pin] != value[pin] for pin in _CONTEXT_PINS)


def _target_drifted(target, value):
    pinned = (
        ('generation', 'base_generation'),
        ('current_revision_id', 'base_revision_id'),
        ('source_hash', 'base_hash'),
    )
    if target['kind'] != 'skill' or target['status'] != 'live':
        return True
    if any(target[column] != value[field] for column, field in pinned):
        return True
    return target['ownership'] not in _MANAGED_OWNERSHIP


def _bundle_drifted(target, revision, bundle, value):
    bundle_manifest = json.loads(bundle['manifest_json'])
    revision_ok = (
        revision['target_id'] == target['id']
        and revision['content_hash'] == value['base_hash']
        and IM._hash(json.loads(revision['manifest_json'])) == revision['manifest_hash']
    )
    if not revision_ok:
        return True
    bundle_ok = (
        bundle['manifest_hash'] == value['base_bundle_hash']
        and IM._hash(bundle_manifest) == bundle['manifest_hash']
    )
    if not bundle_ok:
        return True
    return bundle_manifest != [{key: revision[key] for key in _REVISION_MANIFEST_KEYS}]


def _contract_drifted(contract, terms, value, evaluator_pin):
    metric = {
        'criterion_id': value['endpoint']['criterion_id'],
        'direction': 'higher',
        'aggregation': 'all_pass',
    }
    if contract['manifest_hash'] != value['contract_hash']:
        return True
    if IM._hash(terms) != contract['manifest_hash']:
        return True
    if terms['evaluator'] != value['evaluator'] or value['evaluator'] != evaluator_pin:
        return True
    return terms['primary_metric'] != metric


def _case_set_drifted(case_set, value):
    declared = case_set['manifest_hash']
    if declared != value['case_set_hash']:
        return True
    return IM._hash(json.loads(case_set['manifest_json'])) != declared


def _checked_target(principal, experiment_id, expected_generation):
    """Validate the owner, the experiment id and the generation, in that order."""
    owner_brain = _brain(principal)
    _identifier(experiment_id)
    _generation(expected_generation)
    return owner_brain


class ExperimentRecords:
    def __init__(self, assets):
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_experiment_store_required')
        self.assets = assets
        self.store, self.blobs = assets.store, assets.blobs

    @staticmethod
    def _row(db, brain_id, experiment_id):
        record = db.execute(_SELECT_ONE, (experiment_id, brain_id)).fetchone()
        if record is None:
            raise PermissionError('experiment_unavailable')
        return record

    def _available(self):
        if IM._schema_version(self.store) >= 5:
            return
        raise PermissionError('experiment_unavailable')

    @staticmethod
    def _public(row):
        """Owner-facing view of `row`, refused when the stored definition no longer agrees."""
        saved = _definition(json.loads(row['definition_json']))
        consistent = IM._hash(saved) == row['definition_hash'] and (
            saved['experiment_id'],
            saved['context_id'],
            saved['target_id'],
        ) == (row['id'], row['context_id'], row['target_id'])
        if not consistent:
            raise IM.ConflictError('experiment_definition_changed')
        public = {key: row[column] for key, column in _PUBLIC_COLUMNS}
        public['authority_status'] = 'not_checked'
        return public

    def _bound_in(self, connection, brain, value, expected_context_generation):
        """Compare `value` with the authority SQL holds at this moment.

        This covers the database side only; plans must still observe the real sources before
        committing anything.
        """
        from improvement_trial_records import HostContextRecords
        from improvement_trial_associations import _association
        from improvement_evaluation import EVALUATOR_PIN

        def stored(table, key):
            return IC.CaseStore._row(connection, table, brain, value[key])

        context = HostContextRecords._row(connection, brain, value['experiment_id'])
        grant = HostContextRecords._grant(connection, context)
        if grant['status'] != 'active':
            raise PermissionError('trial_source_grant_revoked')
        if _context_drifted(context, grant, value, expected_context_generation):
            raise IM.ConflictError('experiment_context_changed')

        policy = self.assets._policy(connection, brain)
        if policy['mode'] == 'off':
            raise PermissionError('improvement_disabled')
        if policy['version'] != value['policy_version']:
            raise IM.ConflictError('experiment_policy_changed')

        target = self.assets._target(connection, brain, value['target_id'])
        if _target_drifted(target, value):
            raise IM.ConflictError('experiment_base_changed')
        revision = stored('improvement_revisions', 'base_revision_id')
        bundle = stored('improvement_bundles', 'base_bundle_id')
        if _bundle_drifted(target, revision, bundle, value):
            raise IM.ConflictError('experiment_base_changed')

        contract = stored('improvement_contracts', 'contract_id')
        terms = json.loads(contract['contract_json'])
        IC._contract(terms)
        if _contract_drifted(contract, terms, value, EVALUATOR_PIN):
            raise IM.ConflictError('experiment_contract_changed')

        case_set = stored('improvement_case_sets', 'case_set_id')
        if _case_set_drifted(case_set, value):
            raise IM.ConflictError('experiment_case_set_changed')
        association = _association(connection, brain, value['case_set_id'])
        unassociated = association is None or any(
            association.get(pin) != value[pin] for pin in _ASSOCIATION_PINS
        )
        if unassociated:
            raise PermissionError('experiment_case_set_unassociated')
        if association['manifest_hash'] != value['case_set_hash']:
            raise IM.ConflictError('experiment_case_set_changed')

    def _finish(self, connection, principal, brain, experiment_id, event_key, kind, payload):
        """Re-read the updated row, record the event, and return the row's public view."""
        public = self._public(self._row(connection, brain, experiment_id))
        self.assets._event(connection, principal, event_key, kind, payload, public)
        return public

    def create(self, principal, definition, *, expected_context_generation, event_key):
        """Save a proposed experiment; this grants no source, trial or model access."""
        # A malformed principal is refused before anything else happens.
        _brain(principal)
        normalized = _definition(definition)
        _generation(expected_context_generation)
        IM.ensure(self.store)
        with self.store._Tx(self.store) as db:
            return self._create_in(
                db, principal, normalized, expected_context_generation, event_key
            )

    def _create_in(self, connection, principal, value, expected_context_generation, event_key):
        """Create the experiment inside a transaction the caller already holds."""
        IC.CaseStore(self.assets)._own_transaction(connection)
        owner_brain = _brain(principal)
        normalized = _definition(value)
        _generation(expected_context_generation)
        request = {
            'definition': normalized,
            'expected_context_generation': expected_context_generation,
        }
        replayed = self.assets._replay(
            connection, owner_brain, event_key, 'experiment_create', request
        )
        if replayed is not None:
            return replayed
        self._bound_in(connection, owner_brain, normalized, expected_context_generation)
        new_id = normalized['experiment_id']
        existing = connection.execute(_SELECT_ONE, (new_id, owner_brain)).fetchone()
        if existing is not None:
            if existing['definition_hash'] != IM._hash(normalized):
                raise IM.ConflictError('experiment_identity_conflict')
            public = self._public(existing)
        else:
            self._insert(connection, owner_brain, normalized)
            public = self._public(self._row(connection, owner_brain, new_id))
        self.assets._event(connection, principal, event_key, 'experiment_create', request, public)
        return public

    @staticmethod
    def _insert(connection, brain, value):
        running = connection.execute(
            f'SELECT 1 FROM improvement_experiments WHERE brain_id=? {_NOT_FINISHED}', (brain,)
        ).fetchone()
        if running:
            raise IM.ConflictError('experiment_brain_busy')
        now = time.time()
        columns = (
            value['experiment_id'],
            brain,
            value['context_id'],
            value['target_id'],
            IM._hash(value),
            IM._json(value),
            now,
            now,
        )
        connection.execute(
            'INSERT INTO improvement_experiments(id,brain_id,context_id,target_id,'
            'definition_hash,definition_json,phase,generation,created_at,updated_at) '
            "VALUES(?,?,?,?,?,?,'proposed',1,?,?)",
            columns,
        )

    def block(self, principal, experiment_id, blocker, *, expected_generation, event_key):
        """Park the experiment on a host-seen blocker; reading status never reruns preflight."""
        owner_brain = _checked_target(principal, experiment_id, expected_generation)
        frozen = IC._frozen(blocker)
        IC._fields(frozen, {'code', 'fingerprint'})
        if type(frozen['code']) is not str or frozen['code'] not in _BLOCKERS:
            raise ValueError('invalid_experiment_blocker')
        IC._digest(frozen['fingerprint'])
        self._available()
        request = {
            'experiment_id': experiment_id,
            'blocker': frozen,
            'expected_generation': expected_generation,
        }
        with self.store._Tx(self.store) as db:
            replayed = self.assets._replay(db, owner_brain, event_key, 'experiment_block', request)
            if replayed is not None:
                return replayed
            current = self._row(db, owner_brain, experiment_id)
            if _stale_for_change(current, expected_generation):
                raise IM.ConflictError('experiment_state_stale')
            # When already blocked, keep the phase the first blocker saved.
            if current['phase'] == 'blocked':
                return_phase = current['resume_from']
            else:
                return_phase = current['phase']
            db.execute(
                "UPDATE improvement_experiments SET phase='blocked',generation=generation+1,"
                'resume_from=?,blocker_json=?,blocker_hash=?,updated_at=? '
                'WHERE id=? AND brain_id=?',
                (
                    return_phase,
                    IM._json(frozen),
                    IM._hash(frozen),
                    time.time(),
                    experiment_id,
                    owner_brain,
                ),
            )
            return self._finish(
                db, principal, owner_brain, experiment_id, event_key, 'experiment_block', request
            )

    def resume(
        self, principal, experiment_id, *, observed_fingerprint, expected_generation, event_key
    ):
        """Leave `blocked` after the host's own preflight; HTTP never supplies the fingerprint."""
        _checked_target(principal, experiment_id, expected_generation)
        IC._digest(observed_fingerprint)
        self._available()
        with self.store._Tx(self.store) as db:
            return self._resume_in(
                db,
                principal,
                experiment_id,
                observed_fingerprint=observed_fingerprint,
                expected_generation=expected_generation,
                event_key=event_key,
            )

    def _resume_in(
        self,
        connection,
        principal,
        experiment_id,
        *,
        observed_fingerprint,
        expected_generation,
        event_key,
    ):
        IC.CaseStore(self.assets)._own_transaction(connection)
        owner_brain = _brain(principal)
        request = {
            'experiment_id': experiment_id,
            'observed_fingerprint': observed_fingerprint,
            'expected_generation': expected_generation,
        }
        replayed = self.assets._replay(
            connection, owner_brain, event_key, 'experiment_resume', request
        )
        if replayed is not None:
            return replayed
        current = self._row(connection, owner_brain, experiment_id)
        if (current['phase'], current['generation']) != ('blocked', expected_generation):
            raise IM.ConflictError('experiment_state_stale')
        saved_blocker = json.loads(current['blocker_json'])
        if IM._hash(saved_blocker) != current['blocker_hash']:
            raise IM.ConflictError('experiment_blocker_changed')
        if observed_fingerprint == saved_blocker['fingerprint']:
            raise IM.ConflictError('experiment_blocker_unchanged')
        saved = _definition(json.loads(current['definition_json']))
        self._bound_in(connection, owner_brain, saved, saved['context_generation'])
        connection.execute(
            'UPDATE improvement_experiments SET phase=resume_from,generation=generation+1,'
            'resume_from=NULL,blocker_json=NULL,blocker_hash=NULL,updated_at=? '
            'WHERE id=? AND brain_id=?',
            (time.time(), experiment_id, owner_brain),
        )
        return self._finish(
            connection,
            principal,
            owner_brain,
            experiment_id,
            event_key,
            'experiment_resume',
            request,
        )

    def begin_stop(self, principal, experiment_id, *, kind, reason, expected_generation, event_key):
        """Stop further dispatch; Task6 drains real ownership before anything becomes final."""
        owner_brain = _checked_target(principal, experiment_id, expected_generation)
        valid_kind = type(kind) is str and kind in TERMINAL_PHASES
        valid_reason = type(reason) is str and reason in _STOP_REASONS
        if not (valid_kind and valid_reason):
            raise ValueError('invalid_experiment_stop')
        self._available()
        request = {
            'experiment_id': experiment_id,
            'kind': kind,
            'reason': reason,
            'expected_generation': expected_generation,
        }
        with self.store._Tx(self.store) as db:
            replayed = self.assets._replay(db, owner_brain, event_key, 'experiment_stop', request)
            if replayed is not None:
                return replayed
            current = self._row(db, owner_brain, experiment_id)
            if _stale_for_change(current, expected_generation):
                raise IM.ConflictError('experiment_state_stale')
            db.execute(
                "UPDATE improvement_experiments SET phase='stopping',generation=generation+1,"
                'stop_kind=?,stop_event_key=?,stop_reason=?,updated_at=? '
                'WHERE id=? AND brain_id=?',
                (kind, event_key, reason, time.time(), experiment_id, owner_brain),
            )
            return self._finish(
                db, principal, owner_brain, experiment_id, event_key, 'experiment_stop', request
            )

    def get(self, principal, experiment_id):
        owner_brain = _brain(principal)
        _identifier(experiment_id)
        self._available()
        with closing(self.store._conn()) as db:
            found = self._row(db, owner_brain, experiment_id)
            return self._public(found)

    def list(self, principal, *, cursor=None, limit=50):
        owner_brain = _brain(principal)
        if type(limit) is not int or not 0 < limit <= 100:
            raise ValueError('invalid_experiment_limit')
        if cursor is not None:
            _identifier(cursor)
        if IM._schema_version(self.store) < 5:
            return {'items': [], 'next_cursor': None}
        with closing(self.store._conn()) as db:
            # Asking for one row past the page shows whether a next page exists.
            fetched = db.execute(
                'SELECT * FROM improvement_experiments WHERE brain_id=? AND id>? '
                'ORDER BY id LIMIT ?',
                (owner_brain, cursor or '', limit + 1),
            ).fetchall()
            items = list(map(self._public, fetched[:limit]))
        following = items[-1]['experiment_id'] if len(fetched) > limit else None
        return {'items': items, 'next_cursor': following}
