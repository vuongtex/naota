"""Register the webhook routes at start-up while the webhook platform itself stays unloaded.

``import main`` must stay cheap (tests/python/test_khoi_dong_nhe.py). The webhook platform is seven
modules with 22 FastAPI routes, about 10 ms on every start, and the start-up check already runs
close to its limit. So every webhook route is added here as a bare Starlette route; its endpoint
imports ``webhook_triggers``, builds the feature once and hands the request to the real handler.
The platform gets built on the server's startup event (its worker is started there anyway), or
by the first webhook request if that comes earlier, so in practice nobody waits for it.

ROUTES must list the feature's own routes in the same order with the same names;
``test_webhook_spec_review`` compares them.
"""

from __future__ import annotations

import threading
from typing import Any

ROUTES = (
    ('/hooks/{hook_id}', 'POST', 'hooks_receive'),
    ('/webhooks', 'GET', 'webhooks_list'),
    ('/webhooks', 'POST', 'webhooks_create'),
    ('/webhooks/update', 'POST', 'webhooks_update'),
    ('/webhooks/pause', 'POST', 'webhooks_pause'),
    ('/webhooks/rotate', 'POST', 'webhooks_rotate'),
    ('/webhooks/delete', 'POST', 'webhooks_delete'),
    ('/webhooks/test', 'POST', 'webhooks_test'),
    ('/webhooks/events', 'GET', 'webhooks_events'),
    ('/webhooks/events/export', 'GET', 'webhooks_events_export'),
    ('/webhooks/health', 'GET', 'webhooks_health'),
    ('/webhooks/audit', 'GET', 'webhooks_audit'),
    ('/webhooks/events/{event_id}', 'GET', 'webhooks_event'),
    ('/webhooks/simulate', 'POST', 'webhooks_simulate'),
    ('/webhooks/events/retry', 'POST', 'webhooks_event_retry'),
    ('/webhooks/events/replay', 'POST', 'webhooks_event_replay'),
    ('/webhooks/events/delete', 'POST', 'webhooks_event_delete'),
    ('/webhooks/events/close_failed', 'POST', 'webhooks_events_close_failed'),
    ('/webhooks/events/retry_blocked', 'POST', 'webhooks_events_retry_blocked'),
    ('/webhooks/events/approve', 'POST', 'webhooks_event_approve'),
    ('/webhooks/secrets/rotate', 'POST', 'webhooks_secrets_rotate'),
    ('/webhooks/events/resolve', 'POST', 'webhooks_event_resolve'),
    ('/webhooks/tools', 'GET', 'webhooks_tools'),
    ('/webhooks/tool_try', 'POST', 'webhooks_tool_try'),
)


class _HeldDeps:
    """What ``feature.deps`` looks like before the platform is built.

    Anything assigned this early (main sets ``incident_hook``) is kept aside and copied onto the
    real deps at build time. After the build, reads and writes pass straight through to them.
    """

    def __init__(self, owner: LazyWebhooks):
        object.__setattr__(self, '_lazy', owner)
        object.__setattr__(self, '_early', {})

    def __getattr__(self, name: str) -> Any:
        real = self._lazy._feat
        if real is not None:
            return getattr(real.deps, name)
        early = self._early
        return early[name] if name in early else self._lazy._dep_values.get(name)

    def __setattr__(self, name: str, value: Any) -> None:
        real = self._lazy._feat
        if real is not None:
            setattr(real.deps, name, value)
        else:
            self._early[name] = value


class LazyWebhooks:
    """Takes the place of WebhookFeature; the real feature is built the first time it is needed."""

    def __init__(self, kwargs: dict):
        self._dep_values = dict(kwargs)
        self._building = threading.Lock()
        self._feat = None
        self._endpoints: dict = {}
        self.deps = _HeldDeps(self)

    def _build(self):
        import webhook_triggers

        real = webhook_triggers.WebhookFeature(webhook_triggers.WebhookDeps(**self._dep_values))
        for name, value in self.deps._early.items():
            setattr(real.deps, name, value)
        self._endpoints = {route.name: route.endpoint for route in real.router.routes}
        self._feat = real
        return real

    def get(self):
        """The real WebhookFeature. A request racing the startup event still builds it only once."""
        real = self._feat
        if real is None:
            with self._building:
                real = self._feat if self._feat is not None else self._build()
        return real

    def __getattr__(self, name: str) -> Any:
        # Whatever this class does not define (store(), start(), ...) belongs to the real feature.
        return getattr(self.get(), name)

    async def call(self, name: str, request):
        import inspect

        self.get()
        handler = self._endpoints[name]
        args = (request,) if inspect.signature(handler).parameters else ()
        return _as_response(await handler(*args))


def _as_response(result):
    from fastapi.encoders import jsonable_encoder
    from starlette.responses import JSONResponse, Response

    if isinstance(result, Response):
        return result
    return JSONResponse(jsonable_encoder(result))


def _route_endpoint(stand_in: LazyWebhooks, name: str, method: str):
    async def endpoint(request):
        # A GET route in Starlette also answers HEAD on its own. The real routes never did, and a
        # HEAD on an export or a raw view would only leave a useless audit row behind.
        if request.method != method:
            from starlette.responses import Response

            return Response(status_code=405, headers={'allow': method})
        return await stand_in.call(name, request)

    endpoint.__name__ = name
    return endpoint


def register(app, deps_kwargs: dict) -> LazyWebhooks:
    """Add the bare routes right away and build the platform at startup.

    ``deps_kwargs`` are the WebhookDeps arguments.
    """
    from starlette.routing import Route

    stand_in = LazyWebhooks(deps_kwargs)
    for path, method, name in ROUTES:
        app.router.routes.append(
            Route(
                path,
                _route_endpoint(stand_in, name, method),
                methods=[method],
                name=name,
                include_in_schema=False,
            )
        )

    @app.on_event('startup')
    async def _build_and_start_webhooks():
        stand_in.get().start()

    @app.on_event('shutdown')
    async def _stop_webhook_sweeper():
        real = stand_in._feat
        if real is not None and real._sweeper:
            real._sweeper.cancel()

    return stand_in
