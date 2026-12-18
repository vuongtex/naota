"""Crash recovery scoped to a role keeps fresh and live owners and the audit rows intact."""

from _paths import ROOT, SERVER  # noqa: F401

import importlib.util
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import test_improvement_operation_execution as fixtures_mod


class OperationRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures_mod.OperationExecutionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.execution, self.owner = self.f.execution(), self.f.owner

    def recovery(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_recovery'),
            'Actual role crash recovery is absent',
        )
        from improvement_operation_recovery import OperationRecovery

        return OperationRecovery(self.execution)

    def test_expired_prepared_crash_refunds_and_cleans_without_live_source_or_native_query(self):
        db_row, secret, ticket = self.f.prepared(self.execution)
        recovery = self.recovery()
        self.f.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='off-before-crash-recovery'
        )
        with patch.object(
            self.f.f.host,
            '_snapshot_observe',
            side_effect=AssertionError('Recovery observed live sources'),
        ):
            outcome = recovery.recover(self.owner, db_row['operation_id'], now=time.time() + 600)
        self.assertEqual((outcome['recovered'], outcome['cleaned']), (1, 1))
        self.assertFalse(Path(ticket['path']).exists())
        present = self.execution.get(self.owner, db_row['operation_id'])
        self.assertEqual(present['status'], 'not_run')
        self.assertEqual(
            self.execution.ledger.get(present['attempts'][-1]['call_id'])['status'], 'refunded'
        )

    def test_live_lock_blocks_expired_recovery_until_actual_lifetime_closes(self):
        db_row, secret, ticket = self.f.prepared(self.execution)
        recovery = self.recovery()
        ttl = self.execution.workspace.acquire_execution(
            self.owner.brain_id, db_row['operation_id'], 1
        )
        try:
            outcome = recovery.recover(self.owner, db_row['operation_id'], now=time.time() + 600)
            self.assertEqual(outcome['busy'], 1)
            self.assertEqual(
                self.execution.get(self.owner, db_row['operation_id'])['status'], 'prepared'
            )
            self.assertTrue(Path(ticket['path']).exists())
        finally:
            self.execution.workspace.release_execution(ttl)
        self.assertEqual(
            recovery.recover(self.owner, db_row['operation_id'], now=time.time() + 600)['cleaned'],
            1,
        )

    def test_terminal_database_does_not_allow_live_workspace_teardown(self):
        db_row, secret, ticket = self.f.prepared(self.execution)
        recovery = self.recovery()
        ttl = self.execution.workspace.acquire_execution(
            self.owner.brain_id, db_row['operation_id'], 1
        )
        try:
            self.execution.cancel(
                self.owner,
                db_row['operation_id'],
                expected_generation=db_row['generation'],
                event_key='cancel-during-live-owner',
            )
            outcome = recovery.recover(self.owner, db_row['operation_id'], now=time.time() + 600)
            self.assertEqual(outcome['busy'], 1)
            self.assertTrue(Path(ticket['path']).exists())
        finally:
            self.execution.workspace.release_execution(ttl)
        self.assertEqual(recovery.recover(self.owner, db_row['operation_id'])['cleaned'], 1)

    def test_fresh_alien_lease_is_not_stolen_and_marked_crash_is_counted(self):
        db_row, secret, ticket = self.f.prepared(self.execution)
        recovery = self.recovery()
        self.assertEqual(recovery.recover(self.owner, db_row['operation_id'])['fresh'], 1)
        self.assertEqual(
            self.execution.get(self.owner, db_row['operation_id'])['status'], 'prepared'
        )
        db_row = self.execution.start_engine(
            self.owner,
            db_row['operation_id'],
            expected_generation=db_row['generation'],
            lease_token=secret,
        )
        self.assertEqual(
            recovery.recover(self.owner, db_row['operation_id'], now=time.time() + 600)[
                'recovered'
            ],
            1,
        )
        present = self.execution.get(self.owner, db_row['operation_id'])
        self.assertEqual(present['status'], 'interrupted')
        invocation = self.execution.ledger.get(present['attempts'][-1]['call_id'])
        self.assertEqual((invocation['status'], invocation['counted']), ('interrupted', 1))


if __name__ == '__main__':
    unittest.main()
