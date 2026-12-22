"""Role workflows must turn away a stale schema before the native preflight ever runs.

Two roles are covered, the proposer and the semantic reviewer. Each suite lends itself the
fixtures of the complete proposal or review test class, replays one or two of that class's
happy paths to prove the ordinary flow is intact, and adds two admission checks:
- with the attempt-scope trigger gone, the request is refused before the native probe starts;
- output computed from an unrelated input is never published as the experiment's own.
"""

import _paths  # noqa: F401

import json, unittest
from contextlib import closing
from unittest.mock import patch

# Mã server được kiểm
import improvement_store as IM

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_proposals as proposer
import test_improvement_semantic_review as reviewer

EXPERIMENT = 'association-experiment'
NATIVE_VERIFY = 'improvement_operation_adapter.ClaudeOperationAdapter.verify'
SCOPE_TRIGGER = 'improvement_operation_attempt_scope'
# Role and purpose a real host operation of each kind would carry.
ROLE_BY_KIND = {
    'semantic': ('semantic_reviewer', 'improve_evaluate'),
    'propose': ('improver', 'improve_propose'),
}


def borrow(base, *shared, **aliases):
    """Class decorator: copy the `shared` attributes of `base`, plus `aliases` (new=old name)."""

    def install(cls):
        for name in shared:
            setattr(cls, name, getattr(base, name))
        for new_name, base_name in aliases.items():
            setattr(cls, new_name, getattr(base, base_name))
        return cls

    return install


async def run_with_unrelated_input(case, service, snapshot, *, kind, candidate_id=None):
    """Drive a genuine host operation fed an input unrelated to the experiment.

    Returns the operation record and the product it produced.
    """
    store = case.assets.store
    stray_input = {'task': 'Unrelated input without the authorized experiment projection.'}
    input_hash = case.assets.blobs.write(case.owner.brain_id, IM._json(stray_input).encode())
    definition = snapshot['prepared'][0]
    role, purpose = ROLE_BY_KIND[kind]
    operation_request = {
        'version': 1,
        'experiment_id': definition['experiment_id'],
        'context_id': definition['context_id'],
        'definition_hash': IM._hash(definition),
        'kind': kind,
        'role': role,
        'purpose': purpose,
        'candidate_id': candidate_id,
        'parent_id': None,
        'input_hash': input_hash,
    }
    with store._Tx(store) as tx:
        record = service.execution.records._create_in(
            tx,
            case.owner,
            operation_request,
            input_hash,
            expected_generation=3,
            event_key='actual-wrong-input-' + kind,
        )
    op_id = record['operation_id']
    await service.tasks.start(
        case.owner, op_id, expected_generation=1, event_key='native-wrong-input-' + kind
    )
    result = await service.tasks.join(case.owner, op_id)
    case.assertEqual(result['status'], 'completed', result)
    return record, service._read_product(case.owner, op_id)


class AdmissionChecks:
    """Shared helpers, mixed into both IsolatedAsyncioTestCase suites below."""

    def open_reader(self):
        return closing(self.assets.store._conn())

    def count_rows(self, table):
        with self.open_reader() as reader:
            return reader.execute(f'SELECT count(*) FROM {table}').fetchone()[0]

    def drop_scope_trigger(self):
        store = self.assets.store
        with store._Tx(store) as tx:
            tx.execute(f'DROP TRIGGER {SCOPE_TRIGGER}')

    async def expect_schema_refusal(self, start_operation):
        # Should the stale schema get past admission, the native probe runs and fails loudly.
        stop_at_probe = AssertionError('Stale schema reached native probe')
        with (
            patch(NATIVE_VERIFY, side_effect=stop_at_probe),
            self.assertRaisesRegex(IM.ConflictError, 'schema_changed'),
        ):
            await start_operation()
        self.assertEqual(self.count_rows('improvement_operations'), 0)

    def expect_input_changed(self, publish, table):
        """`publish` must raise input_changed and leave `table` without a single row."""
        with self.assertRaisesRegex(IM.ConflictError, 'input_changed'):
            publish()
        self.assertEqual(self.count_rows(table), 0)


@borrow(
    proposer.ProposalTests,
    'setUp',
    'factory',
    'prepare',
    'adapter',
    'body_patch',
    'service',
    'generate',
    'counts',
    test_normal_proposer_still_preserves_real_unreviewed_draft=(
        'test_actual_native_result_stages_bound_unreviewed_draft_and_replay_never_queries'
    ),
    test_normal_repair_still_binds_original_input=(
        'test_malformed_batch_gets_one_actual_repair_with_same_input_and_allowance'
    ),
)
class ProposalAdmissionTests(AdmissionChecks, unittest.IsolatedAsyncioTestCase):
    async def test_stale_schema_rejects_proposer_before_native_probe(self):
        proposals_service = await self.service()
        self.drop_scope_trigger()
        await self.expect_schema_refusal(lambda: self.generate(proposals_service))

    async def test_real_proposer_output_from_unrelated_input_cannot_claim_tuning_lineage(self):
        proposals_service = await self.service()
        inputs = proposals_service.inputs
        with self.open_reader() as reader:
            snapshot = inputs._snapshot(reader, self.owner, EXPERIMENT, 3)
        built = inputs.build(self.owner, EXPERIMENT, expected_generation=3)
        record, product = await run_with_unrelated_input(
            self, proposals_service, snapshot, kind='propose'
        )
        in_flight = {
            'state': snapshot,
            'data': built['data'],
            'operation_id': record['operation_id'],
            'generation': 4,
        }
        body = {'experiment_id': EXPERIMENT, 'expected_generation': 3}
        drafted = json.loads(product['raw'])
        self.expect_input_changed(
            lambda: proposals_service._publish(
                self.owner,
                body,
                'forbidden-unrelated-proposer-publication',
                in_flight,
                product,
                drafted,
            ),
            'improvement_skill_candidates',
        )


@borrow(
    reviewer.SemanticReviewTests,
    'setUp',
    'factory',
    'prepare',
    'adapter',
    'body_patch',
    'service',
    'review',
    'assert_unreviewed',
    test_normal_reviewer_still_keeps_native_unknown=(
        'test_actual_review_receipt_keeps_model_pass_and_native_unknown_distinct'
    ),
)
class SemanticAdmissionTests(AdmissionChecks, unittest.IsolatedAsyncioTestCase):
    async def test_stale_schema_rejects_reviewer_before_native_probe(self):
        review_service = await self.service()
        self.drop_scope_trigger()
        await self.expect_schema_refusal(lambda: self.review(review_service))

    async def test_real_reviewer_output_from_unrelated_input_cannot_mint_semantic_receipt(self):
        review_service = await self.service()
        candidate = self.candidate['candidate_id']
        snapshot = review_service._snapshot(self.owner, candidate, 3)
        record, product = await run_with_unrelated_input(
            self, review_service, snapshot, kind='semantic', candidate_id=candidate
        )
        in_flight = {
            'snapshot': snapshot,
            'operation_id': record['operation_id'],
            'generation': 4,
            'experiment_id': EXPERIMENT,
        }
        body = {'candidate_id': candidate, 'expected_generation': 3}
        self.expect_input_changed(
            lambda: review_service._publish(
                self.owner, body, 'forbidden-unrelated-semantic-receipt', in_flight, product
            ),
            'improvement_semantic_receipts',
        )


if __name__ == '__main__':
    unittest.main()
