"""A reminder (or Kanban job) whose background brain is Codex must reach the hub
WITH the turn key.

    python tests/run.py codex_bg_turn_key

The bug: `aux_engine._build_codex` never set `hub_turn`, so the Codex process of
a scheduled job called the hub without `X-Naota-Turn`. The hub bound "nobody",
and `naota_team` op=dispatch refused with "không rõ ai đang giao việc (lượt
không có danh tính)". A 5am reminder "wake the marketing team" ran, failed that
check, and the team never started.

Pinned here, with no model and no network:
  1. hub on + hub profile: the background Codex carries the key of the bound reminder turn, and that key resolves to a
     turn the team dispatch check accepts (kenh=reminder, also kenh=kanban)
  2. hub off: no override (the profile has no hub entry, an override would be a broken half-entry)
  3. no profile: no override
  4. no bound turn: no override, so a job nobody scheduled still cannot dispatch"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-codex-bg-turn-'))

import aux_engine  # noqa: E402
import config as cfgmod  # noqa: E402
import team_dispatch  # noqa: E402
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


class _Base:
    """The Claude engine a reminder builds before the swap: only the fields
    `_build_codex` reads."""

    cwd = tempfile.mkdtemp(prefix='naota-codex-bg-cwd-')
    tag = 'reminder:r_test'
    system_prompt = 'x'
    naota_vault = cwd
    naota_mode = 'full'


def _options(center=True):
    return {'mcp': {'hub': center}}


def _replace(params):
    return [first for first in params if str(first).startswith(turn_context.CODEX_HEADER_KEY + '=')]


def _build_fn(center=True, persona='naota-test'):
    with patch.object(cfgmod, 'read_settings', lambda: _options(center)):
        return aux_engine._build_codex(
            {'provider': aux_engine.CODEX, 'model': ''},
            _Base(),
            'full',
            _Base.tag,
            (lambda: persona) if persona else None,
        )


for kenh_val in ('reminder', 'kanban'):
    cc_val = _build_fn()
    verify(f'1 {kenh_val}: hub on + profile -> hub_turn on', cc_val.hub_turn is True)
    cred = turn_context.bind(turn_context.make(kenh_val, chat_id='web:s1', job=f'{kenh_val}:x'))
    try:
        over_val = _replace(cc_val._build_args())
        verify(f'1 {kenh_val}: one turn override on the argv', len(over_val) == 1, over_val)
        field = over_val[0].split('=', 1)[1].strip('"') if over_val else ''
        round = turn_context.resolve_key(field)
        verify(
            f"1 {kenh_val}: the key resolves to this job's turn",
            (round or {}).get('kenh') == kenh_val,
            round,
        )
        try:
            team_dispatch.check_caller(round)
            good = True
        except team_dispatch.DispatchError as ex_val:
            good = str(ex_val)
        verify(f'1 {kenh_val}: team dispatch accepts the scheduled job', good is True, good)
    finally:
        turn_context.reset(cred)

cc_val = _build_fn(center=False)
cred = turn_context.bind(turn_context.make('reminder', job='reminder:x'))
try:
    verify('2 hub off -> hub_turn off', cc_val.hub_turn is False)
    verify('2 hub off -> no override', not _replace(cc_val._build_args()))
    # Brain and level overrides would be a `naota` entry with headers and no url: Codex refuses the whole config.
    half_val = [
        first for first in cc_val._build_args() if str(first).startswith('mcp_servers.naota.')
    ]
    verify(
        '2 hub off -> no mcp_servers.naota override at all (no half entry)', not half_val, half_val
    )
finally:
    turn_context.reset(cred)

cc_val = _build_fn(persona=None)
half_val = [first for first in cc_val._build_args() if str(first).startswith('mcp_servers.naota.')]
verify('3 no profile -> no mcp_servers.naota override at all', not half_val, half_val)
cc_val = _build_fn()
verify(
    '1 hub on -> brain and level overrides still set',
    any(
        str(first).startswith('mcp_servers.naota.http_headers.X-Naota-Mode=')
        for first in cc_val._build_args()
    ),
)

cc_val = _build_fn(persona=None)
cred = turn_context.bind(turn_context.make('reminder', job='reminder:x'))
try:
    verify('3 no profile -> no override', not _replace(cc_val._build_args()))
finally:
    turn_context.reset(cred)

cc_val = _build_fn()
verify('4 no bound turn -> no override', not _replace(cc_val._build_args()))
try:
    team_dispatch.check_caller(None)
    good = False
except team_dispatch.DispatchError:
    good = True
verify('4 no turn -> dispatch still refused', good)

print('PASS' if not breaks else f'FAIL {len(breaks)}')
raise SystemExit(1 if breaks else 0)
