"""Token and cost totals of improvement runs.

What counts is the usage events. The agent call ledger is consulted only to spot attempts that ran
without reporting any usage, so that the view can say when it is incomplete.
"""

from __future__ import annotations

import contextlib
import sqlite3

import usage_index
import usage_store
from usage_execution import _aggregate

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
    """Run ``read`` on a read-only ledger connection and return (references, sources, errors).

    Without a ledger file there is nothing to compare against. A ledger that fails to open or to
    answer is one error and adds no references."""
    ledger_path = usage_store._PATH.parent / _LEDGER_FILE
    references, sources, errors = set(), [], 0
    if ledger_path.is_file():
        sources = [_LEDGER_FILE]
        conn = None
        try:
            conn = sqlite3.connect(f'{ledger_path.resolve().as_uri()}?mode=ro', uri=True)
            references = read(conn)
        except (OSError, sqlite3.Error):
            references, errors = set(), 1
        finally:
            if conn is not None:
                conn.close()
    return references, sources, errors


def _trial_key(mirror, call_id) -> str:
    mirror_text = str(mirror)
    scoped = mirror_text.startswith(_TRIAL_SCOPE)
    return mirror_text[len(_TRIAL_SCOPE) :] if scoped else f'unscoped-call:{call_id}'


def _probe_references(experiment_id, trial_id=None):
    narrowed = trial_id is not None
    query = _PROBE_SELECT + (' AND mirror_ref=?' if narrowed else '')
    params = [_context(experiment_id)] + ([_TRIAL_SCOPE + trial_id] if narrowed else [])

    def read(conn):
        rows = conn.execute(query, params)
        return {(_trial_key(mirror, call_id), attempt) for call_id, mirror, attempt in rows}

    return _query_ledger(read)


def _operation_references(experiment_id, operation_id):
    scope = _OPERATION_SCOPE + operation_id
    params = (_context(experiment_id), scope)
    return _query_ledger(
        lambda conn: {(scope, n) for (n,) in conn.execute(_OPERATION_SELECT, params)}
    )


def _totals(load_events, count_errors):
    """Sum the events up; if loading them fails, report nothing and one telemetry error."""
    with contextlib.suppress(Exception):
        events, details = load_events()
        return events, _aggregate(events, details, count_errors())
    return [], _aggregate([], telemetry_errors=1)


def _reported(events, key):
    seen = set()
    for event in events:
        execution = event.get('execution', {})
        seen.add((execution.get(key), execution.get('attempt')))
    return seen


def _merge_ledger(view: dict, events, key: str, ledger) -> dict:
    """Count attempts the ledger saw that no event reported, and mark the view partial if any."""
    references, sources, errors = ledger
    unreported = len(references - _reported(events, key))
    coverage = view['coverage']
    coverage['execution_sources'] = sources
    coverage['execution_reference_errors'] = errors
    if unreported > 0 or errors:
        view['attempts'] += unreported
        coverage['unobserved_attempts'] += unreported
        coverage['status'] = 'partial'
        coverage.update(dict.fromkeys(_COMPLETENESS_FLAGS, False))
        view['requests'] = None
    return view


def _finish(view: dict, experiment_id, **ids) -> dict:
    view['experiment_id'] = experiment_id
    view.update(ids)
    return view


def trial_usage(experiment_id, trial_id=None):
    """Usage of an entire experiment, or of a single trial of it when ``trial_id`` is set."""
    events, view = _totals(
        lambda: usage_index.improvement_events(experiment_id, trial_id),
        lambda: usage_store.improvement_telemetry_errors(experiment_id, trial_id),
    )
    _merge_ledger(view, events, 'trial_id', _probe_references(experiment_id, trial_id))
    return _finish(view, experiment_id, trial_id=trial_id)


def operation_usage(experiment_id, operation_id):
    """Usage of a single real operation, separate from the older solver view."""
    if type(operation_id) is not str or operation_id == '':
        raise ValueError('operation_usage_identity_required')
    events, view = _totals(
        lambda: usage_index.improvement_events(experiment_id, operation_id=operation_id),
        lambda: usage_store.operation_telemetry_errors(experiment_id, operation_id),
    )
    _merge_ledger(view, events, 'execution_id', _operation_references(experiment_id, operation_id))
    return _finish(view, experiment_id, operation_id=operation_id)
