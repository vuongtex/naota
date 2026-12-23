"""Small helpers behind the Models and Connections pages that main.py hands to their routes.

- two reminders about Claude Code sign-ins, run by the engine probe: an extra account whose
  token runs out within the week, and a claude.ai sign-in that has no backup token;
- what follows a change to the MCP registry, packs or optional tools: drop the hub cache and,
  usually, write the Codex profile again;
- the check that a request comes from a real signed-in browser session.

The route modules (routes/model_signin.py, routes/packs.py, routes/tools.py, routes/connect.py)
receive these through their deps from main.py, which re-exports them under the same names.
`_write_codex_profile` is replaced on main.py by tests, so it is reached through
`ProviderSettingsDeps`."""

import time
from collections.abc import Callable
from typing import Any, NamedTuple

import claude_auth
import config
import connect_health
import localefmt   # picks the Vietnamese or English sentence for the device
import mcp_hub
import plan_accounts
import routes.model_signin as model_signin


class ProviderSettingsDeps(NamedTuple):
    """main.py names looked up when called."""

    write_codex_profile: Callable[[], Any]


_deps: ProviderSettingsDeps | None = None


def configure(deps: ProviderSettingsDeps) -> None:
    """Called once by main.py right after the import."""
    global _deps
    _deps = deps


_TOKEN_SOON_VI = (
    'Token của tài khoản Claude {label} hết hạn ngày {ends}. Vào trang Chọn Models, thẻ Claude Code, '
    'mở tài khoản đó và bấm Đăng nhập lại (đăng nhập claude.ai một lần) để tài khoản không bị '
    'dừng.')
_TOKEN_SOON_EN = (
    'The token of Claude account {label} expires on {ends}. On the Models page, Claude Code '
    'card, open that account and click Log in again (one claude.ai sign-in) so it does not '
    'stop.')
_NO_BACKUP_VI = (
    'Claude Code đang chạy bằng phiên đăng nhập claude.ai mà chưa có token dự phòng. Phiên này '
    'hết hạn là bot và việc nền dừng lại. Vào trang Chọn Models, thẻ Claude Code, bấm Lấy token '
    'phụ (claude.ai đã đăng nhập sẵn, chỉ cần bấm Authorize).')
_NO_BACKUP_EN = (
    'Claude Code runs on its claude.ai sign-in with no backup token. When that sign-in runs '
    'out, bots and background work stop. On the Models page, Claude Code card, click Fetch a '
    'spare token (claude.ai is already signed in, just click Authorize).')


def _token_ends_soon(token: dict) -> bool:
    """A token with an end date, not ended yet, ending inside connect_health's reminder window."""
    if token.get('token_expires_at') and not token.get('token_expired'):
        return int(token.get('token_days_left', 999)) <= connect_health.TOKEN_REMIND_DAYS
    return False


def _extra_accounts_ending_soon(model_cfg):
    """(position, account, token) for every extra Claude account whose token ends soon."""
    accounts = plan_accounts.accounts(model_cfg, 'anthropic-cli')
    for number, account in enumerate(accounts, start=1):
        if account['id'] != plan_accounts.MAIN:
            home = plan_accounts.home('anthropic-cli', account['id'], create=False)
            token = plan_accounts.claude_token_info(home)
            if _token_ends_soon(token):
                yield number, account, token


def _claude_account_tokens_soon() -> None:
    """The daily reminder, once per extra Claude account whose token ends within the week."""
    model_cfg = config.read_settings().get('model') or {}
    for number, account, token in _extra_accounts_ending_soon(model_cfg):
        label = account.get('label') or localefmt.chu(f'tài khoản {number}', f'account {number}')
        ends = model_signin.day_month_year(token.get('token_expires_at'))
        text = localefmt.chu(_TOKEN_SOON_VI.format(label=label, ends=ends),
                             _TOKEN_SOON_EN.format(label=label, ends=ends))
        today = time.strftime('%Y-%m-%d')
        model_signin.important_notice(text, f"claude-token-soon:{account['id']}:{today}")


def _backup_reminder_due(settings: dict) -> bool:
    """Whether the no-backup notice should go out now, recording the first sighting on the way.

    A login older than this check, or one made in a terminal, has no start time yet: the count
    starts with this call, and the notice waits for a later probe."""
    model_cfg = settings.get('model') or {}
    if not claude_auth.login_then_token():
        return False
    if not claude_auth.backup_missing(settings) or model_cfg.get(claude_auth.BACKUP_REMINDED):
        return False
    if model_cfg.get(claude_auth.BACKUP_SINCE):
        return True
    settings.setdefault('model', {})[claude_auth.BACKUP_SINCE] = int(time.time())
    config.write_settings(settings)
    return False


def _claude_backup_soon() -> None:
    """Remind once per sign-in when Claude Code runs on a claude.ai login with no backup token.

    Connecting Claude signs in first and adds the token as a second step, so an owner who
    stopped after step one has nothing to fall back on. The engine probe calls this. Settings are
    written only when the state moves: first seen missing, then reminded."""
    settings = config.read_settings()
    notice_key = claude_auth.backup_remind_key(settings) if _backup_reminder_due(settings) else ''
    if notice_key:
        settings.setdefault('model', {})[claude_auth.BACKUP_REMINDED] = True
        config.write_settings(settings)
        model_signin.important_notice(localefmt.chu(_NO_BACKUP_VI, _NO_BACKUP_EN), notice_key)


def _has_browser_session(request) -> bool:
    """True when the request carries a real, signed-in browser session cookie."""
    return config.valid_session(request.cookies.get('naota_session', ''))


def _refresh_hub_and_codex():
    """After packs or tools changed: forget the hub cache and rewrite the Codex profile."""
    return mcp_hub.invalidate_cache(), _deps.write_codex_profile()
