"""server/winproc.py: a Windows Job object ends the child together with Naota, but leaves the
child's own children out of it.

Run it with: python tests/run.py winproc_job
(real processes are started on Windows; on other systems only the do-nothing path is checked)

Background (2026-12): on Windows the Browser page launches Chromium with a DevTools port on
127.0.0.1. Linux and macOS close the browser when its DevTools pipe goes away, so when Naota
crashed the browser went with it. Windows has no such link: the browser outlived Naota, still
signed in everywhere and still answering DevTools. browser_process.py therefore places the browser
in a kill-on-close job whose only handle Naota owns. However Naota ends, Windows closes that
handle and the browser dies with it. Chromium helper processes may end up outside the job
(Chromium assigns them jobs of its own, which Windows refuses to nest under ours); they quit as
soon as the browser is gone. test_browser_service.py "real browser", which CI runs on Windows too, covers
the part where pages keep loading.

On a real Windows machine this file runs in the CI job "Windows, newest Python (server starts)".
"""

from _paths import SERVER  # noqa: E402,F401
import os
import subprocess
import sys
import time

import winproc  # noqa: E402

red_labels = []

# Access asked for on the grandchild handle: SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION.
GRANDCHILD_ACCESS = 0x00100000 | 0x1000

# The child sleeps one second before it starts a grandchild, so the grandchild appears only after
# the child has joined the job. That mirrors Chromium, whose GPU, network and renderer helpers
# show up after Popen has returned.
CHILD_STEPS = (
    'import subprocess, sys, time',
    'time.sleep(1)',
    "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])",
    'print(c.pid, flush=True)',
    'time.sleep(120)',
)


def expect(label, passed, shown=''):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + (f'  [{shown}]' if shown else ''))
    red_labels.append(label)


class Kernel32:
    """The few kernel32 calls this test needs, declared with full types so that 64-bit handles
    survive the trip through ctypes intact."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w

        self._ctypes = ctypes
        self._bool_type = w.BOOL
        dll = ctypes.WinDLL('kernel32', use_last_error=True)
        signatures = {
            'OpenProcess': ([w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
            'WaitForSingleObject': ([w.HANDLE, w.DWORD], w.DWORD),
            'IsProcessInJob': ([w.HANDLE, w.HANDLE, ctypes.POINTER(w.BOOL)], w.BOOL),
            'CloseHandle': ([w.HANDLE], None),
        }
        for name, (arg_types, result_type) in signatures.items():
            fn = getattr(dll, name)
            fn.argtypes = arg_types
            if result_type is not None:
                fn.restype = result_type
        self.dll = dll

    def in_job(self, handle, job):
        answer = self._bool_type()
        if not self.dll.IsProcessInJob(handle, job, self._ctypes.byref(answer)):
            # When the call itself fails we report the error; it says nothing about membership.
            raise OSError(self._ctypes.get_last_error(), 'IsProcessInJob')
        return bool(answer.value)

    def still_running(self, handle):
        return self.dll.WaitForSingleObject(handle, 0) != 0


def exits_within(proc, seconds):
    give_up_at = time.monotonic() + seconds
    while proc.poll() is None:
        if time.monotonic() > give_up_at:
            return False
        time.sleep(0.05)
    return True


def check_non_windows():
    outcome = winproc.job_kill_on_close(object())
    expect('on other systems the job helper is a no-op', outcome is None)
    winproc.close_job(None)
    expect('closing a job that does not exist is a no-op', True)


def check_windows():
    k32 = Kernel32()
    child = subprocess.Popen(
        [sys.executable, '-c', '; '.join(CHILD_STEPS)],
        stdout=subprocess.PIPE,
        text=True,
        creationflags=winproc.no_window() | winproc.CREATE_NEW_PROCESS_GROUP,
    )
    open_job = None
    grand_pid = 0
    grand_handle = None
    try:
        open_job = winproc.job_kill_on_close(child)
        expect('on Windows the child gets a job', open_job is not None)
        expect(
            'the child is a member of that job',
            open_job is not None and k32.in_job(int(child._handle), open_job),
        )
        grand_pid = int(child.stdout.readline().strip() or 0)
        # Take the handle right away: a pid looked up later might already belong to someone else.
        if grand_pid:
            grand_handle = k32.dll.OpenProcess(GRANDCHILD_ACCESS, False, grand_pid)
        expect('the child started a process of its own', bool(grand_handle))
        # Leaving the job is intended and quiet: Chromium helpers sit in UI-restricted jobs that
        # cannot be nested under ours, so anything the child starts has to end up outside.
        expect(
            'the process started by the child is outside the job',
            bool(grand_handle) and not k32.in_job(grand_handle, open_job),
        )
        expect('as long as the job handle is open nothing gets killed', child.poll() is None)
        handle, open_job = open_job, None
        winproc.close_job(handle)
        expect('closing the job handle brings the child down', exits_within(child, 10))
    finally:
        if open_job is not None:
            winproc.close_job(open_job)
        if child.poll() is None:
            winproc.kill_tree(child.pid)
        if grand_handle:
            if k32.still_running(grand_handle):
                winproc.kill_tree(grand_pid)
            k32.dll.CloseHandle(grand_handle)


if os.name == 'nt':
    check_windows()
else:
    check_non_windows()

summary = f'FAIL - {len(red_labels)} check(s)' if red_labels else 'PASS - test_winproc_job'
print('\n' + summary)
raise SystemExit(1 if red_labels else 0)
