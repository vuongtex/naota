"""What the whole team room shares: the ports handed in, the I/O pool, posting, naming.

Rule of the room: every read or write of a store runs on a pool thread through `Kit.io`;
the server loop only coordinates. Checks and effects that must not interleave with the
owner's changes run under `ports.lock`, one re-entrant lock shared with other units.
"""

import asyncio
import datetime
import hashlib
import logging
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import team_words
from team_room_db import Process, TeamDb
from team_directives import find_agent

log = logging.getLogger("naota.team")

LEADER_ROW = "__leader__"
IO_THREADS = 16
NAME_TTL_S = 30
TEXT_KEEP = 1000
CALLS_OWNER = re.compile(r"(?<!\w)@(?:chủ nhóm|chủ team|chu nhom|owner)(?![^\W_])", re.IGNORECASE)


class Refused(Exception):
    """The owner asked for something that cannot be done; carries what the route returns."""

    def __init__(self, status, text, **extra):
        super().__init__(text)
        self.status, self.text, self.extra = status, text, extra


@dataclass
class Ports:
    """Everything outside the room. Signatures are in cach-noi.md. None means "not installed"."""

    db_path: Any
    teams: Any
    agents: Any
    engines: Any
    sessions: Any
    jobs: Any
    pick: Any
    push: Any = None
    owner_tz: Any = None
    lock: Any = field(default_factory=threading.RLock)
    accounts: Any = None
    ledger: Any = None
    usage: Any = None
    gate: Any = None
    steer: Any = None
    tool_scope: Any = None
    context: Any = None
    feedback: Any = None
    lessons: Any = None
    leader_ops: Any = None
    judge: Any = None
    signals: Any = None
    docs: Any = None
    notify: Any = None
    approval: Any = None
    acceptance: Any = None
    once: Any = None
    marks: Any = None
    split_shares: Any = None
    on_job_done: tuple = ()


def env_number(name, default, low, high):
    """A whole number from the environment; anything unreadable is the default."""
    try:
        value = int(float(os.environ.get(name, "").strip()))
    except (ValueError, OverflowError):
        return default
    return max(low, min(high, value))


def resume_enabled():
    return os.environ.get("NAOTA_RESUME_AFTER_RESTART", "").strip().lower() not in ("0", "false", "off", "no")


def sha_text(text):
    return hashlib.sha256(str(text).encode("utf-8", "replace")).hexdigest()


def one_line(text, size=0):
    text = " ".join(str(text or "").split())
    return text if not size or len(text) <= size else text[: size - 3].rstrip() + "..."


def calls_owner(text):
    return bool(CALLS_OWNER.search(unicodedata.normalize("NFC", text or "")))


class Kit:
    def __init__(self, ports, clock=time.time):
        self.ports, self.now = ports, clock
        self.db = TeamDb(ports.db_path)
        self.process = Process(lambda: self.db.path.parent)
        self.pool = ThreadPoolExecutor(IO_THREADS, thread_name_prefix="team-io")
        self.lock = ports.lock
        self.loop = None
        self._names = {}
        self._kept = set()

    # words, names, time

    def say(self, key, **slots):
        return team_words.say(self.ports.pick, key, **slots)

    def name(self, agent_key):
        """Display name, at most half a minute old; None when the assistant is gone."""
        at, name = self._names.get(agent_key, (None, None))
        if at is None or not 0 <= self.now() - at < NAME_TTL_S:
            profile = self.ports.agents.get(agent_key)
            name = profile and (profile.get("name") or profile.get("slug"))
            self._names[agent_key] = (self.now(), name)
        return name

    def name_or_gone(self, agent_key):
        return self.name(agent_key) or self.say("someone_gone")

    def find_member(self, team_id, who):
        """An active member's key from whatever an assistant calls them; None when nobody fits."""
        def name(key, what):
            return (self.ports.agents.get(key) or {}).get(what)
        return find_agent(self.ports.teams.members(team_id), name, who)

    def owner_time(self, ts=None):
        zone = self.ports.owner_tz() if self.ports.owner_tz else None
        return datetime.datetime.fromtimestamp(self.now() if ts is None else ts, zone)

    def when(self, ts):
        """A time for the owner to read; the date is there only when it is not today."""
        at = self.owner_time(ts)
        return at.strftime("%H:%M" if at.date() == self.owner_time().date() else "%d/%m %H:%M")

    def day_start(self):
        midnight = self.owner_time().replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight.replace(fold=0).timestamp()

    # running things

    def bind(self):
        self.loop = asyncio.get_running_loop()

    async def io(self, fn, *args, **kwargs):
        """Run blocking work on the pool. Being cut waits for the write to end first."""
        future = asyncio.get_running_loop().run_in_executor(self.pool, lambda: fn(*args, **kwargs))
        cut = None
        while not future.done():
            try:
                await asyncio.wait({future})
            except asyncio.CancelledError as exc:
                cut = exc
        if cut:
            if not future.cancelled() and future.exception():
                log.warning("team write failed while its turn was cut: %s", future.exception())
            raise cut
        return future.result()

    def spawn(self, coro, name=""):
        """Start background work from any thread; it is kept until it ends."""
        try:
            here = asyncio.get_running_loop()
        except RuntimeError:
            here = None
        if here is None or (self.loop and here is not self.loop):
            self.loop.call_soon_threadsafe(self._start, coro, name)
            return None
        return self._start(coro, name)

    def _start(self, coro, name):
        task = asyncio.get_running_loop().create_task(coro, name=name or None)
        self._kept.add(task)
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task):
        self._kept.discard(task)
        if not task.cancelled() and task.exception():
            log.error("team background work failed", exc_info=task.exception())

    def on_loop(self, fn, *args):
        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(fn, *args)

    async def idle(self):
        """Wait until all background work is over (shutdown and tests)."""
        while self._kept - {asyncio.current_task()}:
            await asyncio.wait(self._kept - {asyncio.current_task()})

    async def close(self):
        me = asyncio.current_task()
        while self._kept - {me}:
            for task in self._kept - {me}:
                task.cancel()
            await asyncio.wait(self._kept - {me})
        await asyncio.get_running_loop().run_in_executor(None, self.pool.shutdown)
        self.process.close()

    def quiet(self, part, method, *args, default=None, **kwargs):
        """Call an optional port; missing or broken gives the default."""
        target = getattr(self.ports, part)
        fn = target if target is None or not method else getattr(target, method, None)
        if fn is None:
            return default
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            log.warning("team port %s.%s failed: %s", part, method, exc)
            return default

    @staticmethod
    def attempt(fn, *args, default=None):
        """Run one of our own steps whose failure must not stop the others."""
        try:
            return fn(*args)
        except Exception:
            log.exception("team step %s failed", getattr(fn, "__name__", fn))
            return default

    # pushing and posting

    def push(self, packet):
        self.quiet("push", "", packet)

    def push_message(self, team_id, message_id):
        message = self.ports.sessions.get(message_id)
        if message:
            self.push({"type": "team_message", "team_id": team_id, "message": page_message(message)})
        return message

    def push_state(self, team_id):
        self.push({"type": "team_state", "team_id": team_id})

    def patch_message(self, team_id, message_id, patch):
        self.ports.sessions.patch_meta(message_id, patch)
        self.push_message(team_id, message_id)

    def tell_owner(self, team, text, kind, key=""):
        if team.get("notify", True):
            self.quiet("notify", "", team, text, kind, key)

    def post(self, team_id, author_kind, content, author_ref="", reply_to=None, task_id=None, step_id=None,
             meta=None, client_msg_id=None):
        """The one way a message enters a team chat. Returns the message id."""
        team = self.ports.teams.get(team_id)
        if not team:
            raise Refused(404, self.say("no_team"))
        meta = dict(meta or {})
        calling = (author_kind == "agent" and team.get("leader_key") in (None, "", author_ref)
                   and calls_owner(content))
        if calling:
            meta["asks_owner"] = True
        message_id, created = self.ports.sessions.add(
            team["session_id"], role="user" if author_kind == "owner" else "assistant",
            content=content, author_kind=author_kind, author_ref=author_ref, reply_to=reply_to, task_id=task_id,
            step_id=step_id, meta=meta, client_msg_id=client_msg_id)
        if created:
            self.quiet("teams", "touch", team_id)
            try:
                self.push_message(team_id, message_id)
            except Exception as exc:  # already saved; the page reads it on its next load
                log.warning("team message push failed: %s", exc)
            if calling:
                text = one_line(CALLS_OWNER.sub("", unicodedata.normalize("NFC", content)), 160)
                self.tell_owner(team, self.say("calls_owner", name=self.name_or_gone(author_ref),
                                               team=team.get("name") or "", text=text), "waiting", f"msg:{message_id}")
        return message_id

    async def apost(self, *args, **kwargs):
        return await self.io(self.post, *args, **kwargs)


PAGE_FIELDS = ("id", "role", "content", "ts", "author_kind", "author_ref", "client_msg_id", "reply_to", "task_id",
               "step_id", "meta")


def page_message(message):
    return dict({name: message.get(name) for name in PAGE_FIELDS}, content_sha=sha_text(message.get("content") or ""))
