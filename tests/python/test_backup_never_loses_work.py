"""The GitHub sync never turns a mishap into a deletion, on any machine.

Two or more machines, one local bare repo, the real sync code. What is played here happens to
owners: Naota is closed while a sync is writing files, a git command is killed and leaves its lock
file, a brain's folder is empty or unreadable because a drive is not there, a note is edited while
the sync runs. After each one, every note must still exist on every machine and in the repo.
"""

from _paths import SERVER  # noqa: E402,F401
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import git_brain

FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


if not git_brain.has_git():
    print('SKIP: no git on this machine')
    sys.exit(0)

root = Path(tempfile.mkdtemp(prefix='nt-sync-safe-')).resolve()


class Fleet:
    """Machines sharing one repo, already in step with each other."""

    def __init__(self, name, *tags, files):
        self.home = root / name
        self.remote = self.home / 'remote.git'
        self.home.mkdir()
        subprocess.run(['git', 'init', '-q', '--bare', str(self.remote)], check=True)
        for tag in tags:
            (self.home / tag / 'brains').mkdir(parents=True)
        for rel, text in files.items():
            self.write(tags[0], rel, text)
        for tag in (*tags, tags[0]):
            assert self.sync(tag).get('ok')

    def write(self, tag, rel, text):
        path = self.home / tag / 'brains' / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='\n')

    def read(self, tag, rel):
        path = self.home / tag / 'brains' / rel
        return path.read_text(encoding='utf-8') if path.is_file() else None

    def notes(self, tag):
        base = self.home / tag / 'brains'
        return {
            str(p.relative_to(base)).replace('\\', '/'): p.read_text(encoding='utf-8')
            for p in base.rglob('*.md')
        }

    def sync(self, tag):
        home = self.home / tag
        return git_brain.sync_brains(
            str(home / 'brains'), str(home / 'mirror'), self.remote.as_uri(), 'x', 'main',
            trash_dir=str(home / 'trash'),
        )

    def in_repo(self):
        listed = subprocess.run(
            ['git', '-C', str(self.remote), 'ls-tree', '-r', '--name-only', 'main'],
            capture_output=True, text=True, encoding='utf-8',
        )
        return listed.stdout.split('\n')


def alone():
    """The per-commit times decide who wins; keep machines a second apart."""
    time.sleep(1.1)


START = {'Shop/a.md': 'a\n', 'Shop/b.md': 'b\n', 'Life/c.md': 'c\n'}

# ----- Naota is closed while a sync is putting files on this machine -----
fleet = Fleet('closed', 'A', 'B', files=START)
fleet.write('A', 'Shop/new1.md', 'new one\n')
fleet.write('A', 'Shop/new2.md', 'new two\n')
assert fleet.sync('A').get('ok')


class Closed(BaseException):
    """Stands for the process being killed: no handler of the sync gets to run."""


def killed(*_args, **_kw):
    raise Closed()


with patch.object(git_brain, '_apply_back', killed):
    try:
        fleet.sync('B')
    except Closed:
        pass
check('closed mid-sync: next sync on B is fine', fleet.sync('B').get('ok'))
check('closed mid-sync: B gets the new notes', fleet.read('B', 'Shop/new1.md') == 'new one\n')
check('closed mid-sync: still in the repo', 'Shop/new2.md' in fleet.in_repo(), fleet.in_repo())
fleet.sync('A')
check('closed mid-sync: A keeps them', fleet.read('A', 'Shop/new2.md') == 'new two\n')

# ----- killed in the middle of a conflicted merge -----
fleet = Fleet('mid-merge', 'A', 'B', files=START)
fleet.write('A', 'Shop/a.md', 'a from A\n')
fleet.write('A', 'Shop/only-a.md', 'only on A\n')
assert fleet.sync('A').get('ok')
alone()
fleet.write('B', 'Shop/a.md', 'a from B, longer\n')
with patch.object(git_brain, '_settle_conflict', killed):
    try:
        fleet.sync('B')
    except Closed:
        pass
check('killed mid-merge: next sync on B is fine', fleet.sync('B').get('ok'))
everything = '\n'.join(fleet.notes('B').values())
check('killed mid-merge: no conflict marks in notes', '<<<<<<<' not in everything, everything)
check('killed mid-merge: both edits kept', 'a from A' in everything and 'a from B' in everything)
check('killed mid-merge: the other note arrives', fleet.read('B', 'Shop/only-a.md') == 'only on A\n')
check('killed mid-merge: and stays in the repo', 'Shop/only-a.md' in fleet.in_repo())

# ----- a lock file left by a killed git: never "synced" when nothing was saved -----
fleet = Fleet('locked', 'A', files=START)
lock = fleet.home / 'A' / 'mirror' / '.git' / 'index.lock'
lock.write_text('')
fleet.write('A', 'Shop/after.md', 'after the lock\n')
fresh = fleet.sync('A')
check('fresh lock: not reported as synced', not fresh.get('ok'), fresh)
old = time.time() - 3600
os.utime(lock, (old, old))
later = fleet.sync('A')
check('old lock: the sync works again by itself', later.get('ok'), later)
check('old lock: the note is in the repo', 'Shop/after.md' in fleet.in_repo())

# ----- a brain's folder is there but empty (its drive did not come back) -----
fleet = Fleet('empty', 'A', 'B', files=START)
for note in (fleet.home / 'B' / 'brains' / 'Shop').rglob('*.md'):
    note.unlink()
outcome = fleet.sync('B')
check('empty brain: sync is fine', outcome.get('ok'), outcome)
check('empty brain: B gets its notes back', fleet.read('B', 'Shop/a.md') == 'a\n')
fleet.sync('A')
check('empty brain: A keeps its notes', fleet.read('A', 'Shop/a.md') == 'a\n')
check('empty brain: the repo keeps them', 'Shop/a.md' in fleet.in_repo())
# Deleting single notes still travels as before.
(fleet.home / 'B' / 'brains' / 'Shop' / 'b.md').unlink()
fleet.sync('B')
fleet.sync('A')
check('a normal deletion still reaches the other machine', fleet.read('A', 'Shop/b.md') is None)

# ----- a folder that cannot be read right now -----
fleet = Fleet('unreadable', 'A', 'B', files={**START, 'Shop/deep/d.md': 'd\n'})
real_scandir = os.scandir


def scandir(path='.'):
    if str(path).replace('\\', '/').endswith('B/brains/Shop/deep'):
        raise PermissionError(13, 'Permission denied', str(path))
    return real_scandir(path)


with patch.object(os, 'scandir', scandir):
    fleet.sync('B')
fleet.sync('A')
check('unreadable folder: A keeps the note', fleet.read('A', 'Shop/deep/d.md') == 'd\n')
check('unreadable folder: the repo keeps it', 'Shop/deep/d.md' in fleet.in_repo())

# ----- a note edited here while the sync brings a newer copy of it -----
fleet = Fleet('edited', 'A', 'B', files=START)
fleet.write('A', 'Shop/a.md', 'edited on A\n')
assert fleet.sync('A').get('ok')
real_apply = git_brain._apply_back


def edit_then_apply(*args, **kwargs):
    fleet.write('B', 'Shop/a.md', 'typed on B!\n')  # same length as A's text, on purpose
    return real_apply(*args, **kwargs)


with patch.object(git_brain, '_apply_back', edit_then_apply):
    first = fleet.sync('B')
check('edited meanwhile: what was typed on B stays', fleet.read('B', 'Shop/a.md') == 'typed on B!\n')
alone()
for tag in ('B', 'A', 'B'):
    check(f'edited meanwhile: next sync on {tag} is fine', fleet.sync(tag).get('ok'))
for tag in ('A', 'B'):
    texts = list(fleet.notes(tag).values())
    check(f'edited meanwhile: {tag} has the text typed on B', 'typed on B!\n' in texts, texts)
    check(f'edited meanwhile: {tag} still has the text from A', 'edited on A\n' in texts, texts)

# ----- a change on this machine that keeps an old date (restored from a zip, copied back) -----
fleet = Fleet('old-date', 'A', 'B', files=START)
fleet.write('A', 'Shop/a.md', 'A\n')  # same size as before
os.utime(fleet.home / 'A' / 'brains' / 'Shop' / 'a.md', (old, old))
fleet.sync('A')
fleet.sync('B')
check('old-dated change: reaches the other machine', fleet.read('B', 'Shop/a.md') == 'A\n')

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: no mishap during a sync deletes anything')
