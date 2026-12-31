"""Models that think, and Gemini models Google has switched off.

1. A card still set to gemini-2.5-flash or 2.5-pro is answered by Google's replacement, on the
   Gemini card, on OpenRouter, in a call and when hearing audio. The saved choice stays.
2. An OpenAI model with a thinking level on keeps that level while it uses tools: the turn goes to
   the Responses API, and the reasoning items travel back with the tool results.
3. "Off" on OpenRouter really is off for GPT models, or the lowest level they accept.
4. The dictation fix and the next-message guess send requests a thinking model accepts.
5. A card left on "default" still names the model that answered.

No network: every request ends in a fake transport."""

import asyncio, json, os, sys, tempfile  # noqa: E401
from pathlib import Path
from unittest.mock import patch

sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-thinking-')
SERVER = Path(__file__).resolve().parents[2] / 'server'
sys.path.insert(0, str(SERVER))

import httpx  # noqa: E402

import config  # noqa: E402
import engine  # noqa: E402
import gemini_models  # noqa: E402
import mcp_client  # noqa: E402
import next_prompt  # noqa: E402
import openai_models  # noqa: E402
import provider_cards  # noqa: E402
import stt  # noqa: E402
import transcript_fix  # noqa: E402
import voice_brain  # noqa: E402

failed = []


def check(label, passed, detail=''):
    print(f'{"ok   " if passed else "FAIL "}{label}' + ('' if passed else f'  [{detail}]'))
    if not passed:
        failed.append(label)


MESSAGES = [
    {'role': 'system', 'content': 'You are Naota.'},
    {'role': 'user', 'content': 'hello'},
]
TOOL = {
    'fn': 'look_up',
    'description': 'x',
    'schema': {'type': 'object', 'properties': {'q': {'type': 'string'}}},
}
SPEC = {'type': 'function', 'function': {'name': 'look_up', 'parameters': TOOL['schema']}}
REAL_CLIENT = httpx.AsyncClient
sent = []


def sse(*events):
    lines = ''.join(f'data: {json.dumps(e)}\n\n' for e in events)
    return httpx.Response(200, headers={'content-type': 'text/event-stream'}, text=lines)


def plain_answer(request):
    if json.loads(request.content).get('stream'):
        return sse({'choices': [{'delta': {'content': 'hi'}, 'finish_reason': 'stop'}]})
    message = {'role': 'assistant', 'content': 'hi'}
    if 'generateContent' in str(request.url):
        parts = {'content': {'parts': [{'text': 'xin chao'}]}}
        return httpx.Response(200, json={'candidates': [parts]})
    return httpx.Response(200, json={'choices': [{'message': message, 'finish_reason': 'stop'}]})


def run(call, reply=plain_answer):
    """The events (or the result) of an engine call; what it sent is left in `sent`."""
    sent.clear()

    def network(request):
        sent.append((str(request.url), json.loads(request.content)))
        return reply(request)

    def client(*_args, **kwargs):
        own = kwargs.get('transport')
        return REAL_CLIENT(transport=own or httpx.MockTransport(network))

    async def drain():
        started = call()
        if hasattr(started, '__aiter__'):
            return [event async for event in started]
        return await started

    with patch.object(httpx, 'AsyncClient', client):
        return asyncio.run(drain())


# ---- 1. Gemini models that are gone ----
LITE, FLASH = 'gemini-3.5-flash-lite', 'gemini-3.8-flash'
for old, new in (('gemini-2.5-flash', LITE), ('gemini-2.5-pro', FLASH), ('gemini-2.0-flash', LITE)):
    check(f'{old} -> {new}', openai_models.live_model('gemini', old) == new)
    routed = openai_models.live_model('openrouter', f'google/{old}')
    check(f'OpenRouter google/{old} -> google/{new}', routed == f'google/{new}', routed)
for kept in ('gemini-2.5-flash-lite', 'gemini-3.8-flash', 'gemini-helium', 'gemma-3'):
    check(f'{kept} is left alone', openai_models.live_model('gemini', kept) == kept)

for label, call in (
    ('chat', lambda: engine.gemini_stream('k', 'gemini-2.5-pro', MESSAGES)),
    ('chat with tools', lambda: engine.gemini_chat_with_mcp('k', 'gemini-2.5-pro', MESSAGES, 'off', [TOOL], {})),
):
    events = run(call)
    check(f'Gemini {label}: the replacement is sent', sent[0][1]['model'] == FLASH, sent)
    check(f'Gemini {label}: and named', {'type': 'meta', 'model': FLASH} in events, events)
run(lambda: engine.openrouter_stream('k', 'google/gemini-2.5-flash', MESSAGES))
check('OpenRouter sends the replacement', sent[0][1]['model'] == f'google/{LITE}', sent)

listed = {card['id']: card for card in provider_cards.PROVIDER_DEFS}['gemini']['default_models']
catalog = config._DEFAULT['model']['catalog']
offered = [*listed, *catalog['gemini'], *(m.removeprefix('google/') for m in catalog['openrouter'])]
offered += [voice_brain.BRAIN_PROVIDERS['gemini']['default_model']]
offered += [voice_brain.BRAIN_PROVIDERS['openrouter']['default_model'].removeprefix('google/')]
gone = [model for model in offered if model in gemini_models.RETIRED]
check('no card, list or call default offers a model that is gone', not gone, gone)

voice = {'voice': {'brain_models': {'gemini': 'gemini-2.5-flash'}}}
brain = voice_brain.ApiVoiceBrain('gemini', 'k', voice_brain.brain_model_for(voice['voice'], 'gemini'))


async def one_voice_turn():
    async for _piece in brain.stream('chào', []):
        pass


try:
    run(one_voice_turn)
except Exception as exc:  # noqa: BLE001 - only the request matters here
    print('  voice turn:', type(exc).__name__, exc)
check('a call sends the replacement', sent and sent[0][1]['model'] == LITE, sent)
check('the saved call model is untouched', voice['voice']['brain_models']['gemini'] == 'gemini-2.5-flash')

heard = run(lambda: stt.gemini_nghe(b'RIFF0000WAVE', 'a.wav', 'k', 'gemini-2.5-flash'))
url, body = sent[0]
check('hearing with Gemini uses the replacement', f'/{LITE}:' in url and heard.get('ok'), (url, heard))
check(
    'with a level it takes',
    body['generationConfig']['thinkingConfig'] == {'thinkingLevel': 'minimal'},
    body['generationConfig'],
)
levels = {
    'gemini-3.8-flash': {'thinkingLevel': 'low'},
    'gemini-4-carbon': {'thinkingLevel': 'low'},
    'gemini-helium': {'thinkingLevel': 'minimal'},
    'gemini-2.5-flash-lite': {'thinkingBudget': 0},
}
got = {model: gemini_models.quiet_thinking_config(model) for model in levels}
check('the level per model', got == levels, got)

# ---- 2. OpenAI: thinking and tools together ----
REASONING = {'type': 'reasoning', 'id': 'rs_1', 'encrypted_content': 'abc', 'summary': []}
CALL = {'type': 'function_call', 'call_id': 'c1', 'name': 'look_up', 'arguments': '{"q": "a"}'}


def responses_reply(request):
    asked = json.loads(request.content)
    usage = {'input_tokens': 10, 'output_tokens': 5}
    answered = any(item.get('type') == 'function_call_output' for item in asked['input'])
    if not answered:
        done = {'id': 'r1', 'status': 'completed', 'output': [REASONING, CALL], 'usage': usage}
        return sse({'type': 'response.completed', 'response': done})
    text = {'type': 'message', 'content': [{'type': 'output_text', 'text': 'xong rồi'}]}
    done = {'id': 'r2', 'status': 'completed', 'output': [text], 'usage': usage}
    return sse(
        {'type': 'response.output_text.delta', 'delta': 'xong '},
        {'type': 'response.output_text.delta', 'delta': 'rồi'},
        {'type': 'response.completed', 'response': done},
    )


async def fake_route(_route, name, args):
    return f'{name} said {args}'


def with_tools(model, level, reply=responses_reply):
    with patch.object(mcp_client, 'call_route', fake_route):
        return run(lambda: engine.openai_chat_with_mcp('k', model, MESSAGES, level, [TOOL], {}), reply)


for model, level, effort in (
    ('gpt-6-luna', 'high', 'high'),
    ('gpt-6.2-sol', 'medium', 'medium'),
    ('gpt-6.2-sol', 'off', 'low'),  # cannot be switched off
):
    events = with_tools(model, level)
    name = f'{model}, thinking {level}'
    url, first = sent[0]
    check(f'{name}: Responses API', url.endswith('/v1/responses') and len(sent) == 2, sent)
    check(f'{name}: the level goes along with the tools', first['reasoning'] == {'effort': effort}, first)
    check(
        f'{name}: tools stay as they are, nothing is stored',
        first['tools'][0]['strict'] is False
        and first['tools'][0]['name'] == 'look_up'
        and first['store'] is False
        and first['instructions'].startswith('You are Naota.'),
        first,
    )
    second = sent[1][1]['input']
    kinds = [item['type'] for item in second]
    check(
        f'{name}: the thinking goes back in front of the result',
        kinds == ['message', 'reasoning', 'function_call', 'function_call_output']
        and second[1] == REASONING,
        kinds,
    )
    text = [e for e in events if e['type'] == 'text']
    check(f'{name}: the answer', [e['content'] for e in text] == ['xong rồi'], events)
    previews = [e['content'] for e in events if e['type'] == 'delta']
    check(f'{name}: written out as it comes', previews == ['xong ', 'rồi'] and text[0]['streamed'], events)
    usage = [e for e in events if e['type'] == 'usage']
    check(f'{name}: both rounds are counted', usage == [{'type': 'usage', 'input': 20, 'output': 10}], usage)

events = with_tools('gpt-6-luna', 'off', plain_answer)
url, body = sent[0]
check(
    'thinking off stays on Chat Completions',
    url.endswith('/chat/completions') and body['reasoning_effort'] == 'none',
    sent,
)


def refuses_level(request):
    if 'reasoning' in json.loads(request.content):
        problem = {'message': "Unsupported value: 'reasoning.effort'"}
        return httpx.Response(400, json={'error': problem})
    return responses_reply(request)


events = with_tools('gpt-9-nova', 'high', refuses_level)
check(
    'a level the model does not know never costs the answer',
    any(e.get('content') == 'xong rồi' for e in events),
    events,
)
busy = with_tools('gpt-6-luna', 'high', lambda _r: httpx.Response(503, json={'error': {'message': 'busy'}}))
check('a busy OpenAI is marked as passing', busy[-1].get('tam_thoi') and busy[-1].get('ma') == 503, busy)
quota = sse({'type': 'response.failed', 'response': {'error': {'code': 'server_error', 'message': 'x'}}})
broken = with_tools('gpt-6-luna', 'high', lambda _r: quota)
check('a failure inside the stream too', broken[-1].get('tam_thoi') is True, broken)

os.environ['NAOTA_API_STREAM_TOOLS'] = '0'


def whole_reply(request):
    streamed = responses_reply(request).text.strip().split('data: ')[-1]
    return httpx.Response(200, json=json.loads(streamed)['response'])


events = with_tools('gpt-6-luna', 'high', whole_reply)
check('streaming switched off: same answer', events[-1].get('content') == 'xong rồi', events)
del os.environ['NAOTA_API_STREAM_TOOLS']

plan = run(
    lambda: engine.single_tool_plan('openai', 'k', 'gpt-6.2-sol', MESSAGES, 'off', SPEC),
    lambda _r: httpx.Response(200, json={'id': 'p', 'output': [CALL], 'usage': {}}),
)
check(
    'the planner works on a model that always thinks',
    plan['status'] == 'ok'
    and plan['arguments'] == {'q': 'a'}
    and sent[0][1]['tool_choice'] == {'type': 'function', 'name': 'look_up'},
    (plan, sent),
)

# ---- 3. OpenRouter: off is off ----
wanted = {
    'openai/gpt-6-luna': 'none',
    'openai/gpt-5.5': 'none',
    'openai/gpt-5.6-terra:nitro': 'none',
    '~openai/gpt-luna-latest': 'none',
    'openai/gpt-6.2-sol': 'low',
    'openai/gpt-6.3-astra': 'low',
    'openai/gpt-5.5-pro': None,
    'openai/gpt-4o': None,
    'openai/gpt-oss-120b': None,
    'anthropic/claude-sonnet-5': None,
}
for model, effort in wanted.items():
    run(lambda model=model: engine.openrouter_stream('k', model, MESSAGES, 'off'))
    said = sent[0][1].get('reasoning')
    check(f'OpenRouter {model} off -> {effort}', said == ({'effort': effort} if effort else None), said)
run(lambda: engine.openrouter_stream('k', 'openai/gpt-6.2-sol', MESSAGES, 'high'))
check('OpenRouter high stays high', sent[0][1]['reasoning'] == {'effort': 'high'}, sent)

# ---- 4. Short helper calls ----
SHORT = {'temperature': 0, 'max_tokens': 80}
for provider, model, field, value, roomy in (
    ('openai', 'gpt-6.2-sol', 'reasoning_effort', 'low', True),
    ('openai', 'gpt-6-sol', 'reasoning_effort', 'none', False),
    ('gemini', LITE, 'reasoning_effort', 'minimal', True),
    ('gemini', 'gemini-4-carbon', 'reasoning_effort', 'low', True),
    ('gemini', 'gemini-2.5-flash-lite', 'reasoning_effort', 'none', False),
    ('groq', 'openai/gpt-oss-120b', 'reasoning_effort', 'low', True),
    ('openrouter', f'google/{LITE}', 'reasoning', {'effort': 'minimal'}, True),
    ('openrouter', 'openai/gpt-6.2-sol', 'reasoning', {'effort': 'low'}, True),
    ('deepseek', 'deepseek-flash', 'thinking', {'type': 'disabled'}, False),
):
    pick = (provider, 'k', model, 'https://x.test/v1/chat/completions')
    for label, call in (
        ('next message', lambda pick=pick: next_prompt._ask_api(pick, 'x')),
        ('dictation', lambda pick=pick: transcript_fix._ask_quick_api(pick, 'x', 'xin chào')),
    ):
        run(call)
        body = sent[0][1]
        room = body.get('max_tokens') or body.get('max_completion_tokens')
        fits = body.get(field) == value and (room > 1000) == roomy
        if provider == 'openai':
            fits = fits and not {'temperature', 'max_tokens'} & set(body)
        check(f'{label} on {provider} {model}', fits, body)
check('a model that does not think: the body is unchanged',
      openai_models.fit_short_request('openai', {'model': 'gpt-4o', **SHORT}) == {'model': 'gpt-4o', **SHORT})

# ---- 5. The name under the answer when the card says "default" ----
for provider, stream, loop in (
    ('gemini', engine.gemini_stream, engine.gemini_chat_with_mcp),
    ('groq', engine.groq_stream, engine.groq_chat_with_mcp),
    ('deepseek', engine.deepseek_stream, engine.deepseek_chat_with_mcp),
    ('openai', engine.openai_stream, engine.openai_chat_with_mcp),
):
    name = engine.DEFAULT_MODELS[provider]
    for label, call in (
        ('without tools', lambda s=stream: s('k', '', MESSAGES, 'off')),
        ('with tools', lambda s=loop: s('k', '', MESSAGES, 'off', [TOOL], {})),
    ):
        events = run(call)
        check(f'{provider} {label} names {name}', {'type': 'meta', 'model': name} in events, events)
    check(f'model_in_use({provider})', engine.model_in_use(provider) == name)

if failed:
    print('FAILED: ' + ', '.join(failed))
    sys.exit(1)
print('All passed')
