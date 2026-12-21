"""Keep a Claude Code chat turn open while the work it started in the background is still running.

Why a separate module: ``claude_sdk_engine.py`` has to stay exactly the source that the native
trial path was qualified on (test_plan_limits.py and test_improvement_view_reservations.py check
that). So the wait is wired into ``claude_warm.py``, the owner's chat lane that dashboard turns
take whenever the warm pool has a free slot. The plain lane in ``claude_sdk_engine.py`` (used by
background lanes, or when the warm pool is off) still ends at the first ResultMessage until it is
qualified again.

The problem being solved: a turn that started a background shell or a sub-agent used to end at
its first ResultMessage. Naota hung up, Claude Code quit and took those tasks with it, and the
follow-up that was meant to read their output never came. On Windows the leftover processes
cannot be adopted (tien_trinh_nen) either. Now the turn stays connected while Claude Code lists
running tasks, reads the follow-up turn Claude Code opens by itself, and nudges once if it stays
silent.
"""

from __future__ import annotations

import localefmt

# Default for NAOTA_CLAUDE_BG_WAIT, in seconds. Setting it to 0 restores the old, no-wait behaviour.
BG_WAIT_DEFAULT = '1800'
# Seconds of silence after the tasks finish before Naota asks Claude Code to carry on.
BG_NUDGE_S = 20.0
# A follow-up can launch new background work; this caps how many waits one turn may take.
BG_MAX_ROUNDS = 5
BG_NUDGE = (
    '[Naota] Các việc chạy nền của lượt này đã xong. Đọc kết quả của chúng, làm nốt phần việc '
    'đang dở rồi báo kết quả cho người dùng. Đừng bật thêm việc nền mới nếu không thật cần.'
)


def _starts_follow_up(msg) -> bool:
    """Whether ``msg`` is real top-level output (not a ping, not a sub-agent's message)."""
    from claude_agent_sdk import AssistantMessage, StreamEvent

    if isinstance(msg, StreamEvent):
        event_type = (msg.event or {}).get('type')
        return event_type != 'ping' and not msg.parent_tool_use_id
    return isinstance(msg, AssistantMessage) and not msg.parent_tool_use_id


class BackgroundWait:
    """State for holding a turn open during background tasks; performs no I/O of its own.

    The read loop takes its next timeout from ``due``, feeds every message to ``observe`` and
    every event to ``merge``, and asks ``keep_going`` on each ResultMessage. Running tasks are
    ``_CompletionWatch.tasks``: ids Claude Code announced as started and has not closed yet.
    """

    def __init__(self, cap, nudge_after=None, max_rounds=None):
        self._limit_s = cap
        self._nudge_delay = nudge_after if nudge_after is not None else BG_NUDGE_S
        self._round_cap = max_rounds if max_rounds is not None else BG_MAX_ROUNDS
        self._deadline = None
        self._rounds_used = 0
        # The answer as it stood before the current wait, and the newest final event's text.
        self._answer_before = ''
        self._last_final = ''
        self._begin_round(holding=False)

    def _begin_round(self, holding: bool) -> None:
        self._holding = holding
        self._follow_up_started = False
        self._nudged = False
        self._silent_since = None

    def _wait_allowed(self, msg, completion) -> bool:
        enabled = bool(self._limit_s) and not getattr(msg, 'is_error', False)
        return enabled and bool(completion.tasks) and self._rounds_used < self._round_cap

    def keep_going(self, msg, completion, now) -> bool:
        """On a ResultMessage: True while background tasks run, so the loop reads one more turn."""
        if not self._wait_allowed(msg, completion):
            self._holding = False
            return False
        if self._deadline is None:
            self._deadline = now + self._limit_s
        self._rounds_used += 1
        # The end_turn timer armed for the first answer must not end this wait early.
        completion.deadline = None
        self._answer_before = self._last_final
        self._begin_round(holding=True)
        return True

    def due(self, completion, now):
        """(seconds, reason) bounding the loop's next read while waiting, otherwise None.

        'bg' means the overall cap. 'bg_nudge' means the tasks are done, Claude Code has said
        nothing since, and the nudge is due before the cap.
        """
        if not self._holding:
            return None
        left = max(0.0, self._deadline - now)
        if completion.tasks or self._follow_up_started or self._nudged:
            self._silent_since = None
            return left, 'bg'
        if self._silent_since is None:
            self._silent_since = now
        nudge_in = max(0.0, self._silent_since + self._nudge_delay - now)
        return (nudge_in, 'bg_nudge') if nudge_in < left else (left, 'bg')

    def observe(self, msg) -> bool:
        """True exactly once, on the follow-up turn's first message (the loop adds a blank line)."""
        if self._holding and not self._follow_up_started and _starts_follow_up(msg):
            self._follow_up_started = True
            return True
        return False

    def nudge(self) -> None:
        self._nudged = True

    def merge(self, ev: dict) -> dict:
        """Put the first answer before the follow-up's final; chat keeps only the LAST final."""
        if ev.get('type') != 'final':
            return ev
        before = self._answer_before
        text = str(ev.get('content') or '')
        if before and text != before:
            ev = dict(ev, content=f'{before}\n\n{text}' if text else before)
        self._last_final = str(ev.get('content') or '')
        return ev

    def gave_up_text(self) -> str:
        minutes = int((self._limit_s or 0) // 60)
        # The process lives on for its tasks (claude_warm._linger), and on POSIX Naota adopts them
        # once the turn ends (tien_trinh_nen); the notice says so and promises a report.
        import tien_trinh_nen

        if tien_trinh_nen.POSIX:
            return localefmt.chu(
                f'\n\n_(Naota đã chờ việc chạy nền {minutes} phút. Việc vẫn đang chạy tiếp, nên '
                'lượt này ngừng chờ để khung chat không bị giữ. NAOTA_CLAUDE_BG_WAIT đổi thời gian '
                'chờ.)_',
                f'\n\n_(Naota waited {minutes} minutes for the background work. It is still '
                'running, so this turn stops waiting and frees the chat. NAOTA_CLAUDE_BG_WAIT '
                'changes the wait.)_',
            )
        return localefmt.chu(
            f'\n\n_(Naota đã chờ việc chạy nền {minutes} phút mà chưa xong nên ngừng chờ. Nhắn '
            '"làm tiếp" khi muốn xem kết quả; NAOTA_CLAUDE_BG_WAIT đổi thời gian chờ.)_',
            f'\n\n_(Naota waited {minutes} minutes for the background work and it is still not '
            'done, so it stopped waiting. Send "carry on" when you want the result; '
            'NAOTA_CLAUDE_BG_WAIT changes the wait.)_',
        )


def bg_wait_cap():
    """Seconds a turn may stay open for background work, or None when waiting is switched off."""
    from claude_sdk_engine import tran_watchdog

    return tran_watchdog('NAOTA_CLAUDE_BG_WAIT', BG_WAIT_DEFAULT)
