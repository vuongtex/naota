"""Show under an answer what a chat turn did to the brain's memory.

Memory is no longer listed in the settings column; it is managed from chat. Two checks keep that
trustworthy:

- **A receipt.** When a turn saves, changes or forgets a memory, one short line appears under the
  answer ("Đã nhớ: ... · Hoàn tác"), so the owner sees what Naota keeps right when it keeps it and
  can undo it with one tap. The line is a hidden block (`<!-- NAOTA_NHO: {...} -->`) inside a
  message stored by `push_to_chat`, so a refresh draws it again (dashboard/chat-nho.js).
- **No hollow claims.** An answer saying "đã nhớ", "đã quên" or "đã thu hồi" while the memory did
  not change and no memory tool wrote anything gets one factual line underneath, just like a hollow
  "xong em báo" (`background_status`). Weak models report success without calling the tool.

The files are the source of truth: one snapshot of `memory/` before the turn, one after.
`memory_control.note_change` covers writes kept outside those files (agent lessons in the lesson
store).
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

import lang as lang_mod
import lang_registry
import lexicon
import localefmt
import memory_control as MC

SKIP_DIRS = ('conversations', 'runs')  # chat and run logs change every turn and are not memory
MAX_ITEMS = 5

_FACTS = 'facts/'
_KEPT_SUFFIXES = ('.md', '.json')
_ACTS = ('new', 'updated', 'forgot')
_FIELD_MAX = 120
_CHAT_SOURCE_ID = re.compile(r'\(([0-9A-Za-z_-]{6,})\)\s*$')


def _walk(mem: Path):
    """(relative posix path, path) of every memory file, skipping the log folders."""
    if not mem.is_dir():
        return
    # Pruning os.walk avoids what rglob did: descend into conversations/ (a log per day, forever)
    # and stat every file just to discard it, which is the slow part on a synced drive.
    for folder, subfolders, names in os.walk(mem):
        subfolders[:] = sorted(sub for sub in subfolders if sub not in SKIP_DIRS)
        here = Path(folder)
        for name in sorted(names):
            path = here / name
            if path.suffix in _KEPT_SUFFIXES and path.is_file():
                yield path.relative_to(mem).as_posix(), path


def _mtimes(mem: Path, only_facts: bool = False) -> Dict[str, int]:
    stamps = {}
    for rel, path in _walk(mem):
        if only_facts and not _is_fact(rel):
            continue
        try:
            stamps[rel] = path.stat().st_mtime_ns
        except OSError:
            pass
    return stamps


def _is_fact(rel: str) -> bool:
    return rel.startswith(_FACTS) and rel.endswith('.md')


def _slug_of(rel: str) -> str:
    return rel[len(_FACTS) : -len('.md')]


def snapshot(mem_dir) -> dict:
    """{files: {relpath: mtime}, titles, t0}; cheap, one stat per memory file."""
    mem = Path(mem_dir)
    return {'files': _mtimes(mem), 'titles': MC._index_titles(mem), 't0': time.time()}


def _title(mem: Path, slug: str, titles: Dict[str, str]) -> str:
    known = titles.get(slug)
    if known:
        return known
    try:
        text = (mem / 'facts' / f'{slug}.md').read_text(encoding='utf-8')
    except OSError:
        return slug
    body = MC._split(text)[1]
    for line in body.splitlines():
        if line.strip():
            return line.strip()[:80] or slug
    return slug


def _someone_elses(mem: Path, rel: str, mtime_ns: int, chat: str) -> bool:
    """True for a memory written by another chat or by background work while this turn ran.

    Its `source` names the chat it came from ("chat <date> (<first 8 of the id>)"). A memory with
    no such source counts as someone else's when a background writer of the brain ran as it changed.
    """
    try:
        meta = MC._read((mem / rel).read_text(encoding='utf-8'))[0] or {}
    except (OSError, ValueError):
        meta = {}
    source = str(meta.get('source') or '')
    found = _CHAT_SOURCE_ID.search(source) if source.startswith('chat ') else None
    if found and chat:
        return not str(chat).startswith(found.group(1))
    try:
        return bool(MC.background_at(str(mem), mtime_ns / 1e9))
    except Exception:  # noqa: BLE001 - unknown is treated as this turn's, as before
        return False


def facts_diff(snap: Optional[dict], mem_dir, chat: str = '') -> List[dict]:
    """Memories saved (new), changed (updated) or forgotten during the turn: [{slug, title, act}].

    `chat` is this turn's chat id, so a memory some other chat wrote meanwhile is not listed.
    """
    if not snap:
        return []
    mem = Path(mem_dir)
    before = {rel: stamp for rel, stamp in snap.get('files', {}).items() if _is_fact(rel)}
    after = _mtimes(mem, only_facts=True)
    titles = MC._index_titles(mem)
    items = []
    for rel in sorted(after):
        if rel in before and after[rel] == before[rel]:
            continue
        if _someone_elses(mem, rel, after[rel], chat):
            continue
        slug = _slug_of(rel)
        act = 'updated' if rel in before else 'new'
        items.append({'slug': slug, 'title': _title(mem, slug, titles), 'act': act})
    old_titles = snap.get('titles') or {}
    for rel in sorted(set(before) - set(after)):
        slug = _slug_of(rel)
        items.append({'slug': slug, 'title': old_titles.get(slug) or slug, 'act': 'forgot'})
    return items[:MAX_ITEMS]


def changed(snap: Optional[dict], mem_dir) -> bool:
    """Whether anything in the memory changed during the turn (files, or a write the tools noted)."""
    if not snap:
        return True  # without a snapshot nothing can be proven, so never accuse
    mem = Path(mem_dir)
    if _mtimes(mem) != snap.get('files', {}):
        return True
    return MC.changed_since(mem, float(snap.get('t0') or 0))


# ---- the receipt ----


def receipt_block(items: List[dict], brain_key: str) -> str:
    entries = []
    for item in items:
        act = item.get('act')
        entries.append(
            {
                'slug': str(item.get('slug') or '')[:_FIELD_MAX],
                'title': str(item.get('title') or '')[:_FIELD_MAX],
                'act': act if act in _ACTS else 'updated',
            }
        )
    payload = json.dumps({'brain': str(brain_key or ''), 'items': entries}, ensure_ascii=False)
    # A literal "-->" inside the JSON would end the HTML comment early.
    return '<!-- NAOTA_NHO: ' + payload.replace('-->', '- ->') + ' -->'


def receipt_text(items: List[dict]) -> str:
    """The visible line under the hidden block, for channels without it and for screen readers."""
    lines = []
    for item in items:
        act = item.get('act')
        if act == 'new':
            label = localefmt.chu('Đã nhớ: ', 'Remembered: ')
        elif act == 'forgot':
            label = localefmt.chu('Đã quên: ', 'Forgot: ')
        else:
            label = localefmt.chu('Đã cập nhật: ', 'Updated: ')
        lines.append(label + str(item.get('title') or ''))
    return ' · '.join(lines)


# ---- hollow claims ----


def _patterns(text: str):
    language = lang_registry.chuan_hoa('') or lang_mod.detect(text or '')[0]
    chosen = lexicon.get(language)
    if chosen is not None:
        return chosen.MEMORY_CLAIM
    merged = []
    for code in lexicon.ma_list():
        module = lexicon.get(code)
        if module is not None:
            merged.extend(module.MEMORY_CLAIM)
    return tuple(merged)


def detect_claim(text: str) -> str:
    """Name of the "I remembered / forgot / revoked it" pattern found in an answer, or ""."""
    import background_status as BS  # same normalising and code stripping as the promise check

    raw = str(text or '')
    if not raw.strip():
        return ''
    without_code = BS._INLINE_CODE.sub(' ', BS._CODE_FENCE.sub(' ', raw))
    normalised = BS._norm(without_code)
    for name, pattern in _patterns(raw):
        if pattern.search(normalised):
            return name
    return ''


def claim_note() -> str:
    return localefmt.chu(
        '⚠ Câu trả lời trên nói đã nhớ hoặc đã quên, nhưng trí nhớ của brain này không đổi gì. Nhắn lại '
        '"nhớ giúp: ..." hoặc "quên ..." để làm thật.',
        "⚠ I just said I remembered or forgot something, but this brain's memory did not change. "
        'Say "remember: ..." or "forget ..." again and I will really do it.',
    )
