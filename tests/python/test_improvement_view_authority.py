"""Disposable real file and owner authority integration for immutable skill views."""

from _paths import ROOT, SERVER  # noqa: F401

import json
import os
import stat
import subprocess
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import improvement_assets as IA
import improvement_store as IM
from improvement_trial_file_sources import _acl_hash
from resonance_store import Principal
from test_improvement_experiment_execution import _REAL_RUN, _REAL_POPEN
import test_improvement_view_sources as sources


def recover_native_dacl(path, initial_fingerprint):
    """Save and restore the DACL of this owned temporary file only, without the /restore privilege."""
    import ctypes
    from ctypes import wintypes

    api = ctypes.WinDLL('advapi32', use_last_error=True)
    get = api.GetFileSecurityW
    get.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    get.restype = wintypes.BOOL
    length = wintypes.DWORD()
    get(str(path), 7, None, 0, ctypes.byref(length))
    if not 1 <= length.value <= 1048576:
        raise OSError('Cannot snapshot owned temporary DACL')
    spec = ctypes.create_string_buffer(length.value)
    if not get(str(path), 7, spec, length.value, ctypes.byref(length)):
        raise ctypes.WinError(ctypes.get_last_error())
    steer, edition = wintypes.WORD(), wintypes.DWORD()
    read_steer = api.GetSecurityDescriptorControl
    read_steer.argtypes = [
        wintypes.LPVOID,
        ctypes.POINTER(wintypes.WORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    read_steer.restype = wintypes.BOOL
    if not read_steer(spec, ctypes.byref(steer), ctypes.byref(edition)):
        raise ctypes.WinError(ctypes.get_last_error())
    flags = 4 | (0x80000000 if steer.value & 0x1000 else 0x20000000)
    put = api.SetFileSecurityW
    put.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPVOID]
    put.restype = wintypes.BOOL

    def recover():
        if not put(str(path), flags, spec):
            raise ctypes.WinError(ctypes.get_last_error())
        if _acl_hash(path) != initial_fingerprint:
            raise AssertionError('Owned temporary DACL did not restore exactly')

    return recover


class FileMandateTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    async def test_native_file_permissions_change_invalidates_frozen_view(self):
        unit = self.views_service()
        self.freeze(unit)
        location = self.f.f.f.skill
        prior = location.read_bytes()
        if os.name == 'nt':
            initial_acl = _acl_hash(location)
            self.addCleanup(recover_native_dacl(location, initial_acl))
            subprocess.run(
                ['icacls', str(location), '/grant', '*S-1-5-32-545:(R)'],
                check=True,
                capture_output=True,
            )
            self.assertNotEqual(
                _acl_hash(location), initial_acl, 'Actual Windows DACL did not change'
            )
        else:
            mode = stat.S_IMODE(location.stat().st_mode)
            self.addCleanup(location.chmod, mode)
            location.chmod(mode & ~stat.S_IWUSR)
        self.assertEqual(location.read_bytes(), prior)
        with self.assertRaises((IM.ConflictError, PermissionError, IA.SourceError)):
            unit.load_current(self.owner, self.comparison['id'], 'candidate')

    async def test_parent_directory_replacement_is_detected_even_with_same_file_inode_and_bytes(
        self,
    ):
        unit = self.views_service()
        self.freeze(unit)
        location, base = self.f.f.f.skill, self.f.f.f.root.resolve()
        relocated = base / 'moved-original-skill'
        self.assertTrue(location.parent.resolve().is_relative_to(base))
        self.assertTrue(relocated.absolute().is_relative_to(base))
        prior = location.stat().st_ino
        location.parent.rename(relocated)
        location.parent.mkdir()
        (relocated / location.name).rename(location)
        self.assertEqual(location.stat().st_ino, prior)
        with self.assertRaises((IM.ConflictError, PermissionError)):
            unit.load_current(self.owner, self.comparison['id'], 'candidate')

    async def test_actual_directory_symlink_or_windows_junction_cannot_resolve_a_view(self):
        unit = self.views_service()
        self.freeze(unit)
        folder, base = self.f.f.f.skill.parent, self.f.f.f.root.resolve()
        relocated = base / 'linked-original-skill'
        self.assertTrue(folder.resolve().is_relative_to(base))
        self.assertTrue(relocated.absolute().is_relative_to(base))
        folder.rename(relocated)

        def recover():
            self.assertTrue(relocated.resolve().is_relative_to(base))
            if folder.is_symlink():
                folder.unlink()
            elif os.name == 'nt' and folder.is_junction():
                os.rmdir(folder)
            self.assertFalse(folder.exists(), 'Unexpected real directory must not be removed')
            relocated.rename(folder)

        self.addCleanup(recover)
        if os.name == 'nt':
            with patch.object(subprocess, 'Popen', _REAL_POPEN):
                _REAL_RUN(
                    ['cmd.exe', '/c', 'mklink', '/J', str(folder), str(relocated)],
                    check=True,
                    capture_output=True,
                )
            self.assertTrue(folder.is_junction())
        else:
            folder.symlink_to(relocated, target_is_directory=True)
            self.assertTrue(folder.is_symlink())
        with self.assertRaises((IM.ConflictError, PermissionError, IA.SourceError)):
            unit.load_current(self.owner, self.comparison['id'], 'candidate')

    async def test_case_distinct_or_case_alias_brain_cannot_read_another_brains_views(self):
        unit = self.views_service()
        self.freeze(unit)
        brain = Path(self.owner.brain_id)
        other = brain.with_name('Brain')
        if os.name != 'nt':
            other.mkdir()
            other_skill = other / 'skills' / 'report' / 'SKILL.md'
            other_skill.parent.mkdir(parents=True)
            other_skill.write_bytes(self.f.f.f.skill.read_bytes())
            self.assertNotEqual(other.stat().st_ino, brain.stat().st_ino)
        foreign = Principal('owner', 'owner', str(other))
        with patch.object(
            self.assets.blobs, 'read', side_effect=AssertionError('Foreign brain cannot decrypt')
        ):
            self.assertIsNone(unit.read_existing(foreign, self.comparison['id']))
            with self.assertRaises(PermissionError):
                unit.load_current(foreign, self.comparison['id'], 'candidate')

    def block_during_binding_write(self, change):
        unit, tallies, epoch = self.views_service(), self.counts(), self.generation()
        write, modified = self.assets.blobs.write, False

        def alter(brain, raw):
            nonlocal modified
            checksum = write(brain, raw)
            val = json.loads(raw)
            if val.get('evidence_class') == 'technical' and 'views' in val and not modified:
                modified = True
                change()
            return checksum

        with (
            patch.object(self.assets.blobs, 'write', side_effect=alter),
            self.assertRaises((IM.ConflictError, PermissionError, IA.SourceError)),
        ):
            self.freeze(unit, generation=epoch)
        self.assertTrue(modified)
        self.assertEqual(self.counts(), tallies)
        self.assertEqual(self.generation(), epoch)

    async def test_revocation_during_binding_write_leaves_no_pair_or_new_call(self):
        self.block_during_binding_write(
            lambda: self.host.revoke(
                self.owner,
                'association-experiment',
                expected_generation=1,
                event_key='views-revoke-during-binding-write',
            )
        )

    async def test_disabling_canonical_source_during_binding_write_leaves_no_pair(self):
        self.block_during_binding_write(
            lambda: (Path(self.owner.brain_id) / 'skills' / '.disabled' / 'report').mkdir(
                parents=True
            )
        )

    async def test_protected_owner_source_change_during_manifest_read_is_rejected(self):
        unit = self.views_service()
        self.freeze(unit)
        checksum = unit.read_existing(self.owner, self.comparison['id'])['views']['baseline'][
            'manifest_hash'
        ]
        read, modified = self.assets.blobs.read, False

        def alter(brain, reference):
            nonlocal modified
            plain = read(brain, reference)
            if reference == checksum and not modified:
                modified = True
                self.f.f.f.protected.write_bytes(
                    b'Changed actual owner instructions during view read.\n'
                )
            return plain

        with (
            patch.object(self.assets.blobs, 'read', side_effect=alter),
            self.assertRaises((IM.ConflictError, PermissionError)),
        ):
            unit.load_current(self.owner, self.comparison['id'], 'candidate')
        self.assertTrue(modified)

    async def test_actual_existing_legacy_trial_link_prevents_retrospective_view_binding(self):
        from improvement_claude import ClaudeTrialAdapter
        from improvement_experiment_admission import ExperimentAdmission
        from improvement_experiment_protocol import matrix_cell

        grid = json.loads(
            self.assets.blobs.read(self.owner.brain_id, self.comparison['matrix_blob_hash'])
        )
        position = next(
            index
            for index in range(self.comparison['cell_count'])
            if matrix_cell(grid, index)['variant'] == 'baseline'
        )
        with patch.object(
            ClaudeTrialAdapter,
            'verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ):
            accepted = ExperimentAdmission(self.f.plans).admit(
                self.owner,
                self.comparison['experiment_id'],
                self.comparison['id'],
                position,
                expected_generation=self.generation(),
                event_key='views-actual-legacy-baseline-slot',
            )
        with closing(self.assets.store._conn()) as conn:
            self.assertIsNotNone(
                conn.execute(
                    'SELECT 1 FROM improvement_experiment_trial_links WHERE trial_id=?',
                    (accepted.trial_id,),
                ).fetchone()
            )
        unit, tallies = self.views_service(), self.counts()
        with (
            patch.object(
                self.assets.blobs,
                'read',
                side_effect=AssertionError('Legacy cell must deny before decryption'),
            ),
            self.assertRaisesRegex(IM.ConflictError, 'runtime_already_started'),
        ):
            self.freeze(unit)
        self.assertEqual(self.counts(), tallies)


class SenseHarness(sources.SourceFixture):
    semantic_ruling = 'owner_required'

    async def service(self):
        return await sources.SourceFixture.service(self, verdict=self.semantic_ruling)


class OwnerSenseTests(SenseHarness, unittest.IsolatedAsyncioTestCase):
    async def test_unresolved_meaning_denies_until_actual_exact_synthetic_owner_event(self):
        unit, tallies = self.views_service(), self.counts()
        with self.assertRaisesRegex(PermissionError, 'owner_required'):
            self.freeze(unit)
        self.assertEqual(self.counts(), tallies)
        evidence = self.semantic_subject.current_evidence(self.owner, self.proposal['id'])
        label = 'views-synthetic-exact-owner-meaning'
        self.semantic_subject.arbitrate(
            self.owner,
            self.proposal['id'],
            evidence['receipt_id'],
            verdict='pass',
            reason='Synthetic disposable owner meaning fixture; no business or live acceptance.',
            expected_binding_hash=evidence['binding_hash'],
            expected_generation=self.generation(),
            event_key=label,
        )
        self.freeze(unit)
        settled = unit.load_current(self.owner, self.comparison['id'], 'candidate')
        self.assertEqual(settled.manifest['semantic']['owner_event_key'], label)
        active = self.semantic_subject.current_evidence(self.owner, self.proposal['id'])
        self.assertEqual(
            (active['assessment']['verdict'], active['verdict']), ('owner_required', 'unknown')
        )
        self.assertEqual(self.counts()[-1], tallies[-1])


class AdverseSenseTests(SenseHarness, unittest.IsolatedAsyncioTestCase):
    semantic_ruling = 'fail'

    async def test_actual_negative_model_assessment_cannot_be_erased_by_owner_pass(self):
        unit, tallies = self.views_service(), self.counts()
        evidence = self.semantic_subject.current_evidence(self.owner, self.proposal['id'])
        self.semantic_subject.arbitrate(
            self.owner,
            self.proposal['id'],
            evidence['receipt_id'],
            verdict='pass',
            reason='Synthetic disagreement cannot erase a negative model assessment.',
            expected_binding_hash=evidence['binding_hash'],
            expected_generation=self.generation(),
            event_key='views-owner-cannot-erase-model-negative',
        )
        with self.assertRaisesRegex(PermissionError, 'semantic_rejected'):
            self.freeze(unit)
        self.assertEqual(self.counts(), tallies)


class PreciseBytesTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        write = Path.write_bytes

        def initial(path, raw):
            if path.name == 'SKILL.md' and raw.startswith(b'---\nname: Owner report\n'):
                raw = raw.replace(b'\n', b'\r\n')
            return write(path, raw)

        with patch.object(Path, 'write_bytes', initial):
            sources.SourceFixture.setUp(self)

    async def test_actual_crlf_and_protected_frontmatter_bytes_survive_the_view_pipeline(self):
        unit = self.views_service()
        self.freeze(unit)
        baseline = unit.load_current(self.owner, self.comparison['id'], 'baseline')
        nominee = unit.load_current(self.owner, self.comparison['id'], 'candidate')
        self.assertTrue(baseline.content.startswith(b'---\r\n'))
        begin = baseline.content.index(b'Retain owner rules.')
        self.assertEqual(baseline.content[:begin], nominee.content[:begin])
        self.assertEqual(baseline.content, self.f.f.f.skill.read_bytes())


class PlainBomBytesTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        write = Path.write_bytes

        def initial(path, raw):
            if path.name == 'SKILL.md' and raw.startswith(b'---\nname: Owner report\n'):
                raw = b'\xef\xbb\xbfOwner report description.\r\nRetain owner rules.\r\n'
            return write(path, raw)

        with patch.object(Path, 'write_bytes', initial):
            sources.SourceFixture.setUp(self)

    async def test_supported_plain_bom_crlf_keeps_exact_implicit_description_prefix(self):
        unit = self.views_service()
        self.freeze(unit)
        baseline = unit.load_current(self.owner, self.comparison['id'], 'baseline')
        nominee = unit.load_current(self.owner, self.comparison['id'], 'candidate')
        self.assertTrue(baseline.content.startswith(b'\xef\xbb\xbfOwner report description.\r\n'))
        begin = baseline.content.index(b'Retain owner rules.')
        self.assertEqual(baseline.content[:begin], nominee.content[:begin])
        self.assertEqual(baseline.content, self.f.f.f.skill.read_bytes())


class RequirementHarness(sources.SourceFixture):
    requirement_ref = 'references/checks.md'
    grant_requirement = True

    def setUp(self):
        import test_improvement_host_snapshots as host
        from improvement_trial_context import ContextSource, capture_context

        capture = host.capture_source

        def with_pointer(root, kind, slug, **kw_args):
            if kind == 'skill' and slug == 'report':
                location = Path(root) / 'skills/report/SKILL.md'
                marker = ('Use ' + self.requirement_ref + '\n').encode()
                plain = location.read_bytes()
                if marker not in plain:
                    util = location.parent / self.requirement_ref
                    util.parent.mkdir(parents=True)
                    util.write_bytes(b'Declared helper data; never execute this fixture.\n')
                    location.write_bytes(plain + marker)
            return capture(root, kind, slug, **kw_args)

        def context(fixture, principal, surface, targets):
            chosen = [ContextSource('owner', Path(principal.brain_id), 'owner.md')]
            if self.grant_requirement:
                chosen.append(
                    ContextSource(
                        'declared-checks',
                        Path(principal.brain_id),
                        'skills/report/' + self.requirement_ref,
                    )
                )
            return capture_context(chosen, surface=surface, complete_plan=True)

        self.enterContext(patch.object(host, 'capture_source', side_effect=with_pointer))
        self.enterContext(patch.object(host.HostSnapshotTests, 'context_capture', context))
        sources.SourceFixture.setUp(self)

    def body_patch(self, replacement=None):
        if replacement is None:
            replacement = (
                'Retain owner rules.\nCheck the subtotal.\nUse ' + self.requirement_ref + '\n'
            )
        return sources.SourceFixture.body_patch(self, replacement)


class GrantedRequirementTests(RequirementHarness, unittest.IsolatedAsyncioTestCase):
    async def test_actual_granted_markdown_dependency_is_pinned_and_change_denies_resolution(self):
        unit = self.views_service()
        self.freeze(unit)
        settled = unit.load_current(self.owner, self.comparison['id'], 'candidate')
        evidence = self.semantic_subject.current_evidence(self.owner, self.proposal['id'])
        self.assertEqual(evidence['dependencies']['verdict'], 'pass')
        self.assertEqual(
            settled.manifest['semantic']['dependency_hash'], IM._hash(evidence['dependencies'])
        )
        self.assertEqual(len(settled.manifest['assets']), 1)
        (self.f.f.f.skill.parent / self.requirement_ref).write_bytes(
            b'Unreviewed dependency data change.\n'
        )
        with self.assertRaises((IM.ConflictError, PermissionError)):
            unit.load_current(self.owner, self.comparison['id'], 'candidate')


class UngrantedRequirementTests(RequirementHarness, unittest.IsolatedAsyncioTestCase):
    grant_requirement = False

    async def test_existing_ungranted_dependency_is_not_followed_or_accepted(self):
        unit, tallies = self.views_service(), self.counts()
        util, read = self.f.f.f.skill.parent / self.requirement_ref, Path.read_bytes

        def guarded(path):
            if path == util:
                raise AssertionError('View resolver cannot follow an ungranted dependency')
            return read(path)

        with (
            patch.object(Path, 'read_bytes', guarded),
            self.assertRaisesRegex(PermissionError, 'dependencies_unresolved'),
        ):
            self.freeze(unit)
        self.assertEqual(self.counts(), tallies)


class ExecutableRequirementTests(RequirementHarness, unittest.IsolatedAsyncioTestCase):
    requirement_ref = 'helpers/checks.py'

    async def test_declared_executable_reference_still_blocks_a_body_only_probe(self):
        unit, tallies = self.views_service(), self.counts()
        with self.assertRaisesRegex(PermissionError, 'dependencies_unresolved'):
            self.freeze(unit)
        self.assertEqual(self.counts(), tallies)


if __name__ == '__main__':
    unittest.main()
