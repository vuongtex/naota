"""Ordinary owner task skill snapshots, exercised on the real runtime, turn context and M0
stores. Nothing here ever launches a model, a provider or a native process.

Two other test files copy setUp, new_turn, reset_turns, close_scopes, open and events off
TaskSkillScopeTests and use them as plain functions. Those methods may therefore only call one
another or module level helpers, and the attribute names they assign are part of the contract."""

from _paths import ROOT, SERVER  # noqa: F401

import contextvars
import copy
import hashlib
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from unittest.mock import patch

from cryptography.fernet import Fernet
from capability_registry import CapabilityRegistry
import context_runtime as CR
import improvement_store as IM
from improvement_blobs import AssetUnavailable, RevisionBlobs
from resonance_store import GoalStore, Principal
import skill_router  # noqa: F401
import turn_context as TC

SKILL_HEADER = (
    b'---\r\nname: Owner report\r\nname_en: English report\r\n'
    b'description: Bao cao du lieu\r\ndescription_en: Summarize selected rows\r\n'
    b'group: Reports\r\nlearn_lock: true\r\n---\r\n'
)
SESSION = 'session-owner'
NO_PROCESS_MESSAGE = 'No native/model/account commands'
HEADER_READ_LIMIT = 16384
SCOPE_MODULE = 'improvement_task_skill_scope'
PRIVATE_BODY = 'Private original body'


def load_scope_module():
    """The module under test, or None while it has not been written yet."""
    try:
        return importlib.import_module(SCOPE_MODULE)
    except ModuleNotFoundError:
        return None


def encrypted_blob_store(folder):
    """Revision blob store sealed with a throwaway Fernet key; ciphertext carries an enc: tag."""
    fernet = Fernet(Fernet.generate_key())
    return RevisionBlobs(
        folder,
        encrypt=lambda text: 'enc:' + fernet.encrypt(text.encode()).decode(),
        decrypt=lambda text: fernet.decrypt(text.removeprefix('enc:').encode()).decode(),
    )


def owner_turn_context(message_number):
    return TC.make(
        'dashboard', chat_id=SESSION, la_chu=True, session_id=SESSION, message_id=message_number
    )


def place_skill(folder, content):
    folder.mkdir(parents=True)
    skill_file = folder / 'SKILL.md'
    skill_file.write_bytes(content)
    return skill_file


def observe_only_runtime(folder):
    settings = {'context_runtime': {'mode': 'observe'}}
    return CR.ObserveRuntime(folder, settings_reader=lambda: settings)


class TaskSkillScopeTests(unittest.TestCase):
    def setUp(self):
        self.m = load_scope_module()
        self.assertIsNotNone(self.m, 'actual owned ordinary task skill snapshot missing')
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='tss-')))

        self.brain = self.root / 'brain'
        self.brain.mkdir()
        self.owner = Principal('owner', 'owner', str(self.brain))
        self.header = SKILL_HEADER
        self.original = SKILL_HEADER + b'Private original body.\r\n'
        self.path = place_skill(self.brain / 'skills' / 'report', self.original)

        blob_store = encrypted_blob_store(self.root / 'assets')
        self.assets = IM.ImprovementStore(GoalStore(self.root / 'm0.db'), blob_store)
        IM.ensure(self.assets.store)
        self.registry = self.enterContext(closing(CapabilityRegistry(self.root / 'registry')))
        self.enterContext(patch('capability_registry.get_registry', return_value=self.registry))
        self.runtime = self.enterContext(closing(observe_only_runtime(self.root / 'runtime')))

        self.turns, self.scopes = [], []
        self.trace, self.turn = self.new_turn()
        self.addCleanup(self.close_scopes)
        self.addCleanup(self.reset_turns)
        # A spawned process would mean the snapshot tried to reach a real engine.
        process_guard = AssertionError(NO_PROCESS_MESSAGE)
        self.enterContext(patch('subprocess.run', side_effect=process_guard))
        self.enterContext(patch('subprocess.Popen', side_effect=process_guard))

    def new_turn(self):
        """Open a runtime step and bind an owner turn to it; reset_turns undoes both."""
        trace = self.runtime.start_turn(SESSION, str(self.brain), 'dashboard')
        self.assertIsNotNone(trace)
        bound_trace = CR.bind_trace(trace)
        turn = TC.bind(owner_turn_context(len(self.turns) + 1))
        self.turns.append((turn, bound_trace))
        return trace, turn

    def reset_turns(self):
        while self.turns:
            turn, bound_trace = self.turns.pop()
            TC.reset(turn)
            CR.reset_trace(bound_trace)

    def close_scopes(self):
        for opened in self.scopes:
            opened.close()

    def open(self, **overrides):
        assets = overrides.pop('assets', self.assets)
        principal = overrides.pop('principal', self.owner)
        arguments = {'turn_token': self.turn, 'runtime': self.runtime, 'trace': self.trace}
        opened = self.m.TaskSkillScope.open(assets, principal, **{**arguments, **overrides})
        self.scopes.append(opened)
        return opened

    def events(self, operation):
        sql = 'SELECT * FROM improvement_events WHERE operation=?'
        with closing(self.assets.store._conn()) as history:
            return [dict(row) for row in history.execute(sql, (operation,))]

    def set_runtime_column(self, table, row_id, column, value):
        """Replace one field of a runtime row and hand back the value it held before."""
        with self.runtime._lock:
            shared = self.runtime._conn()  # one connection is shared by the whole runtime
            (old_value,) = shared.execute(
                f'SELECT {column} FROM {table} WHERE id=?', (row_id,)
            ).fetchone()
            with shared:
                shared.execute(f'UPDATE {table} SET {column}=? WHERE id=?', (value, row_id))
        return old_value

    def body_pin_events(self):
        return self.events('ordinary_task_skill_asset')

    def scope_events(self):
        return self.events('ordinary_task_skill_scope')

    def assert_unavailable(self, action, *args, **kwargs):
        self.assertRaises(self.m.ScopeUnavailable, action, *args, **kwargs)

    def next_task(self):
        self.trace, self.turn = self.new_turn()

    def rename_in_skill(self, old, new):
        self.path.write_bytes(self.original.replace(old, new))

    def blob_file(self, digest):
        return self.assets.blobs._path(self.owner.brain_id, digest)

    def test_manifests_are_translated_frozen_and_copied_without_touching_the_registry(
        self,
    ):
        revision_at_start = self.registry.revision(self.brain)
        snapshot = self.open()
        in_english = snapshot.manifests(lang='en')
        self.assertEqual(in_english[0]['name'], 'English report')
        self.assertEqual(in_english[0]['description'], 'Summarize selected rows')
        self.assertEqual(snapshot.manifests()[0]['description'], 'Bao cao du lieu')
        # The caller owns its copy: changing it leaves the frozen snapshot alone.
        in_english[0]['name'] = 'caller mutation'
        self.assertEqual(snapshot.manifests(lang='en')[0]['name'], 'English report')
        self.assertEqual(len(snapshot.inventory_hash), 64)
        self.assertIn(snapshot.inventory_hash, snapshot.registry_revision)
        self.assertEqual(self.registry.revision(self.brain), revision_at_start)
        self.assertEqual(len(self.scope_events()), 1)
        self.assertEqual(self.body_pin_events(), [], 'discovery must not pin any body')

    def test_open_refuses_forged_tokens_copied_traces_and_other_principals(self):
        bad_openings = [
            {'turn_token': TC.current()},
            {'turn_token': TC.Token(None, self.turn._binding)},
            {'trace': copy.copy(self.trace)},
            {'principal': Principal('agent', 'owner', str(self.brain))},
            {'principal': Principal('owner', 'owner', str(self.root / 'foreign'))},
        ]
        for opening in bad_openings:
            with self.subTest(changes=list(opening)):
                self.assert_unavailable(self.open, **opening)
        self.assertEqual(self.scope_events(), [])

    def test_open_needs_the_live_task_and_step_rows_of_this_brain_and_session(self):
        task, step = self.trace.task_id, self.trace.step_id
        for table, row_id, column, bad_value in (
            ('runtime_tasks', task, 'status', 'COMPLETED'),
            ('runtime_tasks', task, 'brain', str(self.root / 'foreign')),
            ('runtime_tasks', task, 'session_id', 'foreign'),
            ('runtime_steps', step, 'status', 'COMPLETED'),
            ('runtime_steps', step, 'task_id', None),
        ):
            if column == 'task_id':
                # The foreign key only accepts a real task, so borrow someone else's.
                bad_value = self.runtime.start_turn('other', str(self.brain), 'dashboard').task_id
            good_value = self.set_runtime_column(table, row_id, column, bad_value)
            with self.subTest(table=table, column=column):
                try:
                    self.assert_unavailable(self.open)
                finally:
                    self.set_runtime_column(table, row_id, column, good_value)

    def test_first_read_is_pinned_for_the_task_and_a_new_task_sees_the_edit(self):
        snapshot = self.open()
        first = snapshot.read('report')
        self.assertEqual(first.content, self.original)
        self.assertEqual(first.content_hash, hashlib.sha256(self.original).hexdigest())
        updated = self.header + b'New ordinary baseline body.\r\n'
        self.path.write_bytes(updated)
        self.assertEqual(snapshot.read('report'), first)
        self.assertEqual(
            self.open().read('report'),
            first,
            'second facade of same actual task shares durable first pin',
        )
        self.next_task()
        self.assertEqual(self.open().read('report').content, updated)

    def test_header_drift_or_a_wrong_expected_manifest_blocks_the_read(self):
        snapshot = self.open()
        wrong_manifest = {**snapshot.manifests()[0], 'frontmatter_hash': 'f' * 64}
        self.assert_unavailable(snapshot.read, 'report', expected_manifest=wrong_manifest)
        self.rename_in_skill(b'Bao cao du lieu', b'Changed objective')
        self.assert_unavailable(snapshot.read, 'report')
        self.assertEqual(self.body_pin_events(), [])

    def test_disabling_the_skill_or_shadowing_it_blocks_even_a_pinned_read(self):
        snapshot = self.open()
        snapshot.read('report')
        parked = self.brain / 'skills' / '.disabled' / 'report'
        parked.mkdir(parents=True)
        self.path.replace(parked / 'SKILL.md')
        shadow = self.brain / '.claude' / 'skills' / 'report' / 'SKILL.md'
        shadow.parent.mkdir(parents=True)
        shadow.write_bytes(self.original)
        self.assert_unavailable(snapshot.read, 'report')

    def test_finished_task_tampered_trace_or_dead_turn_cannot_use_a_scope(self):
        finished = self.open()
        finished.read('report')
        self.runtime.finish(self.trace)
        self.assert_unavailable(finished.read, 'report')

        self.next_task()
        live = self.open()
        with patch.object(self.trace, 'session_id', 'foreign'):
            self.assert_unavailable(live.manifests)

        self.turn._binding.alive = False
        self.assert_unavailable(live.read, 'report')

    def test_bound_scope_lookup_fails_closed_for_other_brains_and_closed_scopes(self):
        lookup = self.m.current
        self.assertIsNone(lookup(self.brain))
        snapshot = self.open()
        token = self.m.bind(snapshot)
        try:
            self.assertIs(lookup(self.brain), snapshot)
            self.assert_unavailable(lookup, self.root / 'other')
            copied = contextvars.copy_context()
            snapshot.close()
            self.assert_unavailable(copied.run, lookup, self.brain)
        finally:
            self.m.reset(token)
        self.assertIsNone(lookup(self.brain))

    def test_parallel_reads_store_one_sealed_pin_and_receipt_checks_the_blob(
        self,
    ):
        snapshot = self.open()
        contexts = (contextvars.copy_context(), contextvars.copy_context())
        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.map(lambda ctx: ctx.run(snapshot.read, 'report'), contexts)
        self.assertEqual(first, second)
        pins = self.body_pin_events()
        self.assertEqual(len(pins), 1)
        pin_json = pins[0]['result_json']
        self.assertNotIn(PRIVATE_BODY, pin_json)
        sealed_text = self.blob_file(json.loads(pin_json)['blob_hash']).read_text()
        self.assertTrue(sealed_text.startswith('enc:'))
        self.assertNotIn(PRIVATE_BODY, sealed_text)

        snapshot.close()

        def receipt():
            return self.m.TaskSkillScope.read_receipt(
                self.assets, self.owner, snapshot.scope_id, 'report'
            )

        content_hash = receipt()['content_hash']
        self.assertEqual(content_hash, first.content_hash)
        self.blob_file(content_hash).unlink()
        self.assertRaises(AssetUnavailable, receipt)

    def test_inventory_reads_a_small_header_window_and_pins_no_body(self):
        huge_body = b'SECRET_BODY_' * 10000
        self.path.write_bytes(self.header + huge_body)
        read_sizes = []
        genuine_open = self.m.open_skill_source

        class ReadSpy:
            """File stand-in that notes how many bytes each read() asked for."""

            def __init__(self, handle):
                self.handle = handle

            def fileno(self):
                return self.handle.fileno()

            def read(self, size=-1):
                read_sizes.append(size)
                return self.handle.read(size)

        @contextmanager
        def spying_open(*args):
            with genuine_open(*args) as handle:
                yield ReadSpy(handle)

        with patch.object(self.m, 'open_skill_source', spying_open):
            self.open()
        self.assertTrue(read_sizes)
        self.assertTrue(all(0 < size <= HEADER_READ_LIMIT for size in read_sizes), read_sizes)
        self.assertEqual(self.body_pin_events(), [])

    def test_skill_file_symlinked_outside_the_brain_blocks_the_scope(self):
        elsewhere = self.root / 'outside.md'
        elsewhere.write_bytes(self.original)
        self.path.unlink()
        try:
            self.path.symlink_to(elsewhere)
        except OSError as error:
            self.skipTest('file symlink unavailable: ' + str(getattr(error, 'winerror', None)))
        self.assert_unavailable(self.open)
        self.assertEqual(self.scope_events(), [])

    def test_turn_ending_while_the_pin_is_sealed_publishes_no_event(self):
        snapshot = self.open()
        genuine_write = self.assets.blobs.write

        def seal_then_kill_turn(brain, content):
            sealed_digest = genuine_write(brain, content)
            if content == self.original:
                self.turn._binding.alive = False
            return sealed_digest

        with patch.object(self.assets.blobs, 'write', side_effect=seal_then_kill_turn):
            self.assert_unavailable(snapshot.read, 'report')
        self.assertEqual(self.body_pin_events(), [])

    def test_two_tasks_keep_their_own_names_without_a_global_refresh(
        self,
    ):
        older = self.open()
        older_context = contextvars.copy_context()
        self.rename_in_skill(b'English report', b'Other English name')
        self.next_task()
        newer = self.open()
        self.assertNotEqual(older.inventory_hash, newer.inventory_hash)
        older_english = older_context.run(older.manifests, lang='en')
        self.assertEqual(older_english[0]['name'], 'English report')
        self.assertEqual(newer.manifests(lang='en')[0]['name'], 'Other English name')
        self.assertEqual(
            older_context.run(older.manifests)[0]['description'],
            newer.manifests()[0]['description'],
        )


if __name__ == '__main__':
    unittest.main()
