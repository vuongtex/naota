"""``ctx.call_tool(name, args)``: a plugin calling some other tool that Naota lists.

From a plugin tool or a webhook event handler, a plugin may call any tool the hub lists by name:
Naota's own tools, a connection's tools, or tools of another enabled plugin. The call goes down
the same guarded path an AI's call takes (permission guard, the connection's limit, rate limit,
audit, plugin hooks). Names the hub does not list are refused; there is no other lookup.

The permission is the lower of two levels: the one the plugin is running at (the session mode,
or the webhook's level) and the one the running tool or handler declared (``min_mode`` or the
op's level). So a plugin that declared ``readonly`` can never send a message through another
tool, no matter which session runs it, and a nested call never rises above its parent. Code
running outside any tool or handler call (an HTTP route, a thread the plugin started itself)
gets read-only.

In a gated Team step (team_gate.py) nested calls keep the step's ``gated`` hub level, so every
outside action waits for the owner's approval of that exact call, as the step's own calls do;
a plugin that declared less than ``full`` may only read there. The plugin receives the tool's
real result, not the trimmed view or the DELIVERY line meant for a model, and a nested send is
not counted as the bot turn's own send (send_receipt).
"""

from __future__ import annotations

import asyncio
import contextvars
import re
from typing import Any

# A tool may call a tool that calls a tool; one level further is taken as a loop and stopped.
DEPTH_MAX = 3
TIMEOUT_S = 150.0
_LEVEL_ORDER = ('readonly', 'safe', 'full')
_HUB_MODE = {'readonly': 'suggest', 'safe': 'auto', 'full': 'full'}
_TOOL_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_.-]{0,127}$')
# The discovery tools cannot be reached through call_tool.
_META_TOOLS = ('naota_run_tool', 'naota_search_tools')
# Turns Naota starts by itself, not a person writing to a bot; there the owner's tools are visible.
_INTERNAL_TURNS = ('background', 'loop', 'team', 'scout')
_OUTSIDE_RUN = {'perm': 'readonly', 'depth': 0}

_RUN: contextvars.ContextVar = contextvars.ContextVar('naota_plugin_run', default=None)


def _rank(level: str) -> int:
    if level in _LEVEL_ORDER:
        return _LEVEL_ORDER.index(level)
    return 0


def _weaker(first: str, second: str) -> str:
    """The lower of two levels; on a tie (or two unknown levels) ``first`` wins."""
    return second if _rank(second) < _rank(first) else first


def _loop_or_none():
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def bind(mode: str, declared: str) -> contextvars.Token:
    """Record that what runs next is a plugin call at ``mode`` by code that declared ``declared``.

    ``mode`` is a hub mode or a webhook level, ``declared`` is readonly, safe or full. Hand the
    token back to ``reset`` when the call is over.
    """
    import mcp_catalog
    import team_gate

    ceiling = declared if declared in _LEVEL_ORDER else 'readonly'
    level = _weaker(mcp_catalog.effective_perm('full', mode), ceiling)
    gated = str(mode or '').strip().lower() == team_gate.HUB_MODE
    depth = 1
    parent = _RUN.get()
    if parent:
        # Inside another call the limits can only get tighter.
        level = _weaker(level, parent['perm'])
        ceiling = _weaker(ceiling, parent.get('ceiling') or 'readonly')
        gated = gated or bool(parent.get('gated'))
        depth += int(parent.get('depth') or 0)
    return _RUN.set(
        dict(perm=level, ceiling=ceiling, gated=gated, depth=depth, loop=_loop_or_none())
    )


def reset(token: contextvars.Token) -> None:
    _RUN.reset(token)


def _hub_mode(run: dict) -> str:
    """Hub level for a nested call.

    A gated Team step stays gated so its approval gate sees every outside action; ``auto`` would
    let a write through that the step itself may only make after the owner approves.
    """
    if run.get('gated'):
        import team_gate

        return team_gate.HUB_MODE if run.get('ceiling') == 'full' else _HUB_MODE['readonly']
    return _HUB_MODE[run['perm']]


def _for_bot() -> bool:
    """True when a customer bot, not the owner, drives this turn; owner-only tools stay hidden."""
    import turn_context

    turn = turn_context.current()
    owner_turn = not turn or turn.get('la_chu')
    return not owner_turn and turn.get('kenh') not in _INTERNAL_TURNS


def _refusal(name: str, args: Any, run: dict) -> str | None:
    if name in _META_TOOLS or not _TOOL_NAME.match(name):
        return f'ERROR: call_tool needs the name of a tool Naota lists, not {name!r}'
    if not (args is None or isinstance(args, dict)):
        return 'ERROR: call_tool arguments must be a dict'
    if int(run.get('depth') or 0) < DEPTH_MAX:
        return None
    return f'ERROR: call_tool is nested more than {DEPTH_MAX} deep: stopped'


async def call(
    name: Any,
    args: Any,
    vault_root: str | None,
    run: dict | None = None,
    for_bot: bool | None = None,
) -> str:
    """What the tool answered, as text; "ERROR: ..." if the call is refused or breaks."""
    frame = run or _RUN.get() or _OUTSIDE_RUN
    tool = str(name or '')
    problem = _refusal(tool, args, frame)
    if problem:
        return problem
    import mcp_client
    import mcp_hub
    import tool_result_shaper

    mode = _hub_mode(frame)
    if for_bot is None:
        for_bot = _for_bot()
    _listed, route = await mcp_hub.discover_all(
        mode, vault_root=vault_root, include_plugins=True, tool_allowlist=('*',), for_bot=for_bot
    )
    if tool not in route:
        return f"ERROR: no tool '{tool}' is available at this permission level ({mode})"
    with tool_result_shaper.internal_results():
        result = await mcp_client.call_route(route, tool, dict(args or {}))
    return str(result)


def call_sync(name: Any, args: Any, vault_root: str | None, timeout: float = TIMEOUT_S) -> str:
    """``call()`` for an ordinary blocking handler on a worker thread, e.g. a webhook handler."""
    frame = _RUN.get()
    owner_loop = (frame or {}).get('loop')
    if owner_loop is None or owner_loop.is_closed():
        return 'ERROR: call_tool_sync works only inside a plugin tool or handler call'
    if _loop_or_none() is owner_loop:
        return (
            "ERROR: this handler runs on the server's event loop: "
            'make it async and use await ctx.call_tool(...)'
        )
    future = asyncio.run_coroutine_threadsafe(
        call(name, args, vault_root, frame, _for_bot()), owner_loop
    )
    try:
        return future.result(timeout)
    except Exception as exc:
        future.cancel()
        return f'ERROR: call_tool did not finish: {type(exc).__name__}'
