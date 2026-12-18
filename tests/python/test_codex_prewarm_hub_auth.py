"""A prewarmed Codex app-server keeps the hub Bearer and swaps only the turn
header.

    python tests/run.py codex_prewarm_hub_auth

The bug: `codex_steer._recipe` looked for the lane argument with the bare prefix
`mcp_servers.naota.http_headers.`. The flattened hub profile puts
`...http_headers.Authorization="Bearer <hub token>"` in argv ahead of the turn
key, so the prewarm replaced the hub Bearer with the lane key. Every prewarmed
process then got 401 from /hub/mcp and the next chat turn ran without a single
Naota tool.

Pinned here, with no Codex binary and no network:
  1. argv built from a real hub profile + vault override + turn key: the prewarm keeps `Authorization`,
     `X-Naota-Mode` and `X-Naota-Vault` as they were, and only the `X-Naota-Turn` argument carries the lane key
  2. argv without a turn key (hub turn off): no lane, argv unchanged"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-codex-prewarm-'))

import codex_steer  # noqa: E402
import turn_context  # noqa: E402

breaks = []


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  {str(additional)[:400]}' if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


class _Cli:
    cwd = tempfile.mkdtemp(prefix='naota-codex-prewarm-cwd-')
    tag = 'chat-test'
    sandbox = 'workspace-write'
    model = ''
    instructions = ''


class _Stop(Exception):
    pass


def _argv_of_prewarm_fn(params):
    """Run the recipe's opener with `_spawn` stubbed out: returns the argv it
    would start, or None."""
    observed = {}

    def stub_launch(argv, cwd, acct_home, tag='') -> None:
        observed['argv'] = list(argv)
        raise _Stop()

    real_val = codex_steer._spawn
    codex_steer._spawn = stub_launch
    try:
        opener_val = codex_steer._recipe(_Cli(), params, None, 'thread-1')
        try:
            asyncio.run(opener_val())
        except _Stop:
            pass
    finally:
        codex_steer._spawn = real_val
    return observed.get('argv')


base_dir = Path(tempfile.mkdtemp(prefix='naota-codex-prewarm-home-'))
(base_dir / 'naota.config.toml').write_text(
    '[mcp_servers.naota]\n'
    'url = "http://127.0.0.1:7777/hub/mcp"\n'
    'startup_timeout_sec = 20\n'
    '[mcp_servers.naota.http_headers]\n'
    '"Authorization" = "Bearer HUB-TOKEN"\n'
    '"X-Naota-Mode" = "full"\n',
    encoding='utf-8',
)
persona = codex_steer.profile_overrides('naota', base_dir)
auth_param = next((first for first in persona if '.http_headers.Authorization=' in first), None)
verify('the flattened profile carries the hub Bearer', auth_param is not None, persona)

archive_param = 'mcp_servers.naota.http_headers.X-Naota-Vault="/brains/Test"'
round_param = f'{turn_context.CODEX_HEADER_KEY}="turn-key-of-the-last-turn"'


def _program_service_argv(replaces):
    output = ['codex']
    for ch in replaces:
        output += ['-c', ch]
    return output + ['app-server']


params = _program_service_argv(persona + [archive_param, round_param])

argv = _argv_of_prewarm_fn(params)
verify('1. the prewarm starts a process', argv is not None)
argv = argv or []
verify('1. the hub Bearer survives the prewarm', auth_param in argv, argv)
verify(
    '1. the hub mode header survives',
    any(first.endswith('X-Naota-Mode="full"') for first in argv),
    argv,
)
verify('1. the vault header survives', archive_param in argv, argv)
round_params = [first for first in argv if first.startswith(turn_context.CODEX_HEADER_KEY + '=')]
verify('1. exactly one turn header', len(round_params) == 1, round_params)
verify(
    '1. the turn header carries a fresh lane key',
    round_params and round_params[0] != round_param,
    round_params,
)
verify(
    '1. argv keeps its length (one swap, nothing dropped)',
    len(argv) == len(params),
    (len(argv), len(params)),
)

params_no_round = _program_service_argv(persona + [archive_param])
argv2_val = _argv_of_prewarm_fn(params_no_round) or []
verify('2. without a turn key the argv is unchanged', argv2_val == params_no_round, argv2_val)

if breaks:
    raise SystemExit(f'{len(breaks)} check(s) failed: {breaks}')
print('all ok')
