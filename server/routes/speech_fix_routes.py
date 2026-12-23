"""POST /stt/fix: dictated text in, usable text out. The owner never sees an error from here."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from async_guard import run_until_disconnect


def make_speech_fix_router(rewriter):
    router = APIRouter()

    @router.post("/stt/fix")
    async def fix(request: Request):
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "text": "", "ly_do": "json_hong"})
        return JSONResponse(await run_until_disconnect(request, rewriter.fix(
            body.get("text"), bool(body.get("final")), body.get("context"), bool(body.get("quick")))))

    return router
