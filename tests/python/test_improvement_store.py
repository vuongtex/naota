"""Append-only M0 improvement history, stored in the real shared SQLite store, with no engine.

This module doubles as a fixture. Other test files call ImprovementStoreTests.setUp directly, so
setUp may only assign attributes (root, rs, blobs, store, owner, other), and they also read the
module level names TEST_ROOT and RS.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib, os
from pathlib import Path
import sqlite3, tempfile, threading, time, unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

TEST_ROOT = Path(tempfile.mkdtemp(prefix='imp-store-'))
# The environment must be ready before resonance_store is imported: it reads it at import time.
os.environ.update(
    {
        'NAOTA_STATE_DIR': str(TEST_ROOT / 'state'),
        'BRAINS_DIR': str(TEST_ROOT / 'brains'),
        'OBSIDIAN_VAULT_PATH': str(TEST_ROOT / 'vault'),
    }
)

import resonance_store as RS  # noqa: E402

try:
    import improvement_store as IM
    from improvement_blobs import RevisionBlobs
except ModuleNotFoundError:
    IM = None

SKILL_BYTES = b'---\nname: Report\n---\nKeep owner rules.\r\n'
SKILL_REF = 'skills/report/SKILL.md'
WRITE_LEFTOVERS = '.write-*'
CORRUPT_BLOB = 'enc:corrupted'


def sha(content):
    return hashlib.sha256(content).hexdigest()


class ImprovementStoreTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(IM, 'The immutable improvement foundation is not implemented')
        self.root = Path(tempfile.mkdtemp(prefix='case-', dir=TEST_ROOT))
        self.owner = RS.Principal('owner', 'owner', 'brain-a')
        self.other = RS.Principal('owner', 'owner', 'brain-b')
        self.rs = RS.GoalStore(self.root / 'resonance.sqlite3')
        self.blobs = RevisionBlobs(self.root / 'assets')
        self.store = IM.ImprovementStore(self.rs, self.blobs)

    def source(self, content=SKILL_BYTES, identity='inode-1'):
        """Snapshot of the skill whose two hashes agree with content, paired with that content."""
        return (
            IM.SourceSnapshot(
                'skill', SKILL_REF, sha(content), sha(content), True, 'user_protected', identity
            ),
            content,
        )

    def capture(self, key='capture-0001', **source_args):
        snapshot, content = self.source(**source_args)
        return self.store.capture(self.owner, snapshot, content, event_key=key)

    def capture_bytes(self, content, key, generation=None, store=None):
        snapshot, payload = self.source(content)
        target_store = store if store is not None else self.store
        return target_store.capture(
            self.owner, snapshot, payload, event_key=key, expected_generation=generation
        )

    def stored_files(self):
        return list((self.root / 'assets').rglob('*.enc'))

    def original_bytes_of(self, revision_id):
        return self.store.read_revision(self.owner, revision_id)

    def assert_no_targets(self, store=None):
        self.assertEqual((store or self.store).targets(self.owner), [])

    def assert_unreadable(self, revision_id):
        self.assertRaises(IM.AssetUnavailable, self.original_bytes_of, revision_id)

    def tables_matching(self, query):
        with self.rs._conn() as db:
            return db.execute(query).fetchall()

    def blob_path_for(self, content):
        return self.blobs._path(self.owner.brain_id, sha(content))

    def assert_no_write_leftovers(self, blob_path):
        self.assertEqual(list(blob_path.parent.glob(WRITE_LEFTOVERS)), [])

    def run_in_parallel(self, job):
        """Run job(1) and job(2) on two threads and return their results in order."""
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(job, (1, 2)))

    def test_reading_defaults_creates_no_schema_and_no_blob_folder(self):
        self.assertEqual(self.store.get_policy(self.owner), {'mode': 'suggest', 'version': 0})
        self.assert_no_targets()
        self.assertFalse((self.root / 'assets').exists())
        rows = self.tables_matching(
            "SELECT name FROM sqlite_master WHERE name='improvement_targets'"
        )
        self.assertIsNone(rows[0] if rows else None)

    def test_read_only_opener_never_creates_or_writes_a_database(self):
        missing_db = self.root / 'missing.sqlite3'
        self.assertIsNone(IM.read_existing(missing_db, self.blobs))
        self.assertFalse(missing_db.exists())
        live_db = self.root / 'resonance.sqlite3'
        self.assertIsNone(IM.read_existing(live_db, self.blobs))
        revision_id = self.capture()['revision_id']
        reader = IM.read_existing(live_db, self.blobs)
        self.assertEqual(reader.read_revision(self.owner, revision_id), SKILL_BYTES)
        with reader.store._conn() as db, self.assertRaises(sqlite3.OperationalError):
            db.execute('CREATE TABLE forbidden_write(value TEXT)')

    def test_capture_keeps_exact_bytes_and_a_replay_returns_the_same_record(self):
        first = self.capture()
        self.assertEqual(first, self.capture())
        self.assertEqual(first['revision_id'], self.capture('capture-0002')['revision_id'])
        self.assertEqual(len(self.store.revisions(self.owner, first['target_id'])), 1)
        self.assertEqual(self.original_bytes_of(first['revision_id']), SKILL_BYTES)
        self.assertEqual(first['generation'], 1)
        for path in self.stored_files():
            on_disk = path.read_text()
            self.assertTrue(on_disk.startswith('enc:'))
            self.assertNotIn('Keep owner rules', on_disk)

    def test_reusing_an_event_key_with_new_content_is_a_conflict(self):
        self.capture()
        self.assertRaises(
            IM.ConflictError, self.capture_bytes, b'Changed content', 'capture-0001', generation=1
        )
        self.assertEqual(len(self.store.events(self.owner)), 1)

    def test_new_bytes_need_the_current_generation_and_old_revisions_stay(self):
        first = self.capture()
        changed = b'Different bytes, same source incarnation'
        self.assertRaises(IM.ConflictError, self.capture_bytes, changed, 'refresh-0001')
        second = self.capture_bytes(changed, 'refresh-0002', generation=1)
        self.assertEqual(second['target_id'], first['target_id'])
        self.assertEqual(second['generation'], 2)
        self.assertNotEqual(second['revision_id'], first['revision_id'])
        self.assertEqual(len(self.store.revisions(self.owner, first['target_id'])), 2)
        self.assertEqual(self.original_bytes_of(first['revision_id']), SKILL_BYTES)

    def test_other_brains_and_agents_can_neither_read_nor_change_assets(self):
        mine = self.capture()
        self.assertEqual(self.store.targets(self.other), [])
        impostor = RS.Principal('agent', 'pretend-owner', 'brain-a')
        for stranger in (self.other, impostor):
            self.assertRaises(
                PermissionError, self.store.read_revision, stranger, mine['revision_id']
            )
            self.assertRaises(
                PermissionError,
                self.store.retire,
                stranger,
                mine['target_id'],
                expected_generation=1,
                event_key='retire-other',
            )
        self.assertRaises(
            PermissionError,
            self.store.create_bundle,
            self.other,
            [mine['revision_id']],
            event_key='bundle-other',
        )

    def test_a_retired_target_is_never_reused_by_a_later_capture(self):
        original = self.capture()
        retire_args = dict(expected_generation=1, event_key='retire-0001')
        retired = self.store.retire(self.owner, original['target_id'], **retire_args)
        self.assertEqual(retired['status'], 'retired')
        self.assertEqual(
            retired, self.store.retire(self.owner, original['target_id'], **retire_args)
        )
        fresh = self.capture('capture-new', identity='inode-2')
        self.assertNotEqual(fresh['target_id'], original['target_id'])
        self.assertEqual(self.original_bytes_of(original['revision_id']), SKILL_BYTES)

    def test_a_replaced_file_starts_a_new_target(self):
        original = self.capture()
        snapshot, payload = self.source(identity='replacement-inode')
        swapped = self.store.capture(
            self.owner, snapshot, payload, event_key='replace-0001', expected_generation=1
        )
        self.assertNotEqual(original['target_id'], swapped['target_id'])
        self.assertEqual(len(self.store.targets(self.owner)), 1)

    def test_revision_and_bundle_rows_cannot_be_updated(self):
        revision_id = self.capture()['revision_id']

        def make_bundle():
            return self.store.create_bundle(self.owner, [revision_id], event_key='bundle-0001')

        bundle = make_bundle()
        self.assertEqual(bundle, make_bundle())
        frozen_cells = [
            ('improvement_revisions', 'content_hash', revision_id),
            ('improvement_bundles', 'manifest_hash', bundle['bundle_id']),
        ]
        with self.rs._Tx(self.rs) as tx:
            for table, column, row_id in frozen_cells:
                self.assertRaises(
                    sqlite3.IntegrityError,
                    tx.execute,
                    f'UPDATE {table} SET {column}=? WHERE id=?',
                    ('bad', row_id),
                )

    def test_policy_off_stops_capture_and_no_mode_grants_execution(self):
        def set_mode(mode, version, key):
            return self.store.set_policy(self.owner, mode, expected_version=version, event_key=key)

        turned_off = set_mode('off', 0, 'policy-0001')
        self.assertEqual(turned_off, {'mode': 'off', 'version': 1})
        self.assertEqual(turned_off, set_mode('off', 0, 'policy-0001'))
        self.assertRaises(PermissionError, self.capture)
        self.assertRaises(ValueError, set_mode, 'auto_scoped', 1, 'policy-0002')
        self.assertRaises(IM.ConflictError, set_mode, 'suggest', 0, 'policy-0003')
        self.assertFalse((self.root / 'assets').exists())

    def test_two_parallel_refreshes_produce_one_winner(self):
        first = self.capture()
        gate = threading.Barrier(2)

        def refresh(worker):
            own_store = IM.ImprovementStore(self.rs, self.blobs)
            snapshot, payload = self.source(f'change-{worker}'.encode())
            gate.wait()
            try:
                return own_store.capture(
                    self.owner,
                    snapshot,
                    payload,
                    event_key=f'race-000{worker}',
                    expected_generation=1,
                )
            except IM.ConflictError:
                return None

        winners = [result for result in self.run_in_parallel(refresh) if result is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(len(self.store.revisions(self.owner, first['target_id'])), 2)

    def test_damaged_or_missing_blob_is_never_returned(self):
        revision_id = self.capture()['revision_id']
        path = self.stored_files()[0]
        path.write_text(CORRUPT_BLOB, encoding='utf-8')
        self.assert_unreadable(revision_id)
        path.unlink()
        self.assert_unreadable(revision_id)

    def test_sharing_conflict_on_publish_accepts_a_verified_competitor(self):
        content = b'Same authorized content from concurrent publishers.\r\n'
        expected_path = self.blob_path_for(content)
        written_by_rival = []

        def rival_publishes_first(temp_file, target):
            self.assertEqual(Path(target), expected_path)
            sealed = Path(temp_file).read_bytes()
            expected_path.write_bytes(sealed)
            written_by_rival.append(sealed)
            raise PermissionError('Synthetic Windows sharing conflict at atomic replace')

        with patch('improvement_blobs.os.replace', side_effect=rival_publishes_first):
            self.assertEqual(self.blobs.write(self.owner.brain_id, content), sha(content))
        self.assertEqual(self.blobs.read(self.owner.brain_id, sha(content)), content)
        self.assertEqual(expected_path.read_bytes(), written_by_rival[0])
        self.assert_no_write_leftovers(expected_path)

    def test_sharing_conflict_never_accepts_or_overwrites_a_corrupt_competitor(self):
        content = b'Corrupt competitor must remain unavailable.'
        expected_path = self.blob_path_for(content)
        garbage = b'enc:corrupt-competing-history'

        def rival_leaves_garbage(temp_file, target):
            expected_path.write_bytes(garbage)
            raise PermissionError('Synthetic Windows sharing conflict')

        with patch('improvement_blobs.os.replace', side_effect=rival_leaves_garbage):
            self.assertRaises(IM.AssetUnavailable, self.blobs.write, self.owner.brain_id, content)
        self.assertEqual(expected_path.read_bytes(), garbage)
        self.assert_no_write_leftovers(expected_path)

    def test_permission_denied_with_no_competitor_is_still_an_error(self):
        content = b'No existing content means permission denial is not success.'
        expected_path = self.blob_path_for(content)
        refusal = PermissionError('Synthetic denial')
        with patch('improvement_blobs.os.replace', side_effect=refusal):
            self.assertRaises(PermissionError, self.blobs.write, self.owner.brain_id, content)
        self.assertFalse(expected_path.exists())
        self.assert_no_write_leftovers(expected_path)

    def test_empty_revision_still_fails_when_its_blob_is_damaged(self):
        revision_id = self.capture(content=b'')['revision_id']
        self.assertEqual(self.original_bytes_of(revision_id), b'')
        self.stored_files()[0].write_text(CORRUPT_BLOB, encoding='ascii')
        self.assert_unreadable(revision_id)

    def test_migration_can_repeat_and_refuses_a_newer_schema(self):
        self.capture()
        for _ in range(2):  # a second run over an up-to-date file must be a no-op
            IM.ensure(self.rs)
        self.assertEqual(len(self.store.events(self.owner)), 1)
        with self.rs._Tx(self.rs) as tx:
            tx.execute('UPDATE improvement_schema SET version=999 WHERE id=1')
        self.assertRaises(IM.SchemaError, IM.ensure, self.rs)

    def test_two_first_migrations_take_only_one_backup(self):
        gate = threading.Barrier(2)
        backups_taken = []
        original_backup = self.rs._backup_before

        def delayed_backup(*args):
            backups_taken.append(args)
            time.sleep(0.1)
            return original_backup(*args)

        def first_migration(_worker):
            gate.wait()
            try:
                IM.ensure(self.rs)
            except Exception as problem:
                return type(problem).__name__
            return None

        with patch.object(self.rs, '_backup_before', side_effect=delayed_backup):
            problems = self.run_in_parallel(first_migration)
        self.assertEqual(problems, [None, None])
        self.assertEqual(len(backups_taken), 1)
        self.assert_no_targets()

    def test_bytes_that_do_not_match_the_digest_write_nothing(self):
        snapshot, payload = self.source()
        self.assertRaises(
            ValueError,
            self.store.capture,
            self.owner,
            snapshot,
            payload + b'tampered',
            event_key='tamper-0001',
        )
        self.assert_no_targets()

    def test_a_failing_migration_step_rolls_back_every_new_table(self):
        with patch.object(IM, '_SCHEMA', (*IM._SCHEMA, 'INVALID MIGRATION STATEMENT')):
            self.assertRaises(sqlite3.OperationalError, IM.ensure, self.rs)
        leftovers = self.tables_matching(
            "SELECT name FROM sqlite_master WHERE name LIKE 'improvement_%'"
        )
        self.assertEqual(leftovers, [])
        IM.ensure(self.rs)
        self.assert_no_targets()

    def test_an_encryption_failure_leaves_no_partial_metadata(self):
        no_cipher = RevisionBlobs(self.root / 'failed-assets', encrypt=lambda text: 'plain:' + text)
        broken_store = IM.ImprovementStore(self.rs, no_cipher)
        self.assertRaises(
            IM.AssetUnavailable,
            self.capture_bytes,
            SKILL_BYTES,
            'encrypt-failure',
            store=broken_store,
        )
        self.assert_no_targets(broken_store)
        self.assertEqual(broken_store.events(self.owner), [])

    def test_reverting_to_earlier_bytes_points_back_at_the_earlier_revision(self):
        first = self.capture()
        self.capture_bytes(b'Second version', 'second-version', generation=1)
        back = self.capture_bytes(SKILL_BYTES, 'restore-source', generation=2)
        self.assertEqual(back['revision_id'], first['revision_id'])
        target_row = self.store.targets(self.owner)[0]
        self.assertEqual(target_row.get('current_revision_id'), first['revision_id'])
        self.assertEqual(self.store.targets(self.owner)[0]['generation'], 3)

    def test_kind_must_agree_with_the_file_location(self):
        snapshot, payload = self.source()
        wrong_kind = IM.SourceSnapshot(
            'agent',
            snapshot.canonical_ref,
            snapshot.source_hash,
            snapshot.protected_hash,
            True,
            snapshot.ownership,
            snapshot.identity,
        )
        self.assertRaises(
            ValueError,
            self.store.capture,
            self.owner,
            wrong_kind,
            payload,
            event_key='wrong-source-kind',
        )

    def test_after_a_revert_the_next_revision_has_the_reverted_parent(self):
        first = self.capture()
        self.capture_bytes(b'Version B', 'parent-second', generation=1)
        self.capture_bytes(SKILL_BYTES, 'parent-restore', generation=2)
        newest = self.capture_bytes(b'Version C', 'parent-third', generation=3)
        parents = {
            row['id']: row['parent_id']
            for row in self.store.revisions(self.owner, first['target_id'])
        }
        self.assertEqual(parents[newest['revision_id']], first['revision_id'])

    def test_policy_off_blocks_new_bundles_yet_replays_old_ones(self):
        revision_ids = [self.capture()['revision_id']]

        def bundle(key):
            return self.store.create_bundle(self.owner, revision_ids, event_key=key)

        before_off = bundle('bundle-before-disabled')
        self.store.set_policy(
            self.owner, 'off', expected_version=0, event_key='disable-before-bundle'
        )
        history = self.store.events(self.owner)
        self.assertEqual(bundle('bundle-before-disabled'), before_off)
        with self.assertRaisesRegex(PermissionError, 'improvement_disabled'):
            bundle('new-bundle-while-disabled')
        self.assertEqual(self.store.events(self.owner), history)


if __name__ == '__main__':
    unittest.main()
