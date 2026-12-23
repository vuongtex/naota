"""Internal API channel: a server the owner runs sends questions over HTTP to exactly ONE Chatbot.

The usual caller is a staff web app. Someone on staff asks a question in that app, its backend
posts the question to `TURN_PATH`, and the app displays the reply. This is experimental, so the
shapes of request and reply may still change.

Why a channel and not an API token: a token with the `chat` scope runs `/chat` as the owner, with
the shell, every tool and every brain. Here a Chatbot answers, so the bot's normal limits hold (its
own brain only, no shell, no low-level data sources). The two paths stay apart: a key made here
opens `TURN_PATH` and nothing else, and an API token is turned away at `TURN_PATH`.

Keys. Naota generates the key (`new_key`) and shows it to the owner a single time. The account
store keeps one encrypted secret per account; for this channel that secret is just the key's
SHA-256, so the key cannot be read back from disk. An incoming key is hashed and its digest compared
in constant time against each account (`account_for_key`). Every account is tied to one bot and
the caller cannot pick another.

Enforced in code, never left to the model:
  1. A ceiling of "Chỉ đọc" (suggest) or "Đọc tài liệu" (read_docs). A bot set above it, or a
     per-chat exception lifting it above, gets a 403 and a red bot card explaining why.
     `chatbot_runtime` reads `PERMISSION_CEILING` again during the turn, so bypassing this module
     changes nothing.
  2. `scopes` come with the key and are trusted. They open private documents, but only inside this
     channel's namespace: files under `rieng-theo-nhom/api-<scope>/` or tagged
     `chat_scope: api:<scope>`. Without that prefix a key holder could reach documents of a Zalo or
     Telegram chat of the same bot, which use bare ids. `conversation_id` is never a scope.
  3. `context` is not trusted. The model gets it inside a fenced data block
     (`chatbot_runtime.attached_data_block`) and it is never written to the inbox. Caps: 4,000
     characters of `text`, 8,000 of `context`.
  4. Turn limits per conversation and per account, set on the account form.
  5. Callers must be inside `NAOTA_CHATBOT_API_ALLOW` (a CIDR list, this machine by default) and
     must not come through a proxy or tunnel: any forwarding header means the request began
     elsewhere. Docker's 172.16.0.0/12 is left out of the default on purpose. With a published port,
     traffic passed on by Docker's userland proxy (IPv6, for example) shows up as coming from the
     bridge gateway 172.x.0.1, which would admit the whole Internet. A caller in another container
     must be added by hand.
  6. Nothing about the host is revealed. The bot runs with `giau_trang_thai`, and every failure
     answers with a plain sentence while the details go to the server log.
  7. Wrong keys feed the same per-IP counter and `auth_audit.jsonl` as API tokens (10 misses within
     5 minutes bans the IP for 15 minutes; only the first 12 characters are recorded).
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import hashlib
import ipaddress
import json
import os
import re
import secrets
import sys
import time

import channels
import localefmt

# Only the owner's own systems call in, so no social network sits behind this channel.
NETWORKS = ()

_ENGLISH = {
    'nhan': 'Internal API',
    'lay_token': (
        'Naota generates a key when you click Save and shows it exactly once. '
        'Put that key on the server that calls the bot (header Authorization: Bearer).'
    ),
    'tom_tat': (
        'Experimental. Lets one of your servers (an internal web app, say) ask the bot over '
        'HTTP. The bot runs at Read only or Read documents, and sends nothing out.'
    ),
}

SPEC = channels.KenhSpec(
    id='api',
    nhan='API nội bộ',
    kind='bot',
    logo='api',
    mau='#475569',
    lay_token=(
        'Naota tự sinh khoá khi bạn bấm Lưu và chỉ hiện đúng một lần. '
        'Dán khoá đó vào máy chủ sẽ gọi bot (header Authorization: Bearer).'
    ),
    tom_tat=(
        'Thử nghiệm. Cho một máy chủ của bạn (vd web nội bộ) hỏi bot qua HTTP. '
        'Bot chỉ chạy ở mức Chỉ đọc hoặc Đọc tài liệu, không gửi tin ra ngoài.'
    ),
    nang_luc={'nhom': False, 'gui_chu': False, 'gui_file': False},
    en=_ENGLISH,
)

TURN_PATH = '/chatbot-api/v1/turn'
# Read by routes/channels.py: the add-account form hides the token field and Naota makes the key.
GENERATED_KEY = True
# Highest permission level a turn may use here; chatbot_runtime enforces it again on every turn.
PERMISSION_CEILING = 'read_docs'
ALLOWED_LEVELS = ('suggest', 'read_docs')
GUIDE = {'vi': '25-chatbot.md', 'en': '25-chatbots.md'}

KEY_PREFIX = 'ntc_'
KEY_BYTES = 32
# Length caps of one request: the message text, the extra context, the whole body.
TEXT_MAX, CONTEXT_MAX, BODY_MAX = 4_000, 8_000, 64_000
TURN_TIMEOUT_S = 90
# Leaves room for the "api:" prefix within the chat id length chatbot_store._clean_ma keeps.
CONVERSATION_ID_MAX = 60
SCOPES_MAX = 20
DEDUPE_MAX = 5_000
DEDUPE_TTL_S = 24 * 3600

ENV_ALLOW = 'NAOTA_CHATBOT_API_ALLOW'
# Loopback only. Anything else (a sibling container, a LAN machine) is added by the owner to
# NAOTA_CHATBOT_API_ALLOW, as narrowly as possible: one address, or the one shared Docker network.
DEFAULT_ALLOW = '127.0.0.0/8,::1/128'
# Set by a reverse proxy or tunnel, absent on a direct server-to-server call. Same list as
# main._FORWARD_HEADERS. Nginx Proxy Manager shares the Docker network, so without this check every
# visitor it forwards would pass as an allowed local address.
_FORWARDING_HEADERS = ('x-forwarded-for', 'x-real-ip', 'forwarded', 'cf-connecting-ip')

_CONVERSATION_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:@-]*$')
_SCOPE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,79}$')
_CONTROL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def _setting(key: str, default: int, low: int, high: int, vi: str, en: str) -> dict:
    return {'key': key, 'default': default, 'min': low, 'max': high, 'vi': vi, 'en': en}


# Numbers the account form edits; they are stored in the account's `meta`.
SETTINGS = (
    _setting('conv_limit', 20, 1, 1000, 'Số lượt mỗi hội thoại', 'Turns per conversation'),
    _setting('conv_window_min', 10, 1, 1440, 'trong (phút)', 'within (minutes)'),
    _setting(
        'account_per_hour',
        300,
        1,
        100_000,
        'Số lượt cả tài khoản mỗi giờ',
        'Turns per hour, whole account',
    ),
)

# Running transports keyed by account id: `ApiBot._stay_registered` puts itself here and
# `handle_http` finds the bot here.
_REGISTRY: dict[str, ApiBot] = {}
# Keyed by (account id, message id) -> {'ts', 'fut'}. The first request with a message id runs the
# turn; any repeat awaits the same future and gets the same answer.
_DONE: dict[tuple, dict] = {}
# One deque of turn timestamps per rate-limit bucket.
_HITS: dict[tuple, collections.deque] = {}
# How often a registered bot re-reads its permission level, in seconds.
_RECHECK_EVERY_S = 60


# ---- keys -------------------------------------------------------------------------------------


def key_hash(raw: str) -> str:
    return 'sha256:' + hashlib.sha256(str(raw or '').encode('utf-8')).hexdigest()


def new_key() -> tuple:
    """Make a new key: (key to show the owner, value to store). The key itself is never saved."""
    minted = KEY_PREFIX + secrets.token_urlsafe(KEY_BYTES)
    return minted, key_hash(minted)


def key_meta(raw: str) -> dict:
    """Facts about a key that are safe on the account card (the first 12 chars, as API tokens)."""
    return {'key_prefix': str(raw or '')[:12], 'key_created_at': time.time()}


def account_for_key(raw: str) -> dict | None:
    """This channel's account owning `raw`, else None; digests are compared in constant time."""
    offered = str(raw or '').strip()
    owner = None
    if offered.startswith(KEY_PREFIX):
        import channel_accounts

        digest = key_hash(offered)
        # Keep comparing after a match so the timing reveals nothing about the account list.
        for acct in channel_accounts.list_accounts(SPEC.id):
            saved = channel_accounts.get_token(acct.get('id') or '')
            if saved and secrets.compare_digest(saved, digest) and owner is None:
                owner = acct
    return owner


async def verify_token(token: str) -> dict:
    """Required by the kind="bot" contract; a pasted token is always refused (keys come on Save)."""
    refusal = localefmt.chu(
        'Kênh API nội bộ không dùng token dán vào: Naota tự sinh khoá khi lưu.',
        'The internal API channel takes no pasted token: Naota generates the key on Save.',
    )
    return {'ok': False, 'error': refusal}


# ---- rate-limit settings per account ----------------------------------------------------------


def default_settings() -> dict:
    return {spec['key']: spec['default'] for spec in SETTINGS}


def _as_int(value) -> int | None:
    with contextlib.suppress(TypeError, ValueError):
        return int(value)
    return None


def _in_range(spec: dict, number) -> bool:
    return number is not None and spec['min'] <= number <= spec['max']


def settings_of(account: dict | None) -> dict:
    saved = (account or {}).get('meta') or {}
    values = default_settings()
    for spec in SETTINGS:
        number = _as_int(saved.get(spec['key']))
        if _in_range(spec, number):
            values[spec['key']] = number
    return values


def _settings_dict(data):
    """The form payload as a dict, decoding a JSON string first; None when it is neither."""
    form = None
    with contextlib.suppress(ValueError):
        form = json.loads(data or '{}') if isinstance(data, str) else data
    return form if isinstance(form, dict) else None


def clean_settings(data) -> tuple:
    """Validate what the account form sent: (settings, '') or (None, reason). A value out of range
    is refused, never quietly clamped."""
    form = _settings_dict(data)
    if form is None:
        return None, localefmt.chu('Cài đặt không đọc được.', 'The settings cannot be read.')
    kept = {}
    for spec in (s for s in SETTINGS if s['key'] in form):
        number = _as_int(str(form[spec['key']]).strip())
        if not _in_range(spec, number):
            low, high = spec['min'], spec['max']
            return None, localefmt.chu(
                f'"{spec["vi"]}" phải từ {low} đến {high}.',
                f'"{spec["en"]}" must be {low} to {high}.',
            )
        kept[spec['key']] = number
    return kept, ''


def account_settings_spec() -> list:
    """Account card form fields, labelled in the interface language (channels.cho_giao_dien)."""
    return [
        {
            'key': spec['key'],
            'nhan': localefmt.chu(spec['vi'], spec['en']),
            'min': spec['min'],
            'max': spec['max'],
            'default': spec['default'],
        }
        for spec in SETTINGS
    ]


# ---- permission ceiling -----------------------------------------------------------------------

_EXCEPTION_TOO_HIGH = (
    'Ngoại lệ của cuộc chat này nâng bot lên quá mức Đọc tài liệu. '
    'Kênh API nội bộ chỉ chạy Chỉ đọc hoặc Đọc tài liệu: '
    'hạ ngoại lệ đó trên trang Chatbot.',
    "This chat's exception raises the bot above Read documents. "
    'The internal API channel only runs Read only or Read documents: '
    'lower that exception on the Chatbot page.',
)
_BOT_TOO_HIGH = (
    'Bot đang ở mức quyền cao hơn Đọc tài liệu. '
    'Kênh API nội bộ chỉ chạy Chỉ đọc hoặc Đọc tài liệu: hạ mức quyền của bot '
    'trên trang Chatbot thì kênh mới trả lời.',
    'The bot runs above Read documents. '
    'The internal API channel only runs Read only or Read documents: '
    "lower the bot's level on the Chatbot page and the channel answers again.",
)


def _bot_store():
    """chatbot_store, imported on first use rather than when this module loads."""
    import chatbot_store

    return chatbot_store


def ceiling_problem(cfg: dict | None, meta: dict | None = None) -> str:
    """Why the bot may not answer on this channel, or '' if it may. Given `meta`, the per-chat
    exception is applied first: it may lower a chat, never raise it above the ceiling."""
    if not cfg:
        return ''
    store = _bot_store()
    applied = store.ap_ngoai_le(cfg, meta) if meta else cfg
    granted = str(applied.get('muc_quyen') or store.MUC_QUYEN_DEFAULT)
    if granted in ALLOWED_LEVELS:
        return ''
    # Blame the exception only when the bot's own level would have been fine.
    from_exception = applied is not cfg and str(cfg.get('muc_quyen') or '') in ALLOWED_LEVELS
    return localefmt.chu(*(_EXCEPTION_TOO_HIGH if from_exception else _BOT_TOO_HIGH))


def _bound_bot(account_id: str) -> dict | None:
    linked = _bot_store().bots_using_account(account_id) or []
    # The first switched-on bot, else whichever bot is linked first, else None.
    fallback = linked[0] if linked else None
    return next((b for b in linked if b.get('enabled')), fallback)


# ---- request origin ---------------------------------------------------------------------------


def allowed_networks() -> list:
    """Networks parsed from `NAOTA_CHATBOT_API_ALLOW`. Invalid entries are logged and skipped; an
    empty result admits nobody."""
    listed = os.environ.get(ENV_ALLOW)
    if listed is None:
        listed = DEFAULT_ALLOW
    entries = filter(None, re.split(r'[\s,;]+', listed.strip()))
    return [net for net in map(_network_or_none, entries) if net is not None]


def _network_or_none(item: str):
    """One CIDR entry as a network; a bad entry is logged and gives None."""
    with contextlib.suppress(ValueError):
        return ipaddress.ip_network(item, strict=False)
    print(f'[chatbot-api] {ENV_ALLOW}: skipping a non-CIDR entry: {item!r}', file=sys.stderr)
    return None


def _caller_address(ip):
    """The caller as an ip_address (IPv4-mapped IPv6 unwrapped to IPv4), or None if unparseable."""
    with contextlib.suppress(ValueError):
        parsed = ipaddress.ip_address(str(ip or '').strip())
        return getattr(parsed, 'ipv4_mapped', None) or parsed
    return None


def source_allowed(ip: str, headers: dict | None = None) -> bool:
    seen = {str(k).lower(): v for k, v in (headers or {}).items()}
    proxied = any(seen.get(h) for h in _FORWARDING_HEADERS)
    caller = None if proxied else _caller_address(ip)
    return caller is not None and any(
        net.version == caller.version and caller in net for net in allowed_networks()
    )


# ---- turn limits and repeated message ids -----------------------------------------------------


def _has_room(key: tuple, limit: int, window_s: float, now: float) -> bool:
    times = _HITS.get(key)
    # Drop turns that are now older than the window; an emptied bucket is removed.
    while times and now - times[0] >= window_s:
        times.popleft()
    if times is not None and not times:
        del _HITS[key]
    return not times or len(times) < limit


def _record_hit(key: tuple, now: float) -> None:
    _HITS.setdefault(key, collections.deque()).append(now)


def rate_check(account: dict, conversation_id: str, now: float | None = None) -> str:
    """Count one turn and return '' when both limits have room; otherwise return which limit is
    full ('conversation' or 'account') and count nothing."""
    moment = time.time() if now is None else now
    caps = settings_of(account)
    acct = account.get('id') or ''
    buckets = [
        (
            'conversation',
            ('conv', acct, conversation_id),
            caps['conv_limit'],
            caps['conv_window_min'] * 60,
        ),
        ('account', ('acc', acct), caps['account_per_hour'], 3600),
    ]
    full = next((b[0] for b in buckets if not _has_room(b[1], b[2], b[3], moment)), '')
    if not full:
        for bucket in buckets:
            _record_hit(bucket[1], moment)
    return full


def _forget_old_replies(now: float) -> None:
    for key in [k for k, v in _DONE.items() if now - v['ts'] > DEDUPE_TTL_S]:
        del _DONE[key]
    # Insertion order is age order, so the front of the dict holds the oldest entries.
    surplus = max(len(_DONE) - DEDUPE_MAX, 0)
    for key in list(_DONE)[:surplus]:
        del _DONE[key]


def reset_for_test() -> None:
    for table in (_REGISTRY, _DONE, _HITS):
        table.clear()


# ---- reading the request ----------------------------------------------------------------------


def _failure(status: int, code: str, vi: str, en: str, **more) -> tuple:
    return status, {'ok': False, 'code': code, 'error': localefmt.chu(vi, en), **more}


def _one_line(value, limit: int) -> str:
    return ' '.join(_CONTROL_RE.sub(' ', str(value or '')).split())[:limit]


def _field_error(name: str) -> tuple:
    vi = f'Trường {name} thiếu hoặc không hợp lệ.'
    return None, _failure(
        400, 'bad_request', vi, f'Field {name} is missing or invalid.', field=name
    )


def _over_length(name: str, limit: int) -> tuple:
    vi = f'{name} dài quá {limit} ký tự.'
    en = f'{name} is longer than {limit} characters.'
    return None, _failure(413, 'too_large', vi, en, field=name)


def _ok_message_id(value) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= 200
        and bool(value.strip())
        and not _CONTROL_RE.search(value)
    )


def _ok_conversation_id(value) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= CONVERSATION_ID_MAX
        and bool(_CONVERSATION_RE.match(value))
    )


def _ok_user_id(value) -> bool:
    # bool subclasses int, so it has to be excluded explicitly.
    usable_type = isinstance(value, (str, int)) and not isinstance(value, bool)
    return usable_type and len(str(value)) <= 64 and bool(str(value).strip())


def _ok_scopes(value) -> bool:
    return (
        isinstance(value, list)
        and len(value) <= SCOPES_MAX
        and all(isinstance(s, str) and _SCOPE_RE.match(s) for s in value)
    )


# Stands for "the body was not valid JSON", which a JSON null must not be mistaken for.
_UNPARSED = object()


def _decode_body(raw: bytes):
    """(dict, None) or (None, error tuple) for the raw request bytes."""
    payload = raw or b''
    if len(payload) > BODY_MAX:
        return None, too_large()
    decoded = _UNPARSED
    with contextlib.suppress(UnicodeDecodeError, ValueError):
        decoded = json.loads(payload.decode('utf-8'))
    if decoded is _UNPARSED:
        return None, _failure(
            400, 'bad_request', 'Thân request phải là JSON.', 'The request body must be JSON.'
        )
    if isinstance(decoded, dict):
        return decoded, None
    return None, _failure(
        400,
        'bad_request',
        'Thân request phải là một object JSON.',
        'The request body must be a JSON object.',
    )


def parse_body(raw: bytes) -> tuple:
    """Raw body to a turn dict: (turn, None) or (None, error tuple). A refused field is always
    named, and nothing is shortened without telling the caller."""
    body, error = _decode_body(raw)
    if error:
        return None, error
    message_id = body.get('message_id')
    if not _ok_message_id(message_id):
        return _field_error('message_id')
    conversation_id = body.get('conversation_id')
    if not _ok_conversation_id(conversation_id):
        return _field_error('conversation_id')
    sender = body.get('user')
    if not isinstance(sender, dict):
        return _field_error('user')
    sender_id = sender.get('id')
    if not _ok_user_id(sender_id):
        return _field_error('user.id')
    sender_name = _one_line(sender.get('name'), 80)
    scopes = body.get('scopes', [])
    if not _ok_scopes(scopes):
        return _field_error('scopes')
    asked = body.get('text')
    if not (isinstance(asked, str) and asked.strip()):
        return _field_error('text')
    if len(asked) > TEXT_MAX:
        return _over_length('text', TEXT_MAX)
    context = body.get('context', '')
    context = '' if context is None else context
    if not isinstance(context, str):
        return _field_error('context')
    if len(context) > CONTEXT_MAX:
        return _over_length('context', CONTEXT_MAX)
    turn = {
        'message_id': message_id.strip(),
        'conversation_id': conversation_id,
        'user_id': str(sender_id).strip(),
        'user_name': sender_name,
        'scopes': list(dict.fromkeys(scopes)),
        'text': asked.strip(),
        'context': context.strip(),
    }
    return turn, None


# `chat_scope` values start with SCOPE_PREFIX; folders under rieng-theo-nhom/ start with
# SCOPE_DIR_PREFIX instead, since ':' is not allowed in Windows folder names.
SCOPE_PREFIX = 'api:'
SCOPE_DIR_PREFIX = 'api-'


def doc_scope_ids(scopes) -> list:
    """All ids the caller's scopes open: `api:<scope>` and `api-<scope>`, never the bare scope,
    which would match a Zalo or Telegram chat of the same bot that a key holder must not read."""
    ids = (
        f'{prefix}{scope}' for scope in scopes or [] for prefix in (SCOPE_PREFIX, SCOPE_DIR_PREFIX)
    )
    return list(dict.fromkeys(ids))


def build_meta(account_id: str, turn: dict) -> dict:
    """The `meta` handed to the bot, in the shape every transport uses. The chat id is prefixed
    with `api:` so a conversation id can never clash with a Telegram or Zalo session of the bot."""
    meta = {
        'platform': SPEC.id,
        'chat_id': f'api:{turn["conversation_id"]}',
        'chat_type': 'private',
        'chat_title': '',
        'user_id': turn['user_id'],
        'user_name': turn['user_name'],
        'username': '',
        'message_id': turn['message_id'],
        'mentioned': True,
        'reply_to_bot': False,
        'account_id': account_id,
        # Trusted because they came with the key. Document search and the doc tools use these in
        # place of the chat id, and the prefixes keep them within this channel's own documents.
        'doc_scopes': doc_scope_ids(turn['scopes']),
        # From the caller, so untrusted: the runtime only ever shows it to the model as data.
        'attached_data': turn['context'],
    }
    return meta


# ---- HTTP -------------------------------------------------------------------------------------


def _key_from_header(header: str) -> str:
    value = str(header or '')
    return value[7:].strip() if value[:7].lower() == 'bearer ' else ''


def _internal_error(turn_id: str) -> tuple:
    vi, en = 'Naota gặp lỗi khi xử lý lượt này.', 'Naota hit an error handling this turn.'
    return _failure(500, 'internal', vi, en, turn_id=turn_id)


def _turn_failed(turn_id: str) -> tuple:
    vi, en = 'Bot chưa trả lời được lúc này.', 'The bot could not answer right now.'
    return _failure(502, 'turn_failed', vi, en, turn_id=turn_id)


async def handle_http(
    auth_header: str,
    client_ip: str,
    headers: dict | None,
    body: bytes,
    account: dict | None = None,
) -> tuple:
    """Answer one `POST TURN_PATH` with (status, JSON body); it never raises. Give `account` when
    the route already ran `gate`."""
    turn_id = 'turn_' + secrets.token_hex(8)
    try:
        return await _serve_turn(auth_header, client_ip, headers, body, turn_id, account)
    except Exception as exc:  # noqa: BLE001 - the log gets the details, the caller a plain line
        print(f'[chatbot-api {turn_id}] {type(exc).__name__}: {exc}', file=sys.stderr)
        return _internal_error(turn_id)


def gate(auth_header: str, client_ip: str, headers: dict | None) -> tuple:
    """Check the source and the key: (account, None) or (None, error tuple). No body is needed, so
    the route runs this first and never buffers a body for an outsider or a caller with no key."""
    from account_wiring import parts

    keys = parts().keys  # one brake on guessing for every kind of key
    if not source_allowed(client_ip, headers):
        print(
            f'[chatbot-api] refused source {client_ip} (outside {ENV_ALLOW} or through a proxy)',
            file=sys.stderr,
        )
        vi, en = 'Nguồn gọi không được phép.', 'This source may not call the API.'
        return None, _failure(403, 'forbidden_source', vi, en)
    if keys.is_paused(client_ip):
        vi = 'Sai khoá quá nhiều lần, thử lại sau 15 phút.'
        en = 'Too many wrong keys, try again in 15 minutes.'
        return None, _failure(429, 'banned', vi, en)
    offered = _key_from_header(auth_header)
    if not offered:
        owner = None
    else:
        owner = account_for_key(offered)
        if not owner:
            keys.note_wrong(client_ip, offered)
    if owner:
        return owner, None
    vi, en = 'Khoá sai hoặc đã được xoay.', 'Wrong or rotated key.'
    return None, _failure(401, 'unauthorized', vi, en)


def too_large() -> tuple:
    return _failure(413, 'too_large', 'Nội dung gửi lên quá lớn.', 'The request body is too large.')


_CONVERSATION_LIMIT_TEXT = (
    'Hội thoại này hỏi quá nhanh, thử lại sau ít phút.',
    'This conversation is asking too fast, try again in a few minutes.',
)
_ACCOUNT_LIMIT_TEXT = (
    'Tài khoản API đã hết lượt trong giờ này.',
    'The API account has used up its turns for this hour.',
)


def _limit_reply(which: str) -> tuple:
    if which == 'conversation':
        vi, en = _CONVERSATION_LIMIT_TEXT
    else:
        which, (vi, en) = 'account', _ACCOUNT_LIMIT_TEXT
    return _failure(429, 'rate_limited', vi, en, limit=which)


async def _serve_turn(auth, ip, request_headers, raw_body, turn_id, account=None) -> tuple:
    rejected = None
    if account is None:
        account, rejected = gate(auth, ip, request_headers)
    if rejected:
        return rejected
    turn, rejected = parse_body(raw_body)
    if rejected:
        return rejected

    acct_id = account['id']
    bot = _REGISTRY.get(acct_id)
    cfg = _bound_bot(acct_id)
    if not (bot and not bot._stop and cfg and cfg.get('enabled')):
        return _failure(
            403,
            'bot_off',
            'Chưa có bot nào đang bật trên tài khoản API này.',
            'No bot is switched on for this API account.',
        )
    meta = build_meta(acct_id, turn)
    blocked = ceiling_problem(cfg, meta)
    if blocked:
        bot.flag_ceiling(blocked)
        return 403, {'ok': False, 'code': 'permission_ceiling', 'error': blocked}

    started = time.time()
    _forget_old_replies(started)
    slot = (acct_id, turn['message_id'])
    first = _DONE.get(slot)
    if first is not None:
        # A repeated message id gets the first request's result. The shield stops this caller
        # hanging up from cancelling the turn that is already running.
        status, payload = await asyncio.shield(first['fut'])
        return (409, {**payload, 'duplicate': True}) if status == 200 else (status, payload)

    full = rate_check(account, turn['conversation_id'], started)
    if full:
        return _limit_reply(full)

    shared = asyncio.get_running_loop().create_future()
    _DONE[slot] = {'ts': started, 'fut': shared}
    settled = None
    try:
        settled = await _ask_bot(bot, turn, meta, acct_id, turn_id)
    finally:
        settled = settled if settled is not None else _internal_error(turn_id)
        shared.set_result(settled)
        # Only success marks the id as done; after a failure the caller may retry the same id.
        if settled[0] != 200:
            _DONE.pop(slot, None)
    return settled


async def _ask_bot(transport, turn, meta, account_id, turn_id) -> tuple:
    log_tag = f'[chatbot-api {turn_id}]'
    try:
        answer = await asyncio.wait_for(transport.run_turn(turn['text'], meta), TURN_TIMEOUT_S)
    except asyncio.TimeoutError:
        print(f'{log_tag} over {TURN_TIMEOUT_S} seconds', file=sys.stderr)
        vi, en = 'Bot trả lời quá lâu, thử lại sau.', 'The bot took too long, try again later.'
        return _failure(504, 'timeout', vi, en, turn_id=turn_id)
    except Exception as exc:  # noqa: BLE001
        print(f'{log_tag} {type(exc).__name__}: {exc}', file=sys.stderr)
        return _turn_failed(turn_id)

    answer = answer if isinstance(answer, dict) else {}
    if answer.get('failed'):
        # The owner was already alerted and the bot log holds the details; the caller is told
        # only that the turn failed.
        print(f'{log_tag} the bot turn failed (details in the bot log)', file=sys.stderr)
        return _turn_failed(turn_id)

    text = '' if answer.get('im_lang') else str(answer.get('text') or '').strip()
    body = {'ok': True, 'reply': text, 'turn_id': turn_id, 'silent': not text}
    if not text:
        import conversations

        if conversations.che_do(SPEC.id, account_id, meta['chat_id']) == 'human':
            body['handed_over'] = True
    return 200, body


# ---- transport --------------------------------------------------------------------------------


class ApiBot:
    """Fulfils the `TelegramBot` transport contract (start / stop / status) with no connection of
    its own. Once started it registers under its account id, which is how `handle_http` hands it
    turns. The key never reaches it: the route looks up the account by itself."""

    def __init__(
        self,
        token,
        chat_id,
        answer_fn,
        command_fn=None,
        callback_fn=None,
        download_dir=None,
        commands=None,
        precheck_fn=None,
        event_fn=None,
        giau_trang_thai=False,
        **_ignored,
    ):
        self.answer_fn = answer_fn
        self.giau_trang_thai = bool(giau_trang_thai)
        self.account_id = ''
        self.status = 'off'
        self.last_error = ''
        self.bot_id = ''
        self.bot_username = ''
        self.loi_danh_tinh = ''
        self.doc_moi_tin_nhom = False
        self._task = None
        self._stop = False

    def flag_ceiling(self, problem: str) -> None:
        """Turn the bot card red showing `problem`, or back to normal when `problem` is empty."""
        self.status, self.last_error = ('error', problem) if problem else ('polling', '')

    def _recheck(self) -> None:
        self.flag_ceiling(ceiling_problem(_bound_bot(self.account_id)))

    def _leave_registry(self) -> None:
        if _REGISTRY.get(self.account_id) is self:
            del _REGISTRY[self.account_id]

    async def _stay_registered(self):
        holder = _REGISTRY.get(self.account_id)
        if holder not in (None, self):
            print(f'[chatbot-api] account {self.account_id} moved to a new bot', file=sys.stderr)
        _REGISTRY[self.account_id] = self
        try:
            # Look at the bot's level once a minute, so fixing it clears the red card on its own.
            while not self._stop:
                try:
                    self._recheck()
                except Exception as exc:  # noqa: BLE001 - a failed store read must not unregister
                    print(
                        f'[chatbot-api] permission check failed: {type(exc).__name__}: {exc}',
                        file=sys.stderr,
                    )
                await asyncio.sleep(_RECHECK_EVERY_S)
        finally:
            self._leave_registry()

    def start(self):
        self._stop = False
        self.status = 'polling'
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._stay_registered())

    def stop(self):
        self._stop = True
        self.status = 'stopped'
        self._leave_registry()
        running, self._task = self._task, None
        if running:
            running.cancel()

    async def run_turn(self, text: str, meta: dict):
        return await self.answer_fn(text, meta, None)

    async def send_text(self, chat, text):
        return False, localefmt.chu(
            'Kênh API nội bộ không gửi tin ra ngoài.', 'The internal API channel sends nothing out.'
        )


Transport = ApiBot
