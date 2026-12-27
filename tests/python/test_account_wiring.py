"""The owner's account inside the whole server (server/account_wiring.py): the state folder that
1.177.0 left behind, the sign-in gate, the second factor with a lost key, and alerts.

    python tests/run.py account_wiring      (offline)

The parts themselves are covered by test_login_sessions, test_api_keys, test_two_factor,
test_security_log and test_account_routes.
"""

from _paths import ROOT, main_family_source  # noqa: E402  - puts server/ on sys.path
import json
import os
import sys
import tempfile
import time
from pathlib import Path

if __name__ == '__main__':  # before anything is built: pytest imports this file a second time
    import pytest

    sys.exit(pytest.main([__file__, '-q', '-x']))

SAVED = json.loads((ROOT / 'tests/python/fixtures/account_1_177_0.json').read_text(encoding='utf-8'))
STATE = Path(tempfile.mkdtemp(prefix='naota-account-'))
for name, value in SAVED['files'].items():
    if name.startswith('.sessions'):  # as if used today: a fixture must not expire
        shift = time.time() - max(SAVED['files']['.sessions.json'].values())
        value = {k: v + shift if name == '.sessions.json' else
                 {f: x + shift if f in ('last', 'created') else x for f, x in v.items()}
                 for k, v in value.items()}
    (STATE / name).write_text(json.dumps(value), encoding='utf-8')
(STATE / 'security_log.jsonl').write_text(
    '\n'.join(json.dumps(row) for row in SAVED['security_log']) + '\n', encoding='utf-8')
(STATE / '.secret_key').write_text(SAVED['secret_key'], encoding='utf-8')
(STATE / '.auth_stamp.json').write_text(json.dumps(SAVED['auth_stamp']), encoding='utf-8')
(STATE / 'settings.json').write_text(json.dumps({'auth': SAVED['auth'], 'setup_done': True}), encoding='utf-8')
os.environ['NAOTA_STATE_DIR'] = str(STATE)
for name in ('NAOTA_ADMIN_PASSWORD', 'NAOTA_RESET_2FA', 'USER_NAME', 'NAOTA_SECURE_COOKIE'):
    os.environ.pop(name, None)

from fastapi.testclient import TestClient  # noqa: E402
import account_wiring  # noqa: E402
import config  # noqa: E402
import main  # noqa: E402
import secrets_store  # noqa: E402
import security_log  # noqa: E402
import totp  # noqa: E402
from account_state import age_session  # noqa: E402

LAPTOP, PHONE = SAVED['cookies']
CHAT_KEY, FULL_KEY = SAVED['tokens']
PASSWORD, CODES = SAVED['password'], SAVED['recovery']
PARTS = account_wiring.parts()


def browser(cookie='', ip='203.0.113.9'):
    """A visitor behind a proxy on this machine; its own cookie jar."""
    client = TestClient(main.app, base_url='http://127.0.0.1:7777', client=('127.0.0.1', 50000))
    client.headers.update({'x-forwarded-for': ip, 'user-agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/130.0'})
    if cookie:
        client.cookies.set('naota_session', cookie)
    return client


def key(raw):
    return {'authorization': f'Bearer {raw}'}


def sign_in(client, code='', password=PASSWORD, **more):
    return client.post('/auth/login', data={'username': 'chu-shop', 'password': password, 'code': code, **more})


def test_nobody_is_signed_out_by_the_update():
    for cookie in (LAPTOP, PHONE):
        assert browser(cookie).get('/settings').status_code == 200
    assert browser().get('/settings').status_code == 401
    page = browser(LAPTOP).get('/auth/security').json()
    assert [(d['current'], d['remember']) for d in page['sessions']] == [(True, True), (False, False)]
    assert page['last_login']['event'] == 'login_ok' and page['tokens'] == 2 and page['totp_enabled']
    raw = (STATE / '.sessions.json').read_text(encoding='utf-8')
    assert LAPTOP not in raw


def test_keys_of_the_old_version_open_what_they_opened():
    client = browser()
    assert client.get('/version', headers=key(CHAT_KEY)).status_code == 200
    assert client.get('/settings', headers=key(CHAT_KEY)).status_code == 401
    assert client.get('/settings', headers=key(FULL_KEY)).status_code == 200
    # The path the router uses decides, not the address the caller wrote.
    assert client.get('/settings', headers={**key(CHAT_KEY), 'host': 'x/chat?'}).status_code in (400, 401, 403)
    refused = client.post('/auth/tokens', data={'name': 'x', 'scope': 'full'}, headers=key(FULL_KEY))
    assert refused.status_code == 403
    assert client.get('/auth/security', headers=key(FULL_KEY)).status_code == 403


def test_second_factor_and_paper_codes_still_work():
    client = browser()
    asked = sign_in(client)
    assert asked.status_code == 401 and asked.json()['needs_2fa'] is True
    assert 'needs_2fa' not in sign_in(client, password='sai').json()
    now = totp.code_at(SAVED['totp_secret'], int(time.time() // 30))
    assert sign_in(client, now).json() == {'ok': True}
    assert sign_in(browser(), now).status_code == 401  # each code once
    assert sign_in(browser(), CODES[0].lower().replace('-', ' ')).status_code == 200
    assert sign_in(browser(), CODES[0]).status_code == 401
    assert browser(LAPTOP).get('/auth/status').json()['totp_recovery_left'] == 9
    assert browser().get('/auth/status').json()['totp_recovery_left'] is None


def test_an_unremembered_browser_gets_a_cookie_without_a_date():
    for remember, dated in (('1', True), ('0', False)):
        reply = sign_in(browser(), CODES[1 + dated], remember=remember)
        cookie = reply.headers['set-cookie'].lower()
        assert ('max-age=2592000' in cookie) is dated, cookie
        assert 'httponly' in cookie and 'samesite=lax' in cookie


def test_password_change_keeps_the_second_factor_and_ends_other_devices():
    changer, other = browser(), browser()
    assert sign_in(changer, CODES[3]).status_code == 200 and sign_in(other, CODES[4]).status_code == 200
    new = 'mat-khau-thu-2'
    reply = changer.post('/auth/password', data={'current_password': PASSWORD, 'password': new})
    assert reply.json()['ok'] and changer.get('/settings').status_code == 200
    assert other.get('/settings').status_code == 401 and browser(LAPTOP).get('/settings').status_code == 401
    assert PARTS.two_factor.is_on()
    assert changer.post('/auth/password', data={'current_password': new, 'password': PASSWORD}).json()['ok']
    changer.post('/auth/logout')
    assert changer.get('/settings').status_code == 401


def test_a_crowd_of_networks_is_braked_but_the_owner_gets_in():
    from routes import owner_auth
    main._LOGIN_FAILS.clear()
    owner_auth._CROWD.clear()
    try:
        assert sign_in(browser(ip='192.0.2.10'), password='sai').status_code == 401
        for _ in range(owner_auth.guess_brake.CROWD):
            owner_auth._CROWD.wrong()
        while owner_auth._CROWD.turn() is not None:      # the attackers fill the queue
            pass
        assert sign_in(browser(ip='192.0.2.20'), password='sai').status_code == 429
        # A try from the network of a signed-in device is judged at once.
        shop = PARTS.sessions.open(ip='198.51.100.7')
        assert sign_in(browser(ip='198.51.100.90'), password='sai').status_code == 401
        PARTS.sessions.end(shop)
    finally:
        owner_auth._CROWD.clear()
        main._LOGIN_FAILS.clear()


def test_guessing_the_password_at_turn_off_is_braked():
    main._LOGIN_FAILS.clear()
    client = browser(ip='198.51.100.50')
    assert sign_in(client, CODES[5]).status_code == 200
    answers = [client.post('/auth/2fa/disable', data={'password': 'sai', 'code': '000000'}).status_code
               for _ in range(main._LOGIN_MAX_FAILS + 1)]
    assert set(answers[:-1]) == {401} and answers[-1] == 429, answers
    main._LOGIN_FAILS.clear()


def test_bot_door_and_token_door_share_one_brake():
    from channels import api

    os.environ['NAOTA_CHATBOT_API_ALLOW'] = '0.0.0.0/0'
    for _ in range(10):
        PARTS.keys.note_wrong('192.0.2.7', 'nts_sai')
    _, refused = api.gate('Bearer x', '192.0.2.7', {})
    assert refused[0] in (403, 429)
    assert browser(ip='192.0.2.7').get('/settings', headers=key(FULL_KEY)).status_code == 401
    assert browser(ip='192.0.2.8').get('/settings', headers=key(FULL_KEY)).status_code == 200


def test_alerts_reach_the_sender_with_the_released_words():
    client = browser(ip='203.0.114.5')
    security_log.log.take_alerts()
    assert sign_in(client, CODES[6]).status_code == 200
    kinds = {event['event']: event for event in security_log.log.take_alerts()}
    assert {'login_new_network', 'login_recovery_code'} <= set(kinds)
    text = security_log.alert_text(kinds['login_new_network'], lambda vi, en: vi, lambda ts: '21:05')
    assert text.split('\n') == [
        '[Bảo mật] Đăng nhập Naota từ một mạng mới.',
        '21:05 · 203.0.114.5 · Chrome · Windows · mật khẩu'.replace('mật khẩu', 'password+2fa'),
        'Không phải anh/chị? Mở Tài khoản > Bảo mật để đăng xuất thiết bị lạ và đổi mật khẩu.',
    ]


def test_an_active_browser_stays_signed_in_and_a_signed_out_one_does_not_return():
    client = browser()
    assert sign_in(client, CODES[7]).status_code == 200
    assert 'set-cookie' not in client.get('/settings').headers
    age_session(client.cookies['naota_session'], 2 * 86400)
    assert 'max-age=2592000' in client.get('/settings').headers['set-cookie'].lower()
    age_session(client.cookies['naota_session'], 2 * 86400)
    assert 'max-age=2592000' not in client.post('/auth/logout').headers['set-cookie'].lower()


def test_push_notices_keep_their_phone():
    client = browser()
    client.cookies.set('naota_session', PARTS.sessions.open('203.0.113.9', 'x', True))
    assert main._phien_bam(client.cookies['naota_session']) in main._phien_con_hieu_luc()
    assert len(main._phien_bam('x')) == 24


def test_a_lost_key_closes_the_door_and_loses_nothing():
    client = browser()
    assert sign_in(client, CODES[8]).status_code == 200
    blob = json.loads(config.SETTINGS_PATH.read_text(encoding='utf-8'))['auth']['totp']['secret']
    assert blob.startswith('enc:')
    lost = (STATE / '.secret_key').read_bytes()

    def swap(content):
        (STATE / '.secret_key').unlink()
        if content:
            (STATE / '.secret_key').write_bytes(content)
        for _ in range(2):  # twice: a background read may still have used the key that is gone
            secrets_store._fernet = None
            config._SETTINGS_CACHE['sig'] = None
            config.read_settings()

    swap(None)
    status = browser().get('/auth/status').json()
    assert status['totp_broken'] and not status['totp_enabled']
    assert 'auth.totp.secret' in config.secret_paths_hong()
    assert sign_in(browser()).json()['needs_2fa'] is True
    now = totp.code_at(SAVED['totp_secret'], int(time.time() // 30) + 1)
    assert sign_in(browser(), now).status_code == 401
    assert sign_in(browser(), CODES[9]).status_code == 200
    kept = json.loads(config.SETTINGS_PATH.read_text(encoding='utf-8'))['auth']['totp']
    assert kept['secret'] == blob and kept['recovery'] == []
    swap(lost)
    assert PARTS.two_factor.is_on()
    assert 'secret_paths_hong()' in main_family_source()  # said aloud at start


def test_reset_variable_turns_it_off_once():
    client = browser()
    PARTS.two_factor._pending = None
    token = PARTS.sessions.open('203.0.113.9', 'x', True)
    os.environ['NAOTA_RESET_2FA'] = '2026-12-24'
    try:
        assert PARTS.two_factor.apply_reset_env() and not PARTS.two_factor.is_required()
        assert not PARTS.sessions.alive(token)
        assert sign_in(client).json() == {'ok': True}
        assert not PARTS.two_factor.apply_reset_env()
        assert client.get('/settings').status_code == 200  # nobody is thrown out the second time
    finally:
        del os.environ['NAOTA_RESET_2FA']
    assert config.auth_guard_check(grace=0) is None  # our own save is no outside edit


def test_a_save_in_between_is_not_lost():
    settings = config.read_settings()
    settings['workspace_name'] = 'cũ'
    config.write_settings(settings)
    old = PARTS.two_factor._read
    PARTS.two_factor._read = lambda: json.loads(json.dumps(settings))
    try:
        config.update_settings({'workspace_name': 'Tiệm Hoa'})
        PARTS.two_factor._save({'enabled': False, 'secret': '', 'recovery': [], 'last_step': 0})
    finally:
        PARTS.two_factor._read = old
    assert config.read_settings()['workspace_name'] == 'Tiệm Hoa'


def test_installer_only_records_the_wish():
    installer = (ROOT / 'install.sh').read_text(encoding='utf-8')
    assert '_env_set NAOTA_SETUP_2FA 1' in installer and 'totp' not in installer.lower()
    assert not any('2fa' in path for path in main._AUTH_PUBLIC_EXACT)


def test_an_outside_edit_ends_every_session():
    client = browser()
    assert sign_in(client).status_code == 200
    raw = json.loads(config.SETTINGS_PATH.read_text(encoding='utf-8'))
    raw['auth']['username'] = 'ke-la'
    time.sleep(0.01)
    config.SETTINGS_PATH.write_text(json.dumps(raw), encoding='utf-8')
    config._SETTINGS_CACHE['sig'] = None
    security_log.log.take_alerts()
    assert config.auth_guard_check(grace=0)
    assert client.get('/settings').status_code == 401
    assert [e['event'] for e in security_log.log.take_alerts()] == ['auth_changed_outside']
