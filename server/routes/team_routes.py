"""Addresses of team management."""
import math

from fastapi import APIRouter

from team_http import TeamFrame, flag


def number(text):
    """A number from the query string, or None when it is not one."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def build_router(service, views, background):
    router = APIRouter()
    frame = TeamFrame(service, background)

    def answer(team_id):
        return {"team": views.detail(team_id)}

    def show_list(ctx):
        limit = number(ctx.query.get("limit"))
        return views.list(ctx.brain, number(ctx.query.get("before")),
                          None if limit is None else int(limit))

    def create(ctx):
        body = ctx.body
        made = service.create(ctx.brain, body.get("name"), body.get("members"),
                              body.get("leader_slug"), body.get("description"),
                              body.get("client_req_id"), body.get("attachments"),
                              body.get("links"))
        extra = {"duplicate": True} if made["duplicate"] else {}
        if made["documents"] is not None:
            extra["documents"] = made["documents"]
        return {**answer(made["team"]["team_id"]), **extra}

    def then_show(change):
        """Do a change, then answer with the whole team as it is now."""
        def call(ctx):
            change(ctx.team["team_id"], ctx)
            return answer(ctx.team["team_id"])
        return call

    def delete(ctx):
        service.delete(ctx.team["team_id"])
        return {"deleted": ctx.team["team_id"]}

    def opened(ctx):
        service.opened(ctx.team["team_id"])

    one = "/teams/{team_id}"
    frame.add(router, "GET", "/teams", show_list, "brain")
    # Before /teams/{team_id}, or "unread" would be taken for a team.
    frame.add(router, "GET", "/teams/unread",
              lambda ctx: {"teams": views.unread_teams(ctx.brain)}, "any")
    frame.add(router, "POST", "/teams", create, "brain")
    frame.add(router, "GET", one, lambda ctx: views.page(ctx.team["team_id"]))
    frame.add(router, "PATCH", one, then_show(lambda team, ctx: service.update(team, ctx.body)))
    frame.add(router, "DELETE", one, delete)
    frame.add(router, "POST", one + "/members", then_show(
        lambda team, ctx: service.add_member(team, ctx.body.get("slug"))))
    frame.add(router, "DELETE", one + "/members/{agent_key}", then_show(
        lambda team, ctx: service.remove_member(team, ctx.path["agent_key"])))
    frame.add(router, "POST", one + "/leader", then_show(
        lambda team, ctx: service.set_leader(team, ctx.body.get("agent_key"))))
    frame.add(router, "POST", one + "/caps", then_show(
        lambda team, ctx: service.set_caps(team, ctx.body.get("caps"))))
    frame.add(router, "POST", one + "/pin", lambda ctx: {
        "pinned": service.pin(ctx.team["team_id"], flag(ctx.body.get("on")))})
    frame.add(router, "POST", one + "/mute", lambda ctx: {
        "muted": service.mute(ctx.team["team_id"], flag(ctx.body.get("on")))})
    frame.add(router, "POST", one + "/opened", opened)
    frame.add(router, "POST", one + "/work_mode", lambda ctx: {
        "work_mode": service.set_work_mode(ctx.team["team_id"], ctx.body.get("mode"))})
    return router
