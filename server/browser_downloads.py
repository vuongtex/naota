"""Files the owner downloads in the Browse page: keep, list, delete, clean up.

They live in <attachments>/browser/<day>/<name> inside the brain. There is no
ledger: the disk is the truth, because the owner may add, rename or delete
files by hand at any time. Everything here does disk work, so call it from a
worker thread.
"""
from __future__ import annotations

import errno
import itertools
import os
import posixpath
import re
import secrets
import shutil
import stat
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any, Callable, Iterable, Iterator

ATTACHMENTS = re.compile(r"(?:\d+[\s._-]*)?attachments", re.IGNORECASE)
AREA = "browser"
JUNK = {".ds_store", "thumbs.db", "desktop.ini"}
PART = re.compile(r"\.naota-[0-9a-f]+\.part")
PART_FRESH_SECONDS = 86400  # older leftovers of a crash are listed like any file

SKIP_DIRS = {"node_modules", "__pycache__"}
SKIP_PATHS = {"inbox", "memory/conversations", "naota/loop-log", "naota/learn-log"}

# A scan may only give up once it has read this much AND run out of time.
FLOOR_NOTES = 5000
FLOOR_BYTES = 50 * 1024 * 1024
SCAN_SECONDS = 20.0
READERS = 8

NUMBER_ROOM = 8  # " (99999)"
NAME_BYTES = 255 - NUMBER_ROOM
NAME_KEEP = 150  # never cut below this, even in a very deep folder
WINDOWS_PATH = 259
EXTENSION = re.compile(r"(?:\.tar)?\.[^.\s]{1,18}$")  # up to .searchconnector-ms
FORBIDDEN = re.compile('[<>:"|?*\x00-\x1f\x7f-\x9f\ud800-\udfff\u200e\u200f\u202a-\u202e\u2066-\u2069]')
RESERVED = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9\u00b9\u00b2\u00b3])\s*(?:\.|$)", re.IGNORECASE)
ESCAPED = re.compile("(?:%[0-9a-f]{2})+")
ODD_SPACES = re.compile("[\u00a0\u2000-\u200a\u202f\u205f\u3000]")


class DownloadError(Exception):
    """Something the owner can be told; `code` is stable, `detail` is for the log."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code


# --- small path helpers ------------------------------------------------------

def _fs(path: str) -> str:
    """Windows refuses long paths unless they carry this prefix."""
    if os.name == "nt" and len(path) > 240 and not path.startswith("\\\\"):
        return "\\\\?\\" + os.path.abspath(path)
    return path


def _is_link(info: os.stat_result) -> bool:
    """Symbolic links and Windows junctions, but not cloud placeholders."""
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in (0xA000000C, 0xA0000003)


def _inside(child: str, parent: str) -> bool:
    child, parent = os.path.normcase(child), os.path.normcase(parent)
    return child == parent or child.startswith(parent.rstrip(os.sep) + os.sep)


def _attachment_dirs(brain: str) -> list[str]:
    """Names, the one to store into first."""
    try:
        with os.scandir(brain) as entries:
            names = [e.name for e in entries if ATTACHMENTS.fullmatch(e.name) and e.is_dir()]
    except OSError:
        return []
    return sorted(names, key=lambda n: (n != "attachments", n.lower() != "attachments", n.lower(), n))


def _areas(brain: str) -> list[tuple[str, str, str]]:
    """(relative, absolute, real) of each `browser` that truly is inside the brain."""
    root, found, seen = os.path.realpath(brain), [], set()
    for name in _attachment_dirs(brain):
        path = os.path.join(brain, name, AREA)
        real = os.path.realpath(path)
        if _inside(real, root) and real != root and os.path.normcase(real) not in seen:
            seen.add(os.path.normcase(real))
            found.append((f"{name}/{AREA}", path, real))
    return found


def _store_area(brain: str) -> str:
    """Where a new file goes, relative to the brain."""
    for relative, _path, _real in _areas(brain):
        return relative
    # `attachments` may exist but lead outside the brain: use a numbered one.
    name, number = "attachments", 0
    while os.path.lexists(os.path.join(brain, name)):
        number += 1
        name = f"{number} - attachments"
    return f"{name}/{AREA}"


# --- names -------------------------------------------------------------------

def clean_name(raw: Any, units: int = NAME_BYTES) -> str:
    """A file name every system accepts, from whatever the web page suggested."""
    text = unicodedata.normalize("NFC", raw if isinstance(raw, str) else "")
    parts = [p.strip() for p in text.replace("\\", "/").split("/")]
    name = next((p for p in reversed(parts) if p.strip(". ")), "")
    name = FORBIDDEN.sub("_", name).lstrip(". ").rstrip(". ")
    if not name.strip("_ "):
        name = "download"
    if RESERVED.match(name):
        name = "_" + name
    match = EXTENSION.search(name)
    ending = match.group() if match else ""
    stem = name[: len(name) - len(ending)][:NAME_BYTES]
    if _fits(stem + ending, units) and stem + ending == name:
        return name
    while stem and not _fits(stem + ending, units):
        stem = stem[:-1]
    return (stem.rstrip(". ") or "download") + ending


def _fits(name: str, units: int) -> bool:
    """Linux counts bytes, Windows and macOS count UTF-16 units."""
    return len(name.encode("utf-8")) <= NAME_BYTES and len(name.encode("utf-16-le")) // 2 <= units


def _numbered(name: str, number: int) -> str:
    if not number:
        return name
    match = EXTENSION.search(name)
    cut = match.start() if match and match.start() else len(name)
    return f"{name[:cut]} ({number}){name[cut:]}"


def _reading(text: str) -> str:
    """The form in which two spellings of one visible name are equal."""
    if text.isascii():
        return text.lower()
    text = unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())
    return ODD_SPACES.sub(" ", text)


# --- the store ---------------------------------------------------------------

class Downloads:
    """`today` answers which day it is for the owner."""

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def store(self, temp: str, name: str, brain: str) -> tuple[str, str, int]:
        """Move a finished download in. Returns (path in the brain, name, bytes)."""
        area = f"{_store_area(brain)}/{self._today():%Y-%m-%d}"
        folder = os.path.join(brain, *area.split("/"))
        units = NAME_BYTES
        if os.name == "nt":  # keep the whole path openable by other programs
            units = max(NAME_KEEP, min(units, WINDOWS_PATH - len(os.path.abspath(folder)) - NUMBER_ROOM - 1))
        name = clean_name(name, units)
        try:
            if not os.path.isfile(_fs(temp)):
                raise DownloadError("missing_file", os.strerror(errno.ENOENT))
            final = self._reserve(folder, name)
            try:
                size = self._fill(temp, final)
            except BaseException:
                _forget(final)
                raise
        except OSError as error:
            raise DownloadError("cannot_store", error.strerror or type(error).__name__) from error
        kept = os.path.basename(final)
        return f"{area}/{kept}", kept, size

    @staticmethod
    def _reserve(folder: str, name: str) -> str:
        """Create an empty file nobody else has, so two equal names cannot collide."""
        number = misses = 0
        while True:
            path = os.path.join(folder, _numbered(name, number))
            os.makedirs(_fs(folder), exist_ok=True)
            try:
                os.close(os.open(_fs(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                return path
            except FileExistsError:
                number += 1
            except FileNotFoundError:
                misses += 1  # the empty day folder was tidied away just now
                if misses > 9:
                    raise
            except PermissionError:
                # Windows answers this, not "exists", when a folder has the name.
                if not os.path.isdir(_fs(path)):
                    raise
                number += 1

    @staticmethod
    def _fill(temp: str, final: str) -> int:
        try:
            _replace(temp, final)
        except OSError:
            # Another disk, or the temp file is held open: copy, then swap in whole.
            part = os.path.join(os.path.dirname(final), f".naota-{secrets.token_hex(6)}.part")
            try:
                shutil.copyfile(_fs(temp), _fs(part))
                _replace(part, final)
            except BaseException:
                _forget(part)
                raise
            _forget(temp)
        try:
            os.utime(_fs(final))
        except OSError:
            pass  # only the shown time is at stake
        return os.stat(_fs(final)).st_size

    def spared(self, brain: str) -> list[str]:
        """Absolute folders, ending in a separator, that the temp-file sweeper must skip."""
        found = []
        for base in dict.fromkeys((os.path.abspath(brain), os.path.realpath(brain))):
            for name in _attachment_dirs(base):
                found.append(os.path.join(base, name, AREA) + os.sep)
        return found

    def listing(self, brain: str, attached: Iterable[str] = ()) -> dict[str, Any]:
        files = list(_walk(brain))
        used, complete = _in_use(brain, files, attached)
        files.sort(key=lambda f: (-f["mtime"], f["path"]))
        for item in files:
            item["in_use"] = item["path"] in used
        return {
            "files": [{k: f[k] for k in ("path", "name", "size", "mtime", "in_use")} for f in files],
            "total_bytes": sum(f["size"] for f in files),
            "scan_complete": complete,
            "folder": _store_area(brain),
        }

    def delete(self, brain: str, paths: Iterable[Any]) -> dict[str, Any]:
        """Delete exactly these. A file that is already gone is neither deleted nor refused."""
        deleted, refused, freed = [], [], 0
        for raw in dict.fromkeys(p if isinstance(p, str) else str(p) for p in paths):
            path = raw.replace("\\", "/")
            try:
                size = _delete_one(brain, path)
            except (OSError, ValueError):
                refused.append(raw)
                continue
            if size is not None:
                deleted.append(path)
                freed += size
        return {"deleted": deleted, "freed_bytes": freed, "refused": refused}

    def cleanup(self, brain: str, days: float, attached: Iterable[str] = (), *,
                dry_run: bool = True, only: Iterable[Any] | None = None) -> dict[str, Any]:
        """Files older than `days` (0: all) that nothing uses. `only` can narrow, never add."""
        limit = time.time() - days * 86400 if days else float("inf")
        old = [f for f in _walk(brain) if f["mtime"] < limit]
        if only is not None:
            wanted = {_same_path(p) for p in only if isinstance(p, str)}
            old = [f for f in old if _same_path(f["path"]) in wanted]
        used, complete = _in_use(brain, old, attached)
        old.sort(key=lambda f: (-f["mtime"], f["path"]))
        chosen = [{k: f[k] for k in ("path", "name", "size")} for f in old if f["path"] not in used]
        result = {"files": chosen, "freed_bytes": sum(f["size"] for f in chosen),
                  "kept_in_use": len(used), "scan_complete": complete}
        if not dry_run:
            done = self.delete(brain, [f["path"] for f in chosen])
            gone = set(done["deleted"])
            result.update(files=[f for f in chosen if f["path"] in gone],
                          deleted=len(gone), freed_bytes=done["freed_bytes"])
        return result

    def clean_old(self, brain: str, days: float, attached: Iterable[str] = ()) -> tuple[int, int]:
        """The daily chore. Zero days means the owner has not allowed it."""
        if not days or days < 0:
            return 0, 0
        done = self.cleanup(brain, days, attached, dry_run=False)
        return done["deleted"], done["freed_bytes"]


def _same_path(path: str) -> str:
    return unicodedata.normalize("NFC", path.replace("\\", "/"))


def _replace(source: str, target: str) -> None:
    """On Windows a virus scanner may hold a new file for a moment."""
    for pause in (0.05, 0.2, 0.5):
        try:
            return os.replace(_fs(source), _fs(target))
        except PermissionError:
            if os.name != "nt":
                raise
            time.sleep(pause)
    os.replace(_fs(source), _fs(target))


def _forget(path: str) -> None:
    try:
        os.unlink(_fs(path))
    except OSError:
        pass


def _walk(brain: str) -> Iterator[dict[str, Any]]:
    """Every ordinary file under each `browser`, never following a link."""
    fresh = time.time() - PART_FRESH_SECONDS
    waiting = list(_areas(brain))
    while waiting:
        relative, folder, real = waiting.pop()
        try:
            with os.scandir(_fs(folder)) as entries:
                entries = list(entries)
        except OSError:
            continue
        for entry in entries:
            try:
                info = os.lstat(entry.path) if os.name != "nt" else entry.stat(follow_symlinks=False)
            except OSError:
                continue
            path = f"{relative}/{entry.name}"
            if _is_link(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                waiting.append((path, os.path.join(folder, entry.name), os.path.join(real, entry.name)))
            elif stat.S_ISREG(info.st_mode) and entry.name.lower() not in JUNK:
                if not (PART.fullmatch(entry.name) and info.st_mtime > fresh):
                    yield {"path": path, "name": entry.name, "size": info.st_size, "mtime": info.st_mtime,
                           "full": os.path.join(folder, entry.name), "real": os.path.join(real, entry.name)}


def _delete_one(brain: str, path: str) -> int | None:
    """Bytes freed, None when already gone. Raises when it is not ours to delete."""
    parts = path.split("/")
    if (len(parts) < 3 or not ATTACHMENTS.fullmatch(parts[0]) or parts[1] != AREA or "\0" in path
            or any(p in ("", ".", "..") for p in parts) or (os.name == "nt" and ":" in path)):
        raise ValueError("outside")
    area = os.path.join(brain, parts[0], parts[1])
    root, real_area = os.path.realpath(brain), os.path.realpath(area)
    if not _inside(real_area, root) or real_area == root:
        raise ValueError("outside")
    current = area
    try:
        for part in parts[2:]:
            current = os.path.join(current, part)
            info = os.lstat(_fs(current))
            if _is_link(info):
                raise ValueError("link")
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a file")
        if not _inside(os.path.realpath(os.path.dirname(current)), real_area):
            raise ValueError("outside")
        os.unlink(_fs(current))
    except (FileNotFoundError, NotADirectoryError):
        return None
    _prune(os.path.dirname(current), area)
    return info.st_size


def _prune(folder: str, area: str) -> None:
    """Remove day folders left empty; system droppings do not count as content."""
    while folder != area:
        try:
            names = os.listdir(_fs(folder))
            if any(n.lower() not in JUNK for n in names):
                return
            for name in names:
                os.unlink(_fs(os.path.join(folder, name)))
            os.rmdir(_fs(folder))
        except OSError:
            return
        folder = os.path.dirname(folder)


# --- which files are in use --------------------------------------------------

def _path_key(path: str) -> str:
    return posixpath.normpath(_reading(path.replace("\\", "/")))


def _in_use(brain: str, files: list[dict[str, Any]], attached: Iterable[str]) -> tuple[set[str], bool]:
    """Paths of the files something still points at; when in doubt a file is in use."""
    attached = list(attached)
    used: set[str] = set()
    if not files:
        return used, True
    held = {_path_key(str(p)) for p in attached if p}
    if held:  # the app may name a file through a linked folder
        known = {_reading(f["name"]) for f in files}
        held |= {_path_key(os.path.realpath(str(p))) for p in attached if p and posixpath.basename(_path_key(str(p))) in known}
    names: dict[str, list[str]] = {}
    for item in files:
        steps = len(item["path"].split("/")) - 1  # the file, its folders, up to `browser`
        for full in {item["full"], item["real"]} if held else ():
            key = _path_key(full)
            for _ in range(steps):
                if key in held:
                    used.add(item["path"])
                key = posixpath.dirname(key)
        names.setdefault(_reading(item["name"]), []).append(item["path"])
    open_names = {n: p for n, p in names.items() if any(x not in used for x in p)}
    mentioned, complete = _mentioned(brain, set(open_names))
    if not complete:
        return {f["path"] for f in files}, False
    for name in mentioned:
        used.update(open_names[name])
    return used, True


def _mentioned(brain: str, names: set[str]) -> tuple[set[str], bool]:
    """Names some note mentions, and whether every note could be read."""
    found: set[str] = set()
    if not names:
        return found, True
    finder = _NameFinder(names)
    started, notes, volume = time.monotonic(), 0, 0
    paths = _notes(brain)
    # Opening is the slow part (virus scanners, cold disks), so do a few at a time.
    with ThreadPoolExecutor(READERS) as readers:
        while batch := list(itertools.islice(paths, READERS * 8)):
            for data in readers.map(_read_note, batch):
                if data is None:
                    return found, False
                notes, volume = notes + 1, volume + len(data)
                finder.search(_decode(data), found)
            over_time = time.monotonic() - started > SCAN_SECONDS
            if over_time and (notes >= FLOOR_NOTES or volume >= FLOOR_BYTES):
                return found, next(paths, "") == ""
    return found, True


def _read_note(path: str | None) -> bytes | None:
    """The note's bytes; empty when it is gone, None when it cannot be read."""
    if path is None:
        return None
    try:
        with open(_fs(path), "rb") as handle:
            # One note beyond the whole promised volume would only eat memory.
            return None if os.fstat(handle.fileno()).st_size > FLOOR_BYTES else handle.read()
    except FileNotFoundError:
        return b""
    except OSError:
        return None


def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8", "replace")


def _notes(brain: str) -> Iterator[str | None]:
    """Paths of the notes that count; None for a folder that cannot be read."""
    waiting, seen = [("", brain)], set()
    while waiting:
        relative, folder = waiting.pop()
        real = os.path.normcase(os.path.realpath(folder))
        if real in seen:
            continue
        seen.add(real)
        try:
            with os.scandir(_fs(folder)) as entries:
                entries = list(entries)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            yield None
            continue
        for entry in entries:
            name = entry.name.lower()
            inner = f"{relative}/{name}" if relative else name
            try:
                is_folder = entry.is_dir()
            except OSError:
                is_folder = False
            if is_folder:
                own = not relative and ATTACHMENTS.fullmatch(name)
                if not (name.startswith(".") or name in SKIP_DIRS or inner in SKIP_PATHS or own):
                    waiting.append((inner, os.path.join(folder, entry.name)))
            elif name.endswith(".md"):
                yield os.path.join(folder, entry.name)


class _NameFinder:
    """Finds thousands of names in a text by looking only where one could end."""

    TAIL = 5  # few distinct endings cover thousands of names; see thu_con_so.py

    def __init__(self, names: set[str]) -> None:
        self._names: dict[str, str] = {}
        for name in names:
            self._names[name] = name
            if name.endswith(".md"):  # a downloaded note is linked without its ending
                self._names.update({name[:-3] + mark: name for mark in ("]]", "|", "#")})
        self._lengths: dict[str, set[int]] = {}
        for text in self._names:
            self._lengths.setdefault(text[-self.TAIL:], set()).add(len(text))
        by_first: dict[str, list[str]] = {}
        for tail in self._lengths:
            by_first.setdefault(tail[0], []).append(re.escape(tail[1:]))
        self._pattern = re.compile("|".join(f"{re.escape(c)}(?:{'|'.join(r)})" for c, r in by_first.items()))
        self._sizes = sorted({len(t) for t in self._lengths})

    def search(self, text: str, found: set[str]) -> None:
        text = _reading(text)
        self._scan(text, found)
        plain = text
        if "%" in plain:
            plain = _reading(ESCAPED.sub(lambda m: bytes.fromhex(m[0].replace("%", "")).decode("utf-8", "replace"), plain))
        plain = plain.replace("\\", "").replace("&amp;", "&")
        if plain != text:
            self._scan(plain, found)

    @staticmethod
    def _glued(text: str, start: int) -> bool:
        """`data.csv` does not mention `a.csv`; scripts written without spaces are let through."""
        around = text[max(0, start - 1):start + 1]
        return len(around) == 2 and all(c.isalnum() and c < "\u2000" for c in around)

    def _scan(self, text: str, found: set[str]) -> None:
        match = self._pattern.search(text)
        while match:
            start = match.start()
            for size in self._sizes:
                for length in self._lengths.get(text[start:start + size], ()):
                    end = start + size
                    if end >= length:
                        name = self._names.get(text[end - length:end])
                        if name and not self._glued(text, end - length):
                            found.add(name)
            match = self._pattern.search(text, start + 1)
