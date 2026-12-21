"""Symlink ancestry check versus the per-OS test temp folder.

Improvement assets are rejected when a folder above them is a symlink. macOS keeps its temp
folder under /var, itself a link to /private/var, which is why `_paths` resolves that folder
before any test starts. A file under the resolved folder must be accepted, while a link we
create ourselves must still cause a rejection.
"""

from _paths import ROOT, SERVER  # noqa: F401

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from improvement_blobs import AssetUnavailable, check_ancestry


class AncestryLinkTests(unittest.TestCase):
    def scratch_dir(self):
        holder = TemporaryDirectory(prefix='syslink-')
        self.addCleanup(holder.cleanup)
        return Path(holder.name)

    def test_a_file_under_the_resolved_temp_folder_passes(self):
        check_ancestry(self.scratch_dir() / 'brain' / 'file.md')

    @unittest.skipIf(os.name == 'nt', 'symlinks need extra rights on Windows')
    def test_a_file_behind_a_planted_symlink_is_refused(self):
        root = self.scratch_dir()
        target = root / 'real'
        target.mkdir()
        alias = root / 'link'
        alias.symlink_to(target, target_is_directory=True)
        self.assertRaises(AssetUnavailable, check_ancestry, alias / 'file.md')


if __name__ == '__main__':
    unittest.main()
