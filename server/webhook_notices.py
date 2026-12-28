"""What the owner is told, and when. Notices are saved together with the outcome, then sent."""
import hashlib
import json
from datetime import datetime, timezone

from webhook_config import notify_of, zone_of
from webhook_store import MAX_ERROR, OPEN, drop_meta, get_meta, insert, json_or, set_meta, update
from webhook_words import NOTICE, say

DIGEST_HOUR = 8  # imposed
DIGEST_MAX_S = 7 * 86400  # imposed
REMIND_S = 4 * 3600
KINDS_KEPT = 40  # ten actions, four ways to go wrong
RETRY_S = tuple(30 * 4 ** n for n in range(5))  # 2 h 50 in all; one step more would outlast REMIND_S
CLAIM_S = 120  # a sender that died holding a notice lets go after this


def add(con, now, *, key, kind, text, hook=None, event_id="", status="", title=""):
    """Queue one message. The unique key makes a second copy impossible."""
    config = (hook or {}).get("cfg") or {}
    web = text[2:] if text.startswith("⚠ ") else text
    card = {"kind": "webhook", "status": status, "title": title or (hook or {}).get("name", ""), "id": (hook or {}).get("id", "")}
    return insert(con, "notifications", {
        "dkey": key, "hook_id": (hook or {}).get("id", ""), "event_id": event_id, "kind": kind,
        "chat_id": str(config.get("chat_id") or ""), "brain": (hook or {}).get("brain", ""), "text": text, "web": web,
        "viec": json.dumps(card, ensure_ascii=False), "created_at": now}, or_ignore=True)


def mode_of(hook):
    return notify_of(hook.get("cfg") or {})


def _seen_before(kinds, key, now):
    """Count one more trouble of a kind. Returns (say nothing this time, how many were kept quiet before)."""
    old = kinds.get(key)
    if old and now - old["at"] < REMIND_S:
        old["missed"] += 1
        return True, 0
    if not old and len(kinds) >= KINDS_KEPT:
        del kinds[min(kinds, key=lambda k: kinds[k]["at"])]
    kinds[key] = {"at": now, "missed": 0}
    return False, old["missed"] if old else 0


def _kind_of(status, error):
    """A trouble is remembered by a digest, so no customer data stays behind here."""
    return hashlib.sha256(f"{status}:{error}".encode("utf-8", "replace")).hexdigest()[:16]


REFUSED = (400, 404, 409, 410, 422)  # imposed: the receiver did not want this order


def _alike(text):
    """A sentence without its case, numbers and order codes, so the same trouble with another order reads the same."""
    return " ".join("#" if any(c.isdigit() for c in word) else word for word in str(text).lower().split())


def _trouble(con, event, status, error):
    """What went wrong, action by action, as a kind. Orders refused by the same receiver are one kind, whatever it answers."""
    parts = []
    for r in con.execute(
            "SELECT action_id, status, detail, (SELECT http_status FROM delivery_attempts a WHERE a.event_id=d.event_id AND a.action_id=d.action_id "
            "AND a.generation=d.generation ORDER BY a.rowid DESC LIMIT 1) code FROM deliveries d WHERE event_id=? AND generation=? AND "
            "status IN ('failed','dead','blocked','unknown') ORDER BY action_id", (event["id"], event["generation"])):
        refused = r["code"] in REFUSED and r["status"] in ("failed", "dead")
        parts.append(f"{r['action_id']}:refused" if refused else f"{r['action_id']}:{r['status']}:{r['code']}:{_alike(r['detail'])}")
    return "\n".join(parts) or _alike(error)


def _incident(con, hook_id, now):
    """What is remembered of a webhook's failures since its last good run, also from the shape of the version before."""
    seen = json_or(get_meta(con, "inc:" + hook_id), {})
    if not isinstance(seen, dict) or not seen:
        return {"count": 0, "kinds": {}}
    if not isinstance(seen.get("kinds"), dict):
        status, _, error = str(seen.get("same", "")).partition(":")
        missed = seen.get("missed") if isinstance(seen.get("missed"), int) else 0
        seen["kinds"] = {_kind_of(status, error): {"at": now, "missed": missed}} if status else {}
    return {"count": seen["count"] if isinstance(seen.get("count"), int) else 1, "kinds": seen["kinds"]}


def approval(con, pick, hook, event_id, action_ids, now):
    if mode_of(hook) == "none":
        return
    text = say(pick, NOTICE, "approval_needed", name=hook["name"], actions=", ".join(action_ids))
    add(con, now, key=f"wha:{event_id}:{','.join(sorted(action_ids))}", kind="approval", text=text, hook=hook,
        event_id=event_id, status="waiting")


def paused(con, pick, hook, event_id, action_id, count, error, now):
    if mode_of(hook) in ("all", "errors_only"):
        text = say(pick, NOTICE, "receiver_paused", name=hook["name"], action=action_id, count=count, error=error)
        add(con, now, key=f"whb:{hook['id']}:{action_id}:{int(now)}", kind="paused", text=text, hook=hook, event_id=event_id,
            status="failed")


def quarantined(con, pick, hook, event, reason, now):
    """Once per kind of reason, then a reminder every few hours; from the start again when the rules change."""
    if mode_of(hook) not in ("all", "errors_only"):
        return
    seen = json_or(get_meta(con, "qinc:" + hook["id"]), {})
    if seen.get("rev") != hook["revision"]:
        seen = {}
    kinds = seen["kinds"] if isinstance(seen.get("kinds"), dict) else {str(r): {"at": now, "missed": 0} for r in seen.get("reasons") or []}
    quiet, missed = _seen_before(kinds, reason, now)
    set_meta(con, "qinc:" + hook["id"], json.dumps({"rev": hook["revision"], "kinds": kinds}))
    if quiet:
        return
    text = say(pick, NOTICE, "quarantined", name=hook["name"], reason=reason)
    if missed:
        text += say(pick, NOTICE, "more_failures", count=missed)
    add(con, now, key=f"wh:{hook['id']}:{event['id']}:{event['fence']}", kind="event", hook=hook, event_id=event["id"],
        status="invalid", text=text)


def outcome(con, pick, hook, event, status, *, partial=False, result="", error="", waiting=(), now=0):
    """Decide what a finished run tells the owner."""
    mode, name, bad = mode_of(hook), hook["name"], status in ("unknown", "blocked", "failed", "dead")
    incident = _incident(con, hook["id"], now)
    if not bad:
        if status not in ("done", "silent", "waiting"):
            return
        if incident["count"] and status != "waiting":
            drop_meta(con, "inc:" + hook["id"])
            if mode == "errors_only":
                add(con, now, key=f"whr:{hook['id']}:{event['id']}", kind="recovered", hook=hook, event_id=event["id"], status="done",
                    text=say(pick, NOTICE, "back_to_normal", name=name, count=incident["count"]))
        if status == "silent" or (mode != "all" and (mode == "none" or status != "waiting")):
            return
        text = result.strip() or say(pick, NOTICE, "empty_result")
    else:
        needs_owner = status in ("unknown", "blocked")
        if mode == "none" or (mode == "daily_digest" and not needs_owner):
            return
        incident["count"] += 1
        same = _kind_of(status, error)  # remembered this way by the version before
        if same not in incident["kinds"]:
            same = _kind_of(status, _trouble(con, event, status, error))
        quiet, missed = _seen_before(incident["kinds"], same, now) if mode == "errors_only" else (False, 0)
        set_meta(con, "inc:" + hook["id"], json.dumps(incident))
        if quiet:
            return
        key = "partly_ran" if partial else {"unknown": "outcome_unknown", "blocked": "waits_for_fix"}.get(status, "could_not_run")
        text = say(pick, NOTICE, key, name=name, error=error)
        if error and "{error}" not in NOTICE[key][0]:
            text += "\n" + error
        if waiting:
            text += "\n" + say(pick, NOTICE, "also_waiting_approval", actions=", ".join(waiting))
        if missed:
            text += say(pick, NOTICE, "more_failures", count=missed)
    add(con, now, key=f"wh:{hook['id']}:{event['id']}:{event['fence']}", kind="event", text=text, hook=hook,
        event_id=event["id"], status=status)


# When a run first came to an end. Running the event again later does not move it, so no summary counts it twice.
_ENDED = ("COALESCE((SELECT MIN(a.ended_at) FROM attempts a WHERE a.event_id=e.id AND a.ended_at>0 AND a.outcome IN "
          "('done','silent','waiting','blocked','failed','unknown','dead','cancelled')), e.finished_at)")


def _day(con, hook_id, since, now):
    """({status: count}, how many ran only partly) of the events that ended since then. What is at work again just now
    is left to the next summary, by name."""
    before = json_or(get_meta(con, "digest_open:" + hook_id), {})
    carried = [i for i in before.get("next") or [] if isinstance(i, str)]
    ids = [r["id"] for r in con.execute(f"SELECT id FROM (SELECT id, {_ENDED} t FROM events e WHERE hook_id=?) WHERE t>=? AND t<?",
                                        (hook_id, since, now))]
    counts, partial, later = {}, 0, []
    for event_id in dict.fromkeys(carried + ids):
        row = con.execute("SELECT status, EXISTS(SELECT 1 FROM deliveries d WHERE d.event_id=e.id AND d.generation=e.generation AND "
                          "d.status IN ('completed','accepted')) did FROM events e WHERE id=?", (event_id,)).fetchone()
        if row and row["status"] in OPEN:
            later.append(event_id)
        elif row:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
            partial += row["did"] and row["status"] in ("unknown", "blocked", "failed", "dead")
    set_meta(con, "digest_open:" + hook_id, json.dumps({"next": later, "last": carried}))
    return counts, partial


def digests(store, pick, owner_zone, now):
    """One summary per webhook and day, after 8 in the morning where the webhook lives."""
    for hook in store.hooks():
        if hook["cfg"] is None or mode_of(hook) != "daily_digest":
            continue
        zone = zone_of(hook["cfg"].get("digest_timezone")) or owner_zone
        local = datetime.fromtimestamp(now, timezone.utc).astimezone(zone)
        day, name = local.strftime("%Y-%m-%d"), hook["id"]
        if local.hour < DIGEST_HOUR or store.meta("digest_day:" + name) == day:
            continue
        with store.tx() as con:
            try:
                since = float(get_meta(con, "digest_at:" + name) or 0)
            except ValueError:
                since = 0
            # The very first summary may be late as well: it then reaches back to when these settings were saved.
            since = max(since or min(hook["updated_at"], now - 86400), now - DIGEST_MAX_S)
            counts, partial = _day(con, name, since, now)
            total = {k: sum(counts.get(s, 0) for s in group) for k, group in {
                "done": ("done", "silent"), "bad": ("failed", "dead", "unknown", "blocked"), "needs": ("waiting",),
                "ignored": ("filtered", "duplicate", "invalid")}.items()}
            if any(total.values()):
                hours = max(1, round((now - since) / 3600))
                span = say(pick, NOTICE, "span_day") if hours <= 24 else say(pick, NOTICE, "span_hours", hours=hours)
                add(con, now, key=f"whd:{name}:{day}", kind="digest", hook=hook, status="done",
                    text=say(pick, NOTICE, "digest", name=hook["name"], span=span, partial=partial, **total))
            set_meta(con, "digest_try:" + name, str(since))
            set_meta(con, "digest_day:" + name, day)
            set_meta(con, "digest_at:" + name, str(now))


def store_level(store, pick, zone, now):
    """Warn about room once per level and day, whatever the webhooks' own settings say."""
    room = store.space()
    if room["level"] == "ok":
        return
    day = datetime.fromtimestamp(now, timezone.utc).astimezone(zone).strftime("%Y-%m-%d")

    def told():
        return store.one("SELECT 1 FROM notifications WHERE dkey=?", (f"whsys:space:{room['level']}:{day}",))
    if told():
        return
    room = store.room()  # before saying so, count without the write-ahead log
    if room["level"] == "ok" or told():
        return
    key = f"whsys:space:{room['level']}:{day}"
    sizes = {n: room[f] // 1024 ** 2 for n, f in (("used", "used"), ("cap", "cap"), ("free", "disk_free"))}
    with store.tx() as con:
        text = say(pick, NOTICE, "store_full" if room["level"] == "full" else "store_nearly_full", **sizes)
        add(con, now, key=key, kind="store", text=text, status=room["level"], title="Webhook")


def claim(store, now, limit=20):
    """Take due notices; the attempt is counted first, so a crash cannot loop forever."""
    if not store.one("SELECT 1 FROM notifications WHERE status='pending' AND next_at<=? LIMIT 1", (now,)):
        return []
    with store.tx() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM notifications WHERE status='pending' AND next_at<=? ORDER BY id LIMIT ?", (now, limit))]
        for row in rows:
            row["tries"] += 1
            update(con, "notifications", {"tries": row["tries"], "next_at": now + CLAIM_S}, "id=?", (row["id"],))
    return rows


def settle(store, row, ok, error, now):
    with store.tx() as con:
        if ok:
            update(con, "notifications", {"status": "sent", "sent_at": now, "error": ""}, "id=?", (row["id"],))
        elif row["tries"] > len(RETRY_S):
            update(con, "notifications", {"status": "failed", "error": str(error)[:MAX_ERROR]}, "id=?", (row["id"],))
            if row["kind"] == "digest":  # a missed summary is folded into the next one
                set_meta(con, "digest_at:" + row["hook_id"], get_meta(con, "digest_try:" + row["hook_id"]))
                left = json_or(get_meta(con, "digest_open:" + row["hook_id"]), {}).get("last") or []
                set_meta(con, "digest_open:" + row["hook_id"], json.dumps({"next": left, "last": []}))
        else:
            update(con, "notifications", {"next_at": now + RETRY_S[row["tries"] - 1], "error": str(error)[:MAX_ERROR]}, "id=?", (row["id"],))
        if row["event_id"]:
            mark_told(con, row["event_id"], now)


def mark_told(con, event_id, now):
    """An event counts as reported once nothing about it waits to be sent."""
    con.execute("UPDATE events SET notified_at=? WHERE id=? AND notified_at=0 AND NOT EXISTS("
                "SELECT 1 FROM notifications WHERE event_id=? AND status='pending')", (now, event_id, event_id))

