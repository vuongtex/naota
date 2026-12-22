"""An unscoped lazy skill lookup lets a registry storage error through to its caller.

When the skill registry cannot be read, the adaptive context falls back to the older skill
router, and it learns about the failure only through the exception. Turning a short-lived
`database is locked` into an empty answer would leave that turn with no skill index at all.
Lookups bound to a task scope are allowed to answer empty instead, because they never touch the
registry file.
"""

import _paths  # noqa: F401 - puts server/ on sys.path

import sqlite3
import tempfile
import unittest
from pathlib import Path

from lazy_skill_runtime import LazySkillSource


def _busy_database(*_args, **_kwargs):
    raise sqlite3.OperationalError('database is locked')


class BusyRegistry:
    """A registry whose SQLite file another writer is holding: every read fails."""

    def __getattr__(self, name):
        if name in ('refresh_skills', 'revision', 'search'):
            return _busy_database
        raise AttributeError(name)


def _brain_with_one_skill(folder: str) -> str:
    skill_file = Path(folder) / 'skills' / 'report' / 'SKILL.md'
    skill_file.parent.mkdir(parents=True)
    skill_file.write_text(
        '---\nname: report\ndescription: Monthly report\n---\nBody.\n', encoding='utf-8'
    )
    return folder


class RegistryErrorReachesCaller(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.brain = _brain_with_one_skill(folder.name)

    def test_busy_registry_raises_so_the_old_router_takes_over(self) -> None:
        lookup = LazySkillSource(BusyRegistry())
        with self.assertRaises(sqlite3.Error) as caught:
            lookup.resolve(self.brain, 'use the report skill')
        self.assertIn('locked', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
