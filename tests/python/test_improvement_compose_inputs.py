"""Host composition inputs, over real SQL/Fernet storage and labelled storage controls.

The existing selection fixture provides synthetic availability during upstream historical
admission, and synthetic_storage_fixture provides completed result cells. Those are explicit
storage and lineage controls, never real native, account or business proof. Both A patches are
really staged; domain_process is set before arm 2 is staged. No compose operation, third
candidate or inherited pass is fabricated.

The race and permission suites build this fixture and read its attributes and helpers.
"""

from _paths import ROOT, SERVER  # noqa: F401

import contextlib
import copy
import dataclasses
import importlib
import importlib.util
import json
import unittest
from unittest import mock

import improvement_blobs
import improvement_cases as cases_module
import improvement_compose_protocol as compose_protocol
import improvement_experiment_protocol as protocol
import improvement_store as IM
import test_improvement_experiment_selection as fixtures


DENIED = (PermissionError, IM.ConflictError, improvement_blobs.AssetUnavailable, ValueError)
EXPERIMENT = 'association-experiment'
COUNTED_TABLES = (
    'improvement_trials',
    'agent_calls',
    'improvement_skill_candidates',
    'improvement_comparisons',
    'improvement_comparison_reports',
    'improvement_qualification_claims',
    'improvement_case_exposures',
)
BLOB_KEYS = ('input_hash', 'input_blob_hash', 'basis_hash', 'basis_blob_hash')
CLEAR_FIRST_RESULT = "UPDATE improvement_trial_attempts SET result_json=NULL WHERE trial_id='it_technical_comparison_0'"
INPUTS_MODULE = 'improvement_compose_inputs'
DOMAIN_PATCH_CHANGES = {
    'replacement': 'Retain owner rules.\nCheck the controlling source total twice.\n',
    'angle': 'domain_process',
}


def exposure_key(row):
    return (row['brain_id'], row['fingerprint'], row['case_set_id'])


def by_exposure_key(rows):
    return {exposure_key(row): row for row in rows}


class ComposeInputTests(unittest.TestCase):
    def setUp(self):
        # Without an implementation, fail before any costly or private fixture work starts.
        self.assertIsNotNone(
            importlib.util.find_spec(INPUTS_MODULE),
            'Actual authenticated ComposeInputs host consumer is absent',
        )
        self.inputs_module = importlib.import_module(INPUTS_MODULE)
        self.fixture = fixtures.ExperimentSelectionTests()
        self.fixture.setUp()
        self.addCleanup(
            lambda: self.assertTrue(self.fixture.doCleanups(), 'Actual fixture cleanup failed')
        )
        selection = self.fixture
        self.lineage = selection.h
        self.owner, self.assets, self.store = selection.owner, selection.assets, selection.store
        self.plan_fixture = self.lineage.h
        self.plans = self.plan_fixture.plans()
        self.host_files = self.plan_fixture.f
        self.first = self.plan_fixture.h.candidate

        bound, frozen = self._stage_and_freeze_domain_arm()
        self._seed_domain_cells(bound, frozen)
        self.other_saved = selection.reports.create(
            self.owner,
            self.other_comparison['id'],
            expected_generation=frozen['generation'],
            event_key='compose-input-complete-domain-report',
        )
        for saved_report in (selection.saved, self.other_saved):
            summary = selection.reports.read(self.owner, saved_report['report_id'])['summary']
            self.assertTrue(summary['selection_supported'])
            self.assertEqual(summary['business_eligibility'], 'unverified')
        self.service = self.inputs_module.ComposeInputs(self.plans)
        self.generation = self.other_saved['generation']
        self.before = self.counts()

    def _read_json_blob(self, digest):
        return json.loads(self.assets.blobs.read(self.owner.brain_id, digest))

    def _stage_and_freeze_domain_arm(self):
        """Stage the domain_process patch as arm 2 and freeze its tuning comparison."""
        first_patch = self._read_json_blob(self.first['patch_hash'])
        domain_patch = dict(copy.deepcopy(first_patch), **DOMAIN_PATCH_CHANGES)
        self.original_patches = [first_patch]
        self.second = self.plan_fixture.authoring.stage(
            self.owner, EXPERIMENT, domain_patch, event_key='compose-input-domain-candidate'
        )
        self.original_patches.append(domain_patch)
        bound = self.plans.bind_arm(
            self.owner,
            EXPERIMENT,
            self.second['candidate_id'],
            self.second['edit_authority']['authority_id'],
            expected_generation=self.fixture.saved['generation'],
            event_key='compose-input-domain-arm',
        )
        frozen = self.plans.freeze(
            self.owner,
            EXPERIMENT,
            2,
            'tuning',
            expected_generation=bound['generation'],
            event_key='compose-input-domain-tuning',
        )
        (self.other_comparison,) = self.query(
            'SELECT * FROM improvement_comparisons WHERE id=?', (frozen['comparison_id'],)
        )
        return bound, frozen

    def _seed_domain_cells(self, bound, frozen):
        """Fill arm 2's comparison with completed technical cells through the selection fixture."""
        comparison = self.other_comparison
        matrix = self._read_json_blob(comparison['matrix_blob_hash'])
        arm_request = copy.deepcopy(self.lineage.request)
        arm_request['pins']['candidate_bundle_hash'] = bound['envelope_hash']
        arm_request['lineage'].update(
            comparison_id=comparison['id'],
            comparison_hash=protocol.comparison_hash(comparison),
            matrix_hash=comparison['matrix_hash'],
            arm_ordinal=2,
            arm_hash=bound['envelope_hash'],
            candidate_id=bound['candidate_id'],
        )
        borrowed = {
            'comparison': comparison,
            'matrix': matrix,
            'request': arm_request,
            'frozen': frozen,
        }
        with contextlib.ExitStack() as stack:
            for attribute, value in borrowed.items():
                stack.enter_context(mock.patch.object(self.lineage, attribute, value))
            self.fixture.seed_technical_complete_cells(wins=True)

    def query(self, sql, params=()):
        with contextlib.closing(self.store._conn()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def counts(self):
        with contextlib.closing(self.store._conn()) as db:
            return {
                table: db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                for table in COUNTED_TABLES
            }

    def build(self, owner=None, generation=None):
        return self.service.build(
            self.owner if owner is None else owner,
            EXPERIMENT,
            expected_generation=self.generation if generation is None else generation,
        )

    def input_events(self):
        return self.query("SELECT * FROM improvement_events WHERE operation='compose_input'")

    def exposure_rows(self):
        return self.query(
            'SELECT * FROM improvement_case_exposures WHERE brain_id=? ORDER BY fingerprint,case_set_id',
            (self.owner.brain_id,),
        )

    def experiment_generation(self):
        return self.plans.records.get(self.owner, EXPERIMENT)['generation']

    def assert_no_publication(self):
        self.assertEqual(self.input_events(), [])
        self.assertEqual(self.counts(), self.before)
        self.assertEqual(self.experiment_generation(), self.generation)

    def tuning_family_keys(self):
        families = self.query(
            'SELECT DISTINCT brain_id,fingerprint,case_set_id '
            "FROM improvement_case_families WHERE brain_id=? AND case_set_id=? AND split='tuning'",
            (self.owner.brain_id, self.lineage.value['case_set_id']),
        )
        return {exposure_key(row) for row in families}

    def drift_during_projection_write(self, drift):
        """Call build() and fire ``drift`` once, just after the projection blob is stored."""
        genuine_write = self.assets.blobs.write
        fired = []

        def write_then_drift(brain, raw):
            digest = genuine_write(brain, raw)
            is_projection = json.loads(raw).get('kind') == 'body_compose_projection'
            if is_projection and not fired:
                drift()
                fired.append(True)
            return digest

        with (
            mock.patch.object(self.assets.blobs, 'write', side_effect=write_then_drift),
            self.assertRaises(DENIED),
        ):
            self.build()
        self.assertEqual(fired, [True])

    def clear_first_result(self):
        with self.store._Tx(self.store) as db:
            db.execute(CLEAR_FIRST_RESULT)

    def test_exact_current_projection_encrypted_basis_idempotence_and_actual_upstream_consumer(
        self,
    ):
        # The historical A patches cite no evidence. Their immutable manifests are left alone
        # rather than rewritten to point at trials that only ran after authoring.
        self.assertEqual([patch['evidence_refs'] for patch in self.original_patches], [[], []])
        brain_id = self.owner.brain_id
        private_answers = {IM._hash(case['answer']) for case in self.plan_fixture.h.h.f.cases}
        genuine_read = self.assets.blobs.read
        exposures_before = self.exposure_rows()
        tuning_keys = self.tuning_family_keys()
        evaluator_refused = AssertionError('No private evaluator read')
        with (
            mock.patch.object(self.assets.blobs, 'read', wraps=genuine_read) as reads,
            mock.patch.object(
                cases_module.CaseStore, 'evaluator_case', side_effect=evaluator_refused
            ),
        ):
            built = self.build()
        self.assertEqual(set(built), {'data', *BLOB_KEYS})

        projection = built['data']
        self.assertEqual(projection['kind'], 'body_compose_projection')
        self.assertEqual(projection['experiment_id'], EXPERIMENT)
        self.assertEqual(projection['context_id'], self.lineage.value['context_id'])
        self.assertEqual(projection['definition_hash'], IM._hash(self.lineage.value))
        baseline_bytes = self.host_files.skill.read_bytes()
        self.assertEqual(projection['baseline']['content'].encode(), baseline_bytes)
        contract = cases_module.public_contract(self.plan_fixture.h.h.f.contract)
        self.assertEqual(projection['public_contract'], contract)
        candidates = projection['candidates']
        self.assertEqual([entry['patch'] for entry in candidates], self.original_patches)
        arm_ids = [self.first['candidate_id'], self.second['candidate_id']]
        self.assertEqual([entry['candidate_id'] for entry in candidates], arm_ids)

        # Every tuning observation points at a trial this experiment links, and nothing else.
        links = self.query('SELECT trial_id FROM improvement_experiment_trial_links')
        linked_trials = {row['trial_id'] for row in links}
        groups = projection['tuning']
        refs = [seen['ref'] for group in groups for seen in group['observations']]
        self.assertEqual({ref['id'] for ref in refs}, linked_trials)
        self.assertEqual({ref['kind'] for ref in refs}, {'tuning_trial'})
        self.assertEqual({group['variant'] for group in groups}, {'base', *arm_ids})

        rendered = json.loads(compose_protocol.render_compose_input(projection))
        self.assertEqual(rendered['evidence_projection'], projection)
        self.assertIn('checkpoint 1 of 1', rendered['upstream_method'])
        self.assertEqual(built['input_hash'], IM._hash(projection))
        self.assertEqual(built['input_blob_hash'], built['input_hash'])
        stored_projection = json.loads(genuine_read(brain_id, built['input_blob_hash']))
        self.assertEqual(stored_projection, projection)
        basis = json.loads(genuine_read(brain_id, built['basis_blob_hash']))
        self.assertEqual(IM._hash(basis), built['basis_hash'])
        self.assertEqual(built['basis_blob_hash'], built['basis_hash'])

        # Nothing private was read or written out.
        digests_read = {call.args[1] for call in reads.call_args_list}
        self.assertFalse(private_answers & digests_read)
        for value in (projection, basis, self.input_events()):
            self.assertNotIn('private-owner-answer-', json.dumps(value))
        projection_text = json.dumps(projection)
        self.assertIn('technical-baseline', projection_text)
        self.assertIn('technical-candidate', projection_text)

        events = self.input_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(
            json.loads(events[0]['result_json']), {key: built[key] for key in BLOB_KEYS}
        )
        for key in ('input_blob_hash', 'basis_blob_hash'):
            on_disk = self.assets.blobs._path(brain_id, built[key]).read_bytes()
            self.assertTrue(on_disk.startswith(b'enc:'))

        exposures_after = self.exposure_rows()
        old_by_key = by_exposure_key(exposures_before)
        now_by_key = by_exposure_key(exposures_after)
        self.assertEqual(
            set(now_by_key),
            set(old_by_key) | tuning_keys,
            'exact tuning exposures, no extra holdout families',
        )
        self.assertEqual(
            {key: now_by_key[key] for key in old_by_key},
            old_by_key,
            'preserve old exposure timestamps/history',
        )

        # A second build replays the first one exactly and records nothing new.
        self.assertEqual(self.build(), built)
        self.assertEqual(
            self.exposure_rows(), exposures_after, 'replay cannot duplicate or refresh exposure'
        )
        self.assertEqual(len(self.input_events()), 1)
        grown = dict(self.before, improvement_case_exposures=len(exposures_after))
        self.assertEqual(self.counts(), grown)
        self.assertEqual(self.experiment_generation(), self.generation)

    def test_latest_incomplete_tuning_report_cannot_be_replaced_with_older_supported_report(self):
        self.clear_first_result()
        newest = self.fixture.reports.create(
            self.owner,
            self.lineage.comparison['id'],
            expected_generation=self.generation,
            event_key='compose-input-newest-incomplete',
        )
        with self.assertRaises(DENIED):
            self.build(generation=newest['generation'])
        self.assertEqual(self.input_events(), [])
        report_count = self.counts()['improvement_comparison_reports']
        self.assertEqual(report_count, self.before['improvement_comparison_reports'] + 1)

    def test_only_current_owner_brain_and_exact_policy_can_build(self):
        model_caller = dataclasses.replace(self.owner, kind='agent', id='model')
        for principal in (self.host_files.other, model_caller):
            with self.subTest(principal=principal), self.assertRaises(DENIED):
                self.build(owner=principal)
        version = self.assets.get_policy(self.owner)['version']
        self.assets.set_policy(
            self.owner, 'off', expected_version=version, event_key='compose-input-policy-off'
        )
        with self.assertRaises(DENIED):
            self.build()
        self.assert_no_publication()

    def test_late_actual_attempt_pointer_drift_during_input_blob_write_refuses_publication(self):
        self.drift_during_projection_write(self.clear_first_result)
        self.assert_no_publication()

    def test_late_canonical_source_drift_during_input_blob_write_refuses_publication(self):
        protected = self.host_files.protected
        changed = b'Owner instructions changed after input projection.\n'
        self.drift_during_projection_write(lambda: protected.write_bytes(changed))
        self.assert_no_publication()

    def test_replay_after_real_context_revocation_refuses_and_preserves_encrypted_history(self):
        built = self.build()
        history = (self.input_events(), self.counts(), self.exposure_rows())
        self.plan_fixture.host.revoke(
            self.owner, EXPERIMENT, expected_generation=1, event_key='compose-input-revoke-context'
        )
        with self.assertRaises(DENIED):
            self.build()
        events_before, counts_before, exposures_before = history
        self.assertEqual(self.input_events(), events_before)
        self.assertEqual(self._read_json_blob(built['input_blob_hash']), built['data'])
        self.assertEqual(self.counts(), counts_before)
        self.assertEqual(self.exposure_rows(), exposures_before)

    def test_unanchored_engineering_domain_marker_cannot_publish_or_replay_input(self):
        # This marker is invalid and unanchored on purpose. It is not a made-up valid
        # qualification session or native result, so the build has to refuse it outright.
        with self.store._Tx(self.store) as db:
            self.assets._event(
                db,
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
