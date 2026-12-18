"""Encrypted role evidence, replay by a scoped writer, and observations that arrive late."""

from _paths import ROOT, SERVER  # noqa: F401

import hashlib
import importlib.util
import json
import unittest
from contextlib import closing
from unittest.mock import patch

import improvement_store as improvement_store_mod
from improvement_blobs import AssetUnavailable
import test_improvement_operation_execution as fixtures_mod


class OperationProofTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures_mod.OperationExecutionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.execution = self.f.execution()
        self.row, self.token, self.receipt = self.f.prepared(self.execution)
        self.owner = self.f.owner

    def evidence(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_evidence'), 'Real role trace is absent'
        )
        from improvement_operation_evidence import OperationEvidence

        return OperationEvidence(self.execution)

    def packet(self, sequence=1):
        return {
            'version': 1,
            'sequence': sequence,
            'type': 'worker_ready',
            'capability_hash': 'c' * 64,
            **{
                lookup_key: self.receipt[lookup_key]
                for lookup_key in ('operation_id', 'attempt', 'role', 'purpose', 'input_hash')
            },
        }

    def append(self, evidence, packet, **options):
        return evidence.append(
            self.owner,
            self.row['operation_id'],
            packet,
            lease_token=self.token,
            expected_generation=self.row['generation'],
            **options,
        )

    def test_exact_encrypted_trace_rerun_remains_fresh_after_off(self):
        proof_data, frame = self.evidence(), self.packet()
        initial = self.append(proof_data, frame)
        self.assertEqual(
            initial['payload_hash'],
            hashlib.sha256(improvement_store_mod._json(frame).encode()).hexdigest(),
        )
        self.assertEqual(proof_data.read(self.owner, self.row['operation_id'], 1, 1), frame)
        self.f.assets.set_policy(self.owner, 'off', expected_version=0, event_key='off-after-trace')
        with patch.object(
            self.f.f.host,
            '_snapshot_observe',
            side_effect=AssertionError('Trace replay probed source'),
        ):
            self.assertEqual(self.append(proof_data, frame), initial)
        with self.assertRaises(improvement_store_mod.ConflictError):
            self.append(proof_data, {**frame, 'capability_hash': 'f' * 64})

    def test_alien_writer_identity_and_sequence_may_not_append(self):
        proof_data = self.evidence()
        for delta in (
            {'attempt': True},
            {'operation_id': 'foreign'},
            {'role': 'semantic_reviewer'},
            {'trial_id': 'fake-trial'},
            {'input_hash': 'f' * 64},
            {'sequence': 2},
        ):
            with (
                self.subTest(change=delta),
                self.assertRaises((ValueError, improvement_store_mod.ConflictError)),
            ):
                self.append(proof_data, {**self.packet(), **delta})
        with self.assertRaises(improvement_store_mod.ConflictError):
            proof_data.append(
                self.owner,
                self.row['operation_id'],
                self.packet(),
                lease_token='foreign',
                expected_generation=self.row['generation'],
            )

    def test_tardy_actual_writer_observation_is_preserved_without_reopening_terminal_operation(
        self,
    ):
        proof_data = self.evidence()
        self.append(proof_data, self.packet())
        self.row = self.execution.start_engine(
            self.owner,
            self.row['operation_id'],
            expected_generation=self.row['generation'],
            lease_token=self.token,
        )
        halted = self.execution.abort(
            self.owner,
            self.row['operation_id'],
            expected_generation=self.row['generation'],
            lease_token=self.token,
            reason='cancelled',
        )
        frame = {
            **self.packet(2),
            'type': 'engine_event',
            'event': {'type': 'usage', 'usage': {'input_tokens': 7}},
        }
        del frame['capability_hash']
        with self.assertRaises(improvement_store_mod.ConflictError):
            self.append(proof_data, frame)
        persisted = self.append(proof_data, frame, late=True)
        self.assertTrue(persisted['late'])
        self.assertEqual(proof_data.read(self.owner, self.row['operation_id'], 1, 2), frame)
        self.assertEqual(
            self.execution.get(self.owner, self.row['operation_id'])['status'], halted['status']
        )
        self.assertEqual(
            self.execution.ledger.get(halted['attempts'][-1]['call_id'])['status'], 'interrupted'
        )

    def test_multichunk_unicode_trace_is_exact_and_absent_chunk_may_not_rerun_as_verified(self):
        proof_data = self.evidence()
        frame = {
            **self.packet(),
            'type': 'engine_event',
            'event': {'type': 'native_system', 'data': 'Đối soát\n' * 140000},
        }
        del frame['capability_hash']
        self.append(proof_data, frame)
        self.assertEqual(proof_data.read(self.owner, self.row['operation_id'], 1, 1), frame)
        with closing(self.f.store._conn()) as conn:
            hashes = json.loads(
                conn.execute(
                    'SELECT blob_hashes_json FROM improvement_operation_observations WHERE operation_id=?',
                    (self.row['operation_id'],),
                ).fetchone()[0]
            )
        self.assertGreater(len(hashes), 1)
        self.f.assets.blobs._path(self.owner.brain_id, hashes[-1]).unlink()
        with self.assertRaises(AssetUnavailable):
            self.append(proof_data, frame)


if __name__ == '__main__':
    unittest.main()
