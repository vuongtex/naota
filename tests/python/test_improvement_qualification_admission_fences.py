"""Engineering capability seams at the real owner and database boundaries; no proof of native readiness."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import subprocess
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

import test_improvement_trial_admission as admission_fixtures
import test_improvement_operation_execution as operation_fixtures
import test_improvement_trial_runner as trial_runner_fixtures
import test_improvement_operation_runner as operation_runner_fixtures


REFUSALS = (
    {'account_ready': False},
    {'domain': 'qualification'},
    {'account_ready': False, 'domain': 'qualification'},
    {'supported': False, 'account_ready': False, 'domain': 'qualification'},
)
CONTROLS = ({}, {'account_ready': 0, 'domain': 'ordinary'})


@contextmanager
def scratch(case_type):
    """Set up the compose fixture without inheriting its historical test discovery."""
    sample = case_type()
    originals = [(subprocess, label, getattr(subprocess, label)) for label in ('run', 'Popen')]
    for imported_module, labels in (
        (operation_fixtures.US, ('_PATH', '_EVENTS_PATH', '_TELEMETRY_ERRORS')),
        (operation_fixtures.UI, ('_EVENTS_PATH', 'DB_PATH', '_claude_dir', '_codex_dir')),
    ):
        originals.extend(
            (imported_module, label, getattr(imported_module, label)) for label in labels
        )

    def cleanup(current):
        # Keep the registered LIFO order across nested fixtures. They register
        # synchronous callbacks, while the outer test owns every async run.
        while current._cleanups:
            hook, arguments, kwargs = current._cleanups.pop()
            holder = getattr(hook, '__self__', None)
            if (
                isinstance(holder, unittest.TestCase)
                and getattr(hook, '__func__', None) is unittest.TestCase.doCleanups
            ):
                cleanup(holder)
            else:
                hook(*arguments, **kwargs)

    try:
        sample.setUp()
        yield sample
    finally:
        chain, current = [], sample
        while isinstance(current, unittest.TestCase):
            chain.append(current)
            current = getattr(current, 'f', None)
        for current in chain:
            cleanup(current)
            folder = getattr(current, 'directory', None)
            if folder is not None:
                current.assertFalse(Path(folder.name).exists())
        for imported_module, label, pristine in originals:
            sample.assertIs(
                getattr(imported_module, label),
                pristine,
                'Scratch fixture did not restore ' + label,
            )


class AdmissionFenceTests(unittest.TestCase):
    def test_marked_capabilities_reserve_no_qualification_trial_or_call(self):
        for flags in REFUSALS:
            with self.subTest(markers=flags), scratch(admission_fixtures.AdmissionTests) as f:
                regular = copy.deepcopy(f.verified)
                f.verify.return_value = {**regular, **flags}
                with self.assertRaisesRegex(ValueError, 'trial_native_unavailable'):
                    f.admit()
                f.verify.assert_called_once()
                f.assert_no_admission()
                self.assertEqual(
                    f.verify.return_value['capability_hash'], regular['capability_hash']
                )

    def test_ordinary_capabilities_keep_genuine_owner_admission(self):
        for flags in CONTROLS:
            with self.subTest(markers=flags), scratch(admission_fixtures.AdmissionTests) as f:
                f.verify.return_value = {**f.verified, **flags}
                accepted = f.admit()
                db_row = f.admission.trials.get(f.owner, accepted.trial_id)
                self.assertEqual(db_row['status'], 'reserved')
                for relation in ('improvement_qualification', 'improvement_trials', 'agent_calls'):
                    self.assertEqual(f.count(relation), 1, relation)
                self.assertEqual(f.count('improvement_qualification_claims'), 2)
                with closing(f.store._conn()) as conn:
                    invocation = conn.execute('SELECT status,engine_at FROM agent_calls').fetchone()
                self.assertEqual(tuple(invocation), ('reserved', None))


class OperationReservationFenceTests(unittest.TestCase):
    def test_marked_capabilities_leave_genuine_operation_waiting_without_call(self):
        for flags in REFUSALS:
            with (
                self.subTest(markers=flags),
                scratch(operation_fixtures.OperationExecutionTests) as f,
            ):
                svc = f.execution()
                capability = {'supported': True, 'capability_hash': 'c' * 64, **flags}
                with patch(
                    'improvement_operation_adapter.ClaudeOperationAdapter.verify',
                    return_value=capability,
                ) as verify:
                    with self.assertRaisesRegex(ValueError, 'operation_native_unavailable'):
                        svc.reserve(
                            f.owner,
                            f.operation['operation_id'],
                            expected_generation=1,
                            event_key='qualification-fence-reserve',
                        )
                verify.assert_called_once()
                db_row = svc.get(f.owner, f.operation['operation_id'])
                self.assertEqual((db_row['status'], db_row['attempts']), ('pending', []))
                with closing(f.store._conn()) as conn:
                    self.assertEqual(
                        conn.execute('SELECT COUNT(*) FROM agent_calls').fetchone()[0], 0
                    )
                    self.assertEqual(
                        conn.execute(
                            'SELECT COUNT(*) FROM improvement_operation_attempts'
                        ).fetchone()[0],
                        0,
                    )

    def test_ordinary_capabilities_keep_genuine_operation_reservation(self):
        for flags in CONTROLS:
            with (
                self.subTest(markers=flags),
                scratch(operation_fixtures.OperationExecutionTests) as f,
            ):
                svc = f.execution()
                capability = {'supported': True, 'capability_hash': 'c' * 64, **flags}
                with patch(
                    'improvement_operation_adapter.ClaudeOperationAdapter.verify',
                    return_value=capability,
                ):
                    db_row = svc.reserve(
                        f.owner,
                        f.operation['operation_id'],
                        expected_generation=1,
                        event_key='ordinary-fence-control',
                    )
                self.assertEqual((db_row['status'], len(db_row['attempts'])), ('reserved', 1))
                invocation = svc.ledger.get(db_row['attempts'][0]['call_id'])
                self.assertEqual(
                    (invocation['status'], invocation['engine_at']), ('reserved', None)
                )


class TrialRunnerFenceTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, markers, *, refused):
        with scratch(trial_runner_fixtures.TrialRunnerTests) as f:
            # The synthetic adapter that already exists keeps its genuine packet, start and cleanup flow.
            # Only the capability result it reports is the intended engineering seam.
            def factory(*positional, **named):
                bridge = f.factory(*positional, **named)
                verify = bridge.verify
                bridge.verify = lambda: {**verify(), **markers}
                return bridge

            exec_runner = f.runner(adapter_factory=factory)
            with (
                patch.object(
                    exec_runner, 'context_loader', wraps=exec_runner.context_loader
                ) as ctx,
                patch.object(
                    f.f.trials, 'materialize', wraps=f.f.trials.materialize
                ) as materialize,
                patch.object(f.f.trials, 'start_engine', wraps=f.f.trials.start_engine) as begin,
            ):
                outcome = await exec_runner.run(f.f.owner, f.trial['trial_id'])
            invocation = f.call()
            self.assertEqual(len(f.adapters), 1)
            if refused:
                self.assertEqual(outcome['status'], 'not_run')
                self.assertEqual(
                    outcome['attempts'][0]['failure_reason'], 'unsupported_configuration'
                )
                self.assertEqual(
                    (invocation['status'], invocation['engine_at']), ('refunded', None)
                )
                self.assertEqual(f.recorders, [])
                self.assertNotIn('execute', f.log)
                ctx.assert_not_called()
                materialize.assert_not_called()
                begin.assert_not_called()
            else:
                self.assertEqual(outcome['status'], 'completed')
                self.assertEqual(invocation['status'], 'ok')
                self.assertIsNotNone(invocation['engine_at'])
                ctx.assert_called_once()
                materialize.assert_called_once()
                begin.assert_called_once()
                self.assertTrue(f.closed.is_set())
                self.assertLess(f.log.index('recorder-created'), f.log.index('ack'))
            self.assertEqual(len(f.f.ledger.rows()), 1)
            ttl = f.f.trials.workspace.acquire_brain_execution(f.f.owner.brain_id)
            self.assertIsNotNone(ttl, 'Runner retained the brain execution lifetime')
            ttl.close()

    async def test_marked_capabilities_refund_claim_before_context_materialization_or_query(self):
        for flags in REFUSALS:
            with self.subTest(markers=flags):
                await self.exercise(flags, refused=True)

    async def test_ordinary_capabilities_keep_genuine_trial_start_and_settlement(self):
        for flags in CONTROLS:
            with self.subTest(markers=flags):
                await self.exercise(flags, refused=False)


class OperationRunnerFenceTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, markers, *, refused):
        with scratch(operation_runner_fixtures.OperationRunnerTests) as f:
            exec_runner = f.runner()
            pristine_factory = exec_runner.adapter_factory
            adapters = []

            def factory(*positional, **named):
                bridge = pristine_factory(*positional, **named)
                verify = bridge.verify
                bridge.verify = lambda: {**verify(), **markers}
                adapters.append(bridge)
                return bridge

            exec_runner.adapter_factory = factory
            with (
                patch.object(
                    f.execution, 'materialize', wraps=f.execution.materialize
                ) as materialize,
                patch.object(f.execution, 'start_engine', wraps=f.execution.start_engine) as begin,
                patch.object(
                    exec_runner, 'recorder_factory', wraps=exec_runner.recorder_factory
                ) as recorder,
            ):
                outcome = await exec_runner.run(f.owner, f.row['operation_id'])
            invocation = f.execution.ledger.get(outcome['attempts'][0]['call_id'])
            self.assertEqual(len(adapters), 1)
            if refused:
                self.assertEqual(outcome['status'], 'not_run')
                self.assertEqual(
                    outcome['attempts'][0]['failure_reason'], 'unsupported_configuration'
                )
                self.assertEqual(
                    (invocation['status'], invocation['engine_at']), ('refunded', None)
                )
                self.assertEqual(getattr(f, 'native_queries', 0), 0)
                self.assertFalse(f.acked.is_set())
                materialize.assert_not_called()
                begin.assert_not_called()
                recorder.assert_not_called()
            else:
                self.assertEqual(outcome['status'], 'completed')
                self.assertEqual(invocation['status'], 'ok')
                self.assertIsNotNone(invocation['engine_at'])
                self.assertEqual(f.native_queries, 1)
                self.assertTrue(f.closed.is_set())
                self.assertEqual(materialize.call_count, 2)
                begin.assert_called_once()
                recorder.assert_called_once()
            self.assertFalse(f.path().exists())
            ttl = f.execution.workspace.brain_barrier.acquire_brain_execution(f.owner.brain_id)
            self.assertIsNotNone(ttl, 'Runner retained the brain execution lifetime')
            ttl.close()

    async def test_marked_capabilities_refund_claim_before_materialization_or_query(self):
        for flags in REFUSALS:
            with self.subTest(markers=flags):
                await self.exercise(flags, refused=True)

    async def test_ordinary_capabilities_keep_genuine_worker_start_and_settlement(self):
        for flags in CONTROLS:
            with self.subTest(markers=flags):
                await self.exercise(flags, refused=False)


if __name__ == '__main__':
    unittest.main()
