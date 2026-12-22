"""Hear a ChatGPT Live voice on demand (voice_sample.py). A fake Codex app-server, no network.

    python tests/run.py voice_sample

Pinned: the session uses the picked voice and nothing private (no memory, no history), the sentence is
only sent once the page can hear, every session is closed, only one runs at a time, there is a time
limit, and each reason it cannot run reaches the page as a code.
"""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio, json, os, tempfile, unittest
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-voicesample-'))

import voice_live, voice_sample  # noqa: E402

CFG = {'voice': {'chatgpt_voice': 'juniper', 'call_engine': 'basic'}, 'model': {}}
READY = {'engine': 'chatgpt', 'detail': ''}


class FakeCodex:
    """Answers the handshake and speaks a line pushed to it, unless told to misbehave."""

    def __init__(self, silent=False, start_error=''):
        self.calls, self.queue, self.gone = [], None, False
        self.silent, self.start_error = silent, start_error

    async def request(self, method, params=None, timeout=30.0):
        self.calls.append((method, params or {}))
        if method == 'thread/start':
            return {'thread': {'id': 't1'}}
        if method == 'thread/realtime/start':
            if self.start_error:
                self.push('thread/realtime/error', message=self.start_error)
            else:
                self.push('thread/realtime/sdp', sdp='v=0 answer')
        if method == 'thread/realtime/appendSpeech' and not self.silent:
            self.push('thread/realtime/transcript/delta', role='assistant', delta=params['text'])
            self.push('thread/realtime/transcript/done', role='assistant', text=params['text'])
        return {}

    def push(self, method, **params):
        self.queue.put_nowait({'method': method, 'params': params})

    def subscribe(self, _thread):
        self.queue = asyncio.Queue()
        return self.queue

    def unsubscribe(self, _thread):
        self.gone = True

    def sent(self, method):
        return [params for name, params in self.calls if name == method]


class SampleTests(unittest.IsolatedAsyncioTestCase):
    async def play(self, codex, voice='maple', listen=True, leave_after_answer=False, route=READY,
                   on_quota=None):
        frames, inbox = [], asyncio.Queue()
        inbox.put_nowait({'type': 'offer', 'sdp': 'v=0 offer', 'voice': voice})

        async def send(frame):
            frames.append(frame)
            if frame['type'] == 'answer':
                self.assertEqual(codex.sent('thread/realtime/appendSpeech'), [])
                if leave_after_answer:
                    inbox.put_nowait(None)
                elif listen:
                    inbox.put_nowait({'type': 'listening'})
            elif frame['type'] == 'spoken':
                inbox.put_nowait({'type': 'stop'})

        def build(cfg):
            async def server(*_):
                return codex
            return voice_live.ChatGPTLive(
                voice=cfg['voice']['chatgpt_voice'], system=voice_sample.PROMPT,
                app_server_getter=server)

        with mock.patch.object(voice_sample.voice_call, 'select_call_engine', return_value=route):
            await voice_sample.run(CFG, inbox.get, send, on_quota=on_quota, build=build)
        self.assertFalse(voice_sample._in_use)
        return frames

    async def test_reads_one_sentence_in_the_picked_voice(self):
        codex = FakeCodex()
        frames = await self.play(codex)
        self.assertEqual([frame['type'] for frame in frames], ['answer', 'spoken'])
        started = codex.sent('thread/realtime/start')[0]
        self.assertEqual(started['voice'], 'maple')
        self.assertTrue(started['prompt'].startswith(voice_sample.PROMPT))
        self.assertNotIn(voice_live._MEMORY_HEADER.strip(), started['prompt'])
        self.assertNotIn('initialItems', started)
        spoken = codex.sent('thread/realtime/appendSpeech')
        self.assertEqual([line['text'] for line in spoken], [voice_sample.sentence()])
        self.assertTrue(codex.sent('thread/realtime/stop') and codex.gone)
        self.assertEqual(CFG['voice']['call_engine'], 'basic', 'the saved settings are not touched')

    async def test_each_reason_reaches_the_page_and_opens_nothing(self):
        for why in ('no_login', 'no_cli', 'old_cli', 'quota', 'locked'):
            codex = FakeCodex()
            frames = await self.play(codex, route={'engine': 'basic', 'detail': why})
            self.assertEqual(frames, [{'type': 'error', 'code': why, 'message': ''}])
            self.assertEqual(codex.calls, [])

    async def test_unknown_voice_is_refused(self):
        codex = FakeCodex()
        self.assertEqual((await self.play(codex, voice='../x'))[0]['code'], 'failed')
        self.assertEqual(codex.calls, [])

    async def test_time_limit_closes_the_session(self):
        codex = FakeCodex(silent=True)
        with mock.patch.object(voice_sample, 'LIMIT_S', 0.4):
            frames = await self.play(codex)
        self.assertEqual(frames[-1]['code'], 'timeout')
        self.assertTrue(codex.sent('thread/realtime/stop') and codex.gone)

    async def test_spent_plan_rests_the_account(self):
        codex, rested = FakeCodex(start_error="You've hit your usage limit. Try again at 8:42 AM"), []
        frames = await self.play(codex, on_quota=rested.append)
        self.assertEqual(frames[-1]['code'], 'quota')
        self.assertEqual(len(rested), 1)

    async def test_page_leaving_ends_it_without_speaking(self):
        codex = FakeCodex()
        await self.play(codex, leave_after_answer=True)
        self.assertEqual(codex.sent('thread/realtime/appendSpeech'), [])
        self.assertTrue(codex.gone)

    async def test_only_one_at_a_time(self):
        frames = []

        async def send(frame):
            frames.append(frame)

        with mock.patch.object(voice_sample, '_in_use', True):
            await voice_sample.run(CFG, None, send)
        self.assertEqual(frames[0]['code'], 'busy')

    async def test_route_refuses_a_stranger(self):
        import routes.voice as voice_routes

        class Socket:
            cookies, closed, accepted = {}, None, False

            async def accept(self):
                self.accepted = True

            async def close(self, code=1000):
                self.closed = code

        socket = Socket()
        with mock.patch.object(voice_routes.cfgmod, 'gate_active', return_value=True), \
                mock.patch.object(voice_routes.cfgmod, 'valid_session', return_value=False):
            await voice_routes.voice_sample_ws(socket)
        self.assertEqual((socket.closed, socket.accepted), (1008, False))


if __name__ == '__main__':
    unittest.main()
