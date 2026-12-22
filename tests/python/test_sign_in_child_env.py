"""The commands that sign an account in, or fetch a tool, start without the server's credentials.

    python tests/run.py sign_in_child_env      (no network; a tiny Python script stands in for npx)

A real child process is started by each launcher and reports the names it received. It must get its
own HOME and everything an npm command needs (PATH and, on Windows, SystemRoot, APPDATA...), and
none of the credentials the server itself runs with.
"""

import _paths  # noqa: F401
import asyncio, json, os, sys, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-sign-in-env-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
SECRETS = {
    'NAOTA_ADMIN_PASSWORD': 'a1',
    'WATCHTOWER_TOKEN': 'b2',
    'OPENAI_API_KEY': 'c3',
    'GITHUB_TOKEN': 'd4',
}
os.environ.update(SECRETS)
os.environ['NPM_CONFIG_REGISTRY'] = 'https://registry.example'

import optional_tools, qr_login, zalo_cli, zalo_login  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


HOME = STATE / 'home'
HOME.mkdir()
REPORT = [sys.executable, '-c', 'import json, os; print(json.dumps(dict(os.environ)))']
NEEDED = ['PATH', 'NPM_CONFIG_REGISTRY']
if os.name == 'nt':
    NEEDED += [name for name in ('SYSTEMROOT', 'COMSPEC', 'APPDATA', 'PATHEXT') if name in os.environ]


def inspect(who, received, home=True):
    names = {name.upper(): value for name, value in received.items()}
    leaked = sorted(set(SECRETS) & set(names))
    expect(f'{who}: no server credential', not leaked, leaked)
    missing = [name for name in NEEDED if name not in names]
    expect(f'{who}: keeps what npx needs', not missing, missing)
    if home:
        expect(f'{who}: runs in its own home', names.get('HOME') == names.get('USERPROFILE') == str(HOME))


for who, module in (('pack QR sign-in', qr_login), ('Zalo sign-in', zalo_login)):
    child = module._launch(REPORT, str(HOME))
    printed, _ = child.communicate(timeout=60)
    inspect(who, json.loads(printed))

code, printed, problem = asyncio.run(zalo_cli.run(REPORT, str(HOME), timeout=60))
expect('Zalo command: ran', code == 0, problem)
inspect('Zalo command', json.loads(printed))

browser_env = optional_tools._lenh_cai('browser')[2]
inspect('browser download', browser_env, home=False)
expect('browser download: knows its folder', optional_tools.ENV_BROWSERS_PATH in browser_env)

if failures:
    print(f'\nFAIL - test_sign_in_child_env: {failures}')
    sys.exit(1)
print('\nOK - test_sign_in_child_env')
