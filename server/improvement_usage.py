"""Token and money totals for improvement runs.

Usage events are the record that counts. The agent call ledger is only read to find attempts
that ran without reporting usage, so the view can admit it is incomplete.
"""

from __future__ import annotations

import sqlite3

from usage_execution import _aggregate
import usage_index
import usage_store

_LEDGER_FILE = 'resonance.sqlite3'
_TRIAL_SCOPE = 'improvement_trial:'
_OPERATION_SCOPE = 'improvement_operation:'
_COMPLETENESS_FLAGS = ('tokens_complete', 'money_complete', 'requests_complete')
_PROBE_SELECT = (
    'SELECT id,mirror_ref,attempt FROM agent_calls WHERE context_ref=?'
    " AND purpose='improve_probe' AND engine_at IS NOT NULL"
)
_OPERATION_SELECT = (
    'SELECT attempt FROM agent_calls WHERE context_ref=? AND mirror_ref=?'
    " AND purpose IN ('improve_propose','improve_evaluate','improve_compose')"
    ' AND engine_at IS NOT NULL'
)


def _context(experiment_id) -> str:
    return 'improvement:' + experiment_id


def _query_ledger(read):
    """Hand ``read`` a read-only handle on the ledger; give back (references, sources, errors).

    With no ledger file there is nothing to compare. A ledger that cannot be opened or queried
    counts as one error and contributes no references.
    """
    path = usage_store._PATH.parent / _LEDGER_FILE
    if not path.is_file():
        return set(), [], 0
    handle = None
    try:
        handle = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)
        found = read(handle)
    except (OSError, sqlite3.Error):
        return set(), [_LEDGER_FILE], 1
    finally:
        if handle is not None:
            handle.close()
    return found, [_LEDGER_FILE], 0


def _trial_key(mirror, call_id) -> str:
    text = str(mirror)
    if text.startswith(_TRIAL_SCOPE):
        return text[len(_TRIAL_SCOPE) :]
    return f'unscoped-call:{call_id}'


def _probe_references(experiment_id, trial_id=None):
    sql = _PROBE_SELECT
    args = [_context(experiment_id)]
    if trial_id is not None:
        sql += ' AND mirror_ref=?'
        args.append(_TRIAL_SCOPE + trial_id)

    def read(handle):
        found = set()
        for call_id, mirror, attempt in handle.execute(sql, args):
            found.add((_trial_key(mirror, call_id), attempt))
        return found

    return _query_ledger(read)


def _operation_references(experiment_id, operation_id):
    scope = _OPERATION_SCOPE + operation_id

    def read(handle):
        cursor = handle.execute(_OPERATION_SELECT, (_context(experiment_id), scope))
        return {(scope, attempt) for (attempt,) in cursor}

    return _query_ledger(read)


def _totals(load_events, count_errors):
    """Aggregate the events; when loading breaks, report nothing plus one telemetry error."""
    try:
        events, details = load_events()
        return events, _aggregate(events, details, count_errors())
    except Exception:
        return [], _aggregate([], telemetry_errors=1)


def _reported(events, key):
    runs = (event.get('execution', {}) for event in events)
    return {(run.get(key), run.get('attempt')) for run in runs}


def _merge_ledger(view: dict, events, key: str, ledger) -> dict:
    """Add the attempts the ledger saw but no event reported, and mark such a view partial."""
    references, sources, errors = ledger
    missing = len(references - _reported(events, key))
    coverage = view['coverage']
    coverage['execution_sources'] = sources
    coverage['execution_reference_errors'] = errors
    if missing or errors:
        view['attempts'] += missing
        coverage['unobserved_attempts'] += missing
        coverage.update(status='partial', **dict.fromkeys(_COMPLETENESS_FLAGS, False))
        view['requests'] = None
    return view


def trial_usage(experiment_id, trial_id=None):
    """Usage of a whole experiment, or of one trial in it when ``trial_id`` is given."""
    events, view = _totals(
        lambda: usage_index.improvement_events(experiment_id, trial_id),
        lambda: usage_store.improvement_telemetry_errors(experiment_id, trial_id),
    )
    _merge_ledger(view, events, 'trial_id', _probe_references(experiment_id, trial_id))
    view['experiment_id'] = experiment_id
    view['trial_id'] = trial_id
    return view


def operation_usage(experiment_id, operation_id):
    """Usage of one real operation, kept apart from the older solver view."""
    if type(operation_id) is not str or operation_id == '':
        raise ValueError('operation_usage_identity_required')
    events, view = _totals(
        lambda: usage_index.improvement_events(experiment_id, operation_id=operation_id),
        lambda: usage_store.operation_telemetry_errors(experiment_id, operation_id),
    )
    ledger = _operation_references(experiment_id, operation_id)
    _merge_ledger(view, events, 'execution_id', ledger)
    view['experiment_id'] = experiment_id
    view['operation_id'] = operation_id
    return view
