"""What the owner decides about one event: run again, approve, close, delete."""
import webhook_notices as notices
from webhook_config import level_of
from webhook_json import dumps
from webhook_queue import DID, Ledger, claim_key, deliveries_of, may_have_acted, release_key, requeue
from webhook_runner import judge, plan
from webhook_store import BROKEN, MAX_ERROR, OPEN, audit, forget_events, is_pruned, json_or, marks, update
from webhook_words import detail


MAX_NOTE = MAX_ERROR  # the note takes the place of the error


class Refusal(Exception):
    def __init__(self, status, code, **more):
        super().__init__(code)
        self.status, self.code, self.more = status, code, more


def _event(con, event_id, code="not_found"):
    row = con.execute("SELECT * FROM events WHERE id=?", (str(event_id or ""),)).fetchone()
    if not row:
        raise Refusal(404, code)
    event = dict(row)
    event["body"] = bytes(event["body"])
    return event


def _hook_or_refuse(con, hook_id):
    if not hook_id or not con.execute("SELECT 1 FROM hooks WHERE id=?", (str(hook_id),)).fetchone():
        raise Refusal(404, "not_found")


def _forgive_crashes(con, event_id):
    con.execute("UPDATE attempts SET outcome='lost, seen' WHERE event_id=? AND outcome='lost'", (event_id,))


def _again(con, event, now):
    """Queue only the parts that did not succeed, with the same delivery ids and a fresh deadline."""
    con.execute(f"UPDATE deliveries SET status='pending', tries=0, next_at=0, deadline=0, finished_at=0 WHERE event_id=? AND "
                f"generation=? AND status NOT IN ({marks(DID)},'approval') AND (status<>'cancelled' OR receipt LIKE '%\"why\":\"needs\"%')",
                (event["id"], event["generation"], *DID))
    _forgive_crashes(con, event["id"])
    update(con, "events", {"status": "queued", "tries": 0, "next_at": 0, "dispatched_at": now, "error": "", "finished_at": 0, "notified_at": 0},
           "id=?", (event["id"],))


def _take_key_back(con, event, now):
    if not event["biz_key"]:
        return
    scope, _, key = event["biz_key"].rpartition("/")
    holder = claim_key(con, event["brain"], {"scope": scope, "key": key, "ttl_s": event["biz_ttl"] or 604800}, event["id"],
                       event["hook_id"], now)
    if holder:
        raise Refusal(409, "key_taken", duplicate_of=holder)


def retry(store, event_id):
    now = store.clock()
    with store.tx() as con:
        event = _event(con, event_id)
        if event["status"] not in ("failed", "unknown", "dead", "blocked"):
            raise Refusal(409, "not_retryable")
        if not con.execute("SELECT 1 FROM hooks WHERE id=?", (event["hook_id"],)).fetchone():
            raise Refusal(409, "not_retryable")
        if is_pruned(event["body"], event["body_sha"]):
            raise Refusal(409, "body_pruned")
        _take_key_back(con, event, now)
        _again(con, event, now)
        audit(con, now, "retry", event["hook_id"], event["id"])


def retry_blocked(store, hook_id):
    now, queued = store.clock(), 0
    with store.tx() as con:
        _hook_or_refuse(con, hook_id)
        for row in con.execute("SELECT * FROM events WHERE hook_id=? AND status='blocked' ORDER BY received_at", (hook_id,)).fetchall():
            _again(con, dict(row), now)
            queued += 1
        audit(con, now, "retry_blocked", hook_id, detail=queued)
    return queued


def approve(store, event_id, action_id, decision):
    now = store.clock()
    with store.tx() as con:
        event = _event(con, event_id)
        if decision not in ("approve", "reject"):
            raise Refusal(409, "bad_decision")
        # `approved_at=0` makes a second click, from any tab or process, find nothing.
        values = {"status": "pending", "approved_at": now, "next_at": 0, "detail": ""} if decision == "approve" else {
            "status": "cancelled", "detail": detail("rejected"), "next_at": 0, "finished_at": now}
        if not update(con, "deliveries", values, "event_id=? AND action_id=? AND generation=? AND status='approval'",
                      (event["id"], str(action_id or ""), event["generation"])):
            raise Refusal(409, "not_waiting")
        requeue(con, event["id"])
        audit(con, now, decision, event["hook_id"], event["id"], action_id)


def resolve(store, event_id, outcome, note=""):
    now = store.clock()
    with store.tx() as con:
        event = _event(con, event_id)
        if outcome not in ("done", "failed"):
            raise Refusal(409, "bad_outcome")
        if event["status"] not in ("unknown", "waiting", "blocked", "failed", "dead"):
            raise Refusal(409, "not_unknown")
        rows = deliveries_of(con, event)
        already_broken, note = event["status"] in ("failed", "dead"), str(note or "").strip()[:MAX_NOTE]
        status = "done" if outcome == "done" else "cancelled" if already_broken else "failed"
        if outcome == "done" and not already_broken and any(r["status"] in ("failed", "dead") for r in rows):
            status = "failed"  # what waited is done now, but another part had gone wrong for good
        needed = {link["id"] for r in rows if r["status"] == "pending" for link in json_or(r["depends"], [])}
        goes_on = False
        for row in rows:
            new = _done_now(row, already_broken) if outcome == "done" else _failed_now(row, status, row["action_id"] in needed)
            goes_on |= new == "pending"
            if new != row["status"]:
                values = {"status": new, "next_at": 0, "finished_at": now, "detail": detail("closed", note=note) if note else detail("closed_bare")}
                if outcome == "failed" and row["status"] == "pending":
                    values["receipt"] = dumps({"why": "needs"})  # running the event again takes it along
                update(con, "deliveries", values, "event_id=? AND action_id=? AND generation=?", (event["id"], row["action_id"], event["generation"]))
        audit(con, now, f"{'settle' if already_broken else 'resolve'}:{outcome}", event["hook_id"], event["id"], note)
        if goes_on and con.execute("SELECT 1 FROM hooks WHERE id=?", (event["hook_id"],)).fetchone():
            # What waited for the closed work is really sent now, as the rest of the same run; then the event ends by itself.
            same_run = Ledger._goes_on(con, event)
            update(con, "events", {"status": "queued", "next_at": 0, "dispatched_at": now, "notified_at": 0, "fence": event["fence"] + 1,
                                   "tries": event["tries"] if same_run else max(0, event["tries"] - 1)}, "id=?", (event["id"],))
            return
        con.execute("UPDATE deliveries SET status='cancelled', finished_at=?, detail=? WHERE event_id=? AND generation=? AND status='pending'",
                    (now, detail("hook_deleted"), event["id"], event["generation"]))
        values = {"status": status, "finished_at": now, "next_at": 0, "fence": event["fence"] + 1}
        if outcome == "done":
            values["result"] = note  # the old error stays: the owner may still want to know what went wrong
        update(con, "events", values, "id=?", (event["id"],))
        if status != "done":
            release_key(con, event["id"])
        notices.mark_told(con, event["id"], now)


def _done_now(row, already_broken):
    """What the owner's "done" makes of one action. Work that never ran is never written down as done."""
    status, ran = row["status"], row["dispatched_at"] > 0
    if status in ("completed", "silent", "cancelled"):
        return status
    if already_broken:
        return status if status == "accepted" else "completed" if ran else "cancelled"
    if status in ("failed", "dead") or (status == "pending" and json_or(row["depends"], [])):
        return status
    if status in ("accepted", "unknown", "waiting", "running") or (ran and status != "approval"):
        return "completed"
    return "cancelled"


def _failed_now(row, status, needed):
    """What the owner's "failed" makes of one action. `needed`: other work waits for this one."""
    was = row["status"]
    if was in ("completed", "silent", "cancelled") or (was == "accepted" and not needed) or (was in ("failed", "dead") and status == "failed"):
        return was
    return "cancelled" if was == "pending" and json_or(row["depends"], []) else status


def delete(store, event_id):
    now = store.clock()
    with store.tx() as con:
        event = _event(con, event_id)
        if event["status"] not in BROKEN:
            raise Refusal(409, "not_deletable")
        if not may_have_acted(con, event["id"], refused_too=False):  # the sender may send it again
            con.execute("DELETE FROM dedup WHERE event_id=?", (event["id"],))
        release_key(con, event["id"], refused_too=False)
        con.execute("DELETE FROM notifications WHERE event_id=? AND status='pending'", (event["id"],))
        forget_events(con, [event["id"]])
        audit(con, now, "delete_event", event["hook_id"], event["id"])


def close_failed(store, hook_id):
    now = store.clock()
    with store.tx() as con:
        _hook_or_refuse(con, hook_id)
        ids = [r["id"] for r in con.execute(f"SELECT id FROM events WHERE hook_id=? AND status IN ({marks(BROKEN)})", (hook_id, *BROKEN))]
        for event_id in ids:
            con.execute("UPDATE events SET status='cancelled', finished_at=? WHERE id=?", (now, event_id))
            release_key(con, event_id)
            notices.mark_told(con, event_id, now)
        audit(con, now, "close_failed", hook_id, detail=len(ids))
    return len(ids)


def preview_replay(store, event_id):
    """What running the event under today's settings would do. Changes nothing."""
    event = store.one("SELECT * FROM events WHERE id=?", (str(event_id or ""),))
    if not event:
        raise Refusal(404, "not found")
    event = dict(event)
    event["body"] = bytes(event["body"])
    hook = store.hook(event["hook_id"])
    if not hook:
        raise Refusal(409, "hook deleted")
    if is_pruned(event["body"], event["body_sha"]):
        raise Refusal(409, "body_pruned")
    if hook["cfg"] is None:
        raise Refusal(409, "the settings of this webhook cannot be read")
    verdict = judge(event, hook["cfg"])
    rows = store.rows("SELECT action_id, status, generation FROM deliveries WHERE event_id=?", (event["id"],))
    did = {r["action_id"] for r in rows if r["status"] in DID}
    unclear = {r["action_id"] for r in rows if r["status"] == "unknown" and r["generation"] == event["generation"]}
    entries = plan(event, hook["cfg"], verdict)
    for entry in entries:
        name = entry["action"]["id"]
        entry["already_succeeded"], entry["may_have_acted"] = name in did, name in unclear
    key, holder = verdict["business_key"], ""
    if key:
        row = store.one("SELECT b.event_id, b.expires_at, e.status FROM biz_keys b LEFT JOIN events e ON e.id=b.event_id WHERE b.brain=? "
                        "AND b.scope=? AND b.bkey=?", (event["brain"], key["scope"], key["key"]))
        if row and row["event_id"] != event["id"] and row["expires_at"] > store.clock():
            holder = row["event_id"]
    return {"event": event, "hook": hook, "verdict": verdict, "plan": entries, "duplicate_of": holder,
            "may_repeat": sorted(e["action"]["id"] for e in entries if e["runs"] and (e["already_succeeded"] or e["may_have_acted"])),
            "generation": event["generation"] + 1, "level": level_of(hook["cfg"])}


def replay(store, event_id, revision):
    """Run the event again under today's settings, as a new generation with new delivery ids."""
    seen, now = preview_replay(store, event_id), store.clock()
    event, hook, verdict = seen["event"], seen["hook"], seen["verdict"]
    if event["status"] in OPEN:
        raise Refusal(409, "the event is still being handled")
    if hook["revision"] != revision:
        raise Refusal(409, "the webhook was edited since the preview, preview again")
    if seen["duplicate_of"]:
        raise Refusal(409, "duplicate of another event", duplicate_of=seen["duplicate_of"])
    if verdict["decision"] != "run":
        raise Refusal(409, "the rules now refuse this event: " + verdict["reason"])
    with store.tx() as con:
        row = con.execute("SELECT revision, config FROM hooks WHERE id=?", (hook["id"],)).fetchone()
        if not row or row["revision"] != revision:
            raise Refusal(409, "the webhook was edited since the preview, preview again")
        if verdict["business_key"]:
            holder = claim_key(con, event["brain"], verdict["business_key"], event["id"], hook["id"], now)
            if holder:
                raise Refusal(409, "duplicate of another event", duplicate_of=holder)
        kept = con.execute("SELECT 1 FROM hook_revisions WHERE hook_id=? AND revision=?", (hook["id"], revision)).fetchone()
        done = update(con, "events", {
            "status": "received", "tries": 0, "generation": seen["generation"], "hook_rev": revision, "hook_snapshot": "{}" if kept else dumps(hook["cfg"]),
            "next_at": 0, "dispatched_at": now, "finished_at": 0, "notified_at": 0, "error": "", "result": "", "reasons": "[]",
            "fence": event["fence"] + 1}, "id=? AND generation=? AND fence=?", (event["id"], event["generation"], event["fence"]))
        if not done:
            raise Refusal(409, "the event is still being handled")
        _forgive_crashes(con, event["id"])
        audit(con, now, "replay", hook["id"], event["id"], f"generation {seen['generation']}")
    return seen
