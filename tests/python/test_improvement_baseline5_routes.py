"""The real baseline worker and parent routes, driven through engineering seams; no native child runs."""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio
import copy
import time
import unittest
from hashlib import sha256
from pathlib import Path
from unittest import mock

import improvement_claude as claude
import improvement_native_decisions as native_decisions
import improvement_sandbox as sandbox
import improvement_store
import improvement_worker as worker
import test_improvement_native_parent as parent_fixture
import test_improvement_native_trace_checks as captures
import test_improvement_startup2_routes as routes
import test_improvement_trial_profile4 as view_fixture
import test_improvement_trial_profile5 as profile_fixture

BASELINE_OUTPUT = {'type': 'artifact', 'content': 'Baseline output\r\n'}
FIXTURE_TOOL = 'mcp__fixture__fixture_read'
IMAGE_HASH_EXCLUDED = ('version', 'type', 'sequence', 'observation_hash')
BASELINE_POLICY = 'baseline_inline'
CAPABILITY = 'c' * 64
Session = routes.EngineeringSession
content_hash = improvement_store._hash


def installed_profile(case):
    """Install a profile5 trial; returns (profile, _, manifest, receipt) as the fixture does."""
    profile_case = profile_fixture.TrialProfileFiveTests()
    installed = profile_case.installation()
    case.addCleanup(profile_case.doCleanups)
    return installed


async def nothing(*_args):
    return None


async def collect(stream):
    return [packet async for packet in stream]


class BaselineWorkerTests(unittest.TestCase):
    setUp = routes.StartupRoutesTests.setUp

    def worker_payload(self):
        profile, _, _, receipt = installed_profile(self)
        return {
            'version': 1,
            'config_pin': profile.pin,
            'workspace_root': str(Path(receipt['path']).parents[1]),
            'receipt': receipt,
            'capability_hash': CAPABILITY,
        }

    def run_worker(self):
        payload = self.worker_payload()
        startup = routes.wire.startup('trial')
        startup['request'] = payload
        native = Session(startup, namespace='trial')
        test = self

        class BaselineEngine:
            """Stands in for the SDK client; checks the options the baseline profile hands it."""

            def __init__(self, **kwargs):
                self.cwd = kwargs['cwd']
                self.session_id = None
                self._on_stderr = lambda _line: None

            async def query(self, prompt):
                profile = self.trial_profile
                built = profile.options(self)
                test.assertEqual(built.allowed_tools, [FIXTURE_TOOL])
                test.assertEqual(set(built.mcp_servers), {'fixture'})
                policy = profile._native_binding.arguments['query_policy']
                test.assertEqual(policy['tool_policy'], BASELINE_POLICY)
                await profile.before_query()
                Session.order.append('user_query')
                yield dict(BASELINE_OUTPUT)

        async def adopt_then_run():
            await native.adopt()
            await worker.run_request(
                payload,
                mock.AsyncMock(side_effect=AssertionError('foreign ACK')),
                mock.AsyncMock(side_effect=AssertionError('foreign emit')),
                engine_factory=BaselineEngine,
                native_session=native,
            )

        no_legacy_shim = AssertionError('legacy process shim')
        with (
            mock.patch.object(routes.native, 'NativeWorkerSessionV2', Session),
            mock.patch.object(claude, 'ClaudeTrialAdapter', routes.EngineeringAdapter),
            mock.patch(
                'improvement_native_profile.NativeProfileBinding', view_fixture.EngineeringBinding
            ),
            mock.patch.object(worker, '_sdk_hidden_processes', side_effect=no_legacy_shim),
        ):
            asyncio.run(adopt_then_run())
        return native

    def test_actual_baseline_worker_binds_private_ack_fixture_only_and_closes_before_complete(self):
        native = self.run_worker()
        steps = Session.order
        for earlier, later in (
            ('static_admission', 'guarded_preflight'),
            ('verified_observation', 'worker_ready'),
            ('accounting_ack', 'user_query'),
            ('runtime_close', 'worker_complete'),
        ):
            self.assertLess(steps.index(earlier), steps.index(later))
        self.assertEqual(native.events[-2]['event'], BASELINE_OUTPUT)

    def test_wrong_typed_ack_prevents_baseline_query_and_completion(self):
        Session.wrong_ack = True
        with self.assertRaisesRegex(ValueError, 'trial_engine_start_not_acknowledged'):
            self.run_worker()
        self.assertNotIn('user_query', Session.order)
        self.assertNotIn('worker_complete', Session.order)

    def test_unproven_baseline_runtime_drain_prevents_completion(self):
        Session.close_failure = True
        with self.assertRaises(OSError):
            self.run_worker()
        self.assertIn('user_query', Session.order)
        self.assertNotIn('worker_complete', Session.order)

    def test_baseline5_refuses_legacy_entry_before_unguarded_verifier(self):
        old_entry = worker.run_request(
            self.worker_payload(),
            mock.AsyncMock(),
            mock.AsyncMock(),
            adapter_factory=routes.EngineeringAdapter,
            engine_factory=lambda **kwargs: self.fail('legacy engine constructed'),
        )
        with self.assertRaisesRegex(ValueError, 'native_worker_required'):
            asyncio.run(old_entry)
        self.assertEqual(Session.order, [])


class BaselineAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_baseline_workspace_routes_exact_prompt_and_policy_without_legacy_launch(
        self,
    ):
        profile, _, manifest, receipt = installed_profile(self)
        sdk_pin = parent_fixture.sdk_fixture.pin()
        workspace = sandbox.TrialWorkspace(Path(receipt['path']).parents[1])
        manifest['engine_config_hash'] = content_hash(sdk_pin)
        receipt = workspace.prepare('baseline-route', 1, manifest)
        self.addCleanup(workspace.cleanup, 'baseline-route', 1)
        recorded = []
        passthrough = {'version': 2, 'body': {'type': 'engineering_passthrough'}}

        class RecordingBoundary:
            async def execute(self, *args, **options):
                recorded.append((args, options))
                yield passthrough

        async def before_start():
            raise AssertionError('accounting moved outside host')

        adapter = claude.ClaudeTrialAdapter(
            sdk_pin,
            workspace_root=Path(receipt['path']).parents[1],
            before_engine_start=before_start,
        )
        adapter._native_boundary = RecordingBoundary()
        request = {
            'version': 1,
            'trial_id': receipt['trial_id'],
            'attempt': receipt['attempt'],
            'deadline_at': time.time() + 60,
            'engine_config_hash': content_hash(sdk_pin),
            'capability_hash': CAPABILITY,
        }
        no_legacy = AssertionError('legacy launch')
        with mock.patch('improvement_native_transport.execute_worker', side_effect=no_legacy):
            out = await collect(adapter.execute(request, receipt, on_closing_observations=nothing))
        self.assertEqual(out, [passthrough])
        self.assertIs(out[0], passthrough)
        positional, keywords = recorded[0]
        self.assertEqual(positional, ('trial', request, receipt))
        self.assertEqual(keywords['system_prompt'], sandbox.trial_system_prompt(manifest))
        self.assertEqual(keywords['tool_policy'], BASELINE_POLICY)
        self.assertIs(keywords['before_engine_start'], before_start)
        self.assertIs(keywords['on_closing_observations'], nothing)


class BaselineParentTests(unittest.IsolatedAsyncioTestCase):
    # Borrowed from the native parent cases. Kept out of module scope on purpose: a TestCase class
    # bound to a module level name would be collected and run a second time from this file.
    _parent = parent_fixture.NativeParentTests
    setUp = _parent.setUp
    current = _parent.current
    boundary = _parent.boundary
    launch = _parent.launch
    records = _parent.records

    def rebind_join(self, join, kind, receipt, options):
        """Tie one engineering join to this launch and to the baseline tool policy, then re-hash."""
        nonce_by_purpose = {call['purpose']: call['nonce'] for call in options['invocations']}
        image = join['image']
        join['launch_nonce'] = image['launch_nonce'] = options['launch_nonce']
        join['nonce'] = image['nonce'] = nonce_by_purpose[join['purpose']]
        environment = options['environment']
        if join['purpose'] == 'query':
            environment = {
                **environment,
                'CLAUDE_CODE_ENTRYPOINT': 'sdk-py',
                'CLAUDE_AGENT_SDK_VERSION': self.pin['sdk_version'],
                'PWD': receipt['path'],
            }
            policy = {
                **captures.query_policy(kind, self.pin, receipt, 'baseline system'),
                'tools': captures.TOOLS[:1],
                'tool_policy': BASELINE_POLICY,
            }
            sdk_servers = {'mcpServers': {'fixture': {'type': 'sdk', 'name': 'fixture'}}}
            join['dispatch']['argument_consistency'].update(
                tools=policy['tools'],
                tool_policy=BASELINE_POLICY,
                expected_hash=content_hash(policy),
                mcp_config_hash=content_hash(sdk_servers),
            )
        join['dispatch']['environment_hash'] = content_hash(environment)
        join['dispatch_hash'] = content_hash(join['dispatch'])
        hashed_part = {k: v for k, v in image.items() if k not in IMAGE_HASH_EXCLUDED}
        digest = sha256(captures.G.canonical(hashed_part, ascii=True)).hexdigest()
        join['observation_hash'] = image['observation_hash'] = digest

    async def test_actual_parent_keeps_four_durable_allows_and_original_closing_callback(self):
        workspace = {
            'trial_id': 'baseline-genuine',
            'attempt': 1,
            'input_hash': 'c' * 64,
            'path': str(self.root),
        }
        request = {'capability_hash': 'd' * 64, 'deadline_at': time.time() + 60}
        allowed = []
        drained = []

        async def before_start():
            pass

        async def on_closing(packets):
            drained.extend(packets)

        async def fake_execution(kind, sent_request, receipt, **options):
            self.assertEqual(kind, 'trial')
            self.assertEqual(sent_request, request)
            self.assertIs(options['before_engine_start'], before_start)
            self.assertEqual(options['environment'], sandbox.worker_environment(self.root))
            trace = captures.trace(kind, receipt, self.pin, system_prompt='baseline system')
            # This route unit leaves the trace parser as it is: it takes the engineering joins and
            # binds the baseline policy ahead of the real parent's persistence and current checks.
            # Reading the result back belongs to a later unit.
            checked = captures.trace_checks.validate_native_trace(
                trace,
                kind=kind,
                receipt=receipt,
                pin=self.pin,
                capability_hash='d' * 64,
                system_prompt='baseline system',
                user_prompt='user',
                data_hash=receipt['input_hash'],
            )
            for join in checked['joins']:
                self.rebind_join(join, kind, receipt, options)
                verdict = await options['persist_before_allow'](join)
                self.assertEqual(verdict['decision'], 'allow')
                allowed.append(copy.deepcopy(join))
            try:
                yield trace[-2]
            finally:
                await options['on_closing_observations']((trace[-1],))

        with (
            mock.patch.object(self.m, 'qualified_launch', side_effect=self.launch),
            mock.patch.object(self.m, 'execute_worker_v2', side_effect=fake_execution),
        ):
            delivered = await collect(
                self.boundary().execute(
                    'trial',
                    request,
                    workspace,
                    adapter=self.adapter,
                    workspace_root=self.root,
                    brain_id='brain-a',
                    before_engine_start=before_start,
                    system_prompt='baseline system',
                    tool_policy=BASELINE_POLICY,
                    on_closing_observations=on_closing,
                )
            )
        self.assertEqual(delivered[0]['body']['type'], 'worker_complete')
        self.assertEqual(drained[0]['body']['type'], 'drained')
        launch_scope = native_decisions.attempt_scope(
            kind='trial',
            brain_id='brain-a',
            receipt=workspace,
            config_pin=self.pin,
            capability_hash=request['capability_hash'],
        )
        self.assertEqual(len(allowed), 4)
        stored = [row for row in self.records() if row['operation'] == 'native_image_decision']
        self.assertEqual(len(stored), 4)
        decisions = native_decisions.NativeImageDecisionStore(self.store)
        for join in allowed:
            kept = decisions.read(self.owner, join, scope_hash=launch_scope)
            self.assertEqual(kept['decision'], 'allow')
            # The same decision read under another scope must be refused.
            with self.assertRaises(PermissionError):
                decisions.read(self.owner, join, scope_hash=self.scope)

    async def test_operation_and_unknown_policy_refuse_before_admission_or_release(self):
        for kind, policy in (
            ('operation', BASELINE_POLICY),
            ('trial', 'fixture_only'),
            ('trial', 'arbitrary'),
        ):
            with (
                self.subTest(kind=kind, policy=policy),
                self.assertRaisesRegex(ValueError, 'native_parent_query_policy_invalid'),
            ):
                await collect(
                    self.boundary().execute(
                        kind,
                        {},
                        {},
                        adapter=self.adapter,
                        workspace_root=self.root,
                        brain_id='brain-a',
                        before_engine_start=mock.AsyncMock(),
                        system_prompt='system',
                        tool_policy=policy,
                        on_closing_observations=nothing,
                    )
                )
        self.assertEqual(self.calls, [])
        self.assertEqual(self.records(), [])


if __name__ == '__main__':
    unittest.main()
