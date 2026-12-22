"""Receipt of the capabilities one chat turn created, edited or removed, with Undo on new ones.

A chat turn may schedule reminders, write loops and create agents, workflows or skills. Memory
has its own receipt (memory_receipt.py); every other kind is handled here:

    kind       stored in
    reminder   Naota/reminders.json (pending entries only)
    loop       Naota/loops/<slug>.md
    agent      agents/<slug>.md
    workflow   workflows/<slug>.md
    skill      skills/<slug>/SKILL.md

The disk is the witness, not what the model says it did: a snapshot is taken before the turn and
compared with one taken after. The outcome rides in a hidden `<!-- NAOTA_DOI: {...} -->` block in a
message stored through `push_to_chat`, so dashboard/chat-doi.js can redraw it after a refresh.
Undo goes through each kind's usual route (cancel the reminder, delete the loop, agent, workflow
or skill). Edited items get no Undo, because putting the old text back would need a copy the
snapshot never took.

Since the snapshot covers the whole brain, it also sees loops, reminders and Kanban jobs that run
while the chat turn is in progress. One time a background order flow added a payment reminder
mid-chat and that unrelated chat announced "Đã tạo lịch". A change therefore counts for the turn
only when no one else can claim it: a schedule or loop bound to another dashboard chat belongs to
that chat, and whatever showed up while the brain had background work going
(memory_control.background_writer) belongs to that work. A reminder that fired or was paused was
not removed by the turn either.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import localefmt

MAX_ITEMS = 6
KINDS = ('reminder', 'loop', 'agent', 'workflow', 'skill')
ACTS = ('new', 'updated', 'removed')
TITLE_LIMIT = 120
_NAME_LINE = re.compile(r'^name:\s*(.+?)\s*$', re.M)
_OWNER_LINE = re.compile(r'^owner_chat:\s*(.*?)\s*$', re.M)

# File-based kinds: kind -> (folders below the brain root, glob used by the snapshot).
_FILE_KINDS = {
    'loop': (('Naota', 'loops'), '*.md'),
    'agent': (('agents',), '*.md'),
    'workflow': (('workflows',), '*.md'),
    'skill': (('skills',), '*/SKILL.md'),
}

# Wording of receipt_text, each as (Vietnamese, English).
_KIND_WORDS = {
    'reminder': ('lịch', 'schedule'),
    'loop': ('việc lặp', 'loop'),
    'agent': ('cộng sự', 'assistant'),
    'workflow': ('quy trình', 'workflow'),
    'skill': ('kỹ năng', 'skill'),
}
_ACT_WORDS = {
    'new': ('Đã tạo', 'Created'),
    'removed': ('Đã gỡ', 'Removed'),
    'updated': ('Đã sửa', 'Edited'),
}


def _kind_path(root: Path, kind: str, slug: str) -> Path | None:
    """Path of the file behind one capability; None for reminders, which have no file."""
    if kind == 'skill':
        return root / 'skills' / slug / 'SKILL.md'
    if kind in _FILE_KINDS:
        folders, _glob = _FILE_KINDS[kind]
        return root.joinpath(*folders) / f'{slug}.md'
    return None


def _file_slug(item: Path) -> str:
    return item.parent.name if item.name == 'SKILL.md' else item.stem


def _slug_stamps(folder: Path, pattern: str) -> dict[str, int]:
    """Map each capability slug found in `folder` to its file's mtime in nanoseconds."""
    seen: dict[str, int] = {}
    if folder.is_dir():
        for item in folder.glob(pattern):
            slug = _file_slug(item)
            if slug.startswith('.') or not item.is_file():
                continue
            try:
                seen[slug] = item.stat().st_mtime_ns
            except OSError:
                pass
    return seen


def _reminder_list(root: Path) -> list | None:
    """Raw reminder entries from reminders.json, or None if the file is missing or not JSON."""
    store = root / 'Naota' / 'reminders.json'
    try:
        data = json.loads(store.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return (data or {}).get('reminders', [])


def _pending_labels(root: Path) -> dict[str, str]:
    """Short label of every reminder still waiting to fire, keyed by its id."""
    labels: dict[str, str] = {}
    entries = _reminder_list(root)
    for entry in () if entries is None else entries:
        if entry.get('status') == 'pending' and entry.get('id'):
            label = entry.get('label') or entry.get('text') or ''
            labels[str(entry.get('id'))] = str(label)[:TITLE_LIMIT]
    return labels


def _reminders_by_id(root: Path) -> dict[str, dict]:
    entries = _reminder_list(root)
    if entries is None:
        entries = ()
    return {str(e.get('id')): e for e in entries if isinstance(e, dict) and e.get('id')}


def _unquote(value: str) -> str:
    return value.strip().strip('"\'')


def _read_head(path: Path, size: int) -> str | None:
    """First `size` characters of a text file, None when it cannot be read."""
    try:
        text = path.read_text(encoding='utf-8')
    except OSError:
        return None
    return text[:size]


def _front_value(pattern, head: str | None) -> str | None:
    """Unquoted value of the first frontmatter line `pattern` matches in `head`, or None."""
    hit = pattern.search(head) if head is not None else None
    return _unquote(hit.group(1)) if hit else None


def _owner_chat(root: Path, kind: str, slug: str) -> str:
    """Chat a loop reports back to (`owner_chat`); '' for a loop without one and for other kinds."""
    if kind == 'loop':
        head = _read_head(root / 'Naota' / 'loops' / f'{slug}.md', 3000)
        return _front_value(_OWNER_LINE, head) or ''
    return ''


def _modified_at(root: Path, kind: str, slug: str) -> float:
    target = _kind_path(root, kind, slug)
    try:
        return target.stat().st_mtime if target is not None else 0.0
    except OSError:
        return 0.0


def _during_background_work(root: Path, ts: float) -> bool:
    """Ask memory_control whether background work ran at `ts`; any failure means it did not."""
    if ts:
        try:
            import memory_control

            return memory_control.background_at(root, ts)
        except Exception:  # noqa: BLE001
            pass
    return False


def _owned_elsewhere(root: Path, chat: str, item_chat, ts: float) -> bool:
    """Whether the change belongs to another chat or to background work rather than this turn."""
    tied_to = str(item_chat or '').strip()
    if chat and tied_to == chat:
        return False
    if chat and tied_to.startswith('web:'):
        return True
    return _during_background_work(root, ts)


def _file_change_is_foreign(root: Path, chat: str, kind: str, slug: str) -> bool:
    reports_to = _owner_chat(root, kind, slug)
    when = _modified_at(root, kind, slug)
    return _owned_elsewhere(root, chat, reports_to, when)


def snapshot(brain_root) -> dict:
    """Light view of the brain: pending reminders plus one stat per capability file."""
    root = Path(brain_root)
    view = {'reminder': _pending_labels(root)}
    view.update(
        (kind, _slug_stamps(root.joinpath(*folders), glob))
        for kind, (folders, glob) in _FILE_KINDS.items()
    )
    return view


def _display_name(root: Path, kind: str, slug: str) -> str:
    """Frontmatter `name:` of the capability file, falling back to the slug."""
    target = _kind_path(root, kind, slug)
    head = None if target is None else _read_head(target, 2000)
    if head is None:
        return slug
    name = _front_value(_NAME_LINE, head)
    return (slug if name is None else name)[:TITLE_LIMIT]


def _item(kind: str, key: str, title: str, act: str) -> dict:
    return {'kind': kind, 'id': key, 'title': title, 'act': act}


def _added_or_edited(
    root: Path, chat: str, kind: str, key: str, old: dict, new: dict, reminders: dict
):
    """Receipt entry for a key that exists after the turn; None if unchanged or someone else's."""
    fresh = key not in old
    if kind == 'reminder':
        if not fresh:
            return None
        info = reminders.get(key) or {}
        born = float(info.get('created_at') or 0)
        if _owned_elsewhere(root, chat, info.get('chat_id'), born):
            return None
        return _item(kind, key, new[key] or key, 'new')
    if not fresh and new[key] == old[key]:
        return None
    if _file_change_is_foreign(root, chat, kind, key):
        return None
    label = _display_name(root, kind, key)
    return _item(kind, key, label or key, 'new') if fresh else _item(kind, key, label, 'updated')


def _removed(root: Path, chat: str, kind: str, key: str, reminders: dict, old_title: str):
    """Receipt entry for a key missing after the turn; None when it only left the pending list."""
    if kind == 'reminder':
        info = reminders.get(key)
        # Firing (done, failed) or pausing also takes a reminder off the pending list. Only a
        # cancel or delete is a removal, and only if no other chat owns that reminder.
        if info is not None:
            if info.get('status') != 'cancelled':
                return None
            if _owned_elsewhere(root, chat, info.get('chat_id'), 0.0):
                return None
        return _item(kind, key, old_title or key, 'removed')
    return _item(kind, key, key, 'removed')


def diff(before: dict | None, brain_root, chat: str = '') -> list[dict]:
    """Items {kind, id, title, act: new|updated|removed} for this turn, at most MAX_ITEMS.

    `chat` names the turn's own chat (`web:<session id>`). Changes bound to a different chat, or
    made while background work was running in the brain, are left out (see the module note)."""
    if not before:
        return []
    root = Path(brain_root)
    after = snapshot(root)
    chat = str(chat or '').strip()
    reminders = _reminders_by_id(root)
    found: list[dict] = []
    for kind in KINDS:
        was, now = before.get(kind) or {}, after.get(kind) or {}
        candidates = [_added_or_edited(root, chat, kind, k, was, now, reminders) for k in now]
        gone = [k for k in was if k not in now]
        candidates += [_removed(root, chat, kind, k, reminders, was[k]) for k in gone]
        found.extend(c for c in candidates if c is not None)
    return found[:MAX_ITEMS]


def _compact(item: dict) -> dict:
    act = item['act'] if item.get('act') in ACTS else 'updated'
    return _item(
        item['kind'],
        str(item['id'])[:TITLE_LIMIT],
        str(item.get('title') or '')[:TITLE_LIMIT],
        act,
    )


def receipt_block(items: list[dict], brain_key: str) -> str:
    """Hidden comment block that the dashboard renders as receipt lines with Undo buttons."""
    body = {'brain': str(brain_key or ''), 'items': [_compact(it) for it in items]}
    # Break up any "-->" so the JSON cannot end the HTML comment too soon.
    encoded = json.dumps(body, ensure_ascii=False).replace('-->', '- ->')
    return f'<!-- NAOTA_DOI: {encoded} -->'


def _receipt_line(item: dict) -> str:
    kind = item['kind']
    noun_vi, noun_en = _KIND_WORDS.get(kind, (kind, kind))
    act_vi, act_en = _ACT_WORDS.get(item['act'], _ACT_WORDS['updated'])
    label = str(item.get('title') or item.get('id') or '')
    return localefmt.chu(f'{act_vi} {noun_vi}: {label}', f'{act_en} {noun_en}: {label}')


def receipt_text(items: list[dict]) -> str:
    """Plain line under the hidden block, for channels that cannot render it (Telegram) and for
    screen readers."""
    return ' · '.join(_receipt_line(it) for it in items)
