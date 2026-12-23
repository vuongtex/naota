"""Remote access inside the real app: settings on disk, the login guard, who may press the buttons,
and an installed 1.177.0. The tunnel itself is covered by test_remote_tunnel.py.

cloudflared and tailscale are the stand-ins of tunnel_fake_programs.py; nothing leaves the machine."""

from _paths import ROOT, SERVER  # noqa: F401 - puts server/ on sys.path
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOME = Path(tempfile.mkdtemp(prefix='naota-tunnel-wiring-'))
os.environ['NAOTA_STATE_DIR'] = str(HOME / 'state')
os.environ['NAOTA_REQUIRE_LOGIN'] = '0'
os.environ['ProgramFiles'] = os.environ['ProgramFiles(x86)'] = str(HOME)  # hide real programs
for name in ('NAOTA_ADMIN_PASSWORD', 'NAOTA_HOST', 'NAOTA_PORT', 'TUNNEL_TOKEN'):
    os.environ.pop(name, None)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from fastapi.testclient import TestClient  # noqa: E402
import account_wiring, config as c, main, tunnel_wiring  # noqa: E402

PASSWORD = 'matkhau123'
TOKEN = base64.b64encode(
    json.dumps({'a': 'acc', 't': '1234abcd-0000-4000-8000-feedfacecafe', 's': 'c2VjcmV0'}).encode()
).decode()
CONFIG = 'INF Updated to new configuration config="{\\"ingress\\":[{\\"hostname\\":\\"Naota.Example.com\\", \\"service\\":\\"http://localhost:7777\\"}, {\\"service\\":\\"http_status:404\\"}]}" version=3'
JOINED = 'INF Registered tunnel connection connIndex=0'
FAKE = str(ROOT / 'tests' / 'python' / 'tunnel_fake_programs.py')
tunnel = tunnel_wiring.tunnel
failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  ({detail})'))
    if not passed:
        failures.append(label)


def until(ready, seconds=25):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.1)
    return False


def rule(program, **rules):
    (HOME / f'{program}.json').write_text(json.dumps(rules), encoding='utf-8')


def fake_program(argv, **more):
    name = 'tailscale' if 'tailscale' in os.path.basename(argv[0]) else 'cloudflared'
    return subprocess.Popen([sys.executable, FAKE, str(HOME), name, *argv[1:]], **more)


def which(name):
    path = HOME / f'installed-{name}'
    path.touch()
    return str(path)


def calls(name, *words):
    notes = [json.loads(file.read_text(encoding='utf-8')) for file in sorted(HOME.glob('*.call'))]
    return [n for n in notes if n['name'] == name and all(word in n['args'] for word in words)]


def alive(pid):
    return bool(tunnel.tools.birth(pid))


def set_password(password):
    settings = c.read_settings()
    if password:
        digest, salt = c.hash_password(password)
        settings['auth'] = {'username': 'admin', 'password_hash': digest, 'salt': salt}
        c.write_settings(settings)
    else:
        settings['auth'] = {'username': 'admin'}
        c.write_settings(settings, clear_account=True)
    main._LOGIN_FAILS.clear()


tunnel.tools.popen = fake_program
tunnel.cloudflared._which = tunnel.tailscale._which = which
rule('cloudflared', lines=['INF |  https://brave-tiny-otter.trycloudflare.com  |', JOINED])
rule('tailscale')
browser = TestClient(main.app, client=('127.0.0.1', 50000), base_url='http://localhost:7777')


def enable(**form):
    return browser.post('/remote-access/enable', data=form)


def state(wanted, **facts):
    now = tunnel.status()
    return now['state'] == wanted and all(now[key] == value for key, value in facts.items())


# ---- settings and the login guard, as an installed 1.177.0 wrote them ----
check('off: the owner may run without login', c.require_login() is False)
c.update_settings({'remote_tunnel': {'enabled': False, 'mode': 'token', 'token': TOKEN}})
on_disk = c.SETTINGS_PATH.read_text(encoding='utf-8')
check('the token is encrypted on disk', TOKEN not in on_disk and '"enc:' in on_disk)
status = browser.get('/remote-access/status')
check(
    'the saved token is known by its first 8 characters only',
    status.json()['tunnel_id'] == '1234abcd' and TOKEN not in status.text,
)
check('GET /settings does not carry it', TOKEN not in json.dumps(main.settings_get()))
c.update_settings({'remote_tunnel': {'enabled': True}})
check('the saved switch alone forces login', c.require_login() is True)
c.update_settings({'remote_tunnel': {'enabled': False}})

# ---- who may open it ----
refused = enable(mode='quick')
check(
    'no password: 409, nothing started, nothing saved',
    refused.status_code == 409
    and refused.json()['need_password']
    and not calls('cloudflared', 'tunnel')
    and c.read_settings()['remote_tunnel']['enabled'] is False,
    refused.text,
)
set_password(PASSWORD)
signed = browser.post('/auth/login', data={'username': 'admin', 'password': PASSWORD})
check('the owner signs in', signed.json().get('ok') is True)
kept = dict(browser.cookies)
browser.cookies.clear()
full, chat = (account_wiring.parts().keys.create(level, level)['token'] for level in ('full', 'chat'))
bearer = {'Authorization': f'Bearer {full}'}
refused = browser.post('/remote-access/enable', data={'mode': 'quick'}, headers=bearer)
check('a full API key may not open it', refused.status_code == 403, refused.text)
for name, value in kept.items():
    browser.cookies.set(name, value)

opened = enable(mode='quick')
check('quick: accepted', opened.status_code == 200 and opened.json()['ok'], opened.text)
link = 'https://brave-tiny-otter.trycloudflare.com'
check('quick: the link is up', until(lambda: state('running', url=link)), tunnel.status())
first = calls('cloudflared', '--url')[-1]
check('it leads to this server', 'http://127.0.0.1:7777' in first['args'], first)
check('login is forced while it is open', c.require_login() is True)
off = browser.post('/auth/disable', data={'password': PASSWORD})
check('login cannot be dropped meanwhile', off.status_code == 403 and c.auth_enabled(), off.text)

# ---- closing with a key ----
browser.cookies.clear()
weak = browser.post('/remote-access/disable', headers={'Authorization': f'Bearer {chat}'})
check(
    'a chat-only API key may not close it',
    weak.status_code in (401, 403) and state('running'),
    weak.text,
)
closed = browser.post('/remote-access/disable', headers=bearer)
check('a full API key may close it', closed.status_code == 200 and closed.json()['state'] == 'off')
check('nothing is left running', not alive(first['pid']))
check('the pid file is gone', not (HOME / 'state' / 'remote-tunnel.pid').exists())
check(
    'the switch is saved off and login is free again',
    c.read_settings()['remote_tunnel']['enabled'] is False and c.require_login() is False,
)
for name, value in kept.items():
    browser.cookies.set(name, value)

# ---- own domain ----
rule('cloudflared', lines=[CONFIG, JOINED])
check('a paste without a token is 400', enable(mode='token', token='hello').status_code == 400)
opened = enable(mode='token', token=f'cloudflared.exe service install {TOKEN}')
own = 'https://naota.example.com'
check('own domain: up', until(lambda: state('running', url=own)), tunnel.status())
second = calls('cloudflared', 'run')[-1]
check(
    'the token travels in the environment, not in the command',
    second['env'].get('TUNNEL_TOKEN') == TOKEN and TOKEN not in ' '.join(second['args']),
)

# ---- reset-auth while it is open ----
set_password('')
check('password gone: closed within 6 seconds', until(lambda: not alive(second['pid']), 6))
check('and it says why', until(lambda: state('error')) and 'mật khẩu' in tunnel.status()['error'])

# ---- an unreadable settings file never leaves the door unguarded ----
set_password(PASSWORD)
browser.cookies.clear()
browser.post('/auth/login', data={'username': 'admin', 'password': PASSWORD})
rule('cloudflared', lines=['INF |  https://brave-tiny-otter.trycloudflare.com  |', JOINED])
enable(mode='quick')
check('open again', until(lambda: state('running')), tunnel.status())
real = c.read_settings


def unreadable():
    raise c.SettingsUnreadable('locked')


c.read_settings = unreadable
check('settings unreadable, tunnel open: login still forced', c.require_login() is True)
c.read_settings = real

# ---- the server stops and starts ----
last = calls('cloudflared', '--url')[-1]
tunnel.stop()
check('stopping the app stops cloudflared', not alive(last['pid']))
check('the switch stays on for the next start', c.read_settings()['remote_tunnel']['enabled'] is True)

if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nOK - test_tunnel_wiring: all pass')
