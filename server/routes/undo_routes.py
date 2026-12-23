"""HTTP addresses of the undo panel. All work runs on threads, never on the shared loop."""
import asyncio

from undo import UndoError


def undo_router(undo, owner):
    """`undo` is the server's undo.Undo; `owner` is the FastAPI dependency that lets only the signed-in owner in."""
    from fastapi import APIRouter, Depends, Form
    from fastapi.responses import JSONResponse

    router = APIRouter(prefix="/coding/session/{sid}/undo", dependencies=[Depends(owner)])

    async def answer(work, *args):
        try:
            return JSONResponse(await asyncio.to_thread(work, *args))
        except UndoError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)

    @router.get("")
    async def marks(sid: str):
        return await answer(undo.list_marks, sid)

    @router.get("/{mark}")
    async def one(sid: str, mark: str, file: str = ""):
        return await answer(undo.view, sid, mark, file or None)

    @router.post("/{mark}")
    async def back(sid: str, mark: str, tat_ca: str = Form(""), file: str = Form("")):
        return await answer(undo.restore, sid, mark, tat_ca == "1", file or None)

    return router
