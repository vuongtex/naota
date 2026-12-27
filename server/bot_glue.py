"""Joins the customer bot parts (bot_turn, bot_gate, bot_runner, bot_bells...) to the rest of NAOTA.

Every part takes plain functions; this file is where those functions meet the stores, the
channels, the group judge and the engines. main.py hands over its own callbacks once with
`wire()`. Everything is looked up when it is called, so a swapped module or function counts.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import agent_rules
import ai_disclosure
import bot_always_answers
import bot_images
import bot_marks
import bot_private_reply
import bot_reaction
import bot_rules
import bot_trouble
import bot_staff
import channel_accounts
import channels
import chat_files
import chatbot_grounding
import chatbot_reply_policy
import chatbot_reply_policy_store
import chatbot_runtime
import chatbot_store
import chatbot_tu_dong
import config
import conversations
import customer_avatar
import customer_profile
import delivery_ledger
import lang_registry
import limit_glue
import localefmt
import message_split
import order_receipt
import plugins_host
import send_receipt
import signin_loss
import staff_requests
import stock_check
from bot_bells import Bells, may_leave_to_owner
from bot_figures import FIGURES
from bot_gate import Gate
from bot_ledger import TurnLog
from bot_memory import ChatMemory
from bot_profile import Place, agent_slug, chosen_colleague, for_chat, place_of
from bot_prompt import PromptBuilder
from bot_runner import Runner
from bot_text import attempt_now
from bot_turn import TurnEngine
from bot_waiting import WaitingList

# Where the owner's own prompt goes inside a full-access bot's prompt. Only the engine knows the
# language and session that prompt is built for (bot_tool_turns.answer_engine puts it in).
FULL_PROMPT_SPOT = '[[NAOTA_MANUAL]]'
BELL_WAIT_S = 2.0  # the customer waits for the bell at most this long; the bell itself goes on
_PLAN_SIGNIN_MAX = 400
_PICTURE_COUNT = re.compile(r'\n?\[(?:kèm \d+ ảnh|with \d+ pictures)\]\Z')
_PLACEHOLDER = re.compile(r'^(?:https?://\S+|\[[^\]\n]*\])$')
_EMBED = re.compile(r'!\[[^\]\n]*\]\(([^)\n]+)\)')
_ENGINE_SLOTS = ('cli', 'codex', 'grok', 'antigravity', 'or')

# Callbacks of main.py, see wire().
deps: dict = {}
# What the turn running in this task is about: draft, options, bot, channel, chat, reply, notice.
_turn: contextvars.ContextVar = contextvars.ContextVar('naota_bot_turn', default=None)
_tasks: set = set()
_spare_sessions: dict = {}  # chat memory while main.py handed over no session store (tests)


def wire(
    *,
    answer,
    brain_root,
    read_agent,
    session=None,
    session_undo=None,
    notify=None,
    transcribe=None,
    read_agent_memory=None,
    admin_tokens=None,
    describe=None,
    agent_add_doc=None,
):
    """Receive main.py's callbacks. Required: the one-turn core, the brain root resolver, the Agent reader.

    Optional ones, and what is lost without them:
    - `session(key) -> dict`: the live chat session of a bot chat, where its memory is kept.
    - `session_undo(key, keep)`: forget that memory (a customer's data was deleted).
    - `notify(text, channel=link)`: Naota's bell.
    - `transcribe(bytes, file name) -> awaitable dict`: hearing a customer's voice and video.
    - `read_agent_memory(brain, slug) -> str`: the Agent memory file, read only for the owner's rules.
    - `admin_tokens() -> {channel: token}`: keys of the owner's own channels, never shared with a bot.
    - `describe(paths, caption, chat_id) -> awaitable (text, who, why)`: another brain reads a staff photo.
    - `agent_add_doc(brain, slug, rel_path, name)`: attach the learned replies to the Agent's Documents."""
    deps.update(
        answer=answer,
        brain_root=brain_root,
        read_agent=read_agent,
        session=session,
        session_undo=session_undo,
        notify=notify,
        transcribe=transcribe,
        read_agent_memory=read_agent_memory,
        admin_tokens=admin_tokens,
        describe=describe,
        agent_add_doc=agent_add_doc,
    )
    with contextlib.suppress(Exception):
        engine.parts.redo_limit = _zalo().MAX_BO_DO


def _pick(vi, en):
    return localefmt.chu(vi, en)


def get_bot(bot_id):
    return chatbot_store.get_bot(str(bot_id or ''))


def at_once(coro):
    """Run a part's coroutine that never really waits, from plain code."""
    try:
        coro.send(None)
    except StopIteration as done:
        return done.value
    coro.close()
    raise RuntimeError('this call waits, await it instead')


def _keep(task):
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


def later(coro) -> bool:
    """Run a coroutine beside the caller. False when there is no loop to run it in."""
    try:
        _keep(asyncio.get_running_loop().create_task(coro))
    except RuntimeError:
        coro.close()
        return False
    return True


# ---------------------------------------------------------------- which chat, whose Agent
def located(meta) -> dict:
    """`meta` that names its channel: a stored account knows it even when the bot no longer lists it."""
    turn = dict(meta or {})
    account = str(turn.get('account_id') or '')
    if account and not turn.get('_kenh'):
        channel = (channel_accounts.get_account(account) or {}).get('channel')
        if channel:
            turn['_kenh'] = channel
    return turn


def where(bot, meta) -> Place:
    return place_of(bot or {}, located(meta), chatbot_store.KENH_DEFAULT)


def account_and_channel(bot, meta) -> tuple:
    place = where(bot, meta)
    return place.account, place.channel


def _agent_file(agent) -> tuple:
    """(header, body) of an Agent given as {brain, slug}."""
    agent = agent if isinstance(agent, dict) else {}
    reader = deps.get('read_agent')
    if not reader or not agent.get('slug'):
        return {}, ''
    head, body = reader(agent.get('brain') or 'brain', agent['slug'])
    return head or {}, str(body or '')


def read_agent(agent) -> dict:
    head, body = _agent_file(agent)
    return {'name': head.get('name'), 'role': head.get('role'), 'body': body}


def _agent_exists(agent) -> bool:
    if not chatbot_store._agent_slug_ok(agent_slug(agent)):
        return False
    head, body = _agent_file(agent)
    return bool(head or body.strip())


def _choices(place, _meta=None) -> dict:
    """What the owner picked in the inbox for this one chat."""
    if not place.chat:
        return {}
    picked = {'agent': conversations.chat_partner_of_chat(*place.key)}
    if not place.private:
        picked['speak_when'] = conversations.chat_reply_when_of_chat(*place.key)
    return picked


def _record(bot):
    """The bot record with the marks older parts read: `_bot_agent` is the bot's own Agent while a colleague
    speaks, `_partner_name` that colleague's name."""
    if bot and bot.get('_colleague') and '_bot_agent' not in bot:
        name = (attempt_now('colleague name', read_agent, bot['_colleague']) or {}).get('name')
        own, slug = bot.get('_own_agent'), agent_slug(bot['_colleague'])
        bot = {**bot, '_bot_agent': own, '_partner_name': str(name or slug)}
    return bot


def applied(bot, meta):
    """The record as this chat sees it: access level, colleague and "when to speak"."""
    return _record(gate.applied(bot, located(meta))) if bot else bot


def speaking(bot, meta):
    """The record with only this group's own "when to speak"; everything else stays the bot's."""
    if not bot:
        return bot
    place = where(bot, meta)
    choice = {} if place.private else (attempt_now('chat choices', _choices, place) or {})
    picked = for_chat(bot, located(meta), {'speak_when': choice.get('speak_when')})
    return {**bot, 'reply_when': picked['reply_when']}


def of_conversation(bot, conv):
    """`applied` from an inbox conversation row already read (the access level stays the bot's)."""
    if not bot:
        return bot
    meta = {'chat_type': 'group' if (conv or {}).get('chat_type') == 'group' else 'private'}
    choices = {
        'agent': conversations.chat_partner(conv),
        'speak_when': conversations.chat_reply_when(conv),
    }
    return _record(for_chat(bot, meta, choices, None, _agent_exists))


def colleague_slug(bot, conv) -> str:
    """Slug of the colleague picked for this conversation, "" when the bot's own Agent looks after it."""
    return agent_slug(chosen_colleague(bot, conversations.chat_partner(conv)) or {})


def _exception(bot, place):
    """Only for the very account the message came to: the same person elsewhere gets no more than others."""
    account = place.meta.get('account_id')
    turn = {'chat_type': 'private', 'chat_id': place.chat, 'account_id': account}
    return chatbot_store.ngoai_le_cua(bot, turn)


def _on_duty(bot, now):
    if isinstance(now, (int, float)):
        live = abs(now - time.time()) < 60
        now = None if live else datetime.fromtimestamp(now, timezone.utc)
    return chatbot_store.trong_gio_truc((bot or {}).get('gio_truc'), now)


def _brain_dir(bot):
    return deps['brain_root']((bot or {}).get('brain') or 'brain')


# ---------------------------------------------------------------- inbox
def _metadata(row) -> dict:
    data = row.get('metadata')
    if data is None and row.get('metadata_json'):
        with contextlib.suppress(ValueError, TypeError):
            data = json.loads(row['metadata_json'])
    return data if isinstance(data, dict) else {}


def _media(row):
    """False for words only, "placeholder" when the text only stands in for a picture or a sound."""
    kind, text = str(row.get('message_type') or 'text'), str(row.get('text') or '').strip()
    if kind == 'text':
        return False
    if kind == 'image':
        return True if conversations.chu_thich_anh(text) else 'placeholder'
    return 'placeholder' if not text or _PLACEHOLDER.match(text) else True


def _shape(row) -> dict:
    return {
        'id': row.get('id'),
        'seq': row.get('seq'),
        'sender_type': row.get('sender_type'),
        'sender_name': row.get('sender_name'),
        'text': row.get('text'),
        'message_id': row.get('external_message_id'),
        'metadata': _metadata(row),
        'media': _media(row),
        'kind': str(row.get('message_type') or 'text'),
    }


def _recent(channel, account, chat, limit):
    rows, newest = conversations.history_window(channel, account, chat, limit)
    return [_shape(row) for row in rows], newest


def _after(channel, account, chat, row_id):
    rows = conversations.messages_after(channel, account, chat, int(row_id or 0))
    return [_shape(row) for row in rows]


def _raw_sends(sends) -> list:
    return [entry.get('_raw') or entry for entry in sends or ()][: send_receipt.MAX_PER_TURN]


def _write_row(row) -> int:
    """One inbox row from a bot part; returns the new row's id, 0 for a message already stored."""
    metadata = dict(row.get('metadata') or {})
    if metadata.get('sends'):
        metadata['sends'] = _raw_sends(metadata['sends'])
    kind = row.get('kind')
    if not kind and row['sender_type'] == 'customer':
        kind = conversations.loai_tin_tu_chu(row['text'])
    event = dict(
        channel=row['channel'],
        account_id=row['account_id'],
        account_name=(get_bot(row['bot_id']) or {}).get('name') or '',
        bot_id=row['bot_id'],
        external_chat_id=row['chat_id'],
        chat_type=row.get('chat_type') or 'private',
        chat_title=row.get('chat_title') or '',
        sender_type=row['sender_type'],
        sender_id=row.get('sender_id') or '',
        sender_name=row.get('sender_name') or '',
        sender_avatar=row.get('avatar') or '',
        message_type=kind or 'text',
        text=row['text'],
        external_message_id=row.get('message_id') or '',
        metadata=metadata,
        conversation_metadata=row.get('conversation_metadata') or {},
        created_at=row.get('sent_at'),
    )
    stored = conversations.ghi_su_kien(event) or {}
    return 0 if stored.get('trung') else int(stored.get('message_id') or 0)


def _conversation(place):
    return conversations.conversation_id_of(*place.key)


def _attach_sends(place, sends):
    conversation = _conversation(place)
    row = conversations.last_customer_message_id(conversation) if conversation else 0
    if row:
        conversations.set_message_meta(row, {'sends': _raw_sends(sends)})


def _set_draft(place, text, _message_id):
    conversation = _conversation(place)
    if conversation:
        newest = conversations.last_customer_message_id(conversation)
        conversations.save_draft(conversation, text, newest)


def write_customer(bot, meta, text) -> int:
    """File a customer's message in the inbox. Never raises."""
    return at_once(engine.write_customer(bot or {}, located(meta), text))


def write_bot(bot, meta, text, files=()) -> int:
    """File something the bot said. Never raises; returns the row id, 0 when nothing was filed."""
    return at_once(engine.write_bot(bot or {}, where(bot, meta), text, files))


# ---------------------------------------------------------------- bells
async def _notify(text, link):
    notify = deps.get('notify')
    if not notify:
        return False
    outcome = notify(text, channel=link) if link else notify(text)
    if not asyncio.iscoroutine(outcome):
        return outcome
    task = _keep(asyncio.get_running_loop().create_task(outcome))
    done, _pending = await asyncio.wait({task}, timeout=BELL_WAIT_S)
    return task.result() if done else True


def _last_rows(conversation):
    rows = conversations.tin_nhan(int(conversation), limit=30)
    return [
        {
            'sender_type': row.get('sender_type'),
            'ts': row.get('created_at'),
            'metadata': _metadata(row),
        }
        for row in rows
    ]


def ring_soon(bot, meta, reason) -> bool:
    """Ring the owner about one chat from code that cannot wait. True when a bell is there to take it."""
    if not deps.get('notify'):
        return False
    return later(bells.ring(bot or {}, where(bot, meta), reason))


# ---------------------------------------------------------------- what a turn asks for
def _here() -> dict:
    return _turn.get() or {}


def _rule_on(bot, code):
    here = _turn.get()
    if here is not None:
        here['bot'] = bot  # the words below are written for this very bot
    return bot_rules.is_on(bot, code)


def _channel_can(channel, what):
    if what == 'images':
        return bot_images.channel_sends_files(channel)
    if what == 'reactions':
        return channel in bot_reaction.CHANNELS
    return message_split.Route(str(channel or ''), str(_here().get('chat') or ''), True).splits


def _words(name):
    if name == 'split_messages':
        return message_split.Route(str(_here().get('channel') or ''), '', True).ai_note()
    if name == 'ai_disclosure':
        return ai_disclosure.prompt_addendum(_here().get('bot') or {})
    fixed = {
        'honest_delivery': send_receipt.PROMPT_RULE,
        'send_images': bot_images.PROMPT_HINT,
        'reactions': bot_reaction.PROMPT_HINT,
    }
    return fixed.get(name, '')


def _clean(text) -> str:
    """Customer words without invisible characters, hidden NAOTA blocks and the marks NAOTA itself reads."""
    rows = bot_marks.drop_hidden(chatbot_reply_policy.strip_hidden(text)).split('\n')
    return '\n'.join(chatbot_reply_policy._defuse(row).rstrip() for row in rows)


def _agent_memory(agent) -> str:
    reader, slug = deps.get('read_agent_memory'), agent_slug(agent)
    return reader(agent.get('brain') or 'brain', slug) or '' if reader and slug else ''


def _owner_rules(memory) -> list:
    bullets = agent_rules.split_section(memory, agent_rules.OWNER_RULES_HEADER)[1]
    return [re.sub(r'^\s*[-*•]\s+', '', line) for line in bullets]


def _customer_rules(agent) -> list:
    fetch, slug = deps.get('customer_rules'), agent_slug(agent)
    return list(fetch(agent.get('brain') or 'brain', slug) or []) if fetch and slug else []


async def _address_hint(bot, place, meta):
    picture = str(meta.get('user_avatar') or '')
    hint = await customer_avatar.hint_for_turn(*place.key, picture, Path(_brain_dir(bot)))
    return customer_avatar.prompt_block(str(hint)) if hint else ''


class _Prompts(PromptBuilder):
    """A try of a message nobody addressed to the bot is briefed like the real one."""

    def compose(self, bot, place, **more):
        if _here().get('uncalled'):
            more['called'] = False
        return super().compose(bot, place, **more)


def _docs(found) -> dict:
    found = dict(found or {})
    note = found.get('canh_bao_link')
    found.update(links=bot_images.links_in(found.get('khoi') or ''), notes=[note] if note else [])
    return found


def _scope(place):
    """Whose documents this turn may open: this chat's, or the list an outside system gave."""
    return chatbot_grounding.scope_of({**place.meta, 'chat_id': place.chat})


async def _find_docs(bot, text, _scopes, place):
    return _docs(await chatbot_runtime.search_docs(place.bot_id, bot, text, _scope(place)))


async def _see_hear(bot, text, meta):
    """Pictures, voice, video and files of this message, as words and pictures for the AI."""
    turn = dict(meta or {})
    if not _here().get('draft'):
        turn = chatbot_runtime.gan_anh_cho(str(bot.get('id') or ''), turn, text)
    looked = {key: value for key, value in bot.items() if key != '_anh_loi'}
    words, images = await chatbot_runtime.anh_cho_bot(text, turn, looked)
    why = looked.get('_anh_loi')
    seen = words if words != text else ''
    if images and not seen:  # the inbox row may be plain words: remember that a picture came along
        seen = memory.remembered(text, len(images))
    return {'text': words, 'images': images, 'notes': [why] if why else [], 'remember': seen}


async def _plugin_lines(payload):
    if payload['chat_type'] != 'private':
        payload = {**payload, 'chat_type': 'group'}  # Telegram also says "supergroup"
    return await plugins_host.chatbot_turn_context(payload['vault_root'], payload)


def _time_line(_meta):
    import context_compiler

    return context_compiler.dong_ho_ngan()


def session_key(bot_id, chat) -> str:
    return f'bot:{bot_id}:{chat}'


def _session(key) -> dict:
    keep = deps.get('session')
    return keep(key) if keep else _spare_sessions.setdefault(key, {})


def _memory_store(bot, place, draft):
    """The live session of this chat. A draft gets a stand-in without the engine's running thread."""
    key = session_key(place.bot_id, place.chat)
    live = _session(key)
    if not draft:
        return live
    copy = {k: v for k, v in live.items() if k not in _ENGINE_SLOTS}
    return {**copy, 'cli': None, 'codex': None, 'or': None, 'sent': set(), 'key': key + ':draft'}


async def _call_ai(request, progress):
    """One engine turn. The prompt and the whole question were written by the bot parts."""
    place, here = request['place'], _here()
    bot = dict(_record(request['bot']))
    bot.update(_request=request, _session=request['memory'])
    kept = _PICTURE_COUNT.sub('', request['remember']) or request['question']
    options = here.get('options') or {}
    out = await deps['answer'](
        kept, dict(request['meta']), progress, channel=place.channel, bot=bot, **options
    )
    seen = request['memory'].pop('photo_words', '')
    if seen and place.private:
        memory.heard(request['memory'], seen)  # what another brain saw in the picture
    if isinstance(out, dict):
        here['reply'] = str(out.get('text') or '')
        if engine_notice(here['reply']):
            return here['reply']  # a plan or sign-in notice dressed as an answer is a failed turn
    return out


def _bare(text) -> str:
    """The reply as the customer would read it, to compare with what tools already sent."""
    for take in (bot_private_reply.pick, bot_reaction.pick, bot_marks.take_need_human):
        text = take(text)[0]
    return _EMBED.sub('', message_split.as_block(text)).strip()


def _take_sends(bot, place, since):
    """Sends of this turn: to other chats as their receipts say, and what already reached this very chat."""
    if _here().get('draft'):
        return []
    elsewhere = dict(chat_id='', channel='', account_id='')
    receipts = send_receipt.take(place.bot_id, place.chat, since)
    sends = [dict(raw, _raw=raw, ok=raw.get('status') == 'sent', **elsewhere) for raw in receipts]
    reply = str(_here().get('reply') or '')
    said = _bare(reply)
    root = Path(_brain_dir(bot))
    embedded = [str(root / target) for target in _EMBED.findall(reply)]
    already, left = delivery_ledger.trim_reply(place.chat, since, said, embedded)
    if not said and not embedded:
        said = delivery_ledger.words_sent(place.chat, since)
        already = bool(said)
    files = [path for path in embedded if path not in left]
    if already or files:
        sends.append(
            dict(
                channel=place.channel,
                account_id=place.account,
                chat_id=place.chat,
                ok=True,
                text=said if already else '',
                files=files,
                since=since,
            )
        )
    return sends


def _not_sent_yet(text, files, here):
    already, left = delivery_ledger.trim_reply(here[0]['chat_id'], here[0]['since'], text, files)
    return ('' if already else text), left


def _take_orders(_bot, place, since):
    return [] if _here().get('draft') else order_receipt.take(place.bot_id, place.chat, since)


async def _save_orders(place, orders):
    conversation = _conversation(place)
    if conversation:
        await asyncio.to_thread(customer_profile.add_orders, conversation, list(orders))


def _is_plan_notice(text) -> bool:
    if attempt_now('plan notice', lambda: limit_glue.is_only_notice(text)):
        return True
    short = len(text) <= _PLAN_SIGNIN_MAX
    return short and bool(attempt_now('sign-in notice', lambda: signin_loss.is_signin_answer(text)))


def engine_notice(text) -> str:
    """The text itself when it is an engine or plan notice rather than something the bot says, else ""."""
    text = str(text or '').strip()
    found = _is_plan_notice(text) or attempt_now('notice', bot_marks.is_machine_notice, text)
    return text if text and found else ''


def _disclose(bot, place, question, text, reached):
    shown = ai_disclosure.apply(
        text,
        bot,
        question,
        *place.key,
        state_dir=config.STATE_DIR,
        delivered=reached,
        pick_lang=lambda table, code: lang_registry.chon_ban_dich(code, table),
    )
    here = _turn.get()
    if here is not None and shown != text and shown.endswith(text):
        here['notice'] = shown[: -len(text)]
    return shown


def _notice_apart(text) -> str:
    """On a channel that splits, the "I am an AI" words are a message of their own."""
    here = _here()
    notice, bot = here.get('notice'), here.get('bot') or {}
    splits = _channel_can(here.get('channel'), 'split') and bot_rules.is_on(bot, 'split_messages')
    if not notice or not splits or not text.startswith(notice):
        return text
    return f'{notice.rstrip()}\n{message_split.MARK}\n{text[len(notice):]}'


def _server_folders(bot) -> list:
    folders = [Path(__file__).resolve().parent.parent, Path(config.STATE_DIR), Path.home()]
    with contextlib.suppress(Exception):
        folders.append(Path(_brain_dir(bot)))
    out = []
    for folder in folders:
        with contextlib.suppress(OSError, RuntimeError):
            out += [str(folder), str(folder.resolve())]
    return list(dict.fromkeys(out))


def _choose_images(text, who):
    place = who['place']
    args = (text, _brain_dir(who['bot']), place.chat, who['links'], who['question'], _scope(place))
    return bot_images.pick(*args)


def _zalo():
    import zalo_personal_channel

    return zalo_personal_channel


# ---------------------------------------------------------------- the group judge
def _judge_on(bot):
    policy = chatbot_reply_policy.normalize_config((bot or {}).get('reply_policy'))
    return policy['mode'] == 'on'


def _judge_event(bot, text, meta):
    profile = chatbot_runtime._rp_profile(bot, meta)
    event = chatbot_runtime._rp_event(bot, profile, text, meta)
    if not (meta or {}).get('_rp_observed'):
        chatbot_reply_policy.observe(event, profile, chatbot_reply_policy_store, event.ts)
    return profile, event


async def _judge(bot, text, meta):
    record = _record(bot)
    bot_id = str(record.get('id') or '')
    chatbot_runtime._rp_schedule_profile(record)  # channels without PolicyHooks keep it fresh here
    profile, event = _judge_event(record, text, meta)
    scope = chatbot_grounding.scope_of(meta)
    decision = await chatbot_reply_policy.decide(
        event,
        profile,
        store=chatbot_reply_policy_store,
        ask=chatbot_reply_policy.ask_fn(),
        doc_search=lambda query: chatbot_runtime.search_for_judge(bot_id, record, query, scope),
    )
    return {
        'speak': decision.verdict == 'reply',
        'reaction': decision.reaction or '',
        'docs': _docs(decision.doc) if decision.doc else None,
        'decision': decision,
    }


def _judge_skipped(bot, text, meta, code):
    if _judge_on(bot):
        profile, event = _judge_event(_record(bot), text, meta)
        chatbot_reply_policy.log_rail(chatbot_reply_policy_store, event, profile, code)


def _judge_said(bot, place, text, _asks):
    chatbot_runtime.note_open_question(bot, {**place.meta, '_kenh': place.channel}, text)


# ---------------------------------------------------------------- staff messages from the channel's app
async def _read_staff_file(path, _kind, words):
    return await chat_files.read_file(path, deps.get('describe'), '', caption=words)


def _staff_yielded(bot, message, last_customer):
    meta = {
        'chat_id': str(message.get('chat_id') or ''),
        'chat_type': 'private',
        'account_id': str(message.get('account_id') or ''),
        '_kenh': str(message.get('platform') or ''),
    }
    sent_at = float(message.get('ts') or time.time())
    chatbot_runtime.note_staff_message(bot, meta, sent_at, last_customer)


# ---------------------------------------------------------------- lifecycle
def _connector(channel):
    module = channels.module(channel)
    return getattr(module, 'Transport', None) if module else None


def _accounts(bot):
    return [
        {'account_id': account['id'], 'channel': account.get('channel') or '', 'token': token}
        for account, token in chatbot_store.tokens(bot['id'])
    ]


def _admin_tokens() -> dict:
    lookup = deps.get('admin_tokens')
    try:
        return dict(lookup() or {}) if lookup else {}
    except Exception as exc:  # noqa: BLE001 - a settings error must not stop every bot
        print(f'[chatbot admin token] {type(exc).__name__}: {exc}', file=sys.stderr)
        return {}


def release_admin_token(channel) -> list:
    """The owner's own bot of `channel` just started: customer bots let go of its key."""
    return runner.release_key(str(_admin_tokens().get(str(channel or '')) or ''))


# ---------------------------------------------------------------- the parts, built once
ledger = TurnLog(config.STATE_DIR, exists=lambda bot_id: get_bot(bot_id) is not None)
bells = Bells(
    notify=_notify,
    find_conversation=lambda *key: conversations.conversation_id_of(*key),
    recent=_last_rows,
    trouble=lambda text: bot_trouble.kind(text),
    exists=lambda bot_id: get_bot(bot_id) is not None,
    pick=_pick,
)
staff = bot_staff.StaffInbox(
    get_bot=get_bot,
    write=lambda row: _write_row(row) > 0,
    read_file=_read_staff_file,
    last_customer_ts=lambda *key: conversations.last_customer_message_at(*key),
    yielded=_staff_yielded,
    pick=_pick,
)
gate = Gate(
    WaitingList(time.time),
    get_bot=get_bot,
    exception_for=_exception,
    chat_choices=_choices,
    agent_exists=_agent_exists,
    chat_off=lambda bot, place: chatbot_store._in_list(bot.get('blocked'), place.chat),
    chat_mode=lambda place: conversations.che_do(*place.key),
    tagged=lambda bot, meta: chatbot_store.skips_by_label(bot, (meta or {}).get('zalo_labels')),
    on_duty=_on_duty,
    name_called=lambda bot, text, meta: bool(
        chatbot_runtime._rp_named_meta(bot, text, meta).get('mentioned')
    ),
    write_customer=write_customer,
    write_bot=write_bot,
    save_groups=lambda bot_id, ids: chatbot_store.update_bot(bot_id, {'groups': ids}),
    staff_reply=lambda bot, text, meta: staff_requests.on_staff_message(bot, text, meta) is not None,
    saw_picture=lambda bot, text, meta: chatbot_runtime._nho_neu_khong_goi(
        str(bot.get('id') or ''), bot, meta, text
    ),
    bell_customer=bells.customer_asks,
    record_staff=staff.record,
    pick=_pick,
)
prompts = _Prompts(
    read_agent=read_agent,
    read_memory=_agent_memory,
    split_rules=_owner_rules,
    customer_rules=_customer_rules,
    chat_rules=lambda *key: conversations.taught_rules_of_chat(*key),
    rule_on=_rule_on,
    channel_can=_channel_can,
    clean=_clean,
    profile=lambda *key: conversations.profile_of_chat(*key),
    ad=lambda *key: conversations.ad_of_chat(*key),
    address_hint=_address_hint,
    words=_words,
    full_prompt=lambda bot: FULL_PROMPT_SPOT,
    level_name=lambda level: chatbot_store.MUC_NHAN.get(level, level),
    pick=_pick,
)
memory = ChatMemory(recent=_recent, after=_after, clean=_clean, pick=_pick)
runner = Runner(gate)


def _holding_line(bot, place, count):
    if may_leave_to_owner(bot, place.meta):
        return ''  # the owner asked for silence
    return bot_always_answers.holding_line(bot, place.channel, place.chat, note=count)


def _sold_out(bot, place, text, since):
    rows = stock_check.take(place.bot_id, place.chat, since)
    return stock_check.sold_out_claims(text, rows) if rows and stock_check.on(bot) else []


engine = TurnEngine(
    gate=gate,
    prompts=prompts,
    memory=memory,
    bells=bells,
    ledger=ledger,
    figures=FIGURES,
    call_ai=_call_ai,
    write_row=_write_row,
    attach_sends=_attach_sends,
    set_draft=_set_draft,
    staff_busy=lambda bot, place: chatbot_runtime.staff_yielding(
        bot, {**place.meta, '_kenh': place.channel}
    ),
    owner_typed_after=lambda place, since: _zalo().owner_typed_after(place.account, place.chat, since),
    newer_text=lambda place, seq: _zalo().co_tin_moi(place.account, place.chat, int(seq)),
    redo_limit=3,
    ceiling=lambda channel: str(
        getattr(channels.module(channel), 'PERMISSION_CEILING', '') or ''
    ) or None,
    judge_on=_judge_on,
    judge=_judge,
    judge_said=_judge_said,
    judge_skipped=_judge_skipped,
    judge_undo=lambda verdict, place, code: chatbot_runtime._rp_retract(verdict.get('decision'), code),
    looks_like_question=lambda text: chatbot_tu_dong.nhin_nhu_cau_hoi(text)[0],
    find_docs=_find_docs,
    see_hear=_see_hear,
    plugin_lines=_plugin_lines,
    read_agent=read_agent,
    memory_store=_memory_store,
    time_line=_time_line,
    brain_dir=_brain_dir,
    take_sends=_take_sends,
    take_orders=_take_orders,
    save_orders=_save_orders,
    split_text=lambda text: message_split._parts(text),
    split_mark=message_split.MARK,
    is_plan_notice=_is_plan_notice,
    take_private=bot_private_reply.pick,
    take_reaction=bot_reaction.pick,
    choose_images=_choose_images,
    not_sent_yet=_not_sent_yet,
    disclose=_disclose,
    server_folders=_server_folders,
    customer_words=bot_always_answers.for_customer,
    holding_line=_holding_line,
    sold_out=_sold_out,
    emoji_of=bot_reaction.emoji_of,
    reason_words=lambda code: chatbot_tu_dong.ly_do_de_doc(code),
    delay_range=lambda bot, place: chatbot_store.reply_delay_of(bot, place.channel),
    note_answer=runner.note_answer,
    pick=_pick,
)
# ---------------------------------------------------------------- turns
def _begin(bot, meta, **more) -> tuple:
    """(meta that names its channel, token): the context of the turn that starts now."""
    meta = located(meta)
    channel = meta.setdefault('_kenh', where(bot, meta).channel)
    here = {'chat': str(meta.get('chat_id') or ''), 'channel': channel, 'bot': bot, **more}
    return meta, _turn.set(here)


async def answer_live(bot_id, text, meta, progress=None, alive=None) -> dict:
    """A customer's message, from a running connector. Returns what the channel sends."""
    meta, token = _begin(get_bot(bot_id), meta)
    try:
        result = await engine.answer(bot_id, text, meta, progress, alive)
        if result.get('text'):
            result['text'] = _notice_apart(result['text'])
        return result
    finally:
        _turn.reset(token)


async def draft(bot_id, meta, text, *, keep=False, uncalled=False, **more):
    """A reply for the owner, a try, or a colleague's answer (`TurnEngine.draft`). Nothing is sent or filed.

    keep: the turn may stay in the bot's own list of past chats (a reply that is about to be sent)."""
    options = {}
    if not keep:
        sid = _session(session_key(bot_id, (meta or {}).get('chat_id'))).get('sid')
        options = {'phien_kho': str(sid or ''), 'ghi_kho': False}
    bot = more.get('bot') or get_bot(bot_id)
    meta, token = _begin(bot, meta, draft=True, uncalled=uncalled, options=options)
    try:
        return await engine.draft(bot_id, meta, text, **more)
    finally:
        _turn.reset(token)


def finish(bot, meta, reply, reached, question='') -> str:
    """Add the AI disclosure; returns the text to send (split marks where the channel splits)."""
    meta, token = _begin(bot, meta)
    try:
        bot_id = str((bot or {}).get('id') or '')
        engine.finish(bot_id, meta, reply, reached, question, bot=bot)
        return _notice_apart(reply.channel_text)
    finally:
        _turn.reset(token)


def shorten_history(history) -> None:
    """Keep the running memory of a group within the bot's limits, in place."""
    said = [(m.get('role'), str(m.get('content') or '')) for m in history]
    history[:] = memory._legal([turn for turn in said if turn[0] in ('user', 'assistant')])


runner.wire(
    get_bot=get_bot,
    all_bots=lambda: chatbot_store.list_bots(),
    accounts=_accounts,
    connector=_connector,
    channel_name=lambda channel: channels.nhan(channel),
    owner_tokens=lambda: list(_admin_tokens().values()),
    brain_dir=_brain_dir,
    answer=answer_live,
    quiet_wait=lambda bot, meta: chatbot_store.quiet_wait_of(bot, meta),
    zalo_policy=lambda bot_id, account: chatbot_runtime.PolicyHooks(bot_id),
    resume_staff=lambda bot_id: staff_requests.resume_unfinished(bot_id),
    forgotten=[bells.forget, engine.forget],
    pick=_pick,
)
