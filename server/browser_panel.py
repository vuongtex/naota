"""The Browser page: a real Chromium running on Naota's own machine, streamed live to the dashboard.

Full spec: docs/dev/2026-12-trinh-duyet-tren-naota-spec.txt. The owner signs in to sites here
(codes, captchas and all) and saves the session to the Cookies vault, which is where the AI finds
it (`naota_login`). The rules that shape this module:

- The AI never sees or drives this browser; it has its own (Playwright MCP). Nothing here is an MCP
  Hub tool. The Cookies vault is the only link between the two (D1, D2, D3).
- All tabs share one private browser context (Target.createBrowserContext), so cookies live in
  memory and never in the profile on disk (D4). Sign-ins tied to the vault are written back to it
  before the browser stops.
- Naota speaks the DevTools protocol itself (cdp_client.py): through a pipe on Linux and macOS,
  so no port is open, and through 127.0.0.1 on Windows (D6).
- A web app that signs in with a token keeps it in localStorage, not in a cookie, so a saved
  sign-in carries both. localStorage can only be touched from a page of its own origin: _on_origin
  opens a hidden, empty page there that Naota answers itself, so the site is never contacted.
- One viewer at a time (D7). The browser starts with the first viewer and stops after
  NAOTA_BROWSER_IDLE_MIN minutes with nobody watching (D8); NAOTA_BROWSER_MAX_TABS caps the tabs.
- The picture is a JPEG screencast. Chromium sends a new frame only after the previous one is
  acknowledged, and that acknowledgement waits for the dashboard to report it drew the frame, so a
  slow connection gets fewer frames rather than a growing delay. On a far but fast connection a few
  frames travel at once (_Cast.window), or the round trip alone would hold it to a few per second.

HTTP and the WebSocket live in routes/browser.py; this module has no idea about either.
"""

from __future__ import annotations

import asyncio, base64, collections, contextlib, json, os, platform, re, secrets, shutil, signal, struct, subprocess, sys, time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus, urlparse

import browser_downloads, browser_extensions, browser_gate, cdp_client, lang_registry, localefmt, login_vault, winproc
from cdp_client import CdpError

_IDLE_MIN_DEFAULT = 10
_TABS_DEFAULT = 6
_DOWNLOAD_MB_DEFAULT = 200
DEFAULT_SEARCH = 'https://www.google.com/search?q=%s'
_MIN_FREE_MB = 300
DEVTOOLS_WAIT_S = 30
MAX_URL = 4000
_TEXT_MAX = 20000
_BACKSPACE_MAX = 200
_COPY_MAX = 100_000
_QUALITY_TOP = 60
_QUALITY_FLOOR = 40
PHONE_DESKTOP_WIDTH = 1280
_INPUT_KINDS = frozenset(('mouse', 'wheel', 'touch', 'key', 'text', 'backspace'))
# What a malformed input packet can raise; the drain loop drops the packet and carries on.
_BAD_INPUT = (CdpError, ValueError, TypeError, KeyError, OverflowError)
_EDIT_COMMANDS = frozenset(('selectAll', 'undo', 'redo', 'cut'))
_BUTTON_MASK = {'left': 1, 'right': 2, 'middle': 4, 'none': 0}
_DENIED = ('geolocation', 'notifications', 'camera', 'microphone', 'clipboard-read', 'midi')
_TAG = '[browser]'
_BLANK = 'about:blank'


class PanelError(Exception):
    """A refusal written for the owner, plus a code the dashboard can react to."""

    def __init__(self, code: str, message: str):
        self.code = code  # what the dashboard keys its reaction on
        super().__init__(message)


def _not_running() -> PanelError:
    return PanelError(
        'not_running', localefmt.chu('Trình duyệt chưa bật.', 'The browser is not running.')
    )


def _env_number(name: str, default: int, low: int, high: int) -> int:
    raw = str(os.getenv(name, '')).strip()
    try:
        number = int(raw or default)
    except ValueError:
        number = default
    return min(high, max(low, number))


def enabled() -> bool:
    switch = str(os.getenv('NAOTA_BROWSER', '1')).strip().lower()
    return switch not in {'0', 'off', 'false', 'no'}


def idle_minutes() -> int:
    return _env_number('NAOTA_BROWSER_IDLE_MIN', _IDLE_MIN_DEFAULT, 1, 24 * 60)


def max_tabs() -> int:
    return _env_number('NAOTA_BROWSER_MAX_TABS', _TABS_DEFAULT, 1, 30)


def max_download_bytes() -> int:
    megabytes = _env_number('NAOTA_BROWSER_MAX_DOWNLOAD_MB', _DOWNLOAD_MB_DEFAULT, 1, 10_000)
    return megabytes << 20


def search_template() -> str:
    """NAOTA_BROWSER_SEARCH when it is an http(s) address with a %s slot, else Google."""
    chosen = str(os.getenv('NAOTA_BROWSER_SEARCH', '') or '').strip()
    if '%s' in chosen and chosen.startswith(('https://', 'http://')):
        return chosen
    return DEFAULT_SEARCH


def _low_memory(free_mb) -> bool:
    return free_mb is not None and free_mb < _MIN_FREE_MB


# ---- helpers with no browser behind them (unit tested directly) ----

_SCHEME = re.compile(r'^([a-zA-Z][a-zA-Z0-9+.-]*):')
_HOSTLIKE = re.compile(
    r'^(localhost|\[[0-9a-fA-F:]+\]|[\w-]+(\.[\w-]+)+)(:\d{1,5})?([/?#].*)?$', re.UNICODE
)
_HOST_END = re.compile(r'[/?#]')
_DOTTED_NUMBERS = re.compile(r'[\d.]+')
# Schemes that are refused outright even without "//" ("javascript:alert(1)" is not a search).
_REFUSED_SCHEMES = frozenset(
    (
        'javascript',
        'data',
        'file',
        'chrome',
        'about',
        'view-source',
        'blob',
        'filesystem',
        'devtools',
        'chrome-extension',
        'vbscript',
    )
)


def normalize_address(text: str, template: str = DEFAULT_SEARCH) -> str:
    """The address the bar opens for what the owner typed; '' when it is refused.

    One word with a dot opens as a site (https:// in front, http:// for localhost and IP
    addresses); anything else is searched. Only http, https and about:blank ever open, so the bar
    cannot read the server's files (file://) or run script (javascript:, data:, chrome://)."""
    typed = str(text or '').strip()
    if not typed or len(typed) > MAX_URL:
        return ''
    if typed.lower() == _BLANK:
        return _BLANK
    scheme = _SCHEME.match(typed)
    if scheme and '://' in typed[: len(scheme.group(0)) + 2]:
        if scheme.group(1).lower() not in ('http', 'https'):
            return ''
        return typed if urlparse(typed).hostname else ''
    if ' ' not in typed and _HOSTLIKE.match(typed):
        host = _HOST_END.split(typed, 1)[0]
        if not host.startswith('['):
            host = host.rsplit(':', 1)[0]
        local = host == 'localhost' or host.startswith('[') or bool(_DOTTED_NUMBERS.fullmatch(host))
        return ('http://' if local else 'https://') + typed
    if scheme and scheme.group(1).lower() in _REFUSED_SCHEMES:
        return ''
    return template.replace('%s', quote_plus(typed))


def viewport_for(w, h, dpr, mode: str, phone: bool) -> dict:
    """The page size Chromium renders for a w x h (CSS pixels) viewer area.

    Desktop mode uses the area's own size at 1x; on a phone it renders a real 1280-wide desktop
    layout that the dashboard shrinks to fit. Phone mode renders a mobile page at min(dpr, 2): 1x on
    a 390px frame is too blurry to read, 2x costs about one desktop frame. Nothing sharper is
    offered, since this page is for signing in and light use and bandwidth matters more."""
    try:
        width, height, ratio = float(w), float(h), float(dpr)
    except (TypeError, ValueError):
        width, height, ratio = 1280.0, 800.0, 1.0
    # Upper bound first: a NaN then lands on the bound, not on the floor.
    width = int(max(200, min(3840, width)))
    height = int(max(200, min(2400, height)))
    ratio = max(1.0, min(4.0, ratio))
    if mode == 'mobile':
        # On a computer screen phone mode is a phone-wide page the dashboard centres.
        return {
            'width': width if phone else min(width, 412),
            'height': height,
            'deviceScaleFactor': min(ratio, 2.0),
            'mobile': True,
        }
    if not phone:
        return {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': False}
    scaled = PHONE_DESKTOP_WIDTH * height / width
    return {
        'width': PHONE_DESKTOP_WIDTH,
        'height': int(min(3000, max(400, scaled))),
        'deviceScaleFactor': 1,
        'mobile': False,
    }


_LOOPBACK_NAMES = ('127.*', 'localhost', '[::1]', '0.0.0.0', '[::]')
_METADATA_HOSTS = (
    '169.254.169.254',
    'metadata.google.internal',
    '[fd00:ec2::254]',
    '100.100.100.200',
)


def block_patterns(naota_port: int, extra_ports=()) -> list:
    """Fetch.enable patterns for the few places a page must never reach (spec 5.12): Naota itself
    and the cloud metadata services. Everything else stays reachable, the LAN and other local
    ports too."""
    urls = []
    for port in (int(p) for p in (naota_port, *extra_ports) if p):
        urls.extend(f'*://{name}:{port}/*' for name in _LOOPBACK_NAMES)
        if port not in (80, 443):
            # A domain that resolves to 127.0.0.1 would get past the names above. Naota's port is
            # rare enough on the web to block on any host.
            urls.append(f'*://*:{port}/*')
    urls.extend(f'*://{host}/*' for host in _METADATA_HOSTS)
    return [{'urlPattern': url, 'requestStage': 'Request'} for url in urls]


def frame_packet(header: dict, jpeg: bytes) -> bytes:
    """One screencast frame for the dashboard: the JSON header's length (4 bytes, big-endian), the
    header, then the JPEG bytes."""
    encoded = json.dumps(header, separators=(',', ':')).encode('utf-8')
    return b''.join((struct.pack('>I', len(encoded)), encoded, jpeg))


def _brand_list(chromium: str, chrome: str, other: str) -> list:
    return [
        {'brand': 'Chromium', 'version': chromium},
        {'brand': 'Google Chrome', 'version': chrome},
        {'brand': 'Not-A.Brand', 'version': other},
    ]


def user_agents(product_ua: str, version: str, os_name: str) -> dict:
    """Desktop and phone user agents built from the real one, minus "HeadlessChrome": several
    sign-in pages turn away a browser that admits it is headless."""
    full = re.sub(r'[^\d.]', '', version.split('/')[-1]) or '120.0.0.0'
    major = full.split('.')[0]
    engine = f'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major}.0.0.0'
    desktop = (product_ua or '').replace('HeadlessChrome', 'Chrome')
    if not desktop:
        desktop = f'Mozilla/5.0 (X11; Linux x86_64) {engine} Safari/537.36'
    phone = f'Mozilla/5.0 (Linux; Android 10; K) {engine} Mobile Safari/537.36'
    brands = _brand_list(major, major, '99')
    full_brands = _brand_list(full, full, '99.0.0.0')

    def hints(mobile: bool, platform_name: str) -> dict:
        return {
            'brands': brands,
            'fullVersionList': full_brands,
            'fullVersion': full,
            'platform': platform_name,
            'platformVersion': '',
            'architecture': '' if mobile else 'x86',
            'model': '',
            'mobile': mobile,
        }

    desktop_platform = {'windows': 'Windows', 'darwin': 'macOS'}.get(os_name, 'Linux')
    return {
        'desktop': (desktop, hints(False, desktop_platform)),
        'mobile': (phone, hints(True, 'Android')),
    }


def _windows() -> bool:
    """Whether the browser is started the Windows way (DevTools on a port, inside a Job object).
    A function so tests can pretend."""
    return os.name == 'nt'


def _rmtree_patiently(path: Path) -> None:
    """Delete a folder, retrying briefly on Windows. Blocking: call it in a thread from async code.

    Chrome's crash handler inherits the browser's stderr and lives on for a moment after it, holding
    stderr.txt open so the profile cannot go yet. Elsewhere one attempt is enough; whatever is left
    is swept later by cleanup_leftovers()."""
    tries_left = 30 if _windows() else 1
    while tries_left > 0:
        tries_left -= 1
        shutil.rmtree(path, ignore_errors=True)
        if not Path(path).exists():
            return
        time.sleep(0.1)


def accept_language(lang: str) -> str:
    """Accept-Language for the UI language: its locale, its bare code, then English, with falling q
    values. Built from the language registry, so a new language needs nothing here."""
    entry = lang_registry.get(lang)
    ordered = []
    for tag in (entry.number_locale, entry.code, 'en-US', 'en'):
        if tag and tag not in ordered:
            ordered.append(tag)
    weighted = [ordered[0]] if ordered else []
    weighted += [f'{tag};q={1 - rank / 10:.1f}' for rank, tag in enumerate(ordered) if rank]
    return ','.join(weighted)


def _proc_text(relative: str, lenient: bool = False) -> str | None:
    """The text of /proc/<relative>; None when it is missing, unreadable or (strict) not ASCII."""
    options = {'encoding': 'utf-8', 'errors': 'replace'} if lenient else {'encoding': 'ascii'}
    try:
        with open(f'/proc/{relative}', **options) as handle:
            return handle.read()
    except (OSError, ValueError):
        return None


def _labelled_number(text: str, label: str) -> int | None:
    """The number after `label` on the first line starting with it; None when no line does."""
    for row in text.splitlines():
        if row.startswith(label):
            return int(row.split()[1])
    return None


def mem_available_mb() -> int | None:
    """Free memory as the kernel estimates it (MemAvailable), in MB; None off Linux."""
    meminfo = _proc_text('meminfo')
    if meminfo is None:
        return None
    try:
        kilobytes = _labelled_number(meminfo, 'MemAvailable:')
    except (ValueError, IndexError):
        return None
    return None if kilobytes is None else kilobytes // 1024


def _process_group(pid_dir: str) -> int | None:
    """Process group id of one /proc entry; None when the stat line cannot be parsed."""
    stat = _proc_text(f'{pid_dir}/stat', lenient=True)
    if stat is None:
        return None
    # The command name is in parentheses and may hold spaces: count fields after the last ")".
    _head, bracket, rest = stat.rpartition(')')
    if not bracket:
        return None
    try:
        return int(rest.split()[2])
    except (ValueError, IndexError):
        return None


def _process_kb(pid_dir: str) -> int:
    """kB used by one process: Pss from smaps_rollup when readable, resident pages otherwise."""
    rollup = _proc_text(f'{pid_dir}/smaps_rollup')
    if rollup is not None:
        with contextlib.suppress(ValueError):
            pss = _labelled_number(rollup, 'Pss:')
            return 0 if pss is None else pss
    statm = _proc_text(f'{pid_dir}/statm')
    if statm is None:
        return 0
    try:
        return int(statm.split()[1]) * (os.sysconf('SC_PAGE_SIZE') // 1024)
    except (OSError, ValueError, IndexError):
        return 0


def tree_memory_mb(pid: int) -> int | None:
    """MB used by the browser and every helper in its process group (Linux only)."""
    if not pid or not os.path.isdir('/proc'):
        return None
    try:
        names = os.listdir('/proc')
    except OSError:
        return None
    members = [name for name in names if name.isdigit() and _process_group(name) == pid]
    return sum(_process_kb(name) for name in members) // 1024


def find_executable() -> tuple:
    """(path, kind) of the browser to run, kind being custom, downloaded or system; ('', 'missing')
    when there is none.

    Looked for in this order (spec 5.2): NAOTA_BROWSER_PATH; a build downloaded on the Tools page,
    the headless shell first (about half the memory of full Chromium); the system Chrome or Edge,
    run with --headless=new."""
    custom = str(os.getenv('NAOTA_BROWSER_PATH', '') or '').strip()
    if custom and os.path.isfile(custom) and os.access(custom, os.X_OK):
        return custom, 'custom'
    import optional_tools

    downloaded = sorted(
        optional_tools._cac_ban_da_tai(),
        key=lambda folder: not folder.name.startswith('chromium_headless_shell'),
    )
    for folder in downloaded:
        binary = optional_tools._binary_trong(folder)
        if binary:
            return binary, 'downloaded'
    installed = optional_tools._chrome_he_thong()
    if installed:
        return installed, 'system'
    return '', 'missing'


def missing_reason() -> str:
    """Why no browser is available, worded for the page: this Docker image lacks the libraries, or
    nothing has been downloaded yet."""
    import optional_tools

    if str(os.getenv(optional_tools.ENV_DEPS, '')).strip() != '0':
        return localefmt.chu(
            'Máy này chưa có trình duyệt. Tải bản Chromium ở trang Công cụ.',
            'This machine has no browser yet. Download Chromium on the Tools page.',
        )
    return localefmt.chu(
        'Bản Docker này được build không kèm thư viện cho Chromium (WITH_BROWSER_DEPS=0), nên '
        'trình duyệt không chạy được ở đây.',
        "This Docker image was built without Chromium's libraries (WITH_BROWSER_DEPS=0), so the "
        'browser cannot run here.',
    )


def _is_headless_shell(path: str) -> bool:
    """Whether the binary is Chromium's headless shell (it needs no --headless flag)."""
    if 'headless' in Path(path).name.lower():
        return True
    return 'headless_shell' in path.replace('\\', '/').lower()


# ---- state ----


@dataclass
class Tab:
    id: str
    url: str = _BLANK
    title: str = ''
    session: str = ''
    loading: bool = False
    crashed: bool = False
    sleeping: bool = False
    can_back: bool = False  # the two history arrows of the toolbar
    can_forward: bool = False
    mode: str = ''  # user-agent mode last applied: "desktop" or "mobile"
    metrics: tuple = ()
    casting: bool = False
    # Opened by Naota (New tab, the first tab, a woken tab) rather than by a page's window.open.
    own: bool = False
    # A page of a Chrome extension; it sits outside the private context and is never reopened.
    extension: bool = False

    def public(self) -> dict:
        # The dashboard shows its start page only on a blank tab Naota opened. A page may open a
        # blank window and write into it (a receipt, a print preview), and that one must stay seen.
        names = ('id', 'title', 'url', 'loading', 'crashed', 'sleeping', 'own')
        return {name: getattr(self, name) for name in names}


_VIEWER_BACKLOG = 300  # queued packets past which a viewer counts as dead
_INPUT_BACKLOG = 500  # input packets a viewer may have waiting


@dataclass(eq=False)
class Viewer:
    """One dashboard connection. The route forwards `outbox` to the WebSocket; None ends it."""

    brain_root: str = ''
    id: str = field(init=False, default_factory=lambda: secrets.token_hex(4))
    outbox: asyncio.Queue = field(init=False, default_factory=asyncio.Queue)
    inputs: asyncio.Queue = field(init=False, default_factory=asyncio.Queue)
    paused: bool = field(init=False, default=False)
    gone: bool = field(init=False, default=False)
    input_task: asyncio.Task | None = field(init=False, default=None)

    def close(self) -> None:
        """End the viewer once: the None packet tells the route to close the socket."""
        if self.gone:
            return
        self.gone = True
        self.outbox.put_nowait(None)

    def send(self, obj) -> None:
        """Queue one packet. A backlog past the cap means nobody drains the socket any more, so
        the viewer is closed rather than left to grow without end."""
        if self.gone:
            return
        if self.outbox.qsize() <= _VIEWER_BACKLOG:
            self.outbox.put_nowait(obj)
            return
        self.close()


@dataclass
class PanelDeps:
    state_dir: Callable[[], Path]
    naota_port: Callable[[], int]
    vault: Callable[[], object | None] = lambda: login_vault.current()
    ui_lang: Callable[[], str] = lambda: localefmt.ngon_ngu_giao_dien()


_WINDOW_TOP = 4  # frames that may travel at once
_WINDOW_LOOK_S = 0.8  # how long one window size is watched before judging it
_WINDOW_REST_S = 10.0  # after a size that brought nothing, how long before trying it again
_WINDOW_NEAR_S = 0.025  # round trips this short gain nothing from a second frame
_WINDOW_LATE_S = 0.45  # round trips this long mean frames already queue on the line


@dataclass
class _Flight:
    """One frame on its way to the dashboard, not reported drawn yet."""

    session: str
    frame_sid: object
    sent_at: float
    acked: bool  # Chromium already knows it may go on
    alone: bool  # nothing else was on the line when it left


@dataclass
class _Cast:
    """Screencast flow control and the adaptive JPEG quality."""

    seq: int = 0
    flights: dict = field(default_factory=dict)  # seq -> _Flight, oldest first
    window: int = 1
    trying: float = 0.0  # frames/s before the newest step up, 0 when no step is on trial
    rest_until: float = 0.0
    look: tuple = (0.0, 0, 0)  # since when, frames drawn, how many of them left another waiting
    # (header, jpeg, cdp session, frame session id): the newest frame, waiting for its turn
    held: tuple | None = None
    quality: int = _QUALITY_TOP
    latency: float = 0.0
    # The same, only of frames that travelled alone. The picture quality goes by this one: frames
    # queueing behind each other must not blur the picture.
    latency_alone: float = 0.0
    changed_at: float = 0.0

    def fit_window(self, moment: float, waiting: bool) -> None:
        """Count one drawn frame, and now and then try letting one more travel at once. The step
        stays only if more frames per second arrive; on a full line they would merely queue."""
        since, drawn, waits = self.look
        if not since:
            self.look = (moment, 0, 0)
            return
        drawn, waits = drawn + 1, waits + waiting
        self.look = (since, drawn, waits)
        spent = moment - since
        if spent < _WINDOW_LOOK_S:
            return
        self.look = (moment, 0, 0)
        before, self.trying = self.trying, 0.0
        if drawn < 3 or waits < 0.6 * drawn or spent > 3 * _WINDOW_LOOK_S:
            return  # the page moved too little to tell
        rate = drawn / spent
        late = self.latency > _WINDOW_LATE_S
        if self.window > 1 and (late or rate < 1.12 * before):
            self.window -= 1
            self.rest_until = moment + _WINDOW_REST_S
        elif self.window < _WINDOW_TOP and self.latency > _WINDOW_NEAR_S and not late:
            if moment > self.rest_until:
                self.window += 1
                self.trying = rate


@dataclass
class _Run:
    """What exists only while a browser process is running."""

    proc: subprocess.Popen
    conn: cdp_client.CdpConnection
    context: str
    profile: Path  # user data folder the browser was started with
    download_dir: Path
    kind: str
    agents: dict  # 'desktop' / 'mobile' -> (user agent, client hints)
    started_at: float = field(default_factory=time.time)
    extra_ports: tuple = ()
    # Windows: the Job object that takes the browser down with Naota (winproc.job_kill_on_close)
    job: object = None
    binary: str = ''  # the executable that was started
    gate: browser_gate.Gate | None = None  # with extensions: the only way to the network


_AUTO_ATTACH = {'autoAttach': True, 'waitForDebuggerOnStart': True, 'flatten': True}
_RUN_WAITING = 'Runtime.runIfWaitingForDebugger'
_FRAME_ACK = 'Page.screencastFrameAck'
_CLOSE_TARGET = 'Target.closeTarget'


class BrowserPanel:
    # CDP events not tied to one page session: method -> handler(params, session)
    _TARGET_EVENTS = {
        'Target.attachedToTarget': '_on_attached',
        'Target.detachedFromTarget': '_on_detached',
        'Target.targetInfoChanged': '_on_info_changed',
        'Target.targetDestroyed': '_on_destroyed',
        'Target.targetCrashed': '_on_target_crashed',
    }
    # Events of a tab's page session: method -> handler(tab, params)
    _PAGE_EVENTS = {
        'Page.screencastFrame': '_on_frame',
        'Page.frameStartedLoading': '_on_load_started',
        'Page.frameStoppedLoading': '_on_load_stopped',
        'Page.navigatedWithinDocument': '_on_same_document',
        'Page.frameNavigated': '_on_navigated',
        'Page.javascriptDialogOpening': '_on_dialog',
        'Page.javascriptDialogClosed': '_on_dialog_closed',
        'Inspector.targetCrashed': '_on_renderer_crashed',
    }
    # Dashboard packets that work with or without a browser: kind -> handler(viewer, msg)
    _ANY_TIME = {
        'ack': '_do_ack',
        'pause': '_do_pause',
        'resume': '_do_resume',
        'resize': '_do_resize',
        'start': '_do_start',
    }
    # Packets that need the browser: kind -> handler(viewer, msg, active tab or None)
    _WHILE_RUNNING = {
        'navigate': '_do_navigate',
        'back': '_do_history',
        'forward': '_do_history',
        'reload': '_do_reload',
        'stop': '_do_stop_loading',
        'tab_new': '_do_tab_new',
        'tab_close': '_do_tab_close',
        'tab_switch': '_do_tab_switch',
        'dialog_answer': '_do_dialog_answer',
        'copy_request': '_do_copy',
        'open': '_do_open',
    }
    # Input packets: kind -> handler(conn, session, tab, msg, modifiers)
    _INPUTS = {
        'mouse': '_in_mouse',
        'wheel': '_in_wheel',
        'touch': '_in_touch',
        'key': '_in_key',
        'text': '_in_text',
        'backspace': '_in_backspace',
    }

    def __init__(self, deps: PanelDeps):
        self.deps = deps
        self._start_lock = asyncio.Lock()
        self._run: _Run | None = None  # the live browser, None while it is stopped
        self._shutting_down = False
        self._tabs: dict = {}  # tab id -> Tab, in strip order
        self._page_sessions: dict = {}  # page session id -> tab id
        self._worker_sessions: set = set()
        self._active = ''
        self._viewer: Viewer | None = None
        self._recent_brain = ''
        self._parked: list = []  # [(url, title)] that survive an idle stop
        self._parked_focus = 0
        self._ua_mode = 'desktop'
        self._screen = {'w': 1280, 'h': 800, 'dpr': 1, 'phone': False}
        self._color_scheme = 'dark'
        self._cast = _Cast()
        self._unwatched_since: float | None = time.time()
        self._idle_watchdog: asyncio.Task | None = None
        self._open_dialogs: dict = {}  # dialog id -> (tab id, session, payload)
        self._transfers: dict = {}  # guid -> {name, brain_root, cancelled?}
        # site -> {"id", "name"} of the vault sign-in it is linked to
        self._site_login: dict = {}
        # site -> "in" | "out": what this run's page loads showed
        self._site_state: dict = {}
        # site -> login id being signed in again (the Cookies page button)
        self._resign_ins: dict = {}
        self._visited_origins: set = set()  # origins this run's tabs opened
        self._hidden_target: asyncio.Future | None = None  # id of the hidden page being created
        self._hidden_session: asyncio.Future | None = None  # its session, once attached
        self._hidden_lock = asyncio.Lock()
        self._parked_counter = 0
        self._waking_now = 0  # sleeping tabs being loaded; their slot is already counted
        self._opening_now = 0  # Naota's own Target.createTarget calls not answered yet
        self._extensions: list = []  # rows of browser_extensions this run was started with
        self._extension_ids: dict = {}  # extension row id -> Chromium's id, once it is loaded
        self._opening_extension = 0  # extension pages being opened (open_extension)
        self._gate: browser_gate.Gate | None = None  # of the browser being started
        self._asked: set = set()  # with extensions: ids of the targets Naota itself opened
        # With extensions: sites whose saved sign-in stays in the vault until the owner opens them.
        self._waiting_sites: set = set()
        self._parked_out: set = set()  # sites of parked tabs that were not signed in by then
        self._nav_tasks: set[asyncio.Task] = set()  # Page.navigate calls still running (_page_navigate)

    # ---- status ----

    @property
    def running(self) -> bool:
        """A browser process is up (its _Run record exists)."""
        return self._run is not None

    def status(self) -> dict:
        on = enabled()
        kind = find_executable()[1] if on else 'missing'
        report = {
            'enabled': on,
            'executable_kind': kind,
            'running': self.running,
            'tabs': len(self._tabs),
            'max_tabs': max_tabs(),
            'idle_min': idle_minutes(),
            'viewer': self._viewer is not None,
            'mem_mb': tree_memory_mb(self._run.proc.pid) if self._run else None,
            'reason': '',
        }
        if not on:
            report['reason'] = localefmt.chu(
                'Trình duyệt đang tắt trên máy này (biến môi trường NAOTA_BROWSER=0).',
                'The browser is turned off on this machine (environment variable NAOTA_BROWSER=0).',
            )
        elif kind == 'missing':
            report['reason'] = missing_reason()
        return report

    def tab_count(self) -> int:
        """Tabs in the strip, sleeping ones included."""
        return len(self._tabs)

    # ---- viewers ----

    async def connect(self, viewer: Viewer) -> None:
        """A dashboard opened the page: start the browser when needed and take over from an earlier
        viewer."""
        earlier = self._viewer
        if earlier is not None and earlier is not viewer:
            earlier.send({'type': 'taken_over'})
            earlier.close()
            self._cancel_input_reader(earlier)
        self._viewer, self._unwatched_since = viewer, None
        self._recent_brain = viewer.brain_root or self._recent_brain
        viewer.input_task = asyncio.create_task(self._drain_inputs(viewer))
        await self.ensure_started()
        if viewer is self._viewer:  # a newer viewer may have taken over during the start
            self._welcome(viewer)

    async def disconnect(self, viewer: Viewer) -> None:
        self._cancel_input_reader(viewer)
        if viewer is not self._viewer:
            return  # an older viewer that was already replaced
        self._viewer, self._unwatched_since = None, time.time()
        shown = self._tabs.get(self._active)
        if shown is not None and shown.casting and self._run:
            await self._end_stream(shown)

    def _cancel_input_reader(self, viewer: Viewer) -> None:
        reader, viewer.input_task = viewer.input_task, None
        if reader is not None:
            reader.cancel()

    def _emit(self, obj) -> None:
        watcher = self._viewer
        if watcher is not None:
            watcher.send(obj)

    def _welcome(self, viewer: Viewer) -> None:
        """Hello for a (re)started viewer, then the idle watchdog."""
        self._emit_hello(viewer)
        self._arm_idle_watchdog()

    def _emit_hello(self, viewer: Viewer) -> None:
        browser = self._run
        hello = {
            'type': 'hello',
            'tabs': [tab.public() for tab in self._tabs.values()],
            'active': self._active,
            'mode': self._ua_mode,
            'executable_kind': browser.kind if browser else '',
            'mem_mb': tree_memory_mb(browser.proc.pid) if browser else None,
            'max_tabs': max_tabs(),
            'idle_min': idle_minutes(),
        }
        viewer.send(hello)
        shown = self._tabs.get(self._active)
        if shown:
            viewer.send(self._nav_packet(shown))
            viewer.send(self._login_packet(shown))
        # Dialogs still waiting for an answer are shown again to the new viewer.
        for pending_dialog in self._open_dialogs.values():
            viewer.send(pending_dialog[2])

    # ---- starting and stopping the browser ----

    def _preflight(self) -> tuple:
        """(path, kind) of the browser to start, or a PanelError saying why it cannot start."""
        if not enabled():
            raise PanelError('disabled', self.status()['reason'])
        free = mem_available_mb()
        if _low_memory(free):
            raise PanelError(
                'low_memory',
                localefmt.chu(
                    f'Máy chỉ còn khoảng {free} MB RAM trống, chưa đủ để bật trình duyệt (cần '
                    f'{_MIN_FREE_MB} MB). Tắt bớt việc đang chạy rồi mở lại trang.',
                    f'Only about {free} MB of RAM is free, not enough to start the browser (it '
                    f'needs {_MIN_FREE_MB} MB). Stop something that is running, then open the '
                    'page again.',
                ),
            )
        # Extensions need the full Chromium; without any, the light build runs as always.
        self._extensions = browser_extensions.active(self.deps.state_dir())
        if self._extensions:
            return browser_extensions.full_browser(), 'extensions'
        found = find_executable()
        if not found[0]:
            raise PanelError('missing', missing_reason())
        return found

    async def ensure_started(self) -> None:
        async with self._start_lock:
            if self.running:
                return
            binary, kind = self._preflight()
            try:
                browser = await self._launch(binary, kind)
            except (PanelError, OSError) as problem:
                if not self._extensions:
                    raise
                print(f'{_TAG} start with extensions failed: {problem}', file=sys.stderr)
                browser, kind = await self._launch_without_extensions(problem)
            self._run = browser
            print(f'{_TAG} started ({kind}, pid {browser.proc.pid})', file=sys.stderr)
            asyncio.create_task(self._watch_exit(browser))
            try:
                await self._preload_logins()
            except Exception as exc:  # noqa: BLE001 - browsing works without preloaded sign-ins
                print(f'{_TAG} preload failed: {type(exc).__name__}: {exc}', file=sys.stderr)
            await self._reopen_parked()

    async def _launch_without_extensions(self, problem: Exception) -> tuple:
        """The full Chromium would not start, on Linux mostly for want of system libraries: open the
        usual browser, so the page does not stay shut because of an extension."""
        self._extensions = []
        binary, kind = find_executable()
        if not binary:
            raise problem
        browser = await self._launch(binary, kind)
        self._emit(
            {
                'type': 'notice',
                'code': 'no_extensions',
                'message': localefmt.chu(
                    'Máy này không chạy được Chromium bản đầy đủ, nên trình duyệt mở mà không có '
                    'tiện ích.',
                    'This machine cannot run the full Chromium, so the browser opened without '
                    'extensions.',
                ),
            }
        )
        return browser, kind

    async def _launch(self, path: str, kind: str) -> _Run:
        self._gate = None
        if self._extensions:
            self._gate = browser_gate.Gate(self.deps.naota_port())
            await self._gate.start()
        gate = self._gate
        try:
            proc, profile, downloads, pipe_ends, job = await asyncio.to_thread(self._spawn, path)
        except BaseException:
            if gate:
                await gate.close()
            raise

        async def abandon(cause):
            if gate:
                await gate.close()
            return await self._failed_start(cause, proc, profile, downloads, job)

        try:
            if pipe_ends is None:
                ws_url, port = await self._wait_devtools(profile, proc)
                link, extra_ports = cdp_client.WebSocketTransport(ws_url), (port,)
            else:
                link, extra_ports = cdp_client.PipeTransport(*pipe_ends), ()
        except Exception as exc:
            raise await abandon(exc) from exc
        channel = cdp_client.CdpConnection(link, self._on_event)
        try:
            await channel.start()
            version = await channel.call('Browser.getVersion', timeout=15)
            if self._extensions:
                # Chromium does not let an extension message, script or filter the pages of a private
                # context, so nearly all of them would sit there doing nothing. The profile folder
                # is new at every start and deleted at every stop.
                known = await channel.call('Target.getBrowserContexts')
                context = known['defaultBrowserContextId']
            else:
                created = await channel.call(
                    'Target.createBrowserContext', {'disposeOnDetach': True}
                )
                context = created['browserContextId']
        except Exception as exc:
            await channel.close()
            raise await abandon(exc) from exc
        agents = user_agents(
            version.get('userAgent', ''), version.get('product', ''), platform.system().lower()
        )
        browser = self._run = _Run(
            proc=proc,
            conn=channel,
            context=context,
            profile=profile,
            download_dir=downloads,
            kind=kind,
            binary=path,
            agents=agents,
            extra_ports=extra_ports,
            job=job,
            gate=gate,
        )
        quiet = channel.call_quiet
        await quiet('Target.setDiscoverTargets', {'discover': True})
        await quiet('Target.setAutoAttach', dict(_AUTO_ATTACH))
        await quiet(
            'Browser.setDownloadBehavior',
            {
                'behavior': 'allowAndName',
                'browserContextId': context,
                'downloadPath': str(downloads),
                'eventsEnabled': True,
            },
        )
        for permission in _DENIED:
            await quiet(
                'Browser.setPermission',
                {
                    'permission': {'name': permission},
                    'setting': 'denied',
                    'browserContextId': context,
                },
            )
        await self._load_extensions(channel)
        # The page the browser opened on start sits outside our private context: close it. With
        # extensions it shares the context, together with any welcome page they opened.
        listing = await quiet('Target.getTargets') or {}
        for target in listing.get('targetInfos', []):
            outside = target.get('browserContextId') != context
            if target.get('type') == 'page' and (outside or self._extensions):
                await quiet(_CLOSE_TARGET, {'targetId': target['targetId']})
        return browser

    def _browser_flags(self, path: str, profile: Path) -> list:
        language = accept_language(self.deps.ui_lang()).split(',')[0]
        flags = [
            f'--user-data-dir={profile}',
            '--no-first-run',
            '--no-default-browser-check',
            '--disable-dev-shm-usage',
            '--disable-background-networking',
            '--disable-component-update',
            '--disable-sync',
            '--mute-audio',
            '--password-store=basic',
            '--use-mock-keychain',
            '--disable-blink-features=AutomationControlled',
            f'--lang={language}',
            '--window-size=1280,800',
        ]
        if not _is_headless_shell(path):
            flags.insert(0, '--headless=new')
        if sys.platform.startswith('linux'):
            flags.append('--no-sandbox')
        if self._extensions:
            # An extension calls the network from places of its own, so on top of the block list of
            # each page the whole browser only reaches the public Internet (browser_gate.py).
            flags.append('--enable-unsafe-extension-debugging')
            flags.append(f'--proxy-server=socks5://127.0.0.1:{self._gate.port if self._gate else 0}')
            flags.append('--proxy-bypass-list=<-loopback>')
            flags.append('--force-webrtc-ip-handling-policy=disable_non_proxied_udp')
        return flags

    def _spawn(self, path: str) -> tuple:
        """Start the browser process (blocking; run it in a thread). Returns (proc, profile,
        downloads, fds, job). fds is our end of the DevTools pipe, None on Windows where DevTools
        listens on a port; job is the Windows Job object holding the browser (None elsewhere, or
        when Windows refused one)."""
        home = Path(self.deps.state_dir()) / 'browser-panel'
        home.mkdir(parents=True, exist_ok=True)
        suffix = secrets.token_hex(6)
        profile = home / f'profile-{suffix}'
        downloads = home / f'downloads-{suffix}'
        for folder in (profile, downloads):
            folder.mkdir(mode=0o700)
        browser_extensions.restore_settings(self.deps.state_dir(), self._extensions, profile)
        flags = self._browser_flags(path, profile)
        pipe_ends = job = None
        try:
            with open(profile / 'stderr.txt', 'wb') as log:
                if not _windows():
                    proc, pipe_ends = self._start_with_pipe(path, flags, log)
                else:
                    proc, job = self._start_on_windows(path, flags, log)
        except BaseException:
            for folder in (profile, downloads):
                shutil.rmtree(folder, ignore_errors=True)
            raise
        return proc, profile, downloads, pipe_ends, job

    async def _load_extensions(self, channel) -> None:
        self._extension_ids = {}
        if not self._extensions:
            return
        for row in self._extensions:
            try:
                loaded = await channel.call('Extensions.loadUnpacked', {'path': row['path']})
                self._extension_ids[row['id']] = loaded['id']
            except Exception as exc:  # noqa: BLE001 - one bad extension must not stop the browser
                print(f'{_TAG} extension {row["id"]} not loaded: {exc}', file=sys.stderr)

    def extension_state(self) -> dict:
        """For the extensions panel: which ones run now, and whether a restart would change that."""
        started_with = {row['id'] for row in self._extensions} if self.running else set()
        wanted = {row['id'] for row in browser_extensions.active(self.deps.state_dir())}
        loaded = [row_id for row_id in self._extension_ids if self.running]
        return {'loaded': loaded, 'restart': self.running and started_with != wanted}

    async def open_extension(self, row_id: str) -> None:
        """Open an extension's own page (its small window or settings) in a tab."""
        row = next((row for row in self._extensions if row['id'] == row_id), {})
        chromium_id = self._extension_ids.get(row_id)
        if not self.running or not chromium_id or not row.get('page'):
            raise PanelError(
                'not_running',
                localefmt.chu(
                    'Tiện ích này chưa chạy, bạn mở lại trình duyệt rồi thử lại.',
                    'This extension is not running. Reopen the browser and try again.',
                ),
            )
        if len(self._tabs) >= max_tabs():
            raise PanelError('tab_limit', self._too_many_tabs_text())
        self._opening_extension += 1
        try:
            created = await self._run.conn.call(
                'Target.createTarget', {'url': f'chrome-extension://{chromium_id}/{row["page"]}'}
            )
            self._asked.add(created['targetId'])
        finally:
            self._opening_extension -= 1
        tab = self._tabs.setdefault(created['targetId'], Tab(id=created['targetId']))
        tab.extension = True
        await self._show_tab(tab.id)
        self._emit_tabs()

    async def _leave_extension_page(self, tab: Tab) -> None:
        """A link on an extension's page: open it as a normal tab. The extension may have followed
        it by itself, so no saved sign-in is brought out for it."""
        url = tab.url
        await self._request_close(tab.id)
        await self._open_tab(url, sign_in=False)

    @staticmethod
    def _start_on_windows(path: str, flags: list, log) -> tuple:
        """(proc, job): DevTools on a free port, the browser held in a Job object."""
        proc = subprocess.Popen(
            [path, *flags, '--remote-debugging-port=0', _BLANK],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=log,
            creationflags=winproc.no_window() | winproc.CREATE_NEW_PROCESS_GROUP,
        )
        # Elsewhere the browser exits when its DevTools pipe closes, so it dies with a crashed
        # Naota. On Windows DevTools is a port that outlives Naota, and the browser would carry on
        # with every preloaded sign-in. The job ends it as soon as Naota's handle closes; its
        # helpers stay outside the job and exit once the browser is gone
        # (winproc.job_kill_on_close).
        holder = winproc.job_kill_on_close(proc)
        if holder is None:
            print(
                f'{_TAG} no Windows job object: the browser may outlive a crash of Naota',
                file=sys.stderr,
            )
        return proc, holder

    @staticmethod
    def _start_with_pipe(path: str, flags: list, log) -> tuple:
        """(proc, our pipe ends): DevTools over a pipe, so no port is open. Our ends are closed
        again when the start fails; the child's ends are always closed here."""
        argv, child_r, child_w, ours_r, ours_w = cdp_client.pipe_launch_args(
            path, [*flags, '--remote-debugging-pipe', _BLANK]
        )
        try:
            try:
                proc = subprocess.Popen(
                    argv,
                    pass_fds=(child_r, child_w),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=log,
                    start_new_session=True,
                    **winproc.kwargs_no_window(),
                )
            finally:
                for child_end in (child_r, child_w):
                    os.close(child_end)
        except BaseException:
            for end in (ours_r, ours_w):
                with contextlib.suppress(OSError):
                    os.close(end)
            raise
        return proc, (ours_r, ours_w)

    async def _failed_start(
        self, e: Exception, proc: subprocess.Popen, profile: Path, downloads: Path, job: object
    ) -> PanelError:
        """Clean up after a failed start and word it for the owner, ending with the browser's
        stderr."""
        stderr_end = await asyncio.to_thread(self._discard, proc, profile, downloads, job)
        cause = f'{type(e).__name__}: {e}'
        message = localefmt.chu(
            f'Không bật được trình duyệt ({cause}). {stderr_end}',
            f'The browser did not start ({cause}). {stderr_end}',
        )
        return PanelError('start_failed', message.strip())

    def _discard(
        self, proc: subprocess.Popen, profile: Path, downloads: Path, job: object = None
    ) -> str:
        """After a failed start: kill the browser, delete its folders and return the end of its
        stderr for the error message. Blocking; run it in a thread."""
        try:
            log_text = (profile / 'stderr.txt').read_text('utf-8', 'replace')
        except OSError:
            log_text = ''
        self._kill(proc)
        winproc.close_job(job)
        for folder in (profile, downloads):
            _rmtree_patiently(folder)
        return log_text[-400:].strip()

    async def _wait_devtools(self, profile: Path, proc: subprocess.Popen) -> tuple:
        """Windows: wait for the browser to write its DevTools port and path to DevToolsActivePort.

        A first start on a fresh profile with an antivirus scanning each new file can take more
        than ten seconds (seen on a CI runner), so the wait runs on the clock, not a count of
        tries."""
        port_file = profile / 'DevToolsActivePort'
        give_up_at = time.monotonic() + DEVTOOLS_WAIT_S
        while time.monotonic() < give_up_at:
            exit_code = proc.poll()
            if exit_code is not None:
                raise CdpError(
                    localefmt.chu(
                        f'trình duyệt tự tắt khi đang bật, mã {exit_code}',
                        f'the browser exited while starting, code {exit_code}',
                    )
                )
            with contextlib.suppress(OSError, ValueError):
                # First line: the port; second line: the browser endpoint's path.
                port_line, path_line, *_rest = (
                    await asyncio.to_thread(port_file.read_text, 'ascii')
                ).split()
                port = int(port_line)
                return f'ws://127.0.0.1:{port}{path_line}', port
            await asyncio.sleep(0.1)
        raise CdpError(
            localefmt.chu(
                f'sau {DEVTOOLS_WAIT_S} giây trình duyệt vẫn chưa mở cổng DevTools, có thể trình '
                'diệt virus đang giữ nó',
                f'no DevTools port after {DEVTOOLS_WAIT_S} s, an antivirus may be holding the '
                'browser',
            )
        )

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        """Kill the browser with every helper it started. On POSIX the whole process group goes,
        even after the main process exited, since its zygote and renderers can outlive it
        briefly."""
        if os.name == 'nt':
            if proc.poll() is None:  # taskkill on an exited pid could hit a reused one
                try:
                    subprocess.run(
                        ['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                        capture_output=True,
                        timeout=10,
                        **winproc.kwargs_no_window(),
                    )
                except (OSError, subprocess.SubprocessError):
                    with contextlib.suppress(OSError):
                        proc.kill()
            return
        with contextlib.suppress(OSError, ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)

    async def _watch_exit(self, browser: _Run) -> None:
        """Waits for the DevTools link to drop. When that happens outside stop(), the browser
        crashed: its tabs are kept as sleepers and the viewer is told."""
        await browser.conn.closed.wait()
        if self._shutting_down or browser is not self._run:
            return
        print(f'{_TAG} the browser exited unexpectedly', file=sys.stderr)
        self._park_tabs()
        await self._teardown(browser)
        self._emit({'type': 'closed', 'reason': 'crashed'})

    def _park_tabs(self) -> None:
        worth_keeping = [tab for tab in self._tabs.values() if tab.url and tab.url != _BLANK and not tab.extension]
        self._parked = [(tab.url, tab.title) for tab in worth_keeping][: max_tabs()]
        self._parked_out = self._waiting_sites & {self._site_of_tab(tab) for tab in worth_keeping}
        ids = [tab.id for tab in worth_keeping]
        self._parked_focus = ids.index(self._active) if self._active in ids else 0

    async def stop(self, reason: str = 'manual', save_back: bool = True) -> None:
        async with self._start_lock:
            browser = self._run
            if browser is None:
                return
            self._shutting_down = True
            try:
                if save_back:
                    await self._save_back_logged()
                self._park_tabs()
                await self._close_browser(browser)
                await self._teardown(browser)
            finally:
                self._shutting_down = False
            print(f'{_TAG} stopped ({reason})', file=sys.stderr)
            self._emit({'type': 'closed', 'reason': reason})

    async def _save_back_logged(self) -> None:
        """_save_back for a stop: a failure is logged, never allowed to keep the browser up."""
        try:
            await self._save_back()
        except Exception as exc:  # noqa: BLE001
            print(f'{_TAG} save back failed: {type(exc).__name__}: {exc}', file=sys.stderr)

    async def _close_browser(self, browser: _Run) -> None:
        """A polite Browser.close first; three seconds later a browser still running is killed."""
        await browser.conn.call_quiet('Browser.close', timeout=3)
        exited = asyncio.to_thread(browser.proc.wait)
        try:
            await asyncio.wait_for(exited, 3)
        except asyncio.TimeoutError:
            self._kill(browser.proc)

    async def _teardown(self, browser: _Run) -> None:
        """Drop the link, end the process tree, delete the run's folders and forget its tabs."""
        await browser.conn.close()
        self._kill(browser.proc)
        with contextlib.suppress(subprocess.TimeoutExpired):
            await asyncio.to_thread(browser.proc.wait, 5)
        # A crash noticed by _watch_exit and a stop can both tear one run down. The handle leaves
        # the run before it is closed, so the second pass cannot close a number Windows reused.
        handle, browser.job = browser.job, None
        winproc.close_job(handle)
        if browser.gate:
            await browser.gate.close()
        if self._extension_ids:
            await asyncio.to_thread(
                browser_extensions.keep_settings,
                self.deps.state_dir(),
                self._extensions,
                browser.profile,
            )
            self._extension_ids = {}
        for folder in (browser.profile, browser.download_dir):
            await asyncio.to_thread(_rmtree_patiently, folder)
        if browser is self._run:
            self._run = None
        for registry in (
            self._tabs,
            self._page_sessions,
            self._worker_sessions,
            self._open_dialogs,
            self._transfers,
            self._site_login,
            self._site_state,
            self._resign_ins,
            self._visited_origins,
            self._asked,
            self._waiting_sites,
        ):
            registry.clear()
        self._active = ''
        self._cast = _Cast()

    def cleanup_leftovers(self) -> None:
        """On server start: delete profiles left by a browser that died with an earlier server
        (spec 5.3)."""
        home = Path(self.deps.state_dir()) / 'browser-panel'
        with contextlib.suppress(OSError):
            for entry in home.iterdir():
                if entry.is_dir() and entry.name.startswith(('profile-', 'downloads-')):
                    shutil.rmtree(entry, ignore_errors=True)

    def _arm_idle_watchdog(self) -> None:
        watchdog = self._idle_watchdog
        if watchdog is None or watchdog.done():
            self._idle_watchdog = asyncio.create_task(self._idle_watch())

    async def _idle_watch(self) -> None:
        while True:
            await asyncio.sleep(20)
            if not self.running:
                return
            if self._viewer is not None and not self._viewer.paused:
                self._unwatched_since = None
                continue
            if self._unwatched_since is None:
                self._unwatched_since = time.time()
            if time.time() - self._unwatched_since >= idle_minutes() * 60:
                await self.stop('idle')
                return

    # ---- tabs ----

    def _next_parked_id(self) -> str:
        self._parked_counter += 1
        return f's{self._parked_counter}'

    def _replace_in_strip(self, old_id: str, new_id: str, new_tab: Tab) -> None:
        """Put `new_tab` where `old_id` stood in the strip, keeping the order of the others."""
        strip = {}
        for tab_id, tab in self._tabs.items():
            if tab_id == old_id:
                strip[new_id] = new_tab
            else:
                strip[tab_id] = tab
        self._tabs = strip

    async def _reopen_parked(self) -> None:
        remembered, active_index = self._parked, self._parked_focus
        self._parked = []
        if not remembered:
            await self._open_tab(_BLANK)
            return
        ids = []
        for url, title in remembered:
            sleeper = Tab(id=self._next_parked_id(), url=url, title=title, sleeping=True)
            self._tabs[sleeper.id] = sleeper
            ids.append(sleeper.id)
        self._active = ids[min(active_index, len(ids) - 1)]
        await self._revive(self._tabs[self._active])

    async def _new_target_counted(self, url: str, counter: str) -> str:
        """Target.createTarget in our context, counted in `counter` while it is on its way."""
        browser = self._run
        setattr(self, counter, getattr(self, counter) + 1)
        try:
            created = await browser.conn.call(
                'Target.createTarget', {'url': url, 'browserContextId': browser.context}
            )
        finally:
            setattr(self, counter, getattr(self, counter) - 1)
        if self._extensions:
            await self._close_uninvited(created['targetId'])
        return created['targetId']

    async def _close_uninvited(self, asked: str) -> None:
        """A page an extension opened by itself while Naota was opening `asked` passed for ours."""
        self._asked.add(asked)
        if self._opening_now or self._waking_now:
            return
        for tab in list(self._tabs.values()):
            if tab.own and not tab.sleeping and tab.id not in self._asked:
                await self._request_close(tab.id)

    async def _open_tab(
        self, url: str, activate: bool = True, sign_in: bool = True
    ) -> Tab | None:
        if not self.running:
            return None
        if sign_in:
            await self._bring_sign_in(url)
        target_id = await self._new_target_counted(url, '_opening_now')
        # The attach event may have registered the tab first (as for a popup); it is ours anyway.
        tab = self._tabs.setdefault(target_id, Tab(id=target_id, url=url))
        tab.own = True
        if activate:
            await self._show_tab(target_id)
        self._emit_tabs()
        return tab

    async def _revive(self, sleeper: Tab) -> None:
        """Wake a sleeping tab: open its address in a real target that takes the sleeper's spot."""
        if not self.running:
            return
        if self._site_of_tab(sleeper) not in self._parked_out:
            await self._bring_sign_in(sleeper.url)
        target_id = await self._new_target_counted(sleeper.url or _BLANK, '_waking_now')
        live = self._tabs.pop(target_id, None) or Tab(id=target_id, url=sleeper.url)
        if not live.title:
            live.title = sleeper.title
        live.own = True
        self._replace_in_strip(sleeper.id, target_id, live)
        # Closed while it was waking: the sleeper's slot is gone, so the live tab goes last.
        self._tabs.setdefault(target_id, live)
        if self._active == sleeper.id:
            self._active = ''
        await self._show_tab(target_id)
        self._emit_tabs()

    async def _show_tab(self, tab_id: str) -> None:
        chosen = self._tabs.get(tab_id)
        if chosen is None:
            return
        if chosen.sleeping:
            self._active = tab_id
            await self._revive(chosen)
            return
        earlier = self._tabs.get(self._active)
        if earlier is not None and earlier is not chosen and earlier.casting:
            await self._end_stream(earlier)
        self._active = tab_id
        if chosen.session:
            await self._emulate(chosen)
            await self._begin_stream(chosen)
        self._emit_shown_state(chosen)

    def _emit_tabs(self) -> None:
        listing = [tab.public() for tab in self._tabs.values()]
        self._emit({'type': 'tabs', 'list': listing, 'active': self._active})

    def _nav_packet(self, tab: Tab) -> dict:
        message = {'type': 'nav', 'tab': tab.id}
        for name in ('url', 'title', 'loading', 'can_back', 'can_forward', 'crashed'):
            message[name] = getattr(tab, name)
        message['secure'] = tab.url.startswith('https://')
        message['own'] = tab.own
        return message

    def _site_of_tab(self, tab: Tab | None) -> str:
        """The vault site of a tab's address; '' for no tab or a non-web address."""
        address = urlparse(tab.url or '') if tab is not None else None
        if address is None or address.scheme not in ('http', 'https'):
            return ''
        return login_vault.site_of(address.hostname or '')

    def _login_packet(self, tab: Tab) -> dict:
        site = self._site_of_tab(tab)
        return {'type': 'login', 'tab': tab.id, 'site': site, 'login': self._site_login.get(site)}

    def _emit_shown_state(self, tab: Tab) -> None:
        self._emit(self._nav_packet(tab))
        self._emit(self._login_packet(tab))

    async def _request_close(self, tab_id: str) -> None:
        doomed = self._tabs.get(tab_id)
        if doomed is None:
            return
        browser = self._run
        if browser and not doomed.sleeping:
            # The tab leaves the strip when Target.targetDestroyed comes back.
            await browser.conn.call_quiet(_CLOSE_TARGET, {'targetId': tab_id})
        else:
            self._forget_tab(tab_id)

    def _drop_dialogs_of(self, tab_id: str) -> None:
        for dialog_id in [d for d, entry in self._open_dialogs.items() if entry[0] == tab_id]:
            self._open_dialogs.pop(dialog_id, None)

    def _forget_tab(self, tab_id: str) -> None:
        order = list(self._tabs)
        if tab_id not in order:
            return
        position = order.index(tab_id)
        session = self._tabs.pop(tab_id).session
        if session:
            self._page_sessions.pop(session, None)
        self._drop_dialogs_of(tab_id)
        if tab_id == self._active:
            # Focus moves to the tab that slid into the closed one's place, else a fresh blank tab.
            self._active = ''
            remaining = list(self._tabs)
            if remaining:
                neighbour = remaining[min(position, len(remaining) - 1)]
                asyncio.ensure_future(self._show_tab(neighbour))
            elif self.running and not self._shutting_down:
                asyncio.ensure_future(self._open_tab(_BLANK))
        self._emit_tabs()

    # ---- CDP events ----

    def _on_event(self, method: str, params: dict, session: str):
        handler = self._TARGET_EVENTS.get(method)
        if handler:
            return getattr(self, handler)(params, session)
        if method.startswith('Browser.download'):
            return self._on_download_event(method, params)
        tab_id = self._page_sessions.get(session)
        if tab_id is None and method == 'Fetch.requestPaused' and self._is_hidden(session):
            return self._answer_empty(params, session)
        if tab_id is None:
            # A child session (worker, frame from another process): only the block list applies.
            if method == 'Fetch.requestPaused':
                return self._refuse_request(params, session)
            return None
        owner = self._tabs.get(tab_id)
        if owner is None:
            return None
        if method == 'Fetch.requestPaused':
            return self._refuse_request(params, session)
        handler = self._PAGE_EVENTS.get(method)
        return getattr(self, handler)(owner, params) if handler else None

    def _on_detached(self, params: dict, _session: str):
        detached = params.get('sessionId', '')
        self._worker_sessions.discard(detached)
        tab_id = self._page_sessions.pop(detached, None)
        if tab_id and tab_id in self._tabs:
            self._tabs[tab_id].session = ''

    def _on_info_changed(self, params: dict, _session: str):
        info = params.get('targetInfo') or {}
        changed = self._tabs.get(info.get('targetId', ''))
        if changed is None:
            return None
        before = (changed.url, changed.title)
        after = (info.get('url', changed.url), info.get('title', changed.title))
        changed.url = info.get('url') or changed.url
        changed.title = info.get('title') or ''
        if self._extension_ids and changed.url.startswith('file:'):
            # Only an extension can send a tab to a file of this machine. It may not read it (its
            # manifest was cut to web pages), and the tab does not stay either.
            return self._request_close(changed.id)
        if before != after:
            self._emit_tabs()
            if self._is_shown(changed):
                self._emit_shown_state(changed)

    def _is_shown(self, tab: Tab) -> bool:
        return tab.id == self._active

    def _on_destroyed(self, params: dict, _session: str):
        if params.get('targetId') in self._tabs:
            self._forget_tab(params['targetId'])

    def _on_target_crashed(self, params: dict, _session: str):
        return self._mark_crashed(params.get('targetId', ''))

    def _on_renderer_crashed(self, tab: Tab, _params: dict):
        return self._mark_crashed(tab.id)

    def _set_loading(self, tab: Tab, params: dict, loading: bool):
        if params.get('frameId') != tab.id:
            return None  # a subframe; only the main frame decides the spinner
        tab.loading = loading
        shown = self._is_shown(tab)
        if shown:
            self._emit(self._nav_packet(tab))
        if not loading:
            self._emit_tabs()
            return self._page_loaded(tab)
        if shown:
            self._emit_tabs()

    def _on_load_started(self, tab: Tab, params: dict):
        return self._set_loading(tab, params, True)

    def _on_load_stopped(self, tab: Tab, params: dict):
        return self._set_loading(tab, params, False)

    def _on_same_document(self, tab: Tab, params: dict):
        if params.get('frameId') != tab.id:
            return None
        # A single-page app sends a signed-out visitor to its sign-in screen without a page load,
        # so the "out" mark of _page_loaded has to be made here as well.
        site = self._site_of_tab(tab)
        moved_to = str(params.get('url') or '')
        if site and login_vault.looks_signed_out(moved_to):
            self._site_state[site] = 'out'
        return self._sync_history(tab)

    def _on_navigated(self, tab: Tab, params: dict):
        frame = params.get('frame') or {}
        if frame.get('parentId'):
            return None  # a subframe moved, the tab's address did not
        tab.url = frame.get('url') or tab.url
        tab.crashed = False
        origin = login_vault.origin_of(tab.url)
        if tab.extension and origin:
            return self._leave_extension_page(tab)
        if origin:
            self._visited_origins.add(origin)
        if self._run and not _is_headless_shell(self._run.binary) and self._is_shown(tab):
            # The full Chromium drops the page size and the picture stream when a page moves to
            # another process, and the owner kept looking at the old page. The headless shell
            # carries both over.
            return self._resume_stream(tab)
        return None

    def _on_dialog_closed(self, tab: Tab, _params: dict):
        self._drop_dialogs_of(tab.id)
        self._emit({'type': 'dialog_closed', 'tab': tab.id})

    def _mark_crashed(self, target_id: str):
        broken = self._tabs.get(target_id)
        if broken is None:
            return None
        broken.crashed, broken.loading, broken.casting = True, False, False
        self._emit_tabs()
        if self._is_shown(broken):
            self._emit(self._nav_packet(broken))

    async def _on_attached(self, params: dict, parent: str) -> None:
        """A new target waits for us before running a line (waitForDebuggerOnStart). The block list
        goes in first and is awaited; the rest is sent together with the go-ahead and awaited as one
        batch, because some commands (Page.enable on a popup) answer only once the page runs, so
        awaiting them one at a time would deadlock."""
        browser = self._run
        session = params.get('sessionId', '')
        info = params.get('targetInfo') or {}
        if browser is None or not session:
            return
        kind = info.get('type', '')
        if kind == 'page' and not parent:
            await self._attach_page(browser, session, info)
        else:
            await self._attach_child(browser, session, kind)

    async def _attach_page(self, browser: _Run, session: str, info: dict) -> None:
        quiet = browser.conn.call_quiet
        target_id = info.get('targetId', '')
        extension_page = bool(self._opening_extension) and str(info.get('url')).startswith(
            ('chrome-extension:', _BLANK)
        )
        if target_id in self._tabs:
            extension_page = self._tabs[target_id].extension
        if info.get('browserContextId') != browser.context and not extension_page:
            # Outside our private context (cookies on disk): let it run, then close it.
            await quiet(_RUN_WAITING, session=session)
            await quiet(_CLOSE_TARGET, {'targetId': target_id})
            return
        if await self._adopt_hidden(browser, session, target_id):
            return
        if self._extensions and target_id not in self._tabs and not extension_page:
            shown = self._tabs.get(self._active)
            invited = info.get('openerId') or self._opening_now or self._waking_now
            if not invited and not (shown and shown.extension):
                # An extension opened it by itself, such as the welcome page at every start.
                await quiet(_CLOSE_TARGET, {'targetId': target_id})
                return
            extension_page = str(info.get('url')).startswith('chrome-extension:')
        if target_id not in self._tabs and len(self._tabs) - self._waking_now >= max_tabs():
            # A popup or new tab opened by a page past the limit (spec 4.10).
            await quiet(_CLOSE_TARGET, {'targetId': target_id})
            self._emit(
                {'type': 'notice', 'code': 'tab_limit', 'message': self._too_many_tabs_text()}
            )
            return
        if target_id not in self._tabs:
            # Naota's own new tab attaches before Target.createTarget answers, so `own` must be
            # right from its first nav or the start page flickers. window.open names an opener.
            ours = bool(self._opening_now or self._waking_now) and not info.get('openerId')
            self._tabs[target_id] = Tab(
                id=target_id,
                url=info.get('url') or _BLANK,
                title=info.get('title') or '',
                own=ours,
                extension=extension_page,
            )
        tab = self._tabs[target_id]
        tab.session = session
        self._page_sessions[session] = target_id
        await quiet('Fetch.enable', {'patterns': self._block_list()}, session=session)
        await asyncio.gather(
            quiet('Target.setAutoAttach', dict(_AUTO_ATTACH), session=session),
            quiet('Page.enable', session=session),
            quiet('Inspector.enable', session=session),
            *self._emulation_calls(tab),
            quiet(_RUN_WAITING, session=session),
        )
        opened_by_page = not self._waking_now and not tab.own
        if target_id == self._active:
            await self._begin_stream(tab)
        elif opened_by_page:
            # A target=_blank link or window.open: show it. Naota's own new tab is shown by
            # _open_tab; showing it here too could pull the view back after a second New tab.
            await self._show_tab(target_id)
        self._emit_tabs()

    async def _adopt_hidden(self, browser: _Run, session: str, target_id: str) -> bool:
        """Whether this new page is the hidden one _on_origin just asked for. It gets no tab, and
        every request it makes is answered by Naota (_answer_empty)."""
        expected = self._hidden_target
        if expected is None or target_id in self._tabs:
            return False
        # The attach event may overtake the answer that carries the id.
        with contextlib.suppress(asyncio.TimeoutError):
            if await asyncio.wait_for(asyncio.shield(expected), 10) != target_id:
                return False
            quiet = browser.conn.call_quiet
            await quiet('Fetch.enable', {'patterns': [{'urlPattern': '*'}]}, session=session)
            await quiet(_RUN_WAITING, session=session)
            if self._hidden_session is not None and not self._hidden_session.done():
                self._hidden_session.set_result(session)
            return True
        return False

    def _is_hidden(self, session: str) -> bool:
        waiting = self._hidden_session
        return bool(
            waiting and waiting.done() and not waiting.cancelled() and waiting.result() == session
        )

    async def _answer_empty(self, params: dict, session: str) -> None:
        browser = self._run
        if browser is not None:
            blank = {
                'requestId': params.get('requestId', ''),
                'responseCode': 200,
                'responseHeaders': [{'name': 'Content-Type', 'value': 'text/html'}],
                'body': '',
            }
            await browser.conn.call_quiet('Fetch.fulfillRequest', blank, session=session)

    async def _on_origin(self, origin: str, expression: str):
        """Run `expression` in an empty hidden page of `origin` and return its value. The request
        for that page is answered here, so nothing leaves the machine and no site script runs."""
        async with self._hidden_lock:
            browser = self._run
            if browser is None:
                raise CdpError('the browser is not running')
            call, loop = browser.conn.call, asyncio.get_running_loop()
            self._hidden_target, self._hidden_session = loop.create_future(), loop.create_future()
            target_id = ''
            try:
                created = await call(
                    'Target.createTarget', {'url': _BLANK, 'browserContextId': browser.context}
                )
                target_id = created['targetId']
                self._hidden_target.set_result(target_id)
                session = await asyncio.wait_for(self._hidden_session, 15)
                moved = await call('Page.navigate', {'url': origin + '/'}, session=session)
                if moved.get('errorText'):
                    raise CdpError(moved['errorText'])
                params = {'expression': expression, 'returnByValue': True}
                answer = await call('Runtime.evaluate', params, session=session)
                if answer.get('exceptionDetails'):
                    # The page's own message could quote a stored value: never pass it on.
                    raise CdpError('the page refused access to its storage')
                return (answer.get('result') or {}).get('value')
            except asyncio.TimeoutError as exc:
                raise CdpError('the hidden page did not open') from exc
            finally:
                if not self._hidden_target.done():
                    self._hidden_target.set_result('')
                self._hidden_target = self._hidden_session = None
                if target_id:
                    await browser.conn.call_quiet(_CLOSE_TARGET, {'targetId': target_id})

    async def _attach_child(self, browser: _Run, session: str, kind: str) -> None:
        """Out-of-process frames and workers get the same block list before they may run."""
        quiet = browser.conn.call_quiet
        self._worker_sessions.add(session)
        await quiet('Fetch.enable', {'patterns': self._block_list()}, session=session)
        pending = [quiet('Target.setAutoAttach', dict(_AUTO_ATTACH), session=session)]
        if kind not in ('iframe', 'page'):
            agent = browser.agents['mobile' if self._ua_mode == 'mobile' else 'desktop'][0]
            override = {'userAgent': agent, 'acceptLanguage': accept_language(self.deps.ui_lang())}
            pending.append(quiet('Network.setUserAgentOverride', override, session=session))
        pending.append(quiet(_RUN_WAITING, session=session))
        await asyncio.gather(*pending)

    def _block_list(self) -> list:
        extra = self._run.extra_ports if self._run else ()
        return block_patterns(self.deps.naota_port(), extra)

    async def _refuse_request(self, params: dict, session: str) -> None:
        browser = self._run
        if browser is not None:
            refusal = {'requestId': params.get('requestId', ''), 'errorReason': 'BlockedByClient'}
            await browser.conn.call_quiet('Fetch.failRequest', refusal, session=session)

    async def _page_loaded(self, tab: Tab) -> None:
        await self._sync_history(tab)
        # Titles set late by script: look again a moment later.
        later = lambda: asyncio.ensure_future(self._sync_history(tab))  # noqa: E731
        asyncio.get_running_loop().call_later(1.5, later)
        site = self._site_of_tab(tab)
        if site:
            # Spec 4.6: one load that looked signed out marks the site "out" for the rest of the
            # run, and only an "in" site hands its session back to the vault.
            signed_out = login_vault.looks_signed_out(tab.url, tab.title)
            if signed_out or self._site_state.get(site) != 'out':
                self._site_state[site] = 'out' if signed_out else 'in'
        if self._is_shown(tab):
            self._emit(self._login_packet(tab))

    async def _sync_history(self, tab: Tab) -> None:
        browser = self._run
        if browser is None or not tab.session:
            return
        history = await browser.conn.call_quiet('Page.getNavigationHistory', session=tab.session)
        if history:
            current = history.get('currentIndex', 0)
            entries = history.get('entries') or []
            tab.can_back = current > 0
            tab.can_forward = current < len(entries) - 1
            if entries and 0 <= current < len(entries):
                entry = entries[current]
                tab.url = entry.get('url') or tab.url
                # The history entry tracks document.title; Target.targetInfoChanged does not always.
                fresh_title = entry.get('title') or ''
                if fresh_title and fresh_title != tab.title:
                    tab.title = fresh_title
                    self._emit_tabs()
        if self._is_shown(tab):
            self._emit(self._nav_packet(tab))

    def _on_dialog(self, tab: Tab, event: dict):
        dialog_id = secrets.token_hex(4)
        kind = event.get('type') or 'alert'
        packet = {
            'type': 'dialog',
            'tab': tab.id,
            'id': dialog_id,
            'kind': kind if kind in ('alert', 'confirm', 'prompt', 'beforeunload') else 'alert',
            'message': str(event.get('message') or '')[:2000],
            'default_text': str(event.get('defaultPrompt') or '')[:2000],
        }
        self._open_dialogs[dialog_id] = (tab.id, tab.session, packet)
        self._emit(packet)

    # ---- screencast ----

    def _current_viewport(self) -> dict:
        size = self._screen
        return viewport_for(size['w'], size['h'], size['dpr'], self._ua_mode, size['phone'])

    def _forget_frames(self) -> None:
        """No frame in flight and none waiting: the next one is shipped as soon as it comes."""
        flow = self._cast
        flow.flights.clear()
        flow.held = None

    async def _begin_stream(self, tab: Tab) -> None:
        browser, watcher = self._run, self._viewer
        if browser is None or not tab.session or watcher is None or watcher.paused:
            return
        page = self._current_viewport()
        scale = page['deviceScaleFactor']
        if tab.casting:
            # Restarted below with the new settings.
            await browser.conn.call_quiet('Page.stopScreencast', session=tab.session)
        self._forget_frames()
        tab.casting = True
        settings = {
            'format': 'jpeg',
            'quality': self._cast.quality,
            'maxWidth': int(page['width'] * scale),
            'maxHeight': int(page['height'] * scale),
            'everyNthFrame': 1,
        }
        # Read again: the run may have ended while the old stream was being stopped.
        await self._run.conn.call_quiet('Page.startScreencast', settings, session=tab.session)

    async def _resume_stream(self, tab: Tab) -> None:
        tab.metrics = ()
        await asyncio.gather(*self._emulation_calls(tab))
        await self._begin_stream(tab)

    async def _end_stream(self, tab: Tab) -> None:
        tab.casting = False
        self._forget_frames()
        browser = self._run
        if browser is not None and tab.session:
            await browser.conn.call_quiet('Page.stopScreencast', session=tab.session)

    def _ack_frame(self, frame_session, session: str):
        """The ack coroutine for one frame (Chromium waits for it before sending more)."""
        return self._run.conn.call_quiet(_FRAME_ACK, {'sessionId': frame_session}, session=session)

    def _on_frame(self, tab: Tab, params: dict):
        frame_session = params.get('sessionId')
        watcher = self._viewer
        if watcher is None or watcher.paused or not self._is_shown(tab):
            # Nobody wants this frame. It is still acked, or Chromium would wait forever, and the
            # stream ends unless the viewer is only paused on this very tab.
            async def drop_frame():
                if self.running:
                    await self._ack_frame(frame_session, tab.session)
                if tab.casting and (watcher is None or not self._is_shown(tab)):
                    await self._end_stream(tab)

            return drop_frame()
        try:
            jpeg = base64.b64decode(params.get('data') or '')
        except ValueError:
            return None
        info = params.get('metadata') or {}
        header = {
            'tab': tab.id,
            'w': info.get('deviceWidth'),
            'h': info.get('deviceHeight'),
            'offset_top': info.get('offsetTop', 0),
            'scale': info.get('pageScaleFactor', 1),
        }
        flow = self._cast
        if len(flow.flights) < flow.window:
            return self._ship_frame(watcher, header, jpeg, tab.session, frame_session)
        # The window is full; the newest waits here, replacing an older waiting one.
        # Chromium counts every frame until it is acked (two at most), so the replaced frame is
        # acked right away or the stream would stall for good.
        replaced = flow.held
        flow.held = (header, jpeg, tab.session, frame_session)
        if replaced is None or not self.running:
            return None
        return self._ack_frame(replaced[3], replaced[2])

    def _ship_frame(
        self, viewer: Viewer, header: dict, jpeg: bytes, session: str, frame_sid
    ):
        """Send one frame. With room left for another, returns the ack that asks Chromium for it."""
        flow = self._cast
        flow.seq += 1
        viewer.send(frame_packet({'seq': flow.seq, **header}, jpeg))
        room = len(flow.flights) + 1 < flow.window and self.running
        alone = not flow.flights
        flow.flights[flow.seq] = _Flight(session, frame_sid, time.monotonic(), room, alone)
        return self._ack_frame(frame_sid, session) if room else None

    async def _ack(self, seq) -> None:
        flow = self._cast
        if self._run is None or not isinstance(seq, int) or seq not in flow.flights:
            return
        out, moment = flow.flights.pop(seq), time.monotonic()
        took = moment - out.sent_at
        flow.latency = took if not flow.latency else 0.8 * flow.latency + 0.2 * took
        if out.alone:
            before = flow.latency_alone
            flow.latency_alone = took if not before else 0.8 * before + 0.2 * took
        flow.fit_window(moment, flow.held is not None)
        if not out.acked:
            await self._ack_frame(out.frame_sid, out.session)
        waiting = None
        if len(flow.flights) < flow.window:
            waiting, flow.held = flow.held, None
        if waiting is not None:
            viewer = self._viewer
            if viewer is not None and not viewer.paused and waiting[0]['tab'] == self._active:
                more = self._ship_frame(viewer, *waiting)
                if more is not None:
                    await more
            else:
                await self._ack_frame(waiting[3], waiting[2])
        await self._adapt_quality(flow)

    async def _adapt_quality(self, flow: _Cast) -> None:
        """Fit the JPEG quality to the link (spec 5.5): slow acks lower it, fast ones raise it
        again, at most one step every five seconds."""
        moment = time.monotonic()
        if moment - flow.changed_at <= 5:
            return
        target = flow.quality
        if flow.latency_alone > 0.4 and flow.quality > _QUALITY_FLOOR:
            target = max(_QUALITY_FLOOR, flow.quality - 10)
        elif flow.latency_alone < 0.15 and flow.quality < _QUALITY_TOP:
            target = min(_QUALITY_TOP, flow.quality + 10)
        if target == flow.quality:
            return
        flow.quality, flow.changed_at = target, moment
        shown = self._tabs.get(self._active)
        if shown is not None:
            await self._begin_stream(shown)

    # ---- page size, mode and theme ----

    def _emulation_calls(self, tab: Tab) -> list:
        """Commands giving a tab the viewer's size, mode and theme; only what changed since last."""
        browser = self._run
        if browser is None or not tab.session:
            return []
        page = self._current_viewport()
        quiet, session = browser.conn.call_quiet, tab.session
        pending = []
        signature = (
            page['width'],
            page['height'],
            page['deviceScaleFactor'],
            page['mobile'],
            self._color_scheme,
        )
        if tab.metrics != signature:
            tab.metrics = signature
            screen = {**page, 'screenWidth': page['width'], 'screenHeight': page['height']}
            touch = {'enabled': page['mobile'], 'maxTouchPoints': 5 if page['mobile'] else 1}
            scheme = 'light' if self._color_scheme == 'light' else 'dark'
            media = {'features': [{'name': 'prefers-color-scheme', 'value': scheme}]}
            pending.append(quiet('Emulation.setDeviceMetricsOverride', screen, session=session))
            pending.append(quiet('Emulation.setTouchEmulationEnabled', touch, session=session))
            pending.append(quiet('Emulation.setEmulatedMedia', media, session=session))
        if tab.mode != self._ua_mode:
            tab.mode = self._ua_mode
            phone = self._ua_mode == 'mobile'
            agent, hints = browser.agents['mobile' if phone else 'desktop']
            override = {
                'userAgent': agent,
                'acceptLanguage': accept_language(self.deps.ui_lang()),
                'platform': 'Linux armv8l' if phone else '',
                'userAgentMetadata': hints,
            }
            pending.append(quiet('Emulation.setUserAgentOverride', override, session=session))
        return pending

    async def _emulate(self, tab: Tab) -> None:
        browser = self._run
        if browser is None or not tab.session:
            return
        mode_changed = bool(tab.mode) and tab.mode != self._ua_mode
        await asyncio.gather(*self._emulation_calls(tab))
        if mode_changed and tab.url not in ('', _BLANK):
            # The server picks the phone or desktop layout from the user agent, so load it again.
            await self._run.conn.call_quiet('Page.reload', session=tab.session)

    # ---- sign-ins (spec 5.8) ----

    async def _preload_logins(self) -> None:
        """Load the vault's sign-ins into the fresh context, one sign-in per site."""
        keeper, browser = self.deps.vault(), self._run
        if keeper is None or browser is None:
            return
        per_site = await asyncio.to_thread(keeper.pick_per_site)
        if self._extensions:
            # An extension sees every sign-in this browser holds, and can open any page itself: each
            # one waits in the vault until the owner opens its site.
            self._waiting_sites = set(per_site)
            return
        await self._load_sign_ins(per_site)

    async def _bring_sign_in(self, url: str) -> None:
        """The owner opens `url`: load the sign-in that waited for its site, if any."""
        site = self._site_of_tab(Tab(id='', url=url or ''))
        if site not in self._waiting_sites:
            return
        self._waiting_sites.discard(site)
        self._parked_out.discard(site)
        try:
            found = (await asyncio.to_thread(self.deps.vault().pick_per_site)).get(site)
            await self._load_sign_ins({site: found} if found else {})
        except Exception as exc:  # noqa: BLE001 - the page opens signed out instead
            print(f'{_TAG} sign-in of {site} not loaded: {type(exc).__name__}: {exc}', file=sys.stderr)

    async def _load_sign_ins(self, per_site: dict) -> None:
        keeper = self.deps.vault()
        batch, storage = [], []
        for site, (row, cookies) in per_site.items():
            self._site_login[site] = {'id': row['id'], 'name': row['name']}
            # A sign-in may also hold cookies of a site picked from another sign-in; loading those
            # too would leave that site signed in under the wrong name.
            for_site = [c for c in cookies if login_vault.site_of(c.get('domain', '')) == site]
            batch += login_vault.to_browser(for_site)
            stored = await asyncio.to_thread(keeper.storage, row['id'])
            storage += [entry for entry in stored if login_vault.origin_site(entry) == site]
        await self._put_storage(storage)
        await self._put_cookies(batch)

    async def _put_cookies(self, batch: list) -> None:
        browser = self._run
        if browser is None or not batch:
            return
        context = browser.context
        try:
            await browser.conn.call(
                'Storage.setCookies', {'cookies': batch, 'browserContextId': context}
            )
        except CdpError:
            # A single malformed cookie sinks the whole call, so retry them one by one.
            for cookie in batch:
                await browser.conn.call_quiet(
                    'Storage.setCookies', {'cookies': [cookie], 'browserContextId': context}
                )

    @contextlib.asynccontextmanager
    async def lent_out(self, login_id: str):
        """While another browser uses this sign-in. Many sites swap the session at every load and
        end it for good when a swapped one comes back, so two browsers may not each hold a copy:
        the vault first gets this browser's session, and this browser then gets the renewed one.
        Starting and stopping wait, because both would copy the session about to be replaced."""
        async with self._start_lock:
            await self._save_back_logged()
            try:
                yield
            finally:
                await self._take_back(login_id)

    async def _take_back(self, login_id: str) -> None:
        """Load the vault's copy of one sign-in over the one this browser holds."""
        sites = {site for site, link in self._site_login.items() if link['id'] == login_id}
        keeper = self.deps.vault()
        if keeper is None or not self.running or not sites:
            return
        cookies = await asyncio.to_thread(keeper.cookies, login_id)
        stored = await asyncio.to_thread(keeper.storage, login_id)
        await self._put_storage([e for e in stored if login_vault.origin_site(e) in sites])
        mine = [c for c in cookies if login_vault.site_of(c.get('domain', '')) in sites]
        await self._put_cookies(login_vault.to_browser(mine))

    async def _put_storage(self, storage: list) -> None:
        """Fill localStorage: before any tab of a fresh context opens, and when a lent sign-in comes
        back. At no other time, or an older saved copy would replace what the site renewed."""
        for entry in storage:
            pairs = json.dumps([[i['name'], i['value']] for i in entry['localStorage']])
            fill = f'for (const [k, v] of {pairs}) localStorage.setItem(k, v)'
            try:
                await self._on_origin(entry['origin'], fill)
            except CdpError as exc:
                print(f"{_TAG} no localStorage for {entry['origin']}: {exc}", file=sys.stderr)

    async def _read_storage(self, sites: set, login_id: str = '') -> list:
        """localStorage of every origin of `sites` that this run opened or `login_id` holds."""
        origins = set(self._visited_origins)
        keeper = self.deps.vault()
        if login_id and keeper is not None:
            stored = await asyncio.to_thread(keeper.storage, login_id)
            origins |= {entry['origin'] for entry in stored}
        found = []
        for origin in sorted(origins):
            if login_vault.origin_site({'origin': origin}) not in sites:
                continue
            try:
                pairs = json.loads(await self._on_origin(origin, _STORAGE_READ_JS) or '[]')
            except CdpError as exc:
                print(f'{_TAG} localStorage of {origin} not read: {exc}', file=sys.stderr)
                continue
            items = [{'name': name, 'value': value} for name, value in pairs]
            found.append({'origin': origin, 'localStorage': items})
        return found

    async def _context_cookies(self) -> list:
        browser = self._run
        if browser is None:
            return []
        reply = await browser.conn.call('Storage.getCookies', {'browserContextId': browser.context})
        return reply.get('cookies') or []

    async def _browser_cookies(self) -> list:
        """The context's cookies in the vault's shape."""
        return login_vault.from_browser(await self._context_cookies())

    async def save_back(self) -> int:
        async with self._start_lock:
            return await self._save_back()

    async def _save_back(self) -> int:
        """Before the browser stops: hand the vault the renewed session of every linked site the
        owner used signed in. A site not opened in this run, or last seen on its sign-in page, is
        left alone: the owner signed out or the session ended, and writing that over the vault
        would throw away a session the AI still relies on."""
        keeper = self.deps.vault()
        if keeper is None or not self.running or not self._site_login:
            return 0
        sites_by_login: dict = {}
        for site, link in self._site_login.items():
            sites_by_login.setdefault(link['id'], set()).add(site)
        jar = None  # read from the browser once, and only when some sign-in needs it
        written = 0
        for login_id, sites in sorted(sites_by_login.items()):
            states = {self._site_state.get(site) for site in sites}
            # Written back only when some site of it loaded signed in and none signed out.
            if 'in' not in states or 'out' in states:
                continue
            if jar is None:
                jar = await self._browser_cookies()
            # The jar may hold other accounts' sites too: keep this sign-in's own.
            relevant = [c for c in jar if login_vault.site_of(c['domain']) in sites]
            if not relevant or not await asyncio.to_thread(keeper.store.get, login_id):
                continue
            storage = await self._read_storage(sites, login_id)
            stored = await asyncio.to_thread(
                keeper.save_browser_cookies, login_id, relevant, sites, storage
            )
            if not stored:
                print(
                    f'{_TAG} kept the stored copy of {login_id}: with its other sites it would '
                    'pass the cookie limit',
                    file=sys.stderr,
                )
                continue
            written += 1
        return written

    def _target_tab(self, tab_id: str) -> Tab | None:
        return self._tabs.get(tab_id) or self._tabs.get(self._active)

    async def save_preview(self, tab_id: str = '') -> dict:
        tab = self._target_tab(tab_id)
        site = self._site_of_tab(tab)
        if tab is None or not self.running:
            raise _not_running()
        if site == '':
            raise PanelError(
                'no_site',
                localefmt.chu(
                    'Mở một trang web trước rồi mới lưu đăng nhập.',
                    'Open a website first, then save the sign-in.',
                ),
            )
        per_site = collections.Counter(
            login_vault.site_of(cookie['domain']) for cookie in await self._browser_cookies()
        )
        matches = await self._logins_covering(site)
        linked = self._resign_ins.get(site) or (self._site_login.get(site) or {}).get('id', '')
        ordered = sorted(per_site.items(), key=lambda pair: (pair[0] != site, pair[0]))
        sites = [{'site': name, 'count': n, 'checked': name == site} for name, n in ordered]
        if site not in per_site:
            sites.insert(0, {'site': site, 'count': 0, 'checked': True})
        selected = linked if any(match['id'] == linked for match in matches) else ''
        return {
            'site': site,
            'url': tab.url,
            'title': tab.title,
            'sites': sites,
            'matches': matches,
            'selected': selected,
            'encryption': _can_encrypt(),
        }

    async def _logins_covering(self, site: str) -> list:
        """Vault sign-ins that hold `site`, each with its sorted list of sites."""
        keeper = self.deps.vault()
        found = []
        rows = await asyncio.to_thread(keeper.store.list) if keeper is not None else []
        for row in rows:
            covered = sorted(
                {login_vault.site_of(d) for d in json.loads(row.get('domains') or '[]')}
            )
            if site in covered:
                found.append({'id': row['id'], 'name': row['name'], 'sites': covered})
        return found

    async def save_login(
        self, tab_id: str, sites: list, login_id: str = '', name: str = ''
    ) -> dict:
        tab = self._target_tab(tab_id)
        site = self._site_of_tab(tab)
        keeper = self.deps.vault()
        if keeper is None or not self.running or tab is None or not site:
            raise _not_running()
        picked = {str(s).strip().lower() for s in sites or [] if str(s).strip()}
        picked.add(site)
        cookies = [
            c for c in await self._browser_cookies() if login_vault.site_of(c['domain']) in picked
        ]
        storage = await self._read_storage(picked)
        if not login_id:
            # The vault tests a new sign-in on this page, unless it is the sign-in page itself.
            usable = tab.url.startswith(('https://', 'http://'))
            if usable and not login_vault.looks_signed_out(tab.url, tab.title):
                check_url = tab.url
            else:
                check_url = f'https://{site}/'
            view = await asyncio.to_thread(
                keeper.create_from_cookies, name or site, cookies, check_url, storage
            )
        else:
            view = await asyncio.to_thread(
                keeper.replace_from_cookies, login_id, cookies, picked, storage
            )
        for chosen_site in picked:
            self._site_login[chosen_site] = {'id': view['id'], 'name': view['name']}
            self._site_state[chosen_site] = 'in'
            self._resign_ins.pop(chosen_site, None)
            self._waiting_sites.discard(chosen_site)
        print(
            f'{_TAG} saved a sign-in ({len(cookies)} cookies, {len(picked)} sites)', file=sys.stderr
        )
        shown = self._tabs.get(self._active)
        if shown is not None:
            self._emit(self._login_packet(shown))
        return view

    async def open_for_login(self, url: str, login_id: str, fresh: bool) -> None:
        """The Cookies page's "Sign in again in the Browser": drop that sign-in's cookies here and
        open its page."""
        keeper = self.deps.vault()
        row = None
        if keeper and login_id:
            row = await asyncio.to_thread(keeper.store.get, login_id)
        details = row or {}
        domains = json.loads(details.get('domains') or '[]')
        # Fallbacks after the address: the sign-in's test page, then its first site, so the button
        # always opens something.
        first_site = str(domains[0]).lstrip('.') if domains else ''
        address = normalize_address(
            url or details.get('test_url', '') or first_site, search_template()
        )
        if row and fresh and self.running:
            await self._forget_sign_in(row, domains)
        if not address:
            return
        shown = self._tabs.get(self._active)
        blank_shown = shown is not None and not shown.sleeping and shown.url in ('', _BLANK)
        if not blank_shown and len(self._tabs) < max_tabs():
            await self._open_tab(address)
        elif shown is not None:
            await self._go_to(shown, address)

    async def _forget_sign_in(self, row: dict, domains: list) -> None:
        """Clear one sign-in's cookies and localStorage from the browser, keeping everything else."""
        browser = self._run
        sites = {login_vault.site_of(domain) for domain in domains}
        stored = await asyncio.to_thread(self.deps.vault().storage, row['id'])
        for origin in self._visited_origins | {entry['origin'] for entry in stored}:
            if login_vault.origin_site({'origin': origin}) in sites:
                with contextlib.suppress(CdpError):
                    await self._on_origin(origin, 'localStorage.clear()')
        kept = [
            c
            for c in await self._browser_cookies()
            if login_vault.site_of(c['domain']) not in sites
        ]
        # The context has no "delete these" call: clear it all, then put the others back.
        context = {'browserContextId': browser.context}
        await browser.conn.call('Storage.clearCookies', context)
        if kept:
            await browser.conn.call(
                'Storage.setCookies', {'cookies': login_vault.to_browser(kept), **context}
            )

        for site in sites:
            self._site_login.pop(site, None)
            self._site_state.pop(site, None)
            self._waiting_sites.discard(site)
            self._resign_ins[site] = row['id']

    # ---- downloads (spec 5.9) ----

    def _on_download_event(self, method: str, params: dict):
        guid = params.get('guid', '')
        if method == 'Browser.downloadWillBegin':
            viewer_root = self._viewer.brain_root if self._viewer else ''
            self._transfers[guid] = {
                'name': params.get('suggestedFilename') or 'download',
                'brain_root': viewer_root or self._recent_brain,
            }
            return None
        if method != 'Browser.downloadProgress' or guid not in self._transfers:
            return None
        entry = self._transfers[guid]
        state = params.get('state')
        size = max(params.get('totalBytes') or 0, params.get('receivedBytes') or 0)
        if state == 'inProgress' and size > max_download_bytes() and not entry.get('cancelled'):
            entry['cancelled'] = True
            self._emit(
                {
                    'type': 'download',
                    'name': entry['name'],
                    'size': int(size),
                    'state': 'too_big',
                    'limit_mb': max_download_bytes() // (1024 * 1024),
                }
            )
            browser = self._run
            if browser is None:
                return None
            cancel = {'guid': guid, 'browserContextId': browser.context}
            return browser.conn.call_quiet('Browser.cancelDownload', cancel)
        if state == 'canceled':
            self._transfers.pop(guid, None)
            if not entry.get('cancelled'):
                self._emit(
                    {'type': 'download', 'name': entry['name'], 'size': 0, 'state': 'cancelled'}
                )
            return None
        if state == 'completed':
            self._transfers.pop(guid, None)
            return self._file_download(guid, entry)

    async def _file_download(self, guid: str, d: dict) -> None:
        """Move a finished download into the brain's downloads folder, under today's date."""
        browser = self._run
        brain_root = d.get('brain_root') or ''
        if browser is None or not brain_root:
            return
        source = browser.download_dir / guid

        def move_into_brain():
            day_folder = browser_downloads.downloads_dir(brain_root) / localefmt.today_str()
            day_folder.mkdir(parents=True, exist_ok=True)
            destination = browser_downloads.unique_path(
                day_folder, browser_downloads.safe_name(d['name'])
            )
            shutil.move(str(source), str(destination))
            return destination, destination.stat().st_size

        try:
            destination, size = await asyncio.to_thread(move_into_brain)
        except OSError as exc:
            message = localefmt.chu(
                f'Không lưu được file tải về: {exc}', f'Could not save the download: {exc}'
            )
            self._emit({'type': 'error', 'code': 'download_failed', 'message': message})
            return
        relative = Path(os.path.relpath(destination, brain_root)).as_posix()
        self._emit(
            {
                'type': 'download',
                'name': destination.name,
                'size': size,
                'path': relative,
                'state': 'done',
            }
        )

    # ---- packets from the dashboard ----

    async def handle(self, viewer: Viewer, msg: dict) -> None:
        """One packet from the dashboard. Input is queued per viewer and kept in order; everything
        else runs at once, so answering a page dialog never waits behind a click it blocks."""
        if viewer is not self._viewer or not isinstance(msg, dict):
            return
        kind = msg.get('type')
        if kind in _INPUT_KINDS:
            backlog = viewer.inputs
            if backlog.qsize() < _INPUT_BACKLOG:  # past that, input is dropped
                backlog.put_nowait(msg)
            return
        try:
            await self._dispatch_control(viewer, kind, msg)
        except PanelError as exc:
            viewer.send({'type': 'error', 'code': exc.code, 'message': str(exc)})
        except CdpError as exc:
            viewer.send({'type': 'error', 'code': 'cdp', 'message': str(exc)})

    async def _drain_inputs(self, viewer: Viewer) -> None:
        queue = viewer.inputs
        while True:
            msg = await queue.get()
            if _is_move(msg):
                # Moves pile up while a page is busy; only the latest matters.
                while not queue.empty() and _is_move(queue._queue[0]):  # noqa: SLF001 - peek
                    msg = queue.get_nowait()
            elif msg.get('type') == 'wheel':
                # Chromium answers a wheel step only once the page moved. Taken one by one, the
                # steps of a fast wheel or a touchpad piled up and the page kept rolling for
                # seconds after the hand stopped: steps that wait are added into one.
                while not queue.empty() and _same_wheel(msg, queue._queue[0]):  # noqa: SLF001
                    msg = _add_wheel(msg, queue.get_nowait())
            try:
                await self._dispatch_input(msg)
            except _BAD_INPUT:
                continue  # a bad packet is dropped; the next one still goes through

    def _shown_live_tab(self) -> Tab | None:
        """The shown tab when it has a page to send input to; None otherwise."""
        shown = self._tabs.get(self._active)
        live = shown is not None and bool(shown.session) and not shown.sleeping
        return shown if live else None

    async def _dispatch_input(self, msg: dict) -> None:
        target, browser = self._shown_live_tab(), self._run
        if target is None or browser is None:
            return
        handler = getattr(self, self._INPUTS[msg['type']])
        modifiers = _clamp_int(msg.get('mods'), 0, 15)
        await handler(browser.conn, target.session, target, msg, modifiers)

    async def _in_mouse(self, conn, session, tab, msg, modifiers) -> None:
        x, y = _pointer(msg.get('x')), _pointer(msg.get('y'))
        button = msg.get('button') if msg.get('button') in _BUTTON_MASK else 'left'
        action = _MOUSE_ACTIONS.get(msg.get('kind'))
        if not action:
            return
        held = bool(msg.get('pressed'))
        moving = action == 'mouseMoved'
        event = {'type': action, 'x': x, 'y': y, 'modifiers': modifiers}
        if moving:
            event['button'] = button if held else 'none'
        else:
            event['button'] = button
        event['buttons'] = _BUTTON_MASK[button] if held or action == 'mousePressed' else 0
        event['clickCount'] = 0 if moving else _clamp_int(msg.get('clicks'), 1, 3)
        await conn.call('Input.dispatchMouseEvent', event, session=session, timeout=5)
        if action == 'mouseReleased':
            await self._tell_focus(tab)

    async def _in_wheel(self, conn, session, tab, msg, modifiers) -> None:
        event = {
            'type': 'mouseWheel',
            'x': _pointer(msg.get('x')),
            'y': _pointer(msg.get('y')),
            'deltaX': _wheel_step(msg.get('dx')),
            'deltaY': _wheel_step(msg.get('dy')),
            'modifiers': modifiers,
        }
        await conn.call('Input.dispatchMouseEvent', event, session=session, timeout=5)

    async def _in_touch(self, conn, session, tab, msg, modifiers) -> None:
        action = _TOUCH_ACTIONS.get(msg.get('kind'))
        if not action:
            return
        points = [
            {'x': _pointer(point.get('x')), 'y': _pointer(point.get('y'))}
            for point in (msg.get('points') or [])[:5]
            if isinstance(point, dict)
        ]
        ending = action == 'touchEnd'
        event = {'type': action, 'touchPoints': [] if ending else points, 'modifiers': modifiers}
        await conn.call('Input.dispatchTouchEvent', event, session=session, timeout=5)
        if ending:
            await self._tell_focus(tab)

    async def _in_key(self, conn, session, tab, msg, modifiers) -> None:
        action = _KEY_ACTIONS.get(msg.get('kind'))
        key = str(msg.get('key') or '')[:40]
        if not action or not key:
            return
        key_code = _clamp_int(msg.get('key_code'), 0, 255)
        event = {
            'type': action,
            'key': key,
            'code': str(msg.get('code') or '')[:40],
            'modifiers': modifiers,
            'windowsVirtualKeyCode': key_code,
            'nativeVirtualKeyCode': key_code,
        }
        asked = msg.get('commands')
        commands = [c for c in asked if c in _EDIT_COMMANDS] if isinstance(asked, list) else []
        if commands:
            event['commands'] = commands
        if action == 'keyDown':
            # Enter (with Shift at most) types a line break; any other key goes in raw.
            if key == 'Enter' and not modifiers & ~8:
                event['text'] = event['unmodifiedText'] = '\r'
            else:
                event['type'] = 'rawKeyDown'
        await conn.call('Input.dispatchKeyEvent', event, session=session, timeout=5)

    async def _in_text(self, conn, session, tab, msg, modifiers) -> None:
        text = str(msg.get('text') or '')[:_TEXT_MAX]
        if text:
            await conn.call('Input.insertText', {'text': text}, session=session, timeout=5)

    async def _in_backspace(self, conn, session, tab, msg, modifiers) -> None:
        presses = _clamp_int(msg.get('count'), 1, _BACKSPACE_MAX)
        for _ in range(presses):
            for phase in ('rawKeyDown', 'keyUp'):
                event = {
                    'type': phase,
                    'key': 'Backspace',
                    'code': 'Backspace',
                    'windowsVirtualKeyCode': 8,
                    'nativeVirtualKeyCode': 8,
                }
                await conn.call('Input.dispatchKeyEvent', event, session=session, timeout=5)

    async def _tell_focus(self, tab: Tab) -> None:
        """Phones: after a tap, tell the dashboard whether a text field has focus, so it can bring
        up the keyboard."""
        if not self.running:
            return
        await asyncio.sleep(0.05)  # let the tap's focus change land first
        answer = await self._run.conn.call_quiet(
            'Runtime.evaluate',
            {'expression': _FOCUS_JS, 'returnByValue': True},
            session=tab.session,
            timeout=3,
        )
        editable = ((answer or {}).get('result') or {}).get('value')
        self._emit({'type': 'focus_editable', 'editable': bool(editable)})

    async def _dispatch_control(self, viewer: Viewer, kind: str, msg: dict) -> None:
        handler = self._ANY_TIME.get(kind)
        if handler:
            await getattr(self, handler)(viewer, msg)
            return
        if self._run is None:
            raise _not_running()
        handler = self._WHILE_RUNNING.get(kind)
        if handler:
            await getattr(self, handler)(viewer, msg, self._tabs.get(self._active))

    async def _do_ack(self, viewer: Viewer, msg: dict) -> None:
        await self._ack(msg.get('seq'))

    async def _do_pause(self, viewer: Viewer, msg: dict) -> None:
        """The dashboard went to the background: no frames, and the idle clock starts."""
        viewer.paused, self._unwatched_since = True, time.time()
        shown = self._tabs.get(self._active)
        if shown is not None and shown.casting:
            await self._end_stream(shown)

    async def _do_resume(self, viewer: Viewer, msg: dict) -> None:
        viewer.paused, self._unwatched_since = False, None
        if not self.running:
            # Stopped for idleness while hidden: start again and greet the viewer afresh.
            await self.ensure_started()
            self._welcome(viewer)
            return
        live = self._shown_live_tab()
        if live is not None:
            await self._begin_stream(live)

    async def _do_resize(self, viewer: Viewer, msg: dict) -> None:
        self._screen = {
            'w': msg.get('w'),
            'h': msg.get('h'),
            'dpr': msg.get('dpr') or 1,
            'phone': bool(msg.get('phone')),
        }
        self._ua_mode = 'mobile' if msg.get('mode') == 'mobile' else 'desktop'
        self._color_scheme = 'light' if msg.get('theme') == 'light' else 'dark'
        live = self._shown_live_tab()
        if live is not None:
            await self._emulate(live)
            await self._begin_stream(live)

    async def _do_start(self, viewer: Viewer, msg: dict) -> None:
        await self.ensure_started()
        self._welcome(viewer)

    async def _do_navigate(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        url = normalize_address(msg.get('url'), search_template())
        if not url:
            raise PanelError(
                'bad_url',
                localefmt.chu(
                    'Chỉ mở được địa chỉ web (http, https).',
                    'Only web addresses (http, https) can be opened.',
                ),
            )
        if tab is None:
            await self._open_tab(url)
        else:
            await self._go_to(tab, url)

    async def _do_history(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        if tab is None or not tab.session:
            return
        conn = self._run.conn
        history = await conn.call('Page.getNavigationHistory', session=tab.session)
        step = -1 if msg.get('type') == 'back' else 1
        position = history.get('currentIndex', 0) + step
        entries = history.get('entries') or []
        if 0 <= position < len(entries):
            entry_id = entries[position]['id']
            await conn.call(
                'Page.navigateToHistoryEntry', {'entryId': entry_id}, session=tab.session
            )

    async def _do_reload(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        if tab is None:
            return
        await self._bring_sign_in(tab.url)
        if tab.session and not tab.crashed:
            await self._run.conn.call('Page.reload', session=tab.session)
        else:
            await self._reopen_crashed(tab)

    async def _do_stop_loading(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        if tab is not None and tab.session:
            await self._run.conn.call_quiet('Page.stopLoading', session=tab.session)

    async def _do_tab_new(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        if len(self._tabs) >= max_tabs():
            raise PanelError('tab_limit', self._too_many_tabs_text())
        free_mb = mem_available_mb()
        if _low_memory(free_mb):
            raise PanelError(
                'low_memory',
                localefmt.chu(
                    f'Máy chỉ còn khoảng {free_mb} MB RAM trống, không mở thêm tab.',
                    f'Only about {free_mb} MB of RAM is free; no new tab.',
                ),
            )
        address = normalize_address(msg.get('url') or _BLANK, search_template())
        await self._open_tab(address or _BLANK)

    async def _do_tab_close(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        await self._request_close(str(msg.get('tab') or ''))

    async def _do_tab_switch(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        wanted = str(msg.get('tab') or '')
        if wanted != self._active and wanted in self._tabs:
            await self._show_tab(wanted)
            self._emit_tabs()

    async def _do_dialog_answer(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        entry = self._open_dialogs.pop(str(msg.get('id') or ''), None)
        if entry is None:
            return
        answer = {
            'accept': bool(msg.get('accept')),
            'promptText': str(msg.get('text') or '')[:_TEXT_MAX],
        }
        await self._run.conn.call_quiet('Page.handleJavaScriptDialog', answer, session=entry[1])

    async def _do_copy(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        if tab is None or not tab.session:
            return
        answer = await self._run.conn.call_quiet(
            'Runtime.evaluate',
            {'expression': _SELECTION_JS, 'returnByValue': True},
            session=tab.session,
        )
        picked = ((answer or {}).get('result') or {}).get('value') or ''
        viewer.send({'type': 'copy', 'text': str(picked)[:_COPY_MAX]})

    async def _do_open(self, viewer: Viewer, msg: dict, tab: Tab | None) -> None:
        await self.open_for_login(
            str(msg.get('url') or '')[:MAX_URL],
            str(msg.get('login_id') or ''),
            bool(msg.get('fresh')),
        )

    async def _go_to(self, page: Tab, url: str) -> None:
        await self._bring_sign_in(url)
        if page.sleeping:
            # A sleeper has no target yet: waking it opens the new address directly.
            page.url = url
            await self._revive(page)
            return
        if not page.session:
            return
        page.crashed = False
        # Page.navigate answers only once the site responds. Awaiting it here would queue the
        # viewer's packets (frame acks, Stop, tab switches, dialog answers) behind a slow site.
        navigation = asyncio.create_task(self._page_navigate(page.session, url))
        self._nav_tasks.add(navigation)
        navigation.add_done_callback(self._nav_tasks.discard)

    async def _page_navigate(self, session: str, url: str) -> None:
        browser = self._run
        if browser is None:
            return
        try:
            answer = await browser.conn.call('Page.navigate', {'url': url}, session=session)
        except CdpError:
            # The tab closed or the site never answered; the page's loading state says enough.
            return
        failure = str(answer.get('errorText') or '')
        if failure and failure != 'net::ERR_ABORTED':
            message = localefmt.chu(
                f'Không mở được trang ({failure}).', f'The page did not open ({failure}).'
            )
            self._emit({'type': 'notice', 'code': 'nav_error', 'message': message})

    async def _reopen_crashed(self, tab: Tab) -> None:
        """A tab whose renderer died: reopen its address in a fresh target at the same spot."""
        sleeper = Tab(
            id=self._next_parked_id(), url=tab.url or _BLANK, title=tab.title, sleeping=True
        )
        # Swap first, close afterwards, so the close event finds nothing left to drop.
        self._replace_in_strip(tab.id, sleeper.id, sleeper)
        self._page_sessions.pop(tab.session, None)  # '' is never a key: no check needed

        self._active = sleeper.id
        await self._run.conn.call_quiet(_CLOSE_TARGET, {'targetId': tab.id})
        await self._revive(sleeper)

    def _too_many_tabs_text(self) -> str:
        limit = max_tabs()
        return localefmt.chu(
            f'Đã đủ {limit} tab, đóng bớt rồi mở lại.',
            f'{limit} tabs are open, the most allowed. Close one, then try again.',
        )


_MOUSE_ACTIONS = {'down': 'mousePressed', 'up': 'mouseReleased', 'move': 'mouseMoved'}
_TOUCH_ACTIONS = {'start': 'touchStart', 'move': 'touchMove', 'end': 'touchEnd'}
_KEY_ACTIONS = {'down': 'keyDown', 'up': 'keyUp'}


def _is_move(msg: dict) -> bool:
    return msg.get('type') == 'mouse' and msg.get('kind') == 'move'


def _same_wheel(msg: dict, following: dict) -> bool:
    """Whether the next packet is one more wheel step with the same keys held."""
    return following.get('type') == 'wheel' and following.get('mods') == msg.get('mods')


def _add_wheel(msg: dict, following: dict) -> dict:
    """Both steps as one, at the place of the later."""
    total = {axis: _wheel_step(msg.get(axis)) + _wheel_step(following.get(axis)) for axis in ('dx', 'dy')}
    return {**following, **total}


def _can_encrypt() -> bool:
    try:
        import secrets_store

        available = secrets_store.encryption_available()
    except Exception:  # noqa: BLE001 - no key store means no saving of passwords
        available = False
    return bool(available)


def _clamp_int(value, low: int, high: int) -> int:
    """`value` as an int clamped to [low, high]; `low` when it is not a number."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):  # 1e999 in a packet parses as infinity
        return low
    return min(high, max(low, number))


def _pointer(value) -> float:
    """A pointer coordinate; ValueError for anything that is not a number in 0..20000."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError('coordinate') from None
    if number < 0 or number > 20000 or number != number:
        raise ValueError('coordinate out of range')
    return number


def _wheel_step(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(-5000.0, min(5000.0, number))


# Both page scripts start from the element that really holds focus, walking down through open
# shadow roots, so typing inside a web component is seen too.
_DEEP_FOCUS = """
  let el = document.activeElement;
  while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
"""

# Does that element take typing? A frame from another site answers only through its own session,
# so a focused <iframe> counts as "maybe" and the keyboard comes up.
_FOCUS_JS = (
    '(() => {'
    + _DEEP_FOCUS
    + """
  if (!el) return false;
  const tag = el.tagName;
  if (el.isContentEditable || tag === 'TEXTAREA' || tag === 'IFRAME') return true;
  if (tag !== 'INPUT') return false;
  const notText = ['button', 'checkbox', 'radio', 'submit', 'reset', 'file', 'image', 'range',
                   'color', 'hidden'];
  return !notText.includes((el.type || 'text').toLowerCase());
})()"""
)

# The owner's selection: the selected part of a text field (never a password field), else whatever
# is selected on the page.
_SELECTION_JS = (
    '(() => {'
    + _DEEP_FOCUS
    + """
  const field = el && (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT');
  if (field && (el.type || '').toLowerCase() !== 'password' && typeof el.selectionStart === 'number'
      && el.selectionEnd > el.selectionStart) {
    return el.value.slice(el.selectionStart, el.selectionEnd);
  }
  return String(window.getSelection() || '');
})()"""
)


# Every localStorage item of the page's origin, as [name, value] pairs.
_STORAGE_READ_JS = 'JSON.stringify(Object.entries(localStorage))'

PANEL: BrowserPanel | None = None


def current() -> BrowserPanel | None:
    return PANEL
