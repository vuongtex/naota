"""Who gets past the door of the owner's own channels.

    python tests/run.py owner_doorman      (offline)

Slack, WhatsApp, Discord, Lark and the owner's Zalo bot answer an unknown person with a pairing code.
That used to be decided only when a turn was about to start, and slash commands are not turns: anybody
who found the bot could type /memory, /tasks or /usage and read the owner's data. Pictures, files and
voice notes had been downloaded by then too.

The doorman now stands at the entry of each transport. For all five, with events shaped like the
platform sends them, this file checks that
  - a stranger's command, /stop, plain message and attachment reach no command, turn or download, and
    that one notice goes out, in the thread they wrote in;
  - somebody the owner allowed notices nothing;
  - a doorman that fails lets nobody in;
  - a customer bot, which has no doorman, serves everybody as before.
"""

from _paths import SERVER, main_family_source  # noqa: F401
import asyncio, json, os, tempfile  # noqa: E401

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-doorman-'))

import discord_bot, lark_bot, owner_channels, slack_bot, whatsapp_bot, zalo_bot  # noqa: E401,E402
from routes import owner_chat_channels  # noqa: E402

failed = []


def check(label, passed, seen=None):
    print(f'ok   {label}' if passed else f'FAIL {label}  {seen!r}')
    if not passed:
        failed.append(label)


GUEST, OWNER = 'guest-1', 'owner-1'


def slack_event(who, text, attachment):
    event = {'type': 'message', 'channel': 'C7', 'channel_type': 'channel', 'user': who, 'ts': '17.5'}
    event['text'] = '<@UME> ' + text.replace('/', '!', 1)
    return {**event, 'files': [{'name': 'price.pdf'}]} if attachment else event


def discord_event(who, text, attachment):
    content = text.replace('/', '!', 1)
    event = {'id': '900', 'type': 0, 'channel_id': 'DM7', 'content': content}
    event['author'] = {'id': who, 'username': who}
    return {**event, 'attachments': [{'filename': 'price.pdf'}]} if attachment else event


def lark_event(who, text, attachment):
    message = {'message_id': 'om_7', 'chat_id': 'oc_7', 'chat_type': 'p2p', 'message_type': 'text'}
    message['content'] = json.dumps({'text': text})
    if attachment:
        message.update(message_type='audio', content=json.dumps({'file_key': 'k'}))
    sender = {'sender_type': 'user', 'sender_id': {'open_id': who}}
    header = {'event_type': 'im.message.receive_v1', 'event_id': 'ev-7'}
    return {'header': header, 'event': {'sender': sender, 'message': message}}


def whatsapp_event(who, text, attachment):
    if attachment:
        return {'id': 'wamid.7', 'from': who, 'type': 'audio', 'audio': {'id': '5'}}
    return {'id': 'wamid.7', 'from': who, 'type': 'text', 'text': {'body': text}}


def zalo_event(who, text, attachment):
    event = {'message_id': 'z7', 'chat': {'id': who, 'chat_type': 'PRIVATE'}, 'from': {'id': who}}
    return {**event, 'photo': 'https://files.test/p.jpg'} if attachment else {**event, 'text': text}


# name: (new bot, event maker, how the transport receives it, its reader of files and voice)
TRANSPORTS = {
    'Slack': (
        lambda: slack_bot.SlackBot('xoxb-1 xapp-1', '', None),
        slack_event,
        lambda bot, event: bot._on_event(None, event),
        '_attachments_note',
    ),
    'Discord': (
        lambda: discord_bot.DiscordBot('Bot token', '', None),
        discord_event,
        lambda bot, event: bot._on_message(None, event),
        '_ingest_files',
    ),
    'Lark': (
        lambda: lark_bot.LarkBot({'app_id': 'a', 'app_secret': 'b'}, '', None),
        lark_event,
        lambda bot, event: bot._on_event(None, event),
        'message_text',
    ),
    'WhatsApp': (
        lambda: whatsapp_bot.WhatsAppBot(
            {'phone_number_id': '1', 'access_token': 'EAA' + 'x' * 40, 'app_secret': 'c' * 32}, '', None
        ),
        whatsapp_event,
        lambda bot, event: bot._on_message(event, {}),
        '_message_text',
    ),
    'Zalo': (
        lambda: zalo_bot.ZaloBot('token', '', None, None),
        zalo_event,
        lambda bot, event: bot._take_message(
            None, 'message.image.received' if 'photo' in event else 'message.text.received', event
        ),
        '_ingest_attachment',
    ),
}


def visit(name, who, text='', attachment=False, doorman=None):
    """Deliver one message to a fresh bot and report what it caused, as {what: [...]}."""
    make, event_of, deliver, reader_name = TRANSPORTS[name]
    happened = {'commands': [], 'turns': [], 'reads': [], 'said': []}

    async def run():
        bot = make()
        bot.doorman = doorman
        bot.bot_id = 'UME'

        async def say(client, chat, words, *_rest, **_named):
            where = getattr(bot, '_thread', {}).get(chat)
            happened['said'].append((words, where) if name == 'Slack' else words)

        async def command(cmd, arg, chat, meta):
            happened['commands'].append(cmd)
            return {'reply': ''}

        real_reader = getattr(bot, reader_name)

        async def reader(*args, **named):
            if attachment:
                happened['reads'].append(name)
                return 'what the file says'
            return await real_reader(*args, **named)

        async def quiet(*_args, **_named):
            return ''

        bot._send, bot.command_fn = say, command
        bot._mark_read = bot._display_name = quiet
        setattr(bot, reader_name, reader)
        bot._chay_luot = lambda client, chat, words, meta=None: happened['turns'].append(words)
        await deliver(bot, event_of(who, text, attachment))
        if getattr(bot, '_client', None):
            await bot._client.aclose()

    asyncio.run(run())
    return happened


def only_owner(meta):
    return None if OWNER in (meta.get('user_id'), meta.get('chat_id')) else 'your code: 4821'


def unreadable(_meta):
    raise OSError('settings.json')


for transport in TRANSPORTS:
    notice = [('your code: 4821', '17.5')] if transport == 'Slack' else ['your code: 4821']
    turned_away = {'commands': [], 'turns': [], 'reads': [], 'said': notice}
    for what in ({'text': '/memory'}, {'text': '/stop'}, {'text': 'hello'}, {'attachment': True}):
        seen = visit(transport, GUEST, doorman=only_owner, **what)
        check(f'{transport}: a stranger with {what} only gets the notice', seen == turned_away, seen)

    seen = visit(transport, OWNER, '/usage', doorman=only_owner)
    check(f"{transport}: an allowed person's command runs", seen['commands'] == ['usage'], seen)
    seen = visit(transport, OWNER, 'hello', doorman=only_owner)
    check(f'{transport}: ... and so does their message', len(seen['turns']) == 1, seen)
    seen = visit(transport, OWNER, attachment=True, doorman=only_owner)
    check(
        f'{transport}: ... and their attachment is read',
        seen['reads'] == [transport] and len(seen['turns']) == 1,
        seen,
    )

    seen = visit(transport, OWNER, '/usage', doorman=unreadable)
    check(f'{transport}: a failing doorman lets nobody in, silently', not any(seen.values()), seen)
    seen = visit(transport, GUEST, '/usage', doorman=lambda meta: '')
    check(f'{transport}: an empty notice means silence', not any(seen.values()), seen)

    seen = visit(transport, GUEST, '/id')
    check(f'{transport}: a customer bot answers /id for everybody', seen['commands'] == ['id'], seen)
    seen = visit(transport, GUEST, attachment=True)
    check(f"{transport}: ... and reads everybody's files", seen['reads'] == [transport], seen)


# ---- the real doormen -------------------------------------------------------------------------
for channel in owner_channels.ALL:
    channel.queue.clear()
    channel.allowed = lambda: {OWNER}
    first = channel.doorman({'user_id': GUEST, 'chat_id': GUEST, 'user_name': 'Lan'})
    code = str((channel.queue.get(GUEST) or {}).get('ma'))
    check(f'{channel.key}: a stranger joins the queue and is told their code', code in str(first), first)
    again = channel.doorman({'user_id': GUEST, 'chat_id': GUEST})
    check(f'{channel.key}: ... and is not told again a moment later', again == '', again)
    check(
        f'{channel.key}: the allowed person passes, and no longer once removed',
        channel.doorman({'user_id': OWNER, 'chat_id': OWNER}) is None
        and setattr(channel, 'allowed', set) is None
        and channel.precheck('hi', {'user_id': OWNER, 'chat_id': OWNER}) is not None,
    )
    del channel.allowed

real_settings = owner_chat_channels.cfgmod.read_settings
try:
    for listed, passes in ((OWNER, True), ('', False)):
        owner_chat_channels.cfgmod.read_settings = lambda listed=listed: {'zalo_bot': {'chat_id': listed}}
        check(
            f"the owner's Zalo bot with list {listed!r}: {'lets' if passes else 'does not let'} the owner in",
            (owner_chat_channels.zalo_doorman({'chat_id': OWNER}) is None) == passes,
        )
finally:
    owner_chat_channels.cfgmod.read_settings = real_settings
owner_chat_channels.PAIRING_QUEUE.clear()

wiring = (SERVER / 'owner_channels.py').read_text(encoding='utf-8')
check('every owner channel starts with its doorman', 'started.doorman = self.doorman' in wiring)
check(
    "the owner's Zalo bot starts with its doorman",
    '_ZALO_BOT.doorman = _zalo_doorman' in main_family_source(),
)

if failed:
    raise SystemExit(f'\n{len(failed)} failed')
print('\nAll passed.')
