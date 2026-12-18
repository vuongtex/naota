"""Codex must find its home folder even when Windows will not tell it.

    python tests/run.py codex_home_env      (no network)

Bug seen (Windows): every ChatGPT turn died with "Codex lỗi (exit 1): WARNING:
proceeding, even though we could not create PATH aliases: Could not find home
directory". Codex finds home with `dirs::home_dir()`, which on Windows asks the
user profile API and ignores USERPROFILE, so a broken or temporary profile
leaves Codex blind while Naota (which reads USERPROFILE/HOME) still sees the
ChatGPT sign-in. Naota now hands Codex an explicit CODEX_HOME on every spawn.

Checks:
  1. codex_env sets CODEX_HOME to <home>/.codex and creates it (Codex canonicalizes it).
  2. A CODEX_HOME the user set is left alone.
  3. Naota not knowing home either adds nothing.
  4. CodexCLI.query really passes it: a fake Codex that fails exactly like the customer's
     without CODEX_HOME answers normally.
  5. The home-directory failure shows a plain-language message, raw Codex lines kept.
  6. Every Codex spawn site (models list, ChatGPT Live app-server) gets the same env."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-codexhome-env-'))
os.environ.setdefault('NAOTA_STATE_DIR', str(scratch / 'state'))
os.environ.pop('CODEX_HOME', None)
base_dir = scratch / 'home'
base_dir.mkdir()
os.environ['USERPROFILE'] = str(base_dir)
os.environ['HOME'] = str(base_dir)

import claude_cli  # noqa: E402
from claude_cli import CodexCLI  # noqa: E402

_breaks = []


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(additional) + ']') if additional and not predicate else '')
    )
    if not predicate:
        _breaks.append(label)


# == 1. CODEX_HOME derived from Naota's home, folder created ==
env_val = claude_cli.codex_env()
verify(
    'codex_env sets CODEX_HOME = <home>/.codex',
    env_val.get('CODEX_HOME') == str(base_dir / '.codex'),
    env_val.get('CODEX_HOME'),
)
verify('the folder exists so Codex can canonicalize it', (base_dir / '.codex').is_dir())
verify("codex_env does not touch the server's own environment", 'CODEX_HOME' not in os.environ)
verify(
    'the rest of the environment is carried over',
    env_val.get('NAOTA_STATE_DIR') == os.environ['NAOTA_STATE_DIR'],
)

# == 2. user-set CODEX_HOME wins ==
os.environ['CODEX_HOME'] = str(scratch / 'custom')
verify(
    'a CODEX_HOME the user set is kept',
    claude_cli.codex_env().get('CODEX_HOME') == str(scratch / 'custom'),
)
os.environ.pop('CODEX_HOME')

# == 3. Naota does not know home either: add nothing ==
_initial_value_base_dir = claude_cli._home_dir
claude_cli._home_dir = lambda: Path('')
verify('unknown home adds no CODEX_HOME', 'CODEX_HOME' not in claude_cli.codex_env())
claude_cli._home_dir = _initial_value_base_dir

# == 4. CodexCLI.query passes it to the real spawn ==
program_text = (
    'import json, os, sys\n'
    "h = os.environ.get('CODEX_HOME')\n"
    'if not h:\n'
    "    sys.stderr.write('WARNING: proceeding, even though we could not create PATH aliases: '\n"
    "                     'Could not find home directory\\n')\n"
    "    sys.stderr.write('Error: Could not find home directory\\n')\n"
    '    sys.exit(1)\n'
    "print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'home=' + h}}), flush=True)\n"
    "print(json.dumps({'type': 'turn.completed', 'usage': {}}), flush=True)\n"
)


def execute_round():
    cli_val = CodexCLI(cwd=str(scratch))
    cli_val.cli_path = sys.executable
    cli_val._build_args = lambda: [sys.executable, '-c', program_text]

    async def gather():
        return [exc async for exc in cli_val.query('hi')]

    return asyncio.run(gather())


evs_val = execute_round()
last = next((exc for exc in evs_val if exc.get('type') == 'final'), {})
errs = [exc for exc in evs_val if exc.get('type') == 'error']
verify(
    'Codex answers when Windows hides home (CODEX_HOME passed)',
    last.get('content') == 'home=' + str(base_dir / '.codex') and not errs,
    (last, errs),
)

# Same fake Codex, but Naota cannot find home either: the error must be readable.
claude_cli._home_dir = lambda: Path('')
evs_val = execute_round()
claude_cli._home_dir = _initial_value_base_dir
failure2 = next((exc.get('content') for exc in evs_val if exc.get('type') == 'error'), '')
verify(
    'home failure explained in plain words',
    'Codex không tìm thấy thư mục người dùng' in failure2
    or 'Codex could not find the user folder' in failure2,
    failure2,
)
verify('raw Codex line kept for diagnosis', 'Could not find home directory' in failure2, failure2)

# == 5. other failures keep the old wording ==
verify(
    'other exits keep the old message',
    claude_cli.codex_error_text(2, ['error: unexpected argument'])
    == 'Codex lỗi (exit 2):\nerror: unexpected argument',
)

# == 6. every spawn site gets the env ==
import codex_models  # noqa: E402
import codex_realtime  # noqa: E402

observed = {}


class _Dead:
    stdin = stdout = None

    def poll(self):
        return 1

    def kill(self) -> None:
        pass

    def wait(self, timeout=None):
        return 1


def _capture_fn(label):
    def factory_fn(argv, **kw) -> None:
        observed[label] = (kw.get('env') or {}).get('CODEX_HOME')
        raise OSError('stop here')

    return factory_fn


codex_models.list_models(timeout=1, cli_path='codex-fake', popen_factory=_capture_fn('models'))
verify(
    'model list spawn gets CODEX_HOME', observed.get('models') == str(base_dir / '.codex'), observed
)

backend = codex_realtime.AppServer('codex-fake', popen_factory=_capture_fn('live'))
try:
    backend._spawn()
except OSError:
    pass
verify(
    'ChatGPT Live app-server gets CODEX_HOME',
    observed.get('live') == str(base_dir / '.codex'),
    observed,
)

print()
if _breaks:
    print(f'{len(_breaks)} FAIL')
    raise SystemExit(1)
print('TẤT CẢ OK')
