"""limit_resume.py - run a chat turn again on its own once a plan's quota opens back up.

The problem: Claude Code, Codex, Grok Build or Antigravity replies "out of turns, resets at
13:01". Naota used to translate that line and stop there, leaving the owner to remember the
time, return and press "Gửi lại" by hand. On a VPS or a phone that is usually forgotten and the
question is left without an answer.

The fix: each time a turn runs into a limit and the provider GIVES the reset time, an entry is
kept here with a closure that replays exactly that turn. A task sleeps until the reset (plus a
few seconds of slack for clock drift) and then calls the closure. The replay is a normal chat
job on the server (via `chat_runtime`), so it runs with the tab closed or the phone screen off;
its result lands in the session store and reaches every open tab like any other turn.

Three limits on purpose:
  - A replay only happens when the reset time is KNOWN. Otherwise the card shows just "Chạy lại
    ngay"; guessing a time and hitting the provider every ten minutes would eat the next window.
  - No more than MAX_ATTEMPTS automatic replays per question. A provider's reset time is now
    and then wrong (the weekly window is still shut); with no cap Naota would wait forever and
    the owner would never learn why the question is still pending.
  - Entries live in process memory only. A restart drops the waiting ones, which is fine: the
    replay closure belongs to the process, and the out-of-turns message already sits in the
    session store, so the history keeps everything.

Nothing here imports FastAPI or main, just asyncio, so a plain event loop can drive the tests.
"""

from __future__ import annotations

import asyncio
import contextlib
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

# Slack added after the reset: providers round to the minute and the clocks drift, so calling
# right at second zero just earns another out-of-turns error and burns one attempt.
GRACE_SECONDS = 45.0
# No automatic replay past this. Claude's weekly window may open four days later and the server
# will almost certainly restart before then, so a promise to replay would be hollow.
MAX_WAIT_SECONDS = 24 * 3600
# Automatic replays allowed for a SINGLE question.
MAX_ATTEMPTS = 3
# How long past its reset an entry that will not replay by itself (auto off) is kept.
STALE_AFTER_SECONDS = 24 * 3600

# The closure that replays the turn; it is given the replay number (1, 2, 3...).
ReplayCall = Callable[[int], Awaitable[Any]]

# Stop reasons the owner's switch cannot lift.
_LOCKED_REASONS = ('no_reset', 'too_far', 'max_attempts', 'partial')


def _now(override: float | None) -> float:
    if override is not None:
        return float(override)
    return time.time()


@dataclass
class PendingResume:
    session_id: str
    resume_at: float  # seconds since the epoch, 0 when the provider gave no time
    engine: str
    notice: str  # the Vietnamese line the owner has already seen
    runner: ReplayCall
    attempt: int = 0  # replay number of the turn that failed (0 means the first turn)
    auto: bool = True  # an automatic replay is still planned
    # Why there will be NO automatic replay: no_reset | too_far | max_attempts | off | partial
    reason: str = ''
    scope: str = ''
    created: float = field(default_factory=time.time)
    task: asyncio.Task | None = None

    def payload(self, now: float | None = None) -> dict:
        """The dashboard's view of this entry; the closure never leaves the server."""
        at = _now(now)
        left = max(0, int(self.resume_at - at)) if self.resume_at else 0
        return dict(
            session_id=self.session_id,
            resume_at=self.resume_at,
            wait_seconds=left,
            engine=self.engine,
            scope=self.scope,
            auto=bool(self.auto),
            reason=self.reason,
            attempt=self.attempt,
            max_attempts=MAX_ATTEMPTS,
            notice=self.notice,
        )

    def _halt(self, why: str) -> None:
        self.auto, self.reason = False, why


def _report_failure(entry: PendingResume, error: Exception) -> None:
    sid = entry.session_id[:12]
    kind = type(error).__name__
    print(f'[limit_resume] chạy lại {sid} lỗi: {kind}: {error}', file=sys.stderr)


class LimitResumeRegistry:
    """Turns waiting for a replay, no more than one entry per session."""

    def __init__(
        self,
        grace: float = GRACE_SECONDS,
        max_wait: float = MAX_WAIT_SECONDS,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        self._waiting: dict[str, PendingResume] = {}
        self.grace = float(grace)
        self.max_wait = float(max_wait)
        self.max_attempts = int(max_attempts)

    def _veto(self, entry: PendingResume, at: float, partial: bool) -> str:
        """Name of the first rule that rules out an automatic replay, or ""."""
        # Running out halfway through an answer: a tool may already have done something, so
        # this never replays itself; the card only offers "Run again" on the route with quota.
        rules = (
            (partial, 'partial'),
            (not entry.resume_at, 'no_reset'),
            (entry.resume_at - at > self.max_wait, 'too_far'),
            (entry.attempt >= self.max_attempts, 'max_attempts'),
        )
        return next((name for hit, name in rules if hit), '')

    def schedule(
        self,
        session_id: str,
        resume_at: float,
        runner: ReplayCall,
        *,
        engine: str = '',
        notice: str = '',
        scope: str = '',
        attempt: int = 0,
        auto_default: bool = True,
        now: float | None = None,
        partial: bool = False,
    ) -> PendingResume:
        """Keep the waiting entry of a session, in place of any older one.

        `auto_default` is what the owner picked (the "tự tiếp tục" box). The rules can only turn
        it OFF, never on again, and every one of them leaves a `reason` for the card to show.
        """
        at = _now(now)
        self.cancel(session_id)
        entry = PendingResume(
            session_id=session_id,
            resume_at=float(resume_at or 0),
            engine=engine,
            notice=notice,
            runner=runner,
            attempt=int(attempt or 0),
            scope=scope,
            auto=bool(auto_default),
        )
        why = self._veto(entry, at, partial)
        if why:
            entry._halt(why)
        elif not entry.auto:
            entry.reason = 'off'
        self._waiting[session_id] = entry
        if entry.auto:
            self._arm(entry)
        return entry

    def set_auto(self, session_id: str, enabled: bool) -> PendingResume | None:
        """Turn the automatic replay of a waiting entry on or off. Off keeps the entry, so "Chạy
        lại ngay" still has something to run."""
        entry = self._waiting.get(session_id)
        if entry is not None and not enabled:
            _disarm(entry)
            entry._halt('off')
        elif entry is not None and not entry.auto and entry.reason not in _LOCKED_REASONS:
            # A locked reason is left alone so the card can keep explaining it. A reset that went
            # by while the switch was off costs only the grace sleep; nothing is planned in the past.
            entry.auto, entry.reason = True, ''
            self._arm(entry)
        return entry

    def cancel(self, session_id: str) -> PendingResume | None:
        """Forget the waiting entry (a new message from the owner, or the turn was replayed)."""
        entry = self._waiting.pop(session_id, None)
        if entry is not None:
            _disarm(entry)
        return entry

    async def run_now(self, session_id: str) -> PendingResume | None:
        """Replay right away instead of waiting for the reset; the entry run, or None."""
        entry = self.cancel(session_id)
        if entry is not None:
            await entry.runner(entry.attempt + 1)
        return entry

    def get(self, session_id: str) -> PendingResume | None:
        """The waiting entry of a session, if it has one."""
        return self._waiting.get(session_id)

    def snapshot(self, now: float | None = None) -> list[dict]:
        """Waiting entries for the `hello` frame, after dropping the ones long overdue."""
        at = _now(now)
        expired = [
            sid
            for sid, entry in self._waiting.items()
            if not entry.auto and at - (entry.resume_at or entry.created) > STALE_AFTER_SECONDS
        ]
        for sid in expired:
            del self._waiting[sid]
        return [entry.payload(at) for entry in self._waiting.values()]

    def _arm(self, entry: PendingResume) -> None:
        """Start the task that sleeps until the reset and then replays the turn."""
        _disarm(entry)
        # get_running_loop raises RuntimeError when no loop runs (sync code or a test).
        with contextlib.suppress(RuntimeError):
            entry.task = asyncio.get_running_loop().create_task(self._wait_then_run(entry))
        if entry.task is None:
            # Nothing could be planned without a loop: say so.
            entry._halt('no_loop')

    async def _wait_then_run(self, entry: PendingResume) -> None:
        delay = self.grace + max(0.0, entry.resume_at - time.time())
        # While it slept the session may have been cancelled or given a newer entry.
        if await _sleep_unless_cancelled(delay) and self._waiting.get(entry.session_id) is entry:
            await self._replay(entry)

    async def _replay(self, entry: PendingResume) -> None:
        del self._waiting[entry.session_id]
        entry.task = None
        try:
            await entry.runner(entry.attempt + 1)
        except Exception as error:  # noqa: BLE001 - a background task, nobody above catches
            _report_failure(entry, error)


def _disarm(entry: PendingResume) -> None:
    """Drop the entry's sleeping task, cancelling it if it has not finished."""
    job, entry.task = entry.task, None
    if job is not None and not job.done():
        job.cancel()


async def _sleep_unless_cancelled(seconds: float) -> bool:
    """Sleep; False when the sleeping task was cancelled (the cancel is absorbed, not raised)."""
    try:
        await asyncio.sleep(seconds)
    except asyncio.CancelledError:
        return False
    return True


REGISTRY = LimitResumeRegistry()
