"""Workspace preparation that is slow, withdrawn or cancelled, driven through the real lease
and trial runner.

The adapter is a no-op, so the runs never reach a native worker or a model.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import contextlib
import threading
import time
import unittest
from unittest.mock import patch

import improvement_trial_runner as runner_module
import test_improvement_trial_runner as trial_runner_tests

# Preparation (2.4 s) outlasts the shortened lease (2 s). The claim only holds if the
# heartbeat keeps renewing the lease while the filesystem work runs.
LEASE = 2
SLOW_PREPARE = 2.4
GATE_SECONDS = 5
HEARTBEAT_INTERVAL = 0.05


@contextlib.contextmanager
def short_lease():
    lease_patch = patch.object(runner_module, 'LEASE_SECONDS', LEASE)
    heartbeat_patch = patch.object(runner_module, 'HEARTBEAT_SECONDS', HEARTBEAT_INTERVAL)
    with lease_patch, heartbeat_patch:
        yield


@contextlib.contextmanager
def raised(flag):
    """Keep ``flag`` set for exactly as long as the body runs."""
    flag.set()
    try:
        yield
    finally:
        flag.clear()


class ReleaseGate:
    """Lets the test hold the preparation thread and know when it got there."""

    def __init__(self):
        self.reached = threading.Event()
        self.opened = threading.Event()

    def hold(self):
        self.reached.set()
        if not self.opened.wait(GATE_SECONDS):
            raise TimeoutError('Test preparation gate was never released')


class PreparationHeartbeatTests(unittest.IsolatedAsyncioTestCase):
    # Borrow the whole trial runner fixture: store, guard, adapter and recorder.
    _fixture = trial_runner_tests.TrialRunnerTests
    setUp = _fixture.setUp
    guard = _fixture.guard
    factory = _fixture.factory
    recorder = _fixture.recorder
    runner = _fixture.runner
    run_trial = _fixture.run_trial
    call = _fixture.call

    @property
    def workspace(self):
        return self.f.trials.workspace

    def wrap_prepare(self, before):
        """Patch workspace.prepare to run ``before()`` and then the genuine prepare."""
        genuine = self.workspace.prepare

        def run_before_then_prepare(*args, **kwargs):
            before()
            return genuine(*args, **kwargs)

        return patch.object(self.workspace, 'prepare', side_effect=run_before_then_prepare)

    def assert_refunded_before_engine(self):
        """The engine was never contacted, the call was refunded, no attempt folder stayed."""
        call_row = self.call()
        self.assertIsNone(call_row['engine_at'])
        self.assertEqual(call_row['status'], 'refunded')
        attempt_folder = self.workspace._paths(self.trial['trial_id'], 1)[0]
        self.assertFalse(attempt_folder.exists())

    async def test_validating_heartbeat_renews_during_slow_workspace_preparation(self):
        trials = self.f.trials
        genuine_heartbeat = trials.heartbeat
        genuine_prepare = self.workspace.prepare
        preparing = threading.Event()
        renewals_while_preparing = []

        def slow_prepare(*args, **kwargs):
            with raised(preparing):
                time.sleep(SLOW_PREPARE)
                return genuine_prepare(*args, **kwargs)

        def watched_heartbeat(*args, **kwargs):
            result = genuine_heartbeat(*args, **kwargs)
            if preparing.is_set():
                renewals_while_preparing.append(result)
            return result

        deadline_before = self.trial['request']['deadline_at']
        with (
            short_lease(),
            patch.object(self.workspace, 'prepare', side_effect=slow_prepare),
            patch.object(trials, 'heartbeat', side_effect=watched_heartbeat),
        ):
            outcome = await self.run_trial()
        self.assertEqual(outcome['status'], 'completed', outcome['attempts'])
        self.assertTrue(
            renewals_while_preparing,
            'Filesystem preparation must not monopolize the heartbeat mutex',
        )
        # Renewing the lease must not move the deadline the owner asked for.
        self.assertEqual(outcome['request']['deadline_at'], deadline_before)
        final_call = self.call()
        self.assertEqual(final_call['status'], 'ok')

    async def test_withdrawal_during_slow_preparation_refunds_without_engine_ack(self):
        def withdraw_then_stall():
            self.revoked = True
            time.sleep(SLOW_PREPARE)

        with short_lease(), self.wrap_prepare(withdraw_then_stall):
            outcome = await self.run_trial()
        self.assertEqual(outcome['status'], 'not_run')
        self.assertNotIn('ack', self.log)
        self.assert_refunded_before_engine()

    async def test_repeated_cancellation_holds_ownership_until_preparation_thread_ends(self):
        gate = ReleaseGate()
        with self.wrap_prepare(gate.hold):
            trial_task = asyncio.create_task(self.run_trial())
            try:
                self.assertTrue(await asyncio.to_thread(gate.reached.wait, GATE_SECONDS))
                # Cancel twice in a row; the task may not end early after either one.
                for _ in range(2):
                    trial_task.cancel()
                    await asyncio.sleep(0.02)
                self.assertFalse(trial_task.done())
                # Preparation is still on its thread, so nobody else may own the brain yet.
                rival = self.workspace.acquire_brain_execution(self.f.owner.brain_id)
                if rival is not None:
                    rival.close()
                self.assertIsNone(
                    rival, 'Cancellation cannot release ownership before filesystem work ends'
                )
            finally:
                gate.opened.set()
                results = await asyncio.gather(trial_task, return_exceptions=True)
        self.assertIsInstance(results[0], asyncio.CancelledError)
        self.assert_refunded_before_engine()


if __name__ == '__main__':
    unittest.main()
