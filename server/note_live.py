"""Live note changes: one shared watcher per folder, fanned out to listeners.

Each watched folder owns a thread. The thread uses the optional `watchfiles`
library when it loads and always keeps a slow stat sweep running, because a
network drive reports no file events and nothing tells us so in advance.
"""
import asyncio
import json
import os
import stat
import sys
import threading
import time

from note_names import is_note_file, nfc
from note_scan import DEFAULT_MAX_NOTES, Root, birth_seconds, make_node, read_targets, walk_notes

POLL_SECONDS = 10.0    # a dot that shows up within ~10 s still reads as "it appeared by itself"
QUIET_SECONDS = 60.0   # sweep spacing while file events work: a 1.7 s sweep costs under 3% of a core
LINGER_SECONDS = 20.0  # covers a page reload on a slow phone without rebuilding the watcher
BURST_LIMIT = 200      # a tenth of the 2,000-dot map; a larger batch is a re-sync, not edits
QUEUE_LIMIT = 400      # two full bursts; a tab further behind is asleep and will reload
_ADDED = 1             # watchfiles.Change.added


def _inside(path: str, folder: str):
    """`path` relative to `folder` with "/" separators, or None when outside."""
    try:
        rel = os.path.relpath(path, folder)
    except ValueError:  # another drive
        return None
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        return None
    return "" if rel == os.curdir else rel.replace(os.sep, "/")


def _hidden(rel: str) -> bool:
    return any(part.startswith(".") for part in rel.split("/"))


def _covers(outer: str, folder: str) -> bool:
    """True when watching `outer` also reports changes inside `folder`."""
    rel = _inside(folder, outer)
    return bool(rel) and not _hidden(rel)  # a watcher skips hidden folders


class Subscription:
    """One listener. `queue` yields ready-to-send JSON texts."""

    def __init__(self, roots: list[Root], queue_limit: int):
        self.loop = asyncio.get_running_loop()
        self.queue: asyncio.Queue = asyncio.Queue(queue_limit)
        # Listen to outermost folders only, so a change in a nested folder
        # arrives once. Each watched folder maps to the asked roots inside it,
        # in asking order: the first match names the note, as the map does.
        self.plan: dict[str, list[tuple[Root, str]]] = {}
        for root in roots:
            if not any(_covers(other.real, root.real) for other in roots):
                self.plan[root.real] = []
        for watched, inner in self.plan.items():
            for root in roots:
                if root.real == watched or _covers(watched, root.real):
                    inner.append((root, _inside(root.real, watched)))

    def offer(self, watched: str, events: list[dict]) -> None:
        """Runs on this listener's loop."""
        for event in events:
            rel = event["rel"]
            for root, prefix in self.plan.get(watched, ()):
                if prefix and not rel.startswith(prefix + "/"):
                    continue
                inner = rel[len(prefix) + 1:] if prefix else rel
                node = make_node(root.name, inner, event["born"])
                # A note naming itself draws no line on the map; keep the live picture the same.
                message = {"type": "graph_add", "node": node, "isNew": event["is_new"],
                           "linkTargets": [t for t in event["targets"] if t != node["id"]]}
                try:
                    self.queue.put_nowait(json.dumps(message, ensure_ascii=False))
                except asyncio.QueueFull:  # a stalled tab loses updates, nobody else does
                    return
                break


class _Feed:
    """Watches one folder from its own thread until stopped."""

    def __init__(self, hub: "LiveHub", folder: str):
        self.hub = hub
        self.folder = folder
        self.listeners: set[Subscription] = set()
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.reaper: threading.Timer | None = None
        self._swept: dict[str, tuple] = {}  # what the last sweep saw
        self._known: dict[str, tuple] = {}  # what listeners have been told
        threading.Thread(target=self._run, name="note-feed", daemon=True).start()

    def _run(self) -> None:
        try:
            self._sweep(announce=False)
        finally:
            self.ready.set()
        try:
            self._follow_events()
        except Exception:
            pass  # no library, watcher limit reached, folder gone: the sweep below delivers
        while not self.stop.wait(self.hub.poll_seconds):
            self._sweep(announce=True)

    def _follow_events(self) -> None:
        import watchfiles  # optional, loaded only once a folder is really watched

        wake_ms = max(1, int(self.hub.poll_seconds * 1000))
        stream = watchfiles.watch(self.folder, watch_filter=None, stop_event=self.stop,
                                  rust_timeout=wake_ms, yield_on_timeout=True)
        # Events are trusted, so sweeps are sparse, until a sweep finds a change
        # they missed (a network drive); the next event batch restores the trust.
        pause = self.hub.quiet_seconds
        last_sweep = time.monotonic()
        try:
            for changes in stream:
                if self.stop.is_set():
                    break
                added: dict[str, bool] = {}
                for change, path in changes:
                    added[path] = added.get(path, False) or int(change) == _ADDED
                if added:
                    self._handle(added)
                    pause = self.hub.quiet_seconds
                if time.monotonic() - last_sweep >= pause:
                    if self._sweep(announce=True):
                        pause = self.hub.poll_seconds
                    last_sweep = time.monotonic()
        finally:
            stream.close()  # releases the operating-system watch right away

    def _sweep(self, announce: bool) -> bool:
        """True when the sweep found a change nobody had reported yet."""
        # No note limit here: a note born beyond the map's limit is still news.
        files, _ = walk_notes([Root("", self.folder)], sys.maxsize)
        fresh = {note.abs: (note.mtime_ns, note.size) for note in files}
        changed = {path: True for path, seen in fresh.items() if self._swept.get(path) != seen}
        for path in self._swept.keys() - fresh.keys():  # deleted: a later return counts as new
            self._known.pop(self._key(path), None)
        self._swept = fresh
        return bool(changed) and self._handle(changed, announce)

    def _key(self, path: str) -> str:
        return os.path.normcase(nfc(path))

    def _handle(self, added: dict[str, bool], announce: bool = True) -> bool:
        events: list[dict] = []
        news = False
        for path in sorted(added):
            rel = _inside(path, self.folder)
            if rel is None:  # some platforms report the unresolved path
                rel = _inside(os.path.realpath(path), self.folder)
            if not rel or _hidden(rel) or not is_note_file(rel):
                continue
            key = self._key(path)
            try:
                info = os.stat(path)
            except OSError:  # deleted: the dot goes away on the next page load
                self._known.pop(key, None)
                continue
            mark = (info.st_mtime_ns, info.st_size)
            before = self._known.get(key)
            if before == mark or not stat.S_ISREG(info.st_mode):
                continue  # already told through the other path
            self._known[key] = mark
            news = True
            if not announce or len(events) >= self.hub.burst_limit:
                continue  # remembered, so the overflow of a mass change is not replayed later
            events.append({"rel": rel, "born": birth_seconds(info),
                           "targets": read_targets(path) or [],
                           "is_new": before is None and added[path]})
        if events:
            for listener in self.hub.listeners_of(self):
                try:
                    listener.loop.call_soon_threadsafe(listener.offer, self.folder, events)
                except RuntimeError:  # that listener's loop is gone
                    pass
        return news


class LiveHub:
    """Shares one watcher per folder between all listeners. Thread-safe."""

    def __init__(self, max_notes: int = DEFAULT_MAX_NOTES, poll_seconds: float = POLL_SECONDS,
                 linger_seconds: float = LINGER_SECONDS, burst_limit: int = BURST_LIMIT,
                 queue_limit: int = QUEUE_LIMIT, quiet_seconds: float = QUIET_SECONDS):
        self.max_notes = max_notes  # kept for callers; sweeps no longer stop at it
        self.poll_seconds = poll_seconds    # sweep spacing without working file events
        self.quiet_seconds = quiet_seconds  # sweep spacing while file events work
        self.linger_seconds = linger_seconds
        self.burst_limit = burst_limit
        self.queue_limit = queue_limit
        self._lock = threading.Lock()
        self._feeds: dict[str, _Feed] = {}

    @property
    def watcher_count(self) -> int:
        with self._lock:
            return len(self._feeds)

    def listeners_of(self, feed: _Feed) -> list[Subscription]:
        with self._lock:
            return list(feed.listeners)

    async def subscribe(self, roots: list[Root]) -> Subscription:
        """Start listening. Returns once every folder has its baseline, so
        anything written after this call is reported."""
        listener = Subscription(roots, self.queue_limit)
        with self._lock:
            feeds = []
            for folder in listener.plan:
                feed = self._feeds.get(folder)
                if feed is None:
                    feed = self._feeds[folder] = _Feed(self, folder)
                if feed.reaper:
                    feed.reaper.cancel()
                    feed.reaper = None
                feed.listeners.add(listener)
                feeds.append(feed)
        try:
            for feed in feeds:
                if not feed.ready.is_set():
                    await asyncio.to_thread(feed.ready.wait)
        except BaseException:
            self.unsubscribe(listener)
            raise
        return listener

    def unsubscribe(self, listener: Subscription) -> None:
        with self._lock:
            for folder in listener.plan:
                feed = self._feeds.get(folder)
                if feed is None:
                    continue
                feed.listeners.discard(listener)
                if not feed.listeners and feed.reaper is None:
                    # Linger a little: a page reload reconnects within seconds.
                    feed.reaper = threading.Timer(self.linger_seconds, self._reap, [feed])
                    feed.reaper.daemon = True
                    feed.reaper.start()

    def _reap(self, feed: _Feed) -> None:
        with self._lock:
            if feed.listeners or self._feeds.get(feed.folder) is not feed:
                return
            del self._feeds[feed.folder]
        feed.stop.set()

    def close(self) -> None:
        """Stop every watcher; call when the server shuts down."""
        with self._lock:
            feeds, self._feeds = list(self._feeds.values()), {}
        for feed in feeds:
            if feed.reaper:
                feed.reaper.cancel()
            feed.stop.set()
