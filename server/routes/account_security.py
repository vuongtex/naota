"""Web addresses of the account's safety: devices, log, API tokens, second factor.

build(...) wires the parts together with what the app hands in. Handlers that
hash, sleep or write are plain functions, so they run off the event loop.
"""
import logging
import os
import time
from types import SimpleNamespace

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

import security_log
from account_texts import Refused, say
from api_keys import ApiKeys
from login_sessions import COOKIE, LoginSessions
from two_factor import TwoFactor

LOG_ROWS, MOST_LOG_ROWS = 100, 500
WRONG_TRIES = ("login_fail", "login_2fa_fail", "login_locked")
GOOD_LOGINS = ("login_ok", "login_new_network")


async def _form(request: Request):
    """The posted fields as sent: an empty one stays "", a missing one is absent."""
    return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}


def build(state_dir, *, read_settings, write_settings, read_raw_settings, check_password,
          has_password, changed_outside, login_required, is_public, note_failure, is_locked,
          pick, clock=time.time, log=security_log.log):
    """Create the parts and their router. Returns log, sessions, keys, two_factor, router."""
    log.attach(state_dir, clock)
    sessions = LoginSessions(state_dir, read_settings, changed_outside, login_required, log, clock)
    keys = ApiKeys(state_dir, pick, clock)
    two_factor = TwoFactor(read_settings, write_settings, read_raw_settings, check_password,
                           note_failure, is_locked, log, sessions.end_all, clock)
    router = APIRouter()

    def answer(work):
        """Run work() and turn its result or refusal into the JSON reply."""
        try:
            body, status = {"ok": True, **(work() or {})}, 200
        except Refused as no:
            body, status = {"ok": False, "error": say(pick, no.name)}, no.status
        except Exception as problem:  # the type only: a message could carry a secret
            logging.getLogger("naota.security").warning("account request failed: %s", type(problem).__name__)
            body, status = {"ok": False, "error": say(pick, "not_saved")}, 500
        return JSONResponse(body, status, headers={"Cache-Control": "no-store"})

    def browser_only(request, sentence="need_browser"):
        if not sessions.from_browser(request):
            raise Refused(403, sentence)

    def username():
        auth = (read_settings() or {}).get("auth")
        return str((auth.get("username") if isinstance(auth, dict) else "") or "")

    def token_list():
        try:
            return keys.list()
        except OSError:
            raise Refused(500, "not_read") from None

    # ---- devices and log

    @router.get("/auth/security")
    def security(request: Request):
        def work():
            browser_only(request)
            try:
                limit = max(1, min(int(request.query_params.get("limit", LOG_ROWS)), MOST_LOG_ROWS))
            except ValueError:
                limit = LOG_ROWS
            events = log.recent(limit)
            return {
                "username": username(), "has_password": bool(has_password()),
                "totp_enabled": two_factor.is_on(), "totp_broken": two_factor.is_broken(),
                "public": bool(is_public()),
                "env_password_set": bool(os.environ.get("NAOTA_ADMIN_PASSWORD", "").strip()),
                "reset_2fa_env_set": two_factor.reset_wanted(),
                "tokens": len(token_list()),
                "sessions": sessions.devices(request.cookies.get(COOKIE)),
                "last_login": next(iter(log.recent(1, GOOD_LOGINS)), None),
                "fails_7d": log.count(WRONG_TRIES, clock() - 7 * 24 * 3600),
                "outside_change": next((e for e in events if e["event"] == "auth_changed_outside"), None),
                "events": events}
        return answer(work)

    @router.post("/auth/sessions/revoke")
    def revoke_sessions(request: Request, form=Depends(_form)):
        def work():
            browser_only(request)
            token = request.cookies.get(COOKIE)
            if form.get("others") == "1":
                ended = sessions.end_others(token)
                detail = say(pick, "ended_others", n=ended)
            else:
                wanted = form.get("id", "")
                if not wanted:
                    raise Refused(400, "revoke_nothing")
                if any(d["current"] and d["id"] == wanted for d in sessions.devices(token)):
                    raise Refused(400, "revoke_self")
                ended = sessions.end_id(wanted)
                detail = say(pick, "ended_one", id=wanted[:8])
            if ended:
                log.record_request(request, "sessions_revoked", user=username(), detail=detail)
            return {"ok": bool(ended) or form.get("others") == "1", "ended": ended}
        return answer(work)

    # ---- API tokens

    @router.get("/auth/tokens")
    def tokens():
        return answer(lambda: {"tokens": token_list()})

    @router.post("/auth/tokens")
    def create_token(request: Request, form=Depends(_form)):
        def work():
            browser_only(request, "token_makes_token")
            made = keys.create(form.get("name", ""), form.get("scope", "full"))
            log.record_request(request, "token_created",
                               detail=f"{made['name']} ({made['scope']}, {made['prefix']})")
            return made
        return answer(work)

    @router.post("/auth/tokens/revoke")
    def revoke_token(request: Request, form=Depends(_form)):
        def work():
            done = keys.revoke(form.get("id", ""))
            if done:
                log.record_request(request, "token_revoked", detail=form["id"])
            return {"ok": done}
        return answer(work)

    # ---- second factor

    def two_factor_route(path, action):
        @router.post(path)
        def handler(request: Request, form=Depends(_form)):
            def work():
                browser_only(request)
                return action(request, form)
            return answer(work)

    def turn_off(request, form):
        if not two_factor.disable(form.get("password", ""), form.get("code", ""), request):
            return {"note": say(pick, "tfa_was_off")}

    two_factor_route("/auth/2fa/start", lambda request, form: two_factor.start())
    two_factor_route("/auth/2fa/enable", lambda request, form: {
        "recovery": two_factor.enable(form.get("code", ""), request)})
    two_factor_route("/auth/2fa/disable", turn_off)
    two_factor_route("/auth/2fa/recovery", lambda request, form: {
        "recovery": two_factor.new_codes(form.get("password", ""), request)})

    return SimpleNamespace(log=log, sessions=sessions, keys=keys, two_factor=two_factor, router=router)
