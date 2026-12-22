"""The real view and source service, with a harmless dummy CLI whose bytes are observed.

No native query runs: the dummy executable is only read and hashed, never started.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import hashlib, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

# Mã server được kiểm
import improvement_trial_selection as selection
import improvement_views as view_module

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_view_sources as sources


DUMMY_CLI_BYTES = b'Synthetic binary observer; never execute'
CHANGED_CLI_BYTES = b'Changed after all ordinary source capture checks'


class ViewSightingTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    def _frozen_service(self):
        frozen = self.views_service()
        self.freeze(frozen)
        return frozen

    def _observe_dummy_cli(self):
        """Have each engine selection also read a dummy CLI file, and hand back its path."""
        # The dummy gets a temp folder of its own. Writing it next to the pinned skill
        # sources would change that folder's ctime on Linux, which reads as a change of
        # skill authority.
        scratch = self.enterContext(tempfile.TemporaryDirectory(prefix='view-runtime-'))
        cli_path = Path(scratch) / 'inert-runtime.exe'
        cli_path.write_bytes(DUMMY_CLI_BYTES)
        original = self.host.selected_engine

        def select_and_read_cli():
            # Fixture pins and frozen bindings are left untouched. This read is extra
            # observation I/O only and cannot make anything natively ready.
            selection._read_binary(cli_path, selection.MAX_BINARY_BYTES)
            return original()

        self.enterContext(
            patch.object(self.host, 'selected_engine', side_effect=select_and_read_cli)
        )
        return cli_path

    def _load_baseline(self, service):
        return service.load_current(self.owner, self.comparison['id'], 'baseline')

    async def test_real_current_view_bounds_all_twelve_nested_binary_observations(self):
        frozen = self._frozen_service()
        cli_path = self._observe_dummy_cli()
        spy = patch.object(selection, '_read_stable', wraps=selection._read_stable)
        with spy as stable_reads:
            view = self._load_baseline(frozen)
        hashed_cli_reads = [
            recorded
            for recorded in stable_reads.call_args_list
            if recorded.args[0] == cli_path and recorded.kwargs.get('digest')
        ]
        self.assertEqual(len(hashed_cli_reads), 2)
        selections = self.host.selected_engine.call_count
        self.assertEqual(selections, 12)
        content_hash = hashlib.sha256(view.content).hexdigest()
        self.assertEqual(content_hash, self.proposal['base_hash'])

    async def test_binary_change_after_last_capture_cannot_escape_as_a_resolved_view(self):
        frozen = self._frozen_service()
        cli_path = self._observe_dummy_cli()
        original_capture = view_module.capture_sources
        passes = []

        def capture_and_edit_cli_on_pass_two(*args, **kwargs):
            captured = original_capture(*args, **kwargs)
            passes.append(None)
            if len(passes) == 2:
                cli_path.write_bytes(CHANGED_CLI_BYTES)
            return captured

        with (
            patch.object(
                view_module, 'capture_sources', side_effect=capture_and_edit_cli_on_pass_two
            ),
            self.assertRaisesRegex(ValueError, 'source_changed'),
        ):
            self._load_baseline(frozen)
        self.assertEqual(len(passes), 2)


if __name__ == '__main__':
    unittest.main()
