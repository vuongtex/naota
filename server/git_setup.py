"""Finds git on this machine and, when there is none, installs it.

Why this exists: the GitHub card on the Connections page used to stop at "git is missing", so an
owner on Windows could connect GitHub and still never clone anything. The owner asked for git to be
checked, and installed when absent, before connecting; the card's Connect button now goes through
this module.

What callers use:
    find()     path of a git that works, or "". Besides PATH it searches the folders installers
               write to, since a server started before git arrived still carries its old PATH. When
               git turns up there, its folder is put at the front of os.environ["PATH"], so every
               later git call from this process, and from its children, finds it too.
    plan()     the install methods that can run unattended here, best first:
                 Windows  winget at user scope, then the official Git for Windows installer with
                          /CURRENTUSER (same order as packaging/windows/bootstrap.ps1); neither
                          asks for admin rights.
                 macOS    Homebrew when available, then Apple's developer tools: `xcode-select
                          --install` brings up Apple's dialog and Naota waits until the owner
                          presses Install.
                 Linux    the distribution's package manager, only as root (Docker, most VPS) or
                          when sudo needs no password.
               An empty plan means Naota cannot install git here; manual() gives the command.
    start()    carries out the plan on a background thread (an install takes minutes); the
               dashboard polls state().

On macOS, /usr/bin/git is a stub that pops up Apple's install dialog when started. So that path is
treated as git only when `xcode-select -p` reports the developer tools, and it is never run to
test it."""

import contextlib
import functools
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import localefmt
import winproc

# On a slow line a package manager may need minutes; past this limit the step counts as failed.
INSTALL_TIMEOUT = 20 * 60
# How long the owner gets to accept Apple's dialog, plus the download that follows it.
XCODE_WAIT = 30 * 60
XCODE_POLL = 5
GFW_LATEST = 'https://api.github.com/repos/git-for-windows/git/releases/latest'
# The genuine installer is roughly 65 MB; anything smaller than this is an error page.
MIN_INSTALLER_BYTES = 20 * 1024 * 1024
MANUAL_URL = 'https://git-scm.com/downloads'

LINUX_INSTALL: dict[str, list[str]] = dict(
    (manager, words.split())
    for manager, words in (
        ('apt-get', 'apt-get install -y git'),
        ('dnf', 'dnf install -y git'),
        ('yum', 'yum install -y git'),
        ('apk', 'apk add --no-cache git'),
        ('pacman', 'pacman -S --noconfirm --needed git'),
        ('zypper', 'zypper --non-interactive install git'),
    )
)

# Registry keys holding PATH: the user's first, then the machine's.
_ENV_REGISTRY_KEYS = (
    'Environment',
    r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment',
)
_MAC_GIT_DIRS = (
    '/opt/homebrew/bin',
    '/usr/local/bin',
    '/Library/Developer/CommandLineTools/usr/bin',
)
_LINUX_GIT_DIRS = ('/usr/bin', '/usr/local/bin', '/bin')
_SILENT_FLAGS = (
    '/VERYSILENT',
    '/NORESTART',
    '/NOCANCEL',
    '/SP-',
    '/SUPPRESSMSGBOXES',
    '/CURRENTUSER',
)
_USER_AGENT = {'User-Agent': 'naota'}
_VERSION_LINE = re.compile(r'\s*git version\s+(\S+)')

_LOCK = threading.Lock()
_JOB: dict[str, Any] = dict(
    install='idle', method='', wait_user=False, error='', version='', started=0.0
)
# Remembered only once true: the developer tools may show up later but never go away.
_xcode_tools = {'ok': False}


class _Fail(Exception):
    """One install step failed. The message is the tool's own last output line, left untranslated."""


def _quiet_run(argv, **options):
    """subprocess.run that captures output, gives no stdin and opens no console window."""
    flags = winproc.no_window()
    return subprocess.run(
        argv, stdin=subprocess.DEVNULL, capture_output=True, creationflags=flags, **options
    )


def _probe(argv, **options):
    """Run a short check; None if it could not start or ran out of time."""
    result = None
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        result = _quiet_run(argv, **options)
    return result


# ---- where git is


def _windows_registry():
    """Python's winreg module, available on Windows only (None elsewhere)."""
    if os.name == 'nt':
        with contextlib.suppress(ImportError):
            import winreg

            return winreg
    return None


def _registry_path(winreg, hive, key_path: str) -> str:
    with contextlib.suppress(OSError):
        with winreg.OpenKey(hive, key_path) as key:
            return str(winreg.QueryValueEx(key, 'Path')[0] or '')
    return ''


def _windows_path_entries() -> list[str]:
    """The PATH a newly started Windows process would receive (user part, then machine part).

    Installers that ran after this server started changed the registry, not our os.environ."""
    winreg = _windows_registry()
    if winreg is None:
        return []
    hives = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    found: list[str] = []
    for hive, key_path in zip(hives, _ENV_REGISTRY_KEYS):
        raw = _registry_path(winreg, hive, key_path)
        found += [os.path.expandvars(part).strip() for part in raw.split(';') if part.strip()]
    return found


def _candidate_dirs() -> list[str]:
    """Folders installers place git in, which this process's PATH may be missing."""
    if os.name == 'nt':
        getenv = os.environ.get
        local_app_data = getenv('LOCALAPPDATA')
        program_dirs = [
            getenv(name) for name in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)')
        ]
        if local_app_data:
            program_dirs.append(os.path.join(local_app_data, 'Programs'))
        cmd_dirs = [os.path.join(top, 'Git', 'cmd') for top in program_dirs if top]
        return cmd_dirs + _windows_path_entries()
    if sys.platform == 'darwin':
        return [*_MAC_GIT_DIRS, '/usr/bin']
    return list(_LINUX_GIT_DIRS)


def _dev_tools_installed() -> bool:
    """Whether Apple's developer tools are present, which is what makes /usr/bin/git genuine.
    Git itself is never started for this."""
    if not _xcode_tools['ok']:
        reply = _probe(['xcode-select', '-p'], text=True, timeout=10)
        location = (reply.stdout or '').strip() if reply is not None else ''
        _xcode_tools['ok'] = bool(location) and reply.returncode == 0 and os.path.isdir(location)
    return _xcode_tools['ok']


def _is_real_git(path: str) -> bool:
    mac_stub = sys.platform == 'darwin' and os.path.realpath(path) == '/usr/bin/git'
    return _dev_tools_installed() if mac_stub else os.path.isfile(path)


def _prepend_to_path(folder: str) -> None:
    current = [part for part in os.environ.get('PATH', '').split(os.pathsep) if part]
    if os.path.normcase(folder) not in {os.path.normcase(part) for part in current}:
        os.environ['PATH'] = os.pathsep.join([folder, *current])


def find() -> str:
    """Path of a git that can be used, or "". This only looks at PATH and at files; it never
    starts git."""
    from_path = shutil.which('git')
    if from_path and _is_real_git(from_path):
        return from_path
    exe = 'git.exe' if os.name == 'nt' else 'git'
    for place in _candidate_dirs():
        path = os.path.join(place, exe)
        if os.path.isfile(path) and _is_real_git(path):
            _prepend_to_path(place)
            return path
    return ''


def available() -> bool:
    return find() != ''


def version(path: str = '') -> str:
    """The version `git --version` reports (for example "2.47.0.windows.2"), or "" when the output
    does not look like git."""
    git = path or find()
    reply = None
    if git:
        reply = _probe(
            [git, '--version'], text=True, encoding='utf-8', errors='replace', timeout=20
        )
    match = _VERSION_LINE.match(reply.stdout or '') if reply is not None else None
    return match.group(1) if match else ''


# ---- which install method


def _is_root() -> bool:
    effective_uid = getattr(os, 'geteuid', None)
    return effective_uid is not None and effective_uid() == 0


def _sudo_without_password() -> bool:
    """True for a sudo that asks no password: Naota must never block on a prompt nobody can see."""
    if shutil.which('sudo'):
        reply = _probe(['sudo', '-n', 'true'], timeout=10)
        return reply is not None and reply.returncode == 0
    return False


def _linux_package_manager() -> str:
    for manager in LINUX_INSTALL:
        if shutil.which(manager):
            return manager
    return ''


def _brew_path() -> str:
    for spot in (shutil.which('brew'), '/opt/homebrew/bin/brew', '/usr/local/bin/brew'):
        if spot and os.path.isfile(spot):
            return spot
    return ''


def plan() -> list[str]:
    """Install methods worth an attempt on this machine, best first. [] when Naota cannot install
    git by itself."""
    if os.name == 'nt':
        return ['winget', 'installer'] if shutil.which('winget') else ['installer']
    if sys.platform == 'darwin':
        # brew will not work when run as root.
        use_brew = bool(_brew_path()) and not _is_root()
        return ['brew', 'xcode'] if use_brew else ['xcode']
    manager = _linux_package_manager()
    allowed = bool(manager) and (_is_root() or _sudo_without_password())
    return [manager] if allowed else []


def manual() -> str:
    """The command to type by hand when Naota cannot install git itself."""
    if os.name == 'nt':
        return 'winget install -e --id Git.Git'
    if sys.platform == 'darwin':
        return 'xcode-select --install'
    command = LINUX_INSTALL[_linux_package_manager() or 'apt-get']
    return f'sudo {" ".join(command)}'


# ---- install steps


def _tail(text: str) -> str:
    """Last meaningful line of an installer's output. Progress bars redraw using \\r, so that also
    counts as a line break."""
    pieces = (piece.strip() for piece in re.split(r'[\r\n]+', str(text or '')))
    wordy = [piece for piece in pieces if piece and re.search(r'[A-Za-z]{3}', piece)]
    return wordy[-1][:300] if wordy else ''


def _run(argv: list[str], timeout: int = INSTALL_TIMEOUT, env: dict | None = None):
    """Run one install command and return (exit code, stdout then stderr). Raises _Fail."""
    options = {'text': True, 'encoding': 'utf-8', 'errors': 'replace', 'timeout': timeout}
    try:
        proc = _quiet_run(argv, env=env, **options)
    except FileNotFoundError:
        raise _Fail(f'{argv[0]}: not found')
    except subprocess.TimeoutExpired:
        program = os.path.basename(argv[0])
        raise _Fail(f'{program} ran over {timeout} s and was stopped')
    return proc.returncode, f'{proc.stdout or ""}\n{proc.stderr or ""}'


def _check(code: int, output: str, label: str) -> None:
    """A non-zero exit counts as failure only when git is still not found afterwards."""
    if code != 0 and not find():
        raise _Fail(_tail(output) or f'{label} exit {code}')


def _via_winget() -> None:
    # User scope needs no admin rights and no UAC prompt the owner might never notice. winget also
    # exits non-zero for "already installed", so find() decides success rather than the exit code.
    winget = shutil.which('winget') or 'winget'
    command = [winget, 'install', '-e', '--id', 'Git.Git', '--scope', 'user', '--silent']
    command.extend(('--accept-source-agreements', '--accept-package-agreements'))
    _check(*_run(command), 'winget')


def pick_asset(assets: list[dict[str, Any]], machine: str = '') -> dict[str, Any] | None:
    """Among release assets, the Git for Windows setup .exe for this CPU (portable builds and
    MinGit are skipped)."""
    cpu = (machine or platform.machine() or '').lower()
    build = 'arm64' if cpu in ('arm64', 'aarch64') else '64-bit'
    setup_name = re.compile(rf'^Git-[0-9.]+-{re.escape(build)}\.exe$')
    for asset in assets or []:
        if setup_name.match(str(asset.get('name') or '')):
            return asset
    return None


def _latest_installer_asset(httpx) -> dict:
    try:
        reply = httpx.get(
            GFW_LATEST,
            headers={'Accept': 'application/vnd.github+json', **_USER_AGENT},
            timeout=60,
            follow_redirects=True,
        )
        reply.raise_for_status()
        chosen = pick_asset(reply.json().get('assets') or [])
    except Exception as exc:  # noqa: BLE001 - network or JSON trouble ends as one readable failure
        raise _Fail(f'git-for-windows release: {exc}')
    if chosen:
        return chosen
    raise _Fail('git-for-windows release: no installer for this CPU')


def _download(httpx, url: str, target: Path) -> str:
    """Stream `url` into `target`; returns the sha256 hex digest of what was written."""
    hasher = hashlib.sha256()
    with httpx.stream('GET', url, headers=_USER_AGENT, timeout=120, follow_redirects=True) as resp:
        resp.raise_for_status()
        with open(target, 'wb') as out:
            for block in resp.iter_bytes(1 << 16):
                out.write(block)
                hasher.update(block)
    return hasher.hexdigest()


def _verify_and_install(httpx, asset: dict, setup_exe: Path) -> None:
    digest = _download(httpx, str(asset['browser_download_url']), setup_exe)
    if setup_exe.stat().st_size < MIN_INSTALLER_BYTES:
        raise _Fail('git installer download too small')
    expected = str(asset.get('digest') or '')
    if expected.startswith('sha256:') and expected.removeprefix('sha256:').lower() != digest:
        raise _Fail('git installer checksum does not match the release')
    _check(*_run([str(setup_exe), *_SILENT_FLAGS]), 'git installer')


def _via_official_installer() -> None:
    """Git for Windows from its GitHub release, installed silently for this user only
    (%LOCALAPPDATA%\\Programs\\Git)."""
    import httpx

    import config as cfgmod

    asset = _latest_installer_asset(httpx)
    cache_dir = Path(cfgmod.STATE_DIR, 'cache', 'git-installer')
    cache_dir.mkdir(parents=True, exist_ok=True)
    setup_exe = cache_dir / str(asset['name'])
    try:
        _verify_and_install(httpx, asset, setup_exe)
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, _Fail):
            raise
        raise _Fail(f'git installer: {exc}')
    finally:
        with contextlib.suppress(OSError):
            setup_exe.unlink()


def _via_brew() -> None:
    env = {**os.environ, 'NONINTERACTIVE': '1', 'HOMEBREW_NO_ENV_HINTS': '1'}
    _check(*_run([_brew_path(), 'install', 'git'], env=env), 'brew')


def _via_xcode() -> None:
    """Bring up Apple's developer tools dialog, then wait for the owner's yes and the download."""
    code, output = _run(['xcode-select', '--install'], timeout=60)
    if code != 0 and 'already installed' not in output.lower():
        raise _Fail(_tail(output) or f'xcode-select exit {code}')
    _set(wait_user=True)
    stop_at = time.time() + XCODE_WAIT
    while time.time() < stop_at:
        if find():
            break
        time.sleep(XCODE_POLL)
    else:
        raise _Fail('Apple developer tools were not installed in time')


def _install_linux(pm: str) -> None:
    sudo = [] if _is_root() else ['sudo', '-n']
    env = {**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'}
    install = [*sudo, *LINUX_INSTALL[pm]]
    code, output = _run(install, env=env)
    if pm == 'apt-get' and code != 0:
        # Fresh containers and VPS images often come with no package lists at all.
        _run([*sudo, 'apt-get', 'update'], env=env)
        code, output = _run(install, env=env)
    _check(code, output, pm)


_STEPS: dict[str, Callable[[], None]] = dict(
    winget=_via_winget, installer=_via_official_installer, brew=_via_brew, xcode=_via_xcode
)


def _runner(method: str) -> Callable[[], None]:
    if method not in LINUX_INSTALL:
        return _STEPS[method]
    return functools.partial(_install_linux, method)


# ---- the background job


def _set(**changes: Any) -> None:
    with _LOCK:
        _JOB.update(changes)


def _attempt(method: str) -> str | None:
    """Run one method. Returns None once git is installed, otherwise why it did not work."""
    _set(method=method, wait_user=False)
    try:
        _runner(method)()
    except _Fail as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001 - a broken step must not leave the job stuck
        return f'{method}: {exc}'
    git = find()
    if not git:
        return f'{method}: git still not found after the install'
    _set(install='ok', version=version(git), wait_user=False, error='')
    return None


def _try_methods(order: list[str]) -> None:
    last_reason = ''
    for method in order:
        outcome = _attempt(method)
        if outcome is None:
            break
        last_reason = outcome
    else:
        _set(install='failed', wait_user=False, error=last_reason or 'unknown')


def _worker(order: list[str]) -> None:
    try:
        _try_methods(order)
    except Exception as exc:  # noqa: BLE001
        _set(install='failed', wait_user=False, error=str(exc))


def _launch(order: list[str]) -> None:
    """Start a worker thread for `order`, unless an install is already in progress."""
    with _LOCK:
        if order and _JOB['install'] != 'installing':
            _JOB.update(
                install='installing',
                method=order[0],
                wait_user=False,
                error='',
                version='',
                started=time.time(),
            )
            worker = threading.Thread(
                target=_worker, args=(order,), name='git-install', daemon=True
            )
            worker.start()


def start() -> dict[str, Any]:
    """Start installing git unless it is already there or an install is running; returns state()."""
    if not available():
        _launch(plan())
    return state()


def state() -> dict[str, Any]:
    """What the dashboard shows. `install` is idle, installing, ok or failed, for this process's
    most recent attempt."""
    git = find()
    with _LOCK:
        snapshot = dict(_JOB)
    installing = snapshot['install'] == 'installing'
    view: dict[str, Any] = {
        'has_git': bool(git),
        'install': snapshot['install'],
        'method': snapshot['method'],
        'wait_user': bool(snapshot['wait_user']) and installing,
        'version': snapshot['version'],
        'manual': manual(),
        'manual_url': MANUAL_URL,
        'error': '',
    }
    # plan() is consulted only while git is missing, since on Linux it may run `sudo -n true`.
    view['can_install'] = bool(git) or installing or bool(plan())
    if snapshot['install'] == 'failed' and not git:
        view['error'] = localefmt.chu(
            'Chưa cài được git: {d}', 'Could not install git: {d}', d=snapshot['error']
        )
    return view
