"""A Page whose bot is switched off rings the owner when a customer writes.

    python tests/run.py bot_off_alert      (offline)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-bot-off-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import bot_off_alert as alert, channel_accounts, chatbot_runtime, chatbot_store  # noqa: E402
import messenger_bot as mb  # noqa: E402

fails = []


def check(name, cond, more=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{more}]'))
    if not cond:
        fails.append(name)


PAGE, IG = '281600000000001', '17840000000000001'
bot = {'id': 'bot_a', 'name': 'Shop', 'enabled': False, 'updated_at': 100.0}
account = {'id': 'acc_a', 'label': 'Trang Shop', 'external_id': PAGE, 'meta': {'ig_id': IG}}
channel_accounts.list_accounts = lambda channel='', brain='': [account]
serving = [bot]
chatbot_store.bots_using_account = lambda account_id: list(serving)
rang = []


async def notify(message, **_kw):
    rang.append(message)


chatbot_runtime._deps['notify'] = notify


def hook(event, obj='page', entry_id=PAGE, field='messaging'):
    """Send one webhook event and return how many times the bell rang for it."""
    before = len(rang)

    async def go():
        await mb.handle_webhook({'object': obj, 'entry': [{'id': entry_id, field: [event]}]})
        await asyncio.sleep(0.2)

    asyncio.run(go())
    return len(rang) - before


text = {'sender': {'id': '1'}, 'message': {'mid': 'm1', 'text': 'Shop ơi'}}
echo = {'sender': {'id': PAGE}, 'message': {'mid': 'm2', 'text': 'Dạ', 'is_echo': True}}

check('the Page\'s own message does not ring', hook(echo) == 0)
check('a read receipt does not ring', hook({'sender': {'id': '1'}, 'read': {}}) == 0)
check('the first customer message rings', hook(text) == 1)
check('the bell names the bot and the Page', 'Shop' in rang[-1] and 'Trang Shop' in rang[-1], rang)
check('the next messages stay quiet', hook(text) == 0)
bot['updated_at'] = 200.0
check('switched on and off again: rings again', hook(text) == 1)
check('Instagram of the same Page shares that ring', hook(text, 'instagram', IG) == 0)
bot['updated_at'] = 300.0
check('an Instagram message rings on its own', hook(text, 'instagram', IG) == 1)
bot['updated_at'] = 400.0
check('a chat another app holds rings too', hook(text, field='standby') == 1)
bot['updated_at'] = 500.0
bot['enabled'] = True
check('a bot that is on (restarting) does not ring', hook(text) == 0)
bot['enabled'] = False
serving.clear()
check('an account with no bot does not ring', hook(text) == 0)
serving.append(bot)
check('an unknown Page does not ring', hook(text, entry_id='999') == 0)

alert._rung.clear()
check('due once', alert.due(bot, 1000.0) and not alert.due(bot, 1000.0 + alert.REPEAT_S - 1))
check('due again after the repeat time', alert.due(bot, 1000.0 + alert.REPEAT_S))
check('one note kept per bot', len(alert._rung) == 1, alert._rung)


def broken(channel='', brain=''):
    raise OSError('disk')


channel_accounts.list_accounts = broken
check('a store error costs nothing', hook(text) == 0)

if fails:
    print(f'FAILED: {len(fails)}')
    sys.exit(1)
print('OK - test_bot_off_alert: all pass')
