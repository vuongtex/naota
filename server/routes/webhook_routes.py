"""Addresses of the webhook group: the public door, and the management pages behind sign-in."""
import re
import time

from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse

from webhook_config import ConfigProblem
from webhook_json import BodyError, dumps, loads, parse_number, whole, MISSING
from webhook_words import ADMIN, say

_UNSEEN = {"include_in_schema": False}


def _json(body, status=200, headers=None):
    return Response(dumps(body).encode("utf-8", "replace"), status, headers, "application/json")


def door_router(hub):
    """Only one address lives under /hooks/, because the app opens that prefix to strangers."""
    router, doors = APIRouter(), []

    @router.post("/hooks/{hook_id}", **_UNSEEN)
    async def receive(hook_id: str, request: Request):
        if not doors:
            from webhook_intake import Door
            doors.append(Door(hub))
        headers = {k: v for k, v in request.headers.items()}
        headers["x-forwarded-for"] = ",".join(request.headers.getlist("x-forwarded-for"))
        answer = await doors[0].receive(hook_id, headers=headers, token=request.query_params.get("token"),
                                        peer=request.client.host if request.client else "", chunks=request.stream())
        return _json(answer.body, answer.status, answer.headers)

    return router


def _number(text, low, high, fallback):
    """A number from an address, or the fallback when it is broken."""
    number = whole(parse_number(text or ""))
    return fallback if number is None else max(low, min(high, number))


def _moment(text):
    number = parse_number(text or "")
    return None if number is MISSING else float(number)


def admin_router(hub):
    from webhook_admin import Admin
    from webhook_deliver import ask
    from webhook_owner import Refusal
    import webhook_journal as journal
    import webhook_owner as owner
    from webhook_runner import job_for
    from webhook_masking import Masker
    from webhook_store import ConfigError, StoreError
    from webhook_vault import VaultError

    router, admin = APIRouter(), Admin(hub)

    def words(key, **slots):
        return say(hub.deps.pick, ADMIN, key, **slots) if key in ADMIN else key

    async def data_of(request):
        """The JSON body. Anything sent as another type counts as empty: a stranger's page cannot post forms here."""
        if request.method != "POST":
            return {}
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind != "application/json" and not kind.endswith("+json"):
            return {}
        try:
            data = loads((await request.body()).decode("utf-8"))
        except (BodyError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def route(method, path):
        """Register a handler `fn(data, query)`; every expected trouble becomes a clear JSON answer."""
        def add(fn):
            async def handle(request: Request):
                try:
                    data = await data_of(request)
                    await hub.ready()
                    out = await fn(data, request.query_params)
                except ConfigProblem as problem:
                    return _json({"ok": False, "error": words(problem.key, **problem.slots)}, problem.status)
                except Refusal as refusal:
                    return _json({"ok": False, "error": refusal.code, **refusal.more}, refusal.status)
                except (StoreError, ConfigError, VaultError):
                    return _json({"ok": False, "error": words("store_down")}, 503)
                if isinstance(out, Response):
                    return out
                if hub.deps.base_url and out:
                    base = str(await ask(hub.deps.base_url, request)).rstrip("/")
                    for hook in out.get("hooks") or ([out["hook"]] if "hook" in out else []):
                        hook["url"] = base + hook["url"]
                return _json({"ok": True, **(out or {})})
            router.add_api_route(path, handle, methods=[method], name=fn.__name__, **_UNSEEN)
            return fn
        return add

    # ---- webhooks ----

    @route("GET", "/webhooks")
    async def list_hooks(_data, query):
        return {"hooks": await hub.db(admin.list, query.get("brain", ""))}

    @route("POST", "/webhooks")
    async def create(data, _query):
        hook, token = await admin.create(data)
        return {"hook": hook, "token": token}

    @route("POST", "/webhooks/update")
    async def edit(data, _query):
        return {"hook": await admin.edit(data)}

    @route("POST", "/webhooks/pause")
    async def pause(data, _query):
        hook = await hub.db(hub.store.hook, str(data.get("id") or ""))
        if not hook:
            raise Refusal(404, "not found")
        return {"hook": await admin.pause(hook, data.get("paused", True))}

    @route("POST", "/webhooks/rotate")
    async def rotate(data, _query):
        hook, token = await admin.rotate_token(data.get("id"))
        return {"hook": hook, "token": token}

    @route("POST", "/webhooks/delete")
    async def remove(data, _query):
        return {"ok": await admin.remove(data.get("id"))}

    @route("POST", "/webhooks/secrets/rotate")
    async def rotate_vault(_data, _query):
        try:
            return {"rewrapped": await admin.rotate_vault()}
        except VaultError as error:
            raise Refusal(409, str(error)) from None

    @route("GET", "/webhooks/tools")
    async def tools(_data, query):
        brain, level = query.get("brain"), query.get("level")
        if query.get("id"):
            hook = await hub.db(hub.store.hook, query["id"])
            if not hook:
                raise ConfigProblem("hook_not_found", 404)
            brain, level = brain if brain is not None else hook["brain"], level or (hook["cfg"] or {}).get("level")
        return {"tools": await admin.tools(brain or "", level or "full")}

    @route("POST", "/webhooks/simulate")
    async def simulate(data, _query):
        return await admin.simulate(data)

    @route("POST", "/webhooks/test")
    async def test(data, _query):
        out = await admin.test(data)
        if "preview" in out:
            return out
        from webhook_intake import answer_for
        answer = answer_for(out)
        return _json(answer.body, 200 if answer.status == 202 else answer.status, answer.headers)

    @route("POST", "/webhooks/tool_try")
    async def tool_try(data, _query):
        return await admin.tool_try(data)

    # ---- the log ----

    @route("GET", "/webhooks/health")
    async def health(_data, query):
        return {"health": await hub.db(journal.health, hub.store, query.get("hook", ""), hub.deps.clock(), hub.ack_ms)}

    @route("GET", "/webhooks/audit")
    async def audit_log(_data, query):
        return {"items": await hub.db(journal.audit_rows, hub.store, query.get("hook", ""), _number(query.get("limit"), 1, 500, 100))}

    @route("GET", "/webhooks/events")
    async def events(_data, query):
        if query.get("before") and not re.fullmatch(r"\d+(\.\d+)?(e\+?\d+)?_\d{1,18}", query["before"]):
            raise Refusal(400, "before is not a cursor from this list")
        return await hub.db(lambda: journal.list_events(
            hub.store, **{k: query.get(k, "") for k in ("hook", "brain", "status", "q", "before")}, since=_moment(query.get("since")),
            until=_moment(query.get("until")), limit=_number(query.get("limit"), 1, 100, 20)))

    @route("GET", "/webhooks/events/export")  # before {event_id}: this word is never an event
    async def export(_data, query):
        form = query.get("format") or "jsonl"
        if form not in ("jsonl", "csv"):
            raise Refusal(400, "format must be jsonl or csv")
        hook, brain, body, raw = query.get("hook", ""), query.get("brain", ""), query.get("body") in ("1", "true"), query.get("raw") in ("1", "true")
        if raw or body:
            await hub.db(admin._note, "export_raw" if raw else "export_masked", hook)
        pick = {"hook": hook, "brain": brain, "since": _moment(query.get("since")), "until": _moment(query.get("until")), "body": body, "raw": raw}

        async def pages():
            after, first = None, True
            while first or after:
                rows, after = await hub.db(lambda: journal.export_page(hub.store, after, **pick))
                yield (await hub.db(journal.export_lines, rows, form, body, first)).encode("utf-8", "replace")
                first = False

        name = re.sub(r"[^\w.-]+", "-", hook or brain or "all", flags=re.A).strip("-.")[-60:] or "all"
        name = f"webhook-{name}-{time.strftime('%Y%m%d', time.localtime(hub.deps.clock()))}.{form}"
        return StreamingResponse(pages(), media_type="text/csv; charset=utf-8" if form == "csv" else "application/x-ndjson",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff"})

    # One event is read below, outside `route`, because its address carries the id.

    async def one_event(event_id: str, request: Request):
        try:
            await hub.ready()
            raw = request.query_params.get("raw") in ("1", "true")
            event = await hub.db(journal.get_event, hub.store, event_id, raw)
            if event and raw:
                await hub.db(admin._note, "view_raw", event["hook_id"], event_id)
        except StoreError:
            return _json({"ok": False, "error": words("store_down")}, 503)
        return _json({"ok": True, "event": event}) if event else _json({"ok": False, "error": "not found"}, 404)

    # ---- the owner's decisions ----

    async def decide(fn, *args):
        out = await hub.db(fn, hub.store, *args)
        hub.wake()
        return out

    @route("POST", "/webhooks/events/retry")
    async def retry(data, _query):
        await decide(owner.retry, data.get("id"))

    @route("POST", "/webhooks/events/approve")
    async def approve(data, _query):
        await decide(owner.approve, data.get("id"), data.get("action"), data.get("decision"))

    @route("POST", "/webhooks/events/resolve")
    async def resolve(data, _query):
        await decide(owner.resolve, data.get("id"), data.get("outcome"), data.get("note"))

    @route("POST", "/webhooks/events/delete")
    async def delete(data, _query):
        await decide(owner.delete, data.get("id"))

    @route("POST", "/webhooks/events/close_failed")
    async def close_failed(data, _query):
        return {"closed": await decide(owner.close_failed, data.get("hook"))}

    @route("POST", "/webhooks/events/retry_blocked")
    async def retry_blocked(data, _query):
        return {"queued": await decide(owner.retry_blocked, data.get("hook"))}

    @route("POST", "/webhooks/events/replay")
    async def replay(data, _query):
        if data.get("confirm"):
            if data.get("revision") is None:
                raise Refusal(400, "revision required: preview first")
            revision = whole(data["revision"]) if not isinstance(data["revision"], str) else whole(parse_number(data["revision"]))
            if revision is None:
                raise Refusal(400, "revision must be a number")
            seen = await decide(owner.replay, data.get("id"), revision)
            return {"generation": seen["generation"], "may_repeat": seen["may_repeat"]}
        seen = await hub.db(owner.preview_replay, hub.store, data.get("id"))

        def show():
            masker, event, hook, verdict = Masker(), seen["event"], seen["hook"], seen["verdict"]
            job = job_for(event, hook, hook["cfg"], verdict)
            event = {**event, "generation": seen["generation"]}
            if verdict["doc"] is not MISSING:
                masker.document(verdict["doc"])
            return [{**admin.entry(e, job, event, masker), "already_succeeded": e["already_succeeded"], "may_have_acted": e["may_have_acted"]}
                    for e in seen["plan"]]

        verdict = seen["verdict"]
        return {"decision": verdict["decision"], "reason": verdict["reason"], "revision": seen["hook"]["revision"], "level": seen["level"],
                "generation": seen["generation"], "deliveries": await hub.db(show), "may_repeat": seen["may_repeat"],
                "duplicate_of": seen["duplicate_of"]}

    router.add_api_route("/webhooks/events/{event_id}", one_event, methods=["GET"], **_UNSEEN)
    return router
