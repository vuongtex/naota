"""Shared by the tests: find the modules, small fakes."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))


def vi(v, e):
    return v


def told(key, **fields):
    """A sentence of the table: tests name its key, so the owner may reword it."""
    from bot_words import say
    return say(key, vi, **fields)


def en(v, e):
    return e


def run(coro):
    return asyncio.run(coro)


class Clock:
    """Time that moves only when someone sleeps or the test says so."""

    def __init__(self, now=1000.0):
        self.now, self.slept = now, []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


class Gate:
    """A sleep the test lets go by hand."""

    def __init__(self, clock):
        self.clock, self.waits = clock, []

    async def sleep(self, seconds):
        event = asyncio.Event()
        self.waits.append((self.clock.now + seconds, event))
        await event.wait()

    async def to(self, when):
        await settle()
        for at, event in sorted(self.waits, key=lambda w: w[0]):
            if at <= when:
                self.clock.now = max(self.clock.now, at)
                event.set()
        self.waits = [w for w in self.waits if w[0] > when]
        await settle()
        self.clock.now = when


async def settle(times=30):
    for _ in range(times):
        await asyncio.sleep(0)
