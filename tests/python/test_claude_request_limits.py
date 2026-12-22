"""What the Claude requests ask for besides the thinking type: room to answer, and tool choice.

    python tests/python/test_claude_request_limits.py       (no network)

- With thinking off a reply was capped at 4096 tokens, so a long answer stopped midway. Models that
  always think spend that same room on thinking first.
- The newest models refuse a forced tool call (400), read 2026-12-23:
  https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-claude-limits-')

import httpx  # noqa: E402

import engine  # noqa: E402

failures = []
sent = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


CALL = {'type': 'tool_use', 'id': 't1', 'name': 'pick', 'input': {'a': 1}}


def answer(request):
    body = json.loads(request.content)
    sent.append(body)
    if body.get('stream'):
        return httpx.Response(500, text='only the request matters here')
    blocks = [{'type': 'text', 'text': 'done'}] if len(body['tools']) != 1 else [CALL]
    if body.get('tool_choice', {}).get('type') == 'auto':
        blocks = [{'type': 'thinking', 'thinking': '', 'signature': 's'}, *blocks]
    return httpx.Response(
        200, json={'content': blocks, 'stop_reason': 'end_turn', 'model': body['model'], 'usage': {}}
    )


real_client = httpx.AsyncClient


def local_client(*args, **kwargs):
    kwargs['transport'] = httpx.MockTransport(answer)
    return real_client(*args, **kwargs)


httpx.AsyncClient = local_client
TALK = [{'role': 'user', 'content': 'hi'}]


async def drain(stream):
    async for _event in stream:
        pass


def room(model, compat=False):
    sent.clear()
    asyncio.run(drain(engine._anthropic_stream_once('k', model, TALK, 'off', False, compat)))
    return sent[0]['max_tokens']


for model in ('claude-opus-5-5', 'claude-sonnet-4-6', 'claude-haiku-4-5', 'claude-opus-4-5', ''):
    check(f'{model or "default model"}: a long answer fits', room(model) >= 16000, room(model))
engine.anthropic_compat_url = lambda: 'https://gateway.test/v1/messages'
check('an unknown gateway model keeps the old cap', room('glm-4', compat=True) == 4096)


def plan(model):
    sent.clear()
    schema = {'type': 'object', 'properties': {'a': {'type': 'integer'}}}
    made = asyncio.run(
        engine._anthropic_tool_plan(False, 'k', model, TALK, 'pick', 'Pick one', schema)
    )
    return made, sent[0]


NOT_FORCED = (
    'claude-opus-5-5 claude-opus-5-6 claude-sonnet-5-5 claude-sonnet-5-6 claude-fable-5-1 '
    'claude-fable-5-2 claude-mythos-5-1'
).split()
for model in NOT_FORCED:
    made, body = plan(model)
    check(f'{model}: the tool is not forced', body['tool_choice']['type'] == 'auto', body)
    check(f'{model}: the request names the tool', 'pick' in body.get('system', ''), body)
    check(f'{model}: room for thinking', body['max_tokens'] >= 8000, body['max_tokens'])
    check(f'{model}: the call is read', made.get('arguments') == {'a': 1}, made)
for model in ('claude-opus-5', 'claude-sonnet-4-6', 'claude-haiku-5-5', 'claude-fable-5'):
    made, body = plan(model)
    check(f'{model}: still forced', body['tool_choice'].get('name') == 'pick', body)
    check(f'{model}: the call is read', made.get('arguments') == {'a': 1}, made)

print('\n' + (f'{len(failures)} FAILED: {failures}' if failures else 'all passed'))
raise SystemExit(1 if failures else 0)
