"""Global case aliases from the real store cannot reach a current effective-view tuning path."""

from _paths import ROOT, SERVER  # noqa: F401

import json
import unittest
from contextlib import closing
from unittest.mock import patch

from improvement_cases import CaseStore
import test_improvement_view_sources as sources
import test_improvement_view_reservations as reservations


class ViewHoldoutTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    request = reservations.ViewReservationTests.request
    load = reservations.ViewReservationTests.load
    bound = reservations.ViewReservationTests.bound
    live_request = reservations.ViewReservationTests.live_request

    def announce_alias(self, partition):
        with closing(self.assets.store._conn()) as conn:
            val = json.loads(
                conn.execute(
                    'SELECT definition_json FROM improvement_experiments WHERE id=? AND brain_id=?',
                    (self.comparison['experiment_id'], self.owner.brain_id),
                ).fetchone()[0]
            )
            sample = json.loads(
                conn.execute(
                    'SELECT case_json FROM improvement_cases WHERE case_set_id=? AND brain_id=? '
                    "AND split='tuning' ORDER BY id LIMIT 1",
                    (val['case_set_id'], self.owner.brain_id),
                ).fetchone()[0]
            )
        # Goes through the real owner API; a renamed identity/family still shares the true source
        # fingerprint. No future final Trial, claim or report is made up.
        return CaseStore(self.assets).put_case_set(
            self.owner,
            [
                {
                    'id': 'renamed-' + partition,
                    'family_key': 'renamed-family-' + partition,
                    'split': partition,
                    'task': 'Isolated owner-declared holdout alias.',
                    'snapshot_ids': sample['snapshot_ids'],
                    'answer': {'value': 'independent owner check'},
                    'evaluator_refs': [],
                }
            ],
            190,
            event_key='owner-declare-view-holdout-' + partition,
        )

    def block_lock_alias(self, partition):
        views = self.views_service()
        tallies, epoch = self.counts(), self.generation()
        self.announce_alias(partition)
        with (
            patch.object(
                self.assets.blobs,
                'read',
                side_effect=AssertionError('Holdout alias must reject before plaintext'),
            ),
            self.assertRaisesRegex(PermissionError, 'improver_holdout_alias'),
        ):
            self.freeze(views, key='deny-view-holdout-publication-' + partition)
        self.assertEqual(self.counts(), tallies)
        self.assertEqual(self.generation(), epoch)

    async def test_new_view_publication_rejects_global_qualification_alias_before_plaintext(self):
        self.block_lock_alias('qualification')

    async def test_new_view_publication_rejects_global_regression_alias_before_plaintext(self):
        self.block_lock_alias('regression')

    async def test_later_holdout_declaration_blocks_frozen_view_runtime_without_invalidating_cold_history(
        self,
    ):
        trials, meta_info = self.bound()
        req = self.live_request(meta_info)
        tallies = self.counts()
        past = self.host._views.read_existing(self.owner, self.comparison['id'])
        self.announce_alias('regression')
        with patch.object(
            self.assets.blobs, 'read', side_effect=AssertionError('Current alias guard is SQL only')
        ):
            with self.assertRaisesRegex(PermissionError, 'improver_holdout_alias'):
                self.host._views.load_current(self.owner, self.comparison['id'], 'baseline')
            with self.assertRaisesRegex(PermissionError, 'improver_holdout_alias'):
                trials.reserve(self.owner, req, event_key='deny-frozen-view-holdout-runtime')
            self.assertEqual(
                self.host._views.read_existing(self.owner, self.comparison['id']), past
            )
        self.assertEqual(self.counts(), tallies)


if __name__ == '__main__':
    unittest.main()
