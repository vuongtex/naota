"""./update.sh restarts Naota with the data folder, port and compose files this copy already uses.

    python tests/run.py update_sh_keeps_setup
"""

from _paths import ROOT  # noqa: E402
import os, re, shutil, subprocess, sys, tempfile, time  # noqa: E401
from pathlib import Path

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


bash = next((p for p in (r'C:\Program Files\Git\bin\bash.exe', shutil.which('bash')) if p and Path(p).exists()), None)


def copy_of_naota(env_file, **tools):
    """A folder with update.sh, its .env and stand-ins for the programs it calls."""
    box = Path(tempfile.mkdtemp(prefix='naota-updsh-'))
    for folder in ('server', 'fake', '.venv/bin'):
        (box / folder).mkdir(parents=True)
    script = (ROOT / 'update.sh').read_text(encoding='utf-8')
    (box / 'update.sh').write_text(script, encoding='utf-8', newline='\n')
    (box / '.env').write_text(env_file, encoding='utf-8', newline='\n')
    for name in ('docker-compose.yml', 'docker-compose.https.yml', 'docker-compose.multi.yml'):
        (box / name).write_text('')
    shown = 'echo "state=$NAOTA_STATE_DIR $*" > ../started\n'
    stand_ins = {
        'git': 'exit 0', 'npm': 'exit 0', 'systemctl': 'exit 1', 'sleep': 'exit 0', 'launchctl': 'exit 1',
        'lsof': 'echo "$*" >> asked', 'docker': 'exit 1', 'nohup': 'exec "$@"', **tools,
    }
    for name, body in stand_ins.items():
        (box / 'fake' / name).write_text('#!/bin/bash\n' + body + '\n', encoding='utf-8', newline='\n')
    (box / '.venv/bin/python').write_text('#!/bin/bash\n' + shown, encoding='utf-8', newline='\n')
    (box / '.venv/bin/pip').write_text('#!/bin/bash\nexit 0\n', encoding='utf-8', newline='\n')
    for tool in [*(box / 'fake').iterdir(), *(box / '.venv/bin').iterdir()]:
        os.chmod(tool, 0o755)
    return box


def run(box, mode):
    clean = {k: v for k, v in os.environ.items() if not k.startswith('NAOTA_')}
    line = f"cd '{box.as_posix()}' && export PATH=\"$PWD/fake:$PATH\" && bash update.sh {mode}"
    return subprocess.run([bash, '-c', line], capture_output=True, text=True, encoding='utf-8', env=clean)


if bash is None:
    print('skipped: no bash on this machine')
    sys.exit(0)

box = copy_of_naota('NAOTA_PORT=\'8123\'\nNAOTA_HOST=0.0.0.0\r\n')
done = run(box, 'native')
for _ in range(50):
    if (box / 'started').exists() and (box / 'started').read_text():
        break
    time.sleep(0.1)
started = (box / 'started').read_text() if (box / 'started').exists() else done.stderr
asked = (box / 'asked').read_text() if (box / 'asked').exists() else ''
check('so is its port, quotes or not', '--port 8123' in started)
check('an update never opens Naota to the network by itself', '--host 127.0.0.1 ' in started)
check('only the program that serves the port is stopped', 'tcp:8123' in asked and 'LISTEN' in asked)



def state_after_update(line, *files):
    """(data folder Naota starts with, what the update said) for a .env line and the data files there are."""
    box = copy_of_naota('')
    (box / '.env').write_text(line.replace('BOX', re.sub(r'^([A-Za-z]):', r'/\1', box.as_posix())), encoding='utf-8', newline='\n')
    for rel in files:
        (box / rel).parent.mkdir(exist_ok=True)
        (box / rel).write_text('x')
    done = run(box, 'native')
    for _ in range(50):
        if (box / 'started').exists() and (box / 'started').read_text():
            break
        time.sleep(0.1)
    return (box / 'started').read_text().split(' -m ')[0].rpartition('/')[2], done.stderr


# install.sh always starts Naota on server/, whatever .env says.
ELSEWHERE = 'NAOTA_STATE_DIR="BOX/kho data"  # moved?\n'
SERVER, KHO = 'server/conversations.db', 'kho data/conversations.db'
check('data in server/ is found although .env names an empty folder', state_after_update(ELSEWHERE, SERVER)[0] == 'server')
check('also when only its settings are there', state_after_update(ELSEWHERE, 'server/settings.json', KHO)[0] == 'server')
folder, said = state_after_update(ELSEWHERE, SERVER, KHO)
check('data in both places: server/ stays, as in earlier releases', folder == 'server')
check('and the update says so', 'both' in said and 'kho data' in said)
check('data only in the folder of .env is followed', state_after_update(ELSEWHERE, KHO) == ('kho data', ''))
check('written with export too', state_after_update('export NAOTA_STATE_DIR=BOX/kho data # x\n', KHO)[0] == 'kho data')
check('a new copy without data starts in server/', state_after_update(ELSEWHERE)[0] == 'server')

box = copy_of_naota('')
run(box, 'native')
time.sleep(0.5)
started = (box / 'started').read_text() if (box / 'started').exists() else ''
check('without settings the usual folder and port stay', '/server ' in started and '--port 7777' in started)

DOCKER = '''echo "$*" >> calls
case "$1 $2" in
  "ps -a") printf 'shop2\\nnaota-caddy\\n' ;;
  "network inspect") exit 0 ;;
  "inspect -f")
    case "$*" in
      *naota-caddy*) echo "%s" ;;
      *Networks*) echo "%s" ;;
    esac ;;
  "port "*) exit 1 ;;
esac'''


def compose_files(caddy_folder, networks):
    box = copy_of_naota('NAOTA_NAME=shop2\n')
    folder = box.as_posix() if caddy_folder == 'own' else '/opt/other'
    (box / 'fake/docker').write_text('#!/bin/bash\n' + DOCKER % (folder, networks) + '\n', encoding='utf-8', newline='\n')
    os.chmod(box / 'fake/docker', 0o755)
    run(box, 'docker')
    calls = (box / 'calls').read_text().splitlines()
    return next((line for line in calls if line.startswith('compose') and ' up ' in line), '')


check('a copy with another name keeps its own HTTPS', 'docker-compose.https.yml' in compose_files('own', 'shop2_default'))
plain = compose_files('other', 'shop2_default')
check('the Caddy of another copy is not taken for its own', 'https' not in plain)
check('a shared proxy this copy does not use changes nothing', plain and 'multi' not in plain)
check('one it does use is kept', 'docker-compose.multi.yml' in compose_files('other', 'naota-web'))

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
