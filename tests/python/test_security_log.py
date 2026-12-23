import threading
from pathlib import Path

from account_room import ROOT, START, Clock, env, folder, lines, load, request, run, state_files

import client_address
import security_log
from security_log import SecurityLog, alert_text, device_name


def new(clock=None):
    place = folder()
    return SecurityLog(place, clock or Clock()), place


def test_H1_fields_limits_and_one_line():
    log, place = new()
    log.record("login_fail", ip="203.0.113.1", ua='x\n{"event":"login_ok"}\u2028' + "u" * 400,
               user="n" * 200, detail="d" * 900, source="s" * 99)
    log.record("e" * 90)
    raw = (place / "security_log.jsonl").read_bytes()
    assert raw.count(b"\n") == 2 and len(raw.decode().splitlines()) == 2
    one, two = lines(place / "security_log.jsonl")
    assert one["ts"] == START and one["level"] == "warn" and one["ip"] == "203.0.113.1"
    assert [len(one[k]) for k in ("ua", "user", "detail", "source")] == [200, 80, 300, 40]
    assert set(two) == {"ts", "event", "level"} and len(two["event"]) == 40


def test_H3_never_raises():
    log = SecurityLog(folder() / "no" / "such" / "folder")
    log.record("password_changed", ip=object(), user=5)
    assert len(log.take_alerts()) == 1  # a full disk does not silence the alarm
    log.record_request(None, "login_ok")


def test_H4_rotation_keeps_one_megabyte():
    log, place = new()
    line = {"n": 0, "pad": "x" * 1000}
    for name, at in (("security_log.jsonl", 1), ("security_log.1.jsonl", 0)):
        text = "".join(state_files.json.dumps({"ts": at, "event": f"e{at}", **line}) + "\n" for _ in range(1050))
        (place / name).write_text(text, encoding="utf-8")
    log.record("last")
    assert (place / "security_log.1.jsonl").stat().st_size >= 1024 * 1024
    rows = log.recent(5000)
    assert rows[0]["event"] == "last" and len(rows) == 1051 and rows[1]["event"] == "e1"
    assert len(log.recent(3)) == 3 and [e["event"] for e in log.recent(9, {"last"})] == ["last"]


def test_L3_1_half_line_after_power_cut():
    log, place = new()
    (place / "security_log.jsonl").write_bytes(
        b'{"ts": 5, "event": "logout"}\n[1]\n{"ts": "x", "event": "bad"}\n{"ts": 6, "eve')
    log.record("login_ok")
    rows = log.recent()
    assert [e["event"] for e in rows] == ["login_ok", "logout"] and rows[1]["level"] == "info"
    assert log.count({"logout", "login_ok"}, 5) == 2 and log.count({"logout"}, 6) == 0


def test_H5_owner_only():
    log, place = new()
    log.record("setup")
    log.note_login_network("198.51.100.1")
    import os
    if os.name != "nt":
        for name in ("security_log.jsonl", ".login_networks.json"):
            assert (place / name).stat().st_mode & 0o777 == 0o600


def test_H6_levels_and_L3_2_forced_and_capped_alerts():
    log, _ = new()
    alerts = ("login_new_network login_recovery_code setup username_changed password_changed 2fa_enabled "
              "2fa_disabled 2fa_recovery_regenerated token_created login_disabled env_account_created "
              "env_account_reset env_2fa_reset auth_changed_outside setup_blocked account_clear_blocked "
              "github_connected github_changed github_disconnected").split()
    warns = "login_fail login_2fa_fail login_locked agent_secret_blocked".split()
    assert security_log.ALERT == set(alerts) and security_log.WARN == set(warns)
    for name in alerts + warns + ["login_ok", "logout", "token_revoked", "sessions_revoked", "odd"]:
        log.record(name)
    assert [a["event"] for a in log.take_alerts()] == alerts and log.take_alerts() == []
    log.record("odd", notify=True)
    log.record("setup", notify=False)
    assert [a["event"] for a in log.take_alerts()] == ["odd"]
    for n in range(120):
        log.record("setup", detail=str(n))
    kept = log.take_alerts()
    assert len(kept) >= 50 and kept[-1]["detail"] == "119"


def test_H7_alert_words():
    event = {"ts": 60, "event": "login_new_network", "ip": "203.0.113.5", "ua": "curl/8", "detail": "password"}
    first, second, third = alert_text(event, lambda vi, en: vi, lambda ts: "07/03 21:05").split("\n")
    assert first.startswith("[Bảo mật] ") and second == "07/03 21:05 · 203.0.113.5 · curl · password"
    assert "Tài khoản > Bảo mật" in third
    odd = alert_text({"ts": 0, "event": "odd_one"}, lambda vi, en: en, lambda ts: "").split("\n")
    assert "odd_one" in odd[0] and odd[1] == ""
    said = {alert_text({"event": e}, lambda vi, en: vi, str) for e in security_log.ALERT}
    assert len(said) == len(security_log.ALERT)


def test_H8_new_network():
    clock = Clock()
    log, place = new(clock)
    assert not log.note_login_network("127.0.0.1") and not (place / ".login_networks.json").exists()
    assert not log.note_login_network("")
    assert not log.note_login_network("203.0.113.10")  # the first sign-in ever
    assert not log.note_login_network("203.0.113.200")
    assert log.note_login_network("198.51.100.3") and not log.note_login_network("198.51.100.3")
    assert log.note_login_network("2001:db8:1:2::5") and not log.note_login_network("2001:db8:1:2:9::1")
    assert set(load(place / ".login_networks.json")) == {"203.0.113.0/24", "198.51.100.0/24", "2001:db8:1:2::/64"}
    for n in range(200):
        clock.now += 1
        log.note_login_network(f"9.9.{n}.1")
    kept = load(place / ".login_networks.json")
    assert len(kept) == 200 and "9.9.0.0/24" in kept and "203.0.113.0/24" not in kept


def test_L3_3_forgotten_survives_restart():
    log, place = new()
    log.note_login_network("203.0.113.5")
    log.forget_networks()
    assert load(place / ".login_networks.json") == {"forgotten": START}
    again = SecurityLog(place, Clock())
    assert again.note_login_network("203.0.113.5") and not again.note_login_network("203.0.113.5")
    assert SecurityLog(place, Clock()).note_login_network("198.51.100.9")
    (place / ".login_networks.json").write_text("{broken", encoding="utf-8")
    assert not SecurityLog(place, Clock()).note_login_network("203.0.113.5")


def test_unreadable_networks_are_not_overwritten():
    log, place = new()
    (place / ".login_networks.json").mkdir()  # reading it raises OSError
    assert log.note_login_network("203.0.113.5")


def address(peer, **headers):
    return client_address.real_ip(request(peer, **headers))


def test_H9_to_H13_real_address():
    cf = "162.158.10.20"
    assert address("198.51.100.7", x_forwarded_for="1.2.3.4", cf_connecting_ip="5.6.7.8") == "198.51.100.7"
    assert address("172.18.0.2", x_forwarded_for=f"9.9.9.9, {cf}", cf_connecting_ip="203.0.113.44") == "203.0.113.44"
    assert address("127.0.0.1", x_forwarded_for="6.6.6.6, 203.0.113.9") == "203.0.113.9"
    assert address("127.0.0.1", cf_connecting_ip="203.0.113.5") == "203.0.113.5"
    assert address("10.0.0.8", x_real_ip="203.0.113.77") == "203.0.113.77"
    assert address("10.0.0.8", cf_connecting_ip="5.6.7.8") == "10.0.0.8"
    assert address("127.0.0.1", x_real_ip="203.0.113.7", cf_connecting_ip="5.6.7.8") == "203.0.113.7"
    assert address("127.0.0.1", x_forwarded_for="203.0.113.9", cf_connecting_ip="5.6.7.8") == "203.0.113.9"
    assert address(cf, cf_connecting_ip="nonsense") == cf
    assert address(cf, cf_connecting_ip="2001:db8::7") == "2001:db8::7"
    assert address("127.0.0.1", x_forwarded_for="203.0.113.9, unknown") == "127.0.0.1"
    assert address("10.0.0.1", x_forwarded_for="6.6.6.6, 192.168.1.4, fd00::2") == "6.6.6.6"
    assert address("::ffff:198.51.100.7") == "198.51.100.7" and address("::ffff:127.0.0.1", x_real_ip="1.1.1.1") == "1.1.1.1"
    assert address("172.32.0.1", x_forwarded_for="1.1.1.1") == "172.32.0.1"
    assert address(None) == "" and address("testclient", x_forwarded_for="1.1.1.1") == ""
    assert client_address.user_agent(request(user_agent="a" * 900)) == "a" * 200


def test_real_address_is_quick():
    import time
    req = request("172.18.0.2", x_forwarded_for="9.9.9.9, 162.158.10.20", cf_connecting_ip="203.0.113.44")
    start = time.perf_counter()
    for _ in range(200):
        client_address.real_ip(req)
    assert (time.perf_counter() - start) / 200 < 0.001


def test_L3_4_device_names():
    for ua, name in load(ROOT / "tests" / "ua_cases.json"):
        assert device_name(ua) == name, ua


def test_folder_before_attach():
    place = folder()
    with env(NAOTA_STATE_DIR=str(place)):
        SecurityLog().record("auth_changed_outside")
    assert lines(place / "security_log.jsonl")
    assert SecurityLog()._file("x").parent == Path(security_log.__file__).parent


def test_many_threads_lose_nothing():
    log, place = new()

    def work():
        for _ in range(40):
            log.record("login_fail", detail="y" * 200)
    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(lines(place / "security_log.jsonl")) == 320


run(globals())
