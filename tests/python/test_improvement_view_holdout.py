"""Holdout aliases declared in the real case store keep the improver away from view tuning.

If the owner later files a qualification or regression case that shares a tuning case's source
fingerprint under a new name, no current effective view may use it, while history stays readable.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import json, unittest
from contextlib import closing
from unittest.mock import patch

# Mã server được kiểm
from improvement_cases import CaseStore

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_view_sources as sources
import test_improvement_view_reservations as reservations

HOLDOUT_ALIAS = 'improver_holdout_alias'


class ViewHoldoutTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    # The reservation tests call these helpers on `self` by name, so they are copied across
    # under exactly the same names.
    _donor = reservations.ViewReservationTests
    request = _donor.request
    load = _donor.load
    bound = _donor.bound
    live_request = _donor.live_request

    def _first_tuning_case(self):
        experiment_lookup = (
            'SELECT definition_json FROM improvement_experiments WHERE id=? AND brain_id=?'
        )
        tuning_lookup = (
            'SELECT case_json FROM improvement_cases WHERE case_set_id=? AND brain_id=? '
            "AND split='tuning' ORDER BY id LIMIT 1"
        )
        brain = self.owner.brain_id
        with closing(self.assets.store._conn()) as db:
            row = db.execute(experiment_lookup, (self.comparison['experiment_id'], brain))
            case_set_id = json.loads(row.fetchone()[0])['case_set_id']
            row = db.execute(tuning_lookup, (case_set_id, brain))
            return json.loads(row.fetchone()[0])

    def _declare_holdout_alias(self, split):
        """Store a renamed copy of a tuning case as a `split` case, using the owner API.

        Only the id and family change; the snapshots are the same ones, so the real source
        fingerprint matches the tuning case. Nothing about later trials, claims or reports
        is made up here.
        """
        copied_snapshots = self._first_tuning_case()['snapshot_ids']
        alias = {
            'id': f'renamed-{split}',
            'family_key': f'renamed-family-{split}',
            'split': split,
            'task': 'Isolated owner-declared holdout alias.',
            'snapshot_ids': copied_snapshots,
            'answer': {'value': 'independent owner check'},
            'evaluator_refs': [],
        }
        store = CaseStore(self.assets)
        return store.put_case_set(
            self.owner, [alias], 190, event_key=f'owner-declare-view-holdout-{split}'
        )

    def _forbid_decrypt(self, message):
        """Any blob read inside this block fails the test with ``message``."""
        return patch.object(self.assets.blobs, 'read', side_effect=AssertionError(message))

    def _assert_freeze_refused(self, split):
        service = self.views_service()
        snapshot = (self.counts(), self.generation())
        self._declare_holdout_alias(split)
        with (
            self._forbid_decrypt('Holdout alias must reject before plaintext'),
            self.assertRaisesRegex(PermissionError, HOLDOUT_ALIAS),
        ):
            self.freeze(service, key=f'deny-view-holdout-publication-{split}')
        self.assertEqual(self.counts(), snapshot[0])
        self.assertEqual(self.generation(), snapshot[1])

    async def test_new_view_publication_rejects_global_qualification_alias_before_plaintext(self):
        self._assert_freeze_refused('qualification')

    async def test_new_view_publication_rejects_global_regression_alias_before_plaintext(self):
        self._assert_freeze_refused('regression')

    async def test_later_holdout_declaration_blocks_frozen_view_runtime_without_invalidating_cold_history(
        self,
    ):
        bound_trials, bound_metadata = self.bound()
        reservation = self.live_request(bound_metadata)
        rows_at_start = self.counts()
        views = self.host._views
        comparison_id = self.comparison['id']
        cold_history = views.read_existing(self.owner, comparison_id)
        self._declare_holdout_alias('regression')
        # Spotting the alias needs only SQL metadata, so no blob may be decrypted here.
        with self._forbid_decrypt('Current alias guard is SQL only'):
            with self.assertRaisesRegex(PermissionError, HOLDOUT_ALIAS):
                views.load_current(self.owner, comparison_id, 'baseline')
            with self.assertRaisesRegex(PermissionError, HOLDOUT_ALIAS):
                bound_trials.reserve(
                    self.owner, reservation, event_key='deny-frozen-view-holdout-runtime'
                )
            self.assertEqual(views.read_existing(self.owner, comparison_id), cold_history)
        self.assertEqual(self.counts(), rows_at_start)


if __name__ == '__main__':
    unittest.main()
