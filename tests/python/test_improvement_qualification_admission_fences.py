"""Capability markers stop work at the real owner and database boundaries.

If verify describes a capability that is not account-ready, or one that belongs to the
qualification domain, then admission, reservation and both runners must say no before any budget
is used. The hooks this file relies on are engineering seams; passing here proves nothing about
whether native execution is actually ready.
"""

from contextlib import closing, contextmanager
import copy
from pathlib import Path
import subprocess, unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

# test_improvement_qualification_native_preflight reaches scratch() and the four fixture modules
# below through this file, so those names are part of its surface.
import test_improvement_trial_admission as admission_fixtures
import test_improvement_operation_execution as operation_fixtures
import test_improvement_operation_runner as operation_runner_fixtures
import test_improvement_trial_runner as trial_runner_fixtures

# Markers each boundary has to refuse...
REFUSED_MARKERS = (
    {'account_ready': False},
    {'domain': 'qualification'},
    {'account_ready': False, 'domain': 'qualification'},
    {'supported': False, 'account_ready': False, 'domain': 'qualification'},
)
# ...and markers that look similar but must leave the normal path alone.
HARMLESS_MARKERS = ({}, {'account_ready': 0, 'domain': 'ordinary'})
REFUSED_REASON = 'unsupported_configuration'
OPERATION_VERIFY = 'improvement_operation_adapter.ClaudeOperationAdapter.verify'

# Module globals the borrowed fixtures swap out; scratch() insists each one comes back.
FIXTURE_PATCHED = (
    (subprocess, ('run', 'Popen')),
    (operation_fixtures.US, ('_PATH', '_EVENTS_PATH', '_TELEMETRY_ERRORS')),
    (operation_fixtures.UI, ('_EVENTS_PATH', 'DB_PATH', '_claude_dir', '_codex_dir')),
)


def _is_nested_cleanup(callback):
    """True when the callback is another TestCase's bound doCleanups."""
    bound_to = getattr(callback, '__self__', None)
    if not isinstance(bound_to, unittest.TestCase):
        return False
    return getattr(callback, '__func__', None) is unittest.TestCase.doCleanups


def _drain_cleanups(case):
    """Pop and run cleanups newest first, descending into a nested fixture's doCleanups.

    Fixtures only ever register plain synchronous callbacks; async cleanup belongs to the outer
    test and is not handled here.
    """
    while case._cleanups:
        callback, args, kwargs = case._cleanups.pop()
        if _is_nested_cleanup(callback):
            _drain_cleanups(callback.__self__)
            continue
        callback(*args, **kwargs)


def _fixture_chain(fixture):
    """The fixture followed by each fixture found by walking its ``f`` attributes."""
    levels = []
    current = fixture
    while isinstance(current, unittest.TestCase):
        levels.append(current)
        current = getattr(current, 'f', None)
    return levels


@contextmanager
def scratch(case_type):
    """Use another suite's setUp as a fixture without having its tests collected here."""
    borrowed = case_type()
    saved = [
        (module, name, getattr(module, name)) for module, names in FIXTURE_PATCHED for name in names
    ]
    try:
        borrowed.setUp()
        yield borrowed
    finally:
        for level in _fixture_chain(borrowed):
            _drain_cleanups(level)
            temp_dir = getattr(level, 'directory', None)
            if temp_dir is not None:
                level.assertFalse(Path(temp_dir.name).exists())
        for module, name, original in saved:
            borrowed.assertIs(
                getattr(module, name), original, 'Scratch fixture did not restore ' + name
            )


def with_markers(adapter, markers):
    """Keep the adapter's real verify but overlay ``markers`` on what it reports."""
    genuine_verify = adapter.verify
    adapter.verify = lambda: {**genuine_verify(), **markers}
    return adapter


def count_rows(store, table):
    with closing(store._conn()) as db:
        return db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]


def _spy(target, name):
    return patch.object(target, name, wraps=getattr(target, name))


class AdmissionFenceTests(unittest.TestCase):
    def check_refused(self, fixture, markers):
        original_report = copy.deepcopy(fixture.verified)
        fixture.verify.return_value = {**original_report, **markers}
        with self.assertRaisesRegex(ValueError, 'trial_native_unavailable'):
            fixture.admit()
        fixture.verify.assert_called_once()
        fixture.assert_no_admission()
        # The markers ride along, but the capability hash stays the genuine one.
        hash_seen = fixture.verify.return_value['capability_hash']
        self.assertEqual(hash_seen, original_report['capability_hash'])

    def check_admitted(self, fixture, markers):
        fixture.verify.return_value = {**fixture.verified, **markers}
        trial_id = fixture.admit().trial_id
        trial = fixture.admission.trials.get(fixture.owner, trial_id)
        self.assertEqual(trial['status'], 'reserved')
        for table in ('improvement_qualification', 'improvement_trials', 'agent_calls'):
            self.assertEqual(fixture.count(table), 1, table)
        self.assertEqual(fixture.count('improvement_qualification_claims'), 2)
        with closing(fixture.store._conn()) as db:
            agent_call = db.execute('SELECT status,engine_at FROM agent_calls').fetchone()
        self.assertEqual(tuple(agent_call), ('reserved', None))

    def each_marker(self, marker_sets, check):
        for markers in marker_sets:
            with (
                self.subTest(markers=markers),
                scratch(admission_fixtures.AdmissionTests) as fixture,
            ):
                check(fixture, markers)

    def test_marked_capabilities_reserve_no_qualification_trial_or_call(self):
        self.each_marker(REFUSED_MARKERS, self.check_refused)

    def test_ordinary_capabilities_keep_genuine_owner_admission(self):
        self.each_marker(HARMLESS_MARKERS, self.check_admitted)


class OperationReservationFenceTests(unittest.TestCase):
    def reported_capability(self, markers):
        return patch(
            OPERATION_VERIFY,
            return_value={'supported': True, 'capability_hash': 'c' * 64, **markers},
        )

    def reserve(self, fixture, execution, event_key):
        return execution.reserve(
            fixture.owner,
            fixture.operation['operation_id'],
            expected_generation=1,
            event_key=event_key,
        )

    def check_refused(self, fixture, markers):
        execution = fixture.execution()
        with self.reported_capability(markers) as verify_mock:
            with self.assertRaisesRegex(ValueError, 'operation_native_unavailable'):
                self.reserve(fixture, execution, 'qualification-fence-reserve')
        verify_mock.assert_called_once()
        still_pending = execution.get(fixture.owner, fixture.operation['operation_id'])
        self.assertEqual((still_pending['status'], still_pending['attempts']), ('pending', []))
        for table in ('agent_calls', 'improvement_operation_attempts'):
            self.assertEqual(count_rows(fixture.store, table), 0)

    def check_reserved(self, fixture, markers):
        execution = fixture.execution()
        with self.reported_capability(markers):
            reservation = self.reserve(fixture, execution, 'ordinary-fence-control')
        attempts = reservation['attempts']
        self.assertEqual((reservation['status'], len(attempts)), ('reserved', 1))
        agent_call = execution.ledger.get(attempts[0]['call_id'])
        self.assertEqual((agent_call['status'], agent_call['engine_at']), ('reserved', None))

    def each_marker(self, marker_sets, check):
        for markers in marker_sets:
            with (
                self.subTest(markers=markers),
                scratch(operation_fixtures.OperationExecutionTests) as fixture,
            ):
                check(fixture, markers)

    def test_marked_capabilities_leave_genuine_operation_waiting_without_call(self):
        self.each_marker(REFUSED_MARKERS, self.check_refused)

    def test_ordinary_capabilities_keep_genuine_operation_reservation(self):
        self.each_marker(HARMLESS_MARKERS, self.check_reserved)


class BrainReleaseMixin:
    """Shared checks for the two runner suites, plus their subTest loop."""

    def assert_brain_released(self, barrier, brain_id):
        reacquired = barrier.acquire_brain_execution(brain_id)
        self.assertIsNotNone(reacquired, 'Runner retained the brain execution lifetime')
        reacquired.close()

    def assert_refunded_unsupported(self, result, call):
        self.assertEqual(result['status'], 'not_run')
        self.assertEqual(result['attempts'][0]['failure_reason'], REFUSED_REASON)
        self.assertEqual((call['status'], call['engine_at']), ('refunded', None))

    def assert_settled_ok(self, result, call):
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(call['status'], 'ok')
        self.assertIsNotNone(call['engine_at'])

    async def each_marker(self, marker_sets, *, refused):
        for markers in marker_sets:
            with self.subTest(markers=markers):
                await self.run_with_markers(markers, refused=refused)


class TrialRunnerFenceTests(BrainReleaseMixin, unittest.IsolatedAsyncioTestCase):
    async def run_with_markers(self, markers, *, refused):
        with scratch(trial_runner_fixtures.TrialRunnerTests) as fixture:
            # Only the reported capability changes; the synthetic adapter still goes through
            # its real packet, start and cleanup steps.
            def factory_with_markers(*args, **kwargs):
                return with_markers(fixture.factory(*args, **kwargs), markers)

            runner = fixture.runner(adapter_factory=factory_with_markers)
            trials = fixture.f.trials
            with (
                _spy(runner, 'context_loader') as context_spy,
                _spy(trials, 'materialize') as materialize_spy,
                _spy(trials, 'start_engine') as start_spy,
            ):
                outcome = await runner.run(fixture.f.owner, fixture.trial['trial_id'])
            agent_call = fixture.call()
            self.assertEqual(len(fixture.adapters), 1)
            spies = (context_spy, materialize_spy, start_spy)
            check = self._trial_refused if refused else self._trial_settled
            check(fixture, outcome, agent_call, spies)
            self.assertEqual(len(fixture.f.ledger.rows()), 1)
            self.assert_brain_released(trials.workspace, fixture.f.owner.brain_id)

    def _trial_refused(self, fixture, outcome, agent_call, spies):
        self.assert_refunded_unsupported(outcome, agent_call)
        self.assertEqual(fixture.recorders, [])
        self.assertNotIn('execute', fixture.log)
        for spy in spies:
            spy.assert_not_called()

    def _trial_settled(self, fixture, outcome, agent_call, spies):
        self.assert_settled_ok(outcome, agent_call)
        for spy in spies:
            spy.assert_called_once()
        self.assertTrue(fixture.closed.is_set())
        events = fixture.log
        self.assertLess(events.index('recorder-created'), events.index('ack'))

    async def test_marked_capabilities_refund_claim_before_context_materialization_or_query(self):
        await self.each_marker(REFUSED_MARKERS, refused=True)

    async def test_ordinary_capabilities_keep_genuine_trial_start_and_settlement(self):
        await self.each_marker(HARMLESS_MARKERS, refused=False)


class OperationRunnerFenceTests(BrainReleaseMixin, unittest.IsolatedAsyncioTestCase):
    async def run_with_markers(self, markers, *, refused):
        with scratch(operation_runner_fixtures.OperationRunnerTests) as fixture:
            runner = fixture.runner()
            build_adapter = runner.adapter_factory
            built = []

            def factory_with_markers(*args, **kwargs):
                built.append(with_markers(build_adapter(*args, **kwargs), markers))
                return built[-1]

            runner.adapter_factory = factory_with_markers
            execution = fixture.execution
            with (
                _spy(execution, 'materialize') as materialize_spy,
                _spy(execution, 'start_engine') as start_spy,
                _spy(runner, 'recorder_factory') as recorder_spy,
            ):
                outcome = await runner.run(fixture.owner, fixture.row['operation_id'])
            agent_call = execution.ledger.get(outcome['attempts'][0]['call_id'])
            self.assertEqual(len(built), 1)
            spies = (materialize_spy, start_spy, recorder_spy)
            check = self._operation_refused if refused else self._operation_settled
            check(fixture, outcome, agent_call, spies)
            self.assertFalse(fixture.path().exists())
            self.assert_brain_released(execution.workspace.brain_barrier, fixture.owner.brain_id)

    def _operation_refused(self, fixture, outcome, agent_call, spies):
        self.assert_refunded_unsupported(outcome, agent_call)
        self.assertEqual(getattr(fixture, 'native_queries', 0), 0)
        self.assertFalse(fixture.acked.is_set())
        for spy in spies:
            spy.assert_not_called()

    def _operation_settled(self, fixture, outcome, agent_call, spies):
        materialize_spy, start_spy, recorder_spy = spies
        self.assert_settled_ok(outcome, agent_call)
        self.assertEqual(fixture.native_queries, 1)
        self.assertTrue(fixture.closed.is_set())
        # One materialize for the claim, a second when the worker starts.
        self.assertEqual(materialize_spy.call_count, 2)
        start_spy.assert_called_once()
        recorder_spy.assert_called_once()

    async def test_marked_capabilities_refund_claim_before_materialization_or_query(self):
        await self.each_marker(REFUSED_MARKERS, refused=True)

    async def test_ordinary_capabilities_keep_genuine_worker_start_and_settlement(self):
        await self.each_marker(HARMLESS_MARKERS, refused=False)


if __name__ == '__main__':
    unittest.main()
