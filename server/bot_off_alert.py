"""Ring the owner when customers write to a Page whose bot is switched off.

Meta delivers a Page's messages to one webhook whether or not a bot answers there. With the bot off
nothing took them: they reached neither the inbox nor the bell, so a bot switched off by mistake
stayed silent all night while customers waited. The bell now rings at the first such message and
again every `REPEAT_S` while the bot stays off. Switching the bot on and off starts over.

It only tells: the bot stays off and nobody is answered.
"""

from __future__ import annotations

import asyncio
import sys
import time
from typing import Optional

import localefmt

REPEAT_S = 12 * 3600  # a bot off on purpose reminds twice a day, not at every message

# (bot id, when its record last changed) -> when the bell last rang
_rung: dict = {}


def off_bot_of(channel: str, external_id: str) -> Optional[dict]:
    """The switched-off bot that serves this channel account, or None. An account with no bot, or
    with a bot that is on (it may be restarting this very second), gives None."""
    import channel_accounts
    import chatbot_store

    wanted = str(external_id or '')
    if not wanted:
        return None
    for account in channel_accounts.list_accounts(channel):
        meta = account.get('meta') or {}
        if wanted not in (str(account.get('external_id') or ''), str(meta.get('ig_id') or '')):
            continue
        bots = chatbot_store.bots_using_account(account['id'])
        if bots and not any(bot.get('enabled') for bot in bots):
            return {**bots[0], 'page_label': account.get('label') or ''}
    return None


def due(bot: dict, now: Optional[float] = None) -> bool:
    """True when the bell should ring for this bot now; the ring is then noted."""
    moment = time.time() if now is None else float(now)
    key = (str(bot.get('id') or ''), bot.get('updated_at') or 0)
    last = _rung.get(key)
    if last is not None and moment - last < REPEAT_S:
        return False
    for old in [k for k in _rung if k[0] == key[0]]:
        del _rung[old]
    _rung[key] = moment
    return True


def message(bot: dict) -> str:
    name = str(bot.get('name') or bot.get('id') or '')
    page = str(bot.get('page_label') or name)
    return localefmt.chu(
        f'Bot {name} đang tắt mà khách vẫn nhắn\n\n'
        f'Khách vừa nhắn vào {page} nhưng bot đang tắt, nên chưa ai trả lời và tin chưa vào Hộp thư.\n\n'
        'Mở trang Chatbot, tab Các bot, bật lại bot. Muốn lấy lại tin của 24 giờ qua thì bấm Tự sửa ở '
        'thẻ Nối với Meta.',
        f'Bot {name} is off while customers are writing\n\n'
        f'A customer just wrote to {page}, but the bot is off, so nobody answered and the message is '
        'not in the Inbox.\n\n'
        'Open the Chatbot page, Bots tab, and switch the bot on. To bring back the messages of the last '
        '24 hours, click Auto fix on the Meta card.',
    )


async def customer_wrote(channel: str, external_id: str) -> bool:
    """A customer message came in for an account no bot runs on. Returns True when the bell rang.
    Never raises: an alert must not cost the webhook its answer."""
    try:
        bot = await asyncio.to_thread(off_bot_of, channel, external_id)
        if not bot or not due(bot):
            return False
        import chatbot_runtime

        notify = chatbot_runtime._deps.get('notify')
        if not notify:
            return False
        try:
            outcome = notify(message(bot), fault=f'bot-off:{bot.get("id")}')
        except TypeError:
            outcome = notify(message(bot))  # an older notify takes the text only
        chatbot_runtime._fire(outcome)
        return True
    except Exception as e:  # noqa: BLE001
        print(f'[bot off alert] {type(e).__name__}: {e}', file=sys.stderr)
        return False
