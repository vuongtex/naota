"""Sign in to GitHub with one button: the device flow of the NAOTA GitHub App.

    python tests/run.py github_oauth      (no network: a local fake GitHub serves both github.com and the API)

Covered:
  1. Start asks GitHub for a code with the Naota app's client id and returns
     what the card shows.
  2. Polls respect GitHub's interval (an early poll never reaches GitHub),
     `slow_down` lengthens it.
  3. An approved sign-in stores the token encrypted, as source "app"; status
     never returns it and reports installs.
  4. Cancel on GitHub, an expired code and a poll with nothing started each
     end with a plain reason.
  5. An expiring token is renewed with its refresh token; a refused renewal
     reads as signed out.
  6. The poll route stores the token server side and never sends it to the
     browser.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile
import time

_STATE = tempfile.mkdtemp(prefix='naota-gh-oauth-')
os.environ['NAOTA_STATE_DIR'] = _STATE

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

from _fake_github import FakeGitHub, GOOD_TOKEN  # noqa: E402

fake = FakeGitHub(scopes=None)  # GitHub App tokens carry no X-OAuth-Scopes header
os.environ['NAOTA_GITHUB_API'] = fake.url
os.environ['NAOTA_GITHUB_WEB'] = fake.url

import config  # noqa: E402
import github_oauth  # noqa: E402
import github_repos  # noqa: E402

_failures = []


def expect(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _failures.append(name)


def due():
    """Skip the wait between polls, as if the interval had passed."""
    github_oauth._pending['next_at'] = 0


def reset_device(**kw):
    fake.device.update(
        {
            'pending': 1,
            'slow': False,
            'deny': False,
            'expires_in': 0,
            'refresh_token': '',
            'refreshed_token': '',
            'polls': 0,
            **kw,
        }
    )
    fake.device['client_ids'].clear()


# ---- 1. Start ---- No app registered yet: the card offers only a token and
# the button never reaches GitHub.
expect(
    'with no app registered the sign-in is off',
    github_oauth.available() is False and github_repos.status()['app_signin'] is False,
)
try:
    github_oauth.start()
    expect('start without an app says so', False)
except github_oauth.OAuthError as e:
    expect('start without an app says so', 'token' in str(e) and not fake.device['client_ids'])
os.environ['NAOTA_GITHUB_CLIENT_ID'] = 'Iv23test-client'
expect(
    "the app's client id comes from the environment",
    github_oauth.client_id() == 'Iv23test-client' and github_oauth.available() is True,
)
expect(
    'repos are picked on the NAOTA app page',
    github_oauth.install_url() == 'https://github.com/apps/naota/installations/new',
)
reset_device(pending=2, slow=True)
d = github_oauth.start()
expect('start returns the code to type', d['user_code'] == 'ABCD-1234')
expect(
    'start returns the page to type it on',
    d['verification_uri'] == 'https://github.com/login/device',
)
expect("start sends the app's client id", fake.device['client_ids'] == ['Iv23test-client'])
expect('the device code stays in the server', 'dev-123' not in json.dumps(d))

# == 2. Interval ==
expect('a poll before the interval is pending', github_oauth.poll()['status'] == 'pending')
expect('... and never reaches GitHub', fake.device['polls'] == 0)
due()
expect('slow_down reads as pending', github_oauth.poll()['status'] == 'pending')
expect('slow_down lengthens the interval', github_oauth._pending['interval'] == 2)
expect('the next poll waits for it', github_oauth._pending['next_at'] > time.time() + 1)
due()
expect('authorization_pending reads as pending', github_oauth.poll()['status'] == 'pending')

# == 3. Approved ==
due()
output = github_oauth.poll()
expect(
    'an approved sign-in hands the token over',
    output['status'] == 'done' and output['token']['access_token'] == GOOD_TOKEN,
)
expect('a finished sign-in leaves nothing pending', github_oauth.pending() is False)
st = github_repos.connect_app(output['token'])
expect(
    'the connection is stored as signed in with the app', st['connected'] and st['source'] == 'app'
)
expect('the login is shown', st['login'] == 'tester')
expect('an app token is not flagged for missing scopes', st['missing'] == [])
# Real GitHub sends an EMPTY X-OAuth-Scopes header for GitHub App tokens
# (every sign-in showed "missing repo, workflow"). Empty must read as "no
# scopes to check", not "no scopes granted".
fake.scopes = ''
st = github_repos.connect_app(output['token'])
expect('an empty scopes header on an app token is not flagged either', st['missing'] == [])
conn = github_repos._read_conn()
conn['missing'] = ['repo', 'workflow']
github_repos._write_conn(conn)
expect(
    'a stale missing-scopes flag stored for an app sign-in is not shown',
    github_repos.status()['missing'] == [],
)
fake.scopes = None
expect('status says the app is installed somewhere', st['installs'] == 1)
expect('status carries the install link', 'naota' in st['install_url'])
expect('status never returns the token', GOOD_TOKEN not in json.dumps(st))
raw = json.loads(config.SETTINGS_PATH.read_text(encoding='utf-8'))
expect('the token is not stored in clear', GOOD_TOKEN not in json.dumps(raw))
expect('Naota uses the app token for GitHub', github_repos.token() == GOOD_TOKEN)
fake.installs = 0
github_repos._INSTALL_CACHE.update(at=0.0, n=-1)
expect('signed in with no repo picked says so', github_repos.status()['installs'] == 0)
fake.installs = 1
github_repos.disconnect()
expect(
    'disconnect forgets the app token',
    github_repos.status()['connected'] is False and github_repos.token() == '',
)

# == 4. Failures ==
reset_device(pending=0, deny=True)
github_oauth.start()
due()
output = github_oauth.poll()
expect(
    'Cancel on GitHub ends the sign-in with a reason',
    output['status'] == 'error' and output['error'],
)
expect('... and clears it', github_oauth.pending() is False)
expect('a poll with nothing started is an error', github_oauth.poll()['status'] == 'error')
reset_device()
github_oauth.start()
github_oauth._pending['expires_at'] = time.time() - 1
expect('an expired code is an error', github_oauth.poll()['status'] == 'error')
reset_device()
github_oauth.start()
github_oauth.cancel()
expect('cancel drops the pending sign-in', github_oauth.pending() is False)

# == 5. Expiring tokens ==
reset_device(pending=0, expires_in=28800, refresh_token='ghr_first', refreshed_token='ghu_renewed')
github_oauth.start()
due()
output = github_oauth.poll()
expect('an expiring token keeps its expiry', output['token']['expires_at'] > time.time())
github_repos.connect_app(output['token'])
raw = json.loads(config.SETTINGS_PATH.read_text(encoding='utf-8'))
expect('the refresh token is not stored in clear', 'ghr_first' not in json.dumps(raw))
expect('a fresh token is used as is', github_repos.token() == GOOD_TOKEN)
config.update_settings({'github': {'expires_at': time.time() - 5}})
expect('an expired token is renewed', github_repos.token() == 'ghu_renewed')
conn = github_repos._read_conn()
expect(
    'the renewed token and its new refresh token are kept',
    conn['token'] == 'ghu_renewed' and conn['refresh_token'] == 'ghr_next',
)
config.update_settings({'github': {'expires_at': time.time() - 5}})
fake.device['refreshed_token'] = ''
expect(
    'a refused renewal reads as signed out',
    github_repos.token() == '' and github_repos.status()['connected'] is False,
)
github_repos.disconnect()

# == 6. Route ==
try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import routes.github as gh_routes
except Exception as e:  # pragma: no cover
    print(f'skip route checks: {type(e).__name__}: {e}')
else:
    app = FastAPI()
    gh_routes.register(app, gh_routes.GitHubDeps(brain_root=lambda b: b))
    c = TestClient(app)
    reset_device(pending=1)
    r = c.post('/github/oauth/start').json()
    expect('the start route returns the code', r['ok'] and r['user_code'] == 'ABCD-1234')
    due()
    r = c.post('/github/oauth/poll').json()
    expect('the poll route says pending', r['ok'] and r['status'] == 'pending')
    due()
    r = c.post('/github/oauth/poll').json()
    expect(
        'the poll route connects', r['ok'] and r['status'] == 'connected' and r['source'] == 'app'
    )
    expect('the poll route never sends the token to the browser', GOOD_TOKEN not in json.dumps(r))
    r = c.post('/github/oauth/poll').json()
    expect('polling again after success is a plain error', r['ok'] is False and r['error'])
    expect('cancel route answers', c.post('/github/oauth/cancel').json()['ok'] is True)

fake.close()
print(f"\n{'FAILED ' + str(len(_failures)) if _failures else 'all ok'}")
sys.exit(1 if _failures else 0)
