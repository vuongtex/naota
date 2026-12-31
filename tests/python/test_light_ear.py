"""The light offline Vietnamese ear: installed from the Tools page, heard first, never in the way.

No download here: the libraries and the model are stand-ins and a small script plays the worker."""

import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = tempfile.TemporaryDirectory(prefix='naota-viet-ear-', ignore_cleanup_errors=True)
os.environ['NAOTA_STATE_DIR'] = STATE.name
sys.path.insert(0, str(ROOT / 'server'))

import local_stt  # noqa: E402
import optional_tools as tools  # noqa: E402
import stt  # noqa: E402
import light_ear  # noqa: E402
import voice_ear  # noqa: E402

bad = []


def check(name, good, seen=''):
    print(('PASS ' if good else 'FAIL ') + name + ('' if good else f'  -> {seen}'))
    if not good:
        bad.append(name)


def load(path):
    spec = importlib.util.spec_from_file_location('worker_under_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = asyncio.run
KEYS = {'groq_api_key': 'g', 'openai_oauth': {'access_token': 't'}}
CFG = {'model': KEYS, 'voice': {}, 'locale': {'ui_lang': 'vi'}}
before = voice_ear.order(CFG, 'openai-oauth')

# 1. Not installed: nothing changes, nothing downloads by itself.
check('not installed: the order is the old one', before == ['chatgpt', 'groq'], before)
check('not installed: no folder appears', not light_ear.ROOT.exists())
check('not installed: thieu_key', run(light_ear.transcribe(b'x', 'a.ogg'))['ly_do'] == 'thieu_key')
card = tools.trang_thai('light_ear')
check('card: Install offered', (card['trang_thai'], card['go_duoc']) == ('chua_cai', False), card)
argv = tools._lenh_cai('light_ear')[0]
check('Install runs the worker into STATE_DIR', '--install' in argv and str(light_ear.LIB_DIR) in argv)
check('Whisper folder is left alone', not local_stt.ROOT.exists())
check('half a download is not ready', not light_ear.installed())
check('half a download can be removed', tools.trang_thai('light_ear')['go_duoc'])

# 2. Installed.
for library in ('sherpa_onnx', 'av', 'numpy'):
    (light_ear.LIB_DIR / library).mkdir(parents=True)
light_ear.MODEL_DIR.mkdir(parents=True)
for name in light_ear.MODEL_FILES:
    (light_ear.MODEL_DIR / name).write_bytes(b'0')
check('installed', light_ear.installed() and tools.trang_thai('light_ear')['trang_thai'] == 'san_sang')
check('auto: heard first', voice_ear.order(CFG, 'openai-oauth') == ['viet', *before])
check('multilingual dictation in a Vietnamese app too', voice_ear.order(CFG, lang='auto')[0] == 'viet')
check('another language: never', 'viet' not in voice_ear.order(CFG, lang='en-US'))
english = {**CFG, 'locale': {'ui_lang': 'en'}}
check('an English interface: never', 'viet' not in voice_ear.order(english, lang='auto'))
picked = {**CFG, 'voice': {'ear': 'groq'}}
check('an ear the owner picked still leads', voice_ear.order(picked)[:2] == ['groq', 'viet'])
check('ear off stays off', voice_ear.order({**CFG, 'voice': {'ear': 'off'}}) == [])
alone = voice_ear.select_ear({'model': {}, 'voice': {}, 'locale': {}})
check('no key at all: the page still uploads', (alone['provider'], alone['kind']) == ('viet', 'upload'))

# 3. The process: a stand-in worker.
fake = Path(STATE.name) / 'fake_worker.py'
light_ear.WORKER = fake


def worker(body):
    fake.write_text('import json, sys, time\n' + body, encoding='utf-8')


worker("open(sys.argv[-1], 'rb').read()\nprint('noise')\nprint(json.dumps({'ok': True, 'text': 'Đừng gửi'}))")
heard = run(light_ear.transcribe(b'abc', 'a.webm', 'vi'))
check('text comes back', heard.get('text') == 'Đừng gửi' and 'offline' in heard['model'], heard)
check('the clip is deleted', not list(light_ear.TMP_DIR.glob('*')))
worker("print(json.dumps({'ok': True, 'text': ''}))")
check('nothing heard', run(light_ear.transcribe(b'abc'))['ly_do'] == 'khong_nghe_ro')
worker("sys.exit('boom')")
check('a crash is loi', run(light_ear.transcribe(b'abc'))['ly_do'] == 'loi')
worker('time.sleep(30)')
light_ear.TIMEOUT = 0.5
check('a stuck worker is stopped', run(light_ear.transcribe(b'abc'))['ly_do'] == 'loi')

# 4. A customer's message is never lost to it: failing or unsure, the next ear listens.
calls = []


def ear(name, answer):
    async def listen(*_args, **_kwargs):
        calls.append(name)
        return dict(answer)

    return listen


OK = {'ok': True, 'text': 'nghe được', 'model': 'm'}
SILENT = {'ok': False, 'ly_do': 'khong_nghe_ro'}
DOWN = {'ok': False, 'ly_do': 'loi'}
stt.groq_nghe = ear('groq', OK)
for label, answer, wanted in (
    ('hears: nobody else is asked', OK, ['viet']),
    ('broken: Groq hears', DOWN, ['viet', 'groq']),
    ('heard nothing: Groq checks', SILENT, ['viet', 'groq']),
):
    calls.clear()
    got = run(stt.listen_any(b'x', 'a.ogg', {'groq': 'g'}, light=ear('viet', answer), order=['viet']))
    check(f'voice note, {label}', calls == wanted and got.get('ok'), (calls, got))
calls.clear()
got = run(stt.listen_any(b'x', 'a.ogg', {}, light=ear('viet', SILENT), order=['viet']))
check('voice note, only this ear and silence: said as it is', got['ly_do'] == 'khong_nghe_ro', got)

DRAFT = 'nhắc anh gọi điện cho kế toán lúc bảy giờ sáng mai'
for label, answer, draft, wanted in (
    ('good', {**OK, 'text': DRAFT}, DRAFT, ['viet']),
    ('cut short', {**OK, 'text': 'nhắc anh'}, DRAFT, ['viet', 'groq']),
    ('silent, no draft', SILENT, '', ['viet', 'groq']),
):
    calls.clear()
    light_ear.transcribe = ear('viet', answer)
    stt.groq_nghe = ear('groq', {**OK, 'text': DRAFT})
    got = run(voice_ear.transcribe_upload(CFG, b'x', 'v.webm', 'auto', draft, 'viet', ['groq']))
    check(f'dictation, {label}', calls == wanted and got['text'] == DRAFT, (calls, got))

# 5. The worker's own rules.
light = load(ROOT / 'server' / 'light_ear_worker' / 'worker.py')
check('capitals become ordinary text', light.readable('ĐỪNG GỬI  <unk> CHO') == 'Đừng gửi cho')
check('every model file is pinned by hash', all(len(h) == 64 for _path, h in light.FILES.values()))
check('server and worker agree on the files', set(light.FILES) == set(light_ear.MODEL_FILES))
folder = [p.name for p in (ROOT / 'server' / 'light_ear_worker').iterdir() if p.suffix == '.py']
check('the worker sits alone in its folder', folder == ['worker.py'], folder)
source = Path(STATE.name) / 'source' / 'data' / 'Vietnam_bpe_2000_new'
source.mkdir(parents=True)
(source / 'tokens.txt').write_text('changed')
target = Path(STATE.name) / 'target'
target.mkdir()
try:
    light._fetch(str(target), 'tokens.txt', (Path(STATE.name) / 'source').as_uri() + '/')
    refused = False
except RuntimeError:
    refused = True
check('a file with the wrong hash is refused and leaves nothing', refused and not list(target.iterdir()))

# 6. Whisper with the PyAV release that dropped a parameter it uses (new installs heard nothing).
whisper = load(ROOT / 'server' / 'offline_ear' / 'worker.py')
given = []


class Engine:
    def transcribe(self, sound, **_options):
        given.append(sound)
        if isinstance(sound, str):
            raise TypeError("open() got an unexpected keyword argument 'metadata_errors'")
        return iter([type('S', (), {'text': 'alo'})]), None


whisper._open_model = lambda *_a: Engine()
whisper._yield_cpu = lambda: None
whisper._samples = lambda path: [path]
sent = []
whisper._emit = lambda **fields: sent.append(fields)
whisper._run_transcribe('', '', '', 'a.ogg', 'vi', 1)
check('Whisper still hears with the newer PyAV', sent[-1]['text'] == 'alo' and given == ['a.ogg', ['a.ogg']])

# 7. Remove.
check('Remove', tools.go('light_ear')['ok'] and not light_ear.ROOT.exists())
check('and the old order is back', voice_ear.order(CFG, 'openai-oauth') == before)

print('\nALL PASS' if not bad else f'\nFAILED ({len(bad)})')
sys.exit(1 if bad else 0)
