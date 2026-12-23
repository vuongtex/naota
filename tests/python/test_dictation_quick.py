"""A Gemini key acts as an ear for the dashboard mic.

    python tests/run.py dictation_quick

After the other ears in general, first when the main brain is Gemini, transcribed through
gemini_nghe with the vocabulary hint. Offline. What happens to the text afterwards (the quick
polish, POST /stt/fix) is in test_speech_wiring.py and test_speech_rewrite.py.
"""

import _paths, asyncio, contextlib, os, tempfile  # noqa: E401,E402

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-dictation-quick-'))

import stt, voice_ear  # noqa: E401,E402

_fails = []

GEM = {'gemini_api_key': 'AIza'}
GPT = {'openai_oauth': {'access_token': 'tok'}}


def check(name, cond, extra='') -> None:
    detail = f'  ({extra})' if extra and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + detail)
    if not cond:
        _fails.append(name)


@contextlib.contextmanager
def swapped(owner, attribute, replacement):
    original = getattr(owner, attribute)
    setattr(owner, attribute, replacement)
    try:
        yield
    finally:
        setattr(owner, attribute, original)


def voice_settings(*model_parts):
    merged = {}
    for part in model_parts:
        merged.update(part)
    return {'model': merged, 'voice': {}}


def check_gemini_ear():
    check(
        'a Gemini key is an ear of the dashboard mic',
        voice_ear.availability(voice_settings(GEM)).get('gemini') is True,
    )
    picked = voice_ear.select_ear(voice_settings(GEM), 'anthropic-cli')
    check(
        'only a Gemini key: the Gemini ear, upload kind',
        picked['provider'] == 'gemini' and picked['kind'] == 'upload',
        picked,
    )
    picked = voice_ear.select_ear(voice_settings(GEM, GPT), 'anthropic-cli')
    check(
        'Gemini comes after the ChatGPT plan',
        picked['provider'] == 'chatgpt' and picked['fallbacks'] == ['gemini'],
        picked,
    )
    picked = voice_ear.select_ear(voice_settings(GEM, GPT), 'gemini')
    check(
        'a Gemini main brain hears with its own model first',
        picked['provider'] == 'gemini' and picked['reason'] == voice_ear.REASON_SAME_VENDOR,
        picked,
    )
    check("'gemini' is not a settings choice: auto picks it", 'gemini' not in voice_ear.CHOICES)


def check_gemini_upload():
    request = {}

    async def fake_gemini(data, ten_file, api_key, model='', ngon_ngu=None, hotwords=''):
        request.update(key=api_key, lang=ngon_ngu, hotwords=hotwords)
        return {'ok': True, 'text': 'mở trang Models giúp anh', 'model': 'gemini'}

    with swapped(stt, 'gemini_nghe', fake_gemini):
        heard = asyncio.run(
            voice_ear.transcribe_upload(
                voice_settings(GEM), b'x' * 3000, 'voice.webm', 'auto', '', provider='gemini'
            )
        )
    check(
        'the Gemini ear hears the upload with the Gemini key',
        heard.get('ok')
        and request.get('key') == 'AIza'
        and heard.get('text') == 'mở trang Models giúp anh',
        (heard, request),
    )
    check(
        '... with the vocabulary hint, the language left to the model',
        request.get('lang') == '' and 'Naota' in (request.get('hotwords') or ''),
        request,
    )


check_gemini_ear()
check_gemini_upload()

if _fails:
    print(f'\nFAIL - test_dictation_quick: {len(_fails)}')
    raise SystemExit(1)
print('\nOK - test_dictation_quick: all pass')
