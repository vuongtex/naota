"""Who changed which file: what NAOTA knows about its own work in one chat."""
import hashlib
import io
import json
import os
import threading
import time

from fs_paths import key, long_path, write_replacing
from undo_store import short

MAX_ROWS = 60_000       # files remembered per chat and kind
COARSE = 2_000_000_000  # ns; some disks keep file times in steps of two seconds
SLACK = 0.02            # seconds; the clock and the file times may be one system tick (up to 16 ms) apart


def stamp(mtime, ctime):
    """Latest moment (ns) a file is known to have changed. ctime also catches a copy that keeps its old mtime."""
    return max(mtime, ctime)


def slack(moment_ns):
    return 2.0 if moment_ns % COARSE == 0 else SLACK


def before(moment_ns, limit):
    """Did a change stamped `moment_ns` happen up to `limit` (seconds)?"""
    return moment_ns / 1e9 <= limit + slack(moment_ns)


def sha_of(path):
    """Digest of a file, '' when it cannot be read."""
    h = hashlib.sha256()
    try:
        with open(long_path(path), "rb") as f:
            for part in iter(lambda: f.read(io.DEFAULT_BUFFER_SIZE), b""):
                h.update(part)
    except OSError:
        return ""
    return h.hexdigest()


class Activity:
    """The record of one chat, kept in activity/<name>.json."""

    KINDS = ("written", "not_ours", "theirs", "broken")

    def __init__(self, root, sid):
        self.path = os.path.join(root, "activity", short(sid) + ".json")
        self.lock = threading.RLock()
        self.active, self.told = 0.0, False     # told: the chat heard that its folder is too heavy
        self.written, self.not_ours, self.theirs, self.broken = {}, {}, {}, {}
        try:
            with open(self.path, "rb") as f:
                got = json.loads(f.read())
            self.active, self.told = float(got.get("active") or 0), got.get("told") is True
            for kind in self.KINDS:
                rows = got.get(kind)
                if isinstance(rows, dict):
                    setattr(self, kind, {k if kind == "broken" else key(k): v for k, v in rows.items() if isinstance(v, str)})
        except (OSError, ValueError, TypeError, AttributeError):
            pass        # new, or lost: then whose() leans towards leaving files alone

    def save(self):
        with self.lock:
            data = {"active": self.active, "told": self.told}
            for kind in self.KINDS:
                rows = getattr(self, kind)
                while len(rows) > MAX_ROWS:
                    rows.pop(next(iter(rows)))
                data[kind] = rows
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            write_replacing(self.path, json.dumps(data).encode("utf-8", "surrogatepass"))

    def ours(self, path, sha):
        """NAOTA left this content there ('' for a file it removed)."""
        k = key(path)
        self.not_ours.pop(k, None)
        self.theirs.pop(k, None)
        self.written.pop(k, None)
        if sha:
            self.written[k] = sha

    def unsure(self, path, sha):
        self.written.pop(key(path), None)
        self.not_ours[key(path)] = sha

    def notice_owner(self, snap):
        """Before NAOTA starts again: files changed since it last stopped are the owner's."""
        if not self.active:
            return
        for rel, f in snap.files.items():
            if not before(stamp(f[3], f[4]), self.active):
                k = key(os.path.join(snap.ws, rel))
                if self.written.get(k) != f[0]:
                    self.theirs[k] = f[0]

    def whose(self, path, sha, moment_ns):
        """ours, unsure, theirs or unknown, for a file now holding `sha` ('' when it is gone)."""
        k = key(path)
        if sha and self.written.get(k) == sha:
            return "ours"
        if self.not_ours.get(k) == sha:
            return "unsure"
        if self.theirs.get(k) == sha:
            return "theirs"
        if not sha:
            return "ours"       # bringing back a missing file loses nothing
        if not self.active:
            return "unknown"
        return "ours" if before(moment_ns, self.active) else "theirs"

    def touch(self):
        self.active = time.time()
