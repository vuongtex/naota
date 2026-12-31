"""Discord as a control channel for the owner.

Instead of waiting for an Interactions webhook, Naota dials OUT to Discord's Gateway over a
WebSocket. It therefore works from a laptop or behind NAT without a public address (the same idea
as Telegram long polling and Slack Socket Mode), and it receives ordinary messages, not just slash
commands.

The bot token from the Developer Portal's Bot tab is the only credential. The bot subscribes to
GUILDS, GUILD_MESSAGES and DIRECT_MESSAGES, none of them privileged. Without MESSAGE_CONTENT,
Discord still delivers the text of direct messages and of server messages that @mention the bot,
and those are exactly the turns this channel answers. The owner never has to switch on a privileged
intent, which would also start a review once the bot is in 100+ servers.

`DiscordBot` honours the transport contract shared with `TelegramBot` and `SlackBot` (see
`bot_gateway`), so `owner_channels` can run it without knowing the platform.

How Discord differs from Slack:
  1. We must keep the socket alive ourselves. HELLO announces a heartbeat interval and Discord
     disconnects clients that skip beats; a beat whose ACK never arrives means the socket is dead
     and we reconnect.
  2. After a disconnect we RESUME (op 6) when Discord allows it, so messages sent in between are
     replayed instead of lost. Otherwise we IDENTIFY again from the start.
  3. One message holds 2000 characters at most, so longer answers are split.
  4. Discord renders Markdown itself, so text goes out unchanged.
  5. Writing to a user directly first requires a DM channel (POST /users/@me/channels). Background
     results reach an owner listed by user id that way."""

import asyncio, contextlib, itertools, json, random, re, sys, time  # noqa: E401
from pathlib import Path

import httpx, localefmt, stt  # noqa: E401
import bot_delivery
from bot_gateway import HangLuot, dong_vet, parse_chat_ids, ten_tool, trace_wanted

API = 'https://discord.com/api/v10'
GATEWAY_QS = '/?v=10&encoding=json'

# GUILDS is bit 0, GUILD_MESSAGES bit 9, DIRECT_MESSAGES bit 12; no privileged intent among them.
INTENTS = (1 << 0) | (1 << 9) | (1 << 12)

# The hard limit is 2000 characters; the difference leaves room for closing a code fence.
MAX_MSG = 1900
_SEEN_IDS_CAP = 2000
_INBOUND_FILE_MB = 20
# What a server without boosts accepts as an upload.
MAX_UPLOAD_MB = 10
# Discord clears the typing indicator after about ten seconds.
TYPING_EVERY = 8.0
_BACKOFF_CAP_S = 60
_FIRST_BACKOFF_S = 2

# Gateway opcodes handled here.
_OP_DISPATCH = 0
_OP_HEARTBEAT = 1
_OP_IDENTIFY = 2
_OP_RESUME = 6
_OP_RECONNECT = 7
_OP_INVALID_SESSION = 9
_OP_HELLO = 10
_OP_HEARTBEAT_ACK = 11
# Used when HELLO forgets to say.
_DEFAULT_HEARTBEAT_MS = 41250

# Only a plain message (type 0) or a reply (type 19) starts a turn; joins, pins and thread notices
# are ignored.
_TURN_MESSAGE_TYPES = (0, 19)

_BAD_TOKEN = (
    'Discord từ chối bot token (token sai hoặc đã đổi).',
    'Discord rejected the bot token (wrong or regenerated token).',
)

# Close codes after which reconnecting is useless until the owner fixes something.
_CLOSE_NEEDS_OWNER = {
    4004: _BAD_TOKEN,
    4010: ('Discord báo shard không hợp lệ.', 'Discord reported an invalid shard.'),
    4011: (
        'Bot đã ở quá nhiều server, cần chia shard.',
        'The bot is in too many servers and needs sharding.',
    ),
    4012: ('Phiên bản Gateway không hợp lệ.', 'Invalid Gateway version.'),
    4013: ('Intent không hợp lệ.', 'Invalid intents.'),
    4014: (
        'Bot đang xin một intent chưa được bật trong Developer Portal.',
        'The bot asks for an intent that is not enabled in the Developer Portal.',
    ),
}
# Close codes after which the old session cannot be resumed (bad sequence, session expired).
_CLOSE_FORGETS_SESSION = (4007, 4009)
# The code we close with when dropping a socket deliberately; the session stays resumable.
_CLOSE_FOR_RESUME = 4000

_MENTION_TAG = re.compile(r'<@!?(\d+)>')
_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SENT_OK = (200, 201)
# First-send error codes showing the id belongs to a user rather than a postable channel.
_NOT_A_CHANNEL_CODES = (10003, 50001)
_FENCE = '```'
_NO_MENTIONS = {'parse': []}
_USER_AGENT = 'DiscordBot (https://github.com/vuongtex/naota, 1.0)'
_OWN_MESSAGES_KEPT = 500
_FILES_PER_MESSAGE = 4


def _http(seconds: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(seconds))


def _cut_point(text: str, size: int) -> int:
    """Index to split at: the last blank line, newline or space beyond the middle of `size`."""
    for separator in ('\n\n', '\n', ' '):
        found = text.rfind(separator, 0, size)
        if found >= size // 2:
            return found
    return size


def _chunks(text: str, size: int = MAX_MSG) -> list:
    """Cut a long answer into messages Discord will take.

    Cuts fall on paragraphs or lines when possible and never in the middle of a word. A cut inside
    a ``` block closes the block before the cut and opens it again after, so each half still shows
    as code."""
    rest = str(text or '')
    if len(rest) <= size:
        return [rest]
    out = []
    while len(rest) > size:
        at = _cut_point(rest, size)
        piece, rest = rest[:at].rstrip(), rest[at:].lstrip('\n')
        if piece.count(_FENCE) % 2 == 1:
            piece += '\n' + _FENCE
            rest = _FENCE + '\n' + rest
        out.append(piece)
    if rest.strip():
        out.append(rest)
    return out


def _clean_token(raw) -> str:
    """The token alone, even when pasted together with Discord's "Bot " prefix."""
    value = str(raw or '').strip()
    return value[4:].strip() if value.lower().startswith('bot ') else value


def _retry_after(response) -> float:
    wait = 1.0
    with contextlib.suppress(Exception):
        wait = float((response.json() or {}).get('retry_after') or 1)
    return wait


def _body_of(response):
    """The JSON body of a reply as a dict or list; {} for anything else."""
    parsed = {}
    with contextlib.suppress(Exception):
        parsed = response.json() if response.content else {}
    return parsed if isinstance(parsed, (dict, list)) else {}


def _file_and_caption(item):
    if isinstance(item, dict):
        return item.get('path'), item.get('caption', '')
    return item, ''


class DiscordBot(HangLuot):
    """Discord transport honouring the `TelegramBot` contract.

    Provides start(), stop(), status, last_error, _task, send_text and send_file, together with
    the attributes `bot_gateway.HangLuot` depends on."""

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
        self.token = _clean_token(token)
        self.bot_id, self.bot_username = '', ''
        # What the gateway calls back into. Discord has no buttons here, so callback_fn stays None.
        self.answer_fn, self.command_fn, self.callback_fn = answer_fn, command_fn, None
        self.precheck_fn, self.event_fn, self.stt_fn = precheck_fn, event_fn, stt_fn
        self.download_dir, self.commands = download_dir, list(commands or [])
        self.chat_ids = parse_chat_ids(chat_id)
        self.giau_trang_thai, self.doc_moi_tin_nhom = bool(giau_trang_thai), False
        # Lifecycle, watched by HangLuot and the supervisor. status goes off, starting, polling,
        # then error or stopped.
        self.status, self.last_error, self.loi_danh_tinh = 'off', '', ''
        self._stop, self._task = False, None
        self._current, self._cho = {}, {}
        # Ids of handled messages, oldest first (a dict keeps insertion order).
        self._recent_ids = {}
        # Server channel -> id of the message the next answer should quote.
        self._reply_to = {}
        # The bot's own recent message ids, so a reply to the bot can be recognised.
        self._own_message_ids = {}
        # User id -> the DM channel opened with that user.
        self._dm = {}
        # Everything a RESUME needs after the connection dropped.
        self._last_seq, self._session_id, self._resume_url = None, '', ''
        self._beat_answered = True

    # ---- REST

    def _auth_headers(self) -> dict:
        return {'Authorization': f'Bot {self.token}', 'User-Agent': _USER_AGENT}

    async def _api(self, client, method, path, **kw):
        """One REST call; returns (status, parsed body or {}).

        A 429 makes it wait as long as Discord says (capped at ten seconds) and try a single time
        more. A network error comes back as status 0."""
        attempts = 2
        while attempts:
            attempts -= 1
            try:
                response = await client.request(
                    method, API + path, headers=self._auth_headers(), **kw
                )
            except Exception as exc:
                return 0, {'message': f'{type(exc).__name__}: {exc}'}
            if response.status_code != 429 or not attempts:
                return response.status_code, _body_of(response)
            await asyncio.sleep(min(_retry_after(response), 10))
        return 429, {'message': 'rate limited'}

    def _remember_own_message(self, message_id: str) -> None:
        kept = self._own_message_ids
        kept[message_id] = None
        if len(kept) > _OWN_MESSAGES_KEPT:
            kept.pop(next(iter(kept)))

    async def _post_chunk(self, client, channel, text, reply_to=None):
        payload = {'content': text, 'allowed_mentions': _NO_MENTIONS}
        if reply_to:
            payload['message_reference'] = {'message_id': reply_to, 'fail_if_not_exists': False}
        result = await self._api(client, 'POST', f'/channels/{channel}/messages', json=payload)
        status, body = result
        if status in _SENT_OK and isinstance(body, dict) and body.get('id'):
            self._remember_own_message(str(body['id']))
        return result

    async def _open_dm(self, client, user_id) -> str:
        user = str(user_id or '')
        cached = self._dm.get(user)
        if cached is not None:
            return cached
        status, body = await self._api(
            client, 'POST', '/users/@me/channels', json={'recipient_id': user}
        )
        channel = str((body or {}).get('id') or '') if status in _SENT_OK else ''
        if channel:
            self._dm[user] = channel
        return channel

    async def _send(self, client, chat, text, reply_markup=None):
        """Post an answer, using as many messages as needed.

        `reply_markup` is accepted and ignored so that `bot_gateway._dispatch` can call every
        channel the same way."""
        blank = not str(text or '').strip()
        if blank and self.giau_trang_thai:
            return
        quote = self._reply_to.get(chat)
        pieces = _chunks(text or localefmt.chu('(không có nội dung)', '(no content)'))
        for position, piece in enumerate(pieces):
            status, body = await self._post_chunk(client, chat, piece, None if position else quote)
            bot_delivery.note(status in _SENT_OK, _describe_failure(status, body))
            if status not in _SENT_OK:
                reason = str((body or {}).get('message'))[:200]
                print(f'[discord send] HTTP {status} {reason}', file=sys.stderr)

    async def send_text(self, chat, text):
        """Send a message outside any turn, for instance a background result or the test button.

        `chat` is a channel id seen during a turn, or a user id from the allow-list, for which a
        DM is opened. Returns (ok, error)."""
        message = str(text or '').strip()
        if not message:
            return False, 'empty message'
        if not self.token:
            return False, localefmt.chu('thiếu bot token Discord', 'missing Discord bot token')
        first, *others = _chunks(message)
        async with _http(30.0) as client:
            channel = str(chat or '')
            status, body = await self._post_chunk(client, channel, first)
            if self._looks_like_user(status, body):
                # Posting there is not possible: treat the id as a person and message them in private.
                channel = await self._open_dm(client, channel)
                if not channel:
                    no_dm = localefmt.chu(
                        'không mở được tin nhắn riêng với người này (họ phải chung ít nhất một '
                        'server với bot, và không chặn tin nhắn riêng)',
                        'could not open a DM with this user (they must share a server with the '
                        'bot and allow direct messages)',
                    )
                    return False, no_dm
                status, body = await self._post_chunk(client, channel, first)
            for piece in others if status in _SENT_OK else ():
                status, body = await self._post_chunk(client, channel, piece)
                if status not in _SENT_OK:
                    break
        if status in _SENT_OK:
            return True, ''
        return False, _describe_failure(status, body)

    @staticmethod
    def _looks_like_user(status, answer) -> bool:
        if status in (400, 403):
            return isinstance(answer, dict) and answer.get('code') in _NOT_A_CHANNEL_CODES
        return status == 404

    async def send_file(self, path, caption='', chat=None):
        """Upload a file as a multipart attachment. Returns (ok, error)."""
        channel = chat or (self.chat_ids[0] if self.chat_ids else '')
        if not channel:
            return False, 'no channel to send to'
        source = Path(str(path))
        try:
            if not source.is_file():
                return False, f'file not found: {path}'
            if source.stat().st_size > MAX_UPLOAD_MB * 1024 * 1024:
                too_big = localefmt.chu(
                    f'file lớn hơn {MAX_UPLOAD_MB}MB, Discord không nhận',
                    f'file over {MAX_UPLOAD_MB}MB, Discord refuses it',
                )
                return False, too_big
            data = source.read_bytes()
        except Exception as exc:
            return False, f'{type(exc).__name__}: {exc}'
        payload = {
            'content': str(caption or '')[:MAX_MSG],
            'allowed_mentions': _NO_MENTIONS,
            'attachments': [{'id': 0, 'filename': source.name}],
        }
        async with _http(300.0) as client:
            status, body = await self._api(
                client,
                'POST',
                f'/channels/{channel}/messages',
                data={'payload_json': json.dumps(payload)},
                files={'files[0]': (source.name, data)},
            )
        return (True, '') if status in _SENT_OK else (False, _describe_failure(status, body))

    # ---- incoming messages

    def _already_handled(self, key) -> bool:
        """True for an id seen before. A new id is stored (capped; the oldest is dropped)."""
        seen = self._recent_ids
        if not key or key in seen:
            return bool(key)
        seen[key] = None
        while len(seen) > _SEEN_IDS_CAP:
            seen.pop(next(iter(seen)))
        return False

    def _mentions_me(self, message) -> bool:
        if not self.bot_id:
            return False
        users = {str((user or {}).get('id')) for user in message.get('mentions') or []}
        if self.bot_id in users:
            return True
        return self.bot_id in _MENTION_TAG.findall(str(message.get('content') or ''))

    def _without_my_mention(self, text) -> str:
        cleaned = str(text or '')
        if self.bot_id:
            cleaned = re.sub(rf'<@!?{re.escape(self.bot_id)}>', '', cleaned)
        return cleaned.strip()

    def _turn_meta(self, message) -> dict:
        sender = message.get('author') or {}
        quoted = (message.get('message_reference') or {}).get('message_id')
        username = str(sender.get('username') or '')
        return {
            'platform': 'discord',
            'chat_id': str(message.get('channel_id') or ''),
            'chat_type': 'group' if message.get('guild_id') else 'private',
            'chat_title': '',
            'user_name': str(sender.get('global_name') or sender.get('username') or ''),
            'username': username,
            'user_id': str(sender.get('id') or ''),
            'message_id': str(message.get('id') or ''),
            'bot_username': self.bot_username,
            'mentioned': self._mentions_me(message),
            'reply_to_bot': bool(quoted) and str(quoted) in self._own_message_ids,
        }

    async def _voice_note(self, audio: bytes, name: str) -> str:
        transcribe = self.stt_fn
        if not transcribe:
            return stt.loi_thanh_dong('thieu_key')
        try:
            result = await transcribe(audio, name)
        except Exception as exc:
            failure = stt.loi_thanh_dong('loi', f'{type(exc).__name__}: {exc}')
            result = {'ok': False, 'noi_voi_naota': failure}
        result = result or {}
        if result.get('ok'):
            return stt.khoi_thoai(result.get('text'), 'Discord')
        return result.get('noi_voi_naota') or stt.loi_thanh_dong('loi')

    def _save_attachment(self, chat, name: str, data: bytes) -> Path:
        where = self.download_dir(chat) if callable(self.download_dir) else self.download_dir
        inbox = Path(where) if where else Path('discord-inbox')
        inbox.mkdir(parents=True, exist_ok=True)
        stamped = f'discord_{int(time.time())}_{name}'
        destination = inbox / _UNSAFE_FILENAME_CHARS.sub('_', stamped)
        destination.write_bytes(data)
        return destination

    async def _attachment_line(self, client, attachment, chat) -> str | None:
        """What one attachment adds to the turn's text, or None for an attachment with no link."""
        name = str(attachment.get('filename') or 'file')
        url = attachment.get('url')
        content_type = str(attachment.get('content_type') or '')
        if not url:
            return None
        if int(attachment.get('size') or 0) > _INBOUND_FILE_MB << 20:
            return f'[{name}: > {_INBOUND_FILE_MB}MB, not downloaded]'
        try:
            fetched = await client.get(url, timeout=httpx.Timeout(180.0), follow_redirects=True)
            fetched.raise_for_status()
            data = fetched.content
        except Exception as exc:
            return f'[{name}: download failed, {type(exc).__name__}]'
        if content_type.startswith('audio/') or attachment.get('duration_secs') is not None:
            return await self._voice_note(data, name)
        stored = self._save_attachment(chat, name, data)
        return localefmt.chu(
            f'[Người dùng gửi file qua Discord, đã tải về: {stored}]',
            f'[The user sent a file on Discord, downloaded to: {stored}]',
        )

    async def _ingest_files(self, client, message, meta) -> str:
        """Download the user's attachments (up to four); voice clips are transcribed."""
        collected = []
        for attachment in (message.get('attachments') or [])[:_FILES_PER_MESSAGE]:
            line = await self._attachment_line(client, attachment, meta.get('chat_id', ''))
            if line is not None:
                collected.append(line)
        return '\n'.join(collected)

    def _ignored(self, message, chat) -> bool:
        """Messages that are never a turn: from a bot (or ourselves), not a chat message type, or
        already handled."""
        sender = message.get('author') or {}
        if sender.get('bot') or str(sender.get('id') or '') == self.bot_id:
            return True
        if int(message.get('type') or 0) not in _TURN_MESSAGE_TYPES:
            return True
        return not chat or self._already_handled(str(message.get('id') or ''))

    async def _on_message(self, client, message):
        chat = str(message.get('channel_id') or '')
        if self._ignored(message, chat):
            return
        meta = self._turn_meta(message)
        in_server = meta['chat_type'] != 'private'
        # In a server channel, members talking to each other are not addressing the owner bot.
        if (
            in_server
            and not (meta['mentioned'] or meta['reply_to_bot'])
            and not self.giau_trang_thai
        ):
            return
        permitted = meta['user_id'] in self.chat_ids or chat in self.chat_ids
        if self.chat_ids and not permitted:
            await self._send(
                client,
                chat,
                localefmt.chu(
                    'Bạn không có quyền dùng bot Naota này.',
                    'You are not allowed to use this Naota bot.',
                ),
            )
            return
        notice = self._stranger_notice(meta)
        if notice is not None:
            if notice:
                self._reply_to[chat] = meta['message_id'] if in_server else None
                await self._send(client, chat, notice)
            return
        text = self._without_my_mention(message.get('content'))
        # Discord reserves "/" for registered slash commands, so "!stop", "!new" and so on stand in
        # for the slash commands of the other channels (Slack does the same).
        if text[:1] == '!' and text[1:2].isalpha():
            text = f'/{text[1:]}'
        if message.get('attachments'):
            extra = await self._ingest_files(client, message, meta)
            text = f'{text}\n{extra}'.strip() if extra else text
        if text:
            self._reply_to[chat] = meta['message_id'] if in_server else None
            await self._dispatch(client, chat, text, meta)

    # ---- one answering turn

    async def _keep_typing(self, client, chat):
        """Keep the typing indicator on until the turn cancels this task."""
        with contextlib.suppress(asyncio.CancelledError):
            for _ in itertools.count():
                await self._api(client, 'POST', f'/channels/{chat}/typing')
                await asyncio.sleep(TYPING_EVERY)

    def _error_reply(self, exc) -> str:
        print(f'[discord turn failed] {type(exc).__name__}: {exc}', file=sys.stderr)
        from telegram_bot import CAU_LOI_NGUOI_THAT

        return CAU_LOI_NGUOI_THAT if self.giau_trang_thai else f'⚠ {type(exc).__name__}: {exc}'

    async def _send_files(self, client, chat, attachments):
        for item in attachments:
            file_path, file_caption = _file_and_caption(item)
            ok, err = await self.send_file(file_path, file_caption, chat=chat)
            bot_delivery.note(ok, err)
            if not ok:
                print(f'[discord send file] {file_path}: {err}', file=sys.stderr)
                if not self.giau_trang_thai:
                    await self._send(client, chat, f'⚠ {Path(str(file_path)).name}: {err}')

    async def _handle_turn(self, client, chat, text, meta=None):
        tools_seen: list = []
        began = time.monotonic()
        typing = asyncio.create_task(self._keep_typing(client, chat))

        async def progress(line):
            name = ten_tool(line)
            if name and name not in tools_seen:
                tools_seen.append(name)

        cancelled = False
        try:
            answer = await self.answer_fn(text, meta, progress)
        except asyncio.CancelledError:
            typing.cancel()
            cancelled = True
        except Exception as exc:
            answer = self._error_reply(exc)
        finally:
            typing.cancel()
        if cancelled:
            return
        attachments, silent = [], False
        if isinstance(answer, dict):
            attachments = answer.get('files') or []
            silent = bool(answer.get('im_lang'))
            answer = answer.get('text') or ''
        if silent and not str(answer or '').strip() and not attachments:
            return
        if tools_seen and not self.giau_trang_thai and trace_wanted():
            # A small line above the answer naming the tools that ran, for the owner to see.
            answer = f'-# {dong_vet(tools_seen, time.monotonic() - began)}\n{answer}'
        if not attachments or str(answer or '').strip():
            await self._send(client, chat, answer)
        await self._send_files(client, chat, attachments)

    # ---- the Gateway connection

    async def _whoami(self, client) -> bool:
        status, body = await self._api(client, 'GET', '/users/@me')
        known = status == 200 and isinstance(body, dict) and bool(body.get('id'))
        if known:
            self.bot_id = str(body['id'])
            self.bot_username = str(body.get('username') or '')
            self.loi_danh_tinh = ''
        elif status == 401:
            self.loi_danh_tinh = localefmt.chu(*_BAD_TOKEN)
        else:
            self.loi_danh_tinh = _describe_failure(status, body)
        return known

    async def _gateway_url(self, client) -> str:
        status, body = await self._api(client, 'GET', '/gateway/bot')
        if status != 200 or not isinstance(body, dict) or not body.get('url'):
            raise RuntimeError(_describe_failure(status, body))
        return str(body['url'])

    async def _send_frame(self, ws, op, data):
        await ws.send(json.dumps({'op': op, 'd': data}))

    async def _beat(self, ws, every: float):
        """Heartbeat for one socket; the first beat comes at a random moment of the interval."""
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await asyncio.sleep(every * random.random())
            while self._beat_answered:
                self._beat_answered = False
                await self._send_frame(ws, _OP_HEARTBEAT, self._last_seq)
                await asyncio.sleep(every)
            # The previous beat was never acknowledged: the socket is dead, so close it.
            await ws.close(code=_CLOSE_FOR_RESUME)

    async def _log_in(self, ws):
        """RESUME the earlier session if one exists, else IDENTIFY from scratch."""
        if self._session_id:
            op = _OP_RESUME
            data = {'token': self.token, 'session_id': self._session_id, 'seq': self._last_seq}
        else:
            op = _OP_IDENTIFY
            device = {'os': sys.platform, 'browser': 'naota', 'device': 'naota'}
            data = {'token': self.token, 'intents': INTENTS, 'properties': device}
        await self._send_frame(ws, op, data)

    def _forget_session(self):
        self._session_id, self._last_seq, self._resume_url = '', None, ''

    def _mark_running(self):
        self.status, self.last_error = 'polling', ''

    def _on_event(self, client, name, data: dict):
        if name == 'MESSAGE_CREATE':
            asyncio.create_task(self._safe_message(client, data))
        elif name == 'RESUMED':
            self._mark_running()
        elif name == 'READY':
            self._session_id = str(data.get('session_id') or '')
            self._resume_url = str(data.get('resume_gateway_url') or '')
            account = data.get('user') or {}
            self.bot_id = str(account.get('id') or self.bot_id)
            self.bot_username = str(account.get('username') or self.bot_username)
            self._mark_running()
            print(f'[discord] connected as @{self.bot_username}', file=sys.stderr)

    async def _on_frame(self, ws, client, frame, beats: list) -> bool:
        """Act on one Gateway frame. False means the socket should be left."""
        op = frame.get('op')
        if frame.get('s') is not None:
            self._last_seq = frame['s']
        if op == _OP_HELLO:
            self._beat_answered = True
            every_ms = (frame.get('d') or {}).get('heartbeat_interval') or _DEFAULT_HEARTBEAT_MS
            beats.append(asyncio.create_task(self._beat(ws, float(every_ms) / 1000)))
            await self._log_in(ws)
        elif op == _OP_HEARTBEAT_ACK:
            self._beat_answered = True
        elif op == _OP_HEARTBEAT:
            # Discord asks for a beat immediately.
            await self._send_frame(ws, _OP_HEARTBEAT, self._last_seq)
        elif op == _OP_RECONNECT:
            # Discord wants us elsewhere: close, then resume on a fresh socket.
            await ws.close(code=_CLOSE_FOR_RESUME)
            return False
        elif op == _OP_INVALID_SESSION:
            if not frame.get('d'):
                self._forget_session()
            await asyncio.sleep(random.uniform(1, 5))
            await self._log_in(ws)
        elif op == _OP_DISPATCH:
            self._on_event(client, frame.get('t'), frame.get('d') or {})
        return True

    async def _run_socket(self, client, url: str):
        """Serve one Gateway connection until it closes; `_supervise` decides what comes next.

        Raises `_NeedsOwnerFix` when the close code shows that retrying cannot help."""
        import websockets

        beats: list = []
        connection = websockets.connect(
            url + GATEWAY_QS, max_size=16 * 1024 * 1024, ping_interval=None
        )
        async with connection as ws:
            try:
                async for packet in _frames(ws):
                    if self._stop:
                        break
                    frame = _decode(packet)
                    if frame is _NOT_JSON:
                        continue
                    if not await self._on_frame(ws, client, frame, beats):
                        break
            finally:
                for beat in beats[-1:]:
                    beat.cancel()
            closed_with = ws.close_code
        if closed_with in _CLOSE_NEEDS_OWNER:
            raise _NeedsOwnerFix(localefmt.chu(*_CLOSE_NEEDS_OWNER[closed_with]))
        if closed_with in _CLOSE_FORGETS_SESSION:
            self._forget_session()

    def _fail(self, reason: str) -> None:
        self.status, self.last_error = 'error', reason

    async def _connect_once(self, client) -> str:
        """One connection attempt: 'closed' after the socket ended normally, 'failed' after an
        error worth retrying, 'give_up' when only the owner can fix it."""
        try:
            resumable = self._session_id and self._resume_url
            url = self._resume_url if resumable else await self._gateway_url(client)
            await self._run_socket(client, url)
        except asyncio.CancelledError:
            raise
        except _NeedsOwnerFix as exc:
            self._fail(str(exc))
            print(f'[discord] {exc}', file=sys.stderr)
            return 'give_up'
        except Exception as exc:
            if not self._stop:
                problem = f'{type(exc).__name__}: {exc}'[:300]
                self._fail(problem)
                print(f'[discord gateway] {problem}', file=sys.stderr)
            return 'failed'
        return 'closed'

    async def _supervise(self):
        async with _http(60.0) as client:
            if not self.token:
                self._fail(localefmt.chu('Chưa có bot token Discord.', 'No Discord bot token yet.'))
                return
            if not await self._whoami(client):
                self._fail(self.loi_danh_tinh)
                return
            pause = _FIRST_BACKOFF_S
            while not self._stop:
                outcome = await self._connect_once(client)
                if outcome == 'give_up':
                    return
                if outcome == 'closed':
                    pause = _FIRST_BACKOFF_S
                if self._stop:
                    break
                await asyncio.sleep(pause)
                pause = min(_BACKOFF_CAP_S, pause * 2)
        print('[discord] stopped', file=sys.stderr)

    async def _safe_message(self, client, message):
        try:
            await self._on_message(client, message)
        except Exception as exc:
            print(f'[discord message] {type(exc).__name__}: {exc}', file=sys.stderr)

    def start(self):
        self._stop, self.status = False, 'starting'
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._supervise())

    def stop(self):
        self._stop, self.status = True, 'stopped'
        for running in list(self._current.values()):
            if running and not running.done():
                running.cancel()
        for table in (self._current, self._cho):
            table.clear()
        task, self._task = self._task, None
        if task:
            task.cancel()


class _NeedsOwnerFix(Exception):
    """The socket closed for a reason only the owner can repair (bad token, missing intent)."""


async def _frames(ws):
    """Yield a socket's messages and end quietly however the socket closes.

    websockets raises ConnectionClosedError for codes like 4004. Absorbing it here lets the caller
    handle clean and failed closes alike, by reading `ws.close_code` afterwards."""
    from websockets.exceptions import ConnectionClosed

    with contextlib.suppress(ConnectionClosed):
        async for packet in ws:
            yield packet


_NOT_JSON = object()


def _decode(packet):
    """The decoded Gateway frame, or `_NOT_JSON` if the text is not valid JSON."""
    frame = _NOT_JSON
    with contextlib.suppress(Exception):
        frame = json.loads(packet)
    return frame


# Discord error codes, translated into something the owner can act on.
_API_ERRORS = {
    10003: ('không tìm thấy kênh', 'unknown channel'),
    10013: ('không tìm thấy người dùng', 'unknown user'),
    50001: ('bot không có quyền vào kênh này', 'the bot has no access to this channel'),
    50007: ('người này chặn tin nhắn riêng từ bot', 'this user does not accept DMs from the bot'),
    50013: (
        'bot thiếu quyền (Send Messages / Attach Files) trong kênh này',
        'the bot lacks a permission (Send Messages / Attach Files) in this channel',
    ),
}


def _describe_failure(status, body) -> str:
    info = body if isinstance(body, dict) else {}
    code = info.get('code')
    if code in _API_ERRORS:
        vi_text, en_text = _API_ERRORS[code]
        return localefmt.chu(f'{vi_text} ({code})', f'{en_text} ({code})')
    if status == 401:
        return localefmt.chu('token Discord không hợp lệ (401)', 'invalid Discord token (401)')
    message = str(info.get('message') or '')[:200]
    return f'HTTP {status}: {message}' if message else f'HTTP {status}'
