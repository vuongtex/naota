"""Repairs, before anything else loads, an update that an OLD updater left half way in a power cut.

Updaters from 1.187.0 on keep their own note in .naota-update/ (update_recovery.py). The one of
1.186.0 and before does not: cut while git replaces the files, it leaves a mix of two releases that
may not start. All it leaves is update_state.json and git's lock. This file turns those into the
note, takes the recovery tools whole from the new release's commit (git had stored that before it
touched any file) and lets them do the work.

It runs from start-naota.vbs (a copy in .venv/, see there), or, while that is still the old one, on
the first import by the server: main.py and config.py both import it, and it sorts before both, so
git writes it first. That is why it stands alone: standard library only, nothing from server/.
Windows only. The recovery itself deletes git's lock only when no git runs on this PC."""

import contextlib
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / '.naota-update'
STATE_DIR = Path(os.getenv('NAOTA_STATE_DIR') or ROOT / 'server')
TOOLS = ('update_state.py', 'winproc.py', 'update_recovery.py', 'updater.py')
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
# An update older than this no longer counts as running, as for the Update button and the watchdog.
STUCK_S = 15 * 60
PLACED = ('installing', 'restarting', 'health_check')


def _git(*args) -> 'bytes | None':
    with contextlib.suppress(OSError):
        done = subprocess.run(
            ['git', *args],
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            creationflags=NO_WINDOW,
        )
        if done.returncode == 0:
            return done.stdout
    return None


def _text(*args) -> str:
    return (_git(*args) or b'').decode('utf-8', 'replace').strip()


def _started_at(state) -> float:
    with contextlib.suppress(TypeError, ValueError):
        return datetime.datetime.fromisoformat(state.get('started_at')).timestamp()
    return 0.0


def _logon_time() -> float:
    """When this Windows session began. "Shut down" with Fast Startup does not restart the system
    clock of _boot_time, but it ends the session, and with it every program the owner had running."""
    import ctypes

    api = ctypes.WinDLL('wtsapi32')
    data, size = ctypes.c_void_p(), ctypes.c_ulong()
    api.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    ask = (None, ctypes.c_ulong(-1).value, 24, ctypes.byref(data), ctypes.byref(size))  # 24: WTSSessionInfo
    if not api.WTSQuerySessionInformationW(*ask):
        return 0.0
    # WTSINFOW ends with LogonTime and CurrentTime, two FILETIMEs.
    logon = int.from_bytes(ctypes.string_at(data, size.value)[-16:-8], 'little')
    api.WTSFreeMemory(data)
    return logon / 1e7 - 11_644_473_600 if logon else 0.0


def _boot_time() -> float:
    """When this PC was last switched on, 0 when that cannot be told."""
    boot = 0.0
    with contextlib.suppress(Exception):
        import ctypes

        ticks = ctypes.windll.kernel32.GetTickCount64
        ticks.restype = ctypes.c_uint64
        boot = time.time() - ticks() / 1000
    with contextlib.suppress(Exception):
        boot = max(boot, _logon_time())
    return boot


def _surely_dead(started) -> bool:
    """The updater cannot be alive: it began before this PC was switched on, or far too long ago."""
    return bool(started) and (started < _boot_time() - 5 or time.time() - started > STUCK_S)


def _written_since(path, started) -> bool:
    with contextlib.suppress(OSError):
        return path.stat().st_mtime >= started - 2
    return False


def _update_stash(started) -> str:
    """The stash this update made of the owner's edits, '' when it made none."""
    parts = _text('log', '-1', '--format=%H %ct %s', 'refs/stash', '--').split(' ', 2)
    ours = len(parts) == 3 and parts[2].endswith('naota-auto-update') and int(parts[1]) >= started - 2
    return parts[0] if ours else ''


def _facts(state) -> 'dict | None':
    """What the note would have said, None when there is nothing to repair or it is not certain."""
    phase, old_sha, started = state.get('phase'), state.get('old_sha'), _started_at(state)
    if phase not in ('pulling', 'rolling_back', *PLACED) or not old_sha or not _surely_dead(started):
        return None
    head, new_sha = _text('rev-parse', 'HEAD'), _text('rev-parse', '-q', '--verify', 'FETCH_HEAD^{commit}')
    fetched = ROOT / _text('rev-parse', '--git-path', 'FETCH_HEAD')
    if not head or not new_sha or new_sha == old_sha or not _written_since(fetched, started):
        return None
    lock = ROOT / _text('rev-parse', '--git-path', 'index.lock')
    locked = lock.exists()
    if locked and lock.stat().st_mtime >= _boot_time() - 5:
        return None  # made since this PC was switched on: some git may still be at work with it
    stash = _update_stash(started)
    facts = {'old_sha': old_sha, 'new_sha': new_sha, 'oid': new_sha, 'stash': stash, 'port': _port()}
    if phase == 'rolling_back':
        if head == new_sha or (head == old_sha and (locked or stash)):
            return {**facts, 'stage': 'rolling_back', 'cause': state.get('cause')}
        return None
    if head == old_sha:
        if phase == 'pulling' and (locked or stash):
            return {**facts, 'stage': 'merging'}
        return None
    if head != new_sha:
        return None  # the owner's own commits, or a checkout that has moved on
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    if state.get('last_good_version') == version:
        return None  # it has already run here, and a release that runs is never taken back
    edited = bool(_text('status', '--porcelain', '--untracked-files=no'))
    if phase in PLACED or edited or not stash:
        # The old updater had put the edits back already, or could not: then they stay in the stash.
        facts.update(restored=bool(stash) and edited, stash_note='')
    return {**facts, 'stage': 'merged'}


def _port() -> str:
    port = os.getenv('NAOTA_PORT')
    if not port:
        with contextlib.suppress(OSError):
            for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
                name, _, value = line.partition('=')
                if name.strip() == 'NAOTA_PORT':
                    port = value.split('#')[0].strip().strip('"\'')
    return port or '7777'


def _english() -> bool:
    with contextlib.suppress(OSError, ValueError, AttributeError):
        settings = json.loads((STATE_DIR / 'settings.json').read_text(encoding='utf-8'))
        return (settings.get('locale') or {}).get('ui_lang') not in ('', None, 'vi')
    return False


def _write_through(name, data: bytes):
    with open(FOLDER / name, 'wb') as sink:
        sink.write(data)
        sink.flush()
        os.fsync(sink.fileno())


def prepare() -> str:
    """Write the note and the tools for `updater.py --resume`; the stage, '' when nothing is wrong."""
    try:
        state = json.loads((STATE_DIR / 'update_state.json').read_text(encoding='utf-8'))
        note = FOLDER / 'note.jsonl'
        if note.exists() and note.stat().st_size:
            return ''  # a newer updater's own note is better than anything guessed here
        facts = _facts(state)
        tools = {name: _git('show', f'{facts["new_sha"]}:server/{name}') for name in TOOLS} if facts else {}
        if not facts or not all(tools.values()):
            return ''
        added = _text('diff', '--name-only', '-z', '--no-renames', '--diff-filter=A', facts['old_sha'], facts['new_sha'])
        facts['added'] = {rel: False for rel in added.split('\0') if rel}
        FOLDER.mkdir(exist_ok=True)
        stub = f'from pathlib import Path\n\nSTATE_DIR = Path({str(STATE_DIR.resolve())!r})\nENGLISH = {_english()}\n'
        for name, data in {**tools, 'config.py': stub.encode('utf-8')}.items():
            _write_through(name, data)
        _write_through('note.jsonl', json.dumps(facts).encode('utf-8') + b'\n')
        return facts['stage']
    except (OSError, ValueError, AttributeError):
        return ''


def _is_server() -> bool:
    if os.name != 'nt' or not sys.argv or not sys.argv[0]:
        return False
    with contextlib.suppress(OSError):
        return Path(sys.argv[0]).resolve() == ROOT / 'server' / 'main.py'
    return False


def _repair_from_server():
    """The old start-naota.vbs has started a half-replaced server: repair, then start afresh."""
    if not prepare():
        return
    quiet = {
        'cwd': str(ROOT),
        'stdin': subprocess.DEVNULL,
        'stdout': subprocess.DEVNULL,
        'stderr': subprocess.DEVNULL,
    }
    subprocess.run([sys.executable, str(FOLDER / 'updater.py'), '--resume'], creationflags=NO_WINDOW, **quiet)
    if (FOLDER / 'note.jsonl').exists():
        return  # not repaired (git may be busy): carry on, the next start tries again
    subprocess.Popen(['wscript.exe', '//nologo', str(ROOT / 'start-naota.vbs')], creationflags=NO_WINDOW, **quiet)
    os._exit(0)


if __name__ == '__main__':
    prepare()
elif _is_server():
    _repair_from_server()
