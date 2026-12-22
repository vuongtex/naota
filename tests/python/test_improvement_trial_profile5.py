"""The baseline5 trial profile and the SDK's first owned write; no CLI or account is touched.

In a baseline5 trial the original skill sits inline in the prompt, so the fixture reader is the
only tool. Before binding, the profile has to refuse to run; once bound, it freezes the
environment it was given, and whatever it could not observe is reported as unknown.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio, copy, hashlib, json, os, subprocess, sys, unittest
from dataclasses import replace
from unittest.mock import patch

# Mã server được kiểm
from improvement_store import _hash

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_manifest5 as manifest5
import test_improvement_native_skill_reads as skill_reads
import test_improvement_trial_profile4 as profile4
import test_improvement_native_profile as native_suite

OWNER_RULES = 'Retain exact authorized owner rules. Café 日本語.\n'
BASELINE_SESSION = 'engineering-baseline-session'
BASELINE_POLICY = 'baseline_inline'
SKILL_READER = 'mcp__skill__skill_asset_read'
INPUT_HASH = 'b' * 64
BASELINE_IDENTITY = {'trial_id': 'baseline-owned', 'attempt': 1, 'input_hash': INPUT_HASH}
# The dispatcher starts the CLI with CREATE_NO_WINDOW | DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP.
WINDOWS_CREATION_FLAGS = 0x08000006
UNBOUND = 'native.*unbound'
POLICY_DRIFT = 'native_profile_query_policy_drift'
FIXTURE_ONLY = [profile4.F.FIXTURE]


def text_digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check_dispatch(argv, engine, policy):
    from improvement_query_dispatch import validate_query_dispatch

    return validate_query_dispatch(
        argv,
        command_line=subprocess.list2cmdline(argv),
        executable=None,
        cwd=engine.cwd,
        creationflags=WINDOWS_CREATION_FLAGS,
        expected=policy,
    )


class TrialProfileFiveTests(unittest.TestCase):
    # Other suites build this class and call `installation`; `bind` and `handlers` come from
    # the profile4 suite. Keep all three names.
    def installation(self):
        manifest = manifest5.baseline()
        manifest['assets'][0].update(content=OWNER_RULES, hash=text_digest(OWNER_RULES))
        with patch.object(skill_reads, 'make_manifest', return_value=manifest):
            return skill_reads.NativeSkillProfileTests.installation(self, 5)

    bind = profile4.TrialProfileFourTests.bind
    handlers = profile4.TrialProfileFourTests.handlers

    def test_unbound_profile_offers_no_options_query_or_client(self):
        unbound, engine, _manifest, _workspace = self.installation()
        with self.assertRaisesRegex(ValueError, UNBOUND):
            unbound.options(engine)
        with self.assertRaisesRegex(ValueError, UNBOUND):
            asyncio.run(unbound.before_query())
        self.assertFalse(hasattr(unbound, 'create_client'))

    def test_bound_profile_keeps_only_the_fixture_tool_and_a_frozen_environment(self):
        trial_profile, engine, manifest, workspace = self.installation()
        fake, frozen_env = self.bind(trial_profile)
        arguments = fake.arguments
        query_policy = arguments['query_policy']
        self.assertEqual(query_policy['tool_policy'], BASELINE_POLICY)
        self.assertEqual(query_policy['tools'], FIXTURE_ONLY)
        expected_identity = {key: workspace[key] for key in ('trial_id', 'attempt', 'input_hash')}
        self.assertEqual(arguments['identity'], expected_identity)
        self.assertEqual(arguments['data_hash'], workspace['input_hash'])

        sdk_options = trial_profile.options(engine)
        self.assertEqual(sdk_options.allowed_tools, FIXTURE_ONLY)
        self.assertEqual(set(sdk_options.mcp_servers), {'fixture'})
        self.assertEqual(sdk_options.env, frozen_env)
        # The options keep a private copy; editing the caller's dict must not leak into them.
        frozen_env['HOME'] = 'caller mutation'
        self.assertNotEqual(sdk_options.env['HOME'], frozen_env['HOME'])
        self.assertIs(trial_profile.create_client(sdk_options), fake)
        self.assertRaises(ValueError, self.bind, trial_profile)
        self.assertNotIn('effective_view', manifest)

    def test_receipt_records_absent_delivery_and_never_guesses_reads_or_reasoning(self):
        from claude_agent_sdk import SystemMessage

        trial_profile, engine, manifest, _workspace = self.installation()
        self.bind(trial_profile)
        trial_profile.options(engine)
        init = SystemMessage('init', {'tools': list(FIXTURE_ONLY), 'session_id': BASELINE_SESSION})
        trial_profile.observe(init)

        receipt = trial_profile.installation_receipt(BASELINE_SESSION)
        self.assertEqual(receipt['version'], 5)
        self.assertEqual(set(receipt), profile4.BASE | {'native_input_delivery'})
        for unset in ('native_input_delivery', 'actual_reasoning'):
            self.assertIsNone(receipt[unset])
        # Nothing was observed, so both the reasoning and the skill use stay unknown.
        self.assertEqual(receipt['coverage']['reasoning'], 'unknown')
        self.assertEqual(receipt['asset_revisions'][0]['observed_use'], 'unknown')
        self.assertEqual(receipt['bundle_hash'], manifest['bundle_hash'])
        for absent in ('effective_view', 'read_outcome_proofs'):
            self.assertNotIn(absent, receipt)

    @unittest.skipUnless(
        os.name == 'nt', 'query dispatch pins a Windows absolute CLI path and creation flags'
    )
    def test_real_sdk_command_line_passes_only_the_baseline_policy(self):
        from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

        trial_profile, engine, _manifest, _workspace = self.installation()
        fake, _env = self.bind(trial_profile)
        sdk_options = replace(trial_profile.options(engine), permission_prompt_tool_name='stdio')
        command = SubprocessCLITransport(prompt='', options=sdk_options)._build_command()
        query_policy = fake.arguments['query_policy']

        accepted = check_dispatch(command, engine, query_policy)
        self.assertEqual(accepted['tool_policy'], BASELINE_POLICY)
        self.assertEqual(accepted['tools'], FIXTURE_ONLY)

        # Slipping the skill reader into --allowedTools has to be rejected.
        smuggled = list(command)
        tools_at = smuggled.index('--allowedTools') + 1
        smuggled[tools_at] = f'{smuggled[tools_at]},{SKILL_READER}'
        self.assertRaises(ValueError, check_dispatch, smuggled, engine, query_policy)


@unittest.skipUnless(
    os.name == 'nt' and sys.flags.isolated, 'actual SDK transport requires isolated Windows driver'
)
class NativeBaselineBindingTests(unittest.IsolatedAsyncioTestCase):
    # Setup, teardown and transport helpers are taken from the native profile suite by name.
    donor = native_suite.NativeProfileTests
    asyncSetUp = donor.asyncSetUp
    asyncTearDown = donor.asyncTearDown
    preflight = donor.preflight
    options = donor.options
    policy = donor.policy
    connect = donor.connect
    frame = donor.frame
    del donor

    def baseline_query_policy(self):
        merged = dict(self.policy())
        merged['tool_policy'] = BASELINE_POLICY
        return merged

    def make_binding(self, kind, identity, user_prompt):
        """A real NativeProfileBinding carrying the baseline policy; call after preflight."""
        from improvement_native_profile import NativeProfileBinding

        return NativeProfileBinding(
            self.owner,
            kind=kind,
            identity=identity,
            data_hash=INPUT_HASH,
            user_prompt=user_prompt,
            environment=copy.deepcopy(self.env),
            query_policy=self.baseline_query_policy(),
        )

    async def test_first_sdk_write_records_the_trial_identity_and_nothing_more(self):
        await self.preflight()
        native_binding = self.make_binding(
            'trial', dict(BASELINE_IDENTITY), 'Exact wrapper \u0111\u1ed1i so\u00e1t\r\n'
        )
        transport = native_binding.create_client(self.options())._custom_transport
        await self.connect(transport)
        self.assertIsNone(native_binding.completed_delivery)
        await transport.write(self.frame())

        delivery = native_binding.completed_delivery
        for field, expected in (
            ('kind', 'trial'),
            ('identity', BASELINE_IDENTITY),
            ('data_hash', INPUT_HASH),
            ('user_frame_hash', text_digest(self.frame())),
        ):
            self.assertEqual(delivery[field], expected)
        # A finished write only proves delivery; acceptance and understanding remain unknown.
        for aspect in ('provider_acceptance', 'native_read_ack', 'comprehension'):
            self.assertEqual(delivery['coverage'][aspect], 'unknown')

    async def test_an_operation_may_not_use_the_baseline_trial_policy(self):
        await self.preflight()
        operation_identity = dict(
            operation_id='op-native',
            attempt=1,
            role='improver',
            purpose='improve_propose',
            input_hash=INPUT_HASH,
        )
        with self.assertRaisesRegex(ValueError, POLICY_DRIFT):
            self.make_binding('operation', operation_identity, 'Exact wrapper')


if __name__ == '__main__':
    unittest.main()
