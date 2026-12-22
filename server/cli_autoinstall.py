"""Report on the CLI installs that the Docker image starts by itself at boot.

`docker/entrypoint.sh` installs Claude Code (`claude`), Antigravity CLI (`agy`) and Grok Build
(`grok`) in the background when they are missing. None of the three may be redistributed inside a
public image. For each one it leaves a single line in `<NAOTA_HOME_PERSIST>/.cli-auto-install/<bin>`:
a word and a Unix time, and for Claude Code also when this install began, why the last attempt
failed (network, refused, cert, nospace, nowrite, other) and which hosts it could not
use (for nospace: the MB needed and the MB free).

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


def _field(cli_name: str, index: int) -> str:
    value = (_status_fields(cli_name)[index : index + 1] or [''])[0]
    return '' if value == '-' else value


def reason(cli_name: str) -> str:
    """Why the last attempt failed, one of the words above; '' when none did."""
    return _field(cli_name, 3)


def blocked_hosts(cli_name: str) -> str:
    """The hosts the container could not download from, ready to show: "a, b"."""
    return _field(cli_name, 4).replace(',', ', ')


def space(cli_name: str) -> tuple[int, int]:
    """(MB needed, MB free) when the reason is 'nospace', else (0, 0)."""
    if reason(cli_name) != 'nospace':
        return 0, 0
    need, _, free = _field(cli_name, 4).partition(',')
    return int(_number(need)), int(_number(free))


def claude_there() -> bool:
    import claude_cli  # late: claude_cli reads this module too

    return bool(claude_cli.find_claude_cli())


def claude_missing_yet() -> bool:
    """True while there is no Claude Code but the container is installing it."""
    return state('claude') == 'installing' and not claude_there()


def claude_pending() -> bool:
    """True when there is no Claude Code and the container goes on trying to get it: during the
    install, and between the hourly attempts after a failed one. "Not there yet", never "not there"."""
    return state('claude') in ('installing', 'failed') and not claude_there()


def claude_wait_s() -> float:
    raw = os.getenv('NAOTA_CLAUDE_INSTALL_WAIT_S', '').strip()
    return _number(raw) if raw.replace('.', '', 1).isdigit() else float(WAIT_FOR_CLAUDE_S)


# Reminders, Kanban jobs and loops that need Claude Code step aside and come back after these many
# minutes, the last one repeated. Capped low: the work should start soon after Claude arrives, and an
# attempt without Claude costs nothing.
_COME_BACK_MIN = (2, 5, 10, 15)


def come_back_s(times_put_off: int) -> float:
    return 60.0 * _COME_BACK_MIN[min(max(0, int(times_put_off)), len(_COME_BACK_MIN) - 1)]


# Set by main: sends one sentence to the owner.
tell_owner = None
# What the owner has been told since this server started: that work waits, and each reason why the
# install gave up.
_told: set[str] = set()


def put_off(times_put_off: int) -> float:
    """A job stepped aside because Claude Code is not there yet: the seconds until its next try. The
    owner hears that work is waiting once for all jobs together, not once per job and try, and once
    more when the install gives up, because only then is there a reason and something to do."""
    stuck = 'stuck: ' + reason('claude') if state('claude') == 'failed' else ''
    news = stuck or 'waiting'
    if news not in _told:
        _told.update((news, 'waiting'))
        try:
            if tell_owner is not None:
                tell_owner(stuck_text() if stuck else put_off_text())
        except Exception as exc:  # noqa: BLE001 - a notice must never cost the job
            print(f'[claude install] owner notice failed: {type(exc).__name__}: {exc}')
    return come_back_s(times_put_off)


def blocked_text() -> str:
    """What stands in the way and what the owner can do, or '' while nothing failed."""
    import localefmt

    why, hosts = reason('claude'), blocked_hosts('claude') or 'registry.npmjs.org'
    if not why:
        return ''
    if why == 'nospace':
        need, free = space('claude')
        return localefmt.chu(
            f'Ổ đĩa của máy chủ gần đầy: cần khoảng {need} MB trống, hiện còn {free} MB. Dọn bớt chỗ rồi khởi động lại Naota.',
            f'The disk of the server is nearly full: about {need} MB must be free, {free} MB is left. Free some space, then restart Naota.',
        )
    if why == 'nowrite':
        return localefmt.chu(
            'Naota không ghi được vào ổ /data. Kiểm tra quyền ghi của ổ đó rồi khởi động lại Naota.',
            'Naota cannot write to the /data volume. Check that it is writable, then restart Naota.',
        )
    causes = {
        'network': (f'Máy chủ không kết nối được tới {hosts}.', f'The server cannot reach {hosts}.'),
        'refused': (f'{hosts} từ chối máy chủ này.', f'{hosts} refused this server.'),
        'cert': (
            f'Máy chủ không tin chứng chỉ của {hosts}, thường do proxy của công ty chen vào.',
            f'The server does not trust the certificate of {hosts}, usually because of a company proxy.',
        ),
    }
    vi, en = causes.get(why, (f'Tải từ {hosts} không xong.', f'The download from {hosts} did not finish.'))
    return localefmt.chu(
        vi + ' Bạn có thể: mở mạng cho máy chủ tới địa chỉ đó; đặt NAOTA_NPM_REGISTRY hoặc HTTPS_PROXY'
        ' nếu có kho npm hay proxy riêng; đặt NAOTA_CLAUDE_BIN trỏ tới một tệp claude có sẵn;'
        ' hoặc dùng bộ não khác ở trang Chọn Models trong lúc chờ.',
        en + ' You can: let the server reach that address; set NAOTA_NPM_REGISTRY or HTTPS_PROXY if you'
        ' have an npm mirror or a proxy; set NAOTA_CLAUDE_BIN to a claude file you already have;'
        ' or use another brain on the Models page meanwhile.',
    )


def waiting_text() -> str:
    """Shown at once to whoever sends something while Claude Code is being installed."""
    import localefmt

    return localefmt.chu(
        'Claude Code đang được cài trên máy chủ, thường mất vài phút. Cài xong Naota trả lời tiếp ngay.',
        'Claude Code is being installed on the server, usually a few minutes. Naota answers as soon as it is ready.',
    )


# Both sentences of not_yet_text start with one of these; reminders, Kanban and loops look for them.
_NOT_YET = ('Claude Code vẫn chưa cài xong trên máy chủ', 'Claude Code is still not ready on the server')


def not_yet_text() -> str:
    """Why a turn ends without an answer: Claude Code is not there yet."""
    import localefmt

    blocked = blocked_text()
    return localefmt.chu(
        _NOT_YET[0] + '. ' + (blocked or 'Naota vẫn đang tải. Bạn thử lại sau ít phút, hoặc chọn bộ não khác ở trang Chọn Models.'),
        _NOT_YET[1] + '. ' + (blocked or 'Naota is still downloading it. Try again in a few minutes, or pick another brain on the Models page.'),
    )


def put_off_text() -> str:
    """The first notice about jobs that stepped aside, while the install is still going on."""
    import localefmt

    return localefmt.chu(
        'Vài việc hẹn giờ đang đợi Claude Code cài xong trên máy chủ. Cài xong thì chúng tự chạy, mỗi việc một lần, bạn không phải làm lại.',
        'Some scheduled work is waiting for Claude Code to be installed on the server. It runs by itself once that is done, each job once, with nothing to redo.',
    )


def stuck_text() -> str:
    """The second one: the install gave up for now, why, and what the owner can do."""
    import localefmt

    return ' '.join(
        part for part in (
            localefmt.chu('Máy chủ chưa cài được Claude Code.', 'The server could not install Claude Code.'),
            blocked_text(),
            localefmt.chu(
                'Naota vẫn tự thử lại. Việc hẹn giờ cần Claude được giữ lại, có Claude là tự chạy.',
                'Naota keeps trying. Scheduled work that needs Claude is kept and runs once Claude is there.',
            ),
        ) if part
    )


def is_not_yet_text(text) -> bool:
    return any(mark in str(text or '') for mark in _NOT_YET)


def log_path() -> str:
    """Where the install scripts write their output, handy after a failed install."""
    return str(state_dir() / 'install.log')
