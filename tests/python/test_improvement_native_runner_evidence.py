"""Who owns native evidence in the trial and operation runners, checked on real SQL and usage
files.

Only the observation2 adapter is scripted. Other suites copy parts of
``RunnerEvidenceCases`` onto their own classes (``setUp``, ``guard``, ``recorder``,
``adapter``, ``run_attempt``, ``rows``, ``read``, ``call`` and three of the tests). A copied
method can therefore rely only on that same set of methods and on module-level helpers,
never on another method of this class.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio, copy, unittest
from contextlib import closing
from unittest.mock import patch

import usage_index, usage_store
from improvement_operation_adapter import ClaudeOperationAdapter
from improvement_claude import ClaudeTrialAdapter
from improvement_telemetry import NativeUsageRecorder
import test_improvement_native_observation as observation_fixture
import test_improvement_operation_execution as operation_execution_tests
from improvement_operation_runner import OperationRunner
import improvement_store as store_module
import test_improvement_trials as trial_store_tests
from improvement_trial_runner import TrialRunner

CAPABILITY = 'c' * 64
SUPPORTED = {'supported': True, 'capability_hash': CAPABILITY}
IDENTITY_KEYS = {
    'trial': ('trial_id', 'attempt', 'input_hash'),
    'operation': ('operation_id', 'attempt', 'role', 'purpose', 'input_hash'),
}
VIEW_PIN = {'view_id': 'engineering-view', 'view_hash': '8' * 64, 'binding_hash': '9' * 64}
# The closing batch carries sequences 5 to 8; without authority each one is stored as late.
CLOSING_ALL_LATE = [(sequence, 1) for sequence in range(5, 9)]
DRAINED = {
    'type': 'drained',
    'root_terminal': True,
    'debug_exit': True,
    'job_active': 0,
    'guards_closed': True,
    'reason': 'completed',
}
LIVE_REQUEST_FIELDS = ('baseline_context_hash', 'target_generations')
LIVE_PIN_FIELDS = ('scope_hash', 'grant_hash', 'engine_config_hash')
WAIT = 15


def _redirect_usage_state(case, root):
    """Send every usage file and native log lookup into the fixture folder."""
    events_file = root / 'native-runner-events.jsonl'
    for module, name, value in (
        (usage_store, '_PATH', root / 'native-runner-usage.json'),
        (usage_store, '_EVENTS_PATH', events_file),
        (usage_store, '_TELEMETRY_ERRORS', {}),
        (usage_index, '_EVENTS_PATH', events_file),
        (usage_index, 'DB_PATH', root / 'native-runner-index.db'),
        (usage_index, '_claude_dir', lambda: str(root / 'empty-native')),
        (usage_index, '_codex_dir', lambda: str(root / 'empty-codex')),
    ):
        case.enterContext(patch.object(module, name, value))


def _bump_manifest(case, target, method, extra):
    """Wrap ``target.method`` so each manifest it hands back also carries ``extra``."""
    genuine = getattr(target, method)
    case.enterContext(
        patch.object(target, method, side_effect=lambda *a, **kw: {**genuine(*a, **kw), **extra})
    )


def _borrow(case, fixture_cls):
    fixture = fixture_cls()
    fixture.setUp()
    case.addCleanup(fixture.doCleanups)
    case.fixture = fixture
    return fixture


def _open_subject(case):
    """Create the fixture that matches ``case.kind`` and reserve one subject on it."""
    if case.kind == 'trial':
        fixture = _borrow(case, trial_store_tests.TrialStoreTests)
        case.execution = fixture.trials
        case.row = fixture.reserve()
        # Make the trial look like a version 4 view materialization.
        view_extra = {'version': 4, 'effective_view': dict(VIEW_PIN)}
        _bump_manifest(case, case.execution, '_materialization', view_extra)
        return
    fixture = _borrow(case, operation_execution_tests.OperationExecutionTests)
    case.execution = fixture.execution()
    case.row = fixture.reserve(case.execution)
    _bump_manifest(case, case.execution, 'materialize', {'version': 2})


def _reset_script_state(case):
    """State shared by the scripted adapter, the spying recorder and the tests."""
    case.observed = []
    case.finished = []
    case.sent = []
    case.mode = 'normal'
    case.revoked = False
    case.mutate_interpretation = False
    case.entered = asyncio.Event()
    case.release = asyncio.Event()
    case.closing_joined = asyncio.Event()
    case.closing_release = asyncio.Event()
    case.closing_release.set()
    case.closed = False


def _build_runner(case):
    factories = {'adapter_factory': case.adapter, 'recorder_factory': case.recorder}
    if case.kind != 'trial':
        return OperationRunner(case.execution, **factories)
    return TrialRunner(
        case.execution,
        context_loader=lambda principal, request: copy.deepcopy(case.fixture.context),
        live_guard=case.guard,
        **factories,
    )


def _usage(input_tokens):
    return {
        'type': 'usage',
        'usage': {
            'input_tokens': input_tokens,
            'output_tokens': None,
            'cache_read_input_tokens': 0,
            'cache_creation_input_tokens': 0,
        },
        'session_id': 'runner-session',
    }


def _terminal(transient):
    if not transient:
        return {
            'type': 'terminal',
            'is_error': False,
            'api_error_status': None,
            'subtype': 'success',
        }
    return {
        'type': 'terminal',
        'is_error': True,
        'api_error_status': 503,
        'subtype': 'error_during_execution',
    }


class _PacketMaker:
    """Builds worker packets stamped with the attempt identity read from the receipt."""

    def __init__(self, kind, receipt):
        self.identity = {key: receipt[key] for key in IDENTITY_KEYS[kind]}

    def worker(self, sequence, source_sequence, body):
        return observation_fixture.packet(
            {**self.identity, **body},
            sequence=sequence,
            source='worker',
            source_sequence=source_sequence,
        )

    def engine_event(self, sequence, source_sequence, event):
        return self.worker(sequence, source_sequence, {'type': 'engine_event', 'event': event})

    def closing_usage(self, sequence=5, source_sequence=4):
        return self.engine_event(sequence, source_sequence, _usage(19))


def _closing_batch(case, make):
    """Everything a run that got to its terminal event sends while closing."""
    complete = {'type': 'worker_complete', 'tool_denials': []}
    if case.kind == 'trial':
        complete['fixture_events'] = []
    return [
        make.closing_usage(),
        make.engine_event(6, 5, _terminal(case.mode == 'transient')),
        make.worker(7, 6, complete),
        observation_fixture.packet(dict(DRAINED), sequence=8, source_sequence=2),
    ]


def _observed_order(case):
    return [sequence for sequence, _event in case.observed]


def _packet_sent(case, sequence):
    return next(packet for packet in case.sent if packet['sequence'] == sequence)


def _late_from(case, first):
    """(sequence, late) of every stored observation from ``first`` onwards."""
    stored = case.rows()
    return [(row['sequence'], row['late']) for row in stored if row['sequence'] >= first]


class RunnerEvidenceCases:
    def setUp(self):
        _open_subject(self)
        self.owner = self.fixture.owner
        self.identifier = self.row[f'{self.kind}_id']
        self.assets = self.execution.assets
        _reset_script_state(self)
        _redirect_usage_state(self, self.assets.store.path.parent)
        self.runner = _build_runner(self)

    def guard(self, principal, request):
        """Return the request hashes as the live view; after a revoke, a foreign grant."""
        pins = request['pins']
        live = {name: request[name] for name in LIVE_REQUEST_FIELDS}
        live.update((name, pins[name]) for name in LIVE_PIN_FIELDS)
        if self.revoked:
            live['grant_hash'] = 'f' * 64
        return live

    def recorder(self, *args, **kwargs):
        genuine = NativeUsageRecorder(*args, **kwargs)
        case = self

        class SpyRecorder:
            def observe(self, event, *, sequence):
                genuine.observe(event, sequence=sequence)
                # The genuine recorder saw the event first. Changing it afterwards must not
                # leak into anything the runner keeps.
                if case.mutate_interpretation and event.get('type') == 'usage':
                    event['usage']['input_tokens'] = 999
                case.observed.append((sequence, copy.deepcopy(event)))

            def finish(self, status):
                genuine.finish(status)
                case.finished.append(status)

        return SpyRecorder()

    def adapter(self, pin, *, before_engine_start, **kwargs):
        case = self

        class ScriptedAdapter:
            """Plays one fixed packet script; ``case.mode`` picks the ending."""

            def verify(self):
                return dict(SUPPORTED)

            async def execute(self, request, receipt, *, on_closing_observations=None):
                case.assertTrue(
                    callable(on_closing_observations), 'native closing evidence callback missing'
                )
                make = _PacketMaker(case.kind, receipt)
                has_anchor = case.mode != 'missing_anchor'
                closing_batch = []

                def record(packet):
                    case.sent.append(packet)
                    return packet

                try:
                    if has_anchor:
                        yield record(observation_fixture.offer())
                        ready = {'type': 'worker_ready', 'capability_hash': CAPABILITY}
                        yield record(make.worker(2, 1, ready))
                    await before_engine_start()
                    case.entered.set()
                    if not has_anchor:
                        closing_batch = [make.closing_usage(9, 7)]
                        return
                    yield record(make.worker(3, 2, {'type': 'engine_start_requested'}))
                    yield record(make.engine_event(4, 3, _usage(11)))
                    mode = case.mode
                    if mode == 'cancel':
                        await case.release.wait()
                    if mode == 'timeout':
                        closing_batch = [make.closing_usage()]
                        raise TimeoutError('controlled adapter deadline')
                    if mode in ('revoked', 'policy_off'):
                        case.revoked = mode == 'revoked'
                        case.assets.set_policy(
                            case.owner, 'off', expected_version=0, event_key='native-runner-off'
                        )
                    closing_batch = _closing_batch(case, make)
                finally:
                    # Whichever way the script ended, a single closing batch follows once the
                    # test lets it through.
                    if has_anchor and not closing_batch:
                        closing_batch = [make.closing_usage()]
                    case.closing_joined.set()
                    await case.closing_release.wait()
                    case.sent.extend(copy.deepcopy(closing_batch))
                    case.closed = True
                    await on_closing_observations(tuple(closing_batch))

        return ScriptedAdapter()

    async def run_attempt(self):
        return await self.runner.run(self.owner, self.identifier)

    def rows(self):
        kind = self.kind
        query = f'SELECT * FROM improvement_{kind}_observations WHERE {kind}_id=? ORDER BY sequence'
        with closing(self.execution.store._conn()) as connection:
            return connection.execute(query, (self.identifier,)).fetchall()

    def read(self, sequence):
        if self.kind == 'trial':
            return self.execution.read_observation(self.owner, self.identifier, 1, sequence)
        return self.runner.evidence.read(self.owner, self.identifier, 1, sequence)

    def call(self):
        return self.execution.ledger.get(self.row['attempts'][0]['call_id'])

    async def test_active_raw_envelopes_and_closing_terminal_use_original_global_sequence(self):
        outcome = await self.run_attempt()
        self.assertTrue(self.closed)
        self.assertEqual(_observed_order(self), [4, 5, 6])
        self.assertIn(
            'completed', self.finished, 'closing terminal was not consumed before evaluation'
        )
        observations = self.rows()
        self.assertEqual([row['sequence'] for row in observations], list(range(1, 9)))
        self.assertTrue(all(row['late'] == 0 for row in observations))
        self.assertEqual(self.read(5), _packet_sent(self, 5))
        closing_usage = self.read(5)['body']['event']['usage']
        self.assertEqual(closing_usage['output_tokens'], None)
        result = outcome.get('result')
        self.assertNotEqual(result.get('verdict') if result else None, 'pass')

    async def test_cancel_waits_for_closing_callback_and_keeps_usage_before_lock_release(self):
        self.mode = 'cancel'
        self.closing_release.clear()
        attempt = asyncio.create_task(self.run_attempt())
        try:
            await asyncio.wait_for(self.entered.wait(), WAIT)
            attempt.cancel()
            await asyncio.wait_for(self.closing_joined.wait(), WAIT)
            attempt.cancel()
            await asyncio.sleep(0.05)
            # Even after a second cancel the closing callback holds the run open.
            self.assertFalse(attempt.done())
        finally:
            self.closing_release.set()
            await asyncio.gather(attempt, return_exceptions=True)
        with self.assertRaises(asyncio.CancelledError):
            await attempt
        self.assertIn(5, _observed_order(self))
        self.assertIsNotNone(self.call()['engine_at'])
        self.assertEqual(self.call()['counted'], 1)

    async def test_revoked_closing_batch_is_late_original_writer_history_not_current_success(self):
        self.mode = 'revoked'
        outcome = await self.run_attempt()
        self.assertNotEqual(outcome['status'], 'completed')
        self.assertEqual(_observed_order(self), [4, 5, 6])
        self.assertEqual(_late_from(self, 5), CLOSING_ALL_LATE)
        self.assertEqual(self.read(5), _packet_sent(self, 5))
        self.assertEqual(self.call()['status'], 'interrupted')
        self.assertEqual(self.call()['counted'], 1)

    async def test_sql_policy_off_with_unchanged_live_hashes_still_makes_closing_evidence_late(
        self,
    ):
        self.mode = 'policy_off'
        outcome = await self.run_attempt()
        self.assertFalse(self.revoked, 'fixture must retain unchanged live-guard hashes')
        self.assertNotEqual(outcome['status'], 'completed')
        self.assertEqual(_late_from(self, 5), CLOSING_ALL_LATE)
        self.assertIn(5, _observed_order(self))

    async def test_active_storage_failure_retains_packet_and_all_closing_usage_then_late(self):
        if self.kind == 'trial':
            writer, method_name = self.execution, 'append_observation'
        else:
            writer, method_name = self.runner.evidence, 'append'
        genuine_append = getattr(writer, method_name)
        dropped = []

        def lose_first_live_packet_four(principal, identifier, value, **kwargs):
            is_target = value['sequence'] == 4 and not kwargs.get('late')
            if is_target and not dropped:
                dropped.append(True)
                raise OSError('controlled actual writer unavailable')
            return genuine_append(principal, identifier, value, **kwargs)

        with patch.object(writer, method_name, side_effect=lose_first_live_packet_four):
            outcome = await self.run_attempt()
        self.assertEqual(dropped, [True])
        self.assertNotEqual(outcome['status'], 'completed')
        for sequence in (4, 5):
            self.assertIn(sequence, _observed_order(self))
        # The packet that could not be stored is kept as sent and arrives later as late history.
        self.assertEqual(self.read(4), _packet_sent(self, 4))
        self.assertEqual(_late_from(self, 4), [(4, 1), (5, 1)])

    async def test_absent_anchor_never_invents_history_but_preserves_marked_usage(self):
        self.mode = 'missing_anchor'
        outcome = await self.run_attempt()
        self.assertEqual(self.rows(), [])
        self.assertNotEqual(outcome['status'], 'completed')
        input_counts = [
            (sequence, event['usage']['input_tokens']) for sequence, event in self.observed
        ]
        self.assertEqual(input_counts, [(9, 19)])
        self.assertEqual(self.call()['counted'], 1)
        self.assertEqual(self.call()['status'], 'interrupted')

    async def test_recorder_mutation_cannot_change_initial_pending_late_bytes(self):
        # The storage-failure scenario again, this time with the recorder rewriting its input.
        self.mutate_interpretation = True
        storage_failure = self.test_active_storage_failure_retains_packet_and_all_closing_usage_then_late
        await storage_failure()

    async def test_adapter_timeout_settles_closing_usage_without_refund_or_success(self):
        self.mode = 'timeout'
        outcome = await self.run_attempt()
        self.assertEqual(outcome['attempts'][-1]['failure_reason'], 'timeout')
        self.assertEqual(_observed_order(self), [4, 5])
        self.assertEqual(self.read(5)['body']['event']['usage']['input_tokens'], 19)
        self.assertEqual(self.call()['counted'], 1)
        self.assertEqual(self.call()['status'], 'interrupted')

    async def test_concrete_adapter_uses_same_loop_async_verify_and_real_active_authority(self):
        concrete = ClaudeTrialAdapter if self.kind == 'trial' else ClaudeOperationAdapter
        captured = {}
        test_loop = asyncio.get_running_loop()
        store = self.execution.store
        case = self

        def capture_binding(adapter, assets, principal, *, scope_hash, current, lock=None):
            captured.update(
                assets=assets, principal=principal, scope=scope_hash, current=current, lock=lock
            )

        async def checking_verify_async(adapter):
            case.assertIs(asyncio.get_running_loop(), test_loop)
            captured['same_loop'] = True
            authority = captured['current']
            async with captured['lock']:
                with store._Tx(store) as connection:
                    captured['decision'] = authority(connection, None)
                # Once the policy is switched off, that same callback must say no.
                case.assets.set_policy(
                    case.owner, 'off', expected_version=0, event_key='native-callback-policy-off'
                )
                with store._Tx(store) as connection:
                    try:
                        authority(connection, {'engineering': 'host validated elsewhere'})
                    except (PermissionError, store_module.ConflictError):
                        captured['revoked_refused'] = True
            raise OSError('stop after actual authority callback contract')

        self.runner.adapter_factory = lambda *args, **kwargs: concrete(*args, **kwargs)
        sync_refusal = AssertionError('concrete runner used sync verifier')
        with (
            patch.object(concrete, 'bind_native_authority', capture_binding, create=True),
            patch.object(concrete, 'verify_async', checking_verify_async, create=True),
            patch.object(concrete, 'verify', side_effect=sync_refusal),
        ):
            outcome = await self.run_attempt()
        self.assertTrue(captured.get('same_loop'), 'concrete adapter async verification not used')
        self.assertIs(captured['assets'], self.assets)
        self.assertIs(captured['principal'], self.owner)
        self.assertEqual(captured['decision'], 'allow')
        self.assertTrue(captured.get('revoked_refused'))

        is_trial = self.kind == 'trial'
        subject_table = 'improvement_trials' if is_trial else 'improvement_operations'
        with closing(store._conn()) as connection:
            (request_hash,) = connection.execute(
                'SELECT request_hash FROM ' + subject_table + ' WHERE id=?', (self.identifier,)
            ).fetchone()
        if is_trial:
            engine = self.fixture.request['engine_config']
        else:
            engine = self.execution.host.selected_engine()
        expected_scope = store_module._hash(
            {
                'version': 1,
                'kind': self.kind,
                'brain_id': self.owner.brain_id,
                'subject_id': self.identifier,
                'attempt': 1,
                'request_hash': request_hash,
                'engine_config_hash': store_module._hash(engine),
            }
        )
        self.assertEqual(captured['scope'], expected_scope)
        self.assertEqual(outcome['status'], 'not_run')
        self.assertEqual(self.call()['status'], 'refunded')


class OperationNativeRunnerEvidenceTests(RunnerEvidenceCases, unittest.IsolatedAsyncioTestCase):
    kind = 'operation'

    async def test_closing_transient_terminal_keeps_initial_infrastructure_failure(self):
        self.mode = 'transient'
        outcome = await self.run_attempt()
        self.assertEqual(outcome['status'], 'interrupted')
        self.assertEqual(outcome['attempts'][-1]['failure_reason'], 'native_transient_error')
        self.assertEqual(self.read(6)['body']['event']['api_error_status'], 503)


class TrialNativeRunnerEvidenceTests(RunnerEvidenceCases, unittest.IsolatedAsyncioTestCase):
    kind = 'trial'


if __name__ == '__main__':
    unittest.main()
