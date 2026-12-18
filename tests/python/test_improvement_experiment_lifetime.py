"""Concrete v2 Runner/dispatcher/stop integration with synthetic native packets."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import threading
import unittest
from contextlib import aclosing, closing
from unittest.mock import patch

import improvement_evaluation as EVAL
import improvement_store as IM
from improvement_experiment_service import ExperimentService
from improvement_trial_runner import TrialRunner
from improvement_trial_service import OwnerTrialService
import test_improvement_experiment_execution as fixtures


class ExperimentLifetimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = fixtures.ExperimentExecutionTests()
        self.f.setUp()

        def tidy_fixture():
            self.f.stack.close()
            self.assertTrue(self.f.h.doCleanups())

        self.addCleanup(tidy_fixture)
        self.owner, self.assets = self.f.owner, self.f.assets
        self.trials = OwnerTrialService(self.f.host)
        self.addAsyncCleanup(self.trials.close)
        self.service = ExperimentService(self.f.h.h.plans(), self.trials)
        self.addAsyncCleanup(self.service.close)
        self.entered = asyncio.Event()
        self.pause_packet = 'engine_start_requested'
        self.trials.tasks.runner = TrialRunner(
            self.trials.trials,
            context_loader=self.f.host.context_loader,
            live_guard=self.f.host.live_guard,
            adapter_factory=self.factory,
        )

    def factory(self, pin, *, workspace_root, before_engine_start):
        inner = self.f.factory(
            pin, workspace_root=workspace_root, before_engine_start=before_engine_start
        )
        test = self

        class Adapter:
            def verify(self):
                return inner.verify()

            async def execute(self, request, workspace):
                async with aclosing(inner.execute(request, workspace)) as packets:
                    async for packet in packets:
                        yield packet
                        if packet['type'] == test.pause_packet:
                            test.entered.set()
                            await asyncio.Future()

        return Adapter()

    async def start_owned(self):
        key = 'experiment-reserve-' + IM._hash([self.owner.brain_id, 'e2e-admit-baseline-v2'])
        record = await self.trials.tasks.start(self.owner, self.f.h.request, event_key=key)
        return record['trial_id']

    async def stop(self):
        return await self.service.cancel(
            self.owner,
            'association-experiment',
            expected_generation=self.f.h.frozen['generation'],
            event_key='stop-actual-v2-lifetime',
        )

    def call(self, identifier):
        with closing(self.assets.store._conn()) as db_conn:
            return dict(
                db_conn.execute(
                    'SELECT c.* FROM agent_calls c JOIN improvement_trial_attempts a ON a.call_id=c.id '
                    'WHERE a.trial_id=?',
                    (identifier,),
                ).fetchone()
            )

    async def test_halt_during_launch_refunds_before_engine_and_drains_actual_worker(self):
        self.pause_packet = 'worker_ready'
        identifier = await self.start_owned()
        await asyncio.wait_for(self.entered.wait(), 10)
        outcome = await self.stop()
        self.assertEqual(outcome['current']['phase'], 'cancelled')
        self.assertTrue(self.f.closed)
        self.assertIsNone(self.call(identifier)['engine_at'])
        self.assertEqual(self.call(identifier)['status'], 'refunded')
        self.assertEqual(self.trials.tasks._tasks, {})

    async def test_terminal_database_record_does_not_release_experiment_before_live_worker_drains(
        self,
    ):
        identifier = await self.start_owned()
        await asyncio.wait_for(self.entered.wait(), 10)
        active = await asyncio.to_thread(self.trials.trials.get, self.owner, identifier)
        await asyncio.to_thread(
            self.trials.trials.cancel,
            self.owner,
            identifier,
            expected_generation=active['generation'],
            event_key='db-terminal-live-v2-worker',
        )
        self.assertFalse(self.f.closed)
        self.assertIsNotNone(self.call(identifier)['engine_at'])
        outcome = await self.stop()
        self.assertEqual(outcome['current']['phase'], 'cancelled')
        self.assertTrue(self.f.closed)
        self.assertEqual(self.call(identifier)['status'], 'interrupted')
        self.assertFalse(self.f.workspace_path.exists())
        self.assertEqual(self.trials.tasks._tasks, {})

    async def test_halt_waits_for_actual_checker_and_rejects_late_outcome_publication(self):
        self.pause_packet = None
        joined, release = threading.Event(), threading.Event()
        initial = EVAL.evaluate_trial

        def checker(*args, **kwargs):
            joined.set()
            if not release.wait(10):
                raise AssertionError('Technical checker was not released')
            return initial(*args, **kwargs)

        with patch.object(EVAL, 'evaluate_trial', side_effect=checker):
            identifier = await self.start_owned()
            stopped = None
            try:
                self.assertTrue(await asyncio.to_thread(joined.wait, 10))
                stopped = asyncio.create_task(self.stop())
                for _ in range(200):
                    active = await asyncio.to_thread(
                        self.service.records.get, self.owner, 'association-experiment'
                    )
                    if active['phase'] == 'stopping':
                        break
                    await asyncio.sleep(0.005)
                self.assertEqual(active['phase'], 'stopping')
                self.assertFalse(stopped.done())
                release.set()
                self.assertEqual((await stopped)['current']['phase'], 'cancelled')
            finally:
                release.set()
                if stopped is not None:
                    await asyncio.gather(stopped, return_exceptions=True)
        with closing(self.assets.store._conn()) as db_conn:
            self.assertEqual(
                db_conn.execute(
                    'SELECT COUNT(*) FROM improvement_trial_results WHERE trial_id=?', (identifier,)
                ).fetchone()[0],
                0,
            )
        self.assertEqual(self.call(identifier)['status'], 'interrupted')
        self.assertFalse(self.f.workspace_path.exists())


if __name__ == '__main__':
    unittest.main()
