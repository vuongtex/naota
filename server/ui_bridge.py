"""Đường nối từ một TOOL chạy trong server sang DASHBOARD chạy trong trình duyệt.

Vì sao cần: Voice V1 (voice-call-spec, phụ lục A6) để model mở trang, mở file, mở việc trên
dashboard bằng tool `naota_ui`. Tool nằm ở server, còn chỗ cần bấm nằm trong trình duyệt, nên phải
đi qua WebSocket `/ws` đã có và phải có chỗ CHỜ trình duyệt đáp: ngay trong lượt, model cần biết là
"đã mở" hay "không có tab nào đang mở" chứ không đoán.

Đường đi của một yêu cầu:
    tool gọi request()       -> runtime.publish({"type": "ui_action", id, ...})
                                (tab nào đang mở cũng nhận, chỉ tab đúng phiên làm)
    trình duyệt gửi qua /ws  -> {"action": "ui_result", id, ok, detail}
    vòng nhận WS gọi resolve(id, ok, detail) -> future request() đang chờ nhận kết quả

File này không import `main`: main GẮN runtime vào lúc khởi động (`attach`), plugin thì import
module này, cùng kiểu `naota-task` import `tasks` rồi gọi `tasks.current()`.

Chỉ chờ 4 giây: dashboard là JS trong tab, tab treo hay bị đóng giữa chừng thì không ai trả lời,
và tool không được làm lượt chat treo theo."""

import asyncio
import contextlib
import uuid
from typing import Any, Optional

TIMEOUT_S: float = 4.0

# ChatRuntime do main.py gắn vào khi khởi động; còn None nghĩa là máy chủ chưa sẵn sàng.
_runtime: Optional[Any] = None
# Mỗi id yêu cầu ứng với một future đang đợi trình duyệt.
_pending: dict[str, asyncio.Future] = {}


def attach(runtime: Any) -> None:
    """main.py gọi một lần duy nhất để giao `_CHAT_RUNTIME` cho module này."""
    global _runtime
    _runtime = runtime


def has_clients() -> bool:
    """Có tab dashboard nào đang nối WebSocket hay không."""
    with contextlib.suppress(Exception):
        return bool(getattr(_runtime, '_clients', None))
    return False


def _failure(detail: str) -> dict:
    return {'ok': False, 'detail': detail}


def _why_unreachable() -> str:
    """Vì sao chưa gửi được gì tới dashboard; chuỗi rỗng khi gửi được."""
    attached = _runtime is not None
    if not attached:
        return 'cầu nối dashboard chưa sẵn sàng (máy chủ đang khởi động?)'
    return '' if has_clients() else 'không có dashboard nào đang mở để thực hiện'


def _action_frame(request_id: str, action, target, session_id, extra) -> dict:
    base = {
        'type': 'ui_action',
        'id': request_id,
        'action': str(action or ''),
        'target': str(target or ''),
        'session_id': str(session_id or ''),
    }
    # Trường phụ chỉ được thêm vào, không đè lên trường chuẩn của khung tin.
    extras = {key: value for key, value in (extra or {}).items() if key not in base}
    return {**base, **extras}


async def request(
    action: str,
    target: str = '',
    session_id: str = '',
    extra: Optional[dict] = None,
    timeout: float = TIMEOUT_S,
) -> dict:
    """Giao cho dashboard một việc rồi đợi nó đáp.

    Kết quả là dict `{"ok": bool, "detail": str, ...}`. Không bao giờ ném lỗi ra ngoài: đường hỏng
    nào tool cũng phải kể lại được bằng một câu."""
    reason = _why_unreachable()
    if reason:
        return _failure(reason)
    request_id = uuid.uuid4().hex[:12]
    reply = asyncio.get_running_loop().create_future()
    _pending[request_id] = reply
    try:
        await _runtime.publish(_action_frame(request_id, action, target, session_id, extra))
        return await asyncio.wait_for(reply, timeout=timeout)
    except TimeoutError:
        return _failure(f'dashboard không phản hồi trong {timeout:g} giây')
    except Exception as exc:  # pragma: no cover - phòng writer lạ
        return _failure(f'{type(exc).__name__}: {exc}')
    finally:
        _pending.pop(request_id, None)


def resolve(rid: str, ok: bool, detail: str = '', **rest: Any) -> bool:
    """Vòng nhận WS gọi hàm này khi trình duyệt gửi `ui_result`. True khi có người đang chờ id đó.

    Một `ui_action` tới mọi tab; tab không đúng phiên đáp `skipped=True` và câu đáp ấy KHÔNG được
    giải future (tab đúng phiên có khi đáp chậm hơn vài mili giây)."""
    waiting = _pending.get(str(rid or ''))
    accepted = not (waiting is None or waiting.done() or rest.get('skipped'))
    if accepted:
        outcome = {'ok': bool(ok), 'detail': str(detail or '')}
        outcome.update({key: value for key, value in rest.items() if key not in outcome})
        waiting.set_result(outcome)
    return accepted


def pending_count() -> int:
    return len(_pending)
