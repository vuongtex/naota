"""The chat socket speaks the page's language.

    python tests/run.py chat_socket_language

An HTTP middleware (`_ngon_ngu_thiet_bi`) sets each request's interface language
from the `naota_lang` cookie, but a FastAPI HTTP middleware never runs for a
WebSocket. So every line the chat socket wrote itself (the missing-file note,
the empty-promise note, "Stopped this turn", errors) followed the machine's
ui_lang: Vietnamese on an English page."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile
from pathlib import Path

condition = tempfile.mkdtemp(prefix='naota-ws-lang-')
os.environ['NAOTA_STATE_DIR'] = condition
os.environ['BRAINS_DIR'] = str(Path(condition) / 'brains')
os.environ['NAOTA_SESSIONS_DB'] = str(Path(condition) / 'sessions.db')

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _channel_sock_tongue(monkeypatch, cookie_jar: dict, screen_ui_locale: str) -> dict:
    patch_attr = monkeypatch.setattr
    observed = {}

    async def stub_dialog_channel_sock(ws) -> None:
        observed['lang'] = main.localefmt.ngon_ngu_giao_dien()
        observed['note'] = main._missing_file_links_note(['notes/missing.md'])
        await ws.send_text('{}')

    patch_attr(main, '_chat_socket', stub_dialog_channel_sock)
    patch_attr(main.cfgmod, 'gate_active', lambda: False)
    patch_attr(main.localefmt, '_cau_hinh', lambda: {'ui_lang': screen_ui_locale})
    caller = TestClient(main.app)
    for key_name, val in cookie_jar.items():
        caller.cookies.set(key_name, val)
    with caller.websocket_connect(
        'ws://127.0.0.1/ws'
    ) as ws:  # a loopback host passes the WebSocket guard
        ws.receive_text()
    return observed


def test_an_english_screen_gets_english_on_a_vietnamese_host_box(monkeypatch) -> None:
    observed = _channel_sock_tongue(monkeypatch, {'naota_lang': 'en'}, 'vi')
    assert observed['lang'] == 'en'
    assert 'Files page' in observed['note'] and 'Tệp tin' not in observed['note']


def test_a_vietnamese_screen_gets_vietnamese_on_an_english_host_box(monkeypatch) -> None:
    observed = _channel_sock_tongue(monkeypatch, {'naota_lang': 'vi'}, 'en')
    assert observed['lang'] == 'vi' and 'Tệp tin' in observed['note']


def test_no_biscuit_obeys_the_host_box(monkeypatch) -> None:
    assert _channel_sock_tongue(monkeypatch, {}, 'en')['lang'] == 'en'
    assert _channel_sock_tongue(monkeypatch, {}, 'vi')['lang'] == 'vi'


def test_the_tongue_does_not_seep_former_the_channel_sock(monkeypatch) -> None:
    _channel_sock_tongue(monkeypatch, {'naota_lang': 'en'}, 'vi')
    assert main.localefmt._UI_YEU_CAU.get() == ''
