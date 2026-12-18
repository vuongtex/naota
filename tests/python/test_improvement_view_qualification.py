"""Owned denials of the final claim over real stores; no invented eligible selection."""

from _paths import ROOT, SERVER  # noqa: F401

import importlib
import importlib.util
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from resonance_store import Principal
from improvement_cases import CaseStore
import test_improvement_view_sources as sources
import test_improvement_view_qualification_schema as schema_fixtures


def factory():
    if importlib.util.find_spec('improvement_view_qualification') is None:
        return None
    return getattr(
        importlib.import_module('improvement_view_qualification'), 'ViewQualification', None
    )


class SpecificQualifierTests(unittest.TestCase):
    def test_concrete_owned_qualifier_cannot_be_replaced_by_caller_objects(self):
        cls = factory()
        self.assertTrue(callable(cls), 'The concrete owned final qualifier is absent')
        with self.assertRaisesRegex(TypeError, 'concrete_same_store_qualification_required'):
            cls(object(), object())


class ViewQualificationTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    definition = schema_fixtures.ViewQualificationSchemaTests.definition
    unrelated_claim = schema_fixtures.ViewQualificationSchemaTests.unrelated_claim

    def tallies_with_assertions(self):
        with closing(self.assets.store._conn()) as conn:
            return self.counts() + tuple(
                conn.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                for table in (
                    'improvement_qualification',
                    'improvement_qualification_claims',
                    'improvement_view_qualification_links',
                )
            )

    def qualifier(self):
        cls = factory()
        self.assertTrue(callable(cls), 'The concrete owned final qualifier is absent')
        views = self.views_service()
        self.freeze(views)
        return cls(self.f.plans, views)

    async def test_real_tuning_comparison_cannot_claim_final_pool_before_private_read(self):
        unit = self.qualifier()
        tallies, epoch = self.tallies_with_assertions(), self.generation()
        with self.assets.store._Tx(self.assets.store) as conn:
            with (
                patch.object(
                    self.assets.blobs,
                    'read',
                    side_effect=AssertionError('Tuning cannot read final authority'),
                ),
                self.assertRaisesRegex(PermissionError, 'view_final_comparison_required'),
            ):
                unit._reserve_in(conn, self.owner, self.comparison['id'], expected_generation=epoch)
        self.assertEqual(self.tallies_with_assertions(), tallies)

    async def test_missing_or_foreign_comparison_has_no_claim_or_plaintext_side_effect(self):
        unit = self.qualifier()
        tallies, epoch = self.tallies_with_assertions(), self.generation()
        other = Principal('owner', 'owner', self.owner.brain_id + '-ungranted')
        for principal, ident in (
            (self.owner, 'missing-final-comparison'),
            (other, self.comparison['id']),
        ):
            with self.assets.store._Tx(self.assets.store) as conn:
                with (
                    patch.object(
                        self.assets.blobs,
                        'read',
                        side_effect=AssertionError('No scope may read plaintext'),
                    ),
                    self.assertRaises(PermissionError),
                ):
                    unit._reserve_in(conn, principal, ident, expected_generation=epoch)
        self.assertEqual(self.tallies_with_assertions(), tallies)

    async def test_reservation_composition_requires_existing_exact_store_transaction(self):
        unit = self.qualifier()
        tallies = self.tallies_with_assertions()
        with closing(self.assets.store._conn()) as conn:
            with (
                patch.object(
                    self.assets.blobs,
                    'read',
                    side_effect=AssertionError('No transaction cannot decrypt'),
                ),
                self.assertRaisesRegex(ValueError, 'case_store_transaction_required'),
            ):
                unit._reserve_in(
                    conn,
                    self.owner,
                    self.comparison['id'],
                    expected_generation=self.generation(),
                )
        with closing(sqlite3.connect(':memory:')) as foreign:
            foreign.execute('BEGIN')
            with (
                patch.object(
                    self.assets.blobs,
                    'read',
                    side_effect=AssertionError('Foreign DB cannot decrypt'),
                ),
                self.assertRaisesRegex(ValueError, 'case_store_transaction_mismatch'),
            ):
                unit._reserve_in(
                    foreign,
                    self.owner,
                    self.comparison['id'],
                    expected_generation=self.generation(),
                )
        self.assertEqual(self.tallies_with_assertions(), tallies)

    async def test_consumed_qualification_cannot_be_relabelled_as_regression_while_real_regression_remains_allowed(
        self,
    ):
        unit, samples = self.qualifier(), CaseStore(self.assets)
        with closing(self.assets.store._conn()) as conn:
            unit._regression_aliases(conn, self.owner.brain_id, self.definition()['case_set_id'])
        assertion = self.unrelated_claim()
        with closing(self.assets.store._conn()) as conn:
            anchors = json.loads(
                conn.execute(
                    'SELECT pins_json FROM improvement_qualification WHERE id=?',
                    (assertion['reservation_id'],),
                ).fetchone()[0]
            )
            sample = json.loads(
                conn.execute(
                    'SELECT case_json FROM improvement_cases WHERE case_set_id=?',
                    (assertion['case_set_id'],),
                ).fetchone()[0]
            )
        consumed = samples.consume_qualification(
            self.owner,
            assertion['reservation_id'],
            anchors,
            event_key='consume-unrelated-qualification-for-regression-alias',
        )
        self.assertEqual(consumed['status'], 'consumed')
        alias = samples.put_case_set(
            self.owner,
            [
                {
                    'id': 'renamed-consumed-regression',
                    'family_key': 'renamed-consumed-family',
                    'split': 'regression',
                    'task': 'Untrusted relabelled qualification input.',
                    'snapshot_ids': sample['snapshot_ids'],
                    'answer': {'value': 'technical'},
                    'evaluator_refs': [],
                }
            ],
            177,
            event_key='declare-consumed-qualification-regression-alias',
        )
        with closing(self.assets.store._conn()) as conn:
            with (
                patch.object(
                    self.assets.blobs,
                    'read',
                    side_effect=AssertionError('Regression alias checks are SQL only'),
                ),
                self.assertRaisesRegex(
                    PermissionError, 'view_final_regression_qualification_alias'
                ),
            ):
                unit._regression_aliases(conn, self.owner.brain_id, alias['case_set_id'])


if __name__ == '__main__':
    unittest.main()
