"""The power goes out in the middle of an update: the next start puts the old release back.

Real Git, the real updater and a real kill. The updater runs in a child process that dies on the
spot (os._exit, no cleanup, as in a power cut) at a chosen step; then the recovery is run exactly
the way start-naota.vbs runs it: `python .naota-update/updater.py --resume`, a copy that must work
even when every .py file of server/ is broken.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _paths import ROOT

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
TOOLS = ('updater.py', 'update_recovery.py', 'update_state.py', 'winproc.py', 'config.py', 'kept.py')
FAILED = []

# Runs the updater of the install given in argv; dies at the step named in argv.
DRIVER = r'''
import os, sys, time
from pathlib import Path
from types import SimpleNamespace
box, release, step = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
sys.path.insert(0, str(box / 'server'))
import updater
updater.LOCK_WAIT_S = 0.2
updater.update_recovery.git_running = lambda: False
updater.release_source = lambda: (release, 'main')
updater.service_mode = lambda *a: 'nohup'
updater.stop_server = lambda *a: None
updater.start_server = lambda *a: None
updater.mark_server_logs = lambda: None
updater.record_startup_failure = lambda *a: 'boom'
updater.poll_health = lambda *a: step == 'none'
updater.time.sleep = lambda s: None
real = updater.run
def die():
    if step == 'alive':
        print('ready', flush=True)
        sys.stdin.read()
    os._exit(9)
def run(cmd):
    if cmd[:2] == ['git', 'merge'] and step in ('merge', 'alive'):
        (box / 'server/app.py').write_text('half')
        (box / 'server/extra.py').write_text('added by')
        (box / '.git/index.lock').write_text('')
        die()
    if cmd[:3] == ['git', 'reset', '--hard'] and step == 'rollback':
        (box / 'server/app.py').write_text('half')
        (box / '.git/index.lock').write_text('')
        die()
    if 'pip' in cmd:
        if step == 'rollback-pip' and (box / 'VERSION').read_text().strip() == '1.0.0':
            die()
        return SimpleNamespace(returncode=0)
    return real(cmd)
updater.run = run
sys.argv = ['updater.py', '--old-sha', updater._head_hien_tai(), '--old-version', '1.0.0',
            '--target', '2.0.0', '--port', '7999']
sys.exit(updater.main())
'''


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


def git(repo, *args):
    done = subprocess.run(
        ['git', *map(str, args)], cwd=repo, capture_output=True, text=True, creationflags=NO_WINDOW
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def identity(repo):
    for key, value in (
        ('user.name', 'Naota Test'),
        ('user.email', 'naota-test@example.invalid'),
        ('core.autocrlf', 'false'),
    ):
        git(repo, 'config', key, value)


def commit(repo, files, message):
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding='utf-8', newline='\n')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', message)
    return git(repo, 'rev-parse', 'HEAD')


def read(repo, rel):
    path = repo / rel
    return path.read_text(encoding='utf-8') if path.exists() else None


def state_of(box):
    return json.loads(read(box, 'server/update_state.json') or '{}')


def no_state_dir():
    return {k: v for k, v in os.environ.items() if k != 'NAOTA_STATE_DIR'}


def drive(box, release, step):
    return subprocess.run(
        [sys.executable, '-c', DRIVER, str(box), release.as_uri(), step],
        env=no_state_dir(), capture_output=True, text=True, creationflags=NO_WINDOW,
    )  # fmt: skip


def resume(box):
    """What start-naota.vbs does. The lock is made old, as it is after a reboot, and the process
    list is stubbed, because other tests of this machine may be running git."""
    for lock in (box / '.git').rglob('*.lock'):
        os.utime(lock, (1_700_000_000, 1_700_000_000))
    guard = box / '.naota-update' / 'update_recovery.py'
    if guard.exists():
        with open(guard, 'a', encoding='utf-8') as sink:
            sink.write('\ngit_running = lambda: False\n')
    return subprocess.run(
        [sys.executable, str(box / '.naota-update' / 'updater.py'), '--resume'],
        cwd=box, env=no_state_dir(), capture_output=True, text=True, creationflags=NO_WINDOW,
    )  # fmt: skip


def is_whole(label, box, old_sha):
    check(f'{label}: on the old commit', git(box, 'rev-parse', 'HEAD') == old_sha)
    check(f'{label}: the old code', read(box, 'server/app.py') == 'old\n', read(box, 'server/app.py'))
    check(f'{label}: my edit is back', read(box, 'config.txt') == 'my edit\n', read(box, 'config.txt'))
    check(f'{label}: the .env is untouched', read(box, '.env') == 'SECRET=keep-me\n')
    check(f'{label}: my note is untouched', read(box, 'note.txt') == 'mine\n')
    check(f'{label}: no half-written new file', read(box, 'server/extra.py') is None)
    check(f'{label}: no lock left', not (box / '.git/index.lock').exists())
    check(f'{label}: the note is gone', not (box / '.naota-update').exists())


with tempfile.TemporaryDirectory(prefix='naota-power-', ignore_cleanup_errors=True) as folder:
    scratch = Path(folder)
    release = scratch / 'release'
    (release / 'server').mkdir(parents=True)
    git(release, 'init', '-q', '-b', 'main')
    identity(release)
    for name in TOOLS:
        shutil.copy2(ROOT / 'server' / name, release / 'server' / name)
    ignored = '.env\n__pycache__/\n/.naota-update/\nserver/update*.json\nserver/*.log\n'
    one = {'.gitignore': ignored, 'VERSION': '1.0.0\n', 'server/app.py': 'old\n'}
    old = commit(release, {**one, 'config.txt': 'base\n', 'requirements.txt': ''}, 'release 1')

    def install(name):
        box = scratch / name
        git(scratch, 'clone', '-q', release.as_uri(), box)
        identity(box)
        for rel, text in (('config.txt', 'my edit\n'), ('.env', 'SECRET=keep-me\n'), ('note.txt', 'mine\n')):
            (box / rel).write_text(text, encoding='utf-8', newline='\n')
        return box

    steps = ('merge', 'rollback', 'rollback-pip')
    boxes = {name: install(name) for name in (*steps, 'alive', 'moved', 'none', 'again')}
    # The new release cannot even be imported: nothing of it may be needed on the way back.
    broken = {f'server/{name}': 'this is not python\n' for name in TOOLS}
    new = commit(
        release,
        {**broken, 'VERSION': '2.0.0\n', 'server/app.py': 'new\n', 'server/extra.py': 'added by 2\n'},
        'release 2',
    )

    for step in steps:
        box = boxes[step]
        died = drive(box, release, step)
        check(f'{step}: the updater was cut short', died.returncode == 9, died.stdout + died.stderr)
        done = resume(box)
        check(f'{step}: resumed', done.returncode == 0, done.stdout + done.stderr)
        is_whole(step, box, old)
        state = state_of(box)
        if step == 'merge':
            check('merge: the Update button is free again', state.get('phase') == 'idle', state)
        else:
            check(f'{step}: reported as rolled back', state.get('result') == 'rolled_back', state)
            check(f'{step}: the cause is kept', 'boom' in (state.get('error') or ''), state)

    # ----- cut short twice: the second start carries on -----
    box = boxes['again']
    drive(box, release, 'rollback')
    with open(box / '.naota-update/note.jsonl', 'ab') as sink:
        sink.write(b'{"stage": "mer')  # the power went while the note itself was written
    (box / 'server/app.py').write_text('half again')
    resume(box)
    is_whole('cut short twice', box, old)

    # ----- the updater is alive: whoever starts the server meanwhile keeps out -----
    box = boxes['alive']
    live = subprocess.Popen(
        [sys.executable, '-c', DRIVER, str(box), release.as_uri(), 'alive'],
        env=no_state_dir(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        creationflags=NO_WINDOW,
    )  # fmt: skip
    while 'ready' not in (line := live.stdout.readline()) and line:
        pass
    resume(box)
    check('live updater: its half-written tree is left to it', read(box, 'server/app.py') == 'half')
    check('live updater: its lock too', (box / '.git/index.lock').exists())
    live.communicate('')
    resume(box)
    is_whole('after it died', box, old)

    # ----- the owner went to another commit by hand since: hands off -----
    box = boxes['moved']
    drive(box, release, 'rollback')
    (box / '.git/index.lock').unlink()
    git(box, 'reset', '-q', '--hard', old)
    mine = commit(box, {'mine.txt': 'my own commit\n'}, 'mine')
    resume(box)
    check('moved on: my commit is in place', git(box, 'rev-parse', 'HEAD') == mine)
    check('moved on: the note is gone', not (box / '.naota-update').exists())

    # ----- an update that ends normally leaves nothing behind -----
    box = boxes['none']
    done = drive(box, release, 'none')
    check('normal update: success', state_of(box).get('result') == 'success', done.stdout + done.stderr)
    check('normal update: on the new commit', git(box, 'rev-parse', 'HEAD') == new)
    check('normal update: no note left', not (box / '.naota-update').exists())

# ----- start-naota.vbs runs the recovery hidden, after the stop step and before the server -----
vbs = (ROOT / 'start-naota.vbs').read_text(encoding='ascii')
main = vbs[vbs.index('Sub Main()') : vbs.index('End Sub')]
places = [main.find(part) for part in ('stop-naota.bat', '--resume', 'fso.DeleteFile marker', 'server\\main.py')]
check('start-naota.vbs: stop, resume, marker, server', -1 not in places and places == sorted(places), places)
check('start-naota.vbs: waits for the recovery', '--resume >> server\\stop-last.log 2>&1", True' in main)

sys.path.insert(0, str(ROOT / 'server'))
import update_recovery  # noqa: E402

# ----- a git that really runs is seen -----
with subprocess.Popen(
    ['git', 'cat-file', '--batch'], cwd=ROOT, stdin=subprocess.PIPE, creationflags=NO_WINDOW
) as live_git:
    check('a running git is noticed', update_recovery.git_running() is True, update_recovery.git_running())
    live_git.stdin.close()

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: a power cut during an update never keeps Naota from starting')
