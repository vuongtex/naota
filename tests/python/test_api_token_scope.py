"""An API token reaches what its scope names; a scope nobody knows reaches nothing.

    python tests/run.py api_token_scope      (no network, own state folder)

1. Asking for an unknown scope is refused with a sentence, and no token is made. No scope means full,
   as documented.
2. A stored token whose scope this version does not know (a newer version wrote it, or a typo in the
   file) opens no page.
3. A stored token with no scope field at all, from before scopes existed, still works as full.
4. Using, making and revoking tokens at the same moment loses none and brings none back.
"""

import _paths  # noqa: F401
import json, os, sys, tempfile, threading
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-token-scope-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
os.environ.pop('NAOTA_ADMIN_PASSWORD', None)

from fastapi.testclient import TestClient  # noqa: E402
import config  # noqa: E402
import main  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


settings = config.read_settings()
digest, salt = config.hash_password('matkhau123')
settings['auth'] = {'username': 'owner', 'password_hash': digest, 'salt': salt}
config.write_settings(settings)
owner = TestClient(main.app, base_url='http://127.0.0.1:7777', client=('127.0.0.1', 50000))
owner.cookies.set('naota_session', config.new_session())

# 1. minting
for wrong in ('read', 'Chat', 'chat,sync'):
    answer = owner.post('/auth/tokens', data={'name': 'x', 'scope': wrong})
    expect(f'scope {wrong!r} is refused', answer.status_code == 400, answer.text)
    expect(f'scope {wrong!r}: says why', bool(answer.json().get('error')), answer.text)
expect('no token was made', config.list_api_tokens() == [], config.list_api_tokens())
answer = owner.post('/auth/tokens', data={'name': 'x'})
expect('no scope given means full', answer.json().get('scope') == 'full', answer.text)
for known in ('full', 'chat', 'sync'):
    answer = owner.post('/auth/tokens', data={'name': known, 'scope': known})
    expect(f'scope {known} is minted as asked', answer.json().get('scope') == known, answer.text)

# 2 and 3. what is already on disk
FILE = config._TOKENS_PATH


def stored_with(**fields):
    made = config.create_api_token('stored', 'full')
    rows = json.loads(FILE.read_text(encoding='utf-8'))
    row = next(row for row in rows if row['id'] == made['id'])
    del row['scope']
    row.update(fields)
    FILE.write_text(json.dumps(rows), encoding='utf-8')
    return made['token']


for odd in ('read', 'FULL', '', None):
    token = stored_with(scope=odd)
    opened = [p for p in ('/settings', '/chat', '') if config.verify_api_token(token, p)]
    expect(f'a stored scope {odd!r} opens nothing', not opened, opened)
old = stored_with()
expect('a token from before scopes existed still works', bool(config.verify_api_token(old, '/settings')))

# 4. at the same moment
FILE.write_text('[]', encoding='utf-8')
busy = [config.create_api_token(f'busy {n}', 'full') for n in range(3)]
doomed = [config.create_api_token(f'doomed {n}', 'full') for n in range(12)]
stop = threading.Event()
refused = []


def keep_using(token):
    while not stop.is_set():
        if not config.verify_api_token(token, '/settings'):
            refused.append(token[:8])


users = [threading.Thread(target=keep_using, args=(entry['token'],)) for entry in busy]
for thread in users:
    thread.start()
added = []
for entry in doomed:
    config.revoke_api_token(entry['id'])
    added.append(config.create_api_token('new', 'chat')['id'])
stop.set()
for thread in users:
    thread.join()
left = {entry['id'] for entry in config.list_api_tokens()}
expect('a token in use is never refused meanwhile', not refused, len(refused))
expect('no revoked token comes back', not left & {entry['id'] for entry in doomed})
expect('no new token is lost', set(added) <= left, len(set(added) - left))
expect('the ones in use are still there', {entry['id'] for entry in busy} <= left)

if failures:
    print(f'\nFAIL - test_api_token_scope: {failures}')
    sys.exit(1)
print('\nOK - test_api_token_scope')
