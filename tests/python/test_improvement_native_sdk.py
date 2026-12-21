"""The native SDK owner, exercised with a fake capture and fake IO on top of the real local SDK
builder.

Nobody is signed in and no real Claude client is started. Other test files reuse pin(),
Capture and the setup helpers of NativeSDKTests, so those names stay. The reused helpers
call module-level functions only, never other methods of the class.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import copy
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SYSTEM_PROMPT = 'PRIVATE_SYSTEM'
SELECTED_MODEL = 'selected-model'
FIXTURE_TOOL = 'mcp__fixture__fixture_read'
POLICY_HASH = '3' * 64
EMPTY_DIR = r'C:\empty'
WORK_DIR = r'C:\work'
USER_LINE = '{"type":"user"}\n'
CHANNEL_PURPOSES = ('adapter_version', 'auth_status', 'sdk_version', 'query')
# What a real capture passes: CREATE_NO_WINDOW, CREATE_SUSPENDED and DEBUG_ONLY_THIS_PROCESS.
CREATION_FLAGS = 0x08000006
SDK_HARDENING_FLAGS = (
    'no-session-persistence',
    'disable-slash-commands',
    'no-chrome',
    'restricted',
    'safe-mode',
)
RUNTIME_KEYS = {
    'platform',
    'cli_hash',
    'sdk_version',
    'profile_hash',
    'managed_policy',
    'cli_version',
    'auth',
}
ISOLATED_WINDOWS = os.name == 'nt' and sys.flags.isolated
WORKER_PID = 101
WORKER_BIRTH = 102
NATIVE_PID = 201
NATIVE_BIRTH = 202
READ_CHUNK = 65536


def component(test):
    test.assertIsNotNone(
        importlib.util.find_spec('improvement_native_sdk'), 'native SDK owner missing'
    )
    return importlib.import_module('improvement_native_sdk')


def pin():
    """A new engine pin for a selected CLI that is never really started."""
    return {
        'version': 1,
        'provider': 'anthropic-cli',
        'engine_id': 'claude-sdk',
        'model': SELECTED_MODEL,
        'reasoning': 'high',
        'cli_path': r'C:\owned\selected.exe',
        'cli_hash': '1' * 64,
        'cli_version': '2.1.99',
        'sdk_version': '0.2.116',
        'profile_version': 'native-test',
        'profile_hash': '2' * 64,
    }


def user_message_line(content):
    return (
        json.dumps(
            {
                'type': 'user',
                'message': {'role': 'user', 'content': content},
                'parent_tool_use_id': None,
                'session_id': 'default',
            }
        )
        + '\n'
    )


def auth_status_output():
    return json.dumps(
        {
            'loggedIn': True,
            'authMethod': 'claude.ai',
            'apiProvider': 'firstParty',
            'subscriptionType': 'max',
        }
    ).encode()


def purposes_launched():
    return [capture.options['purpose'] for capture in Capture.instances]


def query_launched():
    return 'sdk_query' in purposes_launched()


async def ignore_write(*args, **kwargs):
    return None


def nonce_for(purpose):
    return hashlib.sha256(purpose.encode()).hexdigest()


def sanitized(test, raised):
    """The raised error text must not carry anything marked private."""
    test.assertNotIn('PRIVATE', str(raised.exception))


class FakeImageChannel:
    """Takes the place of ImageMetadataChannel and always replies with the stored decision."""

    def __init__(self, purpose, order):
        self._nonce = nonce_for(purpose)
        self._role = 'worker'
        self._worker_pid = WORKER_PID
        self._worker_birth = WORKER_BIRTH
        self.order = order
        self.closed = False
        self.decision = 'allow'

    async def exchange(self, frame):
        self.order.append(('image', frame['nonce']))
        return {
            'version': 1,
            'type': 'native_image_ack',
            'nonce': self._nonce,
            'worker_birth': WORKER_BIRTH,
            'native_birth': NATIVE_BIRTH,
            'decision': self.decision,
        }

    async def aclose(self):
        self.closed = True


class ScriptedReceiveStream:
    """Hands out queued chunks, then signals end of stream."""

    def __init__(self, values=()):
        self.values = list(values)

    async def receive(self, maximum=READ_CHUNK):
        import anyio

        if not self.values:
            raise anyio.EndOfStream
        return self.values.pop(0)

    async def aclose(self):
        pass


class RecordingSendStream:
    """Keeps everything sent, or raises ``error`` once one is set."""

    def __init__(self):
        self.sent = []
        self.error = None

    async def send(self, data):
        if self.error:
            raise self.error
        self.sent.append(data)

    async def aclose(self):
        pass


class FakeProcess:
    def __init__(self, output=b'2.1.99 (local)\n', code=0):
        self.pid = NATIVE_PID
        self.returncode = code
        self.stdout = ScriptedReceiveStream([output])
        self.stderr = ScriptedReceiveStream()
        self.stdin = RecordingSendStream()
        self.closed = False
        self.closed_signal = asyncio.Event()

    async def wait(self):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    async def aclose(self):
        self.closed = True
        self.closed_signal.set()

    def terminate(self):
        self.returncode = 1

    def kill(self):
        self.returncode = 1


def running_query_process(**streams):
    """A query child that has not exited, with any of its streams swapped out."""
    process = FakeProcess(code=None)
    for name, stream in streams.items():
        setattr(process, name, stream)
    return process


def image_create_frame(nonce):
    """The creation report a genuine capture sends for a native child held suspended."""
    return {
        'version': 1,
        'type': 'native_image_create',
        'nonce': nonce,
        'worker_pid': WORKER_PID,
        'worker_birth': WORKER_BIRTH,
        'creator_thread': 103,
        'native_pid': NATIVE_PID,
        'native_birth': NATIVE_BIRTH,
        'native_tid': 203,
        'native_thread_birth': 204,
        'hfile': 205,
        'hprocess': 206,
        'hthread': 207,
        'bootstrap_count': 1,
        'kill_on_exit': True,
    }


class Capture:
    """Stands in for NativeDebugInvocation. The class keeps a list of every instance."""

    instances = []
    outputs = []
    fail_close = False

    def __init__(self, opener, **kwargs):
        self.options = kwargs
        self.process = None
        self.closed = False
        self.terminal = False
        Capture.instances.append(self)

    async def __aenter__(self):
        return self

    def _next_process(self):
        if Capture.outputs:
            return Capture.outputs.pop(0)
        # The fixed short probes have exited by now; only a query child is still alive.
        is_query = self.options['purpose'] == 'sdk_query'
        return FakeProcess(code=None if is_query else 0)

    async def open_process(self, argv, **kwargs):
        self.argv = copy.deepcopy(argv)
        self.kwargs = copy.deepcopy(kwargs)
        # The positional arguments CreateProcessW would receive for this launch.
        create_call = (
            None,
            subprocess.list2cmdline(argv),
            None,
            None,
            True,
            CREATION_FLAGS,
            kwargs.get('env'),
            kwargs.get('cwd'),
            None,
        )
        if self.options['validate_create'](create_call) is not True:
            raise OSError('capture refused')
        self.process = self._next_process()
        reply = await self.options['image_ack'](image_create_frame(self.options['nonce']))
        if reply['decision'] != 'allow':
            raise OSError('capture denied')
        return self.process

    async def aclose(self):
        if Capture.fail_close:
            raise OSError('PRIVATE_CLOSE')
        if self.process:
            await self.process.aclose()
        self.closed = True
        self.terminal = True

    async def __aexit__(self, *args):
        await self.aclose()


def reset_capture():
    Capture.instances = []
    Capture.outputs = []
    Capture.fail_close = False


def blocking_receive(process, started, tasks):
    """A receive() that notes its task, then waits until ``process`` is closed."""

    async def receive(maximum=READ_CHUNK):
        import anyio

        tasks.append(asyncio.current_task())
        started.set()
        await process.closed_signal.wait()
        raise anyio.EndOfStream

    return receive


@unittest.skipUnless(ISOLATED_WINDOWS, 'owned SDK transport requires isolated Windows driver')
class NativeSDKTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.m = component(self)
        self.enterContext(patch.object(self.m, 'ImageMetadataChannel', FakeImageChannel))
        self.order = []
        self.channels = {name: FakeImageChannel(name, self.order) for name in CHANNEL_PURPOSES}

        async def emit(frame):
            self.order.append(('dispatch', copy.deepcopy(frame)))

        self.emit = emit
        from improvement_native_protocol import _ENV_PATHS, _ENV_FIXED

        self.env = {**dict.fromkeys(_ENV_PATHS, EMPTY_DIR), **_ENV_FIXED}
        self.cwd = WORK_DIR
        self.owner = self.m.NativeInvocationSet(
            pin(),
            image_channels=self.channels,
            emit_dispatch=emit,
            environment=self.env,
            cwd=self.cwd,
            source_policy_hash=POLICY_HASH,
        )
        reset_capture()
        self.enterContext(patch.object(self.m, 'NativeDebugInvocation', Capture))
        self.enterContext(patch.object(self.m, '_hash_cli', return_value=pin()['cli_hash']))

    async def asyncTearDown(self):
        Capture.fail_close = False
        if not self.owner.closed:
            await self.owner.aclose()

    def build_owner(self, engine_pin, **overrides):
        settings = {
            'image_channels': self.channels,
            'emit_dispatch': self.emit,
            'environment': self.env,
            'cwd': self.cwd,
            'source_policy_hash': POLICY_HASH,
            **overrides,
        }
        return self.m.NativeInvocationSet(engine_pin, **settings)

    async def test_dummy_environment_cannot_enter_default_constructor_or_unadopted_factory(self):
        from improvement_qualification_environment import dummy_environment
        from improvement_native_worker import NativeWorkerSessionV2
        from test_improvement_qualification_protocol import startup

        stand_in_env = dummy_environment(self.env, endpoint='http://127.0.0.1:15432')
        with self.assertRaises(ValueError):
            self.build_owner(pin(), environment=stand_in_env)
        session = NativeWorkerSessionV2.from_startup3(startup('preflight'), namespace='preflight')
        try:
            from_worker = self.m.NativeInvocationSet.from_qualification_worker
            with self.assertRaisesRegex(TypeError, 'active_qualification_worker_required'):
                from_worker(session)
            with self.assertRaises(TypeError):
                from_worker(object())
            self.assertEqual(Capture.instances, [])
        finally:
            await session.aclose()

    async def preflight(self):
        Capture.outputs = [FakeProcess(), FakeProcess(auth_status_output())]
        return await self.owner.preflight(managed_policy='absent')

    def options(self):
        from claude_agent_sdk import ClaudeAgentOptions

        return ClaudeAgentOptions(
            cli_path=pin()['cli_path'],
            cwd=self.cwd,
            system_prompt=SYSTEM_PROMPT,
            model=SELECTED_MODEL,
            effort='high',
            tools=[],
            allowed_tools=[FIXTURE_TOOL],
            mcp_servers={'fixture': {'type': 'sdk', 'name': 'fixture', 'instance': object()}},
            strict_mcp_config=True,
            setting_sources=[],
            permission_mode='default',
            settings='{"fastMode":false,"disableAllHooks":true}',
            extra_args=dict.fromkeys(SDK_HARDENING_FLAGS),
            env=dict(self.env),
        )

    def policy(self):
        return {
            'version': 2,
            'cli_path': pin()['cli_path'],
            'model': SELECTED_MODEL,
            'reasoning': 'high',
            'prompt_hash': hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
            'cwd': self.cwd,
            'tools': [FIXTURE_TOOL],
            'tool_policy': 'fixture_only',
        }

    def transport(self, callback=None):
        return self.owner.transport(
            self.options(), query_policy=self.policy(), on_user_write=callback or ignore_write
        )

    async def connect(self, transport):
        with patch.dict(os.environ, self.env, clear=True):
            await transport.connect()

    async def connected(self, callback=None):
        """Run preflight, then open a query transport inside the pinned environment."""
        await self.preflight()
        opened = self.transport(callback)
        await self.connect(opened)
        return opened

    def assert_query_closed(self):
        self.assertTrue(Capture.instances[-1].closed)

    def assert_read_left_running(self, tasks, *message):
        """The original read or send task finished by itself and was not cancelled."""
        original = tasks[0]
        self.assertTrue(original.done())
        self.assertFalse(original.cancelled(), *message)

    async def test_stable_preflight_and_dispatch_before_image(self):
        runtime = await self.preflight()
        self.assertEqual(set(runtime), RUNTIME_KEYS)
        self.assertEqual(runtime['cli_version'], '2.1.99')
        self.assertTrue(runtime['auth']['logged_in'])
        # Each image creation is preceded by its dispatch.
        kinds = [kind for kind, _detail in self.order]
        self.assertEqual(kinds, ['dispatch', 'image', 'dispatch', 'image'])
        for private_field in ('native_pid', 'nonce'):
            self.assertNotIn(private_field, runtime)
        with self.assertRaises(OSError):
            await self.preflight()

    async def test_strict_constructor_rejects_pin_environment_channels_and_callback_types(self):
        bad_overrides = (
            {'environment': {'HOME': 'PRIVATE_ENV'}},
            {'source_policy_hash': True},
            {'image_channels': {'adapter_version': self.channels['adapter_version']}},
            {'emit_dispatch': lambda frame: None},
            {'cwd': 'relative'},
        )
        refusals = (ValueError, TypeError, OSError)
        for override in bad_overrides:
            with self.subTest(fields=list(override)), self.assertRaises(refusals):
                self.build_owner(pin(), **override)
        with self.assertRaises(refusals):
            self.build_owner({**pin(), 'version': True})

    async def test_constructor_snapshots_private_pin_and_environment(self):
        self.env['HOME'] = r'C:\MUTATED'
        await self.preflight()
        self.assertEqual(Capture.instances[0].kwargs['env']['HOME'], EMPTY_DIR)

    async def test_preflight_failure_and_private_callback_errors_are_sanitized(self):
        Capture.outputs = [FakeProcess(b'PRIVATE_BAD_VERSION')]
        with self.assertRaises(OSError) as raised:
            await self.owner.preflight(managed_policy='absent')
        sanitized(self, raised)
        self.assertTrue(Capture.instances[0].closed)

    async def test_actual_sdk_builder_stdio_and_stored_global_opener_unchanged(self):
        await self.preflight()
        from claude_agent_sdk._internal.transport import subprocess_cli as sdk

        caller_options = self.options()
        original_anyio = sdk.anyio
        original_opener = sdk.anyio.open_process
        opened = self.owner.transport(
            caller_options, query_policy=self.policy(), on_user_write=ignore_write
        )
        # Only the transport's own copy of the options switches to stdio.
        self.assertIsNone(caller_options.permission_prompt_tool_name)
        self.assertEqual(opened._options.permission_prompt_tool_name, 'stdio')
        await self.connect(opened)
        self.assertIs(sdk.anyio, original_anyio)
        self.assertIs(sdk.anyio.open_process, original_opener)
        self.assertEqual(
            purposes_launched(),
            ['isolated_preflight', 'isolated_preflight', 'sdk_version', 'sdk_query'],
        )
        query_capture = Capture.instances[-1]
        self.assertIs(opened._process, query_capture.process)
        self.assertFalse(query_capture.closed)
        await opened.close()
        self.assertTrue(query_capture.closed)

    async def test_skip_environment_cannot_bypass_sdk_version(self):
        await self.preflight()
        opened = self.transport()
        with (
            patch.dict(
                os.environ, {**self.env, 'CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK': '1'}, clear=True
            ),
            self.assertRaises(OSError),
        ):
            await opened.connect()
        self.assertFalse(query_launched())

    async def test_query_environment_drift_declined_before_actual_creation(self):
        await self.preflight()
        opened = self.transport()
        with (
            patch.dict(os.environ, {**self.env, 'PRIVATE_AMBIENT': 'SECRET'}, clear=True),
            self.assertRaises(OSError) as raised,
        ):
            await opened.connect()
        self.assertNotIn('SECRET', str(raised.exception))
        self.assertFalse(query_launched())

    async def test_fresh_single_transport_and_query_policy_required(self):
        # Before preflight there is no transport at all.
        self.assertRaises(OSError, self.transport)
        await self.preflight()
        resume_options = self.options()
        resume_options.resume = 'PRIVATE_SESSION'
        with self.assertRaises((OSError, ValueError)):
            self.owner.transport(
                resume_options, query_policy=self.policy(), on_user_write=self.emit
            )
        first = self.transport()
        # While that one is alive, asking for another is refused.
        self.assertRaises(OSError, self.transport)
        await first.close()

    async def test_completed_initial_user_write_callback_identity_and_control_exclusion(self):
        writes = []

        async def note_write(data, **identity):
            writes.append((data, identity))

        opened = await self.connected(note_write)
        child = opened._process
        await opened.write('{"type":"control_request"}\n')
        self.assertEqual(writes, [], 'control frames are not user writes')

        line = user_message_line('PRIVATE_USER')
        await opened.write(line)
        written, identity = writes[0]
        self.assertEqual(written, line)
        self.assertIs(identity['process'], child)
        self.assertIs(identity['stdin'], child.stdin)
        self.assertEqual(identity['creation']['native_pid'], child.pid)
        self.assertEqual(identity['dispatch_nonce'], self.channels['query']._nonce)
        self.assertIn(b'PRIVATE_USER', b''.join(child.stdin.sent))
        # A second user write is not accepted.
        with self.assertRaises(OSError):
            await opened.write(line)

    async def test_failed_and_cancelled_dispatch_never_emits_completed_proof(self):
        writes = []

        async def note_write(*args, **kwargs):
            writes.append(args)

        opened = await self.connected(note_write)
        opened._process.stdin.error = OSError('PRIVATE_SEND')
        with self.assertRaises(OSError) as raised:
            await opened.write(USER_LINE)
        self.assertEqual(writes, [])
        sanitized(self, raised)
        self.assert_query_closed()

    async def test_user_callback_failure_drains_and_refuses_completion(self):
        async def failing_callback(*args, **kwargs):
            raise ValueError('PRIVATE_USER_CALLBACK')

        opened = await self.connected(failing_callback)
        with self.assertRaises(OSError) as raised:
            await opened.write(USER_LINE)
        sanitized(self, raised)
        self.assert_query_closed()

    async def test_user_callback_cancellation_drains_before_caller_returns(self):
        callback_started = asyncio.Event()

        async def never_returns(*args, **kwargs):
            callback_started.set()
            await asyncio.Event().wait()

        opened = await self.connected(never_returns)
        write_task = asyncio.create_task(opened.write(USER_LINE))
        await asyncio.wait_for(callback_started.wait(), 2)
        write_task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await write_task
        self.assert_query_closed()

    async def test_cancelled_initial_dispatch_has_no_callback_and_drains(self):
        writes = []
        send_started = asyncio.Event()

        async def note_write(*args, **kwargs):
            writes.append(args)

        opened = await self.connected(note_write)
        child = opened._process
        send_tasks = []

        async def send_until_closed(data):
            send_tasks.append(asyncio.current_task())
            send_started.set()
            await child.closed_signal.wait()
            raise OSError('inert_closed_pipe')

        opened._process.stdin.send = send_until_closed
        write_task = asyncio.create_task(opened.write(USER_LINE))
        await asyncio.wait_for(send_started.wait(), 2)
        write_task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await write_task
        self.assertEqual(writes, [])
        self.assert_query_closed()
        self.assert_read_left_running(
            send_tasks, 'cancelling the caller must leave the original send I/O running'
        )

    async def test_sdk_read_consumer_abort_does_not_abort_actual_read_before_drain(self):
        opened = await self.connected()
        child = opened._process
        read_started = asyncio.Event()
        read_tasks = []
        child.stdout.receive = blocking_receive(child, read_started, read_tasks)
        consumer = asyncio.create_task(anext(opened.read_messages()))
        await asyncio.wait_for(read_started.wait(), 2)
        consumer.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await consumer
        self.assertTrue(
            Capture.instances[-1].closed, 'a cancelled reader drains the query before returning'
        )
        await opened.close()
        self.assert_read_left_running(
            read_tasks, 'cancelling the SDK consumer must leave the original read I/O running'
        )

    async def test_sdk_stderr_wrapper_abort_preserves_actual_reader_until_close(self):
        await self.preflight()
        child = running_query_process()
        read_started = asyncio.Event()
        read_tasks = []
        child.stderr.receive = blocking_receive(child, read_started, read_tasks)
        Capture.outputs = [FakeProcess(), child]
        stderr_options = self.options()
        stderr_options.stderr = lambda line: None
        opened = self.owner.transport(
            stderr_options, query_policy=self.policy(), on_user_write=self.emit
        )
        await self.connect(opened)
        await asyncio.wait_for(read_started.wait(), 2)
        await opened.close()
        self.assert_read_left_running(read_tasks)

    async def test_consumed_successful_stream_notes_do_not_accumulate_task_outcomes(self):
        await self.preflight()
        message_count = 40
        stdout_lines = [
            json.dumps(
                {'type': 'assistant', 'index': index, 'payload': f'{index}' + 'x' * 32768}
            ).encode()
            + b'\n'
            for index in range(message_count)
        ]
        Capture.outputs = [
            FakeProcess(),
            running_query_process(stdout=ScriptedReceiveStream(stdout_lines)),
        ]
        opened = self.transport()
        await self.connect(opened)

        seen = 0
        async for message in opened.read_messages():
            self.assertEqual(message['index'], seen)
            seen += 1
        self.assertEqual(seen, message_count)

        def keeps_plaintext(task):
            finished_cleanly = task.done() and not task.cancelled() and task.exception() is None
            return finished_cleanly and type(task.result()) is dict

        for tasks in (opened._native_io, self.owner._tasks):
            self.assertEqual(
                [task for task in tasks if keeps_plaintext(task)],
                [],
                'consumed native plaintext must not linger in finished Task results',
            )
        await opened.close()

    async def test_completed_dispatch_mutating_initial_process_stdin_refuses_callback(self):
        writes = []

        async def note_write(*args, **kwargs):
            writes.append(kwargs)

        opened = await self.connected(note_write)
        child = opened._process
        original_stdin = child.stdin

        async def send_and_replace_stdin(data):
            original_stdin.sent.append(data)
            child.stdin = RecordingSendStream()

        original_stdin.send = send_and_replace_stdin
        with self.assertRaises(OSError):
            await opened.write(USER_LINE)
        self.assertEqual(writes, [])
        self.assert_query_closed()

    async def test_prewrite_process_and_wrapper_replacement_refuses_foreign_dispatch(self):
        await self.preflight()
        from anyio.streams.text import TextSendStream

        writes = []

        async def note_write(*args, **kwargs):
            writes.append(kwargs)

        opened = self.transport(note_write)
        await self.connect(opened)
        foreign = running_query_process()
        opened._process = foreign
        opened._stdin_stream = TextSendStream(foreign.stdin)
        with self.assertRaises(OSError):
            await opened.write(USER_LINE)
        self.assertEqual(
            foreign.stdin.sent, [], 'the foreign stream is refused before anything is sent'
        )
        self.assertEqual(writes, [])
        self.assert_query_closed()

    async def test_query_policy_cannot_replace_selected_model(self):
        await self.preflight()
        swapped_options = self.options()
        swapped_policy = self.policy()
        swapped_options.model = 'DIFFERENT_MODEL'
        swapped_policy['model'] = 'DIFFERENT_MODEL'
        with self.assertRaises((OSError, ValueError)):
            self.owner.transport(
                swapped_options, query_policy=swapped_policy, on_user_write=self.emit
            )

    async def test_dispatch_eof_refuses_allow_and_drains(self):
        async def dispatch_channel_gone(body):
            raise EOFError('PRIVATE_DISPATCH')

        self.owner._emit = dispatch_channel_gone
        with self.assertRaises(OSError) as raised:
            await self.preflight()
        sanitized(self, raised)
        self.assertNotIn('image', [kind for kind, _detail in self.order])
        self.assertTrue(Capture.instances[0].closed)

    async def test_failed_capture_close_retains_account_owner_then_retry(self):
        await self.connected()
        Capture.fail_close = True
        with self.assertRaises(self.m.NativeSDKCleanupError) as raised:
            await self.owner.aclose()
        # The owner stays open and still holds the capture that failed to close ...
        self.assertIs(raised.exception.owner, self.owner)
        self.assertFalse(self.owner.closed)
        self.assertIn(Capture.instances[-1], self.owner.captures)
        # ... which lets a later close finish.
        Capture.fail_close = False
        await self.owner.aclose()
        self.assertTrue(self.owner.closed)


def paired_image_channels(channel_type, purposes, birth):
    """Worker and guardian channels for each purpose, joined over real local sockets."""
    worker_side, guardian_side = {}, {}
    for purpose in purposes:
        worker_sock, guardian_sock = socket.socketpair()
        identity = {'nonce': nonce_for(purpose), 'worker_pid': os.getpid(), 'worker_birth': birth}
        worker_side[purpose] = channel_type(worker_sock, role='worker', **identity)
        guardian_side[purpose] = channel_type(guardian_sock, role='guardian', **identity)
    return worker_side, guardian_side


@unittest.skipUnless(ISOLATED_WINDOWS, 'actual Windows capture requires isolated driver')
class NativeSDKInertWindowsTests(unittest.IsolatedAsyncioTestCase):
    async def test_system_python_version_actual_stored_sdk_opener_and_image_pipe_terminal(self):
        sdk_owner = component(self)
        from improvement_image_channel import ImageMetadataChannel
        from improvement_native_capture_win32 import backend
        from improvement_native_protocol import _ENV_PATHS, _ENV_FIXED
        from claude_agent_sdk._internal.transport import subprocess_cli as sdk

        win32 = backend()
        birth = win32.birth(win32.current_process())
        with tempfile.TemporaryDirectory(prefix='native-sdk-inert-') as scratch:
            environment = {
                **dict.fromkeys(_ENV_PATHS, scratch),
                **_ENV_FIXED,
                'SYSTEMROOT': os.environ.get('SYSTEMROOT', r'C:\Windows'),
                'WINDIR': r'C:\Windows',
            }
            # This machine's own Python plays the CLI; it is harmless to start.
            python_exe = str(Path(sys._base_executable).resolve())
            runtime_pin = {
                **pin(),
                'cli_path': python_exe,
                'cli_hash': sdk_owner._hash_cli(python_exe),
                'cli_version': '.'.join(str(part) for part in sys.version_info[:3]),
            }
            worker_side, guardian_side = paired_image_channels(
                ImageMetadataChannel, ('adapter_version', 'auth_status'), birth
            )
            dispatched = []

            async def collect_dispatch(body):
                dispatched.append(body)

            invocations = sdk_owner.NativeInvocationSet(
                runtime_pin,
                image_channels=worker_side,
                emit_dispatch=collect_dispatch,
                environment=environment,
                cwd=scratch,
                source_policy_hash='4' * 64,
            )
            original_anyio = sdk.anyio
            original_opener = sdk.anyio.open_process
            version_guardian = guardian_side['adapter_version']

            async def guardian_approves():
                created = await version_guardian.receive_create()
                announced = dispatched[0]
                self.assertEqual(announced['native_pid'], created['native_pid'])
                self.assertEqual(announced['native_birth'], created['native_birth'])
                await version_guardian.send_ack('allow')

            approval = asyncio.create_task(guardian_approves())
            try:
                version_output = await invocations._fixed('adapter_version')
                self.assertIn(b'Python ', version_output)
                await approval
                capture = invocations.captures[0]
                self.assertEqual(capture.resume_counts, (1, 0, 1))
                self.assertTrue(capture.terminal)
                self.assertEqual(capture.owned_handle_count, 0)
            finally:
                await invocations.aclose()
                for channel in guardian_side.values():
                    await channel.aclose()
                if not approval.done():
                    await asyncio.wait_for(approval, 8)
            self.assertTrue(invocations.closed)
            self.assertIs(sdk.anyio, original_anyio)
            self.assertIs(sdk.anyio.open_process, original_opener)


if __name__ == '__main__':
    unittest.main()
