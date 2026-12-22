"""Who may reserve the next pilot cell of a preparation with several cells.

Every later cell is a fixed link. The runner must have let go of the previous cell
completely before the next one can be reserved, and no cell is ever reserved twice.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import threading, unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

import test_improvement_preparation_execution as execution_tests
import improvement_store
from improvement_trial_runner import TrialRunner

# Row counts of the three tables (links, trials, agent calls) once one cell and once two
# cells have been reserved.
COUNTED_TABLES = ('improvement_preparation_trial_links', 'improvement_trials', 'agent_calls')
ONE_CELL = (1, 1, 1)
TWO_CELLS = (2, 2, 2)
BLOCK_TIMEOUT = 10
EXPERIMENT_ID = 'association-experiment'
SECOND_CELL_KEY = 'owner-next-pilot-second'


def cell_index(admission):
    return admission.request['preparation']['cell_position']


class PreparationOwnershipTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        execution = execution_tests.PreparationExecutionTests()
        execution.setUp(repeat_policy='pilot')
        self.addCleanup(execution.doCleanups)
        self.execution = execution
        self.preparation = execution.f.service()

    def admit_next_cell(self, key=SECOND_CELL_KEY):
        return self.execution.f.admit(event_key=key)

    def table_counts(self):
        store = self.execution.assets.store
        with closing(store._conn()) as connection:
            return tuple(
                connection.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                for table in COUNTED_TABLES
            )

    def assert_next_refused(self):
        with self.assertRaises(improvement_store.ConflictError):
            self.admit_next_cell()
        self.assertEqual(self.table_counts(), ONE_CELL)

    async def finish_current(self):
        execution = self.execution
        host = execution.host
        trial_runner = TrialRunner(
            execution.trials,
            context_loader=host.context_loader,
            live_guard=host.live_guard,
            adapter_factory=execution.factory,
        )
        outcome = await trial_runner.run(execution.owner, execution.admitted.trial_id)
        self.assertEqual(outcome['status'], 'completed', outcome)
        return outcome

    async def test_a_quick_next_may_not_reserve_behind_a_waiting_cell(self):
        first_admission = self.execution.admitted
        self.assertEqual(cell_index(first_admission), 0)
        self.assert_next_refused()
        # Admitting again with the first key just replays what was stored for it.
        self.assertEqual(self.execution.f.admit(), first_admission)
        self.assertEqual(self.table_counts(), ONE_CELL)

    async def test_sql_completion_may_not_release_the_next_cell_before_teardown(self):
        execution = self.execution
        trials = execution.trials
        workspace = trials.workspace
        genuine_cleanup = workspace.cleanup
        event_loop = asyncio.get_running_loop()
        cleanup_entered = asyncio.Event()
        cleanup_may_finish = threading.Event()

        def held_cleanup(*args):
            event_loop.call_soon_threadsafe(cleanup_entered.set)
            if cleanup_may_finish.wait(BLOCK_TIMEOUT):
                return genuine_cleanup(*args)
            raise AssertionError('Owned cleanup was not released')

        trial_id = execution.admitted.trial_id
        with patch.object(workspace, 'cleanup', side_effect=held_cleanup):
            finishing = asyncio.create_task(self.finish_current())
            try:
                await asyncio.wait_for(cleanup_entered.wait(), BLOCK_TIMEOUT)
                # The database already shows the trial completed with a saved result ...
                self.assertEqual(trials.get(execution.owner, trial_id)['status'], 'completed')
                self.assertIsNotNone(trials.read_result(execution.owner, trial_id, 1))
                # ... but teardown has not returned, so the next cell must stay locked.
                self.assertFalse(finishing.done())
                self.assert_next_refused()
            finally:
                cleanup_may_finish.set()
                await asyncio.wait_for(finishing, BLOCK_TIMEOUT)
        self.assertEqual(cell_index(self.admit_next_cell()), 1)
        self.assertEqual(self.table_counts(), TWO_CELLS)

    async def test_parallel_next_during_slow_precheck_reserves_only_one_cell(self):
        from improvement_claude import ClaudeTrialAdapter

        # Only one pilot cell remains. The first owner request is held inside the native
        # availability check while a second request comes in for that same cell.
        await self.finish_current()
        in_precheck = threading.Event()
        precheck_may_finish = threading.Event()

        def held_verify(adapter):
            in_precheck.set()
            if precheck_may_finish.wait(BLOCK_TIMEOUT):
                return {'supported': True, 'capability_hash': 'c' * 64}
            raise AssertionError('Native metadata preflight was not released')

        def ask_for_next(key):
            return self.preparation.admit_next(
                self.execution.owner, EXPERIMENT_ID, expected_generation=2, event_key=key
            )

        with (
            patch.object(ClaudeTrialAdapter, 'verify', held_verify),
            ThreadPoolExecutor(max_workers=2) as workers,
        ):
            winner = workers.submit(ask_for_next, 'owner-concurrent-next-first')
            try:
                self.assertTrue(await asyncio.to_thread(in_precheck.wait, 5))
                loser = workers.submit(ask_for_next, 'owner-concurrent-next-second')
                with self.assertRaises(improvement_store.ConflictError):
                    await asyncio.to_thread(loser.result, 5)
            finally:
                precheck_may_finish.set()
                reserved = await asyncio.to_thread(winner.result, 5)
        self.assertEqual(cell_index(reserved), 1)
        self.assertEqual(self.table_counts(), TWO_CELLS)

    async def test_two_genuine_solver_results_can_complete_the_pilot(self):
        await self.finish_current()
        self.execution.admitted = self.admit_next_cell()
        await self.finish_current()
        experiment = self.preparation.complete(
            self.execution.owner,
            EXPERIMENT_ID,
            expected_generation=2,
            event_key='owner-complete-two-pilot-results',
        )
        phase_and_results = (experiment['phase'], len(experiment['result_refs']))
        self.assertEqual(phase_and_results, ('proposing', 2))
        self.assertEqual(self.table_counts(), TWO_CELLS)


if __name__ == '__main__':
    unittest.main()
