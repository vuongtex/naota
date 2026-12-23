"""Keeps the question a chat could not finish because the plan ran out, and asks it again later.

One waiting question per chat, in memory only. Whoever removes a question from the book
under the lock (timer, "ask now", cancel) owns it, so it can never be asked twice.
"""
from __future__ import annotations

import asyncio
import logging
import math
import threading
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

# Shared with every other part of the app that waits for a plan to reopen.
MARGIN_SECONDS = 45             # clocks drift; under a minute so the shown time still matches
HORIZON_SECONDS = 24 * 3600     # promised to customers: never booked further away than a day
MAX_ATTEMPTS = 3                # promised to customers: automatic retries for one question

KEEP_SECONDS = 8 * 24 * 3600    # longest plan window (a week) plus a day to come back
POLL_SECONDS = 15               # loop timers may freeze while a machine sleeps, so re-read the clock

# What run() returns when the chat had another turn going, so nothing was asked.
BUSY = object()

log = logging.getLogger(__name__)


@dataclass(eq=False)
class _Held:
    session_id: str
    payload: Any
    engine: str
    scope: str
    notice: str
    attempt: int        # retries already made
    reset_at: float     # 0 when the provider gave no time
    held_at: float
    reason: str = ""    # why it will not run by itself; empty means booked
    due: float = 0.0
    ticket: object = None  # identifies the current booking; older timers no longer match
    dropped: dict | None = None  # cancelled while being asked; matters only if run() says BUSY


def _epoch(value: Any) -> float:
    try:
        number = 0.0 if isinstance(value, bool) else float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return number if math.isfinite(number) and number > 0 else 0.0


class ResumeBook:
    """Safe to call from the event loop and from worker threads.

    run(session_id, payload, attempt): coroutine function that really asks again. It returns
        BUSY when another turn held the chat and it did not ask; the question then keeps waiting.
    busy(session_id): True while another turn runs in that chat. Asked when the time comes,
        with the book locked, so it must return at once.
    publish(message): hands one browser message over. It is called while the book is locked,
        to keep messages in order, so it must return at once and accept any thread.
    now(): wall clock in epoch seconds.
    """

    def __init__(self, run: Callable[[str, Any, int], Awaitable[Any]],
                 publish: Callable[[dict], Any] = lambda message: None,
                 now: Callable[[], float] = time.time, poll: float = POLL_SECONDS,
                 busy: Callable[[str], Any] = lambda session_id: False):
        self._run, self._publish, self._now, self._poll, self._busy = run, publish, now, poll, busy
        self._lock = threading.RLock()
        self._held: dict[str, _Held] = {}
        self._running: dict[str, _Held] = {}
        self._tasks: set[asyncio.Task] = set()  # the loop itself keeps only weak references
        self._loop: asyncio.AbstractEventLoop | None = None

    # What the chat side calls

    def hold(self, session_id: str, payload: Any, *, reset_epoch: Any = 0, engine: str = "",
             scope: str = "", notice: str = "", attempt: int = 0, partial: bool = False,
             auto: bool = True) -> dict:
        """Keep a question that hit the limit, replacing any older one. Returns the message sent."""
        with self._lock:
            self._sweep()
            now = self._now()
            held = _Held(session_id, payload, engine or "", scope or "", notice or "",
                         max(0, int(attempt or 0)), _epoch(reset_epoch), now)
            if partial:
                held.reason = "partial"
            elif held.attempt >= MAX_ATTEMPTS:
                held.reason = "max_attempts"
            elif not held.reset_at:
                held.reason = "no_reset"
            elif held.reset_at - now > HORIZON_SECONDS:
                held.reason = "too_far"
            elif not auto:
                held.reason = "off"
            else:
                self._book(held)
            self._held[session_id] = held
            return self._announce(held)

    def set_auto(self, session_id: Any, enabled: Any) -> bool:
        """Customer ticked or unticked the box. False when nothing is waiting."""
        with self._lock:
            held = self._find(session_id)
            if held is None or not isinstance(enabled, bool):
                return False
            if enabled and held.reason == "off":
                self._book(held)
            elif not enabled and not held.reason:
                held.reason, held.due, held.ticket = "off", 0.0, None
                held.held_at = self._now()
            self._announce(held)  # even when nothing changed: the page may have guessed ahead
            return True

    def resume_now(self, session_id: Any) -> bool:
        """Ask again at once. False when nothing is waiting, or when no loop can run it."""
        with self._lock:
            held = self._find(session_id)
            if held is None:
                return False
            if self._start(held):
                return True
            self._announce(held)
            return False

    def cancel(self, session_id: Any, *, stopped: bool = False) -> bool:
        """Forget the waiting question. False when there was none, or it is already being asked."""
        with self._lock:
            if not isinstance(session_id, str):
                return False
            more = {"reason": "stopped"} if stopped else {}
            held = self._held.pop(session_id, None)
            if held is None:
                if session_id in self._running:
                    self._running[session_id].dropped = more
                return False
            self._send(session_id, "cancelled", **more)
            return True

    def waiting(self) -> list[dict]:
        """Every waiting question, for the `resumes` list of the hello message."""
        with self._lock:
            self._sweep()
            return [self._fields(held) for held in self._held.values()]

    def running(self) -> list[dict]:
        """Messages for retries in progress; send them right after hello."""
        with self._lock:
            return [{"type": "resume", "session_id": sid, "state": "running"} for sid in self._running]

    # Booking and running

    def _live_loop(self) -> asyncio.AbstractEventLoop | None:
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            if self._loop is not None and not self._loop.is_running():
                self._loop = None
        return self._loop

    def _post(self, callback: Callable, *args: Any) -> bool:
        loop = self._live_loop()
        try:
            if loop is not None:
                loop.call_soon_threadsafe(callback, *args)
                return True
        except RuntimeError:  # closed between the check and the call
            pass
        return False

    def _book(self, held: _Held) -> None:
        ticket = object()
        if self._post(self._tick, held, ticket):
            held.reason, held.ticket = "", ticket
            held.due = max(held.reset_at, self._now()) + MARGIN_SECONDS
        else:
            held.reason = "off"  # the one reason the customer can undo later
            log.warning("retry not booked for chat %s: no running event loop", held.session_id)

    def _tick(self, held: _Held, ticket: object) -> None:
        with self._lock:
            if self._held.get(held.session_id) is not held or held.ticket is not ticket:
                return
            left = held.due - self._now()
            if left <= 0 and self._chat_busy(held.session_id):
                left = self._poll  # stays booked and uncounted; look again at the next check
            if left > 0:
                wait = min(left, self._poll)
                asyncio.get_running_loop().call_later(wait, self._tick, held, ticket)
            else:
                self._start(held)

    def _chat_busy(self, session_id: str) -> bool:
        try:
            return bool(self._busy(session_id))
        except Exception as error:
            log.error("busy check failed for chat %s: %s", session_id, type(error).__name__)
            return False

    def _start(self, held: _Held) -> bool:
        if not self._post(self._spawn, held):
            return False
        del self._held[held.session_id]
        self._running[held.session_id] = held
        self._send(held.session_id, "running")
        return True

    def _spawn(self, held: _Held) -> None:
        task = asyncio.get_running_loop().create_task(self._ask(held))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _ask(self, held: _Held) -> None:
        sid, failed, busy = held.session_id, False, False
        try:
            busy = await self._run(sid, held.payload, held.attempt + 1) is BUSY
        except Exception as error:  # type only: the text may quote the chat
            failed = True
            log.error("retry failed for chat %s: %s", sid, type(error).__name__)
        finally:
            with self._lock:
                if self._running.get(sid) is held:
                    del self._running[sid]
                    if sid in self._held:
                        pass  # a newer question took the place meanwhile
                    elif failed:
                        self._send(sid, "gone")  # or the card would say "running" forever
                    elif busy and held.dropped is not None:
                        self._send(sid, "cancelled", **held.dropped)
                    elif busy:
                        self._wait_again(held)

    def _wait_again(self, held: _Held) -> None:
        # Not asked, so not counted: back in the book exactly as it was.
        self._held[held.session_id] = held
        if not held.reason:
            held.ticket = object()
            asyncio.get_running_loop().call_later(self._poll, self._tick, held, held.ticket)
        self._announce(held)

    # Lookup and messages

    def _find(self, session_id: Any) -> _Held | None:
        held = self._held.get(session_id) if isinstance(session_id, str) else None
        if held is None and isinstance(session_id, str) and session_id not in self._running:
            self._send(session_id, "gone")
        return held

    def _sweep(self) -> None:
        limit = self._now() - KEEP_SECONDS
        for held in [h for h in self._held.values() if h.reason and h.held_at < limit]:
            del self._held[held.session_id]
            self._send(held.session_id, "gone")

    def _fields(self, held: _Held) -> dict:
        at = held.due or held.reset_at
        return {
            "session_id": held.session_id, "resume_at": math.ceil(at),
            "wait_seconds": max(0, math.ceil(at - self._now())) if at else 0,
            "engine": held.engine, "scope": held.scope, "auto": not held.reason,
            "reason": held.reason, "attempt": held.attempt, "max_attempts": MAX_ATTEMPTS,
            "notice": held.notice,
        }

    def _announce(self, held: _Held) -> dict:
        fields = self._fields(held)
        return self._send(state="off" if held.reason else "scheduled", **fields)

    def _send(self, session_id: str, state: str, **more: Any) -> dict:
        message = {"type": "resume", "session_id": session_id, "state": state, **more}
        try:
            self._publish(message)
        except Exception as error:
            log.error("could not publish retry state: %s", type(error).__name__)
        return message
