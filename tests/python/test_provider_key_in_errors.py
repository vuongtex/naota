"""A provider key never reaches the Models page or the log through an error text.

    python tests/python/test_provider_key_in_errors.py       (no network)

httpx copies the full address into an HTTP error. The Gemini list used to carry its key there, and
the page shows that error. A local transport answers here instead of Google.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-key-errors-')

import httpx  # noqa: E402

import config as cfgmod  # noqa: E402
import main  # noqa: E402,F401
import secret_redact  # noqa: E402
from routes import provider_models  # noqa: E402

failures = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


# One key in Google's old shape and one that no pattern would recognise.
KEYS = ('AIzaSyTEST-made-up-key-000000000000000', 'plainlookingtestkey')
seen = []


def use_transport(answer):
    def client(timeout):
        return httpx.AsyncClient(timeout=timeout, transport=httpx.MockTransport(answer))

    provider_models._http = client


def refuse(request):
    seen.append(request)
    return httpx.Response(400, json={'error': {'message': 'API key not valid'}})


def list_two(request):
    seen.append(request)
    rows = [
        {'name': 'models/gemini-2.5-flash', 'supportedGenerationMethods': ['generateContent']},
        {'name': 'models/embedding-001', 'supportedGenerationMethods': ['embedContent']},
    ]
    return httpx.Response(200, json={'models': rows})


for key in KEYS:
    settings = cfgmod.read_settings()
    settings.setdefault('model', {})['gemini_api_key'] = key
    cfgmod.write_settings(settings)

    use_transport(refuse)
    answer = asyncio.run(provider_models.models_index('gemini', refresh=True))
    check('a refused list still explains itself', '400' in str(answer.get('error')), answer)
    check('the page never gets the key', key not in str(answer), answer)
    check('the key is not part of the address', key not in str(seen[-1].url), seen[-1].url)
    check('the key travels as a header', seen[-1].headers.get('x-goog-api-key') == key)

    # Even an error that quotes the key itself comes out masked.
    async def leaking(_provider, _mcfg, bad=key):
        raise ValueError(f'GET https://example.test/v1/models?key={bad} failed')

    kept, provider_models._index_deps = (
        provider_models._index_deps,
        provider_models._index_deps._replace(fetch_models=leaking),
    )
    try:
        answer = asyncio.run(provider_models.models_index('gemini', refresh=True))
    finally:
        provider_models._index_deps = kept
    check('a key quoted by an error is masked', key not in str(answer), answer)
    check('the rest of that error is kept', 'example.test' in str(answer.get('error')), answer)

    held = {'gemini_api_key': 'other-key-01', 'account_keys': {'gemini_2': key}}
    shown = secret_redact.without_settings_keys(f'https://x.test/ws?key={key} is no URI', held)
    check('a second key of the same provider is masked too', key not in shown and 'x.test' in shown, shown)

use_transport(list_two)
answer = asyncio.run(provider_models.models_index('gemini', refresh=True))
check('the Gemini list still works', answer.get('models') == ['gemini-2.5-flash'], answer)
check('no settings masks nothing', secret_redact.without_settings_keys('abc', None) == 'abc')

print('\n' + (f'{len(failures)} FAILED: {failures}' if failures else 'all passed'))
raise SystemExit(1 if failures else 0)
