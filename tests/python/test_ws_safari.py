"""Safari dropped the live socket for minutes at a time while Chrome stayed connected.

Run it with: python tests/run.py ws_safari

- permessage-deflate never gets negotiated, whichever way uvicorn is launched. This is shown with
  a real uvicorn CLI process on its default flags and a client that asks for compression.
- NAOTA_WS_DEFLATE=1 brings compression back for anyone who wants it.
- A page that had to reconnect tells the server how it lost the socket, and /health/loop shows
  the latest of those reports, trimmed to fixed sizes.
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402
import asyncio, os, socket, subprocess, sys, tempfile, time
from pathlib import Path

from fastapi.testclient import TestClient

PAYLOAD = 50000
LOCAL = '127.0.0.1'

# The app a real uvicorn CLI process will serve, launched the same way Docker, systemd and
# update.sh launch Naota. It answers every socket with one large text frame.
SOCKET_APP = f"""
from starlette.applications import Starlette
from starlette.routing import WebSocketRoute

import ws_compat

# The CLI gets no --ws option, so this module is what switches compression off.
ws_compat.disable_deflate()


async def send_payload(socket):
    await socket.accept()
    await socket.send_text('x' * {PAYLOAD})
    await socket.close()


app = Starlette(routes=[WebSocketRoute('/ws', send_payload)])
"""

failing = []


def expect(label, passed, shown=''):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + (f'  {str(shown)[:400]}' if shown else ''))
    failing.append(label)


def unused_port():
    with socket.socket() as probe:
        probe.bind((LOCAL, 0))
        return probe.getsockname()[1]


def wait_until_listening(port, attempts=100):
    for _attempt in range(attempts):
        with socket.socket() as probe:
            probe.settimeout(0.2)
            if probe.connect_ex((LOCAL, port)) == 0:
                return
        time.sleep(0.1)


async def fetch_with_deflate_offer(port):
    from websockets.asyncio.client import connect

    async with connect(f'ws://{LOCAL}:{port}/ws', compression='deflate') as conn:
        extensions = conn.response.headers.get('Sec-WebSocket-Extensions') or ''
        frame = await conn.recv()
        return extensions, len(frame)


def negotiate_with_uvicorn(env_overrides):
    """Serve SOCKET_APP from a fresh uvicorn CLI process and connect once.

    Returns the extensions the server agreed to and the size of the frame that came back."""
    folder = Path(tempfile.mkdtemp(prefix='naota-ws-compat-'))
    (folder / 'wsapp.py').write_text(SOCKET_APP, encoding='utf-8')
    port = unused_port()
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(SERVER), str(folder)]))
    env.update(env_overrides)
    env.pop('UVICORN_WS_PER_MESSAGE_DEFLATE', None)
    argv = [sys.executable, '-m', 'uvicorn', 'wsapp:app', '--host', LOCAL, '--port', str(port)]
    server = subprocess.Popen(
        argv, cwd=str(folder), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        wait_until_listening(port)
        return asyncio.run(fetch_with_deflate_offer(port))
    finally:
        server.terminate()
        server.wait(timeout=10)


def check_uvicorn_cli():
    extensions, size = negotiate_with_uvicorn({})
    expect(
        'a uvicorn CLI process on default flags refuses compression',
        'permessage-deflate' not in extensions,
        extensions,
    )
    expect('the large frame still arrives in one piece', size == PAYLOAD, size)
    extensions, _size = negotiate_with_uvicorn({'NAOTA_WS_DEFLATE': '1'})
    expect(
        'with NAOTA_WS_DEFLATE=1 compression stays on',
        'permessage-deflate' in extensions,
        extensions,
    )


def check_late_uvicorn_import():
    # ws_compat does not import uvicorn itself any more. When main is loaded first (`python
    # main.py`), the patch takes effect at the moment uvicorn.config is imported.
    probe = '; '.join(
        (
            'import sys, ws_compat',
            'ws_compat.disable_deflate()',
            "print('uvicorn' in sys.modules)",
            'import uvicorn.config as u',
            "print(u.Config('x:y').ws_per_message_deflate)",
        )
    )
    env = {key: val for key, val in os.environ.items() if key != 'NAOTA_WS_DEFLATE'}
    proc = subprocess.run(
        [sys.executable, '-c', probe], cwd=str(SERVER), capture_output=True, text=True, env=env
    )
    expect(
        'disable_deflate leaves uvicorn unimported, and a later uvicorn import keeps deflate off',
        proc.stdout.split() == ['False', 'False'],
        (proc.stdout, proc.stderr[-300:]),
    )


def check_main_source():
    text = main_family_source()
    switch_off = text.find('ws_compat.disable_deflate()')
    app_made = text.find('app = FastAPI(')
    expect(
        'main.py switches deflate off at import, before the app accepts any connection',
        0 < switch_off < app_made,
        (switch_off, app_made),
    )
    expect(
        'running python main.py also starts uvicorn with deflate off',
        'ws_per_message_deflate=ws_compat.wanted()' in text,
    )


SAMPLE_REPORT = {
    'ua': 'Mozilla/5.0 (Macintosh) Version/18.0 Safari/605.1.15',
    'down_s': 612.4,
    'drops': [
        {'code': 1006, 'clean': False, 'open_s': 3.2, 'at': 1760670000},
        {'code': 'connect_timeout'},
    ],
}
OVERSIZED_REPORT = {'ua': 'x' * 999, 'drops': [{'code': 'y' * 99}] * 50, 'down_s': 'bad'}


def check_drop_reports():
    os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-ws-drops-')
    import main
    import loop_watch

    client = TestClient(main.app, base_url='http://127.0.0.1:8080')
    same_origin = {'origin': 'http://127.0.0.1:8080'}

    def stored_reports():
        return client.get('/health/loop').json().get('client_drops')

    posted = client.post('/diag/ws-drops', headers=same_origin, json=SAMPLE_REPORT)
    newest = (stored_reports() or [{}])[0]
    codes = [drop['code'] for drop in newest.get('drops', [])]
    expect(
        'a page is able to report how its socket was lost',
        posted.status_code == 200
        and 'Safari' in newest.get('ua', '')
        and newest.get('down_s') == 612.4
        and codes == ['1006', 'connect_timeout'],
        (posted.text, newest),
    )

    for _copy in range(40):
        loop_watch.note_client_drops(OVERSIZED_REPORT)
    stored = stored_reports()
    first = stored[0]
    expect(
        'stored reports are bounded: last 30, at most 10 drops each, strings cut short',
        len(stored) == loop_watch.CLIENT_DROPS
        and len(first['drops']) == 10
        and len(first['ua']) == 200
        and len(first['drops'][0]['code']) == 20
        and first['down_s'] == 0.0,
    )
    garbled = client.post('/diag/ws-drops', headers=same_origin, json={'drops': 'nope'})
    expect('a garbled body is dropped quietly rather than rejected', garbled.status_code == 200)


def check_dashboard_and_dashes():
    page = (ROOT / 'dashboard' / 'app.js').read_text(encoding='utf-8')
    hooks = (
        'logDisconnect(ev && ev.code',
        "logDisconnect(cause || 'ping'",
        "logDisconnect('connect_timeout'",
        # Since 17/11/2026 a socket that turns out dead after the machine wakes up (in the middle
        # of a turn, as far as the page knows) is recorded as a kind of its own.
        "discardDeadSocket('resume')",
    )
    expect(
        'the page records every kind of drop (close code, silent socket, stuck handshake)',
        all(hook in page for hook in hooks),
    )
    expect(
        'the page posts its report after reconnecting (on hello)',
        'reportDropToServer();' in page and "'/diag/ws-drops'" in page,
    )
    for rel in ('server/ws_compat.py', 'server/loop_watch.py'):
        body = (ROOT / rel).read_text(encoding='utf-8')
        expect(f'{rel} contains no long dash', '\u2014' not in body and '\u2013' not in body)


check_uvicorn_cli()
check_late_uvicorn_import()
check_main_source()
check_drop_reports()
check_dashboard_and_dashes()

verdict = f'FAIL - {len(failing)} check(s)' if failing else 'PASS - test_ws_safari'
print('\n' + verdict)
raise SystemExit(1 if failing else 0)
