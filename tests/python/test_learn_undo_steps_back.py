"""Undo of self-learning steps back one round at a time and leaves the owner's own work alone.

    python tests/run.py learn_undo_steps_back
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, subprocess, sys, tempfile  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-learnundo-')
import git_brain  # noqa: E402

failed = []


def check(name, passed):
    print(("ok   " if passed else "FAIL ") + name)
    if not passed:
        failed.append(name)

root = Path(tempfile.mkdtemp(prefix='naota-learnundo-brain-'))


def git(*args):
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8')


def note(name, text):
    (root / name).write_text(text, encoding='utf-8')


git('init', '-q')
git('config', 'user.email', 'a@b.c')
git('config', 'user.name', 'a')
note('chung.md', '0\n')
git('add', '-A')
git('commit', '-qm', 'start')
for number in (1, 2):
    note(f'hoc-{number}.md', f'{number}\n')
    git_brain.commit_paths(str(root), [f'hoc-{number}.md'], f'learn: round {number}')

note('cua-chu.md', 'the owner is still choosing\n')
git('add', 'cua-chu.md')
note('hoc-3.md', '3\n')
git_brain.commit_paths(str(root), ['hoc-3.md'], 'learn: round 3')
files = git('show', '--name-only', '--pretty=format:', 'HEAD').stdout.split()
check('a learning round commits only its own files', files == ['hoc-3.md'])
check('what the owner staged is still staged', 'cua-chu.md' in git('diff', '--cached', '--name-only').stdout)
git('commit', '-qm', 'mine')

for number in range(30):
    note('chung.md', f'{number}\n')
    git('commit', '-qam', f'by hand {number}')
check('rounds are found behind many commits by hand', len(git_brain.list_learn_commits(str(root), 5)) == 3)

for number in (3, 2, 1):
    done = git_brain.revert_last_learn(str(root))
    check(f'press {4 - number} takes back round {number}', done['ok'] and not (root / f'hoc-{number}.md').exists())
check('then there is nothing left to undo', git_brain.revert_last_learn(str(root))['ok'] is False)

note('Giá áo.md', 'x\n')
check('a Vietnamese file name comes as written', 'Giá áo.md' in git_brain.changed_paths(str(root)))
ignored = git_brain._GITIGNORE
check('sentences the owner typed stay on this machine', 'Naota/skill-routing.json' in ignored and git_brain._backup_skip('Naota/skill-routing.json'))

print("\n" + ("FAILED: " + ", ".join(failed) if failed else "All checks passed."))
sys.exit(1 if failed else 0)
