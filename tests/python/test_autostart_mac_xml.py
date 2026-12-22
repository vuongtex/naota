"""bin/naota-autostart.sh escapes &, < and > correctly on every bash a Mac may run.

    python tests/run.py autostart_mac_xml

Since bash 5.2 an "&" in the replacement half of ${var//pat/rep} means the matched text
(shopt patsub_replacement, on by default), so the old one-liner escape produced broken XML on
a Homebrew bash while the bash 3.2 that macOS ships was fine. What is checked:
  1. The esc() helper gives the same, correct entities with patsub_replacement on and off.
  2. A full install into a folder whose path holds &, < and > writes property lists that
     plistlib reads back with the exact paths (fake launchctl, sandbox HOME).
"""

from _paths import ROOT  # noqa: E402
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


SCRIPT = ROOT / 'bin' / 'naota-autostart.sh'
source = SCRIPT.read_bytes().decode('utf-8').replace('\r\n', '\n')
match = re.search(r'^esc\(\) \{\n.*?^\}\n', source, re.S | re.M)
check('esc() is defined in naota-autostart.sh', match is not None)
check('esc() does not lean on ${var//&/...}', match is not None and '//&/' not in match.group(0))

BASH = shutil.which('bash')
if BASH and match:
    sample = 'Tom & Jerry <dev> a&&b >x<'
    wanted = 'Tom &amp; Jerry &lt;dev&gt; a&amp;&amp;b &gt;x&lt;'
    for mode in ('-s', '-u'):
        snippet = f'shopt {mode} patsub_replacement 2>/dev/null\n{match.group(0)}esc "$1"'
        got = subprocess.run(
            [BASH, '-c', snippet, 'esc-test', sample], capture_output=True, text=True, timeout=30
        ).stdout
        check(f'esc() output is right with patsub_replacement {mode}', got == wanted, got)

    sandbox = Path(tempfile.mkdtemp(prefix='autostart-xml-'))
    install_dir = sandbox / 'my & <apps>'
    fake_bin = sandbox / 'fake'
    venv_python = install_dir / '.venv' / 'bin' / 'python'
    try:
        for folder in (install_dir / 'bin', venv_python.parent, fake_bin):
            folder.mkdir(parents=True)
        made_tree = True
    except OSError as exc:
        made_tree = False
        print(f'skip install run (file system refused the name: {exc})')
    if made_tree:
        script = install_dir / 'bin' / 'naota-autostart.sh'
        shutil.copy(SCRIPT, script)
        venv_python.write_text('#!/bin/sh\n')
        venv_python.chmod(0o755)
        launchctl = fake_bin / 'launchctl'
        launchctl.write_text('#!/bin/sh\nexit 0\n')
        launchctl.chmod(0o755)
        env = dict(os.environ, HOME=str(sandbox), PATH=f'{fake_bin}:' + os.environ.get('PATH', ''))
        subprocess.run([BASH, str(script), 'install'], env=env, capture_output=True, text=True, timeout=60)
        plist_path = sandbox / 'Library' / 'LaunchAgents' / 'com.naota.os.plist'
        try:
            agent = plistlib.loads(plist_path.read_bytes())
        except Exception as exc:
            agent = None
            check('server plist parses as XML', False, repr(exc))
        if agent is not None:
            args = agent.get('ProgramArguments', [])
            check('server plist parses as XML', True)
            check(
                'interpreter path with & < > survives the round trip',
                bool(args) and args[0].endswith('my & <apps>/.venv/bin/python'),
                str(args[:1]),
            )
else:
    print('skip bash runs (no bash)')

if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nPASS')
