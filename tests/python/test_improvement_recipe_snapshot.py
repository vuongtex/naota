"""Behaviour of the extracted Library inside a disposable owner root that gets checked."""

from _paths import ROOT, SERVER  # noqa: F401

import ast
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

TEST_ROOT = Path(tempfile.mkdtemp(prefix='recipe-tests-'))
for key, name in {
    'NAOTA_STATE_DIR': 'state',
    'BRAINS_DIR': 'brains',
    'OBSIDIAN_VAULT_PATH': 'vault',
    'BRAIN_PATH': 'brain',
    'SOURCES_PATH': 'sources',
}.items():
    os.environ[key] = str(TEST_ROOT / name)

if importlib.util.find_spec('improvement_recipe_snapshot'):
    import improvement_recipe_snapshot as RS
else:
    RS = None


def checksum(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def entry(number=1, verdict='untested'):
    return {
        'recipe_id': f'recipe_{number}',
        'manifest_hash': checksum(str(number)),
        'cue': 'Khi cần kiểm tra',
        'procedure': 'Đọc đầu vào.\nGiữ bằng chứng.\r\nXong.\n',
        'evidence_summary': 'Only the supplied observation.',
        'verdict': verdict,
        'confidence_basis': 'Fixture observation; no causal upgrade.',
    }


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(RS, 'The actual Library private snapshot is not implemented')
        self.snapshot = RS.RecipeSnapshot(
            brain_id='private-brain-name',
            scope_hash=checksum('scope'),
            engine_config_hash=checksum('engine'),
            language='vi',
        )
        self.addCleanup(self.snapshot.close)

    def test_actual_add_tree_index_and_unicode_are_read_back(self):
        item = entry()
        outcome = self.snapshot.replace([item])
        self.assertEqual(outcome, self.snapshot.read())
        self.assertEqual(
            set(outcome),
            {
                'snapshot_hash',
                'entries',
                'index_text',
                'coverage',
                'authority_status',
                'business_proof',
            },
        )
        self.assertEqual(outcome['coverage'], 'derived_snapshot')
        self.assertEqual(outcome['authority_status'], 'not_checked')
        self.assertIs(outcome['business_proof'], False)
        kept_copy = outcome['entries'][0]
        self.assertEqual({lookup_key: kept_copy[lookup_key] for lookup_key in item}, item)
        self.assertEqual(list(kept_copy['tree'].values()), [item['procedure']])
        self.assertIn('## Transferable lesson', kept_copy['experience_text'])
        self.assertIn(
            '- **lesson**: Procedure:\nĐọc đầu vào.\nGiữ bằng chứng.\nXong.\n',
            kept_copy['experience_text'],
        )
        self.assertIn('untested', kept_copy['experience_text'])
        self.assertIn('1 skills; 0 always-on chars', outcome['index_text'])
        self.assertIn(item['cue'], outcome['index_text'])
        self.assertNotIn('private-brain-name', json.dumps(outcome))
        self.assertNotIn(str(self.snapshot._root), json.dumps(outcome))
        self.assertTrue(
            all(
                file_path.startswith('procedures/recipe-') and file_path.endswith('/SKILL.md')
                for file_path in kept_copy['tree']
            )
        )

    def test_retain_one_forget_all_and_no_entry(self):
        entries = [entry(n) for n in range(3)]
        self.snapshot.replace(entries)
        self.assertEqual(len(self.snapshot.read()['entries']), 3)
        outcome = self.snapshot.replace([entries[1]])
        self.assertEqual([e['recipe_id'] for e in outcome['entries']], ['recipe_1'])
        self.assertEqual(len(self.snapshot._library.entries()), 1)
        blank = self.snapshot.replace([])
        self.assertEqual(blank['entries'], [])
        self.assertEqual(self.snapshot._library.entries(), [])
        self.assertIsNone(self.snapshot._library.context_dir())
        self.assertIn('empty', blank['index_text'])
        self.assertEqual(blank, self.snapshot.read())

    def test_negative_and_confounded_verdicts_never_upgrade(self):
        for verdict in ('helped', 'hurt', 'no_observed_effect', 'confounded', 'untested'):
            outcome = self.snapshot.replace([entry(verdict=verdict)])
            self.assertEqual(outcome['entries'][0]['verdict'], verdict)
            self.assertIn('verdict: ' + verdict, outcome['entries'][0]['experience_text'])

    def test_caller_and_result_mutation_may_not_change_snapshot(self):
        entries = [entry()]
        outcome = self.snapshot.replace(entries)
        wanted = copy.deepcopy(outcome)
        entries[0]['procedure'] = 'Changed'
        entries.clear()
        outcome['entries'][0]['tree'].clear()
        outcome['entries'][0]['cue'] = 'Changed'
        self.assertEqual(self.snapshot.read(), wanted)

    def test_identity_is_fixed_deterministic_and_scope_separated(self):
        with RS.RecipeSnapshot(
            brain_id='private-brain-name',
            scope_hash=checksum('scope'),
            engine_config_hash=checksum('engine'),
            language='vi',
        ) as same:
            self.assertNotEqual(same._root, self.snapshot._root)
            self.assertEqual(same.replace([entry()]), self.snapshot.replace([entry()]))
        for altered in (
            {'brain_id': 'other'},
            {'scope_hash': checksum('other')},
            {'engine_config_hash': checksum('other')},
            {'language': 'en'},
        ):
            arguments = dict(
                brain_id='private-brain-name',
                scope_hash=checksum('scope'),
                engine_config_hash=checksum('engine'),
                language='vi',
            )
            arguments.update(altered)
            with RS.RecipeSnapshot(**arguments) as counterpart:
                self.assertNotEqual(
                    counterpart.replace([entry()])['snapshot_hash'],
                    self.snapshot.read()['snapshot_hash'],
                )

    def test_rejected_projection_leaves_previous_snapshot_intact(self):
        wanted = self.snapshot.replace([entry()])
        bad_entries = [
            'NO_ENTRY',
            'Use a method',
            {},
            [entry()] * 2,
            [entry(n) for n in range(4)],
            [dict(entry(), manifest_hash='A' * 64)],
            [dict(entry(), verdict='proved')],
            [dict(entry(), surface={})],
            [dict(entry(), root='C:/outside')],
            [dict(entry(), cue='\0')],
            [dict(entry(), cue='é' * 501)],
            [dict(entry(), procedure='a' * 16385)],
            [dict(entry(), evidence_summary='a' * 8193)],
            [dict(entry(), confidence_basis='a' * 4097)],
            [dict(entry(), procedure='Bearer abcdefghijklmnop')],
            [dict(entry(), cue='deterministic_eval_summary')],
            [dict(entry(), evidence_summary='"passed_count"')],
        ]
        for ident in (
            '../out',
            'C:\\escape',
            '\\\\host\\share',
            'x:ads',
            '\\\\?\\C:\\x',
            '/tmp/x',
        ):
            bad_entries.append([dict(entry(), recipe_id=ident)])
        for invalid in bad_entries:
            with self.subTest(invalid=repr(invalid)[:100]):
                with self.assertRaises((TypeError, ValueError)):
                    self.snapshot.replace(invalid)
                self.assertEqual(self.snapshot.read(), wanted)

    def test_engineering_byte_bounds_and_empty_strings_are_literal(self):
        item = dict(
            entry(),
            cue='é' * 500,
            procedure='x' * 16384,
            evidence_summary='x' * 8192,
            confidence_basis='x' * 4096,
        )
        self.assertEqual(len(self.snapshot.replace([item])['entries']), 1)
        blank = dict(entry(), cue='', procedure='', evidence_summary='', confidence_basis='')
        self.assertEqual(self.snapshot.replace([blank])['entries'][0]['procedure'], '')

    def test_generated_prefix_collision_turns_down_before_vendor_mutation(self):
        wanted = self.snapshot.replace([entry()])
        with patch.object(RS, '_name', return_value='a' * 32):
            with patch.object(RS.Library, 'retain', side_effect=AssertionError('vendor reached')):
                with self.assertRaises(ValueError):
                    self.snapshot.replace([entry(2), entry(3)])
        self.assertEqual(self.snapshot.read(), wanted)

    def test_combined_serialized_bound_turns_down_escaped_control_expansion(self):
        wanted = self.snapshot.replace([entry()])
        entries = [dict(entry(n), procedure='\n' * 16384) for n in range(3)]
        with self.assertRaises(ValueError):
            self.snapshot.replace(entries)
        self.assertEqual(self.snapshot.read(), wanted)

    def test_invalid_identity_and_public_path_or_surface_are_rejected(self):
        arguments = dict(
            brain_id='brain',
            scope_hash=checksum('scope'),
            engine_config_hash=checksum('engine'),
            language='en',
        )
        for altered in (
            {'brain_id': ''},
            {'brain_id': 'é' * 501},
            {'brain_id': '\0'},
            {'scope_hash': '0' * 63},
            {'engine_config_hash': 'A' * 64},
            {'language': 'fr'},
            {'root': 'C:/outside'},
            {'surface': object()},
        ):
            with self.subTest(changed=altered), self.assertRaises((ValueError, TypeError)):
                RS.RecipeSnapshot(**dict(arguments, **altered))

    def test_genuine_library_methods_are_used(self):
        invocations = []
        patches = []
        for label in ('add', 'rebuild_index', 'tree_of', 'retain', 'forget'):
            pristine = getattr(RS.Library, label)

            def observed(instance, *positional, _original=pristine, _name=label, **named):
                invocations.append(_name)
                return _original(instance, *positional, **named)

            patches.append(patch.object(RS.Library, label, observed))
        for live_one in patches:
            live_one.start()
            self.addCleanup(live_one.stop)
        self.snapshot.replace([entry(1), entry(2), entry(3)])
        self.snapshot.replace([entry(2)])
        self.snapshot.replace([])
        self.assertEqual(set(invocations), {'add', 'rebuild_index', 'tree_of', 'retain', 'forget'})

    def test_actual_library_flag_tripwire_and_no_experience_keep_inventory(self):
        from improvement_harness2_context import GRADER_VERDICT_MARKERS

        earlier = self.snapshot.read()
        name = RS._name(entry())
        file_path = f'procedures/recipe-{name}/SKILL.md'
        for flag in GRADER_VERDICT_MARKERS:
            with self.subTest(marker=flag), self.assertRaises(ValueError):
                self.snapshot._library.add(
                    name,
                    {file_path: flag},
                    experience={'cue': 'cue', 'lesson': 'lesson', 'evidence': 'evidence'},
                )
        self.assertIsNone(
            self.snapshot._library.add(name, {file_path: 'plain'}, experience='NO_ENTRY')
        )
        self.assertIsNone(self.snapshot._library.add(name, {file_path: 'plain'}, experience={}))
        self.assertEqual(self.snapshot.read(), earlier)
        self.assertEqual(self.snapshot._library.entries(), [])

    def test_mutating_vendor_failure_poisons_and_clears_projection(self):
        self.snapshot.replace([entry()])
        pristine = RS.Library.add

        def broken(instance, *positional, **named):
            pristine(instance, *positional, **named)
            raise OSError('injected after real vendor mutation')

        with patch.object(RS.Library, 'add', broken), self.assertRaises(OSError):
            self.snapshot.replace([entry(2)])
        self.assertEqual(self.snapshot._entries, [])
        for verb in (self.snapshot.read, lambda: self.snapshot.replace([])):
            with self.assertRaises(RuntimeError):
                verb()

    def test_unexpected_mutation_during_vendor_read_never_publishes(self):
        self.snapshot.replace([entry()])
        position = self.snapshot._library.index
        original_index = position.read_bytes()
        pristine = RS.Library.tree_of

        def altered(instance, *positional, **named):
            outcome = pristine(instance, *positional, **named)
            position.write_text('unexpected index mutation', encoding='utf-8')
            return outcome

        try:
            with patch.object(RS.Library, 'tree_of', altered):
                with self.assertRaises(RuntimeError):
                    self.snapshot.read()
        finally:
            position.write_bytes(original_index)
        self.assertEqual(self.snapshot._entries, [])

    def test_suppressed_upstream_forget_failure_never_publishes_mixed_inventory(self):
        self.snapshot.replace([entry(1), entry(2)])
        prior_paths = self.snapshot._paths([entry(1), entry(2)])
        pristine = RS.shutil.rmtree

        def refuse_vendor_delete(path, *positional, **named):
            if named.get('ignore_errors'):
                return
            return pristine(path, *positional, **named)

        try:
            with patch.object(RS.shutil, 'rmtree', refuse_vendor_delete):
                with self.assertRaises(RuntimeError):
                    self.snapshot.replace([entry(3)])
            self.assertEqual(self.snapshot._entries, [])
            with self.assertRaises(RuntimeError):
                self.snapshot.read()
            self.snapshot.close()
            self.assertFalse(self.snapshot._root.exists())
        finally:
            # Fix the fixture whitelist at RED so the owner of the test can clean up.
            if self.snapshot._root.exists():
                self.snapshot._allowed |= prior_paths

    def test_actual_tree_reader_declines_non_utf8_bytes(self):
        import improvement_harness2_tree as tree

        self.snapshot.replace([entry()])
        procedure = next(self.snapshot._root.rglob('SKILL.md'))
        pristine = procedure.read_bytes()
        procedure.write_bytes(b'\xff')
        try:
            with self.assertRaises(UnicodeDecodeError):
                tree.read_tree(
                    RS._SURFACE, self.snapshot._library.entry_dir(RS._name(entry())) / 'harness'
                )
        finally:
            procedure.write_bytes(pristine)

    def test_allowed_file_tampering_and_unexpected_child_poison(self):
        self.snapshot.replace([entry()])
        procedure = next(self.snapshot._root.rglob('SKILL.md'))
        procedure.write_text('unexpected mutation', encoding='utf-8')
        with patch.object(
            RS.Library, 'add', side_effect=AssertionError('must reject before vendor')
        ):
            with self.assertRaises(RuntimeError):
                self.snapshot.replace([entry(2)])
        with self.assertRaises(RuntimeError):
            self.snapshot.read()
        # Cleanup also refuses unexpected content until the owner fixes the fixture.
        with self.assertRaises(RuntimeError):
            self.snapshot.close()
        procedure.write_bytes(entry()['procedure'].encode('utf-8'))

    def test_unexpected_file_declines_read_and_teardown_without_deleting_it(self):
        unexpected = self.snapshot._root / 'unexpected.txt'
        unexpected.write_text('outside planned inventory', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            self.snapshot.read()
        with self.assertRaises(RuntimeError):
            self.snapshot.close()
        self.assertTrue(unexpected.exists())
        unexpected.unlink()

    def test_private_permissions_precede_vendor_plaintext(self):
        pristine = RS._private_directory
        seen = []

        def permissions(path):
            self.assertFalse(any(path.iterdir()))
            seen.append(path)
            return pristine(path)

        with patch.object(RS, '_private_directory', permissions):
            with RS.RecipeSnapshot(
                brain_id='permissions',
                scope_hash=checksum('scope'),
                engine_config_hash=checksum('engine'),
                language='en',
            ) as holder:
                holder.replace([entry()])
                if os.name != 'nt':
                    self.assertEqual(holder._root.stat().st_mode & 0o777, 0o700)
        self.assertEqual(len(seen), 1)
        denied_roots = []

        def denied(path):
            self.assertFalse(any(path.iterdir()))
            denied_roots.append(path)
            raise OSError('permissions denied')

        with patch.object(RS, '_private_directory', denied):
            with self.assertRaises(OSError):
                RS.RecipeSnapshot(
                    brain_id='permissions',
                    scope_hash=checksum('scope'),
                    engine_config_hash=checksum('engine'),
                    language='en',
                )
        self.assertEqual(len(denied_roots), 1)
        self.assertFalse(denied_roots[0].exists())

    def test_replaced_root_identity_declines_teardown_and_holds_sentinel(self):
        base_dir = self.snapshot._root
        moved = base_dir.with_name(base_dir.name + '-saved')
        base_dir.rename(moved)
        base_dir.mkdir()
        sentinel_value = base_dir / 'sentinel.txt'
        sentinel_value.write_text('keep', encoding='utf-8')
        try:
            with self.assertRaises(RuntimeError):
                self.snapshot.read()
            with self.assertRaises(RuntimeError):
                self.snapshot.close()
            self.assertEqual(sentinel_value.read_text(encoding='utf-8'), 'keep')
        finally:
            sentinel_value.unlink()
            base_dir.rmdir()
            moved.rename(base_dir)

    def test_teardown_failure_is_honest_and_retryable(self):
        self.snapshot.replace([entry()])
        claimed = self.snapshot._root
        with patch.object(RS.shutil, 'rmtree', side_effect=OSError('cleanup denied')):
            with self.assertRaises(OSError):
                self.snapshot.close()
        self.assertTrue(claimed.exists())
        with self.assertRaises(RuntimeError):
            self.snapshot.read()
        self.snapshot.close()
        self.assertFalse(claimed.exists())
        self.snapshot.close()

    def test_incomplete_teardown_failure_holds_safe_remainder_retryable(self):
        self.snapshot.replace([entry()])
        position = self.snapshot._library.index
        contents = position.read_bytes()

        def partially_removed(root):
            self.assertEqual(root, self.snapshot._root)
            position.unlink()
            raise OSError('injected partial cleanup')

        try:
            with patch.object(RS.shutil, 'rmtree', partially_removed):
                with self.assertRaises(OSError):
                    self.snapshot.close()
            with self.assertRaises(RuntimeError):
                self.snapshot.read()
            self.snapshot.close()
            self.assertFalse(self.snapshot._root.exists())
        finally:
            if self.snapshot._root.exists() and not position.exists():
                position.write_bytes(contents)

    def test_close_serializes_with_barred_checked_vendor_operation(self):
        began, let_go, shut = threading.Event(), threading.Event(), threading.Event()
        outcomes, failures = [], []
        pristine = RS.Library.add

        def stalled(instance, *positional, **named):
            began.set()
            if not let_go.wait(15):
                raise AssertionError('test release not received')
            return pristine(instance, *positional, **named)

        def replace():
            try:
                outcomes.append(self.snapshot.replace([entry()]))
            except BaseException as failure:
                failures.append(failure)

        def close():
            try:
                self.snapshot.close()
                shut.set()
            except BaseException as failure:
                failures.append(failure)

        with patch.object(RS.Library, 'add', stalled):
            writer = threading.Thread(target=replace)
            closer = threading.Thread(target=close)
            writer.start()
            try:
                self.assertTrue(began.wait(15))
                closer.start()
                self.assertFalse(shut.wait(0.1))
            finally:
                let_go.set()
                writer.join(20)
                if closer.ident:
                    closer.join(20)
        self.assertFalse(writer.is_alive())
        self.assertFalse(closer.is_alive())
        self.assertEqual(failures, [])
        self.assertEqual(len(outcomes), 1)
        self.assertTrue(shut.is_set())
        self.assertFalse(self.snapshot._root.exists())
        for verb in (self.snapshot.read, lambda: self.snapshot.replace([])):
            with self.assertRaises(RuntimeError):
                verb()

    def _link_escape(self, junction):
        self.snapshot.replace([entry()])
        with tempfile.TemporaryDirectory(prefix='outside-') as external:
            sentinel_value = Path(external) / 'sentinel.txt'
            sentinel_value.write_text('keep', encoding='utf-8')
            hyperlink = self.snapshot._root / 'escape'
            if junction:
                outcome = subprocess.run(
                    ['cmd', '/c', 'mklink', '/J', str(hyperlink), external],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(outcome.returncode, 0, outcome.stdout + outcome.stderr)
            else:
                hyperlink.symlink_to(external, target_is_directory=True)
            try:
                with patch.object(
                    RS.Library, 'retain', side_effect=AssertionError('vendor reached')
                ):
                    with self.assertRaises(RuntimeError):
                        self.snapshot.replace([])
                with self.assertRaises(RuntimeError):
                    self.snapshot.close()
                self.assertEqual(sentinel_value.read_text(encoding='utf-8'), 'keep')
            finally:
                if junction:
                    hyperlink.rmdir()
                else:
                    hyperlink.unlink()

    @unittest.skipUnless(os.name == 'nt', 'Windows junction coverage unavailable on POSIX')
    def test_actual_windows_junction_escape_is_rejected(self):
        self._link_escape(True)

    @unittest.skipIf(os.name == 'nt', 'POSIX symlink coverage unavailable on Windows')
    def test_actual_posix_symlink_escape_is_rejected(self):
        self._link_escape(False)

    def test_extracted_definitions_match_raw_and_ast_provenance(self):
        spec = json.loads(
            (ROOT / 'third_party/harness2/LIBRARY-PROVENANCE.json').read_text(encoding='utf-8')
        )
        for imported_module in spec['modules']:
            destination = (ROOT / imported_module['target']).read_bytes()
            self.assertEqual(
                hashlib.sha256(destination).hexdigest(), imported_module['target_sha256']
            )
            decoded = ast.parse(destination.decode('utf-8'))
            lines = destination.splitlines(keepends=True)
            nodes = {
                vertex.name: vertex
                for vertex in decoded.body
                if isinstance(vertex, (ast.FunctionDef, ast.ClassDef))
            }
            nodes.update(
                {
                    vertex.targets[0].id: vertex
                    for vertex in decoded.body
                    if isinstance(vertex, ast.Assign) and isinstance(vertex.targets[0], ast.Name)
                }
            )
            nodes.update(
                {
                    vertex.target.id: vertex
                    for vertex in decoded.body
                    if isinstance(vertex, ast.AnnAssign) and isinstance(vertex.target, ast.Name)
                }
            )
            for definition in imported_module['definitions']:
                vertex = nodes[definition['name']]
                begin = min(
                    [vertex.lineno] + [d.lineno for d in getattr(vertex, 'decorator_list', [])]
                )
                unparsed = b''.join(lines[begin - 1 : vertex.end_lineno])
                self.assertEqual(
                    hashlib.sha256(unparsed).hexdigest(), definition['adapted_raw_sha256']
                )
                tree_hash = checksum(ast.dump(vertex, include_attributes=False))
                self.assertEqual(tree_hash, definition['adapted_ast_sha256'])
                if not definition['boundary_diffs']:
                    self.assertEqual(
                        definition['source_raw_sha256'], definition['adapted_raw_sha256']
                    )
                    self.assertEqual(definition['source_ast_sha256'], tree_hash)
        diffs = [
            diff
            for imported_module in spec['modules']
            for definition in imported_module['definitions']
            for diff in definition['boundary_diffs']
        ]
        self.assertEqual(len(diffs), 3)


if __name__ == '__main__':
    unittest.main()
