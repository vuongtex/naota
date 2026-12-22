"""Claude Code is installed by the Docker container on its first start, not shipped in the image.

Run: python tests/run.py docker_claude_lan_dau   (no network: a fake `npm` sits first on PATH)

Background: Claude Code is Anthropic's proprietary software ("All rights reserved", used under
Anthropic's Commercial Terms), and those terms give no right to redistribute it. The public GHCR
image used to carry it twice: `npm install -g @anthropic-ai/claude-code` in the Dockerfile, and the
copy that the claude-agent-sdk wheel bundles under `_bundled/`. Now the image carries neither and
docker/entrypoint.sh installs it from Anthropic's npm package into ~/.local (linked onto /data).

What this file pins down:
  1. The Dockerfile installs no Claude Code, deletes the SDK's bundled copy, still passes the
     pinned version through (NAOTA_CLAUDE_CLI_VERSION) and puts ~/.local/bin on PATH.
  2. First boot installs the pinned version into ~/.local/bin and says "ok"; the server command
     does not wait for it. The next boot with the same pin downloads nothing.
  3. A new pin (a new image) installs again. An upgrade that fails offline keeps the copy that is
     already there ("ok"); with no copy at all the state says "failed".
  4. NAOTA_AUTO_INSTALL_CLIS=0 and a working NAOTA_CLAUDE_BIN both skip the install.
  5. The Models card reads the state back, and on Docker the manual command targets ~/.local.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import contextlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

failures = []


def expect(name, cond, detail=''):
    note = '' if cond else f'  [{detail!r}]'
    print(f"{'ok  ' if cond else 'FAIL'} {name}{note}")
    if not cond:
        failures.append(name)


ENTRYPOINT = ROOT / 'docker' / 'entrypoint.sh'
DOCKERFILE = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
STATE_FOLDER = '.cli-auto-install'

# 1. The image itself.
expect(
    'the Dockerfile no longer installs Claude Code into the image',
    'npm install -g "@anthropic-ai/claude-code' not in DOCKERFILE
    and 'npm install -g @anthropic-ai/claude-code' not in DOCKERFILE,
)
expect(
    "the claude-agent-sdk wheel's bundled Claude Code is deleted right after pip install",
    'pip install --no-cache-dir -r requirements.txt && \\\n    rm -rf' in DOCKERFILE
    and "claude_agent_sdk.__file__))')/_bundled\"" in DOCKERFILE,
)
expect(
    'the release pin still reaches the container (ARG -> ENV)',
    'ARG CLAUDE_CLI_VERSION=' in DOCKERFILE
    and 'ENV NAOTA_CLAUDE_CLI_VERSION=${CLAUDE_CLI_VERSION}' in DOCKERFILE,
)
expect('~/.local/bin is on PATH in the image', '/home/naota/.local/bin' in DOCKERFILE)

# Plays `npm install -g --prefix <dir> ... <pkg>@<ver>`: drops an executable claude into
# <dir>/bin, logs the package, or fails on purpose when FAIL_NPM is set.
FAKE_NPM = '\n'.join(
    (
        '#!/bin/sh',
        'prefix=""; pkg=""; take=""',
        'for arg in "$@"; do',
        '  if [ "$take" = 1 ]; then prefix="$arg"; take=""; continue; fi',
        '  [ "$arg" = "--prefix" ] && take=1',
        '  pkg="$arg"',
        'done',
        'echo "$pkg" >> "$NPM_LOG"',
        '[ -n "$FAIL_NPM" ] && exit 1',
        'mkdir -p "$prefix/bin"',
        'printf "#!/bin/sh\\necho %s\\n" "$pkg" > "$prefix/bin/claude"',
        'chmod +x "$prefix/bin/claude"',
        '',
    )
)


def isolated_path(fake_bin):
    found = filter(None, map(shutil.which, ('sh', 'bash', 'mkdir', 'date', 'cat')))
    folders = [str(fake_bin), *(str(Path(tool).parent) for tool in found), '/usr/bin', '/bin']
    return os.pathsep.join(dict.fromkeys(folders))


def boot(workdir, **extra_env):
    root = Path(workdir)
    home, persisted, fake_bin = root / 'home', root / 'data' / 'home', root / 'fakebin'
    home.mkdir(parents=True, exist_ok=True)
    fake_bin.mkdir(exist_ok=True)
    npm = fake_bin / 'npm'
    npm.write_text(FAKE_NPM, newline='\n')
    npm.chmod(0o755)
    # agy and grok are not under test here: their downloads fail at once and stay out of the way.
    curl = fake_bin / 'curl'
    curl.write_text('#!/bin/sh\nexit 6\n', newline='\n')
    curl.chmod(0o755)
    env = {
        **os.environ,
        'HOME': str(home),
        'NAOTA_HOME_PERSIST': str(persisted),
        'PATH': isolated_path(fake_bin),
        'NPM_LOG': str(root / 'npm.log'),
        'NAOTA_CLAUDE_CLI_VERSION': '2.1.400',
        **extra_env,
    }
    if 'NAOTA_CLAUDE_BIN' not in extra_env:
        env.pop('NAOTA_CLAUDE_BIN', None)
    begin = time.monotonic()
    result = subprocess.run(
        ['sh', str(ENTRYPOINT), 'sh', '-c', 'echo SERVER_UP'],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result, time.monotonic() - begin, home, persisted / STATE_FOLDER


def read_state(state_dir):
    path = state_dir / 'claude'
    words = path.read_text().split() if path.exists() else []
    return words[0] if words else ''


def wait_finished(state_dir, timeout=20):
    give_up = time.monotonic() + timeout
    while True:
        word = read_state(state_dir)
        if word in ('ok', 'failed') or time.monotonic() >= give_up:
            return word
        time.sleep(0.2)


def wait_new_call(workdir, before, timeout=20):
    """Wait until the fake npm has been called once more (a state read alone could still see the
    word from the previous boot)."""
    give_up = time.monotonic() + timeout
    while len(npm_calls(workdir)) <= before and time.monotonic() < give_up:
        time.sleep(0.1)


def npm_calls(workdir):
    log = Path(workdir, 'npm.log')
    return log.read_text().splitlines() if log.exists() else []


def check_first_boot_and_pin():
    with TemporaryDirectory() as workdir:
        result, seconds, home, state_dir = boot(workdir)
        expect(
            'the server command runs right away',
            result.returncode == 0 and 'SERVER_UP' in result.stdout,
            result.stderr,
        )
        expect('booting does not wait for the Claude Code download', seconds < 5, seconds)
        expect('first boot installs Claude Code, state ok', wait_finished(state_dir) == 'ok')
        claude = home / '.local' / 'bin' / 'claude'
        expect('claude lands in ~/.local/bin (linked into the volume)', claude.is_file())
        expect(
            'the volume really holds it (survives a new container)',
            Path(workdir, 'data', 'home', '.local', 'bin', 'claude').is_file(),
        )
        expect(
            'the pinned version comes from Anthropic\'s npm package',
            npm_calls(workdir) == ['@anthropic-ai/claude-code@2.1.400'],
            npm_calls(workdir),
        )
        boot(workdir)
        wait_finished(state_dir)
        time.sleep(0.5)
        expect('same pin on the next boot: nothing downloaded again', len(npm_calls(workdir)) == 1)

        boot(workdir, NAOTA_CLAUDE_CLI_VERSION='2.1.401')
        wait_new_call(workdir, 1)
        wait_finished(state_dir)
        time.sleep(0.3)
        expect(
            'a new image with a new pin installs that version once',
            npm_calls(workdir)[-1:] == ['@anthropic-ai/claude-code@2.1.401'],
            npm_calls(workdir),
        )

        before = len(npm_calls(workdir))
        boot(workdir, NAOTA_CLAUDE_CLI_VERSION='2.1.402', FAIL_NPM='1')
        wait_new_call(workdir, before)
        time.sleep(0.3)  # the fake npm logs before it fails; let the entrypoint write its verdict
        expect(
            'offline upgrade: the copy already there keeps working (state ok)',
            wait_finished(state_dir) == 'ok' and claude.is_file(),
        )
        expect('the failed attempt is logged for support', (state_dir / 'install.log').is_file())


def check_offline_first_boot():
    with TemporaryDirectory() as workdir:
        state_dir = boot(workdir, FAIL_NPM='1')[3]
        expect('offline with no copy at all: state failed', wait_finished(state_dir) == 'failed')


def check_skips():
    with TemporaryDirectory() as workdir:
        result, _, _, state_dir = boot(workdir, NAOTA_AUTO_INSTALL_CLIS='0')
        time.sleep(1)
        expect(
            'NAOTA_AUTO_INSTALL_CLIS=0: no Claude Code install, no state',
            result.returncode == 0 and not npm_calls(workdir) and not state_dir.exists(),
        )
    with TemporaryDirectory() as workdir:
        own = Path(workdir, 'own-claude')
        own.write_text('#!/bin/sh\necho mine\n', newline='\n')
        own.chmod(0o755)
        state_dir = boot(workdir, NAOTA_CLAUDE_BIN=str(own))[3]
        expect('a working NAOTA_CLAUDE_BIN is used as is', wait_finished(state_dir) == 'ok')
        expect('... and nothing is downloaded', not npm_calls(workdir))


def check_models_card():
    with TemporaryDirectory() as persisted:
        os.environ['NAOTA_HOME_PERSIST'] = persisted
        import cli_autoinstall

        folder = Path(persisted, STATE_FOLDER)
        folder.mkdir()
        (folder / 'claude').write_text(f'installing {int(time.time())}\n')
        expect('the card reads the Claude install state', cli_autoinstall.state('claude') == 'installing')
        import claude_cli
        import deploy_info

        real_find, real_mode = claude_cli.find_claude_cli, deploy_info.deploy_mode
        try:
            claude_cli.find_claude_cli = lambda: None
            deploy_info.deploy_mode = lambda: 'docker'
            told = claude_cli.cau_thieu_cli('claude', 'Claude')
            expect(
                'while it downloads, a chat is told to wait, not to type a command',
                'npm' not in told and 'Claude Code' in told,
                told,
            )
            expect('scheduled work waits for that download', cli_autoinstall.claude_on_its_way())
            claude_cli.find_claude_cli = lambda: '/usr/bin/claude'
            expect('... but not when a Claude Code is there', not cli_autoinstall.claude_on_its_way())
            claude_cli.find_claude_cli = lambda: None
            long_ago = int(time.time()) - cli_autoinstall.HOLD_JOBS_S - 5
            (folder / 'claude').write_text(f'installing {long_ago}\n')
            expect('... and never for long', not cli_autoinstall.claude_on_its_way())
            (folder / 'claude').write_text(f'failed {int(time.time())}\n')
            expect('a failed download holds nothing back', not cli_autoinstall.claude_on_its_way())
            told = claude_cli.cau_thieu_cli('claude', 'Claude')
            expect('after a failure the command targets ~/.local', '--prefix ~/.local' in told, told)
            deploy_info.deploy_mode = lambda: 'native'
            told = claude_cli.cau_thieu_cli('claude', 'Claude')
            expect('a plain machine keeps its command', 'npm install -g @anthropic-ai' in told, told)
        finally:
            claude_cli.find_claude_cli, deploy_info.deploy_mode = real_find, real_mode
    source = (SERVER / 'provider_cards.py').read_text(encoding='utf-8')
    expect(
        "the Claude card carries tu_cai and a ~/.local command on Docker",
        "item['tu_cai'] = cli_autoinstall.state('claude')" in source
        and "'npm install -g --prefix ~/.local @anthropic-ai/claude-code'" in source,
    )
    console = (ROOT / 'dashboard' / 'console.js').read_text(encoding='utf-8')
    expect(
        'the card shows "installing" on Docker instead of a command',
        "p.docker && p.tu_cai === 'installing'" in console and 'models.cliw_docker_failed' in console,
    )


posix_ready = os.name != 'nt' and all(map(shutil.which, ('sh', 'bash')))
if posix_ready:
    for scenario in (check_first_boot_and_pin, check_offline_first_boot, check_skips):
        scenario()
else:
    print('ok   (entrypoint part skipped: POSIX script, the image is Linux)')
check_models_card()

if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
