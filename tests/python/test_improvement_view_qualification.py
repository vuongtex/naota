"""Final qualification claims are refused by the owned qualifier itself, against real stores.

Every refusal must leave the claim tables untouched and must never decrypt private
plaintext; nothing here hand-builds an eligible selection.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import importlib, importlib.util, json, sqlite3, unittest
from contextlib import closing
from unittest.mock import patch

# Mã server được kiểm
from improvement_cases import CaseStore
from resonance_store import Principal

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_view_sources as sources
import test_improvement_view_qualification_schema as schema_fixtures

CLAIM_TABLES = (
    'improvement_qualification',
    'improvement_qualification_claims',
    'improvement_view_qualification_links',
)
QUALIFIER_MODULE = 'improvement_view_qualification'
QUALIFIER_MISSING = 'The concrete owned final qualifier is absent'


def load_qualifier_class():
    """The shipped ViewQualification class, or None while its module does not exist."""
    if not importlib.util.find_spec(QUALIFIER_MODULE):
        return None
    return getattr(importlib.import_module(QUALIFIER_MODULE), 'ViewQualification', None)


class OwnedQualifierConstructionTests(unittest.TestCase):
    def test_foreign_collaborators_are_rejected_at_construction(self):
        qualifier_class = load_qualifier_class()
        self.assertTrue(callable(qualifier_class), QUALIFIER_MISSING)
        self.assertRaisesRegex(
            TypeError,
            'concrete_same_store_qualification_required',
            qualifier_class,
            object(),
            object(),
        )


class ViewQualificationTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    _schema = schema_fixtures.ViewQualificationSchemaTests
    definition = _schema.definition
    unrelated_claim = _schema.unrelated_claim

    def reader(self):
        """A plain, auto-closed connection to the asset store."""
        return closing(self.assets.store._conn())

    def transaction(self):
        store = self.assets.store
        return store._Tx(store)

    def claim_row_counts(self):
        """Fixture counts followed by the size of each qualification claim table."""
        with self.reader() as db:
            per_table = tuple(
                db.execute('SELECT count(*) FROM ' + table).fetchone()[0] for table in CLAIM_TABLES
            )
        return self.counts() + per_table

    def build_qualifier(self):
        qualifier_class = load_qualifier_class()
        self.assertTrue(callable(qualifier_class), QUALIFIER_MISSING)
        frozen_views = self.views_service()
        self.freeze(frozen_views)
        return qualifier_class(self.f.plans, frozen_views)

    def forbid_blob_reads(self, reason):
        """Any plaintext read inside this block fails the test, citing ``reason``."""
        return patch.object(self.assets.blobs, 'read', side_effect=AssertionError(reason))

    def fetch_json(self, connection, sql, key):
        return json.loads(connection.execute(sql, (key,)).fetchone()[0])

    async def test_tuning_comparison_is_refused_before_any_private_read(self):
        qualifier = self.build_qualifier()
        rows_at_start = self.claim_row_counts()
        expected = self.generation()
        with self.transaction() as db:
            with (
                self.forbid_blob_reads('Tuning cannot read final authority'),
                self.assertRaisesRegex(PermissionError, 'view_final_comparison_required'),
            ):
                qualifier._reserve_in(
                    db, self.owner, self.comparison['id'], expected_generation=expected
                )
        self.assertEqual(self.claim_row_counts(), rows_at_start)

    async def test_unknown_or_ungranted_comparison_leaves_no_trace(self):
        qualifier = self.build_qualifier()
        rows_at_start = self.claim_row_counts()
        expected = self.generation()
        ungranted_brain = self.owner.brain_id + '-ungranted'
        outsider = Principal('owner', 'owner', ungranted_brain)
        for who, target in (
            (self.owner, 'missing-final-comparison'),
            (outsider, self.comparison['id']),
        ):
            with self.transaction() as db:
                with (
                    self.forbid_blob_reads('No scope may read plaintext'),
                    self.assertRaises(PermissionError),
                ):
                    qualifier._reserve_in(db, who, target, expected_generation=expected)
        self.assertEqual(self.claim_row_counts(), rows_at_start)

    async def test_reserving_needs_an_open_transaction_on_the_same_store(self):
        qualifier = self.build_qualifier()
        rows_at_start = self.claim_row_counts()

        def reserve_on(db):
            qualifier._reserve_in(
                db, self.owner, self.comparison['id'], expected_generation=self.generation()
            )

        with self.reader() as no_transaction:
            with (
                self.forbid_blob_reads('No transaction cannot decrypt'),
                self.assertRaisesRegex(ValueError, 'case_store_transaction_required'),
            ):
                reserve_on(no_transaction)
        with closing(sqlite3.connect(':memory:')) as unrelated_db:
            unrelated_db.execute('BEGIN')
            with (
                self.forbid_blob_reads('Foreign DB cannot decrypt'),
                self.assertRaisesRegex(ValueError, 'case_store_transaction_mismatch'),
            ):
                reserve_on(unrelated_db)
        self.assertEqual(self.claim_row_counts(), rows_at_start)

    async def test_consumed_qualification_cannot_return_disguised_as_a_regression_set(self):
        qualifier = self.build_qualifier()
        cases = CaseStore(self.assets)
        brain = self.owner.brain_id
        # A real regression set has to get through the alias check untouched.
        with self.reader() as db:
            qualifier._regression_aliases(db, brain, self.definition()['case_set_id'])
        spent = self.unrelated_claim()
        with self.reader() as db:
            spent_pins = self.fetch_json(
                db,
                'SELECT pins_json FROM improvement_qualification WHERE id=?',
                spent['reservation_id'],
            )
            spent_case = self.fetch_json(
                db,
                'SELECT case_json FROM improvement_cases WHERE case_set_id=?',
                spent['case_set_id'],
            )
        outcome = cases.consume_qualification(
            self.owner,
            spent['reservation_id'],
            spent_pins,
            event_key='consume-unrelated-qualification-for-regression-alias',
        )
        self.assertEqual(outcome['status'], 'consumed')
        relabelled_case = {
            'id': 'renamed-consumed-regression',
            'family_key': 'renamed-consumed-family',
            'split': 'regression',
            'task': 'Untrusted relabelled qualification input.',
            'snapshot_ids': spent_case['snapshot_ids'],
            'answer': {'value': 'technical'},
            'evaluator_refs': [],
        }
        disguised = cases.put_case_set(
            self.owner,
            [relabelled_case],
            177,
            event_key='declare-consumed-qualification-regression-alias',
        )
        with self.reader() as db:
            with (
                self.forbid_blob_reads('Regression alias checks are SQL only'),
                self.assertRaisesRegex(
                    PermissionError, 'view_final_regression_qualification_alias'
                ),
            ):
                qualifier._regression_aliases(db, brain, disguised['case_set_id'])


if __name__ == '__main__':
    unittest.main()
