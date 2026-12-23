"""The wire and the addresses of the Browse page. A real dashboard session only."""
from __future__ import annotations

import asyncio
from typing import Any, Callable

from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import JSONResponse

from browser_logins import LoginProblem
from browser_service import BrowserService
from browser_web import answer_of, failure, read_object

PROBLEMS = {
    "not_running": ("Trình duyệt chưa bật.", "The browser is not running."),
    "no_site": ("Mở một trang web trước rồi mới lưu đăng nhập.", "Open a website first, then save the sign-in."),
    "no_cookies": ("Trình duyệt chưa có cookie nào của trang này. Đăng nhập trước rồi lưu.",
                   "The browser holds no cookie for this site yet. Sign in first, then save."),
    "login_gone": ("Đăng nhập này không còn trong kho.", "This login is no longer in the vault."),
    "vault_not_ready": ("Kho đăng nhập chưa sẵn sàng. Thử lại sau ít giây.", "The login vault is not ready. Try again in a few seconds."),
    "vault": ("Kho đăng nhập không làm được việc này.", "The login vault could not do this."),
}


def make_router(*, service: BrowserService, is_session: Callable[[Any], Any], pick: Callable[[str, str], str]) -> APIRouter:
    """`is_session` gets the request or the wire; API keys, even full ones, must answer False."""
    router = APIRouter()

    async def answer(request: Request, work: Callable[[], Any]) -> JSONResponse:
        if not await answer_of(is_session(request)):
            return failure(401, "unauthorized", pick("cần đăng nhập dashboard", "dashboard sign-in required"))
        try:
            return JSONResponse({"ok": True, **await work()})
        except LoginProblem as problem:
            status = 409 if problem.code in ("not_running", "no_site") else 400
            return failure(status, problem.code, problem.text or pick(*PROBLEMS.get(problem.code, PROBLEMS["vault"])))

    @router.get("/browser/status")
    async def status(request: Request) -> JSONResponse:
        return await answer(request, service.status)

    @router.post("/browser/close")
    async def close(request: Request) -> JSONResponse:
        async def work() -> dict[str, Any]:
            service.wish(False)
            return {}

        return await answer(request, work)

    @router.get("/browser/save-login/preview")
    async def preview(request: Request) -> JSONResponse:
        tab = request.query_params.get("tab") or ""
        return await answer(request, lambda: service.preview_login(int(tab) if tab.isascii() and tab.isdigit() else None))

    @router.post("/browser/save-login")
    async def save(request: Request) -> JSONResponse:
        async def work() -> dict[str, Any]:
            body = await read_object(request)
            sites = (body or {}).get("sites", [])
            if body is None or not isinstance(sites, list):
                raise LoginProblem("bad_request", pick("Yêu cầu gửi lên không đúng dạng.", "The request is not in the right form."))
            login = await service.save_login(body.get("tab"), [s for s in sites if isinstance(s, str)], str(body.get("login_id") or ""), str(body.get("name") or ""))
            return {"login": login}

        return await answer(request, work)

    @router.websocket("/ws/browser")
    async def wire(socket: WebSocket) -> None:
        await socket.accept()  # refusing before this would lose the close code
        if not await answer_of(is_session(socket)):
            await socket.close(1008)
            return
        query = socket.query_params
        viewer = service.attach(socket, query.get("brain") or "brain", query.get("wake") != "0")
        over = asyncio.create_task(viewer.closed.wait())
        try:
            while True:
                incoming = asyncio.create_task(socket.receive())
                await asyncio.wait({incoming, over}, return_when=asyncio.FIRST_COMPLETED)
                if not incoming.done():
                    incoming.cancel()
                    break
                message = incoming.result()
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("text"):
                    service.receive(viewer, message["text"])
        except RuntimeError:
            pass  # the line closed while we were listening
        finally:
            over.cancel()
            service.detach(viewer)
            await viewer.closed.wait()

    return router
