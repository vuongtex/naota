import hashlib
import threading
import time

from account_room import START, Clock, folder, lines, load, refused, request, run, state_files

import api_keys
from api_keys import ApiKeys, opens, raw_key


def new(place=None):
    clock, place = Clock(), place or folder()
    return ApiKeys(place, clock=clock), clock, place


def bearer(raw, peer="203.0.113.10"):
    return request(peer, authorization=f"Bearer {raw}")


def test_H1_shown_once_only_hash_kept():
    keys, _, place = new()
    made = keys.create("máy kho " + "x" * 90, "chat")
    raw = made["token"]
    stored = load(place / ".api_tokens.json")[0]
    assert raw.startswith("nts_") and len(raw) >= 47 and raw[4:].replace("-", "a").replace("_", "a").isalnum()
    assert stored == {"id": made["id"], "name": made["name"], "scope": "chat", "prefix": raw[:12],
                      "hash": hashlib.sha256(raw.encode()).hexdigest(), "created_at": START, "last_used_at": 0}
    assert len(made["name"]) == 60 and len(made["id"]) == 16 and made["id"][:4] == "tok_"
    assert "hash" not in made and "hash" not in keys.list()[0] and "token" not in keys.list()[0]
    assert raw not in (place / ".api_tokens.json").read_text(encoding="utf-8")
    assert keys.create("  ")["name"] and keys.create("a")["scope"] == "full"


def test_H2_scopes():
    for path, chat, sync in (("/chat", 1, 0), ("/chat/jobs/9", 1, 0), ("/chatbots", 0, 0), ("/sessions", 1, 0),
                             ("/version", 1, 0), ("/health", 1, 0), ("/settings", 0, 0), ("/", 0, 0),
                             ("/chat/external", 1, 1), ("/chat/external/x", 1, 0), ("/chat/../settings", 0, 0)):
        assert opens("full", path) and opens("chat", path) == bool(chat) and opens("sync", path) == bool(sync), path


def test_L3_1_unknown_scope_refused():
    keys, _, place = new()
    for scope in ("read", "FULL", "", None):
        refused(lambda: keys.create("x", scope), 400, "bad_scope")
    assert keys.list() == [] and not (place / ".api_tokens.json").exists()


def old_file(place):
    def one(raw, **more):
        return {"id": f"tok_{raw}", "name": "máy kho", "hash": hashlib.sha256(raw.encode()).hexdigest(),
                "prefix": raw[:12], "created_at": 1760000000, "last_used_at": 0, **more}
    rows = [one("nts_abc"), "junk", one("nts_odd", scope="read"), one("nts_empty", scope=""),
            one("nts_null", scope=None), {"name": "no hash"}]
    state_files.write_json(place / ".api_tokens.json", rows)


def test_L3_2_stored_scopes_from_old_versions():
    place = folder()
    old_file(place)
    keys, clock, _ = new(place)
    assert keys.check("nts_abc", "/anything")["scope"] == "full"
    for raw in ("nts_odd", "nts_empty", "nts_null"):
        assert keys.check(raw, "/chat") is None and keys.check(raw) is None
    assert keys.list()[0]["last_used_at"] == START
    keys.flush()
    kept = load(place / ".api_tokens.json")
    assert kept[0]["last_used_at"] == START and "scope" not in kept[0] and kept[2]["scope"] == "" and len(kept) == 5


def test_H3_revoke_at_once():
    keys, _, place = new()
    made = keys.create("a")
    assert keys.check(made["token"], "/settings")
    assert keys.revoke(made["id"]) and not keys.revoke(made["id"]) and not keys.revoke("")
    assert keys.check(made["token"], "/settings") is None
    assert ApiKeys(place).check(made["token"]) is None


def test_H5_header():
    for header in ("Bearer nts_a", "bearer nts_a", "  BEARER   nts_a  "):
        assert raw_key(request(authorization=header)) == "nts_a"
    for header in ("", "Basic nts_a", "nts_a", "Bearer"):
        assert raw_key(request(authorization=header)) == ""
    keys, _, place = new()
    made = keys.create("a")
    assert keys.check(load(place / ".api_tokens.json")[0]["hash"]) is None  # the stolen file
    assert keys.check(made["token"][4:]) is None and keys.check(None) is None and keys.check("") is None


def test_H6_brake_on_guessing():
    keys, clock, place = new()
    good = keys.create("a")["token"]
    for _ in range(9):
        assert keys.check_request(bearer("nts_wrong0123456789"), "/chat") is None
    assert keys.check_request(bearer(good), "/chat")
    assert keys.check_request(request(), "/chat") is None  # no token: not a try
    clock.now += 299
    assert keys.check_request(bearer(good), "/chat")
    keys.check_request(bearer("nts_wrong0123456789"), "/chat")  # the tenth, still inside 5 minutes
    hashed, real = [], api_keys._digest
    api_keys._digest = lambda raw: hashed.append(raw) or real(raw)
    try:
        assert keys.check_request(bearer(good), "/chat") is None and hashed == []
        clock.now += 899
        assert keys.check_request(bearer(good), "/chat") is None
        assert keys.check_request(bearer(good, "198.51.100.1"), "/chat")
        clock.now += 1
        assert keys.check_request(bearer(good), "/chat")
    finally:
        api_keys._digest = real
    keys.flush()
    audit = lines(place / "auth_audit.jsonl")
    assert [a["fails"] for a in audit] == list(range(1, 11))
    assert audit[0] == {"ts": START, "ip": "203.0.113.10", "prefix": "nts_wrong012", "fails": 1}


def test_H6_window_slides_and_scope_counts():
    keys, clock, _ = new()
    chat, good = keys.create("a", "chat")["token"], keys.create("b")["token"]
    for _ in range(12):
        keys.check_request(bearer("nts_wrong"), "/chat")
        clock.now += 40  # never ten inside five minutes
    assert keys.check_request(bearer(good), "/chat")
    clock.now += 900
    for _ in range(10):
        keys.check_request(bearer(chat), "/settings")
    assert keys.check_request(bearer(good), "/chat") is None


def test_A1_another_door_shares_the_count():
    keys, clock, place = new()
    good = keys.create("a")["token"]
    for _ in range(9):
        keys.note_wrong("203.0.113.10", "ntb_other_0123456789")
    assert not keys.is_paused("203.0.113.10") and keys.check_request(bearer(good), "/chat")
    keys.note_wrong("::ffff:203.0.113.10", None)  # the same address, spelled the other way
    assert keys.is_paused("203.0.113.10") and keys.check_request(bearer(good), "/chat") is None
    assert not keys.is_paused("198.51.100.1") and not keys.is_paused("") and not keys.is_paused(None)
    for _ in range(10):
        keys.check_request(bearer("nts_wrong", "198.51.100.1"), "/chat")
    assert keys.is_paused("198.51.100.1")  # and the other way round
    clock.now += 600
    keys.note_wrong("203.0.113.10", "ntb_x")  # a try during the pause must not end it
    assert keys.is_paused("203.0.113.10") and len(keys._wrong["203.0.113.10"]) == 10
    clock.now += 899
    assert keys.is_paused("203.0.113.10") and not keys.is_paused("198.51.100.1")
    clock.now += 1
    assert not keys.is_paused("203.0.113.10")
    keys.flush()
    audit = lines(place / "auth_audit.jsonl")
    assert audit[0] == {"ts": START, "ip": "203.0.113.10", "prefix": "ntb_other_01", "fails": 1}
    assert audit[9]["fails"] == 10 and audit[9]["prefix"] == "" and audit[-1]["fails"] == 1


def test_A1_from_many_threads():
    keys, _, place = new()

    def door(n):
        for _ in range(9):
            keys.note_wrong(f"9.9.9.{n}", "x")
            keys.is_paused("9.9.9.0")
    threads = [threading.Thread(target=door, args=(n,)) for n in (0, 0, 1, 2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert [keys.is_paused(f"9.9.9.{n}") for n in range(3)] == [True, False, False]
    keys.flush()
    assert len(lines(place / "auth_audit.jsonl")) == 36


def test_L3_3_table_stays_small():
    keys, _, _ = new()
    good = keys.create("a")["token"]
    for _ in range(10):
        keys.check_request(bearer("nts_wrong"), "/chat")
    keys._write_audit = lambda: None
    for n in range(12000):
        keys.check_request(bearer("nts_wrong", f"9.{n >> 16}.{n >> 8 & 255}.{n & 255}"), "/chat")
    assert len(keys._wrong) <= api_keys.TRACKED_ADDRESSES and len(keys._unwritten) <= api_keys.TRACKED_ADDRESSES
    assert keys.check_request(bearer(good), "/chat") is None  # the paused one is remembered


def test_H7_request_knows_its_token():
    keys, _, _ = new()
    made, req = keys.create("a"), None
    req = bearer(made["token"])
    assert "hash" not in keys.check_request(req, "/chat") and req.state.api_token_id == made["id"]
    bad = bearer("nts_no")
    keys.check_request(bad, "/chat")
    assert not hasattr(bad.state, "api_token_id")


def test_L3_4_many_at_once():
    keys, _, place = new()
    keys._clock = time.time
    used = [keys.create(f"script {i}")["token"] for i in range(3)]
    old = [keys.create(f"old {i}") for i in range(10)]
    stop, misses, fresh = threading.Event(), [], []

    def script(raw):
        while not stop.is_set():
            if keys.check(raw, "/chat") is None:
                misses.append(raw)
    threads = [threading.Thread(target=script, args=(raw,)) for raw in used]
    [t.start() for t in threads]
    for key in old:
        keys.revoke(key["id"])
        fresh.append(keys.create("new"))
        keys._save()
    stop.set()
    [t.join() for t in threads]
    again = ApiKeys(place)
    assert not misses and len(again.list()) == 13
    assert all(again.check(raw) for raw in used + [k["token"] for k in fresh])
    assert not any(again.check(k["token"]) for k in old)


def test_L3_4_missed_read_never_overwrites():
    place = folder()
    old_file(place)
    before = (place / ".api_tokens.json").read_bytes()
    keys, _, _ = new(place)
    real, state_files.read_json = state_files.read_json, lambda path: (_ for _ in ()).throw(PermissionError())
    try:
        assert keys.check_request(bearer("nts_abc"), "/x") is None and keys._wrong == {}
        try:
            keys.create("x")
            raise AssertionError("created over an unread file")
        except PermissionError:
            pass
        assert (place / ".api_tokens.json").read_bytes() == before
    finally:
        state_files.read_json = real
    assert keys.check("nts_abc")
    (place / ".api_tokens.json").write_text('[{"id": "tok', encoding="utf-8")
    damaged, _, _ = new(place)
    assert damaged.list() == [] and damaged.create("x")
    assert any(p.read_text(encoding="utf-8") == '[{"id": "tok' for p in place.glob(".api_tokens.json.damaged*"))


def test_full_disk():
    keys, _, place = new()
    kept = keys.create("kept")
    real = state_files.write_whole

    def full(path, text):
        raise OSError(28, "no space")
    state_files.write_whole = full
    try:
        for action in (lambda: keys.create("x"), lambda: keys.revoke(kept["id"])):
            try:
                action()
                raise AssertionError("claimed to be saved")
            except OSError:
                pass
        assert keys.check(kept["token"]) is None and keys.list() == []  # revoked all the same
    finally:
        state_files.write_whole = real
    keys.flush()
    assert load(place / ".api_tokens.json") == []


def test_quick_and_last_use_reaches_disk_in_a_minute():
    keys, _, _ = new()
    raws = [keys.create(str(n))["token"] for n in range(50)]
    start = time.perf_counter()
    for raw in raws:
        keys.check(raw, "/chat")
    assert time.perf_counter() - start < 1.0  # all 50, on a busy CI machine; 0.1 ms each on a quiet one
    assert api_keys.SAVE_DELAY + 2.5 < 60 and keys._later._timer.daemon


def test_whole_or_nothing_and_held_file():
    place = folder()
    target = place / "f.json"
    state_files.write_json(target, [1])
    real, tries = state_files.os.replace, []

    def held(a, b):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError()
        return real(a, b)
    state_files.os.replace = held
    try:
        state_files.write_json(target, [2])
        state_files.os.replace = lambda a, b: (_ for _ in ()).throw(OSError(28, "full"))
        try:
            state_files.write_json(target, [3])
        except OSError:
            pass
    finally:
        state_files.os.replace = real
    assert load(target) == [2] and [p.name for p in place.iterdir()] == ["f.json"]


run(globals())
