"""The ears of the app on the self-upgrading models: stt.py, stt_upgrade_wiring.py, stt_upgrade.py.

    python tests/run.py stt_upgrade_wiring

A small HTTP server on this machine plays Groq, OpenAI and Google, and a stand-in plays the Edge
voices, so the real requests are made and nothing leaves the machine. Pinned here:
  - which model name each ear really sends, before and after a check, and with the owner's pin;
  - a refused new model, a vendor that is down, a list that cannot be read;
  - two models hear the same clips, and only one that is not worse is taken;
  - the model lists the vendors publish, the odd names in them included;
  - the state folder a shipped 1.176 left behind: verdicts are kept, its clips are never played.
"""

import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import asyncio, base64, json, os, re, sys, tempfile, threading, time, types  # noqa: E401
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-stt-wiring-')

import config, stt, stt_upgrade, stt_upgrade_wiring as wiring, voice_ear  # noqa: E402, E401

failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


# ---- the vendors, on this machine -----------------------------------------------------------------

LISTS = {}  # vendor -> body of its model list
LIST_STATUS = {}  # vendor -> status code when it is not 200
HEARS = {}  # model -> 'down' | function(sentence) -> what it hears
asked, sent = [], []  # (vendor, headers, path) of list reads, (model, file name, sentence) of hearings
VOICE = b'OggS' + b'\0' * 64  # what a person recorded
SAID = 'Mở Facebook Ads giúp anh'


def clip(text):
    return b'\xff\xf3\x44\xc4' + b'\0' * 4000 + b'<<' + text.encode() + b'>>'


def sentence_in(raw):
    found = re.search(rb'<<(.*?)>>', raw, re.S)
    return found.group(1).decode() if found else SAID


class Vendor(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        vendor = self.path.split('/')[1]
        asked.append((vendor, dict(self.headers), self.path))
        self.answer(LIST_STATUS.get(vendor, 200), LISTS.get(vendor, {}))

    def do_POST(self):
        raw = self.rfile.read(int(self.headers['Content-Length']))
        if self.path.startswith('/gemini/'):
            model, name = self.path.split('/')[-1].split(':')[0], ''
            raw = base64.b64decode(json.loads(raw)['contents'][0]['parts'][1]['inline_data']['data'])
        else:
            model = re.search(rb'name="model"\r\n\r\n(.*?)\r\n', raw).group(1).decode()
            name = re.search(rb'filename="(.*?)"', raw).group(1).decode()
        sent.append((model, name, sentence_in(raw)))
        hears = HEARS.get(model, lambda sentence: sentence)
        if hears == 'down':
            return self.answer(400, {'error': {'message': f'{model} does not support this request'}})
        text = hears(sentence_in(raw))
        self.answer(200, {'text': text, 'candidates': [{'content': {'parts': [{'text': text}]}}]})


vendors = ThreadingHTTPServer(('127.0.0.1', 0), Vendor)
threading.Thread(target=vendors.serve_forever, daemon=True).start()
HOST = f'http://127.0.0.1:{vendors.server_port}'
real_addresses = dict(stt_upgrade.LIST_URLS)
stt_upgrade.LIST_URLS.update({name: f'{HOST}/{name}/models' for name in real_addresses})
stt.GROQ_STT_URL, stt.OPENAI_STT_URL = HOST + '/groq/hear', HOST + '/openai/hear'
stt.GEMINI_STT_URL = HOST + '/gemini/models/{model}:generateContent'

voices = {'made': [], 'down': False}


class Communicate:
    def __init__(self, text, voice):
        self.text, self.voice = text, voice

    async def stream(self):
        if voices['down']:
            raise OSError('no network')
        voices['made'].append((self.voice, self.text))
        yield {'type': 'audio', 'data': clip(self.text)}
        yield {'type': 'WordBoundary'}


sys.modules['edge_tts'] = types.SimpleNamespace(Communicate=Communicate)


def row(model_id, created=0, **more):
    return {'id': model_id, 'created': created, **more}


def google(name, method='generateContent'):
    return {'name': 'models/' + name, 'supportedGenerationMethods': [method]}


TODAY = {
    'groq': [
        row('llama-3.3-70b-versatile', 9),
        row('whisper-large-v3', 1, active=True),
        row('whisper-large-v3-turbo', 5, active=True),
        row('distil-whisper-large-v3-en', 6, active=True),
        row('meta-llama/llama-guard-4-12b'),
    ],
    'openai': [
        row('gpt-5.1', 30),
        row('whisper-1', 1),
        row('gpt-4o-transcribe', 10),
        row('gpt-4o-mini-transcribe', 11),
        row('gpt-4o-mini-transcribe-2025-12-15', 25),
        row('gpt-4o-transcribe-diarize', 26),
        row('gpt-realtime', 27),
        row('gpt-4o-mini-tts', 12),
    ],
    'gemini': [
        google('gemini-2.5-flash'),
        google('gemini-2.5-pro'),
        google('gemini-2.5-flash-lite'),
        google('gemini-3.8-flash-preview-09-2026'),
        google('gemini-flash-latest'),
        google('gemini-2.5-flash-preview-tts'),
        google('gemini-2.0-flash-001'),
        google('text-embedding-004', 'embedContent'),
    ],
}


def publish(**extra):
    for vendor, field in (('groq', 'data'), ('openai', 'data'), ('gemini', 'models')):
        LISTS[vendor] = {field: TODAY[vendor] + extra.get(vendor, [])}


async def no_pause(_seconds):
    return None


def new_folder(files=None):
    """A fresh state folder, as after a restart of the server; returns its path."""
    folder = Path(tempfile.mkdtemp(prefix='naota-stt-state-'))
    for name, data in (files or {}).items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return restart(folder)


def restart(folder):
    wiring._upgraders.clear()
    config.STATE_DIR = folder
    wiring.upgrader()._sleep = no_pause  # Groq's pause between clips
    asked.clear(), sent.clear(), voices['made'].clear()
    return folder


EARS = {'groq': stt.groq_nghe, 'openai': stt.openai_nghe, 'gemini': stt.gemini_nghe}


def hear(vendor, key='', pin=''):
    """One voice note through the ear; then the check behind it is allowed to finish."""

    async def go():
        before = len(sent)
        reply = await EARS[vendor](VOICE, 'v.ogg', key or 'key-' + vendor, pin, 'vi')
        models = [model for model, _name, sentence in sent[before:] if sentence == SAID]
        while wiring.upgrader()._tasks:
            await asyncio.sleep(0.005)
        return reply, models

    return asyncio.run(go())


def saved(folder, vendor):
    return json.loads((folder / 'stt_models.json').read_text(encoding='utf-8'))[vendor]


# ---- nothing is asked unless discovery is on -------------------------------------------------------

check('tests never ask a vendor for its models', os.environ.get(stt_upgrade.DISABLE_ENV) == '1')
check(
    'the addresses are the vendors\' own',
    real_addresses['groq'] == 'https://api.groq.com/openai/v1/models'
    and real_addresses['openai'] == 'https://api.openai.com/v1/models'
    and real_addresses['gemini'] == 'https://generativelanguage.googleapis.com/v1beta/models',
)
check(
    'the ears start from the models Naota used before',
    (stt.STT_MODEL_MAC_DINH, stt.OPENAI_STT_MODEL, stt.GEMINI_STT_MODEL)
    == ('whisper-large-v3', 'gpt-4o-transcribe', 'gemini-2.5-flash'),
)
publish(groq=[row('whisper-large-v4', 20, active=True)])
new_folder()
reply, models = hear('groq')
check('discovery off: the ear works and no list is read', reply.get('ok') and not asked, asked)
check('... with the default model on the wire', models == ['whisper-large-v3'], models)
os.environ.pop(stt_upgrade.DISABLE_ENV)

# ---- the lists the vendors publish -----------------------------------------------------------------

pick = stt_upgrade.pick_candidate
for label, vendor, extra, expected in (
    ('Groq today: the full Whisper, not turbo, not English only', 'groq', [], 'whisper-large-v3'),
    ('a v4 turbo does not push out the full v3', 'groq', [row('whisper-large-v4-turbo', 20)], 'whisper-large-v3'),
    ('a model Groq switched off is never picked', 'groq', [row('whisper-large-v5', active=False)], 'whisper-large-v3'),
    ('OpenAI today: gpt-4o-transcribe', 'openai', [], 'gpt-4o-transcribe'),
    ('the undated name beats a dated one of the same model', 'openai',
     [row('gpt-4o-transcribe-2026-03-01', 50)], 'gpt-4o-transcribe'),
    ('a preview transcribe model is not used', 'openai', [row('gpt-6-transcribe-preview', 60)], 'gpt-4o-transcribe'),
    ('Google today: stable 2.5 flash', 'gemini', [], 'gemini-2.5-flash'),
    ('Google ships 3.8 flash: the plain name before the -001 revision', 'gemini',
     [google('gemini-3.8-flash-001'), google('gemini-3.8-flash')], 'gemini-3.8-flash'),
):
    found = pick(vendor, TODAY[vendor] + extra)
    check(label, found == expected, found)
check('only turbo left: turbo rather than nothing', pick('groq', [row('whisper-large-v3-turbo')]) == 'whisper-large-v3-turbo')
check('only whisper-1 left: whisper-1', pick('openai', [row('whisper-1')]) == 'whisper-1')
check('no ear in the list: nothing', not pick('groq', [row('llama-3')]))
check('a Google model that writes no text is not picked', not pick('gemini', [google('gemini-9-flash', 'embedContent')]))

# ---- a new model ships at each vendor ----------------------------------------------------------------

publish(
    groq=[row('whisper-large-v4', 20, active=True)],
    openai=[row('gpt-5-transcribe', 40)],
    gemini=[google('gemini-3.8-flash'), google('gemini-3.8-flash-001')],
)
folder = new_folder()
newest = {'groq': 'whisper-large-v4', 'openai': 'gpt-5-transcribe', 'gemini': 'gemini-3.8-flash'}
for vendor, model in newest.items():
    default = stt_upgrade.DEFAULT_MODELS[vendor]
    start = len(sent)
    reply, models = hear(vendor)
    check(f'{vendor}: the first sentence does not wait, the default hears it', models == [default] and reply.get('ok'), models)
    scored = [model_id for model_id, _name, sentence in sent[start:] if sentence != SAID]
    check(
        f'{vendor}: both models hear the same 13 clips behind it',
        scored.count(default) == scored.count(model) == 13 and len(scored) == 26,
        scored,
    )
    reply, models = hear(vendor)
    check(f'{vendor}: the next sentence is on {model}', models == [model] and reply.get('model') == model, (models, reply))
    check(f'{vendor}: every word of every clip came through', saved(folder, vendor)['last']['candidate_score']['errors'] == 0,
          saved(folder, vendor)['last'])
check('one list read per vendor', [name for name, _h, _p in asked] == list(newest), asked)
headers = {name: found for name, found, _path in asked}
check(
    'each vendor is asked with its own key',
    headers['groq'].get('Authorization') == 'Bearer key-groq'
    and headers['openai'].get('Authorization') == 'Bearer key-openai'
    and {k.lower(): v for k, v in headers['gemini'].items()}.get('x-goog-api-key') == 'key-gemini',
)
check('no key in any address; Google is asked for its longest page',
      not any('key-' in path for _n, _h, path in asked) and 'pageSize=1000' in asked[2][2], [p for _n, _h, p in asked])
made_by = [voice for voice, _text in voices['made']]
check('the clips are spoken once for all three vendors, eleven of them by the Vietnamese voice',
      len(made_by) == 13 and made_by.count('vi-VN-HoaiMyNeural') == 11, made_by)
check('... and the two all-English ones by native English voices',
      all((voice.startswith('en-') == text.isascii()) for voice, text in voices['made']), voices['made'])
check('no key is written to the state folder', b'key-' not in (folder / 'stt_models.json').read_bytes())
check('the upgrader reports the models in use', wiring.upgrader().models_in_use() == newest, wiring.upgrader().models_in_use())

before = len(sent)
reply, models = hear('groq', key='second-key')
check('another key of the same vendor uses the model already scored, no second scoring',
      models == ['whisper-large-v4'] and len(sent) == before + 1, (models, len(sent) - before))
reply, models = hear('groq', pin='whisper-large-v3-turbo')
check("the owner's pin (voice.stt_model) is sent as is", models == ['whisper-large-v3-turbo'], models)

restart(folder)
reply, models = hear('groq')
check('after a restart the scored model is used at once', models == ['whisper-large-v4'], models)
check('... and is not scored again', len(sent) == 1 and not voices['made'], sent)

LIST_STATUS['groq'] = 503
restart(folder)
hear('groq')
reply, models = hear('groq')
check('the list is down: the last pick stays', models == ['whisper-large-v4'] and reply.get('ok'), models)
LIST_STATUS.clear()

# ---- the vendor refuses --------------------------------------------------------------------------------

restart(folder)
HEARS['whisper-large-v4'] = 'down'
reply, models = hear('groq')
check('refused new model: the same sentence is heard by the default',
      models == ['whisper-large-v4', 'whisper-large-v3'] and reply.get('ok') and reply.get('model') == 'whisper-large-v3',
      (models, reply))
reply, models = hear('groq')
check('the next sentence goes straight to the default', models == ['whisper-large-v3'], models)
HEARS['gpt-5-transcribe'] = HEARS['gpt-4o-transcribe'] = 'down'
reply, models = hear('openai')
check('vendor down for every model: a failure with the reason of the first try, as before',
      not reply.get('ok') and reply.get('ly_do') == 'loi'
      and 'gpt-5-transcribe does not support' in reply.get('noi_voi_naota', ''), reply)
check('... and the new model is not blamed', wiring.upgrader().models_in_use()['openai'] == 'gpt-5-transcribe')
HEARS['whisper-large-v3-turbo'] = 'down'
reply, models = hear('groq', pin='whisper-large-v3-turbo')
check("a pinned model that fails is not swapped behind the owner's back",
      models == ['whisper-large-v3-turbo'] and not reply.get('ok'), models)
HEARS.clear()
HEARS['whisper-large-v4'] = lambda sentence: ''
restart(folder)
reply, models = hear('groq')
check('nobody spoke: said so at once, no second model', models == ['whisper-large-v4'] and reply.get('ly_do') == 'khong_nghe_ro', models)
HEARS.clear()

# ---- scoring decides ---------------------------------------------------------------------------------------

publish(groq=[row('whisper-large-v4', 20)])
ENGLISH_ONLY = {'inbox': 'hộp thư', 'fanpage': 'trang', 'task': 'việc', 'deadline': 'hạn chót', 'workflow': 'quy trình',
                'email': 'thư điện tử', 'follow up': 'theo dõi', 'feedback': 'phản hồi', 'chatbot': 'máy trả lời'}


def translates(sentence):
    for term, other in ENGLISH_ONLY.items():
        sentence = sentence.replace(term, other)
    return sentence


HEARS['whisper-large-v4'] = translates
folder = new_folder()
hear('groq')
verdict = saved(folder, 'groq')
check('a new model that translates the English terms loses',
      verdict['last']['candidate_score']['terms_kept'] < verdict['last']['current_score']['terms_kept']
      and 'accepted' not in verdict and hear('groq')[1] == ['whisper-large-v3'], verdict)
month = verdict['rejected']['whisper-large-v4'] - time.time()
check('... and waits a month', 29 * 86400 < month <= 30 * 86400, month)
restart(folder)
hear('groq')
check('... also after a restart', len(sent) == 1, sent)

def deaf_to_english(sentence):
    return 'xin chào các bạn' if sentence.startswith(('Please', 'Remind')) else sentence


HEARS.clear()
HEARS['whisper-large-v4'] = deaf_to_english
folder = new_folder()
hear('groq')
check('a new model that cannot follow the English sentences loses', 'whisper-large-v4' in saved(folder, 'groq')['rejected'])
HEARS.clear()
HEARS['whisper-large-v3'] = HEARS['whisper-large-v4'] = deaf_to_english
folder = new_folder()
hear('groq')
check('both models miss them alike: nothing against the new one', saved(folder, 'groq')['accepted'] == 'whisper-large-v4')
HEARS.clear()
HEARS['whisper-large-v4'] = lambda sentence: '' if sentence.startswith('Remind') else sentence
HEARS['whisper-large-v3'] = lambda sentence: sentence if sentence.isascii() else 'nghe sai gần hết câu này rồi'
folder = new_folder()
hear('groq')
check('better Vietnamese does not hide an English sentence it cannot hear', 'whisper-large-v4' in saved(folder, 'groq')['rejected'],
      saved(folder, 'groq'))
HEARS.clear()
HEARS['whisper-large-v3'] = 'down'
folder = new_folder()
hear('groq')
check('the model in use answers nothing any more: the working one wins', saved(folder, 'groq')['accepted'] == 'whisper-large-v4')
HEARS.clear()
HEARS['whisper-large-v4'] = 'down'
folder = new_folder()
hear('groq')
check('a new model that fails on the clips loses', 'whisper-large-v4' in saved(folder, 'groq')['rejected'])
HEARS.clear()

voices['down'] = True
folder = new_folder()
hear('groq')
check('no Edge voice: nothing is measured or paid for, the model in use stays',
      len(sent) == 1 and hear('groq')[1] == ['whisper-large-v3'] and 'accepted' not in saved(folder, 'groq'), sent)
LISTS['groq'] = {'data': [row('whisper-large-v4')]}
folder = new_folder()
hear('groq')
check('... unless the vendor dropped the model in use', hear('groq')[1] == ['whisper-large-v4'])
voices['down'] = False

publish(groq=[row('whisper-large-v4', 20)])
folder = new_folder({
    'stt_bench/real/anh.ogg': b'OggS' + b'\0' * 100 + '<<Mở Zalo OA cho anh>>'.encode(),
    'stt_bench/real/refs.tsv': '# file\tsentence\tterms\nanh.ogg\tMở Zalo OA cho anh\tZalo OA\n'.encode(),
})
hear('groq')
check("the owner's own recordings join the set under their own name",
      [name for _m, name, _s in sent].count('anh.ogg') == 2 and saved(folder, 'groq')['last']['candidate_score']['samples'] == 14,
      sent[-4:])

# ---- the state folder of a shipped 1.176 ----------------------------------------------------------------
# Written by the 1.176 code itself (its own scoring, stand-in vendors); only the expiry is moved.

SCORE = '{"wer": 0.027, "terms": 20, "terms_total": 20, "answered": 13, "clips": 13}'
OLD_STATE = (
    '{"groq": {"accepted": "whisper-large-v4", "last": {"at": 1798007300, "in_use": "whisper-large-v3", '
    '"candidate": "whisper-large-v4", "reason": "not_worse", "scores": {"whisper-large-v3": %s, '
    '"whisper-large-v4": %s}, "result": "switch"}}, '
    '"openai": {"rejected": {"gpt-5-transcribe": %d}, "last": {"at": 1798007300, "in_use": "gpt-4o-transcribe", '
    '"candidate": "gpt-5-transcribe", "reason": "more_word_errors", "scores": {"gpt-4o-transcribe": %s, '
    '"gpt-5-transcribe": {"wer": 0.073, "terms": 17, "terms_total": 20, "answered": 13, "clips": 13}}, '
    '"result": "keep"}}, "gemini": {"accepted": "gemini-3.8-flash"}}'
)
OLD_CLIPS = ('v2', 'v3', 'e1', 'e2', 'm1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm8', 'm9', 'm10')
old_files = {f'stt_gate/{name}.mp3': clip('OLD ' + name) for name in OLD_CLIPS}
old_files['stt_models.json'] = (OLD_STATE % (SCORE, SCORE, time.time() + 20 * 86400, SCORE)).encode()
publish(
    groq=[row('whisper-large-v4', 20)],
    openai=[row('gpt-5-transcribe', 40)],
    gemini=[google('gemini-3.8-flash')],
)
folder = new_folder(old_files)
used = {vendor: hear(vendor)[1] for vendor in EARS}
check('1.176: accepted models are used from the first sentence',
      used == {'groq': ['whisper-large-v4'], 'openai': ['gpt-4o-transcribe'], 'gemini': ['gemini-3.8-flash']}, used)
check('1.176: what it judged is not scored again', len(sent) == 3 and not voices['made'], sent)
publish(groq=[row('whisper-large-v5', 30)])
restart(folder)
hear('groq')
old_heard = [sentence for _m, _n, sentence in sent if sentence.startswith('OLD ')]
check('1.176: its clips are never played for the new sentences',
      not old_heard and len(voices['made']) == 13 and saved(folder, 'groq')['last']['candidate_score']['errors'] == 0, old_heard)
check('1.176: its clips stay on the disk untouched',
      all((folder / name).read_bytes() == data for name, data in old_files.items() if name.endswith('.mp3')))
check('1.176: the other vendors keep their verdicts when the file is written again',
      'gpt-5-transcribe' in saved(folder, 'openai')['rejected'] and saved(folder, 'gemini')['accepted'] == 'gemini-3.8-flash'
      and saved(folder, 'groq')['accepted'] == 'whisper-large-v5')
folder = new_folder({'stt_models.json': b'{"groq": '})
check('a damaged file counts as nothing yet', hear('groq')[1] == ['whisper-large-v3'])

# ---- the rest of the app -------------------------------------------------------------------------------------

check('one upgrader per state folder', wiring.upgrader() is wiring.upgrader())
check('the ear picker still knows the three keyed ears', {'groq', 'openai', 'gemini'} <= set(voice_ear.RANKING))
for gone in ('stt_models', 'stt_gate'):
    check(f'{gone}.py is gone and nothing asks for it', not (_paths.SERVER / f'{gone}.py').exists() and gone not in sys.modules)

vendors.shutdown()
if failures:
    print('\nFAIL:', len(failures), failures)
    raise SystemExit(1)
print('\nOK - stt_upgrade_wiring')
