"""Addresses of acceptance: one job's criteria, the owner's decision, the team's quality."""
from fastapi import APIRouter

from team_http import TeamFrame


def build_router(service, acceptance, quality, background):
    router = APIRouter()
    frame = TeamFrame(service, background)
    job = "/teams/{team_id}/tasks/{task_id}/acceptance"
    team = "/teams/{team_id}"

    def show(ctx):
        return {"acceptance": acceptance.shape(ctx.task["id"]),
                "history": acceptance.history(ctx.task["id"])}

    def put(ctx):
        return {"acceptance": acceptance.set_criteria(
            ctx.task["id"], ctx.body.get("criteria"), ctx.body.get("fix_rounds"))}

    frame.add(router, "GET", job, show, "task")
    frame.add(router, "PUT", job, put, "task")
    frame.add(router, "POST", job + "/decide",
              lambda ctx: acceptance.decide(ctx.task["id"], ctx.body), "task")
    frame.add(router, "GET", team + "/quality-policy",
              lambda ctx: {"policy": quality.policy(ctx.team["team_id"])})
    frame.add(router, "PUT", team + "/quality-policy",
              lambda ctx: {"policy": acceptance.set_policy(ctx.team["team_id"], ctx.body)})
    frame.add(router, "GET", team + "/acceptance-template",
              lambda ctx: {"template": quality.template(ctx.team["team_id"])})
    frame.add(router, "PUT", team + "/acceptance-template",
              lambda ctx: {"template": quality.save_template(ctx.team["team_id"], ctx.body)})
    return router
