"""Keeps the Codex CLI behind Naota current, so newly released ChatGPT-plan models reach the Models
page.

Naota gets the ChatGPT model list from Codex itself: `codex_models.list_models` asks
`codex app-server`. A stale Codex leaves out the newest models or answers with nothing, and the card
would then tell the owner to run `npm i -g @openai/codex@latest`, which most owners are unable to
do. Like Claude Code, Codex does not update itself while Naota runs it in the background.

So Codex is handled the way `claude_update` handles Claude: an Update button on the card, an
auto-update switch, and a look at the npm registry each time the Models page is opened.

How the update is done depends on where the current Codex was installed:
- through Homebrew: `brew upgrade codex`;
- anything else: `npm install -g @openai/codex@latest`. When the global npm folder cannot be written
  (Node set up by root on Linux or macOS, or the Docker image, where Naota runs as user `naota`),
  the same package goes into `~/.local` instead. `claude_cli.find_codex_cli` looks at
  `~/.local/bin/codex` too and picks the newest copy, so the old one is never touched. Under Docker
  `~/.local` lives on the data volume, so the update survives an image upgrade.

The card switch disables the automatic part; NAOTA_CODEX_AUTO_UPDATE=0 disables it permanently."""

import contextlib, json, os, shutil, subprocess, threading, time  # noqa: E401
from collections.abc import Mapping
from pathlib import Path

import claude_cli, claude_update  # noqa: E401
import config as cfgmod
import deploy_info, localefmt, npm_latest, winproc  # noqa: E401

PACKAGE = '@openai/codex'
PERIOD_S = 24 * 60 * 60
TIMEOUT_S = 5 * 60  # keep in step with the "5 minutes" timeout message in _run
# Name of the ChatGPT card's switch inside settings['model'].
SETTING_KEY = 'codex_auto_update'

_ENV_SWITCH = 'NAOTA_CODEX_AUTO_UPDATE'
_OFF_VALUES = frozenset(('0', 'false', 'no', 'off'))
_STATE_FILE = 'codex-update.json'
_LATEST_SPEC = f'{PACKAGE}@latest'
# Held while installing, so the daily loop, the page-open check and the button never overlap.
_busy = threading.Lock()

_NO_PERMISSION = ('eacces', 'eperm', 'permission denied', 'access is denied')
_FILES_LOCKED = ('ebusy', 'resource busy or locked', 'being used by another process')
_HOMEBREW_DIRS = ('/cellar/', '/homebrew/', '/linuxbrew/')
_NPM_QUIET = {
    'NPM_CONFIG_UPDATE_NOTIFIER': 'false',
    'NPM_CONFIG_FUND': 'false',
    'NPM_CONFIG_AUDIT': 'false',
}


# ---- the on/off switch


def env_off() -> bool:
    """Whether the environment variable forces auto-update off, whatever the card switch says."""
    return (os.environ.get(_ENV_SWITCH) or '').strip().lower() in _OFF_VALUES


def setting_on(cfg: Mapping | None = None) -> bool:
    """The saved card switch. Missing or unreadable settings mean on."""
    switch = True
    with contextlib.suppress(Exception):
        settings = cfg if cfg is not None else cfgmod.read_settings()
        switch = ((settings or {}).get('model') or {}).get(SETTING_KEY, True)
    return switch is not False


def enabled(cfg: Mapping | None = None) -> bool:
    # The environment wins: when it says off, the saved switch is not even read.
    return False if env_off() else setting_on(cfg)


# ---- state kept between runs


def _state_path() -> Path:
    return Path(cfgmod.STATE_DIR, _STATE_FILE)


def read_state() -> dict:
    state = {}
    with contextlib.suppress(Exception):
        state = json.loads(_state_path().read_text(encoding='utf-8')) or {}
    return state


def _save_state(state: dict) -> None:
    # Best effort: if the state folder is not writable, the next check simply happens sooner.
    with contextlib.suppress(Exception):
        path = _state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(state, ensure_ascii=False, indent=2)
        path.write_text(text, encoding='utf-8', newline='\n')


def due(now: float | None = None) -> bool:
    """Whether a whole day has gone by since the last attempt or the last check that found nothing.

    Failed attempts restart the clock as well, so a machine that cannot install is not hammered
    every hour."""
    moment = now if now is not None else time.time()
    state = read_state()
    newest = max(float(state.get('ts') or 0), float(state.get('checked_ts') or 0))
    return moment - newest >= PERIOD_S


def mark_checked(now: float | None = None) -> None:
    """Note that npm offered nothing newer, so the next daily look waits a whole day."""
    state = read_state()
    state['checked_ts'] = now if now is not None else time.time()
    _save_state(state)


# ---- versions and commands


def installed_version(cli: str | None = None) -> str:
    """Dotted version of the Codex Naota would launch; '' when there is none or it is unreadable."""
    path = cli or claude_cli.find_codex_cli()
    numbers = claude_cli._codex_version(path) if path else None
    return '.'.join(str(n) for n in numbers) if numbers else ''


def latest(fresh: bool = False) -> str:
    """Newest Codex version on the npm registry."""
    return npm_latest.latest(PACKAGE, fresh)


def _from_homebrew(cli: str) -> bool:
    where = str(cli).lower()
    # If the path cannot be resolved, judge it as given.
    with contextlib.suppress(Exception):
        where = os.path.realpath(cli).replace('\\', '/').lower()
    return any(folder in where for folder in _HOMEBREW_DIRS)


def manual_command(cli: str | None = None) -> str:
    """What the owner can type by hand when the automatic update cannot run."""
    path = cli or claude_cli.find_codex_cli()
    use_brew = bool(path) and _from_homebrew(path)
    return 'brew upgrade codex' if use_brew else f'npm install -g {_LATEST_SPEC}'


def _npm_command() -> list[str] | None:
    """The argv prefix that launches npm, or None when npm is missing.

    On Windows node runs npm-cli.js directly, so there is no cmd.exe in the middle. Programs are
    located with `claude_cli.tim_binary`, which also looks in Node's usual folders, because a Naota
    launched by the setup wizard before Node was installed still has a PATH without it."""
    npm_bin = claude_cli.tim_binary('npm')
    node = claude_cli.tim_binary('node') if npm_bin and os.name == 'nt' else ''
    if node:
        script = Path(node).parent / 'node_modules' / 'npm' / 'bin' / 'npm-cli.js'
        if script.is_file():
            return [node, str(script)]
    return [npm_bin] if npm_bin else None


def user_prefix() -> Path:
    """npm prefix used when the global folder is read-only; the binaries end up in ~/.local/bin."""
    return Path.home() / '.local'


def _run(cmd: list[str]) -> tuple[int, str]:
    """Run one install command; returns (exit code, stdout and stderr together). Never raises."""
    quiet_env = {**_NPM_QUIET, **os.environ}
    try:
        proc = subprocess.run(
            cmd,
            env=quiet_env,
            stdin=subprocess.DEVNULL,
            timeout=TIMEOUT_S,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            **winproc.kwargs_no_window(),
        )
    except subprocess.TimeoutExpired:
        return -1, localefmt.chu('quá 5 phút chưa xong', 'not done after 5 minutes')
    except Exception as exc:  # noqa: BLE001
        return -1, f'{type(exc).__name__}: {exc}'
    output = f'{proc.stdout or ""}\n{proc.stderr or ""}'
    return proc.returncode, output.strip()


def _says(output: str, markers: tuple) -> bool:
    text = (output or '').lower()
    return any(m in text for m in markers)


def _is_failure_line(line: str) -> bool:
    low = line.lower()
    if 'complete log' in low:
        return False
    return 'error' in low or 'err!' in low


def _first_error_lines(output: str) -> str:
    """The npm or brew lines naming what went wrong, never the 'complete log' path line."""
    rows = [row.strip() for row in (output or '').splitlines()]
    rows = [row for row in rows if row]
    picked = [row for row in rows if _is_failure_line(row)][:2] or rows[-1:]
    summary = ' '.join(picked) or localefmt.chu('không rõ lỗi', 'unknown error')
    return summary[:300]


def _version_after(tries: int = 2) -> str:
    """The version that runs now; asked twice, since the first start after an install can be slow."""
    for _ in range(tries):
        version = installed_version(claude_cli.find_codex_cli())
        if version:
            return version
    return ''


def _put_back(cli: str | None, version: str) -> str:
    """Install `version` again after an update left a Codex that does not start. '' when that failed too."""
    if cli and _from_homebrew(cli):
        return ''  # Homebrew keeps no older version to go back to
    plan, blocked = _install_plan(None, f'{PACKAGE}@{version}')
    code, _output = _run_plan(plan, blocked)
    return _version_after() if code == 0 else ''


def _install_plan(cli: str | None, spec: str = _LATEST_SPEC) -> tuple:
    """(commands to try, in order; reason text when no command can run)."""
    brew_bin = shutil.which('brew') if cli and _from_homebrew(cli) else None
    if brew_bin:
        return [[brew_bin, 'upgrade', 'codex']], ''
    launcher = _npm_command()
    if not launcher:
        no_npm = localefmt.chu(
            'Máy chưa có npm (Node.js) nên Naota không tự cập nhật Codex được.',
            'This machine has no npm (Node.js), so Naota cannot update Codex by itself.',
        )
        return [], no_npm
    into_home = [*launcher, 'install', '-g', '--prefix', str(user_prefix()), spec]
    if deploy_info.deploy_mode() == 'docker':
        # The image's npm folder belongs to root; ~/.local is Naota's own and on the data volume.
        return [into_home], ''
    commands = [[*launcher, 'install', '-g', spec]]
    if os.name != 'nt':
        # Used only when the global install is refused for lack of permission.
        commands.append(into_home)
    return commands, ''


def _run_plan(plan: list, reason: str) -> tuple:
    """Run the first command of `plan`; the second one only follows a permission refusal."""
    if not plan:
        return -1, reason
    first, *fallback = plan
    code, output = _run(first)
    if code != 0 and fallback and _says(output, _NO_PERMISSION):
        code, output = _run(fallback[0])
    return code, output


# ---- the update


def _in_use_message() -> str:
    return localefmt.chu(
        'Codex đang chạy (một lượt chat hoặc cuộc gọi) nên chưa thay được. Naota sẽ thử '
        'lại sau, hoặc bấm Cập nhật khi Codex rảnh.',
        'Codex is running right now (a chat turn or a call), so it cannot be replaced yet. '
        'Naota tries again later, or press Update once Codex is idle.',
    )


def _broken_message(old: str, back: str) -> str:
    if back:
        return localefmt.chu(
            f'Bản Codex mới không chạy được, Naota đã cài lại bản {back}.',
            f'The new Codex does not start, so Naota installed version {back} again.',
        )
    return localefmt.chu(
        f'Bản Codex mới không chạy được và chưa cài lại được bản {old}.',
        f'The new Codex does not start, and version {old} could not be installed again.',
    )


def update(reason: str = 'manual', target: str = '') -> dict:
    """Install the newest Codex right away and report the outcome. Never raises.

    A failure fills in `error` and `manual`, the command the owner can type themselves. `changed`
    is set only when the running version actually moved, the cue for callers to reload the model
    list. `target` is the npm version this attempt aimed for; it is saved so the page-open check
    does not retry that same version over and over."""
    began = time.time()
    with _busy:
        old_cli = claude_cli.find_codex_cli()
        old_version = installed_version(old_cli)
        plan, blocked = _install_plan(old_cli)
        code, output = _run_plan(plan, blocked)
        # Drop the cached registry answer so the card reflects the new state at once.
        npm_latest.forget(PACKAGE)
        new_version = _version_after()
        broken = bool(old_version) and not new_version
        if broken:
            new_version = _put_back(old_cli, old_version)
        new_cli = claude_cli.find_codex_cli()

    moved = bool(new_version) and new_version != old_version
    outcome = {
        'ok': code == 0 and not broken,
        'from': old_version,
        'to': new_version,
        'changed': moved,
        'ts': began,
        'reason': reason,
        'for_latest': target,
        'path': new_cli or '',
    }
    if broken:
        outcome['error'] = _broken_message(old_version, new_version)
        outcome['manual'] = f'npm install -g {PACKAGE}@{old_version}'
    elif code != 0:
        outcome['error'] = blocked or _first_error_lines(output)
        outcome['manual'] = manual_command(old_cli)
        if _says(output, _FILES_LOCKED):
            # A running Codex holds its files. That passes, so the page-open check may try this
            # version again later.
            outcome['error'] = _in_use_message()
            outcome['for_latest'] = ''
    elif target and not moved and claude_update.older_than(new_version, target):
        # npm succeeded, but an older copy elsewhere on this machine still wins the lookup.
        outcome['ok'] = False
        outcome['error'] = localefmt.chu(
            f'Đã cài Codex mới nhưng Naota vẫn thấy bản {new_version} ở {new_cli}.',
            f'The new Codex was installed, but Naota still finds version {new_version} at {new_cli}.',
        )
        outcome['manual'] = manual_command(old_cli)
    _save_state(outcome)
    return outcome
