"""Who owns an experiment's stop and its dispatch, checked against the real service.

No production native run is started. ``ExperimentServiceTests.asyncSetUp``, ``blocked`` and
``current`` are borrowed by other test classes, so they only use attributes that
``asyncSetUp`` itself creates.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import contextlib
import functools
import importlib.util
import subprocess
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import improvement_store as IM
from improvement_trial_service import OwnerTrialService
import test_improvement_experiment_lineage as fixtures

# Captured at import time, before any test patches them, so the ACL filter can still reach the
# genuine functions.
GENUINE_SUBPROCESS = {'run': subprocess.run, 'Popen': subprocess.Popen}
ACL_TOOLS = {'whoami', 'whoami.exe', 'icacls', 'icacls.exe'}

EXPERIMENT_ID = 'association-experiment'
SUPPORTED = {'supported': True, 'capability_hash': 'd' * 64}
FINISH_EVENTS = "SELECT COUNT(*) FROM improvement_events WHERE operation='experiment_finish_stop'"
RESERVED_CALL = (
    'SELECT c.status,c.engine_at FROM agent_calls c '
    'JOIN improvement_trial_attempts a ON a.call_id=c.id WHERE a.trial_id=?'
)

# The service module may be missing on an older tree; asyncSetUp then reports it plainly.
ExperimentService = (
    importlib.import_module('improvement_experiment_service').ExperimentService
    if importlib.util.find_spec('improvement_experiment_service')
    else None
)


def _acl_only(genuine, command, *args, **kwargs):
    """Let only the disposable workspace ACL helpers really run."""
    if Path(command[0]).name.lower() not in ACL_TOOLS:
        raise AssertionError('Only disposable workspace ACL metadata commands are permitted')
    return genuine(command, *args, **kwargs)


def failing_event(real_event, operation_name, message):
    """Stand in for ``_event`` and raise OSError for a single operation."""

    def event(connection, principal, key, operation, payload, result):
        if operation != operation_name:
            return real_event(connection, principal, key, operation, payload, result)
        raise OSError(message)

    return event


def raise_permission(message):
    def raiser(*args, **kwargs):
        raise PermissionError(message)

    return raiser


class Gate:
    """A patched call reports that it arrived, then stays parked until the test opens the gate."""

    def __init__(self):
        self.arrived = threading.Event()
        self.opened = threading.Event()

    def park(self, timeout_message):
        self.arrived.set()
        if not self.opened.wait(10):
            raise AssertionError(timeout_message)

    def before(self, then, timeout_message):
        """Park first, then hand over to ``then`` (which may raise)."""

        def call(*args, **kwargs):
            self.park(timeout_message)
            return then(*args, **kwargs)

        return call

    def open(self):
        self.opened.set()

    async def reached(self, case):
        case.assertTrue(await asyncio.to_thread(self.arrived.wait, 10))


@contextlib.asynccontextmanager
async def opened_on_exit(gate, pending):
    """Whatever happens inside, open the gate and let every task in ``pending`` settle."""
    try:
        yield
    finally:
        gate.open()
        await asyncio.gather(*pending, return_exceptions=True)


class ExperimentServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.h = fixtures.LineageTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        for name, genuine in GENUINE_SUBPROCESS.items():
            filtered = functools.partial(_acl_only, genuine)
            self.enterContext(patch(f'subprocess.{name}', side_effect=filtered))
        self.owner = self.h.owner
        self.assets = self.h.assets
        self.plans = self.h.h.plans()
        self.trial_service = OwnerTrialService(self.plans.host)
        self.addAsyncCleanup(self.trial_service.close)
        self.assertIsNotNone(ExperimentService, 'Concrete experiment lifetime service is absent')
        self.service = ExperimentService(self.plans, self.trial_service)
        self.addAsyncCleanup(self.service.close)

    def generation_or_frozen(self, generation):
        return self.h.frozen['generation'] if generation is None else generation

    async def cancel(self, key='owner-stop', generation=None):
        return await self.service.cancel(
            self.owner,
            EXPERIMENT_ID,
            expected_generation=self.generation_or_frozen(generation),
            event_key=key,
        )

    def current(self):
        return self.plans.records.get(self.owner, EXPERIMENT_ID)

    def phase(self):
        return self.current()['phase']

    def blocked(self):
        blocker = {'code': 'runtime_unavailable', 'fingerprint': '0' * 64}
        return self.plans.records.block(
            self.owner,
            EXPERIMENT_ID,
            blocker,
            expected_generation=self.h.frozen['generation'],
            event_key='host-recorded-runtime-blocker',
        )

    def stored_row(self, sql, params=()):
        with contextlib.closing(self.assets.store._conn()) as db:
            return db.execute(sql, params).fetchone()

    def next_slot_method(self):
        next_slot = getattr(self.service, 'next', None)
        self.assertTrue(callable(next_slot), 'Host-selected next-slot operation is absent')
        return next_slot

    def request_next(self, next_slot, event_key, generation=None):
        return next_slot(
            self.owner,
            EXPERIMENT_ID,
            self.h.comparison['id'],
            expected_generation=self.generation_or_frozen(generation),
            event_key=event_key,
        )

    async def recover(self, event_key):
        return await self.service.recover(self.owner, EXPERIMENT_ID, event_key=event_key)

    async def wait_until_stopping(self):
        for _ in range(200):
            if self.phase() == 'stopping':
                break
            await asyncio.sleep(0.005)
        self.assertEqual(self.phase(), 'stopping')

    def without_source_observation(self, message):
        refusal = AssertionError(message)
        return patch.object(self.plans.host, '_snapshot_observe', side_effect=refusal)

    async def test_empty_experiment_finishes_and_replay_keeps_initial_acknowledgment(self):
        # Task and trial stores are the very objects the trial service holds.
        self.assertIs(self.service.tasks, self.trial_service.tasks)
        self.assertIs(self.service.trials, self.trial_service.trials)
        stop = await self.cancel()
        ack, now = stop['acknowledgment'], stop['current']
        self.assertEqual(ack['phase'], 'stopping')
        self.assertEqual(now['phase'], 'cancelled')
        self.assertEqual(now['generation'], ack['generation'] + 1)
        self.assertEqual(await self.cancel(), stop)
        self.assertEqual(self.stored_row(FINISH_EVENTS)[0], 1)

    async def test_foreign_live_brain_lock_retains_capacity_until_explicit_recovery(self):
        workspace = self.service.trials.workspace
        lock = workspace.acquire_execution(self.owner.brain_id, 'foreign-runner', 1)
        try:
            stop = await self.cancel()
            self.assertEqual(stop['current']['phase'], 'stopping')
            self.assertEqual(self.phase(), 'stopping')
        finally:
            workspace.release_execution(lock)

        dispatch_refused = AssertionError('Recovery must not dispatch')
        with patch.object(self.service.tasks, 'start', side_effect=dispatch_refused):
            recovered = await self.recover('recover-stopping')
        self.assertEqual(recovered['current']['phase'], 'cancelled')
        again = await self.cancel()
        self.assertEqual(again['acknowledgment'], stop['acknowledgment'])
        self.assertEqual(again['current']['phase'], 'cancelled')

    async def test_actual_linked_reservation_is_cancelled_and_settled_before_finish(self):
        trial_id = self.h.reserve()['trial_id']
        with self.without_source_observation('Stop cannot observe source'):
            stop = await self.cancel()
        self.assertEqual(stop['current']['phase'], 'cancelled')
        self.assertEqual(self.service.trials.get(self.owner, trial_id)['status'], 'cancelled')
        call = self.stored_row(RESERVED_CALL, (trial_id,))
        # The engine never got going, which is why the reserved call is refunded.
        self.assertIsNone(call['engine_at'])
        self.assertEqual(call['status'], 'refunded')

    async def test_off_and_revoked_context_do_not_prevent_retain_base_closure(self):
        selected = self.plans.select(
            self.owner,
            EXPERIMENT_ID,
            'keep_base',
            ordinal=None,
            expected_generation=self.h.frozen['generation'],
            event_key='select-base-before-off',
        )
        self.plans.host.revoke(
            self.owner, EXPERIMENT_ID, expected_generation=1, event_key='revoke-before-closure'
        )
        self.assets.set_policy(
            self.owner,
            'off',
            expected_version=self.h.value['policy_version'],
            event_key='off-before-closure',
        )
        with self.without_source_observation('Recovery cannot observe source'):
            finished = await self.recover('finish-keep-base')
        self.assertEqual(finished['current']['phase'], 'completed')
        self.assertEqual(finished['current']['generation'], selected['generation'] + 1)

    async def test_failure_after_tidy_does_not_release_capacity_and_recovery_retries(self):
        self.h.reserve()
        broken = failing_event(
            self.assets._event, 'experiment_finish_stop', 'Synthetic final transaction failure'
        )
        with patch.object(self.assets, '_event', side_effect=broken), self.assertRaises(OSError):
            await self.cancel()
        self.assertEqual(self.phase(), 'stopping')
        retried = await self.recover('retry-after-final-cas-failure')
        self.assertEqual(retried['current']['phase'], 'cancelled')

    async def test_repeated_http_cancellation_waits_for_actual_finish_work(self):
        self.h.reserve()
        gate = Gate()
        workspace = self.service.trials.workspace
        genuine_cleanup = workspace.cleanup_proven

        def cleanup_then_park(*args):
            outcome = genuine_cleanup(*args)
            gate.park('Technical cleanup was not released')
            return outcome

        with patch.object(workspace, 'cleanup_proven', side_effect=cleanup_then_park):
            stopping = asyncio.create_task(self.cancel())
            async with opened_on_exit(gate, [stopping]):
                await gate.reached(self)
                # Two HTTP-style cancellations in a row still leave the finish work running.
                stopping.cancel()
                stopping.cancel()
                await asyncio.sleep(0.02)
                self.assertFalse(stopping.done())
                self.assertEqual(self.phase(), 'stopping')
                gate.open()
                with self.assertRaises(asyncio.CancelledError):
                    await stopping
        self.assertEqual(self.phase(), 'cancelled')

    async def test_foreign_brain_and_stale_generation_cannot_abort(self):
        stranger = self.h.h.f.other
        with self.assertRaises(PermissionError):
            await self.service.cancel(
                stranger, EXPERIMENT_ID, expected_generation=3, event_key='foreign-stop'
            )
        with self.assertRaises(IM.ConflictError):
            await self.cancel(generation=1)
        self.assertEqual(self.phase(), 'probing')

    async def test_next_chooses_position_zero_without_caller_cell_selection(self):
        next_slot = self.next_slot_method()
        positions = []

        def note_position(principal, experiment_id, comparison_id, position, **kwargs):
            positions.append(position)
            raise PermissionError('Technical scheduler boundary observed')

        with patch.object(self.service.admission, 'admit', side_effect=note_position):
            with self.assertRaises(PermissionError):
                await self.request_next(next_slot, 'next-first-frozen-cell')
        self.assertEqual(positions, [0])

    async def test_next_stale_or_gapped_history_rejects_before_private_admission(self):
        next_slot = self.next_slot_method()

        def admission_refused(message):
            refusal = AssertionError(message)
            return patch.object(self.service.admission, 'admit', side_effect=refusal)

        with admission_refused('Stale next cannot decrypt or probe'):
            with self.assertRaises(IM.ConflictError):
                await self.request_next(next_slot, 'stale-next-before-preflight', generation=1)

        # A reserved trial that never finished is a gap next may not jump over.
        trial_id = self.h.reserve()['trial_id']
        with admission_refused('Pending/gapped next cannot admit'):
            with self.assertRaises(IM.ConflictError):
                await self.request_next(next_slot, 'pending-next-before-preflight')
        self.assertEqual(self.service.trials.get(self.owner, trial_id)['status'], 'reserved')

    async def test_next_pending_preflight_is_owned_through_http_cancellation_and_shutdown(self):
        next_slot = self.next_slot_method()
        gate = Gate()
        parked = gate.before(
            raise_permission('Technical unavailable candidate'),
            'Technical preflight was not released',
        )

        with patch.object(self.service.admission, 'admit', side_effect=parked):
            pending = asyncio.create_task(self.request_next(next_slot, 'next-owned-preflight'))
            async with opened_on_exit(gate, [pending]):
                await gate.reached(self)
                pending.cancel()
                pending.cancel()
                shutdown = asyncio.create_task(self.service.close())
                await asyncio.sleep(0.02)
                # While preflight is parked, neither the request nor the shutdown can finish.
                self.assertFalse(pending.done())
                self.assertFalse(shutdown.done())
                gate.open()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
                await shutdown

    async def test_resume_account_owner_signal_and_metadata_transition_commit_atomically(self):
        from improvement_claude import ClaudeTrialAdapter

        held = self.blocked()
        broken = failing_event(
            self.assets._event, 'experiment_owner_resume', 'Synthetic owner resume event failure'
        )
        with (
            patch.object(ClaudeTrialAdapter, 'verify', return_value=SUPPORTED),
            patch.object(self.assets, '_event', side_effect=broken),
            self.assertRaises(OSError),
        ):
            await self.service.resume(
                self.owner,
                EXPERIMENT_ID,
                expected_generation=held['generation'],
                event_key='resume-atomic-owner-event',
            )
        # The phase change is undone together with the failed event.
        self.assertEqual(self.phase(), 'blocked')
        self.assertEqual(self.current()['generation'], held['generation'])

    async def test_resume_rechecks_actual_pins_and_replays_cold_after_halt(self):
        from improvement_claude import ClaudeTrialAdapter

        held = self.blocked()
        resume_once = functools.partial(
            self.service.resume,
            self.owner,
            EXPERIMENT_ID,
            expected_generation=held['generation'],
            event_key='owner-runtime-resume',
        )
        with patch.object(ClaudeTrialAdapter, 'verify', return_value=SUPPORTED):
            resumed = await resume_once()
        self.assertEqual(resumed['phase'], 'probing')
        await self.cancel(generation=resumed['generation'])

        # Once stopped, repeating the same resume is answered from history with no probe or read.
        no_probe = AssertionError('Replay cannot probe')
        no_decrypt = AssertionError('Replay cannot decrypt')
        with (
            patch.object(ClaudeTrialAdapter, 'verify', side_effect=no_probe),
            patch.object(self.assets.blobs, 'read', side_effect=no_decrypt),
        ):
            self.assertEqual(await resume_once(), resumed)

    async def test_halt_fence_joins_pending_next_before_releasing_capacity(self):
        gate = Gate()
        parked = gate.before(
            raise_permission('Stopped technical preflight'),
            'Technical admission ownership was not released',
        )

        with patch.object(self.service.admission, 'admit', side_effect=parked):
            next_call = self.request_next(self.service.next, 'next-preflight-before-stop')
            pending_next = asyncio.create_task(next_call)
            async with opened_on_exit(gate, [pending_next]):
                await gate.reached(self)
                stopping = asyncio.create_task(self.cancel())
                await self.wait_until_stopping()
                self.assertFalse(stopping.done())
                gate.open()
                with self.assertRaises(PermissionError):
                    await pending_next
                self.assertEqual((await stopping)['current']['phase'], 'cancelled')

    async def test_halt_joins_an_owned_synchronous_report_before_releasing_experiment(self):
        from improvement_comparison_results import ComparisonResults

        gate = Gate()
        finish_reached = threading.Event()
        genuine_finish = self.service._finish_stop

        def note_finish(*args):
            finish_reached.set()
            return genuine_finish(*args)

        parked_create = gate.before(
            ComparisonResults.create, 'Comparison report thread was not released'
        )
        report_body = {
            'comparison_id': self.h.comparison['id'],
            'expected_generation': self.h.frozen['generation'],
            'event_key': 'report-thread-before-experiment-stop',
        }

        with (
            patch.object(ComparisonResults, 'create', new=parked_create),
            patch.object(self.service, '_finish_stop', side_effect=note_finish),
        ):
            report = asyncio.create_task(
                self.service.control(self.owner, EXPERIMENT_ID, 'report', report_body)
            )
            pending = [report]
            async with opened_on_exit(gate, pending):
                await gate.reached(self)
                stopping = asyncio.create_task(self.cancel())
                pending.append(stopping)
                await self.wait_until_stopping()
                self.assertFalse(
                    await asyncio.to_thread(finish_reached.wait, 2),
                    'Stop reached the final cleanup/CAS before the owned report thread settled',
                )
                self.assertFalse(
                    stopping.done(),
                    'Stop released capacity before the owned report thread settled',
                )
                gate.open()
                with self.assertRaises((IM.ConflictError, PermissionError)):
                    await report
                self.assertEqual((await stopping)['current']['phase'], 'cancelled')


if __name__ == '__main__':
    unittest.main()
