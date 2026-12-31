"""Code written inside bold text, a heading or a link keeps its words.

    python tests/run.py code_inside_bold_heading_link

The converters park a finished code span behind a numbered marker. The marker used to come back as
a bare number when the span sat inside something else that was parked as well.
"""

from _paths import SERVER  # noqa: E402,F401
from html.parser import HTMLParser

import share_render
import telegram_bot

_errors = []


def check(name, got, want):
    ok = got == want
    print(('OK  ' if ok else 'FAIL') + ' ' + name + ('' if ok else f'\n     got  {got!r}\n     want {want!r}'))
    if not ok:
        _errors.append(name)


tg = telegram_bot.md_to_mdv2
for source, want in (
    ('**chạy `npm i` nhé**', '*chạy *`npm i`* nhé*'),
    ('**`a.b`**', '`a.b`'),
    ('# Đơn `#12` mới', '*Đơn *`#12`* mới*'),
    ('[xem `a.b`](https://a.vn/x)', '[xem a\\.b](https://a.vn/x)'),
    ('**xem [đơn `a`](https://a.vn) nhé**', '*xem [đơn a](https://a.vn) nhé*'),
    ('## Hôm nay **bán tốt** nhé', '*Hôm nay bán tốt nhé*'),
    ('# **Báo cáo**', '*Báo cáo*'),
    ('# *Nghiêng* và ***cả hai***', '*Nghiêng và cả hai*'),
    ('# 2*3*4', '*2\\*3\\*4*'),
    ('`a **b** c`', '`a **b** c`'),
    ('**đậm** thường', '*đậm* thường'),
    ('x \x000\x00 `y`', 'x 0 `y`'),
):
    check(f'telegram: {source!r}', tg(source), want)

page = share_render.md_to_html
for source, words in (
    ('[xem `a.b`](https://a.vn)', '>xem <code>a.b</code></a>'),
    ('**[l `c`](b.md)**', '>l <code>c</code></a></strong>'),
    ('# Đơn `#12` **mới**', '<h1>Đơn <code>#12</code> <strong>mới</strong></h1>'),
    ('![ảnh `x`](a.png)', 'alt="ảnh x"'),
):
    html = page(source)
    check(f'share page: {source!r}', words in html and '\x00' not in html, True)

# Nothing parked may ever open up inside an attribute and add one of its own.
class _Attributes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names = set()

    def handle_starttag(self, tag, attrs):
        self.names.update(name for name, _ in attrs)


for source in (
    '![a [[b|onerror=alert(1)]]](x.png)',
    '![![[/onerror=alert(1)/]]](x.png)',
    '[x](![[/onerror=alert(1)/]])',
    '[x]([[a|b]])',
):
    reader = _Attributes()
    reader.feed(page(source))
    known = {'src', 'alt', 'loading', 'href', 'class', 'target', 'rel'}
    check(f'no stray attribute: {source!r}', reader.names - known, set())

raise SystemExit(1 if _errors else 0)
