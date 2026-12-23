"""Looking up how a remote server signs in never leads into the owner's own network.

    python tests/run.py oauth_discovery_stays_outside      (no network: fake transport, fake DNS)

1. A public MCP server that names a private address as its sign-in server, or answers with a
   redirect to one, or lists a token or registration address there, gets no request sent there and
   offers no sign-in.
2. A public server with its sign-in on another public host works as before.
3. A server the owner runs at home or in the office, sign-in included, works as before.
4. A name that cannot be looked up is left to the request itself (a proxy may know it).
"""

import _paths  # noqa: F401
import asyncio, functools, os, sys, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-oauth-outside-')

import httpx  # noqa: E402
import oauth_mcp  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


PUBLIC, PRIVATE = {'151.101.1.1'}, {'10.0.0.5'}
DNS = {
    'mcp.shop.example': PUBLIC,
    'login.shop.example': PUBLIC,
    'inside.example': PRIVATE,
    'nas.home.example': PRIVATE,
    'sso.home.example': PRIVATE,
}


async def lookup(host):
    if host in ('10.0.0.5', '127.0.0.1'):
        return {host}
    return DNS[host]  # KeyError: unknown name


oauth_mcp._resolve = lookup
RealClient = httpx.AsyncClient


def sign_in_doc(host, **changes):
    return {
        'authorization_endpoint': f'https://{host}/authorize',
        'token_endpoint': f'https://{host}/token',
        'registration_endpoint': f'https://{host}/register',
        **changes,
    }


def discover(mcp_url, issuer, doc=None, redirect=None):
    """What `_discover` answers, and every host it sent a request to."""
    asked = []

    def server(request):
        asked.append(request.url.host)
        path = request.url.path
        if redirect and path == '/.well-known/oauth-authorization-server':
            if request.url.host != httpx.URL(redirect).host:
                return httpx.Response(302, headers={'location': redirect})
        if request.method == 'GET' and 'oauth-protected-resource' in path:
            return httpx.Response(200, json={'authorization_servers': [issuer]})
        if path == '/.well-known/oauth-authorization-server' and doc:
            if request.url.host in (httpx.URL(issuer).host, redirect and httpx.URL(redirect).host):
                return httpx.Response(200, json=doc)
        return httpx.Response(404)

    oauth_mcp.httpx.AsyncClient = functools.partial(
        RealClient, transport=httpx.MockTransport(server)
    )
    try:
        return asyncio.run(oauth_mcp._discover(mcp_url)), set(asked)
    finally:
        oauth_mcp.httpx.AsyncClient = RealClient


MCP = 'https://mcp.shop.example/mcp'
LOGIN = 'https://login.shop.example'
for issuer in ('https://inside.example', 'http://10.0.0.5:8080', 'http://127.0.0.1:7777'):
    host = httpx.URL(issuer).host
    found, asked = discover(MCP, issuer, sign_in_doc(host))
    expect(f'{issuer}: nothing is sent there', host not in asked, asked)
    expect(f'{issuer}: no sign-in is offered', found is None, found)

target = 'https://inside.example/.well-known/oauth-authorization-server'
found, asked = discover(MCP, LOGIN, sign_in_doc('inside.example'), redirect=target)
expect('a redirect inside is not followed', 'inside.example' not in asked, asked)
for field in ('token_endpoint', 'registration_endpoint'):
    doc = sign_in_doc('login.shop.example', **{field: 'http://10.0.0.5/x'})
    found, _ = discover(MCP, LOGIN, doc)
    expect(f'a {field} inside is refused', found is None, found)

found, asked = discover(MCP, LOGIN, sign_in_doc('login.shop.example'))
expect('sign-in on another public host works', bool(found) and 'login.shop.example' in asked, asked)
found, _ = discover(
    'http://nas.home.example:8000/mcp', 'http://sso.home.example', sign_in_doc('sso.home.example')
)
expect('a server at home signs in at home', bool(found), found)
found, _ = discover(MCP, 'https://unknown.example', sign_in_doc('unknown.example'))
expect('a name that cannot be looked up is still tried', bool(found), found)

if failures:
    print(f'\nFAIL - test_oauth_discovery_stays_outside: {failures}')
    sys.exit(1)
print('\nOK - test_oauth_discovery_stays_outside')
