"""The /health watchdog for Macs that run Naota under launchd, aimed at a server that froze.

Run it with: python tests/run.py watchdog

The worst kind of hang: the process is still ALIVE and its port still LISTENs, but the event loop
is stuck, so /health never replies and SIGTERM goes unanswered. launchd KeepAlive only restarts a
process that died, which is why watchdog.sh exists: after N /health failures in a row it calls
`launchctl kickstart -k`. These checks run the REAL `watchdog.sh check`; the only thing replaced
is the kick command, which becomes `echo` (a test must never kick a running server on a dev
box). Counting, the threshold, the reset and keeping quiet during an update all come from the
actual script.
"""

from _paths import ROOT  # noqa: E402
import http.server
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

SCRIPT = ROOT / 'watchdog.sh'
KICKED = 'DA_KICK'
# Nothing listens on port 1: taking a port under 1024 needs root, and CI and dev boxes don't.
CLOSED_PORT = 1
NO_COUNTER = '(chưa có)'

failed = []


def check(name, cond, detail=''):
    if cond:
        print('ok   ' + name)
        return
    print('FAIL ' + name + ('  [' + str(detail) + ']' if detail else ''))
    failed.append(name)


def check_script_itself():
    check('watchdog.sh lives at the repo root, beside install.sh and update.sh', SCRIPT.exists())
    parsed = subprocess.run(['bash', '-n', str(SCRIPT)], capture_output=True, text=True)
    check('bash finds no syntax error', parsed.returncode == 0, parsed.stderr)
    body = SCRIPT.read_text(encoding='utf-8')
    check(
        'the kick is launchctl kickstart -k (launchd escalates to SIGKILL when SIGTERM is ignored)',
        'kickstart -k' in body,
    )
    check(
        'it has its own LaunchAgent com.naota.watchdog, apart from the main com.naota.os job',
        'com.naota.watchdog' in body and 'StartInterval' in body,
    )
    check(
        'NAOTA_LAUNCHD_LABEL can override the main job label (matching updater.py)',
        'NAOTA_LAUNCHD_LABEL' in body,
    )


def one_pass(state_dir, port):
    """Run `watchdog.sh check` once, kick faked, own state folder; give back stdout plus stderr."""
    env = dict(os.environ)
    env.update(
        NAOTA_PORT=str(port),
        NAOTA_STATE_DIR=state_dir,
        NAOTA_WATCHDOG_FAILS='3',
        NAOTA_WATCHDOG_KICK_CMD=f'echo {KICKED}',
    )
    proc = subprocess.run(
        ['bash', str(SCRIPT), 'check'],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
        env=env,
        timeout=30,
    )
    return (proc.stdout or '') + (proc.stderr or '')


def counter(state_dir):
    path = Path(state_dir) / 'watchdog-fails'
    if not path.exists():
        return NO_COUNTER
    return path.read_text(encoding='utf-8').strip()


def check_unreachable_server():
    """Each failure is counted, the kick lands exactly on the third, and counting restarts."""
    with tempfile.TemporaryDirectory() as state_dir:
        two = one_pass(state_dir, CLOSED_PORT) + one_pass(state_dir, CLOSED_PORT)
        check('two /health failures are counted but do NOT kick yet', KICKED not in two, two)
        check(
            'after two failures the counter says 2', counter(state_dir) == '2', counter(state_dir)
        )
        third = one_pass(state_dir, CLOSED_PORT)
        check('the third failure in a row kicks', KICKED in third, third)
        check(
            'a kick puts the counter back to 0, so there is no kick every minute',
            counter(state_dir) == '0',
            counter(state_dir),
        )

        # While an update runs (update_state.json is live) the watchdog steps back and counts
        # nothing, because a red /health is normal at that moment.
        marker = Path(state_dir) / 'update_state.json'
        marker.write_text('{"phase": "restarting"}', encoding='utf-8')
        updating = one_pass(state_dir, CLOSED_PORT)
        check(
            'during an update the watchdog steps back (a red /health is expected then)',
            'cập nhật' in updating and counter(state_dir) == '0',
            updating,
        )


class HealthOk(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        status = 200 if self.path == '/health' else 404
        self.send_response(status)
        self.end_headers()

    def log_message(self, *args):
        """Keep request logging out of the test output."""


def check_answering_server():
    """When /health answers 200 the counter is cleared and nothing is kicked."""
    server = http.server.HTTPServer(('127.0.0.1', 0), HealthOk)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as state_dir:
            # As if two failures had just been recorded.
            (Path(state_dir) / 'watchdog-fails').write_text('2', encoding='utf-8')
            reply = one_pass(state_dir, server.server_address[1])
            check(
                'a green /health clears the counter and does not kick',
                KICKED not in reply and counter(state_dir) == '0',
                reply,
            )
    finally:
        server.shutdown()


check_script_itself()
check_unreachable_server()
check_answering_server()

if failed:
    print(f'\n{len(failed)} check(s) FAILED: ' + ', '.join(failed))
    sys.exit(1)
print('\nAll watchdog checks passed.')
