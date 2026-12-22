"""Admitting a trial and reserving an operation both pin the live grant before native checks.

The admission SQL and the source checks are real. Only the verifier is replaced, so no
CLI or model is ever started. Replaying an earlier admission must be served from history
and must not probe the native side again.
"""

from _paths import ROOT, SERVER  # noqa: F401

from contextlib import closing
from unittest.mock import patch
import unittest

from improvement_operation_adapter import ClaudeOperationAdapter
from improvement_claude import ClaudeTrialAdapter
import improvement_store
import test_improvement_operation_execution as operation_fixture
import test_improvement_trial_admission as trial_fixture

FAKE_CAPABILITY = {'supported': True, 'capability_hash': 'c' * 64}


class _BoundAuthorityProbe:
    """Shared flow: swap in a verify() that inspects the authority bound to the adapter.

    A concrete class provides ``base`` (the borrowed fixture case), ``adapter_class``,
    ``bind_failure``, ``revoke_event``, plus the hooks ``boundary_of``, ``admit``,
    ``verified``, ``revoked_refusal``, ``assert_first_admission`` and
    ``assert_nothing_reserved``.
    """

    def probing_verifier(self, revoke):
        bound_scopes = []

        def verify(adapter):
            boundary = self.boundary_of(adapter)
            self.assertIsNotNone(boundary, self.bind_failure)
            self.assertIs(boundary.assets, self.base.assets)
            self.assertIs(boundary.principal, self.base.owner)
            self.assert_nothing_reserved()
            self.assert_still_allowed(boundary)
            if revoke:
                owner = self.base.owner
                self.base.assets.set_policy(
                    owner, 'off', expected_version=0, event_key=self.revoke_event
                )
            # The pinned snapshot still says 'allow'; admission notices the revocation
            # only when it reads the policy again afterwards.
            self.assert_still_allowed(boundary)
            bound_scopes.append(boundary.scope_hash)
            return self.verified()

        return verify, bound_scopes

    def assert_still_allowed(self, boundary):
        store = self.base.store
        with store._Tx(store) as tx:
            self.assertEqual(boundary.current(tx, None), 'allow')

    def check(self, *, revoke=False):
        verify, bound_scopes = self.probing_verifier(revoke)
        with patch.object(self.adapter_class, 'verify', verify):
            if revoke:
                with self.revoked_refusal():
                    self.admit()
                self.assert_nothing_reserved()
                return bound_scopes

            first = self.admit()
            self.assert_first_admission(first)
            no_probe = AssertionError('historical replay probed')
            with patch.object(self.adapter_class, 'verify', side_effect=no_probe):
                self.assertEqual(self.admit(), first)
        return bound_scopes


class TrialAdmissionAuthorityTests(_BoundAuthorityProbe, unittest.TestCase):
    adapter_class = ClaudeTrialAdapter
    bind_failure = 'actual owner admission must bind before native verification'
    revoke_event = 'native-admission-revoke'

    def setUp(self):
        self.base = trial_fixture.AdmissionTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        # The borrowed fixture patches verify() on its own; this file needs its own probe.
        self.base.verify_patch.stop()

    def boundary_of(self, adapter):
        return adapter._native_boundary

    def admit(self):
        return self.base.admit()

    def verified(self):
        return self.base.verified

    def revoked_refusal(self):
        return self.assertRaisesRegex(ValueError, 'trial_native_unavailable')

    def assert_first_admission(self, admitted):
        self.assertEqual(self.base.count('agent_calls'), 1)

    def assert_nothing_reserved(self):
        self.base.assert_no_admission()

    def test_actual_account_owner_admission_binds_fresh_authority_before_reservation_and_replay_stays_historical(
        self,
    ):
        self.assertEqual(len(self.check()), 1)

    def test_policy_revocation_between_preflight_image_decisions_cannot_reserve_attempt_run_or_call(
        self,
    ):
        self.assertEqual(self.check(revoke=True), [])


class OperationAdmissionAuthorityTests(_BoundAuthorityProbe, unittest.TestCase):
    adapter_class = ClaudeOperationAdapter
    bind_failure = 'actual operation reserve must bind before native verification'
    revoke_event = 'native-operation-revoke'

    def setUp(self):
        self.base = operation_fixture.OperationExecutionTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.execution = self.base.execution()

    def boundary_of(self, adapter):
        return adapter._native._native_boundary

    def admit(self, generation=1):
        return self.execution.reserve(
            self.base.owner,
            self.base.operation['operation_id'],
            expected_generation=generation,
            event_key='native-operation-admission',
        )

    def verified(self):
        return FAKE_CAPABILITY

    def revoked_refusal(self):
        return self.assertRaises(PermissionError)

    def assert_first_admission(self, reserved):
        self.assertEqual(len(reserved['attempts']), 1)

    def assert_nothing_reserved(self):
        def rows_in(conn, table):
            return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

        with closing(self.base.store._conn()) as conn:
            self.assertEqual(rows_in(conn, 'improvement_operation_attempts'), 0)
            self.assertEqual(rows_in(conn, 'agent_calls'), 0)

    def test_actual_operation_reservation_binds_fresh_authority_before_attempt_and_call(self):
        reserved = self.check()
        self.assertEqual(len(reserved), 1)

    def test_policy_revocation_between_operation_preflight_images_cannot_reserve(self):
        reserved = self.check(revoke=True)
        self.assertEqual(reserved, [])

    def test_stale_operation_generation_refuses_before_any_native_preflight(self):
        probe_guard = AssertionError('stale generation probed native')
        with (
            patch.object(ClaudeOperationAdapter, 'verify', side_effect=probe_guard),
            self.assertRaisesRegex(improvement_store.ConflictError, 'operation_state_stale'),
        ):
            self.admit(generation=2)
        self.assert_nothing_reserved()


if __name__ == '__main__':
    unittest.main()
