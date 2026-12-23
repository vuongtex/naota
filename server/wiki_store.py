"""Derived index of naota_wiki: one SQLite file per state folder, many brains.

Everything here can be thrown away and rebuilt from the notes.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import sqlite3
import threading
import time
from array import array
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from typing import NamedTuple

import wiki_text as wt

DB_NAME = "wiki_recall.db"
MAX_NOTES = 5000  # contract: a brain this large is indexed in full
MAX_FILE_BYTES = 4 * 1024 * 1024  # under a million characters at 4 UTF-8 bytes each
WIKI_BOOST = 1.3  # origins of all numbers: quyet-dinh.md, thu_con_so.py
PAGE_CREDIT = 0.175  # part of the weight of asked words found elsewhere on the same page
POOL = 999  # passages compared with the question word by word: the most old SQLite binds at once
UNKNOWN_SHARE = 1 / 6  # below this share of the question nothing is an answer
PAGE_SHARE = 4  # one page may hold a quarter of the results
BATCH_CHARS = 1_000_000  # written under one lock
BUSY_SECONDS = 15  # how long to wait for another chat that is writing
WAIT_SECONDS = 20  # contract: nobody waits longer than this for the index
READ_SECONDS = 5  # left for reading it, so that a call stays under 25
ATTEMPTS = 2  # a damaged index is replaced once, then the error is told
ID_BYTES = 6  # of the hash that numbers a passage; the number still fits a JSON double
MAX_ID = 2 ** 63 - 1  # SQLite integers
WIKI, SOURCE = 0, 1

_APP_ID = 0x4E574B32
_SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE brains(id INTEGER PRIMARY KEY, root TEXT UNIQUE NOT NULL);
CREATE TABLE files(id INTEGER PRIMARY KEY, brain INTEGER NOT NULL, disk TEXT NOT NULL,
    path TEXT NOT NULL, kind INTEGER NOT NULL, size INTEGER NOT NULL, mtime INTEGER NOT NULL,
    part INTEGER NOT NULL, UNIQUE(brain, disk));
CREATE TABLE chunks(num INTEGER PRIMARY KEY, id INTEGER UNIQUE NOT NULL, brain INTEGER NOT NULL,
    file INTEGER NOT NULL, seq INTEGER NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL,
    head TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX chunks_file ON chunks(brain, file, seq, id);
CREATE TABLE posts(brain INTEGER NOT NULL, term TEXT NOT NULL, form TEXT NOT NULL,
    part INTEGER NOT NULL, nums BLOB NOT NULL,
    PRIMARY KEY(brain, term, form, part)) WITHOUT ROWID;
CREATE TABLE links(brain INTEGER NOT NULL, file INTEGER NOT NULL, target TEXT NOT NULL,
    raw TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(brain, file, target)) WITHOUT ROWID;
"""
# posts: one row per word and written batch (part), with the packed numbers of its passages.
# Any change to the layout or to how words are cut changes this tag, so a file
# written by another version is recognised and rebuilt.
_SCHEMA_TAG = hashlib.sha256((_SCHEMA + "words-v6").encode()).hexdigest()

_KB_FOLDER = re.compile(r"^(?:\d+\s*[-_.]?\s*)?(wiki|sources)$", re.IGNORECASE)
_NAV_FILES = ("index.md", "log.md")

_locks: dict = {}
_locks_guard = threading.Lock()


def lock_for(key) -> threading.RLock:
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


class Entry(NamedTuple):
    disk: str  # path as the file system spells it, relative to the brain
    path: str  # same in NFC, shown to the AI and used for matching
    kind: int
    size: int
    mtime: int


class Scan(NamedTuple):
    entries: list[Entry]
    left_out: int  # notes over MAX_NOTES
    skipped: int  # too large or with an unusable name


class View(NamedTuple):
    brain: int
    root: str
    brain_dir: str
    left_out: int
    skipped: int


# ---------------------------------------------------------------- database

def db_path(state_dir: str) -> str:
    return os.path.join(state_dir, DB_NAME)


def wipe(state_dir: str) -> None:
    base = db_path(state_dir)
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            os.unlink(base + suffix)
        except FileNotFoundError:
            pass


def _is_ours(conn: sqlite3.Connection) -> bool:
    try:
        if conn.execute("PRAGMA application_id").fetchone()[0] != _APP_ID:
            return False
        row = conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        return bool(row) and row[0] == _SCHEMA_TAG
    except sqlite3.OperationalError as exc:
        if str(exc).startswith("no such"):
            return False
        raise


def _connect(path: str, wait: float) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=wait, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=WAL")  # readers never wait for a writer
        conn.execute("PRAGMA synchronous=NORMAL")
    except BaseException:
        conn.close()
        raise
    return conn


def open_db(state_dir: str, wait: float) -> sqlite3.Connection:
    """Open the index; a missing, foreign or damaged file is replaced by an empty one."""
    os.makedirs(state_dir, exist_ok=True)
    path = db_path(state_dir)
    with lock_for(path):
        for _ in range(ATTEMPTS):
            conn = None
            try:
                conn = _connect(path, wait)
                if _is_ours(conn):
                    return conn
                if conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0:
                    conn.executescript(
                        f"BEGIN IMMEDIATE;{_SCHEMA}PRAGMA application_id={_APP_ID};"
                        f"INSERT INTO meta VALUES('schema','{_SCHEMA_TAG}');COMMIT;"
                    )
                    return conn
            except sqlite3.OperationalError:
                if conn:
                    conn.close()
                raise  # locked, read-only, disk full: not ours to delete
            except sqlite3.DatabaseError:
                pass  # not a database or malformed
            if conn:
                conn.close()
            wipe(state_dir)
    raise sqlite3.OperationalError("cannot rebuild " + DB_NAME)


@contextmanager
def _writing(conn: sqlite3.Connection):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _brain_id(conn: sqlite3.Connection, root: str) -> int:
    row = conn.execute("SELECT id FROM brains WHERE root=?", (root,)).fetchone()
    if row:
        return row[0]
    with _writing(conn):
        # A new brain is rare: use the moment to forget brains whose folder is gone.
        for other, path in conn.execute("SELECT id, root FROM brains").fetchall():
            if not os.path.isdir(path):
                for table in ("posts", "links", "chunks", "files"):
                    conn.execute(f"DELETE FROM {table} WHERE brain=?", (other,))
                conn.execute("DELETE FROM brains WHERE id=?", (other,))
        conn.execute("INSERT OR IGNORE INTO brains(root) VALUES(?)", (root,))
    return conn.execute("SELECT id FROM brains WHERE root=?", (root,)).fetchone()[0]


# ---------------------------------------------------------------- file scan

def inside(path: str, root: str) -> bool:
    real = os.path.normcase(os.path.realpath(path))
    return real == root or real.startswith(root.rstrip(os.sep) + os.sep)


def brain_root(brain_dir: str) -> str:
    return os.path.normcase(os.path.realpath(brain_dir))


def _walk(top: str, rel: str, kind: int, root: str, out: list[Entry]) -> int:
    skipped = 0
    seen: set[str] = set()
    stack = [(top, rel)]
    while stack:
        folder, rel = stack.pop()
        real = os.path.normcase(os.path.realpath(folder))
        if real in seen or not inside(folder, root):
            continue  # a loop, or a shortcut leaving the brain
        seen.add(real)
        try:
            listing = list(os.scandir(folder))
        except OSError:
            continue
        for item in listing:
            if item.name.startswith("."):
                continue
            sub = f"{rel}/{item.name}"
            try:
                if item.is_dir():
                    stack.append((item.path, sub))
                    continue
                if not item.name.lower().endswith(".md") or not item.is_file():
                    continue
                name = wt.nfc(item.name).casefold()
                if kind == WIKI and (name in _NAV_FILES or name.startswith("_")):
                    continue
                if item.is_symlink() and not inside(item.path, root):
                    continue
                stat = item.stat()
                sub.encode("utf-8")  # a name SQLite cannot store loses only itself
            except (OSError, UnicodeError):
                skipped += 1
                continue
            if stat.st_size > MAX_FILE_BYTES:
                skipped += 1
                continue
            out.append(Entry(sub, wt.nfc(sub), kind, stat.st_size, stat.st_mtime_ns))
    return skipped


def scan(brain_dir: str) -> Scan:
    """List the notes of a brain from names and stat only; no file is opened."""
    root = brain_root(brain_dir)
    found: tuple[list[Entry], list[Entry]] = ([], [])
    skipped = 0
    for item in sorted(os.scandir(brain_dir), key=lambda entry: entry.name):
        match = _KB_FOLDER.match(wt.nfc(item.name).strip())
        try:
            if not match or not item.is_dir():
                continue
        except OSError:
            continue
        kind = WIKI if match.group(1).lower() == "wiki" else SOURCE
        skipped += _walk(item.path, item.name, kind, root, found[kind])
    ordered = sorted(found[WIKI], key=lambda e: e.path) + sorted(found[SOURCE], key=lambda e: e.path)
    return Scan(ordered[:MAX_NOTES], max(0, len(ordered) - MAX_NOTES), skipped)


def read_text(path: str) -> str:
    with open(path, "rb") as handle:
        data = handle.read(MAX_FILE_BYTES + 1)
    return data.decode("utf-8-sig", errors="replace")


def brain_file_names(brain_dir: str) -> dict[str, list[str]]:
    """Every visible file of the brain by name, to tell a dead link from a link to
    a note or attachment outside the knowledge base. Names only."""
    names: dict[str, list[str]] = defaultdict(list)
    for folder, dirs, files in os.walk(brain_dir):
        dirs[:] = [name for name in dirs if not name.startswith(".")]
        rel = os.path.relpath(folder, brain_dir).replace(os.sep, "/")
        for name in files:
            if name.startswith("."):
                continue
            full = wt.nfc(name if rel == "." else f"{rel}/{name}").casefold()
            for key in {full, wt.link_key(full)}:
                names[key.rsplit("/", 1)[-1]].append(key)
    return names


# ---------------------------------------------------------------- sync

def _chunk_id(root: str, path: str, chunk: wt.Chunk, kind: int, salt: int) -> int:
    """Stable id: the same passage gets the same number after a rebuild, a changed
    one gets another. The last bit says wiki or source."""
    seed = f"{root}\0{path}\0{chunk.first}\0{chunk.last}\0{salt}\0{chunk.body}"
    digest = hashlib.sha256(seed.encode("utf-8", "replace")).digest()
    return ((int.from_bytes(digest[:ID_BYTES], "big") >> 1) or 1) << 1 | kind


class _Batch:
    """Notes cut into words outside any lock, then written in one short transaction."""

    def __init__(self) -> None:
        self.notes: list = []  # (entry, links, [(id, salt, chunk)])
        self.words: dict = defaultdict(list)  # word -> places of its passages in this batch
        self.passages = 0
        self.chars = 0

    def add(self, root: str, entry: Entry, text: str) -> None:
        note = wt.parse(text)
        named = wt.terms_of(wt.title_of(entry.path))
        twins: Counter = Counter()  # equal pieces of one long line get different salts at once
        head, found, rows = None, set(), []
        for chunk in note.chunks:
            if chunk.head != head:
                head, found = chunk.head, named | wt.terms_of(chunk.head)
            for word in found | wt.terms_of(chunk.body):
                self.words[word].append(self.passages)
            self.passages += 1
            same = (chunk.first, chunk.last, chunk.body)
            rows.append((_chunk_id(root, entry.path, chunk, entry.kind, twins[same]), twins[same], chunk))
            twins[same] += 1
        self.notes.append((entry, note.links, rows))
        self.chars += len(text)

    def write(self, conn, brain: int, root: str) -> None:
        with _writing(conn):
            # Older versions, or the same notes stored by another process.
            _drop_files(conn, brain, [entry.disk for entry, _, _ in self.notes])
            base = conn.execute("SELECT COALESCE(MAX(num), 0) + 1 FROM chunks").fetchone()[0]
            num = base
            for entry, links, rows in self.notes:
                file_id = conn.execute(
                    "INSERT INTO files(brain, disk, path, kind, size, mtime, part) VALUES(?,?,?,?,?,?,?)",
                    (brain, *entry, base),
                ).lastrowid
                for seq, (cid, salt, chunk) in enumerate(rows):
                    while True:
                        try:
                            conn.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?)", (
                                num, cid, brain, file_id, seq, chunk.first, chunk.last, chunk.head, chunk.body))
                            break
                        except sqlite3.IntegrityError:
                            salt += 1  # number taken: never overwrite, hash again
                            cid = _chunk_id(root, entry.path, chunk, entry.kind, salt)
                    num += 1
                conn.executemany(
                    "INSERT INTO links VALUES(?,?,?,?,?)",
                    [(brain, file_id, key, raw, count) for key, (raw, count) in links.items()],
                )
            conn.executemany("INSERT INTO posts VALUES(?,?,?,?,?)", (  # sorted: in the order of the B-tree
                (brain, *word, base, array("I", [base + at for at in places]).tobytes())
                for word, places in sorted(self.words.items())))


def _drop_files(conn: sqlite3.Connection, brain: int, disks: list) -> None:
    """Take notes out of the index. All at once, so a packed row is rewritten once, not once a note."""
    gone: dict = defaultdict(set)  # (word, part) -> passages
    for disk in disks:
        row = conn.execute("SELECT id, path, part FROM files WHERE brain=? AND disk=?", (brain, disk)).fetchone()
        if not row:
            continue
        file_id, path, part = row
        named = wt.terms_of(wt.title_of(path))
        for num, head, body in conn.execute(
                "SELECT num, head, body FROM chunks WHERE brain=? AND file=?", (brain, file_id)):
            for word in named | wt.terms_of(head) | wt.terms_of(body):
                gone[word, part].add(num)
        for table in ("chunks", "links"):
            conn.execute(f"DELETE FROM {table} WHERE brain=? AND file=?", (brain, file_id))
        conn.execute("DELETE FROM files WHERE id=?", (file_id,))
    for (word, part), nums in gone.items():
        key = (brain, *word, part)
        packed = conn.execute("SELECT nums FROM posts WHERE brain=? AND term=? AND form=? AND part=?", key).fetchone()[0]
        left = array("I", [num for num in array("I", packed) if num not in nums])
        conn.execute("DELETE FROM posts WHERE brain=? AND term=? AND form=? AND part=?", key)
        if left:
            conn.execute("INSERT INTO posts VALUES(?,?,?,?,?)", (*key, left.tobytes()))


class Job:
    """One pass that brings the index of a brain in line with its files."""

    def __init__(self) -> None:
        self.over = threading.Event()
        self.done = 0
        self.total = 0  # 0: the notes are still being counted
        self.view = None
        self.error = None


def refresh(conn: sqlite3.Connection, brain_dir: str, job: Job) -> View:
    """Only new and changed files are read. What a batch has written stays, whatever happens next."""
    root = brain_root(brain_dir)
    brain = _brain_id(conn, root)
    found = scan(brain_dir)
    known = {
        disk: stamp for disk, *stamp in conn.execute(
            "SELECT disk, kind, size, mtime FROM files WHERE brain=?", (brain,)
        )
    }
    current = {entry.disk for entry in found.entries}
    changed = [entry for entry in found.entries
               if known.get(entry.disk) != [entry.kind, entry.size, entry.mtime]]
    job.done, job.total = len(found.entries) - len(changed), len(found.entries)
    skipped = found.skipped
    gone = list(known.keys() - current)
    batch = _Batch()
    for entry in changed:
        try:
            batch.add(root, entry, read_text(os.path.join(brain_dir, *entry.disk.split("/"))))
        except OSError:
            skipped += 1  # unreadable now: retried on the next call
            gone.append(entry.disk)
        if batch.chars >= BATCH_CHARS:  # short write locks: other brains are not held up
            batch.write(conn, brain, root)
            job.done += len(batch.notes)
            batch = _Batch()
    if batch.notes:
        batch.write(conn, brain, root)
    if gone:
        with _writing(conn):
            _drop_files(conn, brain, gone)
    return View(brain, root, brain_dir, found.left_out, skipped)


_jobs: dict = {}
_jobs_guard = threading.Lock()


def _work(key, job: Job, state_dir: str, brain_dir: str) -> None:
    try:
        for attempt in range(ATTEMPTS):
            try:
                with closing(open_db(state_dir, BUSY_SECONDS)) as conn:
                    job.view = refresh(conn, brain_dir, job)
                break
            except sqlite3.OperationalError:
                raise  # locked, read-only, disk full
            except sqlite3.DatabaseError:
                if attempt == ATTEMPTS - 1:
                    raise
                wipe(state_dir)  # damaged while in use: rebuild
    except BaseException as exc:
        job.error = exc  # told to whoever waits; the next call starts over from what is written
    finally:
        with _jobs_guard:
            del _jobs[key]
        job.over.set()


def ready(state_dir: str, brain_dir: str, until: float) -> tuple:
    """(View, job) once a pass that began after this call is over, so it saw every edit made
    before it. (None, job) at `until`: the job goes on in its own thread, and other calls join
    it instead of starting again."""
    key = (db_path(os.path.abspath(state_dir)), brain_root(brain_dir))
    seen_edits = False
    while True:
        with _jobs_guard:
            job = _jobs.get(key)
            if job is None:
                job = Job()
                threading.Thread(target=_work, args=(key, job, state_dir, brain_dir), daemon=True).start()
                _jobs[key] = job  # the thread cannot end before this: it needs the guard
                seen_edits = True
        if not job.over.wait(max(0, until - time.monotonic())):
            return None, job  # even if it ends right now: it may have begun before this call
        if seen_edits:
            if job.error:
                raise job.error
            return job.view, job
        seen_edits = True  # that pass was already running; the next one, whoever starts it, is new


def holds(conn: sqlite3.Connection, view: View) -> bool:
    return conn.execute("SELECT 1 FROM brains WHERE id=? AND root=?", (view.brain, view.root)).fetchone() is not None


# ---------------------------------------------------------------- pages and links

class Pages:
    """Name lookup over the notes of one brain."""

    def __init__(self, conn: sqlite3.Connection, brain: int):
        rows = conn.execute(
            "SELECT id, path, kind, disk FROM files WHERE brain=? ORDER BY path, disk", (brain,)
        ).fetchall()
        self.path = {fid: path for fid, path, _, _ in rows}
        self.kind = {fid: kind for fid, _, kind, _ in rows}
        self.disk = {fid: disk for fid, _, _, disk in rows}
        self.key = {fid: wt.link_key(path) for fid, path, _, _ in rows}
        self._by_path = {key: fid for fid, key in self.key.items()}
        self._by_name: dict[str, list[int]] = defaultdict(list)
        for fid, key in self.key.items():
            self._by_name[key.rsplit("/", 1)[-1]].append(fid)

    def __len__(self) -> int:
        return len(self.path)

    def title(self, fid: int) -> str:
        return wt.title_of(self.path[fid])

    def find(self, key: str) -> list[int]:
        """All notes a name or path can mean; a full path means exactly one."""
        if key in self._by_path:
            return [self._by_path[key]]
        ids = self._by_name.get(key.rsplit("/", 1)[-1], [])
        if "/" in key:
            return [fid for fid in ids if self.key[fid].endswith("/" + key)]
        return list(ids)

    def resolve(self, key: str):
        """Where a [[link]] leads: the only match, else the only wiki match, else the first."""
        ids = self.find(key)
        wiki = [fid for fid in ids if self.kind[fid] == WIKI]
        if len(wiki) == 1:
            return wiki[0]
        return ids[0] if ids else None


class Graph:
    def __init__(self, conn: sqlite3.Connection, brain: int, pages: Pages):
        self.out: dict[int, set[int]] = defaultdict(set)
        self.inbound: dict[int, set[int]] = defaultdict(set)
        self.loose: dict[int, list[str]] = defaultdict(list)  # targets not in the knowledge base
        self.missing: dict[str, list] = {}  # key -> [as written, times seen]
        cache: dict[str, object] = {}
        rows = conn.execute(
            "SELECT file, target, raw, n FROM links WHERE brain=? ORDER BY file, target", (brain,)
        )
        for src, target, raw, count in rows:
            if src not in pages.path:
                continue
            if target not in cache:
                cache[target] = pages.resolve(target)
            dst = cache[target]
            if dst is None:
                self.loose[src].append(raw)
                entry = self.missing.setdefault(target, [raw, 0])
                entry[1] += count
            elif dst != src:
                self.out[src].add(dst)
                self.inbound[dst].add(src)

    def link_count(self) -> int:
        return sum(len(targets) for targets in self.out.values())


def exists_in_brain(target: str, names: dict[str, list[str]]) -> bool:
    found = names.get(target.rsplit("/", 1)[-1], ())
    if "/" not in target:
        return bool(found)
    return any(key == target or key.endswith("/" + target) for key in found)


# ---------------------------------------------------------------- search

class Hit(NamedTuple):
    num: int  # inside the index; changes when it is rebuilt
    id: int
    file: int
    seq: int
    first: int
    last: int
    head: str
    body: str


_HIT = ", ".join(Hit._fields)


def _matches(conn: sqlite3.Connection, brain: int, ask: wt.Ask):
    """The word as it was finally understood, the passages that hold it."""
    forms = [row[0] for row in conn.execute(
        "SELECT DISTINCT form FROM posts WHERE brain=? AND term=?", (brain, ask.term))]
    fits = [form for form in forms if ask.fits(form)]
    if ask.exact and ask.form == ask.term and not fits:
        # One word typed without accents in an accented question, found nowhere as typed.
        ask, fits = ask._replace(exact=False), forms
    chunks: list = []
    for form in fits:
        for nums, in conn.execute(
                "SELECT nums FROM posts WHERE brain=? AND term=? AND form=?", (brain, ask.term, form)):
            chunks.extend(array("I", nums))
    return ask, chunks if len(fits) == 1 else list(set(chunks))


def _read_closely(fields: list, asks: list, order: set) -> tuple[list, int]:
    """Neighbouring words of the question that are neighbours in the passage too (at least one
    of them for sure), and how often the passage says any asked word."""
    index = {ask.term: number for number, ask in enumerate(asks)}
    found = set()
    said = 0
    for field in fields:
        last, sure = None, False
        for term, form in field:
            now = index.get(term)
            fits = now is not None and asks[now].fits(form)
            if not fits and now is not None and not asks[now].may_fit(form):
                now = None
            said += now is not None
            if last is not None and now is not None and (sure or fits):
                found.add((last, now))
            last, sure = now, fits
    return sorted(found & order), said


def search(conn: sqlite3.Connection, brain: int, query: str, limit: int, pages: Pages) -> list[Hit]:
    """Best passages first, or none.

    A passage scores the rarity of the asked words it holds, not how often it repeats them;
    asked words standing together count again; words elsewhere on its page count a little.
    """
    asks = wt.asks(query)
    hits = _ranked(conn, brain, query, asks, limit, pages)
    if hits is None:  # nothing spelled like this: ignore accents altogether
        hits = _ranked(conn, brain, query,
                       [ask._replace(exact=False, shy=False, lean=False) for ask in asks], limit, pages)
    return hits or []


def _ranked(conn, brain: int, query: str, asks: list, limit: int, pages: Pages):
    asks = list(asks)
    held: dict[int, int] = {}  # passage -> bit set of asked words
    file_of: dict[int, int] = {}
    id_of: dict[int, int] = {}  # last bit: wiki 0, source 1
    for num, fid, cid in conn.execute("SELECT num, file, id FROM chunks WHERE brain=?", (brain,)):
        file_of[num] = fid
        id_of[num] = cid
    total = len(file_of)
    on_page: dict[int, int] = defaultdict(int)
    weight = []
    telling = False  # some asked word belongs to one page only
    for number, ask in enumerate(asks):
        # A common word has tens of thousands of passages: few steps for each.
        asks[number], chunks = _matches(conn, brain, ask)
        bit = 1 << number
        for cid in chunks:
            held[cid] = held.get(cid, 0) | bit
        files = {file_of.get(cid) for cid in chunks}
        for fid in files:
            on_page[fid] |= bit
        weight.append(math.log(1 + total / max(1, len(chunks))))
        telling = telling or len(files) == 1

    known: dict[int, float] = {0: 0.0}

    def worth(bits: int) -> float:
        if bits not in known:
            known[bits] = sum(w for number, w in enumerate(weight) if bits >> number & 1)
        return known[bits]

    def score(cid: int, pairs=()) -> float:
        bits = held.get(cid, 0)
        near = sum(min(weight[a], weight[b]) for a, b in pairs)
        other = on_page[file_of.get(cid)] & ~bits
        return (worth(bits) + near + PAGE_CREDIT * worth(other)) * (1 if id_of.get(cid, 0) % 2 else WIKI_BOOST)

    asked = wt.spelled(query)
    topic = wt.topic(query)
    named = {}
    for fid in pages.path:
        name = wt.spelled(pages.title(fid))
        near = max(wt.name_nearness(asked, name), wt.name_nearness(topic, name))
        if near >= wt.NAME_NEAR:
            named[fid] = near
    if not held and not named:
        return None
    if not named and not telling and max(map(worth, held.values())) < UNKNOWN_SHARE * sum(
            w for ask, w in zip(asks, weight) if not ask.lean):
        return []

    rough = {cid: score(cid) for cid in held}
    share: Counter = Counter()
    pool = []
    for cid in sorted(rough, key=lambda cid: (-rough[cid], id_of.get(cid, 0))):
        fid = file_of.get(cid)
        # Not among the pages: written by another chat a moment ago.
        if fid in pages.path and share[fid] < POOL // PAGE_SHARE:
            share[fid] += 1
            pool.append(cid)
            if len(pool) == POOL:
                break
    rows = {}
    for row in conn.execute(f"SELECT {_HIT} FROM chunks WHERE num IN ({','.join('?' * len(pool))})", pool):
        rows[row[0]] = Hit(*row)
    for fid in named:
        if not share[fid]:  # a name made of fillers only: its first passage stands for the page
            for hit in chunks_of_file(conn, brain, fid)[:1]:
                rows[hit.num] = hit

    numbers = {ask.term: number for number, ask in enumerate(asks)}
    line = [numbers.get(term) for term, _ in asked]
    order = {pair for pair in zip(line, line[1:]) if None not in pair and pair[0] != pair[1]}
    final = {}
    said = {}
    joined = {}  # passage -> bit set of asked words standing next to each other
    for cid, hit in rows.items():
        pairs, said[cid] = _read_closely(
            wt.chunk_words(pages.title(hit.file), hit.head, hit.body), asks, order)
        final[cid] = score(cid, pairs)
        joined[cid] = 0
        for a, b in pairs:
            joined[cid] |= 1 << a | 1 << b
    # Equal scores: wiki first, then more mentions, then page order.
    ranked = sorted(rows, key=lambda cid: (
        -final[cid], id_of[cid] % 2, -said[cid], pages.path[rows[cid].file], rows[cid].seq))

    lead = []
    for fid in sorted(named, key=lambda fid: (-named[fid], pages.kind[fid], pages.path[fid])):
        lead += [cid for cid in ranked if rows[cid].file == fid][:1]
    rest = [cid for cid in ranked if cid not in lead]
    # A source waits until every wiki passage that holds the same asked words, as closely, is out.
    wiki = [cid for cid in rest if id_of[cid] % 2 == 0]
    placed = set()
    for cid in rest:
        if id_of[cid] % 2:
            for other in wiki:
                if (other not in placed and not held[cid] & ~held[other]
                        and not joined[cid] & ~joined[other]):
                    placed.add(other)
                    lead.append(other)
        if cid not in placed:
            placed.add(cid)
            lead.append(cid)
    return [rows[cid] for cid in _spread(lead, rows, limit)]


def _spread(ranked: list, rows: dict, limit: int) -> list:
    """One passage per section and a capped share per page, so that other pages that also
    match are seen; what was held back only fills empty places."""
    page_cap = max(1, limit // PAGE_SHARE)
    per_page: Counter = Counter()
    sections: set = set()
    chosen: list = []
    spare: list = []
    for rank, cid in enumerate(ranked):
        hit = rows[cid]
        if per_page[hit.file] >= page_cap or (hit.head and (hit.file, hit.head) in sections):
            spare.append((rank, cid))
            continue
        per_page[hit.file] += 1
        sections.add((hit.file, hit.head))
        chosen.append((rank, cid))
        if len(chosen) == limit:
            break
    return [cid for _, cid in sorted(chosen + spare[:limit - len(chosen)])]


def chunk_by_id(conn: sqlite3.Connection, brain: int, cid: int):
    row = conn.execute(
        f"SELECT {_HIT} FROM chunks WHERE id=? AND brain=?",
        (cid, brain),
    ).fetchone()
    return Hit(*row) if row else None


def chunks_of_file(conn: sqlite3.Connection, brain: int, file_id: int) -> list[Hit]:
    rows = conn.execute(
        f"SELECT {_HIT} FROM chunks WHERE brain=? AND file=? ORDER BY seq",
        (brain, file_id),
    )
    return [Hit(*row) for row in rows]
