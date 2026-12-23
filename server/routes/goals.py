"""HTTP addresses of the goal card and of "pursue this message"."""
import asyncio
import json
import logging
import sqlite3
from urllib.parse import parse_qsl

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from goal_intake import Refused

log = logging.getLogger("naota.goals")


async def read_body(request):
    """JSON or a form; anything unreadable counts as empty."""
    try:
        raw = await request.body()
        kind = request.headers.get("content-type", "")
        if "multipart/form-data" in kind:
            return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}
        if "x-www-form-urlencoded" in kind:
            return dict(parse_qsl(raw.decode("utf-8"), keep_blank_values=True))
        body = json.loads(raw)
        return body if isinstance(body, dict) else {}
    except Exception:
        return {}


def build_router(service, brain_of, caller_of):
    """brain_of(value of ?brain=) -> brain id or None. caller_of(request) -> 'owner:owner' for the
    signed-in owner, 'agent:<key>' or 'host' for anything else."""
    router, pick = APIRouter(), service.p.pick

    def refuse(status, text, **more):
        return JSONResponse(dict({"ok": False, "error": text}, **more), status_code=status)

    async def answer(brain, work):
        """Run work(brain_id) and turn every refusal into {ok: false, error, ...}."""
        try:
            brain_id = await asyncio.to_thread(brain_of, brain)
            if not brain_id:
                return refuse(404, pick("Không tìm thấy bộ não này.", "This brain was not found."))
            return JSONResponse(await work(brain_id))
        except Refused as error:
            more = dict(error.extra)
            return refuse(more.pop("http", 400), str(error), **more)
        except sqlite3.OperationalError:
            log.exception("goal store")
            return refuse(503, pick("Naota đang bận ghi dữ liệu, bạn thử lại sau ít giây.",
                                    "Naota is busy saving data, please try again in a few seconds."))

    @router.get("/resonance/goals")
    async def list_goals(brain: str = "", session_id: str = "", agent_key: str = "",
                         unassigned: str = ""):
        async def work(brain_id):
            return {"ok": True, "goals": await asyncio.to_thread(
                service.cards.listed, brain_id, session_id, agent_key, unassigned == "1")}
        return await answer(brain, work)

    @router.get("/goals/{goal_id}")
    async def get_goal(goal_id: str, brain: str = ""):
        async def work(brain_id):
            goal = await asyncio.to_thread(service.cards.get, brain_id, goal_id)
            if not goal:
                raise Refused("not_found", pick("Không tìm thấy mục tiêu này.",
                                                "This goal was not found."), http=404)
            return {"ok": True, "goal": goal}
        return await answer(brain, work)

    @router.post("/goals/{goal_id}/feedback")
    async def feedback(goal_id: str, request: Request, brain: str = ""):
        body = await read_body(request)

        async def work(brain_id):
            return await asyncio.to_thread(service.owner.feedback, brain_id, goal_id, body,
                                           caller_of(request))
        return await answer(brain, work)

    @router.post("/goals/{goal_id}/commands")
    async def command(goal_id: str, request: Request, brain: str = ""):
        body = await read_body(request)

        async def work(brain_id):
            return await service.owner.command(brain_id, goal_id, body, caller_of(request))
        return await answer(brain, work)

    @router.post("/goal-requests")
    async def request_goal(request: Request, brain: str = ""):
        body = await read_body(request)

        async def work(brain_id):
            by = caller_of(request)
            if not str(by).startswith("owner:"):
                raise Refused("not_owner", pick("Chỉ chủ mới giao được mục tiêu.",
                                                "Only the owner can hand over a goal."),
                              http=403, reason="not_owner")
            goal = await service.intake.request(brain_id, body.get("message_ref"), by)
            return {"ok": True, "goal": await asyncio.to_thread(service.cards.get, brain_id, goal["id"])}
        return await answer(brain, work)

    return router
