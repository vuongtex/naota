"""Schedules of every brain on one page, and whether this machine is the one that runs them."""
import logging
import os
import re
import threading
import time
from concurrent.futures import Future, wait as wait_for
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

log = logging.getLogger(__name__)

OFF_KEY, OUTSIDE_KEY = "schedules_off_here", "outside_brains"
MY_TASK = "my_task"
BUDGET_S = 3.2
MAX_ERROR = 160  # H8: what the owner reads today
SECRET = re.compile(r"[\w:-]{24,}")
YES = {"1", "true", "on", "yes"}
FAILED = object()

TEXT = {  # key -> wording per language; the caller picks one, this file never looks at a language code
    "off": {"vi": "chưa bật", "en": "not turned on"},
    "token": {"vi": "chưa có mã kết nối", "en": "no access token yet"},
    "people": {"vi": "chưa chọn ai được nhận tin", "en": "nobody is allowed to receive messages yet"},
    "none": {"vi": "Chưa có kênh nào để báo kết quả ra điện thoại.", "en": "There is no channel yet to send results to your phone."},
    "revoked": {"vi": "mã kết nối không còn dùng được, cần dán mã mới", "en": "the access token no longer works, paste a new one"},
    "conflict": {"vi": "một máy khác đang dùng cùng bot này", "en": "another machine is using the same bot"},
    "broken": {"vi": "{} đang lỗi: {}.", "en": "{} is having trouble: {}."},
}
FALLBACK = {key: next(iter(options.values())) for key, options in TEXT.items()}  # when the caller's picker fails


@dataclass(frozen=True)
class Channel:
    name: str
    enabled: bool
    has_token: bool
    has_recipient: bool
    error: str = ""  # "", "revoked", "conflict", or the raw message of the service


@dataclass
class Wiring:
    """Everything the host app provides. Any of these may be slow or raise."""
    brains_root: Callable[[], Path]
    default_brain: Callable[[], Path]
    display_name: Callable[[Path], str]
    resolve_key: Callable[[str], Path]  # brain key stored with a reminder -> folder
    loops: Callable[[Path], Iterable[dict]]
    reminders: Callable[[], Iterable[tuple[str, dict]]]  # whole store, live rows only: (brain key, row)
    running_loop: Callable[[], str]  # slug, or "" when idle
    note_brain: Callable[[Path], None]  # told on every overview about brains with work; must be cheap
    read_settings: Callable[[], dict]  # settings of this machine, never synced
    save_settings: Callable[[dict], None]  # merges the given keys
    channels: Callable[[], Iterable[Channel]]
    inbox: Callable[[], tuple[bool, str]]  # (accepts messages, error)
    pick: Callable[[dict[str, str]], str]  # given {language: wording}, returns the one to show


class _Reads:
    """One daemon thread per source at most, so a hung drive costs one thread however often the page polls."""

    def __init__(self):
        self._lock, self._flying, self._last, self._bad = threading.Lock(), {}, {}, set()

    def start(self, key, fn) -> Future:
        with self._lock:
            flight = self._flying.get(key)
            if not flight or flight.done():
                flight = self._flying[key] = Future()
                threading.Thread(target=self._run, args=(key, fn, flight), daemon=True).start()
            return flight

    def _run(self, key, fn, flight):
        value = self.safe(key, fn, FAILED)
        if value is not FAILED:
            self._last[key] = value
        flight.set_result(value)

    def safe(self, key, fn, default):
        try:
            value = fn()
            self._bad.discard(key)
            return value
        except Exception:
            if key not in self._bad:  # polled all day: log a fault once, not every few seconds
                self._bad.add(key)
                log.warning("cannot read %s", key, exc_info=True)
            return default

    def know(self, key, value):
        self._last[key] = value

    def wait(self, key, flight, deadline, default):
        done = wait_for([flight], timeout=max(0, deadline - time.monotonic())).done
        value = flight.result() if done else FAILED
        return self._last.get(key, default) if value is FAILED else value


def _ident(path) -> str:
    return os.path.normcase(os.path.realpath(path))


def _is_yes(value) -> bool:
    return str(value).strip().lower() in YES


class ScheduleOverview:
    def __init__(self, wiring: Wiring, budget_s: float = BUDGET_S):
        self.w, self.budget_s = wiring, budget_s
        self._reads = _Reads()
        self._lock = threading.Lock()
        self._outside: dict[str, str] = {}  # seen since start, kept even when saving fails
        self._saved: set[str] = set()
        self._off = self._asked = False
        self._notify = {  # name -> (reader, answer when it never replied); shared by the page and H9
            "channels": (lambda: list(wiring.channels()), None),
            "words": (lambda: {key: wiring.pick(options) for key, options in TEXT.items()}, FALLBACK)}

    def runs_here(self) -> bool:
        # Unreadable settings keep the last answer: a machine switched off must not start ringing twice.
        self._off = self._reads.safe("switch", lambda: _is_yes(self.w.read_settings().get(OFF_KEY)), self._off)
        return not self._off

    def may_run(self, kind: str) -> bool:
        """For the scheduler, before anything fires on its own. The owner's own tasks always ring."""
        return kind == MY_TASK or self.runs_here()

    def set_runs(self, runs: bool) -> dict:
        self._reads.safe("saving the switch", lambda: self.w.save_settings({OFF_KEY: not runs}), None)
        now = self.runs_here()  # read back, so a failed save is never shown as done
        return {"ok": now == runs, "runs": now}

    def _shared(self) -> dict[str, str]:
        """ident -> path of each folder in the shared place. First level only."""
        root, found = Path(self.w.brains_root()), {}
        with os.scandir(root) as entries:
            # Real folders first, so a link to a sibling never replaces the sibling's own path.
            names = sorted((e.is_symlink(), e.name) for e in entries if e.is_dir() and e.name[0] != ".")
        for _, name in names:
            found.setdefault(_ident(root / name), str(root / name))
        return found

    def _others(self) -> list[str]:
        default = self._reads.safe("default brain", lambda: [str(self.w.default_brain())], [])
        saved = self._reads.safe("outside brains", lambda: list(self.w.read_settings().get(OUTSIDE_KEY) or []), [])
        return list(dict.fromkeys(default + saved + list(self._outside.values())))

    def _place(self, path) -> tuple[str, str, bool] | None:
        """(ident, path, exists), or None for a folder that starts with a dot."""
        ident, root = Path(_ident(path)), _ident(self.w.brains_root())
        parts = ident.relative_to(root).parts if ident.is_relative_to(root) else (ident.name,)
        hidden = any(part.startswith(".") for part in (Path(path).name, *parts))
        return None if hidden else (str(ident), str(path), os.path.isdir(path))

    def _find(self, paths, deadline) -> dict[str, tuple[str, str, bool]]:
        """Each path is looked up on its own: one dead network drive must not hide the others."""
        flights = {p: self._reads.start(("place", p), lambda p=p: self._place(p)) for p in paths}
        places = {p: self._reads.wait(("place", p), flight, deadline, None) for p, flight in flights.items()}
        return {p: place for p, place in places.items() if place}

    def brains_to_scan(self) -> list[Path]:
        """For background work. An unplugged brain is skipped now but stays remembered."""
        # H10: only the first ask after start may wait. Later asks take what is already known of a silent drive.
        deadline = time.monotonic() + (0 if self._asked else self.budget_s)
        self._asked = True
        shared = self._reads.wait("shared", self._reads.start("shared", self._shared), deadline, {})
        others = {i: path for i, path, exists in self._find(self._others(), deadline).values() if exists}
        return [Path(path) for path in {**others, **shared}.values()]

    def remember(self, path) -> None:
        """Keep a brain outside the shared folder in the scan list, across restarts."""
        path = os.path.abspath(path)
        ident, root = _ident(path), _ident(self.w.brains_root())
        if ident in self._saved or root in (os.path.dirname(ident), _ident(os.path.dirname(path))):
            return
        self._reads.know(("place", path), self._place(path))  # H10: the next scan has it without waiting
        with self._lock:
            self._outside.setdefault(ident, path)
            old = list(self.w.read_settings().get(OUTSIDE_KEY) or [])  # raises rather than overwrite an unread list
            new = [p for i, p in self._outside.items() if i not in map(_ident, old)]
            if new:
                self.w.save_settings({OUTSIDE_KEY: old + new})
            self._saved = set(self._outside)  # the page polls: write only when there is news

    def _found_work(self, paths: list[str]) -> None:
        for path in paths:
            self._reads.safe(("remember", path), lambda: self.remember(path), None)
            self._reads.safe(("note", path), lambda: self.w.note_brain(Path(path)), None)

    def _reminders(self) -> dict[str, list[dict]]:  # folder -> rows
        folder, found = {}, {}
        for key, row in self.w.reminders():
            if key not in folder:
                folder[key] = self._reads.safe(("key", key), lambda: str(self.w.resolve_key(key)), "")
            if folder[key] and isinstance(row, dict):
                found.setdefault(folder[key], []).append(row)
        return found

    def _brain(self, path: str) -> tuple[str, list[dict]]:
        name = self._reads.safe(("name", path), lambda: self.w.display_name(Path(path)), "") or Path(path).name
        return name, self._reads.safe(("loops", path), lambda: [dict(row) for row in self.w.loops(Path(path))], [])

    def outside_channel(self) -> dict:
        """H9: can this machine report to a phone, and what each channel lacks. Touches no brain."""
        deadline, reads = time.monotonic() + self.budget_s, self._reads
        flights = {key: reads.start(key, fn) for key, (fn, _) in self._notify.items()}
        state = _channel_state(*(reads.wait(key, flights[key], deadline, d) for key, (_, d) in self._notify.items()))
        return {key: state[key] for key in ("kenh_ngoai", "thieu_kenh_ngoai")}

    def overview(self) -> dict:
        deadline, reads, w = time.monotonic() + self.budget_s, self._reads, self.w
        sources = {  # name -> (reader, answer when it never replied)
            "shared": (self._shared, {}), "others": (self._others, []), "reminders": (self._reminders, {}),
            "default": (lambda: _ident(w.default_brain()), ""), "running": (lambda: w.running_loop() or "", ""),
            "inbox": (lambda: tuple(w.inbox()), (True, "")), **self._notify}
        flights = {key: reads.start(key, fn) for key, (fn, _) in sources.items()}

        def answer(key):
            return reads.wait(key, flights[key], deadline, sources[key][1])

        def read_brains(paths):
            return {i: reads.start(("brain", i), lambda path=path: self._brain(path)) for i, path in paths.items()}

        shared = answer("shared")
        brains = read_brains(shared)  # started before anything that an outside drive may hold up
        reminders, mine = answer("reminders"), {}
        places = self._find([*answer("others"), *reminders], deadline)
        for folder in filter(places.get, reminders):
            mine.setdefault(places[folder][0], []).extend(reminders[folder])
        others = {i: path for i, path, _ in places.values() if i not in shared}
        brains.update(read_brains(others))
        default, rows = answer("default"), []
        for ident, path in {**shared, **others}.items():
            name, loops = reads.wait(("brain", ident), brains[ident], deadline, (Path(path).name, []))
            if ident in shared or loops or ident in mine:
                tag = {"brain_name": name, "brain_path": path}
                rows.append({"name": name, "path": path, "is_default": ident == default,
                             "loops": [{**row, **tag} for row in loops],
                             "reminders": [{**row, **tag} for row in mine.get(ident, [])]})
        rows.sort(key=lambda b: (not b["is_default"], b["name"].casefold(), b["path"]))
        busy = [b["path"] for b in rows if b["loops"] or b["reminders"]]
        reads.wait("work", reads.start("work", lambda: self._found_work(busy)), deadline, None)
        (ok, error), slug = answer("inbox"), answer("running")
        notify = {"ok": bool(ok), "error": error or "", **_channel_state(answer("channels"), answer("words"))}
        return {"brains": rows, "running": bool(slug), "running_slug": slug, "notify": notify}


def _brief(error: str) -> str:
    flat = " ".join(SECRET.sub("***", error).split()).strip(" .")
    return flat if len(flat) <= MAX_ERROR else flat[:MAX_ERROR] + "..."


def _channel_state(channels: list[Channel] | None, text: dict[str, str]) -> dict:
    if channels is None:  # settings unreadable: raise no false alarm
        return {"warn": "", "kenh_ngoai": True, "thieu_kenh_ngoai": ""}
    ready = [c for c in channels if c.enabled and c.has_token and c.has_recipient]
    missing = [f"{c.name}: " + ", ".join(text[gap] for gap, there in (
        ("off", c.enabled), ("token", c.has_token), ("people", c.has_recipient)) if not there) + "." for c in channels]
    warn = [text["broken"].format(c.name, text[c.error] if c.error in ("revoked", "conflict") else _brief(c.error))
            for c in ready if (c.error or "").strip()]
    return {"warn": " ".join(dict.fromkeys(warn)), "kenh_ngoai": bool(ready),
            "thieu_kenh_ngoai": "" if ready else " ".join(dict.fromkeys(missing)) or text["none"]}


def make_router(service: ScheduleOverview) -> APIRouter:
    router = APIRouter()

    @router.get("/viec/all")
    def all_work():  # plain def: FastAPI runs it off the event loop
        return service.overview()

    @router.get("/schedules/this-machine")
    def read_switch():
        return {"ok": True, "runs": service.runs_here()}

    @router.post("/schedules/this-machine")
    async def write_switch(request: Request):
        form = await request.form()
        if "runs" not in form:  # a malformed request must not silently stop every schedule
            raise HTTPException(400, "missing form field: runs")
        return await run_in_threadpool(service.set_runs, _is_yes(form["runs"]))

    return router
