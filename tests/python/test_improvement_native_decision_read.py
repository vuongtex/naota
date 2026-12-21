"""Looking up an earlier image decision reads only its stored SQLite row and sealed blob.

The live grant may have moved on in the meantime. The lookup must ignore it entirely and
must not write a single byte.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import unittest
from contextlib import closing
from unittest.mock import patch

import test_improvement_native_decision_store as store_fixture
import improvement_store
from improvement_blobs import AssetUnavailable

FOREIGN_SCOPE = '8' * 64
TAMPER_ERRORS = (ValueError, improvement_store.ConflictError, AssetUnavailable)


def refuse_blob_write(*_args, **_kwargs):
    raise AssertionError('read wrote blob')


class DecisionReadTests(unittest.TestCase):
    # Reuse the store tests' scratch store, owner and decision helpers one attribute at a
    # time. Inheriting from that class would run every store test again in this file.
    _store_tests = store_fixture.DecisionStoreTests
    setUp = _store_tests.setUp
    current = _store_tests.current
    persist = _store_tests.persist
    rows = _store_tests.rows
    record = _store_tests.record

    def read_back(self, principal=None, observation=None, **kwargs):
        if principal is None:
            principal = self.owner
        if observation is None:
            observation = store_fixture.joined()
        scope = kwargs.pop('scope_hash', self.scope)
        return self.decisions.read(principal, observation, scope_hash=scope, **kwargs)

    def test_actual_historical_read_is_cold_after_policy_change_and_writes_nothing(self):
        stored = self.persist()
        self.store.set_policy(self.owner, 'off', expected_version=0, event_key='policy-change-1')
        rows_at_start = self.rows()

        with patch.object(self.blobs, 'write', side_effect=refuse_blob_write):
            with closing(self.rs._conn()) as conn:
                via_connection = self.read_back(connection=conn)
            self.assertEqual(via_connection, stored)
            # Editing what one read returned cannot affect what the next read returns.
            via_connection['decision'] = 'deny'
            self.assertEqual(self.read_back(), stored)

        self.assertEqual(self.rows(), rows_at_start)
        self.assertEqual(len(self.calls), 2, 'historical read must not call live authority')

    def test_absent_foreign_scope_modified_join_and_deleted_ciphertext_refuse(self):
        # No decision has been stored at this point.
        with self.assertRaises(PermissionError):
            self.read_back()

        self.persist()
        with self.assertRaises(PermissionError):
            self.read_back(scope_hash=FOREIGN_SCOPE)

        altered = store_fixture.joined()
        altered['native_pid'] = 999
        altered['image']['native_pid'] = 999
        with self.assertRaises(TAMPER_ERRORS):
            self.read_back(observation=altered)

        sealed_blob = self.record()['blob_hashes'][0]
        self.blobs._path('brain-a', sealed_blob).unlink()
        with self.assertRaises(AssetUnavailable):
            self.read_back()

    def test_denied_decision_stays_denied_and_reader_requires_account_owner(self):
        def always_deny(connection, value):
            return 'deny'

        denied = self.persist(current=always_deny)
        self.assertEqual(self.read_back(), denied)

        not_owner = store_fixture.fixture.RS.Principal('agent', 'agent', 'brain-a')
        with self.assertRaises(PermissionError):
            self.read_back(principal=not_owner)

    def test_attempt_scope_binds_complete_work_area_config_identity_and_capability(self):
        scope_of = store_fixture.decisions.attempt_scope
        receipt = {
            'trial_id': 'real-trial',
            'attempt': 1,
            'input_hash': 'a' * 64,
            'path': 'synthetic-path',
        }
        inputs = {
            'kind': 'trial',
            'brain_id': 'brain-a',
            'receipt': receipt,
            'config_pin': {'profile_hash': 'b' * 64},
            'capability_hash': 'c' * 64,
        }

        def scope_with(**changes):
            return scope_of(**{**inputs, **changes})

        expected = scope_of(**inputs)
        self.assertEqual(expected, scope_of(**copy.deepcopy(inputs)))

        # Each of these feeds the scope, so altering any one of them changes the hash.
        for change in (
            {'brain_id': 'brain-b'},
            {'capability_hash': 'd' * 64},
            {'config_pin': {'profile_hash': 'e' * 64}},
            {'receipt': receipt | {'path': 'other-workspace'}},
            {'receipt': receipt | {'attempt': 2}},
        ):
            self.assertNotEqual(expected, scope_with(**change))

        # Neither True nor 0 counts as a genuine attempt number.
        for not_an_attempt in (True, 0):
            with self.assertRaises(ValueError):
                scope_with(receipt=receipt | {'attempt': not_an_attempt})
        with self.assertRaises(ValueError):
            scope_with(kind='preflight')


if __name__ == '__main__':
    unittest.main()
