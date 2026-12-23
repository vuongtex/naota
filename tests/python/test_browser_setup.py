"""The Browse page inside the app (server/routes/browser_setup.py): the login vault, settings,
proxies and routes it is given are the real ones. The browser itself is in test_browser_service.py,
the files in test_browser_downloads.py."""

from _paths import SERVER, main_family_source  # noqa: E402,F401  - puts server/ on sys.path
import json
import os
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import config
import localefmt
import media_gc
import screen_words
import secrets_store
from login_vault import LoginVault
from routes import browser_setup as setup

DAY = 86400
SITE = 'tiemgom.vn'


@pytest.fixture
def brain(tmp_path):
    root = tmp_path / 'brain'
    folder = root / 'attachments' / 'browser' / '2026-12-01'
    folder.mkdir(parents=True)
    now = time.time()
    for name, age in (('moi.csv', 1), ('cu.csv', 40), ('dang-dung.csv', 40)):
        (folder / name).write_bytes(b'x' * 10)
        os.utime(folder / name, (now - age * DAY, now - age * DAY))
    (root / 'ghi-chu.md').write_text('xem [[dang-dung.csv]]', encoding='utf-8')
    return root


@pytest.fixture
def web(tmp_path, brain, monkeypatch):
    saved = {'browser': {'other': 'kept'}, 'telegram': {'x': 1}}

    def update(patch):
        for key, value in patch.items():
            saved[key] = {**saved.get(key, {}), **value}
        return saved

    monkeypatch.setattr(config, 'read_settings', lambda: json.loads(json.dumps(saved)))
    monkeypatch.setattr(config, 'update_settings', update)
    signed_in = [True]
    app = FastAPI()
    deps = setup.BrowserDeps(
        has_session=lambda _conn: signed_in[0],
        brain_root=lambda _name: brain,
        kept_files=lambda _root: set(),
        state_dir=lambda: tmp_path,
        naota_port=lambda: 8765,
    )
    service = setup.register(app, deps)
    client = TestClient(app)
    client.signed_in, client.saved, client.service = signed_in, saved, service
    return client


def cookie(name, value, domain):
    raw = {'name': name, 'value': value, 'domain': domain, 'path': '/', 'session': True, 'secure': True}
    return setup.VaultDoor.from_browser([raw])


def test_every_address_wants_a_signed_in_dashboard(web):
    web.signed_in[0] = False
    calls = (
        ('GET', '/browser/status'),
        ('POST', '/browser/close'),
        ('GET', '/browser/save-login/preview'),
        ('POST', '/browser/save-login'),
        ('GET', '/browser/downloads'),
        ('POST', '/browser/downloads/delete'),
        ('POST', '/browser/downloads/cleanup'),
        ('POST', '/browser/downloads/auto-clean'),
    )
    for method, url in calls:
        reply = web.request(method, url, json={} if method == 'POST' else None)
        assert reply.status_code == 401 and reply.json()['ok'] is False, url
    with pytest.raises(WebSocketDisconnect) as closed, web.websocket_connect('/ws/browser') as wire:
        wire.receive_text()
    assert closed.value.code == 1008


def test_downloads_kept_by_the_released_version_are_listed_cleaned_and_spared(web, brain):
    """Same place on disk as 1.177.0: <attachments>/browser/<day>/<name>."""
    seen = web.get('/browser/downloads').json()
    assert {f['name']: f['in_use'] for f in seen['files']} == {'moi.csv': False, 'cu.csv': False, 'dang-dung.csv': True}
    assert seen['folder'] == 'attachments/browser' and seen['auto_clean_days'] == 0
    old = str(brain / 'attachments' / 'browser' / '2026-12-01' / 'cu.csv')
    picture = str(brain / 'attachments' / 'anh.png')
    now = time.time()
    doomed = media_gc.plan_deletions(
        [(old, 500 * 1024 * 1024, now - 900 * DAY), (picture, 10, now - 900 * DAY)],
        now, 30, 300, giu_path=set(setup.downloads.spared(str(brain))),
    )
    assert doomed == [picture]
    assert setup.downloads.clean_old(str(brain), 0) == (0, 0)
    assert setup.downloads.clean_old(str(brain), 30) == (1, 10)
    assert not os.path.exists(old)


def test_the_switch_for_daily_cleaning_keeps_every_other_setting(web):
    assert web.post('/browser/downloads/auto-clean', json={'days': 30}).json()['auto_clean_days'] == 30
    assert web.saved == {'browser': {'other': 'kept', 'auto_clean_days': 30}, 'telegram': {'x': 1}}
    assert setup.auto_clean_days(web.saved) == 30 and setup.auto_clean_days({'browser': {}}) == 0
    assert web.post('/browser/downloads/auto-clean', json={'days': 7}).status_code == 400


def test_the_vault_door_speaks_for_the_real_vault(tmp_path):
    vault = LoginVault(
        tmp_path,
        secrets_store.encrypt_required,
        secrets_store.decrypt,
        secrets_store.encryption_available,
        localefmt.chu,
        screen_words.words,
    )
    door = setup.VaultDoor(vault)
    one = door.create('Quầy 1', cookie('sid', 'MOT', f'.{SITE}'), f'https://{SITE}/')
    two = door.create('Quầy 2', cookie('sid', 'HAI', f'.{SITE}') + cookie('z', 'Z', '.lua.vn'), '')
    vault.record(one['id'], 'ok')
    vault.permit(one['id'], ai=False)

    chosen = door.pick_for_load()
    assert {site: login['name'] for site, login in chosen.items()} == {SITE: 'Quầy 1', 'lua.vn': 'Quầy 2'}
    assert [c['value'] for c in chosen[SITE]['cookies']] == ['MOT']
    assert {row['name']: len(row['domains']) for row in door.list()} == {'Quầy 1': 1, 'Quầy 2': 2}
    assert door.read(one['id'])['check_url'] == f'https://{SITE}/' and door.read('lg_khong') is None

    assert door.save_back(two['id'], cookie('z', 'Z2', '.lua.vn'), ['lua.vn']) is True
    door.replace(one['id'], cookie('sid', 'MOI', f'.{SITE}'), [SITE])
    values = {c['value'] for i in (one['id'], two['id']) for c in vault.by_id(i)['cookies']}
    assert values == {'MOI', 'HAI', 'Z2'}
    shown = json.dumps([one, two, door.list(), door.read(two['id'])])
    assert not any(secret in shown for secret in ('MOT', 'HAI', '"Z"'))
    with pytest.raises(door.Error):
        door.create('Quầy 1', cookie('a', 'b', '.x.vn'), '')

    # The owner pastes a new sign-in while the browser still holds the old one: the paste stays.
    vault.replace_paste(one['id'], 'sid=DAN', SITE)
    assert door.save_back(one['id'], cookie('sid', 'CU', f'.{SITE}'), [SITE]) is False
    assert [c['value'] for c in vault.by_id(one['id'])['cookies']] == ['DAN']
    vault.close()


@pytest.mark.parametrize(
    'address, expected',
    [
        ('https://shop.vn:443', 'http://proxy.cty:3128'),
        ('http://shop.vn:80', 'http://plain.cty:80'),
        ('https://127.0.0.1:443', None),
        ('http://localhost:80', None),
        ('https://noi-bo.cty:443', None),
    ],
)
def test_a_machine_behind_a_proxy(monkeypatch, address, expected):
    known = {'http': 'http://plain.cty:80', 'https': 'proxy.cty:3128'}
    monkeypatch.setattr(setup, '_system_proxies', lambda: (lambda: known, lambda host: host == 'noi-bo.cty'))
    assert setup._proxy_for(address) == expected


def test_no_proxy_or_one_that_cannot_tunnel_means_straight_ahead(monkeypatch):
    for known in ({}, {'https': 'socks5://x:1080'}):
        monkeypatch.setattr(setup, '_system_proxies', lambda known=known: (lambda: known, lambda host: False))
        assert setup._proxy_for('https://shop.vn:443') is None


def test_web_pages_hear_the_dashboard_language_first_then_english():
    said = setup._languages()
    assert said.split(',')[0].startswith('vi') and said.endswith('en;q=0.7') and 'en-US;q=0.8' in said


def test_the_browser_without_a_window_is_tried_first(monkeypatch, tmp_path):
    builds = [tmp_path / n for n in ('chromium-9', 'chromium_headless_shell-9', 'chromium-8')]
    monkeypatch.setattr(setup.optional_tools, '_cac_ban_da_tai', lambda: builds)
    monkeypatch.setattr(setup.optional_tools, '_binary_trong', lambda b: '' if b.name.endswith('8') else b.name)
    assert setup._downloaded() == ['chromium_headless_shell-9', 'chromium-9']


def test_the_app_ties_it_to_start_stop_and_the_daily_chores():
    source = main_family_source()
    for call in ('browser_setup.register(', 'browser_setup.downloads.spared', 'browser_setup.downloads.clean_old'):
        assert call in source, call


def test_the_ai_has_no_tool_for_this_browser():
    for name in ('mcp_hub.py', 'tools_registry.py'):
        path = Path(SERVER) / name
        if path.exists():
            text = path.read_text(encoding='utf-8')
            assert 'browser_service' not in text and 'browser_setup' not in text, name


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
