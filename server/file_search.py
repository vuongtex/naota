"""Search a tree by content or by name.

Expressions run in a child Python process, because Python cannot interrupt one that
runs for ever; the child is killed at the deadline. Every machine takes this one
path, so results never depend on what else is installed.
"""
import fnmatch
import json
import os
import re
import stat
import subprocess
import sys
import threading
import time

from file_reader import SNIFF
from fs_paths import NO_WINDOW, inside, is_link, long_path, real_path

SKIP_DIRS = frozenset((     # imposed
    ".cache .git .gradle .idea .mypy_cache .next .nuxt .pytest_cache .ruff_cache .tox .venv .worktrees "
    "__pycache__ node_modules target venv").split())
MAX_FILE = 2 * 1024 * 1024  # imposed
MAX_HITS = 500              # imposed
MAX_AROUND = 10             # imposed
TIME_LIMIT = 30             # imposed, seconds
LINE_CAP = 300              # imposed: characters of a result line, at least
_READERS = 16               # threads of the child that read files, and files it gets at once; a page is often full early
MAX_PATTERNS = 100          # patterns one pair of braces after another may grow into

# Runs in the child. One request line per batch of files, one answer line per file.
_CHILD = r'''
import json, re, sys, warnings
from concurrent.futures import ThreadPoolExecutor
warnings.simplefilter("ignore")
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ask = json.loads(sys.stdin.readline())
around, cap, big = ask["around"], ask["cap"], ask["big"]
try: find = re.compile(ask["pattern"]).search
except (re.error, OverflowError, RecursionError): find = re.compile(re.escape(ask["pattern"])).search
def read(path):
    try:
        with open(path, "rb") as f: data = f.read(big + 1)
    except OSError: return b""
    return data if len(data) <= big and b"\0" not in data[:ask["sniff"]] else b""
readers = ThreadPoolExecutor(ask["readers"])
for batch in sys.stdin:
    for data in readers.map(read, json.loads(batch)):
        hits = []
        lines = data.decode("utf-8-sig", "replace").split("\n")
        if not lines[-1]: lines.pop()
        lines = [s[:-1] if s.endswith("\r") else s for s in lines]
        for i, s in enumerate(lines):
            if find(s):
                a = max(0, i - around)
                hits.append([i + 1, a + 1, [t[:cap] + ("..." if len(t) > cap else "") for t in lines[a:i + around + 1]]])
                if len(hits) >= ask["most"]: break
        sys.stdout.write(json.dumps(hits) + "\n")
        if hits: sys.stdout.flush()     # what is found must be out before a line that never ends
    sys.stdout.flush()
'''


def expand_braces(pattern):
    """`*.{ts,tsx}` gives `*.ts` and `*.tsx`."""
    todo, out = [pattern], []
    while todo:
        p = todo.pop()
        m = re.search(r"\{([^{}]*,[^{}]*)\}", p)
        if m:
            todo += [p[:m.start()] + part + p[m.end():] for part in reversed(m.group(1).split(","))]
        else:
            out.append(p)
        if len(todo) + len(out) > MAX_PATTERNS:
            return [pattern]        # each pair doubles their number; read as plain text instead
    return out


def name_test(pattern, part=False):
    """Test on (relative path, name). `part` also accepts a piece of the name."""
    pattern = pattern.strip().replace("\\", "/").lower()
    rules = []
    for p in expand_braces(pattern):
        for q in {p, p.replace("**/", "")}:
            rules.append(("/" in q, re.compile(fnmatch.translate(q.lstrip("/")))))

    def test(rel, name):
        rel, name = rel.lower(), name.lower()
        if name == pattern or rel == pattern or (part and pattern in (rel if "/" in pattern else name)):
            return True
        return any(rx.match(rel) or rx.match("/" + rel) if deep else rx.match(name) for deep, rx in rules)
    return test


def walk(root, allowed, stop):
    """Files under `root` in a stable order as (path, relative path, size). Never leaves `allowed`."""
    todo = [(root, "")]
    while todo and not stop():
        folder, rel = todo.pop()
        try:
            with os.scandir(long_path(folder)) as it:
                rows = sorted(it, key=lambda e: (e.name.lower(), e.name))
        except OSError:
            continue
        below = []
        for e in rows:
            path, name = os.path.join(folder, e.name), rel + e.name
            try:
                st = e.stat(follow_symlinks=False)
                if is_link(path, st):
                    real = real_path(path)
                    if not os.path.isfile(long_path(real)) or not any(inside(real, r) for r in allowed):
                        continue
                    st = os.stat(long_path(real))
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                if e.name not in SKIP_DIRS:
                    below.append((path, name + "/"))
            elif stat.S_ISREG(st.st_mode):
                yield path, name, st.st_size
        todo += reversed(below)


class Found:
    """What a search saw: rows of text, how many hits they hold, and what was left out."""

    def __init__(self):
        self.rows, self.hits, self.more, self.cut = [], 0, False, False
        self.secret, self.heavy = [], []


def search(root, allowed, pattern, by_name=False, file_glob="", limit=50, offset=0, around=0,
           is_secret=lambda p: False, show=None, room=50_000, time_limit=TIME_LIMIT):
    """Run one search. `show(path)` gives the path to print; `room` caps the characters returned."""
    end = time.monotonic() + time_limit
    got, seen = Found(), [0, 0]      # hits passed, characters used
    show = show or (lambda p: p)

    def late():
        if time.monotonic() >= end:
            got.cut = True
        return got.cut

    if os.path.isfile(long_path(root)):
        files = [(root, os.path.basename(root), os.path.getsize(long_path(root)))]
    else:
        files = walk(root, allowed, late)
    if file_glob:
        wanted = [name_test(g) for g in {file_glob, *re.split(r"[,\s]+(?![^{]*\})", file_glob.strip())} if g]
        files = (f for f in files if any(t(f[1], os.path.basename(f[0])) for t in wanted))

    def take(rows):
        """Add one hit; False when the page is full."""
        seen[0] += 1
        if seen[0] <= offset:
            return True
        size = sum(len(r) + 1 for r in rows)
        if got.hits >= limit or (got.hits and seen[1] + size > room):
            got.more = True
            return False
        seen[1] += size
        got.hits += 1
        got.rows += rows
        return True

    if by_name:
        test = name_test(pattern, part=True)
        for path, rel, _ in files:
            if test(rel, os.path.basename(path)) and not take([show(path)]):
                break
        return got
    _content(files, pattern, around, offset + limit + 1, is_secret, show, take, late, end, got)
    return got


def _content(files, pattern, around, most, is_secret, show, take, late, end, got):
    child = subprocess.Popen([sys.executable, "-I", "-S", "-c", _CHILD], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **NO_WINDOW)
    killer = threading.Timer(max(0, end - time.monotonic()), child.kill)
    killer.daemon = True
    killer.start()
    try:
        ask = {"pattern": pattern, "around": around, "cap": LINE_CAP, "big": MAX_FILE, "most": most, "sniff": SNIFF,
               "readers": _READERS}
        child.stdin.write(json.dumps(ask).encode() + b"\n")
        batch = []
        for path, rel, weight in files:
            if is_secret(path):
                got.secret.append(show(path))
            elif weight > MAX_FILE:
                got.heavy.append(show(path))
            else:
                batch.append(path)
            if len(batch) >= _READERS:
                if not _ask(child, batch, show, take, got):
                    return
                batch = []
        if batch:
            _ask(child, batch, show, take, got)
    except (OSError, ValueError):       # the child was killed at the deadline
        got.cut = True
    finally:
        killer.cancel()
        child.kill()
        for pipe in (child.stdin, child.stdout):
            try:
                pipe.close()
            except OSError:
                pass
        child.wait()
        late()


def _ask(child, batch, show, take, got):
    child.stdin.write(json.dumps([long_path(p) for p in batch]).encode() + b"\n")
    child.stdin.flush()
    for path in batch:
        answer = child.stdout.readline()
        if not answer.endswith(b"\n"):
            got.cut = True
            return False
        hits = json.loads(answer)
        name = show(path) if hits else ""
        last = 0        # last line already printed for this file
        numbers = {h[0] for h in hits}
        for number, first, texts in hits:
            rows = []
            if last and first > last + 1 and len(texts) > 1:
                rows.append("--")
            for i, text in enumerate(texts, first):
                # A context line that is itself a hit is printed by that hit.
                if i == number or (i > last and i not in numbers):
                    mark = ":" if i == number else "-"
                    rows.append("%s%s%d%s%s" % (name, mark, i, mark, text))
            before = got.hits
            if not take(rows):
                return False
            if got.hits > before:
                last = number + len(texts) - 1 - (number - first)
    return True
