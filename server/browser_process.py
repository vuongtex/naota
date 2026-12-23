"""Find, start and end the browser program, and talk to it over a pipe or a local port.

The browser must never outlive NAOTA: on Windows the app hands in a job-like
tie; elsewhere a tiny shell watches a pipe only NAOTA holds and kills the whole
process group the moment that pipe closes, however NAOTA died.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Awaitable, Callable, Iterable

from browser_config import SLOW_FILE_SECONDS, Config

log = logging.getLogger("naota.browser")
WINDOWS = os.name == "nt"

START_SECONDS = 30.0
CLOSE_SECONDS = 5.0
REAP_SECONDS = 5.0  # with CLOSE_SECONDS: who turns it off and on again waits 10 s at most
MIN_FREE_MB = 300
LEFTOVERS = re.compile(r"(?:run|profile|downloads)-.+")

FLAGS = [
    "--headless=new", "--no-first-run", "--no-default-browser-check", "--no-startup-window", "--noerrdialogs",
    "--disable-extensions", "--disable-sync", "--disable-default-apps", "--disable-component-update",
    "--disable-background-networking", "--disable-breakpad", "--disable-crash-reporter", "--disable-popup-blocking",
    "--disable-blink-features=AutomationControlled", "--mute-audio", "--password-store=basic", "--use-mock-keychain",
    "--disable-features=Translate,Prerender2,MediaRouter,OptimizationHints,PasswordManagerOnboarding,AutofillServerCommunication",
    "--deny-permission-prompts",
    # Nothing may leave except through our gate.
    "--disable-quic", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--proxy-bypass-list=<-loopback>",
]


class StartError(Exception):
    """The browser cannot run; `code` is one of the contract's failure codes.

    `reason` is what the owner reads (Vietnamese, English), `detail` the browser's own last words."""

    def __init__(self, code: str, reason: tuple[str, str] = ("", ""), detail: str = "") -> None:
        super().__init__(detail or reason[1] or code)
        self.code, self.reason, self.detail = code, reason, detail


class BrowserGone(Exception):
    """The line to the browser is closed."""


# --- finding it --------------------------------------------------------------

def find_browser(config: Config, downloaded: Callable[[], Iterable[str]], system: Callable[[], str | None]) -> tuple[str, str]:
    """(kind, path); kind is custom, downloaded, system or missing. Touches the disk."""
    if not config.enabled:
        return "missing", ""
    if config.path and _can_run(config.path):
        return "custom", config.path
    for path in downloaded() or ():
        if _can_run(str(path)):
            return "downloaded", str(path)
    path = system()
    return ("system", str(path)) if path and _can_run(str(path)) else ("missing", "")


def _can_run(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK) and (not WINDOWS or path.lower().endswith((".exe", ".bat", ".cmd", ".com")))


def free_memory_mb() -> int | None:
    """Memory left for new work; None where the system does not say."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        with open("/proc/meminfo", encoding="ascii") as handle:
            free = next(int(line.split()[1]) // 1024 for line in handle if line.startswith("MemAvailable"))
    except (OSError, StopIteration, ValueError, IndexError):
        return None
    try:  # a container may be allowed less than the machine has
        base = "/sys/fs/cgroup/memory."
        with open(base + "max", encoding="ascii") as top, open(base + "current", encoding="ascii") as now, open(base + "stat", encoding="ascii") as stat:
            cache = next((int(line.split()[1]) for line in stat if line.startswith("inactive_file ")), 0)
            free = min(free, (int(top.read()) - int(now.read()) + cache) // 1048576)
    except (OSError, ValueError):
        pass
    return max(0, free)


def tree_memory_mb(pid: int) -> int | None:
    """Memory of a process and all its children, shared pages counted once. Linux only."""
    if not sys.platform.startswith("linux"):
        return None
    children: dict[int, list[int]] = {}
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                with open(f"/proc/{name}/stat", encoding="utf-8", errors="replace") as handle:
                    children.setdefault(int(handle.read().rpartition(")")[2].split()[1]), []).append(int(name))
            except (OSError, ValueError, IndexError):
                continue
    total, waiting = 0, [pid]
    while waiting:
        current = waiting.pop()
        waiting += children.get(current, ())
        for source, field in (("smaps_rollup", "Pss:"), ("status", "VmRSS:")):
            try:
                with open(f"/proc/{current}/{source}", encoding="utf-8", errors="replace") as handle:
                    total += next(int(line.split()[1]) for line in handle if line.startswith(field))
                break
            except (OSError, StopIteration, ValueError):
                continue
    return total // 1024


# --- temp folders ------------------------------------------------------------

def make_run_folder(state_dir: str) -> str:
    base = os.path.join(state_dir, "browser-panel")
    os.makedirs(base, mode=0o700, exist_ok=True)
    return tempfile.mkdtemp(prefix="run-", dir=base)  # readable by the owner only


def sweep_leftovers(state_dir: str) -> None:
    base = os.path.join(state_dir, "browser-panel")
    try:
        names = [n for n in os.listdir(base) if LEFTOVERS.fullmatch(n)]
    except OSError:
        return
    for name in names:
        path = os.path.join(base, name)
        if os.path.isdir(path) and not os.path.islink(path):
            remove_folder(path, patience=0)


def remove_folder(path: str, patience: float = SLOW_FILE_SECONDS) -> None:
    """On Windows a virus scanner may still be reading what the browser left."""
    until = time.monotonic() + patience
    while True:
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path) or time.monotonic() >= until:
            return
        time.sleep(0.1)


# --- the line to it ----------------------------------------------------------

class PipeLine(asyncio.Protocol):
    """Messages end with a zero byte in both directions."""

    def __init__(self) -> None:
        self._chunks: list[bytes] = []
        self._writer: Any = None
        self._reader: Any = None
        self.receive: Callable[[str], None] = lambda text: None
        self.gone: Callable[[], None] = lambda: None

    async def open(self, read_fd: int, write_fd: int) -> None:
        loop = asyncio.get_running_loop()
        self._reader, _ = await loop.connect_read_pipe(lambda: self, os.fdopen(read_fd, "rb", 0))
        self._writer, _ = await loop.connect_write_pipe(asyncio.Protocol, os.fdopen(write_fd, "wb", 0))

    def data_received(self, data: bytes) -> None:
        first, *rest = data.split(b"\0")
        self._chunks.append(first)
        for piece in rest:
            message, self._chunks = b"".join(self._chunks), [piece]
            self.receive(message.decode("utf-8", "replace"))

    def connection_lost(self, error: Exception | None) -> None:
        self.gone()

    def send(self, text: str) -> None:
        if self._writer and not self._writer.is_closing():
            self._writer.write(text.encode("utf-8", "replace") + b"\0")

    async def close(self) -> None:
        for end in (self._writer, self._reader):
            if end:
                end.close()


class SocketLine:
    """The same line over a port only this machine can reach (Windows)."""

    def __init__(self) -> None:
        self.receive: Callable[[str], None] = lambda text: None
        self.gone: Callable[[], None] = lambda: None
        self._outbox: asyncio.Queue[str] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []
        self._socket: Any = None
        self.port = 0

    async def open(self, url: str) -> None:
        import inspect

        from websockets.asyncio.client import connect
        options: dict[str, Any] = {"max_size": None, "compression": None, "ping_interval": None, "open_timeout": START_SECONDS}
        if "proxy" in inspect.signature(connect.__init__).parameters:
            options["proxy"] = None  # newer versions would obey HTTP_PROXY
        self.port = int(url.split(":")[2].split("/")[0])
        self._socket = await connect(url, **options)
        self._tasks = [asyncio.create_task(self._read()), asyncio.create_task(self._write())]

    async def _read(self) -> None:
        try:
            async for message in self._socket:
                self.receive(message if isinstance(message, str) else message.decode("utf-8", "replace"))
        except Exception:
            pass
        self.gone()

    async def _write(self) -> None:
        try:
            while True:
                await self._socket.send(await self._outbox.get())
        except Exception:
            pass  # the reader notices the closed line

    def send(self, text: str) -> None:
        self._outbox.put_nowait(text)

    async def close(self) -> None:
        for task in self._tasks:
            task.cancel()
        if self._socket:
            try:
                await asyncio.wait_for(self._socket.close(), 1)
            except Exception:
                pass


class Cdp:
    """Commands with answers, and events, over one line."""

    def __init__(self, line: Any, on_event: Callable[[str, dict, str], None], on_gone: Callable[[], None]) -> None:
        self._line, self._on_event, self._on_gone = line, on_event, on_gone
        self._next, self._waiting = 0, {}
        self.closed = False
        line.receive, line.gone = self._received, self._gone

    def send(self, method: str, params: dict | None = None, session: str = "",
             answered: Callable[[dict | None, str], None] | None = None) -> asyncio.Future:
        """Leaves at once, in call order. The future may be ignored.

        `answered(result, error)` runs in line with the events around the
        answer; a future would only wake up after them.
        """
        future = asyncio.get_running_loop().create_future()
        future.add_done_callback(lambda f: f.cancelled() or f.exception())  # an ignored failure stays quiet
        if self.closed:
            future.set_exception(BrowserGone())
            return future
        self._next += 1
        number = self._next
        self._waiting[number] = (future, answered)
        future.add_done_callback(lambda f: self._waiting.pop(number, None))
        message = {"id": number, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        self._line.send(json.dumps(message, ensure_ascii=True))
        return future

    async def call(self, method: str, params: dict | None = None, session: str = "", timeout: float = 10.0) -> dict:
        return await asyncio.wait_for(self.send(method, params, session), timeout)

    def _received(self, text: str) -> None:
        try:
            message = json.loads(text)
        except ValueError:
            return
        entry = self._waiting.pop(message.get("id"), None)
        if entry:
            future, answered = entry
            error, result = message.get("error"), message.get("result") or {}
            if answered:
                answered(None if error else result, str((error or {}).get("message", "")))
            if not future.done():
                if error:
                    future.set_exception(CdpError(str(error.get("message", ""))))
                else:
                    future.set_result(result)
        elif "method" in message:
            try:
                self._on_event(message["method"], message.get("params") or {}, message.get("sessionId", ""))
            except Exception:
                log.exception("browser event %s failed", message["method"])

    def _gone(self) -> None:
        if not self.closed:
            self.closed = True
            for future, _answered in list(self._waiting.values()):
                if not future.done():
                    future.set_exception(BrowserGone())
            self._on_gone()

    async def close(self) -> None:
        self._on_gone = lambda: None
        self._gone()
        await self._line.close()


class CdpError(Exception):
    pass


# --- the program -------------------------------------------------------------

class BrowserProcess:
    """One running browser. `tie`, `untie` and `kill_tree` are handed in for Windows."""

    def __init__(self, folder: str, *, tie: Callable[[subprocess.Popen], Any] | None, untie: Callable[[Any], None] | None,
                 kill_tree: Callable[[int], bool] | None) -> None:
        self.folder = folder
        self._tie, self._untie, self._kill_tree = tie, untie, kill_tree
        self._words = os.path.join(folder, "words.txt")  # what the browser says about itself
        self._process: subprocess.Popen | None = None
        self._handle: Any = None
        self._guard: subprocess.Popen | None = None
        self.line: Any = None

    @property
    def pid(self) -> int:
        return self._process.pid if self._process else 0

    def ports(self) -> set[int]:
        """Ports that control the browser; pages must never reach them."""
        return {self.line.port} if getattr(self.line, "port", 0) else set()

    async def start(self, command: list[str], arguments: list[str], deadline: float) -> None:
        profile = os.path.join(self.folder, "profile")
        os.mkdir(profile, 0o700)
        full = [*command, *FLAGS, *arguments, f"--user-data-dir={profile}"]
        if sys.platform.startswith("linux"):
            full.append("--disable-dev-shm-usage")
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            full.append("--no-sandbox")
        try:
            if WINDOWS:
                await asyncio.to_thread(self._start_with_port, full + ["--remote-debugging-port=0"])
                self.line = SocketLine()
                await asyncio.wait_for(self.line.open(await self._port_address(profile, deadline)), max(0.1, deadline - time.monotonic()))
            else:
                ends = await asyncio.to_thread(self._start_with_pipe, full + ["--remote-debugging-pipe"])
                self.line = PipeLine()
                await self.line.open(*ends)
        except (OSError, asyncio.TimeoutError) as error:
            raise await asyncio.to_thread(self.why, error) from error

    def why(self, error: BaseException) -> StartError:
        """What went wrong while starting, for the owner: it left, it took too long, or the system said no."""
        code = self.exit_code()
        if code is not None:
            reason = (f"trình duyệt tự tắt khi đang bật, mã {code}", f"the browser exited while starting, code {code}")
        elif isinstance(error, asyncio.TimeoutError):
            reason = (f"sau {START_SECONDS:.0f} giây trình duyệt vẫn chưa mở cổng DevTools, có thể trình diệt virus đang giữ nó",
                      f"no DevTools port after {START_SECONDS:.0f} s, an antivirus may be holding the browser")
        else:
            reason = (getattr(error, "strerror", None) or str(error) or type(error).__name__,) * 2
        return StartError("start_failed", reason, self.last_words())

    def _start_with_port(self, full: list[str]) -> None:
        with open(self._words, "wb") as words:
            self._process = subprocess.Popen(full, stdin=subprocess.DEVNULL, stdout=words, stderr=words,
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._handle = self._tie(self._process) if self._tie else None
        if self._handle is None:
            log.warning("the browser could not be tied to NAOTA's life; it will be closed on a normal stop only")

    def _start_with_pipe(self, full: list[str]) -> tuple[int, int]:
        # The pipes travel as stdin and stdout and the shell renames them, so no
        # Python runs in the child and no descriptor above 9 is ever named.
        theirs_in, ours_out = os.pipe()
        ours_in, theirs_out = os.pipe()
        try:
            with open(self._words, "wb") as words:
                self._process = subprocess.Popen(
                    ["/bin/sh", "-c", 'exec 3<&0 4>&1 </dev/null >&2; exec "$@"', "sh", *full],
                    stdin=theirs_in, stdout=theirs_out, stderr=words, start_new_session=True)
            self._guard = subprocess.Popen(["/bin/sh", "-c", 'read _; kill -9 "-$1"', "sh", str(self._process.pid)],
                                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except BaseException:
            os.close(ours_in), os.close(ours_out)
            raise
        finally:
            os.close(theirs_in), os.close(theirs_out)
        return ours_in, ours_out

    async def _port_address(self, profile: str, deadline: float) -> str:
        marker = os.path.join(profile, "DevToolsActivePort")

        def look() -> str:
            said = re.search(r"DevTools listening on (ws://\S+)", self.last_words(100_000))
            if said:
                return said[1]
            try:
                with open(marker, encoding="ascii") as handle:
                    port, path = handle.read().split()
                return f"ws://127.0.0.1:{int(port)}{path}"
            except (OSError, ValueError):
                return ""

        while time.monotonic() < deadline:
            address = await asyncio.to_thread(look)
            if address:
                return address
            if self.ended():
                raise OSError("the browser ended by itself")
            await asyncio.sleep(0.05)
        raise asyncio.TimeoutError

    def last_words(self, size: int = 600) -> str:
        """The end of what the browser printed, for the owner to read."""
        try:
            with open(self._words, "rb") as handle:
                handle.seek(max(0, os.path.getsize(self._words) - size))
                text = handle.read().decode("utf-8", "replace")
        except OSError:
            return ""
        return "".join(c if c.isprintable() or c == "\n" else " " for c in text).strip()

    def ended(self) -> bool:
        return not self._process or self.exit_code() is not None

    def exit_code(self) -> int | None:
        """How it exited (a signal as a negative number), without letting the system reuse its number yet."""
        if not self._process or self._process.returncode is not None:
            return self._process.returncode if self._process else None
        if hasattr(os, "waitid"):
            try:
                about = os.waitid(os.P_PID, self._process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                return -1
            return None if about is None else about.si_status if about.si_code == os.CLD_EXITED else -about.si_status
        return self._process.poll()

    async def finish(self, ask: Callable[[], Awaitable[Any]] | None) -> None:
        """Ask it to close, wait a little, then end whatever is left of the tree."""
        if self._process and ask and not self.ended():
            until = time.monotonic() + CLOSE_SECONDS
            try:
                await asyncio.wait_for(ask(), 2)
            except Exception:
                pass
            while not self.ended() and time.monotonic() < until:
                await asyncio.sleep(0.05)
        await asyncio.to_thread(self._end)
        if self.line:
            await self.line.close()

    def _end(self) -> None:
        process, self._process = self._process, None
        if process and process.returncode is None:  # not collected yet, so the number is still its own
            if WINDOWS:
                if process.poll() is None and not (self._kill_tree and self._kill_tree(process.pid)):
                    process.kill()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
            try:
                process.wait(REAP_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
        guard, self._guard = self._guard, None
        if guard:  # it must not outlive the group it watches
            guard.kill()
            guard.wait()
            guard.stdin.close()
        handle, self._handle = self._handle, None
        if handle is not None and self._untie:
            self._untie(handle)
