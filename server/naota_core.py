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

import hashlib
import json
import os
import threading
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import fastyaml

SLUG = "naota-core"
CHANNEL = "agent:" + SLUG
NAME = "Naota Core"
BLOCK_TITLE = "NAOTA CORE"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFINITION_PATH = PROJECT_ROOT / "system" / "agents" / f"{SLUG}.md"

IDENTITY_REL = Path("Naota") / "core.json"
NAME_MAX = 40
STYLE_MAX = 300
_BANNED_DASHES = {chr(0x2014), chr(0x2013)}   # long dashes are banned in every text Naota writes

# Where a brain keeps its agents. main.py swaps in its own resolver, because an older brain may still use
# `Naota/agents` and a fresh `agents/` folder beside it would hide those agents.
AGENTS_DIR: Callable[[Any], Path] = lambda root: Path(str(root)) / "agents"

# One reentrant lock guards the definition cache, the default-chat map and the brain files.
_lock = threading.RLock()
_master: Dict[str, Any] = {"mtime": None, "value": None}


# ---------------------------------------------------------------- small shared pieces

def is_core_slug(slug: Any) -> bool:
    return str(slug or "").strip().lower() == SLUG


def is_core_channel(channel: Any) -> bool:
    return str(channel or "") == CHANNEL


def _has_root(root: Any) -> bool:
    return bool(str(root or "").strip())


def _replace_file(path: Path, text: str) -> None:
    """Write through a sibling temp file so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _load_json_dict(path: Optional[Path]) -> Dict[str, Any]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _dump_json(path: Path, data: Dict[str, Any]) -> None:
    _replace_file(path, json.dumps(data, ensure_ascii=False, indent=1))


def _split_markdown(text: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """(frontmatter dict, body) of an agent file. The dict is None when the YAML is unreadable, {} when
    there is no frontmatter or it is not a mapping. The body comes back unstripped."""
    parts = fastyaml.split_frontmatter(text)
    if not parts:
        return {}, text
    try:
        meta = fastyaml.safe_load(parts[0]) or {}
    except Exception:  # noqa: BLE001 - any YAML error means "no usable frontmatter"
        return None, parts[1]
    return (meta if isinstance(meta, dict) else {}), parts[1]


def _sha(text: Any) -> str:
    """Short fingerprint of an instruction body, to tell a seeded body from an edited one."""
    return hashlib.sha256(str(text or "").strip().encode("utf-8")).hexdigest()[:16]


def _one_line(raw: Any, limit: int) -> str:
    flat = "".join(" " if (ord(ch) < 32 or ch in _BANNED_DASHES) else ch for ch in str(raw or ""))
    return " ".join(flat.split())[:limit].strip()


def clean_name(raw: Any) -> str:
    """The name on one line, without control characters or long dashes, cut to NAME_MAX. "" = no own name."""
    return _one_line(raw, NAME_MAX)


def clean_style(raw: Any) -> str:
    return _one_line(raw, STYLE_MAX)


# ---------------------------------------------------------------- the master definition

def _parse_master() -> Dict[str, str]:
    meta: Dict[str, Any] = {}
    body = ""
    try:
        found, raw_body = _split_markdown(DEFINITION_PATH.read_text(encoding="utf-8"))
        if found is not None:   # unreadable YAML drops the whole file, as if it were missing
            meta, body = found, raw_body
    except Exception:  # noqa: BLE001 - a damaged master must never stop a chat
        meta, body = {}, ""
    role = str(meta.get("role") or "")
    return {
        "name": NAME,   # the display name is fixed here, whatever the file says
        "role": role,
        "role_en": str(meta.get("role_en") or role),
        "body": str(body or "").strip(),
    }


def definition() -> Dict[str, str]:
    """{name, role, role_en, body} from the shipped master. Re-read only when the file's mtime moves."""
    try:
        stamp = DEFINITION_PATH.stat().st_mtime
    except OSError:
        stamp = None
    with _lock:
        cached = _master["value"]
        if cached is None or _master["mtime"] != stamp:
            cached = _parse_master() if stamp is not None else {
                "name": NAME, "role": "", "role_en": "", "body": ""}
            _master["mtime"], _master["value"] = stamp, cached
        return dict(cached)


# ---------------------------------------------------------------- the brain's own agent file

def core_path(root: Any) -> Optional[Path]:
    if not _has_root(root):
        return None
    return Path(AGENTS_DIR(root)) / f"{SLUG}.md"


def _identity_path(root: Any) -> Optional[Path]:
    return Path(str(root)) / IDENTITY_REL if _has_root(root) else None


def _read_file(path: Path) -> Tuple[Dict[str, Any], str]:
    """(meta, stripped body) of an agent file; ({}, "") when it cannot be read."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}, ""
    meta, body = _split_markdown(text)
    return (meta or {}), body.strip()


def _write_file(path: Path, meta: Dict[str, Any], body: str) -> None:
    import yaml
    head = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).strip()
    _replace_file(path, f"---\n{head}\n---\n\n{body}\n")


def _legacy_name(root: Any) -> str:
    """A name an older version kept in `Naota/core.json`; it moves into the agent file once."""
    return clean_name(_load_json_dict(_identity_path(root)).get("name"))


def _seed_meta(root: Any, master: Dict[str, str]) -> Dict[str, Any]:
    # Key order is the order the file is written in, so keep it stable.
    return {
        "type": "agent",
        "name": _legacy_name(root) or NAME,
        "slug": SLUG,
        "role": master["role"],
        "skills": [],
        "system": True,
        "seed_sha": _sha(master["body"]),
        "updated": date.today().strftime("%Y-%m-%d"),
    }


def _repair(meta: Dict[str, Any], body: str, master: Dict[str, str]) -> Tuple[str, bool]:
    """Bring an existing file up to date in place. Returns (body, whether anything changed)."""
    dirty = False
    seed = str(meta.get("seed_sha") or "")
    untouched = bool(seed) and _sha(body) == seed
    if master["body"] and untouched and _sha(master["body"]) != seed:
        body = master["body"]
        meta["seed_sha"] = _sha(body)
        dirty = True
    wrong_kind = meta.get("type") != "agent" or meta.get("slug") != SLUG or meta.get("system") is not True
    if wrong_kind:
        meta.update(type="agent", slug=SLUG, system=True)
        dirty = True
    if not str(meta.get("name") or "").strip():
        meta["name"] = NAME
        dirty = True
    return body, dirty


def ensure_file(root: Any) -> Optional[Path]:
    """Path of the brain's `agents/naota-core.md`, seeding it from the master if absent and keeping
    `system: true` set. A body nobody edited follows a newer master. None when there is no brain."""
    path = core_path(root)
    if path is None:
        return None
    with _lock:
        master = definition()
        if not path.is_file():
            _write_file(path, _seed_meta(root, master), master["body"])
            return path
        meta, body = _read_file(path)
        body, dirty = _repair(meta, body, master)
        if dirty:
            _write_file(path, meta, body or master["body"])
        return path


def read_core(root: Any) -> Tuple[Dict[str, Any], str]:
    """(meta, body) of the brain's Naota Core file, seeded when absent. No brain: ({}, master body)."""
    path = ensure_file(root)
    fallback = definition()["body"]
    if path is None:
        return {}, fallback
    meta, body = _read_file(path)
    return meta, (body or fallback)


def role_text(meta: Dict[str, Any], lang_pick: Callable[[str, str], str]) -> str:
    """The role line for the screen: the master's wording in the screen language while the owner kept
    it, otherwise exactly what the owner wrote."""
    master = definition()
    mine = str((meta or {}).get("role") or "")
    if mine and mine != master["role"]:
        return mine
    return lang_pick(master["role"], master["role_en"])


# ---------------------------------------------------------------- name and style

def identity(root: Any) -> Dict[str, Any]:
    """{'name', 'style', 'asked'} for the brain at `root`. An empty name means it is still Naota Core."""
    if not _has_root(root):
        return {"name": "", "style": "", "asked": False}
    own = clean_name(read_core(root)[0].get("name"))
    if own == NAME:
        own = ""
    extra = _load_json_dict(_identity_path(root))
    return {
        "name": own,
        "style": clean_style(extra.get("style")),
        "asked": bool(extra.get("asked")) or bool(own),
    }


def set_identity(root: Any, *, name: Any = None, style: Any = None, asked: Optional[bool] = None) -> Dict[str, Any]:
    """Update only what is passed. Passing a name, even "", answers the naming question. The name goes
    into the agent file, the same field the agent editor writes."""
    side = _identity_path(root)
    if side is None:
        raise ValueError("no brain")
    with _lock:
        if name is not None:
            path = ensure_file(root)
            meta, body = _read_file(path)
            meta["name"] = clean_name(name) or NAME
            _write_file(path, meta, body or definition()["body"])
        extra = _load_json_dict(side)
        extra.pop("name", None)   # the name lives in the agent file now
        if name is not None:
            extra["asked"] = True
        if style is not None:
            extra["style"] = clean_style(style)
        if asked is not None:
            extra["asked"] = bool(asked) or bool(extra.get("asked"))
        _dump_json(side, extra)
    return identity(root)


def display_name(root: Any) -> str:
    return identity(root)["name"] or NAME


def identity_block(root: Any) -> str:
    """Bullet lines on name and style, appended under the role block for the brain at `root`."""
    me = identity(root)
    if me["name"]:
        notes = [f"Your name in this brain: **{me['name']}**, chosen by the user. Use it when you speak of "
                 "yourself; \"Naota Core\" now only names the system role."]
    elif me["asked"]:
        notes = ["You have no name of your own yet. If the user ever gives you one, store it with "
                 "`naota_core_name` op=set."]
    else:
        notes = ["You have NO name of your own yet. In your first reply, first do whatever the user asked, "
                 "then ask ONE short, warm question: what would they like to call you? Offer 2-3 names that "
                 "fit them, and call `naota_core_name` op=asked in that same turn. A name they choose is "
                 "stored with op=set name=...; if they pass, stay Naota Core and never ask again."]
    if me["style"]:
        notes.append(f"Style agreed with the user: {me['style']}")
    return "\n\n" + "\n".join(f"- {line}" for line in notes)


# ---------------------------------------------------------------- what the model and the agent list see

def _role_header(body: str) -> str:
    return f"\n\n# === {BLOCK_TITLE} ===\n{body}"


def prompt_block(root: Any = None) -> str:
    """Role block for a Naota Core turn. With `root` it uses that brain's file (instructions, skills, own
    name); without, the master text alone. "" when there are no instructions."""
    if not root:
        body = definition()["body"]
        return _role_header(body) if body else ""
    meta, body = read_core(root)
    if not body:
        return ""
    skills = [str(s) for s in (meta.get("skills") or []) if str(s).strip()]
    tail = f"\n\nSkills assigned to you to use first: {', '.join(skills)}." if skills else ""
    return _role_header(body) + tail + identity_block(root)


def list_entry(last_chat_at: float = 0.0, root: Any = None) -> Dict[str, Any]:
    """The first row of GET /agents, shaped like any brain agent plus the system flags. With `root`,
    name, role and skills come from the brain's file. `system_name` is always "Naota Core"; the caller
    localises the role through `role_text`."""
    master = definition()
    if root:
        meta, me = read_core(root)[0], identity(root)
    else:
        meta, me = {}, {"name": "", "style": ""}
    return {
        "slug": SLUG,
        "name": me["name"] or NAME,
        "system_name": NAME,
        "custom_name": me["name"],
        "style": me["style"],
        "role": str(meta.get("role") or master["role"]),
        "skills": list(meta.get("skills") or []),
        "model": "",
        "model_provider": "",
        "tags": [],
        "tag_keys": [],
        "group": "",
        "pinned": True,
        "avatar": {},
        "system": True,
        "protected": True,
        "last_chat_at": float(last_chat_at or 0),
    }


# ---------------------------------------------------------------- one default chat per brain

def _map_path() -> Path:
    import config as cfgmod
    return Path(cfgmod.STATE_DIR) / "naota_core.json"


def _read_map() -> Dict[str, str]:
    raw = _load_json_dict(_map_path())
    return {str(k): str(v) for k, v in raw.items() if isinstance(v, str) and v}


def current_default(brain_key: str) -> str:
    """The stored pointer, unchecked and never created (tests, diagnostics)."""
    return _read_map().get(str(brain_key or ""), "")


def default_session(store: Any, brain_key: str, *, title: str = NAME,
                    same_brain: Optional[Callable[[str, str], bool]] = None) -> str:
    """Session id of this brain's default Naota Core chat, created when missing, deleted or archived.
    Lookup and creation share one lock, so concurrent callers end up with a single chat."""
    key = str(brain_key or "")
    matches = same_brain or (lambda a, b: a == b)

    def still_good(row: Optional[dict]) -> bool:
        return bool(row) and is_core_channel(row.get("channel")) and not row.get("archived") \
            and matches(str(row.get("brain") or ""), key)

    with _lock:
        pointers = _read_map()
        sid = pointers.get(key)
        if sid and still_good(store.get_session(sid)):
            return sid
        sid = store.create_session(brain=key, title=title, channel=CHANNEL)
        pointers[key] = sid
        try:
            _dump_json(_map_path(), pointers)
        except OSError:
            pass   # the chat is made; failing the report over the pointer would be worse
        return sid
