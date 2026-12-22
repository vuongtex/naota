"""SDK 0.2.116 calls made by one isolated worker: the fixed preflight and at most one transport.

Two authorizations live elsewhere. The guardian approves the native image and the host holds the
durable approval. The private callback that fires once the user frame is written proves only that
the bytes went out: not that the input was accepted, that the provider took it, which page was
loaded, or that anything was understood.
"""

import asyncio
import dataclasses
import hashlib
import inspect
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from improvement_image_channel import ImageMetadataChannel
from improvement_native_capture import NativeDebugInvocation
from improvement_native_protocol import (
    _ENV_FIXED,
    _ENV_OPTIONAL,
    _ENV_PATHS,
    _digest,
    _fields,
    _text,
    _tree,
)
from improvement_query_dispatch import validate_query_dispatch

# A worker hands its image channels over in this order; a preflight worker holds only the first two.
_CHANNEL_ORDER = ('adapter_version', 'auth_status', 'sdk_version', 'query')
_PREFLIGHT_CHANNELS = _CHANNEL_ORDER[:2]
# The SDK spawn has to ask for CREATE_NO_WINDOW, CREATE_NEW_PROCESS_GROUP and CREATE_SUSPENDED.
_CREATION_FLAGS = 0x08000006
_OUTPUT_CAP = 64 * 1024
_IMAGE_CAP = 512 * 1024 * 1024
_FRAME_CAP = 8 * 1024 * 1024
_SEMVER = r'[0-9]+\.[0-9]+\.[0-9]+'
_REASONING_LEVELS = ('low', 'medium', 'high', 'xhigh', 'max')
_PIN_KEYS = frozenset(
    {
        'version',
        'provider',
        'engine_id',
        'model',
        'reasoning',
        'cli_path',
        'cli_hash',
        'cli_version',
        'sdk_version',
        'profile_version',
        'profile_hash',
    }
)
# What follows the pinned binary on the command line of each fixed technical call.
_FIXED_ARGS = dict(
    adapter_version=('--version',),
    auth_status=('auth', 'status', '--json'),
    sdk_version=('-v',),
)
# The purpose a NativeDebugInvocation is given per channel; anything else is a preflight.
_CAPTURE_PURPOSE = dict(query='sdk_query', sdk_version='sdk_version')
# Any of these set on the options would continue an older conversation instead of a fresh one.
_SESSION_REUSE = (
    'resume',
    'continue_conversation',
    'fork_session',
    'session_id',
    'session_store',
    'user',
)
_SPAWN_KWARGS = frozenset({'stdin', 'stdout', 'stderr', 'cwd', 'env', 'user'})
_ADOPTION_INVALID = 'qualification_worker_adoption_invalid'
_CHANNELS_INVALID = 'native_sdk_channels_invalid'
_FRAME_INVALID = 'native_sdk_frame_invalid'

# Owners whose cleanup was never proven stay referenced here, so the garbage collector cannot
# finalize processes or pipes that might still be running.
_UNPROVEN_CLEANUPS = set()
# Whichever owner currently has its proxy installed as the SDK module's `anyio`.
_ANYIO_HOLDER = None


class NativeSDKError(OSError):
    """Every failure leaves this module as this type; the text never repeats SDK or input errors."""


class NativeSDKCleanupError(NativeSDKError):
    def __init__(self, owner):
        NativeSDKError.__init__(self, 'native_sdk_cleanup_unproven')
        self.owner = owner


def _demand(condition, code, error=NativeSDKError):
    if not condition:
        raise error(code)


def _canonical(document):
    _tree(document)
    dumped = json.dumps(
        document, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')
    )
    return dumped.encode()


def _hash(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _copy(value):
    return json.loads(_canonical(value))


def _sha256_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _stat_identity(stat):
    return stat.st_size, stat.st_mtime_ns, stat.st_ino


def _hash_cli(cli_path):
    """Digest of the binary as it sits on disk now; matching it to an image is the guardian's job."""
    with Path(cli_path).open('rb') as image:
        before = os.fstat(image.fileno())
        _demand(0 < before.st_size <= _IMAGE_CAP, 'native_sdk_image_size_invalid')
        hexdigest = hashlib.file_digest(image, 'sha256').hexdigest()
        unchanged = _stat_identity(os.fstat(image.fileno())) == _stat_identity(before)
    _demand(unchanged, 'native_sdk_image_drift')
    return hexdigest


def _environment(mapping):
    _tree(mapping)
    needed = _ENV_PATHS | _ENV_FIXED.keys()
    _demand(
        type(mapping) is dict and needed <= mapping.keys() <= needed | _ENV_OPTIONAL,
        'native_sdk_environment_invalid',
        ValueError,
    )
    for name, text in mapping.items():
        _text(text)
        _demand(
            name not in _ENV_FIXED or text == _ENV_FIXED[name],
            'native_sdk_environment_invalid',
            ValueError,
        )
    return dict(mapping)


def _pin(candidate):
    _tree(candidate)
    _fields(candidate, set(_PIN_KEYS))
    _demand(
        type(candidate['version']) is int
        and candidate['version'] == 1
        and candidate['provider'] == 'anthropic-cli'
        and candidate['engine_id'] == 'claude-sdk'
        and candidate['sdk_version'] == '0.2.116'
        and candidate['reasoning'] in _REASONING_LEVELS,
        'native_sdk_pin_invalid',
        ValueError,
    )
    for name in candidate:
        if name == 'version':
            continue
        _text(candidate[name])
    for digest_field in ('cli_hash', 'profile_hash'):
        _digest(candidate[digest_field])
    from improvement_native_bootstrap import _absolute

    _absolute(candidate['cli_path'])
    _demand(re.fullmatch(_SEMVER, candidate['cli_version']), 'native_sdk_pin_invalid', ValueError)
    return dict(candidate)


class _OpenProcessOverride:
    """Takes the place of the SDK module's `anyio` with only `open_process` swapped out."""

    def __init__(self, wrapped, opener):
        self._inner = wrapped
        self.open_process = opener

    def __getattr__(self, attribute):
        return getattr(self._inner, attribute)


def _adoptable_worker(owner, worker_class):
    """Whether `owner` is a live qualification worker running its adoption task on this loop."""
    if type(owner) is not worker_class:
        return False
    must_be_set = ('_qualification', '_started')
    must_be_clear = ('_closing', '_closed', '_failed', '_adopted', '_runtime_owns_images')
    return (
        owner._namespace in ('preflight', 'trial')
        and all(getattr(owner, flag) for flag in must_be_set)
        and not any(getattr(owner, flag) for flag in must_be_clear)
        and owner._runtime is None
        and owner._adopt_task is asyncio.current_task()
        and owner._loop is asyncio.get_running_loop()
        and bool(owner._environment_installed)
    )


def _record_holds(record, name, channel):
    return (
        record['name'] == name
        and record['state'] == 'channel_owned'
        and not (
            record['acquisition_unknown']
            or record['close_succeeded']
            or record['close_authority_lost']
        )
        and record['channel'] is channel
        and record['socket'] is channel._socket
        and record['socket'].fileno() >= 0
    )


def _check_worker_resources(owner, packet, environment, purposes, private_class, binding_of):
    """Refuse unless the worker's channels, sockets and image nonces agree with its packet."""
    private_channel = owner._private
    kind = packet['kind']
    _demand(
        kind == owner._namespace
        and dict(os.environ) == environment
        and (kind != 'trial' or packet['qualification']['version'] == 2)
        and type(private_channel) is private_class
        and not private_channel.closed
        and private_channel._role == 'worker'
        and private_channel._binding == binding_of(packet)
        and owner._binding == private_channel._binding
        and tuple(owner._channels) == purposes
        and len(owner._records) == len(purposes) + 1
        and owner._cwd
        == (owner._scratch if kind == 'preflight' else packet['request']['receipt']['path']),
        _ADOPTION_INVALID,
        ValueError,
    )
    held_channels = (private_channel, *owner._channels.values())
    for record, name, channel in zip(owner._records, ('private', *purposes), held_channels):
        _demand(_record_holds(record, name, channel), _ADOPTION_INVALID, ValueError)
    for image, channel in zip(packet['images'], owner._channels.values()):
        same_worker = (channel._worker_pid, channel._worker_birth) == (
            packet['worker_pid'],
            packet['worker_birth'],
        )
        _demand(channel._nonce == image['nonce'] and same_worker, _ADOPTION_INVALID, ValueError)


def _refuse_frame(*_ignored):
    raise NativeSDKError(_FRAME_INVALID)


def _pairs_without_duplicates(pairs):
    collected = {}
    for name, item in pairs:
        if name in collected:
            _refuse_frame()
        collected[name] = item
    return collected


def _parse_user_frame(data):
    """Whether `data` is a single JSON line whose type is "user"; anything malformed raises."""
    one_line = (
        type(data) is str
        and data.endswith('\n')
        and data.count('\n') == 1
        and len(data.encode()) <= _FRAME_CAP
    )
    _demand(one_line, _FRAME_INVALID)
    frame = json.loads(
        data, object_pairs_hook=_pairs_without_duplicates, parse_constant=_refuse_frame
    )
    _tree(frame)
    _demand(type(frame) is dict and type(frame.get('type')) is str, _FRAME_INVALID)
    return frame['type'] == 'user'


async def _await_settled(owner, task):
    """Wait for `task`; a failure that still finished it is fine, an unfinished one re-raises."""
    try:
        await owner._settle(task)
    except Exception:
        if task.cancelled() or not task.done():
            raise


def _owned_transport_class(owner, sdk, effective, private_policy, on_user_write):
    """An SDK transport subclass whose processes, streams and writes are all tracked by `owner`."""
    base = sdk.SubprocessCLITransport

    class NativeSDKTransport(base):
        def __init__(self):
            super().__init__(prompt='', options=effective)
            self._native_entry = None
            self._native_user = False
            self._native_io = []
            self._own_lock = asyncio.Lock()
            self._own_closer = None
            self._own_closed = False
            self._own_version_ok = False
            self._own_failed = False
            self._own_sdk_refs = []
            self._own_readers = []
            self._own_originals = None

        def _io(self, work):
            tracked = owner._task(work)
            self._native_io.append(tracked)
            return tracked

        async def _abort(self, error, code, passthrough):
            # Called from an except block: mark the transport failed, drain it, then re-raise
            # interruptions as they are and turn everything else into one opaque code.
            self._own_failed = True
            await self.close()
            if isinstance(error, passthrough):
                raise error
            raise NativeSDKError(code) from None

        async def _handle_stderr(self):
            # When the SDK closes it cancels its own wrapper around this reader; the stream read
            # underneath keeps running until close wakes it and proves it finished.
            await asyncio.shield(self._io(super()._handle_stderr()))

        def read_messages(self):
            return self._stream_messages()

        async def _stream_messages(self):
            source = base._read_messages_impl(self)
            self._own_readers.append(source)
            try:
                while True:
                    pending = self._io(anext(source))
                    try:
                        message = await asyncio.shield(pending)
                    except StopAsyncIteration:
                        return
                    # The consumer takes the message from here on. Keeping the finished task
                    # would hold every plaintext message alive for the whole call and after it.
                    finished_cleanly = (
                        pending.done() and not pending.cancelled() and pending.exception() is None
                    )
                    _demand(finished_cleanly, 'native_sdk_read_completion_unknown')
                    self._native_io.remove(pending)
                    owner._tasks.remove(pending)
                    yield message
            except BaseException as error:
                await self._abort(
                    error, 'native_sdk_read_failed', (asyncio.CancelledError, GeneratorExit)
                )

        async def _check_claude_version(self):
            if not self._own_version_ok:
                reply = await owner._fixed('sdk_version')
                owner._version(reply)
                self._own_version_ok = True

        async def _spawn_owned(self, argv, **kwargs):
            _demand(self._own_version_ok and self._native_entry is None, 'native_sdk_query_refused')
            child_env = dict(owner._environment)
            child_env.update(
                CLAUDE_CODE_ENTRYPOINT='sdk-py',
                CLAUDE_AGENT_SDK_VERSION=owner._pin['sdk_version'],
                PWD=owner._cwd,
            )
            _demand(
                type(argv) is list
                and type(kwargs.get('env')) is dict
                and kwargs['env'] == child_env
                and kwargs.get('cwd') == owner._cwd
                and kwargs.get('user') is None
                and set(kwargs) == _SPAWN_KWARGS
                and kwargs['stdin'] == subprocess.PIPE
                and kwargs['stdout'] == subprocess.PIPE
                and kwargs['stderr'] in (None, subprocess.PIPE),
                'native_sdk_spawn_options_refused',
            )
            # The command the SDK built is checked again before the raw Create hook is armed.
            validate_query_dispatch(
                argv,
                command_line=subprocess.list2cmdline(argv),
                executable=None,
                cwd=owner._cwd,
                creationflags=_CREATION_FLAGS,
                expected=private_policy,
            )
            entry = owner._capture('query', argv, child_env, query_policy=private_policy)
            self._native_entry = entry
            await entry['capture'].__aenter__()
            entry['entered'] = True
            return await entry['capture'].open_process(argv, **kwargs)

        def _same_handles(self, process, raw_stdin, stream):
            return (
                self._process is process
                and self._native_entry['capture'].process is process
                and self._stdin_stream is stream
                and raw_stdin is process.stdin
                and raw_stdin is stream.transport_stream
            )

        async def _connect_owned(self):
            _demand(
                os.name == 'nt' and sys.flags.isolated and dict(os.environ) == owner._environment,
                'native_sdk_isolated_environment_required',
            )
            await self._check_claude_version()
            owner._install(sdk, self._spawn_owned)
            try:
                await super().connect()
            except BaseException:
                # Close before putting the proxy back: a failed capture must fully drain while
                # the patch is still ours, so we never restore a peer's patch by mistake.
                await self.close()
                raise
            finally:
                owner._restore()
            entry = self._native_entry
            _demand(
                self._own_version_ok
                and entry is not None
                and entry['capture'].process is self._process,
                'native_sdk_connect_unattested',
            )
            stdin = self._stdin_stream
            _demand(
                stdin is not None and stdin.transport_stream is self._process.stdin,
                'native_sdk_stdin_unattested',
            )
            process = self._process
            self._own_originals = (
                process,
                process.stdin,
                stdin,
                self._stdout_stream,
                self._stderr_stream,
                self._stderr_task,
            )

        async def connect(self):
            _demand(
                not (self._own_closed or self._own_failed) and self._process is None,
                'native_sdk_connect_refused',
            )
            try:
                await self._connect_owned()
            except BaseException as error:
                await self._abort(error, 'native_sdk_connect_failed', asyncio.CancelledError)

        async def _write_owned(self, data):
            _demand(not (self._own_failed or self._own_closed), 'native_sdk_write_refused')
            carries_user = owner._user_frame(data)
            _demand(not (carries_user and self._native_user), 'native_sdk_single_user_required')
            _demand(self._own_originals is not None, 'native_sdk_write_unbound')
            handles = self._own_originals[:3]
            _demand(self._same_handles(*handles), 'native_sdk_write_identity_changed')
            await asyncio.shield(self._io(super().write(data)))
            if carries_user:
                _demand(self._same_handles(*handles), 'native_sdk_write_identity_changed')
                self._native_user = True
                entry = self._native_entry
                await on_user_write(
                    data,
                    process=handles[0],
                    stdin=handles[1],
                    creation=_copy(entry['creation']),
                    dispatch_nonce=owner._channels['query']._nonce,
                    dispatch_hash=_hash(entry['dispatch']),
                )

        async def write(self, data):
            try:
                async with self._own_lock:
                    await self._write_owned(data)
            except BaseException as error:
                await self._abort(error, 'native_sdk_write_failed', asyncio.CancelledError)

        def _put_back_originals(self):
            # Whatever the SDK swapped into its fields is not ours to close; only the
            # references this transport owns go back in place.
            owned_process, owned_stdin, owned_stream, *readers = self._own_originals
            self._process = owned_process
            self._stdin_stream = owned_stream
            self._stdout_stream, self._stderr_stream, self._stderr_task = readers
            if owned_stdin is not owned_process.stdin:
                # A real anyio Process has a read-only stdin. When it cannot be put back the
                # native owner is left for the enclosing process drain rather than closing a
                # stream that is not ours. Mutable test doubles do get restored.
                owned_process.stdin = owned_stdin
            if owned_stdin is not owned_stream.transport_stream:
                owned_stream.transport_stream = owned_stdin

        def _current_sdk_refs(self):
            return (
                self._process,
                self._stdin_stream,
                self._stdout_stream,
                self._stderr_stream,
                self._stderr_task,
            )

        async def _close_owned(self):
            async with self._own_lock:
                if self._own_originals is not None:
                    self._put_back_originals()
                self._own_sdk_refs.append(self._current_sdk_refs())
                if self._own_failed and (entry := self._native_entry) is not None:
                    # Only the real native and pipe drain wakes an interrupted send, and that
                    # has to happen before the SDK close waits on the original write lock.
                    await owner._close_entry(entry)
                await base.close(self)
                if (entry := self._native_entry) is not None:
                    await owner._close_entry(entry)
                for pending in self._native_io:
                    await _await_settled(owner, pending)
                for source in self._own_readers:
                    await owner._settle(owner._task(source.aclose()))
                stderr_readers = (refs[-1] for refs in self._own_sdk_refs)
                _demand(
                    all(reader is None or reader.done() for reader in stderr_readers),
                    'native_sdk_stderr_unsettled',
                )
                self._own_closed = True

        async def close(self):
            if self._own_closed:
                return
            closer = self._own_closer
            if closer is None or closer.done():
                closer = self._own_closer = owner._task(self._close_owned())
            await owner._shield(closer)

    return NativeSDKTransport


class NativeInvocationSet:
    """Holds the fresh preflight and at most one fresh SDK transport for one worker.

    After construction the caller has given up every image channel; startup and source
    qualification already tied them to the held worker. Nothing here builds a client, resumes a
    session or sends model input.
    """

    def __init__(self, pin, *, image_channels, emit_dispatch, environment, cwd, source_policy_hash):
        self._setup(
            pin,
            image_channels=image_channels,
            emit_dispatch=emit_dispatch,
            environment=_environment(environment),
            cwd=cwd,
            source_policy_hash=source_policy_hash,
        )

    @classmethod
    def from_qualification_worker(cls, owner):
        # Late imports: these qualification modules import this one at load time.
        from improvement_native_worker import NativeWorkerSessionV2
        from improvement_private_channel import PrivateWorkerChannelV2
        from improvement_qualification_protocol import validate_startup3, worker_binding3
        # The dummy environment check belongs to the same qualification step.
        from improvement_qualification_environment import validate_dummy_environment

        exact_class = cls is NativeInvocationSet
        if not (exact_class and _adoptable_worker(owner, NativeWorkerSessionV2)):
            raise TypeError('active_qualification_worker_required')
        packet = validate_startup3(owner._packet)
        environment = validate_dummy_environment(packet['environment'])
        purposes = _CHANNEL_ORDER if packet['kind'] != 'preflight' else _PREFLIGHT_CHANNELS
        _check_worker_resources(
            owner, packet, environment, purposes, PrivateWorkerChannelV2, worker_binding3
        )
        engine_pin = packet['request']['config_pin']
        invocations = object.__new__(cls)
        invocations._setup(
            engine_pin,
            image_channels=owner._channels,
            emit_dispatch=owner._emit_dispatch,
            environment=environment,
            cwd=owner._cwd,
            source_policy_hash=engine_pin['profile_hash'],
        )
        invocations._qualification_owner = owner
        return invocations

    def _setup(self, pin, *, image_channels, emit_dispatch, environment, cwd, source_policy_hash):
        from improvement_native_bootstrap import _absolute

        self._pin = _pin(pin)
        self._environment = dict(environment)
        _absolute(cwd)
        _digest(source_policy_hash)
        if not inspect.iscoroutinefunction(emit_dispatch):
            raise TypeError('native_sdk_dispatch_callback_invalid')
        _validate_channels(image_channels)
        self._channels = dict(image_channels)
        self._emit = emit_dispatch
        self._cwd = cwd
        self._source_hash = source_policy_hash
        self._used = set()
        self._entries, self._tasks, self._buffers = [], [], []
        self._runtime = self._transport = self._closer = None
        self._closing = self._closed = self._poisoned = self._preflight_started = False
        # Bookkeeping for the proxy that temporarily replaces the SDK module's `anyio`.
        self._patched_module = self._saved_anyio = self._proxy = None
        self._proxy_lost = False
        self._open_process = None

    @property
    def closed(self):
        return self._closed

    @property
    def captures(self):
        return tuple(entry['capture'] for entry in self._entries)

    def _sdk(self):
        from claude_agent_sdk import __version__ as installed_version
        from claude_agent_sdk._internal.transport import subprocess_cli as cli_module

        _demand(installed_version == self._pin['sdk_version'], 'native_sdk_version_drift')
        return cli_module

    def _task(self, work):
        spawned = asyncio.create_task(work)
        self._tasks.append(spawned)
        return spawned

    async def _settle(self, task, timeout=8):
        settled, _unsettled = await asyncio.wait((task,), timeout=timeout)
        _demand(task in settled and not task.cancelled(), 'native_sdk_task_unproven')
        return task.result()

    def _consistency(self, purpose, argv, environment, args, query_policy):
        """What a native Create call is checked against, as evidence for one dispatch."""
        executable, command_line = args[0], args[1]
        creation_flags, cwd = args[5], args[7]
        if purpose == 'query':
            agreement = validate_query_dispatch(
                argv,
                command_line=command_line,
                executable=executable,
                cwd=cwd,
                creationflags=creation_flags,
                expected=query_policy,
            )
        else:
            agreement = dict(
                version=1,
                argv_hash=_hash(argv),
                command_line_hash=_sha256_text(command_line),
                cwd_hash=_sha256_text(self._cwd),
                creationflags=creation_flags,
            )
        return dict(
            version=1,
            purpose=purpose,
            basis='native_argument_consistency',
            argument_consistency=agreement,
            environment_hash=_hash(environment),
            source_policy_hash=self._source_hash,
        )

    def _capture(self, purpose, argv, environment, *, query_policy=None):
        blocked = self._closing or self._poisoned or purpose in self._used
        _demand(not blocked and purpose in self._channels, 'native_sdk_invocation_refused')
        self._used.add(purpose)
        argv = list(argv)
        environment = dict(environment)
        invocation = dict(
            purpose=purpose,
            entered=False,
            closed=False,
            creation=None,
            dispatch=None,
            capture=None,
            argv=argv,
            environment=environment,
            output_tasks=[],
        )
        channel = self._channels[purpose]

        def check_create(args):
            if len(args) != 9 or args[0] is not None:
                return False
            agrees = (
                type(args[1]) is str
                and args[1] == subprocess.list2cmdline(argv)
                and type(args[5]) is int
                and args[5] == _CREATION_FLAGS
                and type(args[6]) is dict
                and args[6] == environment
                and args[7] == self._cwd
            )
            if not agrees:
                return False
            invocation['dispatch'] = self._consistency(
                purpose, argv, environment, args, query_policy
            )
            return True

        async def acknowledge_image(frame):
            dispatch = invocation['dispatch']
            _demand(dispatch is not None, 'native_sdk_dispatch_missing')
            invocation['creation'] = _copy(frame)
            await self._emit(
                dict(
                    type='dispatch_observed',
                    purpose=purpose,
                    nonce=channel._nonce,
                    native_pid=frame['native_pid'],
                    native_birth=frame['native_birth'],
                    dispatch_hash=_hash(dispatch),
                    dispatch=_copy(dispatch),
                )
            )
            return await channel.exchange(frame)

        cli_module = self._sdk()
        if self._open_process is None:
            _demand(_ANYIO_HOLDER is None, 'native_sdk_patch_busy')
            self._open_process = cli_module.anyio.open_process
        invocation['capture'] = NativeDebugInvocation(
            self._open_process,
            purpose=_CAPTURE_PURPOSE.get(purpose, 'isolated_preflight'),
            nonce=channel._nonce,
            validate_create=check_create,
            image_ack=acknowledge_image,
        )
        self._entries.append(invocation)
        return invocation

    async def _drain(self, stream, buffer):
        _demand(stream is not None, 'native_sdk_output_missing')
        end_of_stream = self._sdk().anyio.EndOfStream
        while True:
            try:
                piece = await stream.receive(65536)
            except end_of_stream:
                return bytes(buffer)
            well_formed = type(piece) is bytes and piece and len(buffer) + len(piece) <= _OUTPUT_CAP
            _demand(well_formed, 'native_sdk_output_invalid')
            buffer += piece

    async def _close_entry(self, invocation):
        if invocation['entered'] and not invocation['closed']:
            await invocation['capture'].aclose()
            invocation['closed'] = True
        # A failed read is still finished. A cancelled or still pending raw operation has not
        # proven it completed, so it stays owned and its error comes through.
        for reader in invocation['output_tasks']:
            await _await_settled(self, reader)

    async def _launch_fixed(self, entry, argv, purpose):
        capture = entry['capture']
        await capture.__aenter__()
        entry['entered'] = True
        child = await capture.open_process(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self._cwd,
            env=dict(self._environment),
        )
        out, err = bytearray(), bytearray()
        self._buffers += (out, err)
        streams = [
            self._task(self._drain(child.stdout, out)),
            self._task(self._drain(child.stderr, err)),
        ]
        entry['output_tasks'] += streams
        waiter = self._task(child.wait())

        async def everything():
            return await asyncio.gather(*streams, waiter)

        stdout_bytes, _stderr_bytes, exit_code = await self._settle(
            self._task(everything()), 2 if purpose == 'sdk_version' else 15
        )
        _demand(exit_code == 0, 'native_sdk_preflight_exit')
        return stdout_bytes

    async def _fixed(self, purpose):
        argv = [self._pin['cli_path']]
        argv.extend(_FIXED_ARGS[purpose])
        fixed_call = self._capture(purpose, argv, self._environment)
        try:
            return await self._launch_fixed(fixed_call, argv, purpose)
        finally:
            await self._close_entry(fixed_call)

    async def _probe(self, managed_policy):
        on_disk = _hash_cli(self._pin['cli_path'])
        _demand(on_disk == self._pin['cli_hash'], 'native_sdk_image_drift')
        adapter = self._version(await self._fixed('adapter_version'))
        report = json.loads((await self._fixed('auth_status')).decode('utf-8'))
        _demand(type(report) is dict, 'native_sdk_auth_invalid')
        auth = dict(
            logged_in=report.get('loggedIn') is True,
            method=report.get('authMethod'),
            provider=report.get('apiProvider'),
            plan=report.get('subscriptionType'),
        )
        for label in ('method', 'provider', 'plan'):
            if auth[label] is not None:
                _text(auth[label], 128)
        runtime = dict(
            platform=sys.platform,
            cli_hash=on_disk,
            sdk_version=self._pin['sdk_version'],
            profile_hash=self._pin['profile_hash'],
            managed_policy=managed_policy,
            cli_version=adapter,
            auth=auth,
        )
        self._runtime = runtime
        return _copy(runtime)

    async def preflight(self, *, managed_policy):
        _demand(
            not (self._preflight_started or self._closing)
            and type(managed_policy) is str
            and managed_policy in ('absent', 'present', 'unknown'),
            'native_sdk_preflight_refused',
        )
        self._preflight_started = True
        try:
            return await self._probe(managed_policy)
        except BaseException as error:
            self._poisoned = True
            await self.aclose()
            if isinstance(error, asyncio.CancelledError):
                raise
            raise NativeSDKError('native_sdk_preflight_failed') from None

    def _version(self, output):
        leading = re.match(rb'([0-9]+\.[0-9]+\.[0-9]+)(?:\s|$)', output)
        found = None if leading is None else leading[1].decode('ascii')
        _demand(
            found is not None and found == self._pin['cli_version'], 'native_sdk_cli_version_drift'
        )
        return found

    def _pinned_query_policy(self, query_policy):
        policy = _copy(query_policy)
        pin = self._pin
        expected = dict(
            cli_path=pin['cli_path'], model=pin['model'], reasoning=pin['reasoning'], cwd=self._cwd
        )
        for field, value in expected.items():
            _demand(policy.get(field) == value, 'native_sdk_query_pin_drift')
        return policy

    def transport(self, options, *, query_policy, on_user_write):
        _demand(
            self._runtime is not None
            and self._transport is None
            and not (self._closing or self._poisoned)
            and tuple(self._channels) == _CHANNEL_ORDER,
            'native_sdk_transport_refused',
        )
        if not inspect.iscoroutinefunction(on_user_write):
            raise TypeError('native_sdk_write_callback_invalid')
        cli_module = self._sdk()
        from claude_agent_sdk import ClaudeAgentOptions

        if type(options) is not ClaudeAgentOptions:
            raise TypeError('native_sdk_options_invalid')
        reused = any(getattr(options, option, None) for option in _SESSION_REUSE)
        _demand(not reused, 'native_sdk_fresh_session_required')
        _demand(
            str(options.cli_path) == self._pin['cli_path']
            and str(options.cwd) == self._cwd
            and dict(options.env) == self._environment,
            'native_sdk_options_drift',
        )
        policy = self._pinned_query_policy(query_policy)
        stdio_options = dataclasses.replace(options, permission_prompt_tool_name='stdio')
        built = _owned_transport_class(self, cli_module, stdio_options, policy, on_user_write)()
        # The real SDK's command is validated now, so a malformed one fails before any spawn.
        command = built._build_command()
        validate_query_dispatch(
            command,
            command_line=subprocess.list2cmdline(command),
            executable=None,
            cwd=self._cwd,
            creationflags=_CREATION_FLAGS,
            expected=policy,
        )
        self._transport = built
        return built

    @staticmethod
    def _user_frame(frame_text):
        return _parse_user_frame(frame_text)

    def _install(self, module, opener):
        global _ANYIO_HOLDER
        _demand(_ANYIO_HOLDER is None and self._proxy is None, 'native_sdk_patch_busy')
        self._patched_module, self._saved_anyio = module, module.anyio
        self._proxy = _OpenProcessOverride(module.anyio, opener)
        module.anyio = self._proxy
        _ANYIO_HOLDER = self

    def _restore(self):
        global _ANYIO_HOLDER
        if self._proxy is None:
            return
        still_ours = _ANYIO_HOLDER is self and self._patched_module.anyio is self._proxy
        if not still_ours:
            self._proxy_lost = True
            raise NativeSDKError('native_sdk_patch_ownership_lost')
        self._patched_module.anyio = self._saved_anyio
        self._proxy = None
        _ANYIO_HOLDER = None

    async def _shield(self, closer):
        cancelled_meanwhile = False
        while True:
            try:
                settled, _unsettled = await asyncio.wait((closer,), timeout=20)
                _demand(
                    closer in settled and not closer.cancelled(), 'native_sdk_cleanup_task_unproven'
                )
                closer.result()
                break
            except asyncio.CancelledError:
                cancelled_meanwhile = True
            except BaseException:
                _UNPROVEN_CLEANUPS.add(self)
                raise NativeSDKCleanupError(self) from None
        if cancelled_meanwhile:
            raise asyncio.CancelledError

    async def _tear_down(self):
        self._closing = True
        if self._transport is not None:
            await self._transport.close()
        for entry in self._entries[::-1]:
            await self._close_entry(entry)
        for channel in self._channels.values():
            await channel.aclose()
        current = asyncio.current_task()
        for other in self._tasks:
            if other is current or other is self._closer:
                continue
            if not other.done():
                await self._settle(other)
            _demand(not other.cancelled(), 'native_sdk_task_completion_unknown')
        _demand(not self._proxy_lost, 'native_sdk_patch_ownership_lost')
        self._restore()
        self._closed = True
        _UNPROVEN_CLEANUPS.discard(self)

    async def aclose(self):
        if self._closed:
            return
        if self._closer is None or self._closer.done():
            self._closer = asyncio.create_task(self._tear_down())
        await self._shield(self._closer)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        await self.aclose()


def _validate_channels(image_channels):
    _demand(
        type(image_channels) is dict
        and all(type(name) is str for name in image_channels)
        and tuple(image_channels) in (_CHANNEL_ORDER, _PREFLIGHT_CHANNELS),
        _CHANNELS_INVALID,
        ValueError,
    )
    nonces = set()
    first_worker = None
    for candidate in image_channels.values():
        _demand(
            type(candidate) is ImageMetadataChannel
            and candidate._role == 'worker'
            and not candidate.closed,
            _CHANNELS_INVALID,
            ValueError,
        )
        _digest(candidate._nonce)
        worker = (candidate._worker_pid, candidate._worker_birth)
        if first_worker is None:
            first_worker = worker
        same_worker = worker == first_worker
        _demand(candidate._nonce not in nonces and same_worker, _CHANNELS_INVALID, ValueError)
        nonces.add(candidate._nonce)
