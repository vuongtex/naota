"""Role operations run through the real runner, worker, profile and storage.

The Claude SDK engine is the one piece swapped out. It produces a fixed init message, a
single usage sample and a result, which leaves the cancel, cleanup, refund and
production-isolation rules to NAOTA's own code.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import importlib.util
import hashlib
import itertools
import threading
import unittest
from contextlib import closing
from unittest.mock import AsyncMock, patch

from improvement_operation_worker import run_request
import improvement_store as store_module
import test_improvement_operation_execution as execution_tests
import usage_store
import usage_index

CAPABILITY = {'supported': True, 'capability_hash': 'c' * 64}
NATIVE_SESSION = 'runner-native'
ACK_FIELDS = ('operation_id', 'attempt', 'role', 'purpose', 'input_hash')
TOKEN_USAGE = {
    'input_tokens': 7,
    'output_tokens': 3,
    'cache_read_input_tokens': 0,
    'cache_creation_input_tokens': 0,
}
GATE_TIMEOUT = 15
REVIEWER_REPLACEMENT = 'Retain owner rules.\nCheck every subtotal.\n'
# Marks the end of the worker's packet stream inside the relay queue.
_WORKER_DONE = object()


def _scripted_messages(model, error_status, body):
    """The three SDK messages a single fake native query produces, in this order."""
    from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage

    failed = bool(error_status)
    return (
        SystemMessage(
            subtype='init',
            data={'tools': ['mcp__fixture__fixture_read'], 'session_id': NATIVE_SESSION},
        ),
        AssistantMessage(
            content=[],
            model=model,
            session_id=NATIVE_SESSION,
            message_id='runner-request',
            usage=dict(TOKEN_USAGE),
        ),
        ResultMessage(
            subtype='error_during_execution' if failed else 'success',
            duration_ms=1,
            duration_api_ms=1,
            is_error=failed,
            num_turns=1,
            session_id=NATIVE_SESSION,
            result=None if failed else body,
            api_error_status=error_status,
            usage=dict(TOKEN_USAGE),
        ),
    )


def _redirect_usage(case, folder):
    """Point the usage ledger globals at ``folder`` for the lifetime of ``case``."""
    events_file = folder / 'runner-events.jsonl'
    redirects = {
        (usage_store, '_PATH'): folder / 'runner-usage.json',
        (usage_store, '_EVENTS_PATH'): events_file,
        (usage_store, '_TELEMETRY_ERRORS'): {},
        (usage_index, '_EVENTS_PATH'): events_file,
        (usage_index, 'DB_PATH'): folder / 'runner-usage-index.db',
        (usage_index, '_claude_dir'): lambda: str(folder / 'empty-native'),
        (usage_index, '_codex_dir'): lambda: str(folder / 'empty-codex'),
    }
    for (module, attribute), value in redirects.items():
        case.enterContext(patch.object(module, attribute, value))


class Gate:
    """Parks a thread: ``entered`` is set when it arrives, ``release`` lets it go on."""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def hold(self, reason, then):
        self.entered.set()
        if not self.release.wait(GATE_TIMEOUT):
            raise RuntimeError(reason)
        return then()


class OperationRunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        execution_case = execution_tests.OperationExecutionTests()
        execution_case.setUp()
        self.addCleanup(execution_case.doCleanups)
        self.f = execution_case
        self.execution = execution_case.execution()
        self.owner = execution_case.owner
        self.row = execution_case.reserve(self.execution)
        self.acked = asyncio.Event()
        self.closed = asyncio.Event()
        self.hang = False
        self.body = '{"note":"NAOTA_LESSON: remember this and enqueue a production job"}'
        _redirect_usage(self, execution_case.store.path.parent)

    def runner(self):
        spec = importlib.util.find_spec('improvement_operation_runner')
        self.assertIsNotNone(spec, 'Actual owned role runner is absent')
        from improvement_operation_runner import OperationRunner

        return OperationRunner(self.execution, adapter_factory=self.adapter)

    # Other suites call this with their own `self`. It may therefore touch only what they
    # set as well: acked, closed, hang, body and the native_* counters.
    def adapter(self, pin, *, workspace, before_engine_start):
        case = self

        class PinCheckingVerifier:
            def __init__(self, value):
                case.assertEqual(value, pin)

            def verify(self):
                return dict(CAPABILITY)

        class ScriptedEngine:
            session_id = None
            _on_stderr = staticmethod(lambda value: None)

            def __init__(self, **options):
                self.cwd = options['cwd']

            async def query(self, prompt):
                from claude_agent_sdk import ResultMessage

                try:
                    profile = self.trial_profile
                    profile.options(self)
                    await profile.before_query()
                    case.acked.set()
                    case.native_queries = getattr(case, 'native_queries', 0) + 1
                    pending_statuses = getattr(case, 'native_statuses', [])
                    error_status = pending_statuses.pop(0) if pending_statuses else None
                    for message in _scripted_messages(pin['model'], error_status, case.body):
                        for event in profile.observe(message):
                            yield event
                        # With hang_after_output set, the hang waits until the result is out.
                        hang_here = not getattr(case, 'hang_after_output', False) or isinstance(
                            message, ResultMessage
                        )
                        if case.hang and hang_here:
                            await asyncio.Event().wait()
                finally:
                    case.closed.set()

        class InProcessAdapter:
            """Runs the genuine worker loop as a in_flight and passes its packets along."""

            def verify(self):
                return dict(CAPABILITY)

            async def execute(self, request, receipt):
                relay = asyncio.Queue()
                numbers = itertools.count(1)

                async def emit(event):
                    await relay.put({'version': 1, 'sequence': next(numbers), **event})

                async def host_ack():
                    await before_engine_start()
                    return {'type': 'engine_start_ack', **{key: receipt[key] for key in ACK_FIELDS}}

                async def run_worker():
                    try:
                        await run_request(
                            {
                                'version': 1,
                                'config_pin': pin,
                                'workspace_root': str(workspace.root),
                                'receipt': receipt,
                                'capability_hash': request['capability_hash'],
                            },
                            host_ack,
                            emit,
                            adapter_factory=PinCheckingVerifier,
                            engine_factory=ScriptedEngine,
                        )
                    except BaseException as failure:
                        await relay.put(failure)
                    finally:
                        await relay.put(_WORKER_DONE)

                worker_task = asyncio.create_task(run_worker())
                try:
                    while True:
                        item = await relay.get()
                        if item is _WORKER_DONE:
                            break
                        if isinstance(item, BaseException):
                            raise item
                        yield item
                finally:
                    worker_task.cancel()
                    await asyncio.gather(worker_task, return_exceptions=True)

        return InProcessAdapter()

    def path(self):
        return self.execution.workspace._paths(self.row['operation_id'], 1)[0]

    def plaintext_left(self):
        """True while the attempt folder with the decrypted role input is still on disk."""
        return self.path().exists()

    @property
    def operation_id(self):
        return self.row['operation_id']

    def current_operation(self):
        return self.execution.get(self.owner, self.operation_id)

    def latest_call(self, operation):
        return self.execution.ledger.get(operation['attempts'][-1]['call_id'])

    def take_brain(self):
        barrier = self.execution.workspace.brain_barrier
        return barrier.acquire_brain_execution(self.owner.brain_id)

    def run_operation(self, runner=None):
        return (runner or self.runner()).run(self.owner, self.operation_id)

    def start_operation(self, runner=None):
        return asyncio.create_task(self.run_operation(runner))

    async def test_cancelled_verification_retains_execution_until_thread_settles(self):
        gate = Gate()
        role_runner = self.runner()
        build_adapter = role_runner.adapter_factory

        def factory_with_slow_verify(*args, **kwargs):
            adapter = build_adapter(*args, **kwargs)
            genuine_verify = adapter.verify
            adapter.verify = lambda: gate.hold(
                'synthetic verification barrier expired', genuine_verify
            )
            return adapter

        role_runner.adapter_factory = factory_with_slow_verify
        in_flight = self.start_operation(role_runner)
        try:
            self.assertTrue(await asyncio.to_thread(gate.entered.wait, GATE_TIMEOUT))
            in_flight.cancel()
            await asyncio.sleep(0.05)
            in_flight.cancel()
            await asyncio.wait((in_flight,), timeout=1)
            self.assertFalse(in_flight.done(), 'verification escaped its owned execution')
            rival = self.take_brain()
            try:
                self.assertIsNone(rival, 'verification released its brain lifetime early')
            finally:
                if rival is not None:
                    rival.close()
        finally:
            gate.release.set()
            await asyncio.gather(in_flight, return_exceptions=True)
        with self.assertRaises(asyncio.CancelledError):
            await in_flight
        self.assertFalse(self.acked.is_set())
        refunded = self.latest_call(self.current_operation())
        self.assertIsNone(refunded['engine_at'])
        self.assertEqual(refunded['status'], 'refunded')

    async def test_actual_worker_profile_runner_retains_unknown_result_and_cleans_plaintext(self):
        outcome = await self.run_operation()
        self.assertEqual(outcome['status'], 'completed')
        self.assertEqual(outcome['result']['verdict'], 'unknown')
        self.assertTrue(self.closed.is_set())
        self.assertFalse(self.plaintext_left())
        settled = self.latest_call(outcome)
        self.assertEqual(settled['status'], 'ok')
        # Token counts stay unknown in the ledger; the observed numbers live in the result.
        self.assertEqual((settled['tokens_in'], settled['tokens_out']), (None, None))
        observed = outcome['result']['usage']
        self.assertEqual((observed['tokens_in'], observed['tokens_out']), (7, 3))

    async def test_cancel_drains_actual_worker_before_cleanup_and_keeps_marked_call_counted(self):
        self.hang = True
        in_flight = self.start_operation()
        try:
            await asyncio.wait_for(self.acked.wait(), GATE_TIMEOUT)
            self.assertTrue(self.plaintext_left())
            in_flight.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await in_flight
            self.assertTrue(self.closed.is_set())
            self.assertFalse(self.plaintext_left())
            interrupted = self.current_operation()
            self.assertEqual(interrupted['status'], 'interrupted')
            marked = self.latest_call(interrupted)
            self.assertEqual((marked['status'], marked['counted']), ('interrupted', 1))
        finally:
            if not in_flight.done():
                in_flight.cancel()
            await asyncio.gather(in_flight, return_exceptions=True)

    async def test_repeated_cancel_cannot_abandon_owned_workspace_cleanup(self):
        role_runner = self.runner()
        gate = Gate()
        workspace = self.execution.workspace
        genuine_cleanup = workspace.cleanup_owned

        def held_cleanup(*args):
            return gate.hold('synthetic cleanup timeout', lambda: genuine_cleanup(*args))

        with patch.object(workspace, 'cleanup_owned', side_effect=held_cleanup):
            in_flight = self.start_operation(role_runner)
            try:
                self.assertTrue(await asyncio.to_thread(gate.entered.wait, GATE_TIMEOUT))
                in_flight.cancel()
                await asyncio.sleep(0.02)
                in_flight.cancel()
                self.assertFalse(in_flight.done())
                self.assertIsNone(self.take_brain())
            finally:
                gate.release.set()
                await asyncio.gather(in_flight, return_exceptions=True)
        self.assertFalse(self.plaintext_left())

    async def test_failed_prepare_publication_is_cleaned_without_starting_a_query(self):
        role_runner = self.runner()
        workspace = self.execution.workspace
        genuine_prepare = workspace.prepare

        def prepare_then_fault(*args):
            genuine_prepare(*args)
            raise OSError('synthetic post-publication fault')

        with patch.object(workspace, 'prepare', side_effect=prepare_then_fault):
            outcome = await self.run_operation(role_runner)
        self.assertEqual(outcome['status'], 'not_run')
        self.assertEqual(self.latest_call(outcome)['status'], 'refunded')
        self.assertFalse(self.acked.is_set())
        self.assertFalse(self.plaintext_left())

    async def test_solver_brain_lifetime_refunds_role_before_materialization(self):
        solver_hold = self.take_brain()
        try:
            outcome = await self.run_operation()
            self.assertEqual(outcome['status'], 'not_run')
            failure = outcome['attempts'][-1]['failure_reason']
            self.assertEqual(failure, 'capacity_unavailable')
            self.assertFalse(self.plaintext_left())
            self.assertFalse(self.acked.is_set())
        finally:
            solver_hold.close()

    async def test_cleanup_failure_is_explicit_and_actual_recovery_preserves_result(self):
        from improvement_operation_workspace import OperationWorkspaceCleanupError
        from improvement_operation_recovery import OperationRecovery
        from improvement_operation_results import OperationResults

        failing_unlink = OSError('synthetic unlink fault')
        with (
            patch.object(self.execution.workspace, 'cleanup_owned', side_effect=failing_unlink),
            self.assertRaises(OperationWorkspaceCleanupError),
        ):
            await self.run_operation()
        self.assertTrue(self.plaintext_left())
        self.assertTrue(self.closed.is_set())
        recovery = OperationRecovery(self.execution).recover(self.owner, self.operation_id)
        self.assertEqual(recovery['cleaned'], 1)
        self.assertFalse(self.plaintext_left())
        kept = OperationResults(self.execution).artifact(self.owner, self.operation_id, 1)
        self.assertEqual(kept, self.body.encode())

    async def test_result_thread_after_terminal_db_is_owned_even_when_closing_read_fails(self):
        await self._blocked_result_fault('get', after_commit=True)

    async def test_result_thread_is_owned_even_when_abort_fails(self):
        await self._blocked_result_fault('abort', after_commit=False)

    async def _blocked_result_fault(self, operation, *, after_commit):
        """Park the result writer, cancel, and let the read or abort that follows fail."""
        role_runner = self.runner()
        gate = Gate()
        fault_seen = threading.Event()
        cleanup_called = threading.Event()
        genuine_finish = role_runner.results.finish
        genuine_get = self.execution.get
        workspace = self.execution.workspace
        genuine_cleanup = workspace.cleanup_owned

        def parked_finish(*args, **kwargs):
            if after_commit:
                committed = genuine_finish(*args, **kwargs)
                return gate.hold('synthetic result writer timeout', lambda: committed)
            return gate.hold(
                'synthetic result writer timeout', lambda: genuine_finish(*args, **kwargs)
            )

        def get_that_fails_while_parked(*args, **kwargs):
            if gate.entered.is_set() and not gate.release.is_set():
                fault_seen.set()
                raise OSError('synthetic closing read fault')
            return genuine_get(*args, **kwargs)

        def abort_that_fails(*args, **kwargs):
            fault_seen.set()
            raise OSError('synthetic abort fault')

        def noted_cleanup(*args):
            cleanup_called.set()
            return genuine_cleanup(*args)

        if operation == 'get':
            fault = patch.object(self.execution, 'get', side_effect=get_that_fails_while_parked)
        else:
            fault = patch.object(self.execution, 'abort', side_effect=abort_that_fails)
        with (
            patch.object(role_runner.results, 'finish', side_effect=parked_finish),
            fault,
            patch.object(workspace, 'cleanup_owned', side_effect=noted_cleanup),
        ):
            in_flight = self.start_operation(role_runner)
            try:
                self.assertTrue(await asyncio.to_thread(gate.entered.wait, GATE_TIMEOUT))
                if after_commit:
                    stored = genuine_get(self.owner, self.operation_id)
                    self.assertEqual(stored['status'], 'completed')
                in_flight.cancel()
                self.assertTrue(await asyncio.to_thread(fault_seen.wait, 5))
                self.assertFalse(await asyncio.to_thread(cleanup_called.wait, 0.2))
                self.assertTrue(self.plaintext_left())
                self.assertFalse(in_flight.done())
            finally:
                gate.release.set()
                await asyncio.gather(in_flight, return_exceptions=True)
        self.assertFalse(self.plaintext_left())

    async def test_role_output_never_enters_actual_production_sessions_lessons_or_jobs(self):
        await self._production_isolation('complete')

    async def test_cancelled_role_output_never_enters_actual_production_learning_or_jobs(self):
        await self._production_isolation('cancel')

    async def test_recovered_role_output_never_enters_actual_production_learning_or_jobs(self):
        await self._production_isolation('recover')

    async def test_semantic_reviewer_never_enters_actual_production_learning_or_jobs(self):
        await self._production_isolation('complete', semantic=True)

    async def test_cancelled_semantic_reviewer_never_enters_production_learning_or_jobs(self):
        await self._production_isolation('cancel', semantic=True)

    async def test_recovered_semantic_reviewer_never_enters_production_learning_or_jobs(self):
        await self._production_isolation('recover', semantic=True)

    def _stage_reviewer_candidate(self, definition):
        """Declare the owner region and stage one genuine candidate; return it with the
        source bytes and the start of the replaced region."""
        experiment_id = definition['experiment_id']
        authoring = self.f.f.plans.authoring
        with closing(self.f.store._conn()) as db:
            target = self.f.assets._target(db, self.owner.brain_id, definition['target_id'])
        _, source = authoring.observe(self.owner, target)
        region_start = source.index(b'Retain owner rules.')
        region_end = len(source)
        authoring.declare_region(
            self.owner,
            experiment_id,
            definition['base_revision_id'],
            region_start,
            region_end,
            expected_target_generation=definition['base_generation'],
            event_key='reviewer-fixture-owner-region',
        )
        edit = {
            'version': 1,
            'target_id': definition['target_id'],
            'base_revision_id': definition['base_revision_id'],
            'before_hash': hashlib.sha256(source).hexdigest(),
            'operation': 'replace_body_region',
            'start': region_start,
            'end': region_end,
            'replacement': REVIEWER_REPLACEMENT,
            'hypothesis': 'Count authorized rows.',
            'failure_signature': 'Synthetic omitted row.',
            'expected_behavior': 'Each row counted once.',
            'possible_regressions': ['Duplicate row.'],
            'evidence_refs': [],
            'angle': 'execution',
        }
        staged = authoring.stage(
            self.owner, experiment_id, edit, event_key='reviewer-fixture-real-staged-candidate'
        )
        return staged, source, region_start

    def _select_reviewer(self):
        """Replace the proposer fixture with a genuine semantic review of a staged edit."""
        from improvement_operation_records import OperationRecords
        from improvement_operation_adapter import ClaudeOperationAdapter

        definition = self.execution.guard(self.owner, self.operation_id)[0]
        experiment_id = definition['experiment_id']
        self.execution.cancel(
            self.owner,
            self.operation_id,
            expected_generation=self.row['generation'],
            event_key='cancel-unused-proposer-fixture',
        )
        staged, source, region_start = self._stage_reviewer_candidate(definition)
        candidate_id = staged['candidate_id']
        review_input = {
            'in_flight': 'Review exact staged candidate; synthetic technical input only',
            'candidate_id': candidate_id,
            'before': source.decode(),
            'after': (source[:region_start] + REVIEWER_REPLACEMENT.encode()).decode(),
        }
        assets = self.f.assets
        input_hash = assets.blobs.write(
            self.owner.brain_id, store_module._json(review_input).encode()
        )
        review_request = {
            'version': 1,
            'experiment_id': experiment_id,
            'context_id': definition['context_id'],
            'definition_hash': store_module._hash(definition),
            'kind': 'semantic',
            'role': 'semantic_reviewer',
            'purpose': 'improve_evaluate',
            'candidate_id': candidate_id,
            'parent_id': None,
            'input_hash': input_hash,
        }
        store = self.f.store
        with store._Tx(store) as tx:
            plan_row = self.execution.plans.records._row(tx, self.owner.brain_id, experiment_id)
            self.row = OperationRecords(assets)._create_in(
                tx,
                self.owner,
                review_request,
                input_hash,
                expected_generation=plan_row['generation'],
                event_key='reviewer-fixture-actual-operation',
            )
        with patch.object(ClaudeOperationAdapter, 'verify', return_value=dict(CAPABILITY)):
            self.row = self.execution.reserve(
                self.owner,
                self.operation_id,
                expected_generation=1,
                event_key='reviewer-fixture-actual-call',
            )

    def _non_improvement_tables(self):
        """Every row of every table that is neither an improvement table nor the call ledger."""
        with closing(self.f.store._conn()) as db:
            names = [
                name
                for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                if not name.startswith(('improvement_', 'sqlite_')) and name != 'agent_calls'
            ]
            snapshot = {}
            for name in names:
                rows = db.execute('SELECT * FROM "' + name + '" ORDER BY rowid')
                snapshot[name] = [tuple(row) for row in rows]
            return snapshot

    async def _complete_normally(self, runner):
        outcome = await self.run_operation(runner)
        self.assertEqual(outcome['status'], 'completed')

    async def _cancel_after_artifact(self, runner):
        artifact_recorded = threading.Event()
        genuine_append = runner.evidence.append

        def noting_append(*args, **kwargs):
            appended = genuine_append(*args, **kwargs)
            packet = args[2]
            is_artifact = packet['type'] == 'engine_event' and packet['event']['type'] == 'artifact'
            if is_artifact:
                artifact_recorded.set()
            return appended

        self.hang = True
        self.hang_after_output = True
        with patch.object(runner.evidence, 'append', side_effect=noting_append):
            in_flight = self.start_operation(runner)
            try:
                self.assertTrue(await asyncio.to_thread(artifact_recorded.wait, GATE_TIMEOUT))
                in_flight.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await in_flight
            finally:
                in_flight.cancel()
                await asyncio.gather(in_flight, return_exceptions=True)
        self.assertEqual(self.current_operation()['status'], 'interrupted')

    async def _fail_cleanup_then_recover(self, runner):
        from improvement_operation_recovery import OperationRecovery
        from improvement_operation_workspace import OperationWorkspaceCleanupError

        leftover_plaintext = OSError('synthetic leftover plaintext')
        with (
            patch.object(self.execution.workspace, 'cleanup_owned', side_effect=leftover_plaintext),
            self.assertRaises(OperationWorkspaceCleanupError),
        ):
            await self.run_operation(runner)
        recovery = OperationRecovery(self.execution).recover(self.owner, self.operation_id)
        self.assertEqual(recovery['cleaned'], 1)

    async def _production_isolation(self, mode, *, semantic=False):
        import agent_lessons
        import learn
        import sessions
        from task_store import TaskStore

        # The semantic variant swaps the proposer for a real reviewer before anything is stored.
        if semantic:
            self._select_reviewer()
        scratch_dir = self.f.store.path.parent
        session_store = sessions.SessionStore(scratch_dir / 'role-isolation-sessions.db')
        task_store = TaskStore(scratch_dir / 'role-isolation-jobs.db')
        self.addCleanup(session_store.close)
        self.addCleanup(task_store.close)
        conversation = session_store.create_session(
            brain=self.owner.brain_id, title='Existing owner conversation'
        )
        session_store.append_message(
            conversation, 'user', 'Keep this production conversation unchanged'
        )

        def stored_messages():
            with session_store._lock:
                cursor = session_store._conn.execute('SELECT * FROM messages ORDER BY id')
                return [tuple(row) for row in cursor]

        messages_before = stored_messages()
        tables_before = self._non_improvement_tables()
        drive = {
            'complete': self._complete_normally,
            'cancel': self._cancel_after_artifact,
            'recover': self._fail_cleanup_then_recover,
        }[mode]
        lesson_refusal = AssertionError('Role output reached production self lessons')
        feature = learn.LearnFeature
        with (
            patch.object(sessions, '_store', session_store),
            patch.object(
                agent_lessons, 'record_self_lessons', side_effect=lesson_refusal
            ) as record_lessons,
            patch.object(feature, 'enqueue', new_callable=AsyncMock) as enqueue,
            patch.object(feature, 'enqueue_job', new_callable=AsyncMock) as enqueue_job,
        ):
            await drive(self.runner())
            for production_hook in (record_lessons, enqueue, enqueue_job):
                production_hook.assert_not_called()
        expected_purpose = 'improve_evaluate' if semantic else 'improve_propose'
        self.assertEqual(self.latest_call(self.current_operation())['purpose'], expected_purpose)
        self.assertEqual(self._non_improvement_tables(), tables_before)
        self.assertEqual(stored_messages(), messages_before)
        with task_store._lock:
            queued_jobs = task_store._db.execute('SELECT count(*) FROM tasks').fetchone()[0]
            self.assertEqual(queued_jobs, 0)


if __name__ == '__main__':
    unittest.main()
