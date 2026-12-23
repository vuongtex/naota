"""What a shop owner needs to honour a customer's data rights (Law 91/2025, Decree 356/2025 art. 5).

Two jobs:

  * `erase(conversation_id)`: "Delete this customer for good" on the inbox. Removes every private chat
    with the person, their messages in groups and comment threads, the customer row (name, phone,
    email, the profile note the background model wrote, the avatar guess), the files they sent and the
    files the owner sent them, their avatar pictures, the bot's log lines and memory of that chat, any
    advertising message waiting for them, the "already told this is an AI" record, the questions sent
    to the staff about them, what the group judge kept of their words, and the owner's private talks
    with the agent about them, and the copies of the chat in History, the daily log, the bell and the
    learned replies (`customer_traces`). One line goes to
    `STATE_DIR/privacy_erasures.jsonl` with the time and counts only, no name or number, so the owner
    can show the request was carried out.
  * `sweep_old(days)`: "Delete old conversations after N days", OFF unless the owner picks 30, 90,
    180 or 365 days. Run from the background heartbeat at most every `SWEEP_EVERY_S`, a bounded batch
    each time, so it never scans the whole store at once. Pinned chats are kept.

Files are only ever removed from inside the chat's own media folders (`inbox/`, `attachments/` of the
brains tied to the chat, and the folder of what the owner sent), resolved before comparing, so a path
written in a message can never point the delete somewhere else.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

RETENTION_CHOICES = (0, 30, 90, 180, 365)  # 0 = never delete on its own (the default)
SWEEP_EVERY_S = 6 * 3600
SWEEP_BATCH = 100
_LAST_SWEEP = [0.0]

# "[... đã tải về: <path>]" / "[... downloaded to: <path>]", the line a channel writes for a file.
_DOWNLOAD_LINE = re.compile(r'(?:đã tải về|downloaded to):\s*([^\]\n]+)\]')


def _state_dir() -> Path:
    import config

    return Path(config.STATE_DIR)


def retention_days() -> int:
    import config

    try:
        value = int(((config.read_settings().get('privacy') or {}).get('retention_days')) or 0)
    except (TypeError, ValueError):
        return 0
    return value if value in RETENTION_CHOICES else 0


def set_retention_days(days: Any) -> int:
    import config

    try:
        value = int(days)
    except (TypeError, ValueError):
        raise ValueError('days') from None
    if value not in RETENTION_CHOICES:
        raise ValueError('days')
    config.update_settings({'privacy': {'retention_days': value}})
    return value


# ---- files ----


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def named_paths(messages: Iterable[dict]) -> set:
    """Candidate file paths named by removed messages: download lines in the text and any string
    in the metadata that looks like a path. Existence and the allowed folders are checked later."""
    found = set()
    for message in messages or []:
        for match in _DOWNLOAD_LINE.finditer(str(message.get('text') or '')):
            found.add(match.group(1).strip())
        for value in _strings(message.get('metadata') or {}):
            if ('/' in value or '\\' in value) and not value.startswith(('http://', 'https://')):
                found.add(value.strip())
    return {item for item in found if item}


def _inside(target: Path, roots: list) -> bool:
    return any(root == target or root in target.parents for root in roots)


def remove_files(candidates: Iterable[Any], roots: list) -> int:
    """Delete each candidate that resolves to a file or folder inside `roots`. Returns the count."""
    resolved_roots = []
    for root in roots:
        try:
            resolved_roots.append(Path(root).resolve())
        except (OSError, ValueError):
            continue
    removed = 0
    for raw in candidates:
        try:
            target = Path(str(raw)).expanduser().resolve()
        except (OSError, ValueError):
            continue
        if target in resolved_roots or not _inside(target, resolved_roots):
            continue
        try:
            if target.is_dir():
                shutil.rmtree(target)
                removed += 1
            elif target.is_file():
                target.unlink()
                removed += 1
        except OSError as exc:
            print(f'[customer rights] could not remove a file: {type(exc).__name__}', file=sys.stderr)
    return removed


def _chat_folders(chat: dict, brain_dirs: list) -> list:
    """Folders that belong to one deleted chat only: what the owner sent into it, and the photos a
    personal Zalo chat downloaded (attachments/zalo/<chat>)."""
    from routes.conversations import _sent_dir
    from image_vision import SAFE_PART

    folders = [_sent_dir(int(chat['id']))]
    safe = SAFE_PART.sub('_', str(chat.get('external_chat_id') or 'chat'))[:64] or 'chat'
    for brain in brain_dirs:
        for name in ('attachments', 'Attachments'):
            folders.append(Path(brain) / name / 'zalo' / safe)
    return folders


def _avatar_files(customer_id: Any, brain_dirs: list) -> list:
    """Saved profile pictures of one customer (`customer_avatar.picture_file_stem` starts with c<id>-)."""
    if not customer_id:
        return []
    found = []
    for brain in brain_dirs:
        for name in ('attachments', 'Attachments'):
            folder = Path(brain) / name / 'avatars'
            if folder.is_dir():
                found.extend(folder.glob(f'*/c{int(customer_id)}-*'))
    return found


# ---- erase one customer ----


def _log(entry: dict) -> None:
    try:
        target = _state_dir() / 'privacy_erasures.jsonl'
        with target.open('a', encoding='utf-8') as out:
            out.write(json.dumps(entry, ensure_ascii=False) + '\n')
    except OSError:
        pass


def _forget_side_stores(chat: dict) -> None:
    """Bot log, bot memory of the chat, the AI-disclosure record and waiting ads, for one deleted chat."""
    import ai_disclosure
    import chatbot_log
    import promo_gate

    account_key = str(chat.get('channel_account_id') or '')
    channel, _sep, raw_account = account_key.partition(':')
    chat_id = str(chat.get('external_chat_id') or '')
    bot_id = str(chat.get('bot_id') or '')
    if bot_id:
        chatbot_log.forget_chat(bot_id, chat_id)
        try:
            import chatbot_runtime

            undo = chatbot_runtime._deps.get('session_undo')
            if undo:
                undo(f'bot:{bot_id}:{chat_id}', 0)
        except Exception as exc:  # noqa: BLE001 - the stored chat is gone either way
            print(f'[customer rights] bot memory: {type(exc).__name__}', file=sys.stderr)
    ai_disclosure.forget(_state_dir(), channel, raw_account, chat_id)
    promo_gate.forget_chat(int(chat['id']))


def _step(label: str, work: Callable[[], Any], fallback: Any = None) -> Any:
    """Run one clean-up step. A store that cannot be read must not keep the others from being cleared."""
    try:
        return work()
    except Exception as exc:  # noqa: BLE001
        print(f'[customer rights] {label}: {type(exc).__name__}: {exc}', file=sys.stderr)
        return fallback


def _forget_person(plan: dict) -> None:
    """The stores that keep this customer's words beside the inbox: questions sent to the staff, the
    group judge, and the owner's private talks with the agent about them."""
    import chatbot_reply_policy_store
    import conversations
    import inbox_agent_chat
    import staff_requests

    account_key, person = str(plan['account_key'] or ''), str(plan['external_user_id'] or '')
    own_chats = [str(chat['external_chat_id']) for chat in plan['deleted_chats']]

    def staff():
        raw_account = account_key.partition(':')[2]
        for asked in staff_requests.forget_customer(raw_account, own_chats, person):
            conversations.remove_own_messages(account_key, asked['staff_chat_id'], f'#{asked["code"]} ')

    _step('staff questions', staff)
    _step(
        'group judge',
        lambda: chatbot_reply_policy_store.forget_person(
            own_chats,
            conversations.group_chat_ids(account_key),
            person,
            [message['text'] for message in plan['messages']],
        ),
    )
    for chat in plan['deleted_chats']:
        _step(
            'talk with the agent',
            lambda chat=chat: inbox_agent_chat.forget_discussion(chat['id'], chat.get('metadata')),
        )


def _forget_copies(plan: dict, brain_dirs: list) -> None:
    """Copies of the chat outside the inbox (`customer_traces`): the bot's History, the brain's daily
    log, bell notes, learned replies, voice words; and what the bot remembers of a shared group."""
    import chatbot_runtime
    import chatbot_store
    import conversations
    import customer_traces
    import inbox_agent_chat

    words = customer_traces.Words(plan['messages'])
    raw_account = str(plan['account_key'] or '').partition(':')[2]
    of_chats = {str(chat.get('bot_id') or '') for chat in plan['deleted_chats']}
    bots = [
        bot
        for bot in _step('bots', chatbot_store.list_bots, [])
        if bot.get('id') in of_chats or raw_account in chatbot_store.account_ids_of(bot)
    ]
    own_chats = [str(chat['external_chat_id']) for chat in plan['deleted_chats']]
    undo = chatbot_runtime._deps.get('session_undo')
    if undo:
        # A group's own history stays, but the bot reads it again from the inbox, without this person.
        for chat_id in plan['trimmed_chats']:
            shared = conversations.chi_tiet(int(chat_id)) or {}
            for bot in bots:
                key = f'bot:{bot["id"]}:{shared.get("external_chat_id")}'
                _step('group memory', lambda key=key: undo(key, 0))
    talk = inbox_agent_chat._DEPS
    if talk is not None:
        _step(
            'history',
            lambda: customer_traces.forget_history(
                talk.sessions(),
                bots,
                own_chats,
                words,
                lambda sid: _step('drop session', lambda: talk.drop_session(sid)),
            ),
        )
    _step('daily log', lambda: customer_traces.forget_daily_log(brain_dirs, words))
    _step('learned replies', lambda: customer_traces.forget_learned_replies(brain_dirs, words))
    chat_ids = [chat['id'] for chat in plan['deleted_chats']]
    _step('bell notes', lambda: customer_traces.forget_bell_notes(chat_ids))
    _step('voice words', lambda: customer_traces.forget_voice_words(plan['messages']))


def _spellings(path: str) -> set:
    """One path as a message may write it. The whole path counts, not the file name: phones send
    everybody's photo as image.jpg."""
    text = str(path)
    return {text, text.replace('\\', '/'), text.replace('/', '\\')}


def erase(conversation_id: int, brain_dirs_of: Callable[[dict], list]) -> Optional[dict]:
    """Erase the customer of chat `conversation_id`. `brain_dirs_of(chat)` gives the brain folders
    tied to the chat (the media roots). Returns counts, or None when the chat does not exist."""
    import conversations

    chat = conversations.chi_tiet(int(conversation_id))
    if not chat:
        return None
    brain_dirs = [str(path) for path in brain_dirs_of(chat) or []]
    from routes.conversations import _media_roots, _sent_dir

    # The chat's media folders, plus the parent of every chat's sent-files folder so those folders
    # themselves can go (a root is never removed, only what is inside it).
    sent_parent = _sent_dir(0).parent.resolve()
    roots = [root for root in _media_roots(chat) if root.parent != sent_parent] + [sent_parent]
    plan = conversations.erase_customer(int(conversation_id))
    if plan is None:
        return None
    # A file somebody else's message still names (a quoted photo) is theirs too and stays.
    candidates = {
        path
        for path in named_paths(plan['messages'])
        if not any(map(conversations.names_file, _spellings(path)))
    }
    for gone_chat in plan['deleted_chats']:
        candidates.update(str(path) for path in _chat_folders(gone_chat, brain_dirs))
        _forget_side_stores(gone_chat)
    _forget_person(plan)
    _forget_copies(plan, brain_dirs)
    candidates.update(str(path) for path in _avatar_files(plan['customer_id'], brain_dirs))
    files = remove_files(candidates, roots)
    result = {
        'chats': len(plan['deleted_chats']),
        'shared_chats': len(plan['trimmed_chats']),
        'messages': plan['deleted_messages'],
        'files': files,
    }
    _log({'at': time.time(), 'kind': 'erase_customer', 'channel': plan['account_key'].partition(':')[0], **result})
    return result


# ---- delete old conversations ----


def sweep_old(now: Optional[float] = None, force: bool = False) -> dict:
    """Delete conversations quiet for longer than the chosen number of days (off by default)."""
    import conversations
    from routes.conversations import _sent_dir

    moment = time.time() if now is None else float(now)
    days = retention_days()
    if days <= 0:
        return {'days': 0, 'deleted': 0}
    if not force and moment - _LAST_SWEEP[0] < SWEEP_EVERY_S:
        return {'days': days, 'deleted': 0, 'skipped': True}
    _LAST_SWEEP[0] = moment
    deleted = 0
    for chat in conversations.chats_quiet_since(moment - days * 86400, SWEEP_BATCH):
        try:
            if conversations.delete_conversation(int(chat['id'])):
                deleted += 1
                remove_files([_sent_dir(int(chat['id']))], [_sent_dir(int(chat['id'])).parent])
                _forget_side_stores(chat)
        except Exception as exc:  # noqa: BLE001 - one bad chat must not stop the sweep
            print(f'[customer rights] old chat: {type(exc).__name__}: {exc}', file=sys.stderr)
    if deleted:
        _log({'at': moment, 'kind': 'retention', 'days': days, 'chats': deleted})
    return {'days': days, 'deleted': deleted}
