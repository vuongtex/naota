"""Browser page (spec docs/dev/2026-12-trinh-duyet-tren-naota-spec.txt;
server/browser_panel.py, server/browser_downloads.py, server/routes/browser.py,
the browser half of server/login_vault.py).

A real Chromium runs on the Naota machine and its picture streams to the
dashboard. These tests keep, without a browser: what the address bar may open,
the page size per mode, the addresses a page can never reach, the frame flow
(one frame out at a time, every frame Chromium sent acked so the stream never
stops), the cookie hand-over with the Cookies vault, downloads that only ever
delete under attachments/browser/, and the rule that every endpoint needs a real
dashboard sign-in. test_browser_panel_smoke.py runs a real Chromium when one is
installed.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import asyncio
import base64
import json
import os
import struct
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import browser_downloads as bd
import browser_panel as bp
import localefmt
import login_vault as lv
from routes import browser as rb

GOOGLE = bp.DEFAULT_SEARCH


# == address bar ==


def test_address_bar_opens_sites_and_searches_the_rest() -> None:
    assert bp.normalize_address('shopee.vn', GOOGLE) == 'https://shopee.vn'
    assert (
        bp.normalize_address('banhang.shopee.vn/portal?x=1', GOOGLE)
        == 'https://banhang.shopee.vn/portal?x=1'
    )
    assert bp.normalize_address('localhost:3000', GOOGLE) == 'http://localhost:3000'
    assert bp.normalize_address('192.168.1.5:8080/a', GOOGLE) == 'http://192.168.1.5:8080/a'
    assert bp.normalize_address('https://a.vn/x', GOOGLE) == 'https://a.vn/x'
    assert bp.normalize_address('about:blank', GOOGLE) == 'about:blank'
    search_url = bp.normalize_address('giá vàng hôm nay', GOOGLE)
    assert (
        search_url.startswith('https://www.google.com/search?q=')
        and 'gi%C3%A1+v%C3%A0ng' in search_url
    )
    assert bp.normalize_address('', GOOGLE) == ''


def test_address_bar_refuses_schemes_that_reach_the_server_or_run_script() -> None:
    for bad in (
        'file:///etc/passwd',
        'javascript:alert(1)',
        'chrome://settings',
        'data:text/html,<b>x</b>',
        'view-source:https://a.vn',
        'ftp://a.vn/x',
        'http://',
        'x' * (bp.MAX_URL + 1),
    ):
        assert bp.normalize_address(bad, GOOGLE) == '', bad


def test_search_engine_comes_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv('NAOTA_BROWSER_SEARCH', 'https://duckduckgo.com/?q=%s')
    assert bp.search_template() == 'https://duckduckgo.com/?q=%s'
    monkeypatch.setenv('NAOTA_BROWSER_SEARCH', 'file:///x?%s')  # not http(s): the default stays
    assert bp.search_template() == GOOGLE
    monkeypatch.setenv('NAOTA_BROWSER_SEARCH', 'https://no-placeholder.example/')
    assert bp.search_template() == GOOGLE


def test_limits_from_the_environment(monkeypatch) -> None:
    assert bp.max_tabs() == 6 and bp.idle_minutes() == 10
    monkeypatch.setenv('NAOTA_BROWSER_MAX_TABS', '99')
    monkeypatch.setenv('NAOTA_BROWSER_IDLE_MIN', 'abc')
    assert 1 <= bp.max_tabs() < 99 and bp.idle_minutes() == 10
    monkeypatch.setenv('NAOTA_BROWSER', '0')
    assert not bp.enabled()


# == page size per mode ==


def test_viewport_desktop_phone_and_mobile_modes() -> None:
    assert bp.viewport_for(1200, 700, 2, 'desktop', False) == {
        'width': 1200,
        'height': 700,
        'deviceScaleFactor': 1,
        'mobile': False,
    }
    view = bp.viewport_for(390, 700, 3, 'desktop', True)
    assert (
        view['width'] == bp.PHONE_DESKTOP_WIDTH
        and not view['mobile']
        and view['deviceScaleFactor'] == 1
    )
    assert abs(view['height'] - bp.PHONE_DESKTOP_WIDTH * 700 / 390) < 2
    assert bp.viewport_for(390, 700, 3, 'mobile', True) == {
        'width': 390,
        'height': 700,
        'deviceScaleFactor': 2.0,
        'mobile': True,
    }
    assert bp.viewport_for(1200, 700, 1, 'mobile', False)['width'] == 412
    clamped = bp.viewport_for('x', None, -5, 'desktop', False)
    assert clamped['width'] == 1280 and clamped['height'] == 800
    assert bp.viewport_for(99999, 1, 1, 'desktop', False)['width'] == 3840


# == blocked addresses ==


def test_pages_cannot_reach_naota_or_cloud_metadata() -> None:
    pats = [rule['urlPattern'] for rule in bp.block_patterns(8765)]
    assert '*://127.*:8765/*' in pats and '*://localhost:8765/*' in pats and '*://*:8765/*' in pats
    assert '*://169.254.169.254/*' in pats and '*://metadata.google.internal/*' in pats
    assert all(rule['requestStage'] == 'Request' for rule in bp.block_patterns(8765))
    assert not any(':3000' in rule for rule in pats)
    assert '*://*:443/*' not in [rule['urlPattern'] for rule in bp.block_patterns(443)]


# == frames ==


def _parse(packet: bytes):
    length = struct.unpack('>I', packet[:4])[0]
    return json.loads(packet[4 : 4 + length]), packet[4 + length :]


def test_frame_packet_round_trips() -> None:
    header, jpeg = _parse(bp.frame_packet({'seq': 3, 'tab': 't1', 'w': 800}, b'\xff\xd8JPEG'))
    assert header == {'seq': 3, 'tab': 't1', 'w': 800} and jpeg == b'\xff\xd8JPEG'


class FakeConn:
    def __init__(self) -> None:
        self.calls = []

    async def call_quiet(self, method, params=None, session=''):
        self.calls.append((method, (params or {}).get('sessionId'), session))
        return {}

    async def call(self, method, params=None, session=''):
        return await self.call_quiet(method, params, session)

    def acks(self):
        return [
            sid for call_method, sid, _ in self.calls if call_method == 'Page.screencastFrameAck'
        ]


def _panel_with_fake(tmp_path):
    panel = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765))
    conn = FakeConn()
    panel._run = bp._Run(
        proc=None,
        conn=conn,
        context='ctx',
        profile=tmp_path,
        download_dir=tmp_path,
        kind='test',
        agents={},
    )
    tab = bp.Tab(id='t1', session='S1', casting=True)
    panel._tabs = {'t1': tab}
    panel._active = 't1'
    viewer = bp.Viewer()
    panel._viewer = viewer
    return panel, conn, tab, viewer


def _frame(sid):
    return {
        'sessionId': sid,
        'data': base64.b64encode(b'jpg%d' % sid).decode(),
        'metadata': {'deviceWidth': 800, 'deviceHeight': 600, 'offsetTop': 0, 'pageScaleFactor': 1},
    }


def _drain(viewer):
    out = []
    while not viewer.outbox.empty():
        out.append(viewer.outbox.get_nowait())
    return out


def test_one_frame_in_flight_newest_waits_and_every_frame_is_acked(tmp_path) -> None:
    async def run() -> None:
        panel, conn, tab, viewer = _panel_with_fake(tmp_path)
        assert panel._on_frame(tab, _frame(1)) is None  # goes straight out
        sent = _drain(viewer)
        assert len(sent) == 1 and _parse(sent[0])[0]['seq'] == 1 and _parse(sent[0])[1] == b'jpg1'
        assert panel._on_frame(tab, _frame(2)) is None  # held: one frame travels at a time
        res = panel._on_frame(tab, _frame(3))  # replaces 2, which is acked at once
        await res
        assert conn.acks() == [2] and not _drain(viewer)
        await panel._ack(1)  # dashboard drew 1: ack it, send 3
        assert conn.acks() == [2, 1]
        sent = _drain(viewer)
        assert len(sent) == 1 and _parse(sent[0])[1] == b'jpg3' and _parse(sent[0])[0]['seq'] == 2
        await panel._ack(99)  # a stale or forged seq does nothing
        assert conn.acks() == [2, 1]
        await panel._ack(2)
        assert conn.acks() == [2, 1, 3] and panel._cast.pending is None and panel._cast.held is None

    asyncio.run(run())


def test_held_frame_of_a_tab_no_longer_shown_is_acked_not_sent(
    tmp_path,
) -> None:
    async def run() -> None:
        panel, conn, tab, viewer = _panel_with_fake(tmp_path)
        panel._on_frame(tab, _frame(1))
        panel._on_frame(tab, _frame(2))
        _drain(viewer)
        panel._active = 't2'  # the owner switched tabs meanwhile
        await panel._ack(1)
        assert conn.acks() == [1, 2] and not _drain(viewer)

    asyncio.run(run())


def test_frames_nobody_wants_are_acked_and_the_stream_stops(tmp_path) -> None:
    async def run() -> None:
        panel, conn, tab, viewer = _panel_with_fake(tmp_path)
        viewer.paused = True  # dashboard hidden
        await panel._on_frame(tab, _frame(7))
        assert conn.acks() == [7] and not _drain(viewer)
        panel._viewer = None
        viewer.paused = False
        await panel._on_frame(tab, _frame(8))
        assert (
            conn.acks() == [7, 8]
            and ('Page.stopScreencast', None, 'S1') in conn.calls
            and not tab.casting
        )

    asyncio.run(run())


def test_a_viewer_that_stops_reading_is_dropped() -> None:
    viewer = bp.Viewer()
    for idx in range(400):
        viewer.send({'i': idx})
    assert viewer.gone and viewer.outbox.qsize() <= 302


# == user agent ==


def test_user_agent_does_not_say_headless() -> None:
    ua = bp.user_agents(
        'Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/131.0.6778.33 Safari/537.36',
        'HeadlessChrome/131.0.6778.33',
        'linux',
    )
    assert 'Headless' not in ua['desktop'][0] and 'Chrome/131' in ua['desktop'][0]
    assert 'Android' in ua['mobile'][0] and ua['mobile'][1]['mobile'] is True
    assert bp.accept_language('vi') == 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7'
    assert bp.accept_language('en') == 'en-US,en;q=0.9'


# == cookies <-> vault ==


def test_site_of_groups_hosts_into_one_sign_in() -> None:
    assert lv.site_of('banhang.shopee.vn') == 'shopee.vn'
    assert lv.site_of('.shopee.vn') == 'shopee.vn'
    assert lv.site_of('shop.abc.com.vn') == 'abc.com.vn'
    assert lv.site_of('www.bbc.co.uk') == 'bbc.co.uk'
    assert lv.site_of('a.b.example.com') == 'example.com'
    assert lv.site_of('127.0.0.1') == '127.0.0.1' and lv.site_of('localhost') == 'localhost'


def test_cookies_from_the_browser_skip_expired_and_partitioned() -> None:
    now = time.time()
    raw = [
        {
            'name': 'sid',
            'value': 'v1',
            'domain': '.shopee.vn',
            'path': '/',
            'expires': now + 3600,
            'httpOnly': True,
            'secure': True,
            'session': False,
            'sameSite': 'None',
            'size': 5,
            'priority': 'Medium',
        },
        {
            'name': 'old',
            'value': 'x',
            'domain': 'shopee.vn',
            'path': '/',
            'expires': now - 10,
            'session': False,
        },
        {
            'name': 'embed',
            'value': 'y',
            'domain': 'ads.example',
            'path': '/',
            'expires': -1,
            'session': True,
            'partitionKey': {'topLevelSite': 'https://shopee.vn'},
        },
        {
            'name': 'tmp',
            'value': 'z',
            'domain': 'banhang.shopee.vn',
            'path': '/a',
            'expires': -1,
            'session': True,
        },
    ]
    cookies = lv.from_browser(raw, now)
    assert sorted(cookie['name'] for cookie in cookies) == ['sid', 'tmp']
    assert all('size' not in cookie and 'priority' not in cookie for cookie in cookies)
    assert lv.sites_of(cookies) == ['shopee.vn']


def test_cookies_to_the_browser_keep_host_only_cookies_host_only() -> None:
    out = lv.to_browser(
        [
            {
                'name': 'a',
                'value': '1',
                'domain': '.shopee.vn',
                'path': '/',
                'expires': time.time() + 99,
                'secure': True,
                'httpOnly': True,
                'sameSite': 'None',
            },
            {
                'name': 'b',
                'value': '2',
                'domain': 'banhang.shopee.vn',
                'path': '/x',
                'expires': -1,
                'sameSite': 'None',
            },
        ]
    )
    first, b = out
    assert first['domain'] == '.shopee.vn' and 'url' not in first and first['expires'] > 0
    assert b['url'] == 'https://banhang.shopee.vn/x' and 'domain' not in b and 'expires' not in b
    assert b['sameSite'] == 'Lax'  # None without Secure would be refused


def _vault(tmp_path):
    return lv.LoginVault(lv.LoginVaultDeps(state_dir=lambda: tmp_path, has_session=lambda r: True))


def test_saving_from_the_browser_creates_and_updates_a_sign_in(tmp_path) -> None:
    vault = _vault(tmp_path)
    cookies = lv.from_browser(
        [
            {
                'name': 'sid',
                'value': 'SECRET',
                'domain': '.shopee.vn',
                'path': '/',
                'expires': time.time() + 3600,
                'session': False,
                'secure': True,
            }
        ]
    )
    login_row = vault.create_from_cookies('', cookies, 'https://banhang.shopee.vn/')
    assert (
        login_row['name'] == 'shopee.vn'
        and login_row['count'] == 1
        and 'SECRET' not in json.dumps(login_row)
    )
    assert 'SECRET' not in vault.store.get(login_row['id'])['cookies_enc']
    ck2 = cookies + lv.from_browser(
        [{'name': 'two', 'value': '2', 'domain': 'shopee.vn', 'path': '/', 'session': True}]
    )
    lg2 = vault.replace_from_cookies(login_row['id'], ck2)
    assert lg2['count'] == 2 and lg2['id'] == login_row['id']
    with pytest.raises(lv.VaultError):
        vault.create_from_cookies('x', [])  # nothing signed in yet
    with pytest.raises(lv.VaultError):
        vault.replace_from_cookies('nope', cookies)
    vault.store.close()


def test_preload_picks_one_sign_in_per_site_even_when_the_ai_switch_is_off(
    tmp_path,
) -> None:
    vault = _vault(tmp_path)
    cookies = lv.from_browser(
        [{'name': 'sid', 'value': '1', 'domain': '.shopee.vn', 'path': '/', 'session': True}]
    )
    first = vault.create_from_cookies('A', cookies)
    b = vault.create_from_cookies('B', cookies)
    vault.store.update(first['id'], status='ok', allow_ai=0)
    vault.store.update(b['id'], status='expired')
    picked = vault.pick_per_site()
    assert list(picked) == ['shopee.vn'] and picked['shopee.vn'][0]['id'] == first['id']
    vault.store.close()


class JarConn(FakeConn):
    """A fake browser with a cookie jar: Storage.setCookies fills it,
    Storage.getCookies reads it."""

    def __init__(self) -> None:
        super().__init__()
        self.jar = []

    async def call_quiet(self, method, params=None, session=''):
        if method == 'Storage.setCookies':
            for incoming in params['cookies']:
                dom = incoming.get('domain') or incoming['url'].split('/')[2]
                self.jar = [
                    cookie
                    for cookie in self.jar
                    if (cookie['name'], cookie['domain']) != (incoming['name'], dom)
                ]
                self.jar.append(
                    {
                        'name': incoming['name'],
                        'value': incoming['value'],
                        'domain': dom,
                        'path': incoming.get('path', '/'),
                        'session': True,
                        'secure': incoming.get('secure', False),
                    }
                )
            return {}
        if method == 'Storage.getCookies':
            return {'cookies': [dict(cookie) for cookie in self.jar]}
        return await super().call_quiet(method, params, session)


def _cookie(name, value, domain):
    return {
        'name': name,
        'value': value,
        'domain': domain,
        'path': '/',
        'session': True,
        'secure': True,
    }


def _stored(vault, lid):
    return {
        (cookie['name'], cookie['domain']): cookie['value']
        for cookie in lv._decrypt(vault.store.get(lid)['cookies_enc'])
    }


def test_each_site_gets_only_its_own_sign_in_and_saving_back_keeps_the_other_sites(
    tmp_path,
) -> None:
    """Shop 1 holds shopee.vn; Shop 2 holds shopee.vn and zalo.me. Shopee is picked
    from Shop 1, so Shop 2's Shopee cookie must not reach the browser, and
    saving back must neither give Shop 1 Shop 2's session nor strip Shop 2 of
    the site it was not linked for."""
    vault = _vault(tmp_path)
    one = vault.create_from_cookies(
        'Shop 1', lv.from_browser([_cookie('SPC_EC', 'SHOP1', '.shopee.vn')])
    )
    two = vault.create_from_cookies(
        'Shop 2',
        lv.from_browser(
            [_cookie('SPC_EC', 'SHOP2', '.shopee.vn'), _cookie('zpw', 'Z2', '.zalo.me')]
        ),
    )
    vault.store.update(one['id'], status='ok')
    panel = bp.BrowserPanel(
        bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765, vault=lambda: vault)
    )
    conn = JarConn()
    panel._run = bp._Run(
        proc=None,
        conn=conn,
        context='ctx',
        profile=tmp_path,
        download_dir=tmp_path,
        kind='test',
        agents={},
    )
    asyncio.run(panel._preload_logins())
    jar = {(cookie['name'], cookie['domain']): cookie['value'] for cookie in conn.jar}
    assert jar == {('SPC_EC', '.shopee.vn'): 'SHOP1', ('zpw', '.zalo.me'): 'Z2'}
    assert (
        panel._site_login['shopee.vn']['id'] == one['id']
        and panel._site_login['zalo.me']['id'] == two['id']
    )

    panel._site_state = {'shopee.vn': 'in', 'zalo.me': 'in'}  # both browsed signed in
    for cookie in conn.jar:
        cookie['value'] += '-renewed'
    assert asyncio.run(panel._save_back()) == 2
    assert _stored(vault, one['id']) == {('SPC_EC', '.shopee.vn'): 'SHOP1-renewed'}
    assert _stored(vault, two['id']) == {
        ('SPC_EC', '.shopee.vn'): 'SHOP2',
        ('zpw', '.zalo.me'): 'Z2-renewed',
    }

    vault.replace_from_cookies(
        two['id'], lv.from_browser([_cookie('zpw', 'Z3', '.zalo.me')]), {'zalo.me'}
    )
    assert _stored(vault, two['id']) == {
        ('SPC_EC', '.shopee.vn'): 'SHOP2',
        ('zpw', '.zalo.me'): 'Z3',
    }
    assert vault.store.get(two['id'])['count'] == 2
    with pytest.raises(lv.VaultError):
        vault.replace_from_cookies(two['id'], [], {'shopee.vn'})
    assert _stored(vault, two['id']) == {
        ('SPC_EC', '.shopee.vn'): 'SHOP2',
        ('zpw', '.zalo.me'): 'Z3',
    }
    vault.store.close()


def test_a_merge_over_the_cookie_limit_never_drops_another_sites_cookies(
    tmp_path,
) -> None:
    """A sign-in close to the limit: Update refuses with a clear reason, and the
    save on stop keeps the stored copy, rather than cutting cookies of a site
    the owner did not choose."""
    vault = _vault(tmp_path)
    big = [_cookie(f'c{idx}', 'v', '.big.vn') for idx in range(lv.MAX_COOKIES - 10)]
    login_row = vault.create_from_cookies(
        'Big', lv.from_browser(big + [_cookie('sid', 'OLD', '.shopee.vn')])
    )
    before = _stored(vault, login_row['id'])
    fresh = lv.from_browser([_cookie(f's{idx}', 'NEW', '.shopee.vn') for idx in range(20)])
    with pytest.raises(lv.VaultError) as err:
        vault.replace_from_cookies(login_row['id'], fresh, {'shopee.vn'})
    assert str(lv.MAX_COOKIES) in str(err.value)
    assert vault.save_browser_cookies(login_row['id'], fresh, {'shopee.vn'}) is False
    assert _stored(vault, login_row['id']) == before
    assert (
        vault.save_browser_cookies(login_row['id'], fresh[:5], {'shopee.vn'}) is True
    )  # under the limit: saved
    after = _stored(vault, login_row['id'])
    assert len(after) == lv.MAX_COOKIES - 5 and after[('s0', '.shopee.vn')] == 'NEW'
    assert ('sid', '.shopee.vn') not in after and after[('c0', '.big.vn')] == 'v'
    vault.store.close()


class _FakeProc:
    pid = 4242

    def __init__(self, argv, **kw) -> None:
        self.argv, self.kw = argv, kw

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


def test_on_windows_the_browser_sits_in_a_job_that_dies_with_naota(tmp_path, monkeypatch) -> None:
    """Windows has no DevTools pipe to close when Naota crashes, so the browser
    goes in a Job object, and every way the browser stops (a failed start, a
    normal stop) closes that job."""
    patch_attr = monkeypatch.setattr
    import winproc

    started, closed = [], []
    patch_attr(bp, '_windows', lambda: True)
    patch_attr(
        bp.subprocess,
        'Popen',
        lambda argv, **kw: started.append(_FakeProc(argv, **kw)) or started[-1],
    )
    patch_attr(winproc, 'job_kill_on_close', lambda proc: ('JOB', proc))
    patch_attr(winproc, 'close_job', lambda job: closed.append(job))
    patch_attr(bp.BrowserPanel, '_kill', staticmethod(lambda proc: None))
    panel = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765))
    proc, profile, downloads, fds, job = panel._spawn('/opt/chrome/chrome')
    assert fds is None and job == ('JOB', proc) and '--remote-debugging-port=0' in proc.argv
    assert proc.kw['creationflags'] & winproc.CREATE_NEW_PROCESS_GROUP
    panel._discard(proc, profile, downloads, job)  # a start that failed
    assert closed == [job] and not profile.exists() and not downloads.exists()

    class _Conn:
        async def close(self) -> None:
            pass

    _, profile, downloads, _, job = panel._spawn('/opt/chrome/chrome')
    run = bp._Run(
        proc=started[-1],
        conn=_Conn(),
        context='ctx',
        profile=profile,
        download_dir=downloads,
        kind='test',
        agents={},
        job=job,
    )
    panel._run = run
    asyncio.run(panel._teardown(run))  # a normal stop
    assert closed[-1] == job and panel._run is None and not profile.exists()


def test_on_windows_a_start_that_fails_before_devtools_is_worded_and_cleaned_up(
    tmp_path, monkeypatch
) -> None:
    """Windows waits for DevToolsActivePort by the clock (a cold first start took
    over ten seconds on a CI runner). A browser that exits first, or never
    writes the port, ends as a worded start_failed with its stderr, the job
    closed and its folders gone, never as a bare CdpError, and the cause itself
    is in the owner's language."""
    patch_attr = monkeypatch.setattr
    import winproc

    closed = []
    patch_attr(bp, '_windows', lambda: True)
    patch_attr(winproc, 'job_kill_on_close', lambda proc: 'JOB')
    patch_attr(winproc, 'close_job', lambda job: closed.append(job))
    patch_attr(bp.BrowserPanel, '_kill', staticmethod(lambda proc: None))
    panel = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765))

    class _Running(_FakeProc):
        def poll(self) -> None:
            return

    cases = (
        (_FakeProc, 30, 'en', 'exited while starting'),
        (_Running, 0.3, 'en', 'no DevTools port'),
        (_FakeProc, 30, 'vi', 'tự tắt khi đang bật'),
        (_Running, 0.3, 'vi', 'chưa mở cổng DevTools'),
    )
    for process_handle_cls, await_for_s, locale, terms in cases:
        built = []

        def fake_popen(argv, _cls=process_handle_cls, **kw):
            built.append(_cls(argv, **kw))
            Path(kw['stderr'].name).parent.joinpath('stderr.txt').write_text(
                "GPU process isn't usable", 'utf-8'
            )
            return built[-1]

        patch_attr(bp.subprocess, 'Popen', fake_popen)
        patch_attr(bp, 'DEVTOOLS_WAIT_S', await_for_s)
        closed.clear()
        t_begin = time.monotonic()
        cred = localefmt.dat_ngon_ngu_yeu_cau(locale)
        try:
            with pytest.raises(bp.PanelError) as failure:
                asyncio.run(panel._launch('/opt/chrome/chrome', 'test'))
        finally:
            localefmt.bo_ngon_ngu_yeu_cau(cred)
        assert failure.value.code == 'start_failed' and terms in str(failure.value), str(
            failure.value
        )
        assert "GPU process isn't usable" in str(failure.value)
        assert closed == ['JOB'] and time.monotonic() - t_begin < 5
        remaining = [
            leftover
            for leftover in tmp_path.rglob('*')
            if leftover.is_dir() and leftover.name.startswith(('profile-', 'downloads-'))
        ]
        assert not remaining, remaining


def test_the_job_helpers_do_nothing_off_windows() -> None:
    import winproc

    if os.name == 'nt':
        pytest.skip('test_winproc_job.py runs the real job on Windows')
    assert winproc.job_kill_on_close(object()) is None
    winproc.close_job(None)
    winproc.close_job(12345)


class SlowNavConn(FakeConn):
    """Page.navigate answers only once `release` is set, like a site that is slow
    to respond."""

    def __init__(self) -> None:
        super().__init__()
        self.release = asyncio.Event()

    async def call(self, method, params=None, session=''):
        if method == 'Page.navigate':
            await self.release.wait()
            return {'errorText': 'net::ERR_NAME_NOT_RESOLVED'}
        return await super().call(method, params, session)


def test_a_slow_page_load_does_not_hold_up_the_next_packets(tmp_path) -> None:
    async def run():
        panel, _, tab, viewer = _panel_with_fake(tmp_path)
        conn = SlowNavConn()
        panel._run.conn = conn
        await asyncio.wait_for(panel.handle(viewer, {'type': 'navigate', 'url': 'shopee.vn'}), 1)
        await asyncio.wait_for(
            panel.handle(viewer, {'type': 'stop'}), 1
        )  # Stop gets through at once
        assert 'Page.stopLoading' in [method for method, _, _ in conn.calls]
        conn.release.set()
        await asyncio.gather(*panel._nav_tasks)
        return [
            method
            for method in _drain(viewer)
            if isinstance(method, dict) and method.get('type') == 'notice'
        ]

    notices = asyncio.run(run())
    assert len(notices) == 1 and 'net::ERR_NAME_NOT_RESOLVED' in notices[0]['message']
    assert notices[0]['message'] != 'net::ERR_NAME_NOT_RESOLVED'  # wrapped in a sentence


# == downloads ==


def _brain(tmp_path):
    root = tmp_path / 'brain'
    day = root / 'attachments' / 'browser' / '2026-12-01'
    day.mkdir(parents=True)
    old = day / 'old.csv'
    old.write_text('a,b\n')
    os.utime(old, (time.time() - 40 * 86400,) * 2)
    (day / 'new.pdf').write_bytes(b'%PDF')
    (day / 'used.png').write_bytes(b'png')
    (root / 'notes').mkdir()
    (root / 'notes' / 'n.md').write_text('Xem ![[used.png]]\n', encoding='utf-8')
    (root / 'attachments' / 'keep.txt').write_text('not a download')
    return root


def test_downloads_listing_marks_files_a_note_uses(tmp_path) -> None:
    root = _brain(tmp_path)
    info = bd.listing(root)
    by_name = {entry['name']: entry for entry in info['files']}
    assert set(by_name) == {'old.csv', 'new.pdf', 'used.png'} and info['scan_complete']
    assert by_name['used.png']['in_use'] and not by_name['new.pdf']['in_use']
    assert by_name['old.csv']['path'] == 'attachments/browser/2026-12-01/old.csv'
    assert bd.downloads_dir(root) == root / 'attachments' / 'browser'


def test_cleanup_plans_by_age_keeps_files_in_use_and_only_narrows(tmp_path) -> None:
    root = _brain(tmp_path)
    plan = bd.cleanup(root, 30)  # dry run by default
    assert [entry['name'] for entry in plan['files']] == ['old.csv'] and 'deleted' not in plan
    assert (root / 'attachments/browser/2026-12-01/old.csv').exists()
    all_plan = bd.cleanup(root, 0)
    assert (
        sorted(entry['name'] for entry in all_plan['files']) == ['new.pdf', 'old.csv']
        and all_plan['kept_in_use'] == 1
    )
    res = bd.cleanup(root, 0, dry_run=False, only=['attachments/browser/2026-12-01/old.csv'])
    assert res['deleted'] == 1
    assert not (root / 'attachments/browser/2026-12-01/old.csv').exists()
    assert (root / 'attachments/browser/2026-12-01/new.pdf').exists()
    assert (root / 'attachments/browser/2026-12-01/used.png').exists()


def test_delete_refuses_anything_outside_the_downloads_folder(tmp_path) -> None:
    root = _brain(tmp_path)
    outside = tmp_path / 'secret.txt'
    outside.write_text('x')
    link = root / 'attachments' / 'browser' / '2026-12-01' / 'link.txt'
    link.symlink_to(outside)
    res = bd.delete_paths(
        root,
        [
            'attachments/keep.txt',
            '../secret.txt',
            str(outside),
            'attachments/browser/../keep.txt',
            'attachments/browser/2026-12-01/link.txt',
            'notes/n.md',
            'attachments/browser/2026-12-01/new.pdf',
        ],
    )
    assert res['deleted'] == ['attachments/browser/2026-12-01/new.pdf']
    assert len(res['refused']) == 6
    assert (
        outside.exists()
        and (root / 'attachments' / 'keep.txt').exists()
        and (root / 'notes/n.md').exists()
    )


def test_an_emptied_date_folder_goes_but_the_downloads_folder_stays(tmp_path) -> None:
    root = tmp_path / 'b'
    day = root / 'attachments' / 'browser' / '2026-11-30'
    day.mkdir(parents=True)
    (day / 'x.bin').write_bytes(b'1')
    bd.delete_paths(root, ['attachments/browser/2026-11-30/x.bin'])
    assert not day.exists() and (root / 'attachments' / 'browser').is_dir()


def test_download_names_are_safe_and_never_overwrite(tmp_path) -> None:
    assert bd.safe_name('../../etc/passwd') == 'passwd'
    assert bd.safe_name('a<b>:c"d|e?.txt') == 'a_b__c_d_e_.txt'
    assert bd.safe_name('..') == 'download' and bd.safe_name('.bashrc') == 'bashrc'
    assert len(bd.safe_name('x' * 400 + '.pdf')) <= bd.MAX_NAME and bd.safe_name(
        'x' * 400 + '.pdf'
    ).endswith('.pdf')
    (tmp_path / 'bao cao.csv').write_text('1')
    assert bd.unique_path(tmp_path, 'bao cao.csv').name == 'bao cao (1).csv'


def test_media_sweeper_keeps_the_downloads_folder(tmp_path) -> None:
    root = _brain(tmp_path)
    kept = bd.kept_dirs(root)
    assert kept == [os.path.abspath(str(root / 'attachments' / 'browser')) + os.sep]
    src = (Path(SERVER) / 'main.py').read_text(encoding='utf-8')
    assert 'browser_downloads.kept_dirs(' in src
    import media_gc

    now = time.time()
    old = now - 90 * 86400
    dl = str(root / 'attachments' / 'browser' / '2026-12-01' / 'old.csv')
    img = str(root / 'attachments' / 'pic.png')
    gone = media_gc.plan_deletions(
        [(dl, 500 * 1024 * 1024, old), (img, 10, old)],
        now,
        30,
        300,
        giu_path=set(kept),
    )
    assert gone == [img]  # neither the age rule nor the size cap touches a download


# == routes ==


def _app(tmp_path, session):
    calls = []
    root = str(_brain(tmp_path))
    deps = rb.BrowserDeps(
        has_session=lambda r: session,
        brain_root=lambda b: root,
        kept_files=lambda root: set(),
        state_dir=lambda: tmp_path,
        naota_port=lambda: 8765,
    )
    app = FastAPI()
    rb.register(app, deps)
    return TestClient(app), calls


def test_every_endpoint_needs_a_dashboard_sign_in(tmp_path) -> None:
    client, _ = _app(tmp_path, session=False)
    for method, url, body in (
        ('get', '/browser/status', None),
        ('post', '/browser/close', {}),
        ('get', '/browser/save-login/preview', None),
        ('post', '/browser/save-login', {}),
        ('get', '/browser/downloads', None),
        ('post', '/browser/downloads/delete', {'paths': ['a']}),
        ('post', '/browser/downloads/cleanup', {}),
        ('post', '/browser/downloads/auto-clean', {}),
    ):
        r = client.request(method.upper(), url, json=body)
        assert r.status_code == 401, url
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect('/ws/browser') as sock:
            sock.receive_text()
    assert exc.value.code == 1008


def test_downloads_routes_list_and_validate(tmp_path) -> None:
    client, _ = _app(tmp_path, session=True)
    r = client.get('/browser/downloads').json()
    assert r['ok'] and r['folder'] == 'attachments/browser' and len(r['files']) == 3
    assert (
        client.post('/browser/downloads/cleanup', json={'older_than_days': -1}).status_code == 400
    )
    assert client.post('/browser/downloads/delete', json={'paths': []}).status_code == 400
    assert client.post('/browser/downloads/auto-clean', json={'days': 7}).status_code == 400
    plan = client.post('/browser/downloads/cleanup', json={'older_than_days': 30}).json()
    assert (
        plan['ok']
        and [entry['name'] for entry in plan['files']] == ['old.csv']
        and 'deleted' not in plan
    )


# == boundaries ==


def test_the_ai_has_no_tool_for_this_browser() -> None:
    """Spec D2: the Browser page is the owner's. The AI keeps its own Playwright
    browser and reaches sign-ins only through the Cookies vault."""
    for name in ('mcp_hub.py', 'tools_registry.py'):
        src_file = Path(SERVER) / name
        if src_file.exists():
            assert 'browser_panel' not in src_file.read_text(encoding='utf-8'), name


def test_pipe_launch_uses_a_trampoline_not_preexec(tmp_path) -> None:
    import cdp_client

    argv, child_read, child_write, parent_read, parent_write = cdp_client.pipe_launch_args(
        '/bin/true', ['--headless']
    )
    try:
        assert argv[1:3] == ['-I', '-S'] and argv[-2:] == ['/bin/true', '--headless']
    finally:
        for fd in (child_read, child_write, parent_read, parent_write):
            os.close(fd)
    assert 'preexec_fn' not in (Path(SERVER) / 'browser_panel.py').read_text(encoding='utf-8')
