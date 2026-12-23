"""Per-agent mute: who is silenced until when, and the Agents page endpoints."""
import json
import logging
import math
import os
import threading
import time
from datetime import datetime, time as clock_time, timedelta
from pathlib import Path

from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

FOREVER = -1
HOURS = {"1h": 1, "4h": 4}
MORNING = clock_time(8)
DEFAULT_BRAIN = "brain"
CHANNEL_PREFIX = "agent:"
# A click must survive a file busy for 1 s and be answered within 2 s.
# Both values are measured in thu_con_so.py.
GIVE_UP_AFTER = 1.5
RETRY_EVERY = 0.05


class Rejected(ValueError):
    """The request itself is wrong; nothing was changed."""


def wake_time(choice, now, zone):
    """Map a menu choice to 0 (ringing), FOREVER, or the Unix second it rings again."""
    choice = choice.strip().lower()
    if choice == "off":
        return 0
    if choice == "forever":
        return FOREVER
    if choice in HOURS:
        return now + HOURS[choice] * 3600
    if choice != "8am":
        raise Rejected("choice")
    day = datetime.fromtimestamp(now, zone).date()
    wake = datetime.combine(day, MORNING, zone).timestamp()
    if wake <= now:
        # Next calendar day, not +24 h: the night may be 23 or 25 hours long.
        wake = datetime.combine(day + timedelta(days=1), MORNING, zone).timestamp()
    return wake


def _number(value):
    """Return value if it is a finite number, else None (the file may hold anything)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:
        return None


def _active_mute(row, now):
    until = _number(row.get("muted_until")) if isinstance(row, dict) else None
    if until == FOREVER:
        return FOREVER
    return until if until is not None and until > now else 0


def _retry(step, deadline):
    while True:
        try:
            return step()
        except OSError:
            if time.monotonic() + RETRY_EVERY > deadline:
                raise
            time.sleep(RETRY_EVERY)


class AgentMutes:
    """Sole writer of agent_notify.json. Safe to call from any thread."""

    def __init__(self, path, brain_key, zone, now=time.time, log=None):
        self._path = Path(path)
        self._brain_key = brain_key
        self._zone = zone
        self._now = now
        self.log = log or logging.getLogger(__name__)
        self._write_lock = threading.Lock()
        self._cache_lock = threading.Lock()  # held for an assignment only, never for I/O
        self._cache = None  # ((mtime_ns, size), rows); rows are never edited in place
        self._replacing = False

    def is_muted(self, channel, brain):
        """Asked for each report. Any doubt means "not muted": a lost report is worse."""
        try:
            if not channel or not channel.startswith(CHANNEL_PREFIX):
                return False
            rows = self._load()
            row = rows.get(f"{self.key(brain)}|{channel[len(CHANNEL_PREFIX):]}")
            return _active_mute(row, self._now()) != 0
        except Exception:
            self.log.exception("mute check failed for %r in %r", channel, brain)
            return False

    def active(self, brain):
        """{slug: muted_until} of every agent of this brain that is muted now."""
        brain_key = self.key(brain)
        try:
            rows = self._load()
        except OSError:
            return {}
        now, found = self._now(), {}
        for key, row in rows.items():
            owner, _, slug = key.rpartition("|")
            until = _active_mute(row, now)
            if owner == brain_key and slug and until:
                found[slug] = until
        return found

    def mute(self, brain, slug, choice):
        """Apply a menu choice; returns (brain key, slug, muted_until)."""
        now = self._now()
        until = wake_time(choice, now, self._zone())
        return (*self._update(brain, slug, now, {"muted_until": until}), until)

    def opened(self, brain, slug):
        """Stamp read_at for pages older than this release; returns (brain key, slug, read_at)."""
        now = self._now()
        return (*self._update(brain, slug, now, {"read_at": now}), now)

    def key(self, brain):
        return self._brain_key(brain if brain and brain.strip() else DEFAULT_BRAIN)

    def _update(self, brain, slug, now, change):
        deadline = time.monotonic() + GIVE_UP_AFTER
        slug = slug.strip()
        if not slug or "|" in slug:
            raise Rejected("slug")
        brain_key = self.key(brain)
        if not self._write_lock.acquire(timeout=max(0, deadline - time.monotonic())):
            raise TimeoutError("another save is still waiting for the file")
        try:
            rows = dict(_retry(self._load, deadline))
            row = rows.get(f"{brain_key}|{slug}")
            row = dict(row) if isinstance(row, dict) else {}
            # Older releases count unread messages from read_at, so it must always exist.
            for field, default in (("read_at", now), ("muted_until", 0.0)):
                if _number(row.get(field)) is None:
                    row[field] = default
            rows[f"{brain_key}|{slug}"] = {**row, **change}
            self._save(rows, deadline)
        finally:
            self._replacing = False
            self._write_lock.release()
        return brain_key, slug

    def _load(self):
        """Current rows. Raises OSError when the file exists but cannot be read now."""
        seen = self._cache
        if seen and self._replacing:
            return seen[1]  # opening the file now would block the replace on Windows
        try:
            # Stat before reading: a file replaced in between only costs one more read.
            stamp = self._stamp(self._path)
            if seen and seen[0] == stamp:
                return seen[1]
            raw = self._path.read_bytes()
        except OSError as error:
            known = self._cache
            if known and (self._replacing or known is not seen):
                return known[1]  # the replace began after our check above
            if isinstance(error, FileNotFoundError):
                return {}
            raise
        try:
            rows = json.loads(raw) if raw.strip() else {}
        except (ValueError, RecursionError):
            rows = None
        if not isinstance(rows, dict):
            self.log.error("%s is damaged; treating every agent as not muted", self._path)
            rows = {}
        with self._cache_lock:
            if self._cache is seen:  # else a save finished meanwhile and knows better
                self._cache = (stamp, rows)
        return rows

    def _save(self, rows, deadline):
        data = json.dumps(rows, indent=1).encode()
        draft = self._path.with_name(self._path.name + ".tmp")

        def write_draft():
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(draft, "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            return self._stamp(draft)

        try:
            stamp = _retry(write_draft, deadline)
            self._replacing = True
            _retry(lambda: os.replace(draft, self._path), deadline)
        except OSError:
            try:
                draft.unlink(missing_ok=True)
            except OSError:
                pass  # the next save overwrites it
            raise
        with self._cache_lock:
            self._cache = (stamp, rows)

    @staticmethod
    def _stamp(path):
        info = os.stat(path)
        return info.st_mtime_ns, info.st_size


def make_router(mutes, counts, broadcast, pick):
    """Endpoints of the Agents page. Plain `def`: file waits stay off the event loop."""
    router = APIRouter()

    async def tell_tabs(packet):
        try:
            await broadcast(packet)
        except Exception:
            mutes.log.exception("could not tell the tabs about %r", packet)

    def failed(status, vi, en):
        return JSONResponse({"ok": False, "error": pick(vi, en)}, status)

    def change(action, field, *args):
        try:
            brain_key, slug, value = action(*args)
        except Rejected as wrong:
            return failed(400, f"Giá trị không hợp lệ: {wrong}", f"Invalid value: {wrong}")
        except Exception:
            mutes.log.exception("could not save %s for %r", field, args)
            return failed(503, "Chưa lưu được, hãy thử lại", "Not saved, please try again")
        packet = {"type": "agent_read", "slug": slug, "brain": brain_key}
        # After the answer: a stuck tab must not make the click look dead.
        return JSONResponse({"ok": True, field: value}, background=BackgroundTask(tell_tabs, packet))

    @router.get("/agents/unread")
    def unread(brain: str = "", skip: str = ""):
        brain = brain if brain.strip() else DEFAULT_BRAIN
        try:
            found = counts(brain, skip)
            muted = mutes.active(brain)
            agents = {}
            for slug in [*found["agents"], *(s for s in muted if s not in found["agents"])]:
                seen = found["agents"].get(slug, {})
                agents[slug] = {"n": int(seen.get("n") or 0), "chats": int(seen.get("chats") or 0),
                                "last_at": _number(seen.get("last_at")) or 0,
                                "muted_until": muted.get(slug, 0)}
            return JSONResponse({"ok": True, "agents": agents, "workflows": found["workflows"]})
        except Exception:
            mutes.log.exception("could not list unread counts of %r", brain)
            return failed(503, "Chưa đọc được danh sách", "The list could not be read")

    @router.post("/agents/mute")
    def mute(brain: str = Form(""), slug: str = Form(""), choice: str = Form("")):
        return change(mutes.mute, "muted_until", brain, slug, choice)

    @router.post("/agents/opened")
    def opened(brain: str = Form(""), slug: str = Form("")):
        return change(mutes.opened, "read_at", brain, slug)

    return router
