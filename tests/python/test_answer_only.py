"""Reasoning tags never reach the answer (server/answer_only.py).

Run with: python tests/run.py answer_only     (no network)
"""

import itertools
import random
import time
import tracemalloc

from _paths import SERVER  # noqa: E402,F401
from answer_only import AnswerOnly  # noqa: E402

UP = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
FOLD = {ord(c): c.lower() for c in UP}
OPEN = ('<think>', '<thinking>')
CLOSE = ('</think>', '</thinking>')


def oracle(s):
    """Literal reading of the definition; returns (V(s), text visible so far)."""
    low = s.translate(FOLD)  # one to one, so positions are preserved
    out, i, inside, seg = [], 0, False, 0
    while i < len(s):
        hit = next((t for t in (CLOSE if inside else OPEN) if low.startswith(t, i)), None)
        if hit:
            inside = not inside
            i += len(hit)
            seg = i
        else:
            if not inside:
                out.append(s[i])
            i += 1
    full = ''.join(out)
    held = 0
    if not inside:
        for n in range(1, min(9, len(s) - seg) + 1):
            if any(len(t) > n and t.startswith(low[-n:]) for t in OPEN):
                held = n
    return full, full[: len(full) - held]


def feed(pieces, eager=None):
    f, got, raw = AnswerOnly(), '', ''
    for p in pieces:
        got += f.push(p)
        raw += p or ''
        if eager is not None:
            if raw not in eager:
                eager[raw] = oracle(raw)[1]
            assert got == eager[raw], (pieces, raw, got)
    got += f.finish()
    assert f.finish() == ''
    return got


def cuts(s):
    for mask in range(1 << max(len(s) - 1, 0)):
        parts, a = [], 0
        for i in range(1, len(s)):
            if mask >> (i - 1) & 1:
                parts.append(s[a:i])
                a = i
        yield parts + [s[a:]]


TABLE = [
    ('a<think>x</think>b', 'ab'),
    ('<think>x</thinking>b', 'b'),
    ('<thinking>x</think>b', 'b'),
    ('<think></think>b', 'b'),
    ('<think>a<think>b</think>c</think>d', 'c</think>d'),
    ('a</think>b', 'a</think>b'),
    ('<think>1</think>a<thinking>2</thinking>b', 'ab'),
    ('a<think>x', 'a'),
    ('a<think>x</thin', 'a'),
    ('a<thi', 'a<thi'),
    ('a <think>x</think>\n\nb', 'a \n\nb'),
    ('d\u00f9ng `<think>` nh\u00e9', 'd\u00f9ng `'),
    ('<<think>x</think>', '<'),
    ('<thi<think>x</think>', '<thi'),
    ('<think>x<</think>b', 'b'),
    ('<think>x</thi</think>b', 'b'),
    ('<think<thinking>x</think>b', '<thinkb'),
    ('<Think>x</tHiNk>b', 'b'),
    ('<THINKING>x</THINKING>b', 'b'),
    ('\u0130<think>x</think>y', '\u0130y'),
    ('<think>\u0130</think>yz', 'yz'),
    ('<think>\u0130\u0130</thin\u212a></think>yz', 'yz'),
    ('', ''),
]
PLAIN = [
    '<think >',
    '< think>',
    '<think a="1">',
    '<think/>',
    '<thinker>',
    '<thinks>',
    '<thought>',
    '<reasoning>',
    '\uff1cthink>',
    '<thin\u212a>',
    '<th\u0131nk>',
    '<th\u0130nk>',
    '<think\u0131ng>',
    '<\uff54hink>',
    '<think\uff1e',
    '</thinking>',
    '\ud83d<thi\udc00',
    '\0<\0think>',
    '<think\u0301>',
    'e\u0301',
    '\u017f<think',
    '<thinkin',
    '<thinking',
    '<',
]
EAGER = [
    (['a <b'], ['a <b']),
    (['a <'], ['a ']),
    (['<thin', 'g'], ['', '<thing']),
    (['<think', 'i', 'n', 'g', 'x'], ['', '', '', '', '<thinkingx']),
    (['<thin', 'x'], ['', '<thinx']),
    (['<thi', '<'], ['', '<thi']),
    (['<', '/'], ['', '</']),
    (['<think', 'ing>x</thinking', '>b'], ['', '', 'b']),
    (['a<think>s</think>b<', 'c'], ['ab', '<c']),
]


def main():
    for s, want in TABLE + [(p, p) for p in PLAIN]:
        assert oracle(s)[0] == want, (s, want)
        assert feed([s]) == want, (s, want)
        seen = {}
        for parts in [list(s), [x for c in s for x in (c, '', None)]]:
            assert feed(parts, seen) == want
        for i in range(len(s) + 1):
            for j in range(i, len(s) + 1):
                assert feed([s[:i], s[i:j], s[j:]], seen) == want
        if len(s) <= 15:
            for parts in cuts(s):
                assert feed(parts, seen) == want
    print('tables: ok')

    wrong = []
    for pieces, want in EAGER:
        f = AnswerOnly()
        got = [f.push(p) for p in pieces]
        if got != want:
            wrong.append((pieces, got, want))
    # "<thing" starts neither tag, so by the holding rule it is released at once,
    # although one example in the spec text says "<thin" + "g" stays held.
    print('eager examples:', wrong or 'ok')
    assert not wrong

    n = 0
    tokens = ['<', '</', 'think', 'ing', '>', 'x', '<think>', '</thinking>', '\u0130', 'K', '\u212a']
    for r in range(1, 6):
        for combo in itertools.product(tokens, repeat=r):
            s = ''.join(combo)
            want, seen = oracle(s)[0], {}
            assert feed([s], seen) == want, s
            assert feed(combo, seen) == want, s
            if r <= 4:
                assert feed(list(s), seen) == want, s
            n += 1
    rng = random.Random(7)
    pool = [
        '<',
        '>',
        '/',
        't',
        'h',
        'I',
        'n',
        'k',
        'g',
        ' ',
        '\ud83d',
        '\0',
        '\u0130',
        '\u212a',
        '\u0131',
        '<think',
        '<THINKING',
        '</Think',
        '<think>',
        '</think>',
        '<thinking>',
        '</thinking>',
    ]
    for _ in range(40000):
        s = ''.join(rng.choices(pool, k=rng.randint(1, 14)))
        at = sorted(rng.choices(range(len(s) + 1), k=rng.randint(0, 6)))
        parts = [s[a:b] for a, b in zip([0] + at, at + [len(s)])]
        assert feed(parts, {}) == oracle(s)[0], (s, parts)
    print('oracle comparison, final and after every push:', n, '+ 40000 ok')

    # Reuse, independence and reset
    a, b = AnswerOnly(), AnswerOnly()
    a.push('<think>x')
    assert b.push('hi<thi') == 'hi' and a.push('y') == ''
    assert a.finish() == '' and a.push('z') == 'z'
    assert b.finish() == '<thi' and b.push('nk>') == 'nk>'
    assert AnswerOnly().finish() == ''
    print('reuse: ok')

    m = 2_000_000
    shapes = {
        'blocks': '<think></think>',
        'blocks+text': 'a<think>x</thinking>',
        'lt': '<',
        'open': '<think>',
        'open long': '<THINKING>',
        'close': '</think>',
        'near open': '<thinking',
        'near close in block': '</thinking',
        'plain': 'a',
        'dotted': '\u0130<think>x</think>',
    }
    for name, unit in shapes.items():
        s = (unit * (m // len(unit) + 1))[:m]
        if name == 'near close in block':
            s = '<think>' + s
        f, t = AnswerOnly(), time.process_time()
        f.push(s)
        f.finish()
        big = time.process_time() - t
        f, t = AnswerOnly(), time.process_time()
        for c in s[:300_000]:
            f.push(c)
        f.finish()
        small = time.process_time() - t
        print(f'  {name:20} one piece {big:.3f}s, single chars {small:.3f}s')
        assert big < 10 and small < 10, name

    f = AnswerOnly()
    f.push('<think>')
    chunk = 'thought </thin' * 5000
    f.push(chunk)
    tracemalloc.start()
    base = tracemalloc.get_traced_memory()[0]
    for _ in range(500):
        assert f.push(chunk) == ''
    grown = tracemalloc.get_traced_memory()[0] - base
    tracemalloc.stop()
    assert grown < 2000 and len(f._pending) <= 10, grown
    print('memory after a 35 MB block: +%d bytes' % grown)
    print('ALL OK')


if __name__ == '__main__':
    main()
