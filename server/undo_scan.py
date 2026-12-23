"""List what a checkpoint of a folder must hold, and what it only knows the name of."""
import os
import re
import stat

from fs_paths import WINDOWS, inside, is_link, key, long_path, real_path

SKIP_DIRS = frozenset((     # imposed
    ".cache .mypy_cache .next .nuxt .pytest_cache .ruff_cache .tox .venv .worktrees __pycache__ build dist "
    "node_modules target venv").split())
MAX_FILE = 20 * 1024 * 1024     # imposed: contents are kept up to this size
MAX_FILES = 60_000              # imposed
MAX_STARS = 3   # in one .gitignore rule; matching takes a thousand times longer with each star more
RULES_CAP = 64 * 1024   # characters read of one .gitignore
CROWD = 1_000     # ignored files of one folder named one by one; beyond it the folder stands for them


_CASE = re.I if WINDOWS else 0


class TooMany(Exception):
    """The folder holds more files than a checkpoint takes."""


def _rule(line):
    """One .gitignore line as (says keep, folders only, expression), or None."""
    line = re.sub(r"(?<!\\) +$", "", line.rstrip("\r"))
    if not line or line[0] == "#":
        return None
    keep = line[0] == "!"
    line = line[keep:]
    only = line.endswith("/")
    line = line.rstrip("/") if only else line
    if not line:
        return None
    deep = "/" in line
    line = line.lstrip("/")
    out, i = [] if deep else ["(?:.*/)?"], 0
    while i < len(line):
        c = line[i]
        if line.startswith("**/", i) and (i == 0 or line[i - 1] == "/"):
            out.append("(?:.*/)?")
            i += 3
            continue
        if line[i:] == "**" and i and line[i - 1] == "/":
            out.append(".+")
            break
        if c == "*":
            while line[i:i + 1] == "*":
                i += 1
            out.append("[^/]*")
            continue
        if c == "[":
            m = re.compile(r"\[([!^]?)(\]?[^\]]*)\]").match(line, i)
            if m:
                body = m.group(2).replace("\\", "\\\\").replace("[", "\\[")
                out.append("(?!/)[%s%s]" % ("^" if m.group(1) else "", body.replace("]", "\\]") if body[:1] == "]" else body))
                i = m.end()
                continue
        if c == "\\" and i + 1 < len(line):
            i += 1
            c = line[i]
        out.append("[^/]" if c == "?" and line[i - 1:i] != "\\" else re.escape(c))
        i += 1
    if out.count("[^/]*") > MAX_STARS:
        return None
    return keep, only, "".join(out)


def _valid(rule):
    try:
        return bool(re.compile(rule[2]))
    except re.error:
        return False


class _Ignore:
    """The .gitignore of one folder."""

    def __init__(self, folder, base):
        self.base = base
        try:
            with open(long_path(os.path.join(folder, ".gitignore")), encoding="utf-8-sig", errors="replace") as f:
                text = f.read(RULES_CAP)
                text = text if len(text) < RULES_CAP else text.rpartition("\n")[0]     # no rule cut in the middle
                rules = [r for r in map(_rule, text.split("\n")) if r]
        except OSError:
            rules = []
        try:
            self.any = self._join(rules)
        except re.error:
            rules = [r for r in rules if _valid(r)]
            self.any = self._join(rules)
        self.rules, self.made = rules, {}       # one by one they are only made ready when a name matches at all

    @staticmethod
    def _join(rules):
        return re.compile("|".join("(?:%s)" % r[2] for r in rules), _CASE).fullmatch if rules else None

    def says(self, rel, folder):
        """True ignore, False keep, None nothing."""
        rel = rel[len(self.base):]
        if self.any and self.any(rel):
            for keep, only, text in reversed(self.rules):
                if folder or not only:
                    if text not in self.made:
                        self.made[text] = re.compile(text, _CASE).fullmatch
                    if self.made[text](rel):
                        return not keep
        return None


def _above(root):
    """The .gitignore files between the top of the owner's git tree and `root`, outermost first."""
    chain, at = [], root
    while not os.path.lexists(os.path.join(at, ".git")):
        up = os.path.dirname(at)
        if up == at:
            return []
        at = up
        chain.append(at)
    out = []
    for folder in reversed(chain):
        prefix = os.path.relpath(root, folder).replace(os.sep, "/") + "/"
        rules = _Ignore(folder, "")
        if rules.any:
            out.append((prefix, rules))
    return out


class Scan:
    """files: {relative path: (size, mtime, ctime, inode, mode)}; left: {path or folder/: [reason, size, mtime]}."""

    def __init__(self):
        self.files, self.left, self.weight = {}, {}, 0

    def left_for(self, rel):
        """The left-out entry that covers `rel`: its own or the one of a folder above."""
        return covering(self.left, rel)


def covering(left, rel):
    if rel in left:
        return left[rel]
    at = rel.find("/")
    while at >= 0:
        got = left.get(rel[:at + 1])
        if got:
            return got
        at = rel.find("/", at + 1)
    return None


def facts(st):
    return st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_mode


def scan(root, private=(), max_files=MAX_FILES, stop=lambda: False, force=()):
    """Walk `root` without following links. `force` names files to include although a rule leaves them out."""
    out, above = Scan(), _above(root)
    private = [p for p in private if inside(p, root)]
    todo, seen = [(root, "", ())], 0
    while todo:
        if stop():
            raise InterruptedError
        folder, base, rules = todo.pop()
        try:
            with os.scandir(long_path(folder)) as it:
                rows = list(it)
        except OSError:
            out.left[base] = ["locked", 0, 0]
            continue
        if any(e.name == ".gitignore" for e in rows):
            rules += (_Ignore(folder, base),)
        ignored = []
        for e in rows:
            rel, path = base + e.name, os.path.join(folder, e.name)
            try:
                # The folder's own listing may lag behind for a file another program holds open.
                st = os.lstat(long_path(path)) if WINDOWS else e.stat(follow_symlinks=False)
            except OSError:
                out.left[rel] = ["locked", 0, 0]
                continue
            isdir = stat.S_ISDIR(st.st_mode)
            if is_link(path, st):
                out.left[rel] = ["link", 0, st.st_mtime_ns]
            elif (isdir and e.name in SKIP_DIRS) or e.name == ".git" or any(key(p) == key(path) for p in private):
                out.left[rel + "/" * isdir] = ["skipped", 0, 0]
            elif not isdir and (e.name.endswith(".pyc") or e.name == ".DS_Store" or not stat.S_ISREG(st.st_mode)):
                out.left[rel] = ["skipped", st.st_size, st.st_mtime_ns]
            elif _ignored(rel, isdir, rules, above):
                if isdir:
                    out.left[rel + "/"] = ["ignored", 0, 0]
                else:
                    ignored.append((rel, st))
            elif isdir:
                todo.append((path, rel + "/", rules))
            else:
                seen += 1
                if max_files and seen > max_files:
                    raise TooMany
                out.weight += st.st_size
                if st.st_size > MAX_FILE:
                    out.left[rel] = ["big", st.st_size, st.st_mtime_ns]
                else:
                    out.files[rel] = facts(st)
        if len(ignored) > CROWD:
            out.left[base] = ["ignored", 0, 0]
        else:
            out.left.update((rel, ["ignored", st.st_size, st.st_mtime_ns]) for rel, st in ignored)
    wanted = [rel for rel in force if rel not in out.files]
    have = {key(rel) for rel in out.files} if wanted else ()
    for rel in wanted:
        if key(rel) not in have:    # the same file may be there under another letter case
            path = plain_path(root, rel)
            try:
                st = os.lstat(long_path(path)) if path else None
            except OSError:
                continue
            if st and stat.S_ISREG(st.st_mode) and st.st_size <= MAX_FILE:
                out.files[rel] = facts(st)
    return out


def _ignored(rel, isdir, rules, above):
    for r in reversed(rules):
        said = r.says(rel, isdir)
        if said is not None:
            return said
    for prefix, r in reversed(above):
        said = r.says(prefix + rel, isdir)
        if said is not None:
            return said
    return False


def plain_path(root, rel):
    """Full path of `rel` when no step on the way, nor the file itself, is a link; else None."""
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return None
    at = root
    for part in parts:
        at = os.path.join(at, part)
        if is_link(at):
            return None
    return at


def unfit(root):
    """'' or why this folder is never saved: drive (a whole drive), home (or a folder above it)."""
    if os.path.dirname(root) == root:
        return "drive"
    home = real_path(os.path.expanduser("~"))
    return "home" if inside(home, root) else ""
