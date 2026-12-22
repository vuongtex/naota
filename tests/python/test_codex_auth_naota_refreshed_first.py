"""When Naota renews the ChatGPT token before Codex does, the used-up token must never come back.

    python tests/run.py codex_auth_naota_refreshed_first     (offline; CODEX_HOME is a temp folder)

The bug in the wild: ChatGPT signed out out of nowhere, together with Claude Code. What happened:

    Naota and ~/.codex/auth.json both hold pair R1 (Naota had bridged it)
    a bot / image / voice turn / model list asks valid_creds -> Naota renews -> settings R2, file still R1
    the next Codex turn runs write_codex_auth, sees the file differ, assumes Codex renewed, copies R1 back
    R2 is gone, R1 is already spent at OpenAI -> "refresh token was already used" everywhere

The opposite order (Codex renews first) lives in `tests/python/test_codex_auth_khong_giam_len_nhau.py`.
This file covers Naota renewing first, and several renewals racing each other.
"""

import base64
import json
import os
import sys
import tempfile
import threading
import time

from _paths import ROOT, SERVER  # noqa: E402,F401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-codex-first-')
os.environ['CODEX_HOME'] = tempfile.mkdtemp(prefix='naota-codex-first-home-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import config as cfgmod  # noqa: E402
import openai_oauth  # noqa: E402

RED = []


def check(label, passed, detail=None):
    line = ('ok   ' if passed else 'FAIL ') + label
    if not passed and detail is not None:
        line += f'  [{detail}]'
    print(line)
    if not passed:
        RED.append(label)


def fake_jwt(payload):
    """header.payload.signature with a readable payload; Naota only decodes the middle part."""
    middle = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
    return f'x.{middle}.y'


def access_token(label, expires):
    """A ChatGPT-style access token that carries a label (for debugging) and its expiry."""
    return fake_jwt({'name': label, 'exp': int(expires)})


ACCOUNT = 'acc-1'
IDENTITY = fake_jwt(
    {'https://api.openai.com/auth': {'chatgpt_account_id': ACCOUNT, 'chatgpt_plan_type': 'plus'}}
)


def naota_holds(refresh, access, expires_at):
    """Put a token pair into Naota's own settings."""
    settings = cfgmod.read_settings()
    settings['model']['openai_oauth'] = dict(
        refresh_token=refresh,
        access_token=access,
        id_token=IDENTITY,
        account_id=ACCOUNT,
        plan='plus',
        expires_at=expires_at,
    )
    cfgmod.write_settings(settings)


def codex_file_holds(refresh, access):
    """Put a token pair into Codex's auth.json, shaped the way the Codex CLI writes it."""
    path = openai_oauth._codex_auth_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tokens = dict(refresh_token=refresh, access_token=access, id_token=IDENTITY, account_id=ACCOUNT)
    path.write_text(json.dumps({'OPENAI_API_KEY': None, 'tokens': tokens}), encoding='utf-8')


def naota_refresh():
    return (cfgmod.read_settings()['model'].get('openai_oauth') or {}).get('refresh_token')


def codex_file():
    return openai_oauth.doc_codex_auth()


class TokenEndpoint:
    """Stands in for OpenAI's token URL: every refresh token is accepted exactly once."""

    def __init__(self):
        self.used = set()
        self.calls = []
        self.lock = threading.Lock()

    def reset(self, *already_used):
        self.used = set(already_used)
        self.calls = []

    def post(self, url, data=None, **_kw):
        token = (data or {}).get('refresh_token')
        with self.lock:
            self.calls.append(token)
        time.sleep(0.05)  # wide enough for racing threads to overlap
        with self.lock:
            if token in self.used:
                raise RuntimeError('refresh token was already used')
            self.used.add(token)
            number = len(self.used) + 1
        return _Reply(
            access_token=access_token(f'AT{number}', time.time() + 3600),
            refresh_token=f'R{number}',
            id_token=IDENTITY,
            expires_in=3600,
        )


class _Reply:
    def __init__(self, **body):
        self.body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


openai = TokenEndpoint()
openai_oauth.httpx.post = openai.post

T0 = time.time()
EXPIRED_AT1 = access_token('AT1', T0 - 100)
LIVE_AT2 = access_token('AT2', T0 + 3600)


def alive(creds):
    return bool(creds) and not creds.get('stale')


# ---- A. The reported case: Naota renews, then Codex takes a turn ----
openai.reset()
naota_holds('R1', EXPIRED_AT1, T0 - 160)
codex_file_holds('R1', EXPIRED_AT1)  # same pair on both sides, as after a bridge
got = openai_oauth.valid_creds()
check('Naota renews exactly once, using R1', openai.calls == ['R1'] and alive(got), openai.calls)
check("Naota's settings now carry R2", naota_refresh() == 'R2', naota_refresh())
check(
    'CANARY: R2 is copied into Codex auth.json right away',
    codex_file().get('refresh_token') == 'R2',
    codex_file().get('refresh_token'),
)
openai_oauth.write_codex_auth()
check(
    'CANARY: the following Codex turn does not restore the spent R1',
    naota_refresh() == 'R2',
    naota_refresh(),
)

# ---- B. The file kept the old pair (an older Naota only updated its settings) ----
openai.reset('R1')
naota_holds('R2', LIVE_AT2, T0 + 3540)
codex_file_holds('R1', EXPIRED_AT1)
wrote = openai_oauth.write_codex_auth()
check('CANARY: an older pair in the file is ignored', naota_refresh() == 'R2', naota_refresh())
check(
    'and the file gets the live pair written over it',
    wrote is True and codex_file().get('refresh_token') == 'R2',
    codex_file(),
)

# Once AT2 expires, the renewal must use Naota's R2, not the stale R1 still in the file.
openai.calls = []
naota_holds('R2', access_token('AT2', T0 - 10), T0 - 70)
codex_file_holds('R1', EXPIRED_AT1)
got = openai_oauth.valid_creds()
check('renewal after expiry uses R2, never the older R1 from the file', openai.calls == ['R2'], openai.calls)
check('the renewed session works', alive(got), got)

# ---- C. Codex genuinely renewed (its pair is newer): Naota adopts it ----
openai.reset()
naota_holds('R5', access_token('AT5', T0 - 10), T0 - 70)
codex_file_holds('R6', access_token('AT6', T0 + 3600))
openai_oauth.valid_creds()
check(
    'a newer pair in the file is adopted with no call to OpenAI',
    openai.calls == [] and naota_refresh() == 'R6',
    (openai.calls, naota_refresh()),
)
naota_holds('R5', access_token('AT5', T0 + 100), T0 + 40)
codex_file_holds('R7', access_token('AT7', T0 + 3600))
openai_oauth.write_codex_auth()
check('write_codex_auth adopts a newer pair from the file', naota_refresh() == 'R7', naota_refresh())

# ---- D. Four callers renew at the same moment ----
openai.reset()
naota_holds('R1', EXPIRED_AT1, T0 - 160)
codex_file_holds('R1', EXPIRED_AT1)
answers = []
workers = [threading.Thread(target=lambda: answers.append(openai_oauth.valid_creds())) for _ in '1234']
for w in workers:
    w.start()
for w in workers:
    w.join()
check('CANARY: four racing callers send a single renewal', openai.calls == ['R1'], openai.calls)
check(
    'and all four come back with a working token',
    len(answers) == 4 and all(alive(a) for a in answers),
    answers,
)

# ---- E. Proof the canaries bite: the old "different means newer" rule loses the session ----
openai.reset('R1')
naota_holds('R2', LIVE_AT2, T0 + 3540)
codex_file_holds('R1', EXPIRED_AT1)
openai_oauth._nhan_token_tu_codex(codex_file())
check(
    'CANARY check: the old rule did put the spent R1 back',
    naota_refresh() == 'R1',
    naota_refresh(),
)

print()
if RED:
    print(f'FAILED {len(RED)}: {RED}')
    sys.exit(1)
print('All passed')
