"""Generated proposals: from a sealed preparation and a native role answer to draft candidates.

Everything here is the production path (preparation, operation runner, publication) except the
SDK engine, whose replies are scripted. A batch lands completely or leaves no trace, and asking
for the same answer twice must be served from storage without calling the model again.
"""

import asyncio
from contextlib import aclosing, closing
import copy, importlib.util, json, threading, unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

import improvement_store
import test_improvement_improver_inputs as improver_inputs
from improvement_operation_execution import OperationExecution
from improvement_trial_service import OwnerTrialService
import test_improvement_operation_runner as runner_cases

PLAN_ID = 'association-experiment'
ANCHOR = 'Retain owner rules.'
VERIFY_PATH = 'improvement_operation_adapter.ClaudeOperationAdapter.verify'
QUALIFIED = {'supported': True, 'capability_hash': 'c' * 64}
# Order matters: counts() reports (candidates, generated links, publications).
DRAFT_TABLES = (
    'improvement_skill_candidates',
    'improvement_generated_candidates',
    'improvement_proposal_publications',
)
PROPOSER_CALL = "SELECT * FROM agent_calls WHERE purpose='improve_propose'"
OPERATION_COUNT = 'SELECT count(*) FROM improvement_operations'

# Fields every body patch must carry, in the order the protocol lists them.
PATCH_FIELDS = (
    'version',
    'target_id',
    'base_revision_id',
    'before_hash',
    'operation',
    'start',
    'end',
    'replacement',
    'hypothesis',
    'failure_signature',
    'expected_behavior',
    'possible_regressions',
    'evidence_refs',
    'angle',
)


# Other suites copy single methods off ProposalTests, so anything those methods call besides the
# copied members has to live out here at module level, taking the test case as an argument.
def query_row(case, sql):
    with closing(case.assets.store._conn()) as db:
        return db.execute(sql).fetchone()


def query_value(case, sql):
    return query_row(case, sql)[0]


def assert_drafts(case, candidates, links, publications):
    case.assertEqual(case.counts(), (candidates, links, publications))


def assert_model_calls(case, expected):
    case.assertEqual(case.native_queries, expected)


def assert_skill_untouched(case):
    case.assertEqual(case.f.f.f.skill.read_bytes(), case.base_raw)


def patch_batch(*patches):
    return json.dumps({'version': 1, 'kind': 'patches', 'patches': list(patches)})


class ThreadGate:
    """Holds a worker thread inside a wrapped call until the test lets it go.

    `entered` is set on the event loop the moment the thread arrives; `open()` releases it.
    """

    def __init__(self):
        self.entered = asyncio.Event()
        self.release = threading.Event()
        self.loop = asyncio.get_running_loop()

    def wrap(self, real, reason):
        def held(*args, **kwargs):
            self.loop.call_soon_threadsafe(self.entered.set)
            if not self.release.wait(10):
                raise AssertionError(reason)
            return real(*args, **kwargs)

        return held

    def open(self):
        self.release.set()


class ProposalTests(unittest.IsolatedAsyncioTestCase):
    setUp = improver_inputs.ImproverInputTests.setUp
    factory = improver_inputs.ImproverInputTests.factory
    prepare = improver_inputs.ImproverInputTests.prepare
    adapter = runner_cases.OperationRunnerTests.adapter

    def body_patch(self, replacement='Retain owner rules.\nCheck each subtotal.\n'):
        """One replace_body_region patch covering everything from ANCHOR to the end of file."""
        target = self.f.f.f.target
        skill_bytes = self.f.f.f.skill.read_bytes()
        return {
            'version': 1,
            'target_id': target['target_id'],
            'base_revision_id': target['revision_id'],
            'before_hash': target['source_hash'],
            'operation': 'replace_body_region',
            'start': skill_bytes.index(ANCHOR.encode()),
            'end': len(skill_bytes),
            'replacement': replacement,
            'hypothesis': 'Count every authorized row.',
            'failure_signature': 'Omitted subtotal.',
            'expected_behavior': 'Every row counted once.',
            'possible_regressions': ['Duplicate row.'],
            'evidence_refs': [{'kind': 'tuning_trial', 'id': self.admitted.trial_id}],
            'angle': 'execution',
        }

    async def service(self, bodies=None):
        """Wire up a ProposalService. `bodies` lists the scripted model replies, one per run."""
        module_present = importlib.util.find_spec('improvement_proposals')
        self.assertIsNotNone(module_present, 'Actual generated proposal workflow is absent')
        await self.prepare()
        # The scripted adapter (borrowed from the runner suite) reads these attributes.
        self.execution = OperationExecution(self.f.plans, OwnerTrialService(self.host))
        self.acked = asyncio.Event()
        self.closed = asyncio.Event()
        self.hang = False
        self.base_raw = self.f.f.f.skill.read_bytes()
        self.body = patch_batch(self.body_patch())
        self.bodies = list(bodies or ())
        build_adapter = self.adapter

        def adapter_with_next_reply(pin, **kwargs):
            if self.bodies:
                self.body = self.bodies.pop(0)
            return build_adapter(pin, **kwargs)

        from improvement_operation_runner import OperationRunner
        from improvement_operation_tasks import OperationTasks
        from improvement_proposals import ProposalService

        self.runner = OperationRunner(self.execution, adapter_factory=adapter_with_next_reply)
        self.tasks = OperationTasks(self.execution, self.runner)

        service = ProposalService(self.execution, self.tasks)
        self.addAsyncCleanup(service.close)
        self.enterContext(patch(VERIFY_PATH, return_value=dict(QUALIFIED)))
        return service

    async def generate(self, subject, event_key='owner-generate-proposals'):
        return await subject.generate(
            self.owner, PLAN_ID, expected_generation=3, event_key=event_key
        )

    def counts(self):
        """Rows currently in (candidates, generated links, publications)."""
        with closing(self.assets.store._conn()) as db:
            return tuple(
                db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] for table in DRAFT_TABLES
            )

    async def test_actual_native_result_stages_bound_unreviewed_draft_and_replay_never_queries(
        self,
    ):
        service = await self.service()
        answer = await self.generate(service)
        self.assertEqual(answer['status'], 'proposals_staged', answer)
        self.assertEqual(answer['native_verdict'], 'unknown')
        self.assertFalse(answer['business_proof'])
        assert_drafts(self, 1, 1, 1)

        candidate = query_row(self, 'SELECT * FROM improvement_skill_candidates')
        self.assertEqual(candidate['semantic_status'], 'unreviewed')
        self.assertIsNone(candidate['authority_id'])
        generated = query_row(self, 'SELECT * FROM improvement_generated_candidates')
        self.assertEqual(generated['operation_id'], answer['operation_id'])
        self.assertEqual(generated['result_id'], answer['result_id'])
        agent_call = query_row(self, PROPOSER_CALL)
        self.assertEqual(agent_call['status'], 'ok')
        self.assertIsNotNone(agent_call['engine_at'])

        self.assertTrue(self.closed.is_set())
        assert_model_calls(self, 1)
        assert_skill_untouched(self)
        # Turn the policy off and make blob reads explode: the replay must come from rows alone.
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='proposal-off-after-stage'
        )
        must_stay_cold = AssertionError('Replay must be cold')
        with patch.object(self.assets.blobs, 'read', side_effect=must_stay_cold):
            self.assertEqual(await self.generate(service), answer)
        assert_model_calls(self, 1)

    async def test_malformed_batch_gets_one_actual_repair_with_same_input_and_allowance(self):
        service = await self.service(['not JSON', patch_batch(self.body_patch())])
        answer = await self.generate(service)
        self.assertEqual(answer['status'], 'proposals_staged', answer)
        assert_drafts(self, 1, 1, 1)
        assert_model_calls(self, 2)

        def input_of(operation):
            raw = self.assets.blobs.read(self.owner.brain_id, operation['input_blob_hash'])
            return json.loads(raw)

        with closing(self.assets.store._conn()) as db:
            operations = list(
                db.execute('SELECT * FROM improvement_operations ORDER BY created_at')
            )
            self.assertEqual([op['kind'] for op in operations], ['propose', 'repair'])
            propose, repair = operations
            self.assertEqual(repair['parent_id'], propose['id'])
            original_input, repair_input = input_of(propose), input_of(repair)
            self.assertEqual(repair_input['authorized_input'], original_input)
            self.assertEqual(repair_input['candidate_limit'], original_input['candidate_limit'])
            self.assertEqual(repair_input['invalid_output'], 'not JSON')

    async def test_invalid_repair_cannot_loop_or_partially_stage_a_valid_first_patch(self):
        valid = self.body_patch()
        overlapping = {'version': 1, 'kind': 'patches', 'patches': [valid, {**valid, 'start': 0}]}
        service = await self.service([json.dumps(overlapping)] * 2)
        answer = await self.generate(service)
        self.assertEqual(answer['status'], 'invalid_output', answer)
        assert_drafts(self, 0, 0, 0)
        assert_model_calls(self, 2)
        self.assertEqual(await self.generate(service), answer)
        assert_model_calls(self, 2)

    async def test_not_target_defect_is_an_actual_outcome_without_inventing_a_candidate(self):
        no_defect = json.dumps(
            {
                'version': 1,
                'kind': 'not_a_target_defect',
                'reason': 'Baseline native evidence is incomplete.',
                'evidence_refs': [{'kind': 'tuning_trial', 'id': self.admitted.trial_id}],
            }
        )
        service = await self.service([no_defect])
        answer = await self.generate(service)
        self.assertEqual(answer['status'], 'not_a_target_defect', answer)
        # A publication row records the verdict, but nothing is staged as a candidate.
        assert_drafts(self, 0, 0, 1)
        assert_model_calls(self, 1)

    async def test_stale_owner_source_after_model_cannot_stage(self):
        service = await self.service()
        publish = service._publish

        def owner_edits_first(*args, **kwargs):
            self.f.f.f.protected.write_bytes(b'Changed owner instructions after model output.\n')
            return publish(*args, **kwargs)

        with patch.object(service, '_publish', side_effect=owner_edits_first):
            with self.assertRaises(improvement_store.ConflictError):
                await self.generate(service)
        assert_drafts(self, 0, 0, 0)
        assert_model_calls(self, 1)

    async def test_concurrent_manual_slot_rejects_whole_generated_batch(self):
        service = await self.service()
        publish = service._publish

        def manual_draft_sneaks_in(*args, **kwargs):
            self.f.plans.authoring.stage(
                self.owner, PLAN_ID, self.body_patch(), event_key='manual-during-model-generation'
            )
            return publish(*args, **kwargs)

        with patch.object(service, '_publish', side_effect=manual_draft_sneaks_in):
            with self.assertRaises(improvement_store.ConflictError):
                await self.generate(service)
        # Only the owner's manual draft survives; none of the generated batch was kept.
        assert_drafts(self, 1, 0, 0)

    async def test_second_stage_failure_rolls_back_first_candidate_and_generated_links(self):
        document_total = self.body_patch('Retain owner rules.\nCheck every document total.\n')
        service = await self.service([patch_batch(self.body_patch(), document_total)])
        authoring = self.f.plans.authoring
        stage_in = authoring._stage_in
        stage_attempts = 0

        def break_second_stage(*args, **kwargs):
            nonlocal stage_attempts
            stage_attempts += 1
            if stage_attempts == 2:
                raise OSError('Synthetic publication interruption')
            return stage_in(*args, **kwargs)

        with patch.object(authoring, '_stage_in', side_effect=break_second_stage):
            with self.assertRaises(OSError):
                await self.generate(service)
        assert_drafts(self, 0, 0, 0)
        stage_event_count = query_value(
            self, "SELECT count(*) FROM improvement_events WHERE operation='skill_candidate_stage'"
        )
        self.assertEqual(stage_event_count, 0)

    async def test_actual_call_model_mismatch_before_product_read_cannot_publish(self):
        service = await self.service()
        read_product = service._read_product

        def relabel_model_then_read(*args, **kwargs):
            store = self.assets.store
            with store._Tx(store) as tx:
                tx.execute(
                    "UPDATE agent_calls SET model='foreign-model' WHERE purpose='improve_propose'"
                )
            return read_product(*args, **kwargs)

        with patch.object(service, '_read_product', side_effect=relabel_model_then_read):
            with self.assertRaises(improvement_store.ConflictError):
                await self.generate(service)
        assert_drafts(self, 0, 0, 0)

    async def test_shutdown_owns_slow_input_thread_and_never_probes_after_close(self):
        service = await self.service()
        gate = ThreadGate()
        held_build = gate.wrap(service.inputs.build, 'Input thread was not released')

        with (
            patch.object(service.inputs, 'build', side_effect=held_build),
            patch(VERIFY_PATH, return_value=dict(QUALIFIED)) as verify,
        ):
            generation = asyncio.create_task(self.generate(service))
            await asyncio.wait_for(gate.entered.wait(), 10)
            shutdown = asyncio.create_task(service.close())
            try:
                await asyncio.sleep(0.03)
                # close() must wait for the input thread it does not own the answer of yet.
                self.assertFalse(shutdown.done())
            finally:
                gate.open()
            await asyncio.wait_for(shutdown, 10)
            with self.assertRaisesRegex(RuntimeError, 'closed'):
                await generation
            verify.assert_not_called()
        assert_drafts(self, 0, 0, 0)
        self.assertEqual(query_value(self, OPERATION_COUNT), 0)

    async def test_repeated_http_cancellation_and_shutdown_drain_actual_marked_worker(self):
        service = await self.service()
        self.hang = True
        generation = asyncio.create_task(self.generate(service))
        await asyncio.wait_for(self.acked.wait(), 10)
        # Cancel twice, the way an HTTP client that drops and retries would.
        generation.cancel()
        await asyncio.sleep(0)
        generation.cancel()
        await asyncio.sleep(0.03)
        self.assertFalse(generation.done())
        await asyncio.wait_for(service.close(), 10)
        with self.assertRaises(asyncio.CancelledError):
            await generation
        self.assertTrue(self.closed.is_set())
        self.assertFalse(service._operations)
        self.assertFalse(self.tasks._tasks)
        assert_drafts(self, 0, 0, 0)
        agent_call = query_row(self, PROPOSER_CALL)
        self.assertIsNotNone(agent_call['engine_at'])
        self.assertEqual(agent_call['status'], 'interrupted')

    async def test_close_waits_for_publication_thread_after_native_row_is_completed(self):
        service = await self.service()
        gate = ThreadGate()
        held_publish = gate.wrap(service._publish, 'Publisher thread was not released')

        with patch.object(service, '_publish', side_effect=held_publish):
            generation = asyncio.create_task(self.generate(service))
            await asyncio.wait_for(gate.entered.wait(), 15)
            shutdown = asyncio.create_task(service.close())
            try:
                await asyncio.sleep(0.03)
                self.assertFalse(shutdown.done())
                self.assertFalse(generation.done())
                operation_status = query_value(self, 'SELECT status FROM improvement_operations')
                self.assertEqual(operation_status, 'completed')
            finally:
                gate.open()
            await asyncio.wait_for(shutdown, 10)
            with self.assertRaisesRegex(RuntimeError, 'closed'):
                await generation
        assert_drafts(self, 0, 0, 0)

    async def test_cancel_of_completed_native_role_fences_a_pending_publication(self):
        service = await self.service()
        publish = service._publish

        def cancel_then_publish(principal, payload, event_key, begun, product, batch, basis=None):
            current = self.execution.get(principal, product['row']['id'])
            self.execution.cancel(
                principal,
                current['operation_id'],
                expected_generation=current['generation'],
                event_key='owner-cancel-completed-proposer',
            )
            return publish(principal, payload, event_key, begun, product, batch, basis)

        with patch.object(service, '_publish', side_effect=cancel_then_publish):
            with self.assertRaises(improvement_store.ConflictError):
                await self.generate(service)
        assert_drafts(self, 0, 0, 0)

    async def test_two_real_drafts_preserve_the_existing_owner_region_without_new_grants(self):
        grand_total = self.body_patch('Retain owner rules.\nCheck the document grand total.\n')
        service = await self.service([patch_batch(self.body_patch(), grand_total)])
        whole_body = self.body_patch()
        owner_region = self.f.plans.authoring.declare_region(
            self.owner,
            PLAN_ID,
            whole_body['base_revision_id'],
            whole_body['start'],
            whole_body['end'],
            expected_target_generation=1,
            event_key='existing-owner-generated-region',
        )
        answer = await self.generate(service)
        self.assertEqual(answer['status'], 'proposals_staged', answer)
        assert_drafts(self, 2, 2, 1)
        with closing(self.assets.store._conn()) as db:
            rows = db.execute(
                'SELECT authority_id FROM improvement_skill_candidates ORDER BY ordinal'
            ).fetchall()
        # Both drafts reuse the owner's region; no extra authority row is granted.
        self.assertEqual([row[0] for row in rows], [owner_region['authority_id']] * 2)
        authority_count = query_value(
            self, 'SELECT count(*) FROM improvement_candidate_authorities'
        )
        self.assertEqual(authority_count, 1)
        assert_skill_untouched(self)

    async def test_unqualified_preflight_creates_no_role_operation_or_call(self):
        service = await self.service()
        with patch(VERIFY_PATH, return_value={'supported': False}):
            with self.assertRaisesRegex(ValueError, 'native_unavailable'):
                await self.generate(service)
        self.assertEqual(query_value(self, OPERATION_COUNT), 0)
        call_count = query_value(
            self, "SELECT count(*) FROM agent_calls WHERE purpose='improve_propose'"
        )
        self.assertEqual(call_count, 0)
        assert_drafts(self, 0, 0, 0)

    async def test_missing_native_inventory_cannot_be_repaired_into_permission(self):
        service = await self.service()
        build_adapter = self.runner.adapter_factory

        def adapter_without_tool_list(*args, **kwargs):
            adapter = build_adapter(*args, **kwargs)
            stream = adapter.execute

            async def strip_tools(*values):
                async with aclosing(stream(*values)) as packets:
                    async for received in packets:
                        packet = copy.deepcopy(received)
                        event = packet['event'] if packet['type'] == 'engine_event' else None
                        if event is not None and event['type'] == 'native_system':
                            event['data'].pop('tools', None)
                        yield packet

            adapter.execute = strip_tools
            return adapter

        self.runner.adapter_factory = adapter_without_tool_list
        with self.assertRaisesRegex(PermissionError, 'native_evidence'):
            await self.generate(service)
        assert_drafts(self, 0, 0, 0)
        self.assertEqual(query_value(self, OPERATION_COUNT), 1)

    async def test_one_manual_slot_and_two_same_key_callers_only_create_the_last_real_draft(self):
        service = await self.service()
        manual = self.body_patch('Retain owner rules.\nCheck manually chosen totals.\n')
        self.f.plans.authoring.stage(
            self.owner, PLAN_ID, manual, event_key='manual-before-generated-last-slot'
        )
        results = await asyncio.gather(self.generate(service), self.generate(service))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]['status'], 'proposals_staged', results[0])
        assert_drafts(self, 2, 1, 1)
        self.assertEqual(results[0]['candidates'][0]['ordinal'], 2)
        assert_model_calls(self, 1)


class GenerationJsonTests(unittest.TestCase):
    def test_duplicate_json_fields_are_not_a_valid_closed_model_output(self):
        from improvement_generation_protocol import parse_generation_output

        kind_given_twice = (
            '{"version":1,"kind":"not_a_target_defect","kind":"patches",'
            '"reason":"x","evidence_refs":[]}'
        )
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            parse_generation_output(kind_given_twice, {})

    def test_proposer_and_repair_receive_the_complete_closed_body_patch_contract(self):
        import improvement_generation_protocol as protocol

        tuning = {'version': 1, 'kind': 'authorized_tuning', 'candidate_limit': 2}
        proposer_contract = json.loads(protocol.render_proposer_input(tuning))['output_contract']
        patch_schema = proposer_contract['patch_manifest']
        for field in PATCH_FIELDS:
            self.assertIn(field, patch_schema['required'])
        self.assertFalse(patch_schema['additionalProperties'])
        repair_request = {
            'authorized_input': tuning,
            'invalid_output': 'untrusted',
            'candidate_limit': 2,
        }
        repair_contract = json.loads(protocol.render_repair_input(repair_request))[
            'output_contract'
        ]
        self.assertEqual(repair_contract, proposer_contract)


if __name__ == '__main__':
    unittest.main()
