"""Report on the CLI installs that the Docker image starts by itself at boot.

`docker/entrypoint.sh` installs Claude Code (`claude`), Antigravity CLI (`agy`) and Grok Build
(`grok`) in the background when a binary is missing (and Claude Code again when the image pins a
newer version). None of the three may be redistributed inside a public image. For each one it leaves a single line in
`<NAOTA_HOME_PERSIST>/.cli-auto-install/<bin>` made of a word and a Unix time:
`installing`, `ok` or `failed`. Naota never writes there; it only reads the line so the
Models page can tell a Hostinger owner "Naota is installing this" rather than hand them a
shell command they have nowhere to type.

On a machine without Docker the folder does not exist, every lookup returns "" and the
normal install scripts (install.sh / install.ps1) keep working as before."""

import os
import time
import pathlib

# If the container died halfway through a download, the file stays on `installing` with no
# final word. After this many seconds that is treated as a failure so the card shows the
# manual command again.
STUCK_AFTER_S = 900

# How long scheduled work waits for a first Claude Code download (see claude_on_its_way).
HOLD_JOBS_S = 300

_DONE_STATES = ('ok', 'failed')


def state_dir() -> pathlib.Path:
    persist_root = os.getenv('NAOTA_HOME_PERSIST') or '/data/home'
    return pathlib.Path(persist_root) / '.cli-auto-install'


def _status_line(binary: str) -> tuple[str, float]:
    """Split the state file into (word, start time). Missing pieces come back as '' and 0."""
    marker = state_dir() / binary
    try:
        fields = marker.read_text(encoding='utf-8').split()
    except (OSError, ValueError):
        fields = []
    word = fields[0] if fields else ''
    started_at = 0.0
    if len(fields) > 1:
        try:
            started_at = float(fields[1])
        except ValueError:
            started_at = 0.0
    return word, started_at


def state(cli_name: str) -> str:
    """Return installing, ok, failed, or '' when the container never tried (not Docker, or off)."""
    word, started_at = _status_line(cli_name)
    if word == 'installing':
        too_old = started_at and (time.time() - started_at) > STUCK_AFTER_S
        return 'failed' if too_old else 'installing'
    if word in _DONE_STATES:
        return word
    return ''


def claude_on_its_way() -> bool:
    """True while the container is still downloading its first Claude Code (no binary yet).

    The first start of an image without Claude Code has a short gap before the download ends. The
    scheduler skips its rounds meanwhile, so a due reminder or loop runs a little late instead of
    failing with "Claude Code is not installed". Bounded by HOLD_JOBS_S: a slow or stuck download
    never stops the work of someone whose brain is not Claude."""
    word, started_at = _status_line('claude')
    if word != 'installing' or not started_at or time.time() - started_at > HOLD_JOBS_S:
        return False
    import claude_cli  # late: claude_cli reads this module too

    return not claude_cli.find_claude_cli()


def log_path() -> str:
    """Where the install scripts write their output, handy after a failed install."""
    return str(state_dir() / 'install.log')
