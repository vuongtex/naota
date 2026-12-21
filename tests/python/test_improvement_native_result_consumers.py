"""Publishing results over the real encrypted SQLite store, driven by invented native traces.

Downstream tests use ``NativeOperationResultTests`` as the producer of their input: they
call ``setUp``, ``prepare_trace`` and ``finish``, then read ``execution``, ``results``,
``owner``, ``identifier`` and ``content``. Those names must therefore stay as they are.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import json
import time
import unittest
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch

import improvement_store as store_module
from improvement_blobs import AssetUnavailable
from improvement_native_decisions import NativeImageDecisionStore, attempt_scope
from improvement_operation_evidence import OperationEvidence
from improvement_operation_profile import OperationProfile
from improvement_operation_results import OperationResults
import test_improvement_operation_execution as operation_execution_tests
import test_improvement_operation_profile2 as profile2_tests
import test_improvement_native_trace_checks as trace_checks

CAPABILITY = 'c' * 64
TRIAL_CAPABILITY = 'd' * 64
OPERATION_CONTENT = '{"value":"日本語\\r\\n"}\r\n'
TRIAL_CONTENT = '{"value":"trial Unicode 日本語"}\r\n'
COLD_HISTORY_MESSAGE = 'cold history cannot warm sources'
# Engine settings a trial profile is built from.
TRIAL_PROFILE_KEYS = ('provider', 'model', 'reasoning', 'cli_path', 'sdk_version')


def _engine_stub(cwd):
    """Just enough of an SDK engine for ``profile.options()`` to inspect."""
    return SimpleNamespace(cwd=cwd, session_id=None, _on_stderr=lambda _line: None)


def _observe_run(profile, session, tools, model, content):
    """Push an init, one assistant turn and a successful result through the profile.

    Returns the events the profile produced, in order.
    """
    from claude_agent_sdk import SystemMessage, AssistantMessage, ResultMessage

    messages = (
        SystemMessage(subtype='init', data={'session_id': session, 'tools': tools}),
        AssistantMessage(content=[], model=model, session_id=session),
        ResultMessage(
            subtype='success',
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=1,
            session_id=session,
            result=content,
        ),
    )
    events = []
    for message in messages:
        events += profile.observe(message)
    return events


def _by_id(checks):
    return {check['id']: check for check in checks}


class NativeOperationResultTests(unittest.TestCase):
    def setUp(self):
        operation_case = operation_execution_tests.OperationExecutionTests()
        operation_case.setUp()
        self.addCleanup(operation_case.doCleanups)
        self.fixture = operation_case
        self.execution = execution = operation_case.execution()
        genuine_materialize = execution.materialize

        # Only this test lifts the input to version 2; product code never upgrades the emitter.
        self.enterContext(
            patch.object(
                execution,
                'materialize',
                side_effect=lambda *a, **kw: {**genuine_materialize(*a, **kw), 'version': 2},
            )
        )
        self.row, self.token, self.workspace = operation_case.prepared(execution)
        self.owner = operation_case.owner
        self.identifier = self.row['operation_id']
        self.pin = execution.guard(self.owner, self.identifier)[1]['engine_config']
        self.manifest = execution.workspace.validate(self.workspace)
        self.evidence = OperationEvidence(execution)
        self.results = OperationResults(execution)
        self.profile = OperationProfile(
            self.pin,
            execution.workspace,
            self.workspace,
            CAPABILITY,
            before_query=self._start_engine,
        )
        with patch(
            'improvement_native_profile.NativeProfileBinding',
            profile2_tests.EngineeringOperationBinding,
        ):
            self.profile.bind_native_runtime(
                object(), environment={'engineering': 'binding seam only'}
            )
        self.profile.options(_engine_stub(self.workspace['path']))
        asyncio.run(self.profile.before_query())

    async def _start_engine(self):
        self.row = self.execution.start_engine(
            self.owner,
            self.identifier,
            expected_generation=self.row['generation'],
            lease_token=self.token,
        )

    def _lease_kwargs(self):
        return {'expected_generation': self.row['generation'], 'lease_token': self.token}

    def _assert_lease_held(self, connection):
        self.execution._leased(
            connection, self.owner, self.identifier, self.row['generation'], self.token, time.time()
        )

    def prepare_trace(self, *, denied=False, persist=True):
        profile = self.profile
        input_hash = self.manifest['request']['input_hash']
        system_prompt = profile.system_prompt
        draft = trace_checks.trace(
            'operation', self.workspace, self.pin, system_prompt=system_prompt
        )
        profile._native_binding.delivery = trace_checks.delivery(
            'operation', self.workspace, draft, profile.user_prompt(), input_hash
        )
        self.content = OPERATION_CONTENT
        events = _observe_run(
            profile, 'session-a', trace_checks.TOOLS[:1], self.pin['model'], self.content
        )
        self.packets = trace_checks.trace(
            'operation', self.workspace, self.pin, events, system_prompt
        )
        bodies = (packet['body'] for packet in self.packets)
        ready_body = next(body for body in bodies if body['type'] == 'worker_ready')
        ready_body['capability_hash'] = CAPABILITY
        self.scope = attempt_scope(
            kind='operation',
            brain_id=self.owner.brain_id,
            receipt=self.workspace,
            config_pin=self.pin,
            capability_hash=CAPABILITY,
        )
        from improvement_native_trace_checks import validate_native_trace

        self.validated = validate_native_trace(
            self.packets,
            kind='operation',
            receipt=self.workspace,
            pin=self.pin,
            capability_hash=CAPABILITY,
            system_prompt=system_prompt,
            user_prompt=profile.user_prompt(),
            data_hash=input_hash,
        )
        if persist:
            self._persist_decisions(denied)
        for packet in self.packets:
            self.evidence.append(self.owner, self.identifier, packet, **self._lease_kwargs())

    def _persist_decisions(self, deny_query):
        decision_store = NativeImageDecisionStore(self.execution.assets)

        def current_decision(connection, joined):
            self._assert_lease_held(connection)
            if deny_query and joined['purpose'] == 'query':
                return 'deny'
            return 'allow'

        for joined in self.validated['joins']:
            decision_store.persist(
                self.owner, joined, scope_hash=self.scope, current=current_decision
            )

    def finish(self):
        return self.results.finish(
            self.owner, self.identifier, **self._lease_kwargs(), capability_hash=CAPABILITY
        )

    def test_actual_operation_result_consumes_drained_history_and_four_cold_durable_allows(self):
        self.prepare_trace()
        finished = self.finish()
        report = self.results.read(self.owner, self.identifier, 1)
        self.assertEqual(finished['status'], 'completed')
        self.assertEqual(report['version'], 2)
        stored_artifact = self.results.artifact(self.owner, self.identifier, 1)
        self.assertEqual(stored_artifact.decode(), self.content)
        checks = _by_id(report['checks'])
        passing = ('completion', 'installation', 'native_authorization', 'native_input_delivery')
        for check_id in passing:
            self.assertEqual(checks[check_id]['verdict'], 'pass', checks)
        for check_id in ('actual_reasoning', 'native_qualification'):
            self.assertEqual(checks[check_id]['verdict'], 'unknown')

    def test_missing_actual_durable_decision_refuses_publication_without_settling_call(self):
        self.prepare_trace(persist=False)
        with self.assertRaises(PermissionError):
            self.finish()
        latest_call_id = self.row['attempts'][-1]['call_id']
        self.assertEqual(self.execution.ledger.get(latest_call_id)['status'], 'running')

    def test_denied_actual_durable_query_refuses_successful_publication(self):
        self.prepare_trace(denied=True)
        with self.assertRaises(PermissionError):
            self.finish()

    def test_final_transaction_rereads_actual_encrypted_decisions(self):
        self.prepare_trace()
        execution = self.execution
        genuine_write = execution.blobs.write
        tampered = []

        def deny_query_in_sql(connection):
            final_join = self.validated['joins'][-1]
            event_key = 'native-image:' + store_module._hash(
                [self.scope, final_join['launch_nonce'], 'query']
            )
            # Tampering with SQL directly, deliberately bypassing the immutable owner.
            connection.execute('DROP TRIGGER improvement_events_update')
            (result_json,) = connection.execute(
                'SELECT result_json FROM improvement_events WHERE event_key=?', (event_key,)
            ).fetchone()
            decision = {**json.loads(result_json), 'decision': 'deny'}
            connection.execute(
                'UPDATE improvement_events SET result_json=? WHERE event_key=?',
                (store_module._json(decision), event_key),
            )

        def write_then_tamper(brain, raw):
            written = genuine_write(brain, raw)
            if b'"trace_hashes"' in raw and not tampered:
                tampered.append(True)
                with execution.store._Tx(execution.store) as connection:
                    deny_query_in_sql(connection)
            return written

        with (
            patch.object(execution.blobs, 'write', side_effect=write_then_tamper),
            self.assertRaises((PermissionError, AssetUnavailable, store_module.ConflictError)),
        ):
            self.finish()
        self.assertTrue(tampered, 'control must reach the post-check publication boundary')

    def test_historical_read_is_cold_after_cleanup_but_still_authenticates_encrypted_history(self):
        self.prepare_trace()
        self.finish()
        execution = self.execution
        execution.workspace.cleanup_proven(self.identifier, 1, self.workspace)
        cold_guard = AssertionError(COLD_HISTORY_MESSAGE)
        with patch.object(execution.host, '_snapshot_observe', side_effect=cold_guard):
            cold_report = self.results.read(self.owner, self.identifier, 1)
        self.assertEqual(cold_report['version'], 2)
        with closing(execution.store._conn()) as connection:
            (blob_hashes_json,) = connection.execute(
                'SELECT blob_hashes_json FROM improvement_operation_observations WHERE operation_id=? ORDER BY sequence LIMIT 1',
                (self.identifier,),
            ).fetchone()
        first_blob = json.loads(blob_hashes_json)[0]
        execution.blobs._path(self.owner.brain_id, first_blob).unlink()
        with self.assertRaises(AssetUnavailable):
            self.results.read(self.owner, self.identifier, 1)


class LegacyProductStreamingTests(unittest.TestCase):
    def test_legacy_product_refusal_precedes_decrypting_later_events(self):
        import test_improvement_trials as trial_store_tests
        from improvement_trial_evidence import TrialEvidence
        from improvement_trial_products import TrialProducts

        trial_case = trial_store_tests.TrialStoreTests()
        trial_case.setUp()
        self.addCleanup(trial_case.doCleanups)
        traced = trial_case.product_trace()[0]
        genuine_decode = TrialEvidence._decode
        corrupt_at = 3

        def decode_with_bad_third_packet(reader, brain, record):
            # Packet 3 carries a broken hash. Decrypting anything after it would mean the
            # legacy owner read ahead rather than stopping at the first bad hash.
            position = record['sequence']
            if position > corrupt_at:
                raise AssertionError('legacy owner buffered future decrypted packets')
            packet = genuine_decode(reader, brain, record)
            if position == corrupt_at:
                packet['event']['hash'] = '0' * 64
            return packet

        with (
            patch.object(TrialEvidence, '_decode', decode_with_bad_third_packet),
            closing(trial_case.rs._conn()) as connection,
        ):
            trial_row = trial_case.trials._row(
                connection, trial_case.owner.brain_id, traced['trial_id']
            )
            with self.assertRaisesRegex(store_module.ConflictError, 'trial_artifact_hash_mismatch'):
                TrialProducts(trial_case.trials)._products(connection, trial_row)


import test_improvement_view_sources as view_sources_tests
import test_improvement_view_next as view_next_tests


class NativeTrialResultTests(view_sources_tests.SourceFixture, unittest.IsolatedAsyncioTestCase):
    owned_service = view_next_tests.ViewNextTests.owned_service
    admit = view_next_tests.ViewNextTests.admit

    def _prepare_workspace(self, trials, admitted):
        """Claim, materialize as version 4 and prepare.

        Returns (row, token, manifest, workspace).
        """
        trial_id = admitted.trial_id
        row = trials.claim(self.owner, trial_id, expected_generation=1)
        token = row['lease_token']
        genuine_materialization = trials._materialization
        self.enterContext(
            patch.object(
                trials,
                '_materialization',
                side_effect=lambda *a, **kw: {**genuine_materialization(*a, **kw), 'version': 4},
            )
        )
        manifest = trials.materialize(
            self.owner,
            trial_id,
            expected_generation=row['generation'],
            lease_token=token,
            baseline_context=self.host.context_loader(self.owner, admitted.request),
        )
        workspace = trials.workspace.prepare(trial_id, 1, manifest)
        row = trials.prepared(
            self.owner,
            trial_id,
            expected_generation=row['generation'],
            lease_token=token,
            receipt=workspace,
        )
        return row, token, manifest, workspace

    async def test_actual_trial4_products_finish_and_cold_read_authenticate_durable_native_history(
        self,
    ):
        from improvement_claude import ClaudeTrialAdapter, TrialProfile
        from improvement_sandbox import FixtureBroker, trial_system_prompt
        from improvement_trial_evidence import TrialEvidence
        from improvement_trial_results import TrialResults
        from improvement_native_trace_checks import validate_native_trace
        from test_improvement_trial_profile4 import EngineeringBinding

        service, _ = self.owned_service()
        trials = service.trials
        trial_supported = {'supported': True, 'capability_hash': TRIAL_CAPABILITY}
        with patch.object(ClaudeTrialAdapter, 'verify', return_value=trial_supported):
            admitted = self.admit(service)
        trial_id = admitted.trial_id
        row, token, manifest, workspace = self._prepare_workspace(trials, admitted)
        engine_config = admitted.request['engine_config']
        case_fixtures = manifest['case']['fixtures']
        profile = TrialProfile(
            {key: engine_config[key] for key in TRIAL_PROFILE_KEYS},
            FixtureBroker(case_fixtures, manifest['grant_hash']),
            trial_system_prompt(manifest),
        )
        profile.bind_installation(manifest, workspace, TRIAL_CAPABILITY)
        user_prompt = store_module._json(
            {
                'task': manifest['case']['task'],
                'fixtures': [
                    {'snapshot_id': item['snapshot_id'], 'source': item['source']}
                    for item in case_fixtures
                ],
            }
        )
        with patch('improvement_native_profile.NativeProfileBinding', EngineeringBinding):
            profile.bind_native_runtime(object(), environment={}, user_prompt=user_prompt)
        profile.options(_engine_stub(workspace['path']))
        system_prompt = profile.system_prompt
        draft = trace_checks.trace(
            workspace=workspace, configuration=engine_config, system_prompt=system_prompt
        )
        profile._native_binding.delivery = trace_checks.delivery(
            'trial', workspace, draft, user_prompt, workspace['input_hash']
        )
        events = _observe_run(
            profile, 'trial-session', trace_checks.TOOLS, engine_config['model'], TRIAL_CONTENT
        )
        packets = trace_checks.trace(
            workspace=workspace,
            configuration=engine_config,
            events=events,
            system_prompt=system_prompt,
        )
        validated = validate_native_trace(
            packets,
            kind='trial',
            receipt=workspace,
            pin=engine_config,
            capability_hash=TRIAL_CAPABILITY,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            data_hash=workspace['input_hash'],
        )
        decision_store = NativeImageDecisionStore(self.assets)
        scope = attempt_scope(
            kind='trial',
            brain_id=self.owner.brain_id,
            receipt=workspace,
            config_pin=engine_config,
            capability_hash=TRIAL_CAPABILITY,
        )
        row = trials.start_engine(
            self.owner, trial_id, expected_generation=row['generation'], lease_token=token
        )
        trial_evidence = TrialEvidence(trials)
        for packet in packets:
            trial_evidence.append(
                self.owner,
                trial_id,
                packet,
                expected_generation=row['generation'],
                lease_token=token,
            )

        def stage():
            return trials.stage_evaluation(
                self.owner, trial_id, expected_generation=row['generation'], lease_token=token
            )

        # Staging the evaluation is refused while any native image join lacks a stored decision.
        with self.assertRaises(PermissionError):
            stage()
        for joined in validated['joins']:
            decision_store.persist(
                self.owner, joined, scope_hash=scope, current=lambda connection, value: 'allow'
            )
        row = stage()
        trial_results = TrialResults(trials)
        finished = trial_results.finish(
            self.owner,
            trial_id,
            expected_generation=row['generation'],
            lease_token=token,
            capability_hash=TRIAL_CAPABILITY,
            live_guard=lambda: self.host.live_guard(self.owner, admitted.request),
            checker_registry={},
        )
        self.assertEqual(finished['status'], 'completed')
        self.assertEqual(trials.read_artifact(self.owner, trial_id, 1).decode(), TRIAL_CONTENT)
        cold_guard = AssertionError(COLD_HISTORY_MESSAGE)
        with patch.object(self.host, '_snapshot_observe', side_effect=cold_guard):
            cold_report = trial_results.read(self.owner, trial_id, 1)
        mandatory = _by_id(cold_report['mandatory'])
        for check_id in ('completion', 'native_authorization'):
            self.assertEqual(mandatory[check_id]['verdict'], 'pass')
        for check_id in ('actual_reasoning', 'native_qualification'):
            self.assertEqual(mandatory[check_id]['verdict'], 'unknown')
        with closing(self.assets.store._conn()) as connection:
            (newest_json,) = connection.execute(
                "SELECT result_json FROM improvement_events WHERE operation='native_image_decision' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        decision_blob = json.loads(newest_json)['blob_hashes'][0]
        self.assets.blobs._path(self.owner.brain_id, decision_blob).unlink()
        with self.assertRaises(AssetUnavailable):
            trial_results.read(self.owner, trial_id, 1)


if __name__ == '__main__':
    unittest.main()
