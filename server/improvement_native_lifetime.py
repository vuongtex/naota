"""Who cleans up a Windows native worker when the host that asked for it dies.

A separate supervisor process owns the worker's job object. When its host goes away (EOF on
stdin) the supervisor ends the job, and the on-disk fence files are removed only after the
processes are really gone. If the supervisor itself crashes, the fences stay: recovery must stay
blocked instead of assuming everything has stopped. The supervisor never receives model input,
account settings or credentials.
"""

import asyncio
import base64
import contextlib
import hashlib
import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import time
import types
import uuid
from pathlib import Path


def fence_directory(lock_path):
    return Path(f'{lock_path}.native')


def _vet_ancestry(folder):
    """Refuse a fence folder whose parents are not what the host authenticated; returns it."""
    import improvement_blobs

    improvement_blobs.check_ancestry(folder)
    return folder


def fence_busy(lock_path):
    """Whether a supervisor still keeps a fence file beside `lock_path`."""
    folder = _vet_ancestry(fence_directory(lock_path))
    return folder.exists() and any(True for _ in folder.iterdir())


# ---- Legacy supervisor (v1): one worker, line protocol over stdio ------------------------------

_LEGACY_FIELDS = frozenset(('pid', 'locks', 'suspended'))


def _ready_pid(line):
    reply = json.loads(line)
    well_formed = (
        type(reply) is dict
        and set(reply) == {'type', 'pid'}
        and reply['type'] == 'ready'
        and type(reply['pid']) is int
        and reply['pid'] > 0
    )
    _valid(well_formed, 'native_lifetime_ready_invalid')
    return reply['pid']


class NativeLifetime:
    """The host's end of a legacy (v1) supervisor that owns the job of worker `pid`."""

    def __init__(self, pid, fences, *, suspended=False):
        from improvement_sandbox import worker_environment
        import winproc

        locks = [str(Path(item).absolute()) for item in fences]
        _valid(len(set(locks)) == len(locks) == 2, 'native_lifetime_fences_invalid')
        # One request/answer exchange at a time over the supervisor's pipes.
        self._lock = threading.Lock()
        here = Path(__file__).resolve()
        self.process = subprocess.Popen(
            [sys.executable, '-I', '-X', 'utf8', str(here)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=here.parent,
            env=worker_environment(Path(locks[0]).parent),
            creationflags=winproc.no_window(),
        )
        request = json.dumps({'pid': pid, 'locks': locks, 'suspended': suspended})
        try:
            self._send_line(request.encode())
            self.guardian_pid = _ready_pid(self.process.stdout.readline(1024))
        except BaseException:
            # Without the "ready" line nothing proves the job changed hands: stop the child.
            child = self.process
            child.stdin.close()
            child.wait()
            child.stdout.close()
            raise OSError('native_lifetime_start_unproven') from None

    def _send_line(self, data):
        sink = self.process.stdin
        sink.write(data + b'\n')
        sink.flush()

    def inventory(self):
        """The PIDs the supervisor currently sees in the worker's job."""
        with self._lock:
            self._send_line(b'inventory')
            pids = json.loads(self.process.stdout.readline(128 * 1024))
            if type(pids) is not list or not all(type(p) is int and p > 0 for p in pids):
                raise OSError('native_lifetime_inventory_unproven')
            return pids

    def close(self):
        """Close the supervisor's input (it then ends the job) and wait for its confirmation.

        The supervisor's output is closed only after a confirmed close, so an output pipe that is
        already closed means an earlier call finished the job.
        """
        from improvement_worker import WorkerGroupCleanupError

        with self._lock:
            child = self.process
            if child.stdout.closed:
                return
            if not child.stdin.closed:
                child.stdin.close()
            answer = child.stdout.readline(1024), child.wait()
            if answer != (b'closed\n', 0):
                raise WorkerGroupCleanupError('native_lifetime_cleanup_unproven')
            child.stdout.close()


def _legacy_request_ok(packet):
    return (
        type(packet) is dict
        and set(packet) == _LEGACY_FIELDS
        and type(packet['suspended']) is bool
        and type(packet['pid']) is int
        and packet['pid'] > 0
        and type(packet['locks']) is list
        and len(packet['locks']) == 2
    )


def _write_fence(folder, name):
    """Create one fence file and push it to disk before the worker may run."""
    fence = folder / name
    with fence.open('xb') as handle:
        handle.write(b'native-cleanup-unproven\n')
        handle.flush()
        os.fsync(handle.fileno())
    return fence


def _close_until_proven(group, cleanup_error):
    """Retry group.close() until it succeeds: a fence may only go once nothing can still run."""
    while True:
        try:
            group.close()
        except cleanup_error:
            time.sleep(0.05)
        else:
            return


def supervise(packet=None):
    """Main loop of the legacy supervisor child (started through `guardian_main`)."""
    from improvement_worker import WorkerGroup, WorkerGroupCleanupError
    from improvement_sandbox import _private_directory

    request = json.loads(sys.stdin.buffer.readline(32768)) if packet is None else packet
    _valid(_legacy_request_ok(request), 'native_lifetime_request_invalid')
    locks = [Path(item) for item in request['locks']]
    lock_files = all(lock.is_absolute() and lock.suffix == '.lock' for lock in locks)
    _valid(len(set(locks)) == 2 and lock_files, 'native_lifetime_fences_invalid')
    shared_name = f'{uuid.uuid4().hex}.fence'
    written = []
    group = WorkerGroup(request['pid'])
    try:
        for lock in locks:
            folder = _vet_ancestry(fence_directory(lock))
            _private_directory(folder)
            written.append(_write_fence(folder, shared_name))
        if request['suspended']:
            group._resume_initial_thread()
        # The host keeps the worker's input closed until it reads this line.
        emit(json.dumps({'type': 'ready', 'pid': os.getpid()}))
        for command in sys.stdin.buffer:
            _valid(command == b'inventory\n', 'native_lifetime_control_invalid')
            emit(json.dumps(group.inventory()))
    finally:
        _close_until_proven(group, WorkerGroupCleanupError)
        for fence in written:
            fence.unlink()  # a failure here leaves the fence, so recovery stays blocked
    emit('closed')


def emit(value):
    """Write one ASCII line to the host and flush it at once."""
    stream = sys.stdout.buffer
    stream.write(f'{value}\n'.encode('ascii'))
    stream.flush()


# ---- Guardian v2 -------------------------------------------------------------------------------
# Not reachable from the legacy entry point above. A qualified host has to authenticate this
# source together with the whole fixed policy; any earlier qualification of an older copy of this
# file no longer applies once it changes.
_V2_RETAINED = set()
_PURPOSE_ORDER = ('adapter_version', 'auth_status', 'sdk_version', 'query')

# Win32 values used below.
_KILL_ON_JOB_CLOSE = 0x2000
_INFO_BASIC_ACCOUNTING = 1
_INFO_PROCESS_ID_LIST = 3
_INFO_COMPLETION_PORT = 7
_INFO_EXTENDED_LIMITS = 9
_WAIT_TIMEOUT = 258
_ERROR_INVALID_PARAMETER = 87
_QUERY_LIMITED_AND_SYNCHRONIZE = 0x101000
_THREAD_QUERY_LIMITED = 0x0800
_DUPLICATE_SAME_ACCESS = 2
_JOB_EXIT_CODE = 74
_MSG_NEW_PROCESS = 6
_MAX_JOB_PROCESSES = 4096
_GENERIC_WRITE = 0x40000000
_GENERIC_READ = 0x80000000
# Debug events and continue statuses.
_EV_EXCEPTION, _EV_CREATE_PROCESS, _EV_EXIT_PROCESS, _EV_LOAD_DLL = 1, 3, 5, 6
_BREAK_CODES = (0x80000003, 0x80000004)  # breakpoint, single step
_DBG_CONTINUE = 0x00010002
_DBG_EXCEPTION_NOT_HANDLED = 0x80010001
_POLL = 0.003


class GuardianV2Error(OSError):
    """A refusal with a fixed code only: never peer data, private input or native error text."""


class GuardianV2CleanupError(GuardianV2Error):
    """Teardown could not be shown complete; `owner` is the guardian left unsettled."""

    def __init__(self, owner):
        self.owner = owner
        super().__init__('guardian_v2_cleanup_unproven')


class _GuardianCloseRejected(OSError):
    """CloseHandle really returned FALSE, so the handle is still ours."""


def _must(condition, code):
    """Refuse with GuardianV2Error(code) unless `condition` holds."""
    if not condition:
        raise GuardianV2Error(code)


def _valid(condition, code):
    """Refuse with ValueError(code) unless `condition` holds."""
    if not condition:
        raise ValueError(code)


def _require_fields(value, names):
    exact = (
        type(value) is dict and all(type(key) is str for key in value) and set(value) == set(names)
    )
    _valid(exact, 'guardian_v2_schema_invalid')


def _require_digest(value):
    _valid(
        type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None,
        'guardian_v2_digest_invalid',
    )


def _is_uint(value, bits=64):
    return type(value) is int and 0 < value < 2**bits


def _canonical(value):
    text = json.dumps(
        value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False
    )
    return text.encode('ascii')


def _strict_loads(raw, *, allow_floats):
    """json.loads that refuses duplicate keys, huge integers, NaN/Infinity and (optionally)
    floats, then insists the input was already in canonical form."""

    def unique_object(pairs):
        built = {}
        for key, item in pairs:
            _valid(key not in built, 'duplicate')
            built[key] = item
        return built

    def bounded_int(digits):
        _valid(len(digits) <= 20, 'integer')
        return int(digits)

    def refuse(_text):
        raise ValueError('number')

    hooks = {'object_pairs_hook': unique_object, 'parse_int': bounded_int, 'parse_constant': refuse}
    if not allow_floats:
        hooks['parse_float'] = refuse
    value = json.loads(raw, **hooks)
    _valid(_canonical(value) == raw, 'canonical')
    return value


def _number_within(value, ceiling):
    return type(value) in (int, float) and math.isfinite(value) and 0 < value <= ceiling


class _GuardianControl:
    """Sole owner of the metadata socket to the host.

    Every I/O runs as a task, and the task and its buffer are both kept: once a task is cancelled
    nothing proves the kernel is done with the buffer, so neither is let go before the process
    ends.
    """

    def __init__(self, sock, timeout):
        usable = (
            type(sock) is socket.socket
            and sock.fileno() >= 0
            and not sock.get_inheritable()
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
        )
        _valid(usable, 'guardian_v2_control_invalid')
        sock.getpeername()  # a socket with no peer raises here
        self.loop = asyncio.get_running_loop()
        sock.setblocking(False)
        self.socket, self.timeout = sock, timeout
        # Every I/O task ever started and every buffer handed to the kernel.
        self.tasks, self.buffers = [], []
        self.socket_closed = self.closed = self.lost = self.poisoned = False
        self.io_completion_unknown = False

    async def _run_io(self, awaitable, timeout=None):
        """One I/O as a retained task. Missing the deadline or failing poisons the channel."""
        job = asyncio.create_task(awaitable)
        self.tasks.append(job)
        limit = self.timeout if timeout is None else timeout
        finished, _late = await asyncio.wait((job,), timeout=limit)
        if finished and not job.cancelled() and job.exception() is None:
            return job.result()
        self.poisoned = True
        code = 'guardian_v2_control_failed' if finished else 'guardian_v2_control_deadline'
        raise GuardianV2Error(code)

    async def _read_exactly(self, count):
        collected = bytearray()
        self.buffers.append(collected)
        while len(collected) < count:
            piece = await self.loop.sock_recv(self.socket, count - len(collected))
            _must(piece, 'guardian_v2_control_eof')
            collected += piece
        return bytes(collected)

    async def _read_frame(self):
        size = int.from_bytes(await self._read_exactly(4), 'big')
        _must(0 < size <= 65536, 'guardian_v2_control_size')
        body = await self._read_exactly(size)
        # A command is a flat object of scalars: anything nested is refused before parsing.
        from improvement_image_channel import _flat_ascii

        _flat_ascii(body)
        return _strict_loads(body, allow_floats=False)

    async def receive(self, timeout=None):
        _must(not (self.poisoned or self.closed), 'guardian_v2_control_poisoned')
        return await self._run_io(self._read_frame(), timeout)

    async def send(self, value):
        body = _canonical(value)
        sendable = not (self.poisoned or self.closed) and 0 < len(body) <= 65536
        _must(sendable, 'guardian_v2_control_unavailable')
        frame = len(body).to_bytes(4, 'big') + body
        self.buffers.append(frame)
        await self._run_io(self.loop.sock_sendall(self.socket, frame))

    def _shut_socket(self):
        """Close the socket once. A socket whose number is already gone can never be ours again."""
        sock = self.socket
        if sock.fileno() < 0:
            self.lost = True
            raise GuardianV2Error('guardian_v2_control_close_authority_lost')
        if not all(task.done() for task in self.tasks):
            # Shutdown only wakes I/O that is still blocked; the close is what counts.
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
        try:
            sock.close()
        except BaseException:
            self.lost = self.lost or sock.fileno() < 0
            raise
        _must(sock.fileno() < 0, 'guardian_v2_control_close_unproven')
        self.socket_closed = True

    def _note_cancelled_io(self):
        self.io_completion_unknown = self.io_completion_unknown or any(
            task.cancelled() for task in self.tasks
        )

    async def close(self, timeout):
        if self.closed:
            return
        self._note_cancelled_io()
        _must(not self.lost, 'guardian_v2_control_close_authority_lost')
        if not self.socket_closed:
            self._shut_socket()
        await _settle_all(self.tasks, timeout, 'guardian_v2_control_io_unsettled')
        _retrieve_outcomes(self.tasks)
        self._note_cancelled_io()
        # A cancelled sock_recv or sock_sendall, or the socket's close, proves nothing about the
        # overlapped I/O having finished, so tasks and buffers stay kept until the process exits.
        # Whether the native processes are gone is a separate check.
        _must(not self.io_completion_unknown, 'guardian_v2_control_io_completion_unknown')
        self.closed = True
        self.buffers.clear()


async def _settle_all(tasks, timeout, code):
    """Wait up to `timeout` for every unfinished task; refuse with `code` if one still runs."""
    running = [task for task in tasks if not task.done()]
    if running:
        _, running = await asyncio.wait(running, timeout=timeout)
    _must(not running, code)


def _unwind(stack, finish):
    """Finish items newest first; each one leaves the list only after its own step succeeded."""
    while stack:
        finish(stack[-1])
        stack.pop()


def _retrieve_outcomes(tasks):
    """Mark each finished task's failure as seen, so asyncio never reports it as unretrieved."""
    for task in tasks:
        if task.done() and not task.cancelled():
            task.exception()


def _guardian_windows():
    """Bind the kernel32 calls on first use; importing this module loads nothing native."""
    from improvement_native_capture_win32 import backend

    debug = backend()  # also checks Windows on AMD64 and the struct layouts
    import ctypes
    from ctypes import wintypes

    HANDLE, LPVOID = wintypes.HANDLE, ctypes.c_void_p
    DWORD, BOOL = wintypes.DWORD, wintypes.BOOL
    SIZE_T, LARGE = ctypes.c_size_t, ctypes.c_longlong
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    signatures = {
        'CreateJobObjectW': ([LPVOID, wintypes.LPCWSTR], HANDLE),
        'SetInformationJobObject': ([HANDLE, ctypes.c_int, LPVOID, DWORD], BOOL),
        'QueryInformationJobObject': ([HANDLE, ctypes.c_int, LPVOID, DWORD, LPVOID], BOOL),
        'TerminateJobObject': ([HANDLE, wintypes.UINT], BOOL),
        'IsProcessInJob': ([HANDLE, HANDLE, ctypes.POINTER(BOOL)], BOOL),
        'CreatePipe': ([ctypes.POINTER(HANDLE), ctypes.POINTER(HANDLE), LPVOID, DWORD], BOOL),
        'GetCurrentProcess': ([], HANDLE),
        'DuplicateHandle': (
            [HANDLE, HANDLE, HANDLE, ctypes.POINTER(HANDLE), DWORD, BOOL, DWORD],
            BOOL,
        ),
        'CloseHandle': ([HANDLE], BOOL),
        'OpenProcess': ([DWORD, BOOL, DWORD], HANDLE),
        'CreateIoCompletionPort': ([HANDLE, HANDLE, SIZE_T, DWORD], HANDLE),
        'GetQueuedCompletionStatus': (
            [HANDLE, ctypes.POINTER(DWORD), ctypes.POINTER(SIZE_T), ctypes.POINTER(LPVOID), DWORD],
            BOOL,
        ),
    }
    for name, (argument_types, result_type) in signatures.items():
        function = getattr(kernel32, name)
        function.argtypes = argument_types
        function.restype = result_type

    class BasicLimitInformation(ctypes.Structure):
        _fields_ = [
            ('PerProcessUserTimeLimit', LARGE),
            ('PerJobUserTimeLimit', LARGE),
            ('LimitFlags', DWORD),
            ('MinimumWorkingSetSize', SIZE_T),
            ('MaximumWorkingSetSize', SIZE_T),
            ('ActiveProcessLimit', DWORD),
            ('Affinity', SIZE_T),
            ('PriorityClass', DWORD),
            ('SchedulingClass', DWORD),
        ]

    class IoCounters(ctypes.Structure):
        _fields_ = [
            (f'{kind}{unit}Count', ctypes.c_ulonglong)
            for unit in ('Operation', 'Transfer')
            for kind in ('Read', 'Write', 'Other')
        ]

    class ExtendedLimitInformation(ctypes.Structure):
        _fields_ = [
            ('BasicLimitInformation', BasicLimitInformation),
            ('IoInfo', IoCounters),
            ('ProcessMemoryLimit', SIZE_T),
            ('JobMemoryLimit', SIZE_T),
            ('PeakProcessMemoryUsed', SIZE_T),
            ('PeakJobMemoryUsed', SIZE_T),
        ]

    class BasicAccountingInformation(ctypes.Structure):
        _fields_ = [
            ('TotalUserTime', LARGE),
            ('TotalKernelTime', LARGE),
            ('ThisPeriodTotalUserTime', LARGE),
            ('ThisPeriodTotalKernelTime', LARGE),
            ('TotalPageFaultCount', DWORD),
            ('TotalProcesses', DWORD),
            ('ActiveProcesses', DWORD),
            ('TotalTerminatedProcesses', DWORD),
        ]

    class ProcessIdList(ctypes.Structure):
        _fields_ = [
            ('NumberOfAssignedProcesses', DWORD),
            ('NumberOfProcessIdsInList', DWORD),
            ('ProcessIdList', SIZE_T * _MAX_JOB_PROCESSES),
        ]

    class CompletionPortAssociation(ctypes.Structure):
        _fields_ = [('CompletionKey', LPVOID), ('CompletionPort', HANDLE)]

    def ok(result):
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    def set_job_info(job, kind, block):
        ok(kernel32.SetInformationJobObject(job, kind, ctypes.byref(block), ctypes.sizeof(block)))

    def query_job_info(job, kind, block):
        size = ctypes.sizeof(block)
        ok(kernel32.QueryInformationJobObject(job, kind, ctypes.byref(block), size, None))
        return block

    # Each call below wraps one kernel32 function; the guardian only ever sees this namespace.
    def close(value):
        if not kernel32.CloseHandle(value):
            raise _GuardianCloseRejected('guardian_v2_close_rejected')

    def pipe(slots):
        ok(kernel32.CreatePipe(ctypes.byref(slots[0]), ctypes.byref(slots[1]), None, 0))

    def slots():
        return [HANDLE(), HANDLE()]

    def job():
        return ok(kernel32.CreateJobObjectW(None, None))

    def limits(job):
        block = ExtendedLimitInformation()
        block.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
        set_job_info(job, _INFO_EXTENDED_LIMITS, block)

    def port():
        return ok(kernel32.CreateIoCompletionPort(HANDLE(-1), None, 0, 1))

    def associate(job, port):
        set_job_info(job, _INFO_COMPLETION_PORT, CompletionPortAssociation(1, port))

    def message(port):
        """(message, key, pid) from the job's port, or None after a 25 ms wait."""
        code, key, value = DWORD(), SIZE_T(), LPVOID()
        refs = (ctypes.byref(code), ctypes.byref(key), ctypes.byref(value))
        if kernel32.GetQueuedCompletionStatus(port, *refs, 25):
            return code.value, key.value, value.value
        if ctypes.get_last_error() == _WAIT_TIMEOUT:
            return None
        raise ctypes.WinError(ctypes.get_last_error())

    def open_observer(pid):
        handle = kernel32.OpenProcess(_QUERY_LIMITED_AND_SYNCHRONIZE, False, pid)
        if handle or ctypes.get_last_error() == _ERROR_INVALID_PARAMETER:
            return handle
        raise ctypes.WinError(ctypes.get_last_error())

    def members(job):
        listing = query_job_info(job, _INFO_PROCESS_ID_LIST, ProcessIdList())
        assigned = listing.NumberOfAssignedProcesses
        listed = listing.NumberOfProcessIdsInList
        complete = assigned <= _MAX_JOB_PROCESSES and listed == assigned
        _must(complete, 'guardian_v2_inventory_incomplete')
        return list(listing.ProcessIdList[:listed])

    def accounting(job):
        totals = query_job_info(job, _INFO_BASIC_ACCOUNTING, BasicAccountingInformation())
        return totals.TotalProcesses, totals.ActiveProcesses

    def terminate_job(job):
        ok(kernel32.TerminateJobObject(job, _JOB_EXIT_CODE))

    def in_job(process, job):
        member = BOOL()
        ok(kernel32.IsProcessInJob(process, job, ctypes.byref(member)))
        return bool(member.value)

    def duplicate(source, handle, slots, access=None):
        if access is None:
            access, options = 0, _DUPLICATE_SAME_ACCESS
        else:
            options = 0
        target = kernel32.GetCurrentProcess()
        ok(
            kernel32.DuplicateHandle(
                source, handle, target, ctypes.byref(slots[0]), access, False, options
            )
        )

    calls = (
        close,
        pipe,
        slots,
        job,
        limits,
        port,
        associate,
        message,
        open_observer,
        members,
        accounting,
        terminate_job,
        in_job,
        duplicate,
    )
    return types.SimpleNamespace(**{call.__name__: call for call in calls}), debug


class GuardianV2:
    """Owns exactly one worker from before it starts until it is fully gone.

    run() takes a connected, non-inheritable control socket that it owns alone; only fixed
    metadata travels over it. The qualified host duplicates the handles offered here FROM this
    guardian process and then sends `adopted` (the shares stay with the guardian; the worker
    does not call fromshare on them). No private startup data or input may reach the worker
    before `stdio_sealed`. Image authorization relies on the host's durable evidence, not on an
    independent database attestation, and linking the worker's CREATE to it still depends on the
    qualified capture code. `native_drained` does not cover the control socket; `closed` covers
    both. The lock folders must already be private, host-authenticated directories: this class
    checks their ancestry and inherits their ACL, it never sets one up.
    """

    def __init__(
        self,
        policy,
        *,
        image_policy,
        fences,
        launch_nonce,
        invocations,
        timeout=15,
        close_timeout=8,
        lifetime_timeout=300,
    ):
        from improvement_fixed_worker_launch import _policy, _path

        self._policy = _policy(policy)
        _require_fields(image_policy, {'version', 'path', 'sha256'})
        version = image_policy['version']
        _valid(type(version) is int and version == 1, 'guardian_v2_image_policy_invalid')
        _path(image_policy['path'])
        _require_digest(image_policy['sha256'])
        _require_digest(launch_nonce)
        self._check_fences(fences, _path)
        self._check_invocations(invocations, launch_nonce)
        deadlines_ok = _number_within(timeout, 60) and _number_within(close_timeout, 60)
        _valid(deadlines_ok, 'guardian_v2_deadline_invalid')
        _valid(_number_within(lifetime_timeout, 300), 'guardian_v2_lifetime_invalid')

        self._image_policy = dict(image_policy)
        self._fences = list(fences)
        self._invocations = [dict(item) for item in invocations]
        self._nonce = launch_nonce
        self._timeout = timeout
        self._close_timeout = close_timeout
        self._lifetime_timeout = lifetime_timeout
        self._lifetime_deadline = None
        self.state = 'fresh'
        self.closed = False
        self.native_drained = False
        # Native and asyncio state, filled in by run().
        self._api = None
        self._debug = None
        self._loop = None
        self._creator = None
        self._control = None
        self._factory = None
        self._caps = None
        self._job = None
        self._port = None
        self._root_image = None
        self._bootstrap = None
        self._root_error = None
        self._stop = None
        self._held = None
        self._release = None
        # Everything that must be closed or awaited before the guardian may say "drained".
        self._guards = []
        self._markers = []
        self._marker_files = []
        self._pipe_slots = {}
        self._files = []
        self._records = []
        self._tasks = []
        self._handle_states = {}
        self._channels = {}
        self._images = {}
        self._shares = []
        # Job inventory thread.
        self._observer_lock = threading.Lock()
        self._observers = []
        self._births = 0
        self._inventory_error = False
        self._inventory_stop = threading.Event()
        self._inventory_thread = None
        # Tasks.
        self._pending = None
        self._root_task = None
        self._command_task = None
        self._cleanup_task = None
        self._run_task = None
        # Progress flags.
        self._seen_exit = False
        self._root_terminal = False
        self._used = False
        self._stdio_sealed = False
        self._adopted = False
        self._launch_offer_sent = False
        self._drained_sent = False
        self._job_termination_requested = False
        self._root_termination_requested = False
        self._out_sequence = 0
        self._in_sequence = 0
        self._reason = 'completed'
        self._failure = None
        self._cleanup_error = None
        self._root_failure = None

    @staticmethod
    def _check_fences(fences, check_path):
        _valid(type(fences) is list and len(fences) == 2, 'guardian_v2_fences_invalid')
        for lock in fences:
            check_path(lock)
            _valid(lock.endswith('.lock'), 'guardian_v2_fences_invalid')
        _valid(len({lock.casefold() for lock in fences}) == 2, 'guardian_v2_fences_invalid')

    @staticmethod
    def _check_invocations(invocations, launch_nonce):
        """1 to 4 distinct purposes in the fixed order, each with its own never-reused nonce."""
        count_ok = type(invocations) is list and 1 <= len(invocations) <= 4
        _valid(count_ok, 'guardian_v2_invocations_invalid')
        positions = []
        used_nonces = {launch_nonce}
        for entry in invocations:
            _require_fields(entry, {'purpose', 'nonce'})
            purpose = entry['purpose']
            _valid(
                type(purpose) is str and purpose in _PURPOSE_ORDER, 'guardian_v2_purpose_invalid'
            )
            _require_digest(entry['nonce'])
            _valid(entry['nonce'] not in used_nonces, 'guardian_v2_nonce_reused')
            used_nonces.add(entry['nonce'])
            positions.append(_PURPOSE_ORDER.index(purpose))
        _valid(positions == sorted(set(positions)), 'guardian_v2_purpose_order_invalid')

    # -- small ownership helpers ---------------------------------------------------------------

    def _check_creator(self):
        same_loop = self._loop is asyncio.get_running_loop()
        _must(
            same_loop and self._debug.current_thread() == self._creator,
            'guardian_v2_creator_changed',
        )

    def _spawn(self, coroutine):
        """Start a task the guardian keeps until the process ends."""
        started = asyncio.create_task(coroutine)
        self._tasks.append(started)
        return started

    def _open_guard(self, path, digest):
        from improvement_native_image import ImageReadGuard

        try:
            opened = ImageReadGuard(path, digest)
        except BaseException as failure:
            # A guard that half-opened is still ours and is closed with the others later.
            half_open = getattr(failure, 'guard', None)
            if half_open is not None:
                self._guards.append(half_open)
            raise
        self._guards.append(opened)
        return opened

    def _release_handle(self, key, handle):
        """Close one handle at most once. A close that ended with no known outcome is final."""
        states = self._handle_states
        before = states.get(key)
        if before == 'closed':
            return
        _must(before != 'closing', 'guardian_v2_close_result_unknown')
        states[key] = 'closing'
        try:
            self._api.close(handle)
        except _GuardianCloseRejected:
            states[key] = 'live'  # refused for sure: the handle is still ours, retry is allowed
            raise
        states[key] = 'closed'

    @staticmethod
    def _close_share(record):
        """Close one shared socket; a socket whose number is gone can never be closed by us."""
        if record['state'] == 'closed':
            return
        shared = record['socket']
        released = record['state'] == 'lost' or shared.fileno() < 0
        if released:
            record['state'] = 'lost'
            raise GuardianV2Error('guardian_v2_share_close_authority_lost')
        try:
            shared.close()
        except BaseException:
            if shared.fileno() < 0:
                record['state'] = 'lost'
            raise
        _must(shared.fileno() < 0, 'guardian_v2_share_close_unproven')
        record['state'] = 'closed'

    def _write_fences(self):
        for lock in self._fences:
            # The host already authenticated the lock's private parent folder, and the fence
            # folder inherits its ACL. Nothing here reads business config or runs an ACL tool,
            # and none of it adds protection against a hostile filesystem.
            target = _vet_ancestry(fence_directory(lock))
            _must(target.parent.is_dir(), 'guardian_v2_fence_parent_unavailable')
            target.mkdir(mode=0o700, exist_ok=True)
            _vet_ancestry(target)
            marker = target / f'{self._nonce}.v2.fence'
            stream = marker.open('xb')
            self._markers.append(marker)  # owned before the first write can fail
            tracked = {'file': stream, 'state': 'live'}
            self._marker_files.append(tracked)
            stream.write(b'guardian-v2-cleanup-unproven\n')
            stream.flush()
            os.fsync(stream.fileno())
            self._close_marker(tracked)

    @staticmethod
    def _close_marker(entry):
        """Close one fence file handle; a close that fails leaves it 'lost' or still 'live'."""
        if entry['state'] == 'closed':
            return
        _must(entry['state'] not in ('closing', 'lost'), 'guardian_v2_marker_close_unproven')
        entry['state'] = 'closing'
        stream = entry['file']
        try:
            stream.close()
        except OSError:
            entry['state'] = 'lost' if stream.closed else 'live'
            raise
        _must(stream.closed, 'guardian_v2_marker_close_unproven')
        entry['state'] = 'closed'

    # -- job inventory ----------------------------------------------------------------------------

    def _note_new_process(self, key, pid):
        """Called with the observer lock held, for each NEW_PROCESS message of the job."""
        self._births += 1
        if not (key == 1 and _is_uint(pid, 32) and self._births <= _MAX_JOB_PROCESSES):
            self._inventory_error = True
            return
        # The pid comes only from this job's own kernel message. An observer handle is never
        # used to launch or duplicate anything for the worker.
        api, debug = self._api, self._debug
        handle = api.open_observer(pid)
        if not handle:
            return  # already gone (ERROR_INVALID_PARAMETER)
        watched = {'handle': handle, 'pid': pid, 'birth': None}
        self._observers.append(watched)  # owned before any call that can fail
        watched['birth'] = debug.birth(handle)
        if not (debug.process_id(handle) == pid and api.in_job(handle, self._job)):
            self._inventory_error = True

    def _follow_births(self, port):
        """Inventory thread body: note every NEW_PROCESS message of the job until told to stop."""
        stop, api = self._inventory_stop, self._api
        try:
            while not stop.is_set():
                note = api.message(port)
                if note is None or note[0] != _MSG_NEW_PROCESS:
                    continue
                with self._observer_lock:
                    self._note_new_process(note[1], note[2])
        except BaseException:
            self._inventory_error = True  # a dead observer must fail the inventory

    def _watch_job(self):
        """Tie the job to a completion port and follow its NEW_PROCESS messages on a thread."""
        port = self._port = self._api.port()
        self._api.associate(self._job, port)
        follower = threading.Thread(
            target=self._follow_births, args=(port,), name='guardian-v2-inventory', daemon=True
        )
        self._inventory_thread = follower
        follower.start()

    # -- the root (worker) process under the debugger -------------------------------------------

    def _check_worker_alive(self):
        caps = self._caps
        process = caps and caps['process_handle']
        proven = bool(
            caps
            and process
            and caps['thread_handle']
            and _is_uint(caps['pid'], 32)
            and _is_uint(caps['birth'])
            and self._debug.process_id(process) == caps['pid']
            and self._debug.birth(process) == caps['birth']
            and not self._debug.wait(process)
            and self._api.in_job(process, self._job)
        )
        _must(proven, 'guardian_v2_source_worker_unproven')

    def _resume_pending(self):
        event = self._pending
        _must(event is not None, 'guardian_v2_pending_missing')
        swallow = event.code != _EV_EXCEPTION or event.data.exception.record.code in _BREAK_CODES
        self._debug.continue_event(event, _DBG_CONTINUE if swallow else _DBG_EXCEPTION_NOT_HANDLED)
        self._pending = None
        if event.code == _EV_EXIT_PROCESS:
            self._seen_exit = True

    def _poll_debug_event(self):
        arrived = self._debug.next_event()
        if arrived is None:
            return None
        self._pending = arrived
        # CREATE and LOAD_DLL events carry a file handle that becomes ours to close.
        carried = None
        if arrived.code == _EV_CREATE_PROCESS:
            carried = arrived.data.create.file
        elif arrived.code == _EV_LOAD_DLL:
            carried = arrived.data.dll.file
        if carried:
            self._files.append(carried)
        _must(arrived.pid == self._caps['pid'], 'guardian_v2_root_event_mismatch')
        return arrived

    def _require_raw_root(self):
        caps = self._caps
        known = caps['process_handle'] and caps['thread_handle'] and caps['pid']
        _must(known, 'guardian_v2_raw_root_unknown')

    def _resume_bootstrap(self):
        self._bootstrap = self._debug.resume(self._caps['thread_handle'])
        _must(self._bootstrap == 1, 'guardian_v2_bootstrap_unproven')

    async def _drain_root(self):
        self._check_creator()
        if not self._caps or (self._seen_exit and self._root_terminal):
            return
        self._require_raw_root()
        if self._bootstrap is None:
            self._resume_bootstrap()
        process = self._caps['process_handle']
        nobody_ended_it = not (
            self._seen_exit or self._job_termination_requested or self._root_termination_requested
        )
        if nobody_ended_it and not self._debug.wait(process):
            self._debug.terminate(process)
            self._root_termination_requested = True
        if self._pending:
            self._resume_pending()

        def exited():
            # Keep debug events flowing until the exit event itself has been seen.
            while not self._seen_exit and self._poll_debug_event() is not None:
                self._resume_pending()
            return self._seen_exit and self._debug.wait(process)

        await self._wait_for(exited, 'guardian_v2_root_exit_unproven')
        self._root_terminal = True

    async def _wait_for(self, finished, code, pause=_POLL):
        """Poll `finished()` until it holds; refuse with `code` once close_timeout has passed."""
        give_up_at = self._loop.time() + self._close_timeout
        while not finished():
            _must(self._loop.time() < give_up_at, code)
            await asyncio.sleep(pause)

    def _check_root_create(self, created):
        """The CREATE event must be the very process and thread the factory launched, from the
        pinned runtime executable."""
        caps, debug = self._caps, self._debug
        same_objects = (
            created.file
            and debug.process_id(created.process) == caps['pid']
            and debug.birth(created.process) == caps['birth']
            and debug.thread_id(created.thread) == caps['tid']
            and debug.thread_owner(created.thread) == caps['pid']
            and debug.birth(created.thread, True) == caps['thread_birth']
        )
        _must(same_objects, 'guardian_v2_root_create_unproven')
        seen = self._root_guard.compare_file_handle(int(created.file))
        pinned = self._policy['bootstrap']['runtime']['executable']
        identity = ('sha256', 'volume_serial_64', 'file_id_128')
        pinned_match = seen['matches'] is True and all(
            seen['actual'][k] == pinned[k] for k in identity
        )
        _must(pinned_match, 'guardian_v2_root_image_denied')
        return seen

    async def _hold_root_until_released(self, thread):
        """Keep the root paused at CREATE until the host adopted it; True when told to stop."""
        self._held.set()
        while not (self._release.is_set() or self._stop.is_set()):
            await asyncio.sleep(_POLL)
        if self._stop.is_set():
            await self._drain_root()
            return True
        _must(self._stdio_sealed, 'guardian_v2_stdio_not_sealed')
        _must(self._debug.suspend(thread) == 0, 'guardian_v2_root_rearm_unproven')
        self._resume_pending()
        _must(self._debug.resume(thread) == 1, 'guardian_v2_root_resume_unproven')
        return False

    async def _pump_root(self):
        try:
            self._check_creator()
            self._resume_bootstrap()
            while not self._seen_exit:
                if self._stop.is_set():
                    await self._drain_root()
                    return
                arrived = self._poll_debug_event()
                if arrived is None:
                    await asyncio.sleep(_POLL)
                elif arrived.code != _EV_CREATE_PROCESS:
                    self._resume_pending()
                else:
                    _must(self._root_image is None, 'guardian_v2_duplicate_root_create')
                    created = arrived.data.create
                    self._root_image = self._check_root_create(created)
                    if await self._hold_root_until_released(created.thread):
                        return
            await self._wait_for(
                lambda: self._debug.wait(self._caps['process_handle']),
                'guardian_v2_root_terminal_unproven',
            )
            self._root_terminal = True
        except BaseException as failure:
            self._root_failure = failure
            self._root_error = 'guardian_v2_root_pump_failed'
            self._reason = 'refused'
            self._stop.set()
            # Best effort: the failure above is what gets reported.
            with contextlib.suppress(BaseException):
                await self._drain_root()
        finally:
            self._held.set()

    # -- control messages -----------------------------------------------------------------------

    async def _publish(self, kind, **fields):
        self._out_sequence += 1
        header = {
            'version': 2,
            'type': kind,
            'sequence': self._out_sequence,
            'launch_nonce': self._nonce,
            'worker_pid': self._caps['pid'],
            'worker_birth': self._caps['birth'],
        }
        await self._control.send({**header, **fields})

    def _offer_image_channels(self):
        from improvement_image_channel import ImageMetadataChannel

        worker = (self._caps['pid'], self._caps['birth'])
        for entry in self._invocations:
            purpose = entry['purpose']
            self._check_worker_alive()
            ours, theirs = socket.socketpair()
            our_record = {'socket': ours, 'state': 'live'}
            their_record = {'socket': theirs, 'state': 'live'}
            self._shares.extend((our_record, their_record))
            self._channels[purpose] = ImageMetadataChannel(
                ours,
                role='guardian',
                nonce=entry['nonce'],
                worker_pid=worker[0],
                worker_birth=worker[1],
                timeout=self._timeout,
                close_timeout=self._close_timeout,
            )
            our_record['state'] = 'channel_owned'
            # Shared to the retained original worker incarnation, never to a pid from a receipt.
            their_record['target'] = worker
            shared = theirs.share(worker[0])
            their_record['blob'] = shared
            self._check_worker_alive()
            self._close_share(their_record)
            self._images[purpose] = {
                'purpose': purpose,
                'nonce': entry['nonce'],
                'share': base64.b64encode(shared).decode('ascii'),
                'state': 'fresh',
                'task': None,
                'socket': ours,
                'deadline': None,
            }

    def _make_pipes(self):
        for stream in ('stdin', 'stdout', 'stderr'):
            pair = self._api.slots()
            self._pipe_slots[stream] = pair  # registered before the call can fill it
            self._api.pipe(pair)
        # The worker gets the read end of stdin and the write ends of stdout/stderr.
        return {
            stream: pair[0 if stream == 'stdin' else 1].value
            for stream, pair in self._pipe_slots.items()
        }

    def _host_pipe_ends(self):
        ends = {}
        for stream, pair in self._pipe_slots.items():
            writes = stream == 'stdin'
            ends[stream] = {
                'handle': pair[1 if writes else 0].value,
                'access': _GENERIC_WRITE if writes else _GENERIC_READ,
            }
        return ends

    async def _launch(self):
        from improvement_fixed_worker_launch import FixedWorkerLaunch

        api, debug = _guardian_windows()
        self._api, self._debug = api, debug
        self._creator = debug.current_thread()
        # A new debugger thread starts with kill-on-exit TRUE. DebugSetProcessKillOnExit needs an
        # existing debug connection, so it is asserted right after creation and before any resume.
        self._write_fences()
        self._job = api.job()
        api.limits(self._job)
        self._watch_job()  # the port is attached before the first process joins the job
        image = self._image_policy
        self._image_guard = self._open_guard(image['path'], image['sha256'])
        runtime = self._policy['bootstrap']['runtime']['executable']
        self._root_guard = self._open_guard(runtime['path'], runtime['sha256'])
        worker_stdio = self._make_pipes()
        factory = FixedWorkerLaunch(self._policy, job_handle=self._job, stdio=worker_stdio)
        self._factory = factory
        try:
            self._caps = factory.launch()
        finally:
            # A refused launch may still have created the process: keep what it got that far.
            if self._caps is None:
                self._caps = factory.capabilities
        debug.enable_kill()
        self._root_task = self._spawn(self._pump_root())
        gate = self._spawn(self._held.wait())
        remaining = max(0, self._lifetime_deadline - self._loop.time())
        _, waiting = await asyncio.wait((gate,), timeout=min(self._timeout, remaining))
        held_ok = not waiting and not self._root_error and self._root_image is not None
        _must(held_ok, 'guardian_v2_root_gate_unproven')
        self._offer_image_channels()
        self.state = 'offered'
        await self._publish(
            'launch_offer',
            worker_tid=self._caps['tid'],
            worker_thread_birth=self._caps['thread_birth'],
            process={
                'handle': self._caps['process_handle'],
                'access': _QUERY_LIMITED_AND_SYNCHRONIZE,
            },
            stdio=self._host_pipe_ends(),
            images=[
                {'purpose': item['purpose'], 'nonce': item['nonce'], 'share': item['share']}
                for item in self._images.values()
            ],
            root_image=self._root_image,
            bootstrap_count=self._bootstrap,
        )
        self._launch_offer_sent = True

    def _parse_command(self, value):
        """Validate one host command and return its type; advances the inbound sequence."""
        _valid(type(value) is dict and type(value.get('type')) is str, 'command')
        kind = value['type']
        _valid(kind in ('adopted', 'image_authorize', 'stop'), 'command')
        envelope = {'version', 'type', 'sequence', 'launch_nonce', 'worker_pid', 'worker_birth'}
        authorization = {
            'purpose',
            'nonce',
            'native_pid',
            'native_birth',
            'observation_hash',
            'dispatch_hash',
            'durable_evidence_hash',
            'decision',
        }
        authorizing = kind == 'image_authorize'
        _require_fields(value, envelope | authorization if authorizing else envelope)
        caps = self._caps
        bound = (
            type(value['version']) is int
            and value['version'] == 2
            and _is_uint(value['sequence'], 63)
            and value['sequence'] == self._in_sequence + 1
            and type(value['launch_nonce']) is str
            and value['launch_nonce'] == self._nonce
            and _is_uint(value['worker_pid'], 32)
            and value['worker_pid'] == caps['pid']
            and _is_uint(value['worker_birth'])
            and value['worker_birth'] == caps['birth']
        )
        _valid(bound, 'binding')
        if authorizing:
            purpose = value['purpose']
            _valid(type(purpose) is str and purpose in self._images, 'purpose')
            for digest_key in (
                'nonce',
                'observation_hash',
                'dispatch_hash',
                'durable_evidence_hash',
            ):
                _require_digest(value[digest_key])
            sane = (
                _is_uint(value['native_pid'], 32)
                and _is_uint(value['native_birth'])
                and type(value['decision']) is str
                and value['decision'] in ('allow', 'deny')
            )
            _valid(sane, 'authorization')
        self._in_sequence = value['sequence']
        return kind

    def _seal_stdio(self):
        _must(self._factory.temporary_duplicates_closed, 'guardian_v2_transient_stdio_live')
        self._close_pipes()
        self._stdio_sealed = True

    def _close_pipes(self):
        for stream, pair in self._pipe_slots.items():
            for position, slot in enumerate(pair):
                self._release_slot(('pipe', stream, position), slot)

    def _release_slot(self, key, slot):
        """Close the handle a slot holds, if any, and empty the slot once that worked."""
        if slot.value:
            self._release_handle(key, slot.value)
            slot.value = None

    # -- image (native child) checks ------------------------------------------------------------

    def _check_native_objects(self, frame, process, thread):
        debug = self._debug
        native = frame['native_pid']
        proven = (
            debug.process_id(process) == native
            and debug.birth(process) == frame['native_birth']
            and not debug.wait(process)
            and self._api.in_job(process, self._job)
            and debug.thread_owner(thread) == native
            and debug.thread_id(thread) == frame['native_tid']
            and debug.birth(thread, True) == frame['native_thread_birth']
        )
        _must(proven, 'guardian_v2_native_object_unproven')

    async def _observe_image(self, purpose, frame):
        self._check_worker_alive()
        record = {'purpose': purpose, 'frame': frame, 'slots': {}, 'comparison': None}
        self._records.append(record)
        copies = (
            ('file', 'hfile', None),
            ('process', 'hprocess', _QUERY_LIMITED_AND_SYNCHRONIZE),
            ('thread', 'hthread', _THREAD_QUERY_LIMITED),
        )
        for name, field, access in copies:
            pair = self._api.slots()
            record['slots'][name] = pair  # registered before the duplicate can fill it
            self._api.duplicate(self._caps['process_handle'], frame[field], pair, access)
        owned = {name: pair[0].value for name, pair in record['slots'].items()}
        self._check_native_objects(frame, owned['process'], owned['thread'])
        comparison = self._image_guard.compare_file_handle(owned['file'])
        record['comparison'] = comparison
        observation = {
            'purpose': purpose,
            'nonce': frame['nonce'],
            'native_pid': frame['native_pid'],
            'native_birth': frame['native_birth'],
            'native_tid': frame['native_tid'],
            'native_thread_birth': frame['native_thread_birth'],
            'comparison': comparison,
            'source_worker_incarnation_verified': True,
            'exact_outer_job': True,
            'association_basis': 'qualified_worker_create_capture_and_guardian_object_checks',
        }
        bound = {
            'launch_nonce': self._nonce,
            'worker_pid': self._caps['pid'],
            'worker_birth': self._caps['birth'],
        }
        observation_hash = hashlib.sha256(_canonical({**bound, **observation})).hexdigest()
        self._images[purpose].update(state='held', record=record, observation_hash=observation_hash)
        await self._publish('image_observed', **observation, observation_hash=observation_hash)

    async def _authorize(self, value):
        purpose = value['purpose']
        image = self._images[purpose]
        _must(image['state'] == 'held', 'guardian_v2_authorization_replayed')
        record = image['record']
        frame = record['frame']
        matches = (
            value['nonce'] == image['nonce']
            and value['observation_hash'] == image['observation_hash']
            and value['native_pid'] == frame['native_pid']
            and value['native_birth'] == frame['native_birth']
        )
        _must(matches, 'guardian_v2_authorization_mismatch')
        self._check_worker_alive()
        process = record['slots']['process'][0].value
        still_running = not self._debug.wait(process) and self._api.in_job(process, self._job)
        _must(still_running, 'guardian_v2_authorization_native_terminal')
        self._image_guard.snapshot()
        allowed = value['decision'] == 'allow' and record['comparison']['matches'] is True
        decision = 'allow' if allowed else 'deny'
        # Spent before the send is awaited, so even a half-sent ack can never be reused.
        image.update(state='spent', authorization=dict(value))
        await self._channels[purpose].send_ack(decision)
        if not allowed:
            self._reason = 'image_denied'
            self._stop.set()

    # -- main session ---------------------------------------------------------------------------

    def _image_deadline_passed(self, now):
        return any(
            image['state'] in ('fresh', 'held')
            and image['deadline'] is not None
            and now >= image['deadline']
            for image in self._images.values()
        )

    async def _handle_command(self, kind, value):
        """Act on one validated command; True when the session should end."""
        if kind == 'stop':
            self._reason = 'host_stop'
            self._stop.set()
            return True
        if kind == 'adopted':
            await self._adopt()
        else:  # 'image_authorize', the only other command _parse_command lets through
            _must(self._adopted, 'guardian_v2_authorization_before_adoption')
            await self._authorize(value)
        return self._stop.is_set()

    async def _adopt(self):
        """The host holds its duplicates now: seal the worker's stdio, then let the root run."""
        _must(not self._adopted and self.state == 'offered', 'guardian_v2_adoption_replayed')
        self._check_worker_alive()
        self._adopted = True
        self._seal_stdio()
        await self._publish('stdio_sealed', all_data_pipes_closed=True)
        self.state = 'running'
        self._release.set()

    def _short_deadline(self):
        """One `timeout` from now, but never past the end of the guardian's whole lifetime."""
        return min(self._lifetime_deadline, self._loop.time() + self._timeout)

    async def _poll_image_channels(self):
        import select

        for purpose, image in self._images.items():
            idle = self._adopted and image['state'] == 'fresh' and image['task'] is None
            if idle and select.select([image['socket']], [], [], 0)[0]:
                # Readiness reads no bytes and starts no I/O; the channel stays the only reader
                # and closer. Its short deadline starts now, at the first CREATE bytes or EOF,
                # not at some earlier unrelated moment.
                image['deadline'] = self._short_deadline()
                image['task'] = self._spawn(self._channels[purpose].receive_create())
            reader = image['task']
            if reader is not None and image['state'] == 'fresh' and reader.done():
                await self._observe_image(purpose, reader.result())

    async def _serve_commands(self):
        adoption_deadline = self._short_deadline()

        def next_command():
            until = self._lifetime_deadline if self._adopted else adoption_deadline
            return self._spawn(self._control.receive(max(0, until - self._loop.time())))

        self._command_task = next_command()
        while not self._stop.is_set():
            root = self._root_task
            if root.done():
                root.result()  # a failed pump surfaces here
                self._stop.set()
                return
            self._check_session_deadlines(adoption_deadline)
            command = self._command_task
            if command.done():
                value = command.result()
                if await self._handle_command(self._parse_command(value), value):
                    return
                self._command_task = next_command()
            await self._poll_image_channels()
            await asyncio.sleep(_POLL)

    def _check_session_deadlines(self, adoption_deadline):
        now = self._loop.time()
        late = now >= self._lifetime_deadline or (not self._adopted and now >= adoption_deadline)
        _must(not late, 'guardian_v2_session_deadline')
        _must(not self._image_deadline_passed(now), 'guardian_v2_image_deadline')

    # -- teardown -------------------------------------------------------------------------------

    def _job_is_empty(self):
        total, active = self._api.accounting(self._job)
        with self._observer_lock:
            every_birth_seen = not self._inventory_error and self._births == total
            # Lists, not generators: every handle is waited on each round, as before.
            observers_done = all(
                [self._debug.wait(item['handle']) for item in self._observers if item['handle']]
            )
        natives_done = all(
            [
                self._debug.wait(record['slots']['process'][0].value)
                for record in self._records
                if record['slots'].get('process') and record['slots']['process'][0].value
            ]
        )
        return active == 0 and every_birth_seen and observers_done and natives_done

    async def _native_cleanup(self):
        if self.native_drained:
            return
        self._stop.set()
        await self._end_root_and_job()
        for channel in self._channels.values():
            await channel.aclose()
        self._close_loose_shares()
        for image in self._images.values():
            reader = image['task']
            if reader is not None:
                await _settle_all([reader], self._close_timeout, 'guardian_v2_image_task_unsettled')
                _retrieve_outcomes([reader])
        self._release_native_handles()
        self.native_drained = True

    async def _end_root_and_job(self):
        factory = self._factory
        if factory and not self._caps:
            self._caps = factory.capabilities
        if self._caps and self._bootstrap is None:
            # The factory can refuse after CreateProcess, before the pump started. Open the debug
            # event gate before ending the job: resuming an initial thread that was already
            # terminated could not establish its suspend count.
            self._check_creator()
            self._require_raw_root()
            self._debug.enable_kill()
            self._resume_bootstrap()
        job = self._job
        if job and not self._job_termination_requested:
            self._api.terminate_job(job)
            self._job_termination_requested = True
        root = self._root_task
        if root and not root.done():
            await _settle_all([root], self._close_timeout, 'guardian_v2_root_pump_unsettled')
            root.result()
        if self._caps:
            await self._drain_root()
        lost_creation = factory and factory.created and not self._caps
        _must(not lost_creation, 'guardian_v2_raw_creation_unknown')
        # Debug events of the worker's own children are never continued from here; the worker's
        # death and the outer job ending settle that tree.
        if job:
            await self._wait_for(self._job_is_empty, 'guardian_v2_job_drain_unproven', 0.005)

    def _close_loose_shares(self):
        """Close every shared socket that no image channel took over."""
        for record in self._shares:
            if record['state'] != 'channel_owned':
                self._close_share(record)

    def _release_native_handles(self):
        """Every async image operation has settled; only now may the handles and guards go."""
        for record in self._records:
            for name, pair in record['slots'].items():
                self._release_slot(('native', id(record), name), pair[0])
        files = self._files
        _unwind(
            files, lambda kept: self._release_handle(('event_file', id(files), len(files)), kept)
        )
        self._close_pipes()
        if self._factory:
            self._factory.close()
        follower = self._inventory_thread
        if follower:
            self._inventory_stop.set()
            follower.join(0.2)
            _must(not follower.is_alive(), 'guardian_v2_inventory_thread_unsettled')
        for position, watched in enumerate(self._observers):
            if watched['handle']:
                self._release_handle(('observer', position), watched['handle'])
                watched['handle'] = None
        for name in ('port', 'job'):
            attribute = f'_{name}'
            handle = getattr(self, attribute)
            if handle:
                self._release_handle((name,), handle)
                setattr(self, attribute, None)
        _unwind(self._guards, lambda guard: guard.close())
        for entry in self._marker_files:
            self._close_marker(entry)
        _unwind(self._markers, lambda marker: marker.unlink(missing_ok=True))

    async def _cleanup(self):
        await self._native_cleanup()
        # Also a fromshare socket the entry point kept when building the control object failed.
        self._close_loose_shares()
        # `drained` speaks of native ownership only. It is sent while the control socket is still
        # ours; then the socket closes and its real, uncancelled I/O is awaited.
        control = self._control
        if control and self._launch_offer_sent and not control.poisoned and not self._drained_sent:
            with contextlib.suppress(BaseException):
                await self._publish(
                    'drained',
                    root_terminal=self._root_terminal,
                    debug_exit=self._seen_exit,
                    job_active=0,
                    guards_closed=True,
                    reason=self._reason,
                )
                self._drained_sent = True
        if control:
            await control.close(self._close_timeout)
        # Every task this owner started, not only the ones doing socket I/O.
        await _settle_all(self._tasks, self._close_timeout, 'guardian_v2_tasks_unsettled')
        _retrieve_outcomes(self._tasks)
        self.closed = True
        self.state = 'closed'
        _V2_RETAINED.discard(self)

    def _keep_after_failure(self):
        _V2_RETAINED.add(self)
        return GuardianV2CleanupError(self)

    async def aclose(self):
        if self.closed:
            return
        if self._loop is None:
            # Never ran: nothing native was ever created.
            self.closed = True
            self.state = 'closed'
            self.native_drained = True
            return
        if self._debug:
            self._check_creator()
        elif self._loop is not asyncio.get_running_loop():
            raise GuardianV2Error('guardian_v2_loop_changed')
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup())
        cleanup = self._cleanup_task
        interrupted = False
        # A cancellation of the caller must not abandon the cleanup halfway: shield it and keep
        # waiting until it has really finished.
        while True:
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                interrupted = True
                if not cleanup.done():
                    continue
            except BaseException as error:
                self._cleanup_error = error
                raise self._keep_after_failure() from None
            break
        if interrupted:
            # The caller was cancelled: report that, unless the cleanup itself failed.
            try:
                cleanup.result()
            except BaseException:
                raise self._keep_after_failure() from None
            raise asyncio.CancelledError

    async def run(self, owned_control_socket):
        _must(not self.closed and not self._used, 'guardian_v2_once_only')
        self._used = True
        self._loop = asyncio.get_running_loop()
        self._run_task = asyncio.current_task()
        self._lifetime_deadline = self._loop.time() + self._lifetime_timeout
        self._stop = asyncio.Event()
        self._held = asyncio.Event()
        self._release = asyncio.Event()
        try:
            self._control = _GuardianControl(owned_control_socket, self._timeout)
            await self._launch()
            await self._serve_commands()
            stopped_by = None
        except BaseException as error:  # every way out still goes through aclose() below
            stopped_by = error
        cancelled = isinstance(stopped_by, asyncio.CancelledError)
        if cancelled:
            self._reason = 'cancelled'
        elif stopped_by is not None:
            self._failure = stopped_by  # kept privately; never echoed to the peer
            self._reason = 'refused'
        await self.aclose()
        if cancelled:
            raise asyncio.CancelledError


_STARTUP_FIELDS = frozenset(
    {
        'version',
        'type',
        'control_share',
        'policy',
        'image_policy',
        'fences',
        'launch_nonce',
        'invocations',
        'timeout',
        'close_timeout',
        'lifetime_timeout',
    }
)
_OWNER_OPTIONS = (
    'image_policy',
    'fences',
    'launch_nonce',
    'invocations',
    'timeout',
    'close_timeout',
    'lifetime_timeout',
)


def _share_blob_ok(text):
    blob = base64.b64decode(text, validate=True)
    return 0 < len(blob) <= 4096 and base64.b64encode(blob).decode('ascii') == text


def validate_guardian_startup2(packet):
    """Check the host's startup metadata; a shared socket alone authenticates no host."""
    _require_fields(packet, _STARTUP_FIELDS)
    header_ok = (
        type(packet['version']) is int
        and packet['version'] == 2
        and type(packet['type']) is str
        and packet['type'] == 'guardian_startup2'
        and type(packet['control_share']) is str
        and 0 < len(packet['control_share']) <= 8192
    )
    _valid(header_ok, 'guardian_v2_startup_invalid')
    try:
        share_ok = _share_blob_ok(packet['control_share'])
    except (ValueError, UnicodeError):
        share_ok = False
    _valid(share_ok, 'guardian_v2_startup_invalid')
    # Building an owner runs every option check without touching anything native.
    GuardianV2(packet['policy'], **{name: packet[name] for name in _OWNER_OPTIONS})
    return json.loads(_canonical(packet))


_STARTUP_LIMIT = 2 * 1024 * 1024
_QUOTE, _BACKSLASH = ord('"'), ord('\\')
_OPENERS, _CLOSERS = (ord('{'), ord('[')), (ord('}'), ord(']'))


def _shallow_ascii_json(raw):
    """True when `raw` is ASCII with balanced brackets nested at most 12 deep (strings skipped)."""
    in_string = after_backslash = False
    depth = 0
    for byte in raw:
        if byte > 127:
            return False
        if in_string:
            if after_backslash:
                after_backslash = False
            elif byte == _BACKSLASH:
                after_backslash = True
            elif byte == _QUOTE:
                in_string = False
        elif byte == _QUOTE:
            in_string = True
        elif byte in _OPENERS or byte in _CLOSERS:
            depth += 1 if byte in _OPENERS else -1
            if not 0 <= depth <= 12:
                return False
    return not in_string and depth == 0


def read_guardian_startup2(stream):
    """Read one canonical ASCII JSON line of at most 2 MiB, nested at most 12 deep, no duplicate
    keys."""
    line = stream.readline(_STARTUP_LIMIT + 1)
    framed = type(line) is bytes and len(line) <= _STARTUP_LIMIT and line.endswith(b'\n')
    _valid(framed, 'guardian_v2_startup_invalid')
    body = line[:-1]
    _valid(_shallow_ascii_json(body), 'guardian_v2_startup_invalid')
    try:
        return validate_guardian_startup2(_strict_loads(body, allow_floats=True))
    except (ValueError, TypeError, RecursionError):
        raise ValueError('guardian_v2_startup_invalid') from None


async def serve_guardian_startup2(packet):
    """Adopt the host's shared control socket and run the guardian; no worker input here.

    If cleanup fails the owner is retained for as long as this process lives; if the process
    then exits, the durable fences stay so that recovery remains blocked.
    """
    checked = validate_guardian_startup2(packet)
    owner = GuardianV2(checked['policy'], **{name: checked[name] for name in _OWNER_OPTIONS})
    control = socket.fromshare(base64.b64decode(checked['control_share'], validate=True))
    owner._startup_socket = control  # ours from here on, even when adoption fails
    try:
        await owner.run(control)
    finally:
        if owner._control is None:
            # No control object adopted the socket, so it is closed here like any share.
            leftover = {'socket': control, 'state': 'live'}
            owner._shares.append(leftover)
            try:
                owner._close_share(leftover)
            except BaseException:
                owner.closed = False
                owner.state = 'closing'
                owner._cleanup_task = None
                raise owner._keep_after_failure() from None


def _run_legacy(line):
    """A startup line that is not v2: the v1 request, parsed as v1 always parsed it."""
    _valid(len(line) <= 32768, 'native_lifetime_request_invalid')
    request = json.loads(line)  # plain json.loads on purpose, duplicate keys included
    is_object = type(request) is dict
    # A broken v2 packet must never be read as a v1 request.
    claims_v2 = is_object and type(request.get('version')) is int and request['version'] == 2
    _valid(not claims_v2, 'guardian_v2_startup_invalid')
    _valid(is_object and set(request) == _LEGACY_FIELDS, 'native_lifetime_request_invalid')
    supervise(request)


def guardian_main():
    """Child entry point: a v2 startup line runs the guardian, anything else the v1 supervisor."""
    import io

    line = sys.stdin.buffer.readline(_STARTUP_LIMIT + 1)
    try:
        startup = read_guardian_startup2(io.BytesIO(line))
    except ValueError:
        _run_legacy(line)
        return
    asyncio.run(serve_guardian_startup2(startup))


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    guardian_main()
