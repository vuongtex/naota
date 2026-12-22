"""Bundled plugin `naota-plugin`: build and maintain the owner's own plugins from a chat.

The problem it solves: when the owner asked for a plugin, the only way to deliver one used to be
a zip to download and upload again. API engines may only write inside the vault, and a CLI
engine cannot always reach `<NAOTA_STATE_DIR>`, so neither could drop the files where the app
looks for them. This tool does the placing for every engine. All checks, the safety ones
included, are made by `server/plugin_authoring.py`; this module only turns an op into the
matching call there.

Levels are set per op: listing and reading pass at any level, writing and deleting need `safe`,
so a read-only (`suggest`) turn is unable to change a plugin. The tool name is in
`mcp_hub.OWNER_ONLY_TOOLS`, which keeps it away from customer bots.
"""

from __future__ import annotations

import asyncio
import json

import plugin_authoring

TOOL_NAME = "naota_plugin"

DESCRIPTION = (
    "Make, read and change the owner's own plugins (native Python tools or hooks that every "
    "engine can call) right where the app loads them, so they show up on the Plugins page at "
    "once. Never give the owner a zip and never write plugin files by hand. "
    "op=list: the user plugins (slug, scope, enabled, load error) and the read-only system and "
    "pack plugins. "
    "op=read {slug}: the files of one plugin. "
    "op=write {slug, files: {relative path: text}, scope?, remove?}: create a plugin (it needs "
    "plugin.yaml and plugin.py) or update one (send only the files that changed; remove lists "
    "paths to delete). scope='global' (the default, every brain) or 'brain' (only this brain). "
    "plugin.yaml must declare the min_mode that fits what the tool does (readonly | safe = "
    "writes files | full = outside actions). Code with a syntax error is refused and nothing is "
    "written. "
    "Plugins install switched OFF: a new plugin, or an update that touches code or the declared "
    "tools, hooks or min_mode, is turned off, and only the owner can turn it on from the Plugins "
    "page; you can never enable it. Tell the owner this in your reply. "
    "op=delete {slug}: remove a plugin that this tool created and that is off; anything else "
    "the owner deletes on the Plugins page. Load the naota-builder skill for the plugin template."
)

# Every op with the level it needs. The ones above readonly change files on disk, so after a
# success the hub and the operations index are refreshed.
OP_LEVELS = {"list": "readonly", "read": "readonly", "write": "safe", "delete": "safe"}


def _scope(request: dict) -> str:
    return str(request.get("scope") or "")


def _list(request: dict, brain):
    return plugin_authoring.list_plugins(brain)


def _read(request: dict, brain):
    return plugin_authoring.read_plugin(request.get("slug"), brain, _scope(request))


def _write(request: dict, brain):
    return plugin_authoring.write_plugin(
        request.get("slug"),
        request.get("files"),
        brain,
        _scope(request) or "global",
        request.get("remove"),
    )


def _delete(request: dict, brain):
    return plugin_authoring.delete_plugin(request.get("slug"), brain, _scope(request))


_ACTIONS = {"list": _list, "read": _read, "write": _write, "delete": _delete}


def _op(request: dict) -> str:
    return str(request.get("op") or "").strip().lower()


def _perform(request: dict, vault_root: str) -> str:
    """Run one op synchronously and return the text the engine sees."""
    op = _op(request)
    action = _ACTIONS.get(op)
    if action is None:
        return f"ERROR: unknown op {op!r} (use list | read | write | delete)"
    try:
        outcome = action(request, vault_root or None)
    except plugin_authoring.AuthoringError as exc:
        return f"ERROR: {exc}"
    return json.dumps(outcome, ensure_ascii=False)


async def _handle(args, ctx) -> str:
    request = dict(args or {})
    vault_root = getattr(ctx, "vault_root", "") or ""
    reply = await asyncio.to_thread(_perform, request, vault_root)
    changed_disk = OP_LEVELS.get(_op(request), "readonly") != "readonly"
    if changed_disk and not reply.startswith("ERROR"):
        # Same order as the /plugins/toggle route: the hub cache on the loop, the index off it.
        plugin_authoring.refresh_hub()
        await asyncio.to_thread(plugin_authoring.rebuild_index, vault_root)
    return reply


def _arguments() -> dict:
    fields = {
        "op": {"type": "string", "enum": list(OP_LEVELS)},
        "slug": {
            "type": "string",
            "description": "folder name in lowercase ASCII, for example 'vat-calc'",
        },
        "scope": {
            "type": "string",
            "enum": ["global", "brain"],
            "description": (
                "write: where to install it (global by default). read/delete: which copy to use"
            ),
        },
        "files": {
            "type": "object",
            "additionalProperties": {"type": "string"},
            "description": (
                "write: {relative path: whole text}, for example "
                "{'plugin.yaml': '...', 'plugin.py': '...'}. Allowed: .py .yaml .yml .md .txt .json"
            ),
        },
        "remove": {
            "type": "array",
            "items": {"type": "string"},
            "description": "write: relative paths to drop from a plugin that already exists",
        },
    }
    return {"type": "object", "properties": fields, "required": ["op"]}


def register(ctx):
    ctx.register_tool(
        TOOL_NAME,
        DESCRIPTION,
        _handle,
        schema=_arguments(),
        min_mode="readonly",
        op_modes=dict(OP_LEVELS),
        emoji="🧩",
    )
