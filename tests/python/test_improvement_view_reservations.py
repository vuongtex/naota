"""Real v4 view reservations written into the existing ledger, with no native query gate.

`bound`, `live_request`, `request` and `load` are borrowed by the holdout, lifecycle,
materialization and report tests, so they only lean on SourceFixture members.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import time, unittest
from contextlib import closing
from unittest.mock import patch

# Mã server được kiểm
import improvement_store as IM
from improvement_trial_views import read_trial
from improvement_trials import TrialStore

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_view_sources as sources
import test_improvement_view_lineage as lineage_fixtures

# Every server module a reachable v4 view trial runs through; the native profile must hash them.
V4_VIEW_MODULES = {
    'improvement_trials.py',
    'improvement_trial_host.py',
    'improvement_views.py',
    'improvement_view_sources.py',
    'improvement_view_history.py',
    'improvement_view_lineage.py',
    'improvement_view_trial_protocol.py',
    'improvement_view_protocol.py',
    'improvement_comparison_schedule.py',
    'improvement_view_admission.py',
    'improvement_view_materialization.py',
}


class ViewReservationTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    _lineage = lineage_fixtures.ViewLineageTests
    request = _lineage.request
    load = _lineage.load

    def bound(self):
        """Freeze a view service and wire it into the trial store and the host."""
        view_service = self.views_service()
        frozen = self.freeze(view_service)
        trial_store = self.f.plans.admission.trials
        trial_store.bind_views(view_service)
        self.host.bind_views(view_service)
        return trial_store, frozen

    def live_request(self, metadata, position=0):
        two_minutes_out = time.time() + 120
        return {**self.request(metadata, position), 'deadline_at': two_minutes_out}

    def blob_reads_fail(self, reason):
        return patch.object(self.assets.blobs, 'read', side_effect=AssertionError(reason))

    def first_row(self, sql, params=()):
        """Run one query on a short-lived store connection and return its first row."""
        with closing(self.assets.store._conn()) as db:
            return db.execute(sql, params).fetchone()

    def row_count(self, table):
        return self.first_row('SELECT count(*) FROM ' + table)[0]

    def append_to_skill(self, note):
        """Simulate the owner editing the protected skill file mid-flight."""
        skill_file = self.f.f.f.skill
        skill_file.write_bytes(skill_file.read_bytes() + note)

    def call_for_trial(self, trial_id):
        return self.first_row(
            'SELECT c.* FROM agent_calls c JOIN improvement_trial_attempts a ON a.call_id=c.id '
            'WHERE a.trial_id=? AND a.brain_id=?',
            (trial_id, self.owner.brain_id),
        )

    def assert_cold_read_shows_view(self, trial_id, view):
        stored = read_trial(self.assets, self.owner, trial_id)
        self.assertEqual(stored['effective_view'], view)

    async def test_v4_pair_reserves_calls_and_links_then_replays_cold(self):
        store, frozen = self.bound()
        ledger_at_start = self.counts()[-1]
        made = []
        for cell in range(2):
            cell_request = self.live_request(frozen, cell)
            key = f'view-reserve-real-cell-{cell}'
            row = store.reserve(self.owner, cell_request, event_key=key)
            made.append((cell_request, key, row))
            trial_id = row['trial_id']
            self.assertEqual(row['request'], cell_request)
            self.assertEqual(store.reserve(self.owner, cell_request, event_key=key), row)
            link = self.load(cell_request, require_link=True, trial_id=trial_id)
            self.assertEqual(link['cell']['variant'], cell_request['variant'])
            ledger_call = self.call_for_trial(trial_id)
            self.assertEqual(ledger_call['purpose'], 'improve_probe')
            self.assertIsNone(ledger_call['engine_at'])
            with self.blob_reads_fail('Cold metadata cannot decrypt'):
                self.assert_cold_read_shows_view(trial_id, cell_request['view'])
        self.assertEqual(self.row_count('improvement_view_trial_links'), 2)
        self.assertEqual(self.row_count('improvement_experiment_trial_links'), 0)
        self.assertEqual(self.counts()[-1], ledger_at_start + 2)

        # With the grant revoked and the policy off, replaying hands back the stored rows.
        self.host.revoke(
            self.owner,
            self.comparison['experiment_id'],
            expected_generation=1,
            event_key='view-reserve-pair-revoke',
        )
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='view-reserve-pair-policy-off'
        )
        with self.blob_reads_fail('Historical replay cannot decrypt'):
            for cell_request, key, row in made:
                self.assertEqual(store.reserve(self.owner, cell_request, event_key=key), row)
                self.assert_cold_read_shows_view(row['trial_id'], cell_request['view'])

    async def test_store_without_bound_views_refuses_before_plaintext(self):
        frozen = self.freeze(self.views_service())
        request = self.live_request(frozen)
        before = self.counts()
        with (
            self.blob_reads_fail('Missing concrete resolver cannot decrypt'),
            self.assertRaisesRegex(PermissionError, 'view_resolver_unavailable'),
        ):
            TrialStore(self.assets).reserve(
                self.owner, request, event_key='deny-unbound-view-reservation'
            )
        self.assertEqual(self.counts(), before)

    async def test_skill_edit_during_ledger_reserve_rolls_everything_back(self):
        trial_store, frozen = self.bound()
        request = self.live_request(frozen)
        before = self.counts()
        original_reserve = trial_store.ledger.reserve

        def reserve_then_edit(*args, **kwargs):
            outcome = original_reserve(*args, **kwargs)
            self.append_to_skill(b'\nUnreviewed owner edit during reservation.\n')
            return outcome

        with (
            patch.object(trial_store.ledger, 'reserve', side_effect=reserve_then_edit),
            self.assertRaises((IM.ConflictError, PermissionError)),
        ):
            trial_store.reserve(
                self.owner, request, event_key='deny-view-drift-during-ledger-reserve'
            )
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.row_count('improvement_view_trial_links'), 0)

    async def test_materializing_with_a_changed_context_is_refused_before_plaintext(self):
        trial_store, frozen = self.bound()
        request = self.live_request(frozen)
        reserved = trial_store.reserve(
            self.owner, request, event_key='view-reserve-materialization-closed'
        )
        claimed = trial_store.claim(
            self.owner, reserved['trial_id'], expected_generation=reserved['generation']
        )
        real_context = self.host.context_loader(self.owner, request)
        with (
            self.blob_reads_fail('Wrong context cannot decrypt'),
            self.assertRaisesRegex(IM.ConflictError, 'trial_context_drift'),
        ):
            trial_store.materialize(
                self.owner,
                reserved['trial_id'],
                expected_generation=claimed['generation'],
                lease_token=claimed['lease_token'],
                baseline_context=real_context | {'content': 'Wrong context'},
            )
        attempt_row = self.first_row(
            'SELECT * FROM improvement_trial_attempts WHERE trial_id=?', (reserved['trial_id'],)
        )
        self.assertIsNone(attempt_row['engine_at'])
        self.assertIsNone(attempt_row['workspace_json'])

    async def test_tampered_view_hash_is_refused_before_plaintext_or_call(self):
        trial_store, frozen = self.bound()
        request = self.live_request(frozen)
        before = self.counts()
        request['view']['view_hash'] = '0' * 64
        with (
            self.blob_reads_fail('Wrong descriptor cannot decrypt'),
            self.assertRaisesRegex(IM.ConflictError, 'comparison_view_request_changed'),
        ):
            trial_store.reserve(
                self.owner, request, event_key='deny-wrong-descriptor-before-private-read'
            )
        self.assertEqual(self.counts(), before)

    async def test_skill_edit_after_history_proof_is_refused_before_reserving(self):
        import improvement_view_lineage as lineage

        trial_store, frozen = self.bound()
        request = self.live_request(frozen)
        before = self.counts()
        original_load = lineage.load_view_lineage

        def load_then_edit(*args, **kwargs):
            outcome = original_load(*args, **kwargs)
            self.append_to_skill(b'\nOwner edit after actual history read.\n')
            return outcome

        with (
            patch.object(lineage, 'load_view_lineage', side_effect=load_then_edit),
            self.assertRaises((IM.ConflictError, PermissionError)),
        ):
            trial_store.reserve(self.owner, request, event_key='deny-view-edit-after-history-proof')
        self.assertEqual(self.counts(), before)


class NativeFootprintTests(unittest.TestCase):
    def test_registration_for_cli_308_does_not_cover_the_current_v4_profile(self):
        from improvement_claude import PROFILE_SOURCES, PROFILE_VERSION, profile_hash
        from improvement_native_qualifications import profile_qualification

        registered_pin = {
            'cli_version': '2.1.308',
            'cli_hash': 'c9796ba22a9221586b36371b36f5b66198d66eb4badf6a4cf4a5f7b07becea53',
            'sdk_version': '0.2.116',
            'profile_version': PROFILE_VERSION,
            'profile_hash': '9dcf718470e70957d07454bb8b50fbde79575a3b23d8c06e24cc9b749051116b',
        }
        current_pin = registered_pin | {'profile_hash': profile_hash()}
        self.assertIsNotNone(profile_qualification(registered_pin, 'win32'))
        self.assertNotEqual(profile_hash(), registered_pin['profile_hash'])
        self.assertIsNone(profile_qualification(current_pin, 'win32'))
        self.assertTrue(V4_VIEW_MODULES <= set(PROFILE_SOURCES))


if __name__ == '__main__':
    unittest.main()
