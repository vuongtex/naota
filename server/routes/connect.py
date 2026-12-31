"""HTTP routes of the Connections page, plus the plugin pass-through under /ext and /.well-known.

Everything here was a block of main.py. It follows the rules in `routes/__init__.py`: no
`import main`, and the `register` call sits where the block used to be, because routes are
matched in the order they were added.

What the block needs from main.py comes in through `ConnectDeps`. main.py hands in lambdas, so
a test that swaps `main.<name>` still reaches the code below.

The router is called `app` on purpose. Tests find several handlers by the text of their
decorator (`@app.post` plus the path, /connect/relogin among them) in the main family source,
which joins main.py with the modules split out of it.
"""

import asyncio
import html as html_mod
import inspect
import json
import re
import shutil
import sys
from collections.abc import Awaitable, Callable
from typing import Any, NamedTuple

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

import config as cfgmod
import connect_health
import core_off
import cred_exchange  # signs in for the owner, e.g. App Password to a Google token
import localefmt
import mcp_catalog
import mcp_client
import mcp_hub
import mcp_store
import oauth_mcp
import plugins_host
import purge
import qr_login
import web_security
import winproc
import zalo_login

app = APIRouter()


class ConnectDeps(NamedTuple):
    """Helpers that stay in main.py because other parts of main (and tests) use them too."""

    has_browser_session: Callable[[Request], bool]
    runs_in_docker: Callable[[], bool]
    after_mcp_registry_change: Callable[[], None]
    track_shadow_task: Callable[[Any], None]
    write_codex_profile: Callable[[], Any]
    notify_owner: Callable[..., Awaitable[Any]]


_DEPS: ConnectDeps | None = None


def register(fastapi_app, deps: ConnectDeps) -> None:
    """Mount the routes. Called once, at the old spot of this block in main.py."""
    global _DEPS
    _DEPS = deps
    fastapi_app.include_router(app)


def _after_mcp_registry_change() -> None:
    _DEPS.after_mcp_registry_change()


def _error(vi: str, en: str, status: int) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en)}, status_code=status)


async def _ignore_failure(prefix: str, work) -> None:
    """Await `work`; when it fails, only a `<prefix><Kind>: <message>` line goes to stderr."""
    try:
        await work
    except Exception as failure:
        print(f'{prefix}{type(failure).__name__}: {failure}', file=sys.stderr)


async def _requested_id(request: Request) -> str:
    """The trimmed `id` of a JSON body, for the many calls that send nothing else."""
    return _trimmed(await request.json(), 'id')


def _trimmed(payload: dict, key: str) -> str:
    """A text field of a request body with the surrounding blanks cut, '' when missing."""
    return (payload.get(key) or '').strip()


def _blank_to_none(value):
    """A trimmed string, or None when nothing is left."""
    return (value or '').strip() or None


# ---- Plugin HTTP routes ----
# The core only passes the request on. plugins_host decides which routes exist, which are public
# and which must run without the owner's cookies.

_EXT_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']


def _without_cookies(request: Request) -> Request:
    """A copy of the request with every Cookie header removed."""
    kept = [pair for pair in request.scope.get('headers', []) if pair[0].lower() != b'cookie']
    return Request({**request.scope, 'headers': kept}, request.receive)


def _plugin_reply(result):
    """Map a plugin handler's return value to an HTTP response."""
    if isinstance(result, Response):
        return result
    if isinstance(result, (dict, list)):
        return JSONResponse(result)
    # Text is taken as a page; anything else (None included) means there is nothing to send.
    return HTMLResponse(result) if isinstance(result, str) else Response(status_code=204)


async def _run_plugin_handler(request: Request, plugin, handler, strip_cookies: bool):
    """Call one plugin HTTP handler, sync or async, and turn what it gives back into a response."""
    if strip_cookies:
        # Removed here instead of trusting the plugin to ignore them. These routes skip the CSRF
        # check, so a cookie left in place would let a foreign page act as the signed-in owner.
        request = _without_cookies(request)
    try:
        if inspect.iscoroutinefunction(handler):
            result = await handler(request, plugin.ctx)
        else:
            result = await asyncio.to_thread(handler, request, plugin.ctx)
    except Exception as crash:
        kind = type(crash).__name__
        print(f'[plugin-http] {plugin.slug}: {kind}: {crash}', file=sys.stderr)
        message = localefmt.chu(f'plugin {plugin.slug} lỗi: {kind}',
                                f'plugin {plugin.slug} failed: {kind}')
        return JSONResponse({'error': message}, status_code=500)
    return _plugin_reply(result)


def _not_found() -> JSONResponse:
    return JSONResponse({'error': 'not_found'}, status_code=404)


@app.api_route('/ext/{slug}', methods=_EXT_METHODS, include_in_schema=False)
@app.api_route('/ext/{slug}/{rest:path}', methods=_EXT_METHODS, include_in_schema=False)
async def plugin_http(request: Request, slug: str, rest: str = ''):
    found = plugins_host.tim_http(slug, rest, request.method)
    if not found:
        return _not_found()
    plugin, route = found
    # The outer gate lets API tokens through. A private plugin route still wants a browser
    # session, so a leaked token cannot open a plugin's settings page.
    private = not route['public'] and cfgmod.gate_active()
    if private and not _DEPS.has_browser_session(request):
        refusal = localefmt.chu('Trang này phải đăng nhập bằng trình duyệt.',
                                'This page requires signing in from a browser.')
        return JSONResponse({'error': refusal}, status_code=401)
    return await _run_plugin_handler(request, plugin, route['handler'], route['no_cookie'])


@app.get('/.well-known/{rest:path}', include_in_schema=False)
async def plugin_well_known(request: Request, rest: str):
    found = plugins_host.tim_well_known(rest.split('/', 1)[0])
    if not found:
        return _not_found()
    plugin, handler = found
    return await _run_plugin_handler(request, plugin, handler, True)


# ---- Built-in connectors and adding an account ----

def _connections_of(connector_id: str) -> list:
    """The saved connections made from one connector, as {id, label} pairs."""
    return [{'id': row['id'], 'label': row.get('label') or row['id']}
            for row in mcp_store.list_connections() if row.get('connector_id') == connector_id]


@app.post("/connect/core-toggle")
async def connect_core_toggle(request: Request):
    """Remove or reinstall one of Naota's built-in connectors.

    Removing never deletes files under `system/` (read-only in Docker, overwritten by
    `git pull` natively); the choice is kept in STATE_DIR so it survives updates (see
    `server/core_off.py`). Connections made from the connector are the user's data and stay:
    they become orphans that `mcp_store.resolved` refuses to dial, and are listed here so the
    page can ask once before removing.
    """
    sent = await request.json()
    connector_id = _trimmed(sent, 'id')
    if connector_id not in mcp_catalog.tat_ca():
        return _error('Không có connector này trong kho', 'This connector is not in the catalog', 400)
    removing = bool(sent.get('off'))
    linked = _connections_of(connector_id)
    if sent.get('plan'):
        # Only a preview: the page learns what would stop before it asks anything.
        return {"ok": True, "plan": True, 'connections': linked,
                'off': core_off.la_da_go('connectors', connector_id)}
    if removing and linked and not sent.get('confirm'):
        question = {'ok': False, 'need_confirm': True, 'connections': linked}
        return JSONResponse(question, status_code=409)
    try:
        core_off.dat('connectors', connector_id, removing)
    except (OSError, ValueError) as exc:
        return JSONResponse({'ok': False, 'error': str(exc)}, status_code=500)
    _after_mcp_registry_change()
    return {'ok': True, 'off': removing, "orphans": mcp_store.orphans()}


def _local_browser_blocker(request: Request):
    """Explain why a connector that signs in through a browser on this very machine cannot do it.

    workspace-mcp pins its OAuth callback to localhost:8000. Reached through a public domain, or
    running in Docker without port 8000 published, the sign-in ends in a refused connection.
    The answer carries `can_force`; None means nothing stands in the way.
    """
    browser_base = web_security.external_base(
        request.url.scheme,
        request.url.netloc,
        request.headers.get('x-forwarded-proto', ''),
        request.headers.get('x-forwarded-host', ''),
    )
    blocked = {"ok": False, "can_force": True}
    if not web_security.host_kieu_local(browser_base):
        return {**blocked, 'error': localefmt.chu(
            'Kết nối này chạy OAuth trên CHÍNH MÁY cài Naota (Google sẽ chuyển về localhost:8000), '
            'mà bạn đang mở Naota qua domain public - đăng nhập Google sẽ đứt giữa chừng với lỗi '
            'không kết nối được. Trên VPS hãy dùng thẻ Lịch và Gmail riêng (hai thẻ đó đăng nhập '
            'ngay trong dashboard). Nếu máy chạy Naota có màn hình và bạn sẽ bấm đồng ý trên đó, '
            'bấm Kết nối lần nữa.',
            'This connection runs OAuth on the SAME MACHINE Naota is installed on (Google '
            'redirects back to localhost:8000), but you are opening Naota through a public domain, '
            'so the Google sign-in will break halfway with a connection error. On a VPS, use the '
            'separate Calendar and Gmail cards (those two sign in right inside the dashboard). If '
            'the machine running Naota has a screen and you will click Allow there, click Connect '
            'again.')}
    if not _DEPS.runs_in_docker():
        return None
    # From inside a container the host's port mapping is invisible, so the one-time step
    # (docker-compose.google.yml) is spelled out here.
    return {**blocked, 'error': localefmt.chu(
        'Naota đang chạy trong Docker. Sau khi bấm đồng ý, Google chuyển trình duyệt về '
        'localhost:8000 trên máy bạn, nên container phải mở cổng 8000 (chỉ cho chính máy này). '
        'Làm một lần trong thư mục Naota: docker compose -f docker-compose.yml -f '
        'docker-compose.google.yml up -d. Đã làm rồi thì bấm Kết nối lần nữa.',
        'Naota is running in Docker. After you click Allow, Google sends the browser back to '
        'localhost:8000 on your computer, so the container must publish port 8000 (to this '
        'computer only). Do it once in the Naota folder: docker compose -f docker-compose.yml '
        '-f docker-compose.google.yml up -d. If you already did, click Connect again.')}


@app.post('/connect/add')
async def connect_add(request: Request):
    """Add an account to a catalog connector, verify it at once, and keep nothing that fails.

    Verification calls the connector's check tool and, when available, takes the shop name
    as the label; a wrong key deletes the half-made connection.
    """
    data = await request.json()
    connector_id = _trimmed(data, 'connector_id')
    connector = mcp_catalog.get(connector_id)
    if (connector or {}).get('needs_local_browser') and not data.get("force"):
        blocked = _local_browser_blocker(request)
        if blocked:
            return blocked
    # Gmail may reuse the client fields of a Calendar connection. The copy is made here, on the
    # server, so secrets never travel back to the browser.
    fields = mcp_store.reuse_client_fields(connector, data.get('fields') or {},
                                           _trimmed(data, 'reuse_from'))
    # A connector with auth.exchange trades what was typed for something else (Google Keep turns
    # an app password into a master token). That is network work, so it runs in a thread.
    fields, refused = await asyncio.to_thread(cred_exchange.run, mcp_catalog.get(connector_id),
                                              fields)
    if refused:
        return {'ok': False, 'error': refused}
    label = _trimmed(data, 'label')
    conn_id, refused = mcp_store.add_connection(connector_id, {'label': label, 'fields': fields})
    if refused:
        return {'ok': False, 'error': refused}
    check = await mcp_hub.validate_connection(conn_id)
    if not check.get('ok'):
        mcp_store.delete_connection(conn_id)
        return {'ok': False,
                'error': check.get('error') or localefmt.chu('Không kết nối được', 'Could not connect')}
    if check.get('label') and not label:
        mcp_store.update_connection(conn_id, {'label': check['label']})
    _after_mcp_registry_change()
    if _is_custom_api(conn_id):
        # A custom API connection maps its API description in the background (api_map.py). The
        # account menu shows how many endpoints it found once that is done.
        _DEPS.track_shadow_task(_api_map().import_for_connection(conn_id, new=True))
    saved = mcp_store.get_connection(conn_id) or {}
    return {'ok': True, 'id': conn_id, 'label': saved.get('label'), 'tools': check.get('tools', 0)}


# ---- Custom API connections: their API map ----

def _api_map():
    """api_map is imported on first use only: most installs never build a custom API card."""
    import api_map
    return api_map


# Ids whose API map is refreshing at this moment, so a connection never runs two at once.
_API_MAP_REFRESHING: set[str] = set()


def _is_custom_api(conn_id) -> bool:
    """True for a connection built with the custom API card (catalog `internal` http_api)."""
    saved = mcp_store.get_connection(str(conn_id or '').strip())
    return bool(saved) and bool(mcp_catalog.is_api_gateway(mcp_catalog.get(saved.get('connector_id'))))


def _remap_if_moved(conn_id: str, before: dict) -> None:
    """Read a custom API's description again once its base URL or docs link has changed."""
    import http_api_mcp
    old = before or {}
    new = mcp_store.connection_secrets(conn_id) or {}
    if all(str(old.get(key) or '').strip() == str(new.get(key) or '').strip()
           for key in ('base_url', 'docs_url')):
        return
    # A new host is a new API: the key format guessed for the old one goes, and the fresh import
    # may guess another.
    other_host = http_api_mcp._base(old)[1] != http_api_mcp._base(new)[1]
    if other_host:
        _api_map().stop_applying(conn_id)
    _DEPS.track_shadow_task(_api_map().import_for_connection(conn_id, new=other_host))


def _not_custom_api() -> dict:
    """Answer for API-map calls on a connection that is not a custom API card."""
    return {'ok': False, 'error': localefmt.chu('Kết nối này không phải thẻ API tuỳ chỉnh.',
                                                'This connection is not a custom API connection.')}


@app.get('/connect/api-map')
async def connect_api_map(id: str = ''):
    """API map status for the account menu: endpoints, verified ones, key host, key hint. No secrets."""
    if not _is_custom_api(id):
        return _not_custom_api()
    return {'ok': True, **await asyncio.to_thread(_api_map().status, id.strip())}


@app.post('/connect/api-map/refresh')
async def connect_api_map_refresh(request: Request):
    """Re-read the API description; for an existing connection the key format stays a hint."""
    conn_id = str((await request.json()).get('id') or '').strip()
    if not _is_custom_api(conn_id):
        return _not_custom_api()
    if conn_id in _API_MAP_REFRESHING:
        busy = localefmt.chu('Đang làm mới bản đồ API của kết nối này.',
                             "This connection's API map is being refreshed.")
        return {'ok': False, 'busy': True, 'error': busy}
    _API_MAP_REFRESHING.add(conn_id)
    try:
        return await _api_map().import_for_connection(conn_id, new=False)
    finally:
        _API_MAP_REFRESHING.discard(conn_id)


# ---- Testing a connection and its health light ----

@app.post('/connect/test')
async def connect_test(request: Request):
    conn_id = await _requested_id(request)
    outcome = await mcp_hub.validate_connection(conn_id)
    # The chip turns green with the test instead of at the next sweep. A key the real call refused
    # stays red: a bare ping only lists tools, which some servers allow with any key.

    async def refresh_light():
        if not await connect_health.note_key_check(conn_id, outcome):
            await connect_health.check_by_id(conn_id)

    await _ignore_failure('[connect test] health: ', refresh_light())
    return outcome


@app.get('/connect/health')
async def connect_health_all():
    """Health of every connection (kept by connect_health's sweep) plus the engine lights.

    A connection never checked is simply absent, which the page shows as unknown.
    """
    return {'health': connect_health.snapshot(), 'engines': connect_health.engines_snapshot()}


@app.post('/connect/health/check')
async def connect_health_check(request: Request):
    """Check one connection now (the test/refresh button on an account chip)."""
    conn_id = await _requested_id(request)
    # Someone pressed the button, so a card with a real `validate` call gets that call: a ping
    # lists tools even for a wrong key on some servers. The background sweep keeps the free ping.
    saved = mcp_store.get_connection(conn_id) or {}
    if ((mcp_catalog.get(saved.get('connector_id')) or {}).get('validate') or {}).get('tool'):
        outcome = await mcp_hub.validate_connection(conn_id)
        refused = await connect_health.note_key_check(conn_id, outcome)
        if refused:
            return {**refused, 'ok': False}
    state = await connect_health.check_by_id(conn_id)
    return {'ok': state.get('ok', False), **state}


# ---- Substack: user id from a handle ----

def _substack_failure(vi: str, en: str) -> dict:
    """A localized failure answer for the Substack user id lookup."""
    return {'ok': False, 'error': localefmt.chu(vi, en)}


def _substack_handle(raw: str) -> str:
    """Pull a Substack handle out of a pasted profile link, `@handle` or bare handle."""
    hit = re.search(r'@([A-Za-z0-9_-]+)', raw) or re.search(r'substack\.com/([A-Za-z0-9_-]+)', raw)
    return (hit.group(1) if hit else raw).lstrip('@').strip().strip('/')


def _publication_link(publication: dict) -> str:
    """Where a publication lives: its own domain when it has one, else its substack.com address."""
    if publication.get('custom_domain'):
        return f"https://{publication['custom_domain']}"
    if publication.get('subdomain'):
        return f"https://{publication['subdomain']}.substack.com"
    return ''


def _substack_publications(profile: dict) -> list:
    """Distinct publication links of a Substack profile, custom domain first."""
    found = {}
    for membership in profile.get('publicationUsers') or []:
        publication = membership.get('publication') or {}
        link = _publication_link(publication)
        if link and link not in found:
            found[link] = publication.get('name') or publication.get('subdomain') or ''
    return [{'name': name, 'url': link} for link, name in found.items()]


async def _substack_profile_body(handle: str) -> bytes:
    """Raw answer of Substack's public profile API for one handle."""
    url = f'https://substack.com/api/v1/user/{handle}/public_profile'
    # Cloudflare turns httpx away by its TLS fingerprint and lets curl in; curl comes with Windows
    # and with the Docker image. The handle was checked by the caller and travels as its own
    # argument, with no shell in between, so it can neither inject a command nor point elsewhere.
    curl = await asyncio.to_thread(shutil.which, 'curl') or 'curl'
    pipe = asyncio.subprocess.PIPE
    child = await asyncio.create_subprocess_exec(
        curl, '-s', '--max-time', '12', '-A', 'Mozilla/5.0', '-H', 'accept: application/json', url,
        stdout=pipe, stderr=pipe, **winproc.kwargs_no_window())
    answer, _ = await asyncio.wait_for(child.communicate(), timeout=15)
    return answer


@app.get('/connect/substack/resolve-uid')
async def connect_substack_resolve_uid(q: str = Query('')):
    """Find a Substack account's user id (and publication links) from a handle or profile link.

    Profile links now look like substack.com/@handle without the number, so the Docs page
    helper calls this route, which asks Substack's public API (no Substack sign-in, no
    secrets). The route still sits behind Naota's own sign-in.
    """
    text = (q or '').strip()
    old_style = re.search(r'/profile/(\d{3,})', text)
    if old_style:
        # An old /profile/<id>-name link already holds the id.
        return {'ok': True, 'user_id': int(old_style.group(1)), 'name': '', 'publications': []}
    handle = _substack_handle(text)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', handle):
        return _substack_failure(
            'Handle không hợp lệ. Dán link trang Hồ sơ (vd substack.com/@ten) hoặc chính handle.',
            'Invalid handle. Paste the Profile page link (e.g. substack.com/@name) or the handle itself.')
    try:
        raw = await _substack_profile_body(handle)
    except Exception as failure:
        kind = type(failure).__name__
        return _substack_failure(
            f'Không gọi được Substack ({kind}). Dùng Cách B (Console) nếu vẫn lỗi.',
            f'Could not reach Substack ({kind}). Use Method B (Console) if it keeps failing.')
    try:
        profile = json.loads(raw.decode('utf-8', 'replace'))
    except Exception:
        return _substack_failure(
            f"Không đọc được hồ sơ '{handle}'. "
            'Kiểm tra lại handle, hoặc dùng Cách B (Console).',
            f"Could not read the profile '{handle}'. Check the handle, or use Method B (Console).")
    if isinstance(profile, dict) and profile.get('error'):
        problem = profile.get('error')
        return _substack_failure(f"Substack: {problem} - kiểm tra lại handle '{handle}'.",
                                 f"Substack: {problem} - check the handle '{handle}'.")
    if not profile.get('id'):
        return _substack_failure('Hồ sơ Substack không trả về id.', 'The Substack profile returned no id.')
    return {'ok': True, 'user_id': profile.get('id'), 'name': profile.get('name') or '',
            'handle': handle, 'publications': _substack_publications(profile)}


# ---- Editing, switching and removing a connection ----

@app.post('/connect/update')
async def connect_update(request: Request):
    sent = await request.json()
    # A Google connection's "change key" form may borrow the key of another connection of the
    # same family. The browser only names that donor; the copy is made here.
    donor = _trimmed(sent, 'reuse_from')
    if donor and sent.get('id'):
        current = mcp_store.get_connection(sent.get('id')) or {}
        connector = mcp_catalog.get(current.get('connector_id'))
        borrowed = mcp_store.reuse_client_fields(connector, sent.get('fields') or {}, donor)
        sent = {**sent, 'fields': borrowed}
    conn_id = str(sent.get('id') or '').strip()
    custom_api = _is_custom_api(conn_id)
    before = (mcp_store.connection_secrets(conn_id) or {}) if custom_api else {}
    done = mcp_store.update_connection(sent.get('id'), sent)
    mcp_hub.invalidate_cache()
    if done and custom_api:
        _remap_if_moved(conn_id, before)
    return {'ok': done}


@app.post('/connect/toggle')
async def connect_toggle(request: Request):
    state = mcp_store.toggle_connection((await request.json()).get('id'))
    _after_mcp_registry_change()
    return {'ok': state is not None, 'enabled': state}


@app.get("/connect/purge-plan")
async def connect_purge_plan(id: str = Query('')):
    """What deleting this connection would remove; the confirmation dialog is drawn from it.

    Kept next to the deletion itself (purge.py) so the warning can never drift from what the
    delete really does.
    """
    return purge.plan_connection((id or '').strip())


@app.post("/connect/delete")
async def connect_delete(request: Request):
    """Delete a connection and every trace it left; all clean-up lives in `server/purge.py`.

    Add new clean-up steps there, not here, so exactly one place knows what a connection can
    leave behind (child processes, its connector-home folder, capability records...).
    """
    sent = await request.json()
    report = await purge.purge_connection(
        _trimmed(sent, 'id'),
        mode='hard' if sent.get('hard') else 'trash',
        purge_audit=bool(sent.get('purge_audit')),
    )
    if report.get('ok'):
        _DEPS.write_codex_profile()
    return report


@app.post("/connect/relogin")
async def connect_relogin(request: Request):
    """Throw away a token the connector caches outside Naota (workspace-mcp), keeping the connection.

    Reconnecting such a connector only re-saves the client id and secret; the child server
    already holds credentials on disk and never reopens Google's sign-in, so a token granted
    too few scopes would stay that way. After clearing it, the next tool call opens the
    browser to ask for the current scopes.
    """
    conn_id = await _requested_id(request)
    if not conn_id:
        return _error('Thiếu id kết nối', 'Missing connection id', 400)
    cleared = mcp_store.forget_cred_dir_by_id(conn_id)
    # The running child still has the old token in memory, so it goes too.
    mcp_client.pool.invalidate(conn_id)
    mcp_hub.invalidate_cache()
    connect_health.forget(conn_id)
    if not cleared:
        return {'ok': True, 'cleared': cleared, 'message': localefmt.chu(
            'Kết nối này không tự giữ token riêng, hoặc chưa từng đăng nhập.',
            'This connection keeps no token of its own, or was never signed in.')}
    return {'ok': True, 'cleared': cleared, 'message': localefmt.chu(
        'Đã xoá đăng nhập Google cũ. Nhờ Naota làm một việc bất kỳ với nguồn này, '
        'trình duyệt trên máy chạy Naota sẽ mở để bạn cấp lại quyền.',
        'The old Google sign-in was removed. Ask Naota to do anything with this source and '
        'the browser on the machine running Naota will open so you can grant access again.')}


@app.post('/connect/default')
async def connect_default(request: Request):
    return {'ok': mcp_store.set_default((await request.json()).get('id'))}


@app.get('/connect/audit')
async def connect_audit(limit: int = Query(80), id: str = Query('')):
    rows = mcp_hub.audit_tail(limit=min(int(limit or 80), 500), conn_id=id or None)
    return {'entries': rows}


@app.get('/connect/result-stats')
async def connect_result_stats(days: int = Query(7)):
    """Sizes of tool results and how much of them reached the model (tool_result_shaper)."""
    return await asyncio.to_thread(mcp_hub.result_size_stats, days)


# ---- QR sign-in: Zalo, and connectors that declare `auth.login` (a Store pack, say) ----

def _qr_state_seen(state: dict) -> dict:
    """Wire the new account into MCP as soon as a QR sign-in says it is done."""
    if state.get('state') == 'done':
        _after_mcp_registry_change()
    return state


@app.post('/connect/zalo/start')
async def connect_zalo_start(request: Request):
    data = await request.json()
    return zalo_login.start(label=_blank_to_none(data.get('label')),
                            conn_id=_blank_to_none(data.get("conn_id")))


@app.get('/connect/zalo/status')
async def connect_zalo_status(sid: str = Query(...)):
    return _qr_state_seen(zalo_login.status(sid))


@app.post('/connect/zalo/cancel')
async def connect_zalo_cancel(request: Request):
    return zalo_login.cancel((await request.json()).get('sid'))


@app.post('/connect/qr/start')
async def connect_qr_start(request: Request):
    sent = await request.json()
    connector_id = str(sent.get('connector_id') or '').strip()
    return await asyncio.to_thread(qr_login.start, connector_id, _blank_to_none(sent.get('label')),
                                   _blank_to_none(sent.get('conn_id')))


@app.get('/connect/qr/status')
async def connect_qr_status(sid: str = Query(...)):
    return _qr_state_seen(qr_login.status(sid))


@app.post('/connect/qr/cancel')
async def connect_qr_cancel(request: Request):
    return qr_login.cancel(str((await request.json()).get('sid') or ''))


# ---- Standard MCP OAuth: Naota holds the token, no terminal involved ----

def _pending_oauth_connection(connector_id: str):
    """An unfinished OAuth connection of this connector (no token yet), if one exists."""
    return next((row for row in mcp_store.list_connections()
                 if row.get('connector_id') == connector_id and row.get('auth') == 'oauth'
                 and not oauth_mcp.status(row['id']).get('connected')), None)


def _oauth_open_failed(result: dict) -> str:
    """Error text when the provider's sign-in page could not be opened."""
    return result.get('error') or localefmt.chu('Không mở được trang đăng nhập.',
                                                'Could not open the sign-in page.')


def _oauth_connection_for(sent: dict, fields: dict):
    """(id, error) of the connection a sign-in runs for: the one named, a pending one, or a new one."""
    # Repeated clicks reuse the connector's unfinished OAuth connection instead of piling up
    # empty ones. Client fields typed this time replace the saved ones.
    conn_id = sent.get('id')
    connector_id = sent.get('connector_id')
    if not conn_id and connector_id:
        waiting = _pending_oauth_connection(connector_id)
        if waiting is None:
            return mcp_store.add_connection(connector_id, {
                'label': _trimmed(sent, 'label'), 'auth': 'oauth', 'fields': fields})
        conn_id = waiting['id']
    if conn_id and fields:
        mcp_store.update_connection(conn_id, {'fields': fields})
    return conn_id, None


def _drop_unsigned(conn_id, result: dict) -> dict:
    """Answer for a sign-in page that would not open, leaving no signed-out shell on the page."""
    # A hand-typed custom URL connection stays, back on header auth, so Reconnect reopens the
    # form with what the owner typed. Any other connection without a token goes.
    if (mcp_store.get_connection(conn_id) or {}).get('connector_id') == 'custom':
        mcp_store.update_connection(conn_id, {'auth': 'header'})
        answer = {'ok': False, 'id': conn_id, 'auth': 'header'}
    else:
        oauth_mcp.forget(conn_id)
        connect_health.forget(conn_id)
        mcp_store.delete_connection(conn_id)
        answer = {'ok': False}
    mcp_hub.invalidate_cache()
    return {**answer, 'error': _oauth_open_failed(result)}


@app.post('/connect/oauth/start')
async def connect_oauth_start(request: Request):
    sent = await request.json()
    # Providers without dynamic registration (Google) need a client id and secret from the
    # owner; Meta needs none. They can also be copied here from another Google connection.
    typed = {name: value for name, value in (sent.get('fields') or {}).items() if value}
    connector = mcp_catalog.get((sent.get('connector_id') or '').strip())
    typed = mcp_store.reuse_client_fields(connector, typed, _trimmed(sent, 'reuse_from'))
    conn_id, refused = _oauth_connection_for(sent, typed)
    if refused:
        return {'ok': False, 'error': refused}
    # `enable` comes from the Sign in button of a connection that stays off until it has signed
    # in (naota_add_mcp). The callback is the return address the browser sees: behind a reverse
    # proxy that means following X-Forwarded-Proto/Host, or providers refuse an http:// callback.
    later = {'enable': True} if sent.get('enable') else None
    url, headers = request.url, request.headers
    callback = web_security.external_base(
        url.scheme, url.netloc,
        headers.get('x-forwarded-proto', ''), headers.get('x-forwarded-host', ''),
    ) + '/connect/oauth/callback'
    result = await oauth_mcp.start_auth(conn_id, callback, after=later)
    if not result.get('ok') and conn_id and not oauth_mcp.status(conn_id).get('connected'):
        return _drop_unsigned(conn_id, result)
    result['id'] = conn_id
    if conn_id and not result.get('ok'):
        result['auth'] = (mcp_store.get_connection(conn_id) or {}).get('auth')
    return result


def _signed_in_text(name: str, check: dict, level: str) -> str:
    """The chat notice after a sign-in: on and how many tools, or still failing and why."""
    if check.get('ok'):
        tools = check.get('tools', 0)
        vi = (f"Đã đăng nhập xong '{name}': kết nối đang bật, thấy {tools} tool, "
              f'mức quyền {level}. Xem ở trang Kết nối.')
        en = (f"Signed in to '{name}': the connection is on with {tools} tools, "
              f'permission level {level}. See the Connections page.')
    else:
        problem = check.get('error')
        vi = (f"Đã đăng nhập '{name}' nhưng thử kết nối vẫn lỗi: "
              f"{problem or 'không rõ lý do'}. Xem ở trang Kết nối.")
        en = (f"Signed in to '{name}' but the connection test still fails: "
              f"{problem or 'unknown reason'}. See the Connections page.")
    return localefmt.chu(vi, en)


async def _tell_requesting_chat(conn_id, after):
    """Tell the chat that asked for this connection (naota_add_mcp) how the sign-in went."""
    saved = mcp_store.get_connection(conn_id) or {}
    check = await mcp_hub.validate_connection(conn_id)
    text = _signed_in_text(saved.get('label') or conn_id, check, saved.get('perm') or 'readonly')
    await _DEPS.notify_owner(after['chat'], text, kind='answer',
                             label=localefmt.chu('Kết nối', 'Connections'),
                             source='connect', brain=str(after.get('brain') or ''))


async def _name_new_account(result: dict) -> None:
    """Give a freshly signed-in account a name, as the paste-key flow does.

    Only on the first sign-in and only while the label is still a default one, so a name the
    owner picked survives signing in again. The email in Google's id_token wins over a
    validate call.
    """
    conn_id = result.get('conn_id')
    saved = mcp_store.get_connection(conn_id) or {}
    connector = mcp_catalog.get(saved.get('connector_id')) or {}
    still_default = saved.get('label') in ('', None, connector.get('name'), saved.get('connector_id'))
    if not (conn_id and result.get('first_auth', True) and still_default):
        return
    name = result.get('email') or (await mcp_hub.validate_connection(conn_id)).get('label') or ''
    if name:
        mcp_store.update_connection(conn_id, {'label': name})


async def _finish_oauth(state, code, error='', error_description=''):
    """Turn the provider's answer into a saved sign-in, then do everything that follows it.

    Both the browser callback and a pasted loopback address end here: switch the connection on,
    refresh its light, name it, tell the chat that asked. A refusal at the consent step (such as
    invalid_scope) comes without a code; oauth_mcp may then offer a `retry_url` that leaves the
    refused scope out, and that answer goes back unchanged.
    """
    result = await oauth_mcp.handle_callback(state, code, error, error_description)
    mcp_hub.invalidate_cache()
    if result.get('retry_url') or not result.get('ok'):
        return result
    conn_id = result.get('conn_id')
    after = result.get('after') or {}
    if after.get('enable') and conn_id:
        # The connection was left off until a sign-in link sent in chat brought its token.
        mcp_store.update_connection(conn_id, {'enabled': True})
        mcp_hub.invalidate_cache()
    _DEPS.write_codex_profile()
    # The light is checked now instead of at the next sweep.
    await _ignore_failure('[oauth health] ', connect_health.check_by_id(conn_id))
    try:
        await _name_new_account(result)
    except Exception as exc:
        print(f'[oauth label] {exc}')
    if after.get('chat'):
        # Never raises: the browser tab already says the sign-in worked, and a lost notice must
        # not turn that page into an error.
        await _ignore_failure('[oauth report] ', _tell_requesting_chat(conn_id, after))
    return result


_OAUTH_CONNECTED = (
    '<h2>✓ Đã kết nối thành công</h2><p>Đóng tab này và quay lại Naota, '
    'bấm Làm mới ở trang Kết nối.</p>',
    '<h2>✓ Connected successfully</h2><p>Close this tab, go back to Naota and click '
    'Refresh on the Connections page.</p>',
)
_OAUTH_RESULT_PAGE = (
    "<html><body style='font-family:sans-serif;background:#111;color:#eee;"
    "text-align:center;padding-top:80px'>{inner}</body></html>"
)


@app.get('/connect/oauth/callback')
async def connect_oauth_callback(state: str = Query(''), code: str = Query(''),
                                 error: str = Query(''), error_description: str = Query('')):
    outcome = await _finish_oauth(state, code, error, error_description)
    if outcome.get('retry_url'):
        return RedirectResponse(url=outcome['retry_url'], status_code=302)
    if outcome.get('ok'):
        inner = localefmt.chu(*_OAUTH_CONNECTED)
    else:
        # The reason can be the provider's error_description, taken straight from the URL, so
        # it is escaped before it goes into the page.
        reason = html_mod.escape(str(outcome.get('error', '')))
        inner = localefmt.chu('<h2>⚠ Kết nối thất bại</h2>', '<h2>⚠ Connection failed</h2>')
        inner += f'<p>{reason}</p>'
    return HTMLResponse(_OAUTH_RESULT_PAGE.format(inner=inner))


@app.post("/connect/oauth/paste")
async def connect_oauth_paste(request: Request):
    """Complete a sign-in that the provider sent back to the loopback address (oauth_mcp.loopback_redirect).

    That page never loads in the browser, so the owner copies its address and pastes it here. The `state` in it is
    unguessable and must belong to a sign-in this Naota started and is still waiting for."""
    pasted = (await request.json()).get('url')
    state, code, error, desc = oauth_mcp.parse_return_address(pasted)
    if not (state and (code or error)):
        return {'ok': False, 'error': localefmt.chu(
            'Địa chỉ vừa dán không có mã đăng nhập. Sao chép TOÀN BỘ địa chỉ trên thanh địa '
            'chỉ của trang bắt đầu bằng http://127.0.0.1 (có đoạn code=... và state=...) rồi '
            'dán lại.',
            'The pasted address holds no sign-in code. Copy the WHOLE address from the address '
            'bar of the page that starts with http://127.0.0.1 (it has code=... and state=...) '
            'and paste it again.')}
    if not oauth_mcp.awaits_paste(state):
        return {'ok': False, 'error': localefmt.chu(
            'Lượt đăng nhập này không còn chờ (hết hạn sau 10 phút, đã xong, hoặc là của lần '
            'bấm khác). Bấm Đăng nhập lại để bắt đầu lượt mới.',
            'This sign-in is no longer waiting (it expires after 10 minutes, already finished, '
            'or belongs to another try). Press Sign in again to start a new one.')}
    outcome = await _finish_oauth(state, code, error, desc)
    return {'ok': bool(outcome.get('ok')), 'conn_id': outcome.get('conn_id') or '',
            'retry_url': outcome.get('retry_url') or '', 'error': str(outcome.get('error') or '')}
