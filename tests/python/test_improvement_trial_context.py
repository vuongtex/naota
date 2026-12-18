"""Host context plans record the exact protected bytes and never repair or write source files."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import importlib.util
import os
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

TEST_ROOT = Path(tempfile.mkdtemp(prefix='improvement-trial-context-'))
for key, name in {
    'NAOTA_STATE_DIR': 'state',
    'BRAINS_DIR': 'brains',
    'OBSIDIAN_VAULT_PATH': 'vault',
    'BRAIN_PATH': 'brain',
    'SOURCES_PATH': 'sources',
}.items():
    os.environ[key] = str(TEST_ROOT / name)

from improvement_store import _hash  # noqa: E402

if importlib.util.find_spec('improvement_trial_context'):
    import improvement_trial_context as IC
else:
    IC = None


def sha(content):
    return hashlib.sha256(content).hexdigest()


class TrialContextTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(IC, 'Read-only host context capture is not implemented')
        self.root = Path(tempfile.mkdtemp(prefix='brain-', dir=TEST_ROOT))
        self.owner = self.root / 'CLAUDE.md'
        self.owner_plain = "Keep the owner's rule exactly.\r\nKhông sửa luật chủ.\r\n".encode(
            'utf-8'
        )
        self.owner.write_bytes(self.owner_plain)
        self.memory = self.root / 'memory' / 'MEMORY.md'
        self.memory.parent.mkdir()
        self.memory.write_bytes(b'Frozen shared memory.\n')
        self.surface = {
            'kind': 'agent_dm',
            'agent_key': 'agent-1',
            'channel': 'web',
            'language': 'vi',
        }

    def source(self, ref='owner-rules', relative='CLAUDE.md', **changes):
        return IC.ContextSource(ref, changes.pop('root', self.root), relative, **changes)

    def capture(self, sources=None, **changes):
        return IC.capture_context(
            sources or [self.source()],
            surface=changes.pop('surface', self.surface),
            complete_plan=changes.pop('complete_plan', True),
            **changes,
        )

    def test_capture_preserves_full_utf8_crlf_and_returns_closed_metadata(self):
        origins = [self.source(), self.source('shared-memory', 'memory/MEMORY.md')]
        outcome = self.capture(origins)
        self.assertEqual(
            set(outcome), {'version', 'surface', 'plan_hash', 'sources', 'baseline_context'}
        )
        self.assertEqual(outcome['version'], 1)
        self.assertEqual(outcome['surface'], self.surface)
        context = outcome['baseline_context']
        self.assertEqual(context['coverage'], 'complete')
        self.assertEqual(context['hash'], sha(context['content'].encode('utf-8')))
        self.assertIn(self.owner_plain, context['content'].encode('utf-8'))
        self.assertLess(
            context['content'].index('owner-rules'), context['content'].index('shared-memory')
        )
        leading = outcome['sources'][0]
        self.assertEqual(
            set(leading), {'ref', 'root', 'relative', 'required', 'present', 'identity', 'hash'}
        )
        self.assertEqual(leading['hash'], sha(self.owner_plain))
        self.assertEqual(leading['root'], str(self.root.resolve()))
        self.assertTrue(leading['required'])
        self.assertTrue(leading['present'])
        self.assertIsNotNone(leading['identity'])
        self.assertNotIn("Keep the owner's rule", str(outcome['sources']))
        self.assertEqual(self.owner.read_bytes(), self.owner_plain)
        self.assertFalse((self.root / '.naota').exists())

    def test_same_plan_and_bytes_replay_deterministically_without_mutating_plan(self):
        origins = [self.source(), self.source('shared-memory', 'memory/MEMORY.md')]
        facade = copy.deepcopy(self.surface)
        leading = self.capture(origins, surface=facade)
        second = self.capture(origins, surface=facade)
        self.assertEqual(leading, second)
        self.assertEqual(facade, self.surface)
        with self.assertRaises((AttributeError, TypeError)):
            origins[0].relative = 'memory/MEMORY.md'

    def test_incomplete_host_plan_never_infers_complete_from_present_files(self):
        outcome = self.capture(complete_plan=False)
        self.assertEqual(outcome['baseline_context']['coverage'], 'unknown')
        self.assertNotEqual(outcome['plan_hash'], self.capture()['plan_hash'])

    def test_absent_optional_source_is_explicit_and_required_absence_is_insufficient(self):
        absent = self.source('optional-note', 'memory/OPTIONAL.md', required=False)
        outcome = self.capture([self.source(), absent])
        self.assertEqual(outcome['baseline_context']['coverage'], 'complete')
        record = outcome['sources'][1]
        self.assertFalse(record['present'])
        self.assertIsNone(record['identity'])
        self.assertIsNone(record['hash'])
        with self.assertRaisesRegex(ValueError, 'insufficient_source'):
            self.capture([self.source('missing-rule', 'MISSING.md')])

    def test_order_surface_and_required_flag_are_part_of_the_host_plan_pin(self):
        origins = [self.source(), self.source('shared-memory', 'memory/MEMORY.md')]
        initial = self.capture(origins)
        for modified in (
            self.capture(list(reversed(origins))),
            self.capture(origins, surface={**self.surface, 'language': 'en'}),
            self.capture([self.source(required=False), origins[1]]),
        ):
            self.assertNotEqual(modified['plan_hash'], initial['plan_hash'])
        self.assertNotEqual(
            self.capture(list(reversed(origins)))['baseline_context']['hash'],
            initial['baseline_context']['hash'],
        )

    def test_excluded_mutable_target_refs_are_never_duplicated_into_context(self):
        with self.assertRaises(ValueError):
            self.capture(excluded_refs=['owner-rules'])
        leading = self.capture(excluded_refs=['mutable-skill'])
        second = self.capture()
        self.assertNotEqual(leading['plan_hash'], second['plan_hash'])

    def test_excluded_canonical_path_cannot_be_hidden_behind_a_source_ref_alias(self):
        for excluded in ('CLAUDE.md', 'claude.MD'):
            with (
                self.subTest(excluded=excluded),
                self.assertRaisesRegex(ValueError, 'excluded_context_source'),
            ):
                self.capture([self.source('innocent-alias')], excluded_refs=[excluded])

    def test_duplicate_refs_and_portable_path_aliases_are_rejected(self):
        for origins in (
            [self.source(), self.source('owner-rules', 'memory/MEMORY.md')],
            [self.source(), self.source('other-ref', 'CLAUDE.md')],
            [self.source(), self.source('other-ref', 'claude.md')],
        ):
            with self.subTest(sources=origins), self.assertRaises(ValueError):
                self.capture(origins)

    def test_same_size_timestamp_preserved_edit_changes_the_source_hash(self):
        leading = self.capture()
        mark = self.owner.stat()
        self.owner.write_bytes(self.owner_plain.replace(b'Keep', b'KEEP'))
        os.utime(self.owner, ns=(mark.st_atime_ns, mark.st_mtime_ns))
        second = self.capture()
        self.assertEqual(leading['plan_hash'], second['plan_hash'])
        self.assertNotEqual(leading['sources'][0]['hash'], second['sources'][0]['hash'])
        self.assertNotEqual(leading['baseline_context']['hash'], second['baseline_context']['hash'])

    def test_replacing_source_with_same_bytes_changes_identity(self):
        leading = self.capture()
        substitute = self.root / 'replacement.md'
        substitute.write_bytes(self.owner_plain)
        substitute.replace(self.owner)
        second = self.capture()
        self.assertEqual(leading['sources'][0]['hash'], second['sources'][0]['hash'])
        self.assertNotEqual(leading['sources'][0]['identity'], second['sources'][0]['identity'])

    def test_portable_traversal_devices_absolute_and_ambiguous_paths_are_rejected(self):
        for rel in (
            '../CLAUDE.md',
            '/CLAUDE.md',
            'C:CLAUDE.md',
            'C:/CLAUDE.md',
            '//host/share',
            'memory\\MEMORY.md',
            'memory/./MEMORY.md',
            'memory//MEMORY.md',
            'memory/CON.txt',
            'memory/trailing. ',
        ):
            with self.subTest(relative=rel), self.assertRaises(ValueError):
                self.capture([self.source(relative=rel)])

    def test_root_must_be_an_existing_absolute_directory(self):
        for base in (Path('relative-brain'), self.root / 'missing', self.owner):
            with self.subTest(root=base), self.assertRaises(ValueError):
                self.capture([self.source(root=base, required=False)])

    def test_linked_root_or_parent_is_rejected(self):
        beyond = Path(tempfile.mkdtemp(prefix='outside-', dir=TEST_ROOT))
        (beyond / 'CLAUDE.md').write_bytes(self.owner_plain)
        tied = self.root / 'linked'
        if os.name == 'nt':
            outcome = subprocess.run(
                ['cmd', '/c', 'mklink', '/J', str(tied), str(beyond)], capture_output=True
            )
            self.assertEqual(outcome.returncode, 0, 'Windows junction test must execute')
        else:
            tied.symlink_to(beyond, target_is_directory=True)
        for origin in (self.source(root=tied), self.source(relative='linked/CLAUDE.md')):
            with self.subTest(source=origin), self.assertRaises(ValueError):
                self.capture([origin])

    def test_invalid_utf8_oversize_and_credential_data_fail_without_truncation(self):
        for plain in (
            b'\xff',
            b'x' * (1024 * 1024 + 1),
            b'Authorization: Bearer syntheticcredential123456789',
        ):
            self.owner.write_bytes(plain)
            with (
                self.subTest(size=len(plain)),
                self.assertRaisesRegex(ValueError, 'insufficient_source'),
            ):
                self.capture()

    def test_total_rendered_bytes_include_headers_and_all_sources(self):
        self.owner.write_bytes(b'a' * (600 * 1024))
        self.memory.write_bytes(b'b' * (600 * 1024))
        with self.assertRaisesRegex(ValueError, 'insufficient_source'):
            self.capture([self.source(), self.source('shared-memory', 'memory/MEMORY.md')])
        self.owner.write_bytes(b'a' * (1024 * 1024))
        with self.assertRaisesRegex(ValueError, 'insufficient_source'):
            self.capture()

    def test_malformed_plan_flags_unknown_fields_and_empty_sources_are_rejected(self):
        invalid = [
            [],
            {},
            [
                dict(
                    ref='owner-rules',
                    root=str(self.root),
                    relative='CLAUDE.md',
                    required=True,
                    coverage='complete',
                )
            ],
            [self.source(required='true')],
            [self.source(ref='owner\nforged-header')],
        ]
        for origins in invalid:
            with self.subTest(sources=origins), self.assertRaises(ValueError):
                IC.capture_context(origins, surface=self.surface, complete_plan=True)
        for marker in (None, 1, 'true'):
            with self.subTest(flag=marker), self.assertRaises(ValueError):
                self.capture(complete_plan=marker)
        for facade in ({}, [], {'key': float('nan')}, {'api_key': 'credential'}):
            with self.subTest(surface=facade), self.assertRaises(ValueError):
                self.capture(surface=facade)

    def test_capture_is_not_permitted_to_write_or_heal_sources(self):
        real_open = IC.os.open

        def read_only(path, flags, *args, **kwargs):
            self.assertFalse(
                flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            )
            return real_open(path, flags, *args, **kwargs)

        with patch.object(IC.os, 'open', side_effect=read_only):
            outcome = self.capture()
        self.assertEqual(outcome['baseline_context']['coverage'], 'complete')
        self.assertEqual(self.owner.read_bytes(), self.owner_plain)

    def test_unknown_dataclass_fields_are_not_silently_ignored(self):
        @dataclass(frozen=True)
        class ClaimedCompleteSource(IC.ContextSource):
            coverage: str = 'complete'

        with self.assertRaises(ValueError):
            self.capture([ClaimedCompleteSource('owner-rules', self.root, 'CLAUDE.md')])

    def test_broken_junction_or_symlink_is_not_an_absent_optional_source(self):
        tied = self.root / 'broken'
        absent_goal = TEST_ROOT / 'missing-junction-target'
        if os.name == 'nt':
            outcome = subprocess.run(
                ['cmd', '/c', 'mklink', '/J', str(tied), str(absent_goal)], capture_output=True
            )
            self.assertEqual(outcome.returncode, 0, 'Broken junction protection must be exercised')
        else:
            tied.symlink_to(absent_goal, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'insufficient_source'):
            self.capture([self.source('optional', 'broken/CLAUDE.md', required=False)])

    def test_earlier_source_changes_while_another_source_is_read_invalidate_capture(self):
        real_open, amended = IC.os.open, False

        def parallel_edit(path, *pos_args, **kw_args):
            nonlocal amended
            if Path(path) == self.memory and not amended:
                self.owner.write_bytes(self.owner_plain.replace(b'Keep', b'KEEP'))
                amended = True
            return real_open(path, *pos_args, **kw_args)

        with (
            patch.object(IC.os, 'open', side_effect=parallel_edit),
            self.assertRaisesRegex(ValueError, 'insufficient_source'),
        ):
            self.capture([self.source(), self.source('shared-memory', 'memory/MEMORY.md')])

    def test_optional_file_disappearing_after_stat_is_an_unstable_read(self):
        real_open = IC.os.open

        def remove_prior_open(path, *pos_args, **kw_args):
            if Path(path) == self.owner:
                self.owner.unlink()
            return real_open(path, *pos_args, **kw_args)

        with (
            patch.object(IC.os, 'open', side_effect=remove_prior_open),
            self.assertRaisesRegex(ValueError, 'insufficient_source'),
        ):
            self.capture([self.source(required=False)])

    def test_hard_link_aliases_cannot_duplicate_the_same_owner_rules(self):
        tied = self.root / 'alias.md'
        os.link(self.owner, tied)
        with self.assertRaises(ValueError):
            self.capture([self.source(), self.source('alias-ref', 'alias.md')])


if __name__ == '__main__':
    unittest.main()
