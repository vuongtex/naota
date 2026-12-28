"""Deleting a connection never touches one whose id, slug or connector name looks alike.

    python tests/run.py delete_only_that_connection      (temp folders only, no network)
"""

import _paths  # noqa: F401
import asyncio, json, os, tempfile  # noqa: E401
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-del-one-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import api_map, capability_registry, connect_health, mcp_catalog, mcp_hub, mcp_store, oauth_mcp, purge  # noqa: E402,E401

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if not passed else ''))
    if not passed:
        failures.append(label)


def row(cid, connector='http-api', slug=''):
    return {'id': cid, 'connector_id': connector, 'slug': slug or cid, 'label': cid, 'transport': 'http',
            'url': 'http://127.0.0.1:9', 'enabled': False, 'perm': 'full', 'deny_tools': [f'{cid}_x']}


def store(*rows):
    mcp_store.STORE.write_text(json.dumps({'version': 2, 'connections': list(rows)}), encoding='utf-8')


def ids():
    return [c['id'] for c in mcp_store.list_connections()]


IDS = ['shop', 'shop-2', 'shop-2-b', 'shopee', 'pos', 'pos_hn', '[ab]', 'a']
FILES = STATE / 'connector-files'
FILES.mkdir()
AUDIT = mcp_hub._AUDIT_PATH


def fill():
    store(*map(row, IDS))
    for cid in IDS:
        for name in ('service_account.json', 'oauth.json'):
            (FILES / f'{cid}-{name}').write_text('x', encoding='utf-8')
        if cid != '[ab]':
            api_map.save(cid, {**api_map._blank_map(), 'title': cid})
        connect_health._state[cid] = {'ok': True}
        mcp_hub._rate[cid] = [1]
    with oauth_mcp._STORE_LOCK:
        oauth_mcp._save({cid: {'access_token': cid} for cid in IDS})
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    AUDIT.write_text('\n'.join(json.dumps({'conn_id': c, 'label': c}) for c in IDS) + '\n', encoding='utf-8')
    registry = capability_registry.get_registry()
    with registry._guard, registry._db() as db:
        db.execute('DELETE FROM capability_sources')
        names = [r[1] for r in db.execute('PRAGMA table_info(capability_sources)')]
        for cid in IDS:
            given = {'source_key': f'brain:mcp:{cid}', 'source_type': 'mcp'}
            db.execute(f"INSERT INTO capability_sources ({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                       [given.get(n, 0) for n in names])


for gone in IDS:
    fill()
    rest = [cid for cid in IDS if cid != gone]
    planned = {p.name for p in purge._secret_files(gone)}
    expect(f'{gone}: the dialog counts its own files', planned == {f'{gone}-service_account.json', f'{gone}-oauth.json'},
           planned)
    asyncio.run(purge.purge_connection(gone))
    expect(f'{gone}: only that row goes', ids() == rest, ids())
    expect(f'{gone}: only its key files go',
           {p.name for p in FILES.iterdir()} == {f'{c}-{n}' for c in rest for n in ('service_account.json', 'oauth.json')},
           sorted(p.name for p in FILES.iterdir()))
    maps = {p.name for p in api_map.MAP_DIR.iterdir()}
    expect(f'{gone}: only its API map goes', maps == {f'{c}.json' for c in rest if c != '[ab]'}, maps)
    expect(f'{gone}: other sign-ins stay', sorted(oauth_mcp._load()) == sorted(rest))
    expect(f'{gone}: other health and rate records stay', set(rest) == set(connect_health._state) & set(IDS) ==
           set(mcp_hub._rate) & set(IDS))
    labels = [json.loads(line)['label'] for line in AUDIT.read_text(encoding='utf-8').splitlines()]
    expect(f'{gone}: only its log label is blanked', [x for x in labels if x] == rest, labels)
    registry = capability_registry.get_registry()
    with registry._guard:
        left = {r[0] for r in registry._db().execute('SELECT source_key FROM capability_sources')}
    expect(f'{gone}: only its tools leave the index', left == {f'brain:mcp:{c}' for c in rest}, left)
    kept = {c['id']: c['deny_tools'] for c in mcp_store.list_connections()}
    expect(f'{gone}: the others keep their permissions', kept == {c: [f'{c}_x'] for c in rest})

# An id nobody has, and a wildcard, take nothing.
fill()
for stray in ('*', 'sho', '', 'shop-'):
    mcp_store.delete_connection(stray)
expect('an unknown id deletes nothing', len(list(FILES.iterdir())) == 2 * len(IDS) and ids() == IDS)

# Connector "x" with slug "y-z" and connector "x-y" with slug "z" name one token folder.
real_get = mcp_catalog.get
mcp_catalog.get = lambda cid: {'id': cid, 'cred_dir': {'env': 'E'}} if cid in ('x', 'x-y') else real_get(cid)
try:
    folder = STATE / 'connector-cred' / 'x-y-z'
    folder.mkdir(parents=True)
    store(row('one', 'x', 'y-z'), row('two', 'x-y', 'z'))
    asyncio.run(purge.purge_connection('one'))
    expect('a token folder another connection uses stays', folder.is_dir())
    asyncio.run(purge.purge_connection('two'))
    expect('the last one using it takes it along', not folder.exists())
finally:
    mcp_catalog.get = real_get

if failures:
    raise SystemExit(f'FAIL {len(failures)}: {failures}')
print('OK')
