"""Recovering an experiment only acts on trials actually linked to it.

An older trial of the same owner that is not linked must keep its journal and its
reservation, however broken or overdue they are.
"""

from _paths import ROOT, SERVER  # noqa: F401

import contextlib
import unittest
from unittest import mock

import test_improvement_experiment_service as service_fixture

EXPERIMENT_ID = 'association-experiment'
CORRUPT_JOURNAL = b'{"state":"corrupt"}'
LINKED_CALL_SQL = (
    'SELECT c.status,c.engine_at FROM agent_calls c JOIN improvement_trial_attempts a '
    'ON a.call_id=c.id WHERE a.trial_id=?'
)


def _clock_at(moment):
    return mock.patch('improvement_trials.time.time', return_value=moment)


class ExperimentRecoveryScopeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # The service fixture's setup runs on this very test, so the cleanups it adds belong
        # to a real async runner and not to a test case that was never started.
        await service_fixture.ExperimentServiceTests.asyncSetUp(self)
        self.trials = self.service.trials

    def unlinked_trial_id(self):
        """The trial the underlying fixture admitted; no experiment links to it."""
        return self.h.h.h.admitted.trial_id

    async def recover(self, event_key):
        return await self.service.recover(self.owner, EXPERIMENT_ID, event_key=event_key)

    async def stop_then_recover(self, event_key, *, now=None):
        """Record the owner's stop, then run recovery, at ``now`` if a moment is given."""
        self.plans.records.begin_stop(
            self.owner,
            EXPERIMENT_ID,
            kind='cancelled',
            reason='owner_requested',
            expected_generation=self.h.frozen['generation'],
            event_key='stop-before-scoped-recovery',
        )
        clock = contextlib.nullcontext() if now is None else _clock_at(now)
        with clock:
            return await self.recover(event_key)

    def status_of(self, trial_id):
        return self.trials.get(self.owner, trial_id)['status']

    async def test_unlinked_damaged_terminal_journal_cannot_block_experiment_closure(self):
        trial_id = self.unlinked_trial_id()
        generation = self.trials.get(self.owner, trial_id)['generation']
        self.trials.cancel(
            self.owner,
            trial_id,
            expected_generation=generation,
            event_key='cancel-old-unlinked-trial',
        )
        journal = self.trials.workspace._paths(trial_id, 1)[1]
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_bytes(CORRUPT_JOURNAL)

        recovered = await self.stop_then_recover('recover-empty-with-old-corrupt-journal')
        self.assertEqual(recovered['current']['phase'], 'cancelled')
        # The trial belongs to no experiment here, so its broken journal stays as it was.
        self.assertEqual(journal.read_bytes(), CORRUPT_JOURNAL)

    async def test_empty_experiment_recovery_does_not_settle_an_unlinked_lapsed_reservation(self):
        trial_id = self.unlinked_trial_id()
        deadline = self.trials.get(self.owner, trial_id)['request']['deadline_at']
        recovered = await self.stop_then_recover(
            'recover-empty-not-unlinked-reservation', now=deadline + 1
        )
        self.assertEqual(recovered['current']['phase'], 'cancelled')
        self.assertEqual(self.status_of(trial_id), 'reserved')
        # Settling it is the job of the owner-wide trial recovery.
        self.assertEqual(self.trials.recover(self.owner, now=deadline + 2)['not_run'], 1)

    async def test_actual_linked_lapsed_attempt_run_is_settled_without_touching_unlinked_attempt_run(
        self,
    ):
        linked = self.h.reserve()
        unlinked_id = self.unlinked_trial_id()
        unlinked = self.trials.get(self.owner, unlinked_id)
        deadlines = (linked['request']['deadline_at'], unlinked['request']['deadline_at'])
        with _clock_at(max(deadlines) + 1):
            recovered = await self.recover('recover-only-actual-linked-expired')

        self.assertEqual(recovered['current']['phase'], 'probing')
        self.assertEqual(self.status_of(linked['trial_id']), 'not_run')
        self.assertEqual(self.status_of(unlinked_id), 'reserved')
        with contextlib.closing(self.assets.store._conn()) as db:
            call = db.execute(LINKED_CALL_SQL, (linked['trial_id'],)).fetchone()
        self.assertEqual(call['status'], 'refunded')
        self.assertIsNone(call['engine_at'])


if __name__ == '__main__':
    unittest.main()
