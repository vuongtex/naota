"""Markdown to Telegram MarkdownV2 and cutting long answers (server/telegram_format.py).

Run with: python tests/run.py telegram_format     (no network)

A strict MarkdownV2 reader checks samples and random hostile text: valid markup, no letter lost,
no piece over the limit, the pieces read the same as the whole answer. The bot itself is checked
to send plain text when the formatter breaks or Telegram refuses the markup.
"""

from __future__ import annotations

import asyncio
import random
import re
import sys
import time

from _paths import SERVER  # noqa: E402,F401
import httpx
import telegram_bot
import telegram_format as tf
from telegram_format import split_for_telegram, telegram_markup

RESERVED = set('_*[]()~`>#+-=|{}.!')
Cell = tuple[str, bool, str, str]  # char, bold, code kind, link url


def u16(text: str) -> int:
    return len(text.encode('utf-16-le')) // 2


def read_v2(s: str) -> list[Cell]:
    """Strict MarkdownV2 reader for the subset we emit. Raises on any slip."""
    cells: list[Cell] = []
    i, n = 0, len(s)
    bold_at = link_at = -1
    order: list[str] = []

    def escaped(i: int) -> str:
        assert i + 1 < n and 1 <= ord(s[i + 1]) <= 126, f'bad escape at {i}'
        return s[i + 1]

    while i < n:
        c = s[i]
        if c == '\\':
            cells.append((escaped(i), bold_at >= 0, '', ''))
            i += 2
        elif c == '`':
            assert not order, 'code nested in another entity'
            pre = s.startswith('```', i)
            fence = '```' if pre else '`'
            i += len(fence)
            kind = 'code'
            if pre:
                j = i
                while j < n and s[j] not in ' \t\n\r\v`':
                    j += 1
                if j > i and s[j : j + 1] != '`':
                    kind, i = 'pre:' + s[i:j], j
                else:
                    kind = 'pre:'
                if s[i : i + 1] == '\n':
                    i += 1
            before = len(cells)
            while not s.startswith(fence, i):
                assert i < n, 'code not closed'
                assert s[i] != '`', 'bare backtick in code'
                if s[i] == '\\':
                    assert escaped(i) in '`\\', 'odd escape in code'
                    i += 1
                cells.append((s[i], False, kind, ''))
                i += 1
            i += len(fence)
            assert any(not x[0].isspace() for x in cells[before:]), 'blank code'
        elif c == '*':
            if bold_at < 0:
                bold_at = len(cells)
                order.append('*')
            else:
                assert order and order[-1] == '*', 'bad nesting'
                assert any(not x[0].isspace() for x in cells[bold_at:]), 'blank bold'
                order.pop()
                bold_at = -1
            i += 1
        elif c == '[':
            assert link_at < 0, 'nested link'
            link_at = len(cells)
            order.append('[')
            i += 1
        elif c == ']':
            assert order and order[-1] == '[', 'bad nesting'
            order.pop()
            assert s.startswith('(', i + 1), 'link without address'
            i += 2
            url = []
            while s[i : i + 1] != ')':
                assert i < n, 'address not closed'
                if s[i] == '\\':
                    assert escaped(i) in ')\\'
                    i += 1
                url.append(s[i])
                i += 1
            i += 1
            address = ''.join(url)
            assert re.match(r'https?://\S', address)
            assert any(not x[0].isspace() for x in cells[link_at:]), 'blank label'
            cells[link_at:] = [(a, b, k, address) for a, b, k, _ in cells[link_at:]]
            link_at = -1
        else:
            assert c not in RESERVED, f'bare {c!r} at {i}'
            assert c != '\0' and not 0xD800 <= ord(c) <= 0xDFFF
            cells.append((c, bold_at >= 0, '', ''))
            i += 1
    assert not order, 'entity left open'
    return cells


def show(cells: list[Cell]) -> str:
    """B{} bold, C{} code, P<lang>{} code block, L{label|url} link."""

    def group(cells: list[Cell], key: int) -> list[list[Cell]]:
        out: list[list[Cell]] = []
        for c in cells:
            if out and out[-1][-1][key] == c[key]:
                out[-1].append(c)
            else:
                out.append([c])
        return out

    res = ''
    for b in group(cells, 1):
        inner = ''
        for l in group(b, 3):
            piece = ''
            for k in group(l, 2):
                t = ''.join(c[0] for c in k)
                kind = k[0][2]
                piece += t if not kind else ('C{%s}' % t if kind == 'code' else 'P%s{%s}' % (kind[4:], t))
            inner += 'L{%s|%s}' % (piece, l[0][3]) if l[0][3] else piece
        res += 'B{%s}' % inner if b[0][1] else inner
    return res


T = '```'
SAMPLES = [
    ('Giá 1.500.000đ - rẻ!', None),
    ('**Tổng:** 5 😀', 'B{Tổng:} 5 😀'),
    ('**chạy `ls` nhé**', 'B{chạy }C{ls}B{ nhé}'),
    ('**[a](https://x.vn)**', 'B{L{a|https://x.vn}}'),
    ('[`f()`](https://x.vn)', 'L{f()|https://x.vn}'),
    ('[P](https://x.vn/P_(a))', 'L{P|https://x.vn/P_(a)}'),
    ('[bảng](http://localhost:7790/x)', None),
    ('## Cài `pip` và **chạy**', 'B{Cài }C{pip}B{ và chạy}'),
    ('2 * 3 ** 4', None),
    ('dấu ` lẻ', None),
    (T + 'ls -la' + T, 'C{ls -la}'),
    ('``a`b``', 'C{a`b}'),
    (T + 'python\nx = 1', 'Ppython{x = 1}'),
    (T + '\n' + T, None),
    ('C:\\a\\b', None),
    # fences
    (T + 'py\n  a\n\n b\n' + T + ' x', 'Ppy{  a\n\n b} x'),
    ('a ' + T + 'c++ int x;\ny' + T + '**b**', 'a Pc++{int x;\ny}B{b}'),
    (T + 'p!y z\nk\n' + T, 'P{p!y z\nk}'),
    ('````\n' + T + '\n````', 'P{```}'),
    ('`````\na\n````\nb', 'P{a\n````\nb}'),
    ('a ' + T + 'py\nx **b**', 'a ' + T + 'py\nx B{b}'),
    ('    ' + T + '\nx', None),
    ('a\n' + T + '\n  ', None),
    (T + 'python\n', None),
    (T + '\n \n' + T + '\n# a', T + '\n \n' + T + '\nB{a}'),
    ('**a ' + T + '\nx\n' + T + ' b**', '**a P{x} b**'),
    ('[a ' + T + '\nx\n' + T + '](http://a.b)', '[a P{x}](http://a.b)'),
    ('# a ' + T + '\nx\n' + T + ' b', 'B{a }P{x} b'),
    ('# ' + T + '\nx\n' + T, '# P{x}'),
    ('# ' + T + '\n\n' + T, None),
    # inline code
    ('` ` a `', None),
    ('`a``b`', 'C{a``b}'),
    ('`a\nb`', None),
    # links
    ('[a [b](http://a.b)', 'L{a [b|http://a.b}'),
    ('[a] [b](http://a.b)', '[a] L{b|http://a.b}'),
    ('[ ](http://a.b)', None),
    ('[a]b](http://a.b)', None),
    ('[a`]`b](http://a.b)', 'L{a]b|http://a.b}'),
    ('![a](http://a.b)', '!L{a|http://a.b}'),
    ('[a](http://a.b/((c)))', None),
    ('[a](http://a.b/c d)', None),
    ('[a](http://a.b/`c`)', '[a](http://a.b/C{c})'),
    ('[a](http://a.b/`c)', 'L{a|http://a.b/`c}'),
    ('[a](mailto:a@b.c) [a](/x.y) [a](http://)', None),
    ('[a](http://u.v@host/x.y)', None),
    ('[a](http://u@a.b:80?x)', 'L{a|http://u@a.b:80?x}'),
    ('[a](http://[::1.2]/)', None),
    ('[a](http://a./x.y)', None),
    ('[a](http://é.ệ\\)', 'L{a|http://é.ệ\\}'),
    ('[a **b** `c`](http://a.b)', 'L{a |http://a.b}B{L{b|http://a.b}}L{ c|http://a.b}'),
    ('**a [b](http://a.b) c**', 'B{a L{b|http://a.b} c}'),
    ('**a [b** c](http://a.b)', '**a L{b** c|http://a.b}'),
    ('**a [b **c** d](http://a.b) e**', 'B{a L{b c d|http://a.b} e}'),
    ('[a](http://x[b](http://c.d)', '[a](http://xL{b|http://c.d}'),
    # headings
    ('# a  \n\nb', 'B{a}\n\nb'),
    ('####### a', None),
    ('#a', None),
    ('#\na', None),
    ('#   \na', None),
    (' # a', None),
    ('# a #', 'B{a #}'),
    ('# [a](http://a.b) x', 'B{L{a|http://a.b} x}'),
    ('# `a`', 'C{a}'),
    # bold
    ('***x***', '*B{x}*'),
    ('**a****b**', 'B{ab}'),
    ('**Tổng: ** 5', 'B{Tổng: } 5'),
    ('** **a**', '** B{a}'),
    ('**a*b**', 'B{a*b}'),
    ('****', None),
    ('**a\nb**', None),
    ('**`a` `b`**', 'C{a} C{b}'),
    # everything else
    ('*i* _i_ __x__ ~~x~~ ||x|| > q\n- a\n|a|b|\n<b>x</b> https://a.b/c_d', None),
    ('\0000\0', '0'),
    ('a\r\0\nb\rc', 'a\nb\nc'),
    ('\ud83d\ude00', '\ufffd\ufffd'),
    ('# a\u2028b\x0bc', 'B{a\u2028b\x0bc}'),
]

ATOMS = [
    '`',
    '`',
    '``',
    T,
    T,
    '````',
    '*',
    '**',
    '**',
    '***',
    '****',
    '[',
    ']',
    '](',
    '(',
    ')',
    '](http://a.b)',
    '](https://x.vn/p_(q))',
    '](http://localhost/x)',
    'http://',
    '# ',
    '## ',
    '#',
    '\n',
    '\n',
    '\n\n',
    ' ',
    ' ',
    '   ',
    '\t',
    'a',
    'b',
    'chữ',
    'py',
    T + 'py\n',
    '\n' + T,
    '\n' + T + '\n',
    '\\',
    '\\`',
    '\0',
    '\r',
    '\r\n',
    '\ud83d',
    '\ude00',
    '😀',
    '👍🏽',
    'e\u0301',
    '\u200d',
    '\ufe0f',
    '_',
    '~',
    '|',
    '>',
    '!',
    '-',
    '.',
    '+',
    '=',
    '{',
    '}',
    '\u2028',
    '\x0c',
    '\x1c',
    '\u00a0',
    '@',
    ':',
    '/',
    '?',
    'word',
    'lorem ipsum ',
    '**b c**',
    '`k v`',
    '[l m](http://a.b/c)',
    '1',
    '\x01',
    '\x7f',
]


def squeeze(text: str) -> str:
    return ''.join(text.split())


def check_markup(src: str) -> list[Cell]:
    cells = read_v2(telegram_markup(src))
    clean = tf._clean(src)
    seen = ''.join(c[0] for c in cells)
    if clean.strip():
        assert seen.strip(), 'nothing visible'
    # Only markup characters may vanish, addresses and languages aside.
    k = 0
    lost = []
    urls = ''.join({c[3] for c in cells}) + ''.join({c[2] for c in cells})
    for ch in clean:
        if k < len(seen) and ch == seen[k]:
            k += 1
        elif not (ch.isspace() or ch in '*`#[]()' or ch in urls):
            lost.append(ch)
    if not any(c[3] or c[2].startswith('pre') for c in cells):
        assert k == len(seen) and not lost, f'lost {lost}'
    return cells


def check_split(src: str, size: int) -> list[str]:
    parts = split_for_telegram(src, size)
    clean = tf._clean(src)
    assert parts
    if not clean.strip():
        assert parts == ['']
        return parts
    if u16(clean) <= size:
        assert parts == [clean]
    for p in parts:
        assert p.strip(), 'blank part'
        assert 1 <= u16(p) <= max(size, 2), f'part of {u16(p)}'
        read_v2(telegram_markup(p))
    # Nothing lost: whatever was added is fence material.
    it = iter(squeeze(''.join(parts)))
    joined = squeeze(''.join(parts))
    if '`' not in clean:
        assert joined == squeeze(clean)
    else:
        assert all(ch in it for ch in squeeze(clean).rstrip('`')), 'lost text'
    return parts


def styled(cells: list[Cell]) -> list[Cell]:
    return [c for c in cells if not c[0].isspace()]


def good_text(rng: random.Random, limit: int) -> str:
    """Markdown whose constructs all stay well below limit units."""

    def words(k: int) -> str:
        return ' '.join(
            ''.join(
                rng.choice(['a', 'b', 'ệ', 'e\u0302\u0323', '😀', '*', '#', '_', '.', 'x', 'y'])
                for _ in range(rng.randint(1, 7))
            )
            for _ in range(rng.randint(1, k))
        )

    def inline() -> str:
        w = words(3).replace('**', '*')
        return rng.choice(
            [
                f'`{w}`',
                f'``{w} ` z``',
                f'{T}{w}{T}',
                f'**{w} q**',
                f'**k `{w}` k**',
                f'[{w}](https://x.vn/a_(b))',
                f'**[{w}](http://x.vn)**',
                f'[**z** `{w}`](http://a.b)',
                words(6),
                words(12),
                ' ',
                '\n',
                '** ',
                '` ',
                '```',
                '# x',
                '## ',
                '[',
                '](',
                '` `',
            ]
        )

    out = []
    while sum(map(len, out)) < limit * rng.uniform(1, 6):
        r = rng.random()
        if r < 0.12:
            t = '`' * rng.choice([3, 3, 4])
            body = '\n'.join(
                rng.choice(['', '    ', '  ']) + words(9).replace('`', '') for _ in range(rng.randint(1, 25))
            )
            body = re.sub(r'\n(?=.)', lambda m: rng.choice(['\n', '\n\n']), body)
            out.append(
                rng.choice(['\n', '\n', '\n  ', ' t '])
                + t
                + rng.choice(['py', '', 'c++ x y', 'a!b k'])
                + '\n'
                + body
                + rng.choice(['\n', '', '\n\n'])
                + t
            )
        elif r < 0.2:
            out.append(
                '\n'
                + '#' * rng.randint(1, 6)
                + ' '
                + inline().replace('\n', '')
                + ' '
                + words(3)
                + rng.choice(['\n', ' \n\n'])
            )
        else:
            out.append(inline() + rng.choice(['', ' ', ' ', '\n', '\n\n', ', ']))
    return ''.join(out)


def longest_construct(src: str) -> int:
    d = tf._scan(src)
    spans = [(c.start, c.end) for c in d.codes] + [(x.start, x.end) for x in d.links]
    spans += d.bolds + d.literals + [(h.start, h.end) for h in d.headings]
    return max((u16(src[a:b]) for a, b in spans), default=0)


def check_same_reading(src: str, size: int) -> bool:
    clean = tf._clean(src)
    if 4 * longest_construct(clean) >= size:
        return False
    whole = styled(read_v2(telegram_markup(clean)))
    pieces = [c for p in split_for_telegram(clean, size) for c in styled(read_v2(telegram_markup(p)))]
    if whole != pieces:
        k = next((k for k, (a, b) in enumerate(zip(whole, pieces)) if a != b), min(len(whole), len(pieces)))
        raise AssertionError(f'reads differently at {k}: {whole[k - 5 : k + 15]} / {pieces[k - 5 : k + 15]}')
    return True


def split_samples() -> None:
    eq = lambda a, b: (_ for _ in ()).throw(AssertionError(f'{a!r} != {b!r}')) if a != b else None
    for blank in (None, '', ' \n\t', '\0'):
        eq(split_for_telegram(blank), [''])
    eq(split_for_telegram('  a\r\nb  '), ['  a\nb  '])
    eq(split_for_telegram('😀' * 3500), ['😀' * 1750] * 2)
    eq(
        split_for_telegram('a' * 60 + '\n\n' + 'b' * 20 + '\n' + 'c' * 60, 100),
        ['a' * 60, 'b' * 20 + '\n' + 'c' * 60],
    )
    eq(split_for_telegram('a' * 90 + '\n    b' + 'c' * 20, 100), ['a' * 90, '    b' + 'c' * 20])
    eq(split_for_telegram('a' * 90 + ' **b c d e f g**', 100), ['a' * 90, '**b c d e f g**'])
    eq(split_for_telegram('a' * 90 + '`b c d e f g h`', 100), ['a' * 90, '`b c d e f g h`'])
    eq(split_for_telegram('a' * 99 + 'e\u0301' + 'b' * 9, 100), ['a' * 99, 'e\u0301' + 'b' * 9])
    code = T + 'py\n' + ''.join(f'    x{i}\n\n' for i in range(60)) + T
    for p in split_for_telegram(code, 200):
        assert p.startswith(T + 'py\n') and p.endswith('\n' + T)
        assert set(re.findall(r'^ *x', p, re.M)) == {'    x'}
    for tail in ('# b', '## b', T + 'b'):
        parts = split_for_telegram('a' * 60 + ' ' + 'a' * 30 + ' ' + tail + ' c' * 40, 100)
        assert not any(p.startswith(tail) for p in parts), parts
    parts = split_for_telegram('a' + ' ' * 9000 + '# b', 200)
    assert parts[0] == 'a' and 'B{' not in show(read_v2(telegram_markup(parts[1])))
    parts = split_for_telegram(T + '\n' + '\n' * 5000 + 'a\n' + T, 200)
    eq([show(read_v2(telegram_markup(p))) for p in parts], ['P{a}'])
    parts = split_for_telegram('w ' * 40 + '\n' + T + '** \n\n' + ' ' * 60, 100)
    eq(show(read_v2(telegram_markup(parts[-1])))[-5:], 'P{**}')
    parts = split_for_telegram(T + '\na' + '\n' * 5000 + T + '\nz', 200)
    assert all(squeeze(p) != '``````' for p in parts) and len(parts) <= 2, parts


def timing() -> None:
    def rising(n: int) -> str:
        out, k, used = [], 1, 0
        while used < n:
            out.append('`' * k + ' ')
            used += k + 1
            k += 1
        return ''.join(out)

    def falling(n: int) -> str:
        return ' '.join(reversed(rising(n // 2).split())) + ' ' + '` a' * (n // 6)

    rep = lambda unit: lambda n: unit * (n // len(unit))
    cases = {
        'ticks': rep('`'),
        'rising': rising,
        'falling': falling,
        'falling+nl': lambda n: falling(n).replace(' ', '\n'),
        '[': rep('['),
        '[a](': rep('[a]('),
        '[a](http://': rep('[a](http://'),
        '[a](http://a.b/((': lambda n: '[a](http://a.b/' + '(' * n,
        '[a](http://a.b/': rep('[a](http://a.b/'),
        '[a](http://a.b/)..': rep('[a](http://x)'),
        'url()()': lambda n: '[a](http://a.b/' + '()' * (n // 2),
        'links': rep('[a](http://a.b)'),
        '](http://a.b': lambda n: '[a' + '](http://a.b' * (n // 12),
        '**a ': rep('**a '),
        'stars': rep('*'),
        '** ': rep('** '),
        '**a**': rep('**a**'),
        '# spaces': lambda n: '# ' + ' ' * n,
        '# a spaces b': lambda n: '# a' + ' ' * n + 'b',
        'a spaces # b': lambda n: 'a' + ' ' * n + '# b',
        '\\n': rep('\n'),
        'a\\n..b': lambda n: 'a' + '\n' * n + 'b',
        '```a\\n': rep(T + 'a\n'),
        '``` a\\nb': lambda n: 'x ' + T + 'a\nb' * (n // 3),
        '`a`': rep('`a`'),
        '`a` ': rep('`a` '),
        '```a``` ': rep(T + 'a' + T + ' '),
        'x```': rep('x' + T),
        'fences': rep(T + 'a\nb\n' + T + '\n'),
        'nul': rep('\0'),
        'emoji': rep('😀'),
        'marks': lambda n: 'a' + '\u0301' * n,
        'zwj': rep('👩\u200d'),
        'words': rep('a '),
        '# a\\n': rep('# a\n'),
        'long code': lambda n: T + 'py\n' + 'x = 1\n' * (n // 6) + T,
        'code spaces': lambda n: T + 'py\na' + ' ' * n + 'b' + T,
        'blank fence': lambda n: T + '\n' + '\n' * n + T,
        'ink-less info': lambda n: T + ' ' * n + '\na' + T,
        'long bold': lambda n: '**' + 'a ' * (n // 2) + '**',
        'cr': rep('\r'),
        '#': rep('#'),
        '# ': rep('# '),
        'x # ': rep('x # '),
        'host dots': lambda n: '[a](http://' + '.' * n + ')',
        '@': lambda n: '[a](http://' + '@' * n + ')',
        '` ` ': rep('` ` '),
    }
    worst = ('', 0.0)
    for name, make in cases.items():
        for label, fn in (
            ('markup', telegram_markup),
            ('split', split_for_telegram),
        ):
            spent = []
            for n in (30_000, 120_000):
                src = make(n)
                t0 = time.process_time()
                out = fn(src)
                spent.append(time.process_time() - t0)
            if label == 'split':
                assert all(p.strip() and u16(p) <= 3500 for p in out) or out == ['']
            if label == 'markup':
                read_v2(out)
            assert spent[1] < 10, (name, label, spent)  # quadratic code takes minutes here
            worst = max(worst, (name + ' ' + label, spent[1]), key=lambda w: w[1])
    print(f'timing: {len(cases)} shapes, slowest at 120 KB: {worst[0]} {worst[1]:.2f}s')


class PickyTelegram:
    """Answers sendMessage like Telegram: refuses markup its strict reader cannot parse."""

    def __init__(self, refuse_markup=False):
        self.sent, self.refuse_markup = [], refuse_markup

    async def post(self, _client, _method, **request):
        body = request['json']
        text = body['text']
        marked = body.get('parse_mode') == 'MarkdownV2'
        ok = text.strip() != '' and not (marked and self.refuse_markup)
        if ok:
            text = ''.join(cell[0] for cell in read_v2(text)) if marked else text
            ok = u16(text) <= 4096
        if ok:
            self.sent.append((text, marked))
        answer = {'ok': ok, 'description': '' if ok else "Bad Request: can't parse entities"}
        return httpx.Response(200 if ok else 400, json=answer)


async def check_bot() -> None:
    bot = telegram_bot.TelegramBot.__new__(telegram_bot.TelegramBot)
    bot.giau_trang_thai, bot._topic_of = False, lambda _chat: None
    answer = '**Doanh thu** hôm nay: 5.000.000đ (`+12%`) - [xem](https://vuong.ai/a_(b))'
    real = telegram_bot.telegram_markup

    def broken(_text):
        raise RuntimeError('bug')

    for refuse, formatter, want in (
        (False, real, ('Doanh thu hôm nay: 5.000.000đ (+12%) - xem', True)),
        (True, real, (answer, False)),
        (False, broken, (answer, False)),
    ):
        telegram_bot.telegram_markup = formatter
        try:
            for send in (bot._send, bot._send_checked):
                server = PickyTelegram(refuse)
                bot._post = server.post
                await send(None, '1', answer)
                assert server.sent == [want], (send.__name__, server.sent)
            server = PickyTelegram(refuse)
            bot._post = server.post
            await bot._send(None, '1', 'dòng dài có chữ. ' * 1500)
            assert len(server.sent) > 5
            await bot._send(None, '1', ' \n ')
            assert server.sent[-1][0] == '(không có nội dung)'
        finally:
            telegram_bot.telegram_markup = real
    print('bot: every message arrives, formatted or plain')


def main() -> None:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 2500
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    bad = 0
    for src, want in SAMPLES:
        try:
            got = show(check_markup(src))
        except AssertionError as e:
            got = f'!! {e}'
        if got != (src if want is None else want):
            bad += 1
            print(f'sample {src!r}\n   got {got!r}\n  want {(src if want is None else want)!r}')
    assert telegram_markup(None) == telegram_markup('') == ''
    assert telegram_markup(1.5) == '1\\.5'
    split_samples()
    print(f'samples: {len(SAMPLES)}, wrong: {bad}')

    rng = random.Random(seed)
    compared = failures = 0
    for k in range(rounds):
        src = ''.join(rng.choice(ATOMS) for _ in range(rng.randint(1, 40)))
        size = rng.choice([1, 2, 3, 7, 20, 33, 50, 100, 120, 200])
        good = good_text(rng, 300) if k % 8 == 0 else ''
        steps = [(lambda: check_markup(src), src, 0), (lambda: check_split(src, size), src, size)]
        big = ''.join(rng.choice([src, src[::-1], 'w ' * 9, '\n']) for _ in range(12)) if k % 8 == 1 else ''
        for text, limit in ((good, rng.choice([240, 300, 400, 700])), (big, rng.choice([200, 400]))):
            if text:
                steps.append((lambda text=text, limit=limit: check_split(text, limit), text, limit))
                steps.append((lambda text=text, limit=limit: check_same_reading(text, limit), text, limit))
        for step, text, limit in steps:
            try:
                compared += step() is True
            except Exception as e:  # noqa: BLE001 - report any failure with its input
                failures += 1
                if failures <= 4:
                    print(f'FAIL size={limit} {type(e).__name__}: {str(e)[:700]}\n  {text[:1500]!r}')
    print(f'fuzz: {rounds} rounds, {compared} whole-versus-parts comparisons, failures: {failures}')
    if len(sys.argv) <= 3:
        timing()
    asyncio.run(check_bot())
    if bad or failures:
        sys.exit(1)


if __name__ == '__main__':
    main()
