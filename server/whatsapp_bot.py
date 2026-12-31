"""WhatsApp channel for Naota, built on Meta's WhatsApp Business Cloud API.

Meta never lets us poll for messages; it pushes each one to a webhook instead. That splits
this module in two:

  - `WhatsAppBot` is the transport. It honours the same contract as the other channel bots
    (start, stop, status, send_text, send_file), but starting it opens nothing: it only
    records itself in a table keyed by its phone number id.
  - `handle_webhook(payload)` is what the `/whatsapp/webhook` route in main.py calls after the
    signature check. It looks each message's phone number id up in that table, so a single
    public URL can feed the owner's own number and every customer bot at once.

A number needs three secrets, all from the Meta developer console (WhatsApp -> API Setup and
App settings -> Basic): the phone number id (an id made of digits, not the phone number), a
permanent System User access token (the 24-hour trial token expires), and the app secret,
which is only ever used to check `X-Hub-Signature-256`.

Platform rules the code is shaped around:
  1. Free text can only be sent within 24 hours of the person's last message. After that
     Meta accepts approved templates only and answers error 131047, which is why a background
     result can bounce when the owner has been silent for a day; the error table explains it.
  2. Sent messages can be neither edited nor deleted, so there is no live status message.
     The owner sees a typing indicator instead, and the list of tools used rides on the reply.
  3. WhatsApp has its own markup (*bold*, _italic_, ~strike~, ```mono```) and a 4096 char cap.
  4. This API only reaches one-to-one chats, never groups.

Behaviour settled in the 2026-11-20 review, to match Messenger, Telegram and Slack:
  - Typing only starts when a turn actually runs. On arrival the message is just marked read,
    so a customer whose chat is paused or taken over by the owner does not watch "typing..."
    for 25 seconds and then get silence.
  - Orders from the catalog, shared contact cards, WhatsApp Flow answers, location names and
    addresses, the catalog product being asked about and the click-to-WhatsApp ad all reach
    the bot as text rather than being dropped.
  - Rate limit refusals (HTTP 429 and codes 130429, 131056, 80007) are retried after a pause.
    Meta refused them outright, so a retry can never deliver a message twice.
  - Videos go out as playable videos, and an image over WhatsApp's image size limit is sent
    as a document instead of failing."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import mimetypes
import os
import re
import sys
import time
from pathlib import Path

import httpx

import inbound_media
import localefmt
import stt
import bot_delivery
from bot_gateway import HangLuot, parse_chat_ids, ten_tool, with_trace

# Meta retires each Graph API version roughly two years after it ships. The pin can be moved
# with an environment variable, so a retirement never needs a new release.
GRAPH_VERSION = os.getenv('NAOTA_WHATSAPP_GRAPH_VERSION', 'v23.0')
GRAPH = f'https://graph.facebook.com/{GRAPH_VERSION}'

MAX_MSG = 4000
MAX_DEDUPE = 4000
MAX_DOWNLOAD_MB = 20
# WhatsApp keeps the indicator up for at most 25 seconds, so it is renewed a little sooner.
TYPING_EVERY = 20.0
# Cloud API media caps. A bigger image or video is sent as a plain document.
MAX_IMAGE_MB = 5
MAX_VIDEO_MB = 16
RATE_LIMIT_CODES = (130429, 131056, 80007)
RATE_LIMIT_RETRIES = 2

# Which running bot answers for which phone number id.
_REGISTRY: dict = {}

_PART_SEPARATORS = re.compile(r'[\s,;|]+')
_PHONE_ID_SHAPE = re.compile(r'\d{6,25}')
_APP_SECRET_SHAPE = re.compile(r'[0-9a-fA-F]{32}')

_FENCED_CODE = re.compile(r'(```.*?```)', re.S)
# Markdown constructs and their WhatsApp equivalents, applied top to bottom.
_MARKDOWN_TO_WA = (
    (re.compile(r'!\[([^\]]*)\]\(([^)]+)\)'), r'\1'),
    (re.compile(r'\[([^\]]+)\]\((https?://[^)\s]+)\)'), r'\1 (\2)'),
    (re.compile(r'^#{1,6}\s+(.+?)\s*#*$', re.M), r'*\1*'),
    (re.compile(r'\*\*(.+?)\*\*'), r'*\1*'),
    (re.compile(r'__(.+?)__'), r'*\1*'),
    (re.compile(r'~~(.+?)~~'), r'~\1~'),
)

_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_EXTENSION_FOR_MIME = {
    'image/jpeg': '.jpg',
    'image/png': '.png',
    'image/webp': '.webp',
    'application/pdf': '.pdf',
}
_DOWNLOADED_KINDS = ('image', 'document', 'audio', 'video', 'sticker')


def _credential_slot(piece: str) -> str:
    """Which credential a token looks like, or '' when it fits none of them."""
    if not piece:
        return ''
    if _PHONE_ID_SHAPE.fullmatch(piece):
        return 'phone_number_id'
    if _APP_SECRET_SHAPE.fullmatch(piece):
        return 'app_secret'
    return 'access_token' if len(piece) > 40 else ''


def split_credentials(raw) -> dict:
    """Pull the three WhatsApp credentials out of one string, whatever order they come in.

    The channel-account store holds a single encrypted secret per account, hence one string.
    Each part is recognised by its shape: digits only is the phone number id, exactly 32 hex
    characters is the app secret, and any longer token (EAA...) is the access token."""
    found = {'phone_number_id': '', 'access_token': '', 'app_secret': ''}
    for piece in _PART_SEPARATORS.split(str(raw or '').strip()):
        slot = _credential_slot(piece)
        if slot:
            found[slot] = piece
    return found


def md_to_whatsapp(text: str) -> str:
    """Translate Markdown into WhatsApp markup, leaving fenced code exactly as written."""
    # With one capture group in the pattern, every odd index holds a fenced block.
    segments = _FENCED_CODE.split(str(text or ''))
    for index in range(0, len(segments), 2):
        prose = segments[index]
        for pattern, replacement in _MARKDOWN_TO_WA:
            prose = pattern.sub(replacement, prose)
        segments[index] = prose
    return ''.join(segments)


def _chunks(text: str, size: int = MAX_MSG) -> list:
    """Cut a long reply into messages, preferring a line break in the second half of each."""
    remaining = str(text or '')
    if len(remaining) <= size:
        return [remaining]
    pieces = []
    while len(remaining) > size:
        newline_at = remaining.rfind('\n', 0, size)
        cut = newline_at if newline_at >= size // 2 else size
        pieces.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip('\n')
    if remaining.strip():
        pieces.append(remaining)
    return pieces


def _as_int(value):
    """int(value), or None when it is not a number."""
    with contextlib.suppress(TypeError, ValueError):
        return int(value)
    return None


def _unit_price(item: dict) -> float:
    with contextlib.suppress(TypeError, ValueError):
        return float(item.get('item_price') or 0)
    return 0.0


def order_text(order: dict) -> str:
    """Describe a catalog order (the cart's "Send to business" button), one line per item.

    Until 2026-11-20 these orders were thrown away and the shop never learned of them."""
    item_lines = []
    subtotals = []
    currency = ''
    for item in order.get('product_items') or []:
        quantity = _as_int(item.get('quantity')) or 1
        currency = str(item.get('currency') or currency)
        subtotals.append(quantity * _unit_price(item))
        listed = f'- {item.get("product_retailer_id")} x{quantity} @ {item.get("item_price")}'
        item_lines.append(f'{listed} {currency}'.rstrip())
    total = sum(subtotals, 0.0)
    heading = localefmt.chu(
        '[Khách đặt hàng qua catalog WhatsApp',
        '[The customer placed an order from the WhatsApp catalog',
    )
    catalog_id = order.get('catalog_id')
    if catalog_id:
        heading += f' (catalog {catalog_id})'
    if item_lines:
        sum_line = localefmt.chu('Tổng', 'Total') + f': {total:g} {currency}'.rstrip()
        item_lines.append(sum_line)
    parts = [heading + ':]', '\n'.join(item_lines)]
    customer_note = str(order.get('text') or '').strip()
    if customer_note:
        parts.append(customer_note)
    return '\n'.join(parts).strip()


def _contact_line(card: dict) -> str:
    display_name = str((card.get('name') or {}).get('formatted_name') or '')
    numbers = [
        str(phone.get('phone') or phone.get('wa_id'))
        for phone in card.get('phones') or []
        if phone.get('phone') or phone.get('wa_id')
    ]
    addresses = [str(mail.get('email')) for mail in card.get('emails') or [] if mail.get('email')]
    reachable = [joined for joined in (', '.join(numbers), ', '.join(addresses)) if joined]
    return f'- {display_name}: ' + '; '.join(reachable)


def contacts_text(contacts: list) -> str:
    """Turn shared contact cards into "name: phone, phone" lines (at most five cards)."""
    lines = [_contact_line(card) for card in contacts[:5]]
    if not lines:
        return ''
    header = localefmt.chu('[Khách gửi danh bạ:]', '[The customer shared contacts:]')
    return '\n'.join([header, *lines])


def context_notes(msg: dict) -> str:
    """Notes on where a message came from, when WhatsApp tells us.

    Two kinds ride along with an ordinary message: the catalog product the customer is asking
    about, and the click-to-WhatsApp ad they tapped to start the chat."""
    product = (msg.get('context') or {}).get('referred_product') or {}
    product_id = product.get('product_retailer_id')
    found = []
    if product_id:
        asked = localefmt.chu(
            f'[Khách hỏi về sản phẩm {product_id} trong catalog]',
            f'[The customer asks about product {product_id} from the catalog]',
        )
        found.append(asked)
    referral = msg.get('referral') or {}
    if referral:
        headline = str(referral.get('headline') or '')
        blurb = str(referral.get('body') or '')[:200]
        summary = ' - '.join(bit for bit in (headline, blurb) if bit)
        source = str(referral.get('source_url') or '')
        note = localefmt.chu('[Khách nhắn tới từ quảng cáo', '[The customer came from an ad')
        if summary:
            note += f': {summary}'
        if source:
            note += f' ({source})'
        found.append(note + ']')
    return '\n'.join(found)


def _squashed(value, limit: int) -> str:
    return ' '.join(str(value or '').split())[:limit]


def _https_or_blank(value) -> str:
    link = str(value or '')
    return link if link.startswith('https://') else ''


def ad_card(msg: dict) -> dict:
    """The click-to-WhatsApp ad behind a message, as {title, text, url, image, at}.

    It is the shape `messenger_bot.ad_card_of` produces, read by the inbox card and the bot's
    prompt alike. {} means the message did not come from an ad. WhatsApp ships the ad's own
    wording with the message, so Graph is never asked."""
    referral = (msg or {}).get('referral') or {}
    if not referral or not isinstance(referral, dict):
        return {}
    picture = referral.get('image_url') or referral.get('thumbnail_url')
    fields = (
        ('title', _squashed(referral.get('headline'), 200)),
        ('text', _squashed(referral.get('body'), 500)),
        ('url', _https_or_blank(referral.get('source_url'))),
        ('image', _https_or_blank(picture)),
    )
    card = {key: value for key, value in fields if value}
    return {**card, 'at': time.time()} if card else card


def verify_signature(raw_body: bytes, header: str, secrets_list) -> bool:
    """Whether `X-Hub-Signature-256` was made from this body with one of the app secrets.

    Anyone on the internet can reach the webhook URL, and this check is all that stops a
    forged "message from the owner". The comparison runs in constant time, and a blank secret
    is skipped rather than allowed to match."""
    prefix = 'sha256='
    signature = str(header or '')
    if not signature.startswith(prefix):
        return False
    claimed = signature[len(prefix) :].strip()
    body = raw_body or b''

    def signed_with(key: str) -> bool:
        digest = hmac.new(key.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(digest, claimed)

    keys = (str(secret or '') for secret in secrets_list or [])
    return any(signed_with(key) for key in keys if key)


def registered() -> dict:
    return dict(_REGISTRY)


def _note_failed_deliveries(change_value: dict, bot) -> None:
    """Log delivery failures from the status updates; sent, delivered and read are ignored."""
    statuses = change_value.get('statuses') or []
    failures = (item for item in statuses if item.get('status') == 'failed')
    for status in failures:
        first_error = (status.get('errors') or [{}])[0]
        code, title = first_error.get('code'), first_error.get('title')
        print(
            f'[whatsapp] delivery failed to {status.get("recipient_id")}: {code} {title}',
            file=sys.stderr,
        )
        if bot:
            bot.last_error = _describe_error(code, title)
        bot_delivery.late_failure(
            'whatsapp', status.get('id'), _describe_error(code, title), code
        )


def _sender_names(change_value: dict) -> dict:
    """wa_id -> the profile name WhatsApp sent along with the messages."""
    names = {}
    for contact in change_value.get('contacts') or []:
        profile = contact.get('profile') or {}
        names[str(contact.get('wa_id'))] = profile.get('name') or ''
    return names


async def handle_webhook(payload: dict) -> int:
    """Hand each message of a verified webhook payload to the bot of its phone number.

    Returns the number of messages handed over."""
    handed_over = 0
    for entry in (payload or {}).get('entry') or []:
        for change in entry.get('changes') or []:
            change_value = change.get('value') or {}
            number_id = str((change_value.get('metadata') or {}).get('phone_number_id') or '')
            bot = _REGISTRY.get(number_id)
            _note_failed_deliveries(change_value, bot)
            messages = change_value.get('messages') or []
            if bot:
                names = _sender_names(change_value)
                for message in messages:
                    asyncio.create_task(bot._safe_message(message, names))
                handed_over += len(messages)
            elif messages:
                print(
                    f'[whatsapp] message for phone number id {number_id} but no bot runs for it',
                    file=sys.stderr,
                )
    return handed_over


def _media_kind(mime: str, size_mb: float) -> str:
    """How Meta should deliver a file: as an image, a video, or (otherwise) a document."""
    if mime in ('image/jpeg', 'image/png') and size_mb <= MAX_IMAGE_MB:
        return 'image'
    if mime in ('video/mp4', 'video/3gpp') and size_mb <= MAX_VIDEO_MB:
        return 'video'
    return 'document'


def _stamped_name(extension: str) -> str:
    return f'whatsapp_{int(time.time())}{extension}'


def _location_text(location: dict) -> str:
    name = str(location.get('name') or '')
    address = str(location.get('address') or '')
    place = ' - '.join(bit for bit in (name, address) if bit)
    where = f'[location: {location.get("latitude")}, {location.get("longitude")}'
    if place:
        where += f' {place}'
    return where + ']'


def _interactive_text(interactive: dict) -> str:
    if interactive.get('type') == 'nfm_reply':
        # A WhatsApp Flow (a small form) came back: pass on whatever the customer filled in.
        flow = interactive.get('nfm_reply') or {}
        answers = flow.get('response_json') or flow.get('body') or ''
        return localefmt.chu(
            f'[Khách gửi biểu mẫu WhatsApp: {answers}]',
            f'[The customer submitted a WhatsApp form: {answers}]',
        )
    choice = interactive.get('button_reply') or interactive.get('list_reply') or {}
    return str(choice.get('title') or '').strip()


def _file_and_caption(item) -> tuple:
    """An entry of a reply's `files`: either a bare path or {path, caption}."""
    if isinstance(item, dict):
        return item.get('path'), item.get('caption', '')
    return item, ''


class WhatsAppBot(HangLuot):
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
        stt_fn=None,
        **_ignored,
    ):
        # `token` is either the parsed credential dict or the packed string the settings store.
        creds = dict(token) if isinstance(token, dict) else split_credentials(token)
        self.phone_number_id = str(creds.get('phone_number_id') or '')
        self.token = str(creds.get('access_token') or '')
        self.app_secret = str(creds.get('app_secret') or '')
        # The phone number id doubles as the bot id; the display name comes from whoami at start.
        self.bot_id, self.bot_username = self.phone_number_id, ''
        self.chat_ids = parse_chat_ids(chat_id)
        self.commands = list(commands or [])
        self.giau_trang_thai = bool(giau_trang_thai)
        self.doc_moi_tin_nhom = False
        self.download_dir = download_dir

        # What the gateway calls into. Messages here carry no inline buttons, so `callback_fn`
        # is accepted for a uniform signature and then dropped.
        hooks = {
            'answer_fn': answer_fn,
            'command_fn': command_fn,
            'callback_fn': None,
            'precheck_fn': precheck_fn,
            'event_fn': event_fn,
            'stt_fn': stt_fn,
        }
        for attr, hook in hooks.items():
            setattr(self, attr, hook)

        # Run state read by HangLuot and by the supervisor.
        self.status, self.last_error, self.loi_danh_tinh = 'off', '', ''
        self._stop, self._task, self._client = False, None, None
        self._current, self._cho = {}, {}  # chat -> running Task / messages queued behind it
        # Time of the latest inbound message: WhatsApp only allows free-form replies inside the
        # 24 hour window that it opens.
        self.last_inbound = 0.0
        # Message ids seen lately, oldest first (dict order), so a redelivered webhook is ignored.
        self._recent_ids = {}

    # Talking to Graph

    def _auth_headers(self):
        return {'Authorization': f'Bearer {self.token}'}

    async def _post_json(self, client, path, payload):
        """POST a JSON body to Graph and return its answer with an `ok` flag.

        A rate limit refusal is retried after a growing pause: Meta did not accept the message,
        so sending it again cannot produce a duplicate. Any other failure comes back at once."""
        url = f'{GRAPH}/{path}'
        attempt = 0
        while attempt <= RATE_LIMIT_RETRIES:
            try:
                response = await client.post(url, json=payload, headers=self._auth_headers())
            except Exception as exc:
                return {'ok': False, 'error': f'{type(exc).__name__}: {exc}', 'net_error': True}
            answer = {}
            with contextlib.suppress(Exception):
                answer = response.json() or {}
            if response.status_code < 300 and not answer.get('error'):
                answer['ok'] = True
                return answer
            problem = answer.get('error') or {}
            code = problem.get('code') or response.status_code
            throttled = response.status_code == 429 or _as_int(code) in RATE_LIMIT_CODES
            if not throttled or attempt >= RATE_LIMIT_RETRIES:
                reason = problem.get('message') or f'HTTP {response.status_code}'
                return {
                    'ok': False,
                    'code': code,
                    'error': _describe_error(problem.get('code'), reason),
                }
            attempt += 1
            await asyncio.sleep(2 * attempt)
        return {'ok': False, 'error': _describe_error(130429)}

    async def _send_one(self, client, to, text):
        # Link previews are on (owner's report of 19/11/2026: links the bot sent looked like bare
        # text). WhatsApp then shows the first link's title and picture under the message, as it
        # does for links people type. Messages without a link look the same as before.
        message = {
            'messaging_product': 'whatsapp',
            'recipient_type': 'individual',
            'to': str(to),
            'type': 'text',
            'text': {'preview_url': True, 'body': md_to_whatsapp(text)},
        }
        return await self._post_json(client, f'{self.phone_number_id}/messages', message)

    async def _send(self, client, chat, text, reply_markup=None):
        if self.giau_trang_thai and not str(text or '').strip():
            return
        outgoing = text or localefmt.chu('(không có nội dung)', '(no content)')
        for piece in _chunks(outgoing):
            result = await self._send_one(client, chat, piece)
            handed = (result.get('messages') or [{}])[0].get('id') if result.get('ok') else ''
            bot_delivery.note(
                result.get('ok'), result.get('error'), result.get('code'), handed, 'whatsapp'
            )
            if not result.get('ok'):
                # Stop at the first refused piece; the rest would arrive out of context.
                self.last_error = result.get('error', '')
                print(f'[whatsapp send] {result.get("error")}', file=sys.stderr)
                break

    async def send_text(self, chat, text):
        body = str(text or '').strip()
        if not body:
            return False, 'empty message'
        if not self.token or not self.phone_number_id:
            return False, localefmt.chu(
                'thiếu access token hoặc phone number id WhatsApp',
                'missing WhatsApp access token or phone number id',
            )
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
            for piece in _chunks(body):
                result = await self._send_one(client, chat, piece)
                if not result.get('ok'):
                    return False, result.get('error', '')
        return True, ''

    async def send_file(self, path, caption='', chat=None):
        """Upload a file to Meta's media store and send it by its media id. Gives (ok, error)."""
        recipient = chat or (self.chat_ids[0] if self.chat_ids else '')
        if not recipient:
            return False, 'no recipient'
        file_path = Path(str(path))
        try:
            if not file_path.is_file():
                return False, f'file not found: {path}'
            content = file_path.read_bytes()
        except Exception as exc:
            return False, f'{type(exc).__name__}: {exc}'
        mime = mimetypes.guess_type(file_path.name)[0] or 'application/octet-stream'
        kind = _media_kind(mime, len(content) / (1024 * 1024))
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0)) as client:
            try:
                upload = await client.post(
                    f'{GRAPH}/{self.phone_number_id}/media',
                    headers=self._auth_headers(),
                    data={'messaging_product': 'whatsapp', 'type': mime},
                    files={'file': (file_path.name, content, mime)},
                )
                stored = upload.json() or {}
            except Exception as exc:
                return False, f'{type(exc).__name__}: {exc}'
            media_id = stored.get('id')
            if not media_id:
                problem = stored.get('error') or {}
                reason = problem.get('message') or 'upload failed'
                return False, _describe_error(problem.get('code'), reason)
            attachment = {'id': media_id}
            attachment.update({'caption': md_to_whatsapp(str(caption))[:1000]} if caption else {})
            if kind == 'document':
                attachment['filename'] = file_path.name
            message = {
                'messaging_product': 'whatsapp',
                'to': str(recipient),
                'type': kind,
                kind: attachment,
            }
            sent = await self._post_json(client, f'{self.phone_number_id}/messages', message)
        if sent.get('ok'):
            return True, ''
        return False, sent.get('error', '')

    async def _mark_read(self, client, message_id, typing=True):
        """Send the read receipt, with the typing indicator attached when `typing` is set.

        Since 2025 the Cloud API only offers the indicator as part of a read receipt."""
        if message_id:
            receipt = {'messaging_product': 'whatsapp', 'status': 'read', 'message_id': message_id}
            receipt.update({'typing_indicator': {'type': 'text'}} if typing else {})
            await self._post_json(client, f'{self.phone_number_id}/messages', receipt)

    # Incoming messages

    def _seen_before(self, mid) -> bool:
        """True for a message id already handled; a new id is remembered on the way."""
        message_id = str(mid or '')
        repeat = bool(message_id) and message_id in self._recent_ids
        if message_id and not repeat:
            self._recent_ids[message_id] = None
            if len(self._recent_ids) > MAX_DEDUPE:
                del self._recent_ids[next(iter(self._recent_ids))]
        return repeat

    async def _fetch_media(self, client, media_id) -> tuple:
        """Download an attachment: Graph first gives a short-lived URL, then the bytes."""
        lookup = await client.get(f'{GRAPH}/{media_id}', headers=self._auth_headers())
        details = lookup.json() or {}
        media_url = details.get('url')
        if not media_url:
            raise RuntimeError('no media url')
        if int(details.get('file_size') or 0) > MAX_DOWNLOAD_MB * 1024 * 1024:
            raise RuntimeError(f'larger than {MAX_DOWNLOAD_MB}MB')
        download = await client.get(
            media_url, headers=self._auth_headers(), timeout=httpx.Timeout(180.0)
        )
        download.raise_for_status()
        return download.content, str(details.get('mime_type') or '')

    async def _transcribe(self, audio: bytes) -> str:
        if not self.stt_fn:
            return stt.loi_thanh_dong('thieu_key')
        try:
            heard = await self.stt_fn(audio, f'whatsapp_{int(time.time())}.ogg')
        except Exception as exc:
            heard = {
                'ok': False,
                'noi_voi_naota': stt.loi_thanh_dong('loi', f'{type(exc).__name__}: {exc}'),
            }
        if (heard or {}).get('ok'):
            return stt.khoi_thoai(heard.get('text'), 'WhatsApp')
        return (heard or {}).get('noi_voi_naota') or stt.loi_thanh_dong('loi')

    def _store_download(self, chat, media: dict, data: bytes, mime: str) -> Path:
        """Write a received file into the inbox folder under a name nothing else holds yet.

        Review of 2026-11-05: the customer's own file name used to be written as is, so a
        second file with the same name (even from another customer, the inbox folder is
        shared) replaced the first. Like Telegram, a numbered name is chosen until a free one
        turns up, and a name made only of dots ("..") can never point at the folder itself."""
        setting = self.download_dir(chat) if callable(self.download_dir) else self.download_dir
        folder = Path(setting) if setting else Path('whatsapp-inbox')
        folder.mkdir(parents=True, exist_ok=True)
        extension = _EXTENSION_FOR_MIME.get(mime, '')
        wanted = str(media.get('filename') or _stamped_name(extension))
        cleaned = _UNSAFE_FILENAME_CHARS.sub('_', wanted).strip().lstrip('.')
        cleaned = cleaned or _stamped_name(extension)
        target = folder / cleaned
        stem, suffix = Path(cleaned).stem, Path(cleaned).suffix
        counter = 1
        while target.exists():
            target = folder / f'{stem}_{counter}{suffix}'
            counter += 1
        target.write_bytes(data)
        return target

    async def _media_text(self, client, kind, media: dict, chat) -> str:
        caption = str(media.get('caption') or '').strip()
        if kind == 'sticker':
            return localefmt.chu(
                '[Người dùng gửi một sticker WhatsApp.]', '[The user sent a WhatsApp sticker.]'
            )
        try:
            data, mime = await self._fetch_media(client, media.get('id'))
        except Exception as exc:
            inbound_media.log_failure('whatsapp', kind, exc)
            return inbound_media.failed_note(kind, 'WhatsApp', caption)
        if kind == 'audio':
            return await self._transcribe(data)
        saved_at = self._store_download(chat, media, data, mime)
        note = localefmt.chu(
            f'[Người dùng gửi file qua WhatsApp, đã tải về: {saved_at}]',
            f'[The user sent a file on WhatsApp, downloaded to: {saved_at}]',
        )
        if caption:
            note += '\n' + caption
        return note.strip()

    async def _message_text(self, client, msg, chat) -> str:
        """What the bot should read for one incoming message ('' means nothing to answer)."""
        kind = msg.get('type')
        if kind == 'text':
            return str((msg.get('text') or {}).get('body') or '').strip()
        if kind == 'interactive':
            return _interactive_text(msg.get('interactive') or {})
        if kind == 'order':
            return order_text(msg.get('order') or {})
        if kind == 'contacts':
            return contacts_text(msg.get('contacts') or [])
        if kind == 'button':
            return str((msg.get('button') or {}).get('text') or '').strip()
        if kind in _DOWNLOADED_KINDS:
            return await self._media_text(client, kind, msg.get(kind) or {}, chat)
        if kind == 'location':
            return _location_text(msg.get('location') or {})
        # Reactions, edits and system notices carry nothing to reply to.
        return ''

    async def _safe_message(self, msg, contacts):
        try:
            await self._on_message(msg, contacts)
        except Exception as exc:
            print(f'[whatsapp message] {type(exc).__name__}: {exc}', file=sys.stderr)

    def _allowed(self, chat) -> bool:
        """An empty allowlist lets everyone in; otherwise only the listed chats."""
        return not self.chat_ids or chat in self.chat_ids

    def _turn_meta(self, chat, sender, message_id, msg) -> dict:
        """The context the gateway hands to the answering turn for one message."""
        return dict(
            platform='whatsapp',
            chat_id=chat,
            chat_type='private',
            chat_title='',
            user_name=sender,
            username=sender,
            user_id=chat,
            message_id=message_id,
            bot_username=self.bot_username,
            mentioned=False,
            reply_to_bot=bool(msg.get('context')),
        )

    async def _on_message(self, msg, contacts):
        # A stopped bot and a message seen before both get the empty sender, so they are dropped.
        skip = self._stop or self._seen_before(msg.get('id'))
        chat = '' if skip else str(msg.get('from') or '')
        if not chat:
            return
        self.last_inbound = time.time()
        if not self._client:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(60.0))
        client = self._client
        message_id = msg.get('id')
        meta = self._turn_meta(chat, contacts.get(chat, ''), message_id, msg)
        if not self._allowed(chat):
            refusal = localefmt.chu(
                'Bạn không có quyền dùng bot Naota này.',
                'You are not allowed to use this Naota bot.',
            )
            await self._send(client, chat, refusal)
            return
        notice = self._stranger_notice(meta)
        if notice is not None:
            if notice:
                await self._send(client, chat, notice)
            return
        text = await self._message_text(client, msg, chat)
        if not text:
            return
        origin = context_notes(msg)
        if origin:
            text = f'{origin}\n{text}'
        # An ad card is stored with the conversation: the inbox pins it above the chat and the
        # bot sees it on every turn.
        card = ad_card(msg)
        meta.update({'ad': card, 'conversation_metadata': {'ad': card}} if card else {})
        # Only the read receipt for now. Typing waits for `_handle_turn`, because a paused bot or
        # a chat the owner took over must not show "typing..." and then stay silent.
        await self._mark_read(client, message_id, typing=False)
        meta['_wa_mid'] = message_id
        await self._dispatch(client, chat, text, meta)

    # One answering turn

    async def _typing_loop(self, client, message_id):
        while True:
            await asyncio.sleep(TYPING_EVERY)
            await self._mark_read(client, message_id)

    async def _handle_turn(self, client, chat, text, meta=None):
        tools = []
        files = []
        started = time.monotonic()
        message_id = (meta or {}).get('_wa_mid')
        await self._mark_read(client, message_id)
        typing_task = asyncio.create_task(self._typing_loop(client, message_id))

        async def progress(line):
            tool_name = ten_tool(line)
            if tool_name and tool_name not in tools:
                tools.append(tool_name)

        try:
            outcome = await self._answer_once(text, meta, progress)
            if outcome is None:
                return  # /stop cancelled the turn
            reply = outcome[0]
            quiet = False
            if isinstance(reply, dict):
                files = reply.get('files') or []
                quiet = bool(reply.get('im_lang'))
                reply = reply.get('text') or ''
            has_words = bool(str(reply or '').strip())
            if quiet and not has_words and not files:
                return
            # The owner's own bot shows which tools ran and how long it took; customers never do.
            elapsed = time.monotonic() - started
            reply = reply if self.giau_trang_thai else with_trace(reply, tools, elapsed)
            if str(reply or '').strip() or not files:
                await self._send(client, chat, reply)
            for item in files:
                file_path, file_caption = _file_and_caption(item)
                ok, err = await self.send_file(file_path, file_caption, chat=chat)
                bot_delivery.note(ok, err)
                if not ok and not self.giau_trang_thai:
                    await self._send(client, chat, f'⚠ {Path(str(file_path)).name}: {err}')
        finally:
            typing_task.cancel()

    async def _answer_once(self, text, meta, progress):
        """answer_fn's reply wrapped in a 1-tuple, or None when the turn was cancelled. A crash
        becomes a stand-in reply; customer-facing bots say nothing about technical failures."""
        try:
            return (await self.answer_fn(text, meta, progress),)
        except asyncio.CancelledError:
            return None
        except Exception as exc:
            print(f'[whatsapp turn failed] {type(exc).__name__}: {exc}', file=sys.stderr)
            if not self.giau_trang_thai:
                return (f'⚠ {type(exc).__name__}: {exc}',)
            from telegram_bot import _im_khi_hong

            return (_im_khi_hong(),)

    # Start and stop

    def _failed_start(self, reason: str, identity_problem: bool = False) -> None:
        self.status = 'error'
        self.last_error = reason
        if identity_problem:
            # Kept apart so the account screen can say the credentials themselves are wrong.
            self.loi_danh_tinh = reason

    async def _stay_registered(self):
        """Check the credentials once, then keep this bot listed for the webhook.

        There is no connection to hold because Meta pushes to us. The task exists so that
        supervisors, which treat a live `_task` as a running bot, see it as up."""
        if not self.token or not self.phone_number_id:
            missing = localefmt.chu(
                'Thiếu phone number id hoặc access token.',
                'Missing the phone number id or access token.',
            )
            self._failed_start(missing)
            return
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as client:
            identity = await whoami(client, self.phone_number_id, self.token)
        if not identity.get('ok'):
            self._failed_start(identity.get('error', ''), identity_problem=True)
            return
        self.bot_username = identity.get('username', '')
        previous = _REGISTRY.get(self.phone_number_id)
        if previous is not None and previous is not self:
            print(
                f'[whatsapp] phone number id {self.phone_number_id} was served by another bot; '
                'the newest one takes over',
                file=sys.stderr,
            )
        _REGISTRY[self.phone_number_id] = self
        self.status, self.last_error = 'polling', ''
        # Webhooks deliver the messages; this task only holds the registry slot until stop().
        try:
            while True:
                if self._stop:
                    break
                await asyncio.sleep(3600)
        finally:
            self._unregister()

    def _unregister(self):
        """Free the registry slot, unless a newer bot for the same number already holds it."""
        holder = _REGISTRY.get(self.phone_number_id)
        if holder is self:
            del _REGISTRY[self.phone_number_id]

    def start(self):
        self._stop, self.status = False, 'starting'
        running = self._task is not None and not self._task.done()
        if not running:
            self._task = asyncio.create_task(self._stay_registered())

    def stop(self):
        self._stop = True
        self.status = 'stopped'
        self._unregister()
        turns = list(self._current.values())
        self._current.clear()
        self._cho.clear()
        for turn in turns:
            if turn and not turn.done():
                turn.cancel()
        keeper, self._task = self._task, None
        if keeper:
            keeper.cancel()
        client, self._client = self._client, None
        if client:
            # Outside a running loop there is nothing to schedule the close on; let it go.
            with contextlib.suppress(Exception):
                asyncio.get_event_loop().create_task(client.aclose())


async def whoami(client, phone_number_id, token) -> dict:
    """Ask Graph which phone number an id belongs to.

    Gives {"ok": True, "username", "bot_name"} or {"ok": False, "error"}."""
    try:
        response = await client.get(
            f'{GRAPH}/{phone_number_id}',
            params={'fields': 'display_phone_number,verified_name'},
            headers={'Authorization': f'Bearer {token}'},
        )
        info = response.json() or {}
    except Exception as exc:
        return {
            'ok': False,
            'error': localefmt.chu(f'Không nối được Meta: {exc}', f'Could not reach Meta: {exc}'),
        }
    number = info.get('display_phone_number')
    if info.get('error') or not number:
        problem = info.get('error') or {}
        reason = problem.get('message') or 'invalid credentials'
        return {'ok': False, 'error': _describe_error(problem.get('code'), reason)}
    return {
        'ok': True,
        'username': str(number),
        'bot_name': str(info.get('verified_name') or ''),
    }


# Errors the owner can do something about, as (code, Vietnamese, English). Meta's full list:
# https://developers.facebook.com/docs/whatsapp/cloud-api/support/error-codes
_FIXABLE_ERRORS = (
    (
        131047,
        'quá 24 giờ kể từ tin cuối người đó nhắn, WhatsApp chỉ cho gửi tin mẫu (template). '
        'Nhắn cho số bot một câu bất kỳ để mở lại cửa sổ 24 giờ',
        'more than 24 hours since this person last wrote, so WhatsApp only allows template '
        'messages. Send the bot any message to reopen the 24-hour window',
    ),
    (
        190,
        'access token hết hạn hoặc sai. Dùng token vĩnh viễn của System User, không dùng token '
        'tạm 24 giờ',
        'the access token expired or is wrong. Use a permanent System User token, '
        'not the temporary 24-hour one',
    ),
    (
        131030,
        'số người nhận chưa được thêm vào danh sách thử nghiệm của app',
        "the recipient is not in the app's test number list",
    ),
    (
        131026,
        'không gửi được tới số này (chưa có WhatsApp hoặc chặn)',
        'could not deliver to this number (no WhatsApp, or blocked)',
    ),
    (
        100,
        'tham số sai, thường là phone number id không đúng',
        'invalid parameter, usually a wrong phone number id',
    ),
    (
        80007,
        'vượt hạn mức gửi của WhatsApp, thử lại sau',
        'WhatsApp rate limit reached, try again later',
    ),
    (
        130429,
        'số này đang gửi quá nhanh, WhatsApp tạm chặn, thử lại sau',
        'this number is sending too fast and WhatsApp is throttling it, try again later',
    ),
    (
        131056,
        'gửi quá nhiều tin cho cùng một người trong thời gian ngắn, thử lại sau',
        'too many messages to the same person in a short time, try again later',
    ),
    (
        131053,
        'WhatsApp không nhận file này (sai định dạng hoặc quá lớn)',
        'WhatsApp refused this file (unsupported type or too large)',
    ),
)
_ERROR_TEXT = {code: (vi, en) for code, vi, en in _FIXABLE_ERRORS}


def _describe_error(code, fallback='') -> str:
    """A plain-language error for a Graph code, or the raw message with its code attached."""
    number = None
    with contextlib.suppress(Exception):
        number = int(code)
    known = _ERROR_TEXT.get(number)
    if not known:
        suffix = f' ({code})' if code else ''
        return f'{fallback or "error"}{suffix}'
    vietnamese, english = known
    return localefmt.chu(f'{vietnamese} ({number})', f'{english} ({number})')
