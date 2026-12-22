"""Naota Core, the system assistant that every brain shows first and nobody can delete.

Where its words come from
    The app ships one master text, `system/agents/naota-core.md`. Each brain also gets its own
    `agents/naota-core.md`, written from that master the first time it is needed and then edited in the
    normal agent editor (name, role, skills, instructions). As long as the owner has not touched the
    instructions, the brain copy follows the master on every app update; the first real edit makes the
    copy the owner's and updates stop overwriting it. Memory, lessons and chats in the brain are never
    part of this.

What a Naota Core turn is
    Not a persona. It is an ordinary Naota turn (CLAUDE.md, MEMORY.md, every tool) with one extra role
    block from `prompt_block`. Its chats sit on channel `agent:naota-core`, so pages that list agent chats
    show them, and `workflow_chat.persona_cua_phien` finds no persona there. It has no account and no
    rights of its own: the turn that runs it decides what it may do.

The default chat
    Reports that name no chat land in one Naota Core chat per brain. `STATE_DIR/naota_core.json` maps
    brain key to that session id. If the person deletes or archives the chat, the next report opens a new,
    empty one instead of reviving the old text or writing into a chat they put away.

Own name and style
    The owner may rename it (the `name` field of the brain file) and agree on a style of speaking. The
    style, and whether the naming question was already asked, live in `Naota/core.json`.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

import fastyaml

SLUG = "naota-core"
CHANNEL = f"agent:{SLUG}"
NAME = "Naota Core"
BLOCK_TITLE = "NAOTA CORE"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFINITION_PATH = PROJECT_ROOT.joinpath("system", "agents", SLUG + ".md")

IDENTITY_REL = Path("Naota", "core.json")
NAME_MAX, STYLE_MAX = 40, 300

# Control characters and both long dashes turn into spaces before a name or style is stored: Naota
# never writes a long dash anywhere.
_TO_SPACE = {code: " " for code in range(32)} | {0x2013: " ", 0x2014: " "}

# Where a brain keeps its agents. main.py swaps in its own resolver, because an older brain may still use
# `Naota/agents` and a fresh `agents/` folder beside it would hide those agents.
AGENTS_DIR: Callable[[Any], Path] = lambda root: Path(str(root)) / "agents"

# Seeded agent files list their keys in this order; yaml keeps it because sort_keys is off.
_SEED_KEYS = ("type", "name", "slug", "role", "skills", "system", "seed_sha", "updated")
_EMPTY_MASTER = {"name": NAME, "role": "", "role_en": "", "body": ""}

# Reentrant, because set_identity holds it while calling ensure_file, which takes it again.
_lock = threading.RLock()


def is_core_slug(slug: Any) -> bool:
    return SLUG == str(slug or "").strip().lower()


def is_core_channel(channel: Any) -> bool:
    return CHANNEL == str(channel or "")


def _brain(root: Any) -> Path | None:
    """The brain folder, or None when `root` is empty or only whitespace."""
    text = str(root or "")
    return Path(text) if text.strip() else None


# ---------------------------------------------------------------- files on disk

def _atomic_write(target: Path, text: str) -> None:
    """Swap in the whole text at once, so a reader sees either the old file or the new one.

    The staging name carries the process and thread, so two writers never share one temp file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(f".{target.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        staging.write_text(text, encoding="utf-8")
        os.replace(staging, target)
    finally:
        staging.unlink(missing_ok=True)


def _json_object(source: Path | None) -> dict[str, Any]:
    """A JSON object read from `source`; {} for no path, a missing or broken file, or a non-object."""
    if source is None:
        return {}
    try:
        loaded = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        loaded = None
    return loaded if isinstance(loaded, dict) else {}


def _save_json(target: Path, data: dict[str, Any]) -> None:
    _atomic_write(target, json.dumps(data, ensure_ascii=False, indent=1))


def _frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Split an agent file into (meta, body).

    meta is None when the YAML block cannot be parsed, and {} when there is no block or it is not a
    mapping. The body keeps its whitespace."""
    halves = fastyaml.split_frontmatter(text)
    if not halves:
        return {}, text
    head, rest = halves[0], halves[1]
    try:
        parsed = fastyaml.safe_load(head)
    except Exception:  # noqa: BLE001 - whatever the YAML error, the header is unusable
        return None, rest
    return (parsed if isinstance(parsed, dict) else {}), rest


def _sha(text: Any) -> str:
    """Short fingerprint of an instruction body, to tell a seeded body from an edited one."""
    normalized = str(text or "").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _read_file(path: Path) -> tuple[dict[str, Any], str]:
    """(meta, stripped body) of an agent file; ({}, "") when it cannot be read."""
    try:
        meta, body = _frontmatter(path.read_text(encoding="utf-8"))
    except OSError:
        return {}, ""
    return meta or {}, body.strip()


def _write_file(path: Path, meta: dict[str, Any], body: str) -> None:
    import yaml

    header = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip()
    _atomic_write(path, "---\n" + header + "\n---\n\n" + body + "\n")


# ---------------------------------------------------------------- name and style cleaning

def _single_line(raw: Any, limit: int) -> str:
    words = str(raw or "").translate(_TO_SPACE).split()
    return " ".join(words)[:limit].strip()


def clean_name(raw: Any) -> str:
    """The name on one line, without control characters or long dashes, cut to NAME_MAX. "" = no own name."""
    return _single_line(raw, NAME_MAX)


def clean_style(raw: Any) -> str:
    """The agreed speaking style on one line, cleaned like a name and cut to STYLE_MAX."""
    return _single_line(raw, STYLE_MAX)


# ---------------------------------------------------------------- the master text shipped with the app

class _MasterCache:
    """The parsed master file, kept until its modification time changes."""

    def __init__(self) -> None:
        self.stamp: float | None = None
        self.value: dict[str, str] | None = None

    @staticmethod
    def _parse() -> dict[str, str]:
        try:
            meta, body = _frontmatter(DEFINITION_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - a damaged master must never stop a chat
            meta, body = None, ""
        if meta is None:  # unreadable YAML drops the whole file, as if it were missing
            meta, body = {}, ""
        role = str(meta.get("role") or "")
        return {
            "name": NAME,  # the display name is fixed here, whatever the file says
            "role": role,
            "role_en": str(meta.get("role_en") or role),
            "body": str(body or "").strip(),
        }

    def get(self) -> dict[str, str]:
        try:
            stamp: float | None = DEFINITION_PATH.stat().st_mtime
        except OSError:
            stamp = None
        with _lock:
            if self.value is None or stamp != self.stamp:
                self.value = dict(_EMPTY_MASTER) if stamp is None else self._parse()
                self.stamp = stamp
            return dict(self.value)


_master = _MasterCache()


def definition() -> dict[str, str]:
    """{name, role, role_en, body} from the shipped master. Re-read only when the file's mtime moves."""
    return _master.get()


# ---------------------------------------------------------------- the brain's own agent file

def core_path(root: Any) -> Path | None:
    if _brain(root) is None:
        return None
    return Path(AGENTS_DIR(root)) / (SLUG + ".md")


def _identity_path(root: Any) -> Path | None:
    folder = _brain(root)
    return folder / IDENTITY_REL if folder is not None else None


def _legacy_name(root: Any) -> str:
    """A name an older version kept in `Naota/core.json`; it moves into the agent file once."""
    return clean_name(_json_object(_identity_path(root)).get("name"))


def _seed_meta(root: Any, master: dict[str, str]) -> dict[str, Any]:
    values = (
        "agent",
        _legacy_name(root) or NAME,
        SLUG,
        master["role"],
        [],
        True,
        _sha(master["body"]),
        _dt.date.today().isoformat(),
    )
    return dict(zip(_SEED_KEYS, values))


def _is_marked_system(meta: dict[str, Any]) -> bool:
    return meta.get("type") == "agent" and meta.get("slug") == SLUG and meta.get("system") is True


def _bring_up_to_date(meta: dict[str, Any], body: str, master: dict[str, str]) -> tuple[str, bool]:
    """Fix an existing file's header in place and refresh an untouched body.

    Returns the body to keep and whether the file needs writing."""
    changed = False
    seeded_with = str(meta.get("seed_sha") or "")
    master_body = master["body"]
    if seeded_with and master_body and _sha(body) == seeded_with != _sha(master_body):
        body = master_body
        meta["seed_sha"] = _sha(master_body)
        changed = True
    if not _is_marked_system(meta):
        meta.update(type="agent", slug=SLUG, system=True)
        changed = True
    if not str(meta.get("name") or "").strip():
        meta["name"] = NAME
        changed = True
    return body, changed


def ensure_file(root: Any) -> Path | None:
    """Path of the brain's `agents/naota-core.md`, seeding it from the master if absent and keeping
    `system: true` set. A body nobody edited follows a newer master. None when there is no brain."""
    target = core_path(root)
    if target is None:
        return None
    with _lock:
        master = definition()
        if target.is_file():
            meta, body = _read_file(target)
            body, changed = _bring_up_to_date(meta, body, master)
            if changed:
                _write_file(target, meta, body or master["body"])
        else:
            _write_file(target, _seed_meta(root, master), master["body"])
    return target


def read_core(root: Any) -> tuple[dict[str, Any], str]:
    """(meta, body) of the brain's Naota Core file, seeded when absent. No brain: ({}, master body)."""
    target = ensure_file(root)
    master_body = definition()["body"]
    if target is None:
        return {}, master_body
    meta, body = _read_file(target)
    return meta, body or master_body


def role_text(meta: dict[str, Any], lang_pick: Callable[[str, str], str]) -> str:
    """The role line for the screen: the master's wording in the screen language while the owner kept
    it, otherwise exactly what the owner wrote."""
    master = definition()
    written = str((meta or {}).get("role") or "")
    kept_master = not written or written == master["role"]
    return lang_pick(master["role"], master["role_en"]) if kept_master else written


# ---------------------------------------------------------------- name and style

def identity(root: Any) -> dict[str, Any]:
    """{'name', 'style', 'asked'} for the brain at `root`. An empty name means it is still Naota Core."""
    if _brain(root) is None:
        return {"name": "", "style": "", "asked": False}
    chosen = clean_name(read_core(root)[0].get("name"))
    own = "" if chosen == NAME else chosen
    side = _json_object(_identity_path(root))
    return {
        "name": own,
        "style": clean_style(side.get("style")),
        "asked": bool(own) or bool(side.get("asked")),
    }


def _rename(root: Any, name: Any) -> None:
    target = ensure_file(root)
    meta, body = _read_file(target)
    meta["name"] = clean_name(name) or NAME
    _write_file(target, meta, body or definition()["body"])


def set_identity(root: Any, *, name: Any = None, style: Any = None,
                 asked: bool | None = None) -> dict[str, Any]:
    """Update only what is passed. Passing a name, even "", answers the naming question. The name goes
    into the agent file, the same field the agent editor writes."""
    side_path = _identity_path(root)
    if side_path is None:
        raise ValueError("no brain")
    with _lock:
        if name is not None:
            _rename(root, name)
        side = _json_object(side_path)
        side.pop("name", None)  # the name lives in the agent file now
        if name is not None or asked is not None:
            # Once answered it stays answered: asked=False never clears an earlier yes.
            side["asked"] = name is not None or bool(asked) or bool(side.get("asked"))
        if style is not None:
            side["style"] = clean_style(style)
        _save_json(side_path, side)
    return identity(root)


def display_name(root: Any) -> str:
    chosen = identity(root)["name"]
    return chosen if chosen else NAME


_NAMED = ("Your name in this brain: **{name}**, chosen by the user. Use it when you speak of "
          "yourself; \"Naota Core\" now only names the system role.")
_ASKED_BEFORE = ("You have no name of your own yet. If the user ever gives you one, store it with "
                 "`naota_core_name` op=set.")
_ASK_NOW = ("You have NO name of your own yet. In your first reply, first do whatever the user asked, "
            "then ask ONE short, warm question: what would they like to call you? Offer 2-3 names that "
            "fit them, and call `naota_core_name` op=asked in that same turn. A name they choose is "
            "stored with op=set name=...; if they pass, stay Naota Core and never ask again.")


def identity_block(root: Any) -> str:
    """Bullet lines on name and style, appended under the role block for the brain at `root`."""
    me = identity(root)
    if me["name"]:
        lines = [_NAMED.format(name=me["name"])]
    else:
        lines = [_ASKED_BEFORE if me["asked"] else _ASK_NOW]
    if me["style"]:
        lines.append("Style agreed with the user: " + me["style"])
    return "\n\n" + "\n".join("- " + line for line in lines)


# ---------------------------------------------------------------- what the model and the agent list see

def _role_header(body: str) -> str:
    return "\n\n# === " + BLOCK_TITLE + " ===\n" + body


def prompt_block(root: Any = None) -> str:
    """Role block for a Naota Core turn. With `root` it uses that brain's file (instructions, skills, own
    name); without, the master text alone. "" when there are no instructions."""
    if root:
        meta, body = read_core(root)
    else:
        meta, body = None, definition()["body"]
    if not body:
        return ""
    if meta is None:
        return _role_header(body)
    assigned = [str(item) for item in meta.get("skills") or [] if str(item).strip()]
    hint = ("\n\nSkills assigned to you to use first: " + ", ".join(assigned) + ".") if assigned else ""
    return _role_header(body) + hint + identity_block(root)


def list_entry(last_chat_at: float = 0.0, root: Any = None) -> dict[str, Any]:
    """The first row of GET /agents, shaped like any brain agent plus the system flags. With `root`,
    name, role and skills come from the brain's file. `system_name` is always "Naota Core"; the caller
    localises the role through `role_text`."""
    meta: dict[str, Any] = read_core(root)[0] if root else {}
    me = identity(root) if root else {"name": "", "style": ""}
    own = me["name"]
    return dict(
        slug=SLUG,
        name=own or NAME,
        system_name=NAME,
        custom_name=own,
        style=me["style"],
        role=str(meta.get("role") or definition()["role"]),
        skills=list(meta.get("skills") or []),
        model="",
        model_provider="",
        tags=[],
        tag_keys=[],
        group="",
        pinned=True,
        avatar={},
        system=True,
        protected=True,
        last_chat_at=float(last_chat_at or 0),
    )


# ---------------------------------------------------------------- one default chat per brain

def _map_path() -> Path:
    import config

    return Path(config.STATE_DIR, "naota_core.json")


def _read_map() -> dict[str, str]:
    pointers = _json_object(_map_path())
    return {str(brain): sid for brain, sid in pointers.items() if isinstance(sid, str) and sid}


def current_default(brain_key: str) -> str:
    """The stored pointer, unchecked and never created (tests, diagnostics)."""
    return _read_map().get(str(brain_key or ""), "")


def default_session(store: Any, brain_key: str, *, title: str = NAME,
                    same_brain: Callable[[str, str], bool] | None = None) -> str:
    """Session id of this brain's default Naota Core chat, created when missing, deleted or archived.
    Lookup and creation share one lock, so concurrent callers end up with a single chat."""
    key = str(brain_key or "")
    belongs = same_brain if same_brain is not None else str.__eq__

    def reusable(row: dict | None) -> bool:
        if not row or row.get("archived"):
            return False
        return is_core_channel(row.get("channel")) and bool(belongs(str(row.get("brain") or ""), key))

    with _lock:
        pointers = _read_map()
        known = pointers.get(key)
        if known and reusable(store.get_session(known)):
            return known
        fresh = store.create_session(brain=key, title=title, channel=CHANNEL)
        pointers[key] = fresh
        try:
            _save_json(_map_path(), pointers)
        except OSError:
            pass  # the chat is made; failing the report over the pointer would be worse
        return fresh
