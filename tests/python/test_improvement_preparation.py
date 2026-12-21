"""The host derives the baseline preparation itself; it never creates a candidate or an arm.

``PreparationTests`` doubles as a fixture for many other suites. They call ``setUp``
(sometimes with ``repeat_policy``), ``service``, ``freeze`` and ``admit``, and they read
``f``, ``owner``, ``host``, ``store``, ``assets``, ``association``, ``plans`` and
``experiment``. Renaming any of those would break them.
"""

from _paths import ROOT, SERVER  # noqa: F401

import importlib.util
import sqlite3
import subprocess
import threading
import time
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from improvement_store import ConflictError
from improvement_claude import ClaudeTrialAdapter
from improvement_comparison_plans import ExperimentPlans
from improvement_skill_candidates import SkillCandidates
from improvement_trials import TrialStore, _request
from improvement_preparation_protocol import preparation_schedule  # noqa: F401
import test_improvement_trial_associations as association_tests
import test_improvement_experiment_execution as execution_tests

EXPERIMENT = 'association-experiment'
VERIFIED = {'supported': True, 'capability_hash': 'c' * 64}
NEXT_BASELINE_KEY = 'owner-next-baseline-preparation'

# Rows each table holds right after the first baseline cell has been admitted.
ROWS_AFTER_FIRST_ADMISSION = (
    ('improvement_skill_candidates', 0),
    ('improvement_experiment_arms', 0),
    ('improvement_comparisons', 0),
    ('improvement_trials', 1),
    ('improvement_preparation_trial_links', 1),
)


def subprocess_guard(name):
    """Patch ``subprocess.<name>`` so that only ACL helper commands get through to it."""
    genuine = {'run': execution_tests._REAL_RUN, 'Popen': execution_tests._REAL_POPEN}[name]

    def acl_only(*args, **kwargs):
        return execution_tests._acl_only(genuine, *args, **kwargs)

    return patch.object(subprocess, name, side_effect=acl_only)


def row_count(connection, table, where=''):
    query = 'SELECT count(*) FROM ' + table
    if where:
        query += ' WHERE ' + where
    return connection.execute(query).fetchone()[0]


class PreparationTests(unittest.TestCase):
    def setUp(self, repeat_policy='feasibility'):
        association_case = association_tests.AssociationTests()
        association_case.setUp()
        self.addCleanup(association_case.doCleanups)
        self.f = association_case
        for name in ('run', 'Popen'):
            self.enterContext(subprocess_guard(name))
        sources = association_case.f
        self.owner = association_case.owner
        self.host = association_case.host
        self.store = association_case.store
        self.assets = sources.assets
        self.association = association_case.create()
        base_bundle = self.assets.create_bundle(
            self.owner, [sources.target['revision_id']], event_key='preparation-base-bundle'
        )
        skill_candidates = SkillCandidates(self.assets, pack_state_dir=sources.root / 'packs')
        self.plans = ExperimentPlans(self.host, skill_candidates)
        self.experiment = self.plans.create(
            self.owner,
            {
                'experiment_id': EXPERIMENT,
                'contract_id': association_case.saved['contract_id'],
                'case_set_id': self.association['case_set_id'],
                'base_bundle_id': base_bundle['bundle_id'],
                'expected_context_generation': 1,
                'repeat_policy': repeat_policy,
                'timeout_seconds': 120,
            },
            event_key='owner-create-preparation-experiment',
        )

    def service(self):
        found = importlib.util.find_spec('improvement_preparation')
        self.assertIsNotNone(found, 'Real host preparation admission is absent')
        from improvement_preparation import PreparationService

        return PreparationService(self.plans)

    def freeze(self):
        return self.service().freeze(
            self.owner,
            EXPERIMENT,
            expected_generation=1,
            event_key='owner-freeze-baseline-preparation',
        )

    def admit(self, **changes):
        event_key = changes.pop('event_key', NEXT_BASELINE_KEY)
        with (
            patch.object(ClaudeTrialAdapter, 'verify', return_value=VERIFIED),
            subprocess_guard('run'),
            subprocess_guard('Popen'),
        ):
            return self.service().admit_next(
                self.owner, EXPERIMENT, expected_generation=2, event_key=event_key, **changes
            )

    def request_next(self, service, event_key):
        return service.admit_next(
            self.owner, EXPERIMENT, expected_generation=2, event_key=event_key
        )

    def current_phase(self):
        return self.plans.records.get(self.owner, EXPERIMENT)['phase']

    def database(self):
        return closing(self.store._conn())

    def test_existing_experiment_without_candidate_can_freeze_and_admit_actual_baseline(self):
        frozen = self.freeze()
        self.assertEqual(frozen['cell_count'], 1)
        baseline = self.admit().request
        self.assertEqual(
            (baseline['version'], baseline['variant'], baseline['case_id']),
            (3, 'baseline', 'case-0'),
        )
        # The stored request is already in its normalised form.
        self.assertEqual(_request(baseline), baseline)
        self.assertNotIn('candidate_bundle_hash', baseline['pins'])
        self.assertNotIn('lineage', baseline)
        self.assertEqual(baseline['preparation']['preparation_id'], frozen['preparation_id'])
        with self.database() as db:
            for table, expected in ROWS_AFTER_FIRST_ADMISSION:
                self.assertEqual(row_count(db, table), expected)
            reserved_call = db.execute('SELECT * FROM agent_calls').fetchone()
            self.assertEqual(
                (reserved_call['purpose'], reserved_call['status'], reserved_call['brain_id']),
                ('improve_probe', 'reserved', self.owner.brain_id),
            )

    def test_next_replay_after_stop_does_not_probe_decrypt_or_mint_new_deadline(self):
        self.freeze()
        original = self.admit()
        self.plans.records.begin_stop(
            self.owner,
            EXPERIMENT,
            kind='cancelled',
            reason='owner_requested',
            expected_generation=2,
            event_key='stop-preparation-replay',
        )
        # Replaying after the stop must hand back the stored admission without touching
        # blobs or the native probe.
        with (
            patch.object(
                self.assets.blobs, 'read', side_effect=AssertionError('Replay cannot decrypt')
            ),
            patch.object(
                ClaudeTrialAdapter, 'verify', side_effect=AssertionError('Replay cannot probe')
            ),
        ):
            replayed = self.request_next(self.service(), NEXT_BASELINE_KEY)
        self.assertEqual(replayed, original)

    def test_case_and_schedule_substitution_cannot_reserve_or_use_legacy_downgrade(self):
        self.freeze()
        stored_request = self.admit().request
        trial_store = TrialStore(self.assets)
        for field, forged_value in (('case_id', 'case-2'), ('repeat', 2)):
            with (
                self.subTest(key=field),
                self.assertRaises((ValueError, PermissionError, ConflictError)),
            ):
                trial_store.reserve(
                    self.owner,
                    {**stored_request, field: forged_value},
                    event_key='forged-preparation-' + field,
                )
        with self.assertRaises((ValueError, PermissionError)):
            trial_store.reserve(
                self.owner,
                {**stored_request, 'version': 1},
                event_key='legacy-preparation-downgrade',
            )
        with self.database() as db:
            self.assertEqual(row_count(db, 'agent_calls'), 1)
            self.assertEqual(row_count(db, 'improvement_qualification_claims'), 0)

    def test_native_unavailable_or_late_source_drift_creates_no_call_or_link(self):
        self.freeze()
        service = self.service()
        with (
            patch.object(ClaudeTrialAdapter, 'verify', return_value={'supported': False}),
            self.assertRaises(ValueError),
        ):
            self.request_next(service, 'unavailable-preparation-native')

        protected_file = self.f.f.protected

        def verify_and_change_source(adapter):
            protected_file.write_bytes(
                b'Changed protected instructions during synthetic preflight.\n'
            )
            return dict(VERIFIED)

        with (
            patch.object(ClaudeTrialAdapter, 'verify', verify_and_change_source),
            self.assertRaises(ConflictError),
        ):
            self.request_next(service, 'drifting-preparation-source')
        with self.database() as db:
            self.assertEqual(row_count(db, 'agent_calls'), 0)
            self.assertEqual(row_count(db, 'improvement_preparation_trial_links'), 0)

    def test_concurrent_next_admissions_cannot_allocate_the_same_baseline_cell(self):
        self.freeze()
        both_ready = threading.Barrier(2)
        service = self.service()

        def contend(number):
            both_ready.wait(timeout=10)
            try:
                admitted = self.request_next(service, 'concurrent-preparation-next-' + str(number))
            except ConflictError:
                admitted = None
            return admitted

        with (
            patch.object(ClaudeTrialAdapter, 'verify', return_value=VERIFIED),
            ThreadPoolExecutor(max_workers=2) as workers,
        ):
            results = list(workers.map(contend, (1, 2)))
        self.assertEqual(sum(result is not None for result in results), 1)
        with self.database() as db:
            self.assertEqual(row_count(db, 'improvement_trials'), 1)
            self.assertEqual(row_count(db, 'agent_calls'), 1)

    def test_final_sql_fence_rejects_holdout_alias_added_after_slow_lineage_read(self):
        from improvement_preparation_lineage import (
            load_preparation_lineage,
            current_preparation_fences,
        )

        self.freeze()
        admission = self.admit()
        case_set_id = self.association['case_set_id']
        brain_id = self.owner.brain_id
        with self.store._Tx(self.store) as tx:
            lineage = load_preparation_lineage(
                tx,
                brain_id,
                admission.request,
                blobs=self.assets.blobs,
                current=True,
                require_link=True,
                trial_id=admission.trial_id,
            )
            case_fingerprint = tx.execute(
                'SELECT fingerprint FROM improvement_case_families '
                "WHERE case_set_id=? AND case_id='case-0' ORDER BY fingerprint",
                (case_set_id,),
            ).fetchone()[0]
            # A sibling holdout case slips in just after the slow read. This is synthetic
            # storage: there is no private answer and nothing reaches a model.
            tx.execute(
                'INSERT INTO improvement_case_families VALUES(?,?,?,?,?)',
                (case_set_id, 'case-1', brain_id, case_fingerprint, 'qualification'),
            )
            with self.assertRaisesRegex(PermissionError, 'preparation_holdout_alias'):
                current_preparation_fences(tx, brain_id, lineage)

    def stage_manual_candidate(self):
        """Declare an edit region over the skill tail and stage a hand-made candidate."""
        sources = self.f.f
        skill_bytes = sources.skill.read_bytes()
        region_start = skill_bytes.index(b'Retain owner rules.')
        region_end = len(skill_bytes)
        revision = sources.target
        authoring = self.plans.authoring
        authority = authoring.declare_region(
            self.owner,
            EXPERIMENT,
            revision['revision_id'],
            region_start,
            region_end,
            expected_target_generation=1,
            event_key='preparation-manual-edit-region',
        )
        edit = {
            'version': 1,
            'target_id': revision['target_id'],
            'base_revision_id': revision['revision_id'],
            'before_hash': revision['source_hash'],
            'operation': 'replace_body_region',
            'start': region_start,
            'end': region_end,
            'replacement': 'Retain owner rules.\nCheck every subtotal.\n',
            'hypothesis': 'Count authorized rows.',
            'failure_signature': 'Omitted row.',
            'expected_behavior': 'Each row counted once.',
            'possible_regressions': ['Duplicate row.'],
            'evidence_refs': [],
            'angle': 'execution',
        }
        staged = authoring.stage(
            self.owner, EXPERIMENT, edit, event_key='preparation-manual-candidate'
        )
        return staged['candidate_id'], authority['authority_id']

    def test_binding_manual_arm_cannot_strand_incomplete_preparation(self):
        self.freeze()
        candidate_id, authority_id = self.stage_manual_candidate()
        # Writing the arm row straight into SQL is stopped by the trigger ...
        direct_row = (
            EXPERIMENT,
            self.owner.brain_id,
            candidate_id,
            authority_id,
            'f' * 64,
            '{}',
            time.time(),
        )
        with (
            self.store._Tx(self.store) as tx,
            self.assertRaisesRegex(sqlite3.IntegrityError, 'preparation_incomplete'),
        ):
            tx.execute(
                'INSERT INTO improvement_experiment_arms VALUES(?,?,1,?,?,1,?,?,?)', direct_row
            )
        # ... and so is the regular binding call.
        with self.assertRaisesRegex(ConflictError, 'preparation_incomplete'):
            self.plans.bind_arm(
                self.owner,
                EXPERIMENT,
                candidate_id,
                authority_id,
                expected_generation=2,
                event_key='bind-arm-before-preparation-complete',
            )
        self.assertEqual(self.current_phase(), 'preparing')

    def test_unfinished_baseline_cannot_be_sealed_as_proposer_input(self):
        self.freeze()
        self.admit()
        with self.assertRaisesRegex(ConflictError, 'preparation_results_incomplete'):
            self.service().complete(
                self.owner,
                EXPERIMENT,
                expected_generation=2,
                event_key='complete-unfinished-preparation',
            )
        self.assertEqual(self.current_phase(), 'preparing')
        with self.database() as db:
            completions = row_count(db, 'improvement_events', "operation='preparation_complete'")
            self.assertEqual(completions, 0)


if __name__ == '__main__':
    unittest.main()
