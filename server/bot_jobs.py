"""Which chatbot placed which job (reminder, loop, board task) in a brain.

Order of trust: what the job itself records, then what was worked out before,
then a match against the bots' reply logs. A wrong owner is worse than none,
so anything unclear stays with Naota Core, i.e. is left out of the answer.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
import time
from bisect import bisect_right
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

LONGEST_TURN = 900.0  # seconds a tool-heavy reply may take; logs only hold its end
ROUNDING = 1.0        # a log time cut to whole seconds may precede the job it made
LOG_REST = 60.0       # seconds before a log is read again for a fresh job
MEMORY_CAP = 5000 + 1825  # jobs kept per brain: the 5000 of H9, then a year of new ones

BOT_ID = re.compile(r"bot_[A-Za-z0-9_-]+")
JOB_KEY = re.compile(r"[rlk]:.+", re.DOTALL)
UNREADABLE = "\0"     # a recipient is set but makes no sense: matches no chat


@dataclass
class Sources:
    """Supplied by the app. Each call must raise on failure, not return []."""
    folder: Callable[[str], Any]                 # brain name -> folder, None if unknown
    bots: Callable[[], Iterable[dict]]
    bot_log: Callable[[str], Iterable[dict]]     # by bot id
    reminders: Callable[[str], Iterable[dict]]   # by brain name, as are the next two
    tasks: Callable[[str], Iterable[dict]]
    loops: Callable[[str], Iterable[dict]]
    owner_tz: Callable[[], tzinfo | str]


@dataclass
class _Log:
    """The turns of one bot that really ran, oldest first."""
    ends: list[float] = field(default_factory=list)
    chats: list[str] = field(default_factory=list)
    read_at: float = 0.0
    tried_at: float = 0.0


@dataclass
class _Job:
    """A job whose owner has to be worked out."""
    key: str
    chat: str
    since: float                 # made between these two: one moment for reminders
    until: float                 # and tasks, a whole day for loops


@dataclass
class _Brain:
    lock: threading.Lock = field(default_factory=threading.Lock)
    logs: dict[str, _Log] = field(default_factory=dict)
    jobs: dict[str, str] = field(default_factory=dict)
    unsure: dict[str, None] = field(default_factory=dict)  # used as an ordered set
    extra: dict[str, Any] = field(default_factory=dict)    # unknown keys, kept as found
    stamp: tuple[int, int] | None = None
    dirty: bool = False
    broken: bool = False


def _text(value: Any) -> str:
    if not isinstance(value, (int, str)) or isinstance(value, bool):
        return ""
    # A lone surrogate would break both the response and the memory file.
    return str(value).encode("utf-8", "replace").decode("utf-8").strip()


def _seconds(value: Any) -> float | None:
    try:
        number = math.nan if isinstance(value, bool) else float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _bot_id(value: Any) -> str:
    text = _text(value)
    return text if BOT_ID.fullmatch(text) else ""


def _chat(value: Any) -> str:
    if value is None:
        return ""
    text = _text(value)
    if not text:
        return "" if isinstance(value, str) else UNREADABLE
    channel, colon, rest = text.partition(":")
    return channel.lower() + colon + rest


def _same_chat(a: str, b: str) -> bool:
    """'zalo:123' is '123', but is not 'telegram:123'."""
    if not a or not b or UNREADABLE in (a, b):
        return False
    return a == b or a.endswith(":" + b) or b.endswith(":" + a)


def stamp(kind: str, bot_id: Any) -> dict[str, str]:
    """Fields to save on a new job placed by a bot; kind is 'r', 'l' or 'k'."""
    bot = _bot_id(bot_id)
    if not bot:
        return {}
    return {"created_by": f"bot:{bot}"} if kind == "k" else {"bot_id": bot}


class BotJobs:
    def __init__(self, sources: Sources, *, longest_turn: float = LONGEST_TURN,
                 clock: Callable[[], float] = time.time) -> None:
        self._src = sources
        self._turn = longest_turn
        self._clock = clock
        self._brains: dict[str, _Brain] = {}
        self._guard = threading.Lock()
        self._warned: dict[str, str] = {}

    def report(self, brain: str = "") -> dict[str, Any]:
        """The answer of GET /tasks/bots. Blocking: never call it on the event loop."""
        folder = self._folder(brain)
        if folder is None:
            return {"ok": False, "bots": [], "jobs": {}}
        with self._guard:
            state = self._brains.setdefault(folder, _Brain())
        with state.lock:
            bots = self._bots_of(folder)
            return {"ok": True, "bots": list(bots.values()),
                    "jobs": self._jobs(state, brain, folder, bots)}

    # Sources

    def _warn(self, what: str, error: Exception) -> None:
        """The page polls every few seconds: say it once until the error changes."""
        if self._warned.get(what) != repr(error):
            self._warned[what] = repr(error)
            log.warning("bot jobs: %s: %r", what, error)

    def _read(self, what: str, call: Callable[..., Any], *args: Any) -> list[dict] | None:
        """Rows of one source, or None when it failed: the others still count."""
        try:
            return [row for row in call(*args) if isinstance(row, dict)]
        except Exception as error:
            self._warn(f"cannot read {what}", error)
            return None

    def _folder(self, brain: str) -> str | None:
        try:
            found = self._src.folder(brain)
            return os.path.normcase(os.path.realpath(found)) if found else None
        except Exception as error:
            self._warn("cannot locate a brain", error)
            return None

    def _bots_of(self, folder: str) -> dict[str, dict[str, str]]:
        folders: dict[str, str | None] = {}
        found: dict[str, dict[str, str]] = {}
        for row in self._read("bots", self._src.bots) or []:
            bot, brain = _bot_id(row.get("id")), row.get("brain")
            brain = "" if brain is None else brain
            if not bot or bot in found or not isinstance(brain, str):
                continue
            if brain not in folders:
                folders[brain] = self._folder(brain)
            if folders[brain] != folder:
                continue
            agent = row.get("agent")
            found[bot] = {
                "id": bot,
                "name": _text(row.get("name")) or _text(row.get("slug")) or bot,
                "icon": _text(row.get("icon")),
                "agent": _text(agent.get("slug") if isinstance(agent, dict) else agent),
            }
        return found

    def _timezone(self) -> tzinfo | None:
        try:
            zone = self._src.owner_tz()
            return zone if isinstance(zone, tzinfo) else ZoneInfo(zone)
        except Exception as error:
            # The server's own zone could be a day off, so loops are not guessed.
            self._warn("no owner time zone", error)
            return None

    # Answer

    def _jobs(self, state: _Brain, brain: str, folder: str,
              bots: dict[str, dict[str, str]]) -> dict[str, str]:
        path = Path(folder, "Naota", "bot-jobs.json")
        readable = self._load(state, path)
        recorded: dict[str, str] = {}
        barred: set[str] = set()      # never matched, whatever an old memory says
        unknown: list[_Job] = []
        listed: dict[str, set[str]] = {}
        zone = self._timezone()
        for kind, name, call in (("r", "reminders", self._src.reminders),
                                 ("k", "tasks", self._src.tasks),
                                 ("l", "loops", self._src.loops)):
            rows = self._read(name, call, brain)
            if rows is None:
                continue
            keys = listed[kind] = set()
            for row in rows:
                ident = _text(row.get("slug" if kind == "l" else "id"))
                if not ident:
                    continue
                key = f"{kind}:{ident}"
                keys.add(key)
                maker = _text(row.get("created_by"))
                bot = _bot_id(row.get("bot_id"))
                if kind == "k":
                    bot = _bot_id(maker[4:]) if maker.startswith("bot:") else ""
                if bot:
                    recorded[key] = bot
                elif (kind == "r" and maker == "dashboard") or (kind == "k" and maker != "chat"):
                    barred.add(key)
                else:
                    job = self._loop(key, row, zone) if kind == "l" else self._timed(key, row)
                    if job:
                        unknown.append(job)

        # A loop name can be used again, by the owner this time: forget deleted ones.
        self._forget(state, "l", listed)
        unknown = [j for j in unknown if j.key not in state.jobs and j.key not in state.unsure]
        if self._full(state):
            self._forget(state, "r", listed)
            self._forget(state, "k", listed)
        guesses = self._match(state, unknown, bots)
        if state.dirty and readable:
            self._save(state, path)

        known = {k: b for k, b in state.jobs.items() if k not in barred and k not in state.unsure}
        return {key: bot for key, bot in (known | guesses | recorded).items() if bot in bots}

    def _timed(self, key: str, row: dict) -> _Job | None:
        made = _seconds(row.get("created_at"))
        if made is None or made > self._clock() + ROUNDING:
            return None
        return _Job(key, _chat(row.get("chat_id")), made, made)

    def _loop(self, key: str, row: dict, zone: tzinfo | None) -> _Job | None:
        chat = _chat(row.get("owner_chat"))
        if not chat or zone is None:
            return None
        try:
            day = date.fromisoformat(str(row.get("updated")).strip()[:10])
            since, until = (datetime.combine(d, datetime.min.time(), zone).timestamp()
                            for d in (day, day + timedelta(days=1)))
        except (ValueError, OverflowError, OSError):
            return None
        return _Job(key, chat, since, until)

    # Matching

    def _match(self, state: _Brain, jobs: list[_Job], bots: dict[str, Any]) -> dict[str, str]:
        """Bot per job where exactly one fits; remembers what can no longer change."""
        guesses: dict[str, str] = {}
        # Keeps the logs already read, drops those of bots that left.
        state.logs = {bot: state.logs.get(bot) or _Log() for bot in bots}
        if not jobs or not bots:
            return guesses
        longest = self._turn + ROUNDING
        latest = max(job.until for job in jobs) + longest
        for bot, turns in state.logs.items():
            self._refresh(bot, turns, latest)
        # A log that is broken or was read too early may hide a second match.
        seen_until = min(turns.read_at for turns in state.logs.values())
        for job in jobs:
            fits = [bot for bot, turns in state.logs.items() if self._fits(job, turns)]
            # By then every turn that may have made the job is over and logged.
            final = seen_until >= job.until + longest
            if len(fits) > 1:
                # Kept, or trimming one of the logs would later leave a false single match.
                if not self._full(state):
                    state.unsure[job.key] = None
                    state.dirty = True
            elif fits and (final or job.chat):
                guesses[job.key] = fits[0]
                if final and not self._full(state):
                    state.jobs[job.key] = fits[0]
                    state.dirty = True
        return guesses

    def _refresh(self, bot: str, turns: _Log, latest: float) -> None:
        now = self._clock()
        if turns.read_at >= latest or (turns.tried_at and 0 <= now - turns.tried_at < LOG_REST):
            return
        turns.tried_at = now
        rows = self._read(f"log of {bot}", lambda: self._src.bot_log(bot) or ())
        if rows is None:
            return
        ran = []
        for row in rows:
            end = _seconds(row.get("ts"))
            # A turn that was skipped, or failed with no answer, ran no tool.
            if end is None or row.get("bo_qua") or (row.get("loi") and not _text(row.get("dap"))):
                continue
            ran.append((end, _chat(row.get("chat_id"))))
        ran.sort()
        turns.ends = [end for end, _ in ran]
        turns.chats = [chat for _, chat in ran]
        turns.read_at = now

    def _fits(self, job: _Job, turns: _Log) -> bool:
        first = bisect_right(turns.ends, job.since - ROUNDING)
        last = bisect_right(turns.ends, job.until + self._turn)
        return any(not job.chat or _same_chat(job.chat, turns.chats[i]) for i in range(first, last))

    # Memory

    @staticmethod
    def _forget(state: _Brain, kind: str, listed: dict[str, set[str]]) -> None:
        """Drop jobs that are gone; a source that failed proves nothing."""
        for memory in (state.jobs, state.unsure) if kind in listed else ():
            for key in [k for k in memory if k[0] == kind and k not in listed[kind]]:
                del memory[key]
                state.dirty = True

    @staticmethod
    def _full(state: _Brain) -> bool:
        # When full, new findings are not kept. Pushing out live ones instead would
        # have them matched and saved again on every poll.
        return len(state.jobs) + len(state.unsure) >= MEMORY_CAP

    def _load(self, state: _Brain, path: Path) -> bool:
        """Bring the state up to date; False when the file must not be written over."""
        try:
            info = path.stat()
            mark = (info.st_mtime_ns, info.st_size)
            if mark == state.stamp:
                return True
            raw = path.read_bytes()
        except FileNotFoundError:
            state.stamp, state.broken = None, False
            state.dirty = bool(state.jobs or state.unsure)
            return True
        except OSError as error:
            self._warn("cannot open the memory", error)
            return False
        state.stamp, state.broken = mark, False
        try:
            saved = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(saved, dict):
                raise ValueError("not an object")
        except (ValueError, RecursionError) as error:
            self._warn("the memory is damaged", error)
            state.broken = True
            state.dirty = bool(state.jobs or state.unsure)
            return True
        jobs, unsure = saved.pop("jobs", None), saved.pop("unsure", None)
        jobs = {k: b for k, b in jobs.items() if JOB_KEY.fullmatch(k) and b and _bot_id(b) == b} \
            if isinstance(jobs, dict) else {}
        unsure = dict.fromkeys(k for k in unsure if isinstance(k, str) and JOB_KEY.fullmatch(k)) \
            if isinstance(unsure, list) else {}
        # Unsaved findings survive a file changed by someone else.
        state.jobs = state.jobs | jobs if state.dirty else jobs
        state.unsure = state.unsure | unsure if state.dirty else unsure
        state.extra = saved
        return True

    def _save(self, state: _Brain, path: Path) -> None:
        body = {**state.extra, "jobs": state.jobs, "unsure": list(state.unsure)}
        draft = path.with_name(path.name + ".tmp")
        try:
            path.parent.mkdir(exist_ok=True)  # no parents: never revive a deleted brain
            draft.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            if state.broken:
                os.replace(path, path.with_name(path.name + ".bad"))
            os.replace(draft, path)
            info = path.stat()
        except (OSError, ValueError) as error:
            self._warn("cannot save the memory, will retry", error)
            return
        state.stamp = (info.st_mtime_ns, info.st_size)
        state.dirty = state.broken = False


def make_router(jobs: BotJobs) -> Any:
    from fastapi import APIRouter

    router = APIRouter()

    # A plain def on purpose: FastAPI runs it in a worker thread, off the event loop.
    @router.get("/tasks/bots")
    def tasks_bots(brain: str = "") -> dict[str, Any]:
        return jobs.report(brain)

    return router
