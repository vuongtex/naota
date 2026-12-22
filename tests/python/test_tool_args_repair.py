"""Malformed tool-call arguments from API models are repaired, or refused back to the model, never run empty.

    python tests/run.py tool_args_repair     (no network: a fake server runs on localhost)

Before 1.113.0 the API tool loops (Chat Completions and Responses) ran a tool with NO arguments whenever
the model's arguments string was not valid JSON, and kept the broken string in the history.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import random
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-tar-')

import engine  # noqa: E402
from tool_args_repair import parse_tool_arguments, wire_arguments  # noqa: E402

fails = []


def check(name, ok, extra=None):
    print(('ok   ' if ok else 'FAIL ') + name + ('' if ok or extra is None else f'  [{extra}]'))
    if not ok:
        fails.append(name)


# ─────────── 1. The parser on its own ───────────
check('valid JSON passes through', parse_tool_arguments('{"a": 1}') == ({'a': 1}, None))
check('a dict passes through', parse_tool_arguments({'a': 1}) == ({'a': 1}, None))
check(
    "empty, None and 'None' mean no arguments",
    all(parse_tool_arguments(x) == ({}, None) for x in ('', '  ', None, 'None')),
)
check(
    'a dropped comma between members is repaired',
    parse_tool_arguments('{"to": "Lan" "text": "Hello: 9h"}')
    == ({'to': 'Lan', 'text': 'Hello: 9h'}, None),
)
check(
    'several dropped commas are repaired',
    parse_tool_arguments('{"a": 1 "b": 2 "c": [1 2 3]}')
    == ({'a': 1, 'b': 2, 'c': [1, 2, 3]}, None),
)
check(
    'a trailing comma is repaired',
    parse_tool_arguments('{"a": 1, "b": [1, 2,],}') == ({'a': 1, 'b': [1, 2]}, None),
)
check(
    'a raw newline inside a string is accepted',
    parse_tool_arguments('{"text": "line one\nline two"}')
    == ({'text': 'line one\nline two'}, None),
)
args, err = parse_tool_arguments('{"path": "notes.md", "content": "half of the te')
check(
    'truncated arguments are refused, not closed and run',
    args is None and err and 'NOT run' in err,
    err,
)
check('the refusal echoes what was received', '"path": "notes.md"' in (err or ''))
args, err = parse_tool_arguments('[1, 2]')
check(
    'a JSON array is refused as not an object', args is None and 'not a JSON object' in (err or '')
)
args, err = parse_tool_arguments('{"key": "sk-abcdefghijklmnopqrstuvwxyz0123456789" oops')
check(
    'a secret in the echo is masked',
    args is None and 'sk-abcdefghijklmnopqrstuvwxyz0123456789' not in err,
    err,
)
args, err = parse_tool_arguments('{"x": "' + 'a' * 5000)
check('the echo is bounded', args is None and len(err) < 700, len(err or ''))
check('history gets valid JSON for a refused call', wire_arguments('{"a": ', None) == '{}')
check(
    'history gets the repaired object for a repaired call',
    wire_arguments('{"t": "Chào" "n": 1}', {'t': 'Chào', 'n': 1}) == '{"t": "Chào", "n": 1}',
)
check(
    'a valid arguments string is kept byte for byte (prompt cache)',
    wire_arguments('{ "a" :1 }', {'a': 1}) == '{ "a" :1 }',
)



# ─────────── 1b. Every rule of the parser, table by table ───────────
def parsed(text):
    return parse_tool_arguments(text)[0]


same = {'a': 1}
check('a dict comes back as the same object', parse_tool_arguments(same)[0] is same)
deep = '{"a":' * 200 + '1' + '}' * 200
for text, want in [
    (' \n{"a": 1}\t', {'a': 1}),
    (' None ', {}),
    ('{"t": "tab\there \x01"}', {'t': 'tab\there \x01'}),
    ('{"a":1,"a":2}', {'a': 2}),
    ('{"a":{"b":1}"c":2}', {'a': {'b': 1}, 'c': 2}),
    ('{"a":["x" "y"]}', {'a': ['x', 'y']}),
    ('{"a":[true false]}', {'a': [True, False]}),
    ('{"a":[1 -2]}', {'a': [1, -2]}),
    ('{"a":[[1] [2] {} {"b":null}]}', {'a': [[1], [2], {}, {'b': None}]}),
    ('{"a":1 , }', {'a': 1}),
    ('{"a":"x" "b":"y,}"}', {'a': 'x', 'b': 'y,}'}),
    ('{"a":"x,}","b":1,}', {'a': 'x,}', 'b': 1}),
    ('{"a":"[1 2] \\"q\\" \\u00e0","b":1,}', {'a': '[1 2] "q" à', 'b': 1}),
    ('{"a":1"b":2}', {'a': 1, 'b': 2}),
    ('{"to":"Lan" "sub":{"to":"Huy"}}', {'to': 'Lan', 'sub': {'to': 'Huy'}}),
    ('{"a":[{"b":1} {"b":2}] "b":{"a":3}}', {'a': [{'b': 1}, {'b': 2}], 'b': {'a': 3}}),
    (deep, json.loads(deep)),
]:
    check(f'accepted: {text[:40]!r}', parse_tool_arguments(text) == (want, None), parsed(text))

for text in [
    '{"a":1',
    '{"a":1,"b":',
    '{"a":[1,2}',
    '{"a":[1,]]}',
    '{"a" 1}',
    '{"a":[1,,2]}',
    '{"a":1,,"b":2}',
    '{,"a":1}',
    '{"a":1 2}',
    '{"a":12 34}',
    '{"a":01}',
    '{"a":1.5.2}',
    '{"a":truefalse}',
    '{"a":True}',
    '{"a":None}',
    "{'a':1}",
    '{a:1}',
    '{"a":1 /* one */}',
    '```json\n{"a":1}\n```',
    '\ufeff{"a":1}',
    'Here: {"a":1}',
    '{"a":1} done',
    '{"a":1}{"b":2}',
    '{"a":1} {"b":2}',
    '{"a":"he said "hi" ok"}',
    r'{"a":"C:\path"}',
    r'{"a":"\u12"}',
    '{ , }',
    '{"a":[,]}',
    '{"a":[1-2]}',
    '{"a":["x""y"]}',
    '{"to":"Lan" "to":"Huy"}',
    '{"to":"Lan" "t\\u006f":"Huy"}',
    '{"a":{"b":1 "b":2}}',
    '{"a":1 "c":[{"b":1,"b":2}]}',
    '{"a":NaN}',
    '{"a":Infinity}',
    '{"a":-Infinity}',
    '{"a":1e999}',
    '{"a":1 "b":-1e999}',
    '{"a":' + '[' * 100_000 + ']' * 100_000 + '}',
    '{"a":' + '9' * 5000 + '}',
]:
    args, err = parse_tool_arguments(text)
    check(
        f'refused as malformed: {text[:40]!r}',
        args is None
        and err.startswith('ERROR:')
        and 'NOT run' in err
        and 'cut off or malformed' in err
        and len(err) < 700,
        (args, err),
    )

for value in ['[1, 2]', '5', '"x"', 'null', '"{\\"a\\": 1}"', 5, 0, False, [], b'{"a":1}', 1.5]:
    args, err = parse_tool_arguments(value)
    check(
        f'refused as not an object: {value!r}',
        args is None and 'NOT run' in err and 'not a JSON object' in err,
        err,
    )

# ─────────── 1c. No piece of a secret in the refusal ───────────
PW = 'hunter2' + '-SieuMat'
KEY = 'sk-' + 'q7Rz2Lm9Xv' + '4TbW8nKc3H' + 'y6Pd1Js5Gf' + '0uEa9Vt7Qo'


def refusal(value):
    args, err = parse_tool_arguments(value)
    return err if args is None else 'NOT REFUSED ' + PW + KEY


for name, text in [
    ('an open password', '{"password": "' + PW),
    ('an open password that ends in dots', '{"password": "' + PW + '...'),
    ('single quotes', "{'password': '" + PW),
    ('escaped quotes', '{\\"password\\": \\"' + PW),
    ('a missing colon', '{"password" "' + PW + '" oops'),
    ('a password in a list', '{"password": ["' + PW + '"] oops'),
    ('a password in a nested object', '{"password": {"x": [1, "' + PW + '"]}, "b": 1} oops'),
    ('a password under a two-word name', '{"db_password" ["' + PW + '"] oops'),
    ('a token in a list', '{"access_token": ["' + PW + '"]} oops'),
    ('an escaped field name', '{"passw\\u006frd": "' + PW + '"} oops'),
    ('the field name given as a value', '{"name": "password", "value": "' + PW + '"} oops'),
    ('an open link with a login', '{"url": "postgres://shop:' + PW),
    ('JSON inside a string', '{"body": "{\\"password\\": \\"' + PW + '\\"}"} oops'),
    ('a list of texts', '["' + PW + '"]'),
    ('an open field name', '{"' + PW),
    ('a Python list', [{'password': PW}]),
    ('text after an apostrophe', '{note: don\'t, "password": "it\'s ' + PW),
]:
    check(f'hidden: {name}', 'hunter2' not in refusal(text), refusal(text))
check('hidden: the first piece of a password', PW[:5] not in refusal('{"password": "' + PW[:5]))
check('hidden: a complete key', KEY not in refusal('{"key": "' + KEY + '" oops'))
check(
    'hidden: a complete key under an ordinary name',
    KEY not in refusal('{"text": "' + KEY + '" oops'),
)
check('hidden: the first piece of a key', KEY[:9] not in refusal('{"key": "' + KEY[:9]))
err = refusal('{"password": "' + PW + '", "city": "Hue", "n": [1, 2] oops')
check('what follows a hidden value is still shown', '"city": "Hue", "n": [1, 2]' in err, err)


def leaks(pad):
    err = refusal('{"note": "' + 'a' * pad + '", "password": "' + PW + '-2026" oops')
    secret = PW + '-2026'
    return len(err) >= 700 or any(secret[i : i + 4] in err for i in range(len(secret) - 3))


check('no piece of a secret at the end of the extract', not any(map(leaks, range(330, 421))))
edge = 16 * 1024
bad = [n for n in range(edge - 70, edge + 10) if leaks(n)]
check('no piece of a secret where the redactor stops reading', not bad, bad[:3])


def leaks_key(pad):
    err = refusal('{"note": "' + 'a' * pad + '", "text": "' + KEY + '" oops')
    return KEY[:12] in err


check('no long piece of a key at the extract limit', not any(map(leaks_key, range(300, 421))))
err = refusal('{"x": "' + 'a' * 5000 + '", "y')
check('a shortened extract says so', '...' in err and len(err) < 700, err)
check('an extract that stops early says so', '...' in refusal('{"a": "b'))

# ─────────── 1d. The history text ───────────
for name, raw, args, want in [
    ('whitespace around stays', ' {"a":1}\n', {'a': 1}, ' {"a":1}\n'),
    ('a repeated key stays', '{"a":1,"a":2}', {'a': 2}, '{"a":1,"a":2}'),
    ('a raw newline is escaped', '{"t":"a\nb"}', {'t': 'a\nb'}, '{"t": "a\\nb"}'),
    ('no arguments', '', {}, '{}'),
    ('None', None, {}, '{}'),
    ("the text 'None'", 'None', {}, '{}'),
    ('a dict', {'a': 'à'}, {'a': 'à'}, '{"a": "à"}'),
    ('a refused list', '[1]', None, '{}'),
    ('a refused null', 'null', None, '{}'),
    ('a refused secret', '["' + PW + '"]', None, '{}'),
    ('a number JSON does not have', {'a': float('nan')}, {'a': float('nan')}, '{}'),
    ('a type JSON does not have', {'a': {1}}, {'a': {1}}, '{}'),
    ('half a surrogate pair', '{"a":"\ud83d"}', {'a': '\ud83d'}, '{"a": "\\ud83d"}'),
]:
    got = wire_arguments(raw, args)
    check(f'history: {name}', got == want and isinstance(json.loads(got.encode()), dict), got)

# ─────────── 1e. Random objects: repaired to the original, never when cut ───────────
rng = random.Random(20261222)
PIECES = ['Chào', ' ', ',', ',}', ',]', '" "', '\\', '{', '[', '\n', '😀', ':', "'", '//', '1 2']


def random_text():
    return ''.join(rng.choice(PIECES) for _ in range(rng.randrange(5)))


def random_value(depth=0):
    kind = rng.randrange(4 if depth > 3 else 6)
    if kind == 0:
        return random_text()
    if kind == 1:
        return rng.choice([True, False, None])
    if kind == 2:
        return rng.randrange(-1000, 1000)
    if kind == 3:
        return rng.random() * 10.0 ** rng.randrange(-20, 20)
    if kind == 4:
        return [random_value(depth + 1) for _ in range(rng.randrange(4))]
    return random_object(depth + 1)


def random_object(depth=0):
    return {f'{i}{random_text()}': random_value(depth) for i in range(rng.randrange(4))}


def damaged(value):
    """Serialise with commas missing at random, and some too many before a closing bracket."""
    if not isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=rng.random() < 0.5)
    if isinstance(value, dict):
        items = [json.dumps(k) + rng.choice([':', ' : ']) + damaged(v) for k, v in value.items()]
    else:
        items = [damaged(v) for v in value]
    body = ''.join(item + rng.choice([',', ', ', ' ', '\n']) for item in items[:-1])
    body += ''.join(items[-1:]) + (rng.choice(['', ',', ' , ']) if items else '')
    return '{' + body + '}' if isinstance(value, dict) else '[' + body + ']'


wrong_valid = wrong_repair = wrong_wire = wrong_cut = 0
for _ in range(1500):
    obj = random_object()
    valid = json.dumps(obj, ensure_ascii=rng.random() < 0.5, indent=rng.choice([None, 1]))
    broken = damaged(obj)
    wrong_valid += parse_tool_arguments(valid) != (json.loads(valid), None)
    wrong_repair += parse_tool_arguments(broken) != (obj, None)
    wrong_wire += json.loads(wire_arguments(broken, obj)) != obj
    wrong_cut += parse_tool_arguments(valid[: rng.randrange(1, len(valid))])[0] is not None
check('random valid JSON reads as json.loads reads it', wrong_valid == 0, wrong_valid)
check('random damaged commas give the original object', wrong_repair == 0, wrong_repair)
check('random history text holds the same object', wrong_wire == 0, wrong_wire)
check('random cut text is always refused', wrong_cut == 0, wrong_cut)
sample = '{"a": [1, {"b": "x, y"}], "c": null}'
check(
    'a text cut at any position is refused',
    all(parse_tool_arguments(sample[:i])[0] is None for i in range(1, len(sample))),
)

# ─────────── 1f. Hostile text costs linear time ───────────
HOSTILE = {
    'open brackets': lambda n: '[' * n,
    'commas': lambda n: ',' * n,
    'spaces, then rubbish': lambda n: '{"a":1' + ' ' * n + 'x',
    'keys without an end': lambda n: '"a":"' * (n // 5),
    'an object full of keys': lambda n: '{' + '"a":"' * (n // 5),
    'missing commas': lambda n: '{"a":[' + '1 ' * (n // 2) + ']}',
    'missing commas, not closed': lambda n: '{"a":[' + '1 ' * (n // 2),
    'link starts in an open string': lambda n: '{"a":"' + 'redis://a:' * (n // 10),
    'link starts in a closed string': lambda n: '{"a":"' + 'redis://a:' * (n // 10) + '" x',
    'commas at the end': lambda n: '{"a":1' + ', ' * (n // 2) + '}',
    'backslashes in an open string': lambda n: '{"a":"' + '\\' * n,
    'line breaks in an open string': lambda n: '{"a":"' + '\n' * n,
    'different keys': lambda n: '{' + ' '.join(f'"{i}":1' for i in range(n // 9)) + '}',
    'nested lists': lambda n: '{"a":' + '[' * (n // 2) + ']' * (n // 2) + ' x',
}
# Processor time, not clock time: the tests often run while the computer is busy.
for size, limit in ((200_000, 1.0), (1_000_000, 5.0)):
    for name, make in HOSTILE.items():
        text = make(size)
        started = time.process_time()
        args, err = parse_tool_arguments(text)
        wire_arguments(text, args)
        spent = time.process_time() - started
        check(f'{size // 1000} KB of {name} in time', spent < limit, f'{spent:.2f} s')
check(
    'any number of missing commas is repaired',
    parsed('{"a":[' + '1 ' * 50_000 + ']}') == {'a': [1] * 50_000},
)


# ─────────── 2. The real tool loops, against a fake server ───────────
SEEN = []
PLAN = []


def sse(h, events):
    h.send_response(200)
    h.send_header('Content-Type', 'text/event-stream')
    h.end_headers()
    for ev in events:
        h.wfile.write(b'data: ' + json.dumps(ev, ensure_ascii=False).encode() + b'\n\n')
    h.wfile.write(b'data: [DONE]\n\n')


class _Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        SEEN.append(body)
        PLAN.pop(0)(self, body)


_srv = ThreadingHTTPServer(('127.0.0.1', 0), _Fake)
threading.Thread(target=_srv.serve_forever, daemon=True).start()
engine.OPENAI_URL = f'http://127.0.0.1:{_srv.server_address[1]}/v1/chat/completions'

TOOLS = [
    {
        'fn': 'send_note',
        'server': 'naota',
        'name': 'send_note',
        'description': 'send a note',
        'schema': {
            'type': 'object',
            'properties': {'to': {'type': 'string'}, 'text': {'type': 'string'}},
        },
    }
]
CALLS = []


async def _call(args):
    CALLS.append(args)
    return 'sent'


ROUTE = {'send_note': {'call': _call}}
ASK = [{'role': 'user', 'content': 'send Lan a note'}]


def cc(*chunks):
    return [{'id': 'c1', 'choices': [{'index': 0, 'delta': d}]} for d in chunks]


def tool_chunk(call_id, arguments):
    return {
        'tool_calls': [
            {
                'index': 0,
                'id': call_id,
                'type': 'function',
                'function': {'name': 'send_note', 'arguments': arguments},
            }
        ]
    }


async def collect(gen):
    return [ev async for ev in gen]


async def run():
    PLAN[:] = [
        lambda h, b: sse(h, cc(tool_chunk('t1', '{"to": "Lan" "text": "Hi"}'))),
        lambda h, b: sse(h, cc({'content': 'Done.'})),
    ]
    SEEN.clear()
    CALLS.clear()
    await collect(engine.openai_chat_with_mcp('k', 'm', ASK, 'off', TOOLS, ROUTE))
    check(
        'Chat Completions: a dropped comma is repaired and the tool runs with the real arguments',
        CALLS == [{'to': 'Lan', 'text': 'Hi'}],
        CALLS,
    )
    asst = [m for m in SEEN[1]['messages'] if m.get('role') == 'assistant'][-1]
    check(
        'Chat Completions: the next request carries valid JSON arguments',
        json.loads(asst['tool_calls'][0]['function']['arguments']) == {'to': 'Lan', 'text': 'Hi'},
        asst,
    )

    PLAN[:] = [
        lambda h, b: sse(h, cc(tool_chunk('t2', '{"to": "Lan", "text": "Meeting at'))),
        lambda h, b: sse(h, cc({'content': 'Sorry.'})),
    ]
    SEEN.clear()
    CALLS.clear()
    evs = await collect(engine.openai_chat_with_mcp('k', 'm', ASK, 'off', TOOLS, ROUTE))
    check('Chat Completions: truncated arguments never run the tool', CALLS == [], CALLS)
    check(
        'Chat Completions: no tool_call event for a refused call',
        not [e for e in evs if e['type'] == 'tool_call'],
    )
    tool_msgs = [m for m in SEEN[1]['messages'] if m.get('role') == 'tool']
    check(
        'Chat Completions: the model is told the call was not run',
        len(tool_msgs) == 1
        and tool_msgs[0]['tool_call_id'] == 't2'
        and 'NOT run' in tool_msgs[0]['content'],
        tool_msgs,
    )
    asst = [m for m in SEEN[1]['messages'] if m.get('role') == 'assistant'][-1]
    check(
        'Chat Completions: the refused call is sent back as {} so the request stays valid',
        asst['tool_calls'][0]['function']['arguments'] == '{}',
        asst,
    )


asyncio.run(run())

# ─────────── 3. The Responses loop uses the same parser ───────────
src = (ROOT / 'server' / 'engine.py').read_text(encoding='utf-8')
check(
    'no tool loop falls back to running a tool with {} on a JSON error',
    'except json.JSONDecodeError:\n                    args = {}' not in src
    and 'except json.JSONDecodeError:\n                        args = {}' not in src,
)
check(
    'the Responses loop parses through tool_args_repair',
    "tool_args_repair.parse_tool_arguments(call.get('arguments'))" in src,
)

_srv.shutdown()
if fails:
    raise SystemExit(f'\nFAIL - test_tool_args_repair: {len(fails)} failures')
print('\nOK - test_tool_args_repair: all pass')
