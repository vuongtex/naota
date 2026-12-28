"""Read the event log: lists, one event in full, export, health; and the regular cleaning."""
import csv
import io
import re
import time

from webhook_config import number_of
from webhook_json import MISSING, BodyError, body_kind, dumps, parse_body
from webhook_legacy import earlier_runs
from webhook_masking import Masker, mask_scalar_text
from webhook_queue import clip
from webhook_store import (
    BROKEN, CLOSED, DEDUP_KEEP_S, DELIVERY_STATES, KEPT_SQL, NEEDS_YOU, RAN_SQL, UNFINISHED, forget_events, is_pruned, json_or, marks,
)
from webhook_template import data_text

DAY = 86400
BODY_KEEP_S = 7 * DAY  # imposed
AUDIT_KEEP_S = 365 * DAY  # imposed
NOTICE_KEEP_S = 30 * DAY
MAX_ROWS_PER_HOOK = 20000
MAX_PAYLOAD_TEXT = 64000  # imposed
EXPORT_PAGE = 5  # rows of 2 MB stay under 40 MB of memory
_RAN = ("done", "silent", "failed", "dead", "cancelled") + NEEDS_YOU  # imposed: what counts for the processing time
SAMPLE = 1825  # 1.96² × 0.05 × 0.95 / 0.01²: the time called p95 lies between the real p94 and p96, 19 times out of 20
HOLD_S = 0.05  # how long a cleaning step may hold the write lock: at 20 events a second at most one sender meets it
STEP_MOST = 500  # values in one statement; old SQLite takes 999
ERRORS_SHOWN = 100  # as many as the longest page of events
_STATES = {"received": "processing", "queued": "processing", "running": "processing", "filtered": "ignored",
           "duplicate": "ignored", "invalid": "quarantined", "waiting": "waiting", "blocked": "waiting", "unknown": "waiting",
           "done": "done", "silent": "done", "failed": "failed", "dead": "failed", "cancelled": "cancelled"}
CSV_COLUMNS = ("id hook_id received_at state status tries idem_key key_kind biz_key source correlation finished_at result error "
               "reasons branches fields trace").split()


def event_state(status, delivery_statuses):
    if status in ("failed", "dead") and {"completed", "accepted", "silent"} & set(delivery_statuses):
        return "partial_failed"
    return _STATES.get(status, "processing")


def sender_key(idem):
    """(key as the sender wrote it, who chose it)."""
    if idem.startswith("p:"):
        return idem.split(":", 2)[-1], "provider"
    return (idem[2:], "sender") if idem.startswith("h:") else (idem, "sender" if idem else "")


def _doc(body, content_type):
    try:
        return parse_body(bytes(body), content_type)
    except BodyError:
        return MISSING


def _mapping(store, cache, hook_id, revision):
    """Where the fields of an event came from: its rules at the time."""
    if (hook_id, revision) not in cache:
        row = store.one("SELECT config FROM hook_revisions WHERE hook_id=? AND revision=?", (hook_id, revision))
        rules = json_or(row["config"], {}).get("rules") if row else {}
        cache[(hook_id, revision)] = rules if isinstance(rules, dict) else {}
    return cache[(hook_id, revision)]


def _error(row, reasons):
    """Events turned away by a version that kept only the reasons still show why."""
    return row["error"] or (str(reasons[0]) if reasons and row["status"] in ("filtered", "duplicate", "invalid") else "")


def _receipt(text):
    """What the receiver answered, without the notes the runner keeps beside it."""
    receipt = json_or(text, {})
    return {k: v for k, v in receipt.items() if k not in ("gave_up", "why", "reason")} if isinstance(receipt, dict) else {}


# An event that waits for the owner is not finished, but its last run is: that is the time shown.
_FINISHED = (f"CASE WHEN finished_at=0 AND status IN ({', '.join(repr(s) for s in NEEDS_YOU)}) THEN COALESCE("
             "(SELECT MAX(ended_at) FROM attempts a WHERE a.event_id=events.id), 0) ELSE finished_at END AS shown_end")


def _notice_kind(kind):
    """"result" and "quarantined" are what versions before called a message about one event."""
    return "event" if kind in ("result", "quarantined") else kind


def _deliveries(store, ids):
    out = {i: [] for i in ids}
    if ids:
        for r in store.rows(f"SELECT d.* FROM deliveries d JOIN events e ON e.id=d.event_id AND e.generation=d.generation WHERE "
                            f"d.event_id IN ({marks(ids)}) ORDER BY d.rowid", ids):
            out[r["event_id"]].append(r)
    return out


_LIST = (f"{_FINISHED}, id, hook_id, brain, received_at, status, tries, idem_key, biz_key, source, reasons, result, error, "
         "rowid AS r")


def _item(row, deliveries):
    (key, _), reasons, text = sender_key(row["idem_key"]), json_or(row["reasons"], []), Masker().text
    return {"id": row["id"], "hook_id": row["hook_id"], "brain": row["brain"], "received_at": row["received_at"],
            "status": row["status"], "state": event_state(row["status"], [d["status"] for d in deliveries]), "tries": row["tries"],
            "idem_key": text(key), "biz_key": row["biz_key"], "source": row["source"], "reasons": reasons,
            "result": text(row["result"]), "error": text(_error(row, reasons)), "finished_at": row["shown_end"],
            "deliveries": [{"action_id": d["action_id"], "state": DELIVERY_STATES.get(d["status"], "pending")}
                           for d in sorted(deliveries, key=lambda d: d["action_id"])]}


def _filters(hook="", brain="", since=None, until=None):
    where, args = [], []
    for sql, value in (("hook_id=?", hook), ("brain=?", brain), ("received_at>=?", since), ("received_at<=?", until)):
        if value not in (None, ""):
            where.append(sql)
            args.append(value)
    return where, args


def list_events(store, *, hook="", brain="", status="", q="", since=None, until=None, limit=20, before=""):
    where, args = _filters(hook, brain, since, until)
    if status:
        words = [s.strip() for s in status.split(",") if s.strip()]
        asked = [w for w in words if w in _STATES] + (list(NEEDS_YOU) if "needs_you" in words else [])
        parts = [f"status IN ({marks(asked)})"] if asked else []
        parts += [RAN_SQL] if "ran" in words else []
        where.append("(" + " OR ".join(parts or ["0"]) + ")")
        args += asked
    if q:
        # One lookup per index: joined by OR, SQLite reads the whole table instead.
        where.append("rowid IN (SELECT rowid FROM events WHERE correlation<>'' AND correlation=?"
                     " UNION SELECT rowid FROM events WHERE idem_key<>'' AND idem_key IN (?,?,?)"
                     " UNION SELECT rowid FROM events WHERE provider_id<>'' AND provider_id=?"
                     " UNION SELECT rowid FROM events WHERE id=?)")
        args += [q, q, "h:" + q, "p:" + q, q, q]
    if before:
        at, _, rowid = before.partition("_")
        where.append("(received_at<? OR (received_at=? AND rowid<?))")
        args += [float(at), float(at), int(rowid)]
    clause = " WHERE " + " AND ".join(where) if where else ""
    rows = store.rows(f"SELECT {_LIST} FROM events{clause} ORDER BY received_at DESC, rowid DESC LIMIT ?", (*args, limit + 1))
    page = rows[:limit]
    linked = _deliveries(store, [r["id"] for r in page])
    return {"items": [_item(r, linked[r["id"]]) for r in page],
            "next": f"{page[-1]['received_at']!r}_{page[-1]['r']}" if len(rows) > limit else ""}


def history(store, hook, limit=20):
    """The newest events of a webhook, without those turned away at the door."""
    hook_id = hook["id"]
    rows = store.rows(f"SELECT {_LIST} FROM events WHERE hook_id=? AND {KEPT_SQL} ORDER BY received_at DESC, rowid DESC LIMIT ?",
                      (hook_id, limit))
    linked, out = _deliveries(store, [r["id"] for r in rows]), []
    for row in rows:
        item = _item(row, linked[row["id"]])
        out.append({"run_id": row["id"], "at": row["received_at"], "status": row["status"], "state": item["state"],
                    "result": (item["result"] or item["error"])[:300]})
    return out or _older_history(hook, limit)


def _older_history(hook, limit):
    """The runs a version before kept in the settings of the webhook."""
    text, out = Masker().text, []
    for row in earlier_runs(hook["id"], hook["brain"], (hook["cfg"] or {}).get("history")):
        out.append({"run_id": row["id"], "at": row["received_at"], "status": row["status"], "state": event_state(row["status"], []),
                    "result": text(row["result"] or row["error"])[:300]})
    return sorted(out, key=lambda r: -r["at"])[:limit]


def _is_json(row, doc):
    return doc is not MISSING and body_kind(row["content_type"], bytes(row["body"])) == "json"


def _export_body(row, raw, masker):
    """The body in one line of an export: JSON stays JSON, so a program reads it without unpacking text."""
    doc = MISSING if is_pruned(bytes(row["body"]), row["body_sha"]) else _doc(row["body"], row["content_type"])
    if _is_json(row, doc):
        return doc if raw else masker.document(doc)
    return bytes(row["body"]).decode("utf-8", "replace") if raw else payload_text(row, False, masker)


def payload_text(row, raw, masker):
    """The body for reading: indented JSON, one line per cell of a form, at most 64000 characters."""
    body = bytes(row["body"])
    if is_pruned(body, row["body_sha"]):
        return ""
    doc = _doc(body, row["content_type"])
    kind = body_kind(row["content_type"], body)
    if raw:
        return data_text(doc, body, kind, 2)[:MAX_PAYLOAD_TEXT]
    if doc is MISSING or kind == "text":
        return mask_scalar_text(body.decode("utf-8", "replace")) if body else ""
    return dumps(masker.document(doc), indent=2, spaced=True)[:MAX_PAYLOAD_TEXT]


def _timeline(row, trace, receipts, first, tries, branches, notices, ruled):
    """`first` is when the event was judged, `ruled` whether the webhook had rules then."""
    out = [{"at": row["received_at"], "step": "received",
            "detail": f"{row['size']} bytes, {row['content_type'] or 'no type'}, source {row['source']}"}]

    def add(at, step, text):
        out.append({"at": at or row["received_at"], "step": step, "detail": text})

    for r in receipts:
        if r["result"] == "duplicate":
            add(r["at"], "duplicate_delivery", "duplicate")
    if row["verified_at"]:
        block = trace.get("event") or trace.get("verify") or {}  # the second: as an older version kept it
        add(row["verified_at"], "verified", f"{block.get('provider', '')} key {row['key_version']}".strip())
    reasons = json_or(row["reasons"], [])
    if ruled and "parse" in trace:
        add(first, "parsed", trace["parse"])
    if "filter" in trace:
        # Quarantine may also come from the steps after the filter; then the filter itself was met.
        refused = not branches and (row["status"] == "filtered" or row["status"] == "invalid" and bool(
            {"quantifier_required", "evaluation_error"} & set(map(str, reasons))))
        unmet = dict.fromkeys(str(leaf.get("code") or leaf.get("path", "")) for leaf in trace["filter"] if not leaf.get("pass"))
        add(first, "filter", ", ".join(unmet) if refused else "matched")
    for status, step in (("filtered", "ignored"), ("duplicate", "duplicate"), ("invalid", "quarantined")):
        if row["status"] == status:
            add(first, step, ", ".join(reasons))
    for t in tries:
        add(t["started_at"], "dispatch", f"{t['action_id']} attempt {t['n']}" + (f" (generation {t['generation']})" if t["generation"] > 1 else ""))
        if t["ended_at"]:
            code = f" HTTP {t['http_status']}" if t["http_status"] else ""
            add(t["ended_at"], "attempt", f"{t['action_id']}: {DELIVERY_STATES.get(t['outcome'], 'pending')}{code}"
                + (f" ({t['detail']})" if t["detail"] else ""))
    for b in branches:
        if b["receipt"]:
            add(b["finished_at"] or b["dispatched_at"], "receipt", f"{b['action_id']}: {clip(dumps(b['receipt'], spaced=True))}")
    if row["finished_at"] and row["status"] not in ("filtered", "duplicate", "invalid"):  # those have their reason above
        add(row["finished_at"], "result", event_state(row["status"], [b["status"] for b in branches]))
    for n in notices:
        add(n["sent_at"] or n["created_at"], "notice", f"{n['kind']}: {n['status']}")
    order = {step: i for i, step in enumerate("received duplicate_delivery verified parsed filter ignored duplicate quarantined dispatch "
                                              "attempt receipt result notice".split())}
    return sorted(out, key=lambda s: (s["at"], order[s["step"]]))


def get_event(store, event_id, raw=False):
    row = store.one(f"SELECT *, {_FINISHED}, rowid AS r FROM events WHERE id=?", (event_id,))
    if not row:
        return None
    row = dict(row)
    row["finished_at"] = row["shown_end"]
    rules = _mapping(store, {}, row["hook_id"], row["hook_rev"])
    masker, reasons = Masker(), json_or(row["reasons"], [])
    say = str if raw else masker.text
    row["result"], row["error"] = say(row["result"]), say(_error(row, reasons))
    current, older = [], {}
    for d in store.rows("SELECT * FROM deliveries WHERE event_id=? ORDER BY generation, rowid", (event_id,)):
        receipt = _receipt(d["receipt"])
        branch = {"action_id": d["action_id"], "kind": d["kind"], "status": d["status"], "state": DELIVERY_STATES.get(d["status"], "pending"),
                  "detail": say(d["detail"]), "receipt": receipt if raw else masker.receipt(receipt), "delivery_id": d["delivery_id"],
                  "result": say(d["result"]), "tries": d["tries"], "next_at": d["next_at"],
                  "dispatched_at": d["dispatched_at"], "finished_at": d["finished_at"], "approved_at": d["approved_at"]}
        current.append(branch) if d["generation"] == row["generation"] else older.setdefault(d["generation"], []).append(branch)
    runs = [dict(r) for r in store.rows("SELECT n, started_at, ended_at, outcome, error, late_result FROM attempts WHERE event_id=? ORDER BY fence",
                                        (event_id,))]
    tries = [dict(r) for r in store.rows(
        "SELECT action_id, generation, n, started_at, ended_at, http_status, outcome, detail, maybe_acted FROM delivery_attempts "
        "WHERE event_id=? ORDER BY started_at, rowid", (event_id,))]
    first = runs[0]["started_at"] if runs else row["finished_at"] or row["received_at"]
    for r in runs:
        # After a stop or a crash the event went back to the queue; the words kept in the store only count crashes.
        r["outcome"] = "queued" if r["outcome"].startswith("lost") or r["outcome"] in ("stopped", "put off") else r["outcome"]
        r["late_result"], r["error"] = say(r["late_result"]), say(r["error"])
    for t in tries:
        t["detail"] = say(t["detail"])
    receipts = [dict(r) for r in store.rows("SELECT at, result, source FROM receipts WHERE event_id=? ORDER BY id LIMIT 200", (event_id,))]
    for r in receipts:
        r["result"] = "accepted" if r["result"] == "received" else r["result"]
    notices = [dict(r) for r in store.rows("SELECT kind, status, tries, created_at, sent_at, error FROM notifications WHERE event_id=? "
                                           "ORDER BY id", (event_id,))]
    for n in notices:
        n["kind"] = _notice_kind(n["kind"])
    trace, fields = json_or(row["trace"], {}), json_or(row["fields"], {})
    key, key_kind = sender_key(row["idem_key"])
    correlation = row["correlation"] if raw or not rules.get("correlation") else masker.at_path(rules["correlation"], row["correlation"])
    return {
        **{k: row[k] for k in ("id", "hook_id", "brain", "received_at", "status", "tries", "biz_key", "source", "result", "error",
                               "finished_at", "content_type", "generation", "key_version", "verified_at", "size")},
        "state": event_state(row["status"], [b["status"] for b in current]), "idem_key": say(key), "key_kind": key_kind,
        "reasons": reasons, "deliveries": [{"action_id": b["action_id"], "state": b["state"]} for b in sorted(current, key=lambda b: b["action_id"])],
        "correlation": say(str(correlation)), "revision": row["hook_rev"], "payload": payload_text(row, raw, masker), "masked": not raw,
        "body_pruned": is_pruned(row["body"], row["body_sha"]),
        "timeline": _timeline(row, trace, receipts, first, tries, current, notices, bool(rules)), "branches": current, "attempts": runs,
        "receipts": receipts, "delivery_attempts": tries, "notices": notices,
        "older_generations": [{"generation": g, "branches": b} for g, b in sorted(older.items())],
        "fields": fields if raw else masker.fields(fields), "trace": trace,
        "headers": {k: say(v) for k, v in json_or(row["headers"], {}).items()}}


# ---- export ----

def _cell(value):
    """A spreadsheet must never run what a stranger sent."""
    if value is None or isinstance(value, (int, float)):
        return value
    text = value if isinstance(value, str) else dumps(value)
    return "'" + text if re.match(r"[\s\x00\ufeff]*[=+\-@]", text) else text


def export_page(store, after, *, hook="", brain="", since=None, until=None, body=False, raw=False):
    """(rows as dicts, cursor for the next page or None). Oldest first."""
    where, args = _filters(hook, brain, since, until)
    if after:
        where.append("(received_at>? OR (received_at=? AND rowid>?))")
        args += [after[0], after[0], after[1]]
    clause = " WHERE " + " AND ".join(where) if where else ""
    rows = store.rows(f"SELECT *, {_FINISHED}, rowid AS r FROM events{clause} ORDER BY received_at, rowid LIMIT ?", (*args, EXPORT_PAGE))
    linked, cache, out = _deliveries(store, [r["id"] for r in rows]), {}, []
    for row in rows:
        rules = _mapping(store, cache, row["hook_id"], row["hook_rev"])
        masker, reasons = Masker(), json_or(row["reasons"], [])
        say = str if raw else masker.text
        key, key_kind = sender_key(row["idem_key"])
        fields, linked_rows = json_or(row["fields"], {}), linked[row["id"]]
        correlation = row["correlation"] if raw or not rules.get("correlation") else masker.at_path(rules["correlation"], row["correlation"])
        line = {
            "id": row["id"], "hook_id": row["hook_id"], "brain": row["brain"], "received_at": row["received_at"],
            "state": event_state(row["status"], [d["status"] for d in linked_rows]), "status": row["status"], "tries": row["tries"],
            "idem_key": say(key), "key_kind": key_kind, "biz_key": row["biz_key"], "source": row["source"], "correlation": say(str(correlation)),
            "finished_at": row["shown_end"], "result": say(row["result"]), "error": say(_error(row, reasons)),
            "reasons": reasons,
            "branches": [{"action_id": d["action_id"], "kind": d["kind"], "state": DELIVERY_STATES.get(d["status"], "pending"),
                          "status": d["status"], "detail": say(d["detail"]), "tries": d["tries"]} for d in linked_rows],
            "fields": fields if raw else masker.fields(fields), "trace": json_or(row["trace"], {})}
        if body:
            line["payload"] = _export_body(row, raw, masker)
        out.append(line)
    return out, (rows[-1]["received_at"], rows[-1]["r"]) if len(rows) == EXPORT_PAGE else None


def _csv_row(row):
    """A person reads this one: each action as `crm=succeeded`, and no time where nothing has run."""
    return {**row, "finished_at": row["finished_at"] or None,
            "branches": "; ".join(f"{b['action_id']}={b['state']}" for b in sorted(row["branches"], key=lambda b: b["action_id"]))}


def export_lines(rows, form, body, first):
    if form == "jsonl":
        return "".join(dumps(r) + "\n" for r in rows)
    columns, out = CSV_COLUMNS + (["payload"] if body else []), io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    if first:
        writer.writerow(columns)
    writer.writerows([_cell(r[c]) for c in columns] for r in map(_csv_row, rows))
    return out.getvalue()


# ---- health ----

def _percentile(values, share):
    values = sorted(values)
    return round(values[min(len(values) - 1, int(len(values) * share))], 3) if values else None


def health(store, hook, now, ack_ms):
    since, mine, args = now - DAY, " AND hook_id=?" if hook else "", (hook,) if hook else ()
    counts = {r["status"]: r["n"] for r in store.rows(
        f"SELECT status, COUNT(*) n FROM events WHERE received_at>?{mine} GROUP BY status", (since, *args))}
    open_now = store.one(f"SELECT COUNT(*) n, MIN(received_at) t FROM events WHERE status IN ({marks(UNFINISHED)}){mine}", (*UNFINISHED, *args))
    came = {r["result"]: r["n"] for r in store.rows(f"SELECT result, COUNT(*) n FROM receipts WHERE at>?{mine} GROUP BY result", (since, *args))}
    # What waits for the owner took until its last run ended. Both halves are read from an index: the column lies behind the
    # body in a row, so reading it there would load every body.
    took = [r[0] for r in store.rows(
        f"SELECT finished_at-received_at took, finished_at t FROM events WHERE finished_at>? AND status IN ({marks(_RAN)}){mine} UNION ALL "
        "SELECT t-at, t FROM (SELECT received_at at, (SELECT MAX(ended_at) FROM attempts a WHERE a.event_id=events.id) t FROM events "
        f"WHERE finished_at=0 AND status IN ({marks(NEEDS_YOU)}){mine}) WHERE t>? ORDER BY t DESC LIMIT {SAMPLE}",
        (since, *_RAN, *args, *NEEDS_YOU, *args, since))]
    acks = [ms for at, hook_id, ms in list(ack_ms) if at > since and (not hook or hook_id == hook)]
    room = store.room()
    join = "FROM deliveries d JOIN events e ON e.id=d.event_id AND e.generation=d.generation WHERE"
    of = mine.replace("hook_id", "e.hook_id")
    parts = store.rows(f"SELECT d.action_id, d.kind, d.status, COUNT(*) n {join} e.received_at>? AND d.status IN "
                       f"('failed','dead','unknown','blocked','retry'){of} GROUP BY d.action_id, d.kind, d.status", (since, *args))
    total = lambda *names: sum(r["n"] for r in parts if r["status"] in names)  # noqa: E731
    errors = {}
    for r in parts:
        if r["status"] != "retry":
            errors[(r["action_id"], r["kind"])] = errors.get((r["action_id"], r["kind"]), 0) + r["n"]
    worst = sorted(errors.items(), key=lambda e: (-e[1], e[0]))[:ERRORS_SHOWN]
    return {
        "window_s": DAY, "received": sum(counts.values()), "ignored": counts.get("filtered", 0), "quarantined": counts.get("invalid", 0),
        "matched": sum(n for s, n in counts.items() if s not in ("filtered", "invalid", "duplicate", "received")),
        "duplicate_deliveries": came.get("duplicate", 0), "duplicate_business": counts.get("duplicate", 0),
        "backlog": open_now["n"], "oldest_open_age_s": None if open_now["t"] is None else max(0, now - open_now["t"]),
        "processing_p50_s": _percentile(took, 0.5), "processing_p95_s": _percentile(took, 0.95),
        "retry_wait": total("retry"), "dead": total("failed", "dead"), "unknown": total("unknown"), "blocked": total("blocked"),
        "ai_calls": store.one(f"SELECT COUNT(*) n FROM ai_runs WHERE at>?{mine}", (since, *args))["n"],
        "errors_by_target": [{"action_id": action, "kind": kind, "n": n} for (action, kind), n in worst],
        "sql_busy": store.busy_count, **{k: room[k] for k in ("db_bytes", "wal_bytes", "used", "cap", "disk_free", "reserve", "level")},
        "ack_p50_ms": _percentile(acks, 0.5), "ack_p95_ms": _percentile(acks, 0.95)}


def audit_rows(store, hook, limit):
    clause, args = (" WHERE hook_id=?", (hook,)) if hook else ("", ())
    return [dict(r) for r in store.rows(f"SELECT at, action, hook_id, event_id, detail FROM audit{clause} ORDER BY id DESC LIMIT ?",
                                        (*args, limit))]


# ---- cleaning ----

_QUIET = ("notified_at>0 AND NOT EXISTS(SELECT 1 FROM notifications n WHERE n.event_id=events.id AND n.status='pending') AND NOT EXISTS("
          "SELECT 1 FROM deliveries d WHERE d.event_id=events.id AND d.status IN ('approval','running'))")


def _rounds(store, sql, args, act):
    """Work in small transactions, so senders are never kept waiting by the cleaning."""
    step = 1  # a slow disk is found out with one row, not with hundreds
    while ids := [r[0] for r in store.rows(f"{sql} LIMIT {step}", args)]:
        with store.tx() as con:
            started = time.perf_counter()  # waiting for the lock is not holding it
            act(con, ids)
        if len(ids) < step:
            return
        fitting = int(step * HOLD_S / max(time.perf_counter() - started, 1e-6))
        step = max(1, min(2 * step, fitting, STEP_MOST))


def clean(store, now):
    """The only thing that deletes on a schedule. Counts and limits live in receipts and ai_runs, so they never jump back."""
    def empty(con, ids):
        con.execute(f"UPDATE events SET body=x'' WHERE id IN ({marks(ids)})", ids)

    closed = f"status IN ({marks(CLOSED)})"
    for hook in store.hooks():
        keep = number_of(hook["cfg"] or {}, "retention_days") * DAY
        for group in (CLOSED, ("invalid",)):  # each with its own share: filtered events never push out quarantined ones
            mine, args = f"hook_id=? AND status IN ({marks(group)})", (hook["id"], *group)
            _rounds(store, f"SELECT id FROM events WHERE {mine} AND finished_at<? AND {_QUIET}", (*args, now - keep), forget_events)
            edge = store.one(f"SELECT received_at t FROM events WHERE {mine} ORDER BY received_at DESC LIMIT 1 OFFSET ?",
                             (*args, MAX_ROWS_PER_HOOK - 1))
            if edge:  # today's rows stay: the health page counts them
                _rounds(store, f"SELECT id FROM events WHERE {mine} AND received_at<? AND {_QUIET}",
                        (*args, min(edge["t"], now - DAY)), forget_events)
    _rounds(store, f"SELECT id FROM events WHERE hook_id NOT IN (SELECT id FROM hooks) AND status IN ({marks(CLOSED + BROKEN)}) AND "
            f"finished_at<? AND {_QUIET}", (*CLOSED, *BROKEN, now - 30 * DAY), forget_events)
    _rounds(store, f"SELECT id FROM events WHERE {closed} AND finished_at<? AND length(body)>0 AND {_QUIET}",
            (*CLOSED, now - BODY_KEEP_S), empty)
    with store.tx() as con:
        con.execute("DELETE FROM dedup WHERE created_at<? AND created_at>0", (now - DEDUP_KEEP_S,))
        con.execute("DELETE FROM receipts WHERE at<? AND event_id NOT IN (SELECT id FROM events)", (now - DEDUP_KEEP_S,))
        con.execute("DELETE FROM ai_runs WHERE at<?", (now - 2 * DAY,))
        con.execute("DELETE FROM audit WHERE at<?", (now - AUDIT_KEEP_S,))
        con.execute("DELETE FROM notifications WHERE status<>'pending' AND created_at<?", (now - NOTICE_KEEP_S,))
        con.execute(f"DELETE FROM biz_keys WHERE expires_at<? AND event_id NOT IN (SELECT id FROM events WHERE status IN ({marks(UNFINISHED)}))",
                    (now, *UNFINISHED))
        con.execute("DELETE FROM breakers WHERE updated_at<?", (now - 30 * DAY,))

