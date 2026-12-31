"""The doors in front of every request Naota serves: which paths are open, the CSRF gate, the
pieces of the sign-in gate, API tokens, and the dashboard's minified static files.

main.py still attaches each middleware itself, in the order it always had (Starlette runs the last
one added first), and keeps `_auth_guard` because tests swap `_token_ok` and `_session_cookie`
there. One name the gates need, `_local_tool_call`, belongs to the sign-in routes further down in
main.py, so it is reached through `GuardDeps` and looked up on each call."""
import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers

import config as cfgmod   # the gate switch, sessions and API tokens
import plugins_host       # plugin routes that are public or cookie-free by their own declaration
import security_log       # the real caller address, and "last active" per device
import static_bundle      # the startup scripts served as one file from memory
import tinh_gon           # minified .js/.css, cached on disk per file version
import web_security       # Origin/Host rules against CSRF and DNS rebinding


class GuardDeps(NamedTuple):
    """main.py names the gates call, looked up on each call rather than captured."""

    local_tool_call: Callable    # main._local_tool_call, defined with the sign-in routes


_deps: GuardDeps | None = None


def configure(deps: GuardDeps) -> None:
    global _deps
    _deps = deps


def _local_tool_call(request):
    return _deps.local_tool_call(request)


# ---- What may be reached without a session ----
# Prefixes keep their trailing slash on purpose. The gate tests `path.startswith(prefix)`, so a bare
# "/s" would open /settings, /skills, /sessions, /stt and every other route that starts with an "s"
# (test_share_link.py pins that one character). The 2026-11-05 audit caught "/static" and "/health"
# written without it, and the second one exposed /health/loop with its stack traces and paths: the
# probe is now an exact path.
_AUTH_PUBLIC_PREFIX = (
    "/static/",   # the dashboard's own files
    "/s/",        # public share links
    "/hooks/",    # webhook triggers outside systems call with no cookie; each checks its own secret
                  # in webhook_triggers.accept()
    "/staff/",    # staff accounts: their own cookie, checked by people_gate.py before the request gets here
)
# Exact paths, in four groups:
# - the public auth routes (status, login, setup), named one by one: the whole /auth prefix is NOT public, /auth/disable and
#   /auth/logout need a session; robots.txt, which crawlers ask before any session (bot_shield.py);
# - what the sign-in screen shows before anyone signs in (brand logo, theme, tab picture), /tls-check that
#   Caddy asks before issuing a certificate, and the two questions a sign-in page opened by IP asks
#   about a verified https link (the answers give away only that link and a random id);
# - the hub, which the Claude CLI and Codex call with their own hub bearer, never a cookie, and the
#   OAuth callback, which is just the provider sending the browser back;
# - webhooks and callbacks of the chat platforms (below).
# Meta calls its webhooks without a cookie: the WhatsApp GET is the verify-token handshake and every
# POST must carry a good X-Hub-Signature-256 under a known app secret, checked in the route (Messenger
# the same, against its accounts' secrets). Facebook sends the browser back to the Messenger callback
# after login, checked by the unguessable `state` of an authenticated /messenger/oauth/start, and Meta
# must read the privacy page before the app may go Live. Threads: the webhook (signature checked in the
# route), the login callback (state checked) and the two callbacks its use case requires. Zalo OA is
# verified in the route by X-ZEvent-Signature under the OA accounts' secret keys, and its OAuth v4
# callback by the `state` of an authenticated /zalo-oa/oauth/start. /zalo/push (2026-11-10): naota-zalo
# on this machine announcing a personal Zalo message; the route takes only direct local calls with
# this process's own bearer (zalo_push.token_ok). WeChat checks the URL with a GET and delivers a
# follower's message with a POST, both signed with Naota's own token. Last, one of the owner's own
# servers talking to a Chatbot: the route checks the source address and the key of an internal API
# channel account (channels/api.py); that key opens only this path and an API token does not open it.
# /script-inbox: a script job reading customer chats, only from this machine and only with the key of
# a run that is still going (script_inbox.py); its /allow switch needs a session.
_AUTH_PUBLIC_EXACT = (
    "/", "/staff", "/favicon.ico", "/health", "/auth/status", "/auth/login", "/auth/setup", "/robots.txt",
    "/brand-logo", "/brand-theme.css", "/tls-check", "/pet-icon",
    "/domain/auto", "/domain/whoami", "/hub/mcp", "/connect/oauth/callback",
    "/whatsapp/webhook", "/messenger/webhook", "/messenger/oauth/callback", "/messenger/privacy",
    "/threads/webhook", "/threads/oauth/callback",
    "/threads/uninstall", "/threads/delete", "/zalo-oa/webhook", "/zalo/push",
    "/zalo-oa/oauth/callback", "/wechat/webhook", "/chatbot-api/v1/turn",
    "/script-inbox",
)
# Calls a tool on THIS machine may make without the cookie (an agent's curl, naota_schedule in the
# same process); the same path from outside is still refused.
# - Cancelling or moving a reminder is less than creating one, so it is exempt as well. Without it,
#   naota_schedule's cancel and op=update answered a silent 401 once a password was set. Deleting
#   outright stays with the dashboard and its session.
# - "Local" means made here, not "client address 127.0.0.1": Cloudflare Tunnel, Tailscale serve
#   and any nginx/Caddy on a VPS all connect from 127.0.0.1, so the old address test let anyone
#   with the tunnel URL create a full-permission reminder or push a file to Telegram. The gate asks
#   _local_tool_call(), which also turns away forwarded and browser requests.
_AUTH_LOCAL_EXACT = (
    "/telegram/send-file",
    "/reminders", "/reminders/cancel", "/reminders/update",
)


def router_path(request) -> str:
    """The path the router dispatches on. Every access decision must be made on this.

    Never on `request.url.path`: Starlette rebuilds the URL from the Host header without checking
    it (PYSEC-2026-161), so a "/" smuggled into Host prefixes url.path while the router still
    dispatches on scope["path"]. Sent as GET /agents with Host: vps-cua-toi.com/static,

             -> request.url.path is "/static/agents"   (a public path to the gate)
             -> the endpoint that runs is /agents      (sign-in required)

    On this very app that request came back 200 with the assistant list instead of 401, a full
    bypass of sign-in on every Naota on the Internet. The router reads scope["path"] and ignores
    Host, so the gate and the endpoint now look at the same string."""
    dispatched = request.scope.get("path")
    return dispatched or ""


def _plugin_route(path: str) -> bool:
    """Whether `path` could be one of a plugin's own HTTP routes."""
    return path.startswith(("/ext/", "/.well-known/"))


def _blocked_by_web_security(verdict) -> JSONResponse:
    # A request blocked here gets the status and reason web_security chose.
    status, reason = verdict[0], verdict[1]
    return JSONResponse({"error": reason, "blocked": "web_security"}, status_code=status)


async def _csrf_guard(request, call_next):
    """CSRF against localhost and DNS rebinding are refused here (web_security.py). Callers that are
    not browsers (Claude CLI, Codex, curl: no Origin) and same-origin requests go straight through.

    Mind the order: Starlette wraps from the outside in, so the gate added LATER runs FIRST and
    _auth_guard actually sees a request before this one does. A new blocking check put here does
    not protect sign-in, because a request already refused with 401 never arrives."""
    path = router_path(request)
    # A plugin route declared `no_cookie` reaches the plugin with its cookies stripped by the
    # core, so CSRF has nothing to borrow there, and blocking it would lock out outside servers
    # (the OpenAI token exchange, webhooks).
    if not (_plugin_route(path) and plugins_host.http_khong_cookie(path, request.method)):
        headers = request.headers
        verdict = web_security.csrf_decision(request.method, headers.get("host", ""),
                                             headers.get("origin"), cfgmod.gate_active())
        # A GET with side effects (running a workflow, approving a write node) needs more than an
        # Origin check: SIDE_EFFECT_GET.
        verdict = verdict or web_security.navigation_decision(path, headers.get("sec-fetch-site"))
        if verdict:
            return _blocked_by_web_security(verdict)
    return await call_next(request)


def _public_path(request: Request, path: str) -> bool:
    """Whether `path` stays reachable without a session while the sign-in gate is on."""
    if path in _AUTH_PUBLIC_EXACT or path.startswith(_AUTH_PUBLIC_PREFIX):
        return True
    if path in _AUTH_LOCAL_EXACT and _local_tool_call(request):
        return True
    # Zalo's domain check fetches /zalo_verifier<code>.html. The route serves only codes the owner
    # saved and answers 404 otherwise, so nothing leaks through it.
    tail = path[1:]
    if path.startswith("/zalo_verifier") and path.endswith(".html") and "/" not in tail:
        return True
    # Routes a plugin itself declares public. The plugin list is read only under the plugin
    # prefixes, so an ordinary request never pays for it.
    return _plugin_route(path) and plugins_host.http_cong_khai(path, request.method)


def unauthorized() -> JSONResponse:
    """The 401 of the sign-in gate (main._auth_guard); setup_required while no password is set yet."""
    body = {"error": "unauthorized", "auth_required": True, "setup_required": not cfgmod.auth_enabled()}
    return JSONResponse(body, status_code=401)


def _bearer(request):
    """The token of an `Authorization: Bearer ...` header, "" without one."""
    value = str(request.headers.get("authorization") or "")
    scheme, token = value[:7], value[7:]
    return token.strip() if scheme.lower() == "bearer " else ""


def api_token_ok(request, path: str) -> bool:
    """Whether the request carries an API token that grants access to `path`.

    An address with too many failures is turned away before any hashing, so guessing stops
    there. No header at all is simply False: a browser that has not signed in yet, not an event
    worth logging."""
    token = _bearer(request)
    if not token:
        return False
    # The real caller behind Cloudflare and local proxies. Banning by edge address once locked out
    # everybody who came in through the same edge as one guesser.
    caller = security_log.client_ip(request)
    if cfgmod.token_ip_banned(caller):
        return False
    entry = cfgmod.verify_api_token(token, path)
    if not entry:
        cfgmod.note_token_failure(caller, token[:12])
        return False
    # Routes that keep per-caller state (POST /chat/jobs) need to know which token it was.
    token_id = entry.get("id") or ""
    request.state.api_token_id = str(token_id)
    return True


def _gzip_reply(scope, data: bytes, gz: bytes, crc: str, media_type: str) -> Response:
    """304 when the browser's ETag is current; otherwise the bytes, gzipped when the browser takes
    gzip and that is smaller. The `/static/` gzip middleware leaves alone a reply that already has
    a Content-Encoding."""
    asked = Headers(scope=scope)
    tag = {"etag": f'"{crc}"'}
    if asked.get("if-none-match") == tag["etag"]:
        return Response(status_code=304, headers=tag)
    if "gzip" in (asked.get("accept-encoding") or "").lower() and len(gz) < len(data):
        packed = {**tag, "content-encoding": "gzip", "vary": "Accept-Encoding"}
        return Response(gz, media_type=media_type, headers=packed)
    return Response(data, media_type=media_type, headers={**tag, "vary": "Accept-Encoding"})


class MinifiedStaticFiles(StaticFiles):
    """Naota's dashboard files, with .js and .css sent minified (tinh_gon.py).

    The ETag is the crc32 of the bytes really sent, and 304s are decided against it. No
    Last-Modified goes out: the source file's date says nothing about the minified copy, so the
    browser must not revalidate by it. Images, json and .min.* files are served as usual."""

    async def get_response(self, path, scope):
        bundled = static_bundle.get(str(path).replace("\\", "/"))
        if bundled is not None:
            # root() builds the startup scripts into one file kept in memory (static_bundle.py).
            return _gzip_reply(scope, bundled[0], bundled[1], bundled[2], "application/javascript")
        plain = await super().get_response(path, scope)
        if plain.status_code != 200 or not tinh_gon.nen_duoc(path):
            return plain
        source = getattr(plain, "path", None)
        if not source:
            return plain
        # Right after a restart the first serve minifies in pure Python: about 1.5 s for all files
        # on a fast CPU and several seconds on a 1 vCPU VPS. So it runs on a worker thread, and
        # /health and the other pages keep answering. The gzip comes from the same cache, made once
        # per file version instead of once per request.
        try:
            body, packed, crc = await asyncio.to_thread(tinh_gon.gzip_of, Path(source), path)
        except OSError:
            return plain
        return _gzip_reply(scope, body, packed, crc, plain.media_type)


async def static_cache_headers(request, call_next):
    """Cache headers for /static/. A file stamped with ?v= by root() is cached for a year as
    immutable; otherwise the browser would revalidate some 27 JS/CSS files on every page open.
    Unstamped files keep StaticFiles' ETag revalidation, apart from two that are always asked."""
    response = await call_next(request)
    path = router_path(request)   # scope["path"], never request.url.path (see router_path)
    # The freshness checker must never go stale itself: it loads without ?v= and is always
    # revalidated. The i18n dictionaries load without ?v= too (i18n/index.js runs before the
    # version is known); left to heuristic caching they outlive an update and new code shows raw
    # key names. no-cache keeps a copy but asks each time, and the ETag/304 keeps that cheap.
    dictionary = path.startswith("/static/i18n/") and path.endswith(".json")
    if path == "/static/freshness.js" or dictionary:
        response.headers["Cache-Control"] = "no-cache"
    elif path.startswith("/static/") and request.query_params.get("v"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    return response


async def server_timing(request, call_next):
    """Add `Server-Timing: app;dur=<ms>`, the time Naota itself spent, measured outside every other
    middleware. The browser's Network tab shows it even through Cloudflare, which tells "Naota is
    slow" from "the proxy is slow" without logging into the server (once: 5 s via Cloudflare, 0.4 s
    straight to the VPS). Only a duration, no data; WebSockets are not touched."""
    began = time.perf_counter()
    reply = await call_next(request)
    spent = (time.perf_counter() - began) * 1000
    try:
        reply.headers.append("Server-Timing", f"app;dur={spent:.1f}")
    except Exception:  # noqa: BLE001 - an optional header never breaks the response
        pass
    return reply
