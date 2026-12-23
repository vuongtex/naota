"""Wiring between the app and `pack_content`, the part of a Store pack that lives inside brains.

`pack_content` imports nothing of the app. This file hands it the shared text normaliser (the one
the system skills are hashed with, so ledgers already on customers' machines keep matching), the
front matter reader, the language picker, the skill name check and the model picker for assistants.
"""

from __future__ import annotations

import json
import ntpath
import os
import posixpath
import sys
import threading
import uuid
from pathlib import Path

import fastyaml
import localefmt
import system_sync
from config import STATE_DIR
from pack_content import PackContent

# Folder that holds `packs-state/`. Tests point it at a scratch folder.
DATA_DIR = STATE_DIR

# Set by main: (assistant file, model fields to keep) gives the file a model this machine can run.
AGENT_MODEL_HOOK = None


def _normalise(text: str) -> str:
    """The text form behind every stored hash.

    Ledgers on customers' machines were hashed from files opened as text, where a lone carriage
    return (every PNG has one) also counts as a line break. Without that step each skill that
    ships an image would look edited by its owner, and would never update or uninstall again.
    """
    return system_sync._norm_text(text.replace('\r\n', '\n').replace('\r', '\n'))


def _front_matter(text: str) -> dict:
    pieces = fastyaml.split_frontmatter(text)
    loaded = fastyaml.safe_load(pieces[0]) if pieces else None
    return loaded if isinstance(loaded, dict) else {}


def _skill_name_ok(name: str) -> bool:
    try:
        import skill_router

        return bool(skill_router.valid_slug(name))
    except Exception:  # noqa: BLE001 - no router, no mirror is touched
        return False


def _assign_model(agent_file: Path, keep: dict) -> None:
    hook = AGENT_MODEL_HOOK
    if hook is None:
        return
    try:
        hook(agent_file, keep)
    except Exception as exc:
        print(f'[pack agent model] {agent_file.name}: {type(exc).__name__}: {exc}', file=sys.stderr)
        raise


def ledger_file(pack_id: str) -> Path:
    """Where the record of what pack `pack_id` placed in brains is kept."""
    return Path(DATA_DIR) / 'packs-state' / f'{pack_id}.json'


# One change of a record at a time: the unit writes it, then the step below rewrites it.
_record_guard = threading.RLock()


def _is_full(where: str) -> bool:
    """A full path of either family: the record may have been written on another system."""
    return posixpath.isabs(where) or ntpath.isabs(where)


def _fill_paths(root, items) -> bool:
    changed = False
    for row in items.values() if isinstance(items, dict) else ():
        where = row.get('duong') if isinstance(row, dict) else None
        if isinstance(where, str) and where and not _is_full(where):
            row['duong'] = str(Path(str(root), where))
            changed = True
    return changed


def keep_readable_by_older_releases(pack_id: str) -> None:
    """Make every `duong` of the pack's record a full path again.

    Releases up to 1.176.0 look an item up by the full path kept there, in the per-brain part and
    in the flat `brain` / `items` pair alike; `pack_content` writes the path relative to the brain
    and reads both spellings. After a downgrade a relative path made the Store call the pack
    gone: Install was offered again, and a second install left `-2` copies behind. A record that
    cannot be read or written is left as it is: the install itself already succeeded.
    """
    target = ledger_file(pack_id)
    with _record_guard:
        try:
            body = json.loads(target.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        if not isinstance(body, dict):
            return
        per_brain = body.get('brains')
        changed = False
        for root, part in per_brain.items() if isinstance(per_brain, dict) else ():
            if root and isinstance(part, dict):
                changed |= _fill_paths(root, part.get('items'))
        if isinstance(body.get('brain'), str) and body['brain']:
            changed |= _fill_paths(body['brain'], body.get('items'))
        if not changed:
            return
        draft = target.with_name(f'.{target.name}.{uuid.uuid4().hex}.tmp')
        try:
            draft.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding='utf-8')
            os.replace(draft, target)
        except OSError as exc:
            print(f'[pack record] {pack_id}: {type(exc).__name__}: {exc}', file=sys.stderr)
        finally:
            draft.unlink(missing_ok=True)


class _Content(PackContent):
    """The unit, with the record kept readable by older releases after each change."""

    def install(self, pack_id, pack_dir, brain):
        with _record_guard:
            try:
                return super().install(pack_id, pack_dir, brain)
            finally:
                keep_readable_by_older_releases(pack_id)

    def remove(self, pack_id):
        with _record_guard:
            try:
                return super().remove(pack_id)
            finally:
                keep_readable_by_older_releases(pack_id)


def content() -> PackContent:
    """The unit, bound to the state folder in use right now."""
    return _Content(
        DATA_DIR,
        normalise=_normalise,
        read_front=_front_matter,
        say=localefmt.chu,
        skill_name_ok=_skill_name_ok,
        assign_model=_assign_model,
    )


def carried(pack_dir) -> dict:
    return PackContent.carried(pack_dir)


def holders(pack_id: str) -> list:
    """Brain folders that still hold items of the pack."""
    return list(content().status(pack_id)['brains'])


def seen_from(pack_id: str, open_root: str = '') -> dict:
    """Where the pack's items are, seen from the brain the dashboard has open.

    `other` is True when items exist but none in the open brain: the Store then offers to add
    them here. `name` and `names` are folder names, for the labels.
    """
    state = content().status(pack_id, open_root or None)
    roots = list(state['brains'])
    lead = roots[0] if roots else ''
    here = 1 if open_root and state['dang_mo'] else 0
    return {
        'brain': lead,
        'name': Path(lead).name if lead else '',
        'present': state['con'],
        'here': here,
        'other': bool(open_root and state['con'] and not here),
        'names': [Path(root).name for root in roots],
    }
