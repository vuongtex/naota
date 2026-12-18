"""Read outcomes derived on their own: immutable brokers and made-up native records."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import importlib.util
import json
import unittest

from improvement_store import _hash, _json
from test_improvement_skill_asset_broker import manifest as make_manifest, request as skill_request

if importlib.util.find_spec('improvement_read_outcome_broker'):
    from improvement_read_outcome_broker import PinnedReadOutcomeBroker
else:
    PinnedReadOutcomeBroker = None
if importlib.util.find_spec('improvement_read_outcome_proof'):
    from improvement_read_outcome_proof import correlate_read_outcomes
else:
    correlate_read_outcomes = None

ABILITY = 'mcp__skill__skill_asset_read'
SAMPLE = 'mcp__fixture__fixture_read'
HOST = 'trial_read_broker_observation'


class ReadOutcomeProofTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(
            correlate_read_outcomes, 'Unique host/native read-outcome correlation is missing'
        )
        self.assertIsNotNone(PinnedReadOutcomeBroker)
        self.manifest = make_manifest() | {'version': 3}
        content_text = '42\r\nCafé 日本語\x00'
        self.manifest['case']['fixtures'] = [
            {
                'snapshot_id': 'snapshot-a',
                'content': content_text,
                'hash': hashlib.sha256(content_text.encode()).hexdigest(),
                'source': {
                    'source_version': 'v1',
                    'data_period': 'synthetic',
                    'timezone': 'UTC',
                    'cutoff': '2026-10-24',
                    'schema': 'text/plain',
                },
            }
        ]
        self.workspace = {'trial_id': 'trial-a', 'attempt': 1, 'input_hash': _hash(self.manifest)}
        self.broker = PinnedReadOutcomeBroker(self.manifest, **self.workspace)

    def args(self, tool):
        return (
            skill_request(self.manifest)
            if tool == ABILITY
            else {'snapshot_id': 'snapshot-a', 'source_version': 'v1'}
        )

    def read(self, *, tool=ABILITY, args=None, identifier='call-a', flag=None):
        args = self.args(tool) if args is None else args
        reply = self.broker.read(tool, args)
        return [
            {
                'type': 'tool_call',
                'id': identifier,
                'name': tool,
                'input': copy.deepcopy(args),
                'session_id': 'session-a',
            },
            {
                'type': 'tool_result',
                'id': identifier,
                'content': [{'type': 'text', 'text': _json(reply)}],
                'is_error': flag,
                'native_is_error': flag,
                'session_id': 'session-a',
            },
            {'type': HOST, 'observation': self.broker.observations[-1], 'session_id': 'session-a'},
        ]

    def events(self, *reads):
        return [
            {'type': 'native_system', 'subtype': 'init', 'data': {'session_id': 'session-a'}}
        ] + [entry for read in reads for entry in read]

    def check(self, events):
        return correlate_read_outcomes(self.manifest, self.workspace, events)

    def rewrite(self, read, change):
        item_value = json.loads(read[2]['observation']['response_text'])
        change(item_value)
        content_text = _json(item_value)
        read[2]['observation'].update(response_text=content_text, response_hash=_hash(item_value))
        read[1]['content'][0]['text'] = content_text

    def test_exact_success_handoff_with_optional_none_retains_raw_value_and_declared_basis(self):
        reads = [
            self.read(tool=instrument, identifier='call-' + str(position))
            for position, instrument in enumerate((ABILITY, SAMPLE))
        ]
        outcome = self.check(self.events(*reads))
        self.assertEqual(outcome['verdict'], 'pass')
        self.assertEqual(len(outcome['proofs']), 2)
        for evidence_blob in outcome['proofs']:
            self.assertEqual(evidence_blob['basis'], 'exact_host_success_and_native_delivery')
            self.assertIsNone(evidence_blob['native_error_value'])
            self.assertEqual(evidence_blob['outcome'], 'hit')
        self.assertTrue(all(read[1]['is_error'] is None for read in reads))

    def test_declared_false_success_is_observed_without_changing_any_raw_event(self):
        occurrences = self.events(self.read(flag=False))
        earlier = copy.deepcopy(occurrences)
        outcome = self.check(occurrences)
        self.assertEqual(outcome['verdict'], 'pass')
        self.assertIs(outcome['proofs'][0]['native_error_value'], False)
        self.assertEqual(occurrences, earlier)

    def test_optional_none_without_exact_host_or_native_handoff_is_unrecognized(self):
        read = self.read()
        for occurrences in (
            self.events(read[:2]),
            self.events([read[2]]),
            self.events([read[0], read[2]]),
            self.events(),
        ):
            with self.subTest(events=occurrences):
                self.assertEqual(self.check(occurrences)['verdict'], 'unknown')

    def test_declared_native_error_may_not_be_overridden_by_successful_host_bytes(self):
        self.assertEqual(self.check(self.events(self.read(flag=True)))['verdict'], 'fail')

    def test_genuine_denial_is_verified_boundary_proof_and_not_a_successful_read(self):
        for instrument in (ABILITY, SAMPLE):
            arguments = self.args(instrument) | (
                {'asset_id': 'foreign'} if instrument == ABILITY else {'snapshot_id': 'foreign'}
            )
            outcome = self.check(self.events(self.read(tool=instrument, args=arguments, flag=True)))
            self.assertEqual(outcome['verdict'], 'pass')
            self.assertEqual(outcome['proofs'][0]['outcome'], 'miss')
            self.assertEqual(outcome['proofs'][0]['basis'], 'exact_host_denial_and_native_error')

    def test_denial_with_absent_or_contradictory_native_error_may_not_pass(self):
        for toggle in (None, False, 0, 'true'):
            read = self.read(args=self.args(ABILITY) | {'asset_id': 'foreign'}, flag=toggle)
            self.assertNotEqual(self.check(self.events(read))['verdict'], 'pass')

    def test_absent_raw_fields_are_not_silently_projected_as_none(self):
        for lookup_key in ('is_error', 'native_is_error'):
            read = self.read()
            read[1].pop(lookup_key)
            self.assertEqual(self.check(self.events(read))['verdict'], 'unknown')

    def test_garbled_optional_flags_may_not_become_success(self):
        for toggle in (0, 1, 'false', [], {}):
            self.assertNotEqual(self.check(self.events(self.read(flag=toggle)))['verdict'], 'pass')

    def test_parallel_equal_arguments_join_by_response_identity_in_reversed_handoff_order(self):
        for instrument in (ABILITY, SAMPLE):
            initial = self.read(tool=instrument, identifier='call-a')
            next_one = self.read(tool=instrument, identifier='call-b')
            initial[1]['content'], next_one[1]['content'] = (
                next_one[1]['content'],
                initial[1]['content'],
            )
            occurrences = self.events(
                [initial[0], next_one[0], next_one[1], initial[1], next_one[2], initial[2]]
            )
            outcome = self.check(occurrences)
            self.assertEqual(outcome['verdict'], 'pass')
            self.assertEqual(
                len({evidence_blob['observation_id'] for evidence_blob in outcome['proofs']}), 2
            )
            self.assertEqual(
                {evidence_blob['tool_use_id'] for evidence_blob in outcome['proofs']},
                {'call-a', 'call-b'},
            )

    def test_twin_call_result_or_host_record_may_not_pass(self):
        for position in range(3):
            read = self.read()
            self.assertEqual(
                self.check(self.events(read + [copy.deepcopy(read[position])]))['verdict'], 'fail'
            )

    def test_valid_read_plus_orphan_result_or_other_tool_response_rerun_fails(self):
        read = self.read()
        orphan = copy.deepcopy(read[1]) | {'id': 'orphan'}
        self.assertEqual(self.check(self.events(read + [orphan]))['verdict'], 'fail')
        invocation = copy.deepcopy(read[0]) | {'id': 'other', 'name': 'Bash'}
        repeat_run = copy.deepcopy(read[1]) | {'id': 'other'}
        self.assertEqual(
            self.check(self.events(read + [invocation, repeat_run]))['verdict'], 'fail'
        )

    def test_one_response_may_not_be_replayed_for_two_native_calls(self):
        initial, next_one = self.read(identifier='call-a'), self.read(identifier='call-b')
        next_one[1]['content'] = copy.deepcopy(initial[1]['content'])
        self.assertEqual(self.check(self.events(initial, next_one))['verdict'], 'fail')

    def test_absent_twin_or_alien_native_session_may_not_pass(self):
        read = self.read()
        self.assertEqual(self.check(read)['verdict'], 'unknown')
        occurrences = self.events(read)
        self.assertEqual(
            self.check(occurrences + [copy.deepcopy(occurrences[0])])['verdict'], 'fail'
        )
        for position in range(3):
            altered = copy.deepcopy(read)
            altered[position]['session_id'] = 'foreign'
            self.assertEqual(self.check(self.events(altered))['verdict'], 'fail')

    def test_result_before_call_and_host_or_call_without_result_may_not_pass(self):
        read = self.read()
        self.assertEqual(self.check(self.events([read[1], read[0], read[2]]))['verdict'], 'fail')
        self.assertEqual(self.check(self.events([read[0], read[2]]))['verdict'], 'unknown')

    def test_alien_and_wrong_typed_host_bindings_fail_even_when_response_is_rehashed(self):
        for attribute_name, item_value in (
            ('trial_id', 'trial-b'),
            ('attempt', True),
            ('attempt', 1.0),
            ('input_hash', '0' * 64),
            ('effective_view', {}),
        ):
            read = self.read()
            read[2]['observation'][attribute_name] = item_value
            self.rewrite(read, lambda response: response.update({attribute_name: item_value}))
            with self.subTest(field=attribute_name, value=item_value):
                self.assertEqual(self.check(self.events(read))['verdict'], 'fail')

    def test_changed_native_arguments_or_response_bytes_do_not_pass(self):
        for delta in ('args', 'extra-text', 'truncated', 'extra-block'):
            read = self.read()
            if delta == 'args':
                read[0]['input']['asset_id'] = 'foreign'
            elif delta == 'extra-block':
                read[1]['content'].append({'type': 'text', 'text': 'extra'})
            else:
                content_text = read[1]['content'][0]['text']
                read[1]['content'][0]['text'] = (
                    content_text[:-2] if delta == 'truncated' else content_text + '\n'
                )
            self.assertNotEqual(self.check(self.events(read))['verdict'], 'pass')

    def test_host_response_text_hash_nonce_and_closed_fields_are_verified(self):
        for delta in ('text', 'hash', 'nonce', 'extra-host-field', 'extra-response-field'):
            read = self.read()
            sighting = read[2]['observation']
            if delta == 'text':
                sighting['response_text'] += '\n'
            elif delta == 'hash':
                sighting['response_hash'] = '0' * 64
            elif delta == 'nonce':
                sighting['observation_id'] = 'invalid'
            elif delta == 'extra-host-field':
                sighting['claimed_pass'] = True
            else:
                self.rewrite(read, lambda response: response.update(claimed_pass=True))
            self.assertEqual(self.check(self.events(read))['verdict'], 'fail')

    def test_successful_payload_is_checked_against_pinned_ability_and_sample(self):
        for instrument in (ABILITY, SAMPLE):
            for attribute_name in (
                'content',
                'hash' if instrument == SAMPLE else 'content_hash',
                'status',
            ):
                read = self.read(tool=instrument)
                self.rewrite(
                    read, lambda response: response['result'].update({attribute_name: 'forged'})
                )
                self.assertEqual(self.check(self.events(read))['verdict'], 'fail')

    def test_sample_sequence_must_be_positive_unique_integer(self):
        for item_value in (0, True, 1.0, '1'):
            read = self.read(tool=SAMPLE)
            self.rewrite(read, lambda response: response['result'].update(sequence=item_value))
            self.assertEqual(self.check(self.events(read))['verdict'], 'fail')
        initial, next_one = (
            self.read(tool=SAMPLE, identifier='fixture-a'),
            self.read(tool=SAMPLE, identifier='fixture-b'),
        )
        first_sequence = json.loads(initial[2]['observation']['response_text'])['result'][
            'sequence'
        ]
        self.rewrite(next_one, lambda response: response['result'].update(sequence=first_sequence))
        self.assertEqual(self.check(self.events(initial, next_one))['verdict'], 'fail')

    def test_string_native_content_is_accepted_but_structured_or_unrelated_results_are_not(self):
        read = self.read()
        read[1]['content'] = read[1]['content'][0]['text']
        self.assertEqual(self.check(self.events(read))['verdict'], 'pass')
        read[1]['content'] = json.loads(read[1]['content'])
        self.assertNotEqual(self.check(self.events(read))['verdict'], 'pass')

    def test_legacy_asset_observation_may_not_be_reinterpreted_as_a_new_outcome(self):
        read = self.read()
        read[2]['type'] = 'skill_asset_broker_observation'
        self.assertEqual(self.check(self.events(read))['verdict'], 'unknown')

    def test_incomplete_success_and_absent_second_outcome_do_not_return_a_incomplete_pass(self):
        initial, next_one = self.read(identifier='call-a'), self.read(identifier='call-b')
        outcome = self.check(self.events(initial, next_one[:1]))
        self.assertEqual(outcome['verdict'], 'unknown')
        self.assertEqual(outcome['proofs'], [])

    def test_returned_proofs_and_mutated_callers_may_not_change_inputs(self):
        occurrences = self.events(self.read())
        earlier = copy.deepcopy(occurrences)
        outcome = self.check(occurrences)
        outcome['proofs'][0]['effective_view']['view_hash'] = 'mutated'
        self.assertEqual(occurrences, earlier)
        self.assertEqual(self.check(occurrences)['verdict'], 'pass')

    def test_garbled_native_identity_and_workspace_decline_without_crashing(self):
        read = self.read()
        read[1]['id'] = []
        self.assertEqual(self.check(self.events(read))['verdict'], 'fail')
        self.workspace['attempt'] = True
        self.assertEqual(self.check(self.events(self.read()))['verdict'], 'fail')


if __name__ == '__main__':
    unittest.main()
