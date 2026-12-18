"""Codex runs Auto goal turns text-only.

    python tests/run.py codex_text_only_shared      (no network, no Codex binary needed)

An Auto goal whose background engine was ChatGPT (Codex) never ran:
`resonance.pick_text_only_link` refused every engine with native tools, and
`aux_engine.strip_tools` only wiped Codex's MCP, so Codex kept its shell. The
group turn already had a tested text-only recipe for Codex (team_engine). That
recipe now lives in `claude_cli` and is shared: `strip_tools` applies it, and
the Resonance gate accepts a Codex link only while `codex_is_text_only` holds."""

from _paths import ROOT, SERVER  # noqa: F401
import copy
import os
import tempfile
import types

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-codex-text-only-'))

import aux_engine  # noqa: E402
import claude_cli  # noqa: E402
import resonance as R  # noqa: E402
import team_engine  # noqa: E402
from claude_cli import CodexCLI, codex_is_text_only, codex_text_only  # noqa: E402

breaks = []


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  [{additional}]' if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


def codex_fn(**options_kw):
    cc_val = CodexCLI(cwd=tempfile.mkdtemp(prefix='cx-'), tag='resonance', model='gpt-5.5')
    cc_val.profile = 'naota'
    cc_val.hub_turn = True
    cc_val.steer = True
    cc_val.sandbox = None
    cc_val.extra_config = [
        'mcp_servers.naota.http_headers.X-Naota-Vault="/b"',
        'features.shell_tool=true',
        'web_search="live"',
        'service_tier="priority"',
        'model_reasoning_effort="high"',
    ]
    for key_name, val in options_kw.items():
        setattr(cc_val, key_name, val)
    return cc_val


cc_val = codex_text_only(codex_fn())
verify(
    'text-only: no profile, no hub key, no steering',
    cc_val.profile is None and not cc_val.hub_turn and not cc_val.steer,
)
verify('text-only: read-only sandbox', cc_val.sandbox == 'read-only')
verify(
    'text-only: MCP wiped, web search off',
    'mcp_servers={}' in cc_val.extra_config and 'web_search="disabled"' in cc_val.extra_config,
    cc_val.extra_config,
)
verify(
    'text-only: every native tool feature off',
    all(
        f'features.{handle}=false' in cc_val.extra_config
        for handle in claude_cli.CODEX_TEXT_ONLY_OFF_FEATURES
    ),
)
verify(
    'text-only: earlier MCP, feature and web overrides are gone',
    not any(
        c.startswith('mcp_servers.naota')
        or c == 'features.shell_tool=true'
        or c == 'web_search="live"'
        for c in cc_val.extra_config
    ),
    cc_val.extra_config,
)
verify(
    'text-only: normal service tier',
    'service_tier="default"' in cc_val.extra_config
    and 'service_tier="priority"' not in cc_val.extra_config,
    cc_val.extra_config,
)
verify('text-only: unrelated settings kept', 'model_reasoning_effort="high"' in cc_val.extra_config)
verify('text-only: verified', codex_is_text_only(cc_val))
params = cc_val._build_args() if cc_val.cli_path else None
if params:
    verify(
        'argv: read-only sandbox, no bypass, no profile',
        '--dangerously-bypass-approvals-and-sandbox' not in params
        and params[params.index('--sandbox') + 1] == 'read-only'
        and '-p' not in params,
        params,
    )

for label, mutate_val in [
    ('an MCP server added back', lambda c: c.extra_config.append('mcp_servers.x.command="sh"')),
    ('a feature turned back on', lambda c: c.extra_config.append('features.shell_tool=true')),
    ('web search turned back on', lambda c: c.extra_config.append('web_search="live"')),
    ('a profile set', lambda c: setattr(c, 'profile', 'naota')),
    ('the hub turn key on', lambda c: setattr(c, 'hub_turn', True)),
    ('live steering on', lambda c: setattr(c, 'steer', True)),
    ('the sandbox loosened', lambda c: setattr(c, 'sandbox', 'workspace-write')),
    ('the sandbox bypassed', lambda c: setattr(c, 'sandbox', None)),
    ('a feature flag dropped', lambda c: c.extra_config.remove('features.shell_tool=false')),
]:
    c2_val = copy.deepcopy(cc_val)
    mutate_val(c2_val)
    verify(f'check refuses: {label}', not codex_is_text_only(c2_val))
verify('check refuses a Codex never put in text-only mode', not codex_is_text_only(codex_fn()))

verify(
    'team_engine uses the shared recipe',
    team_engine.codex_text_only is codex_text_only
    and team_engine.CODEX_OFF_FEATURES == claude_cli.CODEX_TEXT_ONLY_OFF_FEATURES,
)

root_value = types.SimpleNamespace(
    allowed_tools=['naota_khong_cong_cu'], cwd=tempfile.mkdtemp(prefix='cx-base-')
)
for env in ('auto', 'off'):
    os.environ['NAOTA_CODEX_SANDBOX'] = env
    st_val = aux_engine.strip_tools(codex_fn(), root_value)
    verify(
        f'strip_tools (NAOTA_CODEX_SANDBOX={env}): Codex verified text-only',
        codex_is_text_only(st_val),
    )
os.environ.pop('NAOTA_CODEX_SANDBOX', None)

CODEX_val = {'provider': 'openai-oauth', 'model': 'gpt-5.5'}
good_c = aux_engine.strip_tools(codex_fn(), root_value)
exc, data_info = R.pick_text_only_link(good_c, root_value, CODEX_val, aux_engine._FallbackChain)
verify(
    'gate: text-only Codex accepted on the chosen provider',
    exc is good_c and data_info['text_only'] is True and data_info['provider'] == 'openai-oauth',
    data_info,
)
exc, data_info = R.pick_text_only_link(codex_fn(), root_value, CODEX_val, aux_engine._FallbackChain)
verify(
    'gate: Codex with native tools still refused',
    exc is None and 'công cụ native' in data_info.get('blocked', ''),
    data_info,
)
broken = aux_engine.strip_tools(codex_fn(), root_value)
broken.extra_config.append('mcp_servers.x.command="sh"')
exc, data_info = R.pick_text_only_link(broken, root_value, CODEX_val, aux_engine._FallbackChain)
verify('gate: Codex loosened after strip_tools refused', exc is None, data_info)
stub = types.SimpleNamespace(
    text_only=True,
    profile=None,
    hub_turn=False,
    steer=False,
    sandbox='read-only',
    extra_config=list(good_c.extra_config),
    provider='grok-cli',
    model='',
)
exc, data_info = R.pick_text_only_link(
    stub, root_value, {'provider': 'grok-cli'}, aux_engine._FallbackChain
)
verify('gate: another engine dressed like Codex is not accepted', exc is None, data_info)

code_text = open(os.path.join(SERVER, 'resonance.py'), encoding='utf-8').read()
verify('goal advice lists ChatGPT (Codex)', code_text.count('Claude Code, ChatGPT (Codex)') >= 2)

if breaks:
    raise SystemExit(f'{len(breaks)} FAIL: {breaks}')
print('ALL PASS')
