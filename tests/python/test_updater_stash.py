"""The updater sets the owner's local edits aside before an update; this checks that against a
real Git repository.

A backup that collides with the new release has to be kept, never thrown away. And when the
update is undone, the edits must be reapplied first, with the backup removed only afterwards.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import os, subprocess, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-stash-state-')
import updater  # noqa: E402

OLD_SHA = 'a' * 40
BACKUP_OID = 'b' * 40
QUIET_RUN = SimpleNamespace(returncode=0, stdout='', stderr='')
PIP_FINE = SimpleNamespace(returncode=0)
TEST_IDENTITY = {'user.name': 'Naota Test', 'user.email': 'naota-test@example.invalid'}


def run_git(cwd, *args):
    """Run one git command in `cwd`, insist that it worked and give back its trimmed stdout."""
    proc = subprocess.run(
        ['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    assert proc.returncode == 0, (args, proc.stderr, proc.stdout)
    return proc.stdout.strip()


def commit_file(repo, path, text, message):
    path.write_text(text, encoding='utf-8')
    run_git(repo, 'add', path.name)
    run_git(repo, 'commit', '-m', message)


def backup_ref(repo):
    return run_git(repo, 'rev-parse', 'refs/stash')


def check_real_backup(repo):
    """Back up an edit, fail to reapply it over a clashing release, then reapply it cleanly once
    the release commit is gone."""
    run_git(repo, 'init')
    for key, value in TEST_IDENTITY.items():
        run_git(repo, 'config', key, value)
    settings = repo / 'config.txt'
    commit_file(repo, settings, 'base\n', 'base')

    def contents():
        return settings.read_text(encoding='utf-8')

    settings.write_text('local change\n', encoding='utf-8')
    oid, err = updater.stash_local_changes()
    assert not err and len(oid) == 40, (oid, err)
    assert contents() == 'base\n'
    assert backup_ref(repo) == oid

    # The release rewrites that very line, so putting the backup back on top must collide.
    commit_file(repo, settings, 'release change\n', 'release')
    applied, err = updater.restore_local_changes(oid)
    assert not applied and err
    assert contents() == 'release change\n'
    assert run_git(repo, 'status', '--porcelain') == ''
    assert backup_ref(repo) == oid
    assert updater.drop_update_stash(oid, applied) is False
    assert backup_ref(repo) == oid

    # With the release commit undone the backup goes back without trouble and may be dropped.
    run_git(repo, 'reset', '--hard', 'HEAD~1')
    applied, err = updater.restore_local_changes(oid)
    assert applied and not err
    assert contents() == 'local change\n'
    assert updater.drop_update_stash(oid, applied) is True
    assert run_git(repo, 'stash', 'list') == ''


def ignore_args(*_args):
    return None


def call_main(health_results, restore_results):
    """Drive updater.main() with every outside effect replaced, so no server is touched."""
    written = {}
    dropped_calls = []
    next_restore = iter(restore_results)
    next_health = iter(health_results)

    def only_git_reset(command):
        assert command[:2] == ['git', 'reset'], command
        return QUIET_RUN

    def record_drop(oid, restored):
        dropped_calls.append((oid, restored))
        return True

    fakes = {
        'service_mode': lambda: 'nohup',
        'stop_server': ignore_args,
        'start_server': ignore_args,
        'resume_unfinished': lambda: False,
        'clear_stale_git_locks': lambda: False,
        'set_aside_runtime_state': lambda: {},  # leave the files of this checkout alone
        'stash_local_changes': lambda: (BACKUP_OID, ''),
        'restore_local_changes': lambda oid: next(next_restore),
        'drop_update_stash': record_drop,
        'merge_release': lambda: (QUIET_RUN, True),
        'run': only_git_reset,
        'pip_install': lambda: PIP_FINE,
        'poll_health': lambda *_args: next(next_health),
        'read_current_version': lambda: '2.0.0',
        '_head_hien_tai': lambda: OLD_SHA,
    }
    argv = ['updater.py', '--old-sha', OLD_SHA, '--old-version', '1.0.0', '--target', '2.0.0']
    with (
        patch.object(sys, 'argv', argv),
        patch.multiple(updater, **fakes),
        patch.object(updater.time, 'sleep', lambda _: None),
        patch.object(updater.us, 'write_state', written.update),
        patch.object(updater.us, 'record_boot_version', lambda version: None),
    ):
        exit_code = updater.main()
    return exit_code, written, dropped_calls


with tempfile.TemporaryDirectory(prefix='naota-updater-stash-') as folder:
    sandbox = Path(folder)
    with patch.object(updater, 'ROOT', sandbox):
        check_real_backup(sandbox)

# Healthy new release, but the backup will not go back: report it and keep the backup.
exit_code, written, dropped_calls = call_main([True], [(False, 'conflict')])
assert exit_code == 1 and written['result'] == 'error'
assert written['stashed'] is True and 'git stash' in written['error']
assert dropped_calls == [], 'Conflicting backup must never be dropped on success'

# New release fails the health check: undo it, after which the backup applies and is dropped.
exit_code, written, dropped_calls = call_main([False, True], [(False, 'conflict'), (True, '')])
assert exit_code == 0 and written['result'] == 'rolled_back'
assert written['stashed'] is False and dropped_calls == [(BACKUP_OID, True)]

print('TẤT CẢ PASS: updater stash an toàn khi khôi phục xung đột và rollback')
