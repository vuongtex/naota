"""Where checkpoints live: contents in append-only packs, one small file per checkpoint.

There is no shared book: a damaged file costs only itself, and the table of contents
is rebuilt from the packs whenever the server starts.
"""
import hashlib
import json
import os
import secrets
import struct
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

from fs_paths import key, long_path, write_replacing
from undo_scan import MAX_FILES, facts, scan

PACK_SIZE = 64 * 1024 * 1024    # a pack is closed at this size, so clearing out rewrites little at a time
CAP = 1000 * 1024 * 1024        # imposed: clearing out starts here
KEEP = 60                       # checkpoints per chat and folder; at least 30 is imposed
SETTLED = 3_000_000_000         # ns; a file must be this old before its times prove it unchanged
_HEAD = struct.Struct("<4s32sBQ")
_MAGIC = b"NPK1"
_AT_ONCE = 8 * 1024 * 1024     # bytes read ahead by the workers
_LEVELS = 1, 2                  # of compression: for contents, for the list of files
_WORKERS = 16                   # threads reading files


class NoRoom(Exception):
    """`why`: heavy (this folder alone is too much) or full."""

    def __init__(self, why):
        super().__init__(why)
        self.why = why


def short(text, n=32):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:n]


class Snap:
    """A folder at one moment. files: {relative path: [sha256, size, mode, mtime, ctime, inode]}."""

    def __init__(self, ws, left=None):
        self.ws, self.files, self.left, self.pins, self.moment = ws, {}, left, set(), time.time()


class Store:
    def __init__(self, root, private=(), cap=CAP, old=None):
        self.root, self.private, self.cap = root, [root, *private], cap
        self.old = old          # reader of the former git store, or None
        self._lock = threading.RLock()      # short steps only
        self._gc_lock = threading.Lock()
        self._where = None      # digest -> (pack, offset, stored size, packed?)
        self._live = set()      # snapshots in the making or not yet published
        self._fresh = None      # pins published while clearing out runs
        self.busy = set()       # ids being restored

    def _dir(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    # ------------------------------------------------------------ contents

    def _table(self):
        with self._lock:
            if self._where is None:
                self._where = {}
                folder = self._dir("packs")
                for name in os.listdir(folder):
                    path = os.path.join(folder, name)
                    if name.endswith(".pack"):
                        self._where.update(self._read_pack(path))
                    else:       # left by a stop halfway
                        os.unlink(path)
            return self._where

    @staticmethod
    def _read_pack(path):
        out, size = {}, os.path.getsize(path)
        with open(path, "rb") as f:
            at = 0
            while at + _HEAD.size <= size:
                f.seek(at)
                magic, sha, packed, length = _HEAD.unpack(f.read(_HEAD.size))
                if magic != _MAGIC or at + _HEAD.size + length > size:
                    f.seek(at + 1)      # damaged here: look for the next good entry
                    found = f.read().find(_MAGIC)
                    if found < 0:
                        break
                    at += 1 + found
                    continue
                out[sha] = (path, at + _HEAD.size, length, packed)
                at += _HEAD.size + length
        return out

    def content(self, sha):
        """The kept bytes, or None when they are gone or no longer match their digest."""
        digest = bytes.fromhex(sha)
        for _ in range(2):      # clearing out may move the entry between the look-up and the reading
            with self._lock:
                at = self._table().get(digest)
            if not at:
                return None
            try:
                with open(at[0], "rb") as f:
                    f.seek(at[1])
                    data = f.read(at[2])
                data = zlib.decompress(data) if at[3] else data
                if hashlib.sha256(data).digest() == digest:
                    return data
            except (OSError, zlib.error):
                pass
            with self._lock:
                if self._table().get(digest) == at:
                    del self._where[digest]     # so the next checkpoint keeps it again
                    return None
        return None

    def save_again(self, snap, sha, data):
        """Keep `data` once more after its kept copy proved to be damaged."""
        writer = _Writer(self._dir("packs"))
        writer.add_packed(bytes.fromhex(sha), *_pack(data))
        self._take(writer)

    def _take(self, writer):
        """Finish the packs and list them in one step, so clearing out never sees an unlisted one."""
        writer.seal()       # the slow part, before the lock
        with self._lock:
            self._table()
            for path in writer.close():
                self._where.update(self._read_pack(path))

    # ------------------------------------------------------------ snapshots

    def snapshot(self, ws, keep=True, force=(), stop=lambda: False, max_files=MAX_FILES, admit=None):
        """Read the folder as it is now. With `keep` the contents go into the store.

        `admit(total bytes, bytes to add)` may raise to refuse before anything is copied.
        """
        snap = Snap(ws)
        begun = time.time_ns()
        seen = scan(ws, self.private, max_files, stop, force)
        snap.left = seen.left
        known, table = self._remembered(ws), self._table() if keep else {}
        fresh, need = [], 0
        with self._lock:
            if keep:
                self._live.add(snap)
            for rel, fact in seen.files.items():
                old = known.get(rel)
                sha = old[4] if old and tuple(old[:4]) == fact[:4] else None
                if sha and (not keep or bytes.fromhex(sha) in table):
                    snap.files[rel] = [sha, fact[0], fact[4], *fact[1:4]]
                    snap.pins.add(bytes.fromhex(sha))
                else:
                    fresh.append(rel)
                    need += fact[0]
        try:
            if admit:
                admit(seen.weight, need)
            self._read_files(snap, {rel: seen.files[rel] for rel in fresh}, keep, stop)
            if keep and any(bytes.fromhex(f[0]) not in table for f in snap.files.values()):
                raise OSError("contents missing")       # cleared out in between; the caller reports it
        except BaseException:
            self.release(snap)
            raise
        self._remember(ws, snap, begun)
        return snap

    def _read_files(self, snap, wanted, keep, stop):
        rels = list(wanted)
        writer = _Writer(self._dir("packs")) if keep else None

        def one(rel):
            if stop():
                raise InterruptedError
            path = long_path(os.path.join(snap.ws, rel))
            try:
                with open(path, "rb") as f:
                    data = f.read()
                    st = os.fstat(f.fileno())
            except OSError:
                return rel, None, None
            digest = hashlib.sha256(data).digest()
            # Asked by handle, Windows may give another creation time than by name; the scan's one is compared later.
            fact = wanted[rel] if (st.st_size, st.st_mtime_ns) == wanted[rel][:2] else facts(st)
            snap.files[rel] = [digest.hex(), len(data), fact[4], *fact[1:4]]
            if keep:
                with self._lock:
                    snap.pins.add(digest)
                    have = digest in self._table()
                return rel, digest, None if have else _pack(data)
            return rel, digest, None

        try:
            with ThreadPoolExecutor(_WORKERS) as pool:
                i = 0
                while i < len(rels):
                    batch, size = [], 0
                    while i < len(rels) and size < _AT_ONCE:
                        batch.append(rels[i])
                        size += wanted[rels[i]][0]
                        i += 1
                    for rel, digest, data in pool.map(one, batch):
                        if digest is None:
                            snap.left[rel] = ["locked", 0, 0]
                        elif data:
                            writer.add_packed(digest, *data)
            if writer:
                self._take(writer)
        except BaseException:
            if writer:
                writer.abandon()
            raise

    def _memory(self, ws):
        return os.path.join(self._dir("seen"), short(key(ws), 16))

    def _remembered(self, ws):
        try:
            with open(self._memory(ws), "rb") as f:
                got = json.loads(zlib.decompress(f.read()))
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError, zlib.error):
            return {}

    def _remember(self, ws, snap, begun):
        """Digests to trust next time. A file changed moments ago may change again within the same tick."""
        rows = {rel: [f[1], f[3], f[4], f[5], f[0]] for rel, f in snap.files.items() if f[3] < begun - SETTLED}
        try:
            write_replacing(self._memory(ws), zlib.compress(json.dumps(rows).encode("utf-8", "surrogatepass"), _LEVELS[0]))
        except OSError:
            pass

    def release(self, snap):
        with self._lock:
            self._live.discard(snap)
            if self._fresh is not None:
                self._fresh.append(snap.pins)

    # ------------------------------------------------------------ checkpoints

    def publish(self, snap, sid, number, reason):
        """Write the checkpoint file; from now on it is in the list."""
        head = {"id": time.strftime("%Y%m%d-%H%M%S-", time.localtime(snap.moment)) + secrets.token_hex(3), "sid": sid,
                "ws": snap.ws, "luc": snap.moment, "luot": number, "ly_do": reason}
        body = json.dumps({"files": {r: f[:3] for r, f in snap.files.items()}, "left": snap.left})
        data = json.dumps(head).encode() + b"\n" + zlib.compress(body.encode("utf-8", "surrogatepass"), _LEVELS[1])
        write_replacing(os.path.join(self._dir("marks", short(sid)), head["id"] + ".mark"), data)
        self.release(snap)
        return head

    def marks(self, sid=None):
        """Heads of the checkpoints of one chat, or of all, oldest first."""
        out, base = [], self._dir("marks")
        for folder in [short(sid)] if sid is not None else os.listdir(base):
            try:
                names = os.listdir(os.path.join(base, folder))
            except OSError:
                continue
            for name in names:
                path = os.path.join(base, folder, name)
                if not name.endswith(".mark"):
                    continue
                try:
                    with open(path, "rb") as f:
                        head = json.loads(f.readline())
                    if sid is None or head["sid"] == sid:
                        out.append({**head, "path": path})
                except (OSError, ValueError, KeyError, TypeError):
                    continue        # one damaged checkpoint does not hide the others
        return sorted(out, key=lambda m: (m["luc"], m["id"]))

    @staticmethod
    def open_mark(head):
        """The Snap a head stands for (files hold sha256, size and mode)."""
        with open(head["path"], "rb") as f:
            f.readline()
            body = json.loads(zlib.decompress(f.read()))
        snap = Snap(head["ws"], body["left"])
        snap.files, snap.moment = body["files"], head["luc"]
        return snap

    def drop(self, heads):
        for h in heads:
            try:
                os.unlink(h["path"])
                os.rmdir(os.path.dirname(h["path"]))
            except OSError:
                pass

    # ------------------------------------------------------------ room

    def size(self):
        return weigh(self._dir("packs")) + weigh(self._dir("marks")) + (self.old.size() if self.old else 0)

    def everything(self):
        """All checkpoints, former and new, oldest first."""
        return sorted((self.old.all_marks() if self.old else []) + self.marks(), key=lambda m: m["luc"])

    def discard(self, heads):
        self.drop([h for h in heads if "path" in h])
        former = [h for h in heads if "path" not in h]
        if former:
            self.old.drop(former)

    def make_room(self, need):
        """Drop the oldest checkpoints until `need` more bytes fit. False when that cannot be done."""
        step = 1        # doubled each round: few rounds, and never over twice as many dropped as had to go
        while self.size() + need > self.cap:
            self.clear_out()
            if self.size() + need <= self.cap:
                break
            heads = [h for h in self.everything() if h["id"] not in self.busy]
            if not heads:
                return False
            self.discard(heads[:step])
            step *= 2
        return True

    def clear_out(self):
        """Give back the space of contents no checkpoint needs. Snapshots in the making keep theirs."""
        with self._gc_lock:
            with self._lock:
                self._table()
                self._fresh = []
            try:
                needed = set()
                for head in self.marks():
                    try:
                        needed.update(bytes.fromhex(f[0]) for f in self.open_mark(head).files.values())
                    except (OSError, ValueError, KeyError, zlib.error):
                        continue
                folder = self._dir("packs")
                for name in os.listdir(folder):
                    if name.endswith(".pack"):
                        self._shrink(os.path.join(folder, name), needed)
            finally:
                with self._lock:
                    self._fresh = None
            if self.old:
                self.old.clear_out()

    def _shrink(self, path, needed):
        with self._lock:
            wanted = needed.union(*self._fresh, *(s.pins for s in self._live))
            mine = {d: at for d, at in self._where.items() if at[0] == path}
            live = {d: at for d, at in mine.items() if d in wanted}
            size = os.path.getsize(path)
            if live and sum(at[2] for at in live.values()) * 2 > size:
                return
            writer = None
            if live:
                writer = _Writer(os.path.dirname(path))
                with open(path, "rb") as f:
                    for d, at in live.items():
                        f.seek(at[1])
                        writer.add_packed(d, at[3], f.read(at[2]))
            for d in mine:
                del self._where[d]
            if writer:
                self._take(writer)
            try:
                os.unlink(path)
            except OSError:
                pass        # being read right now; the next round gets it


def _pack(data):
    small = zlib.compress(data, _LEVELS[0])
    return (1, small) if len(small) < len(data) else (0, data)


def weigh(folder):
    total = 0
    for at, _, names in os.walk(folder):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(at, name))
            except OSError:
                pass
    return total


class _Writer:
    """Collects contents into new packs; nothing counts until close()."""

    def __init__(self, folder):
        self.folder, self.done, self.f, self.have = folder, [], None, set()


    def add_packed(self, digest, packed, data):
        if digest in self.have:
            return
        if self.f is None:
            self.path = os.path.join(self.folder, "%d-%s" % (time.time(), secrets.token_hex(6)))
            self.f = open(self.path + ".part", "wb")
        self.f.write(_HEAD.pack(_MAGIC, digest, packed, len(data)))
        self.f.write(data)
        self.have.add(digest)
        if self.f.tell() > PACK_SIZE:
            self._finish()

    def _finish(self):
        self.f.flush()
        os.fsync(self.f.fileno())
        self.f.close()
        self.f = None
        self.done.append(self.path)

    def seal(self):
        if self.f:
            self._finish()

    def close(self):
        for path in self.done:
            os.replace(path + ".part", path + ".pack")
        return [path + ".pack" for path in self.done]

    def abandon(self):
        if self.f:
            self.f.close()
            self.done.append(self.path)
        for path in self.done:
            try:
                os.unlink(path + ".part")
            except OSError:
                pass
