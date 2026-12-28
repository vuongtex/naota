"""Chat sessions of the owner channels outside the dashboard (Telegram first, also Zalo, the CLI,
dedicated bots and voice jobs), plus the small judgements a channel turn needs.

A session is a plain dict per chat key, kept in `SESSIONS` for as long as the process runs:

    "cli", "codex", "grok", "antigravity"   engine objects that keep a native thread
    "or"     message history of the API engines
    "last"   the latest question (for /retry)
    "sent"   paths already sent with /telegram/send-file this turn
    "brain"  the brain picked with /brain, None for the default one
    "key"    the session's own key: a chat id, or "bot:<id>:<chat>" for a dedicated bot

Two small maps survive a restart, both in the server state folder: chat key to brain name, and
chat key to stored conversation id. Without the second one every update cut Telegram chats off
from their transcript, and the next turn started an empty conversation that knew nothing of the
names and habits taught before.

The turn shell itself (`_tg_answer`), conversation rotation (`_tg_conv_sid`) and the brain
switch stay in main.py, where tests read their text. main.py imports the names below back under
the old `_tg_*` names, and lends what this module needs through `TelegramCoreDeps`, each field a
wrapper resolved in main at call time so tests that patch `main.<name>` still reach this code.
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, NamedTuple

import aux_engine
import chatbot_runtime
import compaction
import config as cfgmod
import customer_traces
import delivery_ledger
import engine
import fast_mode
import limit_learner
import sessions
import signin_loss


class TelegramCoreDeps(NamedTuple):
    """What main.py lends this module."""

    telegram_bot: Callable[[], Any]
    thread_engines: Callable[[], tuple]
    brains_dir: Callable[[], Any]
    loop_config: Callable[[], dict]
    atomic_write: Callable[[Any, str], Any]
    api_stream: Callable[..., Any]
    note_api_limit: Callable[..., Any]
    note_pin_limit: Callable[..., Any]
    signin_lost_text: Callable[..., Any]
    model_text: Callable[[str], Any]
    subscription_limit_event: Callable[[str, str], tuple]


_deps: TelegramCoreDeps = None


def wire(deps: TelegramCoreDeps) -> None:
    global _deps
    _deps = deps


def tool_trace_on(settings=None) -> bool:
    """True when the owner chat channels should list the tools a turn used under its answer. The
    switch starts off (see bot_gateway._trace_default) until the owner flips it."""
    current = cfgmod.read_settings() if settings is None else settings
    return (current.get("chat") or {}).get("tool_trace", False) is True


# ---- Sessions and the two maps that outlive a restart ------------------------------------------

SESSIONS = {}

# Brain NAMES rather than paths, so a map written by a local run still works inside Docker or
# after a brain folder moved; the path is rebuilt when the map is read.
BRAIN_MAP_PATH = cfgmod.STATE_DIR / 'tg_brain.json'
# `sess["sid"]` lives in memory only, so this file is what reconnects a chat to its stored
# conversation. Only the native threads of the CLI engines are truly lost on a restart; the
# transcript in SQLite is what rebuilds the context for every engine.
SID_MAP_PATH = cfgmod.STATE_DIR / 'tg_sid.json'


def _read_map(path) -> dict:
    """A JSON object of strings from `path`; {} if the file is absent, broken or holds no object."""
    try:
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(name): str(value) for name, value in data.items()}


def _write_map(path, data: dict, tag: str) -> None:
    """Replace one of the maps on disk in one go; a failure is only logged."""
    try:
        _deps.atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f'[{tag}] {type(exc).__name__}: {exc}', file=sys.stderr)


def load_sid_map() -> dict:
    return _read_map(SID_MAP_PATH)


SID_MAP = load_sid_map()


def save_sid_map() -> None:
    _write_map(SID_MAP_PATH, SID_MAP, 'tg sid map write')


def remember_sid(session, sid: str) -> None:
    """Note the conversation this chat is in, so a restart finds it again."""
    key = str(session.get('key') or '')
    if not key or not sid or SID_MAP.get(key) == sid:
        return
    SID_MAP[key] = sid
    save_sid_map()
    customer_traces.note_session(key, sid)


def forget_sid(session) -> None:
    """Cut the lasting link after /reset or a brain change. The transcript itself is kept; the
    chat just stops continuing it."""
    key = str(session.get('key') or '')
    if key and SID_MAP.pop(key, None) is not None:
        save_sid_map()


def detach_threads(sess, tru=None):
    """Drop the native thread of every engine object in this session, keeping the objects.

    `tru` names one engine label to leave alone: after another engine answered, the engine about
    to run keeps its thread. With no `tru` every thread goes, as /reset and a brain change need.
    The objects stay because their working folder and instructions are still right; on its next
    turn an engine seeds itself from the stored conversation again (the stored history rebuild
    below)."""
    for label, slot in _deps.thread_engines():
        runner = sess.get(slot)
        if runner is None or label == tru:
            continue
        try:
            # Claude Code offers a public call for this; the others just lose their id.
            if hasattr(runner, 'reset_session'):
                runner.reset_session()
            else:
                runner.session_id = None
        except Exception:
            sess[slot] = None


def load_brain_map() -> dict:
    return _read_map(BRAIN_MAP_PATH)


BRAIN_MAP = load_brain_map()


def save_brain_map() -> None:
    _write_map(BRAIN_MAP_PATH, BRAIN_MAP, 'tg brain map write')


# Where the owner talks to Naota besides the dashboard: the Admin channels page and the terminal.
# Those chats are listed in Naota Core's history on the Partners page, or in one agent's history
# when stored as `<channel>@<slug>`. "inbox" is the owner talking over one customer with a bot's
# agent from the Conversations page (inbox_agent_chat.py), stored as `inbox@<slug>`.
OWNER_TURN_CHANNELS = ('telegram', 'zalo', 'lark', 'discord', 'slack', 'whatsapp', 'cli', 'inbox')


def store_channel(channel, agent) -> str:
    """The channel label an owner turn is filed under in the store.

    With an agent answering it is `<channel>@<slug>`, which lists the chat under that agent on the
    Partners page. The turn itself keeps the bare channel: its reply route, the prompt's channel
    block and the hooks all need that one."""
    bare = str(channel or 'telegram')
    slug = str((agent or {}).get('slug') or '')
    if slug and '@' not in bare:
        return f'{bare}@{slug}'
    return bare


def agent_session_key(chat_id, agent) -> str:
    """The session key of one chat talking with one agent: `<chat>@<slug>`, or the chat alone.

    Every agent gets a session of its own (a shared one kept the first agent's prompt, see
    `_cli_turn`). Running it on a key that already ends in the suffix changes nothing, which
    matters because the CLI sends suffixed keys already."""
    key = str(chat_id or 'default')
    slug = str((agent or {}).get('slug') or '')
    if not slug or key.endswith('@' + slug):
        return key
    return f'{key}@{slug}'


def chat_session(chat_id):
    """The session dict of a chat key, made on first use. A missing key shares "default"."""
    key = str(chat_id or 'default')
    session = SESSIONS.get(key)
    if session is None:
        session = SESSIONS[key] = {
            'cli': None, 'codex': None, 'or': None, 'last': None,
            'sent': set(), 'brain': None,
            # The key itself rides along so the conversation lookup can use the lasting map
            # without every caller passing it.
            'key': key,
        }
    return session


def chat_brain(chat_id):
    """The brain a chat works in.

    In order: the live session's own pick, then the lasting map (a /brain choice from before a
    restart), then the default brain of Settings. The map holds brain names; a name whose folder
    is gone (deleted or renamed) is dropped and the default applies."""
    key = str(chat_id or 'default')
    picked = (SESSIONS.get(key) or {}).get('brain')
    if picked and os.path.isdir(picked):
        return picked
    name = BRAIN_MAP.get(key)
    if name:
        folder = str(Path(_deps.brains_dir()) / name)
        if os.path.isdir(folder):
            return folder
        BRAIN_MAP.pop(key, None)
        save_brain_map()
    return _deps.loop_config().get('brain', 'brain')


def chat_busy(chat) -> bool:
    """True while an answer for `chat` is still being produced (the bot's `_current` holds the
    running task of each chat)."""
    running = getattr(_deps.telegram_bot(), '_current', None)
    if not chat or not isinstance(running, dict):
        return False
    job = running.get(str(chat))
    return bool(job) and not job.done()


def compact_in_background(sess, prov, api_key, api_model):
    """Shrink a channel session's API history off the request path.

    Waiting for `compact_mem` inside the turn made long chats pay for one extra summarising model
    call before every answer. The dashboard compacts in the background
    (`compaction.maybe_compact`), and this is the same for channel chats. The summary is used only
    if the history is untouched by then; otherwise a turn that came in meanwhile would vanish, so
    the stale result is thrown away and the next turn tries again."""
    history = sess.get('or')
    if not history or sess.get('compacting'):
        return
    length_before = len(history)
    sess['compacting'] = True

    async def shrink():
        try:
            shorter = await compaction.compact_mem(
                list(history), prov, api_key, api_model, _deps.api_stream)
            unchanged = sess.get('or') is history and len(history) == length_before
            if unchanged:
                sess['or'] = shorter
        except Exception as exc:
            print(f'[compact_mem nền] {exc}', file=sys.stderr)
        finally:
            sess['compacting'] = False

    try:
        asyncio.create_task(fast_mode.normal(shrink()))
    except Exception as exc:
        sess['compacting'] = False
        print(f'[compact_mem nền] {exc}', file=sys.stderr)


# ---- Rebuilding a chat's context from the store --------------------------------------------------

# How many stored MESSAGES (not turns) come back when the context is rebuilt after a restart:
# around ten exchanges, enough for "that one" to mean something without bloating the first turn.
# Anything older travels in the conversation's compact summary. Dedicated bots have no summary and
# use the wider bot cap (bot_turn_parts.BOT_HISTORY_MAX_MESSAGES).
REPLAY_MAX_MESSAGES = 20


def is_turn_question(stored, text) -> bool:
    """Whether `stored`, the newest user message kept for the session, is what this turn asks.

    The engine can receive more than the stored words (a full access bot adds photo lines and the
    chat lines since its last reply, `chatbot_runtime.full_turn_catch_up`), so a stored text that
    sits inside the asked one counts as well."""
    kept, asked = str(stored or ''), str(text or '')
    if kept == asked:
        return True
    return bool(kept.strip()) and kept in asked


def stored_history(store, conv_sid, text):
    """Messages and compact summary of a channel chat as the store has them, for the first turn
    after a restart.

    Channel threads only live in memory (`sess["or"]` of the API engines, session ids of the CLI
    engines) and every restart, the Update button included, wipes them while SQLite still holds
    the whole conversation. Without this, forms of address and naming habits had to be taught
    again after each update. The web chat never had the problem: the browser keeps its session id
    and the dashboard reloads the transcript each turn.

    The question being answered right now is left out, since the shell stored it before calling
    the engine. It is recognised by content instead of always cutting the last row, because that
    store write may have failed and a blind cut would eat a real message."""
    if store is None or not conv_sid:
        return [], ''
    try:
        rows = store.get_messages(conv_sid)
    except Exception as exc:
        print(f'[telegram history reload] {type(exc).__name__}: {exc}', file=sys.stderr)
        return [], ''
    messages = []
    for row in rows:
        content = row.get('content')
        usable = row.get('role') in ('user', 'assistant') and isinstance(content, str)
        if usable and content.strip():
            messages.append({'role': row['role'], 'content': content})
    if messages and messages[-1]['role'] == 'user':
        if is_turn_question(messages[-1]['content'], text):
            messages.pop()
    summary = ''
    try:
        summary = (store.get_session(conv_sid) or {}).get('compact_summary') or ''
    except Exception:
        pass
    return messages, summary


# ---- Why a channel turn failed, and what to do about the card ----------------------------------

def quota_failure(out: str, prov: str, kind: str, api_key: str, mcfg, account: str = None) -> bool:
    """True when the route of a channel turn ran out of quota. The spent account is rested just
    as the web chat rests it, so the next hop and later turns avoid it."""
    hint = limit_learner.ENGINE_HINT_BY_PROVIDER.get(prov, '')
    text = out or ''
    sentence, limit = _deps.subscription_limit_event(text, hint) if hint else ('', None)
    if not sentence and aux_engine.cooldown_for(text) != aux_engine.COOLDOWN_QUOTA_S:
        return False
    if kind == 'api':
        _deps.note_api_limit(mcfg, prov, api_key, out)
    elif hint:
        spent_engine = getattr(limit, 'engine', '') or hint
        reset_epoch = float(getattr(limit, 'reset_epoch', 0) or 0)
        _deps.note_pin_limit(spent_engine, reset_epoch, account=account)
    return True


def overload_failure(out: str) -> bool:
    """True when the provider stayed overloaded through the engine's own retries. No account is
    rested for this: overload belongs to the provider and passes within minutes."""
    return isinstance(out, str) and engine._qua_tai({'content': out})


def unmask_signin_answer(out, prov: str, bot=None, acted: bool = False):
    """Return a plan CLI's sign-in failure that came back as an "answer" to the error string it is.

    This happened: a full access bot posted Claude Code's "Failed to authenticate ... Run claude
    auth login" into a customer group on Telegram, since the CLI prints that as its answer and the
    later checks only look for error strings. As a string it moves to the next route like any lost
    sign-in, a customer bot stays quiet and tells the owner, and it never gets stored as an answer.

    For customer bots the strict matcher (`signin_loss.is_signin_answer`) decides, because "please
    sign in again" may be a genuine reply there. A turn that ran a tool or sent files is left as
    is, since it did real work."""
    if not isinstance(out, dict) or acted or out.get('files'):
        return out
    reply = str(out.get('text') or '').strip()
    if not reply:
        return out
    if bot:
        failed = signin_loss.is_signin_answer(reply)
    else:
        failed = _deps.signin_lost_text(prov, reply, answer=True)
    return _deps.model_text('⚠ ' + reply) if failed else out


def signin_card(prov: str, kind: str, api_key) -> str:
    """The card a sign-in refusal belongs to. An API card with no usable key runs on the Claude
    Code branch of the turn engine, so its "Not logged in" is Claude Code's and must not be shown
    as an answer."""
    return 'anthropic-cli' if kind == 'api' and not api_key else prov


_ENGINE_SLOT_OF = {'openai-oauth': 'codex', 'grok-cli': 'grok', 'anthropic-cli': 'cli'}


def turn_account(sess, prov: str):
    """The plan account the last channel turn ran on, as its engine object recorded it
    (plan_accounts.use), or None."""
    runner = (sess or {}).get(_ENGINE_SLOT_OF.get(prov, ''))
    account = getattr(runner, 'account_id', None)
    return account if isinstance(account, str) and account else None


def channel_engine_label(prov, kind, api_key) -> str:
    """The engine name a channel turn is filed under. The shell settles it once and hands it on,
    so the stored label always matches the route that really ran."""
    if prov == 'openai-oauth':
        return 'codex'
    if prov in ('grok-cli', 'antigravity-cli'):
        return prov
    if kind == 'oauth' or (kind == 'api' and api_key):
        return prov
    return 'cli'


def stamp_bot_turn(turn, bot, meta):
    """Write onto a dedicated bot's turn context who it serves, for the tools and hooks that read
    it."""
    info = meta or {}
    # Jobs this turn creates are listed under the bot's assistant on the Tasks page. Kept as a str
    # so a hook holding a shallow copy cannot change it for the next reader.
    turn['bot_id'] = str(bot['id'])
    # What `ask_staff` (staff_requests.py) needs to tie a question to its account, message and
    # customer.
    turn['account_id'] = str(info.get('account_id') or '')
    turn['chat_message_id'] = str(info.get('message_id') or '')
    turn['user_name'] = str(info.get('user_name') or '')[:80]
    if info.get('staff_relay'):
        # Passing a staff answer on must never ask the staff a second time.
        turn['staff_relay'] = True
    if isinstance(bot.get('_bot_agent'), dict):
        # The partner picked for this chat in the inbox; document tools list that partner's files.
        turn["bot_partner"] = str((bot.get('agent') or {}).get('slug') or '')
    # Turns of the internal API open private documents by the caller's scopes, not by chat id.
    import chatbot_grounding
    chatbot_grounding.add_turn_scopes(turn, meta)


def without_delivered(out: dict, chat_id, since: float) -> dict:
    """`out` minus what `chat_id` already received since `since` (delivery_ledger).

    Files already sent are dropped, and so is the text when the same text went out. A reply left
    with nothing becomes a quiet turn (`im_lang`), so no empty bubble appears."""
    files = out.get('files') or []
    said, left = delivery_ledger.trim_reply(chat_id, since, out.get('text') or '', files)
    if not said and len(left) == len(files):
        return out
    trimmed = dict(out, files=left)
    if said:
        trimmed['text'] = ''
        if not left:
            trimmed['im_lang'] = True
    return trimmed


# ---- Drafts written from the inbox ---------------------------------------------------------------
# An inbox DRAFT reads the store for context but must leave no trace (see
# `chatbot_runtime.manual_answer`): these two let it look first and undo afterwards.

def manual_session_probe(key: str):
    """(stored conversation id, messages in the RAM history) of the bot session `key`."""
    session = chat_session(key)
    sid = session.get('sid') or SID_MAP.get(key, '') or ''
    return str(sid), len(session.get('bot') or [])


_REPLY_MARKS = (
    chatbot_runtime.HISTORY_MARK, chatbot_runtime.FULL_MARK, chatbot_runtime.FULL_MARK_PREV)


def bot_session_snapshot(key: str) -> dict:
    """What a bot session remembers right before a reply is composed, for `bot_session_restore`."""
    session = chat_session(key)
    kept = {slot: list(session[slot]) if isinstance(session.get(slot), list) else session.get(slot)
            for slot in ('bot', 'or')}
    return {**kept, **{mark: session.get(mark) for mark in _REPLY_MARKS}}


def bot_session_restore(key: str, before: dict, stored: bool, detach: bool) -> None:
    """Forget a reply no customer got: the RAM history goes back to `before`, and with `stored` the
    question and that reply leave the stored conversation. `detach` also drops the native threads,
    which then start again from the stored conversation and the present instructions."""
    session = chat_session(key)
    for slot, value in before.items():
        if value is None and slot in _REPLY_MARKS:
            session.pop(slot, None)
        else:
            session[slot] = value
    sid = session.get('sid') or SID_MAP.get(key, '')
    if stored and sid:
        store = sessions.get_store()
        if store.pop_last_message(sid, 'assistant'):
            store.pop_last_message(sid, 'user')
    if detach:
        session['or'] = None
        detach_threads(session)


def manual_session_undo(key: str, keep: int) -> None:
    """Take back a draft turn: the RAM history goes back to `keep` messages and the native thread
    is dropped. The next real turn reloads from the store, which never saw the draft (drafts run
    without writing)."""
    session = chat_session(key)
    history = session.get('bot')
    if isinstance(history, list) and len(history) > keep:
        del history[keep:]
    if keep == 0:
        # The draft loaded the history from the inbox (`chatbot_runtime.private_history`), so mark
        # it as not loaded, or the next real turn would start from an empty list.
        session['bot'] = None
    # The draft also moved the "already read" marks; drop them so the inbox is read again.
    for mark in (chatbot_runtime.HISTORY_MARK, chatbot_runtime.FULL_MARK):
        session.pop(mark, None)
    detach_threads(session)
