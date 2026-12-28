"""Joins the webhook group to the app.

The app gets the addresses at once, as light routes; the store, the runner and the management code are
loaded when the server starts, or by the first request that comes earlier. Loading them with the rest
of `main` would slow every start.
"""
import asyncio
import contextvars
import inspect
import types

# (method, path, name). The order is the matching order: a fixed word stands before {event_id}.
ADDRESSES = [
    ("POST", "/hooks/{hook_id}", "hooks_receive"),
    ("GET", "/webhooks", "webhooks_list"),
    ("POST", "/webhooks", "webhooks_create"),
    *[("POST", f"/webhooks/{word}", f"webhooks_{word}") for word in ("update", "pause", "rotate", "delete", "test")],
    ("GET", "/webhooks/events", "webhooks_events"),
    ("GET", "/webhooks/events/export", "webhooks_events_export"),
    ("GET", "/webhooks/health", "webhooks_health"),
    ("GET", "/webhooks/audit", "webhooks_audit"),
    ("GET", "/webhooks/events/{event_id}", "webhooks_event"),
    ("POST", "/webhooks/simulate", "webhooks_simulate"),
    *[("POST", f"/webhooks/events/{word}", f"webhooks_event_{word}") for word in ("retry", "replay", "delete")],
    *[("POST", f"/webhooks/events/{word}", f"webhooks_events_{word}") for word in ("close_failed", "retry_blocked")],
    ("POST", "/webhooks/events/approve", "webhooks_event_approve"),
    ("POST", "/webhooks/secrets/rotate", "webhooks_secrets_rotate"),
    ("POST", "/webhooks/events/resolve", "webhooks_event_resolve"),
    ("GET", "/webhooks/tools", "webhooks_tools"),
    ("POST", "/webhooks/tool_try", "webhooks_tool_try"),
]


class WebhookPart:
    """`deps` holds what the app hands in and may be changed at any time, also after the start."""

    def __init__(self, **handed):
        self.deps = types.SimpleNamespace(incident_hook=None, http_transport=None, resolve=None, **handed)
        self._hub = None
        self._answers = {}

    @property
    def hub(self):
        if self._hub is None:
            from routes.webhook_routes import admin_router, door_router
            from webhook_hub import WebhookHub

            hub = WebhookHub(**self._links())
            for router in (door_router(hub), admin_router(hub)):
                for route in router.routes:
                    for method in route.methods:
                        self._answers[method, route.path] = route.endpoint
            self._hub = hub
        return self._hub

    async def answer(self, method, path, request):
        self.hub  # noqa: B018 - fills the table
        return await self._answers[method, path](request=request, **request.path_params)

    def _links(self):
        import localefmt

        deps = self.deps
        return {
            "state_dir": lambda: deps.state_dir(),
            "pick": localefmt.chu,
            "owner_zone": localefmt.tz,
            "base_url": lambda request: deps.base_url(request),
            "run_ai": self._run_ai,
            "run_workflow": self._run_workflow,
            "workflow_exists": lambda brain, name: deps.workflow_exists(brain, name),
            "send": self._send,
            "plugin_handler": self._plugin_handler,
            "call_tool": self._call_tool,
            "list_tools": self._list_tools,
            "brain_ok": lambda brain: deps.brain_exists(brain),
            "incident": self._incident,
            "v4_in_v6": _inner_v4,
            "transport": deps.http_transport,
            "resolve": deps.resolve,
        }

    # Coroutine functions: each stays on the app's loop, where the code behind it expects to be.

    async def _run_ai(self, brain, text, level):
        return await self.deps.run_task(brain, text, level)

    async def _run_workflow(self, brain, name, text, level):
        return await self.deps.run_workflow(brain, name, text, level)

    async def _call_tool(self, brain, level, name, args):
        return await self.deps.call_tool(brain, level, name, args)

    async def _list_tools(self, brain, level):
        return [{"name": tool.get("fn") or "", "description": tool.get("description") or "", "inputSchema": tool.get("schema") or {}}
                for tool in await self.deps.list_tools(brain, level) or [] if tool.get("fn")]

    async def _send(self, message):
        return await self.deps.send(message["chat_id"], message["text"], viec=message["viec"], web=message["web"],
                                    brain=message["brain"], dedup=message["key"])

    async def _incident(self, info):
        report = self.deps.incident_hook
        if report:
            report(info["kind"], info["id"], brain=info["brain"], title=info["name"], error=info["error"], request=info["request"])

    async def _plugin_handler(self, brain, plugin, name):
        """The handler with its plugin's own context. Tools it calls are held to the lower of the two levels."""
        found = await asyncio.to_thread(self.deps.plugin_handler, brain, plugin, name)
        if not found:
            return None
        import plugin_tool_calls

        handler, loop, declared = found["handler"], asyncio.get_running_loop(), found.get("min_mode") or "full"
        around = contextvars.copy_context()

        def held(envelope):
            plugin_tool_calls.bind(envelope["level"], declared, loop)
            return handler(envelope, found.get("ctx"))

        if inspect.iscoroutinefunction(handler):
            async def call(envelope, _ctx):
                token = plugin_tool_calls.bind(envelope["level"], declared)
                try:
                    return await handler(envelope, found.get("ctx"))
                finally:
                    plugin_tool_calls.reset(token)
        else:
            def call(envelope, _ctx):
                return around.copy().run(held, envelope)
        return {"call": call, "min_mode": declared, "schema": found.get("schema"), "uses_ai": bool(found.get("ai")),
                "idempotent": bool(found.get("idempotent", True))}

    # ---- life ----

    async def start(self):
        await self.hub.start()

    async def stop(self):
        if self._hub:
            await self._hub.stop()


def _inner_v4(address):
    import ip_safety

    inner = [ip for ip in ip_safety.embedded_ipv4s(str(address)) if ip.version == 4]
    return inner[0] if inner else None


def register(app, **handed):
    from starlette.responses import Response
    from starlette.routing import Route

    part = WebhookPart(**handed)

    def light(method, path):
        async def answer(request):
            if request.method != method:  # HEAD on a GET address would leave export and raw-view marks
                return Response(status_code=405, headers={"allow": method})
            return await part.answer(method, path, request)
        return answer

    app.router.routes.extend(Route(path, light(method, path), methods=[method], name=name, include_in_schema=False)
                             for method, path, name in ADDRESSES)
    app.on_event("startup")(part.start)
    app.on_event("shutdown")(part.stop)
    return part
