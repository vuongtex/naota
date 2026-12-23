"""The four addresses behind the Downloads panel."""
from __future__ import annotations

import asyncio
import math
from typing import Any, Callable, Iterable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from browser_downloads import Downloads
from browser_web import answer_of, failure, read_object

AUTO_CLEAN_DAYS = 30


def auto_clean_days(settings: Any) -> int:
    """The daily chore reads the setting through this too. Anything odd means off."""
    section = settings.get("browser") if isinstance(settings, dict) else None
    days = section.get("auto_clean_days") if isinstance(section, dict) else None
    if isinstance(days, bool) or not isinstance(days, (int, float)) or not math.isfinite(days):
        return 0
    return max(0, int(days))


def make_router(
    *,
    downloads: Downloads,
    is_session: Callable[[Request], Any],
    brain_dir: Callable[[str], str],
    attached: Callable[[str], Iterable[str]],
    read_settings: Callable[[], dict[str, Any]],
    edit_settings: Callable[[Callable[[dict[str, Any]], None]], Any],
    pick: Callable[[str, str], str],
) -> APIRouter:
    router = APIRouter()

    class Refused(Exception):
        def __init__(self, status: int, code: str, vi: str, en: str) -> None:
            self.response = failure(status, code, pick(vi, en))

    async def owner_only(request: Request) -> None:
        if not await answer_of(is_session(request)):
            raise Refused(401, "unauthorized", "cần đăng nhập dashboard", "dashboard sign-in required")

    def bad(vi: str, en: str, code: str = "bad_request") -> Refused:
        return Refused(400, code, vi, en)

    async def find_brain(value: Any) -> str:
        if value is None or value == "":
            value = "brain"
        try:
            path = await asyncio.to_thread(brain_dir, value) if isinstance(value, str) else None
        except (ValueError, LookupError, OSError):
            path = None
        if not path:
            raise bad("Không tìm thấy bộ não này.", "This brain was not found.", "bad_brain")
        return str(path)

    async def body_of(request: Request) -> dict[str, Any]:
        await owner_only(request)
        body = await read_object(request)
        if body is None:
            raise bad("Yêu cầu gửi lên không đúng dạng.", "The request is not in the right form.")
        return body

    def guarded(handler: Callable[[Request], Any]) -> Callable[[Request], Any]:
        async def run(request: Request) -> JSONResponse:
            try:
                return JSONResponse({"ok": True, **await handler(request)})
            except Refused as refused:
                return refused.response
        run.__name__ = handler.__name__
        return run

    async def show(request: Request) -> dict[str, Any]:
        await owner_only(request)
        brain = await find_brain(request.query_params.get("brain"))

        def work() -> dict[str, Any]:
            return {**downloads.listing(brain, attached(brain)), "auto_clean_days": auto_clean_days(read_settings())}

        return await asyncio.to_thread(work)

    async def delete(request: Request) -> dict[str, Any]:
        body = await body_of(request)
        paths = body.get("paths")
        if not isinstance(paths, list) or not paths:
            raise bad("Chưa chọn file nào để xóa.", "No file was chosen to delete.", "no_paths")
        return await asyncio.to_thread(downloads.delete, await find_brain(body.get("brain")), paths)

    async def cleanup(request: Request) -> dict[str, Any]:
        body = await body_of(request)
        days, only = body.get("older_than_days"), body.get("only")
        days = 30 if days is None else days
        if isinstance(days, bool) or not isinstance(days, (int, float)) or not 0 <= days < math.inf:
            raise bad("Số ngày không hợp lệ.", "Invalid number of days.", "bad_days")
        if only is not None and not isinstance(only, list):
            raise bad("Danh sách file không đúng dạng.", "The list of files is not in the right form.", "bad_paths")
        brain = await find_brain(body.get("brain"))
        dry_run = body.get("dry_run") is not False

        def work() -> dict[str, Any]:
            return downloads.cleanup(brain, days, attached(brain), dry_run=dry_run, only=only)

        return await asyncio.to_thread(work)

    async def auto_clean(request: Request) -> dict[str, Any]:
        days = (await body_of(request)).get("days")
        if isinstance(days, bool) or days not in (0, AUTO_CLEAN_DAYS):
            raise bad("Chỉ nhận 0 (tắt) hoặc 30 ngày.", "Only 0 (off) or 30 days.", "bad_days")

        def change(settings: dict[str, Any]) -> None:
            section = settings.get("browser")
            settings["browser"] = {**(section if isinstance(section, dict) else {}), "auto_clean_days": int(days)}

        await asyncio.to_thread(edit_settings, change)
        return {"auto_clean_days": int(days)}

    router.add_api_route("/browser/downloads", guarded(show), methods=["GET"])
    router.add_api_route("/browser/downloads/delete", guarded(delete), methods=["POST"])
    router.add_api_route("/browser/downloads/cleanup", guarded(cleanup), methods=["POST"])
    router.add_api_route("/browser/downloads/auto-clean", guarded(auto_clean), methods=["POST"])
    return router
