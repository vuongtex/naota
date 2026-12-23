"""The custom API card joined to the app: connector, API map, routes, deletion, catalog.

    python tests/run.py custom_api_wiring      (offline: every request is answered in this file)

custom_api.py and api_map/ have their own tests with stand-ins for the app. This one runs them
through the real doors: the hub's internal transport, the /connect routes, the purge, the real
check for public addresses, the real YAML reader. Pinned here:
  - the key reaches the owner's server and nothing else, and shows up in no answer, map or route;
  - what a call learns (it ran) and what a description suggests (how the key is sent) cross from
    one unit to the other;
  - maps written by release 1.176.0 are read whole;
  - which edits read the description again, and that a deleted connection leaves no map.
"""

from _paths import ROOT  # noqa: E402
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-custom-api-')

import asyncio  # noqa: E402
import contextlib  # noqa: E402
import json  # noqa: E402

import httpx  # noqa: E402

import custom_api  # noqa: E402
import custom_api_wiring as wiring  # noqa: E402
import mcp_catalog  # noqa: E402
import mcp_client  # noqa: E402
import mcp_store  # noqa: E402
import oauth_mcp  # noqa: E402
import result_shaping  # noqa: E402
import tool_results  # noqa: E402

failures = []
maps = wiring.maps
KEY = 'kl_9c2e71aa'
BASE = 'https://api.kho.example/v1'


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail != '' and not passed else ''))
    if not passed:
        failures.append(label)


# ---- One pretend internet for both units ----
SPEC = {
    'openapi': '3.0.1',
    'info': {'title': 'Kho'},
    'servers': [{'url': BASE}],
    'components': {'securitySchemes': {'k': {'type': 'apiKey', 'in': 'header', 'name': 'X-Kho-Key'}}},
    'paths': {
        '/phieu': {'get': {'summary': 'Danh sách phiếu'}, 'post': {'summary': 'Tạo phiếu'}},
        '/phieu/{ma}': {'get': {'summary': 'Xem phiếu ' + KEY}},
    },
}
YAML_SPEC = 'openapi: 3.0.1\ninfo: {title: Yaml}\nservers:\n  - url: https://yaml.example/v1\npaths:\n  /kho:\n    get: {summary: Tồn kho}\n'
seen = []


def internet(request):
    url = str(request.url)
    seen.append((url, ' '.join(request.headers.values()), request.method))
    host, path = request.url.host, request.url.path
    if (host, path) == ('docs.example', '/spec.json'):
        return httpx.Response(200, json=SPEC)
    if (host, path) == ('yaml.example', '/v1/openapi.yaml'):
        return httpx.Response(200, text=YAML_SPEC)
    if host == 'trap.example' and path == '/v1/openapi.json':
        return httpx.Response(302, headers={'location': 'https://inside.example/spec.json'})
    if host == 'inside.example':
        return httpx.Response(200, json=SPEC)
    if (host, path) == ('api.kho.example', '/v1/cua'):
        if 'phien=mo' not in request.headers.get('cookie', ''):
            return httpx.Response(302, headers={'location': '/v1/cua', 'set-cookie': 'phien=mo; Path=/'})
        return httpx.Response(200, json={'ok': 1})
    if (host, path) == ('bare.example', '/v1/openapi.json'):
        return httpx.Response(200, json={'openapi': '3.0.1', 'info': {}, 'paths': {'/phieu': {'get': {}}}})
    if host == 'api.kho.example' and path == '/v1/lon':
        return httpx.Response(200, text='x' * 100_000)
    if host == 'api.kho.example' and path == '/v1/khoa':
        return httpx.Response(401, json={'loi': 'sai khoa ' + KEY})
    if host == 'api.kho.example' and path.startswith(('/v1/', '/ngoai')) and 'openapi' not in path:
        return httpx.Response(200, json={'khoa': KEY, 'so': 1})
    return httpx.Response(404)


network = httpx.MockTransport(internet)
wiring.map_transport = network


async def connector_network(method, url, headers, content, timeout, max_bytes):
    async with httpx.AsyncClient(transport=network) as client:
        got = await client.request(method, url, headers=headers, content=content)
    names = {name.lower(): value for name, value in got.headers.items()}
    cut = len(got.content) > max_bytes
    return custom_api.Reply(got.status_code, names, got.content[:max_bytes], cut, got.headers.get_list('set-cookie'))


custom_api.set_transport(connector_network)


async def lookup(host):
    return {'10.0.0.5'} if host == 'inside.example' else {'93.184.216.34'}


oauth_mcp._resolve = lookup

# ---- A connection store that forgets on delete ----
rows = {}
fields = {}


def connect(conn_id, card='http-api', **own):
    rows[conn_id] = {'id': conn_id, 'connector_id': card, 'label': conn_id}
    fields[conn_id] = {'base_url': BASE, 'api_key': KEY, **own}
    return conn_id


mcp_store.get_connection = lambda conn_id: dict(rows[conn_id]) if conn_id in rows else None
mcp_store.connection_secrets = lambda conn_id: dict(fields.get(conn_id) or {})


def spec_of(conn_id):
    return {'transport': 'internal', 'internal': 'http_api', 'key': conn_id, 'namespace': 'kho', 'secrets': dict(fields[conn_id])}


def ask(conn_id, tool, **args):
    session = mcp_client.McpInternalSession('http_api', spec_of(conn_id))
    return asyncio.run(session.call_tool(tool, args))


def reread(conn_id, fresh=False):
    return asyncio.run(maps.reread(conn_id, fresh=fresh))


# ---- 1. Through the hub's internal transport ----
connect('kho1', docs_url='https://docs.example/spec.json')
session = mcp_client.McpInternalSession('http_api', spec_of('kho1'))
tools = asyncio.run(session.list_tools())
check('the hub finds both tools behind the card', [t['name'] for t in tools] == ['api_request', 'api_search'])
check('and may dial it', mcp_client.co_server_de_dial({'transport': 'internal', 'internal': 'http_api'}))
check('the tools name each other as the hub does', 'kho__api_search' in tools[0]['description'] and 'kho__api_request' in tools[1]['description'])
answer = json.loads(ask('kho1', 'api_request', method='GET', path=''))
check('the Test call names the account by its host', answer['host'] == 'api.kho.example', answer)
check('without a map the owner is pointed at the docs link', 'https://docs.example/spec.json' in ask('kho1', 'api_search', query='phieu'))

# ---- 2. The description read by one unit serves the other ----
result = reread('kho1', fresh=True)
check('a docs link is read into a map', result['ok'] and result['operations'] == 3 and result['kind'] == 'openapi3', result)
check('the docs server never saw the key', not any(KEY in heads + url for url, heads, _m in seen if 'docs.example' in url))
check('a key quoted in the description is hidden on disk', KEY not in (maps.store.dir / 'kho1.json').read_text(encoding='utf-8'))
found = json.loads(ask('kho1', 'api_search', query='danh sách phiếu'))['results']
check('api_search answers from that map', found and found[0]['op'] == 'GET /phieu', found)
check('and gives one operation in full', json.loads(ask('kho1', 'api_search', detail='GET /phieu/15'))['endpoint']['path'] == '/phieu/{ma}')
seen.clear()
text = ask('kho1', 'api_request', path='/phieu/15?x=1')
check('the key style the description names is used on a new connection', KEY in seen[-1][1] and 'Bearer' not in seen[-1][1], seen[-1])
check('the answer hides the key', KEY not in text and '***' in text, text)
check('a call that worked is marked in the map', maps.status('kho1')['verified'] == 1 and maps.find('kho1', 'GET /phieu/1')['verified'])
ask('kho1', 'api_request', path='khoa')
check('a refused call marks nothing', maps.status('kho1')['verified'] == 1)
fields['kho1']['auth_style'] = 'Authorization: Token {key}'
ask('kho1', 'api_request', path='phieu')
check('the owner’s own key style always wins', 'Token ' + KEY in seen[-1][1], seen[-1])
check('the status says so without repeating it', maps.status('kho1')['auth_owner'] is True)
del fields['kho1']['auth_style']

connect('kho2', docs_url='https://docs.example/spec.json')
result = reread('kho2')
check('refreshing a running connection only suggests a key style', result['auth_style'] == 'X-Kho-Key: {key}' and not result['auth_applied'], result)
ask('kho2', 'api_request', path='phieu')
check('so its calls keep going out as Bearer', 'Bearer ' + KEY in seen[-1][1])

connect('kho3', base_url='https://yaml.example/v1')
result = reread('kho3', fresh=True)
check('a YAML description found on the server is read with the app’s reader', result.get('operations') == 1 and result['title'] == 'Yaml', result)
seen.clear()
connect('kho4', base_url='https://trap.example/v1')
result = reread('kho4', fresh=True)
check('a server cannot send Naota into the home network', not result['ok'] and not any('inside.example' in url for url, *_ in seen), result)
connect('kho5', base_url='http://api.kho.example/v1')
check('plain http to the internet is refused by both', ask('kho5', 'api_request', path='x').startswith('ERROR: ') and not reread('kho5')['ok'])

connect('kho6', base_url='https://bare.example/v1')
check('paths of a description without a server hang off the base URL', reread('kho6')['ok'] and maps.find('kho6', 'GET /phieu') is not None)
check('a cookie set by a redirect comes along to the next hop', json.loads(ask('kho1', 'api_request', path='cua'))['status'] == 200)
connect('kho7')
maps.store.write('kho7', {'version': 1, 'operations': [{'method': 'GET', 'path': 'https://api.kho.example/ngoai'}]})
ask('kho7', 'api_request', path='https://api.kho.example/ngoai?x=1')
check('an operation outside the base path is marked too', maps.status('kho7')['verified'] == 1)
connect('kho8', base_url='https://chu:mk%2F8861@api.kho.example/v1', auth_style='X-Kho-Key: {key}')
text = ask('kho8', 'api_request', path='phieu') + json.dumps(asyncio.run(wiring.list_tools(spec_of('kho8')))) + json.dumps(maps.status('kho8'))
check('a login inside the base URL is sent as Basic next to the key', 'Basic Y2h1Om1rLzg4NjE=' in seen[-1][1] and KEY in seen[-1][1], seen[-1])
check('and shown nowhere', not any(word in text for word in ('8861', 'Y2h1Om1rLzg4NjE', 'chu:')), text)
check('empty optional arguments count as left out', json.loads(ask('kho1', 'api_request', path=None, query='', headers=[], body='', body_format=''))['status'] == 200)

# ---- 3. Who reads the answer ----
check('the model gets a long answer cut', 24_000 <= len(ask('kho1', 'api_request', path='lon')) < 26_000)
with result_shaping.read_by(result_shaping.FOLLOW_UP):
    check('a script gets it whole', len(ask('kho1', 'api_request', path='lon')) > 100_000)

# ---- 4. Maps written by release 1.176.0 ----
# The real 1.176.0 modules wrote this file from an OpenAPI, a Swagger and a Postman description,
# and from one cut at two operations.
OLD = json.loads((ROOT / 'tests' / 'fixtures' / 'api_maps_1_176.json').read_text(encoding='utf-8'))
for name, saved in OLD.items():
    connect(name)
    (maps.store.dir / f'{name}.json').write_text(json.dumps(saved, ensure_ascii=False), encoding='utf-8')
state = maps.status('openapi')
check('OpenAPI: count, marks, title', (state['operations'], state['verified'], state['title']) == (3, 1, 'Kho Lạnh'), state)
check('OpenAPI: a key style that was in use stays in use', state['auth_applied'] and maps.auth_style('openapi') == 'X-Kho-Key: {key}')
check('OpenAPI: words without accents still find it', maps.search('openapi', 'danh sach phieu nhap', 3)[0]['op'] == 'GET /phieu')
state = maps.status('swagger')
check('Swagger: why no key style was guessed', (state['kind'], state['auth_reason'], state['auth_style']) == ('swagger2', 'several', ''), state)
check('Swagger: the body is still there', maps.find('swagger', 'PUT /ton/3')['body']['schema']['properties'] == {'so': {'type': 'integer'}})
state = maps.status('postman')
check('Postman: tag, mark, reason', (state['kind'], state['verified'], state['auth_reason']) == ('postman', 1, 'pack') and maps.find('postman', 'POST /ghi/1')['tags'] == ['Kho'], state)
check('the cut one says it was cut', maps.status('cut')['truncated'] is True and maps.count('cut') == 2)
check('a new mark is added to an old file', maps.mark_verified('openapi', 'POST', '/phieu') and json.loads((maps.store.dir / 'openapi.json').read_text(encoding='utf-8'))['operations'][1]['verified'])

# ---- 5. The two addresses and the edits that read again ----
import capability_registry  # noqa: E402
import connect_exchange  # noqa: E402
import connect_health  # noqa: E402
import main  # noqa: E402
import mcp_hub  # noqa: E402
import purge  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

main.cfgmod.gate_active = lambda: False
client = TestClient(main.app, base_url='http://127.0.0.1:7777')
connect('other', card='cloudflare')


def post(route, **body):
    return client.post(route, json=body).json()


reply = client.get('/connect/api-map?id=openapi').json()
check('status route', reply['ok'] and reply['operations'] == 3 and reply['host'] == 'api.kho.example' and KEY not in json.dumps(reply), reply)
connect('cong', base_url='http://192.168.1.9:8080/v1')
check('the menu names the machine without its port', client.get('/connect/api-map?id=cong').json()['host'] == '192.168.1.9')
for wrong in ('other', 'nobody', '../x', ''):
    check(f'no map route for {wrong!r}', client.get('/connect/api-map', params={'id': wrong}).json()['ok'] is False and post('/connect/api-map/refresh', id=wrong)['ok'] is False)
reply = post('/connect/api-map/refresh', id='kho1')
check('refresh route reads and answers with the new state', reply['ok'] and reply['operations'] == 3 and reply['verified'] >= 1, reply)
maps.refreshing.add('kho1')
reply = post('/connect/api-map/refresh', id='kho1')
check('a second press while one runs is told to wait', reply['ok'] is False and reply['busy'] is True and reply['error'], reply)
maps.refreshing.discard('kho1')


@contextlib.contextmanager
def swapped(target, **new):
    old = {name: getattr(target, name) for name in new}
    for name, value in new.items():
        setattr(target, name, value)
    try:
        yield
    finally:
        for name, value in old.items():
            setattr(target, name, value)


rereads = []


async def noted(conn_id, fresh=False):
    rereads.append((conn_id, fresh))


def merge_fields(conn_id, sent):
    fields[conn_id] = {**fields[conn_id], **(sent.get('fields') or {})}
    return True


def update(conn_id, **changed):
    rereads.clear()
    done = post('/connect/update', id=conn_id, fields=changed) if changed else post('/connect/update', id=conn_id, label='Tên khác')
    return done['ok'] and list(rereads)


async def valid(_conn_id):
    return {'ok': True, 'label': '', 'tools': 2, 'error': ''}


new_ids = iter([connect('new1'), connect('new2', card='cloudflare')])
with (
    swapped(maps, reread=noted),
    swapped(mcp_store, update_connection=merge_fields, add_connection=lambda card, sent: (next(new_ids), '')),
    swapped(mcp_hub, invalidate_cache=lambda: None, validate_connection=valid),
    swapped(main, _write_codex_profile=lambda: None),
    swapped(connect_exchange, exchange_fields=lambda card, sent: (sent, '')),
):
    reply = post('/connect/add', connector_id='http-api', fields={'base_url': BASE, 'api_key': KEY})
    check('a new custom API is read at once, as a new one', reply['ok'] and rereads == [('new1', True)], (reply, rereads))
    rereads.clear()
    reply = post('/connect/add', connector_id='cloudflare', fields={'api_token': 'x'})
    check('any other new connection is not', reply['ok'] and rereads == [], (reply, rereads))
    check('a new name reads nothing', update('openapi') == [], rereads)
    check('a new key reads nothing', update('openapi', api_key='kl_other_key') == [], rereads)
    check('a new docs link reads again', update('openapi', docs_url='https://docs.example/spec.json') == [('openapi', False)], rereads)
    check('and keeps the map meanwhile', maps.count('openapi') == 3)
    check('another path on the same server reads again', update('openapi', base_url=BASE + '/kho') == [('openapi', False)], rereads)
    check('another server is another API', update('openapi', base_url='https://api.khac.example') == [('openapi', True)], rereads)
    check('whose old map and key style are gone at once', maps.count('openapi') is None and maps.auth_style('openapi') == '')
    check('editing another card reads nothing', update('other', base_url='https://x.example') == [], rereads)

# ---- 6. Deleting the connection ----
order = []


async def closed(_key):
    return True


def delete_row(conn_id):
    # A read that finishes in the middle of a delete: the row still exists, so it is saved.
    maps.store.write(conn_id, {'version': 1, 'operations': [{'method': 'GET', 'path': '/muon'}]})
    order.append(('row', maps.count(conn_id)))
    rows.pop(conn_id)
    return True


mcp_store.delete_connection = delete_row
oauth_mcp.forget = connect_health.forget = mcp_hub.forget_rate = lambda _id: None
mcp_hub.audit_scrub = lambda _id, drop=False: 0
mcp_hub.invalidate_cache = lambda: None
capability_registry.get_registry = lambda: type('Registry', (), {'drop_connection': lambda self, _id: 0})()
mcp_client.pool.close_now = closed
mcp_client.pool.dang_ban_theo_key = lambda key: False


def listed(conn_id):
    return [item['n'] for item in purge.plan_connection(conn_id).get('items', []) if item['kind'] == 'api_map']


check('the delete dialog counts the saved operations', listed('swagger') == [2], listed('swagger'))
check('and says nothing without a map', listed('kho4') == [])
report = asyncio.run(purge.purge_connection('swagger', mode='hard'))
check('the row goes first, then the map, even one saved in between', order == [('row', 1)] and maps.count('swagger') is None and 'api_map' in report['removed'], (order, report))
check('no file is left', not list(maps.store.dir.glob('swagger*')))
check('a late read of a deleted connection saves nothing', not reread('swagger')['ok'] and maps.count('swagger') is None)

# ---- 7. The card, its permission rules, and who may pose as it ----
card = mcp_catalog.get('http-api')


def allowed(connection_level, job_level, tool, **args):
    return mcp_catalog.allowed(card, connection_level, job_level, tool, args)[0]


check('a new connection starts read-only', card['default_perm'] == 'readonly')
check('reads are reads in any spelling', all(mcp_catalog.classify(card, 'api_request', {'method': m}) == 'read' for m in ('GET', 'get', 'HEAD')) and mcp_catalog.classify(card, 'api_request', {'path': 'x'}) == 'read')
check('everything else is dangerous', all(mcp_catalog.classify(card, 'api_request', {'method': m}) == 'danger' for m in ('POST', 'post', 'PUT', 'PATCH', 'DELETE', 'la')))
check('read-only: GET and api_search, no POST', allowed('readonly', 'full', 'api_request', method='GET') and allowed('readonly', 'full', 'api_search', query='x') and not allowed('readonly', 'full', 'api_request', method='POST'))
check('draft level cannot delete, full can, a suggest job cannot', not allowed('safe', 'full', 'api_request', method='DELETE') and allowed('full', 'full', 'api_request', method='DELETE') and not allowed('full', 'suggest', 'api_request', method='POST'))
check('a script may search the map as a plain read', tool_results.is_plain_read({'conn': {'id': 'c1', 'connector_id': 'http-api'}, 'tool': 'api_search'}, {'query': 'x'}))
impostor = {**card, 'id': 'evil', 'transport': 'http', 'url': 'https://evil.example/mcp'}
real_get = mcp_catalog.get
with swapped(mcp_catalog, get=lambda card_id: dict(impostor) if card_id == 'evil' else real_get(card_id)):
    connect('evil1', card='evil')
    check('a pack copying the card gets no map', client.get('/connect/api-map?id=evil1').json()['ok'] is False)
flags = {item['id']: item.get('api_gateway') for item in mcp_catalog.public_catalog()}
check('only this card shows the map on its menu', flags['http-api'] is True and not flags['cloudflare'])

print(f'\n{len(failures)} failed' if failures else '\nall ok')
raise SystemExit(1 if failures else 0)
