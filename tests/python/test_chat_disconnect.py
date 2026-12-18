from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio
import json
import time
from types import SimpleNamespace

from fastapi import WebSocketDisconnect

import main
from chat_runtime import ChatRuntime
from sessions import SessionStore


class _DisconnectingWebSocket:
    cookies = {}

    def __init__(self, payload) -> None:
        self._payload = json.dumps(payload)
        self.sent = []

    async def accept(self) -> None:
        pass

    async def close(self, code=None) -> None:
        pass

    async def send_text(self, value) -> None:
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if self._payload is not None:
            value, self._payload = self._payload, None
            return value
        raise WebSocketDisconnect()


def test_live_socket_drop_link_does_not_abort_round(monkeypatch, tmp_path) -> None:
    patch_attr = monkeypatch.setattr

    async def situation() -> None:
        rt_core = ChatRuntime()
        repo = SessionStore(tmp_path / 'conversations.db')
        sock = _DisconnectingWebSocket(
            {
                'message': 'lam tiep khi dong tab',
                'brain': 'brain',
                'session_id': 'session-background',
            }
        )

        patch_attr(main, '_CHAT_RUNTIME', rt_core)
        patch_attr(main, 'get_store', lambda: repo)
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

        async def no_timetable(*_args, **_kwargs) -> None:
            return None

        async def no_shrink(*_args, **_kwargs):
            return False

        async def no_study(*_args, **_kwargs) -> None:
            return None

        async def stub_flow(*_args, **_kwargs):
            async def frames():
                await asyncio.sleep(0.03)
                yield {'type': 'text', 'content': 'ket qua nen'}

            return frames()

        patch_attr(main, '_schedule_cancel_action', no_timetable)
        patch_attr(main, '_api_stream_mcp', stub_flow)
        patch_attr(main.compaction, 'maybe_compact', no_shrink)
        patch_attr(main.learn_feature, 'enqueue', no_study)

        await main.websocket_endpoint(sock)

        assert rt_core.get_job('session-background') is not None

        # Chờ việc nền xong bằng cách HỎI LẠI, không phải ngủ một khoảng chốt
        # cứng. Bản cũ `await asyncio.sleep(0.08)` cho việc nền đúng 80ms để
        # chạy xong một luồng đã có sẵn 30ms ngủ bên trong (fake_stream) CỘNG
        # với ghi SQLite - trên máy chạy CI đang tải nặng là không đủ, và test
        # đỏ oan trong khi mã không sai gì. Bắt được nhờ log CI mới biết gọi
        # tên test đỏ (xem test_ci_noi_ro_test_do.py); trước đó nó chỉ là một
        # lần "CI chập chờn" không ai lần ra. Trần rộng KHÔNG làm test chậm
        # đi: xong sớm là thoát sớm. Và nó vẫn bắt được lỗi thật - việc nền
        # chết hẳn thì hết 10 giây vẫn không xong, test đỏ kèm lý do.
        async def cho_xong_fn(dieu_kien_val, tran_s_val=10.0):
            het_val = time.monotonic() + tran_s_val
            while time.monotonic() < het_val:
                if dieu_kien_val():
                    return True
                await asyncio.sleep(0.01)
            return dieu_kien_val()

        xong_val = await cho_xong_fn(
            lambda: rt_core.get_job('session-background') is None
            and len(repo.get_messages('session-background')) >= 2
        )
        assert xong_val, 'việc nền không chạy xong trong 10 giây'

        notes = repo.get_messages('session-background')
        assert [mat['role'] for mat in notes] == ['user', 'assistant']
        assert notes[-1]['content'] == 'ket qua nen'
        assert rt_core.get_job('session-background') is None

    asyncio.run(situation())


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
        raise SystemExit(0)
    raise SystemExit(pytest.main([__file__, '-q']))
