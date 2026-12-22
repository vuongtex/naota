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
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable

from chat_sorter_text import SURE, ChatText, ProjectIndex, Verdict, as_text

log = logging.getLogger(__name__)

LOG_FILE = "project_assign_log.jsonl"
SEEN_FILE = "project_match_seen.json"
BLOCK_OPEN = "<!-- NAOTA_DOI: "
BLOCK_CLOSE = " -->"

DEFAULT_ROWS = 20
MAX_ROWS = 50
CHAT_POOL = 600             # newest unfiled chats one suggestion list looks at
SCAN_STEPS = (1000, 5000, 20000)
DEEP_READS = 60             # chats per list whose messages are opened
LONG_CHAT = 40              # above this, reading messages costs too much per turn
PREVIEW_CHARS = 75          # a shorter preview is the whole first message
CHATS_PER_PROJECT = 30
REASON_CHARS = 200
SEEN_SOFT_LIMIT = 5000
SEEN_STEP = 1000
IDLE_SECONDS = 2 * 365 * 86400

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
    list_chats: Callable[..., list]                   # (limit=, project_id=, unfiled=, brain=)
    get_chat: Callable[[str], Any]                    # record or None
    get_messages: Callable[[str], list]               # oldest first
    set_project: Callable[[str, str], Any]            # truthy when saved; "" takes it out
    same_brain: Callable[[str, str], bool]            # (stored spelling, working brain)
    read_settings: Callable[[], Any]                  # whole settings dict
    state_dir: Callable[[], Any]
    pick_text: Callable[[str, str], str]              # (vietnamese, english)
    place_if_unfiled: Callable[[str, str], Any] | None = None  # atomic, truthy when placed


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
    score: int                # 0 to 99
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
_UNSAVED: dict[str, set] = {}   # remembered here when the seen file refuses a write


def _retry(action: Callable[[], Any]) -> Any:
    # Windows briefly refuses files an antivirus or backup is holding.
    for wait in (0.02, 0.06, 0.15):
        try:
            return action()
        except PermissionError:
            time.sleep(wait)
    return action()


class _SeenBook:
    """Chats that have had their one notice, or that the owner has already placed."""

    def __init__(self, folder: Any):
        self.path = Path(folder) / SEEN_FILE
        self.extra = _UNSAVED.setdefault(str(self.path), set())

    def _read(self) -> dict[str, int]:
        try:
            raw = _retry(self.path.read_bytes)
        except FileNotFoundError:
            return {}
        text = raw.decode("utf-8-sig", "replace")
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            # A torn file still holds whole pairs; losing them would repeat notices.
            data = {}
            for key, value in re.findall(r'("(?:[^"\\]|\\.)*")\s*:\s*(\d{1,15})', text):
                try:
                    data[json.loads(key)] = int(value)
                except ValueError:
                    continue
        if not isinstance(data, dict):
            return {}
        # The key is what matters; an odd time still means "already told".
        return {key: _epoch(value) or 0 for key, value in data.items() if key}

    def _write(self, data: dict[str, int]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_name(f"{SEEN_FILE}.{os.getpid()}.tmp")
        with open(temp, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(data, separators=(",", ":")))
            handle.flush()
            os.fsync(handle.fileno())
        _retry(lambda: os.replace(temp, self.path))

    def has(self, chat_id: str) -> bool:
        with _FILES:
            if chat_id in self.extra:
                return True
            try:
                return chat_id in self._read()
            except OSError:
                return False

    def claim(self, chat_id: str) -> bool:
        """Add the chat. False when it was already there, so only one caller wins."""
        with _FILES:
            if chat_id in self.extra:
                return False
            try:
                data = self._read()
                if chat_id in data:
                    return False
                now = int(time.time())
                # Take along what an earlier failed write left behind.
                data.update({key: now for key in (*self.extra, chat_id)})
                self._write(data)
                self.extra.clear()
            except OSError as error:
                log.warning("seen book not saved: %s", error)
                self.extra.add(chat_id)
            return True

    def release(self, chat_id: str) -> None:
        with _FILES:
            self.extra.discard(chat_id)
            try:
                data = self._read()
                if data.pop(chat_id, None) is not None:
                    self._write(data)
            except OSError as error:
                log.warning("seen book not saved: %s", error)

    def tidy(self, limit: int, is_dead: Callable[[str], bool]) -> int | None:
        """Drop dead chats when the book is over the limit. Returns the new size, or None."""
        with _FILES:
            keys = list(self._read())
        if len(keys) <= limit:
            return None
        # Checked without the lock: thousands of lookups must not hold up other turns.
        dead = {key for key in keys if is_dead(key)}
        with _FILES:
            data = {k: v for k, v in self._read().items() if k not in dead}
            if dead:
                self._write(data)
            return len(data)


def _epoch(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        return int(datetime.fromisoformat(value).timestamp())
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _one_line(text: Any, limit: int) -> str:
    return " ".join(as_text(text).split())[:limit]


def _plain_name(name: str) -> str:
    """A project name that is safe inside a chat line: it cannot open or close a comment."""
    name = _one_line(name, 200)
    return name.replace("<!--", "<! --").replace("-->", "-- >").replace("--!>", "-- !>")


def _hidden_block(brain_key: str, act: str, chat_id: str, project_id: str, title: str) -> str:
    item = {"kind": "chat_project", "id": chat_id, "pid": project_id, "title": title, "act": act}
    body = json.dumps({"brain": brain_key, "items": [item]}, ensure_ascii=False)
    # JSON escapes keep the exact name for the reader while no comment mark can appear.
    for char in "<>\u2028\u2029":
        body = body.replace(char, f"\\u{ord(char):04x}")
    return BLOCK_OPEN + body + BLOCK_CLOSE


def _rows(value: Any) -> list[dict]:
    return [row for row in value or () if isinstance(row, dict)]


class ChatSorter:
    def __init__(self, ports: Ports):
        self._ports = ports
        self._tidy_at = SEEN_SOFT_LIMIT

    # ---- the switch -------------------------------------------------------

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
        chat, refusal = self._load_chat(chat_id, brain)
        if refusal:
            return refusal
        try:
            project = self._own_project(project_id, brain)
        except Exception:
            log.exception("project lookup failed")
            return Outcome(NOT_SAVED, chat_id)
        if not project:
            return Outcome(NO_PROJECT, chat_id)
        name = as_text(project.get("name"))

        before, saved = as_text(chat.get("project_id")), False
        if not before:
            saved, before = self._place(chat_id, project_id)
        if not saved and before:
            # Either it was filed all along or the owner filed it a moment ago.
            if before == project_id:
                self._remember_owner_choice(chat_id)
                return Outcome(UNCHANGED, chat_id, project_id, name, before, name)
            if not move:
                return Outcome(IN_OTHER_PROJECT, chat_id, project_id, name,
                               before, self._project_name(before, brain))
            saved = self._set(chat_id, project_id)
        if not saved:
            return Outcome(NOT_SAVED, chat_id, project_id, name)
        self._remember_owner_choice(chat_id)
        self._write_log(chat_id, before, project_id, by, reason)
        return Outcome(FILED, chat_id, project_id, name, before, self._project_name(before, brain))

    def unfile_chat(self, chat_id: str, brain: str, *,
                    by: str = "owner", reason: str = "") -> Outcome:
        """Take a chat out of its project; it will not be filed automatically again."""
        chat, refusal = self._load_chat(chat_id, brain)
        if refusal:
            return refusal
        before = as_text(chat.get("project_id"))
        if before and not self._set(chat_id, ""):
            return Outcome(NOT_SAVED, chat_id)
        self._remember_owner_choice(chat_id)
        if not before:
            return Outcome(UNCHANGED, chat_id)
        self._write_log(chat_id, before, "", by, reason)
        return Outcome(UNFILED, chat_id, "", "", before, self._project_name(before, brain))

    def owner_touched(self, chat_id: str) -> None:
        """Tell us the owner dragged this chat in or out of a project in the interface."""
        if as_text(chat_id):
            self._remember_owner_choice(chat_id)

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
        chat = self._ports.get_chat(chat_id)
        if not isinstance(chat, dict) or as_text(chat.get("project_id")):
            return None
        same = self._brain_test(brain)
        if not same(chat.get("brain")):
            return None
        book = _SeenBook(self._ports.state_dir())
        if book.has(chat_id):
            return None
        projects = [p for p in _rows(self._ports.list_projects()) if same(p.get("brain"))]
        if not projects:
            return None
        text = self._chat_text(chat, chat_id, deep=not _is_long(chat))
        if not text:
            return None
        verdict = self._index(projects, same).judge(text)
        if verdict is None:
            return None

        # Booked before filing: a crash in between skips one chat, whereas the
        # other order could file a chat again after the owner undid it.
        if not book.claim(chat_id):
            return None
        if verdict.level == SURE:
            saved, now_in = self._place(chat_id, verdict.project_id)
            if not saved:
                if not now_in:
                    book.release(chat_id)
                return None
            self._write_log(chat_id, "", verdict.project_id, "auto", ", ".join(verdict.words))
        elif self._place_of(chat_id) != "":
            return None  # the owner placed or deleted it while we were reading
        notice = self._notice(chat_id, verdict, brain_key)
        self._tidy(book)
        return notice

    def _notice(self, chat_id: str, verdict: Verdict, brain_key: str) -> Notice:
        name = _plain_name(verdict.project_name)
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
        block = _hidden_block(str(brain_key), act, chat_id, verdict.project_id, verdict.project_name)
        return Notice(act, text, block, chat_id, verdict.project_id, verdict.project_name, verdict.words)

    # ---- suggestions (read only) ------------------------------------------

    def suggest(self, brain: str, *, project_id: str = "", limit: Any = DEFAULT_ROWS,
                skip: Iterable[str] | None = None) -> list[Suggestion]:
        """Unfiled chats of this brain that fit a project, best first. Changes nothing."""
        same = self._brain_test(brain)
        projects = [p for p in _rows(self._ports.list_projects()) if same(p.get("brain"))]
        if not projects or (project_id and all(p.get("id") != project_id for p in projects)):
            return []
        skipped = {skip} if isinstance(skip, str) else set(skip or ())
        index = self._index(projects, same)
        found, reads = [], 0
        for place, chat in enumerate(self._unfiled(brain, projects, same)):
            if chat["id"] in skipped:
                continue
            deep = reads < DEEP_READS and not _is_long(chat) and not _preview_is_all(chat)
            reads += deep
            verdict = index.judge(self._chat_text(chat, chat["id"], deep))
            if verdict and (not project_id or verdict.project_id == project_id):
                found.append((verdict.level != SURE, -verdict.strength, place, chat, verdict))
        found.sort(key=lambda row: row[:3])
        return [
            Suggestion(chat["id"], _one_line(chat.get("title"), 200) or _one_line(chat.get("preview"), 80),
                       v.project_id, v.project_name, v.level, v.score, v.words)
            for _, _, _, chat, v in found[:_row_limit(limit)]
        ]

    def _unfiled(self, brain: str, projects: list[dict], same: Callable) -> list[dict]:
        """Newest unfiled chats of the brain, however its name was spelled when stored."""
        chats: dict[str, dict] = {}
        asked: set[str] = set()

        def take(rows: list[dict]) -> None:
            for row in rows:
                chat_id = as_text(row.get("id"))
                if chat_id and not as_text(row.get("project_id")) and same(row.get("brain")):
                    chats.setdefault(chat_id, row)

        def ask(spellings: Iterable[str]) -> None:
            for name in spellings:
                if name and name not in asked and len(chats) < CHAT_POOL:
                    asked.add(name)
                    take(self._chats(limit=CHAT_POOL, unfiled=True, brain=name))

        ask([as_text(brain), *sorted({as_text(p.get("brain")) for p in projects})])
        # Chats may use a spelling no project uses, and a busy brain can bury them.
        for size in SCAN_STEPS:
            if len(chats) >= CHAT_POOL:
                break
            rows = self._chats(limit=size, unfiled=True)
            take(rows)
            ask(sorted({as_text(r.get("brain")) for r in rows if same(r.get("brain"))}))
            if len(rows) < size:
                break
        return list(chats.values())[:CHAT_POOL]

    # ---- shared helpers ---------------------------------------------------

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

    def _chats(self, **query: Any) -> list[dict]:
        try:
            return _rows(self._ports.list_chats(**query))
        except Exception:
            log.exception("chat list failed")
            return []

    def _index(self, projects: list[dict], same: Callable) -> ProjectIndex:
        loaded = []
        for light in projects:
            pid = as_text(light.get("id"))
            if not pid:
                continue
            try:
                full = self._ports.get_project(pid)
            except Exception:
                log.exception("project could not be read")
                full = None
            record = {**light, **full} if isinstance(full, dict) else light
            members = self._chats(limit=CHATS_PER_PROJECT, project_id=pid)
            loaded.append((record, [c for c in members if same(c.get("brain"))]))
        return ProjectIndex(loaded)

    def _chat_text(self, chat: dict, chat_id: str, deep: bool) -> ChatText:
        texts: list[Any] = []
        if deep:
            try:
                texts = [m.get("content") for m in _rows(self._ports.get_messages(chat_id))
                         if m.get("role") == "user"]
            except Exception:
                log.exception("messages could not be read")
        if not any(as_text(t).strip() for t in texts):
            texts = [chat.get("preview")]
        return ChatText(chat.get("title"), texts)

    def _load_chat(self, chat_id: Any, brain: str) -> tuple[dict, Outcome | None]:
        chat_id = as_text(chat_id)
        if not chat_id.strip():
            return {}, Outcome(NO_CHAT)
        try:
            chat = self._ports.get_chat(chat_id)
        except Exception:
            log.exception("chat lookup failed")
            return {}, Outcome(NOT_SAVED, chat_id)
        if not isinstance(chat, dict):
            return {}, Outcome(NO_CHAT, chat_id)
        if not self._brain_test(brain)(chat.get("brain")):
            return {}, Outcome(OTHER_BRAIN, chat_id)
        return chat, None

    def _own_project(self, project_id: Any, brain: str) -> dict | None:
        if not as_text(project_id).strip():
            return None
        project = self._ports.get_project(project_id)
        if isinstance(project, dict) and self._brain_test(brain)(project.get("brain")):
            return project
        return None

    def _project_name(self, project_id: str, brain: str) -> str:
        try:
            return as_text((self._own_project(project_id, brain) or {}).get("name"))
        except Exception:
            return ""

    def _place_of(self, chat_id: str) -> str | None:
        """Project the chat is in right now, "" for none, None when the chat is gone."""
        chat = self._ports.get_chat(chat_id)
        return as_text(chat.get("project_id")) if isinstance(chat, dict) else None

    def _set(self, chat_id: str, project_id: str) -> bool:
        try:
            # The store creates unknown chats, so look again right before writing.
            return self._place_of(chat_id) is not None and bool(
                self._ports.set_project(chat_id, project_id))
        except Exception:
            log.exception("chat could not be saved")
            return False

    def _place(self, chat_id: str, project_id: str) -> tuple[bool, str]:
        """File a chat only while it is in no project.

        Returns (saved, project that got there first). The second part is "" unless
        somebody else filed the chat in the meantime.
        """
        try:
            now_in = self._place_of(chat_id)
            if now_in is None or now_in:
                return False, now_in or ""
            if self._ports.place_if_unfiled is None:
                return bool(self._ports.set_project(chat_id, project_id)), ""
            if self._ports.place_if_unfiled(chat_id, project_id):
                return True, ""
            return False, self._place_of(chat_id) or ""
        except Exception:
            log.exception("chat could not be saved")
            return False, ""

    def _remember_owner_choice(self, chat_id: str) -> None:
        try:
            book = _SeenBook(self._ports.state_dir())
            if book.claim(chat_id):
                self._tidy(book)
        except Exception:
            log.exception("owner choice not remembered")

    def _tidy(self, book: _SeenBook) -> None:
        def dead(chat_id: str) -> bool:
            try:
                chat = self._ports.get_chat(chat_id)
            except Exception:
                return False
            if not isinstance(chat, dict):
                return chat is None
            used = _epoch(chat.get("updated_at") or chat.get("updated"))
            return bool(used) and used < time.time() - IDLE_SECONDS

        try:
            left = book.tidy(self._tidy_at, dead)
            if left is not None:
                # Mostly live chats: wait for real growth before checking them all again.
                self._tidy_at = max(SEEN_SOFT_LIMIT, left + SEEN_STEP)
        except Exception:
            log.exception("seen book not tidied")

    def _write_log(self, chat_id: str, source: str, target: str, by: str, reason: str) -> None:
        entry = {
            "at": int(time.time()), "session_id": chat_id, "from": source, "to": target,
            "by": by if by in ("auto", "assistant", "owner") else "owner",
            "reason": _one_line(reason, REASON_CHARS),
        }
        line = json.dumps(entry, ensure_ascii=False).encode("utf-8", "replace") + b"\n"

        def append() -> None:
            with open(path, "ab+") as handle:
                # A power cut can leave half a line; do not glue ours to it.
                torn = False
                if handle.seek(0, os.SEEK_END):
                    handle.seek(-1, os.SEEK_END)
                    torn = handle.read(1) != b"\n"
                handle.write(b"\n" + line if torn else line)

        try:
            path = Path(self._ports.state_dir()) / LOG_FILE
            with _FILES:
                path.parent.mkdir(parents=True, exist_ok=True)
                _retry(append)
        except Exception:
            # The chat is already filed; a missing log line must not undo that.
            log.exception("assignment log not written")


def _is_long(chat: dict) -> bool:
    count = chat.get("msg_count")
    return isinstance(count, (int, float)) and count > LONG_CHAT


def _preview_is_all(chat: dict) -> bool:
    count, preview = chat.get("msg_count"), as_text(chat.get("preview"))
    return isinstance(count, int) and count <= 2 and 0 < len(preview) < PREVIEW_CHARS


def _row_limit(limit: Any) -> int:
    try:
        wanted = int(limit)
    except (TypeError, ValueError, OverflowError):
        wanted = 0
    return min(wanted, MAX_ROWS) if wanted > 0 else DEFAULT_ROWS
