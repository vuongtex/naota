"""The model list of the two gateway cards (OpenAI Compatible, Claude
Compatible) always has something to pick.

    python tests/run.py compat_model_list     (a fake gateway on 127.0.0.1, no outside network)

A user's picker showed "Could not load the model list" under OpenAI Compatible
(13/11/2026) with no reason and no way out. Running both cards against fake
gateways found these, each pinned below:

1. A gateway that answers its list in another envelope (a bare list, {"models": [...]}, rows named by "name")
   connected fine but read as "no list" afterwards.
2. A Base URL typed without /v1 never found the list that sits at {base}/v1/models, and a machine that saved such an
   address before Naota checked addresses had an empty picker for good.
3. A model name the owner typed vanished from the picker as soon as the gateway listed other models.
4. The reason shown was a raw exception, or a sentence with the placeholder "{base}" left in it.
5. Remembering a list wrote back settings read BEFORE the gateway was asked, undoing a key saved meanwhile.
6. A gateway whose website answers every path with a page (HTTP 200) passed the connect check with a wrong address."""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-compat-list-')
os.environ['NO_PROXY'] = os.environ['no_proxy'] = '127.0.0.1,localhost'

import config as cfgmod  # noqa: E402
import adv_keys  # noqa: E402
import main  # noqa: E402

breaks = []
oauth_obj, AC_val = adv_keys.OPENAI, adv_keys.ANTHROPIC


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  [{additional}]' if additional != '' and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


# == a fake gateway: each port behaves one way ==
variant = {}  # port -> behaviour
observed = {}  # port -> paths asked


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def _send(self, code, body, ctype='application/json') -> None:
        unparsed = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('content-type', ctype)
        self.send_header('content-length', str(len(unparsed)))
        self.end_headers()
        self.wfile.write(unparsed)

    def do_GET(self):
        net_port = self.server.server_port
        variant2 = variant[net_port]
        observed.setdefault(net_port, []).append(self.path)
        if self.path == '/v1/models':
            if variant2 == 'refuses_key':
                return self._send(401, {'error': 'bad key'})
            if variant2 == 'openai':
                return self._send(
                    200, {'object': 'list', 'data': [{'id': 'zeta'}, {'id': 'alpha'}]}
                )
            if variant2 == 'bare':
                return self._send(200, [{'id': 'm-a'}, {'id': 'm-b'}])
            if variant2 == 'named':
                return self._send(200, {'models': [{'name': 'models/g-1'}, {'name': 'g-2'}, 'g-3']})
            if variant2 == 'site':
                return self._send(200, {'data': [{'id': 'site-1'}]})
        if variant2 in (
            'site',
            'site_only',
        ):  # the seller's website answers every other path with a page
            return self._send(200, b'<!doctype html><html>dashboard</html>', 'text/html')
        return self._send(404, {'error': 'not found'})

    def do_POST(self):
        net_port = self.server.server_port
        variant2 = variant[net_port]
        self.rfile.read(int(self.headers.get('content-length') or 0))
        observed.setdefault(net_port, []).append('POST ' + self.path)
        if variant2 in ('site', 'site_only') and not self.path.startswith('/v1/'):
            return self._send(200, b'<!doctype html><html>dashboard</html>', 'text/html')
        if self.path.endswith(('/chat/completions', '/messages')):
            return self._send(200, {'choices': [{'message': {'content': 'x'}}], 'content': []})
        return self._send(404, {'error': 'not found'})


def gateway_fn(variant2):
    backend = ThreadingHTTPServer(('127.0.0.1', 0), Gateway)
    variant[backend.server_port] = variant2
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{backend.server_port}'


def net_port_of(root_value):
    return int(root_value.rsplit(':', 1)[1].split('/')[0])


class Req:
    def __init__(self, body) -> None:
        self.body = body

    async def json(self):
        return self.body


def reset_fn() -> None:
    conf = cfgmod.read_settings()
    m = conf['model']
    for prov_val in adv_keys.PROVIDERS:
        adv_keys.forget(m, prov_val)
        m.get('catalog', {}).pop(prov_val, None)
    cfgmod.write_settings(conf)
    main._PROV_MODELS_CACHE.clear()


def llm():
    return cfgmod.read_settings()['model']


async def listed_fn(prov_val):
    main._PROV_MODELS_CACHE.clear()
    return await main.provider_models_index(prov_val)


# == 1. every envelope a seller answers with is read ==
verify(
    'OpenAI envelope {data: [{id}]}',
    main._model_ids({'data': [{'id': 'a'}, {'id': 'b'}]}) == ['a', 'b'],
)
verify('a bare list of rows', main._model_ids([{'id': 'a'}, {'id': 'b'}]) == ['a', 'b'])
verify(
    "{models: [...]} with rows named by `name`, Google's models/ prefix cut, plain strings",
    main._model_ids({'models': [{'name': 'models/g-1'}, {'name': 'g-2'}, 'g-3']})
    == ['g-1', 'g-2', 'g-3'],
)
verify(
    'no duplicates, empty rows dropped',
    main._model_ids({'data': [{'id': 'a'}, {'id': 'a'}, {}, None, {'id': ''}]}) == ['a'],
)
verify(
    'a reply that is no list reads as no models',
    main._model_ids({'error': 'x'}) == [] and main._model_ids('<html>') == [],
)
verify(
    'a versioned base is asked once, an unversioned one also under /v1',
    [usr for usr, _ in main._openai_list_urls('https://x.io/v1')] == ['https://x.io/v1/models']
    and [usr for usr, _ in main._openai_list_urls('https://x.io/api/paas/v4')]
    == ['https://x.io/api/paas/v4/models']
    and main._openai_list_urls('https://x.io')
    == [('https://x.io/models', 'https://x.io'), ('https://x.io/v1/models', 'https://x.io/v1')],
)


async def execute() -> None:
    # == 2. OpenAI Compatible: envelopes other than OpenAI's connect AND list afterwards ==
    for variant2, desired in (
        ('openai', ['alpha', 'zeta']),
        ('bare', ['m-a', 'm-b']),
        ('named', ['g-1', 'g-2', 'g-3']),
    ):
        reset_fn()
        second2 = gateway_fn(variant2)
        ret = await main.openai_compat_connect(
            Req({'base': second2 + '/v1', 'key': 'k', 'add': True})
        )
        verify(
            f'OpenAI Compatible connects to a gateway answering the {variant2!r} shape',
            ret.get('ok') and ret.get('listed'),
            ret,
        )
        entry = await listed_fn(oauth_obj)
        verify(
            f'...and the picker lists its models ({variant2})',
            entry['models'] == desired and entry.get('live'),
            entry,
        )

    # == 3. a Base URL typed without /v1: the list is found under /v1 and THAT address is saved ==
    reset_fn()
    second2 = gateway_fn('openai')
    ret = await main.openai_compat_connect(Req({'base': second2, 'key': 'k', 'add': True}))
    verify(
        'a Base URL without /v1 connects without asking for a model name',
        ret.get('ok') and ret.get('listed'),
        ret,
    )
    verify(
        'the saved address is the one chat needs ({base}/v1)',
        llm()['openai_compat_base'] == second2 + '/v1',
        llm()['openai_compat_base'],
    )
    entry = await listed_fn(oauth_obj)
    verify(
        'the picker lists the models found under /v1', entry['models'] == ['alpha', 'zeta'], entry
    )

    reset_fn()
    second2 = gateway_fn('refuses_key')
    variant[net_port_of(second2)] = 'refuses_key'
    ret = await main.openai_compat_connect(
        Req({'base': second2 + '/v1', 'key': 'bad', 'add': True})
    )
    verify(
        'a refused key says so and saves nothing',
        not ret.get('ok')
        and '401' in ret.get('error', '')
        and not adv_keys.gateways(llm(), oauth_obj),
        ret,
    )

    # == 4. a machine that saved an address before Naota checked it (three old fields, nothing else) ==
    reset_fn()
    second2 = gateway_fn('openai')
    conf = cfgmod.read_settings()
    conf['model']['openai_compat_base'] = second2  # saved blind, version left off
    conf['model']['openai_compat_key'] = 'k'
    cfgmod.write_settings(conf)
    entry = await listed_fn(oauth_obj)
    verify(
        'an old machine with the version left off gets its list',
        entry['models'] == ['alpha', 'zeta'],
        entry,
    )
    verify(
        '...and its address is repaired so the picked model can chat',
        llm()['openai_compat_base'] == second2 + '/v1',
        llm()['openai_compat_base'],
    )

    # == 5. nothing to list: the reason is a sentence that names the host and says what to do ==
    for prov_val, v1_val in ((oauth_obj, '/v1'), (AC_val, '')):
        reset_fn()
        second2 = gateway_fn('silent')
        conf = cfgmod.read_settings()
        logger_obj = adv_keys._SPEC[prov_val]['legacy']
        conf['model'][logger_obj + '_base'] = second2 + v1_val
        conf['model'][logger_obj + '_key'] = 'k'
        cfgmod.write_settings(conf)
        entry = await listed_fn(prov_val)
        failure = entry.get('error') or ''
        verify(
            f'{prov_val}: an empty list comes with a reason',
            entry['models'] == [] and bool(failure),
            entry,
        )
        verify(
            f'{prov_val}: the reason names the gateway and the card, with the cause',
            adv_keys.host(second2) in failure
            and main._card_label(main._provider_def(prov_val)) in failure
            and 'HTTP 404' in failure,
            failure,
        )
        verify(
            f'{prov_val}: no raw exception and no placeholder left in it',
            '{' not in failure and 'Error' not in failure and 'Traceback' not in failure,
            failure,
        )

    reset_fn()
    second2 = gateway_fn('refuses_key')
    conf = cfgmod.read_settings()
    conf['model']['openai_compat_base'] = second2 + '/v1'
    conf['model']['openai_compat_key'] = 'bad'
    cfgmod.write_settings(conf)
    entry = await listed_fn(oauth_obj)
    verify(
        'a refused key is named as the cause',
        '401' in (entry.get('error') or '') and 'key' in entry['error'].lower(),
        entry,
    )
    verify(
        '...and the key went to one path only',
        observed.get(net_port_of(second2)) == ['/v1/models'],
        observed.get(net_port_of(second2)),
    )

    # == 6. a typed model name stays in the picker next to the gateway's own list ==
    reset_fn()
    second2 = gateway_fn('openai')
    ret = await main.openai_compat_connect(
        Req({'base': second2 + '/v1', 'key': 'k', 'add': True, 'models': 'my-private-model'})
    )
    entry = await listed_fn(oauth_obj)
    verify(
        "OpenAI Compatible keeps a typed model first, then the gateway's list",
        ret.get('ok') and entry['models'] == ['my-private-model', 'alpha', 'zeta'],
        entry,
    )
    variant[net_port_of(second2)] = (
        'silent'  # the gateway stops listing: what was saved is still there to pick
    )
    entry = await listed_fn(oauth_obj)
    verify(
        'a gateway that stops listing still shows the saved models',
        entry['models'] == ['my-private-model', 'alpha', 'zeta'],
        entry,
    )

    reset_fn()
    second2 = gateway_fn('silent')
    ret = await main.openai_compat_connect(Req({'base': second2 + '/v1', 'key': 'k', 'add': True}))
    verify(
        'a seller with no list asks for a model name',
        not ret.get('ok') and ret.get('need_models'),
        ret,
    )
    ret = await main.openai_compat_connect(
        Req({'base': second2 + '/v1', 'key': 'k', 'add': True, 'models': 'only-one'})
    )
    entry = await listed_fn(oauth_obj)
    verify(
        '...and the typed name is what the picker shows',
        ret.get('ok') and entry['models'] == ['only-one'],
        entry,
    )

    # == 7. Claude Compatible: same envelopes, typed names kept ==
    for variant2, desired in (
        ('openai', ['zeta', 'alpha']),
        ('bare', ['m-a', 'm-b']),
        ('named', ['g-1', 'g-2', 'g-3']),
    ):
        reset_fn()
        second2 = gateway_fn(variant2)
        ret = await main.anthropic_compat_connect(Req({'base': second2, 'key': 'k', 'add': True}))
        verify(
            f'Claude Compatible connects to a gateway answering the {variant2!r} shape',
            ret.get('ok') and ret.get('listed'),
            ret,
        )
        entry = await listed_fn(AC_val)
        verify(
            f'...and the picker lists its models ({variant2})', entry['models'] == desired, entry
        )
    reset_fn()
    second2 = gateway_fn('silent')
    ret = await main.anthropic_compat_connect(
        Req({'base': second2, 'key': 'k', 'add': True, 'models': 'claude-x'})
    )
    entry = await listed_fn(AC_val)
    verify(
        'Claude Compatible with no list shows the typed model',
        ret.get('ok') and entry['models'] == ['claude-x'],
        entry,
    )

    # == 8. a website that answers every path with a page is not an API ==
    reset_fn()
    second2 = gateway_fn('site_only')
    ret = await main.openai_compat_connect(
        Req({'base': second2, 'key': 'k', 'add': True, 'models': 'typed'})
    )
    verify(
        'OpenAI Compatible refuses an address where only a web page answers',
        not ret.get('ok')
        and not adv_keys.gateways(llm(), oauth_obj)
        and '/v1' in ret.get('error', ''),
        ret,
    )
    ret = await main.anthropic_compat_connect(
        Req({'base': second2 + '/panel', 'key': 'k', 'add': True, 'models': 'typed'})
    )
    verify(
        'Claude Compatible refuses it too',
        not ret.get('ok') and not adv_keys.gateways(llm(), AC_val),
        ret,
    )
    reset_fn()
    second2 = gateway_fn('site')  # the API is under /v1, the website everywhere else
    ret = await main.openai_compat_connect(Req({'base': second2, 'key': 'k', 'add': True}))
    verify(
        'a site with its API under /v1 connects there',
        ret.get('ok') and llm()['openai_compat_base'] == second2 + '/v1',
        ret,
    )

    # == 9. remembering a list never undoes what was saved while the gateway was being asked ==
    reset_fn()
    second2 = gateway_fn('openai')
    await main.openai_compat_connect(Req({'base': second2 + '/v1', 'key': 'k', 'add': True}))
    stale = cfgmod.read_settings()  # read before "the network call"
    brand_new = cfgmod.read_settings()
    brand_new['model']['groq_api_key'] = (
        'saved-meanwhile'  # the owner saves a key on another card meanwhile
    )
    cfgmod.write_settings(brand_new)
    main._remember_catalog(stale, main._provider_def(oauth_obj), ['new-1', 'new-2'])
    m = llm()
    verify(
        'the list is remembered',
        m['catalog'][oauth_obj] == ['new-1', 'new-2'],
        m['catalog'].get(oauth_obj),
    )
    verify(
        'what was saved meanwhile is still there',
        m.get('groq_api_key') == 'saved-meanwhile',
        m.get('groq_api_key'),
    )

    reset_fn()
    b1, b2 = gateway_fn('openai'), gateway_fn('bare')
    await main.openai_compat_connect(Req({'base': b1 + '/v1', 'key': 'k1', 'add': True}))
    real_val = main._fetch_provider_models

    async def sluggish(provider, m):
        identifiers = await real_val(provider, m)
        conf = (
            cfgmod.read_settings()
        )  # meanwhile the owner removes gateway 1 and connects gateway 2
        adv_keys.forget(conf['model'], oauth_obj)
        adv_keys.add(conf['model'], oauth_obj, 'two', b2 + '/v1', 'k2', ['m-a', 'm-b'])
        cfgmod.write_settings(conf)
        return identifiers

    main._fetch_provider_models = sluggish
    try:
        main._PROV_MODELS_CACHE.clear()
        await main.provider_models_index(oauth_obj)
    finally:
        main._fetch_provider_models = real_val
    verify(
        'a list fetched for the gateway before is not kept for the new one',
        oauth_obj not in main._PROV_MODELS_CACHE
        and llm()['catalog'].get(oauth_obj) == ['m-a', 'm-b'],
        llm()['catalog'].get(oauth_obj),
    )
    entry = await main.provider_models_index(oauth_obj)
    verify('the next ask lists the new gateway', entry['models'] == ['m-a', 'm-b'], entry)


asyncio.run(execute())

if breaks:
    print(f'\n{len(breaks)} FAILED:')
    for handle in breaks:
        print('  - ' + handle)
    raise SystemExit(1)
print('\nAll green.')
