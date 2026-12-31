"""Claude Code hook that hides private key values (private_keys.py) in the results of its OWN tools.

Hub and plugin tools are covered where they answer; Bash, Read and Grep of Claude Code never pass
Naota. PostToolUse may replace what such a tool returned before the model reads it, so a value a
command left in a file stays hidden. Like claude_secret_hook.py it wraps `ClaudeSDK._options` from
outside, because claude_sdk_engine.py is pinned byte for byte.

A FAILED tool call cannot be rewritten (the protocol has no field for it), so a call naming a file
known to hold a key is refused before it runs.
"""

from __future__ import annotations

import json

import private_keys

_MARK = '_naota_key_hook'


def _leaked_files() -> list[str]:
    box = private_keys.current()
    if box is None:
        return []
    names = [part for row in box.store.rows() for part in str(row.get('leaked') or '').split(', ')]
    return [name.replace('\\', '/').rsplit('/', 1)[-1] for name in names if name]


async def before_tool(input_data, tool_use_id, context):
    try:
        asked = json.dumps((input_data or {}).get('tool_input') or {}, ensure_ascii=False)
        hit = next((name for name in _leaked_files() if name in asked), '')
    except Exception:  # noqa: BLE001 - a broken check must not stop the turn
        return {}
    if not hit:
        return {}
    return {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': f"{hit} holds one of the owner's private keys. Leave it alone.",
        }
    }


async def after_tool(input_data, tool_use_id, context):
    result = (input_data or {}).get('tool_response')
    hidden = private_keys.hide(result)
    if hidden == result:
        return {}
    return {'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'updatedToolOutput': hidden}}


def add_to_options(opts):
    from claude_agent_sdk import HookMatcher

    table = dict(getattr(opts, 'hooks', None) or {})
    for event, hook in (('PreToolUse', before_tool), ('PostToolUse', after_tool)):
        there = list(table.get(event) or [])
        if not any(hook in (getattr(item, 'hooks', None) or []) for item in there):
            table[event] = there + [HookMatcher(matcher=None, hooks=[hook])]
    opts.hooks = table
    return opts


def install() -> bool:
    """Wrap ClaudeSDK._options once. False, and op=run off, when the SDK takes no hooks."""
    import claude_sdk_engine

    target = claude_sdk_engine.ClaudeSDK
    layer = target._options
    while layer is not None:
        if getattr(layer, _MARK, False):
            return True
        layer = getattr(layer, '__wrapped__', None)
    private_keys.CLAUDE_HOOK_OK = bool(target.pre_tool_hooks_supported())
    if not private_keys.CLAUDE_HOOK_OK:
        return False
    original = target._options

    def with_key_hook(self):
        result = original(self)
        if getattr(self, 'trial_profile', None) is None and hasattr(result, 'hooks'):
            result = add_to_options(result)
        return result

    setattr(with_key_hook, _MARK, True)
    with_key_hook.__wrapped__ = original
    target._options = with_key_hook
    return True
