"""A per-domain library of adopted procedure trees, kept as plain folders on disk.

Layout under `<root>/<domain folder>/`:

    INDEX.md                         one section per stored entry, rebuilt from disk every time
    harnesses/<task slug>/harness/   the full adopted tree (surface files only)
    harnesses/<task slug>/EXPERIENCE.md
                                     why it was adopted and the lesson to carry forward

An entry is only stored when it comes with a usable lesson, and never when the tree or the
lesson quotes a grader's verdict.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import improvement_harness2_context as context
import improvement_harness2_tree as harness_tree
from improvement_harness2_tree import SurfaceSpec

# Written as an escape so the source carries no long dash; the generated text keeps it.
_DASH = '\u2014'
_REQUIRED_LESSON_KEYS = ('cue', 'lesson', 'evidence')
_LESSON_KEYS = ('cue', 'lesson', 'evidence', 'confidence')
_INDEX_INTRO = (
    'Every entry below is a past task from this same domain whose harness was adopted. It keeps '
    'the complete component tree and the reason it was picked. Scan this list first, then open '
    'only the entries that fit the task at hand.'
)


def slug(task_id: str) -> str:
    """The folder name for a task id: each `/` becomes `__`."""
    return task_id.replace('/', '__')


def has_experience(experience: dict | None) -> bool:
    """A lesson counts only when cue, lesson and evidence are all non-blank strings."""
    if not isinstance(experience, dict):
        return False
    for key in _REQUIRED_LESSON_KEYS:
        value = experience.get(key)
        if not isinstance(value, str) or not value.strip():
            return False
    return True


def domain_dir(domain: str) -> str:
    """A single folder name for a domain, never a nested path.

    Each slash or backslash, with any spaces around it, turns into `__`; a domain without one
    stays as it is (only trimmed). A blank result becomes `unknown`.
    """
    return re.sub(r'\s*[/\\]\s*', '__', domain).strip() or 'unknown'


def _lesson_line(name: str, path: Path) -> str:
    """The value of the `- **name**:` line in a stored EXPERIENCE.md, or '' when absent."""
    if not path.is_file():
        return ''
    prefix = f'- **{name}**:'
    text = path.read_text(encoding='utf-8', errors='replace')
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.partition(':')[2].strip()
    return ''


def _component_kind(surface: SurfaceSpec, rel: str) -> str | None:
    """Which component bucket a path counts toward, if any."""
    if rel.startswith(surface.skill_dir + '/') and rel.endswith('SKILL.md'):
        return 'skills'
    if rel.startswith('sub_agents/'):
        return 'sub_agents'
    if rel.startswith('scripts/'):
        return 'scripts'
    if surface.plugin_dir is not None and rel.startswith(surface.plugin_dir + '/'):
        return 'plugins'
    if rel == surface.hooks_file:
        return 'hooks'
    return None


def _inventory(surface: SurfaceSpec, tree: harness_tree.Tree) -> str:
    """A one-line count of what the tree holds, e.g. `2 skills, 1 scripts; 0 always-on chars`."""
    # The first three buckets always lead; plugins and hooks follow in the order first met.
    counts = dict.fromkeys(('skills', 'sub_agents', 'scripts'), 0)
    for rel in tree:
        kind = _component_kind(surface, rel)
        if kind is not None:
            counts[kind] = counts.get(kind, 0) + 1
    parts = [f'{number} {kind}' for kind, number in counts.items() if number]
    summary = ', '.join(parts) if parts else 'always-on edits only'
    chars = len(harness_tree.always_on_text(surface, tree))
    return f'{summary}; {chars:,} always-on chars'


def _experience_markdown(
    task_id: str, inventory: str, why: str, label: str, run_id: str, experience: dict
) -> str:
    run_note = f'  (run `{run_id}`)' if run_id else ''
    out = [f'# {task_id}', '', f'- adopted: `{label}`{run_note}', f'- components: {inventory}', '']
    sections = []
    if why.strip():
        sections.append(('Why this was chosen', [why.strip()]))
    if experience.get('edits'):
        sections.append(('What each edit did', [str(experience['edits']).strip()]))
    if experience.get('lesson'):
        bullets = [
            f'- **{key}**: {str(experience[key]).strip()}'
            for key in _LESSON_KEYS
            if experience.get(key)
        ]
        sections.append(('Transferable lesson', bullets))
    for title, body in sections:
        out += [f'## {title}', *body, '']
    return '\n'.join(out)


@dataclass
class Library:
    """The library of one (run, domain): read before each task, extended after it."""

    root: Path
    domain: str
    surface: SurfaceSpec

    @property
    def dir(self) -> Path:
        return Path(self.root) / domain_dir(self.domain)

    @property
    def index(self) -> Path:
        return self.dir / 'INDEX.md'

    @property
    def _entries_root(self) -> Path:
        return self.dir / 'harnesses'

    def entry_dir(self, task_id: str) -> Path:
        return self._entries_root / slug(task_id)

    def exists(self) -> bool:
        return self.index.is_file()

    def context_dir(self) -> Path | None:
        """The folder to hand an improver session, or None while no lesson is stored yet."""
        if not self.exists():
            return None
        has_lesson = next(self.dir.rglob('EXPERIENCE.md'), None) is not None
        return self.dir if has_lesson else None

    def entries(self) -> list[str]:
        """Stored entry folder names, sorted."""
        folder = self._entries_root
        if not folder.is_dir():
            return []
        return sorted(child.name for child in folder.iterdir() if child.is_dir())

    def tree_of(self, task_id: str) -> harness_tree.Tree:
        return harness_tree.read_tree(self.surface, self.entry_dir(task_id) / 'harness')

    def forget(self, task_ids: Sequence[str]) -> None:
        """Remove these tasks' entries and rebuild the index; unknown ids are skipped."""
        changed = False
        for folder in map(self.entry_dir, task_ids):
            if folder.is_dir():
                shutil.rmtree(folder, ignore_errors=True)
                changed = True
        if changed:
            self.rebuild_index()

    def retain(self, task_ids: Sequence[str]) -> None:
        """Keep only the entries for these tasks (the ones before the current task)."""
        wanted = set(map(slug, task_ids))
        self.forget([name for name in self.entries() if name not in wanted])

    def add(
        self,
        task_id: str,
        harness: harness_tree.Tree,
        *,
        why: str = '',
        label: str = '',
        run_id: str = '',
        experience: dict | None = None,
    ) -> Path | None:
        """Store one adopted tree with the reason and lesson, then rebuild the index.

        Without a usable lesson nothing is stored and None comes back. A grader verdict in the
        tree or in the lesson raises before any file is touched.
        """
        if not has_experience(experience):
            return None
        context.assert_tree_has_no_grader_verdicts(harness)
        context.assert_tree_has_no_grader_verdicts({'EXPERIENCE.md': str(experience) + why})
        entry = self.entry_dir(task_id)
        tree_folder = entry / 'harness'
        shutil.rmtree(tree_folder, ignore_errors=True)
        tree_folder.mkdir(parents=True, exist_ok=True)
        harness_tree.write_tree(self.surface, harness, tree_folder, stubs=False)
        notes = _experience_markdown(
            task_id, _inventory(self.surface, harness), why, label, run_id, experience
        )
        (entry / 'EXPERIENCE.md').write_text(notes, encoding='utf-8')
        self.rebuild_index()
        return entry

    def _index_section(self, name: str) -> list[str]:
        entry = self._entries_root / name
        tree = harness_tree.read_tree(self.surface, entry / 'harness')
        cue = _lesson_line('cue', entry / 'EXPERIENCE.md')
        where = f'harnesses/{name}'
        section = [
            f'## `{where}/`',
            f'- harness: `{where}/harness/` {_DASH} {_inventory(self.surface, tree)}',
            f'- why:     `{where}/EXPERIENCE.md`',
        ]
        if cue:
            section.append(f'- cue:     {cue}')
        return [*section, '']

    def rebuild_index(self) -> Path:
        """Write INDEX.md again from the entries on disk and return its path."""
        lines = [f'# Library {_DASH} {self.domain}', '', _INDEX_INTRO, '']
        names = self.entries()
        if not names:
            lines.append(f'_(empty {_DASH} this is the first task in this domain)_')
        for name in names:
            lines += self._index_section(name)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index.write_text('\n'.join(lines), encoding='utf-8')
        return self.index
