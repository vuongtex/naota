"""Claude Code on a long-lived token from `claude setup-token`.

    python tests/run.py claude_long_token     (no network; a fake `claude` plays setup-token in a pseudo-terminal)

Owner's report that day: Claude Code's sign-in "reached its time limit and
cannot be renewed" and every bot and job stopped. A one-year token made by
`claude setup-token` and handed to the CLI as CLAUDE_CODE_OAUTH_TOKEN is
Anthropic's own answer for unattended runs. The Models card now has a third
"Runs on" choice: the long-lived token, got with one button (Naota runs the
command: link, then the code the page shows) or pasted.

Covered here:
  1. claude_auth: the `token` mode, the env every `claude` gets, the token's check and its year;
  2. the token is a secret: encrypted on disk, never in /settings;
  3. saving, removing, and Disconnect on the card (which also forgets it);
  4. an extra Claude account never runs on account 1's token;
  5. `claude auth status` is asked with the token, and the engine light counts it (red once it expired);
  6. claude_setup_token against a fake `claude`: the link, the code, the token caught even when wrapped, a refused code."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import stat
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-long-token-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import claude_auth  # noqa: E402
import claude_setup_token  # noqa: E402
import config as cfgmod  # noqa: E402

# A connector-capable login on this machine would run first
# (claude_auth.login_first); these tests are about the token alone, so they
# see no login file.
claude_auth.login_file = (
    lambda: Path(tempfile.mkdtemp(prefix='naota-no-login-')) / '.credentials.json'
)

_breaks = []
cred = 'sk-ant-oat01-' + 'Ab3_x-' * 15 + 'Q9zK'


def verify(name, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + (f'  [{additional}]' if not predicate and additional else '')
    )
    if not predicate:
        _breaks.append(name)


# ------------------------------------ 1. claude_auth
# ------------------------------------
def _text_s(**mat):
    return {'model': dict(mat)}


verify(
    'CANARY: token mode hands the token to `claude` as CLAUDE_CODE_OAUTH_TOKEN',
    claude_auth.env_cho_cli(_text_s(claude_auth='token', claude_oauth_token=cred))
    == {'CLAUDE_CODE_OAUTH_TOKEN': cred},
)
verify(
    "token mode with no token falls back to the machine's own sign-in",
    claude_auth.env_cho_cli(_text_s(claude_auth='token')) == {},
)
verify(
    'the signed-in plan passes nothing, even with a token saved',
    claude_auth.env_cho_cli(_text_s(claude_auth='subscription', claude_oauth_token=cred)) == {},
)
verify(
    'API key mode still passes the key',
    claude_auth.env_cho_cli(_text_s(claude_auth='api_key', anthropic_api_key='sk-ant-api03-x'))
    == {'ANTHROPIC_API_KEY': 'sk-ant-api03-x'},
)
verify(
    'an unknown mode is the signed-in plan',
    claude_auth.che_do(_text_s(claude_auth='weird')) == 'subscription',
)
verify(
    'a token runs the plan (on_plan), an API key does not',
    claude_auth.on_plan(_text_s(claude_auth='token', claude_oauth_token=cred))
    and not claude_auth.on_plan(_text_s(claude_auth='api_key', anthropic_api_key='k')),
)
verify(
    'a setup-token is recognised, pasted with stray spaces and a line break',
    claude_auth.valid_token('  ' + cred[:40] + '\n' + cred[40:] + ' '),
)
verify(
    'an API key or a login code is not a token',
    not claude_auth.valid_token('sk-ant-api03-' + 'a' * 40)
    and not claude_auth.valid_token('abc#def')
    and not claude_auth.valid_token('sk-ant-oat01-short'),
)
now = time.time()
info = claude_auth.token_info(
    _text_s(claude_oauth_token=cred, claude_oauth_token_at=now - 10 * 86400), now=now
)
verify(
    "the token's year counts from the day it was saved",
    info.get('set')
    and info.get('tail') == 'Q9zK'
    and info.get('days_left') == 355
    and not info.get('expired'),
    info,
)
verify('never the token itself in what the card reads', cred not in json.dumps(info))
prior = claude_auth.token_info(
    _text_s(claude_oauth_token=cred, claude_oauth_token_at=now - 366 * 86400), now=now
)
verify('a token past its year is expired', prior.get('expired') is True, prior)

# ------------------------------------ 2-3. secret on disk, /settings,
# save/remove/disconnect ------------------------------------
import main  # noqa: E402

conf = cfgmod.read_settings()
conf['model']['claude_oauth_token'] = cred
cfgmod.write_settings(conf)
unparsed = Path(
    cfgmod.SETTINGS_PATH
    if hasattr(cfgmod, 'SETTINGS_PATH')
    else Path(cfgmod.STATE_DIR) / 'settings.json'
)
on_disk = unparsed.read_text(encoding='utf-8') if unparsed.exists() else ''
verify(
    'CANARY: the token is encrypted on disk', bool(on_disk) and cred not in on_disk, str(unparsed)
)
verify('and reads back as is', cfgmod.read_settings()['model']['claude_oauth_token'] == cred)
view_val = main.settings_get()
verify(
    'CANARY: /settings never carries the token',
    cred not in json.dumps(view_val, ensure_ascii=False),
)
claude_val = next(pth for pth in view_val['model']['providers'] if pth['id'] == 'anthropic-cli')
verify(
    'the Claude card gets its dates and last 4 characters',
    (claude_val.get('auth_token') or {}).get('tail') == 'Q9zK',
    claude_val.get('auth_token'),
)
conf = cfgmod.read_settings()
conf['model']['claude_oauth_token'] = ''
cfgmod.write_settings(conf)

invocations = []
_REAL_inspect, _REAL_rejoined = (
    main.connect_health.probe_engines,
    main.connect_health.engine_reconnected,
)
main.warm_pool.POOL.drop_kind = lambda kind: invocations.append(('drop', kind))
main.connect_health.engine_reconnected = lambda name: invocations.append(('reconnected', name))
main.connect_health.probe_engines = lambda: invocations.append(('probe',))
main._SIGNED_OUT['anthropic-cli'] = time.time() + 600

broken = main._claude_token_save('sk-ant-api03-' + 'a' * 40)
verify(
    'an API key pasted as a token is refused with a sentence',
    broken.get('ok') is False and 'sk-ant-oat01-' in broken['error'],
)
good2 = main._claude_token_save(' ' + cred + '\n')
mat = cfgmod.read_settings()['model']
verify(
    'CANARY: saving switches Claude Code to the token',
    good2.get('ok')
    and mat['claude_auth'] == 'token'
    and mat['claude_oauth_token'] == cred
    and mat['claude_oauth_token_at'] > 0,
    good2,
)
verify(
    'the answer names the token without showing it',
    cred not in json.dumps(good2) and good2['token']['tail'] == 'Q9zK',
)
verify(
    'warm `claude` processes are dropped and the light goes green',
    ('drop', 'claude') in invocations and ('reconnected', 'claude') in invocations,
    invocations,
)
verify(
    'the signed-out mark of the card is lifted at once', not main._signed_out_until('anthropic-cli')
)
verify(
    'every `claude` now runs on it', claude_auth.env_cho_cli() == {'CLAUDE_CODE_OAUTH_TOKEN': cred}
)

ret = main.claude_token_remove()
mat = cfgmod.read_settings()['model']
verify(
    'removing forgets it and goes back to the signed-in plan',
    ret.get('removed') is True
    and not mat['claude_oauth_token']
    and mat['claude_auth'] == 'subscription',
    (ret, mat['claude_auth']),
)

main._claude_token_save(cred)
main.claude_auth_logout = lambda: {'ok': True}
main.claude_logout()
mat = cfgmod.read_settings()['model']
verify(
    'CANARY: Disconnect on the card also forgets the token',
    not mat['claude_oauth_token'] and mat['claude_auth'] == 'subscription',
)

# ------------------------------------ 4. an extra account never uses account
# 1's token ------------------------------------
import plan_accounts  # noqa: E402


class _Eng:
    def _options(self):
        return SimpleNamespace(env={'PATH': '/bin', 'CLAUDE_CODE_OAUTH_TOKEN': cred})


additional = _Eng()
plan_accounts._claude_use(additional, '/tmp/acc2')
env = additional._options().env
verify(
    "CANARY: an extra account runs on its own folder, without account 1's token",
    env.get('CLAUDE_CONFIG_DIR') == '/tmp/acc2' and 'CLAUDE_CODE_OAUTH_TOKEN' not in env,
    env,
)
main_account_item = _Eng()
plan_accounts._claude_use(main_account_item, None)
verify(
    'account 1 keeps it', main_account_item._options().env.get('CLAUDE_CODE_OAUTH_TOKEN') == cred
)

# ------------------------------------ 5. `claude auth status` and the engine
# light ------------------------------------
import claude_cli  # noqa: E402
import connect_health  # noqa: E402

connect_health.probe_engines, connect_health.engine_reconnected = _REAL_inspect, _REAL_rejoined

observed = {}
_real_execute = claude_cli.subprocess.run


def _stub_execute(args, **kw):
    observed['env'] = kw.get('env')
    return SimpleNamespace(
        stdout=json.dumps({'loggedIn': True, 'authMethod': 'oauth_token'}), returncode=0
    )


claude_cli.find_claude_cli = lambda: '/usr/bin/claude'
claude_cli.subprocess.run = _stub_execute
conf = cfgmod.read_settings()
conf['model'].update(
    claude_auth='token', claude_oauth_token=cred, claude_oauth_token_at=int(time.time())
)
cfgmod.write_settings(conf)
claude_cli.auth_quen_cache()
st_val = claude_cli.auth_status(bo_qua_cache=True)
claude_cli.subprocess.run = _real_execute
verify(
    'CANARY: `claude auth status` is asked with the token',
    (observed.get('env') or {}).get('CLAUDE_CODE_OAUTH_TOKEN') == cred,
)
verify(
    'and a token is a sign-in method, not a plan name',
    st_val.get('connected')
    and st_val.get('plan') == ''
    and st_val.get('auth_method') == 'oauth_token',
    st_val,
)

connect_health.engines_in_use = lambda: {'claude'}
connect_health.probe_claude_credentials = lambda path=None: (
    False,
    'Chưa đăng nhập Claude Code trên máy này.',
)
connect_health.on_engine_down = None
connect_health._engines.clear()
connect_health.probe_engines()
verify(
    'CANARY: the light is green on a token, whatever the login file says',
    (connect_health._engines.get('claude') or {}).get('ok') is True,
    connect_health._engines.get('claude'),
)
conf = cfgmod.read_settings()
conf['model']['claude_oauth_token_at'] = int(time.time()) - 400 * 86400
cfgmod.write_settings(conf)
connect_health._engines.clear()
connect_health.probe_engines()
entry_rec = connect_health._engines.get('claude') or {}
verify(
    'an expired token turns it red with a sentence',
    entry_rec.get('ok') is False and 'hết hạn' in entry_rec.get('message', ''),
    entry_rec,
)

# No countdown on the card; a week before the year is up the bell says what to do.
told_val = []
connect_health.on_claude_token_soon = lambda info: told_val.append(info)
conf = cfgmod.read_settings()
conf['model']['claude_oauth_token_at'] = int(time.time()) - 300 * 86400
cfgmod.write_settings(conf)
connect_health._engines.clear()
connect_health.probe_engines()
verify('months before the end: no reminder', told_val == [])
conf['model']['claude_oauth_token_at'] = int(time.time()) - 360 * 86400
cfgmod.write_settings(conf)
connect_health.probe_engines()
verify(
    'CANARY: a week before the end the owner is reminded, and the light stays green',
    len(told_val) == 1
    and told_val[0].get('days_left', 99) <= 7
    and (connect_health._engines.get('claude') or {}).get('ok') is True,
    told_val,
)
chime = []
main.inbox.add = lambda text, **kw: chime.append((text, kw))
main._claude_token_soon(told_val[0] if told_val else {'expires_at': int(time.time()) + 5 * 86400})
verify(
    'the reminder is one bell notice a day naming the step',
    len(chime) == 1
    and chime[0][1].get('dedup', '').startswith('claude-token-soon:')
    and 'Models' in chime[0][0],
    chime,
)

# ------------------------------------ 6. claude_setup_token against a fake
# `claude` ------------------------------------
stub = r"""#!/usr/bin/env python3
import os, sys, time
mode = os.environ.get("FAKE_MODE", "ok")
if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
    print("token leaked into setup-token"); sys.exit(3)
url = "https://claude.ai/oauth/authorize?ABCdef123"
sys.stdout.write("\x1b[2J\x1b[HWelcome to Claude Code\r\n Opening browser to sign in...\r\n")
sys.stdout.write("Browser didn't open? Use the url below to sign in\r\n")
sys.stdout.write("\x1b]8;;" + url + "\x07" + url[:30] + "\x1b]8;;\x07\r\n Paste code here if prompted > ")
sys.stdout.flush()
code = sys.stdin.readline().strip()
if mode == "bad" or code != "good#state":
    sys.stdout.write("\r\n\x1b[31m✘ OAuth error: That code wasn't accepted. Press Enter to retry\x1b[0m\r\n")
    sys.stdout.flush(); time.sleep(30); sys.exit(1)
tok = "sk-ant-oat01-" + "Zy9_q-" * 15 + "W1nE"
half = len(tok) // 2
sys.stdout.write("\r\n✓ Long-lived authentication token created successfully!\r\n\r\nYour OAuth token (valid for 1 year):\r\n\r\n")
sys.stdout.write(("\x1b[1m" + tok[:half] + "\r\n" + tok[half:] + "\x1b[0m") if mode == "wrap" else tok)
sys.stdout.write("\r\n\r\nStore this token securely.\r\n")
sys.stdout.flush(); time.sleep(0.3)
"""
FTOK_val = 'sk-ant-oat01-' + 'Zy9_q-' * 15 + 'W1nE'
stub2 = Path(tempfile.mkdtemp(prefix='fake-claude-')) / 'claude'
stub2.write_text(stub, encoding='utf-8')
stub2.chmod(stub2.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

if not claude_setup_token.supported():
    print('skip setup-token checks: no pseudo-terminal on this machine')
else:
    os.environ['CLAUDE_CODE_OAUTH_TOKEN'] = (
        'sk-ant-oat01-server-wide'  # must never reach the command
    )
    ret = claude_setup_token.start(str(stub2))
    verify(
        'CANARY: the sign-in link comes back, whole, from the terminal hyperlink',
        ret.get('ok') and ret.get('url') == 'https://claude.ai/oauth/authorize?ABCdef123',
        ret,
    )
    verify('waiting for the code', claude_setup_token.poll() == {'waiting': True})
    ret = claude_setup_token.send_code('  good#state \n')
    verify(
        'CANARY: the pasted code is typed in and the printed token is caught',
        ret.get('ok') and ret.get('token') == FTOK_val,
        ret,
    )
    verify(
        'take_token hands it over once and forgets it',
        claude_setup_token.take_token() == FTOK_val
        and claude_setup_token.poll() == {'waiting': False},
    )

    os.environ['FAKE_MODE'] = 'wrap'
    claude_setup_token.start(str(stub2))
    ret = claude_setup_token.send_code('good#state')
    verify(
        'a token wrapped over two lines is still caught whole', ret.get('token') == FTOK_val, ret
    )
    claude_setup_token.stop()

    os.environ['FAKE_MODE'] = 'bad'
    claude_setup_token.start(str(stub2))
    ret = claude_setup_token.send_code('wrong')
    verify(
        "a refused code says so, without the terminal's 'Press Enter' and its symbol",
        ret.get('ok') is False
        and "wasn't accepted" in ret.get('error', '')
        and 'Press Enter' not in ret['error']
        and '✘' not in ret['error'],
        ret,
    )
    claude_setup_token.stop()
    os.environ.pop('FAKE_MODE', None)
    os.environ.pop('CLAUDE_CODE_OAUTH_TOKEN', None)

    verify(
        'a code before any start is refused politely',
        claude_setup_token.send_code('x').get('ok') is False,
    )

    claude_setup_token.start(str(stub2))
    entry = main.claude_token_code('good#state')
    mat = cfgmod.read_settings()['model']
    verify(
        "CANARY: the card's code saves the token and switches Claude Code to it",
        entry.get('ok')
        and mat['claude_oauth_token'] == FTOK_val
        and mat['claude_auth'] == 'token'
        and FTOK_val not in json.dumps(entry),
        entry,
    )

half_val = FTOK_val[:40]
verify(
    'CANARY: half a token at the end of a piece of output is never taken',
    claude_setup_token.find_token('Your token:\r\n' + half_val) == ''
    and claude_setup_token.find_token('Your token:\r\n' + FTOK_val + '\r\n') == ''
    and claude_setup_token.find_token('Your token:\r\n' + FTOK_val + '\r\n\r\n') == FTOK_val
    and claude_setup_token.find_token(
        'Your token:\r\r\n' + half_val + '\r\r\n' + FTOK_val[40:] + '\r\r\n\r\r\n'
    )
    == FTOK_val,
)
verify(
    'a line after the token that is a sentence is not glued on',
    claude_setup_token.find_token(FTOK_val + '\r\nStore this token securely.\r\n') == FTOK_val,
)
verify(
    'the last line counts once the command has exited',
    claude_setup_token.find_token(FTOK_val, final=True) == FTOK_val,
)
verify(
    'the terminal helpers strip every escape',
    claude_setup_token.plain('\x1b[1mA\x1b[0m\x1b]8;;http://x\x07B\x1b]8;;\x07') == 'AB',
)

print()
if _breaks:
    print(f'FAILED {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('All passed')
