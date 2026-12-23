"""Tests for voice_sample, through run_voice_sample only. Run: python test_voice_sample.py"""
import asyncio
import contextlib
import copy
import types

import _paths  # noqa: F401  (puts server/ on sys.path)
import voice_sample as vs

SETTINGS = {"voice_route": "another_route", "voice_provider": "other", "voice": "old", "deep": {"keep": [1]}}
VOICES = ("alloy", "ash", "ballad", "coral", "cove", "echo", "sage", "shimmer", "verse")  # stand-in list of nine
LISTEN = (1, {"type": "listening"})
ANSWER, SPOKEN = {"type": "answer", "sdp": "answer-sdp"}, {"type": "spoken"}


class Loop(asyncio.SelectorEventLoop):
    now = 0.0  # virtual clock: when nothing is ready, jump to the next timer instead of sleeping

    def time(self):
        return self.now

    def _run_once(self):
        due = [h._when for h in self._scheduled if not h._cancelled]
        if not self._ready and due:
            self.now = max(self.now, min(due))
        super()._run_once()


class Fake:
    def __init__(self, settings, instructions, connect=0, pre=(), talk=2, end="done", quota="", close="ok"):
        self.settings, self.instructions, self.quota_exhausted = settings, instructions, quota
        self.o = types.SimpleNamespace(connect=connect, pre=pre, talk=talk, end=end, close=close)
        self.said, self.closed, self.asked = [], 0, asyncio.Event()

    async def connect(self):
        if self.o.connect < 0:
            raise RuntimeError("cannot reach ChatGPT")
        await asyncio.sleep(self.o.connect)

    async def negotiate(self, sdp):
        return "answer-sdp"

    async def speak(self, text):
        self.said.append((asyncio.get_running_loop().time(), text))
        self.asked.set()

    async def events(self):
        for event in self.o.pre:
            yield event
        if self.o.end == "early":
            return
        await self.asked.wait()
        await asyncio.sleep(self.o.talk)
        if self.o.end == "drop":
            return
        yield {"type": "turn_done"}
        await asyncio.Event().wait()

    async def close(self):
        self.closed += 1
        if self.o.close == "raise":
            raise RuntimeError("close broke")
        if self.o.close == "hang":
            await asyncio.Event().wait()


def offer(voice="cove", sdp="v=0 audio"):
    return (0, {"type": "offer", "sdp": sdp, "voice": voice})


def stop(delay=3):
    return (delay, {"type": "stop"})


async def session(steps, hang=False, route=None, english=False, **connector):
    out = types.SimpleNamespace(sent=[], made=[], rested=[], asked=[], picks=[])
    script = iter(steps)

    async def receive():
        for delay, frame in script:
            await asyncio.sleep(delay)
            return frame
        if hang:
            await asyncio.Event().wait()

    async def send(frame):
        out.sent.append(frame)

    await vs.run_voice_sample(
        settings=SETTINGS, voices=VOICES, receive=receive, send=send, rest_account=out.rested.append,
        pick=lambda vi, en: out.picks.append((vi, en)) or (en if english else vi),
        make_connector=lambda *args: out.made.append(Fake(*args, **connector)) or out.made[-1],
        resolve_route=lambda s: out.asked.append(s) or route or {"engine": "chatgpt", "detail": ""})
    out.end = asyncio.get_running_loop().time()
    out.codes = [f["code"] for f in out.sent if f["type"] == "error"]
    return out


def run(coro):
    with contextlib.closing(Loop()) as loop:
        return loop.run_until_complete(coro)


def usable():
    return run(session([offer(), LISTEN, stop()])).sent == [ANSWER, SPOKEN]


def test_H1_H2_H3_H12_frame_order_and_one_greeting():
    junk = [(0, {"type": "listening"}), offer(), offer("ash"), (0, {"type": "weird"}), (0, {"type": "stop"}), (0, ["x"])]
    out = run(session(junk + [LISTEN, stop()]))
    assert out.sent == [ANSWER, SPOKEN]
    assert out.made[0].said == [(1, vs.GREETING_VI)]  # once, only after "listening" at t=1
    assert out.end == 4 and out.made[0].closed == 1  # spoken at 3, page stop at 4, then closed


def test_H1_H22_exact_contract_greeting_in_each_language():
    vi, en = "Chào bạn, mình là Naota. Hôm nay mình giúp gì được cho bạn?", "Hello, I'm Naota. What can I help you with today?"
    for english, words in ((False, vi), (True, en)):
        out = run(session([offer(), LISTEN, stop()], english=english))
        assert [text for _, text in out.made[0].said] == [words] and out.picks == [(vi, en)]


def test_H4_H8_H21_forced_live_route_private_instructions_settings_untouched():
    before = copy.deepcopy(SETTINGS)
    out = run(session([offer("sage"), LISTEN, stop()]))
    made = out.made[0]
    assert made.settings is out.asked[0] and made.settings is not SETTINGS and SETTINGS == before
    assert made.settings == dict(before, voice_route="chatgpt_live", voice_provider="chatgpt", voice="sage")
    assert made.instructions == vs.INSTRUCTIONS and len(vs.INSTRUCTIONS) <= 400  # contract: 400 chars
    assert out.sent == [ANSWER, SPOKEN] and not out.rested  # nothing else leaves the unit


def test_H5_page_closes_mid_sentence_example_4():
    out = run(session([offer(), LISTEN, (1, None)], talk=20))
    assert out.sent == [ANSWER] and out.end == 2 and out.made[0].closed == 1  # no wait for the turn
    assert usable()


def test_H6_session_limit_40_seconds_boundary():
    inside = run(session([offer(), LISTEN, stop(39)], talk=38.9))  # spoken at 39.9
    assert inside.sent == [ANSWER, SPOKEN] and vs.SESSION_SECONDS == 40 < 45
    late = run(session([offer(), LISTEN], hang=True, talk=39.1))  # would end at 40.1
    assert late.sent == [ANSWER, vs.error_frame("timeout")] and late.end == 40 and late.made[0].closed == 1
    assert run(session([offer()], connect=41, hang=True)).codes == ["timeout"]


def test_H7_second_press_is_busy_example_3():
    async def both():
        first = asyncio.ensure_future(session([offer(), LISTEN, stop()]))
        await asyncio.sleep(0.5)
        second = await session([offer("ash")], hang=True)
        return await first, second
    first, second = run(both())
    assert first.sent == [ANSWER, SPOKEN] and second.sent == [vs.error_frame("busy")] and not second.made
    assert usable()


def test_H9_H20_quota_wins_over_any_surface_error_and_rests_once():
    for kwargs in ({"pre": [{"type": "error", "message": "boom"}]}, {"connect": -1}, {"end": "drop"}):
        out = run(session([offer(), LISTEN], hang=True, quota="plan used up", **kwargs))
        assert out.sent[-1] == {"type": "error", "code": "quota", "message": ""} and out.rested == out.made
    timed = run(session([offer()], hang=True, quota="plan used up"))  # surface error is a timeout
    assert timed.codes == ["quota"] and timed.rested == timed.made and timed.end == 40
    assert not run(session([offer(), LISTEN, stop()], quota="plan used up")).rested  # heard fine: no error


def test_H10_one_error_per_failure():
    out = run(session([offer(), LISTEN], pre=[{"type": "error", "message": "a"}, {"type": "error", "message": "b"}]))
    assert out.sent == [ANSWER, vs.error_frame("failed", "a")] and out.made[0].closed == 1


def test_H13_page_leaves_before_offer_or_before_listening():
    assert run(session([])).sent == [] and run(session([(0, {"type": "stop"})])).made == []
    out = run(session([offer()]))
    assert out.sent == [ANSWER] and out.made[0].said == [] and out.made[0].closed == 1 and usable()


def test_H14_H16_route_check_codes_example_2():
    out = run(session([offer()], hang=True, route={"engine": "", "detail": "no_login"}))
    assert out.sent == [{"type": "error", "code": "no_login", "message": ""}] and not out.made
    assert out.asked[0]["voice"] == "cove" and out.asked[0]["voice_provider"] == "chatgpt"
    for code in ("no_cli", "old_cli", "locked", "quota"):
        assert run(session([offer()], route={"engine": "x", "detail": code})).codes == [code]
    assert run(session([offer()], route={"engine": "other", "detail": ""})).sent == [vs.error_frame("failed")]
    for route in ({"engine": "other", "detail": "why not"}, "breaks inside"):  # H23: neither text reaches the card
        odd = run(session([offer()], route=route))
        assert odd.sent == [{"type": "error", "code": "failed", "message": ""}] and not odd.made
    assert vs.CODES == ("no_login", "no_cli", "old_cli", "quota", "locked", "busy", "timeout", "failed")
    for code in vs.CODES:
        frame = vs.error_frame(code, "extra words")
        assert set(frame) == {"type", "code", "message"} and frame["message"] == ("extra words" if code == "failed" else "")


def test_H15_message_300_chars_no_paths_no_keys():
    assert vs.MESSAGE_MAX_CHARS == 300 and len(vs.tidy_message("y" * 300)) == 300 and len(vs.tidy_message("y" * 301)) == 300
    leak = r"denied C:\Users\me\.codex\auth.json and /home/me/key.pem with sk-abc123 0123456789abcdef012345 " + "z " * 300
    out = run(session([offer(), LISTEN], pre=[{"type": "error", "message": leak}]))
    message = out.sent[-1]["message"]
    assert message.startswith("denied [...] and [...] with [...] [...] z") and len(message) == 300
    assert vs.tidy_message("0123456789abcdef01234") == "0123456789abcdef01234"  # 21 chars: under the 22 threshold


def test_H16_H23_voice_and_handshake_checked_before_anything_opens():
    bad = [offer("not-a-voice"), offer(None), offer(["cove"]), offer(sdp=""), offer(sdp="  \n"), offer(sdp=None),
           offer(sdp="a" * (vs.SDP_MAX_CHARS + 1))]
    for step, words in zip(bad, ["Unknown voice"] * 3 + ["Bad offer"] * 4, strict=True):
        out = run(session([step], hang=True))
        assert out.sent == [{"type": "error", "code": "failed", "message": words}] and not out.made and not out.asked
    assert run(session([offer(sdp="a" * vs.SDP_MAX_CHARS)])).sent == [ANSWER]  # at the ceiling
    assert run(session([offer(sdp="a" * 20_000)])).sent == [ANSWER]  # contract: 20 000 must pass
    assert all(run(session([offer(v)])).sent == [ANSWER] for v in VOICES) and len(VOICES) == 9


def test_H17_H23_early_turn_done_ignored_errors_and_dropped_stream_fail():
    out = run(session([offer(), LISTEN, stop()], pre=[{"type": "turn_done"}, {"type": "other"}]))
    assert out.sent == [ANSWER, SPOKEN] and out.made[0].said[0][0] == 1 and out.end == 4
    out = run(session([offer(), LISTEN], hang=True, pre=[{"type": "error", "message": "voice refused"}]))
    assert out.sent == [ANSWER, {"type": "error", "code": "failed", "message": "voice refused"}]
    for end in ("drop", "early"):
        out = run(session([offer(), LISTEN], hang=True, end=end))
        assert out.sent == [ANSWER, {"type": "error", "code": "failed", "message": ""}]


def test_H18_linger_after_spoken():
    silent = run(session([offer(), LISTEN], hang=True))  # the page itself waits up to 8 s
    assert vs.LINGER_SECONDS >= 8 and silent.end == 3 + vs.LINGER_SECONDS
    assert silent.sent == [ANSWER, SPOKEN] and silent.made[0].closed == 1
    assert run(session([offer(), LISTEN, (3, None)])).end == 4  # page closed after spoken
    clipped = run(session([offer(), LISTEN], hang=True, talk=34))  # spoken at 35, linger cut by the 40 s limit
    assert clipped.sent == [ANSWER, SPOKEN] and clipped.end == 40


def test_H19_always_closed_and_released():
    broken = run(session([offer()], connect=-1, close="raise"))
    assert broken.sent == [vs.error_frame("failed", "cannot reach ChatGPT")] and broken.made[0].closed == 1 and usable()
    stuck = run(session([offer()], connect=-1, close="hang"))
    assert stuck.end == vs.CLOSE_SECONDS <= 45 - vs.SESSION_SECONDS and usable()
    for steps, kwargs in (([offer(), LISTEN, stop()], {"close": "raise"}), ([offer()], {"close": "raise"}),
                          ([offer(), LISTEN], {"hang": True, "talk": 50, "close": "raise"})):
        assert run(session(steps, **kwargs)).made[0].closed == 1 and usable()


if __name__ == "__main__":
    tests = sorted((name, fn) for name, fn in globals().items() if name.startswith("test_"))
    for name, fn in tests:
        fn()
        print("ok", name)
    print(len(tests), "tests passed")
