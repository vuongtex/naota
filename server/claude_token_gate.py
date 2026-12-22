"""A short queue in front of ``claude`` launches, active only while the login token is renewing.

What goes wrong without it
--------------------------
Two people chatting on one Naota means several ``claude`` processes at once (``_ACTIVE_PROCS`` in
claude_cli, ``_ACTIVE`` in claude_sdk_engine), all sharing a single
``~/.claude/.credentials.json`` and none of them aware of the others.

An OAuth refresh token can be spent only once: the server takes it and hands back a new pair.
Suppose the access token runs out while both are mid-chat. Turn A refreshes first, uses up the
old refresh token, stores the new pair and goes on. Turn B read the file earlier and still holds
the spent token, so the server answers that it was already used and asks for a new sign-in.

Only turn B fails. The file itself is fine, so the other person sees nothing wrong: hence the
"she got signed out and he did not" reports.

claude_cli.giu_credentials cannot catch this. It repairs a broken or missing file, but here the
file is healthy and a token was simply used first; it also looks every five minutes, while the
race lasts milliseconds.

What this module does
---------------------
From the credentials file it looks at ``expiresAt`` and, for ``con_dang_nhap``, only whether a
token field is filled. Token values are never used, kept, logged or sent anywhere
(connect_health keeps the same boundary). Only
when the token is close to expiry, or already past it, do launches line up: the first caller goes
through and refreshes, the rest wait until ``expiresAt`` moves forward and then start with the
new token. At any other time ``xep_hang()`` returns immediately at no cost.

Nothing is locked for the length of a turn, since turns take minutes and such a lock would make
two people chat in turns. All that is kept is a timestamp that expires by itself, so nothing can
stay stuck; the worst case is a few seconds of waiting before a turn starts.

On macOS the login lives in the Keychain and there is no file: ``han_token()`` gives 0, nothing
queues, and Naota works as it always has.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path

# Below this many seconds of validity the token counts as "about to expire". It is longer than
# starting ``claude`` takes, so the race is headed off rather than cleaned up after.
CHUAN_BI_S = 120.0
# A waiting caller stops waiting after this and launches anyway: a small chance of losing the
# race is better than a chat that hangs.
CHO_TOI_DA_S = 30.0
# The "someone is refreshing" stamp counts for this long, even if that caller has died.
GIU_TOI_DA_S = 25.0
NHIP_S = 0.4

_STAMP_LOCK = threading.Lock()
# Epoch seconds when the current refreshing caller took the lead; 0.0 when no one has it.
_MOC_DI_TRUOC = 0.0

# Recent Claude Code versions print exactly this when they lose the refresh race.
_CLI_RACE_MESSAGE = 'failed to refresh oauth token: another claude code process is refreshing'


def duong_cred() -> Path:
    home = os.environ.get('HOME') or os.path.expanduser('~')
    return Path(home, '.claude', '.credentials.json')


def _oauth_block() -> dict | None:
    """The ``claudeAiOauth`` object of the credentials file, or None if it cannot be read.

    Callers below look only at ``expiresAt`` and at whether a token field is non-empty."""
    try:
        parsed = json.loads(duong_cred().read_text(encoding='utf-8')) or {}
        block = parsed.get('claudeAiOauth') or {}
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return block if isinstance(block, dict) else None


def han_token() -> float:
    """When the access token expires, in epoch SECONDS; 0.0 if the file is missing or unreadable.

    Only ``expiresAt`` is consulted. accessToken and refreshToken are never used or sent anywhere,
    the same line connect_health holds."""
    block = _oauth_block()
    if block is None:
        return 0.0
    try:
        millis = float(block.get('expiresAt') or 0)
    except (TypeError, ValueError):
        return 0.0
    # The file stores milliseconds (13 digits).
    return millis / 1000.0 if millis > 0 else 0.0


def con_dang_nhap() -> bool:
    """Whether the file still holds a login. This is what separates a race from a real sign-out:
    the value of the token is never looked at, only that the field is filled."""
    block = _oauth_block()
    if block is None:
        return False
    return bool(block.get('accessToken') or block.get('refreshToken'))


def la_loi_tho_tranh_lam_moi(text: str) -> bool:
    """True when the output BEGINS with Claude Code's own refresh-race line.

    That line reads "Failed to refresh OAuth token: another Claude Code process is refreshing".
    Requiring it at the very start means a reply that explains or quotes it, or any sentence that
    just mentions OAuth or refreshing, does not match. No pattern can prove the text's origin;
    the CLI's structured is_error stays the primary signal."""
    head = (text or '').lstrip().lower()
    return head.startswith(_CLI_RACE_MESSAGE)


def la_loi_tranh_lam_moi(text: str) -> bool:
    """True when an error text means a refresh RACE rather than a real sign-out.

    "already used" is the tell: another turn spent the refresh token first and the login itself
    is fine. A bare "could not be refreshed" is not counted on purpose, because a truly expired
    session says that as well, and treating it as a retry would hide what the owner must fix."""
    return 'already used' in (text or '').lower() or la_loi_tho_tranh_lam_moi(text)


def _stamp_expired(clock: float) -> bool:
    return clock - _MOC_DI_TRUOC >= GIU_TOI_DA_S


def _try_take_lead() -> bool:
    """Become the refreshing caller unless another one took the lead under GIU_TOI_DA_S ago."""
    global _MOC_DI_TRUOC
    with _STAMP_LOCK:
        clock = time.time()
        if not _stamp_expired(clock):
            return False
        _MOC_DI_TRUOC = clock
        return True


def _lead_abandoned() -> bool:
    with _STAMP_LOCK:
        return _stamp_expired(time.time())


async def _wait_for_new_token(old_expiry: float) -> str:
    deadline = time.time() + CHO_TOI_DA_S
    while time.time() < deadline:
        await asyncio.sleep(NHIP_S)
        # A later expiry means the leader stored the new pair; a lapsed stamp means it died.
        if han_token() > old_expiry or _lead_abandoned():
            return 'cho'
    return 'het-gio'


async def xep_hang() -> str:
    """Call this just before launching a ``claude`` process.

    Returns a label for tests and logs:
      ""          the token is not near expiry (or unknown): nothing happened;
      "di-truoc"  this caller leads and refreshes;
      "cho"       a new token showed up, or the leader's stamp lapsed;
      "het-gio"   waited the full CHO_TOI_DA_S.
    """
    expiry = han_token()
    if expiry <= 0 or expiry - time.time() > CHUAN_BI_S:
        return ''
    if _try_take_lead():
        return 'di-truoc'
    return await _wait_for_new_token(expiry)
