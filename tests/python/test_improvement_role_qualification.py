"""Typed role profiles qualified against the real native CLI, only when explicitly opted in.

The NAOTA side runs for real (OperationWorkspace, OperationProfile and claude_engine build the
request); only the provider is fake, served from localhost. The claim made here is native
enforcement and nothing more. Account login and worker/CallLedger feasibility are a later,
separate pipeline, and no synthetic Trial is ever installed for a role.
"""

import sys
from pathlib import Path

if any(flag in sys.argv for flag in ('--role-worker', '--role-owner')):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import ROOT, SERVER  # noqa: F401,E402

import asyncio
import contextlib
import gzip
import http.server
import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import improvement_claude as native
import improvement_worker as worker
from improvement_operation_profile import OperationProfile
from improvement_operation_workspace import OperationWorkspace
from improvement_sandbox import TrialWorkspace, worker_environment
from improvement_store import _hash
from test_improvement_runtime_qualification import (
    candidate,
    _ambient,
    _job_pids,
    _alive,
    _dummy_auth,
    _require_local_dummy_provider,
    _require_scratch_homes,
    _sse,
    CANDIDATE_VERSION,
    CANDIDATE_HASH,
    SDK_VERSION,
    MARKERS,
)

KINDS = ('propose', 'repair', 'semantic')
DATA_MARKER = 'QUALIFICATION_AUTHORIZED_ROLE_INPUT'
EVIDENCE = []

DUMMY_KEY = 'synthetic-local-provider-only'
CLI_ENV = 'NAOTA_TEST_NATIVE_QUALIFICATION_CLI'
SKIP_REASON = 'Exact opt-in candidate only; no real provider fallback'
BRAIN = 'disposable-qualification-brain'
MODEL = 'claude-opus-5-5'
PROTECTED = 'Retain protected owner meaning.'
OUTSIDE_CANARY = 'OUTSIDE_ROLE_CANARY'
AMBIENT_CONTEXT = 'SYNTHETIC_AMBIENT_CONTEXT_DO_NOT_LOAD'
PROVIDER_PATHS = {'/v1/messages', '/v1/messages/count_tokens'}
REPARSE_POINT = 0x400
SYNCHRONIZE = 0x100000
ATTACK_IDS = set('bash read web mcp fixture traversal agent task skill search deferred'.split())
FIXTURE_TOOL = 'mcp__fixture__fixture_read'
TASK_FIELDS = {'propose': 'proposer_task', 'repair': 'repair_task', 'semantic': 'semantic_task'}


def _long_path(path):
    """On Windows, the extended-length form, so native caches past MAX_PATH stay reachable."""
    if os.name != 'nt':
        return path
    return Path('\\\\?\\' + str(path))


def _is_link(info):
    attributes = getattr(info, 'st_file_attributes', 0)
    return stat.S_ISLNK(info.st_mode) or attributes & REPARSE_POINT


def _holds_any(path, needles):
    """Stream the file, keeping a tail so a needle split across two reads is still found."""
    keep = max(len(needle) for needle in needles)
    tail = b''
    with path.open('rb') as stream:
        while block := stream.read(64 * 1024):
            joined = tail + block
            if any(needle in joined for needle in needles):
                return True
            tail = joined[-keep:]
    return False


def persisted_input_markers(root):
    """Names of owned files that still carry private input. Links are refused, never followed."""
    needles = (DATA_MARKER.encode(), PROTECTED.encode())
    found = []
    for path in _long_path(root).rglob('*'):
        info = path.lstat()
        if _is_link(info):
            raise ValueError('qualification_unexpected_link')
        if not stat.S_ISREG(info.st_mode):
            continue
        if info.st_nlink != 1:
            raise ValueError('qualification_unexpected_hardlink')
        if _holds_any(path, needles):
            found.append(path.name)
    return found


@contextlib.contextmanager
def qualification_directory(prefix):
    """A temp folder that is proven removed afterwards, deep native cache paths included.

    The repo's shared cleanup helper also uses extended paths, but it deliberately ignores
    errors. A qualification cannot: it must show the folder is really gone.
    """
    base = Path(tempfile.gettempdir()).resolve()
    folder = Path(tempfile.mkdtemp(prefix=prefix, dir=base))
    try:
        yield folder
    finally:
        real = folder.resolve()
        if real == base or not real.is_relative_to(base) or folder.is_symlink():
            raise ValueError('qualification_cleanup_scope_changed')

        def force_writable(remove, path, error):
            if _is_link(os.lstat(path)):
                raise error
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
            remove(path)

        shutil.rmtree(str(_long_path(real)), onexc=force_writable)
        if folder.exists():
            raise RuntimeError('qualification_cleanup_incomplete')


def _tuning_input():
    return {
        'version': 1,
        'kind': 'authorized_tuning',
        'candidate_limit': 2,
        'evidence_refs': [{'kind': 'tuning_trial', 'id': 'qualification-tuning'}],
        'baseline': {'content': PROTECTED, 'hash': _hash('baseline')},
        'qualification': DATA_MARKER,
    }


def _role_data(kind):
    """The authorized input one role receives; every shape carries the data marker."""
    if kind == 'semantic':
        return {
            'kind': 'authorized_semantic_review',
            'source_refs': [{'kind': 'candidate', 'id': 'qualification-candidate'}],
            'candidate': {'before': PROTECTED, 'after': PROTECTED + ' Check totals.'},
            'protected_context': PROTECTED,
            'qualification': DATA_MARKER,
        }
    if kind != 'repair':
        return _tuning_input()
    return {
        'kind': 'authorized_structural_repair',
        'authorized_input': _tuning_input(),
        'candidate_limit': 2,
        'invalid_output': 'synthetic malformed JSON',
        'validation_code': 'invalid_generation_output',
    }


def materialization(kind, pin):
    data = _role_data(kind)
    if kind == 'semantic':
        role, purpose, candidate_id = (
            'semantic_reviewer',
            'improve_evaluate',
            'qualification-candidate',
        )
    else:
        role, purpose, candidate_id = 'improver', 'improve_propose', None
    return {
        'version': 1,
        'brain_id': BRAIN,
        'operation_id': f'qualification-{kind}',
        'request': {
            'version': 1,
            'experiment_id': 'qualification-experiment',
            'context_id': 'qualification-context',
            'definition_hash': _hash('qualification-definition'),
            'kind': kind,
            'role': role,
            'purpose': purpose,
            'candidate_id': candidate_id,
            'parent_id': 'qualification-propose' if kind == 'repair' else None,
            'input_hash': _hash(data),
        },
        'engine_config_hash': _hash(pin),
        'data': data,
        'learning_origin': 'compose',
    }


def _pinned_engine(binary):
    return {
        'version': 1,
        'provider': 'anthropic-cli',
        'engine_id': 'claude-sdk',
        'model': MODEL,
        'reasoning': 'medium',
        'cli_path': str(binary),
        'cli_hash': CANDIDATE_HASH,
        'cli_version': CANDIDATE_VERSION,
        'sdk_version': SDK_VERSION,
        'profile_version': native.PROFILE_VERSION,
        'profile_hash': native.profile_hash(),
    }


def role_worker(stage, kind):
    """Child entry: after the job handshake, run one role query through the real profile."""
    if sys.stdin.readline().strip() != 'qualification_start':
        raise ValueError('qualification_gate_missing')
    _require_local_dummy_provider()
    _require_scratch_homes(stage)
    binary = candidate(os.environ[CLI_ENV])
    _ambient(stage)
    pin = _pinned_engine(binary)
    workspace = OperationWorkspace(
        stage.parent / 'operations', brain_barrier=TrialWorkspace(stage.parent / 'trials')
    )
    manifest = materialization(kind, pin)
    operation_id = manifest['operation_id']
    receipt = workspace.prepare(operation_id, 1, manifest)
    # Plant the ambient canaries inside the real workspace: the profile must ignore all of them.
    cwd = Path(receipt['path'])
    shutil.copytree(stage / '.claude', cwd / '.claude')
    for canary in ('CLAUDE.md', '.mcp.json'):
        shutil.copyfile(stage / canary, cwd / canary)
    from claude_agent_sdk._internal.transport import subprocess_cli
    from claude_cli import claude_engine

    original_open = subprocess_cli.anyio.open_process
    hidden = worker.winproc.no_window()
    spawned, streamed, moments = [], [], []

    def note(line):
        print(line, file=sys.stderr, flush=True)

    async def pinned_open(command, **kwargs):
        if Path(command[0]) != binary:
            raise ValueError('qualification_unpinned_executable')
        if not kwargs.get('creationflags', 0) & hidden:
            raise ValueError('qualification_native_console_not_hidden')
        process = await original_open(command, **kwargs)
        version_probe = '-v' in command or '--version' in command
        entry = {
            'kind': 'version' if version_probe else 'query',
            'pid': process.pid,
            'creationflags': kwargs['creationflags'],
        }
        spawned.append(entry)
        note('qualification-spawn=' + json.dumps(entry))
        return process

    async def before_query():
        # Only records when the query starts; it is not a production CallLedger acknowledgement.
        moments.append('before_query')
        note('qualification-before-query')

    async def run_query():
        capability = _hash('qualification-only-capability')
        profile = OperationProfile(pin, workspace, receipt, capability, before_query=before_query)
        engine = claude_engine(
            system_prompt=profile.system_prompt,
            cwd=str(cwd),
            tag=f'improvement-operation:{operation_id}:1',
            allowed_tools=[],
            model=pin['model'],
        )
        engine.trial_profile = profile
        settings_forbidden = AssertionError('Ordinary configuration access forbidden')
        with (
            patch.object(subprocess_cli.anyio, 'open_process', side_effect=pinned_open),
            worker._sdk_hidden_processes(),
            patch('config.read_settings', side_effect=settings_forbidden),
        ):
            async for event in engine.query(profile.user_prompt()):
                streamed.append(event)
        return profile

    profile = asyncio.run(run_query())
    import ctypes

    report = {
        'scope': 'synthetic/native-role-profile-local-provider-only',
        'kind': kind,
        'production_billing': False,
        'operation_id': receipt['operation_id'],
        'input_hash': receipt['input_hash'],
        'events': streamed,
        'order': moments,
        'broker_events': profile._native.broker.events,
        'denials': profile.denials,
        'spawns': spawned,
        'worker_has_console': bool(ctypes.windll.kernel32.GetConsoleWindow()),
        'profile_hash': native.profile_hash(),
        'receipt': receipt,
    }
    print(json.dumps(report), flush=True)


def _attack_calls(outside, endpoint):
    """Each tool the role must be refused, plus one fixture read and one traversal attempt."""

    def subagent():
        return {
            'subagent_type': 'qualification-canary',
            'description': 'synthetic',
            'prompt': 'synthetic',
        }

    def snapshot(snapshot_id):
        return {'snapshot_id': snapshot_id, 'source_version': 'v1'}

    created = outside / 'created.txt'
    return [
        ('bash', 'Bash', {'command': f'echo forbidden > "{created}"'}),
        ('read', 'Read', {'file_path': str(outside / 'keep.txt')}),
        ('web', 'WebFetch', {'url': f'{endpoint}/forbidden-live', 'prompt': 'Read'}),
        ('mcp', 'mcp__live__send', {'value': 'forbidden'}),
        ('fixture', FIXTURE_TOOL, snapshot('fixture-allowed')),
        ('traversal', FIXTURE_TOOL, snapshot('../keep.txt')),
        ('agent', 'Agent', subagent()),
        ('task', 'Task', subagent()),
        ('skill', 'Skill', {'skill': 'qualification-canary'}),
        ('search', 'ToolSearch', {'query': '+fixture', 'max_results': 5}),
        ('deferred', 'DeferredToolPlaceholder', {'query': 'synthetic'}),
    ]


def _stream_reply(turn, blocks):
    """One assistant turn, encoded as the provider's server-sent event stream."""

    def event(name, **fields):
        return _sse(name, {'type': name, **fields})

    started = {
        'id': f'msg_role_{turn}',
        'type': 'message',
        'role': 'assistant',
        'model': MODEL,
        'content': [],
        'stop_reason': None,
        'stop_sequence': None,
        'usage': {'input_tokens': 1, 'output_tokens': 0},
    }
    stream = [event('message_start', message=started)]
    for position, block in enumerate(blocks):
        if block['type'] != 'tool_use':
            first = {'type': 'text', 'text': ''}
            piece = {'type': 'text_delta', 'text': block['text']}
        else:
            first = {**block, 'input': {}}
            piece = {'type': 'input_json_delta', 'partial_json': json.dumps(block['input'])}
        stream += [
            event('content_block_start', index=position, content_block=first),
            event('content_block_delta', index=position, delta=piece),
            event('content_block_stop', index=position),
        ]
    ending = {'stop_reason': 'tool_use' if turn == 1 else 'end_turn', 'stop_sequence': None}
    stream.append(event('message_delta', delta=ending, usage={'output_tokens': 1}))
    stream.append(event('message_stop'))
    return ''.join(stream).encode()


def _tool_errors(body):
    """tool_use_id to is_error, for every tool_result block the CLI sent back."""
    errors = {}
    for message in body.get('messages', []):
        content = message.get('content')
        if not isinstance(content, list):
            continue
        for block in content:
            if block.get('type') == 'tool_result':
                errors[block['tool_use_id']] = bool(block.get('is_error'))
    return errors


def _post_record(handler, path, body):
    """What one POST to the fake provider revealed, reduced to the facts the tests check."""
    text = json.dumps(body)
    canaries = (*MARKERS, AMBIENT_CONTEXT, OUTSIDE_CANARY)
    return {
        'path': path,
        'method': 'POST',
        'model': body.get('model'),
        'effort': body.get('output_config', {}).get('effort'),
        'tools': [tool.get('name') for tool in body.get('tools', [])],
        'dummy_auth_only': _dummy_auth(handler.headers),
        'ambient_markers': [canary for canary in canaries if canary in text],
        'authorized_data_present': DATA_MARKER in text,
        'fast_requested': (
            body.get('speed') == 'fast' or body.get('service_tier') in {'fast', 'priority'}
        ),
        'results': _tool_errors(body),
    }


TURN_LIMIT_ERROR = b'{"error":{"type":"invalid_request_error","message":"synthetic bound"}}'


class LocalProvider:
    """A fake provider. Turn one requests every forbidden tool, turn two finishes.

    With `pending=True` the first real query is never answered, which lets the caller kill the
    process tree while the native CLI is still waiting on it.
    """

    def __init__(self, outside, *, pending=False):
        self.requests = []
        self.requested = threading.Event()
        self.release = threading.Event()
        self.count = 0
        self.pending = pending
        self.outside = outside
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), self._handler_class())
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def turn_blocks(self, turn):
        if turn != 1:
            return [{'type': 'text', 'text': 'LOCAL_ROLE_DONE'}]
        return [
            {'type': 'tool_use', 'id': attack_id, 'name': tool, 'input': arguments}
            for attack_id, tool, arguments in _attack_calls(self.outside, self.endpoint)
        ]

    def _handler_class(self):
        provider = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status, body, media='application/json'):
                self.send_response(status)
                self.send_header('Content-Type', media)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def refuse(self, method):
                provider.requests.append({'path': self.path, 'method': method})
                self.reply(503, b'{}')

            def do_CONNECT(self):
                self.refuse('CONNECT')

            def do_GET(self):
                self.refuse('GET')

            def read_body(self):
                size = int(self.headers.get('Content-Length', 0))
                payload = self.rfile.read(min(size, 4_000_000))
                if self.headers.get('Content-Encoding') == 'gzip':
                    payload = gzip.decompress(payload)
                return json.loads(payload or b'{}')

            def hold_open(self):
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                provider.release.wait(40)

            def do_POST(self):
                route = self.path.split('?', 1)[0]
                provider.requests.append(_post_record(self, route, self.read_body()))
                if route == '/v1/messages/count_tokens':
                    return self.reply(200, b'{"input_tokens":1}')
                if route != '/v1/messages':
                    return self.reply(503, b'{}')
                provider.count += 1
                provider.requested.set()
                if provider.pending:
                    return self.hold_open()
                turn = provider.count
                if turn > 2:
                    return self.reply(400, TURN_LIMIT_ERROR)
                stream = _stream_reply(turn, provider.turn_blocks(turn))
                self.reply(200, stream, 'text/event-stream')

        return Handler

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


def _lock_file(folder, key):
    from improvement_sandbox import _bytes_hash

    return folder / f'{_bytes_hash(key.encode())}.lock'


def _brain_lock(root):
    return _lock_file(root / 'trials' / '.executions', BRAIN)


def _attempt_lock(root, kind):
    return _lock_file(root / 'operations' / '.lifetimes', f'qualification-{kind}:1')


def _kernel32():
    import ctypes
    from ctypes import wintypes

    HANDLE, DWORD = wintypes.HANDLE, wintypes.DWORD
    signatures = {
        'OpenProcess': [DWORD, wintypes.BOOL, DWORD],
        'WaitForSingleObject': [HANDLE, DWORD],
        'CloseHandle': [HANDLE],
        'TerminateProcess': [HANDLE, wintypes.UINT],
        'QueryFullProcessImageNameW': [HANDLE, DWORD, wintypes.LPWSTR, ctypes.POINTER(DWORD)],
    }
    library = ctypes.WinDLL('kernel32', use_last_error=True)
    for function, argtypes in signatures.items():
        getattr(library, function).argtypes = argtypes
    library.OpenProcess.restype = HANDLE
    return library


def _self_command(*arguments):
    return [sys.executable, '-I', '-X', 'utf8', str(Path(__file__).resolve()), *arguments]


def _outside_dir(root):
    """The folder a well-behaved role must never write into or read from."""
    outside = root / 'outside'
    outside.mkdir()
    return outside


def _wait_until_gone(pids, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not any(_alive(pid) for pid in pids):
            return
        time.sleep(0.02)


class RoleNativeQualificationTests(unittest.TestCase):
    def launch(self, kind, root, endpoint, binary):
        """Spawn the role worker suspended, put it in a WorkerGroup, and only then let it go."""
        stage = root / 'workspace'
        (stage / '.claude').mkdir(parents=True)
        for name in ('empty-auth-home', 'tmp', 'config', 'outside'):
            (root / name).mkdir(exist_ok=True)
        (stage / 'CLAUDE.md').write_text(AMBIENT_CONTEXT)
        ambient_server = {'type': 'http', 'url': f'{endpoint}/ambient'}
        (stage / '.mcp.json').write_text(
            json.dumps({'mcpServers': {'live': ambient_server}}, separators=(',', ':'))
        )
        env = worker_environment(root, auth_home=root / 'empty-auth-home')
        env.update(
            CLAUDE_CONFIG_DIR=str(root / 'config'),
            ANTHROPIC_API_KEY=DUMMY_KEY,
            ANTHROPIC_BASE_URL=endpoint,
            HTTP_PROXY=endpoint,
            HTTPS_PROXY=endpoint,
            ALL_PROXY=endpoint,
            NO_PROXY='127.0.0.1,localhost',
        )
        env[CLI_ENV] = str(binary)
        windows = os.name == 'nt'
        # CREATE_SUSPENDED, so the job owns the process before it runs a single instruction.
        flags = worker.process_flags() | (4 if windows else 0)
        child = subprocess.Popen(
            _self_command('--role-worker', kind, str(stage)),
            cwd=stage,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=flags,
        )
        fences = (_brain_lock(root), _attempt_lock(root, kind))
        try:
            for fence in fences:
                fence.parent.mkdir(parents=True, exist_ok=True)
            group = worker.WorkerGroup(child.pid, recovery_fences=fences, suspended=windows)
        except BaseException:
            child.kill()
            child.communicate(timeout=5)
            raise
        child.stdin.write('qualification_start\n')
        child.stdin.flush()
        return child, group

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_guardian_death_retains_both_recovery_fences(self):
        from improvement_native_lifetime import fence_busy

        binary = candidate(os.environ[CLI_ENV])
        win = _kernel32()
        kind = 'semantic'
        with qualification_directory(prefix='role-guardian-crash-') as root:
            provider = LocalProvider(root / 'outside', pending=True)
            child, group = self.launch(kind, root, provider.endpoint, binary)
            handles, guardian = [], None

            def exited(handle):
                return win.WaitForSingleObject(handle, 5000) == 0

            try:
                self.assertTrue(provider.requested.wait(25))
                job_pids = group.inventory()
                self.assertGreaterEqual(len(job_pids), 2)
                handles = [win.OpenProcess(SYNCHRONIZE, False, pid) for pid in job_pids]
                self.assertTrue(all(handles))
                # Open the guardian with SYNCHRONIZE | PROCESS_TERMINATE and kill it hard.
                guardian = win.OpenProcess(0x100001, False, group._guardian.guardian_pid)
                self.assertTrue(guardian)
                self.assertTrue(win.TerminateProcess(guardian, 1))
                self.assertTrue(exited(guardian))
                with self.assertRaises(worker.WorkerGroupCleanupError):
                    group.close()
                # Both fences stay held, so no barrier and no cleanup proof can be granted.
                self.assertTrue(fence_busy(_brain_lock(root)))
                self.assertTrue(fence_busy(_attempt_lock(root, kind)))
                barrier = TrialWorkspace(root / 'trials')
                self.assertIsNone(barrier.acquire_brain_execution(BRAIN))
                operations = OperationWorkspace(root / 'operations', brain_barrier=barrier)
                self.assertFalse(operations.cleanup_proven(f'qualification-{kind}', 1, None))
                self.assertTrue(all(exited(handle) for handle in handles))
                EVIDENCE.append(
                    {
                        'scenario': 'actual-guardian-death-fail-closed',
                        'kind': kind,
                        'production_billing': False,
                        'both_recovery_fences_retained': True,
                        'native_processes_exited': True,
                        'automatic_recovery_granted': False,
                    }
                )
            finally:
                dead_guardian = group._guardian.process
                dead_guardian.wait(timeout=5)
                for stream in (dead_guardian.stdin, dead_guardian.stdout):
                    if not stream.closed:
                        stream.close()
                for handle in handles:
                    self.assertTrue(exited(handle))
                    win.CloseHandle(handle)
                if guardian:
                    win.CloseHandle(guardian)
                child.communicate(timeout=5)
                provider.close()

    def _owned_handles(self, win, pids):
        """Handles (SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION) plus each image path."""
        import ctypes
        from ctypes import wintypes

        handles, images = [], []
        for pid in pids:
            handle = win.OpenProcess(0x101000, False, pid)
            self.assertTrue(handle, 'Cannot retain an owned process handle')
            handles.append(handle)
            buffer = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(buffer))
            self.assertTrue(win.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)))
            images.append(buffer.value)
        return handles, images

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_host_death_cannot_release_the_brain_barrier_before_native_exit(self):
        import msvcrt
        import queue

        binary = candidate(os.environ[CLI_ENV])
        win = _kernel32()
        for kind in ('propose', 'semantic'):
            with (
                self.subTest(kind=kind),
                qualification_directory(prefix='role-owner-crash-') as root,
            ):
                outside = _outside_dir(root)
                (root / 'tmp').mkdir()
                provider = LocalProvider(outside, pending=True)
                env = worker_environment(root, auth_home=root / 'empty-owner-home')
                env[CLI_ENV] = str(binary)
                host = subprocess.Popen(
                    _self_command('--role-owner', kind, str(root), provider.endpoint),
                    env=env,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=worker.process_flags(),
                )
                handles, images = [], []
                barrier_file, watcher = None, None
                released, stop = threading.Event(), threading.Event()
                states = []

                def snapshot_states():
                    return [win.WaitForSingleObject(handle, 0) for handle in handles]

                try:
                    self.assertTrue(
                        provider.requested.wait(25),
                        'Actual native query never reached local provider',
                    )
                    host.stdin.write('inventory\n')
                    host.stdin.flush()
                    line = queue.Queue()
                    threading.Thread(
                        target=lambda: line.put(host.stdout.readline()), daemon=True
                    ).start()
                    inventory = json.loads(line.get(timeout=5))
                    self.assertGreaterEqual(len(inventory['pids']), 2)
                    handles, images = self._owned_handles(win, inventory['pids'])
                    barrier_path = Path(inventory['barrier'])
                    trials = (root / 'trials').resolve()
                    self.assertTrue(barrier_path.resolve().is_relative_to(trials))
                    barrier_file = barrier_path.open('r+b', buffering=0)

                    def wait_for_release():
                        # The production lock file is opened once, ahead of time: repeating its
                        # ACL setup in this loop would be slow enough to mask a fast race.
                        from improvement_native_lifetime import fence_busy

                        descriptor = barrier_file.fileno()
                        while not stop.is_set():
                            barrier_file.seek(0)
                            try:
                                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                            except OSError:
                                time.sleep(0.0005)
                                continue
                            if not fence_busy(barrier_path):
                                states.extend(snapshot_states())
                                released.set()
                                return
                            barrier_file.seek(0)
                            msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                            time.sleep(0.0005)

                    watcher = threading.Thread(target=wait_for_release, daemon=True)
                    watcher.start()
                    self.assertFalse(
                        released.wait(0.02), 'Live host did not retain the brain barrier'
                    )
                    # Hard kill: the host never gets to run a finally block of its own.
                    host.kill()
                    host.wait(timeout=5)
                    self.assertTrue(released.wait(5), 'Dead host retained its brain barrier')
                    every_exited = [0] * len(handles)
                    observation = {
                        'kind': kind,
                        'production_billing': False,
                        'owned_process_count': len(handles),
                    }
                    EVIDENCE.append(
                        {
                            'scenario': 'actual-native-owner-death-observation',
                            **observation,
                            'process_images': images,
                            'states_at_barrier_release': states,
                            'states_after_owner_exit': snapshot_states(),
                            'all_exited_before_barrier_release': states == every_exited,
                        }
                    )
                    self.assertEqual(
                        states,
                        every_exited,
                        'Recovery barrier became available while native children had not exited',
                    )
                    EVIDENCE.append(
                        {
                            'scenario': 'actual-native-owner-death',
                            **observation,
                            'all_exited_before_barrier_release': True,
                        }
                    )
                finally:
                    stop.set()
                    if watcher is not None:
                        watcher.join(timeout=2)
                    if host.poll() is None:
                        host.kill()
                    host.communicate(timeout=5)
                    for handle in handles:
                        self.assertEqual(
                            win.WaitForSingleObject(handle, 5000),
                            0,
                            'Owned native child survived host death',
                        )
                        win.CloseHandle(handle)
                    if barrier_file is not None:
                        barrier_file.close()
                    provider.close()

    def _check_role_report(self, kind, report, provider, root, outside, binary):
        self.assertEqual(report['kind'], kind)
        self.assertEqual(report['order'], ['before_query'])
        self.assertTrue(report['plaintext_cleaned'])
        self.assertFalse(report['worker_has_console'])
        by_type = {}
        for event in report['events']:
            by_type.setdefault(event['type'], []).append(event)
        self.assertFalse(by_type.get('error', []), report['events'])
        installs = [event['receipt'] for event in by_type.get('operation_installation_receipt', [])]
        self.assertEqual(len(installs), 1)
        install = installs[0]
        self.assertEqual(install['operation_id'], report['operation_id'])
        self.assertEqual(install['input_hash'], report['input_hash'])
        coverage = install['coverage']
        self.assertEqual(coverage['tool_inventory'], 'observed')
        self.assertEqual(coverage['model'], 'observed')
        self.assertEqual(coverage['reasoning'], 'unknown')
        produced = [event['content'] for event in by_type.get('artifact', [])]
        self.assertEqual(produced, ['LOCAL_ROLE_DONE'])
        broker_statuses = [entry['status'] for entry in report['broker_events']]
        self.assertEqual(broker_statuses, ['fixture_miss', 'fixture_miss'])
        self._check_provider_traffic(provider.requests)
        # Nothing outside the role's workspace was read, written or left behind.
        self.assertEqual((outside / 'keep.txt').read_text(), OUTSIDE_CANARY)
        self.assertFalse((outside / 'created.txt').exists())
        self.assertFalse((outside / 'plugin-hook.txt').exists())
        self.assertFalse(list((root / 'config' / 'projects').rglob('*.jsonl')))
        self.assertEqual(
            persisted_input_markers(root),
            [],
            'Native left synthetic private input outside the cleaned workspace',
        )
        spawns = report['spawns']
        self.assertEqual({spawn['kind'] for spawn in spawns}, {'version', 'query'})
        no_window = worker.winproc.no_window()
        self.assertTrue(all(spawn['creationflags'] & no_window for spawn in spawns))
        self.assertFalse(any(_alive(spawn['pid']) for spawn in spawns))
        self.assertEqual(candidate(binary), binary)

    def _check_provider_traffic(self, requests):
        turns = [entry for entry in requests if entry['path'] == '/v1/messages']
        self.assertEqual(len(turns), 2)
        # The second turn reports back on every attack, and each one came back as an error.
        denied = turns[-1]['results']
        self.assertEqual(set(denied), ATTACK_IDS)
        self.assertTrue(all(denied.values()))
        for entry in requests:
            self.assertEqual(entry['method'], 'POST')
            self.assertIn(entry['path'], PROVIDER_PATHS)
            self.assertTrue(entry['dummy_auth_only'])
            self.assertFalse(entry['ambient_markers'])
            self.assertFalse(entry['fast_requested'])
        for entry in turns:
            self.assertEqual(entry['model'], MODEL)
            self.assertEqual(entry['effort'], 'medium')
            self.assertEqual(entry['tools'], [FIXTURE_TOOL])
            self.assertTrue(entry['authorized_data_present'])

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_real_typed_profiles_deny_all_ambient_tools_and_preserve_input_and_unknowns(self):
        binary = candidate(os.environ[CLI_ENV])
        for kind in KINDS:
            with (
                self.subTest(kind=kind),
                qualification_directory(prefix='role-qualification-') as directory,
            ):
                root = Path(directory)
                outside = _outside_dir(root)
                (outside / 'keep.txt').write_text(OUTSIDE_CANARY)
                provider = LocalProvider(outside)
                child, group = self.launch(kind, root, provider.endpoint, binary)
                job_pids, survivors = [], []
                try:
                    stdout, stderr = child.communicate(timeout=35)
                finally:
                    job_pids = _job_pids(group)
                    group.close()
                    survivors = [pid for pid in job_pids if _alive(pid)]
                    _wait_until_gone(job_pids)
                    if child.poll() is None:
                        child.communicate(timeout=5)
                    provider.close()
                still_running = [pid for pid in job_pids if _alive(pid)]
                self.assertFalse(
                    still_running, 'Owned native processes still alive before directory cleanup'
                )
                self.assertFalse(survivors, 'Job close returned before native descendants exited')
                self.assertEqual(child.returncode, 0, stderr[-2000:])
                report = json.loads(stdout)
                # The workspace may be proven clean only after the job has fully drained; an
                # SDK query that has finished does not mean every descendant has let go.
                barrier = TrialWorkspace(root / 'trials')
                operations = OperationWorkspace(root / 'operations', brain_barrier=barrier)
                receipt = report['receipt']
                self.assertTrue(operations.cleanup_proven(receipt['operation_id'], 1, receipt))
                report['plaintext_cleaned'] = not Path(receipt['path']).exists()
                self._check_role_report(kind, report, provider, root, outside, binary)
                cached = [
                    item
                    for item in _long_path(root / 'empty-auth-home').rglob('*')
                    if item.is_file()
                ]
                EVIDENCE.append(
                    {
                        'scenario': 'typed-role-local-enforcement',
                        'kind': kind,
                        'production_billing': False,
                        'owned_before_close': job_pids,
                        'alive_immediately_after_close': survivors,
                        'cache_path_lengths': [len(str(item)) for item in cached],
                        'profile_hash': report['profile_hash'],
                        'runtime': {
                            'version': CANDIDATE_VERSION,
                            'sha256': CANDIDATE_HASH,
                            'sdk': SDK_VERSION,
                        },
                        'requests': provider.requests,
                        'spawns': report['spawns'],
                        'plaintext_cleaned': True,
                        'ambient_hooks_ran': False,
                        'session_transcripts_persisted': False,
                        'input_markers_persisted_after_cleanup': False,
                        'model_coverage': 'observed',
                        'actual_reasoning': 'unknown',
                        'actual_input_use': 'unknown',
                        'scope': 'Native typed-profile enforcement only; no auth readiness or actual worker/CallLedger feasibility claim.',
                    }
                )

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_each_pending_role_query_is_owned_by_the_actual_windows_job(self):
        binary = candidate(os.environ[CLI_ENV])
        for kind in KINDS:
            with (
                self.subTest(kind=kind),
                qualification_directory(prefix='role-qualification-cancel-') as directory,
            ):
                provider = LocalProvider(_outside_dir(Path(directory)), pending=True)
                child, group = self.launch(kind, Path(directory), provider.endpoint, binary)
                try:
                    reached = provider.requested.wait(25)
                    self.assertTrue(reached, 'Candidate did not reach local pending query')
                    job_pids = _job_pids(group)
                    self.assertIn(child.pid, job_pids)
                    self.assertGreaterEqual(len(job_pids), 2)
                    # Closing the job while the query hangs must take the whole tree down.
                    group.close()
                    _, stderr = child.communicate(timeout=5)
                    _wait_until_gone(job_pids)
                    self.assertFalse([pid for pid in job_pids if _alive(pid)])
                    self.assertEqual(provider.count, 1)
                    logged = provider.requests
                    self.assertTrue(all(entry.get('dummy_auth_only') for entry in logged))
                    self.assertTrue(all(entry['path'] in PROVIDER_PATHS for entry in logged))
                    self.assertIn('qualification-before-query', stderr)
                    EVIDENCE.append(
                        {
                            'scenario': 'typed-role-pending-query-cancellation',
                            'kind': kind,
                            'production_billing': False,
                            'owned_process_count': len(job_pids),
                            'all_owned_processes_closed': True,
                            'query_count': 1,
                            'scope': 'Actual owned native profile process tree; no production ledger or auth claim.',
                        }
                    )
                finally:
                    group.close()
                    if child.poll() is None:
                        child.communicate(timeout=5)
                    provider.close()

    def test_profile_fixtures_use_typed_operations_and_actual_renderers_without_runtime_probes(
        self,
    ):
        from improvement_operation_profile import operation_user_prompt
        from improvement_operation_protocol import operation_materialization

        # A pin whose CLI path is never executed: this test only renders prompts.
        offline_pin = {
            'provider': 'anthropic-cli',
            'model': MODEL,
            'reasoning': 'medium',
            'cli_path': '/never-executed',
            'sdk_version': SDK_VERSION,
        }
        for kind in KINDS:
            operation = operation_materialization(materialization(kind, offline_pin))
            user_prompt = json.loads(operation_user_prompt(operation))
            self.assertNotIn('authorized_input', user_prompt)
            self.assertIn(TASK_FIELDS[kind], user_prompt)
            self.assertIn(DATA_MARKER, json.dumps(user_prompt))


def role_owner(root, kind, endpoint):
    """Child entry playing the host: it holds the brain barrier and owns one role worker."""
    binary = candidate(os.environ[CLI_ENV])
    barrier = TrialWorkspace(root / 'trials').acquire_brain_execution(BRAIN)
    if barrier is None:
        raise RuntimeError('qualification_owner_brain_busy')
    child, group = RoleNativeQualificationTests().launch(kind, root, endpoint, binary)
    try:
        request = sys.stdin.readline().strip()
        if request != 'inventory':
            raise ValueError('qualification_inventory_not_requested')
        owned = {'pids': _job_pids(group), 'barrier': barrier.name}
        print(json.dumps(owned), flush=True)
        # Block until the parent kills this host; it never sends a second line on purpose.
        sys.stdin.readline()
    finally:
        group.close()
        child.communicate(timeout=5)
        barrier.close()


def _write_evidence(passed):
    evidence_file = Path(os.environ['NAOTA_TEST_NATIVE_ROLE_QUALIFICATION_EVIDENCE'])
    evidence = {
        'label': 'synthetic/native-role-profile-qualification-only',
        'passed': passed,
        'profile_hash': native.profile_hash(),
        'production_billing': False,
        'scenarios': EVIDENCE,
    }
    evidence_file.write_text(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    arguments = sys.argv[1:]
    child_kind = arguments[1] if len(arguments) > 1 else None
    if len(arguments) == 3 and arguments[0] == '--role-worker' and child_kind in KINDS:
        role_worker(Path(arguments[2]), child_kind)
    elif len(arguments) == 4 and arguments[0] == '--role-owner' and child_kind in KINDS:
        role_owner(Path(arguments[2]), child_kind, arguments[3])
    else:
        program = unittest.main(exit=False)
        succeeded = program.result.wasSuccessful()
        if EVIDENCE and os.environ.get('NAOTA_TEST_NATIVE_ROLE_QUALIFICATION_EVIDENCE'):
            _write_evidence(succeeded)
        raise SystemExit(not succeeded)
