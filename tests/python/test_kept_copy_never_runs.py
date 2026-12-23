"""Words kept aside after a clash never become a second loop, assistant, workflow, skill or reminder.

    python tests/run.py kept_copy_never_runs
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-keptcopy-')).resolve()
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
os.environ['BRAINS_DIR'] = str(scratch / 'brains')
(scratch / 'state').mkdir()
brain = scratch / 'brains' / 'shop'
brain.mkdir(parents=True)

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from routes import notes_share  # noqa: E402

main.app.router.on_startup.clear()
client = TestClient(main.app, base_url='http://127.0.0.1', client=('127.0.0.1', 5000), headers={'X-Requested-With': 'naota', 'Origin': 'http://127.0.0.1'})
failed = []


def check(name, passed, seen=''):
    print(('ok   ' if passed else 'FAIL ') + name, '' if passed else str(seen)[:400])
    if not passed:
        failed.append(name)


FILES = {
    'Naota/loops/bao-cao.md': '---\nname: Báo cáo\nenabled: true\nmode: full\ninterval_min: 60\n---\nGửi báo cáo cho khách\n',
    'agents/viet-bai.md': '---\nname: Viết bài\ndescription: Viết bài\n---\nBạn viết bài.\n',
    'workflows/ra-bai.md': '---\nname: Ra bài\ndescription: Ra bài\nsteps:\n  - agent: viet-bai\n    task: viết\n---\n',
    'skills/chot-don/SKILL.md': '---\nname: chot-don\ndescription: Chốt đơn\n---\nCách chốt.\n',
}
for rel, text in FILES.items():
    (brain / rel).parent.mkdir(parents=True, exist_ok=True)
    (brain / rel).write_text(text, encoding='utf-8')


def everything():
    where = {'brain': str(brain)}
    return {
        'loops': sorted(loop['slug'] for loop in main.loop_feature.list_loops(str(brain))),
        'due': sum(1 for loop in main.loop_feature.list_loops(str(brain)) if loop['enabled']),
        'agents': sorted(str(row.get('slug')) for row in client.get('/agents', params=where).json().get('agents', [])),
        'workflows': sorted(str(row.get('slug')) for row in client.get('/workflows', params=where).json().get('workflows', [])),
        'skills': sorted(str(row.get('slug') or row.get('name')) for row in client.get('/skills', params=where).json().get('skills', []) if 'chot' in str(row)),
        'reminders': client.get('/reminders', params=where).json(),
    }


CEILING = Path(notes_share._host().safe_path(str(brain), ''))


def write(rel, text, **extra):
    # The dashboard names a file from the top of the folders it may open, not from the brain.
    rel = (brain / rel).relative_to(CEILING).as_posix()
    answer = client.post('/files/write', data={'brain': str(brain), 'path': rel, 'content': text, **extra})
    return answer.status_code, answer.json()


before = everything()
check('the four files are listed at first', before['loops'] == ['bao-cao'] and all(before[k] for k in ('agents', 'workflows', 'skills')), before)
kept = {}
for rel, text in FILES.items():
    code, answer = write(rel, text + 'chữ của tôi\n', aside='new')
    kept[rel] = answer.get('kept') or ''
    path = brain / kept[rel]
    check(f'{rel}: the words are kept', code == 200 and kept[rel] and path.is_file() and path.read_text(encoding='utf-8').endswith('chữ của tôi\n'), (code, answer))
    check(f'{rel}: the file itself is untouched', (brain / rel).read_text(encoding='utf-8') == text)
after = everything()
check('nothing new runs or is listed', after == before, (before, after))

# Backup, brain export and the shop bot treat a copy as the file it came from.
import brain_export, chatbot_grounding, git_brain  # noqa: E401,E402

for rel, stays_home in (
    ('prod.env', True),
    ('Naota/learned/bots/a.private.json', True),
    ('memory/conversations/2026-12-23.md', True),
    ('notes/plan.md', False),
):
    copy = write(rel, 'x', aside='new')[1].get('kept') or ''
    check(f'{rel}: its copy is {"not " if stays_home else ""}backed up', copy and git_brain._backup_skip('Brain/' + copy) is stays_home, copy)
    check(f'{rel}: a brain file treats both the same', copy and brain_export.kept_out(copy) == brain_export.kept_out(rel), copy)
check('a shop bot never reads kept copies', 'ban-cat-rieng' in chatbot_grounding.BO_QUA)
check('nor does learning commit them', 'ban-cat-rieng/' in git_brain._GITIGNORE)

first = kept['agents/viet-bai.md']
code, answer = write('agents/viet-bai.md', 'thêm nữa', aside=first)
check('the same copy can be written again', answer.get('kept') == first and (brain / first).read_text(encoding='utf-8') == 'thêm nữa', answer)
second = write('agents/viet-bai.md', 'x', aside='new')[1].get('kept')
check('a second copy never replaces the first', second and second != first and (brain / first).read_text(encoding='utf-8') == 'thêm nữa', second)
for other in ('agents/viet-bai.md', '../../ngoai.txt', 'ban-cat-rieng/../agents/viet-bai.md', 'ban-cat-rieng/khong-co.txt'):
    code, answer = write('agents/viet-bai.md', 'đè', aside=other)
    check(f'only a kept copy can be named ({other})', code == 404 and (brain / 'agents/viet-bai.md').read_text(encoding='utf-8') == FILES['agents/viet-bai.md'], (code, answer))

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
