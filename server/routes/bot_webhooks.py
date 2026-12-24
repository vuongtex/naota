"""Customer bots: the public webhooks platforms call, their setup screens, and the Chatbot page.

Webhooks here are reachable from the Internet, so each one refuses an oversized body before
reading it and checks the platform's signature before looking inside:

    WhatsApp, Messenger, Threads   Meta's X-Hub-Signature-256 against the saved app secrets
    Zalo OA                        X-ZEvent-Signature against the saved OA secret keys
    WeChat                         signature of the machine-wide Token (inside wechat_bot)
    /chatbot-api/v1/turn           bearer key of an internal API account (inside channels/api.py)

The rest is setup: the Messenger wizard and Facebook login, Threads login, Zalo OA OAuth and
domain check, `/channels/webhook-info` (what the owner pastes into a platform), and `/chatbots*`,
the dedicated bots that answer the owner's customers.
"""

import html
import importlib
import inspect
import json
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

import bot_disclosure
import bot_rules
import brain_ident
import channel_accounts
import channels
import chatbot_cuoc_chat
import chatbot_log
import chatbot_runtime
import chatbot_store
import config as cfgmod
import conversations
import lang_registry
import localefmt
import messenger_bot
import messenger_oauth
import messenger_setup
import owner_channels
import web_security
import wechat_bot
import whatsapp_bot
import zalo_oa_bot
import zalo_oa_oauth
from routes import channels as channel_routes


@dataclass
class BotWebhooksDeps:
    """What main.py lends this module, wrapped in lambdas there so a test that swaps
    `main.<name>` is still the one called."""

    setup_error: Callable[..., JSONResponse]     # main._setup_error(message, status=400)
    tailnet_warning: Callable[[str], str]         # tailnet_only_warning below, through main
    messenger_secrets: Callable[[], list]         # main._ms_account_secrets()
    read_md: Callable[[Any], tuple]
    agents_dir: Callable[[str], Any]
    agent_model: Callable[[str, str], dict]       # main._model_cua_agent(brain, slug)


_DEPS: BotWebhooksDeps | None = None

router = APIRouter()
chatbots_router = APIRouter()


def _refuse(message, status: int = 400):
    return _DEPS.setup_error(message, status)


# Fixed owner-facing texts, (Vietnamese, English); `_text(key)` picks the reader's language.
_TEXTS = {
    'not_webhook': ('Kênh này không dùng webhook', 'This channel does not use a webhook'),
    'pack_hook_failed': ('Kênh này chưa trả được địa chỉ webhook',
                         'This channel could not give its webhook address'),
    'wechat_port': (
        'WeChat chỉ gọi được địa chỉ công khai ở cổng 443 (https) hoặc 80. Mở Naota bằng tên miền '
        'HTTPS rồi mở lại form này để lấy đúng địa chỉ.',
        'WeChat can only call a public address on port 443 (https) or 80. Open Naota through its '
        'HTTPS domain, then reopen this form to get the right address.',
    ),
    'no_messenger_account': ('Không có tài khoản Messenger này', 'No such Messenger account'),
    'no_threads_account': ('Không có tài khoản Threads này', 'No such Threads account'),
    'no_zalo_oa_account': ('Không có tài khoản Zalo OA này', 'No such Zalo OA account'),
    'no_bot': ('Không có bot nào id đó', 'No bot with that id'),
    'tick_a_page': ('Hãy tick ít nhất một Fanpage.', 'Tick at least one Page.'),
    'no_instagram': ('Trang này chưa nối Instagram', 'This Page has no Instagram connected'),
    'no_ig_account': ('Trang này chưa gắn tài khoản Instagram chuyên nghiệp nào.',
                      'This Page has no Instagram professional account linked.'),
    'bad_comment_mode': ('Chế độ bình luận không hợp lệ', 'Invalid comment mode'),
    'bad_mode': ('Chế độ không hợp lệ', 'Invalid mode'),
    'signin_expired': ('Phiên đăng nhập đã hết hạn', 'This sign-in expired'),
    'bad_site_code': (
        'Không đọc được mã xác thực. Dán tên file zalo_verifier...html, thẻ meta hoặc chính mã đó.',
        'Could not read a verification code. Paste the zalo_verifier...html file name, the meta tag '
        'or the code itself.',
    ),
    'facebook_ok': ('✓ Đã đăng nhập Facebook', '✓ Signed in with Facebook'),
    'facebook_failed': ('⚠ Chưa đăng nhập được', '⚠ Sign-in did not finish'),
    'threads_ok': ('✓ Đã nối Threads', '✓ Threads connected'),
    'threads_failed': ('⚠ Chưa nối được Threads', '⚠ Threads did not connect'),
    'zalo_oa_ok': ('✓ Đã cấp quyền Zalo OA', '✓ Zalo OA access granted'),
    'zalo_oa_failed': ('⚠ Chưa cấp quyền được', '⚠ Access was not granted'),
    'never_seen': ('chưa nhận lần nào', 'none received yet'),
}


def _text(key: str) -> str:
    return localefmt.chu(*_TEXTS[key])


# ---- Shared by every webhook ----
WEBHOOK_BODY_MAX = 2_000_000


def public_origin(request: Request) -> str:
    """Scheme and host the outside world reaches Naota at, following a reverse proxy's
    X-Forwarded-* headers."""
    headers = request.headers
    return web_security.external_base(
        request.url.scheme,
        request.url.netloc,
        headers.get('x-forwarded-proto', ''),
        headers.get('x-forwarded-host', ''),
    )


def form_switch_on(value) -> bool:
    """On/off fields of the forms: empty, "0" and "false" are off, anything else is on."""
    return str(value).strip() not in ('', '0', 'false')


def verify_token_for(section: str) -> str:
    """The verify token kept in settings[section]; one is minted and saved on first use."""
    kept = str((cfgmod.read_settings().get(section, {}) or {}).get('verify_token') or '').strip()
    if kept:
        return kept
    minted = secrets.token_urlsafe(24)
    cfgmod.update_settings({section: {'verify_token': minted}})
    return minted


def stored_app_secrets(channel: str, splitter, label: str) -> list:
    """App secrets saved on the `channel` accounts, empty ones skipped. A read error is logged and
    ends the list early instead of failing the webhook."""
    collected = []
    try:
        for account in channel_accounts.list_accounts(channel=channel):
            secret = splitter(channel_accounts.get_token(account.get('id', ''))).get('app_secret')
            if secret:
                collected.append(secret)
    except Exception as exc:
        print(f'[{label} secrets] {type(exc).__name__}: {exc}', file=sys.stderr)
    return collected


async def read_capped_body(request: Request, limit: int = WEBHOOK_BODY_MAX):
    """The request body, or None as soon as it is known to be larger than `limit`.

    These webhooks once read the whole body before measuring it, which let anyone park a
    multi-gigabyte POST in memory. A declared Content-Length over the cap is now refused unread,
    and a streamed body is dropped the moment its running size passes the cap."""
    try:
        declared = int(request.headers.get('content-length') or 0)
    except ValueError:
        return None
    if declared > limit:
        return None
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return None
    return bytes(body)


def _subscribe_echo(request: Request, expected: str):
    """Meta's subscription probe: echo hub.challenge only when hub.verify_token matches."""
    query = request.query_params
    offered = str(query.get('hub.verify_token') or '')
    subscribing = query.get('hub.mode') == 'subscribe' and offered
    if subscribing and secrets.compare_digest(offered, expected):
        return PlainTextResponse(str(query.get('hub.challenge') or ''))
    return PlainTextResponse('forbidden', status_code=403)


async def _signed_meta_payload(request: Request, verify, app_secrets: list):
    """(payload, None) for a Meta webhook body that passes the size cap and the HMAC check, else
    (None, the refusal to send). The body is not parsed until the signature is good."""
    body = await read_capped_body(request)
    if body is None:
        return None, PlainTextResponse('too large', status_code=413)
    if not verify(body, request.headers.get('x-hub-signature-256', ''), app_secrets):
        return None, PlainTextResponse('bad signature', status_code=401)
    try:
        return json.loads(body.decode('utf-8') or '{}'), None
    except Exception:
        return None, PlainTextResponse('bad json', status_code=400)


async def _json_body(request: Request) -> dict:
    """JSON of a setup request; {} when the body is missing or is not JSON."""
    try:
        return await request.json()
    except Exception:
        return {}


def _bots_of(account_id: str) -> list:
    """The bots answering through an account, as the setup cards list them."""
    return [
        {'id': bot['id'], 'name': bot.get('name'), 'enabled': bool(bot.get('enabled'))}
        for bot in chatbot_store.bots_using_account(account_id)
    ]


def _restart_enabled_bots(account_id: str) -> None:
    for bot in chatbot_store.bots_using_account(account_id):
        if bot.get('enabled'):
            chatbot_runtime.start_bot(bot['id'])


def _account_of(account_id: str, channel: str):
    """The saved account when it exists and belongs to `channel`, else None."""
    account = channel_accounts.get_account(account_id)
    if account and account.get('channel') == channel:
        return account
    return None


_CLOSE_TAB_SCRIPT = '<script>setTimeout(function(){try{window.close()}catch(e){}},1500)</script>'


def _login_landing(heading: str, message: str, close_tab: bool) -> HTMLResponse:
    """Small dark page left in the provider's popup tab after a login redirect."""
    page = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'><title>Naota</title></head>"
        "<body style='font-family:system-ui,sans-serif;font-size:18px;"
        "background:#111;color:#eee;text-align:center;padding:72px 16px'>"
        f'<h2>{html.escape(heading)}</h2><p>{html.escape(message)}</p>'
    )
    if close_tab:
        page += _CLOSE_TAB_SCRIPT
    return HTMLResponse(page + '</body></html>')


# ---- WhatsApp (owner control channel and customer bots share one webhook) ----
@router.get('/whatsapp/webhook')
async def whatsapp_webhook_verify(request: Request):
    """Subscription probe Meta sends while the WhatsApp webhook is being configured."""
    return _subscribe_echo(request, verify_token_for('whatsapp'))


@router.post('/whatsapp/webhook')
async def whatsapp_webhook(request: Request):
    """Incoming WhatsApp traffic on a public URL; unsigned or oversized requests are refused unread."""
    customer_secrets = stored_app_secrets('whatsapp', whatsapp_bot.split_credentials, 'whatsapp')
    every_secret = owner_channels.whatsapp_app_secrets(customer_secrets)
    payload, refusal = await _signed_meta_payload(request, whatsapp_bot.verify_signature, every_secret)
    if refusal is not None:
        return refusal
    # Meta sends again whatever is not acknowledged at once, so the work is only scheduled here.
    return {'ok': True, 'messages': await whatsapp_bot.handle_webhook(payload)}


@router.post('/chatbot-api/v1/turn')
async def chatbot_api_turn(request: Request):
    """One turn on the internal API channel. channels/api.py owns all the checks and the reply;
    this endpoint just passes the request through, refusing early before any body is buffered."""
    import channels.api as api_channel

    bearer = request.headers.get('authorization', '')
    caller = request.client.host if request.client else ''
    headers = dict(request.headers)

    def reply(status, body):
        wait = {'Retry-After': '900'} if body.get('code') == 'banned' else None
        return JSONResponse(body, status_code=status, headers=wait)

    account, refusal = api_channel.gate(bearer, caller, headers)
    if refusal:
        return reply(*refusal)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > api_channel.BODY_MAX:
            return reply(*api_channel.too_large())
    answer = await api_channel.handle_http(bearer, caller, headers, bytes(body), account=account)
    return reply(*answer)


# ---- What the owner pastes into each platform ----
_TAILNET_WARNING = (
    'Địa chỉ .ts.net của Tailscale chỉ máy trong tailnet của bạn mở được, máy chủ Zalo hay '
    'Facebook ở ngoài Internet không gọi tới được (Zalo báo lỗi 408). Dùng tên miền riêng '
    'trỏ vào Naota (Cài đặt, Tên miền) hoặc Cloudflare Tunnel, mở Naota bằng địa chỉ đó rồi '
    'mở lại form này.',
    "A Tailscale .ts.net address only opens for devices in your tailnet, so Zalo's or "
    "Facebook's servers on the Internet cannot reach it (Zalo reports HTTP 408). Point your "
    'own domain at Naota (Settings, Domain) or use a Cloudflare Tunnel, open Naota through '
    'that address, then reopen this form.',
)


def tailnet_only_warning(url: str) -> str:
    """A warning for a webhook address on a *.ts.net name, "" for any other host.

    `tailscale serve` answers only the owner's own tailnet, so Zalo and Meta time out (Zalo says
    HTTP 408) while a probe sent from the server itself succeeds and hides why."""
    host = (urlparse(url).hostname or '').lower()
    return localefmt.chu(*_TAILNET_WARNING) if host.endswith('.ts.net') else ''


def _messenger_hook_info(request: Request) -> dict:
    webhook_url = public_origin(request) + '/messenger/webhook'
    return {
        'ok': True,
        'webhook_url': webhook_url,
        'verify_token': verify_token_for('messenger'),
        'https': webhook_url.startswith('https://'),
        'warning': _DEPS.tailnet_warning(webhook_url),
    }


def _zalo_oa_hook_info(request: Request) -> dict:
    webhook_url = _zalo_oa_webhook_url(request)
    return {
        'ok': True,
        'webhook_url': webhook_url,
        'verify_token': '',
        'https': webhook_url.startswith('https://'),
        'warning': _DEPS.tailnet_warning(webhook_url),
        'site_verify': True,
        'site_codes': _zalo_oa_site_codes(),
        'oauth_redirect': public_origin(request) + zalo_oa_oauth.CALLBACK_PATH,
    }


def _wechat_hook_info(request: Request) -> dict:
    webhook_url = public_origin(request) + '/wechat/webhook'
    warning = ''
    # WeChat also accepts plain http on port 80, so this is only a hint and https stays True.
    if not webhook_url.startswith('https://'):
        warning = _text('wechat_port')
    return {
        'ok': True,
        'webhook_url': webhook_url,
        'verify_token': _wechat_token(),
        'https': True,
        'warning': warning,
    }


_BUILT_IN_HOOK_INFO = {
    'messenger': _messenger_hook_info,
    'zalo_oa': _zalo_oa_hook_info,
    'wechat': _wechat_hook_info,
}


async def _pack_hook_info(channel: str, request: Request):
    """Answer of a pack channel's optional `webhook_info(base_url, params)` hook (sync or async),
    or None when the channel has no such hook. ok False turns into an error response whose code
    is the hook's "status" field, 400 when it gives none."""
    hook = getattr(channels.module(channel), 'webhook_info', None)
    if not callable(hook):
        return None
    try:
        info = hook(public_origin(request), dict(request.query_params))
        if inspect.isawaitable(info):
            info = await info
    except Exception as exc:  # noqa: BLE001
        print(f'[webhook-info] {channel}: {type(exc).__name__}: {exc}', file=sys.stderr)
        info = {
            'ok': False,
            'error': _text('pack_hook_failed'),
            'status': 502,
        }
    info = dict(info or {})
    status = info.pop('status', None)
    if info.get('ok') is False:
        return JSONResponse(info, status_code=int(status or 400))
    return {'ok': True, **info}


@router.get('/channels/webhook-info')
async def channels_webhook_info(request: Request, channel: str = ''):
    """What the owner pastes into a webhook-based platform (Messenger, Zalo OA, WeChat, pack channels):
    the callback address, the verify token and any warning about the address."""
    wanted = str(channel or '').strip().lower()
    built_in = _BUILT_IN_HOOK_INFO.get(wanted)
    if built_in is not None:
        return built_in(request)
    from_pack = await _pack_hook_info(wanted, request)
    if from_pack is not None:
        return from_pack
    return JSONResponse({'ok': False, 'error': _text('not_webhook')}, status_code=400)


# ---- Messenger: webhook ----
@router.get('/messenger/webhook')
async def messenger_webhook_verify(request: Request):
    """Subscription probe Meta sends while the Messenger webhook is being configured."""
    return _subscribe_echo(request, verify_token_for('messenger'))


@router.post('/messenger/webhook')
async def messenger_webhook(request: Request):
    """Incoming Messenger events on a public URL; unsigned or oversized requests are refused unread."""
    payload, refusal = await _signed_meta_payload(
        request, messenger_bot.verify_signature, _DEPS.messenger_secrets()
    )
    if refusal is not None:
        return refusal
    # Meta wants an answer within seconds; each event gets its own task.
    return {'ok': True, 'events': await messenger_bot.handle_webhook(payload)}


# ---- Messenger: connection wizard, Facebook login and health check ----
# The card on the Connections page drives these. messenger_setup talks to the Graph API; this part
# saves the resulting account and restarts its bots. No response ever carries a token.
def _no_messenger_account():
    return _refuse(_text('no_messenger_account'), 404)


def _messenger_hook_url(request: Request) -> str:
    return public_origin(request) + '/messenger/webhook'


def _app_id_of(account: dict) -> str:
    return str((account.get('meta') or {}).get('app_id') or '').strip()


def _page_view(account: dict) -> dict:
    """A Messenger account as the card shows it (never with its token)."""
    account_id = account.get('id', '')
    meta = account.get('meta') or {}
    bots = _bots_of(account_id)
    return {
        'id': account.get('id'),
        'label': account.get('label'),
        'page_id': account.get('external_id'),
        'page_name': meta.get('bot_name', ''),
        'app_id': meta.get('app_id', ''),
        'brain': account.get('brain', ''),
        'comments': messenger_bot.comment_mode(account_id),
        'instagram': messenger_bot.instagram_of(account_id),
        'private_reply': messenger_bot.private_reply_on(account_id),
        'bots': bots,
    }


def _page_view_of(account_id: str, fallback=None) -> dict:
    return _page_view(channel_accounts.get_account(account_id) or fallback or {})


def _saved_secret(app_id: str, accounts=None) -> str:
    """The app secret stored (encrypted) with any connected Page of `app_id`, or "". It never
    leaves the server."""
    wanted = str(app_id or '').strip()
    if not wanted:
        return ''
    if accounts is None:
        accounts = channel_accounts.list_accounts(channel='messenger')
    for account in accounts:
        if _app_id_of(account) == wanted:
            token = channel_accounts.get_token(account.get('id', ''))
            secret = messenger_bot.split_credentials(token).get('app_secret', '')
            if secret:
                return secret
    return ''


def _saved_apps() -> list:
    """[{app_id, pages}] of the Meta apps behind connected Pages whose secret is still on file, so
    another Page can be added with nothing but a fresh Facebook login. Secrets are not included."""
    apps: dict = {}
    for account in channel_accounts.list_accounts(channel='messenger'):
        app_id = _app_id_of(account)
        if not (app_id and _saved_secret(app_id, [account])):
            continue
        meta = account.get('meta') or {}
        name = meta.get('bot_name') or account.get('label') or account.get('external_id') or ''
        apps.setdefault(app_id, {'app_id': app_id, 'pages': []})['pages'].append(name)
    return list(apps.values())


def _typed_or_saved_secret(body: dict) -> str:
    """A secret typed into the form wins (a rotated one must work); else the one on file."""
    typed = str(body.get('app_secret') or '').strip()
    return typed or _saved_secret(body.get('app_id'))


def _page_answered(account_id: str, page_id: str) -> bool:
    if page_id in messenger_bot.registered():
        return True
    return any(bot.get('enabled') for bot in chatbot_store.bots_using_account(account_id))


def _save_page(webhook_url: str, page_id: str, app_id, app_secret, linked: dict, label='', brain='',
               extra_meta=None) -> tuple:
    """Store a Page's Messenger account after `messenger_setup.connect` succeeded, for the manual
    wizard and the Facebook login alike. An existing account of the Page is updated and its live
    bots restarted; otherwise a new one is created. Returns (account id, error text, updated)."""
    token = f"{page_id} {linked['page_token']} {str(app_secret or '').strip()}"
    meta = {
        'bot_name': linked.get('page_name', ''),
        'app_id': str(app_id or '').strip(),
        'webhook_url': webhook_url,
        **(extra_meta or {}),
    }
    current = channel_accounts.owner_of(page_id, 'messenger')
    if current:
        account_id = current['id']
        merged = {**(current.get('meta') or {}), **meta}
        updated, problem = channel_accounts.update_account(
            account_id, {'token': token, 'external_id': page_id, 'meta': merged}
        )
        if not updated:
            return '', problem, True
        _restart_enabled_bots(account_id)
        return account_id, '', True
    account_id, problem = channel_accounts.create_account({
        'channel': 'messenger',
        'token': token,
        'external_id': page_id,
        'meta': meta,
        'label': str(label or '').strip() or linked.get('page_name', '') or page_id,
        'brain': str(brain or '').strip(),
    })
    return account_id, problem or '', False


def _report_with_bot_row(linked: dict, account_id: str, page_id: str) -> dict:
    """The connect checklist plus a last row saying whether a bot answers on the Page."""
    report = linked.get('check') or {}
    report.setdefault('items', []).append(messenger_setup._item(
        'bot',
        True if _page_answered(account_id, page_id) else None,
        ('Có bot đang trực', 'A bot is answering'),
        '',
        ('Vào Chatbot, Bot, tạo hoặc bật bot cho kênh này.',
         'Open Chatbot, Bots and create or turn on a bot for this channel.'),
    ))
    return report


@router.get('/messenger/setup')
async def messenger_setup_info(request: Request, brain: str = ''):
    """Everything the wizard shows up front: callback address, https flag, verify token, saved Pages."""
    webhook_url = _messenger_hook_url(request)
    origin = public_origin(request)
    # Every Page is listed whichever brain is open: a Page belongs to the whole install and the
    # Fanpage tools reach all of them. `brain` only says where a newly added Page is filed.
    return {
        'ok': True,
        'webhook_url': webhook_url,
        'https': webhook_url.startswith('https://'),
        'verify_token': verify_token_for('messenger'),
        'accounts': [_page_view(entry) for entry in channel_accounts.list_accounts(channel='messenger')],
        'apps': _saved_apps(),
        'oauth_redirect': origin + messenger_oauth.CALLBACK_PATH,
        'privacy_url': origin + messenger_oauth.PRIVACY_PATH,
    }


@router.post('/messenger/connect')
async def messenger_connect(request: Request):
    """Manual wizard: Page ID, App ID, App secret and a user or Page token become a saved account with a
    long-lived Page token, the webhook registered on the app and the Page subscribed to it."""
    body = await _json_body(request)
    page_id = str(body.get('page_id') or '').strip()
    secret = _typed_or_saved_secret(body)
    webhook_url = _messenger_hook_url(request)
    app_id = body.get('app_id')
    linked = await messenger_setup.connect(
        page_id, app_id, secret, body.get('token'), webhook_url, verify_token_for('messenger')
    )
    if not linked.get('ok'):
        failure = {'ok': False, 'error': linked.get('error', ''), 'step': linked.get('step', '')}
        return JSONResponse(failure, status_code=400)
    account_id, problem, updated = _save_page(
        webhook_url, page_id, app_id, secret, linked, body.get('label'), body.get('brain')
    )
    if problem:
        return _refuse(problem)
    return {
        'ok': True,
        'updated': updated,
        'account': _page_view_of(account_id),
        'check': _report_with_bot_row(linked, account_id, page_id),
        'repair_errors': linked.get('repair_errors', []),
    }


# Facebook login: the card posts App ID and secret, opens the returned Facebook URL in a new tab,
# polls /messenger/oauth/result for the Pages and posts the ones picked to /finish. The user token
# stays inside messenger_oauth.
@router.post('/messenger/oauth/start')
async def messenger_oauth_start(request: Request):
    body = await _json_body(request)
    # With the secret left empty, an app already on file reuses its stored secret.
    started = await messenger_oauth.start(
        body.get('app_id'),
        _typed_or_saved_secret(body),
        public_origin(request) + messenger_oauth.CALLBACK_PATH,
        str(body.get('brain') or ''),
        str(body.get('label') or ''),
        instagram=bool(body.get('instagram')),
        insights=bool(body.get('insights')),
    )
    return started if started.get('ok') else JSONResponse(started, status_code=400)


@router.get('/messenger/oauth/callback')
async def messenger_oauth_callback(state: str = Query(''), code: str = Query(''),
                                   error: str = Query(''), error_description: str = Query('')):
    login = await messenger_oauth.callback(state, code, error, error_description)
    if not login.get('ok'):
        return _login_landing(_text('facebook_failed'), str(login.get('error', '')), False)
    count = len(login['pages'])
    message = localefmt.chu(
        f'Tìm thấy {count} Fanpage. Quay lại tab Naota để chọn Trang muốn nối, tab này tự đóng.',
        f'Found {count} Page(s). Go back to the Naota tab to pick the Pages to connect, '
        'this tab closes by itself.',
    )
    return _login_landing(_text('facebook_ok'), message, True)


@router.get('/messenger/oauth/result')
async def messenger_oauth_result(state: str = ''):
    """Login outcome; each Page carries `connected` so the picker pre-ticks only new ones."""
    outcome = messenger_oauth.result(state)
    if outcome.get('pages'):
        def connected(page) -> bool:
            return bool(channel_accounts.owner_of(str(page.get('id') or ''), 'messenger'))

        outcome['pages'] = [{**page, 'connected': connected(page)} for page in outcome['pages']]
    return outcome


async def _link_instagram(client, page_id: str, page_token: str, app_id: str, app_secret: str,
                          webhook_url: str) -> tuple:
    """Find the Instagram professional account on a Page and subscribe the app's `instagram`
    webhook. Returns ({"id", "username"} or {}, a note for the owner or "")."""
    ig = await messenger_setup.instagram_account(client, page_id, page_token)
    if not ig.get('ok'):
        return {}, localefmt.chu('Instagram: ', 'Instagram: ') + ig.get('error', '')
    if not ig.get('id'):
        return {}, _text('no_ig_account')
    hooked = await messenger_setup.set_instagram_webhook(
        client, app_id, app_secret, webhook_url, verify_token_for('messenger')
    )
    if hooked.get('ok'):
        return ig, ''
    return ig, localefmt.chu('Webhook Instagram: ', 'Instagram webhook: ') + hooked.get('error', '')


async def _connect_picked_page(client, login: dict, page: dict, webhook_url: str,
                               comment_mode: str) -> dict:
    """Connect one Page picked after a Facebook login; the result row the card shows for it."""
    page_id, listed_name = page['id'], page['name']
    app_id, app_secret = login['app_id'], login['app_secret']
    linked = await messenger_setup.connect(
        page_id, app_id, app_secret, login['user_token'], webhook_url,
        verify_token_for('messenger'), client=client,
    )
    failed = {'page_id': page_id, 'page_name': listed_name, 'ok': False}
    if not linked.get('ok'):
        return {**failed, 'error': linked.get('error', '')}
    extra = {'comments': comment_mode, 'login': 'facebook'}
    ig_note = ''
    if login.get('instagram'):
        ig, ig_note = await _link_instagram(
            client, page_id, linked['page_token'], app_id, app_secret, webhook_url
        )
        if ig.get('id'):
            extra.update(ig_id=ig['id'], ig_username=ig.get('username', ''), instagram='on')
    account_id, problem, updated = _save_page(
        webhook_url, page_id, app_id, app_secret, linked, login.get('label') or listed_name,
        login.get('brain', ''), extra,
    )
    if problem:
        return {**failed, 'error': problem}
    notes = list(linked.get('repair_errors', []))
    if ig_note:
        notes.append(ig_note)
    return {
        'page_id': page_id,
        'page_name': linked.get('page_name') or listed_name,
        'ok': True,
        'updated': updated,
        'account': _page_view_of(account_id),
        'check': _report_with_bot_row(linked, account_id, page_id),
        'repair_errors': notes,
    }


@router.post('/messenger/oauth/finish')
async def messenger_oauth_finish(request: Request):
    """Connect each chosen Page of a finished login, reporting per Page. The pending login is only
    dropped when every Page succeeded, so failures can be retried."""
    body = await _json_body(request)
    state = str(body.get('state') or '')
    login = messenger_oauth.take(state)
    if not login:
        return JSONResponse(messenger_oauth.result(state) | {'ok': False}, status_code=400)
    pages = {page['id']: page for page in login.get('pages') or []}
    picked = [str(page_id) for page_id in (body.get('page_ids') or []) if str(page_id) in pages]
    if not picked:
        return _refuse(_text('tick_a_page'))
    comment_mode = str(body.get('comments') or messenger_bot.COMMENT_MODE_DEFAULT)
    if comment_mode not in messenger_bot.COMMENT_MODES:
        comment_mode = messenger_bot.COMMENT_MODE_DEFAULT
    webhook_url = _messenger_hook_url(request)
    import httpx

    async with httpx.AsyncClient(timeout=25) as client:
        results = [
            await _connect_picked_page(client, login, pages[page_id], webhook_url, comment_mode)
            for page_id in picked
        ]
    if all(row['ok'] for row in results):
        messenger_oauth.forget(state)
    return {'ok': any(row['ok'] for row in results), 'results': results}


async def _merge_page_meta(account: dict, changes: dict):
    """Write `changes` into a Messenger account's meta; answer with the refreshed card view."""
    merged, problem = channel_accounts.update_account(
        account['id'], {'meta': {**(account.get('meta') or {}), **changes}}
    )
    if not merged:
        return _refuse(problem)
    return {'ok': True, 'account': _page_view_of(account['id'], account)}


async def _messenger_account_in(request: Request) -> tuple:
    """(request body, the Messenger account its `account_id` names or None)."""
    body = await _json_body(request)
    return body, _account_of(str(body.get('account_id') or '').strip(), 'messenger')


@router.post('/messenger/instagram')
async def messenger_instagram_toggle(request: Request):
    """Switch a Page's Instagram handling in Naota; when off its DMs and comments are ignored."""
    body, account = await _messenger_account_in(request)
    if account is None:
        return _no_messenger_account()
    if not (account.get('meta') or {}).get('ig_id'):
        return _refuse(_text('no_instagram'))
    return await _merge_page_meta(account, {'instagram': 'on' if body.get('on') else 'off'})


@router.post('/messenger/comments')
async def messenger_comments_mode(request: Request):
    """Pick a Page's comment handling: off, inbox (owner replies) or reply (bot replies as well)."""
    body, account = await _messenger_account_in(request)
    mode = str(body.get('mode') or '')
    if account is None:
        return _no_messenger_account()
    if mode not in messenger_bot.COMMENT_MODES:
        return _refuse(_text('bad_comment_mode'))
    return await _merge_page_meta(account, {'comments': mode})


@router.post('/messenger/private-reply')
async def messenger_private_reply_setting(request: Request):
    """Toggle the one private message a Page's bot may send a commenter (bot_private_reply).
    Matters only while the Page's comments are in "reply" mode."""
    body, account = await _messenger_account_in(request)
    if account is None:
        return _no_messenger_account()
    switched_on = body.get('on') in (True, 1, '1', 'on', 'true')
    return await _merge_page_meta(account, {'private_reply': 'on' if switched_on else 'off'})


@router.get('/messenger/privacy')
async def messenger_privacy():
    """Public privacy and data-deletion page a Meta app must link to before going Live."""
    try:
        brand = str(cfgmod.read_settings().get('workspace_name') or '') or 'NAOTA'
    except Exception:
        brand = 'NAOTA'
    try:
        names = [
            (account.get('meta') or {}).get('bot_name') or account.get('label') or ''
            for account in channel_accounts.list_accounts(channel='messenger')
        ]
    except Exception:
        names = []
    return HTMLResponse(messenger_oauth.privacy_html(brand, names))


async def _instagram_row(client, creds: dict, app_id: str, webhook_url: str, repairing: bool,
                         problems: list) -> dict:
    """Checklist row of a Page's linked Instagram account; repair mode re-subscribes its webhook."""
    page_id, page_token, app_secret = creds['page_id'], creds['access_token'], creds['app_secret']
    if repairing and webhook_url.startswith('https://'):
        hooked = await messenger_setup.set_instagram_webhook(
            client, app_id, app_secret, webhook_url, verify_token_for('messenger')
        )
        if not hooked.get('ok'):
            problems.append(hooked.get('error', ''))
    ig = await messenger_setup.instagram_account(client, page_id, page_token)
    token_info = await messenger_setup.debug_token(client, page_token, app_id, app_secret)
    subscribed = await messenger_setup.instagram_webhook(client, app_id, app_secret)
    return messenger_setup.instagram_item(ig, token_info.get('scopes', []), subscribed)


@router.post('/messenger/check')
async def messenger_check(request: Request):
    """Run the health checklist for a saved Page again; with `repair: true` the app webhook and the
    Page subscription are re-created first."""
    body = await _json_body(request)
    account_id = str(body.get('account_id') or '').strip()
    account = _account_of(account_id, 'messenger')
    if not account:
        return _no_messenger_account()
    creds = messenger_bot.split_credentials(channel_accounts.get_token(account_id))
    meta = account.get('meta') or {}
    repairing = bool(body.get('repair'))
    webhook_url = _messenger_hook_url(request)
    if not webhook_url.startswith('https://'):
        webhook_url = meta.get('webhook_url', '')
    page_id, page_token, app_secret = creds['page_id'], creds['access_token'], creds['app_secret']
    problems = []
    import httpx

    async with httpx.AsyncClient(timeout=25) as client:
        app_id = meta.get('app_id', '')
        if not app_id:
            # Accounts saved before the app id was kept: read it off the token and store it.
            probe = await messenger_setup.debug_token(client, page_token)
            app_id = probe.get('app_id', '') if probe.get('ok') else ''
            if app_id:
                channel_accounts.update_account(account_id, {'meta': {**meta, 'app_id': app_id}})
        if repairing and app_id:
            repaired = await messenger_setup.repair(
                client, page_id, page_token, app_id, app_secret, webhook_url,
                verify_token_for('messenger'),
            )
            problems = repaired.get('errors', [])
        answered = _page_answered(account_id, page_id)
        report = await messenger_setup.run_checks(
            client, page_id, page_token, app_secret, app_id, webhook_url, answered
        )
        rows = report.setdefault('items', [])
        if meta.get('ig_id') and app_id:
            ig_row = await _instagram_row(client, creds, app_id, webhook_url, repairing, problems)
            rows.append(ig_row)
        # A flawless setup can still drop messages, so the Page inbox is compared with Naota's;
        # repair mode files whatever went missing.
        inbound = await messenger_setup.inbound_check(
            client, account_id, page_id, page_token, app_secret, repair=repairing
        )
        rows.append(inbound['item'])
        if inbound['item']['ok'] is False:
            report['ok'] = False
    return {
        'ok': True,
        'account': _page_view_of(account_id, account),
        'check': report,
        'repair_errors': problems,
    }


# ---- Threads: answers to replies under the owner's own posts ----
# Meta posts every account's replies to one webhook and `threads_bot.handle_webhook` picks the
# account. Set up with "Log in to Threads" on the Meta card.
def _threads(part: str):
    """threads_bot or threads_oauth, imported on first use (most installs never use Threads)."""
    return importlib.import_module(f'threads_{part}')


def _threads_secrets() -> list:
    threads_bot = _threads('bot')
    return stored_app_secrets('threads', threads_bot.split_credentials, 'threads')


def _threads_view(account: dict) -> dict:
    threads_bot = _threads('bot')
    account_id = account.get('id', '')
    meta = account.get('meta') or {}
    return {
        'id': account.get('id'),
        'label': account.get('label'),
        'user_id': account.get('external_id'),
        'username': meta.get('username', ''),
        'app_id': meta.get('app_id', ''),
        'brain': account.get('brain', ''),
        'comments': threads_bot.comment_mode(account_id),
        'token_expires': meta.get('token_expires', 0),
        'last_webhook': meta.get('last_webhook', 0),
        'bots': _bots_of(account_id),
    }


def _threads_view_of(account_id: str, fallback: dict) -> dict:
    return _threads_view(channel_accounts.get_account(account_id) or fallback)


def _no_threads_account():
    return _refuse(_text('no_threads_account'), 404)


@router.get('/threads/webhook')
async def threads_webhook_verify(request: Request):
    return _subscribe_echo(request, verify_token_for('threads'))


def _note_threads_call(threads_bot, payload) -> None:
    """Stamp each addressed account with the time Threads last called; the card uses it to spot
    a webhook that was never set up."""
    try:
        for target, _field, _value in threads_bot._notifications(payload):
            account = channel_accounts.owner_of(target, 'threads') if target else None
            if account:
                stamped = {**(account.get('meta') or {}), 'last_webhook': time.time()}
                channel_accounts.update_account(account['id'], {'meta': stamped})
    except Exception as exc:
        print(f'[threads webhook mark] {type(exc).__name__}: {exc}', file=sys.stderr)


@router.post('/threads/webhook')
async def threads_webhook(request: Request):
    """Fresh replies under the owner's posts; dropped unless signed with a connected account's app secret."""
    threads_bot = _threads('bot')
    payload, refusal = await _signed_meta_payload(
        request, threads_bot.verify_signature, _threads_secrets()
    )
    if refusal is not None:
        return refusal
    _note_threads_call(threads_bot, payload)
    return {'ok': True, 'events': await threads_bot.handle_webhook(payload)}


@router.get('/threads/setup')
async def threads_setup_info(request: Request, brain: str = ''):
    """Data for the Threads block of the Meta card: dashboard URLs, verify token and connected accounts."""
    threads_oauth = _threads('oauth')
    origin = public_origin(request)
    # As with Pages, every brain sees every Threads account.
    return {
        'ok': True,
        'https': origin.startswith('https://'),
        'webhook_url': origin + '/threads/webhook',
        'verify_token': verify_token_for('threads'),
        'redirect_url': origin + threads_oauth.CALLBACK_PATH,
        'uninstall_url': origin + threads_oauth.UNINSTALL_PATH,
        'delete_url': origin + threads_oauth.DELETE_PATH,
        'accounts': [_threads_view(entry) for entry in channel_accounts.list_accounts(channel='threads')],
    }


@router.post('/threads/oauth/start')
async def threads_oauth_start(request: Request):
    threads_oauth = _threads('oauth')
    body = await _json_body(request)
    started = threads_oauth.start(
        body.get('app_id'),
        body.get('app_secret'),
        public_origin(request) + threads_oauth.CALLBACK_PATH,
        str(body.get('brain') or ''),
        str(body.get('comments') or ''),
    )
    return started if started.get('ok') else JSONResponse(started, status_code=400)


def save_threads_login(login: dict) -> tuple:
    """Create, or refresh, the Threads account a finished login stands for; a refreshed account's
    live bots restart. Returns (account id, error text)."""
    threads_bot = _threads('bot')
    profile = login.get('account') or {}
    user_id = str(profile.get('id') or '')
    username = profile.get('username', '')
    secret = login.get('app_secret', '')
    token = threads_bot.join_credentials(user_id, login.get('token', ''), secret)
    now = time.time()
    meta = {
        'username': username,
        'bot_name': profile.get('name') or username,
        'app_id': login.get('app_id', ''),
        'token_at': now,
        'token_expires': now + int(login.get('expires_in') or 0),
        'login': 'threads',
    }
    current = channel_accounts.owner_of(user_id, 'threads')
    if current:
        merged = {**(current.get('meta') or {}), **meta}
        refreshed, problem = channel_accounts.update_account(
            current['id'], {'token': token, 'external_id': user_id, 'meta': merged}
        )
        if not refreshed:
            return '', problem
        _restart_enabled_bots(current['id'])
        return current['id'], ''
    mode = login.get('comments')
    if mode not in threads_bot.COMMENT_MODES:
        mode = threads_bot.COMMENT_MODE_DEFAULT
    account_id, problem = channel_accounts.create_account({
        'channel': 'threads',
        'token': token,
        'external_id': user_id,
        'meta': {**meta, 'comments': mode},
        'label': '@' + profile['username'] if profile.get('username') else user_id,
        'brain': login.get('brain', ''),
    })
    return account_id or '', problem or ''


@router.get('/threads/oauth/callback')
async def threads_oauth_callback(state: str = Query(''), code: str = Query(''),
                                 error: str = Query(''), error_description: str = Query('')):
    threads_oauth = _threads('oauth')
    login = await threads_oauth.callback(state, code, error, error_description)
    if login.get('ok'):
        pending = threads_oauth.take(state)
        if pending:
            account_id, problem = save_threads_login(pending)
        else:
            account_id, problem = '', _text('signin_expired')
        if problem:
            login = {'ok': False, 'error': problem}
            threads_oauth._set(state, status='error', error=problem)
        else:
            threads_oauth._set(state, status='saved', account_id=account_id)
    if not login.get('ok'):
        return _login_landing(_text('threads_failed'), str(login.get('error', '')), False)
    handle = login['account'].get('username', '')
    message = localefmt.chu(
        f'Đã nối @{handle}. Quay lại tab Naota, tab này tự đóng.',
        f'@{handle} is connected. Go back to the Naota tab, this tab closes by itself.',
    )
    return _login_landing(_text('threads_ok'), message, True)


@router.get('/threads/oauth/result')
async def threads_oauth_result(state: str = ''):
    threads_oauth = _threads('oauth')
    return threads_oauth.result(state)


@router.post('/threads/comments')
async def threads_comments_mode(request: Request):
    """Pick how a Threads account's replies are handled: off, inbox (owner) or reply (bot as well)."""
    threads_bot = _threads('bot')
    body = await _json_body(request)
    mode = str(body.get('mode') or '')
    account = _account_of(str(body.get('account_id') or '').strip(), 'threads')
    if account is None:
        return _no_threads_account()
    if mode not in threads_bot.COMMENT_MODES:
        return _refuse(_text('bad_mode'))
    switched, problem = channel_accounts.update_account(
        account['id'], {'meta': {**(account.get('meta') or {}), 'comments': mode}}
    )
    if not switched:
        return _refuse(problem)
    return {'ok': True, 'account': _threads_view_of(account['id'], account)}


def _threads_rows(me: dict, meta: dict, on_duty: bool) -> list:
    """The Threads checklist: token, time left on it, a webhook call seen, a bot on duty."""
    row = messenger_setup._item
    token_ok = bool(me.get('ok'))
    rows = [row(
        'token',
        token_ok,
        ('Token Threads hợp lệ', 'The Threads token is valid'),
        '@' + me.get('username', '') if token_ok else me.get('error', ''),
        ('Bấm Đăng nhập Threads lại.', 'Click Log in to Threads again.'),
    )]
    expires_at = float(meta.get('token_expires') or 0)
    if expires_at:
        days_left = int((expires_at - time.time()) // 86400)
        rows.append(row(
            'expiry',
            days_left > 7 or None,
            ('Token còn hạn, Naota tự gia hạn', 'The token is valid and renews itself'),
            localefmt.chu(f'còn {days_left} ngày', f'{days_left} days left'),
            ('Bật một bot cho kênh này để Naota tự gia hạn, hoặc đăng nhập Threads lại.',
             'Turn on a bot for this channel so Naota renews the token, '
             'or log in to Threads again.'),
        ))
    seen_at = float(meta.get('last_webhook') or 0)
    rows.append(row(
        'webhook',
        True if seen_at else None,
        ('Threads đã gửi bình luận về Naota', 'Threads has sent replies to Naota'),
        localefmt.format_ts(seen_at, '%Y-%m-%d %H:%M') if seen_at
        else _text('never_seen'),
        ('Trong App Dashboard, Threads API, Webhooks: dán Địa chỉ webhook và Mã xác minh ở thẻ '
         'này, đăng ký trường replies, rồi chuyển app sang Live. Thử bình luận một bài của bạn '
         'để kiểm tra.',
         "In the App Dashboard, Threads API, Webhooks: paste this card's Webhook address and Verify "
         'token, subscribe to the replies field, then switch the app to Live. Reply to one of your '
         'posts to test.'),
    ))
    rows.append(row(
        'bot',
        True if on_duty else None,
        ('Có bot đang trực', 'A bot is answering'),
        '',
        ('Vào Chatbot, Bot, tạo hoặc bật bot cho kênh Threads.',
         'Open Chatbot, Bots and create or turn on a bot for the Threads channel.'),
    ))
    return rows


@router.post('/threads/check')
async def threads_check(request: Request):
    """Checklist for one Threads account: valid token, time left on it, webhook seen, a bot on duty."""
    import httpx
    threads_bot = _threads('bot')
    body = await _json_body(request)
    account_id = str(body.get('account_id') or '').strip()
    account = _account_of(account_id, 'threads')
    if account is None:
        return _no_threads_account()
    creds = threads_bot.split_credentials(channel_accounts.get_token(account_id))
    async with httpx.AsyncClient(timeout=20) as client:
        me = await threads_bot.whoami(client, creds.get('access_token', ''))
    on_duty = creds.get('user_id') in threads_bot.registered() or any(
        bot.get('enabled') for bot in chatbot_store.bots_using_account(account_id)
    )
    rows = _threads_rows(me, account.get('meta') or {}, on_duty)
    return {
        'ok': True,
        'account': _threads_view_of(account_id, account),
        'check': {'ok': all(entry['ok'] is not False for entry in rows), 'items': rows},
    }


@router.post('/threads/uninstall')
async def threads_uninstall(request: Request):
    """Deauthorize callback Threads requires. Nothing to clean up: the token simply stops working,
    which the card's checklist then reports."""
    return {'ok': True}


@router.post('/threads/delete')
async def threads_delete(request: Request):
    """Data-deletion callback Threads requires. The only third-party data Naota holds is replies in the
    owner's inbox, which the owner removes there."""
    privacy_page = public_origin(request) + '/messenger/privacy'
    return {'url': privacy_page, 'confirmation_code': secrets.token_hex(8)}


# ---- Zalo Official Account customer bots ----
# One webhook URL serves every OA; `zalo_oa_bot.handle_webhook` dispatches by OA id.
def _zalo_oa_webhook_url(request: Request) -> str:
    return public_origin(request) + '/zalo-oa/webhook'


def _zalo_oa_site_codes() -> list:
    kept = (cfgmod.read_settings().get('zalo_oa', {}) or {}).get('site_codes') or []
    return [str(code) for code in kept if str(code or '').strip()]


def _zalo_oa_key_pairs() -> list:
    """(App ID, OA secret key) of every Zalo OA account, to check webhook signatures with."""
    pairs = []
    try:
        for account in channel_accounts.list_accounts(channel='zalo_oa'):
            creds = zalo_oa_bot.split_credentials(channel_accounts.get_token(account.get('id', '')))
            if creds.get('oa_secret'):
                pairs.append((creds.get('app_id', ''), creds['oa_secret']))
    except Exception as exc:
        print(f'[zalo_oa secrets] {type(exc).__name__}: {exc}', file=sys.stderr)
    return pairs


_unsigned_zalo_oa_logged_at = [0.0]


@router.post('/zalo-oa/webhook')
async def zalo_oa_webhook(request: Request):
    """Zalo OA events on a public URL. Anything not signed by a saved OA secret key is discarded.

    Discarded requests still get 200: Zalo only stores a webhook after its "Kiểm tra" probe returns 200,
    and that probe comes before the owner can see (and paste) the OA secret key. Refusing it would
    deadlock setup, and since an unsigned request never reaches a bot, the 200 tells a forger nothing."""
    body = await read_capped_body(request)
    if body is None:
        return PlainTextResponse('too large', status_code=413)
    signature = request.headers.get('x-zevent-signature', '') or request.headers.get('mac', '')
    if not zalo_oa_bot.verify_signature(body, signature, _zalo_oa_key_pairs()):
        now = time.time()
        if now - _unsigned_zalo_oa_logged_at[0] > 60:  # one log line a minute at most
            _unsigned_zalo_oa_logged_at[0] = now
            print("[zalo_oa webhook] dropped a request no saved OA secret key signed "
                  "(Zalo's setup test, a missing or wrong OA secret key, or a stranger)",
                  file=sys.stderr)
        return {'ok': True, 'events': 0}
    try:
        payload = json.loads(body.decode('utf-8') or '{}')
    except Exception:
        return PlainTextResponse('bad json', status_code=400)
    # Zalo tries again unless it hears back within about two seconds: only schedule the work here.
    events = await zalo_oa_bot.handle_webhook(payload if isinstance(payload, dict) else {})
    return {'ok': True, 'events': events}


@router.post('/zalo-oa/oauth/start')
async def zalo_oa_oauth_start(request: Request):
    """Begin Zalo's OAuth v4 + PKCE grant. Body fields: `credentials` ("<App ID> <App secret key> <OA secret
    key>"), `brain`, `label`, and optionally `account_id` to reconnect an account whose saved keys fill gaps."""
    body = await _json_body(request)
    account_id = str(body.get('account_id') or '').strip()
    saved_token = ''
    if account_id:
        if _account_of(account_id, 'zalo_oa') is None:
            return _refuse(_text('no_zalo_oa_account'), 404)
        saved_token = channel_accounts.get_token(account_id)
    started = zalo_oa_oauth.start(
        str(body.get('credentials') or ''),
        public_origin(request) + zalo_oa_oauth.CALLBACK_PATH,
        str(body.get('brain') or ''),
        str(body.get('label') or ''),
        account_id,
        saved_token,
    )
    return started if started.get('ok') else JSONResponse(started, status_code=400)


@router.get('/zalo-oa/oauth/callback')
async def zalo_oa_oauth_callback(state: str = Query(''), code: str = Query(''),
                                 oa_id: str = Query(''), error: str = Query(''),
                                 error_description: str = Query('')):
    grant = await zalo_oa_oauth.callback(state, code, oa_id, error, error_description)
    if not grant.get('ok'):
        return _login_landing(_text('zalo_oa_failed'), str(grant.get('error', '')), False)
    shown = grant.get('oa_name') or grant.get('oa_id')
    message = localefmt.chu(
        f'OA {shown}. Quay lại tab Naota, tab này tự đóng.',
        f'OA {shown}. Go back to the Naota tab, this tab closes by itself.',
    )
    return _login_landing(_text('zalo_oa_ok'), message, True)


@router.get('/zalo-oa/oauth/result')
async def zalo_oa_oauth_result(state: str = ''):
    return zalo_oa_oauth.result(state)


async def _store_zalo_oa_grant(grant: dict) -> tuple:
    """Save a finished grant. Returns (account id, error response or None, updated)."""
    creds = grant['credentials']
    oa_id = grant['oa_id']
    oa_name = grant.get('oa_name', '')
    meta = {'bot_name': oa_name, 'login': 'zalo_oauth_v4'}
    if grant.get('account_type'):
        meta['account_type'] = grant['account_type']
    account_id = grant.get('account_id') or ''
    if not account_id:
        bound = channel_accounts.owner_of(oa_id, 'zalo_oa')
        account_id = bound['id'] if bound else ''
    if not account_id:
        account_id, problem = channel_accounts.create_account({
            'channel': 'zalo_oa',
            'token': zalo_oa_bot.dump_credentials(creds),
            'external_id': oa_id,
            'meta': meta,
            'label': str(grant.get('label') or '').strip() or oa_name or oa_id,
            'brain': str(grant.get('brain') or '').strip(),
        })
        return account_id, _refuse(problem) if problem else None, False
    current = channel_accounts.get_account(account_id) or {}
    bound_oa = current.get('external_id')
    if bound_oa and bound_oa != oa_id:
        shown = oa_name or oa_id
        return account_id, _refuse(localefmt.chu(
            f'Bạn vừa cấp quyền cho OA {shown}, không phải OA của tài khoản này. '
            'Bấm lại và chọn đúng OA.',
            f'You granted access to OA {shown}, not the OA of this account. '
            'Click again and pick the right OA.',
        )), True
    changes = {'external_id': oa_id, 'meta': {**(current.get('meta') or {}), **meta}}
    replaced, problem = await zalo_oa_bot.KEEPER.replace(account_id, creds, changes)
    if not replaced:
        return account_id, _refuse(problem), True
    _restart_enabled_bots(account_id)
    return account_id, None, True


@router.post('/zalo-oa/oauth/finish')
async def zalo_oa_oauth_finish(request: Request):
    """Store a completed grant: either a brand-new Zalo OA account or fresh tokens for the account being
    reconnected (or the one already bound to this OA), whose bots are then restarted."""
    body = await _json_body(request)
    state = str(body.get('state') or '')
    grant = zalo_oa_oauth.take(state)
    if not grant:
        return JSONResponse(zalo_oa_oauth.result(state) | {'ok': False}, status_code=400)
    account_id, refusal, updated = await _store_zalo_oa_grant(grant)
    if refusal is not None:
        return refusal
    zalo_oa_oauth.forget(state)
    return {
        'ok': True,
        'updated': updated,
        'oa_id': grant['oa_id'],
        'oa_name': grant.get('oa_name', ''),
        'account': channel_accounts.get_account(account_id),
    }


@router.post('/zalo-oa/site-verification')
async def zalo_oa_site_verification(request: Request):
    """Remember (or with `remove: true` forget) a domain verification code from Zalo, given as the file
    name, the meta tag or the bare code, so /zalo_verifier<code>.html can be served for "Verify"."""
    body = await _json_body(request)
    code = zalo_oa_bot.parse_site_code(body.get('code'))
    if not code:
        return _refuse(_text('bad_site_code'))
    others = [kept for kept in _zalo_oa_site_codes() if kept != code]
    codes = others if body.get('remove') else ([code] + others)[:10]
    cfgmod.update_settings({'zalo_oa': {'site_codes': codes}})
    return {'ok': True, 'code': code, 'site_codes': codes, 'file': f'/zalo_verifier{code}.html'}


@router.get('/zalo_verifier{code}.html')
async def zalo_oa_verifier_file(code: str):
    """Domain-ownership file Zalo downloads; only codes the owner registered are served."""
    if code not in _zalo_oa_site_codes():
        return PlainTextResponse('not found', status_code=404)
    return HTMLResponse(zalo_oa_bot.verifier_html(code))


# ---- WeChat Official Account customer bots ----
# A single URL for every account; `wechat_bot.handle_webhook` dispatches inside.
def _wechat_token() -> str:
    """The machine-wide `Token` of WeChat's server configuration.

    Minted on first use, because WeChat validates the URL before any account exists. It signs every
    webhook, so config._SECRET_PATHS keeps it encrypted; 32 hex characters meet WeChat's rules."""
    kept = str((cfgmod.read_settings().get('wechat', {}) or {}).get('webhook_token') or '').strip()
    if kept:
        return kept
    minted = secrets.token_hex(16)
    cfgmod.update_settings({'wechat': {'webhook_token': minted}})
    return minted


@router.get('/wechat/webhook')
async def wechat_webhook_verify(request: Request):
    """URL validation WeChat runs when the server settings are saved; `echostr` comes back only if signed."""
    query = request.query_params
    stamp = query.get('timestamp')
    signed = wechat_bot.fresh_timestamp(stamp) and wechat_bot.check_signature(
        _wechat_token(), query.get('signature', ''), query.get('timestamp', ''),
        query.get('nonce', ''),
    )
    if not signed:
        return PlainTextResponse('forbidden', status_code=403)
    return PlainTextResponse(str(query.get('echostr') or ''))


@router.post('/wechat/webhook')
async def wechat_webhook(request: Request):
    """Incoming WeChat messages. Verification and the immediate "success" reply live in wechat_bot
    (WeChat retries after 5 seconds); the turn itself runs as a background task."""
    body = await read_capped_body(request, wechat_bot.MAX_BODY)
    if body is None:
        return PlainTextResponse('too large', status_code=413)
    query = dict(request.query_params)
    status, reply = await wechat_bot.handle_webhook(body, query, _wechat_token())
    return PlainTextResponse(reply, status_code=status)


# ---- Dedicated chatbots: specialist bots that answer the owner's CUSTOMERS ----
# (bot-chuyen-trach-spec)
def _bot_card(record: dict) -> dict:
    """One bot record plus the live state its card on the Chatbot page shows."""
    card = dict(record)
    bot_id = card['id']
    card['status'] = chatbot_runtime.status(bot_id)
    agent = card.get('agent') or {}
    agent_brain = agent.get('brain') or 'brain'
    agent_meta, _ = _DEPS.read_md(_DEPS.agents_dir(agent_brain) / f"{agent.get('slug')}.md")
    card['agent_name'] = agent_meta.get('name') or ''
    # An agent deleted or renamed under the bot shows on the card instead of failing in silence.
    card['agent_missing'] = not agent_meta
    # The bot answers with its agent's model (blank: the agent follows the main model). Showing it
    # proves a model change on the agent reached the bot.
    card['agent_model'] = _DEPS.agent_model(agent_brain, agent.get('slug') or '').get('model') or ''
    # A live poller can still fail every turn (a broken model), so the latest turn error shows...
    card['loi_luot'] = chatbot_log.loi_gan_nhat(bot_id)
    # ...and, apart from it, a turn that ran below the configured level: the cures differ.
    card['canh_bao_luot'] = chatbot_log.canh_bao_gan_nhat(bot_id)
    # Groups that called the bot without the owner's approval, which explains its silence there.
    card['nhom_cho'] = chatbot_runtime.nhom_cho(bot_id)
    # Inbox counters (total, today, unread); a broken store leaves them empty.
    try:
        card['hoi_thoai'] = conversations.thong_ke(bot_id=bot_id)
    except Exception:
        card['hoi_thoai'] = {}
    return card


def _level_choices() -> list:
    """Label and risk warnings of each permission level, served so the page never keeps a stale
    copy promising something the server has since tightened."""
    return [
        {
            'id': level,
            'nhan': chatbot_store.nhan_muc(level),
            'canh_bao': chatbot_store.canh_bao_muc(level),
            'can_xac_nhan': level in chatbot_store.MUC_NANG,
        }
        for level in chatbot_store.MUC_QUYEN
    ]


def _held_account(account: dict, holder: dict) -> dict:
    return {
        'id': account['id'],
        'channel': account.get('channel') or '',
        'label': account.get('label') or '',
        'external_id': account.get('external_id') or '',
        'bot_id': holder.get('id') or '',
        'bot_name': holder.get('name') or '',
        'bot_brain': holder.get('brain') or '',
    }


@chatbots_router.get('/chatbots/rules')
def chatbots_rules():
    """NAOTA's built-in bot rules in display order; the locked one (the AI sentence) has no switch."""
    return {'ok': True, 'rules': bot_rules.catalog()}


@chatbots_router.post('/chatbots/ai-wording-check')
async def chatbots_ai_wording_check(text: str = Form('')):
    """Live check of the owner's AI sentence: it must still say it is an AI (bot_disclosure)."""
    reason = bot_disclosure.wording_reason(bot_disclosure.wording_problem(text))
    return {'ok': True, 'valid': not reason, 'reason': reason}


@chatbots_router.get('/chatbots')
def chatbots_list(brain: str = ''):
    """Bots with their LIVE state, not just the wanted one.

    Config and runtime state are merged in this one call so the page never paints a bot as running
    right after it died, a silent death being exactly what this view exists to expose.

    `brain` limits the list to the open brain, like the Agents and Skills pages; blank returns every
    bot (the watchdog and internal callers belong to no brain)."""
    open_brain = str(brain or '').strip()
    # brain_ident treats "brain", "path:<dir>" and the absolute path as the same brain.
    cards = [
        _bot_card(record) for record in chatbot_store.list_bots()
        if not open_brain or brain_ident.same_brain(record.get('brain'), open_brain)
    ]
    levels = _level_choices()
    # Channels a bot can run on come from the channel registry (server/channels), same reason.
    bot_channels = [
        entry for entry in channels.cho_giao_dien() if (entry.get('nang_luc') or {}).get('bot')
    ]
    free, held = [], []
    for account in channel_accounts.list_accounts() + channel_accounts.tai_khoan_ao():
        holders = chatbot_store.bots_using_account(account['id'])
        if holders:
            # Held by another bot: offered greyed out with a lock and the holder's name and brain
            # instead of vanishing from the form; the page drops those of the bot being edited.
            held.append(_held_account(account, holders[0]))
        else:
            # Unclaimed, from any brain (personal Zalo belongs to none), so the New bot form
            # offers a pick instead of asking for a token. Ticking another brain's account moves it
            # to the bot's brain (chatbot_store._nhan_brain_cho_tk) and the inbox follows the bot.
            free.append(account)
    return {
        'bots': cards,
        'lang_list': lang_registry.cho_giao_dien(),
        # What "Follow the system" means in the active-hours time zone picker (Settings, locale.tz).
        'system_tz': localefmt.ten_tz(),
        'muc_quyen': levels,
        'kenh': bot_channels,
        'tai_khoan': free,
        'tai_khoan_ban': held,
    }


@chatbots_router.post('/chatbots/verify-token')
async def chatbots_verify_token(token: str = Form(...), bot_id: str = Form(''),
                                channel: str = Form('')):
    """Legacy alias of `POST /channels/verify-token`: ask the platform which bot the token is
    (getMe) and refuse duplicates. Kept for old UI builds and bookmarks."""
    return await channel_routes.verify_token(channel, token, bot_id=bot_id)


def _ask_to_confirm(level: str, error_text: str, **extra):
    """400 asking the form to confirm a risky permission level, with that level's warnings."""
    body = {'ok': False, 'error': error_text, 'can_force': True, **extra, 'muc_quyen': level}
    body['nhan'] = chatbot_store.nhan_muc(level)
    body['canh_bao'] = chatbot_store.canh_bao_muc(level)
    return JSONResponse(body, status_code=400)


def _level_gate(level, acknowledged):
    """Hold back a raised permission level the owner has not acknowledged; None lets it pass.

    The same pattern as `POST /reminders` without a report channel: `can_force` and the reason, so
    the page asks again. Lowering the level in silence would leave a bot refusing every tool
    unnoticed."""
    if not chatbot_store.can_xac_nhan(level, acknowledged):
        return None
    return _ask_to_confirm(str(level).strip().lower(), chatbot_store.LOI_CHUA_XAC_NHAN)


def _exceptions_gate(raw, previous, acknowledged):
    """`_level_gate` for per-chat exceptions. `acknowledged` is their own flag, whose form name
    (`xac_nhan_ngoai_le`) comes back in `co` so the page knows what to send again. A list that does
    not parse passes here; the store refuses it with its own reason."""
    parsed, problem = chatbot_store.parse_ngoai_le(raw)
    if problem or not chatbot_store.can_xac_nhan_ngoai_le(parsed, previous, acknowledged):
        return None
    level = 'full' if any(entry['muc_quyen'] == 'full' for entry in parsed) else 'auto'
    return _ask_to_confirm(
        level, chatbot_store._loi(chatbot_store.LOI_CHUA_XAC_NHAN_NGOAI_LE), co='xac_nhan_ngoai_le'
    )


def _csv_ids(text) -> list:
    return [piece.strip() for piece in str(text or '').split(',') if piece.strip()]


@chatbots_router.get('/chatbots/chats')
async def chatbots_chats(account_ids: str = '', bot_id: str = '', q: str = '', limit: int = 60,
                         ticked: str = Query('', alias='chon'), chat_type: str = ''):
    """Known chats (people and groups) for the bot form's picker, named from the inbox store.

    `account_ids` are the accounts ticked in the form (the bot may not exist yet); `bot_id` adds the
    approval queue and the "chosen" flags; `chon` lists chats ticked in the form whose names are returned
    in `ten` even when search or paging hides them. Must stay registered before the `{bot_id}` routes."""
    bot = chatbot_store.get_bot(bot_id) if bot_id else None
    saved = bot or {}
    form_accounts = _csv_ids(account_ids)
    if form_accounts:
        accounts = [found for found in map(channel_accounts.get_account, form_accounts) if found]
    else:
        accounts = list(saved.get('accounts') or [])
    waiting = chatbot_runtime.nhom_cho(bot_id) if bot else []
    to_name = _csv_ids(ticked)
    listed = list(saved.get('groups') or []) + list(saved.get('people') or [])
    to_name += [str(chat) for chat in listed]
    rows = chatbot_cuoc_chat.danh_sach(accounts, q, limit, waiting, bot, chat_type=chat_type)
    return {'ok': True, 'chats': rows, 'ten': chatbot_cuoc_chat.ten_da_chon(accounts, to_name)}


@chatbots_router.get('/chatbots/zalo-labels')
async def chatbots_zalo_labels(account_ids: str = '', bot_id: str = ''):
    """Label names the owner set in the Zalo app on the ticked personal Zalo accounts, for "Never answer
    chats tagged". Account rules match `/chatbots/chats` (and it is registered before `{bot_id}`).
    `supported` is False when no such account returned labels (naota-zalo before 1.6.0, or signed out)."""
    import zalo_personal_channel

    wanted = _csv_ids(account_ids)
    if not wanted:
        bot = chatbot_store.get_bot(bot_id) if bot_id else None
        for entry in (bot or {}).get('accounts') or []:
            picked = (entry or {}).get('id') or entry if isinstance(entry, dict) else entry
            wanted.append(str(picked))
    labels = []
    supported = False
    for account_id in wanted:
        if (channel_accounts.get_account(account_id) or {}).get('channel') != 'zalo_personal':
            continue
        for label in await zalo_personal_channel.label_names(account_id):
            if label not in labels:
                labels.append(label)
        fetched = zalo_personal_channel._LABELS.get(account_id) or {}
        supported = supported or bool(fetched.get('ok'))
    return {'ok': True, 'labels': labels, 'supported': supported}


def _no_such_bot():
    return _refuse(_text('no_bot'), 404)


def _chatbots_set_listed(bot_id: str, key: str, chat_id: str, chat_ids: str, on: str):
    """Shared body of `/chatbots/{bot_id}/groups` and `/people`: allow or remove one chat (`chat_id`)
    or a batch (`chat_ids`, a JSON list ticked from the card's waiting list) in one write. Each id
    then leaves the approval queue. The poller is not restarted: `_answer` reloads the bot record on
    every turn."""
    if not chatbot_store.get_bot(bot_id):
        return _no_such_bot()
    ids, problem = chatbot_store.parse_chat_ids(chat_id, chat_ids)
    if problem:
        return _refuse(problem)
    written, problem = chatbot_store.set_listed(bot_id, key, ids, form_switch_on(on))
    if not written:
        return _refuse(problem)
    # Allowed or ignored, the owner has decided and the chat leaves the queue; an ignored chat comes
    # back by itself the next time someone calls the bot there.
    for chat in ids:
        chatbot_runtime.bo_nhom_cho(bot_id, chat)
    return {'ok': True, key: (chatbot_store.get_bot(bot_id) or {}).get(key) or [], 'done': len(ids)}


@chatbots_router.post('/chatbots/{bot_id}/people')
async def chatbots_people(bot_id: str, chat_id: str = Form(''), chat_ids: str = Form(''),
                          on: str = Form('1')):
    """Allow or remove private chatters for the bot, one (`chat_id`) or several (`chat_ids`, JSON list).
    Counterpart of `/chatbots/{bot_id}/groups` for the `chon` audience."""
    return _chatbots_set_listed(bot_id, 'people', chat_id, chat_ids, on)


@chatbots_router.post('/chatbots')
async def chatbots_create(
    name: str = Form(...), agent_slug: str = Form(...),
    brain: str = Form(''), agent_brain: str = Form(''),
    icon: str = Form(''), token: str = Form(''),
    bot_username: str = Form(''), handoff_to: str = Form(''),
    answer_source: str = Form('', alias='nguon_tra_loi'), level: str = Form('', alias='muc_quyen'),
    groups: str = Form(''), reply_when: str = Form(''),
    audience: str = Form(''), people: str = Form(''),
    channel: str = Form(''), risk_ack: str = Form('', alias='xac_nhan_rui_ro'),
    language: str = Form('', alias='ngon_ngu'), account_ids: str = Form(''),
    account_label: str = Form(''), reply_policy: str = Form(''),
    duty_hours: str = Form('', alias='gio_truc'),
    yield_minutes: str = Form('', alias='nhuong_tay_phut'),
    exceptions: str = Form('', alias='ngoai_le'),
    exceptions_ack: str = Form('', alias='xac_nhan_ngoai_le'),
    friend_requests: str = Form('', alias='nhan_ket_ban'), skip_labels: str = Form(''),
    group_typing: str = Form(''), bell_gap_min: str = Form(''),
    staff_contact: str = Form(''), escalate_private: str = Form(''),
    holding_text: str = Form(''),
    quiet_wait_s: str = Form(''), quota_fallback: str = Form(''),
    reply_delay_s: str = Form(''), auto_order_draft: str = Form(''),
    price_check: str = Form(''), stock_check: str = Form(''),
):
    # A bot lives in one brain with its agent and its documents; either field name is accepted.
    home = (brain or agent_brain or '').strip()
    level_ok = form_switch_on(risk_ack)
    exceptions_ok = form_switch_on(exceptions_ack)
    held = _level_gate(level, level_ok)
    if held is None:
        held = _exceptions_gate(exceptions, [], exceptions_ok)
    if held is not None:
        return held
    # chatbot_store.create_bot / merge_config own the meaning and default of every field: groups can
    # be set at creation, audience "everyone" needs the same ack as a raised level, gio_truc is
    # {"tu","den"} HH:MM, nhuong_tay_phut 0 never yields, ngoai_le is a JSON exception list,
    # skip_labels a JSON list of Zalo labels, reply_delay_s "min-max" seconds, the rest "1"/"0".
    spec = {
        'name': name, 'agent_slug': agent_slug, 'agent_brain': home, 'brain': home,
        'icon': icon, 'token': token, 'bot_username': bot_username, 'handoff_to': handoff_to,
        'nguon_tra_loi': answer_source, 'muc_quyen': level, 'xac_nhan_rui_ro': level_ok,
        'channel': channel, 'account_ids': account_ids, 'account_label': account_label,
        'groups': groups, 'reply_when': reply_when, 'audience': audience, 'people': people,
        'ngon_ngu': language, 'reply_policy': reply_policy, 'gio_truc': duty_hours,
        'nhuong_tay_phut': yield_minutes, 'ngoai_le': exceptions,
        'xac_nhan_ngoai_le': exceptions_ok,
        'nhan_ket_ban': friend_requests, 'skip_labels': skip_labels, 'group_typing': group_typing,
        'bell_gap_min': bell_gap_min, 'staff_contact': staff_contact,
        'holding_text': holding_text,
        'escalate_private': escalate_private, 'quiet_wait_s': quiet_wait_s,
        'reply_delay_s': reply_delay_s, 'quota_fallback': quota_fallback,
        'auto_order_draft': auto_order_draft, 'price_check': price_check,
        'stock_check': stock_check,
    }
    bot_id, problem = chatbot_store.create_bot(spec)
    if problem:
        return _refuse(problem)
    _queue_reply_profile(bot_id)
    return {'ok': True, 'id': bot_id}


def _queue_reply_profile(bot_id: str) -> None:
    """A bot that judges group turns itself gets its role profile drafted in the background right
    after saving, not at the first group message. A failure here never stops the save."""
    try:
        record = chatbot_store.get_bot(bot_id) or {}
        if record.get('reply_when') == 'auto':
            chatbot_runtime._RP_CHECKED.pop(bot_id, None)
            chatbot_runtime._rp_schedule_profile(record)
    except Exception as exc:  # noqa: BLE001
        print(f'[reply_policy] lên lịch soạn hồ sơ sau khi lưu lỗi: {type(exc).__name__}',
              file=sys.stderr)


@chatbots_router.post('/chatbots/{bot_id}/update')
async def chatbots_update(bot_id: str, request: Request):
    form = dict(await request.form())
    # The two brain fields move together, or the bot's agent could sit outside the brain it reads.
    home = (form.get('brain') or form.get('agent_brain') or '').strip()
    if home:
        form['brain'] = form['agent_brain'] = home
    form['xac_nhan_rui_ro'] = form_switch_on(form.get('xac_nhan_rui_ro') or '')
    if 'muc_quyen' in form:
        held = _level_gate(form.get('muc_quyen'), form['xac_nhan_rui_ro'])
        if held is not None:
            return held
    if 'ngoai_le' in form:
        form['xac_nhan_ngoai_le'] = form_switch_on(form.get('xac_nhan_ngoai_le') or '')
        before = (chatbot_store.get_bot(bot_id) or {}).get('ngoai_le')
        held = _exceptions_gate(form.get('ngoai_le'), before, form['xac_nhan_ngoai_le'])
        if held is not None:
            return held
    changed, problem = chatbot_store.update_bot(bot_id, form)
    if not changed:
        # Only an id that really is unknown is a 404; any other refusal is about a real bot.
        status = 404 if problem == chatbot_store.LOI_KHONG_CO_BOT else 400
        return JSONResponse({'ok': False, 'error': problem}, status_code=status)
    # A running bot always restarts: guessing which fields need it risks running on old settings.
    if bot_id in chatbot_runtime._RUNNING:
        chatbot_runtime.start_bot(bot_id)
    if 'reply_policy' in form:
        _queue_reply_profile(bot_id)
    return {'ok': True}


@chatbots_router.post('/chatbots/{bot_id}/enable')
async def chatbots_enable(bot_id: str, on: str = Form('1')):
    wanted = form_switch_on(on)
    switched, problem = chatbot_store.set_enabled(bot_id, wanted)
    if not switched:
        return _refuse(problem)
    if wanted:
        running, problem = chatbot_runtime.start_bot(bot_id)
        if not running:
            # A start that failed must not leave the stored switch on.
            chatbot_store.set_enabled(bot_id, False)
            return _refuse(problem)
    else:
        chatbot_runtime.stop_bot(bot_id)
    return {'ok': True, 'status': chatbot_runtime.status(bot_id)}


@chatbots_router.post('/chatbots/{bot_id}/groups')
async def chatbots_groups(bot_id: str, chat_id: str = Form(''), chat_ids: str = Form(''),
                          on: str = Form('1')):
    """Allow or remove groups straight from the bot card: one (`chat_id`) or several ticked rows of the
    waiting list (`chat_ids`, JSON list). Replaces the long manual path (/id in the group, copy, edit the
    bot, paste into the form) where any missed step left the bot silent with no hint why."""
    return _chatbots_set_listed(bot_id, 'groups', chat_id, chat_ids, on)


@chatbots_router.get('/chatbots/{bot_id}/log')
async def chatbots_log(bot_id: str, limit: int = 50):
    """Customer conversation log plus the questions the bot could not answer, in one call since they
    are always viewed together and come from the same file."""
    if not chatbot_store.get_bot(bot_id):
        return _no_such_bot()
    return {
        'ok': True,
        'turns': chatbot_log.doc(bot_id, limit),
        'gaps': chatbot_log.lo_hong(bot_id),
        'tom_tat': chatbot_log.tom_tat(bot_id),
    }


@chatbots_router.post('/chatbots/{bot_id}/delete')
async def chatbots_delete(bot_id: str):
    """Delete the bot record only; its brain and agent stay (see chatbot_store.delete_bot)."""
    chatbot_runtime.quen_bot(bot_id)  # stops it and drops its in-memory queues and counters
    deleted, problem = chatbot_store.delete_bot(bot_id)
    if not deleted:
        return _refuse(problem, 404)
    chatbot_log.xoa(bot_id)  # the log of a bot that no longer exists has no reader
    return {'ok': True}


def register(app, deps: BotWebhooksDeps) -> None:
    """Mount the customer-bot webhooks and setup routes (WhatsApp through WeChat)."""
    global _DEPS
    _DEPS = deps
    app.include_router(router)


def register_chatbots(app) -> None:
    """Mount `/chatbots*`. Separate from `register` because the Telegram status routes sit between
    the two groups in the route table."""
    app.include_router(chatbots_router)
