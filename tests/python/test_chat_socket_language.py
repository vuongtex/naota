"""The chat socket speaks the page's language.

    python tests/run.py chat_socket_language

An HTTP middleware (`_ngon_ngu_thiet_bi`) sets each request's interface language
from the `naota_lang` cookie, but a FastAPI HTTP middleware never runs for a
WebSocket. So every line the chat socket wrote itself (the missing-file note,
the empty-promise note, "Stopped this turn", errors) followed the machine's
ui_lang: Vietnamese on an English page.
"""

import _paths  # noqa: F401
import os
import tempfile
from pathlib import Path

state = tempfile.mkdtemp(prefix='naota-ws-lang-')
os.environ['NAOTA_STATE_DIR'] = state
os.environ['BRAINS_DIR'] = str(Path(state) / 'brains')
os.environ['NAOTA_SESSIONS_DB'] = str(Path(state) / 'sessions.db')

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _socket_language(monkeypatch, cookies: dict, ui_lang: str) -> dict:
    patch_attr = monkeypatch.setattr
    seen = {}

    async def fake_chat_socket(ws) -> None:
        seen['lang'] = main.localefmt.ngon_ngu_giao_dien()
        seen['note'] = main._missing_file_links_note(['notes/missing.md'])
        await ws.send_text('{}')

    patch_attr(main, '_chat_socket', fake_chat_socket)
    patch_attr(main.cfgmod, 'gate_active', lambda: False)
    patch_attr(main.localefmt, '_cau_hinh', lambda: {'ui_lang': ui_lang})
    client = TestClient(main.app)
    for key, value in cookies.items():
        client.cookies.set(key, value)
    with client.websocket_connect(
        'ws://127.0.0.1/ws'
    ) as ws:  # a loopback host passes the WebSocket guard
        ws.receive_text()
    return seen


def test_an_english_page_gets_english_on_a_vietnamese_machine(monkeypatch) -> None:
    seen = _socket_language(monkeypatch, {'naota_lang': 'en'}, 'vi')
    assert seen['lang'] == 'en'
    assert 'Files page' in seen['note'] and 'Tệp tin' not in seen['note']


def test_a_vietnamese_page_gets_vietnamese_on_an_english_machine(monkeypatch) -> None:
    seen = _socket_language(monkeypatch, {'naota_lang': 'vi'}, 'en')
    assert seen['lang'] == 'vi' and 'Tệp tin' in seen['note']


def test_no_cookie_follows_the_machine(monkeypatch) -> None:
    assert _socket_language(monkeypatch, {}, 'en')['lang'] == 'en'
    assert _socket_language(monkeypatch, {}, 'vi')['lang'] == 'vi'


def test_the_language_does_not_leak_past_the_socket(monkeypatch) -> None:
    _socket_language(monkeypatch, {'naota_lang': 'en'}, 'vi')
    assert main.localefmt._UI_YEU_CAU.get() == ''
