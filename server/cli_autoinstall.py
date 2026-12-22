"""Report on the CLI installs that the Docker image starts by itself at boot.

`docker/entrypoint.sh` installs Claude Code (`claude`), Antigravity CLI (`agy`) and Grok Build
(`grok`) in the background when they are missing. None of the three may be redistributed inside a
public image. For each one it leaves a single line in `<NAOTA_HOME_PERSIST>/.cli-auto-install/<bin>`:
a word and a Unix time, and for Claude Code also when this install began and why it is stuck.

  installing  under way (Claude Code refreshes the time every 30 s while it is)
  ok          there, and for Claude Code: `claude --version` answered with the wanted version
  kept        Claude Code only: the new version could not be installed, the previous one still runs
  failed      not there; Claude Code is tried again every hour
  off         Claude Code only: NAOTA_AUTO_INSTALL_CLAUDE=0

Naota never writes there; it only reads the line so the Models page can tell a Hostinger owner
"Naota is installing this" rather than hand them a shell command they have nowhere to type.

On a machine without Docker the folder does not exist, every lookup returns "" and the
normal install scripts (install.sh / install.ps1) keep working as before."""

import os
import time
import pathlib

# If the container died halfway through a download, the file stays on `installing` with no
# final word. After this many seconds that is treated as a failure so the card shows the
# manual command again.
STUCK_AFTER_S = 900

# How long the scheduler holds its rounds for a first Claude Code download (see claude_on_its_way).
HOLD_JOBS_S = 300
# How long one Claude turn waits for it (claude_install_wait). NAOTA_CLAUDE_INSTALL_WAIT_S changes it.
WAIT_FOR_CLAUDE_S = 1200

_DONE_STATES = ('ok', 'failed', 'kept', 'off')


def state_dir() -> pathlib.Path:
    # Set by the entrypoint when the volume refuses writes and the notes live in the container.
    moved = os.getenv('NAOTA_CLI_STATE_DIR')
    if moved:
        return pathlib.Path(moved)
    persist_root = os.getenv('NAOTA_HOME_PERSIST') or '/data/home'
    return pathlib.Path(persist_root) / '.cli-auto-install'


def _number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return 0.0


def _status_fields(binary: str) -> list[str]:
    try:
        return (state_dir() / binary).read_text(encoding='utf-8').split()
    except (OSError, ValueError):
        return []


def _status_line(binary: str) -> tuple[str, float]:
    """Split the state file into (word, last time written). Missing pieces come back as '' and 0."""
    fields = _status_fields(binary)
    return fields[0] if fields else '', _number(fields[1]) if len(fields) > 1 else 0.0


def state(cli_name: str) -> str:
    """One of the words above, or '' when the container never tried (not Docker, or switched off)."""
    word, written_at = _status_line(cli_name)
    if word == 'installing':
        too_old = written_at and (time.time() - written_at) > STUCK_AFTER_S
        return 'failed' if too_old else 'installing'
    if word in _DONE_STATES:
        return word
    return ''


def reason(cli_name: str) -> str:
    """'nowrite' when the /data volume refuses writes, else ''."""
    fields = _status_fields(cli_name)
    return 'nowrite' if fields[3:4] == ['nowrite'] else ''


def claude_there() -> bool:
    import claude_cli  # late: claude_cli reads this module too

    return bool(claude_cli.find_claude_cli())


def claude_missing_yet() -> bool:
    """True while there is no Claude Code but the container is installing it."""
    return state('claude') == 'installing' and not claude_there()


def claude_on_its_way() -> bool:
    """True while the container is still downloading its first Claude Code (no binary yet).

    The first start of an image without Claude Code has a short gap before the download ends. The
    scheduler skips its rounds meanwhile, so a due reminder or loop runs a little late instead of
    failing with "Claude Code is not installed". Bounded by HOLD_JOBS_S, counted from the start of
    the install: a slow download never stops the work of someone whose brain is not Claude. Work
    that does need Claude after that waits inside its own turn (claude_install_wait)."""
    fields = _status_fields('claude')
    if state('claude') != 'installing' or len(fields) < 2:
        return False
    began = _number(fields[2]) if len(fields) > 2 else _number(fields[1])
    return time.time() - began <= HOLD_JOBS_S and not claude_there()


def claude_wait_s() -> float:
    raw = os.getenv('NAOTA_CLAUDE_INSTALL_WAIT_S', '').strip()
    return _number(raw) if raw.replace('.', '', 1).isdigit() else float(WAIT_FOR_CLAUDE_S)


def extra_time_s() -> float:
    """Added to a job's own time limit, so waiting for the install does not use it up."""
    return claude_wait_s() if claude_missing_yet() else 0.0


def waiting_text() -> str:
    """Shown at once to whoever sends something while Claude Code is being installed."""
    import localefmt

    return localefmt.chu(
        'Claude Code đang được cài trên máy chủ, thường mất vài phút. Cài xong Naota trả lời tiếp ngay.',
        'Claude Code is being installed on the server, usually a few minutes. Naota answers as soon as it is ready.',
    )


# Both sentences of not_yet_text start with one of these; reminders and Kanban look for them.
_NOT_YET = ('Claude Code vẫn chưa cài xong trên máy chủ', 'Claude Code is still not ready on the server')


def not_yet_text() -> str:
    """Why a turn that waited for the install ends without an answer."""
    import localefmt

    return localefmt.chu(
        _NOT_YET[0] + '. Naota vẫn đang thử tải tiếp. Bạn thử lại sau ít phút, hoặc chọn bộ não khác ở trang Chọn Models.',
        _NOT_YET[1] + '. Naota keeps trying to download it. Try again in a few minutes, or pick another brain on the Models page.',
    )


def is_not_yet_text(text) -> bool:
    return any(mark in str(text or '') for mark in _NOT_YET)


def log_path() -> str:
    """Where the install scripts write their output, handy after a failed install."""
    return str(state_dir() / 'install.log')
