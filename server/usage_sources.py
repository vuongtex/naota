"""Readers of the logs other programs write: Claude Code, Codex, the app's conversations."""
from __future__ import annotations

import os
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from typing import Callable

from usage_common import count, load_json, parse_ts

# First words of a chat that continues a compacted one (written by the app itself).
RESTORED_CHAT = "[KHÔI PHỤC NGỮ CẢNH HỘI THOẠI]"
_RESTORED_HINT = b"[KH"  # survives every way JSON may escape the rest

HourReader = Callable[[float], "tuple[str, str] | None"]


def claude_root() -> Path:
    return Path(os.environ.get("NAOTA_CLAUDE_PROJECTS_DIR") or "~/.claude/projects").expanduser()


def codex_root() -> Path:
    return Path(os.environ.get("NAOTA_CODEX_SESSIONS_DIR") or "~/.codex/sessions").expanduser()


def last_folder(path) -> str:
    """Last folder of a path from any system."""
    parts = [part for part in re.split(r"[\\/]+", path) if part] if isinstance(path, str) else []
    return parts[-1] if parts else ""


def list_logs(root: Path, prefix: str, on_error: Callable[[OSError], None]) -> dict[str, tuple[int, float]]:
    """path -> (size, mtime) of every log below root."""
    found = {}
    if not root.is_dir():
        return found
    for folder, _, names in os.walk(root, onerror=on_error):
        for name in names:
            if name.endswith(".jsonl") and name.startswith(prefix):
                path = os.path.join(folder, name)
                try:
                    stat = os.stat(path)
                except OSError as error:
                    on_error(error)
                else:
                    found[path] = (stat.st_size, stat.st_mtime)
    return found


class ClaudeLog:
    """Numbers of one Claude Code log, or of the part after `offset`."""

    def __init__(self, path: str, hours: HourReader, by_call: bool):
        self.path, self.hours, self.by_call = path, hours, by_call
        self.offset = self.size = 0
        self.mtime = 0.0
        # (day, hour, source, side, session, model, folder) -> [input, output, read, create, turns]
        self.lines: dict[tuple, list] = defaultdict(lambda: [0] * 5)
        self.calls: dict[str, dict] = {}     # request key -> first line, fullest numbers
        self.requests: dict[str, dict] = {}  # request key -> the line read last
        self.restored: set[str] = set()      # sessions that continue an owner's chat

    def read(self, offset: int) -> bool:
        """Read to the end. False when the bytes before `offset` no longer end a line."""
        with open(self.path, "rb") as file:
            limit = os.fstat(file.fileno()).st_size
            if offset:
                file.seek(offset - 1)
                if file.read(1) != b"\n":
                    return False
            position = offset
            while position < limit:
                line = file.readline()
                if not line:
                    break
                if line.endswith(b"\n"):
                    offset = position + len(line)
                self._line(line, position)
                position += len(line)
            stat = os.fstat(file.fileno())
        self.offset, self.size, self.mtime = offset, position, stat.st_mtime
        return True

    def restored_at_start(self) -> None:
        """Look at the first user line only: a compacted chat says so there."""
        with open(self.path, "rb") as file:
            for line in file:
                if b'"user"' in line:
                    row = load_json(line)
                    if isinstance(row, dict) and row.get("type") == "user":
                        self._user(row)
                        return

    def _line(self, line: bytes, position: int) -> None:
        # Most of a log is text without numbers; do not pay for parsing it.
        if b'"usage"' in line:
            row = load_json(line)
            if isinstance(row, dict) and row.get("type") == "assistant":
                self._answer(row, position)
                return
        if _RESTORED_HINT in line:
            row = load_json(line)
            if isinstance(row, dict) and row.get("type") == "user":
                self._user(row)

    def _user(self, row: dict) -> None:
        message = row.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            texts = (block.get("text") for block in content
                     if isinstance(block, dict) and block.get("type") == "text")
            content = next(texts, None)
        if isinstance(content, str) and content.startswith(RESTORED_CHAT) and row.get("sessionId"):
            self.restored.add(str(row["sessionId"]))

    def _answer(self, row: dict, position: int) -> None:
        message = row.get("message")
        usage = message.get("usage") if isinstance(message, dict) else None
        if not isinstance(usage, dict):
            return
        numbers = [count(usage.get(name)) for name in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                       "cache_creation_input_tokens")]
        model, ts = message.get("model"), parse_ts(row.get("timestamp"))
        when = self.hours(ts) if ts is not None else None
        if not sum(numbers) or not when or not isinstance(model, str) or model in ("", "<synthetic>"):
            return
        session = str(row.get("sessionId") or "")
        source = "naota" if str(row.get("entrypoint") or "").startswith("sdk") else "manual"
        about = (*when, source, bool(row.get("isSidechain")), session, model, last_folder(row.get("cwd")))
        call = message.get("id") or row.get("uuid")
        key = f"claude:{session}:{call}" if call else f"claude:{self.path}@{position}"
        if session:
            self.requests[key] = {"ts": ts, "about": about, "id": str(call or key), "numbers": numbers}
        if self.by_call and call:
            known = self.calls.get(key)
            if known is None:
                self.calls[key] = {"ts": ts, "about": about, "numbers": numbers}
            else:
                known["numbers"] = [max(pair) for pair in zip(known["numbers"], numbers)]
        else:
            total = self.lines[about]
            for index, value in enumerate((*numbers, 1)):
                total[index] += value


def read_codex(path: str, hours: HourReader) -> dict | None:
    """The one session a Codex file holds, None when it carries no numbers."""
    model, folder, turns, when, best = "codex", "", 0, None, None
    with open(path, "rb") as file:
        for line in file:
            if b'"token_count"' not in line and b'"model"' not in line and b'"session_meta"' not in line:
                continue
            row = load_json(line)
            if not isinstance(row, dict):
                continue
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            named = payload.get("model") or row.get("model")
            model = named if isinstance(named, str) and named else model
            if row.get("type") == "session_meta":
                folder = last_folder(payload.get("cwd")) or folder
            info = payload.get("info") if payload.get("type") == "token_count" else None
            usage = info.get("total_token_usage") if isinstance(info, dict) else None
            if not isinstance(usage, dict):
                continue
            entered, cached, out = (count(usage.get(name)) for name in
                                    ("input_tokens", "cached_input_tokens", "output_tokens"))
            total = count(usage.get("total_tokens")) or entered + out
            if not total:
                continue
            turns += 1
            ts = parse_ts(row.get("timestamp"))
            when = (hours(ts) if ts is not None else None) or when
            if best is None or total >= best[0]:
                best = (total, [max(entered - cached, 0), out, cached, 0], when)
    if best is None or not (best[2] or when) or not sum(best[1]):
        return None
    day, hour = best[2] or when
    return {"day": day, "hour": hour, "model": model, "folder": folder, "numbers": best[1], "turns": turns}


def chat_sessions(state_dir: Path) -> set[str]:
    """Claude Code sessions that belong to the owner's chats; empty when the file cannot say."""
    path, found = Path(state_dir) / "conversations.db", set()
    if not path.is_file():
        return found
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as conn:
            for table in ("sessions", "cli_session_history"):
                try:
                    found.update(str(row[0]) for row in conn.execute(f"SELECT cli_session_id FROM {table}") if row[0])
                except sqlite3.Error:
                    continue  # an older file has no history table
    except (sqlite3.Error, OSError):
        pass
    return found
