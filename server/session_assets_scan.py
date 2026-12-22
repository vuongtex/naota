"""Remember which files and links a conversation mentions, so they are read once (added 2026-11-12).

`GET /sessions/{id}/assets` feeds a team's Info tab and a chat's documents drawer. It used to
re-read every message and run the path and link patterns over all of them on each call. Since
0.518.0 a team opens on its Info tab, so a wide screen paid that cost on every open. On a team
with 3,000 messages (9 million characters) it took 1.5 s per call, and because the scan is pure
Python holding the interpreter, the first page of messages slowed from 7 ms to 370 ms meanwhile.
Customers saw it as "Team loads very slowly".

Each (conversation, brain root) gets one entry: what the messages mention, plus the fingerprint of
the messages it came from (`SessionStore.messages_fingerprint`: count, highest id, newest message
and a checksum of its text; two index lookups and one row, whatever the chat length). Each call
checks the fingerprint first:

- unchanged: nothing is read;
- only messages past the highest id were added (the usual case): just those are read;
- anything else (a message deleted, edited or rewound): the whole conversation is read again.

Only what the TEXT says is kept. The route checks on every call whether each file exists, so a
file created, moved or removed after its message shows its current state.

The route's ordering rules hold exactly: a file's label comes from its first mention and its time
from its last, and a link belongs to whoever sent it first. Every mention has a key (ts, id,
position inside the message), so one read or many give the same result.
"""

from __future__ import annotations

import functools, os, threading, time  # noqa: E401
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import channel_context

MAX_SESSIONS = 24  # entries kept; the least recently used is dropped first
# A full read of a long chat is a second or more of pure Python on a worker thread, and it keeps
# the interpreter between its own steps, so other requests waited (3,000 messages: the first page
# took up to 640 ms instead of 8 ms). Sleeping YIELD_S every YIELD_EVERY messages lets them run.
YIELD_EVERY = 25
YIELD_S = 0.003

# Only one scan at a time: three opens of a long team once ran three full scans in parallel.
_LOCK = threading.Lock()
_CACHE: 'OrderedDict[Tuple[str, str], _Entry]' = OrderedDict()
_STATS = {'hits': 0, 'appends': 0, 'full': 0}

_SKIPPED_TARGETS = ('#', 'mailto:', 'data:', 'tel:')

Resolver = Callable[[Path, Path], Optional[Path]]


class _Entry:
    """Mentions found in one conversation for one brain root."""

    __slots__ = ('fp', 'linked', 'bare', 'links')

    def __init__(self):
        # messages_fingerprint of the messages this entry was built from
        self.fp = (0, 0, 0, 0)
        # markdown link targets: kept even when the file is gone
        self.linked: Dict[str, dict] = {}
        # absolute paths written in prose: shown only while the file exists
        self.bare: Dict[str, dict] = {}
        # http(s) links
        self.links: Dict[str, dict] = {}

    def copy(self) -> '_Entry':
        twin = _Entry()
        twin.fp = self.fp
        twin.linked = {name: dict(hit) for name, hit in self.linked.items()}
        twin.bare = {name: dict(hit) for name, hit in self.bare.items()}
        twin.links = {url: dict(hit) for url, hit in self.links.items()}
        return twin


def _path_lookup(broot: Path, in_brain: Resolver) -> Callable[[str, str], Optional[Path]]:
    """Memoised resolver: one path tends to recur many times in a long conversation."""
    root_text = str(broot)

    @functools.lru_cache(maxsize=None)
    def lookup(kind: str, raw: str) -> Optional[Path]:
        if kind != 'md':
            return in_brain(broot, Path(raw))
        candidate = channel_context._vault_markdown_candidate(raw, root_text)
        return in_brain(broot, Path(candidate)) if candidate else None

    return lookup


def _note_markdown(entry: _Entry, resolved: Path, order, target) -> None:
    """Record one markdown link to a file: the earliest mention names it, the latest dates it."""
    first_sighting = {
        'p': resolved,
        'first': order,
        'label': target['nhan'],
        'image': target['hinh'],
        'last': order,
    }
    known = entry.linked.setdefault(os.path.normcase(str(resolved)), first_sighting)
    if order < known['first']:
        known.update(first=order, label=target['nhan'], image=target['hinh'])
    if order > known['last']:
        known['last'] = order


def _note_bare(entry: _Entry, resolved: Path, order) -> None:
    """Record one absolute path written in prose, widening its first-to-last span."""
    first_sighting = {'p': resolved, 'first': order, 'last': order}
    known = entry.bare.setdefault(os.path.normcase(str(resolved)), first_sighting)
    known['first'] = min(known['first'], order)
    known['last'] = max(known['last'], order)


def _absorb_message(ent: _Entry, row, lookup) -> None:
    """Fold what one message (id, role, content, ts) mentions into `ent`.

    Markdown targets, then bare paths, then links share one running counter, so every mention in
    the message has its own place in the ordering key."""
    text = row[2]
    message_id = int(row[0])
    role = row[1] or ''
    ts = row[3] or 0
    slot = 0
    for slot, target in enumerate(channel_context.markdown_targets(text), slot + 1):
        raw = target['raw']
        is_local = '://' not in raw and not raw.startswith(_SKIPPED_TARGETS)
        resolved = lookup('md', raw) if is_local else None
        if resolved:
            _note_markdown(ent, resolved, (ts, message_id, slot), target)
    for slot, raw in enumerate(channel_context.extract_paths(text), slot + 1):
        resolved = lookup('bare', raw)
        if resolved:
            _note_bare(ent, resolved, (ts, message_id, slot))
    for slot, url in enumerate(channel_context.extract_urls(text), slot + 1):
        order = (ts, message_id, slot)
        known = ent.links.get(url)
        if known is None or order < known['first']:
            ent.links[url] = {'url': url, 'first': order, 'ts': ts, 'role': role}


def _absorb(ent: _Entry, rows, broot: Path, in_brain: Resolver) -> None:
    """Fold the mentions in `rows` (id, role, content, ts) into `ent`; repeating a row is harmless."""
    lookup = _path_lookup(broot, in_brain)
    for index, row in enumerate(rows):
        if index and index % YIELD_EVERY == 0:
            time.sleep(YIELD_S)
        if row[2]:
            _absorb_message(ent, row, lookup)


def _only_appended(store: Any, session_id: str, entry: Optional[_Entry], latest) -> bool:
    """True when the messages behind `entry` are untouched and newer ones were only added."""
    if entry is None:
        return False
    if latest[0] < entry.fp[0] or latest[1] < entry.fp[1]:
        return False
    return tuple(store.messages_fingerprint(session_id, entry.fp[1])) == entry.fp


def _brought_up_to(latest, entry: Optional[_Entry], store: Any, session_id: str, broot, in_brain):
    """The entry matching fingerprint `latest`: `entry` as it is, `entry` extended with the newer
    messages, or a new one read from the start. Counts which of the three happened."""
    if entry is not None and entry.fp == latest:
        _STATS['hits'] += 1
        return entry
    appended = _only_appended(store, session_id, entry, latest)
    if not appended:
        entry = _Entry()
    _STATS['appends' if appended else 'full'] += 1
    _absorb(entry, store.messages_after(session_id, entry.fp[1]), broot, in_brain)
    # Keep the fingerprint taken BEFORE reading: a message that arrived mid-read was read as well
    # and gets read once more next time, which is harmless, rather than skipped.
    entry.fp = latest
    return entry


def mentions(store: Any, session_id: str, broot: Path, in_brain: Resolver) -> _Entry:
    """What the messages of `session_id` mention for the brain at `broot`, reading only changes.

    `store` provides `messages_fingerprint(session_id, upto_id=None)` and
    `messages_after(session_id, after_id)`; `in_brain(broot, path)` returns the normalised path
    when it lies inside the brain, otherwise None.
    """
    cache_key = (str(session_id), os.path.normcase(str(broot)))
    with _LOCK:
        cached = _CACHE.get(cache_key)
        latest = tuple(store.messages_fingerprint(session_id))
        entry = _brought_up_to(latest, cached, store, session_id, broot, in_brain)
        _CACHE[cache_key] = entry
        _CACHE.move_to_end(cache_key)
        while len(_CACHE) > MAX_SESSIONS:
            _CACHE.popitem(last=False)
        # Hand back a copy: the caller reads it unlocked while another request may extend the entry.
        return entry.copy()


def stats() -> dict:
    return dict(_STATS, sessions=len(_CACHE))


def forget(session_id: Optional[str] = None) -> None:
    """Drop what is kept for one conversation, or for all of them (tests)."""
    everything = session_id is None
    with _LOCK:
        for key in [key for key in _CACHE if everything or key[0] == str(session_id)]:
            del _CACHE[key]
