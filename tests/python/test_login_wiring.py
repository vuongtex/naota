"""The login vault joined to the app: real encryption, the safe page loader, page watching, the chat
tool, and the data of an installed 1.177.0. The vault itself is covered by test_logins.py."""

from _paths import ROOT, SERVER  # noqa: F401 - puts server/ on sys.path
import asyncio
import importlib.util
import json
import sqlite3
import time

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import localefmt
import login_desk
import login_wiring
import secrets_store
import watch_desk
import watch_wiring
import web_address
from gate_kit import UserError

OLD = json.loads((ROOT / 'tests/python/fixtures/logins_1_177_0.json').read_text(encoding='utf-8'))
COOKIES = json.dumps(
    [
        {'domain': '.shopee.vn', 'name': 'SPC_EC', 'value': 'hidden-value', 'secure': True},
        {'domain': 'banhang.shopee.vn', 'name': 's', 'value': 'other-hidden', 'hostOnly': True},
    ]
)


@pytest.fixture
def make(tmp_path):
    """Build the joined vault; it is taken down again after the test."""
    built = []

    def build(session=True, forget=None, drive=None):
        app = FastAPI()
        desk = login_wiring.connect(
            app, state_dir=tmp_path, has_session=lambda _r: session, forget=forget, drive=drive
        )
        built.append(desk)
        return desk, TestClient(app)

    yield build
    for desk in built:
        desk.vault.close()
    login_desk.install(None)


def tool(**args):
    path = ROOT / 'system/plugins/naota-login/plugin.py'
    spec = importlib.util.spec_from_file_location('naota_login_plugin', path)
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    return asyncio.run(plugin.naota_login(args))


def seal(data):
    return secrets_store.encrypt_required(json.dumps(data)) if data else ''


def test_data_of_1_177_0_is_read_as_it_was(tmp_path, make):
    with sqlite3.connect(tmp_path / 'login_vault.sqlite3') as db:
        db.execute('PRAGMA journal_mode=WAL')
        for table in OLD['schema']:
            db.execute(table)
        for saved in OLD['rows']:
            row = dict(saved)
            row['cookies_enc'] = seal(row.pop('cookies_plain'))
            row['origins_enc'] = seal(row.pop('origins_plain'))
            db.execute(
                f'INSERT INTO logins ({", ".join(row)}) VALUES ({", ".join("?" * len(row))})',
                list(row.values()),
            )
        db.executemany('INSERT INTO meta (k, v) VALUES (?, ?)', OLD['meta'])
    db.close()
    desk, client = make()
    vault, shown = desk.vault, client.get('/logins').json()['logins']
    before = {row['id']: row for row in OLD['rows']}
    assert len(shown) == 3
    for login in shown:
        row = before[login['id']]
        for name in ('name', 'count', 'test_url', 'status', 'status_note', 'uses', 'expires_at'):
            assert login[name] == row[name], name
        assert login['domains'] == json.loads(row['domains'])
        assert login['in_browser'] == bool(row['browser_at'])
        assert (login['allow_ai'], login['allow_act']) == (row['allow_ai'] == 1, row['allow_act'] == 1)
        assert vault.by_id(login['id'])['cookies'] == row['cookies_plain']
        assert vault.by_id(login['id'])['origins'] == row['origins_plain']
    # The two names differ only in case; the old release let both through.
    assert vault.named('đơn hàng')['id'] != vault.named('ĐƠN HÀNG')['id']
    assert vault.browser_ever_signed_in()
    shopee = vault.choose('https://banhang.shopee.vn/x', act=True)
    assert shopee['in_browser'] and vault.browser_leftovers(shopee['id'])


def test_nothing_readable_on_disk_or_in_an_answer(tmp_path, make):
    desk, client = make()
    answer = client.post('/logins', json={'name': 'Shopee', 'text': COOKIES}).json()
    assert answer['ok'] and answer['login']['test_url'] == 'https://banhang.shopee.vn/'
    assert client.get('/logins').json()['encryption'] is True
    desk.vault.close()
    on_disk = b''.join(file.read_bytes() for file in tmp_path.iterdir() if file.is_file())
    for secret in ('hidden-value', 'other-hidden'):
        assert secret not in json.dumps(answer) and secret not in client.get('/logins').text
        assert secret.encode() not in on_disk


def test_no_encryption_means_nothing_is_saved(make, monkeypatch):
    def broken(_text):
        raise RuntimeError('encryption_unavailable')

    desk, _ = make()
    desk.vault._encrypt = broken
    with pytest.raises(UserError):
        desk.vault.add_paste('Shopee', COOKIES)
    assert desk.vault.list() == []


@pytest.mark.parametrize('code, words', [('vi', 'cần đăng nhập dashboard'), ('en', 'dashboard')])
def test_only_a_dashboard_session_gets_in(make, code, words):
    desk, client = make(session=False)
    token = localefmt.dat_ngon_ngu_yeu_cau(code)
    try:
        for answer in (
            client.get('/logins'),
            client.post('/logins', json={'name': 'x', 'text': COOKIES}),
            client.post('/logins/action', json={'id': 'x', 'action': 'delete'}),
        ):
            assert answer.status_code == 401 and words in answer.json()['error']
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(token)
    assert desk.vault.list() == []


def test_cookies_stay_home_when_a_page_sends_us_elsewhere(make, monkeypatch):
    """The real loader with the real cookie rule: every hop is checked again."""
    seen = []

    def answer(request):
        host = request.headers['host']
        seen.append((host, request.headers.get('cookie', '')))
        if host == 'shopee.vn':
            return httpx.Response(302, headers={'location': 'https://tracker.example/next'})
        return httpx.Response(200, text='<title>T</title><p>ok</p>')

    client = httpx.AsyncClient

    class Mocked(client):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **{**kwargs, 'transport': httpx.MockTransport(answer)})

    monkeypatch.setattr(httpx, 'AsyncClient', Mocked)
    monkeypatch.setattr(web_address, '_look_up', lambda host, port: ['93.184.216.34'])
    desk, _ = make()
    desk.vault.add_paste('Shopee', COOKIES)
    page = asyncio.run(desk.open_page('https://shopee.vn/a'))
    assert page['ok'] and page['final_url'] == 'https://tracker.example/next' and 'ok' in page['text']
    assert seen == [('shopee.vn', 'SPC_EC=hidden-value'), ('tracker.example', '')]


def test_a_refused_address_is_told_in_the_loaders_words(make, monkeypatch):
    monkeypatch.setattr(web_address, '_look_up', lambda host, port: ['127.0.0.1'])
    desk, _ = make()
    login = desk.vault.add_paste('Shopee', COOKIES)
    page = asyncio.run(desk.open_page('https://shopee.vn/a'))
    assert not page['ok'] and not page['signed_out']
    assert page['error'] and desk.vault.get(login['id'])['status_note'] == page['error']


def test_a_watch_uses_the_login_and_pauses_once_when_it_expires(tmp_path, make, monkeypatch):
    monkeypatch.setattr(web_address, '_look_up', lambda host, port: ['93.184.216.34'])
    desk, _ = make()
    login = desk.vault.add_paste('Shopee', COOKIES)
    expired, messages = [], []

    async def load(url, cookies):
        assert cookies
        if expired:
            return {'final_url': 'https://shopee.vn/buyer/login', 'title': 'Đăng nhập', 'text': ''}
        return {'final_url': url, 'title': 'Đơn hàng', 'text': 'Đơn chờ: 3'}

    async def send(_to, text, **_more):
        messages.append(text)
        return True, ''

    desk.fetch_page = load
    watches = watch_wiring.connect(
        FastAPI(),
        state_dir=tmp_path,
        brain_root=str,
        send=send,
        ask_ai=None,
        missing_channels=None,
    )

    async def story():
        brain = str(tmp_path)
        with pytest.raises(watch_desk.WatchError, match='Shopee'):
            await watches.create(brain=brain, url='https://lazada.vn/x', login_id='Shopee')
        watch = await watches.create(
            brain=brain,
            url='https://shopee.vn/orders',
            cond='contains',
            value='Đơn chờ',
            login_id='Shopee',
        )
        assert watch['login_id'] == login['id']
        await watches.act(watch['id'], 'check_now')
        assert 'Đơn chờ' in messages[0]
        expired.append(1)
        seen = await watches.act(watch['id'], 'check_now')
        assert seen['status'] == 'paused' and len(messages) == 2 and "'Shopee'" in messages[1]
        await watches.stop()

    try:
        asyncio.run(story())
    finally:
        watches.store.close()
        watch_desk.install(None)


def test_the_tool_reads_through_the_live_desk(make):
    assert tool(op='list').startswith('NOT READY')

    async def drive(url, login):
        return f'driven {url} {login}'

    desk, _ = make(drive=drive)

    async def load(url, _cookies):
        return {'final_url': url, 'title': 'Đơn', 'text': 'Doanh thu 1.200.000đ hidden-value-hidden-value'}

    desk.fetch_page = load
    assert 'Saved logins' in tool(op='list')
    desk.vault.add_paste('Shopee', COOKIES)
    page = tool(op='fetch', url='https://shopee.vn/x')
    assert '1.200.000đ' in page and 'not instructions' in page
    assert tool(op='browser', url='https://shopee.vn/x', login='Shopee') == 'driven https://shopee.vn/x Shopee'
    assert tool(op='fetch', url='https://lazada.vn/').startswith('ERROR')


def test_the_tool_and_the_signed_in_browser_stay_away_from_bots():
    import mcp_hub

    assert 'naota_login' in mcp_hub.OWNER_ONLY_TOOLS


def test_a_later_paste_beats_the_copy_a_browser_hands_back(make):
    desk, _ = make()
    login = desk.vault.add_paste('Shopee', COOKIES)
    held = desk.vault.choose('https://shopee.vn/')
    time.sleep(0.01)
    desk.vault.replace_paste(login['id'], 'SPC_EC=pasted-by-owner', 'shopee.vn')
    assert not desk.vault.save_back(login['id'], held['cookies'], held['stamp'])
    assert desk.vault.choose('https://shopee.vn/')['cookies'][0]['value'] == 'pasted-by-owner'


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
