"""What the "Details" window of a Store pack shows: what it adds and which tools it brings.

Everything is read from the pack's own files (or the app catalog for a bundled connector). No pack
code runs here. The level next to a tool is the lightest run mode that may call it; the hub and the
plugin host stay the ones that decide at call time.
"""

from __future__ import annotations

import ast
import contextlib
from pathlib import Path

import mcp_catalog
import pack_install
import pack_vault
import packs
import plugin_install
import plugins_host

# Tool class of a connector -> run mode, the same three words the Plugins page uses.
_CLASS_MODE = {'read': 'readonly', 'write': 'safe', 'danger': 'full'}


def connector_tools(connector: dict) -> list:
    """The tools a connector names one by one. Patterns such as `*delete*` name no real tool, so
    they are left out; the full list only exists once the service is connected."""
    named: dict = {}
    for names in (connector.get('tool_meta') or {}).values():
        for name in names if isinstance(names, list) else []:
            named.setdefault(str(name), None)
    for name in connector.get('call_rules') or {}:
        named.setdefault(str(name), None)
    return [
        {'name': name, 'level': _CLASS_MODE.get(mcp_catalog.classify(connector, name), 'full')}
        for name in named
        if name and '*' not in name
    ]


def _op_levels(sources: dict) -> dict:
    """{tool: highest level among its `op_modes`}. A tool that reads by default but can also write or
    send through one of its operations must not be shown as read only."""
    found = {}
    for text in sources.values():
        with contextlib.suppress(SyntaxError, ValueError):
            for call in ast.walk(ast.parse(text)):
                if not plugin_install._is_register_tool(call):
                    continue
                given = {item.arg: item.value for item in call.keywords if item.arg}
                name = given.get('name') or (call.args[0] if call.args else None)
                name = plugin_install._string_constant(name)
                modes = given.get('op_modes')
                if name and isinstance(modes, ast.Dict):
                    levels = [plugin_install._string_constant(value) or '' for value in modes.values]
                    found[name] = plugins_host._highest_level(*levels)
                elif name and modes is not None:
                    found[name] = 'full'  # built elsewhere in the code: assume the most
    return found


def _plugin_tools(folder: Path) -> list:
    manifest = plugins_host._read_manifest(folder)[0] or {}
    sources = plugin_install._list_files(folder)[2]
    by_op = _op_levels(sources)
    return [
        {
            'name': tool['name'],
            'level': plugins_host._highest_level(tool['min_mode'], by_op.get(tool['name'], '')),
        }
        for tool in plugin_install.declared_tools(manifest, sources)
    ]


def _connector_block(connector: dict) -> dict:
    name = connector.get('name')
    label = packs._chon(name, 'vi') if isinstance(name, dict) else str(name or '')
    return {'name': label or str(connector.get('id') or ''), 'tools': connector_tools(connector)}


def _of_folder(pid: str) -> dict:
    folder = packs.PACKS_DIR / pid
    manifest = pack_install._manifest(folder)
    provides = manifest.get('provides') or {}
    adds = pack_vault.liet_ke(folder)
    groups = []
    for rel in provides.get('connectors') or []:
        connector, _problem = packs._read_pack_connector(folder, rel)
        if connector:
            groups.append(_connector_block(connector))
    adds['connectors'] = [group['name'] for group in groups]
    adds['plugins'] = pack_install._plugin_folders(folder)
    for slug in adds['plugins']:
        tools = []
        with contextlib.suppress(OSError):
            tools = _plugin_tools(folder / 'plugins' / slug)
        groups.append({'name': slug, 'tools': tools})
    adds['channels'] = [Path(str(rel)).stem for rel in provides.get('channels') or []]
    return {
        'ok': True,
        'id': pid,
        'installed': True,
        'license': str(manifest.get('license') or ''),
        'homepage': str(manifest.get('homepage') or ''),
        'adds': adds,
        'groups': groups,
    }


def detail(pid: str) -> dict:
    """Contents of an installed pack or a bundled connector. `installed: False` means this machine
    has no files of it, so only what the Store published can be shown."""
    pid = str(pid or '').strip()
    if packs._ID_RE.match(pid) and (packs.PACKS_DIR / pid).is_dir():
        return _of_folder(pid)
    bundled = (mcp_catalog.tat_ca() or {}).get(pid)
    if bundled:
        block = _connector_block(bundled)
        adds = {'connectors': [block['name']]}
        return {'ok': True, 'id': pid, 'installed': True, 'adds': adds, 'groups': [block]}
    return {'ok': True, 'id': pid, 'installed': False, 'adds': {}, 'groups': []}
