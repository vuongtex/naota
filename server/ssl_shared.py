"""Cho mọi client httpx của server dùng chung một SSL context thay vì mỗi client dựng một cái.

Vấn đề: httpx 0.27 dựng SSL context mới cho từng client (`ssl.create_default_context()` rồi nạp
toàn bộ certifi) ngay trên luồng tạo client. Server tạo client ở chừng 130 chỗ, đa số trong hàm
`async def`, nên việc nạp chứng chỉ chạy thẳng trên event loop. Trên VPS của chủ, khi GIL đang bận,
một lần như vậy làm mọi request đứng chờ 1,8 giây (đo ở /health/loop: `_load_community_announcements`
trong main.py, gọi `httpx.AsyncClient(timeout=8)` rồi tới `create_ssl_context`).

Cách xử lý: `install()` thay `create_ssl_context` của httpx bằng một bản bọc. Với lời gọi mặc định
(verify=True, không chứng chỉ client), tức gần như mọi chỗ trong server, bản bọc trả về một context
đã dựng sẵn. httpx cũng khuyên dùng lại context, và một `ssl.SSLContext` dùng chung giữa nhiều kết
nối, nhiều luồng là an toàn. Lời gọi khác mặc định (verify=False, CA riêng, context riêng, chứng
chỉ client) đi thẳng vào hàm gốc của httpx. Mỗi tổ hợp trust_env, http2, SSL_CERT_FILE, SSL_CERT_DIR
có context riêng. `warm()` được gọi trên luồng phụ lúc khởi động để dựng trước, nên ngay client đầu
tiên cũng không bắt loop chờ.

Nếu bản httpx khác không còn hàm này ở chỗ cũ, `install()` bỏ qua và httpx chạy y như bình thường."""

import os
import threading
from contextlib import suppress

# Context đã dựng, theo khoá của `_cache_key`.
_built_contexts: dict = {}
_lock = threading.Lock()
_patched = {'installed': False}
# Thuộc tính gắn lên hàm bọc để nhận ra nó đã được cài.
_WRAPPER_FLAG = '_naota_shared'


def _cache_key(trust_env, http2) -> tuple:
    return (
        bool(trust_env),
        bool(http2),
        os.environ.get('SSL_CERT_FILE'),
        os.environ.get('SSL_CERT_DIR'),
    )


def _shared_context(build, trust_env, http2):
    """Lấy context chung của khoá hiện tại; chưa có thì dựng, và chỉ một luồng được dựng."""
    wanted = _cache_key(trust_env, http2)
    ready = _built_contexts.get(wanted)
    if ready is None:
        with _lock:
            if wanted not in _built_contexts:
                _built_contexts[wanted] = build(
                    cert=None, verify=True, trust_env=trust_env, http2=http2
                )
            ready = _built_contexts[wanted]
    return ready


def _wrap(original):
    """Bản thay cho `create_ssl_context`: lời gọi mặc định dùng chung context, còn lại gọi bản gốc."""

    def create_ssl_context(cert=None, verify=True, trust_env=True, http2=False, *args, **kwargs):
        if cert is None and verify is True and not args and not kwargs:
            return _shared_context(original, trust_env, http2)
        return original(cert, verify, trust_env, http2, *args, **kwargs)

    setattr(create_ssl_context, _WRAPPER_FLAG, True)
    return create_ssl_context


def _httpx_modules():
    """(httpx._config, httpx._transports.default), hoặc None khi không nạp được."""
    try:
        from httpx import _config as config_module
        from httpx._transports import default as transport_module
    except Exception:  # noqa: BLE001 - chưa cài httpx, hoặc httpx đã dời các module này
        return None
    return config_module, transport_module


def install() -> bool:
    """Cài bản bọc vào httpx (chỉ một lần). Trả True khi context chung đang có hiệu lực."""
    if _patched['installed']:
        return True
    modules = _httpx_modules()
    original = getattr(modules[1], 'create_ssl_context', None) if modules else None
    if original is None:
        return False
    if not getattr(original, _WRAPPER_FLAG, False):
        config_module, transport_module = modules
        replacement = _wrap(original)
        transport_module.create_ssl_context = replacement
        # httpx._config giữ một tham chiếu riêng tới cùng hàm; chỉ đổi khi nó vẫn là bản gốc.
        if getattr(config_module, 'create_ssl_context', None) is original:
            config_module.create_ssl_context = replacement
        _patched['installed'] = True
    return True


def warm() -> None:
    """Dựng sẵn context chung (gọi trên luồng phụ lúc khởi động).

    Lỗi ở bước này bị bỏ qua: hậu quả duy nhất là client đầu tiên tự dựng context."""
    if install():
        with suppress(Exception):
            from httpx._transports import default as transport_module

            transport_module.create_ssl_context()
