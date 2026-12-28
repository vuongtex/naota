"""Go back to the version before the event store. Run by hand while the server is off.

    python server/webhook_rollback.py --state-dir <folder> [--check] [--force]
"""
import argparse
import base64
import contextlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from webhook_files import FileLock, private, write_whole  # noqa: E402
from webhook_json import dumps  # noqa: E402
from webhook_legacy import simple  # noqa: E402
from webhook_store import DB_NAME, UNFINISHED, hook_from, json_or, marks, set_meta  # noqa: E402

SERVER_SLOTS = 16  # servers that may share one state folder
_TEXT = ("target", "workflow", "text", "level", "chat_id")


class Refused(Exception):
    pass


def slot_path(folder, slot):
    return os.path.join(folder, f"webhook_server-{slot}.lock")


def server_running(folder):
    """The system drops a dead process's lock, so a held one means a live server."""
    for slot in range(SERVER_SLOTS):
        lock = FileLock(slot_path(folder, slot))
        if os.path.exists(lock.path):
            if not lock.try_acquire(create=False):
                return True
            lock.release()
    return False


def _export_hook(con, hook):
    history = [{"run_id": r["id"], "at": r["received_at"], "status": r["status"], "result": r["result"], "error": r["error"]}
               for r in con.execute("SELECT * FROM events WHERE hook_id=? AND status NOT IN ('filtered','duplicate','invalid') "
                                    "ORDER BY received_at DESC LIMIT 20", (hook["id"],))]
    seen = [r["idem_key"][2:] for r in con.execute(
        "SELECT idem_key FROM dedup WHERE hook_id=? AND idem_key LIKE 'h:%' ORDER BY created_at DESC LIMIT 2000", (hook["id"],))]
    cfg = hook["cfg"] or {}
    return {"id": hook["id"], "name": hook["name"], "brain": hook["brain"], "enabled": bool(hook["enabled"]) and simple(hook),
            "token_hash": hook["token_hash"], **{k: cfg.get(k) or "" for k in _TEXT}, "created_at": hook["created_at"],
            "count": hook["runs"], "last_at": hook["last_at"], "last_status": hook["last_status"], "history": history,
            "seen_keys": seen}


def _backlog(con):
    for row in con.execute(f"SELECT * FROM events WHERE status IN ({marks(UNFINISHED)}) ORDER BY received_at", UNFINISHED):
        body = bytes(row["body"])
        try:
            data = {"body": body.decode("utf-8")}
        except UnicodeDecodeError:
            data = {"body_base64": base64.b64encode(body).decode()}
        yield {"id": row["id"], "hook_id": row["hook_id"], "received_at": row["received_at"], "status": row["status"],
               "content_type": row["content_type"], "headers": json_or(row["headers"], {}), **data}


def rollback(state_dir, check=False, force=False, now=None):
    """Do it, or with `check` only say what would happen. Returns the report lines."""
    now = time.time() if now is None else now
    path = os.path.join(state_dir, DB_NAME)
    if not os.path.exists(path):
        raise Refused("there is no event store in this folder")
    if server_running(state_dir) and not force:
        raise Refused("the server is still using the store, stop it first")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        # Look at a copy: even reading a WAL database in place would touch files beside it.
        for tail in ("", "-wal"):
            if os.path.exists(path + tail):
                shutil.copyfile(path + tail, os.path.join(temp, DB_NAME + tail))
        with contextlib.closing(sqlite3.connect(os.path.join(temp, DB_NAME), isolation_level=None)) as con:
            con.row_factory = sqlite3.Row
            _refuse(con, now, force)
            hooks = [hook_from(r) for r in con.execute("SELECT * FROM hooks ORDER BY created_at, id")]
            exported = [_export_hook(con, h) for h in hooks]
            waiting = list(_backlog(con))
    lines = [f"webhooks: {len(hooks)}", f"unfinished events set to unknown: {len(waiting)}"]
    lines += [f"switched off, the old version cannot run it as set: {h['id']} {h['name']}"
              for h, e in zip(hooks, exported) if h["enabled"] and not e["enabled"]]
    if check:
        return lines
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    with contextlib.closing(sqlite3.connect(path, isolation_level=None, timeout=5)) as con:
        con.row_factory = sqlite3.Row
        backup = os.path.join(state_dir, f"webhook_events.backup-{stamp}.sqlite3")
        os.close(os.open(backup, os.O_CREAT | os.O_RDWR, 0o600))
        with contextlib.closing(sqlite3.connect(backup)) as copy:
            con.backup(copy)
        folder = os.path.join(state_dir, f"webhook_rollback-{stamp}")
        os.makedirs(folder, mode=0o700, exist_ok=True)
        write_whole(os.path.join(folder, "backlog.jsonl"), "".join(dumps(row) + "\n" for row in waiting))
        lines += [f"copy of the store: {backup}", f"unfinished events: {os.path.join(folder, 'backlog.jsonl')}"]
        write_whole(os.path.join(folder, "report.txt"), "\n".join(lines) + "\n")
        target = os.path.join(state_dir, "webhooks.json")
        if os.path.exists(target):
            shutil.copyfile(target, os.path.join(folder, "webhooks.json.before"))
            private(os.path.join(folder, "webhooks.json.before"))
        write_whole(target, json.dumps({"hooks": exported}, ensure_ascii=False, indent=2))
        con.execute("BEGIN IMMEDIATE")
        con.execute(f"UPDATE events SET status='unknown', error='rolled back before it finished', lease_owner='', lease_until=0, "
                    f"fence=fence+1 WHERE status IN ({marks(UNFINISHED)})", UNFINISHED)
        con.execute("UPDATE deliveries SET status='unknown' WHERE status='running'")
        set_meta(con, "rollback_state", json.dumps(
            {h["id"]: {"enabled": bool(h["enabled"]), "paused": bool(h["paused"]), "written": e["enabled"]} for h, e in zip(hooks, exported)}))
        set_meta(con, "rolled_back_at", str(int(now)))
        con.execute("COMMIT")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return lines


def _refuse(con, now, force):
    try:
        if con.execute("SELECT 1 FROM meta WHERE k='rollback_state'").fetchone() and not force:
            raise Refused("already rolled back, start the newer version once before doing it again")
        if con.execute("SELECT 1 FROM events WHERE status='running' AND lease_until>?", (now,)).fetchone() and not force:
            raise Refused("an event is still running, stop the server and wait a minute")
    except sqlite3.Error as error:
        raise Refused(f"the store cannot be read ({type(error).__name__})") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Go back to the version before the webhook event store.")
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--check", action="store_true", help="only say what would happen")
    parser.add_argument("--force", action="store_true", help="do it even when it would be refused")
    options = parser.parse_args(argv)
    try:
        lines = rollback(options.state_dir, options.check, options.force)
    except (Refused, OSError, sqlite3.Error) as error:
        print(f"refused: {error}".encode("ascii", "replace").decode(), file=sys.stderr)
        return 2
    print("\n".join(lines).encode("ascii", "replace").decode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
