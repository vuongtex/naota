"""Deleting a connection takes its own sign-in folder, all of it, and nobody else's.

    python tests/run.py purge_only_own_home      (temp folders only, no network)

Drives the real store and the real `purge.purge_connection`:
1. "Shop" and "Shop 2" are two Zalo accounts. Deleting the first leaves the session of the second
   (and of "Shopee") where it is, whatever the names look like.
2. A Zalo account connected without typing a name lives in `zalo-zalo-<id>` while its slug comes from
   the Zalo display name. Its folder must go too, and the dialog must announce it.
3. The dialog lists the saved keys, by count only: no value leaves the server.
4. A connection whose home_dir was pointed at another connection's folder cannot take it away.
5. The older POST /mcp/delete cleans up like /connect/delete.
"""

import _paths  # noqa: F401
import asyncio, json, os, sys, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-purge-own-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import mcp_store, purge  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


HOMES = STATE / 'connector-home'


def session_folder(name):
    folder = HOMES / name
    folder.mkdir(parents=True)
    (folder / 'cred.json').write_text('{"cookie": "x"}', encoding='utf-8')
    return folder


def connect(label, folder=None, **extra):
    config = {'home_dir': str(folder)} if folder else {}
    cid, problem = mcp_store.add_connection('zalo', {'label': label, 'config': config, **extra})
    assert cid, problem
    return cid


def delete(cid):
    return asyncio.run(purge.purge_connection(cid))


# 1. names that start alike
shop, shop_two, shopee = (
    session_folder(name)
    for name in ('zalo-shop-aaaaaa', 'zalo-shop-2-bbbbbb', 'zalo-shopee-cccccc')
)
twin = session_folder('zalo-shop-dddddd')  # same label typed again: slug shop-3, same folder stem
leftover = session_folder('zalo-shop-eeeeee')  # an older scan of this account, owned by nobody
shop_id = connect('Shop', shop)
connect('Shop 2', shop_two)
connect('Shopee', shopee)
connect('Shop', twin)
delete(shop_id)
expect('the deleted account has its session removed', not shop.exists())
expect('an unowned older scan of it goes too', not leftover.exists())
expect('"Shop 2" keeps its session', (shop_two / 'cred.json').is_file())
expect('"Shopee" keeps its session', (shopee / 'cred.json').is_file())
expect('a second account under the same label keeps its session', (twin / 'cred.json').is_file())

# An unowned folder of a longer name is not this account's either.
stray = session_folder('zalo-tiem-hoa-ffffff')
delete(connect('Tiem', session_folder('zalo-tiem-abcdef')))
expect('a longer name is never matched by its beginning', stray.is_dir())

# 2 and 3. nothing typed before the scan
unnamed = session_folder('zalo-zalo-a1b2c3')
unnamed_id = connect('Vuong Hoang', unnamed, fields={'token': 'very-secret-value'})
plan = purge.plan_connection(unnamed_id)
kinds = {item['kind']: item for item in plan['items']}
expect('the dialog announces the sign-in session', 'home' in kinds, sorted(kinds))
expect('the dialog counts the saved keys', kinds.get('secrets', {}).get('n') == 1, sorted(kinds))
expect('no key value is in the plan', 'very-secret-value' not in json.dumps(plan))
delete(unnamed_id)
expect('its session does not stay on disk', not unnamed.exists())

# 4. a home_dir borrowed from another connection
thief = connect('Khac', shop_two)
expect('a shared folder is not announced', 'home' not in {
    item['kind'] for item in purge.plan_connection(thief)['items']
})
delete(thief)
expect('a folder another connection uses stays', (shop_two / 'cred.json').is_file())
nested = connect('Cha', shopee / 'inside')
(shopee / 'inside').mkdir()
owner = next(c['id'] for c in mcp_store.list_connections() if c['label'] == 'Shopee')
delete(owner)
expect('a folder holding another connection\'s home stays', (shopee / 'inside').is_dir())
delete(nested)

# 5. the older route
import main  # noqa: E402
from routes import model_signin  # noqa: E402

old_way = session_folder('zalo-zalo-0f0f0f')
old_id = connect('Duong cu', old_way)


class FakeRequest:
    async def json(self):
        return {'id': old_id}


main.after_mcp_change = lambda *a, **k: None
answer = asyncio.run(model_signin.delete_mcp_server(FakeRequest()))
expect('/mcp/delete reports success', answer.get('ok') is True, answer)
expect('/mcp/delete removes the session folder', not old_way.exists())
expect('/mcp/delete removes the row', mcp_store.get_connection(old_id) is None)

if failures:
    print(f'\nFAIL - test_purge_only_own_home: {failures}')
    sys.exit(1)
print('\nOK - test_purge_only_own_home')
