"""Observations of closed children are reused by qualification; no CLI or engine is started."""

from _paths import ROOT, SERVER  # noqa: F401

from contextlib import contextmanager
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

TEST_ROOT = Path(tempfile.mkdtemp(prefix='observed-verify-'))
for key, name in {
    'NAOTA_STATE_DIR': 'state',
    'BRAINS_DIR': 'brains',
    'OBSIDIAN_VAULT_PATH': 'vault',
    'BRAIN_PATH': 'brain',
    'SOURCES_PATH': 'sources',
}.items():
    os.environ[key] = str(TEST_ROOT / name)

import improvement_claude as adapter


class ObservedVerificationTests(unittest.TestCase):
    def setUp(self):
        self.pin = dict(
            version=1,
            provider='anthropic-cli',
            engine_id='claude-sdk',
            model='claude-opus-5-5',
            reasoning='medium',
            cli_path=str(TEST_ROOT / 'claude.exe'),
            cli_hash='a' * 64,
            cli_version='2.1.304',
            sdk_version='0.2.116',
            profile_version=adapter.PROFILE_VERSION,
            profile_hash='b' * 64,
        )
        self.observed = dict(
            platform='win32',
            cli_hash='a' * 64,
            cli_version='2.1.304',
            sdk_version='0.2.116',
            profile_hash='b' * 64,
            managed_policy='absent',
            auth=dict(logged_in=True, method='claude.ai', provider='firstParty', plan='max'),
        )

    @contextmanager
    def registered(self, qualification='c' * 64):
        with (
            patch.object(adapter, '_profile_qualification', return_value=qualification),
            patch.object(
                adapter, 'VERIFIED_NATIVE_RUNTIMES', {('win32', '2.1.304', 'a' * 64, '0.2.116')}
            ),
            patch.object(adapter, 'profile_hash', return_value='b' * 64),
            patch.object(adapter.importlib.metadata, 'version', return_value='0.2.116'),
            patch.object(
                adapter.subprocess, 'run', side_effect=AssertionError('unexpected CLI call')
            ),
        ):
            yield

    def confirm_observation(self, value=None):
        subject_item = adapter.ClaudeTrialAdapter(self.pin)
        self.assertTrue(
            callable(getattr(subject_item, 'verify_observed', None)),
            'closed observed-runtime verifier missing',
        )
        with patch.object(
            adapter, '_runtime_observation', side_effect=AssertionError('repeated native preflight')
        ):
            return subject_item.verify_observed(self.observed if value is None else value)

    def test_same_capability_as_legacy_without_repeating_precheck_and_defensive_result(self):
        with (
            self.registered(),
            patch.object(
                adapter, '_runtime_observation', return_value=copy.deepcopy(self.observed)
            ),
        ):
            old_style = adapter.ClaudeTrialAdapter(self.pin).verify()
        with self.registered():
            outcome = self.confirm_observation()
        self.assertTrue(outcome['supported'])
        self.assertEqual(outcome, old_style)
        self.observed['auth']['plan'] = 'changed'
        self.assertEqual(outcome['runtime']['auth']['plan'], 'max')

    def test_no_registration_never_creates_capability(self):
        with self.registered(None):
            outcome = self.confirm_observation()
        self.assertEqual(outcome['reason'], 'native_profile_unqualified')
        self.assertNotIn('capability_hash', outcome)

    def test_runtime_deviation_never_switches_requested_configuration(self):
        for lookup_key, item_value in (
            ('cli_hash', 'd' * 64),
            ('cli_version', '9.9.9'),
            ('sdk_version', '9.9.9'),
            ('profile_hash', 'd' * 64),
            ('platform', 'linux'),
        ):
            with self.subTest(key=lookup_key), self.registered():
                outcome = self.confirm_observation({**self.observed, lookup_key: item_value})
                self.assertFalse(outcome['supported'])
                self.assertEqual(
                    outcome['requested'],
                    {k: self.pin[k] for k in ('provider', 'engine_id', 'model', 'reasoning')},
                )

    def test_managed_policy_and_auth_uncertainty_are_not_supported(self):
        variants = [
            {**self.observed, 'managed_policy': condition} for condition in ('present', 'unknown')
        ]
        variants += [
            {**self.observed, 'auth': {**self.observed['auth'], lookup_key: item_value}}
            for lookup_key, item_value in (
                ('logged_in', False),
                ('method', None),
                ('provider', 'other'),
                ('plan', 'enterprise'),
            )
        ]
        for item_value in variants:
            with self.subTest(value=item_value), self.registered():
                self.assertFalse(self.confirm_observation(item_value)['supported'])

    def test_closed_observation_declines_private_additional_fields_and_bad_types(self):
        class Foreign(dict):
            pass

        variants = [
            Foreign(self.observed),
            {**self.observed, 'nonce': 'sensitive-sentinel'},
            {k: v for k, v in self.observed.items() if k != 'cli_version'},
            {**self.observed, 'auth': {**self.observed['auth'], 'token': 'sensitive-sentinel'}},
            {**self.observed, 'auth': {**self.observed['auth'], 'logged_in': 1}},
            {**self.observed, 'cli_hash': True},
        ]
        for item_value in variants:
            with self.subTest(value=item_value), self.registered():
                outcome = self.confirm_observation(item_value)
                self.assertFalse(outcome['supported'])
                self.assertNotIn('capability_hash', outcome)
                self.assertNotIn('sensitive-sentinel', json.dumps(outcome))

    def test_unsupported_pin_never_uses_observation_to_bypass_policy(self):
        self.pin['provider'] = 'unselected-provider'
        with self.registered():
            outcome = self.confirm_observation()
        self.assertEqual(outcome['reason'], 'unsupported_trial_configuration')
        self.assertNotIn('capability_hash', outcome)

    def test_asserted_pin_metadata_may_not_hide_actual_local_source_or_sdk_deviation(self):
        for variant in ('source', 'sdk_version', 'sdk_unavailable'):
            with self.subTest(kind=variant), self.registered():
                if variant == 'source':
                    defect = patch.object(adapter, 'profile_hash', return_value='d' * 64)
                elif variant == 'sdk_version':
                    defect = patch.object(
                        adapter.importlib.metadata, 'version', return_value='9.9.9'
                    )
                else:
                    defect = patch.object(
                        adapter.importlib.metadata,
                        'version',
                        side_effect=adapter.importlib.metadata.PackageNotFoundError(
                            'claude-agent-sdk'
                        ),
                    )
                with defect:
                    outcome = self.confirm_observation()
                self.assertFalse(outcome['supported'])
                self.assertNotIn('capability_hash', outcome)


if __name__ == '__main__':
    unittest.main()
