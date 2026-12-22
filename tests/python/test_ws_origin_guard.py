"""A WebSocket handshake has to pass the same Origin and Host checks as a normal HTTP request.

Offline. Run it with: python tests/run.py ws_origin_guard

HTTP middleware in Starlette is never handed a WebSocket scope, and the socket routes only asked
for a session after a password had been set. So on a fresh install (127.0.0.1, no password) any
website the owner happened to have open could reach /ws/terminal or /ws. The fix is
web_security.WebSocketGuard, which shuts a cross-origin handshake before any route runs.
"""

import _paths  # noqa: F401 - puts server/ on sys.path and turns on the test switches
import os, sys, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-wsguard-')
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import web_security as ws  # noqa: E402

# server side: a bare app with one socket route
from starlette.applications import Starlette  # noqa: E402
from starlette.routing import WebSocketRoute  # noqa: E402

# client side: the sync test client, and the error a refused handshake raises
from starlette.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

broken = []


def expect(label, passed, shown=''):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + (f'  [{shown}]' if shown else ''))
    broken.append(label)


HOST = '127.0.0.1:7777'
DASHBOARD_ORIGIN = 'http://127.0.0.1:7777'
FOREIGN_ORIGIN = 'https://evil.example'

# Each row: what is being shown, Host header, Origin header, password set?, should it pass?
DECISIONS = [
    ('a handshake from the dashboard origin passes', HOST, DASHBOARD_ORIGIN, False, True),
    (
        'localhost and 127.0.0.1 are both loopback, so a localhost page reaches the socket',
        HOST,
        'http://localhost:7777',
        False,
        True,
    ),
    ('no Origin at all means no browser, and that passes', HOST, None, False, True),
    (
        'CANARY: with no password, a handshake from another site is turned away',
        HOST,
        FOREIGN_ORIGIN,
        False,
        False,
    ),
    ('another site is turned away once a password exists too', HOST, FOREIGN_ORIGIN, True, False),
    (
        'the "null" Origin of a sandboxed iframe or file:// is turned away',
        HOST,
        'null',
        False,
        False,
    ),
    (
        'with no password, a DNS-rebinding Host is turned away',
        'evil.example:7777',
        'http://evil.example:7777',
        False,
        False,
    ),
    (
        'a LAN address talking to itself passes',
        '192.168.1.10:7777',
        'http://192.168.1.10:7777',
        False,
        True,
    ),
    ('a Host header that cannot be parsed is turned away', 'a/b', None, False, False),
]


def check_decisions():
    for label, host, origin, has_password, should_pass in DECISIONS:
        verdict = ws.ws_decision(host, origin, has_password)
        expect(label, (verdict is None) is should_pass)


async def say_hi(socket):
    await socket.accept()
    await socket.send_text('hi')
    await socket.close()


def guarded_client():
    app = Starlette(routes=[WebSocketRoute('/ws/terminal', say_hi)])
    guarded = ws.WebSocketGuard(app, gate_active=lambda: False)
    return TestClient(guarded, base_url='http://127.0.0.1:7777')


def foreign_handshake_closed(connect):
    try:
        with connect(FOREIGN_ORIGIN) as sock:
            sock.receive_text()
    except WebSocketDisconnect as refusal:
        return refusal.code == 1008
    except Exception:  # noqa: BLE001 - an older Starlette refuses with another exception type
        return True
    return False


def check_guard_on_small_app():
    client = guarded_client()

    def connect(origin):
        headers = {'host': HOST, 'origin': origin}
        return client.websocket_connect('/ws/terminal', headers=headers)

    with connect(DASHBOARD_ORIGIN) as sock:
        expect('the dashboard still opens its own terminal socket', sock.receive_text() == 'hi')
    expect(
        'CANARY: another site cannot open the terminal socket', foreign_handshake_closed(connect)
    )


def check_guard_installed():
    import main  # noqa: E402

    installed = {getattr(layer, 'cls', None) for layer in main.app.user_middleware}
    expect('main.app has WebSocketGuard among its middleware', ws.WebSocketGuard in installed)


check_decisions()
check_guard_on_small_app()
check_guard_installed()
print('\n' + (f'{len(broken)} FAIL' if broken else 'ALL PASS'))
sys.exit(1 if broken else 0)
