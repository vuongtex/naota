"""Streamed answers arrive whole: no byte cut, line separator or tool round loses or leaks text.

Run with: python tests/run.py stream_text_intact     (no network, real httpx replies)

Covered:
  1. `wire_lines`: the reply may be cut after any byte (inside a letter, inside CRLF) and only CR,
     LF and CRLF end a line, so U+2028, U+2029 and U+0085 inside a JSON string survive;
  2. a tool-loop round of a model that thinks inline: neither the previews nor the final text show
     the <think> block, streamed or not, and both agree;
  3. a turn that is only inline thinking ends as "thought without answering", not as an answer.
"""

from _paths import SERVER  # noqa: E402,F401
import asyncio
import json
import os
import random
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-stream-intact-'))

import httpx  # noqa: E402

import engine  # noqa: E402
from wire_lines import wire_lines  # noqa: E402

failures = []


def check(name, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + name + ('' if passed else f'  {detail!r}'))
    if not passed:
        failures.append(name)


def reply_in(pieces):
    async def body():
        for piece in pieces:
            yield piece

    return httpx.Response(200, headers={'content-type': 'text/event-stream'}, content=body())


async def lines_of(pieces):
    return [line async for line in wire_lines(reply_in(pieces))]


async def check_lines():
    raw = 'data: một\r\n\r\ndata: a\u2028b\u2029c\x85d\x0b\x0c\x1c😀\rdata: x\n\n\ncuối'.encode()
    want = ['data: một', '', 'data: a\u2028b\u2029c\x85d\x0b\x0c\x1c😀', 'data: x', '', '', 'cuối']
    check('whole reply', await lines_of([raw]) == want, await lines_of([raw]))
    check('one byte at a time', await lines_of([bytes([b]) for b in raw]) == want)
    bad = [n for n in range(len(raw) + 1) if await lines_of([raw[:n], raw[n:]]) != want]
    check('cut at any byte', not bad, bad)
    rng = random.Random(11)
    wrong = 0
    for _ in range(1500):
        text = ''.join(rng.choice('ab\r\n\r\nđ\u2028😀') for _ in range(rng.randrange(40)))
        parts = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
        expected = parts[:-1] if not parts[-1] else parts
        data, pieces = text.encode(), []
        while data:
            size = rng.randint(1, 5)
            pieces.append(data[:size])
            data = data[size:]
        wrong += await lines_of(pieces) != expected
    check('1500 random replies and cuts', wrong == 0, wrong)


RealClient = httpx.AsyncClient


def serve(respond):
    engine.httpx.AsyncClient = lambda **options: RealClient(
        **{**options, 'transport': httpx.MockTransport(respond), 'trust_env': False}
    )


def stream_body(texts):
    events = [{'choices': [{'delta': {'content': text}}]} for text in texts]
    rows = [json.dumps(event, ensure_ascii=False) for event in events] + ['[DONE]']
    return ''.join(f'data: {row}\n\n' for row in rows).encode()


async def tool_turn(texts, streamed=True):
    def respond(_request):
        if streamed:
            return httpx.Response(
                200, headers={'content-type': 'text/event-stream'}, content=stream_body(texts)
            )
        message = {'role': 'assistant', 'content': ''.join(texts)}
        return httpx.Response(200, json={'choices': [{'message': message}]})

    serve(respond)
    question = [{'role': 'user', 'content': 'hi'}]
    turn = engine._cc_tool_loop('https://x.test/y', {}, 'qwen/q', question, [], {}, {}, 'OpenRouter')
    events = [event async for event in turn]
    preview = ''.join(e['content'] for e in events if e['type'] == 'delta')
    final = [e for e in events if e['type'] == 'text']
    errors = [e['content'] for e in events if e['type'] == 'error']
    return preview, final, errors


async def check_tool_turns():
    whole = '<think>bí mật</think>chào anh\u2028dòng <b> hai'
    want = 'chào anh\u2028dòng <b> hai'
    for name, texts in (('one piece', [whole]), ('letter by letter', list(whole))):
        preview, final, errors = await tool_turn(texts)
        got = [(e['content'], e.get('streamed')) for e in final]
        check(f'streamed round, {name}', preview == want and got == [(want, True)], (preview, got, errors))
        _, final, errors = await tool_turn(texts, streamed=False)
        check(f'plain JSON round, {name}', [e['content'] for e in final] == [want], (final, errors))
    preview, final, _ = await tool_turn(['a ', '<thi'])
    check('a held tail is previewed too', preview == 'a <thi' and final[0].get('streamed') is True, final)
    expected = engine._thought_without_answer('OpenRouter')['content']
    for streamed in (True, False):
        preview, final, errors = await tool_turn(['<think>', 'chỉ nghĩ'], streamed)
        check(
            f'only thinking is not an answer (streamed={streamed})',
            not preview and not final and errors == [expected],
            (preview, final, errors),
        )


async def check_plain_stream():
    serve(lambda _r: httpx.Response(200, content=stream_body(['<thi', 'nk>x</think>đáp ', 'án\x85'])))
    stream = engine._openai_compat_stream(
        'https://x.test/y', 'Groq', 'k', 'qwen', [{'role': 'user', 'content': 'hi'}], 'off', False
    )
    text = ''.join([e['content'] async for e in stream if e['type'] == 'text'])
    check('a chat without tools hides inline thinking', text == 'đáp án\x85', text)


async def main():
    await check_lines()
    await check_tool_turns()
    await check_plain_stream()


asyncio.run(main())
print('\nall ok' if not failures else f'\n{len(failures)} FAIL')
raise SystemExit(1 if failures else 0)
