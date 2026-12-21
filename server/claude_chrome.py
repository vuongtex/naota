"""Bật Claude in Chrome cho lượt chat của chủ khi engine là Claude Code.

Ở print-mode (cách Agent SDK gọi `claude`), CLI chỉ nạp nhóm tool `mcp__claude-in-chrome__*` khi có
cờ `--chrome` hoặc biến CLAUDE_CODE_ENABLE_CFC=1. Công tắc "Enabled by default" trong `/chrome`
(khoá `claudeInChromeDefaultEnabled` của `.claude.json`) chỉ có hiệu lực khi chạy tương tác, nên
chủ đã nối extension mà chat Naota vẫn thiếu tool trình duyệt. Module này đọc công tắc đó và, nếu
CLI hiểu `--chrome`, gắn cờ vào lượt chat của chủ. Thử trên Claude Code 2.1.340 không mở trình duyệt:
có 20 tool, khởi động không chậm hơn; dùng khoá API hay `setup-token` thì CLI im lặng bỏ qua cờ.

Để riêng một file vì `claude_sdk_engine.py` phải giữ nguyên từng byte như bản đã kiểm định cho
trial native. Vì vậy, cũng như claude_secret_hook.py, ta bọc `ClaudeSDK._options` từ ngoài vào.
Chỉ `main._cli_chrome` đặt `chrome`; bot khách, lượt có cổng tool và trial kiểm định không có cờ."""

import contextlib
import json
import os
from pathlib import Path

_MARK = '_naota_chrome'
_SETTING = 'claudeInChromeDefaultEnabled'


def _config_file() -> Path:
    """Đường dẫn `.claude.json`, theo CLAUDE_CONFIG_DIR nếu có đặt."""
    override = os.environ.get('CLAUDE_CONFIG_DIR') or ''
    override = override.strip()
    base = Path.home() if not override else Path(override).expanduser()
    return base.joinpath('.claude.json')


def _setting_enabled() -> bool:
    """Công tắc "Enabled by default" có đang là true trong file cấu hình không."""
    loaded = None
    with contextlib.suppress(OSError, ValueError):
        loaded = json.loads(_config_file().read_text(encoding='utf-8'))
    return isinstance(loaded, dict) and loaded.get(_SETTING) is True


def default_on() -> bool:
    """True khi chủ đã bật "Enabled by default" của `/chrome` và bản `claude` đang cài nhận cờ
    `--chrome`. Thiếu file hay file hỏng thì coi là tắt, nên máy chưa dùng Chrome không đổi gì."""
    enabled = _setting_enabled()
    if enabled:
        import claude_cli

        enabled = claude_cli.co_co('--chrome')
    return enabled


def _wants_chrome(eng, opts) -> bool:
    """Lượt này có được mang `--chrome` không: chủ bật, không bị cổng tool, quyền đầy đủ."""
    allowed = (
        getattr(eng, 'chrome', False)
        and not getattr(eng, 'allowed_tools', None)
        and hasattr(opts, 'extra_args')
    )
    # Chế độ chỉ được đọc khi ba điều trên đã qua; thiếu thì tính là quyền đầy đủ.
    return bool(allowed) and (getattr(eng, 'naota_mode', None) or 'full') == 'full'


def add_to_options(eng, opts):
    """Gắn `--chrome` vào `opts` khi `_wants_chrome` đồng ý rồi trả lại chính `opts`. Tool trình
    duyệt nằm ngoài hub, nên lượt "suggest" hay "auto" không bao giờ nhận cờ này."""
    if _wants_chrome(eng, opts):
        merged = {}
        merged.update(getattr(opts, 'extra_args', None) or {})
        merged['chrome'] = None
        opts.extra_args = merged
    return opts


def _wrapper_chain(method):
    """Hàm đang gắn trên lớp rồi lần lượt từng hàm nó bọc, theo `__wrapped__`."""
    while method is not None:
        yield method
        method = getattr(method, '__wrapped__', None)


def _already_wrapped(method) -> bool:
    """Lớp bọc của module này đã nằm đâu đó trong chuỗi chưa."""
    return any(getattr(layer, _MARK, False) for layer in _wrapper_chain(method))


def _make_wrapper(original):
    """Dựng hàm thay cho `ClaudeSDK._options`, gọi bản gốc rồi gắn cờ."""

    def wrapped_options(self):
        result = original(self)
        if getattr(self, 'trial_profile', None) is None:
            # Lỗi gắn cờ không được làm hỏng lượt chạy: giữ nguyên options của bản gốc.
            with contextlib.suppress(Exception):
                result = add_to_options(self, result)
        return result

    setattr(wrapped_options, _MARK, True)
    wrapped_options.__wrapped__ = original
    return wrapped_options


def install() -> bool:
    """Bọc `ClaudeSDK._options` đúng một lần; gọi nhiều lần vẫn an toàn."""
    import claude_sdk_engine

    target = claude_sdk_engine.ClaudeSDK
    if not _already_wrapped(target._options):
        target._options = _make_wrapper(target._options)
    return True
