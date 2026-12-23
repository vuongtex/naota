"""HTTP addresses of the Saved logins page."""
import asyncio
import logging
import sqlite3

from fastapi import APIRouter, Request

from gate_kit import UserError, phrase, reply

log = logging.getLogger("naota.logins")


def build_router(desk, is_owner_session, pick, words):
    """is_owner_session(request) must be false for API keys: cookies are worth more than a key."""
    router = APIRouter()

    async def answer(request, job):
        if not is_owner_session(request):
            return reply({"ok": False, "error": phrase(words, "lv.m.session")}, 401)
        try:
            body = await request.json() if request.method == "POST" else {}
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return reply({"ok": False, "error": pick("Yêu cầu gửi lên không đọc được.",
                                                     "The request could not be read.")}, 400)
        try:
            return reply({"ok": True, **await job(body)})
        except UserError as no:
            return reply({"ok": False, "error": str(no)}, 400)
        except (sqlite3.Error, OSError) as why:
            log.error("login vault file problem: %s", type(why).__name__)
            return reply({"ok": False, "error": pick(
                "Không đọc ghi được kho đăng nhập. Hãy kiểm tra ổ đĩa còn chỗ rồi thử lại.",
                "The login vault could not be read or written. Check free disk space and try again.")}, 500)

    @router.get("/logins")
    async def show(request: Request):
        async def job(_body):
            return {"logins": await asyncio.to_thread(desk.vault.list),
                    "encryption": await asyncio.to_thread(desk.vault.can_encrypt)}
        return await answer(request, job)

    @router.post("/logins")
    async def save(request: Request):
        async def job(body):
            fields = [str(body.get(key) or "") for key in ("name", "text", "site", "test_url")]
            return {"login": await asyncio.to_thread(desk.vault.add_paste, *fields)}
        return await answer(request, job)

    @router.post("/logins/action")
    async def act(request: Request):
        return await answer(request, lambda body: desk.act(
            str(body.get("id") or ""), str(body.get("action") or ""), body))

    return router
