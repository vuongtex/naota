"""Stop sending for a while to a receiver that keeps failing. Shared by every webhook that uses it."""
import hashlib

import webhook_notices as notices
from webhook_store import insert

TRIP_AFTER = 5  # failures in a row
FIRST_PAUSE_S = 60  # the first retry delay; doubles each time
MAX_PAUSE_S = 3600  # imposed
TRIAL_S = 90  # longer than the longest call (60 s), so only one trial runs


def receiver_key(action, secrets, vault):
    """A name for address plus key. The key goes through the vault's own keyed hash, so nothing can be guessed back."""
    seed = "\n".join([action["kind"], action.get("url", "")] + [f"{n.lower()}={v}" for n, v in sorted(secrets.items())])
    digest = vault.fingerprint(seed) if secrets else hashlib.sha256(seed.encode()).hexdigest()
    return "r1:" + digest[:32]


def wait_until(store, key, now):
    """0 when a call may go out now, else when to look again. Takes the single trial after a pause."""
    row = store.one("SELECT * FROM breakers WHERE hook_id='*' AND action_id=?", (key,))
    if not row or not row["open_until"]:
        return 0
    if abs(row["open_until"]) > now:
        return abs(row["open_until"])
    with store.tx() as con:  # a negative time marks the trial, so late failures of older calls do not lengthen the pause
        taken = con.execute("UPDATE breakers SET open_until=? WHERE hook_id='*' AND action_id=? AND abs(open_until)<=?",
                            (-(now + TRIAL_S), key, now)).rowcount
    return 0 if taken else now + 1


def report(store, pick, key, healthy, now, hook, event_id, action_id, error=""):
    row = store.one("SELECT * FROM breakers WHERE hook_id='*' AND action_id=?", (key,))
    if healthy or healthy is None:  # None: it answered, but refused this call
        if row and (healthy or row["open_until"] < 0):
            with store.tx() as con:
                con.execute("DELETE FROM breakers WHERE hook_id='*' AND action_id=?", (key,))
        return
    with store.tx() as con:
        insert(con, "breakers", {"hook_id": "*", "action_id": key, "updated_at": now}, or_ignore=True)
        con.execute("UPDATE breakers SET fails=fails+1, updated_at=? WHERE hook_id='*' AND action_id=?", (now, key))
        row = con.execute("SELECT * FROM breakers WHERE hook_id='*' AND action_id=?", (key,)).fetchone()
        if row["fails"] >= TRIP_AFTER and row["open_until"] <= 0:
            pause = min(MAX_PAUSE_S, FIRST_PAUSE_S * 2 ** min(row["opens"], 10))
            con.execute("UPDATE breakers SET open_until=?, opens=opens+1 WHERE hook_id='*' AND action_id=?", (now + pause, key))
            if row["opens"] == 0:
                notices.paused(con, pick, hook, event_id, action_id, row["fails"], error, now)
