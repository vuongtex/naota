"""The editable file surface of a procedure folder, and moving it between disk and a dict.

A folder is described by a `SurfaceSpec`: which always-on files it has, where skills live, and
whether plugins or a hooks file exist. A `Tree` is the in-memory form: relative POSIX path to
the file text. Only paths that the surface allows ever enter a tree or get replaced on disk.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

Tree = dict[str, str]

# One lowercase folder or file stem: starts with a letter or digit, then letters, digits, _ or -.
_STEM = r'[a-z0-9][a-z0-9_\-]*'
_LEADING_DOT_STEPS = re.compile(r'^(?:\./)+')


@dataclass(frozen=True)
class SurfaceSpec:
    """Where the editable files of one procedure folder live.

    `always_on` files are always present (written empty when the tree lacks them). Skills sit
    under `skill_dir`; plugins and a hooks file only count when their place is named. `stubs`
    are (path, text) README files that a write may add but a read never returns.
    """

    name: str
    always_on: tuple[str, ...]
    skill_dir: str
    plugin_dir: str | None = None
    hooks_file: str | None = None
    stubs: tuple[tuple[str, str], ...] = ()


@lru_cache(maxsize=8)
def _surface_pattern(skill_dir: str, plugin_dir: str | None) -> re.Pattern:
    """One regex for every pattern-shaped path a surface accepts (fixed files are checked apart)."""
    skills = re.escape(skill_dir)
    shapes = [
        rf'{skills}/{_STEM}/SKILL\.md',
        rf'{skills}/{_STEM}/scripts/[A-Za-z0-9_.\-]+',
        rf'sub_agents/{_STEM}/AGENT\.md',
        r'scripts/[a-z0-9_]+\.py',
    ]
    if plugin_dir is not None:
        shapes.append(rf'{re.escape(plugin_dir)}/{_STEM}\.ts')
    return re.compile('|'.join(f'(?:{shape})' for shape in shapes))


def normalize_rel(rel: str) -> str:
    """Clean a relative path; refuse one that is absolute or climbs out with `..`."""
    cleaned = str(rel).strip().replace('\\', '/')
    if cleaned.startswith('/') or '..' in cleaned.split('/'):
        raise ValueError(f'path escapes the harness: {rel!r}')
    # Leading `./` steps say nothing, then outer slashes go.
    return _LEADING_DOT_STEPS.sub('', cleaned).strip('/')


def is_allowed(surface: SurfaceSpec, rel: str) -> bool:
    """True when the path belongs to the editable surface; a bad path is simply False."""
    try:
        path = normalize_rel(rel)
    except ValueError:
        return False
    if path in surface.always_on or (surface.hooks_file is not None and path == surface.hooks_file):
        return True
    pattern = _surface_pattern(surface.skill_dir, surface.plugin_dir)
    return pattern.fullmatch(path) is not None


def _stub_set(surface: SurfaceSpec) -> frozenset[str]:
    return frozenset(path for path, _body in surface.stubs)


def read_tree(surface: SurfaceSpec, d: Path | str, *, rejected: list[str] | None = None) -> Tree:
    """Load every surface file under `d` (stub READMEs left out) as strict UTF-8 text.

    Files found on disk but outside the surface are skipped; pass a list as `rejected` to
    collect their relative paths.
    """
    folder = Path(d)
    if not folder.is_dir():
        return {}
    stubs = _stub_set(surface)
    loaded: Tree = {}
    for path in sorted(folder.rglob('*')):
        if '__pycache__' in path.parts or not path.is_file():
            continue
        rel = path.relative_to(folder).as_posix()
        if rel in stubs:
            continue
        if is_allowed(surface, rel):
            loaded[rel] = path.read_bytes().decode('utf-8')
        elif rejected is not None:
            rejected.append(rel)
    return loaded


def _clear_surface(surface: SurfaceSpec, folder: Path) -> None:
    """Delete the surface files (and stubs) already in `folder`; anything else stays."""
    stubs = _stub_set(surface)
    for path in sorted(folder.rglob('*'), reverse=True):
        if not path.is_file():
            continue
        # The native separator is kept on purpose: is_allowed folds it, the stub lookup does not.
        rel = str(path.relative_to(folder))
        if rel in stubs or is_allowed(surface, rel):
            path.unlink()


def write_tree(surface: SurfaceSpec, tree: Tree, dest: Path | str, *, stubs: bool = True) -> Path:
    """Make `dest` hold exactly `tree` on the surface, with every always-on file present.

    Surface files already in `dest` are replaced; files off the surface are left alone. Stub
    files are added (never overwritten) when `stubs` is true.
    """
    folder = Path(dest)
    folder.mkdir(parents=True, exist_ok=True)
    _clear_surface(surface, folder)
    for always in surface.always_on:
        target = folder / always
        target.parent.mkdir(parents=True, exist_ok=True)
        if always not in tree and not target.exists():
            target.write_text('', encoding='utf-8')
    for rel, text in tree.items():
        target = folder / normalize_rel(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Written as given, with no newline translation, so CRLF survives on Windows too.
        target.write_text(text, encoding='utf-8', newline='\n')
    if stubs:
        for rel, body in surface.stubs:
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_text(body, encoding='utf-8')
    return folder


def always_on_text(surface: SurfaceSpec, tree: Tree) -> str:
    """The always-on files of the tree in surface order, a blank line between them."""
    return '\n\n'.join(tree.get(always, '') for always in surface.always_on)
