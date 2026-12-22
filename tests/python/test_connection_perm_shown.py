"""The level shown on the Connections page is the level that is enforced.

    python tests/run.py connection_perm_shown      (offline)

A connection saved without a level (or with a word that is none) was shown as "full" and let through
as full by the hub, while the pack holding its token refused as read only: the owner saw one thing and
got another. Both now follow the level the connector starts with.
"""

from _paths import ROOT, SERVER  # noqa: F401
import json, os, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-perm-')

import mcp_catalog, mcp_store  # noqa: E401,E402

failed = []


def check(label, passed, seen=''):
    print(f'ok   {label}' if passed else f'FAIL {label}  {seen!r}')
    if not passed:
        failed.append(label)


CATALOG = {
    'shop': {'id': 'shop', 'default_perm': 'readonly', 'transport': 'http', 'url': 'https://a.test'},
    'chat': {'id': 'chat', 'default_perm': 'full', 'transport': 'http', 'url': 'https://b.test'},
    'plain': {'id': 'plain', 'transport': 'http', 'url': 'https://c.test'},
}
mcp_catalog.get = CATALOG.get


def row(cid, connector, **extra):
    base = {'id': cid, 'connector_id': connector, 'label': cid, 'slug': cid, 'enabled': True}
    return {**base, 'transport': 'http', 'url': 'https://x.test', **extra}


rows = {
    'no level, connector starts read only': (row('a', 'shop'), 'readonly'),
    'empty level': (row('b', 'shop', perm=''), 'readonly'),
    'a word that is no level': (row('c', 'shop', perm='everything'), 'readonly'),
    'no level, connector starts full': (row('d', 'chat'), 'full'),
    'no level, connector says nothing': (row('e', 'plain'), 'full'),
    'no level, made by hand': (row('f', 'custom'), 'full'),
    'the owner chose full': (row('g', 'shop', perm='full'), 'full'),
    'the owner chose read only': (row('h', 'chat', perm='readonly'), 'readonly'),
}
mcp_store.STORE.write_text(
    json.dumps({'version': 2, 'connections': [saved for saved, _level in rows.values()]}), encoding='utf-8'
)
shown = {conn['id']: conn['perm'] for conn in mcp_store.list_connections()}
running = {conn['id']: conn['perm'] for conn in mcp_store.resolved()}
for label, (saved, level) in rows.items():
    cid = saved['id']
    check(f'{label}: shown as {level}', shown[cid] == level == mcp_store.get_connection(cid)['perm'], shown[cid])
    check('... and enforced as shown', running.get(cid) == shown[cid], running.get(cid))
    enforced = mcp_catalog.effective_perm(running[cid], 'full')
    check('... by the check in front of every tool', enforced == level, enforced)

# What the owner reads when a call is refused names the screen, the button and the level to pick.
real_classify = mcp_catalog.classify
mcp_catalog.classify = lambda connector, tool, args=None: 'danger' if tool == 'create_order' else 'write'
said = {
    'order': mcp_catalog.allowed(CATALOG['shop'], 'readonly', 'full', 'create_order')[1],
    'draft': mcp_catalog.allowed(CATALOG['shop'], 'readonly', 'full', 'save_note')[1],
    'job': mcp_catalog.allowed(CATALOG['shop'], 'full', 'suggest', 'create_order')[1],
}
mcp_catalog.classify = real_classify
vi = json.loads((ROOT / 'dashboard/i18n/vi.json').read_text(encoding='utf-8'))
page, button = vi['page.mcp.label'], vi['cs.cn_menu_perm']
check('a refused order says where to allow it', all(w in said['order'] for w in (page, button, vi['cs.cn_perm_full'])), said)
check('a refused draft asks for no more than it needs', vi['cs.cn_perm_safe'] in said['draft'], said['draft'])
check('a job held back by its own level does not send the owner to the connection', button not in said['job'], said['job'])

new_id, problem = mcp_store.add_connection('shop', {'label': 'new'})
check('a new connection starts at the same level', mcp_store.get_connection(new_id)['perm'] == 'readonly', problem)

if failed:
    raise SystemExit(f'\n{len(failed)} failed')
print('\nAll passed.')
