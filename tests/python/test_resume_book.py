"""Run: python tests/python/test_resume_book.py"""
import asyncio
import logging
import re
import sys
import threading

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import resume_book as rb

M, DAY = rb.MARGIN_SECONDS, rb.HORIZON_SECONDS
T0 = 1_800_000_000.0


class World:
    def __init__(self, run=None):
        self.time, self.runs, self.sent, self.busy = T0, [], [], False

        async def default(sid, payload, attempt):
            self.runs.append((sid, payload, attempt))
        self.book = rb.ResumeBook(run or default, self.sent.append, lambda: self.time, poll=0.002,
                                  busy=lambda sid: self.busy)

    async def to(self, seconds):
        self.time = T0 + seconds
        await asyncio.sleep(0.05)

    def states(self):
        return [m["state"] for m in self.sent]


async def m1_m2_runs_once_after_margin_without_a_browser():
    w = World()
    msg = w.book.hold("a", "q", reset_epoch=T0 + 100, engine="codex", scope="5h", notice="n")
    assert msg == {"type": "resume", "session_id": "a", "state": "scheduled", "resume_at": T0 + 100 + M,
                   "wait_seconds": 100 + M, "engine": "codex", "scope": "5h", "auto": True, "reason": "",
                   "attempt": 0, "max_attempts": 3, "notice": "n"}, msg
    await w.to(100 + M - 1)
    assert not w.runs
    await w.to(100 + M)
    await w.to(9999)
    assert w.runs == [("a", "q", 1)] and w.states() == ["scheduled", "running"]


async def m3_m4_m5_reasons_priority_and_kept():
    w = World()
    late = T0 + DAY + 1
    for want, args in [
        ("partial", dict(partial=True, attempt=3, auto=False)), ("no_reset", dict(reset_epoch=0, auto=False)),
        ("no_reset", dict(reset_epoch=float("nan"))), ("no_reset", dict(reset_epoch="soon")),
        ("too_far", dict(reset_epoch=late, auto=False)), ("off", dict(auto=False)),
        ("max_attempts", dict(attempt=3, auto=False)), ("", dict(reset_epoch=T0 + DAY)), ("", dict(attempt=2)),
    ]:
        msg = w.book.hold("a", "q", **{"reset_epoch": T0 + 9, **args})
        assert (msg["reason"], msg["auto"]) == (want, not want), (want, msg)
        assert msg["state"] == ("off" if want else "scheduled")
        assert len(w.book.waiting()) == 1
    w.book.hold("a", "q", partial=True)
    await w.to(DAY)
    assert not w.runs and w.book.resume_now("a")
    await w.to(DAY)
    assert w.runs == [("a", "q", 1)]


async def m6_turning_on_only_undoes_off():
    w = World()
    w.book.hold("p", "q", reset_epoch=T0 + 9, partial=True)
    assert w.book.set_auto("p", True) and w.sent[-1]["reason"] == "partial"
    w.book.hold("a", "q", reset_epoch=T0 + 90, auto=False)
    await w.to(500)
    assert not w.runs
    w.book.set_auto("a", True)
    assert w.sent[-1]["resume_at"] == T0 + 500 + M
    await w.to(500 + M - 1)
    assert not w.runs
    await w.to(500 + M)
    assert len(w.runs) == 1


async def m7_off_keeps_the_question_and_quick_toggle_runs_once():
    w = World()
    w.book.hold("a", "q", reset_epoch=T0 + 9)
    w.book.set_auto("a", False)
    assert w.sent[-1]["reason"] == "off" and w.sent[-1]["resume_at"] == T0 + 9
    await w.to(500)
    assert not w.runs and len(w.book.waiting()) == 1
    for flag in (True, False, True, "yes"):
        w.book.set_auto("a", flag)
    await w.to(9999)
    assert len(w.runs) == 1


async def m8_now_counts_and_reports_nothing_waiting():
    w = World()
    w.book.hold("a", "q", reset_epoch=T0 + 9, attempt=1)
    assert w.book.resume_now("a") and not w.book.resume_now("a")
    await w.to(9999)
    assert w.runs == [("a", "q", 2)]
    assert not w.book.resume_now("ghost") and w.sent[-1]["state"] == "gone"
    assert not w.book.resume_now(["x"]) and not w.book.set_auto(None, True)  # L1


async def m9_cancel():
    w = World()
    w.book.hold("a", "q", reset_epoch=T0 + 9)
    assert w.book.cancel("a") and not w.book.cancel("a") and "reason" not in w.sent[-1]
    w.book.hold("a", "q", reset_epoch=T0 + 9)
    assert w.book.cancel("a", stopped=True) and w.sent[-1]["reason"] == "stopped"
    await w.to(9999)
    assert not w.runs


async def m10_newer_question_replaces():
    w = World()
    w.book.hold("a", "old", reset_epoch=T0 + 9)
    w.book.hold("a", "new", reset_epoch=T0 + 900)
    await w.to(800)
    assert not w.runs
    await w.to(900 + M)
    assert w.runs == [("a", "new", 1)]


async def m11_list_and_cleanup():
    w = World()
    w.book.hold("a", "q", reset_epoch=T0 + 9, partial=True)
    w.book.hold("b", "q", reset_epoch=T0 + 60)
    items = w.book.waiting()
    assert [i["session_id"] for i in items] == ["a", "b"] and not {"state", "type"} & set(items[0])
    w.time = T0 + 7 * DAY
    assert "a" in [i["session_id"] for i in w.book.waiting()]
    w.time = T0 + rb.KEEP_SECONDS + 1
    assert "a" not in [i["session_id"] for i in w.book.waiting()] and w.sent[-1]["state"] == "gone"


async def m12_failure_is_logged_and_new_limit_keeps_counting():
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    logging.getLogger("resume_book").addHandler(handler)

    async def broken(sid, payload, attempt):
        raise ValueError("secret text")
    w = World(broken)
    w.book.hold("a", "q", reset_epoch=T0)
    await w.to(M)
    assert w.states()[-1] == "gone" and lines and "secret" not in str(lines) and not w.book.running()
    seen = []

    async def limited(sid, payload, attempt):
        seen.append(attempt)
        w2.book.hold(sid, payload, reset_epoch=w2.time, attempt=attempt)
    w2 = World(limited)
    w2.book.hold("a", "q", reset_epoch=T0)
    for step in range(1, 7):
        await w2.to(step * M)
    assert seen == [1, 2, 3] and w2.sent[-1]["reason"] == "max_attempts" and w2.sent[-1]["attempt"] == 3


async def m14_cancel_racing_the_timer_from_a_thread():
    outcomes = set()
    for i in range(300):
        w = World()
        w.book.hold("a", "q", reset_epoch=T0)
        w.time = T0 + M
        got = []
        threads = [threading.Thread(target=lambda: got.append(w.book.cancel("a"))),
                   threading.Thread(target=lambda: got.append(w.book.resume_now("a")))]
        for t in threads[::1 if i % 2 else -1]:
            t.start()
            await asyncio.sleep(0.001 * (i % 3))
        for t in threads:
            t.join()
        await asyncio.sleep(0.004)
        cancelled = "cancelled" in w.states()
        assert len(w.runs) == (0 if cancelled else 1), (w.runs, w.states())
        outcomes.add(cancelled)
    assert outcomes == {True, False}, outcomes


async def n4_busy_chat_at_due_time_keeps_the_booking_uncounted():
    w = World()
    w.busy = True
    for sid in "ab":
        w.book.hold(sid, "q", reset_epoch=T0, attempt=1)
    await w.to(M)  # the boundary: due, but another turn holds the chat
    assert not w.runs and w.states() == ["scheduled"] * 2 and w.book.waiting()[0]["attempt"] == 1
    assert w.book.cancel("b", stopped=True) and w.sent[-1]["reason"] == "stopped"  # M9 while waiting
    w.busy = False
    await w.to(M + 1)
    assert w.runs == [("a", "q", 2)]


async def n4_run_answers_busy_then_waits_again_or_stays_cancelled():
    calls = []

    async def run(sid, payload, attempt):
        calls.append(attempt)
        if len(calls) == 2:
            assert not w.book.cancel(sid)  # a new message lands while the asker finds the chat busy
        return rb.BUSY
    w = World(run)
    w.book.hold("a", "q", reset_epoch=T0)
    await w.to(M)
    assert calls == [1, 1] and not w.book.waiting() and (w.sent[2]["wait_seconds"], w.sent[2]["attempt"]) == (0, 0)
    assert w.states() == ["scheduled", "running", "scheduled", "running", "cancelled"]


async def t10_running_is_listed_until_done():
    gate = asyncio.Event()

    async def slow(sid, payload, attempt):
        await gate.wait()
    w = World(slow)
    w.book.hold("a", "q", reset_epoch=T0)
    w.book.resume_now("a")
    await w.to(1)
    assert w.book.running() == [{"type": "resume", "session_id": "a", "state": "running"}]
    gate.set()
    await w.to(2)
    assert not w.book.running()


async def l3_threads_book_through_the_known_loop():
    w = World()
    w.book.hold("x", "q", reset_epoch=T0)
    await asyncio.to_thread(w.book.hold, "a", "q", reset_epoch=T0)
    await w.to(M)
    assert sorted(r[0] for r in w.runs) == ["a", "x"]


def l3_no_loop_keeps_the_question():
    w = World()
    msg = w.book.hold("a", "q", reset_epoch=T0 + 9)
    assert (msg["auto"], msg["reason"]) == (False, "off") and len(w.book.waiting()) == 1
    assert not w.book.resume_now("a") and len(w.book.waiting()) == 1


async def l4_wall_clock_jump_after_sleep_runs_once():
    w = World()
    w.book.hold("a", "q", reset_epoch=T0 + 3600)
    await w.to(1)
    await w.to(8 * 3600)
    await w.to(9 * 3600)
    assert len(w.runs) == 1


if __name__ == "__main__":
    logging.getLogger("resume_book").propagate = False
    cases = [fn for name, fn in list(globals().items()) if re.match(r"[mtln]\d", name)]
    bad = 0
    for fn in cases:
        try:
            result = fn()
            if result is not None:
                asyncio.run(result)
            print("ok  ", fn.__name__)
        except Exception as error:
            bad += 1
            print("FAIL", fn.__name__, repr(error))
    print(f"{len(cases) - bad}/{len(cases)}")
    sys.exit(bool(bad))
