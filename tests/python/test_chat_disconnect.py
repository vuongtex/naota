import _paths  # noqa: F401
import asyncio
import json
import time

import main
from chat_runtime import ChatRuntime
from fastapi import WebSocketDisconnect
from sessions import SessionStore
from types import SimpleNamespace


class _DisconnectingWebSocket:
    """A websocket peer that sends one message, then drops the connection."""

    cookies: dict = {}

    def __init__(self, payload) -> None:
        self._pending = json.dumps(payload)
        self.sent: list = []

    async def accept(self) -> None:
        return None

    async def close(self, code=None) -> None:
        return None

    async def send_text(self, value) -> None:
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if self._pending is None:
            raise WebSocketDisconnect()
        taken, self._pending = self._pending, None
        return taken


def test_websocket_disconnect_does_not_cancel_turn(monkeypatch, tmp_path) -> None:
    patch_attr = monkeypatch.setattr

    async def scenario() -> None:
        runtime = ChatRuntime()
        store = SessionStore(tmp_path / 'conversations.db')
        sock = _DisconnectingWebSocket(
            {
                'message': 'lam tiep khi dong tab',
                'brain': 'brain',
                'session_id': 'session-background',
            }
        )

        patch_attr(main, '_CHAT_RUNTIME', runtime)
        patch_attr(main, 'get_store', lambda: store)
        patch_attr(main.cfgmod, 'gate_active', lambda: False)
        patch_attr(main.cfgmod, 'read_settings', lambda: {'model': {}})
        patch_attr(
            main, '_chat_provider', lambda _cfg: ('openrouter', 'api', 'test-key', 'test-model')
        )
        patch_attr(main, '_reasoning_level', lambda _cfg: 'off')
        # `**_kw` bắt buộc: build_system_prompt nay nhận thêm `lang` (khối
        # NGÔN NGỮ). Stub một tham số làm lời gọi thật ném TypeError, và lượt
        # chat chết câm giữa chừng - test đo nhầm sang nhánh lỗi thay vì nhánh
        # đang muốn kiểm.
        patch_attr(main, 'build_system_prompt', lambda _brain, **_kw: 'system')
        patch_attr(main.channel_context, 'build_channel_block', lambda *a, **k: '')
        patch_attr(main, 'claude_engine', lambda **_kwargs: SimpleNamespace(session_id=None))
        patch_attr(main, 'log_conversation', lambda *a, **k: None)
        patch_attr(main.usage_store, 'record', lambda *a, **k: None)

        async def no_schedule(*_args, **_kwargs) -> None:
            pass

        async def no_compact(*_args, **_kwargs):
            return False

        async def no_learn(*_args, **_kwargs) -> None:
            pass

        async def fake_stream(*_args, **_kwargs):
            async def events():
                await asyncio.sleep(0.030)
                yield {'type': 'text', 'content': 'ket qua nen'}

            return events()

        patch_attr(main, '_schedule_cancel_action', no_schedule)
        patch_attr(main, '_api_stream_mcp', fake_stream)
        patch_attr(main.compaction, 'maybe_compact', no_compact)
        patch_attr(main.learn_feature, 'enqueue', no_learn)

        await main.websocket_endpoint(sock)

        assert runtime.get_job('session-background') is not None

        # Chờ việc nền xong bằng cách HỎI LẠI, không phải ngủ một khoảng chốt
        # cứng. Bản cũ `await asyncio.sleep(0.08)` cho việc nền đúng 80ms để
        # chạy xong một luồng đã có sẵn 30ms ngủ bên trong (fake_stream) CỘNG
        # với ghi SQLite - trên máy chạy CI đang tải nặng là không đủ, và test
        # đỏ oan trong khi mã không sai gì. Bắt được nhờ log CI mới biết gọi
        # tên test đỏ (xem test_ci_noi_ro_test_do.py); trước đó nó chỉ là một
        # lần "CI chập chờn" không ai lần ra. Trần rộng KHÔNG làm test chậm
        # đi: xong sớm là thoát sớm. Và nó vẫn bắt được lỗi thật - việc nền
        # chết hẳn thì hết 10 giây vẫn không xong, test đỏ kèm lý do.
        async def cho_xong(dieu_kien, tran_s=10.0):
            het = time.monotonic() + tran_s
            while time.monotonic() < het:
                if dieu_kien():
                    return True
                await asyncio.sleep(0.010)
            return dieu_kien()

        xong = await cho_xong(
            lambda: runtime.get_job('session-background') is None
            and len(store.get_messages('session-background')) >= 2
        )
        assert xong, 'việc nền không chạy xong trong 10 giây'

        messages = store.get_messages('session-background')
        assert [msg['role'] for msg in messages] == ['user', 'assistant']
        assert messages[-1]['content'] == 'ket qua nen'
        assert runtime.get_job('session-background') is None

    asyncio.run(scenario())


if __name__ == '__main__':
    # CI chạy TỪNG FILE như script (`python tests/python/test_x.py`), không
    # gọi pytest. Thiếu block này thì file chỉ định nghĩa hàm rồi thoát 0 -
    # test "xanh" mà chưa từng chạy một assertion nào. Bảy file từng ở tình
    # trạng đó, và bốn assertion trong số chúng đang ĐỎ mà không ai biết (xem
    # CHANGELOG).
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    sys.exit(pytest.main([__file__, '-q']))
