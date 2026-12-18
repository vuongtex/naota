"""A multi-cell preparation must not use up a later immutable link while the runner is busy."""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio
import threading
import unittest
from contextlib import closing
from unittest.mock import patch

import improvement_store as improvement_store_mod
from improvement_trial_runner import TrialRunner
import test_improvement_preparation_execution as fixture_module


class PreparationOwnershipTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.f = fixture_module.PreparationExecutionTests()
        self.f.setUp(repeat_policy='pilot')
        self.addCleanup(self.f.doCleanups)
        self.preparation = self.f.f.service()

    def next(self, key='owner-next-pilot-second'):
        return self.f.f.admit(event_key=key)

    def counts(self):
        with closing(self.f.assets.store._conn()) as conn:
            return tuple(
                conn.execute('SELECT count(*) FROM ' + relation).fetchone()[0]
                for relation in (
                    'improvement_preparation_trial_links',
                    'improvement_trials',
                    'agent_calls',
                )
            )

    async def finished_first(self):
        exec_runner = TrialRunner(
            self.f.trials,
            context_loader=self.f.host.context_loader,
            live_guard=self.f.host.live_guard,
            adapter_factory=self.f.factory,
        )
        outcome = await exec_runner.run(self.f.owner, self.f.admitted.trial_id)
        self.assertEqual(outcome['status'], 'completed', outcome)
        return outcome

    async def test_a_quick_next_may_not_reserve_behind_a_waiting_cell(self):
        self.assertEqual(self.f.admitted.request['preparation']['cell_position'], 0)
        with self.assertRaises(improvement_store_mod.ConflictError):
            self.next()
        self.assertEqual(self.counts(), (1, 1, 1))
        repeat_run = self.f.f.admit()  # The first admission key stays on record as history.
        self.assertEqual(repeat_run, self.f.admitted)
        self.assertEqual(self.counts(), (1, 1, 1))

    async def test_sql_completion_may_not_let_go_the_next_cell_before_teardown(self):
        began, let_go = asyncio.Event(), threading.Event()
        event_loop = asyncio.get_running_loop()
        cleanup = self.f.trials.workspace.cleanup

        def closing(*positional):
            event_loop.call_soon_threadsafe(began.set)
            if not let_go.wait(10):
                raise AssertionError('Owned cleanup was not released')
            return cleanup(*positional)

        with patch.object(self.f.trials.workspace, 'cleanup', side_effect=closing):
            job = asyncio.create_task(self.finished_first())
            try:
                await asyncio.wait_for(began.wait(), 10)
                db_row = self.f.trials.get(self.f.owner, self.f.admitted.trial_id)
                self.assertEqual(db_row['status'], 'completed')
                self.assertIsNotNone(
                    self.f.trials.read_result(self.f.owner, self.f.admitted.trial_id, 1)
                )
                self.assertFalse(job.done())
                with self.assertRaises(improvement_store_mod.ConflictError):
                    self.next()
                self.assertEqual(self.counts(), (1, 1, 1))
            finally:
                let_go.set()
                await asyncio.wait_for(job, 10)
        next_one = self.next()
        self.assertEqual(next_one.request['preparation']['cell_position'], 1)
        self.assertEqual(self.counts(), (2, 2, 2))

    async def test_parallel_next_during_sluggish_precheck_reserves_only_one_cell(self):
        from concurrent.futures import ThreadPoolExecutor
        from improvement_claude import ClaudeTrialAdapter

        # Two owner requests compete for the single pilot cell that is left, while
        # the first request is still waiting on native availability.
        await self.finished_first()
        began, let_go = threading.Event(), threading.Event()

        def verify(adapter):
            began.set()
            if not let_go.wait(10):
                raise AssertionError('Native metadata preflight was not released')
            return {'supported': True, 'capability_hash': 'c' * 64}

        def admit(key):
            return self.preparation.admit_next(
                self.f.owner, 'association-experiment', expected_generation=2, event_key=key
            )

        with (
            patch.object(ClaudeTrialAdapter, 'verify', verify),
            ThreadPoolExecutor(max_workers=2) as runner_instance,
        ):
            initial = runner_instance.submit(admit, 'owner-concurrent-next-first')
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 5))
                next_one = runner_instance.submit(admit, 'owner-concurrent-next-second')
                with self.assertRaises(improvement_store_mod.ConflictError):
                    await asyncio.to_thread(next_one.result, 5)
            finally:
                let_go.set()
                observed_value = await asyncio.to_thread(initial.result, 5)
        self.assertEqual(observed_value.request['preparation']['cell_position'], 1)
        self.assertEqual(self.counts(), (2, 2, 2))

    async def test_two_genuine_solver_results_can_finished_the_pilot(self):
        await self.finished_first()
        next_one = self.next()
        self.f.admitted = next_one
        await self.finished_first()
        sealed = self.preparation.complete(
            self.f.owner,
            'association-experiment',
            expected_generation=2,
            event_key='owner-complete-two-pilot-results',
        )
        self.assertEqual((sealed['phase'], len(sealed['result_refs'])), ('proposing', 2))
        self.assertEqual(self.counts(), (2, 2, 2))


if __name__ == '__main__':
    unittest.main()
