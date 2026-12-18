"""Windows job ownership must outlive asynchronous native termination."""

from _paths import ROOT, SERVER  # noqa: F401

import ctypes
import asyncio
import io
import json
import subprocess
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from pathlib import Path

import improvement_worker as worker

_REAL_POPEN = subprocess.Popen


class Accounting(ctypes.Structure):
    _fields_ = [
        ('user', ctypes.c_int64),
        ('kernel', ctypes.c_int64),
        ('period_user', ctypes.c_int64),
        ('period_kernel', ctypes.c_int64),
        ('faults', ctypes.c_uint32),
        ('total', ctypes.c_uint32),
        ('active', ctypes.c_uint32),
        ('terminated', ctypes.c_uint32),
    ]


class WorkerQuiescenceTests(unittest.TestCase):
    def group(self, counts):
        seen_handles = []

        def query(handle, info_class, buffer, size, returned):
            self.assertEqual(handle, 123)
            if info_class == 3:
                return True
            self.assertEqual(info_class, 1)
            self.assertEqual(size, ctypes.sizeof(Accounting))
            active_count = counts.pop(0)
            ctypes.cast(buffer, ctypes.POINTER(Accounting)).contents.active = active_count
            seen_handles.append(active_count)
            return True

        fake_kernel = SimpleNamespace(
            TerminateJobObject=Mock(return_value=True),
            QueryInformationJobObject=Mock(side_effect=query),
            CloseHandle=Mock(return_value=True),
            OpenProcess=Mock(return_value=456),
            WaitForSingleObject=Mock(return_value=0),
        )
        worker_group = object.__new__(worker.WorkerGroup)
        worker_group.pid, worker_group.handle, worker_group._kernel = 999, 123, fake_kernel
        worker_group._close_lock = threading.Lock()
        worker_group._process_handles = {}
        return worker_group, fake_kernel, seen_handles

    def test_close_waits_for_the_job_to_be_empty_before_releasing_its_handle(self):
        worker_group, fake_kernel, seen_handles = self.group([2, 1, 0])
        with patch.object(worker.os, 'name', 'nt'):
            worker_group.close()
        self.assertEqual(seen_handles, [2, 1, 0])
        fake_kernel.TerminateJobObject.assert_called_once_with(123, 1)
        fake_kernel.CloseHandle.assert_called_once_with(123)
        self.assertIsNone(worker_group.handle)
        self.assertIsNone(worker_group.pid)

    def test_failed_quiescence_observation_retains_ownership_for_a_retry(self):
        worker_group, fake_kernel, _ = self.group([])
        fake_kernel.QueryInformationJobObject.side_effect = None
        fake_kernel.QueryInformationJobObject.return_value = False
        with patch.object(worker.os, 'name', 'nt'), self.assertRaises(OSError):
            worker_group.close()
        fake_kernel.CloseHandle.assert_not_called()
        self.assertEqual(worker_group.handle, 123)
        self.assertEqual(worker_group.pid, 999)

    def test_failed_termination_does_not_claim_the_job_closed(self):
        worker_group, fake_kernel, _ = self.group([])
        fake_kernel.TerminateJobObject.return_value = False
        with patch.object(worker.os, 'name', 'nt'), self.assertRaises(OSError):
            worker_group.close()
        self.assertEqual(
            [call.args[1] for call in fake_kernel.QueryInformationJobObject.call_args_list], [3]
        )
        fake_kernel.CloseHandle.assert_not_called()
        self.assertEqual(worker_group.handle, 123)

    def test_a_still_active_job_retains_its_handle_after_the_observation_deadline(self):
        worker_group, fake_kernel, seen_handles = self.group([1])
        with (
            patch.object(worker.os, 'name', 'nt'),
            patch.object(worker.time, 'monotonic', side_effect=[0, 6]),
            self.assertRaises(OSError),
        ):
            worker_group.close()
        self.assertEqual(seen_handles, [1])
        fake_kernel.CloseHandle.assert_not_called()
        self.assertEqual(worker_group.handle, 123)

    def test_pid_list_and_accounting_removal_do_not_replace_process_handle_waits(self):
        worker_group, fake_kernel, _ = self.group([])

        class Members(ctypes.Structure):
            _fields_ = [
                ('assigned', ctypes.c_uint32),
                ('count', ctypes.c_uint32),
                ('pids', ctypes.c_size_t * 4096),
            ]

        listed_pids = []

        def query(handle, info_class, buffer, size, returned):
            if info_class == 3:
                member_list = ctypes.cast(buffer, ctypes.POINTER(Members)).contents
                if not listed_pids:
                    member_list.assigned = member_list.count = 1
                    member_list.pids[0] = 987
                listed_pids.append(True)
            # Accounting is already zero after removal, while
            # the captured process object has not yet reached
            # its signaled exit state.
            return True

        fake_kernel.QueryInformationJobObject.side_effect = query
        fake_kernel.WaitForSingleObject.side_effect = [0x102, 0]
        with patch.object(worker.os, 'name', 'nt'):
            worker_group.close()
        fake_kernel.OpenProcess.assert_called_once_with(0x100000, False, 987)
        self.assertGreaterEqual(fake_kernel.WaitForSingleObject.call_count, 2)
        self.assertEqual(
            [entry.args[0] for entry in fake_kernel.CloseHandle.call_args_list], [456, 123]
        )

    def test_a_dropped_birth_notification_cannot_become_a_cleanup_proof(self):
        worker_group, fake_kernel, _ = self.group([])
        worker_group._inventory_port = 999
        worker_group._births, worker_group._inventory_error = 1, False

        def query(handle, info_class, buffer, size, returned):
            if info_class == 1:
                counter_value = ctypes.cast(buffer, ctypes.POINTER(Accounting)).contents
                counter_value.total, counter_value.active = 2, 0
            return True

        fake_kernel.QueryInformationJobObject.side_effect = query
        with (
            patch.object(worker.os, 'name', 'nt'),
            patch.object(worker.time, 'monotonic', side_effect=[0, 6]),
            self.assertRaises(worker.WorkerGroupCleanupError),
        ):
            worker_group.close()
        fake_kernel.CloseHandle.assert_not_called()
        self.assertEqual(worker_group.handle, 123)

    def test_durable_native_fences_block_both_brain_and_attempt_recovery(self):
        from improvement_sandbox import TrialWorkspace, _bytes_hash
        from improvement_native_lifetime import fence_directory

        with tempfile.TemporaryDirectory() as temp_dir:
            trial_space = TrialWorkspace(Path(temp_dir) / 'trials')
            for namespace, key in (('.executions', 'synthetic-brain'), ('.lifetimes', 'trial-a:1')):
                lock = trial_space.root / namespace / (_bytes_hash(key.encode()) + '.lock')
                lock_fence = fence_directory(lock)
                lock_fence.mkdir(parents=True)
                (lock_fence / 'crashed-guardian.fence').write_text('native-cleanup-unproven')
                self.assertIsNone(trial_space._try_lifetime_lock(namespace, key))
                self.assertTrue((lock_fence / 'crashed-guardian.fence').exists())


class TransportQuiescenceTests(unittest.IsolatedAsyncioTestCase):
    async def verify_ownership(self, namespace, *, cancel):
        from improvement_native_transport import execute_worker

        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root_path = Path(temp_dir.name)
        entered_event, release_event = threading.Event(), threading.Event()
        job_identity = {'attempt': 1, 'input_hash': 'd' * 64}
        if namespace == 'trial':
            job_identity['trial_id'] = 'trial-quiescence'
        else:
            job_identity.update(
                operation_id='operation-quiescence', role='improver', purpose='improve_propose'
            )
        packets = [
            {
                'version': 1,
                'sequence': 1,
                'type': 'worker_ready',
                **job_identity,
                'capability_hash': 'c' * 64,
            },
            {'version': 1, 'sequence': 2, 'type': 'engine_start_requested', **job_identity},
            {
                'version': 1,
                'sequence': 3,
                'type': 'worker_complete',
                **job_identity,
                'tool_denials': [],
                **({'fixture_events': []} if namespace == 'trial' else {}),
            },
        ]

        class Process:
            pid, returncode = 987654321, 0

            def __init__(self):
                self.stdin = io.BytesIO()
                self.stdout = io.BytesIO(
                    b''.join(json.dumps(packet).encode() + b'\n' for packet in packets)
                )
                self.stderr = io.BytesIO()

            def poll(self):
                return self.returncode

            def wait(self, **kwargs):
                return self.returncode

        proc = Process()
        attempt_log = []

        class Group:
            def __init__(self, pid, **kwargs):
                if pid != proc.pid:
                    raise AssertionError('Unexpected process ownership')

            def close(self):
                attempt_log.append(time.monotonic())
                entered_event.set()
                if not release_event.is_set():
                    raise worker.WorkerGroupCleanupError('synthetic_job_observation_unavailable')

        def spawn(command, **kwargs):
            if str(command[-1]).endswith(
                ('improvement_worker.py', 'improvement_operation_worker.py')
            ):
                return proc
            return _REAL_POPEN(command, **kwargs)

        async def marker():
            pass

        async def run():
            return [
                event
                async for event in execute_worker(
                    namespace,
                    {'deadline_at': time.time() + 10, 'capability_hash': 'c' * 64},
                    {**job_identity, 'path': str(root_path)},
                    config_pin={},
                    workspace_root=root_path,
                    brain_id='synthetic-brain',
                    before_engine_start=marker,
                )
            ]

        with (
            patch.object(subprocess, 'Popen', side_effect=spawn),
            patch.object(worker, 'WorkerGroup', Group),
        ):
            runner_task = asyncio.create_task(run())
            try:
                self.assertTrue(await asyncio.to_thread(entered_event.wait, 5))
                if cancel:
                    runner_task.cancel()
                    runner_task.cancel()
                await asyncio.sleep(0.02)
                self.assertFalse(
                    runner_task.done(),
                    'Transport detached ownership before native job drain could be proven',
                )
                self.assertFalse(proc.stdin.closed)
                release_event.set()
                if cancel:
                    with self.assertRaises(asyncio.CancelledError):
                        await runner_task
                else:
                    self.assertEqual(len(await runner_task), 3)
                self.assertGreaterEqual(len(attempt_log), 2)
                self.assertTrue(
                    all(stream.closed for stream in (proc.stdin, proc.stdout, proc.stderr))
                )
            finally:
                release_event.set()
                await asyncio.gather(runner_task, return_exceptions=True)

    async def test_trial_and_role_transports_retain_unproven_job_ownership(self):
        for namespace in ('trial', 'operation'):
            with self.subTest(namespace=namespace):
                await self.verify_ownership(namespace, cancel=False)

    async def test_repeated_caller_cancellation_cannot_detach_failed_job_cleanup(self):
        for namespace in ('trial', 'operation'):
            with self.subTest(namespace=namespace):
                await self.verify_ownership(namespace, cancel=True)


if __name__ == '__main__':
    unittest.main()
