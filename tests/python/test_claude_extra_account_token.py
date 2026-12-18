"""Extra Claude accounts sign in with a long-lived token too.

    python tests/run.py claude_extra_account_token     (no network; a fake `claude` plays setup-token)

After account 1 moved to a long-lived token from `claude setup-token` (extra
accounts on the "Add an account" button the same way). Their old sign-in
(`claude auth login` into the account's own folder) could run out midway just
like account 1's.

Covered here:
  1. the token is kept in the account's folder, encrypted, readable by this user only, and goes with the folder;
  2. the account counts as signed in, and the card's row gets the token's dates (account 1's from the card's token);
  3. a turn on an extra account runs on that account's token, never account 1's; one without a token runs on its folder;
  4. `claude auth status` for an extra account asks with its own token, never the server's;
  5. END TO END through the API: Add an account -> the link -> the code -> the token is in the folder and the account
     is on the card; a browser that finishes without a code is caught by the poll; cancelling stops the command;
  6. a week before an extra account's token ends, one bell notice a day names that account."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import stat
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-extra-token-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import config as cfgmod  # noqa: E402
import plan_accounts  # noqa: E402

_breaks = []
CLAUDE_val = 'anthropic-cli'
TOK1 = 'sk-ant-oat01-' + 'One1_-' * 15 + 'AAAA'
TOK2 = 'sk-ant-oat01-' + 'Two2_-' * 15 + 'BBBB'


def verify(label2, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label2
        + (f'  [{additional}]' if not predicate and additional else '')
    )
    if not predicate:
        _breaks.append(label2)


# ------------------------------------ 1. Kept in the folder, encrypted
# ------------------------------------
directory = plan_accounts.home(CLAUDE_val, 'acc2')
verify(
    'an extra account has its own folder', directory is not None and directory.exists(), directory
)
verify(
    "CANARY: the token is saved in the account's folder",
    plan_accounts.save_claude_token(directory, TOK2),
)
handle = Path(directory) / plan_accounts._CLAUDE_TOKEN
unparsed = handle.read_text(encoding='utf-8')
verify('encrypted on disk', TOK2 not in unparsed, unparsed[:80])
verify(
    'readable by this user only',
    os.name != 'posix' or stat.S_IMODE(handle.stat().st_mode) == 0o600,
    oct(stat.S_IMODE(handle.stat().st_mode)),
)
verify('and reads back as is', plan_accounts.claude_token(directory) == TOK2)
verify(
    'no folder, no token',
    plan_accounts.claude_token(None) == '' and not plan_accounts.save_claude_token(None, TOK2),
)

# ------------------------------------ 2. Signed in, and the row's dates
# ------------------------------------
conf = cfgmod.read_settings()
mat = conf['model']
plan_accounts.add(mat, CLAUDE_val, 'acc2', 'Work')
mat.update(
    claude_auth='token',
    claude_oauth_token=TOK1,
    claude_oauth_token_at=int(time.time()) - 10 * 86400,
)
cfgmod.write_settings(conf)
verify(
    'CANARY: an extra account on a token counts as signed in',
    plan_accounts.signed_in(CLAUDE_val, 'acc2'),
)
rows = {ret['id']: ret for ret in plan_accounts.view(cfgmod.read_settings()['model'], CLAUDE_val)}
r2, r1 = rows.get('acc2') or {}, rows.get(plan_accounts.MAIN) or {}
verify(
    "the extra account's row gets its token's dates",
    r2.get('token_set') and r2.get('token_days_left') == 365,
    r2,
)
verify(
    "account 1's row gets the card's token dates",
    r1.get('token_set') and r1.get('token_days_left') == 355,
    r1,
)
verify('never a token in the rows', TOK1 not in json.dumps(rows) and TOK2 not in json.dumps(rows))

# ------------------------------------ 3. A turn on an extra account runs on
# its own token ------------------------------------


class _Eng:
    def _options(self):
        return SimpleNamespace(env={'PATH': '/bin', 'CLAUDE_CODE_OAUTH_TOKEN': TOK1})


e2_val = _Eng()
plan_accounts.use(e2_val, CLAUDE_val, 'acc2')
env = e2_val._options().env
verify(
    "CANARY: an extra account runs on ITS token, never account 1's",
    env.get('CLAUDE_CODE_OAUTH_TOKEN') == TOK2 and env.get('CLAUDE_CONFIG_DIR') == str(directory),
    env,
)
plan_accounts.home(CLAUDE_val, 'acc3')
e3_val = _Eng()
plan_accounts.use(e3_val, CLAUDE_val, 'acc3')
verify(
    "an extra account still on its old sign-in runs on its folder, without account 1's token",
    'CLAUDE_CODE_OAUTH_TOKEN' not in e3_val._options().env,
)
e1_val = _Eng()
plan_accounts.use(e1_val, CLAUDE_val, plan_accounts.MAIN)
verify(
    "account 1 keeps the card's token", e1_val._options().env.get('CLAUDE_CODE_OAUTH_TOKEN') == TOK1
)

# ------------------------------------ 4. `claude auth status` for an extra
# account ------------------------------------
import claude_cli  # noqa: E402

observed = {}
_real_execute = claude_cli.subprocess.run
_real_find_val = claude_cli.find_claude_cli


def _stub_execute(args, **kw):
    observed['env'] = kw.get('env') or {}
    return SimpleNamespace(
        stdout=json.dumps({'loggedIn': True, 'authMethod': 'oauth_token'}), returncode=0
    )


os.environ['CLAUDE_CODE_OAUTH_TOKEN'] = 'sk-ant-oat01-server-wide-token-xxxxxxxxxxxxxxxx'
claude_cli.find_claude_cli = lambda: '/usr/bin/claude'
claude_cli.subprocess.run = _stub_execute
st2_val = claude_cli.auth_status_folder(directory)
env2 = dict(observed.get('env') or {})
claude_cli.auth_status_folder(plan_accounts.home(CLAUDE_val, 'acc3'))
env3 = dict(observed.get('env') or {})
claude_cli.subprocess.run = _real_execute
claude_cli.find_claude_cli = _real_find_val
os.environ.pop('CLAUDE_CODE_OAUTH_TOKEN', None)
verify(
    "CANARY: an extra account's status is asked with its own token",
    env2.get('CLAUDE_CODE_OAUTH_TOKEN') == TOK2 and st2_val.get('connected'),
    env2.get('CLAUDE_CODE_OAUTH_TOKEN'),
)
verify(
    "never with the server's token",
    'CLAUDE_CODE_OAUTH_TOKEN' not in env3,
    env3.get('CLAUDE_CODE_OAUTH_TOKEN'),
)

# ------------------------------------ 5. END TO END through the API
# ------------------------------------
import claude_setup_token  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

stub = r"""#!/usr/bin/env python3
import os, sys, time
if sys.argv[1:] == ["--version"]:   # Every sign-in first checks the CLI is new enough
    print("2.1.332 (Claude Code)"); sys.exit(0)
if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
    print("token leaked into setup-token"); sys.exit(3)
url = "https://claude.ai/oauth/authorize?Extra42"
sys.stdout.write("Welcome\r\n\x1b]8;;" + url + "\x07" + url + "\x1b]8;;\x07\r\n Paste code here if prompted > ")
sys.stdout.flush()
if os.environ.get("FAKE_MODE") == "browser":
    time.sleep(0.5)
else:
    code = sys.stdin.readline().strip()
    if code != "good#state":
        sys.stdout.write("\r\nOAuth error: That code wasn't accepted.\r\n"); sys.stdout.flush(); time.sleep(30); sys.exit(1)
cfg = os.environ.get("CLAUDE_CONFIG_DIR", "")
tok = "sk-ant-oat01-" + ("Acc4_-" if cfg.endswith(os.sep + "claude") else "Main_-") * 15 + "CCCC"
sys.stdout.write("\r\nYour OAuth token (valid for 1 year):\r\n\r\n" + tok + "\r\n\r\nStore this token securely.\r\n")
sys.stdout.flush(); time.sleep(0.3)
"""
TOK4 = 'sk-ant-oat01-' + 'Acc4_-' * 15 + 'CCCC'
stub2 = Path(tempfile.mkdtemp(prefix='fake-claude-')) / 'claude'
stub2.write_text(stub, encoding='utf-8')
stub2.chmod(stub2.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

if not claude_setup_token.supported():
    print('skip the end-to-end checks: no pseudo-terminal on this machine')
else:
    main.find_claude_cli = lambda: str(stub2)
    main.warm_pool.POOL.drop_kind = lambda kind: None
    ch = TestClient(main.app, base_url='http://127.0.0.1:8080')
    ret = ch.post(
        '/plan-accounts/login-start', json={'provider': CLAUDE_val, 'label': 'Shop'}
    ).json()
    aid_val = ret.get('account_id')
    verify(
        'CANARY: Add an account gives the sign-in link and asks for a code',
        ret.get('ok')
        and ret.get('url') == 'https://claude.ai/oauth/authorize?Extra42'
        and ret.get('needs_code'),
        ret,
    )
    broken = ch.post(
        '/plan-accounts/login-code',
        json={'provider': CLAUDE_val, 'account_id': aid_val, 'code': 'wrong'},
    ).json()
    verify(
        'a refused code says so and adds nothing',
        broken.get('ok') is False and 'accepted' in broken.get('error', ''),
        broken,
    )
    claude_setup_token.stop()
    ret = ch.post(
        '/plan-accounts/login-start',
        json={'provider': CLAUDE_val, 'label': 'Shop', 'account_id': aid_val},
    ).json()
    entry = ch.post(
        '/plan-accounts/login-code',
        json={'provider': CLAUDE_val, 'account_id': aid_val, 'code': 'good#state'},
    ).json()
    f4_val = plan_accounts.home(CLAUDE_val, aid_val)
    identifiers = [
        first2['id']
        for first2 in plan_accounts.accounts(cfgmod.read_settings()['model'], CLAUDE_val)
    ]
    verify(
        'CANARY: the code gives the account its own token, kept in its folder',
        entry.get('ok') and entry.get('connected') and plan_accounts.claude_token(f4_val) == TOK4,
        entry,
    )
    verify(
        'and the account is on the card, named',
        aid_val in identifiers
        and any(
            first2['label'] == 'Shop'
            for first2 in plan_accounts.accounts(cfgmod.read_settings()['model'], CLAUDE_val)
        ),
        identifiers,
    )
    verify(
        'the command was stopped and forgets the token',
        claude_setup_token.poll() == {'waiting': False},
    )
    verify(
        "account 1's token is untouched",
        cfgmod.read_settings()['model']['claude_oauth_token'] == TOK1,
    )

    # A browser on the machine running Naota finishes it without a code: the poll keeps the token.
    os.environ['FAKE_MODE'] = 'browser'
    ret = ch.post(
        '/plan-accounts/login-start', json={'provider': CLAUDE_val, 'label': 'Home'}
    ).json()
    aid5 = ret.get('account_id')
    received = {}
    for _ in range(40):
        received = ch.get(
            f'/plan-accounts/login-poll?provider={CLAUDE_val}&account_id={aid5}'
        ).json()
        if received.get('connected'):
            break
        time.sleep(0.2)
    verify(
        'a sign-in finished in the browser is caught by the poll',
        received.get('connected')
        and plan_accounts.claude_token(plan_accounts.home(CLAUDE_val, aid5)),
        received,
    )
    os.environ.pop('FAKE_MODE', None)

    ret = ch.post(
        '/plan-accounts/login-start', json={'provider': CLAUDE_val, 'label': 'Later'}
    ).json()
    ch.post(
        '/plan-accounts/login-cancel',
        json={'provider': CLAUDE_val, 'account_id': ret.get('account_id')},
    )
    verify(
        "cancelling stops the command and drops the unfinished account's folder",
        claude_setup_token.poll() == {'waiting': False}
        and not (
            plan_accounts.home(CLAUDE_val, ret.get('account_id'), create=False)
            or Path('/nonexistent')
        ).exists(),
    )

# ------------------------------------ 6. The reminder a week before an extra
# account's token ends ------------------------------------
chime = []
main.inbox.add = lambda text, **kw: chime.append((text, kw))
main._claude_account_tokens_soon()
verify('a fresh token: no reminder', chime == [], chime)
tf_val = Path(directory) / plan_accounts._CLAUDE_TOKEN
entry = json.loads(tf_val.read_text(encoding='utf-8'))
entry['at'] = int(time.time()) - 360 * 86400
tf_val.write_text(json.dumps(entry), encoding='utf-8')
main._claude_account_tokens_soon()
verify(
    'CANARY: a week before, one bell notice names the account and the step',
    len(chime) == 1
    and 'Work' in chime[0][0]
    and chime[0][1].get('dedup', '').startswith('claude-token-soon:acc2:'),
    chime,
)

print()
if _breaks:
    print(f'FAILED {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('All passed')
