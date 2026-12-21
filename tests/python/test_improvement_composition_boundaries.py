"""Edges of composition: cold lineage reads and the owner's lifetime, never native readiness.

The successful compose stream borrowed here is the unexecuted storage control of
CompositionTests. No account, model, CLI or registry is ever called.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import contextlib
import json
import threading
import unittest
from unittest import mock

import improvement_operation_adapter as operation_adapter
import test_improvement_compositions as compositions_fixture
import test_improvement_compose_admission as admission
import turn_context

REFUSED = admission.DENIED
SUPPORTED = {'supported': True, 'capability_hash': 'c' * 64}

USAGE = dict(
    experiment_id='compose-experiment',
    operation_id='compose-operation',
    attempt=1,
    execution_id='improvement_operation:compose-operation',
    role='composer',
    purpose='improve_compose',
    learning_origin='compose',
)
NOT_COMPOSER = [
    {'purpose': 'improve_propose'},
    {'purpose': 'improve_evaluate'},
    {'role': 'improver'},
    {'trial_id': 'foreign-trial'},
    {'native_ready': True},
]
DECISION_QUERY = (
    "SELECT result_json FROM improvement_events WHERE operation='native_image_decision' LIMIT 1"
)
OBSERVATION_QUERY = (
    'SELECT blob_hashes_json FROM improvement_operation_observations '
    'WHERE operation_id=? ORDER BY sequence LIMIT 1'
)
FOREIGN_CALL = [('mirror_ref', 'foreign-compose-call'), ('model', 'foreign-compose-model')]
# Fixture pieces taken one by one, so the borrowed suite's own tests do not run twice.
BORROWED = (
    'setUp',
    'close_services',
    'new_fixture',
    'output',
    'adapter',
    'service',
    'compose',
    'rows',
    'assert_no_composition',
)


class _Discard(Exception):
    """Ends a scratch transaction so that the temporary edit inside it is rolled back."""


@contextlib.contextmanager
def finally_call(action, *args):
    """Run ``action(*args)`` when the block ends, however it ends."""
    try:
        yield
    finally:
        action(*args)


def blob_taken_away(path):
    """Delete the encrypted blob at ``path`` for the length of the block, then put it back."""
    kept = path.read_bytes()
    path.unlink()
    return finally_call(path.write_bytes, kept)


class ComposeMetadataTests(unittest.TestCase):
    def test_only_the_closed_composer_role_and_purpose_count_as_composer_usage(self):
        self.assertEqual(turn_context.execution_metadata(USAGE), USAGE)
        # Change the role or purpose, or add a trial or readiness field, and it is no longer
        # composer usage.
        for tweak in NOT_COMPOSER:
            with self.subTest(change=tweak):
                self.assertIsNone(turn_context.execution_metadata({**USAGE, **tweak}))


class CompositionBoundaryTests(unittest.IsolatedAsyncioTestCase):
    def read_staged(self, draft, connection=None):
        """Read the staged draft back through the authoring reader, which rechecks lineage."""
        if connection is None:
            with contextlib.closing(self.store._conn()) as own:
                return self.read_staged(draft, own)
        reader = self.execution.plans.authoring
        keys = ('experiment_id', 'target_id', 'base_revision_id', 'base_hash')
        state = reader._state(connection, self.owner, *(draft[key] for key in keys))
        seen, raw = reader.observe(self.owner, state['target'])
        return reader.read_proposal(connection, self.owner, draft, state, seen, raw)

    def lineage_hashes(self, operation_id):
        with contextlib.closing(self.store._conn()) as db:
            (decision_json,) = db.execute(DECISION_QUERY).fetchone()
            (observation_json,) = db.execute(OBSERVATION_QUERY, (operation_id,)).fetchone()
        return {
            'decision': json.loads(decision_json)['blob_hashes'][0],
            'observation': json.loads(observation_json)[0],
        }

    @contextlib.contextmanager
    def scratch_transaction(self):
        with self.assertRaises(_Discard), self.store._Tx(self.store) as db:
            yield db
            raise _Discard()

    def assert_engine_queries(self, expected):
        self.assertEqual(self.queries, expected)

    async def test_missing_decision_or_observation_blob_blocks_the_composed_proposal(self):
        runtime = self.service()
        reply = self.output()
        self.raw = json.dumps(reply, ensure_ascii=False)
        staged = await self.compose(runtime)
        self.assertEqual(staged['status'], 'candidate_staged', staged)
        operation_id = staged['operation_id']
        draft = self.rows('improvement_skill_candidates')[-1]
        self.read_staged(draft)

        # Remove each encrypted lineage record in turn: both readers must then refuse.
        for label, blob_key in self.lineage_hashes(operation_id).items():
            blob_path = self.assets.blobs._path(self.owner.brain_id, blob_key)
            with blob_taken_away(blob_path), self.subTest(kind=label):
                # The native product reader is the control; it has to notice the gap too.
                with self.assertRaises(REFUSED):
                    runtime.products.read(self.owner, operation_id, 1)
                with self.assertRaises(REFUSED):
                    self.read_staged(draft)
        self.read_staged(draft)

        # Lineage also breaks when the compose call row names a foreign call or model.
        for column, stranger in FOREIGN_CALL:
            with self.subTest(column=column), self.scratch_transaction() as db:
                db.execute(
                    f'UPDATE agent_calls SET {column}=? WHERE purpose=?',
                    (stranger, 'improve_compose'),
                )
                with self.assertRaises(REFUSED):
                    self.read_staged(draft, db)
        self.read_staged(draft)
        self.assert_engine_queries(1)

    async def test_two_callers_with_one_signal_share_a_single_owned_compose(self):
        runtime = self.service()
        first, second = await asyncio.gather(self.compose(runtime), self.compose(runtime))
        self.assertEqual(first, second)
        self.assertEqual(first['status'], 'keep_base', first)
        self.assertEqual((self.queries, self.adapter_closes), (1, 1))
        for table in ['improvement_operations', 'improvement_compositions']:
            self.assertEqual(len(self.rows(table)), 1)

    async def test_close_waits_for_a_cancelled_slow_verifier_and_creates_nothing_after(self):
        runtime = self.service()
        arrived, unblock, finished = (threading.Event() for _ in range(3))

        def slow_verify(_adapter):
            arrived.set()
            try:
                if not unblock.wait(10):
                    raise AssertionError('The test never released the synthetic verifier')
                return dict(SUPPORTED)
            finally:
                finished.set()

        with mock.patch.object(operation_adapter.ClaudeOperationAdapter, 'verify', slow_verify):
            job = asyncio.create_task(self.compose(runtime))
            with finally_call(unblock.set):
                self.assertTrue(
                    await asyncio.to_thread(arrived.wait, 5),
                    'Actual admission must reach verifier seam',
                )
                job.cancel()
                shutting = asyncio.create_task(runtime.close())
                await asyncio.sleep(0.05)
                # close() has to wait for the verifier thread it still owns.
                self.assertFalse(
                    shutting.done(), 'Close must retain the actual blocked verifier owner'
                )
                self.assertFalse(finished.is_set())
            outcomes = await asyncio.gather(job, shutting, return_exceptions=True)
        self.assertIsInstance(outcomes[0], asyncio.CancelledError)
        self.assertIs(outcomes[1], True)
        self.assertTrue(finished.is_set(), 'Verifier thread must settle before close returns')
        self.assertEqual(self.rows('improvement_operations'), [])
        self.assert_engine_queries(0)
        self.f.assert_no_new_call()
        self.assert_no_composition()


for _name in BORROWED:
    setattr(CompositionBoundaryTests, _name, getattr(compositions_fixture.CompositionTests, _name))

if __name__ == '__main__':
    unittest.main()
