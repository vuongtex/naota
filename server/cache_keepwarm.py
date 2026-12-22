"""Optional pings that keep a Claude Code chat's prompt cache alive through a short break.

The problem it solves. On a Pro or Max plan, Claude Code holds a chat's prompt cache for one hour.
Someone who comes back after 70 minutes pays for the whole prefix again on their next message:
system prompt, tool list and every earlier turn, which on a long chat is tens of thousands of plan
tokens. One tiny request just before the hour runs out reads the prefix instead, buying another
hour for a handful of output tokens.

How a ping works. claude_sdk_engine.ClaudeSDK.warm_ping uses the chat's own engine and resumes its
Claude session with `fork_session` plus `--no-session-persistence`, so the conversation gains
nothing. All tool calls are refused and the prompt asks for a single word.

Keeping a chat warm must never become a way to burn the plan by itself, so:
  - it is off until the owner sets `cache_keepwarm.enabled`;
  - only chats running on a Claude plan are kept warm. With an API key the cache lasts minutes, not
    an hour, and pinging that often would cost more than it saves;
  - a chat is pinged only for a while after the owner's last real message (`window_min`), and never
    while one of its turns is running;
  - a ping that fails, or that finds the cache already gone, ends it for that chat;
  - a usage-limit answer pauses every chat until a real message gets through.

Nothing is written to disk, so a server restart forgets all windows; the next real message opens a
new one.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

# The plan cache lasts one hour from its last use. Pinging ten minutes early keeps what the user
# guide promises (a ping about 50 minutes after the last message) and leaves time for the server's
# next scheduler round and for the ping itself, also when several chats fall due together.
CACHE_LIFETIME_S = 60 * 60
SAFETY_MARGIN_S = 10 * 60
PING_AFTER_S = CACHE_LIFETIME_S - SAFETY_MARGIN_S
# How long a chat stays kept warm after its last real turn: the default and the ceiling, in minutes.
DEFAULT_WINDOW_MIN, MAX_WINDOW_MIN = 2 * 60, 8 * 60
# A chat whose cached prefix is smaller than this many tokens is left to go cold.
MIN_PREFIX_TOKENS = 20_000

# Fields copied from a ping's result into the status log, after "key" and "at".
_LOGGED = ('ok', 'cache_read', 'cache_write', 'reason', 'limit')
_LOG_KEEP = 50
_RECENT_SHOWN = 10


# Largest share of a warm ping's prompt that may be newly written. Even a warm ping writes a little
# (its own text, a changed clock line), so zero would be too strict. When only the shared system
# part is still cached and the chat has to be written again, the share is far above one fifth.
MAX_FRESH_SHARE = 0.2


def cache_survived(read: int, written: int) -> bool:
    """Did this ping find the chat's prefix still cached? Both arguments are token counts."""
    return read > 0 and written <= MAX_FRESH_SHARE * (read + written)


@dataclass
class _Window:
    """Per-chat keep-warm record, opened by the chat's latest real turn."""

    key: str
    engine: Any
    last_real_at: float
    last_ping_at: float = 0.0
    prefix_tokens: int = 0  # size of the cached prefix the latest real turn reported
    pings: int = 0
    stopped: str = ''  # why pinging ended for this chat; empty while the window is live
    last_warm_at: float = 0.0

    def quiet_for(self, clock: float) -> float:
        """Seconds since anything (a real turn or a ping) last touched the cache."""
        return clock - max(self.last_real_at, self.last_ping_at)

    def worth_pinging(self) -> bool:
        # An unknown prefix size gets the benefit of the doubt; a known small one is cheap to
        # rebuild, so it is not worth a ping.
        return not self.prefix_tokens or self.prefix_tokens >= MIN_PREFIX_TOKENS

    def apply(self, outcome: dict) -> bool:
        """Fold one ping result into the window. Returns True when it reported a usage limit.

        A failed ping or a cold one closes the window; a warm one records the moment.
        """
        if not outcome.get('ok'):
            self.stopped = str(outcome.get('reason') or 'ping failed')[:200]
            return bool(outcome.get('limit'))
        read = int(outcome.get('cache_read') or 0)
        written = int(outcome.get('cache_write') or 0)
        if cache_survived(read, written):
            self.last_warm_at = self.last_ping_at
        else:
            self.stopped = 'cold'
        return False


def _off() -> bool:
    return False


def _standard_window() -> int:
    return DEFAULT_WINDOW_MIN


def _idle(key: str) -> bool:
    return False


class KeepWarm:
    """All chats' keep-warm windows, plus the callbacks it consults.

    ``enabled`` is the user's switch, ``window_min`` the window length in minutes, ``busy(key)``
    says whether a turn is running in that chat, and ``now`` is the clock (swappable in tests).
    """

    def __init__(
        self,
        enabled: Callable[[], bool] = _off,
        window_min: Callable[[], int] = _standard_window,
        busy: Callable[[str], bool] = _idle,
        now: Callable[[], float] = time.time,
        windows: dict[str, _Window] | None = None,
        limited_until_real: bool = False,
        log: list[dict] | None = None,
    ):
        self.enabled = enabled
        self.window_min = window_min
        self.busy = busy
        self.now = now
        self.windows = windows if windows is not None else {}
        # Raised by a usage-limit reply and lowered only by the next real turn.
        self.limited_until_real = limited_until_real
        self.log = log if log is not None else []

    def note_turn(self, key: str, engine: Any, prefix_tokens: int = 0) -> None:
        """A real turn just finished on the subscription engine: (re)open that chat's window."""
        if key and engine is not None:
            # A real message is also what lifts a usage-limit pause.
            self.limited_until_real = False
            self.windows[key] = _Window(
                key=key,
                engine=engine,
                last_real_at=self.now(),
                prefix_tokens=int(prefix_tokens or 0),
            )

    def forget(self, key: str) -> None:
        if key in self.windows:
            del self.windows[key]

    def _window_seconds(self) -> int:
        minutes = int(self.window_min() or DEFAULT_WINDOW_MIN)
        minutes = min(max(minutes, 1), MAX_WINDOW_MIN)
        return minutes * 60

    def due(self) -> list:
        """Windows to ping right now. Live windows whose time is up are dropped along the way."""
        ready: list = []
        if self.limited_until_real or not self.enabled():
            return ready
        clock = self.now()
        limit = self._window_seconds()
        for slot, chat in list(self.windows.items()):
            if chat.stopped:
                continue
            if clock - chat.last_real_at > limit:
                del self.windows[slot]
            elif (
                chat.worth_pinging()
                and chat.quiet_for(clock) >= PING_AFTER_S
                and not self.busy(chat.key)
            ):
                ready.append(chat)
        return ready

    def _log_ping(self, chat: _Window, outcome: dict) -> None:
        row = {'key': chat.key, 'at': chat.last_ping_at}
        row.update((field, outcome.get(field)) for field in _LOGGED)
        self.log.append(row)
        if len(self.log) > _LOG_KEEP:
            self.log = self.log[-_LOG_KEEP:]

    async def _ping(self, chat: _Window) -> dict:
        try:
            return await chat.engine.warm_ping()
        except Exception as error:  # noqa: BLE001 - a broken ping only closes this window
            return {'ok': False, 'reason': f'{type(error).__name__}: {error}'}

    async def tick(self) -> int:
        """Send one ping to every due window. Returns the number sent; never raises."""
        targets = self.due()
        for chat in targets:
            outcome = await self._ping(chat)
            chat.last_ping_at = self.now()
            chat.pings += 1
            self._log_ping(chat, outcome)
            hit_limit = chat.apply(outcome)
            self.limited_until_real = self.limited_until_real or hit_limit
        return len(targets)

    def last_warm(self, key: str) -> float:
        """The last moment this chat's cache was known warm, or 0.0 without a window.

        "Known warm" means its latest real turn, or a later ping that read the prefix. Having no
        window means keep-warm is off, the server restarted or the chat uses another engine. The
        cold-cache rotation rule (compaction.cold_cache_rotates) asks this, so a chat that is
        being kept warm never gets rotated.
        """
        chat = self.windows.get(key)
        return max(chat.last_real_at, chat.last_warm_at) if chat is not None else 0.0

    def status(self) -> dict:
        return {
            'enabled': bool(self.enabled()),
            'windows': len(self.windows),
            'limited': self.limited_until_real,
            'recent': self.log[-_RECENT_SHOWN:],
        }
