"""A new machine joining the GitHub backup receives the owner's memory, not the empty template.

Every fresh install starts with a brain holding the shipped template files (memory/MEMORY.md, the
dashboard...). The template was written later than the real memory in the repo, so "the newer one
wins" made the empty template win on every machine. Local bare repo, no network.
"""

from _paths import SERVER  # noqa: E402,F401
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import brain_seed_i18n
import git_brain

FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


if not git_brain.has_git():
    print('SKIP: no git on this machine')
    sys.exit(0)

root = Path(tempfile.mkdtemp(prefix='nt-new-machine-')).resolve()
remote = root / 'remote.git'
subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True, capture_output=True)
MEMORY = 'Brain Default/memory/MEMORY.md'
REAL = '# Memory\n- [The shop sells tea](facts/shop.md)\n'


def sync(tag):
    home = root / tag
    return git_brain.sync_brains(
        str(home / 'brains'), str(home / 'mirror'), remote.as_uri(), 'x', 'main',
        trash_dir=str(home / 'trash'),
    )


def write(tag, rel, text):
    path = root / tag / 'brains' / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


def memory(tag):
    return (root / tag / 'brains' / MEMORY).read_text(encoding='utf-8')


def copies(tag):
    return [p.name for p in (root / tag / 'brains').rglob('*.conflict-*')]


write('old', MEMORY, REAL)
check('the old machine backs up', sync('old').get('ok'))
time.sleep(1.1)

for language, template in brain_seed_i18n.HAT_GIONG['memory'].items():
    tag = f'new-{language}'
    write(tag, MEMORY, template)
    outcome = sync(tag)
    check(f'{tag}: joins the backup', outcome.get('ok'), outcome)
    check(f'{tag}: has the real memory', memory(tag) == REAL, memory(tag))
    check(f'{tag}: no copy of an empty template', copies(tag) == [], copies(tag))
    sync('old')
    check(f'{tag}: the old machine keeps its memory', memory('old') == REAL, memory('old'))

# A file the owner did write keeps the usual rule: the later one wins, the other is kept beside it.
write('mine', MEMORY, '# Memory\n- [Written on this machine](facts/me.md)\n')
check('own text: joins the backup', sync('mine').get('ok'))
check('own text: this machine keeps its later version', 'Written on this' in memory('mine'))
check('own text: the other version is kept beside it', len(copies('mine')) == 1, copies('mine'))

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: a new machine takes the real memory')
