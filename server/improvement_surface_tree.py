"""The editable part of a procedure folder, and moving it between disk and a plain dict.

An `EditableLayout` says which relative paths of a folder an improver may touch: a few pinned
files, skills under one root, sub-agents, top-level Python scripts, and optionally plugins and
one hooks file. A `FileMap` holds those files as text keyed by POSIX path. Loading ignores every
path outside the layout; saving deletes and rewrites only paths inside it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Relative POSIX path -> file text, for the files of one layout.
FileMap = dict[str, str]

# Folder-like name: starts with a lowercase letter or digit, may go on with '_' and '-'.
_FOLDER_NAME = re.compile(r'[a-z0-9][a-z0-9_\-]*')
# File inside a skill's scripts folder: any mix of letters, digits, '_', '.', '-'.
_SKILL_SCRIPT = re.compile(r'[A-Za-z0-9_.\-]+')
# Top-level script: lowercase snake case with a .py extension.
_ROOT_SCRIPT = re.compile(r'[a-z0-9_]+\.py')


@dataclass(frozen=True)
class EditableLayout:
    """Which paths of one folder kind may be read, edited and written back.

    `pinned_files` are always present after a save (empty when the map lacks them). Skills sit
    under `skills_root`. `plugins_root` and `hooks_path` only count when given. Each entry of
    `readme_stubs` is (path, text): seeded into a fresh folder, never loaded into a map.
    """

    label: str
    pinned_files: tuple[str, ...]
    skills_root: str
    plugins_root: str | None = None
    hooks_path: str | None = None
    readme_stubs: tuple[tuple[str, str], ...] = ()


def clean_relpath(raw: str) -> str:
    """Tidy a relative path to POSIX form; a path that is absolute or climbs with `..` raises."""
    unified = str(raw).strip().replace('\\', '/')
    steps = unified.split('/')
    if unified[:1] == '/' or '..' in steps:
        raise ValueError(f'relative path leaves the editable layout: {raw!r}')
    # Leading `./` pieces are dropped; a lone trailing `.` is kept as written.
    first = 0
    while first < len(steps) - 1 and steps[first] == '.':
        first += 1
    return '/'.join(steps[first:]).strip('/')


def _under(path: str, root: str) -> list[str] | None:
    """The segments of `path` below `root`, or None when it does not start with `root/`."""
    prefix = root + '/'
    return path[len(prefix):].split('/') if path.startswith(prefix) else None


def _skill_shape(rest: list[str]) -> bool:
    if not rest or not _FOLDER_NAME.fullmatch(rest[0]):
        return False
    if len(rest) == 2:
        return rest[1] == 'SKILL.md'
    return len(rest) == 3 and rest[1] == 'scripts' and bool(_SKILL_SCRIPT.fullmatch(rest[2]))


def _shape_ok(layout: EditableLayout, path: str) -> bool:
    """Whether a cleaned path has one of the repeating shapes the layout accepts."""
    skill_rest = _under(path, layout.skills_root)
    if skill_rest is not None and _skill_shape(skill_rest):
        return True
    agent_rest = _under(path, 'sub_agents')
    if agent_rest is not None and len(agent_rest) == 2:
        if _FOLDER_NAME.fullmatch(agent_rest[0]) and agent_rest[1] == 'AGENT.md':
            return True
    script_rest = _under(path, 'scripts')
    if script_rest is not None and len(script_rest) == 1 and _ROOT_SCRIPT.fullmatch(script_rest[0]):
        return True
    if layout.plugins_root is None:
        return False
    plugin_rest = _under(path, layout.plugins_root)
    if plugin_rest is None or len(plugin_rest) != 1 or not plugin_rest[0].endswith('.ts'):
        return False
    return bool(_FOLDER_NAME.fullmatch(plugin_rest[0][:-3]))


def on_layout(layout: EditableLayout, raw: str) -> bool:
    """True when the path belongs to the layout. A path that cannot be cleaned is just False."""
    try:
        path = clean_relpath(raw)
    except ValueError:
        return False
    if path in layout.pinned_files or (layout.hooks_path is not None and path == layout.hooks_path):
        return True
    return _shape_ok(layout, path)


def _stub_names(layout: EditableLayout) -> frozenset[str]:
    return frozenset(path for path, _ in layout.readme_stubs)


def _walk_files(folder: Path, *, backwards: bool = False) -> list[Path]:
    """Regular files under `folder`, in sorted path order (or the reverse)."""
    return [node for node in sorted(folder.rglob('*'), reverse=backwards) if node.is_file()]


def _ensure_parent(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def load_files(
    layout: EditableLayout, folder: Path | str, *, skipped: list[str] | None = None
) -> FileMap:
    """Read every layout file under `folder` as strict UTF-8, in sorted path order.

    Seeded READMEs and anything in a `__pycache__` are ignored silently. Other files outside the
    layout are ignored too; their relative paths are appended to `skipped` when one is passed.
    """
    base = Path(folder)
    if not base.is_dir():
        return {}
    stubs = _stub_names(layout)
    loaded: FileMap = {}
    for node in _walk_files(base):
        if '__pycache__' in node.parts:
            continue
        rel = node.relative_to(base).as_posix()
        if rel in stubs:
            continue
        if on_layout(layout, rel):
            loaded[rel] = node.read_bytes().decode('utf-8')
        elif skipped is not None:
            skipped.append(rel)
    return loaded


def _clear_layout(layout: EditableLayout, base: Path) -> None:
    """Remove the files a save replaces (layout files and seeded READMEs); keep the rest."""
    stubs = _stub_names(layout)
    for node in _walk_files(base, backwards=True):
        # The native form is compared on purpose: on_layout folds separators, the stub set
        # does not, so on Windows a stub in a subfolder survives the clear.
        native = str(node.relative_to(base))
        if native in stubs or on_layout(layout, native):
            node.unlink()


def save_files(
    layout: EditableLayout, files: FileMap, folder: Path | str, *, with_stubs: bool = True
) -> Path:
    """Make the layout part of `folder` equal to `files`; files outside the layout are kept.

    Pinned files the map does not hold are created empty. With `with_stubs`, a seeded README is
    written wherever none exists yet.
    """
    base = Path(folder)
    base.mkdir(parents=True, exist_ok=True)
    _clear_layout(layout, base)
    for pinned in layout.pinned_files:
        target = _ensure_parent(base / pinned)
        if pinned not in files and not target.exists():
            target.write_text('', encoding='utf-8')
    for rel, text in files.items():
        # newline='\n' leaves line endings as given, so CRLF text keeps its CRLF on Windows.
        _ensure_parent(base / clean_relpath(rel)).write_text(text, encoding='utf-8', newline='\n')
    if with_stubs:
        for stub_path, stub_text in layout.readme_stubs:
            target = _ensure_parent(base / stub_path)
            if not target.exists():
                target.write_text(stub_text, encoding='utf-8')
    return base


def pinned_text(layout: EditableLayout, files: FileMap) -> str:
    """The pinned files' text in layout order, separated by one blank line."""
    return '\n\n'.join(files.get(pinned, '') for pinned in layout.pinned_files)
