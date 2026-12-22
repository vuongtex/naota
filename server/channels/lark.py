"""Lark / Feishu channel: a dedicated customer bot running on `lark_bot.LarkBot`.

It uses the same transport as the owner's Lark control channel, a long-lived WebSocket that Naota
dials OUT to Lark, so it runs on a laptop or behind NAT without any public URL.

The account secret holds one Lark custom app's App ID and App Secret in a single string,
"cli_... SECRET", since the channel-account store keeps exactly one encrypted secret per account
(Slack's two tokens use the same trick). An optional third word, "lark" or "feishu", pins the
cloud. Without it Naota tries Lark (international) first and Feishu (mainland China) second: an
app created on one platform does not exist on the other, and owners rarely know their API host.
"""

from __future__ import annotations

import contextlib

import httpx

import localefmt
from channels import KenhSpec

SPEC = KenhSpec(
    id='lark',
    nhan='Lark',
    kind='bot',
    logo='lark',
    mau='#3370FF',
    lay_token=(
        'Tạo một app tự dựng (custom app) ở Lark Developer, bật Bot, chọn nhận sự kiện qua kết nối '
        'dài (persistent connection) và đăng ký im.message.receive_v1, cấp quyền nhắn tin. Rồi dán '
        'App ID và App Secret cách nhau một dấu cách. Mỗi bot một app riêng, không dùng chung app '
        'với kênh admin.'
    ),
    tom_tat='Hợp cho khách doanh nghiệp dùng Lark hoặc Feishu. Vào được nhóm, gửi được ảnh và tài liệu.',
    nang_luc={'nhom': True, 'gui_chu': True, 'gui_file': True},
    en={
        'lay_token': (
            'Create a custom app in the Lark Developer console, enable Bot, choose to receive events '
            'through a persistent connection and subscribe to im.message.receive_v1, and grant the '
            'messaging permissions. Then paste the App ID and App Secret separated by a space. One app '
            'per bot: do not reuse the app of your admin channel.'
        ),
        'tom_tat': 'Good for business customers on Lark or Feishu. Joins groups, sends images and documents.',
    },
)

_CLOUDS = ('lark', 'feishu')
_TOKEN_PATH = '/open-apis/auth/v3/tenant_access_token/internal'
_BOT_INFO_PATH = '/open-apis/bot/v3/info'


def parse_token(raw) -> dict:
    """ "cli_x SECRET [lark|feishu]" -> {"app_id", "app_secret", "domain"}; empty domain tries both."""
    words = str(raw or '').split()
    cloud = words.pop().lower() if words and words[-1].lower() in _CLOUDS else ''
    words += ['', '']
    return {'app_id': words[0], 'app_secret': words[1], 'domain': cloud}


def _other_cloud(domain: str) -> str:
    return 'lark' if domain == 'feishu' else 'feishu'


def _bot_class():
    from lark_bot import LarkBot

    class LarkCustomerBot(LarkBot):
        """LarkBot built from a channel-account token string. With no pinned cloud, a tenant token
        refused on one cloud is tried once on the other, and the cloud that works is kept."""

        def __init__(self, token, *args, **kwargs):
            settings = parse_token(token) if not isinstance(token, dict) else dict(token)
            chosen = settings.get('domain')
            self._domain_pinned = bool(chosen)
            super().__init__({**settings, 'domain': chosen or 'lark'}, *args, **kwargs)

        def _move_to(self, cloud: str) -> None:
            from lark_bot import DOMAINS

            self.domain = cloud
            self.base = DOMAINS[cloud]
            self._domain_pinned = True

        async def _tenant_token(self, client) -> str:
            fetch = super()._tenant_token
            try:
                return await fetch(client)
            except RuntimeError:
                if self._domain_pinned:
                    raise
            self._move_to(_other_cloud(self.domain))
            return await fetch(client)

    return LarkCustomerBot


class _DeferredBot:
    """Makes the bot class only when called, so importing this module never pulls in lark_bot."""

    def __call__(self, *args, **kwargs):
        return _bot_class()(*args, **kwargs)


Transport = _DeferredBot()


def _admin_app_id() -> str:
    admin = {}
    # Without settings there is no admin app it could clash with.
    with contextlib.suppress(Exception):
        from config import read_settings

        admin = read_settings().get('lark') or {}
    return str(admin.get('app_id') or '').strip()


async def _check_cloud(client, domain: str, cred: dict) -> dict:
    from lark_bot import DOMAINS, _explain

    host = DOMAINS[domain]
    login = {'app_id': cred['app_id'], 'app_secret': cred['app_secret']}
    granted = (await client.post(host + _TOKEN_PATH, json=login)).json() or {}
    tenant = granted.get('tenant_access_token')
    if granted.get('code') != 0 or not tenant:
        return {'ok': False, 'why': _explain(granted)}
    auth = {'Authorization': f'Bearer {tenant}'}
    about = (await client.get(host + _BOT_INFO_PATH, headers=auth)).json() or {}
    bot = about.get('bot') or {}
    if about.get('code') != 0 or not bot.get('open_id'):
        return {'ok': False, 'no_bot': True, 'why': _explain(about)}
    return {'ok': True, 'name': str(bot.get('app_name') or '')}


def _refusal(vi: str, en: str) -> dict:
    return {'ok': False, 'error': localefmt.chu(vi, en)}


async def verify_token(token: str) -> dict:
    """Check the App ID / App Secret against Lark (or Feishu) and that the app has Bot enabled."""
    creds = parse_token(token)
    if not (creds['app_id'] and creds['app_secret']):
        return _refusal(
            'Cần App ID (cli_...) và App Secret, cách nhau một dấu cách.',
            'Both are needed: the App ID (cli_...) and the App Secret, separated by a space.',
        )
    if creds['app_id'] == _admin_app_id():
        return _refusal(
            'App này đang chạy kênh admin Lark của bạn. Bot chuyên trách phải dùng một app Lark RIÊNG, '
            'không thì tin nhắn bị chia ngẫu nhiên giữa hai bên.',
            'This app runs your Lark admin channel. A dedicated bot needs a SEPARATE Lark app, otherwise '
            'messages are split at random between the two.',
        )
    candidates = (creds['domain'],) if creds['domain'] else _CLOUDS
    reasons = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for domain in candidates:
                outcome = await _check_cloud(client, domain, creds)
                if outcome['ok']:
                    return {
                        'ok': True,
                        'username': creds['app_id'],
                        'bot_name': outcome['name'] or creds['app_id'],
                        'vao_duoc_nhom': True,
                        'account_type': 'Feishu' if domain == 'feishu' else 'Lark',
                    }
                why = outcome['why']
                if outcome.get('no_bot'):
                    return _refusal(
                        f'App đúng nhưng chưa bật tính năng Bot ({why}). Vào Lark Developer, mục '
                        'Features, bật Bot rồi phát hành lại phiên bản app.',
                        f'The app is right but its Bot feature is off ({why}). In the Lark Developer '
                        'console, Features, turn on Bot and publish a new app version.',
                    )
                reasons.append(why)
    except Exception as e:  # noqa: BLE001 - the owner reads a sentence, not a traceback
        return _refusal(f'Không nối được Lark: {e}', f'Could not reach Lark: {e}')
    joined = '; '.join(reasons)
    return _refusal(
        f'Lark từ chối App ID / App Secret ({joined}). Kiểm tra lại hai giá trị, và app tạo ở '
        'Lark hay Feishu (thêm chữ feishu ở cuối nếu là Feishu).',
        f'Lark refused the App ID / App Secret ({joined}). Check both values, and whether the app '
        'was made on Lark or Feishu (add the word feishu at the end for Feishu).',
    )


def _account_bot(tk: dict):
    """(bot, "") for an account with credentials, or (None, reason) without them."""
    secret = str(tk.get('token') or '').strip()
    if secret:
        return Transport(secret, '', None, giau_trang_thai=True), ''
    return None, localefmt.chu(
        'tài khoản Lark này chưa có App ID / App Secret',
        'this Lark account has no App ID / App Secret yet',
    )


async def gui(tk: dict, chat_id: str, text: str, chat_type: str = 'private'):
    bot, missing = _account_bot(tk)
    return (False, missing) if bot is None else await bot.send_text(chat_id, text)


async def send_file(
    tk: dict, chat_id: str, path: str, caption: str = '', chat_type: str = 'private'
):
    """Send one image or file the owner chose in the inbox; `(ok, error)` like `gui`."""
    bot, missing = _account_bot(tk)
    return (False, missing) if bot is None else await bot.send_file(path, caption, chat=chat_id)
