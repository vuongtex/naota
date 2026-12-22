"""Chat channels the OWNER talks to Naota through, besides the main Telegram bot loop.

- The Zalo Bot (official API). Its turns run through the same owner core as Telegram, under the
  key `zalo:<chat id>`, and a stranger who writes to it is parked in a pairing queue.
- Slack and WhatsApp control channels (server/owner_channels.py holds their logic).
- The status, restart and test routes of the Telegram and Zalo bots.
- Small helpers main.py lends to the customer-bot setup routes, and the inbox's live push.

The bot objects themselves live in main.py (`_TG_BOT`, `_ZALO_BOT`), because main swaps them with
`global` in `restart_telegram` / `restart_zalo_bot`; this module only sees them through `deps`.
"""

import asyncio
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import JSONResponse

import config as cfgmod
import localefmt
import messenger_bot
import owner_channels
import ui_bridge
import zalo_personal_channel
import zalo_push
from routes import bot_webhooks
from telegram_bot import parse_chat_ids


@dataclass
class OwnerChannelsDeps:
    """What main.py lends this module. Callables are wrapped in lambdas there, so a test that
    replaces `main.<name>` still reaches the code below."""

    chat_prefix: str                       # ZALO_CHAT_PREFIX, "zalo:"
    zalo_bot: Callable[[], Any]            # the running owner Zalo bot, or None
    telegram_bot: Callable[[], Any]        # the running owner Telegram bot, or None
    restart_zalo: Callable[[], bool]
    restart_telegram: Callable[[], bool]
    brain_root: Callable[[str], str]
    session_brain: Callable[[str], str]    # brain a chat session points at (_tg_brain)
    shared_answer: Callable[..., Any]      # the channel-neutral owner turn (_tg_answer)
    owner_answer: Callable[..., Any]       # owner turn with agent routing (_tg_owner_answer)
    owner_command: Callable[..., Any]
    owner_precheck: Callable[..., Any]
    local_request: Callable[[Request], bool]


_DEPS: OwnerChannelsDeps | None = None

router = APIRouter()
telegram_router = APIRouter()


# ---- The Zalo pairing queue ----
# Telegram's habit is not copied here: there the owner asks @userinfobot for a numeric Chat ID and
# pastes it in. Zalo has no such helper and its ids are unreadable hex ("6ede9afa66b88fe6d6a9"), so
# it works the other way round: the stranger appears in a list under their real display name with
# a short code that tells two people of the same name apart, and the owner taps Allow.
PAIRING_QUEUE: dict = {}      # chat_id -> {chat_id, ten, ma, ts, nhac, lan}
PAIRING_MAX = 20              # strangers can fill it, so it has a ceiling
PAIRING_TTL = 30 * 60         # a request older than half an hour is forgotten
REFUSAL_GAP = 10 * 60         # one refusal message per chat per ten minutes


def prune_pairing_queue() -> None:
    """Forget pairing requests older than PAIRING_TTL."""
    oldest_kept = time.time() - PAIRING_TTL
    expired = [chat for chat, entry in PAIRING_QUEUE.items() if entry.get('ts', 0) < oldest_kept]
    for chat in expired:
        PAIRING_QUEUE.pop(chat, None)


def _refusal_text(code: str) -> str:
    return '\n'.join((
        'Bạn chưa được cấp quyền dùng Naota này.',
        f'Mã ghép nối của bạn: {code}',
        'Đưa mã này cho chủ máy để họ cho phép ở trang Kênh.',
    ))


def queue_stranger(meta) -> str:
    """Park an unknown chat in the pairing queue and say what the bot answers.

    An empty answer means stay quiet: that chat was already told its code a moment ago."""
    prune_pairing_queue()
    info = meta or {}
    chat_id = str(info.get('chat_id') or '').strip()
    if not chat_id:
        return ''
    now = time.time()
    entry = PAIRING_QUEUE.get(chat_id)
    if entry is None:
        if len(PAIRING_QUEUE) >= PAIRING_MAX:
            stalest = min(PAIRING_QUEUE, key=lambda chat: PAIRING_QUEUE[chat].get('ts', 0))
            PAIRING_QUEUE.pop(stalest, None)
        code = str(secrets.randbelow(9000) + 1000)
        PAIRING_QUEUE[chat_id] = {
            'chat_id': chat_id,
            'ten': str(info.get('user_name') or '')[:80],
            'ma': code,
            'ts': now,
            'nhac': now,
            'lan': 1,
        }
        return _refusal_text(code)
    entry['lan'] = entry.get('lan', 0) + 1
    entry['ten'] = str(info.get('user_name') or entry.get('ten') or '')[:80]
    refusal_due = now - entry.get('nhac', 0) > REFUSAL_GAP
    entry['ts'] = now
    if not refusal_due:
        return ''          # a stranger must not flood the queue, nor their own chat
    entry['nhac'] = now
    return _refusal_text(entry['ma'])


# ---- The owner's Zalo bot: hooks handed to zalo_bot.ZaloBot ----
def zalo_key(chat) -> str:
    """Key of a Zalo chat inside the shared channel core: the prefixed id, or "default"."""
    bare = str(chat or '').strip()
    if not bare:
        return 'default'
    return _DEPS.chat_prefix + bare


def zalo_inbox_dir(chat=None):
    """Folder for photos sent over Zalo: the inbox of the brain the sender's session uses."""
    session_key = _DEPS.chat_prefix + str(chat or '')
    return str(Path(_DEPS.brain_root(_DEPS.session_brain(session_key))) / 'inbox' / 'zalo')


async def zalo_answer(text, meta=None, progress=None, channel='zalo', bot=None):
    """Run one Zalo turn through the shared owner core under the prefixed key.

    That core uses `meta["chat_id"]` as session key, brain key and `owner_chat` of background
    work. Zalo ids are hex and Telegram ids are numbers, so a clash is improbable, but two people
    sharing one thread is too high a price for "improbable". `_notify_owner` also reads the prefix
    to send results back the right way. Only a copy of `meta` is changed: the transport still
    needs the bare id to deliver messages."""
    routed = {**(meta or {})}
    routed['chat_id'] = zalo_key(routed.get('chat_id'))
    if bot:
        return await _DEPS.shared_answer(text, routed, progress, channel='zalo', bot=bot)
    # Like Telegram, the owner reaches agents here (`@<name> <question>` once, `/agent <name>` for
    # the whole chat) and the agent's history records the talk.
    return await _DEPS.owner_answer(text, routed, progress, channel='zalo')


async def zalo_command(cmd, arg, chat=None, meta=None):
    """Slash commands of the owner's Zalo bot, keyed `zalo:<id>` like its turns.

    They once got the transport's bare id, so /brain, /model and /reset changed a session no Zalo
    turn read and /stop cancelled `telegram:<id>` while the turn ran as `telegram:zalo:<id>`."""
    return await _DEPS.owner_command(cmd, arg, zalo_key(chat), meta)


def zalo_allowed_ids() -> list:
    return parse_chat_ids(cfgmod.read_settings().get('zalo_bot', {}).get('chat_id'))


def zalo_precheck(text, meta):
    """Gate that runs before any turn is spent; an unknown chat lands in the pairing queue.

    The transport could refuse strangers itself, but only with a curt line. Here the stranger gets a
    code and the owner gets a button instead of a hex string."""
    chat_id = str((meta or {}).get('chat_id') or '').strip()
    if chat_id and chat_id in zalo_allowed_ids():
        # An allowed chat: a mention that names no agent, or several, is answered with the list.
        return _DEPS.owner_precheck(text, {**(meta or {}), 'chat_id': _DEPS.chat_prefix + chat_id})
    # Deliberately unlike Telegram, an EMPTY list lets NOBODY in. On Telegram an empty field means
    # open to all, and people paste their id from @userinfobot before switching on. Zalo's intended
    # flow is to switch the bot on with the field empty and write to it to show up in the queue; if
    # empty meant open, that very flow would hand the owner's brain to anyone until Allow is tapped.
    return {'reply': queue_stranger(meta)}


def zalo_gate(meta):
    """The owner's Zalo bot's `sender_gate`: an allowed chat passes, anyone else gets the pairing
    code. It runs before slash commands, which `zalo_precheck` never saw (a stranger's /memory
    used to answer)."""
    chat_id = str((meta or {}).get('chat_id') or '').strip()
    if chat_id and chat_id in zalo_allowed_ids():
        return None
    return {'reply': queue_stranger(meta)}


def zalo_download_ok(chat) -> bool:
    """The owner's Zalo bot only downloads photos, voice notes and files from allowed chats."""
    return str(chat or '').strip() in zalo_allowed_ids()


def admin_bot_tokens() -> dict:
    """{chatbot channel: token} for each owner admin bot that is switched on (Telegram, Zalo Bot).

    `chatbot_runtime.start_bot` never lets a dedicated Chatbot-page bot poll one of these: two
    pollers on a token split its messages, and the share the dedicated bot took used to land in a
    customer inbox instead of the owner's chat."""
    settings = cfgmod.read_settings()
    found = {}
    for section, channel in (('telegram', 'telegram'), ('zalo_bot', 'zalo')):
        block = settings.get(section) or {}
        token = str(block.get('token') or '').strip()
        if block.get('enabled') and token:
            found[channel] = token
    return found


# ---- Routes of the Zalo bot and the personal Zalo wake-up call ----
ZALO_PUSH_MAX_BODY = 4096
ZALO_BOT_API = 'https://bot-api.zaloplatforms.com/bot{token}/sendMessage'
ZALO_GREETING = 'Naota Zalo đã kết nối. Nhắn câu hỏi bất kỳ nhé.'


def _json_object(raw: bytes) -> dict:
    """The JSON object in `raw`, or {} for anything else (empty, broken, a list...)."""
    try:
        parsed = json.loads(raw.decode('utf-8') or '{}')
    except ValueError:  # UnicodeDecodeError is one too
        return {}
    return parsed if isinstance(parsed, dict) else {}


@router.post(zalo_push.PATH)
async def zalo_push_wake(request: Request, conn: str = Query('')):
    """Wake-up call from a naota-zalo process this server started: "something landed in my live buffer" or "my Zalo
    connection changed" (zalo_push.py). It carries no message; the read loop still fetches those through the MCP tool.
    Accepted only straight from this machine (no tunnel, no proxy) with this server process's bearer, so neither a web
    page nor a naota-zalo from an earlier run can steer Naota, and a valid call can only make the loop read one
    account now."""
    if not _DEPS.local_request(request):
        refused = 403
    elif not zalo_push.token_ok(request.headers.get('authorization', '')):
        refused = 401
    else:
        received = await request.body()
        if len(received) <= ZALO_PUSH_MAX_BODY:
            return zalo_personal_channel.on_push(conn, _json_object(received))
        refused = 413
    return JSONResponse({'ok': False}, status_code=refused)


def _bot_state(section: str, bot) -> dict:
    """What the Channels page shows of an owner bot (Telegram, Zalo): the saved switch, token and
    allow-list from settings[section], then whether the poller really runs."""
    conf = cfgmod.read_settings().get(section, {})
    state = dict(
        enabled=bool(conf.get('enabled')),
        token_set=bool(conf.get('token')),
        chat_id=conf.get('chat_id', ''),
        chat_ids=parse_chat_ids(conf.get('chat_id')),
        running=bool(bot and bot._task and not bot._task.done()),
    )
    state['status'] = bot.status if bot else 'off'
    state['last_error'] = bot.last_error if bot else ''
    return state


@router.get('/zalo-bot/status')
async def zalo_bot_status():
    bot = _DEPS.zalo_bot()
    state = _bot_state('zalo_bot', bot)
    state['bot_name'] = bot.bot_username if bot else ''
    state['loi_danh_tinh'] = bot.loi_danh_tinh if bot else ''
    prune_pairing_queue()
    waiting = PAIRING_QUEUE.values()
    state['cho'] = sorted(waiting, key=lambda entry: entry.get('ts', 0), reverse=True)
    return state


@router.post('/zalo-bot/restart')
async def zalo_bot_restart():
    return {'ok': True, 'running': _DEPS.restart_zalo()}


@router.post('/zalo-bot/allow')
async def zalo_bot_allow(chat_id: str = Form(...), on: str = Form('1')):
    """Allow (or dismiss) one waiting chat with a single tap."""
    chat = str(chat_id or '').strip()
    if not chat:
        missing = localefmt.chu('Thiếu chat_id', 'Missing chat_id')
        return JSONResponse({'ok': False, 'error': missing}, status_code=400)
    if bot_webhooks.form_switch_on(on):
        allowed = zalo_allowed_ids()
        if chat not in allowed:
            allowed.append(chat)
        cfgmod.update_settings({'zalo_bot': {'chat_id': ', '.join(allowed)}})
    # Allowed or dismissed, the owner has decided, so the chat stops waiting either way.
    PAIRING_QUEUE.pop(chat, None)
    return {'ok': True, 'chat_ids': zalo_allowed_ids()}


async def _greet(client, endpoint: str, chat: str) -> str:
    """Send the test greeting to one chat: '' when Zalo took it, else "<chat>: <reason>"."""
    try:
        response = await client.post(endpoint, json={'chat_id': chat, 'text': ZALO_GREETING})
        reply = response.json() if response.content else {}
        if reply.get('ok'):
            return ''
        reason = str(reply.get('description') or localefmt.chu('lỗi', 'error'))[:80]
        return f'{chat}: {reason}'
    except Exception as exc:
        return f'{chat}: {type(exc).__name__}'


@router.post('/zalo-bot/test')
async def zalo_bot_test():
    """Send a test message to EVERY chat ID on the whitelist and say which ones failed."""
    conf = cfgmod.read_settings().get('zalo_bot', {})
    chats = parse_chat_ids(conf.get('chat_id'))
    if not (chats and conf.get('token')):
        missing = localefmt.chu('Thiếu token hoặc chat ID (lưu trước đã)',
                                'Missing token or chat ID (save them first)')
        return {'ok': False, 'error': missing}
    import httpx

    endpoint = ZALO_BOT_API.format(token=conf['token'])
    problems = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for chat in chats:
                problem = await _greet(client, endpoint, chat)
                if problem:
                    problems.append(problem)
    except Exception as exc:
        return {'ok': False, 'error': f'{type(exc).__name__}: {exc}'}
    delivered = len(chats) - len(problems)
    return {
        'ok': delivered > 0,
        'sent': delivered,
        'total': len(chats),
        'error': '; '.join(problems)[:300],
    }


# ---- Slack and WhatsApp control channels ----
# The same four endpoints as the Zalo bot (status, restart, allow, test) under `/<key>/...`.
# server/owner_channels.py does the work; WhatsApp's webhook is in routes/bot_webhooks.py.
def _mount_control_channel(channel) -> None:
    base = f'/{channel.key}'

    async def channel_status(request: Request):
        info = channel.status()
        if channel.key == 'whatsapp':
            webhook_url = bot_webhooks.public_origin(request) + '/whatsapp/webhook'
            info['webhook_url'] = webhook_url
            info['verify_token'] = bot_webhooks.verify_token_for('whatsapp')
            info['https'] = webhook_url.startswith('https://')
        return info

    async def channel_restart():
        return {'ok': True, 'running': channel.restart()}

    async def channel_allow(chat_id: str = Form(...), on: str = Form('1')):
        if not str(chat_id or '').strip():
            missing = localefmt.chu('Thiếu ID', 'Missing ID')
            return JSONResponse({'ok': False, 'error': missing}, status_code=400)
        return {'ok': True, 'allow_ids': channel.allow(chat_id, bot_webhooks.form_switch_on(on))}

    async def channel_test():
        return await channel.test()

    router.get(base + '/status', name=f'{channel.key}_status')(channel_status)
    router.post(base + '/restart', name=f'{channel.key}_restart')(channel_restart)
    router.post(base + '/allow', name=f'{channel.key}_allow')(channel_allow)
    router.post(base + '/test', name=f'{channel.key}_test')(channel_test)


for _control_channel in owner_channels.ALL:
    _mount_control_channel(_control_channel)


# ---- The owner's Telegram bot ----
@telegram_router.get('/telegram/status')
async def telegram_status():
    bot = _DEPS.telegram_bot()
    state = _bot_state('telegram', bot)
    # A "/" command menu that failed to install does not stop the bot. It is kept apart from
    # last_error because every successful poll clears that one.
    state['loi_menu_lenh'] = getattr(bot, 'loi_menu_lenh', '') if bot else ''
    return state


@telegram_router.post('/telegram/restart')
async def telegram_restart():
    return {'ok': True, 'running': _DEPS.restart_telegram()}


def register(app, deps: OwnerChannelsDeps) -> None:
    """Mount the Zalo bot, personal Zalo wake-up and Slack/WhatsApp control routes."""
    global _DEPS
    _DEPS = deps
    app.include_router(router)


def register_telegram(app) -> None:
    """Mount the Telegram status routes. Kept apart from `register` because in the route table
    they sit after the customer-bot webhooks (routes/bot_webhooks.py)."""
    app.include_router(telegram_router)


# ---- The Telegram test message ----
TELEGRAM_API = 'https://api.telegram.org/bot{token}/sendMessage'
TELEGRAM_GREETING = '✅ Naota Telegram đã kết nối. Nhắn câu hỏi bất kỳ nhé.'


async def _telegram_greet(client, endpoint: str, chat: str) -> str:
    """'' when Telegram took the greeting for `chat`, else "<chat>: <reason>"."""
    try:
        sent = await client.post(endpoint, json={'chat_id': chat, 'text': TELEGRAM_GREETING})
        answer = sent.json()
    except Exception as error:
        return f'{chat}: {type(error).__name__}'
    if answer.get('ok'):
        return ''
    return f"{chat}: {answer.get('description', localefmt.chu('lỗi', 'error'))}"


async def send_test_message():
    """Greet every chat ID on the allow list; the reply names the chats that failed."""
    conf = cfgmod.read_settings().get('telegram', {})
    chats = parse_chat_ids(conf.get('chat_id'))
    if not (conf.get('token') and chats):
        return {'ok': False, 'error': localefmt.chu('Thiếu token hoặc chat ID (lưu trước đã)',
                                                    'Missing token or chat ID (save them first)')}
    import httpx

    endpoint = TELEGRAM_API.format(token=conf['token'])
    problems = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for chat in chats:
                problem = await _telegram_greet(client, endpoint, chat)
                if problem:
                    problems.append(problem)
    except Exception as error:
        return {'ok': False, 'error': f'{type(error).__name__}: {error}'}
    delivered = len(chats) - len(problems)
    return {'ok': delivered > 0, 'sent': delivered, 'total': len(chats),
            'error': '; '.join(problems)[:300]}


def register_telegram_test(app) -> None:
    """Mount POST /telegram/test; in the route table it comes after the GitHub routes."""

    @app.post('/telegram/test')
    async def telegram_test():
        """Send a test message to EVERY whitelisted chat ID and name the ones that failed (e.g. Start not pressed)."""
        return await send_test_message()


# ---- Helpers for the customer-bot setup routes (main.py hands them to routes/bot_webhooks.py) ----
def setup_error(message, status: int = 400):
    """The JSON error envelope of the channel setup routes."""
    return JSONResponse({'ok': False, 'error': message}, status_code=status)


def messenger_secrets() -> list:
    """Meta app secrets of every Messenger account (often one app for all of them)."""
    return bot_webhooks.stored_app_secrets('messenger', messenger_bot.split_credentials,
                                           'messenger')


def settings_token(section: str) -> str:
    """The saved bot token of a settings section ("telegram", "zalo_bot"), trimmed."""
    return str(cfgmod.read_settings().get(section, {}).get('token', '')).strip()


# ---- Live push of the customer inbox ----
def register_inbox_live(app, chat_runtime: Callable[[], Any]) -> None:
    """Add the startup hook that pushes `conversations_changed` to open pages whenever a
    customer chat changes, so the inbox refreshes on change instead of polling every five
    seconds (server/inbox_live.py). `chat_runtime` returns main's live chat runtime."""

    @app.on_event("startup")
    async def _inbox_live():
        import inbox_live

        # The loop only holds tasks weakly, so the app keeps a strong reference.
        app.state.inbox_live_task = asyncio.create_task(
            inbox_live.run(chat_runtime().publish, ui_bridge.has_clients))

