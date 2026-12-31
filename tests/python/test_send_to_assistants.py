""" "Gửi cho Mai và Lan: ..." in the main chat reaches both assistants and both answers come back.

    python tests/run.py send_to_assistants      (works offline)
"""

from _paths import DASHBOARD  # noqa: F401 - the import also puts server/ on sys.path
import asyncio
import importlib.util
import sys

import assistant_broadcast as ab
import main

from test_chat_ack_resend import _ScriptedWebSocket, fresh_chat

STAFF = [
    {'slug': 'mai-ban-hang', 'name': 'Mai bán hàng'},
    {'slug': 'lan-cskh', 'name': 'Trợ lý Lan'},
    {'slug': 'content', 'name': 'Content và Quảng cáo'},
    {'slug': 'huong', 'name': 'Hương'},
    {'slug': 'huong-kho', 'name': 'Hướng kho'},
]


def slugs(text, staff=STAFF):
    order = ab.read(text, staff)
    return order and ([a['slug'] for a in order['to']], order['text'])


def test_reads_names() -> None:
    both = ['mai-ban-hang', 'lan-cskh']
    assert slugs('Gửi cho Mai và Lan: hôm nay bán được bao nhiêu?') == (
        both, 'hôm nay bán được bao nhiêu?')
    for text in ('gửi cho trợ lý mai, lan: x', 'Hỏi @Mai & @Lan: x', 'Nhắn Mai và Lan : x',
                 'Gửi câu hỏi cho Mai bán hàng, và Lan: x', 'send to Mai and Lan: x'):
        assert slugs(text) == (both, 'x'), text
    assert slugs('Gửi cho Mai và Content và Quảng cáo: x') == (['mai-ban-hang', 'content'], 'x')
    assert slugs('Giao cho Hương, Lan: dòng 1\ndòng 2') == (['huong', 'lan-cskh'], 'dòng 1\ndòng 2')
    assert slugs('Hỏi quang cao, lan: x') == (['content', 'lan-cskh'], 'x')


def test_leaves_the_rest_to_the_brain() -> None:
    for text in ('Gửi cho Mai: x', 'Gửi cho Mai và chị Tám: x', 'Gửi cho Mai và Lan',
                 'Hôm nay gửi cho Mai và Lan: x', 'Mai và Lan: x', 'Gửi cho Mai và Mai: x',
                 'Tóm tắt giúp mình: gửi cho Mai và Lan: x', ''):
        assert slugs(text) is None, text
    assert ab.read('Gửi cho Mai và Lan: x', []) is None


def test_file_blocks_travel_along() -> None:
    block = '[File đính kèm để ĐỌC (đường dẫn):\n- D:/a.png\nMặc định.]\n\n'
    assert slugs(block + 'Gửi cho Mai và Lan: xem ảnh')[1] == block + 'xem ảnh'


def test_unclear_name_is_asked() -> None:
    staff = STAFF + [{'slug': 'lan-kho', 'name': 'Lan kho'}]
    order = ab.read('Gửi cho Mai và Lan: x', staff)
    assert [typed for typed, _ in order['unclear']] == ['Lan']
    said = ab.question(order['unclear'])
    assert 'Trợ lý Lan' in said and 'Lan kho' in said and 'chưa gửi' in said


def hire(monkeypatch, tmp_path) -> None:
    folder = tmp_path / 'agents'
    folder.mkdir()
    for one in STAFF:
        (folder / f"{one['slug']}.md").write_text(
            f"---\nname: {one['name']}\n---\nBạn là {one['name']}.\n", encoding='utf-8')
    monkeypatch.setattr(main, '_agents_dir', lambda *_a, **_k: folder)


async def scenario(monkeypatch, tmp_path) -> None:
    runtime, store, turn_log = fresh_chat(monkeypatch, tmp_path)
    hire(monkeypatch, tmp_path)
    main_sid = store.create_session(brain='brain')
    old = store.create_session(brain='brain', channel='agent:mai-ban-hang')
    store.append_message(old, 'user', 'trước đó')
    sock = _ScriptedWebSocket([{'message': 'Gửi cho Mai và Lan: bán được gì?', 'brain': 'brain',
                                'session_id': main_sid, 'client_msg_id': 'c1'}])
    await main.websocket_endpoint(sock)
    for _ in range(200):
        await asyncio.sleep(0.02)
        said = [m['content'] for m in store.get_messages(main_sid) if m['role'] == 'assistant']
        if len(said) >= 3:
            break
    assert len(said) == 3, said
    assert 'Đã gửi cho **Mai bán hàng**, **Trợ lý Lan**' in said[0]
    assert sum('answer' in text for text in said[1:]) == 2, said
    assert '#cs=agent:mai-ban-hang:' + old in ''.join(said), 'keeps the latest chat'
    for slug in ('mai-ban-hang', 'lan-cskh'):
        rows = store.list_sessions(limit=5, channel=f'agent:{slug}')
        assert len(rows) == 1
        assert [m['content'] for m in store.get_messages(rows[0]['id'])][-2:] == [
            'bán được gì?', 'answer']
    assert len(turn_log) == 2, 'the main brain itself does not run'
    assert not runtime.get_job(main_sid)


async def busy_scenario(monkeypatch, tmp_path) -> None:
    """Typed while the main chat is answering: handed over at once, the running turn is left alone."""
    _runtime, store, _log = fresh_chat(monkeypatch, tmp_path)
    hire(monkeypatch, tmp_path)
    main_sid = store.create_session(brain='brain')
    sock = _ScriptedWebSocket([{'action': 'steer', 'message': 'Hỏi Mai và Lan: x', 'client_id': 'p',
                                'session_id': main_sid}])
    await main.websocket_endpoint(sock)
    for _ in range(200):
        await asyncio.sleep(0.02)
        said = [m['content'] for m in store.get_messages(main_sid) if m['role'] == 'assistant']
        if len(said) >= 3:
            break
    assert len(said) == 3 and 'Đã gửi cho' in said[0]
    assert sock.frames_of('steer_read')


def test_both_get_it_and_answers_come_back(monkeypatch, tmp_path) -> None:
    asyncio.run(scenario(monkeypatch, tmp_path))


def test_typed_mid_turn(monkeypatch, tmp_path) -> None:
    asyncio.run(busy_scenario(monkeypatch, tmp_path))


if __name__ == '__main__':
    if importlib.util.find_spec('pytest') is None:
        print('skipped: pytest is not installed')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
