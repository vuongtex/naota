"""Shared base of the owned role workflows and the gates a real native product must pass.

It exposes no role dispatch API of its own."""

from __future__ import annotations

import asyncio
from contextlib import closing

import improvement_store as store_module
from improvement_operation_execution import OperationExecution
from improvement_operation_results import OperationResults
from improvement_operation_tasks import OperationTasks
from improvement_qualification_records import require_product_store
from improvement_result_domain import NATIVE_GATES, require_product_report
from improvement_trial_records import _brain

# A product report has to carry each of these with the verdict "pass".
_REQUIRED = frozenset(
    (
        'materialization',
        'worker_protocol',
        'installation',
        'tool_inventory',
        'side_effects',
        'completion',
        'actual_model',
        'native_session',
    )
)
# The engine has no way to observe these, so "unknown" is as good as "pass".
_UNOBSERVED = frozenset(('actual_reasoning', 'actual_input_use'))
_TOLERATED = ('pass', 'unknown')

_NO_EVIDENCE = 'proposal_native_evidence_unavailable'
_OWNER_CANCELLED = (
    "SELECT 1 FROM improvement_events WHERE brain_id=? AND operation='operation_owner_cancel' "
    "AND json_extract(result_json,'$.operation_id')=?"
)
_RESULT_ROWS = (
    'SELECT * FROM improvement_operation_results WHERE operation_id=? AND brain_id=? AND attempt=?'
)
_TRACE_ROWS = (
    'SELECT * FROM improvement_operation_observations '
    'WHERE operation_id=? AND brain_id=? AND attempt=? ORDER BY sequence'
)


def _verdicts_hold(report):
    """Whether the report names exactly the expected checks, each with an acceptable verdict."""
    version = report.get('version')
    if type(version) is not int or version not in (1, 2):
        return False
    strict = _REQUIRED | NATIVE_GATES if version == 2 else _REQUIRED
    listed = report.get('checks')
    if type(listed) is not list:
        return False
    if not all(type(item) is dict and type(item.get('id')) is str for item in listed):
        return False
    by_id = {item['id']: item.get('verdict') for item in listed}
    if len(by_id) != len(listed) or by_id.keys() != strict | _UNOBSERVED:
        return False
    return all(by_id[key] == 'pass' for key in strict) and all(
        by_id[key] in _TOLERATED for key in _UNOBSERVED
    )


def _product_checks(report):
    """Reject a report whose check list is off; the concrete result read vouches for history."""
    require_product_report(report)
    if not _verdicts_hold(report):
        raise PermissionError(_NO_EVIDENCE)


def _cancelled_by_owner(conn, brain, op_id):
    return bool(conn.execute(_OWNER_CANCELLED, (brain, op_id)).fetchone())


def _fetch(conn, sql, op_id, row):
    return [dict(found) for found in conn.execute(sql, (op_id, row['brain_id'], row['attempt']))]


def _engine_call_ok(attempt, call, pin):
    finished = attempt['status'] == 'completed' and attempt['engine_at'] is not None
    return (
        finished
        and call['engine_at'] == attempt['engine_at']
        and call['status'] == 'ok'
        and call['engine'] == pin['provider']
        and call['model'] == pin['model']
    )


def _report_bound(report, record, attempt, pin):
    if store_module._hash(report) != record['result_hash']:
        return False
    if attempt['result_json'] != store_module._json(report):
        return False
    if report['materialization_hash'] != attempt['materialization_hash']:
        return False
    return report['engine_config_hash'] == store_module._hash(pin)


def _conflict(code):
    raise store_module.ConflictError(code)


class RoleWorkflow:
    _product_kinds = frozenset()

    def __init__(self, execution, tasks):
        if not (
            type(execution) is OperationExecution
            and type(tasks) is OperationTasks
            and tasks.execution is execution
        ):
            raise TypeError('concrete_role_workflow_dependencies_required')
        self.execution, self.tasks = execution, tasks
        for name in ('plans', 'assets', 'store', 'blobs'):
            setattr(self, name, getattr(execution, name))
        self.products = OperationResults(execution)
        self._operations = {}
        self._closed = False
        self._closing = None
        self._loop = None

    def _bind(self):
        here = asyncio.get_running_loop()
        if self._loop is not None and self._loop is not here:
            raise RuntimeError('role_workflow_loop_changed')
        self._loop = here

    def _open(self):
        if self._closed:
            raise RuntimeError('role_workflow_closed')

    def _guard(self, principal, conn=None):
        # Before and after each read the product store must still be this principal's.
        extra = {} if conn is None else {'connection': conn}
        require_product_store(self.assets, principal, **extra)

    def _engine_pin(self, conn, row):
        host = self.plans.host
        stored = host._row(conn, row['brain_id'], row['experiment_id'])
        return host._decode(stored)['engine_config']

    def _product(self, connection, principal, identifier):
        self._guard(principal, connection)
        runner = self.execution
        row = runner._row(connection, principal, identifier)
        wanted_kind = row['kind'] in self._product_kinds
        if not wanted_kind or row['status'] != 'completed':
            _conflict('proposal_operation_incomplete')
        if _cancelled_by_owner(connection, row['brain_id'], identifier):
            _conflict('proposal_operation_cancelled')
        attempt = runner._attempt(connection, row)
        call = runner.bound_call(connection, row, attempt)
        pin = self._engine_pin(connection, row)
        if not _engine_call_ok(attempt, call, pin):
            _conflict('proposal_call_incomplete')
        found = _fetch(connection, _RESULT_ROWS, identifier, row)
        if len(found) != 1:
            _conflict('proposal_result_unavailable')
        (record,) = found
        n = row['attempt']
        report = self.products.read(principal, identifier, n)
        if not _report_bound(report, record, attempt, pin):
            _conflict('proposal_result_changed')
        _product_checks(report)
        trace = _fetch(connection, _TRACE_ROWS, identifier, row)
        hashes = [step['payload_hash'] for step in trace]
        if any(step['late'] for step in trace) or hashes != report['trace_hashes']:
            _conflict('proposal_native_trace_changed')
        text = self.products.artifact(principal, identifier, n).decode('utf-8')
        self._guard(principal, connection)
        return dict(
            row=dict(row),
            attempt=dict(attempt),
            call=call,
            record=record,
            report=report,
            trace=trace,
            raw=text,
        )

    def _product_fence(self, connection, principal, product):
        self._guard(principal, connection)
        runner = self.execution
        op_id = product['row']['id']
        row = runner._row(connection, principal, op_id)
        attempt = runner._attempt(connection, row)
        same = dict(row) == product['row'] and dict(attempt) == product['attempt']
        if not (same and runner.bound_call(connection, row, attempt) == product['call']):
            _conflict('proposal_operation_changed')
        if _cancelled_by_owner(connection, row['brain_id'], row['id']):
            _conflict('proposal_operation_cancelled')
        if _fetch(connection, _TRACE_ROWS, row['id'], row) != product['trace']:
            _conflict('proposal_native_trace_changed')
        self._guard(principal, connection)

    def _read_product(self, principal, identifier):
        with closing(self.store._conn()) as conn:
            return self._product(conn, principal, identifier)

    async def _settled(self, principal, task):
        outcome = await self.tasks._join(task)
        self._guard(principal)
        return outcome

    def _forget_when_done(self, key):
        def finished(task):
            entry = self._operations.get(key)
            if entry is not None and entry[1] is task:
                del self._operations[key]
            self.tasks._consume(task)

        return finished

    async def _run_owned(self, principal, scope_id, event_key, payload, factory):
        self._guard(principal)
        self._bind()
        self._open()
        key = (_brain(principal), event_key)
        digest = store_module._hash(payload)
        existing = self._operations.get(key)
        if existing is None:
            job = asyncio.create_task(factory())
            self._operations[key] = digest, job, scope_id, principal
            job.add_done_callback(self._forget_when_done(key))
        elif existing[0] != digest:
            _conflict('role_workflow_event_conflict')
        else:
            job = existing[1]
        return await self._settled(principal, job)

    async def close(self):
        self._bind()
        shutdown = self._closing
        if shutdown is None:
            self._closed = True
            shutdown = self._closing = asyncio.create_task(self._close())
        return await self.tasks._join(shutdown)

    async def _close(self):
        held_error = None
        try:
            await self.tasks.close()
        except BaseException as caught:
            held_error = caught
        waiting = [entry[1] for entry in tuple(self._operations.values())]
        await asyncio.gather(*waiting, return_exceptions=True)
        if held_error is not None:
            raise held_error
        return True
