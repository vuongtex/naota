"""Checks for RecipeSnapshot, the private on-disk projection of improvement recipes.

Every case opens a fresh snapshot under a throwaway owner root and looks at three things: what it
writes, what it hands back and what it refuses, including when the experience shelf underneath
is made to misbehave on purpose.
"""

import copy, hashlib, importlib.util, json, os
from pathlib import Path
import subprocess, tempfile, threading, unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

# Every state folder NAOTA could reach must live in a scratch tree before the module is imported.
SANDBOX = Path(tempfile.mkdtemp(prefix='recipe-tests-'))
for env_name, child in (
    ('NAOTA_STATE_DIR', 'state'),
    ('BRAINS_DIR', 'brains'),
    ('OBSIDIAN_VAULT_PATH', 'vault'),
    ('BRAIN_PATH', 'brain'),
    ('SOURCES_PATH', 'sources'),
):
    os.environ[env_name] = str(SANDBOX / child)

snapshot_module = (
    importlib.import_module('improvement_recipe_snapshot')
    if importlib.util.find_spec('improvement_recipe_snapshot')
    else None
)

VENDOR_VERBS = ('store', 'write_index', 'entry_files', 'keep_only', 'drop')
VERDICTS = ('helped', 'hurt', 'no_observed_effect', 'confounded', 'untested')
PUBLISHED_KEYS = (
    'snapshot_hash',
    'entries',
    'index_text',
    'coverage',
    'authority_status',
    'business_proof',
)

# One bad field per recipe; replace() must refuse each of them on its own.
FIELD_FAULTS = (
    ('manifest_hash', 'A' * 64),
    ('verdict', 'proved'),
    ('surface', {}),
    ('root', 'C:/outside'),
    ('cue', '\0'),
    ('cue', 'é' * 501),
    ('procedure', 'a' * 16385),
    ('evidence_summary', 'a' * 8193),
    ('confidence_basis', 'a' * 4097),
    ('procedure', 'Bearer abcdefghijklmnop'),
    ('cue', 'deterministic_eval_summary'),
    ('evidence_summary', '"passed_count"'),
)
UNSAFE_RECIPE_IDS = ('../out', 'C:\\escape', '\\\\host\\share', 'x:ads', '\\\\?\\C:\\x', '/tmp/x')
BAD_IDENTITY_CHANGES = (
    {'brain_id': ''},
    {'brain_id': 'é' * 501},
    {'brain_id': '\0'},
    {'scope_hash': '0' * 63},
    {'engine_config_hash': 'A' * 64},
    {'language': 'fr'},
    {'root': 'C:/outside'},
    {'surface': object()},
)


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def identity_kwargs(**changes):
    base = dict(
        brain_id='private-brain-name',
        scope_hash=digest('scope'),
        engine_config_hash=digest('engine'),
        language='vi',
    )
    base.update(changes)
    return base


def make_recipe(index=1, verdict='untested'):
    return {
        'recipe_id': f'recipe_{index}',
        'manifest_hash': digest(str(index)),
        'cue': 'Khi cần kiểm tra',
        'procedure': 'Đọc đầu vào.\nGiữ bằng chứng.\r\nXong.\n',
        'evidence_summary': 'Only the supplied observation.',
        'verdict': verdict,
        'confidence_basis': 'Fixture observation; no causal upgrade.',
    }


def refused_inputs():
    """Yield every argument replace() has to turn down, one fault per value."""
    yield from ('NO_ENTRY', 'Use a method', {})
    shared = make_recipe()
    yield [shared, shared]
    yield [make_recipe(index) for index in range(4)]
    for field, value in FIELD_FAULTS:
        yield [{**make_recipe(), field: value}]
    for recipe_id in UNSAFE_RECIPE_IDS:
        yield [{**make_recipe(), 'recipe_id': recipe_id}]


class RecipeSnapshotBehaviour(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(
            snapshot_module, msg='The actual experience-shelf private snapshot is not implemented'
        )
        self.store = snapshot_module.RecipeSnapshot(**identity_kwargs())
        self.addCleanup(self.store.close)

    # helpers

    def publish(self, *indexes):
        return self.store.replace([make_recipe(index) for index in indexes])

    def vendor(self):
        return self.store._library

    def vendor_trap(self, verb, message):
        """Patch an ExperienceShelf verb so that reaching it fails the test loudly."""
        return patch.object(snapshot_module.ExperienceShelf, verb, side_effect=AssertionError(message))

    def refuses(self, call, error=RuntimeError):
        with self.assertRaises(error):
            call()

    def assert_dead(self):
        self.refuses(self.store.read)
        self.refuses(lambda: self.store.replace([]))

    # publishing and reading back

    def test_first_publication_round_trips_tree_index_and_unicode(self):
        source = make_recipe()
        result = self.store.replace([source])
        self.assertEqual(result, self.store.read())
        self.assertEqual(set(result), set(PUBLISHED_KEYS))
        self.assertEqual(result['coverage'], 'derived_snapshot')
        self.assertEqual(result['authority_status'], 'not_checked')
        self.assertIs(result['business_proof'], False)

        entry = result['entries'][0]
        self.assertEqual({key: entry[key] for key in source}, source)
        self.assertEqual(list(entry['tree'].values()), [source['procedure']])
        lesson_text = entry['experience_text']
        # The CRLF inside the procedure is normalised to a bare newline in the lesson.
        for fragment in (
            '## Transferable lesson',
            '- **lesson**: Procedure:\nĐọc đầu vào.\nGiữ bằng chứng.\nXong.\n',
            'untested',
        ):
            self.assertIn(fragment, lesson_text)
        for fragment in ('1 skills; 0 always-on chars', source['cue']):
            self.assertIn(fragment, result['index_text'])
        # What comes back may name neither the private brain nor the folder on disk.
        as_json = json.dumps(result)
        for secret in ('private-brain-name', str(self.store._root)):
            self.assertNotIn(secret, as_json)
        self.assertTrue(
            all(
                tree_path.startswith('procedures/recipe-') and tree_path.endswith('/SKILL.md')
                for tree_path in entry['tree']
            )
        )

    def test_narrowing_then_emptying_the_inventory(self):
        trio = [make_recipe(index) for index in range(3)]
        self.store.replace(trio)
        self.assertEqual(len(self.store.read()['entries']), 3)

        narrowed = self.store.replace(trio[1:2])
        self.assertEqual([entry['recipe_id'] for entry in narrowed['entries']], ['recipe_1'])
        self.assertEqual(len(self.vendor().entry_names()), 1)

        cleared = self.store.replace([])
        self.assertEqual(cleared['entries'], [])
        self.assertEqual(self.vendor().entry_names(), [])
        self.assertIsNone(self.vendor().improver_dir())
        self.assertIn('empty', cleared['index_text'])
        self.assertEqual(cleared, self.store.read())

    def test_every_verdict_is_stored_exactly_as_given(self):
        for verdict in VERDICTS:
            entry = self.store.replace([make_recipe(verdict=verdict)])['entries'][0]
            self.assertEqual(entry['verdict'], verdict)
            self.assertIn(f'verdict: {verdict}', entry['experience_text'])

    def test_scribbling_on_input_or_output_leaves_snapshot_alone(self):
        inputs = [make_recipe()]
        first = self.store.replace(inputs)
        frozen = copy.deepcopy(first)
        inputs[0]['procedure'] = 'Changed'
        inputs.clear()
        handed_back = first['entries'][0]
        handed_back['tree'].clear()
        handed_back['cue'] = 'Changed'
        self.assertEqual(self.store.read(), frozen)

    def test_identity_drives_the_hash_and_twins_agree(self):
        with snapshot_module.RecipeSnapshot(**identity_kwargs()) as twin:
            # Same identity, separate folder, identical outcome.
            self.assertNotEqual(twin._root, self.store._root)
            self.assertEqual(twin.replace([make_recipe()]), self.store.replace([make_recipe()]))
        other = digest('other')
        for change in (
            {'brain_id': 'other'},
            {'scope_hash': other},
            {'engine_config_hash': other},
            {'language': 'en'},
        ):
            with snapshot_module.RecipeSnapshot(**identity_kwargs(**change)) as neighbour:
                their_hash = neighbour.replace([make_recipe()])['snapshot_hash']
                self.assertNotEqual(their_hash, self.store.read()['snapshot_hash'])

    # refusals that must not disturb the published state

    def test_refused_replacement_keeps_the_last_good_snapshot(self):
        baseline = self.publish(1)
        for bad in refused_inputs():
            with self.subTest(invalid=repr(bad)[:100]):
                self.assertRaises((TypeError, ValueError), self.store.replace, bad)
                self.assertEqual(self.store.read(), baseline)

    def test_values_exactly_at_each_limit_and_blank_values_are_kept(self):
        # One byte over each of these limits is in FIELD_FAULTS above.
        limits = {
            'cue': 'é' * 500,
            'procedure': 'x' * 16384,
            'evidence_summary': 'x' * 8192,
            'confidence_basis': 'x' * 4096,
        }
        self.assertEqual(len(self.store.replace([{**make_recipe(), **limits}])['entries']), 1)
        blanks = dict.fromkeys(limits, '')
        kept = self.store.replace([{**make_recipe(), **blanks}])['entries'][0]
        self.assertEqual(kept['procedure'], '')

    def test_colliding_generated_names_stop_before_the_vendor_runs(self):
        baseline = self.publish(1)
        one_name = patch.object(snapshot_module, '_name', return_value='a' * 32)
        with one_name, self.vendor_trap('keep_only', 'vendor reached'):
            self.assertRaises(ValueError, self.publish, 2, 3)
        self.assertEqual(self.store.read(), baseline)

    def test_escaped_newlines_count_against_the_combined_limit(self):
        baseline = self.publish(1)
        # A newline costs one byte raw and two once escaped, so three of these overflow together.
        bloated = [{**make_recipe(index), 'procedure': '\n' * 16384} for index in range(3)]
        self.assertRaises(ValueError, self.store.replace, bloated)
        self.assertEqual(self.store.read(), baseline)

    def test_bad_identity_root_or_surface_cannot_open_a_snapshot(self):
        base = identity_kwargs(brain_id='brain', language='en')
        for change in BAD_IDENTITY_CHANGES:
            with self.subTest(changed=change), self.assertRaises((ValueError, TypeError)):
                snapshot_module.RecipeSnapshot(**{**base, **change})

    # the experience shelf underneath

    def test_the_real_library_verbs_are_all_exercised(self):
        seen = set()

        def recorder_for(verb):
            genuine = getattr(snapshot_module.ExperienceShelf, verb)

            def recorder(library, *args, **kwargs):
                seen.add(verb)
                return genuine(library, *args, **kwargs)

            return recorder

        for verb in VENDOR_VERBS:
            spy = patch.object(snapshot_module.ExperienceShelf, verb, recorder_for(verb))
            spy.start()
            self.addCleanup(spy.stop)
        self.publish(1, 2, 3)
        self.publish(2)
        self.publish()
        self.assertEqual(seen, set(VENDOR_VERBS))

    def test_library_rejects_grader_markers_and_ignores_empty_experience(self):
        from improvement_verdict_guard import VERDICT_MARKERS

        snapshot_before = self.store.read()
        entry_name = snapshot_module._name(make_recipe())
        skill = f'procedures/recipe-{entry_name}/SKILL.md'
        library = self.vendor()
        for marker in VERDICT_MARKERS:
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                library.store(
                    entry_name,
                    {skill: marker},
                    experience={'cue': 'cue', 'lesson': 'lesson', 'evidence': 'evidence'},
                )
        # Nothing to record means add() returns without touching anything.
        for nothing in ('NO_ENTRY', {}):
            self.assertIsNone(library.store(entry_name, {skill: 'plain'}, experience=nothing))
        self.assertEqual(self.store.read(), snapshot_before)
        self.assertEqual(library.entry_names(), [])

    def test_vendor_failing_after_it_wrote_kills_the_snapshot(self):
        self.publish(1)
        genuine_add = snapshot_module.ExperienceShelf.store

        def add_and_break(library, *args, **kwargs):
            genuine_add(library, *args, **kwargs)
            raise OSError('the vendor wrote, then the test broke it')

        with patch.object(snapshot_module.ExperienceShelf, 'store', add_and_break):
            self.assertRaises(OSError, self.publish, 2)
        self.assertEqual(self.store._entries, [])
        self.assert_dead()

    def test_index_changing_under_a_read_is_never_published(self):
        self.publish(1)
        index_path = self.vendor().index_path
        self.addCleanup(index_path.write_bytes, index_path.read_bytes())
        genuine_tree_of = snapshot_module.ExperienceShelf.entry_files

        def tree_of_and_scribble(library, *args, **kwargs):
            tree = genuine_tree_of(library, *args, **kwargs)
            index_path.write_text('unexpected index mutation', encoding='utf-8')
            return tree

        with patch.object(snapshot_module.ExperienceShelf, 'entry_files', tree_of_and_scribble):
            self.refuses(self.store.read)
        self.assertEqual(self.store._entries, [])

    def test_a_silently_skipped_forget_never_yields_a_mixed_inventory(self):
        pair = [make_recipe(1), make_recipe(2)]
        self.store.replace(pair)
        planned = self.store._paths(pair)
        genuine_rmtree = snapshot_module.shutil.rmtree

        def rmtree_ignoring_quiet_calls(path, *args, **kwargs):
            # ExperienceShelf.drop passes ignore_errors=True; exactly those calls now do nothing.
            if not kwargs.get('ignore_errors'):
                return genuine_rmtree(path, *args, **kwargs)
            return None

        quiet_rmtree = patch.object(snapshot_module.shutil, 'rmtree', rmtree_ignoring_quiet_calls)
        try:
            with quiet_rmtree, self.assertRaises(RuntimeError):
                self.publish(3)
            self.assertEqual(self.store._entries, [])
            self.refuses(self.store.read)
            self.store.close()
            self.assertFalse(self.store._root.exists())
        finally:
            # On a failure the leftovers are whitelisted so the cleanup close can still run.
            if self.store._root.exists():
                self.store._allowed |= planned

    # tampering with files on disk

    def test_tree_reader_rejects_bytes_that_are_not_utf8(self):
        import improvement_surface_tree as harness_tree

        self.publish(1)
        skill_md = next(self.store._root.rglob('SKILL.md'))
        self.addCleanup(skill_md.write_bytes, skill_md.read_bytes())
        skill_md.write_bytes(b'\xff')
        folder = self.vendor().entry_path(snapshot_module._name(make_recipe()))
        self.assertRaises(
            UnicodeDecodeError, harness_tree.load_files, snapshot_module._SURFACE, folder / 'harness'
        )

    def test_edited_skill_file_poisons_before_the_vendor_is_called(self):
        self.publish(1)
        skill_md = next(self.store._root.rglob('SKILL.md'))
        skill_md.write_text('unexpected mutation', encoding='utf-8')
        with self.vendor_trap('store', 'must reject before vendor'), self.assertRaises(RuntimeError):
            self.publish(2)
        self.refuses(self.store.read)
        # Closing is refused as well until the original bytes are restored.
        self.refuses(self.store.close)
        skill_md.write_bytes(make_recipe()['procedure'].encode('utf-8'))

    def test_stray_file_blocks_read_and_close_and_is_left_in_place(self):
        stray = self.store._root / 'unexpected.txt'
        stray.write_text('outside planned inventory', encoding='utf-8')
        self.refuses(self.store.read)
        self.refuses(self.store.close)
        self.assertTrue(stray.exists())
        stray.unlink()

    def test_root_is_locked_down_before_the_vendor_writes_anything(self):
        genuine_private = snapshot_module._private_directory
        granted, denied = [], []

        def lock_empty_root(folder):
            self.assertFalse(any(folder.iterdir()))
            granted.append(folder)
            return genuine_private(folder)

        def deny_empty_root(folder):
            self.assertFalse(any(folder.iterdir()))
            denied.append(folder)
            raise OSError('permissions denied')

        identity = identity_kwargs(brain_id='permissions', language='en')
        with patch.object(snapshot_module, '_private_directory', lock_empty_root):
            with snapshot_module.RecipeSnapshot(**identity) as locked:
                locked.replace([make_recipe()])
                if os.name != 'nt':
                    self.assertEqual(locked._root.stat().st_mode & 0o777, 0o700)
        self.assertEqual(len(granted), 1)

        with patch.object(snapshot_module, '_private_directory', deny_empty_root):
            self.assertRaises(OSError, snapshot_module.RecipeSnapshot, **identity)
        self.assertEqual(len(denied), 1)
        self.assertFalse(denied[0].exists())

    def test_swapped_root_folder_is_refused_and_its_file_survives(self):
        real_root = self.store._root
        parked = real_root.with_name(f'{real_root.name}-saved')
        # Move the real folder aside and put a look-alike with a must-keep file in its place.
        real_root.rename(parked)
        real_root.mkdir()
        keeper = real_root / 'sentinel.txt'
        keeper.write_text('keep', encoding='utf-8')

        def put_back():
            keeper.unlink()
            real_root.rmdir()
            parked.rename(real_root)

        self.addCleanup(put_back)
        self.refuses(self.store.read)
        self.refuses(self.store.close)
        self.assertEqual(keeper.read_text(encoding='utf-8'), 'keep')

    # closing

    def test_failed_close_reports_the_error_and_can_be_retried(self):
        self.publish(1)
        root = self.store._root
        with patch.object(snapshot_module.shutil, 'rmtree', side_effect=OSError('cleanup denied')):
            self.refuses(self.store.close, OSError)
        self.assertTrue(root.exists())
        self.refuses(self.store.read)
        self.store.close()
        self.assertFalse(root.exists())
        # Closing again after a clean close does nothing.
        self.store.close()

    def test_half_finished_close_keeps_the_rest_and_can_be_retried(self):
        self.publish(1)
        index_path = self.vendor().index_path
        saved = index_path.read_bytes()

        def drop_index_then_fail(folder):
            self.assertEqual(folder, self.store._root)
            index_path.unlink()
            raise OSError('injected partial cleanup')

        try:
            with patch.object(snapshot_module.shutil, 'rmtree', drop_index_then_fail):
                self.refuses(self.store.close, OSError)
            self.refuses(self.store.read)
            self.store.close()
            self.assertFalse(self.store._root.exists())
        finally:
            if self.store._root.exists() and not index_path.exists():
                index_path.write_bytes(saved)

    def test_close_waits_for_a_replace_already_inside_the_vendor(self):
        entered, release, closed = (threading.Event() for _ in range(3))
        results, failures = [], []
        genuine_add = snapshot_module.ExperienceShelf.store

        def blocking_add(library, *args, **kwargs):
            entered.set()
            if not release.wait(15):
                raise AssertionError('the test never released add')
            return genuine_add(library, *args, **kwargs)

        def thread_running(work):
            def body():
                try:
                    work()
                except BaseException as error:
                    failures.append(error)

            return threading.Thread(target=body)

        def close_and_flag():
            self.store.close()
            closed.set()

        writer = thread_running(lambda: results.append(self.publish(1)))
        closer = thread_running(close_and_flag)
        def race_close_against_replace():
            writer.start()
            self.assertTrue(entered.wait(15))
            closer.start()
            # The close has to queue behind the replace instead of cutting in.
            self.assertFalse(closed.wait(0.1))

        with patch.object(snapshot_module.ExperienceShelf, 'store', blocking_add):
            try:
                race_close_against_replace()
            finally:
                release.set()
                for worker in (writer, closer):
                    if worker.ident:  # the closer never started if the writer stalled
                        worker.join(20)
        for worker in (writer, closer):
            self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])
        self.assertEqual(len(results), 1)
        self.assertTrue(closed.is_set())
        self.assertFalse(self.store._root.exists())
        self.assert_dead()

    # links pointing out of the root

    def assert_link_is_not_followed(self, junction):
        self.publish(1)
        with tempfile.TemporaryDirectory(prefix='outside-') as outside_dir:
            keeper = Path(outside_dir) / 'sentinel.txt'
            keeper.write_text('keep', encoding='utf-8')
            escape = self.store._root / 'escape'
            if junction:
                made = subprocess.run(
                    ['cmd', '/c', 'mklink', '/J', str(escape), outside_dir],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
                remove_link = escape.rmdir
            else:
                escape.symlink_to(outside_dir, target_is_directory=True)
                remove_link = escape.unlink
            try:
                with self.vendor_trap('keep_only', 'vendor reached'), self.assertRaises(RuntimeError):
                    self.store.replace([])
                self.refuses(self.store.close)
                # Had the link been followed, this file would be gone.
                self.assertEqual(keeper.read_text(encoding='utf-8'), 'keep')
            finally:
                remove_link()

    @unittest.skipUnless(os.name == 'nt', 'junctions only exist on Windows')
    def test_windows_junction_out_of_the_root_is_refused(self):
        self.assert_link_is_not_followed(junction=True)

    @unittest.skipIf(os.name == 'nt', 'symlink case is covered on POSIX only')
    def test_posix_symlink_out_of_the_root_is_refused(self):
        self.assert_link_is_not_followed(junction=False)

    # the shelf itself, on a fixed sample (expected text was produced by the earlier code)

    def test_library_writes_the_same_files_for_the_sample_dataset(self):
        import improvement_surface_tree as harness_tree
        import improvement_experience_library as library

        dash = '\u2014'
        surface = harness_tree.EditableLayout(
            label='sample',
            pinned_files=('AGENTS.md',),
            skills_root='skills',
            plugins_root='plugins',
            hooks_path='hooks.json',
        )
        holder = tempfile.TemporaryDirectory(prefix='library-sample-')
        self.addCleanup(holder.cleanup)
        root = Path(holder.name)
        shelf = library.ExperienceShelf(root, 'Kế toán / Thuế', surface)
        tree = {
            'AGENTS.md': 'Always\n',
            'skills/check/SKILL.md': 'Step one.\r\nStep two.\n',
            'scripts/run.py': 'print(1)\n',
            'hooks.json': '{}',
            'plugins/p.ts': 'x',
            'notes.txt': 'off surface',
        }
        lesson = {
            'cue': ' When totals differ ',
            'lesson': 'Recount first.\nThen sum.',
            'evidence': 'Two runs.',
            'confidence': 'medium',
            'edits': ' Added a recount step. ',
        }
        first = shelf.store(
            'alpha/one', tree, why=' Fewer misses. ', label='cand-2', run_id='r7', experience=lesson
        )
        short = dict(cue='c', lesson='l', evidence='e')
        second = shelf.store('beta', {'skills/a/SKILL.md': 'A'}, experience=short)
        blank_cue = dict(cue=' ', lesson='l', evidence='e')
        self.assertIsNone(shelf.store('gamma', {'skills/a/SKILL.md': 'A'}, experience=blank_cue))
        self.assertEqual(first.relative_to(root).as_posix(), 'Kế toán__Thuế/harnesses/alpha__one')
        self.assertEqual(second.relative_to(root).as_posix(), 'Kế toán__Thuế/harnesses/beta')
        self.assertEqual(shelf.entry_names(), ['alpha__one', 'beta'])
        kept_tree = {key: value for key, value in tree.items() if key != 'notes.txt'}
        self.assertEqual(shelf.entry_files('alpha/one'), kept_tree)

        census = '1 skills, 1 scripts, 1 hooks, 1 plugins; 7 always-on chars'
        self.assertEqual(
            (first / 'EXPERIENCE.md').read_text(encoding='utf-8'),
            '# alpha/one\n\n- adopted: `cand-2`  (run `r7`)\n'
            f'- components: {census}\n\n'
            '## Why this was chosen\nFewer misses.\n\n'
            '## What each edit did\nAdded a recount step.\n\n'
            '## Transferable lesson\n- **cue**: When totals differ\n'
            '- **lesson**: Recount first.\nThen sum.\n- **evidence**: Two runs.\n'
            '- **confidence**: medium\n',
        )
        self.assertEqual(
            (second / 'EXPERIENCE.md').read_text(encoding='utf-8'),
            '# beta\n\n- adopted: ``\n- components: 1 skills; 0 always-on chars\n\n'
            '## Transferable lesson\n- **cue**: c\n- **lesson**: l\n- **evidence**: e\n',
        )

        intro = (
            'Every entry below is a past task from this same domain whose harness was adopted. It'
            ' keeps the complete component tree and the reason it was picked. Scan this list'
            ' first, then open only the entries that fit the task at hand.'
        )
        head = f'# Library {dash} Kế toán / Thuế\n\n{intro}\n\n'
        alpha = (
            '## `harnesses/alpha__one/`\n'
            f'- harness: `harnesses/alpha__one/harness/` {dash} {census}\n'
            '- why:     `harnesses/alpha__one/EXPERIENCE.md`\n- cue:     When totals differ\n\n'
        )
        beta = (
            '## `harnesses/beta/`\n'
            f'- harness: `harnesses/beta/harness/` {dash} 1 skills; 0 always-on chars\n'
            '- why:     `harnesses/beta/EXPERIENCE.md`\n- cue:     c\n'
        )
        self.assertEqual(shelf.index_path.read_text(encoding='utf-8'), head + alpha + beta)
        shelf.keep_only(['beta'])
        self.assertEqual(shelf.index_path.read_text(encoding='utf-8'), head + beta)
        shelf.drop(['beta', 'missing'])
        empty = f'_(empty {dash} this is the first task in this domain)_'
        self.assertEqual(shelf.index_path.read_text(encoding='utf-8'), head + empty)
        self.assertIsNone(shelf.improver_dir())


def sample_surface(**changes):
    """A small surface with skills, sub-agents, scripts, one plugin folder and a hooks file."""
    import improvement_surface_tree as harness_tree

    fields = dict(
        label='sample',
        pinned_files=('AGENTS.md', 'docs/RULES.md'),
        skills_root='skills',
        plugins_root='plugins',
        hooks_path='hooks.json',
        readme_stubs=(('skills/README.md', 'stub skills\n'),),
    )
    fields.update(changes)
    return harness_tree.EditableLayout(**fields)


class HarnessTreeAndMarkerBehaviour(unittest.TestCase):
    """The tree and marker modules under the shelf, pinned by behaviour (they had hash pins)."""

    def folder(self):
        holder = tempfile.TemporaryDirectory(prefix='harness-tree-')
        self.addCleanup(holder.cleanup)
        return Path(holder.name)

    def test_paths_are_cleaned_and_escapes_refused(self):
        import improvement_surface_tree as harness_tree

        for raw, clean in (
            (' ./a\\b/ ', 'a/b'),
            ('././x.md', 'x.md'),
            ('skills/a/SKILL.md', 'skills/a/SKILL.md'),
            ('a//b', 'a//b'),
            ('', ''),
        ):
            self.assertEqual(harness_tree.clean_relpath(raw), clean, raw)
        for raw in ('/etc/x', '\\x', 'a/../b', '..', 'a\\..\\b'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'leaves the editable layout'):
                harness_tree.clean_relpath(raw)

    def test_surface_membership_for_each_path_shape(self):
        import improvement_surface_tree as harness_tree

        full = sample_surface()
        bare = sample_surface(plugins_root=None, hooks_path=None, skills_root='.claude/skills')
        cases = {
            'AGENTS.md': (True, True),
            'docs/RULES.md': (True, True),
            './AGENTS.md': (True, True),
            'hooks.json': (True, False),
            'skills/ab-c_1/SKILL.md': (True, False),
            'skills\\a\\SKILL.md': (True, False),
            'skills/Ab/SKILL.md': (False, False),
            'skills/-a/SKILL.md': (False, False),
            'skills/a/skill.md': (False, False),
            'skills/a/scripts/X.y-z': (True, False),
            'skills/a/scripts/sub/x': (False, False),
            '.claude/skills/a/SKILL.md': (False, True),
            '.claude/skills/a/scripts/run.sh': (False, True),
            'sub_agents/r/AGENT.md': (True, True),
            'sub_agents/R/AGENT.md': (False, False),
            'scripts/run_2.py': (True, True),
            'scripts/Run.py': (False, False),
            'scripts/a-b.py': (False, False),
            'scripts/x.sh': (False, False),
            'plugins/p.ts': (True, False),
            'plugins/p.js': (False, False),
            'plugins/a/p.ts': (False, False),
            'skills/README.md': (False, False),
            '../AGENTS.md': (False, False),
            '/AGENTS.md': (False, False),
            'other.md': (False, False),
        }
        for rel, (in_full, in_bare) in cases.items():
            with self.subTest(rel=rel):
                self.assertIs(harness_tree.on_layout(full, rel), in_full)
                self.assertIs(harness_tree.on_layout(bare, rel), in_bare)

    def test_reading_a_folder_keeps_surface_files_and_reports_the_rest(self):
        import improvement_surface_tree as harness_tree

        surface = sample_surface()
        folder = self.folder()
        files = {
            'AGENTS.md': b'one\r\ntwo\n',
            'skills/a/SKILL.md': 'B\u1ea1n\n'.encode('utf-8'),
            'skills/README.md': b'stub skills\n',
            'scripts/__pycache__/x.py': b'',
            'scripts/run.py': b'print(1)\n',
            'notes.txt': b'off',
            'skills/a/extra.md': b'off',
        }
        for rel, data in files.items():
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_bytes(data)
        rejected = []
        tree = harness_tree.load_files(surface, folder, skipped=rejected)
        self.assertEqual(
            tree,
            {
                'AGENTS.md': 'one\r\ntwo\n',
                'scripts/run.py': 'print(1)\n',
                'skills/a/SKILL.md': 'B\u1ea1n\n',
            },
        )
        self.assertEqual(list(tree), sorted(tree))
        self.assertEqual(rejected, ['notes.txt', 'skills/a/extra.md'])
        self.assertEqual(harness_tree.load_files(surface, folder), tree)
        self.assertEqual(harness_tree.load_files(surface, folder / 'missing'), {})

    def test_writing_replaces_the_surface_and_leaves_other_files(self):
        import improvement_surface_tree as harness_tree

        surface = sample_surface()
        folder = self.folder()
        for rel, text in (
            ('skills/old/SKILL.md', 'old'),
            ('docs/RULES.md', 'old rules'),
            ('skills/README.md', 'edited stub'),
            ('keep/me.txt', 'kept'),
        ):
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_text(text, encoding='utf-8')
        tree = {'AGENTS.md': 'a\r\nb\n', './skills/new/SKILL.md': 'n\n'}
        self.assertEqual(harness_tree.save_files(surface, tree, folder), folder)
        # A stub in a subfolder is matched by its native relative path, so on Windows the edited
        # stub survives while on POSIX it is cleared and written back fresh.
        stub_after = b'edited stub' if os.sep == '\\' else b'stub skills\n'
        on_disk = {
            path.relative_to(folder).as_posix(): path.read_bytes()
            for path in folder.rglob('*')
            if path.is_file()
        }
        self.assertEqual(
            on_disk,
            {
                'AGENTS.md': b'a\r\nb\n',
                'docs/RULES.md': b'',
                'keep/me.txt': b'kept',
                'skills/README.md': stub_after,
                'skills/new/SKILL.md': b'n\n',
            },
        )
        bare = self.folder()
        harness_tree.save_files(surface, {'docs/RULES.md': 'r'}, bare, with_stubs=False)
        written = sorted(p.relative_to(bare).as_posix() for p in bare.rglob('*') if p.is_file())
        self.assertEqual(written, ['AGENTS.md', 'docs/RULES.md'])
        with self.assertRaisesRegex(ValueError, 'leaves the editable layout'):
            harness_tree.save_files(surface, {'../out.md': 'x'}, self.folder())

    def test_always_on_text_joins_in_surface_order(self):
        import improvement_surface_tree as harness_tree

        surface = sample_surface()
        tree = {'docs/RULES.md': 'R', 'AGENTS.md': 'A', 'x': 'X'}
        self.assertEqual(harness_tree.pinned_text(surface, tree), 'A\n\nR')
        self.assertEqual(harness_tree.pinned_text(surface, {}), '\n\n')

    def test_grader_markers_are_caught_by_name_and_by_text_body(self):
        from improvement_verdict_guard import (
            VERDICT_MARKERS,
            refuse_grader_verdicts as check,
        )

        self.assertEqual(
            VERDICT_MARKERS,
            (
                'deterministic_eval_summary',
                'deterministic_eval_result',
                'judge_scope_and_deterministic_status',
                'Judge findings on the rendered result',
                '"passed_count"',
                '"pass_rate"',
                '"test_pass_rate"',
            ),
        )
        check({'a.md': 'clean', 'b.png': '"pass_rate"', 'c.PY': 'ok'})
        check({'a.md': 'x'}, markers=())
        for suffix in ('.md', '.TXT', '.json', '.diff', '.patch', ''):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                check({'f' + suffix: 'x "pass_rate" y'})
        for suffix in ('.png', '.ts', '.pdf', '.mdx'):
            with self.subTest(suffix=suffix):
                check({'f' + suffix: 'x "pass_rate" y'})

        with self.assertRaises(ValueError) as named:
            check({'b.md': 'clean', 'deterministic_eval_result.png': ''})
        message = str(named.exception)
        self.assertIn("'deterministic_eval_result.png'", message)
        self.assertIn("'deterministic_eval_result'", message)
        self.assertIn('name', message.lower())

        body = 'a' * 100 + '"pass_rate"' + 'b' * 200
        with self.assertRaises(ValueError) as found:
            check({'z.md': 'clean', 'm.json': body, 'a.txt': 'fine'})
        message = str(found.exception)
        self.assertIn("'m.json'", message)
        self.assertIn('\'"pass_rate"\'', message)
        self.assertIn('offset 100', message)
        self.assertIn(repr(body[40:220]), message)

        # Files are checked in path order, and the first listed marker wins within one file.
        with self.assertRaises(ValueError) as first:
            check({'b.md': '"pass_rate"', 'a.md': '"test_pass_rate" deterministic_eval_summary'})
        message = str(first.exception)
        self.assertIn("'a.md'", message)
        self.assertIn("'deterministic_eval_summary'", message)
        with self.assertRaises(ValueError) as custom:
            check({'k.md': 'see XYZ here'}, markers=('nope', 'XYZ'))
        self.assertIn('offset 4', str(custom.exception))


if __name__ == '__main__':
    unittest.main()
