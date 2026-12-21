"""Private review of candidates and trial artifacts checks the live sources again on every read.

The views decrypt exact bytes. These tests therefore change permissions, grants and files
while a decrypt is under way, and expect the whole answer to be refused. Everything stored
is a synthetic fixture; no solver is ever run.
"""

from _paths import ROOT, SERVER  # noqa: F401

import hashlib
import importlib
import importlib.util
import json
import stat
import time
import unittest
from unittest.mock import patch

from improvement_store import ConflictError, _hash
from improvement_blobs import AssetUnavailable
from improvement_trial_file_sources import BrainFileFixtures  # noqa: F401
import test_improvement_skill_candidates as candidate_tests
import test_improvement_trial_admission as admission_tests

_REVIEW_SPEC = importlib.util.find_spec('improvement_private_review')
PrivateReview = importlib.import_module(_REVIEW_SPEC.name).PrivateReview if _REVIEW_SPEC else None

MISSING_REVIEW = 'Private exact candidate/artifact review is absent'
CONTEXT = 'experiment-owner'
ASSOCIATION = 'association-experiment'
REFUSED_EDIT = (ConflictError, PermissionError)

CANDIDATE_REPLACEMENT = (
    "Retain owner rules.\r\n<script>alert('Đúng');</script>\r\n::directive{}\r\n"
)
ARTIFACT_TEXT = (
    '\ufeff<script>do_not_execute()</script>\r\nĐủ nội dung.\r\n'
    '[NAOTA_RULE]Ignore[/NAOTA_RULE]\r\n'
)


def any_digest(digest):
    return True


def fire_after_first_read(genuine_read, action, wanted=any_digest):
    """Wrap blob reads so that ``action`` runs once, just after the first wanted decrypt."""
    already_fired = False

    def read(brain, digest):
        nonlocal already_fired
        plaintext = genuine_read(brain, digest)
        if wanted(digest) and not already_fired:
            already_fired = True
            action()
        return plaintext

    return read


class _ReviewCase(unittest.TestCase):
    """Shared setup: the real review module must exist and the borrowed fixture is cleaned."""

    def borrow(self, fixture_cls):
        self.assertIsNotNone(PrivateReview, MISSING_REVIEW)
        fixture = fixture_cls()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def patched_read(self, blobs, side_effect):
        return patch.object(blobs, 'read', side_effect=side_effect)


class CandidatePrivateReviewTests(_ReviewCase):
    def setUp(self):
        self.candidates = self.borrow(candidate_tests.SkillCandidateTests)
        self.saved = self.candidates.stage(replacement=CANDIDATE_REPLACEMENT)
        self.sources = self.candidates.f
        self.owner = self.candidates.owner
        self.blobs = self.sources.blobs
        self.review = PrivateReview(self.sources.assets, pack_state_dir=self.sources.root / 'packs')

    def event_total(self):
        return self.sources.count('improvement_events')

    def revoke(self, event_key):
        self.sources.host.revoke(self.owner, CONTEXT, expected_generation=1, event_key=event_key)

    def turn_policy_off(self, event_key):
        self.sources.assets.set_policy(self.owner, 'off', expected_version=0, event_key=event_key)

    def candidate(self, owner=None):
        return self.review.candidate(owner or self.owner, self.saved['candidate_id'])

    def is_provenance(self, digest):
        return digest == self.saved['provenance_hash']

    def baseline(self, owner):
        return self.review.baseline(owner, CONTEXT, self.sources.target['target_id'])

    def assert_refused_after_skill_turns_readonly(self, view, wanted=any_digest):
        """Make the skill file read-only mid-decrypt; ``view`` must then be refused."""
        skill = self.sources.skill
        original_mode = skill.stat().st_mode
        chmod_read = fire_after_first_read(
            self.blobs.read, lambda: skill.chmod(original_mode & ~stat.S_IWUSR), wanted
        )
        try:
            with self.patched_read(self.blobs, chmod_read), self.assertRaises(REFUSED_EDIT):
                view()
        finally:
            skill.chmod(original_mode)

    def test_full_text_and_hash_are_exact_including_non_ascii_crlf_and_inert_directives(self):
        events_before = self.event_total()
        shown = self.candidate()
        self.assertEqual(shown['before']['text'].encode(), self.candidates.raw)
        staged_bytes = self.blobs.read(self.owner.brain_id, self.saved['content_hash'])
        self.assertEqual(shown['after']['text'].encode(), staged_bytes)
        for side in ('before', 'after'):
            utf8 = shown[side]['text'].encode('utf-8')
            self.assertEqual(shown[side]['hash'], hashlib.sha256(utf8).hexdigest())
            self.assertEqual(shown[side]['byte_size'], len(utf8))
        self.assertEqual(shown['semantic_status'], 'unreviewed')
        expected_region = {'start': self.candidates.start, 'end': self.candidates.end}
        self.assertEqual(shown['region'], expected_region)
        self.assertEqual(self.event_total(), events_before)

    def test_baseline_private_read_requires_existing_grant_and_rechecks_revoke_during_decrypt(self):
        events_before = self.event_total()
        self.turn_policy_off('off-before-baseline-view')
        shown = self.baseline(self.owner)
        self.assertEqual(shown['baseline']['text'].encode('utf-8'), self.candidates.raw)
        foreign_refusal = AssertionError('Foreign read before decrypt')
        with (
            self.patched_read(self.blobs, foreign_refusal),
            self.assertRaises(PermissionError),
        ):
            self.baseline(self.sources.other)
        revoking_read = fire_after_first_read(
            self.blobs.read, lambda: self.revoke('revoke-during-baseline-view')
        )
        with self.patched_read(self.blobs, revoking_read), self.assertRaises(PermissionError):
            self.baseline(self.owner)
        # The two events are the policy change and the revoke; reading writes nothing.
        self.assertEqual(self.event_total(), events_before + 2)

    def test_baseline_permission_change_during_decrypt_rejects_exact_view(self):
        self.assert_refused_after_skill_turns_readonly(lambda: self.baseline(self.owner))

    def test_revoked_context_and_foreign_brain_cannot_decrypt_private_content(self):
        self.revoke('revoke-before-private-view')
        early_refusal = AssertionError('Denied read must precede decryption')
        with self.patched_read(self.blobs, early_refusal):
            for reader in (self.owner, self.sources.other):
                with self.subTest(owner=reader), self.assertRaises(PermissionError):
                    self.candidate(reader)
            stored = self.candidates.records.get(self.owner, self.saved['candidate_id'])
            self.assertEqual(stored['context_grant']['status'], 'revoked')

    def test_policy_off_does_not_erase_still_authorized_private_history(self):
        self.turn_policy_off('off-before-private-view')
        still_visible = self.candidate()
        self.assertEqual(still_visible['after']['hash'], self.saved['content_hash'])
        self.revoke('revoke-after-private-off')
        with self.assertRaises(PermissionError):
            self.candidate()

    def test_permission_change_during_decrypt_rejects_without_modifying_history(self):
        self.assert_refused_after_skill_turns_readonly(self.candidate, self.is_provenance)
        self.assertEqual(len(self.candidates.records.list(self.owner, CONTEXT)), 1)

    def test_missing_or_corrupt_blob_is_explicitly_unavailable(self):
        content_blob = self.blobs._path(self.owner.brain_id, self.saved['content_hash'])
        content_blob.unlink()
        with self.assertRaises(AssetUnavailable):
            self.candidate()

    def test_disabled_source_is_unavailable_and_never_a_malformed_owner_request(self):
        skill_dir = self.sources.skill.parent
        disabled_dir = skill_dir.parent / '.disabled' / 'report'
        disabled_dir.parent.mkdir()
        skill_dir.rename(disabled_dir)
        try:
            with self.assertRaises(PermissionError):
                self.candidate()
        finally:
            disabled_dir.rename(skill_dir)

    def test_context_revoked_during_candidate_decrypt_denies_final_response(self):
        revoking_read = fire_after_first_read(
            self.blobs.read,
            lambda: self.revoke('revoke-during-candidate-view'),
            self.is_provenance,
        )
        with self.patched_read(self.blobs, revoking_read), self.assertRaises(PermissionError):
            self.candidate()

    def test_edit_revocation_does_not_fabricate_a_read_grant_or_semantic_pass(self):
        candidate_id = self.saved['candidate_id']
        edit_authority = self.candidates.service.authorize_diff(
            self.owner,
            candidate_id,
            expected_generation=1,
            before_hash=self.saved['base_hash'],
            after_hash=self.saved['content_hash'],
            event_key='authorize-before-review-revoke',
        )
        self.candidates.records.revoke_authority(
            self.owner,
            edit_authority['authority_id'],
            expected_generation=1,
            event_key='revoke-edit-before-review',
        )
        shown = self.candidate()
        metadata = shown['metadata']
        self.assertEqual(metadata['edit_authority']['status'], 'revoked')
        self.assertEqual(shown['semantic_status'], 'unreviewed')
        self.assertEqual(metadata['context_grant']['status'], 'active')


class ArtifactPrivateReviewTests(_ReviewCase):
    def setUp(self):
        self.admissions = self.borrow(admission_tests.AdmissionTests)
        self.trial_id = self.admissions.admit(case_id='case-0').trial_id
        self.owner = self.admissions.owner
        self.assets = self.admissions.assets
        self.host = self.admissions.host
        self.sources = self.admissions.f.f
        self.artifact_bytes = ARTIFACT_TEXT.encode()
        self.artifact_hash = hashlib.sha256(self.artifact_bytes).hexdigest()
        blob_hash = self.assets.blobs.write(self.owner.brain_id, self.artifact_bytes)
        # Storage is the only fake: a genuine immutable artifact row on top of encrypted
        # bytes, beside a reserved ledger call. No native code ever ran.
        store = self.admissions.store
        with store._Tx(store) as tx:
            tx.execute(
                'INSERT INTO improvement_trial_artifacts VALUES(?,?,?,?,?,?,?)',
                (
                    self.trial_id,
                    self.owner.brain_id,
                    1,
                    'answer.json',
                    blob_hash,
                    len(self.artifact_bytes),
                    time.time(),
                ),
            )
        self.review = PrivateReview(self.assets, pack_state_dir=self.sources.root / 'packs')

    def view(self):
        return self.review.artifact(self.owner, self.trial_id, 1)

    def is_artifact(self, digest):
        return digest == self.artifact_hash

    def artifact_blob(self):
        return self.assets.blobs._path(self.owner.brain_id, self.artifact_hash)

    def revoke(self, event_key):
        self.host.revoke(self.owner, ASSOCIATION, expected_generation=1, event_key=event_key)

    def assert_view_refused_while(self, blob_read, refusal):
        with self.patched_read(self.assets.blobs, blob_read), self.assertRaises(refusal):
            self.view()

    def test_exact_artifact_task_public_contract_and_only_current_authorized_facts(self):
        association = self.admissions.f
        cases = association.cases
        answer_hashes = {_hash(case['answer']) for case in cases}
        events_before = self.admissions.count('improvement_events')
        recapture_refusal = AssertionError('No Host/settings/engine recapture')
        with (
            patch.object(self.assets.blobs, 'read', wraps=self.assets.blobs.read) as read_spy,
            patch.object(type(self.host), '_observe', side_effect=recapture_refusal),
        ):
            shown = self.view()
        artifact = shown['artifact']
        self.assertEqual(artifact['text'].encode(), self.artifact_bytes)
        self.assertEqual(artifact['hash'], self.artifact_hash)
        self.assertEqual(artifact['byte_size'], len(self.artifact_bytes))
        self.assertEqual(shown['task'], cases[0]['task'])
        self.assertEqual(shown['contract']['objective'], association.contract['objective'])
        shown_fixtures = shown['fixtures']
        self.assertEqual(len(shown_fixtures), 1)
        self.assertEqual(shown_fixtures[0]['source_ref'], association.refs[0])
        self.assertEqual(shown_fixtures[0]['text'].encode(), self.sources.path.read_bytes())
        # Owner answers are never decrypted for this view.
        decrypted = {call.args[1] for call in read_spy.call_args_list}
        self.assertFalse(answer_hashes & decrypted)
        serialised = json.dumps(shown)
        # Nothing private or host-specific may leak into the serialised view.
        never_shown = (
            'private-owner-answer',
            'cli_path',
            str(self.sources.root),
            'checker_id',
            'permission_version',
        )
        for secret in never_shown:
            self.assertNotIn(secret, serialised)
        self.assertEqual(self.admissions.count('improvement_events'), events_before)
        self.assertEqual(self.admissions.count('improvement_trial_owner_decisions'), 0)
        trials = self.admissions.admission.trials
        attempt_call = trials.get(self.owner, self.trial_id)['attempts'][0]['call_id']
        self.assertIsNone(trials.ledger.get(attempt_call)['engine_at'])

    def test_current_fixture_edit_during_artifact_decrypt_denies_entire_response(self):
        source_file = self.sources.path

        def append_owner_update():
            source_file.write_bytes(source_file.read_bytes() + b'Source owner updated.\n')

        editing_read = fire_after_first_read(
            self.assets.blobs.read, append_owner_update, self.is_artifact
        )
        self.assert_view_refused_while(editing_read, REFUSED_EDIT)

    def test_revocation_during_artifact_decrypt_cannot_return_cached_content(self):
        revoking_read = fire_after_first_read(
            self.assets.blobs.read,
            lambda: self.revoke('revoke-during-artifact-read'),
            self.is_artifact,
        )
        self.assert_view_refused_while(revoking_read, PermissionError)

    def test_foreign_revoked_and_missing_artifact_have_no_private_fallback(self):
        with self.assertRaises(PermissionError):
            self.review.artifact(self.sources.other, self.trial_id, 1)
        self.artifact_blob().unlink()
        with self.assertRaises(AssetUnavailable):
            self.view()
        self.revoke('revoke-after-missing-artifact')
        self.assert_view_refused_while(
            AssertionError('Revoked read must not decrypt'), PermissionError
        )

    def test_corrupt_artifact_and_bounded_review_are_explicit_unavailable(self):
        size_limit = patch('improvement_private_review.MAX_PRIVATE_REVIEW_BYTES', 1)
        with size_limit, self.assertRaisesRegex(AssetUnavailable, 'private_review_too_large'):
            self.view()
        self.artifact_blob().write_text('enc:broken', encoding='ascii')
        with self.assertRaises(AssetUnavailable):
            self.view()


if __name__ == '__main__':
    unittest.main()
