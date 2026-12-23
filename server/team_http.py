"""The shared frame of every /teams/... address, whichever unit serves it."""
import json
import logging
import sqlite3
from types import SimpleNamespace

from fastapi import Request
from fastapi.responses import JSONResponse

from team_texts import TeamError, say

log = logging.getLogger("naota.team")


def flag(value):
    """An on/off switch as pages and scripts send it."""
    return value is True or value == 1 or str(value).strip().lower() == "true"


class TeamFrame:
    """Finds the brain, the team and the job, runs the work off the loop, words the errors."""

    def __init__(self, service, background):
        self.service = service
        self.ports = service.ports
        self.background = background

    def add(self, router, method, path, call, scope="team"):
        """Register `call(ctx) -> dict`; it runs in a thread.

        scope: "any" (ctx.brain may be None), "brain", "team", or "task" (needs {team_id}
        and {task_id} in the path). ctx has brain, team, task, body, query, path.
        """
        async def endpoint(request: Request):
            try:
                body = json.loads(await request.body() or b"{}")
            except (ValueError, RecursionError):
                body = {}
            ctx = SimpleNamespace(body=body if isinstance(body, dict) else {},
                                  query=dict(request.query_params),
                                  path=dict(request.path_params), team=None, task=None)
            status, answer = await self.background.off_loop(self._answer, call, ctx, scope)
            return JSONResponse(answer, status_code=status)

        router.add_api_route(path, endpoint, methods=[method], name=f"{method} {path}")

    def _answer(self, call, ctx, scope):
        try:
            self._resolve(ctx, scope)
            return 200, {"ok": True, **(call(ctx) or {})}
        except TeamError as error:
            return error.status, error.payload(self.ports.pick)
        except sqlite3.OperationalError:
            log.exception("team store is busy")
            return 503, {"ok": False, "error": say(self.ports.pick, "http.busy")}
        except Exception:
            log.exception("team address failed")
            return 500, {"ok": False, "error": say(self.ports.pick, "http.broken")}

    def _resolve(self, ctx, scope):
        ctx.brain = self.ports.brain_path(ctx.query.get("brain") or "brain")
        if scope == "any":
            return
        if not ctx.brain:
            raise TeamError("http.no_brain", 404)
        if scope in ("team", "task"):
            ctx.team = self.service.in_brain(ctx.brain, ctx.path["team_id"])
        if scope == "task":
            ctx.task = self.ports.task(ctx.path["task_id"])
            if not ctx.task or ctx.task.get("team_id") != ctx.team["team_id"]:
                raise TeamError("task.missing", 404)
