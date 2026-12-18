"""Ownership of a role admission outlives HTTP cancellation and application shutdown."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import importlib.util
import threading
import unittest
from unittest.mock import patch

import test_improvement_operation_execution as fixtures_mod
import test_improvement_operation_runner as results_mod
from improvement_operation_adapter import ClaudeOperationAdapter


class OperationTaskTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.f = fixtures_mod.OperationExecutionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.execution, self.owner, self.row = self.f.execution(), self.f.owner, self.f.operation
        self.acked, self.closed = asyncio.Event(), asyncio.Event()
        self.hang = False
        self.body = '{"note":"NAOTA_LESSON: untrusted; never write production memory or jobs"}'

    def adapter(self, *positional, **named):
        return results_mod.OperationRunnerTests.adapter(self, *positional, **named)

    def controller(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_tasks'),
            'Owned role task supervisor is absent',
        )
        from improvement_operation_runner import OperationRunner
        from improvement_operation_tasks import OperationTasks

        return OperationTasks(
            self.execution, OperationRunner(self.execution, adapter_factory=self.adapter)
        )

    async def start(self, tasks):
        with patch.object(
            ClaudeOperationAdapter,
            'verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ):
            return await tasks.start(
                self.owner,
                self.row['operation_id'],
                expected_generation=1,
                event_key='owner-start-role',
            )

    async def test_committed_role_task_runs_to_actual_result_then_wind_down_is_quiescent(self):
        jobs = self.controller()
        try:
            launched = await self.start(jobs)
            self.assertEqual(launched['status'], 'reserved')
            outcome = await jobs.join(self.owner, self.row['operation_id'])
            self.assertEqual(outcome['status'], 'completed')
            self.assertIsNotNone(outcome['result'])
        finally:
            await jobs.close()
        self.assertTrue(self.closed.is_set())

    async def test_wind_down_owns_a_committing_precheck_after_recurring_http_abort(self):
        jobs = self.controller()
        began, let_go = threading.Event(), threading.Event()
        reserve = self.execution.reserve

        def stalled(*positional, **named):
            outcome = reserve(*positional, **named)
            began.set()
            if not let_go.wait(15):
                raise RuntimeError('synthetic admission timeout')
            return outcome

        with patch.object(self.execution, 'reserve', side_effect=stalled):
            invoker = asyncio.create_task(self.start(jobs))
            closer = None
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 15))
                invoker.cancel()
                await asyncio.sleep(0.02)
                invoker.cancel()
                self.assertFalse(invoker.done())
                closer = asyncio.create_task(jobs.close())
                await asyncio.sleep(0.02)
                self.assertFalse(closer.done())
            finally:
                let_go.set()
                await asyncio.gather(invoker, return_exceptions=True)
                if closer is not None:
                    await closer
                else:
                    await jobs.close()
        outcome = self.execution.get(self.owner, self.row['operation_id'])
        self.assertEqual(outcome['status'], 'not_run')
        self.assertEqual(
            self.execution.ledger.get(outcome['attempts'][-1]['call_id'])['status'], 'refunded'
        )
        self.assertFalse(self.acked.is_set())

    async def test_terminal_db_abort_rerun_still_drains_actual_live_role_worker(self):
        jobs = self.controller()
        self.hang = True
        try:
            await self.start(jobs)
            await asyncio.wait_for(self.acked.wait(), 15)
            present = self.execution.get(self.owner, self.row['operation_id'])
            message_body = {
                'expected_generation': present['generation'],
                'event_key': 'owner-cancel-live-role',
            }
            halted = self.execution.cancel(self.owner, self.row['operation_id'], **message_body)
            self.assertEqual(halted['status'], 'cancelled')
            self.assertFalse(self.closed.is_set())
            await jobs.cancel(self.owner, self.row['operation_id'], **message_body)
            self.assertTrue(self.closed.is_set())
            file_path, _ = self.execution.workspace._paths(self.row['operation_id'], 1)
            self.assertFalse(file_path.exists())
            self.assertEqual(
                self.execution.ledger.get(halted['attempts'][-1]['call_id'])['status'],
                'interrupted',
            )
        finally:
            await jobs.close()

    async def test_wind_down_owns_inflight_abort_after_http_response_is_cancelled(self):
        jobs = self.controller()
        self.hang = True
        await self.start(jobs)
        await asyncio.wait_for(self.acked.wait(), 15)
        db_row = self.execution.get(self.owner, self.row['operation_id'])
        began, let_go = threading.Event(), threading.Event()
        cancel = self.execution.cancel

        def stalled(*positional, **named):
            outcome = cancel(*positional, **named)
            began.set()
            if not let_go.wait(15):
                raise RuntimeError('synthetic cancel publication timeout')
            return outcome

        with patch.object(self.execution, 'cancel', side_effect=stalled):
            invoker = asyncio.create_task(
                jobs.cancel(
                    self.owner,
                    self.row['operation_id'],
                    expected_generation=db_row['generation'],
                    event_key='owner-cancel-blocked-role',
                )
            )
            closer = None
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 15))
                invoker.cancel()
                await asyncio.sleep(0.02)
                invoker.cancel()
                closer = asyncio.create_task(jobs.close())
                await asyncio.sleep(0.02)
                self.assertFalse(closer.done())
            finally:
                let_go.set()
                await asyncio.gather(invoker, return_exceptions=True)
                if closer is not None:
                    await closer
                else:
                    await jobs.close()
        self.assertTrue(self.closed.is_set())
        self.assertFalse(self.execution.workspace._paths(self.row['operation_id'], 1)[0].exists())

    async def test_committed_reservation_read_failure_may_not_leave_an_unclaimed_call(self):
        jobs = self.controller()
        fetch, reads = self.execution.get, []

        def fail_once(*positional, **named):
            if not reads:
                reads.append(True)
                raise OSError('synthetic read after committed reservation')
            return fetch(*positional, **named)

        with patch.object(self.execution, 'get', side_effect=fail_once):
            with self.assertRaises(OSError):
                await self.start(jobs)
        await jobs.close()
        outcome = fetch(self.owner, self.row['operation_id'])
        self.assertEqual(outcome['status'], 'not_run')
        self.assertEqual(
            self.execution.ledger.get(outcome['attempts'][-1]['call_id'])['status'], 'refunded'
        )

    async def test_failed_precheck_during_wind_down_is_not_a_committed_teardown_failure(self):
        jobs = self.controller()
        began, let_go = threading.Event(), threading.Event()

        def unsupported(*positional, **named):
            began.set()
            if not let_go.wait(15):
                raise RuntimeError('synthetic unsupported preflight timeout')
            raise ValueError('operation_native_unavailable')

        with patch.object(self.execution, 'reserve', side_effect=unsupported):
            invoker = asyncio.create_task(self.start(jobs))
            closer = None
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 15))
                closer = asyncio.create_task(jobs.close())
                await asyncio.sleep(0.02)
                self.assertFalse(closer.done())
            finally:
                let_go.set()
                vals = await asyncio.gather(invoker, return_exceptions=True)
                if closer is not None:
                    self.assertTrue(await closer)
                else:
                    await jobs.close()
        self.assertIsInstance(vals[0], ValueError)
        self.assertEqual(self.execution.get(self.owner, self.row['operation_id'])['attempts'], [])

    async def test_one_actual_native_transient_reattempt_retains_both_calls_and_usage(self):
        jobs = self.controller()
        self.native_statuses = [503, None]
        try:
            with patch.object(
                ClaudeOperationAdapter,
                'verify',
                return_value={'supported': True, 'capability_hash': 'c' * 64},
            ):
                await self.start(jobs)
                outcome = await jobs.join(self.owner, self.row['operation_id'])
            self.assertEqual((outcome['status'], outcome['attempt']), ('completed', 2))
            self.assertEqual(self.native_queries, 2)
            initial, next_one = [
                self.execution.ledger.get(entry['call_id']) for entry in outcome['attempts']
            ]
            self.assertEqual((initial['status'], next_one['status']), ('interrupted', 'ok'))
            self.assertTrue(
                all(
                    invocation['engine_at'] is not None and invocation['counted'] == 1
                    for invocation in (initial, next_one)
                )
            )
            self.assertEqual(outcome['result']['usage']['attempts'], 2)
            self.assertEqual(
                (outcome['result']['usage']['tokens_in'], outcome['result']['usage']['tokens_out']),
                (14, 6),
            )
        finally:
            await jobs.close()

    async def test_recurring_native_transient_error_stops_at_two_genuine_attempts(self):
        jobs = self.controller()
        self.native_statuses = [503, 503]
        try:
            with patch.object(
                ClaudeOperationAdapter,
                'verify',
                return_value={'supported': True, 'capability_hash': 'c' * 64},
            ):
                await self.start(jobs)
                outcome = await jobs.join(self.owner, self.row['operation_id'])
            self.assertEqual((outcome['status'], outcome['attempt']), ('interrupted', 2))
            self.assertEqual(self.native_queries, 2)
            self.assertEqual(len(outcome['attempts']), 2)
        finally:
            await jobs.close()

    async def test_artifact_json_may_not_request_an_automatic_infrastructure_reattempt(self):
        jobs = self.controller()
        self.body = '{"type":"error","status_code":503,"retryable":true}'
        try:
            await self.start(jobs)
            outcome = await jobs.join(self.owner, self.row['operation_id'])
            self.assertEqual((outcome['status'], outcome['attempt']), ('completed', 1))
            self.assertEqual(self.native_queries, 1)
        finally:
            await jobs.close()

    async def test_owner_abort_during_reattempt_precheck_may_not_be_revived(self):
        jobs = self.controller()
        self.native_statuses = [503, None]
        fenced = []

        def verify():
            if getattr(self, 'native_queries', 0) == 1:
                db_row = self.execution.get(self.owner, self.row['operation_id'])
                fenced.append(
                    self.execution.cancel(
                        self.owner,
                        db_row['operation_id'],
                        expected_generation=db_row['generation'],
                        event_key='owner-cancel-retry-preflight',
                    )
                )
            return {'supported': True, 'capability_hash': 'c' * 64}

        try:
            with patch.object(ClaudeOperationAdapter, 'verify', side_effect=verify):
                await jobs.start(
                    self.owner,
                    self.row['operation_id'],
                    expected_generation=1,
                    event_key='owner-start-role',
                )
                outcome = await jobs.join(self.owner, self.row['operation_id'])
            self.assertEqual(len(fenced), 1)
            self.assertEqual((outcome['status'], outcome['attempt']), ('cancelled', 1))
            self.assertEqual(self.native_queries, 1)
        finally:
            await jobs.close()

    async def test_wind_down_owns_committed_reattempt_reservation_before_second_claim(self):
        jobs = self.controller()
        self.native_statuses = [503, None]
        began, let_go = threading.Event(), threading.Event()
        retry = self.execution.retry

        def stalled(*positional, **named):
            outcome = retry(*positional, **named)
            began.set()
            if not let_go.wait(15):
                raise RuntimeError('synthetic retry handoff timeout')
            return outcome

        with (
            patch.object(self.execution, 'retry', side_effect=stalled),
            patch.object(
                ClaudeOperationAdapter,
                'verify',
                return_value={'supported': True, 'capability_hash': 'c' * 64},
            ),
        ):
            await jobs.start(
                self.owner,
                self.row['operation_id'],
                expected_generation=1,
                event_key='owner-start-role',
            )
            closer = None
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 15))
                closer = asyncio.create_task(jobs.close())
                await asyncio.sleep(0.05)
                closer.cancel()
                await asyncio.sleep(0.02)
                closer.cancel()
                self.assertFalse(closer.done())
            finally:
                let_go.set()
                if closer is not None:
                    await asyncio.gather(closer, return_exceptions=True)
                else:
                    await jobs.close()
        db_row = self.execution.get(self.owner, self.row['operation_id'])
        self.assertEqual((db_row['status'], db_row['attempt']), ('not_run', 2))
        self.assertEqual(self.native_queries, 1)
        invocations = [self.execution.ledger.get(entry['call_id']) for entry in db_row['attempts']]
        self.assertEqual(
            [invocation['status'] for invocation in invocations], ['interrupted', 'refunded']
        )


if __name__ == '__main__':
    unittest.main()
