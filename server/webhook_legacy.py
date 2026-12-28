"""Bring in what earlier versions left: webhooks.json, readable secrets, and a finished rollback."""
import contextlib
import hashlib
import json
import os
import re
import time

from webhook_config import DOTS
from webhook_files import patiently, private, read_whole, write_whole
from webhook_json import dumps
from webhook_store import (
    MAX_ERROR, MAX_RESULT, ConfigError, StoreError, audit, drop_meta, get_meta, hook_from, insert, json_or, read_config, set_meta, update,
)
from webhook_vault import VaultError

LEGACY_FILE = "webhooks.json"


def simple(hook):
    """Can the old file form describe this webhook without changing what it does?"""
    cfg = hook["cfg"]
    if cfg is None or hook["paused"] or cfg.get("rules") or cfg.get("target") == "tool":
        return False
    verify = cfg.get("verify") or {}
    if isinstance(verify, dict) and verify.get("provider", "none") != "none":
        return False
    actions = cfg.get("actions") or []
    return not actions or (len(actions) == 1 and actions[0].get("kind", actions[0].get("type")) == "ai"
                           and not any(actions[0].get(k) for k in ("approve", "when", "depends_on")))


_CONFIG_KEYS = (
    "target", "workflow", "text", "level", "chat_id", "tool", "tool_args", "rules", "actions", "verify", "notify", "limits",
    "ai_per_hour", "ai_per_day", "ai_triage", "retention_days", "retry", "expire_after_h", "digest_timezone", "token_header",
)
_STATUS = {"ok": "done", "success": "done", "completed": "done", "error": "failed", "fail": "failed", "running": "unknown"}
_KNOWN_STATUS = ("done", "silent", "waiting", "blocked", "failed", "unknown", "dead", "cancelled", "filtered", "invalid", "duplicate")


def move_secrets(config, hook_id, found):
    """Replace readable secrets in a config by vault references; the first value seen for a name wins."""
    def hide(box, key, name):
        value = box.get(key)
        if isinstance(value, str) and value and value != DOTS:
            found.setdefault(name, value)
            box[key] = {"$secret": name}
            return True
        return False

    changed = False
    verify = config.get("verify")
    if isinstance(verify, dict):
        changed |= hide(verify, "secret", f"{hook_id}/verify")
        changed |= hide(verify, "previous_secret", f"{hook_id}/verify_prev")
    for action in config.get("actions") or [] if isinstance(config.get("actions"), list) else []:
        if isinstance(action, dict) and isinstance(action.get("headers"), dict):
            for header in list(action["headers"]):
                name = f"{hook_id}/a/{action.get('id', '')}/{header}"
                if not re.search(r"\s", name):
                    changed |= hide(action["headers"], header, name)
    return changed


def move_plain_secrets(store, vault):
    """Move secrets an earlier version left readable, also in old revisions and event snapshots.

    Only what a webhook is set to now goes into the vault. In old copies the readable text just disappears:
    their keys are never used again, and one of them must not replace the key in use.
    """
    found, edits = {}, []
    sources = [("hooks", "config", "SELECT rowid r, id h, config c FROM hooks"),
               ("hook_revisions", "config", "SELECT rowid r, hook_id h, config c FROM hook_revisions ORDER BY revision DESC")]
    first_time = not store.meta("secrets_moved")
    if first_time:
        sources.append(("events", "hook_snapshot", "SELECT rowid r, hook_id h, hook_snapshot c FROM events WHERE "
                        "hook_snapshot LIKE '%secret\"%' OR hook_snapshot LIKE '%\"headers\"%' ORDER BY received_at DESC"))
    for table, column, sql in sources:
        for row in store.rows(sql):
            try:
                config = read_config(row["c"])
            except ConfigError:
                continue
            if move_secrets(config, row["h"], found if table == "hooks" else {}):
                edits.append((table, column, dumps(config), row["r"]))
    if not edits:
        if first_time:
            with store.tx() as con:
                set_meta(con, "secrets_moved", "1")
        return 0
    with vault.change() as batch:
        for name, value in found.items():
            batch.put(name, value)
        batch.commit()
        store._con.execute("PRAGMA secure_delete=ON")  # overwrite the old text, not just unlink it
        with store.tx() as con:
            for table, column, text, rowid in edits:
                con.execute(f"UPDATE {table} SET {column}=? WHERE rowid=?", (text, rowid))
            set_meta(con, "secrets_moved", "1")
    store._con.execute("PRAGMA secure_delete=OFF")
    store._con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return len(edits)


def _read_file(path):
    raw = read_whole(path)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        hooks = data["hooks"] if isinstance(data, dict) else None
    except (ValueError, KeyError):
        hooks = None
    if not isinstance(hooks, list):
        raise StoreError("store_unavailable", "webhooks.json is damaged")
    return raw, [h for h in hooks if isinstance(h, dict) and isinstance(h.get("id"), str) and h["id"]]


def _num(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def earlier_runs(hook_id, brain, history):
    for i, item in enumerate(history if isinstance(history, list) else []):
        if not isinstance(item, dict):
            continue
        at, run_id = _num(item.get("at")), str(item.get("run_id") or item.get("id") or "")
        if not re.fullmatch(r"ev_[0-9a-f]{16}", run_id):
            run_id = "ev_" + hashlib.sha256(f"{hook_id}:{i}:{at}:{run_id}".encode()).hexdigest()[:16]
        status = str(item.get("status") or "").lower()
        status = _STATUS.get(status, status)
        yield {"id": run_id, "hook_id": hook_id, "brain": brain, "received_at": at, "finished_at": at, "notified_at": at or 1,
               "status": status if status in _KNOWN_STATUS else "done", "result": str(item.get("result") or "")[:MAX_RESULT],
               "error": str(item.get("error") or "")[:MAX_ERROR], "source": str(item.get("source") or "http")}


def _import_hook(con, raw, config, now, keep=None, old=None):
    hook_id, brain = raw["id"], str(raw.get("brain") or "")
    token_hash = str(raw.get("token_hash") or "").lower()
    if not token_hash and isinstance(raw.get("token"), str) and raw["token"]:
        token_hash = hashlib.sha256(raw["token"].encode()).hexdigest()
    row = {"name": str(raw.get("name") or "Webhook"), "brain": brain, "token_hash": token_hash,
           "enabled": int(raw.get("enabled", True) is not False), "updated_at": now, "runs": int(_num(raw.get("count"))),
           "last_at": _num(raw.get("last_at")), "last_status": str(raw.get("last_status") or "")}
    text = dumps(config)
    if keep is None:
        insert(con, "hooks", {"id": hook_id, **row, "config": text, "created_at": _num(raw.get("created_at")) or now, "legacy": 1})
        insert(con, "hook_revisions", {"hook_id": hook_id, "revision": 1, "config": text, "at": now, "by": "import"}, True)
    else:  # back after a rollback: what the simpler file cannot say is still in the store
        row.update(enabled=keep["enabled"], paused=keep["paused"])
        current = read_config(old["config"])
        edited = {k: raw[k] for k in ("workflow", "text", "level", "chat_id") if raw.get(k) and raw[k] != current.get(k)}
        if edited:
            row.update(config=dumps({**current, **edited}), revision=old["revision"] + 1)
            insert(con, "hook_revisions", {"hook_id": hook_id, "revision": row["revision"], "config": row["config"],
                                           "at": now, "by": "import"}, True)
        update(con, "hooks", row, "id=?", (hook_id,))
    for event in earlier_runs(hook_id, brain, raw.get("history")):
        insert(con, "events", event, or_ignore=True)
    seen = raw.get("seen_keys")
    for item in (list(seen.items()) if isinstance(seen, dict) else seen if isinstance(seen, list) else []):
        key, at = (item[0], item[1] if len(item) > 1 else now) if isinstance(item, (list, tuple)) and item else (item, now)
        if isinstance(item, dict):
            key, at = item.get("key"), item.get("at", now)
        if isinstance(key, str) and key:
            key = key if key.startswith(("h:", "p:")) else "h:" + key
            insert(con, "dedup", {"hook_id": hook_id, "idem_key": key, "created_at": max(_num(at), now - 86400),
                                  "event_id": _run_of(raw, item)}, True)


def _run_of(raw, item):
    if isinstance(item, dict) and item.get("run_id"):
        return str(item["run_id"])
    history = raw.get("history")
    latest = history[0] if isinstance(history, list) and history and isinstance(history[0], dict) else {}
    return str(latest.get("run_id") or "")


def import_file(store, vault, write_file=write_whole):
    """Take over webhooks.json exactly once. A damaged file raises: it is never read as 'no webhooks'."""
    path = os.path.join(store.folder, LEGACY_FILE)
    migrated, rolled_back = store.meta("hooks_migrated"), store.meta("rollback_state")
    try:
        found = _read_file(path)
    except StoreError:
        if migrated and not rolled_back:
            return 0  # already taken over: this file decides nothing any more
        raise
    now = store.clock()
    if found is None:
        if rolled_back:
            with store.tx() as con:
                drop_meta(con, "rollback_state")
        return 0
    raw, hooks = found
    if not migrated or rolled_back:
        backup = f"{path}.pre-triggers-{time.strftime('%Y%m%d%H%M%S', time.localtime(now))}.bak"
        write_file(backup, raw)
        private(backup)
    configs, secrets, known = {}, {}, {r["id"] for r in store.rows("SELECT id FROM hooks")}
    for hook in hooks:
        config = {k: hook[k] for k in _CONFIG_KEYS if k in hook and hook[k] is not None}
        move_secrets(config, hook["id"], {} if hook["id"] in known else secrets)  # a known webhook keeps the key it has
        configs[hook["id"]] = config
    keep = _switches(rolled_back) if rolled_back else {}
    gone = known - {h["id"] for h in hooks} if rolled_back else set()
    with vault.change() as batch:
        for name, value in secrets.items():
            batch.put(name, value)
        with contextlib.suppress(VaultError):  # a broken vault must not keep a deleted webhook alive
            for name in batch.names() if gone else ():
                if name.split("/")[0] in gone:
                    batch.drop(name)
        batch.commit()
        with store.tx() as con:
            there = {r["id"]: r for r in con.execute("SELECT id, enabled, paused, revision, config FROM hooks")}
            for hook in hooks:
                old = there.get(hook["id"])
                if get_meta(con, "deleted:" + hook["id"]) or (old and not rolled_back):
                    continue
                state = _switches_now(hook, old, keep.get(hook["id"])) if old else None
                _import_hook(con, hook, configs[hook["id"]], now, state, old)
            if rolled_back:
                for hook_id in gone & set(there):
                    remove_hook(con, hook_id, now, "deleted during rollback", keep_unknown=True)
                drop_meta(con, "rollback_state")
            set_meta(con, "hooks_migrated", str(int(now)))
            set_meta(con, "legacy_keys_imported", "1")
    patiently(os.replace, path, path + ".migrated")
    return len(hooks)


def _switches_now(raw, old, before):
    """Receiving and pausing after a rollback: what the owner chose in the old version, else what it was before."""
    before = before or {"enabled": old["enabled"], "paused": old["paused"]}
    # What the rollback itself wrote: it switches off what the old version cannot run as set.
    written = before.get("written")
    if written is None:
        written = bool(before["enabled"]) and simple(hook_from({**dict(old), "paused": before["paused"]}))
    chosen = raw.get("enabled", True) is not False
    out = {"enabled": before["enabled"], "paused": before["paused"]}
    if chosen != bool(written):
        out = {"enabled": int(chosen), "paused": 0 if chosen else before["paused"]}  # switched on by hand means: run
    if isinstance(raw.get("paused"), bool):
        out["paused"] = int(raw["paused"])
    return out


def _switches(text):
    """{hook: {enabled, paused}} from the note a rollback left, in any of the shapes it may have."""
    out = {}
    data = json_or(text, {})
    data = data.get("hooks") if isinstance(data.get("hooks"), dict) else data
    for hook_id, state in data.items():
        if isinstance(state, dict) and "enabled" in state:
            out[hook_id] = {"enabled": int(bool(state["enabled"])), "paused": int(bool(state.get("paused"))), "written": state.get("written")}
        elif isinstance(state, list) and len(state) == 2:
            out[hook_id] = {"enabled": int(bool(state[0])), "paused": int(bool(state[1]))}
    return out


def remove_hook(con, hook_id, now, why="", keep_unknown=False):
    """Delete a webhook: nothing waiting runs any more, and keys of untouched events are free again.
    `keep_unknown`: events that may have acted stay as they are, for the owner to compare."""
    from webhook_queue import cancel_hook_events
    con.execute("DELETE FROM hooks WHERE id=?", (hook_id,))
    con.execute("DELETE FROM hook_revisions WHERE hook_id=?", (hook_id,))
    drop_meta(con, *(f"{k}:{hook_id}" for k in ("digest_day", "digest_at", "digest_try", "digest_open", "inc", "qinc")))
    set_meta(con, "deleted:" + hook_id, str(int(now)))
    cancel_hook_events(con, hook_id, now, keep_unknown)
    audit(con, now, "delete_hook", hook_id, detail=why)
