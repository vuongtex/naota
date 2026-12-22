"""Chat history routes: listing, opening, searching, pinning, assets and per-chat settings.

Everything here is a thin layer over the conversation store (server/sessions.py, SQLite with
FTS5). Routes that only read or write SQLite are plain `def` on purpose: FastAPI runs those in its
thread pool. As `async def` they used to sit on the event loop, and while the loop was busy (a chat
turn, the hub probing MCPs) switching assistant on the Partners page froze the screen. The store
has its own lock, so the thread pool is safe.

Route order matters: /sessions/search is added before /sessions/{session_id}, otherwise "search"
would be taken for a chat id.

main.py hands in what it owns through `ChatSessionsDeps`; every entry is called at use time, so a
test that swaps a function on main still reaches the code here."""

import asyncio
import contextlib
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import JSONResponse

import brain_label
import channel_context
import chat_delete_files
import chat_sorting
import chatbot_store
import config as cfgmod
import engine
import localefmt
import naota_core
import project_context
import reaction_values
import session_assets_scan
import sessions
import skill_router
import warm_pool
import workflow_chat_glue

router = APIRouter()


class ChatSessionsDeps(NamedTuple):
    """Functions and values of main.py this module uses. Values are passed as zero-argument
    getters, because main may define them after this module is registered or replace them at
    startup."""

    get_store: Callable[[], Any]
    brain_key: Callable[..., Any]
    brain_keys: Callable[..., Any]
    brain_root: Callable[..., Any]
    brain_ui_value: Callable[..., Any]
    agents_dir: Callable[..., Path]
    workflows_dir: Callable[..., Path]
    agent_md_path: Callable[..., Any]
    read_md: Callable[..., Any]
    write_md: Callable[..., Any]
    files_rel: Callable[..., str]
    files_root: Callable[..., Any]
    safe_serve_path: Callable[..., Any]
    asset_target: Callable[..., Any]
    asset_missing: Callable[[], Any]
    form_flag_on: Callable[[Any], bool]
    dm_agent_key: Callable[..., Any]
    agent_reasoning: Callable[[dict], Any]
    agent_chat_level: Callable[..., Any]
    agent_chat_row: Callable[..., dict]
    core_pin: Callable[[dict], dict]
    core_reasoning: Callable[[dict], Any]
    pin_health: Callable[..., tuple]
    route_view: Callable[..., Any]
    pin_chat_model: Callable[..., Any]
    set_agent_chat_reasoning: Callable[..., Any]
    pending_work_texts: Callable[[], list]
    owner_turn_channels: Callable[[], tuple]
    staging: Callable[[], Path]
    img_exts: Callable[[], tuple]
    chat_runtime: Callable[[], Any]
    adaptive_context: Callable[[], Any]
    agent_meta_lock: Callable[[], Any]
    agent_reasoning_default: Callable[[], Any]


_wired: list = []  # the ChatSessionsDeps given to register(), once it has been called


def _deps() -> ChatSessionsDeps:
    return _wired[-1]


def _store():
    return _deps().get_store()


def _not_found() -> JSONResponse:
    return JSONResponse({"error": "not found"}, status_code=404)


def _log(tag: str, exc: BaseException) -> None:
    print(f"[{tag}] {type(exc).__name__}: {exc}", file=sys.stderr)


def _nfc(text) -> str:
    return unicodedata.normalize("NFC", str(text or ""))


def _assistant_of(chat: dict):
    """Slug of the assistant a chat talks to (an `agent:` persona), or None for any other chat."""
    kind_and_slug = workflow_chat_glue.partner_of(chat)
    if kind_and_slug and kind_and_slug[0] == "agent":
        return kind_and_slug[1]
    return None


# ---- Listing, opening and searching chats -----------------------------------------------------

@router.get("/sessions")
def sessions_list(
    brain: str = Query(None),
    limit: int = Query(50),
    project: str = Query(""),
    channel: str = Query(""),
    bots: int = Query(0),
    archived: int = Query(0),
    unread_first: int = Query(0),
):
    """The chats of one brain, for the history column.

    - project: empty means every chat, "none" the chats outside any project, anything else is a
      project id.
    - channel: empty means every chat except partner channels (agent:/workflow:); a value keeps
      only that channel (the Partners page opening one assistant or workflow).
    - bots=1: with an `agent:<slug>` channel, the chats of the customer bots running that agent
      are included. Only the history column asks for it. It is off by default because the Partners
      page picks "the latest chat to continue" with limit=1, and a customer's chat must never be
      that pick, or the owner's message would land in it.
    - archived=1: archived chats only. `archived_count` is always returned, for the "Archived" row.
    - unread_first=1: unread chats come right after the pinned ones."""
    filters = dict(
        brain=_deps().brain_keys(brain),
        project=project or None,
        channel=channel or None,
        also_channels=agent_history_channels(brain, channel) if bots else [],
    )
    store = _store()
    rows = store.list_sessions(
        limit=limit, archived_only=bool(archived), unread_first=bool(unread_first), **filters
    )
    return {"sessions": rows, "archived_count": store.count_archived(**filters)}


def _bot_belongs_to(bot: dict, brain_keys: set) -> bool:
    """A bot counts for this brain when the brain its chats are filed under matches, whatever
    spelling its record holds (an absolute path from an older version, a moved folder)."""
    if not brain_keys:
        return True
    home = bot.get("brain")
    return str(home) in brain_keys or _deps().brain_key(home) in brain_keys


def agent_history_channels(brain, channel) -> list:
    """Channels besides `agent:<slug>` itself that belong in that agent's history.

    - The owner's chats from admin channels and the CLI. Naota Core answers on the plain channels,
      so its history takes those; any other agent takes the copies routed to it, filed as
      `<channel>@<slug>` (see `_owner_store_channel` in main.py).
    - Chats of the customer bots running that agent, filed as `bot:<slug or id>` (`_tg_answer`).
      They are shown in the agent's history and not on the Chat page.

    Bots are matched on the brain their chats are stored under (`_brain_key`, the way `_tg_answer`
    writes it). Slugs are compared in NFC, so a slug taken from a macOS file name still matches."""
    channel = str(channel or "").strip()
    if not channel.startswith("agent:"):
        return []
    if naota_core.is_core_channel(channel):
        return list(_deps().owner_turn_channels())
    slug = channel.split(":", 1)[1]
    owned = {str(key) for key in (_deps().brain_keys(brain) or [])}
    found = [f"{name}@{slug}" for name in _deps().owner_turn_channels()]
    try:
        for bot in chatbot_store.list_bots():
            if _nfc((bot.get("agent") or {}).get("slug")) != _nfc(slug):
                continue
            if not _bot_belongs_to(bot, owned):
                continue
            bot_channel = f"bot:{bot.get('slug') or bot.get('id')}"
            if bot_channel not in found:
                found.append(bot_channel)
    except Exception as exc:  # noqa: BLE001 - bot store unreadable: the agent's chats still show
        print(f"[sessions] bot channels skipped: {type(exc).__name__}", file=sys.stderr)
    return found


# A partner or Coding channel. Slugs are wider than [a-z0-9-]: _slugify keeps Vietnamese letters,
# so real brains have files like "naota-an.md" or "kiểm-chứng-viên.md", and a stricter pattern
# answered 400 when such an assistant was opened. Only what could leave the folder or split the
# channel is refused: slashes in either direction, a colon ("agent:a:b") and whitespace. Whether
# the file exists is checked when the chat is opened.
_PARTNER_CHANNEL_RE = re.compile(r"(agent|workflow|coding):([^\s:/\\]+)")


@router.post("/sessions/new")
def sessions_new(
    brain: str = Form("brain"), channel: str = Form("web"), project_id: str = Form("")
):
    """Creates an EMPTY chat on a partner or Coding channel before its first message, so that
    first turn already knows which assistant or workflow it is talking to. Ordinary chats keep
    getting their id from the browser.

    `project_id` is the project picked in that assistant's history column: the chat starts inside
    it, and its first turn already gets the project's instructions, documents and GitHub repos.
    An unknown project, or one from another brain, is skipped and the chat simply opens outside
    any project."""
    opened = _open_partner_chat(brain, channel)
    wanted = (project_id or "").strip()
    if isinstance(opened, JSONResponse) or not wanted:
        return opened
    try:
        store = _store()
        project = store.get_project(wanted)
        if project and _same_brain(project.get("brain") or "brain", brain):
            store.set_project(opened["id"], wanted)
    except Exception as exc:  # noqa: BLE001 - the chat exists, only the project is not attached
        print(f"[sessions/new] project {wanted[:12]}: {type(exc).__name__}: {exc}", file=sys.stderr)
    return opened


def _same_brain(first, second) -> bool:
    return _deps().brain_key(first) == _deps().brain_key(second)


def _bad_channel() -> JSONResponse:
    message = localefmt.chu(
        "channel phải là agent:<slug>, workflow:<slug> hoặc coding:<repository>",
        "channel must be agent:<slug>, workflow:<slug> or coding:<repository>",
    )
    return JSONResponse({"error": message}, status_code=400)


def _pin_agent_model(store, chat_id: str, definition: Path) -> None:
    """An assistant whose file names both a model and a provider starts its chat pinned to them."""
    front = _deps().read_md(definition)[0]
    model = (front.get("model") or "").strip()
    provider = (front.get("model_provider") or "").strip()
    if not (model and provider):
        return
    with contextlib.suppress(Exception):
        store.set_pinned_model(chat_id, provider, model)


def _open_partner_chat(brain: str, channel: str):
    """The chat behind POST /sessions/new: {"id", "channel"}, or the JSONResponse refusing it."""
    channel = (channel or "").strip()
    parsed = _PARTNER_CHANNEL_RE.fullmatch(channel)
    if parsed is None:
        return _bad_channel()
    kind, slug = parsed.groups()
    if kind == "coding":
        # A Coding chat needs no folder yet: the page is a chat and must take a message right away.
        # Until a folder is attached, its turns run in the brain like any ordinary chat.
        store = _store()
        home = _deps().brain_key(brain)
        coding_chat = store.create_session(brain=home, engine="cli", channel=channel)
        return {"id": coding_chat, "channel": channel}
    if kind == "agent" and naota_core.is_core_slug(slug):
        # One more Naota Core chat ("New chat"). Reports still go to the brain's default Core chat.
        store = _store()
        home = _deps().brain_key(brain)
        core_chat = store.create_session(
            brain=home, engine="cli", channel=naota_core.CHANNEL, title=naota_core.NAME
        )
        return {"id": core_chat, "channel": naota_core.CHANNEL}
    is_assistant = kind == "agent"
    folder = (_deps().agents_dir if is_assistant else _deps().workflows_dir)(brain)
    definition = folder / f"{slug}.md"
    if not definition.exists():
        vi_text = f"{kind} '{slug}' không có trong brain này"
        message = localefmt.chu(vi_text, f"{kind} '{slug}' is not in this brain")
        return JSONResponse({"error": message}, status_code=404)
    store = _store()
    chat_id = store.create_session(brain=_deps().brain_key(brain), engine="cli", channel=channel)
    if is_assistant:
        _pin_agent_model(store, chat_id, definition)
    return {"id": chat_id, "channel": channel}


@router.get("/sessions/search")
def sessions_search(
    q: str = Query(...),
    brain: str = Query(None),
    limit: int = Query(30),
    channel: str = Query(""),
    bots: int = Query(0),
):
    """Full-text search over chats, in the thread pool like the other readers.

    channel empty searches every channel (the Chat page search bar); a value limits it to that
    channel (the search box of one assistant's or workflow's history column). bots=1 adds that
    agent's bot chats, the same as on /sessions."""
    extra = agent_history_channels(brain, channel) if bots else []
    store, keys = _store(), _deps().brain_keys(brain)
    found = store.search(q, limit=limit, brain=keys, channel=channel or None, also_channels=extra)
    return {"results": found}


def unread_skip(skip: str) -> list:
    """Parses `skip` of the unread counters: comma-separated ids of chats the dashboard sees running
    or has on screen. A dot only marks a chat that has finished and is still unread (owner,
    2026-11-20)."""
    return [part for part in (skip or "").split(",") if part.strip()]


@router.get("/sessions/unread-summary")
def sessions_unread_summary(brain: str = Query(None), skip: str = Query("")):
    """Unread replies per rail entry. A red dot is all the owner wants for partners, chats and
    teams (2026-11-19): `chat` counts the Chat page, `workspace` the Partners page, and teams have
    `GET /teams/unread` of their own. Chats named in `skip` are left out.

    `workspace` only counts what the Partners page can put a dot on (see partner_unread): chats of
    an assistant or workflow that still exists in this brain. A deleted assistant or an old Coding
    chat used to light up the rail with nothing on the page to click."""
    hidden = unread_skip(skip)
    summary = _store().unread_summary(_deps().brain_keys(brain), skip=hidden)
    per_partner = partner_unread(brain, hidden)
    groups = (per_partner["agents"], per_partner["workflows"])
    summary["workspace"] = sum(entry["chats"] for group in groups for entry in group.values())
    return {"ok": True, **summary}


def partner_unread(brain, skip=None) -> dict:
    """Unread chats and replies for each assistant and workflow of this brain, as
    {"agents": {slug: {chats, n}}, "workflows": {slug: {chats, n}}}.

    It reads each chat's own read mark (SessionStore.channel_unread), so the number on a row is
    always the number of dots in its history. Assistants and workflows whose file is gone are left
    out: there is no row to show them on."""
    home = _deps().brain_key(brain)
    agents, workflows = {}, {}
    workflow_folder = None
    unread = _store().channel_unread(_deps().brain_keys(brain), ("agent:", "workflow:"), skip=skip)
    for channel, counts in unread.items():
        kind, slug = channel.split(":", 1)
        if kind != "agent":
            # anything else the store returns is a workflow channel
            if not skill_router.valid_file_slug(slug):
                continue
            workflow_folder = workflow_folder or _deps().workflows_dir(home)
            if (workflow_folder / f"{slug}.md").is_file():
                workflows[slug] = counts
        elif naota_core.is_core_slug(slug) or _deps().agent_md_path(home, slug):
            agents[slug] = counts
    return {"agents": agents, "workflows": workflows}


def _describe_brain(chat: dict) -> None:
    """Adds the chat's brain in the picker's own terms, so the dashboard can name it and switch."""
    home = chat.get("brain")
    if not home:
        return
    chat["brain_ui"] = _deps().brain_ui_value(home)
    try:
        chat["brain_name"] = brain_label.display(_deps().brain_root(home))
    except Exception:  # noqa: BLE001 - an unreadable brain just has no display name
        chat["brain_name"] = ""


@router.get("/sessions/{session_id}")
def sessions_get(session_id: str, limit: int = Query(0), tools: int = Query(1)):
    """One chat together with its messages.

    - limit=0, the default: every message, the shape older callers rely on.
    - limit=N: only the last N messages, with `has_more` and `total`. A long chat opens on its
      newest answer and pulls the older part through /sessions/{id}/messages while scrolling up.
    - tools=0 (with limit, since 2026-11-05): stored tool calls are dropped. The chat view never
      draws them and they can be most of the payload; every other caller keeps them by default."""
    store = _store()
    chat = store.get_session(session_id)
    if not chat:
        return _not_found()
    if (limit or 0) <= 0:
        chat["messages"] = store.get_messages(session_id)
    else:
        newest = store.get_messages_page(session_id, limit=limit, with_tools=bool(tools))
        chat.update(
            messages=newest["messages"],
            has_more=newest["has_more"],
            total=store.count_messages(session_id),
        )
    attach_reactions(store, session_id, chat["messages"])
    _describe_brain(chat)
    return chat


@router.get("/sessions/{session_id}/messages")
def sessions_messages(
    session_id: str,
    limit: int = Query(30),
    before_ts: float = Query(None),
    before_id: int = Query(None),
    tools: int = Query(1),
):
    """Messages older than the cursor (before_ts with before_id), fetched as the chat scrolls up.
    Without a cursor it returns the newest ones, like /sessions/{id}?limit=N."""
    store = _store()
    absent = _no_chat_response(store, session_id)
    if absent is not None:
        return absent
    has_cursor = before_ts is not None and before_id is not None
    cursor = (float(before_ts), int(before_id)) if has_cursor else None
    # tools=0 leaves the stored tool calls out, as in sessions_get
    page = store.get_messages_page(
        session_id, limit=max(1, min(int(limit), 200)), before=cursor, with_tools=bool(tools)
    )
    attach_reactions(store, session_id, page.get("messages") or [])
    return page


def _no_chat_response(store, session_id):
    """The 404 for a chat id the store does not know, or None when the chat exists."""
    return None if store.get_session(session_id) else _not_found()


# ---- Emoji reactions and pinned answers --------------------------------------------------------

def _assistant_display_name(brain, slug) -> str:
    """The `name` an assistant gives itself in its file, or its slug when that is empty or cannot
    be read."""
    try:
        front = _deps().read_md(_deps().agents_dir(brain) / f"{slug}.md")[0]
        label = str(front.get("name") or slug).strip()
    except Exception:  # noqa: BLE001 - a missing or broken file falls back to the slug
        return slug
    return label or slug


def _assistant_reaction_chips(rows, name) -> list:
    """Read-only chips for the emoji a chat's assistant left on one owner message, in the shape of
    a team chat's `agent_reactions`."""
    return [
        {
            "agent_key": str(row.get("reactor") or "")[len("agent:"):],
            "name": name,
            "source_kind": "member",
            "value": row.get("value"),
            "reasons": [],
            "comment": "",
        }
        for row in (rows or [])
        if row.get("value")
    ]


def _owner_message_for(store, conv_sid, user_mid, answer_mid) -> int:
    """The owner message an assistant's emoji goes on: the turn's own one when it really is an
    owner message, otherwise the owner's last message before the answer; 0 when there is none."""
    wanted = int(user_mid or 0)
    if wanted and (store.message_row(conv_sid, wanted) or {}).get("role") == "user":
        return wanted
    return store.last_user_message_id(conv_sid, answer_mid) or 0


async def dm_agent_react(store, conv_sid, brain, slug, user_mid, answer_mid, value):
    """Stores the emoji an assistant chose (`NAOTA_REACT`) on the owner's message of this turn and
    tells every open tab (`chat_agent_reaction`).

    It is saved as already handled (`effect_state = done`) so the feedback projector never sees it:
    only the owner's own reactions teach anything. Never raises."""

    def save():
        target = _owner_message_for(store, conv_sid, user_mid, answer_mid)
        if not target:
            return None
        who = _deps().dm_agent_key(brain, slug, conv_sid) or slug
        result = store.set_dm_reaction(
            conv_sid,
            target,
            value=value,
            nonce=f"dmreact:{conv_sid}:{target}",
            reactor=f"agent:{who}",
            source_kind="member",
            effect_state="done",
        )
        saved_rows = store.dm_agent_reactions_for(conv_sid, [target]).get(target) or []
        chips = _assistant_reaction_chips(saved_rows, _assistant_display_name(brain, slug))
        return {"mid": target, "replayed": result["replayed"], "list": chips}

    try:
        done = await asyncio.to_thread(save)
        if done and not done["replayed"]:
            await _deps().chat_runtime().publish({
                "type": "chat_agent_reaction",
                "session_id": conv_sid,
                "message_id": done["mid"],
                "answer_id": int(answer_mid or 0),
                "agent_reactions": done["list"],
            })
        return done
    except Exception as exc:  # noqa: BLE001 - an emoji must never cost the saved answer
        print(f"[dm agent react] {slug}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return None


def _side_table(default, tag, read):
    """Result of `read()`, or `default` after logging when that side table is broken."""
    try:
        return read()
    except Exception as exc:  # noqa: BLE001 - a broken side table never hides the chat
        _log(tag, exc)
        return default


def _chat_assistant_name(store, session_id) -> str:
    chat = store.get_session(session_id) or {}
    slug = _assistant_of(chat)
    return _assistant_display_name(chat.get("brain") or "brain", slug) if slug else ""


def attach_reactions(store, session_id, msgs) -> None:
    """Decorates loaded messages, in place, with what the chat view draws beside them.

    Every answer gets `reaction` (the owner's, in the public contract shape, or None) and `pinned`
    (listed in the chat's table of contents). Every owner message the chat's assistant reacted to
    gets `agent_reactions`. A broken side table is logged and never hides the chat."""
    answers = [m["id"] for m in msgs if m.get("role") == "assistant"]
    by_owner = _side_table({}, "dm reactions", lambda: store.dm_reactions_for(session_id, answers))
    pinned = _side_table(
        set(), "message pins", lambda: store.pinned_message_ids(session_id, answers)
    )
    for msg in msgs:
        if msg.get("role") == "assistant":
            key = int(msg["id"])
            msg["reaction"] = reaction_values.public(by_owner.get(key))
            msg["pinned"] = key in pinned

    owned = [m for m in msgs if m.get("role") == "user" and m.get("id") is not None]
    if not owned:
        return
    owner_ids = [int(m["id"]) for m in owned]
    from_assistant = _side_table(
        {}, "dm agent reactions", lambda: store.dm_agent_reactions_for(session_id, owner_ids)
    )
    if not from_assistant:
        return
    label = _chat_assistant_name(store, session_id) or "?"
    for msg in owned:
        rows = from_assistant.get(int(msg["id"]))
        if rows:
            msg["agent_reactions"] = _assistant_reaction_chips(rows, label)


@router.get("/sessions/{session_id}/pins")
def sessions_pins(session_id: str):
    """Pinned answers of one chat, the latest pin first. The pin bar above the chat (Partners,
    Chat) shows the first and lists the rest, including answers older than the loaded part."""
    store = _store()
    absent = _no_chat_response(store, session_id)
    if absent is not None:
        return absent
    return {"ok": True, "pins": store.pinned_messages(session_id)}


# Why a pin request was turned down: HTTP status and the owner-facing text in both languages.
_PIN_REFUSALS = {
    "chat": (404, "Không có cuộc trò chuyện này", "No such chat"),
    "message": (404, "Không có tin này trong cuộc trò chuyện",
                "No such message in this chat"),
    "role": (409, "Chỉ ghim được câu trả lời", "Only answers can be pinned"),
}


def _pin_problem(store, session_id: str, message_id: int):
    """Key of _PIN_REFUSALS that stops this pin; None when the message is an answer of the chat."""
    if not store.get_session(session_id):
        return "chat"
    message = store.message_row(session_id, message_id)
    if message is None:
        return "message"
    return None if message.get("role") == "assistant" else "role"


def _pin_message(session_id: str, message_id: int, wanted: bool, to_front: bool):
    """(status, error text) of pinning one answer. Only Naota's answers can be pinned."""
    store = _store()
    problem = _pin_problem(store, session_id, int(message_id))
    if problem:
        status, vi, en = _PIN_REFUSALS[problem]
        return status, localefmt.chu(vi, en)
    store.set_message_pinned(session_id, int(message_id), wanted, top=to_front)
    return 200, ""


@router.post("/sessions/{session_id}/messages/{message_id}/pin")
async def sessions_message_pin(
    session_id: str,
    message_id: int,
    request: Request,
):
    """Pins an answer into the chat's table of contents, or unpins it. Body {"pinned": true|false};
    "top": true also moves a pinned answer to the front of the bar. Questions are listed anyway,
    so only answers take a pin. Nothing else is written and no turn starts."""
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001 - an empty or non-JSON body is answered with the 400 below
        payload = None
    wanted = payload.get("pinned") if isinstance(payload, dict) else None
    if not isinstance(wanted, bool):
        error = localefmt.chu("Thân yêu cầu không hợp lệ", "Invalid request body")
        return JSONResponse({"ok": False, "error": error}, status_code=400)
    to_front = payload.get("top") is True
    status, error = await asyncio.to_thread(_pin_message, session_id, message_id, wanted, to_front)
    if status != 200:
        return JSONResponse({"ok": False, "error": error}, status_code=status)
    return {"ok": True, "pinned": wanted}


# ---- A chat's assets: files Naota made and links it mentioned ---------------------------------
# Long chats produce dozens of documents (plans, landing pages, ad copy), and finding one meant
# scrolling back through everything. The list is worked out from the stored messages rather than
# recorded when a file is written: a record would only cover chats from that update on, while the
# chats that need it most are the old, long ones whose documents already exist.
#
# The price: only files Naota names in an answer are found. CLAUDE.md asks for a `[name](path)`
# link whenever a file is made for the user, so most are; a file written silently is not.
ASSET_LIST_MAX_FILES = 200  # per chat; enough for the longest chat, without an unbounded answer
ASSET_LIST_MAX_LINKS = 200
# The team archive pages through a single kind (`kind`, `q`, `offset`, `limit`), so it reaches every
# file and link and not just the newest 200 of the plain call (owner, 2026-11-19).
ASSET_KINDS = ("image", "file", "link")
ASSET_PAGE_MAX = 100
# Fields of an asset row the search box of the Info tab looks into.
_ASSET_SEARCH_FIELDS = ("name", "label", "brain_path", "url", "description")


def inside_brain(brain_root: Path, candidate: Path):
    """`candidate`, normalised, when it lies under `brain_root` and outside the junk folders that
    are never listed; None otherwise."""
    try:
        clean = Path(os.path.normpath(os.path.abspath(str(candidate))))
        clean.relative_to(brain_root)
    except (OSError, ValueError):
        return None
    if set(clean.parts) & set(channel_context._EXCLUDE_PARTS):
        return None
    return clean


def _asset_summary(brain_name: str, files: list, links: list) -> dict:
    images = sum(1 for entry in files if entry.get("image"))
    return {
        "ok": True,
        "brain": brain_name,
        "files": files[:ASSET_LIST_MAX_FILES],
        "links": links[:ASSET_LIST_MAX_LINKS],
        "counts": {"images": images, "files": len(files) - images, "links": len(links)},
    }


def _asset_pool(kind: str, files: list, links: list) -> list:
    if kind == "link":
        return links
    want_images = kind == "image"
    return [entry for entry in files if bool(entry.get("image")) == want_images]


@router.get("/sessions/{session_id}/assets")
def sessions_assets(
    session_id: str,
    brain: str = Query(""),
    kind: str = Query(""),
    q: str = Query(""),
    offset: int = Query(0),
    limit: int = Query(20),
):
    """Files Naota made and links it mentioned in THIS chat.

    Without `kind`: the newest 200 files and 200 links, and `counts` (images, files, links) with
    the real totals even when a list was cut. With `kind` image, file or link: one page of that
    kind, newest first, keeping only rows where every word of `q` appears in the name, label,
    path, url or description (accents and case ignored), returned as `items`, `total`, `offset`.

    File mentions come in two kinds and are trusted differently:

    - A markdown link `[name](path)` is a deliberate "here is your file", so it stays listed even
      after the file is gone (`exists: false`). Dropping it after a rename or move would look like
      a broken feature.
    - A bare path in the prose stays only while the file exists. A made-up path in an explanation
      looks exactly like a real one, so it has to prove itself by being on disk."""
    found = _session_asset_lists(session_id, brain)
    if found is None:
        return _not_found()
    brain_name, files, links = found
    if not kind:
        return _asset_summary(brain_name, files, links)
    if kind not in ASSET_KINDS:
        error = localefmt.chu("Loại không hợp lệ", "Unknown kind")
        return JSONResponse({"ok": False, "error": error}, status_code=400)
    matches = _assets_matching(_asset_pool(kind, files, links), q)
    # sort is stable, so rows with the same time keep the order of the plain list
    matches.sort(key=lambda entry: -(entry.get("ts") or 0))
    size = max(1, min(int(limit or 0), ASSET_PAGE_MAX))
    first = max(0, int(offset or 0))
    return {
        "ok": True,
        "brain": brain_name,
        "kind": kind,
        "total": len(matches),
        "offset": first,
        "limit": size,
        "items": matches[first:first + size],
    }


def _assets_matching(rows: list, query: str) -> list:
    """Rows holding every word of `query` somewhere in their searchable fields (accents and case
    ignored). An empty query keeps them all."""
    fold = sessions.SessionStore.fold_text
    words = fold(query or "").split()
    if not words:
        return list(rows)
    matched = []
    for row in rows:
        haystack = fold(" ".join(str(row.get(field) or "") for field in _ASSET_SEARCH_FIELDS))
        if all(word in haystack for word in words):
            matched.append(row)
    return matched


def _session_brain_name(row: dict) -> str:
    """Brain of a stored chat; "brain" when the row leaves it blank."""
    return (row.get("brain") or "brain").strip() or "brain"


def _mentioned_file_row(key, seen, brain_dir: Path, browse_top):
    """(first mention, list row) for one file the messages point at, or None when it is not listed.

    A markdown link keeps its file listed after the file is gone; a bare path counts only while the
    file is on disk."""
    linked, bare = seen.linked.get(key), seen.bare.get(key)
    path = (linked or bare)["p"]
    present = path.is_file()
    if not present:
        bare = None
    if not linked and not bare:
        return None
    try:
        stat = path.stat() if present else None
    except OSError:
        present, stat = False, None
    hits = [mention for mention in (linked, bare) if mention]
    # Label and image flag follow whichever mention came first, as someone reading the chat sees it.
    from_link = bool(linked) and not (bare and bare["first"] <= linked["first"])
    return min(hit["first"] for hit in hits), {
        # `path` is relative to the browse ceiling (what NaotaOpenNoteAt takes), `brain_path` to the
        # brain root (what the reader is shown).
        "path": _deps().files_rel(browse_top, path),
        "brain_path": _deps().files_rel(brain_dir, path),
        "name": path.name,
        "label": linked["label"] if from_link else "",
        "image": linked["image"] if from_link else False,
        "exists": present,
        "size": stat.st_size if stat else 0,
        "ts": max(hit["last"] for hit in hits)[0],
        "manual": False,
        "_real": str(path),
    }


def _scanned_assets(store, session_id: str, brain_dir: Path, browse_top):
    """(files, links) found in the messages, newest first.

    session_assets_scan remembers what earlier messages mention and only reads new ones, since the
    Info tab of a long team chat asks on every open. Whether a file exists is still checked here,
    on every call."""
    seen = session_assets_scan.mentions(store, session_id, brain_dir, inside_brain)
    keys = set(seen.linked) | set(seen.bare)
    rows = (_mentioned_file_row(key, seen, brain_dir, browse_top) for key in keys)
    ranked = [made for made in rows if made]
    ranked.sort(key=lambda pair: (-(pair[1]["ts"] or 0), pair[0]))
    newest_links = sorted(seen.links.values(), key=lambda hit: (-(hit["ts"] or 0), hit["first"]))
    links = [
        {"url": hit["url"], "ts": hit["ts"], "vai": hit["role"], "manual": False}
        for hit in newest_links
    ]
    return [row for _first, row in ranked], links


def _session_asset_lists(session_id: str, brain: str = ""):
    """Every file and link of one chat as (brain, files, links), uncapped; None for an unknown chat.

    Entries attached by hand come first in each list, then the ones found in the messages."""
    store = _store()
    chat = store.get_session(session_id)
    if not chat:
        return None
    brain_name = (brain or chat.get("brain") or "brain").strip() or "brain"
    brain_dir = Path(_deps().brain_root(brain_name)).resolve()
    browse_top = _deps().files_root(brain_name)
    found_files, found_links = _scanned_assets(store, session_id, brain_dir, browse_top)

    # Hand-attached entries are merged in when read and never overwrite a guess. On a clash the
    # hand-attached copy wins, because only it carries the id the unpin and remove buttons use.
    hand_files, hand_links = _manual_session_assets(session_id, chat)
    taken = {os.path.normcase(entry["_real"]) for entry in hand_files}
    files = hand_files + [entry for entry in found_files
                          if os.path.normcase(entry.get("_real") or "") not in taken]
    taken_urls = {entry["url"] for entry in hand_links}
    links = hand_links + [entry for entry in found_links if entry["url"] not in taken_urls]
    for entry in files:
        entry.pop("_real", None)
    return brain_name, files, links


def _note_of(notes: dict, kind: str, ref: str) -> str:
    return (notes.get((kind, ref)) or {}).get("description", "")


def _resolve_attached(brain_name: str, stored: str, is_folder: bool):
    """(path, present) of an attached entry, or (None, False) when the path cannot be served.

    It is a read path, so the browse ceiling applies (`_safe_serve_path`): that ceiling may sit
    above the brain root, and paths saved against either one must still resolve."""
    try:
        path = Path(_deps().safe_serve_path(brain_name, stored))
        return path, (path.is_dir() if is_folder else path.is_file())
    except Exception:  # noqa: BLE001 - a path outside the fence is listed as missing
        return None, False


def _manual_file_row(entry: dict, brain_name: str, brain_dir: Path, notes: dict) -> dict:
    """List row for one document the owner attached by hand, plus `_real`, the resolved path that
    is used to drop duplicates."""
    stored = entry.get("path") or ""
    is_folder = stored.endswith("/")  # a whole folder is saved with a trailing slash
    path, present = _resolve_attached(brain_name, stored, is_folder)
    short_name = entry.get("name") or stored.replace("\\", "/").rstrip("/").split("/")[-1]
    shown = stored
    if path:
        try:
            shown = _deps().files_rel(brain_dir, path)
        except ValueError:
            shown = stored  # outside the brain root (the ceiling is above it): show what was saved
    if is_folder and shown and not shown.endswith("/"):
        shown += "/"  # the slash is how a folder is told from a file without an extension
    is_image = not is_folder and os.path.splitext(stored)[1].lower() in _deps().img_exts()
    return {
        "id": entry.get("id"),
        "path": stored,
        "brain_path": shown,
        "name": path.name if path else short_name,
        "label": short_name,
        "image": is_image,
        "dir": is_folder,
        "exists": present,
        "size": 0,
        "ts": entry.get("added_at") or 0,
        "pinned": bool(entry.get("pinned")),
        "manual": True,
        "description": _note_of(notes, "file", stored),
        "_real": str(path) if path else stored,
    }


def _manual_link_row(entry: dict, notes: dict) -> dict:
    url = entry.get("url") or ""
    return {
        "id": entry.get("id"),
        "url": url,
        "label": entry.get("label") or "",
        "ts": entry.get("added_at") or 0,
        "vai": "",
        "pinned": bool(entry.get("pinned")),
        "manual": True,
        "description": _note_of(notes, "link", url),
    }


def _manual_session_assets(session_id: str, sess: dict):
    """(files, links) the owner attached to this chat by hand, shaped like the asset list rows.

    The brain is the chat's own and never the one in the URL: stored paths were checked against it
    when they were attached. A file that has since moved or been deleted stays with
    `exists: false`, since dropping it would look as if the owner's action had been lost."""
    store = _store()
    notes = store.session_asset_notes(session_id)  # one-line descriptions, keyed by (kind, ref)
    brain_name = _session_brain_name(sess)
    brain_dir = Path(_deps().brain_root(brain_name)).resolve()
    files = [
        _manual_file_row(entry, brain_name, brain_dir, notes)
        for entry in store.list_session_files(session_id)
    ]
    links = [_manual_link_row(entry, notes) for entry in store.list_session_links(session_id)]
    return files, links


# Attaching, detaching and pinning the documents and links of ONE chat. As with projects, the
# brain always comes from the stored chat and never from the client: a path only means something
# inside the brain the chat belongs to.

def _with_chat(session_id: str, action):
    """`action(chat row)` for a chat that exists, the 404 for one that does not."""
    chat = _store().get_session(session_id)
    return action(chat) if chat else _not_found()


def _pin_reply(pinned: str, setter) -> dict:
    """{"ok", "pinned"} after `setter(flag)` stored the pin flag read from the form field."""
    flag = _deps().form_flag_on(pinned)
    return {"ok": setter(flag), "pinned": flag}


def _assets_full_reply(vi_what: str, en_what: str):
    """The 400 for a chat that already holds as many documents or links as it may."""
    limit = sessions.SESSION_ASSETS_MAX
    vi_text = f"Cuộc này đã gắn đủ {limit} {vi_what}"
    message = localefmt.chu(vi_text, f"This chat already has the maximum of {limit} {en_what}")
    return JSONResponse({"error": message}, status_code=400)


def _http_url_refusal(url: str):
    """The 400 for anything but an http(s) URL, else None. `javascript:` or `file:` would otherwise
    be drawn as a clickable link."""
    if re.match(r"^https?://", url, re.I):
        return None
    vi_text = "URL phải bắt đầu bằng http:// hoặc https://"
    message = localefmt.chu(vi_text, "URL must start with http:// or https://")
    return JSONResponse({"error": message}, status_code=400)


def secret_text_refusal(text: str):
    """The 400 for text that looks like a secret or an injected command, else None.

    Both scans of `project_context.blocked_reason` run, so a pasted secret cannot ride along on
    every turn that loads the note. Blank text is never refused."""
    reason = project_context.blocked_reason(text) if (text or "").strip() else ""
    if not reason:
        return None
    en_text = "Not saved: the text looks like a secret or an injected command"
    message = localefmt.chu("Không lưu, vì nội dung " + reason, en_text)
    return JSONResponse({"error": message}, status_code=400)


@router.post("/sessions/{session_id}/assets/files")
def sessions_add_file(
    session_id: str,
    path: str = Form(...),
    name: str = Form(""),
):
    def attach(row):
        try:  # a file or a folder; the empty path is refused in there
            target = _deps().asset_target(_session_brain_name(row), path)
        except ValueError as bad:
            return JSONResponse({"error": str(bad)}, status_code=400)
        if not target:
            return _deps().asset_missing()
        stored, real_name, is_folder = target
        new_id = _store().add_session_file(session_id, stored, name or real_name)
        if new_id:
            return {"ok": True, "id": new_id, "dir": is_folder}
        return _assets_full_reply("tài liệu", "documents")

    return _with_chat(session_id, attach)


@router.post("/sessions/{session_id}/assets/describe")
def sessions_describe_asset(
    session_id: str,
    kind: str = Form(...),
    ref: str = Form(...),
    description: str = Form(""),
):
    """Saves the owner's one-line description of a document or link attached to this chat by hand.
    Team documents live in the team's chat, so they are described through here as well."""

    def describe(_chat):
        refused = secret_text_refusal(description)
        if refused:
            return refused
        noted = _store().set_session_asset_note(session_id, kind, ref, description, source="owner")
        return {"ok": True} if noted else _not_found()

    return _with_chat(session_id, describe)


@router.post("/sessions/{session_id}/assets/files/{file_id}/delete")
def sessions_del_file(session_id: str, file_id: str):
    """Detaches a document from the chat. The file stays on disk: it belongs to the brain."""
    def detach(_chat):
        return {"ok": _store().remove_session_file(session_id, file_id)}

    return _with_chat(session_id, detach)


@router.post("/sessions/{session_id}/assets/files/{file_id}/pin")
def sessions_pin_file(
    session_id: str,
    file_id: str,
    pinned: str = Form("1"),
):
    return _with_chat(session_id, lambda _c: _pin_reply(
        pinned, lambda flag: _store().set_session_file_pinned(session_id, file_id, flag)
    ))


@router.post("/sessions/{session_id}/assets/links")
def sessions_add_link(
    session_id: str,
    url: str = Form(...),
    label: str = Form(""),
):
    def attach(_chat):
        clean = (url or "").strip()
        refusal = _http_url_refusal(clean)
        if refusal:
            return refusal
        new_id = _store().add_session_link(session_id, clean, label)
        return {"ok": True, "id": new_id} if new_id else _assets_full_reply("link", "links")

    return _with_chat(session_id, attach)


@router.post("/sessions/{session_id}/assets/links/{link_id}/delete")
def sessions_del_link(session_id: str, link_id: str):
    def detach(_chat):
        return {"ok": _store().remove_session_link(session_id, link_id)}

    return _with_chat(session_id, detach)


@router.post("/sessions/{session_id}/assets/links/{link_id}/pin")
def sessions_pin_link(
    session_id: str,
    link_id: str,
    pinned: str = Form("1"),
):
    return _with_chat(session_id, lambda _c: _pin_reply(
        pinned, lambda flag: _store().set_session_link_pinned(session_id, link_id, flag)
    ))


# ---- Renaming, deleting and the history menu -----------------------------------------------------

@router.post("/sessions/{session_id}/rename")
def sessions_rename(session_id: str, title: str = Form(...)):
    _store().rename(session_id, title)
    return {"ok": True}


async def _forget_coding_state(session_id: str) -> None:
    # Per chat, the API engines' terminal keeps background processes, a folder and env vars, and
    # the checkpoint store keeps refs. Left behind, a dev server would run for ever.
    try:
        import coding_checkpoint
        import coding_terminal

        for cleanup in (coding_terminal.don_phien, coding_checkpoint.don_phien):
            await asyncio.to_thread(cleanup, session_id)
    except Exception:  # noqa: BLE001 - best effort, the chat is already gone
        pass


async def _forget_github_state(session_id: str) -> None:
    # The chat's GitHub worktrees go too, unless one still holds unsaved or unpushed work.
    try:
        import github_repos
        import github_store

        steps = (
            lambda: github_repos.forget_session(session_id),
            lambda: github_store.store().delete_session(session_id),
        )
        for step in steps:
            await asyncio.to_thread(step)
    except Exception as exc:  # noqa: BLE001 - best effort, the chat is already gone
        _log("github forget", exc)


async def _drop_session_side_state(session_id: str) -> None:
    """Clears what other parts keep for a chat once it is deleted. Every step is best effort."""
    await _forget_coding_state(session_id)
    await _forget_github_state(session_id)
    # Adaptive context is only a projection of the transcript, so it goes with it.
    adaptive = _deps().adaptive_context()
    if adaptive is None:
        return
    with contextlib.suppress(Exception):
        adaptive.state.delete(session_id)


@router.post("/sessions/{session_id}/delete")
async def sessions_delete(session_id: str):
    store = _store()
    # Files sent in the chat are deleted with it, so collect them while its messages still exist.
    sent = await asyncio.to_thread(_chat_files_before_delete, store, session_id)
    store.delete(session_id)
    warm_pool.POOL.forget(session_id)  # its warm engine process and prewarm recipe go too
    await _drop_session_side_state(session_id)
    removed = await asyncio.to_thread(
        chat_delete_files.remove_unused, store, sent, _deps().staging(), _deps().pending_work_texts
    )
    if removed.get("files"):
        freed_kb = removed["bytes"] // 1024
        summary = f"removed {removed['files']} sent files, {freed_kb} KB"
        print(f"[chat delete] {session_id}: {summary}", file=sys.stderr)
    return {"ok": True, "files_removed": removed.get("files", 0)}


def _chat_files_before_delete(store, session_id: str) -> dict:
    """Staged files the chat's messages refer to, as {name: (path, mtime)}, read right before the
    delete. Any failure gives {}: the staging sweep then handles those files and the delete still
    happens."""
    try:
        return chat_delete_files.files_of(store.message_texts(session_id), _deps().staging())
    except Exception as exc:  # noqa: BLE001 - the delete must not fail over the sent files
        reason = f"{type(exc).__name__}: {exc}"
        print(f"[chat delete] reading the sent files failed: {reason}", file=sys.stderr)
        return {}


def _form_switch(value) -> bool:
    """A history-menu switch from a form field: on unless it is "0", "false" or blank."""
    return str(value).strip() not in ("0", "false", "")


@router.post("/sessions/{session_id}/pin")
def sessions_pin(session_id: str, pinned: str = Form("1")):
    """Pins a chat to the top of the history list; pinned=0 unpins it."""
    _store().set_pinned(session_id, _form_switch(pinned))
    return {"ok": True}


@router.post("/sessions/{session_id}/archive")
def sessions_archive(session_id: str, archived: str = Form("1")):
    """Archives a chat from the history menu, archived=0 brings it back. Every message is kept, so
    memory and search still see it, and a new message from a person unarchives it on its own (see
    SessionStore.append_message)."""
    hidden = _form_switch(archived)
    _store().archive(session_id, hidden)
    return {"ok": True, "archived": hidden}


@router.post("/sessions/{session_id}/unread")
def sessions_unread(session_id: str):
    """"Mark as unread" in the history menu: the red dot stays until the chat is opened again."""
    return {"ok": True, "unread": _store().mark_unread(session_id)}


@router.post("/sessions/{session_id}/read")
async def sessions_read(session_id: str):
    """The owner is looking at this chat, so its replies are read now. If it was unread, a
    `session_read` event tells the other open tabs to clear the dot on its history row too."""
    store = _store()

    def mark() -> bool:
        was_unread = store.is_unread(session_id)
        store.mark_read(session_id)
        return was_unread

    was_unread = await asyncio.to_thread(mark)
    if was_unread:
        try:
            await _deps().chat_runtime().publish({"type": "session_read", "session_id": session_id})
        except Exception as exc:  # noqa: BLE001 - other tabs clear the dot on their next refresh
            reason = f"{type(exc).__name__}: {exc}"
            print(f"[sessions] session_read WebSocket: {reason}", file=sys.stderr)
    return {"ok": True, "was_unread": was_unread}


# ---- Model, reasoning level and project of a chat ---------------------------------------------

def _route_view_logged(model_cfg: dict, row: dict):
    """(True, the route view), or (False, None) after logging; the chip then shows the chosen
    model."""
    try:
        return True, _deps().route_view(model_cfg, row)
    except Exception as exc:  # noqa: BLE001 - the chip falls back to the chosen model
        _log("route view", exc)
        return False, None


def _model_settings() -> dict:
    return cfgmod.read_settings().get("model", {})


@router.get("/chat/route")
async def chat_route():
    """The model the first turn of a brand new chat would run on, for the model bar of an empty
    chat: while the main card is out of quota it shows the fallback. Existing chats get the same
    thing as `route` in their meta."""

    def compute():
        ok, view = _route_view_logged(_model_settings(), {})
        return view if ok else {}

    return await asyncio.to_thread(compute)


@router.get("/sessions/{session_id}/meta")
async def sessions_meta(session_id: str):
    """Asked every time a chat opens, so the reads run on a worker thread, not the event loop."""
    return await asyncio.to_thread(sessions_meta_sync, session_id)


def _meta_agent_reasoning(row: dict, slug: str, model_cfg: dict) -> None:
    """Reasoning fields of an assistant's chat: the level written in its agent file, unless a level
    was pinned for chatting with it. The pin wins in the chip, as it does in the turn."""
    # Always marked as an assistant's chat, even when the file cannot be read from here (another
    # spelling of the brain). Without `agent_slug` the chip would change the MAIN chat's level.
    row["agent_slug"] = slug
    row["agent_reasoning"] = _deps().agent_reasoning_default()
    with contextlib.suppress(Exception):
        front = _deps().read_md(_deps().agents_dir(row.get("brain") or "brain") / f"{slug}.md")[0]
        row["agent_reasoning"] = _deps().agent_reasoning(front)
    chat_level = _deps().agent_chat_level(model_cfg, row)
    if chat_level:
        row["agent_reasoning"] = chat_level
        row["agent_reasoning_pinned"] = True


def _meta_pin(row: dict, model_cfg: dict, core_chat: bool) -> None:
    """The pin that really applies to the chat, written onto its row."""
    if core_chat:
        # A Naota Core chat shows Naota Core's pin, never an older stamp left on the chat itself.
        core = _deps().core_pin(model_cfg)
        row["pinned_provider"] = core.get("provider") or None
        row["pinned_model"] = core.get("model") or None
        return
    # A chat with an assistant the owner never picked a model in shows the assistant's model or its
    # chat pin; `pin_source` tells the chip which of the two.
    shown = _deps().agent_chat_row(row, model_cfg)
    row["pinned_provider"] = shown.get("pinned_provider") or None
    row["pinned_model"] = shown.get("pinned_model") or None
    if shown.get("pin_source") is not None:
        row["pin_source"] = shown["pin_source"]


def sessions_meta_sync(session_id: str):
    """A chat's row WITHOUT its messages, for the model bar (GET /sessions/{id} would bring the
    whole conversation along).

    On top of the stored row: the pin that really applies (Naota Core and assistant chats have
    their own), `pin_ok` and `pin_limited_until` because the server quietly falls back when a pin
    is broken, the reasoning level of an assistant chat, and `route`, the card the next turn will
    run on (a fallback while the chosen one is out of quota)."""
    row = _store().get_session(session_id)
    if not row:
        return _not_found()
    model_cfg = _model_settings()
    core_chat = naota_core.is_core_channel(row.get("channel"))
    _meta_pin(row, model_cfg, core_chat)
    pinned = (row.get("pinned_provider") or "").strip()
    if pinned:
        healthy, limited_until = _deps().pin_health(model_cfg, pinned)
        row["pin_ok"] = healthy
        if limited_until:
            row["pin_limited_until"] = limited_until
    assistant = _assistant_of(row)
    if assistant:
        _meta_agent_reasoning(row, assistant, model_cfg)
    elif core_chat:
        # Naota Core is an assistant for the level chip as well, with a level of its own.
        row["agent_slug"] = naota_core.SLUG
        row["agent_reasoning"] = _deps().core_reasoning(model_cfg)
    ok, view = _route_view_logged(model_cfg, row)
    if ok:
        row["route"] = view
    return row


def _bad(status: int, vi: str, en: str, ok_field: bool = True) -> JSONResponse:
    body = {"ok": False} if ok_field else {}
    body["error"] = localefmt.chu(vi, en)
    return JSONResponse(body, status_code=status)


@router.post("/agents/{slug}/reasoning")
async def agent_set_reasoning(
    slug: str,
    level: str = Form(...),
    brain: str = Form("brain"),
):
    """Sets one assistant's reasoning level (from its settings or its chat's model bar). Only the
    `reasoning` key of the frontmatter is rewritten, under the lock every agent write takes."""
    for valid, vi, en in (
        (skill_router.valid_file_slug(slug), "Trợ lý không hợp lệ", "Invalid assistant"),
        (level in engine.REASONING_LEVELS, "Mức suy luận không hợp lệ",
         "Invalid reasoning level"),
    ):
        if not valid:
            return _bad(400, vi, en)
    saved = {"ok": True, "slug": slug, "reasoning": level}
    if naota_core.is_core_slug(slug):
        # Naota Core has no agent file: its level is in settings, apart from the main `reasoning`.
        core_level = {"model": {"core_reasoning": level}}
        await asyncio.to_thread(cfgmod.update_settings, core_level)
        return saved
    agent_file = _deps().agents_dir(brain) / f"{slug}.md"

    def write_level():
        with _deps().agent_meta_lock():
            if not agent_file.is_file():
                return _bad(404, "Không tìm thấy trợ lý", "Assistant not found")
            front, body = _deps().read_md(agent_file)
            _deps().write_md(agent_file, {**(front or {}), "reasoning": level}, body)
            return saved

    return await asyncio.to_thread(write_level)


def _optional_brain_key(brain: str):
    """Brain key of a form field, or None when the field is blank."""
    return _deps().brain_key(brain) if (brain or "").strip() else None


@router.post("/sessions/{session_id}/model")
async def sessions_set_model(
    session_id: str, provider: str = Form(""), model: str = Form(""), brain: str = Form("")
):
    """Pins a model for this chat only; an empty provider removes the pin.

    With `brain` a missing row is created, because the dashboard makes chat ids itself and the
    model can be changed before the first message goes out. This deliberately skips
    _set_main_model: that one writes a usage mark for switching the GLOBAL brain, and per-chat pins
    there would litter the token chart."""
    outcome = await _deps().pin_chat_model(
        session_id, provider, model, brain=_optional_brain_key(brain), agent_pin=True
    )
    if not outcome.get("ok"):
        return JSONResponse({"error": outcome["error"]}, status_code=outcome["status"])
    return outcome


@router.post("/sessions/{session_id}/reasoning")
async def sessions_set_reasoning(
    session_id: str,
    level: str = Form(""),
    brain: str = Form(""),
):
    """Pins the thinking level of ONE chat window (empty clears it and settings apply again), so
    windows never take each other's level. Global settings, the model card and the assistant's
    file are not touched."""
    wanted = (level or "").strip()
    if wanted and wanted not in engine.REASONING_LEVELS:
        vi_text = "mức suy nghĩ không hợp lệ"
        return _bad(400, vi_text, "invalid reasoning level", ok_field=False)
    store = _store()
    stored = await asyncio.to_thread(
        store.set_pinned_reasoning, session_id, wanted, brain=_optional_brain_key(brain)
    )
    if not stored:
        return _bad(404, "phiên không tồn tại", "session does not exist", ok_field=False)
    reply = {"ok": True, "pinned_reasoning": wanted or None}
    # In an assistant's chat the level also becomes that assistant's chat level for its next
    # chats; its background work keeps the level from its settings.
    row = _store().get_session(session_id) or {}
    assistant = _assistant_of(row)
    if assistant:
        home = row.get("brain") or brain or "brain"
        await asyncio.to_thread(_deps().set_agent_chat_reasoning, home, assistant, wanted)
        reply["scope"] = "agent"
    return reply


@router.post("/sessions/{session_id}/project")
def sessions_set_project(
    session_id: str,
    project_id: str = Form(""),
    brain: str = Form(""),
):
    """Moves a chat into a project, or out of every project with an empty project_id.

    With `brain` a missing row is created: the dashboard makes the chat id when Send is pressed,
    and this is how a new chat started inside an open project lands in it from its first message
    (see sessions.set_project)."""
    target = (project_id or "").strip()
    store = _store()
    if target and not store.get_project(target):
        return _bad(404, "project không tồn tại", "project does not exist", ok_field=False)
    if not store.set_project(session_id, target, brain=_optional_brain_key(brain)):
        return _not_found()
    # The owner decided where this chat lives, so the automatic filing leaves it alone from now on.
    chat_sorting.sorter.owner_touched(session_id)
    return {"ok": True}


# The wording /openapi.json shows for each route. It is the API text clients already read, so it
# stays as it was while the docstrings above explain the code; register() puts it on the routes.
_OPENAPI_TEXT = {
    "sessions_list": (
        "Chats of a brain for the history column.\n\n- project: empty = every chat, \"none\" = "
        "chats outside any project, otherwise a project id.\n- channel: empty = every chat "
        "except partner channels (agent:/workflow:); set = that channel only (the Partners\n  "
        "page opening one assistant or workflow).\n- bots=1: for an `agent:<slug>` channel, "
        "also the chats of the customer bots running that agent. Only the history\n  column "
        "asks for it. Off by default, because when the Partners page picks \"the latest chat "
        "to continue\" (limit=1)\n  a customer's chat must never be picked, or the owner's "
        "message would land in it.\n- archived=1: the archived chats only. Every answer "
        "carries `archived_count` for the \"Archived\" row.\n- unread_first=1: unread chats "
        "right after the pinned ones."
    ),
    "sessions_new": (
        "Opens an EMPTY chat on a partner or Coding channel before its first message, so the "
        "first turn already knows\nwhich assistant or workflow it talks to. Ordinary chats "
        "still get their id from the browser.\n\n`project_id`: the project chosen in that "
        "assistant's history column; the chat starts inside it, so the first turn\ngets the "
        "project's instructions, documents and GitHub repos. An unknown project, or one of "
        "another brain, is\nignored and the chat opens outside any project instead of failing."
    ),
    "sessions_search": (
        "Full-text search over chats, run in the thread pool (plain `def`).\n\nchannel: empty "
        "= every channel (search bar of the Chat page); set = that channel only (search box "
        "in the history\ncolumn of one assistant or workflow on the Partners page). bots=1 "
        "adds that agent's bot chats, as in /sessions."
    ),
    "sessions_unread_summary": (
        "Unread replies per rail entry; a red dot is all the owner wants for partners, chats "
        "and teams (2026-11-19).\n`chat` counts the Chat page, `workspace` the Partners page; "
        "teams have their own `GET /teams/unread`. Chats in\n`skip` (_unread_skip) are not "
        "counted.\n\n`workspace` only counts what the Partners page can show a dot for "
        "(_partner_unread): chats of an assistant or\nworkflow that still exists in this "
        "brain. A deleted assistant or an old Coding chat used to light the rail with\n"
        "nothing on the page to click."
    ),
    "sessions_get": (
        "One chat with its messages.\n\n- limit=0 (default): every message, the shape older "
        "callers rely on.\n- limit=N: the last N messages plus `has_more` and `total`. A long "
        "chat opens on its newest answer and loads the\n  older part through "
        "/sessions/{id}/messages while scrolling up.\n- tools=0 (with limit, 2026-11-05): "
        "stored tool calls are left out. The chat view never shows them and they can\n  be "
        "most of the payload; the default keeps them for every other caller."
    ),
    "sessions_messages": (
        "Messages older than the cursor (before_ts, before_id), asked when the chat is "
        "scrolled up; without a cursor the\nnewest ones, like /sessions/{id}?limit=N. A plain "
        "`def`, so the SQLite read stays off the event loop."
    ),
    "sessions_pins": (
        "A chat's pinned answers, most recently pinned first. The pin bar above the chat "
        "(Partners, Chat) shows the\nfirst one and lists the others, answers older than the "
        "loaded part of the chat included."
    ),
    "sessions_message_pin": (
        "Pins an answer into the chat's table of contents or unpins it: body {\"pinned\": "
        "true|false}, with \"top\": true\nto bring a pinned answer to the front of the bar. "
        "Only Naota's answers can be pinned (questions are listed\nanyway). Nothing else is "
        "written and no turn starts."
    ),
    "sessions_assets": (
        "Files Naota made and links it mentioned in THIS chat.\n\nWithout `kind`: the newest "
        "200 files and 200 links, plus `counts` (images, files, links) holding the real "
        "totals\neven when a list is cut. With `kind` = image | file | link: one page of that "
        "kind, newest first, kept only when\nevery word of `q` is in the name, label, path, "
        "url or description (accents and case ignored), as `items`, `total`\nand `offset`.\n\n"
        "Files come from two kinds of mention, trusted differently:\n\n- A markdown link "
        "`[name](path)` is a deliberate \"here is your file\", so it stays even when the file "
        "is gone\n  (marked `con: false`). Dropping it silently after a rename or move would "
        "look like a broken feature.\n- A bare path in prose stays only when the file exists: "
        "a hypothetical path in an explanation looks just like a\n  real one, so it has to "
        "prove itself by being there."
    ),
    "sessions_describe_asset": (
        "Save the owner's one-line description of a document or link attached to this chat "
        "by hand. Team documents live in\nthe team's chat, so they are described here too."
    ),
    "sessions_del_file": (
        "Detach a document from the chat. The file itself stays on disk, it belongs to the "
        "brain."
    ),
    "sessions_pin": (
        "Pin a chat to the top of the history list; pinned=0 unpins it."
    ),
    "sessions_archive": (
        "Archive a chat from the history menu, or bring it back with archived=0. Its "
        "messages are all kept, so memory and\nsearch still see it, and a new message from a "
        "person unarchives it by itself (SessionStore.append_message)."
    ),
    "sessions_unread": (
        "History menu \"Mark as unread\": the red dot stays until the chat is opened again."
    ),
    "sessions_read": (
        "The owner is looking at this chat, so its replies count as read. When the chat was "
        "unread, a `session_read`\nevent tells the other open tabs to clear the dot on its "
        "history row as well."
    ),
    "chat_route": (
        "The model the first turn of a brand new chat would run on, for the model bar of an "
        "empty chat (it shows a\nfallback card while the main one is out of quota). Existing "
        "chats get the same thing as `route` in their meta."
    ),
    "sessions_meta": (
        "Asked each time a chat opens, so the reads happen on a worker thread rather than "
        "the event loop."
    ),
    "agent_set_reasoning": (
        "Change one assistant's reasoning level (its settings or the model bar of its chat). "
        "Only the `reasoning` key of\nthe frontmatter is rewritten, under the lock every "
        "agent write takes."
    ),
    "sessions_set_model": (
        "Pin a model for this chat only; an empty provider removes the pin.\n\nWith `brain` "
        "the row is created when missing, because the dashboard makes chat ids itself and "
        "the model can be\nchanged before the first message is sent. This does not go through "
        "_set_main_model on purpose: that one logs a\nusage mark for switching the GLOBAL "
        "brain, and a per-chat pin there would litter the token chart."
    ),
    "sessions_set_reasoning": (
        "Pin the thinking level of ONE chat window (empty clears it and the settings apply "
        "again), so windows never pick\nup each other's level. Global settings, the model "
        "card and the assistant's file stay untouched."
    ),
    "sessions_set_project": (
        "Put a chat into a project, or take it out with an empty project_id.\n\nWith `brain` a "
        "missing row is created: the dashboard makes the chat id when Send is pressed, so "
        "this is how a new\nchat started inside an open project lands in it from its first "
        "message (see sessions.set_project)."
    ),
}


def register(app, deps: ChatSessionsDeps) -> None:
    """Keeps main's helpers for the routes, then mounts them."""
    _wired.append(deps)
    for route in router.routes:
        if route.name in _OPENAPI_TEXT:
            route.description = _OPENAPI_TEXT[route.name]
    app.include_router(router)
