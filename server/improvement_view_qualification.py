"""Selected-final qualification claims owned inside the existing CaseStore registry (no flags)."""

import json
import secrets
import time

import improvement_store as istore
from improvement_cases import CaseStore
from improvement_comparison_results import ComparisonResults
from improvement_comparison_plans import ExperimentPlans
from improvement_experiments import _generation, _identifier
from improvement_view_schema import assert_installed
from improvement_views import EffectiveViews
from improvement_trial_records import _brain
from improvement_view_qualification_history import (
    OPERATION,
    families,
    load_qualification,
    pins_for,
    qualification_metadata,
    selection_rows,
)

# Fields the reservation event stores; a replay has to return exactly these.
_RESULT_KEYS = (
    'comparison_id',
    'reservation_id',
    'binding_hash',
    'selection_hash',
    'pins_hash',
    'family_hash',
)

_ALIAS_SQL = (
    'SELECT 1 FROM improvement_case_families r JOIN improvement_case_families q'
    ' ON q.brain_id=r.brain_id AND q.fingerprint=r.fingerprint'
    ' WHERE r.brain_id=? AND r.case_set_id=?'
    " AND r.split='regression' AND q.split='qualification' LIMIT 1"
)
_LINK_SQL = (
    'SELECT * FROM improvement_view_qualification_links WHERE comparison_id=? AND brain_id=?'
)
_OWNED_SQL = (
    'SELECT fingerprint FROM improvement_qualification_claims'
    ' WHERE reservation_id=? AND brain_id=?'
)
_RESERVED_SQL = 'SELECT 1 FROM improvement_qualification WHERE brain_id=? AND case_set_id=?'
_CLAIMED_SQL = 'SELECT 1 FROM improvement_qualification_claims WHERE brain_id=? AND fingerprint=?'
_EXPOSED_SQL = 'SELECT 1 FROM improvement_case_exposures WHERE brain_id=? AND fingerprint=?'
_SOURCES_SQL = (
    'SELECT DISTINCT s.status,s.manifest_json FROM improvement_case_sources c'
    ' JOIN improvement_snapshots s ON s.id=c.snapshot_id AND s.brain_id=c.brain_id'
    ' WHERE c.case_set_id=? AND c.brain_id=?'
)
_CONSUME_SQL = (
    "UPDATE improvement_qualification SET status='consumed',consumed_at=?"
    " WHERE id=? AND brain_id=? AND status='reserved'"
)
_ADD_RESERVATION = 'INSERT INTO improvement_qualification VALUES(?,?,?,?,?,?,?,?)'
_ADD_CLAIM = 'INSERT INTO improvement_qualification_claims VALUES(?,?,?)'
_LINK_TABLE = 'improvement_view_qualification_links'
_REPLAYABLE = ('reserved', 'consumed')


def _event_payload(comparison_id, binding_hash, selection_hash):
    return dict(
        comparison_id=comparison_id, binding_hash=binding_hash, selection_hash=selection_hash
    )


def _result_of(mapping):
    return {name: mapping[name] for name in _RESULT_KEYS}


def _insert(connection, table, record):
    names = ','.join(record)
    slots = ','.join('?' for _ in record)
    connection.execute(f'INSERT INTO {table} ({names}) VALUES ({slots})', tuple(record.values()))


def _any_row(db, sql, params):
    return db.execute(sql, params).fetchone()


def _same_store(plans, views):
    if type(plans) is not ExperimentPlans or type(views) is not EffectiveViews:
        return False
    return views.plans is plans and views.assets is plans.assets and views.store is plans.store


def _report_supported(saved, report, policy, refs, summary, is_selected):
    """Whether one saved tuning report is still exactly what its evidence supports."""
    if report['policy'] != policy or saved['policy_hash'] != istore._hash(policy):
        return False
    if report['result_refs'] != refs or report['summary'] != summary:
        return False
    if summary['complete'] is not True:
        return False
    return not is_selected or summary['selection_supported'] is True


class ViewQualification:
    def __init__(self, plans, views):
        if not _same_store(plans, views):
            raise TypeError('concrete_same_store_qualification_required')
        self.plans = plans
        self.views = views
        for name in ('assets', 'store', 'blobs'):
            setattr(self, name, getattr(plans, name))
        self.cases = plans.admission.trials.cases

    @staticmethod
    def _regression_aliases(connection, brain, case_set_id):
        """A qualification family that is also in regression would give the answer away."""
        if _any_row(connection, _ALIAS_SQL, (brain, case_set_id)):
            raise PermissionError('view_final_regression_qualification_alias')

    def _check_selected_reports(self, connection, principal, chosen):
        """Each saved tuning report must still be the newest one and fully backed."""
        owner_brain = _brain(principal)
        results = ComparisonResults(self.plans)
        experiment = chosen['experiment']['id']
        picked = chosen['selection']['ordinal']
        for saved in chosen['reports']:
            newest = self.plans._latest_tuning_report(
                connection, owner_brain, experiment, saved['ordinal']
            )
            if (newest['id'], newest['report_hash']) != (saved['id'], saved['report_hash']):
                raise istore.ConflictError('view_final_selection_reports_changed')
            meta = results._metadata(connection, owner_brain, saved['comparison_id'])
            snap = results._snapshot(connection, owner_brain, meta)
            stored = results.read(principal, saved['id'])
            refs, summary = results._evidence(principal, meta, snap)
            policy = results._policy(meta['definition'])
            backed = _report_supported(
                saved, stored, policy, refs, summary, saved['ordinal'] == picked
            )
            if not backed:
                raise PermissionError('view_final_selection_evidence_unavailable')

    def preview(self, connection, principal, comparison_id, *, expected_generation):
        owner_brain = _brain(principal)
        _identifier(comparison_id)
        _generation(expected_generation)
        assert_installed(connection)
        chosen = selection_rows(connection, owner_brain, comparison_id)
        if chosen['experiment']['generation'] != expected_generation:
            raise istore.ConflictError('experiment_state_stale')
        # Grant, source and meaning are proven before a single selected report is decrypted.
        self._capture_view(principal, comparison_id)
        self._regression_aliases(connection, owner_brain, chosen['definition']['case_set_id'])
        self._check_selected_reports(connection, principal, chosen)
        if chosen != selection_rows(connection, owner_brain, comparison_id):
            raise istore.ConflictError('view_final_selection_changed')
        # One more capture of the current view, now that every result and artifact was read.
        self._capture_view(principal, comparison_id)
        return chosen

    def _capture_view(self, principal, comparison_id):
        self.views.load_current(principal, comparison_id, 'baseline')

    def _replay_reservation(
        self, connection, brain, comparison_id, link, chosen, pins, binding, tokens
    ):
        """Reuse an earlier reservation, but only while each recorded hash still matches."""
        claim = self.cases._row(
            connection, 'improvement_qualification', brain, link['reservation_id']
        )
        held = sorted(item[0] for item in connection.execute(_OWNED_SQL, (claim['id'], brain)))
        recorded = (
            link['selection_hash'],
            link['binding_hash'],
            link['family_hash'],
            held,
            claim['pins_json'],
            claim['pins_hash'],
        )
        current = (
            chosen['selection_hash'],
            binding['binding_hash'],
            istore._hash(tokens),
            tokens,
            istore._json(pins),
            istore._hash(pins),
        )
        if recorded != current or claim['status'] not in _REPLAYABLE:
            raise istore.ConflictError('view_qualification_changed')
        payload = _event_payload(comparison_id, binding['binding_hash'], chosen['selection_hash'])
        echoed = self.assets._replay(
            connection, brain, link['reservation_event_key'], OPERATION, payload
        )
        if echoed != _result_of(link):
            raise PermissionError('view_qualification_event_unavailable')
        return claim['id']

    @staticmethod
    def _require_unclaimed(connection, brain, tokens):
        for fingerprint in tokens:
            key = (brain, fingerprint)
            if _any_row(connection, _CLAIMED_SQL, key) or _any_row(connection, _EXPOSED_SQL, key):
                raise istore.ConflictError('qualification_family_unavailable')

    @staticmethod
    def _require_current_sources(connection, brain, case_set_id, grant_hash):
        for found in connection.execute(_SOURCES_SQL, (case_set_id, brain)):
            stale = found['status'] != 'sufficient'
            if stale or json.loads(found['manifest_json'])['grant_hash'] != grant_hash:
                raise istore.ConflictError('stale_source_grant')

    def _reserve_in(self, connection, principal, comparison_id, *, expected_generation):
        self.cases._own_transaction(connection)
        owner_brain = _brain(principal)
        chosen = self.preview(
            connection, principal, comparison_id, expected_generation=expected_generation
        )
        spec = chosen['definition']
        pins = pins_for(chosen)
        binding = self.views._metadata(connection, owner_brain, comparison_id)
        case_set = spec['case_set_id']
        tokens = families(connection, owner_brain, case_set)
        earlier = _any_row(connection, _LINK_SQL, (comparison_id, owner_brain))
        if earlier is not None:
            return self._replay_reservation(
                connection, owner_brain, comparison_id, earlier, chosen, pins, binding, tokens
            )
        if _any_row(connection, _RESERVED_SQL, (owner_brain, case_set)):
            raise istore.ConflictError('qualification_already_reserved')
        self.cases._enabled(connection, owner_brain)
        self._require_unclaimed(connection, owner_brain, tokens)
        self._require_current_sources(connection, owner_brain, case_set, pins['grant_hash'])
        return self._record_reservation(
            connection, principal, owner_brain, comparison_id, chosen, pins, binding, tokens
        )

    def _record_reservation(
        self, connection, principal, owner_brain, comparison_id, chosen, pins, binding, tokens
    ):
        spec = chosen['definition']
        case_set = spec['case_set_id']
        new_id = 'iq_' + secrets.token_hex(12)
        stamp = time.time()
        pin_digest = istore._hash(pins)
        row = (
            new_id,
            owner_brain,
            case_set,
            pin_digest,
            istore._json(pins),
            'reserved',
            stamp,
            None,
        )
        connection.execute(_ADD_RESERVATION, row)
        connection.executemany(_ADD_CLAIM, [(owner_brain, t, new_id) for t in tokens])
        event_key = 'view-final-qualification-' + istore._hash([owner_brain, comparison_id])
        link = dict(
            comparison_id=comparison_id,
            brain_id=owner_brain,
            experiment_id=spec['experiment_id'],
            reservation_id=new_id,
            case_set_id=case_set,
            candidate_id=chosen['arm']['candidate_id'],
            selection_event_key=chosen['selection']['event_key'],
            reservation_event_key=event_key,
            selection_hash=chosen['selection_hash'],
            binding_hash=binding['binding_hash'],
            pins_hash=pin_digest,
            family_hash=istore._hash(tokens),
            created_at=stamp,
        )
        _insert(connection, _LINK_TABLE, link)
        payload = _event_payload(comparison_id, link['binding_hash'], link['selection_hash'])
        self.assets._event(connection, principal, event_key, OPERATION, payload, _result_of(link))
        return new_id

    def validate_current(self, connection, principal, request, proof):
        target = proof['comparison']['id']
        owner_brain = _brain(principal)
        experiment_row = self.plans.records._row(
            connection, owner_brain, request['pins']['experiment_id']
        )
        chosen = self.preview(
            connection, principal, target, expected_generation=experiment_row['generation']
        )
        loaded = load_qualification(connection, owner_brain, request, proof, blobs=self.blobs)
        if chosen != loaded['selection']:
            raise istore.ConflictError('view_final_selection_changed')
        return loaded

    def consume_in(self, connection, principal, request):
        self.cases._own_transaction(connection)
        owner_brain = _brain(principal)
        link, claim = qualification_metadata(connection, owner_brain, request)
        case = CaseStore._case(
            None, connection, owner_brain, request['case_set_id'], request['case_id']
        )
        if case['split'] != 'qualification' or request.get('qualification_id') != claim['id']:
            raise PermissionError('view_qualification_consumption_unavailable')
        if claim['status'] == 'reserved':
            connection.execute(_CONSUME_SQL, (time.time(), claim['id'], owner_brain))
        return link['reservation_id']
