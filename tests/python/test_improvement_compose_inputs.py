"""Host composition inputs over real SQL/Fernet and labelled storage controls.

The existing selection fixture supplies synthetic availability during
upstream historical admission and synthetic_storage_fixture completed result
cells. These are explicit storage/lineage controls, never real
native/account/business proof. Both A patches are actually staged;
domain_process is set before arm2 staging. No fabricated compose operation,
third candidate or inherited pass is supplied.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import importlib
import importlib.util
import json
import unittest
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

import improvement_cases as IC
import improvement_comparison_results as C
import improvement_experiment_protocol as P
import improvement_store as IM
from improvement_blobs import AssetUnavailable
from improvement_compose_protocol import render_compose_input
import test_improvement_experiment_selection as scaffolds


DENIED = (PermissionError, IM.ConflictError, AssetUnavailable, ValueError)


class ComposeInputTests(unittest.TestCase):
    def setUp(self):
        # Missing implementation must fail before expensive/private fixture
        # work.
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_compose_inputs'),
            'Actual authenticated ComposeInputs host consumer is absent',
        )
        self.inputs_module = importlib.import_module('improvement_compose_inputs')
        self.fixture = scaffolds.ExperimentSelectionTests()
        self.fixture.setUp()
        self.addCleanup(
            lambda: self.assertTrue(self.fixture.doCleanups(), 'Actual fixture cleanup failed')
        )
        self.lineage, self.owner = self.fixture.h, self.fixture.owner
        self.assets, self.store = self.fixture.assets, self.fixture.store
        self.plan_fixture = self.lineage.h
        self.plans = self.plan_fixture.plans()
        self.host_files = self.plan_fixture.f
        self.initial = self.plan_fixture.h.candidate
        self.untouched_patches = [
            json.loads(self.assets.blobs.read(self.owner.brain_id, self.initial['patch_hash']))
        ]
        second_patch = copy.deepcopy(self.untouched_patches[0])
        second_patch.update(
            replacement='Retain owner rules.\nCheck the controlling source total twice.\n',
            angle='domain_process',
        )
        self.second = self.plan_fixture.authoring.stage(
            self.owner,
            'association-experiment',
            second_patch,
            event_key='compose-input-domain-candidate',
        )
        self.untouched_patches.append(second_patch)
        bound = self.plans.bind_arm(
            self.owner,
            'association-experiment',
            self.second['candidate_id'],
            self.second['edit_authority']['authority_id'],
            expected_generation=self.fixture.saved['generation'],
            event_key='compose-input-domain-arm',
        )
        frozen = self.plans.freeze(
            self.owner,
            'association-experiment',
            2,
            'tuning',
            expected_generation=bound['generation'],
            event_key='compose-input-domain-tuning',
        )
        with closing(self.store._conn()) as connection:
            self.other_comparison = dict(
                connection.execute(
                    'SELECT * FROM improvement_comparisons WHERE id=?', (frozen['comparison_id'],)
                ).fetchone()
            )
        matrix = json.loads(
            self.assets.blobs.read(self.owner.brain_id, self.other_comparison['matrix_blob_hash'])
        )
        request = copy.deepcopy(self.lineage.request)
        request['pins']['candidate_bundle_hash'] = bound['envelope_hash']
        request['lineage'].update(
            comparison_id=self.other_comparison['id'],
            comparison_hash=P.comparison_hash(self.other_comparison),
            matrix_hash=self.other_comparison['matrix_hash'],
            arm_ordinal=2,
            arm_hash=bound['envelope_hash'],
            candidate_id=bound['candidate_id'],
        )
        with (
            patch.object(self.lineage, 'comparison', self.other_comparison),
            patch.object(self.lineage, 'matrix', matrix),
            patch.object(self.lineage, 'request', request),
            patch.object(self.lineage, 'frozen', frozen),
        ):
            self.fixture.seed_technical_complete_cells(wins=True)
        self.other_stored = self.fixture.reports.create(
            self.owner,
            self.other_comparison['id'],
            expected_generation=frozen['generation'],
            event_key='compose-input-complete-domain-report',
        )
        for stored in (self.fixture.saved, self.other_stored):
            report = self.fixture.reports.read(self.owner, stored['report_id'])
            self.assertTrue(report['summary']['selection_supported'])
            self.assertEqual(report['summary']['business_eligibility'], 'unverified')
        self.service = self.inputs_module.ComposeInputs(self.plans)
        self.generation = self.other_stored['generation']
        self.before = self.counts()

    def counts(self):
        with closing(self.store._conn()) as connection:
            return {
                table: connection.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                for table in (
                    'improvement_trials',
                    'agent_calls',
                    'improvement_skill_candidates',
                    'improvement_comparisons',
                    'improvement_comparison_reports',
                    'improvement_qualification_claims',
                    'improvement_case_exposures',
                )
            }

    def build(self, owner=None, generation=None):
        return self.service.build(
            self.owner if owner is None else owner,
            'association-experiment',
            expected_generation=self.generation if generation is None else generation,
        )

    def input_events(self):
        with closing(self.store._conn()) as connection:
            return [
                dict(record)
                for record in connection.execute(
                    "SELECT * FROM improvement_events WHERE operation='compose_input'"
                )
            ]

    def exposure_records(self):
        with closing(self.store._conn()) as connection:
            return [
                dict(record)
                for record in connection.execute(
                    'SELECT * FROM improvement_case_exposures WHERE brain_id=? '
                    'ORDER BY fingerprint,case_set_id',
                    (self.owner.brain_id,),
                )
            ]

    def assert_no_publication(self):
        self.assertEqual(self.input_events(), [])
        self.assertEqual(self.counts(), self.before)
        self.assertEqual(
            self.plans.records.get(self.owner, 'association-experiment')['generation'],
            self.generation,
        )

    def test_exact_current_projection_encrypted_basis_idempotence_and_actual_upstream_consumer(
        self,
    ):
        # The historical A patch refs are empty; do not rewrite those
        # immutable manifests to pretend they cited trials which happened
        # after authoring.
        self.assertEqual([item['evidence_refs'] for item in self.untouched_patches], [[], []])
        replies = {IM._hash(case['answer']) for case in self.plan_fixture.h.h.f.cases}
        untouched_read = self.assets.blobs.read
        prior_exposures = self.exposure_records()
        with closing(self.store._conn()) as connection:
            tuning_keys = {
                (record[0], record[1], record[2])
                for record in connection.execute(
                    'SELECT DISTINCT brain_id,fingerprint,case_set_id '
                    "FROM improvement_case_families WHERE brain_id=? AND case_set_id=? AND split='tuning'",
                    (self.owner.brain_id, self.lineage.value['case_set_id']),
                )
            }
        with (
            patch.object(self.assets.blobs, 'read', wraps=untouched_read) as reads,
            patch.object(
                IC.CaseStore,
                'evaluator_case',
                side_effect=AssertionError('No private evaluator read'),
            ),
        ):
            stored = self.build()
        self.assertEqual(
            set(stored), {'data', 'input_hash', 'input_blob_hash', 'basis_hash', 'basis_blob_hash'}
        )
        data = stored['data']
        self.assertEqual(data['kind'], 'body_compose_projection')
        self.assertEqual(data['experiment_id'], 'association-experiment')
        self.assertEqual(data['context_id'], self.lineage.value['context_id'])
        self.assertEqual(data['definition_hash'], IM._hash(self.lineage.value))
        self.assertEqual(data['baseline']['content'].encode(), self.host_files.skill.read_bytes())
        self.assertEqual(
            data['public_contract'], IC.public_contract(self.plan_fixture.h.h.f.contract)
        )
        self.assertEqual(
            [candidate['patch'] for candidate in data['candidates']], self.untouched_patches
        )
        self.assertEqual(
            [candidate['candidate_id'] for candidate in data['candidates']],
            [self.initial['candidate_id'], self.second['candidate_id']],
        )
        with closing(self.store._conn()) as connection:
            linked = {
                record[0]
                for record in connection.execute(
                    'SELECT trial_id FROM improvement_experiment_trial_links'
                )
            }
        observations = [item for group in data['tuning'] for item in group['observations']]
        self.assertEqual({item['ref']['id'] for item in observations}, linked)
        self.assertEqual({item['ref']['kind'] for item in observations}, {'tuning_trial'})
        self.assertEqual(
            {group['variant'] for group in data['tuning']},
            {'base', self.initial['candidate_id'], self.second['candidate_id']},
        )
        rendered = json.loads(render_compose_input(data))
        self.assertEqual(rendered['evidence_projection'], data)
        self.assertIn('checkpoint 1 of 1', rendered['upstream_method'])
        self.assertEqual(stored['input_hash'], IM._hash(data))
        self.assertEqual(stored['input_blob_hash'], stored['input_hash'])
        self.assertEqual(
            json.loads(untouched_read(self.owner.brain_id, stored['input_blob_hash'])), data
        )
        basis = json.loads(untouched_read(self.owner.brain_id, stored['basis_blob_hash']))
        self.assertEqual(IM._hash(basis), stored['basis_hash'])
        self.assertEqual(stored['basis_blob_hash'], stored['basis_hash'])
        self.assertFalse(replies & {call.args[1] for call in reads.call_args_list})
        for raw in (json.dumps(data), json.dumps(basis), json.dumps(self.input_events())):
            self.assertNotIn('private-owner-answer-', raw)
        self.assertIn('technical-baseline', json.dumps(data))
        self.assertIn('technical-candidate', json.dumps(data))
        self.assertEqual(len(self.input_events()), 1)
        metadata = json.loads(self.input_events()[0]['result_json'])
        self.assertEqual(
            metadata,
            {
                key: stored[key]
                for key in ('input_hash', 'input_blob_hash', 'basis_hash', 'basis_blob_hash')
            },
        )
        for key in ('input_blob_hash', 'basis_blob_hash'):
            self.assertTrue(
                self.assets.blobs._path(self.owner.brain_id, stored[key])
                .read_bytes()
                .startswith(b'enc:')
            )
        exposures = self.exposure_records()

        def keyed(rows):
            return {
                (record['brain_id'], record['fingerprint'], record['case_set_id']): record
                for record in rows
            }

        prior_by_key, actual_by_key = keyed(prior_exposures), keyed(exposures)
        self.assertEqual(
            set(actual_by_key),
            set(prior_by_key) | tuning_keys,
            'exact tuning exposures, no extra holdout families',
        )
        self.assertEqual(
            {key: actual_by_key[key] for key in prior_by_key},
            prior_by_key,
            'preserve old exposure timestamps/history',
        )
        self.assertEqual(self.build(), stored)
        self.assertEqual(
            self.exposure_records(), exposures, 'replay cannot duplicate or refresh exposure'
        )
        self.assertEqual(len(self.input_events()), 1)
        self.assertEqual(
            self.counts(), {**self.before, 'improvement_case_exposures': len(exposures)}
        )
        self.assertEqual(
            self.plans.records.get(self.owner, 'association-experiment')['generation'],
            self.generation,
        )

    def test_latest_incomplete_tuning_report_cannot_be_replaced_with_older_supported_report(self):
        with self.store._Tx(self.store) as connection:
            connection.execute(
                "UPDATE improvement_trial_attempts SET result_json=NULL WHERE trial_id='it_technical_comparison_0'"
            )
        newer = self.fixture.reports.create(
            self.owner,
            self.lineage.comparison['id'],
            expected_generation=self.generation,
            event_key='compose-input-newest-incomplete',
        )
        with self.assertRaises(DENIED):
            self.build(generation=newer['generation'])
        self.assertEqual(self.input_events(), [])
        self.assertEqual(
            self.counts()['improvement_comparison_reports'],
            self.before['improvement_comparison_reports'] + 1,
        )

    def test_only_present_owner_brain_and_exact_policy_can_build(self):
        for principal in (self.host_files.other, replace(self.owner, kind='agent', id='model')):
            with self.subTest(principal=principal), self.assertRaises(DENIED):
                self.build(owner=principal)
        policy = self.assets.get_policy(self.owner)
        self.assets.set_policy(
            self.owner,
            'off',
            expected_version=policy['version'],
            event_key='compose-input-policy-off',
        )
        with self.assertRaises(DENIED):
            self.build()
        self.assert_no_publication()

    def test_late_actual_attempt_pointer_drift_during_input_blob_write_refuses_publication(self):
        untouched_write = self.assets.blobs.write
        altered = []

        def write(brain, raw):
            digest = untouched_write(brain, raw)
            value = json.loads(raw)
            if value.get('kind') == 'body_compose_projection' and not altered:
                with self.store._Tx(self.store) as connection:
                    connection.execute(
                        "UPDATE improvement_trial_attempts SET result_json=NULL WHERE trial_id='it_technical_comparison_0'"
                    )
                altered.append(True)
            return digest

        with patch.object(self.assets.blobs, 'write', side_effect=write), self.assertRaises(DENIED):
            self.build()
        self.assertEqual(altered, [True])
        self.assert_no_publication()

    def test_late_canonical_source_drift_during_input_blob_write_refuses_publication(self):
        untouched_write = self.assets.blobs.write
        altered = []

        def write(brain, raw):
            digest = untouched_write(brain, raw)
            value = json.loads(raw)
            if value.get('kind') == 'body_compose_projection' and not altered:
                self.host_files.protected.write_bytes(
                    b'Owner instructions changed after input projection.\n'
                )
                altered.append(True)
            return digest

        with patch.object(self.assets.blobs, 'write', side_effect=write), self.assertRaises(DENIED):
            self.build()
        self.assertEqual(altered, [True])
        self.assert_no_publication()

    def test_replay_later_real_context_revocation_refuses_and_preserves_encrypted_history(self):
        stored = self.build()
        events = self.input_events()
        counts, exposures = self.counts(), self.exposure_records()
        self.plan_fixture.host.revoke(
            self.owner,
            'association-experiment',
            expected_generation=1,
            event_key='compose-input-revoke-context',
        )
        with self.assertRaises(DENIED):
            self.build()
        self.assertEqual(self.input_events(), events)
        self.assertEqual(
            json.loads(self.assets.blobs.read(self.owner.brain_id, stored['input_blob_hash'])),
            stored['data'],
        )
        self.assertEqual(self.counts(), counts)
        self.assertEqual(self.exposure_records(), exposures)

    def test_unanchored_engineering_domain_marker_cannot_publish_or_replay_input(self):
        # Intentionally invalid unanchored negative marker, not an invented
        # valid qualification session or native result; categorical refusal
        # is required.
        with self.store._Tx(self.store) as connection:
            self.assets._event(
                connection,
                self.owner,
                'native-qualification:' + 'a' * 64,
                'native_qualification_session',
                {'run_hash': 'a' * 64},
                {'unanchored_control_fixture': True},
            )
        with self.assertRaisesRegex(PermissionError, 'qualification_store_anchor_required'):
            self.build()
        self.assert_no_publication()


if __name__ == '__main__':
    unittest.main()
