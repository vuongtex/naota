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

# The owner stages a file by hand and leaves it there while pressing Undo.
note('luat.md', 'một\nhai\nba\n')
git('add', 'luat.md')
git('commit', '-qm', 'mine')
note('luat.md', 'một\nhai\nba\nbốn\n')
note('Bài học.md', 'x\n')
git_brain.commit_paths(str(root), ['luat.md', 'Bài học.md'], 'learn: round 4')
(root / 'hoc-cu.md').write_text('x\n', encoding='utf-8')
git('add', 'hoc-cu.md')
git('commit', '-qm', 'mine 2')
(root / 'hoc-cu.md').unlink()
git('add', '-A', 'hoc-cu.md')
git('commit', '-qm', 'learn: round 5 removes a page')
note('dang-chon.md', 'staged\n')
git('add', 'dang-chon.md')
note('dang-chon.md', 'staged, then edited\n')
before = git('diff', '--cached').stdout
first = git_brain.revert_last_learn(str(root))
check('Undo works beside a staged file', first['ok'] and (root / 'hoc-cu.md').is_file())
second = git_brain.revert_last_learn(str(root))
check('and steps back once more', second['ok'] and not (root / 'Bài học.md').exists() and (root / 'luat.md').read_text(encoding='utf-8') == 'một\nhai\nba\n')
check('the staged file is staged as it was', git('diff', '--cached').stdout == before)
check('and its later edit is still there', (root / 'dang-chon.md').read_text(encoding='utf-8') == 'staged, then edited\n')
check('the undo commit holds only that round', sorted(git('-c', 'core.quotepath=false', 'show', '--name-only', '--pretty=format:', 'HEAD').stdout.split('\n'))[1:] == ['Bài học.md', 'luat.md'])
note('luat.md', 'một\nhai\nba\nnăm\n')
git_brain.commit_paths(str(root), ['luat.md'], 'learn: round 6')
note('luat.md', 'khác\n')
git('commit', '-qm', 'mine 3', '--', 'luat.md')
head = git('rev-parse', 'HEAD').stdout
stuck = git_brain.revert_last_learn(str(root))
check('a round that later edits cover is refused in plain words', stuck['ok'] is False and 'lùi' in stuck['error'] + stuck['error'].replace('undone', 'lùi'))
check('and changes nothing', git('rev-parse', 'HEAD').stdout == head and git('diff', '--cached').stdout == before)
git('commit', '-qam', 'mine 4')

# The owner renames a page Naota has just learned and has not committed that yet.
note('trang học.md', 'x\n')
git_brain.commit_paths(str(root), ['trang học.md'], 'learn: round 7')
git('mv', 'trang học.md', 'tên mới.md')
staged = git('diff', '--cached', '--name-status').stdout
held = git_brain.revert_last_learn(str(root))
check('Undo stops at a learned page being renamed', held['ok'] is False and 'trang học.md' in held['error'])
check('the old file does not come back and the rename stays staged', not (root / 'trang học.md').exists() and git('diff', '--cached', '--name-status').stdout == staged)
git('commit', '-qm', 'mine 5')

note('Giá áo.md', 'x\n')
check('a Vietnamese file name comes as written', 'Giá áo.md' in git_brain.changed_paths(str(root)))
ignored = git_brain._GITIGNORE
check('sentences the owner typed stay on this machine', 'Naota/skill-routing.json' in ignored and git_brain._backup_skip('Naota/skill-routing.json'))

print("\n" + ("FAILED: " + ", ".join(failed) if failed else "All checks passed."))
sys.exit(1 if failed else 0)
