"""HTTP addresses of the "Reach Naota from elsewhere" card."""
import asyncio
from urllib.parse import parse_qs

from fastapi import APIRouter, Request

from gate_kit import phrase, reply


async def _form(request):
    """Form fields; plain forms are read here so no extra package is needed."""
    if "multipart/" in request.headers.get("content-type", ""):
        return {key: str(value) for key, value in (await request.form()).items()}
    fields = parse_qs((await request.body()).decode("utf-8", "replace"), keep_blank_values=True)
    return {key: values[-1] for key, values in fields.items()}


def build_router(tunnel, session_refusal, words):
    """session_refusal(request) -> None for a real browser session, else the ready 403 answer."""
    router = APIRouter()

    @router.get("/remote-access/status")
    async def status():
        return reply({"ok": True, **await asyncio.to_thread(tunnel.status, 1.4)})

    @router.post("/remote-access/enable")
    async def enable(request: Request):
        refused = session_refusal(request)
        if refused is not None:
            return refused
        try:
            form = await _form(request)
        except Exception:  # a cut or strange form names no mode either
            return reply({"ok": False, "error": phrase(words, "ra.m.bad_mode")}, 400)
        code, body = await asyncio.to_thread(tunnel.enable, form.get("mode", ""), form.get("token", ""))
        return reply(body, code)

    @router.post("/remote-access/disable")
    async def disable():
        # No session needed: closing a door is always the safe direction.
        code, body = await asyncio.to_thread(tunnel.disable)
        return reply(body, code)

    return router
