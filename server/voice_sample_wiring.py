"""Joins "hear this voice" (`voice_sample`, which knows nothing of the app) to the app.

It says which settings mean ChatGPT Live, asks `call_route_wiring` whether that path can run, and gives
the app's ChatGPT Live provider the shape the sample session works with.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

import call_route_wiring
import localefmt
import voice_live
import voice_sample

_LINE_ENDED = object()


class LiveLine:
    """One ChatGPT Live provider under the names `voice_sample` uses.

    The provider hears the answer to a handshake through its own event stream, so that stream has
    to be read from the moment the line is open, before anybody asks for `events()`.
    """

    def __init__(self, provider: Any) -> None:
        self.provider = provider
        self._events: asyncio.Queue = asyncio.Queue()
        self._reader: Optional[asyncio.Task] = None
        self._closing: Optional[asyncio.Task] = None

    @property
    def quota_exhausted(self) -> Any:
        return getattr(self.provider, 'quota', None)

    async def connect(self) -> None:
        await self.provider.connect()
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for event in self.provider.events():
                self._events.put_nowait(event)
        except Exception as exc:  # noqa: BLE001 - told to the page as the reason it stopped
            self._events.put_nowait({'type': 'error', 'message': str(exc)})
        self._events.put_nowait(_LINE_ENDED)

    async def negotiate(self, sdp: str) -> str:
        return await self.provider.start_webrtc(sdp)

    async def speak(self, text: str) -> None:
        await self.provider.read_result(text)

    async def events(self) -> AsyncIterator[dict]:
        while (event := await self._events.get()) is not _LINE_ENDED:
            yield event

    async def close(self) -> None:
        # The sample stops waiting after a few seconds; hanging up still runs to its end then,
        # because it also removes the provider's scratch folder.
        if self._closing is None:
            self._closing = asyncio.create_task(self._hang_up())
        await asyncio.shield(self._closing)

    async def _hang_up(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
        with contextlib.suppress(Exception):
            await self.provider.close()


def make_line(settings: dict, instructions: str) -> LiveLine:
    return LiveLine(voice_live.make_provider(settings, system=instructions))


def route_for(settings: dict) -> dict:
    """Can ChatGPT Live run under these settings? The one place that asks the call path chooser."""
    route = call_route_wiring.current(settings)
    return {'engine': route['engine'], 'detail': route['detail']}


def live_settings(settings: dict, voice: str) -> dict:
    """The settings to change so that a call would go to ChatGPT Live with `voice`."""
    section = dict(settings.get('voice') or {})
    section.update(call_engine='chatgpt', live_provider='chatgpt', chatgpt_voice=voice)
    return {'voice': section}


async def run(
    settings: Optional[dict],
    receive: Callable[[], Awaitable[Optional[dict]]],
    send: Callable[[dict], Awaitable[Any]],
    on_quota: Callable[[Any], Any],
) -> None:
    """Play one sample session. `on_quota(provider)` rests the ChatGPT account of that provider."""
    settings = settings or {}
    await voice_sample.run_voice_sample(
        settings=settings,
        voices=voice_live.CHATGPT_VOICES,
        pick=localefmt.chu,
        receive=receive,
        send=send,
        rest_account=lambda line: on_quota(line.provider),
        make_connector=make_line,
        resolve_route=route_for,
        patch=lambda voice: live_settings(settings, voice),
    )
