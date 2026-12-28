"""An update that stops half way never leaves the owner without Naota.

Real Git repositories, the real updater code (stash, fetch, merge, reset). Only the server is
faked: stopping, starting, /health and pip. Whatever breaks (a merge killed half way with its lock
file left behind, a conflict that cannot be aborted, a tree that is dirty after the merge, the
owner's own unfinished merge or rebase, a crash inside the updater), three things must hold:

- the server is started again, and the code it runs is the OLD release;
- every file of the owner's is still there, in the tree or in a named backup;
- the update screen gets a final state instead of waiting for ever.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

STATE = Path(tempfile.mkdtemp(prefix='naota-broken-git-state-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
import updater  # noqa: E402

real_run = updater.run
updater.LOCK_WAIT_S = 0.2
# Other git processes of this machine (parallel tests, an editor) must not decide the outcome here.
updater.update_recovery.git_running = lambda: False
PIP_FINE = SimpleNamespace(returncode=0)
FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


def git(repo, *args, ok=True):
    done = subprocess.run(
        ['git', *(str(a) for a in args)],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    if ok:
        assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def write(repo, rel, text):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


def read(repo, rel):
    path = repo / rel
    return path.read_text(encoding='utf-8') if path.exists() else None


def commit(repo, files, message):
    for rel, text in files.items():
        write(repo, rel, text)
    git(repo, 'add', '-f', *files)
    git(repo, 'commit', '-q', '-m', message)
    return git(repo, 'rev-parse', 'HEAD')


def identity(repo):
    git(repo, 'config', 'user.name', 'Naota Test')
    git(repo, 'config', 'user.email', 'naota-test@example.invalid')
    git(repo, 'config', 'core.autocrlf', 'false')


def update(install, release, health, **fakes):
    """updater.main() on `install`; returns (state, [(HEAD, app.py) at each server start])."""
    state, started = {}, []
    answers = iter(health)
    stand_ins = {
        'ROOT': install,
        'release_source': lambda: (release.as_uri(), 'main'),
        'service_mode': lambda *a: 'nohup',
        'stop_server': lambda *a: None,
        'start_server': lambda *a: started.append(
            (git(install, 'rev-parse', 'HEAD'), read(install, 'server/app.py'))
        ),
        'poll_health': lambda *a: next(answers, True),
        'pip_install': lambda: PIP_FINE,
        'mark_server_logs': lambda: None,
        'record_startup_failure': lambda *a: '',
        **fakes,
    }
    argv = ['updater.py', '--old-sha', git(install, 'rev-parse', 'HEAD')]
    argv += ['--old-version', '1.0.0', '--target', '2.0.0', '--port', '7999']
    with (
        patch.object(sys, 'argv', argv),
        patch.multiple(updater, **stand_ins),
        patch.object(updater.time, 'sleep', lambda _s: None),
        patch.object(updater.us, 'write_state', state.update),
        patch.object(updater.us, 'record_boot_version', lambda _v: None),
    ):
        try:
            updater.main()
        except Exception as exc:  # noqa: BLE001 - before the fix a crash simply left the server off
            state['crashed'] = f'{type(exc).__name__}: {exc}'
    return state, started


def back_on_old(label, install, old_sha, state, started):
    check(f'{label}: the server was started again', bool(started), state)
    check(f'{label}: on the old code', bool(started) and started[-1] == (old_sha, 'old\n'), started)
    check(f'{label}: the screen gets a final state', bool(state.get('finished_at')), state)
    check(f'{label}: the .env is untouched', read(install, '.env') == 'SECRET=keep-me\n')
    check(f'{label}: the untracked note is untouched', read(install, 'note.txt') == 'mine\n')


with tempfile.TemporaryDirectory(prefix='naota-broken-git-', ignore_cleanup_errors=True) as folder:
    scratch = Path(folder)
    release = scratch / 'release'
    release.mkdir()
    git(release, 'init', '-q', '-b', 'main')
    identity(release)
    base = {
        '.gitignore': '.env\n*.db\n',
        'VERSION': '1.0.0\n',
        'server/app.py': 'old\n',
        'config.txt': 'base\n',
        'shared.txt': 'shared\n',
    }
    commit(release, base, 'release 1.0.0')

    def install_named(name):
        target = scratch / name
        git(scratch, 'clone', '-q', release.as_uri(), target)
        identity(target)
        write(target, '.env', 'SECRET=keep-me\n')
        write(target, 'note.txt', 'mine\n')
        return target

    names = 'dirty killed unabortable busy merging rebasing locked live crash rollback ignored ledger'
    installs = {name: install_named(name) for name in names.split()}
    two = commit(
        release,
        {
            'VERSION': '2.0.0\n',
            'server/app.py': 'new\n',
            'server/extra.py': 'added by the release\n',
            'server/other.py': 'also added\n',
            'shared.txt': 'release edit\n',
            'data.db': 'release copy\n',
        },
        'release 2.0.0',
    )

    # ----- the tree is dirty right after the merge (a hook, a filter, another program) -----
    box = installs['dirty']
    write(box, 'config.txt', 'my edit\n')
    hook = box / '.git' / 'hooks' / 'post-merge'
    hook.write_text('#!/bin/sh\necho surprise >> server/app.py\n', encoding='utf-8', newline='\n')
    hook.chmod(0o755)
    old = git(box, 'rev-parse', 'HEAD')
    state, started = update(box, release, [True])
    back_on_old('dirty after merge', box, old, state, started)
    check('dirty after merge: my edit is back', read(box, 'config.txt') == 'my edit\n', state)

    # ----- git killed half way (out of memory): lock file, half-written and new files -----
    box = installs['killed']
    write(box, 'config.txt', 'my edit\n')
    old = git(box, 'rev-parse', 'HEAD')

    def killed_merge(cmd):
        if cmd[:2] == ['git', 'merge'] and 'FETCH_HEAD' in cmd:
            write(box, 'server/app.py', 'half wri')
            write(box, 'server/extra.py', 'added by the release\n')
            write(box, 'server/other.py', 'also ad')
            write(box, '.git/index.lock', '')
            return subprocess.CompletedProcess(cmd, -9, '', '')
        return real_run(cmd)

    state, started = update(box, release, [True], run=killed_merge)
    back_on_old('merge killed', box, old, state, started)
    check('merge killed: my edit is back', read(box, 'config.txt') == 'my edit\n', state)
    check('merge killed: no lock left behind', not (box / '.git' / 'index.lock').exists())
    # What the killed merge had already written must not block every later update.
    state, started = update(box, release, [True])
    check('merge killed: the next update succeeds', state.get('result') == 'success', state)
    check('merge killed: next update runs the new code', started and started[-1] == (two, 'new\n'))

    # ----- a conflict whose `git merge --abort` fails -----
    box = installs['unabortable']
    old = commit(box, {'shared.txt': 'my own line\n'}, 'my own commit')

    def abort_fails(cmd):
        if cmd == ['git', 'merge', '--abort']:
            return subprocess.CompletedProcess(cmd, 128, '', 'fatal: could not reset index file')
        return real_run(cmd)

    state, started = update(box, release, [True], run=abort_fails)
    back_on_old('abort fails', box, old, state, started)
    check('abort fails: my commit is in place', read(box, 'shared.txt') == 'my own line\n')
    check('abort fails: nothing half merged', git(box, 'ls-files', '-u') == '')
    check('abort fails: the conflict is explained', 'shared.txt' in (state.get('error') or ''), state)

    # ----- another program writes a tracked file between the stash and the merge -----
    box = installs['busy']
    write(box, 'config.txt', 'my edit\n')
    old = git(box, 'rev-parse', 'HEAD')
    real_stash = updater.stash_local_changes

    def stash_then_write():
        outcome = real_stash()
        write(box, 'shared.txt', 'written meanwhile\n')
        return outcome

    state, started = update(box, release, [True], stash_local_changes=stash_then_write)
    back_on_old('busy tree', box, old, state, started)
    check('busy tree: my edit is back', read(box, 'config.txt') == 'my edit\n', state)
    check('busy tree: the late write is kept', read(box, 'shared.txt') == 'written meanwhile\n')

    # ----- the owner's own unfinished merge, with a conflict -----
    box = installs['merging']
    commit(box, {'shared.txt': 'ours\n'}, 'ours')
    git(box, 'switch', '-q', '-c', 'side', 'HEAD~1')
    commit(box, {'shared.txt': 'theirs\n'}, 'theirs')
    git(box, 'switch', '-q', 'main')
    git(box, 'merge', 'side', ok=False)
    old = git(box, 'rev-parse', 'HEAD')
    conflicted = read(box, 'shared.txt')
    state, started = update(box, release, [True])
    back_on_old('unfinished merge', box, old, state, started)
    check('unfinished merge: left exactly as it was', read(box, 'shared.txt') == conflicted)

    # ----- the owner's own unfinished rebase -----
    box = installs['rebasing']
    commit(box, {'shared.txt': 'ours\n'}, 'ours')
    git(box, 'switch', '-q', '-c', 'side', 'HEAD~1')
    commit(box, {'shared.txt': 'theirs\n'}, 'theirs')
    git(box, 'rebase', 'main', ok=False)
    old = git(box, 'rev-parse', 'HEAD')
    conflicted = read(box, 'shared.txt')
    state, started = update(box, release, [True])
    back_on_old('unfinished rebase', box, old, state, started)
    check('unfinished rebase: left exactly as it was', read(box, 'shared.txt') == conflicted)

    # ----- a lock file from an old crash, there before the update -----
    box = installs['locked']
    write(box, 'config.txt', 'my edit\n')
    write(box, '.git/index.lock', '')
    write(box, '.git/refs/heads/main.lock', '')
    state, started = update(box, release, [True])
    check('old lock: the update goes through', state.get('result') == 'success', state)
    check('old lock: the new code runs', bool(started) and started[-1] == (two, 'new\n'), started)
    check('old lock: my edit is in place', read(box, 'config.txt') == 'my edit\n')

    # ----- the same lock while some git is running, or when that cannot be told: it stays -----
    box = installs['live']
    write(box, 'config.txt', 'my edit\n')
    write(box, '.git/index.lock', 'owned')
    old = git(box, 'rev-parse', 'HEAD')
    for answer in (True, None):
        with patch.object(updater.update_recovery, 'git_running', lambda answer=answer: answer):
            state, started = update(box, release, [True])
        back_on_old(f'git running: {answer}', box, old, state, started)
        check(f'git running: {answer}: its lock is not touched', read(box, '.git/index.lock') == 'owned')
        check(f'git running: {answer}: my edit is in place', read(box, 'config.txt') == 'my edit\n')

    # ----- a fresh lock is not old enough, even with no git in sight -----
    with (
        patch.object(updater, 'LOCK_WAIT_S', 3600),
        patch.object(updater, '_poll', lambda settled, *_a: settled()),
        patch.object(updater, 'ROOT', box),
    ):
        updater.clear_stale_git_locks()
    check('fresh lock: not touched', read(box, '.git/index.lock') == 'owned')

    # ----- the updater itself crashes after the merge -----
    box = installs['crash']
    write(box, 'config.txt', 'my edit\n')
    old = git(box, 'rev-parse', 'HEAD')
    pips = []

    def pip_crashes_once():
        pips.append(1)
        if len(pips) == 1:
            raise OSError('No space left on device')
        return PIP_FINE

    state, started = update(box, release, [True], pip_install=pip_crashes_once)
    back_on_old('updater crash', box, old, state, started)
    check('updater crash: my edit is back', read(box, 'config.txt') == 'my edit\n', state)
    check('updater crash: the cause is on screen', 'No space left' in (state.get('error') or ''), state)

    # ----- the new version does not start and a lock file is in the way of the rollback -----
    box = installs['rollback']
    write(box, 'config.txt', 'my edit\n')
    old = git(box, 'rev-parse', 'HEAD')

    def lock_then_say_down(*_args):
        write(box, '.git/index.lock', '')
        return ''

    state, started = update(
        box, release, [False, True], record_startup_failure=lock_then_say_down
    )
    back_on_old('locked rollback', box, old, state, started)
    check('locked rollback: reported rolled back', state.get('result') == 'rolled_back', state)
    check('locked rollback: my edit is back', read(box, 'config.txt') == 'my edit\n', state)

    # ----- git merge silently replaces an IGNORED file the release now ships -----
    box = installs['ignored']
    write(box, 'data.db', 'my ignored data\n')
    state, started = update(box, release, [True])
    check('ignored file: the update succeeds', state.get('result') == 'success', state)
    copies = [p.read_text(encoding='utf-8') for p in STATE.rglob('data.db')]
    check('ignored file: the owner\'s copy was kept', copies == ['my ignored data\n'], copies)

    # ----- the release is up and healthy, only the last note about it fails: it stays -----
    box = installs['ledger']
    with patch.object(updater, '_settle_backup', side_effect=OSError('No space left on device')):
        state, started = update(box, release, [True])
    check('failed last note: reported as a success', state.get('result') == 'success', state)
    check('failed last note: the server was started once', len(started) == 1, started)

    # ----- run(): a missing program or odd bytes are a failed step, not a crash -----
    with patch.object(updater, 'ROOT', scratch):
        try:
            missing = updater.run(['naota-no-such-program'])
            check('missing program: a failed step', missing.returncode != 0)
        except OSError as exc:
            check('missing program: a failed step', False, exc)
        odd = [sys.executable, '-c', r"import sys; sys.stdout.buffer.write(b'\xc4\x90\x81\x8d ok')"]
        with patch.dict(os.environ, {'PYTHONUTF8': '0'}):
            printed = updater.run(odd).stdout
        check('UTF-8 output is read as UTF-8', '\u0110' in (printed or ''), repr(printed))

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: a broken update always ends with the old version running')
