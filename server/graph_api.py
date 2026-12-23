"""The three note-map addresses: GET /graph, GET /graph/counts, WS /ws/graph.

Importing this module needs the standard library only. FastAPI is loaded in
attach(), the optional file watcher only when a browser is really listening.
"""
import asyncio
import inspect

from note_live import LiveHub
from note_scan import DEFAULT_MAX_NOTES, NoteGraph, Root, make_roots

SESSION_COOKIE = "naota_session"
POLICY_VIOLATION = 1008
_SOURCES = {"brain": ("brain",), "vault": ("vault",), "all": ("brain", "vault")}


class GraphService:
    """Holds what the host app hands in and serves the map from it.

    brain_dir, vault_dir: callables returning the current folder (or None);
        asked on every request because the owner can change them at runtime.
    is_allowed: callable(cookie value or None) -> bool, plain or async.
    state_dir: where the scan cache may live; None keeps it in memory.
    path_allowed: optional callable(path) -> bool to refuse browser-sent folders.
    """

    def __init__(self, *, brain_dir, vault_dir, is_allowed, state_dir=None,
                 max_notes: int = DEFAULT_MAX_NOTES, path_allowed=None,
                 graph: NoteGraph | None = None, hub: LiveHub | None = None):
        self._folders = {"brain": brain_dir, "vault": vault_dir}
        self._is_allowed = is_allowed
        self._path_allowed = path_allowed
        self.graph = graph or NoteGraph(state_dir, max_notes)
        self.hub = hub or LiveHub(max_notes)

    def roots(self, source, path, default: str) -> list[Root]:
        """Folders a request is about. Touches the disk; call off the loop."""
        if path:
            if self._path_allowed and not self._path_allowed(path):
                return []
            return make_roots([path])
        picked = []
        for which in _SOURCES.get(source or "", _SOURCES[default]):
            getter = self._folders[which]
            try:
                picked.append(getter() if callable(getter) else getter)
            except Exception:  # a broken setting is a missing folder, not a crash
                pass
        return make_roots(picked)

    def _graph_reply(self, source, path, show_orphans: bool, if_none_match: str):
        return self.graph.graph_reply(self.roots(source, path, "all"), show_orphans, if_none_match)

    def _counts(self, source, path) -> dict:
        return self.graph.counts(self.roots(source, path, "brain"))

    async def _allowed(self, cookie) -> bool:
        try:
            answer = self._is_allowed(cookie)
            if inspect.isawaitable(answer):
                answer = await answer
            return bool(answer)
        except Exception:  # when in doubt, keep the door shut
            return False

    def close(self) -> None:
        """Stop the file watchers; call from the host's shutdown."""
        self.hub.close()

    def attach(self, app) -> "GraphService":
        from fastapi import Request, Response, WebSocket
        from fastapi.responses import JSONResponse

        async def graph(request: Request):
            query = request.query_params
            # Disk and JSON work stays off the loop so other pages keep answering.
            status, etag, body = await asyncio.to_thread(
                self._graph_reply, query.get("source"), query.get("path"),
                query.get("orphans") == "1", request.headers.get("if-none-match", ""))
            return Response(content=body, status_code=status, media_type="application/json",
                            headers={"ETag": etag, "Cache-Control": "no-cache"})

        async def counts(request: Request):
            query = request.query_params
            return JSONResponse(await asyncio.to_thread(
                self._counts, query.get("source"), query.get("path")))

        async def live(socket: WebSocket):
            # The shared login layer never sees a WebSocket, so check here, before accepting.
            if not await self._allowed(socket.cookies.get(SESSION_COOKIE)):
                await socket.close(code=POLICY_VIOLATION)
                return
            listener = None
            try:
                query = socket.query_params
                roots = await asyncio.to_thread(
                    self.roots, query.get("source"), query.get("path"), "all")
                listener = await self.hub.subscribe(roots)
                await socket.accept()
                await _pump(socket, listener.queue)
            except Exception:
                pass  # the browser left mid-way; nothing worth a traceback
            finally:
                if listener:
                    self.hub.unsubscribe(listener)

        app.add_api_route("/graph", graph, methods=["GET"])
        app.add_api_route("/graph/counts", counts, methods=["GET"])
        app.add_api_websocket_route("/ws/graph", live)
        return self


async def _until_closed(socket) -> None:
    try:
        while (await socket.receive())["type"] != "websocket.disconnect":
            pass
    except Exception:
        pass


async def _pump(socket, queue: asyncio.Queue) -> None:
    """Send queued texts until the browser goes away."""
    closed = asyncio.ensure_future(_until_closed(socket))
    waiting = None
    try:
        while not closed.done():
            waiting = asyncio.ensure_future(queue.get())
            await asyncio.wait({closed, waiting}, return_when=asyncio.FIRST_COMPLETED)
            if waiting.done() and not closed.done():
                await socket.send_text(waiting.result())
    finally:  # also reached when the server cancels us: leave no task behind
        closed.cancel()
        if waiting:
            waiting.cancel()


def attach_note_graph(app, **settings) -> GraphService:
    """Mount the three addresses on `app`; see GraphService for the settings."""
    return GraphService(**settings).attach(app)
