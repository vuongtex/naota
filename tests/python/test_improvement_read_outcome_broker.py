"""Read envelopes built by the host broker alone.

Nothing is delivered to a native engine and no error flag is guessed at. Several suites import
helpers from this file: the builders ``manifest``, ``skill_args``, ``fixture_args`` and ``sha``,
and the constants ``SKILL``, ``FIXTURE``, ``SKILL_CONTENT``, ``FIXTURE_CONTENT``,
``ENVELOPE_FIELDS`` and ``MISS``. Keep those names and their values exactly as they are.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import importlib.util
import json
import math
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from unittest.mock import patch

import improvement_sandbox as sandbox
import mcp_client  # noqa: F401  (must be importable so its attributes can be patched)

PinnedReadOutcomeBroker = None
if importlib.util.find_spec('improvement_read_outcome_broker'):
    from improvement_read_outcome_broker import PinnedReadOutcomeBroker


SKILL = 'mcp__skill__skill_asset_read'
FIXTURE = 'mcp__fixture__fixture_read'
SKILL_CONTENT = '# Instructions\r\nKeep café 日本語\x00 unchanged.\n'
FIXTURE_CONTENT = 'Pinned fixture\r\nTiếng Việt 日本語\x00\n'
# Present on every envelope and repeated on the observation the broker keeps for it.
_COMMON_FIELDS = {
    'version',
    'observation_id',
    'trial_id',
    'attempt',
    'input_hash',
    'effective_view',
    'tool_name',
}
ENVELOPE_FIELDS = _COMMON_FIELDS | {'request_hash', 'outcome', 'result'}
OBSERVATION_FIELDS = _COMMON_FIELDS | {'request', 'response_text', 'response_hash'}
BOUND_FIELDS = ('trial_id', 'attempt', 'input_hash', 'effective_view')
# A skill hit repeats the bound fields and adds its own id plus the asset it returned.
SKILL_HIT_FIELDS = set(BOUND_FIELDS) | {
    'status',
    'observation_id',
    'asset_id',
    'content_hash',
    'content',
}
MISS = {'status': 'read_miss', 'reason': 'read_miss'}
HEX64 = r'^[0-9a-f]{64}$'
DEFAULT_BINDING = {'trial_id': 'trial-a', 'attempt': 2}


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False
    )


def _public_contract():
    must_have_value = {
        'id': 'shape',
        'category': 'mandatory',
        'critical': True,
        'description': 'Return the value field.',
        'kind': 'json_keys',
        'config': {'path': 'answer.json', 'keys': ['value']},
    }
    must_be_accurate = {
        'id': 'accuracy',
        'category': 'business',
        'critical': True,
        'description': 'Reflect the authorized input.',
        'kind': 'independent_check',
    }
    return {
        'version': 1,
        'objective': 'Report the authorized input accurately.',
        'output': {'kind': 'text', 'path': 'answer.json', 'media_type': 'application/json'},
        'criteria': [must_have_value, must_be_accurate],
    }


def _pinned_fixture():
    return {
        'snapshot_id': 'fixture-a',
        'hash': sha(FIXTURE_CONTENT),
        'content': FIXTURE_CONTENT,
        'source': {
            'source_version': 'source-v1',
            'data_period': '2026-10',
            'timezone': 'Asia/Ho_Chi_Minh',
            'cutoff': '2026-10-24T00:00:00+07:00',
            'schema': 'text/plain',
        },
    }


def _hashed(content):
    return {'content': content, 'hash': sha(content)}


def manifest(version=3):
    """A complete pinned trial manifest with one skill asset and one fixture."""
    contract = _public_contract()
    return {
        'version': version,
        'brain_id': 'brain-a',
        'bundle_hash': sha('bundle'),
        'engine_config_hash': sha('engine'),
        'contract_hash': sha('contract'),
        'grant_hash': sha('grant'),
        'baseline_context': {**_hashed('Owner rule'), 'coverage': 'complete'},
        'public_contract': {'content': contract, 'hash': sha(canonical(contract))},
        'effective_view': {
            'view_id': 'view-a',
            'view_hash': sha('view'),
            'binding_hash': sha('binding'),
        },
        'assets': [
            {
                'id': 'asset-a',
                'path': 'skills/report/SKILL.md',
                'hash': sha(SKILL_CONTENT),
                'content': SKILL_CONTENT,
            }
        ],
        'case': {
            'id': 'case-a',
            'task': 'Report the authorized input',
            'fixtures': [_pinned_fixture()],
        },
        'learning_origin': 'trial',
    }


def skill_args(value):
    """The one request that reads the manifest's first asset."""
    view = value['effective_view']
    asset = value['assets'][0]
    return {
        'view_id': view['view_id'],
        'view_hash': view['view_hash'],
        'asset_id': asset['id'],
        'content_hash': asset['hash'],
    }


def fixture_args():
    return {'snapshot_id': 'fixture-a', 'source_version': 'source-v1'}


def _bound(value, **overrides):
    """A broker over ``value``, bound to trial-a attempt 2 unless overridden."""
    binding = {**DEFAULT_BINDING, 'input_hash': sha(canonical(value)), **overrides}
    return PinnedReadOutcomeBroker(value, **binding)


def _skill_denials(valid):
    """Bad skill requests: non-dict values, extra fields, and every key broken four ways."""
    denials = [None, [], 'skills/report/SKILL.md', True, 1, {}]
    denials.append({**valid, 'path': 'skills/report/SKILL.md'})
    denials.append({**valid, 'url': 'https://live.invalid'})
    for field in valid:
        without_field = {name: item for name, item in valid.items() if name != field}
        denials.extend(
            [
                {**valid, field: 'foreign'},
                {**valid, field: None},
                {**valid, field: []},
                without_field,
            ]
        )
    return denials


def _drifted(value, location):
    """Copy of ``value`` with one pinned part changed (or the asset moved to another role)."""
    changed = copy.deepcopy(value)
    edits = {
        'context': (changed['baseline_context'], 'content', 'Unpinned context'),
        'asset': (changed['assets'][0], 'content', 'Unpinned instructions'),
        'contract': (changed['public_contract']['content'], 'objective', 'Changed acceptance'),
        'fixture': (changed['case']['fixtures'][0], 'content', 'Live replacement'),
        'role': (changed['assets'][0], 'path', 'agents/report.md'),
    }
    container, key, new_value = edits[location]
    container[key] = new_value
    return changed


class PinnedReadOutcomeBrokerTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(PinnedReadOutcomeBroker, 'Pinned read outcomes are not implemented')
        self.value = manifest()
        self.input_hash = sha(canonical(self.value))

    def make_broker(self, **bindings):
        binding = {**DEFAULT_BINDING, 'input_hash': self.input_hash, **bindings}
        return PinnedReadOutcomeBroker(self.value, **binding)

    def assert_envelope(self, envelope, tool_name, args, outcome):
        self.assertEqual(set(envelope), ENVELOPE_FIELDS)
        self.assertEqual(envelope['version'], 1)
        self.assertRegex(envelope['observation_id'], HEX64)
        bound_to = {key: envelope[key] for key in BOUND_FIELDS}
        self.assertEqual(
            bound_to,
            {
                **DEFAULT_BINDING,
                'input_hash': self.input_hash,
                'effective_view': self.value['effective_view'],
            },
        )
        self.assertEqual(envelope['tool_name'], tool_name)
        self.assertEqual(envelope['request_hash'], sha(canonical(args)))
        self.assertEqual(envelope['outcome'], outcome)

    def assert_nothing_recorded(self, reader):
        self.assertEqual(reader.observations, ())
        self.assertEqual(reader.fixture_events, ())

    def test_skill_hit_keeps_exact_payload_bytes_and_inner_identity(self):
        reader = self.make_broker()
        request = skill_args(self.value)
        envelope = reader.read(SKILL, request)
        self.assert_envelope(envelope, SKILL, request, 'hit')
        payload = envelope['result']
        self.assertEqual(set(payload), SKILL_HIT_FIELDS)
        self.assertEqual(payload['status'], 'skill_asset_hit')
        self.assertEqual(payload['content'].encode('utf-8'), SKILL_CONTENT.encode('utf-8'))
        self.assertEqual(payload['content_hash'], sha(SKILL_CONTENT))
        self.assertEqual(payload['asset_id'], 'asset-a')
        for key in BOUND_FIELDS:
            self.assertEqual(payload[key], envelope[key])
        # The inner payload has an observation id of its own, not the envelope's.
        self.assertRegex(payload['observation_id'], HEX64)
        self.assertNotEqual(payload['observation_id'], envelope['observation_id'])
        self.assertEqual(reader.fixture_events, ())

    def test_fixture_hit_keeps_exact_actual_fixture_payload_and_event(self):
        reader = self.make_broker()
        envelope = reader.read(FIXTURE, fixture_args())
        self.assert_envelope(envelope, FIXTURE, fixture_args(), 'hit')
        hit_event = {
            'sequence': 1,
            'status': 'fixture_hit',
            'snapshot_id': 'fixture-a',
            'capability_id': 'fixture.read',
        }
        payload = envelope['result']
        self.assertEqual(payload, {**hit_event, **self.value['case']['fixtures'][0]})
        self.assertEqual(payload['content'].encode('utf-8'), FIXTURE_CONTENT.encode('utf-8'))
        self.assertEqual(reader.fixture_events, (hit_event,))

    def test_every_response_has_exact_canonical_observation_and_response_hash(self):
        reader = self.make_broker()
        skill_request, fixture_request = skill_args(self.value), fixture_args()
        requests = [
            (SKILL, skill_request),
            (FIXTURE, fixture_request),
            (SKILL, {**skill_request, 'asset_id': 'foreign'}),
            (FIXTURE, {**fixture_request, 'source_version': 'foreign'}),
        ]
        for tool_name, request in requests:
            envelope = reader.read(tool_name, request)
            kept = reader.observations[-1]
            self.assertEqual(set(kept), OBSERVATION_FIELDS)
            for field in sorted(_COMMON_FIELDS):
                self.assertEqual(kept[field], envelope[field])
            self.assertEqual(kept['request'], request)
            serialized = canonical(envelope)
            self.assertEqual(kept['response_text'], serialized)
            self.assertEqual(kept['response_hash'], sha(serialized))
        self.assertEqual(len(reader.observations), len(requests))

    def test_skill_foreign_missing_extra_path_and_valid_json_type_denials_are_generic(self):
        reader = self.make_broker()
        bad_requests = _skill_denials(skill_args(self.value))
        for request in bad_requests:
            with self.subTest(args=request):
                envelope = reader.read(SKILL, request)
                self.assert_envelope(envelope, SKILL, request, 'miss')
                self.assertEqual(envelope['result'], MISS)
        self.assertEqual(len(reader.observations), len(bad_requests))
        self.assertEqual(reader.fixture_events, ())

    def test_fixture_denials_record_actual_underlying_misses_without_payload(self):
        reader = self.make_broker()
        valid = fixture_args()
        bad_requests = [
            None,
            [],
            'fixture-a',
            {},
            {'snapshot_id': 'fixture-a'},
            {'source_version': 'source-v1'},
            {**valid, 'path': 'private.txt'},
            {**valid, 'snapshot_id': 'foreign'},
            {**valid, 'source_version': 'foreign'},
            {**valid, 'snapshot_id': ['fixture-a']},
            {**valid, 'source_version': True},
        ]
        for request in bad_requests:
            with self.subTest(args=request):
                envelope = reader.read(FIXTURE, request)
                self.assert_envelope(envelope, FIXTURE, request, 'miss')
                self.assertEqual(envelope['result'], MISS)
                self.assertEqual(reader.fixture_events[-1]['status'], 'fixture_miss')
        # Each miss is a real fixture event, numbered from 1 without gaps.
        numbered = [event['sequence'] for event in reader.fixture_events]
        self.assertEqual(numbered, list(range(1, len(bad_requests) + 1)))
        self.assertEqual(len(reader.observations), len(bad_requests))

    def test_non_json_requests_fail_closed_without_events_or_observations(self):
        reader = self.make_broker()
        self_containing = []
        self_containing.append(self_containing)
        unserializable = (
            b'bytes',
            {'source_version': object()},
            {1: 'not a JSON key'},
            {'a': {1, 2}},
            {'a': (1, 2)},
            math.nan,
            math.inf,
            self_containing,
        )
        for request in unserializable:
            for tool in (SKILL, FIXTURE):
                with self.subTest(tool_name=tool, args=repr(request)):
                    with self.assertRaises(ValueError):
                        reader.read(tool, request)
        self.assert_nothing_recorded(reader)

    def test_unknown_tools_raise_before_any_read(self):
        reader = self.make_broker()
        unknown = (None, '', 'fixture.read', 'skill_asset_read', 'mcp__skill__other', [], True)
        for tool in unknown:
            with self.subTest(name=tool):
                with self.assertRaises(ValueError):
                    reader.read(tool, fixture_args())
        self.assert_nothing_recorded(reader)

    def test_v2_v3_v4_accept_only_full_pinned_manifest_with_strict_bindings(self):
        for supported in (2, 3, 4):
            pinned = manifest(supported)
            outcome = _bound(pinned).read(SKILL, skill_args(pinned))['outcome']
            self.assertEqual(outcome, 'hit')
        invalid_bindings = {
            'trial_id': (None, '', '../trial', 'trial/a', 'a' * 129, 1, True),
            'attempt': (None, 0, -1, True, '2', 2.0, 1_000_001),
            'input_hash': (None, '', '0' * 64, self.input_hash.upper(), True),
        }
        for field, candidates in invalid_bindings.items():
            for candidate in candidates:
                with self.subTest(field=field, replacement=candidate):
                    with self.assertRaises(ValueError):
                        self.make_broker(**{field: candidate})
        invalid_manifests = (
            None,
            [],
            {**self.value, 'extra': 'field'},
            {**self.value, 'version': 5},
        )
        for broken in invalid_manifests:
            with self.subTest(invalid=broken):
                with self.assertRaises(ValueError):
                    _bound(broken)
        # Version 1 had no effective view at all; it is not accepted any more.
        version_one = manifest(1)
        del version_one['effective_view']
        with self.assertRaises(ValueError):
            _bound(version_one)

    def test_manifest_drift_and_unbound_roles_are_rejected_even_with_recomputed_input_hash(self):
        locations = ('context', 'asset', 'contract', 'fixture', 'role')
        for changed in [_drifted(self.value, where) for where in locations]:
            # _bound recomputes the input hash, so only the internal pins can notice.
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    _bound(changed)
        new_task = copy.deepcopy(self.value)
        new_task['case']['task'] = 'A different authorized task'
        with self.assertRaises(ValueError):
            _bound(new_task, input_hash=self.input_hash)

    def test_provided_fixture_broker_is_the_actual_decision_and_event_source(self):
        grant = self.value['grant_hash']
        shared = sandbox.FixtureBroker(self.value['case']['fixtures'], grant)
        shared.read('fixture.read', {'snapshot_id': 'fixture-a'}, 'source-v1', grant)
        reader = self.make_broker(fixture_broker=shared)
        envelope = reader.read(FIXTURE, fixture_args())
        # A read already happened on the shared broker, so this one is event number two.
        self.assertEqual(envelope['result']['sequence'], 2)
        self.assertEqual(tuple(shared.events), reader.fixture_events)
        self.assertEqual(len(shared.events), 2)

    def test_foreign_grant_fixtures_and_non_concrete_fixture_brokers_are_refused(self):
        class SubclassedBroker(sandbox.FixtureBroker):
            pass

        fixtures = self.value['case']['fixtures']
        grant = self.value['grant_hash']
        different_bytes = copy.deepcopy(fixtures)
        different_bytes[0].update(content='Other bytes', hash=sha('Other bytes'))
        not_acceptable = (
            object(),
            SubclassedBroker(fixtures, grant),
            sandbox.FixtureBroker(fixtures, sha('foreign grant')),
            sandbox.FixtureBroker([], grant),
            sandbox.FixtureBroker(different_bytes, grant),
        )
        for candidate in not_acceptable:
            with self.subTest(supplied=candidate):
                with self.assertRaises(ValueError):
                    self.make_broker(fixture_broker=candidate)

    def test_provided_fixture_authority_drift_fails_closed_before_recording_a_read(self):
        shared = sandbox.FixtureBroker(self.value['case']['fixtures'], self.value['grant_hash'])
        reader = self.make_broker(fixture_broker=shared)
        shared._fixtures['fixture-a']['content'] = 'Changed after binding'
        with self.assertRaises(ValueError):
            reader.read(FIXTURE, fixture_args())
        self.assertEqual(reader.fixture_events, ())
        self.assertEqual(reader.observations, ())

    def test_caller_mutation_cannot_change_pinned_payloads_requests_or_prior_history(self):
        reader = self.make_broker()
        fixture_request = fixture_args()
        skill_request = skill_args(self.value)
        fixture_hit = reader.read(FIXTURE, fixture_request)
        skill_hit = reader.read(SKILL, skill_request)
        odd_request = {'nested': ['foreign', {'path': 'private.txt'}]}
        miss = reader.read(FIXTURE, odd_request)
        history_before = copy.deepcopy(reader.observations)

        # Vandalise everything the caller holds: manifest, requests, responses, history.
        self.value['assets'][0]['content'] = 'Changed instructions'
        self.value['case']['fixtures'][0]['content'] = 'Changed fixture'
        self.value['effective_view']['view_id'] = 'Changed view'
        fixture_request.clear()
        odd_request['nested'][1]['path'] = 'changed'
        fixture_hit['result']['source']['source_version'] = 'changed'
        fixture_hit['result']['content'] = 'changed'
        skill_hit['result']['content'] = 'changed'
        skill_hit['effective_view'].clear()
        miss['result']['content'] = 'injected'
        history = reader.observations
        history[0]['effective_view'].clear()
        history[0]['request'].clear()
        history[0]['response_text'] = 'changed'
        reader.fixture_events[0]['status'] = 'changed'

        self.assertEqual(reader.observations, history_before)
        self.assertEqual(reader.fixture_events[0]['status'], 'fixture_hit')
        self.assertEqual(reader.read(FIXTURE, fixture_args())['result']['content'], FIXTURE_CONTENT)
        self.assertEqual(reader.read(SKILL, skill_request)['result']['content'], SKILL_CONTENT)

    def test_parallel_equal_and_mixed_reads_keep_unique_ids_actual_sequences_and_reverse_order_bytes(
        self,
    ):
        reader = self.make_broker()
        missing_snapshot = {**fixture_args(), 'snapshot_id': 'foreign'}
        workload = (
            [(FIXTURE, fixture_args())] * 24
            + [(FIXTURE, missing_snapshot)] * 8
            + [(SKILL, skill_args(self.value))] * 8
        )
        with ThreadPoolExecutor(max_workers=8) as workers:
            envelopes = list(workers.map(lambda job: reader.read(*job), workload))
        fixture_events = reader.fixture_events
        self.assertEqual(len({env['observation_id'] for env in envelopes}), 40)
        self.assertEqual([ev['sequence'] for ev in fixture_events], list(range(1, 33)))
        self.assertEqual(sum(ev['status'] == 'fixture_hit' for ev in fixture_events), 24)
        self.assertEqual(sum(env['outcome'] == 'miss' for env in envelopes), 8)
        kept_by_id = {kept['observation_id']: kept for kept in reader.observations}
        self.assertEqual(len(kept_by_id), 40)
        # Walk backwards so a broker that only got the latest bytes right would be caught.
        for envelope in reversed(envelopes):
            kept = kept_by_id[envelope['observation_id']]
            serialized = canonical(envelope)
            self.assertEqual(kept['response_text'], serialized)
            self.assertEqual(kept['response_hash'], sha(serialized))
            if envelope['tool_name'] == FIXTURE and envelope['outcome'] == 'hit':
                payload = envelope['result']
                logged = fixture_events[payload['sequence'] - 1]
                self.assertEqual(logged['status'], payload['status'])

    def test_constructor_reads_and_denials_perform_no_filesystem_or_connector_access(self):
        blocked = (
            'builtins.open',
            'pathlib.Path.open',
            'pathlib.Path.read_bytes',
            'pathlib.Path.read_text',
            'pathlib.Path.resolve',
            'socket.create_connection',
            'mcp_client.call_route',
            'mcp_client.SessionPool.call_tool',
        )
        with ExitStack() as patches:
            for target in blocked:
                refuse = AssertionError('External access forbidden')
                patches.enter_context(patch(target, side_effect=refuse))
            reader = self.make_broker()
            skill_request, fixture_request = skill_args(self.value), fixture_args()
            skill_read = reader.read(SKILL, skill_request)
            self.assertEqual(skill_read['result']['content'], SKILL_CONTENT)
            fixture_read = reader.read(FIXTURE, fixture_request)
            self.assertEqual(fixture_read['result']['content'], FIXTURE_CONTENT)
            path_probe = reader.read(FIXTURE, {**fixture_request, 'path': 'private.txt'})
            self.assertEqual(path_probe['result'], MISS)
            foreign_asset = reader.read(SKILL, {**skill_request, 'asset_id': 'foreign'})
            self.assertEqual(foreign_asset['result'], MISS)


if __name__ == '__main__':
    unittest.main()
