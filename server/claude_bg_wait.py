"""Hold a Claude Code chat turn open for as long as the background work it launched keeps running.

This lives apart from ``claude_sdk_engine.py`` because that file must stay byte for byte the source
the native trial path was qualified on (test_plan_limits.py and test_improvement_view_reservations.py
guard it). The wait is therefore hooked into ``claude_warm.py``: the owner's chat lane, which every
dashboard turn uses while the warm pool has room. The plain lane of ``claude_sdk_engine.py``
(background lanes, or a machine with the warm pool off) keeps stopping at the first ResultMessage
until it is qualified again.

What went wrong before: a turn that started a background shell or a sub-agent stopped at its first
ResultMessage. Naota disconnected, Claude Code exited and its tasks died with it, and the follow-up
that should have read their output never arrived. Windows cannot adopt the leftover processes
(tien_trinh_nen) either. The turn now stays connected while Claude Code reports running tasks,
streams the follow-up turn Claude Code starts on its own, and nudges once when nothing comes.
"""

from __future__ import annotations

import localefmt

# Default for NAOTA_CLAUDE_BG_WAIT, in seconds. Set to 0 for the old behaviour of not waiting.
BG_WAIT_DEFAULT = '1800'
# How long Claude Code may stay quiet after its tasks end before Naota asks it to continue.
BG_NUDGE_S = 20.0
# A follow-up may start fresh background work; one turn waits at most this many times.
BG_MAX_ROUNDS = 5
BG_NUDGE = (
    '[Naota] Các việc chạy nền của lượt này đã xong. Đọc kết quả của chúng, làm nốt phần việc '
    'đang dở rồi báo kết quả cho người dùng. Đừng bật thêm việc nền mới nếu không thật cần.'
)

_WAITED_POSIX = (
    '\n\n_(Naota đã chờ việc chạy nền {m} phút. Việc vẫn đang chạy tiếp, nên '
    'lượt này ngừng chờ để khung chat không bị giữ. NAOTA_CLAUDE_BG_WAIT đổi thời gian '
    'chờ.)_',
    '\n\n_(Naota waited {m} minutes for the background work. It is still '
    'running, so this turn stops waiting and frees the chat. NAOTA_CLAUDE_BG_WAIT '
    'changes the wait.)_',
)
_WAITED_OTHER = (
    '\n\n_(Naota đã chờ việc chạy nền {m} phút mà chưa xong nên ngừng chờ. Nhắn '
    '"làm tiếp" khi muốn xem kết quả; NAOTA_CLAUDE_BG_WAIT đổi thời gian chờ.)_',
    '\n\n_(Naota waited {m} minutes for the background work and it is still not '
    'done, so it stopped waiting. Send "carry on" when you want the result; '
    'NAOTA_CLAUDE_BG_WAIT changes the wait.)_',
)


def _is_top_level_output(msg) -> bool:
    """True for real output of the main agent: no keep-alive ping, nothing from a sub-agent."""
    import claude_agent_sdk as sdk

    if isinstance(msg, sdk.StreamEvent):
        is_ping = (msg.event or {}).get('type') == 'ping'
        return not is_ping and not msg.parent_tool_use_id
    return isinstance(msg, sdk.AssistantMessage) and not msg.parent_tool_use_id


class BackgroundWait:
    """Bookkeeping for keeping a turn alive during background tasks; it does no I/O itself.

    The read loop asks ``due`` for its next timeout, passes each message to ``observe`` and each
    event to ``merge``, and consults ``keep_going`` whenever a ResultMessage arrives. The running
    tasks are ``_CompletionWatch.tasks``, the ids Claude Code reported started and not yet ended.
    """

    def __init__(self, cap, nudge_after=None, max_rounds=None):
        self._cap_s = cap
        self._quiet_s = BG_NUDGE_S if nudge_after is None else nudge_after
        self._max_waits = BG_MAX_ROUNDS if max_rounds is None else max_rounds
        self._waits = 0
        self._ends_at = None
        # Text of the answer when the current wait began, and the text of the latest final event.
        self._prefix = ''
        self._latest = ''
        self._reset(active=False)

    def _reset(self, active: bool) -> None:
        self._active = active
        self._resumed = False
        self._poked = False
        self._quiet_from = None

    def keep_going(self, msg, completion, now) -> bool:
        """At a ResultMessage, True while tasks still run, so the loop reads another turn."""
        wait = (
            bool(self._cap_s)
            and not getattr(msg, 'is_error', False)
            and bool(completion.tasks)
            and self._waits < self._max_waits
        )
        if wait:
            if self._ends_at is None:
                self._ends_at = now + self._cap_s
            self._waits += 1
            # The end_turn timer set for the first answer would otherwise cut this wait short.
            completion.deadline = None
            self._prefix = self._latest
            self._reset(active=True)
        else:
            self._active = False
        return wait

    def due(self, completion, now):
        """While waiting, (seconds, reason) bounding the next read; None when not waiting.

        'bg' is the overall cap. 'bg_nudge' means the tasks have ended, Claude Code has stayed
        silent since, and the nudge comes due before the cap does.
        """
        result = None
        if self._active:
            remaining = max(0.0, self._ends_at - now)
            result = (remaining, 'bg')
            if completion.tasks or self._resumed or self._poked:
                self._quiet_from = None
            else:
                if self._quiet_from is None:
                    self._quiet_from = now
                poke_in = max(0.0, self._quiet_from + self._quiet_s - now)
                if poke_in < remaining:
                    result = (poke_in, 'bg_nudge')
        return result

    def observe(self, msg) -> bool:
        """True only for the first message of the follow-up turn (the loop inserts a blank line)."""
        first = self._active and not self._resumed and _is_top_level_output(msg)
        if first:
            self._resumed = True
        return first

    def nudge(self) -> None:
        self._poked = True

    def merge(self, ev: dict) -> dict:
        """Prepend the first answer to the follow-up's final, since chat saves only the LAST one."""
        if ev.get('type') == 'final':
            body = str(ev.get('content') or '')
            if self._prefix and body != self._prefix:
                joined = f'{self._prefix}\n\n{body}' if body else self._prefix
                ev = dict(ev, content=joined)
            self._latest = str(ev.get('content') or '')
        return ev

    def gave_up_text(self) -> str:
        # The Claude process stays up for its tasks (claude_warm._linger); on POSIX Naota adopts them
        # when the turn ends (tien_trinh_nen), so that notice says so and promises a report.
        from tien_trinh_nen import POSIX

        vi, en = _WAITED_POSIX if POSIX else _WAITED_OTHER
        m = int((self._cap_s or 0) // 60)
        return localefmt.chu(vi.format(m=m), en.format(m=m))


def bg_wait_cap():
    """Seconds a turn may be held open for background work; None when the wait is turned off."""
    import claude_sdk_engine

    return claude_sdk_engine.tran_watchdog('NAOTA_CLAUDE_BG_WAIT', BG_WAIT_DEFAULT)
