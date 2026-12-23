"""Small things the browser's route files share."""
from __future__ import annotations

import inspect
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


async def answer_of(value: Any) -> Any:
    """What the app hands in may be plain or async."""
    return await value if inspect.isawaitable(value) else value


def failure(status: int, code: str, text: str) -> JSONResponse:
    return JSONResponse({"ok": False, "error": text, "code": code}, status_code=status)


async def read_object(request: Request) -> dict[str, Any] | None:
    try:
        body = await request.json()
    except Exception:
        return None
    return body if isinstance(body, dict) else None
