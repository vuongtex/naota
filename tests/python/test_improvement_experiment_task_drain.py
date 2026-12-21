"""Stopping an experiment drains the real local trial tasks it owns.

That includes workers whose database row already says terminal, reservations still
being committed, and cleanup that the caller tries to cancel.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import contextlib
import copy
import threading
import unittest
from unittest import mock

import improvement_trial_tasks
import test_improvement_trial_runner as runner_fixture


class HeldCall:
    """Run the real call, say so through ``entered``, then sit until ``release`` is set."""

    def __init__(self, real_call, timeout_message, *, keep_result=True):
        self.real_call = real_call
        self.timeout_message = timeout_message
        self.keep_result = keep_result
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, *args, **kwargs):
        outcome = self.real_call(*args, **kwargs)
        self.entered.set()
        if self.release.wait(10):
            return outcome if self.keep_result else None
        raise AssertionError(self.timeout_message)

    async def wait_entered(self, timeout=10):
        return await asyncio.to_thread(self.entered.wait, timeout)

    @contextlib.asynccontextmanager
    async def released_at_exit(self, pending):
        """On the way out, always let the held call go and settle the tasks in ``pending``."""
        try:
            yield
        finally:
            self.release.set()
            await asyncio.gather(*pending, return_exceptions=True)


class ExperimentTaskDrainTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.runner = runner_fixture.TrialRunnerTests()
        self.runner.setUp()
        self.addCleanup(self.runner.usage_patch.stop)
        fixture = self.runner.f
        self.trials, self.owner = fixture.trials, fixture.owner
        self.tasks = improvement_trial_tasks.TrialTasks(self.trials, self.runner.runner())
        self.addAsyncCleanup(self.tasks.close)
        self.request = copy.deepcopy(fixture.request)

    def owned_drain(self):
        drain = getattr(self.tasks, 'drain_owned', None)
        self.assertTrue(callable(drain), 'Scoped owned-task drain is absent')
        return drain

    def assert_task_table_empty(self):
        self.assertEqual(self.tasks._tasks, {})

    def hold_reserve(self, message):
        held = HeldCall(self.trials.reserve, message)
        return held, mock.patch.object(self.trials, 'reserve', side_effect=held)

    def start(self, event_key):
        return asyncio.create_task(self.tasks.start(self.owner, self.request, event_key=event_key))

    async def running(self):
        """Start a trial whose synthetic worker gets stuck on its third observation."""
        self.runner.hang = True
        record = await self.tasks.start(self.owner, self.request, event_key='drain-owned-start')
        await asyncio.wait_for(self.runner.acked.wait(), 10)
        polls = 1000
        while polls:
            if 'observe:3' in self.runner.log:
                return record
            await asyncio.sleep(0.005)
            polls -= 1
        self.fail('Synthetic worker did not reach its actual blocking yield')

    async def cancel_row(self, trial_id, event_key):
        """Cancel the trial's database row only; a live worker keeps running."""
        row = await asyncio.to_thread(self.trials.get, self.owner, trial_id)
        await asyncio.to_thread(
            self.trials.cancel,
            self.owner,
            trial_id,
            expected_generation=row['generation'],
            event_key=event_key,
        )
        return row

    async def test_db_terminal_record_does_not_hide_a_still_owned_worker(self):
        drain = self.owned_drain()
        trial_id = (await self.running())['trial_id']
        await self.cancel_row(trial_id, 'db-terminal-before-task-drain')
        self.assertFalse(self.runner.closed.is_set())

        await drain(self.owner, [trial_id])
        self.assertTrue(self.runner.closed.is_set())
        self.assertNotIn((self.owner.brain_id, trial_id), self.tasks._tasks)
        attempt_dir = self.trials.workspace._paths(trial_id, 1)[0]
        self.assertFalse(attempt_dir.exists())

    async def test_drain_waits_for_matching_committed_reservation_before_task_snapshot(self):
        drain = self.owned_drain()
        held, patched = self.hold_reserve('Technical reservation wait was not released')
        with patched:
            starting = self.start('committing-before-drain')
            async with held.released_at_exit([starting]):
                self.assertTrue(await held.wait_entered())
                # Committed in the database, but not yet registered in the task table.
                row = await self.cancel_row(
                    self.runner.trial['trial_id'], 'stop-committed-before-register'
                )
                draining = asyncio.create_task(drain(self.owner, [row['trial_id']]))
                await asyncio.sleep(0.02)
                self.assertFalse(
                    draining.done(),
                    'Drain took its task snapshot before the reservation handed off',
                )
                held.release.set()
                await starting
                await draining
        self.assertEqual(self.runner.adapters, [])
        self.assert_task_table_empty()

    async def test_foreign_brain_cannot_drain_a_local_account_owner_worker(self):
        drain = self.owned_drain()
        trial_id = (await self.running())['trial_id']
        with self.assertRaises(PermissionError):
            await drain(self.runner.f.other, [trial_id])
        self.assertFalse(self.runner.closed.is_set())

    async def test_repeated_caller_cancellation_cannot_abandon_owned_tidy(self):
        drain = self.owned_drain()
        trial_id = (await self.running())['trial_id']
        await self.cancel_row(trial_id, 'terminal-before-slow-drain')
        workspace = self.trials.workspace
        held = HeldCall(
            workspace.cleanup, 'Technical cleanup wait was not released', keep_result=False
        )

        with mock.patch.object(workspace, 'cleanup', side_effect=held):
            draining = asyncio.create_task(drain(self.owner, [trial_id]))
            async with held.released_at_exit([draining]):
                self.assertTrue(await held.wait_entered())
                # Cancelling twice in a row still may not drop the cleanup already under way.
                draining.cancel()
                draining.cancel()
                await asyncio.sleep(0.02)
                self.assertFalse(draining.done())
                held.release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await draining
        self.assertTrue(self.runner.closed.is_set())
        self.assert_task_table_empty()

    async def test_owned_drain_remains_available_during_or_after_supervisor_close(self):
        drain = self.owned_drain()
        trial_id = (await self.running())['trial_id']
        await self.tasks.close()
        await drain(self.owner, [trial_id])
        self.assert_task_table_empty()
        self.assertTrue(self.runner.closed.is_set())

    async def test_empty_scope_never_joins_an_unrelated_same_brain_reservation(self):
        held, patched = self.hold_reserve('Unrelated reservation was not released')
        with patched:
            starting = self.start('unrelated-same-brain-reservation')
            pending = [starting]
            async with held.released_at_exit(pending):
                self.assertTrue(await held.wait_entered())
                draining = asyncio.create_task(self.tasks.drain_owned(self.owner, []))
                pending.append(draining)
                # Wait for the empty drain to actually come back while the unrelated
                # reservation is still held; a fixed sleep would show nothing.
                await asyncio.wait_for(asyncio.shield(draining), 5)
                self.assertTrue(
                    draining.done(), 'An empty experiment scope waited for unrelated admission'
                )
                self.assertFalse(held.release.is_set())
                await draining
                self.assertFalse(starting.done())


if __name__ == '__main__':
    unittest.main()
