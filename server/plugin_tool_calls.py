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
import string
from typing import Any

# A tool may call a tool that calls a tool; one level further is taken as a loop and stopped.
DEPTH_MAX = 3
TIMEOUT_S = 150.0
_LEVEL_ORDER = ('readonly', 'safe', 'full')
_HUB_MODE = {'readonly': 'suggest', 'safe': 'auto', 'full': 'full'}
# Tool names: an ASCII letter, then up to 127 letters, digits, '_', '.' or '-'.
_NAME_FIRST = frozenset(string.ascii_letters)
_NAME_REST = _NAME_FIRST | frozenset(string.digits + '_.-')
# call_tool never reaches the discovery tools.
_META_TOOLS = ('naota_run_tool', 'naota_search_tools')
# Turns Naota runs on its own (no person writing to a bot); the owner's tools stay visible there.
_INTERNAL_TURNS = ('background', 'loop', 'team', 'scout')
_OUTSIDE_RUN = {'perm': 'readonly', 'depth': 0}

_RUN: contextvars.ContextVar = contextvars.ContextVar('naota_plugin_run', default=None)


def _rank(level: str) -> int:
    return _LEVEL_ORDER.index(level) if level in _LEVEL_ORDER else 0


def _weaker(first: str, second: str) -> str:
    """Whichever level is lower; ``first`` is kept on a tie, two unknown levels included."""
    if _rank(second) < _rank(first):
        return second
    return first


def _gated_mode() -> str:
    import team_gate

    return team_gate.HUB_MODE


def _active_loop():
    """The event loop running in this thread, or None when there is none."""
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def _plain_name(name: str) -> bool:
    # The old check was a ``^...$`` pattern, and ``$`` also matched before one final newline.
    if name.endswith('\n'):
        name = name[:-1]
    if not 0 < len(name) <= 128 or name[0] not in _NAME_FIRST:
        return False
    return all(char in _NAME_REST for char in name[1:])


def bind(mode: str, declared: str, loop: Any = None) -> contextvars.Token:
    """Mark what runs next as a plugin call at ``mode`` made by code that declared ``declared``.

    ``mode`` is a hub mode or a webhook level; ``declared`` is readonly, safe or full. ``loop`` is
    the app's event loop when the plugin runs in a thread of its own. Pass the returned token to ``reset`` once the call is over.
    """
    import mcp_catalog

    ceiling = 'readonly' if declared not in _LEVEL_ORDER else declared
    perm = _weaker(mcp_catalog.effective_perm('full', mode), ceiling)
    gated = str(mode or '').strip().lower() == _gated_mode()
    depth = 1
    enclosing = _RUN.get()
    if enclosing:
        # A nested call can only narrow what its parent was allowed.
        perm = _weaker(perm, enclosing['perm'])
        ceiling = _weaker(ceiling, enclosing.get('ceiling') or 'readonly')
        gated = gated or bool(enclosing.get('gated'))
        depth += int(enclosing.get('depth') or 0)
    frame = {'perm': perm, 'ceiling': ceiling, 'gated': gated, 'depth': depth}
    frame['loop'] = loop or _active_loop()
    return _RUN.set(frame)


def reset(token: contextvars.Token) -> None:
    _RUN.reset(token)


def _nested_hub_mode(frame: dict) -> str:
    """The hub level a nested call runs at.

    A gated Team step keeps ``gated`` so its approval gate sees each outside action; under
    ``auto`` a write would slip through that the step may only make once the owner approves it.
    """
    if not frame.get('gated'):
        return _HUB_MODE[frame['perm']]
    if frame.get('ceiling') == 'full':
        return _gated_mode()
    return _HUB_MODE['readonly']


def _for_bot() -> bool:
    """True when a customer bot drives this turn rather than the owner; owner-only tools hide."""
    import turn_context

    current = turn_context.current()
    if not current or current.get('la_chu'):
        return False
    return current.get('kenh') not in _INTERNAL_TURNS


def _refusal(name: str, args: Any, frame: dict) -> str | None:
    if name in _META_TOOLS or not _plain_name(name):
        return f'ERROR: call_tool needs the name of a tool Naota lists, not {name!r}'
    if not (args is None or isinstance(args, dict)):
        return 'ERROR: call_tool arguments must be a dict'
    if int(frame.get('depth') or 0) >= DEPTH_MAX:
        return f'ERROR: call_tool is nested more than {DEPTH_MAX} deep: stopped'
    return None


async def call(
    name: Any,
    args: Any,
    vault_root: str | None,
    run: dict | None = None,
    for_bot: bool | None = None,
) -> str:
    """The tool's answer as text, or "ERROR: ..." when the call is refused or fails."""
    frame = run or _RUN.get() or _OUTSIDE_RUN
    tool = str(name or '')
    refused = _refusal(tool, args, frame)
    if refused:
        return refused
    import mcp_client
    import mcp_hub
    import result_shaping

    mode = _nested_hub_mode(frame)
    bot_turn = _for_bot() if for_bot is None else for_bot
    _listed, route = await mcp_hub.discover_all(
        mode, vault_root=vault_root, include_plugins=True, tool_allowlist=('*',), for_bot=bot_turn
    )
    if tool not in route:
        return f"ERROR: no tool '{tool}' is available at this permission level ({mode})"
    with result_shaping.read_by(result_shaping.SOFTWARE):
        answer = await mcp_client.call_route(route, tool, dict(args or {}))
    return str(answer)


def call_sync(name: Any, args: Any, vault_root: str | None, timeout: float = TIMEOUT_S) -> str:
    """``call()`` from a plain blocking handler on a worker thread, such as a webhook handler."""
    frame = _RUN.get()
    owner_loop = frame.get('loop') if frame else None
    if owner_loop is None or owner_loop.is_closed():
        return 'ERROR: call_tool_sync works only inside a plugin tool or handler call'
    if _active_loop() is owner_loop:
        return (
            "ERROR: this handler runs on the server's event loop: "
            'make it async and use await ctx.call_tool(...)'
        )
    pending = asyncio.run_coroutine_threadsafe(
        call(name, args, vault_root, frame, _for_bot()), owner_loop
    )
    try:
        return pending.result(timeout)
    except Exception as exc:
        pending.cancel()
        return f'ERROR: call_tool did not finish: {type(exc).__name__}'
