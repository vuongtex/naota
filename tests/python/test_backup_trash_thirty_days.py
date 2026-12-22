"""A deleted brain really stays 30 days in the trash, however old its folder is.

Moving a folder keeps its modification time, and a brain nobody added a top-level file to for a
month already looks "older than 30 days" the moment it is deleted. The sync that runs right after
the deletion then emptied it from the trash for good. Local bare repo, no network.
"""

from _paths import SERVER  # noqa: E402,F401
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import git_brain

FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


if not git_brain.has_git():
    print('SKIP: no git on this machine')
    sys.exit(0)

root = Path(tempfile.mkdtemp(prefix='nt-trash30-')).resolve()
remote = root / 'remote.git'
subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True, capture_output=True)
DAY = 86400
long_ago = time.time() - 90 * DAY


def machine(tag):
    brains = root / tag / 'brains'
    brains.mkdir(parents=True)
    return brains, root / tag / 'mirror', root / tag / 'trash'


def sync(brains, mirror, trash):
    return git_brain.sync_brains(
        str(brains), str(mirror), remote.as_uri(), 'x', 'main', trash_dir=str(trash)
    )


def age(brain):
    for path in [*brain.rglob('*'), brain]:
        os.utime(path, (long_ago, long_ago))


a, a_mirror, a_trash = machine('A')
b, b_mirror, b_trash = machine('B')
(a / 'Shop').mkdir()
(a / 'Shop' / 'note.md').write_text('customers\n', encoding='utf-8')
(a / 'Keep').mkdir()
(a / 'Keep' / 'note.md').write_text('keep\n', encoding='utf-8')
age(a / 'Shop')
check('A syncs', sync(a, a_mirror, a_trash).get('ok'))
check('B receives the brain', sync(b, b_mirror, b_trash).get('ok') and (b / 'Shop').is_dir())
age(b / 'Shop')

git_brain.move_to_trash(str(a / 'Shop'), str(a_trash), 'Shop')
git_brain.write_tombstone(str(a), 'Shop')
for round_no in (1, 2):
    check(f'A: sync {round_no} after the deletion is fine', sync(a, a_mirror, a_trash).get('ok'))
    check(f'B: sync {round_no} is fine', sync(b, b_mirror, b_trash).get('ok'))
for tag, brains, trash in (('A', a, a_trash), ('B', b, b_trash)):
    kept = [p.read_text(encoding='utf-8') for p in trash.glob('Shop__*/note.md')]
    check(f'{tag}: the brain is gone from the list', not (brains / 'Shop').exists())
    check(f'{tag}: its files are still in the trash', kept == ['customers\n'], kept)

# After 30 days the trash does empty itself.
entry = next(a_trash.glob('Shop__*'), None)
if entry:
    stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() - 31 * DAY))
    entry = entry.rename(a_trash / f'Shop__{stamp}')
    os.utime(entry, (long_ago, long_ago))
    git_brain.gc_trash(str(a_trash), 30)
    check('after 30 days it is cleared', not entry.exists())

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: a deleted brain keeps its 30 days in the trash')
