"""What the fixed native bootstrap promises.

These tests never create an SDK client, never start a native child process and never
touch an account.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

bootstrap = None
if importlib.util.find_spec('improvement_native_bootstrap'):
    import improvement_native_bootstrap as bootstrap

MISSING = 'The fixed isolated bootstrap is not implemented'
# Every fixed entrypoint, mapped to the only worker script it may start.
TARGETS = {
    'trial': 'improvement_worker.py',
    'operation': 'improvement_operation_worker.py',
    'guardian': 'improvement_native_lifetime.py',
}
FRAME_LIMIT = 1 << 20
SECTIONS = ('runtime', 'source', 'imports')
# The field inside each section that holds a filesystem path.
PATH_FIELDS = {
    'runtime': ('executable', 'path'),
    'source': ('root',),
    'imports': ('site_packages',),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    """Compact, key-sorted JSON bytes, the form the bootstrap frames on the wire."""
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False
    ).encode('utf-8')


def length_prefix(size):
    return struct.pack('>I', size)


def framed(body):
    return length_prefix(len(body)) + body


def manifest(entrypoint='trial'):
    def runtime_pin(path):
        return {'path': path, 'sha256': 'a' * 64, 'volume_serial_64': 17, 'file_id_128': 'b' * 32}

    return {
        'version': 1,
        'entrypoint': entrypoint,
        'runtime': {
            'executable': runtime_pin(r'C:\Python312\python.exe'),
            'dll': runtime_pin(r'C:\Python312\python312.dll'),
        },
        'source': {
            'root': r'D:\Trusted Source\server',
            'files': {
                'improvement_native_bootstrap.py': 'c' * 64,
                'improvement_native_image.py': 'd' * 64,
                TARGETS[entrypoint]: 'e' * 64,
            },
        },
        'imports': {
            'site_packages': r'D:\Trusted Venv\Lib\site-packages',
            'files': {'owned/package.py': 'f' * 64},
        },
    }


def edited_manifest(edit):
    """Return a new manifest that ``edit`` has modified in place."""
    doc = manifest()
    edit(doc)
    return doc


def set_root_path(document, section, path):
    """Store ``path`` in the path-bearing field of one manifest section."""
    *parents, leaf = PATH_FIELDS[section]
    holder = document[section]
    for key in parents:
        holder = holder[key]
    holder[leaf] = path


class BootstrapContractTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(bootstrap, MISSING)

    def pipe(self, data):
        """Return the read end of an OS pipe preloaded with ``data``; the writer is closed."""
        read_end, write_end = os.pipe()
        self.addCleanup(os.close, read_end)
        try:
            os.write(write_end, data)
        finally:
            os.close(write_end)
        return read_end

    def assert_all_invalid(self, candidates, label):
        for candidate in candidates:
            with self.subTest(**{label: candidate}), self.assertRaises(ValueError):
                bootstrap.validate_bootstrap_manifest(candidate)

    def test_three_fixed_entrypoints_and_canonical_defensive_manifest(self):
        for entrypoint, script in TARGETS.items():
            given = manifest(entrypoint)
            checked = bootstrap.validate_bootstrap_manifest(given)
            self.assertEqual(checked, given)
            # Validation returns a copy, so wiping it leaves the caller's manifest whole.
            checked['source']['files'].clear()
            self.assertIn(script, given['source']['files'])
            encoded = bootstrap.encode_bootstrap_frame(given)
            expected_body = canonical(given)
            self.assertEqual(encoded[:4], length_prefix(len(expected_body)))
            self.assertEqual(encoded[4:], expected_body)

    def test_one_frame_preserves_exact_following_worker_packet_even_with_fragmented_reads(self):
        sent = manifest()
        trailing_packet = b'{"version":1,"private_worker_packet":"caf\xc3\xa9\\u0000"}\n'
        reader = self.pipe(bootstrap.encode_bootstrap_frame(sent) + trailing_packet)
        os_read = os.read

        def tiny_read(fd, size):
            return os_read(fd, min(size, 3))

        with patch.object(bootstrap.os, 'read', side_effect=tiny_read):
            self.assertEqual(bootstrap.read_bootstrap_frame(reader), sent)
        # Exactly one frame is consumed; the worker's bytes are still waiting in the pipe.
        self.assertEqual(os.read(reader, len(trailing_packet) + 1), trailing_packet)

    def test_truncated_empty_or_oversize_frames_fail_before_consuming_following_content(self):
        for short_input in (b'', b'\x00\x00', length_prefix(7) + b'{}'):
            with self.subTest(raw=short_input), self.assertRaises(ValueError):
                bootstrap.read_bootstrap_frame(self.pipe(short_input))
        for claimed in (0, FRAME_LIMIT + 1):
            reader = self.pipe(length_prefix(claimed) + b'NEXT')
            with self.subTest(size=claimed), self.assertRaises(ValueError):
                bootstrap.read_bootstrap_frame(reader)
            self.assertEqual(os.read(reader, 5), b'NEXT')

    def test_duplicate_json_keys_nonobjects_invalid_utf8_and_constants_are_rejected(self):
        serial = '"volume_serial_64":17'
        good_json = canonical(manifest()).decode('utf-8')
        nested_duplicate = good_json.replace(serial, f'{serial},{serial}', 1).encode()
        malformed = (
            b'{"version":1,"version":1}',
            b'[]',
            b'null',
            b'{',
            b'\xff',
            b'{"version":NaN}',
            nested_duplicate,
        )
        for body in malformed:
            with self.subTest(raw=body[:80]), self.assertRaises(ValueError):
                bootstrap.read_bootstrap_frame(self.pipe(framed(body)))

    def test_schema_refuses_additional_auth_prompt_environment_and_boolean_integer_confusion(self):
        def with_extra_field(section):
            return edited_manifest(lambda doc: doc[section].update(extra='foreign'))

        def with_serial(value):
            return edited_manifest(lambda doc: doc['runtime']['dll'].update(volume_serial_64=value))

        overrides = (
            {'version': True},
            {'version': 1.0},
            {'version': 2},
            {'auth': {}},
            {'prompt': 'private'},
            {'environment': {'KEY': 'private'}},
        )
        candidates = [None, []]
        candidates.extend(manifest() | override for override in overrides)
        candidates.extend(with_extra_field(section) for section in SECTIONS)
        # bool subclasses int, yet the volume serial has to be a genuine positive integer.
        candidates.extend(with_serial(value) for value in (True, 0, -1, 2**64, '17'))
        self.assert_all_invalid(candidates, 'value')

    def test_arbitrary_scripts_file_paths_absent_required_sources_and_broken_digests_are_declined(
        self,
    ):
        def without_source(name):
            return edited_manifest(lambda doc: doc['source']['files'].pop(name))

        def with_import_path(path):
            return edited_manifest(lambda doc: doc['imports'].update(files={path: 'a' * 64}))

        def with_worker_digest(digest):
            return edited_manifest(
                lambda doc: doc['source']['files'].update({'improvement_worker.py': digest})
            )

        candidates = [
            manifest() | {'entrypoint': 'other.py'},
            manifest() | {'entrypoint': '../improvement_worker.py'},
        ]
        candidates.extend(without_source(name) for name in manifest()['source']['files'])
        bad_import_paths = (
            '../outside.py',
            '/absolute.py',
            'C:relative.py',
            'a\\b.py',
            'a//b.py',
            'a/./b.py',
            'a.py:stream',
        )
        candidates.extend(with_import_path(path) for path in bad_import_paths)
        candidates.extend(with_worker_digest(bad) for bad in ('', 'A' * 64, 'z' * 64, True))
        self.assert_all_invalid(candidates, 'pin')

    def test_file_paths_are_windows_absolute_and_nul_surrogates_redirector_shapes_are_not_repaired(
        self,
    ):
        unacceptable = (
            'relative',
            r'C:relative',
            r'\rooted',
            '/usr/bin/python',
            'C:\\bad\x00path',
            'C:\\bad\ud800path',
        )
        for path in unacceptable:
            for section in SECTIONS:
                doc = manifest()
                set_root_path(doc, section, path)
                with (
                    self.subTest(path=repr(path), location=section),
                    self.assertRaises(ValueError),
                ):
                    bootstrap.validate_bootstrap_manifest(doc)

    def test_frame_encoder_refuses_python_only_payloads_and_excessive_pin_inventory(self):
        oversized = {f'{n}.py': 'a' * 64 for n in range(4097)}
        for files in ({'bad.py': b'bytes'}, {'bad.py': object()}, oversized):
            doc = manifest()
            doc['imports']['files'] = files
            with self.subTest(count=len(files)), self.assertRaises(ValueError):
                bootstrap.encode_bootstrap_frame(doc)

    def test_close_failure_retains_complete_account_owner_and_retries_only_unclosed_resources(self):
        keeper = bootstrap.BootstrapOwner(manifest())
        closed = []

        class FakeResource:
            def __init__(self, name, fail_once=False):
                self.name = name
                self.fail_once = fail_once

            def close(self):
                closed.append(self.name)
                if not self.fail_once:
                    return
                self.fail_once = False
                raise OSError('controlled_close_failure')

        guard, dll_dir, reader = (
            FakeResource('guard'),
            FakeResource('dll_dir', fail_once=True),
            FakeResource('reader'),
        )
        keeper._resources.extend([guard, dll_dir, reader])

        # Closing runs newest first; the one that fails and everything older stay held.
        with self.assertRaisesRegex(OSError, 'controlled_close_failure') as raised:
            keeper.close()
        self.assertIs(raised.exception.owner, keeper)
        self.assertEqual(closed, ['reader', 'dll_dir'])
        self.assertEqual(keeper._resources, [guard, dll_dir])

        for _ in range(2):
            keeper.close()
        self.assertEqual(closed, ['reader', 'dll_dir', 'dll_dir', 'guard'])
        self.assertEqual(keeper._resources, [])

    def test_bootstrap_tidy_error_retains_account_owner_and_preserves_the_target_failure(self):
        target_error = RuntimeError('controlled_target_failure')
        cleanup_error = OSError('controlled_cleanup_failure')

        def raiser(error):
            def fail():
                raise error

            return fail

        fake_keeper = SimpleNamespace(
            prepare=lambda: None, run_target=raiser(target_error), close=raiser(cleanup_error)
        )
        with (
            patch.object(bootstrap, 'read_bootstrap_frame', return_value=manifest()),
            patch.object(bootstrap, 'BootstrapOwner', return_value=fake_keeper),
            patch.object(bootstrap.sys, 'argv', ['improvement_native_bootstrap.py']),
            self.assertRaisesRegex(OSError, 'controlled_cleanup_failure') as raised,
        ):
            bootstrap.bootstrap_main()
        self.assertIs(raised.exception.owner, fake_keeper)
        self.assertIs(raised.exception.__cause__, target_error)

    @unittest.skipIf(os.name == 'nt', 'Linux-safe import and explicit Windows-only runtime')
    def test_module_import_is_pure_but_actual_bootstrap_runtime_requires_windows(self):
        keeper = bootstrap.BootstrapOwner(manifest())
        with self.assertRaisesRegex(OSError, 'windows'):
            keeper.prepare()
        keeper.close()


def loaded_sdk_modules():
    return {name for name in sys.modules if name.startswith('claude_agent_sdk')}


@unittest.skipUnless(os.name == 'nt', 'Real in-process Windows declared-file guards')
class WindowsBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(bootstrap, MISSING)

    def test_actual_module_file_paths_are_seen_state_and_venv_executable_is_not_silently_rebound(
        self,
    ):
        runtime = bootstrap._runtime_paths()
        self.assertEqual(set(runtime), {'executable', 'dll'})
        self.assertTrue(all(Path(p).is_absolute() and Path(p).is_file() for p in runtime.values()))
        # In a venv the launcher is not the base interpreter. Pinning the launcher must not
        # be silently swapped for the real executable behind it.
        launcher = Path(sys.executable)
        if Path(runtime['executable']) == launcher:
            return
        doc = manifest()
        doc['runtime']['executable']['path'] = str(launcher)
        keeper = bootstrap.BootstrapOwner(doc)
        with (
            patch.object(bootstrap, '_require_isolated', return_value=None),
            self.assertRaises(ValueError),
        ):
            keeper.prepare()
        keeper.close()

    def test_exact_declared_files_fixed_target_and_retained_dll_directory_without_sdk_import(self):
        # Only the isolation flags and a direct-base sys.executable are simulated. The module
        # paths of the runtime and the NTFS file guards are real.
        runtime = bootstrap._runtime_paths()
        import msvcrt
        import improvement_native_image as image

        sdk_at_start = loaded_sdk_modules()
        # The runner may pass a deep NAOTA_TEST_TMP down through _paths; a short temp root
        # keeps the guarded handles under the MAX_PATH limit.
        appdata = os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local'))
        with tempfile.TemporaryDirectory(prefix='jb-', dir=Path(appdata) / 'Temp') as tmp:
            source = Path(tmp) / 'server'
            packages = Path(tmp) / 'site-packages'
            win32 = packages / 'win32'
            source.mkdir()
            for folder in (packages, win32, win32 / 'lib', packages / 'pywin32_system32'):
                folder.mkdir(exist_ok=True)
            copies = {
                'improvement_native_bootstrap.py': Path(bootstrap.__file__),
                'improvement_native_image.py': SERVER / 'improvement_native_image.py',
            }
            for name, origin in copies.items():
                (source / name).write_bytes(origin.read_bytes())
            # The guardian target just checks for a bare argv and exits with status 7.
            target = source / 'improvement_native_lifetime.py'
            target.write_bytes(b'import sys\nassert sys.argv == [__file__]\nraise SystemExit(7)\n')

            def pin_file(path):
                content_hash = sha(Path(path).read_bytes())
                with image.ImageReadGuard(path, content_hash) as guard, open(path, 'rb') as fh:
                    seen = guard.compare_file_handle(msvcrt.get_osfhandle(fh.fileno()))['actual']
                return {
                    'path': str(path),
                    'sha256': content_hash,
                    'volume_serial_64': seen['volume_serial_64'],
                    'file_id_128': seen['file_id_128'],
                }

            doc = {
                'version': 1,
                'entrypoint': 'guardian',
                'runtime': {role: pin_file(path) for role, path in runtime.items()},
                'source': {
                    'root': str(source),
                    'files': {entry.name: sha(entry.read_bytes()) for entry in source.iterdir()},
                },
                'imports': {'site_packages': str(packages), 'files': {}},
            }
            path_before = sys.path[:]
            argv_before = sys.argv[:]
            executable = runtime['executable']
            with (
                patch.object(
                    bootstrap, '__file__', str(source / 'improvement_native_bootstrap.py')
                ),
                patch.object(bootstrap, '_require_isolated', return_value=None),
                patch.object(bootstrap.sys, 'executable', executable),
                patch.object(bootstrap.sys, '_base_executable', executable),
            ):
                keeper = bootstrap.BootstrapOwner(doc)
                prepared = keeper.prepare()
                try:
                    self.assertEqual(
                        prepared['coverage'],
                        {
                            'declared_pins': 'verified',
                            'unlisted_import_exclusion': 'unknown',
                            'initial_loaded_sections': 'unknown',
                            'host_manifest_authentication': 'external_required',
                        },
                    )
                    leading = [str(source), str(packages), str(win32), str(win32 / 'lib')]
                    self.assertEqual(sys.path[:4], leading)
                    # The declared target cannot be written while the bootstrap is prepared.
                    with self.assertRaises(PermissionError):
                        target.write_bytes(b'changed')
                    self.assertEqual(keeper.run_target(), 7)
                    self.assertEqual(sys.argv, argv_before)
                    self.assertEqual(loaded_sdk_modules(), sdk_at_start)
                finally:
                    keeper.close()
            self.assertEqual(sys.path, path_before)
            # Once closed, the lock is released and writing works again.
            target.write_bytes(b'released')


if __name__ == '__main__':
    unittest.main()
