"""The V2 guardian session on the host side, held to the contract its consumers rely on.

Everything that would be the SDK is an engineering stand-in: no account, model or real
engine is touched here. On Windows the suite starts a genuine base-Python guardian and a
harmless worker stub whose only child is a copy of cmd.exe.

Other test files import fixture_manifest, component, persist and _WORKER_STUB from here,
and borrow methods of HostGuardianFlowTests and HostGuardianWindowsTests. Those borrowed
methods only use instance attributes and the module-level helpers below.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import copy
import hashlib
import importlib
import inspect
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import unittest
import time
import traceback
import threading
import socket
from collections import deque
from types import SimpleNamespace
from unittest.mock import patch

PACKET_FIELDS = {
    'version',
    'sequence',
    'source',
    'source_sequence',
    'launch_nonce',
    'worker_pid',
    'worker_birth',
    'body',
}
WINDOWS_PURPOSES = ('adapter_version', 'auth_status', 'sdk_version', 'query')
WORKER_IDENTITY = {'worker_pid': 300, 'worker_birth': 400}
LAUNCH_NONCE = '1' * 64
QUERY_NONCE = '2' * 64
BAD_INPUTS = (ValueError, TypeError)
FROZEN_FIELD = '0' * 64
APPEND_ALLOW = {'decision': 'allow', 'durable_evidence_hash': 'd' * 64}


def component(test):
    module = importlib.import_module('improvement_native_transport')
    test.assertTrue(hasattr(module, 'GuardianSessionV2'), 'host guardian V2 consumer missing')
    return module


def fixture_manifest(entrypoint):
    """A manifest with the right shape whose files are all made up; none of them exist."""
    runtime_file = {
        'path': r'C:\Python\python.exe',
        'sha256': 'a' * 64,
        'volume_serial_64': 1,
        'file_id_128': 'b' * 32,
    }
    entry_source = (
        'improvement_native_lifetime.py' if entrypoint == 'guardian' else 'improvement_worker.py'
    )
    return {
        'version': 1,
        'entrypoint': entrypoint,
        'runtime': {
            'executable': runtime_file,
            'dll': {**runtime_file, 'path': r'C:\Python\python312.dll'},
        },
        'source': {
            'root': r'C:\source',
            'files': {
                'improvement_native_bootstrap.py': 'c' * 64,
                'improvement_native_image.py': 'd' * 64,
                entry_source: 'e' * 64,
            },
        },
        'imports': {'site_packages': r'C:\packages', 'files': {}},
    }


async def persist(joined):
    return {'decision': 'allow', 'durable_evidence_hash': 'f' * 64}


def arguments():
    return {
        'image_policy': {'version': 1, 'path': r'C:\native\selected.exe', 'sha256': 'a' * 64},
        'fences': [r'C:\scratch\brain.lock', r'C:\scratch\attempt.lock'],
        'launch_nonce': LAUNCH_NONCE,
        'invocations': [{'purpose': 'query', 'nonce': QUERY_NONCE}],
        'timeout': 5,
        'close_timeout': 5,
        'lifetime_timeout': 30,
        'persist_before_allow': persist,
    }


def _fixture_policy():
    return {'version': 1, 'bootstrap': fixture_manifest('trial'), 'scratch': r'C:\scratch'}


def _fixture_session(module, **changes):
    """A GuardianSessionV2 over the fictional manifests, with ``changes`` applied."""
    return module.GuardianSessionV2(
        fixture_manifest('guardian'), _fixture_policy(), **{**arguments(), **changes}
    )


def _canonical(value):
    text = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return text.encode('ascii')


def _usage_event(**fields):
    return {'type': 'engine_event', 'event': {'type': 'usage', **fields}}


def _reset_queues(owner):
    owner._packets = deque()
    owner._pending_publish = {}
    owner._final_drained = None
    owner._available = asyncio.Event()
    owner._space = asyncio.Event()


def _arm_on_running_loop(owner):
    owner._loop = asyncio.get_running_loop()
    owner._deadline = owner._loop.time() + 30
    _reset_queues(owner)


def _recording_guard(closed):
    return SimpleNamespace(close=lambda: closed.append(True))


async def _wait_set(flag):
    """Wait for a threading.Event by polling, so the event loop keeps running."""
    while not flag.is_set():
        await asyncio.sleep(0.001)


def _close_open(endpoints):
    for endpoint in endpoints:
        if endpoint.fileno() >= 0:
            endpoint.close()


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _pin(path):
    """The identity the native image guard reads for a real file on disk."""
    from improvement_native_image import ImageReadGuard
    import msvcrt

    with ImageReadGuard(path, _sha256(path)) as guard, open(path, 'rb') as reader:
        seen = guard.compare_file_handle(msvcrt.get_osfhandle(reader.fileno()))['actual']
    return {
        'sha256': seen['sha256'],
        'volume_serial_64': seen['volume_serial_64'],
        'file_id_128': seen['file_id_128'],
        'path': path,
    }


def _repin(case, target):
    case.guardian['source']['files'][target.name] = _sha256(target)


class HostGuardianContractTests(unittest.TestCase):
    def session(self, **changes):
        return _fixture_session(component(self), **changes)

    def test_constructor_never_acquires_files_sockets_handles_or_processes(self):
        module = component(self)
        session_type = module.GuardianSessionV2

        def forbid(label):
            return AssertionError('constructor ' + label)

        with (
            patch.object(module, '_host_windows', side_effect=forbid('native API')),
            patch.object(module.subprocess, 'Popen', side_effect=forbid('Popen')),
            patch('builtins.open', side_effect=forbid('file')),
            patch('socket.socketpair', side_effect=forbid('socket pair')),
            patch.object(session_type, '_prepare_guards', side_effect=forbid('files')),
            patch.object(session_type, '_pair', side_effect=forbid('sockets')),
        ):
            built = self.session()
        self.assertIsNone(built._api)
        self.assertEqual(built._guards, [])
        self.assertEqual(built._socket_records, [])
        self.assertIsNone(built._loop)
        self.assertIsNone(built._process)

    def test_closed_construction_does_not_launch_or_claim_a_process_incarnation(self):
        module = component(self)
        manifest = fixture_manifest('guardian')
        policy = _fixture_policy()
        settings = arguments()
        built = module.GuardianSessionV2(manifest, policy, **settings)
        # Edits made to the caller's objects after construction never reach the session.
        manifest['source']['files'].clear()
        policy['bootstrap']['entrypoint'] = 'guardian'
        settings['image_policy']['sha256'] = '9' * 64
        settings['invocations'].clear()
        self.assertFalse(built.closed)
        self.assertIsNone(built.worker_identity)
        self.assertIsNone(built.guardian_identity)
        self.assertTrue(inspect.iscoroutinefunction(built.start))
        self.assertTrue(inspect.iscoroutinefunction(built.aclose))

    def test_sync_or_unbounded_authorization_callback_refuses(self):
        def allow_now(value):
            return {'decision': 'allow'}

        refused = (
            [('callback', {'persist_before_allow': hook}) for hook in (None, allow_now)]
            + [('timeout', {'timeout': value}) for value in (True, math.inf, 0, 61)]
            + [
                ('lifetime_timeout', {'lifetime_timeout': value})
                for value in (True, math.inf, 0, 301)
            ]
        )
        for label, change in refused:
            with self.subTest(**{label: next(iter(change.values()))}):
                with self.assertRaises(BAD_INPUTS):
                    self.session(**change)

    def test_ambiguous_purposes_replayed_nonces_and_metadata_extra_fields_refuse(self):
        duplicated_query = [
            {'purpose': 'query', 'nonce': QUERY_NONCE},
            {'purpose': 'query', 'nonce': '3' * 64},
        ]
        for change in (
            {'image_policy': {**arguments()['image_policy'], 'config_pin': {}}},
            {'launch_nonce': QUERY_NONCE},
            {'invocations': [{'purpose': 'ambient', 'nonce': '3' * 64}]},
            {'invocations': duplicated_query},
        ):
            with self.subTest(change=change), self.assertRaises(BAD_INPUTS):
                self.session(**change)

    def test_guardian_manifest_cannot_select_worker_or_cross_runtime(self):
        module = component(self)
        runtime_crossed = fixture_manifest('guardian')
        runtime_crossed['runtime']['dll']['file_id_128'] = '9' * 32
        for manifest in (fixture_manifest('trial'), runtime_crossed):
            with self.subTest(guardian=manifest['entrypoint']), self.assertRaises(BAD_INPUTS):
                module.GuardianSessionV2(manifest, _fixture_policy(), **arguments())

    def test_existing_v1_entrypoint_remains_available(self):
        module = component(self)
        self.assertTrue(inspect.isasyncgenfunction(module.execute_worker))
        self.assertTrue(inspect.isasyncgenfunction(module.execute_worker_v2))

    def test_control_decode_refuses_duplicate_keys_noncanonical_extra_and_foreign_binding(self):
        decode = component(self)._decode_guardian_control2
        sealed = {
            'version': 2,
            'type': 'stdio_sealed',
            'sequence': 2,
            'launch_nonce': LAUNCH_NONCE,
            'all_data_pipes_closed': True,
            **WORKER_IDENTITY,
        }
        binding = {
            'launch_nonce': LAUNCH_NONCE,
            'expected_sequence': 2,
            'invocations': arguments()['invocations'],
            'worker_identity': dict(WORKER_IDENTITY),
        }
        raw = _canonical(sealed)
        first = decode(raw, **binding)
        self.assertEqual(first, sealed)
        # Every decode hands back its own copy.
        first['worker_pid'] = 1
        self.assertEqual(decode(raw, **binding), sealed)
        nested = b'[' * 33 + b'0' + b']' * 33
        rejected = [
            b' ' + raw,
            raw[:-1] + b',"version":2}',
            b'{"x":' + nested + b'}',
        ] + [
            _canonical({**sealed, **change})
            for change in (
                {'sequence': True},
                {'version': 2.0},
                {'worker_birth': 401},
                {'unexpected': 'private'},
                {'all_data_pipes_closed': 1},
            )
        ]
        for packet in rejected:
            with self.subTest(packet=packet[:40]), self.assertRaises((ValueError, OSError)):
                decode(packet, **binding)

    def test_distinct_real_file_owners_all_close_despite_recycled_python_ids(self):
        built = self.session()
        with tempfile.TemporaryFile() as backing:
            # Each dup is a separate native owner. Python may hand a fresh wrapper the id of
            # one already closed, and the session must still close the fresh one.
            for _ in range(128):
                duplicate = os.fdopen(os.dup(backing.fileno()), 'rb')
                built._close_stream(duplicate)
                self.assertTrue(duplicate.closed, 'new native file owner was skipped')
                del duplicate


class HostGuardianFlowTests(unittest.IsolatedAsyncioTestCase):
    def owner(self):
        return _fixture_session(component(self))

    def local_owner(self):
        session = self.owner()
        _arm_on_running_loop(session)
        session._offer = None
        return session

    async def assert_cleanup_refused_twice(self, module, session, closed, task):
        for _ in range(2):
            with self.assertRaises(module.GuardianSessionV2CleanupError):
                await session.aclose()
            self.assertFalse(session.closed)
            self.assertEqual(closed, [])
            self.assertIn(task, session._tasks)

    async def test_cancelled_thread_task_never_releases_guards_or_disappears_on_retry(self):
        module = component(self)
        session = self.local_owner()
        entered, let_go, returned = threading.Event(), threading.Event(), threading.Event()
        closed = []
        session._guards.append(_recording_guard(closed))

        def stuck_in_thread():
            entered.set()
            let_go.wait(8)
            returned.set()

        pending = session._task(asyncio.to_thread(stuck_in_thread))
        try:
            await _wait_set(entered)
            pending.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await pending
            self.assertFalse(returned.is_set())
            # While the thread still runs, every attempt to close is refused.
            await self.assert_cleanup_refused_twice(module, session, closed, pending)
        finally:
            let_go.set()
            await _wait_set(returned)
            module._HOST_V2_RETAINED.discard(session)

    async def test_cancelled_actual_control_receive_is_sticky_unknown(self):
        module = component(self)
        session = self.local_owner()
        control_pair = session._pair('control')
        closed = []
        session._guards.append(_recording_guard(closed))
        reader = session._guardian_task = session._task(session._guardian_loop())
        try:
            await asyncio.sleep(0.01)
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            await self.assert_cleanup_refused_twice(module, session, closed, reader)
        finally:
            _close_open(control_pair)
            module._HOST_V2_RETAINED.discard(session)

    async def test_actual_socket_configuration_failure_keeps_both_endpoint_owners(self):
        session = self.local_owner()
        made = []
        original_socketpair = socket.socketpair

        def socketpair_and_note():
            both = original_socketpair()
            made.extend(both)
            return both

        configure_fails = OSError('engineering_configuration_failure')
        try:
            with (
                patch.object(socket, 'socketpair', side_effect=socketpair_and_note),
                patch.object(socket.socket, 'set_inheritable', side_effect=configure_fails),
                self.assertRaises(OSError),
            ):
                session._pair('control')
            await session.aclose()
            self.assertTrue(session.closed)
            self.assertEqual(len(made), 2)
            self.assertTrue(all(endpoint.fileno() < 0 for endpoint in made))
        finally:
            _close_open(made)

    async def test_slow_consumer_and_close_preserve_bounded_defensive_observations(self):
        session = self.owner()
        _reset_queues(session)
        session._worker_identity = dict(WORKER_IDENTITY)
        for sequence in range(1, 16):
            await session._publish('worker', sequence, _usage_event(index=sequence - 1))
        # With the queue full, one more packet from each side has to wait.
        blocked = [
            asyncio.create_task(session._publish('worker', 16, _usage_event(index=15))),
            asyncio.create_task(session._publish('guardian', 1, {'type': 'image_observed'})),
        ]
        await asyncio.sleep(0)
        for task in blocked:
            self.assertFalse(task.done())
        self.assertEqual(len(session.closing_observations), 17)
        session._stop()
        self.assertEqual(await asyncio.gather(*blocked), [False, False])
        await session._publish('guardian', 2, {'type': 'drained'})
        kept = session.closing_observations
        self.assertEqual(len(kept), 18)
        self.assertEqual([packet['sequence'] for packet in kept], list(range(1, 19)))
        kinds = [packet['body']['type'] for packet in kept]
        self.assertEqual(kinds.count('engine_event'), 16)
        # The session gives out copies, so editing one leaves its record intact.
        kept[0]['body']['event'].clear()
        self.assertEqual(session.closing_observations[0]['body']['event']['type'], 'usage')

    async def test_guardian_terminal_without_worker_completion_refuses_after_queued_usage(self):
        module = component(self)
        session = self.owner()
        _arm_on_running_loop(session)
        session._worker_identity = dict(WORKER_IDENTITY)
        session.native_drained = True
        session._guardian_task = asyncio.create_task(asyncio.sleep(0))
        await session._guardian_task
        await session._publish('worker', 1, _usage_event(tokens=3))
        await session._publish('guardian', 2, {'type': 'drained'})
        self.assertEqual(len(session.closing_observations), 2)
        usage_packet = await session.receive()
        self.assertEqual(usage_packet['body']['event']['tokens'], 3)
        drained_packet = await session.receive()
        self.assertEqual(drained_packet['body']['type'], 'drained')
        with self.assertRaises(module.GuardianSessionV2Error):
            await asyncio.wait_for(session.receive(), 0.05)
        self.assertFalse(session._worker_complete)

    async def test_actual_short_file_writes_complete_public_bootstrap_and_zero_none_refuse(self):
        session = self.owner()
        payload = b'bootstrap-framing\x00' + bytes(range(256)) * 4

        class ShortWriter:
            """Accepts at most 17 bytes per write; the second write may return ``failure``."""

            def __init__(self, file, failure=None):
                self.file = file
                self.failure = failure
                self.attempts = 0

            def write(self, data):
                self.attempts += 1
                if self.failure is not False and self.attempts == 2:
                    return self.failure
                piece = data[:17]
                return self.file.write(piece)

            def flush(self):
                self.file.flush()

        def attach(sink, failure):
            writer = ShortWriter(sink, failure)
            session._process = SimpleNamespace(stdin=writer)
            return writer

        with tempfile.TemporaryFile() as sink:
            writer = attach(sink, False)
            session._write_public(payload)
            sink.seek(0)
            self.assertEqual(sink.read(), payload)
            self.assertGreater(writer.attempts, 1)
        for bad_return in (0, None):
            with self.subTest(failure=bad_return), tempfile.TemporaryFile() as sink:
                attach(sink, bad_return)
                with self.assertRaises(OSError):
                    session._write_public(payload)

    async def test_iterator_cancel_settles_accounting_then_preserves_received_and_queued_packets(
        self,
    ):
        module = component(self)
        accounting_in = asyncio.Event()
        accounting_go = asyncio.Event()
        closing_in = asyncio.Event()
        closing_go = asyncio.Event()
        kept = []

        class StartRequestedSession:
            def __init__(self, *args, **kwargs):
                self.closed = False

            async def start(self, startup):
                pass

            async def receive(self):
                return {'sequence': 1, 'body': {'type': 'engine_start_requested'}}

            async def send_worker(self, body):
                raise AssertionError('cancelled accounting must not ACK')

            async def aclose(self):
                self.closed = True

            @property
            def closing_observations(self):
                return ({'sequence': 2, 'body': _usage_event(tokens=3)},)

        async def accounting_waits():
            accounting_in.set()
            await accounting_go.wait()

        async def closing_waits(observations):
            kept.extend(observations)
            closing_in.set()
            await closing_go.wait()

        async def cancel_and_check_pending(reading):
            reading.cancel()
            await asyncio.sleep(0)
            self.assertFalse(reading.done())

        with patch.object(module, 'GuardianSessionV2', StartRequestedSession):
            packets = module.execute_worker_v2(
                'trial',
                {'deadline_at': time.time() + 30, 'capability_hash': 'c' * 64},
                {'trial_id': 'engineering', 'attempt': 1, 'path': r'C:\scratch'},
                config_pin={},
                workspace_root=r'C:\scratch',
                brain_id='engineering',
                before_engine_start=accounting_waits,
                guardian_manifest={},
                policy={},
                image_policy={},
                launch_nonce=LAUNCH_NONCE,
                invocations=[],
                persist_before_allow=persist,
                on_closing_observations=closing_waits,
                environment={},
            )
            reading = asyncio.create_task(anext(packets))
            await accounting_in.wait()
            # Cancelling during accounting still waits for accounting to settle ...
            await cancel_and_check_pending(reading)
            accounting_go.set()
            # ... and cancelling again still waits until the closing evidence is kept.
            await closing_in.wait()
            await cancel_and_check_pending(reading)
            closing_go.set()
            with self.assertRaises(asyncio.CancelledError):
                await reading
            self.assertEqual([packet['sequence'] for packet in kept], [1, 2])
            self.assertEqual(kept[1]['body']['event']['tokens'], 3)


# The engineering worker the real guardian runs. It takes over the private channel, goes
# through the four declared image invocations against a harmless copy of cmd.exe, asks to
# start the engine, then sends one marker event and completes. Another suite swaps the
# marker dict literal line for its own text, so that line must stay exactly as written,
# and the closing lines must stay equal to _WORKER_CLOSE.
_WORKER_STUB = r"""import asyncio
import base64
import hashlib
import json
import os
import socket
import subprocess
import sys

from improvement_native_protocol import decode_startup2, worker_binding
from improvement_private_channel import PrivateWorkerChannelV2
from improvement_native_capture import NativeDebugInvocation
from improvement_image_channel import ImageMetadataChannel

LIMIT = 8 * 1024 * 1024 + 1
startup = decode_startup2(sys.stdin.buffer.readline(LIMIT))
os.environ.clear()
os.environ.update(startup['environment'])
binding = worker_binding(startup)
identity = binding['identity']
parent_socket = socket.fromshare(base64.b64decode(startup['private_share'], validate=True))
parent_socket.setblocking(False)
private = None
FLAGS = 0x08000006
COMMAND = [SELECTED, '/d', '/c', 'echo INERT_HOST_V2_MARKER']


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sorted_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode(
        'utf-8'
    )


async def tell(body):
    await private.send(body)


class Spawned:
    def __init__(self, popen):
        self.popen = popen
        self.pid = popen.pid

    async def wait(self):
        return await asyncio.to_thread(self.popen.wait)

    async def aclose(self):
        await self.wait()


async def spawn(argv, **kwargs):
    quiet = subprocess.DEVNULL
    return Spawned(
        subprocess.Popen(
            argv,
            stdin=quiet,
            stdout=quiet,
            stderr=quiet,
            creationflags=kwargs['creationflags'],
            env=dict(os.environ),
            cwd=os.getcwd(),
        )
    )


async def image(item):
    seen = {}

    def check_create(args):
        command_line = subprocess.list2cmdline(COMMAND)
        if args[1] != command_line or args[5] != FLAGS:
            return False
        seen['version'] = 1
        seen['basis'] = 'engineering_actual_create_arguments'
        seen['argv_hash'] = sha(sorted_bytes(COMMAND))
        seen['command_hash'] = sha(args[1].encode('utf-8'))
        return True

    channel = ImageMetadataChannel(
        socket.fromshare(base64.b64decode(item['share'], validate=True)),
        role='worker',
        nonce=item['nonce'],
        worker_pid=startup['worker_pid'],
        worker_birth=startup['worker_birth'],
        timeout=8,
        close_timeout=8,
    )

    async def ack(frame):
        observed = {
            'type': 'dispatch_observed',
            'purpose': item['purpose'],
            'nonce': item['nonce'],
            'native_pid': frame['native_pid'],
            'native_birth': frame['native_birth'],
            'dispatch': seen,
            'dispatch_hash': sha(sorted_bytes(seen)),
        }
        await tell(observed)
        return await channel.exchange(frame)

    kind = 'isolated_preflight'
    if item['purpose'] == 'query':
        kind = 'sdk_query'
    try:
        async with NativeDebugInvocation(
            spawn, purpose=kind, nonce=item['nonce'], validate_create=check_create, image_ack=ack
        ) as capture:
            launched = await capture.open_process(COMMAND)
            await launched.wait()
    finally:
        await channel.aclose()


async def main():
    global private
    private = PrivateWorkerChannelV2(
        parent_socket, binding=binding, role='worker', timeout=8, close_timeout=8
    )
    await tell({'type': 'endpoints_adopted'})
    queued = list(startup['images'])
    await image(queued[0])
    await image(queued[1])
    ready = {'type': 'worker_ready', **identity}
    ready['capability_hash'] = startup['request']['capability_hash']
    await tell(ready)
    await image(queued[2])
    await image(queued[3])
    await tell({'type': 'engine_start_requested', **identity})
    reply = (await private.receive())['body']
    if reply != {'type': 'engine_start_ack', **identity}:
        raise ValueError('ACK')
    marker = {'type':'engineering_marker','content':'PRIVATE_ENGINE_MARKER'}
    await tell({'type': 'engine_event', **identity, 'event': marker})
    done = {'type': 'worker_complete', **identity}
    done.update(fixture_events=[], tool_denials=[])
    await tell(done)
    await private.aclose()


asyncio.run(main())
"""

_WORKER_CLOSE = '    await private.aclose()\n\n\nasyncio.run(main())\n'

_COPIED_SOURCES = (
    'improvement_native_bootstrap.py',
    'improvement_native_lifetime.py',
    'improvement_native_image.py',
    'improvement_fixed_worker_launch.py',
    'improvement_native_capture.py',
    'improvement_native_capture_win32.py',
    'improvement_image_channel.py',
    'improvement_blobs.py',
    'improvement_native_protocol.py',
    'improvement_private_channel.py',
)


def _build_scratch_tree(case):
    """Make the folders, the inert selected binary and the copied guarded sources."""
    # Under a short temp root every guarded path stays far below MAX_PATH.
    local = os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))
    case.temp = tempfile.TemporaryDirectory(prefix='jh2-', dir=Path(local) / 'Temp')
    case.root = Path(case.temp.name)
    case.source = case.root / 's'
    case.packages = case.root / 'p'
    case.scratch = case.root / 'scratch'
    case.private_home = case.root / 'PRIVATE_AUTH_HOME'
    for folder in (case.source, case.packages):
        folder.mkdir()
    for folder in ('win32', 'win32/lib', 'pywin32_system32'):
        (case.packages / folder).mkdir(exist_ok=True)
    case.scratch.mkdir()
    case.private_home.mkdir()
    case.selected = case.root / 'inert.exe'
    shutil.copyfile(Path(os.environ['SystemRoot']) / 'System32/cmd.exe', case.selected)
    for name in _COPIED_SOURCES:
        shutil.copyfile(SERVER / name, case.source / name)
    stub = 'SELECTED=' + repr(str(case.selected)) + '\n' + _WORKER_STUB
    (case.source / 'improvement_worker.py').write_text(stub, encoding='utf-8')


def _pin_manifests(case):
    from improvement_native_bootstrap import _runtime_paths

    case.guardian = {
        'version': 1,
        'entrypoint': 'guardian',
        'runtime': {name: _pin(path) for name, path in _runtime_paths().items()},
        'source': {
            'root': str(case.source),
            'files': {path.name: _sha256(path) for path in case.source.iterdir()},
        },
        'imports': {'site_packages': str(case.packages), 'files': {}},
    }
    case.policy = {
        'version': 1,
        'scratch': str(case.scratch),
        'bootstrap': {**case.guardian, 'entrypoint': 'trial'},
    }


def _session_inputs(case):
    from improvement_sandbox import worker_environment

    case.invocations = [
        {'purpose': purpose, 'nonce': str(index) * 64}
        for index, purpose in enumerate(WINDOWS_PURPOSES, 2)
    ]
    case.options = {
        'image_policy': {
            'version': 1,
            'path': str(case.selected),
            'sha256': _sha256(case.selected),
        },
        'fences': [str(case.root / 'brain.lock'), str(case.root / 'attempt.lock')],
        'launch_nonce': LAUNCH_NONCE,
        'invocations': case.invocations,
        'timeout': 12,
        'close_timeout': 8,
        'lifetime_timeout': 30,
        'persist_before_allow': case.persist,
    }
    case.identity = {'trial_id': 'engineering', 'attempt': 1, 'input_hash': 'a' * 64}
    case.startup = {
        'kind': 'trial',
        'request': {
            'version': 1,
            'config_pin': {'engineering': True},
            'workspace_root': str(case.root),
            'receipt': {**case.identity, 'path': str(case.scratch)},
            'capability_hash': 'c' * 64,
        },
        'environment': worker_environment(case.scratch, auth_home=case.private_home),
    }


@unittest.skipUnless(
    os.name == 'nt', 'Actual independent base-Python guardian and engineering worker'
)
class HostGuardianWindowsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mod = component(self)
        _build_scratch_tree(self)
        _pin_manifests(self)
        self.joins = []
        self.packets = []
        self.owners = []
        _session_inputs(self)
        self.addAsyncCleanup(self.cleanup)

    async def persist(self, joined):
        snapshot = copy.deepcopy(joined)
        self.joins.append(snapshot)
        self.assertEqual(snapshot['dispatch']['basis'], 'engineering_actual_create_arguments')
        # Scribble on the argument: the session keeps its own copy, so none of this may leak back.
        joined.update(native_pid=1)
        joined['dispatch'].update(basis='caller_mutation')
        return dict(decision='allow', durable_evidence_hash='d' * 64)

    def owner(self, **changes):
        session = self.mod.GuardianSessionV2(
            self.guardian, self.policy, **{**self.options, **changes}
        )
        self.owners.append(session)
        return session

    def unlisted_owner(self):
        """A session that cleanup() does not close; the test finalizes it itself."""
        return self.mod.GuardianSessionV2(self.guardian, self.policy, **self.options)

    async def cleanup(self):
        for session in self.owners:
            try:
                await session.aclose()
            except BaseException:
                self.cleanup_diagnostic(session)
                raise
        self.temp.cleanup()

    def cleanup_diagnostic(self, owner):
        # Prints names, line numbers and flags only, never the private startup or stderr.
        cleanup_task = owner._cleanup_task
        failure = None
        if cleanup_task and cleanup_task.done():
            failure = cleanup_task.exception()
        where = []
        if failure:
            where = [
                (step.name, step.lineno) for step in traceback.extract_tb(failure.__traceback__)
            ]
        control_task = owner._guardian_task
        print(
            'HOST_V2_CLEANUP',
            type(failure).__name__,
            where,
            'drained',
            owner.native_drained,
            'stopped',
            owner._stopped,
            'control_done',
            control_task.done() if control_task else None,
            'failure_type',
            type(owner._failure).__name__,
        )

    async def finalize_unknown_engineering_resources(self, owner, children):
        # Cleanup for this fixture only, and no evidence that the product cleans up.
        # The children all come from this test's own Popen calls, never a PID lookup.
        for child in children:
            if child.stdin and not child.stdin.closed:
                child.stdin.close()
            await asyncio.to_thread(child.wait, timeout=8)
        unfinished = [task for task in owner._tasks if not task.done()]
        if unfinished:
            _, left = await asyncio.wait(unfinished, timeout=8)
            self.assertFalse(left)
        _close_open([record['socket'] for record in owner._socket_records])
        for child in children:
            for pipe in (child.stdin, child.stdout, child.stderr):
                if pipe and not pipe.closed:
                    pipe.close()
            if not child._handle.closed:
                child._handle.Close()
        for guard in owner._guards[::-1]:
            guard.close()
        self.mod._HOST_V2_RETAINED.discard(owner)

    async def _receive_until(self, session, last_type):
        """Keep packets, ACK the engine start, and return once ``last_type`` has arrived."""
        while True:
            received = await session.receive()
            self.packets.append(received)
            arrived = received['body']['type']
            if arrived == 'engine_start_requested' and arrived != last_type:
                await session.send_worker({'type': 'engine_start_ack', **self.identity})
            if arrived == last_type:
                return

    async def consume(self, owner):
        while True:
            received = await owner.receive()
            self.packets.append(received)
            self.assertEqual(received['sequence'], len(self.packets))
            self.assertEqual(set(received), PACKET_FIELDS)
            arrived = received['body']['type']
            if arrived == 'engine_start_requested':
                await owner.send_worker({'type': 'engine_start_ack', **self.identity})
            if arrived == 'worker_complete':
                break
        try:
            await owner.aclose()
        except BaseException:
            self.cleanup_diagnostic(owner)
            raise

    def _saw_engine_event(self):
        return any(packet['body']['type'] == 'engine_event' for packet in self.packets)

    def held_append(self):
        """A persist callback that blocks until released; returns it with its two events."""
        entered, release = asyncio.Event(), asyncio.Event()

        async def append(joined):
            self.joins.append(joined)
            entered.set()
            await release.wait()
            return dict(APPEND_ALLOW)

        return append, entered, release

    async def test_partial_public_bootstrap_failure_supplies_stdin_eof_but_never_claims_drain(self):
        session = self.unlisted_owner()

        def two_bytes_then_error(raw):
            stdin = session._process.stdin
            stdin.write(raw[:2])
            stdin.flush()
            raise OSError('engineering_partial_bootstrap')

        try:
            with (
                patch.object(session, '_write_public', side_effect=two_bytes_then_error),
                self.assertRaises(self.mod.GuardianSessionV2CleanupError),
            ):
                await session.start(self.startup)
            self.assertTrue(
                session._process.stdin.closed, 'partial framed bootstrap requires owned EOF'
            )
            await asyncio.to_thread(session._process.wait, timeout=8)
            self.assertFalse(session.closed)
            self.assertFalse(session.native_drained)
            self.assertTrue(session._guards)
            with self.assertRaises(self.mod.GuardianSessionV2CleanupError):
                await session.aclose()
        finally:
            leftovers = [session._process] if session._process else []
            await self.finalize_unknown_engineering_resources(session, leftovers)

    async def test_actual_popen_success_then_boundary_exception_retains_acquisition_unknown(self):
        session = self.unlisted_owner()
        genuine_popen = self.mod.subprocess.Popen
        spawned = []

        def popen_then_error(*args, **kwargs):
            spawned.append(genuine_popen(*args, **kwargs))
            raise OSError('engineering_after_actual_popen_success')

        try:
            with (
                patch.object(self.mod.subprocess, 'Popen', side_effect=popen_then_error),
                self.assertRaises(self.mod.GuardianSessionV2CleanupError),
            ):
                await session.start(self.startup)
            self.assertEqual(len(spawned), 1)
            self.assertIsNone(session._process)
            self.assertFalse(session.closed)
            self.assertTrue(session._guards)
            with self.assertRaises(self.mod.GuardianSessionV2CleanupError):
                await session.aclose()
        finally:
            await self.finalize_unknown_engineering_resources(session, spawned)

    async def test_true_three_actor_private_startup_join_and_actual_terminal_drain(self):
        session = self.owner()
        # The session copied its inputs when built, so these edits have no effect.
        self.guardian['source']['files']['improvement_worker.py'] = FROZEN_FIELD
        self.options['image_policy']['sha256'] = FROZEN_FIELD
        host_api = self.mod._host_windows()
        genuine_duplicate = host_api.duplicate
        sources = []

        def duplicate_and_note(*args):
            sources.append(args[0])
            return genuine_duplicate(*args)

        with patch.object(host_api, 'duplicate', side_effect=duplicate_and_note):
            await session.start(self.startup)
        self.assertEqual(len(sources), 4)
        guardian_process = int(session._process._handle)
        self.assertTrue(all(source == guardian_process for source in sources))
        guardian_pid = session.guardian_identity['guardian_pid']
        self.assertNotEqual(guardian_pid, os.getpid())
        self.assertNotEqual(session.worker_identity['worker_pid'], guardian_pid)
        await self.consume(session)
        self.assertEqual(
            [join['purpose'] for join in self.joins],
            [item['purpose'] for item in self.invocations],
        )
        self.assertTrue(session.closed)
        for fence in self.options['fences']:
            leftover = Path(fence + '.native')
            self.assertFalse(leftover.exists() and any(leftover.iterdir()))
        self.assertTrue(self._saw_engine_event())

    async def test_pending_durable_append_cannot_authorize_after_close(self):
        append, entered, unblock = self.held_append()
        session = self.owner(persist_before_allow=append)
        await session.start(self.startup)
        await asyncio.wait_for(entered.wait(), 8)
        closer = asyncio.create_task(session.aclose())
        await asyncio.sleep(0.01)
        unblock.set()
        await closer
        self.assertTrue(session.closed)
        self.assertFalse(self._saw_engine_event())

    async def test_ambiguous_stop_send_needs_actual_drain_and_preserves_real_guardian_exit_code(
        self,
    ):
        append, entered, unblock = self.held_append()
        # This guardian exits with 17, though only once its real native drain is done.
        lifetime = self.source / 'improvement_native_lifetime.py'
        with lifetime.open('a', encoding='utf-8') as script:
            script.write('\nif __name__ == "__main__": raise SystemExit(17)\n')
        _repin(self, lifetime)
        session = self.owner(persist_before_allow=append)
        await session.start(self.startup)
        await asyncio.wait_for(entered.wait(), 8)
        genuine_send = session._send_command

        async def send_then_fail_after_stop(kind, **extra):
            sent = await genuine_send(kind, **extra)
            if kind != 'stop':
                return sent
            unblock.set()
            raise OSError('engineering_post_send_ambiguity')

        try:
            with patch.object(session, '_send_command', side_effect=send_then_fail_after_stop):
                await session.aclose()
        finally:
            unblock.set()
            # The failed send does not stop the guardian reader from seeing the drain.
            await asyncio.wait_for(session._drained_event.wait(), 8)
        self.assertTrue(session.closed)
        self.assertEqual(session._process.returncode, 17)

    async def test_completed_worker_gets_bounded_natural_drain_before_any_stop(self):
        release_file = self.scratch / 'engineering-release'
        worker = self.source / 'improvement_worker.py'
        wait_for_release = (
            f'    while not os.path.exists({str(release_file)!r}):\n'
            '        await asyncio.sleep(.005)\n'
        )
        text = worker.read_text(encoding='utf-8')
        worker.write_text(
            text.replace(_WORKER_CLOSE, wait_for_release + _WORKER_CLOSE), encoding='utf-8'
        )
        _repin(self, worker)
        session = self.owner()
        await session.start(self.startup)
        await self._receive_until(session, 'worker_complete')
        self.assertFalse(session.native_drained)
        self.assertFalse(session._api.terminal(session._slots['process'].value))
        drained_when_stopped = []
        genuine_send = session._send_command

        async def note_stop(kind, **extra):
            if kind == 'stop':
                drained_when_stopped.append(session.native_drained)
            return await genuine_send(kind, **extra)

        with patch.object(session, '_send_command', side_effect=note_stop):
            closing = asyncio.create_task(session.aclose())
            try:
                await asyncio.sleep(0.025)
                self.assertEqual(
                    drained_when_stopped,
                    [],
                    'completed live worker was stopped before bounded natural drain',
                )
            finally:
                release_file.write_bytes(b'engineering-only')
                await closing
        self.assertTrue(session.native_drained)
        self.assertTrue(session.closed)
        self.assertEqual(drained_when_stopped, [])

    async def test_before_engine_accounting_ack_remains_separate_from_image_authorization(self):
        session = self.owner()
        await session.start(self.startup)
        await self._receive_until(session, 'engine_start_requested')
        self.assertEqual([join['purpose'] for join in self.joins], list(WINDOWS_PURPOSES))
        await session.aclose()
        self.assertFalse(self._saw_engine_event())


if __name__ == '__main__':
    unittest.main()
