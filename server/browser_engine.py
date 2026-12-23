"""One running browser: its tabs, page loads, dialogs and new windows.

The tab strip outlives a run and belongs to the service; this class keeps it in
step with what the browser reports.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine

from browser_config import urlsplit_host
from browser_files import Files
from browser_identity import FIRST_SCRIPT, Identity, View
from browser_input import COPY_SCRIPT, FIELD_SCRIPT, Lane
from browser_process import BrowserGone, CdpError
from browser_screen import Screen

log = logging.getLogger("naota.browser")

DIALOG_KINDS = {"alert": "alert", "confirm": "confirm", "prompt": "prompt", "beforeunload": "leave"}
DIALOG_LIMIT, TITLE_LIMIT = 20_000, 460  # names of 30 tabs, see thu_con_so.py
DENIED = ("geolocation", "camera", "microphone", "notifications", "clipboard-read", "midi", "display-capture")
LATE_SECONDS = 2.0  # still the old page after this long: what was on its way was no page; also how long one question may take
CHECK_SECONDS = 0.2  # where the tabs stand is asked this often: any announcement may go missing
FRAME_SECONDS = 0.25  # a busy page answers late; with CHECK_SECONDS the owner still knows within half a second
FIELD_SECONDS = (0.06, 0.4)  # a tap becomes a click, and then focus, a little later
ORDER_SECONDS = 1.0  # how long a navigation lets earlier typing finish
POPUP_QUIET_SECONDS = 10.0
CREATE_SECONDS = 15.0
ATTACH = {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}


@dataclass(eq=False)
class Tab:
    id: int
    ours: bool = True
    ref: str = ""
    url: str = ""
    title: str = ""
    site: str = ""
    asleep: bool = False
    loading: bool = False
    broken: bool = False
    back: bool = False
    forward: bool = False
    # Only while alive in the browser:
    target: str = ""
    session: str = ""
    view: View | None = None
    lane: Lane | None = None
    want: str = ""  # address to open once alive
    trip: int = 0  # number of the latest typed address
    pending: bool = False  # its server has not answered yet
    failed: str = ""  # address whose error page is showing
    committed: bool = False  # has shown a real page
    asked: str = ""  # the address its server was asked for
    document: str = ""  # the browser's own number of the page it shows
    arrived: bool = False  # that page came after the tab began to load
    since: float = field(default_factory=time.monotonic)  # when it began to load
    doubt: bool = False  # the browser named another address than ours
    checking: bool = False
    children: set[str] = field(default_factory=set)  # sessions of frames from other sites

    def set_off(self) -> None:
        self.loading, self.arrived, self.since = True, False, time.monotonic()

    def let_go(self) -> None:
        """The page behind the tab is gone."""
        if self.lane:
            self.lane.close()
        self.session, self.document, self.lane, self.view = "", "", None, None
        self.pending = self.loading = self.committed = self.back = self.forward = self.doubt = False
        self.children.clear()


class Strip:
    """The tabs in order. Ids are never used twice while the server lives."""

    def __init__(self) -> None:
        self.tabs: list[Tab] = []
        self.active = 0
        self._last_id = 0

    def add(self, after: Tab | None = None, **about: Any) -> Tab:
        self._last_id += 1
        tab = Tab(self._last_id, **about)
        self.tabs.insert(self.tabs.index(after) + 1 if after in self.tabs else len(self.tabs), tab)
        return tab

    def get(self, number: Any) -> Tab | None:
        return None if isinstance(number, bool) else next((t for t in self.tabs if t.id == number), None)

    def by_target(self, target: Any) -> Tab | None:
        return next((t for t in self.tabs if t.target and t.target == target), None)

    @property
    def current(self) -> Tab | None:
        return self.get(self.active)

    def drop(self, tab: Tab) -> None:
        """The tab that slides into its place becomes the active one."""
        place = self.tabs.index(tab)
        self.tabs.remove(tab)
        if self.active == tab.id:
            self.active = self.tabs[min(place, len(self.tabs) - 1)].id if self.tabs else 0


class Engine:
    def __init__(self, cdp: Any, strip: Strip, host: Any, folder: str) -> None:
        """`host` is the service: changed, tell, notice, post, low_memory, tabs_full, store_file, view, watched, gate, config."""
        self.cdp, self.strip, self.host = cdp, strip, host
        self.context = ""
        self.identity: Identity | None = None
        self.logins: Any = None
        self.screen = Screen(cdp, host.post)
        self.files = Files(cdp, host, folder)
        self.dialogs: list[dict[str, Any]] = []
        self._dialog_id = 0
        self._sessions: dict[str, Tab] = {}
        self._making = asyncio.Lock()
        self._creating = False
        self._arrived: dict[str, tuple[str, dict]] = {}  # pages nobody has claimed yet
        self._news = asyncio.Event()
        self._tasks: set[asyncio.Task] = set()
        self._popup_told = -POPUP_QUIET_SECONDS

    # --- opening and closing the run ---

    async def open(self, languages: str, make_logins: Callable[[str], Any]) -> None:
        call = self.cdp.call
        about = await call("Browser.getVersion")
        self.identity = Identity(about.get("userAgent", ""), about.get("product", ""), languages)
        # An off-the-record context: its cookies exist in memory only.
        self.context = (await call("Target.createBrowserContext", {"disposeOnDetach": True}))["browserContextId"]
        for name in DENIED:
            self.cdp.send("Browser.setPermission", {"permission": {"name": name}, "setting": "denied", "browserContextId": self.context})
        await self.files.open(self.context)
        self.logins = make_logins(self.context)
        await self.logins.load()
        await call("Target.setDiscoverTargets", {"discover": True})
        await call("Target.setAutoAttach", ATTACH)
        tab = self.strip.current or (self.strip.tabs[0] if self.strip.tabs else self.strip.add())
        self.strip.active = tab.id
        self._wake(tab)
        self.spawn(self._look_around())

    def spawn(self, work: Coroutine) -> None:
        async def quietly() -> None:
            try:
                await work
            except (CdpError, BrowserGone, asyncio.TimeoutError):
                pass  # the tab or the browser went away first
            except Exception:
                log.exception("browser task failed")

        task = asyncio.create_task(quietly())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        task.add_done_callback(lambda _: work.close())  # cancelled before it began

    async def save_logins(self) -> None:
        for tab in list(self.strip.tabs):
            await self._observe(tab)
        await self.logins.save_back()

    async def close(self) -> None:
        """Leave the strip asleep, let finished downloads reach the brain, stop every task."""
        self.screen.close()
        for tab in list(self.strip.tabs):
            tab.let_go()
            tab.asleep, tab.broken, tab.target, tab.want, tab.failed = True, False, "", "", ""
            if not tab.url:
                self.strip.drop(tab)
        self.dialogs.clear()
        await self.files.close()
        for task in list(self._tasks):
            task.cancel()

    # --- tabs ---

    def open_tab(self, ref: str = "") -> None:
        self.show(self.strip.add(ref=ref))

    def show(self, tab: Tab) -> None:
        self.strip.active = tab.id
        if tab.session:
            self._fit(tab)
            self.cdp.send("Page.bringToFront", session=tab.session)
        elif not tab.broken:
            self._wake(tab)
        self.screen.follow(tab, self.host.view.page_size())
        self.host.changed()

    def _wake(self, tab: Tab) -> None:
        tab.want = tab.want or tab.url
        tab.asleep = tab.broken = tab.loading = False
        if tab.want:
            tab.set_off()
        self.spawn(self._create(tab))

    def _fit(self, tab: Tab) -> None:
        """Bring the page to the owner's current frame; another kind of page needs a reload."""
        view = self.host.view
        if tab.view == view:
            return
        reload = tab.view.mode != view.mode and tab.committed
        tab.view = view
        for method, params in self.identity.commands(view):
            self.cdp.send(method, params, tab.session)
        if reload:
            self.cdp.send("Page.reload", session=tab.session)

    def view_changed(self) -> None:
        tab = self.strip.current
        if tab and tab.session:
            self._fit(tab)
            self.screen.follow(tab, self.host.view.page_size())

    async def _create(self, tab: Tab) -> None:
        """Give a tab a page in the browser. One at a time, so a page that appears
        meanwhile without an opener is told apart by the id of the one we asked for."""
        async with self._making:
            if tab not in self.strip.tabs or tab.session:
                return
            self._creating = True
            session = target = ""
            try:
                target = (await self.cdp.call("Target.createTarget", {"url": "about:blank", "browserContextId": self.context},
                                              timeout=CREATE_SECONDS))["targetId"]
                try:
                    await asyncio.wait_for(self._arrival(target), 5)
                    session = self._arrived.pop(target)[0]
                except asyncio.TimeoutError:
                    session = (await self.cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True}))["sessionId"]
            finally:
                self._creating = False
                if session:
                    self._adopt(tab, target, session)
                elif tab in self.strip.tabs:
                    tab.loading, tab.broken = False, True
                    self.host.changed()
                strangers, self._arrived = self._arrived, {}
                for other, info in strangers.values():
                    self._popup(other, info)

    async def _arrival(self, target: str) -> None:
        while target not in self._arrived:
            self._news.clear()
            await self._news.wait()

    def _adopt(self, tab: Tab, target: str, session: str) -> None:
        if tab not in self.strip.tabs:  # closed while it was being made
            self.cdp.send("Target.closeTarget", {"targetId": target})
            return
        tab.target, tab.session, tab.view = target, session, self.host.view
        self._sessions[session] = tab
        for method, params in (
                ("Page.enable", {}), ("Target.setAutoAttach", ATTACH), *self.identity.commands(tab.view),
                ("Emulation.setFocusEmulationEnabled", {"enabled": True}), ("Page.addScriptToEvaluateOnNewDocument", {"source": FIRST_SCRIPT}),
                ("Input.setInterceptDrags", {"enabled": True}), ("Page.setInterceptFileChooserDialog", {"enabled": True}),
                ("Runtime.runIfWaitingForDebugger", {})):
            self.cdp.send(method, params, session)
        tab.lane = Lane(lambda method, params: self.cdp.send(method, params, session), lambda: self.host.view.page_size(),
                        lambda: self.spawn(self._report_field(tab)), lambda cut: self._copy(tab, cut))
        if tab.want:
            self._navigate(tab, tab.want)
        if self.strip.active == tab.id:
            self.show(tab)

    def _popup(self, session: str, info: dict) -> None:
        """A window a web page opened."""
        low, most = self.host.low_memory(), self.host.config.max_tabs
        if len(self.strip.tabs) >= most or low:
            self.cdp.send("Target.closeTarget", {"targetId": info["targetId"]})
            if time.monotonic() - self._popup_told >= POPUP_QUIET_SECONDS:
                self._popup_told = time.monotonic()
                self.host.notice("popup_limit", *(low or self.host.tabs_full()))
            return
        url = _shown(info.get("url", ""))
        tab = self.strip.add(after=self.strip.by_target(info.get("openerId")), ours=False, url=url, loading=bool(url))
        self.strip.active = tab.id
        self._place(tab)
        self._adopt(tab, info["targetId"], session)

    def close_tab(self, tab: Tab) -> None:
        for dialog in [d for d in self.dialogs if d["tab"] == tab.id]:
            self.answer(dialog["id"], False, "")  # a waiting dialog would hold the page open
        if tab.target:
            self.cdp.send("Target.closeTarget", {"targetId": tab.target})
        self._removed(tab)

    def _removed(self, tab: Tab) -> None:
        was_active = self.strip.active == tab.id
        self.strip.drop(tab)
        self._let_go(tab)
        if not self.strip.tabs:
            self.open_tab()
        elif was_active:
            self.show(self.strip.current)
        self.host.changed()

    def _let_go(self, tab: Tab) -> None:
        for session in (tab.session, *tab.children):
            self._sessions.pop(session, None)
        self.dialogs = [d for d in self.dialogs if d["tab"] != tab.id]
        tab.let_go()

    # --- going places ---

    def go(self, tab: Tab, url: str) -> None:
        tab.want = url
        tab.set_off()
        if tab.session:
            self._navigate(tab, url)
        elif tab.asleep or tab.broken:
            self._revive(tab)
        self.host.changed()

    def _revive(self, tab: Tab) -> None:
        if tab.target:  # what is left of a crashed page
            self.cdp.send("Target.closeTarget", {"targetId": tab.target})
            tab.target = ""
        self._wake(tab)
        self.host.changed()

    def _navigate(self, tab: Tab, url: str) -> None:
        tab.trip += 1
        trip, tab.pending, tab.failed, tab.want, tab.asked = tab.trip, True, "", "", url
        tab.set_off()

        def answered(result: dict | None, error: str) -> None:
            if tab.trip != trip or not tab.pending:
                return
            tab.pending, about = False, result or {}
            problem = error or about.get("errorText") or ""
            if about.get("isDownload") or problem.endswith("ERR_ABORTED") or not (problem or about.get("loaderId")):
                tab.loading = False  # a download, a stop, or a jump inside the page
            elif problem:
                self._missed(tab, url)
                self._tell_failed(url, problem)
            self.host.changed()

        async def leave() -> None:
            if tab.lane:
                await tab.lane.drained(ORDER_SECONDS)
            if tab.trip == trip and tab.session:
                tab.lane.forget()
                self.cdp.send("Page.navigate", {"url": url, "transitionType": "typed"}, tab.session, answered)

        self.spawn(leave())

    def _missed(self, tab: Tab, url: str) -> None:
        tab.loading, tab.failed, tab.url, tab.title = False, url, url, ""
        self._place(tab)

    def _tell_failed(self, url: str, problem: str) -> None:
        host = urlsplit_host(url)
        code = problem.rpartition("::")[2]
        if re.search("SOCKS|PROXY|TUNNEL", code):  # the gate knows the real reason
            code = self.host.gate.failures.get(host.lower(), code)
        self.host.notice("page_failed", f"Không mở được trang (net::{code}).", f"The page did not open (net::{code}).")

    def history(self, tab: Tab, act: Any) -> None:
        if act == "stop":
            tab.trip += 1  # whatever was on its way no longer counts
            tab.pending = tab.loading = False
            tab.want = ""
            if tab.session:
                self.cdp.send("Page.stopLoading", session=tab.session)
            self.host.changed()
        elif act == "reload" and tab.broken:
            self._revive(tab)
        elif tab.session and act in ("back", "forward", "reload"):
            self.spawn(self._step(tab, act))

    async def _step(self, tab: Tab, act: str) -> None:
        if tab.lane:
            await tab.lane.drained(ORDER_SECONDS)
        if not tab.session:
            return
        tab.lane.forget()
        if act == "reload":
            if tab.failed:
                self.go(tab, tab.failed)
            else:
                self.cdp.send("Page.reload", session=tab.session)
            return
        past = await self.cdp.call("Page.getNavigationHistory", session=tab.session)
        place = past["currentIndex"] + (-1 if act == "back" else 1)
        if 0 <= place < len(past["entries"]):
            self.cdp.send("Page.navigateToHistoryEntry", {"entryId": past["entries"][place]["id"]}, tab.session)

    def _place(self, tab: Tab) -> None:
        """Work out the site of the tab's address."""
        url = tab.url
        known = self.logins.site_now(url)
        if known is not None:
            tab.site = known
            return

        async def ask() -> None:
            site = await self.logins.site_of(url)
            if tab.url == url:
                tab.site = site
                self.host.changed()

        self.spawn(ask())

    async def _arrived_at(self, tab: Tab, told: bool = True) -> None:
        """After a load or a jump: buttons, title, signed in or not, and focus. Not `told`: ask first whether there was one."""
        if not told and not await self._check(tab):
            return
        past = await self.cdp.call("Page.getNavigationHistory", session=tab.session)
        tab.back, tab.forward = past["currentIndex"] > 0, past["currentIndex"] < len(past["entries"]) - 1
        self.host.changed()
        if told:
            await self._check(tab)
        await self._titles()
        await self._observe(tab)
        if tab.id == self.strip.active:
            await self._report_field(tab, (0.0,))

    async def _observe(self, tab: Tab) -> None:
        if tab.session and tab.committed and not (tab.failed or tab.loading or tab.broken):
            await self.logins.observe(tab.url, tab.title)

    async def _titles(self) -> None:
        for info in (await self.cdp.call("Target.getTargets")).get("targetInfos") or ():
            self._info(info)

    def _info(self, info: dict) -> None:
        tab = self.strip.by_target(info.get("targetId"))
        if tab and _shown(info.get("url") or "") != tab.url:
            tab.doubt = True
        if tab and tab.session and (tab.committed or not tab.ours):
            title = str(info.get("title") or "")[:TITLE_LIMIT]
            title = "" if title == "about:blank" else title
            if title != tab.title:
                tab.title = title
                self.host.changed()

    async def _look_around(self) -> None:
        """Never rely on announcements alone: names and addresses while somebody watches, and every tab that loads."""
        while True:
            await asyncio.sleep(CHECK_SECONDS)
            for tab in self.strip.tabs:
                if tab.session and (tab.loading or tab.doubt) and not tab.checking:
                    self.spawn(self._arrived_at(tab, told=False))
            if self.host.watched:
                self.spawn(self._titles())

    async def _check(self, tab: Tab) -> bool:
        """Ask the browser which page the tab shows and whether it has finished; True when we had not heard of it."""
        session, trip, call = tab.session, tab.trip, self.cdp.call
        tab.checking, tab.doubt = True, False
        try:
            frame: dict = {}
            try:
                frame = ((await call("Page.getFrameTree", session=session, timeout=FRAME_SECONDS)).get("frameTree") or {}).get("frame") or {}
            except (CdpError, asyncio.TimeoutError):
                pass  # the page is busy or shows a dialog; its address comes from the browser itself
            past = await call("Page.getNavigationHistory", session=session, timeout=LATE_SECONDS)  # after the frame: never older than it
            if tab.session != session or tab.trip != trip:
                return False
            place, entries = past.get("currentIndex", -1), past.get("entries") or []
            url = _shown(entries[place]["url"]) if 0 <= place < len(entries) else ""
            document = frame.get("loaderId") or ""
            new = bool(document) and document != tab.document
            if tab.pending and url == tab.asked and (new or tab.arrived):
                tab.pending = False  # it is there, although the answer never came
            landed = new or bool(url and not (tab.pending or tab.failed) and (not tab.committed or (not document and url != tab.url)))
            if landed:
                self._landed(tab, {"url": url, "loaderId": document, "unreachableUrl": frame.get("unreachableUrl")})
            if not tab.loading or tab.pending or await self._evaluate(session, "document.readyState") != "complete":
                return landed and not tab.loading
            if tab.session == session and tab.trip == trip and (tab.arrived or time.monotonic() - tab.since > LATE_SECONDS):
                tab.loading = False
                self.host.changed()
                return True
            return False
        finally:
            tab.checking = False

    # --- asking the page ---

    async def _evaluate(self, session: str, script: str) -> Any:
        reply = await self.cdp.call("Runtime.evaluate", {"expression": script, "returnByValue": True}, session, timeout=2)
        return (reply.get("result") or {}).get("value")

    async def _report_field(self, tab: Tab, waits: tuple[float, ...] = FIELD_SECONDS) -> None:
        told = None
        for wait in waits:
            await asyncio.sleep(wait)
            if not tab.session or tab.id != self.strip.active:
                return
            editable = bool(await self._evaluate(tab.session, FIELD_SCRIPT))
            if editable != told:
                told = editable
                self.host.tell({"type": "field", "editable": editable})

    async def _copy(self, tab: Tab, cut: bool) -> bool:
        """Send the selected text to the owner; whether there was any."""
        found: dict = {}
        for session in (tab.session, *tab.children):
            try:
                answer = await self._evaluate(session, COPY_SCRIPT) or {}
            except (CdpError, asyncio.TimeoutError):
                continue
            if session == tab.session or answer.get("here"):
                found = answer
            if not found.get("far"):  # `far`: the keyboard is in a frame from another site
                break
        if found.get("long"):
            self.host.notice("too_long", "Phần đang chọn quá dài nên không chép được. Hãy chọn ngắn hơn.",
                             "The selection is too long to copy. Select less.")
            return False
        self.host.tell({"type": "copied", "text": str(found.get("text") or "")})
        return bool(found.get("text"))

    # --- dialogs ---

    def answer(self, number: Any, ok: bool, text: str) -> None:
        dialog = next((d for d in self.dialogs if d["id"] == number), None)
        if dialog:
            self.dialogs.remove(dialog)
            self.cdp.send("Page.handleJavaScriptDialog", {"accept": ok, "promptText": text}, dialog["session"])
            self.host.changed()

    def _dialog(self, tab: Tab, session: str, params: dict) -> None:
        kind = DIALOG_KINDS.get(params.get("type", ""), "alert")
        text = "" if kind == "leave" else str(params.get("message") or "")
        if len(text) > DIALOG_LIMIT:
            self.host.notice("too_long", "Nội dung hộp thoại quá dài, chỉ hiện phần đầu.", "The dialog is very long; only its beginning is shown.")
        self._dialog_id += 1
        self.dialogs.append({"id": self._dialog_id, "tab": tab.id, "host": urlsplit_host(params.get("url") or "") or urlsplit_host(tab.url),
                             "kind": kind, "text": text[:DIALOG_LIMIT], "preset": str(params.get("defaultPrompt") or ""), "session": session})
        self.host.changed()

    # --- what the browser reports ---

    def event(self, method: str, params: dict, session: str) -> None:
        if method == "Page.screencastFrame":
            self.screen.frame(params, session)
        elif method == "Target.attachedToTarget":
            self._attached(params, session)
        elif method == "Browser.downloadWillBegin":
            self.files.begins(params)
            tab = self.strip.by_target(params.get("frameId"))
            if tab and not tab.ours and not tab.committed:
                self.close_tab(tab)  # a window that only existed to hand over a file
        elif method == "Browser.downloadProgress":
            self.files.moves(params)
        elif method == "Target.targetInfoChanged":
            self._info(params["targetInfo"])
        elif method in ("Target.targetCrashed", "Target.targetDestroyed"):
            self._ended(self.strip.by_target(params.get("targetId")), method == "Target.targetCrashed")
        elif session in self._sessions:
            self._page_event(self._sessions[session], method, params, session)

    def _ended(self, tab: Tab | None, crashed: bool) -> None:
        if tab and crashed:
            self._let_go(tab)
            tab.broken = True
            if tab.id == self.strip.active:
                self.show(tab)
            self.host.changed()
        elif tab:
            self._removed(tab)

    def _page_event(self, tab: Tab, method: str, params: dict, session: str) -> None:
        main = params.get("frameId") == tab.target and session == tab.session
        if method == "Page.javascriptDialogOpening":
            self._dialog(tab, session, params)
        elif method == "Page.javascriptDialogClosed":
            for dialog in [d for d in self.dialogs if d["session"] == session][:1]:
                self.dialogs.remove(dialog)
                self.host.changed()
        elif method == "Target.detachedFromTarget":
            tab.children.discard(params.get("sessionId", ""))
            self._sessions.pop(params.get("sessionId", ""), None)
        elif method == "Input.dragIntercepted":
            tab.lane.dragging(params.get("data") or {})
        elif method == "Page.frameStartedLoading" and main and tab.committed and not tab.loading:
            tab.set_off()
            self.host.changed()
        elif method == "Page.frameStoppedLoading" and main and not tab.pending:
            tab.loading = False
            self.host.changed()
            self.spawn(self._arrived_at(tab))
        elif method == "Page.navigatedWithinDocument" and main:
            tab.url = _shown(params.get("url", ""))
            self.host.changed()
            self.spawn(self._arrived_at(tab))
        elif method == "Page.frameNavigated" and session == tab.session and not params["frame"].get("parentId"):
            self._landed(tab, params["frame"])

    def _landed(self, tab: Tab, frame: dict) -> None:
        missed = frame.get("unreachableUrl") or ""
        tab.document = frame.get("loaderId") or tab.document
        url = _shown(frame.get("url", "") + frame.get("urlFragment", ""))
        if missed:
            if not tab.pending and tab.failed != missed:  # a link in the page, not something typed
                self._missed(tab, missed)
                self.spawn(self._explain_miss(tab, missed))
        elif url or tab.committed:
            tab.title = tab.title if url == tab.url else ""
            tab.url, tab.failed, tab.committed, tab.arrived = url, "", bool(url), True
            self._place(tab)
        self.host.changed()

    async def _explain_miss(self, tab: Tab, url: str) -> None:
        try:
            code = await self._evaluate(tab.session, "String((window.loadTimeData && loadTimeData.data_ && loadTimeData.data_.errorCode) || '')")
        except (CdpError, asyncio.TimeoutError):
            code = ""
        self._tell_failed(url, code or self.host.gate.failures.get(urlsplit_host(url).lower(), "ERR_FAILED"))

    def _attached(self, params: dict, parent: str) -> None:
        info, session, send = params["targetInfo"], params["sessionId"], self.cdp.send
        if info.get("type") == "page" and not parent and not info.get("subtype"):
            if info.get("browserContextId") != self.context:
                send("Target.closeTarget", {"targetId": info["targetId"]})  # the program's own start window
            elif self._creating and not info.get("openerId"):
                self._arrived[info["targetId"]] = (session, info)
                self._news.set()
            else:
                self._popup(session, info)
            return
        tab = self._sessions.get(parent)
        if info.get("type") == "iframe" and tab:
            self._sessions[session] = tab
            tab.children.add(session)
            send("Page.enable", session=session)
        # Frames and background workers must introduce themselves like the page does.
        send("Emulation.setUserAgentOverride", self.identity.agent(self.host.view.mode == "mobile"), session)
        send("Target.setAutoAttach", ATTACH, session)
        send("Runtime.runIfWaitingForDebugger", session=session)


def _shown(url: str) -> str:
    """An empty page has no address worth showing."""
    return "" if url.startswith(("about:blank", "chrome-error:")) else url
