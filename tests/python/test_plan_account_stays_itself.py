"""Two promises about plan accounts that must hold on a machine with a sick disk.

    python tests/python/test_plan_account_stays_itself.py       (no network, no CLI)

- An extra account whose folder cannot be opened never runs, or signs in, as account 1.
- A card paused because its provider locked an account stays paused when the pause cannot be saved,
  and a later lock of the same account is announced again.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile
from pathlib import Path

SANDBOX = Path(tempfile.mkdtemp(prefix='naota-account-self-'))
os.environ['NAOTA_STATE_DIR'] = str(SANDBOX / 'state')
for home_var in ('HOME', 'USERPROFILE'):
    os.environ[home_var] = str(SANDBOX / 'home')
(SANDBOX / 'state').mkdir()
(SANDBOX / 'home').mkdir()

import inbox  # noqa: E402
import plan_accounts  # noqa: E402
import plan_ban  # noqa: E402

failures = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


class Engine:
    pass


# A file where the accounts folder should be: every mkdir below it fails.
plan_accounts.root().write_text('not a folder', encoding='utf-8')
for provider, field in (('openai-oauth', 'codex_home'), ('anthropic-cli', 'claude_config_dir')):
    engine = plan_accounts.use(Engine(), provider, 'acc_second')
    used = getattr(engine, field, None)
    check(f'{provider}: the second account keeps its own folder', 'acc_second' in str(used), used)
    env = plan_accounts.env_for(provider, plan_accounts.home(provider, 'acc_second'))
    check(f'{provider}: signing in does not land in account 1', 'acc_second' in str(env), env)
    check(f'{provider}: account 1 itself is unchanged', plan_accounts.home(provider, 'main') is None)

AGY = 'antigravity-cli'
LOCK = 'This service has been disabled in this account for violation of Terms of Service.'
real_finish = plan_ban._private_mode  # the last step before the file is put in place


def full_disk(*_args, **_kwargs):
    raise OSError(28, 'No space left on device')


plan_ban._private_mode = full_disk
try:
    plan_ban.trip(AGY, 'main', LOCK, now=1000.0)
    check('a pause that cannot be saved still holds', plan_ban.paused(AGY))
    plan_ban.trip(AGY, 'main', LOCK, now=1001.0)
finally:
    plan_ban._private_mode = real_finish


def announced():
    return [n for n in inbox.danh_sach(limit=50, include_hidden=True) if 'Antigravity' in str(n.get('body'))]


check('the owner is told once', len(announced()) == 1, announced())
plan_ban.clear(AGY)
check('the owner reopens the card', not plan_ban.paused(AGY))
plan_ban.trip(AGY, 'main', LOCK, now=9000000.0)
check('the pause is saved again', plan_ban._path().exists() and plan_ban.paused(AGY))
check('a lock months later is announced too', len(announced()) == 2, announced())

print('\n' + (f'{len(failures)} FAILED: {failures}' if failures else 'all passed'))
raise SystemExit(1 if failures else 0)
