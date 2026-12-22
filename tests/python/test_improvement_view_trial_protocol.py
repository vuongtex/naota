"""Shape checks for v4 trial requests (the ones that carry a view) and their logical key.

Everything here is plain dictionaries. The sample built by `request` only has the right shape:
it is never saved as a Trial, grants no permission and claims no readiness. The view checks
test imports `request` from this module, so that name is part of its surface.
"""

import _paths  # noqa: F401

import copy, importlib, importlib.util, unittest

# Mã server được kiểm
from improvement_experiment_protocol import logical_key_v2, validate_request_v2
import improvement_store as IM

# Fields that would let a request vouch for itself; v4 must refuse each of them anywhere.
SELF_APPROVAL_FLAGS = (
    'allow_unknown',
    'owner_approved',
    'candidate_ready',
    'native_ready',
    'trial_id',
)
VIEW_PARTS = ('view_id', 'view_hash', 'binding_hash')

FAKE_ENGINE = {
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


def _hex(digit):
    return digit * 64


def request(variant='baseline'):
    """Return a fresh, fully valid v4 request for the baseline or the candidate arm."""
    baseline = variant == 'baseline'
    engine = copy.deepcopy(FAKE_ENGINE)
    return {
        'version': 4,
        'pins': {
            'experiment_id': 'view_experiment',
            'base_bundle_hash': _hex('c'),
            'candidate_bundle_hash': _hex('d'),
            'contract_hash': _hex('e'),
            'case_set_hash': _hex('f'),
            'engine_config_hash': IM._hash(engine),
            'grant_hash': _hex('0'),
            'scope_hash': _hex('1'),
            'policy_version': 0,
        },
        'case_set_id': 'view_cases',
        'case_id': 'case_tuning',
        'variant': variant,
        'repeat': 1,
        'engine_config': engine,
        'baseline_context_hash': _hex('2'),
        'target_generations': {'view_target': 1},
        'deadline_at': 2_000_000_000.0,
        'lineage': {
            'version': 1,
            'context_id': 'view_context',
            'definition_hash': _hex('3'),
            'comparison_id': 'view_comparison',
            'comparison_hash': _hex('4'),
            'matrix_hash': _hex('5'),
            'arm_ordinal': 1,
            'arm_hash': _hex('d'),
            'candidate_id': 'view_candidate',
            'pair_id': _hex('6'),
            'cell_position': 0 if baseline else 1,
        },
        'view': {
            'view_id': 'view_' + variant,
            'view_hash': _hex('7' if baseline else '8'),
            'binding_hash': _hex('9'),
        },
    }


def downgrade_to_v2(value):
    """Copy of `value` minus its view, labelled version 2."""
    trimmed = {key: part for key, part in value.items() if key != 'view'}
    return {**trimmed, 'version': 2}


def request_with(section, **changes):
    """A baseline request whose `section` dict (view or lineage) is updated with `changes`."""
    value = request()
    value[section].update(changes)
    return value


def request_missing(*path):
    """A baseline request with the key at `path` removed."""
    value = request()
    holder = value
    for key in path[:-1]:
        holder = holder[key]
    del holder[path[-1]]
    return value


class ViewTrialProtocolTests(unittest.TestCase):
    def setUp(self):
        found = importlib.util.find_spec('improvement_view_trial_protocol')
        self.assertIsNotNone(found, 'Explicit v4 trial protocol is absent')
        self.protocol = importlib.import_module('improvement_view_trial_protocol')

    def expect_rejected(self, value):
        self.assertRaises((ValueError, TypeError), self.protocol.validate_request_v4, value)

    def key_of(self, value):
        return self.protocol.logical_key_v4(value)

    def test_valid_requests_normalize_to_an_independent_equal_copy(self):
        for arm in ('baseline', 'candidate'):
            given = request(arm)
            snapshot = copy.deepcopy(given)
            result = self.protocol.validate_request_v4(given)
            self.assertEqual(result, snapshot)
            self.assertEqual(result['version'], 4)
            # Mutating the returned copy must leave the caller's request as it was.
            result['view']['view_hash'] = _hex('0')
            self.assertEqual(given, snapshot)

    def test_approval_or_readiness_flags_and_missing_view_parts_are_rejected(self):
        for flag in SELF_APPROVAL_FLAGS:
            self.expect_rejected({**request(), flag: True})
            self.expect_rejected(request_with('view', **{flag: True}))
        for part in VIEW_PARTS:
            self.expect_rejected(request_missing('view', part))
        self.expect_rejected(request_missing('view'))

    def test_view_id_and_hashes_must_be_exact_and_bounded(self):
        for bad_id in ('../view', '', None, True, 'v' * 129):
            self.expect_rejected(request_with('view', view_id=bad_id))
        bad_hashes = ('A' * 64, 'a' * 63, None, True)
        for part in VIEW_PARTS[1:]:
            for bad_hash in bad_hashes:
                self.expect_rejected(request_with('view', **{part: bad_hash}))

    def test_root_and_lineage_fields_keep_the_shared_strict_checks(self):
        root_overrides = (
            {'version': True},
            {'version': 2},
            {'version': 3},
            {'repeat': True},
            {'variant': 'live'},
            {'deadline_at': float('inf')},
            {'deadline_at': True},
        )
        for override in root_overrides:
            self.expect_rejected({**request(), **override})
        lineage_overrides = (
            {'cell_position': 4000},
            {'cell_position': True},
            {'arm_ordinal': 4},
            {'arm_hash': 'a' * 64},
        )
        for override in lineage_overrides:
            self.expect_rejected(request_with('lineage', **override))

    def test_logical_key_separates_v2_and_every_view_binding_change(self):
        base = request()
        base_key = self.key_of(base)
        self.assertNotEqual(base_key, logical_key_v2(downgrade_to_v2(base)))
        rebindings = (
            {'view_id': 'different_view'},
            {'view_hash': 'a' * 64},
            {'binding_hash': 'b' * 64},
        )
        for rebinding in rebindings:
            moved = copy.deepcopy(base)
            moved['view'].update(rebinding)
            self.assertNotEqual(base_key, self.key_of(moved))
        self.assertNotEqual(base_key, self.key_of(request('candidate')))
        # Pushing the deadline out alters the content hash, never the logical identity.
        later = {**base, 'deadline_at': base['deadline_at'] + 1}
        self.assertEqual(base_key, self.key_of(later))
        self.assertNotEqual(IM._hash(base), IM._hash(later))

    def test_qualification_id_is_only_shape_checked_and_v2_refuses_v4(self):
        qualified = {**request('candidate'), 'qualification_id': 'qualified_shape_only'}
        self.assertEqual(self.protocol.validate_request_v4(qualified), qualified)
        self.assertRaises(ValueError, validate_request_v2, qualified)
        as_v2 = downgrade_to_v2(qualified)
        self.assertEqual(validate_request_v2(as_v2), as_v2)
        self.expect_rejected({**qualified, 'qualification_id': True})


if __name__ == '__main__':
    unittest.main()
