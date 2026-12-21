"""Staging owner skill proposals against the real skill file, its file mode, the encrypted blob
store and the M1 context grant.

This class is reused as a scaffold: other test files construct SkillCandidateTests themselves and
read its attributes (f, service, owner, raw, start, end, records) and its helpers (patch, stage,
region). Those names are therefore fixed.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import json
import stat
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from unittest.mock import patch

import improvement_assets as IA
import improvement_store as IM
from improvement_blobs import AssetUnavailable
from improvement_candidate_records import CandidateRecords
import test_improvement_host_snapshots as host_fixture

try:
    from improvement_skill_candidates import SkillCandidates
except ModuleNotFoundError:
    SkillCandidates = None

EXPERIMENT = 'experiment-owner'
NEW_RULE = b'Owner added a new rule.\n'
# Text of the default proposal. The key order is the one the service has always been given.
PROPOSAL_TEXT = {
    'replacement': 'Retain owner rules.\nCheck every subtotal.\n',
    'hypothesis': 'Checking subtotals catches omitted rows.',
    'failure_signature': 'Missing row in total.',
    'expected_behavior': 'All authorized rows counted exactly once.',
    'possible_regressions': ['Duplicate subtotal.'],
    'evidence_refs': [],
    'angle': 'execution',
}
STAGE_REJECTIONS = (ValueError, PermissionError, IM.ConflictError)
SOURCE_REJECTIONS = (IA.SourceError, PermissionError, IM.ConflictError)
MODE_REJECTIONS = (IM.ConflictError, PermissionError, IA.SourceError)


def run_once_after(original, extra):
    """Return a stand-in for original that calls extra() a single time, after its first result."""
    pending = [extra]

    def stand_in(*args):
        value = original(*args)
        while pending:
            pending.pop()()
        return value

    return stand_in


class SkillCandidateTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(SkillCandidates, 'Owner skill candidate staging is absent')
        base = host_fixture.HostSnapshotTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.f = base
        self.owner = base.owner
        self.raw = base.skill.read_bytes()
        self.start = self.raw.index(b'Retain owner rules.')
        self.end = len(self.raw)
        self.service = SkillCandidates(base.assets, pack_state_dir=base.root / 'packs')
        self.records = CandidateRecords(base.assets)
        self.original_targets = base.assets.targets(self.owner)
        self.original_revisions = base.assets.revisions(self.owner, base.target['target_id'])
        self.addCleanup(self.assert_staging_left_no_trace)

    def assert_staging_left_no_trace(self):
        """Checked after each test: targets, revisions, agent calls and trials are untouched."""
        base = self.f
        self.assertEqual(base.assets.targets(self.owner), self.original_targets)
        current_revisions = base.assets.revisions(self.owner, base.target['target_id'])
        self.assertEqual(current_revisions, self.original_revisions)
        self.assertEqual(base.count('agent_calls'), 0)
        self.assertEqual(base.count('improvement_trials'), 0)
        self.assertFalse((base.brain / '.claude').exists())

    def patch(self, **overrides):
        target = self.f.target
        proposal = dict(
            version=1,
            target_id=target['target_id'],
            base_revision_id=target['revision_id'],
            before_hash=hashlib.sha256(self.raw).hexdigest(),
            operation='replace_body_region',
            start=self.start,
            end=self.end,
        )
        return {**proposal, **copy.deepcopy(PROPOSAL_TEXT), **overrides}

    def stage(self, key='owner-stage-candidate', **overrides):
        proposal = self.patch(**overrides)
        return self.service.stage(self.owner, EXPERIMENT, proposal, event_key=key)

    def region(self, key='owner-declare-region'):
        return self.service.declare_region(
            self.owner,
            EXPERIMENT,
            self.f.target['revision_id'],
            self.start,
            self.end,
            expected_target_generation=1,
            event_key=key,
        )

    def exact_diff_options(self, staged, event_key):
        return {
            'expected_generation': 1,
            'before_hash': staged['base_hash'],
            'after_hash': staged['content_hash'],
            'event_key': event_key,
        }

    def approve_exact_diff(self, staged, event_key, owner=None):
        return self.service.authorize_diff(
            owner or self.owner,
            staged['candidate_id'],
            **self.exact_diff_options(staged, event_key),
        )

    def edit_authority_of(self, staged):
        return self.records.get(self.owner, staged['candidate_id'])['edit_authority']

    def staged_list(self):
        return self.records.list(self.owner, EXPERIMENT)

    def read_blob(self, digest):
        return self.f.blobs.read(self.owner.brain_id, digest)

    def provenance_of(self, staged):
        return json.loads(self.read_blob(staged['provenance_hash']))

    def revoke_context(self, event_key):
        self.f.host.revoke(self.owner, EXPERIMENT, expected_generation=1, event_key=event_key)

    def revoke_authority(self, authority_id, event_key):
        self.records.revoke_authority(
            self.owner, authority_id, expected_generation=1, event_key=event_key
        )

    def remove_write_bit_later(self):
        """Give back a callable that drops the owner write bit; the old mode returns at cleanup."""
        skill = self.f.skill
        mode_before = skill.stat().st_mode
        self.addCleanup(skill.chmod, mode_before)
        return lambda: skill.chmod(mode_before & ~stat.S_IWUSR)

    @contextmanager
    def skill_folder_moved_to(self, hidden_folder):
        live_folder = self.f.skill.parent
        hidden_folder.parent.mkdir()
        live_folder.rename(hidden_folder)
        try:
            yield
        finally:
            hidden_folder.rename(live_folder)

    def test_without_an_ownership_map_only_the_diff_is_staged_with_owner_provenance(self):
        staged = self.stage()
        self.assertIsNone(staged['edit_authority'])
        self.assertEqual(staged['semantic_status'], 'unreviewed')
        self.assertFalse(staged['keep_base'])
        self.assertEqual(self.f.skill.read_bytes(), self.raw)
        self.assertEqual(len(self.staged_list()), 1)
        new_body = self.patch()['replacement'].encode()
        self.assertEqual(self.read_blob(staged['content_hash']), self.raw[: self.start] + new_body)
        origin = self.provenance_of(staged)
        context_id = self.f.binding['context_id']
        self.assertEqual(origin['context_id'], context_id)
        seen = self.service.observe(self.owner, self.original_targets[0])[0]
        self.assertEqual(origin['source_authority_hash'], seen['source_authority_hash'])
        self.assertEqual(origin['semantic_status'], 'unreviewed')
        lookup = 'SELECT result_json FROM improvement_events WHERE brain_id=? AND event_key=?'
        with closing(self.f.database._conn()) as history:
            owner_event = history.execute(
                lookup, (self.owner.brain_id, origin['owner_request_event'])
            ).fetchone()
            self.assertEqual(json.loads(owner_event[0])['context_id'], context_id)
        self.assertNotIn('Retain owner', json.dumps(staged))
        sealed = (self.f.root / 'assets').rglob('*.enc')
        self.assertTrue(all(path.read_bytes().startswith(b'enc:') for path in sealed))

    def test_a_declared_region_and_an_exact_diff_only_grant_edit_authority(self):
        declared = self.region()
        staged = self.stage()
        grant = staged['edit_authority']
        self.assertEqual(grant['authority_id'], declared['authority_id'])
        self.assertEqual(grant['kind'], 'editable_region')
        decision = self.approve_exact_diff(staged, 'owner-authorize-exact-diff')
        self.assertEqual(decision['kind'], 'exact_diff')
        self.assertEqual(decision['status'], 'active')
        record = self.records.get(self.owner, staged['candidate_id'])
        self.assertEqual(record['semantic_status'], 'unreviewed')

    def test_replayed_event_reads_nothing_and_keeps_revoked_grants_revoked(self):
        declared = self.region()
        staged = self.stage()
        self.revoke_authority(declared['authority_id'], 'owner-revoke-region')
        self.revoke_context('owner-revoke-context')
        self.f.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='owner-switch-off'
        )
        no_recapture = AssertionError('Historical replay cannot recapture')
        with patch.object(IA, 'capture_source', side_effect=no_recapture):
            self.assertEqual(self.stage(), staged)
            self.assertEqual(self.region(), declared)
        record = self.records.get(self.owner, staged['candidate_id'])
        self.assertEqual(record['edit_authority']['status'], 'revoked')
        self.assertEqual(record['context_grant']['status'], 'revoked')
        self.assertRaises(PermissionError, self.stage, 'new-event-after-off')

    def test_wrong_hash_old_generation_or_other_brain_cannot_approve_a_diff(self):
        staged = self.stage()
        valid = self.exact_diff_options(staged, 'invalid-exact-decision')
        candidate_id = staged['candidate_id']
        for bad_field in (
            {'expected_generation': True},
            {'expected_generation': 2},
            {'after_hash': 'a' * 64},
            {'before_hash': 'b' * 64},
        ):
            with self.subTest(change=bad_field):
                self.assertRaises(
                    (ValueError, IM.ConflictError),
                    self.service.authorize_diff,
                    self.owner,
                    candidate_id,
                    **{**valid, **bad_field},
                )
        self.assertRaises(
            PermissionError, self.service.authorize_diff, self.f.other, candidate_id, **valid
        )
        self.assertIsNone(self.edit_authority_of(staged))

    def test_unchanged_region_is_marked_keep_base_and_replay_must_match_exactly(self):
        same_text = self.raw[self.start : self.end].decode()
        staged = self.stage(replacement=same_text)
        self.assertTrue(staged['keep_base'])
        self.assertEqual(staged['content_hash'], staged['base_hash'])
        self.assertEqual(self.stage(replacement=same_text), staged)
        self.assertRaises(IM.ConflictError, self.stage, replacement='Different request.')

    def test_owner_edit_while_blobs_are_written_drops_the_whole_candidate(self):
        event_count = self.f.count('improvement_events')
        owner_version = self.raw + NEW_RULE
        writer = run_once_after(self.f.blobs.write, lambda: self.f.skill.write_bytes(owner_version))
        with patch.object(self.f.blobs, 'write', side_effect=writer):
            self.assertRaises((IM.ConflictError, IA.SourceError), self.stage)
        self.assertEqual(self.staged_list(), [])
        self.assertEqual(self.f.count('improvement_events'), event_count)
        self.assertEqual(self.f.skill.read_bytes(), owner_version)

    def test_permission_change_while_blobs_are_written_drops_the_candidate(self):
        writer = run_once_after(self.f.blobs.write, self.remove_write_bit_later())
        with patch.object(self.f.blobs, 'write', side_effect=writer):
            self.assertRaises(MODE_REJECTIONS, self.stage)
        self.assertEqual(self.staged_list(), [])

    def test_two_racers_for_the_last_two_slots_leave_exactly_one_winner(self):
        self.stage()
        start_line = threading.Barrier(2)

        def race(row):
            start_line.wait()
            try:
                return self.stage(
                    f'parallel-candidate-{row}',
                    replacement=f'Retain owner rules.\nCheck row {row}.\n',
                )
            except IM.ConflictError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            winners = [result for result in pool.map(race, (2, 3)) if result is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual([entry['ordinal'] for entry in self.staged_list()], [1, 2])
        self.assertEqual(self.f.count('improvement_skill_candidates'), 2)

    def test_secret_bad_evidence_or_header_edits_are_refused_without_events(self):
        event_count = self.f.count('improvement_events')
        header = self.raw.index(b'description')
        forbidden = [
            {'replacement': 'api_key=sk-' + 'a' * 40},
            {'evidence_refs': [{'kind': 'owner_request', 'id': 'snapshot-test-context'}]},
            {'evidence_refs': [{'kind': 'tuning_trial', 'id': 'missing-trial'}]},
            {'start': header, 'end': header + 4},
            {'replacement': 'Run scripts/ungranted.py'},
            {'target_id': 'unknown-target'},
        ]
        for index, change in enumerate(forbidden):
            with self.subTest(change=list(change)):
                self.assertRaises(STAGE_REJECTIONS, self.stage, f'invalid-stage-{index}', **change)
        self.assertEqual(self.f.count('improvement_events'), event_count)
        self.assertEqual(self.staged_list(), [])

    def test_disabled_or_swapped_skill_file_never_backs_a_candidate(self):
        skill = self.f.skill
        with self.skill_folder_moved_to(skill.parent.parent / '.disabled' / 'report'):
            self.assertRaises(SOURCE_REJECTIONS, self.stage)
        # Identical bytes in a brand new file: the identity differs, so no authority is inherited.
        skill.rename(skill.with_name('old.txt'))
        skill.write_bytes(self.raw)
        self.assertRaises(SOURCE_REJECTIONS, self.stage, 'stage-replaced-same-bytes')

    def test_exact_diff_approval_fails_once_the_file_mode_changed(self):
        staged = self.stage()
        self.remove_write_bit_later()()
        self.assertRaises(
            MODE_REJECTIONS, self.approve_exact_diff, staged, 'authorize-after-mode-change'
        )
        self.assertIsNone(self.edit_authority_of(staged))

    def test_broken_provenance_blob_blocks_approval_even_with_matching_hashes(self):
        staged = self.stage()
        broken = self.f.blobs._path(self.owner.brain_id, staged['provenance_hash'])
        broken.write_text('enc:broken', encoding='ascii')
        self.assertRaises(
            AssetUnavailable, self.approve_exact_diff, staged, 'authorize-corrupt-provenance'
        )
        self.assertIsNone(self.edit_authority_of(staged))

    def test_citing_an_earlier_owner_request_points_at_the_same_context(self):
        first_event = self.provenance_of(self.stage())['owner_request_event']
        cited = [{'kind': 'owner_request', 'id': first_event}]
        second = self.stage('owner-stage-second', evidence_refs=cited)
        self.assertEqual(
            self.provenance_of(second)['evidence_refs'],
            [{'kind': 'owner_request', 'id': first_event}],
        )

    def test_replayed_approval_reads_no_blob_and_stays_revoked(self):
        staged = self.stage()
        decision = self.approve_exact_diff(staged, 'owner-approve-once')
        self.revoke_authority(decision['authority_id'], 'owner-revoke-exact-diff')
        self.revoke_context('revoke-before-diff-replay')
        no_blob_reads = AssertionError('Historical replay has no private I/O')
        with patch.object(self.f.blobs, 'read', side_effect=no_blob_reads):
            self.assertEqual(self.approve_exact_diff(staged, 'owner-approve-once'), decision)
            self.assertEqual(self.edit_authority_of(staged)['status'], 'revoked')


if __name__ == '__main__':
    unittest.main()
