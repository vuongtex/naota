"""Nối tool_result_reuse với Claude Code: khi Claude Code nén hội thoại, quên sổ ghi kết quả lặp
của lượt đang chạy (17/11/2026).

Với lượt Claude Code, hub thay một kết quả tool Naota lặp lại y nguyên từng byte bằng một dòng tham
chiếu (tool_result_reuse, phần 3). Việc đó chỉ đúng khi bản trước vẫn còn trong hội thoại, nhưng
Claude Code sẽ tóm tắt hội thoại lúc nó dài ra. SDK báo trước điều này qua hook PreCompact, nên ở
đây gắn một hook xoá sổ ghi của lượt hiện tại: sau lần nén, bản lặp nào cũng được gửi đầy đủ. Hook
không sửa gì Claude Code nhìn thấy và không trả quyết định, nên không thể chặn hay đổi lần nén.

Cố ý không đặt trong claude_sdk_engine.py, vì file đó phải giống từng byte bản native đã kiểm định
(tests/python/test_plan_limits.py, test_claude_cho_viec_nen_0453.py). Cũng như claude_secret_hook,
module bọc ClaudeSDK._options một lần; claude_cli cài lớp này trước hook bí mật, lớp phải luôn nằm
ngoài cùng."""

from __future__ import annotations

import contextlib

_MARK = '_naota_result_reuse_hook'
_EVENT = 'PreCompact'


async def compact_hook(input_data, tool_use_id, context):
    """Hook PreCompact: xoá sổ kết quả lặp của lượt này. Luôn trả dict rỗng, không chặn gì."""
    # phần tiết kiệm không được làm hỏng lần nén, nên mọi lỗi đều bị nuốt
    with contextlib.suppress(Exception):
        import tool_result_reuse

        tool_result_reuse.forget_current_turn()
    return {}


def _present(matchers) -> bool:
    """Trong danh sách matcher đã có `compact_hook` chưa."""
    hook_lists = (getattr(matcher, 'hooks', None) or [] for matcher in matchers)
    return any(compact_hook in hooks for hooks in hook_lists)


def add_to_options(opts):
    """Gắn hook PreCompact vào ClaudeAgentOptions đã dựng, xếp sau các hook có sẵn; trả lại `opts`.
    Đã có hook này rồi thì không gắn thêm."""
    if opts is not None and hasattr(opts, 'hooks'):
        from claude_agent_sdk import HookMatcher

        table = dict(getattr(opts, 'hooks', None) or {})
        current = list(table.get(_EVENT) or [])
        if not _present(current):
            current.append(HookMatcher(matcher=None, hooks=[compact_hook]))
            table[_EVENT] = current
            opts.hooks = table
    return opts


def _wrapped_by_us(method) -> bool:
    """Dò chuỗi `__wrapped__` xem lớp bọc của module này đã nằm ở đâu đó chưa, bất kể thứ tự cài."""
    layer = method
    found = False
    while layer is not None and not found:
        found = bool(getattr(layer, _MARK, False))
        layer = getattr(layer, '__wrapped__', None)
    return found


def _build_wrapper(original):
    """Hàm thay thế ClaudeSDK._options: chạy bản gốc rồi gắn hook, trừ trial kiểm định."""

    def wrapped_options(self):
        result = original(self)
        # trial kiểm định phải chạy đúng options của nó
        if getattr(self, 'trial_profile', None) is None:
            try:
                result = add_to_options(result)
            except Exception:  # noqa: BLE001 - phần tiết kiệm không bao giờ được chặn lượt chạy
                pass
        return result

    setattr(wrapped_options, _MARK, True)
    wrapped_options.__wrapped__ = original
    return wrapped_options


def install() -> bool:
    """Bọc ClaudeSDK._options đúng một lần, gọi lại vẫn an toàn. Trả False khi bản SDK đang cài
    không hỗ trợ hook."""
    import claude_sdk_engine

    target = claude_sdk_engine.ClaudeSDK
    if _wrapped_by_us(target._options):
        return True
    supported = bool(target.pre_tool_hooks_supported())
    if supported:
        target._options = _build_wrapper(target._options)
    return supported
