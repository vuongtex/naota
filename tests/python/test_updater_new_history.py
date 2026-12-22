"""The release branch starts over from a single new root commit: updates must keep working.

Run against real Git repositories. A local repository plays GitHub; its `main` is replaced by an
orphan commit holding the same files plus a change, the way the public history would be replaced.
Installs are cloned from it the three ways Naota installs are made (full, --filter=blob:none,
--depth 1) and updated with the real updater code (git, stash, merge, rollback). Only the server
itself is faked: stopping, starting, /health and pip.

What must hold:
- a normal fast-forward update behaves as before (and records the release it merged);
- with a clean install the updater moves to the new history; untracked files and ignored data
  (brains, .env) stay byte for byte; tracked edits come back (or stay in git stash when they clash);
  the old HEAD is kept under refs/naota/lich-su-cu-*;
- a new release that does not start rolls back onto the OLD history, edits and data intact;
- an install with commits of its own, or with an ignored file where the new tree puts a file, is
  refused with nothing changed and the old server started again;
- update.sh does the same switch instead of dying on `git pull --ff-only`.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-new-history-state-')
import updater  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
IDENTITY = {'user.name': 'Naota Test', 'user.email': 'naota-test@example.invalid'}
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


def identity(repo):
    for key, value in IDENTITY.items():
        git(repo, 'config', key, value)


def write(repo, rel, text):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


def read(repo, rel):
    return (repo / rel).read_text(encoding='utf-8')


def commit(repo, files, message):
    for rel, text in files.items():
        write(repo, rel, text)
    git(repo, 'add', *files)
    git(repo, 'commit', '-q', '-m', message)
    return git(repo, 'rev-parse', 'HEAD')


BASE_FILES = {
    '.gitignore': 'brain/\n.env\n*.db\n',
    'VERSION': '1.0.0\n',
    'config.txt': 'base\n',
    'shared.txt': 'shared\n',
    'server/app.py': 'print("old")\n',
}


def make_release(scratch):
    """The 'GitHub' repository: two related releases, served through file:// for partial clones."""
    release = scratch / 'release'
    release.mkdir()
    git(release, 'init', '-q', '-b', 'main')
    identity(release)
    git(release, 'config', 'uploadpack.allowFilter', 'true')
    git(release, 'config', 'uploadpack.allowAnySHA1InWant', 'true')
    commit(release, BASE_FILES, 'release 1.0.0')
    return release


def rewrite_history(release, extra=None):
    """Replace main by ONE root commit: the same tree plus a change, like the planned new repo."""
    git(release, 'checkout', '-q', '--orphan', 'fresh')
    files = {'VERSION': '3.0.0\n', 'server/app.py': 'print("new root")\n', 'NEW.md': 'hi\n'}
    files.update(extra or {})
    for rel, text in files.items():
        write(release, rel, text)
    git(release, 'add', '-A')
    git(release, 'add', '-f', '--', *files)
    git(release, 'commit', '-q', '-m', 'NAOTA 3.0.0')
    git(release, 'branch', '-f', 'main', 'fresh')
    git(release, 'checkout', '-q', 'main')
    git(release, 'branch', '-D', 'fresh')
    return git(release, 'rev-parse', 'HEAD')


def clone(release, target, *how):
    git(release.parent, 'clone', '-q', *how, '--branch', 'main', release.as_uri(), target)
    identity(target)
    return target


def owner_data(install):
    """The owner's own things: untracked notes, an ignored brain and .env, a tracked edit."""
    write(install, 'notes-of-mine.txt', 'my untracked note\n')
    write(install, 'brain/memory/MEMORY.md', '- my memory\n')
    write(install, '.env', 'SECRET=keep-me\n')
    write(install, 'naota.db', 'binary-ish data\n')
    write(install, 'config.txt', 'base\nmy tracked edit\n')


def owner_data_intact(install, label, tracked_edit=True):
    check(f'{label}: untracked file kept', read(install, 'notes-of-mine.txt') == 'my untracked note\n')
    check(f'{label}: ignored brain kept', read(install, 'brain/memory/MEMORY.md') == '- my memory\n')
    check(f'{label}: ignored .env kept', read(install, '.env') == 'SECRET=keep-me\n')
    check(f'{label}: ignored db kept', read(install, 'naota.db') == 'binary-ish data\n')
    if tracked_edit:
        check(
            f'{label}: tracked edit back in the tree',
            read(install, 'config.txt') == 'base\nmy tracked edit\n',
            read(install, 'config.txt'),
        )


def run_update(install, health, old_version='1.0.0', target=''):
    """updater._update on `install` with real git; the server is faked. Returns (code, state)."""
    state = {}
    started = []
    old_sha = git(install, 'rev-parse', 'HEAD')
    args = SimpleNamespace(
        old_sha=old_sha, old_version=old_version, target=target, port='7999', server_pid=0
    )
    answers = iter(health)
    fakes = {
        'ROOT': install,
        'release_source': lambda: (str(RELEASE_URL[0]), 'main'),
        'stop_server': lambda *a: None,
        'start_server': lambda *a: started.append(git(install, 'rev-parse', 'HEAD')),
        'poll_health': lambda *a: next(answers),
        'pip_install': lambda: PIP_FINE,
        'mark_server_logs': lambda: None,
        'record_startup_failure': lambda *a: '',
    }
    with (
        patch.multiple(updater, **fakes),
        patch.object(updater.time, 'sleep', lambda _s: None),
        patch.object(updater.us, 'write_state', state.update),
        patch.object(updater.us, 'record_boot_version', lambda _v: None),
    ):
        code = updater._update(args, 'nohup')
    return code, state, started, old_sha


def old_history_refs(install):
    listed = git(install, 'for-each-ref', '--format=%(objectname)', 'refs/naota/lich-su-cu-*')
    return listed.split()


RELEASE_URL = ['']

with tempfile.TemporaryDirectory(prefix='naota-new-history-') as folder:
    scratch = Path(folder)
    release = make_release(scratch)
    RELEASE_URL[0] = release.as_uri()

    # Installs made before the rewrite, the three ways Naota installs are cloned.
    full = clone(release, scratch / 'full')
    blobless = clone(release, scratch / 'blobless', '--filter=blob:none')
    shallow = clone(release, scratch / 'shallow', '--depth', '1')
    rollback = clone(release, scratch / 'rollback')
    owned = clone(release, scratch / 'owned')
    blocked = clone(release, scratch / 'blocked')
    clashing = clone(release, scratch / 'clashing')
    shell = clone(release, scratch / 'shell')

    # ----- 1. a normal related release: fast-forward exactly as before -----
    two = commit(release, {'VERSION': '2.0.0\n'}, 'release 2.0.0')
    for install in (full, blobless, shallow, rollback, owned, blocked, clashing):
        owner_data(install)
        code, state, _started, _old = run_update(install, [True], target='2.0.0')
        name = install.name
        check(f'{name}: normal update succeeds', code == 0 and state.get('result') == 'success', state)
        check(f'{name}: fast-forwarded to the release', git(install, 'rev-parse', 'HEAD') == two)
        check(
            f'{name}: release recorded',
            git(install, 'rev-parse', updater.RELEASE_REF) == two,
        )
        check(f'{name}: no old-history marker on a normal update', old_history_refs(install) == [])
        owner_data_intact(install, f'{name} normal')

    # Commits of the owner's own, and an ignored file where the new tree puts a file.
    git(owned, 'add', 'config.txt')
    git(owned, 'commit', '-q', '-m', 'my own commit')
    write(owned, 'config.txt', 'base\nmy tracked edit\n')
    write(blocked, 'data.db', 'my ignored data\n')

    # ----- 2. the public history starts over -----
    new_root = rewrite_history(release, {'data.db': 'release copy\n', 'shared.txt': 'shared v3\n'})
    check('release now has a single root commit', git(release, 'rev-list', '--count', 'main') == '1')

    for install in (full, blobless, shallow):
        name = install.name
        before = git(install, 'rev-parse', 'HEAD')
        code, state, started, _old = run_update(install, [True], target='3.0.0')
        check(f'{name}: switched to the new history', code == 0 and state.get('result') == 'success', state)
        check(f'{name}: HEAD is the new root', git(install, 'rev-parse', 'HEAD') == new_root)
        check(f'{name}: still on branch main', git(install, 'branch', '--show-current') == 'main')
        check(f'{name}: new files present', read(install, 'VERSION') == '3.0.0\n')
        check(f'{name}: old HEAD kept under refs/naota', old_history_refs(install) == [before])
        check(f'{name}: release ref moved', git(install, 'rev-parse', updater.RELEASE_REF) == new_root)
        check(f'{name}: stash dropped after success', git(install, 'stash', 'list') == '')
        check(f'{name}: tracked tree clean apart from the edit', git(
            install, 'status', '--porcelain', '--untracked-files=no') == 'M config.txt')
        owner_data_intact(install, f'{name} switch')

    # A second update on the new history is a plain fast-forward again.
    four = commit(release, {'VERSION': '4.0.0\n'}, 'release 4.0.0')
    code, state, _s, _o = run_update(full, [True], target='4.0.0')
    check('full: next release on the new history fast-forwards', code == 0 and git(
        full, 'rev-parse', 'HEAD') == four, state)
    check('full: no second old-history marker', len(old_history_refs(full)) == 1)
    git(release, 'reset', '-q', '--hard', new_root)

    # ----- 3. the new release does not start: roll back onto the OLD history -----
    code, state, started, old_sha = run_update(rollback, [False, True], target='3.0.0')
    check('rollback: reported rolled_back', code == 0 and state.get('result') == 'rolled_back', state)
    check('rollback: HEAD back on the old commit', git(rollback, 'rev-parse', 'HEAD') == old_sha)
    check('rollback: old VERSION back', read(rollback, 'VERSION') == '2.0.0\n')
    check('rollback: new files gone', not (rollback / 'NEW.md').exists())
    check('rollback: old history still kept', old_history_refs(rollback) == [old_sha])
    owner_data_intact(rollback, 'rollback')
    # Pressing Update again after the rollback (release fixed) must not be refused.
    code, state, _s, _o = run_update(rollback, [True], target='3.0.0')
    check('rollback: retry after the rollback succeeds', code == 0 and git(
        rollback, 'rev-parse', 'HEAD') == new_root, state)
    owner_data_intact(rollback, 'rollback retry')

    # ----- 4. refused: the owner has commits of their own -----
    own_head = git(owned, 'rev-parse', 'HEAD')
    code, state, started, _o = run_update(owned, [True], target='3.0.0')
    check('owned: refused', code == 1 and state.get('result') == 'pull_failed', state)
    check('owned: message names the own commits', 'commit' in (state.get('error') or ''), state)
    check('owned: HEAD untouched', git(owned, 'rev-parse', 'HEAD') == own_head)
    check('owned: old server started again', started == [own_head])
    check('owned: no marker written', old_history_refs(owned) == [])
    owner_data_intact(owned, 'owned')

    # ----- 5. refused: an ignored file sits where the new tree adds one -----
    blocked_head = git(blocked, 'rev-parse', 'HEAD')
    code, state, started, _o = run_update(blocked, [True], target='3.0.0')
    check('blocked: refused', code == 1 and state.get('result') == 'pull_failed', state)
    check('blocked: names the file', 'data.db' in (state.get('error') or ''), state)
    check('blocked: HEAD untouched', git(blocked, 'rev-parse', 'HEAD') == blocked_head)
    check('blocked: ignored file not overwritten', read(blocked, 'data.db') == 'my ignored data\n')
    owner_data_intact(blocked, 'blocked')

    # ----- 6. a tracked edit that clashes with the new tree stays in git stash -----
    write(clashing, 'shared.txt', 'my clashing edit\n')
    code, state, _s, _o = run_update(clashing, [True], target='3.0.0')
    check('clashing: on the new root', git(clashing, 'rev-parse', 'HEAD') == new_root, state)
    check('clashing: reported, not silent', code == 1 and 'git stash' in (state.get('error') or ''), state)
    kept = git(clashing, 'show', 'stash@{0}:shared.txt', ok=False)
    check('clashing: edit kept in git stash', kept == 'my clashing edit', kept)
    owner_data_intact(clashing, 'clashing', tracked_edit=False)

    # ----- 7. update.sh: the same switch instead of a --ff-only dead end -----
    bash = shutil.which('bash')
    if not bash:
        print('skip update.sh: no bash')
    else:
        script = (REPO_ROOT / 'update.sh').read_text(encoding='utf-8')
        start = script.index('# ---------------------------------------------------------------- lấy mã mới')
        stop = script.index('# ---------------------------------------------------------------- chạy\n', start)
        functions = scratch / 'pull-functions.sh'
        functions.write_text('set -euo pipefail\n' + script[start:stop] + 'pull_release\n',
                             encoding='utf-8', newline='\n')
        write(shell, '.env', 'SECRET=keep-me\n')
        write(shell, 'notes-of-mine.txt', 'my untracked note\n')
        write(shell, 'config.txt', 'base\nshell edit\n')
        shell_old = git(shell, 'rev-parse', 'HEAD')
        done = subprocess.run([bash, functions.as_posix()], cwd=shell, capture_output=True, text=True,
                              encoding='utf-8', errors='replace')
        check('update.sh: switch succeeds', done.returncode == 0, done.stdout + done.stderr)
        check('update.sh: HEAD is the new root', git(shell, 'rev-parse', 'HEAD') == new_root)
        check('update.sh: old history kept', old_history_refs(shell) == [shell_old])
        check('update.sh: .env kept', read(shell, '.env') == 'SECRET=keep-me\n')
        check('update.sh: untracked kept', read(shell, 'notes-of-mine.txt') == 'my untracked note\n')
        check('update.sh: non-clashing edit kept', read(shell, 'config.txt') == 'base\nshell edit\n')
        again = subprocess.run([bash, functions.as_posix()], cwd=shell, capture_output=True,
                               text=True, encoding='utf-8', errors='replace')
        check('update.sh: next run is a normal pull', again.returncode == 0, again.stdout + again.stderr)

        # update.sh refuses an install with its own commit, changing nothing.
        mine = clone(release, scratch / 'shell-mine')
        git(release, 'checkout', '-q', '--orphan', 'again')
        write(release, 'VERSION', '5.0.0\n')
        git(release, 'add', '-A')
        git(release, 'commit', '-q', '-m', 'second fresh root')
        git(release, 'branch', '-f', 'main', 'again')
        git(release, 'checkout', '-q', 'main')
        commit(mine, {'mine.txt': 'mine\n'}, 'my own commit')
        mine_head = git(mine, 'rev-parse', 'HEAD')
        refused = subprocess.run([bash, functions.as_posix()], cwd=mine, capture_output=True,
                                 text=True, encoding='utf-8', errors='replace')
        check('update.sh: own commit refused', refused.returncode != 0, refused.stdout)
        check('update.sh: refusal explains', 'commit(s) of' in refused.stdout, refused.stdout)
        check('update.sh: HEAD untouched', git(mine, 'rev-parse', 'HEAD') == mine_head)

        # update.sh refuses to put a release file over an ignored file of the owner.
        guarded = clone(release, scratch / 'shell-guarded')
        write(guarded, 'secret.db', 'my ignored data\n')
        guarded_head = git(guarded, 'rev-parse', 'HEAD')
        git(release, 'checkout', '-q', '--orphan', 'third')
        write(release, 'secret.db', 'release copy\n')
        git(release, 'add', '-A')
        git(release, 'add', '-f', 'secret.db')
        git(release, 'commit', '-q', '-m', 'third fresh root')
        git(release, 'branch', '-f', 'main', 'third')
        git(release, 'checkout', '-q', 'main')
        stopped = subprocess.run([bash, functions.as_posix()], cwd=guarded, capture_output=True,
                                 text=True, encoding='utf-8', errors='replace')
        check('update.sh: ignored file in the way refused', stopped.returncode != 0, stopped.stdout)
        check('update.sh: names the file', 'secret.db' in stopped.stdout, stopped.stdout)
        check('update.sh: ignored file intact', read(guarded, 'secret.db') == 'my ignored data\n')
        check('update.sh: HEAD untouched (guarded)', git(guarded, 'rev-parse', 'HEAD') == guarded_head)

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: a release that starts a new history updates safely')
