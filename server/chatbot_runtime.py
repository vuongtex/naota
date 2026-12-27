"""The parts of NAOTA's customer bots that are not a turn, a prompt or a running connector.

Kept here for now, each with its own section below: pictures, video and voice for a turn, stepping
aside for staff, feeding the group judge, the documents of a bot, replies the owner asks for in the
inbox and what the bot learns from them, passing a staff answer on, and the "Try bot" button.

The turn itself is bot_turn.py, the prompt bot_prompt.py, who may talk to a bot bot_gate.py, the
running connectors bot_runner.py, bells bot_bells.py. bot_glue.py joins them to the rest of NAOTA
and holds main.py's callbacks (`bot_glue.deps`).
"""

from __future__ import annotations

import asyncio, contextlib, hashlib, re, sys, time  # noqa: E401
from pathlib import Path
from typing import Any, Dict, Optional

# What one reply carries, and the documents behind it.
import ai_disclosure, bot_gateway, bot_glue, bot_linked_docs, bot_reaction  # noqa: E401
import channel_accounts, channels, chat_files, message_split  # noqa: E401
from bot_profile import chat_in, group_allowed, scope_of
from bot_text import attempt_now

# The bot's own records and judge.
import chatbot_doc_tools, chatbot_grounding, chatbot_reply_policy  # noqa: E401
import chatbot_reply_policy_store, chatbot_store, chatbot_tu_dong, conversations  # noqa: E401
import localefmt, staff_requests, vision_input  # noqa: E401

# Shapes passed around this module (plain dicts, named for the reader).
BotRecord = Dict[str, Any]  # a bot from chatbot_store, plus the "_" keys a turn adds
TurnMeta = Dict[str, Any]  # what a channel tells about one incoming message
Conversation = Dict[str, Any]  # an inbox conversation row


# ---------------------------------------------------------------- photos, video, voice
_KEM_ANH = '(tin này kèm một ảnh mà bạn không xem được, chỉ có phần chú thích) '
# Labels for a turn whose photo is one the message QUOTES rather than one just sent.
_QUOTE_ANH = (
    '(tin này trả lời một ảnh gửi trước đó trong cuộc chat; ảnh đó được gửi kèm để bạn xem) '
)
_QUOTE_ANH_MU = (
    '(tin này trả lời một ảnh gửi trước đó trong cuộc chat, nhưng bạn không xem được ảnh đó) '
)


def gan_nhan_anh(text_engine: str, meta: Optional[TurnMeta]) -> str:
    """Prefix a photo turn the model cannot see, so it does not answer as if it had looked at the photo."""
    turn = meta or {}
    if turn.get('co_anh'):
        return (_QUOTE_ANH_MU if turn.get('anh_quote') else _KEM_ANH) + text_engine
    return str(text_engine)


ANH_TOI_DA_GIAY = 90  # cap on one photo download, so a slow host never stalls the reply
ANH_CHO_GIAY = 180  # how long an untagged photo waits for the same person to call the bot
CHI_CO_ANH = '(khách gửi ảnh, không kèm lời nhắn)'
# (bot_id, chat_id, user_id) -> [{paths, url, msg, ts}] oldest first: photos that did not call the bot.
# A list because an album of plain photos followed by a tag must show every photo.
_ANH_CHO: dict[tuple[str, str, str], list[dict]] = {}


def _brain_path_inside(root: Path, candidate: str) -> str:
    """Resolved path of `candidate` when it is an existing file inside `root`, else ""."""

    def inside() -> str:
        resolved = Path(candidate).resolve()
        ok = root.resolve() in resolved.parents and resolved.exists()
        return str(resolved) if ok else ''

    return attempt_now('brain path', inside, default='')


def _photo_links(turn: dict) -> list:
    """Photo links to download for this turn, oldest first, capped at the vision limit."""
    links = list(turn.get('_anh_cho_urls') or [])
    if turn.get('co_anh'):
        own = {'url': turn.get('image_url'), 'msg': turn.get('message_id')}
        links = [*(turn.get('more_images') or []), own]
    usable = [link for link in links if isinstance(link, dict) and link.get('url')]
    return usable[-vision_input.MAX_IMAGES :]


async def anh_cho_bot(text_engine: str, meta: Optional[TurnMeta], cfg: BotRecord) -> tuple:
    """Put this turn's photos into the chat for the bot's own model; returns (text, image paths).

    The bot's model looks first; another brain describes a photo only when that model is blind (main.py).
    Photos come from three places: a gateway's download marker in the text (removed, since it is a server
    path a stranger must not see and the model cannot open), a Zalo photo link fetched with the usual link
    safety rails into attachments/zalo/<chat>/, and `image_path`, a file a gateway already saved. A photo we
    know of but cannot get keeps the honest "you cannot see it" label."""
    turn = meta or {}
    if turn.get('audio_urls'):
        # Spoken words go before typed ones.
        text_engine = await nghe_cho_bot(turn, cfg) + text_engine
    root = attempt_now('brain root', lambda: Path(bot_glue.deps['brain_root'](cfg['brain'])))
    if root is None:  # no brain root (tests, odd records): nothing to show
        return gan_nhan_anh(text_engine, turn), []
    text, found_paths = vision_input.take_image_markers(text_engine, root)
    paths = list(found_paths)
    # Office and PDF files become their text, because a default-level bot has no tool to open a path.
    text = await chat_files.inline_documents(
        text, root, bot_glue.deps.get('describe'), str(turn.get('chat_id') or '')
    )
    paths.extend(str(p) for p in turn.get('_anh_cho') or [] if Path(p).exists())
    saved = str(turn.get('image_path') or '')
    if saved and vision_input.is_image_path(saved):
        inside = _brain_path_inside(root, saved)
        if inside:
            paths.append(inside)
    links = _photo_links(turn)
    if links and not paths:
        jobs = [
            _fetch_turn_photo(str(link['url']), link.get('msg'), n, root, turn, cfg)
            for n, link in enumerate(links)
        ]
        paths.extend(filter(None, await asyncio.gather(*jobs)))
    elif turn.get('co_anh') and not links and not paths:
        _ghi_ly_do_anh(
            cfg, 'tin ảnh tới mà không kèm link ảnh nào (bản Zalo đang chạy không gửi link)'
        )
    note = ''
    if turn.get('video_url') or turn.get('video_path'):
        frames, note = await video_cho_bot(turn, root, cfg)
        room = vision_input.MAX_IMAGES - len(paths)
        paths.extend(frames[: max(room, 0)])
    if len(paths) == 0:
        return note + (gan_nhan_anh(text, turn) if turn.get('co_anh') else text), []
    shown = paths[: vision_input.MAX_IMAGES]
    if turn.get('anh_quote'):
        return note + _QUOTE_ANH + text, shown
    body = text if (text.strip() or note) else CHI_CO_ANH
    return note + body, shown


VIDEO_TRON = '[Khách gửi một video, không kèm lời nhắn]'
AUDIO_TRON = '[Khách gửi tin thoại, không gõ chữ]'  # the heard words are added by `nghe_cho_bot`
AUDIO_MAX_BYTES = 25 << 20  # 25 MB, the hearing service's own upload cap
AUDIO_TOI_DA_GIAY = 240  # budget to fetch and hear the voice messages of one turn
# Budget for one video (download, frames, speech); past it the bot answers without the video.
VIDEO_TOI_DA_GIAY = 180


def _hear_for(cfg: BotRecord):
    """Speech-to-text callable for this bot, told which Agent speaks so that Agent's vendor hears first.

    None when nothing is wired; the plain callable when it does not accept an agent."""
    ear = bot_glue.deps.get('transcribe')
    agent = (cfg or {}).get('agent')
    if ear is None or not isinstance(agent, dict) or not agent:
        return ear
    import inspect

    try:
        takes_agent = 'agent' in inspect.signature(ear).parameters
    except (TypeError, ValueError):  # builtins and odd callables have no readable signature
        takes_agent = False
    if not takes_agent:
        return ear

    async def _hear_as_agent(data, name):
        return await ear(data, name, agent=agent)

    return _hear_as_agent


def _chat_folder(root, chat_id) -> Path:
    """attachments/zalo/<safe chat id>/ in the bot's brain."""
    from image_host import attachments_folder
    from image_vision import SAFE_PART

    safe = SAFE_PART.sub('_', str(chat_id or 'chat'))[:64] or 'chat'
    return attachments_folder(root) / 'zalo' / safe


async def video_cho_bot(meta: Optional[TurnMeta], root: Path, cfg: BotRecord) -> tuple:
    """(frame paths, note for the model) for this turn's video.

    Frames go next to the customer's photos. An unusable video still produces a note, so the model admits it
    could not watch it rather than pretending."""
    from video_vision import look, look_file
    from video_vision import note as video_note

    link = str(meta.get('video_url') or '')
    local = str(meta.get('video_path') or '')
    folder = _chat_folder(root, meta.get('chat_id'))
    message = str(meta.get('video_msg') or meta.get('message_id') or '')
    if local and not link:
        # Same rule as photos: only a clip inside this bot's own brain.
        own = attempt_now('video path', lambda: Path(root).resolve() in Path(local).resolve().parents)
        if not own:
            return [], video_note({'frames': [], 'why': 'file video nằm ngoài brain của bot'})
    ear = _hear_for(cfg)
    try:
        job = look(link, folder, message, ear) if link else look_file(local, folder, message, ear)
        result = await asyncio.wait_for(job, VIDEO_TOI_DA_GIAY)
    except asyncio.TimeoutError:
        result = {'frames': [], 'why': 'xử lý video quá lâu'}
    except Exception as e:  # noqa: BLE001 - a broken video must not cost the reply
        result = {'frames': [], 'why': f'xử lý video lỗi: {type(e).__name__}'}
    if not result.get('frames'):
        print(f"[chatbot] video not shown to the bot: {result.get('why')}", file=sys.stderr)
        _ghi_ly_do_anh(cfg, 'không xem được video: ' + str(result.get('why') or ''))
    frames = [str(Path(frame).resolve()) for frame, _at in result.get('frames') or []]
    return frames, video_note(result, str(meta.get('video_truoc') or ''))


_VOICE_NO_EAR = '(khách gửi một tin thoại nhưng bạn không nghe được: Naota chưa nối bộ nghe. Nhờ khách gõ chữ.) '
_VOICE_UNCLEAR = (
    '(khách gửi một tin thoại nhưng không nghe ra lời nào. Nhờ khách nói lại rõ hơn hoặc gõ chữ.) '
)
_VOICE_NO_KEY = (
    '(khách gửi một tin thoại nhưng bạn không nghe được vì chưa có bộ nghe. Nhờ khách gõ chữ, '
    'đừng nhắc gì tới cài đặt hay API key.) '
)
_VOICE_FAILED = (
    '(khách gửi một tin thoại nhưng bạn không nghe được. Đừng đoán nội dung; nhờ khách gõ chữ.) '
)


async def _hear_one_voice(hear, link: str, n: int, cfg: BotRecord) -> str:
    """Fetch one voice message to a temp folder, hear it, and return the line for the model."""
    from tempfile import TemporaryDirectory

    from zalo_attachments import fetch_file

    if not callable(hear):
        return _VOICE_NO_EAR
    with TemporaryDirectory(prefix='naota-voice-') as tmp:
        spec = {'url': link, 'name': f'voice{n}.m4a'}
        saved, why = await fetch_file(spec, Path(tmp), AUDIO_MAX_BYTES)
        if not saved:
            _ghi_ly_do_anh(cfg, 'không tải được tin thoại: ' + why)
            return f'(khách gửi một tin thoại nhưng bạn không nghe được: {why}. Đừng đoán nội dung; nhờ khách gõ chữ.) '
        audio = Path(saved)
        heard = await hear(audio.read_bytes(), audio.name)
    heard = heard or {}
    words = str(heard.get('text') or '').strip()
    plain = words.replace('"', "'")
    if heard.get('ok') and words:
        return (
            f'(khách gửi tin thoại, máy nghe chép lại, có thể sai vài chữ: "{plain}") '
        )
    reason = str(heard.get('ly_do') or '')
    if reason == 'khong_nghe_ro':
        return _VOICE_UNCLEAR
    _ghi_ly_do_anh(cfg, 'không nghe được tin thoại: ' + (reason or 'lỗi'))
    return _VOICE_NO_KEY if reason == 'thieu_key' else _VOICE_FAILED


async def nghe_cho_bot(meta: Optional[TurnMeta], cfg: BotRecord) -> str:
    """Hear this turn's voice messages (`audio_urls`, personal Zalo) and return lines for the model.

    Each line is what was said, or why it could not be heard (the bot then asks the customer to type).
    Downloads use the size-capped pinned-IP fetcher and are deleted right away."""
    links = [str(u) for u in meta.get('audio_urls') or [] if str(u or '').startswith('https://')]
    if len(links) == 0:
        return ''
    ear = _hear_for(cfg)
    heard: list[str] = []
    try:
        for n, link in enumerate(links):
            heard.append(
                await asyncio.wait_for(_hear_one_voice(ear, link, n, cfg), AUDIO_TOI_DA_GIAY)
            )
    except asyncio.TimeoutError:
        heard.append('(khách gửi tin thoại nhưng nghe quá lâu nên bỏ dở. Nhờ khách gõ chữ.) ')
    except Exception as e:  # noqa: BLE001 - an unheard voice message must not cost the reply
        print(f'[chatbot] voice message failed: {type(e).__name__}: {e}', file=sys.stderr)
        heard.append('(khách gửi một tin thoại nhưng bạn không nghe được. Nhờ khách gõ chữ.) ')
    return ''.join(heard)


async def _fetch_turn_photo(
    url: str, msg_id, index: int, root: Path, meta: Optional[TurnMeta], cfg: BotRecord
) -> str:
    """Download one photo of the turn; its resolved path, or "" with the reason noted for the bot log."""
    try:
        import image_vision

        # A photo without an id gets its own stem, because `fetch_image` reuses a file with the same stem.
        stem = image_vision.SAFE_PART.sub('_', str(msg_id or ''))[:40]
        stem = stem or f'{int(time.time())}_{index}'
        folder = _chat_folder(root, meta.get('chat_id'))

        async def fetch() -> tuple:
            return await asyncio.wait_for(
                image_vision.fetch_image(url, folder, stem), ANH_TOI_DA_GIAY
            )

        saved, why = await fetch()
        # A fresh Zalo photo is sometimes not on the image host yet, or the network blinked: one retry.
        worth_retry = not saved and _tai_lai_duoc(why)
        if worth_retry:
            await asyncio.sleep(2)
            saved, why = await fetch()

        if saved:
            return str(Path(saved).resolve(strict=False))
        print(f'[chatbot] không tải được ảnh khách gửi: {why}', file=sys.stderr)
        _ghi_ly_do_anh(cfg, f'không tải được ảnh: {why}')
    except Exception as e:  # noqa: BLE001
        print(f'[chatbot] tải ảnh lỗi: {type(e).__name__}: {e}', file=sys.stderr)
        _ghi_ly_do_anh(cfg, f'tải ảnh lỗi: {type(e).__name__}: {e}')
    return ''


def _ghi_ly_do_anh(cfg: BotRecord, ly_do: str) -> None:
    """Remember on the turn why the bot could not see the customer's photo, so the bot log can show it."""
    if isinstance(cfg, dict):  # noting a reason must never cost the turn
        cfg['_anh_loi'] = f'Bot không xem được ảnh khách gửi: {ly_do}'[:300]


_NO_RETRY_HINTS = ('mb ', 'mb nên', 'quá nhiều', 'không phải ảnh', 'không phải https', 'an toàn')


def _tai_lai_duoc(why: Optional[str]) -> bool:
    """Worth one retry: timeouts and transient errors, not "too big" or "not an image"."""
    reason = str(why or '').lower()
    return all(hint not in reason for hint in _NO_RETRY_HINTS)


def _photo_key(bot_id, meta: Optional[TurnMeta]) -> tuple:
    turn = meta or {}
    return str(bot_id), str(turn.get('chat_id') or ''), str(turn.get('user_id') or '')


def nho_anh_khong_goi(bot_id: str, meta: Optional[TurnMeta], text: str, root) -> None:
    """Keep a group photo that did not call the bot for `ANH_CHO_GIAY` seconds.

    When the same person then calls the bot ("@bot look at the photo above") the bot sees it. Telegram gives a
    saved file; Zalo gives a link, fetched only if the bot is actually called."""
    turn = meta or {}
    paths = vision_input.take_image_markers(text, root)[1] if root else []
    link = str(turn.get('image_url') or '') if turn.get('co_anh') else ''
    if paths or link:
        stamp = time.time()
        _sweep_kept_photos(stamp)
        key = _photo_key(bot_id, turn)
        fresh = [item for item in _ANH_CHO.get(key) or [] if stamp - item['ts'] <= ANH_CHO_GIAY]
        fresh.append(
            {'paths': paths, 'url': link, 'msg': str(turn.get('message_id') or ''), 'ts': stamp}
        )
        _ANH_CHO[key] = fresh[-vision_input.MAX_IMAGES :]


def _sweep_kept_photos(stamp: float) -> None:
    """Past 500 kept chats, drop every one whose newest photo has expired: one sweep, not per call."""
    if len(_ANH_CHO) <= 500:
        return
    for expired in [
        k for k, kept in _ANH_CHO.items() if not kept or stamp - kept[-1]['ts'] > ANH_CHO_GIAY
    ]:
        del _ANH_CHO[expired]


def lay_anh_cho(bot_id: str, meta: Optional[TurnMeta]) -> list:
    """Take (once) the still-fresh photos kept for this person in this chat, oldest first."""
    oldest_allowed = time.time() - ANH_CHO_GIAY
    kept = _ANH_CHO.pop(_photo_key(bot_id, meta), None) or []
    return [item for item in kept if item['ts'] >= oldest_allowed]


def gan_anh_cho(bot_id: str, meta: Optional[TurnMeta], text: str) -> dict:
    """Copy of `meta` with remembered photos attached, for an answered turn that has no photo of its own.

    Called only once the bot decided to answer, so it also covers self-judge turns without a tag."""
    turn = dict(meta or {})
    own_photo = turn.get('co_anh') or turn.get('image_path')
    if own_photo and turn.get('more_images'):
        lay_anh_cho(bot_id, turn)  # the gathered album already carries them; do not show them twice
    if own_photo or vision_input.take_image_markers(text)[1]:
        return turn
    kept = lay_anh_cho(bot_id, turn)
    saved_files = [p for item in kept for p in item.get('paths') or []]
    links = [{'url': item['url'], 'msg': item['msg']} for item in kept if item.get('url')]
    if saved_files:
        turn['_anh_cho'] = saved_files
    elif links:
        turn['_anh_cho_urls'] = links
    return turn


# ---------------------------------------------------------------- stepping aside for staff
# When a staff member answers from the channel's own app (Zalo OA app, Page inbox), the bot can keep out of
# that chat for the bot's `nhuong_tay_phut` minutes, counted from the staff message. Off unless set (blank or 0).
# Messages the channel sends by itself do not count: the welcome to a new follower (no customer message yet)
# and the automatic reply seconds after the customer writes. Webhooks may arrive slightly out of order.
STAFF_YIELD_DEFAULT_S = 0  # off unless the bot sets minutes
STAFF_AUTO_REPLY_S = 10  # a business message this soon after the customer's is the channel's own
AUTO_REPLY_EARLY_S = 2  # slack for webhooks arriving out of order
# (channel, account id, chat id) -> time of the latest staff message.
_STAFF_AT: dict[tuple[str, str, str], float] = {}
_STAFF_AT_MAX = 2000  # entries; past it the older half goes


def staff_yield_seconds(cfg: BotRecord) -> int:
    """Seconds the bot keeps out after a staff message (`nhuong_tay_phut` minutes); 0 = never."""
    minutes = (cfg or {}).get('nhuong_tay_phut')
    blank = minutes is None or not str(minutes).strip()
    value = None if blank else attempt_now('yield minutes', int, minutes)
    if value is None:
        return STAFF_YIELD_DEFAULT_S
    return max(value, 0) * 60


def _staff_key(cfg: BotRecord, meta: Optional[TurnMeta]) -> tuple:
    account, channel = bot_glue.account_and_channel(cfg, meta or {})
    return channel, account, str((meta or {}).get('chat_id') or '')


def is_auto_reply(staff_at: Optional[float], customer_at: Optional[float]) -> bool:
    """Is a business message at `staff_at` the channel's automatic answer to the customer message at
    `customer_at`? Only after it (0 to STAFF_AUTO_REPLY_S s, with AUTO_REPLY_EARLY_S s of slack): an old
    `abs()` check mistook a staff answer the customer replied to quickly for an automatic one."""
    delta = float(staff_at) - float(customer_at)
    return delta >= -AUTO_REPLY_EARLY_S and delta < STAFF_AUTO_REPLY_S


def note_staff_message(
    cfg: BotRecord, meta: Optional[TurnMeta], sent_at: float, last_customer_at: Optional[float]
) -> bool:
    """Record a staff message for the step-aside rule; False (nothing kept) when it looks automatic."""
    # No customer message yet means a welcome; one just before means the channel's automatic answer.
    automatic = last_customer_at is None or is_auto_reply(sent_at, last_customer_at)
    if not automatic:
        if len(_STAFF_AT) >= _STAFF_AT_MAX:
            for stale in sorted(_STAFF_AT, key=_STAFF_AT.get)[: _STAFF_AT_MAX // 2]:
                del _STAFF_AT[stale]
        _STAFF_AT[_staff_key(cfg, meta)] = float(sent_at)
    return not automatic


def staff_yielding(cfg: BotRecord, meta: Optional[TurnMeta], now: Optional[float] = None) -> bool:
    """True while the bot should keep out of this private chat because staff answered recently.

    `received_at` is when the customer's message reached Naota. A staff message right AFTER it (or after any
    message gathered into this turn, `received_times`) is the channel's automatic reply to it, so it is
    forgotten and the bot answers; one shortly BEFORE it is a person the customer is replying to."""
    in_private = str((meta or {}).get('chat_type') or 'private') == 'private'
    chat_key = _staff_key(cfg, meta) if in_private else None
    staff_at = _STAFF_AT.get(chat_key) if chat_key else None
    if not staff_at:
        return False
    clock = time.time() if now is None else float(now)
    arrived = attempt_now(
        'arrival', lambda: float((meta or {}).get('received_at') or clock), default=clock
    )
    window = staff_yield_seconds(cfg)
    expired = window <= 0 or clock - staff_at >= window
    stale = expired or any(
        is_auto_reply(staff_at, moment) for moment in (arrived, *bot_gateway.received_times(meta))
    )
    if stale:
        _STAFF_AT.pop(chat_key, None)
    return not stale


# ---------------------------------------------------------------- group judge wiring
# The judge itself lives in `chatbot_reply_policy` (spec: bo-phan-xu-nhom). Here it is fed: plain-name calls for
# every bot, a hook for transports that read the whole group (personal Zalo), and the judge calls in bot_glue.py.
_RP_CHECK_EVERY_S = 300  # seconds between role-profile freshness checks per bot
_RP_CHECKED: dict[str, float] = {}


def _rp_is_group(meta: Optional[TurnMeta]) -> bool:
    return str((meta or {}).get('chat_type') or 'private') != 'private'


def _rp_agent_text(cfg: BotRecord) -> str:
    """The bot's Agent file as text (name, role, description, body); "" when it cannot be read."""

    def read() -> str:
        agent = cfg.get('agent') or {}
        reader = bot_glue.deps['read_agent']
        head, body = reader(agent.get('brain') or cfg.get('brain'), agent.get('slug'))
        said = [str(head[key]) for key in ('name', 'role', 'description') if (head or {}).get(key)]
        return f"{' '.join(said)}\n{body or ''}".strip()

    return attempt_now('agent text', read, default='')


def _rp_role_text(cfg: BotRecord) -> str:
    """This bot's role: the generated role profile when there is one, else the raw Agent text."""
    stored = attempt_now('role profile', chatbot_reply_policy_store.get_role_profile, cfg.get('id'))
    generated = (stored or {}).get('generated_text')
    return generated if generated else _rp_agent_text(cfg)[:1500]


# bot_id -> whether its brain has documents (known after the first profile).
_RP_HAS_DOCS: dict[str, bool] = {}


def _rp_fold_guidelines(cfg: BotRecord) -> None:
    """Move old free-text "speak-up rules" into the bot's lessons once, then clear them from the config.

    On a write error the old text stays, and the judge keeps reading it, so no rule is lost."""
    policy = cfg.get('reply_policy') or {}
    old = str(policy.get('guidelines') or '').strip()
    if old:
        bot_id = str(cfg.get('id') or '')
        attempt_now('old speak-up rules', _move_guidelines, cfg, bot_id, policy)


def _move_guidelines(cfg: BotRecord, bot_id: str, policy: dict) -> None:
    moved_at = time.time()
    for rule in chatbot_reply_policy.guideline_lines(policy['guidelines']):
        chatbot_reply_policy_store.add_lesson(bot_id, rule, moved_at)
    chatbot_store.update_bot(bot_id, {'reply_policy': {'guidelines': ''}})
    cfg['reply_policy'] = {**policy, 'guidelines': ''}


def _rp_profile(cfg: BotRecord, meta: Optional[TurnMeta] = None, with_role: bool = True):
    _rp_fold_guidelines(cfg)
    base = chatbot_reply_policy.BotProfile.from_bot(
        cfg,
        auto_aliases=(meta or {}).get('aliases_auto') or (),
        role_text=_rp_role_text(cfg) if with_role else '',
        has_docs=_RP_HAS_DOCS.get(str(cfg.get('id') or '')),
    )
    # Knobs set by the self-review loop or by the owner in chat (eagerness, messages tagging others).
    return chatbot_reply_policy.apply_tuning(base, chatbot_reply_policy_store)


# ---------------------------------------------------------------- open questions
# The bot (or a staff member) asked one person something in a self-judged group: that person's next message
# in the chat is a follow-up for OPEN_QUESTION_S, even hours later and without a "?". Stored in the judge's
# store so it survives a restart.
def _tracks_questions(cfg: BotRecord, meta: Optional[TurnMeta]) -> bool:
    """Only self-judged groups remember who was asked what."""
    return (
        _rp_is_group(meta) and (bot_glue.speaking(cfg, meta) or {}).get('reply_when') == 'auto'
    )


def _open_question(
    cfg: BotRecord,
    meta: Optional[TurnMeta],
    text: str,
    asked_by: str = 'bot',
    addressee: str = '',
    now: Optional[float] = None,
) -> bool:
    """Open a question to one person when `text` asks something, close the earlier one otherwise.

    `asked_by` is "bot" or "staff"; `addressee` defaults to the turn's sender. True when a question is now
    open. Never raises: this memory helps, it must not cost a turn."""
    turn = meta or {}
    person = str(addressee or turn.get('user_id') or '').strip()
    chat = str(turn.get('chat_id') or '')
    bot_id = str((cfg or {}).get('id') or '')
    if not (_tracks_questions(cfg, meta) and person and chat and bot_id):
        return False
    is_question = chatbot_reply_policy.asks_question(message_split.as_block(str(text or '')))
    if is_question:
        chatbot_reply_policy_store.set_open_question(bot_id, chat, person, asked_by, now)
    else:
        chatbot_reply_policy_store.clear_open_question(bot_id, chat, person)
    return bool(is_question)


def note_open_question(cfg, meta, text, *more, **named) -> bool:
    """`_open_question`, never raising: this memory helps, it must not cost a turn."""
    return attempt_now('open question', _open_question, cfg, meta, text, *more, default=False, **named)


def _open_question_of(cfg: BotRecord, meta: Optional[TurnMeta], text: str, ts: float) -> str:
    """ "bot" or "staff" when this message answers a question still open to its sender, else ""."""
    turn = meta or {}
    if turn.get('reaction') or turn.get('member_join') or not _tracks_questions(cfg, turn):
        return ''
    sender = str(turn.get('user_id') or '')
    if not sender:
        return ''
    # Personal Zalo judges one message twice (transport, then turn), so the key must be stable.
    stable_key = str(turn.get('message_id') or '')
    stable_key = (
        stable_key or 't:' + hashlib.sha1(f'{sender}\n{text}'.encode('utf-8')).hexdigest()[:16]
    )
    where = (str(cfg.get('id') or ''), str(turn.get('chat_id') or ''), sender)
    return attempt_now(
        'open question',
        chatbot_reply_policy_store.claim_open_question,
        *where,
        stable_key,
        ts,
        chatbot_reply_policy.OPEN_QUESTION_S,
        default='',
    )


def _mention_uid(item) -> str:
    if isinstance(item, dict):
        return str(item.get('uid') or item.get('id') or item.get('userId') or '').strip()
    return str(item or '').strip()


def staff_addressee(metadata: object) -> str:
    """The single person a hand-typed group message is for: its only tag, else the sender it quotes; "" when
    unclear (a message to the whole group opens nothing)."""
    data = metadata if isinstance(metadata, dict) else {}
    mentions = data.get('mentions')
    people = list(
        dict.fromkeys(
            filter(None, map(_mention_uid, mentions if isinstance(mentions, list) else []))
        )
    )
    if people:
        return people[0] if len(people) == 1 else ''

    quoted = data.get('replyTo')
    if not isinstance(quoted, dict):
        return ''
    for field in ('senderId', 'uidFrom', 'uid', 'from', 'userId'):
        value = str(quoted.get(field) or '').strip()
        if value:
            return value
    return ''


def _rp_event(
    cfg: BotRecord, profile, text: str, meta: Optional[TurnMeta], owner_typing: bool = False
):
    turn = meta or {}
    at = float(turn.get('ts') or time.time())
    bot_id = str(cfg.get('id') or '')
    chat = str(turn.get('chat_id') or '')
    spoke_at, spoke_to = chatbot_reply_policy.bot_context(bot_id, chat, at)
    sender = str(turn.get('user_id') or '')
    reacts = bool(turn.get('react_to')) and bot_glue.account_and_channel(cfg, turn)[1] in bot_reaction.CHANNELS
    return chatbot_reply_policy.Event(
        open_question=_open_question_of(cfg, meta, text, at),
        channel=str(turn.get('platform') or ''),
        bot_id=bot_id,
        chat_id=chat,
        chat_type=str(turn.get('chat_type') or 'group'),
        msg_id=str(turn.get('message_id') or ''),
        ts=at,
        text=str(text or ''),
        sender_id=sender,
        sender_name=str(turn.get('user_name') or ''),
        sender_role=chatbot_reply_policy.sender_role(profile, sender),
        mentioned=bool(turn.get('mentioned')),
        reply_to_bot=bool(turn.get('reply_to_bot')),
        window=chatbot_reply_policy.window_of(bot_id, chat, at),
        bot_last_spoke_ts=spoke_at,
        last_bot_addressee=spoke_to,
        owner_typing=bool(owner_typing),
        is_reaction=bool(turn.get('reaction')),
        can_react=reacts,
    )


def _rp_named_meta(cfg: BotRecord, text: str, meta) -> dict:
    """Copy of `meta` with `mentioned` set when a group message calls the bot by its plain name ("nhi mai ơi").

    Runs for every bot, judge on or off. A copy, because each callback gets its own copy of meta
    and must call this itself. A reaction quotes the message it sits on, so a name there is
    not a call."""
    turn = dict(meta or {})
    if (
        not _rp_is_group(turn)
        or turn.get('mentioned')
        or turn.get('reply_to_bot')
        or turn.get('reaction')
    ):
        return turn
    try:
        profile = _rp_profile(cfg, turn, with_role=False)
        probe = chatbot_reply_policy.Event(
            channel='',
            bot_id=profile.bot_id,
            chat_id='',
            chat_type='group',
            msg_id='',
            ts=0.0,
            text=str(text or ''),
            sender_id='',
        )
        if chatbot_reply_policy.detect_address(probe, profile).level == 'certain':
            turn['mentioned'] = True
    except Exception as e:  # noqa: BLE001 - detection failing behaves like no detection
        print(f'[reply_policy] nhận diện tên trơn lỗi: {type(e).__name__}', file=sys.stderr)
    return turn


_RP_RETRACT_CODES = ('rate_limited', 'taken_over', 'agent_silent')


def _rp_retract(dec: Any, code: str) -> None:
    """The judge said reply but a later gate stopped it: rewrite the log entry as silent and close its watch,
    so a follow-up is not credited to a reply that never happened."""
    decision = getattr(dec, 'decision_id', 0) if dec is not None else 0

    def rewrite() -> None:
        chatbot_reply_policy_store.amend_decision(decision, 'silent', code)
        chatbot_reply_policy_store.close_watch(decision)

    if decision:
        attempt_now('judge log', rewrite)


def _rp_add_alias(bot_id: str, alias: Optional[str]) -> None:
    record = chatbot_store.get_bot(bot_id) or {}
    known = list((record.get('reply_policy') or {}).get('aliases') or [])
    if not alias or alias in known:
        return
    chatbot_store.update_bot(bot_id, {'reply_policy': {'aliases': [*known, alias]}})


def _rp_schedule_profile(cfg: BotRecord) -> None:
    """Rebuild the role profile in the background when the Agent or its documents change, at most every five
    minutes per bot. Profiles are per BOT, so they are always built from the bot's own Agent, never from a
    partner chosen for one chat (`bot_glue.applied`)."""
    own_agent = cfg.get('_bot_agent')
    if isinstance(own_agent, dict):
        cfg = {k: v for k, v in cfg.items() if k not in ('_bot_agent', '_partner_name')}
        cfg['agent'] = own_agent
    bot_id = str(cfg.get('id') or '')
    checked_at = time.time()
    if checked_at - _RP_CHECKED.get(bot_id, 0.0) >= _RP_CHECK_EVERY_S:
        _RP_CHECKED[bot_id] = checked_at
        writer = chatbot_reply_policy.ask_fn()
        if writer is not None and not bot_glue.later(_rp_profile_job(cfg, writer)):
            print('[reply_policy] no running loop, role profile not scheduled', file=sys.stderr)


_RP_BACKOFF_S = 1800  # seconds to wait after a failed role profile


def _rp_collect(cfg: BotRecord) -> tuple:
    """(Agent text, document titles) for the role profile; reads disk, so it runs in a thread.

    Also records whether the bot has any documents at all."""
    root = bot_glue.deps['brain_root'](cfg['brain'])
    doc_files = bot_doc_files(cfg)
    google = attempt_now('Agent Google links', lambda: _linked_docs(cfg)['docs'], default=[])

    def count_docs() -> None:
        _RP_HAS_DOCS[str(cfg.get('id') or '')] = bool(
            google
            or chatbot_grounding.chi_muc(root, None, doc_files).get('manh')
            or chatbot_grounding.has_scoped_docs(root, doc_files)
        )

    attempt_now('counting documents', count_docs)  # unknown keeps the strict rule
    own = [Path(rel).stem for rel in chatbot_grounding.ds_tai_lieu(root, None, doc_files)][:40]
    return _rp_agent_text(cfg), [doc['title'] for doc in google] + own


def _rp_backoff(bot_id: str) -> None:
    _RP_CHECKED[bot_id] = time.time() + _RP_BACKOFF_S - _RP_CHECK_EVERY_S


async def _rp_profile_job(cfg: BotRecord, ask) -> None:
    """Build the role profile; a failure without any profile backs off 30 minutes instead of 5."""
    bot_id = str(cfg.get('id') or '')
    try:
        source_text, doc_titles = await asyncio.to_thread(_rp_collect, cfg)
        outcome = None
    except Exception as e:  # noqa: BLE001
        print(f'[reply_policy] đọc Agent/tài liệu lỗi: {type(e).__name__}', file=sys.stderr)
        outcome = {}
    if outcome is None:
        outcome = await chatbot_reply_policy.ensure_role_profile(
            cfg, source_text, doc_titles, chatbot_reply_policy_store, ask
        )
    if not (outcome.get('changed') or outcome.get('generated_text')):
        _rp_backoff(bot_id)


class PolicyHooks:
    """Judge hooks for transports that read every group message (personal Zalo).

    `prepare` runs for every allowed group message, before the gate and the quiet wait, and returns
    `{'mode', 'level', 'action'}` where action is `legacy` (old rules: judge off or shadow), `answer` (go on to
    `answer_fn`) or `drop` (silent, logged; only in mode on)."""

    _SHADOW_MAX = 20  # shadow runs waiting at once; more are skipped, they only feed comparisons

    def __init__(self, bot_id: str) -> None:
        self.bot_id = bot_id
        self._shadow_inflight = 0

    def nho_anh(self, meta: Optional[TurnMeta]) -> None:
        """Remember a plain group photo for when its sender calls the bot right after."""
        cfg = chatbot_store.get_bot(self.bot_id)
        if not cfg or not group_allowed(cfg, (meta or {}).get('chat_id')):
            return
        _nho_neu_khong_goi(self.bot_id, cfg, meta, '')

    def _spawn(self, coro) -> None:
        asyncio.get_running_loop().create_task(coro)

    def prepare(self, text: str, meta: Optional[TurnMeta], owner_typing: bool = False):
        cfg = bot_glue.speaking(chatbot_store.get_bot(self.bot_id), meta)
        if not cfg or not _rp_is_group(meta):
            return None
        if not group_allowed(cfg, (meta or {}).get('chat_id')):
            return None
        config = chatbot_reply_policy.normalize_config(cfg.get('reply_policy'))
        mode = (
            config['mode'] if cfg.get('reply_when') == 'auto' else 'off'
        )  # the judge only exists in auto
        profile = _rp_profile(cfg, meta, with_role=mode != 'off')
        event = _rp_event(cfg, profile, text, meta, owner_typing)
        address = chatbot_reply_policy.detect_address(event, profile)
        if address.level == 'certain' and meta.get('reaction'):
            # The bot's name inside a reaction's quoted message is not a call; weigh it like any message.
            address = chatbot_reply_policy.AddressResult(
                'possible', [*address.evidence, 'reaction']
            )
        if address.level == 'certain':
            meta['mentioned'] = True
            event.mentioned = True
        result = {'mode': mode, 'level': address.level, 'action': 'legacy'}
        if mode == 'off':
            return result
        store = chatbot_reply_policy_store
        meta['_rp_observed'] = True
        try:
            said = chatbot_reply_policy.Message(
                event.ts, event.sender_id, event.sender_name, False, event.text
            )
            chatbot_reply_policy.push_message(self.bot_id, event.chat_id, said)
            chatbot_reply_policy.observe(event, profile, store, event.ts)
            if profile.learning_enabled and event.sender_id in profile.trainer_ids:
                self._spawn(
                    chatbot_reply_policy.maybe_teach(
                        event,
                        profile,
                        address.level,
                        store,
                        chatbot_reply_policy.ask_fn(),
                        add_alias=lambda alias: _rp_add_alias(self.bot_id, alias),
                    )
                )
            _rp_schedule_profile(cfg)
            if address.level == 'certain':
                chatbot_reply_policy.log_called(store, event, profile, address, mode)
                result['action'] = 'answer'
                return result
            screen = chatbot_reply_policy.pre_screen(event, profile, store, event.ts)
            result['pre'] = screen
            if mode == 'shadow':
                if screen['candidate'] and self._shadow_inflight < self._SHADOW_MAX:
                    self._shadow_inflight += 1
                    self._spawn(self._shadow(cfg, event, profile))
                return result
            if screen['candidate']:
                result['action'] = 'answer'
            else:
                chatbot_reply_policy.log_silent(store, event, profile, screen, 'on')
                result['action'] = 'drop'
        except Exception as e:  # noqa: BLE001 - a broken judge falls back to the old rules, never eats a message
            print(f'[reply_policy {self.bot_id}] {type(e).__name__}: {e}', file=sys.stderr)
            result['action'] = 'legacy'
        return result

    async def _shadow(self, cfg: BotRecord, ev, profile) -> None:
        """Shadow mode: the judge decides in parallel and only LOGS; the bot's behaviour is untouched."""
        try:
            await chatbot_reply_policy.decide(
                ev,
                profile,
                store=chatbot_reply_policy_store,
                ask=chatbot_reply_policy.ask_fn(),
                doc_search=lambda query: search_for_judge(self.bot_id, cfg, query, ev.chat_id),
                commit=False,
                mode='shadow',
            )
        except Exception as e:  # noqa: BLE001
            print(
                f'[reply_policy {self.bot_id}] chạy thử lỗi: {type(e).__name__}: {e}',
                file=sys.stderr,
            )
        finally:
            self._shadow_inflight = max(self._shadow_inflight - 1, 0)

    def staff_wrote(self, ev: Dict[str, Any]) -> bool:
        """A person typed in a chat with this account (owner on the phone, staff), given as an inbox event.

        A question to one person opens an open question to them, like the bot's own. True when one is open."""
        cfg = chatbot_store.get_bot(self.bot_id)
        event = ev or {}
        if not cfg or event.get('message_type') not in (None, '', 'text'):
            return False
        meta = {
            'chat_id': str(event.get('external_chat_id') or ''),
            'chat_type': str(event.get('chat_type') or 'private'),
        }
        person = staff_addressee(event.get('metadata')) if _rp_is_group(meta) else meta['chat_id']
        if not person:
            return False
        when = float(event.get('created_at') or 0) or None
        return note_open_question(
            cfg, meta, str(event.get('text') or ''), 'staff', person, now=when
        )

    def replied(self, meta: Optional[TurnMeta], text: str) -> None:
        """The bot just spoke in a group: remember it, to recognise the follow-up of the person answered."""
        cfg = bot_glue.speaking(chatbot_store.get_bot(self.bot_id), meta)
        if not cfg or cfg.get('reply_when') != 'auto':
            return
        turn = meta or {}
        chatbot_reply_policy.note_bot_reply(
            self.bot_id, str(turn.get('chat_id') or ''), str(turn.get('user_id') or ''), text
        )


def _nho_neu_khong_goi(bot_id: str, cfg: BotRecord, meta: Optional[TurnMeta], text: str) -> None:
    """A group message with a photo that did not call the bot: keep the photo (`nho_anh_khong_goi`)."""
    turn = meta or {}
    if not _rp_is_group(turn) or turn.get('mentioned') or turn.get('reply_to_bot'):
        return
    try:
        nho_anh_khong_goi(bot_id, turn, text, bot_glue.deps['brain_root'](cfg['brain']))
    except Exception as e:  # noqa: BLE001
        print(f'[chatbot {bot_id}] nhớ ảnh lỗi: {type(e).__name__}', file=sys.stderr)


# ---------------------------------------------------------------- documents of a bot
async def search_docs(bot_id: str, cfg: BotRecord, text: str, chat_id: str = '') -> dict:
    """Search the bot's documents for one question, off the event loop (every poller shares that loop).

    `chat_id` adds that chat's scoped documents (`chatbot_grounding.scoped_docs`); "" means shared ones only."""
    found = {'co': False, 'khoi': '', 'nguon': []}
    try:
        root = bot_glue.deps['brain_root'](cfg['brain'])
        linked = await asyncio.to_thread(_linked_docs, cfg)
        own = await asyncio.to_thread(bot_doc_files, cfg)
        found = await asyncio.to_thread(
            chatbot_grounding.thu_thap, root, text, 4, linked['docs'], chat_id, own
        )
        warnings = linked['warnings']
        if warnings:
            # Still answered; the bot card tells the owner why a linked file was skipped.
            found = {**found, 'canh_bao_link': ' · '.join(warnings)[:500]}
    except Exception as e:
        print(f'[chatbot {bot_id}] tra tài liệu lỗi: {e}', file=sys.stderr)
    return found


def bot_doc_files(cfg: BotRecord) -> tuple:
    """Files listed in the Documents section of the bot's Agent, relative to the bot's brain.

    A bot reads only these (plus linked Google files and the chat-scoped folder), never the rest of the brain
    with the owner's private notes. Reads the Agent file, so call it from a thread."""
    agent = (cfg or {}).get('agent') or {}
    reader = bot_glue.deps.get('read_agent')
    if not reader or not agent.get('slug') or not cfg.get('brain'):
        return ()
    agent_brain = agent.get('brain') or cfg.get('brain') or 'brain'
    try:
        agent_meta, _unused = reader(agent_brain, agent.get('slug'))
        root = Path(bot_glue.deps['brain_root'](cfg['brain'])).resolve()
        agent_root = Path(bot_glue.deps['brain_root'](agent_brain)).resolve()
    except Exception as e:  # noqa: BLE001 - reported elsewhere (prompt, bot card)
        print(f'[chatbot docs] đọc Agent lỗi: {type(e).__name__}: {e}', file=sys.stderr)
        return ()
    import agent_assets

    listed = agent_assets.doc(agent_meta or {}).get('files') or []
    relative = (agent_doc_rel(agent_root, root, str(item.get('path') or '')) for item in listed)
    return tuple(rel for rel in relative if rel and rel != '.')


def agent_doc_rel(agent_root: Path, root: Path, stored: Optional[str]) -> str:
    """Path of one Agent document inside the bot's brain `root`, relative to it, or "" when outside.

    The Documents drawer may store a path from the browse ceiling (a whole drive), e.g.
    "du an/brains/Brain Default/wiki/x.md". When the path does not resolve from the Agent's brain, the part after
    the brain folder's own name is tried, so the same file is found wherever the brain lives. Whatever matches
    must still lie inside `root`."""
    import unicodedata

    def fold(text: str) -> str:
        return unicodedata.normalize('NFC', text).casefold()

    def relative(path: Path) -> str:
        try:
            return path.resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            return ''

    cleaned = str(stored or '').strip().replace('\\', '/')
    straight = agent_root / cleaned
    first = relative(straight)
    if first and straight.exists():
        return first
    brain_name = fold(agent_root.name)
    pieces = [piece for piece in cleaned.split('/') if piece]
    if brain_name:
        for at in range(len(pieces) - 1):
            if fold(pieces[at]) != brain_name:
                continue
            candidate = agent_root.joinpath(*pieces[at + 1 :])
            hit = relative(candidate)
            if hit and candidate.exists():
                return hit
    return first


def bot_doc_files_by_id(bot_id: str, partner: str = '') -> tuple:
    """`bot_doc_files` for a bot id (turn_context `bot_id`), optionally speaking as `partner`."""
    if not bot_id:
        return ()
    try:
        import chatbot_store

        stored = chatbot_store._load().get('bots') or []
        cfg = next((item for item in stored if str(item.get('id')) == str(bot_id)), None)
    except Exception:  # noqa: BLE001
        cfg = None
    if not cfg:
        return ()
    if partner and chatbot_store._agent_slug_ok(partner):
        cfg = {**cfg, 'agent': {**(cfg.get('agent') or {}), 'slug': partner}}
    return bot_doc_files(cfg) if cfg else ()


def _no_links() -> dict:
    return {'docs': [], 'warnings': []}


def _linked_docs(cfg: BotRecord) -> dict:
    """Google Docs and Sheets linked from the bot's Agent, as extra searchable documents (`bot_linked_docs`).

    Reads the Agent and may fetch from Google: thread only."""
    agent = cfg.get('agent') or {}
    reader = bot_glue.deps.get('read_agent')
    if not reader or not agent.get('slug'):
        return _no_links()
    try:
        agent_meta, body = reader(
            agent.get('brain') or cfg.get('brain') or 'brain', agent.get('slug')
        )
    except Exception as e:  # noqa: BLE001
        print(f'[chatbot linked docs] đọc Agent lỗi: {type(e).__name__}: {e}', file=sys.stderr)
        return _no_links()
    links = bot_linked_docs.links_of_agent(agent_meta, body)
    return bot_linked_docs.collect(links) if links else _no_links()


async def search_for_judge(bot_id: str, cfg: BotRecord, text: str, chat_id: str = '') -> dict:
    """The judge's `doc_search`: `search_docs`, plus the table of contents when a "read documents" bot found
    no word match, since such a bot can open documents itself and other words are no reason for silence."""
    found = await search_docs(bot_id, cfg, text, chat_id)
    level = str(cfg.get('muc_quyen') or '').strip().lower()
    if found.get('co') or level != chatbot_doc_tools.MODE:
        return found
    try:
        root = bot_glue.deps['brain_root'](cfg['brain'])
        own = await asyncio.to_thread(bot_doc_files, cfg)
        contents = await asyncio.to_thread(
            chatbot_doc_tools.table_of_contents, root, chatbot_doc_tools.INDEX_MAX, chat_id, own
        )
    except Exception as e:
        print(f'[chatbot {bot_id}] dựng mục lục lỗi: {e}', file=sys.stderr)
        contents = ''
    return {**found, 'muc_luc': contents} if contents else found


# Random reply time (`chatbot_store.reply_delay_of`): a live bot waits a few random seconds so replies do not
# land the instant the customer writes. Hooks at module level; NAOTA_NO_REPLY_DELAY=1 (test suite) skips the wait.


# ---------------------------------------------------------------- owner asks the bot from the inbox
_MANUAL_BUSY: set = set()  # conversation ids with an inbox-requested turn running: no overlap


def _media_fields(meta: Optional[TurnMeta], conv: Conversation, last: dict, account: str) -> None:
    """Copy the last customer message's photo, voice or video onto a rebuilt meta."""
    kind = last.get('message_type')
    extra = last.get('metadata') or {}
    if kind == 'image':
        meta['co_anh'] = True
        meta['image_url'] = str(extra.get('image_url') or '')
    elif kind == 'audio' and extra.get('audio_url'):
        meta['audio_urls'] = [str(last['metadata']['audio_url'])]  # the bot hears it first
    elif kind == 'video' and extra.get('video_url'):
        meta['video_url'] = str(last['metadata']['video_url'])  # the bot looks at its frames
    elif conv.get('channel') == 'zalo_personal':
        # A quoted photo, as the live bot sees it (channels/zalo_personal.py `xu_ly`).
        try:
            import zalo_personal_channel

            quoted = zalo_personal_channel.anh_duoc_quote(
                account, meta['chat_id'], last.get('metadata') or {}
            )
        except Exception:  # noqa: BLE001 - an unresolved quote must not cost the draft
            quoted = ''
        if quoted:
            meta.update(co_anh=True, image_url=quoted, anh_quote=True)


def manual_meta(conv: Conversation, last: dict) -> dict:
    """Turn meta rebuilt from a stored conversation and its last customer message, shaped like a poller's.

    `mentioned` is True because the owner asked: the "should it speak" gate is skipped, the Agent's permissions
    and limits are not."""
    channel_key = str(conv.get('channel_account_id') or '')
    account = channel_key.partition(':')[2] if ':' in channel_key else channel_key
    channel = str(conv.get('channel') or '')
    in_group = conv.get('chat_type') == 'group'
    meta = dict(
        chat_id=str(conv.get('external_chat_id') or ''),
        chat_type='group' if in_group else 'private',
        chat_title=str(conv.get('title') or '') if in_group else '',
        user_id=str(last.get('sender_id') or ''),
        user_name=str(last.get('sender_name') or ''),
        username='',
        message_id=str(last.get('external_message_id') or ''),
        account_id=account,
        platform=channel,
        _kenh=channel,
        mentioned=True,
        ts=float(last.get('created_at') or time.time()),
    )
    if conv.get('channel') == 'messenger' and meta['chat_id'].startswith(('cmt:', 'igc:')):
        # A Page or Instagram comment thread: the answer is public under the comment.
        import messenger_bot

        meta['ghi_chu_dau'] = messenger_bot.comment_note(
            instagram=meta['chat_id'].startswith('igc:')
        )
    elif conv.get('channel') == 'threads':
        import threads_bot

        meta['ghi_chu_dau'] = threads_bot.comment_note()  # Threads only has public, short replies
    _media_fields(meta, conv, last, account)
    return meta


def _is_follow_up(msgs: Optional[list], last) -> bool:
    """Did the owner or the bot write after the customer's last message `last`? Then a draft continues the chat."""
    if not last:
        return False
    after = False
    for row in msgs or []:
        if row is last:
            after = True
            continue
        if (
            after
            and row.get('sender_type') in ('human', 'ai')
            and str(row.get('text') or '').strip()
        ):
            return True
    return False


def _manual_stage(line: Any) -> str:
    """Stage code for the inbox's "A.I. is writing" box from one engine progress line ("" to skip)."""
    head = str(line or '').lstrip()[:1]
    return {'✍': 'write', '⚙': 'tool'}.get(head, '') if head else ''


def _last_customer(msgs) -> Optional[dict]:
    return next((row for row in reversed(msgs or []) if row.get('sender_type') == 'customer'), None)


def _customer_text(last) -> str:
    """What the customer said in a stored message, with stand-ins for bare video and voice."""
    message = last or {}
    kind = message.get('message_type')
    if kind == 'image':
        return conversations.chu_thich_anh(last.get('text'))
    if kind == 'video':
        return VIDEO_TRON
    if kind == 'audio':
        return AUDIO_TRON
    return str(message.get('text') or '').strip()


def _manual_error(code: str, vi: str, en: str) -> dict:
    return {'ok': False, 'code': code, 'error': localefmt.chu(vi, en)}


async def manual_answer(
    conv: Conversation,
    msgs: Optional[list],
    draft: bool = False,
    instruction: str = '',
    progress=None,
    private: bool = False,
) -> dict:
    """Owner pressed "Reply for me" (`draft=False`) or "Suggest a reply" (`draft=True`) in the inbox.

    Runs the bot's own Agent on the chat's last customer message and sends NOTHING (the caller sends). The
    speak gate, the judge and the waiting time are skipped: it is the owner's own request. The customer message
    is not filed again, and a dropped draft is never remembered (`bot_glue.draft`).

    `instruction`: the owner's typed order; with it a draft is written even with no waiting customer message.
    `progress(code)` hears each stage ("docs", "image", "think", "tool", "write"); its failures are ignored.
    `private`: write the private message to a commenter, not a public answer.
    Returns `{'ok', 'text', 'silent', 'meta', 'code', 'error'}`."""

    async def stage(code: str) -> None:
        # Progress is a courtesy to the page: a failing callback must never sink the reply.
        if progress and code:
            with contextlib.suppress(Exception):
                await progress(code)

    async def engine_progress(line: str) -> None:
        await stage(_manual_stage(line))

    order = ' '.join(str(instruction or '').split())[:500]
    bot_id = str(conv.get('bot_id') or '')
    cfg = chatbot_store.get_bot(bot_id)
    if not cfg:
        return _manual_error(
            'no_bot', 'Bot của cuộc chat này không còn nữa', 'The bot of this chat no longer exists'
        )
    last = _last_customer(msgs)
    customer_said = _customer_text(last)
    follow_up = bool(draft and _is_follow_up(msgs, last))
    if not order and not follow_up and (not last or not customer_said):
        return _manual_error(
            'no_message', 'Chưa có tin khách để trả lời', 'No customer message to reply to yet'
        )
    conv_id = conv.get('id')
    if conv_id in _MANUAL_BUSY:
        return _manual_error(
            'busy',
            'Bot đang soạn cho cuộc chat này, chờ một chút',
            'The bot is already drafting for this chat, wait a moment',
        )
    meta = manual_meta(conv, last or {})
    recent: list = []
    if follow_up:
        # The last message was answered already, its picture or voice included: write what comes next.
        meta['message_id'] = customer_said = ''
        for field in ('co_anh', 'image_url', 'anh_quote', 'audio_urls', 'video_url'):
            meta.pop(field, None)
        recent = [
            str(row.get('text') or '').strip()
            for row in (msgs or [])[-4:]
            if row.get('sender_type') in ('customer', 'human', 'ai')
        ]
    if private and meta.get('ghi_chu_dau') and meta['chat_id'].startswith(('cmt:', 'igc:')):
        import messenger_bot

        meta['ghi_chu_dau'] = messenger_bot.private_reply_note(
            meta.get('user_name'), meta['chat_id'].startswith('igc:')
        )
    # Same level, colleague and "speak when" as the live bot in this chat.
    cfg = bot_glue.applied(cfg, meta)
    has_media = customer_said and any(meta.get(k) for k in ('co_anh', 'video_url', 'audio_urls'))

    async def steps(code: str) -> None:
        await stage('image' if code == 'docs' and has_media else code)

    _MANUAL_BUSY.add(conv_id)
    try:
        reply = await bot_glue.draft(
            bot_id,
            meta,
            customer_said,
            keep=not draft,
            bot=cfg,
            order=order,
            recent=recent,
            progress=engine_progress if progress else None,
            stage=steps,
        )
    except Exception as e:  # noqa: BLE001
        return {'ok': False, 'code': 'engine', 'error': f'{type(e).__name__}: {str(e)[:200]}'}
    finally:
        _MANUAL_BUSY.discard(conv_id)
    if reply.error:
        return {'ok': False, 'code': 'engine', 'error': reply.error[:300]}
    if not reply.text:
        return {'ok': True, 'silent': True, 'text': '', 'meta': meta}
    # The same AI disclosure as a live reply. A draft does not count as "told": the owner may drop it.
    bot_glue.finish(cfg, meta, reply, not draft, customer_said)
    return {'ok': True, 'silent': False, 'text': reply.text, 'meta': meta}


# ---------------------------------------------------------------- learning from confirmed replies
# A reply the owner sent from a draft with an order, or a draft the owner rewrote, goes into one knowledge
# file per Agent, attached to the Agent's Documents (the only documents a bot reads). The next customer asking
# the same gets the confirmed answer, and the owner can edit or delete it like any document. The draft box has a
# "Bot học câu này" tick the owner clears for something about one customer only.
LEARN_DIR = 'tri-thuc-chatbot'
LEARN_MAX_ENTRIES = 300  # newest kept: searched every turn, so it must not grow without end
LEARN_FIELD_MAX = 1500
_LEARN_LOCK = __import__('threading').Lock()
_LEARN_HEAD = '\n'.join((
    '---',
    'type: chatbot-knowledge',
    'agent: {slug}',
    '---',
    '# Câu trả lời chủ đã xác nhận',
    '',
    'Naota tự ghi vào đây mỗi lần chủ gửi cho khách một câu trả lời mà chủ ra lệnh hoặc tự sửa ở Hộp thư. Mục '
    'mới nhất ở trên',
    'cùng. Hai mục nói khác nhau về cùng một chuyện thì mục mới hơn là đúng. Tên khách trong câu đã gửi chỉ là '
    'của người đó,',
    'không dùng cho người khác. Chủ sửa hay xoá mục nào cũng được.',
    '',
))
_ENTRY_SPLIT = re.compile(r'(?m)^(?=## )')


def _learn_line(text: Optional[str]) -> str:
    """One entry field on one line, so a multi-line reply cannot start its own heading or list."""
    return ' '.join(str(text or '').split())[:LEARN_FIELD_MAX]


def _learn_slug(slug: Optional[str]) -> str:
    cleaned = re.sub(r'[^a-z0-9-]+', '-', str(slug or '').lower()).strip('-')
    return cleaned[:80] or 'agent'


def should_learn(sent: str, instruction: str = '', draft: str = '') -> bool:
    """Something a person decided is in this sent reply: an owner order, or the owner's rewrite of a draft."""
    if _learn_line(instruction):
        return True
    drafted = _learn_line(draft)
    return bool(drafted) and drafted != _learn_line(sent)


def _learn_entry(asked: str, order: str, sent: str) -> str:
    title = (order or asked or sent)[:80]
    lines = [f"## {time.strftime('%Y-%m-%d')} · {title}"]
    if asked:
        lines.append(f'- Khách hỏi: {asked}')
    if order:
        lines.append(f'- Chủ xác nhận: {order}')
    lines.append(f'- Câu đã gửi khách: {sent}')
    return '\n'.join(lines) + '\n'


def _write_learned(path: Path, entry: str, order: str, slug: str) -> None:
    """Put `entry` on top of the knowledge file (one entry per repeated order, capped), atomically."""
    with _LEARN_LOCK:
        current = path.read_text(encoding='utf-8') if path.is_file() else ''
        pieces = _ENTRY_SPLIT.split(current)
        kept = [piece.rstrip() + '\n' for piece in pieces[1:] if piece.strip()]
        if order:
            marker = f'- Chủ xác nhận: {order}\n'
            kept = [piece for piece in kept if marker not in piece]
        kept = [entry, *kept[: LEARN_MAX_ENTRIES - 1]]
        head = (
            pieces[0]
            if pieces and pieces[0].strip()
            else _LEARN_HEAD.format(slug=_learn_slug(slug))
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        staging = path.with_name(path.name + '.tmp')
        staging.write_text(head.rstrip() + '\n\n' + '\n'.join(kept), encoding='utf-8')
        staging.replace(path)


def learn_from_owner(
    conv: Conversation, msgs: Optional[list], sent: str, instruction: str = '', draft: str = ''
) -> dict:
    """Write the reply the owner just sent into the Agent's knowledge file and attach it to the Agent.

    Returns `{'learned', 'path', 'reason'}`. Touches files, so call it from a thread. Never raises: the message
    already went out, learning is extra."""
    result = {'learned': False, 'path': '', 'reason': ''}
    if not should_learn(sent, instruction, draft):
        return {**result, 'reason': 'nothing_new'}
    cfg = chatbot_store.get_bot(str((conv or {}).get('bot_id') or ''))
    if cfg:
        # The lesson belongs to the partner caring for this chat.
        cfg = bot_glue.of_conversation(cfg, conv)
    agent = (cfg or {}).get('agent') or {}
    resolve = bot_glue.deps.get('brain_root')
    if not cfg or not agent.get('slug') or not resolve:
        return {**result, 'reason': 'no_agent'}
    brain = agent.get('brain') or cfg.get('brain') or 'brain'
    try:
        root = Path(resolve(brain)).resolve()
        if root != Path(resolve(cfg.get('brain') or brain)).resolve():
            return {**result, 'reason': 'other_brain'}  # a bot cannot read outside its own brain
    except Exception:  # noqa: BLE001
        return {**result, 'reason': 'no_agent'}
    last = _last_customer(msgs) or {}
    if last.get('message_type') == 'image':
        asked = conversations.chu_thich_anh(last.get('text'))
    else:
        asked = str(last.get('text') or '')
    asked, order, said = _learn_line(asked), _learn_line(instruction), _learn_line(sent)
    rel = f"{LEARN_DIR}/{_learn_slug(agent.get('slug'))}.md"
    try:
        _write_learned(root / rel, _learn_entry(asked, order, said), order, agent.get('slug'))
    except OSError as e:
        print(f'[chatbot learn] ghi tri thức lỗi: {type(e).__name__}: {e}', file=sys.stderr)
        return {**result, 'reason': 'write_failed'}
    attach = bot_glue.deps.get('agent_add_doc')
    if attach:
        try:
            attach(
                brain,
                agent.get('slug'),
                rel,
                localefmt.chu('Câu trả lời chủ đã xác nhận', 'Replies the owner confirmed'),
            )
        except Exception as e:  # noqa: BLE001 - written; the owner can still attach it by hand
            print(
                f'[chatbot learn] gắn tài liệu vào Agent lỗi: {type(e).__name__}: {e}',
                file=sys.stderr,
            )
            return {**result, 'path': rel, 'reason': 'attach_failed'}
    # The bot answers from the new note on its next turn, so the cached grounding goes.
    with contextlib.suppress(Exception):
        chatbot_grounding.xoa_cache()
    return {'learned': True, 'path': rel, 'reason': ''}


def manual_done(
    conv: Conversation, msgs: Optional[list], text: str, meta: Optional[TurnMeta]
) -> dict:
    """After an inbox-requested reply WAS SENT: file it as the bot's, tell the judge (for follow-ups), and when
    the judge had chosen silence on that very message, label it "wrongly silent" (the owner just showed it
    should have spoken). Returns `{'taught': bool}`."""
    bot_id = str(conv.get('bot_id') or '')
    result = {'taught': False}
    cfg = chatbot_store.get_bot(bot_id)
    if not cfg:
        return result
    # Seen as the partner, and with the reply rule, the message was written under.
    cfg = bot_glue.of_conversation(cfg, conv)
    bot_glue.write_bot(cfg, meta, text)
    note_open_question(cfg, meta, text)
    try:
        if cfg.get('reply_when') != 'auto':
            return result
        PolicyHooks(bot_id).replied(meta, text)
        decision = chatbot_reply_policy_store.last_decision(bot_id, meta['chat_id'])
        asked_at = float((_last_customer(msgs) or {}).get('created_at') or 0)
        wrongly_silent = (
            decision
            and decision.get('verdict') == 'silent'
            and decision.get('label') is None
            and decision.get('candidate')
            and float(decision.get('ts') or 0) >= asked_at - 60
        )
        if wrongly_silent:
            profile = _rp_profile(cfg, with_role=False)
            labelled = chatbot_reply_policy.owner_label(
                chatbot_reply_policy_store, profile, int(decision['id']), 'down'
            )
            result['taught'] = bool(labelled)
    except Exception as e:  # noqa: BLE001 - teaching never costs the sent reply
        print(
            f'[reply_policy {bot_id}] gắn nhãn sau khi nhờ bot trả lời lỗi: {type(e).__name__}: {e}',
            file=sys.stderr,
        )
    return result


# ---------------------------------------------------------------- ask the staff, then tell the customer


def _send_account(channel: str, account_id: str) -> dict:
    """The sending account in the shape a channel's `gui` takes (as the inbox sends)."""
    account = {'id': str(account_id), 'channel': str(channel)}
    spec = channels.spec(channel)
    if not spec or spec.kind != 'bot':
        return account
    stored = channel_accounts.get_account(account_id) or {}
    account['label'] = stored.get('label')
    account['external_id'] = stored.get('external_id')
    account['token'] = channel_accounts.get_token(account_id)
    return account


async def send_to_chat(
    channel: str,
    account_id: str,
    chat_id: str,
    chat_type: str,
    text: str,
    mention: Optional[dict] = None,
) -> tuple:
    """Send one text into a chat through the channel's normal transport; returns (ok, error).

    On personal Zalo the text is noted as our own echo first, or the read loop would take it for the owner
    typing and the bot would step aside. `mention` tags one person in a Zalo group."""
    body = str(text or '').strip()
    if not body:
        return False, localefmt.chu('tin rỗng', 'empty message')
    options = {}
    if channel == 'zalo_personal':
        try:
            import zalo_personal_channel as zc

            zc.ghi_da_gui(str(account_id), str(chat_id), body)
        except Exception:  # noqa: BLE001 - worst case one duplicate inbox line
            pass
        if mention and chat_type == 'group' and mention.get('uid'):
            options['mention'] = {
                'uid': str(mention['uid']),
                'name': str(mention.get('name') or ''),
            }
    kind = 'group' if chat_type == 'group' else 'private'
    try:
        return await channels.gui(
            channel, _send_account(channel, account_id), str(chat_id), body, kind, **options
        )
    except Exception as e:  # noqa: BLE001
        return False, f'{type(e).__name__}: {e}'


def staff_request_failed(cfg: BotRecord, req: dict, error: str) -> bool:
    """Ring the owner: a question for the staff could not be sent, or their answer could not be relayed."""
    request = req or {}
    who = str(request.get('customer_name') or request.get('customer_chat_id') or '')
    question = ' '.join(str(request.get('question') or '').split())[:300]
    answer = ' '.join(str(request.get('answer') or '').split())[:500]
    problem = str(error)[:200]
    vi = f'Hỏi người phụ trách hỏng: {problem}\nKhách hỏi: {question}'
    en = f'Asking the staff contact failed: {problem}\nCustomer asked: {question}'
    if answer:
        vi += f'\nNgười phụ trách trả lời: {answer}'
        en += f'\nStaff answered: {answer}'
    where = {
        'chat_id': str(request.get('customer_chat_id') or ''),
        'account_id': str(request.get('account_id') or ''),
        '_kenh': str(request.get('channel') or ''),
        'user_name': who,
    }
    return bot_glue.ring_soon(cfg or {}, where, localefmt.chu(vi, en))


async def relay_staff_answer(req: dict) -> dict:
    """`_relay_staff_answer`, marking in the request how far it got (`staff_requests.resume_unfinished`)."""
    request_id = int((req or {}).get('id') or 0)
    staff_requests._RELAYING.add(request_id)
    try:
        result = await _relay_staff_answer(req)
        staff_requests.set_relay(request_id, staff_requests.RELAY_DONE)
        return result
    finally:
        staff_requests._RELAYING.discard(request_id)


async def _relay_staff_answer(req: dict) -> dict:
    """Pass the staff's answer to a claimed request on to the customer, in the bot's own voice.

    A bot turn runs in the customer's chat with the answer as context (`_staff_answer`); the reply goes out via
    the channel's transport and into the inbox. A chat taken over or set to drafts gets a draft instead, and so
    does a reply quoting a price nobody gave (bot_money.py). The AI disclosure applies as on a live reply. Any
    failure rings the owner with the staff answer. Returns `{'ok', 'sent', 'draft', 'error'}`."""
    result = {'ok': False, 'sent': False, 'draft': False, 'error': ''}
    bot_id = str((req or {}).get('bot_id') or '')
    cfg = chatbot_store.get_bot(bot_id)
    if not cfg:
        return {**result, 'error': 'no_bot'}
    meta = dict(
        chat_id=str(req.get('customer_chat_id') or ''),
        chat_type=req.get('customer_chat_type') or 'private',
        user_id=str(req.get('customer_user_id') or ''),
        user_name=str(req.get('customer_name') or ''),
        username='',
        message_id=str(req.get('customer_message_id') or ''),
        account_id=str(req.get('account_id') or ''),
        _kenh=str(req.get('channel') or ''),
        mentioned=True,
        staff_relay=True,
    )

    def fail(code: str) -> dict:
        staff_requests.note_error(req.get('id') or 0, code)
        staff_request_failed(cfg, req, code)
        return {**result, 'error': code}

    cfg = bot_glue.applied(cfg, meta)
    account, channel = bot_glue.account_and_channel(cfg, meta)
    chat = meta['chat_id']
    try:
        reply = await bot_glue.draft(
            bot_id,
            meta,
            '',
            keep=True,
            bot=cfg,
            staff_answer=str(req.get('answer') or ''),
            asked=str(req.get('question') or ''),
        )
    except Exception as e:  # noqa: BLE001
        return fail(f'{type(e).__name__}: {str(e)[:200]}')
    if reply.error:
        return fail(reply.error[:300])
    if not reply.text:
        return fail(localefmt.chu('bot không viết câu trả lời', 'the bot wrote no reply'))
    conversation = conversations.conversation_id_of(channel, account, chat)
    drafting = reply.doubtful or conversations.che_do(channel, account, chat) in ('human', 'draft')
    bare = reply.text
    outgoing = bot_glue.finish(cfg, meta, reply, not drafting)
    entry = {
        'chat_id': chat,
        'chat_type': meta['chat_type'],
        'user_name': meta['user_name'],
        'hoi': f"(#{req.get('code')}) {str(req.get('answer') or '')[:500]}",
        'dap': reply.text,
        'muc_quyen': cfg.get('muc_quyen') or 'suggest',
    }
    bot_glue.ledger.record(bot_id, **entry)
    if drafting:
        if conversation:
            conversations.save_draft(
                conversation, reply.text, conversations.last_customer_message_id(conversation)
            )
        if reply.doubtful:
            words = bot_glue.engine.held_words(meta['user_name'] or chat, reply)
            bot_glue.ring_soon(cfg, meta, words)
        return {**result, 'ok': True, 'draft': True}
    tag = {'uid': meta['user_id'], 'name': meta['user_name']}
    staff_requests.set_relay(req.get('id') or 0, staff_requests.RELAY_SENDING)
    ok, error = await send_to_chat(channel, account, chat, meta['chat_type'], outgoing, mention=tag)
    if not ok:
        if reply.text != bare:  # the notice never arrived, so this customer was not told
            ai_disclosure.forget(chatbot_store.STATE_DIR, channel, account, chat)
        return fail(str(error or 'send failed')[:300])
    bot_glue.write_bot(cfg, meta, reply.text)
    return {**result, 'ok': True, 'sent': True}


# ---------------------------------------------------------------- "Try bot": a fake message, nothing sent, no trace
TRY_CHAT_ID = 'naota-try'
TRY_USER_ID = 'naota-try-user'
TRY_MAX_CHARS = 2000
_TRY_BUSY: set = set()  # bots with a try running: no overlapping clicks


class _ReadOnlyPolicyStore:
    """Judge store for a try: reads pass through, writes do nothing, anything unknown fails loudly.

    `decide()` always writes a decision row, even with `commit=False`, and a try row would skew the learning
    and self-review counts. Failing closed beats writing by mistake."""

    _READ = (
        'get_',
        'list_',
        'last_',
        'candidate_',
        'tokens_of',
        'open_',
        'recent_',
        'stats',
        'db_path',
    )
    _WRITE = (
        'log_',
        'add_',
        'close_',
        'tick_',
        'adjust_',
        'delete_',
        'set_',
        'amend_',
        'forget',
        'update_',
        'note_',
        'record_',
        'save_',
        'clear_',
    )

    def __init__(self, real: Any) -> None:
        self._real = real

    def __getattr__(self, name: str) -> Any:
        if name.startswith(self._READ):
            return getattr(self._real, name)
        if not name.startswith(self._WRITE):
            raise AttributeError(f'try store: {name} is neither a known read nor a known write')
        return lambda *args, **kwargs: 0


def try_notes(cfg: BotRecord, meta: Optional[TurnMeta], st: dict) -> list:
    """Notes about the REAL channel the owner needs next to a try result.

    Today only Telegram privacy mode: the try always reaches the bot inside Naota, while a real group hides
    untagged messages on Telegram's side."""
    state = st or {}
    on_telegram = any(
        isinstance(acc, dict) and acc.get('channel') == 'telegram'
        for acc in cfg.get('accounts') or []
    )
    hidden = (
        on_telegram
        and _rp_is_group(meta)
        and not (meta or {}).get('reply_to_bot')
        and state.get('da_hoi_telegram')
        and not state.get('doc_moi_tin_nhom')
    )
    return ['telegram_privacy'] if hidden else []


def _try_config(source: dict, in_group: bool) -> tuple:
    """A deep copy of the bot set up for a try, plus the notes explaining what was assumed."""
    import copy

    cfg = copy.deepcopy(source)
    notes = []
    level = cfg.get('muc_quyen')
    if level in chatbot_store.MUC_NANG:
        notes.append('readonly_tools')
    # "Read documents" stays: its tools only read, and lowering it would try a different bot.
    if level != chatbot_doc_tools.MODE:
        cfg['muc_quyen'] = 'suggest'
    audience = scope_of(cfg)
    if in_group and audience != 'all' and not chat_in(TRY_CHAT_ID, cfg.get('groups')):
        cfg['groups'] = [*(cfg.get('groups') or []), TRY_CHAT_ID]
        notes.append('group_assumed_allowed')
    if not in_group and audience == 'chon':
        cfg['people'] = [*(cfg.get('people') or []), TRY_CHAT_ID]
        notes.append('person_assumed_allowed')
    return cfg, notes


async def try_message(
    bot_id: str, text: str, chat_type: str = 'private', mentioned: bool = False, user_name: str = ''
) -> dict:
    """The "Try bot" button: a fake message through the same three steps as a real one (who may be answered,
    the judge in self-judge mode, the Agent's answer); returns whether the bot WOULD speak, why, and what.

    Nothing goes out, by construction: no channel, inbox or bot log writes; the judge runs on a read-only store
    and spends no rate limit; the Agent runs read-only (documents level kept, its tools only read); the session
    runs like a draft and is rolled back. An unallowed group or person is assumed allowed (noted), since
    approval has its own queue and the owner wants to test content and judge.

    Returns `{'ok', 'would_reply', 'stage', 'code', 'reason', 'score', 'threshold', 'text', 'sources', 'notes',
    'error'}`, `stage` being gate | judge | auto_gate | agent_silent | answered."""
    original = chatbot_store.get_bot(bot_id)
    if not original:
        return {'ok': False, 'code': 'no_bot', 'error': chatbot_store.LOI_KHONG_CO_BOT}
    text = str(text or '').strip()[:TRY_MAX_CHARS]
    if not text:
        return {
            'ok': False,
            'code': 'no_message',
            'error': localefmt.chu('Gõ một tin để thử', 'Type a message to try'),
        }
    if bot_id in _TRY_BUSY:
        busy = localefmt.chu(
            'Đang thử một tin khác, chờ chút', 'Another try is running, wait a moment'
        )
        return {'ok': False, 'code': 'busy', 'error': busy}
    in_group = str(chat_type or '') == 'group'
    cfg, notes = _try_config(original, in_group)
    account, channel = bot_glue.account_and_channel(cfg, {})
    meta = dict(
        chat_id=TRY_CHAT_ID,
        chat_type='group' if in_group else 'private',
        chat_title=localefmt.chu('Nhóm thử', 'Test group') if in_group else '',
        user_id=TRY_USER_ID,
        user_name=str(user_name or '').strip()[:60] or localefmt.chu('Khách thử', 'Test user'),
        username='',
        message_id='',
        account_id='' if account == cfg.get('id') else account,
        platform=channel,
        _kenh=channel,
        mentioned=bool(mentioned),
        ts=time.time(),
    )
    meta = _rp_named_meta(cfg, text, meta)
    notes += try_notes(cfg, meta, bot_glue.runner.status(bot_id))
    out = dict(
        ok=True,
        would_reply=False,
        stage='',
        code='',
        reason='',
        score=None,
        threshold=None,
        text='',
        sources=[],
        notes=notes,
    )
    blocked = bot_glue.gate.why_silent(cfg, meta, text)
    if blocked:
        out.update(stage='gate', code=blocked, reason=_try_reason(blocked))
        return out

    _TRY_BUSY.add(bot_id)
    try:
        found = None
        if chatbot_tu_dong.can_danh_gia(cfg, meta):
            if chatbot_reply_policy.normalize_config(cfg.get('reply_policy'))['mode'] == 'on':
                profile = _rp_profile(cfg, meta)
                event = _rp_event(cfg, profile, text, meta)
                decision = await chatbot_reply_policy.decide(
                    event,
                    profile,
                    store=_ReadOnlyPolicyStore(chatbot_reply_policy_store),
                    ask=chatbot_reply_policy.ask_fn(),
                    doc_search=lambda query: search_for_judge(bot_id, cfg, query),
                    commit=False,
                    mode='shadow',
                )
                # Only a reason the judge wrote is for people; gate codes carry English technical reasons that
                # the page translates from the code.
                judged = decision.verdict == 'reply' or decision.silence_code in (
                    'judge_silent',
                    'below_threshold',
                )
                out.update(
                    score=decision.score,
                    threshold=decision.threshold,
                    reason=str(decision.reason or '') if judged else '',
                )
                if decision.verdict != 'reply':
                    out.update(stage='judge', code=decision.silence_code or 'judge_silent')
                    return out
                found = decision.doc or None
            else:
                if not chatbot_tu_dong.nhin_nhu_cau_hoi(text)[0]:
                    out.update(
                        stage='auto_gate',
                        code='khong_giong_cau_hoi',
                        reason=_try_reason('khong_giong_cau_hoi'),
                    )
                    return out
                found = await search_docs(bot_id, cfg, text)
                if not found.get('co'):
                    out.update(
                        stage='auto_gate',
                        code='khong_co_tai_lieu',
                        reason=_try_reason('khong_co_tai_lieu'),
                    )
                    return out
        reply = await bot_glue.draft(
            bot_id,
            meta,
            text,
            bot=cfg,
            trial=True,
            uncalled=chatbot_tu_dong.can_danh_gia(cfg, meta),
            docs=found,
        )
    except Exception as e:  # noqa: BLE001
        return {
            'ok': False,
            'code': 'engine',
            'error': f'{type(e).__name__}: {str(e)[:200]}',
            'notes': notes,
        }
    finally:
        _TRY_BUSY.discard(bot_id)
    out['sources'] = reply.sources[:8]
    if reply.error:
        return {'ok': False, 'code': 'engine', 'notes': notes, 'error': reply.error[:300]}
    if reply.kind == 'owner' or (reply.need is not None and not reply.text):
        # A live turn would send nothing and leave the message to the owner.
        left = reply.note or reply.need or localefmt.chu(
            'Agent để chủ trả lời tin này.', 'The Agent left this message to you.'
        )
        out.update(stage='agent_escalated', code='agent_escalated', escalate=True, reason=left)
    elif not reply.text:
        chose = localefmt.chu(
            'Agent đọc tin và chọn không trả lời.', 'The Agent read it and chose not to reply.'
        )
        out.update(stage='agent_silent', code='agent_silent', reason=chose)
    else:
        out.update(stage='answered', would_reply=True, text=reply.text)
        if reply.need is not None:  # the customer is answered and the owner is told
            out.update(escalate=True, reason=reply.need)
    return out


_TRY_REASONS = {
    'khong_goi_ten': (
        'Bot chỉ trả lời trong nhóm khi được gọi tên hoặc tag, tin này không gọi bot.',
        'In groups the bot only replies when named or tagged, and this message does not.',
    ),
    'nhom_chua_bat': ('Nhóm này chưa được cho phép.', 'This group is not allowed yet.'),
    'nguoi_chua_chon': ('Người này chưa được chọn.', 'This person is not selected yet.'),
    'chat_tat': ('Bạn đã tắt A.I. ở cuộc chat này.', 'You switched the AI off in this chat.'),
    'ngoai_gio_truc': (
        'Đang ngoài giờ trực của bot. Tin thật lúc này không được trả lời, chỉ vào Hộp thư.',
        "Outside the bot's active hours. A real message now gets no reply and only goes to the inbox.",
    ),
    'khong_giong_cau_hoi': (
        'Tin này không giống một câu hỏi hay lời nhờ giúp, nên bot không tự chen vào.',
        'This does not look like a question or a request for help, so the bot does not step in.',
    ),
}


def _try_reason(code: Optional[str]) -> str:
    """Readable reason for a try's gate code, translated per request rather than at import."""
    pair = _TRY_REASONS.get(code)
    return localefmt.chu(*pair) if pair else chatbot_tu_dong.ly_do_de_doc(code)
