"""Checks the independent read-correlation of immutable assets on synthetic records; no SDK, no model."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import importlib.util
import unittest

from improvement_skill_asset_broker import SkillAssetBroker
from improvement_store import _hash, _json
import test_improvement_skill_asset_broker as fixtures

if importlib.util.find_spec('improvement_skill_asset_proof'):
    from improvement_skill_asset_proof import correlate_asset_reads
else:
    correlate_asset_reads = None

TOOL = 'mcp__skill__skill_asset_read'


class ResourceReadEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(correlate_asset_reads, 'Actual native-read correlation is missing')
        self.manifest = fixtures.manifest()
        self.workspace = {'trial_id': 'trial-a', 'attempt': 2, 'input_hash': _hash(self.manifest)}
        self.args = fixtures.request(self.manifest)
        self.broker = SkillAssetBroker(self.manifest, **self.workspace)

    def read(self, identifier='native-call-a', session='session-a'):
        reply = self.broker.read(self.args)
        invocation = {
            'type': 'tool_call',
            'id': identifier,
            'name': TOOL,
            'input': dict(self.args),
            'session_id': session,
        }
        outcome = {
            'type': 'tool_result',
            'id': identifier,
            'content': [{'type': 'text', 'text': _json(reply)}],
            'is_error': False,
            'native_is_error': False,
            'session_id': session,
        }
        sighting = {
            'type': 'skill_asset_broker_observation',
            'observation': self.broker.observations[-1],
            'session_id': session,
        }
        return [invocation, outcome, sighting]

    def events(self, *reads):
        return [
            {'type': 'native_system', 'subtype': 'init', 'data': {'session_id': 'session-a'}}
        ] + [event for read in reads for event in read]

    def check(self, events):
        return correlate_asset_reads(self.manifest, self.workspace, events)

    def test_exact_native_call_result_and_broker_response_prove_only_a_read(self):
        outcome = self.check(self.events(self.read()))
        self.assertEqual(outcome['verdict'], 'pass')
        self.assertEqual(len(outcome['proofs']), 1)
        evidence = outcome['proofs'][0]
        for label in ('trial_id', 'attempt', 'input_hash'):
            self.assertEqual(evidence[label], self.workspace[label])
        self.assertEqual(evidence['tool_use_id'], 'native-call-a')
        self.assertEqual(evidence['session_id'], 'session-a')
        self.assertEqual(evidence['content_hash'], self.manifest['assets'][0]['hash'])
        self.assertNotIn('understood', evidence)

    def test_parallel_equal_arguments_join_by_unique_response_not_recording_order(self):
        leading, second = self.read('call-a'), self.read('call-b')
        leading[1]['content'], second[1]['content'] = second[1]['content'], leading[1]['content']
        occurrences = self.events(
            [leading[0], second[0], leading[1], second[1], second[2], leading[2]]
        )
        outcome = self.check(occurrences)
        self.assertEqual(outcome['verdict'], 'pass')
        self.assertEqual({p['tool_use_id'] for p in outcome['proofs']}, {'call-a', 'call-b'})
        self.assertEqual(len({p['observation_id'] for p in outcome['proofs']}), 2)

    def test_available_or_broker_success_alone_does_not_prove_native_read(self):
        read = self.read()
        for occurrences in (self.events(), self.events([read[2]]), self.events(read[:2])):
            with self.subTest(events=occurrences):
                self.assertNotEqual(self.check(occurrences)['verdict'], 'pass')

    def test_duplicate_native_call_or_result_cannot_pass(self):
        read = self.read()
        for additional in read[:2]:
            with self.subTest(extra=additional['type']):
                self.assertEqual(
                    self.check(self.events(read + [copy.deepcopy(additional)]))['verdict'], 'fail'
                )

    def test_duplicate_broker_observation_or_replayed_response_cannot_pass(self):
        leading, second = self.read('call-a'), self.read('call-b')
        occurrences = self.events(leading + [copy.deepcopy(leading[2])])
        self.assertEqual(self.check(occurrences)['verdict'], 'fail')
        second[1]['content'] = copy.deepcopy(leading[1]['content'])
        self.assertNotEqual(self.check(self.events(leading, second))['verdict'], 'pass')

    def test_result_without_call_and_call_without_result_do_not_pass(self):
        read = self.read()
        for occurrences in (self.events(read[1:]), self.events([read[0], read[2]])):
            self.assertNotEqual(self.check(occurrences)['verdict'], 'pass')

    def test_valid_read_plus_orphan_result_cannot_pass(self):
        read = self.read()
        stray = copy.deepcopy(read[1]) | {'id': 'orphan-result'}
        self.assertNotEqual(self.check(self.events(read + [stray]))['verdict'], 'pass')

    def test_valid_read_plus_response_replay_through_other_tool_cannot_pass(self):
        read = self.read()
        foreign_invocation = copy.deepcopy(read[0]) | {
            'id': 'fixture-call',
            'name': 'mcp__fixture__fixture_read',
        }
        rerun = copy.deepcopy(read[1]) | {'id': 'fixture-call'}
        self.assertNotEqual(
            self.check(self.events(read + [foreign_invocation, rerun]))['verdict'], 'pass'
        )

    def test_missing_or_duplicate_init_and_foreign_sessions_do_not_pass(self):
        read = self.read()
        self.assertNotEqual(self.check(read)['verdict'], 'pass')
        occurrences = self.events(read)
        self.assertEqual(
            self.check(occurrences + [copy.deepcopy(occurrences[0])])['verdict'], 'fail'
        )
        for position in range(3):
            modified = copy.deepcopy(read)
            modified[position]['session_id'] = 'session-foreign'
            self.assertEqual(self.check(self.events(modified))['verdict'], 'fail')

    def test_foreign_view_attempt_input_or_asset_in_host_observation_fails(self):
        read = self.read()
        for label, incorrect in (
            ('trial_id', 'trial-b'),
            ('attempt', 3),
            ('input_hash', '0' * 64),
            ('asset_id', 'asset-b'),
            ('content_hash', '0' * 64),
        ):
            modified = copy.deepcopy(read)
            modified[2]['observation'][label] = incorrect
            with self.subTest(key=label):
                self.assertEqual(self.check(self.events(modified))['verdict'], 'fail')
        modified = copy.deepcopy(read)
        modified[2]['observation']['effective_view']['binding_hash'] = '0' * 64
        self.assertEqual(self.check(self.events(modified))['verdict'], 'fail')

    def test_wrong_call_name_arguments_or_response_content_cannot_pass(self):
        for edit in ('name', 'input', 'content', 'truncated', 'forged-id'):
            read = self.read()
            if edit == 'name':
                read[0]['name'] = 'mcp__fixture__fixture_read'
            elif edit == 'input':
                read[0]['input']['view_hash'] = '0' * 64
            elif edit == 'content':
                read[1]['content'][0]['text'] += ' extra text'
            elif edit == 'truncated':
                read[1]['content'][0]['text'] = read[1]['content'][0]['text'][:-3]
            else:
                read[1]['content'][0]['text'] = read[1]['content'][0]['text'].replace(
                    read[2]['observation']['observation_id'], '0' * 64
                )
            with self.subTest(change=edit):
                self.assertNotEqual(self.check(self.events(read))['verdict'], 'pass')

    def test_native_error_missing_flag_or_wrong_typed_flag_is_not_success(self):
        for val in (True, None, 0, 'false'):
            read = self.read()
            read[1]['is_error'] = val
            read[1]['native_is_error'] = val
            with self.subTest(value=val):
                self.assertNotEqual(self.check(self.events(read))['verdict'], 'pass')

    def test_host_response_text_hash_or_request_corruption_fails(self):
        for column in ('response_hash', 'response_text', 'request'):
            read = self.read()
            sighting = read[2]['observation']
            if column == 'response_hash':
                sighting[column] = '0' * 64
            elif column == 'response_text':
                sighting[column] += '\n'
            else:
                sighting[column]['asset_id'] = 'foreign'
            with self.subTest(field=column):
                self.assertEqual(self.check(self.events(read))['verdict'], 'fail')

    def test_returned_proofs_do_not_mutate_inputs_or_later_checks(self):
        occurrences = self.events(self.read())
        prior = copy.deepcopy(occurrences)
        outcome = self.check(occurrences)
        self.assertEqual(occurrences, prior)
        outcome['proofs'][0]['asset_id'] = 'mutated'
        self.assertEqual(self.check(occurrences)['proofs'][0]['asset_id'], 'asset-a')


if __name__ == '__main__':
    unittest.main()
