"""Page watching joined to the app (server/watch_wiring.py): the words customers know, the watches
an older NAOTA stored, the owner-only tool, and the pages of the whole server.

    python tests/run.py watch_wiring      (offline)
"""

from _paths import ROOT  # noqa: E402,F401  - puts server/ on sys.path
import asyncio, json, re, sqlite3, string, sys

import pytest
from fastapi import FastAPI

import localefmt, page_text, screen_words, watch_alert, watch_desk, watch_wiring, web_address, work_log

SAVED = json.loads(
    (ROOT / 'tests' / 'python' / 'fixtures' / 'watches_1_177_0.json').read_text(encoding='utf-8')
)
SCREEN = {
    code: json.loads((ROOT / 'dashboard' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
    for code in ('vi', 'en')
}
ROW = {'id': 'w_1', 'title': 'Áo {đỏ}', 'url': 'https://shop.example/', 'value': 'Còn hàng', 'cond': 'contains'}


@pytest.fixture(params=['vi', 'en'])
def language(request):
    token = localefmt.dat_ngon_ngu_yeu_cau(request.param)
    yield request.param
    localefmt.bo_ngon_ngu_yeu_cau(token)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A desk wired like in the app, on the rows of an older release; pages come from a dict."""
    with sqlite3.connect(tmp_path / 'web_watch.sqlite3') as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute(SAVED['table'])
        for row in SAVED['rows']:
            db.execute(
                f'INSERT INTO watches ({", ".join(row)}) VALUES ({", ".join("?" * len(row))})',
                list(row.values()),
            )
    db.close()
    sent, counted = [], []

    async def send(to, text, **more):
        sent.append({'to': to, 'text': text, **more})
        return True, ''

    monkeypatch.setattr(work_log, 'record', lambda *args: counted.append(args))
    desk = watch_wiring.connect(
        FastAPI(),
        state_dir=tmp_path,
        brain_root=str,
        send=send,
        ask_ai=None,
        missing_channels=lambda: (False, 'Telegram'),
    )
    pages = dict(SAVED['pages'])

    async def load(url):
        if not pages[url]:
            raise web_address.PageError('503', 503)
        title, text = page_text.read_page(pages[url])
        return {'url': url, 'title': title, 'text': text}

    desk.load_page = load
    yield desk, pages, sent, counted
    desk.store.close()
    watch_desk.install(None)


def go_round(desk):
    """Check every running watch once and wait for the end of it."""

    async def once():
        rows = [row for row in await desk.list() if row['status'] == 'active']
        return [(await desk.act(row['id'], 'check_now'))['result'] for row in rows]

    return asyncio.run(once())


# ---- watches stored by release 1.177.0 -----------------------------------------------------------


def test_an_update_keeps_every_watch_and_alerts_nobody(world):
    desk, _pages, sent, _ = world
    listed = asyncio.run(desk.list())
    assert {row['id'] for row in listed} == {row['id'] for row in SAVED['rows']}
    assert set(go_round(desk)) == {'quiet'} and not sent
    assert [row['status'] for row in asyncio.run(desk.list()) if row['title'] == 'loi'] == ['paused']


def test_only_the_clock_moved_since_the_update(world):
    desk, pages, sent, _ = world
    for url in pages:
        pages[url] = pages[url].replace('3 phút trước', 'hôm qua').replace('9 phút', '10 phút')
        pages[url] = pages[url].replace('<p>3</p>', '<p>14</p>')
    go_round(desk)
    assert not sent


def test_a_real_change_after_the_update_is_told_once(world):
    desk, pages, sent, counted = world
    pages['https://shop.example/ao'] = pages['https://shop.example/ao'].replace('1.250.000', '990.000')
    go_round(desk)
    go_round(desk)
    assert len(sent) == 1
    message = sent[0]
    assert message['to'] == 'web:s1' and message['brain'] == '/b'
    assert message['job_card']['kind'] == 'watch' and message['job_card']['status'] == 'done'
    assert '990.000đ' in message['text'] and '990.000đ' in message['web']
    old_keys = ('ask:', 'page-watch/', 'watch:', 'watch-paused:', 'watch-signed-out:')
    assert message['dedup'] and not message['dedup'].startswith(old_keys)
    assert [entry[:2] + entry[4:] for entry in counted] == [('/b', 'watch', 'ok')]


# ---- the words customers know --------------------------------------------------------------------


def _holes(sentence):
    return {name for _, name, _, _ in string.Formatter().parse(sentence) if name}


def test_every_sentence_the_code_asks_for_is_in_both_languages():
    asked = set()
    for path in (ROOT / 'server').glob('*.py'):
        asked |= set(re.findall(r'["\'](ww\.[me]\.\w+)["\']', path.read_text(encoding='utf-8')))
    kept = {key for key in SCREEN['vi'] if re.match(r'ww\.[me]\.', key)}
    assert asked == kept and len(kept) > 20
    for key in kept:
        assert _holes(SCREEN['vi'][key]) == _holes(SCREEN['en'][key]), key


def test_pause_messages_name_the_buttons_on_screen(language):
    words, screen = screen_words.words, SCREEN[language]
    failing = watch_alert.failing_message(ROW, 'lỗi {x}', 5, ROW['url'], words)
    signed_out = watch_alert.signed_out_message(ROW, 'Shop', ROW['url'], words)
    for key in ('nv.title', 'nv.tab.ai', 'nv.l.rep', 'nv.a.resume'):
        assert screen[key] in failing.full() and screen[key] in signed_out.full(), key
    for key in ('page.logins.label', 'lv.update'):
        assert screen[key] in signed_out.full(), key
    assert failing.full().startswith('⚠ Áo {đỏ}: ') and 'lỗi {x}' in failing.full()
    for text in (failing.full(), signed_out.full(), failing.for_web()):
        assert not re.search(r'\{(?!đỏ|x)', text) and '\u2014' not in text


def test_sentences_of_the_alerts(language):
    price = watch_alert.price_message(ROW, '950.000đ', '1.000.000đ', '', ROW['url'], screen_words.words)
    phrase = watch_alert.phrase_message(ROW, '...áo Còn hàng...', ROW['url'], screen_words.words)
    want = {
        'vi': ('có giá 950.000đ, dưới ngưỡng 1.000.000đ', 'đã thấy "Còn hàng" trên trang'),
        'en': ('price 950.000đ is below 1.000.000đ', '"Còn hàng" appeared on the page'),
    }[language]
    assert price.full().splitlines()[0] == f'🔔 Áo {{đỏ}}: {want[0]}'
    assert phrase.full().splitlines()[0] == f'🔔 Áo {{đỏ}}: {want[1]}'


def test_a_missing_word_file_still_gives_a_sentence(monkeypatch, tmp_path):
    assert screen_words.words('no.such.key') == 'no.such.key'
    monkeypatch.setattr(screen_words, '_FOLDER', tmp_path)
    assert screen_words.words('ww.e.port') == 'ww.e.port'


# ---- the fence and the tool ----------------------------------------------------------------------


@pytest.mark.parametrize(
    'address',
    [
        'http://127.0.0.1/',
        'http://localhost:7777/hub/mcp',
        'http://10.0.0.5/',
        'http://169.254.169.254/latest/meta-data/',
        'http://[::1]/',
        'ftp://example.com/',
        'https://example.com:8443/',
        'file:///etc/passwd',
        '',
    ],
)
def test_the_fence_is_up_once_the_app_is_wired(address):
    with pytest.raises(web_address.PageError):
        web_address.approve(address)


def test_the_app_loads_the_tool_and_hides_it_from_customer_bots():
    import mcp_hub, plugins_host

    assert 'naota_watch' in mcp_hub.OWNER_ONLY_TOOLS
    folder = ROOT / 'system' / 'plugins' / 'naota-watch'
    assert (folder / 'plugin.py').is_file() and plugins_host._ENTRY_FILES[0] == 'plugin.py'


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-q']))
