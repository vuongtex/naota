"""On Windows, Codex gets `windows.sandbox` so `--sandbox workspace-write`
really allows writes.

    python tests/run.py codex_windows_sandbox

The bug: with no `[windows] sandbox` in config.toml, Codex on Windows quietly
downgrades `workspace-write` to `read-only`. Every background job at `auto` on a
native Windows install could not write its output and stopped as if it waited
for the owner. Setting `windows.sandbox="unelevated"` (no admin prompt) makes
the session really `workspace-write`; the reporter checked it with codex-cli
0.162.1.

Pinned here (Windows is simulated, CI runs on Linux):
  1. Windows + a sandbox: both the `codex exec` argv and the `codex app-server` argv carry the override
  2. full access (no sandbox): no override
  3. not Windows: no override, argv as before
  4. a `[windows] sandbox` already in config.toml of that Codex home is kept (no override that would beat it)"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-codex-win-'))

import claude_cli  # noqa: E402
import codex_steer  # noqa: E402

breaks = []
replace = 'windows.sandbox="unelevated"'


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  {str(additional)[:400]}' if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


def has_replace(argv_val):
    return any(first == '-c' and second == replace for first, second in zip(argv_val, argv_val[1:]))


def build_cli(sandbox_val, base_dir):
    cli_val = claude_cli.CodexCLI(
        cwd=tempfile.mkdtemp(prefix='naota-codex-win-cwd-'), tag='bg-test'
    )
    cli_val.sandbox = sandbox_val
    cli_val.codex_home = str(base_dir)
    cli_val.transport = 'ws'
    return cli_val


empty_base_dir = Path(tempfile.mkdtemp(prefix='naota-codex-win-home-'))
(empty_base_dir / 'config.toml').write_text('model = "gpt-5"\n', encoding='utf-8')

with patch.object(claude_cli, '_windows', lambda: True):
    cli_val = build_cli('workspace-write', empty_base_dir)
    exec_argv_val = cli_val._build_args()
    program_argv = codex_steer._args(cli_val, None)
    verify('1. codex exec carries windows.sandbox', has_replace(exec_argv_val), exec_argv_val)
    verify(
        '1. the override sits before the exec subcommand',
        has_replace(exec_argv_val[: exec_argv_val.index('exec')]),
        exec_argv_val,
    )
    verify(
        '1. --sandbox workspace-write is still passed',
        'workspace-write' in exec_argv_val,
        exec_argv_val,
    )
    verify('1. codex app-server carries windows.sandbox', has_replace(program_argv), program_argv)
    verify(
        '1. read-only gets it too',
        has_replace(build_cli('read-only', empty_base_dir)._build_args()),
    )

    complete = build_cli(None, empty_base_dir)
    verify(
        '2. full access: no override',
        not has_replace(complete._build_args())
        and not has_replace(codex_steer._args(complete, None)),
    )

    chosen = Path(tempfile.mkdtemp(prefix='naota-codex-win-home2-'))
    (chosen / 'config.toml').write_text('[windows]\nsandbox = "elevated"\n', encoding='utf-8')
    preserved = build_cli('workspace-write', chosen)
    verify(
        '4. config.toml choice kept (exec)',
        not has_replace(preserved._build_args()),
        preserved._build_args(),
    )
    verify(
        '4. config.toml choice kept (app-server)',
        not has_replace(codex_steer._args(preserved, None)),
    )
    no_conf = build_cli('workspace-write', Path(tempfile.mkdtemp(prefix='naota-codex-win-home3-')))
    verify('4. no config.toml at all: override added', has_replace(no_conf._build_args()))

with patch.object(claude_cli, '_windows', lambda: False):
    cli_val = build_cli('workspace-write', empty_base_dir)
    verify('3. Linux/macOS: no override (exec)', not has_replace(cli_val._build_args()))
    verify(
        '3. Linux/macOS: no override (app-server)',
        not has_replace(codex_steer._args(cli_val, None)),
    )

if breaks:
    raise SystemExit(f'{len(breaks)} check(s) failed: {breaks}')
print('all ok')
