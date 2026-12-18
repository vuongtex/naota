"""The owner trial status shows stored evidence and never refreshes ambient usage."""

from _paths import ROOT, SERVER  # noqa: F401

import importlib.util
import hashlib
import json
import unittest
from unittest.mock import patch

import test_improvement_trial_results as fixtures
import improvement_store as IM
from resonance_store import Principal

if importlib.util.find_spec('improvement_trial_views'):
    import improvement_trial_views as views
else:
    views = None


class TrialViewTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(views, 'Cold safe trial views are missing')
        self.f = fixtures.TrialResultTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.owner = self.f.f.owner
        self.assets = self.f.f.assets

    def test_reserved_status_has_actual_ledger_and_unknown_usage_without_sources(self):
        trial = self.f.f.reserve()
        shim = IM.read_existing(self.assets.store.path, self.assets.blobs)
        with (
            patch('improvement_usage.trial_usage', side_effect=AssertionError('No usage refresh')),
            patch(
                'usage_index.improvement_events', side_effect=AssertionError('No index ingestion')
            ),
        ):
            outcome = views.read_trial(shim, self.owner, trial['trial_id'])
        self.assertEqual(outcome['status'], 'reserved')
        self.assertEqual(outcome['attempts'][0]['call_id'], trial['attempts'][0]['call_id'])
        self.assertIsNone(outcome['attempts'][0]['engine_at'])
        self.assertIsNone(outcome['usage']['requests'])
        self.assertIsNone(outcome['usage']['tokens_in'])
        self.assertEqual(outcome['usage']['origin'], 'unavailable')
        self.assertIsNone(outcome['evaluation'])
        flattened = json.dumps(outcome)
        for barred in (
            'cli_path',
            'synthetic-unused-cli',
            'private-answer',
            'source_ref',
            'deadline_at',
        ):
            self.assertNotIn(barred, flattened)

    def test_terminal_product_and_execution_verdicts_remain_distinct(self):
        trial, token, plain = self.f.staged()
        self.f.finish(trial, token)
        shim = IM.read_existing(self.assets.store.path, self.assets.blobs)
        with patch('improvement_usage.trial_usage', side_effect=AssertionError('No live refresh')):
            outcome = views.read_trial(shim, self.owner, trial['trial_id'])
        summary = self.f.results.read(self.owner, trial['trial_id'], 1)
        self.assertEqual(outcome['status'], 'completed')
        self.assertEqual(outcome['verdict'], summary['verdict'])
        self.assertEqual(outcome['evaluation']['verdict'], summary['evaluation']['verdict'])
        self.assertEqual(
            outcome['execution_checks'],
            [{key: row[key] for key in ('id', 'verdict')} for row in summary['mandatory']],
        )
        self.assertEqual(outcome['usage']['origin'], 'stored_result')
        self.assertEqual(outcome['usage']['coverage']['status'], 'partial')
        self.assertIsNone(outcome['usage']['requests'])
        flattened = json.dumps(outcome)
        for barred in (
            'private-answer',
            'output_manifest',
            'live_guard',
            'capability_hash',
            'evidence',
        ):
            self.assertNotIn(barred, flattened)

    def test_foreign_and_non_owner_status_are_denied(self):
        trial = self.f.f.reserve()
        for principal in (self.f.f.other, Principal('agent', 'agent', self.owner.brain_id)):
            with self.subTest(principal=principal), self.assertRaises(PermissionError):
                views.read_trial(self.assets, principal, trial['trial_id'])

    def test_corrupt_result_is_unavailable_instead_of_hidden_as_no_result(self):
        trial, token, _ = self.f.staged()
        self.f.finish(trial, token)
        with patch.object(self.assets.blobs, 'read', return_value=b'corrupted'):
            with self.assertRaises((IM.AssetUnavailable, ValueError)):
                views.read_trial(self.assets, self.owner, trial['trial_id'])

    def test_private_checker_details_are_dropped_and_known_usage_zero_is_preserved(self):
        trial, token, _ = self.f.staged(supported=True)
        assess = fixtures.EVAL.evaluate_trial
        confidential = 'Private expected result and owner-only checker explanation'

        def hidden_details(*pos_args, **kw_args):
            outcome = assess(*pos_args, **kw_args)
            outcome['criteria'][-1].update(reason=confidential, evidence={'expected': confidential})
            return outcome

        self.f.usage.update(
            tokens_in=0,
            tokens_out=19,
            requests=1,
            money={
                'currency': 'USD',
                'reported_usd': None,
                'estimated_usd': None,
                'subscription_equivalent_usd': 0.12,
            },
        )
        with patch.object(fixtures.EVAL, 'evaluate_trial', hidden_details):
            self.f.finish(trial, token)
        self.assertIn(
            confidential, json.dumps(self.f.results.read(self.owner, trial['trial_id'], 1))
        )
        shim = IM.read_existing(self.assets.store.path, self.assets.blobs)

        def files():
            return {
                p: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.f.f.root.rglob('*')
                if p.is_file()
            }

        prior = files()
        outcome = views.read_trial(shim, self.owner, trial['trial_id'])
        after = files()
        self.assertEqual(set(prior), set(after))
        self.assertEqual(
            {p: h for p, h in prior.items() if not p.name.endswith('-shm')},
            {p: h for p, h in after.items() if not p.name.endswith('-shm')},
        )
        self.assertNotIn(confidential, json.dumps(outcome))
        self.assertEqual(outcome['usage']['tokens_in'], 0)
        self.assertEqual(outcome['usage']['tokens_out'], 19)
        self.assertEqual(outcome['usage']['requests'], 1)
        self.assertEqual(outcome['usage']['money']['subscription_equivalent_usd'], 0.12)
        self.assertIsNone(outcome['usage']['money']['reported_usd'])

    def test_broken_existing_result_pointer_is_not_reported_as_unknown_without_a_result(self):
        trial, token, _ = self.f.staged()
        self.f.finish(trial, token)
        with self.assets.store._conn() as conn:
            cursor = json.loads(
                conn.execute('SELECT result_json FROM improvement_trial_attempts').fetchone()[0]
            )
            cursor['result_id'] = 'missing-result'
            conn.execute(
                'UPDATE improvement_trial_attempts SET result_json=?', (json.dumps(cursor),)
            )
        with self.assertRaises(PermissionError):
            views.read_trial(self.assets, self.owner, trial['trial_id'])

    def test_captured_pointer_must_match_both_immutable_result_hash_and_blob_reference(self):
        trial, token, _ = self.f.staged()
        self.f.finish(trial, token)
        with self.assets.store._conn() as conn:
            cursor = json.loads(
                conn.execute('SELECT result_json FROM improvement_trial_attempts').fetchone()[0]
            )
            cursor['blob_hash'] = 'f' * 64
            conn.execute(
                'UPDATE improvement_trial_attempts SET result_json=?', (json.dumps(cursor),)
            )
        shim = IM.read_existing(self.assets.store.path, self.assets.blobs)
        with self.assertRaises(IM.AssetUnavailable):
            views.read_trial(shim, self.owner, trial['trial_id'])


if __name__ == '__main__':
    unittest.main()
