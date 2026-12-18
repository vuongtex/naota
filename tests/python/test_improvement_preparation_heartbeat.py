"""Lease and runner scheduling around an inert adapter; no native or model call."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import threading
import time
import unittest
from unittest.mock import patch

import improvement_trial_runner as runner_module
import test_improvement_trial_runner as fixture_module


class PreparationHeartbeatTests(unittest.IsolatedAsyncioTestCase):
    setUp = fixture_module.TrialRunnerTests.setUp
    guard = fixture_module.TrialRunnerTests.guard
    factory = fixture_module.TrialRunnerTests.factory
    recorder = fixture_module.TrialRunnerTests.recorder
    runner = fixture_module.TrialRunnerTests.runner
    run_trial = fixture_module.TrialRunnerTests.run_trial
    call = fixture_module.TrialRunnerTests.call

    async def test_validating_heartbeat_renews_during_sluggish_workspace_preparation(self):
        prepare, heartbeat = self.f.trials.workspace.prepare, self.f.trials.heartbeat
        live_one, renewed = threading.Event(), []

        def lagging(*positional, **named):
            live_one.set()
            try:
                time.sleep(2.4)  # longer than the short lease the first version of this test used
                return prepare(*positional, **named)
            finally:
                live_one.clear()

        def pulse(*positional, **named):
            outcome = heartbeat(*positional, **named)
            if live_one.is_set():
                renewed.append(outcome)
            return outcome

        cutoff = self.trial['request']['deadline_at']
        with (
            patch.object(runner_module, 'LEASE_SECONDS', 2),
            patch.object(runner_module, 'HEARTBEAT_SECONDS', 0.05),
            patch.object(self.f.trials.workspace, 'prepare', side_effect=lagging),
            patch.object(self.f.trials, 'heartbeat', side_effect=pulse),
        ):
            outcome = await self.run_trial()
        self.assertEqual(outcome['status'], 'completed', outcome['attempts'])
        self.assertTrue(renewed, 'Filesystem preparation must not monopolize the heartbeat mutex')
        self.assertEqual(outcome['request']['deadline_at'], cutoff)
        self.assertEqual(self.call()['status'], 'ok')

    async def test_withdrawal_during_sluggish_preparation_refunds_without_engine_ack(self):
        prepare = self.f.trials.workspace.prepare

        def withdrawn(*positional, **named):
            self.revoked = True
            time.sleep(2.4)
            return prepare(*positional, **named)

        with (
            patch.object(runner_module, 'LEASE_SECONDS', 2),
            patch.object(runner_module, 'HEARTBEAT_SECONDS', 0.05),
            patch.object(self.f.trials.workspace, 'prepare', side_effect=withdrawn),
        ):
            outcome = await self.run_trial()
        self.assertEqual(outcome['status'], 'not_run')
        self.assertNotIn('ack', self.log)
        self.assertIsNone(self.call()['engine_at'])
        self.assertEqual(self.call()['status'], 'refunded')
        file_path, _ = self.f.trials.workspace._paths(self.trial['trial_id'], 1)
        self.assertFalse(file_path.exists())

    async def test_recurring_cancellation_holds_lifetime_until_preparation_thread_resolves(self):
        prepare = self.f.trials.workspace.prepare
        began, let_go = threading.Event(), threading.Event()

        def stalled(*positional, **named):
            began.set()
            if not let_go.wait(5):
                raise TimeoutError('Test preparation gate was never released')
            return prepare(*positional, **named)

        with patch.object(self.f.trials.workspace, 'prepare', side_effect=stalled):
            job = asyncio.create_task(self.run_trial())
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 5))
                job.cancel()
                await asyncio.sleep(0.02)
                job.cancel()
                await asyncio.sleep(0.02)
                self.assertFalse(job.done())
                held = self.f.trials.workspace.acquire_brain_execution(self.f.owner.brain_id)
                if held is not None:
                    held.close()
                self.assertIsNone(
                    held, 'Cancellation cannot release ownership before filesystem work ends'
                )
            finally:
                let_go.set()
                outcome = await asyncio.gather(job, return_exceptions=True)
        self.assertIsInstance(outcome[0], asyncio.CancelledError)
        self.assertIsNone(self.call()['engine_at'])
        self.assertEqual(self.call()['status'], 'refunded')
        file_path, _ = self.f.trials.workspace._paths(self.trial['trial_id'], 1)
        self.assertFalse(file_path.exists())


if __name__ == '__main__':
    unittest.main()
