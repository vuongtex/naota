"""Pure v4 identity; fixture shapes are never grants, Trial rows or readiness."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import importlib
import importlib.util
import unittest

import improvement_store as IM
from improvement_experiment_protocol import validate_request_v2, logical_key_v2


def request(variant='baseline'):
    engine = {
        'version': 1,
        'provider': 'anthropic-cli',
        'engine_id': 'claude-sdk',
        'model': 'shape-only-model',
        'reasoning': 'medium',
        'cli_path': 'C:/synthetic/never.exe',
        'cli_hash': 'a' * 64,
        'cli_version': 'shape-only',
        'sdk_version': 'shape-only',
        'profile_version': 'shape-only',
        'profile_hash': 'b' * 64,
    }
    return {
        'version': 4,
        'pins': {
            'experiment_id': 'view_experiment',
            'base_bundle_hash': 'c' * 64,
            'candidate_bundle_hash': 'd' * 64,
            'contract_hash': 'e' * 64,
            'case_set_hash': 'f' * 64,
            'engine_config_hash': IM._hash(engine),
            'grant_hash': '0' * 64,
            'scope_hash': '1' * 64,
            'policy_version': 0,
        },
        'case_set_id': 'view_cases',
        'case_id': 'case_tuning',
        'variant': variant,
        'repeat': 1,
        'engine_config': engine,
        'baseline_context_hash': '2' * 64,
        'target_generations': {'view_target': 1},
        'deadline_at': 2_000_000_000.0,
        'lineage': {
            'version': 1,
            'context_id': 'view_context',
            'definition_hash': '3' * 64,
            'comparison_id': 'view_comparison',
            'comparison_hash': '4' * 64,
            'matrix_hash': '5' * 64,
            'arm_ordinal': 1,
            'arm_hash': 'd' * 64,
            'candidate_id': 'view_candidate',
            'pair_id': '6' * 64,
            'cell_position': 0 if variant == 'baseline' else 1,
        },
        'view': {
            'view_id': 'view_' + variant,
            'view_hash': ('7' if variant == 'baseline' else '8') * 64,
            'binding_hash': '9' * 64,
        },
    }


class ViewTrialProtocolTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_view_trial_protocol'),
            'Explicit v4 trial protocol is absent',
        )
        self.protocol = importlib.import_module('improvement_view_trial_protocol')

    def reject(self, value):
        with self.assertRaises((ValueError, TypeError)):
            self.protocol.validate_request_v4(value)

    def test_exact_full_v4_normalization_preserves_both_variants_without_aliasing(self):
        for flavor in ('baseline', 'candidate'):
            val = request(flavor)
            prior = copy.deepcopy(val)
            canonicalized = self.protocol.validate_request_v4(val)
            self.assertEqual(canonicalized, prior)
            self.assertEqual(canonicalized['version'], 4)
            canonicalized['view']['view_hash'] = '0' * 64
            self.assertEqual(val, prior)

    def test_closed_view_and_root_fields_never_accept_readiness_or_approval_flags(self):
        for column in (
            'allow_unknown',
            'owner_approved',
            'candidate_ready',
            'native_ready',
            'trial_id',
        ):
            self.reject({**request(), column: True})
            val = request()
            val['view'][column] = True
            self.reject(val)
        for column in ('view_id', 'view_hash', 'binding_hash'):
            val = request()
            del val['view'][column]
            self.reject(val)
        val = request()
        del val['view']
        self.reject(val)

    def test_view_ids_and_hashes_are_exact_bounded_values(self):
        for faulty in ('../view', '', None, True, 'v' * 129):
            val = request()
            val['view']['view_id'] = faulty
            self.reject(val)
        for column in ('view_hash', 'binding_hash'):
            for faulty in ('A' * 64, 'a' * 63, None, True):
                val = request()
                val['view'][column] = faulty
                self.reject(val)

    def test_shared_pins_types_and_lineage_keep_existing_exact_validation(self):
        for edits in (
            {'version': True},
            {'version': 2},
            {'version': 3},
            {'repeat': True},
            {'variant': 'live'},
            {'deadline_at': float('inf')},
            {'deadline_at': True},
        ):
            self.reject({**request(), **edits})
        for edits in (
            {'cell_position': 4000},
            {'cell_position': True},
            {'arm_ordinal': 4},
            {'arm_hash': 'a' * 64},
        ):
            val = request()
            val['lineage'].update(edits)
            self.reject(val)

    def test_v4_logical_identity_cannot_collide_with_v2_or_changed_view_binding(self):
        val = request()
        mapped = {key: child for key, child in val.items() if key != 'view'} | {'version': 2}
        wanted = self.protocol.logical_key_v4(val)
        self.assertNotEqual(wanted, logical_key_v2(mapped))
        for edits in (
            {'view_id': 'different_view'},
            {'view_hash': 'a' * 64},
            {'binding_hash': 'b' * 64},
        ):
            modified = copy.deepcopy(val)
            modified['view'].update(edits)
            self.assertNotEqual(wanted, self.protocol.logical_key_v4(modified))
        self.assertNotEqual(wanted, self.protocol.logical_key_v4(request('candidate')))
        afterwards = {**val, 'deadline_at': val['deadline_at'] + 1}
        self.assertEqual(wanted, self.protocol.logical_key_v4(afterwards))
        self.assertNotEqual(IM._hash(val), IM._hash(afterwards))

    def test_qualification_identity_is_shape_only_and_v2_does_not_accept_v4(self):
        val = {**request('candidate'), 'qualification_id': 'qualified_shape_only'}
        self.assertEqual(self.protocol.validate_request_v4(val), val)
        with self.assertRaises(ValueError):
            validate_request_v2(val)
        mapped = {key: child for key, child in val.items() if key != 'view'} | {'version': 2}
        self.assertEqual(validate_request_v2(mapped), mapped)
        self.reject({**val, 'qualification_id': True})


if __name__ == '__main__':
    unittest.main()
