"""One badly described tool must not cost the whole answer, and a busy provider must not freeze it.

1. On Gemini, gaps in a tool's description are filled before it is sent; sound ones are untouched.
2. When a provider still answers 400 about a tool, that tool is simplified and the round sent again.
3. A provider that holds every request until the timeout is not asked three times in a row.

No network: a fake transport answers."""

import asyncio, json, os, sys, tempfile  # noqa: E401
from pathlib import Path
from unittest.mock import patch

sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-schema-')
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'server'))

import httpx  # noqa: E402

import engine  # noqa: E402
import tool_schema  # noqa: E402

failed = []


def check(label, passed, detail=''):
    print(f'{"ok   " if passed else "FAIL "}{label}' + ('' if passed else f'  [{detail}]'))
    if not passed:
        failed.append(label)


SOUND = {
    'type': 'object',
    'properties': {
        'ids': {'type': 'array', 'items': {'type': 'integer'}},
        'type': {'type': ['string', 'null'], 'enum': ['a', 'b']},
        'when': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
    },
    'required': ['ids'],
    'additionalProperties': False,
}
check('a sound description is the same object', tool_schema.complete(SOUND) is SOUND)
BROKEN = {
    'properties': {
        'ids': {'type': 'array'},
        'note': {'description': 'x'},
        'rows': {'type': 'array', 'items': {'type': 'object', 'required': ['a']}},
        'size': {'type': 'string', 'enum': ['', 'S']},
        'odd': {'type': 'file'},
    },
    'required': ['ids', 'gone'],
}
before = json.dumps(BROKEN)
fixed = tool_schema.complete(BROKEN)
fields = fixed['properties']
check('a list says what it holds', fields['ids']['items'] == {'type': 'string'}, fields)
check('a field has a type', fields['note']['type'] == 'string', fields)
check('required fields all exist', fixed['required'] == ['ids'] and 'required' not in fields['rows']['items'], fixed)
check('no empty choice', fields['size']['enum'] == ['S'], fields)
check('an unknown type is replaced', fields['odd'] == {'type': 'string'}, fields)
check('the outside is an object', fixed['type'] == 'object')
check('the original is not changed', json.dumps(BROKEN) == before)
for nothing in (None, {}, 'x'):
    check(f'{nothing!r} is an empty object', tool_schema.complete(nothing) == tool_schema.EMPTY)

SPECS = [
    {'type': 'function', 'function': {'name': name, 'parameters': SOUND}} for name in ('get', 'get_all')
]
GEMINI_SAYS = '* GenerateContentRequest.tools[0].function_declarations[1].parameters.properties[x].items: missing field.'
for status, text, expected in (
    (400, GEMINI_SAYS, {1}),
    (400, "Invalid schema for function 'get_all': array schema missing items", {1}),
    (400, 'function_declaration is invalid', {0, 1}),
    (400, 'max_tokens is too large', set()),
    (400, 'please get a new key', set()),
    (500, GEMINI_SAYS, set()),
):
    got = tool_schema.refused_tools(status, text, SPECS)
    check(f'{status} {text[:40]} -> {sorted(expected)}', got == expected, got)

REAL_CLIENT = httpx.AsyncClient
sent = []
TOOLS = [{'fn': 'good', 'schema': SOUND}, {'fn': 'bad', 'schema': BROKEN}]


def turn(loop, model, reply):
    sent.clear()

    def network(request):
        sent.append(json.loads(request.content))
        return reply(request)

    async def drain():
        messages = [{'role': 'user', 'content': 'hi'}]
        return [e async for e in loop('k', model, messages, 'off', TOOLS, {})]

    client = lambda *_a, **k: REAL_CLIENT(transport=k.get('transport') or httpx.MockTransport(network))  # noqa: E731
    with patch.object(httpx, 'AsyncClient', client):
        return asyncio.run(drain())


def answer(_request):
    chunk = {'choices': [{'delta': {'content': 'xin chào'}, 'finish_reason': 'stop'}]}
    return httpx.Response(200, headers={'content-type': 'text/event-stream'}, text=f'data: {json.dumps(chunk)}\n\n')


def parameters(position):
    return sent[position]['tools'][1]['function']['parameters']


turn(engine.gemini_chat_with_mcp, '', answer)
check('Gemini is sent the completed description', parameters(0) == fixed, parameters(0))
check('and the sound one as it was', sent[0]['tools'][0]['function']['parameters'] == SOUND)
turn(engine.openrouter_chat_with_mcp, 'google/gemini-3.5-flash-lite', answer)
check('so is Gemini on OpenRouter', parameters(0) == fixed)
turn(engine.groq_chat_with_mcp, '', answer)
check('other providers get the description as written', parameters(0) == BROKEN)


def picky(request):
    tool = json.loads(request.content)['tools'][1]['function']
    if tool['parameters'] != tool_schema.EMPTY:
        return httpx.Response(400, json=[{'error': {'message': GEMINI_SAYS, 'code': 400}}])
    return answer(request)


events = turn(engine.gemini_chat_with_mcp, '', picky)
check('a refused tool is simplified and the answer arrives', events[-1].get('content') == 'xin chào', events)
check('only that tool changes', sent[1]['tools'][0]['function']['parameters'] == SOUND and len(sent) == 2, len(sent))
events = turn(engine.gemini_chat_with_mcp, '', lambda _r: httpx.Response(400, text=GEMINI_SAYS))
check('it is tried once only', len(sent) == 2 and events[-1]['type'] == 'error', len(sent))

# ---- 3. No nine minutes of silence ----
clock = [0.0]


def slow_stream(cost, tries):
    async def stream():
        tries.append(1)
        clock[0] += cost
        yield {'type': 'error', 'content': 'X: ReadTimeout', 'tam_thoi': True, 'ma': 503}

    return stream


async def no_sleep(seconds):
    clock[0] += seconds


for cost, expected in ((180, 1), (1, 3)):
    tries = []

    async def drain():
        wrapped = engine.thu_lai_khi_tam_thoi(slow_stream(cost, tries))
        return [e async for e in wrapped]

    with patch.object(engine.time, 'monotonic', lambda: clock[0]), patch.object(engine.asyncio, 'sleep', no_sleep):
        events = asyncio.run(drain())
    check(f'{cost} s per try: asked {expected} time(s)', len(tries) == expected, len(tries))
    check('and the reason is told', events[-1]['type'] == 'error' and 'tam_thoi' not in events[-1], events)

if failed:
    print('FAILED: ' + ', '.join(failed))
    sys.exit(1)
print('All passed')
