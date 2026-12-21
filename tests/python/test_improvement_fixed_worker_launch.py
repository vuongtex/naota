"""Tests for the fixed worker factory, driven only by engineering fixtures.

No SDK, CLI or account is involved anywhere in this file.
"""

from _paths import ROOT, SERVER  # noqa: F401

import ctypes
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

JOB_HANDLE = 10
FACTORY_MODULE = 'improvement_fixed_worker_launch'


def stdio_handles():
    return {'stdin': 11, 'stdout': 12, 'stderr': 13}


def load_factory(case):
    """Import the factory module, failing the calling test cleanly when it is absent."""
    case.assertIsNotNone(importlib.util.find_spec(FACTORY_MODULE), 'fixed worker factory missing')
    return importlib.import_module(FACTORY_MODULE)


def file_pin(path):
    return {'path': path, 'sha256': 'a' * 64, 'volume_serial_64': 1, 'file_id_128': 'b' * 32}


def sample_policy():
    """A well-formed launch policy whose pins point at made-up Windows paths."""
    bootstrap = {
        'version': 1,
        'entrypoint': 'trial',
        'runtime': {
            'executable': file_pin(r'C:\Python\python.exe'),
            'dll': file_pin(r'C:\Python\python313.dll'),
        },
        'source': {
            'root': r'C:\source',
            'files': {
                'improvement_native_bootstrap.py': 'c' * 64,
                'improvement_native_image.py': 'd' * 64,
                'improvement_worker.py': 'e' * 64,
            },
        },
        'imports': {'site_packages': r'C:\packages', 'files': {}},
    }
    return {'version': 1, 'scratch': r'C:\scratch', 'bootstrap': bootstrap}


class StrSubclass(str):
    """A str look-alike; the policy accepts only the exact built-in type."""


class FixedWorkerContractTests(unittest.TestCase):
    def make_launcher(self, launch_policy=None, **options):
        options.setdefault('job_handle', JOB_HANDLE)
        options.setdefault('stdio', stdio_handles())
        if launch_policy is None:
            launch_policy = sample_policy()
        return load_factory(self).FixedWorkerLaunch(launch_policy, **options)

    def assert_rejected(self, launch_policy=None, **options):
        with self.assertRaises((ValueError, TypeError)):
            self.make_launcher(launch_policy, **options)

    def test_closed_policy_and_borrowed_capabilities_are_defensively_copied(self):
        caller_policy = sample_policy()
        caller_stdio = stdio_handles()
        launcher = self.make_launcher(caller_policy, stdio=caller_stdio)
        # Mutating what the caller passed in must not leak into the launcher.
        caller_policy['bootstrap']['entrypoint'] = 'operation'
        caller_stdio['stdin'] = 99
        self.assertFalse(launcher.created)
        self.assertIsNone(launcher.capabilities)
        self.assertFalse(launcher.temporary_duplicates_closed)
        launcher.close()
        with self.assertRaises((ValueError, OSError)):
            launcher.launch()

    def test_version_types_additional_authority_and_arbitrary_dispatch_refuse(self):
        widened = (
            {'version': True},
            {'version': 2},
            {'argv': ['other.py']},
            {'env': {'TOKEN': 'private'}},
            {'model': 'private'},
            {'cwd': r'C:\elsewhere'},
            {'parent_process': 20},
        )
        for extra in widened:
            with self.subTest(change=extra):
                self.assert_rejected({**sample_policy(), **extra})
        # The factory launches the trial entrypoint and nothing else.
        for entrypoint in ('guardian', 'other', True):
            with self.subTest(entry=entrypoint):
                candidate = sample_policy()
                candidate['bootstrap']['entrypoint'] = entrypoint
                self.assert_rejected(candidate)

    def test_pin_file_paths_hashes_and_builtin_only_contract_refuse(self):
        bad_roots = (
            'relative',
            r'\\server\share\file',
            r'C:\source\..\evil',
            'C:\\bad\x00x',
            'C:\\bad\ud800',
            r'C:\source:stream',
        )
        for bad_root in bad_roots:
            with self.subTest(path=repr(bad_root)):
                candidate = sample_policy()
                candidate['bootstrap']['source']['root'] = bad_root
                self.assert_rejected(candidate)

        def uppercase_digest(doc):
            doc['bootstrap']['source']['files']['improvement_worker.py'] = 'X' * 64

        def boolean_serial(doc):
            doc['bootstrap']['runtime']['dll']['volume_serial_64'] = True

        def str_subclass_scratch(doc):
            doc['scratch'] = StrSubclass(doc['scratch'])

        damages = {
            'hash': uppercase_digest,
            'identity': boolean_serial,
            'subclass': str_subclass_scratch,
        }
        for label, damage in damages.items():
            candidate = sample_policy()
            damage(candidate)
            with self.subTest(mutation=label):
                self.assert_rejected(candidate)

    def test_metadata_work_stdio_aliases_nonhandles_and_additional_roles_refuse(self):
        def stdio(**changes):
            return {**stdio_handles(), **changes}

        missing_stderr = stdio()
        del missing_stderr['stderr']
        rejected_stdio = (
            missing_stderr,
            stdio(control=14),
            stdio(stdin=True),
            stdio(stdout=11),
            stdio(stdin=JOB_HANDLE),
            stdio(stdin=-1),
        )
        for handles in rejected_stdio:
            with self.subTest(stdio=handles):
                self.assert_rejected(stdio=handles)
        for extra_metadata in ({'read': 14}, {'socket': 15}, [], True):
            with self.subTest(metadata=extra_metadata):
                self.assert_rejected(metadata=extra_metadata)

    @unittest.skipIf(os.name == 'nt', 'Linux import/refusal contract')
    def test_linux_import_is_safe_and_launch_refuses_explicitly(self):
        launcher = self.make_launcher()
        with self.assertRaises(OSError):
            launcher.launch()
        launcher.close()


# Source that replaces the bootstrap slot. Once running it writes marker.json describing its
# own interpreter flags and environment, and probes that the job handle and the control pipe
# were not inherited.
WORKER_STUB = """import ctypes
import json
import os
import sys
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.QueryInformationJobObject.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
kernel.QueryInformationJobObject.restype = ctypes.c_int
kernel.GetNamedPipeInfo.argtypes = [ctypes.c_void_p] * 5
kernel.GetNamedPipeInfo.restype = ctypes.c_int
buffer = ctypes.create_string_buffer(48)
job_visible = kernel.QueryInformationJobObject(EXPECT_ABSENT[0], 1, buffer, len(buffer), None)
pipe_visible = kernel.GetNamedPipeInfo(EXPECT_ABSENT[1], None, None, None, None)
report = {
    'isolated': sys.flags.isolated,
    'no_site': sys.flags.no_site,
    'no_bytecode': sys.dont_write_bytecode,
    'site_loaded': 'site' in sys.modules,
    'cwd': os.getcwd(),
    'home': os.environ.get('HOME'),
    'private': os.environ.get('FIXED_FACTORY_SECRET'),
    'absent': [bool(job_visible), bool(pipe_visible)],
}
marker_path = os.path.join(os.path.dirname(__file__), 'marker.json')
with open(marker_path, 'w', encoding='utf-8') as out:
    json.dump(report, out)
os.write(1, b'FIXED_WORKER_MARKER\\n')
"""

DBG_CONTINUE = 0x00010002
DBG_EXCEPTION_NOT_HANDLED = 0x80010001
BREAKPOINT_CODES = (0x80000003, 0x80000004)
EXCEPTION_EVENT = 1
CREATE_PROCESS_EVENT = 3
EXIT_PROCESS_EVENT = 5
LOAD_DLL_EVENT = 6
JOB_LIMIT_KILL_ON_CLOSE = 0x2000
EXTENDED_LIMIT_INFO_CLASS = 9
HANDLE_FLAG_INHERIT = 1
HANDLE_FLAG_PROTECT_FROM_CLOSE = 2
DRAIN_SECONDS = 8
POLL_SECONDS = 0.002


def kernel32():
    from ctypes import wintypes

    lib = ctypes.WinDLL('kernel32', use_last_error=True)
    lib.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
    lib.SetHandleInformation.restype = wintypes.BOOL
    return lib


def extended_limits_type():
    """Build ctypes mirrors of JOBOBJECT_EXTENDED_LIMIT_INFORMATION and its parts."""
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ('process', ctypes.c_longlong),
            ('job', ctypes.c_longlong),
            ('flags', wintypes.DWORD),
            ('min', ctypes.c_size_t),
            ('max', ctypes.c_size_t),
            ('active', wintypes.DWORD),
            ('affinity', ctypes.c_size_t),
            ('priority', wintypes.DWORD),
            ('scheduling', wintypes.DWORD),
        ]

    class IoCounters(ctypes.Structure):
        _fields_ = [(field, ctypes.c_ulonglong) for field in 'abcdef']

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ('basic', BasicLimits),
            ('io', IoCounters),
            ('process_mem', ctypes.c_size_t),
            ('job_mem', ctypes.c_size_t),
            ('peak_process', ctypes.c_size_t),
            ('peak_job', ctypes.c_size_t),
        ]

    return ExtendedLimits


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipUnless(os.name == 'nt', 'Actual Windows CreateProcessW/JOB_LIST engineering fixture')
class FixedWorkerWindowsTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_factory(self)
        from improvement_native_capture_win32 import backend
        from improvement_native_bootstrap import _runtime_paths
        import improvement_native_image as image
        import msvcrt

        self.debug = backend()
        self.api = self.mod._backend()
        self.image = image
        self.msvcrt = msvcrt
        self.launchers = []
        self.debug_states = {}

        # Keep the temp root short so every guarded path fits under MAX_PATH.
        appdata = os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))
        temp = tempfile.TemporaryDirectory(prefix='jf-', dir=Path(appdata) / 'Temp')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source_dir = self.root / 's'
        packages_dir = self.root / 'p'
        scratch_dir = self.root / 'scratch'
        for folder in (source_dir, packages_dir, scratch_dir):
            folder.mkdir()
        self.marker = source_dir / 'marker.json'

        self.job = self.make_work()
        self.control_r, self.control_w = self.open_pipe()
        hidden = [self.job, msvcrt.get_osfhandle(self.control_w)]
        (source_dir / 'improvement_native_bootstrap.py').write_text(
            f'EXPECT_ABSENT={hidden!r}\n{WORKER_STUB}', encoding='utf-8'
        )
        image_source = (SERVER / 'improvement_native_image.py').read_bytes()
        (source_dir / 'improvement_native_image.py').write_bytes(image_source)
        (source_dir / 'improvement_worker.py').write_text(
            '# fixed selected entry\n', encoding='utf-8'
        )

        runtime = {role: self.pin_runtime(path) for role, path in _runtime_paths().items()}
        self.policy = {
            'version': 1,
            'scratch': str(scratch_dir),
            'bootstrap': {
                'version': 1,
                'entrypoint': 'trial',
                'runtime': runtime,
                'source': {
                    'root': str(source_dir),
                    'files': {entry.name: sha256_file(entry) for entry in source_dir.iterdir()},
                },
                'imports': {'site_packages': str(packages_dir), 'files': {}},
            },
        }

        self.input_r, self.input_w = self.open_pipe()
        self.output_r, self.output_w = self.open_pipe()
        self.error_r, self.error_w = self.open_pipe()
        to_handle = msvcrt.get_osfhandle
        self.stdio = {
            'stdin': to_handle(self.input_r),
            'stdout': to_handle(self.output_w),
            'stderr': to_handle(self.error_w),
        }
        self.addCleanup(self.tidy_launchers)

    def open_pipe(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        return read_fd, write_fd

    def pin_runtime(self, path):
        """Pin a runtime file by digest and by the volume/file identity Windows reports."""
        digest = sha256_file(path)
        with self.image.ImageReadGuard(path, digest) as guard, open(path, 'rb') as handle:
            native = self.msvcrt.get_osfhandle(handle.fileno())
            seen = guard.compare_file_handle(native)['actual']
        return {
            'sha256': seen['sha256'],
            'volume_serial_64': seen['volume_serial_64'],
            'file_id_128': seen['file_id_128'],
            'path': path,
        }

    @property
    def worker_file(self):
        return Path(self.policy['bootstrap']['source']['root']) / 'improvement_worker.py'

    def make_work(self, *, kill=True, inherit=False):
        """Create a real job object, optionally kill-on-close and inheritable."""
        from ctypes import wintypes

        lib = kernel32()
        lib.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        lib.CreateJobObjectW.restype = wintypes.HANDLE
        lib.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        lib.SetInformationJobObject.restype = wintypes.BOOL
        job = lib.CreateJobObjectW(None, None)
        self.assertTrue(job)
        self.addCleanup(self.debug.close, job)
        limits = extended_limits_type()()
        limits.basic.flags = JOB_LIMIT_KILL_ON_CLOSE if kill else 0
        applied = lib.SetInformationJobObject(
            job, EXTENDED_LIMIT_INFO_CLASS, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        self.assertTrue(applied)
        self.assertTrue(lib.SetHandleInformation(job, HANDLE_FLAG_INHERIT, int(inherit)))
        return job

    def launcher(self, **options):
        job = options.pop('job_handle', self.job)
        stdio = options.pop('stdio', self.stdio)
        made = self.mod.FixedWorkerLaunch(self.policy, job_handle=job, stdio=stdio, **options)
        self.launchers.append(made)
        return made

    def expect_launch_error(self, launcher):
        """Assert that launch raises OSError and hand back that error."""
        with self.assertRaises(OSError) as raised:
            launcher.launch()
        return raised.exception

    def assert_refused_before_create(self, launcher):
        self.expect_launch_error(launcher)
        self.assertFalse(launcher.created)
        launcher.close()

    def set_close_protection(self, handle, protected):
        mask = HANDLE_FLAG_PROTECT_FROM_CLOSE
        self.assertTrue(kernel32().SetHandleInformation(handle, mask, mask if protected else 0))

    def close_failing_first_time(self, real_close, first_failures):
        """Wrap close so its very first call fails natively, by protecting the handle."""

        def close(handle):
            if first_failures:
                return real_close(handle)
            first_failures.append(handle)
            self.set_close_protection(handle, True)
            try:
                return real_close(handle)
            finally:
                self.set_close_protection(handle, False)

        return close

    def drain(self, launcher, *, allow=False):
        """Play debugger: resume the child, kill it unless allowed, and wait until it exits."""
        granted = launcher.capabilities
        if granted is None:
            return
        progress = self.debug_states.setdefault(
            launcher, {'resumed': False, 'terminated': False, 'exit': False}
        )
        if not progress['resumed']:
            self.debug.enable_kill()
            self.assertEqual(self.debug.resume(granted['thread_handle']), 1)
            progress['resumed'] = True
        if not (allow or progress['terminated'] or progress['exit']):
            self.debug.terminate(granted['process_handle'])
            progress['terminated'] = True

        give_up_at = time.monotonic() + DRAIN_SECONDS
        while not progress['exit']:
            event = self.debug.next_event()
            if event is None:
                if time.monotonic() > give_up_at:
                    self.fail('test root debug drain deadline')
                time.sleep(POLL_SECONDS)
                continue
            self.assertEqual(event.pid, granted['pid'])
            self.close_event_file(event)
            self.debug.continue_event(event, self.continue_status(event))
            progress['exit'] = event.code == EXIT_PROCESS_EVENT
        while not self.debug.wait(granted['process_handle']):
            if time.monotonic() > give_up_at:
                self.fail('test process object exit deadline')
            time.sleep(POLL_SECONDS)

    def close_event_file(self, event):
        # The debugger owns the file handles it is given for the image and for each DLL.
        if event.code == CREATE_PROCESS_EVENT and event.data.create.file:
            self.debug.close(event.data.create.file)
        if event.code == LOAD_DLL_EVENT and event.data.dll.file:
            self.debug.close(event.data.dll.file)

    @staticmethod
    def continue_status(event):
        if event.code != EXCEPTION_EVENT:
            return DBG_CONTINUE
        if event.data.exception.record.code in BREAKPOINT_CODES:
            return DBG_CONTINUE
        return DBG_EXCEPTION_NOT_HANDLED

    def tidy_launchers(self):
        for launcher in self.launchers:
            alive = (
                launcher.created
                and launcher.capabilities is not None
                and not self.debug.wait(launcher.capabilities['process_handle'])
            )
            if alive:
                self.drain(launcher)
            launcher.close()

    def interrupt_after(self, method_name, record=None):
        """Patch an api method: the real call runs, then a KeyboardInterrupt is raised."""
        original = getattr(self.api, method_name)

        def run_then_interrupt(*args):
            result = original(*args)
            if record is not None:
                record(result, args)
            raise KeyboardInterrupt(f'controlled {method_name}-return interruption')

        return patch.object(self.api, method_name, side_effect=run_then_interrupt)

    def assert_child_in_job(self, launcher):
        self.assertTrue(self.api.in_job(launcher.capabilities['process_handle'], self.job))

    def test_actual_work_membership_precedes_any_resume_and_fixed_stub_runs(self):
        launcher = self.launcher()
        with patch.dict(os.environ, {'FIXED_FACTORY_SECRET': 'never-copy'}):
            launcher.launch()
        granted = launcher.capabilities
        expected_keys = {'process_handle', 'thread_handle', 'pid', 'tid', 'birth', 'thread_birth'}
        self.assertEqual(set(granted), expected_keys)
        # Still suspended inside the job, so the stub has not written anything yet.
        self.assertTrue(self.api.in_job(granted['process_handle'], self.job))
        self.assertFalse(self.marker.exists())
        self.assertTrue(launcher.temporary_duplicates_closed)
        snapshot = launcher.capabilities
        snapshot['pid'] = 1
        self.assertEqual(launcher.capabilities['pid'], granted['pid'])
        with self.assertRaises(OSError):
            launcher.close()

        self.drain(launcher, allow=True)
        self.assertEqual(os.read(self.output_r, 4096), b'FIXED_WORKER_MARKER\n')
        report = json.loads(self.marker.read_text(encoding='utf-8'))
        bootstrap = self.policy['bootstrap']
        expected_report = {
            'isolated': 1,
            'no_site': 1,
            'no_bytecode': True,
            'site_loaded': False,
            'cwd': bootstrap['source']['root'],
            'home': self.policy['scratch'],
            'private': None,
            'absent': [False, False],
        }
        self.assertEqual(report, expected_report)
        launcher.close()
        self.assertIsNone(launcher.capabilities)
        self.assertTrue(self.api.handle_flags(self.job) == 0)
        # Closing the launcher leaves the borrowed stdio handles open.
        for borrowed in self.stdio.values():
            self.api.handle_flags(borrowed)

    def test_non_kill_or_inheritable_or_nonempty_work_refuses_without_creation(self):
        unsuitable_jobs = (self.make_work(kill=False), self.make_work(inherit=True))
        for job in unsuitable_jobs:
            launcher = self.launcher(job_handle=job)
            error = self.expect_launch_error(launcher)
            self.assertIs(error.owner, launcher)
            self.assertFalse(launcher.created)
            launcher.close()

        # Once a worker lives in the job the job is no longer empty: a second launch fails.
        occupant = self.launcher()
        occupant.launch()
        latecomer = self.launcher()
        self.expect_launch_error(latecomer)
        self.assertFalse(latecomer.created)
        self.drain(occupant)
        occupant.close()
        latecomer.close()

    def test_disk_stdio_and_wrong_direction_pipe_refuse(self):
        to_handle = self.msvcrt.get_osfhandle
        with open(self.marker, 'wb') as disk_file:
            file_as_stdin = {**self.stdio, 'stdin': to_handle(disk_file.fileno())}
            self.assert_refused_before_create(self.launcher(stdio=file_as_stdin))
        reversed_pipe = {**self.stdio, 'stdin': to_handle(self.input_w)}
        self.assert_refused_before_create(self.launcher(stdio=reversed_pipe))

    def test_declared_bytes_and_runtime_identity_drift_refuse_before_create(self):
        dll = self.policy['bootstrap']['runtime']['dll']
        genuine_id = dll['file_id_128']
        dll['file_id_128'] = '0' * 32
        self.assert_refused_before_create(self.launcher())
        dll['file_id_128'] = genuine_id

        self.worker_file.write_text('drift\n', encoding='utf-8')
        self.assert_refused_before_create(self.launcher())

    def test_native_attribute_failure_refuses_without_fallback_and_keeps_account_owner(self):
        launcher = self.launcher()
        failure = OSError('PRIVATE_ATTRIBUTE_FAILURE')
        with patch.object(self.api, 'attributes', side_effect=failure):
            error = self.expect_launch_error(launcher)
        self.assertIs(error.owner, launcher)
        self.assertNotIn('PRIVATE_ATTRIBUTE_FAILURE', str(error))
        self.assertFalse(launcher.created)
        launcher.close()
        for borrowed in self.stdio.values():
            self.api.handle_flags(borrowed)

    def test_post_create_close_failure_retains_unparsed_root_and_retries_after_terminal(self):
        launcher = self.launcher()
        flaky_close = self.close_failing_first_time(self.api.close, [])
        with patch.object(self.api, 'close', side_effect=flaky_close):
            error = self.expect_launch_error(launcher)
        self.assertIs(error.owner, launcher)
        self.assertTrue(launcher.created)
        self.assertFalse(launcher.temporary_duplicates_closed)
        self.assert_child_in_job(launcher)
        self.assertFalse(self.marker.exists())
        # The child has not exited, so close keeps refusing until it is drained.
        with self.assertRaises(OSError):
            launcher.close()
        self.drain(launcher)
        launcher.close()
        self.assertIsNone(launcher.capabilities)

    def test_failed_post_create_observation_keeps_root_and_guarded_bytes_until_terminal(self):
        launcher = self.launcher()
        with patch.object(self.api, 'in_job', return_value=False):
            error = self.expect_launch_error(launcher)
        self.assertIs(error.owner, launcher)
        self.assertTrue(launcher.created)
        with self.assertRaises(PermissionError):
            self.worker_file.write_text('refused', encoding='utf-8')
        self.assert_child_in_job(launcher)
        self.drain(launcher)
        launcher.close()
        self.worker_file.write_text('released', encoding='utf-8')

    def test_terminal_unparsed_handle_close_failure_can_retry_without_dropping_handle(self):
        launcher = self.launcher()
        launcher.launch()
        self.drain(launcher)
        first_failures = []
        flaky_close = self.close_failing_first_time(self.api.close, first_failures)
        with patch.object(self.api, 'close', side_effect=flaky_close):
            with self.assertRaises(OSError) as raised:
                launcher.close()
        self.assertIs(raised.exception.owner, launcher)
        self.assertEqual(launcher.capabilities['thread_handle'], first_failures[0])
        launcher.close()
        self.assertIsNone(launcher.capabilities)

    def test_interrupted_native_success_adopts_populated_process_information(self):
        launcher = self.launcher()
        with self.interrupt_after('create'):
            error = self.expect_launch_error(launcher)
        self.assertIs(error.owner, launcher)
        self.assertTrue(launcher.created)
        self.assert_child_in_job(launcher)
        self.drain(launcher)
        launcher.close()

    def test_interrupted_duplicate_success_keeps_real_pipe_capability_for_close(self):
        launcher = self.launcher()
        copies = []

        def remember_copy(result, args):
            copies.append(result if len(args) == 1 else args[1].value)

        with self.interrupt_after('duplicate', remember_copy):
            error = self.expect_launch_error(launcher)
        self.assertIs(error.owner, launcher)
        self.assertFalse(launcher.created)
        self.assertEqual(len(copies), 1)
        self.assertEqual(self.api.handle_flags(copies[0]) & HANDLE_FLAG_INHERIT, 1)
        launcher.close()
        # A duplicate that is still valid after close means the launcher leaked it.
        try:
            self.api.handle_flags(copies[0])
        except OSError:
            return
        self.api.close(copies[0])
        self.fail('interrupted successful DuplicateHandle was not owned for close')

    def test_interrupted_attribute_success_keeps_initialized_storage_for_remove(self):
        launcher = self.launcher()
        storages = []

        def remember_storage(result, args):
            storages.append(result if len(args) == 2 else args[2])

        with self.interrupt_after('attributes', remember_storage):
            error = self.expect_launch_error(launcher)
        self.assertIs(error.owner, launcher)
        self.assertFalse(launcher.created)
        storage = storages[0]
        self.assertTrue(storage.live)
        launcher.close()
        if storage.live:
            storage.close()
            self.fail('interrupted initialized attributes were not owned for delete')

    def test_oserror_after_real_close_keeps_unknown_state_and_never_retries_handle(self):
        launcher = self.launcher()
        launcher.launch()
        self.drain(launcher)
        granted = launcher.capabilities
        original_close = self.api.close
        attempted = []

        def close_then_fail(handle):
            attempted.append(handle)
            original_close(handle)
            raise OSError('controlled exception after successful native close')

        try:
            with patch.object(self.api, 'close', side_effect=close_then_fail):
                with self.assertRaises(OSError) as raised:
                    launcher.close()
                self.assertIs(raised.exception.owner, launcher)
                with self.assertRaises(OSError):
                    launcher.close()
            self.api.handle_flags(granted['process_handle'])
            self.assertEqual(
                attempted.count(granted['thread_handle']),
                1,
                'unknown close result must not be retried',
            )
        finally:
            # Only the fixture knows that the first native close succeeded and that every
            # source pin had already been released; the production code cannot tell.
            original_close(granted['process_handle'])
            self.launchers.remove(launcher)


if __name__ == '__main__':
    unittest.main()
