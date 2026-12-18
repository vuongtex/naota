"""Scope: release must refresh Codex even when the Docker install layer was cached."""

from _paths import ROOT
import os
from pathlib import Path
import shutil, subprocess

docker = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
workflow = (ROOT / '.github/workflows/docker-publish.yml').read_text(encoding='utf-8')
assert 'ARG CODEX_CLI_VERSION=' in docker
assert '@openai/codex@${CODEX_CLI_VERSION}' in docker
assert 'npm view @openai/codex@latest version' in workflow
assert 'CODEX_CLI_VERSION=${{ env.CODEX_CLI_VERSION }}' in workflow

# Execute the actual installer function with an already installed codex. The
# old early return would skip npm entirely in this scenario.
bash_val = shutil.which('bash')
if not bash_val and os.name == 'nt':
    candidate_val = Path('C:/Program Files/Git/bin/bash.exe')
    if candidate_val.exists():
        bash_val = str(candidate_val)
assert bash_val, 'bash required for installer regression'
origin = (ROOT / 'install.sh').read_text(encoding='utf-8')
function_val = origin[origin.index('cai_them_cli() {') :]
function_val = function_val[: function_val.index('\n}') + 2]
program_text = (
    """
set -e
log() { :; }
ok() { :; }
warn() { :; }
codex() { echo old-cli; }
npm() { echo "NPM:$*" >&2; }
SUDO=""
"""
    + function_val
    + '\ncai_them_cli @openai/codex@latest codex "Codex CLI"\n'
)
# npm's output is redirected by the installer; record calls in a shell
# variable through a file descriptor that isn't redirected.
program_text = program_text.replace('echo "NPM:$*" >&2', 'echo "NPM:$*" >&3')
outcome = subprocess.run(
    [bash_val, '-c', 'exec 3>&1\n' + program_text], capture_output=True, text=True, timeout=15
)
assert outcome.returncode == 0, outcome.stderr
assert 'NPM:install -g @openai/codex@latest' in outcome.stdout, outcome.stdout
for filename in ('install.sh', 'update.sh'):
    outcome = subprocess.run([bash_val, '-n', str(ROOT / filename)], capture_output=True, text=True)
    assert outcome.returncode == 0, outcome.stderr
print('ok: release cache key, installed CLI upgrade, shell syntax')
