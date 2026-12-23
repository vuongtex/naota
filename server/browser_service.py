"""The owner's browser as one service: on and off, the one viewer, idle rest.

Everything runs on the server's event loop; disk work and waiting for processes
go to threads. Whoever wants the browser on or off only states the wish; a
single worker steers there, so two wires or two clicks can never start two.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterable

import browser_process
from browser_config import Config, resolve_address
from browser_engine import Engine, Strip
from browser_gate import Gate
from browser_identity import View
from browser_input import TooLong, read_action
from browser_logins import LoginProblem, Logins
from browser_process import BrowserProcess, Cdp, StartError

log = logging.getLogger("naota.browser")

SAVE_BACK_SECONDS = 10.0
SEND_SECONDS = 30.0  # a wire that takes no data this long is dead
OUTBOX_LIMIT = 200
STATE_BEAT_SECONDS = 0.03
URL_LIMIT, ANSWER_LIMIT = 4096, 20_000
ACTIONS = {"copy", "key", "pointer", "scroll", "touch", "write"}


@dataclass
class Needs:
    """What the app hands in. Functions marked (thread) may touch the disk."""

    brain_dir: Callable[[str], str]  # (thread) value of `brain` -> folder
    state_dir: Callable[[], str]
    own_port: Callable[[], int]
    downloaded: Callable[[], Iterable[str]]  # (thread) browsers fetched on the Tools page, best first
    system_browser: Callable[[], str | None]  # (thread)
    languages: Callable[[], str]
    pick: Callable[[str, str], str]
    store_file: Callable[[str, str, str], tuple[str, str, int]]  # (thread) temp file, name, brain folder
    vault: Callable[[], Any] = lambda: None
    proxy: Callable[[str], str | None] = lambda address: None  # (thread) "https://name:port" -> "http://proxy:port", or nothing: straight ahead
    tie: Callable[[Any], Any] | None = None  # Windows: bind a process to NAOTA's life
    untie: Callable[[Any], None] | None = None
    kill_tree: Callable[[int], bool] | None = None
    read_config: Callable[[], Config] = Config.read
    free_memory_mb: Callable[[], int | None] = browser_process.free_memory_mb
    command: Callable[[str], list[str]] = lambda path: [path]  # how to run the program, e.g. through a wrapper
    program: Callable[..., BrowserProcess] = BrowserProcess


class Viewer:
    """One wire. Small messages keep their order; state and picture only keep the latest."""

    def __init__(self, socket: Any, brain: str, first_state: Callable[[], dict]) -> None:
        self._socket, self.brain = socket, brain
        self._state, self._state_due, self._told = first_state, True, ""
        self._messages: list[dict] = []
        self._picture: bytes | None = None
        self._news = asyncio.Event()
        self._news.set()
        self._ending: int | None = None
        self.watching = True
        self.closed = asyncio.Event()
        self._task = asyncio.create_task(self._run())

    def state_changed(self) -> None:
        self._state_due = True
        self._news.set()

    def tell(self, message: dict) -> None:
        self._messages.append(message)
        if len(self._messages) > OUTBOX_LIMIT:
            self._task.cancel()
        self._news.set()

    def show(self, picture: bytes) -> None:
        self._picture = picture
        self._news.set()

    def end(self, code: int) -> None:
        """Send what is waiting, then close with this code."""
        self._ending = code
        self._news.set()

    async def _run(self) -> None:
        code = 1011
        try:
            while True:
                await self._news.wait()
                self._news.clear()
                if self._state_due and self._ending is None:
                    self._state_due = False
                    text = json.dumps(self._state(), ensure_ascii=False)
                    if text != self._told:
                        self._told = text
                        await self._send(self._socket.send_text(text))
                while self._messages:
                    await self._send(self._socket.send_text(json.dumps(self._messages.pop(0), ensure_ascii=False)))
                if self._ending is not None:
                    code = self._ending
                    break
                if self._picture is not None and not self._state_due:
                    picture, self._picture = self._picture, None
                    await self._send(self._socket.send_bytes(picture))
                if self._state_due:
                    await asyncio.sleep(STATE_BEAT_SECONDS)  # a page may rename itself many times a second
        except (Exception, asyncio.CancelledError):
            pass  # cut off
        finally:
            self._picture, self._messages = None, []
            self.closed.set()
            try:
                await asyncio.wait_for(self._socket.close(code), 2)
            except Exception:
                pass

    @staticmethod
    async def _send(sending: Awaitable) -> None:
        await asyncio.wait_for(sending, SEND_SECONDS)


class BrowserService:
    def __init__(self, needs: Needs, *, minute: float = 60.0) -> None:
        self.needs, self.pick = needs, needs.pick
        self.config = Config()
        self.view = View()
        self.strip = Strip()
        self.viewer: Viewer | None = None
        self.gate: Gate | None = None
        self.engine: Engine | None = None
        self._program: BrowserProcess | None = None
        self._minute = minute
        self._brain = "brain"
        self._power: dict[str, Any] = {"power": "off", "why": "owner"}
        self._wish: tuple[bool, str] = (False, "owner")
        self._steering: asyncio.Task | None = None
        self._starting: asyncio.Task | None = None
        self._unseen: list[dict] = []  # news about files while nobody was looking
        self._idle: asyncio.TimerHandle | None = None
        self._sweeping: asyncio.Task | None = None
        self._stopping = self._closing = False
        self.reload_config()

    def reload_config(self) -> None:
        try:
            self.config = self.needs.read_config()
        except Exception:
            log.warning("browser settings could not be read; defaults are used")

    # --- life of the service ---

    async def startup(self) -> None:
        """Clean what a previous run left behind."""
        await asyncio.to_thread(lambda: browser_process.sweep_leftovers(self.needs.state_dir()))

    async def shutdown(self) -> None:
        """NAOTA is stopping: refresh the logins, close the browser and the wire."""
        self._closing = True
        await self.turn(False, "owner")
        if self.viewer:
            self.viewer.end(1012)
            await self.viewer.closed.wait()
        if self._sweeping:
            await self._sweeping

    # --- on and off ---

    @property
    def running(self) -> bool:
        return self._power["power"] == "on"

    async def turn(self, on: bool, why: str = "owner") -> None:
        """State the wish and wait until the browser is there."""
        self.wish(on, why)
        while self._steering:
            await asyncio.shield(self._steering)

    def wish(self, on: bool, why: str = "owner") -> None:
        if on and self._closing:
            return
        if not on and not self._wish[0] and self._power["power"] != "starting":
            if why == "owner":  # resting already; now it is the owner's own decision
                self._wish = (False, why)
                if self._power.get("why") in ("idle", "crashed"):
                    self._set_power("off", why=why)
            return
        self._wish = (on, why)
        if on and self._power["power"] != "on":
            self._set_power("starting")
        elif not on:
            self._set_power("off", why=why)
            # Once only: a second cancel would cut the cleaning up short.
            starting, self._starting = self._starting, None
            if starting:
                starting.cancel()
        if not self._steering:
            self._steering = asyncio.create_task(self._steer())

    async def _steer(self) -> None:
        try:
            while self._wish[0] != (self.engine is not None):
                if self._wish[0]:
                    starting = self._starting = asyncio.create_task(self._start())
                    try:
                        await starting
                    except asyncio.CancelledError:
                        if not starting.cancelled():
                            raise
                    except StartError as error:
                        if self._wish[0]:
                            self._wish = (False, "owner")
                            self._set_power("failed", code=error.code, text=self._why_not(error))
                    finally:
                        self._starting = None
                else:
                    await self._stop()
            if self.engine and not self.running:  # wished off and on again before anything was done
                self._set_power("on")
                self._watching_changed()
        finally:
            self._steering = None

    async def _start(self) -> None:
        self.reload_config()
        needs = self.needs
        kind, path = await self.find()
        blocked = self._blocked(kind)
        if blocked:
            raise blocked
        deadline = time.monotonic() + browser_process.START_SECONDS
        folder = await asyncio.to_thread(lambda: browser_process.make_run_folder(needs.state_dir()))
        program = needs.program(folder, tie=needs.tie, untie=needs.untie, kill_tree=needs.kill_tree)
        gate, engine, cdp = None, None, None
        languages = needs.languages() or "en"
        try:
            gate = self.gate = Gate(lambda: {int(needs.own_port()), gate.port, *program.ports()}, needs.proxy)
            await gate.open()
            plain = ",".join(p.partition(";")[0].strip() for p in languages.split(","))
            await program.start(needs.command(path), [f"--proxy-server=socks5://127.0.0.1:{gate.port}", f"--lang={plain.split(',')[0]}",
                                                      f"--accept-lang={plain}"], deadline)
            engine = Engine(cdp := Cdp(program.line, lambda *event: engine.event(*event), lambda: self._died(engine)), self.strip, self, folder)
            try:
                await asyncio.wait_for(engine.open(languages, lambda context: Logins(needs.vault, cdp, context)), max(1.0, deadline - time.monotonic()))
            except Exception as error:
                await asyncio.sleep(0.1)  # let it finish its last sentence
                raise await asyncio.to_thread(program.why, error) from error
        except BaseException as error:
            why = error if isinstance(error, (StartError, asyncio.CancelledError)) else program.why(error)
            await asyncio.shield(self._clear(program, gate, engine, cdp, folder, ask=False))
            if why is error:
                raise
            log.exception("the browser could not start")
            raise why from error
        self.engine, self._program, self._folder = engine, program, folder
        engine.screen.watch(self.watched)
        self._set_power("on")
        engine.view_changed()  # the frame may have changed while it was starting
        self._watch_idle()

    async def _stop(self) -> None:
        engine, program, gate = self.engine, self._program, self.gate
        self._stopping = True  # from here on its end is no crash, whatever is wished meanwhile
        if not engine.cdp.closed:
            try:
                await asyncio.wait_for(engine.save_logins(), SAVE_BACK_SECONDS)
            except Exception as error:
                log.warning("logins were not refreshed: %s", type(error).__name__)
        await self._clear(program, gate, engine, engine.cdp, self._folder, ask=not engine.cdp.closed)
        self.engine = self._program = None
        self._stopping = False
        self.changed()

    async def _clear(self, program: BrowserProcess, gate: Gate | None, engine: Engine | None, cdp: Cdp | None, folder: str, ask: bool) -> None:
        if engine:
            await engine.close()
        await program.finish((lambda: cdp.call("Browser.close")) if ask else None)
        if cdp:
            await cdp.close()
        if gate:
            await gate.close()
        # Windows may hold the files for a while: do not make a restart wait for that.
        self._sweeping = asyncio.create_task(asyncio.to_thread(browser_process.remove_folder, folder))

    def _died(self, engine: Engine | None) -> None:
        """The line to the browser broke without us asking."""
        if engine and engine is self.engine and not self._stopping:
            self.wish(False, "crashed")

    # --- may it run ---

    async def find(self) -> tuple[str, str]:
        needs, config = self.needs, self.config
        return await asyncio.to_thread(browser_process.find_browser, config, needs.downloaded, needs.system_browser)

    def _blocked(self, kind: str) -> StartError | None:
        """What would stop a start right now."""
        if not self.config.enabled:
            return StartError("disabled")
        if not self.config.has_libs and kind != "custom":
            return StartError("no_libs")
        if kind == "missing":
            return StartError("missing")
        free, need = self.needs.free_memory_mb(), browser_process.MIN_FREE_MB
        if free is None or free >= need:
            return None
        return StartError("low_memory", (
            f"Máy chỉ còn khoảng {free} MB RAM trống, chưa đủ để bật trình duyệt (cần {need} MB). Tắt bớt việc đang chạy rồi mở lại trang.",
            f"Only about {free} MB of RAM is free, not enough to start the browser (it needs {need} MB). Stop something that is running, then open the page again."))

    def low_memory(self) -> tuple[str, str] | None:
        """Why one more tab is not possible, or None."""
        free = self.needs.free_memory_mb()
        if free is None or free >= browser_process.MIN_FREE_MB:
            return None
        return f"Máy chỉ còn khoảng {free} MB RAM trống, không mở thêm tab.", f"Only about {free} MB of RAM is free; no new tab."

    def tabs_full(self) -> tuple[str, str]:
        most = self.config.max_tabs
        return f"Đã đủ {most} tab, đóng bớt rồi mở lại.", f"{most} tabs are open, the most allowed. Close one, then try again."

    def _why_not(self, error: StartError) -> str:
        if error.code == "start_failed":
            vi, en = error.reason
            return f"{self.pick(f'Không bật được trình duyệt ({vi}).', f'The browser did not start ({en}).')} {error.detail}".strip()
        return self.pick(*{
            "disabled": ("Trình duyệt đang tắt trên máy này (biến môi trường NAOTA_BROWSER=0).",
                         "The browser is turned off on this machine (environment variable NAOTA_BROWSER=0)."),
            "missing": ("Máy này chưa có trình duyệt. Tải bản Chromium ở trang Công cụ.",
                        "This machine has no browser yet. Download Chromium on the Tools page."),
            "no_libs": ("Bản Docker này được build không kèm thư viện cho Chromium (WITH_BROWSER_DEPS=0), nên trình duyệt không chạy được ở đây.",
                        "This Docker image was built without Chromium's libraries (WITH_BROWSER_DEPS=0), so the browser cannot run here."),
        }.get(error.code, error.reason))

    async def status(self) -> dict[str, Any]:
        if not self.engine and not self._steering:
            self.reload_config()
        kind, _path = await self.find()
        memory = await asyncio.to_thread(browser_process.tree_memory_mb, self._program.pid) if self._program else None
        blocked = None if self.running else self._blocked(kind)
        reason = self._why_not(blocked) if blocked else self._power.get("text", "")
        return {"enabled": self.config.enabled, "executable_kind": kind, "running": self.running, "tabs": len(self.strip.tabs),
                "max_tabs": self.config.max_tabs, "idle_min": self.config.idle_min, "viewer": self.watched, "mem_mb": memory, "reason": reason}

    # --- telling the viewer ---

    def _set_power(self, power: str, **more: Any) -> None:
        self._power = {"power": power, **more}
        if power != "on" and self.engine:
            self.engine.screen.watch(False)
        self.changed()

    def state(self) -> dict[str, Any]:
        live = self.running and self.engine
        dialog = next(({k: d[k] for k in ("id", "tab", "host", "kind", "text", "preset")} for d in self.engine.dialogs), None) if live else None
        tabs = self.strip.tabs
        if not live:  # an empty tab is not kept, so do not show it as resting either
            tabs = [t for t in tabs if t.url]
        return {
            "type": "state", **self._power, "active": self.strip.active if any(t.id == self.strip.active for t in tabs) else 0,
            "max_tabs": self.config.max_tabs, "idle_min": self.config.idle_min, "dialog": dialog,
            "tabs": [{"id": t.id, "asleep": t.asleep or not live, "back": t.back, "forward": t.forward, "broken": t.broken, "loading": t.loading and bool(live),
                      "login": (self.engine.logins.bound.get(t.site) if live and self.engine.logins and t.site else None),
                      "ours": t.ours, "ref": t.ref, "site": t.site, "title": t.title, "url": t.url[:URL_LIMIT]} for t in tabs]}

    def changed(self) -> None:
        if self.viewer:
            self.viewer.state_changed()

    def tell(self, message: dict) -> None:
        if self.viewer:
            self.viewer.tell(message)
        elif message["type"] == "file":
            self._unseen = [*self._unseen[-99:], message]

    def notice(self, code: str, vi: str, en: str) -> None:
        self.tell({"type": "notice", "code": code, "text": self.pick(vi, en)})

    def post(self, picture: bytes) -> bool:
        if not self.viewer:
            return False
        self.viewer.show(picture)
        return True

    async def store_file(self, temp: str, name: str) -> tuple[str, str, int]:
        brain = self.viewer.brain if self.viewer else self._brain
        return await asyncio.to_thread(lambda: self.needs.store_file(temp, name, self.needs.brain_dir(brain)))

    # --- the viewer ---

    @property
    def watched(self) -> bool:
        return bool(self.viewer and self.viewer.watching)

    def attach(self, socket: Any, brain: str, wake: bool) -> Viewer:
        """A new wire takes the place of the old one."""
        old, self._brain = self.viewer, brain
        self.viewer = viewer = Viewer(socket, brain, self.state)
        if old:
            old.tell({"type": "taken"})
            old.end(1000)
        for message in self._unseen:
            viewer.tell(message)
        self._unseen = []
        if self._closing:
            viewer.end(1012)
        elif wake:
            self.wish(True)
        if self.engine:
            self.engine.screen.new_wire()
        self._watching_changed()
        return viewer

    def detach(self, viewer: Viewer) -> None:
        viewer.end(1000)
        if self.viewer is viewer:
            self.viewer = None
            self._watching_changed()

    def _watching_changed(self) -> None:
        if self.engine and self.running:
            self.engine.screen.watch(self.watched)
        self._watch_idle()

    def _watch_idle(self) -> None:
        if self._idle:
            self._idle.cancel()
            self._idle = None
        if not self.watched and self._wish[0]:
            self._idle = asyncio.get_running_loop().call_later(self.config.idle_min * self._minute, self.wish, False, "idle")

    # --- what the page sends ---

    def receive(self, viewer: Viewer, text: str) -> None:
        """Every message is dealt with at once; only actions on a page wait in that page's lane."""
        try:
            message = json.loads(text)
        except ValueError:
            return
        if viewer is not self.viewer or not isinstance(message, dict):
            return
        kind = message.get("type")
        if kind == "power":
            self.wish(message.get("on") is True)
        elif kind == "watching":
            viewer.watching = message.get("on") is not False
            self._watching_changed()
            if viewer.watching and self._power.get("why") == "idle":
                self.wish(True)
        elif kind == "view":
            view = View.read(message)
            if view and view != self.view:
                self.view = view
                if self.engine and self.running:
                    self.engine.view_changed()
        elif kind == "go":
            self._go(message)
        elif kind == "open_tab":
            self._open_tab(message)
        elif self.engine and self.running:
            self._command(kind, message)

    def _refuse(self, message: dict, code: str, vi: str, en: str) -> None:
        self.tell({"type": "refused", "n": message.get("n"), "code": code, "text": self.pick(vi, en)})

    def _not_running(self, message: dict) -> bool:
        if self.engine and self.running:
            return False
        self._refuse(message, "not_running", "Trình duyệt chưa bật.", "The browser is not running.")
        return True

    def _go(self, message: dict) -> None:
        url = resolve_address(message.get("text"), self.config.search)
        tab = self.strip.get(message.get("tab"))
        if self._not_running(message):
            return
        if not url:
            self._refuse(message, "bad_address", "Chỉ mở được địa chỉ web (http, https).", "Only web addresses (http, https) can be opened.")
        elif tab:
            self.engine.go(tab, url)

    def _open_tab(self, message: dict) -> None:
        if self._not_running(message):
            return
        low = self.low_memory()
        if len(self.strip.tabs) >= self.config.max_tabs:
            self._refuse(message, "tab_limit", *self.tabs_full())
        elif low:
            self._refuse(message, "low_memory", *low)
        else:
            self.engine.open_tab(str(message.get("ref") or "")[:200])

    def _command(self, kind: Any, message: dict) -> None:
        engine, tab = self.engine, self.strip.get(message.get("tab"))
        if kind == "seen":
            engine.screen.seen(message.get("number"))
        elif kind == "answer":
            engine.answer(message.get("id"), message.get("ok") is True, str(message.get("text") or "")[:ANSWER_LIMIT])
        elif kind == "sign_in":
            engine.spawn(self._sign_in(engine, message))
        elif kind == "show_tab" and tab:
            engine.show(tab)
        elif kind == "close_tab" and tab:
            engine.close_tab(tab)
        elif kind == "history" and tab:
            engine.history(tab, message.get("act"))
        elif kind in ACTIONS:
            self._act(message)

    def _act(self, message: dict) -> None:
        tab = self.strip.current
        try:
            action = read_action(message)
        except TooLong:
            self.notice("too_long", "Đoạn chữ quá dài, chưa gõ gì vào trang. Hãy chia nhỏ ra.", "The text is too long; nothing was typed. Split it up.")
            return
        # Like any browser, a page that shows a dialog takes nothing else.
        if not action or not tab or not tab.lane or any(d["tab"] == tab.id for d in self.engine.dialogs):
            return
        if action["kind"] == "key" and action["key"] == "F5":
            if action["act"] == "down":
                self.engine.history(tab, "reload")
            return
        tab.lane.push(action)

    async def _sign_in(self, engine: Engine, message: dict) -> None:
        login_id, url = str(message.get("login_id") or ""), str(message.get("url") or "")
        tab = self.strip.current
        if not (tab and tab.ours and not tab.url and not tab.want):
            if len(self.strip.tabs) < self.config.max_tabs and not self.low_memory():
                engine.open_tab()
            tab = self.strip.current

        async def session() -> str:
            for _ in range(200):  # 20 s: as long as making a tab may take
                if tab.session:
                    return tab.session
                await asyncio.sleep(0.1)
            raise LoginProblem("not_running")

        try:
            address = await engine.logins.renew(login_id, url, message.get("fresh") is True, session)
        except LoginProblem as problem:
            address = resolve_address(url) if url else ""
            if problem.text:
                self.tell({"type": "notice", "code": "page_failed", "text": problem.text})
        if address and tab in self.strip.tabs:
            engine.go(tab, address)

    # --- the save box ---

    async def login_page(self, number: Any) -> tuple[Engine, Any]:
        if not (self.engine and self.running):
            raise LoginProblem("not_running")
        tab = self.strip.get(number) or self.strip.current
        if not tab or not tab.url:
            raise LoginProblem("no_site")
        return self.engine, tab

    async def preview_login(self, number: Any) -> dict[str, Any]:
        engine, tab = await self.login_page(number)
        return await self._from_browser(engine.logins.preview(tab.url, tab.title))

    async def save_login(self, number: Any, sites: list[str], login_id: str, name: str) -> dict[str, Any]:
        engine, tab = await self.login_page(number)
        login = await self._from_browser(engine.logins.save(tab.url, tab.title, sites, login_id, name))
        self.changed()
        return login

    async def _from_browser(self, work: Awaitable) -> Any:
        try:
            return await work
        except (browser_process.BrowserGone, browser_process.CdpError, asyncio.TimeoutError) as error:
            raise LoginProblem("not_running") from error
