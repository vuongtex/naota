"""The assistant form does not wipe a file whose header it cannot read.

    python tests/run.py assistant_save_keeps_header
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401
from pathlib import Path

base = Path(tempfile.mkdtemp(prefix='naota-agenthead-'))
os.environ.update(NAOTA_STATE_DIR=str(base / 'state'), BRAINS_DIR=str(base / 'brains'))
agents = base / 'brains' / 'shop' / 'agents'
agents.mkdir(parents=True)
(base / 'state').mkdir()

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


web = TestClient(main.app, base_url='http://localhost')
BROKEN = '---\nname: Lan\nrole: "bán hàng\nassets:\n  files:\n  - path: a.pdf\n---\nTrả lời ngắn.\n'
FINE = '---\nname: Hồng\nrole: kho\nghi_chu_rieng: giữ\n---\nx\n'
(agents / 'lan.md').write_text(BROKEN, encoding='utf-8')
(agents / 'hong.md').write_text(FINE, encoding='utf-8')


def save(slug, name):
    return web.post('/agents', data={'brain': str(agents.parent), 'slug': slug, 'name': name, 'prompt': 'mới'})


answer = save('lan', 'Lan')
check('a broken header is refused', answer.status_code >= 400 and answer.json()['ok'] is False)
check('and the file is as it was', (agents / 'lan.md').read_text(encoding='utf-8') == BROKEN)
answer = save('hong', 'Hồng 2')
kept = (agents / 'hong.md').read_text(encoding='utf-8')
check('a good one is saved with its own fields', answer.json().get('ok') is True and 'ghi_chu_rieng: giữ' in kept)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
