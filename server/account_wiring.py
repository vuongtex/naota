"""The owner's account safety as one set of parts, built when first asked for.

The parts themselves (sessions, API tokens, second factor, security log) know nothing about the
app; what they need from it is handed over here. `config` calls in from its own functions, so
this module reads `config` only when a part is really built.
"""

import json
import threading
import time

_lock = threading.RLock()
_built = None


def _write_second_factor(wanted):
    """Save only the two fields the second factor owns, so a change saved meanwhile stays."""
    import config

    with config._SETTINGS_LOCK:
        current = config.read_settings()
        account = dict(current.get('auth') or {})
        new = wanted.get('auth') or {}
        account.update({name: new[name] for name in ('totp', 'reset_2fa_applied') if name in new})
        current['auth'] = account
        config.write_settings(current)


def _read_raw():
    import config

    return json.loads(config.SETTINGS_PATH.read_text(encoding='utf-8'))


def _note_failure(ip):
    """One wrong try, slowed down. Called from a worker thread, so the wait blocks nobody else."""
    from routes import owner_auth

    owner_auth._login_fail(ip or '?')
    time.sleep(0.5)


def _is_locked(ip):
    from routes import owner_auth

    return owner_auth._login_locked(ip or '?')


def parts():
    """log, sessions, keys, two_factor and router of routes/account_security.build."""
    global _built
    if _built is None:
        with _lock:
            if _built is None:
                import config
                import localefmt
                from routes.account_security import build

                _built = build(
                    config.STATE_DIR,
                    read_settings=lambda: config.read_settings(),
                    write_settings=_write_second_factor,
                    read_raw_settings=_read_raw,
                    check_password=lambda typed: config.verify_password(typed),
                    has_password=lambda: config.auth_enabled(),
                    changed_outside=lambda: config.auth_guard_check(),
                    login_required=lambda: config.gate_active(),
                    is_public=lambda: config.require_login(),
                    note_failure=_note_failure,
                    is_locked=_is_locked,
                    pick=lambda vi, en: localefmt.chu(vi, en),
                )
    return _built


def flush():
    """Write what waits in memory (last use of sessions and tokens) when the server stops."""
    if _built is not None:
        _built.sessions.flush()
        _built.keys.flush()
