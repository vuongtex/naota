"""The real shell behind the dashboard's Code tab.

Most Naota installs live on a VPS, and the owner still needs a shell there for small chores:
pull new code, read a log, run `agy` to sign in to Antigravity, install a CLI. The Code tab puts
that shell inside the dashboard so no separate SSH window is needed.

This is an operating-system pseudo-terminal, not a text box that guesses what a program wants to
draw (that earlier fake terminal was removed). So full-screen programs, colours, key prompts and
Ctrl-C behave exactly as they do over SSH.

Two modes, and the UI says which one is running:
- pty (Linux, macOS, Docker): a full pseudo-terminal. The shell owns its controlling terminal,
  so Ctrl-C stops the running command and leaves the shell alive.
- ong, a plain pipe (Windows): Python ships no `pty` module there, and ConPTY would need a large
  ctypes block around STARTUPINFOEX that `subprocess` gives no hook for. The user types a whole
  line, presses Enter and gets the output back. No Tab completion, no vim. The dashboard tells
  the user this up front instead of letting Tab look broken.

Security: this runs arbitrary commands on the host, the strongest power the dashboard has.
The WebSocket demands the same login session as `/ws` (an API token is not enough, the shell is
for a signed-in browser only), `NAOTA_TERMINAL=0` removes the feature, and at most `MAX_PHIEN`
sessions are open at once. The shell inherits the server environment, API keys from .env
included, like any other shell the owner opens; worth knowing.

Sessions outlive the browser tab: leaving the page drops the WebSocket, and a shell dying with it
would kill an `npm install` the moment the user clicks elsewhere. So sessions live in the store
below and a WebSocket is only a viewer. The shell keeps running while nobody watches, a returning
viewer is re-attached and gets the saved screen, and a session nobody watches for `REAP_GIAY`
seconds is closed."""

from __future__ import annotations

import asyncio
import codecs
import contextlib
import os
import queue
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import winproc
import localefmt

IS_WINDOWS = os.name == 'nt'

# The pty helpers exist on POSIX only. On Windows `fcntl` is missing, the import stops there and
# the pipe mode is used.
CO_PTY = False
with contextlib.suppress(ImportError):
    import fcntl
    import pty
    import struct
    import termios

    CO_PTY = not IS_WINDOWS

# Characters of output kept to repaint the screen for a returning viewer. 200k is a few thousand
# lines: enough to keep context, small enough never to become a memory leak.
MAN_TOI_DA = 200 * 1000
# Open sessions at once. One person never needs more; the cap stops a client stuck in a loop.
MAX_PHIEN = 4
# A session nobody has watched for this many seconds gets its shell closed.
REAP_GIAY = 1800
# Packets queued for one viewer. When full, the oldest packet is dropped.
VIEWER_QUEUE_LIMIT = 4000
# Writes queued for the shell. Reaching this means the shell is not reading its stdin.
INPUT_QUEUE_LIMIT = 2000
# Bytes taken from the shell per read.
READ_CHUNK = 64 * 1024
# Size limits for the terminal window, as (smallest, largest, value when the client sends junk).
COLS_RANGE = (20, 500, 80)
ROWS_RANGE = (5, 200, 24)

_OFF_WORDS = frozenset({'0', 'off', 'false', 'no'})
_ON_WORDS = frozenset({'1', 'on', 'true', 'yes'})


def _env_word(name: str) -> str:
    return str(os.getenv(name, '')).strip()


def bat():
    """Whether the terminal feature is on. NAOTA_TERMINAL set to 0/off/false/no turns it off."""
    return _env_word('NAOTA_TERMINAL').lower() not in _OFF_WORDS


def _first_on_path(names) -> str | None:
    found = (shutil.which(name) for name in names)
    return next((path for path in found if path), None)


def shell_argv():
    """Command line of the shell to start. NAOTA_TERMINAL_SHELL wins; otherwise the OS default."""
    override = _env_word('NAOTA_TERMINAL_SHELL')
    if override:
        return [override]
    if IS_WINDOWS:
        return [_first_on_path(('powershell.exe', 'cmd.exe')) or 'cmd.exe']
    # No -i flag on purpose: bash and zsh see the pty and turn interactive by themselves, while a
    # shell that does not know -i (dash) would fail on its very first line.
    login_shell = _env_word('SHELL')
    if login_shell and Path(login_shell).exists():
        return [login_shell]
    return [_first_on_path(('bash', 'sh')) or '/bin/sh']


def _khong_co_trinh_duyet():
    """True when the host cannot show a browser to the person using the dashboard.

    This picks the OAuth flow every CLI in the Code tab will use (see `_env`).
    NAOTA_TERMINAL_REMOTE=1/0 forces the answer for unusual setups (X11 forwarding, a desktop
    running Docker with a shared screen). Windows and macOS run Naota on the user's own machine,
    so the browser is right there. On Linux a DISPLAY or WAYLAND_DISPLAY means a desktop;
    without one this is a VPS or a container, even a container on the user's Mac, because the
    browser sits outside it while the CLI sits inside."""
    forced = _env_word('NAOTA_TERMINAL_REMOTE').lower()
    if forced in _ON_WORDS or forced in _OFF_WORDS:
        return forced in _ON_WORDS
    own_machine = IS_WINDOWS or sys.platform == 'darwin'
    return not (own_machine or os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'))


def _patched_path(current: str) -> str:
    """PATH with the usual per-user install folders added in front when they exist.

    A server started by systemd or Docker gets a short PATH that lacks ~/.local/bin, which is
    exactly where official installers drop binaries such as agy and uv. Users installed agy,
    typed `agy` in this terminal, got "command not found" and could not sign in. Only folders
    that exist and are missing are added; nothing else about PATH changes."""
    entries = [part for part in (current or '').split(os.pathsep) if part]
    user_home = Path.home()
    folders = [user_home / '.local' / 'bin', user_home / '.antigravity' / 'bin']
    if IS_WINDOWS:
        # The Windows installer of Antigravity puts agy under %LOCALAPPDATA%\Programs.
        folders.append(Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'antigravity')
    for folder in folders:
        if folder.is_dir() and str(folder) not in entries:
            entries.insert(0, str(folder))
    return os.pathsep.join(entries)


def _env(extra=None) -> dict:
    env = {**os.environ, 'TERM': 'xterm-256color'}
    # TERM above tells programs this terminal does colour and cursor movement.
    env.setdefault('COLORTERM', 'truecolor')
    # Containers often leave LANG unset, and then `ls` in a Vietnamese brain prints question
    # marks. Only a default: a machine with its own locale keeps it. Windows has no LANG.
    if not IS_WINDOWS:
        env.setdefault('LANG', 'C.UTF-8')
    # Lets scripts see they run inside Naota's terminal (for example to skip a self-update).
    env['NAOTA_IN_TERMINAL'] = '1'
    with contextlib.suppress(Exception):
        env['PATH'] = _patched_path(env.get('PATH', ''))
    # OAuth sign-in from the Code tab: tell the CLI the user sits at another machine.
    #   Seen in the field with Naota in Docker and the browser on a Mac: `agy` printed a Google
    # link and then hung, with nowhere to paste the code back. The keyboard was fine; `agy`
    # chooses its sign-in flow from the environment. With SSH_CONNECTION set it assumes a
    # remote user, prints the link and waits for the callback URL to be pasted. Without it, it
    # assumes a local browser, listens on localhost:<port>/oauth-callback and asks nothing.
    # This pty has no SSH variables, so it always took the second path, Google redirected to
    # the Mac's own localhost where nobody listened, and the code never arrived. Every CLI with
    # a loopback login has the same problem on a headless host.
    #   Set only when no browser is reachable, and never over a real SSH session. SSH_TTY is
    # left alone on purpose: it holds a tty path, and a made-up path does more harm than none.
    if _khong_co_trinh_duyet() and not env.get('SSH_CONNECTION'):
        # Real format is "<client ip> <client port> <server ip> <server port>". Naota cannot
        # know the browser's address (a proxy may sit in front) and the CLIs only test that the
        # variable exists, so loopback values in the right shape are enough.
        env['SSH_CONNECTION'] = '127.0.0.1 0 127.0.0.1 22'
        env.setdefault('SSH_CLIENT', '127.0.0.1 0 22')
    for key, value in (extra or {}).items():
        if value is not None:
            env[key] = str(value)
    return env


def che_do():
    return 'pty' if CO_PTY else 'ong'


def _startup_command() -> str:
    """A line typed into the shell right after it starts. Empty everywhere except Windows.

    Windows consoles print in the machine's OEM code page (cp1258 or cp437 on Vietnamese
    systems) while this module decodes UTF-8, so every accented line would reach the browser
    garbled, quietly, and for Naota's main audience. One command fixes it.

    Not tried on real Windows from here. If some PowerShell rejects the line, the user sees one
    error at the top and everything else works: a visible failure, which is the better trade."""
    if IS_WINDOWS:
        program = Path(shell_argv()[0]).name.lower()
        if 'powershell' in program or 'pwsh' in program:
            utf8 = '[Text.Encoding]::UTF8'
            return f'[Console]::OutputEncoding={utf8}; $OutputEncoding={utf8}'
        if 'cmd' in program:
            return 'chcp 65001 > nul'
    return ''


# Run by a fresh interpreter right after exec, in the new session: adopt the pty on fd 0 as the
# controlling terminal (without it Ctrl-C cannot stop the running command), then become the
# shell. A shell that cannot start prints one plain line instead of a traceback.
_CTTY_HELPER = (
    'import fcntl, os, sys, termios\n'
    'try:\n'
    '    fcntl.ioctl(0, termios.TIOCSCTTY, 0)\n'
    'except OSError:\n'
    '    pass\n'
    'try:\n'
    '    os.execvp(sys.argv[1], sys.argv[1:])\n'
    'except OSError as err:\n'
    '    os.write(2, f"{sys.argv[1]}: {err.strerror}\\r\\n".encode())\n'
    '    os._exit(127)\n'
)


def _pty_argv(argv) -> list:
    """`argv` behind the controlling-tty helper; `argv` alone when no interpreter is at hand.

    `-I -S` keeps the helper quick and immune to PYTHON* variables and stray site packages."""
    python = sys.executable
    if not python or not os.path.isfile(python):
        return list(argv)
    return [python, '-I', '-S', '-c', _CTTY_HELPER, *argv]


class Phien:
    """One terminal session: the shell process, its reader and writer threads, the saved screen.

    Reading happens on a thread rather than `loop.add_reader` because the Windows pipe mode
    reads from a pipe, which add_reader does not accept on Windows. One thread per session, and
    at most four sessions, is cheaper than keeping two different read paths per OS."""

    def __init__(self, sid, cwd, cols, rows, loop, extra_env=None):
        self.id, self.cwd = sid, str(cwd)
        # Extra variables for the shell, e.g. NAOTA_BRAIN pointing at the selected brain.
        self.extra_env = dict(extra_env or {})
        self.cols = _clamp_int(cols, *COLS_RANGE)
        self.rows = _clamp_int(rows, *ROWS_RANGE)
        self.che_do = che_do()
        self.created_at = time.time()
        # When the last viewer left; 0 while somebody is watching.
        self.roi_luc = 0.0
        # Exit code of the shell, None while it runs.
        self.ma_thoat = None
        self.screen = ''
        self.argv = shell_argv()
        # The server's event loop: viewer queues live there, so the reader thread posts to it.
        self._event_loop = loop
        self._viewers = []
        self._decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        # Master end of the pty; -1 in pipe mode and once closed.
        self._fd = -1
        # Whoever takes the fd under this lock closes it; nobody closes it twice.
        self._fd_lock = threading.Lock()
        self._go_doi = queue.Queue(maxsize=INPUT_QUEUE_LIMIT)
        self.proc = self._doc_thread = self._go_thread = None
        self._start()

    # ---- starting the shell ----
    def _spawn_pty(self, env: dict) -> subprocess.Popen:
        master_fd, slave_fd = pty.openpty()
        # The slave end becomes the shell's stdin, stdout and stderr all at once.
        stdio = {name: slave_fd for name in ('stdin', 'stdout', 'stderr')}
        # No preexec_fn: Python code between fork and exec can wait forever on a lock another
        # server thread held at fork time, and Popen waits with it, freezing the whole server.
        # setsid() is done in C (start_new_session); the controlling tty is taken after exec, by
        # a small helper that then becomes the shell (see `_pty_argv`).
        try:
            child = subprocess.Popen(
                _pty_argv(self.argv),
                cwd=self.cwd,
                env=env,
                start_new_session=True,
                close_fds=True,
                **stdio,
                **winproc.kwargs_no_window(),
            )
        except BaseException:
            os.close(master_fd)
            os.close(slave_fd)
            raise
        # Only the master end stays open on the server side.
        os.close(slave_fd)
        # Non-blocking master: no read or write on it may ever sleep inside the kernel. The flag
        # belongs to the file description, so it covers the reader and the writer thread alike;
        # both wait in select() instead (_read_loop, _write_loop). This matters: Linux does
        # not wake a write sleeping on a full slave input buffer even after the shell dies and
        # the fd is closed, so that thread would hang forever (a test reproduced it).
        os.set_blocking(master_fd, False)
        self._fd = master_fd
        return child

    def _spawn_pipe(self, env: dict) -> subprocess.Popen:
        # Windows has no pty, so plain pipes. stderr goes into stdout to keep lines in the order
        # a real console shows them; bufsize=0 so output appears at once.
        #   creationflags is passed only on Windows: POSIX raises ValueError for it, and this
        # branch is also exercised on Linux by tests forcing CO_PTY=False, since nobody can try
        # it by hand there. CREATE_NEW_PROCESS_GROUP is what lets us send Ctrl-Break later.
        options = {
            'stdin': subprocess.PIPE,
            'stdout': subprocess.PIPE,
            'stderr': subprocess.STDOUT,
            'bufsize': 0,
            'close_fds': True,
            # POSIX: its own group, so closing the session never touches the server's group.
            'start_new_session': True,
        }
        # Zero is the one value POSIX accepts.
        flags = winproc.no_window() | winproc.CREATE_NEW_PROCESS_GROUP if IS_WINDOWS else 0
        return subprocess.Popen(self.argv, cwd=self.cwd, env=env, creationflags=flags, **options)

    def _launch_thread(self, work, label: str) -> threading.Thread:
        worker = threading.Thread(target=work, name=f'{label}-{self.id[:6]}', daemon=True)
        worker.start()
        return worker

    def _start(self):
        shell_env = _env(self.extra_env)
        spawn = self._spawn_pty if CO_PTY else self._spawn_pipe
        self.proc = spawn(shell_env)
        # A no-op in pipe mode, which has no window size.
        self._apply_size(self.cols, self.rows)
        self._doc_thread = self._launch_thread(self._read_loop, 'term')
        self._go_thread = self._launch_thread(self._write_loop, 'term-go')
        setup = _startup_command()
        if setup:
            self.go(setup + '\n')

    # ---- state ----
    def song(self):
        return self.proc is not None and self.proc.poll() is None

    def viewer_count(self) -> int:
        return len(self._viewers)

    def summary(self) -> dict:
        """One row of the session list the Code tab shows."""
        return {
            'id': self.id,
            'cwd': self.cwd,
            'che_do': self.che_do,
            'song': self.song(),
            'nguoi_xem': self.viewer_count(),
            'tao_luc': self.created_at,
            'ma_thoat': self.ma_thoat,
        }

    # ---- output from the shell ----
    def _output_fd(self) -> int:
        """The fd the reader thread reads: the pty master, or the pipe's stdout; -1 for none."""
        if not CO_PTY:
            stream = self.proc.stdout if self.proc else None
            return stream.fileno() if stream else -1
        return self._fd

    def _collect_exit_code(self) -> int:
        # Polled here on the reader thread, never on the loop: a shell can close its output a
        # moment before it really exits, and waiting for that on the loop froze the whole
        # server for a second.
        #   poll() in a loop, not wait(timeout=1): when the session is being closed, the killer
        # thread is inside wait() on the same process, and two wait() calls race for a lock in
        # Popen. The loser raises TimeoutExpired although the process is dead, and the exit
        # code came out as a wrong -1 every few test runs. poll() takes no such lock and sees
        # returncode as soon as the other side has reaped it.
        for _attempt in range(20):
            code = self.proc.poll() if self.proc is not None else None
            if code is not None:
                return code
            time.sleep(0.05)
        return -1

    @staticmethod
    def _wait_readable(fd: int) -> bool:
        """Sleep in select until `fd` has data or hangs up; False when the fd is already gone."""
        try:
            select.select([fd], [], [], 30)
        except (OSError, ValueError):
            return False
        return True

    def _read_chunk(self, fd: int):
        """Next bytes from the shell, b'' at the end, None when only a wait was needed."""
        try:
            return os.read(fd, READ_CHUNK)
        except BlockingIOError:
            # The master is non-blocking (for the writer's sake, see _spawn_pty). With nothing
            # to read yet, wait in select and let the caller try again. A dead shell makes the
            # fd readable (hang-up), so this wakes on time; the timeout only covers an fd closed
            # behind select's back.
            return None if self._wait_readable(fd) else b''
        except (OSError, ValueError):
            # The shell exited and the master is closed or returns EIO.
            return b''

    def _read_loop(self):
        """The reader thread: shell output to the viewers until the end, then the exit code."""
        fd = self._output_fd()
        chunk = None
        while fd >= 0 and chunk != b'':
            chunk = self._read_chunk(fd)
            text = self._decoder.decode(chunk) if chunk else ''
            if text and not self._to_loop(self._publish, text):
                # The loop is already closed: the server is shutting down.
                fd = -1
        self._to_loop(self._het, self._collect_exit_code())

    def _to_loop(self, callback, argument) -> bool:
        """Run callback(argument) on the event loop; False once that loop has closed."""
        # Asyncio queues belong to the loop, so work from this thread is handed over to it.
        handed = False
        with contextlib.suppress(RuntimeError):
            self._event_loop.call_soon_threadsafe(callback, argument)
            handed = True
        return handed

    def _publish(self, text: str):
        self.screen = _cat_dem(self.screen + text)
        packet = {'type': 'out', 'data': text}
        for viewer in list(self._viewers):
            _day(viewer, dict(packet))

    def _het(self, ma=-1):
        # The first exit code reported wins.
        self.ma_thoat = ma if self.ma_thoat is None else self.ma_thoat
        for viewer in list(self._viewers):
            _day(viewer, {'type': 'exit', 'code': self.ma_thoat})
        self._dong_fd()

    # ---- input to the shell ----
    def go(self, data):
        """Take keystrokes or pasted text from the browser. Only queues them, never writes.

        Writing to the pty master right here, on the event loop, blocks once the slave input
        buffer is full and the foreground program is not reading stdin; pasting several lines
        into a busy command is enough, and the whole loop then waits for that program. All real
        writes happen on the _write_loop thread, and since the master is non-blocking even that
        thread never sleeps in the kernel; it waits in a bounded select that always returns
        once the session closes.

        When the queue is full the shell is ignoring stdin while the user keeps typing, and the
        NEW packet is dropped, unlike _day which drops the oldest: losing a slice out of the
        middle of input would turn a half-typed command into a different command."""
        if data and self.song():
            with contextlib.suppress(queue.Full):
                self._go_doi.put_nowait(data.encode('utf-8', 'ignore'))

    def _write_pty(self, fd: int, payload: bytes) -> bool:
        """Push one packet into the master. False means the session closed under us."""
        # _dong_fd clears _fd before closing, so as long as it still holds our number the fd
        # has not been handed to anything else.
        while payload and fd == self._fd:
            try:
                written = os.write(fd, payload)
            except BlockingIOError:
                # The slave input buffer is full. Wait a moment for room, so a closed session
                # is noticed soon and the loop ends.
                select.select([], [fd], [], 0.2)
            else:
                payload = payload[written:]
        return not payload

    def _write_pipe(self, payload: bytes) -> bool:
        stdin = self.proc.stdin if self.proc else None
        if stdin:
            stdin.write(payload)
            stdin.flush()
        return bool(stdin)

    def _write_loop(self):
        """The session's own writer thread: drains the queue into the shell.

        With a non-blocking master, os.write either takes what fits or raises BlockingIOError;
        it never sleeps in the kernel. That matters because Linux does not wake a write sleeping
        on the master even when the shell dies and the fd closes, so a blocking writer would
        leak one stuck thread for every big paste into a busy command followed by a close.
        The thread ends on a None sentinel (from _release_writer), on a write or select error,
        or when it finds self._fd cleared between two waits.

        The pipe branch (Windows) keeps blocking writes: closing the read end wakes a pipe
        writer with EPIPE/BrokenPipeError, so there is no forever-stuck case there."""
        # Read once; _dong_fd sets self._fd to -1 on close.
        fd = self._fd
        while (payload := self._go_doi.get()) is not None:
            try:
                sent = self._write_pty(fd, payload) if CO_PTY else self._write_pipe(payload)
            except (OSError, ValueError, BrokenPipeError):
                sent = False
            if not sent:
                return

    def _release_writer(self):
        """Wake the writer thread so it exits. If the queue is full, throw pending input away:
        the session is closing and that text has nowhere to go."""
        queued = False
        while not queued:
            with contextlib.suppress(queue.Full):
                self._go_doi.put_nowait(None)
                queued = True
            if not queued:
                # Make room; if the writer emptied the queue meanwhile, the next try gets in.
                with contextlib.suppress(queue.Empty):
                    self._go_doi.get_nowait()

    def ngat(self):
        """Ctrl-C. In pty mode the \\x03 byte already travels through go(); this path is for the
        pipe mode, where no tty driver turns the key into a signal."""
        if not self.song():
            return
        with contextlib.suppress(Exception):
            if CO_PTY:
                self.go('\x03')
            else:
                # Ctrl-Break for the Windows process group; SIGINT for pipe mode on POSIX,
                # which only happens under tests.
                windows_break = getattr(signal, 'CTRL_BREAK_EVENT', None)
                self.proc.send_signal(windows_break if IS_WINDOWS else signal.SIGINT)

    def doi_co(self, cols, rows):
        """Resize the terminal; a value the client got wrong keeps the current size."""
        self.cols = _clamp_int(cols, COLS_RANGE[0], COLS_RANGE[1], self.cols)
        self.rows = _clamp_int(rows, ROWS_RANGE[0], ROWS_RANGE[1], self.rows)
        self._apply_size(self.cols, self.rows)

    def _apply_size(self, cols, rows):
        # Only a pty has a window size to report; pipe mode skips this.
        if not (CO_PTY and self._fd >= 0):
            return
        winsize = struct.pack('HHHH', rows, cols, 0, 0)
        with contextlib.suppress(OSError):
            fcntl.ioctl(self._fd, termios.TIOCSWINSZ, winsize)

    # ---- viewers ----
    def gan(self):
        """Attach a viewer. Its queue already holds the saved screen for an instant repaint."""
        viewer = asyncio.Queue(maxsize=VIEWER_QUEUE_LIMIT)
        self._viewers.append(viewer)
        self.roi_luc = 0.0
        if self.screen:
            viewer.put_nowait({'type': 'out', 'data': self.screen})
        finished = not self.song()
        if finished:
            viewer.put_nowait({'type': 'exit', 'code': self.ma_thoat})
        return viewer

    def go_ra(self, q):
        """Detach a viewer; when it was the last one, start the unwatched clock."""
        with contextlib.suppress(ValueError):
            self._viewers.remove(q)
        if self._viewers:
            return
        self.roi_luc = time.time()

    # ---- closing ----
    def dong(self):
        """Close the shell: kill the process first, close the fd after, all off the loop.

        The order is what prevents a hang seen in the field. The old code closed the master on
        the event loop while the reader thread sat in os.read on the same fd. On macOS, close()
        on an fd with a read in progress waits for that read, which waited for a silent shell:
        the loop froze for good and the server ignored SIGTERM (uvloop handles signals through
        loop callbacks). Killing the shell first makes the read fail with EIO, so close has
        nothing to wait for; and if something still hangs (a grandchild that called setsid and
        holds the slave), only this background thread is stuck, never the loop."""
        threading.Thread(target=self._kill_then_close, args=(self.proc,), daemon=True).start()

    def _kill_then_close(self, proc):
        if proc is not None and proc.poll() is None:
            self._kill(proc)
        self._dong_fd()

    def _leads_own_group(self, proc) -> bool:
        """Whether the shell leads a process group of its own.

        Asked before every killpg, and it earns its place: while testing the pipe branch on
        Linux, killpg sent SIGHUP to the caller's own group and took the whole test run down.
        In real Naota the POSIX branch always calls setsid, but a wrong "cannot happen" here
        would kill the server, so a check beats trust."""
        # Windows has no getpgid (AttributeError); a process already gone raises OSError.
        with contextlib.suppress(AttributeError, OSError):
            return os.getpgid(proc.pid) == proc.pid
        return False

    def _kill(self, proc):
        # Kill the whole group when possible: setsid gave the shell its own group, which also
        # holds whatever it started (npm, python...). Killing only the shell leaves orphans.
        whole_group = not IS_WINDOWS and self._leads_own_group(proc)

        def send(signal_name, fallback) -> bool:
            """Deliver one signal; False when the process is already gone."""
            try:
                if whole_group:
                    # Looked up by name on this path only: Windows has no SIGHUP or SIGKILL.
                    os.killpg(proc.pid, getattr(signal, signal_name))
                else:
                    fallback()
            except (ProcessLookupError, OSError):
                return False
            return True

        if not send('SIGHUP', proc.terminate):
            return
        try:
            proc.wait(timeout=3)
        except Exception:
            # Still alive after three seconds of SIGHUP: no more asking.
            send('SIGKILL', proc.kill)

    def _dong_fd(self):
        # Two paths end here: the killer thread from dong(), and _het() on the loop when the
        # shell exits by itself. Take-and-clear under the lock so exactly one side closes: a
        # second close on the same number, after the OS reused it, would shut someone else's fd.
        with self._fd_lock:
            taken, self._fd = self._fd, -1
        if taken > -1:
            with contextlib.suppress(OSError):
                os.close(taken)
        # Every close path passes here, so the writer thread is released here too.
        self._release_writer()


# How often the store looks for dead or abandoned sessions while any are open.
_SWEEP_EVERY_S = 60


class Kho:
    """All open sessions. The server shares one instance, `KHO` below."""

    def __init__(self):
        self._phien = {}
        self._sweeper = None
        # Sessions being started in a worker thread right now; they count toward MAX_PHIEN.
        self._opening = 0

    def danh_sach(self):
        return [session.summary() for session in self._phien.values()]

    def lay(self, sid):
        return self._phien.get(sid or '')

    def _cap_message(self, alive: int) -> str:
        return localefmt.chu(
            f'Đang mở {alive} phiên terminal rồi (tối đa {MAX_PHIEN}). '
            'Đóng bớt một phiên rồi thử lại.',
            f'{alive} terminal sessions are already open (max {MAX_PHIEN}). '
            'Close one and try again.',
        )

    def _live_count(self) -> int:
        return sum(1 for session in self._phien.values() if session.song())

    def mo(self, sid, cwd, cols, rows, loop, extra_env=None):
        """Re-attach to session `sid` while it lives, otherwise open a new one.

        Raises RuntimeError at the session cap; the caller shows that message instead of
        quietly opening more."""
        self.don()
        current = self.lay(sid)
        if current is not None:
            if current.song():
                current.doi_co(cols, rows)
                return current
            self._drop(current)
        self._check_cap()
        session = Phien(uuid.uuid4().hex[:12], cwd, cols, rows, loop, extra_env=extra_env)
        self._register(session, loop)
        return session

    async def open_async(self, sid, cwd, cols, rows, loop, extra_env=None):
        """`mo` for the WebSocket handler: the shell starts in a worker thread.

        Starting a process means fork and exec. However they are done, a slow or stuck one must
        cost only the person opening the terminal a wait, never every other request (customer
        bots included) the event loop serves. The store itself is only touched on the loop."""
        self.don()
        current = self.lay(sid)
        if current is not None:
            if current.song():
                current.doi_co(cols, rows)
                return current
            self._drop(current)
        self._check_cap()
        self._opening += 1
        try:
            session = await asyncio.to_thread(
                Phien, uuid.uuid4().hex[:12], cwd, cols, rows, loop, extra_env
            )
        finally:
            self._opening -= 1
        self._register(session, loop)
        return session

    def _check_cap(self):
        alive = self._live_count() + self._opening
        if alive >= MAX_PHIEN:
            raise RuntimeError(self._cap_message(alive))

    def _register(self, session, loop):
        self._phien[session.id] = session
        self._ensure_sweeper(loop)

    def dong(self, sid):
        session = self.lay(sid)
        if not session:
            return False
        self._drop(session)
        return True

    def dong_het(self):
        for session in list(self._phien.values()):
            self._drop(session)

    def don(self):
        """Drop sessions whose shell died and sessions nobody watched for too long."""
        for session in list(self._phien.values()):
            abandoned = not session.song() and not session.viewer_count()
            unwatched_since = session.roi_luc
            stale = unwatched_since and time.time() - unwatched_since > REAP_GIAY
            if abandoned or stale:
                self._drop(session)

    def _drop(self, session):
        self._phien.pop(session.id, None)
        session.dong()

    def _ensure_sweeper(self, loop):
        if self._sweeper is not None and not self._sweeper.done():
            return
        # No running loop to hold the task (RuntimeError): then there is simply no sweeper.
        self._sweeper = None
        with contextlib.suppress(RuntimeError):
            self._sweeper = loop.create_task(self._sweep_forever())

    async def _sweep_forever(self):
        while self._phien:
            await asyncio.sleep(_SWEEP_EVERY_S)
            with contextlib.suppress(Exception):
                self.don()
        self._sweeper = None


KHO = Kho()


def trang_thai(cwd):
    """Payload of GET /terminal/status: enough for the UI to tell the truth about the mode."""
    command = shell_argv()
    return {
        'bat': bat(),
        'che_do': che_do(),
        'shell': Path(command[0]).name if command else '',
        'cwd': str(cwd),
        'phien': KHO.danh_sach(),
        'max_phien': MAX_PHIEN,
        'reap_phut': REAP_GIAY // 60,
    }


# ---- small helpers ----
def _clamp_int(value, low: int, high: int, fallback: int) -> int:
    """int(value) kept within [low, high], or `fallback` when it is not a number."""
    with contextlib.suppress(ValueError, TypeError):
        return min(high, max(low, int(value)))
    return fallback


def _cat_dem(text):
    """Keep the tail of the screen within MAN_TOI_DA, starting at a line boundary.

    Cutting through an ANSI escape sequence would paint junk like `[38;5;` on the next repaint.
    Moving forward to the next newline (when one is close) avoids that in practice."""
    if len(text) <= MAN_TOI_DA:
        return text
    tail = text[-MAN_TOI_DA:]
    cut = tail.find('\n')
    # Only a newline within the first 4 KiB is worth losing that much screen for.
    return tail[cut + 1 :] if -1 < cut < 4096 else tail


def _day(viewer, packet):
    """Give a packet to a viewer; when its queue is full, drop the OLDEST packet.

    A slow viewer (frozen tab, poor network) must never stall the shell; losing a few old lines
    is better than freezing the whole session."""
    try:
        viewer.put_nowait(packet)
    except asyncio.QueueFull:
        with contextlib.suppress(Exception):
            viewer.get_nowait()
            viewer.put_nowait(packet)
