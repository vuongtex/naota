"""A background Codex job reaches the hub at ITS OWN permission level.

    python tests/run.py codex_hub_mode      (no network, no codex binary needed)

The shared Codex profile is written with `X-Naota-Mode: full` (the chat path).
Before the change a reminder, loop or Kanban job at suggest or auto that ran on
Codex reached hub tools at full through that profile, while Grok and Antigravity
already got the job's level. Now `aux_engine._build_codex` adds a per-process
`-c` override, the same way the brain header is pinned."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

_scratch = Path(tempfile.mkdtemp(prefix='naota-codex-mode-'))
os.environ['NAOTA_STATE_DIR'] = str(_scratch / 'state')
(_scratch / 'state').mkdir(parents=True, exist_ok=True)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import aux_engine  # noqa: E402
import config as cfgmod  # noqa: E402
import mcp_hub  # noqa: E402

# The overrides only exist when the profile's `naota` entry is the hub (hub
# on, profile written): without it they would be a half entry Codex refuses to
# load (see aux_engine._build_codex).
cfgmod.read_settings = lambda: {'mcp': {'hub': True}}
center_persona = lambda: 'naota-test'  # noqa: E731

_breaks = []


def verify(label, predicate, add='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(add) + ']') if add and not predicate else '')
    )
    if not predicate:
        _breaks.append(label)


def _variant_replaces(conf):
    return [xval for xval in conf if str(xval).startswith(mcp_hub.CODEX_MODE_KEY + '=')]


root_value = SimpleNamespace(
    cwd=str(_scratch),
    tag='dispatch:t1',
    system_prompt='',
    naota_vault=str(_scratch),
    naota_mode='full',
)
for variant, desired in (('suggest', '"suggest"'), ('auto', '"auto"'), ('full', '"full"')):
    cc_val = aux_engine._build_codex(
        {'provider': 'codex', 'model': ''}, root_value, variant, 'dispatch:t1', center_persona
    )
    ov_val = _variant_replaces(cc_val.extra_config)
    verify(
        f'CANARY: a {variant} job pins X-Naota-Mode={variant}',
        ov_val == [f'{mcp_hub.CODEX_MODE_KEY}={desired}'],
        ov_val,
    )

cc_val = aux_engine._build_codex(
    {'provider': 'codex'},
    SimpleNamespace(**{**vars(root_value), 'naota_mode': 'auto'}),
    None,
    'reminder',
    center_persona,
)
verify(
    "no explicit mode: the engine's own naota_mode is used",
    _variant_replaces(cc_val.extra_config) == [f'{mcp_hub.CODEX_MODE_KEY}="auto"'],
    cc_val.extra_config,
)

conf = []
mcp_hub.dat_codex_mode(conf, 'auto')
mcp_hub.dat_codex_mode(conf, 'suggest')
verify(
    'a second call replaces the first (one value in argv)',
    _variant_replaces(conf) == [f'{mcp_hub.CODEX_MODE_KEY}="suggest"'],
    conf,
)
conf = []
mcp_hub.dat_codex_mode(conf, 'weird')
verify(
    'an unknown level falls back to the strictest',
    conf == [f'{mcp_hub.CODEX_MODE_KEY}="suggest"'],
    conf,
)

field, _ = conf[0].split('=', 1)
verify(
    'the header name has no quotes (Codex keeps quotes in split keys)',
    '"' not in field.split('.')[-1],
)

print()
if _breaks:
    print(f'{len(_breaks)} FAIL')
    raise SystemExit(1)
print('ALL PASS')
