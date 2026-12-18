"""Browser page with a real Chromium (spec
docs/dev/2026-12-trinh-duyet-tren-naota-spec.txt, section 9).

Skipped when the machine has no Chromium, Chrome or Edge (and none was
downloaded on the Tools page), so CI without a browser stays green. The Windows
CI job runs it with the Chrome that windows-latest ships, and fails on a skip.
With one: the browser starts over the pipe, frames arrive, Vietnamese text lands
as typed, a cookie set in the private context never reaches the profile on disk,
and stopping leaves no process behind."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import asyncio
import http.server
import json
import os
import struct
import threading

import pytest

import browser_panel as bp

pytestmark = pytest.mark.skipif(not bp.find_executable()[0], reason='no Chromium on this machine')

screen2 = (
    b'<!doctype html><html><head><meta charset="utf-8"><title>Smoke</title></head><body style="margin:0">'
    b'<input id="f" style="position:absolute;left:10px;top:10px;width:300px;height:40px"></body></html>'
)


class _Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(screen2)))
        self.end_headers()
        self.wfile.write(screen2)


def _children_fn(proc_id: int) -> list:
    try:
        with open(f'/proc/{proc_id}/task/{proc_id}/children') as handle2:
            return [int(xval) for xval in handle2.read().split()]
    except OSError:
        return []


async def _following(watcher, desired, deadline=15):
    """The next JSON message of type `want` (frames and other messages are
    skipped)."""

    async def cycle():
        while True:
            entry = await watcher.outbox.get()
            if isinstance(entry, dict) and entry.get('type') == desired:
                return entry

    return await asyncio.wait_for(cycle(), deadline)


async def _packet(watcher, deadline=15):
    async def cycle():
        while True:
            entry = await watcher.outbox.get()
            if isinstance(entry, (bytes, bytearray)):
                num = struct.unpack('>I', entry[:4])[0]
                return json.loads(entry[4 : 4 + num]), bytes(entry[4 + num :])

    return await asyncio.wait_for(cycle(), deadline)


def test_real_web_client_finish_to_finish(tmp_path) -> None:
    backend = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Site)
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    address2 = f'http://127.0.0.1:{backend.server_address[1]}/'

    async def execute() -> None:
        sidebar = bp.BrowserPanel(
            bp.PanelDeps(
                state_dir=lambda: tmp_path,
                naota_port=lambda: 1,
                vault=lambda: None,
                ui_lang=lambda: 'vi',
            )
        )
        watcher = bp.Viewer(brain_root=str(tmp_path / 'brain'))
        await sidebar.connect(watcher)
        hello = await _following(watcher, 'hello')
        assert hello['max_tabs'] == bp.max_tabs()
        # The first tab is Naota's own, so the dashboard puts its start page on it.
        assert [tmv['own'] for tmv in hello['tabs']] == [True]
        proc_id = sidebar._run.proc.pid
        process_handle = sidebar._run.proc
        persona = sidebar._run.profile
        if os.name == 'nt':
            # DevTools is a port there, so a crashed Naota would leave the browser running without the job.
            assert sidebar._run.job, 'the browser runs inside a Windows job object'
        try:
            await sidebar.handle(
                watcher, {'type': 'resize', 'w': 800, 'h': 600, 'dpr': 1, 'mode': 'desktop'}
            )
            await sidebar.handle(watcher, {'type': 'navigate', 'url': address2})
            for _ in range(60):
                pane = sidebar._tabs.get(sidebar._active)
                if pane and pane.title == 'Smoke' and not pane.loading:
                    break
                await asyncio.sleep(0.25)
            heading, jpeg_val = await _packet(watcher)
            assert (
                jpeg_val[:2] == b'\xff\xd8' and heading['w'] and heading['tab'] == sidebar._active
            )
            await sidebar.handle(watcher, {'type': 'ack', 'seq': heading['seq']})

            for category in ('down', 'up'):
                await sidebar.handle(
                    watcher, {'type': 'mouse', 'kind': category, 'x': 50, 'y': 30, 'button': 'left'}
                )
            await sidebar.handle(watcher, {'type': 'text', 'text': 'Quý ơii'})
            await sidebar.handle(watcher, {'type': 'backspace', 'count': 1})
            await sidebar.handle(watcher, {'type': 'text', 'text': ' đây'})
            pane = sidebar._tabs[sidebar._active]
            val = ''
            for _ in range(40):
                ret = await sidebar._run.conn.call(
                    'Runtime.evaluate',
                    {'expression': "document.getElementById('f').value", 'returnByValue': True},
                    session=pane.session,
                )
                val = (ret.get('result') or {}).get('value')
                if val == 'Quý ơi đây':
                    break
                await asyncio.sleep(0.1)
            assert val == 'Quý ơi đây'

            await sidebar._run.conn.call(
                'Storage.setCookies',
                {
                    'browserContextId': sidebar._run.context,
                    'cookies': [
                        {
                            'name': 'smoke_sid',
                            'value': 'SMOKEVALUE',
                            'url': address2,
                            'expires': 4102444800,
                        }
                    ],
                },
            )
            assert any(ch['name'] == 'smoke_sid' for ch in await sidebar._context_cookies())
            await asyncio.sleep(1.5)
            for top_dir, _, documents in os.walk(persona):
                for label in documents:
                    try:
                        with open(os.path.join(top_dir, label), 'rb') as handle2:
                            assert b'SMOKEVALUE' not in handle2.read(), label
                    except OSError:
                        pass

            await sidebar.handle(watcher, {'type': 'navigate', 'url': 'file:///etc/passwd'})
            failure = await _following(watcher, 'error')
            assert failure['code'] == 'bad_url'

            # A blank window the page opens and writes into (a receipt) is not Naota's own: no start page covers it.
            pane = sidebar._tabs[sidebar._active]
            await sidebar._run.conn.call(
                'Runtime.evaluate',
                {
                    'expression': "window.open('').document.write('<h1>Receipt</h1>')",
                    'userGesture': True,
                },
                session=pane.session,
            )
            dialog_box = None
            for _ in range(40):
                dialog_box = next(
                    (tmv for tmv in sidebar._tabs.values() if tmv.id != pane.id), None
                )
                if dialog_box:
                    break
                await asyncio.sleep(0.1)
            assert (
                dialog_box is not None
                and dialog_box.public()['own'] is False
                and pane.public()['own'] is True
            )

            # New tab: its very first nav already says `own`, so the
            # dashboard's start page never hides in between (which would drop
            # what the user is typing).
            while not watcher.outbox.empty():
                watcher.outbox.get_nowait()
            await sidebar.handle(watcher, {'type': 'tab_new'})
            navigation = None
            for _ in range(40):
                navigation = await _following(watcher, 'nav')
                if navigation['tab'] not in (pane.id, dialog_box.id):
                    break
            assert navigation['tab'] not in (pane.id, dialog_box.id) and navigation['own'] is True

            await sidebar.handle(watcher, {'type': 'tab_new'})
            initial = sidebar._active
            await sidebar.handle(watcher, {'type': 'tab_new'})
            other2 = sidebar._active
            await asyncio.sleep(1.0)
            assert initial != other2 and sidebar._active == other2
        finally:
            await sidebar.stop('manual', save_back=False)
        assert sidebar._run is None and not persona.exists()
        if os.name == 'nt':
            assert process_handle.poll() is not None  # /proc below only exists on Linux
        for _ in range(20):
            if not _children_fn(proc_id) and not os.path.exists(f'/proc/{proc_id}/status'):
                break
            await asyncio.sleep(0.25)
        living = os.path.exists(f'/proc/{proc_id}/status')
        if living:
            with open(f'/proc/{proc_id}/status') as handle2:
                living = 'zombie' not in handle2.read()
        assert not living and not _children_fn(proc_id)

    try:
        asyncio.run(execute())
    finally:
        backend.shutdown()
