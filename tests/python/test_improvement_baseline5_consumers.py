"""The native baseline5 consumers, fed with made-up captures; no native code and no provider runs."""

import _paths  # noqa: F401  (puts server/ on sys.path)

import json
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import improvement_blobs
import improvement_claude
import improvement_native_decisions as native_decisions
import improvement_native_trace_checks as trace_checks
import improvement_sandbox as sandbox
import improvement_store as IM
import improvement_trial_checks as checks
import improvement_trial_evidence
import improvement_trial_results as results_module
import test_improvement_native_runner_evidence as runner_evidence
import test_improvement_native_trace_checks as trace_fixture
import test_improvement_trial_checks as checks_fixture
import test_improvement_trial_profile4 as profile4
import test_improvement_trials as trials_fixture

AssetUnavailable = improvement_blobs.AssetUnavailable
BASELINE_POLICY = 'baseline_inline'
CAPABILITY = 'c' * 64
SDK_MCP_CONFIG = {'mcpServers': {'fixture': {'type': 'sdk', 'name': 'fixture'}}}
PIN_FIELDS = ('provider', 'model', 'reasoning', 'cli_path', 'sdk_version')


def first_body(packets, wanted):
    """Body of the first packet for which `wanted(body)` is true."""
    return next(packet['body'] for packet in packets if wanted(packet['body']))


def baseline_trace(workspace, pin, system_prompt, events=None):
    """A trial trace whose query dispatch was re-signed for the inline baseline tool policy."""
    trace = trace_fixture.trace('trial', workspace, pin, events, system_prompt)
    query = first_body(
        trace, lambda body: body['type'] == 'dispatch_observed' and body['purpose'] == 'query'
    )
    inline_tools = trace_fixture.TOOLS[:1]
    expected_policy = {
        **trace_fixture.query_policy('trial', pin, workspace, system_prompt),
        'tool_policy': BASELINE_POLICY,
        'tools': inline_tools,
    }
    query['dispatch']['argument_consistency'].update(
        tool_policy=BASELINE_POLICY,
        tools=inline_tools,
        expected_hash=IM._hash(expected_policy),
        mcp_config_hash=IM._hash(SDK_MCP_CONFIG),
    )
    query['dispatch_hash'] = IM._hash(query['dispatch'])
    return trace


def set_worker_capability(packets, capability):
    first_body(packets, lambda body: body['type'] == 'worker_ready')['capability_hash'] = capability


def user_prompt_for(manifest):
    case = manifest['case']
    fixtures = [{'snapshot_id': f['snapshot_id'], 'source': f['source']} for f in case['fixtures']]
    return IM._json({'task': case['task'], 'fixtures': fixtures})


def allow_everything(_):
    return {'decision': 'allow', 'durable_evidence_hash': 'a' * 64}


class BaselineRecordChecksTests(unittest.TestCase):
    def setUp(self):
        base = checks_fixture.TrialChecksTests()
        base.setUp()
        self.fixture = base
        manifest, workspace, receipt = base.manifest, base.workspace, base.receipt
        manifest['version'] = 5
        workspace['input_hash'] = IM._hash(manifest)
        workspace['effective_hash'] = sandbox._effective_hash(manifest)
        receipt.update(
            version=5,
            input_hash=workspace['input_hash'],
            effective_hash=workspace['effective_hash'],
        )
        system_prompt = sandbox.trial_system_prompt(manifest)
        draft = baseline_trace(workspace, base.request['engine_config'], system_prompt)
        receipt['native_input_delivery'] = trace_fixture.delivery(
            'trial', workspace, draft, user_prompt_for(manifest), workspace['input_hash']
        )
        self.rebuild()

    def rebuild(self):
        """Re-sign the receipt event and rebuild the trace after a test touched the receipt."""
        base = self.fixture
        receipt_event = {'receipt': base.receipt, 'hash': IM._hash(base.receipt)}
        base.events = [
            {**event, **receipt_event} if event['type'] == 'installation_receipt' else event
            for event in base.events
        ]
        self.packets = baseline_trace(
            base.workspace,
            base.request['engine_config'],
            sandbox.trial_system_prompt(base.manifest),
            base.events,
        )
        set_worker_capability(self.packets, base.capability)

    def check(self, reader=allow_everything):
        """Run the execution invariants and index the resulting rows by id."""
        base = self.fixture
        invariants = checks.execution_invariants(
            base.request,
            base.manifest,
            base.workspace,
            self.packets,
            base.capability,
            contract=base.contract,
            read_decision=reader,
        )
        return {row['id']: row for row in invariants}

    def verdict(self, row_id, reader=allow_everything):
        return self.check(reader)[row_id]['verdict']

    def test_baseline5_records_require_exact_receipt_and_delivery_without_claiming_read_or_reasoning(
        self,
    ):
        by_id = self.check()
        must_pass = (
            'materialization',
            'workspace_binding',
            'installation',
            'tool_inventory',
            'native_trace',
            'native_authorization',
            'native_input_delivery',
            'completion',
        )
        for row_id in must_pass:
            self.assertEqual(by_id[row_id]['verdict'], 'pass', by_id)
        # Baseline5 proves delivery, not that the model read or reasoned over the asset.
        for row_id in ('asset_observed_use', 'actual_reasoning', 'native_qualification'):
            self.assertEqual(by_id[row_id]['verdict'], 'unknown')
        delivery = by_id['native_input_delivery']['evidence']
        self.assertEqual(delivery['provider_acceptance'], 'unknown')

    def test_baseline_policy_requires_explicit_trial_selection_and_refuses_operation_or_pinned_default(
        self,
    ):
        base = self.fixture
        system_prompt = sandbox.trial_system_prompt(base.manifest)
        validate = trace_checks.validate_native_trace
        common = {
            'kind': 'trial',
            'receipt': base.workspace,
            'pin': base.request['engine_config'],
            'capability_hash': base.capability,
            'system_prompt': system_prompt,
            'user_prompt': 'unused',
            'data_hash': base.workspace['input_hash'],
        }
        with self.assertRaises(ValueError):
            validate(self.packets, **common)
        # Without the installation event no other delivery error can hide the policy check.
        plain = baseline_trace(base.workspace, base.request['engine_config'], system_prompt)
        set_worker_capability(plain, base.capability)
        accepted = validate(plain, **common, tool_policy=BASELINE_POLICY)
        self.assertEqual(len(accepted['joins']), 4)
        as_operation = {**common, 'kind': 'operation'}
        with self.assertRaises(ValueError):
            validate(plain, **as_operation, tool_policy=BASELINE_POLICY)
        with self.assertRaises(ValueError):
            validate(plain, **common, tool_policy='arbitrary')

    def test_rehashed_foreign_delivery_and_fake_view_receipts_cannot_pass(self):
        receipt = self.fixture.receipt
        delivery = receipt['native_input_delivery']
        delivery['native_birth'] += 1
        self.rebuild()
        self.assertEqual(self.verdict('execution_records'), 'fail')
        delivery['native_birth'] -= 1
        for field, fake in (('effective_view', {}), ('read_outcome_proofs', [])):
            receipt[field] = fake
            self.rebuild()
            self.assertEqual(self.verdict('installation'), 'fail')
            del receipt[field]

    def test_missing_delivery_and_unread_decisions_remain_unknown_and_candidate5_refuses(self):
        self.fixture.receipt['native_input_delivery'] = None
        self.rebuild()
        unread = self.check(reader=None)
        self.assertEqual(unread['native_input_delivery']['verdict'], 'unknown')
        self.assertEqual(unread['native_authorization']['verdict'], 'unknown')
        self.assertEqual(unread['completion']['verdict'], 'unknown')
        self.fixture.request['variant'] = 'candidate'
        self.assertEqual(self.verdict('execution_records'), 'fail')


class BaselineResultTests(unittest.TestCase):
    def setUp(self):
        store_case = trials_fixture.TrialStoreTests()
        store_case.setUp()
        self.addCleanup(store_case.doCleanups)
        self.f = store_case
        self.trials = store_case.trials
        self.owner = store_case.owner
        materialize = self.trials._materialization

        def as_version5(*args, **kwargs):
            return {**materialize(*args, **kwargs), 'version': 5}

        self.enterContext(
            mock.patch.object(self.trials, '_materialization', side_effect=as_version5)
        )
        self.row, self.token = store_case.prepared()
        self.identifier = self.row['trial_id']
        self.workspace = json.loads(self.stored_workspace())
        self.manifest = self.trials.workspace.validate(self.workspace)
        self.pin = store_case.request['engine_config']
        broker = sandbox.FixtureBroker(
            self.manifest['case']['fixtures'], self.manifest['grant_hash']
        )
        self.profile = improvement_claude.TrialProfile(
            {field: self.pin[field] for field in PIN_FIELDS},
            broker,
            sandbox.trial_system_prompt(self.manifest),
        )
        self.profile.bind_installation(self.manifest, self.workspace, CAPABILITY)
        self.prompt = user_prompt_for(self.manifest)
        engineering = mock.patch(
            'improvement_native_profile.NativeProfileBinding', profile4.EngineeringBinding
        )
        with engineering:
            self.profile.bind_native_runtime(object(), environment={}, user_prompt=self.prompt)
        cli_options = SimpleNamespace(
            cwd=self.workspace['path'], session_id=None, _on_stderr=lambda _: None
        )
        self.profile.options(cli_options)
        self.results = results_module.TrialResults(self.trials)

    def stored_workspace(self):
        sql = 'SELECT workspace_json FROM improvement_trial_attempts WHERE trial_id=? AND attempt=1'
        with closing(self.trials.store._conn()) as db:
            (raw,) = db.execute(sql, (self.identifier,)).fetchone()
        return raw

    def lease(self):
        return {'expected_generation': self.row['generation'], 'lease_token': self.token}

    def observe_session(self):
        """Feed the profile the three SDK messages of a short successful session."""
        from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage

        session_id = 'baseline-session'
        messages = (
            SystemMessage('init', {'session_id': session_id, 'tools': trace_fixture.TOOLS[:1]}),
            AssistantMessage([], model=self.pin['model'], session_id=session_id),
            ResultMessage('success', 1, 1, False, 1, session_id, result=self.content),
        )
        observed = []
        for message in messages:
            observed += self.profile.observe(message)
        return observed

    def prepare_trace(self, persist=True):
        system_prompt = self.profile.system_prompt
        first_pass = baseline_trace(self.workspace, self.pin, system_prompt)
        self.profile._native_binding.delivery = trace_fixture.delivery(
            'trial', self.workspace, first_pass, self.prompt, self.workspace['input_hash']
        )
        self.content = '{"value":"baseline 日本語"}\r\n'
        session_events = self.observe_session()
        self.packets = baseline_trace(self.workspace, self.pin, system_prompt, session_events)
        set_worker_capability(self.packets, CAPABILITY)
        self.validated = trace_checks.validate_native_trace(
            self.packets,
            kind='trial',
            receipt=self.workspace,
            pin=self.pin,
            capability_hash=CAPABILITY,
            system_prompt=system_prompt,
            user_prompt=self.prompt,
            data_hash=self.workspace['input_hash'],
            tool_policy=BASELINE_POLICY,
        )
        self.scope = native_decisions.attempt_scope(
            kind='trial',
            brain_id=self.owner.brain_id,
            receipt=self.workspace,
            config_pin=self.pin,
            capability_hash=CAPABILITY,
        )
        self.row = self.trials.start_engine(self.owner, self.identifier, **self.lease())
        recorder = improvement_trial_evidence.TrialEvidence(self.trials)
        for packet in self.packets:
            recorder.append(self.owner, self.identifier, packet, **self.lease())
        if persist:
            store = native_decisions.NativeImageDecisionStore(self.trials.assets)
            for join in self.validated['joins']:
                store.persist(self.owner, join, scope_hash=self.scope, current=lambda c, v: 'allow')

    def stage(self):
        self.row = self.trials.stage_evaluation(self.owner, self.identifier, **self.lease())

    def live_guard(self):
        request = self.f.request
        guard = {key: request[key] for key in ('baseline_context_hash', 'target_generations')}
        guard.update(
            (key, request['pins'][key])
            for key in ('scope_hash', 'grant_hash', 'engine_config_hash')
        )
        return guard

    def finish(self):
        return self.results.finish(
            self.owner,
            self.identifier,
            capability_hash=CAPABILITY,
            live_guard=self.live_guard,
            checker_registry={},
            **self.lease(),
        )

    def test_actual_baseline_products_results_and_cold_history_authenticate_all_four_decisions(
        self,
    ):
        self.prepare_trace()
        self.stage()
        self.assertEqual(self.finish()['status'], 'completed')
        product = self.trials.read_artifact(self.owner, self.identifier, 1)
        self.assertEqual(product.decode(), self.content)
        self.assertFalse(Path(self.workspace['path']).exists())
        result = self.results.read(self.owner, self.identifier, 1)
        by_id = {row['id']: row for row in result['mandatory']}
        for row_id in (
            'installation',
            'completion',
            'native_authorization',
            'native_input_delivery',
        ):
            self.assertEqual(by_id[row_id]['verdict'], 'pass', by_id)
        self.assertEqual(by_id['asset_observed_use']['verdict'], 'unknown')
        self.assertEqual(by_id['actual_reasoning']['verdict'], 'unknown')
        self.assertEqual(result['version'], 1)
        self.assertEqual(len(result['native_decisions']), 4)
        # Remove one stored decision blob: reading the results again has to notice it is gone.
        newest_decision = "SELECT result_json FROM improvement_events WHERE operation='native_image_decision' ORDER BY id DESC LIMIT 1"
        with closing(self.trials.store._conn()) as db:
            (decision_json,) = db.execute(newest_decision).fetchone()
        blob = json.loads(decision_json)['blob_hashes'][0]
        self.trials.blobs._path(self.owner.brain_id, blob).unlink()
        with self.assertRaises(AssetUnavailable):
            self.results.read(self.owner, self.identifier, 1)

    def test_missing_actual_baseline_decisions_refuses_products_and_keeps_call_running(self):
        self.prepare_trace(persist=False)
        with self.assertRaises(PermissionError):
            self.stage()
        latest_call = self.row['attempts'][-1]['call_id']
        self.assertEqual(self.trials.ledger.get(latest_call)['status'], 'running')

    def test_final_baseline_publication_rereads_original_decisions(self):
        self.prepare_trace()
        self.stage()
        evaluate = results_module.EVAL.evaluate_trial
        flipped = []

        def deny_last_decision():
            """Rewrite the stored decision of the last join to 'deny', behind the trigger's back."""
            last = self.validated['joins'][-1]
            key = 'native-image:' + IM._hash([self.scope, last['launch_nonce'], 'query'])
            with self.trials.store._Tx(self.trials.store) as tx:
                tx.execute('DROP TRIGGER improvement_events_update')
                (stored,) = tx.execute(
                    'SELECT result_json FROM improvement_events WHERE event_key=?', (key,)
                ).fetchone()
                tampered = {**json.loads(stored), 'decision': 'deny'}
                tx.execute(
                    'UPDATE improvement_events SET result_json=? WHERE event_key=?',
                    (IM._json(tampered), key),
                )

        def evaluate_then_tamper(*args, **kwargs):
            verdict = evaluate(*args, **kwargs)
            if not flipped:
                flipped.append(True)
                deny_last_decision()
            return verdict

        refused = (PermissionError, AssetUnavailable, IM.ConflictError)
        with (
            mock.patch.object(
                results_module.EVAL, 'evaluate_trial', side_effect=evaluate_then_tamper
            ),
            self.assertRaises(refused),
        ):
            self.finish()
        self.assertTrue(flipped)


Cases = runner_evidence.RunnerEvidenceCases


class BaselineRunnerTests(unittest.IsolatedAsyncioTestCase):
    kind = 'trial'

    def setUp(self):
        Cases.setUp(self)
        # Put the baseline5 emitter in place of the older engineering view4 one, layered over the
        # original wrapped materializer, so every real owner check keeps running.
        original = type(self.execution)._materialization.__get__(self.execution)

        def as_version5(*args, **kwargs):
            return {**original(*args, **kwargs), 'version': 5}

        self.enterContext(
            mock.patch.object(self.execution, '_materialization', side_effect=as_version5)
        )

    # Helpers and tests borrowed from the native runner evidence cases.
    guard = Cases.guard
    recorder = Cases.recorder
    adapter = Cases.adapter
    run_attempt = Cases.run_attempt
    rows = Cases.rows
    read = Cases.read
    call = Cases.call
    test_closing_global_sequence_and_usage = (
        Cases.test_active_raw_envelopes_and_closing_terminal_use_original_global_sequence
    )
    test_repeated_cancel_retains_original_closing_usage = (
        Cases.test_cancel_waits_for_closing_callback_and_keeps_usage_before_lock_release
    )
    test_revoked_closing_is_late_and_counted = (
        Cases.test_revoked_closing_batch_is_late_original_writer_history_not_current_success
    )


if __name__ == '__main__':
    unittest.main()
