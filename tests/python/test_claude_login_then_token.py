"""Connect Claude: the full sign-in first, the long-lived token second (owner).

    python tests/run.py claude_login_then_token     (no network, no real CLI)

Both are kept, the full sign-in first and the token after. One sign-in cannot
give both: a setup-token carries `user:inference` only, the claude.ai connectors
need the full login (`user:mcp_servers`). So the card chains the two
(tests/js/test_claude_login_then_token.js), and the server:
  1. tells the card whether it can (`auth_login_first`): not on a Mac (Keychain
     login), not without a pseudo-terminal;
  2. knows when a connector-capable login runs with no token behind it
     (`backup_missing`);
  3. rings the bell once per sign-in about it, a while after the sign-in (the
     owner may still be on step 2).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, sys, tempfile, time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-claude-first-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    ...

import claude_auth  # noqa: E402
import claude_setup_token  # noqa: E402
import config as cfgmod  # noqa: E402

_breaks = list()
cred2 = 'sk-ant-oat01-' + 'Ab3_x-' * 15 + 'Q9zK'
secret_cred = Path(tempfile.mkdtemp(prefix='naota-claude-cred-')) / '.credentials.json'
claude_auth.login_file = lambda: secret_cred


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  [{additional}]' if not predicate and additional else '')
    )
    if not predicate:
        _breaks.append(label)


def write_signin(scopes=('user:inference', 'user:profile', 'user:mcp_servers'), age=0.0) -> None:
    oauth_obj = {
        'accessToken': 'a',
        'refreshToken': 'r',
        'expiresAt': int(time.time() * 1000) + 3600_000,
        'scopes': list(scopes),
    }
    secret_cred.write_text(json.dumps({'claudeAiOauth': oauth_obj}), encoding='utf-8')
    tmv = time.time() - age + write_signin.n * 1e-3
    write_signin.n += 1
    os.utime(secret_cred, (tmv, tmv))


write_signin.n = 0


def options(llm) -> None:
    cfgmod.write_settings({**cfgmod.read_settings(), 'model': llm})


SUB_val = {'claude_auth': 'subscription'}
TOKMODE = {'claude_auth': 'token', 'claude_oauth_token': cred2}

# ------------------------------------ 1. whether the card chains the two
# ------------------------------------
real_val = claude_setup_token.supported
claude_setup_token.supported = lambda: True
verify(
    'Linux with a pseudo-terminal: the full sign-in first, the token second',
    claude_auth.login_then_token(platform='linux'),
)
verify(
    'CANARY: a Mac keeps the token as the one way in (its login is in the Keychain)',
    not claude_auth.login_then_token(platform='darwin'),
)
claude_setup_token.supported = lambda: False
verify(
    'no pseudo-terminal (Windows): the token is pasted, as before',
    not claude_auth.login_then_token(platform='win32'),
)
claude_setup_token.supported = real_val

# ------------------------------------ 2. a login with nothing behind it
# ------------------------------------
write_signin()
verify(
    'CANARY: signed in fully, no token: the backup is missing',
    claude_auth.backup_missing({'model': SUB_val}),
)
verify(
    'a token saved next to it: nothing missing', not claude_auth.backup_missing({'model': TOKMODE})
)
verify(
    'an API key runs: nothing missing',
    not claude_auth.backup_missing({'model': {'claude_auth': 'api_key', 'anthropic_api_key': 'k'}}),
)
write_signin(scopes=('user:inference',))
verify(
    'a login without the connector scope is not this case',
    not claude_auth.backup_missing({'model': SUB_val}),
)
secret_cred.unlink()
verify('no login file at all: not this case', not claude_auth.backup_missing({'model': SUB_val}))

# ------------------------------------ 3. the bell, once per sign-in, not
# right after it ------------------------------------
claude_auth.login_then_token = lambda platform=None: True
current = time.time()
write_signin()


def llm_with(**kw):
    return {'model': {**SUB_val, **kw}}


verify('no `since` yet: nothing due', claude_auth.backup_remind_key(llm_with(), now=current) == '')
verify(
    'right after the sign-in (step 2 may be on screen): no notice yet',
    claude_auth.backup_remind_key(llm_with(claude_backup_since=current - 60), now=current) == '',
)
k1 = claude_auth.backup_remind_key(
    llm_with(claude_backup_since=current - claude_auth.BACKUP_REMIND_AFTER_S - 60), now=current
)
verify('a while later: due, keyed to that sign-in', k1.startswith('claude-no-backup:'), k1)
write_signin()  # what the CLI does on every access-token refresh
verify(
    'CANARY: a token refresh (the CLI rewrites its login file) does not change the key',
    claude_auth.backup_remind_key(
        llm_with(claude_backup_since=current - claude_auth.BACKUP_REMIND_AFTER_S - 60), now=current
    )
    == k1,
)
verify(
    'once sent, never due again for that sign-in',
    claude_auth.backup_remind_key(
        llm_with(claude_backup_since=current - 9999, claude_backup_reminded=True), now=current
    )
    == '',
)
verify(
    'the token saved: never due',
    claude_auth.backup_remind_key(
        {'model': {**TOKMODE, 'claude_backup_since': current - 9999}}, now=current
    )
    == '',
)
verify(
    'API key chosen (even with the key blank): never due',
    claude_auth.backup_remind_key(
        {'model': {'claude_auth': 'api_key', 'claude_backup_since': current - 9999}}, now=current
    )
    == '',
)
claude_auth.login_then_token = lambda platform=None: False
verify(
    'CANARY: where the card has no Get the backup token button (Windows), the bell stays quiet',
    claude_auth.backup_remind_key(llm_with(claude_backup_since=current - 9999), now=current) == '',
)
claude_auth.login_then_token = lambda platform=None: True
mat = {'claude_backup_since': 1, 'claude_backup_reminded': True}
claude_auth.backup_state_reset(mat, since=current)
verify(
    'a new sign-in on the card restarts the count and allows one notice',
    mat == {'claude_backup_since': int(current)},
)
claude_auth.backup_state_reset(mat)
verify('a token saved or a disconnect clears the state', mat == {})

import main  # noqa: E402

added_val = list()
main.inbox.add = lambda text, **kw: added_val.append((text, kw))
options(SUB_val)
main._claude_backup_soon()
verify(
    'the first probe that finds no backup only starts the count',
    added_val == [] and (cfgmod.read_settings()['model'].get('claude_backup_since') or 0) > 0,
)
m0 = cfgmod.read_settings()['model']
options({**m0, 'claude_backup_since': int(current) - claude_auth.BACKUP_REMIND_AFTER_S - 60})
main._claude_backup_soon()
verify(
    'CANARY: due: the probe rings the bell once, important, and marks it sent',
    len(added_val) == 1
    and added_val[0][1].get('dedup', '').startswith('claude-no-backup:')
    and added_val[0][1].get('level') == 'important'
    and cfgmod.read_settings()['model'].get('claude_backup_reminded'),
    added_val,
)
verify(
    'the notice names the button on the card',
    'Get the backup token' in added_val[0][0]
    or 'L\u1ea5y token d\u1ef1 ph\u00f2ng' in added_val[0][0],
)
verify('the notice has no em or en dash', not any(ch in added_val[0][0] for ch in '\u2014\u2013'))
write_signin()  # a refresh after the notice
for _ in range(3):
    main._claude_backup_soon()
verify(
    'CANARY: refreshes and later probes never ring it again', len(added_val) == 1, len(added_val)
)
added_val.clear()
main._claude_token_save(cred2)
verify(
    "saving the token clears the bell's state",
    not any(
        k in cfgmod.read_settings()['model']
        for k in ('claude_backup_since', 'claude_backup_reminded')
    ),
)
main._claude_backup_soon()
verify('with the token saved, the probe says nothing', added_val == [])
main._claude_token_forget()
options(
    {**cfgmod.read_settings()['model'], 'claude_backup_reminded': True, 'claude_backup_since': 5}
)
main.claude_cli._LOGIN['finalized'] = False
for label in ('_plan_main_signed_in',):
    setattr(main, label, lambda *a, **k: None)
main.connect_health.engine_reconnected = lambda *a, **k: None
main._claude_main_signed_in()
mm = cfgmod.read_settings()['model']
verify(
    'a sign-in on the card restarts the count from now and allows one notice',
    not mm.get('claude_backup_reminded') and mm.get('claude_backup_since', 0) >= int(current),
    mm,
)

invocations = list()
main._claude_account_tokens_soon = lambda: (invocations.append('acc'), 1 / 0)
main._claude_backup_soon = lambda: invocations.append('backup')
main._claude_probe_checks()
verify(
    'the probe runs both Claude checks, one failing never stops the other',
    invocations == ['acc', 'backup'],
    invocations,
)
code_text = (Path(SERVER) / 'main.py').read_text(encoding='utf-8')
verify(
    'the probe hook is the combined one',
    'connect_health.on_probe = _claude_probe_checks' in code_text,
)
verify(
    "the card's status says whether it chains the two",
    'd["auth_login_first"] = claude_auth.login_then_token()' in code_text,
)

print('')
if _breaks:
    print(f'FAILED {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('All passed')
