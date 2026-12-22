"""Admitting a trial the owner started: confirm the native engine, then reserve the slot atomically.

Nothing in this module is async. It never dispatches, resumes or retries a query: the caller keeps
the off-loop call alive across cancellation and shutdown, then hands the exact request it receives
to TrialTasks. Owner events carry IDs and hashes only. Under M1 the baseline and the candidate have
to be the same captured bytes; a changed candidate would need a trusted body-only authoring path,
which does not exist yet, so it is reported as unavailable.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import time

import improvement_cases as IC
from improvement_claude import ClaudeTrialAdapter
import improvement_store as IM
from improvement_trial_associations import (
    _FIELDS,
    TrialCaseAssociations,
    _association,
)
from improvement_trial_host import HostContextStore, _brain
from improvement_trial_requests import MAX_TIMEOUT_SECONDS, validate_body
from improvement_trials import TrialStore, _request

_START_OP = 'trial_owner_start'
_PLAN_OP = 'trial_owner_plan'
# The fields a stored revision manifest has, no more and no fewer.
_REVISION_FIELDS = frozenset(
    (
        'kind',
        'canonical_ref',
        'source_hash',
        'protected_hash',
        'enabled',
        'ownership',
        'identity',
        'agent_key',
    )
)
_STARTED_FIELDS = frozenset(('trial_id', 'reserve_event_key', 'plan_hash'))
# A replayed plan has to agree with these start fields, and then with these request fields.
_PUBLIC_PLAN_FIELDS = (
    'contract_id',
    'case_set_id',
    'base_bundle_id',
    'candidate_bundle_id',
    'timeout_seconds',
)
_REQUEST_PLAN_FIELDS = ('pins', 'baseline_context_hash', 'target_generations')
# What a revision manifest copies from its target.
_FROM_TARGET = ('kind', 'canonical_ref', 'source_hash', 'protected_hash', 'ownership', 'identity')
_ITEM_FIELDS = ('id', 'target_id', 'manifest_hash', 'content_hash')
_PINNED_CONTEXT = ('engine_config_hash', 'grant_hash', 'policy_version', 'scope_hash')
_SLOT_PARTS = ('experiment_id', 'variant', 'case_set_id', 'case_id', 'repeat')
_START_CHANGED = 'trial_owner_start_changed'
_ASSOCIATION_CHANGED = 'trial_case_set_association_changed'
_PLAN_QUERY = (
    'SELECT request_hash,result_json FROM improvement_events '
    'WHERE brain_id=? AND event_key=? AND operation=?'
)
_SLOT_QUERY = 'SELECT 1 FROM improvement_trials WHERE brain_id=? AND logical_key=?'
_TIMEOUT_POLICY = {
    'id': 'explicit-owner-trial',
    'version': 1,
    'maximum_seconds': MAX_TIMEOUT_SECONDS,
}


@dataclass(frozen=True)
class AdmittedTrial:
    """Passed around inside the host only; the raw request never becomes an HTTP response."""

    trial_id: str
    request: dict
    reserve_event_key: str


def _slot_key(public) -> str:
    """One trial slot is an experiment, a variant, a case set, a case and a repeat number."""
    return IM._hash([public[part] for part in _SLOT_PARTS])


def _reserve_event_key(owner, event_key):
    return 'owner-trial-reserve-' + IM._hash([owner, event_key])


def _plan_event_key(owner, experiment_id):
    return 'owner-trial-plan-' + IM._hash([owner, experiment_id])


def _intact_bytes(content, digest):
    return isinstance(content, bytes) and hashlib.sha256(content).hexdigest() == digest


def _usable_report(report):
    if type(report) is not dict:
        return False
    if report.get('supported') is not True or report.get('account_ready') is False:
        return False
    return report.get('domain') != 'qualification'


class TrialAdmission:
    def __init__(self, host, *, checker_registry=None):
        if type(host) is not HostContextStore:
            raise TypeError('concrete_trial_admission_host_required')
        self.host = host
        self.assets = host.assets
        self.store = host.store
        self.associations = TrialCaseAssociations(host, checker_registry=checker_registry)
        self.trials = TrialStore(host.assets, native_host=host)

    # A start that already happened

    def _saved_plan(self, db, owner, experiment_id):
        """The plan event recorded for an experiment, shape-checked; missing means a conflict."""
        params = (owner, _plan_event_key(owner, experiment_id), _PLAN_OP)
        found = db.execute(_PLAN_QUERY, params).fetchone()
        if found is None:
            raise IM.ConflictError(_START_CHANGED)
        saved = json.loads(found['result_json'])
        IC._fields(saved, {'plan', 'plan_hash'})
        return found['request_hash'], saved

    def _replay(self, connection, principal, public):
        owner = _brain(principal)
        key = public['event_key']
        started = self.assets._replay(connection, owner, key, _START_OP, public)
        if started is None:
            return None
        IC._fields(started, _STARTED_FIELDS)
        IC._digest(started['plan_hash'])
        reserve_key = started['reserve_event_key']
        if reserve_key != _reserve_event_key(owner, key):
            raise IM.ConflictError(_START_CHANGED)
        row = self.trials._row(connection, owner, started['trial_id'])
        request = _request(json.loads(row['request_json']))
        if IM._hash(request) != row['request_hash']:
            raise IM.ConflictError(_START_CHANGED)
        event_hash, saved = self._saved_plan(connection, owner, public['experiment_id'])
        plan = saved['plan']
        if not IM._hash(plan) == saved['plan_hash'] == started['plan_hash'] == event_hash:
            raise IM.ConflictError(_START_CHANGED)
        drifted = any(plan[field] != public[field] for field in _PUBLIC_PLAN_FIELDS) or any(
            plan[field] != request[field] for field in _REQUEST_PLAN_FIELDS
        )
        if drifted:
            raise IM.ConflictError(_START_CHANGED)
        reserved = self.assets._replay(connection, owner, reserve_key, 'trial_reserve', request)
        if reserved is None or reserved['trial_id'] != row['id']:
            raise IM.ConflictError(_START_CHANGED)
        return AdmittedTrial(row['id'], request, reserve_key)

    def _registry(self, refs):
        """Checkers in use, fingerprinted by ref, version, hash and the id of the check object."""
        entries = self.associations.registry
        prints = []
        for ref in refs:
            entry = entries[ref]
            prints.append((ref, entry['version'], entry['hash'], id(entry['check'])))
        return tuple(prints)

    # Bundles, and the source bytes they captured

    def _bundle(self, connection, brain, identifier, targets, *, baseline, blobs):
        refusal = 'trial_candidate_revision_unavailable'
        if baseline:
            refusal = 'trial_baseline_revision_unavailable'
        bundle = IC.CaseStore._row(connection, 'improvement_bundles', brain, identifier)
        listed = json.loads(bundle['manifest_json'])
        if type(listed) is not list or len(listed) != len(targets):
            raise PermissionError(refusal)
        if IM._hash(listed) != bundle['manifest_hash']:
            raise PermissionError(refusal)
        covered_ids = set()
        for item in listed:
            IC._fields(item, set(_ITEM_FIELDS))
            target_id = item['target_id']
            target = targets.get(target_id)
            if target is None or target_id in covered_ids:
                raise PermissionError(refusal)
            covered_ids.add(target_id)
            revision = IC.CaseStore._row(connection, 'improvement_revisions', brain, item['id'])
            manifest = json.loads(revision['manifest_json'])
            IC._fields(manifest, _REVISION_FIELDS)
            expected = {field: target[field] for field in _FROM_TARGET}
            expected.update(enabled=True, agent_key='')
            as_item = {field: revision[field] for field in _ITEM_FIELDS}
            faithful = (
                IM._json(manifest) == IM._json(expected)
                and revision['target_id'] == target_id
                and as_item == item
                and IM._hash(manifest) == revision['manifest_hash']
                and revision['content_hash'] == target['source_hash']
            )
            if not faithful:
                raise PermissionError(refusal)
            current = (
                IM.ImprovementStore._target(connection, brain, target_id) if baseline else None
            )
            if baseline and current['current_revision_id'] != item['id']:
                raise PermissionError(refusal)
            want = revision['content_hash']
            if want not in blobs:
                blobs[want] = self.host.blobs.read(brain, want)
            if not _intact_bytes(blobs[want], want):
                raise PermissionError(refusal)
        return bundle['manifest_hash']

    # Building the plan and the request

    def _linked_case(self, db, owner, public, context, contract_hash):
        """(case set row, case), once the case set is shown to belong to this context and pin."""
        set_id = public['case_set_id']
        link = _association(db, owner, set_id)
        if link is None:
            raise PermissionError('trial_case_set_unassociated')
        IC._fields(link, _FIELDS)
        pinned = (
            ('context_id', context['id']),
            ('experiment_id', public['experiment_id']),
            ('contract_id', public['contract_id']),
            ('contract_hash', contract_hash),
            ('grant_hash', context['grant_hash']),
        )
        if any(link[field] != value for field, value in pinned):
            raise PermissionError(_ASSOCIATION_CHANGED)
        store = self.associations.cases
        case_set = store._row(db, 'improvement_case_sets', owner, set_id)
        manifest = json.loads(case_set['manifest_json'])
        if case_set['manifest_hash'] != link['manifest_hash']:
            raise IM.ConflictError(_ASSOCIATION_CHANGED)
        if IM._hash(manifest) != case_set['manifest_hash']:
            raise IM.ConflictError(_ASSOCIATION_CHANGED)
        case = store._case(db, owner, set_id, public['case_id'])
        if [entry for entry in manifest['cases'] if entry['id'] == public['case_id']] != [case]:
            raise IM.ConflictError(_ASSOCIATION_CHANGED)
        return case_set, case

    def _prepare(self, connection, principal, public):
        owner = _brain(principal)
        context, binding, contract_hash, refs = self.associations._authority(
            connection, principal, public['experiment_id'], public['contract_id']
        )
        grant = self.host._grant(connection, context)
        if grant['generation'] != public['expected_context_generation']:
            raise IM.ConflictError('trial_context_grant_stale')
        case_set, case = self._linked_case(connection, owner, public, context, contract_hash)
        listed = binding['targets']
        targets = {target['id']: target for target in listed}
        if len(targets) != len(listed):
            raise PermissionError('trial_target_unavailable')
        if any(target['kind'] != 'skill' for target in targets.values()):
            raise PermissionError('trial_target_unavailable')
        cache = {}
        hashes = [
            self._bundle(connection, owner, public[field], targets, baseline=is_base, blobs=cache)
            for field, is_base in (('base_bundle_id', True), ('candidate_bundle_id', False))
        ]
        pins = dict(
            experiment_id=context['experiment_id'],
            base_bundle_hash=hashes[0],
            candidate_bundle_hash=hashes[1],
            contract_hash=contract_hash,
            case_set_hash=case_set['manifest_hash'],
        )
        for field in _PINNED_CONTEXT:
            pins[field] = context[field]
        IC.CaseStore._pin_shape(pins)
        generations = json.loads(context['target_generations_json'])
        shared = {'pins': pins, 'baseline_context_hash': context['context_hash']}
        request = {'version': 1, 'pins': pins}
        for field in ('case_set_id', 'case_id', 'variant', 'repeat'):
            request[field] = public[field]
        request['engine_config'] = binding['engine_config']
        request['baseline_context_hash'] = shared['baseline_context_hash']
        request['target_generations'] = generations
        plan = {'version': 1, 'context_id': context['id']}
        for field in ('contract_id', 'case_set_id', 'base_bundle_id', 'candidate_bundle_id'):
            plan[field] = public[field]
        plan.update(shared, target_generations=generations)
        plan['timeout_seconds'] = public['timeout_seconds']
        plan['timeout_policy'] = dict(_TIMEOUT_POLICY)
        return plan, request, case['split'], self._registry(refs)

    def _available(self, connection, brain, public, plan, request):
        key = _plan_event_key(brain, public['experiment_id'])
        earlier = self.assets._replay(connection, brain, key, _PLAN_OP, plan)
        if earlier is not None and earlier != {'plan': plan, 'plan_hash': IM._hash(plan)}:
            raise IM.ConflictError('trial_owner_plan_changed')
        if connection.execute(_SLOT_QUERY, (brain, _slot_key(public))).fetchone():
            raise IM.ConflictError('trial_identity_conflict')

    # Entry points

    def admit(self, principal, public_start_request):
        """An ordinary owner start: no qualification session is attached."""
        return self._admit(principal, public_start_request, session=None)

    def admit_qualification(self, session, principal, public_start_request):
        """A start made for a qualification session that owns this trial and passed preflight."""
        # Late import: the session module refers back to this one.
        from improvement_qualification_session import QualificationSession as _Session

        if type(session) is not _Session:
            raise TypeError('concrete_qualification_session_required')
        session._assert_trial_owner(self, principal)
        session._require_preflight()
        return self._admit(principal, public_start_request, session=session)

    def _fence_session(self, session, db, principal, public):
        """A qualification session must still own the trial, with its engine pin unchanged."""
        if session is not None:
            session._assert_trial_owner(self, principal)
            session._assert_native_current(connection=db)
            request = self._prepare(db, principal, public)[1]
            if request['engine_config'] != session._pin:
                raise PermissionError('qualification_pin_changed')
            self.host.live_guard(principal, request)
            session._require_preflight()
            session._assert_native_current(connection=db)

    def _still_prepared(self, db, principal, public, prepared):
        current = self._prepare(db, principal, public)
        if current != prepared:
            raise IM.ConflictError('trial_admission_authority_changed')

    def _save_plan(self, db, principal, owner, public, plan, digest):
        """The first admission of an experiment writes its plan event."""
        key = _plan_event_key(owner, public['experiment_id'])
        if self.assets._replay(db, owner, key, _PLAN_OP, plan) is None:
            saved = {'plan': plan, 'plan_hash': digest}
            self.assets._event(db, principal, key, _PLAN_OP, plan, saved)

    def _admit(self, principal, public_start_request, *, session=None):
        owner = _brain(principal)
        public = validate_body(public_start_request, 'start_trial')
        store = self.store

        def fence(db):
            self._fence_session(session, db, principal, public)

        if IM._schema_version(store) < 3:
            raise PermissionError('trial_context_unavailable')

        # Phase 1, read only: replay, lineage, preparation and a free slot.
        with closing(store._conn()) as db:
            fence(db)
            earlier = self._replay(db, principal, public)
            if earlier is not None:
                return earlier
            from improvement_experiment_lineage import require_experiment_version

            probe = {
                'version': 1,
                'case_set_id': public['case_set_id'],
                'pins': {'experiment_id': public['experiment_id']},
            }
            require_experiment_version(db, owner, probe)
            prepared = self._prepare(db, principal, public)
            plan, planned, split, _ = prepared
            self._available(db, owner, public, plan, planned)

        def live(request):
            frozen = IC._frozen(request)
            self.host.live_guard(principal, frozen)

        def slot_still_free(db):
            self._available(db, owner, public, plan, planned)
            live(planned)

        live(planned)

        def keep_current(db, _joined):
            # Preflight owns no attempt yet, so it keeps the admission plan, the free slot and
            # the real source authority current instead, checking each of them twice.
            for _round in range(2):
                self._still_prepared(db, principal, public, prepared)
                slot_still_free(db)
            return 'allow'

        # Phase 2: no reservation until the native engine is known to be there.
        if session is None:
            self._probe_native(principal, public, prepared, keep_current)
        live(planned)
        with closing(store._conn()) as db:
            fence(db)
            self._still_prepared(db, principal, public, prepared)

        # Phase 3: a single transaction saves the plan, reserves the slot and logs the start.
        reserve_key = _reserve_event_key(owner, public['event_key'])
        with store._Tx(store) as db:
            fence(db)
            earlier = self._replay(db, principal, public)
            if earlier is not None:
                return earlier
            self._still_prepared(db, principal, public, prepared)
            slot_still_free(db)
            digest = IM._hash(plan)
            self._save_plan(db, principal, owner, public, plan, digest)
            outgoing = planned
            if split == 'qualification':
                pins = planned['pins']
                held = self.associations.cases._reserve_qualification_in(
                    db,
                    principal,
                    public['case_set_id'],
                    pins,
                    event_key='owner-trial-qualification-' + IM._hash([owner, pins]),
                )
                outgoing = {**outgoing, 'qualification_id': held['reservation_id']}
            outgoing = {**outgoing, 'deadline_at': time.time() + public['timeout_seconds']}
            reserved = self.trials._reserve_in(db, principal, outgoing, event_key=reserve_key)
            live(outgoing)
            self._still_prepared(db, principal, public, prepared)
            trial_id = reserved['trial_id']
            summary = {'trial_id': trial_id, 'reserve_event_key': reserve_key, 'plan_hash': digest}
            self.assets._event(db, principal, public['event_key'], _START_OP, public, summary)
            fence(db)
            return AdmittedTrial(trial_id, IC._frozen(reserved['request']), reserve_key)

    def _probe_native(self, principal, public, prepared, keep_current):
        owner = _brain(principal)
        try:
            adapter = ClaudeTrialAdapter(prepared[1]['engine_config'])
            scope = dict(
                version=1,
                kind='trial_owner_admission',
                brain_id=owner,
                request_hash=IM._hash(public),
                authority_hash=IM._hash(prepared),
            )
            adapter.bind_native_authority(
                self.assets, principal, scope_hash=IM._hash(scope), current=keep_current
            )
            report = adapter.verify()
            if not _usable_report(report):
                raise ValueError('trial_native_unavailable')
            IC._digest(report.get('capability_hash'))
        except (OSError, ValueError, RuntimeError):
            raise ValueError('trial_native_unavailable') from None
