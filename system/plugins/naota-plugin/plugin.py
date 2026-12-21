"""Bundled plugin: `naota_plugin`, so the owner's own plugins can be made, read and edited in chat.

Before this tool, a request for a plugin ended with a zip the owner had to download and upload
again: API engines can only write inside the vault, and CLI engines may have no access to
`<NAOTA_STATE_DIR>`. The tool now puts the plugin where the app loads it, whatever the engine.
Everything that matters, safety rules included, is in `server/plugin_authoring.py`; this file
only routes each op there.

Per-op levels (`op_modes`): list and read are allowed at every level, write and delete need
`safe`, so a read-only (`suggest`) turn can never change a plugin. Only the owner gets the tool
(it is in `mcp_hub.OWNER_ONLY_TOOLS`), customer bots never see it.
"""

from __future__ import annotations

import asyncio
import json

import plugin_authoring

_DESC = (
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

_OPS = ("list", "read", "write", "delete")
_CHANGING = ("write", "delete")

_SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(_OPS)},
        "slug": {
            "type": "string",
            "description": "folder name in lowercase ASCII, for example 'vat-calc'",
        },
        "scope": {
            "type": "string",
            "enum": ["global", "brain"],
            "description": "write: where to install it (global by default). read/delete: "
            "which copy to use",
        },
        "files": {
            "type": "object",
            "additionalProperties": {"type": "string"},
            "description": "write: {relative path: whole text}, for example "
            "{'plugin.yaml': '...', 'plugin.py': '...'}. Allowed: .py .yaml .yml .md .txt .json",
        },
        "remove": {
            "type": "array",
            "items": {"type": "string"},
            "description": "write: relative paths to drop from a plugin that already exists",
        },
    },
    "required": ["op"],
}


def register(ctx):
    ctx.register_tool(
        "naota_plugin",
        _DESC,
        _run,
        schema=_SCHEMA,
        min_mode="readonly",
        op_modes={"list": "readonly", "read": "readonly", "write": "safe", "delete": "safe"},
        emoji="🧩",
    )


def _op_of(args) -> str:
    return str(args.get("op") or "").strip().lower()


def _dispatch(args: dict, vault_root: str) -> str:
    op = _op_of(args)
    brain = vault_root or None
    slug = args.get("slug")
    scope = str(args.get("scope") or "")
    try:
        if op == "list":
            result = plugin_authoring.list_plugins(brain)
        elif op == "read":
            result = plugin_authoring.read_plugin(slug, brain, scope)
        elif op == "write":
            result = plugin_authoring.write_plugin(
                slug, args.get("files"), brain, scope or "global", args.get("remove")
            )
        elif op == "delete":
            result = plugin_authoring.delete_plugin(slug, brain, scope)
        else:
            return f"ERROR: unknown op {op!r} (use list | read | write | delete)"
    except plugin_authoring.AuthoringError as exc:
        return f"ERROR: {exc}"
    return json.dumps(result, ensure_ascii=False)


async def _run(args, ctx) -> str:
    args = dict(args or {})
    vault_root = getattr(ctx, "vault_root", "") or ""
    reply = await asyncio.to_thread(_dispatch, args, vault_root)
    if reply.startswith("ERROR") or _op_of(args) not in _CHANGING:
        return reply
    # Refresh exactly like the /plugins/toggle route: hub cache on the loop, index off it.
    plugin_authoring.refresh_hub()
    await asyncio.to_thread(plugin_authoring.rebuild_index, vault_root)
    return reply
