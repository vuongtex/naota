"""Ownership guards for the view format, over genuine existing Trial and CallLedger history."""

from _paths import ROOT, SERVER  # noqa: F401

import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

import improvement_store as IM
from improvement_claude import ClaudeTrialAdapter
from improvement_experiment_admission import ExperimentAdmission
from improvement_experiment_protocol import matrix_cell
import test_improvement_view_sources as sources
import test_improvement_view_schema as schema_fixtures


class ViewIntakeLayoutTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    def baseline_cell(self):
        grid = json.loads(
            self.assets.blobs.read(self.owner.brain_id, self.comparison['matrix_blob_hash'])
        )
        return next(
            (position, matrix_cell(grid, position))
            for position in range(self.comparison['cell_count'])
            if matrix_cell(grid, position)['variant'] == 'baseline'
        )

    async def test_preparation_trial_cannot_be_linked_as_a_v4_view_trial(self):
        unit = self.views_service()
        meta_info = self.freeze(unit)
        slot, cell = self.baseline_cell()
        with closing(self.assets.store._conn()) as conn:
            self.assertIsNotNone(
                conn.execute(
                    "SELECT name FROM sqlite_master WHERE name='improvement_view_trial_links'"
                ).fetchone(),
                'Actual immutable view Trial link table is absent',
            )
            trial = dict(
                conn.execute(
                    'SELECT * FROM improvement_trials WHERE id=?', (self.admitted.trial_id,)
                ).fetchone()
            )
        self.assertEqual(json.loads(trial['request_json'])['version'], 3)
        record = {
            'comparison_id': self.comparison['id'],
            'brain_id': self.owner.brain_id,
            'experiment_id': self.comparison['experiment_id'],
            'cell_position': slot,
            'trial_id': trial['id'],
            'request_hash': trial['request_hash'],
            **cell,
            'view_id': meta_info['views']['baseline']['view_id'],
            'view_hash': meta_info['views']['baseline']['manifest_hash'],
            'binding_hash': meta_info['binding_hash'],
            'created_at': 1.0,
        }
        with (
            self.assertRaises(sqlite3.IntegrityError),
            self.assets.store._Tx(self.assets.store) as conn,
        ):
            schema_fixtures.ViewScopeTests.insert(conn, 'improvement_view_trial_links', record)

    async def test_bound_view_comparison_rejects_legacy_admission_before_plaintext_or_native(self):
        unit = self.views_service()
        self.freeze(unit)
        slot, _ = self.baseline_cell()
        tallies = self.counts()
        with (
            patch.object(
                self.assets.blobs,
                'read',
                side_effect=AssertionError('Legacy fallback cannot decrypt'),
            ),
            patch.object(
                ClaudeTrialAdapter,
                'verify',
                side_effect=AssertionError('Legacy fallback cannot probe native'),
            ),
            self.assertRaisesRegex(PermissionError, 'view_trial_version_required'),
        ):
            ExperimentAdmission(self.f.plans).admit(
                self.owner,
                self.comparison['experiment_id'],
                self.comparison['id'],
                slot,
                expected_generation=self.generation(),
                event_key='deny-legacy-after-bound-views',
            )
        self.assertEqual(self.counts(), tallies)

    async def test_actual_legacy_link_prevents_even_direct_sql_view_binding_atomically(self):
        slot, _ = self.baseline_cell()
        with patch.object(
            ClaudeTrialAdapter,
            'verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ):
            accepted = ExperimentAdmission(self.f.plans).admit(
                self.owner,
                self.comparison['experiment_id'],
                self.comparison['id'],
                slot,
                expected_generation=self.generation(),
                event_key='real-legacy-before-view-binding',
            )
        with closing(self.assets.store._conn()) as conn:
            self.assertIsNotNone(
                conn.execute(
                    'SELECT 1 FROM improvement_experiment_trial_links WHERE trial_id=?',
                    (accepted.trial_id,),
                ).fetchone()
            )
        tallies = self.counts()
        with (
            self.assertRaises(sqlite3.IntegrityError),
            self.assets.store._Tx(self.assets.store) as conn,
        ):
            for flavor in ('baseline', 'candidate'):
                schema_fixtures.ViewScopeTests.insert(
                    conn, 'improvement_effective_views', self.views[flavor]
                )
                schema_fixtures.ViewScopeTests.insert(
                    conn, 'improvement_effective_view_assets', self.view_assets[flavor]
                )
            schema_fixtures.ViewScopeTests.insert(
                conn, 'improvement_comparison_views', self.binding
            )
        self.assertEqual(self.counts(), tallies)


class LegacyFormatShapeTests(unittest.TestCase):
    def test_malformed_legacy_lineage_rejects_as_shape_before_sql_or_plaintext(self):
        from improvement_experiment_lineage import require_experiment_version

        with closing(sqlite3.connect(':memory:')) as conn:
            for lineage in (None, {}, False):
                val = {'version': 2, 'pins': {}, 'lineage': lineage}
                with self.subTest(lineage=lineage), self.assertRaises(ValueError):
                    require_experiment_version(conn, 'shape-only-brain', val)


if __name__ == '__main__':
    unittest.main()
