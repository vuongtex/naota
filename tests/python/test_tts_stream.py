"""GET /tts with Edge STREAMS: the first bytes reach the browser as soon as Edge produces them.

    python tests/run.py tts_stream

Voice V1: `_tts_edge` used to collect the whole sentence into one `bytes` before answering, so
a 600-character sentence meant 1-2 seconds of silence. Edge now answers with a
`StreamingResponse`. What can break:
  1. Edge failing STRAIGHT AWAY (unknown voice, network down) must still be a real 502, not an
     empty 200 stream. That is why the first chunk is awaited BEFORE the response goes out.
  2. Stream headers: Accept-Ranges none (the browser must not ask for a Range) and no-cache.
  3. Edge often drops a single request, so the same voice is tried up to 2 more times while no
     audio byte has arrived yet.
  4. A voice that stays silent hands over to the multilingual voice of the same gender, for a
     minute, so the owner hears the answer; only when that one fails too does the client see 502.
No network: `edge_tts` is swapped for a fake module in sys.modules.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
import types

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-tts-'))

failures = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


DEFAULT_AUDIO = [b'ID3a', b'bbbb', b'cccc']
HOAIMY = 'vi-VN-HoaiMyNeural'


class FakeEdgeCommunicate:
    """Mimics edge_tts.Communicate; class attributes steer how the next attempts behave."""

    audio_chunks = list(DEFAULT_AUDIO)
    always_fail = False
    drop_next = 0  # this many upcoming attempts fail before sending audio, then Edge recovers
    attempts = 0
    voices_used = []
    texts_used = []
    silent_voices = ()  # these voices never answer, the others do

    def __init__(self, text, voice, rate='+0%'):
        self.text = text
        self.voice = voice
        self.rate = rate
        FakeEdgeCommunicate.attempts += 1
        FakeEdgeCommunicate.voices_used.append(voice)
        FakeEdgeCommunicate.texts_used.append(text)

    async def stream(self):
        if FakeEdgeCommunicate.always_fail or self.voice in FakeEdgeCommunicate.silent_voices:
            raise RuntimeError('Edge chết')
        if FakeEdgeCommunicate.drop_next > 0:
            FakeEdgeCommunicate.drop_next -= 1
            raise ConnectionResetError('Edge dropped the request')
        for chunk in FakeEdgeCommunicate.audio_chunks:
            yield {'type': 'audio', 'data': chunk}
            yield {'type': 'WordBoundary', 'data': b''}


fake_edge_module = types.ModuleType('edge_tts')
fake_edge_module.Communicate = FakeEdgeCommunicate
sys.modules['edge_tts'] = fake_edge_module

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

main._TTS_EDGE_RETRY_DELAYS = (0, 0)  # no real backoff sleeps during the test
# web_security answers 403 to unknown hosts, so talk to the loopback address.
client = TestClient(main.app, base_url='http://127.0.0.1')

real_read_settings = main.cfgmod.read_settings


def use_voice_settings(voice_block):
    main.cfgmod.read_settings = lambda: {'voice': voice_block, 'model': {}}


def speak(**extra):
    return client.get('/tts', params={'text': 'xin chào', **extra})


# Edge is the default provider (test settings have no tts_provider, or it is edge).
use_voice_settings({'tts_provider': 'edge'})

# Healthy Edge: one attempt, every chunk in order, streaming headers.
FakeEdgeCommunicate.attempts = 0
resp = speak(voice=HOAIMY)
check('edge stream: 200', resp.status_code == 200)
check('edge stream: healthy Edge is asked once', FakeEdgeCommunicate.attempts == 1)
check('edge stream: audio/mpeg', resp.headers.get('content-type', '').startswith('audio/mpeg'))
check('edge stream: nối đủ mọi khúc audio theo thứ tự', resp.content == b'ID3abbbbcccc')
check('edge stream: Accept-Ranges none', resp.headers.get('accept-ranges') == 'none')
check(
    'edge stream: không Content-Length (chunked)',
    'content-length' not in {name.lower() for name in resp.headers},
)

# The first two requests get dropped, the third goes through.
FakeEdgeCommunicate.attempts = 0
FakeEdgeCommunicate.voices_used = []
FakeEdgeCommunicate.drop_next = 2
resp = speak(voice=HOAIMY)
check('edge retry: 200 after two dropped requests', resp.status_code == 200)
check('edge retry: full audio after recovery', resp.content == b'ID3abbbbcccc')
check('edge retry: 3 attempts', FakeEdgeCommunicate.attempts == 3)
check(
    'edge retry: same voice every time, never swapped',
    FakeEdgeCommunicate.voices_used == [HOAIMY] * 3,
)
FakeEdgeCommunicate.drop_next = 0

# Edge that never works: a genuine 502 once the retries are spent.
FakeEdgeCommunicate.attempts = 0
FakeEdgeCommunicate.always_fail = True
resp = speak()
check('edge lỗi ngay: 502 thật chứ không phải stream rỗng', resp.status_code == 502)
check('edge always failing: 3 attempts, then the next voice once', FakeEdgeCommunicate.attempts == 4)

# A failure that took a long time is not retried: a dead Edge must not triple the wait for
# the 502.
saved_fast_window = main._TTS_EDGE_RETRY_FAST_S
main._TTS_EDGE_RETRY_FAST_S = 0  # makes every failure count as slow
FakeEdgeCommunicate.attempts = 0
resp = speak()
check(
    'edge slow failure: no retry, the next voice once, then 502',
    resp.status_code == 502 and FakeEdgeCommunicate.attempts == 2,
)
main._TTS_EDGE_RETRY_FAST_S = saved_fast_window
FakeEdgeCommunicate.always_fail = False

# A silent Vietnamese voice (Hoài My and Nam Minh on 2026-12-31): the multilingual voice of the
# same gender reads the original words, and keeps reading for a minute without asking again.
EMMA = 'en-US-EmmaMultilingualNeural'
ANDREW = 'en-US-AndrewMultilingualNeural'
NAMMINH = 'vi-VN-NamMinhNeural'


def edge_run(voice, silent, text='mở dashboard cho em'):
    FakeEdgeCommunicate.silent_voices = silent
    FakeEdgeCommunicate.voices_used = []
    FakeEdgeCommunicate.texts_used = []
    answer = client.get('/tts', params={'text': text, 'voice': voice, 'en': '0'})
    return answer, FakeEdgeCommunicate.voices_used


main.voice_routes.edge_speech._silent_until.clear()
resp, asked = edge_run(HOAIMY, (HOAIMY, NAMMINH))
check('silent Hoài My: Emma reads', resp.status_code == 200 and asked == [HOAIMY] * 3 + [EMMA])
check(
    'silent Hoài My: Emma gets the words without Vietnamese respelling',
    FakeEdgeCommunicate.texts_used[-1] == 'mở dashboard cho em',
)
resp, asked = edge_run(HOAIMY, (HOAIMY, NAMMINH))
check('the next sentence goes straight to Emma', resp.status_code == 200 and asked == [EMMA])
resp, asked = edge_run(NAMMINH, (HOAIMY, NAMMINH))
check('silent Nam Minh: a male voice reads', resp.status_code == 200 and asked[-1] == ANDREW)
main.voice_routes.edge_speech._silent_until.clear()
resp, asked = edge_run(HOAIMY, ())
check('a voice that answers is never swapped', asked == [HOAIMY])

# The same for voice notes sent on Telegram and Zalo.
import asyncio  # noqa: E402

import voice_note  # noqa: E402

edge_run(HOAIMY, (HOAIMY,))
main.voice_routes.edge_speech._silent_until.clear()
FakeEdgeCommunicate.voices_used = []
note = asyncio.run(voice_note._edge('xin chào anh chị', HOAIMY))
check(
    'voice note: a silent voice hands over to the next one',
    note == b'ID3abbbbcccc' and FakeEdgeCommunicate.voices_used == [HOAIMY, HOAIMY, EMMA],
)
FakeEdgeCommunicate.silent_voices = ()
main.voice_routes.edge_speech._silent_until.clear()

# A paid provider that fails reports the error instead of quietly falling back to Edge.
use_voice_settings({'tts_provider': 'elevenlabs', 'elevenlabs_key': ''})
resp = speak()
check('elevenlabs thiếu key: báo lỗi, không tự đổi giọng', resp.status_code == 502)

# Edge returning no audio at all is a 502 as well.
FakeEdgeCommunicate.audio_chunks = []
use_voice_settings({'tts_provider': 'edge'})
resp = speak()
check('edge không có audio: 502', resp.status_code == 502)
FakeEdgeCommunicate.audio_chunks = list(DEFAULT_AUDIO)

main.cfgmod.read_settings = real_read_settings

if failures:
    print('\nFAIL:', len(failures), failures)
    raise SystemExit(1)
print('\nOK - tts stream')
