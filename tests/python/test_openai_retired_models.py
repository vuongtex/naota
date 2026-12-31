"""OpenAI switches off the GPT-4 family on 2027-01-14: the new default, the switch on that day,
other models left alone, and the fields really sent. No network: httpx is replaced.

    python tests/run.py openai_retired_models
"""

from _paths import SERVER  # noqa: E402,F401

import asyncio
import json
import os
import sys
import tempfile
from datetime import date
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-openai-retired-'))

import httpx  # noqa: E402

import config  # noqa: E402
import engine  # noqa: E402
import next_prompt  # noqa: E402
import openai_models  # noqa: E402
import provider_cards  # noqa: E402
import transcript_fix  # noqa: E402
import voice_brain  # noqa: E402

failed = []
LUNA, OR_LUNA = 'gpt-6-luna', 'openai/gpt-6-luna'
BEFORE, SHUTDOWN = date(2027, 1, 13), date(2027, 1, 14)
MESSAGES = [{'role': 'user', 'content': 'hello'}]
TOOL = {
    'name': 'look_up',
    'fn': 'look_up',
    'description': 'x',
    'parameters': {'type': 'object', 'properties': {}},
    'inputSchema': {'type': 'object', 'properties': {}},
}
SPEC = {'type': 'function', 'function': {'name': 'look_up', 'parameters': TOOL['parameters']}}


def check(label, passed, detail=''):
    print(f'{"ok   " if passed else "FAIL "}{label}' + ('' if passed else f'  [{detail}]'))
    if not passed:
        failed.append(label)


def on(day):
    return patch.object(openai_models, '_today', lambda: day)


sent = []


def answer(request):
    body = json.loads(request.content)
    sent.append(body)
    if body.get('stream'):
        chunk = {'choices': [{'delta': {'content': 'hi'}, 'finish_reason': 'stop'}]}
        return httpx.Response(200, text=f'data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n')
    message = {'role': 'assistant', 'content': 'hi'}
    return httpx.Response(200, json={'choices': [{'message': message, 'finish_reason': 'stop'}]})


REAL_CLIENT = httpx.AsyncClient


def offline_client(*_args, **kwargs):
    # A transport of the engine's own (openai_responses) still sits in front of the fake network.
    return REAL_CLIENT(transport=kwargs.get('transport') or httpx.MockTransport(answer))


def request_of(call):
    """(first body sent, events) of an engine stream or a plain coroutine."""

    async def drain():
        started = call()
        if hasattr(started, '__aiter__'):
            return [event async for event in started]
        return await started

    sent.clear()
    with patch.object(httpx, 'AsyncClient', offline_client):
        events = asyncio.run(drain())
    return sent[0], events


# The new default, in every place that holds one.
model_defaults = config._DEFAULT['model']
CONFIG_OPENAI = model_defaults['catalog']['openai']
check('settings: defaults', (model_defaults['openrouter_model'], CONFIG_OPENAI) == (OR_LUNA, [LUNA]))
cards = {card['id']: card for card in provider_cards.PROVIDER_DEFS}
offered = {name: list(cards[name]['default_models']) for name in ('openai', 'openrouter')}
check('cards offer the new default', offered == {'openai': [LUNA], 'openrouter': [OR_LUNA]}, offered)
check('voice brain default', voice_brain.BRAIN_PROVIDERS['openai']['default_model'] == LUNA)

# The switch: the old id through the 13th, the replacement from the 14th.
GOING = {
    'openai': ('gpt-4o', 'gpt-4o-mini', 'gpt-4.1', 'gpt-4.1-mini', 'gpt-4o-2024-11-20'),
    'openrouter': ('openai/gpt-4o-mini', 'openai/gpt-4.1-mini'),
}
for provider, ids in GOING.items():
    replacement = LUNA if provider == 'openai' else OR_LUNA
    for model in ids:
        with on(BEFORE):
            kept = openai_models.live_model(provider, model)
        with on(SHUTDOWN):
            moved = openai_models.live_model(provider, model)
        check(f'{provider} {model}: switches on the day', (kept, moved) == (model, replacement))
with on(BEFORE):
    check('o3-mini is already gone', openai_models.live_model('openai', 'o3-mini') == LUNA)

# Everything else stays, on any date.
UNTOUCHED = (
    ('openai', 'gpt-6.2-sol'),
    ('openai', 'ft:gpt-4o-mini-2024-07-18:shop::abc'),
    ('openai', 'gpt-4o-mini-tts'),
    ('openrouter', 'openai/gpt-4o'),  # still served by another host there
    ('openrouter', 'openai/gpt-4.1'),
    ('openrouter', 'anthropic/claude-3.5-sonnet'),
    ('openai-compat', 'gpt-4o-mini'),  # the owner's own gateway
    ('groq', ''),
)
with on(date(2028, 1, 1)):
    changed = [pair for pair in UNTOUCHED if openai_models.live_model(*pair) != pair[1]]
check('other models are left alone', not changed, changed)


def openai_tools(model, level):
    return lambda: engine.openai_chat_with_mcp('k', model, MESSAGES, level, [TOOL], {})


def openrouter_tools(model, level):
    return lambda: engine.openrouter_chat_with_mcp('k', model, MESSAGES, level, [TOOL], {})


# What goes out. Chat Completions refuses tools on this model unless reasoning_effort is "none".
# With a thinking level the turn goes to the Responses API (test_thinking_models.py).
body, events = request_of(openai_tools('', 'off'))
check(
    'OpenAI with tools, thinking off: effort none',
    body['model'] == LUNA and body.get('reasoning_effort') == 'none' and body.get('tools'),
    body,
)
check('the turn names the real model', {'type': 'meta', 'model': LUNA} in events, events)
body, _ = request_of(lambda: engine.openai_stream('k', '', MESSAGES, 'off'))
check('OpenAI without tools, off: none', body.get('reasoning_effort') == 'none', body)
body, _ = request_of(lambda: engine.openai_stream('k', LUNA, MESSAGES, 'high'))
check('OpenAI without tools keeps the level', body.get('reasoning_effort') == 'high', body)

body, _ = request_of(openrouter_tools('', 'off'))
check(
    'OpenRouter, off: reasoning none',
    body['model'] == OR_LUNA and body.get('reasoning') == {'effort': 'none'},
    body,
)
body, _ = request_of(openrouter_tools(OR_LUNA, 'high'))
check('OpenRouter with tools keeps the level', body.get('reasoning') == {'effort': 'high'}, body)
body, _ = request_of(lambda: engine.openrouter_stream('k', '', MESSAGES, 'off'))
check(
    'OpenRouter without tools',
    body['model'] == OR_LUNA and body.get('reasoning') == {'effort': 'none'},
    body,
)
body, _ = request_of(
    lambda: engine.single_tool_plan('openai', 'k', '', MESSAGES, 'high', SPEC)
)
check('planner: effort none', (body['model'], body.get('reasoning_effort')) == (LUNA, 'none'), body)

with on(BEFORE):
    body, _ = request_of(openai_tools('gpt-4o-mini', 'high'))
check(
    'before the day the old model is sent as before',
    body['model'] == 'gpt-4o-mini' and 'reasoning_effort' not in body,
    body,
)
with on(SHUTDOWN):
    body, events = request_of(openai_tools('gpt-4o-mini', 'off'))
    plain, plain_events = request_of(lambda: engine.openai_stream('k', 'gpt-4o', MESSAGES))
    routed, _ = request_of(lambda: engine.openrouter_stream('k', 'openai/gpt-4o-mini', MESSAGES))
check(
    'from the day on every path sends the replacement',
    (body['model'], plain['model'], routed['model']) == (LUNA, LUNA, OR_LUNA)
    and body.get('reasoning_effort') == plain.get('reasoning_effort') == 'none',
    (body, plain, routed),
)
check('usage is counted on it', {'type': 'meta', 'model': LUNA} in plain_events, plain_events)

# Short helper calls: `max_tokens` and `temperature` do not fit this model.
settings = {'model': {'openai_api_key': 'k'}}
pick = transcript_fix.pick_quick_api(settings)
check('quick helper uses the default', pick[:3] == ('openai', 'k', LUNA), pick)
for label, call in (
    ('next prompt', lambda: next_prompt._ask_api(pick, 'x')),
    ('word fix', lambda: transcript_fix._ask_model(pick, 'xin chao', [])),
    ('dictation rewrite', lambda: transcript_fix._ask_quick_api(pick, 'x', 'xin chao')),
):
    body, _ = request_of(call)
    check(
        f'{label}: fields the model takes',
        body.get('reasoning_effort') == 'none'
        and body.get('max_completion_tokens', 0) > 0
        and not {'temperature', 'max_tokens'} & set(body),
        body,
    )
old = {'model': 'gpt-4o-mini', 'temperature': 0, 'max_tokens': 9}
check('other bodies are unchanged', openai_models.fit_short_request('openai', old) == old)
check('the saved settings were not rewritten', settings == {'model': {'openai_api_key': 'k'}})

if failed:
    print('FAILED: ' + ', '.join(failed))
    sys.exit(1)
print('All passed')
