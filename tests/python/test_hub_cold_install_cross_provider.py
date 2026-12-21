"""A connector on its very first start has to survive all engines asking the hub at the same time.

Run with: python tests/run.py hub_cold_install_cross_provider
(no network; starts a small Python server of its own)

All brains talk to MCP connectors through one hub, each through its own entrance:
  - Claude Code, Codex, Grok, Antigravity post to /hub/mcp with a Bearer token and their own
    X-Naota-Mode (a chat turn sends "full", a Codex background job its own level such as "suggest");
  - the API engines (OpenRouter, Anthropic API...) call `mcp_hub.discover_all(mode)` in process.
Every entrance keeps a separate tool-list cache entry, so just after a restart all of them start
discovery of the same cold source over ONE pooled session. That is how an `npx -y` connector was
killed in the middle of its first install (see test_mcp_cold_install_not_killed), and an edit on
the Connections page (`invalidate_cache`) used to close it too.

Held in place here, with the real hub handler and a real stdio process: while the source is still
starting up, each engine gets a usable tool list without it and nothing kills the process; once it
is ready, each engine can call it; and the process was started exactly one time.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import glob
import json
import os
import sys
import tempfile
import time
from pathlib import Path

workdir = Path(tempfile.mkdtemp(prefix='naota-hub-cold-'))
for sub in ('state', 'brains/Brain Default/Naota', 'home'):
    (workdir / sub).mkdir(parents=True, exist_ok=True)
os.environ.update(
    NAOTA_STATE_DIR=str(workdir / 'state'),
    NAOTA_SESSIONS_DB=str(workdir / 'conversations.db'),
    BRAINS_DIR=str(workdir / 'brains'),
    HOME=str(workdir / 'home'),
    NAOTA_MCP_DISCOVER_TIMEOUT='0.4',
)

import httpx  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.routing import Route  # noqa: E402

import mcp_client  # noqa: E402
import mcp_hub  # noqa: E402
import mcp_store  # noqa: E402

SLOW_SERVER = str(Path(__file__).resolve().parent / '_slow_start_mcp_server.py')
MARKER_DIR = workdir / 'marker'
MARKER_DIR.mkdir()
# The pool closes its sessions in the background; give it this long before looking.
POOL_SETTLE_S = 0.5
failures = []


def check(label, passed, detail=''):
    note = f'  [{detail}]' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + note)
    if not passed:
        failures.append(label)


SLOW_SOURCE = {
    'id': 'slowsrc',
    'connector_id': 'custom',
    'label': 'slow source',
    'slug': 'slowsrc',
    'namespace': 'slowsrc',
    'transport': 'stdio',
    'url': '',
    'command': sys.executable,
    'args': [SLOW_SERVER, '--delay', '8.0', '--marker', str(MARKER_DIR)],
    'headers': {},
    'env': {},
    'internal': '',
    'secrets': {},
    'config': {},
    'perm': 'readonly',
    'deny_tools': [],
    'is_default': True,
    'enabled': True,
    'auth': None,
    'connector': {},
}
mcp_store.resolved = lambda enabled_only=True, *args, **kwargs: [dict(SLOW_SOURCE)]
mcp_store.list_connections = lambda *args, **kwargs: [dict(SLOW_SOURCE)]

hub_app = Starlette(routes=[Route('/hub/mcp', mcp_hub.handle_http, methods=['POST'])])
BEARER = {'Authorization': f'Bearer {mcp_hub.hub_token()}'}
# Headers exactly as each engine sends them (the mcp_hub config writers and aux_engine).
HTTP_ENGINES = {
    'claude-code chat': {'X-Naota-Mode': 'full', 'X-Naota-Engine': 'claude'},
    'codex background job': {'X-Naota-Mode': 'suggest'},
    'grok / antigravity job': {'X-Naota-Mode': 'auto'},
}
API_ENGINE = 'api engine (in-process)'
HANDSHAKE = {
    'protocolVersion': '2025-06-18',
    'capabilities': {},
    'clientInfo': {'name': 't', 'version': '1'},
}


async def rpc(client, headers, method, params=None, request_id=1):
    message = {'jsonrpc': '2.0', 'id': request_id, 'method': method}
    if params is not None:
        message['params'] = params
    reply = await client.post('/hub/mcp', json=message, headers={**BEARER, **headers})
    return reply.status_code, (reply.json() if reply.content else None)


def strip_brain_note(text):
    """The hub appends a brain note after a blank line; only the text before it matters here."""
    return text.split('\n\n(')[0]


def result_text(response):
    blocks = ((response or {}).get('result') or {}).get('content') or []
    return strip_brain_note(''.join(b.get('text', '') for b in blocks if isinstance(b, dict)))


async def call_tool(client, headers, name, arguments, request_id):
    params = {'name': name, 'arguments': arguments}
    _status, response = await rpc(client, headers, 'tools/call', params, request_id=request_id)
    return result_text(response)


def echo_names(names):
    return [name for name in names if name.endswith('__echo')]


def searched_tool_names(search_text):
    try:
        found = json.loads(strip_brain_note(search_text)).get('tools', [])
    except ValueError:
        return []
    return [tool.get('name', '') for tool in found]


async def echo_through_hub(client, headers):
    """Act like a model: find the echo tool of the source (listed or by lazy search), then call it."""
    status, listing = await rpc(client, headers, 'tools/list', request_id=2)
    listed = ((listing or {}).get('result') or {}).get('tools', [])
    direct = echo_names([tool['name'] for tool in listed])
    if direct:
        return status, await call_tool(client, headers, direct[0], {'text': 'hi'}, 3)
    query = {'query': 'echo slow source'}
    search_text = await call_tool(client, headers, 'naota_search_tools', query, 3)
    via_search = echo_names(searched_tool_names(search_text))
    if not via_search:
        return status, ''
    run_args = {'name': via_search[0], 'args': {'text': 'hi'}}
    return status, await call_tool(client, headers, 'naota_run_tool', run_args, 4)


async def api_engine_sees_echo(mode):
    _tools, routes = await mcp_hub.discover_all(mode, include_plugins=False)
    found = echo_names(routes)
    return bool(found), found


def started_markers():
    return sorted(glob.glob(str(MARKER_DIR / 'started.*')), key=os.path.getmtime)


def ready_markers():
    return glob.glob(str(MARKER_DIR / 'ready.*'))


def pid_from_marker(path):
    return int(path.rsplit('.', 1)[1])


def proc_state(pid):
    """The state letter Linux shows in /proc, or None where there is no /proc to read."""
    try:
        return Path(f'/proc/{pid}/stat').read_text().split(')')[-1].split()[0]
    except OSError:
        return None


def process_alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # A zombie still answers kill(0), so its state letter has to be looked at as well.
    return proc_state(pid) != 'Z'


def one_live_spawn():
    started = started_markers()
    return len(started) == 1 and process_alive(pid_from_marker(started[0]))


def every_engine_reached_echo(results):
    for engine, outcome in results.items():
        reached = outcome[0] if engine == API_ENGINE else outcome[1] == 'echo: hi'
        if not reached:
            return False
    return True


async def poll_engines_until_echo(client, limit_s=30):
    """Once the download is done, each engine's cache entry runs out and it asks again."""
    results = {}
    give_up_at = time.monotonic() + limit_s
    while time.monotonic() < give_up_at:
        mcp_hub._cache.clear()  # what the cache TTL expiring does, sessions stay open
        results = {
            engine: await echo_through_hub(client, headers)
            for engine, headers in HTTP_ENGINES.items()
        }
        results[API_ENGINE] = await api_engine_sees_echo('auto')
        if every_engine_reached_echo(results):
            return results
        await asyncio.sleep(0.3)
    return results


async def scenario():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=hub_app), base_url='http://hub.test'
    ) as client:
        # A restart: all engines connect while the source is still downloading.
        for headers in HTTP_ENGINES.values():
            await rpc(client, headers, 'initialize', HANDSHAKE)
        *http_listings, api_view = await asyncio.gather(
            *(
                rpc(client, headers, 'tools/list', request_id=2)
                for headers in HTTP_ENGINES.values()
            ),
            api_engine_sees_echo('full'),
        )
        check(
            'cold start: every HTTP engine still gets a tool list (no error, no hang)',
            all(
                status == 200 and (body or {}).get('result') is not None
                for status, body in http_listings
            ),
            [status for status, _body in http_listings],
        )
        check(
            'cold start: the API engine does not see the source yet', api_view[0] is False, api_view
        )
        await asyncio.sleep(POOL_SETTLE_S)
        check(
            'cold start: the source process is alive after every engine gave up on it',
            one_live_spawn(),
            started_markers(),
        )
        # Someone edits a connection while the source still downloads (Connections page, a pack
        # install), and the download has to live through it. Closing the source AFTER its handshake
        # is on purpose (the edit may be about it) and test_mcp_cold_install_not_killed covers that.
        # getattr keeps this file runnable (and red) on a tree that lacks the fix.
        still_starting = getattr(mcp_client.pool, 'is_starting_key', lambda key: False)
        # Not a result but a precondition: the edit has to arrive during the download. 8 s leaves
        # room for a slow, loaded CI machine; should even that run out, this line says so.
        check(
            'precondition: the source is still downloading when the connection edit lands',
            not ready_markers(),
            ready_markers(),
        )
        mcp_hub.invalidate_cache()
        await asyncio.sleep(POOL_SETTLE_S)
        check(
            'a connection edit (invalidate_cache) does not kill the downloading source',
            one_live_spawn() and still_starting('slowsrc'),
            started_markers(),
        )
        while still_starting('slowsrc'):
            await asyncio.sleep(0.1)
        check(
            'the source that survived the edit finished its download',
            len(ready_markers()) == 1,
            ready_markers(),
        )
        spawns_when_ready = len(started_markers())

        results = await poll_engines_until_echo(client)
        for engine in HTTP_ENGINES:
            outcome = results.get(engine, (0, ''))
            check(
                f'{engine}: calls the source once it is up',
                outcome[1] == 'echo: hi',
                results.get(engine),
            )
        check(
            'api engine (in-process): sees the source once it is up',
            results.get(API_ENGINE, (False,))[0] is True,
            results.get(API_ENGINE),
        )
        spawn_total = len(started_markers())
        # One extra start is allowed: the restart that the connection edit asked for.
        allowed = spawns_when_ready + (1 if spawns_when_ready == 1 else 0)
        check(
            'all engines together started it once more at most (the restart the edit asked for)',
            spawn_total == allowed and spawn_total <= 2,
            started_markers(),
        )
    await mcp_client.pool.close_all()


asyncio.run(scenario())
os.environ.pop('NAOTA_MCP_DISCOVER_TIMEOUT', None)

print()
if failures:
    print(f'RED {len(failures)}: ' + '; '.join(failures[:4]))
    raise SystemExit(1)
print('All green.')
