"""The change log of every release: the installed file joined with GitHub's.

Only reads. Nothing in here can start, download or schedule an update.
"""
import functools
import re
import threading
import time
from pathlib import Path

BASE = "CHANGELOG.md"
PER_PAGE, MOST = 20, 200
FRESH_FOR = 10 * 60
RETRY_AFTER = 30

_RELEASE = re.compile(r"##\s+\[?v?(\d+(?:\.\d+)+[0-9A-Za-z.+-]*)\]?(.*)")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def parse(text):
    """Hand-written Markdown to releases, in the order of the file."""
    releases, current, items, in_item = [], None, None, False
    for line in text.lstrip("\ufeff").splitlines():
        bare = line.strip()
        if line.startswith("## "):
            found = _RELEASE.match(bare)
            current = items = None
            if found:
                date = _DATE.search(found.group(2))
                current = {"version": found.group(1), "date": date.group() if date else "", "sections": []}
                releases.append(current)
        elif line.startswith("### "):
            items = []
            if current:
                current["sections"].append({"title": bare[3:].strip(), "items": items})
        elif bare[:2] in ("- ", "* ") and items is not None:
            items.append(bare[2:].strip())
        elif in_item and bare and line[0].isspace():
            items[-1] += " " + bare  # a long change wrapped onto the next line
        in_item = bool(items) and bool(bare) and not line.startswith("#")
    for release in releases:
        release["sections"] = [s for s in release["sections"] if s["items"]]
    return releases


def plain(item):
    """One change as bare text: no Markdown marks, links keep their label."""
    item = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", item)
    parts = item.split("`")  # odd parts were code: their stars are real
    for i in range(0, len(parts), 2):
        part = re.sub(r"\*\*|~~|(?<!\w)__(?=\S)|(?<=\S)__(?!\w)", "", parts[i])
        parts[i] = re.sub(r"(?<![\w*])([*_])(\S(?:.*?\S)?)\1(?![\w*])", r"\2", part)
    return "".join(parts)


class ReleaseNotes:
    """compare(a, b) gives <0, 0, >0 for two version numbers. fetch(name) gets a
    file of the main branch: (status, text), raising on network trouble.
    languages() gives (reader's, source's, fallback) codes, used in file names only.
    """

    def __init__(self, install_dir, current_version, compare, fetch,
                 languages=lambda: ("", "", ""), clock=time.time):
        self._dir, self._current, self._compare = Path(install_dir), current_version, compare
        self._fetch, self._languages, self._clock = fetch, languages, clock
        self._lock, self._memory = threading.Lock(), threading.Lock()
        self._local = {}  # name -> (stamp, releases)
        self._remote = {}  # name -> {"releases", "error", "tried", "good"}
        self._joined = (None, [])

    # ---- the two sources

    def _installed(self, name):
        """The file of this installation, read again only when it changed."""
        path, known = self._dir / name, self._local.get(name, (None, []))
        try:
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            if stamp != known[0]:
                known = (stamp, parse(path.read_bytes().decode("utf-8", "replace")))
                self._local[name] = known
        except OSError:
            pass  # being replaced right now: keep the last good reading
        return known[1]

    def _due(self, name, seen, force):
        entry = self._remote.get(name)
        if entry is None or (force and entry is seen):
            return True  # forced: anything older than this very call is too old
        age = self._clock() - entry["tried"]
        return not 0 <= age < (RETRY_AFTER if entry["error"] else FRESH_FOR)

    def _github(self, name, force=False):
        """GitHub's file as remembered, asked again when old. One caller asks,
        the others wait for its answer, so no two readers see different news."""
        seen = self._remote.get(name)
        if self._due(name, seen, force):
            with self._lock:
                if self._due(name, seen, force):
                    self._ask(name)
        return self._remote[name]

    def _ask(self, name):
        old = self._remote.get(name) or {"releases": [], "good": None}
        try:
            status, text = self._fetch(name)
            missing = status == 404 and name != BASE  # simply not translated
            error = "" if status == 200 or missing else f"HTTP {status}"
            releases = parse(text or "") if status == 200 else [] if missing else old["releases"]
        except Exception as problem:
            error, releases = type(problem).__name__, old["releases"]
        now = self._clock()
        self._remote[name] = {"releases": releases, "error": error, "tried": now,
                              "good": old["good"] if error else now}

    def github_releases(self, force=False):
        """(releases on GitHub, short reason when the last try failed)."""
        entry = self._github(BASE, force)
        return [dict(r) for r in entry["releases"]], entry["error"]

    def github_age(self):
        """Seconds since GitHub last answered properly; None when it never did."""
        good = self._remote.get(BASE, {}).get("good")
        return None if good is None else max(0, self._clock() - good)

    # ---- joining

    def _all(self, remote):
        local = self._installed(BASE)
        key = (id(local), id(remote), local, remote)  # holding both keeps the ids unique
        with self._memory:
            if self._joined[0] is None or self._joined[0][:2] != key[:2]:
                by_version = {}
                for release in [*local, *remote]:
                    by_version.setdefault(release["version"], release)
                newest_first = sorted(by_version.values(), reverse=True, key=functools.cmp_to_key(
                    lambda a, b: self._compare(a["version"], b["version"])))
                self._joined = (key, newest_first)
            return self._joined[1]

    def _translation(self, force, online):
        """({version: translated release}, code, error); empty for the source language."""
        error = ""
        reader, source, fallback = self._languages()
        files = {source: BASE}
        for code in (reader, fallback):
            if not re.fullmatch(r"[A-Za-z0-9-]{1,20}", str(code or "")):
                continue
            name = files.get(code, f"CHANGELOG.{code}.md")
            if name == BASE:
                break
            # GitHub just failed: do not make the reader wait for more failures.
            entry = self._github(name, force) if online else self._remote.get(name)
            remote, error = (entry["releases"], error or entry["error"]) if entry else ([], error)
            both = {r["version"]: r for r in [*self._installed(name), *remote] if r["sections"]}
            if both:
                return both, code, error
        return {}, "", error

    def page(self, limit=PER_PAGE, offset=0, refresh=False):
        """One page of the joined list; the summary fields cover all of it."""
        github = self._github(BASE, refresh)
        everything, current = self._all(github["releases"]), self._current()
        limit = min(limit, MOST) if limit > 0 else len(everything) if limit == 0 else PER_PAGE
        offset = max(0, offset)
        translated, code, error = self._translation(refresh, not github["error"])
        shown = []
        for release in everything[offset:offset + limit]:
            order = self._compare(release["version"], current)
            row = {**release, "installed": order <= 0, "is_current": order == 0}
            words = translated.get(release["version"])
            if words:
                row.update(sections=words["sections"], lang=code)
            shown.append(row)
        latest = everything[0]["version"] if everything else current
        return {"current": current, "latest": latest,
                "update_available": self._compare(latest, current) > 0,
                "total": len(everything), "error": github["error"] or error, "offset": offset, "releases": shown}
