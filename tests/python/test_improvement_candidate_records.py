"""Candidate records over a real schema 3 store.

Upgrading has to keep every M1 row already there, and the metadata views of candidates have to
answer without ever decrypting a private body.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import concurrent.futures
import hashlib
import json
import sqlite3
import unittest
from contextlib import closing
from importlib.util import find_spec
from threading import Barrier
from unittest import mock

import improvement_case_schema as case_schema
import improvement_store
import improvement_trial_schema as trial_schema
import test_improvement_trial_host as host_fixtures

# Both stay None on a tree without candidate support, and the tests then fail with a message.
candidate_records = candidate_schema = None
if find_spec('improvement_candidate_records'):
    import improvement_candidate_records as candidate_records
    import improvement_candidate_schema as candidate_schema

ConflictError = improvement_store.ConflictError
SchemaError = improvement_store.SchemaError
SKILL_PATH = 'skills/report/SKILL.md'
EXPERIMENT = 'experiment-host'
SEEDED_CANDIDATE = 'isc-test-1'
SEEDED_AUTHORITY = 'ica-test-region'
BASE_TABLES = (
    'improvement_revisions',
    'improvement_bundles',
    'improvement_bundle_assets',
    'improvement_events',
)
# The three schema blocks released before candidates existed, each with its write-once tables.
RELEASED_BLOCKS = (
    (improvement_store._SCHEMA, BASE_TABLES),
    (case_schema.SCHEMA, case_schema.IMMUTABLE),
    (trial_schema.SCHEMA, trial_schema.IMMUTABLE),
)
# Every upgrade step after version 3, in the order its backup has to be taken.
EXPECTED_BACKUPS = [
    ('improvement_compositions', '.pre-improvement-m2-compose.bak'),
    ('improvement_experiments', '.pre-improvement-m2-experiments.bak'),
    ('improvement_preparations', '.pre-improvement-m2-generated.bak'),
    ('improvement_effective_views', '.pre-improvement-m2-views.bak'),
]
CANDIDATE_COLUMNS = (
    'brain_id',
    'context_id',
    'experiment_id',
    'target_id',
    'base_revision_id',
    'base_hash',
    'base_generation',
    'ordinal',
    'content_hash',
    'byte_size',
    'patch_hash',
    'provenance_hash',
    'authority_id',
    'authority_generation',
    'semantic_status',
    'owner_event_key',
    'created_at',
)
WRITE_ONCE_STATEMENTS = (
    'UPDATE improvement_skill_candidates SET ordinal=2',
    'DELETE FROM improvement_skill_candidates',
    'UPDATE improvement_candidate_authorities SET start=1',
    'DELETE FROM improvement_candidate_authorities',
    'UPDATE improvement_candidate_authority_grants SET generation=99',
    'DELETE FROM improvement_candidate_authority_grants',
)
PRIVATE_FIELDS = ('replacement', 'provenance_json', 'body', 'private-answer', 'root', 'cli_path')
BAD_PAGE_ARGS = ({'limit': True}, {'limit': 0}, {'limit': 101}, {'cursor': '../path'})
UNLINKED = {'authority_id': 'NULL', 'authority_generation': 'NULL'}


def install_released_schema(store):
    """Replaces `improvement_store.ensure`: lays down schema 3 and none of the later upgrades."""
    with store._Tx(store) as tx:
        if tx.execute("SELECT 1 FROM sqlite_master WHERE name='improvement_schema'").fetchone():
            return
        for statements, write_once in RELEASED_BLOCKS:
            for sql in statements:
                tx.execute(sql)
            improvement_store._immutable_triggers(tx, write_once)
        tx.execute('INSERT INTO improvement_schema VALUES(1,3)')


def copy_candidate(new_id, *, only_seeded=True, **overrides):
    """SQL cloning the seeded candidate as `new_id`, with the given columns swapped for SQL."""
    selected = ','.join(overrides.get(column, column) for column in CANDIDATE_COLUMNS)
    parts = [
        f"INSERT INTO improvement_skill_candidates SELECT '{new_id}',{selected} ",
        'FROM improvement_skill_candidates',
    ]
    if only_seeded:
        parts.append(f" WHERE id='{SEEDED_CANDIDATE}'")
    return ''.join(parts)


def insert_row(tx, table, row):
    names = ','.join(row)
    placeholders = ','.join('?' for _ in row)
    tx.execute(f'INSERT INTO {table} ({names}) VALUES({placeholders})', tuple(row.values()))


def no_decrypt(blobs, message):
    return mock.patch.object(blobs, 'read', side_effect=AssertionError(message))


def scalar(db, sql):
    (value,) = db.execute(sql).fetchone()
    return value


class CandidateRecordTests(unittest.TestCase):
    def setUp(self):
        # A real store holding encrypted host bindings, case sets, a contract, the call ledger and
        # a reserved trial, every row written by the schema 3 code.
        with mock.patch.object(improvement_store, 'ensure', side_effect=install_released_schema):
            fixture = host_fixtures.HostContextTests()
            fixture.setUp()
            self.context = fixture.create()
            self.h, self.f = fixture, fixture.f
            self.request = fixture.request(self.context)
            self.trial = self.f.trials.reserve(
                self.f.owner, self.request, event_key='legacy-reserved-trial'
            )
            self.qualification = self.f.cases.reserve_qualification(
                self.f.owner,
                self.request['case_set_id'],
                self.request['pins'],
                event_key='legacy-private-qualification',
            )
        self.rs, self.assets, self.owner = self.f.rs, self.f.assets, self.f.owner
        live_target = "SELECT * FROM improvement_targets WHERE brain_id=? AND status='live'"
        with closing(self.rs._conn()) as db:
            self.target = dict(db.execute(live_target, (self.owner.brain_id,)).fetchone())
        self.rows_at_start = self.table_rows()

    def service(self):
        self.assertIsNotNone(candidate_records, 'improvement_candidate_records is missing')
        return candidate_records.CandidateRecords(self.assets)

    def upgrade(self):
        improvement_store.ensure(self.rs)

    def version(self):
        return improvement_store._schema_version(self.rs)

    def table_rows(self):
        """All rows of every improvement table and the call ledger, grouped by table."""
        tables_sql = (
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND (name LIKE 'improvement_%' OR name='agent_calls') ORDER BY name"
        )
        with closing(self.rs._conn()) as db:
            names = [name for (name,) in db.execute(tables_sql).fetchall()]
            return {
                name: [tuple(row) for row in db.execute(f'SELECT * FROM "{name}" ORDER BY rowid')]
                for name in names
                if name != 'improvement_schema'
            }

    def rows_of_old_tables(self):
        """Current rows, limited to the tables that were there before the upgrade."""
        current = self.table_rows()
        return {name: current[name] for name in self.rows_at_start}

    def state_files(self):
        # SQLite's -wal and -shm companions come and go with the last connection at a moment that
        # differs per platform. They tell nothing about the migration, so they are skipped.
        root = self.f.root
        return {
            str(path.relative_to(root))
            for path in root.rglob('*')
            if path.is_file() and not path.name.endswith(('-wal', '-shm'))
        }

    def backup_path(self, suffix):
        return self.rs.path.with_name(self.rs.path.name + suffix)

    def assert_backup_holds_schema_three(self, path):
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(scalar(db, 'SELECT version FROM improvement_schema'), 3)
            self.assertEqual(
                scalar(db, 'SELECT id FROM improvement_trials'), self.trial['trial_id']
            )

    def test_cold_reads_on_schema_three_change_nothing(self):
        service = self.service()
        files_at_start = self.state_files()
        with no_decrypt(self.assets.blobs, 'a cold metadata read decrypted a blob'):
            self.assertEqual(service.list(self.owner, EXPERIMENT), [])
            with self.assertRaises(PermissionError):
                service.get(self.owner, 'candidate-absent')
            contexts = service.contexts(self.owner, SKILL_PATH)
            self.assertEqual([row['experiment_id'] for row in contexts['items']], [EXPERIMENT])
            self.assertEqual(contexts['items'][0]['grant_status'], 'active')
        self.assertEqual(self.version(), 3)
        self.assertEqual(self.table_rows(), self.rows_at_start)
        self.assertEqual(files_at_start, self.state_files())

    def test_upgrade_keeps_the_m1_trial_history_and_backs_it_up(self):
        self.upgrade()
        self.assertEqual(
            self.version(), improvement_store.SCHEMA_VERSION, 'upgrade stopped short of candidates'
        )
        self.assertEqual(self.rows_of_old_tables(), self.rows_at_start)
        reserved = self.f.trials.get(self.owner, self.trial['trial_id'])
        self.assertEqual(reserved['status'], 'reserved')
        self.assertEqual(self.h.host.get(self.owner, EXPERIMENT), self.context)
        backup = self.backup_path('.pre-improvement-m2-experiments.bak')
        self.assertTrue(backup.is_file(), 'no full backup of the schema-3 store was kept')
        self.assert_backup_holds_schema_three(backup)
        # A second run must not reinstall triggers and must leave the backup alone.
        digest_before = hashlib.sha256(backup.read_bytes()).hexdigest()
        self.upgrade()
        self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(), digest_before)

    def test_two_racing_upgrades_take_each_backup_once(self):
        start_together = Barrier(2)
        backups_taken = []
        backup_before = self.rs._backup_before

        def recording_backup(*args):
            backups_taken.append(args)
            return backup_before(*args)

        def race(_index):
            start_together.wait()
            self.upgrade()

        with (
            mock.patch.object(self.rs, '_backup_before', side_effect=recording_backup),
            concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor,
        ):
            list(executor.map(race, (1, 2)))
        self.assertEqual(backups_taken, EXPECTED_BACKUPS)
        for _table, suffix in backups_taken:
            self.assert_backup_holds_schema_three(self.backup_path(suffix))
        self.assertEqual(self.version(), improvement_store.SCHEMA_VERSION)
        self.assertEqual(self.rows_of_old_tables(), self.rows_at_start)

    def test_a_broken_upgrade_leaves_schema_three_intact(self):
        self.assertIsNotNone(candidate_schema, 'improvement_candidate_schema is missing')
        with mock.patch.object(
            candidate_schema, 'SCHEMA', (*candidate_schema.SCHEMA, 'INVALID CANDIDATE MIGRATION')
        ):
            with self.assertRaises(sqlite3.OperationalError):
                self.upgrade()
        self.assertEqual(self.version(), 3)
        self.assertEqual(self.table_rows(), self.rows_at_start)
        self.upgrade()
        self.assertEqual(self.version(), improvement_store.SCHEMA_VERSION)

    def seed(self):
        """Write one authority, its grant and one candidate with plain SQL, so the table rules can
        be tested without the owner staging path."""
        self.upgrade()
        service = self.service()
        target, brain = self.target, self.owner.brain_id
        shared = {
            'brain_id': brain,
            'context_id': self.context['context_id'],
            'target_id': target['id'],
            'base_revision_id': target['current_revision_id'],
            'base_hash': target['source_hash'],
            'base_generation': target['generation'],
        }
        authority = {
            'id': SEEDED_AUTHORITY,
            **shared,
            'context_generation': 1,
            'kind': 'editable_region',
            'start': 0,
            'end': 1,
            'before_hash': target['source_hash'],
            'after_hash': None,
            'candidate_id': None,
            'source_authority_hash': 'd' * 64,
            'actor': self.owner.by,
            'created_at': 1.0,
        }
        candidate = {
            'id': SEEDED_CANDIDATE,
            **shared,
            'experiment_id': EXPERIMENT,
            'ordinal': 1,
            'content_hash': 'a' * 64,
            'byte_size': 10,
            'patch_hash': 'b' * 64,
            'provenance_hash': 'c' * 64,
            'authority_id': SEEDED_AUTHORITY,
            'authority_generation': 1,
            'semantic_status': 'unreviewed',
            'owner_event_key': 'seed-candidate-event',
            'created_at': 1.0,
        }
        with self.rs._Tx(self.rs) as tx:
            insert_row(tx, 'improvement_candidate_authorities', authority)
            tx.execute(
                "INSERT INTO improvement_candidate_authority_grants VALUES(?,?,1,'active',NULL)",
                (SEEDED_AUTHORITY, brain),
            )
            insert_row(tx, 'improvement_skill_candidates', candidate)
            stage_result = {'candidate_id': SEEDED_CANDIDATE}
            self.assets._event(
                tx, self.owner, 'seed-candidate-event', 'skill_candidate_stage', {}, stage_result
            )
        return service

    def test_other_brains_see_nothing_and_revoke_is_exact(self):
        service = self.seed()

        def revoke(key):
            return service.revoke_authority(
                self.owner, SEEDED_AUTHORITY, expected_generation=1, event_key=key
            )

        with no_decrypt(self.assets.blobs, 'a metadata read touched a private blob'):
            card = service.get(self.owner, SEEDED_CANDIDATE)
            self.assertEqual(card['semantic_status'], 'unreviewed')
            self.assertEqual(card['edit_authority']['status'], 'active')
            self.assertEqual(len(service.list(self.owner, EXPERIMENT)), 1)
            with self.assertRaises(PermissionError):
                service.get(self.f.other, SEEDED_CANDIDATE)
            self.assertEqual(service.list(self.f.other, EXPERIMENT), [])
            first = revoke('revoke-edit-region')
            self.assertEqual(first['status'], 'revoked')
            self.assertEqual(first['generation'], 2)
            refreshed = service.get(self.owner, SEEDED_CANDIDATE)
            self.assertEqual(refreshed['edit_authority']['status'], 'revoked')
            # Repeating the key replays the first result; a new key on the old generation conflicts.
            self.assertEqual(revoke('revoke-edit-region'), first)
            with self.assertRaises(ConflictError):
                revoke('revoke-stale-region')
        rendered = json.dumps(card)
        for field in PRIVATE_FIELDS:
            self.assertNotIn(field, rendered)
        self.assertEqual(self.h.host.get(self.owner, EXPERIMENT)['grant_status'], 'active')

    def test_candidate_and_authority_rows_are_write_once(self):
        self.seed()
        move_grant = (
            "UPDATE improvement_candidate_authority_grants SET brain_id='brain-b',status='revoked',"
            'generation=2,revoked_at=2'
        )
        with self.rs._Tx(self.rs) as tx:
            for sql in WRITE_ONCE_STATEMENTS:
                with self.subTest(statement=sql), self.assertRaises(sqlite3.IntegrityError):
                    tx.execute(sql)
            duplicate = copy_candidate('isc-duplicate', only_seeded=False)
            with self.assertRaises(sqlite3.IntegrityError):
                tx.execute(duplicate)
            with self.assertRaises(sqlite3.IntegrityError):
                tx.execute(move_grant)

    def test_context_pages_are_scoped_bounded_and_never_decrypt(self):
        service = self.service()
        with no_decrypt(self.assets.blobs, 'a context listing decrypted a binding'):
            self.assertEqual(service.contexts(self.f.other, SKILL_PATH)['items'], [])
            other_skill = service.contexts(self.owner, 'skills/other/SKILL.md')
            self.assertEqual(other_skill['items'], [])
            one = service.contexts(self.owner, SKILL_PATH, limit=1)
            self.assertEqual(len(one['items']), 1)
            self.assertNotIn('baseline_context', one['items'][0])
            for bad in BAD_PAGE_ARGS:
                with self.subTest(changes=bad), self.assertRaises(ValueError):
                    service.contexts(self.owner, SKILL_PATH, **bad)
        # Only skills have candidate contexts; an agent file is not a valid path.
        with self.assertRaises(ValueError):
            service.contexts(self.owner, 'agents/report.md')

    def test_objectives_come_only_from_an_existing_case_set_link(self):
        service = self.service()
        host = self.h
        another = host.host.create(
            self.owner,
            'experiment-another',
            host.capture['surface'],
            host.target_ids,
            source_refs=list(host.fixture_content),
            event_key='create-second-context',
        )
        contract_sql = 'SELECT * FROM improvement_contracts WHERE brain_id=?'
        with self.rs._Tx(self.rs) as tx:
            contract = tx.execute(contract_sql, (self.owner.brain_id,)).fetchone()
            link = {
                'context_id': self.context['context_id'],
                'experiment_id': EXPERIMENT,
                'contract_id': contract['id'],
                'contract_hash': contract['manifest_hash'],
                'case_set_id': self.request['case_set_id'],
                'manifest_hash': self.request['pins']['case_set_hash'],
                'counts': {'tuning': 1, 'qualification': 1, 'regression': 1},
                'grant_hash': self.context['grant_hash'],
            }
            self.assets._event(
                tx, self.owner, 'link-public-objective', 'owner_trial_case_set', {}, link
            )
        objective = json.loads(contract['contract_json'])['objective']
        with no_decrypt(self.assets.blobs, 'a listing read a private source or answer'):
            page_one = service.contexts(self.owner, SKILL_PATH, limit=1)
            page_two = service.contexts(
                self.owner, SKILL_PATH, limit=1, cursor=page_one['next_cursor']
            )
            self.assertIsNotNone(page_one['next_cursor'])
            self.assertIsNone(page_two['next_cursor'])
            rows = {row['context_id']: row for row in page_one['items'] + page_two['items']}
            linked_id = self.context['context_id']
            self.assertEqual(set(rows), {linked_id, another['context_id']})
            self.assertEqual(
                rows[linked_id]['objectives'],
                [{'contract_id': contract['id'], 'objective': objective}],
            )
            self.assertEqual(rows[another['context_id']]['objectives'], [])

    def test_a_newer_unknown_schema_is_refused_untouched(self):
        with self.rs._Tx(self.rs) as tx:
            tx.execute('UPDATE improvement_schema SET version=999')
        no_backup = AssertionError('an unknown schema version was backed up')
        with mock.patch.object(self.rs, '_backup_before', side_effect=no_backup):
            with self.assertRaisesRegex(SchemaError, 'unsupported_improvement_schema'):
                self.upgrade()
            with self.assertRaises(SchemaError):
                self.service().list(self.owner, EXPERIMENT)
        with closing(self.rs._conn()) as db:
            self.assertEqual(scalar(db, 'SELECT version FROM improvement_schema'), 999)

    def test_a_revoked_context_takes_no_new_candidate(self):
        service = self.seed()
        self.h.host.revoke(
            self.owner,
            EXPERIMENT,
            expected_generation=1,
            event_key='revoke-context-before-candidate',
        )
        # The earlier row remains as history; the database alone refuses a new one under the grant.
        kept = service.get(self.owner, SEEDED_CANDIDATE)
        self.assertEqual(kept['context_grant']['status'], 'revoked')
        with self.rs._Tx(self.rs) as tx, self.assertRaises(sqlite3.IntegrityError):
            tx.execute(copy_candidate('isc-revoked', ordinal='2', **UNLINKED))

    def test_two_ordinal_slots_take_two_candidates_but_not_three(self):
        self.seed()
        with self.rs._Tx(self.rs) as tx:
            tx.execute(copy_candidate('isc-test-2', only_seeded=False, ordinal='2', **UNLINKED))
            self.assertEqual(scalar(tx, 'SELECT COUNT(*) FROM improvement_skill_candidates'), 2)
            with self.assertRaises(sqlite3.IntegrityError):
                tx.execute(copy_candidate('isc-third', ordinal='3', **UNLINKED))

    def test_refused_revoke_and_orphan_candidate_write_nothing(self):
        service = self.seed()
        rows_before = self.table_rows()
        with self.assertRaises(PermissionError):
            service.revoke_authority(
                self.f.other,
                SEEDED_AUTHORITY,
                expected_generation=1,
                event_key='foreign-edit-revoke',
            )
        orphan = copy_candidate(
            'isc-orphan', ordinal='2', owner_event_key="'missing-owner-event'", **UNLINKED
        )
        with self.assertRaises(sqlite3.IntegrityError), self.rs._Tx(self.rs) as tx:
            tx.execute(orphan)
        self.assertEqual(self.table_rows(), rows_before)


if __name__ == '__main__':
    unittest.main()
