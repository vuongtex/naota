"""Real compose Records/Execution ownership; no claim about native or query readiness.

The permission fixture is real private two-arm SQL/Fernet/host history whose cells are explicitly
synthetic_storage_fixture. The declared verifier True/False controls below only exercise the real
reservation, lease and refund; the format2 selector seam tests storage and PREPARED ownership,
never source qualification, a native ACK or a model call. Positive operations and immutable
creation events are written by OperationRecords.

Other suites borrow ``setUp``, ``request``, ``create``, ``raw_operation``, ``records`` and
``assert_no_new_call``, and import ``DENIED`` and ``sqlite3`` from here.
"""

from _paths import ROOT, SERVER  # noqa: F401

import contextlib
import inspect
import json
import sqlite3
import unittest
from unittest import mock

import improvement_compose_inputs as compose_inputs
import improvement_compose_permissions as compose_permissions
import improvement_native_formats as native_formats
import improvement_native_protocol as native_wire
import improvement_operation_adapter as operation_adapter
import improvement_operation_execution as operation_execution
import improvement_operation_profile as operation_profile
import improvement_operation_records as operation_records
import improvement_store as IM
import improvement_trial_service as trial_service
import test_improvement_compose_permissions as permissions
import test_improvement_operation_workspace as workspace


DENIED = (*permissions.DENIED, sqlite3.IntegrityError)
SUPPORTED = {'supported': True, 'capability_hash': 'c' * 64}
IDENTITY_KEYS = ('operation_id', 'attempt', 'role', 'purpose', 'input_hash')
COMPOSE_CALLS = "SELECT count(*) FROM agent_calls WHERE purpose='improve_compose'"
CREATION_EVENTS = "SELECT * FROM improvement_events WHERE operation='operation_create'"
Adapter = operation_adapter.ClaudeOperationAdapter


class _Discard(Exception):
    """Raised at the end of a scratch transaction so that nothing it did is kept."""


def acl_only(real):
    return lambda *args, **kwargs: workspace._acl_only(real, *args, **kwargs)


def verifier(**behaviour):
    return mock.patch.object(Adapter, 'verify', **behaviour)


class ComposeAdmissionTests(unittest.TestCase):
    def setUp(self):
        signature = inspect.signature(compose_permissions.ComposePermissions.current)
        operation_parameter = signature.parameters.get('operation')
        self.assertIsNotNone(
            operation_parameter,
            'Compose current cannot authenticate its actual owned operation mutation',
        )
        self.assertIsNone(
            operation_parameter.default,
            'Operation normalization must be an explicit optional argument',
        )
        self.f = permissions.ComposePermissionTests()
        self.f.setUp()
        self.addCleanup(
            lambda: self.assertTrue(self.f.doCleanups(), 'Permission fixture cleanup failed')
        )
        self.owner, self.assets, self.store = self.f.owner, self.f.assets, self.f.store
        self.saved = self.f.authorize()
        self.records = operation_records.OperationRecords(self.assets)
        for name, genuine in (('run', workspace._REAL_RUN), ('Popen', workspace._REAL_POPEN)):
            self.enterContext(mock.patch(f'subprocess.{name}', side_effect=acl_only(genuine)))
        inputs = self.f.f
        trials = trial_service.OwnerTrialService(inputs.plan_fixture.host)
        self.execution = operation_execution.OperationExecution(inputs.plans, trials)
        self.before_counts = self.f.counts_without_exposures()

    def request(self, **changes):
        saved = self.saved
        return {
            'version': 2,
            'experiment_id': saved['experiment_id'],
            'context_id': saved['context_id'],
            'definition_hash': self.f.f.lineage.created['definition_hash'],
            'kind': 'compose',
            'role': 'composer',
            'purpose': 'improve_compose',
            'candidate_id': None,
            'parent_id': None,
            'input_hash': saved['input_hash'],
            'compose_authorization_id': saved['authorization_id'],
            **changes,
        }

    def creation_payload(self):
        return {
            'request': self.request(),
            'input_blob_hash': self.saved['input_hash'],
            'expected_generation': self.saved['experiment_generation'],
        }

    def create(self, *, request=None, key='actual-owner-compose-operation', owner=None):
        principal = self.owner if owner is None else owner
        value = self.request() if request is None else request
        with self.store._Tx(self.store) as connection:
            # The host proves full source permission first. Then, inside the same transaction,
            # the real Records writes metadata and event; the caller never supplies the row.
            self.f.service.current(connection, principal, value['compose_authorization_id'])
            return self.records._create_in(
                connection,
                principal,
                value,
                value['input_hash'],
                expected_generation=self.saved['experiment_generation'],
                event_key=key,
            )

    def raw_operation(self, connection, identifier):
        return self.execution._row(connection, self.owner, identifier)

    @contextlib.contextmanager
    def scratch_transaction(self):
        """A real write transaction that is always rolled back once the block has run to the end."""
        with self.assertRaises(_Discard), self.store._Tx(self.store) as db:
            yield db
            raise _Discard()

    def reserved_and_leased(self, operation):
        operation_id = operation['operation_id']
        with verifier(return_value=SUPPORTED):
            reservation = self.execution.reserve(
                self.owner,
                operation_id,
                expected_generation=operation['generation'],
                event_key='declared-synthetic-compose-reserve',
            )
        lease = self.execution.claim(
            self.owner,
            operation_id,
            expected_generation=reservation['generation'],
            lease_seconds=300,
        )
        return reservation, lease

    def assert_no_new_call(self):
        self.assertEqual(self.f.counts_without_exposures(), self.before_counts)
        with contextlib.closing(self.store._conn()) as db:
            self.assertEqual(db.execute(COMPOSE_CALLS).fetchone()[0], 0)

    def experiment_snapshot(self, connection):
        return dict(connection.execute('SELECT * FROM improvement_experiments').fetchone())

    def assert_current_refused(self, connection, raw):
        """Neither the permission owner nor the execution owner accepts ``raw`` as current."""
        authorization = self.saved['authorization_id']
        with self.assertRaises(DENIED):
            self.f.service.current(connection, self.owner, authorization, operation=raw)
        with self.assertRaises(DENIED):
            self.execution._current(connection, self.owner, raw)

    def revoke_grant(self, key):
        return self.f.service.revoke(
            self.owner, self.saved['authorization_id'], expected_generation=1, event_key=key
        )

    def operation_rows(self):
        return self.f.rows('improvement_operations')

    def test_actual_pending_records_event_and_only_owned_experiment_mutation_are_accepted(self):
        with contextlib.closing(self.store._conn()) as db:
            before = self.experiment_snapshot(db)
        pending = self.create()
        shape = tuple(pending[key] for key in ('kind', 'role', 'purpose', 'status', 'attempt'))
        self.assertEqual(shape, ('compose', 'composer', 'improve_compose', 'pending', 0))
        with contextlib.closing(self.store._conn()) as db:
            raw = self.raw_operation(db, pending['operation_id'])
            # Only the generation and the timestamp of the experiment row may move.
            moved = dict(before, generation=before['generation'] + 1, updated_at=raw['created_at'])
            self.assertEqual(self.experiment_snapshot(db), moved)
            creations = [dict(row) for row in db.execute(CREATION_EVENTS)]
            self.assertEqual(len(creations), 1)
            (creation,) = creations
            self.assertEqual(creation['request_hash'], IM._hash(self.creation_payload()))
            self.assertEqual(json.loads(creation['result_json']), pending)
            history = self.f.rows('improvement_events')
            rebuild_refused = AssertionError('Own operation guard cannot rebuild input')
            with mock.patch.object(
                compose_inputs.ComposeInputs, 'build', side_effect=rebuild_refused
            ):
                current = self.f.service.current(
                    db, self.owner, self.saved['authorization_id'], operation=raw
                )
                data = current['data']
                self.assertEqual(data['kind'], 'body_compose_projection')
                self.assertEqual(IM._hash(data), self.saved['input_hash'])
                self.execution.guard(self.owner, pending['operation_id'])
            self.assertEqual(self.f.rows('improvement_events'), history)
        # A second ordinary compose for the same grant is refused.
        with self.assertRaises(DENIED), self.store._Tx(self.store) as db:
            self.records._create_in(
                db,
                self.owner,
                self.request(),
                self.saved['input_hash'],
                expected_generation=before['generation'] + 1,
                event_key='ordinary-second-compose-refused',
            )
        self.assertEqual(len(self.operation_rows()), 1)
        self.assert_no_new_call()

    def test_foreign_revoked_or_input_mismatched_creation_has_no_partial_operation_or_call(self):
        refused_attempts = (
            (self.request(compose_authorization_id='icpa_foreign'), self.owner),
            (self.request(input_hash='f' * 64), self.owner),
            (self.request(), self.f.f.host_files.other),
        )
        for value, principal in refused_attempts:
            with self.subTest(request=value, principal=principal), self.assertRaises(DENIED):
                self.create(request=value, owner=principal)
        self.revoke_grant('revoke-before-compose-creation')
        with self.assertRaises(DENIED):
            self.create()
        self.assertEqual(self.operation_rows(), [])
        recorded = {row['operation'] for row in self.f.rows('improvement_events')}
        self.assertFalse('operation_create' in recorded)
        self.assert_no_new_call()

    def test_extra_generation_and_duplicate_creation_history_cannot_be_normalized(self):
        pending = self.create()
        operation_id = pending['operation_id']

        with self.scratch_transaction() as db:
            db.execute('UPDATE improvement_experiments SET generation=generation+1')
            self.assert_current_refused(db, self.raw_operation(db, operation_id))
        # History duplicated on purpose only ever has to be refused. The genuine operation and
        # its first event were written by Records.
        with self.scratch_transaction() as db:
            self.assets._event(
                db,
                self.owner,
                'duplicate-operation-create-invalid-history',
                'operation_create',
                self.creation_payload(),
                pending,
            )
            self.assert_current_refused(db, self.raw_operation(db, operation_id))
        self.execution.guard(self.owner, operation_id)
        self.assert_no_new_call()

    def test_revoke_pending_denies_reserve_before_verifier_but_cold_metadata_and_cancel_remain(
        self,
    ):
        pending = self.create()
        operation_id, generation = pending['operation_id'], pending['generation']
        revoked = self.revoke_grant('revoke-pending-compose')
        never_reached = AssertionError('Revoked consent reached native verifier')
        with verifier(side_effect=never_reached) as verify, self.assertRaises(DENIED):
            self.execution.reserve(
                self.owner,
                operation_id,
                expected_generation=generation,
                event_key='refuse-revoked-compose-reserve',
            )
        verify.assert_not_called()
        decrypt_refused = AssertionError('Cold metadata/cancel cannot decrypt')
        with mock.patch.object(self.assets.blobs, 'read', side_effect=decrypt_refused):
            grant = self.f.service.get(self.owner, self.saved['authorization_id'])
            self.assertEqual(grant, revoked)
            self.assertEqual(self.records.get(self.owner, operation_id)['status'], 'pending')
            cancelled = self.execution.cancel(
                self.owner,
                operation_id,
                expected_generation=generation,
                event_key='cancel-revoked-pending-compose',
            )
        self.assertEqual(cancelled['status'], 'cancelled')
        self.assert_no_new_call()

    def test_unsupported_reserve_has_no_call_then_real_lease_default_format_refuses_and_abort_refunds(
        self,
    ):
        pending = self.create()
        operation_id = pending['operation_id']
        unsupported = self.assertRaisesRegex(ValueError, 'operation_native_unavailable')
        with verifier(return_value={'supported': False}), unsupported:
            self.execution.reserve(
                self.owner,
                operation_id,
                expected_generation=pending['generation'],
                event_key='unsupported-compose-no-call',
            )
        self.assert_no_new_call()

        reservation, claimed = self.reserved_and_leased(pending)
        call_id = reservation['attempts'][-1]['call_id']
        ledger = self.execution.ledger
        self.assertEqual(
            (ledger.get(call_id)['purpose'], claimed['status']), ('improve_compose', 'reserved')
        )
        self.assertEqual(
            native_formats.input_version(self.f.f.host_files.engine, 'operation'),
            1,
            'actual legacy-profile selector stays unchanged',
        )
        lease = {
            'expected_generation': claimed['generation'],
            'lease_token': claimed['lease_token'],
        }
        with self.assertRaisesRegex(ValueError, 'compose_native_input2_required'):
            self.execution.materialize(self.owner, operation_id, **lease)
        aborted = self.execution.abort(
            self.owner, operation_id, reason='unsupported_configuration', **lease
        )
        self.assertEqual(aborted['status'], 'not_run')
        refunded = ledger.get(call_id)
        self.assertEqual(refunded['status'], 'refunded')
        self.assertIsNone(refunded['engine_at'])
        self.assertIsNone(aborted['attempts'][-1]['workspace_json'])

    def test_declared_native2_storage_prepared_grammar_and_upstream_prompt_revoke_blocks_engine_marker(
        self,
    ):
        pending = self.create()
        claimed = self.reserved_and_leased(pending)[1]
        operation_id = pending['operation_id']
        lease = {
            'expected_generation': claimed['generation'],
            'lease_token': claimed['lease_token'],
        }
        prepared_dir = self.execution.workspace
        # Only the input format is injected here: no registration, no model, no native ACK.
        with mock.patch('improvement_native_formats.input_version', return_value=2):
            manifest = self.execution.materialize(self.owner, operation_id, **lease)
            receipt = prepared_dir.prepare(operation_id, 1, manifest)
            self.addCleanup(
                lambda: self.assertTrue(prepared_dir.cleanup_proven(operation_id, 1, receipt))
            )
            prepared = self.execution.prepared(self.owner, operation_id, receipt=receipt, **lease)
        self.assertEqual((manifest['version'], prepared['status']), (2, 'prepared'))
        self.assertEqual(prepared_dir.validate(receipt), manifest)
        task = json.loads(operation_profile.operation_user_prompt(manifest))['compose_task']
        self.assertEqual(task['evidence_projection'], manifest['data'])
        self.assertIn('checkpoint 1 of 1', task['upstream_method'])
        self.assertEqual(
            native_wire._identity('operation', receipt),
            {key: receipt[key] for key in IDENTITY_KEYS},
        )
        with self.assertRaises(ValueError):
            native_wire._identity('operation', dict(receipt, purpose='improve_propose'))

        self.revoke_grant('revoke-prepared-compose')
        after_prepare = {
            'expected_generation': prepared['generation'],
            'lease_token': lease['lease_token'],
        }
        with self.assertRaises(DENIED):
            self.execution.start_engine(self.owner, operation_id, **after_prepare)
        aborted = self.execution.abort(
            self.owner, operation_id, reason='authority_changed', **after_prepare
        )
        refunded = self.execution.ledger.get(aborted['attempts'][-1]['call_id'])
        self.assertEqual((aborted['status'], refunded['status']), ('not_run', 'refunded'))
        self.assertIsNone(refunded['engine_at'])


if __name__ == '__main__':
    unittest.main()
