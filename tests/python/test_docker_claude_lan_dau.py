"""Claude Code is installed by the Docker container on its first start, not shipped in the image.

Run: python tests/run.py docker_claude_lan_dau   (no network: a fake `npm` sits first on PATH)

Background: Claude Code is Anthropic's proprietary software ("All rights reserved", used under
Anthropic's Commercial Terms), and those terms give no right to redistribute it. The public GHCR
image used to carry it twice: `npm install -g @anthropic-ai/claude-code` in the Dockerfile, and the
copy that the claude-agent-sdk wheel bundles under `_bundled/`. Now the image carries neither and
docker/entrypoint.sh installs it from Anthropic's npm package into ~/.local (linked onto /data).

What this file pins down:
  1. The Dockerfile installs no Claude Code, deletes the SDK's bundled copy, still passes the
     pinned version through (NAOTA_CLAUDE_CLI_VERSION) and puts the installed one on PATH, ahead of
     anything in ~/.local/bin.
  2. The Models card reads the state back, and on Docker the manual command targets ~/.local.
The install itself runs against the real npm in test_docker_claude_npm.py, and against the real
image and Anthropic's real package in CI (ci.yml).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import contextlib
import os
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
expect(
    'the pinned Claude Code is on PATH, before ~/.local/bin',
    '/home/naota/.naota-claude/current/bin:/home/naota/.local/bin' in DOCKERFILE,
)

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


check_models_card()

if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
