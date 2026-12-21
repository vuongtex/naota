"""What a chat turn did to the brain's memory, shown right under the answer.

Memory is managed from chat now (it left the settings column), so two guards keep it honest:

- **Receipt.** When a turn saves, changes or forgets a memory, one short line goes under its answer
  ("Đã nhớ: ... · Hoàn tác"). The owner sees what was kept as soon as it is kept and can take it
  back with a tap. The line rides in a hidden `<!-- NAOTA_NHO: {...} -->` block inside a message
  stored through `push_to_chat`, which is why it comes back after a refresh (dashboard/chat-nho.js).
- **No empty claims.** An answer that says "đã nhớ", "đã quên" or "đã thu hồi" while no memory file
  changed and no memory tool logged a write gets a plain factual line under it, the same treatment
  an empty "xong em báo" gets (`background_status`). Weaker models tend to report success without
  ever calling the tool.

The files are the judge: `memory/` is scanned once before the turn and once after it. Writes kept
outside those files (agent lessons in the lesson store) arrive through `memory_control.note_change`.
"""

import contextlib
import json
import os
import re
import time
from pathlib import Path

import lang
import lang_registry
import lexicon
import localefmt
import memory_control

# Chat transcripts and run logs are touched on every turn; they are records, not memory.
SKIP_DIRS = ('conversations', 'runs')
MAX_ITEMS = 5

_FACTS_DIR = 'facts/'
_WATCHED_EXTENSIONS = ('.md', '.json')
_ACTS = ('new', 'updated', 'forgot')
_MAX_FIELD_CHARS = 120
_MAX_TITLE_CHARS = 80
# A fact saved from chat carries `source: chat <date> (<start of the chat id>)`.
_CHAT_ID_IN_SOURCE = re.compile(r'\(([0-9A-Za-z_-]{6,})\)\s*$')

_LABEL_BY_ACT = {
    'new': ('Đã nhớ: ', 'Remembered: '),
    'forgot': ('Đã quên: ', 'Forgot: '),
    'updated': ('Đã cập nhật: ', 'Updated: '),
}


def _memory_files(root):
    """(posix path under `root`, absolute path) of every memory file, walked in sorted order."""
    if root.is_dir():
        # os.walk lets the log folders be pruned before they are entered; rglob used to visit every
        # daily log in conversations/ and stat each one just to discard it, slow on a synced drive.
        for folder, subdirs, names in os.walk(root):
            subdirs[:] = sorted(name for name in subdirs if name not in SKIP_DIRS)
            here = Path(folder)
            for name in sorted(names):
                path = here / name
                if path.suffix in _WATCHED_EXTENSIONS and path.is_file():
                    yield path.relative_to(root).as_posix(), path


def _names_fact(rel):
    return rel.startswith(_FACTS_DIR) and rel.endswith('.md')


def _slug_of(rel):
    return rel.removeprefix(_FACTS_DIR).removesuffix('.md')


def _stamps(root, facts_only=False):
    """Modification time (ns) per memory file; a file that disappears during the scan is left out."""
    stamps = {}
    for rel, path in _memory_files(root):
        if facts_only and not _names_fact(rel):
            continue
        with contextlib.suppress(OSError):
            stamps[rel] = path.stat().st_mtime_ns
    return stamps


def snapshot(mem_dir):
    """{files: {relpath: mtime}, titles, t0}. Cheap: one stat per memory file."""
    root = Path(mem_dir)
    files = _stamps(root)
    titles = memory_control._index_titles(root)
    return {'files': files, 'titles': titles, 't0': time.time()}


def _display_title(root, slug, index_titles):
    """The fact's index title, else the first non-blank body line (80 chars), else the slug."""
    from_index = index_titles.get(slug)
    if from_index:
        return index_titles[slug]
    try:
        text = (root / 'facts' / f'{slug}.md').read_text(encoding='utf-8')
    except OSError:
        return slug
    body = memory_control._split(text)[1]
    for line in body.splitlines():
        if line.strip():
            return line.strip()[:_MAX_TITLE_CHARS] or slug
    return slug


def _frontmatter(path):
    try:
        meta = memory_control._read(path.read_text(encoding='utf-8'))[0]
    except (OSError, ValueError):
        return {}
    return meta or {}


def _written_elsewhere(root, rel, stamp_ns, chat):
    """True when another chat, or background work, wrote this memory while the turn ran.

    The `source` field names the chat it came from by the first 8 characters of its id. A memory
    without such a source counts as someone else's only when one of the brain's background writers
    was running at the moment it changed.
    """
    source = str(_frontmatter(root / rel).get('source') or '')
    found = _CHAT_ID_IN_SOURCE.search(source) if source.startswith('chat ') else None
    if found and chat:
        return not str(chat).startswith(found.group(1))
    try:
        busy = memory_control.background_at(str(root), stamp_ns / 1e9)
    except Exception:  # noqa: BLE001 - when this cannot be decided the memory goes to this turn
        return False
    return bool(busy)


def facts_diff(snap, mem_dir, chat=''):
    """Facts that were saved (new), changed (updated) or forgotten in the turn: [{slug, title, act}].

    `chat` is the id of this turn's chat; memories another chat wrote meanwhile are left out.
    """
    if not snap:
        return []
    root = Path(mem_dir)
    before = {rel: ns for rel, ns in snap.get('files', {}).items() if _names_fact(rel)}
    after = _stamps(root, facts_only=True)
    index_titles = memory_control._index_titles(root)
    items = []
    for rel in sorted(after):
        stamp = after[rel]
        if before.get(rel) == stamp or _written_elsewhere(root, rel, stamp, chat):
            continue
        slug = _slug_of(rel)
        act = 'updated' if rel in before else 'new'
        items.append({'slug': slug, 'title': _display_title(root, slug, index_titles), 'act': act})
    old_titles = snap.get('titles') or {}
    for rel in sorted(before.keys() - after.keys()):
        slug = _slug_of(rel)
        items.append({'slug': slug, 'title': old_titles.get(slug) or slug, 'act': 'forgot'})
    return items[:MAX_ITEMS]


def changed(snap, mem_dir):
    """Did the memory change during the turn, either on disk or through a write a tool noted?"""
    # Without a snapshot nothing can be proven either way, so the answer is never accused.
    if not snap:
        return True
    root = Path(mem_dir)
    if _stamps(root) != snap.get('files', {}):
        return True
    return memory_control.changed_since(root, float(snap.get('t0') or 0))


# Receipt


def _act_or_updated(act):
    return act if act in _ACTS else 'updated'


def _short(value):
    return str(value or '')[:_MAX_FIELD_CHARS]


def receipt_block(items, brain_key):
    """Hidden block the dashboard turns into the receipt line with its undo button."""
    rows = []
    for item in items:
        slug, title = _short(item.get('slug')), _short(item.get('title'))
        rows.append({'slug': slug, 'title': title, 'act': _act_or_updated(item.get('act'))})
    payload = json.dumps({'brain': str(brain_key or ''), 'items': rows}, ensure_ascii=False)
    # A "-->" inside the JSON would end the HTML comment early.
    safe = payload.replace('-->', '- ->')
    return f'<!-- NAOTA_NHO: {safe} -->'


def receipt_text(items):
    """Readable line shown with the hidden block, for channels and screen readers without it."""
    pieces = []
    for item in items:
        label_vi, label_en = _LABEL_BY_ACT[_act_or_updated(item.get('act'))]
        pieces.append(localefmt.chu(label_vi, label_en) + str(item.get('title') or ''))
    return ' · '.join(pieces)


# Empty claims


def _claim_patterns(text):
    """MEMORY_CLAIM patterns for the answer's language, or from every lexicon when it has none."""
    code = lang_registry.chuan_hoa('') or lang.detect(text or '')[0]
    own = lexicon.get(code)
    if own is not None:
        return own.MEMORY_CLAIM
    loaded = (lexicon.get(each) for each in lexicon.ma_list())
    modules = [module for module in loaded if module is not None]
    return tuple(entry for module in modules for entry in module.MEMORY_CLAIM)


def detect_claim(text):
    """Name of the "remembered / forgot / revoked" pattern an answer contains, or ""."""
    # The promise check normalises and drops code the same way, so both look at the same text.
    import background_status

    raw = str(text or '')
    if not raw.strip():
        return ''
    without_code = background_status._CODE_FENCE.sub(' ', raw)
    without_code = background_status._INLINE_CODE.sub(' ', without_code)
    folded = background_status._norm(without_code)
    for name, pattern in _claim_patterns(raw):
        if pattern.search(folded):
            return name
    return ''


def claim_note():
    vietnamese = (
        '⚠ Câu trả lời trên nói đã nhớ hoặc đã quên, nhưng trí nhớ của brain này không đổi gì. Nhắn lại '
        '"nhớ giúp: ..." hoặc "quên ..." để làm thật.'
    )
    english = (
        "⚠ I just said I remembered or forgot something, but this brain's memory did not change. "
        'Say "remember: ..." or "forget ..." again and I will really do it.'
    )
    return localefmt.chu(vietnamese, english)
