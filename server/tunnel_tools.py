"""The outside world of the remote tunnel: processes, the clock, cloudflared, Tailscale."""
import collections
import ctypes
import errno
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

from tunnel_text import plain_line

WINDOWS = os.name == "nt"
RELEASES = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
GRACE = 3        # seconds between asking a process to stop and killing it
ASK_LIMIT = 4    # seconds for a short Tailscale command
POLL = 0.1       # seconds between looks at something that cannot wake us
_NO_WINDOW = {"creationflags": 0x08000000} if WINDOWS else {"start_new_session": True}


class Clock:
    """Real time; tests pass a pace above 1 to live faster."""

    def __init__(self, pace=1.0):
        self.pace = pace

    def time(self):
        return time.time()

    def tick(self):
        return time.monotonic() * self.pace

    def real(self, seconds):
        return max(0.0, seconds / self.pace)


class Child:
    """A running program whose output is always drained; only the tail is kept."""

    def __init__(self, tools, argv, env=None, on_line=None, on_end=None, mask=None, keep=40):
        self.tools, self.lines = tools, collections.deque(maxlen=keep)
        self._on_line, self._on_end, self._mask = on_line, on_end, mask or (lambda line: line)
        self.proc = tools.popen([str(part) for part in argv], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=env, **_NO_WINDOW)
        self.pid = self.proc.pid
        self._reader = threading.Thread(target=self._read, name="tunnel-output", daemon=True)
        self._reader.start()

    def _read(self):
        with self.proc.stdout as pipe:
            for raw in iter(lambda: pipe.readline(65536), b""):
                line = self._mask(plain_line(raw.decode("utf-8", "replace")))
                if line:
                    self.lines.append(line)
                    if self._on_line:
                        try:
                            self._on_line(self, line)
                        except Exception:  # reading must go on or the program blocks
                            self.tools.log.exception("could not understand a tunnel line")
        if self._on_end:
            self._on_end()

    def ended(self):
        return self.proc.poll() is not None

    def settle(self):
        """After the end: let the reader finish the last lines."""
        self._reader.join(1)
        return list(self.lines)

    def _wait(self, seconds):
        try:
            self.proc.wait(self.tools.clock.real(seconds))
            return True
        except subprocess.TimeoutExpired:
            return False

    def close(self):
        """Stop it and its children. True when it is really gone."""
        if WINDOWS:
            # A hidden console program cannot be asked nicely, and once the parent is gone
            # its children can no longer be found: so the whole tree at once.
            if not self.ended() and not (self.tools.kill_tree(self.pid) and self._wait(GRACE)):
                try:
                    self.proc.kill()
                except OSError:
                    pass
            return self._wait(GRACE)
        if not self.ended():
            _signal_group(self.pid, signal.SIGTERM)
            self._wait(GRACE)
        _signal_group(self.pid, signal.SIGKILL)  # also children that outlived it
        return self._wait(GRACE)


def _signal_group(pid, number):
    try:
        os.killpg(pid, number)
    except OSError:
        pass


class Tools:
    """How programs are started, recognised and killed. kill_tree(pid) -> bool is for Windows."""

    def __init__(self, log, kill_tree, popen=subprocess.Popen, clock=None, system=sys.platform):
        self.log, self.kill_tree, self.popen = log, kill_tree, popen
        self.clock, self.system = clock or Clock(), system

    def run(self, argv, limit, env=None):
        """(exit code or None when it had to be stopped, its last lines)."""
        child = Child(self, argv, env)
        try:
            child._wait(limit)
            code = child.proc.poll()
        finally:
            child.close()
        return code, child.settle()

    def birth(self, pid):
        """When a process started, in a form that never repeats for a reused number; "" if gone."""
        try:
            if self.system.startswith("linux"):
                stat = Path(f"/proc/{pid}/stat").read_text()
                boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
                fields = stat.rsplit(")", 1)[1].split()
                return "" if fields[0] == "Z" else f"{boot}:{fields[19]}"
            if WINDOWS:
                return _windows_birth(pid)
            return self._ps(pid, "lstart=")
        except (OSError, IndexError, subprocess.SubprocessError):
            return ""

    def command_of(self, pid):
        try:
            if self.system.startswith("linux"):
                return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
            if WINDOWS:
                return _quiet(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                               f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"])
            return self._ps(pid, "command=")
        except (OSError, subprocess.SubprocessError):
            return ""

    @staticmethod
    def _ps(pid, column):
        return _quiet(["ps", "-ww", "-o", column, "-p", str(int(pid))])

    def kill_stranger(self, pid):
        """Kill a process left by an earlier run. True when it is gone."""
        born = self.birth(pid)
        if WINDOWS:
            self.kill_tree(pid)
        for number in () if WINDOWS else (signal.SIGTERM, signal.SIGKILL):
            _signal_group(pid, number)
            try:
                os.kill(pid, number)
            except OSError:
                pass
            if self._gone(pid, born):
                break
        return self._gone(pid, born)

    def _gone(self, pid, born):
        end = self.clock.tick() + GRACE
        while self.birth(pid) == born != "":
            if self.clock.tick() > end:
                return False
            time.sleep(self.clock.real(POLL))
        return True


def _quiet(argv):
    done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=15, env={**os.environ, "LC_ALL": "C"}, **_NO_WINDOW)
    return done.stdout.decode("utf-8", "replace").strip()


def _windows_birth(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, int(pid))  # query limited information
    if not handle:
        return ""
    handle = ctypes.c_void_p(handle)
    try:
        code, times = ctypes.c_ulong(), [ctypes.c_ulonglong() for _ in range(4)]
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:
            return ""  # 259: still running
        return str(times[0].value) if kernel.GetProcessTimes(handle, *map(ctypes.byref, times)) else ""
    finally:
        kernel.CloseHandle(handle)


def plain_reason(why):
    """(vi, en) few words for a failed download or start; never a path or the raw error."""
    code = getattr(getattr(why, "response", None), "status_code", 0)
    if code:
        return f"HTTP {code}", f"HTTP {code}"
    kinds = {kind.__name__ for kind in type(why).__mro__}
    number = getattr(why, "winerror", None) or getattr(why, "errno", None)
    if kinds & {"TimeoutException", "TimeoutError"}:
        return "chờ quá lâu", "timed out"
    if kinds & {"TransportError", "ConnectionError"}:
        return "không nối được mạng", "no connection"
    if number in (225, 226):  # Windows: stopped as a virus
        return "phần mềm diệt virus chặn", "blocked by antivirus software"
    if isinstance(why, PermissionError):
        return "bị chặn quyền", "permission denied"
    if number in (errno.ENOSPC, 112):
        return "ổ đĩa hết chỗ", "the disk is full"
    if number in (errno.ENOEXEC, 193, 216):
        return "file không chạy được trên máy này", "the file does not run on this machine"
    if isinstance(why, FileNotFoundError):
        return "không thấy file", "the file is missing"
    return "lỗi lạ", "unknown error"


class NoBuild(Exception):
    """Cloudflare publishes nothing for this machine."""


def http_fetch(url, target, stopped):
    """Download to a path. False when the file does not exist there.
    httpx carries its own certificates; Python's store can be empty on macOS."""
    import httpx
    limits = httpx.Timeout(20, read=60)  # no overall limit: slow is fine while data comes
    with httpx.stream("GET", url, follow_redirects=True, timeout=limits) as answer:
        if answer.status_code == 404:
            return False
        answer.raise_for_status()
        with open(target, "wb") as out:
            for block in answer.iter_bytes(65536):
                if stopped():
                    raise OSError("stopped")
                out.write(block)
    return True


class Cloudflared:
    """Finding the program, or fetching the right build of it."""

    def __init__(self, tools, folder, fetch=http_fetch, which=shutil.which, machine=None):
        self.tools, self.folder, self._fetch, self._which = tools, Path(folder) / "bin", fetch, which
        self.path = self.folder / ("cloudflared.exe" if WINDOWS else "cloudflared")
        self.machine = (machine or platform.machine()).lower()
        self.broken = set()  # copies that would not start in this run

    def builds(self):
        """Release file names to try, best first."""
        chip = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64",
                "i386": "386", "i686": "386", "x86": "386"}.get(self.machine)
        if not chip and self.machine.startswith("arm"):
            chip = "arm"
        if self.tools.system == "win32":
            chips = {"arm64": ["arm64", "amd64"], "amd64": ["amd64"], "386": ["386"]}.get(chip, [])
            return [f"cloudflared-windows-{name}.exe" for name in chips]
        if self.tools.system == "darwin":
            return [f"cloudflared-darwin-{chip}.tgz"] if chip in ("amd64", "arm64") else []
        if self.tools.system.startswith("linux"):
            return [f"cloudflared-linux-{chip}"] if chip in ("amd64", "arm64", "arm") else []
        return []

    def find(self):
        if self.path.is_file() and str(self.path) not in self.broken:
            return str(self.path)
        spots = [self._which("cloudflared"), "/opt/homebrew/bin/cloudflared", "/usr/local/bin/cloudflared"]
        for base in ("ProgramFiles", "ProgramFiles(x86)"):
            spots.append(os.path.join(os.environ.get(base) or os.sep, "cloudflared", "cloudflared.exe"))
        return next((spot for spot in spots if spot and os.path.isfile(spot)
                     and spot not in self.broken), "")

    def sweep(self):
        """Remove what earlier failed or killed downloads left; a file in use is skipped."""
        for path in self.folder.glob("fetch-*"):
            try:
                path.unlink()
            except OSError:
                pass

    def install(self, stopped):
        """Download, prove it runs, then put it in place. Blocking."""
        builds = self.builds()
        if not builds:
            raise NoBuild
        self.folder.mkdir(parents=True, exist_ok=True)
        self.sweep()  # Windows may have refused to remove the last failed one at the time
        stem = self.folder / f"fetch-{os.getpid()}-{threading.get_ident()}"
        raw, ready = Path(f"{stem}.part"), Path(f"{stem}{self.path.suffix}")
        try:
            for build in builds:
                if self._fetch(RELEASES + build, str(raw), stopped):
                    break
            else:
                raise NoBuild
            if build.endswith(".tgz"):
                with tarfile.open(raw) as pack:
                    inner = next((item for item in pack if item.isfile()
                                  and os.path.basename(item.name) == "cloudflared"), None)
                    if inner is None:
                        raise OSError(errno.ENOEXEC, "no cloudflared inside the archive")
                    with pack.extractfile(inner) as source, open(ready, "wb") as out:
                        shutil.copyfileobj(source, out)
            else:
                os.replace(raw, ready)
            os.chmod(ready, 0o755)
            code, _ = self.tools.run([ready, "--version"], 60)  # virus scanners read it first
            if code != 0:
                raise OSError(errno.ENOEXEC, "the downloaded file does not run")
            if stopped():
                raise OSError("stopped")
            os.replace(ready, self.path)
            self.broken.discard(str(self.path))
        finally:
            for path in (raw, ready):
                try:
                    path.unlink()
                except OSError:
                    pass


class Tailscale:
    """The tailscale command line, and the last thing it said about itself."""

    def __init__(self, tools, which=shutil.which):
        self.tools, self._which = tools, which
        self._lock, self._job, self._known = threading.Lock(), None, False
        self.hung = False
        self.last = {"installed": False, "backend": "", "dns_name": "", "ip": ""}

    def find(self):
        spots = [self._which("tailscale")]
        if self.tools.system == "win32":
            spots.append(os.path.join(os.environ.get("ProgramFiles") or "C:\\Program Files",
                                      "Tailscale", "tailscale.exe"))
        elif self.tools.system == "darwin":
            spots += ["/Applications/Tailscale.app/Contents/MacOS/Tailscale",
                      "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale"]
        return next((spot for spot in spots if spot and os.path.isfile(spot)), "")

    def env(self):
        # Without this the macOS app believes it was asked to open its window.
        extra = {"TAILSCALE_BE_CLI": "1"} if self.tools.system == "darwin" else {}
        return {**os.environ, **extra}

    def _probe(self):
        seen, hung = {"installed": False, "backend": "", "dns_name": "", "ip": ""}, False
        exe = self.find()
        try:
            if exe:
                seen["installed"] = True
                code, text = self._ask(exe)
                hung = code is None
                me = text.get("Self") if isinstance(text.get("Self"), dict) else {}
                ips = [str(ip) for ip in me.get("TailscaleIPs") or []]
                seen.update(backend=str(text.get("BackendState") or ""),
                            dns_name=str(me.get("DNSName") or "").lower().rstrip("."),
                            ip=next((ip for ip in ips if ":" not in ip), ips[0] if ips else ""))
        except (OSError, TypeError):
            self.tools.log.warning("tailscale could not be started")
        with self._lock:
            self.hung, self._known = hung, True
            if not hung:
                self.last = seen
            else:
                self.last = {**self.last, "installed": True}

    def _ask(self, exe):
        # keep=None: a big network prints thousands of lines
        child = Child(self.tools, [exe, "status", "--json"], self.env(), keep=None)
        try:
            child._wait(ASK_LIMIT)
            code = child.proc.poll()
        finally:
            child.close()
        text = "\n".join(child.settle())
        try:
            found = re.search(r"^\{", text, re.M)
            data = json.JSONDecoder().raw_decode(text, found.start())[0] if found else {}
        except (ValueError, RecursionError):
            data = {}
        return code, data

    def begin(self):
        """Start asking in the background; one question at a time."""
        with self._lock:
            if self._job is None or not self._job.is_alive():
                self._job = threading.Thread(target=self._probe, name="tailscale-status", daemon=True)
                self._job.start()
            return self._job

    def look(self, patience):
        """What is known, waiting at most `patience` seconds for news.
        With no patience it asks only when nothing is known yet."""
        if patience > 0 or not self._known:
            self.begin().join(patience)
        with self._lock:
            return dict(self.last)
