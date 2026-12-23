"""Botcake behind the "internal" transport of mcp_client.py: the module its session calls.

The tools live in botcake_tools.py, which imports nothing of the app. A spec comes from
mcp_store.resolved(): spec['secrets'] holds the two fields of the Connect form, page_id and
api_key, already decrypted.
"""

import botcake_tools


async def list_tools(_spec):
    return await botcake_tools.list_tools()


async def call(name, given, spec):
    return await botcake_tools.call_tool(name, given, (spec or {}).get('secrets'))
