"""Trial profile version 4: the real options and handlers, attached to a fake native runtime.

The native CLI is never launched. The stand-in binding below replaces the real native owner,
which is tested elsewhere; here we only check how a profile passes its policy, environment and
prompt into that binding, and what the receipt says once the session is over.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from improvement_claude import TrialProfile
from improvement_native_protocol import _ENV_FIXED, _ENV_PATHS
from improvement_read_outcome_proof import correlate_read_outcomes
from improvement_store import _hash, _json
import test_improvement_native_skill_reads as native_reads
import test_improvement_read_outcome_broker as F

# Receipt fields every profile version carries; later versions only add to them.
BASE = {
    'version',
    'trial_id',
    'attempt',
    'session_id',
    'input_hash',
    'effective_hash',
    'bundle_hash',
    'contract_hash',
    'public_contract_hash',
    'engine_config_hash',
    'grant_hash',
    'capability_hash',
    'baseline_context_hash',
    'expected_system_prompt_hash',
    'system_prompt_hash',
    'tool_inventory_hash',
    'observed_tool_inventory_hash',
    'fixture_inventory_hash',
    'asset_revisions',
    'requested',
    'actual_models',
    'actual_reasoning',
    'coverage',
}
BROKER_EVENT = 'trial_read_broker_observation'
USER_TASK = 'Exact user task\r\n日本語'
SESSION = 'session-a'
NATIVE_BINDING = 'improvement_native_profile.NativeProfileBinding'
UNBOUND = 'native.*unbound'
BOTH_TOOLS = [F.FIXTURE, F.SKILL]


class EngineeringBinding:
    """Stand-in for NativeProfileBinding that only remembers what the profile gave it."""

    instances = []

    def __init__(self, runtime, **arguments):
        if runtime == 'reject':
            raise ValueError('engineering_binding_rejected')
        self.runtime = runtime
        self.arguments = copy.deepcopy(arguments)
        self.delivery = None
        self.clients = []
        type(self).instances.append(self)

    def create_client(self, sdk_options):
        self.clients.append(sdk_options)
        return self

    @property
    def completed_delivery(self):
        return copy.deepcopy(self.delivery)


def fake_native_binding():
    return patch(NATIVE_BINDING, EngineeringBinding)


def first_of_type(events, kind):
    return next(event for event in events if event['type'] == kind)


def event_types(events):
    return [event['type'] for event in events]


def read_call_for(tool, manifest):
    """The handler name and its arguments for reading either the skill or the fixture."""
    if tool == F.SKILL:
        return 'skill_asset_read', F.skill_args(manifest)
    return 'fixture_read', F.fixture_args()


def observed_use(receipt):
    return receipt['asset_revisions'][0]['observed_use']


def reply_text(reply):
    return reply['content'][0]['text']


class TrialProfileFourTests(unittest.TestCase):
    # The version 5 suite borrows installation, bind and handlers. They may lean on module
    # level helpers only, never on other methods of this class.
    def installation(self, version=4):
        with patch.object(native_reads, 'make_manifest', side_effect=lambda: F.manifest(2)):
            return native_reads.NativeSkillProfileTests.installation(self, version)

    def bind(self, profile, **overrides):
        env_given = dict.fromkeys(_ENV_PATHS, 'engineering-private-path') | _ENV_FIXED
        with fake_native_binding():
            profile.bind_native_runtime(
                object(), **{'environment': env_given, 'user_prompt': USER_TASK, **overrides}
            )
        newest = EngineeringBinding.instances[-1]
        return newest, env_given

    def handlers(self, profile, engine):
        return native_reads.NativeSkillProfileTests.handlers(self, profile, engine)

    def assert_no_client_factory(self, candidate):
        self.assertFalse(hasattr(candidate, 'create_client'), 'profile must not build clients')

    def last_broker_status(self, profile):
        return profile.broker.events[-1]['status']

    def test_unbound_v4_profile_has_no_options_start_or_client_factory(self):
        unbound, engine, _manifest, _workspace = self.installation()
        with self.assertRaisesRegex(ValueError, UNBOUND):
            unbound.options(engine)
        with self.assertRaisesRegex(ValueError, UNBOUND):
            asyncio.run(unbound.before_query())
        self.assert_no_client_factory(unbound)

    def test_bound_v4_profile_passes_exact_policy_and_copies_environment(self):
        profile, engine, _manifest, workspace = self.installation()
        fake, env_given = self.bind(profile)
        pin = profile.pin
        expected = {
            'kind': 'trial',
            'identity': {key: workspace[key] for key in ('trial_id', 'attempt', 'input_hash')},
            'data_hash': workspace['input_hash'],
            'user_prompt': USER_TASK,
            'environment': env_given,
            'query_policy': {
                'version': 2,
                'cli_path': pin['cli_path'],
                'model': pin['model'],
                'reasoning': pin['reasoning'],
                'prompt_hash': hashlib.sha256(profile.system_prompt.encode()).hexdigest(),
                'cwd': workspace['path'],
                'tools': BOTH_TOOLS,
                'tool_policy': 'pinned_skill',
            },
        }
        self.assertEqual(fake.arguments, expected)
        frozen_env = fake.arguments['environment']
        # Editing the caller's dict later must not reach the binding.
        env_given['HOME'] = 'caller mutation'
        sdk_options, _ = self.handlers(profile, engine)
        self.assertEqual(sdk_options.env, frozen_env)
        self.assertEqual(sdk_options.allowed_tools, BOTH_TOOLS)
        self.assertEqual(set(sdk_options.mcp_servers), {'fixture', 'skill'})
        self.assertIs(profile.create_client(sdk_options), fake)
        # The same goes for the options object handed back to us.
        sdk_options.env['HOME'] = 'return mutation'
        self.assertEqual(profile.options(engine).env, frozen_env)

    def test_only_v4_profiles_bind_and_only_once(self):
        profile, _engine, _manifest, _workspace = self.installation()
        with fake_native_binding():
            self.assertRaises(
                ValueError, profile.bind_native_runtime, 'reject', environment={}, user_prompt='x'
            )
        self.assert_no_client_factory(profile)
        self.bind(profile)
        self.assertRaises(ValueError, self.bind, profile)
        for older in (1, 2, 3):
            legacy = self.installation(older)[0]
            with self.subTest(version=older):
                self.assertRaises(ValueError, self.bind, legacy)
            self.assert_no_client_factory(legacy)

    def test_v4_read_handlers_return_canonical_envelopes_and_log_fixture_hits(self):
        profile, engine, manifest, _workspace = self.installation()
        self.bind(profile)
        handler_map = self.handlers(profile, engine)[1]
        for name, arguments, content in (
            ('skill_asset_read', F.skill_args(manifest), F.SKILL_CONTENT),
            ('fixture_read', F.fixture_args(), F.FIXTURE_CONTENT),
        ):
            reply = asyncio.run(handler_map[name](arguments))
            envelope = json.loads(reply_text(reply))
            self.assertEqual(reply_text(reply), _json(envelope))
            self.assertEqual(set(envelope), F.ENVELOPE_FIELDS)
            self.assertEqual(envelope['result']['content'], content)
            self.assertIs(reply['is_error'], False)
        self.assertEqual(self.last_broker_status(profile), 'fixture_hit')
        miss = asyncio.run(handler_map['fixture_read']({'path': 'foreign'}))
        self.assertIs(miss['is_error'], True)
        self.assertEqual(json.loads(reply_text(miss))['result'], F.MISS)
        self.assertEqual(self.last_broker_status(profile), 'fixture_miss')

    def _run_one_read_session(self, *, flag=None, early=False, tool=F.SKILL):
        """Play one whole session with a single read; return every artifact it leaves behind.

        With early=True the handler runs before the native init message, so the broker must
        keep the read pending until init binds it to the session.
        """
        from claude_agent_sdk import (
            AssistantMessage,
            ResultMessage,
            SystemMessage,
            ToolUseBlock,
            ToolResultBlock,
            UserMessage,
        )

        profile, engine, manifest, trial_workspace = self.installation()
        fake, _ = self.bind(profile)
        handler_name, arguments = read_call_for(tool, manifest)
        handler = self.handlers(profile, engine)[1][handler_name]

        def perform_read():
            return asyncio.run(handler(arguments))

        if early:
            reply = perform_read()
            before_init = profile.installation_receipt(SESSION)
            self.assertEqual(before_init['read_outcome_proofs'], [])
            self.assertEqual(observed_use(before_init), 'unknown')
        init = SystemMessage('init', {'tools': list(BOTH_TOOLS), 'session_id': SESSION})
        collected = list(profile.observe(init))
        if early:
            self.assertEqual(event_types(collected), ['native_system', BROKER_EVENT])
        request = ToolUseBlock('read-a', tool, arguments)
        assistant = AssistantMessage([request], model=profile.pin['model'], session_id=SESSION)
        collected += profile.observe(assistant)
        if not early:
            reply = perform_read()
        answer = ToolResultBlock('read-a', copy.deepcopy(reply['content']), flag)
        delivered = profile.observe(UserMessage([answer]))
        if not early:
            self.assertEqual(event_types(delivered), [BROKER_EVENT, 'tool_result'])
        collected += delivered
        fake.delivery = {'version': 1, 'engineering_only': 'completed-write-snapshot'}
        final = ResultMessage('success', 0, 0, False, 1, SESSION, result='Exact final\r\n')
        collected += profile.observe(final)
        receipt = first_of_type(collected, 'installation_receipt')['receipt']
        return profile, manifest, trial_workspace, collected, receipt, fake

    def test_read_made_before_init_is_held_until_init_and_keeps_raw_none_flag(self):
        _, manifest, workspace, events, receipt, _ = self._run_one_read_session(early=True)
        correlation = correlate_read_outcomes(manifest, workspace, events)
        self.assertEqual(correlation['verdict'], 'pass')
        self.assertEqual(receipt['read_outcome_proofs'], correlation['proofs'])
        self.assertIs(first_of_type(events, 'tool_result')['native_is_error'], None)

    def test_v4_receipt_keys_proofs_and_delivery_snapshot_are_independent_copies(self):
        profile, _, _, events, receipt, fake = self._run_one_read_session()
        self.assertEqual(
            set(receipt), BASE | {'effective_view', 'read_outcome_proofs', 'native_input_delivery'}
        )
        self.assertEqual(receipt['version'], 4)
        self.assertNotIn('asset_read_proofs', receipt)
        self.assertEqual(observed_use(receipt), 'observed')
        self.assertIsNone(receipt['actual_reasoning'])
        self.assertEqual(receipt['coverage']['reasoning'], 'unknown')
        self.assertEqual(receipt['native_input_delivery'], fake.delivery)
        # What we got is a copy, so clearing it leaves the profile's own record intact.
        receipt['native_input_delivery'].clear()
        receipt['read_outcome_proofs'].clear()
        reread = profile.installation_receipt(SESSION)
        self.assertEqual(reread['native_input_delivery'], fake.delivery)
        self.assertEqual(len(reread['read_outcome_proofs']), 1)
        self.assertIsNone(first_of_type(events, 'usage')['usage'])

    def test_native_error_flag_survives_and_fixture_reads_leave_skill_unobserved(self):
        for native_flag in (False, True):
            events, receipt = self._run_one_read_session(flag=native_flag)[3:5]
            result_event = first_of_type(events, 'tool_result')
            self.assertIs(result_event['is_error'], native_flag)
            self.assertIs(result_event['native_is_error'], native_flag)
            self.assertEqual(observed_use(receipt), 'unknown' if native_flag else 'observed')
        fixture_receipt = self._run_one_read_session(tool=F.FIXTURE)[4]
        self.assertEqual(observed_use(fixture_receipt), 'unknown')

    def test_v1_to_v3_profiles_keep_their_old_receipts_tools_and_empty_env(self):
        extra_keys = {1: set(), 2: {'effective_view'}, 3: {'effective_view', 'asset_read_proofs'}}
        for older, added in extra_keys.items():
            profile, engine, _manifest, _workspace = self.installation(older)
            sdk_options, _ = self.handlers(profile, engine)
            self.assert_no_client_factory(profile)
            self.assertEqual(sdk_options.env, {})
            self.assertEqual(set(profile.installation_receipt(SESSION)), BASE | added)
            expected_tools = BOTH_TOOLS if older == 3 else [F.FIXTURE]
            self.assertEqual(sdk_options.allowed_tools, expected_tools)


if __name__ == '__main__':
    unittest.main()
