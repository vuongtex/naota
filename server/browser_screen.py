"""Pictures of the page being watched: always the latest one, never a queue.

The browser is told "received" on a steady beat, whatever the owner's network
does, and only the newest picture waits. One picture at a time is on its way to
the owner. The browser silently drops pictures while two are unconfirmed, so
once the page comes to rest one more is taken to be sure the last one arrives.
"""
from __future__ import annotations

import asyncio
import base64
import struct
import time
from typing import Any, Callable

BEST, GOOD, WORST, STEP = 70, 60, 40, 10
BEAT_SECONDS = 0.06
REST_SECONDS = 0.25
LOST_SECONDS = 10.0
SLOW_SECONDS, FAST_SECONDS = 0.5, 0.25  # time from sending a picture to "seen"
FAR_SECONDS, FAR_MOST = 0.12, 0.35  # a distant server answers late on a good line: allow this much above its best answer
SETTLE_FRAMES = 5


class Screen:
    def __init__(self, cdp: Any, post: Callable[[bytes], bool]) -> None:
        """`post` hands one picture to the viewer; False when nobody is there."""
        self._cdp, self._post = cdp, post
        self._tab: Any = None
        self._size = (0, 0, 1)
        self._watched = False
        self._casting = ""
        self._slot: tuple[int, int, int, bytes] | None = None
        self._last = ""
        self._unconfirmed = 0
        self._maybe_lost = False
        self._rest: asyncio.TimerHandle | None = None
        self._still: asyncio.Task | None = None
        self._lost: asyncio.TimerHandle | None = None
        self.quality = BEST
        self.new_wire()

    def new_wire(self) -> None:
        if self._lost:
            self._lost.cancel()
        self._number, self._flying, self._lost = 0, None, None
        self._trip = self._base = None
        self._settle = SETTLE_FRAMES

    def watch(self, on: bool) -> None:
        self._watched, self._flying = on, None
        self._restart()

    def follow(self, tab: Any, size: tuple[int, int, int]) -> None:
        """Show this tab from now on; None shows nothing."""
        if tab is not self._tab:
            self._slot = None
        self._tab, self._size = tab, size
        self._restart()

    def close(self) -> None:
        self._tab = None
        self._restart()

    def _restart(self) -> None:
        if self._casting:
            self._cdp.send("Page.stopScreencast", session=self._casting)
            self._casting = ""
        for timer in (self._rest, self._still):
            if timer:
                timer.cancel()
        self._last, self._unconfirmed = "", 0
        if self._watched and self._tab and self._tab.session:
            self._casting = self._tab.session
            self._cast()
            self._maybe_lost = True  # a page at rest may send nothing at all
            self._arm()
        else:
            self._slot = None

    def _cast(self) -> None:
        width, height, density = self._size
        self._cdp.send("Page.startScreencast", {"format": "jpeg", "quality": self.quality, "everyNthFrame": 1,
                                                "maxWidth": width * density, "maxHeight": height * density}, self._casting)

    def frame(self, params: dict, session: str) -> None:
        if session != self._casting:
            return
        self._unconfirmed += 1
        self._maybe_lost |= self._unconfirmed > 1
        asyncio.get_running_loop().call_later(BEAT_SECONDS, self._confirm, params.get("sessionId"), session)
        data = params.get("data") or ""
        if data == self._last:
            return
        self._last = data
        about = params.get("metadata") or {}
        self._offer(data, about.get("deviceWidth") or self._size[0], about.get("deviceHeight") or self._size[1])
        self._arm()

    def _confirm(self, number: Any, session: str) -> None:
        if session == self._casting:
            self._unconfirmed = max(0, self._unconfirmed - 1)
            self._cdp.send("Page.screencastFrameAck", {"sessionId": number}, session)

    def _offer(self, data: str, width: float, height: float) -> None:
        try:
            picture = base64.b64decode(data)
        except ValueError:
            return
        self._slot = (self._tab.id, min(65535, round(width)), min(65535, round(height)), picture)
        self._flush()

    def _flush(self) -> None:
        if self._slot and not self._flying:
            tab, width, height, picture = self._slot
            if self._post(struct.pack("!IIHH", self._number + 1, tab, width, height) + picture):
                self._number += 1
                self._slot, self._flying = None, (self._number, time.monotonic())
                if self._lost:
                    self._lost.cancel()
                self._lost = asyncio.get_running_loop().call_later(LOST_SECONDS, self._give_up, self._number)

    def _give_up(self, number: int) -> None:
        if self._flying and self._flying[0] == number:
            self._flying = None
            self._flush()

    def seen(self, number: Any) -> None:
        if not self._flying or number != self._flying[0]:
            return
        self._adapt(time.monotonic() - self._flying[1])
        self._flying = None
        self._flush()

    def _adapt(self, trip: float) -> None:
        self._base = trip if self._base is None else min(self._base, trip)
        self._trip = trip if self._trip is None else self._trip * 0.7 + trip * 0.3
        self._settle -= 1
        quality = self.quality
        good = max(FAST_SECONDS, min(FAR_MOST, self._base + FAR_SECONDS))
        if self._settle > 0:
            return
        if self._trip > SLOW_SECONDS:
            quality = max(WORST, quality - STEP)
        elif self._trip < good:
            quality = min(BEST, quality + STEP)
        if quality != self.quality:
            self.quality, self._settle = quality, SETTLE_FRAMES
            if self._casting:
                self._cast()

    def _arm(self) -> None:
        if self._rest:
            self._rest.cancel()
        if self._maybe_lost or self.quality < GOOD:
            self._rest = asyncio.get_running_loop().call_later(REST_SECONDS, self._take_still)

    def _take_still(self) -> None:
        self._maybe_lost = False
        self._still = asyncio.create_task(self._capture(self._casting, self._last))

    async def _capture(self, session: str, last: str) -> None:
        try:
            shot = await self._cdp.call("Page.captureScreenshot", {
                "format": "jpeg", "quality": max(GOOD, self.quality), "optimizeForSpeed": True}, session, timeout=LOST_SECONDS)
        except Exception:
            return  # a page that hangs has nothing newer to show
        if session == self._casting and last == self._last and shot.get("data"):
            self._offer(shot["data"], self._size[0], self._size[1])
