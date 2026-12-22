"""Which files of a procedure folder may be edited, and copying them between disk and memory.

`SurfaceSpec` names the parts of one folder kind: files that must always exist, the folder that
holds skills, and optionally a plugin folder and a hooks file. `Tree` is the in-memory copy, a
dict from relative POSIX path to text. Nothing off the surface is ever read into a tree, and
nothing off the surface is ever deleted or overwritten on disk.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache  # compiled surface patterns are reused
from pathlib import Path

# In-memory folder copy: relative POSIX path mapped to file text.
Tree = dict[str, str]

# A lowercase name piece: first a letter or digit, then letters, digits, underscores or hyphens.
_NAME = r'[a-z0-9][a-z0-9_\-]*'
_DOT_PREFIX = re.compile(r'^(?:\./)+')


@dataclass(frozen=True)
class SurfaceSpec:
    """The editable layout of one kind of procedure folder.

    Files in `always_on` exist in every written folder, empty if the tree has no text for them.
    Skills live in `skill_dir`. A plugin folder and a hooks file are part of the surface only
    when set. Each `stubs` pair is a README path and its text: written into a new folder, never
    read back into a tree.
    """

    name: str
    always_on: tuple[str, ...]
    skill_dir: str
    plugin_dir: str | None = None
    hooks_file: str | None = None
    stubs: tuple[tuple[str, str], ...] = ()


@lru_cache(maxsize=8)
def _shape_matcher(skill_dir: str, plugin_dir: str | None):
    """`fullmatch` of one regex covering the path shapes a surface allows beyond its fixed files."""
    base = re.escape(skill_dir)
    allowed = (
        base + '/' + _NAME + r'/SKILL\.md',
        base + '/' + _NAME + r'/scripts/[A-Za-z0-9_.\-]+',
        r'sub_agents/' + _NAME + r'/AGENT\.md',
        r'scripts/[a-z0-9_]+\.py',
    )
    if plugin_dir is not None:
        allowed += (re.escape(plugin_dir) + '/' + _NAME + r'\.ts',)
    return re.compile('|'.join('(?:' + one + ')' for one in allowed)).fullmatch


def normalize_rel(rel: str) -> str:
    """A tidy relative path. Absolute paths and any `..` step raise ValueError."""
    slashed = str(rel).strip().replace('\\', '/')
    climbs = '..' in slashed.split('/')
    if climbs or slashed.startswith('/'):
        raise ValueError(f'path escapes the harness: {rel!r}')
    return _DOT_PREFIX.sub('', slashed).strip('/')


def is_allowed(surface: SurfaceSpec, rel: str) -> bool:
    """Whether a path is on the surface. An unusable path answers False instead of raising."""
    try:
        clean = normalize_rel(rel)
    except ValueError:
        return False
    fixed = set(surface.always_on)
    if surface.hooks_file is not None:
        fixed.add(surface.hooks_file)
    if clean in fixed:
        return True
    return _shape_matcher(surface.skill_dir, surface.plugin_dir)(clean) is not None


def _stub_paths(surface: SurfaceSpec) -> set[str]:
    return {stub_path for stub_path, _text in surface.stubs}


def _files_below(folder: Path, *, newest_first: bool = False):
    for found in sorted(folder.rglob('*'), reverse=newest_first):
        if found.is_file():
            yield found


def _parent_ready(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def read_tree(surface: SurfaceSpec, d: Path | str, *, rejected: list[str] | None = None) -> Tree:
    """Every surface file under `d` as strict UTF-8 text, keyed in sorted path order.

    Stub READMEs and `__pycache__` contents are left out. Other off-surface files are skipped,
    and their relative paths go into `rejected` when a list is given.
    """
    folder = Path(d)
    result: Tree = {}
    if not folder.is_dir():
        return result
    skip = _stub_paths(surface)
    for found in _files_below(folder):
        if '__pycache__' in found.parts:
            continue
        key = found.relative_to(folder).as_posix()
        if key in skip:
            continue
        if not is_allowed(surface, key):
            if rejected is not None:
                rejected.append(key)
            continue
        result[key] = found.read_bytes().decode('utf-8')
    return result


def _remove_surface_files(surface: SurfaceSpec, folder: Path) -> None:
    """Delete what a write is about to replace: surface files and stubs. Others stay."""
    skip = _stub_paths(surface)
    for found in _files_below(folder, newest_first=True):
        # Native separators on purpose: is_allowed folds them, the stub set does not.
        native = str(found.relative_to(folder))
        if native in skip or is_allowed(surface, native):
            found.unlink()


def write_tree(surface: SurfaceSpec, tree: Tree, dest: Path | str, *, stubs: bool = True) -> Path:
    """Replace the surface in `dest` with `tree`, keeping every off-surface file there.

    Always-on files missing from the tree are created empty. With `stubs` set, stub READMEs
    are added where none exist yet.
    """
    folder = Path(dest)
    folder.mkdir(parents=True, exist_ok=True)
    _remove_surface_files(surface, folder)
    for fixed in surface.always_on:
        placeholder = _parent_ready(folder / fixed)
        if fixed not in tree and not placeholder.exists():
            placeholder.write_text('', encoding='utf-8')
    for key, text in tree.items():
        # newline='\n' writes the text untranslated, so CRLF content stays CRLF on Windows.
        _parent_ready(folder / normalize_rel(key)).write_text(text, encoding='utf-8', newline='\n')
    if not stubs:
        return folder
    for stub_path, stub_text in surface.stubs:
        stub_file = _parent_ready(folder / stub_path)
        if not stub_file.exists():
            stub_file.write_text(stub_text, encoding='utf-8')
    return folder


def always_on_text(surface: SurfaceSpec, tree: Tree) -> str:
    """The always-on file texts, in surface order, joined by one blank line."""
    return '\n\n'.join(tree.get(fixed, '') for fixed in surface.always_on)
