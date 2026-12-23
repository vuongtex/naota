"""Hear a ChatGPT Live voice, through the real address: /ws/voice-sample, voice_sample_wiring.py,
voice_sample.py and the app's own ChatGPT Live provider. A stand-in plays the Codex app-server.

    python tests/run.py voice_sample_wiring

Pinned: the picked voice reads one sentence with nothing private in the session, the sentence only
goes out once the page can hear, every ending hangs up, a second press is told to wait, a spent
plan rests the account, each reason ChatGPT Live cannot run reaches the page and opens nothing.
"""

from _paths import DASHBOARD, SERVER  # noqa: F401
import asyncio, contextlib, json, os, re, tempfile, time, unittest  # noqa: E401
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-voicesample-'))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

import routes.voice as voice_routes  # noqa: E402
import voice_live, voice_sample, voice_sample_wiring as wiring  # noqa: E402, E401

SETTINGS = {'voice': {'chatgpt_voice': 'juniper', 'call_engine': 'basic', 'live_provider': 'gemini'}, 'model': {}}
SPENT = "You've hit your usage limit. Try again at 8:42 AM"
OFFER = {'type': 'offer', 'sdp': 'v=0 offer', 'voice': 'maple'}


class FakeCodex:
    """Answers the handshake with a notification, as Codex does, and speaks a line pushed to it."""

    def __init__(self, silent=False, start_error='', slow_stop=0.0):
        self.calls, self.queue, self.gone = [], None, False
        self.silent, self.start_error, self.slow_stop = silent, start_error, slow_stop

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
        if method == 'thread/realtime/stop':
            await asyncio.sleep(self.slow_stop)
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


class SampleTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(voice_routes.app)
        self.route = {'engine': 'chatgpt', 'detail': ''}
        self.asked, self.providers, self.rested = [], [], []
        self.codex = FakeCodex()

        def select(cfg):
            self.asked.append(cfg)
            return self.route

        async def server(*_):
            return self.codex

        def provider(cfg, system='', **_):
            self.providers.append(voice_live.ChatGPTLive(
                voice=cfg['voice']['chatgpt_voice'], system=system, app_server_getter=server, account='acc2'))
            return self.providers[-1]

        def rest(vendor, reset_at, account=''):
            self.rested.append((vendor, account))

        self.saved = json.loads(json.dumps(SETTINGS))
        patches = [
            mock.patch.object(voice_routes.cfgmod, 'gate_active', return_value=False),
            mock.patch.object(voice_routes.cfgmod, 'read_settings', side_effect=lambda: self.saved),
            mock.patch.object(voice_routes.openai_oauth, 'write_codex_auth'),
            mock.patch.object(voice_routes, '_note_pin_limit', rest),
            mock.patch.object(wiring.voice_call, 'select_call_engine', select),
            mock.patch.object(wiring.voice_live, 'make_provider', provider),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        client = TestClient(app)
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        self.client = client

    @contextlib.contextmanager
    def page(self, offer=OFFER):
        with self.client.websocket_connect('/ws/voice-sample') as socket:
            if offer:
                socket.send_json(offer)
            yield socket

    def hung_up(self):
        limit = time.monotonic() + 5
        while time.monotonic() < limit and not (self.codex.gone and not voice_sample._busy):
            time.sleep(0.01)
        return self.codex.gone and bool(self.codex.sent('thread/realtime/stop')) and not voice_sample._busy

    def spoken_lines(self):
        return [line['text'] for line in self.codex.sent('thread/realtime/appendSpeech')]

    def hear_it(self):
        with self.page() as socket:
            self.assertEqual(socket.receive_json(), {'type': 'answer', 'sdp': 'v=0 answer'})
            self.assertEqual(self.spoken_lines(), [], 'nothing is read before the page can hear')
            socket.send_json({'type': 'listening'})
            self.assertEqual(socket.receive_json(), {'type': 'spoken'})
            socket.send_json({'type': 'stop'})
            with self.assertRaises(WebSocketDisconnect):  # the server closes, no more frames
                socket.receive_json()

    def test_reads_one_sentence_in_the_picked_voice(self):
        self.hear_it()
        started = self.codex.sent('thread/realtime/start')[0]
        self.assertEqual(started['voice'], 'maple')
        self.assertTrue(started['prompt'].startswith(voice_sample.INSTRUCTIONS))
        self.assertNotIn(voice_live._MEMORY_HEADER.strip(), started['prompt'], 'no memory of the owner goes along')
        self.assertNotIn('initialItems', started)
        self.assertEqual(len(self.spoken_lines()), 1)
        self.assertIn(self.spoken_lines()[0], (voice_sample.GREETING_VI, voice_sample.GREETING_EN))
        self.assertTrue(self.hung_up())
        self.assertEqual(self.rested, [])

    def test_the_sentence_follows_the_language_of_the_screen(self):
        for lang, sentence in (('vi', voice_sample.GREETING_VI), ('en', voice_sample.GREETING_EN)):
            self.codex = FakeCodex()
            with mock.patch.object(wiring.localefmt, 'ngon_ngu_giao_dien', return_value=lang):
                self.hear_it()
            self.assertEqual(self.spoken_lines(), [sentence])

    def test_it_asks_for_chatgpt_live_and_leaves_the_settings_alone(self):
        self.hear_it()
        self.assertEqual(self.asked[0]['voice'],
                         {'chatgpt_voice': 'maple', 'call_engine': 'chatgpt', 'live_provider': 'chatgpt'})
        self.assertEqual(self.asked[0]['model'], {})
        self.assertEqual(self.saved, SETTINGS)

    def test_the_login_is_written_for_codex_first(self):
        self.hear_it()
        voice_routes.openai_oauth.write_codex_auth.assert_called_once()

    def test_each_reason_reaches_the_page_and_opens_nothing(self):
        for why in ('no_login', 'no_cli', 'old_cli', 'quota', 'locked'):
            self.route = {'engine': 'basic', 'detail': why}
            with self.page() as socket:
                self.assertEqual(socket.receive_json(), {'type': 'error', 'code': why, 'message': ''})
        self.assertEqual((self.providers, self.rested), ([], []))

    def test_unknown_voice_or_offer_is_refused(self):
        for offer in ({**OFFER, 'voice': '../x'}, {**OFFER, 'sdp': ''}, {'type': 'offer'}):
            with self.page(offer) as socket:
                self.assertEqual(socket.receive_json()['code'], 'failed')
        self.assertEqual((self.asked, self.providers), ([], []))

    def test_all_nine_voices_are_accepted(self):
        self.assertEqual(len(voice_live.CHATGPT_VOICES), 9)
        self.route = {'engine': 'basic', 'detail': 'no_login'}
        for voice in voice_live.CHATGPT_VOICES:
            with self.page({**OFFER, 'voice': voice}) as socket:
                self.assertEqual(socket.receive_json()['code'], 'no_login')

    def test_time_limit_closes_the_session(self):
        self.codex = FakeCodex(silent=True)
        with mock.patch.object(voice_sample, 'SESSION_SECONDS', 0.6), self.page() as socket:
            socket.receive_json()
            socket.send_json({'type': 'listening'})
            self.assertEqual(socket.receive_json()['code'], 'timeout')
        self.assertTrue(self.hung_up())

    def test_spent_plan_rests_the_account_in_use(self):
        self.codex = FakeCodex(start_error=SPENT)
        with self.page() as socket:
            self.assertEqual(socket.receive_json(), {'type': 'error', 'code': 'quota', 'message': ''})
        self.assertTrue(self.hung_up())
        self.assertEqual(self.rested, [('codex', 'acc2')])

    def test_plan_spent_while_reading(self):
        self.codex = FakeCodex(silent=True)
        with self.page() as socket:
            socket.receive_json()
            self.client.portal.call(lambda: self.codex.push('thread/realtime/error', message=SPENT))
            self.assertEqual(socket.receive_json()['code'], 'quota')
        self.assertEqual(self.rested, [('codex', 'acc2')])

    def test_a_refused_handshake_says_why(self):
        self.codex = FakeCodex(start_error='voice not allowed here')
        with self.page() as socket:
            frame = socket.receive_json()
        self.assertEqual(frame['code'], 'failed')
        self.assertIn('voice not allowed here', frame['message'])
        self.assertLessEqual(len(frame['message']), 300)
        self.assertTrue(self.hung_up())
        self.assertEqual(self.rested, [])

    def test_codex_dying_ends_it(self):
        self.codex = FakeCodex(silent=True)
        with self.page() as socket:
            socket.receive_json()
            self.client.portal.call(lambda: self.codex.push('_exit'))
            frame = socket.receive_json()
        self.assertEqual(frame['code'], 'failed')
        self.assertTrue(frame['message'])
        self.assertFalse(voice_sample._busy)

    def test_page_leaving_ends_it_without_speaking(self):
        with self.page() as socket:
            socket.receive_json()
        self.assertTrue(self.hung_up())
        self.assertEqual(self.spoken_lines(), [])

    def test_page_leaving_mid_sentence_hangs_up_and_frees_the_next_press(self):
        self.codex = FakeCodex(silent=True)
        with self.page() as socket:
            socket.receive_json()
            socket.send_json({'type': 'listening'})
        self.assertTrue(self.hung_up())
        self.codex = FakeCodex()
        self.hear_it()

    def test_only_one_at_a_time(self):
        with self.page() as first:
            first.receive_json()
            with self.page() as second:
                self.assertEqual(second.receive_json(), {'type': 'error', 'code': 'busy', 'message': ''})
            self.assertEqual(len(self.providers), 1)
            first.send_json({'type': 'listening'})
            self.assertEqual(first.receive_json(), {'type': 'spoken'})

    def test_hanging_up_finishes_even_when_codex_is_slow(self):
        self.codex = FakeCodex(slow_stop=0.5)
        with mock.patch.object(voice_sample, 'CLOSE_SECONDS', 0.05), self.page() as socket:
            socket.receive_json()
        self.assertTrue(self.hung_up())
        time.sleep(0.1)
        self.assertEqual(self.providers[0]._scratch_dir, '', 'the scratch folder is removed')

    def test_frames_that_are_not_tables_are_skipped(self):
        with self.page(offer=None) as socket:
            socket.send_text('not json')
            socket.send_text('[1]')
            socket.send_json(OFFER)
            self.assertEqual(socket.receive_json()['type'], 'answer')

    def test_a_stranger_is_refused(self):
        with mock.patch.object(voice_routes.cfgmod, 'gate_active', return_value=True), \
                mock.patch.object(voice_routes.cfgmod, 'valid_session', return_value=False):
            with self.assertRaises(WebSocketDisconnect) as refused, self.page() as socket:
                socket.receive_json()
        self.assertEqual(refused.exception.code, 1008)
        self.assertEqual(self.providers, [])

    def test_the_page_asks_again_for_a_new_sentence(self):
        # A browser keeps the sound under this number: the sentence of number 1 was another one.
        script = (DASHBOARD / 'voice-sample.js').read_text(encoding='utf-8')
        revision = int(re.search(r'\bREVISION = (\d+)', script).group(1))
        self.assertGreaterEqual(revision, 2)
        page = (DASHBOARD / 'index.html').read_text(encoding='utf-8')
        self.assertGreaterEqual(int(re.search(r'voice-sample\.js\?v=(\d+)', page).group(1)), 2)
        self.assertLess(voice_sample.SESSION_SECONDS * 1000, int(re.search(r'LIMIT_MS = (\d+)', script).group(1)))
        self.assertGreater(voice_sample.LINGER_SECONDS * 1000, int(re.search(r'TAIL_MS = (\d+)', script).group(1)))


if __name__ == '__main__':
    unittest.main()
