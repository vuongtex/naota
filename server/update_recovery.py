"""What an update needs to survive a power cut: a note on disk, and a sure answer to "is git alive?".

While the updater rewrites the code it keeps `.naota-update/` in the install folder: a note saying
how far it got, and copies of the few files needed to go back. The copies matter because the code in
server/ may be half written, or a release that does not start. The updater holds a lock on the note
for as long as it lives, and the system frees that lock when the process dies, so:

- no folder: nothing was cut short;
- folder, note locked: an update is running right now, keep out;
- folder, note free: the update was cut short. `updater.py --resume` finishes the way back, or, when
  the new release was in place but not yet seen running, has it checked again.

Standard library only, like updater.py."""

import contextlib
import json
import os
import shutil
import subprocess
from pathlib import Path

FOLDER = '.naota-update'
_HERE = Path(__file__).resolve().parent
_TOOLS = ('update_state.py', 'winproc.py', 'update_recovery.py', 'updater.py')
# Far past the end of the note: Windows byte locks also stop reads of the bytes they cover.
_LOCK_AT = 1 << 30

_held = None  # (folder, open file) while this process owns the note


def _lock(file) -> bool:
    try:
        if os.name == 'nt':
            import msvcrt

            file.seek(_LOCK_AT)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _write_through(path, data: bytes):
    with open(path, 'wb') as sink:
        sink.write(data)
        sink.flush()
        os.fsync(sink.fileno())


def _take(folder) -> bool:
    """Open and lock the note in `folder`; False when a live updater owns it."""
    global _held
    file = open(folder / 'note.jsonl', 'a+b')  # noqa: SIM115 - held open on purpose
    if not _lock(file):
        file.close()
        return False
    _held = (folder, file)
    return True


def start(root, state_dir, english=False, **facts) -> bool:
    """Begin a note for the update that is about to touch the code. False: carry on without one."""
    folder = Path(root) / FOLDER
    try:
        folder.mkdir(exist_ok=True)
        if not _take(folder):
            return False
        _held[1].truncate(0)
        # config.py is the one import that drags the whole app's settings in; the copies only need
        # the folder it names, and the language of the screen (see updater._say).
        stub = f'from pathlib import Path\n\nSTATE_DIR = Path({str(state_dir)!r})\n'
        stub += f'ENGLISH = {bool(english)}\n'
        _write_through(folder / 'config.py', stub.encode('utf-8'))
        for name in _TOOLS:
            _write_through(folder / name, (_HERE / name).read_bytes())
    except OSError:
        finish()
        return False
    record(**facts)
    return True


def record(**facts):
    """Add facts to the note, on disk before this returns. Does nothing without a note."""
    if _held is None:
        return
    with contextlib.suppress(OSError):
        file = _held[1]
        file.write(json.dumps(facts).encode('utf-8') + b'\n')
        file.flush()
        os.fsync(file.fileno())


def take_unfinished(root) -> 'dict | None':
    """The facts of an update that was cut short, now owned by this process; None when there is
    none or its updater is still alive."""
    folder = Path(root) / FOLDER
    if _held is not None or not folder.is_dir():
        return None
    try:
        if not _take(folder):
            return None
        _held[1].seek(0)
        lines = _held[1].read().splitlines()
    except OSError:
        release()
        return None
    facts = {}
    for line in lines:
        with contextlib.suppress(ValueError, TypeError):  # the last line may be cut in half
            facts.update(json.loads(line))
    return facts


def release():
    """Let go of the note but keep it, so that the next start tries again."""
    global _held
    if _held is not None:
        with contextlib.suppress(OSError):
            _held[1].close()
        _held = None


def finish():
    """The code tree is whole again: remove the note and the copies. Only a note of our own."""
    if _held is None:
        return
    folder = _held[0]
    record(stage='over')  # in case a virus scanner keeps the folder from going away
    release()
    shutil.rmtree(folder, ignore_errors=True)


def closed_by_everyone(path) -> bool:
    """Windows: the file exists and no process has it open. False when that cannot be told."""
    if os.name != 'nt':
        return False
    import ctypes
    import ctypes.wintypes as wt

    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.restype = wt.HANDLE
    api.CreateFileW.argtypes = [
        wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE
    ]  # fmt: skip
    api.CloseHandle.argtypes = [wt.HANDLE]
    # GENERIC_READ, shared with nobody, OPEN_EXISTING: refused while anyone holds the file.
    handle = api.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
    if handle in (None, wt.HANDLE(-1).value):
        return False
    api.CloseHandle(handle)
    return True


# ----- is any git running? -----


def _names_windows() -> list:
    import ctypes
    import ctypes.wintypes as wt

    class Entry(ctypes.Structure):
        _fields_ = [
            ('dwSize', wt.DWORD),
            ('cntUsage', wt.DWORD),
            ('th32ProcessID', wt.DWORD),
            ('th32DefaultHeapID', ctypes.c_size_t),
            ('th32ModuleID', wt.DWORD),
            ('cntThreads', wt.DWORD),
            ('th32ParentProcessID', wt.DWORD),
            ('pcPriClassBase', wt.LONG),
            ('dwFlags', wt.DWORD),
            ('szExeFile', wt.WCHAR * 260),
        ]

    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateToolhelp32Snapshot.restype = wt.HANDLE
    for walk in (api.Process32FirstW, api.Process32NextW):
        walk.argtypes = [wt.HANDLE, ctypes.POINTER(Entry)]
    api.CloseHandle.argtypes = [wt.HANDLE]
    snapshot = api.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, wt.HANDLE(-1).value):
        raise OSError(ctypes.get_last_error(), 'CreateToolhelp32Snapshot')
    names = []
    try:
        entry = Entry(dwSize=ctypes.sizeof(Entry))
        more = api.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.append(entry.szExeFile.lower().removesuffix('.exe'))
            more = api.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        api.CloseHandle(snapshot)
    return names


def _names_posix() -> list:
    listed = subprocess.run(
        ['ps', '-A', '-o', 'stat=', '-o', 'comm='],
        capture_output=True,
        text=True,
        errors='replace',
        timeout=10,
        check=True,
        creationflags=0,
    )
    rows = (row.split(None, 1) for row in listed.stdout.splitlines())
    # A zombie has ended already and holds nothing.
    return [os.path.basename(r[1].strip()) for r in rows if len(r) == 2 and 'Z' not in r[0]]


def git_running() -> 'bool | None':
    """Whether any git runs on this machine; None when that cannot be told.

    Any git counts, whatever folder it works in: the folder of another process cannot be read
    reliably everywhere, and being wrong here would pull the lock from under a live git."""
    try:
        names = _names_windows() if os.name == 'nt' else _names_posix()
    except Exception:  # noqa: BLE001 - "cannot tell" is an answer the caller handles
        return None
    return 'git' in names if names else None
