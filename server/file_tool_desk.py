"""Hands Naota's guards, readers and restore points to the five file tools (file_tools.py).

The hub gives one `kit` per tool list: the brain, the pinned folders, the level of the turn and
whether a customer bot is asking. The tools themselves know nothing of the rest of Naota.
"""

import asyncio
import contextlib
import contextvars
from pathlib import Path

import doc_text
import mcp_catalog
import memory_control
import secret_guard
import team_gate
import undo_desk
from file_tools import DRAFT, FULL, READ_ONLY, TOOLS, FileTools, Turn

TOOLBOX = FileTools()  # one for the server: it remembers what each chat has read
_LEVEL = {'readonly': READ_ONLY, 'safe': DRAFT, 'full': FULL}

# The tool loop of an API engine cuts the middle out of a longer answer. An app that calls the hub
# over HTTP does not, and always got this much of a long note.
LOOP_CAP = 60_000
HTTP_CAP = 100_000
answer_cap: contextvars.ContextVar = contextvars.ContextVar('naota_file_answer_cap', default=LOOP_CAP)


def pinned(workspace_root) -> list:
    """The pinned folders of a chat as a list, first one first; one path or none is fine too."""
    if isinstance(workspace_root, (str, Path)):
        workspace_root = [workspace_root]
    return [folder for folder in workspace_root or () if folder]


def _sealed(path) -> str:
    hit = secret_guard.check_text(str(path))
    return secret_guard.refusal(hit) if hit else ''


def _yaml(text):
    import fastyaml

    return fastyaml.safe_load(text)


def _approve(tool, args, action):
    return team_gate.hub_check(tool, dict(args or {}), action)


def _turn(kit) -> Turn:
    from mcp_hub import _vung_nhan_file, hide_hub_token

    gated = kit.mode == team_gate.HUB_MODE
    checkpoint = touched = None
    if kit.coding_sid:
        checkpoint, touched = undo_desk.desk().hooks(kit.coding_sid, kit.roots)
    learning = True
    with contextlib.suppress(Exception):
        learning = memory_control.learning_enabled(Path(kit.vault_root) / 'memory')
    return Turn(
        brain=str(kit.vault_root),
        pick=undo_desk.pick,
        sealed=_sealed,
        secret=secret_guard.holds_secrets,
        note_sealed=secret_guard.note_blocked,
        workspaces=kit.roots,
        session=kit.coding_sid,
        level=_LEVEL[mcp_catalog.effective_perm('full', kit.mode)],
        is_bot=bool(kit.for_bot),
        uploads=str(_vung_nhan_file() or '') or None,
        allow_uploads=bool(kit.staging),
        protected=team_gate.protected_rel,
        approve=_approve if gated else None,
        memory_files=(memory_control.LEARNING, memory_control.FORGOTTEN),
        memory_off=not learning,
        mask=hide_hub_token,
        read_document=doc_text.extract,
        document_types=doc_text.SUFFIXES,
        yaml_load=_yaml,
        checkpoint=checkpoint,
        touched=touched,
        answer_cap=answer_cap.get(),
    )


def _caller(kit, name):
    async def call(args):
        # Finding the real place of every folder reads the disk, so not on the shared loop.
        turn = await asyncio.to_thread(_turn, kit)
        return await TOOLBOX.call(name, turn, args)

    return call


def register(kit) -> None:
    """Put the five tools on the hub's tool list."""
    for name, writes, description, schema in TOOLS:
        kit.register(
            name,
            description,
            schema['properties'],
            schema['required'],
            _caller(kit, name),
            effect='write' if writes else 'read',
        )
