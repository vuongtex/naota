"""The Claude trial profile: engine options and raw result observations of its own, with nothing
inherited from the way the chat engine usually behaves.

Two other suites take `ProfileTests.setUp`, `profile` and `engine` one at a time, so those three
must not lean on any other method of the class and must keep their signatures.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio
import contextlib
import hashlib
import importlib.util
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

TEST_ROOT = pathlib.Path(tempfile.mkdtemp(prefix='improvement-claude-'))
# Each state folder is pointed into the scratch tree before any server module gets imported.
SCRATCH_LOCATIONS = {
    'NAOTA_STATE_DIR': 'state',
    'BRAINS_DIR': 'brains',
    'OBSIDIAN_VAULT_PATH': 'vault',
    'BRAIN_PATH': 'brain',
    'SOURCES_PATH': 'sources',
}
os.environ.update({name: str(TEST_ROOT / folder) for name, folder in SCRATCH_LOCATIONS.items()})

# None on a tree without the module; every test then fails with a readable message.
trial_claude = None
if importlib.util.find_spec('improvement_claude'):
    import improvement_claude as trial_claude

MODEL = 'claude-opus-5-5'
OWNER_RULES = 'Exact owner rules\r\n'
SKILL_TEXT = 'Exact skill\r\n'
SKILL_PATH = 'skills/report/SKILL.md'
# These option lists must be empty, so no chat plugin, skill or setting slips into a trial.
EMPTY_OPTION_LISTS = ('tools', 'skills', 'setting_sources', 'plugins', 'add_dirs')
RUNTIME_DRIFTS = (
    ('cli_hash', 'c' * 64),
    ('cli_version', '999'),
    ('sdk_version', '999'),
    ('profile_hash', 'c' * 64),
    ('platform', 'unverified-os'),
)
QUALIFICATION_FIELDS = ('cli_version', 'cli_hash', 'sdk_version', 'profile_version', 'profile_hash')


def sha_of(text):
    return hashlib.sha256(text.encode()).hexdigest()


def first_of(events, kind):
    return next(event for event in events if event['type'] == kind)


def has_event(events, kind):
    return kind in {event['type'] for event in events}


def success_result(text, **extra):
    """A successful SDK ResultMessage carrying `text` as its final result."""
    import claude_agent_sdk

    return claude_agent_sdk.ResultMessage(
        'success', 0, 0, False, 1, 'session', result=text, **extra
    )


def installation_manifest(pin, grant_hash):
    """A full trial manifest: the public contract, owner rules, one skill revision and one case."""
    import improvement_sandbox

    digest = improvement_sandbox._hash
    criteria = [
        {
            'id': 'artifact',
            'category': 'mandatory',
            'critical': True,
            'description': 'Return a text artifact.',
            'kind': 'file_exists',
            'config': {'path': 'result.txt'},
        },
        {
            'id': 'accuracy',
            'category': 'business',
            'critical': True,
            'description': 'Accurately reflect the authorized input.',
            'kind': 'independent_check',
        },
    ]
    public_contract = {
        'version': 1,
        'objective': 'Return accurate source content.',
        'output': {'kind': 'text', 'path': 'result.txt', 'media_type': 'text/plain'},
        'criteria': criteria,
    }
    revision = {'id': 'revision-a', 'path': SKILL_PATH, 'content': SKILL_TEXT}
    revision['hash'] = sha_of(SKILL_TEXT)
    return {
        'version': 1,
        'brain_id': 'brain-a',
        'bundle_hash': sha_of('bundle'),
        'engine_config_hash': digest(pin),
        'contract_hash': sha_of('private-contract'),
        'grant_hash': grant_hash,
        'public_contract': {'content': public_contract, 'hash': digest(public_contract)},
        'baseline_context': {
            'content': OWNER_RULES,
            'hash': sha_of(OWNER_RULES),
            'coverage': 'complete',
        },
        'assets': [revision],
        'case': {'id': 'case-a', 'task': 'Return source content', 'fixtures': []},
        'learning_origin': 'trial',
    }


def scripted_client(messages=(), connect_error=None, log=None, prompts=None):
    """Replacement for `ClaudeSDKClient`: plays back `messages` and logs every call made on it."""
    steps = log if log is not None else []
    sent = prompts if prompts is not None else []

    class ScriptedClient:
        def __init__(self, options):
            self.options = options

        async def connect(self):
            if connect_error is not None:
                raise connect_error
            steps.append('connected')

        async def query(self, prompt):
            sent.append(prompt)
            steps.append('query')

        async def receive_response(self):
            for reply in messages:
                yield reply

        async def disconnect(self):
            steps.append('disconnected')

    return ScriptedClient


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(trial_claude, 'improvement_claude is missing from the server')
        import improvement_sandbox

        grant = hashlib.sha256(b'grant').hexdigest()
        self.broker = improvement_sandbox.FixtureBroker([], grant)
        self.pin = {
            'provider': 'anthropic-cli',
            'model': 'claude-opus-5-5',
            'reasoning': 'medium',
            'cli_path': str(TEST_ROOT / 'claude'),
            'sdk_version': '0.2.116',
        }

    def profile(self, before_query=None):
        owner_text = 'Exact owner instructions\r\n'
        return trial_claude.TrialProfile(
            self.pin, self.broker, owner_text, before_query=before_query
        )

    def engine(self, profile):
        import claude_sdk_engine

        # Chat-engine settings that the trial profile is expected to override.
        sdk = claude_sdk_engine.ClaudeSDK(
            system_prompt='ambient preset', cwd=str(TEST_ROOT), model='wrong-model'
        )
        sdk.trial_profile = profile
        sdk.allowed_tools = ['Bash', 'mcp__naota']
        sdk.mcp_config = 'production-mcp.json'
        sdk.effort = 'low'
        return sdk

    def installation(self):
        import improvement_sandbox

        self.assertTrue(
            hasattr(improvement_sandbox, 'trial_system_prompt'),
            'improvement_sandbox has no trial_system_prompt',
        )
        self.assertTrue(
            hasattr(trial_claude.TrialProfile, 'bind_installation'),
            'TrialProfile has no bind_installation',
        )
        manifest = installation_manifest(self.pin, self.broker.grant_hash)
        folder = pathlib.Path(tempfile.mkdtemp(prefix='install-', dir=TEST_ROOT))
        workspace = improvement_sandbox.TrialWorkspace(folder)
        receipt = workspace.prepare('trial-install', 1, manifest)
        prompt = improvement_sandbox.trial_system_prompt(manifest)
        profile = trial_claude.TrialProfile(self.pin, self.broker, prompt)
        profile.bind_installation(manifest, receipt, sha_of('verified-capability'))
        sdk = self.engine(profile)
        sdk.cwd = receipt['path']
        return profile, sdk, manifest, receipt

    def collect(self, profile, client, *extra_patches):
        """Run one pinned query on a ready engine whose SDK client has been replaced."""
        sdk = self.engine(profile)
        patches = [
            mock.patch.object(sdk, 'is_available', return_value=True),
            mock.patch('claude_agent_sdk.ClaudeSDKClient', client),
            mock.patch('claude_token_gate.xep_hang', new=mock.AsyncMock(return_value='')),
            *extra_patches,
        ]

        async def gather_events():
            with contextlib.ExitStack() as stack:
                for active in patches:
                    stack.enter_context(active)
                return [event async for event in sdk.query('Pinned task')]

        return asyncio.run(gather_events())

    # Installation binding

    def test_receipt_separates_selected_assets_from_observed_use(self):
        import claude_agent_sdk as sdk_types

        profile, sdk, manifest, prepared = self.installation()
        options = sdk._options()
        tools_seen = {'tools': ['mcp__fixture__fixture_read'], 'session_id': 'session'}
        profile.observe(sdk_types.SystemMessage('init', tools_seen))
        boast = sdk_types.TextBlock('I used revision-a perfectly')
        profile.observe(sdk_types.AssistantMessage([boast], model=MODEL))
        events = profile.observe(success_result('Exact output\r\n'))
        receipt = first_of(events, 'installation_receipt')['receipt']
        self.assertEqual(receipt['input_hash'], prepared['input_hash'])
        self.assertEqual(receipt['public_contract_hash'], manifest['public_contract']['hash'])
        self.assertEqual(receipt['system_prompt_hash'], sha_of(options.system_prompt))
        # A model saying it used the skill proves nothing, so its use stays unknown.
        expected_revision = {
            'id': 'revision-a',
            'path': SKILL_PATH,
            'hash': manifest['assets'][0]['hash'],
            'available': True,
            'selected': True,
            'observed_use': 'unknown',
        }
        self.assertEqual(receipt['asset_revisions'], [expected_revision])
        coverage = receipt['coverage']
        self.assertEqual(coverage['tool_inventory'], 'observed')
        self.assertEqual(coverage['model'], 'observed')
        self.assertEqual(coverage['reasoning'], 'unknown')
        self.assertIsNone(receipt['actual_reasoning'])

    def test_no_inventory_means_unknown_and_an_extra_tool_is_refused(self):
        import claude_agent_sdk as sdk_types

        profile, sdk, _manifest, _prepared = self.installation()
        sdk._options()
        events = profile.observe(success_result('Output'))
        coverage = first_of(events, 'installation_receipt')['receipt']['coverage']
        self.assertEqual(coverage['tool_inventory'], 'unknown')
        self.assertEqual(coverage['model'], 'unknown')
        too_many = {'tools': ['Bash', 'mcp__fixture__fixture_read']}
        with self.assertRaisesRegex(ValueError, 'trial_native_tool_inventory_mismatch'):
            profile.observe(sdk_types.SystemMessage('init', too_many))

    def test_prompt_and_folder_must_match_what_was_installed(self):
        profile, sdk, _manifest, _prepared = self.installation()
        original_prompt = profile.system_prompt
        profile.system_prompt = 'Silently reduced owner instructions'
        with self.assertRaisesRegex(ValueError, 'trial_prompt_installation_mismatch'):
            sdk._options()
        profile.system_prompt = original_prompt
        sdk.cwd = str(TEST_ROOT)
        with self.assertRaisesRegex(ValueError, 'trial_workspace_installation_mismatch'):
            sdk._options()

    def test_a_broker_for_another_grant_cannot_bind(self):
        import improvement_sandbox

        profile, _sdk, manifest, prepared = self.installation()
        other_broker = improvement_sandbox.FixtureBroker([], 'd' * 64)
        stranger = trial_claude.TrialProfile(self.pin, other_broker, profile.system_prompt)
        with self.assertRaisesRegex(ValueError, 'trial_fixture_installation_mismatch'):
            stranger.bind_installation(manifest, prepared, 'c' * 64)

    # Engine options

    def test_options_drop_every_chat_plugin_setting_and_tool(self):
        sdk = self.engine(self.profile())
        mcp_refused = AssertionError('the production MCP servers were loaded')
        with mock.patch.object(sdk, '_mcp_servers', side_effect=mcp_refused):
            options = sdk._options()
        self.assertEqual(options.model, self.pin['model'])
        self.assertEqual(options.effort, 'medium')
        self.assertEqual(options.system_prompt, 'Exact owner instructions\r\n')
        for field in EMPTY_OPTION_LISTS:
            self.assertEqual(getattr(options, field), [], field)
        self.assertEqual(options.agents, {})
        self.assertEqual(options.hooks, {})
        self.assertEqual(set(options.mcp_servers), {'fixture'})
        self.assertEqual(options.allowed_tools, ['mcp__fixture__fixture_read'])
        self.assertTrue(options.strict_mcp_config)
        self.assertEqual(options.permission_mode, 'default')
        self.assertIs(options.continue_conversation, False)
        # No session reuse, no model fallback, no budget or turn cap handed to the SDK.
        for unset in ('resume', 'session_id', 'fallback_model', 'max_budget_usd', 'max_turns'):
            self.assertIsNone(getattr(options, unset), unset)
        self.assertEqual(options.max_buffer_size, 8 << 20)
        self.assertIn('no-session-persistence', options.extra_args)
        self.assertTrue(json.loads(options.settings)['disableAllHooks'])
        decision = asyncio.run(options.can_use_tool('Bash', {'command': 'touch outside'}, None))
        self.assertEqual(decision.behavior, 'deny')

    def test_an_old_session_id_cannot_be_resumed(self):
        sdk = self.engine(self.profile())
        sdk.session_id = 'old-arm-session'
        with self.assertRaisesRegex(ValueError, 'trial_resume_forbidden'):
            sdk._options()

    def test_only_the_pinned_binary_counts_as_available(self):
        pinned = pathlib.Path(self.pin['cli_path'])
        pinned.write_text('Synthetic file only; never execute')
        sdk = self.engine(self.profile())
        ambient_refused = AssertionError('fell back to the ambient CLI')
        with mock.patch('claude_cli.find_claude_cli', side_effect=ambient_refused):
            self.assertTrue(sdk.is_available())
            pinned.unlink()
            self.assertFalse(sdk.is_available())

    # Observations

    def test_final_bytes_are_exact_and_missing_usage_stays_null(self):
        import claude_agent_sdk as sdk_types

        profile = self.profile()
        interim = sdk_types.TextBlock('Intermediate narration')
        narration = sdk_types.AssistantMessage([interim], model='observed-model')
        self.assertFalse(has_event(profile.observe(narration), 'artifact'))
        final = sdk_types.ResultMessage(
            'success', 10, 5, False, 1, 'session', result='```json\r\n{}\r\n```\r\n'
        )
        events = profile.observe(final)
        artifact_bytes = first_of(events, 'artifact')['content'].encode()
        self.assertEqual(artifact_bytes, final.result.encode())
        usage_event = first_of(events, 'usage')
        self.assertIsNone(usage_event['usage'])
        self.assertIsNone(usage_event['cost_usd'])
        self.assertEqual(profile.observed_models, {'observed-model'})
        self.assertEqual(profile.actual_reasoning_coverage, 'unknown')

    def test_no_result_differs_from_a_reported_zero_cost(self):
        import claude_agent_sdk as sdk_types

        nothing_used = {'input_tokens': 0, 'output_tokens': 0}
        free_run = sdk_types.ResultMessage(
            'success', 0, 0, False, 1, 'session', usage=nothing_used, total_cost_usd=0.0
        )
        events = self.profile().observe(free_run)
        self.assertFalse(has_event(events, 'artifact'))
        self.assertEqual(first_of(events, 'usage')['cost_usd'], 0.0)
        self.assertEqual(first_of(events, 'terminal')['artifact_status'], 'unknown')

    def test_a_tool_the_trial_lacks_is_logged_as_denied(self):
        import claude_agent_sdk as sdk_types

        profile = self.profile()
        bash_call = sdk_types.ToolUseBlock('outside', 'Bash', {'command': 'forbidden'})
        profile.observe(sdk_types.AssistantMessage([bash_call], model=self.pin['model']))
        error_reply = sdk_types.ToolResultBlock('outside', 'Tool is not available', is_error=True)
        events = profile.observe(sdk_types.UserMessage([error_reply]))
        bash_denials = [
            event for event in events if event['type'] == 'tool_denied' and event['name'] == 'Bash'
        ]
        self.assertTrue(bash_denials, events)
        self.assertEqual(profile.denials[0]['tool_use_id'], 'outside')

    def test_an_outside_tool_that_succeeds_breaks_isolation(self):
        import claude_agent_sdk as sdk_types

        profile = self.profile()
        read_call = sdk_types.ToolUseBlock('outside', 'Read', {'file_path': 'outside'})
        profile.observe(sdk_types.AssistantMessage([read_call], model=self.pin['model']))
        ok_reply = sdk_types.ToolResultBlock('outside', 'Unexpected success', is_error=False)
        with self.assertRaisesRegex(ValueError, 'trial_unknown_tool_execution'):
            profile.observe(sdk_types.UserMessage([ok_reply]))

    def test_provider_errors_keep_status_and_leave_usage_unknown(self):
        import claude_agent_sdk as sdk_types

        profile = self.profile()
        limited = sdk_types.AssistantMessage([], model=self.pin['model'], error='rate_limit')
        self.assertEqual(profile.observe(limited)[0].get('error'), 'rate_limit')
        crashed = sdk_types.ResultMessage(
            'error_during_execution',
            0,
            0,
            True,
            1,
            'session',
            errors=['rate_limit'],
            api_error_status=429,
        )
        events = profile.observe(crashed)
        terminal = first_of(events, 'terminal')
        self.assertEqual(terminal.get('api_error_status'), 429)
        self.assertEqual(terminal.get('errors'), ['rate_limit'])
        self.assertIsNone(first_of(events, 'usage')['usage'])

    # A whole query through the engine

    def test_a_transport_failure_reports_its_type_and_status(self):
        class QuotaFailure(Exception):
            status_code = 429

        failing = scripted_client(connect_error=QuotaFailure('Synthetic quota failure'))
        reported = first_of(self.collect(self.profile(), failing), 'error')
        self.assertEqual(reported.get('error_type'), 'QuotaFailure')
        self.assertEqual(reported.get('status_code'), 429)

    def test_no_query_is_sent_until_the_host_gives_permission(self):
        prompts_sent = []

        async def host_refuses():
            raise RuntimeError('host_engine_start_not_acknowledged')

        client = scripted_client(messages=(success_result('Done'),), prompts=prompts_sent)
        events = self.collect(self.profile(host_refuses), client)
        self.assertFalse(prompts_sent)
        self.assertTrue(has_event(events, 'error'))

    def test_query_after_ack_streams_raw_trial_observations(self):
        import claude_agent_sdk as sdk_types

        order = []

        async def host_acknowledges():
            order.append('durable_ack')

        script = (
            sdk_types.AssistantMessage(
                [sdk_types.TextBlock('Interim, not the product')], model=MODEL
            ),
            success_result('Exact final\r\n'),
        )
        client = scripted_client(messages=script, log=order)
        mapper_refused = mock.patch(
            'claude_sdk_engine.map_message',
            side_effect=AssertionError('the generic mapper would lose unknown usage'),
        )
        events = self.collect(self.profile(host_acknowledges), client, mapper_refused)
        self.assertEqual(order, ['connected', 'durable_ack', 'query', 'disconnected'])
        final_texts = [event['content'] for event in events if event['type'] == 'artifact']
        self.assertEqual(final_texts, ['Exact final\r\n'])
        self.assertIsNone(first_of(events, 'usage')['usage'])


class AdapterVerificationTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(
            trial_claude is not None and hasattr(trial_claude, 'ClaudeTrialAdapter'),
            'improvement_claude has no ClaudeTrialAdapter',
        )
        runtime = {
            'cli_hash': 'a' * 64,
            'cli_version': '2.1.304',
            'sdk_version': '0.2.116',
        }
        self.pin = {
            'version': 1,
            'provider': 'anthropic-cli',
            'engine_id': 'claude-sdk',
            'model': 'claude-opus-5-5',
            'reasoning': 'medium',
            'cli_path': str(TEST_ROOT / 'claude.exe'),
            **runtime,
            'profile_version': trial_claude.PROFILE_VERSION,
            'profile_hash': 'b' * 64,
        }
        account = {
            'logged_in': True,
            'method': 'claude.ai',
            'provider': 'firstParty',
            'plan': 'max',
        }
        self.observation = {
            'platform': 'win32',
            **runtime,
            'profile_hash': 'b' * 64,
            'managed_policy': 'absent',
            'auth': account,
        }

    def adapter(self, pin=None):
        return trial_claude.ClaudeTrialAdapter(pin or self.pin)

    def verify(self):
        known_runtimes = {('win32', '2.1.304', 'a' * 64, '0.2.116')}
        stubs = (
            mock.patch.object(trial_claude, '_runtime_observation', return_value=self.observation),
            mock.patch.object(trial_claude, 'VERIFIED_NATIVE_RUNTIMES', known_runtimes),
            mock.patch.object(trial_claude, '_profile_qualification', return_value='c' * 64),
        )
        with contextlib.ExitStack() as stack:
            for stub in stubs:
                stack.enter_context(stub)
            return self.adapter().verify()

    def test_a_fresh_profile_is_not_qualified_by_an_older_runtime(self):
        fresh = {**self.pin, 'profile_hash': trial_claude.profile_hash()}
        probe_refused = AssertionError('an unqualified profile probed the native auth or version')
        with mock.patch.object(trial_claude, '_runtime_observation', side_effect=probe_refused):
            outcome = self.adapter(fresh).verify()
        self.assertFalse(outcome['supported'])
        self.assertEqual(outcome['reason'], 'native_profile_unqualified')

    def test_a_supported_runtime_gets_a_capability_hash_and_no_account_data(self):
        outcome = self.verify()
        self.assertTrue(outcome['supported'], outcome)
        requested = outcome['requested']
        self.assertEqual(requested['model'], 'claude-opus-5-5')
        self.assertEqual(requested['reasoning'], 'medium')
        self.assertEqual(len(outcome['capability_hash']), 64)
        as_text = json.dumps(outcome)
        self.assertNotIn('email', as_text)
        self.assertNotIn('token', as_text)

    def test_a_managed_policy_that_is_present_or_unknown_is_unsupported(self):
        for policy in ('unknown', 'present'):
            self.observation['managed_policy'] = policy
            self.assertFalse(self.verify()['supported'])

    def test_any_runtime_or_plan_drift_is_unsupported(self):
        for field, drifted in RUNTIME_DRIFTS:
            original = self.observation[field]
            self.observation[field] = drifted
            with self.subTest(field=field):
                self.assertFalse(self.verify()['supported'])
            self.observation[field] = original
        self.observation['auth']['plan'] = 'enterprise'
        self.assertFalse(self.verify()['supported'])

    def test_a_missing_runtime_gives_a_reason_and_builds_no_engine(self):
        build_refused = AssertionError('an engine was built before verification')
        unavailable = OSError('native unavailable')
        with (
            mock.patch.object(trial_claude, '_runtime_observation', side_effect=unavailable),
            mock.patch.object(trial_claude, '_profile_qualification', return_value='c' * 64),
            mock.patch('claude_cli.claude_engine', side_effect=build_refused),
        ):
            outcome = self.adapter().verify()
        self.assertFalse(outcome['supported'])
        self.assertEqual(outcome['reason'], 'runtime_unavailable')

    def test_an_unknown_binary_is_never_run_even_to_ask_its_version(self):
        unknown_binary = TEST_ROOT / 'unverified-binary'
        unknown_binary.write_text('Never execute this file')
        pin = {**self.pin, 'cli_path': str(unknown_binary)}
        run_refused = AssertionError('the unverified binary was executed')
        with (
            mock.patch.object(trial_claude, 'profile_hash', return_value='b' * 64),
            mock.patch.object(trial_claude, '_managed_policy', return_value='absent'),
            mock.patch.object(trial_claude.subprocess, 'run', side_effect=run_refused),
        ):
            seen = trial_claude._runtime_observation(pin)
        self.assertEqual(seen['auth'], {})

    def test_qualification_needs_every_runtime_field_to_match(self):
        import improvement_native_qualifications as qualifications

        pin = self.pin
        key = ('win32', *(pin[name] for name in ('cli_version', 'cli_hash', 'sdk_version')))
        key += (pin['profile_version'], pin['profile_hash'])
        lookup = qualifications.profile_qualification
        with mock.patch.object(qualifications, 'QUALIFIED_PROFILES', {key: 'd' * 64}):
            self.assertEqual(lookup(pin, 'win32'), 'd' * 64)
            self.assertIsNone(lookup(pin, 'linux'))
            for field in QUALIFICATION_FIELDS:
                with self.subTest(field=field):
                    self.assertIsNone(lookup({**pin, field: 'changed'}, 'win32'))
        # Only a genuine evidence hash qualifies; a flag or a placeholder never does.
        for fake in (True, 'caller-ready', None):
            with mock.patch.object(qualifications, 'QUALIFIED_PROFILES', {key: fake}):
                self.assertIsNone(lookup(pin, 'win32'))


if __name__ == '__main__':
    unittest.main()
