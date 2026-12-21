"""Opening the Code tab terminal can never freeze the whole server.

    python tests/run.py terminal_no_server_hang      (offline, POSIX parts skip on Windows)

The old shell start ran Python code (`preexec_fn`) in the child between fork and exec. CPython
then also runs every `os.register_at_fork` hook there. If another server thread held a lock at
the moment of fork, the child waited for that lock forever, and `Popen` in the parent waited for
the child. It ran on the event loop, so every request stopped: the dashboard, the customer bots,
the webhooks. Nothing in the log, the process still "running".

What is guarded here:
1. No server code passes `preexec_fn` at all, so the same trap cannot come back elsewhere.
2. The fork lock probe: a held lock plus an at-fork hook that needs it, in a separate process
   with a time limit. The shell still starts.
3. The shell still owns its terminal (Ctrl-C keeps working) without `preexec_fn`.
4. A shell that cannot start prints one plain line, not a traceback.
5. The WebSocket path starts the shell in a worker thread: the loop keeps ticking during a slow
   start, and shells still being started count toward the session cap.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - importing _paths puts server/ on sys.path
import asyncio
import os
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import terminal  # noqa: E402

failed_names = []


def check(name, cond, detail=''):
    shown = f'  [{detail}]' if detail and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + shown)
    if not cond:
        failed_names.append(name)


# ---------------------------------------------------------------- 1. no preexec_fn anywhere
def check_no_preexec_fn():
    pattern = re.compile(r'preexec_fn\s*=')
    offenders = []
    for folder in (Path(SERVER), Path(ROOT) / 'system' / 'plugins'):
        for path in folder.rglob('*.py'):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                code = line.split('#', 1)[0]
                if pattern.search(code):
                    offenders.append(f'{path.name}:{number}')
    check('no server code starts a process with preexec_fn', not offenders, offenders)


# ---------------------------------------------------------------- 2. the fork lock probe
_PROBE = textwrap.dedent(
    """
    import asyncio, os, sys, threading, time
    sys.path.insert(0, {server!r})
    import terminal

    held = threading.Lock()
    ready = threading.Event()

    def hold_forever():
        held.acquire()
        ready.set()
        time.sleep(60)

    threading.Thread(target=hold_forever, daemon=True).start()
    ready.wait()
    # A hook like the ones logging and other libraries install: it needs a lock in the child.
    os.register_at_fork(after_in_child=lambda: held.acquire())

    async def main():
        session = terminal.Phien('probe', '/tmp', 80, 24, asyncio.get_running_loop())
        print('STARTED', session.song(), flush=True)
        session.dong()

    asyncio.run(main())
    os._exit(0)
    """
)


def check_fork_lock_probe():
    script = _PROBE.format(server=str(SERVER))
    try:
        done = subprocess.run(
            [sys.executable, '-c', script], capture_output=True, text=True, timeout=30
        )
        output, code = done.stdout + done.stderr, done.returncode
    except subprocess.TimeoutExpired:
        output, code = 'timed out: the shell start hung on the held lock', None
    check(
        'a lock held at fork time does not hang the shell start',
        code == 0 and 'STARTED True' in output,
        f'exit {code}: {output[-300:]}',
    )


# ---------------------------------------------------------------- 3 and 4. the tty helper
async def check_controlling_tty():
    loop = asyncio.get_running_loop()
    session = terminal.Phien('ctty', '/tmp', 80, 24, loop)
    feed = session.gan()
    try:
        session.go('exec 3</dev/tty && echo CTTY_$((20+22))\n')
        text = ''
        deadline = time.time() + 8
        while time.time() < deadline and 'CTTY_42' not in text:
            try:
                packet = await asyncio.wait_for(feed.get(), timeout=0.4)
            except asyncio.TimeoutError:
                continue
            if packet.get('type') == 'out':
                text += packet['data']
        check('the shell still owns its terminal (/dev/tty opens)', 'CTTY_42' in text, text[-200:])
        check('the shell leads its own session', os.getsid(session.proc.pid) == session.proc.pid)
    finally:
        session.go_ra(feed)
        session.dong()


def check_missing_shell():
    argv = terminal._pty_argv(['/no/such/shell-xyz'])
    check('the shell runs behind the tty helper', argv[0] == sys.executable and '-c' in argv)
    done = subprocess.run(argv, capture_output=True, text=True, timeout=20, start_new_session=True)
    check('a missing shell exits with 127', done.returncode == 127, done.returncode)
    check(
        'a missing shell says so in one line',
        'shell-xyz' in done.stderr and 'Traceback' not in done.stderr,
        done.stderr,
    )


# ---------------------------------------------------------------- 5. off the event loop
class _SlowSession:
    """Stands in for Phien: takes a while to start, like a fork on a busy machine."""

    def __init__(self, sid, cwd, cols, rows, loop, extra_env=None):
        time.sleep(0.6)
        self.id = sid
        self.extra_env = extra_env
        self.roi_luc = 0.0

    def song(self):
        return True

    def viewer_count(self):
        return 1

    def doi_co(self, cols, rows):
        pass

    def dong(self):
        pass


async def check_open_off_loop():
    real_session, real_cap = terminal.Phien, terminal.MAX_PHIEN
    store = terminal.Kho()
    terminal.Phien = _SlowSession
    try:
        loop = asyncio.get_running_loop()
        ticks = 0

        async def ticker():
            nonlocal ticks
            while True:
                await asyncio.sleep(0.05)
                ticks += 1

        beat = asyncio.create_task(ticker())
        session = await store.open_async('', '/tmp', 80, 24, loop, extra_env={'A': '1'})
        beat.cancel()
        check('the loop keeps running while a shell starts', ticks >= 5, ticks)
        check('the new session is registered', store.lay(session.id) is session)
        check('extra variables reach the session', session.extra_env == {'A': '1'})
        again = await store.open_async(session.id, '/tmp', 80, 24, loop)
        check('a live session is re-attached, not started again', again is session)

        terminal.MAX_PHIEN = 2
        results = await asyncio.gather(
            store.open_async('', '/tmp', 80, 24, loop),
            store.open_async('', '/tmp', 80, 24, loop),
            return_exceptions=True,
        )
        refused = [item for item in results if isinstance(item, RuntimeError)]
        check('shells still starting count toward the cap', len(refused) == 1, results)
        check('the opening counter is back to zero', store._opening == 0, store._opening)
    finally:
        terminal.Phien, terminal.MAX_PHIEN = real_session, real_cap
        store.dong_het()


def check_socket_uses_async_open():
    source = (Path(SERVER) / 'routes' / 'terminal_socket.py').read_text(encoding='utf-8')
    check(
        'the terminal socket starts shells with open_async',
        'await terminal.KHO.open_async(' in source and 'terminal.KHO.mo(' not in source,
    )


check_no_preexec_fn()
check_socket_uses_async_open()
asyncio.run(check_open_off_loop())
if terminal.CO_PTY:
    check_fork_lock_probe()
    asyncio.run(check_controlling_tty())
    check_missing_shell()

print()
if failed_names:
    print(f'{len(failed_names)} test HỎNG: ' + ', '.join(failed_names))
    sys.exit(1)
print('Tất cả xanh.')
