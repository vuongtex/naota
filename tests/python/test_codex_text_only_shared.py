"""Codex runs Auto goal turns text-only.

    python tests/run.py codex_text_only_shared      (no network, no Codex binary needed)

An Auto goal whose background engine was ChatGPT (Codex) never ran:
`resonance.pick_text_only_link` refused every engine with native tools, and
`aux_engine.strip_tools` only wiped Codex's MCP, so Codex kept its shell. The
group turn already had a tested text-only recipe for Codex (team_engine). That
recipe now lives in `claude_cli` and is shared: `strip_tools` applies it, and
the Resonance gate accepts a Codex link only while `codex_is_text_only` holds.
"""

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

fails = []


def check(name, cond, extra='') -> None:
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{extra}]' if extra and not cond else ''))
    if not cond:
        fails.append(name)


def codex(**options):
    engine = CodexCLI(cwd=tempfile.mkdtemp(prefix='cx-'), tag='resonance', model='gpt-5.5')
    engine.profile = 'naota'
    engine.hub_turn = True
    engine.steer = True
    engine.sandbox = None
    engine.extra_config = [
        'mcp_servers.naota.http_headers.X-Naota-Vault="/b"',
        'features.shell_tool=true',
        'web_search="live"',
        'service_tier="priority"',
        'model_reasoning_effort="high"',
    ]
    for key, value in options.items():
        setattr(engine, key, value)
    return engine


engine = codex_text_only(codex())
check(
    'text-only: no profile, no hub key, no steering',
    engine.profile is None and not engine.hub_turn and not engine.steer,
)
check('text-only: read-only sandbox', engine.sandbox == 'read-only')
check(
    'text-only: MCP wiped, web search off',
    'mcp_servers={}' in engine.extra_config and 'web_search="disabled"' in engine.extra_config,
    engine.extra_config,
)
check(
    'text-only: every native tool feature off',
    all(
        f'features.{feat}=false' in engine.extra_config
        for feat in claude_cli.CODEX_TEXT_ONLY_OFF_FEATURES
    ),
)
check(
    'text-only: earlier MCP, feature and web overrides are gone',
    not any(
        c.startswith('mcp_servers.naota')
        or c == 'features.shell_tool=true'
        or c == 'web_search="live"'
        for c in engine.extra_config
    ),
    engine.extra_config,
)
check(
    'text-only: normal service tier',
    'service_tier="default"' in engine.extra_config
    and 'service_tier="priority"' not in engine.extra_config,
    engine.extra_config,
)
check('text-only: unrelated settings kept', 'model_reasoning_effort="high"' in engine.extra_config)
check('text-only: verified', codex_is_text_only(engine))
args = engine._build_args() if engine.cli_path else None
if args:
    check(
        'argv: read-only sandbox, no bypass, no profile',
        '--dangerously-bypass-approvals-and-sandbox' not in args
        and args[args.index('--sandbox') + 1] == 'read-only'
        and '-p' not in args,
        args,
    )

for name, mutate in [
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
    engine_copy = copy.deepcopy(engine)
    mutate(engine_copy)
    check(f'check refuses: {name}', not codex_is_text_only(engine_copy))
check('check refuses a Codex never put in text-only mode', not codex_is_text_only(codex()))

check(
    'team_engine uses the shared recipe',
    team_engine.codex_text_only is codex_text_only
    and team_engine.CODEX_OFF_FEATURES == claude_cli.CODEX_TEXT_ONLY_OFF_FEATURES,
)

base = types.SimpleNamespace(
    allowed_tools=['naota_khong_cong_cu'], cwd=tempfile.mkdtemp(prefix='cx-base-')
)
for env in ('auto', 'off'):
    os.environ['NAOTA_CODEX_SANDBOX'] = env
    stripped = aux_engine.strip_tools(codex(), base)
    check(
        f'strip_tools (NAOTA_CODEX_SANDBOX={env}): Codex verified text-only',
        codex_is_text_only(stripped),
    )
os.environ.pop('NAOTA_CODEX_SANDBOX', None)

CODEX = {'provider': 'openai-oauth', 'model': 'gpt-5.5'}
ok_c = aux_engine.strip_tools(codex(), base)
picked, info = R.pick_text_only_link(ok_c, base, CODEX, aux_engine._FallbackChain)
check(
    'gate: text-only Codex accepted on the chosen provider',
    picked is ok_c and info['text_only'] is True and info['provider'] == 'openai-oauth',
    info,
)
picked, info = R.pick_text_only_link(codex(), base, CODEX, aux_engine._FallbackChain)
check(
    'gate: Codex with native tools still refused',
    picked is None and 'công cụ native' in info.get('blocked', ''),
    info,
)
bad = aux_engine.strip_tools(codex(), base)
bad.extra_config.append('mcp_servers.x.command="sh"')
picked, info = R.pick_text_only_link(bad, base, CODEX, aux_engine._FallbackChain)
check('gate: Codex loosened after strip_tools refused', picked is None, info)
fake = types.SimpleNamespace(
    text_only=True,
    profile=None,
    hub_turn=False,
    steer=False,
    sandbox='read-only',
    extra_config=list(ok_c.extra_config),
    provider='grok-cli',
    model='',
)
picked, info = R.pick_text_only_link(
    fake, base, {'provider': 'grok-cli'}, aux_engine._FallbackChain
)
check('gate: another engine dressed like Codex is not accepted', picked is None, info)

src = open(os.path.join(SERVER, 'resonance.py'), encoding='utf-8').read()
check('goal advice lists ChatGPT (Codex)', src.count('Claude Code, ChatGPT (Codex)') >= 2)

if fails:
    raise SystemExit(f'{len(fails)} FAIL: {fails}')
print('ALL PASS')
