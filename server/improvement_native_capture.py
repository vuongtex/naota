"""Owns a single isolated worker launch: CREATE is captured here, no guardian is attached.

Nothing in this module consumes the process at run time. The guardian outside must already own the
worker and its job, and keep the image guard in place until the job has really drained. The ACK
transport must be cooperative async I/O; blocking stdin readers and to_thread readers do not work.
"""

import asyncio
import inspect
import math
import os
import re
import sys
import time
from contextlib import suppress

# The one invocation currently entered in this process, plus the owners whose cleanup never proved
# complete. Those stay referenced on purpose, so their handles cannot be garbage collected.
_CURRENT_OWNER = None
_UNRELEASED = set()

# CREATE_NO_WINDOW | DEBUG_ONLY_THIS_PROCESS | CREATE_SUSPENDED, required on every captured launch.
_FLAGS = 0x08000006
# CREATE_BREAKAWAY_FROM_JOB: it would free the child from the guardian's job, so never allowed.
_BREAKAWAY = 0x01000000
# _winapi.CreateProcess is called with nine positional arguments; index 5 holds the flags.
_CREATE_ARITY = 9
_FLAGS_AT = 5

# Win32 debug event codes and the statuses used to continue them.
_EXCEPTION_EVENT = 1
_CREATE_PROCESS_EVENT = 3
_EXIT_PROCESS_EVENT = 5
_LOAD_DLL_EVENT = 6
_DBG_CONTINUE = 0x00010002
_DBG_EXCEPTION_NOT_HANDLED = 0x80010001
_BREAKPOINT_OR_STEP = (0x80000003, 0x80000004)

_POLL_SECONDS = 0.005
_PURPOSES = ('sdk_version', 'sdk_query', 'isolated_preflight')
_NONCE = re.compile('[0-9a-f]{64}')
_MAX_DEADLINE = 60

_FRAME_FIELDS = (
    'version',
    'type',
    'nonce',
    'worker_pid',
    'worker_birth',
    'creator_thread',
    'native_pid',
    'native_birth',
    'native_tid',
    'native_thread_birth',
    'hfile',
    'hprocess',
    'hthread',
    'bootstrap_count',
    'kill_on_exit',
)
_CREATE_KEYS = frozenset(_FRAME_FIELDS)
_ACK_KEYS = frozenset(('version', 'type', 'nonce', 'worker_birth', 'native_birth', 'decision'))
_ACK_TEXT_FIELDS = ('type', 'nonce', 'decision')
_ACK_NUMBER_FIELDS = ('version', 'worker_birth', 'native_birth')

# Stands for "the task finished with an error we decided to ignore".
_SKIPPED = object()


class NativeCaptureError(OSError):
    """The only error this module raises; argv, environment and callback text never appear in it."""


class NativeCaptureCleanupError(NativeCaptureError):
    """Teardown could not be shown complete; `owner` is the capture left unsettled."""

    def __init__(self, owner):
        self.owner = owner
        super().__init__('native_capture_cleanup_unproven')


def _require(condition, code):
    if not condition:
        raise NativeCaptureError(code)


def _deadline_ok(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        return False
    return 0 < value <= _MAX_DEADLINE


def _check_contract(open_process, purpose, nonce, validate_create, image_ack, deadlines):
    # A wrong setup is rejected before the opener gets any chance to run.
    plain_validator = callable(validate_create) and not inspect.iscoroutinefunction(validate_create)
    rules = (
        (inspect.iscoroutinefunction(open_process), TypeError, 'native_capture_callable_invalid'),
        (plain_validator, TypeError, 'native_capture_callable_invalid'),
        (inspect.iscoroutinefunction(image_ack), TypeError, 'native_capture_ack_callback_invalid'),
        (
            type(purpose) is str and purpose in _PURPOSES,
            ValueError,
            'native_capture_purpose_invalid',
        ),
        (
            type(nonce) is str and _NONCE.fullmatch(nonce) is not None,
            ValueError,
            'native_capture_nonce_invalid',
        ),
    )
    for passed, error_type, code in rules:
        if not passed:
            raise error_type(code)
    # Deadlines are looked at last: a huge int makes isfinite raise, and that must not come first.
    if not all(map(_deadline_ok, deadlines)):
        raise ValueError('native_capture_deadline_invalid')


def _ack_shape_ok(ack):
    if type(ack) is not dict or not all(type(key) is str for key in ack):
        return False
    if ack.keys() != _ACK_KEYS:
        return False
    texts_ok = all(type(ack[field]) is str for field in _ACK_TEXT_FIELDS)
    return texts_ok and all(type(ack[field]) is int for field in _ACK_NUMBER_FIELDS)


def _checked_ack(ack, frame, nonce):
    """Raise unless `ack` is exactly a well-formed answer to `frame`."""
    _require(_ack_shape_ok(ack), 'native_capture_ack_invalid')
    wanted = (
        ('version', 1),
        ('type', 'native_image_ack'),
        ('nonce', nonce),
        ('worker_birth', frame['worker_birth']),
        ('native_birth', frame['native_birth']),
    )
    matches = all(ack[field] == value for field, value in wanted)
    _require(matches and ack['decision'] in ('allow', 'deny'), 'native_capture_ack_invalid')
    _require(ack['decision'] == 'allow', 'native_capture_image_denied')


class NativeDebugInvocation:
    """Owns, asynchronously, exactly one call to the saved SDK anyio.open_process.

    The Process it returns is handed over unwrapped. This context has to outlive the SDK close,
    because its event pump must stay on the thread that created the child until the EXIT event has
    been continued. validate_create gets the real CreateProcess arguments, private to the worker;
    image_ack only gets borrowed numeric handles plus the closed nonce and birth fields.
    """

    def __init__(
        self,
        open_process,
        *,
        purpose,
        nonce,
        validate_create,
        image_ack,
        spawn_timeout=5,
        ack_timeout=8,
        drain_timeout=8,
    ):
        limits = (spawn_timeout, ack_timeout, drain_timeout)
        _check_contract(open_process, purpose, nonce, validate_create, image_ack, limits)
        self._launch = open_process
        self.validate_create = validate_create
        self._ack_callback = image_ack
        self.purpose = purpose
        self.nonce = nonce
        self._spawn_limit, self._ack_limit, self._drain_limit = limits
        # Read from outside: by the SDK adapter and by the tests.
        self.process = None
        self.created = False
        self.terminal = False
        # Where this owner is in its life.
        self._is_open = False
        self._consumed = False
        self._done = False
        self._create_restored = False
        # Set when the context is entered.
        self._api = None
        self._winapi = None
        self._original_create = None
        self._creator = None
        self._loop = None
        # Every task started here is settled before any handle is closed.
        self._opening = None
        self._event_pump = None
        self._ack_task = None
        self._closing_task = None
        self._started = []
        # Owned handles: the duplicated process and thread, file handles from debug events, and the
        # pair CreateProcess returned (ours only until it has gone back to the caller).
        self._copies = {'process': None, 'thread': None}
        self._file_refs = []
        self._returned = None
        self._given_back = False
        self._debug_refs = []
        # State of the debug event loop.
        self._unanswered = None
        self._saw_exit = False
        self._killed = False
        self._image_ok = False
        self._first_count = None
        self._rearm_count = None
        self._last_count = None
        self._failure = None
        self._pid = None
        self._tid = None

    @property
    def resume_counts(self):
        return self._first_count, self._rearm_count, self._last_count

    @property
    def owned_handle_count(self):
        still_ours = self._returned and not self._given_back
        returned = len(self._returned) if still_ours else 0
        copies = sum(1 for handle in self._copies.values() if handle)
        return copies + len(self._file_refs) + returned

    async def __aenter__(self):
        global _CURRENT_OWNER
        _require(not self._is_open and _CURRENT_OWNER is None, 'native_capture_scope_invalid')
        windows_isolated = os.name == 'nt' and sys.flags.isolated
        if not windows_isolated:
            raise NativeCaptureError('native_capture_isolated_windows_required')
        # Both helpers exist only on Windows, so they are loaded after the check above.
        from improvement_native_capture_win32 import backend
        import _winapi

        self._api = backend()
        self._winapi = _winapi
        self._creator = self._api.current_thread()
        self._loop = asyncio.get_running_loop()
        self._spawn_seen = asyncio.Event()
        self._halt = asyncio.Event()
        self._ready = asyncio.Event()
        self._original_create = _winapi.CreateProcess
        self._is_open = True
        _CURRENT_OWNER = self
        return self

    # ---------- small helpers ----------

    def _assert_creator(self):
        same_place = (
            self._is_open
            and self._api.current_thread() == self._creator
            and asyncio.get_running_loop() is self._loop
        )
        _require(same_place, 'native_capture_creator_thread_changed')

    def _track(self, coroutine):
        started = asyncio.create_task(coroutine)
        self._started.append(started)
        return started

    async def _within(self, awaited, timeout):
        done, _pending = await asyncio.wait((awaited,), timeout=timeout)
        _require(awaited in done, 'native_capture_deadline_exceeded')
        return awaited.result()

    async def _quietly(self, running):
        """Settle `running`. Once it has finished its error is ignored; while it still runs, it is not."""
        try:
            return await self._within(running, self._drain_limit)
        except (Exception, asyncio.CancelledError):
            if not running.done():
                raise
            return _SKIPPED

    def _process_ref(self):
        return self._copies['process'] or self._returned[0]

    def _thread_ref(self):
        return self._copies['thread'] or self._returned[1]

    # ---------- the CreateProcess patch ----------

    def _guarded_create(self, *args, **kwargs):
        # Nothing private from the dispatch goes into metadata or into an error.
        allowed = not (
            self._api.current_thread() != self._creator or self.created or self._halt.is_set()
        )
        _require(
            allowed and not kwargs and len(args) == _CREATE_ARITY,
            'native_capture_creation_refused',
        )
        flags = args[_FLAGS_AT]
        flags_ok = type(flags) is int and flags & _FLAGS == _FLAGS and not flags & _BREAKAWAY
        _require(flags_ok, 'native_capture_creation_refused')
        try:
            verdict = self.validate_create(args)
        except BaseException:
            raise NativeCaptureError('native_capture_dispatch_refused') from None
        _require(verdict is True, 'native_capture_dispatch_refused')
        process, thread, self._pid, self._tid = self._original_create(*args)
        self.created = True
        self._returned = (process, thread)
        self._spawn_seen.set()
        self._copies['process'] = self._api.duplicate(process)
        self._copies['thread'] = self._api.duplicate(thread)
        self._given_back = True
        return process, thread, self._pid, self._tid

    def _restore_create(self):
        if self._create_restored:
            return
        _require(self._winapi.CreateProcess == self._guarded_create, 'native_capture_patch_changed')
        self._winapi.CreateProcess = self._original_create
        self._create_restored = True

    async def open_process(self, *args, **kwargs):
        self._assert_creator()
        fresh = self._is_open and not self._consumed and not self._done
        _require(fresh, 'native_capture_single_invocation_required')
        self._consumed = True
        asked = kwargs.get('creationflags', 0)
        _require(
            type(asked) is int and not asked & _BREAKAWAY, 'native_capture_creation_flags_invalid'
        )
        launch_options = {**kwargs, 'creationflags': asked | _FLAGS}
        self._winapi.CreateProcess = self._guarded_create
        self._event_pump = self._track(self._run_events())
        self._opening = self._track(self._launch(*args, **launch_options))
        try:
            self.process = await self._within(self._opening, self._spawn_limit)
            self._restore_create()
            same_child = self.created and self.process.pid == self._pid
            _require(same_child, 'native_capture_spawn_identity_invalid')
            ready = self._track(self._ready.wait())
            await self._within(ready, self._spawn_limit + self._ack_limit)
            _require(self._image_ok, self._failure or 'native_capture_image_denied')
        except BaseException as problem:
            await self.aclose()
            if isinstance(problem, asyncio.CancelledError):
                raise
            raise NativeCaptureError(self._failure or 'native_capture_open_failed') from None
        return self.process

    # ---------- the debug loop ----------

    def _release_event(self, status=_DBG_CONTINUE):
        self._assert_creator()
        pending = self._unanswered
        _require(pending is not None, 'native_capture_pending_event_missing')
        self._api.continue_event(pending, status)
        self._unanswered = None
        if pending.code == _EXIT_PROCESS_EVENT:
            self._saw_exit = True

    def _take_event(self):
        self._assert_creator()
        debug_event = self._api.next_event()
        if debug_event is None:
            return None
        self._unanswered = debug_event
        _require(debug_event.pid == self._pid, 'native_capture_event_identity_invalid')
        if debug_event.code == _CREATE_PROCESS_EVENT:
            details = debug_event.data.create
            self._debug_refs.extend((details.process, details.thread))
            if details.file:
                self._file_refs.append(details.file)
        elif debug_event.code == _LOAD_DLL_EVENT and debug_event.data.dll.file:
            self._file_refs.append(debug_event.data.dll.file)
        return debug_event

    def _first_resume(self):
        # Runs once: the first resume lets the suspended child get as far as its CREATE event.
        self._assert_creator()
        if self._first_count is None:
            self._api.enable_kill()
            self._first_count = self._api.resume(self._thread_ref())
            _require(self._first_count == 1, 'native_capture_bootstrap_invalid')

    def _terminate_once(self):
        if self.created and not self._saw_exit and not self._killed:
            self._api.terminate(self._process_ref())
            self._killed = True

    async def _await_handle_signal(self):
        stop_at = time.monotonic() + self._drain_limit
        while not self._api.wait(self._process_ref()):
            _require(time.monotonic() < stop_at, 'native_capture_terminal_unproven')
            await asyncio.sleep(_POLL_SECONDS)
        self.terminal = True

    async def _drain_child(self):
        # Kill the child, keep continuing its debug events until EXIT, then wait on its handle.
        if self.terminal or not self.created:
            return
        self._first_resume()
        self._terminate_once()
        if self._unanswered:
            self._release_event()
        stop_at = time.monotonic() + self._drain_limit
        while not self._saw_exit:
            if self._take_event() is None:
                _require(time.monotonic() < stop_at, 'native_capture_debug_exit_unproven')
                await asyncio.sleep(_POLL_SECONDS)
            else:
                self._release_event()
        await self._await_handle_signal()

    def _frame_for(self, event):
        details = event.data.create
        api = self._api
        process_birth = api.birth(self._process_ref())
        thread_birth = api.birth(self._thread_ref(), True)
        handles_present = details.file and details.process and details.thread
        _require(handles_present, 'native_capture_create_handles_missing')
        matches_child = (
            api.process_id(details.process) == self._pid
            and api.birth(details.process) == process_birth
            and api.thread_owner(details.thread) == self._pid
            and api.thread_id(details.thread) == self._tid
            and api.birth(details.thread, True) == thread_birth
        )
        _require(matches_child, 'native_capture_create_handles_mismatch')
        values = (
            1,
            'native_create_held',
            self.nonce,
            os.getpid(),
            api.birth(api.current_process()),
            self._creator,
            self._pid,
            process_birth,
            self._tid,
            thread_birth,
            int(details.file),
            int(details.process),
            int(details.thread),
            self._first_count,
            True,
        )
        create_frame = dict(zip(_FRAME_FIELDS, values))
        _require(create_frame.keys() == _CREATE_KEYS, 'native_capture_frame_invalid')
        return create_frame

    def _resume_after_ack(self, child_thread):
        self._rearm_count = self._api.suspend(child_thread)
        _require(self._rearm_count == 0, 'native_capture_rearm_invalid')
        self._release_event()
        # Between the verified ACK and the last explicit resume nothing may be awaited.
        _require(not self._halt.is_set(), 'native_capture_ack_interrupted')
        self._last_count = self._api.resume(child_thread)
        _require(self._last_count == 1, 'native_capture_final_resume_invalid')
        self._image_ok = True
        self._ready.set()

    async def _await_ack(self, event):
        frame = self._frame_for(event)
        self._ack_task = self._track(self._ack_callback(dict(frame)))
        halt_watch = self._track(self._halt.wait())
        try:
            done, _pending = await asyncio.wait(
                (self._ack_task, halt_watch),
                timeout=self._ack_limit,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if self._halt.is_set() or self._ack_task not in done:
                self._ack_task.cancel()
                raise NativeCaptureError('native_capture_ack_interrupted')
            try:
                answer = self._ack_task.result()
            except BaseException:
                raise NativeCaptureError('native_capture_ack_failed') from None
            _checked_ack(answer, frame, self.nonce)
            self._resume_after_ack(event.data.create.thread)
        finally:
            halt_watch.cancel()
            with suppress(asyncio.CancelledError):
                await halt_watch

    def _answer_exception(self, event):
        # Our own breakpoints and single steps are swallowed; other exceptions go back unhandled.
        ours = event.data.exception.record.code in _BREAKPOINT_OR_STEP
        self._release_event(_DBG_CONTINUE if ours else _DBG_EXCEPTION_NOT_HANDLED)

    async def _handle(self, event):
        if event is None:
            await asyncio.sleep(_POLL_SECONDS)
        elif event.code == _CREATE_PROCESS_EVENT:
            await self._await_ack(event)
        elif event.code == _EXCEPTION_EVENT:
            self._answer_exception(event)
        else:
            self._release_event()

    async def _run_events(self):
        try:
            await self._spawn_seen.wait()
            self._first_resume()
            while not self._saw_exit and not self._halt.is_set():
                await self._handle(self._take_event())
            if not self._saw_exit:
                await self._drain_child()
            if self.created and not self.terminal:
                await self._await_handle_signal()
        except BaseException as failure:
            ours = type(failure) is NativeCaptureError
            self._failure = str(failure) if ours else 'native_capture_pump_failed'
            self._halt.set()
            try:
                await self._drain_child()
            except BaseException:
                pass  # Still owned: a later cleanup has to retry it or refuse.
        finally:
            self._ready.set()

    # ---------- cleanup ----------

    def _close_handles(self):
        while self._file_refs:
            self._api.close(self._file_refs[-1])
            self._file_refs.pop()
        for role, handle in self._copies.items():
            if handle:
                self._api.close(handle)
                self._copies[role] = None
        if not self._given_back:
            while self._returned:
                self._api.close(self._returned[-1])
                self._returned = self._returned[:-1]

    async def _stop_pump(self):
        child_never_came = not self.created and self._opening and self._opening.done()
        if child_never_came:
            self._event_pump.cancel()
        try:
            await self._within(self._event_pump, self._drain_limit)
        except asyncio.CancelledError:
            pass

    async def _teardown(self):
        global _CURRENT_OWNER
        self._assert_creator()
        self._halt.set()
        if self._ack_task and not self._ack_task.done():
            self._ack_task.cancel()
        if self._event_pump:
            await self._stop_pump()
        await self._drain_child()
        if self._opening:
            outcome = await self._quietly(self._opening)
            if outcome is not _SKIPPED:
                self.process = outcome
            if not self._create_restored:
                self._restore_create()
        proven = self._saw_exit and self.terminal
        _require(proven or not self.created, 'native_capture_terminal_unproven')
        if self.process is not None:
            await self._within(self._track(self.process.wait()), self._drain_limit)
            await self._within(self._track(self.process.aclose()), self._drain_limit)
        if self._ack_task:
            await self._quietly(self._ack_task)
        # The source and event handles are only let go after every task has settled.
        for leftover in self._started:
            if not leftover.done():
                leftover.cancel()
                await self._quietly(leftover)
        self._close_handles()
        self._done = True
        if _CURRENT_OWNER is self:
            _CURRENT_OWNER = None
        _UNRELEASED.discard(self)

    def _retain(self):
        _UNRELEASED.add(self)
        return NativeCaptureCleanupError(self)

    async def aclose(self):
        self._assert_creator()
        if self._done:
            return
        if self._closing_task is None or self._closing_task.done():
            self._closing_task = asyncio.create_task(self._teardown())
        # The cleanup is shielded. A cancel aimed at the caller is noted and raised after it ends.
        caller_cancelled = False
        # The attribute is read again on every turn: a later aclose may have started a new attempt.
        while not self._closing_task.done():
            try:
                await asyncio.shield(self._closing_task)
            except asyncio.CancelledError:
                caller_cancelled = True
            except BaseException:
                raise self._retain() from None
        if caller_cancelled:
            self._outcome_or_retain()
            raise asyncio.CancelledError

    def _outcome_or_retain(self):
        try:
            self._closing_task.result()
        except BaseException:
            raise self._retain() from None

    async def __aexit__(self, exc_type, exc, traceback):
        await self.aclose()
        if exc_type is None and self._failure:
            raise NativeCaptureError(self._failure)
        return False
