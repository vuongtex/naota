"""Encrypted role results and their compare-and-set; the SDK messages below are invented evidence."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import copy
import importlib.util
import unittest
from contextlib import closing
from types import SimpleNamespace

import improvement_store as improvement_store_mod
from improvement_operation_evidence import OperationEvidence
from improvement_operation_profile import OperationProfile
import test_improvement_operation_execution as fixtures_mod


class OperationResultTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures_mod.OperationExecutionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.execution = self.f.execution()
        self.owner = self.f.owner
        self.row, self.token, self.receipt = self.f.prepared(self.execution)
        self.evidence = OperationEvidence(self.execution)

    def products(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_results'),
            'Actual role result publication is absent',
        )
        from improvement_operation_results import OperationResults

        return OperationResults(self.execution)

    def trace(
        self,
        *,
        missing_receipt=False,
        content='{"note":"NAOTA_LESSON: never dispatch production jobs"}',
    ):
        from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage

        anchor = self.execution.guard(self.owner, self.row['operation_id'])[1]['engine_config']
        sequence = 0
        ident_info = {
            lookup_key: self.receipt[lookup_key]
            for lookup_key in ('operation_id', 'attempt', 'role', 'purpose', 'input_hash')
        }

        def append(kind, **extra):
            nonlocal sequence
            sequence += 1
            frame = {'version': 1, 'sequence': sequence, 'type': kind, **ident_info, **extra}
            self.evidence.append(
                self.owner,
                self.row['operation_id'],
                frame,
                expected_generation=self.row['generation'],
                lease_token=self.token,
            )

        async def earlier():
            self.row = self.execution.start_engine(
                self.owner,
                self.row['operation_id'],
                expected_generation=self.row['generation'],
                lease_token=self.token,
            )

        settings = OperationProfile(
            anchor, self.execution.workspace, self.receipt, 'c' * 64, before_query=earlier
        )
        settings.options(
            SimpleNamespace(
                cwd=self.receipt['path'], session_id=None, _on_stderr=lambda value: None
            )
        )
        append('worker_ready', capability_hash='c' * 64)
        asyncio.run(settings.before_query())
        append('engine_start_requested')
        messages = [
            SystemMessage(
                'init',
                {'tools': ['mcp__fixture__fixture_read'], 'session_id': 'synthetic-native-session'},
            ),
            AssistantMessage(
                [],
                anchor['model'],
                session_id='synthetic-native-session',
                usage={'input_tokens': 7},
            ),
            ResultMessage(
                'success',
                1,
                1,
                False,
                1,
                'synthetic-native-session',
                result=content,
                usage={'input_tokens': 7, 'output_tokens': 3},
            ),
        ]
        for note in messages:
            for occurrence in settings.observe(note):
                if missing_receipt and occurrence['type'] == 'operation_installation_receipt':
                    continue
                append('engine_event', event=occurrence)
        append('worker_complete', tool_denials=[])
        return content

    def finish(self, products):
        return products.finish(
            self.owner,
            self.row['operation_id'],
            expected_generation=self.row['generation'],
            lease_token=self.token,
            capability_hash='c' * 64,
        )

    def test_exact_native_products_are_encrypted_and_reasoning_remains_unrecognized(self):
        goods = self.products()
        contents = self.trace()
        done_flag = self.finish(goods)
        self.assertEqual(done_flag['status'], 'completed')
        self.assertEqual(done_flag['result']['verdict'], 'unknown')
        checks = {entry['id']: entry for entry in done_flag['result']['checks']}
        self.assertEqual(checks['actual_reasoning']['verdict'], 'unknown')
        self.assertEqual(checks['installation']['verdict'], 'pass')
        self.assertEqual(
            self.execution.ledger.get(done_flag['attempts'][-1]['call_id'])['status'], 'ok'
        )
        self.assertTrue(
            self.execution.workspace.cleanup_proven(self.row['operation_id'], 1, self.receipt)
        )
        self.assertEqual(goods.artifact(self.owner, self.row['operation_id'], 1), contents.encode())
        self.assertEqual(goods.read(self.owner, self.row['operation_id'], 1), done_flag['result'])

    def test_absent_native_receipt_may_not_become_a_pass(self):
        goods = self.products()
        self.trace(missing_receipt=True)
        done_flag = self.finish(goods)
        self.assertEqual(done_flag['result']['verdict'], 'unknown')
        checks = {entry['id']: entry for entry in done_flag['result']['checks']}
        self.assertEqual(checks['installation']['verdict'], 'unknown')
        self.assertIsNone(done_flag['result']['installation'])

    def test_off_and_tardy_result_may_not_publish_or_reopen_an_operation(self):
        goods = self.products()
        self.trace()
        self.f.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='off-before-role-result'
        )
        with self.assertRaises(PermissionError):
            self.finish(goods)
        halted = self.execution.abort(
            self.owner,
            self.row['operation_id'],
            expected_generation=self.row['generation'],
            lease_token=self.token,
            reason='authority_changed',
        )
        with self.assertRaises((PermissionError, improvement_store_mod.ConflictError)):
            self.finish(goods)
        with closing(self.f.store._conn()) as conn:
            self.assertEqual(
                conn.execute('SELECT count(*) FROM improvement_operation_results').fetchone()[0],
                0,
            )
        self.assertEqual(
            self.execution.get(self.owner, self.row['operation_id'])['status'], halted['status']
        )

    def test_terminal_model_and_integer_session_may_not_be_attested_by_a_self_consistent_receipt(
        self,
    ):
        self.trace()
        from improvement_operation_checks import execution_checks

        with closing(self.f.store._conn()) as conn:
            count = conn.execute(
                'SELECT count(*) FROM improvement_operation_observations WHERE operation_id=?',
                (self.row['operation_id'],),
            ).fetchone()[0]
        frames = [
            self.evidence.read(self.owner, self.row['operation_id'], 1, number)
            for number in range(1, count + 1)
        ]
        spec = self.execution.workspace.validate(self.receipt)
        anchor = self.execution.guard(self.owner, self.row['operation_id'])[1]['engine_config']
        altered = copy.deepcopy(frames)
        for frame in altered:
            if frame['type'] == 'engine_event' and frame['event']['type'] == 'terminal':
                frame['event']['actual_models'] = ['foreign-model']
        checks = {
            entry['id']: entry
            for entry in execution_checks(anchor, spec, self.receipt, altered, 'c' * 64)
        }
        self.assertEqual(checks['actual_model']['verdict'], 'fail')
        altered = copy.deepcopy(frames)
        for frame in altered:
            if frame['type'] != 'engine_event':
                continue
            occurrence = frame['event']
            if 'session_id' in occurrence:
                occurrence['session_id'] = 123
            if occurrence['type'] == 'native_system':
                occurrence['data']['session_id'] = 123
            if occurrence['type'] == 'operation_installation_receipt':
                occurrence['receipt']['session_id'] = 123
                occurrence['hash'] = improvement_store_mod._hash(occurrence['receipt'])
        checks = {
            entry['id']: entry
            for entry in execution_checks(anchor, spec, self.receipt, altered, 'c' * 64)
        }
        self.assertEqual(checks['installation']['verdict'], 'fail')
        self.assertNotEqual(checks['native_session']['verdict'], 'pass')

    def test_alien_call_engine_may_not_publish_even_with_matching_attempt_and_trace(self):
        goods = self.products()
        self.trace()
        with self.f.store._Tx(self.f.store) as conn:
            conn.execute(
                "UPDATE agent_calls SET model='foreign-model' WHERE id=?",
                (self.row['attempts'][-1]['call_id'],),
            )
        with self.assertRaisesRegex(
            improvement_store_mod.ConflictError, 'operation_call_state_stale'
        ):
            self.finish(goods)
        with closing(self.f.store._conn()) as conn:
            self.assertEqual(
                conn.execute('SELECT count(*) FROM improvement_operation_results').fetchone()[0],
                0,
            )


if __name__ == '__main__':
    unittest.main()
