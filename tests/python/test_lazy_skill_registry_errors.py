"""Registry failures must surface when a lazy skill lookup has no
task scope.

The adaptive context treats a raised exception as the signal to
fall back to the old skill router. If a transient `database is
locked` were turned into an empty selection, the whole skill
index would vanish for that turn. Only a lookup bound to a task
scope may answer with an empty result on storage errors (and
then it never reads the disk).
"""

import _paths  # noqa: F401

import sqlite3
import tempfile
import unittest
from pathlib import Path

from lazy_skill_runtime import LazySkillSource


class _AlwaysLockedRegistry:
    """Registry stub whose every call fails as if SQLite were busy."""

    def _locked(self, *args, **kwargs) -> None:
        raise sqlite3.OperationalError('database is locked')

    refresh_skills = revision = search = _locked


class UnboundLookupErrorTests(unittest.TestCase):
    def test_unbound_catalog_reg_error_propagates_for_old_style_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as workdir:
            skill_file = Path(workdir) / 'skills' / 'report' / 'SKILL.md'
            skill_file.parent.mkdir(parents=True)
            skill_file.write_text(
                '---\nname: report\ndescription: Monthly report\n---\nBody.\n', encoding='utf-8'
            )
            source = LazySkillSource(_AlwaysLockedRegistry())
            with self.assertRaises(sqlite3.Error):
                source.resolve(workdir, 'use the report skill')


if __name__ == '__main__':
    unittest.main()
