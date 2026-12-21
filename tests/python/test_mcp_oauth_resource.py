"""A custom MCP's OAuth names the canonical resource and stays honest about a shared DCR client.

Run offline with: python tests/run.py mcp_oauth_resource

The official Spacemail MCP surfaced both problems. Its server answers at
https://mcp.spacemail.com/mcp, yet the protected resource metadata (RFC 9728) declares the
resource https://mcp.spacemail.com/. Naota used to put the transport URL into the RFC 8707
`resource` parameter, which the authorization server rejected with invalid_target. On top of
that, dynamic client registration returns a shared client ("starlight.mcp") whose list of
allowed callbacks does not include Naota's, so the provider sign-in page breaks and the user
never comes back.

What this file pins down:
  1. canonical_resource takes the declared resource only when it covers the MCP URL (same
     origin and a path prefix of it).
  2. _discover remembers the declared resource, start_auth sends it, and the code exchange and
     the refresh both repeat that exact value.
  3. When the registration answer lists redirect_uris without Naota's callback, the flow stops
     before any sign-in page and says why.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import contextlib
import os
import sys
import tempfile
import types
from unittest import mock
from urllib.parse import parse_qsl, urlparse

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-oauth-resource-')
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import oauth_mcp  # noqa: E402
import mcp_store  # noqa: E402
import secrets_store  # noqa: E402

LOADED_FOR_TOKEN_STORAGE = (secrets_store,)  # the OAuth module encrypts tokens through it

_fails = []


def check(label, passed, detail=''):
    suffix = f'  [{detail}]' if (detail and not passed) else ''
    print(f"{'ok   ' if passed else 'FAIL '}{label}{suffix}")
    if not passed:
        _fails.append(label)


MCP_URL = 'https://mcp.spacemail.com/mcp'
DECLARED = 'https://mcp.spacemail.com/'
CALLBACK = 'https://naota.example/connect/oauth/callback'
METADATA_URL = 'https://mcp.spacemail.com/.well-known/oauth-protected-resource'
AUTH_SERVER = 'https://id.example'

# == 1. canonical_resource ==
# Each row: what is being shown, the MCP URL, the declared resource, the resource Naota must use.
RESOURCE_CASES = [
    ('the declared origin resource covers /mcp', MCP_URL, DECLARED, DECLARED),
    (
        'a declared resource without a trailing slash still covers /mcp',
        MCP_URL,
        'https://mcp.spacemail.com',
        'https://mcp.spacemail.com',
    ),
    ('a declared resource equal to the URL is kept', MCP_URL, MCP_URL, MCP_URL),
    ('CANARY: no declared resource falls back to the URL', MCP_URL, '', MCP_URL),
    (
        'another host is refused (the grant must not name another site)',
        MCP_URL,
        'https://evil.example/',
        MCP_URL,
    ),
    ('another scheme is refused', MCP_URL, 'http://mcp.spacemail.com/', MCP_URL),
    ('a sibling path is refused', MCP_URL, 'https://mcp.spacemail.com/other', MCP_URL),
    (
        'a path that only shares a prefix is refused',
        'https://h.example/mcpx',
        'https://h.example/mcp',
        'https://h.example/mcpx',
    ),
    ('a fragment is dropped', MCP_URL, 'https://mcp.spacemail.com/#x', DECLARED),
    (
        'host case does not matter',
        MCP_URL,
        'https://MCP.Spacemail.com/',
        'https://MCP.Spacemail.com/',
    ),
]
for case_label, url, declared_resource, want in RESOURCE_CASES:
    check(case_label, oauth_mcp.canonical_resource(url, declared_resource) == want)


# == Stand-in network covering every OAuth request ==
def reply(status=200, body=None, headers=None):
    """Something shaped like an httpx response: status_code, headers and json()."""
    payload = body or {}
    return types.SimpleNamespace(status_code=status, headers=headers or {}, json=lambda: payload)


requests_sent = []  # (method, url, json body, form data)

DISCOVERY_DOCS = {
    METADATA_URL: {'resource': DECLARED, 'authorization_servers': [AUTH_SERVER]},
    f'{AUTH_SERVER}/.well-known/oauth-authorization-server': {
        'authorization_endpoint': f'{AUTH_SERVER}/authorize',
        'token_endpoint': f'{AUTH_SERVER}/token',
        'registration_endpoint': f'{AUTH_SERVER}/register',
    },
}
ISSUED_TOKENS = {'access_token': 'at-1', 'refresh_token': 'rt-1', 'expires_in': 3600}


class FakeAsyncClient(contextlib.AbstractAsyncContextManager):
    """Replaces httpx.AsyncClient; `registration` is what /register hands back."""

    registration = {}

    def __init__(self, *args, **kwargs):
        self.timeout = kwargs.get('timeout')

    async def __aexit__(self, *exc_info):
        return None

    async def post(self, url, **kwargs):
        requests_sent.append(('POST', url, kwargs.get('json'), kwargs.get('data')))
        if url == MCP_URL:
            www_auth = f'Bearer resource_metadata="{METADATA_URL}"'
            return reply(401, headers={'www-authenticate': www_auth})
        if url.endswith('/register'):
            return reply(201, self.registration)
        if url.endswith('/token'):
            return reply(200, ISSUED_TOKENS)
        return reply(404)

    async def get(self, url, **kwargs):
        requests_sent.append(('GET', url, None, None))
        doc = DISCOVERY_DOCS.get(url)
        return reply(404) if doc is None else reply(200, doc)


def network_with_registration(registration_answer):
    """Patch httpx.AsyncClient with a fake whose /register answers `registration_answer`."""
    client_cls = type(
        'RegisteringClient', (FakeAsyncClient,), {'registration': registration_answer}
    )
    return mock.patch.object(oauth_mcp.httpx, 'AsyncClient', client_cls)


def query_of(url):
    return dict(parse_qsl(urlparse(url).query))


def token_requests():
    picked = []
    for method, url, _body, form in requests_sent:
        if method == 'POST' and url.endswith('/token'):
            picked.append(form)
    return picked


def new_oauth_connection(label):
    spec = {'label': label, 'url': MCP_URL, 'auth': 'oauth'}
    return mcp_store.add_connection('custom', spec)


async def declared_resource_everywhere():
    # == 2. Discovery remembers the declared resource; authorize, token and refresh all send it ==
    with network_with_registration({}):
        discovered = await oauth_mcp._discover(MCP_URL)
    check(
        '_discover keeps the declared resource',
        (discovered or {}).get('_prm_resource') == DECLARED,
        discovered,
    )

    conn_id, error = new_oauth_connection('Mail')
    assert not error, error
    own_client = {'client_id': 'own-client', 'redirect_uris': [CALLBACK]}
    with network_with_registration(own_client):
        begun = await oauth_mcp.start_auth(conn_id, CALLBACK)
        sign_in_url = begun.get('url', '')
        check(
            'start_auth opens the sign-in page',
            begun.get('ok') and sign_in_url.startswith(f'{AUTH_SERVER}/authorize'),
            begun,
        )
        params = query_of(sign_in_url)
        check(
            'the authorize request names the canonical resource',
            params.get('resource') == DECLARED,
            params,
        )
        check('the client from DCR is used', params.get('client_id') == 'own-client', params)

        requests_sent.clear()
        finished = await oauth_mcp.handle_callback(params.get('state'), 'code-1')
        check('the callback stores a token', finished.get('ok'), finished)
        exchanged = token_requests()
        check(
            'the code exchange names the same resource',
            exchanged and exchanged[0].get('resource') == DECLARED,
            exchanged,
        )

        saved = oauth_mcp._load().get(conn_id) or {}
        requests_sent.clear()
        await oauth_mcp._refresh(conn_id, saved)
        refreshed = token_requests()
        first = refreshed[0] if refreshed else {}
        check(
            'the refresh names the same resource',
            bool(refreshed)
            and first.get('resource') == DECLARED
            and first.get('grant_type') == 'refresh_token',
            refreshed,
        )


async def shared_client_stops_early():
    # == 3. A shared client that does not allow Naota's callback stops before sign-in ==
    conn_id, error = new_oauth_connection('Mail 2')
    assert not error, error
    starlight = {
        'client_id': 'starlight.mcp',
        'redirect_uris': ['https://provider-app.example/callback'],
    }
    with network_with_registration(starlight):
        outcome = await oauth_mcp.start_auth(conn_id, CALLBACK)
    check(
        'a callback mismatch is reported, no sign-in URL',
        outcome.get('ok') is False and not outcome.get('url'),
        outcome,
    )
    check("the error names Naota's callback", CALLBACK in str(outcome.get('error')), outcome)
    leftover = oauth_mcp._load().get(conn_id) or {}
    check(
        'the shared client is not saved for the next attempt', leftover.get('client_id', '') == ''
    )

    bare_id, error = new_oauth_connection('Mail 3')
    with network_with_registration({'client_id': 'c3'}):
        bare = await oauth_mcp.start_auth(bare_id, CALLBACK)
    check(
        'CANARY: a DCR answer without redirect_uris still proceeds',
        bare.get('ok') and query_of(bare['url']).get('client_id') == 'c3',
        bare,
    )


async def oauth_flow():
    await declared_resource_everywhere()
    await shared_client_stops_early()


asyncio.run(oauth_flow())

if not _fails:
    print('\nOK - test_mcp_oauth_resource: all passed')
else:
    print(f'\n{len(_fails)} FAIL')
    sys.exit(1)
