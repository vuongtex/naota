"""Start with Windows: one value under the HKCU Run key that launches Naota at sign-in.

The value runs start-naota.vbs through wscript, which stops an older copy and then runs Naota
hidden. It lives under the current user, so no admin rights are involved. The registry is the
only record of the switch; settings.json keeps no copy that could drift from it.

"The value is there" is not the same as "Naota will start". GET /autostart therefore also
checks the three silent ways the entry can be present and still start nothing, and words the
one to fix first:

- Task Manager's Startup tab (or a "faster boot" cleaner) switched it off. That leaves the Run
  value alone and writes a 12-byte flag under StartupApproved, which Explorer obeys at sign-in.
  Nothing is logged and the dashboard would happily say "on".
- The install folder moved, so the command points at a path that no longer exists.
- start-naota.vbs or the virtualenv python is gone: wscript says nothing about a missing .vbs and
  cmd only writes to naota.log, which nobody reads. Checking the files is far cheaper.

main.py reads `project_root` through AutostartDeps and keeps its old helper names as aliases.
"""

import asyncio
import contextlib
import os
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Form

import localefmt
import windows_watchdog


@dataclass
class AutostartDeps:
    """`project_root` is the install folder (main.PROJECT_ROOT); start-naota.vbs sits in it."""

    project_root: Path


class _Wiring:
    deps: AutostartDeps = None


_wiring = _Wiring()
router = APIRouter()

_AUTOSTART_NAME = "Naota"
_RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
_APPROVAL_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'
# What a StartupApproved flag that means "enabled" looks like. Only bit 0 of the first byte is
# read back (3 is off; both 2 and 6 are on), the other eleven bytes are a timestamp.
_APPROVAL_ON = bytes([2] + [0] * 11)
_TRUTHY = ('1', 'true', 'on', 'yes')

# Pieces that must exist on disk for the sign-in launch to do anything: (label, path parts).
_LAUNCH_CHAIN = (('start-naota.vbs', ('start-naota.vbs',)),
                 (r'.venv\Scripts\python.exe', ('.venv', 'Scripts', 'python.exe')))

# Plain reasons the entry will not start Naota, as (Vietnamese, English). Checked in this order:
# while Windows blocks the entry, fixing a stale path or the files would change nothing.
_WHY_NOT = {
    'blocked': (
        'Windows đang chặn mục khởi động này (ai đó tắt nó trong Task Manager, '
        'thẻ Startup, hoặc một phần mềm dọn máy đã tắt hộ). Bấm bật lại để gỡ chặn.',
        "Windows is blocking this startup entry (someone disabled it in Task "
        "Manager's Startup tab, or a cleanup tool turned it off). Turn it on again "
        'to unblock it.'),
    'stale': (
        'Thư mục cài đặt đã đổi chỗ nên lệnh khởi động đang trỏ vào đường dẫn cũ. '
        'Bấm bật lại để cập nhật.',
        'The install folder has moved, so the startup command points to the old '
        'path. Turn it on again to update it.'),
    'missing': (
        'Thiếu {ds} trong thư mục cài đặt nên lúc đăng nhập sẽ không có gì chạy. '
        'Chạy lại setup.bat để dựng lại phần thiếu.',
        '{ds} is missing from the install folder, so nothing will run at sign-in. '
        'Run setup.bat again to restore the missing parts.'),
}

_WATCHDOG_NEWS = {'installed': '[watchdog] registered: Naota restarts itself if it dies or hangs',
                  'repaired': '[watchdog] task pointed at an old runner, registered again'}


def legacy_command() -> str:
    """The command older versions wrote: start in the background, open no browser.

    It still works, so finding it is not reported as a stale path. Switching autostart on again
    rewrites it in the /open form."""
    launcher = _wiring.deps.project_root / 'start-naota.vbs'
    return f'wscript.exe //nologo "{launcher}"'


def launch_command() -> str:
    """The command Windows runs at sign-in: the hidden launcher, plus /open so the dashboard opens
    in the browser once the server answers."""
    return legacy_command() + ' /open'


def switched_off_in_windows(flag) -> bool:
    """True when a StartupApproved flag says the entry was disabled (Task Manager, a cleaner).

    No flag, an empty one or one that is not bytes all mean nobody disabled it."""
    with contextlib.suppress(TypeError, IndexError):
        return bool(flag) and (flag[0] & 1) == 1
    return False


def missing_parts(root=None) -> list:
    """Labels of the launch pieces absent from `root` (the install folder by default)."""
    base = Path(root) if root else _wiring.deps.project_root
    return [label for label, parts in _LAUNCH_CHAIN if not base.joinpath(*parts).is_file()]


def failure_reason(status: dict) -> str:
    """One plain sentence on why the entry will not start Naota, or "" when it will (or is off).

    The server writes it rather than the dashboard: Overview and Settings both show this status,
    and wording kept in two places soon says two different things."""
    if not status.get('enabled'):
        return ''
    for problem in ('blocked', 'stale'):
        if status.get(problem):
            return localefmt.chu(*_WHY_NOT[problem])
    if not status.get('missing'):
        return ''
    return localefmt.chu(*_WHY_NOT['missing'], ds=', '.join(status['missing']))


_ABSENT = object()


def _value_in(winreg, key, missing=None):
    """Naota's value inside an open registry key, or `missing` when it has none."""
    with contextlib.suppress(FileNotFoundError):
        return winreg.QueryValueEx(key, _AUTOSTART_NAME)[0]
    return missing


def _naota_value(winreg, key_path: str, missing=None):
    """Naota's value under an HKCU key, or `missing` when the key or the value does not exist."""
    with contextlib.suppress(FileNotFoundError):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            return _value_in(winreg, key, missing)
    return missing


def autostart_status() -> dict:
    """Whether the entry exists and, when it does, whether anything stops it from running."""
    if os.name != 'nt':
        return {'supported': False, 'enabled': False}
    wanted = launch_command()
    install = _wiring.deps.project_root
    status = {"supported": True, "enabled": False, "expected": wanted,
              "log": str(install / 'server' / 'naota.log')}
    try:
        import winreg

        command = _naota_value(winreg, _RUN_KEY, _ABSENT)
        if command is not _ABSENT:
            present = bool(command)
            status.update(enabled=present, command=command)
            # Either command is current; anything else is stale (the install moved).
            current_forms = (wanted, legacy_command())
            status['stale'] = present and command.strip() not in current_forms
            status['opens_browser'] = present and command.strip() == wanted
        if status['enabled']:
            # No flag at all means nobody ever switched the entry off.
            status['blocked'] = switched_off_in_windows(_naota_value(winreg, _APPROVAL_KEY))
            status['missing'] = missing_parts()
    except Exception as exc:  # e.g. access denied: the card shows the text as is
        status['error'] = str(exc)
    status['ly_do'] = failure_reason(status)
    status['healthy'] = bool(status['enabled']) and not status['ly_do']
    return status


def _lift_windows_block(winreg) -> None:
    """Turn a Task Manager "disabled" flag of this entry back to enabled.

    Rewriting the Run value leaves that flag in place, so without this the switch would say on and
    the next sign-in would still start nothing. A missing flag already means enabled, so none is
    ever created."""
    access = winreg.KEY_READ | winreg.KEY_SET_VALUE
    with contextlib.suppress(FileNotFoundError):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVAL_KEY, 0, access) as key:
            flag = _value_in(winreg, key)
            if switched_off_in_windows(flag):
                winreg.SetValueEx(key, _AUTOSTART_NAME, 0, winreg.REG_BINARY, _APPROVAL_ON)


def _write_entry(winreg) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as run_key:
        winreg.SetValueEx(run_key, _AUTOSTART_NAME, 0, winreg.REG_SZ, launch_command())
    _lift_windows_block(winreg)


def _remove_entry(winreg) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as run_key:
        with contextlib.suppress(FileNotFoundError):
            winreg.DeleteValue(run_key, _AUTOSTART_NAME)


def set_autostart(enabled: bool) -> dict:
    """Write or remove the Run value, then report the fresh status."""
    if os.name != 'nt':
        refusal = localefmt.chu('Chỉ hỗ trợ trên Windows', 'Only supported on Windows')
        return {'ok': False, 'error': refusal}
    try:
        import winreg

        (_write_entry if enabled else _remove_entry)(winreg)
        # The watchdog task (naota-watchdog.ps1) follows the switch: on, it keeps Naota alive;
        # off, it must not bring Naota back.
        follower = threading.Thread(target=windows_watchdog.sync, args=(enabled,), daemon=True,
                                    name='naota-watchdog')
        follower.start()
        return {'ok': True, 'enabled': enabled, **autostart_status()}
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}


async def _watchdog_after_a_minute():
    await asyncio.sleep(60)
    try:
        if autostart_status().get('enabled'):
            outcome = await asyncio.to_thread(windows_watchdog.sync, True)
            if outcome in _WATCHDOG_NEWS:
                print(_WATCHDOG_NEWS[outcome], file=sys.stderr)
    except Exception as exc:  # noqa: BLE001 - the watchdog is an extra, never worth a crash
        print(f'[watchdog] catch-up: {type(exc).__name__}: {exc}', file=sys.stderr)


async def _windows_watchdog_catch_up():
    """Give the watchdog to Windows installs older than it, once autostart is on.

    An owner who removed the task by hand keeps it removed (windows_watchdog decides). The work
    waits a minute so the server start itself is never slower."""
    if os.name == 'nt':
        asyncio.get_running_loop().create_task(_watchdog_after_a_minute())


@router.get('/autostart')
async def autostart_get():
    return autostart_status()


@router.post('/autostart')
async def autostart_post(enabled: str = Form(...)):
    return set_autostart(str(enabled).strip().lower() in _TRUTHY)


def register(app, deps: AutostartDeps) -> None:
    """Remember the deps, add the start-up catch-up hook, mount the two routes."""
    _wiring.deps = deps
    app.on_event('startup')(_windows_watchdog_catch_up)
    app.include_router(router)
