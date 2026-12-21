"""Line Claude runs up only around a token refresh, so one chat never signs another one out.

What goes wrong when two people share a Naota
---------------------------------------------
Naota launches many ``claude`` processes at once (``_ACTIVE_PROCS`` in claude_cli, ``_ACTIVE`` in
claude_sdk_engine) with no ordering between them, and every one reads the same
``~/.claude/.credentials.json``.

An OAuth refresh token is single use: the server takes it and hands back a new pair. If the access
token runs out while two people are chatting:

- turn A refreshes first, uses up the old refresh token, saves the new pair and continues;
- turn B still has the OLD refresh token from its earlier read, and the server replies
  "refresh token was already used. Please log out and sign in again".

Only the losing turn fails; the file itself is fine, so the other person sees nothing wrong. That
is the "she got signed out, he did not" report.

claude_cli.giu_credentials cannot catch this. It repairs a broken or missing file, and here the
file is correct, a token was just used up first. It also only looks every five minutes, while
this race is settled in milliseconds.

How it is handled
-----------------
Turns are queued only in the short window when the token is about to expire or has expired,
judged by ``expiresAt`` in the file (the token itself is never read, the rule connect_health also
keeps). Outside the window the call returns immediately and costs nothing. Inside it, the first
caller proceeds and the rest wait until ``expiresAt`` moves forward, so they start with the new
token.

Nothing is locked for a whole turn: a turn can take minutes, and a lock that long would make two
people chat in turns. All that is kept is a timestamp that expires by itself, so nothing can get
stuck; at worst every turn waits a few more seconds and then runs.

On macOS the token lives in the Keychain and there is no file, so ``han_token()`` gives 0, nothing
is queued and behaviour is as before.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path

# "About to expire" = less than this many seconds left. Longer than a ``claude`` start-up, so the
# race is caught before it starts, not after.
CHUAN_BI_S = 120.0
# A waiting caller stops waiting after this and runs anyway: a small race risk beats a frozen chat.
CHO_TOI_DA_S = 30.0
# The "a refresh is under way" mark expires after this, even if the refreshing turn died.
GIU_TOI_DA_S = 25.0
NHIP_S = 0.4

_MARK_LOCK = threading.Lock()
# When the current refreshing caller took the lead (epoch seconds); 0.0 means nobody.
_MOC_DI_TRUOC = 0.0

# The exact words newer Claude Code builds print when they lose the refresh race.
_RAW_REFRESH_RACE = 'failed to refresh oauth token: another claude code process is refreshing'
_READ_ERRORS = (OSError, ValueError, TypeError, AttributeError)


def duong_cred() -> Path:
    home = os.environ.get('HOME') or os.path.expanduser('~')
    return Path(home) / '.claude' / '.credentials.json'


def _oauth_block() -> dict:
    """``claudeAiOauth`` from the credentials file; raises one of _READ_ERRORS if unreadable."""
    raw = duong_cred().read_text(encoding='utf-8')
    document = json.loads(raw) or {}
    return document.get('claudeAiOauth') or {}


def han_token() -> float:
    """Expiry of the access token in epoch SECONDS; 0.0 if the file is missing or unreadable.

    Only ``expiresAt`` is looked at. accessToken and refreshToken are never used or sent, the same
    line connect_health keeps.
    """
    try:
        millis = float(_oauth_block().get('expiresAt') or 0)
    except _READ_ERRORS:
        return 0.0
    # The file keeps milliseconds (13 digits).
    return 0.0 if millis <= 0 else millis / 1000.0


def la_loi_tranh_lam_moi(text: str) -> bool:
    """Whether an error text shows a refresh RACE rather than a real sign-out.

    The tell is "already used": another turn spent the refresh token first, the login is fine. A
    plain "could not be refreshed" is NOT matched on purpose, since a truly expired session says
    that as well, and treating it as "just retry" would hide something the owner must fix.
    """
    lowered = (text or '').lower()
    return 'already used' in lowered or la_loi_tho_tranh_lam_moi(text)


def la_loi_tho_tranh_lam_moi(text: str) -> bool:
    """Whether the output BEGINS with Claude Code's own raw refresh-race message.

    That message reads "Failed to refresh OAuth token: another Claude Code process is refreshing".
    Matching only at the start means a reply that explains or quotes it, or any sentence about
    OAuth or refreshing, is not mistaken for it. A tight pattern still proves nothing about the
    source; the CLI's structured is_error stays the main signal.
    """
    head = (text or '').lstrip().lower()
    return head.startswith(_RAW_REFRESH_RACE)


def con_dang_nhap() -> bool:
    """Whether the file still holds a token, which separates a race from a real sign-out."""
    try:
        oauth = _oauth_block()
        return bool(oauth.get('accessToken') or oauth.get('refreshToken'))
    except _READ_ERRORS:
        return False


def _lead_lapsed() -> bool:
    return time.time() - _MOC_DI_TRUOC >= GIU_TOI_DA_S


def _try_lead() -> bool:
    """Take the lead for this refresh, unless another caller took it under GIU_TOI_DA_S ago."""
    global _MOC_DI_TRUOC
    with _MARK_LOCK:
        if _lead_lapsed():
            _MOC_DI_TRUOC = time.time()
            return True
    return False


async def _wait_for_new_token(old_expiry: float) -> str:
    stop_at = time.time() + CHO_TOI_DA_S
    while time.time() < stop_at:
        await asyncio.sleep(NHIP_S)
        # A later expiry means the leader saved the new pair. A lapsed lead means it died midway.
        if han_token() > old_expiry:
            return 'cho'
        with _MARK_LOCK:
            lapsed = _lead_lapsed()
        if lapsed:
            return 'cho'
    return 'het-gio'


async def xep_hang() -> str:
    """Call just before a ``claude`` process starts.

    The label is for tests and logs: "" (outside the window, nothing done), "di-truoc" (this caller
    leads), "cho" (a new token showed up, or the leader's mark lapsed) or "het-gio" (gave up).
    """
    expiry = han_token()
    # No readable expiry keeps the old behaviour; plenty of time left takes the free fast path.
    if expiry <= 0 or expiry - time.time() > CHUAN_BI_S:
        return ''
    if _try_lead():
        return 'di-truoc'
    return await _wait_for_new_token(expiry)
