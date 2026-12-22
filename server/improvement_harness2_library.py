"""Adopted procedure trees of one domain, stored as ordinary folders.

On disk, inside `<root>/<domain folder>/`:

    INDEX.md                         a section per entry, regenerated from disk after each change
    harnesses/<task slug>/harness/   the adopted tree, surface files only
    harnesses/<task slug>/EXPERIENCE.md
                                     the reason for adopting it and the lesson worth reusing

Nothing is stored without a usable lesson, and nothing is stored when the tree or the lesson
repeats a grader's verdict.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from improvement_harness2_context import assert_tree_has_no_grader_verdicts as _refuse_graded
from improvement_harness2_tree import SurfaceSpec, Tree, always_on_text, read_tree, write_tree

# Kept as an escape so this source holds no long dash, while the written files still do.
_DASH = '\u2014'
_MUST_HAVE = ('cue', 'lesson', 'evidence')
_LESSON_ORDER = _MUST_HAVE + ('confidence',)
_LEADING_KINDS = ('skills', 'sub_agents', 'scripts')
_SEPARATOR_RUN = re.compile(r'\s*[/\\]\s*')
_INTRO = ' '.join((
    'Every entry below is a past task from this same domain whose harness was adopted.',
    'It keeps the complete component tree and the reason it was picked.',
    'Scan this list first, then open only the entries that fit the task at hand.',
))
_EMPTY_NOTE = f'_(empty {_DASH} this is the first task in this domain)_'


def slug(task_id: str) -> str:
    """Folder name of a task: `/` is written as `__`."""
    return task_id.replace('/', '__')


def has_experience(experience: dict | None) -> bool:
    """True only for a dict whose cue, lesson and evidence are all strings with visible text."""
    if not isinstance(experience, dict):
        return False
    return all(
        isinstance(experience.get(key), str) and bool(experience[key].strip())
        for key in _MUST_HAVE
    )


def domain_dir(domain: str) -> str:
    """One flat folder name for a domain.

    Any slash or backslash, together with the spaces around it, is written as `__`; the result
    is trimmed and falls back to `unknown` when nothing is left.
    """
    flat = _SEPARATOR_RUN.sub('__', domain).strip()
    return flat if flat else 'unknown'


def _stored_value(notes: Path, key: str) -> str:
    """Text after the `- **key**:` bullet of a saved EXPERIENCE.md ('' when missing)."""
    if not notes.is_file():
        return ''
    marker = f'- **{key}**:'
    for row in notes.read_text(encoding='utf-8', errors='replace').splitlines():
        if row.startswith(marker):
            return row.split(':', 1)[1].strip()
    return ''


def _bucket(surface: SurfaceSpec, rel: str) -> str | None:
    """The component group a path is counted in, or None for always-on and other files."""
    checks = (
        ('skills', rel.startswith(f'{surface.skill_dir}/') and rel.endswith('SKILL.md')),
        ('sub_agents', rel.startswith('sub_agents/')),
        ('scripts', rel.startswith('scripts/')),
        ('plugins', surface.plugin_dir is not None and rel.startswith(f'{surface.plugin_dir}/')),
        ('hooks', rel == surface.hooks_file),
    )
    return next((kind for kind, hit in checks if hit), None)


def _census(surface: SurfaceSpec, tree: Tree) -> str:
    """What a tree contains in one line, like `2 skills, 1 scripts; 0 always-on chars`."""
    # Skills, sub-agents and scripts come first; plugins and hooks follow as they are first seen.
    tally = {kind: 0 for kind in _LEADING_KINDS}
    for rel in tree:
        kind = _bucket(surface, rel)
        if kind is not None:
            tally[kind] = tally.get(kind, 0) + 1
    present = ', '.join(f'{count} {kind}' for kind, count in tally.items() if count)
    size = len(always_on_text(surface, tree))
    return f'{present or "always-on edits only"}; {size:,} always-on chars'


def _notes_text(
    task_id: str, census: str, why: str, label: str, run_id: str, experience: dict
) -> str:
    """The EXPERIENCE.md body: header lines, then the reason, edits and lesson sections."""
    adopted = f'- adopted: `{label}`' + (f'  (run `{run_id}`)' if run_id else '')
    blocks = [[f'# {task_id}', '', adopted, f'- components: {census}']]
    reason = why.strip()
    if reason:
        blocks.append(['## Why this was chosen', reason])
    if experience.get('edits'):
        blocks.append(['## What each edit did', str(experience['edits']).strip()])
    if experience.get('lesson'):
        bullets = [
            f'- **{key}**: {str(experience[key]).strip()}'
            for key in _LESSON_ORDER
            if experience.get(key)
        ]
        blocks.append(['## Transferable lesson', *bullets])
    return '\n\n'.join('\n'.join(block) for block in blocks) + '\n'


@dataclass
class Library:
    """One run's library for one domain: consulted before a task, grown after it."""

    root: Path
    domain: str
    surface: SurfaceSpec

    @property
    def dir(self) -> Path:
        # One subfolder per domain under the run root.
        return Path(self.root).joinpath(domain_dir(self.domain))

    @property
    def index(self) -> Path:
        return self.dir / 'INDEX.md'

    def _shelf(self) -> Path:
        return self.dir / 'harnesses'

    def entry_dir(self, task_id: str) -> Path:
        return self._shelf() / slug(task_id)

    def exists(self) -> bool:
        """Whether this domain has an INDEX.md yet."""
        return self.index.is_file()

    def context_dir(self) -> Path | None:
        """The domain folder for an improver session; None until a lesson has been stored."""
        has_lesson = self.exists() and next(self.dir.rglob('EXPERIENCE.md'), None) is not None
        return self.dir if has_lesson else None

    def entries(self) -> list[str]:
        """Names of the stored entry folders in sorted order."""
        shelf = self._shelf()
        if not shelf.is_dir():
            return []
        return sorted(item.name for item in shelf.iterdir() if item.is_dir())

    def tree_of(self, task_id: str) -> Tree:
        return read_tree(self.surface, self.entry_dir(task_id) / 'harness')

    def forget(self, task_ids: Sequence[str]) -> None:
        """Delete the entries of these tasks, then rebuild the index; absent ids are ignored."""
        doomed = [self.entry_dir(task_id) for task_id in task_ids]
        doomed = [folder for folder in doomed if folder.is_dir()]
        for folder in doomed:
            shutil.rmtree(folder, ignore_errors=True)
        if doomed:
            self.rebuild_index()

    def retain(self, task_ids: Sequence[str]) -> None:
        """Drop every entry except those of these tasks (the tasks that came earlier)."""
        keep = {slug(task_id) for task_id in task_ids}
        self.forget([name for name in self.entries() if name not in keep])

    def add(
        self,
        task_id: str,
        harness: Tree,
        *,
        why: str = '',
        label: str = '',
        run_id: str = '',
        experience: dict | None = None,
    ) -> Path | None:
        """Save an adopted tree with its reason and lesson, then rebuild the index.

        Returns None, storing nothing, when there is no usable lesson. A grader verdict found in
        the tree or the lesson raises ValueError before anything is written.
        """
        if not has_experience(experience):
            return None
        # Both checks run before the first write, so a refused entry leaves no trace on disk.
        _refuse_graded(harness)
        _refuse_graded({'EXPERIENCE.md': str(experience) + why})
        entry = self.entry_dir(task_id)
        tree_home = entry / 'harness'
        if tree_home.exists():
            shutil.rmtree(tree_home, ignore_errors=True)
        tree_home.mkdir(parents=True, exist_ok=True)
        write_tree(self.surface, harness, tree_home, stubs=False)
        lines = _notes_text(task_id, _census(self.surface, harness), why, label, run_id, experience)
        (entry / 'EXPERIENCE.md').write_text(lines, encoding='utf-8')
        self.rebuild_index()
        return entry

    def _section(self, name: str) -> str:
        """The INDEX.md section of one entry, ending in a blank line."""
        entry = self._shelf() / name
        census = _census(self.surface, read_tree(self.surface, entry / 'harness'))
        place = f'harnesses/{name}'
        rows = [
            f'## `{place}/`',
            f'- harness: `{place}/harness/` {_DASH} {census}',
            f'- why:     `{place}/EXPERIENCE.md`',
        ]
        cue = _stored_value(entry / 'EXPERIENCE.md', 'cue')
        if cue:
            rows.append(f'- cue:     {cue}')
        return '\n'.join(rows) + '\n'

    def rebuild_index(self) -> Path:
        """Regenerate INDEX.md from the entry folders and return where it was written."""
        names = self.entries()
        head = f'# Library {_DASH} {self.domain}\n\n{_INTRO}\n\n'
        body = '\n'.join(self._section(name) for name in names) if names else _EMPTY_NOTE
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index.write_text(head + body, encoding='utf-8')
        return self.index
