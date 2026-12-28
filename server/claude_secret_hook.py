"""Hook PreToolUse chặn mọi lượt Claude Code chạm vào file bí mật của Naota.

Tách thành module riêng vì `claude_sdk_engine.py` phải giữ nguyên từng byte như mã nguồn mà
đường trial native đã kiểm định
(docs/superpowers/evidence/2026-10-25-m5-native-qualification-cli310.json). Vì thế, như
claude_bg_wait.py và các lớp bọc trong claude_cli.py, ở đây bọc `ClaudeSDK._options` từ ngoài vào
chứ không sửa nó. `claude_cli` cài lớp này ở nơi dựng mọi engine Claude (chat, loop, nhắc việc,
bot, Teams).

Mỗi lời gọi tool (Bash, Read, Edit, Write, Grep, Glob...) ở mọi mức quyền đều được đưa qua
secret_guard.check_tool; lời gọi đụng tới settings.json của thư mục trạng thái, .secret_key, phiên,
token, nhật ký bảo mật hay thông tin đăng nhập gói bị từ chối và ghi vào nhật ký bảo mật. Bước Team
có cổng vẫn giữ hook PreToolUse của nó, hook này chỉ đứng thêm phía trước. Hồ sơ trial đã kiểm định
(`trial_profile`) tự dựng options nên không bị động tới."""

from __future__ import annotations

_MARK = '_naota_secret_hook'
_EVENT = 'PreToolUse'


def _deny(reason: str) -> dict:
    """Câu trả lời hook mang quyết định từ chối kèm lý do."""
    return {
        'hookSpecificOutput': dict(
            hookEventName=_EVENT,
            permissionDecision='deny',
            permissionDecisionReason=reason,
        )
    }


def _inspect(request):
    """Hỏi secret_guard về lời gọi; trả (module, tên tool, đầu vào, kết quả) hoặc None khi lỗi."""
    try:
        import secret_guard

        name = str(request.get('tool_name') or '')
        arguments = request.get('tool_input') or {}
        verdict = secret_guard.check_tool(name, arguments)
    except Exception:  # noqa: BLE001 - bộ kiểm hỏng thì cho qua
        return None
    return secret_guard, name, arguments, verdict


def _internal_for_customer(request) -> bool:
    """Lượt bot trả lời khách mà lời gọi nhắm vào file nội bộ của chủ (bot_internal_docs)."""
    try:
        import bot_internal_docs

        return bot_internal_docs.customer_turn() and bot_internal_docs.tool_call_touches(
            request.get('tool_input'), request.get('cwd')
        )
    except Exception:  # noqa: BLE001 - bộ kiểm hỏng thì cho qua
        return False


async def secret_guard_hook(input_data, tool_use_id, context):
    """PreToolUse: từ chối lời gọi đọc hoặc ghi file bí mật của Naota.

    Khi chính bộ kiểm gặp lỗi thì để lời gọi đi qua: hook này là chuông báo đặt thêm trên các lớp
    bảo vệ khác, không phải lớp duy nhất."""
    if _internal_for_customer(input_data or {}):
        import bot_internal_docs

        return _deny(bot_internal_docs.REFUSAL)
    inspected = _inspect(input_data or {})
    if inspected is None or not inspected[3]:
        return {}
    guard, name, arguments, verdict = inspected
    guard.note_blocked(f'claude:{name}', verdict, str(arguments)[:80])
    return _deny(guard.refusal(verdict))


def _has_guard(matchers) -> bool:
    """Danh sách matcher đã chứa hook này chưa."""
    hook_lists = (getattr(matcher, 'hooks', None) or [] for matcher in matchers)
    return any(secret_guard_hook in hooks for hooks in hook_lists)


def add_to_options(opts):
    """Đặt hook lên đầu nhóm PreToolUse của ClaudeAgentOptions đã dựng; trả lại `opts`. Đã có thì
    không đặt thêm."""
    if opts is not None and hasattr(opts, 'hooks'):
        from claude_agent_sdk import HookMatcher

        table = dict(getattr(opts, 'hooks', None) or {})
        current = list(table.get(_EVENT) or [])
        if not _has_guard(current):
            table[_EVENT] = [HookMatcher(matcher=None, hooks=[secret_guard_hook])] + current
            opts.hooks = table
    return opts


def _build_wrapper(original):
    """Hàm thay ClaudeSDK._options: gọi bản gốc rồi đặt hook, trừ khi đang chạy trial kiểm định."""

    def wrapped_options(self):
        result = original(self)
        if getattr(self, 'trial_profile', None) is None:
            try:
                result = add_to_options(result)
            except Exception:  # noqa: BLE001 - bộ kiểm không được làm hỏng lúc bắt đầu lượt
                pass
        return result

    setattr(wrapped_options, _MARK, True)
    wrapped_options.__wrapped__ = original
    return wrapped_options


def install() -> bool:
    """Bọc ClaudeSDK._options một lần, gọi lại vẫn an toàn. Trả False khi SDK đang cài không hỗ trợ
    hook PreToolUse.

    Chỉ nhìn lớp ngoài cùng: lớp bọc khác cài sau sẽ bị hook này bọc thêm lên trên, để nó luôn
    nằm ngoài cùng."""
    import claude_sdk_engine

    target = claude_sdk_engine.ClaudeSDK
    if getattr(target._options, _MARK, False):
        return True
    supported = bool(target.pre_tool_hooks_supported())
    if supported:
        target._options = _build_wrapper(target._options)
    return supported
