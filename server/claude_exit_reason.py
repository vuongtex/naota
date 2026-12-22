"""Replace the SDK's "Check stderr output for details" with what ``claude`` actually said on exit.

When the ``claude`` process ends with a non-zero code before any result, claude-agent-sdk raises
``ProcessError("Command failed with exit code N", stderr="Check stderr output for details")``.
That stderr string never changes: the SDK hands the real stderr lines to the caller's callback
and stores none. ``ClaudeSDK`` collects them in ``_stderr_tail`` yet quoted them only when start-up
timed out, so a customer saw "SDK engine: ProcessError: Command failed with exit code 1" plus
"Error output: Check stderr output for details" and had no clue what to fix (report of
12/11/2026). On Claude Code 2.1.322 with SDK 0.2.172 four causes lead to that same message, and
``_stderr_tail`` names each one:

- Naota running as root: "--dangerously-skip-permissions cannot be used with root/sudo
  privileges for security reasons";
- a broken MCP config: "Error: Invalid MCP configuration:", details on the following line;
- an option this ``claude`` build lacks: "error: unknown option '--...'";
- a wrong ``--settings`` value: "Error: Settings file not found: ...".

The code sits apart from ``claude_sdk_engine.py`` on purpose: that file must match, byte for
byte, the source the native trial path was qualified on. So this module, like
claude_secret_hook.py, wraps ``ClaudeSDK.query`` from outside. ``claude_cli`` installs it at every
spot a Claude engine is created (chat, Telegram, loops, reminders, Kanban work), and
``claude_warm``, which drives its own loop, calls ``rewrite`` itself.
"""

from __future__ import annotations

import re

_WRAPPED_FLAG = '_naota_exit_reason'
_SDK_FILLER = 'check stderr output for details'
_CODE_RE = re.compile(r'exit code:?\s*(-?\d+)', re.I)
_TAIL_COUNT = 3
_MAX_CHARS = 200
# Quoted stderr is shown to the user, where long dashes are not allowed (text-to-speech trips).
_PLAIN_DASH = str.maketrans({'\u2014': '-', '\u2013': '-'})

# Checked in order against the lowered stderr: (marker, Vietnamese advice, English advice).
_KNOWN_CAUSES = (
    (
        'cannot be used with root/sudo',
        'Claude Code từ chối chạy vì Naota đang chạy bằng tài khoản root: ở mức Được làm hết nó không cho '
        'bỏ qua bước hỏi quyền dưới root. Chạy Naota bằng một tài khoản thường; hoặc nếu máy này dành '
        'riêng cho Naota (VPS, container) thì thêm dòng IS_SANDBOX=1 vào file .env của Naota rồi khởi '
        'động lại.',
        'Claude Code refused to run because Naota runs as root: at the Can do everything level it will not skip '
        'permission prompts under root. Run Naota as a regular user; or, if this machine is dedicated '
        "to Naota (a VPS, a container), add the line IS_SANDBOX=1 to Naota' .env file and restart.",
    ),
    (
        'invalid mcp configuration',
        'Claude Code không khởi động được vì cấu hình nguồn dữ liệu (MCP) gửi cho nó không hợp lệ. Mở '
        'trang Kết nối, xem lại nguồn vừa thêm hoặc vừa sửa rồi gửi lại tin nhắn.',
        'Claude Code could not start because the data source (MCP) configuration it was given is '
        'invalid. Open the Connections page, review the source just added or edited, then send the '
        'message again.',
    ),
    (
        'unknown option',
        'Claude Code trên máy không hiểu một tuỳ chọn Naota gửi, thường vì bản đang cài đã cũ. Cập '
        'nhật Claude Code (lệnh `claude update`) rồi gửi lại tin nhắn.',
        'The Claude Code on this machine does not know an option Naota passed, usually because the '
        'installed version is old. Update Claude Code (`claude update`), then send the message again.',
    ),
)
# Appended (vi, en) when stderr was empty.
_SILENT_EXIT = (
    ' Nó không in ra lý do nào. Chạy thử lệnh `claude` trong terminal của máy đang chạy Naota để '
    'xem lỗi, hoặc gửi log của server cho người hỗ trợ.',
    ' It printed no reason. Run `claude` in a terminal on the machine running Naota to see the '
    'error, or send the server log to support.',
)


def is_bare_exit(text) -> bool:
    """True for the SDK's exit-code error that carries only the fixed stderr filler."""
    return _SDK_FILLER in str(text or '').lower()


def _stderr_quote(lines) -> list:
    """Up to the final three non-blank stderr lines, stripped, dash-cleaned and clipped."""
    cleaned = (str(raw).strip().translate(_PLAIN_DASH) for raw in lines or ())
    return [row[:_MAX_CHARS] for row in cleaned if row][-_TAIL_COUNT:]


def _diagnose(haystack: str, code: str) -> tuple:
    """(vi, en) advice for the first known marker in ``haystack``, else a generic exit sentence."""
    hit = next((pair for marker, *pair in _KNOWN_CAUSES if marker in haystack), None)
    if hit is not None:
        return tuple(hit)
    return (
        f'Claude Code dừng với mã thoát {code} trước khi trả lời.',
        f'Claude Code stopped with exit code {code} before answering.',
    )


def explain(text, stderr_lines=()):
    """Sentence that replaces a bare exit-code error; None for any other error text.

    The conclusion comes first since a bot's "last turn FAILED" card cuts at 160 characters."""
    if not is_bare_exit(text):
        return None
    import localefmt

    match = _CODE_RE.search(str(text))
    lines = _stderr_quote(stderr_lines)
    vi, en = _diagnose(' '.join(lines).lower(), match.group(1) if match else '?')
    if not lines:
        return localefmt.chu(vi + _SILENT_EXIT[0], en + _SILENT_EXIT[1])
    said = ' | '.join(lines)
    return localefmt.chu(f'{vi} Claude Code in ra: "{said}"', f'{en} Claude Code printed: "{said}"')


def _replacement(ev, stderr_lines):
    """Explained text for an error event that may be reworded, else None."""
    if isinstance(ev, dict) and ev.get('type') == 'error' and not ev.get('resume_failed'):
        return explain(ev.get('content'), stderr_lines)
    return None


def rewrite(ev, stderr_lines=()):
    """Return ``ev`` with a bare exit-code error swapped for the explained text.

    Anything else, a lost thread (``resume_failed``) included, comes back as it was: callers treat
    that one by starting a fresh thread."""
    try:
        better = _replacement(ev, stderr_lines)
    except Exception:  # noqa: BLE001 - rewording must never swallow the base_query error
        better = None
    return {**ev, 'content': better} if better else ev


def install() -> bool:
    """Wrap ``ClaudeSDK.query`` a single time; later calls do nothing. Trial profiles keep SDK text."""
    import claude_sdk_engine

    engine_type = claude_sdk_engine.ClaudeSDK
    base_query = engine_type.query
    if getattr(base_query, _WRAPPED_FLAG, False):
        return True

    async def query(self, prompt):
        source = base_query(self, prompt)
        try:
            async for event in source:
                if getattr(self, 'trial_profile', None) is None:
                    event = rewrite(event, getattr(self, '_stderr_tail', ()))
                yield event
        finally:
            await source.aclose()

    setattr(query, _WRAPPED_FLAG, True)
    query.__wrapped__ = base_query
    engine_type.query = query
    return True
