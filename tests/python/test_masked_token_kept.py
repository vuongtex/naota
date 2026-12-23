"""Saving a channel card with its token still masked keeps the real token.

    python tests/run.py masked_token_kept
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, sys, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-masked-')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


web = TestClient(main.app, base_url='http://localhost')
REAL = '123456:real-token-9999'


def save(section, **patch):
    return web.post('/settings', data={'section': section, 'data': json.dumps(patch)})


for section in ('telegram', 'zalo_bot'):
    save(section, token=REAL)
    stored = main.cfgmod.read_settings()[section]['token']
    check(f'{section}: a new token is saved', stored == REAL)
    shown = web.get('/settings').json()[section]['token']
    check(f'{section}: the page only sees it masked', bool(shown) and REAL not in shown)
    save(section, token=shown, enabled=False)
    check(f'{section}: sending the mask back changes nothing', main.cfgmod.read_settings()[section]['token'] == REAL)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
