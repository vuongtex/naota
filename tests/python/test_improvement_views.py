"""Pure view identity only; these metadata fixtures give no runtime authority."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import importlib
import importlib.util
import unittest

import improvement_store as IM


def manifest(variant='baseline'):
    goal = {
        'target_id': 'target_view',
        'base_revision_id': 'revision_base',
        'base_hash': 'a' * 64,
        'base_generation': 1,
        'canonical_ref': 'skills/reconcile/SKILL.md',
        'identity': 'b' * 64,
        'protected_hash': 'd' * 64,
        'ownership': 'user_protected',
    }
    return {
        'version': 1,
        'evidence_class': 'technical',
        'brain_id': 'synthetic-brain',
        'experiment_id': 'experiment_view',
        'context_id': 'context_view',
        'context_generation': 1,
        'comparison_id': 'comparison_view',
        'comparison_hash': '1' * 64,
        'definition_hash': '2' * 64,
        'arm_ordinal': 1,
        'arm_hash': '3' * 64,
        'candidate_id': 'candidate_view',
        'variant': variant,
        'target': goal,
        'engine_config_hash': '4' * 64,
        'baseline_context_hash': '5' * 64,
        'contract_hash': '6' * 64,
        'case_set_hash': '7' * 64,
        'grant_hash': '8' * 64,
        'scope_hash': '9' * 64,
        'policy_version': 0,
        'source_authority_hash': 'e' * 64,
        'semantic': {
            'receipt_id': 'semantic_view',
            'binding_hash': 'f' * 64,
            'assessment_hash': '0' * 64,
            'dependency_hash': '1' * 64,
            'owner_event_key': None,
        },
        'assets': [
            {
                'id': 'revision_base' if variant == 'baseline' else 'candidate_view',
                'canonical_ref': goal['canonical_ref'],
                'before_hash': goal['base_hash'],
                'content_hash': goal['base_hash'] if variant == 'baseline' else 'c' * 64,
                'identity': goal['identity'],
                'authority_hash': 'e' * 64,
                'origin': variant,
            }
        ],
    }


class ViewProtocolTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_view_protocol'),
            'The exact immutable view protocol is absent',
        )
        self.protocol = importlib.import_module('improvement_view_protocol')

    def reject(self, value):
        with self.assertRaises((ValueError, TypeError)):
            self.protocol.view_manifest(value)

    def test_both_variants_have_exact_stable_independent_identity(self):
        fingerprints = []
        for flavor in ('baseline', 'candidate'):
            val = manifest(flavor)
            observed = self.protocol.view_manifest(val)
            self.assertEqual(observed, val)
            self.assertEqual(self.protocol.view_hash(val), IM._hash(observed))
            fingerprints.append(self.protocol.view_hash(val))
            observed['assets'][0]['content_hash'] = 'f' * 64
            self.assertNotEqual(observed, val, 'Validation returned a mutable alias of its input')
        self.assertNotEqual(*fingerprints)

    def test_ordering_changes_no_hash_but_source_authority_changes_it(self):
        val = manifest()
        shuffled = {key: val[key] for key in reversed(val)}
        shuffled['target'] = dict(reversed(list(val['target'].items())))
        self.assertEqual(self.protocol.view_hash(val), self.protocol.view_hash(shuffled))
        modified = copy.deepcopy(val)
        modified['source_authority_hash'] = 'f' * 64
        modified['assets'][0]['authority_hash'] = 'f' * 64
        self.assertNotEqual(self.protocol.view_hash(val), self.protocol.view_hash(modified))

    def test_runtime_flags_and_self_referential_identity_are_not_manifest_fields(self):
        for label in (
            'native_ready',
            'semantic_ok',
            'owner_approved',
            'view_id',
            'view_hash',
            'manifest_blob_hash',
        ):
            with self.subTest(key=label):
                self.reject({**manifest(), label: True})

    def test_missing_fields_and_unsupported_versions_or_evidence_classes_reject(self):
        for label in manifest():
            val = manifest()
            del val[label]
            with self.subTest(key=label):
                self.reject(val)
        for label, faulty in (
            ('version', True),
            ('version', 2),
            ('evidence_class', 'business'),
            ('variant', 'live'),
        ):
            self.reject({**manifest(), label: faulty})

    def test_generations_policy_and_ordinal_are_bounded_integers(self):
        for label in ('context_generation', 'policy_version', 'arm_ordinal'):
            for faulty in (True, 1.0, -1, 2**63):
                with self.subTest(key=label, bad=faulty):
                    self.reject({**manifest(), label: faulty})
        self.reject({**manifest(), 'arm_ordinal': 4})
        val = manifest()
        val['target']['base_generation'] = True
        self.reject(val)

    def test_hashes_require_exact_lowercase_sha256(self):
        for faulty in ('A' * 64, 'a' * 63, '', None, True):
            self.reject({**manifest(), 'comparison_hash': faulty})
            val = manifest()
            val['semantic']['assessment_hash'] = faulty
            self.reject(val)

    def test_single_primary_body_cannot_expand_into_additional_assets(self):
        for resources in ([], [manifest()['assets'][0]] * 2):
            self.reject({**manifest(), 'assets': resources})
        val = manifest()
        val['assets'][0]['content'] = 'Unpinned new instructions.'
        self.reject(val)

    def test_only_canonical_user_skill_paths_and_ownership_are_valid(self):
        for location in (
            '../skills/reconcile/SKILL.md',
            '.claude/skills/reconcile/SKILL.md',
            'agents/reconcile.md',
            'skills/CON/SKILL.md',
            'skills/con/SKILL.md',
            'skills/com1/SKILL.md',
            'skills/reconcile/helper.py',
        ):
            val = manifest()
            val['target']['canonical_ref'] = location
            val['assets'][0]['canonical_ref'] = location
            with self.subTest(path=location):
                self.reject(val)
        for possession in ('system', 'pack_managed', True):
            val = manifest()
            val['target']['ownership'] = possession
            self.reject(val)

    def test_variant_asset_and_original_target_must_match_exactly(self):
        for label, faulty in (
            ('id', 'other_revision'),
            ('canonical_ref', 'skills/other/SKILL.md'),
            ('before_hash', 'f' * 64),
            ('identity', 'f' * 64),
            ('authority_hash', 'f' * 64),
            ('origin', 'candidate'),
            ('content_hash', 'f' * 64),
        ):
            val = manifest()
            val['assets'][0][label] = faulty
            with self.subTest(key=label):
                self.reject(val)
        val = manifest('candidate')
        val['assets'][0]['id'] = val['target']['base_revision_id']
        self.reject(val)

    def test_semantic_owner_reference_is_data_not_an_approval_flag(self):
        val = manifest()
        val['semantic']['owner_event_key'] = 'owner-reviewed-exact-view'
        self.assertEqual(self.protocol.view_manifest(val), val)
        for faulty in (True, {}, '', 'x' * 7, 'x' * 161, 'x' * 201):
            val['semantic']['owner_event_key'] = faulty
            self.reject(val)

    def test_identifiers_are_bounded_and_never_paths(self):
        for faulty in ('../other', '', 'x' * 129, True):
            self.reject({**manifest(), 'candidate_id': faulty})
        self.reject({**manifest(), 'brain_id': 'x' * 1001})


if __name__ == '__main__':
    unittest.main()
