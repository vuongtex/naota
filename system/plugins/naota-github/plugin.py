"""Tool `naota_github`: the GitHub side of the chat the caller is in.

Words, parameters and answers come from the server (github_panel.ChatTool). Here only the chat is
found: the one the caller names, else the one turn that is certainly calling.
"""
from __future__ import annotations


def _tool():
    import github_repos

    return github_repos.hub().tool_spec()


async def _run(args, ctx):
    import luot_dang_chay

    args = args or {}
    fields = {key: args[key] for key in ('op', 'repo', 'provider', 'text', 'id') if args.get(key) is not None}
    brain = str(getattr(ctx, 'vault_root', '') or '')
    chat = str(args.get('chat_id') or '') or luot_dang_chay.doan_chat_id(brain) or ''
    return await _tool()[4](brain, chat_id=chat, **fields)


def register(ctx):
    name, about, parameters, mode, _call = _tool()
    ctx.register_tool(name, about, _run, schema=parameters, min_mode=mode, emoji='🐙')
