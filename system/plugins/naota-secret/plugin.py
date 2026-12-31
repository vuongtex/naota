"""System plugin `naota_secret`: use the owner's private keys by name.

op=run (a program on this computer reads the key) exists only when private_keys.run_enabled(): otherwise
neither the description nor the schema mentions it, and a call is refused.

The box, the store and the rules on who may use a key are in server/private_keys.py; sending the
call or running the command is in server/private_key_use.py. This file only maps the ops onto
them. No key name stands in the description, because every session reads tool descriptions while
only the owner's web chat may know the names (op=list checks that).
"""

from __future__ import annotations

import asyncio

import coding_store
import private_key_use
import private_keys

_ABOUT = (
    "Use a key or token of the owner WITHOUT seeing it (owner's web chat only). Never ask for a key "
    "in the chat text. op=need: opens a private box above the chat where the owner pastes it. Give "
    "name (like SHOP_API_KEY), purpose (one short sentence in the owner's language), hosts (the API "
    "addresses it may be sent to), then END YOUR TURN: a message comes when it is saved. connector: a "
    "Naota connection id to fill instead (found from the name by itself; 'none' to refuse that). "
    "op=list: names already saved. op=request: Naota sends one HTTPS call (method, url, headers, json "
    "or form, basic_auth) and puts the value where you write {{SHOP_API_KEY}}. "
)
_ABOUT_RUN = (
    "Prefer op=request. op=run: a "
    "shell command that reads the keys named in `keys` from its environment ($SHOP_API_KEY); only when "
    "a program on this computer needs it, and the owner must have allowed that (op=need with "
    "programs=true). "
)
_ABOUT_END = "Values are hidden in every result. Never print, encode, store or forward a key."


async def _need(box, args, ctx, sid) -> str:
    done = await box.ask(
        sid,
        args.get("name"),
        purpose=args.get("purpose") or "",
        hosts=args.get("hosts") or [],
        programs=args.get("programs") is True,
        connector=args.get("connector") or "",
    )
    if not done["have"]:
        return (
            f"The box for {done['name']} is open above the chat. Tell the owner in one sentence to paste "
            "it there, then end your turn. Their next message says it is saved."
        )
    if done["connection"]:
        return f"{done['name']} is already in the connection '{done['connection']}'. Use its tools."
    how = "op=request or op=run" if private_keys.run_enabled() else "op=request"
    return f"{done['name']} is already saved. Use it with {how}."


async def _list(box, args, ctx, sid) -> str:
    lines = []
    for key in box.views():
        if key["connection"]:
            use = f"in the connection '{key['connection']}', use its tools"
        else:
            use = "for " + (", ".join(key["hosts"]) or "no web address")
            use += " · programs allowed (op=run)" if key["programs"] else ""
        lines.append(f"{key['name']} · {use}" + (f" · {key['purpose']}" if key["purpose"] else ""))
    return "\n".join(lines) or "No private key is saved yet. Ask for one with op=need."


async def _request(box, args, ctx, sid) -> str:
    return await private_key_use.request(box, args)


async def _run(box, args, ctx, sid) -> str:
    refused = private_keys.run_refusal()
    if refused:
        return refused
    folder = coding_store.cwd_cua_phien(sid) or str(ctx.vault_root or "")
    if not folder:
        return "ERROR: this chat has no working folder."
    return await asyncio.to_thread(private_key_use.run, box, args, [folder])


# op -> (handler, permission level the plugin host enforces for it)
_OPS = {
    "need": (_need, "readonly"),
    "list": (_list, "readonly"),
    "request": (_request, "full"),
    "run": (_run, "full"),
}


def _ops() -> list:
    return [op for op in _OPS if op != "run" or private_keys.run_enabled()]


async def _handle(args, ctx) -> str:
    args = dict(args or {})
    entry = _OPS.get(str(args.get("op") or "").strip().lower())
    if entry is None:
        return f"ERROR: op must be one of {', '.join(_ops())}."
    refused = private_keys.refusal()
    if refused:
        return refused
    box = private_keys.current()
    if box is None:
        return "ERROR: private keys are not ready (is the server still starting?)."
    sid = str((private_keys.turn_context.current() or {}).get("session_id") or "")
    try:
        return await entry[0](box, args, ctx, sid)
    except (private_keys.KeyRefused, private_key_use.Refused) as exc:
        return f"ERROR: {exc}"


def register(ctx):
    text = {"type": "string"}
    run = private_keys.run_enabled()
    run_fields = {
        "programs": {"type": "boolean"},
        "command": text,
        "keys": {"type": "array", "items": text},
        "workdir": text,
        "timeout": {"type": "number"},
    }
    ctx.register_tool(
        "naota_secret",
        _ABOUT + (_ABOUT_RUN if run else "") + _ABOUT_END,
        _handle,
        schema={
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": _ops()},
                "name": text,
                "purpose": text,
                "hosts": {"type": "array", "items": text},
                "connector": text,
                "method": text,
                "url": text,
                "headers": {"type": "object"},
                "json": {"type": "object"},
                "form": {"type": "object"},
                "basic_auth": {"type": "object", "description": "user and password fields"},
                **(run_fields if run else {}),
            },
            "required": ["op"],
        },
        min_mode="readonly",
        op_modes={op: _OPS[op][1] for op in _ops()},
        emoji="🔐",
    )
