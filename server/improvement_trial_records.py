"""Read a stored trial context and revoke its grant durably, without touching live sources.

Readers may use ImprovementStore.read_existing. Neither operation migrates the schema, opens an
ordinary source, probes native sign-in or queries a source.
"""

from __future__ import annotations

import hashlib
import json
import time
from contextlib import closing

import improvement_store as IM
from improvement_blobs import MAX_ASSET_BYTES, AssetUnavailable
from resonance_store import Principal

MAX_BINDING_BYTES = 8 * MAX_ASSET_BYTES
_CHUNK_LIMIT = MAX_BINDING_BYTES // MAX_ASSET_BYTES
_CONTEXTS_SINCE_SCHEMA = 3
_UNAVAILABLE = 'trial_context_unavailable'
_REVOKE_EVENT = 'trial_context_revoke'
_SELECT_CONTEXT = 'SELECT * FROM improvement_trial_contexts WHERE brain_id=? AND experiment_id=?'
_SELECT_GRANT = 'SELECT * FROM improvement_trial_context_grants WHERE context_id=? AND brain_id=?'
_MARK_REVOKED = (
    'UPDATE improvement_trial_context_grants'
    " SET status='revoked',generation=generation+1,revoked_at=? WHERE context_id=?"
)


def _baseline(binding):
    return binding['capture']['baseline_context']


# Each hash column of a context row, with the part of the decoded binding it has to match.
_HASHED_PARTS = (
    ('context_hash', _baseline),
    ('engine_config_hash', lambda binding: binding['engine_config']),
    ('grant_hash', lambda binding: binding['grant']),
    ('scope_hash', lambda binding: binding['scope']),
)
# Name in the public view -> column of the context row it is copied from.
_VIEW_COLUMNS = {
    'context_id': 'id',
    'experiment_id': 'experiment_id',
    'baseline_context_hash': 'context_hash',
    'scope_hash': 'scope_hash',
    'grant_hash': 'grant_hash',
    'engine_config_hash': 'engine_config_hash',
}


def _brain(principal):
    if isinstance(principal, Principal):
        return IM._brain(principal)
    raise PermissionError('owner_required')


def _single(cursor):
    found = cursor.fetchone()
    if found is None:
        raise PermissionError(_UNAVAILABLE)
    return found


class HostContextRecords:
    """Stored trial contexts of one ImprovementStore: decode, show and revoke them."""

    def __init__(self, assets):
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_trial_records_required')
        self.assets = assets
        self.store = assets.store
        self.blobs = assets.blobs

    @staticmethod
    def _row(connection, brain, experiment):
        return _single(connection.execute(_SELECT_CONTEXT, (brain, experiment)))

    @staticmethod
    def _grant(connection, row):
        return _single(connection.execute(_SELECT_GRANT, (row['id'], row['brain_id'])))

    def _binding_bytes(self, row) -> bytes:
        digests = json.loads(row['blob_hashes_json'])
        if not (isinstance(digests, list) and 1 <= len(digests) <= _CHUNK_LIMIT):
            raise AssetUnavailable('invalid_trial_context_chunks')
        data = b''.join(self.blobs.read(row['brain_id'], digest) for digest in digests)
        if len(data) > MAX_BINDING_BYTES or hashlib.sha256(data).hexdigest() != row['binding_hash']:
            raise AssetUnavailable('trial_context_hash_mismatch')
        return data

    def _decode(self, row):
        try:
            binding = json.loads(self._binding_bytes(row))
            mismatched = any(
                IM._hash(part(binding)) != row[column] for column, part in _HASHED_PARTS
            )
        except (ValueError, TypeError, KeyError, UnicodeError) as error:
            raise AssetUnavailable(_UNAVAILABLE) from error
        if mismatched:
            raise AssetUnavailable('trial_context_reference_mismatch')
        return binding

    def _public(self, connection, row):
        grant_row = self._grant(connection, row)
        binding = self._decode(row)
        view = {name: row[column] for name, column in _VIEW_COLUMNS.items()}
        view.update(
            engine_config=binding['engine_config'],
            target_generations=json.loads(row['target_generations_json']),
            policy_version=row['policy_version'],
            grant_status=grant_row['status'],
            generation=grant_row['generation'],
        )
        return view

    def _check_schema(self) -> None:
        if IM._schema_version(self.store) < _CONTEXTS_SINCE_SCHEMA:
            raise PermissionError(_UNAVAILABLE)

    def get(self, principal, experiment_id):
        brain = _brain(principal)
        self._check_schema()
        with closing(self.store._conn()) as connection:
            context = self._row(connection, brain, experiment_id)
            return self._public(connection, context)

    def revoke(self, principal, experiment_id, *, expected_generation, event_key):
        brain = _brain(principal)
        self._check_schema()
        payload = {'experiment_id': experiment_id, 'expected_generation': expected_generation}
        with self.store._Tx(self.store) as connection:
            replayed = self.assets._replay(connection, brain, event_key, _REVOKE_EVENT, payload)
            if replayed is not None:
                return replayed
            context = self._row(connection, brain, experiment_id)
            grant = self._grant(connection, context)
            same_generation = (
                type(expected_generation) is int and grant['generation'] == expected_generation
            )
            if grant['status'] != 'active' or not same_generation:
                raise IM.ConflictError('trial_context_grant_stale')
            connection.execute(_MARK_REVOKED, (time.time(), context['id']))
            outcome = self._public(connection, context)
            self.assets._event(connection, principal, event_key, _REVOKE_EVENT, payload, outcome)
            return outcome
