"""HTTP addresses of the team chat and of team jobs."""

import inspect

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from team_kit import Refused


def build_router(room, brain_of=lambda brain: brain):
    """brain_of(name) turns the address's `brain` into the value teams carry, or None when it does not exist."""
    router = APIRouter(prefix="/teams/{team_id}")
    chat, jobs, views = room.chat, room.control, room.views

    async def reply(brain, fn, *args, **kwargs):
        try:
            kwargs["brain"] = brain_of(brain)
            if kwargs["brain"] is None:
                raise Refused(404, room.kit.say("no_team"))
            if inspect.iscoroutinefunction(fn):
                return await fn(*args, **kwargs)
            return await room.kit.io(fn, *args, **kwargs)
        except Refused as no:
            return JSONResponse({"ok": False, "error": no.text, **no.extra}, status_code=no.status)

    @router.post("/messages")
    async def send(team_id: str, brain: str = "", body: dict = Body(...)):
        given = {k: body.get(k) for k in ("text", "mentions", "attachments", "approval_id", "client_msg_id")}
        return await reply(brain, chat.send, team_id, mention_all=bool(body.get("mention_all")), as_job=bool(body.get("as_job")), **given)

    @router.get("/messages")
    async def history(team_id: str, brain: str = "", before_ts: float = None, before_id: int = None, limit: int = 30):
        return await reply(brain, chat.history, team_id, before_ts, before_id, limit)

    @router.post("/messages/{message_id}/replies/{agent_key}/retry")
    async def retry(team_id: str, message_id: int, agent_key: str, brain: str = ""):
        return await reply(brain, room.replies.retry, team_id, message_id, agent_key)

    @router.post("/messages/{message_id}/accept")
    async def accept(team_id: str, message_id: int, brain: str = ""):
        return await reply(brain, chat.accept, team_id, message_id)

    @router.post("/messages/{message_id}/reject")
    async def reject(team_id: str, message_id: int, brain: str = ""):
        return await reply(brain, chat.reject, team_id, message_id)

    @router.post("/messages/{message_id}/decision")
    async def decision(team_id: str, message_id: int, brain: str = "", body: dict = Body(...)):
        return await reply(brain, chat.decide, team_id, message_id, bool(body.get("on")))

    @router.get("/search")
    async def search(team_id: str, brain: str = "", q: str = "", limit: int = 50):
        return await reply(brain, chat.search, team_id, q, limit)

    @router.get("/turns")
    async def turns(team_id: str, brain: str = "", since: float = 0, limit: int = 500):
        return await reply(brain, chat.turns, team_id, since, limit)

    @router.get("/queue")
    async def queue(team_id: str, brain: str = ""):
        return await reply(brain, views.queue, team_id)

    @router.post("/queue/{task_id}/priority")
    async def priority(team_id: str, task_id: str, brain: str = "", body: dict = Body(...)):
        return await reply(brain, views.prioritize, team_id, task_id, bool(body.get("on")), body.get("expected_queue_version"))

    @router.get("/tasks/{task_id}")
    async def one(team_id: str, task_id: str, brain: str = ""):
        return await reply(brain, views.one, team_id, task_id)

    @router.post("/tasks/{task_id}/cancel")
    async def cancel(team_id: str, task_id: str, brain: str = ""):
        return await reply(brain, jobs.cancel, team_id, task_id)

    @router.post("/tasks/{task_id}/amend")
    async def amend(team_id: str, task_id: str, brain: str = "", body: dict = Body(...)):
        return await reply(brain, jobs.amend, team_id, task_id, body.get("text"))

    @router.post("/tasks/{task_id}/answer")
    async def answer(team_id: str, task_id: str, brain: str = "", body: dict = Body(...)):
        return await reply(brain, jobs.answer, team_id, task_id, body.get("answer"), body.get("text"), body.get("client_msg_id"))

    @router.post("/tasks/{task_id}/unblock")
    async def unblock(team_id: str, task_id: str, brain: str = "", body: dict = Body(...)):
        return await reply(brain, jobs.unblock, team_id, task_id, body.get("action"))

    @router.post("/tasks/{task_id}/extend")
    async def extend(team_id: str, task_id: str, brain: str = ""):
        return await reply(brain, jobs.extend, team_id, task_id)

    return router
