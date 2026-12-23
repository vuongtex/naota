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
import plan_breaker  # noqa: E402
import plan_pause  # noqa: E402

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
SAVED = Path(os.environ['NAOTA_STATE_DIR']) / plan_breaker.STATE_FILE
real_replace = os.replace


def full_disk(source, target, *args, **kwargs):
    """The disk takes no new copy of the pause file; every other file saves as usual."""
    if Path(target).name == plan_breaker.STATE_FILE:
        raise OSError(28, 'No space left on device')
    return real_replace(source, target, *args, **kwargs)


os.replace = full_disk
try:
    plan_pause.report(AGY, 'main', LOCK)
    check('nothing could be saved', not SAVED.exists())
    check('a pause that cannot be saved still holds', plan_pause.paused(AGY))
    check('a direct call is refused meanwhile', plan_pause.refusal(AGY) != '')
    plan_pause.report(AGY, 'main', LOCK)
finally:
    os.replace = real_replace


def announced():
    return [n for n in inbox.danh_sach(limit=50, include_hidden=True) if 'Antigravity' in str(n.get('body'))]


check('the owner is told once', len(announced()) == 1, announced())
check('the owner reopens the card', plan_pause.chosen(AGY) and not plan_pause.paused(AGY))
plan_pause.report(AGY, 'main', LOCK)
check('the pause is saved again', SAVED.exists() and plan_pause.paused(AGY))
check('a lock months later is announced too', len(announced()) == 2, announced())

print('\n' + (f'{len(failures)} FAILED: {failures}' if failures else 'all passed'))
raise SystemExit(1 if failures else 0)
