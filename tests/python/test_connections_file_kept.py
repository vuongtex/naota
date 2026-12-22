"""The list of connections and their sign-ins survives a power cut, a held file and two writers.

    python tests/run.py connections_file_kept      (no network, own state folder)

For mcp_servers.json (the connections) and .oauth_mcp.json (their OAuth sign-ins):
1. A save cut off half way leaves the previous file.
2. A damaged file is kept beside the new one; the next save does not erase what was in it.
3. While another program holds the file, nothing is saved over it.
And pressing "Sign in" on one connection, which talks to its provider for a while, does not put back an
old token of another connection that was refreshed meanwhile, nor of its own.
"""

import _paths  # noqa: F401
import asyncio, os, sys, tempfile
from pathlib import Path
from unittest.mock import patch

STATE = Path(tempfile.mkdtemp(prefix='naota-conn-file-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import mcp_store, oauth_mcp  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


def tried(job):
    """Run `job`, swallowing its error: only what is on disk afterwards matters here."""
    try:
        return job()
    except Exception as exc:  # noqa: BLE001
        return exc


def add(label):
    return mcp_store.add_connection('custom', {'label': label, 'url': 'https://x.example/mcp'})


def labels():
    return {conn['label'] for conn in mcp_store.list_connections()}


def sign_in(name, **fields):
    saved = oauth_mcp._load()
    saved[name] = {'access_token': f'a-{name}', **fields}
    oauth_mcp._save(saved)


def signed_in():
    return set(oauth_mcp._load())


real_read, real_write = Path.read_bytes, Path.write_text


def torn_write(self, text, *args, **kwargs):
    real_write(self, text[: len(text) // 2], *args, **kwargs)
    raise OSError('power cut')


def held_file(name):
    def read(self):
        if self.name == name:
            raise PermissionError(13, 'in use')
        return real_read(self)

    def read_text(self, *args, **kwargs):
        return read(self).decode('utf-8')

    return patch.multiple(Path, read_bytes=read, read_text=read_text)


STORES = (
    ('connections', mcp_store.STORE, add, labels),
    ('sign-ins', oauth_mcp._STORE_PATH, sign_in, signed_in),
)
for what, path, put, listed in STORES:
    put('one')
    put('two')
    with patch.object(Path, 'write_text', torn_write):
        tried(lambda: put('three'))
    expect(f'{what}: a save cut off half way loses nothing', listed() >= {'one', 'two'}, listed())
    leftovers = [item.name for item in STATE.iterdir() if item.name.endswith('.tmp')]
    expect(f'{what}: no half-written copy stays', not leftovers, leftovers)

    with held_file(path.name):
        answer = tried(lambda: put('four'))
    expect(f'{what}: a held file is not saved over', listed() >= {'one', 'two'}, listed())
    if what == 'connections':
        told = isinstance(answer, tuple) and answer[0] is None and path.name in str(answer[1])
        expect(f'{what}: the form is told why', told, answer)

    whole = path.read_text(encoding='utf-8')
    path.write_text(whole[:-20], encoding='utf-8')
    listed()
    put('five')
    kept = [item for item in STATE.iterdir() if '.broken-' in item.name and path.stem in item.name]
    expect(f'{what}: a damaged file is kept', len(kept) == 1, kept)
    expect(f'{what}: with all it held', bool(kept) and kept[0].read_text('utf-8') == whole[:-20])
    expect(f'{what}: and a new list starts', listed() == {'five'}, listed())

# Signing in on one connection while others are refreshed.
mine, problem = add('Mine')
sign_in(mine, refresh_token='old-mine', client_id='cid')
sign_in('other', refresh_token='old-other')


async def slow_plan(conn, ent, redirect_uri):
    for name in (mine, 'other'):  # what a refresh in the background does
        entry = dict(oauth_mcp._load()[name], refresh_token=f'new-{name}')
        oauth_mcp._keep_entry(name, entry)
    return {
        'authorize_endpoint': 'https://p.example/authorize',
        'token_endpoint': 'https://p.example/token',
        'client_id': 'cid',
        'client_secret': '',
        'scopes': [],
        'scope_param': 'scope',
        'scope_sep': ' ',
        'extra_params': {},
        'resource': 'https://x.example/mcp',
        'add_resource': True,
        'provider': '',
        'redirect_uri': redirect_uri,
        'paste': False,
    }, None


with patch.object(oauth_mcp, '_discovered_plan', slow_plan):
    answer = asyncio.run(oauth_mcp.start_auth(mine, 'http://localhost:7777/cb'))
expect('the sign-in starts', answer.get('ok') is True, answer)
now = oauth_mcp._load()
expect("another connection's new token stays", now['other']['refresh_token'] == 'new-other', now)
expect('its own new token stays', now[mine]['refresh_token'] == f'new-{mine}', now[mine])
expect('what the sign-in learnt is saved', now[mine].get('resource') == 'https://x.example/mcp')

if failures:
    print(f'\nFAIL - test_connections_file_kept: {failures}')
    sys.exit(1)
print('\nOK - test_connections_file_kept')
