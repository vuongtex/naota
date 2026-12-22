"""A per-domain shelf of adopted procedures, each kept with the lesson that justified it.

Layout under `<root>/<domain folder>/` (these names are stored data, readers depend on them):

    INDEX.md                          one section per entry, rewritten after every change
    harnesses/<entry>/harness/        the adopted files, layout files only
    harnesses/<entry>/EXPERIENCE.md   why it was adopted and the lesson to carry over

An entry is only stored with a usable lesson, and never when its files or its lesson quote a
grader's verdict.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from improvement_surface_tree import EditableLayout, FileMap, load_files, pinned_text, save_files
from improvement_verdict_guard import refuse_grader_verdicts

# The stored text uses a long dash; it is spelled as an escape so this source has none.
_LONG_DASH = '\u2014'
# Keys a lesson must fill with visible text, then the optional key shown after them.
_REQUIRED_KEYS = ('cue', 'lesson', 'evidence')
_SHOWN_KEYS = (*_REQUIRED_KEYS, 'confidence')
_ENTRIES_FOLDER = 'harnesses'
_FILES_FOLDER = 'harness'
_NOTES_FILE = 'EXPERIENCE.md'
_INDEX_FILE = 'INDEX.md'
_SLASH_WITH_SPACES = re.compile(r'\s*[/\\]\s*')
_INDEX_PREAMBLE = (
    'Every entry below is a past task from this same domain whose harness was adopted. It keeps'
    ' the complete component tree and the reason it was picked. Scan this list first, then open'
    ' only the entries that fit the task at hand.'
)
_INDEX_WHEN_EMPTY = '_(empty ' + _LONG_DASH + ' this is the first task in this domain)_'


def folder_slug(task_id: str) -> str:
    """The entry folder name for a task id (each `/` becomes `__`)."""
    return '__'.join(task_id.split('/'))


def lesson_is_usable(lesson: dict | None) -> bool:
    """True for a dict whose cue, lesson and evidence are strings that are not blank."""
    if not isinstance(lesson, dict):
        return False
    for key in _REQUIRED_KEYS:
        value = lesson.get(key)
        if not isinstance(value, str) or not value.strip():
            return False
    return True


def domain_folder(domain: str) -> str:
    """A single folder name for a domain, `unknown` when nothing usable is left.

    Every slash or backslash, with any spaces around it, turns into `__`.
    """
    return _SLASH_WITH_SPACES.sub('__', domain).strip() or 'unknown'


def _notes_field(notes: Path, key: str) -> str:
    """The value of the `- **key**:` line in a stored EXPERIENCE.md, or ''."""
    if not notes.is_file():
        return ''
    lead = f'- **{key}**:'
    text = notes.read_text(encoding='utf-8', errors='replace')
    found = next((line for line in text.splitlines() if line.startswith(lead)), None)
    return '' if found is None else found[len(lead):].strip()


def _kind_of(layout: EditableLayout, rel: str) -> str | None:
    """Which counted group a path falls in; None for pinned files and everything else."""
    if rel.startswith(layout.skills_root + '/') and rel.endswith('SKILL.md'):
        return 'skills'
    for group in ('sub_agents', 'scripts'):
        if rel.startswith(group + '/'):
            return group
    if layout.plugins_root is not None and rel.startswith(layout.plugins_root + '/'):
        return 'plugins'
    if rel == layout.hooks_path:
        return 'hooks'
    return None


def _summary(layout: EditableLayout, files: FileMap) -> str:
    """A one-line count of a file map, e.g. `2 skills, 1 scripts; 0 always-on chars`."""
    # Skills, sub-agents and scripts are listed first; plugins and hooks join when first met.
    counts = dict.fromkeys(('skills', 'sub_agents', 'scripts'), 0)
    for rel in files:
        kind = _kind_of(layout, rel)
        if kind is not None:
            counts[kind] = counts.get(kind, 0) + 1
    parts = [f'{number} {kind}' for kind, number in counts.items() if number]
    listed = ', '.join(parts) if parts else 'always-on edits only'
    return f'{listed}; {len(pinned_text(layout, files)):,} always-on chars'


def _notes_body(
    task_id: str, summary: str, why: str, label: str, run_id: str, lesson: dict
) -> str:
    """The text of EXPERIENCE.md: a header, then reason, edits and lesson when present."""
    run_note = f'  (run `{run_id}`)' if run_id else ''
    sections = [f'# {task_id}\n\n- adopted: `{label}`{run_note}\n- components: {summary}']
    if why.strip():
        sections.append('## Why this was chosen\n' + why.strip())
    if lesson.get('edits'):
        sections.append('## What each edit did\n' + str(lesson['edits']).strip())
    if lesson.get('lesson'):
        shown = [key for key in _SHOWN_KEYS if lesson.get(key)]
        rows = [f'- **{key}**: {str(lesson[key]).strip()}' for key in shown]
        sections.append('\n'.join(['## Transferable lesson', *rows]))
    return '\n\n'.join(sections) + '\n'


def _remove_folders(folders: Iterable[Path]) -> bool:
    """Delete each folder, quietly; True when there was at least one."""
    removed = False
    for folder in folders:
        shutil.rmtree(folder, ignore_errors=True)
        removed = True
    return removed


@dataclass
class ExperienceShelf:
    """The adopted procedures of one domain in one run: read before a task, extended after."""

    root: Path
    domain: str
    layout: EditableLayout

    @property
    def home(self) -> Path:
        """The domain's own folder below the run root."""
        return Path(self.root) / domain_folder(self.domain)

    @property
    def index_path(self) -> Path:
        return self.home / _INDEX_FILE

    def entry_path(self, task_id: str) -> Path:
        return self.home / _ENTRIES_FOLDER / folder_slug(task_id)

    def has_index(self) -> bool:
        """Whether INDEX.md has been written for this domain."""
        return self.index_path.is_file()

    def improver_dir(self) -> Path | None:
        """The domain folder to hand an improver, or None while no lesson is stored."""
        if not self.has_index():
            return None
        stored = next(self.home.rglob(_NOTES_FILE), None)
        return None if stored is None else self.home

    def entry_names(self) -> list[str]:
        """Sorted names of the entry folders on disk."""
        entries = self.home / _ENTRIES_FOLDER
        if not entries.is_dir():
            return []
        return sorted(node.name for node in entries.iterdir() if node.is_dir())

    def entry_files(self, task_id: str) -> FileMap:
        return load_files(self.layout, self.entry_path(task_id) / _FILES_FOLDER)

    def drop(self, task_ids: Sequence[str]) -> None:
        """Remove the entries of these tasks and refresh the index; unknown ids are skipped."""
        present = [path for path in map(self.entry_path, task_ids) if path.is_dir()]
        if _remove_folders(present):
            self.write_index()

    def keep_only(self, task_ids: Sequence[str]) -> None:
        """Remove every entry except those of the given (earlier) tasks."""
        wanted = set(map(folder_slug, task_ids))
        self.drop([name for name in self.entry_names() if name not in wanted])

    def store(
        self,
        task_id: str,
        harness: FileMap,
        *,
        why: str = '',
        label: str = '',
        run_id: str = '',
        experience: dict | None = None,
    ) -> Path | None:
        """Keep an adopted file map with its reason and lesson, then refresh the index.

        Without a usable lesson nothing is stored and None comes back. A grader verdict in the
        files or the lesson raises ValueError, and both are checked before any write happens.
        """
        if not lesson_is_usable(experience):
            return None
        refuse_grader_verdicts(harness)
        refuse_grader_verdicts({_NOTES_FILE: str(experience) + why})
        entry = self.entry_path(task_id)
        files_home = entry / _FILES_FOLDER
        if files_home.exists():
            shutil.rmtree(files_home, ignore_errors=True)
        files_home.mkdir(parents=True, exist_ok=True)
        save_files(self.layout, harness, files_home, with_stubs=False)
        body = _notes_body(task_id, _summary(self.layout, harness), why, label, run_id, experience)
        (entry / _NOTES_FILE).write_text(body, encoding='utf-8')
        self.write_index()
        return entry

    def _index_section(self, name: str) -> str:
        """One entry's part of INDEX.md, ending with a newline."""
        entry = self.home / _ENTRIES_FOLDER / name
        summary = _summary(self.layout, load_files(self.layout, entry / _FILES_FOLDER))
        where = f'{_ENTRIES_FOLDER}/{name}'
        lines = [
            f'## `{where}/`',
            f'- harness: `{where}/{_FILES_FOLDER}/` {_LONG_DASH} {summary}',
            f'- why:     `{where}/{_NOTES_FILE}`',
        ]
        cue = _notes_field(entry / _NOTES_FILE, 'cue')
        if cue:
            lines.append(f'- cue:     {cue}')
        return '\n'.join(lines) + '\n'

    def write_index(self) -> Path:
        """Rewrite INDEX.md from the entries on disk; returns its path."""
        names = self.entry_names()
        title = f'# Library {_LONG_DASH} {self.domain}\n\n{_INDEX_PREAMBLE}\n\n'
        listing = '\n'.join(map(self._index_section, names)) if names else _INDEX_WHEN_EMPTY
        self.home.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(title + listing, encoding='utf-8')
        return self.index_path
