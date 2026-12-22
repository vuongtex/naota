"""Atomic owner case imports, bound to a real host context and a pinned contract.

Each association event is immutable history, never a live grant on the source. Reading one does
not warm sources or migrate stores, and dispatch must recheck the host's authority by itself.
"""

from contextlib import closing
import json

import improvement_cases as IC
from improvement_evaluation import EVALUATOR_PIN
import improvement_store as IM
from improvement_trial_file_sources import BrainFileFixtures
from improvement_trial_host import HostContextStore, _brain
from improvement_trial_sources import authorize_case

_OPERATION = 'owner_trial_case_set'
_FIELDS = set(
    'context_id experiment_id contract_id contract_hash case_set_id manifest_hash counts'
    ' grant_hash'.split()
)
_CASE_FIELDS = set('id family_key split task snapshot_ids answer'.split())
# Criterion kinds judged by a checker the host has registered.
_CHECKER_KINDS = frozenset(('host_checker', 'command_ok'))
_CHECKER_SHAPE = frozenset(('version', 'hash', 'check'))
_MAX_CASES = 1000
_EVENTS_QUERY = (
    'SELECT result_json FROM improvement_events WHERE brain_id=? AND operation=? ORDER BY id'
)


def _valid_id(value):
    return isinstance(value, str) and IC._ID.fullmatch(value) is not None


def _association(connection, brain, case_set_id):
    """The one association stored for `case_set_id`, or None. Two that differ are a conflict."""
    match = None
    for (raw,) in connection.execute(_EVENTS_QUERY, (brain, _OPERATION)):
        recorded = json.loads(raw)
        IC._fields(recorded, _FIELDS)
        if recorded['case_set_id'] == case_set_id:
            if match is not None and recorded != match:
                raise IM.ConflictError('trial_case_set_association_conflict')
            match = recorded
    return match


def _schema_ready(store):
    return IM._schema_version(store) >= 3


def _manifest_intact(row, column):
    return row['manifest_hash'] == IM._hash(json.loads(row[column]))


def read_association(assets, principal, case_set_id):
    """Past metadata only. No private answers, no source capture, no claim on the current grant."""
    owner = _brain(principal)
    if not _valid_id(case_set_id):
        raise ValueError('invalid_trial_case_set_id')
    if not _schema_ready(assets.store):
        raise PermissionError('trial_case_set_unassociated')
    with closing(assets.store._conn()) as db:
        meta = _association(db, owner, case_set_id)
        if meta is None:
            raise PermissionError('trial_case_set_unassociated')
        case_set = IC.CaseStore._row(db, 'improvement_case_sets', owner, case_set_id)
        contract = IC.CaseStore._row(db, 'improvement_contracts', owner, meta['contract_id'])
        context = HostContextStore._row(db, owner, meta['experiment_id'])
        stored = (
            (case_set, 'manifest_json', meta['manifest_hash']),
            (contract, 'contract_json', meta['contract_hash']),
        )
        for row, column, expected in stored:
            if row['manifest_hash'] != expected or not _manifest_intact(row, column):
                raise IM.ConflictError('trial_case_set_association_changed')
        if context['id'] != meta['context_id'] or context['grant_hash'] != meta['grant_hash']:
            raise IM.ConflictError('trial_case_set_association_changed')
        return meta


def _unchanged(before, after):
    # Both are `_authority` results: (context row, binding, contract hash, checker refs).
    if after[0]['id'] != before[0]['id']:
        return False
    return after[1:4] == before[1:4]


class TrialCaseAssociations:
    def __init__(self, host, *, checker_registry=None):
        concrete = type(host) is HostContextStore
        if not concrete or type(host.fixture_observer) is not BrainFileFixtures:
            raise TypeError('concrete_trial_association_host_required')
        self.host = host
        self.assets = host.assets
        self.store = host.store
        self.cases = IC.CaseStore(host.assets)
        registry = checker_registry if checker_registry is not None else {}
        if type(registry) is not dict:
            raise ValueError('invalid_trial_checker_registry')
        self.registry = registry

    def get(self, principal, case_set_id):
        return read_association(self.assets, principal, case_set_id)

    def _registered(self, pin):
        entry = self.registry.get(pin['checker_id'])
        if type(entry) is not dict or set(entry) != _CHECKER_SHAPE:
            return False
        same = entry['version'] == pin['version'] and entry['hash'] == pin['hash']
        return same and callable(entry['check'])

    def _pinned_contract(self, connection, brain_id, contract_id):
        row = self.cases._row(connection, 'improvement_contracts', brain_id, contract_id)
        contract = json.loads(row['contract_json'])
        IC._contract(contract)
        digest = row['manifest_hash']
        if digest != IM._hash(contract):
            raise IM.ConflictError('trial_contract_changed')
        if contract['evaluator'] != EVALUATOR_PIN:
            raise PermissionError('trial_contract_evaluator_unavailable')
        checkers = set()
        for criterion in contract['criteria']:
            if criterion['kind'] not in _CHECKER_KINDS:
                continue
            if not self._registered(criterion['config']):
                raise PermissionError('trial_contract_checker_unavailable')
            checkers.add(criterion['config']['checker_id'])
        return digest, sorted(checkers)

    def _authority(self, connection, principal, experiment_id, contract_id):
        host = self.host
        stored = host._row(connection, _brain(principal), experiment_id)
        source = host._decode(stored)['scope']['source_refs'][0]
        context, binding = host._snapshot_binding(connection, principal, experiment_id, source)
        contract_hash, refs = self._pinned_contract(connection, context['brain_id'], contract_id)
        return context, binding, contract_hash, refs

    def _authorize_all(self, db, brain, cases, imported, context, binding):
        pins = {'case_set_hash': imported['manifest_hash'], 'grant_hash': context['grant_hash']}
        content = binding['capture']['baseline_context']['content']
        inventory = binding['fixture_inventory']
        set_id = imported['case_set_id']
        for item in cases:
            authorize_case(
                db,
                brain,
                {'case_set_id': set_id, 'case_id': item['id'], 'pins': pins},
                inventory,
                blobs=self.host.blobs,
                baseline_content=content,
            )

    def create(self, principal, experiment_id, contract_id, cases, seed, *, event_key):
        owner = _brain(principal)
        if not (_valid_id(experiment_id) and _valid_id(contract_id)):
            raise ValueError('invalid_trial_association_request')
        frozen = IC._frozen(cases)
        sized = isinstance(frozen, list) and 1 <= len(frozen) <= _MAX_CASES
        if not sized or type(seed) is not int:
            raise ValueError('invalid_trial_cases')
        for item in frozen:
            IC._fields(item, _CASE_FIELDS)
        if not _schema_ready(self.store):
            raise PermissionError('trial_context_unavailable')
        payload = {
            'experiment_id': experiment_id,
            'contract_id': contract_id,
            'seed': seed,
            'cases_hash': IM._hash(frozen),
        }
        assets = self.assets
        host = self.host

        # Read-only pass: replay a completed request, otherwise capture the authority to pin.
        with closing(self.store._conn()) as db:
            host._row(db, owner, experiment_id)
            replayed = assets._replay(db, owner, event_key, _OPERATION, payload)
            if replayed is not None:
                return replayed
            pinned = self._authority(db, principal, experiment_id, contract_id)
        context, binding, contract_hash, refs = pinned
        host._snapshot_observe(principal, binding)
        case_key = 'owner-cases-' + IM._hash([experiment_id, contract_id, event_key])

        def recheck(db):
            current = self._authority(db, principal, experiment_id, contract_id)
            if not _unchanged(pinned, current):
                raise IM.ConflictError('trial_case_set_authority_changed')

        # Transactional pass: the authority may not have shifted since the first one.
        with self.store._Tx(self.store) as db:
            replayed = assets._replay(db, owner, event_key, _OPERATION, payload)
            if replayed is not None:
                return replayed
            recheck(db)
            with_refs = [{**item, 'evaluator_refs': refs} for item in frozen]
            imported, created = self.cases._put_case_set_in(
                db, principal, with_refs, seed, event_key=case_key
            )
            existing = _association(db, owner, imported['case_set_id'])
            metadata = {
                **imported,
                'context_id': context['id'],
                'experiment_id': experiment_id,
                'contract_id': contract_id,
                'contract_hash': contract_hash,
                'grant_hash': context['grant_hash'],
            }
            if existing is None:
                if not created:
                    raise PermissionError('trial_case_set_unassociated')
            elif existing != metadata:
                raise IM.ConflictError('trial_case_set_association_conflict')
            self._authorize_all(db, owner, frozen, imported, context, binding)
            host._snapshot_observe(principal, binding)
            recheck(db)
            assets._event(db, principal, event_key, _OPERATION, payload, metadata)
            return metadata
