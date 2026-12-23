"""The one Undo of this server, and what the rest of Naota tells it.

undo.py knows folders and chats; the state folder, the owner's language and the events of the four
command-line engines live here. Nothing touches the disk before the first use.
"""

import contextlib
import sys
import threading
from pathlib import Path

import localefmt
import secret_guard
from config import STATE_DIR
from undo import Undo

_LOCK = threading.Lock()
_DESK: dict = {}
_STARTED: dict = {}  # chat -> ids of the Codex commands that are running
_OVER = frozenset({'tool_result', 'text', 'final', 'error'})


def pick(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def desk() -> Undo:
    """The shared Undo. A test that moves STATE_DIR gets one of its own."""
    state = str(STATE_DIR)
    with _LOCK:
        if state not in _DESK:
            _DESK[state] = Undo(state, pick, private=_private(Path(state)), log=_log)
        return _DESK[state]


def _private(state: Path) -> list:
    """What an undo point never copies. Unset, the state folder is server/ itself, which an owner may
    be working on: then only the terminal's files and the keys in it are kept out."""
    if state.resolve() != Path(__file__).resolve().parent:
        return [str(state)]
    names = ('coding-terminal', 'settings.json', *secret_guard._ALWAYS)
    return [str(state / name) for name in names]


def _log(text: str) -> None:
    print(f'[undo] {text}', file=sys.stderr)


# ---- a turn of a command-line engine


async def before(sid: str, folders) -> str:
    """Save the pinned folders before the message goes out; gives a line for the chat, or ''."""
    _STARTED.pop(sid, None)
    return await desk().cli_before(sid, list(folders))


async def heard(sid: str, event: dict) -> None:
    """Translate one engine event into: a tool was called, files were changed, the tool is over."""
    with contextlib.suppress(Exception):
        kind = str(event.get('type') or '')
        item = event.get('item') if isinstance(event.get('item'), dict) else None
        if item is not None:
            await _codex(sid, kind, item)
        elif kind == 'tool_call':
            args = event.get('input')
            if args is None:
                args = event.get('arguments')
            await desk().cli_tool(sid, str(event.get('name') or ''), args)
        elif kind in _OVER:
            await desk().cli_done(sid)


async def _codex(sid: str, kind: str, item: dict) -> None:
    # Codex tells about a command when it starts (progress) and ends (tool_call), and about an edit
    # only once the files have changed.
    if isinstance(item.get('changes'), list):
        await desk().cli_edited(sid, item['changes'])
        return
    if kind not in ('progress', 'tool_call'):
        return
    mark = str(item.get('id') or '')
    running = _STARTED.setdefault(sid, set())
    if kind == 'progress' or mark not in running:
        name = 'web_search' if item.get('type') == 'web_search_call' else str(item.get('name') or item.get('tool') or item.get('type') or '')
        args = {'command': item['command']} if item.get('command') else item.get('arguments')
        await desk().cli_tool(sid, name, args)
        running.add(mark)
    if kind == 'tool_call':
        running.discard(mark)
        await desk().cli_done(sid)


async def after(sid: str) -> None:
    """The engine is done, also when the turn was stopped or failed."""
    _STARTED.pop(sid, None)
    await desk().cli_after(sid)
