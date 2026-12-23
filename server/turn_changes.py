"""What one chat turn changed in the brain, and the "created, undo" line for it.

Evidence is the disk before and after the turn, never the model's words.
This unit only reads the brain; the caller stores the message.

    before = snapshot(root)                      # when the turn starts
    items = changes(root, before, chat_id, busy) # when it ends
    text = message(brain_key, items, pick)       # "" when there is nothing to say
"""
from __future__ import annotations

import json
import os
import time

MARK = "<!-- NAOTA_DOI: "  # other units recognise the message by this exact prefix
END = " -->"
MAX_ROWS = 6      # imposed: the line under an answer shows at most six changes
MAX_TEXT = 120    # imposed: titles and ids are cut at this many characters
KINDS = ("reminder", "loop", "agent", "workflow", "skill")  # also the row order
ACTS = ("new", "updated", "removed")

_REMINDERS = ("Naota", "reminders.json")
_ALIVE = ("pending", "paused")  # any other status is over: losing it is housekeeping
_FOLDERS = {
    "loop": ("Naota", "loops"),
    "agent": ("agents",),
    "workflow": ("workflows",),
    "skill": ("skills",),
}
_OFF = ".disabled"
_JOIN = " · "
_VERBS = {  # imposed wording, with _NOUNS: customers already read these words
    "new": ("Đã tạo", "Created"),
    "updated": ("Đã sửa", "Edited"),
    "removed": ("Đã gỡ", "Removed"),
}
_NOUNS = {
    "reminder": ("lịch", "schedule"),
    "loop": ("việc lặp", "loop"),
    "agent": ("cộng sự", "assistant"),
    "workflow": ("quy trình", "workflow"),
    "skill": ("kỹ năng", "skill"),
}


def _text(value) -> str:
    """Any scalar as text; lone surrogates replaced so the caller can store UTF-8."""
    if value is None or isinstance(value, (dict, list, tuple, bool)):
        return ""
    return str(value).encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _stem(name: str) -> str:
    return name[:-3] if name.lower().endswith(".md") else name


def _reminders(root: str):
    """{id: (status, title, chat, created_at)}. None: file absent. False: unreadable."""
    try:
        with open(os.path.join(root, *_REMINDERS), encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except Exception:  # half-written, damaged, not text
        return False
    rows = data.get("reminders") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return False
    found = {}
    for row in rows:
        if not isinstance(row, dict) or not _text(row.get("id")):
            continue
        title = _text(row.get("label")).strip() or _text(row.get("text")).strip()
        found[_text(row["id"])] = (
            _text(row.get("status")).strip(),
            title,
            _text(row.get("chat_id")).strip(),
            row.get("created_at"),
        )
    return found


def _scan(folder: str, nested: bool):
    """(live, off) for one kind. None: folder absent. False: unreadable.

    live maps slug to (mtime_ns, size), or to None when that one stat failed.
    off is the set of switched-off slugs. No file content is read here.
    """
    try:
        with os.scandir(folder) as listing:
            entries = list(listing)
    except FileNotFoundError:
        return None
    except OSError:
        return False
    live = {}
    for entry in entries:
        if entry.name.startswith("."):
            continue
        slug = entry.name if nested else _stem(entry.name)
        try:
            if nested:
                info = os.stat(os.path.join(entry.path, "SKILL.md"))
            elif slug != entry.name and entry.is_file():
                info = entry.stat()
            else:
                continue
            live[slug] = (info.st_mtime_ns, info.st_size)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            live[slug] = None  # unknown: left out of the comparison on both sides
    off = set()
    try:
        with os.scandir(os.path.join(folder, _OFF)) as listing:
            off = {entry.name if nested else _stem(entry.name) for entry in listing}
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError:
        return False  # cannot tell switched-off from deleted
    return live, off


def _head(path: str) -> dict:
    """name and owner_chat from the leading block; stops at its closing line."""
    found = {}
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as handle:
            if handle.readline().strip() != "---":
                return found
            for line in handle:
                if line.strip() == "---":
                    break
                key, colon, value = line.partition(":")
                key = key.rstrip()  # an indented key keeps its indent: not top level
                if colon and key in ("name", "owner_chat") and key not in found:
                    value = value.strip()
                    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                        value = value[1:-1]
                    found[key] = _text(value).strip()
    except OSError:
        pass
    return found


def _other_web(owner: str, chat: str) -> bool:
    return bool(chat) and owner.startswith("web:") and owner != chat


def _mine(owner: str, chat: str, born, root: str, busy) -> bool:
    """The three ownership rules, in order."""
    if chat and owner == chat:
        return True
    if _other_web(owner, chat):
        return False
    if busy is None:
        return True
    try:
        moment = float(born)
    except (TypeError, ValueError):
        moment = time.time()  # no birth time recorded: ask about right now
    try:
        return not busy(root, moment)
    except Exception:  # a broken probe means "no background job"
        return True


def snapshot(root) -> dict:
    """The "before" picture. Lists folders, stats files, reads only the reminder file."""
    root = os.fspath(root)
    picture = {"reminder": _reminders(root)}
    for kind, parts in _FOLDERS.items():
        picture[kind] = _scan(os.path.join(root, *parts), kind == "skill")
    return picture


def changes(root, before, chat_id=None, busy=None) -> list:
    """[{kind, id, title, act}] for what this chat's turn changed, ordered and capped.

    before: what snapshot() returned; empty or None gives []. busy(root, unix_seconds)
    answers "was a background job running in this brain at that moment".
    """
    if not isinstance(before, dict) or not before:
        return []
    root = os.fspath(root)
    chat = _text(chat_id).strip()
    found = []

    old, now = before.get("reminder", False), _reminders(root)
    # Unreadable on either side, or gone afterwards: conclude nothing about reminders.
    if isinstance(now, dict) and (old is None or isinstance(old, dict)):
        old = old or {}
        for rid, (status, title, owner, born) in now.items():
            if status == "cancelled" or rid in old:
                continue
            if _mine(owner, chat, born, root, busy):
                found.append(("reminder", rid, title or rid, "new"))
        for rid, was in old.items():
            if was[0] not in _ALIVE:
                continue
            row = now.get(rid)
            if row is None or (row[0] == "cancelled" and not _other_web(row[2], chat)):
                found.append(("reminder", rid, was[1] or rid, "removed"))

    for kind, parts in _FOLDERS.items():
        folder = os.path.join(root, *parts)
        old, now = before.get(kind, False), _scan(folder, kind == "skill")
        if old is False or not now:
            continue  # a vanished folder is a dropped drive, not a mass removal
        (live0, off0), (live1, off1) = old or ({}, set()), now
        for slug, seen in live1.items():
            if seen is None:
                continue
            if slug in live0:
                if live0[slug] is None or live0[slug] == seen:
                    continue
            elif slug in off0:
                continue  # switched back on: it is not new, and undo would delete it
            name = slug + ".md" if kind != "skill" else os.path.join(slug, "SKILL.md")
            head = _head(os.path.join(folder, name))
            if _mine(head.get("owner_chat", ""), chat, seen[0] / 1e9, root, busy):
                act = "updated" if slug in live0 else "new"
                found.append((kind, slug, head.get("name") or slug, act))
        for slug, was in live0.items():
            if was is not None and slug not in live1 and slug not in off1:
                found.append((kind, slug, slug, "removed"))

    # Reminders tie on the last key, so the stable sort keeps them in file order.
    found.sort(key=lambda row: (KINDS.index(row[0]), row[3] == "removed",
                                "" if row[0] == "reminder" else row[1]))
    return _clean([dict(zip(("kind", "id", "title", "act"), row)) for row in found])


def _clean(items) -> list:
    """Rows as they may be written: our five kinds, known acts, capped sizes."""
    rows = []
    for item in items if isinstance(items, (list, tuple)) else ():
        if not isinstance(item, dict) or item.get("kind") not in KINDS:
            continue  # chat_project rows belong to another unit
        ident, act = _text(item.get("id")), item.get("act")
        if not ident:
            continue
        if act not in ACTS:
            act = "updated"  # no undo button: the safe reading of an unknown act
        if len(ident) > MAX_TEXT and act == "new":
            act = "updated"  # a cut id no longer names the thing undo would delete
        title = _text(item.get("title"))[:MAX_TEXT]
        rows.append(
            {"kind": item["kind"], "id": ident[:MAX_TEXT], "title": title, "act": act}
        )
        if len(rows) == MAX_ROWS:
            break
    return rows


def block(brain, items) -> str:
    """The hidden block, or "" when no row is ours."""
    rows = _clean(items)
    if not rows:
        return ""
    body = json.dumps({"brain": _text(brain), "items": rows}, ensure_ascii=False)
    # The page cuts at the first "-->" and parses the rest as JSON, so no angle
    # bracket may survive; \u003c and \u003e are plain JSON and read back unchanged.
    return MARK + body.replace("<", "\\u003c").replace(">", "\\u003e") + END


def plain(items, pick) -> str:
    """The same changes in words, for Telegram and screen readers.

    pick(vietnamese, english) returns the sentence in the owner's language.
    """
    vi, en = [], []
    for row in _clean(items):
        name = row["title"] if row["title"].strip() else row["id"]  # verbatim
        verb, noun = _VERBS[row["act"]], _NOUNS[row["kind"]]
        vi.append(f"{verb[0]} {noun[0]}: {name}")
        en.append(f"{verb[1]} {noun[1]}: {name}")
    return pick(_JOIN.join(vi), _JOIN.join(en)) if vi else ""


def message(brain, items, pick) -> str:
    """The whole stored message: block first, then the plain words. "" for nothing."""
    head = block(brain, items)
    return head + "\n" + plain(items, pick) if head else ""
