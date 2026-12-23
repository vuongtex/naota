"""POST /image/generate: the same drawing as the tool, for the pages and outside apps."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from async_guard import run_until_disconnect
from said_error import SaidError


def make_image_router(drawer, brain_dir):
    """brain_dir(brain) -> folder of that brain, or '' when unknown."""
    router = APIRouter()

    @router.post("/image/generate")
    async def generate(request: Request):
        try:
            form = (await request.form()).multi_items()
        except Exception:  # not a form at all: treated as a form with nothing in it
            form = []
        fields = {k: v for k, v in form if isinstance(v, str)}
        try:
            root = brain_dir(fields.get("brain") or "brain") or ""
        except Exception:
            root = ""
        try:
            done = await run_until_disconnect(request, drawer.draw(
                fields.get("prompt"), fields.get("aspect_ratio"), fields.get("quality"),
                ",".join(v for k, v in form if k == "images" and isinstance(v, str)), root))
        except SaidError as err:
            return JSONResponse({"ok": False, "error": err.say(drawer.pick)}, 400)
        return JSONResponse(done)

    return router
