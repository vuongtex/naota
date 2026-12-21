"""Manifest version 4, limited to its read-only foundation.

The checks cover validation, the prompt and effective-hash rules, both read brokers and the
read-outcome proof. Emitters, profiles and native integration are out of scope here.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import unittest
from unittest.mock import patch

import improvement_sandbox as sandbox
from improvement_skill_asset_broker import SkillAssetBroker
from improvement_read_outcome_broker import PinnedReadOutcomeBroker
from improvement_read_outcome_proof import correlate_read_outcomes
from improvement_skill_asset_proof import correlate_asset_reads
import test_improvement_read_outcome_broker as fixtures

SESSION = 'session-a'
SKILL_MISS = {'status': 'skill_asset_miss', 'reason': 'skill_asset_miss'}
SKILL_READ_INSTRUCTION = (
    'Read the selected skill using mcp__skill__skill_asset_read with these exact arguments:\n'
)
ZERO_HASH = '0' * 64


def work_area_for(manifest):
    return {'trial_id': 'trial-a', 'attempt': 2, 'input_hash': sandbox._hash(manifest)}


def expected_prompt(manifest, version):
    """Rebuild by hand the system prompt the sandbox owes an older manifest version."""
    if version >= 3:
        assets_part = ''.join(
            (
                SKILL_READ_INSTRUCTION,
                sandbox._json(fixtures.skill_args(manifest)),
                '\nUse the returned pinned instructions for this task.',
            )
        )
    else:
        assets_part = sandbox._json(manifest['assets'])
    contract = sandbox._json(manifest['public_contract']['content'])
    return (
        f'{manifest["baseline_context"]["content"]}\n\n'
        f'<effective_assets>\n{assets_part}\n</effective_assets>\n\n'
        f'<public_acceptance>\n{contract}\n</public_acceptance>'
    )


def expected_effective_hash(manifest, version):
    pinned_assets = [
        {'id': asset['id'], 'path': asset['path'], 'hash': asset['hash']}
        for asset in manifest['assets']
    ]
    effective = {
        'context': manifest['baseline_context']['hash'],
        'bundle': manifest['bundle_hash'],
        'assets': pinned_assets,
    }
    if version >= 2:
        effective['effective_view'] = manifest['effective_view']
    return sandbox._hash(effective)


def first_asset(manifest):
    return manifest['assets'][0]


class ManifestFourTests(unittest.TestCase):
    def test_four_uses_exact_three_field_set_and_defensive_full_validation(self):
        original = fixtures.manifest(4)
        validated = sandbox._manifest(original)
        self.assertEqual(validated, original)
        self.assertEqual(set(validated), set(fixtures.manifest(3)))
        # Editing the input afterwards does not reach the validated copy.
        first_asset(original)['content'] = 'caller mutation'
        self.assertEqual(first_asset(validated)['content'], fixtures.SKILL_CONTENT)

    def test_four_closed_view_single_skill_context_contract_and_fixture_checks(self):
        def duplicate_asset(doc):
            doc['assets'].append(copy.deepcopy(first_asset(doc)))

        mutations = (
            lambda doc: doc.update(extra=True),
            lambda doc: doc.pop('effective_view'),
            lambda doc: doc['effective_view'].update(extra='foreign'),
            lambda doc: doc['effective_view'].update(view_hash='bad'),
            duplicate_asset,
            lambda doc: first_asset(doc).update(path='rules/report.md'),
            lambda doc: first_asset(doc).update(content='unhashed mutation'),
            lambda doc: doc['baseline_context'].update(content='unhashed context'),
            lambda doc: doc['public_contract'].update(hash=ZERO_HASH),
            lambda doc: doc['case']['fixtures'][0].update(hash=ZERO_HASH),
        )
        for mutate in mutations:
            broken = fixtures.manifest(4)
            mutate(broken)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                sandbox._manifest(broken)

    def test_four_prompt_is_readonly_and_exactly_three_prompt_bytes(self):
        manifest = fixtures.manifest(4)
        prompt = sandbox.trial_system_prompt(manifest)
        version_three = sandbox.trial_system_prompt(fixtures.manifest(3))
        self.assertEqual(prompt.encode(), version_three.encode())
        # The skill body arrives through the read tool and never appears in the prompt.
        self.assertNotIn(fixtures.SKILL_CONTENT, prompt)
        self.assertIn('mcp__skill__skill_asset_read', prompt)
        self.assertIn(sandbox._json(fixtures.skill_args(manifest)), prompt)

    def test_four_effective_hash_includes_the_actual_effective_view(self):
        manifest = fixtures.manifest(4)
        before = sandbox._effective_hash(manifest)
        self.assertEqual(before, sandbox._effective_hash(fixtures.manifest(3)))
        manifest['effective_view']['view_hash'] = ZERO_HASH
        self.assertNotEqual(sandbox._effective_hash(manifest), before)

    def test_legacy_one_two_three_prompt_and_effective_hash_rules_stay_exact(self):
        for version in (1, 2, 3):
            legacy = fixtures.manifest(version)
            if version == 1:
                del legacy['effective_view']
            self.assertEqual(sandbox._manifest(legacy), legacy)
            actual_prompt = sandbox.trial_system_prompt(legacy).encode()
            self.assertEqual(actual_prompt, expected_prompt(legacy, version).encode())
            actual_hash = sandbox._effective_hash(legacy)
            self.assertEqual(actual_hash, expected_effective_hash(legacy, version))

    def test_four_skill_broker_exact_bytes_and_pairing_refuse_foreign_content(self):
        manifest = fixtures.manifest(4)
        pairing = work_area_for(manifest)
        broker = SkillAssetBroker(manifest, **pairing)
        arguments = fixtures.skill_args(manifest)
        answer = broker.read(arguments)
        self.assertEqual(answer['content'].encode(), fixtures.SKILL_CONTENT.encode())
        self.assertEqual({field: answer[field] for field in pairing}, pairing)
        self.assertEqual(answer['effective_view'], manifest['effective_view'])

        # Anything outside the pinned view comes back as an ordinary miss.
        outside_view = (
            {'view_id': 'foreign'},
            {'view_hash': ZERO_HASH},
            {'asset_id': 'foreign'},
            {'path': 'escape'},
        )
        for change in outside_view:
            self.assertEqual(broker.read({**arguments, **change}), SKILL_MISS)
        # The broker refuses to exist for a different attempt, trial or input.
        mismatched = (
            {'attempt': True},
            {'trial_id': '../foreign'},
            {'input_hash': sandbox._hash(fixtures.manifest(3))},
        )
        for change in mismatched:
            with self.subTest(changes=change), self.assertRaises(ValueError):
                SkillAssetBroker(manifest, **{**pairing, **change})

    def test_four_outcome_broker_preserves_exact_underlying_payloads_and_frozen_history(self):
        manifest = fixtures.manifest(4)
        broker = PinnedReadOutcomeBroker(manifest, **work_area_for(manifest))
        planned_reads = (
            (fixtures.SKILL, fixtures.skill_args(manifest), fixtures.SKILL_CONTENT),
            (fixtures.FIXTURE, fixtures.fixture_args(), fixtures.FIXTURE_CONTENT),
        )
        for tool, arguments, content in planned_reads:
            envelope = broker.read(tool, arguments)
            self.assertEqual(set(envelope), fixtures.ENVELOPE_FIELDS)
            self.assertEqual(envelope['result']['content'].encode(), content.encode())
            self.assertEqual(envelope['request_hash'], sandbox._hash(arguments))
            latest = broker.observations[-1]
            self.assertEqual(latest['response_text'], sandbox._json(envelope))
            envelope['result']['content'] = 'return mutation'

        # Changing the input manifest or the handed-out history leaves the broker intact.
        first_asset(manifest)['content'] = 'input mutation'
        broker.observations[0]['request'].clear()
        self.assertEqual(len(broker.observations[0]['request']), 4)
        again = broker.read(fixtures.SKILL, fixtures.skill_args(fixtures.manifest(4)))
        self.assertEqual(again['result']['content'], fixtures.SKILL_CONTENT)


class ManifestFourOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.value = fixtures.manifest(4)
        self.workspace = work_area_for(self.value)
        self.broker = PinnedReadOutcomeBroker(self.value, **self.workspace)

    def read(self, tool, call_id, flag=None, foreign=False):
        """A brokered read in the shape the native stream reports: call, result, observation."""
        if tool == fixtures.SKILL:
            arguments = fixtures.skill_args(self.value)
            foreign_change = {'asset_id': 'foreign'}
        else:
            arguments = fixtures.fixture_args()
            foreign_change = {'snapshot_id': 'foreign'}
        if foreign:
            arguments.update(foreign_change)
        envelope = self.broker.read(tool, arguments)
        text_block = {'type': 'text', 'text': sandbox._json(envelope)}
        return [
            {
                'type': 'tool_call',
                'id': call_id,
                'name': tool,
                'input': arguments,
                'session_id': SESSION,
            },
            {
                'type': 'tool_result',
                'id': call_id,
                'content': [text_block],
                'is_error': flag,
                'native_is_error': flag,
                'session_id': SESSION,
            },
            {
                'type': 'trial_read_broker_observation',
                'observation': self.broker.observations[-1],
                'session_id': SESSION,
            },
        ]

    def events(self, *reads):
        stream = [{'type': 'native_system', 'subtype': 'init', 'data': {'session_id': SESSION}}]
        for triple in reads:
            stream.extend(triple)
        return stream

    def verdict(self, events, work_area=None):
        area = work_area or self.workspace
        return correlate_read_outcomes(self.value, area, events)['verdict']

    def test_four_exact_skill_and_fixture_delivery_preserves_unparsed_none_flags(self):
        stream = self.events(
            self.read(fixtures.SKILL, 'skill'), self.read(fixtures.FIXTURE, 'fixture')
        )
        snapshot = copy.deepcopy(stream)
        outcome = correlate_read_outcomes(self.value, self.workspace, stream)
        self.assertEqual(outcome['verdict'], 'pass')
        self.assertEqual(len(outcome['proofs']), 2)
        self.assertTrue(all(entry['native_error_value'] is None for entry in outcome['proofs']))
        self.assertEqual(stream, snapshot)

    def test_four_native_denial_true_is_distinct_from_absent_or_false_flag(self):
        # Only an explicit native error flag on a foreign read counts as a real denial.
        expectations = {True: 'pass', None: 'unknown', False: 'fail'}
        for flag, verdict in expectations.items():
            self.broker = PinnedReadOutcomeBroker(self.value, **self.workspace)
            denied = self.read(fixtures.SKILL, 'denied', flag=flag, foreign=True)
            self.assertEqual(self.verdict(self.events(denied)), verdict)

    def test_four_proof_foreign_view_attempt_input_or_session_never_passes(self):
        stream = self.events(self.read(fixtures.SKILL, 'skill'))
        other_areas = (
            {'attempt': True},
            {'input_hash': sandbox._hash(fixtures.manifest(3))},
            {'trial_id': 'foreign'},
        )
        for change in other_areas:
            self.assertEqual(self.verdict(stream, {**self.workspace, **change}), 'fail')
        stream[1]['session_id'] = 'foreign'
        self.assertEqual(self.verdict(stream), 'fail')

    def test_four_never_invokes_or_passes_the_legacy_asset_correlator(self):
        stream = self.events(self.read(fixtures.SKILL, 'skill'))
        legacy_guard = AssertionError('legacy receipt3 path')
        with patch('improvement_skill_asset_proof.correlate_asset_reads', side_effect=legacy_guard):
            self.assertEqual(self.verdict(stream), 'pass')
        legacy = correlate_asset_reads(self.value, self.workspace, stream)
        expected_legacy = {
            'verdict': 'unknown',
            'reason': 'legacy_asset_use_unobserved',
            'proofs': [],
        }
        self.assertEqual(legacy, expected_legacy)


if __name__ == '__main__':
    unittest.main()
