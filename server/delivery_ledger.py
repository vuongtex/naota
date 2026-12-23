"""Remembers, for a short while, what each chat has already been sent, so a turn's closing send
does not deliver it a second time.

At the end of a turn the channel's transport sends the reply text and then the files attached to it
(for an owner turn the files it wrote or named, `channel_context.collect_turn_files`; for a bot, the
images its Agent embedded, `bot_images.pick`). Part of that may already have reached the very same
chat during the turn. A model might push a photo with `zalo_send_image` and then show it again in
the reply, or answer through `zalo_send_message` / `inbox_reply` and then repeat that answer as the
reply. Either way the customer or the owner got everything twice.

The first fix removed, at the end of the turn, any path given to a tool NAMED like
`zalo_send_image`. This module replaces name matching: it records each delivery at the place it
happens, so it works for every tool and every channel.

  - `note_call` is called for a tool call that can act outside (a hub tool not classed `read`, a
    plugin tool above `readonly`) and that did not fail. It stores the chat ids found in the
    arguments (any short scalar), the files they point at and the texts they hold. When no
    argument names a chat, nothing is stored;
  - senders that already know their chat call `note`: the channel registry's `gui` / `send_file`
    (the inbox and the `inbox_reply` tool) and the Telegram send-file endpoint.

When the turn ends, `trim_reply` is asked about the turn's OWN chat since the turn began. Files that
already went there (same path, or identical bytes under another name) are dropped, and a text is not
sent again when it matches one already delivered, compared the way a chat app shows it: Markdown and
mention markup removed, whitespace collapsed, case ignored.

Everything is held in memory with fixed limits: TTL_S seconds per entry and at most MAX_ENTRIES
entries. A restart clears it, and the worst outcome is the old behaviour, a single duplicate.
Nothing in here raises, because recording or checking must never cost a message."""

import contextlib
import hashlib
import json
import os
import re
import threading
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

import message_split

# Longer than any real turn: every tool times out sooner.
TTL_S = 1800
MAX_ENTRIES = 2000
# Cap on the chat ids, files or texts taken from a single tool call.
MAX_VALUES = 40
# How many levels of a tool call's arguments are walked.
MAX_DEPTH = 3
# Anything longer cannot be a chat id.
MAX_CHAT_ID = 200
# Files above this size are matched by their path alone and never hashed.
MAX_HASH_BYTES = 50 * 1024 * 1024

# Only this many children of a list or dict are looked at.
_ITEM_LIMIT = 100
_PATH_LIMIT = 4096
_CHUNK = 1 << 20

_HTML_COMMENT = re.compile(r'<!--[\s\S]*?-->')


class _Delivery(NamedTuple):
    at: float
    chats: frozenset
    paths: frozenset
    hashes: frozenset
    texts: frozenset
    said: tuple = ()  # the same texts as written, for a turn that ends without words of its own


_records_guard = threading.Lock()
_records: list = []


def chat_keys(chat: Any) -> frozenset:
    """All the spellings of one chat id: the value itself plus the value without Naota's prefix
    (`zalo:`, `slack:`, the page part of a Messenger chat), since tools use the platform's raw id."""
    value = '' if chat is None else str(chat)
    value = value.strip()
    too_long = len(value) > MAX_CHAT_ID
    if not value or too_long or any(c.isspace() for c in value):
        return frozenset()
    spellings = {value}
    if ':' in value:
        spellings.add(value.split(':', 1)[1])
        spellings.add(value.rsplit(':', 1)[1])
    spellings.discard('')
    return frozenset(spellings)


def _strip_mentions(text: str) -> str:
    try:
        import zalo_markup

        return zalo_markup.plain_text(zalo_markup.strip_mention_markup(text))
    except Exception:  # noqa: BLE001 - the raw text is still better than nothing to compare
        return text


def norm_text(text: Any) -> str:
    """How a chat app would display `text`, for comparing two sends. Control blocks and split
    markers removed, Markdown and Zalo mention markup removed, whitespace collapsed, case folded."""
    visible = _HTML_COMMENT.sub(' ', str(text or ''))
    # The splitter decides what a split mark is, so a mark it would cut on never counts as text here.
    visible = _strip_mentions(message_split.replace_marks(visible, '\n'))
    return ' '.join(visible.split()).casefold()


def _text_key(text: Any) -> str:
    normal = norm_text(text)
    return hashlib.sha256(normal.encode('utf-8')).hexdigest() if normal else ''


def _path_key(path: str) -> str:
    absolute = os.path.abspath(path)
    return os.path.normcase(os.path.normpath(absolute))


def _file_hash(path: str) -> str:
    """Hex SHA-256 of a file's contents; '' if it is absent, unreadable or over MAX_HASH_BYTES."""
    sha = hashlib.sha256()
    try:
        file = Path(path)
        if not file.is_file():
            return ''
        if file.stat().st_size > MAX_HASH_BYTES:
            return ''
        with file.open('rb') as stream:
            for chunk in iter(lambda: stream.read(_CHUNK), b''):
                sha.update(chunk)
    except OSError:
        return ''
    return sha.hexdigest()


def _as_file(value: str, base_dir: str | None) -> str:
    """Absolute path of the existing file a string argument refers to, else ''. The string may be
    absolute, a `file://` URL, or relative to `base_dir`."""
    raw = str(value or '').strip()
    if not raw or '\n' in raw or len(raw) > _PATH_LIMIT:
        return ''
    try:
        path = Path(raw.removeprefix('file://')).expanduser()
        if not path.is_absolute():
            if not base_dir:
                return ''
            path = Path(base_dir) / path
        return os.path.abspath(str(path)) if path.is_file() else ''
    except (ValueError, OSError):
        return ''


def _scalars(value: Any, depth: int = 0) -> Iterator[str]:
    """Each string or integer in a tool's arguments, as text, no deeper than MAX_DEPTH levels."""
    if value is None or isinstance(value, bool) or depth > MAX_DEPTH:
        return
    if isinstance(value, (str, int)):
        yield str(value)
    elif isinstance(value, (dict, list, tuple)):
        children = list(value.values() if isinstance(value, dict) else value)
        for child in children[:_ITEM_LIMIT]:
            yield from _scalars(child, depth + 1)


def _entry(
    chats: Iterable[str], files: Iterable[str], texts: Iterable[str], at: float | None
) -> _Delivery | None:
    """Build one record; None when there is no chat or nothing was carried."""
    chat_set = set().union(*(chat_keys(c) for c in chats))
    texts = [str(text) for text in texts]
    path_set, hash_set = set(), set()
    for file in filter(None, files):
        path_set.add(_path_key(file))
        hash_set.add(_file_hash(file))
    hash_set.discard('')
    text_set = {key for key in map(_text_key, texts) if key}
    if not chat_set or not (path_set or hash_set or text_set):
        return None
    moment = float(at) if at is not None else time.time()
    return _Delivery(
        moment,
        frozenset(chat_set),
        frozenset(path_set),
        frozenset(hash_set),
        frozenset(text_set),
        tuple(texts),
    )


def _store(entry: _Delivery | None) -> None:
    """Keep a record (None is ignored), then throw away the expired and the oldest beyond the cap."""
    if entry is not None:
        with _records_guard:
            _records.append(entry)
            del _records[:-MAX_ENTRIES]
            cutoff = time.time() - TTL_S
            stale = 0
            while stale < len(_records) and _records[stale].at < cutoff:
                stale += 1
            del _records[:stale]


def note(
    chat: Any, files: Iterable[str] = (), texts: Iterable[str] = (), at: float | None = None
) -> None:
    """Remember that `files` (paths) and `texts` were just delivered to `chat`. Used by send paths
    that know their chat."""
    # A record that cannot be made only brings back the old behaviour.
    with contextlib.suppress(Exception):
        paths = [str(f) for f in files or () if f]
        said = [str(t) for t in texts or () if t]
        _store(_entry([str(chat or '')], paths, said, at))


def _as_object(result: Any) -> Any:
    """Decode a tool result that is a JSON object. Other strings give None; non-strings pass
    through unchanged."""
    if not isinstance(result, str):
        return result
    stripped = result.strip()
    decoded = None
    if stripped.startswith('{'):
        with contextlib.suppress(ValueError):
            decoded = json.loads(stripped)
    return decoded


def failed(result: Any) -> bool:
    """Whether a tool result says nothing went out: an `ERROR: ...` string, or a JSON object with
    `ok` / `success` set to false, or one holding an `error` and no explicit `ok: true`."""
    if isinstance(result, str) and result.lstrip().startswith('ERROR'):
        return True
    obj = _as_object(result)
    if isinstance(obj, dict):
        ok = obj.get('ok')
        refused = ok is False or obj.get('success') is False
        return refused or (ok is not True and bool(obj.get('error')))
    return False


def note_call(
    args: Any, result: Any = '', base_dir: str | None = None, at: float | None = None
) -> None:
    """Remember what one outward-capable tool call delivered, unless it failed.

    Any short scalar argument may be the chat it went to, any argument naming an existing file is a
    file it carried, and any other text argument is a text it carried. No more is inferred: the end
    of a turn only drops a file or text when the turn's OWN chat appears among the arguments."""
    with contextlib.suppress(Exception):
        if not isinstance(args, dict) or failed(result):
            return
        scalars = list(_scalars(args))
        chats = [item.strip() for item in scalars if chat_keys(item)][:MAX_VALUES]
        files: list[str] = []
        texts: list[str] = []
        for item in scalars:
            file = _as_file(item, base_dir)
            if file:
                files.append(file)
            elif item.strip():
                # A one-word answer such as "ok" also looks like a chat id, so it counts as both.
                texts.append(item)
        _store(_entry(chats, files[:MAX_VALUES], texts[:MAX_VALUES], at))


def _delivered_since(chat: Any, since: float) -> tuple[set, set, set]:
    """The (paths, hashes, texts) that reached `chat` at or after `since`."""
    wanted = chat_keys(chat)
    relevant = []
    if wanted:
        with _records_guard:
            relevant = [r for r in _records if r.at >= since and r.chats & wanted]
    return (
        set().union(*(r.paths for r in relevant)),
        set().union(*(r.hashes for r in relevant)),
        set().union(*(r.texts for r in relevant)),
    )


def words_sent(chat: Any, since: float) -> str:
    """The longest text that reached `chat` at or after `since`, "" when none did. Ids and other
    one-word arguments of the same tool call do not count."""
    wanted = chat_keys(chat)
    with _records_guard:
        said = [t for r in _records if r.at >= since and r.chats & wanted for t in r.said]
    words = [t.strip() for t in said if any(c.isspace() for c in t.strip())]
    return max(words, key=len, default='')


def _path_of(item: Any) -> str:
    value = item.get('path') if isinstance(item, dict) else item
    return str(value or '')


def trim_reply(chat: Any, since: float, text: Any = '', files: Any = None) -> tuple[bool, list]:
    """Return `(text_already_sent, files_left)` for the reply a turn that began at `since` is about
    to send to `chat`.

    `files` keeps its form (plain paths or `{"path", ...}` dicts). A file is removed when it, or a
    file with the same bytes, reached this chat after `since`. `text_already_sent` is True when the
    whole text did. It never raises: on any error everything is sent, as it used to be."""
    planned = list(files or [])
    try:
        paths, hashes, texts = _delivered_since(chat, float(since or 0))
        if not paths and not hashes and not texts:
            return False, planned

        def delivered(item: Any) -> bool:
            path = _path_of(item)
            if not path:
                return False
            if _path_key(path) in paths:
                return True
            return bool(hashes) and _file_hash(path) in hashes

        left = [item for item in planned if not delivered(item)]
        reply_key = _text_key(text)
        return bool(reply_key) and reply_key in texts, left
    except Exception:  # noqa: BLE001
        return False, planned


def forget_all() -> None:
    """Clear every record (for tests)."""
    with _records_guard:
        _records.clear()
