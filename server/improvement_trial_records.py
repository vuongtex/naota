"""Read back a stored trial context and revoke its grant for good, leaving live sources alone.

Readers may go through ImprovementStore.read_existing. Neither operation migrates the schema,
opens an ordinary source, checks native sign-in or runs a query against a source.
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
# Failures while decoding a binding, all reported as one unavailable context.
_DECODE_FAILURES = (ValueError, TypeError, KeyError, UnicodeError)


def _baseline(binding):
    return binding['capture']['baseline_context']


def _field(name):
    return lambda binding: binding[name]


# Every hash column of a context row, paired with the slice of the decoded binding it must match.
_HASHED_PARTS = (
    ('context_hash', _baseline),
    ('engine_config_hash', _field('engine_config')),
    ('grant_hash', _field('grant')),
    ('scope_hash', _field('scope')),
)
# Public view field -> the context row column it is taken from.
_VIEW_COLUMNS = {
    'context_id': 'id',
    'experiment_id': 'experiment_id',
    'baseline_context_hash': 'context_hash',
    'scope_hash': 'scope_hash',
    'grant_hash': 'grant_hash',
    'engine_config_hash': 'engine_config_hash',
}


def _brain(principal):
    if not isinstance(principal, Principal):
        raise PermissionError('owner_required')
    return IM._brain(principal)


def _one(conn, sql, params):
    row = conn.execute(sql, params).fetchone()
    if row is None:
        raise PermissionError(_UNAVAILABLE)
    return row


class HostContextRecords:
    """The stored trial contexts of one ImprovementStore: decoded, shown and revoked here."""

    def __init__(self, assets):
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_trial_records_required')
        self.assets = assets
        self.store = assets.store
        self.blobs = assets.blobs

    @staticmethod
    def _row(conn, brain, experiment):
        return _one(conn, _SELECT_CONTEXT, (brain, experiment))

    @staticmethod
    def _grant(conn, context):
        return _one(conn, _SELECT_GRANT, (context['id'], context['brain_id']))

    def _binding_bytes(self, row) -> bytes:
        chunks = json.loads(row['blob_hashes_json'])
        if not isinstance(chunks, list) or not 1 <= len(chunks) <= _CHUNK_LIMIT:
            raise AssetUnavailable('invalid_trial_context_chunks')
        joined = b''.join(self.blobs.read(row['brain_id'], chunk) for chunk in chunks)
        too_big = len(joined) > MAX_BINDING_BYTES
        if too_big or hashlib.sha256(joined).hexdigest() != row['binding_hash']:
            raise AssetUnavailable('trial_context_hash_mismatch')
        return joined

    def _decode(self, row):
        try:
            decoded = json.loads(self._binding_bytes(row))
            drifted = any(IM._hash(part(decoded)) != row[col] for col, part in _HASHED_PARTS)
        except _DECODE_FAILURES as exc:
            raise AssetUnavailable(_UNAVAILABLE) from exc
        if drifted:
            raise AssetUnavailable('trial_context_reference_mismatch')
        return decoded

    def _public(self, conn, row):
        grant = self._grant(conn, row)
        decoded = self._decode(row)
        view = {}
        for name, column in _VIEW_COLUMNS.items():
            view[name] = row[column]
        view['engine_config'] = decoded['engine_config']
        view['target_generations'] = json.loads(row['target_generations_json'])
        view['policy_version'] = row['policy_version']
        view['grant_status'] = grant['status']
        view['generation'] = grant['generation']
        return view

    def _owner_brain(self, principal):
        """The principal's brain, once the schema is known to hold trial contexts."""
        brain = _brain(principal)
        if IM._schema_version(self.store) < _CONTEXTS_SINCE_SCHEMA:
            raise PermissionError(_UNAVAILABLE)
        return brain

    def get(self, principal, experiment_id):
        brain = self._owner_brain(principal)
        with closing(self.store._conn()) as conn:
            return self._public(conn, self._row(conn, brain, experiment_id))

    def revoke(self, principal, experiment_id, *, expected_generation, event_key):
        brain = self._owner_brain(principal)
        request = {'experiment_id': experiment_id, 'expected_generation': expected_generation}
        with self.store._Tx(self.store) as tx:
            earlier = self.assets._replay(tx, brain, event_key, _REVOKE_EVENT, request)
            if earlier is not None:
                return earlier
            context = self._row(tx, brain, experiment_id)
            grant = self._grant(tx, context)
            current = (
                type(expected_generation) is int and grant['generation'] == expected_generation
            )
            if grant['status'] != 'active' or not current:
                raise IM.ConflictError('trial_context_grant_stale')
            tx.execute(_MARK_REVOKED, (time.time(), context['id']))
            outcome = self._public(tx, context)
            self.assets._event(tx, principal, event_key, _REVOKE_EVENT, request, outcome)
            return outcome
