"""Opt-in keep-alive pings for a Claude Code chat's prompt cache across a short pause.

Credit for the idea: OpenMausBot, which got it from Cache Tax (MIT, Karan Bansal,
github.com/karanb192/claude-code-mods). On a Pro or Max plan Claude Code keeps its prompt cache
for one hour. Return 70 minutes later and the next message writes the full prefix again (system
prompt, tools, every earlier turn), tens of thousands of plan tokens on a long chat. A very small
request sent just before the hour is up reads that prefix instead and earns another hour, for the
cost of a few output tokens.

A ping (claude_sdk_engine.ClaudeSDK.warm_ping) uses the chat's own engine and resumes its Claude
session with `fork_session` and `--no-session-persistence`, so nothing is added to the
conversation. Every tool call is refused and the prompt asks for one word.

Guard rails so this never turns into background use of the plan:
  - Nothing happens until the person turns `cache_keepwarm.enabled` on, and only chats on the
    Claude Code subscription engine qualify. An API key's cache lives five minutes, so pinging it
    would cost more than it saves.
  - A chat gets pinged only within WINDOW_MIN minutes of its latest real message, at most once
    per PING_AFTER_S, and never while a turn is running.
  - A cold ping (it wrote the prefix instead of reading it) ends that chat's window: the cache was
    gone already and more pings would just spend tokens.
  - A usage-limit answer pauses all windows until a real message comes in again.
State is memory only; after a restart the next message misses the cache regardless.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

PING_AFTER_S = 50 * 60
DEFAULT_WINDOW_MIN = 120
MAX_WINDOW_MIN = 8 * 60
MAX_WRITE_RATIO = 0.1
MIN_PREFIX_TOKENS = 20_000

# Copied from each ping result into the log, in this order.
_PING_LOG_FIELDS = ('ok', 'cache_read', 'cache_write', 'reason', 'limit')
_PING_LOG_SIZE = 50
_STATUS_RECENT = 10


def ping_was_warm(cache_read: int, cache_write: int) -> bool:
    """A warm ping is one that read the cached prefix and wrote only its own few tokens."""
    if not cache_read > 0:
        return False
    return cache_write < cache_read * MAX_WRITE_RATIO


def _switched_off() -> bool:
    return False


def _default_window() -> int:
    return DEFAULT_WINDOW_MIN


def _never_busy(key: str) -> bool:
    return False


@dataclass
class _Window:
    """What keep-warm tracks for a single chat, started by its most recent real turn."""

    key: str
    engine: Any
    last_real_at: float
    last_ping_at: float = 0.0
    prefix_tokens: int = 0
    pings: int = 0
    stopped: str = ''  # the reason pinging ended for this chat, empty while it is live
    last_warm_at: float = 0.0

    def idle_since(self) -> float:
        return max(self.last_real_at, self.last_ping_at)

    def too_small(self) -> bool:
        # A prefix known to be small is cheap to write again, so a ping is not worth it.
        return bool(self.prefix_tokens) and self.prefix_tokens < MIN_PREFIX_TOKENS


def _read_the_prefix(outcome: dict) -> bool:
    return ping_was_warm(int(outcome.get('cache_read') or 0), int(outcome.get('cache_write') or 0))


def _failure_result(error: Exception) -> dict:
    return {'ok': False, 'reason': f'{type(error).__name__}: {error}'}


class KeepWarm:
    """Keep-warm state for every chat, plus the hooks it asks: the switch, window, busy, clock."""

    def __init__(
        self,
        enabled: Callable[[], bool] = _switched_off,
        window_min: Callable[[], int] = _default_window,
        busy: Callable[[str], bool] = _never_busy,
        now: Callable[[], float] = time.time,
        windows: dict[str, _Window] | None = None,
        limited_until_real: bool = False,
        log: list[dict] | None = None,
    ):
        self.enabled = enabled
        self.window_min = window_min
        self.busy = busy
        self.now = now
        self.windows = {} if windows is None else windows
        # Set by a usage-limit answer; only the next real turn clears it.
        self.limited_until_real = limited_until_real
        self.log = [] if log is None else log

    def note_turn(self, key: str, engine: Any, prefix_tokens: int = 0) -> None:
        """A real turn ended on the subscription engine, so the chat starts a new window."""
        if key and engine is not None:
            self.limited_until_real = False
            started = self.now()
            self.windows[key] = _Window(
                key=key, engine=engine, last_real_at=started, prefix_tokens=int(prefix_tokens or 0)
            )

    def forget(self, key: str) -> None:
        if key in self.windows:
            del self.windows[key]

    def _span(self) -> int:
        minutes = int(self.window_min() or DEFAULT_WINDOW_MIN)
        return 60 * max(1, min(minutes, MAX_WINDOW_MIN))

    def _wants_ping(self, chat: _Window, clock: float) -> bool:
        if chat.too_small() or clock - chat.idle_since() < PING_AFTER_S:
            return False
        return not self.busy(chat.key)

    def due(self) -> list:
        """Windows that should get a ping now; any window past its span is removed meanwhile."""
        switched_on = self.enabled()
        picked: list = []
        if not switched_on or self.limited_until_real:
            return picked
        clock = self.now()
        span = self._span()
        for chat in [live for live in self.windows.values() if not live.stopped]:
            if clock - chat.last_real_at > span:
                self.windows.pop(chat.key, None)
            elif self._wants_ping(chat, clock):
                picked.append(chat)
        return picked

    def _remember(self, chat: _Window, outcome: dict) -> None:
        entry = {'key': chat.key, 'at': chat.last_ping_at}
        for name in _PING_LOG_FIELDS:
            entry[name] = outcome.get(name)
        self.log.append(entry)
        self.log = self.log[-_PING_LOG_SIZE:]

    def _settle(self, chat: _Window, outcome: dict) -> None:
        """A failed or cold ping closes the window; a warm one stamps when it was last warm."""
        if not outcome.get('ok'):
            self.limited_until_real = self.limited_until_real or bool(outcome.get('limit'))
            chat.stopped = str(outcome.get('reason') or 'ping failed')[:200]
        elif _read_the_prefix(outcome):
            chat.last_warm_at = chat.last_ping_at
        else:
            chat.stopped = 'cold'

    async def tick(self) -> int:
        """Ping each due window once; returns how many pings were sent and never raises."""
        chats = self.due()
        for chat in chats:
            try:
                outcome = await chat.engine.warm_ping()
            except Exception as error:  # noqa: BLE001
                outcome = _failure_result(error)
            chat.last_ping_at = self.now()
            chat.pings += 1
            self._remember(chat, outcome)
            self._settle(chat, outcome)
        return len(chats)

    def last_warm(self, key: str) -> float:
        """When this chat's cache was last known warm, or 0.0 if it has no window.

        That is its latest real turn or a later ping that read the prefix. No window means
        keep-warm is off, the server restarted, or the chat runs on another engine. The cold-cache
        rule (compaction.cold_cache_rotates) asks here, so a chat kept warm is never rotated.
        """
        chat = self.windows.get(key)
        return 0.0 if chat is None else max(chat.last_real_at, chat.last_warm_at)

    def status(self) -> dict:
        return {
            'enabled': bool(self.enabled()),
            'windows': len(self.windows),
            'limited': self.limited_until_real,
            'recent': self.log[-_STATUS_RECENT:],
        }
