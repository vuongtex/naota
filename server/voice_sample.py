"""Server side of the short ChatGPT Live session that lets the owner hear one voice.

The caller owns the WebSocket (cookie check, JSON, close codes). This unit gets
plain callables, so it runs the same against a fake page and a fake connector.
Audio never passes through here: the browser talks to ChatGPT Live directly.
"""
from __future__ import annotations

import asyncio
import copy
import inspect
import re
from typing import Any, Awaitable, Callable, Iterable, Optional

SESSION_SECONDS = 40.0  # imposed: the page gives up at 45 s and must outlast us
LINGER_SECONDS = 10.0  # page waits 8 s after "spoken"; 2 s more for the frames to travel
CLOSE_SECONDS = 5.0  # 45 - 40: cleanup must end before the page lets the owner retry
SDP_MAX_CHARS = 60_000  # three times the 20 000 the contract says we must accept
MESSAGE_MAX_CHARS = 300  # imposed: the page prints it inside the Voice card
SECRET_MIN_CHARS = 22  # a 128-bit key in base64 is ceil(128 / 6) characters
CODES = ("no_login", "no_cli", "old_cli", "quota", "locked", "busy", "timeout", "failed")
HIDDEN = "[...]"

# Spoken to the model, never shown to the customer, so it does not go through pick().
INSTRUCTIONS = (
    "You are a voice sample, not an assistant. When you are given a sentence, say "
    "exactly that sentence once, word for word, in the language it is written in, "
    "in a natural, warm voice. Add nothing before or after it, ask nothing, and "
    "use no tools."
)
GREETING_VI = "Xin chào, mình là giọng bạn đang chọn. Rất vui được trò chuyện cùng bạn."
GREETING_EN = "Hello, this is the voice you picked. I am glad to talk with you."

_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|~?/.|.*\\|(?=.*[A-Za-z])(?:.*/){2})")
_NAMED_SECRET = re.compile(r"(?i)\bbearer\s+\S+|\bsk-\S+|\b\w*(?:key|token|secret|password)\w*=\S+")
_LONG_RUN = re.compile(r"[A-Za-z0-9_-]{%d,}" % SECRET_MIN_CHARS)

_busy = False  # one sample session per server process


class _Refused(Exception):
    """The session ends with an error frame."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(code)
        self.code, self.message = code, message


class _PageGone(Exception):
    """The page left or said stop: close quietly, there is nobody to tell."""


def live_patch(voice: str) -> dict:
    """Settings that force the ChatGPT Live route with the requested voice."""
    return {"voice_route": "chatgpt_live", "voice_provider": "chatgpt", "voice": voice}


def tidy_message(text: Any) -> str:
    """Make a connector's words safe for the Voice card: no paths, no keys, short."""
    words = []
    for word in str(text or "").split():
        words.append(HIDDEN if _PATH.match(word.strip("\"'()[]{}<>,;")) else word)
    line = _NAMED_SECRET.sub(HIDDEN, " ".join(words))
    line = _LONG_RUN.sub(lambda m: HIDDEN if re.search(r"\d", m[0]) else m[0], line)
    return line[:MESSAGE_MAX_CHARS]


def error_frame(code: str, message: str = "") -> dict:
    """Always the three keys; only "failed" carries extra words."""
    return {"type": "error", "code": code, "message": tidy_message(message) if code == "failed" else ""}


async def _maybe(value: Any) -> Any:
    # Injected helpers may be plain or async; accept both instead of guessing.
    return await value if inspect.isawaitable(value) else value


async def _next_frame(receive: Callable[[], Awaitable[Any]], wanted: str) -> dict:
    """Wait for one frame type; anything else is ignored, an empty read means gone."""
    while True:
        frame = await receive()
        if not frame:
            raise _PageGone()
        if isinstance(frame, dict) and frame.get("type") == wanted:
            return frame


async def _watch(connector: Any, state: dict, dropped: str) -> None:
    """Return when the greeting has been spoken; raise on any other ending."""
    async for event in connector.events():
        kind = event.get("type") if isinstance(event, dict) else None
        if kind == "error":
            raise _Refused("failed", str(event.get("message") or ""))
        # A turn that ended before we asked for the greeting is not our turn.
        if kind == "turn_done" and state.get("asked"):
            return
    raise _Refused("failed", dropped)


async def _first(*tasks: asyncio.Future) -> set:
    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    return done


async def _flow(state: dict, settings: dict, voices: Iterable[str], pick: Callable[[str, str], str],
                receive: Callable, send: Callable, make_connector: Callable,
                resolve_route: Callable, patch: Callable[[str], dict]) -> None:
    global _busy
    offer = await _next_frame(receive, "offer")
    voice, sdp = offer.get("voice"), offer.get("sdp")
    if not isinstance(voice, str) or voice not in tuple(voices):
        raise _Refused("failed", pick("Giọng này không có trong danh sách.", "This voice is not on the list."))
    if not isinstance(sdp, str) or not sdp.strip():
        raise _Refused("failed", pick("Trình duyệt chưa gửi thông tin để nối tiếng.",
                                      "The browser did not send its audio connection details."))
    if len(sdp) > SDP_MAX_CHARS:
        raise _Refused("failed", pick("Thông tin nối tiếng từ trình duyệt quá lớn.",
                                      "The browser's audio connection details are too large."))
    forced = copy.deepcopy(settings)  # settings are read-only here
    forced.update(patch(voice))
    verdict = await _maybe(resolve_route(forced)) or {}
    if verdict.get("engine") != "chatgpt":
        detail = str(verdict.get("detail") or "")
        raise _Refused(detail, "") if detail in CODES else _Refused("failed", detail)
    if _busy:
        raise _Refused("busy")
    _busy = state["held"] = True  # no await since the check above
    connector = state["connector"] = await _maybe(make_connector(forced, INSTRUCTIONS))
    await connector.connect()
    answer = await connector.negotiate(sdp)
    await send({"type": "answer", "sdp": answer})
    dropped = pick("Kết nối với ChatGPT bị ngắt giữa chừng.", "The ChatGPT connection dropped midway.")
    turn = asyncio.ensure_future(_watch(connector, state, dropped))
    page = asyncio.ensure_future(_next_frame(receive, "listening"))
    tasks = [turn, page]
    try:
        if turn in await _first(turn, page):
            turn.result()  # before the greeting it can only end by raising
        page.result()  # raises if the page left before it could hear
        state["asked"] = True
        await connector.speak(pick(GREETING_VI, GREETING_EN))
        page = asyncio.ensure_future(_next_frame(receive, "stop"))
        tasks.append(page)
        if turn not in await _first(turn, page):
            raise _PageGone()  # left or stopped mid-sentence: do not pay for silence
        turn.result()
        await send({"type": "spoken"})
        state["spoken"] = True
        # Keep the session open so the last audio reaches the page.
        await asyncio.wait_for(page, LINGER_SECONDS)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _release(state: dict) -> None:
    global _busy
    try:
        connector = state.get("connector")
        if connector is not None:
            await asyncio.wait_for(connector.close(), CLOSE_SECONDS)
    except Exception:
        pass  # a failing close must not keep the next sample out
    finally:
        if state.get("held"):
            _busy = False


async def run_voice_sample(*, settings: dict, voices: Iterable[str], pick: Callable[[str, str], str],
                           receive: Callable[[], Awaitable[Optional[dict]]],
                           send: Callable[[dict], Awaitable[Any]],
                           rest_account: Callable[[Any], Any],
                           make_connector: Callable[[dict, str], Any],
                           resolve_route: Callable[[dict], Any],
                           patch: Callable[[str], dict] = live_patch) -> None:
    """Run one sample session from the accepted connection to the closed connector.

    receive() returns the next frame as a dict, or nothing once the page is gone.
    send(frame) delivers one frame. rest_account(connector) rests the account.
    make_connector(settings, instructions) builds the ChatGPT Live connector.
    resolve_route(settings) returns {"engine", "detail"} from the route chooser.
    """
    state: dict = {}
    error: Optional[tuple] = None
    try:
        try:
            await asyncio.wait_for(
                _flow(state, settings, voices, pick, receive, send, make_connector, resolve_route, patch),
                SESSION_SECONDS)
        except _PageGone:
            pass
        except _Refused as refusal:
            error = (refusal.code, refusal.message)
        except asyncio.TimeoutError:
            error = ("timeout", "")
        except Exception as exc:  # connector failures of any shape
            error = ("failed", str(exc))
        if state.get("spoken"):
            return  # the owner heard the voice; nothing after that is a failure
        connector = state.get("connector")
        if connector is not None and getattr(connector, "quota_exhausted", None):
            error = ("quota", "")  # whatever the surface error was
            try:
                await _maybe(rest_account(connector))
            except Exception:
                pass  # the owner still gets the quota message
        if error:
            await send(error_frame(*error))
    finally:
        await _release(state)
