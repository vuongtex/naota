"""The vault, stores and files of earlier versions, and going back."""
import base64
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

from webhook_testkit import case, raises, run
from webhook_lab import Lab, lab, raw_db
from webhook_hub import WebhookHub
from webhook_rollback import Refused, rollback
from webhook_store import SCHEMA_VERSION, TABLES, Store
from webhook_vault import ENV_KEY, Vault, VaultError

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server")


def read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8") as f:
        return json.load(f)


def everything(folder):
    """Every byte in the folder, to look for leaked secrets."""
    out = b""
    for root, _, names in os.walk(folder):
        for name in names:
            if not name.endswith(".lock"):
                with open(os.path.join(root, name), "rb") as f:
                    out += f.read()
    return out


def fill(vault, **items):
    with vault.change() as batch:
        for name, value in items.items():
            batch.put(name.replace("__", "/"), value)


# ---- the vault ----

@case("N33 L3-26")
def items_are_sealed_under_their_own_name(folder):
    vault = Vault(folder, clock=lambda: 1234.5)
    fill(vault, wh_1__verify="top-secret", wh_2__verify="other")
    data, keys = read(folder, "webhook_secrets.json"), read(folder, "webhook_keys.json")
    item = data["items"]["wh_1/verify"]
    assert data["v"] == 1 and set(item) == {"kid", "n", "c", "at"} and item["at"] == 1234
    assert len(base64.b64decode(item["n"])) == 12 and item["kid"] == keys["active"] and len(base64.b64decode(keys["keys"][keys["active"]])) == 32
    assert vault.get("wh_1/verify") == "top-secret" and b"top-secret" not in everything(folder)
    if os.name != "nt":
        assert os.stat(vault.path).st_mode & 0o777 == 0o600 and os.stat(vault.keys_path).st_mode & 0o777 == 0o600
    data["items"]["wh_2/verify"] = item
    with open(vault.path, "w") as f:
        json.dump(data, f)
    assert "wh_2/verify" in str(raises(VaultError, vault.get, "wh_2/verify"))
    for name in ("a b", "a\nb", ""):
        with vault.change() as batch:
            raises(VaultError, batch.put, name, "x")


@case("N33")
def reads_a_vault_written_by_hand(folder):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key, nonce = b"k" * 32, b"n" * 12
    b64 = lambda raw: base64.b64encode(raw).decode()  # noqa: E731
    sealed = AESGCM(key).encrypt(nonce, b"old-key", b"wh_a/verify")
    with open(os.path.join(folder, "webhook_secrets.json"), "w") as f:
        json.dump({"v": 1, "items": {"wh_a/verify": {"kid": "k1", "n": b64(nonce), "c": b64(sealed), "at": 5}}}, f)
    with open(os.path.join(folder, "webhook_keys.json"), "w") as f:
        json.dump({"active": "k1", "keys": {"k1": b64(key)}}, f)
    assert Vault(folder).get("wh_a/verify") == "old-key"


@case("N36 N37 L3-26")
def changing_and_losing_the_master_key(folder):
    vault = Vault(folder)
    assert vault.rotate() == 0
    fill(vault, a="one", b="two")
    before = read(folder, "webhook_keys.json")["active"]
    written = []

    def stops_halfway(path, data):
        written.append(path)
        if len(written) == stop:
            raise OSError("power cut")
        real(path, data)
    real, vault._write_file = vault._write_file, stops_halfway
    for stop in (1, 2, 3):
        written.clear()
        raises(OSError, vault.rotate)
        assert (Vault(folder).get("a"), Vault(folder).get("b")) == ("one", "two")
    stop = 99
    assert vault.rotate() == 2
    keys = read(folder, "webhook_keys.json")
    assert keys["active"] != before and list(keys["keys"]) == [keys["active"]] and vault.get("a") == "one"
    os.environ[ENV_KEY] = base64.b64encode(b"e" * 32).decode()
    try:
        assert ENV_KEY in str(raises(VaultError, vault.rotate))
        fill(vault, c="three")
        assert read(folder, "webhook_secrets.json")["items"]["c"]["kid"] == "env" and vault.get("a") == "one"
        os.environ[ENV_KEY] = "not base64 at all!"
        error = str(raises(VaultError, vault.get, "c"))
        assert ENV_KEY in error and "not base64 at all" not in error
    finally:
        del os.environ[ENV_KEY]
    raises(VaultError, vault.rotate)  # one item cannot be opened
    os.remove(vault.keys_path)
    raises(VaultError, vault.get, "a")
    raises(VaultError, fill, vault, d="four")  # never a new key over old items
    assert not os.path.exists(vault.keys_path)
    with open(vault.keys_path, "w") as f:
        f.write("{half")
    assert "webhook_keys.json" in str(raises(VaultError, vault.get, "a"))


@case("L3-27")
def a_failed_save_puts_the_old_secret_back(folder):
    vault = Vault(folder)
    fill(vault, a="one")
    try:
        with vault.change() as batch:
            batch.put("a", "two")
            batch.commit()
            assert Vault(folder).get("a") == "two"
            raise KeyError("the store said no")
    except KeyError:
        pass
    assert vault.get("a") == "one"


@case("L3-27 N34 N37 K8")
@lab
async def settings_and_vault_move_together(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, _ = await l.hook(verify={"provider": "github", "secret": "first-secret"})
        plain, token = await l.hook()
        name = hook + "/verify"
        r = await l.post("/webhooks/update", 409, id=hook, revision=9, verify={"provider": "github", "secret": "second-secret"})
        assert not r["ok"] and l.hub.vault.get(name) == "first-secret"
        import asyncio
        both = await asyncio.gather(*(l.http.post("/webhooks/update", json={
            "id": hook, "revision": 1, "verify": {"provider": "github", "secret": f"secret-of-{i}"}}) for i in range(4)))
        won = [i for i, r in enumerate(both) if r.status_code == 200]
        assert len(won) == 1 and l.hub.vault.get(name) == f"secret-of-{won[0]}"
        for borrowed in ({"$secret": name}, {"$secret": plain + "/verify"}):
            await l.post("/webhooks", 400, target="task", text="t", verify={"provider": "github", "secret": borrowed})
            await l.post("/webhooks/update", 400, id=plain, actions=[{"id": "a", "kind": "http", "url": "https://a.vn", "headers": {"X-K": borrowed}}])
        os.remove(l.hub.vault.keys_path)
        await l.call(plain, token)
        r = await l.call(hook, "", b"{}", 503, x_hub_signature_256="sha256=" + "0" * 64)
        assert r == {"ok": False, "error": "signature check unavailable, retry later", "code": "secret_unavailable", "retry_after": 30}


# ---- older stores ----

T, I, R = "TEXT NOT NULL DEFAULT ''", "INTEGER NOT NULL DEFAULT 0", "REAL NOT NULL DEFAULT 0"


def old_store(folder, version=2, approved=False):
    """A store as version 1 to 6 left it: fewer event columns, `branches`, duplicate keys without a prefix."""
    con = sqlite3.connect(os.path.join(folder, "webhook_events.sqlite3"))
    late = {"trace", "fields", "biz_key", "biz_ttl", "hook_rev", "headers", "verified_at", "key_version", "correlation", "provider_id",
            "generation", "size", "reasons"}
    for table in ("meta", "hooks", "hook_revisions", "events", "dedup", "receipts", "attempts"):
        columns, key = TABLES[table]
        parts = [f'"{c}" {k}' for c, k in columns if not (table == "events" and c in late)] + ([f"PRIMARY KEY ({key})"] if key else [])
        con.execute(f"CREATE TABLE {table} ({', '.join(parts)})")
    more = f", approved_at {R}" if approved else ""
    con.execute(f"CREATE TABLE branches (event_id {T}, action_id {T}, kind {T}, delivery_id {T}, status TEXT NOT NULL DEFAULT 'pending', tries {I}, "
                f"next_at {R}, dispatched_at {R}, finished_at {R}, detail {T}, result {T}{more}, PRIMARY KEY (event_id, action_id))")
    con.execute("INSERT INTO meta VALUES('schema_version',?)", (str(version),))
    config = {"target": "task", "text": "old job", "level": "full", "verify": {"provider": "github", "secret": "plain-secret-1"},
              "actions": [{"id": "crm", "type": "http_forward", "url": "https://a.vn/x", "body_mode": "raw", "retry": "safe",
                           "headers": {"X-Key": "plain-header-2"}}]}
    token = hashlib.sha256(b"old-token").hexdigest()
    con.execute("INSERT INTO hooks(id,name,token_hash,config,legacy,created_at) VALUES('wh_0123456789ab','Cũ',?,?,1,5)", (token, json.dumps(config)))
    config["verify"]["secret"] = "plain-secret-0"
    con.execute("INSERT INTO hook_revisions VALUES('wh_0123456789ab',1,?,5,'owner')", (json.dumps(config),))
    con.execute("INSERT INTO events(id,hook_id,received_at,content_type,body,body_sha,status,hook_snapshot) VALUES('ev_00112233445566ff',"
                "'wh_0123456789ab',10,'application/json',x'7b7d',?,'unknown',?)", (hashlib.sha256(b"{}").hexdigest(), json.dumps(config)))
    con.execute("INSERT INTO branches(event_id,action_id,kind,delivery_id,status) VALUES('ev_00112233445566ff','crm','http','dlv_x','unknown')")
    for key in ("don-1", "stripe:evt_1", "github:g1", "shopify:s1", "systeme_io:m1", "systemeXio:m1", "stripes"):
        con.execute("INSERT INTO dedup VALUES('wh_0123456789ab',?,'ev_00112233445566ff',10)", (key,))
    con.commit()
    con.close()


@case("N39 N35 L3-28 C2")
def an_old_store_is_upgraded_in_place():
    import tempfile
    for version in range(1, 7):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            old_store(folder, version, approved=version > 3)
            hub = WebhookHub(state_dir=lambda f=folder: f)
            store = hub.open()
            assert store.meta("schema_version") == str(SCHEMA_VERSION) and store.meta("dedup_kinds")
            for table, (columns, _) in TABLES.items():
                have = {r["name"]: r for r in store.rows(f"PRAGMA table_info({table})")}
                assert set(have) == {c for c, _ in columns}, table
            keys = {r[0] for r in store.rows("SELECT idem_key FROM dedup")}
            assert keys == {"h:don-1", "p:stripe:evt_1", "p:github:g1", "p:shopify:s1", "p:systeme_io:m1", "h:systemeXio:m1", "h:stripes"}
            row = store.one("SELECT * FROM deliveries")
            assert (row["event_id"], row["generation"], row["status"], row["receipt"], row["depends"]) == ("ev_00112233445566ff", 1, "unknown", "{}", "[]")
            assert not store.rows("SELECT 1 FROM sqlite_master WHERE name='branches'")
            event = store.one("SELECT * FROM events")
            assert event["size"] == 2 and event["generation"] == 1 and event["reasons"] == "[]"
            hook = "wh_0123456789ab"
            assert hub.vault.get(hook + "/verify") == "plain-secret-1" and hub.vault.get(hook + "/a/crm/X-Key") == "plain-header-2"
            config = store.hook(hook)["cfg"]
            assert config["verify"]["secret"] == {"$secret": hook + "/verify"}
            hub._close_store()
            bytes_left = everything(folder)
            for secret in (b"plain-secret-0", b"plain-secret-1", b"plain-header-2"):
                assert secret not in bytes_left, secret
            again = WebhookHub(state_dir=lambda f=folder: f)
            assert again.open().one("SELECT COUNT(*) FROM dedup")[0] == 7
            again._close_store()


@case("N40 N41")
def a_newer_store_is_not_marked_down(folder):
    store = Store(folder, time.time)
    store.open()
    with store.tx() as con:
        con.execute("UPDATE meta SET v='9' WHERE k='schema_version'")
    store.close()
    store = Store(folder, time.time)
    store.open()
    assert store.meta("schema_version") == "9"
    store.close()


def legacy_file(folder, **more):
    hook = {"id": "wh_aaaaaaaaaaaa", "name": "Form", "brain": "Shop", "chat_id": "77", "enabled": True,
            "token_hash": hashlib.sha256(b"old-token").hexdigest(), "target": "task", "workflow": "", "text": "Ghi đơn", "level": "auto",
            "created_at": 100.0, "count": 42, "last_at": 200.0, "last_status": "ok",
            "history": [{"run_id": "r9", "at": 200.0, "status": "ok", "result": "xong"}, {"at": 150.0, "status": "error", "error": "hỏng"}],
            "seen_keys": ["don-1", ["don-2", 199.0]], **more}
    with open(os.path.join(folder, "webhooks.json"), "w", encoding="utf-8") as f:
        json.dump({"hooks": [hook]}, f)


@case("N42 N43 N41 N16")
@lab
async def webhooks_json_is_taken_over_once(folder):
    legacy_file(folder, verify={"provider": "none", "secret": "leftover-secret"})
    async with Lab(folder, with_runner=False) as l:
        hook = (await l.get("/webhooks"))["hooks"][0]
        assert (hook["legacy"], hook["count"], hook["level"], hook["chat_id"], hook["enabled"]) == (True, 42, "auto", "77", True)
        assert [h["status"] for h in hook["history"]] == ["done", "failed"] and hook["history"][0]["at"] == 200.0
        r = await l.http.post("/hooks/wh_aaaaaaaaaaaa?token=old-token", content="{}")
        assert r.status_code == 202
        for key in ("don-1", "don-2"):
            assert (await l.call(hook["id"], "old-token", key=key, status=200))["duplicate"]
        names = os.listdir(folder)
        assert "webhooks.json" not in names and "webhooks.json.migrated" in names
        assert any(re.fullmatch(r"webhooks\.json\.pre-triggers-\d{14}\.bak", n) for n in names)
        assert l.hub.store.meta("hooks_migrated") and l.hub.store.meta("legacy_keys_imported")
        assert l.hub.vault.get("wh_aaaaaaaaaaaa/verify") == "leftover-secret"
        assert "leftover-secret" not in l.sql("SELECT config FROM hook_revisions")[0][0]
        await l.post("/webhooks/delete", id=hook["id"])
        assert l.hub.store.meta("deleted:" + hook["id"])
    legacy_file(folder)
    async with Lab(folder, with_runner=False) as l:
        assert not (await l.get("/webhooks"))["hooks"]  # deleted stays deleted


@case("N44")
@lab
async def a_damaged_file_is_not_an_empty_list(folder):
    path = os.path.join(folder, "webhooks.json")
    with open(path, "w") as f:
        f.write('{"hooks":[{"id":')
    async with Lab(folder, with_runner=False) as l:
        assert (await l.call("wh_aaaaaaaaaaaa", "old-token", status=503))["code"] == "store_unavailable"
        assert (await l.get("/webhooks", 503))["ok"] is False
        assert os.path.exists(path)
        legacy_file(folder)
        assert (await l.call("wh_aaaaaaaaaaaa", "old-token"))["accepted"]


# ---- going back ----

async def _busy_shop(l):
    simple, token = await l.hook(name="Đơn giản", chat_id="5")
    await l.run(simple, token, key="don-1")
    held, _ = await l.hook(name="held")
    await l.post("/webhooks/pause", id=held, paused=True)
    ids = {"simple": simple, "held": held}
    for name, more in {"rules": {"rules": {"filter": {"path": "$.a", "op": "exists"}}}, "signed": {"verify": {"provider": "github", "secret": "s" * 8}},
                       "tool": {"target": "tool", "tool": "add_row"}, "approve": {"actions": [{"id": "ai", "kind": "ai", "approve": True}]},
                       "http": {"actions": [{"id": "a", "kind": "http", "url": "https://a.vn/x"}]}, "off": {}}.items():
        ids[name], _ = await l.hook(name=name, **more)
    await l.post("/webhooks/update", id=ids["off"], enabled=False)
    await l.post("/webhooks/pause", id=simple, paused=True)
    await l.call(simple, token, {"con": "cho"})
    return ids, token


def cli(folder, *flags):
    return subprocess.run([sys.executable, "-B", os.path.join(SERVER, "webhook_rollback.py"), "--state-dir", folder, *flags],
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          capture_output=True, text=True, timeout=60)


@case("N45 N46 N47 N48 N49 N50")
@lab
async def back_and_forth_again(folder):
    async with Lab(folder) as l:
        ids, token = await _busy_shop(l)
        done = cli(folder)
        assert done.returncode == 2 and done.stderr.startswith("refused:")  # the server is running
        with l.hub.store.tx() as con:  # as if it was waiting when the owner switched pausing off
            con.execute("UPDATE hooks SET paused=0 WHERE id=?", (ids["simple"],))
            con.execute("UPDATE events SET status='waiting' WHERE status='received'")
    before = {n: os.path.getsize(os.path.join(folder, n)) for n in os.listdir(folder)}
    assert cli(folder, "--check").returncode == 0
    assert before == {n: os.path.getsize(os.path.join(folder, n)) for n in os.listdir(folder)}
    done = cli(folder)
    assert done.returncode == 0, done.stderr
    names = os.listdir(folder)
    assert any(re.fullmatch(r"webhook_events\.backup-\d{8}-\d{6}\.sqlite3", n) for n in names)
    away = next(n for n in names if re.fullmatch(r"webhook_rollback-\d{8}-\d{6}", n))
    with open(os.path.join(folder, away, "backlog.jsonl"), encoding="utf-8") as f:
        lines = [json.loads(line) for line in f]
    assert len(lines) == 1 and json.loads(lines[0]["body"]) == {"con": "cho"} and os.path.exists(os.path.join(folder, away, "report.txt"))
    hooks = {h["id"]: h for h in read(folder, "webhooks.json")["hooks"]}
    assert {n for n, i in ids.items() if hooks[i]["enabled"]} == {"simple"}
    old = hooks[ids["simple"]]
    assert old["token_hash"] == hashlib.sha256(token.encode()).hexdigest() and old["count"] == 1 and old["chat_id"] == "5"
    assert old["history"][-1]["status"] == "done" and old["history"][-1]["at"] > 0 and old["seen_keys"] == ["don-1"]
    con = raw_db(folder)
    assert [r[0] for r in con.execute("SELECT status FROM events ORDER BY received_at")] == ["done", "unknown"]
    con.close()
    again = cli(folder)
    assert again.returncode == 2 and "refused:" in again.stderr
    assert cli(folder, "--check", "--force").returncode == 0
    # while the older version ran, the owner deleted one webhook and changed a text
    data = {"hooks": [dict(h, text="Việc mới") if h["id"] == ids["simple"] else h for h in hooks.values() if h["id"] != ids["http"]]}
    with open(os.path.join(folder, "webhooks.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)
    async with Lab(folder, with_runner=False) as l:
        now = {h["id"]: h for h in (await l.get("/webhooks"))["hooks"]}
        assert ids["http"] not in now
        assert {n: now[i]["enabled"] for n, i in ids.items() if i in now} == {
            "simple": True, "held": True, "rules": True, "signed": True, "tool": True, "approve": True, "off": False}
        assert now[ids["held"]]["paused"] and now[ids["simple"]]["text"] == "Việc mới"
        assert now[ids["rules"]]["rules"] and now[ids["signed"]]["verify"]["provider"] == "github"
        assert not l.hub.store.meta("rollback_state") and l.hub.store.meta("rolled_back_at")
    assert rollback(folder)  # after coming back, going back is possible again
    error = raises(Refused, rollback, folder)
    assert "already" in str(error)


@case("N50")
def nothing_to_roll_back(folder):
    done = cli(folder)
    assert done.returncode == 2 and done.stderr.startswith("refused:")


@case("N32 N51")
@lab
async def tokens_are_shown_once_and_never_kept(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook(verify={"provider": "github", "secret": "sign-secret-9"}, actions=[
            {"id": "crm", "kind": "http", "url": "https://a.vn/x", "headers": {"X-Key": "head-secret-9"}}])
        assert l.sql("SELECT token_hash FROM hooks")[0][0] == hashlib.sha256(token.encode()).hexdigest()
        shown = json.dumps([await l.get("/webhooks"), await l.get("/webhooks/audit"),
                            await l.post("/webhooks/simulate", id=hook, payload={})])
        for secret in (token, "sign-secret-9", "head-secret-9"):
            assert secret not in shown and secret.encode() not in everything(folder)
        fresh = (await l.post("/webhooks/rotate", id=hook))["token"]
        assert fresh != token


if __name__ == "__main__":
    run()
