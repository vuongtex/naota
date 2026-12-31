"""Messenger channel: a Facebook Page inbox answered by a dedicated bot over Meta's Messenger Platform.

Incoming events reach ``messenger_bot.MessengerBot`` through the ``/messenger/webhook`` route.
The channel-account store holds one encrypted secret per account, so a Page's three credentials
travel as one space-separated string, "<page id> <page access token> <app secret>", which
``messenger_bot.split_credentials`` takes apart by the shape of each piece.
"""

from __future__ import annotations

import channels
import localefmt

# Networks answered here: the Pages' own inbox, plus Instagram DMs and comments.
NETWORKS = ('facebook', 'instagram')

_ENGLISH = {
    'lay_token': (
        'Naota needs an HTTPS domain. On developers.facebook.com create an app, add the '
        'Messenger product, connect your Facebook Page, set the webhook with the address and '
        'verify token shown below (tick messages, messaging_postbacks, message_echoes and feed), '
        'then paste three things separated by spaces: the Page ID, the Page token, the App '
        'secret.'
    ),
    'tom_tat': (
        'Your Facebook Page inbox and comments. Private chats only; no message once 24 hours '
        "have passed since the customer's last one. Replying to the public needs the Meta app "
        'switched to Live.'
    ),
}

SPEC = channels.KenhSpec(
    id='messenger',
    nhan='Messenger',
    kind='bot',
    logo='messenger',
    mau='#0866FF',
    lay_token=(
        'Cần Naota có tên miền HTTPS. Ở developers.facebook.com tạo app, thêm sản phẩm Messenger, gắn '
        'Fanpage, đặt webhook bằng địa chỉ và mã xác minh hiện bên dưới (tick messages và '
        'messaging_postbacks, message_echoes, feed), rồi dán ba thứ cách nhau dấu cách: Page ID, token '
        'Trang, App secret.'
    ),
    tom_tat=(
        'Hộp thư và bình luận Fanpage Facebook. Chỉ chat riêng; ngoài 24 giờ kể từ tin cuối của khách '
        'thì không nhắn lại được. Trả lời người ngoài cần chuyển app Meta sang chế độ Live.'
    ),
    nang_luc={'nhom': False, 'gui_chu': True, 'gui_file': True},
    en=_ENGLISH,
)

# Route Meta posts to; GET /channels/webhook-info shows it on the Channels form beside the token.
WEBHOOK_PATH = '/messenger/webhook'
# Step-by-step guide behind the add-account form: a file name under docs/ (vi) and docs/en/ (en).
GUIDE = {'vi': '31-messenger-tung-buoc.md', 'en': '31-messenger-step-by-step.md'}
# Pages are linked by Facebook Login on a Connections card, which also installs the webhook; the
# add-account form sends owners there, and a Page linked that way is already a channel here.
CONNECT_CARD = True
# Every Page arrives on the same webhook route, so a running bot spends no connection or poller on
# each one; that lets one bot hold 100 Pages instead of the usual 20. Instagram rides on its Page's
# channel account and falls under the same limit.
MAX_ACCOUNTS_PER_BOT = 100

# Each credential piece as (name in the "missing" message, key returned by split_credentials).
_CREDENTIAL_PIECES = (
    ('Page ID', 'page_id'),
    ('Page access token', 'access_token'),
    ('App secret', 'app_secret'),
)


def _bot_class():
    import messenger_bot

    return messenger_bot.MessengerBot


class _DeferredBot:
    """Acts like the bot class but imports messenger_bot only once a bot is actually built."""

    def __call__(self, *args, **kwargs):
        return _bot_class()(*args, **kwargs)


Transport = _DeferredBot()


async def verify_token(token: str) -> dict:
    import httpx
    import messenger_bot

    creds = messenger_bot.split_credentials(token)
    absent = ', '.join(name for name, key in _CREDENTIAL_PIECES if not creds.get(key))
    if absent:
        return {'ok': False, 'error': localefmt.chu('Còn thiếu: ' + absent, 'Missing: ' + absent)}
    async with httpx.AsyncClient(timeout=15) as client:
        info = await messenger_bot.whoami(
            client, creds['page_id'], creds['access_token'], creds['app_secret']
        )
    if info.get('ok'):
        return {
            'ok': True,
            'username': info.get('username', ''),
            'bot_name': info.get('bot_name', ''),
            'vao_duoc_nhom': False,
            'account_type': '',
        }
    return {'ok': False, 'error': info.get('error', '')}


def _account_bot(tk: dict):
    """Return (bot, None), or (None, failure tuple) if the account has no credentials stored."""
    stored = str(tk.get('token') or '').strip()
    if stored:
        return _bot_class()(stored, '', None, giau_trang_thai=True), None
    reason = localefmt.chu(
        'tài khoản Messenger này chưa có thông tin đăng nhập',
        'this Messenger account has no credentials yet',
    )
    return None, (False, reason)


async def gui(
    tk: dict, chat_id: str, text: str, chat_type: str = 'private', reply_comment: dict = None
):
    """Send text to a chat. Given ``reply_comment`` ({"id", "name"}, since 2026-11-30), the reply is
    posted under that single comment in a comment thread instead."""
    bot, failure = _account_bot(tk)
    if failure:
        return failure
    extra = {'reply_comment': reply_comment} if reply_comment else {}
    return await bot.send_text(chat_id, text, **extra)


async def send_file(
    tk: dict, chat_id: str, path: str, caption: str = '', chat_type: str = 'private'
):
    """Send one image or file picked by the owner in the inbox; ``(ok, error)`` as with ``gui``."""
    bot, failure = _account_bot(tk)
    if failure:
        return failure
    return await bot.send_file(path, caption, chat=chat_id)


async def send_album(tk: dict, chat_id: str, paths: list) -> tuple:
    """Several pictures of the owner as one message; see ``MessengerBot.send_album``."""
    bot, failure = _account_bot(tk)
    if failure:
        return [], ''  # sending them one by one reports the same problem
    return await bot.send_album(chat_id, paths)
