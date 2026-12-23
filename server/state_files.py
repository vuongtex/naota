"""How this group touches the disk: whole-file replace, line append, delayed save.

Every file is readable by its owner only. Callers keep the truth in memory, so
nothing here is needed to answer a request.
"""
import json
import os
import secrets
import threading
import time
from pathlib import Path

# Waits between tries while another program (an antivirus) holds the file.
HELD_WAITS = (0.01, 0.02, 0.04, 0.08, 0.15, 0.3, 0.6, 0.8)


def patiently(action):
    """Run action, trying again while the file is held by someone else."""
    for wait in HELD_WAITS:
        try:
            return action()
        except PermissionError:
            time.sleep(wait)
    return action()


def write_whole(path, text):
    """Replace the file completely, or leave the old one untouched."""
    path = Path(path)
    draft = path.with_name(f"{path.name}.{secrets.token_hex(6)}.tmp")
    try:
        handle = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as out:
            out.write(text.encode("utf-8", "replace"))
            out.flush()
            os.fsync(out.fileno())
        patiently(lambda: os.replace(draft, path))
    except BaseException:
        try:
            os.unlink(draft)
        except OSError:
            pass
        raise


def write_json(path, value):
    write_whole(path, json.dumps(value, ensure_ascii=False))


def read_json(path):
    """The parsed content, or None when missing or damaged.

    A file that exists but cannot be read raises OSError: the caller must not
    mistake "held for a moment" for "empty" and overwrite it.
    """
    try:
        return json.loads(Path(path).read_bytes().decode("utf-8-sig"))
    except FileNotFoundError:
        return None
    except (ValueError, RecursionError):
        return None


def append_line(path, record, full_at, older):
    """Add one JSON line; a file that reached full_at bytes becomes `older`."""
    try:
        if os.path.getsize(path) >= full_at:
            patiently(lambda: os.replace(path, older))
    except FileNotFoundError:
        pass
    except OSError:
        pass  # still held: keep adding to the big file rather than lose a line
    line = json.dumps(record, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
    handle = patiently(lambda: os.open(
        path, os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o600))
    with os.fdopen(handle, "r+b", buffering=0) as out:
        if hasattr(os, "fchmod"):
            os.fchmod(out.fileno(), 0o600)
        if out.seek(0, os.SEEK_END):
            out.seek(-1, os.SEEK_END)
            if out.read(1) != b"\n":
                line = b"\n" + line  # a power cut left half a line behind
        if out.write(line) < len(line):
            raise OSError("disk full")


class DelayedSave:
    """Runs save() once, at most `delay` seconds after the first touch()."""

    def __init__(self, save, delay):
        self._save, self._delay = save, delay
        self._timer = None
        self._lock = threading.Lock()

    def touch(self):
        with self._lock:
            if self._timer is None:
                self._timer = threading.Timer(self._delay, self._fire)
                self._timer.daemon = True
                self._timer.start()

    def _fire(self):
        with self._lock:
            self._timer = None
        try:
            self._save()
        except OSError:
            self.touch()

    def flush(self):
        """Save now if something is waiting (call this when the app stops)."""
        with self._lock:
            waiting, self._timer = self._timer, None
        if waiting:
            waiting.cancel()
            self._save()
