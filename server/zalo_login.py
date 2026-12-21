"""Zalo sign-in by QR code, inside Naota's own UI (connector "zalo", run by the naota-zalo CLI).

How one sign-in goes:
  1. POST /connect/zalo/start runs `npx -y --prefer-offline <package> login --json` with HOME set to
     a brand-new session folder that only this sign-in uses.
  2. The CLI prints {"event": "qr", "dataUrl": ...} and the dialog shows that picture.
  3. The owner scans it in the Zalo app. On success a connection is saved by itself: its
     `config.home_dir` points at the session folder, and `mcp_store.resolved` sets HOME/USERPROFILE
     to it every time the MCP server starts.
The folder is watched as well (`_watch_folder`): the QR picture and the account the CLI writes there
stand in for JSON lines that now and then never arrive.

Verified on zalo-agent-cli 1.6.2 and still true for naota-zalo 1.0.0: the active account is global
PER HOME folder (the folder is still called ~/.zalo-agent-cli so older sign-ins keep working). So
every connection gets a home of its own, and several Zalo accounts can run next to each other.
"""

import base64
import contextlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid

import localefmt
import mcp_store
import winproc
from config import STATE_DIR

# A Zalo QR code is short lived: three minutes on, it counts as expired.
_TIMEOUT = 180
# A finished or abandoned sign-in is forgotten this many seconds after it started.
_SESS_TTL = 900
# How often, in seconds, the session folder is checked for a QR picture or a saved account.
_POLL_S = 1.0
# When an account appears in the folder, the CLI's own success line is given this long to win.
_SAVED_GRACE_S = 3.0
# attempt_id -> {state, qr, label, target, conn_id, error, proc, home, ts}
_sessions = {}
# Taken for every move to "done" or "error". The stdout reader, the folder watcher, the timeout and
# a cancel may all try to end the same sign-in; unguarded it could end twice (two connections) or
# remove a folder a connection had just been saved with.
_lock = threading.RLock()

_SUCCESS_EVENTS = frozenset(
    {'login', 'login_success', 'success', 'ready', 'logged_in', 'authenticated'}
)
# A broken QR flow is reported as {"event": "login_error", "message": ...}.
_ERROR_EVENTS = frozenset({'error', 'failed', 'login_error'})
# Has to match zalo_cli.CLI_PACKAGE and the pin in the catalog.
_CLI_PACKAGE = 'https://codeload.github.com/vuongtex/naota-zalo/tar.gz/refs/tags/v1.11.0'

_CLI_FOLDER = '.zalo-agent-cli'
_OPEN_STATES = ('starting', 'qr')
_CLOSED_STATES = ('done', 'error')
_PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
_PNG_LIMIT = 2_000_000


def _sweep():
    cutoff = time.time() - _SESS_TTL
    expired = [attempt_id for attempt_id, entry in _sessions.items() if entry['ts'] < cutoff]
    for attempt_id in expired:
        cancel(attempt_id)
        _sessions.pop(attempt_id, None)


def _npx_argv():
    npx = shutil.which('npx')
    if npx is None:
        return None
    argv = [npx, '-y', '--prefer-offline', _CLI_PACKAGE, 'login', '--json']
    # On Windows a .cmd or .bat shim can only be started through cmd.exe.
    is_shim = npx.lower().endswith(('.cmd', '.bat'))
    return ['cmd.exe', '/c', *argv] if is_shim else argv


def _cli_dir(home) -> str:
    return os.path.join(str(home or ''), _CLI_FOLDER)


def _qr_path(home):
    return os.path.join(_cli_dir(home), 'qr.png')


def _png_data_url(path) -> str:
    """The PNG at `path` as a data URL, or '' while it is absent, larger than 2 MB, not a PNG, or
    still being written (no IEND close to its end yet)."""
    try:
        if os.path.getsize(path) > _PNG_LIMIT:
            return ''
        content = _read_bytes(path)
    except OSError:
        return ''
    finished = content.startswith(_PNG_SIGNATURE) and b'IEND' in content[-12:]
    if not finished:
        return ''
    encoded = base64.b64encode(content).decode('ascii')
    return f'data:image/png;base64,{encoded}'


def _read_bytes(path) -> bytes:
    with open(path, 'rb') as source:
        return source.read()


def _qr_from_event(obj, home):
    """The QR picture of a CLI event: an inline data URL if there is one, else the PNG file the
    event names, else the CLI's usual qr.png in the session folder."""
    inline = next(
        (
            value
            for value in map(obj.get, ('dataUrl', 'data_url', 'image'))
            if isinstance(value, str) and value.startswith('data:image')
        ),
        None,
    )
    if inline is not None:
        return inline
    named = obj.get('file')
    picture = _png_data_url(named) if isinstance(named, str) and os.path.isfile(named) else ''
    return picture or _png_data_url(_qr_path(home))


def _load_accounts_file(home):
    """One session folder's parsed `accounts.json`; raises OSError or ValueError as json.load does."""
    with open(os.path.join(_cli_dir(home), 'accounts.json'), encoding='utf-8') as source:
        return json.load(source)


def _account_entries(parsed):
    """(entries, wrapped) of a parsed accounts.json: the raw list, None when it is not a list."""
    wrapped = isinstance(parsed, dict)
    entries = parsed.get('accounts') if wrapped else parsed
    return (entries if isinstance(entries, list) else None), wrapped


def _own_id(entry) -> str:
    return str(entry.get('ownId') or '').strip()


def _registry(home) -> dict:
    """ownId -> display name, from the CLI's `accounts.json` in one session folder; {} when the
    file is absent or only half written."""
    try:
        entries, _wrapped = _account_entries(_load_accounts_file(home))
    except (OSError, ValueError):
        return {}
    names = {}
    for entry in entries or ():
        if isinstance(entry, dict) and _own_id(entry):
            names[_own_id(entry)] = str(entry.get('name') or '').strip()
    return names


def account_ids(home) -> set:
    """Every Zalo account id (ownId) signed in under one session folder, collected from the CLI's
    `accounts.json` and its `credentials/cred_<ownId>.json` files. Empty when neither is there."""
    found_ids = set(_registry(home))
    try:
        listing = os.listdir(os.path.join(_cli_dir(home), 'credentials'))
    except OSError:
        return found_ids
    found_ids.update(
        name[5:-5]
        for name in listing
        if len(name) > 10 and name.startswith('cred_') and name.endswith('.json')
    )
    return found_ids


def conn_home(c) -> str:
    """The session folder (HOME) a saved Zalo connection runs naota-zalo in, or ''."""
    details = c or {}
    env_home = (details.get('env') or {}).get('HOME')
    config_home = (details.get('config') or {}).get('home_dir')
    return str(env_home or config_home or '')


def _same_folder(a: str, b: str) -> bool:
    if a and b:
        return os.path.realpath(a) == os.path.realpath(b)
    return False


def _saved_zalo_connections():
    return [
        conn
        for conn in mcp_store.resolved(enabled_only=False)
        if conn.get('connector_id') == 'zalo'
    ]


def _same_account(own_ids: set, home: str, skip: str = ''):
    """A saved Zalo connection, in a folder other than `home` (and `skip`), already signed in as
    one of `own_ids`; None when there is no such connection.

    Lesson from real use (19-20/11/2026): a second Zalo connection is only safe for another
    account. Zalo keeps one live socket per account, so two connections of one nick keep pushing
    each other off and both bots miss most messages. The phone that scans decides which account a
    QR signs in, and the page gave no hint that it was the nick already connected."""
    if not own_ids:
        return None
    try:
        candidates = _saved_zalo_connections()
    except Exception:  # noqa: BLE001 - in doubt, a sign-in is never blocked
        return None
    for conn in candidates:
        folder = conn_home(conn)
        elsewhere = folder and not (_same_folder(folder, home) or _same_folder(folder, skip))
        if elsewhere and account_ids(folder) & own_ids:
            return conn
    return None


def _connection(conn_id: str):
    """The saved Zalo connection `conn_id` in the form `mcp_store.resolved` gives, or None."""
    try:
        matches = [conn for conn in _saved_zalo_connections() if conn.get('id') == conn_id]
    except Exception:  # noqa: BLE001
        return None
    return matches[0] if matches else None


def _read_registry_raw(home):
    """One folder's `accounts.json` as (entries, wrapped): the account dicts, and whether the file
    keeps them under an "accounts" key. ([], False) when it is missing or unreadable."""
    try:
        entries, wrapped = _account_entries(_load_accounts_file(home))
    except (OSError, ValueError):
        return [], False
    if entries is None:
        return [], wrapped
    return [entry for entry in entries if isinstance(entry, dict)], wrapped


def _write_private(path: str, text: str) -> None:
    """Swap `path` atomically for a file only its owner may read. The temporary copy is owner-only
    from its first byte, so the session cookie is never readable by others even for a moment, and
    a failure leaves no temporary copy behind."""
    temporary = f'{path}.tmp'
    try:
        # O_CREAT would keep the mode of a .tmp left over from an earlier run, so remove it first.
        with contextlib.suppress(FileNotFoundError):
            os.remove(temporary)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        with os.fdopen(os.open(temporary, flags, 0o600), 'w', encoding='utf-8') as target:
            target.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            with contextlib.suppress(OSError):
                os.remove(temporary)


def _cred_file(cli_folder, own_id):
    return os.path.join(cli_folder, 'credentials', f'cred_{own_id}.json')


def _merge_registry(entries, scanned_by_id, moving, active):
    """Bring the destination registry up to date: fresh names, the active flag, missing accounts."""
    present = set()
    for entry in entries:
        own_id = _own_id(entry)
        present.add(own_id)
        scanned_name = scanned_by_id[own_id].get('name') if own_id in scanned_by_id else None
        if scanned_name:
            entry['name'] = scanned_name
        entry['active'] = own_id == active
    for own_id in moving:
        if own_id not in present:
            blank = {'ownId': own_id, 'name': '', 'proxy': None}
            entries.append({**(scanned_by_id.get(own_id) or blank), 'active': own_id == active})
    return entries


def copy_sign_in(src_home: str, dst_home: str, own_ids: set) -> bool:
    """Move the session a QR scan has just produced (in the sign-in folder `src_home`) into the
    connection's own folder `dst_home`, and make that account the active one there. False when the
    sign-in folder holds no saved session.

    Only session files travel. The destination keeps the message history, group joins and settings
    naota-zalo stores next to them, all of which a fresh folder would lose."""
    source_cli = os.path.join(src_home, _CLI_FOLDER)
    target_cli = os.path.join(dst_home, _CLI_FOLDER)
    candidates = set(own_ids or ()) | account_ids(src_home)
    moving = sorted(
        own_id for own_id in candidates if os.path.isfile(_cred_file(source_cli, own_id))
    )
    if not moving:
        return False
    os.makedirs(os.path.join(target_cli, 'credentials'), exist_ok=True)
    for own_id in moving:
        with open(_cred_file(source_cli, own_id), encoding='utf-8') as source:
            session_text = source.read()
        _write_private(_cred_file(target_cli, own_id), session_text)

    scanned, _ignored = _read_registry_raw(src_home)
    entries, wrapped = _read_registry_raw(dst_home)
    scanned_by_id = {_own_id(entry): entry for entry in scanned}
    active = next(
        (own_id for own_id in moving if (scanned_by_id.get(own_id) or {}).get('active')),
        moving[0],
    )
    merged = _merge_registry(entries, scanned_by_id, moving, active)
    document = {'accounts': merged} if wrapped else merged
    _write_private(
        os.path.join(target_cli, 'accounts.json'),
        json.dumps(document, ensure_ascii=False, indent=2),
    )
    return True


def _refresh_hub():
    with contextlib.suppress(Exception):
        import mcp_hub

        mcp_hub.invalidate_cache()


def _set_error(attempt, vi, en, **flags):
    attempt.update(state='error', error=localefmt.chu(vi, en), **flags)


def _restart_connection(conn_id):
    try:
        import mcp_client

        # naota-zalo still holds the old session in memory. In the middle of a send it closes once
        # the send is over, and the next call brings it back up on the new session.
        mcp_client.pool.invalidate(conn_id, defer_if_starting=True, defer_if_busy=True)
    except Exception as exc:  # noqa: BLE001
        print(f'[zalo_login] restart {conn_id}: {type(exc).__name__}: {exc}', file=sys.stderr)
    with contextlib.suppress(Exception):
        import connect_health

        connect_health.forget(conn_id)


def _renew(attempt, conn, own_ids):
    """Finish a sign-in as a NEW SESSION of the saved connection `conn`. Its id, name, brains and
    bots stay; only the Zalo session changes, and naota-zalo restarts on it."""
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
    if not copied:
        _set_error(
            attempt,
            'Đăng nhập được nhưng Zalo chưa lưu phiên nào, nên kết nối chưa được làm mới. '
            'Bấm thử lại.',
            'Signed in, but Zalo saved no session, so the connection was not renewed. '
            'Press try again.',
        )
        return
    renewed_id = conn['id']
    _restart_connection(renewed_id)
    # The sign-in folder only carried the session; `_reader` removes it after the CLI exits.
    attempt.update(state='done', label=name[:60], conn_id=renewed_id, renewed=True, drop_home=True)
    _refresh_hub()


def _scanned_ids(attempt, obj) -> set:
    reported = {
        str(obj.get(key)).strip() for key in ('ownId', 'own_id') if str(obj.get(key) or '').strip()
    }
    return reported | account_ids(attempt['home'])


def _reconnect_target(attempt, own):
    """For "Reconnect" on a Zalo card: (connection, ok). ok is False once an error has been set."""
    target = _connection(attempt['target'])
    if target is None:
        _set_error(
            attempt,
            'Kết nối Zalo cần đăng nhập lại không còn nữa (vừa bị xoá?). '
            'Mở trang Kết nối rồi thử lại.',
            'The Zalo connection to sign in again is gone (just deleted?). '
            'Open the Connections page and try again.',
        )
        return None, False
    known = account_ids(conn_home(target))
    if known and own and known.isdisjoint(own):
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
    return target, True


def _finish_ok(attempt, obj):
    own = _scanned_ids(attempt, obj)
    target = None
    if attempt.get('target'):
        # The scan renews the connection the card belongs to instead of adding one more.
        target, usable = _reconnect_target(attempt, own)
        if not usable:
            return

    twin = _same_account(own, attempt['home'], skip=conn_home(target) if target else '')
    if twin is not None and target is not None:
        name = str(twin.get('label') or 'Zalo')
        _set_error(
            attempt,
            f'Nick Zalo vừa quét đã kết nối sẵn ở "{name}". '
            'Hai kết nối cùng một nick sẽ giành nhau và bot lỡ tin, nên Naota không đổi gì. '
            f'Muốn đăng nhập lại nick này thì bấm Kết nối lại trên thẻ "{name}".',
            f'The Zalo account you scanned is already connected as "{name}". '
            'Two connections of one account take the connection from each other and the '
            'bots miss messages, so Naota changed nothing. '
            f'To sign this account in again, press Reconnect on the "{name}" card.',
            duplicate=True,
        )
        return
    # A scan of an account that is already connected is a new sign-in of that same connection
    # (its session ran out, or the phone signed it out), not a second connection. Refusing it once
    # left the owner stuck with a card that could not show a QR and a scan turned away as
    # "already connected".
    if target is None:
        target = twin
    if target is not None:
        _renew(attempt, target, own)
        return
    _add_connection(attempt, obj)


def _add_connection(attempt, obj):
    picked = next(
        (
            obj.get(key)
            for key in ('displayName', 'display_name', 'name', 'ownId', 'own_id')
            if obj.get(key)
        ),
        None,
    )
    label = str(picked or attempt['label'] or 'Zalo')[:60]
    conn_id, problem = mcp_store.add_connection(
        'zalo', {'label': label, 'config': {'home_dir': attempt['home']}}
    )
    if problem:
        _set_error(
            attempt,
            f'Đăng nhập được nhưng không lưu kết nối: {problem}',
            f'Signed in, but the connection could not be saved: {problem}',
        )
        return
    attempt.update(state='done', label=label, conn_id=conn_id)
    _refresh_hub()


def _finish_once(attempt, obj):
    """`_finish_ok` for a sign-in still under way, run once at most: the stdout reader and the
    folder watcher can both get here."""
    with _lock:
        if attempt.get('finishing') or attempt.get('state') in _CLOSED_STATES:
            return
        attempt['finishing'] = True
        _finish_ok(attempt, obj)


def _fail(attempt, msg):
    with _lock:
        if attempt.get('state') not in _CLOSED_STATES:
            attempt.update(state='error', error=msg)


def _stderr_tail(attempt) -> str:
    return str(attempt.get('stderr_tail') or '')[-300:].strip()


def _drain_stderr(attempt):
    """Read the CLI's stderr to the end: a full pipe would stall it, and its last lines say why a
    sign-in failed."""
    process = attempt['proc']
    with contextlib.suppress(Exception):  # the tail is a hint and never worth a crash
        for chunk in iter(process.stderr.readline, ''):
            attempt['stderr_tail'] = (str(attempt.get('stderr_tail') or '') + chunk)[-1000:]


def _show_qr(attempt, picture, **extra):
    with _lock:
        if attempt.get('state') in _OPEN_STATES:
            attempt.update(state='qr', qr=picture, **extra)


def _refresh_folder_qr(attempt):
    picture_path = _qr_path(attempt['home'])
    try:
        changed_at = os.path.getmtime(picture_path)
    except OSError:
        return
    if changed_at and changed_at != attempt.get('qr_mtime'):
        picture = _png_data_url(picture_path)
        if picture:
            _show_qr(attempt, picture, qr_mtime=changed_at)


def _stop_after_saved(attempt_id, attempt):
    # The CLI has nothing left to do: give it a moment to exit on its own, then stop it, which
    # also ends the reader thread.
    stop_at = time.time() + 10
    while attempt['proc'].poll() is None and time.time() < stop_at:
        time.sleep(0.2)
    cancel(attempt_id, keep=True)


def _watch_folder(attempt_id):
    """Look at what the CLI leaves in the session folder, for when its JSON lines never reach Naota
    (the dialog stayed on "starting" while qr.png was already written). A complete QR picture is
    shown straight away, and an account the CLI has saved finishes the sign-in."""
    saved_since = None
    while True:
        time.sleep(_POLL_S)
        attempt = _sessions.get(attempt_id)
        if not attempt or attempt.get('state') not in _OPEN_STATES:
            return
        _refresh_folder_qr(attempt)
        accounts = _registry(attempt['home'])
        if not accounts:
            continue
        saved_since = saved_since or time.time()
        if time.time() - saved_since >= _SAVED_GRACE_S:
            own_id, display_name = next(iter(accounts.items()))
            _finish_once(attempt, {'ownId': own_id, 'displayName': display_name})
            _stop_after_saved(attempt_id, attempt)
            return


def _parse_line(raw):
    """A CLI stdout line as a dict, or None. npx progress or terminal codes can come before the JSON."""
    text = (raw or '').strip()
    start_at = text.find('{')
    if start_at == -1:
        return None
    try:
        parsed = json.loads(text[start_at:])
    except json.JSONDecodeError:  # plain npx or log noise
        return None
    return parsed if isinstance(parsed, dict) else None


def _read_events(attempt, proc):
    for raw in iter(proc.stdout.readline, ''):
        if attempt.get('state') in _CLOSED_STATES:
            return
        event = _parse_line(raw)
        if event is None:
            continue
        kind = str(event.get('event') or '').lower()
        if kind == 'qr':
            picture = _qr_from_event(event, attempt['home'])
            if picture:
                _show_qr(attempt, picture)
        elif kind in _SUCCESS_EVENTS or (not kind and (event.get('ownId') or event.get('own_id'))):
            _finish_once(attempt, event)
            return
        elif kind in _ERROR_EVENTS:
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
        # Still running after its last line: kill the whole tree before the folder can go.
        cancel(attempt_id, keep=True)
        with contextlib.suppress(Exception):
            proc.wait(timeout=5)
        return None


def _close_out(attempt, exit_code):
    with _lock:
        # Exiting cleanly after a QR was shown, without any success event seen, counts as success.
        if exit_code == 0 and attempt.get('qr') and attempt.get('state') not in _CLOSED_STATES:
            _finish_once(attempt, {})
        message = localefmt.chu('Đăng nhập chưa hoàn tất', 'Sign-in did not complete')
        if exit_code:
            message = f'{message} (exit {exit_code})'
        tail = _stderr_tail(attempt)
        if tail:
            message = f'{message}: {tail}'
        _fail(attempt, message)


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
        if attempt.get('drop_home') or attempt.get('state') != 'done':
            # A failed, cancelled, expired or duplicate sign-in leaves a folder nobody will use (a
            # duplicate even holds a working login of an account connected elsewhere), and once
            # every attempt left one behind. A renewing sign-in has copied its session out
            # (`_renew`), so its folder is used up too.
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
    if state in _OPEN_STATES:
        _fail(attempt, _timeout_message(state, attempt))
        if attempt.get('state') == 'error':
            cancel(attempt_id, keep=True)


def _waiting_sign_in(label, conn_id):
    """attempt_id of a sign-in still waiting to be scanned, pointed at the newest dialog; None if none."""
    with _lock:
        waiting = (
            (attempt_id, entry)
            for attempt_id, entry in list(_sessions.items())
            if entry.get('state') in _OPEN_STATES and entry['proc'].poll() is None
        )
        attempt_id, entry = next(waiting, (None, None))
        if attempt_id is None:
            return None
        newer_label = (label or '').strip()
        if newer_label:
            entry['label'] = newer_label
        # The dialog opened last decides what the scan is for.
        entry['target'] = conn_id
        return attempt_id


def _refusal(vi, en):
    return {'ok': False, 'error': localefmt.chu(vi, en)}


def _launch(command, home):
    # Windows: no console window pops up for npx (shared helper). Elsewhere: a process group of
    # its own, so `cancel` and the QR timeout reach npx AND the node CLI under it through
    # `winproc.kill_tree`. Before that only npx died and the CLI kept the new session folder.
    return subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding='utf-8',
        errors='replace',
        env={**os.environ, 'HOME': home, 'USERPROFILE': home},
        **(winproc.kwargs_no_window() or dict(start_new_session=True)),
    )


def start(label=None, conn_id=None):
    """Start a QR sign-in. Returns {ok, attempt_id} or {ok: False, error}.

    `conn_id` names a saved Zalo connection to sign in again ("Reconnect" on its card); the scan
    then renews that connection's session rather than adding a connection (`_finish_ok`).

    A sign-in still waiting for its scan is handed back instead of starting another one. Opening
    the dialog again, or the page after F5, used to start yet another CLI and session folder each
    time, each showing a different QR code."""
    _sweep()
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
    attempt_id = uuid.uuid4().hex[:10]
    # The attempt_id is part of the folder name so two accounts with the SAME nickname still get separate
    # homes: the CLI's active account is global per home, and a shared home would let the second
    # account overwrite the first.
    slug = mcp_store._slugify(label or 'zalo')
    home = str(STATE_DIR / 'connector-home' / f'zalo-{slug}-{attempt_id[:6]}')
    os.makedirs(home, exist_ok=True)
    try:
        proc = _launch(command, home)
    except OSError as exc:
        shutil.rmtree(home, ignore_errors=True)
        return _refusal(f'Không chạy được npx: {exc}', f'Could not run npx: {exc}')
    attempt = dict(
        state='starting',
        qr='',
        label=(label or '').strip(),
        target=conn_id,
        conn_id='',
        error='',
        proc=proc,
        home=home,
        ts=time.time(),
    )
    with _lock:
        _sessions[attempt_id] = attempt
    for worker, argument in (
        (_reader, attempt_id),
        (_watch_folder, attempt_id),
        (_watchdog, attempt_id),
        (_drain_stderr, attempt),
    ):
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
    view = {'state': attempt['state']}
    view.update((key, attempt.get(key, '')) for key in ('qr', 'label', 'conn_id', 'error'))
    view['renewed'] = bool(attempt.get('renewed'))
    return view


def cancel(attempt_id, keep=False):
    attempt = _sessions.get(attempt_id)
    if attempt:
        if not keep:
            _fail(attempt, localefmt.chu('Đã huỷ', 'Cancelled'))
        proc = attempt['proc']
        # The WHOLE tree goes, not just the launcher. On Windows npx runs under `cmd.exe /c`, so
        # kill() would end only the shell while the node grandchild lived on, still locking the
        # session folder, and removing the connection later would then fail silently.
        with contextlib.suppress(Exception):
            if proc.poll() is None and not winproc.kill_tree(proc.pid):
                proc.kill()
    return {'ok': True}
