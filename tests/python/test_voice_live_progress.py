"""ChatGPT Live goes on talking with the user while the main brain works on a long job (offline).

Run with: python tests/run.py voice_live_progress

The case comes from a real call log. Naota spent several minutes writing a spec, and in that time
every question ("done yet?", "can you hear me?", "read me the titles") drew the same stalling
filler ("I'm on it"); one question put at 17:45 only got its answer at 17:56. The cause: all
`ask_naota` handoffs of a call shared a SINGLE lock, so no follow-up could begin before the long
job was over, after which the queued follow-ups ran back to back and their stale answers were
read out all at once.

What is pinned down here:
  - a question about progress asked mid-job gets an immediate answer built from the real state
    (what is running, since when, at which step) and is never sent to the brain;
  - a request that is actually new starts next to the running job rather than waiting behind it;
  - during a long job Naota speaks up unprompted, only while nobody is talking, and that status
    line becomes neither a chat bubble nor a history entry;
  - a status line that is still pending when the real result comes in gets discarded, so it can
    never be heard after the answer it was standing in for.
"""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio
import time
import unittest

import voice_live
from _live_route import LiveRouteMixin
from test_voice_live_speech_queue import FakeServer

# Progress questions the owner put during a real call, exactly as speech-to-text transcribed them.
PROGRESS_QUESTIONS = [
    'Tiến độ spec đến đâu rồi? Thông báo lại giúp anh nhé',
    'Vẫn chưa xong à',
    'Em xong chỗ đấy chưa',
    'Vẫn đang làm spec chi tiết đúng không',
    'Mình đang làm nhiệm vụ nào? Nghe xem nào',
    'Bao nhiêu lâu thì hoàn thiện ấy',
    'Có nghe thấy tiếng anh nói không',
    'Xong chưa em',
    'Are you done yet?',
    'Can you hear me?',
]
# Requests that merely resemble one; treating any of them as a progress question drops the request.
REAL_REQUESTS = [
    'Doanh thu hôm nay là bao nhiêu',
    'Thêm cả số đơn huỷ nữa',
    'Anh chưa xong bài slide, em giúp anh phần mở đầu với',
    'Mở trang việc đi',
    'Ước lượng doanh thu tháng này giúp anh',
    'Ok, xong thì báo anh nhé',
    'Kiểm tra lịch tuần này rồi nhắn cho chị Lan xem anh còn rảnh buổi nào'
    ' xong chưa thì báo lại luôn nhé',
    'Send the report to Lan',
]
BLANK_INPUTS = ['', '   ']
SPEC_JOB = 'Viết spec slide HTML'
LONG_SPEC_JOB = SPEC_JOB + ' cho buổi học Naota'
REVENUE_QUESTION = 'Doanh thu hôm nay là bao nhiêu'
DELTA = 'thread/realtime/transcript/delta'
DONE = 'thread/realtime/transcript/done'
WRITE_STEP = '⚙ Đang dùng công cụ: Write'
TURN_DONE = {'type': 'turn_done'}
STILL_WORKING = 'Em vẫn đang làm.'


async def settle(seconds=0.05):
    """Give the route and the fake server time to process whatever was just queued."""
    await asyncio.sleep(seconds)


def ask_naota(call_id, request):
    """The tool call in which the Live model hands `request` to the main brain."""
    args = {'request': request}
    return {'type': 'tool_call', 'id': call_id, 'name': 'ask_naota', 'args': args}


def model_transcript(text):
    return {'type': 'transcript', 'role': 'assistant', 'final': False, 'text': text}


def assistant_lines(frames):
    spoken = []
    for frame in frames:
        if frame['type'] == 'transcript' and frame.get('role') == 'assistant':
            spoken.append(frame['text'])
    return spoken


def turn_closed(harness):
    return any(f['type'] == 'turn_done' for f in harness.frames)


def job(request, started, step=''):
    return dict(request=request, started=started, step=step)


def call_ids(results):
    return [pair[0] for pair in results]


class ProgressQuestionTests(unittest.TestCase):
    def test_owner_progress_questions_are_recognised(self):
        for heard in PROGRESS_QUESTIONS:
            self.assertTrue(voice_live.is_progress_question(heard), heard)

    def test_requests_are_not_mistaken_for_progress_questions(self):
        for heard in REAL_REQUESTS + BLANK_INPUTS:
            self.assertFalse(voice_live.is_progress_question(heard), heard)


class StatusLineTests(unittest.TestCase):
    def test_one_job_names_the_work_the_time_and_the_step(self):
        # Started at 100 s, asked at 350 s: 250 s of work, roughly 4 minutes.
        said = voice_live.status_line([job(LONG_SPEC_JOB, 100.0, WRITE_STEP)], now=350.0)
        for expected in (SPEC_JOB, '4', 'Write'):
            self.assertIn(expected, said)
        self.assertNotIn('⚙', said, 'the step is read aloud, so no symbols')

    def test_a_short_wait_is_told_in_seconds_and_a_missing_step_is_skipped(self):
        said = voice_live.status_line([job('Doanh thu hôm nay', 10.0)], now=55.0)
        self.assertIn('45', said)
        self.assertNotIn('Đang dùng công cụ', said)

    def test_several_jobs_are_counted_and_the_oldest_sets_the_time(self):
        titles = ['Làm slide', 'Tính doanh thu']
        running = [job(titles[0], 0.0), job(titles[1], 200.0)]
        said = voice_live.status_line(running, now=300.0)
        self.assertIn('2', said)
        self.assertIn('5', said, 'the oldest job has been running 300 s, i.e. 5 minutes')
        for title in titles:
            self.assertIn(title, said)

    def test_a_long_request_is_shortened_not_read_in_full(self):
        very_long = 'Viết ' + 'rất dài ' * 80
        said = voice_live.status_line([job(very_long, 0.0)], now=30.0)
        self.assertLess(len(said), 400)

    def test_parallel_request_carries_the_running_work_and_the_noop_way_out(self):
        added = 'Thêm câu hỏi tự nhận thức'
        text = voice_live.parallel_request([SPEC_JOB], added)
        for expected in (SPEC_JOB, added, voice_live.FOLLOWUP_NOOP):
            self.assertIn(expected, text)
        self.assertIn('SONG SONG', text, 'the brain must know the other job is NOT finished')


class StatusSpeechTests(unittest.IsolatedAsyncioTestCase):
    """ChatGPTLive.say_status speaks a line that steps aside for real results."""

    async def asyncSetUp(self):
        self.server = FakeServer()
        fake = self.server

        async def app_server():
            return fake

        live = voice_live.ChatGPTLive(app_server_getter=app_server)
        live.SPEECH_START_GRACE = 0.3
        live.SPEECH_GAP = 0.05
        live.SPEECH_WAIT_MAX = 2.0
        live.SPEECH_STALL = 1.0
        self.live = live
        await live.connect()
        self.seen_events = []
        self.drain = asyncio.ensure_future(self.collect_events())

    async def collect_events(self):
        async for event in self.live.events():
            self.seen_events.append(event)

    async def asyncTearDown(self):
        await self.live.close()
        self.drain.cancel()

    async def wait_for(self, condition, timeout=2.0):
        give_up_at = time.monotonic() + timeout
        while time.monotonic() < give_up_at and not condition():
            await settle(0.01)
        return condition()

    def spoken_is(self, expected):
        return lambda: self.server.spoken() == expected

    async def test_status_is_spoken_when_the_model_is_idle(self):
        self.assertTrue(await self.live.say_status(STILL_WORKING))
        self.assertTrue(await self.wait_for(self.spoken_is([STILL_WORKING])))

    async def test_a_status_still_queued_is_dropped_when_the_real_result_arrives(self):
        result = 'Xong rồi anh, có 24 slide.'
        self.server.push(DELTA, role='assistant', delta=' Dạ, để em')
        await settle()  # the model is mid-sentence, so the status line has to queue
        await self.live.say_status('Em vẫn đang làm, được 2 phút.')
        await self.live.send_tool_result('h1', 'ask_naota', result)
        self.server.push(DONE, role='assistant', text='x')
        self.assertTrue(await self.wait_for(self.spoken_is([result])))
        await settle(0.3)
        self.assertEqual(
            self.server.spoken(),
            [result],
            "an outdated 'still working' line must never come after the answer",
        )

    async def test_not_quiet_while_the_user_is_mid_sentence_or_the_model_is_talking(self):
        self.assertTrue(self.live.is_quiet())
        self.server.push(DELTA, role='user', delta='Em xong chỗ')
        await settle()
        self.assertFalse(self.live.is_quiet(), 'the user is talking')
        self.server.push(DONE, role='user', text='Em xong chỗ đấy chưa')
        await settle()
        self.server.push(DELTA, role='assistant', delta=' Dạ')
        await settle()
        self.assertFalse(self.live.is_quiet(), 'the model is talking')

    async def test_no_status_after_hang_up(self):
        await self.live.close()
        self.assertFalse(await self.live.say_status(STILL_WORKING))
        await settle(0.2)
        self.assertEqual(self.server.spoken(), [])


class LiveRouteProgressTests(LiveRouteMixin, unittest.IsolatedAsyncioTestCase):
    async def start_spec_job(self, prov, harness, request=SPEC_JOB, label='first job running'):
        await prov.q.put(ask_naota('h1', request))
        await harness.until(lambda: len(harness.asks) == 1, label)

    async def ask_second(self, prov, request):
        await prov.q.put(ask_naota('h2', request))

    async def test_progress_question_is_answered_from_state_and_never_reaches_the_brain(self):
        finished = 'Xong, file ở exports.'

        async def script(prov, harness):
            await self.start_spec_job(prov, harness, LONG_SPEC_JOB)
            await self.ask_second(prov, 'Vẫn chưa xong à')
            await harness.until(lambda: len(prov.status_calls) == 1, 'status spoken')
            await settle()
            self.assertEqual(
                len(harness.asks), 1, 'a progress question must not start a second brain run'
            )
            harness.release(0)
            await harness.until(lambda: len(prov.results) == 1, 'result of the first job')

        prov, frames, _asks, saved = await self.run_route(script, [finished])
        self.assertIn(SPEC_JOB, prov.status_calls[0], 'the status names the work in progress')
        self.assertEqual(call_ids(prov.results), ['h1'], 'only the real job returns a result')
        result_frames = [f for f in frames if f['type'] == 'tool_result']
        self.assertEqual(len(result_frames), 1, 'one bubble: the real result')
        self.assertEqual(
            [entry['content'] for entry in saved if entry['role'] == 'assistant'],
            [finished],
            'answering a progress question adds no history entry of its own',
        )

    async def test_the_models_own_filler_after_a_progress_question_is_not_swallowed(self):
        # After each handoff the model says a filler of its own ("Dạ, đợi em xem ạ"), arriving
        # just after the handoff and ahead of the status line being read. Had the route flagged
        # the NEXT model turn as a hidden read-back at that point, the filler would vanish and
        # the status would appear where it should have been.
        filler = 'Dạ, đợi em xem ạ.'

        async def script(prov, harness):
            await self.start_spec_job(prov, harness)
            await self.ask_second(prov, 'Vẫn chưa xong à')
            await harness.until(lambda: len(prov.status_calls) == 1, 'status handed to the model')
            for frame in (model_transcript(filler), TURN_DONE):
                await prov.q.put(frame)
            await harness.until(lambda: turn_closed(harness), 'filler turn closed')

        _prov, frames, _asks, _saved = await self.run_route(script, ['x'])
        self.assertEqual(assistant_lines(frames), [filler], "the model's own words show as usual")

    async def test_the_current_step_is_part_of_the_status(self):
        async def script(prov, harness):
            await prov.q.put(ask_naota('h1', SPEC_JOB))

            def running_with_progress():
                return len(harness.asks) == 1 and harness.progress.get(0)

            await harness.until(running_with_progress, 'first job running')
            await harness.progress[0](WRITE_STEP)
            await self.ask_second(prov, 'Tiến độ đến đâu rồi')
            await harness.until(lambda: len(prov.status_calls) == 1, 'status spoken')

        prov = (await self.run_route(script, ['x']))[0]
        self.assertIn('Write', prov.status_calls[0])

    async def test_a_new_request_runs_alongside_the_running_job(self):
        spec_done, revenue = 'Đã viết xong spec.', 'Doanh thu 12 triệu.'

        async def script(prov, harness):
            await self.start_spec_job(prov, harness)
            await self.ask_second(prov, REVENUE_QUESTION)
            await harness.until(
                lambda: len(harness.asks) == 2, 'second job started WITHOUT waiting for the first'
            )
            harness.release(1)  # the short job ends first, so it is read first
            await harness.until(lambda: len(prov.results) == 1, 'short job result')
            self.assertEqual(prov.results[0][0], 'h2')
            harness.release(0)
            await harness.until(lambda: len(prov.results) == 2, 'long job result')

        prov, frames, asks, _saved = await self.run_route(script, [spec_done, revenue])
        second_handoff = asks[1]
        self.assertIn(SPEC_JOB, second_handoff, 'the second job is told what is already running')
        self.assertIn(REVENUE_QUESTION, second_handoff)
        self.assertEqual(
            call_ids(prov.results), ['h2', 'h1'], 'each result returns to the handoff it belongs to'
        )
        bubbles = [f['text'] for f in frames if f['type'] == 'tool_result']
        self.assertEqual(bubbles, [revenue, spec_done])

    async def test_parallel_jobs_do_not_share_one_engine_session(self):
        async def script(prov, harness):
            await self.start_spec_job(prov, harness, label='first job')
            await self.ask_second(prov, REVENUE_QUESTION)
            await harness.until(lambda: len(harness.asks) == 2, 'second job')
            # With a single engine key both jobs would share one engine thread and the second
            # would queue behind the first inside the engine, the very wait removed here.
            first_key, second_key = harness.keys[0], harness.keys[1]
            self.assertNotEqual(first_key, second_key)
            self.assertTrue(second_key, 'the parallel job gets a key of its own')

        await self.run_route(script, ['a', 'b'])

    async def test_acknowledgements_are_still_dropped_while_a_job_runs(self):
        async def script(prov, harness):
            await self.start_spec_job(prov, harness, label='first job')
            await self.ask_second(prov, 'Ok, xong thì báo anh nhé')
            await harness.until(lambda: len(prov.acks) == 1, 'acknowledgement closed')
            await settle()
            self.assertEqual(
                len(harness.asks), 1, "a bare 'ok, tell me when done' is not a new job"
            )

        await self.run_route(script, ['x'])

    async def test_without_a_status_voice_the_answer_goes_back_as_the_tool_reply(self):
        async def script(prov, harness):
            await self.start_spec_job(prov, harness, label='first job')
            await self.ask_second(prov, 'Xong chưa em')
            await harness.until(lambda: len(prov.acks) == 1, 'status returned as the tool reply')

        prov = (await self.run_route(script, ['x'], status_supported=False))[0]
        ack_id, ack_text = prov.acks[0]
        self.assertEqual(ack_id, 'h2')
        self.assertIn(
            SPEC_JOB, ack_text, 'providers that cannot speak a status answer through the tool reply'
        )


class LiveRouteHeartbeatTests(LiveRouteMixin, unittest.IsolatedAsyncioTestCase):
    QUICK_HEARTBEAT = {'STATUS_FIRST_S': 0.05, 'STATUS_EVERY_S': 0.15, 'STATUS_TICK_S': 0.01}
    WATCH_S = 0.4  # how long a test listens to make sure nothing is said

    async def _long_job(self, continue_script, **kw):
        """Start one long spec job and then run `continue_script` against it."""

        async def script(prov, harness):
            await prov.q.put(ask_naota('h1', SPEC_JOB))
            await harness.until(lambda: len(harness.asks) == 1, 'job running')
            await continue_script(prov, harness)

        overrides = self.QUICK_HEARTBEAT
        return await self.run_route(script, ['Xong.'], live_overrides=overrides, **kw)

    async def test_a_long_job_speaks_up_repeatedly(self):
        async def two_lines(prov, harness):
            await harness.until(lambda: len(prov.status_calls) >= 2, 'two unprompted status lines')

        prov = (await self._long_job(two_lines))[0]
        self.assertTrue(all(SPEC_JOB in said for said in prov.status_calls))

    async def test_it_stays_quiet_while_somebody_is_talking(self):
        async def busy_then_quiet(prov, harness):
            prov.quiet = False
            await settle(self.WATCH_S)
            self.assertEqual(prov.status_calls, [], 'never talk over the user or the model')
            prov.quiet = True
            await harness.until(
                lambda: len(prov.status_calls) >= 1, 'speaks once it is quiet again'
            )

        await self._long_job(busy_then_quiet)

    async def test_it_stops_when_the_job_ends(self):
        async def end_the_job(prov, harness):
            await harness.until(lambda: len(prov.status_calls) >= 1, 'first status line')
            harness.release(0)
            await harness.until(lambda: len(prov.results) == 1, 'job result')
            before = len(prov.status_calls)
            await settle(self.WATCH_S)
            self.assertEqual(
                len(prov.status_calls), before, 'no status line for a job that is over'
            )

        await self._long_job(end_the_job)

    async def test_providers_that_cannot_speak_a_status_get_nothing_unprompted(self):
        async def idle(prov, harness):
            await settle(self.WATCH_S)
            self.assertEqual(prov.acks, [], 'no unprompted tool replies')

        await self._long_job(idle, status_supported=False)

    async def test_the_model_reading_a_status_line_is_not_a_bubble_or_history(self):
        async def read_status_aloud(prov, harness):
            await harness.until(
                lambda: len(prov.status_calls) == 1, 'status line handed to the model'
            )
            # The model is reading the line out now; that turn has to stay out of the chat.
            for frame in (model_transcript('Em vẫn đang viết spec.'), TURN_DONE):
                await prov.q.put(frame)
            await harness.until(lambda: turn_closed(harness), 'turn closed')

        _prov, frames, _asks, saved = await self._long_job(read_status_aloud)
        self.assertEqual(assistant_lines(frames), [], 'the spoken status is not a chat bubble')
        in_history = [entry for entry in saved if 'vẫn đang viết spec' in entry['content']]
        self.assertFalse(in_history, 'and not in the history')


if __name__ == '__main__':
    unittest.main()
