"""Webhook routes that exist from the first moment, while the webhook platform loads later.

Why
---
``import main`` has a start-up time budget (tests/python/test_khoi_dong_nhe.py) and is already
near it. Loading the webhook platform means seven modules and 22 FastAPI routes, roughly 10 ms
paid on every boot. So main only gets thin Starlette routes from here. Each one, when hit, makes
sure the real feature exists (``webhook_triggers``), then forwards the request to the feature's
own handler of the same name.

When the platform is built
--------------------------
On the server's startup event, because its sweeper is started there in any case. If a webhook
request somehow arrives first, that request builds it. Either way the build happens once.

The table
---------
``ROUTES`` repeats the feature's route list: same order, same method, same name.
``test_webhook_spec_review`` checks the two against each other.
"""

from __future__ import annotations

import inspect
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


class _DepsProxy:
    """Stands in for ``feature.deps`` until the platform exists.

    main assigns ``incident_hook`` long before any build. Such early assignments are parked in
    ``_early`` and replayed onto the real WebhookDeps when it is created; reads fall back to the
    constructor arguments. Once the real feature is there, every get and set goes to its deps.
    """

    def __init__(self, owner: LazyWebhooks):
        object.__setattr__(self, '_owner', owner)
        object.__setattr__(self, '_early', {})

    def _real_deps(self):
        built = self._owner._feat
        return None if built is None else built.deps

    def __getattr__(self, name: str) -> Any:
        deps = self._real_deps()
        if deps is not None:
            return getattr(deps, name)
        if name in self._early:
            return self._early[name]
        return self._owner._dep_values.get(name)

    def __setattr__(self, name: str, value: Any) -> None:
        deps = self._real_deps()
        if deps is None:
            self._early[name] = value
        else:
            setattr(deps, name, value)


class LazyWebhooks:
    """Behaves like a WebhookFeature, building the real one on first need.

    Attributes this class lacks (``store()``, ``start()``, ...) are looked up on the real feature,
    which builds it if needed.
    """

    def __init__(self, kwargs: dict):
        self._dep_values = dict(kwargs)
        self._build_lock = threading.Lock()
        self._feat = None
        self._endpoints: dict = {}
        self.deps = _DepsProxy(self)

    def get(self):
        """Return the real WebhookFeature, creating it exactly once even under a race."""
        if self._feat is not None:
            return self._feat
        with self._build_lock:
            if self._feat is None:
                self._create()
        return self._feat

    def _create(self) -> None:
        import webhook_triggers

        feature = webhook_triggers.WebhookFeature(
            webhook_triggers.WebhookDeps(**self._dep_values)
        )
        for name, value in self.deps._early.items():
            setattr(feature.deps, name, value)
        self._endpoints = {route.name: route.endpoint for route in feature.router.routes}
        self._feat = feature

    def __getattr__(self, name: str) -> Any:
        return getattr(self.get(), name)

    async def call(self, name: str, request):
        """Run the feature's handler called ``name`` and turn its result into a response."""
        self.get()
        handler = self._endpoints[name]
        takes_request = bool(inspect.signature(handler).parameters)
        result = await (handler(request) if takes_request else handler())
        return _to_response(result)


def _to_response(result):
    from starlette.responses import Response

    if isinstance(result, Response):
        return result
    from fastapi.encoders import jsonable_encoder
    from starlette.responses import JSONResponse

    return JSONResponse(jsonable_encoder(result))


def _thin_endpoint(lazy: LazyWebhooks, name: str, method: str):
    """A Starlette endpoint that forwards to the feature, accepting only ``method``.

    Starlette lets a GET route answer HEAD as well. The feature's own routes never did, and a
    HEAD on the export or a raw view would just write a pointless audit row, so it gets a 405.
    """

    async def endpoint(request):
        if request.method == method:
            return await lazy.call(name, request)
        from starlette.responses import Response

        return Response(status_code=405, headers={'allow': method})

    endpoint.__name__ = name
    return endpoint


def register(app, deps_kwargs: dict) -> LazyWebhooks:
    """Put the thin routes on ``app`` now; build and start the platform on startup.

    ``deps_kwargs`` holds the keyword arguments for WebhookDeps.
    """
    from starlette.routing import Route

    lazy = LazyWebhooks(deps_kwargs)
    app.router.routes.extend(
        Route(
            path,
            _thin_endpoint(lazy, name, method),
            methods=[method],
            name=name,
            include_in_schema=False,
        )
        for path, method, name in ROUTES
    )

    @app.on_event('startup')
    async def _build_and_start_webhooks():
        lazy.get().start()

    @app.on_event('shutdown')
    async def _stop_webhook_sweeper():
        feature = lazy._feat
        sweeper = getattr(feature, '_sweeper', None) if feature is not None else None
        if sweeper:
            sweeper.cancel()

    return lazy
