"""Sharing a team through the HTTP routes, on the real app and with no model attached:
GET /teams/{id}/export produces a zip, POST /teams/import brings it into another brain.

Run it alone with: python tests/run.py team_share_routes
"""

import _paths  # noqa: F401  (puts server/ on sys.path; must precede tempfile)
import io
import json
import os
import tempfile
import zipfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-share-')
SOURCE = Path(tempfile.mkdtemp(prefix='naota-team-share-src-'))
TARGET = Path(tempfile.mkdtemp(prefix='naota-team-share-dst-'))

# The brain we export from: two partners, Lan with a model pin and a key that export has to
# remove, and the skill Lan lists.
SOURCE_FILES = {
    'skills/viet-email/SKILL.md': '---\nname: viet-email\ngroup: Marketing\n---\nViết email.\n',
    'agents/lan.md': (
        '---\nname: Lan\nrole: Marketing\nmodel: claude-opus\nskills:\n- viet-email\n---\n'
        'Key sk-ant-api03-SECRETSECRETSECRET.\n'
    ),
    'agents/minh.md': '---\nname: Minh\nrole: Sales\n---\nBạn là Minh.\n',
}
# The brain we import into already has a Minh of its own, and import must not touch it.
TARGET_FILES = {'agents/minh.md': '---\nname: Minh của tôi\n---\nGiữ nguyên.\n'}

for root, files in ((SOURCE, SOURCE_FILES), (TARGET, TARGET_FILES)):
    for relative, content in files.items():
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding='utf-8')

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

TEAM_NAME = 'Team Marketing'
failed_labels = []


def report(label, passed, context=''):
    """One ok/FAIL line; a failing line also shows `context` (usually the response text)."""
    tail = f'  {context}' if context and not passed else ''
    print(f'{"ok  " if passed else "FAIL"} {label}{tail}')
    if not passed:
        failed_labels.append(label)


def post_import(files, preview=False):
    form = {'brain': str(TARGET)}
    if preview:
        form['preview'] = '1'
    return client.post('/teams/import', data=form, files=files)


# A team job must never really start while this runs.
main._TEAM_API.deps.spawn = lambda _job: None
client = TestClient(main.app, base_url='http://127.0.0.1:8080')

new_team = {
    'name': TEAM_NAME,
    'description': 'Chạy quảng cáo',
    'members': ['lan', 'minh'],
    'leader_slug': 'lan',
}
created = client.post(f'/teams?brain={SOURCE}', json=new_team)
report('team created', created.status_code == 200, created.text[:200])
team_id = created.json()['team']['team_id']

# -- export ---------------------------------------------------------------------------------
exported = client.get(f'/teams/{team_id}/export?brain={SOURCE}')
report(
    'export answers a zip',
    exported.status_code == 200 and exported.headers['content-type'] == 'application/zip',
    exported.text[:200],
)
archive = zipfile.ZipFile(io.BytesIO(exported.content))
manifest = json.loads(archive.read('naota-team.json'))
report(
    'manifest names members and leader',
    sorted(manifest['members']) == ['lan', 'minh']
    and manifest['leader'] == 'lan'
    and manifest['name'] == TEAM_NAME,
)
exported_lan = archive.read('agents/lan.md').decode()
report('partner file cleaned', 'model:' not in exported_lan and 'SECRETSECRET' not in exported_lan)
report('member skill included', 'skills/viet-email/SKILL.md' in archive.namelist())
missing_team = client.get(f'/teams/nope/export?brain={SOURCE}')
report('unknown team refused', missing_team.status_code == 404)

# -- import -----------------------------------------------------------------------------------
team_zip = {'file': ('team.naota.zip', exported.content, 'application/zip')}
preview = post_import(team_zip, preview=True)
report(
    'preview lists the team',
    preview.status_code == 200 and sorted(preview.json().get('members') or []) == ['lan', 'minh'],
    preview.text[:200],
)
report('preview writes nothing', not (TARGET / 'agents' / 'lan.md').exists())

imported = post_import(team_zip)
result = imported.json()
report(
    'import builds the team',
    imported.status_code == 200 and result.get('ok') and result['team']['name'] == TEAM_NAME,
    imported.text[:300],
)
own_minh = TARGET / 'agents' / 'minh.md'
report(
    'new partner imported, existing kept',
    'agent:lan' in result['imported']
    and 'agent:minh' in result['kept']
    and 'Minh của tôi' in own_minh.read_text(encoding='utf-8'),
)
report('skill imported', (TARGET / 'skills' / 'viet-email' / 'SKILL.md').is_file())
target_teams = client.get(f'/teams?brain={TARGET}').json().get('teams', [])
report('team listed in the new brain', any(team['name'] == TEAM_NAME for team in target_teams))
not_a_zip = post_import({'file': ('x.zip', b'not a zip', 'application/zip')})
report('a non-team file is refused', not_a_zip.status_code == 400)

print()
print('FAIL' if failed_labels else 'PASS', f'({len(failed_labels)} failed)')
raise SystemExit(1 if failed_labels else 0)
