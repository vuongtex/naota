"""Puts the account of a test server into a state no route reaches in one step.

Import it after NAOTA_STATE_DIR is set: it builds the real parts of server/account_wiring.py."""

import hashlib

import account_wiring
import totp

PARTS = account_wiring.parts()


def turn_on_2fa(secret='', codes=(), last_step=0):
    """The second factor as an owner who confirmed it long ago has it. Returns (secret, codes)."""
    secret, codes = secret or totp.new_secret(), list(codes) or totp.new_recovery_codes()
    PARTS.two_factor._save({'enabled': True, 'secret': secret, 'last_step': last_step,
                            'recovery': [totp.salted(code) for code in codes]})
    return secret, codes


def turn_off_2fa():
    PARTS.two_factor._save({'enabled': False, 'secret': '', 'recovery': [], 'last_step': 0})


def session_key(token):
    return hashlib.sha256(str(token).encode()).hexdigest()


def age_session(token, seconds):
    """Make a session look unused for that long."""
    session = PARTS.sessions._all[session_key(token)]
    session.update(at=session['at'] - seconds, last=session['last'] - seconds)
