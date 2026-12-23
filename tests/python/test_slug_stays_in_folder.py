"""Saving an assistant or a workflow never writes outside its folder, and damaged steps change nothing.

    python tests/run.py slug_stays_in_folder
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, sys, tempfile  # noqa: E401
from pathlib import Path

base = Path(tempfile.mkdtemp(prefix='naota-slug-'))
os.environ.update(NAOTA_STATE_DIR=str(base / 'state'), BRAINS_DIR=str(base / 'brains'))
brain = base / 'brains' / 'shop'
for folder in (base / 'state', brain / 'agents', brain / 'workflows'):
    folder.mkdir(parents=True)

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


web = TestClient(main.app, base_url='http://localhost')
HEADER = '---\nname: Ghi chú\nstatus: active\n---\nnội dung\n'
(brain / 'ghi-chu.md').write_text(HEADER, encoding='utf-8')


def post(url, **fields):
    return web.post(url, data={'brain': str(brain), **fields})


post('/agents', name='X', slug='../moi-1')
post('/workflows', name='X', slug='../moi-2', steps='[]')
post('/workflows/toggle', slug='../ghi-chu')
post('/capability/meta', kind='workflow', slug='../ghi-chu', pinned='1')
check('nothing appears outside the folders', sorted(p.name for p in brain.glob('*.md')) == ['ghi-chu.md'])
check('and no other note is changed', (brain / 'ghi-chu.md').read_text(encoding='utf-8') == HEADER)

steps = json.dumps([{'agent': 'lan', 'task': 'viết bài'}])
made = post('/workflows', name='Đăng bài ' + 'dài ' * 40, steps=steps).json()
check('an ordinary workflow with a long name is saved', made.get('ok') is True)
kept = brain / 'workflows' / f"{made.get('slug')}.md"
before = kept.read_text(encoding='utf-8') if kept.is_file() else ''
answer = post('/workflows', name='Đăng bài', slug=str(made.get('slug')), steps='[{"agent": "lan", ')
check('damaged steps are refused', answer.status_code == 400 and answer.json()['ok'] is False)
check('and the workflow keeps its steps', before and kept.read_text(encoding='utf-8') == before)
check('saving an assistant still works', post('/agents', name='Hồng Đào').json().get('ok') is True)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
