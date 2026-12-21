"""Trial worker isolation: the start handshake and the cleanup of the worker's process tree.

Nothing here reaches a provider or a model; every engine and adapter is a local fake. The
runtime qualification test builds its input with `WorkerProcessTests().payload()`, on an
instance whose setUp never ran, so `payload` must not depend on setUp.

Started with `--crash-parent`, this file turns into a throwaway parent process: it launches a
sleeping child, prints that child's pid and exits immediately, orphaning the child.
"""

from _paths import SERVER  # noqa: F401

import asyncio
import hashlib
import importlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

# The worker and its dependencies read these at import time, so they are set first.
SCRATCH_ROOT = Path(tempfile.mkdtemp(prefix='improvement-worker-'))
for variable, folder in (
    ('NAOTA_STATE_DIR', 'state'),
    ('BRAINS_DIR', 'brains'),
    ('OBSIDIAN_VAULT_PATH', 'vault'),
    ('BRAIN_PATH', 'brain'),
    ('SOURCES_PATH', 'sources'),
):
    os.environ[variable] = str(SCRATCH_ROOT / folder)

HAS_WORKER = importlib.util.find_spec('improvement_worker') is not None
IW = importlib.import_module('improvement_worker') if HAS_WORKER else None

EXACT_RESULT = 'Exact result\r\n'
ACCURACY_RULE = 'Accuracy must be verified against the authorized fixture.'
GOOD_CAPABILITY_HASH = 'c' * 64
VERIFIED_CAPABILITY = {'supported': True, 'capability_hash': GOOD_CAPABILITY_HASH}
SYNCHRONIZE = 0x100000
WORKER_SCRIPT = 'improvement_worker.py'
NO_EXECUTOR = 'Parent trial executor is missing'
NO_PROTOCOL = 'Worker execution protocol is missing'


def claude_module():
    return importlib.import_module('improvement_claude')


def sandbox_module():
    return importlib.import_module('improvement_sandbox')


def store_hash(value):
    return importlib.import_module('improvement_store')._hash(value)


def sha256_of(text):
    return hashlib.sha256(text.encode()).hexdigest()


def is_worker_command(command):
    return str(command[-1]).endswith(WORKER_SCRIPT)


def output_contract():
    """Public contract: one file-exists gate plus one independently checked business rule."""
    file_gate = {
        'id': 'shape',
        'category': 'mandatory',
        'critical': True,
        'description': 'Return the final artifact.',
        'kind': 'file_exists',
        'config': {'path': 'result.txt'},
    }
    accuracy_gate = {
        'id': 'accuracy',
        'category': 'business',
        'critical': True,
        'description': ACCURACY_RULE,
        'kind': 'independent_check',
    }
    return {
        'version': 1,
        'objective': 'Report input accurately.',
        'output': {'kind': 'text', 'path': 'result.txt', 'media_type': 'text/plain'},
        'criteria': [file_gate, accuracy_gate],
    }


def host_ack(payload, trial_id='trial-a'):
    receipt = payload['receipt']
    return {
        'type': 'engine_start_ack',
        'trial_id': trial_id,
        'attempt': 1,
        'input_hash': receipt['input_hash'],
    }


def execute_request(pin, deadline_at):
    return {
        'version': 1,
        'trial_id': 'trial-a',
        'attempt': 1,
        'deadline_at': deadline_at,
        'engine_config_hash': store_hash(pin),
        'capability_hash': GOOD_CAPABILITY_HASH,
    }


class CapabilityAdapter:
    """Fake adapter whose verification always reports `capability_hash`."""

    capability_hash = GOOD_CAPABILITY_HASH

    def __init__(self, pin):
        self.pin = pin

    def verify(self):
        return {'supported': True, 'capability_hash': self.capability_hash}


class DriftedCapabilityAdapter(CapabilityAdapter):
    capability_hash = 'd' * 64


class ScriptedWorkerProcess:
    """Popen look-alike whose stdout replays prepared worker packets and that exits cleanly."""

    pid = 987654321

    def __init__(self, stdout_bytes):
        self.returncode = None
        self.stdin, self.stdout, self.stderr = io.BytesIO(), io.BytesIO(stdout_bytes), io.BytesIO()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return self.returncode


def pipes_of(child):
    return (child.stdin, child.stdout, child.stderr)


def reap(process):
    """Kill `process` if it is still running and collect its exit status."""
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def posix_process_ended(pid, seconds=5):
    """Poll /proc until `pid` is gone or a zombie (an adopted zombie counts as dead)."""
    stop_at = time.monotonic() + seconds
    status_path = Path(f'/proc/{pid}/stat')
    while time.monotonic() < stop_at:
        if not status_path.exists() or status_path.read_text().split()[2] == 'Z':
            return True
        time.sleep(0.02)
    return False


def windows_wait_for_exit(pid, close_group, case):
    """Open `pid` with SYNCHRONIZE, run `close_group`, then require the process to end in 5s."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    raw_handle = kernel.OpenProcess(SYNCHRONIZE, False, pid)
    case.assertTrue(raw_handle)
    try:
        close_group()
        case.assertEqual(kernel.WaitForSingleObject(wintypes.HANDLE(raw_handle), 5000), 0)
    finally:
        kernel.CloseHandle(wintypes.HANDLE(raw_handle))


class WorkerProcessTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(IW, 'Fresh trial worker and process ownership are missing')

    def payload(self):
        """Prepare a trial workspace and return its receipt with the engine pin to verify."""
        root = Path(tempfile.mkdtemp(prefix='inputs-', dir=SCRATCH_ROOT))
        pin = {
            'version': 1,
            'provider': 'anthropic-cli',
            'engine_id': 'claude-sdk',
            'model': 'claude-opus-5-5',
            'reasoning': 'medium',
            'cli_path': str(root / 'unused-native'),
            'cli_hash': 'a' * 64,
            'cli_version': '2.1.304',
            'sdk_version': '0.2.116',
            'profile_version': claude_module().PROFILE_VERSION,
            'profile_hash': 'b' * 64,
        }
        contract = output_contract()
        owner_rules = 'Full owner rules'
        manifest = {
            'version': 1,
            'brain_id': 'brain-a',
            'bundle_hash': sha256_of('bundle'),
            'engine_config_hash': store_hash(pin),
            'contract_hash': sha256_of('contract'),
            'grant_hash': sha256_of('grant'),
            'baseline_context': {
                'content': owner_rules,
                'hash': sha256_of(owner_rules),
                'coverage': 'complete',
            },
            'public_contract': {'content': contract, 'hash': store_hash(contract)},
            'assets': [
                {
                    'id': 'revision-a',
                    'path': 'skills/report/SKILL.md',
                    'hash': sha256_of('Full skill'),
                    'content': 'Full skill',
                }
            ],
            'case': {'id': 'case-a', 'task': 'Return final text', 'fixtures': []},
            'learning_origin': 'trial',
        }
        return {
            'version': 1,
            'config_pin': pin,
            'workspace_root': str(root),
            'receipt': sandbox_module().TrialWorkspace(root).prepare('trial-a', 1, manifest),
            'capability_hash': GOOD_CAPABILITY_HASH,
        }

    def run_worker(self, payload, acknowledge, emit, adapter, engine):
        return asyncio.run(
            IW.run_request(
                payload, acknowledge, emit, adapter_factory=adapter, engine_factory=engine
            )
        )

    def require_executor(self):
        trial_adapter = claude_module().ClaudeTrialAdapter
        self.assertTrue(hasattr(trial_adapter, 'execute'), NO_EXECUTOR)

    def test_orphaned_grandchild_dies_when_the_worker_group_closes(self):
        parent = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), '--crash-parent'],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=os.name != 'nt',
            creationflags=IW.process_flags(),
        )
        worker_group = IW.WorkerGroup(parent.pid)
        try:
            out_text, err_text = parent.communicate('spawn\n', timeout=10)
            self.assertEqual(parent.returncode, 0, err_text)
            grandchild = int(out_text.strip())
            if os.name == 'nt':
                windows_wait_for_exit(grandchild, worker_group.close, self)
            else:
                worker_group.close()
                if not posix_process_ended(grandchild):
                    self.fail('Trial descendant survived group cleanup')
        finally:
            worker_group.close()
            reap(parent)

    def test_engine_query_waits_for_the_matching_host_acknowledgement(self):
        self.assertTrue(hasattr(IW, 'run_request'), NO_PROTOCOL)
        payload = self.payload()
        sent_events = []
        timeline = []
        case = self

        class PromptCheckingEngine:
            def __init__(self, **kwargs):
                system_prompt = kwargs['system_prompt']
                for expected in ('Full owner rules', 'Full skill', ACCURACY_RULE):
                    case.assertIn(expected, system_prompt)
                case.assertIn('"path":"result.txt"', system_prompt)
                timeline.append('engine_created')

            async def query(self, prompt):
                await self.trial_profile.before_query()
                timeline.append('model_query')
                yield {'type': 'artifact', 'content': EXACT_RESULT}

        async def record_event(event):
            sent_events.append(event)

        async def ack_this_trial():
            timeline.append('host_ack')
            return host_ack(payload)

        async def ack_other_trial():
            return host_ack(payload, trial_id='another-trial')

        def attempt(acknowledge):
            return self.run_worker(
                payload, acknowledge, record_event, CapabilityAdapter, PromptCheckingEngine
            )

        attempt(ack_this_trial)
        self.assertEqual(timeline, ['engine_created', 'host_ack', 'model_query'])
        self.assertEqual(
            [event['type'] for event in sent_events],
            ['worker_ready', 'engine_start_requested', 'engine_event', 'worker_complete'],
        )
        self.assertEqual(sent_events[2]['event']['content'], EXACT_RESULT)

        timeline.clear()
        with self.assertRaisesRegex(ValueError, 'trial_engine_start_not_acknowledged'):
            attempt(ack_other_trial)
        self.assertEqual(timeline, ['engine_created'])

    def test_bad_capability_or_tampered_input_stops_before_any_engine(self):
        self.assertTrue(hasattr(IW, 'run_request'), NO_PROTOCOL)
        payload = self.payload()

        def forbidden_engine(**_engine_kwargs):
            self.fail('Engine constructed with unverified input')

        async def swallow(*args):
            return None

        def attempt():
            return self.run_worker(
                payload, swallow, swallow, DriftedCapabilityAdapter, forbidden_engine
            )

        with self.assertRaisesRegex(ValueError, 'trial_capability_drift'):
            attempt()
        tampered = Path(payload['receipt']['input_path'])
        tampered.chmod(0o600)
        tampered.write_text('{}')
        self.assertRaises(ValueError, attempt)

    def test_parent_saves_the_start_before_acking_and_launches_a_clean_child(self):
        IC = claude_module()
        self.require_executor()
        payload = self.payload()
        receipt = payload['receipt']
        identity = {field: receipt[field] for field in ('trial_id', 'attempt', 'input_hash')}
        packets = [
            {'type': 'worker_ready', **identity, 'capability_hash': GOOD_CAPABILITY_HASH},
            {'type': 'engine_start_requested', **identity},
            {
                'type': 'engine_event',
                **identity,
                'event': {'type': 'artifact', 'content': EXACT_RESULT},
            },
            {'type': 'worker_complete', **identity, 'fixture_events': [], 'tool_denials': []},
        ]
        stream = b''.join(
            json.dumps({'version': 1, 'sequence': index, **packet}).encode() + b'\n'
            for index, packet in enumerate(packets, 1)
        )
        fake_worker = ScriptedWorkerProcess(stream)
        persisted = []
        seen_env = {}
        original_popen = IC.subprocess.Popen

        def launch(*args, **kwargs):
            command = args[0]
            if not is_worker_command(command):
                return original_popen(*args, **kwargs)
            self.assertIn(
                '-I', command, 'Worker must ignore ambient Python paths and user startup modules'
            )
            seen_env.update(kwargs['env'])
            return fake_worker

        async def record_start():
            self.assertNotIn(b'engine_start_ack', fake_worker.stdin.getvalue())
            persisted.append('persisted')

        async def run_execute():
            adapter = IC.ClaudeTrialAdapter(
                payload['config_pin'],
                workspace_root=Path(payload['workspace_root']),
                before_engine_start=record_start,
            )
            trial = execute_request(payload['config_pin'], time.time() + 20)
            with (
                patch.object(adapter, 'verify', return_value=VERIFIED_CAPABILITY),
                patch.object(IC.subprocess, 'Popen', side_effect=launch),
                patch.object(IW, 'WorkerGroup') as fake_group,
            ):
                collected = [event async for event in adapter.execute(trial, receipt)]
                fake_group.return_value.close.assert_called_once()
            return collected

        leaked_on_purpose = {
            'ANTHROPIC_API_KEY': 'do-not-pass-host-secret',
            'X_NAOTA_TURN': 'owner-turn',
        }
        with patch.dict(os.environ, leaked_on_purpose):
            events = asyncio.run(run_execute())
        self.assertEqual(persisted, ['persisted'])
        for secret_name in leaked_on_purpose:
            self.assertNotIn(secret_name, seen_env)
        first_engine_event = next(event for event in events if event['type'] == 'engine_event')
        self.assertEqual(first_engine_event['event']['content'], EXACT_RESULT)

    def test_adapter_without_a_start_hook_refuses_to_launch(self):
        IC = claude_module()
        self.require_executor()
        payload = self.payload()

        async def run_execute():
            unbound = IC.ClaudeTrialAdapter(payload['config_pin'])
            refuse_launch = AssertionError('Unbound worker launch')
            with patch.object(IC.subprocess, 'Popen', side_effect=refuse_launch):
                return [event async for event in unbound.execute({}, payload['receipt'])]

        with self.assertRaisesRegex(ValueError, 'trial_start_boundary_unbound'):
            asyncio.run(run_execute())

    def test_worker_entrypoint_does_not_load_python_files_from_the_workspace(self):
        root = Path(tempfile.mkdtemp(prefix='python-isolation-', dir=SCRATCH_ROOT))
        (root / 'tmp').mkdir()
        marker = root / 'ambient-startup-ran'
        planted = {
            'sitecustomize.py': 'from pathlib import Path\nPath('
            + repr(str(marker))
            + ").write_text('ambient')\n",
            'winproc.py': "raise RuntimeError('Loaded a workspace module instead of the host module')\n",
        }
        for name, source in planted.items():
            (root / name).write_text(source)
        env = sandbox_module().worker_environment(root, auth_home=root / 'empty-auth')
        # Deliberately aim PYTHONPATH at the workspace so a lapse in env filtering would show.
        env['PYTHONPATH'] = str(root)
        result = subprocess.run(
            [sys.executable, '-I', '-X', 'utf8', str(SERVER / WORKER_SCRIPT)],
            input=b'{"version":1}\n',
            cwd=root,
            env=env,
            capture_output=True,
            timeout=15,
            creationflags=IW.process_flags(),
        )
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout, result.stderr.decode(errors='replace'))
        self.assertEqual(json.loads(result.stdout)['type'], 'worker_error')
        self.assertFalse(marker.exists())


class WorkerSpawnOwnershipTests(unittest.IsolatedAsyncioTestCase):
    async def cancel_twice(self, task):
        for _round in range(2):
            task.cancel()
            await asyncio.sleep(0.05)

    async def interrupt_spawn(self, *, timeout, interrupt_cleanup=False):
        """Interrupt a trial while its worker is being spawned; the child must still be reaped.

        With `timeout` the deadline runs out instead of a cancel. With `interrupt_cleanup` the
        task is cancelled once more while the worker group is shutting down.
        """
        IC = claude_module()
        payload = WorkerProcessTests().payload()
        in_spawn = threading.Event()
        spawn_gate = threading.Event()
        in_close = threading.Event()
        close_gate = threading.Event()
        launched = []
        original_popen = subprocess.Popen
        real_group_class = IW.WorkerGroup

        class GatedGroup:
            def __init__(self, pid, **kwargs):
                self.wrapped = real_group_class(pid, **kwargs)

            def close(self):
                in_close.set()
                if interrupt_cleanup and not close_gate.wait(10):
                    raise RuntimeError('test_close_barrier_expired')
                self.wrapped.close()

        def launch_and_hold(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            if is_worker_command(args[0]):
                launched.append(process)
                in_spawn.set()
                if not spawn_gate.wait(10):
                    raise RuntimeError('test_spawn_barrier_expired')
            return process

        async def no_start_allowed():
            self.fail('An interrupted spawn must not release a query')

        adapter = IC.ClaudeTrialAdapter(
            payload['config_pin'],
            workspace_root=payload['workspace_root'],
            before_engine_start=no_start_allowed,
        )
        budget = 0.6 if timeout else 20
        trial = execute_request(payload['config_pin'], time.time() + budget)

        async def gather_events():
            return [event async for event in adapter.execute(trial, payload['receipt'])]

        running = None
        try:
            with (
                patch.object(adapter, 'verify', return_value=VERIFIED_CAPABILITY),
                patch.object(subprocess, 'Popen', side_effect=launch_and_hold),
                patch.object(IW, 'WorkerGroup', side_effect=GatedGroup) as group_spy,
            ):
                running = asyncio.create_task(gather_events())
                self.assertTrue(await asyncio.to_thread(in_spawn.wait, 5))
                if timeout:
                    await asyncio.sleep(max(0, trial['deadline_at'] - time.time()) + 0.1)
                else:
                    await self.cancel_twice(running)
                self.assertFalse(
                    running.done(), 'Cancellation returned before the spawned child was owned'
                )
                spawn_gate.set()
                if interrupt_cleanup:
                    self.assertTrue(await asyncio.to_thread(in_close.wait, 5))
                    await self.cancel_twice(running)
                    self.assertFalse(
                        running.done(), 'Repeated cancellation interrupted owned worker cleanup'
                    )
                    close_gate.set()
                with self.assertRaises(TimeoutError if timeout else asyncio.CancelledError):
                    await asyncio.wait_for(running, 5)
                child = launched[0]
                group_spy.assert_called_once()
                call = group_spy.call_args
                self.assertEqual(call.args, (child.pid,))
                self.assertEqual(len(call.kwargs['recovery_fences']), 2)
                self.assertEqual(call.kwargs['suspended'], sys.platform == 'win32')
                self.assertIsNotNone(child.poll(), 'Interrupted worker survived cleanup')
                self.assertTrue(all(pipe.closed for pipe in pipes_of(child)))
        finally:
            spawn_gate.set()
            close_gate.set()
            if running is not None:
                await asyncio.gather(running, return_exceptions=True)
            for process in launched:
                reap(process)
                for pipe in pipes_of(process):
                    pipe.close()

    async def test_double_cancel_keeps_the_spawn_until_the_child_is_owned_and_closed(self):
        await self.interrupt_spawn(timeout=False)

    async def test_deadline_keeps_the_spawn_until_the_child_is_owned_and_closed(self):
        await self.interrupt_spawn(timeout=True)

    async def test_double_cancel_during_cleanup_still_lets_cleanup_finish(self):
        await self.interrupt_spawn(timeout=False, interrupt_cleanup=True)


def crash_parent_mode():
    """Throwaway parent: on 'spawn', start a long sleep, report its pid and exit abruptly."""
    if sys.stdin.readline().strip() != 'spawn':
        return
    orphan = subprocess.Popen(
        [sys.executable, '-c', 'import time; time.sleep(120)'],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    print(orphan.pid, flush=True)
    os._exit(0)


if __name__ == '__main__':
    if sys.argv[1:] == ['--crash-parent']:
        crash_parent_mode()
    else:
        unittest.main()
