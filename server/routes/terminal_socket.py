"""The Code tab's real terminal: one WebSocket and two small REST routes.

The shell itself (pty or pipes, the process, the screen buffer) is server/terminal.py. This module
only decides where a new shell starts, who may open one, and how frames travel between the
browser and the shell.

Who may connect: exactly the people who may open /ws, i.e. a valid login cookie whenever the login
gate is on. API tokens are refused on purpose. A `full` token exists so scripts can call REST;
taking it here would turn every leaked token into a shell on the server."""

import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Callable, NamedTuple

from fastapi import APIRouter, Form, Query, WebSocket

import config as cfgmod
import localefmt
import terminal

router = APIRouter()

# Upper bound of one merged "out" frame, in characters.
OUTPUT_FRAME_LIMIT = 256_000
# What the page shows when NAOTA_TERMINAL switches the terminal off, in both languages.
_SWITCHED_OFF = (
    "Terminal đang tắt trên máy này (biến môi trường NAOTA_TERMINAL=0).",
    "The terminal is turned off on this machine (environment variable NAOTA_TERMINAL=0).",
)


class TerminalSocketDeps(NamedTuple):
    """What main.py hands over. Both are looked up at call time, so a test that patches main still
    wins."""

    brain_root: Callable[[str], object]
    # CLAUDE_CWD of main.py: the last resort when neither home nor the brain is a folder.
    fallback_cwd: Callable[[], str]


_wired: list = []  # the TerminalSocketDeps given to register(), once it has been called


def _deps() -> TerminalSocketDeps:
    return _wired[-1]


def start_folder(brain: str) -> str:
    """Where a new shell opens.

    In order: NAOTA_TERMINAL_CWD when it names an existing folder, then the home folder of the user
    running Naota (what any terminal on the machine does), then the brain root, then CLAUDE_CWD.

    The brain is not the default because the tab is mostly used to install CLIs and sign in to
    them. `agy` treats the current folder as its project, so signing in from the brain was awkward
    and left config files in the vault. The shell gets $NAOTA_BRAIN, so `cd "$NAOTA_BRAIN"` still
    takes the owner there in one step."""
    chosen = str(os.getenv("NAOTA_TERMINAL_CWD", "")).strip()
    if chosen and os.path.isdir(chosen):
        return chosen
    # Home comes back as text, the brain root as whatever main.py's _brain_root returns. `map` is
    # lazy, so the brain is only resolved when there is no home folder.
    candidates = (lambda: str(Path.home()), lambda: _deps().brain_root(brain))
    for place in map(_folder_from, candidates):
        if place is not None:
            return place
    return _deps().fallback_cwd()


def _folder_from(pick):
    """What `pick()` returns when that is an existing folder; None otherwise, or when it raises (no
    home folder, a brain that cannot be resolved)."""
    found = None
    with contextlib.suppress(Exception):
        place = pick()
        if os.path.isdir(place):
            found = place
    return found


def _shell_name(shell) -> str:
    return Path(shell.argv[0]).name if shell.argv else ""


def _greeting(shell) -> dict:
    """First frame of every connection: which shell this is and whether it is still alive."""
    alive = shell.song()
    frame = {"type": "hello", "session": shell.id, "che_do": shell.che_do}
    frame.update(shell=_shell_name(shell), cwd=shell.cwd, song=alive)
    return frame


def _drain_output(feed, first: str) -> str:
    """`first` plus every "out" chunk already queued behind it, as one string.

    A fast printer (`cat` of a big file, `npm install`) emits thousands of tiny chunks, and one
    WebSocket frame per chunk is what chokes the browser. Anything that is not output (an exit
    notice, say) is put back and ends the merge, so it is sent on the next round in order."""
    parts, size = [first], len(first)
    while size < OUTPUT_FRAME_LIMIT and not feed.empty():
        waiting = feed.get_nowait()
        if waiting.get("type") != "out":
            feed.put_nowait(waiting)  # back in the queue, it goes out on the next round
            break
        parts.append(waiting["data"])
        size += len(waiting["data"])
    return "".join(parts)


def _apply_browser_frame(shell, frame: str) -> None:
    """Browser to shell: keystrokes, a new window size, or Ctrl+C. Garbled frames are ignored."""
    try:
        message = json.loads(frame)
    except Exception:  # noqa: BLE001 - a broken frame is dropped, the session goes on
        return
    kind = message.get("type")
    if kind == "in":
        shell.go(str(message.get("data") or ""))
    elif kind == "resize":
        shell.doi_co(message.get("cols"), message.get("rows"))
    elif kind == "sig" and message.get("name") == "int":
        shell.ngat()


async def _pump_to_browser(ws: WebSocket, feed) -> None:
    """Shell to browser until the task is cancelled.

    When the browser leaves mid-send, send_text raises. That ends this task without a "Task
    exception was never retrieved" warning, and the receive loop notices the close on its own."""
    with contextlib.suppress(Exception):
        while True:
            packet = await feed.get()
            if packet.get("type") == "out":
                packet = {"type": "out", "data": _drain_output(feed, packet["data"])}
            await ws.send_text(json.dumps(packet))


@router.get("/terminal/status")
async def terminal_status(brain: str = Query("brain")):
    """Is the terminal on, and which shells are open, for the folder a new shell would start in."""
    return terminal.trang_thai(start_folder(brain))


@router.post("/terminal/close")
async def terminal_close(session: str = Form(...)):
    """Ends a shell for good: the "new session" button. Closing the browser tab is something else,
    it only stops watching and the shell keeps running."""
    ended = terminal.KHO.dong(session)
    return {"ok": ended}


@router.websocket("/ws/terminal")
async def terminal_ws(
    ws: WebSocket,
    session: str = Query(""),
    brain: str = Query("brain"),
    cols: int = Query(80),
    rows: int = Query(24),
):
    """One browser tab watching one shell.

    `session` names the shell to reattach to; an unknown, empty or ended one opens a new shell in
    start_folder(brain) with a `cols` x `rows` screen. Frames are JSON text both ways:

    - server to page: `hello` once (shell id, mode, shell name, folder, alive), then `out` with
      screen text (the buffered screen first) and `exit` with the exit code; `error` just before
      the server hangs up on a refusal.
    - page to server: `in` (keystrokes), `resize` (cols, rows) and `sig` with name `int` (Ctrl+C).
    """
    # The login of /ws and nothing else: the API token is for scripts and never opens a shell.
    gated = cfgmod.gate_active()
    logged_in = not gated or cfgmod.valid_session(ws.cookies.get("naota_session", ""))
    if not logged_in:
        return await ws.close(code=1008)
    await ws.accept()

    async def hang_up(reason: str) -> None:
        # Say why while the page may still be listening, then close.
        with contextlib.suppress(Exception):
            await ws.send_text(json.dumps({"type": "error", "error": reason}))
        await ws.close()

    if not terminal.bat():
        return await hang_up(localefmt.chu(*_SWITCHED_OFF))
    folder = start_folder(brain)
    env = {"NAOTA_BRAIN": str(_deps().brain_root(brain))}
    try:
        this_loop = asyncio.get_running_loop()
        shell = await terminal.KHO.open_async(session, folder, cols, rows, this_loop, extra_env=env)
    except RuntimeError as refusal:
        # The store's own refusals (too many shells and so on) are already worded for the owner.
        return await hang_up(str(refusal))
    except Exception as exc:  # noqa: BLE001 - anything else is reported with its type
        detail = f"{type(exc).__name__}: {exc}"
        vi_text = f"Không mở được terminal: {detail}"
        return await hang_up(localefmt.chu(vi_text, f"Could not open the terminal: {detail}"))

    feed = shell.gan()
    await ws.send_text(json.dumps(_greeting(shell)))
    sender = asyncio.create_task(_pump_to_browser(ws, feed))
    try:
        # A WebSocketDisconnect lands here too: the browser went away, the loop just ends.
        with contextlib.suppress(Exception):
            while True:
                _apply_browser_frame(shell, await ws.receive_text())
    finally:
        sender.cancel()
        # Only this viewer leaves. The shell keeps running, so changing page or pressing F5 does not
        # kill a running command; if nobody comes back within terminal.REAP_GIAY the reaper ends it.
        shell.go_ra(feed)


# The wording /openapi.json shows for each route. It is the API text clients already read, so it
# stays as it was while the docstrings above explain the code; register() puts it on the routes.
_OPENAPI_TEXT = {
    "terminal_status": (
        "Whether the terminal is on and which shells are open, for the folder a new shell "
        "would start in."
    ),
    "terminal_close": (
        "Ends a shell for good (the \"new session\" button). Closing the browser tab is "
        "different: it only stops\nwatching and the shell keeps running."
    ),
}


def register(app, deps: TerminalSocketDeps) -> None:
    """Keeps main's helpers for the routes, then mounts them."""
    _wired.append(deps)
    for route in router.routes:
        if route.name in _OPENAPI_TEXT:
            route.description = _OPENAPI_TEXT[route.name]
    app.include_router(router)
