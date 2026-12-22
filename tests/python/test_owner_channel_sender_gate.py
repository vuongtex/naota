"""A stranger on one of the owner's channels reaches nothing: no command, no file, no voice.

    python tests/run.py owner_channel_sender_gate      (offline)

Slack, WhatsApp, Discord, Lark and the owner's Zalo bot have no allow-list at the transport: the
pairing code is handed out by a check that used to run only before an ordinary message. A slash
command went first, so anyone who found the bot could send /memory, /tasks or /usage and read the
owner's memory index, Kanban board and quota. Files and voice notes were fetched (and transcribed,
which costs money) before the check as well.

What is guarded here:
1. `sender_gate` runs before commands and /stop; the stranger gets the pairing notice once.
2. A gate that raises refuses, and sends nothing.
3. An allowed sender is asked about ONCE per message, even though the channel and `_dispatch`
   both look.
4. Each of the four owner transports asks the gate before it reads files or voice.
5. OwnerChannel wires `gate` into the transport it starts; the owner's Zalo bot gets one too.
6. A customer bot has no gate, so /id and friends behave as before.
"""

from _paths import SERVER, main_family_source  # noqa: F401
import asyncio, os, tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-gate-'))

import bot_gateway, discord_bot, lark_bot, owner_channels, slack_bot, whatsapp_bot  # noqa: E402

_fails: list[str] = []


def check(name, ok, detail=''):
    print('ok   ' + name if ok else f'FAIL {name}  [{detail!r}]')
    if not ok:
        _fails.append(name)


class Bot(bot_gateway.HangLuot):
    """The smallest HangLuot: records what it sends, runs commands and turns into lists."""

    def __init__(self, gate=None):
        self.sender_gate = gate
        self.giau_trang_thai = False
        self.precheck_fn = None
        self._current, self._cho, self._stop = {}, {}, {}
        self.sent, self.commands, self.turns = [], [], []

        async def command(cmd, arg, chat, meta):
            self.commands.append(cmd)
            return {'reply': f'answer to /{cmd}'}

        self.command_fn = command

    async def _send(self, client, chat, text, reply_markup=None):
        self.sent.append(text)

    def _chay_luot(self, client, chat, text, meta):
        self.turns.append(text)


def stranger(meta):
    return {'reply': 'pairing code 1234'}


async def _dispatch_cases():
    out = {}
    for text in ('/memory', '/tasks', '/stop', 'hello'):
        bot = Bot(stranger)
        await bot._dispatch(None, 'C1', text, {'user_id': 'U9'})
        out[text] = (bot.commands, bot.turns, bot.sent)

    def broken(meta):
        raise RuntimeError('settings unreadable')

    bot = Bot(broken)
    await bot._dispatch(None, 'C1', '/memory', {'user_id': 'U9'})
    out['broken'] = (bot.commands, bot.turns, bot.sent)

    asked = []

    def allowed(meta):
        asked.append(meta.get('user_id'))

    bot = Bot(allowed)
    meta = {'user_id': 'U1'}
    refused = await bot._turned_away(None, 'C1', meta)
    await bot._dispatch(None, 'C1', '/usage', meta)
    out['allowed'] = (refused, bot.commands, asked)

    bot = Bot(None)
    await bot._dispatch(None, 'C1', '/id', {'user_id': 'U9'})
    out['customer'] = bot.commands
    return out


got = asyncio.run(_dispatch_cases())
for text in ('/memory', '/tasks', '/stop', 'hello'):
    commands, turns, sent = got[text]
    check(
        f'a stranger sending {text} runs no command and no turn, and gets the pairing notice once',
        commands == [] and turns == [] and sent == ['pairing code 1234'],
        got[text],
    )
check('a gate that raises lets nobody in and says nothing', got['broken'] == ([], [], []), got)
check(
    'an allowed sender is asked about once per message and the command runs',
    got['allowed'] == (False, ['usage'], ['U1']),
    got['allowed'],
)
check('a bot without a gate (customer bot) still runs commands', got['customer'] == ['id'], got)


# ---- 4. every owner transport asks before reading files or voice --------------------------
class Tripwire(Exception):
    pass


def trip(*_a, **_k):
    raise Tripwire("read a stranger's message content")


async def _slack():
    bot = slack_bot.SlackBot('xoxb-1 xapp-1', '', None)
    bot.bot_id = 'UBOT'
    bot.sender_gate = stranger
    sent = []

    async def send(client, chat, text, reply_markup=None, thread_ts=None):
        sent.append((chat, text, bot._thread.get(chat)))

    async def name(client, uid):
        return 'Kim'

    bot._send, bot._display_name = send, name
    bot._readable = trip
    bot._attachments_note = trip
    event = {
        'type': 'message',
        'channel': 'C1',
        'channel_type': 'channel',
        'user': 'U9',
        'text': '<@UBOT> /memory',
        'ts': '5.1',
        'files': [{'name': 'a.pdf'}],
    }
    await bot._on_event(None, event)
    return sent


async def _whatsapp():
    creds = {'phone_number_id': '111', 'access_token': 'EAA' + 'x' * 50, 'app_secret': 'a' * 32}
    bot = whatsapp_bot.WhatsAppBot(creds, '', None)
    bot.sender_gate = stranger
    sent = []

    async def send(client, chat, text, reply_markup=None):
        sent.append((chat, text))

    bot._send = send
    bot._message_text = trip
    voice = {'id': 'wamid.7', 'from': '8490', 'type': 'audio', 'audio': {'id': 'm1'}}
    await bot._on_message(voice, {'8490': 'Lan'})
    if bot._client:
        await bot._client.aclose()
    return sent


async def _discord():
    bot = discord_bot.DiscordBot('Bot tok.en', '', None)
    bot.sender_gate = stranger
    sent = []

    async def send(client, chat, text, reply_markup=None):
        sent.append((chat, text, bot._reply_to.get(chat)))

    bot._send = send
    bot._ingest_files = trip
    message = {
        'id': 'm5',
        'channel_id': 'D1',
        'author': {'id': 'U9', 'username': 'x'},
        'content': '!memory',
        'attachments': [{'filename': 'a.png'}],
    }
    bot._ignored = lambda message, chat: False
    await bot._on_message(None, message)
    return sent


async def _lark():
    bot = lark_bot.LarkBot({'app_id': 'a', 'app_secret': 'b'}, '', None)
    bot.sender_gate = stranger
    sent = []

    async def send(client, chat, text, reply_markup=None):
        sent.append((chat, text))

    bot._send = send
    bot.message_text = trip
    bot._wanted_event = lambda envelope: {'message': {}}
    bot._fresh_meta = lambda event, envelope: {
        'chat_id': 'oc_1',
        'chat_type': 'private',
        'user_id': 'ou_9',
        'message_id': 'om_1',
    }
    await bot._on_event(None, {})
    return sent


for label, case, expect in (
    ('Slack', _slack, [('C1', 'pairing code 1234', '5.1')]),
    ('WhatsApp', _whatsapp, [('8490', 'pairing code 1234')]),
    ('Discord', _discord, [('D1', 'pairing code 1234', None)]),
    ('Lark', _lark, [('oc_1', 'pairing code 1234')]),
):
    try:
        result = asyncio.run(case())
    except Tripwire as exc:
        result = f'tripped: {exc}'
    check(
        f'{label}: a stranger is turned away before files or voice are read',
        result == expect,
        result,
    )


# ---- 5. wiring ---------------------------------------------------------------------------
class FakeTransport:
    sender_gate = None

    def __init__(self, *args, **kwargs):
        pass

    def start(self):
        pass

    def stop(self):
        pass


channel = owner_channels.SLACK
saved = (channel._transport, channel._credentials, channel.deps)
try:
    channel._transport = lambda: FakeTransport
    channel._usable = lambda section: True
    channel._credentials = lambda section: 'x'
    channel.deps = {
        'command': None,
        'stt': None,
        'brain_root_for': lambda key: tempfile.gettempdir(),
    }
    channel.cfg = lambda: {}
    channel.restart()
    gate = getattr(channel.bot, 'sender_gate', None)
    check('OwnerChannel hands its gate to the transport it starts', gate == channel.gate, gate)
    channel.allowed = lambda: {'U1'}
    check('the gate lets an allowed sender through', channel.gate({'user_id': 'U1'}) is None)
    verdict = channel.gate({'user_id': 'U9', 'user_name': 'Lan'})
    check('the gate hands a stranger a pairing notice', bool((verdict or {}).get('reply')), verdict)
finally:
    channel.stop()
    channel._transport, channel._credentials, channel.deps = saved
    for name in ('_usable', 'cfg', 'allowed'):
        channel.__dict__.pop(name, None)

main_src = main_family_source()
check(
    "the owner's Zalo bot gets a sender gate",
    '_ZALO_BOT.sender_gate = _zalo_gate' in main_src,
)

if _fails:
    raise SystemExit(f'{len(_fails)} failed: {_fails}')
print('all ok')
