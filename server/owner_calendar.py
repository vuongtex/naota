"""Google Calendar events for the "Mine" tab: google_calendar_reader.py given this app's connections.

Every brain shows the same calendars, because connections belong to the app and not to a brain.
"""

from __future__ import annotations

import mcp_client
import mcp_store
from google_calendar_reader import read_events

# The first call after a restart may still be starting the calendar server, which mcp_client allows
# 90 seconds. The page does not wait for this answer, and a failure is what would be remembered.
PATIENCE = 120.0


def _calendar_view(conn: dict) -> dict:
    # A stored connection has no `name`. A custom one may say "calendar" only in its slug.
    return {**conn, 'name': conn.get('name') or conn.get('slug')}


async def _list_tools(conn):
    return await mcp_client.pool.list_tools(mcp_client._conn_spec(conn))


async def _call_tool(conn, name, args):
    return await mcp_client.pool.call_tool(mcp_client._conn_spec(conn), name, args)


async def events(brain: str, start_iso: str, end_iso: str) -> dict:
    """{ok, connected, events, sources, error} for GET /my-tasks/calendar."""
    connections = [_calendar_view(conn) for conn in mcp_store.resolved(enabled_only=True)]
    return await read_events(
        connections, start_iso, end_iso, _list_tools, _call_tool, timeout=PATIENCE
    )
