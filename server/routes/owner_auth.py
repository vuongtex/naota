"""The page itself, the Stop button and the owner's sign-in.

Three things live here:

- serving the dashboard (`/`) and `/app-version`, both stamped with a content fingerprint of
  every static file so dashboard/freshness.js can tell a new server from an old browser;
- `/stop`, which ends the running chat turn of one web chat;
- the single owner account: `/auth/status`, the first account (`/auth/setup`), sign-in with
  its brute-force brake (`/auth/login`), the account changes that follow it (2FA under
  `/auth/2fa/*`, `/auth/password`, API tokens, `/auth/logout`, `/auth/disable`), and the
  Security tab (`/auth/security`, `/auth/sessions/revoke`).

main.py calls `register` and `register_security` at the exact spots of the old blocks, so the
route order is unchanged.

Whatever belongs to main.py comes in through `OwnerAuthDeps`, each field a lambda over the
name in main, so a test that swaps `main.<name>` reaches this code too."""

import asyncio
import json
import os
import re
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any, NamedTuple

from fastapi import APIRouter, Body, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse

import config as cfgmod
import limit_resume
import localefmt
import people_store
import security_log
import static_bundle
import tien_trinh_nen
import tinh_gon
import totp
import webpush

app = APIRouter()
security_app = APIRouter()


class OwnerAuthDeps(NamedTuple):
    """What main.py lends this module, read at call time."""

    dashboard_path: Callable[[], Any]
    app_version: Callable[[], str]
    logo_stamp: Callable[[str], str]
    pet_icon_file: Callable[[], Any]
    inject_brand_theme: Callable[[str], str]
    process_started: Callable[[], float]
    chat_runtime: Callable[[], Any]
    cancel_all: Callable[[str], int]
    web_chat_prefix: Callable[[], str]
    on_this_machine: Callable[[Request], bool]
    login_max_fails: Callable[[], int]
    # The browser-session check now lives here (_browser_session_refusal); main still hands it
    # back under this field so its wiring call keeps the same fields.
    browser_session_refusal: Callable[[Request], Any]
    # main._direct_local_request: a loopback peer that came through no tunnel or proxy.
    direct_local_request: Callable[[Request], bool]
    # main._phien_bam: the short hash a push subscription keeps instead of the login token.
    push_session_hash: Callable[[str], str]


_wiring: dict = {}


def _main() -> OwnerAuthDeps:
    return _wiring['deps']


def _version() -> str:
    return _main().app_version() or '0'


def _logo_stamp(ver: str) -> str:
    return _main().logo_stamp(ver)


def cancel_all(tag: str) -> int:
    return _main().cancel_all(tag)


# ---- Fingerprints of the static files -----------------------------------------------------
# Seen for real: the multi-file picker fix had shipped, the label next to it was new, and yet
# the browser kept running the OLD sessions-ui.js. Scripts are fetched as `?v=<version>` with
# a one-year immutable cache, and a cache in between that drops the query string keeps the
# old file forever without telling anyone (the i18n file, fetched with `cache: no-cache`,
# was fine). Equal version numbers prove nothing, so the server hashes what it sends and
# freshness.js compares that with what it received.
_ASSET_FP: dict = {}   # relative path -> {"khoa": cache key, "crc": "xxxxxxxx"}

_STATIC_ASSET_RE = re.compile(r"/static/([\w./-]+\.(?:js|css))\?v=")


def _asset_fp_one(rel: str):
    """Fingerprint of one file under dashboard/, or "" if it cannot be read.

    The bytes hashed are the bytes served: tinh_gon's minified copy, hashed with zlib.crc32
    there. Hashing the file on disk would mark everything stale, since the browser hashes
    the copy it received; a change to comments only therefore triggers no reload. Results
    are kept per (mtime, size, minify switch), so asking twice costs nothing and a changed
    file is never served from a stale entry."""
    path = _main().dashboard_path() / rel
    try:
        st = path.stat()
        key = (st.st_mtime_ns, st.st_size, tinh_gon.bat())
        known = _ASSET_FP.get(rel) or {}
        if known.get('khoa') == key:
            return known['crc']
        crc = tinh_gon.ban_phuc_vu(path, rel)[1]
    except OSError:
        return ''
    _ASSET_FP[rel] = {'khoa': key, 'crc': crc}
    return crc


def _asset_fps(html: str) -> 'dict[str, str]':
    """Each /static/ .js or .css that index.html pulls in, mapped to its fingerprint.

    Files that cannot be read are simply missing from the result."""
    names = sorted(set(_STATIC_ASSET_RE.findall(html)))
    return {rel: crc for rel in names if (crc := _asset_fp_one(rel))}


def _read_index_html() -> str:
    return (_main().dashboard_path() / 'index.html').read_text(encoding='utf-8')


def _stamp_asset_keys(html: str, fps: 'dict[str, str]', ver: str) -> str:
    """Point the `?v=` of every /static/ .js/.css at that file's fingerprint (see root()).

    A file without a fingerprint falls back to the app version."""
    pattern = r'(/static/([\w./-]+\.(?:js|css)))\?v=[\w.]+'
    return re.sub(pattern, lambda hit: hit.group(1) + '?v=' + (fps.get(hit.group(2)) or ver),
                  html)


def _warm_bundle():
    """Prepare the startup bundle the way root() will ask for it (static_bundle.py).

    Run at startup, so the first page load does not wait for it."""
    page = _read_index_html()
    keyed = _stamp_asset_keys(page, _asset_fps(page), _version())
    static_bundle.apply(keyed, _main().dashboard_path())


@app.get("/app-version")
async def app_version():
    """App version plus static fingerprints, polled by freshness.js. Cheap and offline, unlike /version (which asks
    GitHub with an 8-second timeout); keep the two separate."""
    html = ''
    with suppress(OSError):
        html = _read_index_html()
    assets = await asyncio.to_thread(_asset_fps, html)
    return {"version": _version(), "assets": assets}


@app.get("/")
async def root():
    deps = _main()
    DASHBOARD_PATH = deps.dashboard_path()
    html = _read_index_html()
    ver = _version()
    # Fingerprints come FIRST: they are found through the `?v=` that the stamping below
    # replaces. The first call after a start minifies every file (seconds on a one-core
    # VPS), so it runs in a worker thread.
    keys = await asyncio.to_thread(_asset_fps, html)
    # One cache key per file, not one per release. A single shared `?v=<version>` made every
    # update refetch all ~42 assets under their one-year immutable header, which owners felt
    # as "slow after updating"; now only changed files get a new URL. A file that cannot be
    # hashed uses the version: a cache miss is better than stale code. (Before that, ?v=NN
    # was typed by hand and forgotten for dozens of releases; console.js stayed frozen.)
    html = _stamp_asset_keys(html, keys, ver)
    # About 110 startup scripts ship as one bundle (static_bundle.py). The bundle then
    # replaces its members in naota-fresh, so freshness.js checks what actually ran.
    html, swap = await asyncio.to_thread(static_bundle.apply, html, DASHBOARD_PATH)
    if swap:
        keys = {name: crc for name, crc in {**keys, **swap}.items() if crc}
    # /brand-logo lives outside /static and gets its key here, made of the version and the
    # logo file's time. A new default or uploaded logo changes the URL, and the long cache on
    # /brand-logo?v=... keeps a reload on a weak network from showing a broken image.
    html = re.sub(r'/brand-logo(?:\?v=[\w.]+)?(?=")', "/brand-logo?v=" + _logo_stamp(ver), html)
    # The pet's picture (dashboard.pet.image) also becomes the tab icon, written into the page
    # so it is there from the first paint and on the sign-in screen, before pet.js runs.
    icon_file = deps.pet_icon_file()
    if icon_file is not None:
        html = re.sub(r'(<link rel="(?:icon|apple-touch-icon)" href=")/brand-logo\?v=[\w.]+',
                      lambda hit: hit.group(1) + '/pet-icon?v=' + icon_file.stem, html)
    # The operator theme (STATE_DIR/branding/theme.css) sits outside the code, so updates
    # leave it alone.
    html = deps.inject_brand_theme(html)
    html = html.replace('</head>', _naota_fresh_tag(ver, keys), 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


def _naota_fresh_tag(ver: str, fps: dict) -> str:
    """The JSON block root() puts just before </head> (index.html itself is never cached).

    It carries the version, the fingerprints and `up`, the server's age in seconds, which the
    start-up screen uses to warn that a fresh restart may take a moment."""
    _PROCESS_STARTED = _main().process_started()   # main.py's start time, read now
    fresh = {"version": ver, "assets": fps, "up": int(time.time() - _PROCESS_STARTED)}
    body = json.dumps(fresh, ensure_ascii=False)
    return '<script id="naota-fresh" type="application/json">' + body + '</script>\n</head>'


# ---- The Stop button ------------------------------------------------------------------------
async def _stop_web_chat(session_id: str) -> 'str | None':
    """Stop one web chat: the Stop button, /stop typed in chat, or a voice barge-in.

    The page sends the request over the socket and over HTTP alike; whichever comes second
    finds nothing left to stop. What goes:
    - the running turn, flagged as stopped, so messages typed during it do not later start a
      turn of their own (see `_start_steer_turn`), as /stop on Telegram or Zalo drops the
      queue;
    - this chat's pending naota_job op=then step, and the follow-up of any background job the
      stopped turn started (tien_trinh_nen.drop_stopped_followups). Jobs of earlier turns,
      follow-up turns already queued and GitHub fix rounds stay: Stop ends this turn, it does
      not cancel background work;
    - a re-run waiting for a quota reset. The `resume` event tells the page, which then drops
      the "will re-run at HH:MM" card.

    Returns the tag of the stopped turn, used to kill its engine processes, or None when
    nothing was running."""
    sid = str(session_id or '').strip()
    if not sid:
        return None
    runtime = _main().chat_runtime()
    running = runtime.get_job(sid)
    tag = runtime.cancel_session(sid)
    tien_trinh_nen.drop_stopped_followups(_main().web_chat_prefix() + sid,
                                          since=running.started if running else None)
    if limit_resume.REGISTRY.cancel(sid):
        await runtime.publish({"type": "resume", "session_id": sid,
                               "state": "cancelled", "reason": "stopped"})
    return tag


@app.post("/stop")
async def stop(payload: dict = Body(None)):
    """The Stop button: end the running CHAT command, never metrics or background loops.

    {"session_id": ...} is preferred and stops exactly that job, even one owned by an old web connection.
    {"tag": "chat:..."} is still accepted for older clients; with neither, the whole "chat" family is stopped."""
    body = payload or {}
    session_id = str(body.get('session_id') or '').strip()
    if session_id:
        job_tag = await _stop_web_chat(session_id)
        return {"ok": True, "cancelled": max(1, cancel_all(job_tag)) if job_tag else 0}
    # A tag outside the chat family is ignored on purpose: this route must not turn into a
    # way of killing background loops or workflows.
    requested = str(body.get('tag') or '').strip()
    family = requested if requested.startswith('chat:') else 'chat'
    stopped_jobs = _main().chat_runtime().cancel_matching(family)
    killed = cancel_all(family)
    return {"ok": True, "cancelled": max(killed, len(stopped_jobs)) if stopped_jobs else killed}


# ---- Sign-in: one owner account, created on first use -------------------------------------
# A server on the Internet must not stay open, so the first visitor sets the account.
_TRUTHY_ENV = ('1', 'true', 'yes', 'on')


def _flag_on(name: str) -> bool:
    """An environment switch set to 1/true/yes/on. Only drives hints in the UI, never a guard."""
    return (os.getenv(name, '') or '').strip().lower() in _TRUTHY_ENV


def _cookie_secure(request) -> bool:
    """Whether the session cookie may carry Secure.

    Only when HTTPS is certain all the way. X-Forwarded-Proto is not trusted: some proxies
    (Hostinger's http://host/PORT/ paths) speak plain HTTP, the browser would never return a
    Secure cookie and the owner would bounce on the sign-in page forever. It is on with
    NAOTA_SECURE_COOKIE=1, or for a request addressed to the configured custom domain, which
    only reaches us through Caddy's on-demand TLS."""
    if _flag_on('NAOTA_SECURE_COOKIE'):
        return True
    custom, asked_for = '', None
    if request is not None:
        with suppress(Exception):
            asked_for = (request.headers.get('host', '') or '').split(':')[0].strip().lower()
            domain_cfg = cfgmod.read_settings().get('domain', {}) or {}
            custom = domain_cfg.get('custom', '').strip().lower()
    return bool(custom) and asked_for == custom


def _session_cookie(resp, token: str, request=None, remember: bool = True):
    """Put the `naota_session` cookie on `resp`.

    With remember=False ("Keep me signed in" left unticked) the cookie has no max_age and dies
    with the browser; config._SHORT_SESSION_IDLE is the server-side half of that."""
    lifetime = 30 * 86400 if remember else None
    resp.set_cookie('naota_session', token, httponly=True, samesite='lax',
                    secure=_cookie_secure(request), max_age=lifetime, path='/')
    return resp


def _sec(request, event: str, **kw):
    """Add one entry to security_log, with the caller's address and browser."""
    try:
        where, browser = security_log.request_meta(request)
        security_log.record(event, ip=where, ua=browser, **kw)
    except Exception as exc:  # noqa: BLE001
        print(f'[security_log] {event}: {type(exc).__name__}: {exc}', file=sys.stderr)


def _new_login_session(request, user: str = '', how: str = '', remember: bool = True) -> str:
    """Open a session for a successful sign-in and log the device.

    A network seen for the first time is logged as `login_new_network`, which alerts."""
    where, browser = security_log.request_meta(request)
    token = cfgmod.new_session(where, browser, remember=remember)
    try:
        first_time = security_log.note_login_network(where)
        security_log.record('login_new_network' if first_time else 'login_ok',
                            ip=where, ua=browser, user=user, detail=how)
    except Exception as exc:  # noqa: BLE001
        print(f'[security_log] login: {type(exc).__name__}: {exc}', file=sys.stderr)
    return token


def _settings_with_env_admin():
    """The settings, after the admin account was restored from the environment if needed.

    Restoring only happens when no password is on file."""
    current = cfgmod.read_settings()
    if cfgmod.auth_enabled(current) or not cfgmod.restore_admin_from_env():
        return current
    return cfgmod.read_settings()


def _auth_error(status: int, vi: str, en: str, **extra):
    """A refusal `{"ok": False, ...extra, "error": text in the owner's language}`."""
    body = {"ok": False, **extra, "error": localefmt.chu(vi, en)}
    return JSONResponse(status_code=status, content=body)


def _too_many_attempts():
    return _auth_error(429, 'Quá nhiều lần sai - thử lại sau ít phút.',
                       'Too many failed attempts - try again in a few minutes.')


def _wrong_current_password():
    return _auth_error(401, 'Sai mật khẩu hiện tại.', 'Wrong current password.')


def _password_too_short():
    return _auth_error(400, 'Mật khẩu tối thiểu 8 ký tự', 'Password must be at least 8 characters')


@app.get("/auth/status")
async def auth_status(request: Request):
    # The sign-in page reads this status before it draws anything for the user.
    settings = _settings_with_env_admin()
    password_set = cfgmod.auth_enabled(settings)
    forced = cfgmod.require_login()
    # Signed in: a valid session, or a local install with no password that does not force login.
    signed_in = (cfgmod.valid_session(request.cookies.get('naota_session', ''))
                 or not (password_set or forced))
    totp_on = cfgmod.totp_enabled(settings)
    # The password disappeared after an owner existed: the account form is closed here (see
    # auth_setup), so the page shows sign-in with the way back instead of a form that can
    # only say no.
    locked = (not password_set and cfgmod.setup_locked(settings)
              and not _main().on_this_machine(request))
    return {
        "needs_setup": not password_set,
        "auth_required": password_set or forced,
        "require_login": forced,
        "authed": signed_in,
        "setup_locked": locked,
        # Telling whether 2FA is on is fine: the sign-in page has to know whether to ask for
        # a code, and one wrong password reveals it anyway. Recovery codes: how many remain is
        # only shown to the signed-in owner.
        "totp_enabled": totp_on,
        # 2FA is on in the file but the secret no longer decrypts (.secret_key lost or
        # replaced). Shown for the same reason: the owner must see it, not believe that 2FA
        # switched itself off.
        "totp_broken": cfgmod.totp_hong(settings),
        "totp_recovery_left": cfgmod.totp_recovery_left(settings) if signed_in else None,
        # install.sh writes NAOTA_SETUP_2FA=1 when the installer asked for 2FA: a hint that
        # opens that screen, nothing more.
        "totp_suggested": _flag_on('NAOTA_SETUP_2FA') and not totp_on,
        "username": settings.get('auth', {}).get('username', '') if signed_in else '',
    }


_OWNER_LOCKED_VI = (
    'Máy này đã có chủ nhưng mật khẩu đang bị mất, nên không tạo tài khoản mới từ đây được. '
    'Chủ máy lấy lại quyền bằng một trong hai cách: đặt NAOTA_ADMIN_PASSWORD (Environment của '
    'VPS hoặc tệp .env) rồi khởi động lại Naota, hoặc chạy python tools/reset_auth.py trên máy '
    'chủ rồi đặt mật khẩu mới trong vòng 24 giờ.')
_OWNER_LOCKED_EN = (
    'This Naota already has an owner but the password is missing, so a new account cannot be '
    'created from here. The owner gets back in either way: set NAOTA_ADMIN_PASSWORD (the VPS '
    'Environment or the .env file) and restart Naota, or run python tools/reset_auth.py on the '
    'server and set a new password within 24 hours.')


@app.post("/auth/setup")
async def auth_setup(request: Request, username: str = Form(...), password: str = Form(...),
                     setup_token: str = Form('')):
    settings = _settings_with_env_admin()
    if cfgmod.auth_enabled(settings):
        return _auth_error(400, 'Đã có tài khoản - hãy đăng nhập.',
                           'An account already exists - please sign in.')
    owner = username.strip() or 'admin'
    # This went wrong twice for real: the password vanished from settings.json, the public
    # form looked like a new install, and a stranger made an account through Cloudflare.
    # Once an owner existed, the next account can only come from a browser on the machine
    # itself (no tunnel, no proxy), or from any device within 24 hours of the owner running
    # tools/reset_auth.py. NAOTA_ADMIN_PASSWORD, if set, already brought the account back.
    if cfgmod.setup_locked(settings) and not _main().on_this_machine(request):
        why = 'no password on file but an owner account existed; '
        why += 'the form only opens on the machine itself'
        _sec(request, 'setup_blocked', user=(username or '').strip()[:80], detail=why)
        return _auth_error(403, _OWNER_LOCKED_VI, _OWNER_LOCKED_EN, setup_locked=True)
    # The first account takes a name and a password; the old setup code is gone and 2FA is
    # the next layer. `setup_token` is still read and ignored, so older clients do not break.
    cleaned = cfgmod.clean_password(password)
    if len(cleaned) < 8:
        return _password_too_short()
    digest, salt = cfgmod.hash_password(cleaned)
    # A 2FA block kept by /auth/disable applies again together with the new password.
    account = dict(cfgmod.kept_totp(settings))
    account.update(username=owner, password_hash=digest, salt=salt)
    settings['auth'] = account
    cfgmod.write_settings(settings)
    cfgmod.clear_setup_reopen()
    _sec(request, 'setup', user=owner)
    token = _new_login_session(request, owner, 'setup')
    return _session_cookie(JSONResponse({"ok": True}), token, request)


# Brake on password guessing: failures are counted per address, and an address with too many
# is locked for a while. The limit, _LOGIN_MAX_FAILS, stays in main.py (tests change it).
_LOGIN_FAILS = {}        # address -> [failures so far, locked until (epoch seconds)]
_LOGIN_LOCK_SEC = 5 * 60


def _login_locked(visitor):
    entry = _LOGIN_FAILS.get(visitor)
    return bool(entry) and entry[1] > time.time()


def _login_fail(visitor):
    failures, locked_until = _LOGIN_FAILS.get(visitor) or [0, 0.0]
    failures += 1
    if failures >= _main().login_max_fails():
        failures, locked_until = 0, time.time() + _LOGIN_LOCK_SEC
    _LOGIN_FAILS[visitor] = [failures, locked_until]


async def _failed_try(visitor) -> None:
    """Count one failed try against this address, then wait: online guessing gets slow."""
    _login_fail(visitor)
    await asyncio.sleep(0.5)   # makes guessing online slow


def _check_second_factor(settings, code: str):
    """"totp" for a good 6-digit code, "recovery" for a good recovery code, None otherwise."""
    used = cfgmod.totp_last_step(settings)
    step = totp.kiem(cfgmod.totp_secret(settings), code, buoc_da_dung=used)
    if step is not None:
        cfgmod.totp_ghi_buoc(step)
        return 'totp'
    return 'recovery' if cfgmod.totp_dung_ma_khoi_phuc(code) else None


_ENV_ACCOUNT_VI = ('Máy chủ này đặt tài khoản qua biến môi trường: tên đăng nhập là '
                   'NAOTA_ADMIN_USER (mặc định admin), mật khẩu là NAOTA_ADMIN_PASSWORD của lần '
                   'Redeploy gần nhất.')
_ENV_ACCOUNT_EN = ('This server sets the account from its environment: the username is '
                   'NAOTA_ADMIN_USER (default admin) and the password is NAOTA_ADMIN_PASSWORD '
                   'from the last redeploy.')
_BROKEN_KEY_VI = ('Khoá 2FA trên máy chủ không giải mã được (file .secret_key đổi/mất?) nên mã 6 '
                  'số KHÔNG dùng được - chỉ MÃ KHÔI PHỤC vào được. Mất cả mã khôi phục thì SSH '
                  'vào server xoá khối auth.totp trong settings.json.')
_BROKEN_KEY_EN = ('The 2FA key on the server cannot be decrypted (was the .secret_key file '
                  'changed or lost?), so 6-digit codes do NOT work - only a RECOVERY CODE gets '
                  'you in. If the recovery codes are lost too, SSH into the server and delete '
                  'the auth.totp block in settings.json.')


async def _refuse_password(request, settings, username, visitor, name_ok):
    """Log and slow down a wrong name or password, then build the 401."""
    _sec(request, 'login_fail', user=username,
         detail='wrong password' if name_ok else 'unknown username')
    await _failed_try(visitor)
    text = localefmt.chu('Sai tài khoản hoặc mật khẩu.', 'Wrong username or password.')
    # Servers that take the account from the environment (Docker, Hostinger) also reset the
    # login name to NAOTA_ADMIN_USER ("admin" by default), easy to overlook when the account
    # started under another name. That default is in the public docs, so naming it is safe.
    if isinstance((settings.get('auth') or {}).get('env_applied'), dict):
        text += ' ' + localefmt.chu(_ENV_ACCOUNT_VI, _ENV_ACCOUNT_EN)
    return JSONResponse({"ok": False, "error": text}, status_code=401)


async def _second_factor_refusal(request, settings, username, code, visitor, key_broken):
    """None when the code passes, else the refusal to send back."""
    typed = (code or '').strip()
    if not typed:
        # needs_2fa makes the page show the code box. Nothing was typed yet, so this is not a
        # failed attempt; counting it would lock out an owner who opened the page a few times.
        if key_broken:
            return _auth_error(401, 'Máy chủ không giải mã được khoá 2FA - nhập MÃ KHÔI PHỤC để vào.',
                               'The server cannot decrypt the 2FA key - enter a RECOVERY CODE '
                               'to sign in.', needs_2fa=True)
        return _auth_error(401, 'Nhập mã xác thực 2 lớp.', 'Enter your two-factor code.',
                           needs_2fa=True)
    outcome = _check_second_factor(settings, typed)
    if outcome == 'recovery':
        left = cfgmod.totp_recovery_left()
        print(f'[auth] đăng nhập bằng MÃ KHÔI PHỤC, còn {left} mã', file=sys.stderr)
        _sec(request, 'login_recovery_code', user=username, detail=f'recovery codes left={left}')
    if outcome is not None:
        return None
    _sec(request, 'login_2fa_fail', user=username)
    await _failed_try(visitor)
    if key_broken:
        return _auth_error(401, _BROKEN_KEY_VI, _BROKEN_KEY_EN, needs_2fa=True)
    return _auth_error(401, 'Mã xác thực không đúng hoặc đã dùng rồi.',
                       'The code is wrong or has already been used.', needs_2fa=True)


@app.post("/auth/login")
async def auth_login(request: Request, username: str = Form(...), password: str = Form(...),
                     code: str = Form(''), remember: str = Form('1')):
    """Sign in. `code` is only needed with 2FA on, and may be a 6-digit code or a recovery code.

    `remember` is the "Keep me signed in on this device" box: "0" makes a session that ends with the browser (see
    _session_cookie and config._SHORT_SESSION_IDLE); a missing value means "1", so older clients keep 30 days.

    The password is checked before the code on purpose: the other way round, the code box would tell someone without
    the password which accounts have 2FA.
    """
    # Counted per visitor as seen through Cloudflare and local proxies. Counting per edge
    # address let a stranger guessing through one edge lock out the owner behind it.
    visitor = security_log.client_ip(request) or '?'
    if _login_locked(visitor):
        _sec(request, 'login_locked', user=username)
        return _too_many_attempts()
    settings = _settings_with_env_admin()
    if not cfgmod.auth_enabled(settings):
        return {"ok": True, "note": localefmt.chu('auth chưa bật', 'auth is not enabled')}
    name_ok = cfgmod.username_matches(username, settings)
    if not (name_ok and cfgmod.verify_password(password, settings)):
        return await _refuse_password(request, settings, username, visitor, name_ok)
    # A broken 2FA key (on in the file, secret unreadable) still asks for a code and fails
    # closed: only the hashed recovery codes get through. This branch once failed open, so
    # 2FA disappeared exactly when the owner relied on it.
    key_broken = cfgmod.totp_hong(settings)
    two_factor = key_broken or cfgmod.totp_enabled(settings)
    if two_factor:
        refusal = await _second_factor_refusal(request, settings, username, code, visitor,
                                               key_broken)
        if refusal is not None:
            return refusal
    _LOGIN_FAILS.pop(visitor, None)
    keep = str(remember or '').strip().lower() not in ('0', 'false', 'no', 'off')
    how = 'password+2fa' if two_factor else 'password'
    token = _new_login_session(request, username.strip(), how, keep)
    return _session_cookie(JSONResponse({"ok": True}), token, request, remember=keep)


# ---- Changing the account: 2FA, password, API tokens, logout, login off --------------------
# Every change here wants a browser session and turns an API token away, as /auth/tokens does:
# a leaked token must not enrol its holder's own 2FA, swap the password or drop the sign-in.
_TEXTS = {
    'browser_only': ('Thao tác này phải đăng nhập bằng trình duyệt.',
                     'This action requires signing in from a browser.'),
    'mint_token': ('Tạo token phải đăng nhập bằng trình duyệt (không dùng token để tạo token).',
                   'Creating a token requires signing in from a browser (a token cannot create another token).'),
    'unknown_scope': ('Phạm vi token không đúng. Chọn một trong: full, chat, sync.',
                      'Unknown token scope. Choose one of: full, chat, sync.'),
    'totp_already_on': ('2FA đang bật rồi - tắt trước nếu muốn đổi.',
                        '2FA is already on - turn it off first to change it.'),
    'enrol_expired': ('Phiên bật 2FA đã hết hạn - bấm Bật lại.',
                      'The 2FA setup session expired - click Enable again.'),
    'enrol_bad_code': ('Mã không đúng. Kiểm tra giờ trên điện thoại rồi nhập mã đang hiện.',
                       'Wrong code. Check the time on your phone, then enter the code it shows now.'),
    'totp_not_on': ('2FA chưa bật.', '2FA is not on.'),
    'totp_was_off': ('2FA vốn đã tắt', '2FA was already off'),
    'wrong_password': ('Sai mật khẩu.', 'Wrong password.'),
    'wrong_code': ('Mã xác thực không đúng.', 'Wrong verification code.'),
    'no_account': ('Chưa có tài khoản nào - đặt mật khẩu lần đầu đã.',
                   'No account yet - set the first password first.'),
    'nothing_to_change': ('Không có gì để đổi.', 'Nothing to change.'),
    'login_was_off': ('Đăng nhập vốn đã tắt', 'Login was already off'),
    'reachable_from_outside': (
        'Không tắt được đăng nhập trên máy mở ra ngoài (VPS, Docker, tunnel). Chỉ tắt được khi mở '
        'dashboard ngay trên máy cá nhân chạy Naota.',
        'Login cannot be turned off on a server reachable from outside (VPS, Docker, tunnel). It '
        'can only be turned off from the personal machine running Naota.'),
    'staff_still_here': (
        'Đang có tài khoản nhân viên. Khoá hoặc xoá họ trước khi tắt đăng nhập.',
        'There are staff accounts. Lock or delete them before turning off login.'),
    'code_to_turn_off': ('Nhập mã xác thực 2 lớp (hoặc mã khôi phục) để tắt đăng nhập.',
                         'Enter your two-factor code (or a recovery code) to turn off login.'),
}


def _refusal(status: int, key: str, **extra):
    vi, en = _TEXTS[key]
    return _auth_error(status, vi, en, **extra)


def _already(key: str) -> dict:
    """An answer of "nothing to do": the switch was already in the asked-for position."""
    return {"ok": True, "note": localefmt.chu(*_TEXTS[key])}


def _browser_session_refusal(request: Request, reason: str = 'browser_only'):
    """The 403 to send when the sign-in gate is on and the caller holds no browser session.

    None means go ahead: either the cookie is a live session, or there is no gate at all (a
    local install without a password), where a token is never asked for anyway."""
    cookie = request.cookies.get('naota_session', '')
    if cfgmod.gate_active() and not cfgmod.valid_session(cookie):
        return _refusal(403, reason)
    return None


# USER_NAME values that are only the installer's placeholder, not somebody's name.
_PLACEHOLDER_NAMES = ('bạn', 'ban', 'you', 'user')


def _authenticator_label(cfg=None) -> str:
    """Whose account this is, as an Authenticator app lists it ("NAOTA: <label>").

    The name people give themselves (USER_NAME) beats the login, which is "admin" on most
    machines and tells nothing apart in a phone holding a dozen 2FA entries."""
    own_name = (os.getenv('USER_NAME', '') or '').strip()
    if own_name and own_name.lower() not in _PLACEHOLDER_NAMES:
        return own_name
    settings = cfgmod.read_settings() if cfg is None else cfg
    return (settings.get('auth', {}) or {}).get('username') or 'admin'


# A new secret stays in memory until the owner's app proves it with one right code. Saved to
# settings any earlier, a restart in between would strand a half-enrolled secret there.
_PENDING_TOTP: dict = {}   # "secret" and "ts" (when it was made)
_PENDING_TOTP_TTL = 15 * 60


def _pending_secret():
    """The secret still waiting for its first code, or None when there is none or it is stale."""
    secret = _PENDING_TOTP.get('secret')
    age = time.time() - float(_PENDING_TOTP.get('ts') or 0)
    return secret if secret and age <= _PENDING_TOTP_TTL else None


def _hold_new_secret() -> str:
    """Make a secret and keep it as the pending one, dropping whatever was pending before."""
    _PENDING_TOTP.clear()
    _PENDING_TOTP.update(secret=totp.sinh_secret(), ts=time.time())
    return _PENDING_TOTP['secret']


def _second_factor_matches(settings, typed: str) -> bool:
    """A fresh 6-digit code, or else a recovery code (which this spends)."""
    secret, used = cfgmod.totp_secret(settings), cfgmod.totp_last_step(settings)
    if totp.kiem(secret, typed, buoc_da_dung=used) is not None:
        return True
    return bool(cfgmod.totp_dung_ma_khoi_phuc(typed))


@app.post("/auth/2fa/start")
async def auth_2fa_start(request: Request):
    """Make a fresh (not yet active) secret and its QR code; calling again discards the previous one."""
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if cfgmod.totp_enabled(settings):
        return _refusal(400, 'totp_already_on')
    secret = _hold_new_secret()
    workspace = settings.get('workspace_name') or 'NAOTA'
    uri = totp.otpauth_uri(secret, _authenticator_label(settings), workspace)
    return {"ok": True, "secret": secret, "uri": uri, "qr_svg": totp.qr_svg(uri)}


@app.post("/auth/2fa/enable")
async def auth_2fa_enable(request: Request, code: str = Form(...)):
    """Switch 2FA on once a correct code proves the app works. The recovery codes are returned this one time."""
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    secret = _pending_secret()
    if secret is None:
        return _refusal(400, 'enrol_expired')
    step = totp.kiem(secret, code)
    if step is None:
        return _refusal(400, 'enrol_bad_code')
    spare_codes = totp.sinh_ma_khoi_phuc()
    cfgmod.totp_set(secret=secret, enabled=True, recovery=spare_codes, last_step=step)
    _PENDING_TOTP.clear()
    _sec(request, '2fa_enabled')
    return {"ok": True, "recovery": spare_codes}


@app.post("/auth/2fa/disable")
async def auth_2fa_disable(request: Request, password: str = Form(...), code: str = Form("")):
    """Turn 2FA off, which takes the password AND a correct code (or a recovery code).

    Both, because this lowers security: whoever borrows a machine with the dashboard open must not drop the second
    layer with one click.
    """
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if not cfgmod.totp_enabled(settings):
        return _already('totp_was_off')
    if not cfgmod.verify_password(password, settings):
        return _refusal(401, 'wrong_password')
    if not _second_factor_matches(settings, (code or '').strip()):
        return _refusal(401, 'wrong_code')
    cfgmod.totp_tat()
    _sec(request, '2fa_disabled')
    return {"ok": True}


@app.post("/auth/2fa/recovery")
async def auth_2fa_recovery(request: Request, password: str = Form(...)):
    """Issue a new set of recovery codes; the old set stops working at once (for a lost sheet of paper)."""
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if not cfgmod.totp_enabled(settings):
        return _refusal(400, 'totp_not_on')
    if not cfgmod.verify_password(password, settings):
        return _refusal(401, 'wrong_password')
    spare_codes = totp.sinh_ma_khoi_phuc()
    cfgmod.totp_set(secret=None, recovery=spare_codes)
    _sec(request, '2fa_recovery_regenerated')
    return {"ok": True, "recovery": spare_codes}


def _reissue_session(request, resp):
    """Give this device a new session on `resp` and sign every other session out.

    Without it, the session a password change was meant to throw out would last its 30 days.
    The new session keeps this device's "Keep me signed in" choice, so a borrowed device does
    not come away with a month of access."""
    remember = cfgmod.session_remembered(request.cookies.get('naota_session', ''))
    cfgmod.clear_sessions()   # every session ends first, then this device gets its new one
    where, browser = security_log.request_meta(request)
    token = cfgmod.new_session(where, browser, remember=remember)
    return _session_cookie(resp, token, request, remember=remember)


@app.post("/auth/password")
async def auth_password(request: Request, current_password: str = Form(""),
                        password: str = Form(""), username: str = Form("")):
    """Change the password and/or login name of the existing account.

    Not /auth/setup: that public route creates the first admin and must refuse once an account exists, or anyone
    finding the URL first could take the machine. The dashboard once posted password changes there, got that
    refusal, and Save silently did nothing.

    The current password is required even when signed in, as on /auth/2fa/disable: a borrowed session must not turn
    into "change the password and lock the owner out". An empty `password` changes only the login name, which is
    still a credential, so the current password is required for that too.
    """
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    settings = cfgmod.read_settings()
    if not cfgmod.auth_enabled(settings):
        return _refusal(400, 'no_account')
    if not cfgmod.verify_password(current_password, settings):
        await asyncio.sleep(0.5)   # the same brake as a wrong sign-in
        return _wrong_current_password()
    new_name = (username or '').strip()
    new_password = cfgmod.clean_password(password)
    if new_password and len(new_password) < 8:
        return _password_too_short()
    if not (new_name or new_password):
        return _refusal(400, 'nothing_to_change')
    # Change single keys: the same object carries the 2FA block, and writing a fresh one would
    # switch 2FA off silently at the moment the owner changes the password.
    account = dict(settings.get('auth') or {})
    previous_name = str(account.get('username') or '')
    if new_name:
        account['username'] = new_name
    if new_password:
        account['password_hash'], account['salt'] = cfgmod.hash_password(new_password)
    settings['auth'] = account
    cfgmod.write_settings(settings)
    if new_name and new_name != previous_name:
        _sec(request, 'username_changed', user=new_name, detail=f'from {previous_name}')
    body = {"ok": True, "username": account.get('username', '')}
    if not new_password:
        return body
    _sec(request, 'password_changed', user=body['username'])
    return _reissue_session(request, JSONResponse(body))


@app.get("/auth/tokens")
async def auth_tokens_list():
    """The API tokens on file, without their hashes; no route ever returns a raw token again."""
    return {"tokens": cfgmod.list_api_tokens()}


@app.post("/auth/tokens")
async def auth_tokens_create(request: Request, name: str = Form(""), scope: str = Form("full")):
    """Create a token and return the raw value this one time.

    Only a browser session may do it, never a token: otherwise a leaked token could mint itself permanent
    successors and revoking it would achieve nothing.
    """
    if (refusal := _browser_session_refusal(request, 'mint_token')) is not None:
        return refusal
    try:
        made = cfgmod.create_api_token(name, scope)
    except cfgmod.UnknownTokenScope:
        return _refusal(400, 'unknown_scope')
    label, scope_given, prefix = (made.get(key, '') for key in ('name', 'scope', 'prefix'))
    _sec(request, 'token_created', detail=f'{label} ({scope_given}, {prefix})')
    return {"ok": True, **made}


@app.post("/auth/tokens/revoke")
async def auth_tokens_revoke(request: Request, id: str = Form(...)):
    """Revoke a token. A token may revoke itself, so a lost device's credential can be cut off even without a
    browser at hand."""
    gone = cfgmod.revoke_api_token(id)
    if gone:
        _sec(request, 'token_revoked', detail=str(id)[:40])
    return {"ok": gone}


def _forget_push_devices(token: str) -> None:
    """Devices subscribed under this login get no more of the account's push notices."""
    try:
        webpush.huy_theo_phien(_main().push_session_hash(token))
    except Exception as exc:  # noqa: BLE001
        print(f'[webpush] logout cleanup: {type(exc).__name__}: {exc}', file=sys.stderr)


@app.post("/auth/logout")
async def auth_logout(request: Request):
    token = request.cookies.get('naota_session', '')
    _forget_push_devices(token)
    if token and cfgmod.valid_session(token):
        _sec(request, 'logout')
    cfgmod.drop_session(token)
    answer = JSONResponse({"ok": True})
    answer.delete_cookie('naota_session', path='/')
    return answer


async def _turn_off_code_refusal(settings, code: str, visitor):
    """With 2FA on (or its key broken), None for a right code, else the 401 asking for one.

    An empty box is not a failed try: the dashboard asks for the code only after this answer."""
    typed = (code or '').strip()
    if typed:
        if _check_second_factor(settings, typed) is not None:
            return None
        await _failed_try(visitor)
    return _refusal(401, 'code_to_turn_off', needs_2fa=True)


def _wipe_account(settings) -> None:
    """Save `settings` with the login cleared but the 2FA block kept for the next password."""
    account = {key: value for key, value in (settings.get('auth') or {}).items()
               if key != 'env_applied'}
    account.update(dict.fromkeys(('username', 'password_hash', 'salt'), ''))
    settings['auth'] = account
    # The one save allowed to clear the account (config._keep_owner_account turns down all the
    # others), because the owner asked for it; the next account form counts as a first one
    # again (config.owner_known).
    cfgmod.write_settings(settings, clear_account=True)
    cfgmod.release_owner()
    cfgmod.clear_sessions()


@app.post("/auth/disable")
async def auth_disable(request: Request, password: str = Form(""), code: str = Form("")):
    """Remove the sign-in requirement by clearing the password (security report C2).

    This used to need no password, accept an API token and wipe 2FA as well, so one click on a borrowed session or a
    leaked token opened the dashboard and its Terminal to anyone who could reach it, and 2FA was gone for good. Now:
    - only a browser session, never an API token (as for /auth/2fa/*);
    - only on a local machine reached directly: on a public bind (require_login) or through a tunnel/proxy it would
      expose the dashboard to the Internet or reopen /auth/setup to anyone;
    - the current password, plus a valid code or recovery code when 2FA is on;
    - the 2FA block is KEPT and applies again as soon as a password is set.
    """
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    if cfgmod.require_login() or not _main().direct_local_request(request):
        return _refusal(403, 'reachable_from_outside')
    visitor = security_log.client_ip(request) or '?'
    if _login_locked(visitor):
        return _too_many_attempts()
    settings = cfgmod.read_settings()
    if not cfgmod.auth_enabled(settings):
        return _already('login_was_off')
    if people_store.live_accounts():
        return _refusal(409, 'staff_still_here')
    if not cfgmod.verify_password(password, settings):
        await _failed_try(visitor)
        return _wrong_current_password()
    if cfgmod.totp_enabled(settings) or cfgmod.totp_hong(settings):
        if (refusal := await _turn_off_code_refusal(settings, code, visitor)) is not None:
            return refusal
        # Checking the code saved its step or spent a recovery code, so read the file again.
        settings = cfgmod.read_settings()
    _LOGIN_FAILS.pop(visitor, None)
    _wipe_account(settings)
    _sec(request, 'login_disabled')
    return {"ok": True}


# ---- Security tab of the Account page ----------------------------------------------------------
# Browser session only, as for /auth/2fa/*: a leaked API token must not list the owner's
# devices or sign them out.
_SIGN_IN_EVENTS = ('login_ok', 'login_new_network')
_FAILED_SIGN_IN_EVENTS = ('login_fail', 'login_2fa_fail', 'login_locked')


def _failures_last_week(events) -> int:
    since = time.time() - 7 * 24 * 3600
    return sum(1 for ev in events
               if ev.get('event') in _FAILED_SIGN_IN_EVENTS and float(ev.get('ts') or 0) >= since)


@security_app.get("/auth/security")
async def auth_security(request: Request, limit: int = 100):
    """All the Security tab shows: account state, signed-in devices and the security log."""
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    cfg = cfgmod.read_settings()
    wanted = max(1, min(int(limit or 100), 500))
    events = security_log.recent(wanted)

    def latest(kinds):
        return next((ev for ev in events if ev.get('event') in kinds), None)

    cookie = request.cookies.get('naota_session', '')
    return {
        "ok": True,
        "username": (cfg.get('auth') or {}).get('username', ''),
        "has_password": cfgmod.auth_enabled(cfg),
        "totp_enabled": cfgmod.totp_enabled(cfg),
        "totp_broken": cfgmod.totp_hong(cfg),
        "public": cfgmod.require_login(),
        "env_password_set": bool(cfgmod.clean_password(os.getenv('NAOTA_ADMIN_PASSWORD', ''))),
        "reset_2fa_env_set": bool(str(os.getenv('NAOTA_RESET_2FA', '') or '').strip()),
        "tokens": len(cfgmod.list_api_tokens()),
        "sessions": cfgmod.list_sessions(cookie),
        "last_login": latest(_SIGN_IN_EVENTS),
        "fails_7d": _failures_last_week(events),
        "outside_change": latest(('auth_changed_outside',)),
        "events": events,
    }


@security_app.post("/auth/sessions/revoke")
async def auth_sessions_revoke(request: Request, id: str = Form(''), others: str = Form('')):
    """Sign out one device (`id` from /auth/security) or, with `others=1`, every device except this one. No
    password: ending sessions only removes access, it never grants any."""
    if (refusal := _browser_session_refusal(request)) is not None:
        return refusal
    current = request.cookies.get('naota_session', '')
    if others:
        count = cfgmod.other_session_count(current)
        cfgmod.clear_sessions(keep=current)
        _sec(request, 'sessions_revoked', detail=f'all other devices ({count})')
        return {"ok": True, "ended": count}
    if not id:
        return _auth_error(400, 'Thiếu thiết bị cần đăng xuất.', 'No device given.')
    if current and cfgmod.session_id(current) == id:
        return _auth_error(400, 'Đây là thiết bị đang dùng: bấm Đăng xuất.',
                           'This is the device you are using: use Log out.')
    gone = cfgmod.drop_session_by_id(id)
    if gone:
        _sec(request, 'sessions_revoked', detail=f'one device ({id[:8]})')
    return {"ok": gone, "ended": 1 if gone else 0}


def register(fastapi_app, deps: OwnerAuthDeps) -> None:
    """Mount the page, /stop, sign-in and the account routes (the first auth block)."""
    _wiring['deps'] = deps
    fastapi_app.include_router(app)


def register_security(fastapi_app) -> None:
    """Mount the Security tab routes, at the spot main.py kept for them."""
    fastapi_app.include_router(security_app)
