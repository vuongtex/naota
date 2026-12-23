"""Offers naota_wiki (naota_wiki.py) to the tool hub: its spec and its route."""

from __future__ import annotations

import asyncio

import naota_wiki


def available() -> bool:
    return naota_wiki.is_enabled()


def build(vault_root, state_dir) -> tuple[dict, dict]:
    """(tool spec, route entry) for one brain. The brain and the state folder are fixed here, so
    no argument the model sends can point the tool at another brain."""
    brain, state = str(vault_root or ''), str(state_dir)

    async def call(args):
        # The first call on a brain builds the index and can take seconds: never on the event loop.
        return await asyncio.to_thread(naota_wiki.run, brain, args, state)

    spec = {
        'fn': naota_wiki.NAME,
        'server': 'naota',
        'namespace': 'naota',
        'name': naota_wiki.NAME,
        'description': naota_wiki.DESCRIPTION,
        'schema': naota_wiki.PARAMETERS,
    }
    # Not marked as a core tool: it may sit behind naota_search_tools to keep the prompt short.
    route = {
        'call': call,
        'source_type': 'builtin',
        'source_id': 'naota',
        'effect': 'read',
        'required_mode': 'readonly',
        'health': 'healthy',
    }
    return spec, route
