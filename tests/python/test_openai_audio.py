"""OpenAI's speech, hearing and call models around their shutdown days.

    python tests/run.py openai_audio

Shutdown days (developers.openai.com/api/docs/deprecations, read 2026-12-31): gpt-4o-mini-tts and
tts-1 on 2027-01-06, gpt-realtime on 2027-01-20, gpt-4o-transcribe and whisper-1 on 2027-02-26.
Checked here: a saved old name goes out as itself before its day and as the replacement after it; a
"no such model" answer moves to the other name on either side of that day; the reading aloud moves
from /audio/speech to the Realtime socket; settings are never rewritten. No network: httpx is
replaced, and a real local websocket server plays OpenAI.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import base64
import io
import json
import os
import tempfile
import wave
from datetime import date
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-oa-audio-')
os.environ['NAOTA_NO_STT_MODEL_DISCOVERY'] = '1'

import httpx  # noqa: E402
import websockets  # noqa: E402

import main  # noqa: E402
import openai_audio as oa  # noqa: E402
import stt  # noqa: E402
import stt_models  # noqa: E402
import voice_live  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

failures = []


def check(label, passed, seen=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  {seen}' if not passed else ''))
    if not passed:
        failures.append(label)


BEFORE, AFTER = date(2026, 12, 31), date(2027, 3, 1)
KEY = 'test-key'


def on(day):
    oa._refused_until.clear()
    return patch.object(oa, '_today', lambda: day)


# ---- The order of names ----
CASES = (
    ('gpt-4o-mini-tts', date(2027, 1, 6), 'gpt-realtime-2.1-mini'),
    ('tts-1-hd', date(2027, 1, 6), 'gpt-realtime-2.1-mini'),
    ('gpt-realtime', date(2027, 1, 20), 'gpt-realtime-2.1'),
    ('gpt-realtime-mini', date(2027, 1, 20), 'gpt-realtime-2.1-mini'),
    ('whisper-1', date(2027, 2, 26), 'gpt-transcribe'),
    ('gpt-4o-transcribe', date(2027, 2, 26), 'gpt-transcribe'),
    ('gpt-live-1', date(2027, 6, 1), 'gpt-live-1.1'),
)
for old, day, new in CASES:
    with on(date.fromordinal(day.toordinal() - 1)):
        check(f'{old}: itself on its last day', oa.candidates(KEY, old) == [old, new])
    with on(day):
        check(f'{old}: {new} from the shutdown day', oa.candidates(KEY, old)[0] == new)
with on(BEFORE):
    order = oa.candidates(KEY, 'gpt-realtime-2.1')
    check('new default: the old model stands behind it', order == ['gpt-realtime-2.1', 'gpt-realtime'])
    oa.note_refused(KEY, 'gpt-realtime-2.1')
    check('a refused name goes last', oa.candidates(KEY, 'gpt-realtime-2.1')[0] == 'gpt-realtime')
    check('... for that key only', oa.candidates('other', 'gpt-realtime-2.1')[0] == 'gpt-realtime-2.1')
    check("an unknown name is the owner's business", oa.candidates(KEY, 'my-model') == ['my-model'])
with on(AFTER):
    check('no dead model behind the new one', oa.candidates(KEY, 'gpt-transcribe') == ['gpt-transcribe'])

check(
    'refusals are recognised',
    oa.is_refusal(404)
    and oa.is_refusal(400, {'code': 'model_not_found'})
    and oa.is_refusal(400, {'message': 'The model `x` does not exist or you do not have access to it.'})
    and oa.is_refusal(error='The model `gpt-4o-mini-tts` has been deprecated'),
)
check(
    'other failures are not',
    not oa.is_refusal(429, {'code': 'insufficient_quota', 'message': 'You exceeded your quota'})
    and not oa.is_refusal(500, {'message': 'server error'})
    and not oa.is_refusal(401, {'message': 'Incorrect API key provided'})
    and not oa.is_refusal(400, {'message': 'Audio file might be corrupted or unsupported'}),
)

# ---- HTTP: speech and transcription ----
posts = []
missing = set()


class FakeHttp:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def post(self, url, json=None, data=None, headers=None, files=None):
        sent = json or data
        posts.append((url, sent))
        request = httpx.Request('POST', url)
        if sent['model'] in missing:
            error = {'error': {'code': 'model_not_found', 'message': 'no such model'}}
            return httpx.Response(404, json=error, request=request)
        if url.endswith('/speech'):
            return httpx.Response(200, content=b'ID3mp3', request=request)
        return httpx.Response(200, json={'text': 'xin chào anh chị'}, request=request)


def hear(day, model='', lang='vi', gone=()):
    posts.clear()
    missing.clear()
    missing.update(gone)
    with on(day), patch.object(stt.httpx, 'AsyncClient', FakeHttp):
        reply = asyncio.run(stt.openai_nghe(b'x' * 4000, 'v.webm', KEY, model, lang))
    return reply, [body for _url, body in posts]


reply, forms = hear(BEFORE)
check(
    'hearing: gpt-transcribe by default, the language as a list',
    reply.get('ok') and forms[0]['model'] == 'gpt-transcribe'
    and forms[0].get('languages[]') == ['vi'] and 'language' not in forms[0],
    forms,
)
reply, forms = hear(BEFORE, gone={'gpt-transcribe'})
check(
    'hearing: an account without it still hears through gpt-4o-transcribe',
    reply.get('ok') and [f['model'] for f in forms] == ['gpt-transcribe', 'gpt-4o-transcribe']
    and forms[1].get('language') == 'vi' and 'languages[]' not in forms[1],
    forms,
)
reply, forms = hear(BEFORE, model='whisper-1')
check('hearing: a saved whisper-1 is kept while it lives', [f['model'] for f in forms] == ['whisper-1'])
reply, forms = hear(AFTER, model='whisper-1')
check('hearing: a saved whisper-1 becomes gpt-transcribe', [f['model'] for f in forms] == ['gpt-transcribe'])
ranked = [{'id': name} for name in ('gpt-4o-transcribe', 'gpt-transcribe', 'gpt-live-transcribe')]
check('discovery: gpt-transcribe over gpt-4o, never the live one', stt_models.rank_openai(ranked) == 'gpt-transcribe')
ranked.append({'id': 'gpt-6-transcribe'})
check('discovery: a later generation still wins', stt_models.rank_openai(ranked) == 'gpt-6-transcribe')

# ---- A local websocket that behaves like the Realtime API ----
PCM = b'\x01\x00' * 2400
server_log = []
rules = {'http_404': set(), 'event_404': set(), 'no_ear': set(), 'status': 'completed', 'port': 0}
REAL_CONNECT = websockets.connect


def refusal(message, code='model_not_found'):
    return json.dumps({'type': 'error', 'error': {'code': code, 'message': message}})


async def vendor(socket, path):
    asked = (parse_qs(urlparse(path).query).get('model') or ['live'])[0]
    server_log.append(('open', asked))
    if asked in rules['event_404']:
        await socket.send(refusal(f'The model `{asked}` does not exist'))
        return
    if asked != 'live':
        await socket.send(json.dumps({'type': 'session.created'}))
    async for raw in socket:
        frame = json.loads(raw)
        server_log.append((frame['type'], frame))
        if frame['type'] == 'session.start':
            if frame['session']['model'] in rules['event_404']:
                await socket.send(refusal('The model does not exist'))
                return
            await socket.send(json.dumps({'type': 'session.started', 'session': {'id': 's1'}}))
        elif frame['type'] == 'session.update':
            ear = ((frame['session']['audio'].get('input') or {}).get('transcription') or {}).get('model')
            if ear in rules['no_ear']:
                await socket.send(refusal(f'Invalid transcription model {ear}', 'invalid_value'))
            else:
                await socket.send(json.dumps({'type': 'session.updated'}))
        elif frame['type'] == 'response.create':
            delta = base64.b64encode(PCM).decode()
            await socket.send(json.dumps({'type': 'response.output_audio.delta', 'delta': delta}))
            done = {'type': 'response.done', 'response': {'status': rules['status']}}
            await socket.send(json.dumps(done))


async def gatekeeper(path, headers):
    asked = (parse_qs(urlparse(path).query).get('model') or [''])[0]
    return (404, [], b'no') if asked in rules['http_404'] else None


def connect_locally(url, **options):
    parts = urlparse(url)
    return REAL_CONNECT(f'ws://127.0.0.1:{rules["port"]}{parts.path}?{parts.query}', **options)


def with_vendor(day, action, **changes):
    server_log.clear()
    rules.update({'http_404': set(), 'event_404': set(), 'no_ear': set(), 'status': 'completed'})
    rules.update(changes)

    async def scene():
        async with websockets.serve(vendor, '127.0.0.1', 0, process_request=gatekeeper) as server:
            rules['port'] = server.sockets[0].getsockname()[1]
            with on(day), patch('websockets.connect', connect_locally):
                return await action()

    return asyncio.run(scene())


def opened():
    return [detail for kind, detail in server_log if kind == 'open']


# ---- Reading aloud ----
def read(day, gone=(), voice=None, **changes):
    posts.clear()
    missing.clear()
    missing.update(gone)
    settings = {'model': {'openai_api_key': KEY}, 'voice': voice or {'openai_tts_voice': 'nova'}}
    before = json.dumps(settings)

    async def action():
        with patch.object(httpx, 'AsyncClient', FakeHttp):
            return await main.voice_routes._tts_openai('Xin chào', '+5%', settings)

    clip = with_vendor(day, action, **changes)
    check('... the saved settings are untouched', json.dumps(settings) == before)
    return clip


clip = read(BEFORE)
check('reading: /audio/speech with gpt-4o-mini-tts until its last day',
      clip == b'ID3mp3' and posts[0][1]['model'] == 'gpt-4o-mini-tts' and posts[0][1]['voice'] == 'nova')
clip = read(date(2027, 1, 6), voice={'openai_tts_model': 'tts-1', 'openai_tts_voice': 'nova'})
with wave.open(io.BytesIO(clip)) as sound:
    shape = (sound.getnchannels(), sound.getsampwidth(), sound.getframerate(), sound.getnframes())
check('reading: a saved tts-1 goes to Realtime mini from the shutdown day, as a WAV',
      shape == (1, 2, 24000, 2400) and opened() == ['gpt-realtime-2.1-mini'] and not posts)
ask = next(frame for kind, frame in server_log if kind == 'response.create')['response']
check('reading: the exact text and the nearest voice',
      ask['input'][0]['content'][0]['text'] == 'Xin chào'
      and ask['audio']['output']['voice'] == 'coral' and ask['output_modalities'] == ['audio'])
pace = next(frame for kind, frame in server_log if kind == 'session.update')['session']
check('reading: the speed is kept', pace['audio']['output']['speed'] == 1.05)
check('reading: every voice on the settings page has a Realtime voice',
      all(oa.realtime_voice(name) in voice_live._API_VOICES for name in (
          'alloy', 'ash', 'ballad', 'coral', 'echo', 'fable', 'nova', 'onyx', 'sage', 'shimmer', 'verse')))
clip = read(BEFORE, gone={'gpt-4o-mini-tts'})
check('reading: shut down early, Realtime reads', clip[:4] == b'RIFF')
clip = read(date(2027, 1, 6), http_404={'gpt-realtime-2.1-mini'})
check('reading: no Realtime access, the old model is still tried', clip == b'ID3mp3')
try:
    read(date(2027, 1, 6), status='failed')
    check('reading: a reading cut short is an error, not half a sentence', False)
except RuntimeError:
    check('reading: a reading cut short is an error, not half a sentence', True)

prefs = {'voice': {'tts_provider': 'openai'}, 'model': {'openai_api_key': KEY}}


async def fake_reading(text, rate, settings):
    return oa._wav(PCM)


with patch.object(main.cfgmod, 'read_settings', lambda: prefs), patch.object(
    main.voice_routes, '_tts_openai', fake_reading
):
    page = TestClient(main.app, base_url='http://127.0.0.1').get('/tts', params={'text': 'chào'})
check('/tts: a WAV is served as audio/wav', page.headers['content-type'] == 'audio/wav')


# ---- Calls ----
def call(day, provider=voice_live.OpenAIRealtime, model='', **changes):
    async def action():
        live = provider(KEY, model=model, recognition_lang='vi-VN')
        live.ANSWER_TIMEOUT = 3
        await live.connect()
        stream = live.events()
        first = await asyncio.wait_for(anext(stream), 3)
        await stream.aclose()
        await live.close()
        return live, first

    return with_vendor(day, action, **changes)


def setups():
    return [frame['session'] for kind, frame in server_log if kind == 'session.update']


live, first = call(BEFORE)
heard_by = setups()[0]['audio']['input']['transcription']
check('call: gpt-realtime-2.1 by default', opened() == ['gpt-realtime-2.1'] and first == {'type': 'ready'})
check('call: one set-up, today\'s transcription model', len(setups()) == 1
      and heard_by == {'model': 'gpt-4o-mini-transcribe', 'language': 'vi'}, heard_by)
for name in ('http_404', 'event_404'):
    live, first = call(BEFORE, **{name: {'gpt-realtime-2.1'}})
    check(f'call: account without the new model ({name}) keeps gpt-realtime',
          live.model == 'gpt-realtime' and first == {'type': 'ready'}, (live.model, first))
live, first = call(BEFORE, model='gpt-realtime')
check('call: a saved gpt-realtime is kept while it lives', opened() == ['gpt-realtime'])
live, first = call(AFTER, model='gpt-realtime')
heard_by = setups()[0]['audio']['input']['transcription']
check('call: after the days, both models are the new ones', opened() == ['gpt-realtime-2.1']
      and heard_by == {'model': 'gpt-transcribe', 'languages': ['vi']}, heard_by)
live, first = call(BEFORE, no_ear={'gpt-4o-mini-transcribe'})
check('call: a refused transcription model does not cost the prompt and tools',
      len(setups()) == 2 and setups()[1]['audio']['input']['transcription']['model'] == 'gpt-transcribe'
      and bool(setups()[1]['tools']) and first == {'type': 'ready'})
live, first = call(BEFORE, provider=voice_live.GPTLive)
check('GPT-Live: starts as before', live.model == 'gpt-live-1' and live.session_id == 's1' and first == {'type': 'ready'})
live, first = call(date(2027, 6, 1), provider=voice_live.GPTLive)
check('GPT-Live: gpt-live-1.1 from its day', live.model == 'gpt-live-1.1')
try:
    call(AFTER, event_404={'gpt-realtime', 'gpt-realtime-2.1'}, model='gpt-realtime')
    check('call: no model at all is an error the page can show', False)
except oa.ModelRefused as exc:
    check('call: no model at all is an error the page can show', 'does not exist' in str(exc))

if failures:
    print('\nFAIL:', len(failures), failures)
    raise SystemExit(1)
print('\nOK')
