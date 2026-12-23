"""Signing in to Zalo with a QR code from Naota's own UI.

The connector is "zalo", served by the naota-zalo CLI. The steps of one sign-in:
  1. POST /connect/zalo/start launches `npx -y --prefer-offline <package> login --json` with HOME
     pointing at a fresh session folder reserved for this one sign-in.
  2. The CLI prints {"event": "qr", "dataUrl": ...} and the dialog displays that image.
  3. The owner scans it with the Zalo app. When it succeeds the connection saves itself: its
     `config.home_dir` names the session folder, and `mcp_store.resolved` sets HOME/USERPROFILE
     to that folder whenever the MCP server is started.
The folder is also watched (`_watch_folder`), because the QR image and the account the CLI writes
there can replace JSON lines that sometimes never show up.

Checked on zalo-agent-cli 1.6.2 and still the case for naota-zalo 1.0.0: the active account is
global PER HOME folder (still named ~/.zalo-agent-cli so earlier sign-ins go on working). Each
connection therefore has its own home, and several Zalo accounts can run side by side.
"""

import base64
import contextlib
import functools
import importlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time

import child_env
import localefmt
import mcp_store
import winproc
from config import STATE_DIR

# Zalo QR codes do not last: after three minutes one is treated as expired.
_TIMEOUT = 180
# Seconds after its start at which a finished or abandoned sign-in is dropped.
_FORGET_AFTER_S = 900
# Seconds between two looks at the session folder for a QR image or a saved account.
_POLL_S = 1.0
# Once an account shows up in the folder, the CLI's own success line still gets this long to win.
_SAVED_GRACE_S = 3.0
# attempt_id -> {state, qr, label, target, conn_id, error, proc, home, ts}
_sessions = {}
# Held for every move to "done" or "error". The stdout reader, the folder watcher, the timeout and
# a cancel can all race to end one sign-in; without it a sign-in could end twice (two connections)
# or lose a folder that a connection had just been saved with.
_lock = threading.RLock()

_SUCCESS_EVENTS = frozenset(
    {'login', 'login_success', 'success', 'ready', 'logged_in', 'authenticated'}
)
# A QR flow that breaks reports {"event": "login_error", "message": ...}.
_ERROR_EVENTS = frozenset({'error', 'failed', 'login_error'})
# Must equal zalo_cli.CLI_PACKAGE and the pin in the catalog.
_CLI_PACKAGE = 'https://codeload.github.com/vuongtex/naota-zalo/tar.gz/refs/tags/v1.13.2'

_CLI_FOLDER = '.zalo-agent-cli'
_OPEN_STATES = ('starting', 'qr')
_CLOSED_STATES = ('done', 'error')
_PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
_PNG_LIMIT = 2_000_000
_INLINE_QR_KEYS = ('dataUrl', 'data_url', 'image')
_LABEL_KEYS = ('displayName', 'display_name', 'name', 'ownId', 'own_id')


def _locked(function):
    """Run `function` while holding `_lock`."""

    @functools.wraps(function)
    def guarded(*args, **kwargs):
        with _lock:
            return function(*args, **kwargs)

    return guarded


def _best_effort(module_name, attribute, *args):
    """Call `module_name.attribute(*args)`, ignoring any failure (also a missing module)."""
    with contextlib.suppress(Exception):
        getattr(importlib.import_module(module_name), attribute)(*args)


def _forget_stale():
    cutoff = time.time() - _FORGET_AFTER_S
    for attempt_id in [key for key, entry in _sessions.items() if entry['ts'] < cutoff]:
        cancel(attempt_id)
        _sessions.pop(attempt_id, None)


def _npx_argv():
    npx = shutil.which('npx') or ''
    command = [npx, '-y', '--prefer-offline', _CLI_PACKAGE, 'login', '--json']
    # A Windows .cmd or .bat shim only starts through cmd.exe.
    if npx.lower().endswith(('.cmd', '.bat')):
        command = ['cmd.exe', '/c', *command]
    return command if npx else None


def _cli_path(home, *parts) -> str:
    return os.path.join(str(home or ''), _CLI_FOLDER, *parts)


def _png_data_url(path) -> str:
    """The PNG at `path` as a data URL; '' while it is missing, over 2 MB, not a PNG, or still
    being written (no IEND near its end yet)."""
    content = b''
    with contextlib.suppress(OSError):
        if os.path.getsize(path) <= _PNG_LIMIT:
            with open(path, 'rb') as handle:
                content = handle.read()
    if content.startswith(_PNG_SIGNATURE) and b'IEND' in content[-12:]:
        return 'data:image/png;base64,' + base64.b64encode(content).decode('ascii')
    return ''


def _qr_from_event(obj, home):
    """The QR image of a CLI event: an inline data URL when it carries one, otherwise the PNG file
    it names, otherwise the CLI's regular qr.png in the session folder."""
    for key in _INLINE_QR_KEYS:
        value = obj.get(key)
        if isinstance(value, str) and value.startswith('data:image'):
            return value
    named = obj.get('file')
    if isinstance(named, str) and os.path.isfile(named):
        picture = _png_data_url(named)
        if picture:
            return picture
    return _png_data_url(_cli_path(home, 'qr.png'))


def _registry_entries(home):
    """A session folder's `accounts.json` as (entries, wrapped): its account dicts, and whether the
    file nests them under an "accounts" key. ([], False) when it is absent or unreadable."""
    try:
        with open(_cli_path(home, 'accounts.json'), encoding='utf-8') as handle:
            parsed = json.load(handle)
    except (OSError, ValueError):
        parsed = None  # missing or half written: no accounts
    wrapped = isinstance(parsed, dict)
    listed = parsed.get('accounts') if wrapped else parsed
    if not isinstance(listed, list):
        return [], wrapped
    return [entry for entry in listed if isinstance(entry, dict)], wrapped


def _own_id(entry) -> str:
    return str(entry.get('ownId') or '').strip()


def _registry(home) -> dict:
    """ownId -> display name, read from the CLI's `accounts.json` in one session folder; {} when
    that file is missing or only partly written."""
    names = {}
    for entry in _registry_entries(home)[0]:
        own_id = _own_id(entry)
        if own_id:
            names[own_id] = str(entry.get('name') or '').strip()
    return names


def account_ids(home) -> set:
    """Every Zalo account id (ownId) signed in under one session folder, gathered from the CLI's
    `accounts.json` and its `credentials/cred_<ownId>.json` files. Empty when neither exists."""
    registered = set(_registry(home))
    saved = set()
    with contextlib.suppress(OSError):
        saved = {
            name[5:-5]
            for name in os.listdir(_cli_path(home, 'credentials'))
            if len(name) > 10 and name.startswith('cred_') and name.endswith('.json')
        }
    return registered | saved


def conn_home(c) -> str:
    """The session folder (HOME) a saved Zalo connection runs naota-zalo in, or ''."""
    details = c or {}
    from_env = (details.get('env') or {}).get('HOME')
    from_config = (details.get('config') or {}).get('home_dir')
    return str(from_env or from_config or '')


def _same_folder(first: str, second: str) -> bool:
    pair = (first, second) if first and second else ()
    resolved = [os.path.realpath(folder) for folder in pair]
    return len(resolved) == 2 and resolved[0] == resolved[1]


def _saved_zalo_connections():
    found = mcp_store.resolved(enabled_only=False)
    return [conn for conn in found if conn.get('connector_id') == 'zalo']


def _zalo_connections_or_none():
    """`_saved_zalo_connections`, or None when the store cannot be read."""
    try:
        return _saved_zalo_connections()
    except Exception:  # noqa: BLE001 - callers treat an unreadable store as "nothing saved"
        return None


def _same_account(own_ids: set, home: str, skip: str = ''):
    """A saved Zalo connection, living in a folder other than `home` (and `skip`), that is already
    signed in as one of `own_ids`; None when no connection is.

    Learned in real use (19-20/11/2026): a second Zalo connection is only safe for a different
    account. Zalo holds one live socket per account, so two connections of the same nick keep
    knocking each other off and both bots lose most messages. Which account a QR signs in is
    decided by the phone that scans it, and the page never warned that it was the nick already
    connected."""
    if own_ids:
        # In doubt (store unreadable), a sign-in is never blocked.
        for conn in _zalo_connections_or_none() or ():
            folder = conn_home(conn)
            if not folder or _same_folder(folder, home) or _same_folder(folder, skip):
                continue
            if account_ids(folder) & own_ids:
                return conn
    return None


def _connection(conn_id: str):
    """The saved Zalo connection `conn_id`, shaped as `mcp_store.resolved` returns it, or None."""
    candidates = _zalo_connections_or_none() or ()
    return next((conn for conn in candidates if conn.get('id') == conn_id), None)


def _drop_leftover(path: str) -> None:
    if os.path.exists(path):
        with contextlib.suppress(OSError):
            os.remove(path)


def _write_private(destination: str, text: str) -> None:
    """Replace `destination` atomically with a file readable by its owner only. The temporary
    copy is owner-only from the first byte, so the session cookie is never exposed even briefly,
    and a failure leaves no temporary copy around."""
    staging = f'{destination}.tmp'
    try:
        # O_CREAT keeps the mode of a .tmp left by an earlier run, so that one goes first.
        with contextlib.suppress(FileNotFoundError):
            os.remove(staging)
        descriptor = os.open(staging, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            handle.write(text)
        os.replace(staging, destination)
    finally:
        _drop_leftover(staging)


def _cred_file(cli_folder, own_id):
    return os.path.join(cli_folder, 'credentials', f'cred_{own_id}.json')


def _merge_registry(entries, scanned_by_id, moving, active):
    """Update the destination registry: fresh names, the active flag, and accounts it lacks."""
    listed = set()
    for entry in entries:
        own_id = _own_id(entry)
        listed.add(own_id)
        fresh_name = (scanned_by_id.get(own_id) or {}).get('name')
        if fresh_name:
            entry['name'] = fresh_name
        entry['active'] = own_id == active
    for own_id in moving:
        if own_id in listed:
            continue
        base = scanned_by_id.get(own_id) or {'ownId': own_id, 'name': '', 'proxy': None}
        entries.append(dict(base, active=own_id == active))
    return entries


def copy_sign_in(src_home: str, dst_home: str, own_ids: set) -> bool:
    """Carry the session a QR scan just created (in the sign-in folder `src_home`) over to the
    connection's own folder `dst_home`, and make that account the active one there. False when
    the sign-in folder has no saved session.

    Only the session files move. The destination keeps the message history, group joins and
    settings naota-zalo keeps beside them, which a brand-new folder would all lose."""
    source_cli = os.path.join(src_home, _CLI_FOLDER)
    target_cli = os.path.join(dst_home, _CLI_FOLDER)
    wanted = set(own_ids or ()) | account_ids(src_home)
    moving = sorted(own_id for own_id in wanted if os.path.isfile(_cred_file(source_cli, own_id)))
    if not moving:
        return False
    os.makedirs(os.path.join(target_cli, 'credentials'), exist_ok=True)
    for own_id in moving:
        with open(_cred_file(source_cli, own_id), encoding='utf-8') as handle:
            session = handle.read()
        _write_private(_cred_file(target_cli, own_id), session)

    scanned_by_id = {_own_id(entry): entry for entry in _registry_entries(src_home)[0]}
    entries, wrapped = _registry_entries(dst_home)
    flagged = [own_id for own_id in moving if (scanned_by_id.get(own_id) or {}).get('active')]
    active = flagged[0] if flagged else moving[0]
    merged = _merge_registry(entries, scanned_by_id, moving, active)
    payload = json.dumps({'accounts': merged} if wrapped else merged, ensure_ascii=False, indent=2)
    _write_private(os.path.join(target_cli, 'accounts.json'), payload)
    return True


def _refresh_hub():
    _best_effort('mcp_hub', 'invalidate_cache')


def _set_error(attempt, vi, en, **flags):
    attempt.update(state='error', error=localefmt.chu(vi, en), **flags)


def _restart_connection(conn_id):
    try:
        from mcp_client import pool

        # naota-zalo still has the old session in memory. Mid-send it closes when the send ends,
        # and the next call starts it again on the new session.
        pool.invalidate(conn_id, defer_if_starting=True, defer_if_busy=True)
    except Exception as exc:  # noqa: BLE001
        print(f'[zalo_login] restart {conn_id}: {type(exc).__name__}: {exc}', file=sys.stderr)
    _best_effort('connect_health', 'forget', conn_id)


def _renew(attempt, conn, own_ids):
    """Complete a sign-in as a NEW SESSION of the saved connection `conn`. Its id, name, brains
    and bots are kept; only the Zalo session is swapped, and naota-zalo restarts on it."""
    name = str(conn.get('label') or 'Zalo')
    folder = conn_home(conn)
    try:
        copied = bool(folder) and copy_sign_in(attempt['home'], folder, own_ids)
    except OSError as exc:
        _set_error(
            attempt,
            f'Đăng nhập được nhưng không chép được phiên vào kết nối "{name}": {exc}',
            f'Signed in, but the session could not be copied into the connection "{name}": {exc}',
        )
        return
    if copied:
        _restart_connection(conn['id'])
        # The sign-in folder only held the session; `_reader` deletes it once the CLI has exited.
        attempt.update(
            state='done', label=name[:60], conn_id=conn['id'], renewed=True, drop_home=True
        )
        _refresh_hub()
        return
    _set_error(
        attempt,
        'Đăng nhập được nhưng Zalo chưa lưu phiên nào, nên kết nối chưa được làm mới. '
        'Bấm thử lại.',
        'Signed in, but Zalo saved no session, so the connection was not renewed. '
        'Press try again.',
    )


def _scanned_ids(attempt, obj) -> set:
    ids = account_ids(attempt['home'])
    for key in ('ownId', 'own_id'):
        reported = str(obj.get(key) or '').strip()
        if reported:
            ids.add(reported)
    return ids


def _reconnect_target(attempt, own):
    """For "Reconnect" on a Zalo card: (connection, ok). ok is False once an error has been set."""
    target = _connection(attempt['target'])
    if target is None:
        _set_error(
            attempt,
            'Kết nối Zalo cần đăng nhập lại không còn nữa (vừa bị xoá?). '
            'Mở trang Kết nối dữ liệu rồi thử lại.',
            'The Zalo connection to sign in again is gone (just deleted?). '
            'Open the Connections page and try again.',
        )
        return None, False
    known = account_ids(conn_home(target))
    if not (known and own and known.isdisjoint(own)):
        return target, True
    name = str(target.get('label') or 'Zalo')
    _set_error(
        attempt,
        f'Nick vừa quét không phải nick của kết nối "{name}", nên Naota không đổi gì. '
        'Mở app Zalo bằng đúng nick đó rồi quét lại. '
        'Muốn nối nick khác thì dùng nút thêm kết nối Zalo.',
        f'The account you scanned is not the account of the connection "{name}", '
        'so Naota changed nothing. Open the Zalo app signed in as that account and scan '
        'again. To connect another account, add a new Zalo connection.',
        wrong_account=True,
    )
    return None, False


def _finish_ok(attempt, obj):
    own = _scanned_ids(attempt, obj)
    # A scan started from a card renews that card's connection rather than adding another.
    target, usable = _reconnect_target(attempt, own) if attempt.get('target') else (None, True)
    if not usable:
        return

    twin = _same_account(own, attempt['home'], skip=conn_home(target) if target else '')
    if target is not None and twin is not None:
        name = str(twin.get('label') or 'Zalo')
        _set_error(
            attempt,
            f'Nick Zalo vừa quét đã kết nối sẵn ở "{name}". '
            'Hai kết nối cùng một nick sẽ giành nhau và bot lỡ tin, nên Naota không đổi gì. '
            f'Muốn đăng nhập lại nick này thì bấm Nối lại trên thẻ "{name}".',
            f'The Zalo account you scanned is already connected as "{name}". '
            'Two connections of one account take the connection from each other and the '
            'bots miss messages, so Naota changed nothing. '
            f'To sign this account in again, press Reconnect on the "{name}" card.',
            duplicate=True,
        )
        return
    # Scanning an account that is already connected signs that same connection in again (its
    # session expired, or the phone logged it out); it is not a second connection. Turning it
    # away once left the owner with a card unable to show a QR and a scan rejected as
    # "already connected".
    existing = twin if target is None else target
    if existing is None:
        _add_connection(attempt, obj)
    else:
        _renew(attempt, existing, own)


def _add_connection(attempt, obj):
    picked = next(filter(None, map(obj.get, _LABEL_KEYS)), None)
    label = str(picked or attempt['label'] or 'Zalo')[:60]
    conn_id, problem = mcp_store.add_connection(
        'zalo', {'label': label, 'config': {'home_dir': attempt['home']}}
    )
    if not problem:
        attempt.update(state='done', label=label, conn_id=conn_id)
        _refresh_hub()
        return
    _set_error(
        attempt,
        f'Đăng nhập được nhưng không lưu kết nối: {problem}',
        f'Signed in, but the connection could not be saved: {problem}',
    )


@_locked
def _finish_once(attempt, obj):
    """`_finish_ok` for a sign-in that is still open, run at most once: both the stdout reader and
    the folder watcher can arrive here."""
    if not attempt.get('finishing') and attempt.get('state') not in _CLOSED_STATES:
        attempt['finishing'] = True
        _finish_ok(attempt, obj)


@_locked
def _fail(attempt, msg):
    if attempt.get('state') not in _CLOSED_STATES:
        attempt.update(state='error', error=msg)


def _stderr_tail(attempt) -> str:
    return str(attempt.get('stderr_tail') or '')[-300:].strip()


def _drain_stderr(attempt):
    """Consume the CLI's stderr until it closes: a full pipe would block the CLI, and its last
    lines explain a failed sign-in."""
    cli = attempt['proc']
    with contextlib.suppress(Exception):  # the tail is only a hint, never worth a crash
        for line in iter(cli.stderr.readline, ''):
            collected = str(attempt.get('stderr_tail') or '') + line
            attempt['stderr_tail'] = collected[-1000:]


@_locked
def _show_qr(attempt, picture, **extra):
    if attempt.get('state') in _OPEN_STATES:
        attempt.update(state='qr', qr=picture, **extra)


def _refresh_folder_qr(attempt):
    image_path = _cli_path(attempt['home'], 'qr.png')
    modified = None
    with contextlib.suppress(OSError):
        modified = os.path.getmtime(image_path)
    if not modified or modified == attempt.get('qr_mtime'):
        return
    picture = _png_data_url(image_path)
    if picture:
        _show_qr(attempt, picture, qr_mtime=modified)


def _stop_after_saved(attempt_id, attempt):
    # Nothing is left for the CLI to do: let it exit by itself for a short while, then stop it,
    # which ends the reader thread too.
    give_up_at = time.time() + 10
    while attempt['proc'].poll() is None and time.time() < give_up_at:
        time.sleep(0.2)
    cancel(attempt_id, keep=True)


def _open_attempt(attempt_id):
    """The sign-in `attempt_id` while it is still starting or showing a QR, else None."""
    attempt = _sessions.get(attempt_id)
    if attempt and attempt.get('state') in _OPEN_STATES:
        return attempt
    return None


def _watch_folder(attempt_id):
    """Follow what the CLI writes into the session folder, for the case where its JSON lines never
    reach Naota (the dialog sat on "starting" with qr.png already written). A complete QR image is
    displayed at once, and an account the CLI has saved completes the sign-in."""
    first_seen = None
    while True:
        time.sleep(_POLL_S)
        attempt = _open_attempt(attempt_id)
        if attempt is None:
            return
        _refresh_folder_qr(attempt)
        accounts = _registry(attempt['home'])
        if accounts:
            first_seen = first_seen or time.time()
            if time.time() - first_seen >= _SAVED_GRACE_S:
                own_id, display_name = next(iter(accounts.items()))
                _finish_once(attempt, {'ownId': own_id, 'displayName': display_name})
                _stop_after_saved(attempt_id, attempt)
                return


def _parse_line(raw):
    """A stdout line of the CLI as a dict, or None. npx progress or terminal codes may precede the
    JSON."""
    text = (raw or '').strip()
    brace = text.find('{')
    if brace >= 0:
        with contextlib.suppress(json.JSONDecodeError):  # plain npx or log noise
            parsed = json.loads(text[brace:])
            if isinstance(parsed, dict):
                return parsed
    return None


def _event_kind(event) -> str:
    """'qr', 'ok', 'error' or '' for one parsed CLI event."""
    kind = str(event.get('event') or '').lower()
    if kind == 'qr':
        return 'qr'
    if kind in _SUCCESS_EVENTS or (not kind and (event.get('ownId') or event.get('own_id'))):
        return 'ok'
    return 'error' if kind in _ERROR_EVENTS else ''


def _read_events(attempt, proc):
    for raw in iter(proc.stdout.readline, ''):
        if attempt.get('state') in _CLOSED_STATES:
            return
        event = _parse_line(raw)
        kind = '' if event is None else _event_kind(event)
        if kind == 'qr':
            picture = _qr_from_event(event, attempt['home'])
            if picture:
                _show_qr(attempt, picture)
        elif kind == 'ok':
            _finish_once(attempt, event)
            return
        elif kind == 'error':
            reason = (
                event.get('message')
                or event.get('error')
                or localefmt.chu('Đăng nhập thất bại', 'Sign-in failed')
            )
            _fail(attempt, str(reason))
            return


def _exit_code(attempt_id, proc):
    try:
        return proc.wait(timeout=5)
    except Exception:
        # Still alive after its last line: kill the whole tree before the folder is removed.
        cancel(attempt_id, keep=True)
        with contextlib.suppress(Exception):
            proc.wait(timeout=5)
        return None


@_locked
def _close_out(attempt, exit_code):
    # A clean exit after a QR was displayed, with no success event seen, counts as a success when
    # the CLI saved an account; without one the connection added here could never do anything.
    saved = account_ids(attempt['home']) if exit_code == 0 and attempt.get('qr') else ()
    if saved and attempt.get('state') not in _CLOSED_STATES:
        names = _registry(attempt['home'])
        own_id = next(iter(names), None) or min(saved)
        _finish_once(attempt, {'ownId': own_id, 'displayName': names.get(own_id, '')})
    parts = [localefmt.chu('Đăng nhập chưa hoàn tất', 'Sign-in did not complete')]
    if exit_code:
        parts.append(f' (exit {exit_code})')
    tail = _stderr_tail(attempt)
    if tail:
        parts.append(f': {tail}')
    _fail(attempt, ''.join(parts))


def _reader(attempt_id):
    attempt = _sessions.get(attempt_id)
    if not attempt:
        return
    proc = attempt['proc']
    try:
        _read_events(attempt, proc)
    except Exception as exc:
        _fail(attempt, f'{type(exc).__name__}: {exc}')
    finally:
        _close_out(attempt, _exit_code(attempt_id, proc))
        # A failed, cancelled, expired or duplicate sign-in leaves a folder no one will use (a
        # duplicate even keeps a working login of an account connected somewhere else), and at
        # one time every attempt left one behind. A renewing sign-in has copied its session out
        # (`_renew`), so that folder is spent as well.
        if attempt.get('drop_home') or attempt.get('state') != 'done':
            shutil.rmtree(attempt['home'], ignore_errors=True)


def _timeout_message(state, attempt):
    if state == 'qr':
        return localefmt.chu('Mã QR hết hạn, bấm thử lại', 'The QR code expired, press try again')
    minutes = max(1, _TIMEOUT // 60)
    message = localefmt.chu(
        f'Sau {minutes} phút Zalo vẫn chưa gửi mã QR. '
        'Xem máy chạy Naota có vào được mạng không, rồi bấm thử lại.',
        f'Zalo sent no QR code within {minutes} minutes. '
        'Check that the machine running Naota is online, then press try again.',
    )
    tail = _stderr_tail(attempt)
    return f'{message} ({tail})' if tail else message


def _watchdog(attempt_id):
    time.sleep(_TIMEOUT)
    attempt = _sessions.get(attempt_id)
    state = attempt.get('state') if attempt else None
    if state not in _OPEN_STATES:
        return
    _fail(attempt, _timeout_message(state, attempt))
    if attempt.get('state') == 'error':
        cancel(attempt_id, keep=True)


@_locked
def _waiting_sign_in(label, conn_id):
    """attempt_id of a sign-in still waiting for its scan, aimed at the newest dialog; None if
    there is none."""
    for attempt_id, entry in list(_sessions.items()):
        if entry.get('state') not in _OPEN_STATES or entry['proc'].poll() is not None:
            continue
        fresh_label = (label or '').strip()
        if fresh_label:
            entry['label'] = fresh_label
        # Whatever dialog was opened last decides what the scan is for.
        entry['target'] = conn_id
        return attempt_id
    return None


@_locked
def _register(attempt_id, attempt):
    _sessions[attempt_id] = attempt


def _refusal(vi, en):
    return {'ok': False, 'error': localefmt.chu(vi, en)}


def _launch(command, home):
    # Windows: npx opens no console window (shared helper). Elsewhere: a process group of its
    # own, so `cancel` and the QR timeout reach npx AND the node CLI below it through
    # `winproc.kill_tree`. Before this only npx died and the CLI held on to the new session folder.
    return subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding='utf-8',
        errors='replace',
        # The package gets the environment an MCP server gets: none of Naota's own credentials.
        env={**child_env.for_mcp(), 'HOME': home, 'USERPROFILE': home},
        **(winproc.kwargs_no_window() or dict(start_new_session=True)),
    )


def start(label=None, conn_id=None):
    """Start a QR sign-in. Returns {ok, attempt_id} or {ok: False, error}.

    `conn_id` names a saved Zalo connection to sign in again ("Reconnect" on its card); the scan
    then renews that connection's session instead of adding a connection (`_finish_ok`).

    A sign-in still waiting for its scan is returned instead of starting a new one. Reopening the
    dialog, or the page after F5, used to launch one more CLI and session folder every time, each
    with a different QR code."""
    _forget_stale()
    conn_id = conn_id.strip() if conn_id else ''
    if conn_id and not _connection(conn_id):
        return _refusal('Không tìm thấy kết nối Zalo này', 'This Zalo connection was not found')
    reused = _waiting_sign_in(label, conn_id)
    if reused is not None:
        return {'ok': True, 'sid': reused}
    command = _npx_argv()
    if not command:
        return _refusal(
            'Cần cài Node.js 20+ (lệnh npx) trên máy chạy Naota - tải tại nodejs.org',
            'Node.js 20+ (the npx command) must be installed on the machine running Naota - '
            'download it at nodejs.org',
        )
    attempt_id = secrets.token_hex(5)
    # The folder name carries the attempt_id so two accounts with the SAME nickname still get
    # separate homes: the CLI's active account is global per home, and in a shared home the
    # second account would overwrite the first.
    folder_name = f"zalo-{mcp_store._slugify(label or 'zalo')}-{attempt_id[:6]}"
    home = str(STATE_DIR / 'connector-home' / folder_name)
    os.makedirs(home, exist_ok=True)
    try:
        proc = _launch(command, home)
    except OSError as exc:
        shutil.rmtree(home, ignore_errors=True)
        return _refusal(f'Không chạy được npx: {exc}', f'Could not run npx: {exc}')
    attempt = {
        'state': 'starting',
        'qr': '',
        'label': (label or '').strip(),
        'target': conn_id,
        'conn_id': '',
        'error': '',
        'proc': proc,
        'home': home,
        'ts': time.time(),
    }
    _register(attempt_id, attempt)
    workers = {_reader: attempt_id, _watch_folder: attempt_id, _watchdog: attempt_id}
    workers[_drain_stderr] = attempt
    for worker, argument in workers.items():
        threading.Thread(target=worker, args=(argument,), daemon=True).start()
    return {'ok': True, 'sid': attempt_id}


def status(attempt_id):
    attempt = _sessions.get(attempt_id)
    if attempt is None:
        return {
            'state': 'error',
            'error': localefmt.chu(
                'Phiên đăng nhập không tồn tại (hết hạn?)',
                'The sign-in session does not exist (expired?)',
            ),
        }
    shown = {key: attempt.get(key, '') for key in ('qr', 'label', 'conn_id', 'error')}
    return {'state': attempt['state'], **shown, 'renewed': bool(attempt.get('renewed'))}


def cancel(attempt_id, keep=False):
    attempt = _sessions.get(attempt_id)
    if not attempt:
        return {'ok': True}
    if not keep:
        _fail(attempt, localefmt.chu('Đã huỷ', 'Cancelled'))
    process = attempt['proc']
    # The WHOLE tree is stopped, not only the launcher. On Windows npx runs under `cmd.exe /c`, so
    # kill() would stop just the shell and leave the node grandchild alive, still locking the
    # session folder, so that deleting the connection later failed without a word.
    with contextlib.suppress(Exception):
        if process.poll() is None and not winproc.kill_tree(process.pid):
            process.kill()
    return {'ok': True}
