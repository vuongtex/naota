"""Read-only authoring metadata scoped to one owner.

Only ids, hashes and states are read here; candidate bodies, settings and engines stay untouched."""

from __future__ import annotations

import json
import time
from contextlib import closing

import improvement_cases as IC
import improvement_store as IM
from improvement_trial_records import _brain

# Candidate columns that appear unchanged in the public view.
_COPIED_FIELDS = (
    'context_id',
    'experiment_id',
    'target_id',
    'base_revision_id',
    'base_hash',
    'base_generation',
    'ordinal',
    'content_hash',
    'byte_size',
    'patch_hash',
    'provenance_hash',
    'semantic_status',
    'created_at',
)
_AUTHORITY_SELECT = (
    'SELECT a.*,g.generation,g.status,g.revoked_at FROM improvement_candidate_authorities a '
    'JOIN improvement_candidate_authority_grants g ON g.authority_id=a.id AND g.brain_id=a.brain_id '
)
_CONTEXT_PAGE = (
    'SELECT c.*,g.generation AS grant_generation,g.status AS grant_status,'
    't.id AS target_id,t.generation AS current_generation '
    'FROM improvement_trial_contexts c '
    'JOIN improvement_trial_context_grants g ON g.context_id=c.id AND g.brain_id=c.brain_id '
    'JOIN improvement_targets t ON t.brain_id=c.brain_id AND t.canonical_ref=? '
    "AND t.kind='skill' AND t.status='live' "
    'WHERE c.brain_id=? AND c.id>? '
    'AND EXISTS(SELECT 1 FROM json_each(c.target_generations_json) WHERE key=t.id) '
    'ORDER BY c.id LIMIT ?'
)
_REVOKE_OPERATION = 'candidate_authority_revoke'


_AUTHORITY_FIELDS = ('kind', 'generation', 'status', 'start', 'end', 'before_hash', 'after_hash')
_MISSING_GRANT = {'generation': None, 'status': 'unavailable'}
# Prefer the active grant; among the rest, the most recently created one.
_BEST_AUTHORITY = (
    _AUTHORITY_SELECT + 'WHERE a.brain_id=? AND (a.id=? OR a.candidate_id=?) '
    "ORDER BY CASE g.status WHEN 'active' THEN 0 ELSE 1 END,a.created_at DESC,a.id DESC"
)


def identifier(value):
    """Give back `value` if it is a well-formed record id; anything else is a ValueError."""
    well_formed = type(value) is str and IC._ID.fullmatch(value)
    if not well_formed:
        raise ValueError('invalid_candidate_identifier')
    return value


def _valid_skill_ref(ref):
    return type(ref) is str and IM._SOURCE.fullmatch(ref) and ref.startswith('skills/')


class CandidateRecords:
    def __init__(self, assets):
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_candidate_records_required')
        self.assets = assets
        self.store, self.blobs = assets.store, assets.blobs

    def _schema_at_least(self, version):
        return IM._schema_version(self.store) >= version

    def _reader(self):
        """Open a connection inside a read transaction; leaving the `with` block closes it."""
        db = self.store._conn()
        db.execute('BEGIN')
        return closing(db)

    @staticmethod
    def _row(db, brain_id, candidate_id):
        query = 'SELECT * FROM improvement_skill_candidates WHERE id=? AND brain_id=?'
        record = db.execute(query, (candidate_id, brain_id)).fetchone()
        if record is None:
            raise PermissionError('candidate_unavailable')
        return record

    @staticmethod
    def _authority(db, brain_id, authority_id):
        query = _AUTHORITY_SELECT + 'WHERE a.id=? AND a.brain_id=?'
        record = db.execute(query, (authority_id, brain_id)).fetchone()
        if record is None:
            raise PermissionError('candidate_authority_unavailable')
        return record

    @staticmethod
    def _authority_public(record):
        return {'authority_id': record['id'], **{name: record[name] for name in _AUTHORITY_FIELDS}}

    def _public(self, db, record):
        brain_id = record['brain_id']
        view = {name: record[name] for name in _COPIED_FIELDS}
        view['candidate_id'] = record['id']
        view['keep_base'] = record['content_hash'] == record['base_hash']
        best = db.execute(_BEST_AUTHORITY, (brain_id, record['authority_id'], record['id']))
        best = best.fetchone()
        view['edit_authority'] = self._authority_public(best) if best is not None else None
        context_grant = db.execute(
            'SELECT generation,status FROM improvement_trial_context_grants '
            'WHERE context_id=? AND brain_id=?',
            (record['context_id'], brain_id),
        ).fetchone()
        view['context_grant'] = dict(_MISSING_GRANT if context_grant is None else context_grant)
        return view

    def get(self, principal, candidate_id):
        owner_brain = _brain(principal)
        identifier(candidate_id)
        if not self._schema_at_least(4):
            raise PermissionError('candidate_unavailable')
        with self._reader() as db:
            record = self._row(db, owner_brain, candidate_id)
            return self._public(db, record)

    def list(self, principal, experiment_id):
        owner_brain = _brain(principal)
        identifier(experiment_id)
        if not self._schema_at_least(4):
            return []
        with self._reader() as db:
            cursor = db.execute(
                'SELECT * FROM improvement_skill_candidates WHERE brain_id=? AND experiment_id=? '
                'ORDER BY ordinal',
                (owner_brain, experiment_id),
            )
            return [self._public(db, record) for record in cursor]

    @staticmethod
    def _verified_contract(db, brain_id, association, context):
        """Load the contract manifest an association points at, refusing one that drifted."""
        contract = db.execute(
            'SELECT contract_json,manifest_hash FROM improvement_contracts WHERE brain_id=? AND id=?',
            (brain_id, association.get('contract_id')),
        ).fetchone()
        if (
            contract is None
            or contract['manifest_hash'] != association.get('contract_hash')
            or context['grant_hash'] != association.get('grant_hash')
        ):
            raise IM.ConflictError('candidate_context_association_changed')
        manifest = json.loads(contract['contract_json'])
        if IM._hash(manifest) == contract['manifest_hash']:
            return manifest
        raise IM.ConflictError('candidate_context_association_changed')

    @staticmethod
    def _objectives(db, brain_id, context):
        """Objective metadata of the context, taken from its immutable case-set associations."""
        wanted = (context['id'], context['experiment_id'])
        per_contract = {}
        case_sets = db.execute(
            'SELECT result_json FROM improvement_events WHERE brain_id=? '
            "AND operation='owner_trial_case_set' ORDER BY id",
            (brain_id,),
        )
        for (result_json,) in case_sets:
            association = json.loads(result_json)
            if (association.get('context_id'), association.get('experiment_id')) != wanted:
                continue
            manifest = CandidateRecords._verified_contract(db, brain_id, association, context)
            key = association['contract_id']
            per_contract[key] = {'contract_id': key, 'objective': manifest['objective']}
        return list(per_contract.values())

    def _context_item(self, db, brain_id, record):
        target = record['target_id']
        base_generations = json.loads(record['target_generations_json'])
        return {
            'context_id': record['id'],
            'experiment_id': record['experiment_id'],
            'target_id': target,
            'created_at': record['created_at'],
            'grant_status': record['grant_status'],
            'generation': record['grant_generation'],
            'base_generation': base_generations[target],
            'current_generation': record['current_generation'],
            'objectives': self._objectives(db, brain_id, record),
        }

    def contexts(self, principal, canonical_ref, *, cursor=None, limit=50):
        owner_brain = _brain(principal)
        limit_ok = type(limit) is int and 1 <= limit <= 100
        if not (_valid_skill_ref(canonical_ref) and limit_ok):
            raise ValueError('invalid_candidate_context_request')
        if cursor is not None:
            identifier(cursor)
        if not self._schema_at_least(3):
            return {'items': [], 'next_cursor': None}
        with self._reader() as db:
            # One extra row tells whether another page follows.
            fetched = db.execute(
                _CONTEXT_PAGE, (canonical_ref, owner_brain, cursor or '', limit + 1)
            ).fetchall()
            items = [self._context_item(db, owner_brain, record) for record in fetched[:limit]]
            follow = items[-1]['context_id'] if len(fetched) > limit else None
            return {'items': items, 'next_cursor': follow}

    def revoke_authority(self, principal, authority_id, *, expected_generation, event_key):
        owner_brain = _brain(principal)
        identifier(authority_id)
        generation_ok = type(expected_generation) is int and expected_generation >= 1
        if not generation_ok:
            raise ValueError('invalid_candidate_generation')
        if not self._schema_at_least(4):
            raise PermissionError('candidate_authority_unavailable')
        request = {'authority_id': authority_id, 'expected_generation': expected_generation}
        with self.store._Tx(self.store) as db:
            replayed = self.assets._replay(db, owner_brain, event_key, _REVOKE_OPERATION, request)
            if replayed is not None:
                return replayed
            authority = self._authority(db, owner_brain, authority_id)
            still_current = (
                authority['status'] == 'active' and authority['generation'] == expected_generation
            )
            if not still_current:
                raise IM.ConflictError('candidate_authority_stale')
            db.execute(
                'UPDATE improvement_candidate_authority_grants '
                "SET status='revoked',generation=generation+1,revoked_at=? "
                'WHERE authority_id=? AND brain_id=?',
                (time.time(), authority_id, owner_brain),
            )
            revoked = self._authority_public(self._authority(db, owner_brain, authority_id))
            self.assets._event(db, principal, event_key, _REVOKE_OPERATION, request, revoked)
            return revoked
