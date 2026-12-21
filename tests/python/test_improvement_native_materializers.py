"""Producers of the native input formats, run on a real host and real SQL without a native run."""

from _paths import ROOT, SERVER  # noqa: F401

import importlib
import importlib.util
import json
import unittest
from contextlib import closing
from unittest.mock import patch

import improvement_claude as claude
import improvement_store
import test_improvement_host_snapshots as host_fixture
import test_improvement_trials as trials_fixture
import test_improvement_preparation as preparation_fixture
import test_improvement_view_materialization as view_fixture
import test_improvement_operation_execution as operation_fixture

PLANNED = 'claude-owned-images-v3'
INPUT_KINDS = ('baseline', 'view', 'operation')
ATTEMPT_STATE_SQL = (
    'SELECT materialization_hash,engine_at,workspace_json '
    'FROM improvement_trial_attempts WHERE trial_id=?'
)
EXPOSURES_SQL = 'SELECT * FROM improvement_case_exposures ORDER BY fingerprint'
UNTOUCHED_ATTEMPT = (None, None, None)
REFUSED_EDIT = (PermissionError, improvement_store.ConflictError)


def planned_profile_host():
    """Patch the host snapshot fixture so its engine pin names the planned native profile."""
    inherited_setup = host_fixture.HostSnapshotTests.setUp

    def setup_then_plan(case):
        inherited_setup(case)
        case.engine.update(profile_version=PLANNED, profile_hash=claude.profile_hash())

    return patch.object(host_fixture.HostSnapshotTests, 'setUp', setup_then_plan)


def attempt_state(connection, trial_id):
    row = connection.execute(ATTEMPT_STATE_SQL, (trial_id,)).fetchone()
    return tuple(row)


def exposure_rows(connection):
    return list(map(tuple, connection.execute(EXPOSURES_SQL)))


def started(test, fixture_class):
    """Instantiate a borrowed fixture case, run its setUp and tie its cleanups to ``test``."""
    case = fixture_class()
    case.setUp()
    test.addCleanup(case.doCleanups)
    return case


def versions_for(formats, pin):
    return [formats.input_version(pin, kind) for kind in INPUT_KINDS]


class NativeFormatSelectionTests(unittest.TestCase):
    def selector(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_native_formats'),
            'closed host-pinned input format selector missing',
        )
        return importlib.import_module('improvement_native_formats')

    def test_closed_exact_source_profile_selector_preserves_old_defaults_and_refuses_drift(self):
        formats = self.selector()
        store_case = started(self, trials_fixture.TrialStoreTests)
        legacy_pin = store_case.request['engine_config']
        self.assertEqual(versions_for(formats, legacy_pin), [1, 3, 1])

        planned_pin = dict(legacy_pin, profile_version=PLANNED, profile_hash=claude.profile_hash())
        self.assertEqual(formats.NATIVE_PROFILE_VERSION, PLANNED)
        self.assertEqual(versions_for(formats, planned_pin), [5, 4, 2])

        for drift in (
            {'profile_hash': 'f' * 64},
            {'provider': 'foreign'},
            {'engine_id': 'foreign'},
            {'version': True},
        ):
            with self.subTest(drift=drift), self.assertRaises(ValueError):
                formats.input_version(planned_pin | drift, 'baseline')
        with self.assertRaises(ValueError):
            formats.input_version(planned_pin, 'request-mode')

        # Picking a format only looks things up; the process-wide runtime profile is unchanged.
        self.assertEqual(
            claude.PROFILE_VERSION,
            'claude-isolated-roles-v2',
            'producer unit must not activate global runtime',
        )

    def test_native_baseline_without_concrete_host_refuses_before_solver_or_exposure(self):
        store_case = started(self, trials_fixture.TrialStoreTests)
        engine_pin = store_case.request['engine_config']
        engine_pin.update(profile_version=PLANNED, profile_hash=claude.profile_hash())
        store_case.request['pins']['engine_config_hash'] = improvement_store._hash(engine_pin)
        trial_id = store_case.reserve()['trial_id']
        trial_store = store_case.trials
        lease = trial_store.claim(store_case.owner, trial_id, expected_generation=1)

        no_decrypt = AssertionError('unbound native input cannot decrypt solver')
        with (
            patch.object(trial_store.cases, '_solver', side_effect=no_decrypt),
            self.assertRaisesRegex(PermissionError, 'native_host_unbound'),
        ):
            trial_store.materialize(
                store_case.owner,
                trial_id,
                expected_generation=lease['generation'],
                lease_token=lease['lease_token'],
                baseline_context=store_case.context,
            )
        with closing(store_case.rs._conn()) as conn:
            self.assertEqual(attempt_state(conn, trial_id), UNTOUCHED_ATTEMPT)

    def test_native_host_constructor_rejects_stub_or_foreign_actual_repository(self):
        from improvement_trials import TrialStore

        store_case = started(self, trials_fixture.TrialStoreTests)
        unrelated = started(self, host_fixture.HostSnapshotTests)
        for candidate in (object(), unrelated.host):
            with (
                self.subTest(host=type(candidate).__name__),
                self.assertRaisesRegex(TypeError, 'concrete_same_store_native_host_required'),
            ):
                TrialStore(store_case.assets, native_host=candidate)


class NativePreparationMaterializerTests(unittest.TestCase):
    def setUp(self):
        with planned_profile_host():
            self.prep = preparation_fixture.PreparationTests()
            self.prep.setUp()
        self.addCleanup(self.prep.doCleanups)
        self.prep.freeze()
        self.admitted = self.prep.admit()
        self.trials = self.prep.service().trials
        owner = self.prep.owner
        self.claim = self.trials.claim(owner, self.admitted.trial_id, expected_generation=1)
        self.context = self.prep.host.context_loader(owner, self.admitted.request)

    def lease(self):
        claim = self.claim
        return {'expected_generation': claim['generation'], 'lease_token': claim['lease_token']}

    def materialize(self):
        return self.trials.materialize(
            self.prep.owner, self.admitted.trial_id, baseline_context=self.context, **self.lease()
        )

    def count_rows(self, table):
        with closing(self.prep.store._conn()) as conn:
            return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

    def test_actual_preparation3_emits_real_baseline5_before_proposal_or_paired_view(self):
        baseline = self.materialize()
        self.assertEqual(self.admitted.request['version'], 3)
        self.assertEqual(baseline['version'], 5)
        self.assertNotIn('effective_view', baseline)
        skill_bytes = self.prep.f.f.skill.read_bytes()
        self.assertEqual(baseline['assets'][0]['content'].encode(), skill_bytes)
        self.assertEqual(baseline['baseline_context'], self.context)

        trial = self.admitted.trial_id
        workspace = self.trials.workspace
        receipt = workspace.prepare(trial, 1, baseline)
        self.addCleanup(workspace.cleanup, trial, 1)
        outcome = self.trials.prepared(self.prep.owner, trial, receipt=receipt, **self.lease())
        self.assertEqual(outcome['status'], 'prepared')

        # A baseline run records no proposal, no view and no comparison.
        self.assertEqual(self.count_rows('improvement_skill_candidates'), 0)
        self.assertEqual(self.count_rows('improvement_effective_views'), 0)
        self.assertEqual(self.count_rows('improvement_comparisons'), 0)

    def test_source_edit_during_actual_solver_read_rolls_back_native_baseline_exposure(self):
        solver = self.trials.cases._solver
        edited = []
        with closing(self.prep.store._conn()) as conn:
            exposures_at_start = exposure_rows(conn)

        def solve_then_edit_skill(*args, **kwargs):
            answer = solver(*args, **kwargs)
            skill = self.prep.f.f.skill
            extra = b'\nOwner changed source during native baseline read.\n'
            skill.write_bytes(skill.read_bytes() + extra)
            edited.append(True)
            return answer

        with (
            patch.object(self.trials.cases, '_solver', side_effect=solve_then_edit_skill),
            self.assertRaises(REFUSED_EDIT),
        ):
            self.materialize()
        self.assertEqual(edited, [True])
        with closing(self.prep.store._conn()) as conn:
            self.assertEqual(attempt_state(conn, self.admitted.trial_id), UNTOUCHED_ATTEMPT)
            self.assertEqual(exposure_rows(conn), exposures_at_start)


class NativeViewMaterializerTests(
    view_fixture.sources.SourceFixture, unittest.IsolatedAsyncioTestCase
):
    # Borrow the view tests' helpers one by one; a module-level alias would collect its tests.
    _view_tests = view_fixture.ViewMaterializationTests
    request = _view_tests.request
    load = _view_tests.load
    bound = _view_tests.bound
    live_request = _view_tests.live_request
    materialize = _view_tests.materialize

    def setUp(self):
        with planned_profile_host():
            super().setUp()

    async def asyncSetUp(self):
        # The inherited semantic authoring setup writes synthetic legacy packets, so the old
        # formats are forced for the duration of setup only. The view call in the test body
        # then runs through the real selector against the stored planned profile.
        if importlib.util.find_spec('improvement_native_formats') is None:
            await super().asyncSetUp()
            return
        legacy = {'baseline': 1, 'view': 3, 'operation': 1}

        def legacy_version(pin, kind):
            return legacy[kind]

        with patch('improvement_native_formats.input_version', side_effect=legacy_version):
            await super().asyncSetUp()

    def resolve_view(self, request, trial_id):
        """Look up the stored view and check that no canonical bundle row was made for it."""
        candidate_hash = request['pins']['candidate_bundle_hash']
        with closing(self.assets.store._conn()) as conn:
            resolved, _ = self.host._views.resolve_request(
                self.owner, request, connection=conn, require_link=True, trial_id=trial_id
            )
            fabricated = conn.execute(
                'SELECT 1 FROM improvement_bundles WHERE manifest_hash=?', (candidate_hash,)
            ).fetchone()
            self.assertIsNone(fabricated)
        return resolved

    def check_arm(self, attempts, metadata, position):
        """Materialize and prepare one arm of the pair, returning its manifest."""
        request, claimed, arm = self.materialize(
            attempts, metadata, position, f'native-view-materialize-{position}'
        )
        trial = claimed['trial_id']
        self.assertEqual(request['engine_config']['profile_version'], PLANNED)
        self.assertEqual(arm['version'], 4)
        self.assertEqual(arm['effective_view'], request['view'])

        resolved = self.resolve_view(request, trial)
        stored_asset = resolved.manifest['assets'][0]
        self.assertEqual(
            arm['assets'],
            [
                {
                    'id': stored_asset['id'],
                    'path': stored_asset['canonical_ref'],
                    'hash': stored_asset['content_hash'],
                    'content': resolved.content.decode('utf-8'),
                }
            ],
        )

        workspace = attempts.workspace
        receipt = workspace.prepare(trial, 1, arm)
        self.addCleanup(workspace.cleanup, trial, 1)
        self.assertEqual(workspace.validate(receipt), arm)
        outcome = attempts.prepared(
            self.owner,
            trial,
            expected_generation=claimed['generation'],
            lease_token=claimed['lease_token'],
            receipt=receipt,
        )
        self.assertEqual(outcome['status'], 'prepared')
        return arm

    async def test_actual_pair_installs_exact_revision_and_candidate_without_canonical_bundle_fabrication(
        self,
    ):
        attempts, metadata = self.bound()
        skill = self.f.f.f.skill
        original_bytes = skill.read_bytes()
        left, right = (self.check_arm(attempts, metadata, side) for side in (0, 1))

        # The owner's skill is left alone; the two arms have only the case and context in common.
        self.assertEqual(skill.read_bytes(), original_bytes)
        self.assertEqual(left['case'], right['case'])
        self.assertEqual(left['baseline_context'], right['baseline_context'])
        self.assertNotEqual(left['assets'][0]['id'], right['assets'][0]['id'])


class NativeOperationMaterializerTests(unittest.TestCase):
    def test_actual_role_emits2_and_prepared_recomputes_input_without_fabricated_view(self):
        with planned_profile_host():
            execution_case = operation_fixture.OperationExecutionTests()
            execution_case.setUp()
        self.addCleanup(execution_case.doCleanups)
        execution = execution_case.execution()
        outcome, _, receipt = execution_case.prepared(execution)
        role_input = execution.workspace.validate(receipt)
        self.assertEqual(role_input['version'], 2)
        self.assertEqual(role_input['data'], execution_case.data)
        engine_hash = improvement_store._hash(execution_case.f.host.selected_engine())
        self.assertEqual(role_input['engine_config_hash'], engine_hash)
        self.assertNotIn('effective_view', role_input)
        self.assertEqual(outcome['status'], 'prepared')


if __name__ == '__main__':
    unittest.main()
