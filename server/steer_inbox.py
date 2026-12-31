"""Holding what the owner types while Naota is still busy with a turn.

The dashboard once threw such a message away and the server said no. Claude Code works a
mid-turn message in at its next step; Codex names that "steer" (Enter) and adds "queue" (Tab,
runs later). Naota offers both on every brain:

- A turn able to take input on the way picks the waiting messages up at its next step (Claude
  Code after every tool call via a PostToolUse hook; the API engines ahead of the next model
  round, tacked onto the last tool result).
- Anything that turn never picked up (a one-shot CLI engine, or a turn already writing its last
  answer) runs as the following turn of the same chat once it ends, so nothing goes missing.

On arrival the message is already saved as an ordinary user message; this module just keeps it
until some turn reads it. Everything lives in memory: a restart drops the waiting notes, while
their user messages stay in the chat history.
"""

from __future__ import annotations

import contextlib
import contextvars
import itertools
import threading
import time
from collections.abc import Callable

MAX_PENDING = 10
MAX_CHARS = 8000

_TURN_SID: contextvars.ContextVar[str] = contextvars.ContextVar('naota_steer_sid', default='')

# Vietnamese on purpose: the model reads these lines.
_GOAL_LINE = (
    'Đây là lời bổ sung cho mục tiêu đang theo đuổi (khối [MỤC TIÊU:] của lượt này): gộp nó '
    'vào điều kiện mục tiêu, làm tiếp mục tiêu theo hướng đã chỉnh, và khi báo dòng NAOTA_GOAL '
    'thì tính cả phần bổ sung này.\n'
)
_HOW_TO_USE = (
    'Nếu đó là sửa hướng hay bổ sung cho việc đang làm, áp dụng ngay từ bước kế tiếp. Nếu là '
    'một việc mới, độc lập, hãy nhận luôn: làm song song (giao việc nền hoặc sub-agent nếu có) '
    'hoặc làm ngay sau phần đang dở, rồi trả lời cả hai trong câu trả lời cuối. Đừng bỏ qua tin '
    'này.\n'
)
_AFTER_TURN = 'trong lúc lượt trước còn đang chạy; lượt trước đã xong.'


def note_for(texts: list[str], goal: bool = False) -> str:
    """The text a running turn reads: the owner's own words in fences and how to handle them.

    With `goal` the turn is a /goal round (2026-11-16) and the message joins the goal rather
    than standing alone."""
    if not texts:
        return ''
    total = len(texts)
    label = 'một tin' if total == 1 else f'{total} tin'
    blocks = '\n\n'.join(f'<<<\n{body}\n>>>' for body in texts)
    goal_part = _GOAL_LINE if goal else ''
    return (
        f'\n\n[Naota] Người dùng vừa gửi thêm {label} trong lúc bạn đang làm. '
        f'Đây là lời của chính họ:\n{blocks}\n{goal_part}{_HOW_TO_USE}'
    )


def followup_prompt(texts: list[str], cut: object | None = None) -> str:
    """The prompt for the turn that handles the leftovers after the previous turn ended.

    `cut` (chat_runtime.ChatJob) is that turn when "Send now" cut it short: the model is told to
    read these messages first and then finish what was left. What it was asked, what it had written
    and which steps had started are spelled out, since an engine without a thread of its own gets
    only a digest of the chat."""
    if cut is not None:
        return _cut_prompt(texts, list(cut.asked), cut.text, list(cut.steps))
    total = len(texts)
    if total == 1:
        lead, ask = 'Tin dưới đây', 'Giờ làm theo tin này:'
    else:
        lead, ask = f'{total} tin dưới đây', 'Giờ làm theo các tin này, theo đúng thứ tự:'
    body = '\n\n'.join(texts)
    return f'[Naota] {lead} người dùng gửi {_AFTER_TURN} {ask}\n\n{body}'


def _cut_prompt(texts: list[str], asked: list[str], written: str, steps: list[str]) -> str:
    words = '\n\n'.join(f'<<<\n{body}\n>>>' for body in texts)
    done = ''
    if asked:
        open_work = '\n\n'.join(f'<<<\n{body[:2000]}\n>>>' for body in asked)
        done += f'Việc đang làm dở, đúng lời người dùng:\n{open_work}\n'
    if str(written or '').strip():
        done += f'Phần lượt trước đã viết ra (đoạn cuối):\n<<<\n{written.strip()[-3000:]}\n>>>\n'
    if steps:
        listed = '\n'.join(f'- {step}' for step in steps)
        done += f'Các bước lượt trước đã gọi, theo thứ tự (bước cuối có thể bị ngắt giữa chừng):\n{listed}\n'
    return (
        '[Naota] Người dùng vừa bấm "Gửi ngay": lượt trước bị ngắt giữa chừng để bạn đọc tin này '
        f'trước. Đây là lời của chính họ:\n{words}\n{done}'
        'Làm theo tin này trước, rồi làm nốt phần việc lượt trước còn dở, trừ khi tin này bảo bỏ '
        'hay đổi hướng. Phần nào đã xong thì giữ, đừng làm lại. Việc đã gửi ra ngoài (nhắn tin, '
        'đăng bài, tạo đơn...) phải kiểm xem đã đi chưa trước khi làm tiếp, đừng gửi hai lần.'
    )


def _notify(listener: Callable | None, *payload) -> None:
    # A broken listener must never cost the turn the messages it just read.
    if listener is not None:
        with contextlib.suppress(Exception):
            listener(*payload)


class SteerInbox:
    def __init__(self, clock: Callable[[], float] = time.time):
        self._mutex = threading.Lock()
        self._held: dict[str, list[dict]] = {}
        # sid -> can the running turn take input mid-way; a key here means a turn is running.
        self._active: dict[str, bool] = {}
        self._sid_by_tag: dict[str, str] = {}
        self._serial = itertools.count(1)
        self._time_source = clock
        self.on_read: Callable[[str, list[int]], None] | None = None
        # Per turn: where a message it reads is written into chat history (chat channels). The
        # web dashboard saves on arrival, but a channel turn knows its stored session only after
        # it has started.
        self._history_hooks: dict[str, Callable[[list[str]], None]] = {}
        # Per turn: who is told the ids of the held messages it reads (inbox agent panel stream).
        self._id_hooks: dict[str, Callable[[list[int]], None]] = {}
        # Messages waiting for a turn with no inbox to hold them (a workflow run, a full queue):
        # page reference -> chat. Taking one off this shelf decides who has it: the turn that is
        # about to run it, or the owner who takes it back.
        self._shelf: dict[str, str] = {}

    # Lifetime of one turn.
    def open(self, sid: str, tag: str = '') -> contextvars.Token:
        """A turn of this chat starts and takes input mid-way until some engine says it cannot."""
        with self._mutex:
            self._active[sid] = True
            if tag:
                self._sid_by_tag[tag] = sid
        return _TURN_SID.set(sid)

    def attach_tag(self, sid: str, tag: str) -> None:
        """Note the engine tag of `sid`'s turn once its engine exists (a Team step, 18/11/2026),
        so the Claude Code hook can locate the turn. Dropped when the turn closes."""
        with self._mutex:
            if sid in self._active and tag:
                self._sid_by_tag[tag] = sid

    def has_tag(self, tag: str) -> bool:
        with self._mutex:
            return bool(tag) and self._sid_by_tag.get(tag, '') in self._active

    def set_live(self, sid: str, live: bool) -> None:
        with self._mutex:
            if sid in self._active:
                self._active[sid] = bool(live)

    def close(self, sid: str, tag: str = '', token: contextvars.Token | None = None) -> list[dict]:
        """The turn ended: forget it and hand back what it never read, to run as the next turn."""
        with self._mutex:
            self._active.pop(sid, None)
            self._history_hooks.pop(sid, None)
            self._id_hooks.pop(sid, None)
            if tag:
                self._sid_by_tag.pop(tag, None)
            # attach_tag may have added more tags for this same sid.
            self._sid_by_tag = {k: v for k, v in self._sid_by_tag.items() if v != sid}
            # A goal message (put with goal=True) is never handed back: the dashboard rolls it
            # into the next goal round, so a turn of its own would repeat it and race that round.
            leftover = [m for m in self._held.pop(sid, []) if not m.get('goal')]
        if token is not None:
            with contextlib.suppress(ValueError):
                _TURN_SID.reset(token)
        return leftover

    def set_sink(self, sid: str, sink: Callable[[list[str]], None] | None) -> None:
        """While `sid`'s turn runs, `sink(texts)` gets every message that turn reads."""
        self._register(self._history_hooks, sid, sink)

    def watch(self, sid: str, fn: Callable[[list[int]], None] | None) -> None:
        """While `sid`'s turn runs, `fn(ids)` is told the ids of the held messages it reads. It
        runs on whichever thread the engine reads from and is dropped when the turn closes."""
        self._register(self._id_hooks, sid, fn)

    def _register(self, table, sid, callback):
        with self._mutex:
            if callback is not None and sid in self._active:
                table[sid] = callback

    def drop(self, sid: str) -> list[dict]:
        """Throw away what waits for `sid`'s turn while the turn goes on (a /stop on a channel)."""
        with self._mutex:
            return self._held.pop(sid, [])

    def recall(self, sid: str, entry_id: int) -> dict | None:
        """The owner takes back one message no turn has read yet; None when it is too late."""
        with self._mutex:
            pending = self._held.get(sid, [])
            for index, entry in enumerate(pending):
                if entry['id'] == entry_id:
                    return pending.pop(index)
        return None

    def waiting(self, sid: str) -> list[dict]:
        """What waits for this chat's turn right now, left where it is."""
        with self._mutex:
            return [dict(entry) for entry in self._held.get(sid, [])]

    def holds(self, sid: str, entry_id: int) -> bool:
        return any(entry['id'] == entry_id for entry in self.waiting(sid))

    def shelve(self, ref: str, sid: str) -> None:
        with self._mutex:
            if ref:
                self._shelf[ref] = sid

    def unshelve(self, ref: str, sid: str) -> bool:
        """Take a waiting message off the shelf; False when someone else already has."""
        with self._mutex:
            if self._shelf.get(ref) != sid:
                return False
            del self._shelf[ref]
            return True

    def requeue(self, sid: str, items: list[dict]) -> bool:
        """Put back messages an engine took but could not pass on (Codex turned a steer down as
        its turn had just ended), in front of newer ones so the next turn keeps the order. False
        once the turn is gone."""
        with self._mutex:
            accepted = bool(items) and sid in self._active
            if accepted:
                self._held[sid] = list(items) + self._held.get(sid, [])
            return accepted

    def running(self, sid: str) -> bool:
        with self._mutex:
            return sid in self._active

    def live(self, sid: str) -> bool:
        with self._mutex:
            return self._active.get(sid) is True

    # The owner sends something.
    def put(self, sid: str, text: str, goal: bool = False) -> dict | None:
        """Keep one message for `sid`'s running turn; None with no running turn or a full queue.

        `goal`: typed during a /goal; the turn reads it as part of that goal and it never turns
        into a turn of its own."""
        body = str(text or '').strip()[:MAX_CHARS]
        if body:
            with self._mutex:
                if sid in self._active:
                    pending = self._held.setdefault(sid, [])
                    if len(pending) < MAX_PENDING:
                        entry = {'id': next(self._serial), 'text': body, 'at': self._time_source()}
                        if goal:
                            entry['goal'] = True
                        pending.append(entry)
                        return dict(entry)
        return None

    # A running turn reads.
    def take(self, sid: str) -> list[dict]:
        with self._mutex:
            batch = self._held.pop(sid, [])
            sink, watcher = self._history_hooks.get(sid), self._id_hooks.get(sid)
        if batch:
            numbers = [m['id'] for m in batch]
            _notify(sink, [m['text'] for m in batch])
            _notify(watcher, numbers)
            if self.on_read:
                _notify(self.on_read, sid, list(numbers))
        return batch

    def take_note(self, sid: str) -> str:
        if not sid:
            return ''
        batch = self.take(sid)
        return note_for([m['text'] for m in batch], goal=any(m.get('goal') for m in batch))

    def take_note_current(self) -> str:
        """For the tool loops of the API engines: the note of the chat turn in this context."""
        return self.take_note(current_sid())

    def take_note_for_tag(self, tag: str) -> str:
        """For the Claude Code hook, which knows its own turn tag but not the chat id."""
        with self._mutex:
            owner = self._sid_by_tag.get(tag or '', '')
        return self.take_note(owner)


def current_sid() -> str:
    """The chat whose turn runs in this context, or "" outside of one."""
    return _TURN_SID.get()


INBOX = SteerInbox()
