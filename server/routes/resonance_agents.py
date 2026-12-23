"""Web addresses of the Auto page. All store and disk work leaves the event loop."""
import asyncio
import inspect
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import agent_roster as files
from goal_base import CHANGED, NOT_FOUND, Actor, Refused

log = logging.getLogger(__name__)

PACKET = {"type": "resonance_agents"}
OWNER = "owner"

ERRORS = {
    "brain": ("Không tìm thấy bộ não.", "Brain not found."),
    "slug_missing": ("Thiếu tên trợ lý.", "The agent name is missing."),
    "agent_file_missing": ("Không tìm thấy file của trợ lý.", "The agent's file was not found."),
    "core_always_on": ("Auto của Naota Core luôn chạy.", "Naota Core's Auto is always on."),
    "agent_missing": ("Trợ lý này đang chờ bạn xác nhận.", "This agent is waiting for your answer."),
    "agent_unknown": ("Không tìm thấy trợ lý.", "Agent not found."),
    "not_waiting": ("Trợ lý này không chờ xác nhận.", "This agent is not waiting for an answer."),
    "revision_missing": ("Thiếu số bản của mục tiêu.", "The goal's revision is missing."),
    "agent_invalid": ("Trợ lý không nhận được mục tiêu.", "That agent cannot take the goal."),
    "goal_unknown": ("Không tìm thấy mục tiêu.", "Goal not found."),
    "goal_changed": ("Mục tiêu đã đổi, hãy xem lại.", "The goal has changed, look again."),
    "already_assigned": ("Mục tiêu đã có trợ lý.", "The goal already has an agent."),
    "reviewer_gone": ("Đã bỏ người soát. Hãy giao một việc kiểm cho trợ lý.",
                      "Reviewers are gone. Give an agent a checking task instead."),
}


def is_on(value):
    return str(value).strip().lower() in ("1", "true", "on", "yes")


class AgentPage:
    """What the addresses do, in plain blocking code. `app` supplies the rest of the
    application; see cach-noi.md for each member."""

    def __init__(self, registry, sessions, app):
        self.registry, self.sessions, self.app = registry, sessions, app

    def sync(self, brain, rows=None):
        """Match registry and files; also run before and after a pack changes."""
        rows = self.app.read_agents(brain) if rows is None else rows
        names = {r["slug"] for r in rows}
        if files.has_file(brain, files.CORE):
            names.add(files.CORE)
        packs = self._packs(brain)
        return names, packs or {}, self.registry.reconcile(brain, names, packs)

    def _packs(self, brain):
        try:
            return dict(self.app.packs_of(brain))
        except Exception:
            log.exception("pack table unreadable")
            return None

    def _pack_name(self, pack):
        if not pack or any(mark in pack for mark in ("/", "\\", "..")):
            return pack
        try:
            return self.app.pick(*self.app.pack_names(pack)) or pack
        except Exception:
            return pack

    def _session(self, session_id):
        return self.app.load_session(session_id) if session_id else None

    def listing(self, brain, slug="", session_id=""):
        app = self.app
        rows = app.read_agents(brain)
        names, packs, _ = self.sync(brain, rows)
        lines = files.roster_with_core(rows, lambda: app.read_core(brain), app.main_model,
                                       app.provider_of, app.provider_label)
        known, counts, unassigned = {}, {}, 0
        store = self.registry.store
        if store.exists():
            with store.reading() as c:
                known = {a["slug"]: a for a in self.registry.all(brain, conn=c)}
                counts, unassigned = self.registry.goals_open(brain, c)
        agents = []
        for line in lines:
            agent = known.get(line["slug"]) or {}
            pack = packs.get(line["slug"], "")
            agents.append({
                "slug": line["slug"], "name": line["name"],
                "support": files.support(line["provider"], app.tool_support),
                "registered": bool(agent), "agent_key": agent.get("agent_key", ""),
                "enabled": agent.get("enabled", False),
                "status": agent.get("status", "unregistered"),
                "config_version": agent.get("config_version", 0),
                "goals_open": counts.get(agent.get("agent_key"), 0),
                "reviewer": None, "pack": pack, "pack_name": self._pack_name(pack)})
        orphans = [{"slug": a["slug"], "agent_key": a["agent_key"], "status": a["status"],
                    "enabled": a["enabled"], "goals_open": counts.get(a["agent_key"], 0)}
                   for a in known.values() if a["slug"] not in names]
        return {"ok": True, "agents": agents, "orphans": orphans, "unassigned": unassigned,
                "legacy_brain_switch": files.legacy_switch(brain),
                "session": self.sessions.state(session_id, self._session(session_id),
                                               brain, slug)}

    def toggle(self, brain, slug, enabled, session_id):
        actor = Actor(OWNER, OWNER, brain)
        change = self.registry.set_enabled(actor, slug, enabled)
        session = None
        if enabled:
            session = self.sessions.state(session_id, self._session(session_id), brain,
                                          slug.strip(), pin=True, by=actor.by)
        reply = {"ok": True, "agent": change["agent"], "session": session}
        if change["woke"] is False:
            reply["wake_failed"] = True
        return reply

    def confirm(self, brain, key, same, pack):
        actor = Actor(OWNER, OWNER, brain)
        if not self.registry.store.exists():
            raise Refused(NOT_FOUND, "agent_unknown")
        if pack:
            done = self.registry.confirm_pack(actor, pack, self._packs(brain) or {})
            return {"ok": True, "agents": done, "confirmed": len(done)}
        change = self.registry.confirm(actor, key, same)
        reply = {"ok": True, "agent": change["agent"]}
        if change["woke"] is False:
            reply["wake_failed"] = True
        return reply

    def assign(self, brain, goal_id, key, revision):
        self.registry.assign_goal(Actor(OWNER, OWNER, brain), goal_id, key, revision)
        return {"ok": True, "goal": self.app.goal_card(goal_id, brain)}


async def _body(request):
    """JSON or a form; anything broken counts as empty."""
    try:
        if "json" in request.headers.get("content-type", ""):
            data = await request.json()
        else:
            data = dict(await request.form())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _text(data, name):
    value = data.get(name)
    return str(value).strip() if isinstance(value, (str, int)) else ""


def build_router(page):
    router, app = APIRouter(), page.app

    def fail(status, code, **extra):
        pair = ERRORS.get(code) or ("Không làm được.", "That did not work.")
        return JSONResponse(dict({"ok": False, "error": app.pick(*pair)}, **extra), status)

    def refusal(refused, brain, goal_id):
        code, agent = refused.code, refused.agent
        if goal_id and refused.kind == CHANGED:
            return fail(409, code, goal=app.goal_card(goal_id, brain))
        if refused.kind == NOT_FOUND:
            return fail(404, code)
        if goal_id:
            return fail(400, "agent_invalid")
        if code in ("slug_missing", "core_always_on"):
            return fail(400 if code == "slug_missing" else 403, code)
        return fail(409, code, **({"agent": agent} if agent else {}))

    async def answer(raw_brain, work, tell=False, goal_id=""):
        def run():
            brain = app.find_brain(raw_brain)
            if not brain:
                return fail(404, "brain"), False
            try:
                return work(brain), True
            except Refused as refused:
                return refusal(refused, brain, goal_id), False
        reply, done = await asyncio.to_thread(run)
        if tell and done:
            await broadcast()
        return reply

    async def broadcast():
        try:
            sent = app.broadcast(dict(PACKET))
            if inspect.isawaitable(sent):
                await sent
        except Exception:
            log.exception("could not tell the open pages")

    async def packs_changed(brain):
        """Await this after installing or removing a pack."""
        _, _, (lost, returned) = await asyncio.to_thread(page.sync, brain)
        if lost or returned:
            await broadcast()
        return lost, returned

    router.packs_changed = packs_changed

    @router.get("/resonance/agents")
    async def list_agents(brain: str = "", slug: str = "", session_id: str = ""):
        return await answer(brain, lambda b: page.listing(b, slug.strip(), session_id))

    async def posted(request, work, **options):
        data = await _body(request)
        raw = request.query_params.get("brain") or _text(data, "brain")
        return await answer(raw, lambda brain: work(brain, data), **options)

    @router.post("/resonance/agents/toggle")
    async def toggle(request: Request):
        return await posted(request, lambda brain, d: page.toggle(
            brain, _text(d, "slug"), is_on(d.get("enabled")), _text(d, "session_id")), tell=True)

    @router.post("/resonance/agents/confirm")
    async def confirm(request: Request):
        return await posted(request, lambda brain, d: page.confirm(
            brain, _text(d, "agent_key"), is_on(d.get("same")), _text(d, "pack")), tell=True)

    @router.post("/goals/{goal_id}/assign")
    async def assign(goal_id: str, request: Request):
        def work(brain, data):
            try:
                revision = int(_text(data, "expected_revision"))
            except ValueError:
                return fail(400, "revision_missing")
            return page.assign(brain, goal_id, _text(data, "agent_key"), revision)
        return await posted(request, work, goal_id=goal_id)

    @router.post("/resonance/agents/reviewer")
    async def reviewer(request: Request):
        def work(_brain, data):
            if _text(data, "reviewer_slug"):
                return fail(410, "reviewer_gone", removed=True)
            return {"ok": True, "pair": None, "removed": True}
        return await posted(request, work)

    @router.get("/resonance/settings")
    async def read_settings(brain: str = ""):
        return await answer(brain, lambda b: {
            "ok": True, "enabled": files.legacy_switch(b), "legacy": True})

    @router.post("/resonance/settings")
    async def write_settings(request: Request):
        return await posted(request, lambda brain, d: {
            "ok": True, "enabled": files.set_legacy_switch(brain, is_on(d.get("enabled")))})

    return router
