"""Speech repair joined to the app: settings, keys, the main brain, POST /stt/fix and the voice brain.

    python tests/python/test_speech_wiring.py

The rules are covered by test_speech_words.py and the rewrite by test_speech_rewrite.py, both on
fakes. Here speech_host.py meets the real settings shape and main.py. No vendor is called.
"""

from _paths import main_family_source  # noqa: E402  (also puts server/ on sys.path)
import asyncio, os, tempfile, time  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-speech-wiring-')

import httpx  # noqa: E402
import main, speech_host, speech_rewrite, speech_words, voice_brain  # noqa: E402,E401
from fastapi.testclient import TestClient  # noqa: E402

failures = []
client = TestClient(main.app, base_url='http://127.0.0.1')


def check(name, ok, extra=''):
    print(('ok   ' if ok else 'FAIL ') + name + (f'  {str(extra)[:500]}' if extra != '' and not ok else ''))
    if not ok:
        failures.append(name)


asked = []  # who was asked, in order
vendor = {'answer': None, 'status': 200}
real_settings, real_ask = main.cfgmod.read_settings, speech_host._slot['ask']
check('main.py hands the main brain over', real_ask is main._transcript_rewrite_ask)


def vendors(request):
    asked.append(request.url.host)
    body = {'choices': [{'message': {'content': vendor['answer']}, 'finish_reason': 'stop'}]}
    return httpx.Response(vendor['status'], json=body)


def use(settings, brain=None, answer=None, status=200):
    async def ask(prompt):
        asked.append('main')
        if brain is None:
            raise RuntimeError('signed out')
        return brain

    asked.clear()
    vendor.update(answer=answer, status=status)
    speech_host._slot['ask'] = ask
    desk = speech_rewrite.Rewriter(lambda: settings, ask_main=speech_host._ask_main, main_brain=speech_host.main_brain,
                                   background=speech_host.background_model, connections=lambda: ['Canva'],
                                   client=lambda: httpx.AsyncClient(transport=httpx.MockTransport(vendors)))
    speech_host.rewriter.__dict__.update(desk.__dict__)
    speech_host.cfgmod.read_settings = lambda: settings


def fix(text, **more):
    reply = client.post('/stt/fix', json={'text': text, **more})
    return reply.status_code, reply.json()


HEARD = 'anh kiểm tra giúp em cái phần chép lời trên điện thoại nhé'
MEANT = 'Anh kiểm tra giúp em cái phần chép lời trên điện thoại nhé.'
CLAUDE = {'model': {'main': {'provider': 'anthropic-cli'}}, 'voice': {}}
CLAUDE_GROQ = {'model': {**CLAUDE['model'], 'groq_api_key': 'gk'}, 'voice': {}}
ROUTER = {'model': {'main': {'provider': 'openrouter', 'model': 'x'}, 'openrouter_key': 'ok', 'groq_api_key': 'gk'}}

# ---- who answers, on the shapes the Models page writes
use(CLAUDE_GROQ, brain=MEANT, answer=MEANT)
code, out = fix(HEARD, final=True, context=['x'] * 20)
check('a plan program and a Groq key: Groq, the program is never started',
      code == 200 and out == {'ok': True, 'text': MEANT, 'source': 'groq', 'ai': True} and asked == ['api.groq.com'], (out, asked))
use(CLAUDE_GROQ, brain=MEANT, status=500)
check('Groq down: the main brain is the last resort', fix(HEARD, final=True)[1]['source'] == 'main', asked)
use(CLAUDE, brain=MEANT)
check('no key at all: the main brain', fix(HEARD, final=True)[1]['source'] == 'main' and asked == ['main'], asked)
use(CLAUDE, brain=MEANT)
check('quick and no key: the words by the rules, no program started',
      fix(HEARD, final=True, quick=True)[1] == {'ok': True, 'text': HEARD, 'source': 'rules', 'ai': False} and asked == [], asked)
use(ROUTER, brain=MEANT, answer=MEANT)
check('a main brain on an API key goes first', fix(HEARD, final=True)[1]['source'] == 'main' and asked == ['main'], asked)
for provider in ('anthropic-cli', 'openai-oauth', 'grok-cli', 'antigravity-cli'):
    use({'model': {'main': {'provider': provider}}})
    check(f'{provider} is a program to start', speech_host.main_brain()['kind'] == 'cli')
use({'model': {'deepseek_api_key': 'd', 'auxiliary': {'provider': 'deepseek', 'model': 'deep-x'}}})
key = speech_host.quick_key(speech_host.cfgmod.read_settings())
check('the background model the owner chose is used with its key', key['provider'] == 'deepseek' and key['model'] == 'deep-x', key)
use({'model': {}})
check('no key: nothing to offer to the next-message guess', speech_host.quick_key({}) is None and speech_host.quick_key(None) is None)

# ---- POST /stt/fix
use(CLAUDE)
check('an old page: names only', fix('Nauta OS ơi')[1] == {'ok': True, 'text': 'NAOTA ơi', 'source': 'rules', 'ai': False}, fix('Nauta OS ơi'))
check('a failing brain and an odd context still answer', fix('natra', final=True, context='no list')[1]['ok'] is True)
broken = client.post('/stt/fix', content=b'not json', headers={'Content-Type': 'application/json'})
check('a broken body', broken.status_code == 200 and broken.json() == {'ok': False, 'text': '', 'ly_do': 'json_hong'}, broken.text)
LONG = ' '.join(['anh nói một đoạn dài về việc tối ưu tốc độ của phần chép lời'] * 160)
check('a very long dictation keeps every word', fix(LONG, final=True)[1]['text'] == LONG and fix(LONG)[1]['text'] == LONG)
EN = 'even though i speak in english it automatically translates into vietnamese'
use(CLAUDE_GROQ, brain='Mặc dù tôi nói tiếng Anh, nó tự dịch sang tiếng Việt.', answer='Dù tôi nói tiếng Anh nó tự dịch ra tiếng Việt.')
check('English is never handed back in Vietnamese', fix(EN, final=True)[1]['text'] == EN, fix(EN, final=True))
use(CLAUDE)
check('a connection name never enters the rules', fix('anh cần và em làm trang này')[1]['text'] == 'anh cần và em làm trang này')

# ---- odd settings of older versions
for odd in ({}, {'voice': None, 'model': None}, {'voice': {'hotwords': None}}, {'voice': {'hotwords': ''}}):
    check(f'settings {odd}: the assistant still has its name', speech_words.rule_words(odd)[0] == 'Naota')
check('an old hotwords box reads back', speech_words.rule_words({'voice': {'hotwords': 'OpenRouter, Pancake\n naota ; Zalo,, Pancake'}})[:4]
      == ['Naota', 'OpenRouter', 'Pancake', 'Zalo'])
check('Settings keeps the box tidy', speech_words.clean_owner_line(' Pancake;pancake\nZalo ,, naota') == 'Pancake, Zalo')
hint = speech_host.ear_hint({'voice': {'hotwords': 'Webcake'}})
check('the ear hears common English words and ends on the name', 'GitHub Actions' in hint and hint.endswith('Webcake, Naota') and len(hint) <= 600, hint)

# ---- what the release already did with names
for heard, want in {
    'Naôta mở trang việc giúp anh': 'Naota mở trang việc giúp anh',
    'cảm ơn Nota': 'cảm ơn Naota',
    'Nau ta ơi, tóm tắt email': 'Naota ơi, tóm tắt email',
    'nhắn cho Naôta là tôi đến muộn': 'nhắn cho Naôta là tôi đến muộn',
    'Naôta Beckham đá bóng hay': 'Naôta Beckham đá bóng hay',
    'hôm nay nào ta cùng xem số liệu': 'hôm nay nào ta cùng xem số liệu',
    'xem đơn trên pan cake': 'xem đơn trên Pancake',
    'ăn bánh kếp': 'ăn bánh kếp',
    'em làm rồi đã viết xong': 'em làm rồi đã viết xong',
    'anh cần và em cũng cần': 'anh cần và em cũng cần',
    'anh thấy cần va chạm ít thôi': 'anh thấy cần va chạm ít thôi',
    'tôi dùng Groq': 'tôi dùng Groq',
}.items():
    got = speech_words.fix_names(heard, speech_words.rule_words({'voice': {'hotwords': 'Canva, Pancake'}}))
    check(f'{heard!r}', got == want, got)

# ---- the main brain: lowest thinking, no tools, never the background model
source = main_family_source()
body = source[source.index('async def _transcript_rewrite_ask'):source.index('speech_host.wire(ask=_transcript_rewrite_ask)')]
check('the rewrite runs on the main brain, in the sandbox, without tools', all(part in body for part in (
    'spec=aux_engine.main_spec()', '_reply_policy_sandbox_engine(speech_rewrite.rewrite_role()', 'aux_engine.strip_tools(')))
check('it thinks as little as the program allows',
      'claude_cli.co_co("--effort")' in body and 'sandbox.effort = "low"' in body and '_rewrite_low_effort_codex(engine)' in body)

# ---- a long text leaves the event loop
words = speech_words.rule_words({})


async def others_wait():
    begun = last = time.perf_counter()
    worst = 0.0
    job = asyncio.create_task(speech_host.repaired(LONG * 3, words))
    while not job.done():
        await asyncio.sleep(0.002)
        now = time.perf_counter()
        worst, last = max(worst, now - last), now
    return await job, worst, time.perf_counter() - begun


same, worst, whole = asyncio.run(others_wait())
check('nobody else is kept waiting by a long text', same == LONG * 3 and worst < max(0.25, whole / 2), (worst, whole))
check('the voice brain takes a name written right and refuses a changed meaning',
      voice_brain.safe_transcript_rewrite('mở web kếch', 'mở Webcake') == 'mở Webcake'
      and voice_brain.safe_transcript_rewrite('mở trang kênh', 'mở trang Canva') == 'mở trang kênh')

speech_host.cfgmod.read_settings, speech_host._slot['ask'] = real_settings, real_ask
print()
print(f'FAIL {failures}' if failures else 'PASS')
raise SystemExit(1 if failures else 0)
