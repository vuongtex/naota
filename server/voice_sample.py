"""One spoken sentence in a ChatGPT Live voice, for the "hear this voice" button in Settings.

NAOTA ships no recording of these voices. The first time a voice is tried, the page opens a short
ChatGPT Live session on the owner's own ChatGPT plan, the voice reads one fixed sentence, and the
page keeps the sound in that browser. This module runs the server half of that session.

The audio never passes through here: as in a call, it goes from OpenAI to the browser over WebRTC,
and Codex holds the login. Frames on the socket:

  page   -> {"type": "offer", "sdp", "voice"}   then {"type": "listening"} once it can hear
  server -> {"type": "answer", "sdp"}           then {"type": "spoken"} when the sentence is out
  server -> {"type": "error", "code", "message"} instead of either, and the session is over

The session has no tools, no memory and no chat behind it, and never lasts longer than LIMIT_S.
"""

from __future__ import annotations

import asyncio
import contextlib

import localefmt
import voice_call
import voice_live

LIMIT_S = 40.0  # the whole session, opening it included
TAIL_S = 10.0  # after "spoken": the last sound is still travelling to the browser
MAX_SDP = 100_000

PROMPT = (
    'This is a short voice preview, not a conversation. Stay silent until you are given a line to '
    'speak. Speak that line exactly once, word for word, in a warm natural tone, then stay silent. '
    'Never add a word, never ask a question of your own, never hand anything off.'
)

# One sample at a time on this server: a second press must not open a second session on the plan.
_in_use = False


class SampleError(Exception):
    """The sample cannot be made. `code` is what the page translates."""

    def __init__(self, code: str, message: str = ''):
        super().__init__(message or code)
        self.code = code


def sentence() -> str:
    return localefmt.chu(
        'Chào bạn, mình là Naota. Hôm nay mình giúp gì được cho bạn?',
        "Hello, I'm Naota. What can I help you with today?",
    )


def settings_for(cfg: dict, voice: str) -> dict:
    """A copy of the settings that points a Live call at ChatGPT and this voice.

    Raises SampleError with the reason ChatGPT Live cannot run now (not signed in, out of quota...)."""
    if voice not in voice_live.CHATGPT_VOICES:
        raise SampleError('failed', 'Unknown voice')
    section = dict((cfg or {}).get('voice') or {})
    section.update(call_engine='chatgpt', live_provider='chatgpt', chatgpt_voice=voice)
    wanted = {**(cfg or {}), 'voice': section}
    route = voice_call.select_call_engine(wanted)
    if route['engine'] != 'chatgpt':
        raise SampleError(route['detail'] or 'failed')
    return wanted


def make_provider(cfg: dict):
    return voice_live.make_provider(cfg, system=PROMPT)


async def _wait_for_frame(receive, wanted: str) -> dict | None:
    """The next frame of type `wanted`; None once the page has gone."""
    while True:
        frame = await receive()
        if frame is None or frame.get('type') == wanted:
            return frame


async def _speak(prov, offer: str, receive, send) -> None:
    spoken = asyncio.get_running_loop().create_future()
    asked = False

    async def follow():
        try:
            async for event in prov.events():
                if spoken.done():
                    continue
                if event.get('type') == 'error':
                    spoken.set_exception(SampleError('failed', str(event.get('message') or '')))
                elif event.get('type') == 'turn_done' and asked:
                    spoken.set_result(True)
        finally:
            if not spoken.done():
                spoken.set_exception(SampleError('failed'))

    follower = asyncio.create_task(follow())
    gone = None
    try:
        await send({'type': 'answer', 'sdp': await prov.start_webrtc(offer)})
        if await _wait_for_frame(receive, 'listening') is None:
            return
        asked = True
        await prov.read_result(sentence())
        # The page closing the socket ends the session at once, so nobody pays for silence.
        gone = asyncio.create_task(_wait_for_frame(receive, 'stop'))
        await asyncio.wait({spoken, gone}, return_when=asyncio.FIRST_COMPLETED)
        if not spoken.done():
            return
        spoken.result()
        await send({'type': 'spoken'})
        await asyncio.wait({gone}, timeout=TAIL_S)
    finally:
        leftovers = [task for task in (follower, gone) if task is not None]
        for task in leftovers:
            task.cancel()
        await asyncio.gather(*leftovers, return_exceptions=True)
        if spoken.done() and not spoken.cancelled():
            spoken.exception()  # mark as seen


async def run(cfg: dict, receive, send, on_quota=None, build=make_provider) -> None:
    """Play one sample session over `receive` / `send`. Every failure becomes one error frame.

    `on_quota(provider)` rests the ChatGPT account when the plan says it is used up."""
    global _in_use
    if _in_use:
        return await send({'type': 'error', 'code': 'busy', 'message': ''})
    _in_use = True
    prov = None

    async def session():
        nonlocal prov
        opening = await _wait_for_frame(receive, 'offer')
        if opening is None:
            return
        offer = str(opening.get('sdp') or '')
        if not offer or len(offer) > MAX_SDP:
            raise SampleError('failed', 'Bad offer')
        prov = build(settings_for(cfg, str(opening.get('voice') or '')))
        await prov.connect()
        await _speak(prov, offer, receive, send)

    failure = None
    try:
        await asyncio.wait_for(session(), LIMIT_S)
    except (asyncio.TimeoutError, TimeoutError):
        failure = SampleError('timeout')
    except SampleError as exc:
        failure = exc
    except Exception as exc:  # noqa: BLE001 - told to the person who pressed the button
        failure = SampleError('failed', str(exc))
    finally:
        try:
            if prov is not None:
                with contextlib.suppress(Exception):
                    await prov.close()
        finally:
            _in_use = False
    if failure is None:
        return
    if getattr(prov, 'quota', None) is not None:
        failure.code = 'quota'
        if on_quota:
            on_quota(prov)
    text = '' if str(failure) == failure.code else str(failure)[:300]
    await send({'type': 'error', 'code': failure.code, 'message': text})
