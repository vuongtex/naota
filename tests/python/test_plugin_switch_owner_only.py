"""Turning a plugin on takes the owner's own sign-in, the same as installing one.

    python tests/run.py plugin_switch_owner_only      (no network, own state folder)

1. An API token may list plugins and turn one off or remove it, never turn one on or bring a
   removed one back.
2. The owner's browser session does all of it, as before.
3. An install with no password yet has no session to ask for, so its owner is not locked out.
"""

import _paths  # noqa: F401
import os, sys, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-plugin-switch-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
os.environ['NAOTA_REQUIRE_LOGIN'] = '0'
for unset in ('NAOTA_ADMIN_PASSWORD', 'NAOTA_ENABLE_USER_PLUGINS'):
    os.environ.pop(unset, None)

from fastapi.testclient import TestClient  # noqa: E402
import account_wiring  # noqa: E402
import config  # noqa: E402
import main  # noqa: E402
import plugins_host  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


main.rebuild_naota_index = lambda *a, **k: {}
SLUG = 'demo-switch'
folder = plugins_host.global_plugins_dir() / SLUG
folder.mkdir(parents=True)
(folder / 'plugin.py').write_text('def register(ctx):\n    pass\n', encoding='utf-8')
(folder / 'plugin.yaml').write_text(
    f'name: Demo\nslug: {SLUG}\nversion: 1.0.0\ndescription: d\nenabled: false\n', encoding='utf-8'
)


def is_on():
    return 'enabled: true' in (folder / 'plugin.yaml').read_text(encoding='utf-8')


def client():
    return TestClient(main.app, base_url='http://127.0.0.1:7777', client=('127.0.0.1', 50000))


def switch(caller, on, **kw):
    return caller.post('/plugins/toggle', data={'slug': SLUG, 'enabled': '1' if on else '0'}, **kw)


def remove(caller, gone, **kw):
    data = {'slug': SLUG, 'removed': '1' if gone else '0'}
    return caller.post('/plugins/remove', data=data, **kw)


# No password yet: every page is open and no session can exist.
expect('this install has no sign-in gate', not config.gate_active())
answer = switch(client(), True)
expect('without a password the switch works', answer.status_code == 200 and is_on(), answer.text)
switch(client(), False)

settings = config.read_settings()
digest, salt = config.hash_password('matkhau123')
settings['auth'] = {'username': 'owner', 'password_hash': digest, 'salt': salt}
config.write_settings(settings)

token = account_wiring.parts().keys.create('script', 'full')['token']
bearer = {'headers': {'authorization': f'Bearer {token}'}}
script, owner = client(), client()
owner.cookies.set('naota_session', account_wiring.parts().sessions.open('', '', True))

expect('a token lists plugins', script.get('/plugins', **bearer).status_code == 200)
answer = switch(script, True, **bearer)
expect('a token cannot turn one on', answer.status_code == 403 and not is_on(), answer.text)
expect('and the page has a sentence to show', bool(answer.json().get('error')), answer.text)

answer = switch(owner, True)
expect('the owner turns it on', answer.status_code == 200 and is_on(), answer.text)
answer = switch(script, False, **bearer)
expect('a token turns it off', answer.status_code == 200 and not is_on(), answer.text)

answer = remove(script, True, **bearer)
expect('a token removes one', answer.status_code == 200, answer.text)
answer = remove(script, False, **bearer)
expect('a token cannot bring it back', answer.status_code == 403, answer.text)
answer = remove(owner, False)
expect('the owner brings it back', answer.status_code == 200, answer.text)

if failures:
    print(f'\nFAIL - test_plugin_switch_owner_only: {failures}')
    sys.exit(1)
print('\nOK - test_plugin_switch_owner_only')
