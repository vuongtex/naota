"""Late consent/source races over actual private host SQL/Fernet; no query."""

from _paths import ROOT, SERVER  # noqa: F401

import json
import time
import unittest
from unittest.mock import patch

import test_improvement_compose_permissions as permissions


class ComposePermissionRaceTests(unittest.TestCase):
    def setUp(self):
        self.f = permissions.ComposePermissionTests()
        self.f.setUp()
        self.addCleanup(
            lambda: self.assertTrue(self.f.doCleanups(), 'Actual fixture cleanup failed')
        )

    def test_revoke_inside_last_source_guard_refuses_active_and_rolls_back_its_control(self):
        handle = self.f
        stored = handle.authorize()
        actual = handle.service._fence
        modified = []

        def revoke(connection, principal, *args, **kwargs):
            outcome = actual(connection, principal, *args, **kwargs)
            connection.execute(
                "UPDATE improvement_compose_grants SET status='revoked',generation=2,revoked_at=? "
                'WHERE authorization_id=?',
                (time.time(), stored['authorization_id']),
            )
            modified.append(True)
            return outcome

        signals = handle.rows('improvement_events')
        with (
            patch.object(handle.service, '_fence', side_effect=revoke),
            self.assertRaises(permissions.DENIED),
            handle.store._Tx(handle.store) as connection,
        ):
            handle.service.current(connection, handle.owner, stored['authorization_id'])
        self.assertEqual(modified, [True])
        self.assertEqual(handle.service.get(handle.owner, stored['authorization_id']), stored)
        self.assertEqual(handle.rows('improvement_events'), signals)

    def test_source_drift_after_actual_encrypted_guard_write_cannot_publish_consent(self):
        handle = self.f
        actual = handle.assets.blobs.write
        protected = handle.f.host_files.protected
        initial = protected.read_bytes()
        modified = []

        def write(brain, raw):
            checksum = actual(brain, raw)
            value = json.loads(raw)
            if type(value) is dict and value.get('kind') == 'compose_permission_guard':
                protected.write_bytes(initial + b'\nLate owner protected-source control.\n')
                modified.append(checksum)
            return checksum

        try:
            with (
                patch.object(handle.assets.blobs, 'write', side_effect=write),
                self.assertRaises(permissions.DENIED),
            ):
                handle.authorize()
            self.assertEqual(len(modified), 1)
            self.assertEqual(handle.rows('improvement_compose_authorizations'), [])
            self.assertEqual(handle.rows('improvement_compose_grants'), [])
            self.assertEqual(handle.authorization_events(), [])
            self.assertEqual(len(handle.f.input_events()), 1)
            self.assertEqual(handle.rows('improvement_operations'), [])
        finally:
            protected.write_bytes(initial)

    def test_revoke_during_tail_policy_read_cannot_escape_the_last_sql_fence(self):
        handle = self.f
        stored = handle.authorize()
        capture, policy = handle.service._capture, handle.service.inputs.reports._policy
        captures, modified = [], []

        def late_capture(connection, principal, *args, **kwargs):
            captures.append(True)
            if len(captures) != 2:
                return capture(connection, principal, *args, **kwargs)

            def revoke(value):
                outcome = policy(value)
                if not modified:
                    connection.execute(
                        "UPDATE improvement_compose_grants SET status='revoked',generation=2,revoked_at=? "
                        'WHERE authorization_id=?',
                        (time.time(), stored['authorization_id']),
                    )
                    modified.append(True)
                return outcome

            with patch.object(handle.service.inputs.reports, '_policy', side_effect=revoke):
                return capture(connection, principal, *args, **kwargs)

        with (
            patch.object(handle.service, '_capture', side_effect=late_capture),
            self.assertRaises(permissions.DENIED),
            handle.store._Tx(handle.store) as connection,
        ):
            handle.service.current(connection, handle.owner, stored['authorization_id'])
            self.fail(
                'Current returned active consent after actual grant revoked during its tail policy read'
            )
        self.assertEqual(modified, [True])
        self.assertEqual(handle.service.get(handle.owner, stored['authorization_id']), stored)


if __name__ == '__main__':
    unittest.main()
