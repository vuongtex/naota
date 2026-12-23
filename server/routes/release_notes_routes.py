"""GET /changelog. Read only (nothing here may start an update)."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from release_notes import PER_PAGE


def _number(text, default):
    try:
        return int(text)
    except (TypeError, ValueError):
        return default


def make_router(notes):
    router = APIRouter()

    @router.get("/changelog")
    def changelog(request: Request):  # not async: GitHub may take seconds
        query = request.query_params
        return JSONResponse(
            notes.page(_number(query.get("limit"), PER_PAGE), _number(query.get("offset"), 0),
                       query.get("refresh") == "1"),
            headers={"Cache-Control": "no-store"})

    return router
