"""The five addresses of a team's mandate. Only the owner's pages call them."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from said_error import SaidError


def make_mandate_router(engine, run_in_team):
    """run_in_team(team_id, brain, work): awaits work() on another thread, or raises the ready-made 404."""
    router = APIRouter(prefix="/teams/{team_id}/mandate")

    async def answer(team_id, brain, work):
        try:
            return JSONResponse(await run_in_team(team_id, brain, work))
        except SaidError as err:
            said = err.say(engine.pick)
            return JSONResponse({"ok": False, "error": err.code or said, "message": said}, err.status)

    @router.get("")
    async def get_mandate(team_id: str, brain: str = "brain"):
        return await answer(team_id, brain, lambda: engine.view(team_id))

    @router.put("")
    async def put_mandate(team_id: str, request: Request, brain: str = "brain"):
        body = await _body(request)
        return await answer(team_id, brain, lambda: engine.save(team_id, body))

    @router.post("/status")
    async def post_status(team_id: str, request: Request, brain: str = "brain"):
        status = _word(await _body(request), "status")
        return await answer(team_id, brain, lambda: engine.set_status(team_id, status))

    @router.post("/opportunities/{opp_id}/decide")
    async def post_decision(team_id: str, opp_id: str, request: Request, brain: str = "brain"):
        decision = _word(await _body(request), "decision")
        return await answer(team_id, brain, lambda: {
            "ok": True, "opportunity": engine.decide(team_id, opp_id, decision)})

    @router.get("/trace/{opp_id}")
    async def get_trace(team_id: str, opp_id: str, brain: str = "brain"):
        return await answer(team_id, brain, lambda: {"ok": True, "trace": engine.trace(team_id, opp_id)})

    return router


async def _body(request):
    try:
        return await request.json()
    except ValueError:  # includes text that is not UTF-8
        return None


def _word(body, name):
    value = body.get(name) if isinstance(body, dict) else None
    return value if isinstance(value, str) else ""
