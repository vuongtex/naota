"""Read checkpoints saved by earlier releases in a bare git store. Nothing new is ever added there.

This whole file can go once no such checkpoints are left (at least two releases).
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time

from fs_paths import NO_WINDOW, write_replacing
from undo_scan import MAX_FILE

_HEX = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?$")
_REF = re.compile(r"refs/naota/[0-9a-f]{16}/[\w-]+$")
_NOTE = "naota-left-out: "
LFS = b"version https://git-lfs"
TIMEOUT = 600       # seconds for one git command; clearing out a full store on a slow machine is the longest


class BookLocked(Exception):
    """The list exists but cannot be read now. It must not be taken for an empty one."""


class OldStore:
    def __init__(self, root):
        self.root, self.store = root, os.path.join(root, "store")
        self._lock, self._size, self._dirty = threading.RLock(), None, False

    # -- the list

    def _book(self):
        """{chat: [entries]} of so-2.json, or of so.json while there is no so-2.json."""
        for name in ("so-2.json", "so.json"):
            path = os.path.join(self.root, name)
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except FileNotFoundError:
                continue
            except OSError as e:
                raise BookLocked() from e
            try:
                book = json.loads(data)
                if not isinstance(book, dict):
                    raise ValueError
                return {sid: [m for m in rows if self._good(m)] for sid, rows in book.items() if isinstance(rows, list)}
            except ValueError:
                aside = "%s.hong-%s.json" % (path[:-5], time.strftime("%Y%m%d-%H%M%S"))
                if name == "so-2.json":
                    os.replace(path, aside)
                else:
                    shutil.copyfile(path, aside)    # so.json itself is never changed
                return {}
        return {}

    @staticmethod
    def _good(m):
        return isinstance(m, dict) and isinstance(m.get("ws"), str) and isinstance(m.get("luc"), (int, float)) \
            and isinstance(m.get("id"), str) and bool(_HEX.match(str(m.get("commit")))) and bool(_REF.match(str(m.get("ref"))))

    def marks(self, sid):
        with self._lock:
            return [{**m, "sid": sid} for m in self._book().get(sid, [])]

    def all_marks(self):
        with self._lock:
            return [{**m, "sid": sid} for sid, rows in self._book().items() for m in rows]

    def drop(self, heads):
        """Forget checkpoints. The shortened list always goes to so-2.json."""
        gone = {h["id"] for h in heads}
        with self._lock:
            book = self._book()
            left = {sid: [m for m in rows if m["id"] not in gone] for sid, rows in book.items()}
            write_replacing(os.path.join(self.root, "so-2.json"), json.dumps({s: r for s, r in left.items() if r}).encode())
            for h in heads:
                self._git("update-ref", "-d", h["ref"])
            self._dirty = True

    def clear_out(self):
        with self._lock:
            if not os.path.isdir(self.store):
                return
            try:
                empty = not any(self._book().values())
            except BookLocked:
                return
            if empty:
                shutil.rmtree(self.store, **{"onexc" if sys.version_info >= (3, 12) else "onerror": _force})
            elif self._dirty:
                self._git("gc", "--prune=now", "--quiet")
            self._dirty, self._size = False, None

    def size(self):
        from undo_store import weigh
        with self._lock:
            if self._size is None:
                self._size = weigh(self.store) if os.path.isdir(self.store) else 0
            return self._size

    # -- git

    @staticmethod
    def _env():
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return {**env, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}

    def _args(self, *args):
        return ["git", "--git-dir=" + self.store, "-c", "safe.directory=*", "-c", "core.quotepath=off", *args]

    def _git(self, *args):
        """Output of a git command, or None when it failed or git is not there."""
        try:
            done = subprocess.run(self._args(*args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=self._env(), timeout=TIMEOUT, **NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None

    def open_mark(self, head):
        """OldMark for a list entry, or None when the store cannot give it."""
        tree = self._git("ls-tree", "-r", "-z", "-l", head["commit"])
        text = self._git("cat-file", "commit", head["commit"])
        if tree is None or text is None:
            return None
        mark = OldMark(self, head)
        for row in tree.decode("utf-8", "surrogateescape").split("\0"):
            if row:
                about, _, rel = row.partition("\t")
                mode, kind, sha, size = about.split()
                if kind == "blob" and mode != "120000":
                    mark.files[rel] = [sha, int(size), 0o755 if mode == "100755" else 0o644]
        for line in text.decode("utf-8", "replace").split("\n"):
            if line.startswith(_NOTE):
                try:
                    mark.left = {k: v for k, v in json.loads(line[len(_NOTE):]).items() if isinstance(v, list) and len(v) == 3}
                except (ValueError, AttributeError):
                    pass
        return mark

    def contents(self, shas):
        """Yield (sha, bytes or None) for many blobs through one git process."""
        shas = [s for s in shas if _HEX.match(s)]
        if not shas:
            return
        try:
            p = subprocess.Popen(self._args("cat-file", "--batch"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, env=self._env(), **NO_WINDOW)
        except OSError:
            return
        watch = threading.Timer(TIMEOUT, p.kill)
        watch.daemon = True
        watch.start()
        try:
            for sha in shas:
                p.stdin.write(sha.encode() + b"\n")
                p.stdin.flush()
                head = p.stdout.readline().split()
                if len(head) != 3 or not head[2].isdigit():
                    yield sha, None
                    continue
                data = p.stdout.read(int(head[2]))
                p.stdout.read(1)
                yield sha, data if blob_sha(data, len(sha)) == sha else None
        except OSError:
            return
        finally:
            watch.cancel()
            p.kill()
            p.stdin.close()
            p.stdout.close()
            p.wait()


class OldMark:
    """Same shape as undo_store.Snap; files hold git blob names, `left` is None when it was not recorded."""

    def __init__(self, store, head):
        self.store, self.ws, self.moment, self.files, self.left = store, head["ws"], head["luc"], {}, None

    def content(self, name):
        data = dict(self.store.contents([name])).get(name)
        return data

    def same(self, entry, path, size):
        """Is the file at `path` what the entry holds? Old entries may hold CRLF text with plain line feeds."""
        if self.left is not None and size != entry[1]:
            return False
        if size < entry[1] or size > MAX_FILE:
            return False
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return False
        width = len(entry[0])
        return blob_sha(data, width) == entry[0] or (
            self.left is None and b"\0" not in data[:8000] and blob_sha(data.replace(b"\r\n", b"\n"), width) == entry[0])


def blob_sha(data, width=40):
    h = hashlib.sha1(usedforsecurity=False) if width == 40 else hashlib.sha256()
    h.update(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest()


def _force(fn, path, _):
    """git marks its files read-only, which Windows refuses to delete."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        fn(path)
    except OSError:
        pass
