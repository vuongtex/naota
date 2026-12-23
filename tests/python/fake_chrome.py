"""A pretend Chrome that speaks just enough of the DevTools protocol.

In a test it lives in the same process (`FakeProgram`). Run as a script it is a
separate program with a port or a pipe, to try the real starting and ending.
"""
import asyncio
import base64
import json
import os
import sys

AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/120.0.0.0 Safari/537.36"


class Target:
    def __init__(self, number, context, kind="page"):
        self.id, self.session, self.context, self.kind = f"T{number}", f"S{number}", context, kind
        self.url, self.title, self.hung, self.text = "about:blank", "about:blank", False, ""
        self.history, self.place, self.waiting = ["about:blank"], 0, None
        self.casting, self.document, self.missed = None, f"L{number}", ""


class FakeChrome:
    def __init__(self, pages=None):
        self.pages, self.targets, self.cookies, self.log = pages or {}, {}, [], []
        self.out = lambda message: None
        self.number, self.frames, self.context, self.downloads = 0, 0, "", ""
        self.field, self.selected, self.click, self.closed = False, {"text": ""}, None, False
        self.gone, self.mute, self.loads = lambda: None, (), 0  # mute: announcements that never come

    def emit(self, method, params, session=""):
        if method in self.mute:
            return
        self.out({"method": method, "params": params, **({"sessionId": session} if session else {})})

    def sent(self, method):
        return [(p, s) for m, p, s in self.log if m == method]

    def at(self, url):
        return next(t for t in self.targets.values() if t.url == url)

    def handle(self, message):
        method, params, session = message["method"], message.get("params", {}), message.get("sessionId", "")
        self.log.append((method, params, session))
        target = next((t for t in self.targets.values() if t.session == session), None)
        if target and target.hung and method.startswith(("Input.", "Runtime.evaluate", "Page.capture", "Page.getFrameTree")):
            return
        if session and not target:
            return
        try:
            reply = getattr(self, method.replace(".", "_"), lambda p, t, m: {})(params, target, message)
        except ValueError as error:
            self.out({"id": message["id"], "error": {"message": str(error)}})
            return
        if reply is not None:
            self.out({"id": message["id"], "result": reply})

    # --- browser ---
    def Browser_getVersion(self, p, t, m):
        return {"product": "HeadlessChrome/120.0.6099.5", "userAgent": AGENT}

    def Browser_close(self, p, t, m):
        if "--stubborn" in sys.argv:
            return {}
        asyncio.get_running_loop().call_later(0.05, self.die)
        return {}

    def die(self):
        self.closed = True
        self.gone()

    def Browser_setDownloadBehavior(self, p, t, m):
        self.downloads = p["downloadPath"]
        return {}

    def Target_createBrowserContext(self, p, t, m):
        self.context = "CTX"
        return {"browserContextId": "CTX"}

    def Storage_setCookies(self, p, t, m):
        if any(c["name"] == "BAD" for c in p["cookies"]):
            raise ValueError("Invalid cookie fields")
        self.cookies += p["cookies"]
        return {}

    def Storage_getCookies(self, p, t, m):
        return {"cookies": list(self.cookies)}

    def Network_deleteCookies(self, p, t, m):
        self.cookies = [c for c in self.cookies if (c["name"], c["domain"]) != (p["name"], p["domain"])]
        return {}

    # --- targets ---
    def appear(self, url="about:blank", opener=None, context="CTX", kind="page", parent=""):
        self.number += 1
        target = Target(self.number, context, kind)
        target.url = url
        self.targets[target.id] = target
        info = {"targetId": target.id, "type": kind, "url": url, "title": "", "browserContextId": context}
        if opener:
            info["openerId"] = opener
        self.emit("Target.attachedToTarget", {"sessionId": target.session, "targetInfo": info, "waitingForDebugger": True}, parent)
        return target

    def Target_createTarget(self, p, t, m):
        if self.click == "stranger-while-creating":
            self.click = None
            self.appear()
        return {"targetId": self.appear(context=p["browserContextId"]).id}

    def Target_closeTarget(self, p, t, m):
        if self.targets.pop(p["targetId"], None):
            self.emit("Target.targetDestroyed", {"targetId": p["targetId"]})
        return {"success": True}

    def Target_getTargets(self, p, t, m):
        return {"targetInfos": [{"targetId": x.id, "type": x.kind, "title": x.title, "url": x.url} for x in self.targets.values()]}

    # --- pages ---
    def Page_navigate(self, p, t, m):
        url = p["url"]
        page = self.pages.get(url, {"title": url})
        if page.get("hang"):
            t.waiting = m["id"]
            return None
        if page.get("error"):
            self.answer(m, {"frameId": t.id, "loaderId": "L", "errorText": page["error"]})
            t.history, t.place = t.history[: t.place + 1] + [url], t.place + 1
            self.land(t, url, "", url)
            return None
        if page.get("download"):
            self.emit("Browser.downloadWillBegin", {"frameId": t.id, "guid": "G1", "url": url, "suggestedFilename": page["download"]})
            return {"frameId": t.id, "errorText": "net::ERR_ABORTED"}
        self.answer(m, {"frameId": t.id, "loaderId": "L"})
        t.history, t.place = t.history[: t.place + 1] + [url], t.place + 1
        self.land(t, url, page.get("title", ""))
        return None

    def answer(self, m, result):
        if m["method"] not in self.mute:
            self.out({"id": m["id"], "result": result})

    def follow_link(self, t, url, missed=""):
        self.emit("Page.frameStartedLoading", {"frameId": t.id}, t.session)
        t.history, t.place = t.history[: t.place + 1] + [url], t.place + 1
        self.land(t, url, self.pages.get(url, {}).get("title", ""), missed)

    def land(self, t, url, title, missed=""):
        self.loads += 1
        t.url, t.title, t.missed, t.document = url, title, missed, f"D{self.loads}"
        self.emit("Page.frameNavigated", {"frame": self.frame(t)}, t.session)
        self.emit("Target.targetInfoChanged", {"targetInfo": {"targetId": t.id, "type": t.kind, "title": title, "url": url}})
        self.emit("Page.frameStoppedLoading", {"frameId": t.id}, t.session)

    def frame(self, t):
        return {"id": t.id, "loaderId": t.document, **({"url": "chrome-error://chromewebdata/", "unreachableUrl": t.missed} if t.missed else {"url": t.url})}

    def Page_getFrameTree(self, p, t, m):
        return {"frameTree": {"frame": self.frame(t)}}

    def Page_stopLoading(self, p, t, m):
        if t.waiting:
            self.out({"id": t.waiting, "result": {"frameId": t.id, "errorText": "net::ERR_ABORTED"}})
            t.waiting = None
        return {}

    def Page_reload(self, p, t, m):
        self.emit("Page.frameStartedLoading", {"frameId": t.id}, t.session)
        self.land(t, t.url, t.title)
        return {}

    def Page_getNavigationHistory(self, p, t, m):
        return {"currentIndex": t.place, "entries": [{"id": i, "url": u} for i, u in enumerate(t.history)]}

    def Page_navigateToHistoryEntry(self, p, t, m):
        t.place = p["entryId"]
        self.land(t, t.history[t.place], self.pages.get(t.history[t.place], {}).get("title", ""))
        return {}

    def Page_startScreencast(self, p, t, m):
        t.casting = p
        self.picture(t)
        return {}

    def Page_stopScreencast(self, p, t, m):
        t.casting = None
        return {}

    def picture(self, t, text=None):
        self.frames += 1
        data = base64.b64encode((text or f"{t.id}#{self.frames}").encode()).decode()
        self.emit("Page.screencastFrame", {"data": data, "metadata": {"deviceWidth": 500, "deviceHeight": 400}, "sessionId": self.frames}, t.session)

    def Page_captureScreenshot(self, p, t, m):
        return {"data": base64.b64encode(f"still {t.id}".encode()).decode()}

    def Page_handleJavaScriptDialog(self, p, t, m):
        self.emit("Page.javascriptDialogClosed", {"result": p["accept"]}, t.session)
        return {}

    def ask(self, t, kind, message, preset=""):
        self.emit("Page.javascriptDialogOpening", {"url": t.url, "message": message, "type": kind, "defaultPrompt": preset}, t.session)

    # --- hands ---
    def Input_dispatchKeyEvent(self, p, t, m):
        if p["type"] != "keyUp" and p["key"] == "Backspace":
            t.text = t.text[:-1]
        return {}

    def Input_insertText(self, p, t, m):
        t.text += p["text"]
        return {}

    def Runtime_evaluate(self, p, t, m):
        script = p["expression"]
        if "designMode" in script:
            return {"result": {"value": self.field}}
        if "selectionStart" in script:
            return {"result": {"value": self.selected.get(t.id, {}) if t.id in self.selected else self.selected}}
        return {"result": {"value": "complete" if "readyState" in script else ""}}


class FakeLine:
    """Hands messages over in order, one loop turn later, like a real line."""

    def __init__(self, chrome):
        self.chrome = chrome
        self.receive = self.gone = lambda *a: None
        chrome.out = lambda message: asyncio.get_running_loop().call_soon(self.receive, json.dumps(message))
        chrome.gone = lambda: self.gone()

    def send(self, text):
        if not self.chrome.closed:
            asyncio.get_running_loop().call_soon(self.chrome.handle, json.loads(text))

    async def close(self):
        pass


def fake_program(chromes, make, starting=None):
    """A stand-in for BrowserProcess; every start adds its FakeChrome to `chromes`."""

    from browser_process import StartError

    class FakeProgram:
        pid = 0

        def __init__(self, folder, **_more):
            self.line = None

        def ports(self):
            return set()

        def why(self, error):
            return StartError("start_failed", ("mã 5", "code 5"), "the last words")

        async def start(self, command, arguments, deadline):
            if starting:
                await starting()
            assert not any(not c.closed for c in chromes), "two browsers at once"
            chromes.append(make())
            chromes[-1].arguments = arguments
            self.line = FakeLine(chromes[-1])

        async def finish(self, ask):
            if ask:
                await ask()
                await asyncio.sleep(0.06)
            for chrome in chromes[-1:]:
                chrome.closed = True

    return FakeProgram


async def serve_port(folder):
    from websockets.asyncio.server import serve

    async def talk(socket):
        chrome, queue = FakeChrome(), asyncio.Queue()
        chrome.out, chrome.gone = queue.put_nowait, lambda: os._exit(0)

        async def write():
            while True:
                await socket.send(json.dumps(await queue.get()))

        writer = asyncio.create_task(write())
        async for text in socket:
            chrome.handle(json.loads(text))
        writer.cancel()

    async with serve(talk, "127.0.0.1", 0, max_size=None) as server:
        port = server.sockets[0].getsockname()[1]
        print(f"DevTools listening on ws://127.0.0.1:{port}/devtools/browser/x", file=sys.stderr, flush=True)
        await asyncio.Event().wait()


def serve_pipe():
    async def main():
        chrome = FakeChrome()
        chrome.out = lambda message: os.write(4, json.dumps(message).encode() + b"\0")
        chrome.gone = lambda: os._exit(0)
        loop, rest = asyncio.get_running_loop(), b""
        while data := await loop.run_in_executor(None, os.read, 3, 65536):
            *whole, rest = (rest + data).split(b"\0")
            for text in whole:
                chrome.handle(json.loads(text))
        await asyncio.sleep(60 if "--stubborn" in sys.argv else 0)  # one that ignores the closed pipe

    asyncio.run(main())


if __name__ == "__main__":
    if "--broken" in sys.argv:
        print("error while loading shared libraries: libnss3.so", file=sys.stderr, flush=True)
        sys.exit(127)
    if "--with-child" in sys.argv:
        import subprocess
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        with open(sys.argv[sys.argv.index("--with-child") + 1], "w") as out:
            out.write(f"{os.getpid()} {child.pid}")
    serve_pipe() if "--remote-debugging-pipe" in sys.argv else asyncio.run(serve_port(""))
