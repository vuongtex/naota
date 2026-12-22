"""The host TrialRunner, driven by a fake async adapter on top of real trial storage.

Neither a native binary nor a model is ever called. The fake adapter streams the packet protocol
a real worker would send, and every step lands in ``self.log`` so tests can check the order.

Other test files use ``TrialRunnerTests`` as a fixture, and some copy its methods one at a time
onto their own class. Its helper methods and attribute names are therefore a shared contract,
and anything those copied methods need lives at module level rather than as a new method.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio, contextlib, copy, importlib, importlib.util, threading, time, unittest
from unittest.mock import patch

# Dữ liệu mẫu mượn từ các file test khác, nạp TRƯỚC mã server vì nó trỏ thư mục trạng thái sang chỗ tạm
import test_improvement_trials as fixtures

# Mã server được kiểm
import improvement_store as IM
import turn_context

RUNNER_MODULE = 'improvement_trial_runner'
runner_module = (
    importlib.import_module(RUNNER_MODULE) if importlib.util.find_spec(RUNNER_MODULE) else None
)

CAPABILITY = 'd' * 64
ARTIFACT_TEXT = '{"value":"synthetic"}\r\n'
RECEIPT = {'label': 'synthetic'}
GUARDED_REQUEST_KEYS = ('baseline_context_hash', 'target_generations')
GUARDED_PIN_KEYS = ('scope_hash', 'grant_hash', 'engine_config_hash')
PACKET_IDENTITY_KEYS = ('trial_id', 'attempt', 'input_hash')
SYNTHETIC_USAGE = {
    'label': 'synthetic',
    'coverage': {'status': 'partial'},
    'requests': None,
}
# The sequence number of the first engine event; a hanging run stalls right after it.
FIRST_ENGINE_SEQUENCE = 3


def engine_events(model):
    """The four engine events a successful synthetic run emits, in that order."""
    return [
        {
            'type': 'observation',
            'model': model,
            'message_id': 'synthetic-request',
            'session_id': 'synthetic-session',
            'usage': {'input_tokens': 3, 'output_tokens': 2},
        },
        {
            'type': 'artifact',
            'content': ARTIFACT_TEXT,
            'hash': fixtures.fixtures.digest(ARTIFACT_TEXT),
        },
        {'type': 'installation_receipt', 'receipt': RECEIPT, 'hash': IM._hash(RECEIPT)},
        {
            'type': 'terminal',
            'subtype': 'success',
            'is_error': False,
            'artifact_status': 'observed',
        },
    ]


def packet_maker(workspace):
    """A builder of worker packets that carry this workspace's identity."""
    stamp = {key: workspace[key] for key in PACKET_IDENTITY_KEYS}
    return lambda sequence, kind, **fields: {
        'version': 1,
        'sequence': sequence,
        'type': kind,
        **stamp,
        **fields,
    }


class Gate:
    """A thread barrier: a wrapped call reports that it arrived, then waits to be let through."""

    def __init__(self, timeout, message):
        self.timeout = timeout
        self.message = message
        self.entered = threading.Event()
        self.release = threading.Event()

    def wrap(self, original, *, call_first=False):
        """Park calls to ``original`` here; ``call_first`` runs the real call before parking.

        With ``call_first`` the call's effect is already committed while the caller waits.
        """

        def parked(*args, **kwargs):
            if call_first:
                value = original(*args, **kwargs)
            self.entered.set()
            if not self.release.wait(self.timeout):
                raise RuntimeError(self.message)
            return value if call_first else original(*args, **kwargs)

        return parked

    async def reached(self):
        return await asyncio.to_thread(self.entered.wait, self.timeout)

    async def open_and_settle(self, task):
        """Let the parked call through and wait for the task to end, whatever the outcome."""
        self.release.set()
        await asyncio.gather(task, return_exceptions=True)


async def cancel_twice(task, pause=0.05):
    """Cancel, give the runner a moment, then cancel once more to show it keeps holding on."""
    for _ in range(2):
        task.cancel()
        await asyncio.sleep(pause)


def fast_heartbeat():
    """A much shorter runner heartbeat, so guard and policy changes are seen during the test."""
    return patch.object(runner_module, 'HEARTBEAT_SECONDS', 0.01)


class FakeAdapter:
    """Plays the worker side of one run and writes what it did into the owning test's log."""

    def __init__(self, owner_test, model, before_engine_start):
        self.owner_test = owner_test
        self.model = model
        self.before_engine_start = before_engine_start

    def verify(self):
        self.owner_test.log.append('verify')
        return {'supported': self.owner_test.supported, 'capability_hash': CAPABILITY}

    async def execute(self, request, workspace):
        case = self.owner_test
        case.log.append('execute')
        packet = packet_maker(workspace)
        try:
            yield packet(1, 'worker_ready', capability_hash=CAPABILITY)
            if case.before_callback:
                case.before_callback()
            await self.before_engine_start()
            case.log.append('ack')
            case.acked.set()
            if case.after_ack:
                await case.after_ack()
            yield packet(2, 'engine_start_requested')
            numbered = enumerate(engine_events(self.model), start=FIRST_ENGINE_SEQUENCE)
            for sequence, event in numbered:
                yield packet(sequence, 'engine_event', event=event)
                if case.hang and sequence == FIRST_ENGINE_SEQUENCE:
                    await asyncio.Event().wait()
            yield packet(7, 'worker_complete', fixture_events=[], tool_denials=[])
        finally:
            await asyncio.sleep(0)
            case.log.append('closed')
            case.closed.set()
            if case.after_cleanup:
                case.after_cleanup()
            if case.cleanup_failure:
                raise RuntimeError('synthetic cleanup failure')


class FakeRecorder:
    """Takes usage events and checks each one was durably stored before it was reported."""

    def __init__(self, owner_test):
        self.owner_test = owner_test
        self.observed = []
        self.finished = []

    def observe(self, event, *, sequence):
        case = self.owner_test
        case.log.append(f'observe:{sequence}')
        if not getattr(case, 'allow_unpersisted_usage', False):
            stored = case.f.trials.read_observation(
                case.f.owner, case.trial['trial_id'], 1, sequence
            )
            case.assertEqual(stored['event'], event)
        self.observed.append((sequence, event))

    def finish(self, status):
        self.owner_test.log.append(f'usage-finish:{status}')
        self.finished.append(status)


class TrialRunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.assertIsNotNone(runner_module, 'Host trial runner is not implemented')
        store = fixtures.TrialStoreTests()
        store.setUp()
        self.f = store
        self.trial = store.reserve()
        # The fake adapter's own record, plus each adapter and recorder that was built.
        self.log, self.adapters, self.recorders = [], [], []
        # Switches a test can flip to steer the fake run.
        self.supported = True
        self.revoked = self.hang = self.cleanup_failure = False
        self.before_callback = self.after_ack = self.after_cleanup = None
        self.acked = asyncio.Event()
        self.closed = asyncio.Event()
        usage_patcher = patch('improvement_usage.trial_usage', return_value=SYNTHETIC_USAGE)
        usage_patcher.start()
        self.usage_patch = usage_patcher
        self.addCleanup(usage_patcher.stop)

    def guard(self, principal, request):
        """The host's live guard: echoes the pinned hashes, or a different grant once revoked."""
        self.assertEqual(principal, self.f.owner)
        snapshot = {key: request[key] for key in GUARDED_REQUEST_KEYS}
        snapshot.update((key, request['pins'][key]) for key in GUARDED_PIN_KEYS)
        if self.revoked:
            snapshot['grant_hash'] = 'f' * 64
            return snapshot
        return copy.deepcopy(snapshot)

    def factory(self, pin, *, workspace_root, before_engine_start):
        adapter = FakeAdapter(self, pin['model'], before_engine_start)
        self.adapters.append(adapter)
        self.assertEqual(pin, self.f.request['engine_config'])
        self.assertEqual(workspace_root, self.f.trials.workspace.root)
        return adapter

    def recorder(self, ledger, call_id, execution, *, brain_id, provider, model):
        entry = ledger.get(call_id)
        self.assertIsNotNone(entry['engine_at'])
        self.assertEqual(entry['status'], 'running')
        self.assertEqual(
            (brain_id, provider, model), (self.f.owner.brain_id, 'anthropic-cli', 'claude-opus-5-5')
        )
        self.assertEqual(execution['trial_id'], self.trial['trial_id'])
        self.assertEqual(execution['attempt'], 1)
        self.assertIsNotNone(
            turn_context.execution_metadata(execution),
            'Recorder identity must use the host canonical schema',
        )
        self.log.append('recorder-created')
        usage = FakeRecorder(self)
        self.recorders.append(usage)
        return usage

    def runner(self, **changes):
        return runner_module.TrialRunner(
            self.f.trials,
            **{
                'context_loader': lambda principal, request: copy.deepcopy(self.f.context),
                'live_guard': self.guard,
                'adapter_factory': self.factory,
                'recorder_factory': self.recorder,
                'checker_registry': {},
                **changes,
            },
        )

    async def run_trial(self, **changes):
        return await self.runner(**changes).run(self.f.owner, self.trial['trial_id'])

    def call(self):
        return self.f.ledger.get(self.trial['attempts'][0]['call_id'])

    def call_status(self):
        return self.call()['status']

    def trial_status(self):
        return self.f.trials.get(self.f.owner, self.trial['trial_id'])['status']

    async def start_hanging_run(self):
        """Start a run whose engine never ends and come back once its start is acknowledged."""
        self.hang = True
        running = asyncio.create_task(self.run_trial())
        await asyncio.wait_for(self.acked.wait(), 5)
        return running

    async def run_with_claim_observer(self, observer):
        return await self.runner().run(self.f.owner, self.trial['trial_id'], on_claimed=observer)

    @contextlib.asynccontextmanager
    async def parked_run(self, owner, name, message, *, call_first=False):
        """Run a trial whose ``owner.name`` call parks at a gate; yield the task while it waits.

        After the block the gate opens and the task must end cancelled.
        """
        gate = Gate(5, message)
        parked = gate.wrap(getattr(owner, name), call_first=call_first)
        with patch.object(owner, name, side_effect=parked):
            task = asyncio.create_task(self.run_trial())
            try:
                self.assertTrue(await gate.reached())
                yield task
            finally:
                await gate.open_and_settle(task)
        await self.assert_cancelled(task)

    async def run_until_policy_or_guard_stops(self, after_ack):
        self.hang, self.after_ack = True, after_ack
        with fast_heartbeat():
            return await asyncio.wait_for(self.run_trial(), 5)

    def assert_worker_closed(self):
        self.assertTrue(self.closed.is_set(), 'the fake worker never ran its cleanup')

    def assert_adapter_count(self, expected):
        self.assertEqual(len(self.adapters), expected)

    async def assert_cancelled(self, task):
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def wait_for_trial_status(self, expected, *, tries=100, pause=0.01):
        """Poll the stored trial until it shows ``expected`` or the tries run out."""
        for attempt in range(tries):
            current = self.trial_status()
            if current == expected or attempt == tries - 1:
                return current
            await asyncio.sleep(pause)

    def assert_status(self, outcome, status):
        self.assertEqual(outcome['status'], status)

    def assert_closed_and_interrupted(self):
        self.assert_worker_closed()
        self.assertEqual(self.call_status(), 'interrupted')

    def assert_never_started_and_refunded(self):
        self.assertIsNone(self.call()['engine_at'])
        self.assertEqual(self.call_status(), 'refunded')

    async def test_verify_cancelled_twice_still_holds_the_brain_until_its_thread_ends(self):
        gate = Gate(15, 'synthetic verification barrier expired')
        build_adapter = self.factory

        def slow_verify_factory(*args, **kwargs):
            adapter = build_adapter(*args, **kwargs)
            adapter.verify = gate.wrap(adapter.verify)
            return adapter

        task = asyncio.create_task(self.run_trial(adapter_factory=slow_verify_factory))
        try:
            self.assertTrue(await gate.reached())
            await cancel_twice(task)
            await asyncio.wait([task], timeout=1)
            self.assertFalse(task.done(), 'verification escaped its owned execution')
            rival = self.f.trials.workspace.acquire_brain_execution(self.f.owner.brain_id)
            try:
                self.assertIsNone(rival, 'verification released its brain lifetime early')
            finally:
                if rival is not None:
                    rival.close()
        finally:
            await gate.open_and_settle(task)
        await self.assert_cancelled(task)
        self.assertNotIn('execute', self.log)
        self.assert_never_started_and_refunded()

    async def test_happy_path_order_recorder_before_ack_and_close_before_stage(self):
        genuine_stage = self.f.trials.stage_evaluation

        def stage_once_closed(*args, **kwargs):
            self.assert_worker_closed()
            self.log.append('stage')
            return genuine_stage(*args, **kwargs)

        with patch.object(self.f.trials, 'stage_evaluation', side_effect=stage_once_closed):
            outcome = await self.run_trial()
        self.assert_status(outcome, 'completed')
        self.assertIsInstance(outcome['result'], dict)
        self.assertEqual(outcome['result']['usage']['coverage']['status'], 'partial')
        position = self.log.index
        self.assertLess(position('recorder-created'), position('ack'))
        self.assertLess(position('closed'), position('stage'))
        self.assertEqual(self.recorders[0].finished, ['completed'])
        self.assertEqual(self.call_status(), 'ok')
        count_query = 'SELECT COUNT(*) FROM improvement_trial_observations'
        with self.f.rs._conn() as db:
            self.assertEqual(db.execute(count_query).fetchone()[0], 7)

    async def test_on_claimed_sees_the_lease_before_an_adapter_exists(self):
        seen = []

        def on_claimed(row):
            self.assert_adapter_count(0)
            self.assertIsNotNone(row['lease_token'])
            self.assertIsNone(self.call()['engine_at'])
            seen.append(row)

        self.assert_status(await self.run_with_claim_observer(on_claimed), 'completed')
        self.assertEqual(len(seen), 1)

    async def test_raising_on_claimed_refunds_the_claim_and_builds_no_adapter(self):
        def failing_observer(row):
            raise RuntimeError('synthetic claim observer failed')

        with self.assertRaises(RuntimeError):
            await self.run_with_claim_observer(failing_observer)
        self.assertEqual(self.call_status(), 'refunded')
        self.assert_adapter_count(0)

    async def test_coroutine_on_claimed_is_refused_before_claiming(self):
        async def async_observer(row):
            del row

        with self.assertRaises(ValueError):
            await self.run_with_claim_observer(async_observer)
        stored = self.f.trials.get(self.f.owner, self.trial['trial_id'])
        self.assertEqual(stored['generation'], 1)

    async def test_rerunning_a_finished_trial_replays_the_stored_result(self):
        self.assertEqual(await self.run_trial(), await self.run_trial())
        self.assert_adapter_count(1)
        ledger_rows = self.f.ledger.rows()
        self.assertEqual(len(ledger_rows), 1)

    async def test_native_usage_recorder_takes_host_identity_and_keeps_partial_coverage(self):
        captured = []
        telemetry = 'improvement_telemetry.'
        with (
            patch(telemetry + 'usage_index.improvement_events', return_value=([], [])),
            patch(
                telemetry + 'usage_store.record',
                side_effect=lambda *args, **kwargs: captured.append((args, kwargs)),
            ),
            patch(telemetry + 'usage_store.improvement_telemetry_errors', return_value=0),
        ):
            outcome = await self.run_trial(recorder_factory=runner_module.NativeUsageRecorder)
        self.assert_status(outcome, 'completed')
        self.assertTrue(captured)
        for _, keywords in captured:
            execution = keywords['execution']
            self.assertEqual(
                execution['execution_id'], f'improvement_trial:{self.trial["trial_id"]}'
            )
            self.assertEqual(execution['attempt'], 1)
        final = captured[-1][1]
        self.assertEqual(final['event_kind'], 'execution')
        self.assertFalse(final['usage_complete'])

    async def test_adapter_without_support_refunds_with_no_query_and_no_recorder(self):
        self.supported = False
        self.assert_status(await self.run_trial(), 'not_run')
        self.assertNotIn('execute', self.log)
        self.assertEqual(self.recorders, [])
        self.assertEqual(self.call_status(), 'refunded')

    async def test_missing_host_callback_or_foreign_principal_is_refused(self):
        for required in ('context_loader', 'live_guard'):
            self.assertRaises(ValueError, self.runner, **{required: None})
        with self.assertRaises(PermissionError):
            await self.runner().run(self.f.other, self.trial['trial_id'])
        self.assert_adapter_count(0)

    async def test_coroutine_dependencies_are_refused_at_construction(self):
        async def async_function(*args, **kwargs):
            return None

        class AwaitedCallable:
            async def __call__(self, *args, **kwargs):
                return None

        for name in ('context_loader', 'live_guard', 'adapter_factory', 'recorder_factory'):
            for awaitable in (async_function, AwaitedCallable()):
                self.assertRaises(ValueError, self.runner, **{name: awaitable})
        self.assertEqual(self.trial_status(), 'reserved')

    async def test_cancel_during_engine_start_waits_then_interrupts_the_started_call(self):
        async with self.parked_run(
            self.f.trials, 'start_engine', 'synthetic start barrier expired'
        ) as task:
            await cancel_twice(task)
            self.assertFalse(
                task.done(), 'Runner must settle its owned transition before returning'
            )
        self.assertNotIn('ack', self.log)
        self.assert_worker_closed()
        self.assertEqual(self.trial_status(), 'unknown')
        self.assertEqual(self.call_status(), 'interrupted')

    async def test_cancel_during_evaluation_marks_unknown_before_the_thread_returns(self):
        evaluator = importlib.import_module('improvement_trial_results').EVAL
        # Waiting inside evaluate_trial means finish already holds its leased snapshot and has
        # let go of the database lock.
        async with self.parked_run(
            evaluator, 'evaluate_trial', 'synthetic finish barrier expired'
        ) as task:
            task.cancel()
            self.assertEqual(await self.wait_for_trial_status('unknown'), 'unknown')
            task.cancel()
            await asyncio.sleep(0.05)
            self.assertFalse(
                task.done(), 'Runner cannot return with its evaluation thread in flight'
            )
        self.assertEqual(self.trial_status(), 'unknown')
        self.assertRaises(
            PermissionError, self.f.trials.read_result, self.f.owner, self.trial['trial_id'], 1
        )
        self.assertEqual(self.call_status(), 'interrupted')

    async def test_cancel_right_after_claim_refunds_the_lease_and_builds_no_adapter(self):
        async with self.parked_run(
            self.f.trials, 'claim', 'synthetic claim barrier expired', call_first=True
        ) as task:
            await cancel_twice(task)
            self.assertFalse(task.done())
        self.assert_adapter_count(0)
        self.assertEqual(self.trial_status(), 'not_run')
        self.assert_never_started_and_refunded()

    async def test_guard_change_just_before_ack_never_marks_the_engine_start(self):
        self.before_callback = lambda: setattr(self, 'revoked', True)
        self.assert_status(await self.run_trial(), 'not_run')
        self.assertNotIn('ack', self.log)
        self.assert_worker_closed()
        self.assert_never_started_and_refunded()

    async def test_policy_off_before_claim_refunds_the_reserved_call(self):
        self.f.assets.set_policy(
            self.f.owner, 'off', expected_version=0, event_key='synthetic-before-claim-policy-off'
        )
        outcome = await self.run_trial()
        self.assert_status(outcome, 'not_run')
        self.assertEqual(outcome['attempts'][-1]['failure_reason'], 'authority_changed')
        self.assert_adapter_count(0)
        self.assert_never_started_and_refunded()

    async def test_guard_change_after_start_stops_the_run_and_keeps_its_usage(self):
        async def revoke():
            self.revoked = True

        outcome = await self.run_until_policy_or_guard_stops(revoke)
        self.assert_status(outcome, 'unknown')
        self.assert_worker_closed()
        self.assertIsNotNone(self.call()['engine_at'])
        self.assertEqual(self.call_status(), 'interrupted')
        self.assertEqual(self.recorders[0].finished[-1], 'unknown')

    async def test_cancel_from_outside_ends_cancelled_and_stops_the_stream(self):
        with fast_heartbeat():
            running = await self.start_hanging_run()
            generation = self.f.trials.get(self.f.owner, self.trial['trial_id'])['generation']
            self.f.trials.cancel(
                self.f.owner,
                self.trial['trial_id'],
                expected_generation=generation,
                event_key='synthetic-external-cancel',
            )
            outcome = await asyncio.wait_for(running, 5)
        self.assert_status(outcome, 'cancelled')
        self.assert_closed_and_interrupted()

    async def test_cancelling_the_task_waits_for_the_generator_finally(self):
        running = await self.start_hanging_run()
        running.cancel()
        await self.assert_cancelled(running)
        self.assert_worker_closed()
        self.assertEqual(self.trial_status(), 'unknown')
        self.assertEqual(self.call_status(), 'interrupted')

    async def test_failed_evidence_write_still_reports_usage_and_is_not_rerun(self):
        genuine_append = self.f.trials.append_observation
        self.allow_unpersisted_usage = True

        def append_failing_on_observations(*args, **kwargs):
            if args[2].get('event', {}).get('type') == 'observation':
                raise OSError('synthetic evidence disk failure')
            return genuine_append(*args, **kwargs)

        with patch.object(
            self.f.trials, 'append_observation', side_effect=append_failing_on_observations
        ):
            outcome = await self.run_trial()
        self.assert_status(outcome, 'unknown')
        usage = self.recorders[0]
        self.assertEqual(usage.observed[0][1]['usage']['input_tokens'], 3)
        self.assertEqual(usage.finished[-1], 'unknown')
        await self.run_trial()
        self.assert_adapter_count(1)

    async def test_cleanup_error_after_worker_complete_publishes_no_result(self):
        self.cleanup_failure = True
        outcome = await self.run_trial()
        self.assert_status(outcome, 'unknown')
        self.assertIsNone(outcome['result'])
        self.assert_closed_and_interrupted()

    async def test_guard_is_checked_again_between_cleanup_and_evaluation(self):
        self.after_cleanup = lambda: setattr(self, 'revoked', True)
        trials = self.f.trials
        with patch.object(trials, 'stage_evaluation', wraps=trials.stage_evaluation) as staged:
            outcome = await self.run_trial()
        self.assert_status(outcome, 'unknown')
        staged.assert_not_called()
        self.assertEqual(self.recorders[0].finished[-1], 'unknown')

    async def test_recorder_of_the_wrong_type_blocks_the_ack_after_the_marker(self):
        outcome = await self.run_trial(recorder_factory=lambda *args, **kwargs: object())
        self.assert_status(outcome, 'unknown')
        self.assertNotIn('ack', self.log)
        self.assertIsNotNone(self.call()['engine_at'])
        self.assertEqual(self.call_status(), 'interrupted')
        self.assert_worker_closed()

    async def test_second_run_while_live_reports_running_and_leaves_the_lease_alone(self):
        running = await self.start_hanging_run()
        self.assert_status(await self.run_trial(), 'running')
        self.assert_adapter_count(1)
        running.cancel()
        await self.assert_cancelled(running)

    async def test_policy_off_is_caught_even_when_the_guard_hashes_still_match(self):
        async def turn_policy_off():
            await asyncio.to_thread(
                self.f.assets.set_policy,
                self.f.owner,
                'off',
                expected_version=0,
                event_key='synthetic-runner-policy-off',
            )

        outcome = await self.run_until_policy_or_guard_stops(turn_policy_off)
        self.assert_status(outcome, 'unknown')
        self.assert_closed_and_interrupted()

    async def test_passing_the_deadline_closes_a_started_query_without_refund(self):
        self.hang = True
        self.f.request.update(repeat=2, deadline_at=time.time() + 1.5)
        self.trial = self.f.reserve(key='short-deadline-trial', **self.f.request)
        outcome = await asyncio.wait_for(self.run_trial(), 5)
        self.assert_status(outcome, 'unknown')
        self.assert_closed_and_interrupted()


if __name__ == '__main__':
    unittest.main()
