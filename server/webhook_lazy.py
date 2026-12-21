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


class _Deps:
    """Placeholder for ``feature.deps`` until the platform exists.

    Values set early (main assigns ``incident_hook``) are held and copied onto the real deps when
    the platform is built; from then on every read and write goes to the real deps.
    """

    def __init__(self, owner: LazyWebhooks):
        object.__setattr__(self, '_lazy', owner)
        object.__setattr__(self, '_early', {})

    def __setattr__(self, name: str, value: Any) -> None:
        feature = self._lazy._feat
        if feature is None:
            self._early[name] = value
            return
        setattr(feature.deps, name, value)

    def __getattr__(self, name: str) -> Any:
        feature = self._lazy._feat
        if feature is not None:
            return getattr(feature.deps, name)
        if name not in self._early:
            return self._lazy._dep_values.get(name)
        return self._early[name]


class LazyWebhooks:
    """Stands in for WebhookFeature and builds the real one on first need."""

    def __init__(self, kwargs: dict):
        self._dep_values = dict(kwargs)
        self._feat = None
        self._endpoints: dict = {}
        self._building = threading.Lock()
        self.deps = _Deps(self)

    def _make_feature(self):
        import webhook_triggers

        settings = webhook_triggers.WebhookDeps(**self._dep_values)
        feature = webhook_triggers.WebhookFeature(settings)
        for name, value in self.deps._early.items():
            setattr(feature.deps, name, value)
        self._endpoints = {route.name: route.endpoint for route in feature.router.routes}
        return feature

    def get(self):
        """The real WebhookFeature, built once even if a request and startup race for it."""
        built = self._feat
        if built is not None:
            return built
        with self._building:
            if self._feat is None:
                self._feat = self._make_feature()
        return self._feat

    def __getattr__(self, name: str) -> Any:
        # Anything not defined here (store(), start(), ...) is the real feature's.
        return getattr(self.get(), name)

    async def call(self, name: str, request):
        import inspect

        from fastapi.encoders import jsonable_encoder
        from starlette.responses import JSONResponse, Response

        self.get()
        handler = self._endpoints[name]
        if inspect.signature(handler).parameters:
            result = await handler(request)
        else:
            result = await handler()
        return result if isinstance(result, Response) else JSONResponse(jsonable_encoder(result))


def _route_endpoint(lazy: LazyWebhooks, name: str, method: str):
    async def endpoint(request):
        # Starlette would answer HEAD on a GET route by itself. The real routes never did, and a
        # HEAD on a raw view or an export would write a pointless audit row.
        if request.method == method:
            return await lazy.call(name, request)
        from starlette.responses import Response

        return Response(status_code=405, headers={'allow': method})

    endpoint.__name__ = name
    return endpoint


def register(app, deps_kwargs: dict) -> LazyWebhooks:
    """Add the bare routes now, build the platform at startup; ``deps_kwargs`` feed WebhookDeps."""
    from starlette.routing import Route

    lazy = LazyWebhooks(deps_kwargs)
    app.router.routes.extend(
        Route(
            path,
            _route_endpoint(lazy, name, method),
            methods=[method],
            name=name,
            include_in_schema=False,
        )
        for path, method, name in ROUTES
    )

    @app.on_event('startup')
    async def _webhooks_start():
        lazy.get().start()

    @app.on_event('shutdown')
    async def _webhooks_stop():
        feature = lazy._feat
        if feature is not None and feature._sweeper:
            feature._sweeper.cancel()

    return lazy
