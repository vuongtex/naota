"""File chats into projects: on request, on its own after a turn, or as suggestions.

Everything the module needs from the app arrives through Ports; see cach-noi.md.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from chat_sorter_text import OWNER_MESSAGES, SURE, ChatText, ProjectIndex, Verdict, as_text

log = logging.getLogger(__name__)

LOG_FILE = "project_assign_log.jsonl"
SEEN_FILE = "project_match_seen.json"

# Where each number comes from: table "Con so" in quyet-dinh.md.
DEFAULT_ROWS = 20
MAX_ROWS = 100                    # imposed by H31: what owners get in one call today
CHAT_POOL = 400                   # newest unfiled chats one suggestion list looks at
LONG_CHAT = 2 * OWNER_MESSAGES    # past this, reading a whole chat brings nothing new
CHATS_PER_PROJECT = 30
REASON_CHARS = 200
SEEN_CHECKS = 200                 # oldest entries looked up each time the seen book grows

# Outcome codes
FILED = "filed"
UNFILED = "unfiled"
UNCHANGED = "unchanged"
NO_CHAT = "no_chat"
OTHER_BRAIN = "other_brain"
NO_PROJECT = "no_project"
IN_OTHER_PROJECT = "in_other_project"
NOT_SAVED = "not_saved"


@dataclass(frozen=True)
class Ports:
    """What the app lends us. Any of these may raise; that is handled here."""
    list_projects: Callable[[], list]                 # light records, every brain
    get_project: Callable[[str], Any]                 # full record or None
    list_chats: Callable[..., list]                   # (limit=, project_id=, unfiled=)
    get_chat: Callable[[str], Any]                    # record or None
    get_messages: Callable[[str], list]               # whole chat, oldest first
    set_project: Callable[[str, str], Any]            # truthy when saved; "" takes it out
    same_brain: Callable[[str, str], bool]            # (stored spelling, working brain)
    read_settings: Callable[[], Any]                  # whole settings dict
    state_dir: Callable[[], Any]
    pick_text: Callable[[str, str], str]              # (vietnamese, english)
    place_if_unfiled: Callable[[str, str], Any] | None = None  # atomic, truthy when placed
    first_messages: Callable[[str, int], list] | None = None   # the owner's first n messages


@dataclass(frozen=True)
class Outcome:
    code: str
    chat_id: str = ""
    project_id: str = ""
    project_name: str = ""
    previous_id: str = ""     # where the chat was, "" for outside every project
    previous_name: str = ""

    @property
    def ok(self) -> bool:
        return self.code in (FILED, UNFILED, UNCHANGED)

    @property
    def changed(self) -> bool:
        return self.code in (FILED, UNFILED)


@dataclass(frozen=True)
class Suggestion:
    chat_id: str
    chat_title: str
    project_id: str
    project_name: str
    level: str                # "sure" or "maybe"
    score: int                # 10 per matching word
    words: tuple[str, ...]

    @property
    def reason(self) -> str:
        return ", ".join(self.words)


@dataclass(frozen=True)
class Notice:
    act: str                  # "moved" or "suggest"
    text: str
    block: str
    chat_id: str
    project_id: str
    project_name: str
    words: tuple[str, ...]


# One lock for the process: every sorter instance shares the same two files.
_FILES = threading.RLock()


def _one_line(text: Any) -> str:
    return " ".join(as_text(text).split())


def _rows(value: Any) -> list[dict]:
    return [row for row in value or () if isinstance(row, dict)]


def _project_of(chat: dict) -> str:
    return as_text(chat.get("project_id"))


class ChatSorter:
    def __init__(self, ports: Ports):
        self._ports = ports
        self._unsaved: set[str] = set()   # told chats the seen file refused to take

    def auto_enabled(self) -> bool:
        """True only for a literal true under chat.auto_project."""
        try:
            return self._ports.read_settings()["chat"]["auto_project"] is True
        except Exception:
            return False

    # ---- on request -------------------------------------------------------

    def file_chat(self, chat_id: str, project_id: str, brain: str, *,
                  by: str = "owner", reason: str = "", move: bool = False) -> Outcome:
        """Put a chat in a project. Pass move=True only when the owner agreed to move it."""
        try:
            same = self._brain_test(brain)
            before = self._find_chat(chat_id, same)
            if isinstance(before, Outcome):
                return before
            name = self._project_name(project_id, same)
            if name is None:
                return Outcome(NO_PROJECT, chat_id)
            saved = False
            if not before:
                saved, before = self._place(chat_id, project_id)
            there = (chat_id, project_id, name, before, before and self._project_name(before, same) or "")
            if before == project_id:
                self._claim(chat_id)
                return Outcome(UNCHANGED, *there)
            if before and not move:
                return Outcome(IN_OTHER_PROJECT, *there)
            if saved or before and self._ports.set_project(chat_id, project_id):
                self._claim(chat_id)
                self._write_log(chat_id, before, project_id, by, reason)
                return Outcome(FILED, *there)
        except Exception:
            log.exception("chat could not be filed")
        return Outcome(NOT_SAVED, as_text(chat_id))

    def unfile_chat(self, chat_id: str, brain: str, *,
                    by: str = "owner", reason: str = "") -> Outcome:
        """Take a chat out of its project; it will not be filed automatically again."""
        try:
            same = self._brain_test(brain)
            before = self._find_chat(chat_id, same)
            if isinstance(before, Outcome):
                return before
            if not before or self._ports.set_project(chat_id, ""):
                self._claim(chat_id)
                if not before:
                    return Outcome(UNCHANGED, chat_id)
                self._write_log(chat_id, before, "", by, reason)
                return Outcome(UNFILED, chat_id, "", "", before, self._project_name(before, same) or "")
        except Exception:
            log.exception("chat could not be taken out")
        return Outcome(NOT_SAVED, as_text(chat_id))

    def owner_touched(self, chat_id: str) -> None:
        """Tell us the owner dragged this chat in or out of a project in the interface."""
        if as_text(chat_id):
            self._claim(chat_id)

    # ---- after each turn --------------------------------------------------

    def after_turn(self, chat_id: str, brain: str, brain_key: str | None = None) -> Notice | None:
        """File or suggest for one chat. Returns what to show the owner, usually None."""
        if not self.auto_enabled() or not as_text(chat_id):
            return None
        try:
            return self._after_turn(chat_id, brain, brain if brain_key is None else brain_key)
        except Exception:
            # Runs behind a finished answer: failing quietly beats breaking the chat.
            log.exception("automatic filing failed")
            return None

    def _after_turn(self, chat_id: str, brain: str, brain_key: str) -> Notice | None:
        same = self._brain_test(brain)
        chat = self._ports.get_chat(chat_id)
        if not chat or _project_of(chat) or not same(chat.get("brain")) or self._told(chat_id):
            return None
        projects = self._projects(same)
        text = self._chat_text(chat, chat_id) if projects else None
        verdict = self._index(projects, same).judge(text) if text else None
        # Booked before filing: a crash in between skips one chat, whereas the
        # other order could file a chat again after the owner undid it.
        if verdict is None or not self._claim(chat_id):
            return None
        if verdict.level != SURE:
            now = self._ports.get_chat(chat_id)
            # The owner may have placed or deleted it while we were reading.
            return self._notice(chat_id, verdict, brain_key) if now and not _project_of(now) else None
        saved, taken_by = self._place(chat_id, verdict.project_id)
        if saved:
            self._write_log(chat_id, "", verdict.project_id, "auto", ", ".join(verdict.words))
            return self._notice(chat_id, verdict, brain_key)
        if not taken_by:
            self._release(chat_id)
        return None

    def _notice(self, chat_id: str, verdict: Verdict, brain_key: str) -> Notice:
        # Shown in a chat line, so the name must not open or close a hidden comment.
        name = _one_line(verdict.project_name).replace("<!--", "<! --").replace("-->", "-- >")
        if verdict.level == SURE:
            act = "moved"
            vi = f'Đã tự xếp cuộc chat này vào dự án "{name}". Nếu chưa đúng thì gỡ ra được ngay.'
            en = f'This chat was filed under the project "{name}". If that is wrong, it can be taken out right away.'
        else:
            act = "suggest"
            vi = f'Cuộc chat này có thể thuộc dự án "{name}". Hiện chưa xếp vào đâu.'
            en = f'This chat may belong to the project "{name}". It has not been filed anywhere.'
        try:
            text = self._ports.pick_text(vi, en)
        except Exception:
            text = vi  # the chat is already filed, so the owner must see something
        body = json.dumps({"brain": str(brain_key), "items": [{
            "kind": "chat_project", "id": chat_id, "pid": verdict.project_id,
            "title": verdict.project_name, "act": act}]}, ensure_ascii=False)
        # JSON escapes keep the exact name for the reader while no comment mark can appear.
        body = body.replace("<", "\\u003c").replace(">", "\\u003e")
        return Notice(act, text, f"<!-- NAOTA_DOI: {body} -->", chat_id,
                      verdict.project_id, verdict.project_name, verdict.words)

    # ---- suggestions (read only) ------------------------------------------

    def suggest(self, brain: str, *, project_id: str = "", limit: Any = DEFAULT_ROWS,
                skip: Iterable[str] | None = None) -> list[Suggestion]:
        """Unfiled chats of this brain that fit a project, best first. Changes nothing."""
        same = self._brain_test(brain)
        projects = self._projects(same)
        if not projects:
            return []
        try:
            limit = min(int(limit), MAX_ROWS)
        except OverflowError:
            limit = MAX_ROWS   # infinity is still a request for more than the cap
        except (TypeError, ValueError):
            limit = 0
        index, skipped, found = self._index(projects, same), set(skip or ()), []
        for chat in self._unfiled(same):
            if chat["id"] in skipped:
                continue
            verdict = index.judge(self._chat_text(chat, chat["id"]))
            if verdict and project_id in ("", None, verdict.project_id):
                found.append((chat, verdict))
        # A stable sort, so equal rows stay newest first.
        found.sort(key=lambda row: (row[1].level != SURE, -row[1].strength))
        return [Suggestion(chat["id"], _one_line(chat.get("title")) or _one_line(chat.get("preview")),
                           v.project_id, v.project_name, v.level, v.score, v.words)
                for chat, v in found[:limit if limit > 0 else DEFAULT_ROWS]]

    def _unfiled(self, same: Callable) -> list[dict]:
        """Newest unfiled chats of the brain.

        Not asked by brain name: one brain is stored under several spellings. The page
        grows instead, so a busy brain on the same machine cannot bury a quiet one.
        """
        size = CHAT_POOL
        while True:
            rows = self._chats(limit=size, unfiled=True)
            mine = [r for r in rows if as_text(r.get("id")) and not _project_of(r) and same(r.get("brain"))]
            if len(mine) >= CHAT_POOL or len(rows) < size:
                return mine[:CHAT_POOL]
            size *= 4   # keeps all the re-reading under a third of the last page

    # ---- reading the store ------------------------------------------------

    def _brain_test(self, brain: str) -> Callable[[Any], bool]:
        known: dict[str, bool] = {}

        def same(stored: Any) -> bool:
            name = as_text(stored)
            if name not in known:
                try:
                    known[name] = bool(self._ports.same_brain(name, brain))
                except Exception:
                    known[name] = False   # unsure means not ours: brains must not leak
            return known[name]
        return same

    def _projects(self, same: Callable) -> list[dict]:
        return [p for p in _rows(self._ports.list_projects()) if as_text(p.get("id")) and same(p.get("brain"))]

    def _index(self, projects: list[dict], same: Callable) -> ProjectIndex:
        loaded = []
        for light in projects:
            try:
                full = self._ports.get_project(light["id"]) or {}
            except Exception:
                log.exception("project could not be read")
                full = {}
            members = self._chats(limit=CHATS_PER_PROJECT, project_id=light["id"])
            loaded.append(({**light, **full}, [c for c in members if same(c.get("brain"))]))
        return ProjectIndex(loaded)

    def _chats(self, **query: Any) -> list[dict]:
        try:
            return _rows(self._ports.list_chats(**query))
        except Exception:
            log.exception("chat list failed")
            return []

    def _chat_text(self, chat: dict, chat_id: str) -> ChatText:
        said: list[Any] = []
        try:
            if self._ports.first_messages:
                said = self._ports.first_messages(chat_id, OWNER_MESSAGES)
            elif (chat.get("msg_count") or 0) <= LONG_CHAT:
                said = self._ports.get_messages(chat_id)
        except Exception:
            log.exception("messages could not be read")
        said = [m.get("content") for m in _rows(said) if m.get("role") == "user"]
        return ChatText(chat.get("title"), said or [chat.get("preview")])

    def _find_chat(self, chat_id: Any, same: Callable) -> str | Outcome:
        """Project the chat is in, or why it may not be touched."""
        chat = self._ports.get_chat(chat_id) if as_text(chat_id).strip() else None
        if not chat:
            return Outcome(NO_CHAT, as_text(chat_id))
        return _project_of(chat) if same(chat.get("brain")) else Outcome(OTHER_BRAIN, chat_id)

    def _project_name(self, project_id: Any, same: Callable) -> str | None:
        """None when this brain has no such project; other brains' names never get out."""
        project = self._ports.get_project(project_id) if as_text(project_id).strip() else None
        return as_text(project.get("name")) if project and same(project.get("brain")) else None

    def _place(self, chat_id: str, project_id: str) -> tuple[bool, str]:
        """File a chat only while it is in no project. Returns (saved, project that got there first)."""
        if self._ports.place_if_unfiled and self._ports.place_if_unfiled(chat_id, project_id):
            return True, ""
        # The plain write creates unknown chats and overwrites, so look right before using it.
        chat = self._ports.get_chat(chat_id)
        if not chat or _project_of(chat) or self._ports.place_if_unfiled:
            return False, _project_of(chat or {})
        return bool(self._ports.set_project(chat_id, project_id)), ""

    # ---- files ------------------------------------------------------------

    def _seen_path(self) -> Path:
        return Path(self._ports.state_dir()) / SEEN_FILE

    def _read_seen(self) -> dict[str, int]:
        """Chats that have had their one notice, or that the owner has already placed."""
        try:
            text = self._seen_path().read_bytes().decode("utf-8-sig", "replace")
        except FileNotFoundError:
            return {}
        try:
            data = json.loads(text)
        except ValueError:
            # A torn file still holds whole pairs; losing them would repeat notices.
            data = {key: int(at) for key, at in re.findall(r'"([^"\\]+)"\s*:\s*(\d+)', text)}
        # The key is what matters; an odd time still means "already told".
        return {k: v if type(v) is int else 0 for k, v in data.items()} if isinstance(data, dict) else {}

    def _write_seen(self, data: dict[str, int]) -> None:
        path = self._seen_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)

    def _told(self, chat_id: str) -> bool:
        with _FILES:
            try:
                return chat_id in self._unsaved or chat_id in self._read_seen()
            except Exception:
                return False   # unreadable is not the same as told

    def _claim(self, chat_id: str) -> bool:
        """Book the chat. False when it was already there, so only one caller wins."""
        with _FILES:
            if self._told(chat_id):
                return False
            self._unsaved.add(chat_id)
            try:
                data = self._read_seen()
                # Forget deleted chats a few at a time; live ones go to the back of the queue.
                for old in list(data)[:SEEN_CHECKS]:
                    at = data.pop(old)
                    if self._ports.get_chat(old) is not None:
                        data[old] = at
                self._write_seen(data | dict.fromkeys(self._unsaved, int(time.time())))
                self._unsaved.clear()
            except Exception as error:
                log.warning("seen book not saved: %s", error)
            return True

    def _release(self, chat_id: str) -> None:
        with _FILES:
            self._unsaved.discard(chat_id)
            data = self._read_seen()
            if data.pop(chat_id, None) is not None:
                self._write_seen(data)

    def _write_log(self, chat_id: str, source: str, target: str, by: str, reason: str) -> None:
        line = json.dumps({
            "at": int(time.time()), "session_id": chat_id, "from": source, "to": target,
            "by": by if by in ("auto", "assistant", "owner") else "owner",
            "reason": _one_line(reason)[:REASON_CHARS],
        }, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
        try:
            path = Path(self._ports.state_dir()) / LOG_FILE
            with _FILES:
                path.parent.mkdir(parents=True, exist_ok=True)
                with open(path, "ab+") as handle:
                    if handle.tell():
                        handle.seek(-1, os.SEEK_END)
                        # A power cut can leave half a line; do not glue ours to it.
                        line = line if handle.read() == b"\n" else b"\n" + line
                    handle.write(line)
        except Exception:
            # The chat is already filed; a missing log line must not undo that.
            log.exception("assignment log not written")
