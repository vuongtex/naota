import hashlib
import threading
import time
from types import SimpleNamespace

from account_room import START, Clock, env, folder, lines, load, request, run, state_files

import login_sessions
from login_sessions import LoginSessions
from security_log import SecurityLog

HOUR, DAY = 3600, 86400


def new(place=None, clock=None, **more):
    place, clock = place or folder(), clock or Clock()
    return LoginSessions(place, clock=clock, **more), clock, place


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def test_H1_thirty_days_from_last_use():
    box, clock, place = new()
    token = box.open("203.0.113.1", "curl/8", remember=True)
    assert not box.renew(token)  # just opened: no new cookie yet
    for day in range(1, 29):
        clock.now = START + day * DAY
        assert box.alive(token)
        box.touch(token)
        assert box.renew(token)
    box.flush()
    box, clock, _ = new(place, clock)
    clock.now = START + 39 * DAY
    assert box.alive(token) and box.renew(token)
    clock.now += 30 * DAY - 1
    assert box.alive(token)
    clock.now += 1
    assert not box.alive(token) and not box.renew(token) and box.devices() == []


def test_H2_not_remembered():
    box, clock, place = new()
    token = box.open()
    clock.now += 2 * HOUR
    box.touch(token)
    clock.now += 4 * HOUR - 1
    assert box.alive(token) and not box.renew(token) and not box.remembers(token)
    clock.now += 1
    assert not box.alive(token)
    token = box.open()
    opened = clock.now
    while clock.now < opened + DAY - 60:
        clock.now += 60
        box.touch(token)
    box.renew(token)
    assert box.alive(token)
    clock.now += 60
    assert not box.alive(token)
    other = box.open()
    assert load(place / ".sessions_meta.json")[digest(other)]["remember"] is False
    assert not new(place, clock)[0].remembers(other)


def test_H2_details_written_before_the_session():
    box, _, place = new()
    order, real = [], state_files.write_json
    state_files.write_json = lambda path, value: order.append(path.name) or real(path, value)
    try:
        box.open()
    finally:
        state_files.write_json = real
    assert order == [".sessions_meta.json", ".sessions.json"]


def test_L3_1_password_change():
    box, clock, _ = new()
    for remember in (True, False):
        mine, other = box.open(remember=remember), box.open(remember=True)
        clock.now += 2 * HOUR
        fresh = box.after_password_change(mine)
        assert box.alive(fresh) and not box.alive(mine) and not box.alive(other)
        assert box.remembers(fresh) is remember
        assert box.devices(fresh)[0]["created"] == clock.now - 2 * HOUR
    clock.now += 4 * HOUR
    assert not box.alive(fresh)
    assert not box.remembers(box.after_password_change("unknown"))


def test_H3_files_and_damage():
    box, clock, place = new()
    a, b, c = (box.open(remember=True) for _ in range(3))
    stored = load(place / ".sessions.json")
    assert set(stored) == {digest(a), digest(b), digest(c)} and a not in (place / ".sessions.json").read_text()
    stored[digest(b)] = "broken"
    stored["x" * 64] = True
    state_files.write_json(place / ".sessions.json", stored)
    (place / ".sessions_meta.json").write_text("{oops", encoding="utf-8")
    again = new(place, clock)[0]
    assert again.alive(a) and again.alive(c) and not again.alive(b) and again.remembers(a)
    (place / ".sessions.json").write_text("[[[", encoding="utf-8")
    assert new(place, clock)[0].devices() == []


def test_H3_unreadable_file_is_not_replaced():
    box, clock, place = new()
    token = box.open(remember=True)
    real = state_files.read_json
    state_files.read_json = lambda path: (_ for _ in ()).throw(PermissionError())
    try:
        late, _, _ = new(place, clock)
        second = late.open(remember=True)
        assert digest(token) in load(place / ".sessions.json") and late.alive(second)
    finally:
        state_files.read_json = real
    late.flush()
    assert late.alive(token) and late.alive(second) and len(load(place / ".sessions.json")) == 2


def test_L3_2_sign_in_is_logged():
    clock, place = Clock(), folder()
    log = SecurityLog(place, clock)
    box, _, _ = new(place, clock, log=log)
    for peer in ("203.0.113.1", "203.0.113.9", "198.51.100.1"):
        assert box.alive(box.open_after_login(request(peer, user_agent="curl/8"), "vuong", "password+2fa", True))
    rows = lines(place / "security_log.jsonl")
    assert [r["event"] for r in rows] == ["login_ok", "login_ok", "login_new_network"]
    assert rows[2]["user"] == "vuong" and rows[2]["detail"] == "password+2fa" and rows[2]["ua"] == "curl/8"


def test_full_disk_still_signs_in():
    clock, place = Clock(), folder()
    log = SecurityLog(place, clock)
    box, _, _ = new(place, clock, log=log)
    old = box.open_after_login(request(), "a", "password", True)
    real = state_files.write_whole, state_files.append_line

    def full(*args):
        raise OSError(28, "no space")
    state_files.write_whole = state_files.append_line = full
    try:
        fresh = box.open_after_login(request("198.51.100.1"), "a", "password", True)
        assert box.alive(fresh) and new(place, clock)[0].alive(old)
    finally:
        state_files.write_whole, state_files.append_line = real
    box.flush()
    assert new(place, clock)[0].alive(fresh)
    box._log = None
    assert box.alive(box.open_after_login(request(), "a", "password"))


def test_H4_H5_ending():
    box, clock, place = new()
    a, b, c, d = (box.open(remember=True) for _ in range(4))
    ids = {digest(t)[:16]: t for t in (a, b, c, d)}
    clock.now += DAY
    assert box.end(a) == 1 and not box.alive(a) and box.end(a) == 0
    box.touch(a)
    assert not box.renew(a) and not box.alive(a)  # nothing brings it back
    assert box.end_id(digest(b)[:16]) == 1 and not box.alive(b)
    for wrong in ("", digest(c)[:8], digest(c)[:15], digest(c), "0" * 16):
        assert box.end_id(wrong) == 0
    assert box.count_others(c) == 1 and box.end_others(c) == 1 and box.alive(c) and not box.alive(d)
    assert set(load(place / ".sessions.json")) == {digest(c)} and len(ids) == 4
    assert box.end_all() == 1 and load(place / ".sessions.json") == {}


def test_H7_asks_about_tampering_without_looping():
    calls = []

    def tampered():
        calls.append(1)
        box.alive(second)
        box.end_all()
        return True
    box, _, _ = new(changed_outside=tampered)
    token, second = box.open(remember=True), box.open(remember=True)
    assert not box.alive(token) and calls == [1]
    box, _, _ = new(changed_outside=lambda: 1 / 0)
    assert not box.alive(box.open(remember=True))  # cannot tell: closed


def test_H8_H9_device_list():
    box, clock, place = new()
    a = box.open("203.0.113.1", "A" * 300, True)
    clock.now += 60
    b = box.open("203.0.113.2", "B", False)
    clock.now += 60
    c = box.open("203.0.113.3", "C", True)
    clock.now += 60
    box.touch(a, "198.51.100.9")
    before = (place / ".sessions.json").stat().st_mtime_ns
    box.renew(a)
    rows = box.devices(b)
    assert [r["id"] for r in rows] == [digest(t)[:16] for t in (b, a, c)]
    assert [r["current"] for r in rows] == [True, False, False] and [r["remember"] for r in rows] == [False, True, True]
    assert rows[1] == {"id": digest(a)[:16], "current": False, "created": START, "last": START + 180, "remember": True,
                       "ip": "203.0.113.1", "last_ip": "198.51.100.9", "ua": "A" * 200}
    clock.now += DAY
    box.touch(a)
    box.renew(a)
    assert box.devices()[0]["created"] == START and len(box.devices()) == 2  # b ran out
    assert (place / ".sessions.json").stat().st_mtime_ns == before  # no request waited for the disk
    box.flush()
    assert new(place, clock)[0].devices()[0]["created"] == START
    assert box.live_keys() == {digest(a), digest(c)}


def test_old_forms_of_the_file():
    place, old = folder(), "Q" * 43
    state_files.write_json(place / ".sessions.json", ["cu-thiet-bi-1", 5])
    box, clock, _ = new(place)
    assert box.alive("cu-thiet-bi-1") and box.remembers("cu-thiet-bi-1")
    assert "cu-thiet-bi-1" not in (place / ".sessions.json").read_text(encoding="utf-8")
    assert "cu-thiet-bi-1" not in (place / ".sessions_meta.json").read_text(encoding="utf-8")
    state_files.write_json(place / ".sessions.json", {old: START - 5, digest("t"): START - 9})
    state_files.write_json(place / ".sessions_meta.json", {
        old: {"ip": "1.1.1.1", "remember": False}, digest("t"): {"last": START - 1}, "0" * 64: {"ip": "x"}})
    box = new(place, clock)[0]
    assert box.alive(old) and not box.remembers(old) and box.alive("t")
    assert box.devices()[1]["created"] == START - 5 and box.devices()[0]["last"] == START - 1
    assert old not in (place / ".sessions.json").read_text() + (place / ".sessions_meta.json").read_text()


def test_nothing_from_the_file_opens_the_door():
    box, _, _ = new()
    token = box.open(remember=True)
    for fake in ("", None, digest(token), digest(token)[:16], digest(token)[:24]):
        assert not box.alive(fake) and not box.renew(fake) and box.end(fake) == 0
    assert box.alive(token)


def test_quick_with_hundreds_of_sessions_and_threads():
    box, _, _ = new()
    real, state_files.write_json = state_files.write_json, lambda *a: None
    tokens = [box.open(remember=True) for _ in range(400)]
    state_files.write_json = real
    bad = []

    def work():
        for token in tokens:
            box.touch(token)
            if not box.alive(token):
                bad.append(token)
    start = time.perf_counter()
    work()
    assert (time.perf_counter() - start) / 400 < 0.001
    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not bad


class Reply:
    def set_cookie(self, name, value, **more):
        self.cookie = (name, value, more)

    def delete_cookie(self, name, **more):
        self.gone = (name, more)


def test_H6_cookie():
    settings = {"domain": {"custom": "shop.vn"}}
    box, _, _ = new(read_settings=lambda: settings)
    stay, leave, reply = box.open(remember=True), box.open(), Reply()

    def secure(**headers):
        box.set_cookie(reply, request(**headers), stay)
        return reply.cookie[2]["secure"]
    assert not secure(host="1.2.3.4:7790", x_forwarded_proto="https") and not secure(host="evil-shop.vn")
    assert not secure(host="shop.vn:7790") and not secure()
    assert secure(host="Shop.vn") and secure(host="shop.vn:443")
    assert reply.cookie[:2] == ("naota_session", stay)
    more = reply.cookie[2]
    assert more["max_age"] == 30 * DAY and more["httponly"] and more["samesite"] == "lax" and more["path"] == "/"
    box.set_cookie(reply, request(), leave)
    assert reply.cookie[2]["max_age"] is None
    for value, wanted in (("1", True), ("true", True), ("YES", True), ("on", True), ("0", False), ("", False)):
        with env(NAOTA_SECURE_COOKIE=value):
            assert secure() is wanted
    settings.clear()
    box.clear_cookie(reply, request(host="shop.vn"))
    assert reply.gone[0] == "naota_session" and not reply.gone[1]["secure"]


def test_H13_who_counts_as_a_browser():
    needed = SimpleNamespace(yes=True)
    box, _, _ = new(login_required=lambda: needed.yes)
    token = box.open()
    assert box.from_browser(request(cookies={"naota_session": token}))
    assert not box.from_browser(request(authorization="Bearer nts_x"))
    needed.yes = False
    assert box.from_browser(request())
    assert login_sessions.SAVE_DELAY <= 180


run(globals())
