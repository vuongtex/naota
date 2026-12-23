"""What each chat has read and edited. Memory only: forgetting costs a second read, never a wrong write."""
import hashlib
import threading
from collections import OrderedDict

from fs_paths import key
from text_edit import replace_text

MAX_PAIRS = 20_000      # (chat, file) pairs; at least 10,000 is imposed
MAX_EDITS = 1_000       # remembered edits, all chats together
_BLOCK_CAP = 5_000      # characters of result kept per edit; larger ones are known by the file's digest only
_BLOCKS = 400          # places kept per edit


def digest(data):
    return hashlib.sha256(data).hexdigest()


class _Lru(OrderedDict):
    def __init__(self, cap):
        super().__init__()
        self.cap = cap

    def put(self, k, v):
        self[k] = v
        self.move_to_end(k)
        while len(self) > self.cap:
            self.popitem(last=False)


class Ledger:
    def __init__(self):
        self._lock = threading.Lock()
        self._read = _Lru(MAX_PAIRS)    # (chat, file) -> (digest, lines read without a gap, lines in all)
        self._fails = _Lru(MAX_PAIRS)
        self._edits = _Lru(MAX_EDITS)

    # -- reading

    def saw(self, chat, path, sign, first, last, total):
        """Lines first..last (from 1) of content `sign` were shown."""
        with self._lock:
            old = self._read.get((chat, key(path)))
            upto = old[1] if old and old[0] == sign else 0
            if first <= upto + 1:
                upto = max(upto, last)
            self._read.put((chat, key(path)), (sign, upto, total))

    def wrote(self, chat, path, data):
        with self._lock:
            self._read.put((chat, key(path)), (digest(data), 1, 1))

    def knows(self, chat, path, data):
        """('' when all of it was read, else never, part or changed; the first unread line; lines in all)."""
        with self._lock:
            old = self._read.get((chat, key(path)))
        if not old:
            return "never", 1, 0
        if old[0] != digest(data):
            return "changed", 1, 0
        return ("" if old[1] >= old[2] else "part"), old[1] + 1, old[2]

    # -- failed edits in a row

    def failed(self, chat, path):
        with self._lock:
            n = self._fails.get((chat, key(path)), 0) + 1
            self._fails.put((chat, key(path)), n)
            return n

    def worked(self, chat, path):
        with self._lock:
            self._fails.pop((chat, key(path)), None)

    # -- edits already made

    @staticmethod
    def _edit_key(chat, path, old, new, every):
        return chat, key(path), digest(("%d:%s%s%d" % (len(old), old, new, every)).encode("utf-8", "replace"))

    def edited(self, chat, path, old, new, every, res):
        """Remember an edit with the lines it produced."""
        blocks = None
        if len(res.cuts) == res.count <= _BLOCKS:
            blocks, text, moved = [], _plain(res.text), 0
            for a, b, s in res.cuts:
                lo = text.rfind("\n", 0, a + moved) + 1
                hi = _line_end(text, a + moved + len(s) - (s[-1:] == "\n"))
                if not s.strip():       # a deletion is only recognised by its neighbours
                    lo = text.rfind("\n", 0, max(0, lo - 1)) + 1
                    hi = _line_end(text, hi + 1)
                blocks.append(text[lo:hi])
                moved += len(s) - (b - a)
            if sum(map(len, blocks)) > _BLOCK_CAP:
                blocks = None
        with self._lock:
            self._edits.put(self._edit_key(chat, path, old, new, every), (digest(res.text.encode("utf-8", "replace")), blocks))

    def already(self, chat, path, old, new, every, text):
        """Is this very edit, made by this chat, still in place with nothing new to change?"""
        with self._lock:
            known = self._edits.get(self._edit_key(chat, path, old, new, every))
        if not known:
            return False
        if known[0] == digest(text.encode("utf-8", "replace")):
            return True
        if known[1] is None:
            return False
        flat, zones = _plain(text), []
        for block in set(known[1]):
            found, pos = [], flat.find(block)
            while pos >= 0:
                if (pos == 0 or flat[pos - 1] == "\n") and _line_end(flat, pos + len(block)) == pos + len(block):
                    found.append((pos, pos + len(block)))
                pos = flat.find(block, pos + max(1, len(block)))
            if len(found) < known[1].count(block):
                return False
            zones += found
        res = replace_text(text, old, new, every, path)
        left = [(a, b) for a, b, _ in res.cuts] if res.ok or res.why == "nothing" else res.places
        return all(any(lo <= a and b <= hi + 1 for lo, hi in zones) for a, b in left)


def _plain(text):
    return text.lstrip("\ufeff").replace("\r\n", "\n")


def _line_end(text, pos):
    if pos >= len(text):
        return len(text)
    end = text.find("\n", pos)
    return len(text) if end < 0 else end
