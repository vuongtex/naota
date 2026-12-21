"""Start child processes on Windows without a black console flashing up, and clean up process trees.

On Windows Naota is launched by `start-naota.vbs`, which leaves the server without a console.
Whenever a process with no console starts a console program (git, curl, node, python...), Windows
hands the child a fresh console window. The owner sees a black box pop up, take keyboard focus
and vanish, which reads like a crash ("switching tabs sometimes flashes a terminal and closes it").

The cure is the Windows-only `CREATE_NO_WINDOW` flag. Before this module every caller had its own
guard and got it wrong in one of two ways: it left the guard out (Substack curl, the update git,
reminder scripts), or it took the flag from `asyncio.subprocess`, which does not export it, so the
guard quietly came out as 0. With the flag defined here, and the canary
`tests/python/test_windows_no_console.py` watching, every subprocess call shares one flag."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys

# 0 on any system other than Windows, so it can be passed everywhere without harm.
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

# A NEW console, cut loose from the parent: for windows the owner should see (MCP sign-in) and for
# processes that have to keep running after the server stops (the updater).
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _is_windows() -> bool:
    # os.name is looked up every time so a test that patches it is honoured.
    return os.name == 'nt'


def no_window() -> int:
    """The `creationflags` value that keeps a child quiet on Windows; 0 everywhere else."""
    return CREATE_NO_WINDOW if _is_windows() else 0


def kwargs_no_window() -> dict:
    """The same flag as keyword arguments, for `asyncio.create_subprocess_exec` to pass on.

    Off Windows it is an empty dict. POSIX would accept `creationflags=0`, but omitting it keeps a
    meaningless flag out of the error logs there."""
    return {'creationflags': CREATE_NO_WINDOW} if _is_windows() else {}


def _taskkill_tree(pid: int) -> bool:
    command = ['taskkill', '/F', '/T', '/PID', str(pid)]
    with contextlib.suppress(Exception):
        subprocess.run(command, capture_output=True, timeout=10, creationflags=no_window())
        return True
    return False


def _kill_process_group(pid: int) -> bool:
    # Any failure (ProcessLookupError when the group is already gone or `pid` never led one,
    # AttributeError where os.getpgid is missing) means the group could not be swept.
    with contextlib.suppress(Exception):
        import signal

        # The server's own group must never go down together with the child.
        if pid != os.getpgid(0):
            os.killpg(pid, signal.SIGKILL)
            return True
    return False


def kill_tree(pid: int) -> bool:
    """Kill every process in the tree under `pid`, not only the launcher.

    It takes a bare pid because callers hold different handle types: an asyncio subprocess in
    `mcp_client.McpStdioSession`, a `subprocess.Popen` in `zalo_login`.

    What made this necessary: on Windows npx runs via `cmd.exe /c`, so killing the launcher left
    its node grandchild running and still holding a lock on its isolated home folder. On POSIX the
    same thing happens when the launcher exits first and its group keeps going.

    Returns True once the tree or group has been swept; on False the caller kills the launcher
    itself. A pid that never became a group leader (older spawns) has no group and also gives
    False."""
    sweep = _taskkill_tree if _is_windows() else _kill_process_group
    return sweep(pid)


# ---- Windows Job objects: a child that cannot outlive this process ----
_EXTENDED_LIMIT_INFO_CLASS = 9
_LIMIT_BREAKAWAY_OK = 0x0800
_LIMIT_SILENT_BREAKAWAY_OK = 0x1000
_LIMIT_KILL_ON_JOB_CLOSE = 0x2000


def _win32():
    """kernel32, with argument and result types set for the four functions used below."""
    import ctypes
    import ctypes.wintypes as wt

    lib = ctypes.WinDLL('kernel32', use_last_error=True)
    signatures = {
        'CreateJobObjectW': ([ctypes.c_void_p, wt.LPCWSTR], wt.HANDLE),
        'SetInformationJobObject': (
            [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD],
            wt.BOOL,
        ),
        'AssignProcessToJobObject': ([wt.HANDLE, wt.HANDLE], wt.BOOL),
        'CloseHandle': ([wt.HANDLE], wt.BOOL),
    }
    for name, (args, result) in signatures.items():
        func = getattr(lib, name)
        func.argtypes = args
        func.restype = result
    return lib


def _extended_limits_struct():
    """The ctypes layout of JOBOBJECT_EXTENDED_LIMIT_INFORMATION."""
    from ctypes import Structure, c_int64, c_size_t, c_uint32, c_uint64

    class BasicLimits(Structure):
        _fields_ = [
            ('PerProcessUserTimeLimit', c_int64),
            ('PerJobUserTimeLimit', c_int64),
            ('LimitFlags', c_uint32),
            ('MinimumWorkingSetSize', c_size_t),
            ('MaximumWorkingSetSize', c_size_t),
            ('ActiveProcessLimit', c_uint32),
            ('Affinity', c_size_t),
            ('PriorityClass', c_uint32),
            ('SchedulingClass', c_uint32),
        ]

    kinds = ('Read', 'Write', 'Other')
    counters = [
        (f'{kind}{what}Count', c_uint64) for what in ('Operation', 'Transfer') for kind in kinds
    ]

    class IoCounters(Structure):
        _fields_ = counters

    class ExtendedLimits(Structure):
        _fields_ = [
            ('BasicLimitInformation', BasicLimits),
            ('IoInfo', IoCounters),
            ('ProcessMemoryLimit', c_size_t),
            ('JobMemoryLimit', c_size_t),
            ('PeakProcessMemoryUsed', c_size_t),
            ('PeakJobMemoryUsed', c_size_t),
        ]

    return ExtendedLimits


def _checked(ok, call_name: str) -> None:
    if not ok:
        from ctypes import get_last_error

        raise OSError(get_last_error(), call_name)


def _limit_and_assign(api, job, proc) -> None:
    """Give the job its kill-on-close limits, then move `proc` into it."""
    from ctypes import byref, sizeof

    limits = _extended_limits_struct()()
    limits.BasicLimitInformation.LimitFlags = (
        _LIMIT_KILL_ON_JOB_CLOSE | _LIMIT_BREAKAWAY_OK | _LIMIT_SILENT_BREAKAWAY_OK
    )
    ok = api.SetInformationJobObject(job, _EXTENDED_LIMIT_INFO_CLASS, byref(limits), sizeof(limits))
    _checked(ok, 'SetInformationJobObject')
    # Popen stores the Windows process handle in `_handle`; a pid would need OpenProcess and may
    # already belong to another process.
    assigned = api.AssignProcessToJobObject(job, int(proc._handle))  # noqa: SLF001
    _checked(assigned, 'AssignProcessToJobObject')


def job_kill_on_close(proc) -> 'object | None':
    """Windows only: put `proc` (a subprocess.Popen) into a new Job object that kills it as soon
    as the job's last handle is closed.

    That handle is held by THIS process, so the child goes too when Naota crashes or is ended from
    Task Manager, where no shutdown hook gets to run. Only `proc` itself is kept in the job;
    anything it starts breaks away silently. Browsers place their helper processes in jobs with
    UI limits, which Windows refuses to nest inside another job, so keeping them would stop pages
    from opening. They quit by themselves once their browser has gone.

    The returned handle must be kept for as long as the child should live and then passed to
    close_job(). None comes back off Windows or when Windows says no (the reason goes to stderr),
    and the caller simply carries on as before."""
    if not _is_windows():
        return None
    unfinished = []
    try:
        api = _win32()
        job = api.CreateJobObjectW(None, None)
        unfinished.append(job)
        _checked(job, 'CreateJobObjectW')
        _limit_and_assign(api, job, proc)
        unfinished.clear()
        return job
    except Exception as e:  # noqa: BLE001 - only a safety net; the child has to run regardless
        print(f'[winproc] no job object: {e}', file=sys.stderr)
        return None
    finally:
        # A handle made but not fully set up is closed here, after the reason has been printed.
        for leftover in filter(None, unfinished):
            close_job(leftover)


def close_job(job) -> None:
    """Close a handle from job_kill_on_close() exactly once; closing the last one kills whatever
    is still inside the job. Windows hands closed handle numbers out again at once, so callers
    must drop their own reference first, or a second close might hit an unrelated handle."""
    if job and _is_windows():
        with contextlib.suppress(Exception):
            _win32().CloseHandle(job)
