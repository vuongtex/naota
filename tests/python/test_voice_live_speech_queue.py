"""ChatGPT Live reads tool results one at a time, never on top of each other. Runs offline.

Run: python tests/run.py voice_live_speech_queue

What went wrong (desktop, a single tab): two answers arriving close together were spoken over
each other and came out mixed. Trying it against Codex showed why: an appendSpeech sent while
the model is still talking gets MERGED into the turn already in progress. The follow-up job
finishes after the first one, so its result usually shows up right in the middle of the first
readback. The cases below:
  - model silent: the result is spoken straight away;
  - model talking (filler, its own answer, a previous readback): the result waits;
  - a result was just handed over and the model has not started yet: the next one still waits
    for a short grace period;
  - nothing gets stuck: after the ceiling it speaks anyway, and send_tool_result returns fast;
  - hanging up throws away whatever readback is still queued.
"""

from _paths import SERVER  # noqa: F401
import asyncio
import time
import unittest

import voice_live

APPEND_SPEECH = 'thread/realtime/appendSpeech'
TRANSCRIPT_DELTA = 'thread/realtime/transcript/delta'
TRANSCRIPT_DONE = 'thread/realtime/transcript/done'
THREAD_ID = 'th-1'

# Shorter than production so the file is quick, but in the same order relative to each other.
FAST_TIMINGS = {
    'SPEECH_START_GRACE': 0.3,
    'SPEECH_GAP': 0.05,
    'SPEECH_WAIT_MAX': 2.0,
    'SPEECH_STALL': 1.0,
}

ROUTE_MUST_NOT_BLOCK = 'send_tool_result must not block the route'


class FakeServer:
    """Stands in for the Codex app-server.

    It records each request it receives and lets a test inject thread events. Shared with
    test_voice_live_progress, which imports it, so `push` and `spoken` keep their names.
    """

    def __init__(self):
        self.calls = []
        self.events = None

    async def request(self, method, params=None, timeout=30.0):
        sent = params or {}
        self.calls.append((time.monotonic(), method, sent))
        if method != 'thread/start':
            return {}
        return {'thread': {'id': THREAD_ID}}

    def subscribe(self, thread_id):
        self.events = asyncio.Queue()
        return self.events

    def unsubscribe(self, thread_id):
        """Nothing to release: the queue lives and dies with this fake."""

    def push(self, method, **params):
        params.setdefault('threadId', THREAD_ID)
        self.events.put_nowait({'method': method, 'params': params})

    def spoken(self):
        """Texts handed to the model for speaking, in the order they were sent."""
        texts = []
        for _stamp, method, params in self.calls:
            if method == APPEND_SPEECH:
                texts.append(params['text'])
        return texts


async def eventually(condition, timeout=2.0):
    """Poll `condition` every 10 ms; True as soon as it holds, else its value at the deadline."""
    give_up_at = time.monotonic() + timeout
    while time.monotonic() < give_up_at:
        if condition():
            return True
        await asyncio.sleep(0.01)
    return condition()


class SpeechQueueTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fake = FakeServer()
        self.server = fake

        async def app_server():
            return fake

        self.live = voice_live.ChatGPTLive(app_server_getter=app_server)
        for attribute, seconds in FAST_TIMINGS.items():
            setattr(self.live, attribute, seconds)
        await self.live.connect()
        self.seen = []
        self.reader = asyncio.ensure_future(self.collect_events())

    async def collect_events(self):
        async for event in self.live.events():
            self.seen.append(event)

    async def asyncTearDown(self):
        await self.live.close()
        self.reader.cancel()

    # -- helpers ---------------------------------------------------------------------------

    def model_says(self, delta):
        """The model's own speech is still coming in (a partial transcript)."""
        self.server.push(TRANSCRIPT_DELTA, role='assistant', delta=delta)

    def model_finishes(self, text='x'):
        self.server.push(TRANSCRIPT_DONE, role='assistant', text=text)

    async def give_result(self, call_id, text):
        await self.live.send_tool_result(call_id, 'ask_naota', text)

    async def give_result_quickly(self, call_id, text, message):
        """Hand over a tool result and assert the call returned without waiting on speech."""
        started = time.monotonic()
        await self.give_result(call_id, text)
        self.assertLess(time.monotonic() - started, 0.1, message)

    async def spoken_after(self, delay, expected, message=None):
        """Wait `delay` seconds, then require exactly `expected` to have been spoken so far."""
        await asyncio.sleep(delay)
        self.assertEqual(self.server.spoken(), expected, message)

    async def assert_spoken_eventually(self, expected, timeout=2.0, message=None):
        reached = await eventually(lambda: self.server.spoken() == expected, timeout)
        self.assertTrue(reached, message)

    # -- cases ----------------------------------------------------------------------------

    async def test_back_to_back_results_get_a_grace_gap(self):
        await self.give_result('h1', 'Một.')
        await self.give_result('h2', 'Hai.')
        await self.spoken_after(
            0.1,
            ['Một.'],
            'result two is held back until the model has had a chance to voice result one',
        )
        await self.assert_spoken_eventually(
            ['Một.', 'Hai.'],
            1.0,
            'if the model stays quiet past the grace window, reading continues',
        )

    async def test_closing_discards_queued_readback(self):
        self.model_says(' Dạ đang đọc')
        await self.give_result('h1', 'Kết quả.')
        await self.live.close()
        await self.spoken_after(0.5, [], 'after hanging up nothing more is read')

    async def test_free_model_reads_result_immediately(self):
        answer = 'Doanh thu hôm nay 12 triệu.'
        await self.give_result_quickly('h1', answer, ROUTE_MUST_NOT_BLOCK)
        await self.assert_spoken_eventually([answer], 0.3)

    async def test_lost_done_frame_times_out_as_silence(self):
        # The user barged in, so this partial never gets its done frame.
        self.model_says(' Dạ kết quả một')
        await self.give_result('h1', 'Kết quả hai.')
        await self.spoken_after(0.5, [], 'still inside the window where it may be talking')
        await self.assert_spoken_eventually(
            ['Kết quả hai.'],
            1.5,
            'no new words for a while means the model is silent, so reading resumes',
        )

    async def test_max_wait_forces_the_readback(self):
        # With the stall detector pushed out of reach, only SPEECH_WAIT_MAX can free the result.
        self.live.SPEECH_STALL = 60.0
        self.model_says(' Dạ')  # a turn whose done frame was lost
        await self.give_result('h1', 'Kết quả.')
        await self.spoken_after(0.3, [])
        await self.assert_spoken_eventually(
            ['Kết quả.'], 3.0, 'past the ceiling the result is read regardless'
        )

    async def test_result_two_queues_behind_result_one(self):
        first = 'Kết quả một.'
        second = 'Kết quả hai.'
        await self.give_result('h1', first)
        self.assertTrue(await eventually(lambda: len(self.server.spoken()) == 1))
        # The model has started reading result one aloud.
        self.model_says(' Dạ, kết quả một')
        await asyncio.sleep(0.05)
        await self.give_result_quickly('h2', second, ROUTE_MUST_NOT_BLOCK + ' mid-readback')
        await self.spoken_after(0.5, [first], 'result two has to wait while one is read')
        self.model_finishes(' Dạ, kết quả một.')
        await self.assert_spoken_eventually(
            [first, second], message='result two is read once the earlier turn is finished'
        )

    async def test_user_reply_in_progress_is_not_cut(self):
        self.model_says(' Dạ, để em kiểm tra luôn ạ')  # its own answer, not finished yet
        await asyncio.sleep(0.05)
        await self.give_result('h1', 'Kết quả.')
        await self.spoken_after(0.3, [], 'do not cut into a sentence the model is saying')
        self.model_finishes()
        await self.assert_spoken_eventually(['Kết quả.'])


if __name__ == '__main__':
    unittest.main()
