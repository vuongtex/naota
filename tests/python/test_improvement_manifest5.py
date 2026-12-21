"""Manifest version 5: a native baseline run that carries no paired effective view.

Nobody may invent that view. Brokers that depend on one refuse to start, and the read
correlators can do no better than 'unknown'.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import unittest

import improvement_sandbox as sandbox
from improvement_skill_asset_broker import SkillAssetBroker
from improvement_read_outcome_broker import PinnedReadOutcomeBroker
from improvement_skill_asset_proof import correlate_asset_reads
from improvement_read_outcome_proof import correlate_read_outcomes
import test_improvement_read_outcome_broker as broker_fixture

REVIEWER_RULES = 'Retain exact owner rules.\n'
ZERO_HASH = '0' * 64


def baseline(version=5):
    """Fixture bundle for ``version`` with its effective view removed."""
    bundle = broker_fixture.manifest(version)
    del bundle['effective_view']
    return bundle


def update_at(route, **changes):
    """Make an edit that walks ``route`` into a manifest and updates the dict found there."""

    def apply(manifest):
        node = manifest
        for step in route:
            node = node[step]
        node.update(changes)

    return apply


def duplicate_first_asset(manifest):
    assets = manifest['assets']
    assets.append(copy.deepcopy(assets[0]))


class NativeBaselineManifestTests(unittest.TestCase):
    def test_baseline_five_has_exact_real_bundle_fields_without_effective_view(self):
        legacy = baseline(1)
        current = baseline()
        validated = sandbox._manifest(current)
        self.assertEqual(validated, current)
        # Field for field it matches version 1 apart from the version number itself,
        self.assertEqual(set(current), set(legacy))
        self.assertEqual({**current, 'version': 1}, legacy)
        # and that number moves the manifest hash while the prompt and effective hash stay.
        self.assertNotEqual(sandbox._hash(current), sandbox._hash(legacy))
        current_prompt = sandbox.trial_system_prompt(current)
        legacy_prompt = sandbox.trial_system_prompt(legacy)
        self.assertEqual(current_prompt.encode(), legacy_prompt.encode())
        self.assertEqual(sandbox._effective_hash(current), sandbox._effective_hash(legacy))
        # Validation hands back its own copy rather than the caller's dict.
        current['assets'][0]['content'] = 'external mutation'
        self.assertEqual(validated['assets'][0]['content'], broker_fixture.SKILL_CONTENT)

    def test_baseline_accepts_the_real_multi_asset_bundle_without_single_view_constraint(self):
        bundle = baseline()
        reviewer_asset = {
            'id': 'agent-revision',
            'path': 'agents/reviewer.md',
            'content': REVIEWER_RULES,
            'hash': broker_fixture.sha(REVIEWER_RULES),
        }
        bundle['assets'].append(reviewer_asset)
        self.assertEqual(sandbox._manifest(bundle), bundle)
        rendered = sandbox.trial_system_prompt(bundle)
        self.assertIn('agents/reviewer.md', rendered)
        self.assertIn(REVIEWER_RULES.strip(), rendered)

    def test_baseline_five_refuses_invented_view_and_unknown_fields(self):
        borrowed_view = broker_fixture.manifest(4)['effective_view']
        for extra in (
            {'effective_view': borrowed_view},
            {'native_verified': True},
            {'provider_accepted': True},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                sandbox._manifest({**baseline(), **extra})

    def test_baseline_five_rechecks_every_protected_content_and_fixture_pin(self):
        edits = (
            update_at(('assets', 0), content='unhashed mutation'),
            update_at(('assets', 0), path='../outside.md'),
            duplicate_first_asset,
            update_at(('baseline_context',), content='unhashed context'),
            update_at(('public_contract',), hash=ZERO_HASH),
            update_at(('case', 'fixtures', 0), hash=ZERO_HASH),
            update_at((), grant_hash='not-a-digest'),
            update_at((), learning_origin='live'),
        )
        for edit in edits:
            bundle = baseline()
            edit(bundle)
            with self.subTest(mutate=edit), self.assertRaises(ValueError):
                sandbox._manifest(bundle)

    def test_paired_view_brokers_refuse_baseline_and_correlators_cannot_claim_read_use(self):
        bundle = baseline()
        area = {'trial_id': 'baseline-trial', 'attempt': 1, 'input_hash': sandbox._hash(bundle)}
        for broker_type in (SkillAssetBroker, PinnedReadOutcomeBroker):
            with self.subTest(broker=broker_type), self.assertRaises(ValueError):
                broker_type(bundle, **area)
        for correlator in (correlate_asset_reads, correlate_read_outcomes):
            self.assertEqual(correlator(bundle, area, [])['verdict'], 'unknown')

    def test_future_or_boolean_versions_remain_unsupported(self):
        unsupported = (True, False, 0, 6, '5')
        for version in unsupported:
            with self.subTest(version=version), self.assertRaises(ValueError):
                sandbox._manifest(baseline(version))


if __name__ == '__main__':
    unittest.main()
