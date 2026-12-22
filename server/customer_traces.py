"""Copies of one customer's chat that live outside the inbox store, found and removed when the owner
erases that customer (`customer_rights.erase`):

  - the bot's conversations in History (`sessions.SessionStore`, channel `bot:<name>`);
  - the daily conversation log of the brain (`memory/conversations/YYYY-MM-DD.md`);
  - bell notes that open the customer's chat or name their draft order;
  - the replies file a bot learned from (`tri-thuc-chatbot/<agent>.md`);
  - the words heard in their Zalo voice notes (`zalo_voice_history`).

None of these names the customer, so a copy is recognised by `Words`: the same text as one of the
customer's removed messages, at the same time, and not also said by somebody else at that moment. When
in doubt the copy is kept: erasing one person must never take another person's data.

A History conversation of a bot is linked to its customer chat from the start: `note_session` keeps one
line per conversation in `STATE_DIR/bot_chat_sessions.jsonl`, since `telegram_core.SID_MAP` only knows
the current one and a busy chat opens a new one every few days."""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

EARLY_S = 120  # a log line carries minutes only, and clocks of two stores differ a little
LATE_S = 3600  # a slow or queued turn stores its copy long after the message came
SHORT = 12  # shorter texts ("ok", "alo") need the answer to match as well
_SPEAKER = re.compile(r'^\[[^\]\n]{1,80}\]\s*')
_LOG_ENTRY = re.compile(r'(?m)^(?=## \d{2}:\d{2}\r?\n\*\*Bạn:\*\*)')
_LOG_PARTS = re.compile(r'## (\d{2}):(\d{2})\r?\n\*\*Bạn:\*\*([\s\S]*?)(?:\n\*\*Naota:\*\*([\s\S]*))?\Z')
_link_lock = threading.Lock()


def _plain(text: Any) -> str:
    return ' '.join(str(text or '').split()).lower()


class Words:
    """What the erased customer wrote and was told: `messages` are the removed inbox rows
    ({text, created_at, sender_type}), read after they left the inbox."""

    def __init__(self, messages: Iterable[dict]) -> None:
        self._said: list = []  # (text, time)
        self._told: list = []
        for message in messages or []:
            text = _plain(message.get('text'))
            if not text:
                continue
            side = self._said if message.get('sender_type') == 'customer' else self._told
            side.append((text, float(message.get('created_at') or 0)))
        self._shared: dict = {}

    @property
    def span(self) -> Optional[tuple]:
        """(first, last) time a copy may carry, or None when the customer wrote nothing."""
        times = [at for _text, at in self._said]
        return (min(times) - EARLY_S, max(times) + LATE_S) if times else None

    def said_exactly(self, text: Any) -> bool:
        return _plain(text) in {said for said, _at in self._said}

    def told_exactly(self, text: Any) -> bool:
        return _plain(text) in {told for told, _at in self._told}

    def _answered_with(self, answer: Any) -> bool:
        head = _plain(answer)[:40]
        return bool(head) and any(head in told or told[:40] in _plain(answer) for told, _at in self._told)

    def _said_by_others(self, text: str, at: float) -> bool:
        """Somebody still in the inbox wrote these words around then, alone or in a longer message."""
        import conversations

        key = (text, at)
        if key not in self._shared:
            self._shared[key] = any(
                text[:400] in _plain(other)
                for other in conversations.customer_texts_between(at - LATE_S, at + LATE_S)
            )
        return self._shared[key]

    def own_exchange(self, asked: Any, at: float, answer: Any = '') -> bool:
        """Whether a stored question (and its answer) is a copy of this customer's exchange."""
        body = _plain(asked)
        bare = _plain(_SPEAKER.sub('', str(asked or '').strip()))
        for text, wrote in self._said:
            if not -EARLY_S <= at - wrote <= LATE_S:
                continue
            if len(text) < SHORT:
                if text in (body, bare) and self._answered_with(answer):
                    return True
            elif text[:400] in body and not (
                self._said_by_others(text, wrote) and not self._answered_with(answer)
            ):
                return True
        return False


# ---- History: which conversation belongs to which customer chat ----


def _link_file() -> Path:
    import config

    return Path(config.STATE_DIR) / 'bot_chat_sessions.jsonl'


def note_session(key: str, sid: str) -> None:
    """Remember that History conversation `sid` holds the bot chat `key` ("bot:<bot id>:<chat id>").
    Best effort: a failure only means an erase finds it by its words instead."""
    if not str(key or '').startswith('bot:') or not sid:
        return
    try:
        with _link_lock, _link_file().open('a', encoding='utf-8') as out:
            out.write(json.dumps({'key': str(key), 'sid': str(sid)}, ensure_ascii=False) + '\n')
    except OSError:
        pass


def _links() -> list:
    try:
        lines = _link_file().read_text(encoding='utf-8').splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get('key') and row.get('sid'):
            found.append(row)
    return found


def _drop_links(sids: set) -> None:
    with _link_lock:
        rows = _links()
        kept = [row for row in rows if row['sid'] not in sids]
        if len(kept) == len(rows):
            return
        staging = _link_file().with_suffix('.tmp')
        staging.write_text(
            ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in kept), encoding='utf-8'
        )
        staging.replace(_link_file())


def _exchanges(rows: list) -> list:
    """[(question row, [answer rows])] of one stored conversation."""
    pairs: list = []
    for row in rows:
        if row['role'] == 'user' or not pairs:
            pairs.append((row, []))
        else:
            pairs[-1][1].append(row)
    return pairs


def _trim_session(store, sid: str, words: Words) -> bool:
    """Remove the customer's exchanges from one conversation; True when nothing is left of it."""
    import sessions

    pairs = _exchanges(store.get_messages(sid))
    gone: list = []
    first_gone = ''
    for position, (question, answers) in enumerate(pairs):
        reply = ' '.join(str(row['content'] or '') for row in answers)
        if question['role'] == 'user' and words.own_exchange(question['content'], question['ts'], reply):
            gone.extend(row['id'] for row in (question, *answers))
            if position == 0:
                first_gone = str(question['content'] or '')
    if not gone:
        return False
    if len(gone) == sum(1 + len(answers) for _question, answers in pairs):
        return True

    def remove(db):
        db.executemany('DELETE FROM messages WHERE id = ?', [(row_id,) for row_id in gone])
        db.execute(
            'UPDATE sessions SET msg_count = (SELECT COUNT(*) FROM messages WHERE session_id = ?), '
            'compact_summary = NULL, compact_count = 0 WHERE id = ?',
            (sid, sid),
        )

    store._write(remove)
    title = str((store.get_session(sid) or {}).get('title') or '')
    if first_gone and title and title == sessions.title_from_message(first_gone):
        store.rename(sid, '')
    return False


def forget_history(store, bots: list, own_chats: Iterable[str], words: Words, drop=None) -> int:
    """Remove the customer from the History of `bots` (bot records). Conversations linked to one of
    their own chats go whole; in any other conversation of those bots only their exchanges go.
    `drop(sid)` clears what other parts keep for a deleted conversation. Returns how many went whole."""
    import telegram_core

    keys = {f'bot:{bot["id"]}:{chat}' for bot in bots for chat in own_chats}
    whole = {row['sid'] for row in _links() if row['key'] in keys}
    whole |= {sid for key, sid in list(telegram_core.SID_MAP.items()) if key in keys}
    channels = sorted({f'bot:{bot.get("slug") or bot["id"]}' for bot in bots})
    span = words.span
    if channels and span:
        marks = ','.join('?' * len(channels))
        found = store._read(
            f'SELECT id FROM sessions WHERE channel IN ({marks}) AND created_at <= ? AND updated_at >= ?',
            (*channels, span[1], span[0]),
        )
        for row in found:
            if row['id'] not in whole and _trim_session(store, row['id'], words):
                whole.add(row['id'])
    gone = 0
    for sid in sorted(whole):
        if store.get_session(sid):
            store.delete(sid)
            gone += 1
            if drop:
                drop(sid)
    for key in keys:
        telegram_core.forget_sid({'key': key})
        telegram_core.SESSIONS.pop(key, None)
    _drop_links(whole)
    return gone


# ---- files in the brain ----


def _rewrite(path: Path, text: str) -> None:
    staging = path.with_name(path.name + '.tmp')
    staging.write_text(text, encoding='utf-8', newline='')
    staging.replace(path)


def _read(path: Path) -> str:
    with path.open(encoding='utf-8', newline='') as handle:
        return handle.read()


def forget_daily_log(brain_dirs: Iterable[Any], words: Words) -> int:
    """Remove the customer's exchanges from the daily conversation logs of these brains."""
    import localefmt

    span = words.span
    if not span:
        return 0
    zone = localefmt.now().tzinfo
    first, last = (datetime.fromtimestamp(at, zone).strftime('%Y-%m-%d') for at in span)
    folders = {}
    for brain in brain_dirs or []:
        for name in ('memory', 'Memory'):
            folder = Path(brain) / name / 'conversations'
            if folder.is_dir():
                folders[folder.resolve()] = folder
    removed = 0
    for folder in folders.values():
        for path in folder.glob('????-??-??.md'):
            if not first <= path.stem <= last:
                continue
            for _attempt in range(5):  # a turn may append to today's log meanwhile: then read it again
                size = path.stat().st_size
                pieces = _LOG_ENTRY.split(_read(path))
                kept = [piece for piece in pieces if not _own_log_entry(piece, path.stem, zone, words)]
                if len(kept) == len(pieces):
                    break
                if path.stat().st_size == size:
                    removed += len(pieces) - len(kept)
                    _rewrite(path, ''.join(kept))
                    break
    return removed


def _own_log_entry(piece: str, day: str, zone, words: Words) -> bool:
    parts = _LOG_PARTS.match(piece)
    if not parts:
        return False
    try:
        at = datetime.strptime(f'{day} {parts[1]}:{parts[2]}', '%Y-%m-%d %H:%M').replace(tzinfo=zone)
    except ValueError:
        return False
    return words.own_exchange(parts[3], at.timestamp(), parts[4])


def forget_learned_replies(brain_dirs: Iterable[Any], words: Words) -> int:
    """Remove what the replies files quote from this customer's chat. An entry that carries the owner's
    own order keeps that order and loses the quotes. Returns how many entries changed."""
    import chatbot_runtime

    field = re.compile(r'(?m)^- (Khách hỏi|Chủ xác nhận|Câu đã gửi khách): (.*)$')
    changed = 0
    for brain in {str(brain) for brain in brain_dirs or []}:
        for path in (Path(brain) / chatbot_runtime.LEARN_DIR).glob('*.md'):
            with chatbot_runtime._LEARN_LOCK:
                pieces = chatbot_runtime._ENTRY_SPLIT.split(_read(path))
                kept, here = pieces[:1], 0
                for piece in pieces[1:]:
                    fields = dict(field.findall(piece))
                    asked = fields.get('Khách hỏi', '').strip()
                    sent = fields.get('Câu đã gửi khách', '').strip()
                    order = fields.get('Chủ xác nhận', '').strip()
                    if not words.told_exactly(sent) or (asked and not words.said_exactly(asked)):
                        kept.append(piece)
                        continue
                    here += 1
                    if order:
                        heading = piece.split('\n', 1)[0].rstrip()
                        kept.append(f'{heading}\n- Chủ xác nhận: {order}\n\n')
                if here:
                    changed += here
                    _rewrite(path, ''.join(kept))
    return changed


# ---- small stores ----


def forget_bell_notes(conversation_ids: Iterable[int]) -> int:
    """Remove the bell notes that open these customer chats or announce their draft orders."""
    import inbox

    ids = [int(chat) for chat in conversation_ids]
    links = {f'chatbot-chat:{chat}' for chat in ids}
    keys = {f'order-draft-{chat}' for chat in ids}
    gone = 0
    for note in inbox.danh_sach(inbox.MAX_ITEMS, include_hidden=True):
        if note.get('channel') in links or note.get('dedup') in keys:
            gone += bool(inbox.xoa(str(note.get('id'))))
    return gone


def forget_voice_words(messages: Iterable[dict]) -> int:
    """Remove the cached words of voice notes these removed messages link to."""
    import customer_rights
    import zalo_voice_history

    links = {
        value.strip()
        for message in messages or []
        for value in customer_rights._strings([message.get('text'), message.get('metadata')])
        if value.strip().startswith('https://')
    }
    if not links or not zalo_voice_history.CACHE_FILE.exists():
        return 0
    with zalo_voice_history._cache_lock:
        cache = zalo_voice_history._read_cache()
        kept = {link: heard for link, heard in cache.items() if link not in links}
        if len(kept) != len(cache):
            zalo_voice_history._write_cache(kept)
    return len(cache) - len(kept)
