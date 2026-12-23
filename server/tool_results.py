"""One result shaper for the whole app, and the naota_query tool the hub hands out.

result_shaping decides how a connection result reaches a model, result_store keeps the full copy for
a day, naota_query_tool reads and calculates over it. Those modules know nothing of NAOTA; this one
gives them the settings, the machine key, the catalog and the tool table.
"""

from __future__ import annotations

import contextlib
from fnmatch import fnmatch

import config
import dataset_pages
import mcp_catalog
import naota_query_tool
import result_shaping
import secrets_store
import turn_context
from result_shaping import AI

QUERY_TOOL = naota_query_tool.NAME

# Words in the size log that earlier versions, and the units beside this one, wrote for a result a
# model read: was it replaced by a stored copy? Anything else (`internal`) reached no model.
_LOGGED = {
    'compact': False, 'error': False, 'off': False, 'same': False, 'small': False,
    'preview': True, 'text_preview': True,
}


def _meaning_of(shape) -> tuple:
    return shape in _LOGGED, _LOGGED.get(shape, False)


SHAPER = result_shaping.build(
    config.STATE_DIR,
    secrets_store.encrypt_required,
    secrets_store.decrypt,
    secrets_store.encryption_available,
    lambda: config.read_settings() or {},
    _meaning_of,
)


def saving_on() -> bool:
    """The owner's switch for every saving on tool results; unreadable settings mean on."""
    return SHAPER.gate().on


def size_stats(days: int = 7) -> dict:
    """What GET /connect/result-stats answers. Reads the size log: call it on a worker thread."""
    per_token = 3.0
    with contextlib.suppress(Exception):
        runtime = config.read_settings().get('context_runtime') or {}
        per_token = max(1.0, float(runtime.get('estimate_chars_per_token') or per_token))
    return SHAPER.sizes.summary(days, saving_on(), per_token)


def keep_long_text(text: str, brain: str, tool: str, max_chars: int) -> str:
    """Store a tool's own long report and return its short form; "" when that cannot be done."""
    ref = SHAPER.store.put(text, brain, tool, '', 'text')
    short = result_shaping.text_form(text, ref, max_chars) if ref else ''
    if ref and not short:
        SHAPER.store.drop(ref)
    return short


# Which reads NAOTA may repeat on its own -----------------------------------------------------


def _connector_of(tool: dict) -> dict:
    entry = tool['entry']
    connector = mcp_catalog.get(entry['conn'].get('connector_id')) or {}
    return mcp_catalog.with_server_hints(connector, entry.get('hints'))


def _changes_something(tool: dict, args) -> bool:
    return not mcp_catalog.reads_by_name(_connector_of(tool), tool['tool'], args)


def _declared(tool: dict, args):
    """True: the catalog lists this call as a read. False: as anything else. None: it says nothing."""
    connector, name = _connector_of(tool), tool['tool'].lower()
    if _changes_something(tool, args):
        return False
    patterns = (connector.get('tool_meta') or {}).get('read') or ()
    chooser = (connector.get('arg_rules') or {}).get('param')
    listed = (
        any(fnmatch(name, str(pattern).lower()) for pattern in patterns)
        or bool(chooser and isinstance(args, dict) and args.get(chooser) is not None)
        or mcp_catalog.call_rule(connector, name) is not None
    )
    return True if listed else None


def _described(name: str, entry: dict, spec: dict | None = None) -> dict:
    """A route entry in the shape naota_query_tool and dataset_pages expect."""
    conn = entry.get('conn') or {}

    async def call(args):
        import mcp_client

        return await mcp_client.call_route({name: entry}, name, args)

    return {
        'name': name,
        'tool': str(entry.get('tool') or ''),
        'conn_id': str(conn.get('id') or ''),
        'label': conn.get('label') or '',
        'schema': (spec or {}).get('schema') or {},
        'call': call,
        'entry': entry,
    }


def is_plain_read(entry: dict, args) -> bool:
    """May NAOTA run this call again by itself (paging, replaying a recipe)? The permission check still
    happens on every call; this only answers whether repeating it is harmless."""
    tool = _described('', entry or {})
    return bool(tool['tool']) and dataset_pages.may_replay(tool, args, _declared, _changes_something)


# naota_query as a hub tool ---------------------------------------------------------------------


def _note_for_recipe(args: dict, ref: str) -> None:
    """Inside a recurring job, reading through naota_query is a step of its recipe too."""
    job = str((turn_context.current() or {}).get('job') or '')
    if job and result_shaping.who_reads() == AI:
        import job_recipes

        job_recipes.note_call(job, QUERY_TOOL, args, ok=True, ref=ref)


def query_tool(route: dict, specs: dict, brain: str) -> tuple:
    """(spec, route entry) of naota_query for one tool list. `route` and `specs` are filled later, when
    every other tool is in place, so they are read at each call."""

    def table():
        return {name: _described(name, entry, specs.get(name)) for name, entry in route.items()}

    async def call(args):
        refs = []
        tool = naota_query_tool.QueryTool(
            SHAPER, brain, table, _declared, _changes_something,
            lambda _source, _chars, _args, ref: refs.append(ref),
        )
        answer = await tool.call(args)
        if refs and not answer.startswith('ERROR:'):
            with contextlib.suppress(Exception):
                _note_for_recipe(args, refs[0])
        return answer

    spec = {
        'fn': QUERY_TOOL, 'server': 'naota', 'name': QUERY_TOOL, 'namespace': 'naota',
        'description': naota_query_tool.DESCRIPTION, 'schema': naota_query_tool.SCHEMA,
    }
    entry = {
        'call': call, 'hat_nhan': True, 'source_type': 'builtin', 'source_id': 'naota',
        'effect': 'read', 'required_mode': 'readonly', 'health': 'healthy',
    }
    return spec, entry
