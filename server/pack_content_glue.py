"""Wiring between the app and `pack_content`, the part of a Store pack that lives inside brains.

`pack_content` imports nothing of the app. This file hands it the shared text normaliser (the one
the system skills are hashed with, so ledgers already on customers' machines keep matching), the
front matter reader, the language picker, the skill name check and the model picker for assistants.
"""

from __future__ import annotations

import sys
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


def content() -> PackContent:
    """The unit, bound to the state folder in use right now."""
    return PackContent(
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
