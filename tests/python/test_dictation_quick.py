"""Stop gives the text back at once when a speech model heard it.

    python tests/run.py dictation_quick

The rewrite was too slow, while ChatGPT and Claude transcribe with their own
model and are fast on stop. No network: the models are fakes. Pins:
  - `quick` (the ear heard the text) never starts the main brain's subscription
    CLI;
  - with no model that answers in a second, `quick` gives the word rules back at
    once;
  - a main brain on an API key still polishes in `quick`, and so does the quick
    API key;
  - without `quick` (the browser's own words) the CLI stays the last resort, as
    before;
  - POST /stt/fix passes `quick` on;
  - a Gemini key is an ear of the dashboard mic: after the others, first for a
    Gemini main brain, heard by gemini_nghe.
"""

import _paths  # noqa: F401
import asyncio, os, tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-dictation-quick-'))

import main  # noqa: E402
import stt  # noqa: E402
import transcript_fix  # noqa: E402
import voice_ear  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

caller = TestClient(main.app, base_url='http://127.0.0.1')
_breaks = list()


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  ({additional})' if additional and not predicate else '')
    )
    if not predicate:
        _breaks.append(label)


CLI_val = {'model': {'main': {'provider': 'anthropic-cli'}}}
CLI_GROQ_val = {'model': {'main': {'provider': 'anthropic-cli'}, 'groq_api_key': 'gsk'}}
interface = {'model': {'main': {'provider': 'openrouter', 'model': 'x'}, 'openrouter_key': 'or'}}
HEARD = 'anh kiểm tra giúp em cái phần chép lời trên điện thoại nhé'

real_query_user, real_rapid = transcript_fix._ASK, transcript_fix._ask_quick_api
invocations = list()


async def stub_main(prompt):
    invocations.append('main')
    return 'Anh kiểm tra giúp em cái phần chép lời trên điện thoại nhé.'


async def stub_rapid(pick, prompt, sentence):
    invocations.append(pick[0])
    return 'Anh kiểm tra giúp em cái phần chép lời trên điện thoại nhé!'


transcript_fix._ASK = stub_main
transcript_fix._ask_quick_api = stub_rapid


def rewrite_fn(cfg, quick):
    transcript_fix._rewrite_cache.clear()
    invocations.clear()
    return asyncio.run(transcript_fix.rewrite_transcript(cfg, HEARD, ['ngữ cảnh'], quick=quick))


try:
    # == the order of the tries ==
    verify(
        'quick, CLI main brain, no key: nothing to ask',
        transcript_fix.rewrite_tries(CLI_val, quick=True) == [],
    )
    verify(
        'quick, CLI main brain, Groq key: only Groq',
        transcript_fix.rewrite_tries(CLI_GROQ_val, quick=True) == ['groq'],
    )
    verify(
        'quick, main brain on an API key: the main brain still polishes',
        transcript_fix.rewrite_tries(interface, quick=True)[0] == 'main',
    )
    verify(
        'not quick, CLI main brain, Groq key: Groq, then the CLI as before',
        transcript_fix.rewrite_tries(CLI_GROQ_val) == ['groq', 'main'],
    )
    verify(
        'not quick, CLI main brain, no key: the CLI',
        transcript_fix.rewrite_tries(CLI_val) == ['main'],
    )

    # == what really runs ==
    resp = rewrite_fn(CLI_val, quick=True)
    verify('quick with only a CLI: the CLI is never started', invocations == [], invocations)
    verify(
        '... and the words come back as heard, by the rules',
        resp['source'] == 'rules' and not resp['ai'] and resp['text'].startswith('anh kiểm tra'),
        resp,
    )
    resp = rewrite_fn(CLI_GROQ_val, quick=True)
    verify(
        'quick with a Groq key: Groq polishes, the CLI is not asked',
        invocations == ['groq'] and resp['source'] == 'groq',
        invocations,
    )
    resp = rewrite_fn(CLI_val, quick=False)
    verify(
        "the browser's own words: the CLI rewrites them, as before",
        invocations == ['main'] and resp['source'] == 'main',
        invocations,
    )

    # == POST /stt/fix passes `quick` on ==
    observed = dict()
    real_rewrite_val = transcript_fix.rewrite_transcript

    async def spy_fn(cfg, text, ctx, quick=False):
        observed['quick'] = quick
        return {'text': text, 'source': 'rules', 'ai': False}

    transcript_fix.rewrite_transcript = spy_fn
    try:
        caller.post(
            '/stt/fix', json={'text': 'xin chào', 'final': True, 'quick': True, 'context': []}
        )
        verify('/stt/fix: quick true reaches the rewrite', observed.get('quick') is True, observed)
        caller.post('/stt/fix', json={'text': 'xin chào', 'final': True, 'context': []})
        verify(
            '/stt/fix: a page from before (no quick) gets the full rewrite',
            observed.get('quick') is False,
            observed,
        )
    finally:
        transcript_fix.rewrite_transcript = real_rewrite_val
finally:
    transcript_fix._ASK, transcript_fix._ask_quick_api = real_query_user, real_rapid

# == the Gemini ear ==
GEM = {'gemini_api_key': 'AIza'}
GPT = {'openai_oauth': {'access_token': 'tok'}}


def cfg(*parts):
    mat = dict()
    for pth in parts:
        mat.update(pth)
    return {'model': mat, 'voice': {}}


verify(
    'a Gemini key is an ear of the dashboard mic',
    voice_ear.availability(cfg(GEM)).get('gemini') is True,
)
ret = voice_ear.select_ear(cfg(GEM), 'anthropic-cli')
verify(
    'only a Gemini key: the Gemini ear, upload kind',
    ret['provider'] == 'gemini' and ret['kind'] == 'upload',
    ret,
)
ret = voice_ear.select_ear(cfg(GEM, GPT), 'anthropic-cli')
verify(
    'Gemini comes after the ChatGPT plan',
    ret['provider'] == 'chatgpt' and ret['fallbacks'] == ['gemini'],
    ret,
)
ret = voice_ear.select_ear(cfg(GEM, GPT), 'gemini')
verify(
    'a Gemini main brain hears with its own model first',
    ret['provider'] == 'gemini' and ret['reason'] == voice_ear.REASON_SAME_VENDOR,
    ret,
)
verify("'gemini' is not a settings choice: auto picks it", 'gemini' not in voice_ear.CHOICES)

dispatched = dict()


async def stub_gemini(data, ten_file, api_key, model='', ngon_ngu=None, hotwords=''):
    dispatched.update(key=api_key, lang=ngon_ngu, hotwords=hotwords)
    return {'ok': True, 'text': 'mở trang Models giúp anh', 'model': 'gemini'}


real_gemini_val = stt.gemini_nghe
stt.gemini_nghe = stub_gemini
try:
    output = asyncio.run(
        voice_ear.transcribe_upload(
            cfg(GEM), b'x' * 3000, 'voice.webm', 'auto', '', provider='gemini'
        )
    )
    verify(
        'the Gemini ear hears the upload with the Gemini key',
        output.get('ok')
        and dispatched.get('key') == 'AIza'
        and output.get('text') == 'mở trang Models giúp anh',
        (output, dispatched),
    )
    verify(
        '... with the vocabulary hint, the language left to the model',
        dispatched.get('lang') == '' and 'Naota' in (dispatched.get('hotwords') or ''),
        dispatched,
    )
finally:
    stt.gemini_nghe = real_gemini_val

if _breaks:
    print(f'\nFAIL - test_dictation_quick: {len(_breaks)}')
    raise SystemExit(1)
print('\nOK - test_dictation_quick: all pass')
