"""Queue Claude launches, but only around a token refresh, so one chat cannot sign another out.

The failure, seen when two people share one Naota
-------------------------------------------------
Naota starts many ``claude`` processes side by side (``_ACTIVE_PROCS`` in claude_cli,
``_ACTIVE`` in claude_sdk_engine). Nothing orders them, and all of them read the one
``~/.claude/.credentials.json``.

OAuth refresh tokens work once: the server consumes the token and returns a fresh pair. When the
access token lapses while two people are both chatting, turn A refreshes first, spends the old
refresh token, writes the new pair and carries on. Turn B still holds the OLD refresh token it read
earlier, so the server tells it the refresh token was already used and to sign in again.

Only that losing turn breaks. The file stays healthy, so the other person notices nothing, which
is exactly the "she was signed out and he was not" report.

claude_cli.giu_credentials does not help here. It mends a damaged or missing file, while in this
case the file is fine and a token was merely spent first; and it checks every five minutes, while
the race is over within milliseconds.

The fix
-------
Turns queue only during the brief window in which the token is close to expiry or past it, read
from ``expiresAt`` in the file (never the token itself, the same limit connect_health keeps).
Outside that window the call returns at once and costs nothing. Inside it the first caller goes
ahead and the others wait for ``expiresAt`` to move forward, so they launch with the fresh token.

No lock is held for a turn: turns run for minutes, and such a lock would make two people take turns
chatting. Only a timestamp is kept and it lapses on its own, so nothing can stay stuck; the worst
case is every turn waiting a few extra seconds before it runs.

macOS keeps the token in the Keychain, with no file, so ``han_token()`` returns 0, nothing queues
and Naota behaves as it always did.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path

# Seconds left below which the token counts as "about to expire". Longer than starting ``claude``
# takes, so the race is caught before it happens rather than after.
CHUAN_BI_S = 120.0
# A waiter gives up after this long and runs anyway: a slim chance of the race beats a hung chat.
CHO_TOI_DA_S = 30.0
# The "someone is refreshing" mark lapses after this, even when the refreshing turn has died.
GIU_TOI_DA_S = 25.0
NHIP_S = 0.4

_MARK_LOCK = threading.Lock()
# Epoch seconds at which the current refreshing caller took the lead; 0.0 when nobody holds it.
_MOC_DI_TRUOC = 0.0

# Newer Claude Code builds print exactly this when they lose the refresh race.
_RAW_REFRESH_RACE = 'failed to refresh oauth token: another claude code process is refreshing'
_READ_ERRORS = (OSError, ValueError, TypeError, AttributeError)


def duong_cred() -> Path:
    base = os.environ.get('HOME') or os.path.expanduser('~')
    return Path(base, '.claude', '.credentials.json')


def _from_oauth(pick, fallback):
    """``pick(claudeAiOauth block)``, or ``fallback`` when the credentials cannot be read."""
    try:
        parsed = json.loads(duong_cred().read_text(encoding='utf-8')) or {}
        return pick(parsed.get('claudeAiOauth') or {})
    except _READ_ERRORS:
        return fallback


def _expires_at_ms(block):
    return float(block.get('expiresAt') or 0)


def _has_token(block):
    return bool(block.get('accessToken') or block.get('refreshToken'))


def han_token() -> float:
    """Access token expiry in epoch SECONDS, or 0.0 when the file is absent or unreadable.

    Reads ``expiresAt`` and nothing else; accessToken and refreshToken are never used or sent,
    which is the line connect_health also keeps."""
    millis = _from_oauth(_expires_at_ms, 0.0)
    # Stored as milliseconds (13 digits).
    return 0.0 if millis <= 0 else millis / 1000.0


def la_loi_tranh_lam_moi(text: str) -> bool:
    """True when an error text points to a refresh RACE, not to a genuine sign-out.

    "already used" gives it away: another turn spent the refresh token first and the login is
    intact. A bare "could not be refreshed" is deliberately left out, because a session that has
    truly expired says that too, and calling it a mere retry would hide what the owner must fix."""
    if 'already used' in (text or '').lower():
        return True
    return la_loi_tho_tranh_lam_moi(text)


def la_loi_tho_tranh_lam_moi(text: str) -> bool:
    """True when the output STARTS with Claude Code's own raw refresh-race message.

    That message is "Failed to refresh OAuth token: another Claude Code process is refreshing".
    Anchoring at the start keeps a reply that explains or quotes it, or any sentence that merely
    mentions OAuth or refreshing, from matching. Even a tight pattern cannot prove where the text
    came from; the structured is_error of the CLI remains the main signal."""
    return (text or '').lstrip().lower().startswith(_RAW_REFRESH_RACE)


def con_dang_nhap() -> bool:
    """True while the file still holds a token: what tells a race apart from a real sign-out."""
    return _from_oauth(_has_token, False)


def _lead_lapsed() -> bool:
    return time.time() - _MOC_DI_TRUOC >= GIU_TOI_DA_S


def _claim_lead() -> bool:
    """Become the refreshing caller, unless someone else did so less than GIU_TOI_DA_S ago."""
    global _MOC_DI_TRUOC
    with _MARK_LOCK:
        free = _lead_lapsed()
        if free:
            _MOC_DI_TRUOC = time.time()
    return free


def _leader_gone() -> bool:
    with _MARK_LOCK:
        return _lead_lapsed()


async def _await_fresh_token(seen_expiry: float) -> str:
    give_up_at = time.time() + CHO_TOI_DA_S
    while time.time() < give_up_at:
        await asyncio.sleep(NHIP_S)
        # The expiry moved on: the leader saved the new pair. The mark lapsed: the leader died.
        if han_token() > seen_expiry or _leader_gone():
            return 'cho'
    return 'het-gio'


async def xep_hang() -> str:
    """Run right before a ``claude`` process is launched.

    Returns a label for tests and logs: "" (outside the window, nothing happened), "di-truoc"
    (this caller leads), "cho" (a fresh token appeared, or the leader's mark lapsed) or
    "het-gio" (waited too long)."""
    expiry = han_token()
    # An unreadable expiry keeps the old behaviour; ample time left takes the free fast path.
    outside_window = expiry <= 0 or expiry - time.time() > CHUAN_BI_S
    if outside_window:
        return ''
    return 'di-truoc' if _claim_lead() else await _await_fresh_token(expiry)
