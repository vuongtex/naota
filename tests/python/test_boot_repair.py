"""An updater of 1.186.0 or before, cut by a power failure: the next start repairs the folder.

Those updaters leave no note, only update_state.json and git's lock. Real Git; the half-written
folder is made by hand the way git leaves it. On Windows the last part starts a half-replaced
server/main.py for real and expects the old release to be started instead.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from _paths import ROOT

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
TOOLS = ('updater.py', 'update_recovery.py', 'update_state.py', 'winproc.py', 'boot_repair.py')
OLD_MAIN = "import config\nopen('server/ran.txt', 'w').write('started')\n"
FAILED = []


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


def write(repo, rel, text):
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding='utf-8', newline='\n')


def read(repo, rel):
    return (repo / rel).read_text(encoding='utf-8') if (repo / rel).exists() else None


def commit(repo, files, message):
    for rel, text in files.items():
        write(repo, rel, text)
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', message)
    return git(repo, 'rev-parse', 'HEAD')


def run(box, script, *args):
    env = {k: v for k, v in os.environ.items() if k not in ('NAOTA_STATE_DIR', 'NAOTA_PORT')}
    return subprocess.run(
        [sys.executable, str(box / script), *args],
        cwd=box, env=env, capture_output=True, text=True, creationflags=NO_WINDOW,
    )  # fmt: skip


def note(box):
    facts = {}
    for line in (read(box, '.naota-update/note.jsonl') or '').splitlines():
        facts.update(json.loads(line))
    return facts


with tempfile.TemporaryDirectory(prefix='naota-boot-', ignore_cleanup_errors=True) as folder:
    scratch = Path(folder)
    release = scratch / 'release'
    release.mkdir()
    git(release, 'init', '-q', '-b', 'main')
    identity(release)
    ignored = '.env\n.venv/\n__pycache__/\n/.naota-update/\nserver/update*.json\nserver/*.log\nserver/ran.txt\n'
    one = {
        '.gitignore': ignored,
        'VERSION': '1.0.0\n',
        'config.txt': 'base\n',
        'requirements.txt': '',
        'server/config.py': 'OLD = 1\n',
        'server/main.py': OLD_MAIN,
        # Stands in for the real one: says that it was asked to start the server.
        'start-naota.vbs': 'Set f = CreateObject("Scripting.FileSystemObject")\n'
        'f.CreateTextFile(f.GetParentFolderName(WScript.ScriptFullName) & "\\server\\restarted.log").Close\n',
    }
    old = commit(release, one, 'release 1')

    def install(name):
        box = scratch / name
        git(scratch, 'clone', '-q', release.as_uri(), box)
        identity(box)
        write(box, 'config.txt', 'my edit\n')
        write(box, '.env', 'NAOTA_PORT=7123  # mine\n')
        return box

    names = 'merge nostash alive newlock fetching placed ran moved rollback done server'.split()
    boxes = {name: install(name) for name in names}
    two = {
        'VERSION': '2.0.0\n',
        'server/config.py': 'import boot_repair\nimport added\n',
        'server/added.py': 'NEW = 1\n',
        'server/main.py': 'import boot_repair\nraise RuntimeError\n',
    }
    for name in TOOLS:
        shutil.copy2(ROOT / 'server' / name, release / 'server' / name)
    # The repair takes its tools from this commit. Other tests may be running git meanwhile.
    with open(release / 'server/update_recovery.py', 'a', encoding='utf-8') as sink:
        sink.write('\ngit_running = lambda: False\n')
    new = commit(release, two, 'release 2')

    def cut(box, phase, *, stash=True, fetch=True, ago=3600, **state):
        """What the old updater leaves when it dies in `phase`."""
        started = datetime.datetime.now() - datetime.timedelta(seconds=ago)
        facts = {'phase': phase, 'started_at': started.isoformat(timespec='seconds'), 'old_sha': old}
        write(box, 'server/update_state.json', json.dumps({**facts, 'finished_at': None, **state}))
        if stash:
            git(box, 'stash', 'push', '-q', '-m', 'naota-auto-update')
        if fetch:
            git(box, 'fetch', '-q', release.as_uri(), 'main')
        for name in TOOLS:  # start-naota.vbs is new enough to call it
            shutil.copy2(ROOT / 'server' / name, box / 'server' / name)

    def lock(box, when=1_700_000_000):
        write(box, '.git/index.lock', '')
        os.utime(box / '.git/index.lock', (when, when))

    def repair(box):
        """As start-naota.vbs does it: from the copy in .venv, which git never deletes."""
        text = (ROOT / 'server/boot_repair.py').read_text(encoding='utf-8')
        if os.name != 'nt':  # it asks only Windows when the PC was switched on: say a minute ago
            answer = "_boot_time = lambda: time.time() - 60\n\nif __name__ == '__main__':"
            text = text.replace("if __name__ == '__main__':", answer)
        write(box, '.venv/naota_boot_repair.py', text)
        run(box, '.venv/naota_boot_repair.py')

    # ----- cut while git replaces the files -----
    box = boxes['merge']
    cut(box, 'pulling', stashed=True)
    write(box, 'server/config.py', two['server/config.py'])
    write(box, 'server/added.py', 'NEW')
    lock(box)
    repair(box)
    facts = note(box)
    check('merge: seen', facts.get('stage') == 'merging', facts)
    check('merge: the port comes from .env', facts.get('port') == '7123', facts)
    done = run(box, '.naota-update/updater.py', '--resume')
    check('merge: old code back', read(box, 'server/config.py') == 'OLD = 1\n', done.stdout + done.stderr)
    check('merge: half-written new file gone', read(box, 'server/added.py') is None)
    check('merge: my edit is back', read(box, 'config.txt') == 'my edit\n')
    check('merge: no lock, no note', not list(box.glob('.git/index.lock')) and not (box / '.naota-update').exists())
    repair(box)
    check('merge: nothing left to repair', note(box) == {})

    # ----- not certain, or nothing wrong: hands off -----
    box = boxes['nostash']  # the lock is that of the stash itself: nothing of the release is here yet
    cut(box, 'pulling', stash=False, fetch=False)
    lock(box)
    repair(box)
    check('cut before the fetch: my edit is not touched', note(box) == {} and read(box, 'config.txt') == 'my edit\n')
    box = boxes['alive']
    cut(box, 'pulling', ago=3)
    lock(box)
    repair(box)
    check('the updater may be alive: hands off', note(box) == {}, note(box))
    box = boxes['newlock']
    cut(box, 'pulling')
    lock(box, time.time() - 1)
    repair(box)
    check('a lock made since the PC was switched on is left alone', note(box) == {}, note(box))
    box = boxes['fetching']
    cut(box, 'pulling', stash=False)
    repair(box)
    check('no lock, no stash: nothing had begun', note(box) == {}, note(box))
    box = boxes['ran']
    cut(box, 'health_check', last_good_version='2.0.0')
    git(box, 'reset', '-q', '--hard', new)
    repair(box)
    check('a release that has run here is never doubted', note(box) == {}, note(box))
    box = boxes['moved']
    cut(box, 'rolling_back')
    git(box, 'reset', '-q', '--hard', new)
    commit(box, {'mine.txt': 'x\n'}, 'mine')
    repair(box)
    check('my own commits: hands off', note(box) == {}, note(box))
    box = boxes['done']
    cut(box, 'done')
    repair(box)
    check('a finished update: hands off', note(box) == {}, note(box))

    # ----- in place, never seen running: to be checked again -----
    box = boxes['placed']
    cut(box, 'health_check', last_good_version='1.0.0')
    git(box, 'reset', '-q', '--hard', new)
    git(box, 'stash', 'apply', '-q')
    repair(box)
    facts = note(box)
    check('in place: checked again', facts.get('stage') == 'merged' and facts.get('restored') is True, facts)

    # ----- cut while going back -----
    box = boxes['rollback']
    cut(box, 'rolling_back', cause='boom')
    git(box, 'reset', '-q', '--hard', new)
    # Git deletes what the old release does not have first of all, this very file included.
    (box / 'server/boot_repair.py').unlink()
    write(box, 'server/config.py', 'OLD = 1\n')
    lock(box)
    repair(box)
    check('rollback: seen', note(box).get('stage') == 'rolling_back', note(box))
    tool = box / '.naota-update/updater.py'
    text = tool.read_text(encoding='utf-8')
    fake_pip = "pip_install = lambda: None\n\n\nif __name__ == '__main__':"
    tool.write_text(text.replace("if __name__ == '__main__':", fake_pip), encoding='utf-8')
    run(box, '.naota-update/updater.py', '--resume')
    state = json.loads(read(box, 'server/update_state.json'))
    check('rollback: on the old commit', git(box, 'rev-parse', 'HEAD') == old, state)
    check('rollback: my edit is back', read(box, 'config.txt') == 'my edit\n')
    check('rollback: reported with its cause', state['result'] == 'rolled_back' and 'boom' in state['error'], state)

    # ----- the old start-naota.vbs starts an old main.py on top of new modules -----
    if os.name == 'nt':
        box = boxes['server']
        cut(box, 'pulling', stashed=True)
        write(box, 'server/config.py', two['server/config.py'])  # 'added.py' was not written yet
        lock(box)
        started = run(box, 'server/main.py')
        check('half server: old code back', read(box, 'server/config.py') == 'OLD = 1\n', started)
        check('half server: it did not run on', not (box / 'server/ran.txt').exists())
        for _ in range(50):
            if (box / 'server/restarted.log').exists():
                break
            time.sleep(0.2)
        check('half server: started afresh', (box / 'server/restarted.log').exists())

if os.name == 'nt':
    sys.path.insert(0, str(ROOT / 'server'))
    import boot_repair

    check('the logon time is known and in the past', 1_700_000_000 < boot_repair._logon_time() <= time.time())

# ----- it has to be written, and imported, before the rest -----
check('git writes boot_repair.py before config.py and main.py', sorted(['boot_repair.py', 'config.py', 'main.py'])[0] == 'boot_repair.py')
for name in ('main.py', 'config.py'):
    lines = (ROOT / 'server' / name).read_text(encoding='utf-8').splitlines()
    server_modules = {p.stem for p in (ROOT / 'server').glob('*.py')}
    imports = [x.split()[1].split(',')[0].split('.')[0] for x in lines if x.startswith(('import ', 'from '))]
    first = next(m for m in imports if m in server_modules)
    check(f'{name}: boot_repair is its first import of ours', first == 'boot_repair', first)
vbs = (ROOT / 'start-naota.vbs').read_text(encoding='ascii')
main = vbs[vbs.index('Sub Main()') : vbs.index('End Sub')]
places = [main.find(x) for x in ('stop-naota.bat', 'KeepRepairTool', 'naota_boot_repair.py >>', '--resume', 'server\\main.py')]
check('start-naota.vbs: stop, keep the copy, run it, resume, server', -1 not in places and places == sorted(places), places)
source = (ROOT / 'server/boot_repair.py').read_text(encoding='utf-8')
loaded = [x.split()[1] for x in source.splitlines() if x.lstrip().startswith(('import ', 'from '))]
check('boot_repair.py needs nothing of ours', not {m for m in loaded if (ROOT / 'server' / f'{m}.py').exists()}, loaded)

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: an old update cut half way is repaired at the next start')
