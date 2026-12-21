"""Host-private source snapshots exercised against real files in a scratch brain.

Only the model is absent. Owner files live on disk, blobs are sealed with a key made for
the run, and each write rides on a single SQLite transaction. HostSnapshotTests is the base
class for many other test files, which rely on its attribute and helper names staying put.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

# Server modules resolve these locations when imported, so they must already point into a
# throwaway folder by the time the first server import below runs.
SCRATCH_ROOT = Path(tempfile.mkdtemp(prefix='hs-'))
os.environ.update(
    {
        'NAOTA_STATE_DIR': str(SCRATCH_ROOT / 'boot-state'),
        'BRAIN_PATH': str(SCRATCH_ROOT / 'boot-brain'),
        'BRAINS_DIR': str(SCRATCH_ROOT / 'boot-brains'),
        'OBSIDIAN_VAULT_PATH': str(SCRATCH_ROOT / 'boot-vault'),
        'SOURCES_PATH': str(SCRATCH_ROOT / 'boot-sources'),
        'NAOTA_SESSIONS_DB': str(SCRATCH_ROOT / 'boot-sessions.sqlite3'),
    }
)

from cryptography.fernet import Fernet
from resonance_store import GoalStore, Principal
from improvement_assets import capture_source
from improvement_blobs import RevisionBlobs
from improvement_cases import CaseStore
from improvement_trial_context import ContextSource, capture_context
from improvement_trial_file_sources import BrainFileFixtures
from improvement_trial_host import HostContextStore, TARGET_FIELDS
import improvement_store

SKILL_TEXT = (
    b'---\nname: Owner report\ndescription: Summarize an authorized fixture.\n---\n'
    b'Retain owner rules.\n'
)
FIXTURE_BYTES = 'Private selected fixture.\r\nNguyên bản.\r\n'.encode()
FIXTURE_REF = 'brain-file:reports/source.txt'
EXPERIMENT = 'experiment-owner'
NO_CHILD_PROCESS = 'No native/auth/model calls permitted'
# Attributes the target observer refreshes from the skill file on disk.
SOURCE_FIELDS = ('kind', 'canonical_ref', 'identity', 'source_hash', 'protected_hash', 'ownership')
# Values a snapshot request has to echo back from the host context binding.
BINDING_PINS = ('experiment_id', 'scope_hash', 'grant_hash', 'engine_config_hash', 'policy_version')
SNAPSHOT_TABLE = 'improvement_snapshots'
EVENT_TABLE = 'improvement_events'
BLOCKED_ERRORS = (ValueError, PermissionError, improvement_store.ConflictError)


def fixture_metadata():
    return {
        'timezone': 'UTC',
        'data_period': 'synthetic-period',
        'cutoff': '2026-10-22T00:00:00+00:00',
        'schema': 'text/plain',
        'freshness_policy': 'require_current_version',
    }


def synthetic_engine(root):
    """Engine pin naming a CLI binary that does not exist and is never started."""
    return {
        'cli_version': 'synthetic',
        'sdk_version': 'synthetic',
        'profile_version': 'synthetic',
        'version': 1,
        'provider': 'anthropic-cli',
        'engine_id': 'claude-sdk',
        'model': 'synthetic-model',
        'reasoning': 'medium',
        'cli_path': str(root / 'never-executed.exe'),
        'cli_hash': 'a' * 64,
        'profile_hash': 'b' * 64,
    }


def capture_wrapper(after_capture):
    """Replacement for BrainFileFixtures.capture that runs a hook on the real result."""
    real_capture = BrainFileFixtures.capture

    def wrapped(provider, principal, source_ref, **kwargs):
        captured = real_capture(provider, principal, source_ref, **kwargs)
        return after_capture(captured)

    return wrapped


def native_security_api():
    """advapi32 entry points used to read and rewrite a file's security descriptor."""
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.WinDLL('advapi32', use_last_error=True)
    advapi.GetFileSecurityW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.GetFileSecurityW.restype = wintypes.BOOL
    advapi.SetSecurityDescriptorControl.argtypes = [
        wintypes.LPVOID,
        wintypes.WORD,
        wintypes.WORD,
    ]
    advapi.SetSecurityDescriptorControl.restype = wintypes.BOOL
    advapi.SetFileSecurityW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPVOID]
    advapi.SetFileSecurityW.restype = wintypes.BOOL
    return advapi


class HostSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(
            callable(getattr(HostContextStore, 'capture_snapshot', None)),
            'Host-private source snapshot capture is not implemented',
        )
        self.directory = tempfile.TemporaryDirectory(dir=SCRATCH_ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.brain = self.root / 'brain'
        second_brain = self.root / 'other-brain'
        for folder in (self.brain, second_brain):
            folder.mkdir()
        self.owner = Principal('owner', 'owner', str(self.brain))
        self.other = Principal('owner', 'owner', str(second_brain))

        self.database = GoalStore(self.root / 'state' / 'resonance.sqlite3')
        run_key = Fernet.generate_key()
        self.codec = Fernet(run_key)
        self.blobs = RevisionBlobs(self.root / 'assets', encrypt=self._seal, decrypt=self._unseal)
        self.assets = improvement_store.ImprovementStore(self.database, self.blobs)
        self.cases = CaseStore(self.assets)

        self.skill = self.brain / 'skills' / 'report' / 'SKILL.md'
        self._write(self.skill, SKILL_TEXT)
        self.target = self.assets.capture(
            self.owner, *self._read_skill(self.brain), event_key='snapshot-test-target'
        )

        self.protected = self.brain / 'owner.md'
        self.protected.write_bytes(b'Synthetic complete owner instructions.\r\n')
        self.raw = FIXTURE_BYTES
        self.path = self.brain / 'reports' / 'source.txt'
        self._write(self.path, self.raw)
        self.ref = FIXTURE_REF
        self.metadata = fixture_metadata()
        self.provider = BrainFileFixtures({FIXTURE_REF: self.metadata})
        self.surface = {'kind': 'synthetic-owner-test', 'session_id': ''}
        self.engine = synthetic_engine(self.root)

        # Subclasses replace self.engine after setUp, so the engine is looked up per call.
        self.host = HostContextStore(
            self.assets,
            context_capture=self.context_capture,
            selected_engine=lambda: copy.deepcopy(self.engine),
            target_observer=self.targets,
            fixture_observer=self.provider,
        )
        self.binding = self._bind(EXPERIMENT, 'snapshot-test-context')

        self.addCleanup(patch.stopall)
        refuse_child = AssertionError(NO_CHILD_PROCESS)
        patch('subprocess.run', side_effect=refuse_child).start()
        patch('subprocess.Popen', side_effect=refuse_child).start()

    @staticmethod
    def _write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def _read_skill(self, brain):
        return capture_source(brain, 'skill', 'report', pack_state_dir=self.root / 'packs')

    def _bind(self, experiment, key):
        return self.host.create(
            self.owner,
            experiment,
            self.surface,
            [self.target['target_id']],
            source_refs=[self.ref],
            event_key=key,
        )

    def _seal(self, text):
        return 'enc:' + self.codec.encrypt(text.encode()).decode()

    def _unseal(self, text):
        token = text.removeprefix('enc:')
        return self.codec.decrypt(token.encode()).decode()

    def context_capture(self, principal, surface, targets):
        owner_rules = ContextSource('owner', Path(principal.brain_id), 'owner.md')
        return capture_context([owner_rules], surface=surface, complete_plan=True)

    def targets(self, principal, identifiers):
        wanted = [row for row in self.assets.targets(principal) if row['id'] in identifiers]
        rows = []
        for row in wanted:
            # Read the skill again so any change on disk is visible in what we report.
            fresh, _ = self._read_skill(Path(principal.brain_id))
            for field in SOURCE_FIELDS:
                row[field] = getattr(fresh, field)
            rows.append({field: row[field] for field in TARGET_FIELDS})
        return sorted(rows, key=lambda row: row['id'])

    def capture(self, key='host-snapshot-create', **kwargs):
        return self.host.capture_snapshot(self.owner, EXPERIMENT, self.ref, event_key=key, **kwargs)

    def _connect(self):
        return closing(self.database._conn())

    def count(self, table):
        with self._connect() as conn:
            return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

    def _tally(self, tables):
        return [self.count(name) for name in tables]

    def _assert_no_snapshots(self, expected=0):
        self.assertEqual(self.count(SNAPSHOT_TABLE), expected)

    def test_real_private_snapshot_preserves_unparsed_and_binds_host_grant_without_exposure(self):
        outcome = self.capture()
        stored = self.cases.get_snapshot(self.owner, outcome['snapshot_id'])
        manifest = stored['manifest']
        self.assertEqual(manifest['grant_hash'], self.binding['grant_hash'])
        self.assertEqual(manifest['source_ref'], self.ref)
        self.assertEqual(manifest['source_version'], hashlib.sha256(self.raw).hexdigest())
        utc_offset = datetime.fromisoformat(manifest['captured_at']).utcoffset()
        self.assertEqual(utc_offset.total_seconds(), 0)
        self.assertEqual(self.blobs.read(self.owner.brain_id, stored['source_hash']), self.raw)
        self.assertEqual(self.blobs.read(self.owner.brain_id, stored['fixture_hash']), self.raw)

        # The plaintext stays inside sealed blobs: not in the result, not in the table.
        plaintext = self.raw.decode()
        self.assertNotIn(plaintext, json.dumps(outcome))
        with self._connect() as conn:
            rows = conn.execute(f'SELECT * FROM {SNAPSHOT_TABLE}').fetchall()
            self.assertNotIn(plaintext, str(rows))
        blob_files = (self.root / 'assets').rglob('*.enc')
        self.assertTrue(all(blob.read_bytes().startswith(b'enc:') for blob in blob_files))

        # Taking a snapshot does not kick off trials, qualification or any agent run.
        quiet_tables = ('improvement_qualification', 'improvement_trials', 'agent_calls', 'goals')
        for table in quiet_tables:
            self.assertEqual(self.count(table), 0, table)
        self.assertFalse((self.root / 'state' / 'team.sqlite3').exists())

    def embedded_pairing(self):
        """Bind a second experiment whose protected context contains the fixture verbatim."""
        prefix = b'Owner prefix before selected body.\r\n'
        suffix = b'Owner suffix after selected body.\r\n'
        self.protected.write_bytes(prefix + self.raw + suffix)
        return self._bind('experiment-embedded', 'embedded-fixture-context')

    def test_entire_fixture_embedded_in_larger_protected_context_is_rejected_before_publication(
        self,
    ):
        self.embedded_pairing()
        events_at_start = self.count(EVENT_TABLE)
        no_publish = AssertionError('Overlap must fail before blob publication')
        with (
            patch.object(self.blobs, 'write', side_effect=no_publish),
            self.assertRaisesRegex(PermissionError, 'context_overlap'),
        ):
            self.host.capture_snapshot(
                self.owner, 'experiment-embedded', self.ref, event_key='embedded-fixture-snapshot'
            )
        self.assertEqual(self.count(EVENT_TABLE), events_at_start)
        self._assert_no_snapshots()

    def test_manual_component_snapshot_cannot_bypass_host_query_guard_overlap_check(self):
        embedded = self.embedded_pairing()
        listed = self.provider(self.owner, [self.ref])[0]
        captured = self.provider.capture(self.owner, self.ref, expected_entry=listed)
        manifest = {
            **captured['manifest'],
            'grant_hash': embedded['grant_hash'],
            'captured_at': '2026-10-23T00:00:00+00:00',
        }
        snapshot = self.cases.put_snapshot(
            self.owner,
            manifest,
            captured['raw'],
            captured['fixture'],
            event_key='manual-embedded-snapshot',
        )
        holdout_case = {
            'id': 'private-holdout',
            'family_key': 'private-family',
            'split': 'qualification',
            'task': 'Private holdout task',
            'snapshot_ids': [snapshot['snapshot_id']],
            'answer': {'expected': 'private answer'},
            'evaluator_refs': [],
        }
        case_set = self.cases.put_case_set(
            self.owner, [holdout_case], 47, event_key='manual-embedded-case-set'
        )
        request_pins = {pin: embedded[pin] for pin in BINDING_PINS}
        request_pins['case_set_hash'] = case_set['manifest_hash']
        request = {
            'case_set_id': case_set['case_set_id'],
            'case_id': 'private-holdout',
            'pins': request_pins,
            'baseline_context_hash': embedded['baseline_context_hash'],
            'target_generations': embedded['target_generations'],
            'engine_config': self.engine,
        }
        audited = ('improvement_case_exposures', 'improvement_qualification', EVENT_TABLE)
        counts_at_start = self._tally(audited)
        for host_guard in (self.host.context_loader, self.host.live_guard):
            with self.assertRaisesRegex(PermissionError, 'context_overlap'):
                host_guard(self.owner, request)
        self.assertEqual(self._tally(audited), counts_at_start)
        self.assertEqual(self.count('agent_calls'), 0)

    def test_replay_is_historical_metadata_without_recapture_or_grant_reactivation(self):
        original = self.capture()
        events_at_start = self.count(EVENT_TABLE)
        self.path.unlink()
        self.host.revoke(
            self.owner, EXPERIMENT, expected_generation=1, event_key='snapshot-grant-revoke'
        )
        reread = AssertionError('Replay cannot read raw source')
        with patch.object(BrainFileFixtures, 'capture', side_effect=reread):
            self.assertEqual(self.capture(), original)
        # The revoke is the one new event; replaying the snapshot recorded nothing.
        self.assertEqual(self.count(EVENT_TABLE), events_at_start + 1)
        self.assertEqual(self.host.get(self.owner, EXPERIMENT)['grant_status'], 'revoked')
        self.assertRaises(PermissionError, self.capture, 'host-snapshot-new-event')

    def test_closed_signature_cross_brain_and_unlisted_sources_are_denied(self):
        # The signature is closed, so nobody can slip raw bytes in through a keyword.
        self.assertRaises(TypeError, self.capture, raw=self.raw)
        for principal, source_ref, key in (
            (self.other, self.ref, 'other-brain-snapshot'),
            (self.owner, 'brain-file:reports/unlisted.txt', 'unlisted-source-event'),
        ):
            with self.assertRaises(PermissionError):
                self.host.capture_snapshot(principal, EXPERIMENT, source_ref, event_key=key)
        self._assert_no_snapshots()

    def test_generic_provider_cannot_claim_the_host_snapshot_boundary(self):
        self.host.fixture_observer = lambda *args, **kwargs: []
        self.assertRaises((TypeError, ValueError, PermissionError), self.capture)
        self._assert_no_snapshots()

    def test_provider_capture_output_must_match_the_exact_bound_inventory(self):
        def altered(change):
            def apply(captured):
                edited = captured['manifest'] if 'manifest' in change else captured
                edited.update(change.get('manifest', change))
                return captured

            return capture_wrapper(apply)

        changes = (
            {'raw': b'different unbound source'},
            {'fixture': b'different unbound fixture'},
            {'manifest': {'source_version': 'unlisted-version'}},
            {'manifest': {'schema': 'other-schema'}},
        )
        for attempt, change in enumerate(changes):
            with (
                patch.object(BrainFileFixtures, 'capture', altered(change)),
                self.assertRaises(improvement_store.ConflictError),
            ):
                self.capture(f'mismatched-provider-capture-{attempt}')
        self._assert_no_snapshots()

    def test_invalid_public_snapshot_still_validates_before_schema_creation(self):
        cold_db = GoalStore(self.root / 'cold.sqlite3')
        cold_cases = CaseStore(improvement_store.ImprovementStore(cold_db, self.blobs))
        self.assertEqual(improvement_store._schema_version(cold_db), 0)
        with self.assertRaises(ValueError):
            cold_cases.put_snapshot(
                self.owner, {}, self.raw, self.raw, event_key='invalid-cold-snapshot'
            )
        self.assertEqual(improvement_store._schema_version(cold_db), 0)

    def test_private_case_helper_requires_active_own_database_transaction(self):
        manifest = self.cases.get_snapshot(self.owner, self.capture()['snapshot_id'])['manifest']

        def put_via(conn, key):
            self.cases._put_snapshot_in(
                conn, self.owner, manifest, self.raw, self.raw, event_key=key
            )

        # An ordinary connection is not inside a transaction at all.
        with self._connect() as plain_conn:
            with self.assertRaisesRegex(ValueError, 'transaction_required'):
                put_via(plain_conn, 'inactive-helper-test')
        # A transaction that belongs to a different database is rejected too.
        elsewhere = GoalStore(self.root / 'foreign.sqlite3')
        with elsewhere._Tx(elsewhere) as other_tx:
            with self.assertRaisesRegex(ValueError, 'transaction_mismatch'):
                put_via(other_tx, 'foreign-helper-test')

    def test_cold_host_snapshot_does_not_migrate_or_create_context(self):
        cold_db = GoalStore(self.root / 'cold-host.sqlite3')
        cold_host = HostContextStore(
            improvement_store.ImprovementStore(cold_db, self.blobs),
            context_capture=self.context_capture,
            selected_engine=lambda: self.engine,
            target_observer=self.targets,
            fixture_observer=self.provider,
        )
        with self.assertRaises(PermissionError):
            cold_host.capture_snapshot(
                self.owner, EXPERIMENT, self.ref, event_key='cold-host-snapshot'
            )
        self.assertEqual(improvement_store._schema_version(cold_db), 0)

    def test_off_policy_prevents_new_snapshot(self):
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='snapshot-policy-off'
        )
        self.assertRaises(PermissionError, self.capture)
        self._assert_no_snapshots()

    def test_target_database_drift_prevents_new_snapshot(self):
        with self._connect() as conn:
            conn.execute(
                'UPDATE improvement_targets SET generation=generation+1 WHERE id=?',
                (self.target['target_id'],),
            )
        self.assertRaises(improvement_store.ConflictError, self.capture)
        self._assert_no_snapshots()

    def _assert_capture_blocked(self):
        self.assertRaises(BLOCKED_ERRORS, self.capture)
        self._assert_no_snapshots()

    def test_active_target_file_is_revalidated(self):
        self.skill.write_bytes(b'owner changed target')
        self._assert_capture_blocked()

    def test_active_protected_context_is_revalidated(self):
        self.protected.write_bytes(b'owner changed context')
        self._assert_capture_blocked()

    def test_active_selected_configuration_is_revalidated(self):
        self.engine['reasoning'] = 'high'
        self._assert_capture_blocked()

    def test_active_selected_fixture_is_revalidated(self):
        self.path.write_bytes(b'owner changed selected fixture')
        self._assert_capture_blocked()

    def test_retired_target_blocks_snapshot(self):
        self.assets.retire(
            self.owner,
            self.target['target_id'],
            expected_generation=1,
            event_key='retire-for-snapshot',
        )
        self._assert_capture_blocked()

    def test_actual_permission_change_blocks_snapshot(self):
        mode_bits = stat.S_IMODE(self.path.stat().st_mode)
        self.addCleanup(self.path.chmod, mode_bits)
        # Toggle the owner write permission on the selected fixture file.
        self.path.chmod(mode_bits ^ stat.S_IWUSR)
        self._assert_capture_blocked()

    @unittest.skipUnless(sys.platform == 'win32', 'Native DACL mutation case is Windows-specific')
    def test_actual_native_dacl_control_change_blocks_snapshot(self):
        import ctypes
        from ctypes import wintypes

        read_flags = 7  # owner, group and DACL security information
        dacl_protected = 0x1000  # SE_DACL_PROTECTED
        write_flags = 0x80000004  # protected DACL plus DACL security information

        advapi = native_security_api()
        fixture = str(self.path)
        descriptor_size = wintypes.DWORD()
        # The sizing call fails on purpose; it only fills in the buffer length.
        advapi.GetFileSecurityW(fixture, read_flags, None, 0, ctypes.byref(descriptor_size))
        descriptor = (ctypes.c_char * descriptor_size.value)()
        read_ok = advapi.GetFileSecurityW(
            fixture, read_flags, descriptor, descriptor_size.value, ctypes.byref(descriptor_size)
        )
        self.assertTrue(read_ok)
        # Protect this one file's DACL without dropping any of its access entries; the
        # folders above it are left alone.
        self.assertTrue(
            advapi.SetSecurityDescriptorControl(descriptor, dacl_protected, dacl_protected)
        )
        self.assertTrue(advapi.SetFileSecurityW(fixture, write_flags, descriptor))
        self._assert_capture_blocked()

    def test_revocation_between_provider_capture_and_writer_lock_blocks_snapshot(self):
        def revoke_after(captured):
            self.host.revoke(
                self.owner, EXPERIMENT, expected_generation=1, event_key='during-capture-revoke'
            )
            return captured

        with (
            patch.object(BrainFileFixtures, 'capture', capture_wrapper(revoke_after)),
            self.assertRaises(PermissionError),
        ):
            self.capture()
        self._assert_no_snapshots()

    def test_source_edit_during_blob_publication_rolls_back_snapshot_and_signals(self):
        real_write = self.blobs.write

        def publish_then_drift(brain, raw):
            blob = real_write(brain, raw)
            if raw == self.raw:
                self.path.write_bytes(b'source changed while encrypted blob was published')
            return blob

        events_at_start = self.count(EVENT_TABLE)
        with (
            patch.object(self.blobs, 'write', side_effect=publish_then_drift),
            self.assertRaises(improvement_store.ConflictError),
        ):
            self.capture()
        self._assert_no_snapshots()
        self.assertEqual(self.count(EVENT_TABLE), events_at_start)

    def test_host_signal_failure_rolls_back_inner_snapshot_and_inner_signal(self):
        real_event = self.assets._event

        def fail_on_snapshot_event(connection, principal, key, operation, payload, result):
            if operation == 'trial_snapshot_capture':
                raise OSError('synthetic event storage unavailable')
            return real_event(connection, principal, key, operation, payload, result)

        events_at_start = self.count(EVENT_TABLE)
        with (
            patch.object(self.assets, '_event', side_effect=fail_on_snapshot_event),
            self.assertRaises(OSError),
        ):
            self.capture()
        self._assert_no_snapshots()
        self.assertEqual(self.count(EVENT_TABLE), events_at_start)
        # The failed attempt left nothing behind, so trying again just works.
        self.assertEqual(self.capture()['status'], 'sufficient')

    def test_concurrent_same_signal_commits_one_snapshot_and_identical_timestamp(self):
        rendezvous = threading.Barrier(2)

        def meet_other_thread(captured):
            rendezvous.wait(timeout=5)
            return captured

        with (
            patch.object(BrainFileFixtures, 'capture', capture_wrapper(meet_other_thread)),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            pair = [pool.submit(self.capture) for _ in range(2)]
            first, second = (future.result() for future in pair)
        self.assertEqual(first, second)
        self._assert_no_snapshots(expected=1)
        self.assertEqual(self.capture(), first)

    def test_revocation_waits_for_atomic_snapshot_commit_and_never_reenables_grant(self):
        fixture_published = threading.Event()
        revoke_begun = threading.Event()
        real_write = self.blobs.write

        def publish_and_pause(brain, raw):
            blob = real_write(brain, raw)
            if raw == self.raw and not fixture_published.is_set():
                fixture_published.set()
                self.assertTrue(revoke_begun.wait(5))
            return blob

        def revoke_once_published():
            self.assertTrue(fixture_published.wait(5))
            revoke_begun.set()
            return self.host.revoke(
                self.owner, EXPERIMENT, expected_generation=1, event_key='concurrent-revoke'
            )

        with (
            patch.object(self.blobs, 'write', side_effect=publish_and_pause),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            revocation = pool.submit(revoke_once_published)
            committed = self.capture()
            revoke_result = revocation.result(timeout=5)
        self.assertEqual(revoke_result['grant_status'], 'revoked')
        self._assert_no_snapshots(expected=1)
        self.assertEqual(self.capture(), committed)
        with self._connect() as conn:
            ordered = [
                row[0] for row in conn.execute(f'SELECT operation FROM {EVENT_TABLE} ORDER BY id')
            ]
        self.assertLess(
            ordered.index('trial_snapshot_capture'), ordered.index('trial_context_revoke')
        )

    def test_same_signal_cannot_capture_a_different_experiment_or_source(self):
        self.capture()
        with self.assertRaises(improvement_store.ConflictError):
            self.host.capture_snapshot(
                self.owner,
                EXPERIMENT,
                'brain-file:reports/different.txt',
                event_key='host-snapshot-create',
            )
        self._assert_no_snapshots(expected=1)


if __name__ == '__main__':
    unittest.main()
