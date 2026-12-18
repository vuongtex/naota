"""Synthetic preflight and worker lifetimes keep the genuinely admitted SQLite trials alive."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import threading
import unittest
from contextlib import closing
from unittest.mock import patch

import test_improvement_trial_associations as fixtures
import improvement_store as IM
import improvement_trial_service as S


class OwnerSvcTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.assertTrue(
            hasattr(S, 'OwnerTrialService'), 'Process-owned owner trial service is missing'
        )
        self.f = fixtures.AssociationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.association = self.f.create()
        self.owner = self.f.owner
        self.assets = self.f.f.assets
        self.bundle = self.assets.create_bundle(
            self.owner, [self.f.f.target['revision_id']], event_key='owner-service-bundle'
        )
        self.service = S.OwnerTrialService(self.f.host)
        self.data = {
            'event_key': 'owner-service-start',
            'experiment_id': 'association-experiment',
            'contract_id': self.f.saved['contract_id'],
            'case_set_id': self.association['case_set_id'],
            'case_id': 'case-0',
            'base_bundle_id': self.bundle['bundle_id'],
            'candidate_bundle_id': self.bundle['bundle_id'],
            'variant': 'baseline',
            'repeat': 1,
            'timeout_seconds': 300,
            'expected_context_generation': 1,
        }
        self.verify = patch(
            'improvement_claude.ClaudeTrialAdapter.verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ).start()
        self.addCleanup(patch.stopall)
        self.worker_joined = asyncio.Event()
        self.worker_release = asyncio.Event()
        self.thread_release = threading.Event()

        async def hold(principal, identifier, *, on_claimed):
            active = await asyncio.to_thread(self.service.trials.get, principal, identifier)
            asserted = await asyncio.to_thread(
                self.service.trials.claim,
                principal,
                identifier,
                expected_generation=active['generation'],
            )
            on_claimed(asserted)
            self.worker_joined.set()
            await self.worker_release.wait()

        self.run = patch.object(self.service.tasks.runner, 'run', side_effect=hold).start()

    async def asyncTearDown(self):
        if hasattr(self, 'thread_release'):
            self.thread_release.set()
        if hasattr(self, 'service'):
            if getattr(self, 'expected_cleanup_failure', False):
                with self.assertRaisesRegex(RuntimeError, 'trial_shutdown_incomplete'):
                    await self.service.close()
            else:
                await self.service.close()

    async def strand_joined(self, event):
        self.assertTrue(await asyncio.to_thread(event.wait, 5), 'Synthetic preflight did not enter')

    def checkpoint_preflight(self):
        joined = threading.Event()

        def confirm():
            joined.set()
            if not self.thread_release.wait(5):
                raise AssertionError('Test preflight gate timed out')
            return {'supported': True, 'capability_hash': 'c' * 64}

        self.verify.side_effect = confirm
        return joined

    def calls(self):
        with closing(self.assets.store._conn()) as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM agent_calls')]

    async def test_concurrent_same_event_joins_one_preflight_and_one_actual_trial(self):
        joined = self.checkpoint_preflight()
        leading = asyncio.create_task(self.service.start(self.owner, self.data))
        await self.strand_joined(joined)
        second = asyncio.create_task(self.service.start(self.owner, dict(self.data)))
        await asyncio.sleep(0)
        self.thread_release.set()
        left, right = await asyncio.gather(leading, second)
        self.assertEqual(left['trial_id'], right['trial_id'])
        self.assertEqual(self.verify.call_count, 1)
        await asyncio.wait_for(self.worker_joined.wait(), 5)
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(len(self.calls()), 1)

    async def test_conflicting_inflight_payload_is_rejected_before_another_probe(self):
        joined = self.checkpoint_preflight()
        leading = asyncio.create_task(self.service.start(self.owner, self.data))
        await self.strand_joined(joined)
        with self.assertRaises(IM.ConflictError):
            await self.service.start(self.owner, {**self.data, 'repeat': 2})
        self.assertEqual(self.verify.call_count, 1)
        self.thread_release.set()
        await leading

    async def test_repeated_http_cancellation_retains_the_committed_request(self):
        joined = self.checkpoint_preflight()
        reply = asyncio.create_task(self.service.start(self.owner, self.data))
        await self.strand_joined(joined)
        reply.cancel()
        await asyncio.sleep(0)
        reply.cancel()
        self.thread_release.set()
        with self.assertRaises(asyncio.CancelledError):
            await reply
        await asyncio.wait_for(self.worker_joined.wait(), 5)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.run.call_count, 1)

    async def test_shutdown_waits_for_preflight_then_refunds_without_dispatch(self):
        joined = self.checkpoint_preflight()
        reply = asyncio.create_task(self.service.start(self.owner, self.data))
        await self.strand_joined(joined)
        closing = asyncio.create_task(self.service.close())
        await asyncio.sleep(0)
        self.assertFalse(closing.done())
        self.thread_release.set()
        outcome = await reply
        await closing
        self.assertEqual(outcome['status'], 'not_run')
        self.assertEqual(self.calls()[0]['status'], 'refunded')
        self.assertIsNone(self.calls()[0]['engine_at'])
        self.run.assert_not_called()
        with self.assertRaises(RuntimeError):
            await self.service.start(self.owner, self.data)

    async def test_handoff_failure_refunds_the_already_admitted_unclaimed_trial(self):
        with patch.object(
            self.service.tasks, 'start', side_effect=RuntimeError('synthetic handoff failure')
        ):
            with self.assertRaises(RuntimeError):
                await self.service.start(self.owner, self.data)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.calls()[0]['status'], 'refunded')
        self.run.assert_not_called()

    async def test_explicit_cancel_commits_then_stops_owned_worker(self):
        outcome = await self.service.start(self.owner, self.data)
        await asyncio.wait_for(self.worker_joined.wait(), 5)
        active = self.service.trials.get(self.owner, outcome['trial_id'])
        aborted = await self.service.cancel(
            self.owner,
            outcome['trial_id'],
            expected_generation=active['generation'],
            event_key='owner-service-cancel',
        )
        self.assertEqual(aborted['status'], 'cancelled')
        self.assertEqual(self.calls()[0]['status'], 'refunded')
        self.assertFalse(self.service.tasks._tasks)

    async def test_historical_replay_does_not_probe_or_resume_closed_execution(self):
        outcome = await self.service.start(self.owner, self.data)
        await asyncio.wait_for(self.worker_joined.wait(), 5)
        await self.service.close()
        pristine = S.OwnerTrialService(self.f.host)
        try:
            with (
                patch.object(pristine.tasks.runner, 'run', side_effect=AssertionError('No resume')),
                patch(
                    'improvement_claude.ClaudeTrialAdapter.verify',
                    side_effect=AssertionError('No native probe'),
                ),
            ):
                recurring = await pristine.start(self.owner, self.data)
            self.assertEqual(recurring['trial_id'], outcome['trial_id'])
            self.assertEqual(recurring['status'], 'not_run')
            self.assertEqual(len(self.calls()), 1)
        finally:
            await pristine.close()

    async def test_close_after_pre_handoff_read_begins_does_not_dispatch_new_worker(self):
        joined = threading.Event()
        initial = self.service.trials.get

        def guarded_get(*pos_args, **kw_args):
            if not joined.is_set():
                joined.set()
                if not self.thread_release.wait(5):
                    raise AssertionError('Test handoff gate timed out')
            return initial(*pos_args, **kw_args)

        with patch.object(self.service.trials, 'get', side_effect=guarded_get):
            reply = asyncio.create_task(self.service.start(self.owner, self.data))
            await self.strand_joined(joined)
            closing = asyncio.create_task(self.service.close())
            await asyncio.sleep(0)
            self.thread_release.set()
            outcome = await reply
            await closing
        self.assertEqual(outcome['status'], 'not_run')
        self.run.assert_not_called()
        self.assertEqual(self.calls()[0]['status'], 'refunded')

    async def test_repeated_internal_cancellation_cannot_interrupt_unclaimed_cleanup(self):
        accepted = threading.Event()
        teardown_read = threading.Event()
        commit_release = threading.Event()
        self.addCleanup(commit_release.set)
        initial_admit, initial_get = self.service.admission.admit, self.service.trials.get

        def guarded_admit(*pos_args):
            outcome = initial_admit(*pos_args)
            accepted.set()
            if not commit_release.wait(5):
                raise AssertionError('Test admission gate timed out')
            return outcome

        def guarded_get(*pos_args, **kw_args):
            if not teardown_read.is_set():
                teardown_read.set()
                if not self.thread_release.wait(5):
                    raise AssertionError('Test cleanup gate timed out')
            return initial_get(*pos_args, **kw_args)

        with (
            patch.object(self.service.admission, 'admit', side_effect=guarded_admit),
            patch.object(self.service.trials, 'get', side_effect=guarded_get),
        ):
            reply = asyncio.create_task(self.service.start(self.owner, self.data))
            await self.strand_joined(accepted)
            action = next(iter(self.service._operations.values()))[1]
            action.cancel()
            commit_release.set()
            await self.strand_joined(teardown_read)
            action.cancel()
            self.thread_release.set()
            with self.assertRaises(asyncio.CancelledError):
                await reply
        self.assertEqual(self.calls()[0]['status'], 'refunded')
        self.run.assert_not_called()
        await self.service.close()

    async def test_shutdown_during_task_reservation_refunds_without_dispatch(self):
        joined = threading.Event()
        initial = self.service.trials.reserve

        def reserve(*args, **kwargs):
            joined.set()
            if not self.thread_release.wait(5):
                raise AssertionError('Test dispatcher reservation gate timed out')
            return initial(*args, **kwargs)

        with patch.object(self.service.trials, 'reserve', side_effect=reserve):
            reply = asyncio.create_task(self.service.start(self.owner, self.data))
            await self.strand_joined(joined)
            stopping = asyncio.Event()
            close_tasks = self.service.tasks.close

            async def dispatcher_close():
                stopping.set()
                return await close_tasks()

            with patch.object(self.service.tasks, 'close', side_effect=dispatcher_close):
                closed = asyncio.create_task(self.service.close())
                await asyncio.wait_for(stopping.wait(), 5)
                self.thread_release.set()
                outcome = await reply
                await closed
        self.assertEqual(outcome['status'], 'not_run')
        self.run.assert_not_called()
        self.assertEqual(self.calls()[0]['status'], 'refunded')

    async def test_real_cleanup_storage_failure_remains_visible_after_operation_removal(self):
        with (
            patch.object(
                self.service.tasks, 'start', side_effect=OSError('synthetic handoff failure')
            ),
            patch.object(
                self.service.trials,
                'reject_unclaimed',
                side_effect=OSError('synthetic storage failure'),
            ),
        ):
            with self.assertRaises(OSError):
                await self.service.start(self.owner, self.data)
        await asyncio.sleep(0)
        self.assertFalse(self.service._operations)
        self.assertEqual(self.calls()[0]['status'], 'reserved')
        self.assertIsNone(self.calls()[0]['engine_at'])
        self.expected_cleanup_failure = True
        for _ in range(2):
            with self.assertRaisesRegex(RuntimeError, 'trial_shutdown_incomplete'):
                await self.service.close()


if __name__ == '__main__':
    unittest.main()
