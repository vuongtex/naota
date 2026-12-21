"""Dựng tiến trình Codex (ChatGPT) cho bước workflow bị giới hạn tool.

Codex chạy trong sandbox chỉ đọc; mọi việc ghi file hay lên mạng phải đi qua hub Naota, nơi có
cổng kiểm theo danh sách tool của bước."""

import json
import re

from claude_cli import CodexCLI, codex_sandbox_cho_mode

HEADER = 'X-Naota-Tool-Allowlist'

# Tên tool gốc của Claude Code và tool cùng việc trên hub Naota.
_CLAUDE_TO_HUB = {
    'Read': ('naota_read_file',),
    'LS': ('naota_list_dir',),
    'Glob': ('naota_list_dir', 'naota_search_files'),
    'Grep': ('naota_search_files',),
    'Write': ('naota_write_file',),
    'Edit': ('naota_edit_file',),
    'WebFetch': ('naota_web_fetch',),
    'WebSearch': ('naota_web_search',),
}
# Tool đã mang tiền tố của chính hub: bỏ tiền tố, giữ tên tool.
_OWN_HUB_PREFIXES = ('mcp__naota__', 'mcp__naota-plugins__')
_MCP_PREFIX = 'mcp__'
_SERVER_NAME_OK = re.compile(r'[A-Za-z0-9_-]+')

# Khoá hết các lối riêng của Codex cho tiến trình này: shell, mạng, trình duyệt, điều khiển máy,
# plugin, tác tử con, tạo ảnh...
_NATIVE_OFF = (
    'features.shell_tool=false',
    'features.multi_agent=false',
    'features.plugins=false',
    'features.browser_use=false',
    'features.browser_use_external=false',
    'features.computer_use=false',
    'features.image_generation=false',
    'features.goals=false',
    'features.skill_mcp_dependency_install=false',
    'web_search="disabled"',
    'sandbox_workspace_write.network_access=false',
    'service_tier="default"',
)


def _translate(tool: str) -> tuple:
    """Một tool kiểu Claude thành các tên trên hub; tool không dịch được thì báo lỗi."""
    mapped = _CLAUDE_TO_HUB.get(tool)
    if mapped is not None:
        return mapped
    pieces = tool.split('__', 2)
    if tool.startswith(_OWN_HUB_PREFIXES):
        return (pieces[2],)
    if tool.startswith(_MCP_PREFIX) and len(pieces) == 3:
        return (tool[len(_MCP_PREFIX) :],)
    raise ValueError('Restricted ChatGPT workflow cannot grant tool: ' + tool)


def hub_allowlist(allowed):
    """Đổi danh sách tool được phép kiểu Claude sang tên trên hub, đã sắp xếp.

    Không bao giờ trả về quyền điều phối không giới hạn."""
    names = set()
    for entry in allowed:
        names |= set(_translate(str(entry)))
    return sorted(names)


def _ensure_safe(extra_servers) -> None:
    if codex_sandbox_cho_mode('suggest') != 'read-only':
        raise ValueError('Restricted ChatGPT workflow requires the read-only Codex sandbox')
    for server_name in extra_servers:
        if not _SERVER_NAME_OK.fullmatch(server_name):
            raise ValueError(
                'Restricted ChatGPT workflow cannot safely disable an external MCP server name'
            )


def _lock_down(config: list, mode, tool_names: list, extra_servers) -> None:
    """Thêm vào cấu hình Codex mọi dòng giữ tiến trình trong đúng danh sách tool."""
    import mcp_hub

    mcp_hub.dat_codex_mode(config, mode)
    mcp_hub.dat_codex_hub_bat_buoc(config)
    mcp_hub.dat_codex_tat_app(config)
    header_value = json.dumps(json.dumps(tool_names))
    config.extend(_NATIVE_OFF)
    config.append(f'mcp_servers.naota.http_headers.{HEADER}={header_value}')
    # Chỉ tắt server MCP ngoài hub cho riêng tiến trình này; cấu hình lâu dài của chủ không đổi.
    config.extend(f'mcp_servers.{server_name}.enabled=false' for server_name in extra_servers)
    if not any('*' in name for name in tool_names):
        config.append('mcp_servers.naota.enabled_tools=' + json.dumps(tool_names))


def build(*, cwd, model, instructions, allowed, mode, apply_hub, extra_servers):
    """Trả CodexCLI đã khoá. Không bao giờ lùi về Claude, và không để lối ghi hay mạng riêng nào
    của Codex vượt khỏi danh sách tool của bước."""
    _ensure_safe(extra_servers)
    tool_names = hub_allowlist(allowed)
    codex = CodexCLI(cwd=cwd, tag='workflow', model=model, instructions=instructions)
    if not codex.is_available():
        raise ValueError('ChatGPT workflow requires the Codex CLI')
    apply_hub(codex, cwd)
    if not codex.profile or not codex.hub_turn:
        raise ValueError('Restricted ChatGPT workflow requires the Naota MCP Hub')
    codex.sandbox = 'read-only'
    _lock_down(codex.extra_config, mode, tool_names, extra_servers)
    return codex
