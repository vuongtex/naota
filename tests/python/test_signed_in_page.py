"""A sign-in kept in localStorage survives the browser: saved on the Browser page, loaded into the
next browser, renewed, written back. Real Chromium against a local single-page app that signs in the
way many business web apps do: a token in localStorage, cookies only for statistics."""

import _paths, asyncio, http.server, json, threading  # noqa: E401

import pytest

import browser_panel as bp, login_vault as lv, signed_in_page as sp  # noqa: E401

needs_browser = pytest.mark.skipif(not bp.find_executable()[0], reason='no Chromium here')

# Every load renews the token (T1, T2...). The server knows only the newest one, as real sites do.
APP = """<!doctype html><meta charset="utf-8"><title>Report</title><body><script>
document.cookie = 'stats=1; path=/; max-age=9999';
window.signIn = () => { localStorage.setItem('token', 'T1'); location.href = '/report'; };
const token = localStorage.getItem('token');
if (!token) { history.replaceState({}, '', '/login'); document.body.append('please sign in'); }
else fetch('/renew?t=' + token).then(r => r.text()).then(next => {
  if (!next) { localStorage.removeItem('token'); history.replaceState({}, '', '/login'); return; }
  localStorage.setItem('token', next);
  document.body.append('TOTAL 42');
});
</script>"""


class App(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        return None

    def do_GET(self) -> None:
        srv = self.server
        srv.paths.append(self.path)
        body = APP
        if self.path.startswith('/renew'):
            body = ''
            if self.path.endswith(f'=T{srv.newest}'):
                srv.newest += 1
                body = f'T{srv.newest}'
        raw = body.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture
def app():
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), App)
    httpd.newest, httpd.paths = 1, []
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    httpd.url = f'http://127.0.0.1:{httpd.server_address[1]}'
    yield httpd
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def vault(tmp_path, monkeypatch):
    deps = lv.LoginVaultDeps(state_dir=lambda: tmp_path, has_session=lambda r: True)
    kept = lv.LoginVault(deps)
    monkeypatch.setattr(lv, 'current', lambda: kept)
    yield kept
    kept.store.close()


def make_panel(tmp_path, monkeypatch):
    panel = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 1))
    monkeypatch.setattr(bp, 'PANEL', panel)
    return panel


def stored_token(vault, login_id):
    for entry in vault.storage(login_id):
        for item in entry['localStorage']:
            if item['name'] == 'token':
                return item['value']
    return None


# FABi and others: an HttpOnly cookie swapped at every load. Showing a swapped one again ends the
# whole session, for every browser that holds it.
COOKIE_APP = """<!doctype html><meta charset="utf-8"><title>Report</title><body><script>
fetch('/refresh', {method: 'POST'}).then(r => r.text()).then(ok => {
  if (ok) document.body.append('TOTAL 42'); else history.replaceState({}, '', '/login');
});
</script>"""


class CookieApp(App):
    def do_GET(self) -> None:
        self.answer(COOKIE_APP, f's=C{self.server.newest}' if self.path == '/start' else '')

    def do_POST(self) -> None:
        srv, sent = self.server, self.headers.get('Cookie', '')
        if f's=C{srv.newest}' not in sent.split('; '):
            srv.newest = 'ended'
            self.answer('')
            return
        srv.newest += 1
        self.answer('ok', f's=C{srv.newest}')

    def answer(self, body: str, cookie: str = '') -> None:
        raw = body.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        if cookie:
            self.send_header('Set-Cookie', cookie + '; HttpOnly; Path=/; Max-Age=9999')
        self.end_headers()
        self.wfile.write(raw)


TOTAL_SHOWN = "document.body && document.body.innerText.includes('TOTAL 42')"


@needs_browser
def test_a_localstorage_sign_in_outlives_the_browser(tmp_path, monkeypatch, app, vault, capsys):
    async def drive() -> None:
        panel = make_panel(tmp_path, monkeypatch)
        await panel.ensure_started()
        page = sp.Page(panel)
        try:
            await page.goto(app.url + '/report')
            with pytest.raises(sp.SignedOut):
                await page.wait_for(TOTAL_SHOWN, 10)
            await page.evaluate('signIn()')
            for _ in range(50):
                await asyncio.sleep(0.1)
                if app.newest == 2 and not page._tab.loading:
                    break
            await page.wait_for(TOTAL_SHOWN, 10)
            view = await panel.save_login('', [], '', 'Shop')
        finally:
            await panel.stop('manual')
        assert stored_token(vault, view['id']) == 'T2'
        assert 'T2' not in json.dumps(view)
        assert 'T2' not in vault.store.get(view['id'])['origins_enc']

        # The owner's browser is closed. Two script runs in a row: the second one works only if
        # the token renewed by the first was written back.
        asked_before = len(app.paths)
        for renewed in ('T3', 'T4'):
            async with sp.opened(app.url + '/report', 'Shop') as reading:
                assert await reading.wait_for(TOTAL_SHOWN, 10)
            assert stored_token(vault, view['id']) == renewed
        # The hidden pages that fill and read localStorage never reach the site.
        assert '/' not in app.paths[asked_before:]
        assert vault.view(vault.store.get(view['id']))['status'] == 'ok'

        # Session ended by the site: reported, marked, and the vault keeps its copy.
        app.newest = 99
        with pytest.raises(sp.SignedOut):
            async with sp.opened(app.url + '/report', 'Shop') as reading:
                await reading.wait_for(TOTAL_SHOWN, 10)
        assert vault.store.get(view['id'])['status'] == 'signed_out'
        assert stored_token(vault, view['id']) == 'T4'

        # "Sign in again" starts from a clean page even though the vault still holds the old copy.
        panel = make_panel(tmp_path, monkeypatch)
        await panel.ensure_started()
        try:
            await panel.open_for_login(app.url + '/report', view['id'], True)
            left = await panel._read_storage({'127.0.0.1'}, view['id'])
            assert [entry['localStorage'] for entry in left] == [[]]
        finally:
            await panel.stop('manual')

    asyncio.run(asyncio.wait_for(drive(), 120))
    assert not list((tmp_path / 'signed-in-page' / 'browser-panel').iterdir())
    logged = capsys.readouterr()
    assert 'T2' not in logged.err + logged.out


@needs_browser
def test_a_script_run_and_the_open_browser_page_share_one_session(
    tmp_path, monkeypatch, app, vault
):
    app.RequestHandlerClass = CookieApp

    async def drive() -> None:
        panel = make_panel(tmp_path, monkeypatch)
        await panel.ensure_started()
        owner = sp.Page(panel)
        try:
            await owner.goto(app.url + '/start')
            assert await owner.wait_for(TOTAL_SHOWN, 10)
            login_id = (await panel.save_login('', [], '', 'Shop'))['id']
            # The owner's browser stays open the whole time, used between and after the runs.
            for _ in range(2):
                async with sp.opened(app.url + '/report', 'Shop') as reading:
                    assert await reading.wait_for(TOTAL_SHOWN, 10)
                await owner.goto(app.url + '/report')
                assert await owner.wait_for(TOTAL_SHOWN, 10)
            async with sp.opened(app.url + '/report', 'Shop') as reading:
                assert await reading.wait_for(TOTAL_SHOWN, 10)
                # Opened or closed in the middle of a run, the browser waits: it would load, or
                # write back, the session the run is about to replace.
                closing = asyncio.create_task(panel.stop('manual'))
                await asyncio.sleep(0.3)
                assert not closing.done()
            await closing
            assert [c['value'] for c in vault.cookies(login_id)] == [f'C{app.newest}']
        finally:
            await panel.stop('manual')

    asyncio.run(asyncio.wait_for(drive(), 120))


@needs_browser
def test_an_https_origin_is_filled_and_read_without_reaching_the_site(tmp_path, monkeypatch):
    """`.invalid` never resolves, so this passes only because Naota answers the page itself."""

    async def drive() -> None:
        panel = make_panel(tmp_path, monkeypatch)
        monkeypatch.setattr(lv, 'current', lambda: None)
        await panel.ensure_started()
        try:
            await panel._put_storage([entry('https://app.shop.invalid', t='S1')])
            assert await panel._on_origin('https://app.shop.invalid', 'localStorage.t') == 'S1'
            assert await panel._on_origin('https://other.invalid', 'localStorage.length') == 0
            assert len(panel._tabs) == 1  # hidden pages never show up as tabs
        finally:
            await panel.stop('manual')

    asyncio.run(asyncio.wait_for(drive(), 60))


def test_a_sign_in_naota_may_not_use_is_refused(tmp_path, monkeypatch, vault) -> None:
    make_panel(tmp_path, monkeypatch)
    jar = [{'name': 'a', 'value': '1', 'domain': 'x.vn', 'path': '/'}]
    view = vault.create_from_cookies('X', jar)
    vault.store.update(view['id'], allow_ai=0)

    async def drive() -> None:
        async with sp.opened('https://x.vn/', 'X'):
            raise AssertionError('opened anyway')

    with pytest.raises(sp.ReadError):
        asyncio.run(drive())


def entry(origin, **items):
    pairs = [{'name': name, 'value': value} for name, value in items.items()]
    return {'origin': origin, 'localStorage': pairs}


def test_storage_is_merged_per_site_and_an_empty_read_loses_nothing(vault) -> None:
    jar = [
        {'name': 'a', 'value': '1', 'domain': 'x.vn', 'path': '/'},
        {'name': 'b', 'value': '1', 'domain': 'y.vn', 'path': '/'},
    ]
    both = [entry('https://app.x.vn', t='X1'), entry('https://y.vn', t='Y1')]
    login = vault.create_from_cookies('XY', jar, '', both)['id']

    vault.save_browser_cookies(login, jar[:1], {'x.vn'}, [entry('https://app.x.vn')])
    assert sorted(o['origin'] for o in vault.storage(login)) == ['https://app.x.vn', 'https://y.vn']

    vault.save_browser_cookies(login, jar[:1], {'x.vn'}, [entry('https://app.x.vn', t='X2')])
    vault.replace_from_cookies(login, jar[1:], {'y.vn'}, [entry('https://y.vn', t='Y2')])
    held = {o['origin']: o['localStorage'][0]['value'] for o in vault.storage(login)}
    assert held == {'https://app.x.vn': 'X2', 'https://y.vn': 'Y2'}


def test_page_caches_are_left_out_and_odd_text_survives(vault) -> None:
    jar = [{'name': 'a', 'value': '1', 'domain': 'x.vn', 'path': '/'}]
    big = 'z' * (lv.MAX_STORAGE_VALUE + 1)
    login = vault.create_from_cookies('X', jar, '', [entry('https://x.vn', cache=big, t='\ud800')])
    assert vault.storage(login['id']) == [entry('https://x.vn', t='\ud800')]


def test_a_single_page_app_that_moves_to_its_sign_in_screen_counts_as_signed_out(tmp_path) -> None:
    panel = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 1))
    tab = bp.Tab(id='t', url='https://app.x.vn/report')
    panel._site_state['x.vn'] = 'in'
    panel._on_same_document(tab, {'frameId': 't', 'url': 'https://app.x.vn/login'}).close()
    assert panel._site_state['x.vn'] == 'out'


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
