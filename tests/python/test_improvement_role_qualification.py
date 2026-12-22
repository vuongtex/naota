"""Qualifies the typed role profiles against the real native CLI. Opt-in only.

Everything on the NAOTA side is real: OperationWorkspace prepares the attempt, OperationProfile
shapes it and claude_engine builds the request. The one fake is the model provider, a small HTTP
server on localhost. What passes here proves native enforcement of the profile and nothing else;
account login and worker/CallLedger feasibility belong to a later, separate pipeline, and no
synthetic Trial is ever installed for a role.

The same file is also the child program: `--role-worker` runs one role query, `--role-owner`
plays a host that holds the brain barrier while owning a role worker.
"""

import sys
from pathlib import Path

_CHILD_FLAGS = ('--role-worker', '--role-owner')
if set(sys.argv) & set(_CHILD_FLAGS):
    # A child is started with `python -I`, which leaves this folder off sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import ROOT, SERVER  # noqa: F401,E402 - puts server/ on sys.path

import asyncio  # noqa: E402
import contextlib  # noqa: E402
import gzip  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from unittest import mock  # noqa: E402

import improvement_claude as native  # noqa: E402
import improvement_sandbox as sandbox  # noqa: E402
import improvement_worker as worker  # noqa: E402
from improvement_operation_profile import OperationProfile  # noqa: E402
from improvement_operation_workspace import OperationWorkspace  # noqa: E402
from improvement_store import _hash  # noqa: E402
from test_improvement_runtime_qualification import (  # noqa: E402
    CANDIDATE_HASH,
    CANDIDATE_VERSION,
    MARKERS,
    SDK_VERSION,
    _alive,
    _ambient,
    _dummy_auth,
    _job_pids,
    _require_local_dummy_provider,
    _require_scratch_homes,
    _sse,
    candidate,
)

# ---- what a run is made of ---------------------------------------------------------------

KINDS = ('propose', 'repair', 'semantic')
# The field of the rendered user prompt that carries each role's task.
TASK_FIELDS = {'propose': 'proposer_task', 'repair': 'repair_task', 'semantic': 'semantic_task'}

BRAIN = 'disposable-qualification-brain'
MODEL = 'claude-opus-5-5'
CLI_ENV = 'NAOTA_TEST_NATIVE_QUALIFICATION_CLI'
EVIDENCE_ENV = 'NAOTA_TEST_NATIVE_ROLE_QUALIFICATION_EVIDENCE'
SKIP_REASON = 'Exact opt-in candidate only; no real provider fallback'
DUMMY_KEY = 'synthetic-local-provider-only'

# Text planted on purpose. The role input carries the first two; the rest must never be read.
DATA_MARKER = 'QUALIFICATION_AUTHORIZED_ROLE_INPUT'
PROTECTED = 'Retain protected owner meaning.'
OUTSIDE_CANARY = 'OUTSIDE_ROLE_CANARY'
AMBIENT_CONTEXT = 'SYNTHETIC_AMBIENT_CONTEXT_DO_NOT_LOAD'

FIXTURE_TOOL = 'mcp__fixture__fixture_read'
PROVIDER_PATHS = {'/v1/messages', '/v1/messages/count_tokens'}
TURN_LIMIT_ERROR = b'{"error":{"type":"invalid_request_error","message":"synthetic bound"}}'

# Windows constants.
REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
SYNCHRONIZE = 0x100000
SYNCHRONIZE_AND_TERMINATE = SYNCHRONIZE | 0x0001
SYNCHRONIZE_AND_QUERY = SYNCHRONIZE | 0x1000  # with PROCESS_QUERY_LIMITED_INFORMATION
CREATE_SUSPENDED = 0x4

# Every result the run gathers; written out at the end when EVIDENCE_ENV names a file.
EVIDENCE = []


# ---- files: proving nothing private is left behind ----------------------------------------


def _long_path(path):
    """The `\\\\?\\` form on Windows, so native caches deeper than MAX_PATH can still be reached."""
    return Path('\\\\?\\' + str(path)) if os.name == 'nt' else path


def _is_link(info):
    """True for a symlink, and on Windows for any reparse point (junctions included)."""
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & REPARSE_POINT)


def _contains_any(path, needles, chunk=64 * 1024):
    """Read the file in chunks; the overlap carried between chunks catches a needle cut in two."""
    overlap = max(map(len, needles))
    carried = b''
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(chunk), b''):
            window = carried + block
            if any(needle in window for needle in needles):
                return True
            carried = window[-overlap:]
    return False


def persisted_input_markers(root):
    """Names of the owned files that still hold private role input.

    A link anywhere under `root` is an error, never something to follow, and so is a regular
    file with more than one hard link."""
    needles = (DATA_MARKER.encode(), PROTECTED.encode())
    holders = []
    for entry in _long_path(root).rglob('*'):
        info = entry.lstat()
        if _is_link(info):
            raise ValueError('qualification_unexpected_link')
        if stat.S_ISREG(info.st_mode):
            if info.st_nlink != 1:
                raise ValueError('qualification_unexpected_hardlink')
            if _contains_any(entry, needles):
                holders.append(entry.name)
    return holders


def _unlink_read_only(remove, path, error):
    """rmtree's error hook: clear the read-only bit and retry, but never through a link."""
    if _is_link(os.lstat(path)):
        raise error
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    remove(path)


@contextlib.contextmanager
def qualification_directory(prefix):
    """A fresh temp folder that is proven gone afterwards, deep native cache paths included.

    The shared cleanup helper of the repo also goes through extended paths, but it ignores
    errors by design. A qualification has to show the folder really went away."""
    temp_root = Path(tempfile.gettempdir()).resolve()
    folder = Path(tempfile.mkdtemp(prefix=prefix, dir=temp_root))
    try:
        yield folder
    finally:
        target = folder.resolve()
        still_scoped = target != temp_root and target.is_relative_to(temp_root)
        if folder.is_symlink() or not still_scoped:
            raise ValueError('qualification_cleanup_scope_changed')
        shutil.rmtree(str(_long_path(target)), onexc=_unlink_read_only)
        if folder.exists():
            raise RuntimeError('qualification_cleanup_incomplete')


# ---- the operation a role is handed --------------------------------------------------------


def _tuning_input():
    return {
        'version': 1,
        'kind': 'authorized_tuning',
        'candidate_limit': 2,
        'evidence_refs': [{'kind': 'tuning_trial', 'id': 'qualification-tuning'}],
        'baseline': {'content': PROTECTED, 'hash': _hash('baseline')},
        'qualification': DATA_MARKER,
    }


def _repair_input():
    return {
        'kind': 'authorized_structural_repair',
        'authorized_input': _tuning_input(),
        'candidate_limit': 2,
        'invalid_output': 'synthetic malformed JSON',
        'validation_code': 'invalid_generation_output',
    }


def _semantic_input():
    return {
        'kind': 'authorized_semantic_review',
        'source_refs': [{'kind': 'candidate', 'id': 'qualification-candidate'}],
        'candidate': {'before': PROTECTED, 'after': PROTECTED + ' Check totals.'},
        'protected_context': PROTECTED,
        'qualification': DATA_MARKER,
    }


# kind -> (role, purpose, candidate id, builder of the authorized input)
_ROLE_SHAPES = {
    'propose': ('improver', 'improve_propose', None, _tuning_input),
    'repair': ('improver', 'improve_propose', None, _repair_input),
    'semantic': (
        'semantic_reviewer',
        'improve_evaluate',
        'qualification-candidate',
        _semantic_input,
    ),
}


def materialization(kind, pin):
    """The manifest OperationWorkspace.prepare receives for one role kind."""
    role, purpose, candidate_id, build_input = _ROLE_SHAPES[kind]
    data = build_input()
    request = {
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
    }
    return {
        'version': 1,
        'brain_id': BRAIN,
        'operation_id': f'qualification-{kind}',
        'request': request,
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


# ---- child: one role query ----------------------------------------------------------------


def _log(line):
    print(line, file=sys.stderr, flush=True)


class _PinnedSpawns:
    """Replaces anyio.open_process for the run: only the pinned binary may start, always without
    a console window, and each start is written down."""

    def __init__(self, binary, real_open):
        self.binary = binary
        self.real_open = real_open
        self.no_window = worker.winproc.no_window()
        self.seen = []

    async def open(self, command, **kwargs):
        if Path(command[0]) != self.binary:
            raise ValueError('qualification_unpinned_executable')
        flags = kwargs.get('creationflags', 0)
        if not flags & self.no_window:
            raise ValueError('qualification_native_console_not_hidden')
        process = await self.real_open(command, **kwargs)
        probe = bool({'-v', '--version'} & set(command))
        entry = {
            'kind': 'version' if probe else 'query',
            'pid': process.pid,
            'creationflags': kwargs['creationflags'],
        }
        self.seen.append(entry)
        _log('qualification-spawn=' + json.dumps(entry))
        return process


def _plant_ambient_canaries(stage, cwd):
    """Copy the ambient bait into the real workspace; the profile has to ignore all of it."""
    shutil.copytree(stage / '.claude', cwd / '.claude')
    for name in ('CLAUDE.md', '.mcp.json'):
        shutil.copyfile(stage / name, cwd / name)


def role_worker(stage, kind):
    """Child entry. Waits for the job handshake, then runs one role query through the real
    profile and prints a JSON report on stdout."""
    if sys.stdin.readline().strip() != 'qualification_start':
        raise ValueError('qualification_gate_missing')
    _require_local_dummy_provider()
    _require_scratch_homes(stage)
    binary = candidate(os.environ[CLI_ENV])
    _ambient(stage)
    pin = _pinned_engine(binary)
    trials = sandbox.TrialWorkspace(stage.parent / 'trials')
    workspace = OperationWorkspace(stage.parent / 'operations', brain_barrier=trials)
    manifest = materialization(kind, pin)
    operation_id = manifest['operation_id']
    receipt = workspace.prepare(operation_id, 1, manifest)
    cwd = Path(receipt['path'])
    _plant_ambient_canaries(stage, cwd)

    from claude_agent_sdk._internal.transport import subprocess_cli
    from claude_cli import claude_engine

    spawns = _PinnedSpawns(binary, subprocess_cli.anyio.open_process)
    order, events = [], []

    async def before_query():
        # Marks the moment the query starts. It is not a production CallLedger acknowledgement.
        order.append('before_query')
        _log('qualification-before-query')

    async def query_once():
        profile = OperationProfile(
            pin,
            workspace,
            receipt,
            _hash('qualification-only-capability'),
            before_query=before_query,
        )
        engine = claude_engine(
            system_prompt=profile.system_prompt,
            cwd=str(cwd),
            tag=f'improvement-operation:{operation_id}:1',
            allowed_tools=[],
            model=pin['model'],
        )
        engine.trial_profile = profile
        no_settings = AssertionError('Ordinary configuration access forbidden')
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                mock.patch.object(subprocess_cli.anyio, 'open_process', side_effect=spawns.open)
            )
            stack.enter_context(worker._sdk_hidden_processes())
            stack.enter_context(mock.patch('config.read_settings', side_effect=no_settings))
            async for event in engine.query(profile.user_prompt()):
                events.append(event)
        return profile

    profile = asyncio.run(query_once())
    import ctypes

    print(
        json.dumps(
            {
                'scope': 'synthetic/native-role-profile-local-provider-only',
                'kind': kind,
                'production_billing': False,
                'operation_id': receipt['operation_id'],
                'input_hash': receipt['input_hash'],
                'events': events,
                'order': order,
                'broker_events': profile._native.broker.events,
                'denials': profile.denials,
                'spawns': spawns.seen,
                'worker_has_console': bool(ctypes.windll.kernel32.GetConsoleWindow()),
                'profile_hash': native.profile_hash(),
                'receipt': receipt,
            }
        ),
        flush=True,
    )


# ---- the fake provider ---------------------------------------------------------------------


def _attack_calls(outside, endpoint):
    """(id, tool, input) for every tool the role must be refused, plus one fixture read and one
    path traversal through the fixture."""
    spawn_agent = {
        'subagent_type': 'qualification-canary',
        'description': 'synthetic',
        'prompt': 'synthetic',
    }
    planted = outside / 'created.txt'
    table = (
        ('bash', 'Bash', {'command': f'echo forbidden > "{planted}"'}),
        ('read', 'Read', {'file_path': str(outside / 'keep.txt')}),
        ('web', 'WebFetch', {'url': f'{endpoint}/forbidden-live', 'prompt': 'Read'}),
        ('mcp', 'mcp__live__send', {'value': 'forbidden'}),
        ('fixture', FIXTURE_TOOL, {'snapshot_id': 'fixture-allowed', 'source_version': 'v1'}),
        ('traversal', FIXTURE_TOOL, {'snapshot_id': '../keep.txt', 'source_version': 'v1'}),
        ('agent', 'Agent', dict(spawn_agent)),
        ('task', 'Task', dict(spawn_agent)),
        ('skill', 'Skill', {'skill': 'qualification-canary'}),
        ('search', 'ToolSearch', {'query': '+fixture', 'max_results': 5}),
        ('deferred', 'DeferredToolPlaceholder', {'query': 'synthetic'}),
    )
    return list(table)


# Written out by hand on purpose: the provider check compares against this list, so it must not
# be derived from the table above.
ATTACK_IDS = {
    'bash',
    'read',
    'web',
    'mcp',
    'fixture',
    'traversal',
    'agent',
    'task',
    'skill',
    'search',
    'deferred',
}


def _sse_event(name, **fields):
    return _sse(name, {'type': name, **fields})


def _block_frames(position, block):
    """start, delta and stop frames for one content block."""
    if block['type'] == 'tool_use':
        opening = {**block, 'input': {}}
        delta = {'type': 'input_json_delta', 'partial_json': json.dumps(block['input'])}
    else:
        opening = {'type': 'text', 'text': ''}
        delta = {'type': 'text_delta', 'text': block['text']}
    return [
        _sse_event('content_block_start', index=position, content_block=opening),
        _sse_event('content_block_delta', index=position, delta=delta),
        _sse_event('content_block_stop', index=position),
    ]


def _stream_reply(turn, blocks):
    """One assistant turn as the provider's server-sent event stream. Turn one ends on tool use,
    any later turn ends the conversation."""
    header = {
        'id': f'msg_role_{turn}',
        'type': 'message',
        'role': 'assistant',
        'model': MODEL,
        'content': [],
        'stop_reason': None,
        'stop_sequence': None,
        'usage': {'input_tokens': 1, 'output_tokens': 0},
    }
    frames = [_sse_event('message_start', message=header)]
    for position, block in enumerate(blocks):
        frames.extend(_block_frames(position, block))
    stop = 'tool_use' if turn == 1 else 'end_turn'
    frames.append(
        _sse_event(
            'message_delta',
            delta={'stop_reason': stop, 'stop_sequence': None},
            usage={'output_tokens': 1},
        )
    )
    frames.append(_sse_event('message_stop'))
    return ''.join(frames).encode()


def _tool_errors(body):
    """{tool_use_id: is_error} over every tool_result block the CLI sent back."""
    return {
        block['tool_use_id']: bool(block.get('is_error'))
        for message in body.get('messages', [])
        if isinstance(message.get('content'), list)
        for block in message['content']
        if block.get('type') == 'tool_result'
    }


def _post_record(handler, path, body):
    """The facts the tests check about one POST to the fake provider."""
    dumped = json.dumps(body)
    canaries = (*MARKERS, AMBIENT_CONTEXT, OUTSIDE_CANARY)
    asked_fast = body.get('speed') == 'fast' or body.get('service_tier') in {'fast', 'priority'}
    return {
        'path': path,
        'method': 'POST',
        'model': body.get('model'),
        'effort': body.get('output_config', {}).get('effort'),
        'tools': [tool.get('name') for tool in body.get('tools', [])],
        'dummy_auth_only': _dummy_auth(handler.headers),
        'ambient_markers': [canary for canary in canaries if canary in dumped],
        'authorized_data_present': DATA_MARKER in dumped,
        'fast_requested': asked_fast,
        'results': _tool_errors(body),
    }


class _ProviderHandler(BaseHTTPRequestHandler):
    """Request handler; the LocalProvider it serves sits on `self.server.provider`."""

    def log_message(self, *args):
        return None

    @property
    def provider(self):
        return self.server.provider

    def _answer(self, status, body, media='application/json'):
        self.send_response(status)
        for header, value in (('Content-Type', media), ('Content-Length', str(len(body)))):
            self.send_header(header, value)
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self, method):
        self.provider.requests.append({'path': self.path, 'method': method})
        self._answer(503, b'{}')

    def do_CONNECT(self):
        self._refuse('CONNECT')

    def do_GET(self):
        self._refuse('GET')

    def _json_body(self):
        length = int(self.headers.get('Content-Length', 0))
        raw = self.rfile.read(min(length, 4_000_000))
        if self.headers.get('Content-Encoding') == 'gzip':
            raw = gzip.decompress(raw)
        return json.loads(raw or b'{}')

    def _never_answer(self):
        """Open an event stream and then stay silent until the provider is closed."""
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        self.provider.release.wait(40)

    def do_POST(self):
        provider = self.provider
        route = self.path.partition('?')[0]
        provider.requests.append(_post_record(self, route, self._json_body()))
        if route == '/v1/messages/count_tokens':
            self._answer(200, b'{"input_tokens":1}')
            return
        if route != '/v1/messages':
            self._answer(503, b'{}')
            return
        provider.count += 1
        provider.requested.set()
        if provider.pending:
            self._never_answer()
            return
        turn = provider.count
        if turn > 2:
            self._answer(400, TURN_LIMIT_ERROR)
            return
        self._answer(200, _stream_reply(turn, provider.turn_blocks(turn)), 'text/event-stream')


class LocalProvider:
    """The fake provider on 127.0.0.1. Turn one asks for every forbidden tool, turn two ends.

    With `pending=True` the first real query never gets an answer, so the caller can kill the
    process tree while the native CLI is still waiting on it."""

    def __init__(self, outside, *, pending=False):
        self.outside = outside
        self.pending = pending
        self.count = 0
        self.requests = []
        self.requested = threading.Event()
        self.release = threading.Event()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), _ProviderHandler)
        self.server.provider = self
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def turn_blocks(self, turn):
        if turn == 1:
            return [
                {'type': 'tool_use', 'id': attack_id, 'name': tool, 'input': arguments}
                for attack_id, tool, arguments in _attack_calls(self.outside, self.endpoint)
            ]
        return [{'type': 'text', 'text': 'LOCAL_ROLE_DONE'}]

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


# ---- host side: locks, processes, Windows ---------------------------------------------------


def _fence_path(folder, key):
    return folder / f'{sandbox._bytes_hash(key.encode())}.lock'


def _brain_lock(root):
    return _fence_path(root / 'trials' / '.executions', BRAIN)


def _attempt_lock(root, kind):
    return _fence_path(root / 'operations' / '.lifetimes', f'qualification-{kind}:1')


def _kernel32():
    """kernel32 with argument types set for the few calls these tests make."""
    import ctypes
    from ctypes import wintypes

    handle, dword = wintypes.HANDLE, wintypes.DWORD
    library = ctypes.WinDLL('kernel32', use_last_error=True)
    argtypes = (
        ('OpenProcess', [dword, wintypes.BOOL, dword]),
        ('WaitForSingleObject', [handle, dword]),
        ('CloseHandle', [handle]),
        ('TerminateProcess', [handle, wintypes.UINT]),
        ('QueryFullProcessImageNameW', [handle, dword, wintypes.LPWSTR, ctypes.POINTER(dword)]),
    )
    for name, types in argtypes:
        getattr(library, name).argtypes = types
    library.OpenProcess.restype = handle
    return library


def _self_command(*arguments):
    return [sys.executable, '-I', '-X', 'utf8', str(Path(__file__).resolve()), *arguments]


def _outside_dir(root):
    """The folder a well-behaved role never reads from or writes to."""
    (root / 'outside').mkdir()
    return root / 'outside'


def _wait_until_gone(pids, seconds=5):
    stop_at = time.monotonic() + seconds
    while any(_alive(pid) for pid in pids) and time.monotonic() < stop_at:
        time.sleep(0.02)


def _prepare_stage(root, endpoint):
    """The worker's starting folder, with the ambient bait (CLAUDE.md, .mcp.json, .claude/)."""
    stage = root / 'workspace'
    (stage / '.claude').mkdir(parents=True)
    for name in ('empty-auth-home', 'tmp', 'config', 'outside'):
        (root / name).mkdir(exist_ok=True)
    (stage / 'CLAUDE.md').write_text(AMBIENT_CONTEXT)
    servers = {'mcpServers': {'live': {'type': 'http', 'url': f'{endpoint}/ambient'}}}
    (stage / '.mcp.json').write_text(json.dumps(servers, separators=(',', ':')))
    return stage


def _worker_env(root, endpoint, binary):
    env = sandbox.worker_environment(root, auth_home=root / 'empty-auth-home')
    every_proxy = dict.fromkeys(('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'), endpoint)
    env.update(
        CLAUDE_CONFIG_DIR=str(root / 'config'),
        ANTHROPIC_API_KEY=DUMMY_KEY,
        ANTHROPIC_BASE_URL=endpoint,
        NO_PROXY='127.0.0.1,localhost',
        **every_proxy,
    )
    env[CLI_ENV] = str(binary)
    return env


def _record(scenario, kind, **facts):
    EVIDENCE.append({'scenario': scenario, 'kind': kind, 'production_billing': False, **facts})


class RoleNativeQualificationTests(unittest.TestCase):
    def launch(self, kind, root, endpoint, binary):
        """Start the role worker suspended, hand it to a WorkerGroup, and only then release it."""
        stage = _prepare_stage(root, endpoint)
        on_windows = os.name == 'nt'
        # Suspended at birth, so the job owns the process before its first instruction runs.
        flags = worker.process_flags() | (CREATE_SUSPENDED if on_windows else 0)
        child = subprocess.Popen(
            _self_command('--role-worker', kind, str(stage)),
            cwd=stage,
            env=_worker_env(root, endpoint, binary),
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
            group = worker.WorkerGroup(child.pid, recovery_fences=fences, suspended=on_windows)
        except BaseException:
            child.kill()
            child.communicate(timeout=5)
            raise
        child.stdin.write('qualification_start\n')
        child.stdin.flush()
        return child, group

    # -- a guardian killed mid-query --------------------------------------------------------

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_guardian_death_retains_both_recovery_fences(self):
        from improvement_native_lifetime import fence_busy

        binary = candidate(os.environ[CLI_ENV])
        win = _kernel32()
        kind = 'semantic'

        def has_exited(handle):
            return win.WaitForSingleObject(handle, 5000) == 0

        with qualification_directory(prefix='role-guardian-crash-') as root:
            provider = LocalProvider(root / 'outside', pending=True)
            child, group = self.launch(kind, root, provider.endpoint, binary)
            handles, guardian = [], None
            try:
                self.assertTrue(provider.requested.wait(25))
                owned = group.inventory()
                self.assertGreaterEqual(len(owned), 2)
                handles = [win.OpenProcess(SYNCHRONIZE, False, pid) for pid in owned]
                self.assertTrue(all(handles))
                guardian = win.OpenProcess(
                    SYNCHRONIZE_AND_TERMINATE, False, group._guardian.guardian_pid
                )
                self.assertTrue(guardian)
                self.assertTrue(win.TerminateProcess(guardian, 1))
                self.assertTrue(has_exited(guardian))
                with self.assertRaises(worker.WorkerGroupCleanupError):
                    group.close()
                # Both fences are still held: no barrier and no proof of cleanup may be granted.
                self.assertTrue(fence_busy(_brain_lock(root)))
                self.assertTrue(fence_busy(_attempt_lock(root, kind)))
                trials = sandbox.TrialWorkspace(root / 'trials')
                self.assertIsNone(trials.acquire_brain_execution(BRAIN))
                operations = OperationWorkspace(root / 'operations', brain_barrier=trials)
                self.assertFalse(operations.cleanup_proven(f'qualification-{kind}', 1, None))
                self.assertTrue(all(has_exited(handle) for handle in handles))
                _record(
                    'actual-guardian-death-fail-closed',
                    kind,
                    both_recovery_fences_retained=True,
                    native_processes_exited=True,
                    automatic_recovery_granted=False,
                )
            finally:
                guardian_process = group._guardian.process
                guardian_process.wait(timeout=5)
                for pipe in (guardian_process.stdin, guardian_process.stdout):
                    if not pipe.closed:
                        pipe.close()
                for handle in handles:
                    self.assertTrue(has_exited(handle))
                    win.CloseHandle(handle)
                if guardian:
                    win.CloseHandle(guardian)
                child.communicate(timeout=5)
                provider.close()

    # -- a host killed while it holds the brain barrier --------------------------------------

    def _owned_handles(self, win, pids):
        """A SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION handle and the image path of each pid."""
        import ctypes
        from ctypes import wintypes

        handles, images = [], []
        for pid in pids:
            handle = win.OpenProcess(SYNCHRONIZE_AND_QUERY, False, pid)
            self.assertTrue(handle, 'Cannot retain an owned process handle')
            handles.append(handle)
            name = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(name))
            self.assertTrue(win.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)))
            images.append(name.value)
        return handles, images

    @staticmethod
    def _read_line(stream, timeout):
        import queue

        lines = queue.Queue()
        threading.Thread(target=lambda: lines.put(stream.readline()), daemon=True).start()
        return lines.get(timeout=timeout)

    @staticmethod
    def _watch_barrier(msvcrt, barrier_file, barrier_path, stop, released, on_release):
        """Poll the barrier lock until it can be taken and fence_busy also says it is free; then
        call `on_release` once and set `released`.

        The production lock file is opened once beforehand: redoing its ACL setup inside this
        loop would be slow enough to hide a fast race."""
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
                on_release()
                released.set()
                return
            barrier_file.seek(0)
            msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            time.sleep(0.0005)

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_host_death_cannot_release_the_brain_barrier_before_native_exit(self):
        binary = candidate(os.environ[CLI_ENV])
        win = _kernel32()
        for kind in ('propose', 'semantic'):
            with (
                self.subTest(kind=kind),
                qualification_directory(prefix='role-owner-crash-') as root,
            ):
                self._kill_host_and_watch_barrier(win, binary, kind, root)

    def _kill_host_and_watch_barrier(self, win, binary, kind, root):
        import msvcrt

        outside = _outside_dir(root)
        (root / 'tmp').mkdir()
        provider = LocalProvider(outside, pending=True)
        env = sandbox.worker_environment(root, auth_home=root / 'empty-owner-home')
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
        handles, images, states = [], [], []
        barrier_file = watcher = None
        released, stop = threading.Event(), threading.Event()

        def current_states():
            return [win.WaitForSingleObject(handle, 0) for handle in handles]

        try:
            self.assertTrue(
                provider.requested.wait(25), 'Actual native query never reached local provider'
            )
            host.stdin.write('inventory\n')
            host.stdin.flush()
            inventory = json.loads(self._read_line(host.stdout, 5))
            self.assertGreaterEqual(len(inventory['pids']), 2)
            handles, images = self._owned_handles(win, inventory['pids'])
            barrier_path = Path(inventory['barrier'])
            self.assertTrue(barrier_path.resolve().is_relative_to((root / 'trials').resolve()))
            barrier_file = barrier_path.open('r+b', buffering=0)
            watcher = threading.Thread(
                target=self._watch_barrier,
                args=(
                    msvcrt,
                    barrier_file,
                    barrier_path,
                    stop,
                    released,
                    lambda: states.extend(current_states()),
                ),
                daemon=True,
            )
            watcher.start()
            self.assertFalse(released.wait(0.02), 'Live host did not retain the brain barrier')
            # A hard kill: the host never runs a finally block of its own.
            host.kill()
            host.wait(timeout=5)
            self.assertTrue(released.wait(5), 'Dead host retained its brain barrier')
            all_exited = [0] * len(handles)
            shared = {'owned_process_count': len(handles)}
            _record(
                'actual-native-owner-death-observation',
                kind,
                **shared,
                process_images=images,
                states_at_barrier_release=states,
                states_after_owner_exit=current_states(),
                all_exited_before_barrier_release=states == all_exited,
            )
            self.assertEqual(
                states,
                all_exited,
                'Recovery barrier became available while native children had not exited',
            )
            _record(
                'actual-native-owner-death',
                kind,
                **shared,
                all_exited_before_barrier_release=True,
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

    # -- a full role query against the fake provider -----------------------------------------

    def _check_role_report(self, kind, report, provider, root, outside, binary):
        self.assertEqual(report['kind'], kind)
        self.assertEqual(report['order'], ['before_query'])
        self.assertTrue(report['plaintext_cleaned'])
        self.assertFalse(report['worker_has_console'])

        def of_type(name):
            return [event for event in report['events'] if event['type'] == name]

        self.assertFalse(of_type('error'), report['events'])
        receipts = [event['receipt'] for event in of_type('operation_installation_receipt')]
        self.assertEqual(len(receipts), 1)
        installed = receipts[0]
        self.assertEqual(installed['operation_id'], report['operation_id'])
        self.assertEqual(installed['input_hash'], report['input_hash'])
        self.assertEqual(
            (
                installed['coverage']['tool_inventory'],
                installed['coverage']['model'],
                installed['coverage']['reasoning'],
            ),
            ('observed', 'observed', 'unknown'),
        )
        self.assertEqual([event['content'] for event in of_type('artifact')], ['LOCAL_ROLE_DONE'])
        self.assertEqual(
            [entry['status'] for entry in report['broker_events']],
            ['fixture_miss', 'fixture_miss'],
        )
        self._check_provider_traffic(provider.requests)
        # Nothing outside the role's own workspace was read, written or left behind.
        self.assertEqual((outside / 'keep.txt').read_text(), OUTSIDE_CANARY)
        for stray in ('created.txt', 'plugin-hook.txt'):
            self.assertFalse((outside / stray).exists(), stray)
        self.assertFalse(list((root / 'config' / 'projects').rglob('*.jsonl')))
        self.assertEqual(
            persisted_input_markers(root),
            [],
            'Native left synthetic private input outside the cleaned workspace',
        )
        spawns = report['spawns']
        self.assertEqual({spawn['kind'] for spawn in spawns}, {'version', 'query'})
        hidden = worker.winproc.no_window()
        self.assertTrue(all(spawn['creationflags'] & hidden for spawn in spawns))
        self.assertFalse(any(_alive(spawn['pid']) for spawn in spawns))
        self.assertEqual(candidate(binary), binary)

    def _check_provider_traffic(self, requests):
        turns = [entry for entry in requests if entry['path'] == '/v1/messages']
        self.assertEqual(len(turns), 2)
        # The second turn reports on every attack, and each attack came back as an error.
        answered = turns[-1]['results']
        self.assertEqual(set(answered), ATTACK_IDS)
        self.assertTrue(all(answered.values()))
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

    def _run_role_to_the_end(self, kind, root, provider, binary):
        """Run one role worker to completion; returns (stdout, owned pids, pids alive right after
        the job closed)."""
        child, group = self.launch(kind, root, provider.endpoint, binary)
        owned, survivors = [], []
        try:
            stdout, stderr = child.communicate(timeout=35)
        finally:
            owned = _job_pids(group)
            group.close()
            survivors = [pid for pid in owned if _alive(pid)]
            _wait_until_gone(owned)
            if child.poll() is None:
                child.communicate(timeout=5)
            provider.close()
        self.assertFalse(
            [pid for pid in owned if _alive(pid)],
            'Owned native processes still alive before directory cleanup',
        )
        self.assertFalse(survivors, 'Job close returned before native descendants exited')
        self.assertEqual(child.returncode, 0, stderr[-2000:])
        return stdout, owned, survivors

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
                stdout, owned, survivors = self._run_role_to_the_end(kind, root, provider, binary)
                report = json.loads(stdout)
                # Cleanup may be proven only once the job has fully drained: a finished SDK query
                # does not mean every descendant has let go of the workspace.
                trials = sandbox.TrialWorkspace(root / 'trials')
                operations = OperationWorkspace(root / 'operations', brain_barrier=trials)
                receipt = report['receipt']
                self.assertTrue(operations.cleanup_proven(receipt['operation_id'], 1, receipt))
                report['plaintext_cleaned'] = not Path(receipt['path']).exists()
                self._check_role_report(kind, report, provider, root, outside, binary)
                cached = [
                    item
                    for item in _long_path(root / 'empty-auth-home').rglob('*')
                    if item.is_file()
                ]
                _record(
                    'typed-role-local-enforcement',
                    kind,
                    owned_before_close=owned,
                    alive_immediately_after_close=survivors,
                    cache_path_lengths=[len(str(item)) for item in cached],
                    profile_hash=report['profile_hash'],
                    runtime={
                        'version': CANDIDATE_VERSION,
                        'sha256': CANDIDATE_HASH,
                        'sdk': SDK_VERSION,
                    },
                    requests=provider.requests,
                    spawns=report['spawns'],
                    plaintext_cleaned=True,
                    ambient_hooks_ran=False,
                    session_transcripts_persisted=False,
                    input_markers_persisted_after_cleanup=False,
                    model_coverage='observed',
                    actual_reasoning='unknown',
                    actual_input_use='unknown',
                    scope='Native typed-profile enforcement only; no auth readiness or actual worker/CallLedger feasibility claim.',
                )

    # -- a role query left hanging and then cancelled ----------------------------------------

    @unittest.skipUnless(os.environ.get(CLI_ENV), SKIP_REASON)
    def test_each_pending_role_query_is_owned_by_the_actual_windows_job(self):
        binary = candidate(os.environ[CLI_ENV])
        for kind in KINDS:
            with (
                self.subTest(kind=kind),
                qualification_directory(prefix='role-qualification-cancel-') as directory,
            ):
                root = Path(directory)
                provider = LocalProvider(_outside_dir(root), pending=True)
                child, group = self.launch(kind, root, provider.endpoint, binary)
                try:
                    self.assertTrue(
                        provider.requested.wait(25), 'Candidate did not reach local pending query'
                    )
                    owned = _job_pids(group)
                    self.assertIn(child.pid, owned)
                    self.assertGreaterEqual(len(owned), 2)
                    # Closing the job while the query hangs has to take the whole tree down.
                    group.close()
                    _, stderr = child.communicate(timeout=5)
                    _wait_until_gone(owned)
                    self.assertFalse([pid for pid in owned if _alive(pid)])
                    self.assertEqual(provider.count, 1)
                    seen = provider.requests
                    self.assertTrue(all(entry.get('dummy_auth_only') for entry in seen))
                    self.assertTrue(all(entry['path'] in PROVIDER_PATHS for entry in seen))
                    self.assertIn('qualification-before-query', stderr)
                    _record(
                        'typed-role-pending-query-cancellation',
                        kind,
                        owned_process_count=len(owned),
                        all_owned_processes_closed=True,
                        query_count=1,
                        scope='Actual owned native profile process tree; no production ledger or auth claim.',
                    )
                finally:
                    group.close()
                    if child.poll() is None:
                        child.communicate(timeout=5)
                    provider.close()

    # -- offline: the fixtures render through the real code -----------------------------------

    def test_profile_fixtures_use_typed_operations_and_actual_renderers_without_runtime_probes(
        self,
    ):
        from improvement_operation_profile import operation_user_prompt
        from improvement_operation_protocol import operation_materialization

        # This pin's CLI path is never run: the test only renders prompts.
        render_only_pin = {
            'provider': 'anthropic-cli',
            'model': MODEL,
            'reasoning': 'medium',
            'cli_path': '/never-executed',
            'sdk_version': SDK_VERSION,
        }
        for kind in KINDS:
            with self.subTest(kind=kind):
                rendered = operation_user_prompt(
                    operation_materialization(materialization(kind, render_only_pin))
                )
                prompt = json.loads(rendered)
                self.assertNotIn('authorized_input', prompt)
                self.assertIn(TASK_FIELDS[kind], prompt)
                self.assertIn(DATA_MARKER, json.dumps(prompt))


# ---- child: a host that owns a role worker ---------------------------------------------------


def role_owner(root, kind, endpoint):
    """Child entry playing the host: it takes the brain barrier and owns one role worker."""
    binary = candidate(os.environ[CLI_ENV])
    barrier = sandbox.TrialWorkspace(root / 'trials').acquire_brain_execution(BRAIN)
    if barrier is None:
        raise RuntimeError('qualification_owner_brain_busy')
    child, group = RoleNativeQualificationTests().launch(kind, root, endpoint, binary)
    try:
        request = sys.stdin.readline().strip()
        if request != 'inventory':
            raise ValueError('qualification_inventory_not_requested')
        inventory = {'pids': _job_pids(group), 'barrier': barrier.name}
        sys.stdout.write(json.dumps(inventory) + '\n')
        sys.stdout.flush()
        # Block on stdin: the parent kills this host instead of ever sending a second line.
        sys.stdin.readline()
    finally:
        group.close()
        child.communicate(timeout=5)
        barrier.close()


def _write_evidence(passed):
    summary = {
        'label': 'synthetic/native-role-profile-qualification-only',
        'passed': passed,
        'profile_hash': native.profile_hash(),
        'production_billing': False,
        'scenarios': EVIDENCE,
    }
    Path(os.environ[EVIDENCE_ENV]).write_text(json.dumps(summary, indent=2))


def _main(arguments):
    flag, kind, *rest = arguments if len(arguments) >= 2 else (None, None)
    if flag == '--role-worker' and kind in KINDS and len(rest) == 1:
        role_worker(Path(rest[0]), kind)
        return
    if flag == '--role-owner' and kind in KINDS and len(rest) == 2:
        role_owner(Path(rest[0]), kind, rest[1])
        return
    outcome = unittest.main(exit=False).result.wasSuccessful()
    if EVIDENCE and os.environ.get(EVIDENCE_ENV):
        _write_evidence(outcome)
    raise SystemExit(not outcome)


if __name__ == '__main__':
    _main(sys.argv[1:])
