"""Bug: Codex refused every Naota hub tool call whenever Naota put it in a
sandbox.

Naota never runs Codex interactively: `codex exec --ask-for-approval never`,
app-server `approvalPolicy: "never"`. Under a sandbox (read-only for suggest
jobs and restricted workflow steps, workspace-write for auto jobs and gated Team
steps) Codex asks for approval before an MCP tool call, so every hub call ended
in "MCP tool call requires approval, but approval policy is never" and
background jobs on Codex read no data. Fix: the hub entry of the Codex profile
carries `default_tools_approval_mode = "approve"`; the hub itself still enforces
X-Naota-Mode.

Checked here without a Codex binary:
  - the profile still parses as TOML, the key sits in the `naota` server table next to its `url`, headers unchanged;
  - the app-server path (codex_steer.profile_overrides) passes the key as a `-c` override;
  - an extra ChatGPT account's folder (plan_accounts.prepare) gets a copy that carries it, replacing an older copy;
  - the chat channel block tells the model not to "fix" a refusal by editing ~/.codex/config.toml.
When a real Codex is installed (PATH or NAOTA_CODEX_BIN), it must still load the
profile (`codex -p <name> mcp list`).

    python tests/run.py codex_hub_tool_approval"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

_scratch = Path(tempfile.mkdtemp(prefix='naota-codex-approval-'))
os.environ['NAOTA_STATE_DIR'] = str(_scratch / 'state')
os.environ['HOME'] = str(_scratch / 'home')
os.environ['USERPROFILE'] = str(_scratch / 'home')
os.environ.pop('CODEX_HOME', None)
for _entry in ('state', 'home'):
    (_scratch / _entry).mkdir(parents=True, exist_ok=True)

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import channel_context  # noqa: E402
import codex_steer  # noqa: E402
import mcp_hub  # noqa: E402
import plan_accounts  # noqa: E402

breaks = []


def verify(label, predicate, specifics='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  [{specifics}]' if specifics and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


def read_in(location):
    try:
        return tomllib.loads(Path(location).read_text(encoding='utf-8')), True
    except (OSError, tomllib.TOMLDecodeError):
        return {}, False


def center_entry(conf):
    return (conf.get('mcp_servers') or {}).get('naota') or {}


field = getattr(mcp_hub, 'CODEX_TOOLS_APPROVAL_KEY', 'default_tools_approval_mode')
replace = f'mcp_servers.naota.{field}="approve"'

# == the shared profile ==
label = mcp_hub.codex_profile('full')
verify('profile written under its usual name', label == mcp_hub.codex_profile_name(), label)
conf, decoded = read_in(mcp_hub.codex_profile_path())
verify('profile still parses as TOML', decoded)
entry_val = center_entry(conf)
verify('hub entry approves its own tool calls', entry_val.get(field) == 'approve', entry_val)
verify(
    'the key sits in the server table, not among the HTTP headers',
    field not in (entry_val.get('http_headers') or {}),
)
verify(
    "hub entry keeps its url (without one Codex refuses the whole file: 'invalid transport')",
    entry_val.get('url') == mcp_hub.hub_url(),
    entry_val.get('url'),
)
headers = entry_val.get('http_headers') or {}
verify(
    'headers unchanged: hub token, mode full, engine codex',
    str(headers.get('Authorization', '')).startswith('Bearer ')
    and headers.get('X-Naota-Mode') == 'full'
    and headers.get('X-Naota-Engine') == 'codex',
    headers,
)
verify(
    'the profile holds the hub entry only',
    set(conf.get('mcp_servers') or {}) == {'naota'},
    conf.get('mcp_servers'),
)

# == app-server (chat turns): the profile is flattened into -c overrides ==
replaces = codex_steer.profile_overrides(label, Path.home() / '.codex')
verify('app-server gets the approval as a -c override', replace in replaces, replaces)

# == an extra ChatGPT account (its own CODEX_HOME) ==
supplier = 'openai-oauth'
directory = plan_accounts.home(supplier, 'acct2')
verify('extra account folder exists', directory is not None and Path(directory).is_dir(), directory)
clone = Path(directory) / mcp_hub.codex_profile_path().name
clone.write_text('[mcp_servers.naota]\nurl = "http://127.0.0.1:7777/hub/mcp"\n', encoding='utf-8')
prior = time.time() - 3600
os.utime(clone, (prior, prior))
plan_accounts.prepare(supplier, directory)
clone_conf, clone_decoded = read_in(clone)
verify("extra account's profile copy parses as TOML", clone_decoded)
verify(
    "extra account's profile copy approves hub calls too",
    center_entry(clone_conf).get(field) == 'approve',
    center_entry(clone_conf),
)
verify(
    'app-server on the extra account passes the approval',
    replace in codex_steer.profile_overrides(label, Path(directory)),
)

# == model guidance: a refusal is not fixed by editing the user's Codex config ==
block_val = channel_context.build_channel_block('dashboard', port=7777)
verify(
    'chat block warns against a hand-written mcp_servers.naota in ~/.codex/config.toml',
    '~/.codex/config.toml' in block_val and 'mcp_servers.naota' in block_val,
)

# == a real Codex, when installed, still loads the profile ==
codex_val = os.environ.get('NAOTA_CODEX_BIN') or shutil.which('codex')
if codex_val:
    env = dict(os.environ, CODEX_HOME=str(Path.home() / '.codex'))
    try:
        release = subprocess.run(
            [codex_val, '--version'], capture_output=True, text=True, timeout=30
        ).stdout.strip()
        ret = subprocess.run(
            [codex_val, '-p', label, 'mcp', 'list', '--json'],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            cwd=str(_scratch),
        )
        if 'profile' in (ret.stderr or '') and 'not found' in (ret.stderr or ''):
            print(f'skip real Codex check: {release} has no profile files')
        else:
            listed_val = []
            try:
                listed_val = [text_s.get('name') for text_s in json.loads(ret.stdout or '[]')]
            except (ValueError, AttributeError):
                pass
            verify(
                f'real Codex ({release}) loads the profile with the key',
                ret.returncode == 0 and 'naota' in listed_val,
                (ret.stderr or '')[-300:],
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f'skip real Codex check: {type(exc).__name__}: {exc}')
else:
    print('skip real Codex check: no codex binary')

if breaks:
    print(f'\nFAIL {len(breaks)}: ' + '; '.join(breaks))
    raise SystemExit(1)
print('OK - test_codex_hub_tool_approval')
