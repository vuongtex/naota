"""Restore points for chats that work in an attached folder with Claude Code, Codex, Grok Build or
Antigravity.

The engines Naota runs through its own file tools take a point right before the first change of a
turn (mcp_hub, coding_checkpoint). A CLI engine changes files with tools of its own and tells about
it afterwards, sometimes not at all, so no event can prove that a point is older than the first
edit. The one sure moment is before the CLI gets the message: the turn waits for the capture there,
for `WAIT_S` seconds at most. A folder that is too heavy, or not captured in time, gets NO point and
the chat says so; a late capture is thrown away, never offered.

Only the attached folders are captured, never the brain of an ordinary chat.

After the turn the changed files are sorted. A file that an edit named, or a command mentioned, and
that nobody touched after that, counts as Naota's. Any other file that changed meanwhile may be the
owner's own work: a safe Undo leaves it alone and says why.
"""

from __future__ import annotations

import asyncio
import contextlib
import fnmatch
import json
import re
import sys
from pathlib import Path

import localefmt

WAIT_S = 5.0  # what a turn may wait before its first word
MAX_FOLDER_MB = 300  # heavier folders cost every turn too much, and fill the store

# Tools of the four CLIs that only look. Any other name counts as one that may change files.
_LOOKING = frozenset(
    'read read_file view view_file cat grep grep_search glob list ls list_dir list_files file_search '
    'codebase_search webfetch websearch web_fetch web_search google_web_search todowrite update_plan '
    'toolsearch exitplanmode'.split()
)
_PATH_FIELD = re.compile(r'(?:^|_)(?:path|paths|file|files|filename|filepath)$|path$', re.I)
_HUMP = re.compile(r'(?<=[a-z])(?=[A-Z])')
_COMMAND_FIELD = re.compile(r'^(?:command|cmd|script|code|input|command_?line)$', re.I)
_WORD_BREAK = re.compile(r'[\s\'"`;|&()<>=,\[\]{}]+')
_FINISHED = frozenset({'tool_result', 'text', 'final', 'error'})

_SAID_HEAVY: dict = {}  # chats that were told their folder is too heavy


def _not_this_turn() -> str:
    return localefmt.chu('⚠ Lượt này không hoàn tác được.', '⚠ This turn cannot be undone.')


class CliRestorePoint:
    """The points of one turn. Every call is safe to make: a failure only means there is no point."""

    def __init__(self, sid: str, roots):
        self.sid = str(sid or '')
        self.roots = [str(root) for root in roots or ()]
        self.points: list = []  # [(snapshot, point id)]
        self._store_full = False
        self._named: set = set()  # paths an edit named, as written
        self._waiting: set = set()  # those not looked at since the edit
        self._words: set = set()  # words of the commands that ran
        self._blobs: dict = {}  # resolved path -> git blob id right after Naota's last edit

    # ---- before the CLI starts

    async def before(self) -> str:
        """Capture the folders. Gives '' or a line for the chat: no undo here. Never raises."""
        if not (self.sid and self.roots):
            return ''
        capture = asyncio.create_task(asyncio.to_thread(self._take))
        done, _late = await asyncio.wait({capture}, timeout=WAIT_S)
        if not done:
            capture.add_done_callback(lambda task: task.exception())  # its result is of no use now
            return _not_this_turn()
        taken, problem = capture.result()
        if problem == 'heavy':
            # True for every turn of this chat: said once, not under every message.
            said, _SAID_HEAVY[self.sid] = self.sid in _SAID_HEAVY, True
            return '' if said else localefmt.chu(
                '⚠ Thư mục quá nặng, chat này không hoàn tác được.',
                '⚠ The folder is too large, this chat cannot be undone.',
            )
        if problem:
            return _not_this_turn()
        await asyncio.to_thread(self._list, taken)
        return ''

    def _take(self) -> tuple:
        import coding_checkpoint

        taken, problem = [], ''
        for root in self.roots:
            try:
                taken.append(coding_checkpoint.snapshot(root, MAX_FOLDER_MB))
            except Exception as exc:  # noqa: BLE001 - one folder without a point: say so, go on
                self._store_full = coding_checkpoint._store_mb() > coding_checkpoint.KHO_TOI_DA_MB
                heavy = isinstance(exc, coding_checkpoint.TooHeavy)
                problem = problem or ('heavy' if heavy else 'failed')
                if not heavy:
                    print(f'[cli restore point] {root}: {exc}', file=sys.stderr)
        return taken, problem

    def _list(self, taken: list) -> None:
        import coding_checkpoint

        for snap in taken:
            with _reported():
                label = coding_checkpoint.chu('trước lượt này', 'before this turn')
                self.points.append((snap, coding_checkpoint.keep(self.sid, snap, label)['id']))

    # ---- while it works

    async def note(self, event: dict) -> None:
        """Learn from an engine event which files Naota changes."""
        if not self.points:
            return
        with _reported():
            kind = str(event.get('type') or '')
            item = event.get('item') if isinstance(event.get('item'), dict) else {}
            if kind in _FINISHED or kind == 'item' or (kind == 'tool_call' and item):
                # Codex reports an edit when it is done, so that very event is noted first.
                self._learn(event, item)
                if self._waiting:
                    await asyncio.to_thread(self._see)
            else:
                self._learn(event, item)

    def _learn(self, event: dict, item: dict) -> None:
        name = str(event.get('name') or item.get('type') or '').strip().lower()
        if name in _LOOKING:
            return
        for payload in (event.get('input'), event.get('arguments'), item):
            self._walk(payload, 0)

    def _walk(self, payload, depth: int, field: str = '') -> None:
        if depth > 6 or payload is None:
            return
        if isinstance(payload, dict):
            for key, value in payload.items():
                self._walk(value, depth + 1, str(key))
        elif isinstance(payload, (list, tuple)):
            for value in payload:
                self._walk(value, depth + 1, field)
        elif isinstance(payload, str) and payload:
            field = _HUMP.sub('_', field)  # TargetFile, filePath
            if payload[:1] == '{' and not _PATH_FIELD.search(field):
                with contextlib.suppress(ValueError):  # arguments sent as JSON text
                    return self._walk(json.loads(payload), depth + 1, field)
            if _COMMAND_FIELD.search(field):
                words = _WORD_BREAK.split(payload[:200_000])
                self._words.update(word.replace('\\', '/').rstrip('/') for word in words if word)
            elif _PATH_FIELD.search(field) and '\n' not in payload:
                self._named.add(payload)
                self._waiting.add(payload)

    def _files(self, names) -> set:
        found = set()
        for written in names:
            for snap, _id in self.points:
                with contextlib.suppress(OSError, ValueError):
                    found.add((Path(snap.folder) / written).resolve())
        return found

    def _see(self) -> None:
        """Remember what a file holds right after an edit, so a later change by somebody else shows."""
        import coding_checkpoint

        names, self._waiting = self._waiting, set()
        for path in self._files(names):
            self._blobs[path] = coding_checkpoint._blob_id(path)

    # ---- after it

    def finish(self):
        """The engine is done. Gives the task that settles the points; nobody has to wait for it."""
        if self.points or self._store_full:
            return asyncio.create_task(asyncio.to_thread(self._settle))
        return None

    def _settle(self) -> None:
        import coding_checkpoint

        for snap, point_id in self.points:
            with _reported():
                changed = coding_checkpoint.changes_since(snap)
                if not changed:
                    coding_checkpoint.discard(self.sid, point_id)
                    continue
                ours, others = [], []
                for rel in changed:
                    (ours if self._is_ours(snap, rel) else others).append(Path(snap.folder) / rel)
                coding_checkpoint.settle(self.sid, snap, point_id, ours, others)
        if self._store_full:
            coding_checkpoint.make_room_later()

    def _is_ours(self, snap, rel: str) -> bool:
        import coding_checkpoint

        path = (Path(snap.folder) / rel).resolve()
        if path in self._files(self._named):
            seen = self._blobs.get(path)
            # Looked at too early (the edit had not landed yet) proves nothing against it.
            if seen is None or seen == coding_checkpoint.blob_before(snap, rel):
                return True
            return seen == coding_checkpoint._blob_id(path)
        return self._in_a_command(snap, rel)

    def _in_a_command(self, snap, rel: str) -> bool:
        base = rel.rpartition('/')[2]
        folder = str(snap.folder).replace('\\', '/')
        parents = [rel]
        while '/' in parents[-1]:
            parents.append(parents[-1].rpartition('/')[0])
        whole = {*parents, *(f'{folder}/{part}' for part in parents)}
        for word in self._words:
            plain = word.removeprefix('./')
            if plain in whole or plain.rpartition('/')[2] == base:
                return True
            if any(sign in plain for sign in '*?') and plain.strip('*?./'):
                if fnmatch.fnmatch(rel, plain) or fnmatch.fnmatch(base, plain):
                    return True
        return False


@contextlib.contextmanager
def _reported():
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - a missing restore point never breaks a turn
        print(f'[cli restore point] {type(exc).__name__}: {exc}', file=sys.stderr)
