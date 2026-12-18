"""The end of a dictation is fast again and loses nothing (2026-11-13).

    python tests/run.py dictation_speed

Owner, 2026-11-13: "phần đang viết lại câu cho đúng nó rất chậm" and "phần chép
lời real time thì nó lại thường bị sai". No network: the models are fakes. Pins:
  - the word rules give the same answer as before, much faster (similar_from
    never changes a result);
  - an everyday group of words is not turned into a name ("đã viết" is not
    "Naota", "cần và" is not "Canva");
  - the names of the MCP connections reach the model's prompt but never the
    fuzzy rules;
  - the quick API key is asked with thinking turned down and room for the whole
    sentence, per vendor;
  - an answer cut at the token limit is refused, not taken as the sentence;
  - a long dictation keeps every word, in the rewrite and in POST /stt/fix (it
    used to be cut at 2000 characters);
  - all the tries together stay inside the time the browser waits;
  - main.py lowers the thinking of the CLI that rewrites (Claude Code flag,
    Codex config).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, random, tempfile, time

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-dictation-speed-'))

import main  # noqa: E402
import nghe_sua  # noqa: E402
import transcript_fix  # noqa: E402
import voice_ear  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

caller = TestClient(main.app, base_url='http://127.0.0.1')
_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


# == similar_from: the cheap answer for pairs that cannot reach the floor, the exact one for the rest ==
random.seed(3)
letters = 'davitkgsnmore'
same_val = True
for _ in range(3000):
    a = ''.join(random.choice(letters) for _ in range(random.randint(1, 9)))
    second2 = ''.join(random.choice(letters) for _ in range(random.randint(1, 9)))
    complete = nghe_sua.do_giong(a, second2)
    received = nghe_sua.similar_from(a, second2, 0.8)
    if (complete >= 0.8 and received != complete) or (complete < 0.8 and received != 0.0):
        same_val = False
        break
verify(
    'similar_from: the full score at or above the floor, 0 below it (3000 random pairs)', same_val
)
verify(
    'similar_from: equal keys are 1.0, an empty one is 0.0',
    nghe_sua.similar_from('davit', 'davit', 0.8) == 1.0
    and nghe_sua.similar_from('', 'davit', 0.8) == 0.0,
)

# == speed ==
SPOKEN = (
    'phần nhận voice khi mà ấn tạm dừng ấy nó rất chậm và khi mà ấn dừng ghi để sửa nó rất chậm và ngay cả cái '
    'phần nhận voice này thì nó thường xuyên bị sai ví dụ anh đọc ravist OS thì nó bị sai em giúp anh tối ưu '
    'tốc độ và cải thiện cái phần chép lời này nhé'
)
BIG = (
    [
        'Gmail',
        'Google Calendar',
        'Google Drive',
        'Meta ADS',
        'Supabase',
        'Webcake MCP',
        'Pancake POS',
        'Notion',
        'Slack',
        'Zalo',
        'Shopee',
        'Haravan',
        'KiotViet',
        'TikTok Ads',
    ]
    + nghe_sua.fix_vocabulary({})
    + ['Từ khoá %d' % idx for idx in range(60)]
)[:90]
t0_val = time.perf_counter()
nghe_sua.sua(' '.join([SPOKEN] * 5), BIG)
took_val = time.perf_counter() - t0_val
print(f'     (400 words, 90 terms: {took_val * 1000:.0f} ms; it took about 17800 ms before)')
verify('rules: a 400-word dictation with 90 terms takes well under two seconds', took_val < 2.0)

# == everyday words are not names ==
TV = nghe_sua.fix_vocabulary({'voice': {'hotwords': 'Canva, Pancake'}})
retain = [
    'em làm rồi đã viết xong',
    'thôi đã viết rồi',
    'anh cần và em cũng cần',
    'ừ đã việc gì đâu',
    'anh thấy cần va chạm ít thôi',
]
for tmv in retain:
    verify(f'everyday words stay: {tmv!r}', nghe_sua.sua(tmv, TV) == tmv)
verify(
    'a misheard name is still fixed: Nauta ơi',
    nghe_sua.sua('Nauta ơi, mở lịch', TV) == 'Naota ơi, mở lịch',
)
verify(
    'a name split in two is still fixed: Nau ta ơi',
    nghe_sua.sua('Nau ta ơi, tóm tắt email', TV).startswith('Naota ơi'),
)
verify(
    'an everyday group spelled like the term is still the term',
    nghe_sua.sua('mở Naota giúp anh', TV) == 'mở Naota giúp anh',
)

# == the MCP names go to the prompt, not to the rules ==
real_labels_val = voice_ear._mcp_labels
voice_ear._mcp_labels = lambda: ['Canva', 'Webcake MCP']
observed = []


async def echo_fn(prompt):
    observed.append(prompt)
    return prompt.split('<cau_may_chep>\n', 1)[1].split('\n</cau_may_chep>', 1)[0]


real_query_user, real_rapid = transcript_fix._ASK, transcript_fix._ask_quick_api
transcript_fix._ASK = echo_fn
transcript_fix._ask_quick_api = None
transcript_fix._rewrite_cache.clear()
resp = asyncio.run(transcript_fix.rewrite_transcript({}, 'anh cần và em làm trang này', []))
verify(
    'rules: an MCP name does not rewrite everyday words',
    '<cau_may_chep>\nanh cần và em làm trang này\n' in observed[-1],
)
verify(
    'prompt: the MCP names are there for the model',
    'Canva' in observed[-1] and 'Webcake MCP' in observed[-1],
)
voice_ear._mcp_labels = real_labels_val

# == the quick key's request ==
content2 = transcript_fix.quick_api_body('groq', 'openai/gpt-oss-120b', 'sys', 'p', 'một ' * 100)
verify(
    'Groq gpt-oss: thinking low, room for the sentence and the thinking',
    content2.get('reasoning_effort') == 'low' and content2['max_tokens'] >= 6 * 100 + 200 + 1000,
)
content2 = transcript_fix.quick_api_body('groq', 'qwen/qwen3-32b', 'sys', 'p', 'một hai')
verify('Groq qwen3: thinking off', content2.get('reasoning_effort') == 'none')
content2 = transcript_fix.quick_api_body('groq', 'llama-3.3-70b-versatile', 'sys', 'p', 'một hai')
verify(
    'Groq llama: no thinking field (it would refuse one)',
    'reasoning_effort' not in content2 and content2['max_tokens'] > 0,
)
content2 = transcript_fix.quick_api_body('gemini', 'gemini-2.5-flash', 'sys', 'p', 'một hai')
verify('Gemini 2.5 flash: thinking off', content2.get('reasoning_effort') == 'none')
content2 = transcript_fix.quick_api_body('deepseek', 'deepseek-flash', 'sys', 'p', 'một hai')
verify('DeepSeek: thinking switched off out loud', content2.get('thinking') == {'type': 'disabled'})
content2 = transcript_fix.quick_api_body('openai', 'gpt-5-mini', 'sys', 'p', 'một hai')
verify(
    'OpenAI gpt-5: low, max_completion_tokens, no temperature',
    content2.get('reasoning_effort') == 'low'
    and 'max_completion_tokens' in content2
    and 'temperature' not in content2
    and 'max_tokens' not in content2,
)
content2 = transcript_fix.quick_api_body('openai', 'gpt-4o-mini', 'sys', 'p', 'một hai')
verify(
    'OpenAI gpt-4o-mini: as before (temperature 0, max_tokens, no thinking field)',
    content2.get('temperature') == 0
    and 'max_tokens' in content2
    and 'reasoning_effort' not in content2,
)
verify(
    'quick timeout: 5 s for a short sentence, more for a long one, capped',
    transcript_fix.quick_timeout('một hai') < 5.1
    and 5.1 < transcript_fix.quick_timeout('một ' * 300) <= transcript_fix.QUICK_TIMEOUT_MAX_S,
)


# == an answer cut at the token limit is refused ==
class FakeResponse:
    def __init__(self, data) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self):
        return self._data


class FakeClient:
    answer = None

    def __init__(self, *a, **k) -> None:
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None, headers=None):
        FakeClient.sent = json
        return FakeResponse(FakeClient.answer)


real_caller = transcript_fix.httpx.AsyncClient
transcript_fix.httpx.AsyncClient = FakeClient
PICK = ('groq', 'gk', 'openai/gpt-oss-120b', 'https://example.invalid')
FakeClient.answer = {
    'choices': [{'message': {'content': 'Câu bị cắt ở'}, 'finish_reason': 'length'}]
}
try:
    asyncio.run(real_rapid(PICK, 'p', 'câu bị cắt ở giữa chừng'))
    trimmed_declined = False
except RuntimeError:
    trimmed_declined = True
verify('an answer stopped at the token limit is a failure, not the sentence', trimmed_declined)
FakeClient.answer = {'choices': [{'message': {'content': 'Câu đầy đủ.'}, 'finish_reason': 'stop'}]}
verify(
    'a finished answer is the sentence',
    asyncio.run(real_rapid(PICK, 'p', 'câu đầy đủ')) == 'Câu đầy đủ.',
)
verify(
    'the request sent is the one quick_api_body builds',
    FakeClient.sent.get('reasoning_effort') == 'low',
)
transcript_fix.httpx.AsyncClient = real_caller

# == a long dictation keeps every word ==
lengthy = ' '.join(
    ['anh nói một đoạn dài về việc tối ưu tốc độ của phần chép lời'] * 160
)  # about 9800 characters
asked_val = []


async def never_fn(prompt):
    asked_val.append(prompt)
    return 'x'


transcript_fix._ASK = never_fn
transcript_fix._rewrite_cache.clear()
resp = asyncio.run(transcript_fix.rewrite_transcript({}, lengthy, []))
verify(
    'longer than MAX_REWRITE_CHARS: every word kept, no model asked',
    len(lengthy) > transcript_fix.MAX_REWRITE_CHARS
    and resp['text'] == lengthy
    and not asked_val
    and resp['source'] == 'rules',
)

MID = ' '.join(['anh nói một đoạn dài về việc tối ưu tốc độ'] * 70)  # about 3000 characters
transcript_fix._ASK = echo_fn
transcript_fix._rewrite_cache.clear()
ret = caller.post('/stt/fix', json={'text': MID, 'final': True, 'context': []})
verify(
    'POST /stt/fix no longer cuts at 2000 characters',
    len(MID) > 2000 and ret.json().get('text') == MID,
)
ret = caller.post('/stt/fix', json={'text': MID})
verify('POST /stt/fix without final: a long text keeps every word', ret.json().get('text') == MID)


# == the whole rewrite stays inside the browser's wait ==
order_val = []


async def hangs_fn(*a, **k) -> None:
    order_val.append('quick')
    await asyncio.sleep(30)


async def main_late_fn(prompt):
    order_val.append('main')
    return 'x'


transcript_fix._ASK = main_late_fn
transcript_fix._ask_quick_api = hangs_fn
real_allowance = transcript_fix.BUDGET_S
transcript_fix.BUDGET_S = 1.5
transcript_fix._rewrite_cache.clear()
t0_val = time.monotonic()
resp = asyncio.run(
    transcript_fix.rewrite_transcript(
        {'model': {'main': {'provider': 'anthropic-cli'}, 'groq_api_key': 'gk'}},
        'kiểm tra giúp anh',
        [],
    )
)
spent_val = time.monotonic() - t0_val
transcript_fix.BUDGET_S = real_allowance
verify(
    'a quick key that hangs is cut at the budget, the CLI is not started too late, the words stay',
    1.3 < spent_val < 3.0
    and order_val == ['quick']
    and resp == {'text': 'kiểm tra giúp anh', 'source': 'rules', 'ai': False},
)
verify("the budget fits inside the browser's 25-second wait", transcript_fix.BUDGET_S < 25)

transcript_fix._ASK, transcript_fix._ask_quick_api = real_query_user, real_rapid

# == main.py: the CLI that rewrites thinks at the lowest level ==
code_text = open(os.path.join(SERVER, 'main.py'), encoding='utf-8').read()
callable_obj = code_text[
    code_text.index('async def _transcript_rewrite_ask') : code_text.index(
        'transcript_fix.wire(ask=_transcript_rewrite_ask)'
    )
]
verify(
    'Claude Code rewrites at effort low, only where the CLI has the flag',
    'claude_cli.co_co("--effort")' in callable_obj and 'base.effort = "low"' in callable_obj,
)
verify(
    'Codex links of the rewrite get a low effort', '_rewrite_low_effort_codex(cli)' in callable_obj
)


class CodexCLI:  # same class name as the real engine
    def __init__(self) -> None:
        self.model = 'gpt-5.5-codex'
        self.extra_config = ['model_reasoning_effort=high', 'other=1']


real_effort_val = main._codex_effort
main._codex_effort = lambda model, level: 'low' if level == 'low' else ''
cx_val = CodexCLI()
main._rewrite_low_effort_codex(cx_val)
verify(
    'Codex: its effort becomes low, other config kept',
    cx_val.extra_config == ['other=1', 'model_reasoning_effort=low'],
)
main._codex_effort = lambda model, level: ''
cx_val = CodexCLI()
main._rewrite_low_effort_codex(cx_val)
verify(
    'Codex model without a low level: left at its own',
    cx_val.extra_config == ['model_reasoning_effort=high', 'other=1'],
)
main._codex_effort = real_effort_val
main._rewrite_low_effort_codex(
    object()
)  # an engine of another kind: nothing happens, nothing raised
verify('another engine is left alone', True)

if _breaks:
    print(f'\nFAIL - test_dictation_speed: {len(_breaks)}')
    raise SystemExit(1)
print('\nOK - test_dictation_speed: all pass')
