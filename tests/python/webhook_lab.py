"""A whole webhook app in a temporary folder: real routes, real store, fake outside world."""
import asyncio
import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys

from webhook_testkit import case  # puts server/ on the path
import httpx
from fastapi import FastAPI

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "..", "server")
sys.path.insert(0, os.path.join(SERVER, "routes"))
import webhook_routes  # noqa: E402
from webhook_hub import WebhookHub  # noqa: E402


class Lab:
    """`with_runner=False` keeps events untouched, for tests about the door."""

    def __init__(self, folder, with_runner=True, now=None, peer="203.0.113.7", **deps):
        self.folder, self.now, self.sent, self.ai, self.calls, self.requests = str(folder), now, [], [], [], []
        self.ai_answer, self.tool_answer, self.replies, self.with_runner = ("done well", ""), '{"ok": true}', [], with_runner
        given = {"state_dir": lambda: self.folder, "pick": lambda vi, en: en, "run_ai": self._ai, "send": self._send,
                 "call_tool": self._tool, "list_tools": self._tools, "resolve": lambda host, port: ["93.184.216.34"],
                 "transport": httpx.MockTransport(self._http), "workflow_exists": lambda brain, name: name != "gone", **deps}
        if now is not None:
            given["clock"] = lambda: self.now
        self.hub = WebhookHub(**given)
        self.app = FastAPI()
        self.app.include_router(webhook_routes.door_router(self.hub))
        self.app.include_router(webhook_routes.admin_router(self.hub))
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app, client=(peer, 5000)), base_url="http://naota.test")

    async def _ai(self, brain, text, level):
        self.ai.append((brain, text, level))
        answer = self.ai_answer(text) if callable(self.ai_answer) else self.ai_answer
        return await answer if asyncio.iscoroutine(answer) else answer

    def _send(self, message):
        self.sent.append(message)
        return True, ""

    def _tool(self, brain, level, name, args):
        self.calls.append((brain, level, name, args))
        return self.tool_answer(args) if callable(self.tool_answer) else self.tool_answer

    def _tools(self, brain, level):
        return [{"name": "send_note", "description": "d" * 300, "inputSchema": {
            "properties": {"to": {"type": "string"}, "text": {"type": "string"}}, "required": ["to"]}}, {"name": "add_row", "description": ""}]

    def _http(self, request):
        self.requests.append(request)
        answer = self.replies.pop(0) if self.replies else httpx.Response(200, text="ok")
        if isinstance(answer, Exception):
            raise answer
        return answer(request) if callable(answer) else answer

    async def __aenter__(self):
        if self.with_runner:
            await self.hub.start()
        return self

    async def __aexit__(self, *_):
        await self.http.aclose()
        await self.hub.stop()

    async def get(self, path, status=200, /, **query):
        r = await self.http.get(path, params=query)
        assert r.status_code == status, (path, r.status_code, r.text[:300])
        return r.json()

    async def post(self, path, status=200, /, **data):
        r = await self.http.post(path, json=data)
        assert r.status_code == status, (path, r.status_code, r.text[:300])
        return r.json()

    async def hook(self, **data):
        """A new webhook: (id, token)."""
        out = await self.post("/webhooks", **{"name": "Shop", "target": "task", "text": "Handle the order", "notify": "all", **data})
        return out["hook"]["id"], out["token"]

    async def call(self, hook, token, body=None, status=202, key="", **headers):
        """One event from outside."""
        content = body if isinstance(body, (bytes, str)) else json.dumps(body if body is not None else {"id": 1})
        names = {"content-type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
        if token:
            names["authorization"] = "Bearer " + token
        if key:
            names["idempotency-key"] = key
        r = await self.http.post("/hooks/" + hook, content=content, headers=names)
        assert status is None or r.status_code == status, (r.status_code, r.text[:300])
        return r if status is None else r.json()

    async def run(self, hook, token, body=None, **more):
        """Send one event, wait until nothing is left to do, return it in full."""
        out = await self.call(hook, token, body, **more)
        await self.hub.wait_idle(20)
        return await self.event(out["event_id"])

    async def event(self, event_id, raw=False):
        return (await self.get("/webhooks/events/" + event_id, **({"raw": "1"} if raw else {})))["event"]

    async def act(self, path, status=200, /, **data):
        """Do something as the owner and wait until all that follows from it is over."""
        out = await self.post(path, status, **data)
        await self.hub.wait_idle(10)
        return out

    async def wait(self, seconds=0):
        if seconds:
            self.now += seconds
        await self.hub.wait_idle(10)

    async def later(self, event, seconds=0, raw=False):
        """The event as it stands once that time has passed and nothing is left to do."""
        await self.wait(seconds)
        return await self.event(event if isinstance(event, str) else event["id"], raw)

    async def retry(self, event):
        await self.act("/webhooks/events/retry", id=event["id"])
        return await self.event(event["id"])

    async def approve(self, event, decision="approve"):
        await self.act("/webhooks/events/approve", id=event["id"], action="crm", decision=decision)
        return await self.event(event["id"])

    async def resolve(self, event, outcome, note=""):
        await self.act("/webhooks/events/resolve", id=event["id"], outcome=outcome, note=note)
        return await self.event(event["id"])

    async def across(self, hook, token, **settings):
        """An event that arrives under one set of settings and runs under the next."""
        await self.post("/webhooks/pause", id=hook, paused=True)
        came = await self.call(hook, token)
        await self.post("/webhooks/update", id=hook, **settings)
        await self.act("/webhooks/pause", id=hook, paused=False)
        return await self.event(came["event_id"])

    async def health(self, **query):
        return (await self.get("/webhooks/health", **query))["health"]

    def sql(self, text, args=()):
        return self.hub.open().rows(text, args)

    def change(self, text, *args):
        with self.hub.open().tx() as con:
            con.execute(text, args)


def lab(fn):
    """An async case with a folder: `async def case(folder)`."""
    def sync(folder):
        asyncio.run(asyncio.wait_for(fn(folder), 90))
    sync.__name__ = fn.__name__
    return sync


def scene(codes, **given):
    """An async case that takes place in one app: `async def case(l)`; `given` goes to the Lab."""
    def add(fn):
        async def play(folder):
            async with Lab(folder, **given) as l:
                await fn(l)
        play.__name__ = fn.__name__
        return case(codes)(lab(play))
    return add


PLUG = {"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}


def http(action_id="crm", **more):
    return {"id": action_id, "kind": "http", "url": f"https://{action_id}.vn/x", **more}


def answers(l, **codes):
    """Give each receiver (`crm` is crm.vn) its own HTTP status; the others say 200."""
    def reply(request):
        l.requests.append(request)
        return httpx.Response(codes.get(request.headers["host"].split(".")[0], 200), text="ok")
    l.hub.attach(transport=httpx.MockTransport(reply))


def states(event, cell="status"):
    return {b["action_id"]: b[cell] for b in event["branches"]}


def steps(event, step=None):
    """The story of an event: the lines of each step, or of one."""
    out = {}
    for row in event["timeline"]:
        out.setdefault(row["step"], []).append(row["detail"])
    return out.get(step, []) if step else out


async def until(check, seconds=5):
    """Wait for something the background work does by itself."""
    for _ in range(int(seconds / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("it did not happen in time")


def crash(folder, where, *more):
    kid = subprocess.Popen([sys.executable, "-B", os.path.join(HERE, "webhook_child.py"), folder, where, *more], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    line = kid.stdout.readline()
    kid.kill()
    err = kid.communicate()[1]
    assert line.strip() == b"at the point", err.decode()


def sign(secret, body, form="hex"):
    import base64
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return digest.hex() if form == "hex" else base64.b64encode(digest).decode()


def raw_db(folder):
    con = sqlite3.connect(os.path.join(folder, "webhook_events.sqlite3"))
    con.row_factory = sqlite3.Row
    return con
