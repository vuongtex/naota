"""Every account gets a name at its first sign-in.

    python tests/run.py account_names      (no network, no CLI needed)

When a person signs in to a provider for the first time, the app also asks for the account's name,
so accounts are never mixed up. The Models page asks for the name next to the sign-in button and
saves it through POST /settings section=model:
- the first key of an API card travels with `key_label`, so it is not left as a bare "Key 1";
- the name of a plan card is the label of account 1 in `accounts`, on every plan card, Antigravity
  included where this machine has no extra account (off Linux), so the card can still be named."""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

_SCRATCH = Path(tempfile.mkdtemp(prefix='naota-acname-'))
os.environ['NAOTA_STATE_DIR'] = str(_SCRATCH / 'state')
os.environ['HOME'] = str(_SCRATCH / 'home')
os.environ['USERPROFILE'] = str(_SCRATCH / 'home')
for v in ('CODEX_HOME', 'GROK_HOME', 'CLAUDE_CONFIG_DIR'):
    os.environ.pop(v, None)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import config as cfg_mod  # noqa: E402
import model_routing  # noqa: E402
import plan_accounts  # noqa: E402
import main  # noqa: E402

failed = []


def record(label, passed, detail=''):
    print(
        ('ok   ' if passed else 'FAIL ')
        + label
        + (f'  [{detail}]' if detail and not passed else '')
    )
    if not passed:
        failed.append(label)


def post_patch(patch):
    return asyncio.run(main.settings_set(section='model', data=json.dumps(patch)))


def model_cfg():
    return cfg_mod.read_settings().get('model') or {}


post_patch({'groq_api_key': 'gsk_first_1111', 'key_label': '  Groq công việc  '})
account_list = model_routing.accounts(model_cfg(), 'groq', 'groq_api_key')
record(
    'the first key is saved under the typed name, trimmed',
    len(account_list) == 1 and account_list[0]['label'] == 'Groq công việc',
    account_list,
)
record(
    'the key itself is saved and the card joins the usage order',
    account_list
    and account_list[0]['key'] == 'gsk_first_1111'
    and 'groq' in model_routing.stored_order(model_cfg()),
    model_cfg().get('order'),
)


post_patch({'deepseek_api_key': 'sk-ds-2222'})
account_list = model_routing.accounts(model_cfg(), 'deepseek', 'deepseek_api_key')
record(
    'no name typed: the key reads as Key 1, as before',
    len(account_list) == 1 and account_list[0]['label'] == 'Key 1',
    account_list,
)


post_patch({'openrouter_key': 'sk-or-3333', 'key_label': 'x' * 200})
account_list = model_routing.accounts(model_cfg(), 'openrouter', 'openrouter_key')
record(
    'a name longer than 60 characters is cut to 60',
    account_list and len(account_list[0]['label']) == 60,
    account_list,
)


post_patch(
    {
        'accounts': {
            'provider': 'openai-oauth',
            'items': [{'id': 'main', 'label': 'ChatGPT Pro cá nhân', 'enabled': True}],
        }
    }
)
v = plan_accounts.view(model_cfg(), 'openai-oauth')
record(
    'ChatGPT: account 1 carries the typed name',
    v and v[0]['main'] and v[0]['label'] == 'ChatGPT Pro cá nhân',
    v,
)


_real_available = plan_accounts.available
try:
    plan_accounts.available = lambda p: p != 'antigravity-cli' and p in plan_accounts.KIND
    post_patch(
        {
            'accounts': {
                'provider': 'antigravity-cli',
                'items': [{'id': 'main', 'label': 'Gmail công việc', 'enabled': True}],
            }
        }
    )
finally:
    plan_accounts.available = _real_available
v = plan_accounts.view(model_cfg(), 'antigravity-cli')
record(
    'Antigravity off Linux: account 1 can still be named',
    v and v[0]['label'] == 'Gmail công việc',
    v,
)


cfg_now = model_cfg()
plan_accounts.add(cfg_now, 'grok-cli', 'acc2', 'Grok 2')
cfg_mod.update_settings({'model': {'accounts': cfg_now['accounts']}})
post_patch(
    {
        'accounts': {
            'provider': 'grok-cli',
            'items': [
                {'id': 'main', 'label': 'Grok chính', 'enabled': True},
                {'id': 'acc2', 'label': 'Grok 2', 'enabled': True},
            ],
        }
    }
)
v = plan_accounts.view(model_cfg(), 'grok-cli')
record(
    'renaming account 1 keeps account 2 and the order',
    [(acct['id'], acct['label']) for acct in v] == [('main', 'Grok chính'), ('acc2', 'Grok 2')],
    v,
)


plan_accounts_cfg = ((main.settings_get().get('model') or {}).get('accounts') or {}).get(
    'openai-oauth'
) or []
record(
    "GET /settings hands account 1's name to the Models page",
    plan_accounts_cfg and plan_accounts_cfg[0]['label'] == 'ChatGPT Pro cá nhân',
    plan_accounts_cfg,
)

if failed:
    print(f'\n{len(failed)} FAIL')
    sys.exit(1)
print('\nOK - test_account_names: all pass')
