"""What the owner may see of archived recipes: their metadata and revocable state, nothing else.

Recipe bodies, source text and native artefacts cannot be reached through this module.
"""

from __future__ import annotations

import time
from contextlib import closing

import improvement_store as istore
from improvement_experiments import _generation, _identifier
from improvement_trial_records import _brain

# Columns of a recipe row that every public description carries unchanged.
_EXPOSED_COLUMNS = (
    'manifest_hash',
    'experiment_id',
    'context_id',
    'target_id',
    'base_revision_id',
    'candidate_id',
    'comparison_report_id',
    'scope_hash',
    'engine_config_hash',
    'owner_rule_hash',
    'target_protected_hash',
    'language',
    'verdict',
    'checked_at',
    'expires_at',
    'created_at',
)
# A successor has to fill the very same slot as the recipe it takes over from.
_SLOT_KEYS = ('target_id', 'scope_hash', 'engine_config_hash', 'language', 'owner_rule_hash')
_FINAL_STATUSES = ('revoked', 'expired', 'superseded', 'erased')
# Schema versions that hold the recipe tables (they arrived in 9).
_RECIPE_SCHEMAS = frozenset(range(9, 18))
_STATE_FIELDS = ('generation', 'reason', 'successor_id')

_RECIPE_SQL = 'SELECT * FROM improvement_recipes WHERE id=? AND brain_id=?'
_PAGE_SQL = 'SELECT * FROM improvement_recipes WHERE brain_id=? AND id>? ORDER BY id LIMIT ?'
_STATE_SQL = 'SELECT * FROM improvement_recipe_states WHERE recipe_id=? AND brain_id=?'
_GRANT_SQL = 'SELECT * FROM improvement_trial_context_grants WHERE context_id=? AND brain_id=?'
_ADVANCE_SQL = (
    'UPDATE improvement_recipe_states SET status=?,generation=generation+1,reason=?,'
    'successor_id=?,changed_at=? WHERE recipe_id=? AND brain_id=? AND generation=?'
)
_UNCHECKED = {'authority_status': 'not_checked', 'business_proof': False}


def _blocked_because(row, status, grant_status):
    """The reason the recipe is unusable at this moment, or None if it is usable."""
    if status == 'unavailable':
        return 'source_revoked'
    if status in _FINAL_STATUSES:
        return status
    if row['expires_at'] <= time.time():
        return 'expired'
    return None if grant_status == 'active' else 'source_revoked'


def _one(db, sql, params):
    return db.execute(sql, params).fetchone()


def _load_recipe(db, owner_brain, recipe_id):
    recipe = _one(db, _RECIPE_SQL, (recipe_id, owner_brain))
    if recipe is None:
        raise PermissionError('recipe_unavailable')
    return recipe


def _summary(db, recipe):
    """The public description of one recipe row."""
    home = recipe['brain_id']
    state = _one(db, _STATE_SQL, (recipe['id'], home))
    grant = _one(db, _GRANT_SQL, (recipe['context_id'], home))
    known = state is not None and grant is not None
    status = state['status'] if known else 'unavailable'
    grant_status = grant['status'] if known else 'unavailable'
    shown = {'recipe_id': recipe['id']}
    for column in _EXPOSED_COLUMNS:
        shown[column] = recipe[column]
    shown['record_status'] = status
    shown.update((name, None if state is None else state[name]) for name in _STATE_FIELDS)
    shown['source_grant_status'] = grant_status
    shown['unavailability_reason'] = _blocked_because(recipe, status, grant_status)
    shown.update(_UNCHECKED)
    return shown


def _vet_successor(db, owner_brain, recipe, recipe_id, successor_id):
    heir = _load_recipe(db, owner_brain, successor_id)
    seen = _summary(db, heir)
    if (
        successor_id == recipe_id
        or seen['record_status'] != 'active'
        or seen['unavailability_reason'] is not None
        or any(recipe[key] != heir[key] for key in _SLOT_KEYS)
    ):
        raise PermissionError('recipe_successor_unavailable')


def _apply_move(db, owner_brain, recipe_id, successor_id, expected_generation):
    """Advance one recipe's state inside the open transaction and return the outcome."""
    recipe = _load_recipe(db, owner_brain, recipe_id)
    state = _one(db, _STATE_SQL, (recipe_id, owner_brain))
    current = (
        state is not None
        and state['generation'] == expected_generation
        and state['status'] == 'active'
    )
    if not current:
        raise istore.ConflictError('recipe_generation_stale')
    swap = successor_id is not None
    if swap:
        _vet_successor(db, owner_brain, recipe, recipe_id, successor_id)
    status, reason = ('superseded', 'superseded') if swap else ('revoked', 'owner_revoked')
    when = max(time.time(), recipe['created_at'])
    db.execute(
        _ADVANCE_SQL,
        (status, reason, successor_id, when, recipe_id, owner_brain, expected_generation),
    )
    outcome = {'recipe_id': recipe_id, 'generation': expected_generation + 1, 'status': status}
    outcome.update(_UNCHECKED)
    if swap:
        outcome['successor_id'] = successor_id
    return outcome


class RecipeRecords:
    def __init__(self, assets):
        if type(assets) is not istore.ImprovementStore:
            raise TypeError('concrete_recipe_assets_required')
        self.assets = assets
        self.store = assets.store

    def _tables_exist(self):
        return istore._schema_version(self.store) in _RECIPE_SCHEMAS

    def get(self, principal, recipe_id):
        owner_brain = _brain(principal)
        _identifier(recipe_id)
        if not self._tables_exist():
            raise PermissionError('recipe_unavailable')
        with closing(self.store._conn()) as db:
            return _summary(db, _load_recipe(db, owner_brain, recipe_id))

    def list(self, principal, *, cursor=None, limit=50):
        owner_brain = _brain(principal)
        if not (type(limit) is int and 1 <= limit <= 100):
            raise ValueError('invalid_recipe_limit')
        if cursor is not None:
            _identifier(cursor)
        if not self._tables_exist():
            return {'items': [], 'next_cursor': None}
        with closing(self.store._conn()) as db:
            # Fetching one row past the page shows whether there is a next one.
            fetched = db.execute(_PAGE_SQL, (owner_brain, cursor or '', limit + 1)).fetchall()
            shown = [_summary(db, recipe) for recipe in fetched[:limit]]
        more = len(fetched) > limit
        return {'items': shown, 'next_cursor': shown[-1]['recipe_id'] if more else None}

    def _move(self, principal, recipe_id, successor_id, expected_generation, event_key):
        from resonance_store import GoalStore as writer_type

        owner_brain = _brain(principal)
        _identifier(recipe_id)
        _generation(expected_generation)
        swap = successor_id is not None
        if swap:
            _identifier(successor_id)
        if type(self.store) is not writer_type or not self._tables_exist():
            raise PermissionError('recipe_writer_unavailable')
        action = 'recipe_supersede' if swap else 'recipe_revoke'
        request = {'recipe_id': recipe_id, 'expected_generation': expected_generation}
        if swap:
            request['successor_id'] = successor_id
        with self.store._Tx(self.store) as db:
            replayed = self.assets._replay(db, owner_brain, event_key, action, request)
            if replayed is None:
                replayed = _apply_move(
                    db, owner_brain, recipe_id, successor_id, expected_generation
                )
                self.assets._event(db, principal, event_key, action, request, replayed)
            return replayed

    def revoke(self, principal, recipe_id, *, expected_generation, event_key):
        return self._move(principal, recipe_id, None, expected_generation, event_key)

    def supersede(self, principal, recipe_id, successor_id, *, expected_generation, event_key):
        return self._move(principal, recipe_id, successor_id, expected_generation, event_key)
