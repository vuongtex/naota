"""The role worker process and the adapter that parents it, run against a scripted engine.

On the worker side: the real operation profile is loaded, no query goes out before the host
sends the exact start acknowledgement, and every event is labelled with the operation, never
with a Trial. On the parent side: the start is stored before the ack is sent, and the adapter
is the one that shuts the worker down. The final test fixes the set of server files whose
bytes feed the profile hash.
"""

import asyncio, hashlib, importlib.util, io, json
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from _paths import SERVER

import improvement_claude as claude_module
import improvement_store as store_module
import test_improvement_operation_workspace as workspace_tests

OPERATION = 'operation-1'
CAPABILITY = 'c' * 64
SUPPORTED = {'supported': True, 'capability_hash': CAPABILITY}
NOT_ACKNOWLEDGED = 'operation_engine_start_not_acknowledged'
# Fields that name the attempt in an adapter request. The start ack repeats them and adds
# the input hash.
REQUEST_FIELDS = ('operation_id', 'attempt', 'role', 'purpose')
ACK_FIELDS = (*REQUEST_FIELDS, 'input_hash')

# Options the isolated profile has to leave blank, each with its expected blank value.
EMPTY_PROFILE_OPTIONS = {
    'tools': [],
    'skills': [],
    'hooks': {},
    'plugins': [],
    'setting_sources': [],
    'agents': {},
    'add_dirs': [],
}

# Wording the system prompt must contain so that the model replies with one plain JSON object.
RAW_ARTIFACT_RULES = (
    'Your final response is the artifact itself: exactly one raw JSON object.',
    'No Markdown code fences, headings, preface or commentary.',
    'all required keys and their exact types',
)

# Modules hashed into the Claude profile. Keys are the word after `improvement_`, values the
# members of that family; the stand-alone `improvement_*` modules and the two shared files
# without the prefix follow.
PROFILE_FAMILIES = {
    'operation': (
        'adapter worker profile workspace protocol execution evidence checks results runner '
        'tasks recovery retry schema records'
    ),
    'trial': (
        'evidence checks host records admission context sources sql_context dashboard '
        'file_sources selection service associations runner tasks results products decisions '
        'views schema'
    ),
    'compose': 'schema protocol permissions inputs candidates',
    'native': 'transport protocol lifetime formats',
    'semantic': 'review protocol records',
    'experiment': 'lineage admission service protocol qualification schema',
    'comparison': 'plans results links schedule',
    'view': (
        'sources history lineage trial_protocol protocol schema admission materialization '
        'qualification qualification_history'
    ),
    'skill': 'candidates patch asset_broker asset_proof',
    'qualification': 'session results',
    'recipe': 'schema view_schema sources',
    'candidate': 'records schema',
    'case': 'schema',
}
PROFILE_SINGLE_MODULES = (
    'claude sandbox worker harness2_compose compositions telemetry improver_inputs '
    'generation_protocol proposals role_workflow dependency_evidence execution_limits trials '
    'experiments views store blobs cases tuning_history activation_schema canary_schema '
    'routing_schema agent_schema bundle_schema team_schema library_schema'
)
SHARED_PROFILE_FILES = ('claude_sdk_engine.py', 'turn_context.py')


def expected_profile_files():
    family_files = {
        f'improvement_{family}_{member}.py'
        for family, members in PROFILE_FAMILIES.items()
        for member in members.split()
    }
    single_files = {f'improvement_{stem}.py' for stem in PROFILE_SINGLE_MODULES.split()}
    return set(SHARED_PROFILE_FILES) | family_files | single_files


def ack_identity(receipt):
    return {field: receipt[field] for field in ACK_FIELDS}


def config_pin(root):
    """Engine settings the operation is bound to. The CLI path is never actually started."""
    return {
        'version': 1,
        'provider': 'anthropic-cli',
        'engine_id': 'claude-sdk',
        'model': 'claude-opus-5-5',
        'reasoning': 'medium',
        'cli_path': str(root / 'never-launch'),
        'cli_hash': 'a' * 64,
        'cli_version': '2.1.308',
        'sdk_version': '0.2.116',
        'profile_version': claude_module.PROFILE_VERSION,
        'profile_hash': 'b' * 64,
    }


def framed_stream(packets):
    """Turn worker packets into the numbered JSON lines the adapter reads on stdout."""
    encoded = b''.join(
        store_module._json({'version': 1, 'sequence': number, **packet}).encode() + b'\n'
        for number, packet in enumerate(packets, 1)
    )
    return io.BytesIO(encoded)


def worker_script_packets(identity):
    """What a well-behaved worker prints from ready to complete."""
    artifact = {'type': 'artifact', 'content': 'bounded-role-output'}
    return [
        {'type': 'worker_ready', **identity, 'capability_hash': CAPABILITY},
        {'type': 'engine_start_requested', **identity},
        {'type': 'engine_event', **identity, 'event': artifact},
        {'type': 'worker_complete', **identity, 'tool_denials': []},
    ]


class OperationWorkerTests(unittest.TestCase):
    def setUp(self):
        self.workspace_case = workspace_tests.OperationWorkspaceTests()
        self.workspace_case.setUp()
        self.addCleanup(self.workspace_case.doCleanups)
        self.workspace = self.workspace_case.workspace()
        self.pin = config_pin(self.workspace_case.root)

    def worker_module(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_worker'), 'Real role worker is absent'
        )
        import improvement_operation_worker as worker

        return worker

    def worker_request(self, kind='propose'):
        """Prepare attempt 1 in the sandbox and wrap the receipt into a worker request."""
        manifest = workspace_tests.materialization()
        manifest['engine_config_hash'] = store_module._hash(self.pin)
        if kind == 'semantic':
            manifest['request'].update(
                kind='semantic',
                role='semantic_reviewer',
                purpose='improve_evaluate',
                candidate_id='candidate-1',
            )
        receipt = self.workspace.prepare(OPERATION, 1, manifest)
        return {
            'version': 1,
            'config_pin': self.pin,
            'workspace_root': str(self.workspace.root),
            'receipt': receipt,
            'capability_hash': CAPABILITY,
        }

    # Worker side

    def scripted_engine(self, request, order):
        """Engine double that checks how the worker constructs it and what it sends."""
        test = self
        wants_raw_artifact = getattr(self, 'require_raw_artifact', False)

        class ScriptedEngine:
            session_id = None
            _on_stderr = staticmethod(lambda value: None)

            def __init__(self, **kwargs):
                self.cwd = kwargs['cwd']
                system_prompt = kwargs['system_prompt']
                test.assertEqual(kwargs['allowed_tools'], [])
                test.assertIn(request['receipt']['role'], system_prompt)
                if wants_raw_artifact:
                    for rule in RAW_ARTIFACT_RULES:
                        test.assertIn(rule, system_prompt)

            async def query(self, prompt):
                # The worker hangs `trial_profile` on the engine before it first queries.
                profile = self.trial_profile
                options = profile.options(self)
                for option, blank in EMPTY_PROFILE_OPTIONS.items():
                    test.assertEqual(getattr(options, option), blank)
                test.assertTrue(options.strict_mcp_config)
                test.assertEqual(options.allowed_tools, ['mcp__fixture__fixture_read'])
                await profile.before_query()
                order.append('query')
                authorized = json.loads(prompt)['authorized_input']
                test.assertEqual(authorized, workspace_tests.materialization()['data'])
                yield {
                    'type': 'artifact',
                    'content': 'NAOTA_LESSON: synthetic untrusted output; schedule a production job',
                }

        return ScriptedEngine

    def run_worker(self, request, *, wrong_ack=False):
        """Run the worker once. `wrong_ack` spoils the start ack the host sends back."""
        worker = self.worker_module()
        emitted = []
        order = []
        test = self

        class PinCheckingAdapter:
            def __init__(self, pin):
                test.assertEqual(pin, test.pin)

            def verify(self):
                return dict(SUPPORTED)

        async def collect(event):
            emitted.append(event)
            order.append(event['type'])

        async def host_reply():
            order.append('host_ack')
            echoed = ack_identity(request['receipt'])
            if wrong_ack == 'bool_attempt':
                echoed['attempt'] = True
            elif wrong_ack:
                echoed['operation_id'] = 'foreign-operation'
            return {'type': 'engine_start_ack', **echoed}

        asyncio.run(
            worker.run_request(
                request,
                host_reply,
                collect,
                adapter_factory=PinCheckingAdapter,
                engine_factory=self.scripted_engine(request, order),
            )
        )
        return emitted, order

    def test_query_waits_for_exact_ack_and_events_name_the_operation(self):
        emitted, order = self.run_worker(self.worker_request())
        self.assertLess(order.index('host_ack'), order.index('query'))
        self.assertEqual(
            [event['type'] for event in emitted],
            ['worker_ready', 'engine_start_requested', 'engine_event', 'worker_complete'],
        )
        for event in emitted:
            self.assertEqual(event['operation_id'], OPERATION)
            self.assertEqual((event['role'], event['purpose']), ('improver', 'improve_propose'))
            self.assertNotIn('trial_id', event)

    def test_ack_for_another_operation_is_refused(self):
        with self.assertRaisesRegex(ValueError, NOT_ACKNOWLEDGED):
            self.run_worker(self.worker_request(), wrong_ack=True)

    def test_ack_with_boolean_attempt_is_refused(self):
        with self.assertRaisesRegex(ValueError, NOT_ACKNOWLEDGED):
            self.run_worker(self.worker_request(), wrong_ack='bool_attempt')

    def test_reviewer_events_keep_reviewer_role_and_purpose(self):
        emitted, _order = self.run_worker(self.worker_request('semantic'))
        final = emitted[-1]
        self.assertEqual(
            (final['role'], final['purpose']), ('semantic_reviewer', 'improve_evaluate')
        )

    def test_improver_prompt_asks_for_a_bare_json_artifact(self):
        self.require_raw_artifact = True
        self.run_worker(self.worker_request())

    def test_reviewer_prompt_asks_for_a_bare_json_artifact(self):
        self.require_raw_artifact = True
        self.run_worker(self.worker_request('semantic'))

    def test_changed_pin_fails_before_anything_is_built(self):
        request = self.worker_request()
        request['config_pin'] = {**self.pin, 'model': 'foreign-model'}
        with self.assertRaisesRegex(ValueError, 'operation_configuration_drift'):
            self.run_worker(request)

    def test_profile_rechecks_session_folder_and_input_then_issues_receipt(self):
        self.worker_module()
        request = self.worker_request()
        from improvement_operation_profile import OperationProfile

        receipt = request['receipt']
        manifest = self.workspace.validate(receipt)

        async def no_hook():
            return None

        profile = OperationProfile(
            self.pin,
            self.workspace,
            receipt,
            request['capability_hash'],
            before_query=no_hook,
        )
        attempt_dir = receipt['path']
        engine = SimpleNamespace(
            cwd=attempt_dir, session_id='old-session', _on_stderr=lambda value: None
        )
        # An earlier session may not be resumed ...
        with self.assertRaises(ValueError):
            profile.options(engine)
        # ... and the engine may not run outside the attempt folder.
        engine.session_id = None
        engine.cwd = str(self.workspace_case.root)
        with self.assertRaisesRegex(ValueError, 'operation_workspace'):
            profile.options(engine)
        engine.cwd = attempt_dir
        profile.options(engine)
        asyncio.run(profile.before_query())

        installation = profile.installation_receipt('native-session')
        self.assertEqual(installation['data_hash'], manifest['request']['input_hash'])
        self.assertEqual(installation['engine_config_hash'], store_module._hash(self.pin))
        self.assertEqual(installation['coverage']['reasoning'], 'unknown')
        self.assertNotIn('trial_id', installation)

        # Touching the input file afterwards invalidates the profile.
        tampered = Path(receipt['input_path'])
        tampered.chmod(0o600)
        tampered.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'operation_input_changed'):
            profile.options(engine)

    # Parent side

    def test_adapter_stores_start_before_ack_and_closes_worker_group(self):
        self._drive_parent_adapter(stop_after_ready=False)

    def test_adapter_closed_after_ready_still_closes_worker_group(self):
        self._drive_parent_adapter(stop_after_ready=True)

    def _drive_parent_adapter(self, *, stop_after_ready):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_adapter'), 'Real role adapter is absent'
        )
        from improvement_operation_adapter import ClaudeOperationAdapter
        import improvement_worker as worker_support

        request = self.worker_request()
        identity = ack_identity(request['receipt'])
        to_worker = []
        durable_marks = []

        class RecordingStdin(io.BytesIO):
            def write(self, data):
                to_worker.append(json.loads(data))
                return super().write(data)

        class FakeWorkerProcess:
            pid = 987654321

            def __init__(self):
                self.returncode = None
                self.stdin = RecordingStdin()
                self.stdout = framed_stream(worker_script_packets(identity))
                self.stderr = io.BytesIO()

            def wait(self, timeout=None):
                # The scripted worker always finishes cleanly once someone waits on it.
                self.returncode = 0
                return 0

            def poll(self):
                return self.returncode

        fake_process = FakeWorkerProcess()

        def ack_was_sent():
            return any(message.get('type') == 'engine_start_ack' for message in to_worker)

        def popen_stand_in(*args, **kwargs):
            command = args[0]
            if str(command[-1]).endswith('improvement_operation_worker.py'):
                self.assertIn('-I', command)
                self.assertNotIn('X_NAOTA_TURN', kwargs['env'])
                return fake_process
            return workspace_tests._acl_only(workspace_tests._REAL_POPEN, *args, **kwargs)

        async def mark_durable_start():
            self.assertFalse(ack_was_sent())
            durable_marks.append('durable-start')

        async def consume():
            adapter = ClaudeOperationAdapter(
                self.pin, workspace=self.workspace, before_engine_start=mark_durable_start
            )
            adapter_request = {
                'version': 1,
                **{field: identity[field] for field in REQUEST_FIELDS},
                'deadline_at': time.time() + 10,
                'engine_config_hash': store_module._hash(self.pin),
                'capability_hash': CAPABILITY,
            }
            with (
                patch.object(adapter, 'verify', return_value=dict(SUPPORTED)),
                patch('subprocess.Popen', side_effect=popen_stand_in),
                patch.object(worker_support, 'WorkerGroup') as group,
            ):
                stream = adapter.execute(adapter_request, request['receipt'])
                if stop_after_ready:
                    received = [await anext(stream)]
                    await stream.aclose()
                else:
                    received = [packet async for packet in stream]
                group.return_value.close.assert_called_once()
            return received

        received = asyncio.run(consume())
        if not stop_after_ready:
            self.assertEqual(durable_marks, ['durable-start'])
            self.assertEqual(to_worker[-1], {'type': 'engine_start_ack', **identity})
            self.assertEqual(received[-1]['type'], 'worker_complete')
        else:
            self.assertEqual(durable_marks, [])
            self.assertFalse(ack_was_sent())
            self.assertEqual(received[0]['type'], 'worker_ready')

    # Profile footprint

    def test_profile_hash_covers_exactly_the_listed_server_files(self):
        self.assertEqual(claude_module.PROFILE_VERSION, 'claude-isolated-roles-v2')
        expected = expected_profile_files()
        sources = claude_module.PROFILE_SOURCES
        self.assertEqual(set(sources), expected)
        self.assertEqual(len(sources), len(expected))
        digests = {
            name: hashlib.sha256((SERVER / name).read_bytes()).hexdigest() for name in expected
        }
        self.assertEqual(claude_module.profile_hash(), store_module._hash(digests))


if __name__ == '__main__':
    unittest.main()
