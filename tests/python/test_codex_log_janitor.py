"""Cleanup of old Codex session logs (codex_log_janitor).

    python tests/run.py codex_log_janitor

Covered: logs past 7 days go, recent ones stay; over the 3 GB cap the oldest go
first; a log written in the last hour is never touched; only `rollout-*` files
inside sessions/ and archived_sessions/ are touched (config, logins, databases,
symlinks never); empty day folders are pruned; every ChatGPT account folder is
covered; dry run; settings."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
import time
from pathlib import Path

_condition = tempfile.mkdtemp(prefix='naota-cxl-')
os.environ['NAOTA_STATE_DIR'] = _condition
_base_dir = tempfile.mkdtemp(prefix='home-')
os.environ['HOME'] = _base_dir
os.environ['USERPROFILE'] = _base_dir
for _key_name in (
    'CODEX_HOME',
    'NAOTA_CODEX_LOG_CLEANUP',
    'NAOTA_CODEX_LOG_DAYS',
    'NAOTA_CODEX_LOG_MAX_GB',
):
    os.environ.pop(_key_name, None)

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import codex_log_janitor as cl  # noqa: E402
import plan_accounts  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


current = time.time()
daily2 = 86400


def journal(base_dir, relative, size_val, elapsed_age_days, label=None):
    pth = (
        Path(base_dir)
        / relative
        / (label or f"rollout-{relative.replace('/', '-')}-{size_val}-{elapsed_age_days}.jsonl")
    )
    pth.parent.mkdir(parents=True, exist_ok=True)
    pth.write_bytes(b'x' * size_val)
    tmv = current - elapsed_age_days * daily2
    os.utime(pth, (tmv, tmv))
    return pth


main_base_dir = Path(_base_dir) / '.codex'
verify('account 1 is ~/.codex', [str(hdr) for hdr in cl.codex_homes()] == [str(main_base_dir)])

# == Age ==
prior = journal(main_base_dir, 'sessions/2026/12/01', 100, 14)
edge = journal(main_base_dir, 'sessions/2026/12/08', 100, 7.1)
brand_new = journal(main_base_dir, 'sessions/2026/12/14', 100, 1)
archived = journal(main_base_dir, 'archived_sessions', 100, 30)
config_val = main_base_dir / 'config.toml'
config_val.write_text("model = 'x'\n", encoding='utf-8')
auth_val = main_base_dir / 'auth.json'
auth_val.write_text('{}', encoding='utf-8')
os.utime(config_val, (current - 90 * daily2,) * 2)
os.utime(auth_val, (current - 90 * daily2,) * 2)
alternate = journal(main_base_dir, 'sessions/2026/12/01', 100, 40, label='notes.jsonl')
database2 = main_base_dir / 'state_5.sqlite'
database2.write_bytes(b'db')
os.utime(database2, (current - 90 * daily2,) * 2)
goal = journal(Path(_base_dir) / 'elsewhere', 'keep', 100, 60, label='rollout-precious.jsonl')
ref = main_base_dir / 'sessions' / '2026' / '12' / '01' / 'rollout-link.jsonl'
try:
    ref.symlink_to(goal)
except OSError:  # Windows without the symlink privilege: the check below is skipped
    ref = None

dry_val = cl.sweep(now=current, dry_run=True)
verify('a dry run counts what would go', dry_val['removed'] == 3 and prior.exists())
rep_val = cl.sweep(now=current)
verify('a log not written for 14 days goes', not prior.exists())
verify('one just past 7 days goes', not edge.exists())
verify('archived sessions follow the same rule', not archived.exists())
verify('a log from yesterday stays', brand_new.exists())
verify(
    "config, login and Codex's database are never touched",
    config_val.exists() and auth_val.exists() and database2.exists(),
)
verify('a file that is not a rollout log is never touched', alternate.exists())
if ref is not None:
    verify('a symlink and what it points to are never touched', ref.is_symlink() and goal.exists())
verify('the report counts files and bytes', rep_val['removed'] == 3 and rep_val['freed'] == 300)
verify(
    'emptied day folders are pruned',
    not (main_base_dir / 'sessions' / '2026' / '12' / '08').exists(),
)
verify('sessions/ itself stays', (main_base_dir / 'sessions').is_dir())
verify('the report is saved', cl.last_report().get('removed') == 3)

# == Size cap: oldest first, never a log written in the last hour ==
home2_val = Path(tempfile.mkdtemp(prefix='codex2-'))
first2 = journal(home2_val, 'sessions/a', 400, 5)
second = journal(home2_val, 'sessions/b', 400, 4)
ch = journal(home2_val, 'sessions/c', 400, 3)
live = journal(home2_val, 'sessions/d', 400, 0.01)  # written 15 minutes ago
rep_val = cl.sweep(now=current, homes=[home2_val], days=7, cap=900)
verify(
    'over the cap the oldest go until the rest fits',
    not first2.exists() and not second.exists() and ch.exists(),
)
verify(
    'the folder report says why',
    rep_val['folders'][0]['by_size'] == 2 and rep_val['folders'][0]['by_age'] == 0,
)
rep_val = cl.sweep(now=current, homes=[home2_val], days=7, cap=100)
verify(
    'a log written in the last hour is never deleted, even over the cap',
    live.exists() and not ch.exists(),
)
verify('cap 0 means no cap', cl.plan(home2_val, now=current, days=0, cap=0)['doomed'] == [])

# == Every ChatGPT account ==
additional = plan_accounts.root() / 'acc2' / 'codex'
x_prior = journal(additional, 'sessions/2026/11/01', 50, 20)
verify('extra accounts are covered', str(additional) in [str(hdr) for hdr in cl.codex_homes()])
cl.sweep(now=current)
verify('their old logs go too', not x_prior.exists())
os.environ['CODEX_HOME'] = str(home2_val)
verify('CODEX_HOME moves account 1', str(home2_val) == str(cl.codex_homes()[0]))
os.environ.pop('CODEX_HOME', None)

# == Settings ==
verify('defaults: 7 days, 3 GB', cl.keep_days() == 7 and cl.max_bytes() == 3_000_000_000)
os.environ['NAOTA_CODEX_LOG_DAYS'] = 'nonsense'
os.environ['NAOTA_CODEX_LOG_MAX_GB'] = '-2'
verify(
    'bad values fall back to the defaults', cl.keep_days() == 7 and cl.max_bytes() == 3_000_000_000
)
os.environ['NAOTA_CODEX_LOG_DAYS'] = '14'
os.environ['NAOTA_CODEX_LOG_MAX_GB'] = '0.5'
verify('both can be changed', cl.keep_days() == 14 and cl.max_bytes() == 500_000_000)
for key_name in ('NAOTA_CODEX_LOG_DAYS', 'NAOTA_CODEX_LOG_MAX_GB'):
    os.environ.pop(key_name, None)
verify('on by default', cl.enabled())
os.environ['NAOTA_CODEX_LOG_CLEANUP'] = '0'
verify('NAOTA_CODEX_LOG_CLEANUP=0 turns it off', not cl.enabled())
os.environ.pop('NAOTA_CODEX_LOG_CLEANUP', None)
verify('the daily run', cl.INTERVAL_SECONDS == 86400)
usr = cl.usage()
verify(
    'usage lists each account folder with its size',
    len(usr['folders']) == 2 and usr['folders'][0]['bytes'] == 100,
)

print()
if _breaks:
    print(f'FAIL {len(_breaks)} test: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('TẤT CẢ PASS')
