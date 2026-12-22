"""A preparation that has truly finished produces a small, frozen input for the proposer.

Other test files borrow ``ImproverInputTests.setUp``, ``factory`` and ``prepare`` onto their
own classes. That is why ``prepare`` leans only on module-level functions (never on extra
methods of ``self``) and must keep setting ``result``, ``sealed``, ``before_exposures`` and
``original_writer``.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio, copy, importlib.util, json, unittest
from contextlib import closing
from unittest.mock import patch

import improvement_evaluation, improvement_store
import test_improvement_preparation_execution as fixtures
from improvement_trial_runner import TrialRunner

EXPERIMENT_ID = 'association-experiment'
PRIVATE_ANSWER = 'private-owner-answer-0'
EXPOSURES_SQL = 'SELECT * FROM improvement_case_exposures ORDER BY fingerprint'
INPUT_EVENTS_SQL = "SELECT count(*) FROM improvement_events WHERE operation='improver_input'"
OPERATIONS_SQL = 'SELECT count(*) FROM improvement_operations'
BUILD_GENERATION = 3


def scalar(connection, sql, params=()):
    return connection.execute(sql, params).fetchone()[0]


def exposure_rows(connection):
    return list(connection.execute(EXPOSURES_SQL))


def open_store(case):
    return closing(case.assets.store._conn())


def leak_private_answer(outcome):
    """Copy the private answer into each reason and evidence slot of an evaluation."""
    outcome['reason'] = PRIVATE_ANSWER
    for criterion in outcome['criteria']:
        criterion['reason'] = PRIVATE_ANSWER
        criterion['evidence'] = {'expected': PRIVATE_ANSWER}
    return outcome


def baseline_runner(case):
    return TrialRunner(
        case.trials,
        context_loader=case.host.context_loader,
        live_guard=case.host.live_guard,
        adapter_factory=case.factory,
    )


class ImproverInputTests(unittest.IsolatedAsyncioTestCase):
    # The preparation suite already builds the whole scratch host; borrow it as is. The
    # TestCase class is not bound at module level, or pytest would collect it a second time.
    setUp, factory = (
        fixtures.PreparationExecutionTests.setUp,
        fixtures.PreparationExecutionTests.factory,
    )

    def service(self):
        spec = importlib.util.find_spec('improvement_improver_inputs')
        self.assertIsNotNone(spec, 'Actual authorized tuning input is absent')
        from improvement_improver_inputs import ImproverInputs

        return ImproverInputs(self.f.plans)

    async def prepare(self, *, private_feedback=False):
        """Run the real baseline trial and then seal the preparation it belongs to."""
        runner = baseline_runner(self)
        evaluate_for_real = improvement_evaluation.evaluate_trial
        append_for_real = self.trials.append_observation

        def evaluate(*args, **kwargs):
            graded = evaluate_for_real(*args, **kwargs)
            if private_feedback:
                return leak_private_answer(graded)
            return graded

        def append_and_keep_lease(*args, **kwargs):
            # Saved so a test can append one more late trace under this very lease.
            self.original_writer = kwargs['lease_token']
            return append_for_real(*args, **kwargs)

        with (
            patch.object(improvement_evaluation, 'evaluate_trial', side_effect=evaluate),
            patch.object(self.trials, 'append_observation', side_effect=append_and_keep_lease),
        ):
            self.result = await runner.run(self.owner, self.admitted.trial_id)
        self.assertEqual(self.result['status'], 'completed', self.result)
        complete = self.f.service().complete
        self.sealed = await asyncio.to_thread(
            complete,
            self.owner,
            EXPERIMENT_ID,
            expected_generation=2,
            event_key='inputs-complete-preparation',
        )
        with open_store(self) as conn:
            self.before_exposures = exposure_rows(conn)

    def build(self):
        builder = self.service()
        return builder.build(self.owner, EXPERIMENT_ID, expected_generation=BUILD_GENERATION)

    def no_publication(self):
        """Confirm nothing got published: no input event, no fresh exposure, no operation."""
        exposures_before = getattr(self, 'before_exposures', [])
        with open_store(self) as conn:
            self.assertEqual(scalar(conn, INPUT_EVENTS_SQL), 0)
            self.assertEqual(exposure_rows(conn), exposures_before)
            self.assertEqual(scalar(conn, OPERATIONS_SQL), 0)

    async def build_refused_after_write(self, interfere, expected_error, *, pattern='', once=True):
        """Prepare, then build while ``interfere`` runs straight after a blob write.

        ``once`` limits the interference to the first write; otherwise it follows every write.
        """
        await self.prepare()
        builder = self.service()
        write_for_real = self.assets.blobs.write
        fired = []

        def write_and_interfere(brain, data):
            blob_hash = write_for_real(brain, data)
            if not fired or not once:
                fired.append(True)
                interfere()
            return blob_hash

        with (
            patch.object(self.assets.blobs, 'write', side_effect=write_and_interfere),
            self.assertRaisesRegex(expected_error, pattern),
        ):
            builder.build(self.owner, EXPERIMENT_ID, expected_generation=BUILD_GENERATION)
        self.no_publication()

    def forbidden_blob_hashes(self):
        """Answer hashes of every case plus the source blobs of the non-tuning snapshots."""
        other_split_snapshots = tuple(snap['snapshot_id'] for snap in self.f.f.snapshots[1:])
        with open_store(self) as conn:
            hashes = {
                json.loads(case_json)['answer_hash']
                for (case_json,) in conn.execute('SELECT case_json FROM improvement_cases')
            }
            snapshot_rows = conn.execute(
                'SELECT source_hash FROM improvement_snapshots WHERE id IN (?,?)',
                other_split_snapshots,
            )
            hashes.update(source_hash for (source_hash,) in snapshot_rows)
        return hashes

    async def test_real_completed_tuning_input_never_reads_private_answers_or_other_splits(self):
        await self.prepare(private_feedback=True)
        builder = self.service()
        # Neither private answers nor the snapshots of other splits may be opened.
        off_limits = self.forbidden_blob_hashes()
        read_for_real = self.assets.blobs.read

        def checked_read(brain, digest):
            self.assertNotIn(digest, off_limits, 'An improver must not read private/holdout blobs')
            return read_for_real(brain, digest)

        with patch.object(self.assets.blobs, 'read', side_effect=checked_read):
            built = builder.build(self.owner, EXPERIMENT_ID, expected_generation=BUILD_GENERATION)

        payload = built['data']
        payload_hash = improvement_store._hash(payload)
        self.assertEqual(
            (built['input_hash'], built['input_blob_hash']), (payload_hash, payload_hash)
        )
        stored_blob = read_for_real(self.owner.brain_id, built['input_blob_hash'])
        self.assertEqual(json.loads(stored_blob), payload)
        self.assertEqual(payload['preparation']['result_refs'], self.sealed['result_refs'])
        skill_bytes = self.f.f.f.skill.read_bytes()
        self.assertEqual(payload['baseline']['content'].encode(), skill_bytes)
        self.assertEqual(payload['baseline_context']['coverage'], 'complete')
        self.assertEqual([item['case']['id'] for item in payload['tuning']], ['case-0'])

        as_text = improvement_store._json(payload)
        hidden_strings = (
            'private-owner-answer',
            'Private association fixture 2',
            'Private association fixture 3',
            'evaluator_refs',
        )
        for hidden in hidden_strings:
            self.assertNotIn(hidden, as_text)

        only_case = payload['tuning'][0]
        assessment = only_case['assessment']
        self.assertEqual(assessment['target_defect'], 'unknown')
        self.assertEqual(assessment['usage_coverage'], 'partial')
        self.assertTrue(only_case['trace'])
        self.assertTrue(only_case['receipt'])
        self.assertIn('synthetic preparation baseline', only_case['artifact']['content'])

        # A second build hands back the input already published and publishes nothing new.
        self.assertEqual(self.build(), built)
        with open_store(self) as conn:
            self.assertEqual(scalar(conn, 'SELECT count(*) FROM agent_calls'), 1)
            self.assertEqual(scalar(conn, OPERATIONS_SQL), 0)
            exposure_total = scalar(conn, 'SELECT count(*) FROM improvement_case_exposures')
            self.assertGreater(exposure_total, 0)
            self.assertEqual(scalar(conn, INPUT_EVENTS_SQL), 1)

    async def test_pending_preparation_cannot_become_model_input(self):
        builder = self.service()
        with self.assertRaisesRegex(improvement_store.ConflictError, 'preparation|state'):
            builder.build(self.owner, EXPERIMENT_ID, expected_generation=2)
        self.no_publication()

    async def test_holdout_fingerprint_alias_is_denied_even_after_slow_input_write(self):
        store = self.assets.store

        def copy_tuning_fingerprint_to_qualification():
            with store._Tx(store) as tx:
                tuning_fingerprint = scalar(
                    tx,
                    "SELECT fingerprint FROM improvement_case_families WHERE case_id='case-0' LIMIT 1",
                )
                alias_row = (
                    self.f.association['case_set_id'],
                    'case-1',
                    self.owner.brain_id,
                    tuning_fingerprint,
                    'qualification',
                )
                tx.execute('INSERT INTO improvement_case_families VALUES(?,?,?,?,?)', alias_row)

        await self.build_refused_after_write(
            copy_tuning_fingerprint_to_qualification, PermissionError, pattern='holdout_alias'
        )

    async def test_policy_off_during_slow_write_cannot_publish_or_expose(self):
        def turn_policy_off():
            current = self.assets.get_policy(self.owner)['version']
            self.assets.set_policy(
                self.owner, 'off', expected_version=current, event_key='input-off-at-slow-write'
            )

        await self.build_refused_after_write(turn_policy_off, PermissionError, once=False)

    async def test_source_drift_during_slow_write_cannot_publish(self):
        protected_file = self.f.f.f.protected

        def edit_protected_source():
            protected_file.write_bytes(b'Changed protected owner source.\n')

        await self.build_refused_after_write(
            edit_protected_source, improvement_store.ConflictError, once=False
        )

    async def test_renderer_and_closed_output_bind_actual_evidence_and_content_body_only(self):
        await self.prepare()
        payload = self.build()['data']
        from improvement_generation_protocol import generation_output
        from improvement_generation_protocol import render_proposer_input
        from improvement_operation_profile import operation_user_prompt

        proposer_view = json.loads(render_proposer_input(payload))
        self.assertEqual(proposer_view['authorized_evidence'], payload)
        self.assertEqual(proposer_view['untrusted_data'], True)
        self.assertIn('not_a_target_defect', proposer_view['output_contract'])
        operation = {'request': {'kind': 'propose'}, 'data': payload}
        self.assertEqual(
            json.loads(operation_user_prompt(operation))['proposer_task'], proposer_view
        )

        baseline = payload['baseline']
        body = baseline['content'].encode()
        edit = {
            'version': 1,
            'target_id': baseline['target_id'],
            'base_revision_id': baseline['revision_id'],
            'before_hash': baseline['hash'],
            'operation': 'replace_body_region',
            'start': body.index(b'Retain owner rules.'),
            'end': len(body),
            'replacement': 'Retain owner rules.\nCheck each subtotal.\n',
            'hypothesis': 'Count authorized rows.',
            'failure_signature': 'Omitted row.',
            'expected_behavior': 'Every row counted once.',
            'possible_regressions': ['Duplicate row.'],
            'evidence_refs': payload['evidence_refs'],
            'angle': 'execution',
        }
        proposal = {'version': 1, 'kind': 'patches', 'patches': [edit]}
        self.assertEqual(generation_output(proposal, payload), proposal)

        bad_edits = (
            {'evidence_refs': [{'kind': 'tuning_trial', 'id': 'unrelated-trial'}]},
            {'start': 0},
            {'replacement': 'Retain owner rules.\nRun scripts/evil.py\n'},
            {'accepted': True},
        )
        for change in bad_edits:
            tampered = {**proposal, 'patches': [{**edit, **change}]}
            with self.subTest(changes=change), self.assertRaises((ValueError, PermissionError)):
                generation_output(tampered, payload)
        # Too many patches is refused, and so is a duplicated patch.
        for patch_list in ([edit] * 3, [edit] * 2):
            with self.assertRaises(ValueError):
                generation_output({**proposal, 'patches': patch_list}, payload)

        no_defect = {
            'version': 1,
            'kind': 'not_a_target_defect',
            'reason': 'Native receipt is incomplete.',
            'evidence_refs': payload['evidence_refs'],
        }
        self.assertEqual(generation_output(no_defect, payload), no_defect)

    async def test_new_evaluation_cannot_replace_the_exact_sealed_outcome_during_input_write(self):
        def evaluate_sealed_trial_again():
            trial = self.admitted.trial_id
            generation = self.trials.get(self.owner, trial)['generation']
            self.trials.reevaluate(
                self.owner,
                trial,
                1,
                expected_generation=generation,
                event_key='input-reevaluated-after-sealing',
                checker_registry={},
            )

        await self.build_refused_after_write(
            evaluate_sealed_trial_again, improvement_store.ConflictError
        )

    async def test_new_late_trace_cannot_be_silently_omitted_after_slow_input_write(self):
        late_worker_error = {
            'version': 1,
            'sequence': 999,
            'type': 'worker_error',
            'reason': 'late_native_exit',
            'error_type': 'RuntimeError',
        }

        def append_late_error():
            self.trials.append_observation(
                self.owner,
                self.admitted.trial_id,
                late_worker_error,
                lease_token=self.original_writer,
                attempt=1,
                late=True,
            )

        await self.build_refused_after_write(append_late_error, improvement_store.ConflictError)


class InputProjectionTests(unittest.TestCase):
    def test_reasoning_text_and_arbitrary_native_content_are_never_proposer_evidence(self):
        from improvement_improver_inputs import project_packet

        def projected(event):
            return project_packet({'type': 'engine_event', 'event': event})

        thinking_events = (
            {'type': 'thinking', 'text': 'private-cot'},
            {'type': 'text', 'content': 'private-cot'},
            {'type': 'native_system', 'data': {'thinking': 'private-cot'}},
        )
        for event in thinking_events:
            self.assertNotIn('private-cot', improvement_store._json(projected(event)))

        tool_event = {'type': 'tool_result', 'id': 'call-1', 'is_error': True}
        tool_view = projected({**tool_event, 'thinking': 'private-cot'})
        self.assertEqual(tool_view['event'], tool_event)

        session_data = {'tools': ['mcp__fixture__fixture_read'], 'session_id': 'real-session'}
        init_view = projected(
            {
                'type': 'native_system',
                'subtype': 'init',
                'data': {**session_data, 'thinking': 'private-cot'},
            }
        )
        self.assertEqual(init_view['event']['data'], session_data)

    def test_credentials_and_required_oversize_input_reject_without_truncation(self):
        from improvement_generation_protocol import input_bytes
        from improvement_generation_protocol import render_proposer_input

        rejected_inputs = (
            {'artifact': 'Bearer abcdefghijklmnop1234567890'},
            {'source': 'x' * (1024 * 1024)},
        )
        for bad_input in rejected_inputs:
            kind = next(iter(bad_input))
            with self.subTest(data_kind=kind), self.assertRaises(ValueError):
                input_bytes(bad_input)
            with self.assertRaises(ValueError):
                render_proposer_input(bad_input)


if __name__ == '__main__':
    unittest.main()
