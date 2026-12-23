"""Restore points for the chat turns of Claude Code, Codex, Grok Build and Antigravity.

The engines Naota runs through its own file tools take a point right before the first change of a
turn (mcp_hub, coding_checkpoint). A CLI engine changes files with tools of its own, so there is no
such moment to hook into. Here the folders are captured while the CLI is starting, and the answer
does not wait for it: a point is kept only when it was complete before the first tool that can
change something, and only when the turn did change something. A folder captured for the first time
may take longer than that; the turn then has no point, and the next one is quick.
"""

from __future__ import annotations

import asyncio
import contextlib
import sys

# Tools of the four CLIs that only look. Any other name counts as one that may change files.
_LOOKING = frozenset(
    'read read_file view view_file cat grep grep_search glob list ls list_dir list_files file_search '
    'codebase_search webfetch websearch web_fetch web_search google_web_search todowrite update_plan '
    'toolsearch exitplanmode'.split()
)


def may_change(tool_name: str) -> bool:
    return str(tool_name or '').strip().lower() not in _LOOKING


class CliRestorePoint:
    """The points of one turn. Every call is safe to make: a failure only means there is no point."""

    def __init__(self, sid: str, roots):
        self.sid = str(sid or '')
        self.roots = [str(root) for root in roots or ()]
        self.changing = False  # a tool that may change files was seen
        self._capture = None
        self._points = None  # keeps the captured folders as points, once such a tool starts

    def start(self) -> None:
        if self.sid and self.roots:
            self._capture = asyncio.create_task(asyncio.to_thread(self._take))

    def saw_tool(self, name: str) -> None:
        if self._capture is None or self.changing or not may_change(name):
            return
        self.changing = True
        # Not complete yet: it may already hold files this tool changed, so it proves nothing.
        if self._capture.done():
            self._points = asyncio.create_task(asyncio.to_thread(self._keep, self._capture.result()))

    def finish(self):
        """The engine is done. Gives the task that settles the points; nobody has to wait for it."""
        if self.changing:
            _activity(self.sid)  # now, before anything else touches the files
        if self._points is None:
            return None
        return asyncio.create_task(self._settle())

    async def _settle(self) -> None:
        points = await self._points
        await asyncio.to_thread(self._drop_unchanged, points)

    def _take(self) -> list:
        """Runs on a thread: one snapshot for each folder that can have one."""
        taken = []
        for root in self.roots:
            with _reported():
                import coding_checkpoint

                taken.append(coding_checkpoint.snapshot(root))
        return taken

    def _keep(self, taken: list) -> list:
        points = []
        for snap in taken:
            with _reported():
                import coding_checkpoint

                label = coding_checkpoint.chu('trước lượt này', 'before this turn')
                points.append((snap, coding_checkpoint.keep(self.sid, snap, label)['id']))
        return points

    def _drop_unchanged(self, points: list) -> None:
        for snap, point_id in points:
            with _reported():
                import coding_checkpoint

                if coding_checkpoint.unchanged(snap):
                    coding_checkpoint.discard(self.sid, point_id)


@contextlib.contextmanager
def _reported():
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - a missing restore point never breaks a turn
        print(f'[cli restore point] {type(exc).__name__}: {exc}', file=sys.stderr)


def _activity(sid: str) -> None:
    with contextlib.suppress(Exception):
        import coding_checkpoint

        coding_checkpoint.ghi_nhan_hoat_dong(sid)
