"""Chat tool naota_watch: let the AI watch web pages for the owner."""

LISTED = 40

DESCRIPTION = """\
Watch a web page and message the owner when something happens. Prefer this over a loop whenever they only need to know \
what is new on a page: checks run on the server and use no AI.
op=create needs url. condition: change (default, anything different), contains (value = words to wait for), \
price_below (value = price level: "2 triệu", "1.500.000đ", "350k", "$30"). Optional: interval_minutes 5-10080 \
(default 60); title; login = name or id of a saved login, for pages behind a sign-in; summarize=true adds a short AI \
remark to each alert; chat_id = who gets the alerts, copied from the current conversation channel block of your \
instructions.
op=list shows the watches of this brain with their ids. op=check_now, pause, resume, delete need id.
Pass on what the result says about where alerts go and what is missing."""

SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["check_now", "create", "delete", "list", "pause", "resume"]},
        "url": {"type": "string", "description": "Full address, starting with http:// or https://"},
        "condition": {"type": "string", "enum": ["change", "contains", "price_below"]},
        "value": {"type": "string", "description": "Words for contains, price level for price_below"},
        "interval_minutes": {"type": "integer", "minimum": 5, "maximum": 10080},
        "title": {"type": "string"},
        "chat_id": {"type": "string"},
        "summarize": {"type": "boolean"},
        "login": {"type": "string", "description": "Name or id of a saved login"},
        "id": {"type": "string", "description": "Watch id, starts with w_"},
    },
    "required": ["op"],
}


def _short(text, width):
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[:width - 1] + "…"


def _aim(watch):
    return {"contains": f"words \"{_short(watch['value'], 60)}\" appear",
            "price_below": f"price below {_short(watch['value'], 40)}"}.get(watch["cond"], "any change")


def _place(desk):
    from watch_alert import place
    return place(desk.words)


async def _create(desk, brain, args):
    from watch_alert import call
    chat, guessed = str(args.get("chat_id") or "").strip(), False
    if not chat and desk.current_chat is not None:
        try:
            chat = str(await call(desk.current_chat, brain) or "").strip()
        except Exception:
            chat = ""
        guessed = bool(chat)
    login = args.get("login") or args.get("login_id") or ""
    watch = await desk.create(
        brain=brain, url=args.get("url"), cond=args.get("condition") or "change", value=args.get("value"),
        title=args.get("title"), interval_min=args.get("interval_minutes"), owner_chat=chat,
        summarize=args.get("summarize"), login_id=login)
    if guessed:
        where = f"to {chat}, the chat talking with this brain now (attached automatically, no chat_id was given)"
    else:
        where = f"to {chat}" if chat else "to the Naota Core chat of this brain"
    out = [f"Created watch {watch['id']}: \"{watch['title']}\", alert when: {_aim(watch)}.",
           f"Alerts go {where}, and always to the inbox as well.",
           f"First check: within 30 seconds, then every {watch['interval_min']} minutes."]
    if watch["cond"] == "change":
        out.append("The first check only remembers the page as the starting point, so no alert comes from it. "
                   "Silence after that means nothing changed.")
    else:
        out.append("It alerts when this becomes true, also on the first check. Silence means it is not true yet.")
    out.append("AI cost: none for checking" + (", one short AI remark per alert." if watch["summarize"] else "."))
    out.append(f"Login: uses the saved login \"{_short(login, 60)}\"." if watch["login_id"]
               else "Login: none, it reads the public page.")
    missing = await desk.channels_missing()
    if missing:
        out.append(f"TELL THE OWNER: alerts will NOT reach their phone, because this is not connected: {missing}. "
                   "They still arrive in the chat and the inbox.")
    out.append(f"To change or stop it: {_place(desk)}.")
    return "\n".join(out)


async def _list(desk, brain):
    from web_address import without_password
    watches = await desk.list(brain)
    if not watches:
        return "No pages are being watched in this brain."
    out = [f"{len(watches)} watched pages in this brain:"]
    for w in watches[:LISTED]:
        trouble = f" | trouble ({w['failures']} failed in a row): {_short(w['last_error'], 120)}" if w["last_error"] else ""
        seen = "" if w["last_at"] else " | not checked yet"
        out.append(f"- {w['id']} | {_short(w['title'], 60)} | {_short(without_password(w['url']), 100)} | {_aim(w)} | "
                   f"{'running' if w['status'] == 'active' else 'PAUSED'} | every {w['interval_min']} min{seen}{trouble}")
    if len(watches) > LISTED:
        out.append(f"... and {len(watches) - LISTED} more, see {_place(desk)}.")
    return "\n".join(out)


def _told(watch):
    """What a check_now found, in words the AI can pass on."""
    result = watch["result"]
    if result == "alerted":
        return f"Checked {watch['id']}: there is news and the owner has been alerted.\n{watch.get('last_alert', '')}"
    if result == "busy":
        return f"{watch['id']} is being checked right now. This is not a result yet; list it again in a minute."
    if result == "baseline":
        return f"Checked {watch['id']} for the first time: the page is remembered, there was nothing to compare with yet."
    if result == "quiet":
        return f"Checked {watch['id']}: nothing new."
    if result == "dropped":
        return f"ERROR: {watch['id']} was stopped or deleted during the check, so there is no result."
    after = "It is now PAUSED; fix the cause, then use op=resume." if watch.get("status") == "paused" \
        else "It will be tried again automatically."
    return f"ERROR: the page could not be loaded: {watch.get('last_error') or 'unexpected error'} {after}"


async def naota_watch(args, ctx):
    args = args or {}
    op, brain = str(args.get("op") or "").strip(), str(getattr(ctx, "vault_root", None) or "").strip()
    if op not in SCHEMA["properties"]["op"]["enum"]:
        return "ERROR: op must be one of check_now, create, delete, list, pause, resume."
    try:
        import watch_desk
        desk = watch_desk.current()
    except ImportError:
        desk = None
    if desk is None:
        return "ERROR: the server is not ready yet. Try again in a minute."
    if not brain:
        return "ERROR: it is not known which brain this chat belongs to. Open the chat inside a brain and try again."
    try:
        if op == "create":
            return await _create(desk, brain, args)
        if op == "list":
            return await _list(desk, brain)
        if not args.get("id"):
            return f"ERROR: op={op} needs id. Use op=list to find it."
        watch = await desk.act(args["id"], op, brain=brain)
    except watch_desk.WatchError as err:
        hint = " Use op=list to see the ids of this brain." if op not in ("create", "list") else ""
        return f"ERROR: {err}{hint}"
    except Exception as err:
        return f"ERROR: the watch list could not be used ({type(err).__name__}). Try again in a minute."
    if op == "check_now":
        return _told(watch)
    return {"pause": f"Paused {args['id']}. It stays in the list; op=resume starts it again.",
            "resume": f"Resumed {args['id']}. It is checked again within 30 seconds.",
            "delete": f"Deleted {args['id']}."}[op]


def register(ctx):
    ctx.register_tool("naota_watch", DESCRIPTION, naota_watch, schema=SCHEMA, min_mode="safe", emoji="👁")
