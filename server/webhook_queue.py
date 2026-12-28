"""The life of an event after it is stored: who runs it, what each delivery did, how it ended.

Every write checks the fence, so a process that lost its lease can no longer change the outcome.
"""
import hashlib
import json
import random

import webhook_notices as notices
from webhook_actions import actions_of, merge, safe_to_repeat, uses_ai
from webhook_config import number_of, retry_of
from webhook_json import dumps
from webhook_store import (
    BROKEN, CLIP, DELIVERY_STATES, MAX_ERROR, MAX_RESULT, UNFINISHED, ConfigError, Store, hook_from, insert, json_or, marks, read_config, update,
)
from webhook_words import detail

LEASE_S = 30  # renewed four times within its life
MAX_CRASHES = 5  # one more than the sends an action gets, so restarts alone never cost an order
APPROVAL_S = 14 * 86400  # imposed
AI_PER_HOUR_ALL = 1000  # all webhooks together: the most the owner may give a single one
CONFIG_RETRY_S = 60
BAD = ("failed", "blocked", "unknown")
DID = ("completed", "accepted", "silent")


class LeaseLost(Exception):
    pass


def delivery_id(event_id, action_id, generation=1):
    seed = f"{event_id}:{action_id}" + (f":g{generation}" if generation > 1 else "")
    return "dlv_" + hashlib.sha256(seed.encode()).hexdigest()[:24]


def snapshot_of(store_rows, event, hook):
    """The settings the event arrived under."""
    if event["hook_snapshot"] not in ("", "{}"):
        return read_config(event["hook_snapshot"])
    row = store_rows("SELECT config FROM hook_revisions WHERE hook_id=? AND revision=?", (event["hook_id"], event["hook_rev"]))
    if row:
        return read_config(row[0]["config"])
    if hook and hook["cfg"] is not None:
        return hook["cfg"]
    raise ConfigError("saved settings are not readable")


def deliveries_of(con, event):
    return [dict(r) for r in con.execute("SELECT * FROM deliveries WHERE event_id=? AND generation=? ORDER BY rowid",
                                         (event["id"], event["generation"]))]


def clip(text, most=CLIP):
    return text if len(text) <= most else text[:most - 3] + "..."


def _line(row):
    text = f"{row['action_id']}: {DELIVERY_STATES.get(row['status'], 'pending')}"
    return text + (f" ({clip(row['detail'])})" if row["detail"] else "")


def _speaks(row):
    """Did the AI or the tool itself answer? A tool that was refused, broke or ran out of time did not, even though
    the app's tool door has a sentence about it."""
    status = row["status"]
    if row["kind"] == "ai":
        return status in DID + ("waiting",) or (status == "failed" and row["tries"] > 0) or bool(status == "unknown" and row["result"])
    receipt = json_or(row["receipt"], {})
    return row["kind"] == "tool" and bool(row["result"] or receipt.get("result")) and (
        status in DID or (status == "failed" and not receipt.get("gave_up")))


def sum_up(rows):
    """(result, error) of an event, in the words the owner reads."""
    if len(rows) == 1:
        row = rows[0]
        if _speaks(row):
            return row["result"], row["detail"] if row["status"] in BAD else ""
    good = [_line(r) for r in rows if r["status"] not in BAD]
    good += [r["result"] for r in rows if r["kind"] == "ai" and r["result"] and r["status"] != "silent"]
    return "\n".join(good), "\n".join(_line(r) for r in rows if r["status"] in BAD)


def may_have_acted(con, event_id, refused_too=True):
    """Did anything of this event leave for a receiver? Then its keys stay taken. `refused_too`: count an order the
    receiver surely refused (HTTP 4xx); only the owner deleting the event sets that aside."""
    answered = "a.http_status>0" if refused_too else "(a.http_status>0 AND a.http_status NOT BETWEEN 400 AND 499)"
    if con.execute(
            f"SELECT 1 FROM deliveries WHERE event_id=? AND status IN ({marks(DID)},'unknown','waiting') UNION ALL "
            "SELECT 1 FROM delivery_attempts WHERE event_id=? AND maybe_acted=1 UNION ALL "
            # Sent, says the row, but nobody wrote down how it went: an older version did that.
            "SELECT 1 FROM deliveries d WHERE event_id=? AND dispatched_at>0 AND NOT EXISTS(SELECT 1 FROM delivery_attempts a WHERE "
            "a.event_id=d.event_id AND a.action_id=d.action_id AND a.generation=d.generation) UNION ALL "
            # A plugin or a tool that answered "failed" was called, although it did not claim to have acted.
            "SELECT 1 FROM delivery_attempts a JOIN deliveries d ON d.event_id=a.event_id AND d.action_id=a.action_id AND "
            f"d.generation=a.generation WHERE a.event_id=? AND ({answered} OR (d.dispatched_at>0 AND (d.kind='plugin' AND "
            "a.outcome IN ('failed','retry') OR d.kind='tool' AND a.outcome='failed' AND d.receipt NOT LIKE '%\"gave_up\":true%'))) LIMIT 1",
            (event_id, *DID, event_id, event_id, event_id)).fetchone():
        return True
    event = con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    return bool(event) and sent_unseen(con, event)


def sent_unseen(con, event):
    """An older version noted that it sent something for this event, but left no row about any action."""
    if con.execute("SELECT 1 FROM deliveries WHERE event_id=? LIMIT 1", (event["id"],)).fetchone():
        return False
    # Running again also sets the event's time; the audit then holds the very same moment.
    if event["dispatched_at"] > 0 and not con.execute(
            "SELECT 1 FROM audit WHERE event_id=? AND at=? AND action IN ('retry','replay')", (event["id"], event["dispatched_at"])).fetchone():
        return True
    return "dispatched_at" in Store.columns(con, "attempts") and bool(
        con.execute("SELECT 1 FROM attempts WHERE event_id=? AND dispatched_at>0 LIMIT 1", (event["id"],)).fetchone())


def release_key(con, event_id, refused_too=True):
    if not may_have_acted(con, event_id, refused_too):
        con.execute("DELETE FROM biz_keys WHERE event_id=?", (event_id,))


def claim_key(con, brain, key, event_id, hook_id, now):
    """Take a business key. Returns the event already holding it, or ''."""
    where = (brain, key["scope"], key["key"])
    row = con.execute("SELECT b.*, e.status s FROM biz_keys b LEFT JOIN events e ON e.id=b.event_id "
                      "WHERE b.brain=? AND b.scope=? AND b.bkey=?", where).fetchone()
    if row and row["event_id"] != event_id and (row["expires_at"] > now or row["s"] in UNFINISHED):
        return row["event_id"]
    con.execute("DELETE FROM biz_keys WHERE brain=? AND scope=? AND bkey=?", where)
    insert(con, "biz_keys", {"brain": brain, "scope": key["scope"], "bkey": key["key"], "event_id": event_id,
                             "hook_id": hook_id, "created_at": now, "expires_at": now + key["ttl_s"]})
    return ""


def cancel_hook_events(con, hook_id, now, keep_unknown=False):
    """The webhook is gone: what waits will not run, what runs loses its lease."""
    which = [s for s in UNFINISHED if not (keep_unknown and s == "unknown")]
    for row in con.execute(f"SELECT id FROM events WHERE hook_id=? AND status IN ({marks(which)})", (hook_id, *which)).fetchall():
        con.execute("UPDATE deliveries SET status='unknown', detail=? WHERE event_id=? AND status='running'",
                    (detail("restarted"), row["id"]))
        con.execute("UPDATE deliveries SET status='cancelled', detail=? WHERE event_id=? AND status IN "
                    "('pending','retry','approval','blocked')", (detail("hook_deleted"), row["id"]))
        con.execute("UPDATE events SET status='cancelled', reasons='[\"hook_deleted\"]', error='', finished_at=?, "
                    "notified_at=?, fence=fence+1, lease_owner='', lease_until=0 WHERE id=?", (now, now, row["id"]))
        release_key(con, row["id"])


class Ledger:
    def __init__(self, store, pick, owner, rng=random.random):
        self.store, self.pick, self.owner, self.rng = store, pick, owner, rng

    # ---- leases ----

    def recover(self, dead_owner=""):
        """Take back events whose process is gone. `dead_owner` is a prefix known to be dead already."""
        now = self.store.clock()
        where = "status='running' AND (lease_until<=?" + (" OR lease_owner LIKE ?)" if dead_owner else ")")
        args = (now, dead_owner + "%") if dead_owner else (now,)
        if self.store.one(f"SELECT 1 FROM events WHERE {where} LIMIT 1", args):
            with self.store.tx() as con:
                for row in con.execute(f"SELECT * FROM events WHERE {where}", args).fetchall():
                    self._take_back(con, dict(row), "lost", now)

    def abandon(self):
        """A tidy stop: hand back what this process still holds, without counting it as a crash."""
        now = self.store.clock()
        with self.store.tx() as con:
            for row in con.execute("SELECT * FROM events WHERE status='running' AND lease_owner=?", (self.owner,)).fetchall():
                self._take_back(con, dict(row), "stopped", now)

    def _take_back(self, con, event, how, now):
        mine = "event_id=? AND fence=?", (event["id"], event["fence"])
        update(con, "attempts", {"outcome": how, "error": detail("run_" + how), "ended_at": now}, mine[0] + " AND ended_at=0", mine[1])
        hook = con.execute("SELECT * FROM hooks WHERE id=?", (event["hook_id"],)).fetchone()
        hook = hook_from(hook) if hook else None
        config, unseen = (hook or {}).get("cfg") or {}, sent_unseen(con, event)
        actions, most = actions_of(config), retry_of(config)["max_attempts"]
        for row in deliveries_of(con, event):
            if row["status"] != "running":
                continue
            again = row["safe"] == 1 and safe_to_repeat(actions.get(row["action_id"], {}))  # both then and now
            again = again and row["tries"] < most and (not row["deadline"] or now < row["deadline"])  # that was the last send allowed
            update(con, "deliveries", {"status": "retry" if again else "unknown", "next_at": 0, "detail": detail("restarted")},
                   "event_id=? AND action_id=? AND generation=?", (event["id"], row["action_id"], event["generation"]))
            con.execute("UPDATE delivery_attempts SET ended_at=?, outcome='unknown', detail=? WHERE event_id=? AND action_id=? AND "
                        "generation=? AND ended_at=0", (now, detail("restarted"), event["id"], row["action_id"], event["generation"]))
        crashes = con.execute("SELECT COUNT(*) FROM attempts WHERE event_id=? AND outcome='lost'", (event["id"],)).fetchone()[0]
        update(con, "events", {"status": "queued", "next_at": 0, "lease_owner": "", "lease_until": 0, "fence": event["fence"] + 1},
               "id=?", (event["id"],))
        if unseen:
            event["fence"] += 1
            self._finish(con, event, hook, "unknown", now, error=detail("restarted"))
        elif crashes >= MAX_CRASHES:
            text = detail("crashes", count=crashes)
            con.execute("UPDATE deliveries SET status='failed', detail=? WHERE event_id=? AND generation=? AND status IN "
                        "('pending','retry')", (text, event["id"], event["generation"]))
            update(con, "attempts", {"outcome": "dead", "error": text}, *mine)
            event["fence"] += 1
            self._finish(con, event, hook, "dead", now, error=text)

    def renew(self, fences):
        """Keep the leases of running events; returns the ids another process took over."""
        now, lost = self.store.clock(), []
        with self.store.tx() as con:
            for event_id, fence in fences.items():
                if not con.execute("UPDATE events SET lease_until=? WHERE id=? AND fence=? AND status='running'",
                                   (now + LEASE_S, event_id, fence)).rowcount:
                    lost.append(event_id)
        return lost

    def claim(self, ai_slots, plain_slots):
        """Lease the oldest due event of each free webhook. Returns [(event id, fence, uses AI)]."""
        now, picked = self.store.clock(), []
        due = ("SELECT e.hook_id h, MIN(e.received_at) at FROM events e LEFT JOIN hooks k ON k.id=e.hook_id WHERE "
               "e.status IN ('received','queued') AND e.next_at<=? AND COALESCE(k.paused,0)=0 AND NOT EXISTS("
               "SELECT 1 FROM events r WHERE r.hook_id=e.hook_id AND r.status='running') GROUP BY e.hook_id ORDER BY at")
        if not self.store.one(due + " LIMIT 1", (now,)):
            return picked
        with self.store.tx() as con:
            for hook in con.execute(due, (now,)).fetchall():
                row = con.execute("SELECT * FROM hooks WHERE id=?", (hook["h"],)).fetchone()
                config = hook_from(row)["cfg"] if row else {}
                ai = bool(config) and uses_ai(config)
                if (ai_slots if ai else plain_slots) <= 0:
                    continue
                event = con.execute("SELECT id, fence, tries, generation FROM events WHERE hook_id=? AND status IN ('received','queued') AND "
                                    "next_at<=? ORDER BY received_at, rowid LIMIT 1", (hook["h"], now)).fetchone()
                if config is None:  # unreadable settings: wait, they may be repaired
                    update(con, "events", {"status": "queued", "next_at": now + CONFIG_RETRY_S}, "hook_id=? AND status IN "
                           "('received','queued') AND next_at<=?", (hook["h"], now))
                    continue
                fence, tries = event["fence"] + 1, max(1, event["tries"] + (not self._goes_on(con, event)))
                update(con, "events", {"status": "running", "lease_owner": self.owner, "lease_until": now + LEASE_S, "fence": fence,
                                       "tries": tries}, "id=?", (event["id"],))
                insert(con, "attempts", {"event_id": event["id"], "n": tries, "fence": fence, "worker": self.owner,
                                         "started_at": now})
                picked.append((event["id"], fence, ai))
                ai_slots, plain_slots = ai_slots - ai, plain_slots - (not ai)
        return picked

    # An event of the same webhook that runs but was not judged yet may still take a business key: the next ones wait for it.
    _JUDGING = ("EXISTS(SELECT 1 FROM events r WHERE r.hook_id=e.hook_id AND r.status='running' AND NOT EXISTS(SELECT 1 FROM "
                "deliveries d WHERE d.event_id=r.id AND d.generation=r.generation))")

    def unjudged(self, limit):
        """New events that have to wait for their turn. Whether they run at all can be said now."""
        return [r["id"] for r in self.store.rows(
            "SELECT e.id FROM events e JOIN hooks k ON k.id=e.hook_id WHERE e.status='received' AND e.next_at<=? AND k.paused=0 AND "
            f"NOT {self._JUDGING} ORDER BY e.received_at, e.rowid LIMIT ?", (self.store.clock(), limit))]

    def put_off(self, event_id):
        """It cannot be judged now, perhaps the settings are unreadable: do not look at it in every round."""
        with self.store.tx() as con:
            update(con, "events", {"next_at": self.store.clock() + CONFIG_RETRY_S}, "id=? AND status='received'", (event_id,))

    def _still_waits(self, con, event):
        return bool(con.execute(f"SELECT 1 FROM events e WHERE id=? AND fence=? AND status='received' AND NOT {self._JUDGING}",
                                (event["id"], event["fence"])).fetchone())

    @staticmethod
    def _goes_on(con, event):
        """Is this the same run going on after the owner answered? Then it is not one more try."""
        last = con.execute("SELECT outcome FROM attempts WHERE event_id=? ORDER BY fence DESC LIMIT 1", (event["id"],)).fetchone()
        if not last:
            return False
        answered = "" if last["outcome"] == "waiting" else " AND status='pending' AND approved_at>0 AND tries=0"
        return bool(con.execute(f"SELECT 1 FROM deliveries WHERE event_id=? AND generation=?{answered} LIMIT 1",
                                (event["id"], event["generation"])).fetchone())

    @staticmethod
    def _never_ran(con, event):
        """The rules turned the event away: judging it was not a run, so nothing of it is counted."""
        first = event["generation"] == 1
        con.execute("DELETE FROM attempts WHERE event_id=? AND (fence=? OR ?)", (event["id"], event["fence"], first))
        update(con, "events", {"tries": 0 if first else event["tries"] - 1}, "id=?", (event["id"],))

    def next_due(self):
        """When the next event or notice wants attention, or None."""
        row = self.store.one("SELECT MIN(t) t FROM (SELECT MIN(next_at) t FROM events WHERE status IN ('received','queued') "
                             "UNION ALL SELECT MIN(next_at) FROM notifications WHERE status='pending')")
        return row["t"]

    # ---- one run ----

    def load(self, event_id):
        event = dict(self.store.one("SELECT * FROM events WHERE id=?", (event_id,)))
        event["body"] = bytes(event["body"])
        hook = self.store.hook(event["hook_id"])
        rows = [dict(r) for r in self.store.rows("SELECT * FROM deliveries WHERE event_id=? AND generation=?",
                                                 (event_id, event["generation"]))]
        return event, hook, snapshot_of(self.store.rows, event, hook) if hook else {}, rows

    def _mine(self, con, event):
        if not con.execute("SELECT 1 FROM events WHERE id=? AND fence=? AND status='running'", (event["id"], event["fence"])).fetchone():
            raise LeaseLost(event["id"])

    def decide(self, event, hook, verdict, actions, skipped, ahead=False):
        """Save what the rules said and, when it runs, one row per action. True when there is work.
        `ahead`: the event is only judged, nobody holds it and it goes on waiting for its turn."""
        now, state = self.store.clock(), verdict["decision"]
        with self.store.tx() as con:
            if not ahead:
                self._mine(con, event)
            elif not self._still_waits(con, event):
                return False
            trace = {**json_or(event["trace"], {}), **verdict["trace"]}
            key, reasons = verdict["business_key"], list(verdict["reasons"])
            values = {"fields": dumps(verdict["fields"]), "correlation": verdict["correlation"]}
            if state == "run" and key:
                values.update(biz_key=f"{key['scope']}/{key['key']}", biz_ttl=key["ttl_s"])
                holder = claim_key(con, event["brain"], key, event["id"], event["hook_id"], now)
                if holder:
                    state, reasons = "duplicate", [f"duplicate_of:{holder}"]
                    trace["duplicate_of"] = holder
            values.update(trace=dumps(trace), reasons=json.dumps(reasons, ensure_ascii=False))
            event.update(values)
            update(con, "events", values, "id=?", (event["id"],))
            if state != "run":
                if state == "invalid":
                    notices.quarantined(con, self.pick, hook, event, reasons[0], now)
                if not ahead:
                    self._never_ran(con, event)
                self._finish(con, event, hook, state, now, error=reasons[0] if reasons else state)
                return False
            for action in actions.values():
                why = skipped.get(action["id"])
                insert(con, "deliveries", {
                    "event_id": event["id"], "action_id": action["id"], "generation": event["generation"], "kind": action["kind"],
                    "delivery_id": delivery_id(event["id"], action["id"], event["generation"]), "safe": int(safe_to_repeat(action)),
                    "status": "pending" if why is None else "cancelled", "finished_at": 0 if why is None else now,
                    "detail": "" if why is None else detail("when", reason=why),
                    "receipt": dumps({} if why is None else {"why": "when", "reason": why}), "depends": json.dumps(action["depends_on"])}, True)
            con.execute("UPDATE hooks SET runs=runs+1 WHERE id=?", (hook["id"],))
            if ahead:
                update(con, "events", {"status": "queued"}, "id=?", (event["id"],))
            update(con, "hooks", {"last_at": now} if ahead else {"last_at": now, "last_status": "running"}, "id=?", (hook["id"],))
        return True

    def ready(self, event, hook, then, busy=()):
        """Settle what cannot run, ask for approvals, and return [(row, action)] to run now. `busy` are at work already."""
        now = self.store.clock()
        with self.store.reading() as con:
            self._mine(con, event)
            run, ends = self._next(con, event, hook, then, busy, now)
        if not ends:  # nothing to write, so nobody has to wait for it. The lease is checked again before anything is sent
            return run
        with self.store.tx() as con:
            self._mine(con, event)
            run, ends = self._next(con, event, hook, then, busy, now)
            for action_id, values in ends.items():
                update(con, "deliveries", values, "event_id=? AND action_id=? AND generation=?", (event["id"], action_id, event["generation"]))
            asked = [action_id for action_id, values in ends.items() if values["status"] == "approval"]
            if asked:
                notices.approval(con, self.pick, hook, event["id"], asked, now)
        return run

    def _next(self, con, event, hook, then, busy, now):
        """([(row, action)] to run, {action id: what to write about one that cannot run}). Only reads."""
        config, run, ends = hook["cfg"], {}, {}
        rows = {r["action_id"]: r for r in deliveries_of(con, event)}

        def end(row, status, text, next_at=0, why=""):
            row["status"] = status
            ends[row["action_id"]] = {"status": status, "detail": text, "next_at": next_at, "receipt": dumps({"why": why} if why else {}),
                                      "finished_at": now if status == "cancelled" else 0}

        moved = True
        while moved:
            moved = False
            for name, row in rows.items():
                if row["status"] not in ("pending", "retry") or row["next_at"] > now or name in busy or name in run:
                    continue
                state, other = self._needs(row, rows)
                if state == "wait":
                    continue
                action, problem = merge(then, config, name)
                hours = number_of(config, "expire_after_h")
                since = max(event["received_at"], event["dispatched_at"])
                if state == "never":
                    end(row, "cancelled", detail("needs", other=other), why="needs")
                elif problem:
                    end(row, "cancelled", detail(problem))
                elif hours and not row["tries"] and not row["approved_at"] and now - since > hours * 3600:
                    end(row, "cancelled", detail("expired", hours=hours))
                elif action["approve"] and not row["approved_at"]:
                    end(row, "approval", detail("needs_approval"), now + APPROVAL_S)
                else:
                    run[name] = row, action
                moved = True
        return list(run.values()), ends

    @staticmethod
    def _needs(row, rows):
        """("go", ""), or what stands in the way: ("never", id) as soon as one of them is lost for good, else ("wait", id)."""
        waits = ""
        for link in json_or(row["depends"], []):
            other = rows.get(link["id"], {}).get("status", "cancelled")
            if other in ("failed", "dead", "cancelled"):
                return "never", link["id"]
            # "Accepted" only says the receiver took it. Work that needs it done waits until the owner has looked.
            if other not in ("completed", "silent") and not (other == "accepted" and link.get("on") == "accepted"):
                waits = waits or link["id"]
        return ("wait", waits) if waits else ("go", "")

    def dispatch(self, event, row, *, ai_config=None, request_sha=""):
        """Mark a delivery as sent, on disk, just before sending it. With `ai_config` it also takes one AI run:
        returns the time to wait for when none is left, else None."""
        now = self.store.clock()
        with self.store.tx() as con:
            self._mine(con, event)
            if ai_config is not None:
                wait = self._ai_wait(con, event["hook_id"], ai_config, now)
                if wait:
                    return wait
                insert(con, "ai_runs", {"hook_id": event["hook_id"], "event_id": event["id"], "at": now})
            self._begin(con, event, row, now, request_sha, 1)
            update(con, "deliveries", {"status": "running", "dispatched_at": now}, "event_id=? AND action_id=? AND generation=?",
                   (event["id"], row["action_id"], event["generation"]))
            con.execute("UPDATE events SET dispatched_at=? WHERE id=? AND dispatched_at=0", (now, event["id"]))
        row["sent"] = True
        return None

    def _begin(self, con, event, row, now, request_sha, maybe_acted):
        row["tries"] += 1
        row["deadline"] = row["deadline"] or now + retry_of(event["config"])["deadline_h"] * 3600
        update(con, "deliveries", {"tries": row["tries"], "deadline": row["deadline"]},
               "event_id=? AND action_id=? AND generation=?", (event["id"], row["action_id"], event["generation"]))
        insert(con, "delivery_attempts", {
            "event_id": event["id"], "action_id": row["action_id"], "generation": event["generation"], "n": row["tries"],
            "worker": self.owner, "fence": event["fence"], "started_at": now, "request_sha": request_sha, "maybe_acted": maybe_acted})

    @staticmethod
    def _ai_wait(con, hook_id, config, now):
        """0 when one more AI run is allowed, else when to look again. A webhook allowed none is stopped before it gets here."""
        most = number_of(config, "ai_per_hour")
        if not most:
            return now + 3600
        for limit, window, where, args in ((most, 3600, "hook_id=? AND ", (hook_id,)), (AI_PER_HOUR_ALL, 3600, "", ()),
                                           (number_of(config, "ai_per_day"), 86400, "hook_id=? AND ", (hook_id,))):
            row = limit and con.execute(f"SELECT at FROM ai_runs WHERE {where}at>? ORDER BY at DESC LIMIT 1 OFFSET ?",
                                        (*args, now - window, limit - 1)).fetchone()
            if row:
                return row["at"] + window + 0.001
        return 0

    def take_ai(self, hook, event_id):
        """One AI run outside a delivery (incident analysis). False when none is left."""
        now = self.store.clock()
        with self.store.tx() as con:
            if self._ai_wait(con, hook["id"], hook["cfg"], now):
                return False
            insert(con, "ai_runs", {"hook_id": hook["id"], "event_id": event_id, "at": now})
        return True

    def settle(self, event, row, action, out, last=None):
        """Record how one delivery went and plan the next try. A late answer is noted, never applied.
        `last`: (hook, settings then) when no other action is at work. If nothing follows, the event is summed up in the same
        write. Returns the status, and what `conclude` says or None."""
        now, status, text = self.store.clock(), out["status"], out.get("detail", "")
        where, key = "event_id=? AND action_id=? AND generation=?", (event["id"], row["action_id"], event["generation"])
        with self.store.tx() as con:
            try:
                self._mine(con, event)
            except LeaseLost:
                late = f"{row['action_id']}: {status} {text}"[:MAX_ERROR]
                con.execute("UPDATE attempts SET late_result=late_result || ? WHERE event_id=? AND fence=?",
                            (late + "\n", event["id"], event["fence"]))
                con.execute(f"UPDATE delivery_attempts SET detail=? WHERE {where} AND fence=?",
                            (("late answer, not applied: " + text).rstrip(": ")[:MAX_ERROR], *key, event["fence"]))
                return "late", None
            if status == "wait":  # not an attempt: nothing was tried
                update(con, "deliveries", {"status": "pending", "next_at": out["until"], "detail": text}, where, key)
                return status, self._end_with(con, event, last)
            acted, tried = int(out.get("maybe_acted", False)), not out.get("not_sent")
            if tried and not row.get("sent"):
                self._begin(con, event, row, now, "", acted)
            values = {"next_at": 0, "result": str(out.get("result") or "")[:MAX_RESULT], "receipt": dumps(out.get("receipt") or {})}
            if status == "retry":
                status, text, values = self._next_try(event, row, out, text, values, now)
            update(con, "deliveries", {**values, "status": status, "detail": text[:MAX_ERROR],
                                       "finished_at": 0 if status == "retry" else now}, where, key)
            if tried:
                con.execute("UPDATE delivery_attempts SET ended_at=?, http_status=?, outcome=?, detail=?, maybe_acted=? WHERE "
                            f"{where} AND fence=? AND n=?",
                            (now, out.get("http_status") or 0, status, text[:MAX_ERROR], acted, *key, event["fence"], row["tries"]))
            return status, self._end_with(con, event, last)

    def _end_with(self, con, event, last):
        if last and self._next(con, event, *last, (), self.store.clock()) == ([], {}):
            return self._sum_up(con, event, last[0])
        return None

    def _next_try(self, event, row, out, text, values, now):
        plan = retry_of(event["config"])
        asked = out.get("retry_after")
        if asked is None:
            delay = plan["delays_s"][min(row["tries"], len(plan["delays_s"])) - 1]
            at = now + delay * (1 + plan["jitter_ratio"] * self.rng())
        else:
            at = max(now + 1, min(now + asked, now + 86400, row["deadline"]))
        if row["tries"] >= plan["max_attempts"] or at > row["deadline"] or now >= row["deadline"]:
            text = detail("gave_up", detail=text, tries=row["tries"])
            if out.get("maybe_acted"):
                return "unknown", text, values
            return "failed", text, {**values, "receipt": dumps({**(out.get("receipt") or {}), "gave_up": True})}
        return "retry", detail("next_try", detail=text, tries=row["tries"], limit=plan["max_attempts"]), {**values, "next_at": at}

    def conclude(self, event, hook):
        """Sum up the deliveries. Returns the event's status and error."""
        with self.store.tx() as con:
            self._mine(con, event)
            return self._sum_up(con, event, hook)

    def _sum_up(self, con, event, hook):
        now = self.store.clock()
        rows = deliveries_of(con, event)
        run = "event_id=? AND fence=?", (event["id"], event["fence"])
        by_id = {r["action_id"]: r for r in rows}
        # Something approved a moment ago is due at once; what waits for a held action is not due at all.
        later = [r["next_at"] for r in rows if r["status"] in ("pending", "retry")
                 and (r["next_at"] > 0 or self._needs(r, by_id)[0] != "wait")]
        if later:
            update(con, "events", {"status": "queued", "next_at": min(later), "lease_owner": "", "lease_until": 0},
                   "id=?", (event["id"],))
            failed = "\n".join(_line(r) for r in rows if r["status"] in BAD + ("retry",))
            update(con, "attempts", {"ended_at": now, "outcome": "queued", "error": failed[:MAX_ERROR]}, *run)
            return "queued", ""
        states = {r["status"] for r in rows}
        did = [r for r in rows if r["status"] in DID]
        failed = [r for r in rows if r["status"] == "failed"]
        if "unknown" in states:
            status = "unknown"
        elif "blocked" in states:
            status = "blocked"
        elif states & {"approval", "waiting", "pending"}:  # pending: it needs something that was only accepted
            status = "waiting"
        elif failed:
            gave_up = all(json_or(r["receipt"], {}).get("gave_up") for r in failed)
            status = "dead" if gave_up else "failed"
        elif did:
            status = "silent" if all(r["status"] == "silent" for r in did) else "done"
        else:
            status = "cancelled"
        bad = [r for r in rows if r["status"] in BAD]
        result, error = sum_up(rows)
        error = error[:MAX_ERROR]
        update(con, "attempts", {"ended_at": now, "outcome": status, "error": error}, *run)
        self._finish(con, event, hook, status, now, partial=bool(did) and status in ("failed", "dead"), result=result[:MAX_RESULT], error=error,
                     waiting=[r["action_id"] for r in rows if r["status"] == "approval"], bad=bool(bad), asks=bool(states & {"waiting", "pending"}))
        return status, error

    def _finish(self, con, event, hook, status, now, *, partial=False, result="", error="", waiting=(), bad=False, asks=False):
        done = status not in UNFINISHED
        update(con, "events", {"status": status, "result": result, "error": error, "finished_at": now if done else 0,
                               "next_at": 0, "lease_owner": "", "lease_until": 0}, "id=?", (event["id"],))
        if status in BROKEN + ("cancelled",):
            release_key(con, event["id"])
        if hook:
            told = status if status != "waiting" or asks else ""  # an approval was already announced
            if status == "waiting" and bad:
                told = "failed"
            if told not in ("", "invalid"):
                notices.outcome(con, self.pick, hook, event, told, partial=partial, result=result, error=error, waiting=waiting, now=now)
            if status not in ("filtered", "invalid", "duplicate"):
                update(con, "hooks", {"last_status": status}, "id=?", (hook["id"],))
        notices.mark_told(con, event["id"], now)

    # ---- time passing ----

    def expire_approvals(self):
        """Approvals nobody answered for 14 days fail; the event is summed up again."""
        now = self.store.clock()
        sql = ("SELECT d.event_id e, d.action_id a, d.generation g FROM deliveries d JOIN events v ON v.id=d.event_id WHERE "
               "d.status='approval' AND v.status<>'running' AND CASE WHEN d.next_at>0 THEN d.next_at ELSE v.received_at+? END<=?")
        old = self.store.rows(sql, (APPROVAL_S, now))
        if old:
            with self.store.tx() as con:
                for r in old:
                    update(con, "deliveries", {"status": "failed", "detail": detail("approval_old", days=14), "next_at": 0, "finished_at": now},
                           "event_id=? AND action_id=? AND generation=? AND status='approval'", (r["e"], r["a"], r["g"]))
                    requeue(con, r["e"])


def requeue(con, event_id):
    con.execute("UPDATE events SET status='queued', next_at=0 WHERE id=? AND status<>'running'", (event_id,))


def wake_hook(con, hook_id):
    """Settings changed: blocked work and work waiting for a receiver or AI runs gets another chance now."""
    blocked = [r["id"] for r in con.execute("SELECT id FROM events WHERE hook_id=? AND status='blocked'", (hook_id,))]
    for event_id in blocked:
        con.execute("UPDATE deliveries SET status='pending', next_at=0, tries=0, deadline=0 WHERE event_id=? AND status='blocked'",
                    (event_id,))
        requeue(con, event_id)
    con.execute("UPDATE deliveries SET next_at=0 WHERE status='pending' AND event_id IN "
                "(SELECT id FROM events WHERE hook_id=? AND status='queued')", (hook_id,))
    con.execute("UPDATE events SET next_at=0 WHERE hook_id=? AND status='queued'", (hook_id,))
    return len(blocked)

