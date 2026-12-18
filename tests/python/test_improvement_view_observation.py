"""Real view/source service with an inert synthetic CLI observer; no native query."""

from _paths import ROOT, SERVER  # noqa: F401

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import improvement_trial_selection as selection
import test_improvement_view_sources as sources


class ViewSightingTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    def watch_executable(self):
        # Staging for the runtime must not change the pinned skill-source authority. On Linux the
        # directory ctime moves when a sibling appears after provenance was taken.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='view-runtime-')))
        executable = folder / 'inert-runtime.exe'
        executable.write_bytes(b'Synthetic binary observer; never execute')
        chosen = self.host.selected_engine

        def watch():
            # The fixture keeps its synthetic pin and real frozen bindings; only CLI observation I/O is
            # added, which grants no native readiness.
            selection._read_binary(executable, selection.MAX_BINARY_BYTES)
            return chosen()

        self.enterContext(patch.object(self.host, 'selected_engine', side_effect=watch))
        return executable

    async def test_real_current_view_bounds_all_twelve_nested_binary_observations(self):
        unit = self.views_service()
        self.freeze(unit)
        executable = self.watch_executable()
        with patch.object(selection, '_read_stable', wraps=selection._read_stable) as read:
            settled = unit.load_current(self.owner, self.comparison['id'], 'baseline')
        reads = [
            call
            for call in read.call_args_list
            if call.args[0] == executable and call.kwargs.get('digest')
        ]
        self.assertEqual(len(reads), 2)
        self.assertEqual(self.host.selected_engine.call_count, 12)
        self.assertEqual(hashlib.sha256(settled.content).hexdigest(), self.proposal['base_hash'])

    async def test_binary_change_after_last_capture_cannot_escape_as_a_resolved_view(self):
        unit = self.views_service()
        self.freeze(unit)
        executable = self.watch_executable()
        import improvement_views as views

        capture, invocations = views.capture_sources, 0

        def modified(*args, **kwargs):
            nonlocal invocations
            outcome = capture(*args, **kwargs)
            invocations += 1
            if invocations == 2:
                executable.write_bytes(b'Changed after all ordinary source capture checks')
            return outcome

        with (
            patch.object(views, 'capture_sources', side_effect=modified),
            self.assertRaisesRegex(ValueError, 'source_changed'),
        ):
            unit.load_current(self.owner, self.comparison['id'], 'baseline')
        self.assertEqual(invocations, 2)


if __name__ == '__main__':
    unittest.main()
