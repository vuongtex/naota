"""Under launchd, the binary inside Tailscale.app must be asked to act as the CLI.

Run offline with: python tests/run.py tailscale_be_cli

Reported on macOS with Naota installed as a LaunchAgent: Remote access said "Tailscale not
signed in or stopped" while Tailscale.app was plainly running. When PATH has no `tailscale`,
Naota falls back to /Applications/Tailscale.app/Contents/MacOS/Tailscale, and that binary only
behaves as the CLI from a terminal or with TAILSCALE_BE_CLI=1. Launched by launchd it tried to
bring up the GUI instead and printed no JSON.

The fake binary written below copies that behaviour (JSON only when TAILSCALE_BE_CLI=1). The
checks:
  1. tailscale_info still reads the real state even though the server's environment does not
     carry the variable.
  2. The variable is not left behind in the server's own environment.
"""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-ts-be-cli-'))
os.environ.pop('TAILSCALE_BE_CLI', None)

import remote_tunnel  # noqa: E402

failures = []
GUI_REFUSAL = (
    "The Tailscale GUI failed to start: The operation couldn't be completed. "
    '(Tailscale.CLIError error 3.)'
)


def check(name, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + name
    if not passed:
        failures.append(name)
        if detail:
            line += f'  [{detail}]'
    print(line)


FAKE_TAILSCALE_LINES = [
    f'#!{sys.executable}',
    'import json, os, sys',
    'node = {"DNSName": "mac.tail1234.ts.net.", "TailscaleIPs": ["100.64.0.7"]}',
    'if os.environ.get("TAILSCALE_BE_CLI") != "1":',
    f'    print({GUI_REFUSAL!r})',
    '    sys.exit(1)',
    'print(json.dumps({"BackendState": "Running", "Self": node}))',
    '',
]


def write_fake_tailscale(folder):
    """Create the fake app binary: a GUI-style refusal without the variable, status JSON with it."""
    binary = Path(folder) / 'Tailscale'
    binary.write_text('\n'.join(FAKE_TAILSCALE_LINES))
    binary.chmod(0o755)
    return binary


app_binary = write_fake_tailscale(tempfile.mkdtemp(prefix='naota-ts-app-'))

if os.name == 'nt':
    print('skip: the fake binary needs a POSIX shebang')
else:
    info = remote_tunnel.tailscale_info(str(app_binary))
    check(
        'the app binary answers as the CLI: backend Running', info.get('backend') == 'Running', info
    )
    check(
        'DNS name and IP read',
        (info.get('dns_name'), info.get('ip')) == ('mac.tail1234.ts.net', '100.64.0.7'),
        info,
    )
    check("the server's own environment is untouched", 'TAILSCALE_BE_CLI' not in os.environ)

if failures:
    print(f'\n{len(failures)} FAILED')
    raise SystemExit(1)
print('\nall ok')
