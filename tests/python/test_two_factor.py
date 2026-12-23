import copy
import threading
import xml.dom.minidom
from urllib.parse import parse_qs, unquote, urlparse

from account_room import START, Clock, env, folder, lines, refused, request, run

import totp
from security_log import SecurityLog
from two_factor import TwoFactor

RFC = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
OFF = {"enabled": False, "secret": "", "recovery": [], "last_step": 0}


class App:
    """The settings store of the app: seals the secret, loses it with the key."""

    def __init__(self, totp_state=None, **auth):
        self.file = {"workspace_name": "", "other": 1,
                     "auth": {"username": "vuong", "password_hash": "h", **auth}}
        if totp_state:
            self.file["auth"]["totp"] = totp_state
        self.key_lost = self.full = self.unreadable = False
        self.clock, self.place, self.ended, self.fails, self.locked = Clock(), folder(), [], [], False
        self.log = SecurityLog(self.place, self.clock)
        self.restart()

    def restart(self):
        self.tfa = TwoFactor(self.read, self.write, self.raw, lambda p: p == "đúng", self.fails.append,
                             lambda ip: self.locked, self.log, lambda: self.ended.append(1), self.clock)

    def read(self):
        seen = copy.deepcopy(self.file)
        if self.key_lost and seen["auth"].get("totp"):
            seen["auth"]["totp"]["secret"] = ""
        return seen

    def raw(self):
        if self.unreadable:
            raise OSError("held")
        return self.file

    def write(self, settings):
        if self.full:
            raise OSError(28, "full")
        new, old = settings["auth"].get("totp") or {}, self.file["auth"].get("totp") or {}
        if new.get("enabled") and not new.get("secret"):
            new["secret"] = old.get("secret", "")
        self.file = copy.deepcopy(settings)

    def code(self, secret, ahead=0):
        return totp.code_at(secret, int(self.clock.now // 30) + ahead)

    def turn_on(self):
        secret = self.tfa.start()["secret"]
        codes = self.tfa.enable(self.code(secret), request())
        self.clock.now += 60
        return secret, codes

    def events(self):
        return [e["event"] for e in lines(self.place / "security_log.jsonl")]


def kind(app, text):
    return app.tfa.verify(text)["kind"]


def test_rfc_6238_and_stored_hash_form():
    assert totp.code_at(RFC, 59 // 30) == "287082"
    for at, code in ((1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")):
        assert totp.code_at(RFC, at // 30) == code
    import hashlib
    salt = "0123456789abcdef0123456789abcdef"
    assert totp.slow_hash("K7QM-29XA", salt) == hashlib.pbkdf2_hmac(
        "sha256", b"K7QM-29XA", salt.encode(), 120000, 32).hex()


def test_H1_H4_qr_and_names():
    app = App()
    app.file["workspace_name"] = "Tiệm Hoa: Sài Gòn\n"
    made = app.tfa.start()
    link = urlparse(made["uri"])
    assert unquote(link.path) == "/Tiệm Hoa Sài Gòn:vuong" and link.netloc == "totp"
    assert parse_qs(link.query) == {"secret": [made["secret"]], "issuer": ["Tiệm Hoa Sài Gòn"]}
    assert len(made["secret"]) == 32 and "=" not in made["secret"]
    svg = xml.dom.minidom.parseString(made["qr_svg"]).documentElement
    size = int(svg.getAttribute("viewBox").split()[2])
    ground, dots = svg.getElementsByTagName("path")
    assert int(svg.getAttribute("width")) == size * 7 and ground.getAttribute("fill") == "#fff"
    assert ground.getAttribute("d") == f"M0 0h{size}v{size}H0z" and dots.getAttribute("d").startswith("M4 4h1")
    assert (size - 8 - 17) % 4 == 0


def test_H1_works_without_segno():
    import sys
    sys.modules["segno"] = None
    try:
        assert App().tfa.start()["qr_svg"] == ""
    finally:
        del sys.modules["segno"]


def test_H4_label_choices():
    app = App()
    assert app.tfa.label() == ("NAOTA", "vuong")
    for name, shown in (("Bạn", "vuong"), ("YOU", "vuong"), ("  ", "vuong"), ("Hoàng Vương", "Hoàng Vương")):
        with env(USER_NAME=name):
            assert app.tfa.label()[1] == shown
    app.file["auth"]["username"] = ""
    app.file["workspace_name"] = "Ộ" * 24 + "dài"
    assert app.tfa.label() == ("Ộ" * 24, "admin")
    assert app.tfa.start()["qr_svg"]


def test_H2_nothing_until_confirmed():
    app = App()
    before = copy.deepcopy(app.file)
    refused(lambda: app.tfa.enable("123456"), 400, "tfa_start_again")
    first = app.tfa.start()["secret"]
    second = app.tfa.start()["secret"]
    refused(lambda: app.tfa.enable(app.code(first)), 400, "tfa_bad_setup_code")
    assert app.file == before and not app.tfa.is_on()
    app.restart()
    refused(lambda: app.tfa.enable(app.code(second)), 400, "tfa_start_again")
    slow = app.tfa.start()["secret"]
    app.clock.now += 30 * 60 + 1
    refused(lambda: app.tfa.enable(app.code(slow)), 400, "tfa_start_again")
    third = app.tfa.start()["secret"]
    refused(lambda: app.tfa.enable("000000" if app.code(third) != "000000" else "1"), 400)
    assert len(app.tfa.enable(app.code(third))) == 10 and app.tfa.is_on()


def test_H3_H5_L3_1_after_turning_on():
    app = App()
    secret = app.tfa.start()["secret"]
    code = app.code(secret)
    codes = app.tfa.enable(code, request())
    assert len(set(codes)) == 10 and all(len(c) == 9 and c[4] == "-" for c in codes)
    assert kind(app, code) == "" and app.events() == ["2fa_enabled"]
    refused(app.tfa.start, 400, "tfa_already_on")
    refused(lambda: app.tfa.enable("1"), 400, "tfa_already_on")
    stored = app.file["auth"]
    assert stored["password_hash"] == "h" and app.file["other"] == 1
    assert set(stored["totp"]) == {"enabled", "secret", "recovery", "last_step"}
    assert codes[0] not in str(app.file) and len(stored["totp"]["recovery"][0]["salt"]) == 32


def test_H6_H7_codes():
    app = App({"enabled": True, "secret": RFC, "recovery": [], "last_step": 0})
    app.clock.now = 59
    assert kind(app, "287 082") == "app"
    app.clock.now = 70
    assert kind(app, "287082") == ""
    app.clock.now = 30_000_000
    for ahead, wanted in ((-2, ""), (2, ""), (-1, "app"), (1, "app"), (0, "")):
        assert kind(app, app.code(RFC, ahead)[:3] + "-" + app.code(RFC, ahead)[3:]) == wanted, ahead
    for junk in ("", None, "12345", "1234567", "abcdef", "２" * 7):
        assert kind(app, junk) == ""


def test_L3_2_clock_that_ran_fast():
    now_step = int(START // 30)
    app = App({"enabled": True, "secret": RFC, "recovery": [], "last_step": now_step + 2880})
    code = app.code(RFC)
    assert kind(app, code) == "app" and kind(app, code) == ""
    assert app.file["auth"]["totp"]["last_step"] == now_step
    app.file["auth"]["totp"]["last_step"] = now_step + 10  # five minutes: still a real mark
    assert kind(app, app.code(RFC)) == ""
    app.file["auth"]["totp"]["last_step"] = now_step + 11
    assert kind(app, app.code(RFC)) == "app"
    app.file["auth"]["totp"]["last_step"] = "bad"
    assert app.tfa.is_on() and kind(app, app.code(RFC, 1)) == "app"


def test_H8_H12_recovery_codes():
    stored = totp.salted("K7QM-29XA")
    app = App({"enabled": True, "secret": RFC, "last_step": 0, "recovery": [
        stored, "junk", {"hash": 1}, totp.salted("ABCD-EFGH")]})
    assert app.tfa.recovery_left() == 2
    assert app.tfa.verify("k7qm29xa") == {"kind": "recovery", "left": 1} and kind(app, "K7QM-29XA") == ""
    assert app.tfa.verify(" abcd - efgh ")["left"] == 0 and app.file["auth"]["totp"]["recovery"] == []


def test_H9_lost_key_stays_closed():
    app = App()
    secret, codes = app.turn_on()
    app.key_lost = True
    assert not app.tfa.is_on() and app.tfa.is_broken() and app.tfa.is_required()
    assert app.tfa.status() == {"totp_enabled": False, "totp_broken": True, "totp_recovery_left": 10}
    assert kind(app, app.code(secret)) == "" and kind(app, codes[0]) == "recovery"
    assert app.file["auth"]["totp"]["secret"] == secret and app.tfa.recovery_left() == 9
    assert app.tfa.carry_over()["totp"]["enabled"]
    app.key_lost = False
    assert app.tfa.is_on() and kind(app, app.code(secret)) == "app"
    app.key_lost = True
    fresh = app.tfa.start()["secret"]
    app.key_lost = False
    app.file["auth"]["totp"]["secret"], app.key_lost = "", True
    assert not app.tfa.is_broken()  # nothing was stored, so nothing is lost
    assert fresh != secret


def test_H9_set_up_again_and_unreadable_file():
    app = App()
    app.turn_on()
    app.key_lost = True
    secret = app.tfa.start()["secret"]
    app.tfa.enable(app.code(secret))
    app.key_lost = False
    assert app.tfa.is_on() and app.file["auth"]["totp"]["secret"] == secret
    app.key_lost = app.unreadable = True
    assert not app.tfa.is_broken() and app.tfa.is_required()


def test_H10_turning_off():
    app = App()
    assert app.tfa.disable("x", "x", request()) is False
    secret, codes = app.turn_on()
    refused(lambda: app.tfa.disable("sai", app.code(secret), request()), 401, "tfa_bad_password")
    refused(lambda: app.tfa.disable("đúng", "000", request()), 401, "tfa_bad_code")
    assert app.fails == ["203.0.113.10"] * 2 and app.tfa.is_on()
    assert app.tfa.disable("đúng", app.code(secret), request()) is True
    assert app.file["auth"]["totp"] == OFF and app.file["auth"]["username"] == "vuong"
    assert app.events()[-1] == "2fa_disabled"
    _, codes = app.turn_on()
    app.key_lost = True
    refused(lambda: app.tfa.disable("đúng", "", request()), 401)
    assert app.tfa.disable("đúng", codes[3], request()) and app.file["auth"]["totp"] == OFF


def test_H11_new_recovery_codes():
    app = App()
    refused(lambda: app.tfa.new_codes("đúng", request()), 400, "tfa_off")
    secret, old = app.turn_on()
    refused(lambda: app.tfa.new_codes("sai", request()), 401)
    fresh = app.tfa.new_codes("đúng", request())
    assert kind(app, old[0]) == "" and kind(app, fresh[0]) == "recovery" and kind(app, app.code(secret)) == "app"
    assert app.events()[-1] == "2fa_recovery_regenerated"


def test_L3_3_shut_out_address():
    app = App()
    secret, _ = app.turn_on()
    app.locked = True
    refused(lambda: app.tfa.disable("đúng", app.code(secret), request()), 429, "slow_down")
    refused(lambda: app.tfa.new_codes("đúng", request()), 429, "slow_down")
    assert app.fails == [] and app.tfa.is_on()


def test_H13_carried_into_a_new_account():
    app = App()
    assert app.tfa.carry_over() == {}
    secret, _ = app.turn_on()
    app.file["auth"] = {"username": "new", **app.tfa.carry_over()}
    assert app.tfa.is_on() and kind(app, app.code(secret)) == "app"


def test_H15_rescue_by_environment():
    app = App()
    for value in ("", " ", "0", "False", "no", "OFF"):
        with env(NAOTA_RESET_2FA=value):
            assert not app.tfa.apply_reset_env() and "reset_2fa_applied" not in app.file["auth"]
    app.turn_on()
    app.key_lost = True
    with env(NAOTA_RESET_2FA="mở 1"):
        assert app.tfa.apply_reset_env() and app.ended == [1] and app.file["auth"]["totp"] == OFF
        mark = app.file["auth"]["reset_2fa_applied"]
        assert mark["hash"] == totp.slow_hash("mở 1", mark["salt"]) and mark["ts"] == app.clock.now
        event = lines(app.place / "security_log.jsonl")[-1]
        assert "mở 1" not in str(app.file) and event["source"] == "env"
        assert event["detail"] == "2FA turned off, all sessions ended"  # A4
        app.key_lost = False
        app.turn_on()
        assert not app.tfa.apply_reset_env() and app.tfa.is_on()
        app.file["auth"] = {"username": "again", **app.tfa.carry_over()}
        assert not app.tfa.apply_reset_env() and app.tfa.is_on()
    with env(NAOTA_RESET_2FA="2"):
        assert app.tfa.apply_reset_env()
    with env(NAOTA_RESET_2FA="3"):
        assert not app.tfa.apply_reset_env() and app.ended == [1, 1] and app.events().count("env_2fa_reset") == 2
        app.turn_on()
        assert not app.tfa.apply_reset_env()


def test_one_code_one_winner_and_full_disk():
    app = App()
    secret, codes = app.turn_on()
    won = []
    threads = [threading.Thread(target=lambda: won.append(kind(app, app.code(secret)))) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(won) == [""] * 5 + ["app"]
    app.full = True
    app.clock.now += 90
    assert kind(app, codes[0]) == "recovery" and kind(app, app.code(secret)) == "app"
    assert kind(app, codes[0]) == "" and kind(app, app.code(secret)) == ""
    app.full = False
    assert kind(app, codes[1]) == "recovery" and app.tfa.recovery_left() == 8
    assert len(app.file["auth"]["totp"]["recovery"]) == 8


run(globals())
