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
installed."""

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

GOOGLE_val = bp.DEFAULT_SEARCH


# == address bar ==


def test_addr_value_strip_starts_web_sites_and_lookups_the_remainder() -> None:
    assert bp.normalize_address('shopee.vn', GOOGLE_val) == 'https://shopee.vn'
    assert (
        bp.normalize_address('banhang.shopee.vn/portal?x=1', GOOGLE_val)
        == 'https://banhang.shopee.vn/portal?x=1'
    )
    assert bp.normalize_address('localhost:3000', GOOGLE_val) == 'http://localhost:3000'
    assert bp.normalize_address('192.168.1.5:8080/a', GOOGLE_val) == 'http://192.168.1.5:8080/a'
    assert bp.normalize_address('https://a.vn/x', GOOGLE_val) == 'https://a.vn/x'
    assert bp.normalize_address('about:blank', GOOGLE_val) == 'about:blank'
    que = bp.normalize_address('giá vàng hôm nay', GOOGLE_val)
    assert que.startswith('https://www.google.com/search?q=') and 'gi%C3%A1+v%C3%A0ng' in que
    assert bp.normalize_address('', GOOGLE_val) == ''


def test_addr_value_strip_refuses_schemes_that_touch_the_service_or_execute_program_text() -> None:
    for broken in (
        'file:///etc/passwd',
        'javascript:alert(1)',
        'chrome://settings',
        'data:text/html,<b>x</b>',
        'view-source:https://a.vn',
        'ftp://a.vn/x',
        'http://',
        'x' * (bp.MAX_URL + 1),
    ):
        assert bp.normalize_address(broken, GOOGLE_val) == '', broken


def test_lookup_driver_arrives_from_the_surroundings(monkeypatch) -> None:
    monkeypatch.setenv('NAOTA_BROWSER_SEARCH', 'https://duckduckgo.com/?q=%s')
    assert bp.search_template() == 'https://duckduckgo.com/?q=%s'
    monkeypatch.setenv('NAOTA_BROWSER_SEARCH', 'file:///x?%s')  # not http(s): the default stays
    assert bp.search_template() == GOOGLE_val
    monkeypatch.setenv('NAOTA_BROWSER_SEARCH', 'https://no-placeholder.example/')
    assert bp.search_template() == GOOGLE_val


def test_ceilings_from_the_surroundings(monkeypatch) -> None:
    assert bp.max_tabs() == 6 and bp.idle_minutes() == 10
    monkeypatch.setenv('NAOTA_BROWSER_MAX_TABS', '99')
    monkeypatch.setenv('NAOTA_BROWSER_IDLE_MIN', 'abc')
    assert 1 <= bp.max_tabs() < 99 and bp.idle_minutes() == 10
    monkeypatch.setenv('NAOTA_BROWSER', '0')
    assert not bp.enabled()


# == page size per mode ==


def test_viewport_workstation_handset_and_portable_variants() -> None:
    assert bp.viewport_for(1200, 700, 2, 'desktop', False) == {
        'width': 1200,
        'height': 700,
        'deviceScaleFactor': 1,
        'mobile': False,
    }
    val = bp.viewport_for(390, 700, 3, 'desktop', True)
    assert (
        val['width'] == bp.PHONE_DESKTOP_WIDTH
        and not val['mobile']
        and val['deviceScaleFactor'] == 1
    )
    assert abs(val['height'] - bp.PHONE_DESKTOP_WIDTH * 700 / 390) < 2
    assert bp.viewport_for(390, 700, 3, 'mobile', True) == {
        'width': 390,
        'height': 700,
        'deviceScaleFactor': 2.0,
        'mobile': True,
    }
    assert bp.viewport_for(1200, 700, 1, 'mobile', False)['width'] == 412
    gen_item = bp.viewport_for('x', None, -5, 'desktop', False)
    assert gen_item['width'] == 1280 and gen_item['height'] == 800
    assert bp.viewport_for(99999, 1, 1, 'desktop', False)['width'] == 3840


# == blocked addresses ==


def test_screens_unable_touch_naota_or_remote_descriptor() -> None:
    pats = [pth['urlPattern'] for pth in bp.block_patterns(8765)]
    assert '*://127.*:8765/*' in pats and '*://localhost:8765/*' in pats and '*://*:8765/*' in pats
    assert '*://169.254.169.254/*' in pats and '*://metadata.google.internal/*' in pats
    assert all(pth['requestStage'] == 'Request' for pth in bp.block_patterns(8765))
    assert not any(':3000' in pth for pth in pats)
    assert '*://*:443/*' not in [pth['urlPattern'] for pth in bp.block_patterns(443)]


# == frames ==


def _parse_fn(chunk: bytes):
    num = struct.unpack('>I', chunk[:4])[0]
    return json.loads(chunk[4 : 4 + num]), chunk[4 + num :]


def test_packet_chunk_round_trips() -> None:
    hdr, jpeg = _parse_fn(bp.frame_packet({'seq': 3, 'tab': 't1', 'w': 800}, b'\xff\xd8JPEG'))
    assert hdr == {'seq': 3, 'tab': 't1', 'w': 800} and jpeg == b'\xff\xd8JPEG'


class FakeConn:
    def __init__(self) -> None:
        self.calls = []

    async def call_quiet(self, method, params=None, session=''):
        self.calls.append((method, (params or {}).get('sessionId'), session))
        return {}

    async def call(self, method, params=None, session=''):
        return await self.call_quiet(method, params, session)

    def acks(self):
        return [sess_id for mat, sess_id, _ in self.calls if mat == 'Page.screencastFrameAck']


def _sidebar_with_stub(tmp_path):
    sidebar = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765))
    conn = FakeConn()
    sidebar._run = bp._Run(
        proc=None,
        conn=conn,
        context='ctx',
        profile=tmp_path,
        download_dir=tmp_path,
        kind='test',
        agents={},
    )
    pane = bp.Tab(id='t1', session='S1', casting=True)
    sidebar._tabs = {'t1': pane}
    sidebar._active = 't1'
    watcher = bp.Viewer()
    sidebar._viewer = watcher
    return sidebar, conn, pane, watcher


def _packet(sess_id):
    return {
        'sessionId': sess_id,
        'data': base64.b64encode(b'jpg%d' % sess_id).decode(),
        'metadata': {'deviceWidth': 800, 'deviceHeight': 600, 'offsetTop': 0, 'pageScaleFactor': 1},
    }


def _drain_fn(watcher):
    output = []
    while not watcher.outbox.empty():
        output.append(watcher.outbox.get_nowait())
    return output


def test_single_packet_in_flight_latest_blocks_on_and_every_packet_is_confirmed(tmp_path) -> None:
    async def execute() -> None:
        sidebar, conn, pane, watcher = _sidebar_with_stub(tmp_path)
        assert sidebar._on_frame(pane, _packet(1)) is None  # goes straight out
        dispatched = _drain_fn(watcher)
        assert (
            len(dispatched) == 1
            and _parse_fn(dispatched[0])[0]['seq'] == 1
            and _parse_fn(dispatched[0])[1] == b'jpg1'
        )
        assert sidebar._on_frame(pane, _packet(2)) is None  # held: one frame travels at a time
        resp = sidebar._on_frame(pane, _packet(3))  # replaces 2, which is acked at once
        await resp
        assert conn.acks() == [2] and not _drain_fn(watcher)
        await sidebar._ack(1)  # dashboard drew 1: ack it, send 3
        assert conn.acks() == [2, 1]
        dispatched = _drain_fn(watcher)
        assert (
            len(dispatched) == 1
            and _parse_fn(dispatched[0])[1] == b'jpg3'
            and _parse_fn(dispatched[0])[0]['seq'] == 2
        )
        await sidebar._ack(99)  # a stale or forged seq does nothing
        assert conn.acks() == [2, 1]
        await sidebar._ack(2)
        assert (
            conn.acks() == [2, 1, 3]
            and sidebar._cast.pending is None
            and sidebar._cast.held is None
        )

    asyncio.run(execute())


def test_retained_packet_of_a_pane_no_extended_displayed_is_confirmed_not_dispatched(
    tmp_path,
) -> None:
    async def execute() -> None:
        sidebar, conn, pane, watcher = _sidebar_with_stub(tmp_path)
        sidebar._on_frame(pane, _packet(1))
        sidebar._on_frame(pane, _packet(2))
        _drain_fn(watcher)
        sidebar._active = 't2'  # the owner switched tabs meanwhile
        await sidebar._ack(1)
        assert conn.acks() == [1, 2] and not _drain_fn(watcher)

    asyncio.run(execute())


def test_packets_nobody_wants_are_confirmed_and_the_flow_halts(tmp_path) -> None:
    async def execute() -> None:
        sidebar, conn, pane, watcher = _sidebar_with_stub(tmp_path)
        watcher.paused = True  # dashboard hidden
        await sidebar._on_frame(pane, _packet(7))
        assert conn.acks() == [7] and not _drain_fn(watcher)
        sidebar._viewer = None
        watcher.paused = False
        await sidebar._on_frame(pane, _packet(8))
        assert (
            conn.acks() == [7, 8]
            and ('Page.stopScreencast', None, 'S1') in conn.calls
            and not pane.casting
        )

    asyncio.run(execute())


def test_a_watcher_that_halts_scanning_is_lost() -> None:
    val = bp.Viewer()
    for idx in range(400):
        val.send({'i': idx})
    assert val.gone and val.outbox.qsize() <= 302


# == user agent ==


def test_person_worker_does_not_say_no_ui() -> None:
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


def test_web_site_of_clusters_machines_into_single_auth_in() -> None:
    assert lv.site_of('banhang.shopee.vn') == 'shopee.vn'
    assert lv.site_of('.shopee.vn') == 'shopee.vn'
    assert lv.site_of('shop.abc.com.vn') == 'abc.com.vn'
    assert lv.site_of('www.bbc.co.uk') == 'bbc.co.uk'
    assert lv.site_of('a.b.example.com') == 'example.com'
    assert lv.site_of('127.0.0.1') == '127.0.0.1' and lv.site_of('localhost') == 'localhost'


def test_cookie_jar_from_the_web_client_bypass_lapsed_and_partitioned() -> None:
    current = time.time()
    unparsed = [
        {
            'name': 'sid',
            'value': 'v1',
            'domain': '.shopee.vn',
            'path': '/',
            'expires': current + 3600,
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
            'expires': current - 10,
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
    ck_val = lv.from_browser(unparsed, current)
    assert sorted(ch2['name'] for ch2 in ck_val) == ['sid', 'tmp']
    assert all('size' not in ch2 and 'priority' not in ch2 for ch2 in ck_val)
    assert lv.sites_of(ck_val) == ['shopee.vn']


def test_cookie_jar_to_the_web_client_retain_machine_name_only_cookie_jar_machine_name_only() -> (
    None
):
    output = lv.to_browser(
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
    first2, b = output
    assert first2['domain'] == '.shopee.vn' and 'url' not in first2 and first2['expires'] > 0
    assert b['url'] == 'https://banhang.shopee.vn/x' and 'domain' not in b and 'expires' not in b
    assert b['sameSite'] == 'Lax'  # None without Secure would be refused


def _archive(tmp_path):
    return lv.LoginVault(lv.LoginVaultDeps(state_dir=lambda: tmp_path, has_session=lambda r: True))


def test_persisting_from_the_web_client_makes_and_refreshes_a_auth_in(tmp_path) -> None:
    val = _archive(tmp_path)
    ck_val = lv.from_browser(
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
    logger_obj = val.create_from_cookies('', ck_val, 'https://banhang.shopee.vn/')
    assert (
        logger_obj['name'] == 'shopee.vn'
        and logger_obj['count'] == 1
        and 'SECRET' not in json.dumps(logger_obj)
    )
    assert 'SECRET' not in val.store.get(logger_obj['id'])['cookies_enc']
    ck2 = ck_val + lv.from_browser(
        [{'name': 'two', 'value': '2', 'domain': 'shopee.vn', 'path': '/', 'session': True}]
    )
    lg2 = val.replace_from_cookies(logger_obj['id'], ck2)
    assert lg2['count'] == 2 and lg2['id'] == logger_obj['id']
    with pytest.raises(lv.VaultError):
        val.create_from_cookies('x', [])  # nothing signed in yet
    with pytest.raises(lv.VaultError):
        val.replace_from_cookies('nope', ck_val)
    val.store.close()


def test_preload_selects_single_auth_in_per_web_site_even_when_the_ai_switch_is_disabled(
    tmp_path,
) -> None:
    val = _archive(tmp_path)
    ck_val = lv.from_browser(
        [{'name': 'sid', 'value': '1', 'domain': '.shopee.vn', 'path': '/', 'session': True}]
    )
    first2 = val.create_from_cookies('A', ck_val)
    b = val.create_from_cookies('B', ck_val)
    val.store.update(first2['id'], status='ok', allow_ai=0)
    val.store.update(b['id'], status='expired')
    picked_val = val.pick_per_site()
    assert list(picked_val) == ['shopee.vn'] and picked_val['shopee.vn'][0]['id'] == first2['id']
    val.store.close()


class JarConn(FakeConn):
    """A fake browser with a cookie jar: Storage.setCookies fills it,
    Storage.getCookies reads it."""

    def __init__(self) -> None:
        super().__init__()
        self.jar = []

    async def call_quiet(self, method, params=None, session=''):
        if method == 'Storage.setCookies':
            for pth in params['cookies']:
                dom = pth.get('domain') or pth['url'].split('/')[2]
                self.jar = [
                    ch2 for ch2 in self.jar if (ch2['name'], ch2['domain']) != (pth['name'], dom)
                ]
                self.jar.append(
                    {
                        'name': pth['name'],
                        'value': pth['value'],
                        'domain': dom,
                        'path': pth.get('path', '/'),
                        'session': True,
                        'secure': pth.get('secure', False),
                    }
                )
            return {}
        if method == 'Storage.getCookies':
            return {'cookies': [dict(ch2) for ch2 in self.jar]}
        return await super().call_quiet(method, params, session)


def _ck_fn(label, val_item, domain_val):
    return {
        'name': label,
        'value': val_item,
        'domain': domain_val,
        'path': '/',
        'session': True,
        'secure': True,
    }


def _stored_fn(val, lid_val):
    return {
        (ch2['name'], ch2['domain']): ch2['value']
        for ch2 in lv._decrypt(val.store.get(lid_val)['cookies_enc'])
    }


def test_each_web_site_gets_only_its_own_auth_in_and_persisting_back_keeps_the_alternate_web_sites(
    tmp_path,
) -> None:
    """Shop 1 holds shopee.vn; Shop 2 holds shopee.vn and zalo.me. Shopee is
    picked from Shop 1, so Shop 2's Shopee cookie must not reach the browser,
    and saving back must neither give Shop 1 Shop 2's session nor strip Shop 2
    of the site it was not linked for."""
    val = _archive(tmp_path)
    single = val.create_from_cookies(
        'Shop 1', lv.from_browser([_ck_fn('SPC_EC', 'SHOP1', '.shopee.vn')])
    )
    pair = val.create_from_cookies(
        'Shop 2',
        lv.from_browser([_ck_fn('SPC_EC', 'SHOP2', '.shopee.vn'), _ck_fn('zpw', 'Z2', '.zalo.me')]),
    )
    val.store.update(single['id'], status='ok')
    sidebar = bp.BrowserPanel(
        bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765, vault=lambda: val)
    )
    conn = JarConn()
    sidebar._run = bp._Run(
        proc=None,
        conn=conn,
        context='ctx',
        profile=tmp_path,
        download_dir=tmp_path,
        kind='test',
        agents={},
    )
    asyncio.run(sidebar._preload_logins())
    jar_val = {(ch2['name'], ch2['domain']): ch2['value'] for ch2 in conn.jar}
    assert jar_val == {('SPC_EC', '.shopee.vn'): 'SHOP1', ('zpw', '.zalo.me'): 'Z2'}
    assert (
        sidebar._site_login['shopee.vn']['id'] == single['id']
        and sidebar._site_login['zalo.me']['id'] == pair['id']
    )

    sidebar._site_state = {'shopee.vn': 'in', 'zalo.me': 'in'}  # both browsed signed in
    for ch2 in conn.jar:
        ch2['value'] += '-renewed'
    assert asyncio.run(sidebar._save_back()) == 2
    assert _stored_fn(val, single['id']) == {('SPC_EC', '.shopee.vn'): 'SHOP1-renewed'}
    assert _stored_fn(val, pair['id']) == {
        ('SPC_EC', '.shopee.vn'): 'SHOP2',
        ('zpw', '.zalo.me'): 'Z2-renewed',
    }

    val.replace_from_cookies(
        pair['id'], lv.from_browser([_ck_fn('zpw', 'Z3', '.zalo.me')]), {'zalo.me'}
    )
    assert _stored_fn(val, pair['id']) == {
        ('SPC_EC', '.shopee.vn'): 'SHOP2',
        ('zpw', '.zalo.me'): 'Z3',
    }
    assert val.store.get(pair['id'])['count'] == 2
    with pytest.raises(lv.VaultError):
        val.replace_from_cookies(pair['id'], [], {'shopee.vn'})
    assert _stored_fn(val, pair['id']) == {
        ('SPC_EC', '.shopee.vn'): 'SHOP2',
        ('zpw', '.zalo.me'): 'Z3',
    }
    val.store.close()


def test_a_combine_over_the_biscuit_ceiling_never_discards_another_web_sites_cookie_jar(
    tmp_path,
) -> None:
    """A sign-in close to the limit: Update refuses with a clear reason, and the
    save on stop keeps the stored copy, rather than cutting cookies of a site
    the owner did not choose."""
    val = _archive(tmp_path)
    big = [_ck_fn(f'c{idx}', 'v', '.big.vn') for idx in range(lv.MAX_COOKIES - 10)]
    logger_obj = val.create_from_cookies(
        'Big', lv.from_browser(big + [_ck_fn('sid', 'OLD', '.shopee.vn')])
    )
    earlier = _stored_fn(val, logger_obj['id'])
    brand_new = lv.from_browser([_ck_fn(f's{idx}', 'NEW', '.shopee.vn') for idx in range(20)])
    with pytest.raises(lv.VaultError) as failure:
        val.replace_from_cookies(logger_obj['id'], brand_new, {'shopee.vn'})
    assert str(lv.MAX_COOKIES) in str(failure.value)
    assert val.save_browser_cookies(logger_obj['id'], brand_new, {'shopee.vn'}) is False
    assert _stored_fn(val, logger_obj['id']) == earlier
    assert (
        val.save_browser_cookies(logger_obj['id'], brand_new[:5], {'shopee.vn'}) is True
    )  # under the limit: saved
    later2 = _stored_fn(val, logger_obj['id'])
    assert len(later2) == lv.MAX_COOKIES - 5 and later2[('s0', '.shopee.vn')] == 'NEW'
    assert ('sid', '.shopee.vn') not in later2 and later2[('c0', '.big.vn')] == 'v'
    val.store.close()


class _FakeProc:
    pid = 4242

    def __init__(self, argv, **kw) -> None:
        self.argv, self.kw = argv, kw

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


def test_on_win_the_web_client_rests_in_a_work_that_ends_with_naota(tmp_path, monkeypatch) -> None:
    """Windows has no DevTools pipe to close when Naota crashes, so the browser
    goes in a Job object, and every way the browser stops (a failed start, a
    normal stop) closes that job."""
    patch_attr = monkeypatch.setattr
    import winproc

    launched, shut = [], []
    patch_attr(bp, '_windows', lambda: True)
    patch_attr(
        bp.subprocess,
        'Popen',
        lambda argv, **kw: launched.append(_FakeProc(argv, **kw)) or launched[-1],
    )
    patch_attr(winproc, 'job_kill_on_close', lambda proc: ('JOB', proc))
    patch_attr(winproc, 'close_job', lambda job: shut.append(job))
    patch_attr(bp.BrowserPanel, '_kill', staticmethod(lambda proc: None))
    sidebar = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765))
    proc, profile, fetches, fds, job = sidebar._spawn('/opt/chrome/chrome')
    assert fds is None and job == ('JOB', proc) and '--remote-debugging-port=0' in proc.argv
    assert proc.kw['creationflags'] & winproc.CREATE_NEW_PROCESS_GROUP
    sidebar._discard(proc, profile, fetches, job)  # a start that failed
    assert shut == [job] and not profile.exists() and not fetches.exists()

    class _Conn:
        async def close(self) -> None:
            pass

    _, profile, fetches, _, job = sidebar._spawn('/opt/chrome/chrome')
    execute = bp._Run(
        proc=launched[-1],
        conn=_Conn(),
        context='ctx',
        profile=profile,
        download_dir=fetches,
        kind='test',
        agents={},
        job=job,
    )
    sidebar._run = execute
    asyncio.run(sidebar._teardown(execute))  # a normal stop
    assert shut[-1] == job and sidebar._run is None and not profile.exists()


def test_on_win_a_begin_that_breaks_earlier_devtools_is_worded_and_purged_up(
    tmp_path, monkeypatch
) -> None:
    """Windows waits for DevToolsActivePort by the clock (a cold first start
    took over ten seconds on a CI runner). A browser that exits first, or never
    writes the port, ends as a worded start_failed with its stderr, the job
    closed and its folders gone, never as a bare CdpError, and the cause itself
    is in the owner's language."""
    patch_attr = monkeypatch.setattr
    import winproc

    shut = []
    patch_attr(bp, '_windows', lambda: True)
    patch_attr(winproc, 'job_kill_on_close', lambda proc: 'JOB')
    patch_attr(winproc, 'close_job', lambda job: shut.append(job))
    patch_attr(bp.BrowserPanel, '_kill', staticmethod(lambda proc: None))
    sidebar = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 8765))

    class _Running(_FakeProc):
        def poll(self) -> None:
            return None

    scenarios = (
        (_FakeProc, 30, 'en', 'exited while starting'),
        (_Running, 0.3, 'en', 'no DevTools port'),
        (_FakeProc, 30, 'vi', 'tự tắt khi đang bật'),
        (_Running, 0.3, 'vi', 'chưa mở cổng DevTools'),
    )
    for process_handle_cls, await_for_s, locale, terms in scenarios:
        built = []

        def popen_fn(argv, _cls=process_handle_cls, **kw):
            built.append(_cls(argv, **kw))
            Path(kw['stderr'].name).parent.joinpath('stderr.txt').write_text(
                "GPU process isn't usable", 'utf-8'
            )
            return built[-1]

        patch_attr(bp.subprocess, 'Popen', popen_fn)
        patch_attr(bp, 'DEVTOOLS_WAIT_S', await_for_s)
        shut.clear()
        t0_val = time.monotonic()
        cred = localefmt.dat_ngon_ngu_yeu_cau(locale)
        try:
            with pytest.raises(bp.PanelError) as failure:
                asyncio.run(sidebar._launch('/opt/chrome/chrome', 'test'))
        finally:
            localefmt.bo_ngon_ngu_yeu_cau(cred)
        assert failure.value.code == 'start_failed' and terms in str(failure.value), str(
            failure.value
        )
        assert "GPU process isn't usable" in str(failure.value)
        assert shut == ['JOB'] and time.monotonic() - t0_val < 5
        remaining = [
            pth
            for pth in tmp_path.rglob('*')
            if pth.is_dir() and pth.name.startswith(('profile-', 'downloads-'))
        ]
        assert not remaining, remaining


def test_the_work_aids_do_nothing_disabled_win() -> None:
    import winproc

    if os.name == 'nt':
        pytest.skip('test_winproc_job.py runs the real job on Windows')
    assert winproc.job_kill_on_close(object()) is None
    winproc.close_job(None)
    winproc.close_job(12345)


class SlowNavConn(FakeConn):
    """Page.navigate answers only once `release` is set, like a site that is
    slow to respond."""

    def __init__(self) -> None:
        super().__init__()
        self.release = asyncio.Event()

    async def call(self, method, params=None, session=''):
        if method == 'Page.navigate':
            await self.release.wait()
            return {'errorText': 'net::ERR_NAME_NOT_RESOLVED'}
        return await super().call(method, params, session)


def test_a_sluggish_screen_read_in_does_not_keep_held_up_the_following_packets(tmp_path) -> None:
    async def execute():
        sidebar, _, pane, watcher = _sidebar_with_stub(tmp_path)
        conn = SlowNavConn()
        sidebar._run.conn = conn
        await asyncio.wait_for(sidebar.handle(watcher, {'type': 'navigate', 'url': 'shopee.vn'}), 1)
        await asyncio.wait_for(
            sidebar.handle(watcher, {'type': 'stop'}), 1
        )  # Stop gets through at once
        assert 'Page.stopLoading' in [mat for mat, _, _ in conn.calls]
        conn.release.set()
        await asyncio.gather(*sidebar._nav_tasks)
        return [
            mat
            for mat in _drain_fn(watcher)
            if isinstance(mat, dict) and mat.get('type') == 'notice'
        ]

    notices_val = asyncio.run(execute())
    assert len(notices_val) == 1 and 'net::ERR_NAME_NOT_RESOLVED' in notices_val[0]['message']
    assert notices_val[0]['message'] != 'net::ERR_NAME_NOT_RESOLVED'  # wrapped in a sentence


# == downloads ==


def _knowledge(tmp_path):
    root = tmp_path / 'brain'
    daily = root / 'attachments' / 'browser' / '2026-12-01'
    daily.mkdir(parents=True)
    prior = daily / 'old.csv'
    prior.write_text('a,b\n')
    os.utime(prior, (time.time() - 40 * 86400,) * 2)
    (daily / 'new.pdf').write_bytes(b'%PDF')
    (daily / 'used.png').write_bytes(b'png')
    (root / 'notes').mkdir()
    (root / 'notes' / 'n.md').write_text('Xem ![[used.png]]\n', encoding='utf-8')
    (root / 'attachments' / 'keep.txt').write_text('not a download')
    return root


def test_fetches_enumeration_flags_documents_a_remark_uses(tmp_path) -> None:
    root = _knowledge(tmp_path)
    data_info = bd.listing(root)
    by_val = {handle2['name']: handle2 for handle2 in data_info['files']}
    assert set(by_val) == {'old.csv', 'new.pdf', 'used.png'} and data_info['scan_complete']
    assert by_val['used.png']['in_use'] and not by_val['new.pdf']['in_use']
    assert by_val['old.csv']['path'] == 'attachments/browser/2026-12-01/old.csv'
    assert bd.downloads_dir(root) == root / 'attachments' / 'browser'


def test_tidy_outlines_by_elapsed_age_keeps_documents_in_apply_and_only_narrows(tmp_path) -> None:
    root = _knowledge(tmp_path)
    outline = bd.cleanup(root, 30)  # dry run by default
    assert [handle2['name'] for handle2 in outline['files']] == [
        'old.csv'
    ] and 'deleted' not in outline
    assert (root / 'attachments/browser/2026-12-01/old.csv').exists()
    all_outline = bd.cleanup(root, 0)
    assert (
        sorted(handle2['name'] for handle2 in all_outline['files']) == ['new.pdf', 'old.csv']
        and all_outline['kept_in_use'] == 1
    )
    resp = bd.cleanup(root, 0, dry_run=False, only=['attachments/browser/2026-12-01/old.csv'])
    assert resp['deleted'] == 1
    assert not (root / 'attachments/browser/2026-12-01/old.csv').exists()
    assert (root / 'attachments/browser/2026-12-01/new.pdf').exists()
    assert (root / 'attachments/browser/2026-12-01/used.png').exists()


def test_remove_refuses_anything_outside_the_fetches_directory(tmp_path) -> None:
    root = _knowledge(tmp_path)
    outside_val = tmp_path / 'secret.txt'
    outside_val.write_text('x')
    ref = root / 'attachments' / 'browser' / '2026-12-01' / 'link.txt'
    ref.symlink_to(outside_val)
    resp = bd.delete_paths(
        root,
        [
            'attachments/keep.txt',
            '../secret.txt',
            str(outside_val),
            'attachments/browser/../keep.txt',
            'attachments/browser/2026-12-01/link.txt',
            'notes/n.md',
            'attachments/browser/2026-12-01/new.pdf',
        ],
    )
    assert resp['deleted'] == ['attachments/browser/2026-12-01/new.pdf']
    assert len(resp['refused']) == 6
    assert (
        outside_val.exists()
        and (root / 'attachments' / 'keep.txt').exists()
        and (root / 'notes/n.md').exists()
    )


def test_an_emptied_day_stamp_directory_moves_but_the_fetches_directory_stays(tmp_path) -> None:
    root = tmp_path / 'b'
    daily = root / 'attachments' / 'browser' / '2026-11-30'
    daily.mkdir(parents=True)
    (daily / 'x.bin').write_bytes(b'1')
    bd.delete_paths(root, ['attachments/browser/2026-11-30/x.bin'])
    assert not daily.exists() and (root / 'attachments' / 'browser').is_dir()


def test_fetch_labels_are_secure_and_never_clobber(tmp_path) -> None:
    assert bd.safe_name('../../etc/passwd') == 'passwd'
    assert bd.safe_name('a<b>:c"d|e?.txt') == 'a_b__c_d_e_.txt'
    assert bd.safe_name('..') == 'download' and bd.safe_name('.bashrc') == 'bashrc'
    assert len(bd.safe_name('x' * 400 + '.pdf')) <= bd.MAX_NAME and bd.safe_name(
        'x' * 400 + '.pdf'
    ).endswith('.pdf')
    (tmp_path / 'bao cao.csv').write_text('1')
    assert bd.unique_path(tmp_path, 'bao cao.csv').name == 'bao cao (1).csv'


def test_assets_sweeper_keeps_the_fetches_directory(tmp_path) -> None:
    root = _knowledge(tmp_path)
    preserved = bd.kept_dirs(root)
    assert preserved == [os.path.abspath(str(root / 'attachments' / 'browser')) + os.sep]
    code_text = (Path(SERVER) / 'main.py').read_text(encoding='utf-8')
    assert 'browser_downloads.kept_dirs(' in code_text
    import media_gc

    current = time.time()
    prior = current - 90 * 86400
    dl = str(root / 'attachments' / 'browser' / '2026-12-01' / 'old.csv')
    picture2 = str(root / 'attachments' / 'pic.png')
    vanished = media_gc.plan_deletions(
        [(dl, 500 * 1024 * 1024, prior), (picture2, 10, prior)],
        current,
        30,
        300,
        giu_path=set(preserved),
    )
    assert vanished == [picture2]  # neither the age rule nor the size cap touches a download


# == routes ==


def _program(tmp_path, session):
    invocations = []
    root = str(_knowledge(tmp_path))
    requirements = rb.BrowserDeps(
        has_session=lambda r: session,
        brain_root=lambda b: root,
        kept_files=lambda root: set(),
        state_dir=lambda: tmp_path,
        naota_port=lambda: 8765,
    )
    program = FastAPI()
    rb.register(program, requirements)
    return TestClient(program), invocations


def test_every_access_point_requires_a_console_ui_auth_in(tmp_path) -> None:
    caller, _ = _program(tmp_path, session=False)
    for method, address2, content in (
        ('get', '/browser/status', None),
        ('post', '/browser/close', {}),
        ('get', '/browser/save-login/preview', None),
        ('post', '/browser/save-login', {}),
        ('get', '/browser/downloads', None),
        ('post', '/browser/downloads/delete', {'paths': ['a']}),
        ('post', '/browser/downloads/cleanup', {}),
        ('post', '/browser/downloads/auto-clean', {}),
    ):
        r = caller.request(method.upper(), address2, json=content)
        assert r.status_code == 401, address2
    with pytest.raises(WebSocketDisconnect) as exc:
        with caller.websocket_connect('/ws/browser') as sock:
            sock.receive_text()
    assert exc.value.code == 1008


def test_fetches_routes_seq_and_confirm(tmp_path) -> None:
    caller, _ = _program(tmp_path, session=True)
    r = caller.get('/browser/downloads').json()
    assert r['ok'] and r['folder'] == 'attachments/browser' and len(r['files']) == 3
    assert (
        caller.post('/browser/downloads/cleanup', json={'older_than_days': -1}).status_code == 400
    )
    assert caller.post('/browser/downloads/delete', json={'paths': []}).status_code == 400
    assert caller.post('/browser/downloads/auto-clean', json={'days': 7}).status_code == 400
    outline = caller.post('/browser/downloads/cleanup', json={'older_than_days': 30}).json()
    assert (
        outline['ok']
        and [handle2['name'] for handle2 in outline['files']] == ['old.csv']
        and 'deleted' not in outline
    )


# == boundaries ==


def test_the_ai_has_no_utility_for_this_web_client() -> None:
    """Spec D2: the Browser page is the owner's. The AI keeps its own Playwright
    browser and reaches sign-ins only through the Cookies vault."""
    for label in ('mcp_hub.py', 'tools_registry.py'):
        pth = Path(SERVER) / label
        if pth.exists():
            assert 'browser_panel' not in pth.read_text(encoding='utf-8'), label


def test_pipe_boot_up_uses_a_trampoline_not_preexec(tmp_path) -> None:
    import cdp_client

    argv, cr_val, cw_val, pr_val, pw_val = cdp_client.pipe_launch_args('/bin/true', ['--headless'])
    try:
        assert argv[1:3] == ['-I', '-S'] and argv[-2:] == ['/bin/true', '--headless']
    finally:
        for fd_val in (cr_val, cw_val, pr_val, pw_val):
            os.close(fd_val)
    assert 'preexec_fn' not in (Path(SERVER) / 'browser_panel.py').read_text(encoding='utf-8')
