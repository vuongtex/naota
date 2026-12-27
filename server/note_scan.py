"""Scan note folders and build the map data, the counts and the change mark.

Everything here touches the disk; callers run it off the event loop.
Standard library only.
"""
import hashlib
import json
import os
import stat
import threading
import time
from collections import Counter
from dataclasses import dataclass, field

from note_names import extract_link_targets, folder_label, is_note_file, name_key, nfc, note_stem

DEFAULT_MAX_NOTES = 50_000  # a runaway folder stops here; a real brain is read whole
DRAWN_NOTES = 2000        # dots a browser moves smoothly
MAX_CATEGORIES = 8        # contract: labels around the map
NODE_COLOR = "#7a8ba3"    # mid-tone, readable on light and dark until the UI recolours
CACHE_VERSION = 1         # bump when link extraction changes meaning
COUNTS_TTL_SECONDS = 5.0  # the brain picker opens and closes every second or two


@dataclass(frozen=True)
class Root:
    """One note folder: the name shown to the browser and its real location."""
    name: str
    real: str


@dataclass
class NoteFile:
    root: Root
    rel: str          # path inside the root, "/" separated, real file names
    key: str          # comparison form of the note name
    mtime_ns: int
    size: int
    born: int
    targets: list = field(default_factory=list)

    @property
    def abs(self) -> str:
        return os.path.join(self.root.real, *self.rel.split("/"))


def make_roots(paths) -> list[Root]:
    """Roots for the given folders, in order, without empties and repeats."""
    roots: list[Root] = []
    for path in paths:
        if not path:
            continue
        full = os.path.abspath(os.fspath(path))
        real = os.path.realpath(full)
        if any(os.path.normcase(real) == os.path.normcase(r.real) for r in roots):
            continue
        name = os.path.basename(full.rstrip("/\\")) or full.rstrip(":/\\")
        roots.append(Root(nfc(name), real))
    return roots


def birth_seconds(info: os.stat_result, windows: bool = os.name == "nt") -> int:
    """Creation time when the platform has one, never later than the last edit."""
    born = getattr(info, "st_birthtime", None)
    if born is None and windows:
        # Python before 3.12 has no st_birthtime on Windows, where st_ctime is
        # the creation time (elsewhere it is the last attribute change).
        born = info.st_ctime
    if not born or born <= 0:
        return int(info.st_mtime)
    return int(min(born, info.st_mtime))


def read_targets(path: str):
    """Link targets of one file, or None when it cannot be read."""
    try:
        with open(path, "rb") as handle:
            return extract_link_targets(handle.read().decode("utf-8-sig", "replace"))
    except OSError:
        return None


def walk_notes(roots: list[Root], limit: int) -> tuple[list[NoteFile], bool]:
    """Note files in a stable order, and whether a note fell outside `limit`.

    The limit counts distinct names. The walk stops at the first name that
    does not fit, so a huge store costs no more than a full one.
    """
    files: list[NoteFile] = []
    names: set[str] = set()
    visited: set[str] = set()  # shared by all roots: nested roots are not read twice
    for root in roots:
        stack = [(root.real, "")]
        while stack:
            folder, prefix = stack.pop()
            marker = os.path.normcase(os.path.realpath(folder))
            if marker in visited:  # a shortcut that loops back
                continue
            visited.add(marker)
            try:
                with os.scandir(folder) as listing:
                    entries = sorted(listing, key=lambda e: (name_key(e.name), e.name))
            except OSError:
                continue
            subfolders = []
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                try:
                    if entry.is_dir():
                        subfolders.append((entry.path, prefix + entry.name + "/"))
                        continue
                    if not is_note_file(entry.name):
                        continue
                    info = entry.stat()
                except OSError:  # vanished mid-scan
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                key = name_key(note_stem(entry.name))
                if key not in names:
                    if len(names) >= limit:
                        return files, True
                    names.add(key)
                files.append(NoteFile(root, prefix + entry.name, key, info.st_mtime_ns,
                                      info.st_size, birth_seconds(info)))
            stack.extend(reversed(subfolders))
    return files, False


def make_node(root_name: str, rel: str, born: int, links: int = 0) -> dict:
    parts = rel.split("/")
    stem = nfc(note_stem(parts[-1]))
    return {
        "id": name_key(stem),
        "label": stem,
        "folder": nfc(parts[0]) if len(parts) > 1 else "root",
        "color": NODE_COLOR,
        "path": root_name + "/" + rel,
        "links": links,
        "t": born,
    }


class _FileCache:
    """Per-file link targets, kept in memory and mirrored to the state folder."""

    def __init__(self, state_dir):
        self._dir = os.path.join(os.fspath(state_dir), "graph-cache") if state_dir else None
        self._roots: dict[str, dict] = {}

    def _file(self, root: Root) -> str:
        digest = hashlib.sha1(root.real.encode("utf-8", "surrogatepass")).hexdigest()
        return os.path.join(self._dir, digest + ".json")

    def entries(self, root: Root) -> dict:
        known = self._roots.get(root.real)
        if known is None:
            known = self._roots[root.real] = self._load(root)
        return known

    def _load(self, root: Root) -> dict:
        if not self._dir:
            return {}
        try:
            with open(self._file(root), encoding="utf-8") as handle:
                data = json.load(handle)
            if data["v"] != CACHE_VERSION or data["root"] != root.real:
                return {}
            files = data["files"]
            for rel, (mtime_ns, size, targets) in files.items():
                if not (isinstance(mtime_ns, int) and isinstance(size, int)
                        and all(isinstance(t, str) for t in targets)):
                    return {}
            return files
        except Exception:  # unknown shape, half-written file, no file: start over
            return {}

    def store(self, root: Root, entries: dict) -> None:
        self._roots[root.real] = entries
        if not self._dir:
            return
        try:
            os.makedirs(self._dir, exist_ok=True)
            target = self._file(root)
            draft = target + ".tmp"
            with open(draft, "w", encoding="utf-8") as handle:
                json.dump({"v": CACHE_VERSION, "root": root.real, "files": entries}, handle,
                          ensure_ascii=False)
            os.replace(draft, target)
        except OSError:  # full disk or read-only state: slower next start, still correct
            pass


@dataclass
class Scan:
    files: list[NoteFile]
    capped: bool
    mark: str  # changes whenever a note is added, edited, removed or renamed


class NoteGraph:
    """Map data for note folders. Thread-safe; every method blocks on disk."""

    def __init__(self, state_dir=None, max_notes: int = DEFAULT_MAX_NOTES,
                 counts_ttl: float = COUNTS_TTL_SECONDS):
        self.max_notes = max_notes
        self.counts_ttl = counts_ttl
        self._cache = _FileCache(state_dir)
        self._lock = threading.Lock()  # scans share the per-file cache
        self._counts: dict[tuple, tuple[float, dict]] = {}

    def scan(self, roots: list[Root]) -> Scan:
        with self._lock:
            files, capped = walk_notes(roots, self.max_notes)
            digest = hashlib.sha1(f"{self.max_notes}|{capped}".encode())
            for root in roots:
                digest.update(f"\n{root.name}\0{root.real}".encode("utf-8", "surrogatepass"))
                old = self._cache.entries(root)
                new: dict = {}
                dirty = False
                for note in (f for f in files if f.root is root):
                    hit = old.get(note.rel)
                    if hit and hit[0] == note.mtime_ns and hit[1] == note.size:
                        note.targets = hit[2]
                        new[note.rel] = hit
                    else:
                        dirty = True
                        targets = read_targets(note.abs)
                        note.targets = targets or []
                        if targets is not None:  # unreadable now: try again next time
                            new[note.rel] = [note.mtime_ns, note.size, targets]
                    digest.update(f"\n{note.rel}\0{note.mtime_ns}\0{note.size}\0{note.born}"
                                  .encode("utf-8", "surrogatepass"))
                if dirty or len(new) != len(old):
                    self._cache.store(root, new)
            return Scan(files, capped, digest.hexdigest())

    @staticmethod
    def _assemble(scan: Scan):
        """Nodes by id (first file of a name wins), edges, and link counts."""
        first: dict[str, NoteFile] = {}
        targets: dict[str, dict] = {}
        for note in scan.files:
            first.setdefault(note.key, note)
            # Same-named files are one dot, so their links are pooled.
            targets.setdefault(note.key, {}).update(dict.fromkeys(note.targets))
        edges: list[dict] = []
        seen: set[tuple] = set()
        degree: Counter = Counter()
        for source, wanted in targets.items():
            for target in wanted:
                pair = (source, target) if source < target else (target, source)
                if target == source or target not in first:
                    continue
                # Two notes pointing at each other: one line, yet both ends count both links,
                # as in 1.177.0 (the size of a dot follows this figure).
                degree[source] += 1
                degree[target] += 1
                if pair in seen:
                    continue
                seen.add(pair)
                edges.append({"source": source, "target": target})
        return first, edges, degree

    def graph(self, roots: list[Root], show_orphans: bool, scan: Scan | None = None) -> dict:
        scan = scan or self.scan(roots)
        first, edges, degree = self._assemble(scan)
        # A store without any link would be an empty picture; show its dots instead.
        keep_all = show_orphans or not edges
        nodes, chosen = [], []
        folders: Counter = Counter()
        for key, note in first.items():
            if not keep_all and not degree[key]:
                continue
            chosen.append(key)
        whole, whole_links = len(chosen), len(edges)
        if whole > DRAWN_NOTES:
            # Too many dots to move: the best connected stay, then the newest, then by name.
            chosen.sort(key=lambda key: (-degree[key], -first[key].born, key))
            stay = set(chosen[:DRAWN_NOTES])
            chosen = [key for key in first if key in stay]
            edges = [e for e in edges if e["source"] in stay and e["target"] in stay]
        for key in chosen:
            note = first[key]
            nodes.append(make_node(note.root.name, note.rel, note.born, degree[key]))
            parent = note.rel.rsplit("/", 2)[-2] if "/" in note.rel else note.root.name
            folders[folder_label(parent)] += 1
        ranked = sorted(folders.items(), key=lambda item: (-item[1], name_key(item[0]), item[0]))
        return {
            "nodes": nodes,
            "edges": edges,
            "categories": [{"name": n, "count": c} for n, c in ranked[:MAX_CATEGORIES]],
            "stats": {
                "total_notes": len(nodes),
                "total_links": len(edges),
                "orphans": sum(1 for key in first if not degree[key]),
                "hidden": len(first) - whole,
                # total_* are the drawn numbers; these are the brain's own.
                "all_notes": whole,
                "all_links": whole_links,
                "left_out": whole - len(nodes),
                "scan_capped": scan.capped,
            },
        }

    def graph_reply(self, roots: list[Root], show_orphans: bool, if_none_match: str = ""):
        """(status, etag, body) for GET /graph; the body is empty on 304."""
        scan = self.scan(roots)
        # Weak: the shared compression layer may re-encode the body.
        etag = 'W/"%s-%s"' % (scan.mark, "all" if show_orphans else "linked")
        offered = [tag.strip().removeprefix("W/") for tag in (if_none_match or "").split(",")]
        if etag[2:] in offered or "*" in offered:
            return 304, etag, b""
        body = json.dumps(self.graph(roots, show_orphans, scan), ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8")
        return 200, etag, body

    def counts(self, roots: list[Root]) -> dict:
        """Note and link totals as the map shows them with lone dots visible."""
        key = tuple(root.real for root in roots)
        now = time.monotonic()
        held = self._counts.get(key)
        if held and now - held[0] < self.counts_ttl:
            return held[1]
        scan = self.scan(roots)
        first, edges, _ = self._assemble(scan)
        result = {"nodes": len(first), "links": len(edges), "capped": scan.capped}
        fresh = {k: v for k, v in self._counts.items() if now - v[0] < self.counts_ttl}
        fresh[key] = (now, result)
        self._counts = fresh
        return result
