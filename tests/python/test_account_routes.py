import copy

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from account_room import START, Clock, env, folder, lines, run
from account_texts import TEXTS  # noqa: E402

import totp
from account_security import build
from security_log import SecurityLog


class World:
    """The app around the parts: settings, a sign-in, and the gate."""

    def __init__(self, login=True, public=False):
        self.settings = {"auth": {"username": "vuong"}}
        self.clock, self.place, self.login, self.fails, self.locked = Clock(), folder(), login, [], False
        self.parts = build(
            self.place, read_settings=lambda: copy.deepcopy(self.settings),
            write_settings=lambda new: self.settings.update(new), read_raw_settings=lambda: self.settings,
            check_password=lambda p: p == "đúng", has_password=lambda: self.login, changed_outside=lambda: False,
            login_required=lambda: self.login, is_public=lambda: public, note_failure=self.fails.append,
            is_locked=lambda ip: self.locked, pick=lambda vi, en: vi, clock=self.clock, log=SecurityLog())
        app = FastAPI()

        @app.middleware("http")
        async def gate(request, go_on):
            token = request.cookies.get("naota_session")
            if self.login and not self.parts.sessions.alive(token) \
                    and not self.parts.keys.check_request(request, request.url.path):
                return Response(status_code=401)
            return await go_on(request)
        app.include_router(self.parts.router)
        self.app = app

    def client(self, **headers):
        return TestClient(self.app, client=("203.0.113.10", 5), headers=headers)

    def browser(self, remember=True, ua="curl/8"):
        client = self.client(**{"User-Agent": ua})
        client.cookies.set("naota_session", self.parts.sessions.open("203.0.113.10", ua, remember))
        return client


def test_tokens_over_the_web():
    world = World()
    page = world.browser()
    assert page.get("/auth/tokens").json()["tokens"] == []
    made = page.post("/auth/tokens", data={"name": "máy kho", "scope": "chat"}).json()
    assert made["ok"] and made["token"].startswith("nts_") and "hash" not in made
    assert page.post("/auth/tokens", data={"name": "b"}).json()["scope"] == "full"
    for scope in ("read", ""):
        bad = page.post("/auth/tokens", data={"scope": scope})
        assert bad.status_code == 400 and all(s in bad.json()["error"] for s in ("full", "chat", "sync"))
    key = page.post("/auth/tokens", data={}).json()
    script = world.client(Authorization=f"Bearer {key['token']}")
    listed = script.get("/auth/tokens").json()["tokens"]
    assert len(listed) == 3 and all("hash" not in t and "token" not in t for t in listed)
    no = script.post("/auth/tokens", data={"name": "x"})
    assert no.status_code == 403 and no.json()["error"] == TEXTS["token_makes_token"][0]
    assert script.post("/auth/tokens/revoke", data={"id": key["id"]}).json() == {"ok": True}
    assert script.get("/auth/tokens").status_code == 401
    assert page.post("/auth/tokens/revoke", data={"id": "tok_none"}).json()["ok"] is False
    log = (world.place / "security_log.jsonl").read_text(encoding="utf-8")
    created = [e for e in lines(world.place / "security_log.jsonl") if e["event"] == "token_created"]
    assert created[0]["detail"] == f"máy kho (chat, {made['prefix']})"  # A3
    assert f'"token_revoked"' in log and key["id"] in log and key["token"] not in log


def test_security_page_data():
    world = World(public=True)
    page, log = world.browser(), world.parts.log
    log.record("login_ok", ip="1.1.1.1")
    for n in range(180):
        world.clock.now = START + n * 60
        log.record(("login_fail", "login_2fa_fail", "login_locked")[n % 3])
    data = page.get("/auth/security?limit=100").json()
    assert data["fails_7d"] == 180 and len(data["events"]) == 100 and data["last_login"]["ip"] == "1.1.1.1"
    assert data["events"][0]["ts"] > data["events"][1]["ts"] and data["outside_change"] is None
    assert set(data) == {"ok", "username", "has_password", "totp_enabled", "totp_broken", "public", "tokens",
                         "env_password_set", "reset_2fa_env_set", "sessions", "last_login", "fails_7d",
                         "outside_change", "events"}
    assert set(data["sessions"][0]) == {"id", "created", "last", "ip", "last_ip", "ua", "remember", "current"}
    assert len(data["sessions"][0]["id"]) == 16 and data["username"] == "vuong" and data["public"]
    log.record("auth_changed_outside")
    for n in range(500):
        log.record("logout")
    assert len(page.get("/auth/security").json()["events"]) == 100
    many = page.get("/auth/security?limit=9999").json()
    assert len(many["events"]) == 500 and many["outside_change"] is None
    assert page.get("/auth/security?limit=x").status_code == 200
    world.clock.now += 7 * 86400
    page.cookies.set("naota_session", world.parts.sessions.open())
    with env(NAOTA_ADMIN_PASSWORD="x", NAOTA_RESET_2FA="1"):
        data = page.get("/auth/security").json()
    assert data["fails_7d"] == 1 and data["env_password_set"] and data["reset_2fa_env_set"]


def test_revoking_devices():
    world = World()
    page, other, third = world.browser(), world.browser(), world.browser()
    rows = page.get("/auth/security").json()["sessions"]
    mine = next(r for r in rows if r["current"])
    theirs = [r["id"] for r in rows if not r["current"]]
    no = page.post("/auth/sessions/revoke", data={"id": mine["id"]})
    assert no.status_code == 400 and "Đăng xuất" in no.json()["error"]
    assert page.post("/auth/sessions/revoke", data={}).status_code == 400
    assert page.post("/auth/sessions/revoke", data={"id": "0" * 16}).json() == {"ok": False, "ended": 0}
    assert page.post("/auth/sessions/revoke", data={"id": theirs[0]}).json() == {"ok": True, "ended": 1}
    assert sorted((other.get("/auth/security").status_code, third.get("/auth/security").status_code)) == [200, 401]
    assert page.post("/auth/sessions/revoke", data={"others": "1"}).json() == {"ok": True, "ended": 1}
    assert page.post("/auth/sessions/revoke", data={"others": "1"}).json() == {"ok": True, "ended": 0}
    events = [e for e in lines(world.place / "security_log.jsonl") if e["event"] == "sessions_revoked"]
    assert len(events) == 2 and theirs[0][:8] in events[0]["detail"] and theirs[0] not in events[0]["detail"]


def test_a_token_is_not_a_browser():
    world = World()
    script = world.client(Authorization="Bearer " + world.parts.keys.create("a")["token"])
    assert script.get("/auth/security").status_code == 403
    for path in ("sessions/revoke", "2fa/start", "2fa/enable", "2fa/disable", "2fa/recovery", "tokens"):
        no = script.post(f"/auth/{path}", data={"others": "1", "password": "đúng"})
        assert no.status_code == 403 and no.json()["error"] and no.json()["ok"] is False, path


def test_home_machine_without_password():
    world = World(login=False)
    page = world.client()
    data = page.get("/auth/security").json()
    assert data["ok"] and data["has_password"] is False
    assert page.post("/auth/tokens", data={"name": "a"}).json()["ok"]


def test_second_factor_over_the_web():
    world = World()
    page = world.browser()
    off = page.post("/auth/2fa/disable", data={}).json()
    assert off["ok"] and off["note"]
    made = page.post("/auth/2fa/start").json()
    assert made["ok"] and made["uri"].startswith("otpauth://totp/") and made["qr_svg"].startswith("<svg")
    assert page.post("/auth/2fa/enable", data={"code": "1"}).status_code == 400
    code = totp.code_at(made["secret"], int(world.clock.now // 30))
    on = page.post("/auth/2fa/enable", data={"code": code}).json()
    assert len(on["recovery"]) == 10 and page.get("/auth/security").json()["totp_enabled"]
    again = page.post("/auth/2fa/start")
    assert again.status_code == 400 and "tắt" in again.json()["error"]
    assert page.post("/auth/2fa/recovery", data={"password": "sai"}).status_code == 401
    fresh = page.post("/auth/2fa/recovery", data={"password": "đúng"}).json()["recovery"]
    world.locked = True
    assert page.post("/auth/2fa/disable", data={"password": "đúng", "code": fresh[0]}).status_code == 429
    world.locked = False
    assert page.post("/auth/2fa/disable", data={"password": "đúng", "code": code}).status_code == 401
    assert page.post("/auth/2fa/disable", data={"password": "đúng", "code": fresh[0]}).json()["ok"]
    assert world.fails == ["203.0.113.10"] * 2
    log = (world.place / "security_log.jsonl").read_text(encoding="utf-8")
    assert not any(secret in log for secret in (made["secret"], code, fresh[0], "đúng"))


def test_trouble_never_leaks_its_message():
    world = World()
    page = world.browser()

    def broken():
        raise RuntimeError("secret-detail")
    world.parts.two_factor.start = broken
    reply = page.post("/auth/2fa/start")
    assert reply.status_code == 500 and "secret-detail" not in reply.text and reply.json()["error"]


run(globals())
