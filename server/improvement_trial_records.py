"""Stored trial contexts: read one back, or revoke its grant permanently.

Only what is already stored is touched. Readers may come through ImprovementStore.read_existing,
and neither call migrates the schema, opens an ordinary source, checks the native sign-in or
queries a live source.
"""

from __future__ import annotations

from contextlib import closing
import hashlib
import json
import time

from improvement_blobs import MAX_ASSET_BYTES, AssetUnavailable
import improvement_store as IM
from resonance_store import Principal

MAX_BINDING_BYTES = 8 * MAX_ASSET_BYTES

_GONE = 'trial_context_unavailable'
_EVENT = 'trial_context_revoke'
# Trial contexts exist from this schema version on.
_FIRST_SCHEMA = 3


def _brain(principal):
    """The brain id of an owner principal; anything else is refused."""
    if isinstance(principal, Principal):
        return IM._brain(principal)
    raise PermissionError('owner_required')


def _fetch_one(connection, sql, args):
    found = connection.execute(sql, args).fetchone()
    if found is None:
        raise PermissionError(_GONE)
    return found


def _read_binding(blobs, row) -> bytes:
    """Join the binding chunks of a context row and check them against its binding hash."""
    pieces = json.loads(row['blob_hashes_json'])
    if not isinstance(pieces, list) or not pieces or len(pieces) * MAX_ASSET_BYTES > MAX_BINDING_BYTES:
        raise AssetUnavailable('invalid_trial_context_chunks')
    whole = b''.join(blobs.read(row['brain_id'], piece) for piece in pieces)
    if len(whole) > MAX_BINDING_BYTES or hashlib.sha256(whole).hexdigest() != row['binding_hash']:
        raise AssetUnavailable('trial_context_hash_mismatch')
    return whole


def _references_hold(binding, row) -> bool:
    """Each hash column of the row equals the hash of the binding part it stands for."""
    expected = {
        'context_hash': binding['capture']['baseline_context'],
        'engine_config_hash': binding['engine_config'],
        'grant_hash': binding['grant'],
        'scope_hash': binding['scope'],
    }
    return all(IM._hash(part) == row[column] for column, part in expected.items())


class HostContextRecords:
    """Decode, show and revoke the trial contexts held by one ImprovementStore."""

    def __init__(self, assets):
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_trial_records_required')
        self.assets = assets
        self.store = assets.store
        self.blobs = assets.blobs

    @staticmethod
    def _row(conn, brain, experiment):
        return _fetch_one(
            conn,
            'SELECT * FROM improvement_trial_contexts WHERE brain_id=? AND experiment_id=?',
            (brain, experiment),
        )

    @staticmethod
    def _grant(conn, context):
        return _fetch_one(
            conn,
            'SELECT * FROM improvement_trial_context_grants WHERE context_id=? AND brain_id=?',
            (context['id'], context['brain_id']),
        )

    def _decode(self, context):
        """The verified binding of a context row. Only `self.blobs` is used here."""
        try:
            decoded = json.loads(_read_binding(self.blobs, context))
            intact = _references_hold(decoded, context)
        except (ValueError, TypeError, KeyError, UnicodeError) as exc:
            raise AssetUnavailable(_GONE) from exc
        if not intact:
            raise AssetUnavailable('trial_context_reference_mismatch')
        return decoded

    def _public(self, conn, context):
        grant_row = self._grant(conn, context)
        decoded = self._decode(context)
        # Key order is part of the stored event result, so it stays fixed.
        return {
            'context_id': context['id'],
            'experiment_id': context['experiment_id'],
            'baseline_context_hash': context['context_hash'],
            'scope_hash': context['scope_hash'],
            'grant_hash': context['grant_hash'],
            'engine_config_hash': context['engine_config_hash'],
            'engine_config': decoded['engine_config'],
            'target_generations': json.loads(context['target_generations_json']),
            'policy_version': context['policy_version'],
            'grant_status': grant_row['status'],
            'generation': grant_row['generation'],
        }

    def _checked_brain(self, principal):
        owner_brain = _brain(principal)
        if IM._schema_version(self.store) < _FIRST_SCHEMA:
            raise PermissionError(_GONE)
        return owner_brain

    def get(self, principal, experiment_id):
        brain = self._checked_brain(principal)
        with closing(self.store._conn()) as conn:
            return self._public(conn, self._row(conn, brain, experiment_id))

    def revoke(self, principal, experiment_id, *, expected_generation, event_key):
        brain = self._checked_brain(principal)
        asked = {'experiment_id': experiment_id, 'expected_generation': expected_generation}
        with self.store._Tx(self.store) as tx:
            replayed = self.assets._replay(tx, brain, event_key, _EVENT, asked)
            if replayed is not None:
                return replayed
            context = self._row(tx, brain, experiment_id)
            grant = self._grant(tx, context)
            matches = type(expected_generation) is int and grant['generation'] == expected_generation
            if not matches or grant['status'] != 'active':
                raise IM.ConflictError('trial_context_grant_stale')
            tx.execute(
                "UPDATE improvement_trial_context_grants SET status='revoked',"
                'generation=generation+1,revoked_at=? WHERE context_id=?',
                (time.time(), context['id']),
            )
            outcome = self._public(tx, context)
            self.assets._event(tx, principal, event_key, _EVENT, asked, outcome)
            return outcome
