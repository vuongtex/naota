#!/usr/bin/env python
"""Stand-alone updater for a Naota installed from a git checkout.

The server launches it DETACHED, so it keeps going while the server it updates goes down:

    python updater.py --old-sha <sha> --old-version <v> --target <v> --port <p> --server-pid <pid>

Order of work: stop the server, fetch and merge the release (local edits are stashed first), pip
install, start, wait for /health. A release branch that starts over from a new root commit (no
common commit with HEAD) is switched to with `git reset --keep`, only when the install has no
commits of its own and no untracked or ignored file in the way (switch_to_new_history). If /health
never answers, the checkout is reset to <old-sha>, pip runs again and the old server is started:
an automatic rollback.

How the server is stopped and started depends on the platform (`service_mode`):
- windows: the stop/start .bat and .vbs scripts;
- systemd: systemctl (or a signal, when the unit runs as a normal user);
- launchd: a Mac with a KeepAlive job. The PID is NOT killed; `launchctl kickstart -k` swaps the
  process, see has_launchd_job;
- nohup: no service manager (a Mac without the job, a Linux without systemd). The PID is killed
  and uvicorn is started again in the background.

Standard library only, so the updater still runs when the new release broke a dependency."""

import argparse, datetime, hashlib, os, re, shutil, signal, subprocess, sys, time, urllib.request  # noqa: E401
import traceback
from contextlib import suppress
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
# Our own folder first: with --resume this is the copy in .naota-update/, and server/ may be broken.
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / 'server')]
import update_recovery  # noqa: E402
import update_state as us  # noqa: E402
import winproc  # noqa: E402

# Started detached, the updater owns no console. On Windows a console-less process that runs a
# console program (git, pip, systemctl...) makes the system open a fresh window for that child, so
# the screen would flash black for the whole update. Every call below therefore passes this flag.
# The two exceptions on purpose are the starts of Naota itself: that process must outlive us.
_NO_WINDOW = winproc.no_window()

# The same official release branch that /version in main.py checks.
_RELEASE = ('https://github.com/vuongtex/naota.git', 'main')
_PORCELAIN = ['git', 'status', '--porcelain', '--untracked-files=no']
_PIP_ARGS = ('-m', 'pip', 'install', '-r', 'requirements.txt', '-q', '--prefer-binary')
_DEFAULT_PORT = '7777'


def _timestamp():
    return datetime.datetime.now().isoformat(timespec='seconds')


def _say(vi, en):
    """A sentence for the update screen, in the machine's interface language (`locale.ui_lang`).

    `localefmt` is imported late and any failure is swallowed: the code tree may be half way
    between two releases while we run, and a broken import must fall back to Vietnamese rather
    than break the update."""
    sentence = vi
    with suppress(Exception):
        import config

        if hasattr(config, 'ENGLISH'):  # the small config.py that update_recovery.start wrote
            return en if config.ENGLISH else vi
        import localefmt

        sentence = localefmt.chu(vi, en)
    return sentence


def _still_stashed(stash_oid):
    short = stash_oid[:12]
    vi = f'Bản sao sửa đổi {short} vẫn trong git stash.'
    return _say(vi, f'The copy of your changes {short} is still in git stash.')


def _no_worker_text():
    return _say(
        'Không chạy được updater độc lập; Naota vẫn được giữ nguyên. ',
        'Could not start an independent updater; Naota has been left running. ',
    )


def _fail(result, error, phase='error'):
    """Write the final state of a failed run."""
    us.write_state({'phase': phase, 'result': result, 'error': error, 'finished_at': _timestamp()})


def log(msg):
    """Print one timestamped line and append it to update.log (a log that cannot be written is
    skipped: the update itself matters more)."""
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    # The console may be closed, full, or unable to print Vietnamese; none of that may stop an update
    # that has already stopped the server.
    with suppress(Exception):
        print(line, flush=True)
    with suppress(Exception):
        with open(us.STATE_DIR / 'update.log', 'a', encoding='utf-8') as sink:
            sink.write(line + '\n')


def run(cmd):
    """Run one command in the checkout, logged; a failure logs its exit code and first 500 chars.

    It never raises: a program that cannot be run at all is a failed step (rc 127), and output is
    read as UTF-8 (git's own encoding) with odd bytes replaced. An exception here used to end the
    updater while the server was stopped. A download that stalls for two minutes fails too, and git
    never waits for a password nobody can type."""
    log('$ ' + ' '.join(cmd))
    environment = {
        'GIT_TERMINAL_PROMPT': '0',
        'GCM_INTERACTIVE': 'never',
        'GIT_HTTP_LOW_SPEED_LIMIT': '100',
        'GIT_HTTP_LOW_SPEED_TIME': '120',
        **os.environ,
    }
    try:
        finished = subprocess.run(
            cmd,
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=environment,
            creationflags=_NO_WINDOW,
        )
    except OSError as exc:
        finished = subprocess.CompletedProcess(cmd, 127, '', f'{type(exc).__name__}: {exc}')
    if finished.returncode:
        output = (finished.stderr or finished.stdout or '').strip()
        log(f'  (rc={finished.returncode}) {output[:500]}')
    return finished


def venv_python():
    """The checkout's own .venv interpreter, or the one running us when there is none."""
    own = ROOT / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    return str(own) if own.exists() else sys.executable


# ----- which service manager runs this install -----


def _own_cgroup():
    """/proc/self/cgroup, '' where it cannot be read (not Linux, a locked-down container)."""
    with suppress(OSError):
        return Path('/proc/self/cgroup').read_text(encoding='utf-8')
    return ''


def systemd_service_name(env_name=None, cgroup=None):
    """The unit of this install, also when it was installed under a custom name."""
    configured = os.getenv('NAOTA_NAME', '') if env_name is None else env_name
    if configured and re.fullmatch(r'[A-Za-z0-9._-]+', configured):
        return configured
    groups = _own_cgroup() if cgroup is None else cgroup
    found = re.search(r'(?:^|/)([A-Za-z0-9._-]+)\.service(?:/|$)', groups or '', re.MULTILINE)
    return found.group(1) if found else 'naota'


def _probe(command, timeout=None):
    """Run a read-only helper (systemctl, launchctl, lsof, journalctl) without a window. None when
    the program cannot be run at all (missing, timed out...)."""
    with suppress(Exception):
        return subprocess.run(
            command, capture_output=True, text=True, creationflags=_NO_WINDOW, timeout=timeout
        )
    return None


def has_systemd():
    unit_file = systemd_service_name() + '.service'
    wanted = re.compile('^' + re.escape(unit_file) + r'\s', re.MULTILINE)
    listing = _probe(['systemctl', 'list-unit-files'])
    return (
        listing is not None
        and listing.returncode == 0
        and wanted.search(listing.stdout or '') is not None
    )


LAUNCHD_LABEL = os.getenv('NAOTA_LAUNCHD_LABEL', 'com.naota.os')


def _launchd_job_target():
    return 'gui/' + str(os.getuid()) + '/' + LAUNCHD_LABEL


def launchd_plist_path(home=None):
    """The LaunchAgent plist of this install; None when missing or written for another checkout."""
    agents = Path(home or Path.home()) / 'Library' / 'LaunchAgents'
    plist = agents / (LAUNCHD_LABEL + '.plist')
    body = ''
    with suppress(OSError):
        body = plist.read_text(encoding='utf-8', errors='replace')
    # A plist that does not name our server folder belongs to another checkout.
    return plist if str(ROOT / 'server') in body else None


def has_launchd_job():
    """On a Mac where launchd runs Naota (a KeepAlive job) every restart MUST go through launchd.

    Lesson learned: the updater killed the server PID, KeepAlive respawned it at once while the
    updater also started its own uvicorn, and the two fought over port 7777 ("[Errno 48] address
    already in use" all over naota.log). The job label can be changed with NAOTA_LAUNCHD_LABEL
    (com.naota.os by default)."""
    if sys.platform != 'darwin':
        return False
    printed = None
    # Building the target needs os.getuid, which some platforms lack.
    with suppress(Exception):
        printed = _probe(['launchctl', 'print', _launchd_job_target()])
    if printed is not None and printed.returncode == 0:
        return True
    # 2026-11-19: `launchctl print` fails when we run outside the login session (from a remote
    # shell, say). We then fell back to nohup and started a uvicorn unknown to launchd, which sat
    # on port 7777 for 8 days while the KeepAlive copy failed to bind every 10 s. Finding our own
    # plist on disk is proof enough that launchd owns this install.
    return launchd_plist_path() is not None


def service_mode(osname=None, systemd=None, launchd=None):
    """How the server is stopped and started here: windows, systemd, launchd or nohup. A Mac
    without a launchd job and a Linux without systemd both use nohup (kill the PID, start uvicorn)."""
    if (osname or os.name) == 'nt':
        return 'windows'
    under_launchd = has_launchd_job() if launchd is None else launchd
    if under_launchd:
        return 'launchd'
    under_systemd = has_systemd() if systemd is None else systemd
    return 'systemd' if under_systemd else 'nohup'


# ----- processes -----


def _poll(check, timeout_s, pause):
    """Call `check` every `pause` seconds until it is true (True) or `timeout_s` passed (False)."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if check():
            return True
        time.sleep(pause)
    return False


def _process_exists(pid):
    # Signal 0 delivers nothing; it only asks whether the process exists.
    return _send(pid, 0)


def _send(pid, signum):
    """Deliver a signal; False when the process is already gone (or not ours)."""
    with suppress(OSError):
        os.kill(pid, signum)
        return True
    return False


def _kill_pid(pid, timeout_s=15):
    """SIGTERM, then SIGKILL if the process is still there after `timeout_s` seconds."""
    if not _send(pid, signal.SIGTERM):
        return
    gone = _poll(lambda: not _process_exists(pid), timeout_s, 0.5)
    if not gone:
        _send(pid, signal.SIGKILL)


def _pids_on_port(port):
    """PIDs LISTENING on the port (lsof exists on Macs and most Linux systems); used when no
    --server-pid was given. A bare `lsof -ti tcp:<port>` would also list every client connected to
    the port (cloudflared, the browser), and killing those does not stop the server."""
    listing = _probe(['lsof', '-t', f'-iTCP:{port}', '-sTCP:LISTEN'])
    words = (listing.stdout or '').split() if listing is not None else []
    # int() refuses some characters isdigit() accepts, such as a superscript digit.
    with suppress(ValueError):
        return [int(word) for word in words if word.strip().isdigit()]
    return []


def _other_pids_on_port(port):
    me = os.getpid()
    return [pid for pid in _pids_on_port(port) if pid != me]


def _unit_value(service_name, prop):
    """One property of the systemd unit, '' when unknown (`systemctl show` needs no privileges)."""
    command = ['systemctl', 'show', '-p', prop, '--value', f'{service_name}.service']
    shown = _probe(command, 15)
    ok = shown is not None and shown.returncode == 0
    return (shown.stdout or '').strip() if ok else ''


def _unit_main_pid(service_name):
    """The unit's MainPID, 0 when it has none (stopped) or systemctl gave no number."""
    value = _unit_value(service_name, 'MainPID')
    return int(value) if value.isdigit() else 0


def _systemctl(action):
    subprocess.run(
        ['systemctl', action, systemd_service_name()],
        capture_output=True,
        text=True,
        creationflags=_NO_WINDOW,
    )


# ----- stop and start -----


def _stop_nohup(server_pid, port):
    # nohup: kill exactly the server's PID. We run in our own session, so we survive it.
    victims = [server_pid] if server_pid else []
    me = os.getpid()
    # Checked against the --server-pid entry only, exactly as lsof listed the rest.
    victims += [pid for pid in _pids_on_port(port) if pid not in victims and pid != me]
    if not victims:
        log('Không tìm thấy tiến trình server để dừng (có thể đã tắt).')
    for pid in victims:
        log(f'Dừng PID {pid}…')
        _kill_pid(pid)


def stop_server(mode, server_pid=0, port=''):
    if mode == 'windows':
        run(['cmd', '/c', str(ROOT / 'stop-naota.bat')])
    elif mode == 'systemd':
        _systemctl('stop')
    elif mode == 'systemd-signal':
        # A normal user may not stop a system unit. The old server keeps serving while the release
        # is merged and installed; start_server replaces it by signal and systemd's Restart= then
        # brings the new code up.
        log('Không có quyền dừng service hệ thống: server cũ chạy tiếp tới bước khởi động lại.')
    elif mode == 'launchd':
        # Deliberately stop nothing: a kill now makes KeepAlive respawn at once, and that copy would
        # fight over the port with the one we start later. The old server keeps serving during
        # pull and pip (git does not touch a running process); the only swap is kickstart -k.
        log(
            f'launchd đang giữ job {_launchd_job_target()} → bỏ qua bước dừng, '
            + 'đổi ca bằng launchctl kickstart -k ở bước khởi động.'
        )
    else:
        _stop_nohup(server_pid, port)


def start_server(mode, port=''):
    if mode == 'windows':
        subprocess.Popen(
            ['wscript.exe', '//nologo', str(ROOT / 'start-naota.vbs')],
            cwd=str(ROOT),
            creationflags=0x00000008,  # DETACHED_PROCESS: the new server must outlive the updater
        )
    elif mode == 'systemd':
        _systemctl('start')
    elif mode == 'systemd-signal':
        _restart_unit_by_signal(port)
    elif mode == 'launchd':
        _restart_under_launchd(port)
    else:  # nohup: start uvicorn in the background like install.sh (no systemd)
        _start_nohup(port)


def _restart_unit_by_signal(port):
    """Signal the unit's process; we run as the same user, so no privileges are needed. We wait for
    the old process to exit (or poll_health would get its answer), then systemd's Restart= and
    RestartSec= bring the unit back on the new code."""
    unit = systemd_service_name()
    main_pid = _unit_main_pid(unit)
    targets = [main_pid] if main_pid else _other_pids_on_port(port)
    if not targets:
        log(f'{unit}.service không có tiến trình đang chạy, chờ systemd tự bật lại.')
    for pid in targets:
        log(f'Khởi động lại {unit}.service bằng tín hiệu (PID {pid})…')
        _kill_pid(pid, 30)


# Seconds we give launchd KeepAlive to start a server before we start one ourselves.
LAUNCHD_RESPAWN_WAIT_S = 45


def _kickstart():
    return run(['launchctl', 'kickstart', '-k', _launchd_job_target()]).returncode == 0


def _restart_under_launchd(port):
    # kickstart -k: launchd stops the running copy and starts the new one itself. One single
    # conductor, so two processes can never bind the port together.
    if _kickstart():
        return
    # The job is not loaded in this session (or launchctl cannot reach it): load our plist and retry.
    own_plist = launchd_plist_path()
    if own_plist is not None:
        run(['launchctl', 'bootstrap', f'gui/{os.getuid()}', str(own_plist)])
        if _kickstart():
            return
    # Still nothing. Stop the running copy and let KeepAlive start the new code. We do not start our
    # own uvicorn while launchd might: such an outside copy is exactly what held the port on
    # 2026-11-19.
    listen_port = port or _DEFAULT_PORT
    running = _other_pids_on_port(listen_port)
    if running:
        note = _say(
            'launchctl không đổi ca được: dừng bản đang chạy để launchd KeepAlive tự bật lại.',
            'launchctl could not swap the server: '
            'stopping the running copy so launchd KeepAlive restarts it.',
        )
    else:
        note = _say(
            'launchctl không đổi ca được và không có bản nào đang chạy.',
            'launchctl could not swap the server and no copy is running.',
        )
    log(note)
    for pid in running:
        _kill_pid(pid)
    # Last resort: when launchd brings nothing up (a plist left from an old install, an agent that
    # was switched off) Naota must not stay dead until someone starts it by hand. An outside copy
    # beats none, and port_guard returns the port to launchd once launchd's own copy starts.
    if not _listener_appears(listen_port, LAUNCHD_RESPAWN_WAIT_S):
        log(
            _say(
                'launchd không bật lại Naota: khởi động trực tiếp để Naota không nằm chết.',
                'launchd did not bring Naota back: starting it directly so it does not stay down.',
            )
        )
        _start_nohup(port)


def _listener_appears(port, timeout_s):
    """True as soon as some other process listens on `port`; False after `timeout_s` seconds."""
    stop_at = time.monotonic() + max(0.0, float(timeout_s))
    while True:
        if _other_pids_on_port(port):
            return True
        if time.monotonic() >= stop_at:
            return False
        time.sleep(1)


def _start_nohup(port=''):
    """Run uvicorn in the background the way install.sh does (when no service manager exists)."""
    bind_host = os.getenv('NAOTA_HOST', '127.0.0.1')
    output = open(us.STATE_DIR / 'naota.log', 'a', encoding='utf-8')
    child_env = dict(os.environ)
    child_env['NAOTA_STATE_DIR'] = os.getenv('NAOTA_STATE_DIR', str(us.STATE_DIR))
    command = [venv_python(), '-m', 'uvicorn', 'main:app', '--host', bind_host]
    command += ['--port', str(port or _DEFAULT_PORT)]
    # No console flag on purpose: this server must live on after the updater exits.
    subprocess.Popen(
        command,
        cwd=str(ROOT / 'server'),
        stdout=output,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env=child_env,
    )


# ----- local edits and the git tree -----


def git_dirty():
    return bool((run(_PORCELAIN).stdout or '').strip())


def _newest_stash():
    """The commit id of stash@{0}, '' when there is no stash."""
    top = run(['git', 'rev-parse', '--verify', '-q', 'refs/stash'])
    return (top.stdout or '').strip() if top.returncode == 0 else ''


def stash_local_changes():
    """(stash commit, error). On failure a recoverable backup is left in place."""
    status = run(_PORCELAIN)
    if status.returncode != 0:
        return '', _say(
            'Không kiểm tra được các sửa đổi cục bộ; dừng cập nhật để tránh mất dữ liệu.',
            'Could not check local changes; update stopped to avoid losing data.',
        )
    if not (status.stdout or '').strip():
        return '', ''
    before = _newest_stash()
    pushed = run(['git', 'stash', 'push', '-m', 'naota-auto-update'])
    after = _newest_stash()
    if pushed.returncode == 0 and after and after != before:
        return after, ''
    return '', _say(
        'Không cất được sửa đổi cục bộ; dừng cập nhật. '
        'Kiểm tra git stash list và update.log trước khi thử lại.',
        'Could not stash local changes; update stopped. '
        'Check git stash list and update.log before trying again.',
    )


def restore_local_changes(stash_oid):
    """Re-apply exactly our backup. On a conflict the index is cleaned but the backup is kept."""
    applied = run(['git', 'stash', 'apply', '--index', stash_oid])
    if applied.returncode == 0:
        return True, ''
    reset = run(['git', 'reset', '--hard', 'HEAD'])
    fallback = _say('Xung đột khi khôi phục.', 'Conflict while restoring.')
    detail = (applied.stderr or applied.stdout or fallback).strip()[:500]
    if reset.returncode != 0:
        detail += _say(
            ' Không dọn được xung đột; cần kiểm tra cây git bằng tay.',
            ' Could not clean up the conflict; check the git tree by hand.',
        )
    return False, detail


def drop_update_stash(stash_oid, restored):
    """Delete the backup only when it was applied and is still the newest stash entry."""
    if not (restored and _newest_stash() == stash_oid):
        return False
    # From here the edits live in the tree only: a later --resume must not reset it.
    update_recovery.record(stage='over')
    return run(['git', 'stash', 'drop', 'stash@{0}']).returncode == 0


# Files the server writes at run time into STATE_DIR (server/ by default) that older releases kept
# under git. Releases kept committing fresh copies, so a running install's stash clashed with the
# release on every update. Only these exact paths get this treatment; any other conflicting file
# goes through the normal stash path.
RUNTIME_STATE_FILES = (
    'server/engine_down_notified.json',
    'server/mcp-stdio-pids.json',
    'server/push_policy.json',
)


def _changed_runtime_bytes(rel):
    """This machine's bytes of one runtime file, when HEAD tracks it and it was changed here.

    None for a file that is missing, a symlink, untracked (stash and merge already leave it
    alone), equal to HEAD, unreadable, or one git could not compare."""
    local = ROOT / rel
    if local.is_symlink() or not local.is_file():
        return None
    if run(['git', 'cat-file', '-e', f'HEAD:{rel}']).returncode != 0:
        return None
    if run(['git', 'diff', '--quiet', 'HEAD', '--', rel]).returncode != 1:
        return None
    with suppress(OSError):
        return local.read_bytes()
    return None


def set_aside_runtime_state():
    """Keep this machine's copy of each tracked runtime file out of both the stash and the merge.

    Returns {path: bytes} for every listed file that HEAD tracks and that was changed here, after
    restoring HEAD's copy on disk. put_back_runtime_state writes the bytes back afterwards."""
    kept = {}
    for name in RUNTIME_STATE_FILES:
        content = _changed_runtime_bytes(name)
        if content is None:
            continue
        if run(['git', 'checkout', 'HEAD', '--', name]).returncode == 0:
            kept[name] = content
        else:
            log(f'Could not set {name} aside; it goes into the stash as before.')
            _restore_file_bytes(name, content)
    return kept


def _restore_file_bytes(rel, data):
    target = ROOT / rel
    try:
        target.parent.mkdir(parents=True, exist_ok=True)  # git removes a folder the merge emptied
        target.write_bytes(data)
    except OSError as exc:
        log(f'Could not write {rel} back: {exc}')
        return False
    return True


def put_back_runtime_state(saved):
    """Restore the bytes set_aside_runtime_state kept, tracked or not by now."""
    for rel, content in (saved or {}).items():
        conflicted = (run(['git', 'ls-files', '-u', '--', rel]).stdout or '').strip()
        if not conflicted:
            _restore_file_bytes(rel, content)
            continue
        log(f'{rel} is in a git conflict; not overwritten.')


# ----- fetching and merging the release -----


def release_source():
    """The same official release branch that /version checks in main.py."""
    return _RELEASE


def _tree_is_clean():
    status = run(_PORCELAIN)
    return status.returncode == 0 and not (status.stdout or '').strip()


def _head_hien_tai() -> str:
    return (run(['git', 'rev-parse', 'HEAD']).stdout or '').strip()


def _refused(args, error, tree_safe):
    """A failed git step that never ran, in the shape callers expect."""
    return subprocess.CompletedProcess(args, 1, '', error), tree_safe


def _safe_after_failed_merge(start_head):
    """Whether the work tree is safe after a merge failed: an unfinished merge is aborted first,
    then HEAD must be back where it started and the tree clean."""
    unfinished = run(['git', 'rev-parse', '--verify', '-q', 'MERGE_HEAD']).returncode == 0
    if unfinished and run(['git', 'merge', '--abort']).returncode != 0:
        return False
    return _head_hien_tai() == start_head and _tree_is_clean()


# ----- getting back to the old release from a broken git state -----
# The merge only ever starts on a clean tree, so whatever is in the way afterwards was written by
# the merge (or by another program meanwhile, which is copied first). A git that was killed leaves
# its lock file behind, and every later git command then refuses.

KEPT_CHANGES_REF_PREFIX = 'refs/naota/giu-lai-'
LOCK_WAIT_S = 30


def _git_file(name):
    """The path of a file inside this checkout's git folder, None when git cannot tell."""
    found = run(['git', 'rev-parse', '--git-path', name])
    path = (found.stdout or '').strip()
    return ROOT / path if found.returncode == 0 and path else None


def _remove_dead_lock(lock):
    """Delete one lock file, only when it is old AND no git runs that could own it."""
    first_seen = time.monotonic()
    with suppress(OSError):  # gone meanwhile: its owner was alive and has finished
        stamp = lock.stat().st_mtime_ns

        def is_old():
            # The second half covers a clock that was set back since the lock was written.
            waited = time.monotonic() - first_seen
            return max(time.time() - stamp / 1e9, waited) >= LOCK_WAIT_S

        def settled():
            return not lock.exists() or (is_old() and update_recovery.git_running() is False)

        _poll(settled, LOCK_WAIT_S + 2, 1)
        if lock.stat().st_mtime_ns == stamp and is_old() and update_recovery.git_running() is False:
            lock.unlink()
            log(f'Removed {lock}, left behind by a git that was killed.')
        else:
            log(f'Left {lock} alone: a git may still be using it.')


def clear_stale_git_locks():
    """Move leftover locks out of the way; True when there was one. A lock that may belong to a
    live git stays, and the git command that needs it then fails with git's own message."""
    names = ['index.lock', 'HEAD.lock', 'ORIG_HEAD.lock', 'packed-refs.lock', 'refs/stash.lock']
    branch = (run(['git', 'symbolic-ref', '-q', 'HEAD']).stdout or '').strip()
    if branch:
        names.append(branch + '.lock')
    locks = [path for path in map(_git_file, names) if path is not None and path.exists()]
    for lock in locks:
        _remove_dead_lock(lock)
    return bool(locks)


def _keep_loose_changes():
    """Keep a copy of every tracked change now in the tree under refs/naota/, before a reset."""
    made = run(['git', 'stash', 'create', 'naota-giu-lai'])
    copy = (made.stdout or '').strip()
    if made.returncode == 0 and re.fullmatch(r'[0-9a-f]{40,64}', copy):
        ref = KEPT_CHANGES_REF_PREFIX + time.strftime('%Y%m%d-%H%M%S')
        if run(['git', 'update-ref', ref, copy]).returncode == 0:
            log(f'Kept a copy of the changes in the tree at {ref}.')


def reset_to(commit):
    """git reset --hard, tried again after a leftover lock or a file held for a moment."""
    result = run(['git', 'reset', '--hard', commit])
    if result.returncode != 0:
        if not clear_stale_git_locks():
            time.sleep(3)  # a virus scanner or the stopping server may still hold a file
        result = run(['git', 'reset', '--hard', commit])
    return result


def _paths_added_by(oid):
    """What `oid` adds to HEAD, as {path: whether something was already on disk there}."""
    added = _git_lines(
        ['git', 'diff', '--name-only', '-z', '--no-renames', '--diff-filter=A', 'HEAD', oid]
    )
    return {rel: os.path.lexists(ROOT / rel) for rel in added or []}


def _kept_files_folder():
    return us.STATE_DIR / 'update-kept' / time.strftime('%Y%m%d-%H%M%S')


def _keep_ignored_files(added, oid):
    """Copy aside files of this machine that the merge is about to replace.

    git merge refuses to touch an untracked file but silently replaces an IGNORED one. A copy that
    already equals the release's file needs no keeping."""
    folder = _kept_files_folder()
    for rel, was_there in added.items():
        source = ROOT / rel
        if not was_there or not source.is_file() or _same_blob(rel, oid):
            continue
        with suppress(OSError):
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, folder / rel)
            log(f'Kept your own copy of {rel} in {folder}.')


def _blob_ids(oid):
    """{path: blob id} of a commit, in one git call: a release can add hundreds of files."""
    rows = (row.partition('\t') for row in _git_lines(['git', 'ls-tree', '-r', '-z', oid]) or [])
    return {path: facts.split()[-1] for facts, _, path in rows}


def _holds_blob(path, blob_id):
    """Whether the file's bytes are that blob, without starting git. False also when git writes the
    file with other line endings than it stores."""
    if not blob_id:
        return False
    data = path.read_bytes()
    digest = hashlib.new('sha1' if len(blob_id) == 40 else 'sha256', b'blob %d\0' % len(data))
    digest.update(data)
    return digest.hexdigest() == blob_id


def _clear_half_merge(added, oid):
    """After going back to the old commit: remove the new files a killed merge had already written,
    or git would refuse every later update because of them. Only paths where nothing was before."""
    tracked = set(_git_lines(['git', 'ls-files', '-z']) or [])
    folder = _kept_files_folder()
    blobs = _blob_ids(oid) if added else {}
    for rel, was_there in added.items():
        leftover = ROOT / rel
        if was_there or rel in tracked or not leftover.is_file():
            continue
        with suppress(OSError):
            if _holds_blob(leftover, blobs.get(rel)) or _same_blob(rel, oid):
                leftover.unlink()
            else:
                (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(leftover), str(folder / rel))
                log(f'Moved the half-written {rel} to {folder}.')


def return_to_old_commit(start_head, added, oid):
    """Bring the checkout back to `start_head` after a merge went wrong; True when it worked."""
    log(f'Đưa mã nguồn về lại bản cũ {start_head[:12]}…')
    clear_stale_git_locks()
    _keep_loose_changes()
    result = reset_to(start_head)
    if result.returncode != 0 or _head_hien_tai() != start_head:
        return False
    _clear_half_merge(added, oid)
    return True


def resume_unfinished(starting=False):
    """Finish the way back of an update that a power cut stopped while it was rewriting the code.

    Called before the server starts on Windows (start-naota.vbs, through the copy in
    .naota-update/) and before the next update everywhere. Does nothing while that update is still
    running, and never touches a checkout that has moved on to another commit since. True when the
    old release was put back.

    `starting`: the server is about to start. A new release that was in place but not yet seen
    running is then checked again by a process of its own, see recheck_release."""
    note = update_recovery.take_unfinished(ROOT)
    if note is None:
        return False
    stage, old_sha = note.get('stage'), note.get('old_sha')
    head = _head_hien_tai()
    if starting and stage == 'merged' and old_sha and head == note.get('new_sha') != old_sha:
        _start_recheck(note)
        return False
    rolling_back = stage == 'rolling_back'
    expected = [old_sha, note.get('new_sha')] if rolling_back else [old_sha]
    if stage not in ('merging', 'rolling_back') or not old_sha or head not in expected:
        update_recovery.finish()
        return False
    log(f'The last update was cut short ({stage}).')
    us.write_state({})  # a fresh state file keeps the watchdog away meanwhile
    if not return_to_old_commit(old_sha, note.get('added') or {}, note.get('oid') or ''):
        update_recovery.release()  # tried again at the next start
        return False
    if rolling_back:
        pip_install()
    leftover = _restore_after_failed_merge(note.get('stash') or '')
    if rolling_back:
        outcome = note.get('outcome') or _rolled_back_text(note.get('cause'))
        _fail('rolled_back', outcome + leftover, phase='done')
    else:
        us.write_state({'phase': 'idle'})
    update_recovery.finish()
    return True


# A PC that has just been switched on is slow, so a silent server gets longer than the 90 seconds
# of a normal update. One whose process has ended is not waited for.
RECHECK_S = 300


def _start_recheck(note):
    """Before the server starts: finish installing the new release, then leave its check to a
    process of our own, because start-naota.vbs is waiting for this one."""
    log('The last update was cut short before the new release was seen running; checking it again.')
    us.write_state({'phase': 'health_check'})  # also keeps the watchdog away meanwhile
    if 'restored' not in note:
        # Cut while the owner's edits were going back in: they are all in the stash, start clean.
        reset_to(note['new_sha'])
        restored, stash_note = _reapply_on_new_release(note.get('stash') or '')
        update_recovery.record(restored=restored, stash_note=stash_note)
    update_recovery.record(pip=pip_install().returncode, logs=mark_server_logs())
    update_recovery.release()
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), '--recheck'],
        cwd=str(ROOT),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=_NO_WINDOW,
    )


def _size_and_time(path):
    with suppress(OSError):
        info = path.stat()
        return (info.st_size, info.st_mtime_ns)
    return None


def _runs_after_restart(port):
    """True: /health answered. False: the server ended, or stayed silent for RECHECK_S. None: the
    owner stopped Naota, so nothing can be said about the release."""
    marker = ROOT / 'server' / 'stopped-on-purpose'
    # With NAOTA_STATE_DIR set, stop-naota.ps1 leaves it there, and no start removes it.
    elsewhere = us.STATE_DIR / 'stopped-on-purpose'
    stopped_before = _size_and_time(elsewhere)
    # Every start stops the old copy first, which leaves the marker for a moment.
    while _poll(lambda: not marker.exists(), 60, 1):
        deadline, ended = time.time() + RECHECK_S, 0
        while not marker.exists():
            if poll_health(port, 1):
                return True
            # The hidden cmd holds the log open for as long as its server lives.
            gone = update_recovery.closed_by_everyone(ROOT / 'server' / 'naota.log')
            ended = ended + 1 if gone else 0
            if elsewhere != marker and _size_and_time(elsewhere) != stopped_before:
                return None
            if not marker.exists() and (ended >= 3 or time.time() >= deadline):
                return poll_health(port, 1)
    return None


def recheck_release(mode):
    """The health check that a power cut interrupted. A release that answers is kept, whatever else
    is wrong; only one that does not run is rolled back, exactly like during an update."""
    notes = []

    def taken():  # the process that started us may still be letting go of the note
        notes.append(update_recovery.take_unfinished(ROOT))
        return notes[-1] is not None

    if not _poll(taken, 20, 0.5):
        return 1
    note = notes[-1]
    try:
        if note.get('stage') != 'merged' or _head_hien_tai() != note.get('new_sha'):
            update_recovery.finish()
            return 0
        port = note.get('port') or _DEFAULT_PORT
        running = _runs_after_restart(port)
        if running is None or _head_hien_tai() != note['new_sha']:
            return 0  # the note stays: checked again at the next start
        backup = (note.get('stash') or '', bool(note.get('restored')), note.get('stash_note') or '')
        log(f'Recheck: running={running}')
        if running:
            outcome = _new_version_runs(read_current_version(), backup)
        else:
            cause = record_startup_failure(mode, note.get('logs') or {})
            us.write_state({'phase': 'rolling_back', 'cause': cause or None})
            new_pip = subprocess.CompletedProcess([], note.get('pip') or 0)
            target = argparse.Namespace(old_sha=note['old_sha'], port=port)
            outcome = _roll_back(target, mode, cause, backup, {}, new_pip)
        update_recovery.finish()
        return outcome
    finally:
        update_recovery.release()


# ----- a release branch that starts over from a new root commit -----
# The public history may one day be replaced by a single fresh root commit. `git merge` then
# refuses ("unrelated histories") and the Update button would be stuck for good. The functions
# below move such an install onto the new history, but only when nothing of the owner's can be
# lost: no commit of their own on top of the release, no untracked or ignored file in the way of
# the new tree. Their uncommitted edits are already in the update stash at this point, and the old
# HEAD is kept under refs/naota/ so the rollback (and the owner) can always get back to it.

# The release commit this install last merged. Written after every successful update, read only
# when the release history starts over, to tell release commits from the owner's own commits.
RELEASE_REF = 'refs/naota/ban-phat-hanh'
OLD_HISTORY_REF_PREFIX = 'refs/naota/lich-su-cu-'


def _commit_of(name):
    """The commit id `name` resolves to here, '' when it does not resolve."""
    found = run(['git', 'rev-parse', '-q', '--verify', f'{name}^{{commit}}'])
    return (found.stdout or '').strip() if found.returncode == 0 else ''


def known_release_commits():
    """Commits known to be official releases, read BEFORE the fetch overwrites FETCH_HEAD.

    The ref the updater writes, the remote branch the clone (or update.sh) left, the release the
    previous update fetched, and every old HEAD an earlier switch kept (checked clean back then, and
    where a rollback lands). Anything reachable from one of them is not the owner's own work."""
    names = [RELEASE_REF, 'refs/remotes/origin/main', 'FETCH_HEAD']
    markers = run(['git', 'for-each-ref', '--format=%(objectname)', OLD_HISTORY_REF_PREFIX + '*'])
    if markers.returncode == 0:
        names += (markers.stdout or '').split()
    return list(dict.fromkeys(oid for oid in map(_commit_of, names) if oid))


def remember_release(oid):
    if oid:
        run(['git', 'update-ref', RELEASE_REF, oid])


def histories_unrelated(oid):
    """True only when git positively finds no common commit (exit 1), never on another error."""
    base = run(['git', 'merge-base', 'HEAD', oid])
    return base.returncode == 1 and not (base.stdout or '').strip()


def _owner_commit_count(known):
    """How many commits HEAD has beyond every known release, None when that cannot be told."""
    if not known:
        return None
    counted = run(['git', 'rev-list', '--count', 'HEAD', '--not', *known])
    if counted.returncode != 0:
        return None
    with suppress(ValueError):
        return int((counted.stdout or '').strip())
    return None


def _git_lines(args):
    listed = run(args)
    if listed.returncode != 0:
        return None
    return [part for part in (listed.stdout or '').split('\0') if part]


def _same_blob(rel, oid):
    """Whether the file on disk holds exactly the blob the new tree has at `rel`."""
    wanted = run(['git', 'rev-parse', f'{oid}:{rel}'])
    have = run(['git', 'hash-object', '--', rel])
    return (
        wanted.returncode == 0
        and have.returncode == 0
        and (wanted.stdout or '').strip() == (have.stdout or '').strip()
    )


def blocking_paths(oid):
    """Paths the new tree adds that already exist here untracked or ignored, with other content.

    `git reset --keep` refuses to overwrite an untracked file but silently replaces an IGNORED one
    (a brain, .env, a data file), so every such path is checked here first. None when git could
    not list the paths: the caller then refuses, it never guesses."""
    added = _git_lines(
        ['git', 'diff', '--name-only', '-z', '--no-renames', '--diff-filter=A', 'HEAD', oid]
    )
    tracked = _git_lines(['git', 'ls-files', '-z'])
    if added is None or tracked is None:
        return None
    tracked = set(tracked)
    blocked = []
    for rel in added:
        for parent in PurePosixPath(rel).parents:
            spot = ROOT / parent
            taken = spot.exists() and not spot.is_dir() and str(parent) not in tracked
            if str(parent) != '.' and taken:
                blocked.append(str(parent))  # a file of ours sits where the release needs a folder
        target = ROOT / rel
        if target.is_symlink() or target.is_dir():
            blocked.append(rel)
        elif target.exists() and not _same_blob(rel, oid):
            blocked.append(rel)
    return list(dict.fromkeys(blocked))


def _new_history_refusal(vi, en):
    return subprocess.CompletedProcess(['git', 'reset', '--keep'], 1, '', _say(vi, en))


def switch_to_new_history(start_head, new_oid, known):
    """Move a clean install whose release started over onto `new_oid`, or refuse untouched.

    Returns (git result, whether the work tree is safe) like merge_release."""
    log('Nhánh phát hành có lịch sử mới, không chung gốc với bản trong máy.')
    own = _owner_commit_count(known)
    if own is None:
        return (
            _new_history_refusal(
                'Bản phát hành mới bắt đầu lại lịch sử git, nhưng máy không còn dấu bản phát hành '
                'cũ nên không biết có commit riêng hay không. Naota giữ nguyên bản đang chạy.',
                'The new release starts a fresh git history, but this machine has no record of '
                'its previous release, so Naota cannot tell whether you have commits of your own. '
                'The running version was left as it is.',
            ),
            True,
        )
    if own:
        manual = f'git branch naota-rieng HEAD && git reset --keep {new_oid[:12]}'
        return (
            _new_history_refusal(
                f'Bản phát hành mới bắt đầu lại lịch sử git, mà máy có {own} commit riêng. '
                'Naota không tự chuyển để khỏi bỏ rơi các commit đó và giữ nguyên bản đang chạy. '
                f'Làm tay: {manual}, rồi cherry-pick lại commit riêng từ nhánh naota-rieng.',
                f'The new release starts a fresh git history, and this machine has {own} '
                'commit(s) of its own. Naota did not switch, so those commits are not left behind, '
                f'and kept the running version. By hand: {manual}, then cherry-pick your commits '
                'back from the naota-rieng branch.',
            ),
            True,
        )
    blocked = blocking_paths(new_oid)
    if blocked is None or blocked:
        shown = ', '.join((blocked or [])[:5]) or '?'
        return (
            _new_history_refusal(
                f'Bản phát hành mới cần ghi vào chỗ đang có file riêng của máy ({shown}). '
                'Naota không ghi đè và giữ nguyên bản đang chạy. '
                'Đổi tên các file đó rồi cập nhật lại.',
                f'The new release needs paths where this machine has files of its own ({shown}). '
                'Naota did not replace them and kept the running version. Rename those files, '
                'then update again.',
            ),
            True,
        )
    backup_ref = OLD_HISTORY_REF_PREFIX + time.strftime('%Y%m%d-%H%M%S')
    if run(['git', 'update-ref', backup_ref, start_head]).returncode != 0:
        return (
            _new_history_refusal(
                'Không lưu được mốc lịch sử cũ; Naota giữ nguyên bản đang chạy.',
                'Could not keep a marker of the old history; '
                'the running version was left as it is.',
            ),
            True,
        )
    log(f'Đã giữ lịch sử cũ ở {backup_ref} ({start_head[:12]}).')
    switched = run(['git', 'reset', '--keep', new_oid])
    if switched.returncode != 0:
        safe = _head_hien_tai() == start_head and _tree_is_clean()
        return switched, safe
    if not _tree_is_clean() or _head_hien_tai() != new_oid:
        problem = _say(
            'Đã chuyển sang lịch sử mới nhưng cây git không như dự kiến; dừng cập nhật.',
            'Switched to the new history, but the git tree is not as expected; update stopped.',
        )
        return subprocess.CompletedProcess(switched.args, 1, '', problem), False
    note = f'Switched to the new release history; the old one is kept at {backup_ref}.'
    log(note)
    return subprocess.CompletedProcess(switched.args, 0, note, ''), True


def merge_release():
    """Fetch and merge the release, keeping local commits.

    Returns (git result, whether the work tree is safe). A failed merge is aborted before the caller
    puts its stash back; if the abort itself fails, or the merged tree is not as expected, the
    checkout goes back to the commit it started from. "Not safe" means even that failed.
    A release whose history starts over (no common commit) goes through switch_to_new_history."""
    remote, branch = release_source()
    start_head = _head_hien_tai()
    if not start_head or remote.startswith('-') or branch.startswith('-'):
        problem = _say(
            'Không xác định được HEAD hoặc nguồn phát hành hợp lệ.',
            'Could not determine HEAD or a valid release source.',
        )
        return _refused(['git', 'fetch'], problem, True)
    if run(['git', 'symbolic-ref', '-q', '--short', 'HEAD']).returncode != 0:
        problem = _say(
            'detached HEAD: hãy chọn một nhánh trước khi cập nhật.',
            'detached HEAD: check out a branch before updating.',
        )
        return _refused(['git', 'merge'], problem, True)
    if not _tree_is_clean():
        problem = _say(
            'Cây git chưa sạch sau khi cất sửa đổi; dừng cập nhật để giữ dữ liệu.',
            'The git tree is not clean after stashing changes; update stopped to keep your data.',
        )
        # Nothing was merged: the tree is still the old release plus what was written just now.
        _keep_loose_changes()
        return _refused(['git', 'merge'], problem, True)
    known = known_release_commits()
    fetched = run(['git', 'fetch', remote, branch])
    if fetched.returncode != 0:
        # Nothing was merged, so the tree is as it was.
        return fetched, True
    new_oid = _commit_of('FETCH_HEAD')
    added = _paths_added_by(new_oid) if new_oid else {}
    unrelated = bool(new_oid) and histories_unrelated(new_oid)
    if not unrelated:
        # switch_to_new_history refuses on its own when a file of the owner's is in the way.
        _keep_ignored_files(added, new_oid)
    update_recovery.record(added=added, oid=new_oid)
    merged = run(['git', 'merge', '--no-edit', 'FETCH_HEAD'])
    if merged.returncode != 0:
        safe = _safe_after_failed_merge(start_head)
        if safe and unrelated:
            switched, safe = switch_to_new_history(start_head, new_oid, known)
            if switched.returncode == 0:
                remember_release(new_oid)
            else:
                safe = safe or return_to_old_commit(start_head, added, new_oid)
            return switched, safe
        return merged, safe or return_to_old_commit(start_head, added, new_oid)
    if not _tree_is_clean():
        problem = _say(
            'Đã hợp nhất nhưng cây git còn sửa đổi ngoài dự kiến; dừng cập nhật.',
            'Merged, but the git tree has unexpected changes; update stopped.',
        )
        safe = return_to_old_commit(start_head, added, new_oid)
        return subprocess.CompletedProcess(merged.args, 1, '', problem), safe
    remember_release(new_oid)
    return merged, True


def chan_doan_pull(pull_out: str) -> str:
    """Explain why a healthy server did not reach a higher VERSION after the release merge."""
    lowered = (pull_out or '').strip().lower()
    source = '/'.join(release_source())
    if 'up to date' not in lowered and 'up-to-date' not in lowered:
        return _say(
            f'Đã hợp nhất {source} nhưng VERSION không tăng như dự kiến. '
            'Kiểm tra phiên bản trên nhánh phát hành và update.log.',
            f'Merged {source} but VERSION did not go up as expected. '
            'Check the version on the release branch and update.log.',
        )
    return _say(
        f'Nguồn phát hành {source} chưa có phiên bản mới hơn. '
        'Nếu chạy bằng Docker hoặc bản đóng gói, hãy cập nhật image thay vì nút này.',
        f'The release source {source} has no newer version yet. '
        'If you run Docker or a packaged build, update the image instead of using this button.',
    )


# Known fetch/merge failures after the conflict case: (fragments of git's output, vi, en).
_GIT_FAILURES = (
    (
        ('not possible to fast-forward', 'diverging', 'diverged'),
        'Lịch sử nhánh phát hành và nhánh hiện tại khác nhau, Git chưa hợp nhất được. '
        'Các commit riêng vẫn ở nhánh hiện tại; xem update.log để xử lý bằng tay.',
        'The release branch history and the current branch have diverged, so Git could not merge. '
        'Your commits are still on the current branch; see update.log to fix it by hand.',
    ),
    (
        ('unrelated histories',),
        'Bản phát hành mới bắt đầu lại lịch sử git nên không hợp nhất được với bản trong máy. '
        'Naota giữ nguyên bản đang chạy; xem update.log.',
        'The new release starts a fresh git history, so it cannot be merged into this copy. '
        'Naota kept the running version; see update.log.',
    ),
    (
        ('you are not currently on a branch',),
        'Máy đang ở trạng thái detached HEAD; hãy chọn một nhánh trước khi cập nhật.',
        'This machine is on a detached HEAD; check out a branch before updating.',
    ),
    (
        ('authentication', 'permission denied', '403'),
        'GitHub từ chối quyền truy cập. Kiểm tra lại thông tin đăng nhập git của máy.',
        "GitHub denied access. Check this machine's git credentials.",
    ),
    (
        ('could not resolve host', 'unable to access', 'connection', 'timed out'),
        'Không nối được tới GitHub. Kiểm tra mạng rồi bấm cập nhật lại.',
        'Could not reach GitHub. Check the network, then press update again.',
    ),
    (
        ('local changes', 'would be overwritten'),
        'Có file cục bộ chặn bản phát hành. Kiểm tra git status, '
        'cất hoặc đổi tên file đó rồi cập nhật lại; bản sao sửa đổi đã cất vẫn ở git stash.',
        'A local file is blocking the release. Check git status, stash or rename that file, '
        'then update again; the stashed copy of your changes is still in git stash.',
    ),
)


def _conflict_text(output, merge_aborted):
    source = release_source()
    files = list(dict.fromkeys(re.findall(r'Merge conflict in (\S+)', output, re.IGNORECASE)))
    listed = ': ' + ', '.join(files[:5]) if files else ''
    if len(files) > 5:
        more = len(files) - 5
        listed += _say(f' và {more} file khác', f' and {more} other files')
    lead_vi = 'Bản phát hành xung đột với code sửa riêng' + listed
    lead_en = 'The release conflicts with your own code changes' + listed
    if merge_aborted:
        manual = f'git fetch {source[0]} {source[1]} && git merge FETCH_HEAD'
        return _say(
            lead_vi + '. Updater đã hủy lần hợp nhất; commit riêng giữ nguyên. '
            f'Cần gộp tay: {manual}, sửa xung đột rồi commit.',
            lead_en + '. The updater aborted the merge; your commits are kept. '
            f'Merge by hand: {manual}, fix the conflicts, then commit.',
        )
    return _say(
        lead_vi + '. Chưa hủy được lần hợp nhất; '
        'kiểm tra git status và giữ nguyên git stash trước khi sửa bằng tay.',
        lead_en + '. The merge could not be aborted; '
        'check git status and keep the git stash before fixing it by hand.',
    )


def chan_doan_pull_hong(
    loi: str, nhanh: str = '', theo_doi: str = '', merge_aborted: bool = True
) -> str:
    """Turn a fetch/merge failure into advice, never telling people to throw commits away."""
    output = (loi or '').strip()
    lowered = output.lower()
    if 'conflict' in lowered or 'automatic merge failed' in lowered:
        return _conflict_text(output, merge_aborted)
    on_detached_head = nhanh == 'HEAD'
    for fragments, vi, en in _GIT_FAILURES:
        # A detached HEAD is known from the branch name even when git words it differently.
        by_branch = on_detached_head and fragments[0] == 'you are not currently on a branch'
        if by_branch or any(fragment in lowered for fragment in fragments):
            return _say(vi, en)
    return ''


# ----- install, health, version -----


def pip_install():
    """Install the libraries and HAND THE RESULT BACK so the caller checks it (nobody used to).

    A failing pip (network lost midway, a package pulled from PyPI, two Naota releases wanting
    clashing versions) is one of the two roads to "updated, now nothing runs": the new server lacks
    a library and does not start, then the rollback runs pip too and fails the same way. Ignoring
    the code kept both failures silent and the user only saw a vague sentence."""
    # --prefer-binary: when a package stops shipping a wheel for this machine (cryptography has none
    # for 32-bit Windows since 49 nor ARM64 Windows since 47) pip picks its newest release that still
    # has one, instead of a source build a PC without compilers cannot finish.
    result = run([venv_python(), *_PIP_ARGS])
    if result.returncode != 0:
        log(f'pip LỖI (rc={result.returncode}). Server sắp tới nhiều khả năng KHÔNG lên được.')
    return result


def read_current_version():
    version = '0.0.0'
    with suppress(Exception):
        version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    return version


def poll_health(port, timeout_s=90):
    url = f'http://127.0.0.1:{port}/health'

    def healthy():
        with suppress(Exception):
            with urllib.request.urlopen(url, timeout=4) as response:
                return response.status == 200
        return False

    return _poll(healthy, timeout_s, 3)


# ----- why the new version did not start -----
# A release once crashed on start under Python 3.15 (a TypeError in accept_guard). The updater rolled
# back, the old server's start rotated or appended to the same log, and the screen only said "the
# new version failed": nobody knew why until it was run by hand. So the failed start's own output is
# now read BEFORE the rollback; its last lines go to update.log and its error line to the screen.
LOG_TAIL_LINES = 40
_LOG_READ_MAX = 256 * 1024
_ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
_ERROR_PREFIX = re.compile(r'^(ERROR|CRITICAL):\s*')
_EXCEPTION_LINE = re.compile(r'[A-Za-z_][\w.]*(:|$)')
_ERROR_WORD = re.compile(r'\b(ERROR|CRITICAL|Error|Exception)\b')


def _file_identity(path):
    """A key that is equal for two spellings of the same file."""
    with suppress(OSError):
        return os.path.normcase(str(path.resolve()))
    return str(path)


def _server_log_files():
    """Where the server writes: server/naota.log for start-naota.vbs, install.sh and
    naota-autostart.sh; the state folder's naota.log for a nohup start from here (often the same
    file, so it is listed once)."""
    by_identity = {}
    for candidate in (ROOT / 'server' / 'naota.log', us.STATE_DIR / 'naota.log'):
        by_identity.setdefault(_file_identity(candidate), candidate)
    return list(by_identity.values())


def _size_and_inode(path):
    with suppress(OSError):
        info = path.stat()
        return (info.st_size, info.st_ino)
    return (0, None)


def mark_server_logs():
    """Note where each server log ends now, so the next start's lines can be told from older ones."""
    ends = {str(path): _size_and_inode(path) for path in _server_log_files()}
    return {'files': ends, 'since': time.time()}


def _text_added(path, old_size, old_inode):
    """The part of one log written after the mark; '' when the file cannot be read."""
    with suppress(OSError):
        info = os.stat(path)
        unchanged_file = info.st_ino == old_inode and info.st_size >= old_size
        start = max(old_size if unchanged_file else 0, info.st_size - _LOG_READ_MAX)
        with open(path, 'rb') as handle:
            handle.seek(start)
            return handle.read().decode('utf-8', 'replace')
    return ''


def _log_text_since(mark):
    """What the server logs gained since `mark`. A file that was rotated or rewritten
    (start-naota.vbs moves naota.log away and opens a new one) is read from its start."""
    pieces = []
    for path, (old_size, old_inode) in mark.get('files', {}).items():
        added = _text_added(path, old_size, old_inode)
        if added.strip():
            pieces.append(added)
    return '\n'.join(pieces)


def _read_journal(since):
    """A systemd service logs to the journal rather than to a file."""
    unit = systemd_service_name()
    since_arg = None
    # An unusable mark leaves nothing to ask the journal for.
    with suppress(Exception):
        since_arg = f'@{int(since)}'
    if since_arg is None:
        return ''
    for scope in ([], ['--user']):
        command = ['journalctl', *scope, '-u', unit, '--since', since_arg]
        command += ['--no-pager', '-o', 'cat', '-n', '400']
        read = _probe(command, 20)  # None: no journalctl, so no journal to report
        if read is not None and read.returncode == 0 and (read.stdout or '').strip():
            return read.stdout
    return ''


def startup_error(text):
    """The single line saying why a start failed: the exception line of the last traceback, else
    the last line reporting an error (uvicorn's "ERROR: [Errno 98] ..."). '' when there is none."""
    lines = [_ANSI.sub('', raw).rstrip() for raw in (text or '').splitlines()]
    starts = [at for at, line in enumerate(lines) if 'Traceback (most recent call last)' in line]
    after_traceback = lines[starts[-1] + 1 :] if starts else []
    for line in after_traceback:
        body = _ERROR_PREFIX.sub('', line)
        # Frame lines are indented; a nested "Traceback" starts another block.
        candidate = body and not body[0].isspace() and not body.startswith('Traceback')
        if candidate and _EXCEPTION_LINE.match(body):
            return body.strip()[:300]
    for line in reversed(lines):
        if line.strip() and _ERROR_WORD.search(line):
            return line.strip()[:300]
    return ''


def record_startup_failure(mode, mark):
    """Copy the failed start's output into update.log; return its error line ('' if none found)."""
    text = _log_text_since(mark)
    if mode in ('systemd', 'systemd-signal'):
        journal = _read_journal(mark.get('since', time.time()))
        text = '\n'.join(part for part in (text, journal) if part.strip())
    tail = [line.rstrip() for line in text.splitlines() if line.strip()][-LOG_TAIL_LINES:]
    if tail:
        count = len(tail)
        log(
            _say(
                f'Log của bản mới lúc khởi động ({count} dòng cuối):',
                f"The new version's log while starting (last {count} lines):",
            )
        )
        for line in tail:
            log('  | ' + _ANSI.sub('', line)[:500])
        error_line = startup_error(text)
        if error_line:
            log(_say('Lỗi khởi động: ', 'Startup error: ') + error_line)
        return error_line
    log(
        _say(
            'Bản mới không ghi gì ra log lúc khởi động.',
            'The new version wrote nothing to its log while starting.',
        )
    )
    return ''


# ----- leaving Naota's cgroup under systemd -----


def _systemd_worker_command(a, service_name, user=False):
    """The systemd-run command that relaunches us as a separate unit. `user=True` asks the user's
    own systemd manager, for a service running as a normal user, who may not create system units
    ("Interactive authentication required"); that unit is outside the service's cgroup too."""
    launcher = ['systemd-run', '--user'] if user else ['systemd-run']
    unit_options = ['--quiet', '--collect', f'--unit=naota-update-{os.getpid()}']
    unit_options.append('--property=Type=exec')
    # A system unit runs as root unless told otherwise; a user unit is already ours.
    if not user:
        unit_options += [f'--property=User={os.getuid()}', f'--property=Group={os.getgid()}']
    unit_options.append(f'--working-directory={ROOT}')
    environment = (
        ('NAOTA_NAME', service_name),
        ('NAOTA_PORT', a.port),
        ('NAOTA_STATE_DIR', us.STATE_DIR),
        ('NAOTA_HOST', os.getenv('NAOTA_HOST', '127.0.0.1')),
        ('HOME', os.getenv('HOME', str(Path.home()))),
        ('PATH', os.getenv('PATH', '')),
    )
    settings = [f'--setenv={name}={value}' for name, value in environment]
    worker = [sys.executable, str(Path(__file__).resolve())]
    worker += ['--old-sha', a.old_sha, '--old-version', a.old_version, '--target', a.target]
    worker += ['--port', str(a.port), '--server-pid', str(a.server_pid), '--systemd-worker']
    if user:
        worker.append('--restart-by-signal')
    return [*launcher, *unit_options, *settings, *worker]


def _session_bus_environment():
    """Environment for `systemd-run --user` started from a system service (no session variables)."""
    environment = dict(os.environ)
    runtime_dir = environment.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'
    # Without linger /run/user may be readable by root only, so even a stat is refused. That once
    # crashed the updater and left the screen on "preparing" for good; an unreadable runtime folder
    # only means there is no user bus.
    with suppress(OSError):
        if Path(runtime_dir).is_dir():
            environment['XDG_RUNTIME_DIR'] = runtime_dir
            bus_known = environment.get('DBUS_SESSION_BUS_ADDRESS')
            if not bus_known and Path(runtime_dir, 'bus').exists():
                environment['DBUS_SESSION_BUS_ADDRESS'] = f'unix:path={runtime_dir}/bus'
    return environment


def _try_systemd_run(command, env=None):
    """One systemd-run try: (succeeded, error text)."""
    try:
        launched = subprocess.run(
            command,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            creationflags=_NO_WINDOW,
            timeout=30,
            env=env,
        )
    except Exception as exc:
        return False, f'{type(exc).__name__}: {exc}'
    return launched.returncode == 0, (launched.stderr or launched.stdout or '').strip()


def _manual_update_hint(service_name):
    account = os.getenv('USER') or os.getenv('LOGNAME') or str(os.getuid())
    steps = (
        f'cd {ROOT} && git pull --ff-only && .venv/bin/python -m pip install -r requirements.txt '
        f'&& sudo systemctl restart {service_name}'
    )
    linger = f'sudo loginctl enable-linger {account}'
    return _say(
        f' Cập nhật tay: {steps}. Để nút Cập nhật chạy được: {linger}.',
        f' Update by hand: {steps}. To make the Update button work: {linger}.',
    )


def _launch_systemd_worker(a):
    """Move the updater out of Naota's cgroup before the systemd service is stopped."""
    unit = systemd_service_name()
    as_system_unit = _systemd_worker_command(a, unit)
    log(f'Tách updater khỏi {unit}.service bằng systemd-run…')
    launched, error = _try_systemd_run(as_system_unit)
    if launched:
        return True
    log(f'  systemd-run: {error[:400]}')
    # A service with User= set may neither create system units nor stop itself. The user's own
    # manager can host the worker, which then restarts Naota by signal. Only Restart=always brings a
    # unit back after SIGTERM: on-failure and the like treat SIGTERM as a clean exit.
    hint = ''
    if hasattr(os, 'geteuid') and os.geteuid() != 0:
        if _unit_value(unit, 'Restart') == 'always':
            log('Thử systemd-run --user (service chạy dưới user thường)…')
            user_command = _systemd_worker_command(a, unit, user=True)
            launched, user_error = _try_systemd_run(user_command, _session_bus_environment())
            if launched:
                return True
            log(f'  systemd-run --user: {user_error[:400]}')
            error = f'{error[:300]} | --user: {user_error[:200]}'
        hint = _manual_update_hint(unit)
    reason = _no_worker_text() + (error[:400] if error else '') + hint
    log(reason)
    _fail('error', reason)
    return False


# ----- the update itself -----


def _parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument('--old-sha', default='')
    parser.add_argument('--old-version', default='')
    parser.add_argument('--target', default='')
    parser.add_argument('--port', default=os.getenv('NAOTA_PORT', '7777'))
    parser.add_argument(
        '--server-pid',
        type=int,
        default=0,
        help='PID server đang chạy (để chế độ nohup kill đúng tiến trình)',
    )
    parser.add_argument(
        '--systemd-worker',
        action='store_true',
        help='Updater đã được tách khỏi cgroup của Naota',
    )
    parser.add_argument(
        '--restart-by-signal',
        action='store_true',
        help="Worker under the user's systemd: restart the service by signal, not systemctl",
    )
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument(
        '--resume',
        action='store_true',
        help='Finish the way back of an update that a power cut stopped, then exit',
    )
    parser.add_argument(
        '--recheck',
        action='store_true',
        help='Started by --resume: check the new release once more, roll back if it does not run',
    )
    return parser.parse_args()


def _settle_backup(stash_oid, restored, note):
    """Once the server runs, drop the applied backup; if it cannot be dropped, say it remains."""
    if stash_oid and restored:
        if not drop_update_stash(stash_oid, restored):
            return _still_stashed(stash_oid)
        us.write_state({'stashed': False})
    return note


def _stash_refused(a, mode, stash_error, runtime_saved):
    """Nothing was changed yet: start the old server again and report why we stopped."""
    log(stash_error)
    put_back_runtime_state(runtime_saved)
    start_server(mode, a.port)
    old_is_up = poll_health(a.port, 60)
    suffix = (
        ''
        if old_is_up
        else _say(' Server cũ chưa lên lại.', ' The old server has not come back up.')
    )
    _fail('error', stash_error + suffix)
    return 1


def _unsafe_tree_note(stash_oid):
    if not stash_oid:
        return _say(
            'Cập nhật dừng giữa chừng và không đưa được mã nguồn về hẳn bản cũ. '
            'Kiểm tra git status và update.log.',
            'The update stopped half way and the code could not be fully returned to the old '
            'version. Check git status and update.log.',
        )
    short = stash_oid[:12]
    return _say(
        'Cập nhật dừng giữa chừng và không đưa được mã nguồn về hẳn bản cũ. Kiểm tra git status '
        f'và update.log; bản sao sửa đổi {short} vẫn trong git stash.',
        'The update stopped half way and the code could not be fully returned to the old version. '
        f'Check git status and update.log; the copy of your changes {short} is still in git stash.',
    )


def _restore_after_failed_merge(stash_oid):
    """Re-apply the backup on the untouched checkout; a note for the screen when a copy is left."""
    if not stash_oid:
        return ''
    short = stash_oid[:12]
    restored, restore_error = restore_local_changes(stash_oid)
    if not restored:
        return _say(
            f' Chưa khôi phục được sửa đổi; bản sao {short} vẫn trong git stash: {restore_error}',
            f' Could not restore your changes; the copy {short} is still in git stash: '
            f'{restore_error}',
        )
    if drop_update_stash(stash_oid, restored):
        us.write_state({'stashed': False})
        return ''
    return _say(
        f' Đã áp lại sửa đổi, nhưng bản sao {short} vẫn trong git stash.',
        f' Your changes were reapplied, but the copy {short} is still in git stash.',
    )


def _merge_failed(a, mode, pull, tree_safe, stash_oid, runtime_saved):
    git_error = '\n'.join(part for part in (pull.stdout, pull.stderr) if part)
    log('Hợp nhất bản phát hành LỖI:\n' + git_error)
    if not tree_safe:
        unsafe = _unsafe_tree_note(stash_oid)
        put_back_runtime_state(runtime_saved)
        # A Naota that may run beats one that is surely off, and nothing is written to git by this.
        start_server(mode, a.port)
        if not poll_health(a.port, 60):
            unsafe += _say(' Server cũ chưa lên lại.', ' The old server has not come back up.')
        _fail('pull_failed', unsafe)
        return 1
    backup_note = _restore_after_failed_merge(stash_oid)
    put_back_runtime_state(runtime_saved)
    # The merge was undone or the fetch failed: make sure the old server really is back.
    start_server(mode, a.port)
    old_is_up = poll_health(a.port, 60)
    down_note = ''
    if not old_is_up:
        down_note = _say(
            ' Server cũ CŨNG chưa lên lại - mở Naota bằng tay để chạy tiếp.',
            ' The old server has NOT come back up either - start Naota by hand to continue.',
        )
    diagnosis = chan_doan_pull_hong(git_error, merge_aborted=tree_safe)
    log('Chẩn đoán: ' + (diagnosis or '(không nhận ra nguyên nhân quen thuộc)'))
    if diagnosis:
        summary = diagnosis + _say(' (chi tiết trong update.log)', ' (details in update.log)')
    else:
        fallback = _say('Không hợp nhất được bản phát hành', 'Could not merge the release')
        summary = (git_error or fallback).strip()[:400]
    _fail('pull_failed', summary + backup_note + down_note)
    return 1


def _nothing_to_roll_back_to(cause, stash_oid):
    failed = (
        _say(f'Bản mới lỗi ({cause}). ', f'The new version failed ({cause}). ') if cause else ''
    )
    nothing = _say('Không có commit cũ để lùi. ', 'There is no old commit to roll back to. ')
    leftover = _still_stashed(stash_oid) if stash_oid else ''
    _fail('rollback_failed', failed + nothing + leftover)
    return 1


def _reapply_after_rollback(stash_oid, back_on_old):
    """(restored, note) for the backup after the reset, which wiped the edits re-applied on the
    new release. Applied again only once we really are on the old commit."""
    if not back_on_old:
        return False, _still_stashed(stash_oid)
    restored, restore_error = restore_local_changes(stash_oid)
    if restored:
        return restored, ''
    short = stash_oid[:12]
    return restored, _say(
        f'Chưa khôi phục được sửa đổi sau rollback; bản sao {short} vẫn trong '
        f'git stash: {restore_error}',
        f'Could not restore your changes after rollback; the copy {short} is still '
        f'in git stash: {restore_error}',
    )


def _rolled_back_text(cause):
    if cause:
        return _say(
            f'Bản mới không khởi động được ({cause}), đã tự quay về bản cũ.',
            f'The new version did not start ({cause}), so Naota rolled back to the old one.',
        )
    return _say(
        'Bản mới lỗi, đã tự quay về bản cũ.',
        'The new version failed, so Naota rolled back to the old one.',
    )


def _old_version_back(cause, stash_oid, restored, note):
    """The old release answers /health again: settle the backup and write the outcome."""
    leftover = _settle_backup(stash_oid, restored, note)
    if leftover:
        prefix = _say('Bản cũ đã chạy lại nhưng ', 'The old version is running again, but ')
        _fail('rollback_failed', prefix + leftover)
        return 1
    _fail('rolled_back', _rolled_back_text(cause), phase='done')
    return 0


def _roll_back(a, mode, cause, backup, runtime_saved, new_pip):
    """Return to the old commit and start it. `backup` is (stash oid, restored, note)."""
    stash_oid, stash_restored, stash_note = backup
    if not a.old_sha:
        return _nothing_to_roll_back_to(cause, stash_oid)
    # From here every step CHECKS its exit code. None did before, so a broken rollback only told the
    # user "see update.log": useless on Windows and Docker, where nobody knows where that log is.
    # Worse, nobody could tell whether the code was the OLD release or still the broken NEW one,
    # and those two cases need completely different fixes.
    problems = []
    update_recovery.record(
        stage='rolling_back', new_sha=_head_hien_tai(), outcome=_rolled_back_text(cause)
    )
    reset = reset_to(a.old_sha)
    now_at = _head_hien_tai()
    back_on_old = reset.returncode == 0 and now_at.startswith(a.old_sha[:7])
    if not back_on_old:
        # The worst case here: the code is still the broken new release, so every restart fails
        # the same way. Say it plainly, with the command that fixes it.
        shown, old = now_at[:7] or '?', a.old_sha[:12]
        problems.append(
            _say(
                f'lùi mã nguồn KHÔNG thành (git reset rc={reset.returncode}, HEAD={shown}). '
                f'Mã nguồn vẫn là bản mới đang lỗi. Chạy tay: git reset --hard {old}',
                f'rolling back the code FAILED (git reset rc={reset.returncode}, HEAD={shown}). '
                f'The code is still the broken new version. Run by hand: git reset --hard {old}',
            )
        )
    if stash_oid:
        stash_restored, stash_note = _reapply_after_rollback(stash_oid, back_on_old)
    put_back_runtime_state(runtime_saved)
    if pip_install().returncode != 0:
        problems.append(
            _say(
                'cài lại thư viện cho bản cũ thất bại - '
                'kiểm tra mạng rồi chạy lại: pip install -r requirements.txt',
                'reinstalling libraries for the old version failed - '
                'check the network, then run: pip install -r requirements.txt',
            )
        )
    # The new release may be half up (a process exists but /health fails): stop it for good before
    # starting the old one, or nohup binds the port twice. Harmless on Windows and systemd.
    stop_server(mode, 0, a.port)
    time.sleep(2)  # let the port close before the old release binds it
    start_server(mode, a.port)
    old_is_up = poll_health(a.port, 90)
    if old_is_up:
        return _old_version_back(cause, stash_oid, stash_restored, stash_note)
    if new_pip.returncode != 0:
        problems.append(
            _say(
                'bản mới cũng không cài nổi thư viện, '
                'nên nhiều khả năng lỗi nằm ở môi trường chứ không ở mã nguồn',
                'the new version could not install its libraries either, '
                'so the problem is most likely the environment rather than the code',
            )
        )
    if stash_note:
        problems.append(stash_note)
    if cause:
        headline = _say(
            f'Bản mới lỗi ({cause}) và bản cũ cũng chưa lên. ',
            f'The new version failed ({cause}) and the old one has not come up either. ',
        )
    else:
        headline = _say(
            'Bản mới lỗi và bản cũ cũng chưa lên. ',
            'The new version failed and the old one has not come up either. ',
        )
    details = '; '.join(problems) or _say(
        'Mã nguồn đã lùi đúng và thư viện cài xong, '
        'nhưng server vẫn không lên - nhiều khả năng cổng đang bị tiến trình khác giữ.',
        'The code rolled back correctly and the libraries installed, '
        'but the server still does not start - most likely another process holds the port.',
    )
    _fail('rollback_failed', headline + details)
    return 1


def _reapply_on_new_release(stash_oid):
    """(restored, note) after the merge; the backup itself stays until the new release runs."""
    if not stash_oid:
        return False, ''
    restored, restore_error = restore_local_changes(stash_oid)
    if restored:
        log('Đã áp lại sửa đổi cục bộ; giữ bản sao tới khi bản mới chạy ổn.')
        return restored, ''
    short = stash_oid[:12]
    note = _say(
        f'Sửa đổi cục bộ chưa khôi phục được trên bản mới; bản sao {short} vẫn trong '
        f'git stash: {restore_error}',
        f'Local changes could not be restored on the new version; the copy {short} is '
        f'still in git stash: {restore_error}',
    )
    log(note)
    return restored, note


def _new_version_runs(current, backup):
    us.record_boot_version(current)
    leftover = _settle_backup(*backup)
    if leftover:
        _fail('error', leftover, phase='done')
        return 1
    us.write_state({'phase': 'done', 'result': 'success', 'finished_at': _timestamp()})
    return 0


def _version_unchanged(current, target, pull, backup):
    """Healthy, but still the old VERSION: explain instead of rolling back."""
    leftover = _settle_backup(*backup)
    diagnosis = chan_doan_pull(pull.stdout or '')
    log('Phiên bản không đổi. Chẩn đoán: ' + diagnosis)
    message = _say(
        f'Vẫn đang chạy {current}, chưa lên {target}. {diagnosis} {leftover}',
        f'Still running {current}, not yet {target}. {diagnosis} {leftover}',
    )
    _fail('error', message, phase='done')
    return 1


def _update(a, mode):
    progress = _Progress()
    try:
        return _run_update(a, mode, progress)
    except Exception as exc:
        if not progress.server_stopped:
            raise
        if progress.new_is_up:
            # Only the bookkeeping after a healthy start failed, a full disk for one. Going back now
            # would take a working release away from the owner.
            log(f'Bản mới đã chạy, chỉ bước ghi sổ cuối lỗi: {type(exc).__name__}: {exc}')
            with suppress(Exception):
                us.write_state({'phase': 'done', 'result': 'success', 'finished_at': _timestamp()})
            return 0
        return _recover_from_crash(a, mode, exc, progress)
    finally:
        update_recovery.finish()


def _run_update(a, mode, progress):
    wanted = a.target or None
    us.write_state(
        {
            'phase': 'preparing',
            'started_at': _timestamp(),
            'finished_at': None,
            'result': None,
            'error': None,
            'cause': None,
            'old_sha': a.old_sha,
            'old_version': a.old_version,
            'target_version': wanted,
            'stashed': False,
        }
    )
    log(f'Chế độ restart: {mode}')
    if not a.old_sha:
        a.old_sha = _head_hien_tai()  # without it a failed update has nothing to go back to
    log('Dừng server cũ…')
    progress.server_stopped = True
    stop_server(mode, a.server_pid, a.port)
    time.sleep(2)

    us.write_state({'phase': 'pulling'})
    if resume_unfinished():
        a.old_sha = _head_hien_tai()
    clear_stale_git_locks()
    kept_runtime = progress.runtime = set_aside_runtime_state()
    backup_oid, refusal = stash_local_changes()
    if refusal:
        return _stash_refused(a, mode, refusal, kept_runtime)
    progress.stash_oid = backup_oid
    if backup_oid:
        us.write_state({'stashed': True})
    progress.merging = True
    update_recovery.start(
        ROOT,
        us.STATE_DIR,
        english=_say('vi', 'en') == 'en',
        stage='merging',
        old_sha=a.old_sha,
        stash=backup_oid,
        port=str(a.port),
    )
    pull, tree_safe = merge_release()
    if pull.returncode != 0:
        update_recovery.record(stage='over')
        return _merge_failed(a, mode, pull, tree_safe, backup_oid, kept_runtime)
    update_recovery.record(stage='merged', new_sha=_head_hien_tai())
    restored, backup_note = _reapply_on_new_release(backup_oid)
    update_recovery.record(restored=restored, stash_note=backup_note)
    put_back_runtime_state(kept_runtime)

    us.write_state({'phase': 'installing'})
    log('Cài thư viện…')
    new_pip = pip_install()

    us.write_state({'phase': 'restarting'})
    log('Khởi động bản mới…')
    before_start = mark_server_logs()
    start_server(mode, a.port)

    us.write_state({'phase': 'health_check'})
    log('Kiểm tra sức khoẻ…')
    healthy = poll_health(a.port, 90)
    running_version = read_current_version()
    verdict = us.update_outcome(healthy, running_version, a.old_version, wanted)
    log(f'health={healthy} current={running_version} → {verdict}')
    backup = (backup_oid, restored, backup_note)
    if verdict == 'success':
        progress.new_is_up = True
        return _new_version_runs(running_version, backup)
    if verdict == 'version_mismatch':
        return _version_unchanged(running_version, wanted, pull, backup)

    # need_rollback. Read the failed start's output first: starting the old release below rotates
    # or appends to the very same log.
    cause = record_startup_failure(mode, before_start)
    log('Bản mới KHÔNG lên được → tự lùi về bản cũ…')
    us.write_state({'phase': 'rolling_back', 'cause': cause or None})
    return _roll_back(a, mode, cause, backup, kept_runtime, new_pip)


class _Progress:
    """How far the running update got, for the recovery after a crash of the updater itself."""

    def __init__(self):
        self.server_stopped = False
        self.runtime = {}
        self.stash_oid = ''
        self.merging = False
        self.new_is_up = False


def _recover_from_crash(a, mode, exc, progress):
    """The updater hit an error nobody planned for. Go back to the old release and start it; every
    step is tried even when the one before it failed, and the screen always gets an answer."""
    log('Updater gặp lỗi ngoài dự kiến:\n' + ''.join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    ))
    cause = f'{type(exc).__name__}: {exc}'[:300]
    notes = ''
    if progress.merging and a.old_sha:
        with suppress(Exception):
            clear_stale_git_locks()
            _keep_loose_changes()
            update_recovery.record(
                stage='rolling_back', new_sha=_head_hien_tai(), outcome=_rolled_back_text(cause)
            )
            back = reset_to(a.old_sha).returncode == 0
            if not back:
                notes = ' ' + _unsafe_tree_note(progress.stash_oid)
            elif progress.stash_oid:
                notes = _restore_after_failed_merge(progress.stash_oid)
        with suppress(Exception):
            pip_install()
    elif progress.stash_oid:
        with suppress(Exception):
            notes = _restore_after_failed_merge(progress.stash_oid)
    with suppress(Exception):
        put_back_runtime_state(progress.runtime)
    old_is_up = False
    with suppress(Exception):
        stop_server(mode, 0, a.port)  # the new release may be half up on the same port
        time.sleep(2)
    with suppress(Exception):
        start_server(mode, a.port)
        old_is_up = poll_health(a.port, 90)
    if old_is_up:
        outcome = _say(
            f'Cập nhật gặp lỗi ({cause}), Naota đã chạy lại bản cũ.',
            f'The update hit an error ({cause}); Naota is running the old version again.',
        )
    else:
        outcome = _say(
            f'Cập nhật gặp lỗi ({cause}) và bản cũ chưa lên lại. Mở Naota bằng tay để chạy tiếp.',
            f'The update hit an error ({cause}) and the old version is not back up. '
            'Start Naota by hand to continue.',
        )
    _fail('rolled_back' if old_is_up else 'rollback_failed', outcome + notes)
    return 1


def _print_plan(a):
    """--dry-run: say what would happen, touch nothing."""
    source = release_source()
    steps = [
        'stop',
        f'fetch({source[0]}/{source[1]}) + merge(stash nếu bẩn)',
        'pip',
        'start',
        f'health({a.port})',
        f"rollback(reset {a.old_sha or '?'}) nếu không lên",
    ]
    print('PLAN: ' + ' -> '.join(steps))
    return 0


def _hand_to_systemd_worker(a):
    try:
        launched = _launch_systemd_worker(a)
    except Exception as exc:
        # Whatever goes wrong, the update must end on screen; a dead launcher used to leave the
        # screen on "preparing" for ever.
        reason = _no_worker_text() + f'{type(exc).__name__}: {exc}'[:400]
        log(reason)
        _fail('error', reason)
        return 1
    return 0 if launched else 1


def main():
    args = _parse_args()
    if args.dry_run:
        return _print_plan(args)
    if args.resume:
        resume_unfinished(starting=True)
        return 0
    if args.recheck:
        return recheck_release(service_mode())
    mode = service_mode()
    if mode == 'systemd':
        if not args.systemd_worker:
            return _hand_to_systemd_worker(args)
        if args.restart_by_signal:
            mode = 'systemd-signal'
    return _update(args, mode)


if __name__ == '__main__':
    sys.exit(main())
