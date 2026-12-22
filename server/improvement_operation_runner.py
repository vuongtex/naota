"""Runs one real role attempt of an improvement operation, from claim to cleanup.

The runner owns the attempt end to end: it claims the lease, drives the worker and the heartbeat,
records evidence and usage, writes the result, and always releases the execution slot and wipes
the plaintext workspace, whatever happens on the way (failure, timeout or cancellation).
"""

import asyncio
import json
import time
from contextlib import aclosing, suppress

import improvement_store as IM
from improvement_experiment_protocol import _digest
# Running the attempt: the engine adapter and the evidence it leaves.
from improvement_operation_adapter import ClaudeOperationAdapter
from improvement_operation_evidence import OperationEvidence
# Who owns the attempt, and where its raw results are written.
from improvement_operation_execution import OperationExecution
from improvement_operation_results import OperationResults
# After it ends: the retry rule and the final states.
from improvement_operation_retry import native_transient
from improvement_operation_schema import TERMINAL
# Cleanup failures are surfaced, and usage is recorded.
from improvement_operation_workspace import OperationWorkspaceCleanupError
from improvement_telemetry import NativeUsageRecorder
from improvement_trial_runner import (
    _drain,
    _held,
    _NativeRunnerEvidence,
    _runner_body,
    _RunFailure,
    _settled_call,
    _synchronous,
)

HEARTBEAT_SECONDS = 20
LEASE_SECONDS = 60


def _failure_reason(error: BaseException, phase: str) -> str:
    """Which abort reason fits the error that cut the attempt short."""
    match error:
        case asyncio.CancelledError():
            return 'cancelled'
        case TimeoutError():
            return 'timeout'
        case _RunFailure():
            return error.reason
    return phase


def _is_engine_event(packet: dict) -> bool:
    return packet['type'] == 'engine_event'


def _usable_verification(verified) -> bool:
    if type(verified) is not dict:
        return False
    runnable = verified.get('supported') is True and verified.get('account_ready') is not False
    return runnable and verified.get('domain') != 'qualification'


def _require_same(condition, code):
    if not condition:
        raise IM.ConflictError(code)


class OperationRunner:
    def __init__(
        self,
        execution,
        *,
        adapter_factory=ClaudeOperationAdapter,
        recorder_factory=NativeUsageRecorder,
    ):
        concrete = type(execution) is OperationExecution
        if not concrete or not all(map(_synchronous, (adapter_factory, recorder_factory))):
            raise TypeError('concrete_operation_runner_dependencies_required')
        self.execution = execution
        self.adapter_factory = adapter_factory
        self.recorder_factory = recorder_factory
        self.evidence = OperationEvidence(execution)
        self.results = OperationResults(execution)

    async def _response(self, principal, identifier):
        """The operation row, with its stored result once terminal (None if it cannot be read)."""
        record = await asyncio.to_thread(self.execution.get, principal, identifier)
        stored = None
        if record['status'] in TERMINAL and record['attempt']:
            with suppress(PermissionError):
                stored = await asyncio.to_thread(
                    self.results.read, principal, identifier, record['attempt']
                )
        return {**record, 'result': stored}

    async def _hand_back(self, principal, identifier, generation, outcome):
        # A cancelled claim gives the operation back before the cancel goes any further.
        ops = self.execution
        if isinstance(outcome, dict):
            await _settled_call(
                ops.abort,
                principal,
                identifier,
                expected_generation=outcome['generation'],
                lease_token=outcome['lease_token'],
                reason='cancelled',
            )
            return
        await _settled_call(
            ops.reject_unclaimed,
            principal,
            identifier,
            expected_generation=generation,
            reason='cancelled',
        )

    async def _claim(self, principal, identifier, initial):
        """The claimed row; None when authority changed hands before the claim went through."""
        ops = self.execution
        generation = initial['generation']
        claiming = asyncio.to_thread(
            ops.claim,
            principal,
            identifier,
            expected_generation=generation,
            lease_seconds=LEASE_SECONDS,
        )
        outcome, interrupted = await _held(asyncio.create_task(claiming))
        if interrupted is not None:
            await self._hand_back(principal, identifier, generation, outcome)
            raise interrupted
        if isinstance(outcome, BaseException):
            if not isinstance(outcome, (PermissionError, IM.ConflictError)):
                raise outcome
            # A lease held by someone else is never this runner's to clean up.
            with suppress(IM.ConflictError):
                await _settled_call(
                    ops.reject_unclaimed,
                    principal,
                    identifier,
                    expected_generation=generation,
                    reason='authority_changed',
                )
            return None
        return outcome

    async def run(self, principal, identifier, *, on_claimed=None):
        if not (on_claimed is None or _synchronous(on_claimed)):
            raise ValueError('synchronous_operation_claim_observer_required')
        first = await asyncio.to_thread(self.execution.get, principal, identifier)
        reserved = first['status'] == 'reserved'
        claimed = await self._claim(principal, identifier, first) if reserved else None
        if claimed is None:
            return await self._response(principal, identifier)
        attempt = _ClaimedAttempt(self, principal, identifier, claimed)
        try:
            return await attempt.run(on_claimed)
        finally:
            await attempt.release_workspace()


class _ClaimedAttempt:
    """What one claimed attempt shares across its worker, its heartbeat and its cleanup."""

    def __init__(self, runner: OperationRunner, principal, identifier, claimed):
        self.runner = runner
        self.execution = runner.execution
        self.principal = principal
        self.identifier = identifier
        self.claimed = claimed
        self.token = claimed['lease_token']
        self.current = claimed  # newest row this attempt knows about
        self.lock = asyncio.Lock()
        self.phase = 'runner_failed'  # abort reason used if something unexpected fails now
        self.recorder = None
        self.evaluation = None
        self.native_evidence = None
        self.pin = None  # engine configuration the operation is pinned to
        self.lifetime = None  # execution slot, after it is acquired
        self.receipt = None  # prepared workspace, after it is prepared

    def _lease(self) -> dict:
        return {'expected_generation': self.current['generation'], 'lease_token': self.token}

    async def _abort(self, reason: str, generation) -> None:
        await _settled_call(
            self.execution.abort,
            self.principal,
            self.identifier,
            expected_generation=generation,
            lease_token=self.token,
            reason=reason,
        )

    # -------------------------------------------------------- the whole attempt

    async def _announce(self, on_claimed):
        try:
            on_claimed(self.claimed)
        except BaseException:
            await self._abort('runner_failed', self.current['generation'])
            raise

    async def run(self, on_claimed):
        if on_claimed is not None:
            await self._announce(on_claimed)
        worker = asyncio.create_task(self._process())
        pulse = asyncio.create_task(self._heartbeat())
        ended_by = await self._supervise(worker, pulse)
        if ended_by is not None:
            closing = asyncio.create_task(self._close(_failure_reason(ended_by, self.phase)))
            _ignored, late_cancel = await _drain(closing)
            ended_by = late_cancel or ended_by
            if isinstance(ended_by, asyncio.CancelledError):
                raise ended_by
        return await self.runner._response(self.principal, self.identifier)

    async def _race(self, worker, pulse):
        budget = max(0.0, self.current['deadline_at'] - time.time())
        async with asyncio.timeout(budget):
            finished, _pending = await asyncio.wait(
                (worker, pulse), return_when=asyncio.FIRST_COMPLETED
            )
            if pulse in finished and not worker.done():
                # The heartbeat noticed the operation turn terminal somewhere else.
                await pulse
                raise _RunFailure('cancelled')
            await worker

    async def _supervise(self, worker, pulse):
        """Wait for the worker within the deadline; returns what ended it early, or None."""
        try:
            await self._race(worker, pulse)
        except BaseException as failure:
            ended_by = failure
        else:
            ended_by = None
        worker.cancel()
        pulse.cancel()
        both = asyncio.gather(worker, pulse, return_exceptions=True)
        _results, late_cancel = await _drain(both)
        return ended_by if late_cancel is None else late_cancel

    async def _close(self, reason: str) -> None:
        try:
            async with self.lock:
                latest = await asyncio.to_thread(
                    self.execution.get, self.principal, self.identifier
                )
                with suppress(IM.ConflictError):
                    await self._abort(reason, latest['generation'])
                if self.native_evidence is not None:
                    await self.native_evidence.flush_late_locked()
                if self.recorder is not None:
                    # The marked SQL call leaves failed or missing usage visible anyway.
                    with suppress(Exception):
                        await _settled_call(self.recorder.finish, 'unknown')
        finally:
            if self.evaluation is not None:
                await asyncio.gather(self.evaluation, return_exceptions=True)

    async def _cleanup_owned(self) -> None:
        if self.lifetime is None:
            return
        space = self.execution.workspace
        try:
            await _settled_call(
                space.cleanup_owned,
                self.identifier,
                self.claimed['attempt'],
                self.receipt,
                self.lifetime,
            )
        except Exception:
            raise OperationWorkspaceCleanupError() from None
        finally:
            await _settled_call(space.release_execution, self.lifetime)

    async def release_workspace(self) -> None:
        """Wipe the workspace and give the slot back, however often the caller is cancelled."""
        outcome, interrupted = await _held(asyncio.create_task(self._cleanup_owned()))
        if isinstance(outcome, BaseException):
            raise outcome
        if interrupted is not None:
            raise interrupted

    # -------------------------------------------------------- shared steps

    async def _authority(self):
        try:
            return await asyncio.to_thread(self.execution.guard, self.principal, self.identifier)
        except Exception as cause:
            raise _RunFailure('authority_changed') from cause

    def _usage_metadata(self, row) -> dict:
        return {
            'experiment_id': row['experiment_id'],
            'operation_id': self.identifier,
            'attempt': row['attempt'],
            'execution_id': f'improvement_operation:{self.identifier}',
            'role': row['role'],
            'purpose': row['purpose'],
            'learning_origin': 'compose',
        }

    async def _open_recorder(self, row):
        labels = self._usage_metadata(row)
        try:
            self.recorder = await _settled_call(
                self.runner.recorder_factory,
                self.execution.ledger,
                row['attempts'][-1]['call_id'],
                labels,
                brain_id=row['brain_id'],
                provider=self.pin['provider'],
                model=self.pin['model'],
            )
            hooks = (getattr(self.recorder, hook, None) for hook in ('observe', 'finish'))
            if not all(map(_synchronous, hooks)):
                raise ValueError('operation_usage_recorder_unavailable')
        except Exception as cause:
            raise _RunFailure('telemetry_failed') from cause

    async def _before_start(self):
        """The adapter calls this just before the engine starts: mark that, open usage telemetry."""
        async with self.lock:
            await self._authority()
            if self.recorder is not None:
                raise _RunFailure('worker_failed')
            self.current = await _settled_call(
                self.execution.start_engine, self.principal, self.identifier, **self._lease()
            )
            await self._open_recorder(self.current)

    async def _observe(self, packet):
        inner = _runner_body(packet)
        if inner['type'] == 'engine_event':
            if self.recorder is None:
                raise _RunFailure('worker_failed')
            await _settled_call(self.recorder.observe, inner['event'], sequence=packet['sequence'])

    async def _beat(self):
        """One heartbeat under the lock: the row when it went terminal, else None after renewing."""
        async with self.lock:
            row = await asyncio.to_thread(self.execution.get, self.principal, self.identifier)
            if row['status'] in TERMINAL:
                return row
            await self._authority()
            await _settled_call(
                self.execution.heartbeat,
                self.principal,
                self.identifier,
                **self._lease(),
                lease_seconds=LEASE_SECONDS,
            )
            return None

    async def _heartbeat(self):
        ended = None
        while ended is None:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            ended = await self._beat()
        return ended

    def _native_current(self, connection, joined):
        """Native authority check inside the adapter's transaction: 'allow', or ConflictError."""
        ops = self.execution
        generation = self.current['generation']
        row, attempt = ops._leased(
            connection, self.principal, self.identifier, generation, self.token, time.time()
        )
        owner_kept = row['attempt'] == self.claimed['attempt'] and row['request_hash'] == IM._hash(
            self.claimed['request']
        )
        _require_same(owner_kept, 'operation_native_owner_changed')
        snapshot = ops._current(connection, self.principal, row)
        ops.host._snapshot_observe(self.principal, snapshot[1])
        if self.receipt is not None:
            saved = attempt['workspace_json']
            _require_same(
                bool(saved) and json.loads(saved) == self.receipt,
                'operation_native_workspace_changed',
            )
            ops.workspace.validate(self.receipt)
        _require_same(
            ops._current(connection, self.principal, row) == snapshot,
            'operation_native_authority_changed',
        )
        ops.host._snapshot_observe(self.principal, snapshot[1])
        ops._leased(
            connection, self.principal, self.identifier, generation, self.token, time.time()
        )
        return 'allow'

    # -------------------------------------------------------- the worker

    def _acquire(self):
        slot = self.execution.workspace.acquire_execution(
            self.current['brain_id'], self.identifier, self.current['attempt']
        )
        self.lifetime = slot
        if slot is None:
            raise _RunFailure('capacity_unavailable')

    def _bind_native(self, adapter):
        scope_material = {
            'version': 1,
            'kind': 'operation',
            'brain_id': self.current['brain_id'],
            'subject_id': self.identifier,
            'attempt': self.claimed['attempt'],
            'request_hash': IM._hash(self.claimed['request']),
            'engine_config_hash': IM._hash(self.pin),
        }
        adapter.bind_native_authority(
            self.execution.assets,
            self.principal,
            scope_hash=IM._hash(scope_material),
            current=self._native_current,
            lock=self.lock,
        )

    async def _verified_adapter(self):
        """The engine adapter plus its verification; refuses a configuration that cannot run here."""
        self.phase = 'unsupported_configuration'
        adapter = self.runner.adapter_factory(
            self.pin, workspace=self.execution.workspace, before_engine_start=self._before_start
        )
        native = type(adapter) is ClaudeOperationAdapter
        if native:
            self._bind_native(adapter)
        checking = adapter.verify_async() if native else _settled_call(adapter.verify)
        report = await checking
        if not _usable_verification(report):
            raise _RunFailure('unsupported_configuration')
        _digest(report.get('capability_hash'))
        self.phase = 'runner_failed'
        return adapter, report

    async def _prepare_workspace(self):
        ops = self.execution
        manifest = await _settled_call(
            ops.materialize, self.principal, self.identifier, **self._lease()
        )
        self.receipt = await _settled_call(
            ops.workspace.prepare, self.identifier, self.current['attempt'], manifest
        )
        async with self.lock:
            self.current = await _settled_call(
                ops.prepared,
                self.principal,
                self.identifier,
                **self._lease(),
                receipt=self.receipt,
            )
        return manifest

    async def _record_locked(self, packet) -> None:
        try:
            await _settled_call(
                self.runner.evidence.append,
                self.principal,
                self.identifier,
                packet,
                **self._lease(),
            )
        finally:
            await self._observe(packet)

    async def _stream(self, adapter, request) -> tuple:
        """Push every packet of the engine run into evidence; returns (terminal event, transient)."""
        last_event, saw_transient = None, False
        native = self.native_evidence
        extra = {} if native is None else {'on_closing_observations': native.closing}
        async with aclosing(adapter.execute(request, self.receipt, **extra)) as stream:
            async for item in stream:
                if native is not None:
                    await native.accept(item)
                    continue
                async with self.lock:
                    await self._record_locked(item)
                    if _is_engine_event(item):
                        event = item['event']
                        saw_transient = native_transient(event) or saw_transient
                        if event.get('type') == 'terminal':
                            last_event = event
        if native is None:
            return last_event, saw_transient
        if native.failed:
            raise _RunFailure('evidence_failed')
        return native.terminal, native.transient

    def _native_evidence_for(self):
        return _NativeRunnerEvidence(
            append=self.runner.evidence.append,
            get=self.execution.get,
            principal=self.principal,
            identifier=self.identifier,
            attempt=self.claimed['attempt'],
            token=self.token,
            lock=self.lock,
            authority=self._authority,
            observe=self._observe,
            transient_check=native_transient,
        )

    async def _process(self):
        await _settled_call(self._acquire)
        prepared = await self._authority()
        self.pin = prepared[1]['engine_config']
        adapter, report = await self._verified_adapter()
        manifest = await self._prepare_workspace()
        row = self.current
        request = {'version': 1}
        request.update(
            (field, row[field]) for field in ('operation_id', 'attempt', 'role', 'purpose')
        )
        request['deadline_at'] = row['deadline_at']
        request['engine_config_hash'] = manifest['engine_config_hash']
        request['capability_hash'] = report['capability_hash']
        self.phase = 'worker_failed'
        if manifest['version'] == 2:
            self.native_evidence = self._native_evidence_for()
        terminal, transient = await self._stream(adapter, request)
        if transient:
            raise _RunFailure('native_transient_error')
        if terminal is None or self.recorder is None:
            raise _RunFailure('worker_failed')
        self.phase = 'telemetry_failed'
        await _settled_call(
            self.recorder.finish, 'completed' if terminal.get('is_error') is False else 'failed'
        )
        self.phase = 'evidence_failed'
        await self._authority()
        finishing = asyncio.to_thread(
            self.runner.results.finish,
            self.principal,
            self.identifier,
            **self._lease(),
            capability_hash=report['capability_hash'],
        )
        self.evaluation = asyncio.create_task(finishing)
        self.current = await asyncio.shield(self.evaluation)
