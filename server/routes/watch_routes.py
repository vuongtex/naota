"""Addresses the watch form and the work page call."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import watch_desk

FIELDS = ("brain", "url", "cond", "value", "title", "interval_min", "owner_chat", "summarize", "login_id")


def _refused(message):
    return JSONResponse({"ok": False, "error": str(message)}, status_code=400)


def make_router(chooser, desk=watch_desk.current):
    """chooser is pick(vi, en); desk returns the running WatchDesk or None."""
    router = APIRouter()

    async def handle(request, work):
        """Answer work(desk, body), turning what the owner did wrong into a 400."""
        running, body = desk(), {}
        if running is None:
            return _refused(chooser("Máy chủ đang khởi động, hãy thử lại sau.", "The server is starting, try again later."))
        if request.method == "POST":
            try:
                body = await request.json()
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return _refused(chooser("Dữ liệu gửi lên không đọc được.", "The request could not be read."))
        try:
            return {"ok": True, **await work(running, body)}
        except watch_desk.WatchError as err:
            return _refused(err)

    @router.get("/watch")
    async def list_watches(request: Request, brain: str = ""):
        async def work(running, _):
            return {"watches": await running.list(brain or None), "channels_missing": await running.channels_missing()}
        return await handle(request, work)

    @router.post("/watch")
    async def create_watch(request: Request):
        async def work(running, body):
            return {"watch": await running.create(**{k: body[k] for k in FIELDS if body.get(k) is not None})}
        return await handle(request, work)

    @router.post("/watch/action")
    async def act_on_watch(request: Request):
        async def work(running, body):
            watch = await running.act(body.get("id"), body.get("action"))
            busy = watch.get("result") == "busy"
            note = chooser("Trang này đang được xem dở, kết quả sẽ có ngay sau đây.",
                           "This page is being checked right now, the result will follow shortly.")
            return {"watch": watch, **({"message": note} if busy else {})}
        return await handle(request, work)

    return router
