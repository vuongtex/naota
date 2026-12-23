"""The owner's Zalo admin bot: its agents, and where its chats appear on the Partners page.

    python tests/python/test_zalo_admin_agent_history.py        (offline, throwaway brains)

From the owner: "khi giao bot Zalo làm kênh admin ... nó không hiện lịch sử chat lên trên Naota,
nhất là nối với một agent. Khi mà nối agent với cả bot Zalo đấy thì nó không hiện kênh admin lên
trên chat." This file pins the behaviour through the real Zalo admin functions and the real shell
(`_tg_answer`); only the model engine is a fake.
  1. `@<agent> ...` and /agent on the Zalo admin bot reach that agent, as on Telegram.
  2. Zalo commands (/reset, /stop, /agent) act on the session Zalo turns use (`zalo:<id>`).
  3. Storage and listing: Naota Core's history has the plain admin chats, an agent's history has
     the admin chats routed to it (`<channel>@<slug>`), and an older agent chat gets relabelled on
     its next turn.
  4. A dedicated bot can neither verify nor poll with the admin bot's token.
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401
import asyncio, contextlib, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-zalo-admin-')
os.environ['BRAINS_DIR'] = tempfile.mkdtemp(prefix='naota-zalo-admin-brains-')
os.environ['NAOTA_ALLOWED_HOSTS'] = (
    'testserver'  # the TestClient host, as in test_workflow_runs_api.py
)

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import main, naota_core# noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
from routes import channels as channels_routes  # noqa: E402

failed_labels = []


def expect(label, passed, shown=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{shown!r}]'))
    if not passed:
        failed_labels.append(label)


def add_agent(brain, slug, name, body):
    folder = Path(brain) / 'agents'
    folder.mkdir(parents=True, exist_ok=True)
    card = f'---\ntype: agent\nname: {name}\nrole: helper\n---\n{body}\n'
    (folder / f'{slug}.md').write_text(card, encoding='utf-8')


def update_settings(change):
    settings = main.cfgmod.read_settings()
    change(settings)
    main.cfgmod.write_settings(settings)


BRAIN = str(main._default_brain_dir())
add_agent(BRAIN, 'writer', 'Writer', 'WRITER ROLE BODY')
OWNER, STRANGER = 'abc123', 'fff999'
ADMIN_TOKEN = '111:zalo-admin'
OWNER_KEY = 'zalo:' + OWNER
OWNER_WRITER_KEY = OWNER_KEY + '@writer'
update_settings(
    lambda s: s.__setitem__('zalo_bot', {'enabled': False, 'token': ADMIN_TOKEN, 'chat_id': OWNER})
)


class StubClaude:
    turns = []

    def __init__(self, **options):
        self.system_prompt = options.get('system_prompt') or ''
        self.model = self.session_id = None

    def reset_session(self):
        self.session_id = None

    async def query(self, prompt):
        StubClaude.turns.append({'prompt': prompt, 'system_prompt': self.system_prompt})
        yield {'type': 'text', 'content': 'Done.'}
        yield {
            'type': 'final',
            'content': 'Done.',
            'session_id': 'fake-1',
            'tokens_in': 1,
            'tokens_out': 1,
            'cost_usd': 0,
        }


def last_system_prompt():
    return StubClaude.turns[-1]['system_prompt']


class SkipEverything:
    def prepare(self, *args, **kwargs):
        return SimpleNamespace(action='skip', system_prompt='')


async def async_noop(*args, **kwargs):
    return None


def ignore(*args, **kwargs):
    return None


main._FAST_PATH = SkipEverything()
main._get_adaptive_context = lambda: SkipEverything()
main.claude_engine = lambda **options: StubClaude(**options)
main._apply_mcp = ignore
main._chat_provider = lambda model_config: ('anthropic-cli', 'cli', '', 'opus')
main.build_system_prompt = lambda *a, **k: 'NAOTA MAIN PROMPT'
main.usage_store.record = ignore
main.channel_context.collect_turn_files = lambda *a, **k: []
main._schedule_cancel_action = async_noop
main.learn_feature.enqueue = async_noop


def say_on_zalo(text, chat=OWNER):
    return asyncio.run(main._zalo_answer(text, {'chat_id': chat}))


def zalo_command(name, argument='', chat=OWNER):
    return asyncio.run(main._zalo_command(name, argument, chat, {'chat_id': chat}))


store = main.get_store()


def stored_channel(key):
    session_id = main._TG_SID_MAP.get(key)
    if not session_id:
        return None
    return (store.get_session(session_id) or {}).get('channel')


# Part 1: agents through the Zalo admin bot.
expect(
    "an allowed Zalo chat (prefixed key) is the owner's; a stranger and a bare Telegram id are not",
    main._tg_owner_chat(OWNER_KEY)
    and not main._tg_owner_chat('zalo:' + STRANGER)
    and not main._tg_owner_chat(OWNER),
)
reply = say_on_zalo('@Writer draft a post')
expect(
    '@<agent> on Zalo runs a turn of that agent and the reply carries its name',
    'WRITER ROLE BODY' in last_system_prompt()
    and isinstance(reply, dict)
    and reply['text'].startswith('🤝 Writer'),
    reply,
)
expect(
    "@<agent> on Zalo uses the agent's own conversation, stored as zalo@writer",
    stored_channel(OWNER_WRITER_KEY) == 'zalo@writer',
    stored_channel(OWNER_WRITER_KEY),
)
say_on_zalo('plain question')
expect(
    'without a mention Naota answers and the chat is stored as plain zalo',
    'NAOTA MAIN PROMPT' in last_system_prompt() and stored_channel(OWNER_KEY) == 'zalo',
    stored_channel(OWNER_KEY),
)
precheck = main._zalo_precheck('@Nobody hi', {'chat_id': OWNER})
expect(
    'an unknown mention from the owner gets the agent list before any turn',
    isinstance(precheck, dict) and 'Writer' in precheck.get('reply', ''),
    precheck,
)
expect(
    'an ordinary owner message passes the precheck',
    main._zalo_precheck('hello', {'chat_id': OWNER}) is None,
)
precheck = main._zalo_precheck('@Nobody hi', {'chat_id': STRANGER})
expect(
    'a stranger gets the pairing code and never the agent list',
    isinstance(precheck, dict)
    and 'Writer' not in precheck.get('reply', '')
    and precheck.get('reply'),
    precheck,
)
say_on_zalo('@Writer hi', chat=STRANGER)
expect("a stranger's mention does not reach any agent", 'NAOTA MAIN PROMPT' in last_system_prompt())

# Part 2: commands act on the session the Zalo turns use.
picked = zalo_command('agent', 'writer')
expect(
    '/agent on Zalo is stored under the zalo:<id> key',
    main._TG_AGENT_MAP.get(OWNER_KEY, {}).get('slug') == 'writer'
    and OWNER not in main._TG_AGENT_MAP,
    picked,
)
say_on_zalo('next message without a mention')
expect(
    'after /agent a message without mention goes to the agent',
    'WRITER ROLE BODY' in last_system_prompt(),
)
zalo_command('agent', 'off')
expect('/agent off on Zalo clears the choice', OWNER_KEY not in main._TG_AGENT_MAP)
expect(
    'before /reset the Zalo chat has a stored conversation', bool(main._TG_SID_MAP.get(OWNER_KEY))
)
zalo_command('reset')
expect(
    '/reset on Zalo restarts the REAL Zalo session and its agent session',
    not main._TG_SID_MAP.get(OWNER_KEY) and not main._TG_SID_MAP.get(OWNER_WRITER_KEY),
)
cancelled_tags = []
real_cancel_all = main.cancel_all
main.cancel_all = cancelled_tags.append
zalo_command('stop')
main.cancel_all = real_cancel_all
expect(
    '/stop on Zalo cancels the tag the Zalo turn runs under',
    cancelled_tags == ['telegram:zalo:' + OWNER],
    cancelled_tags,
)
server_main = main_family_source()
restart_zalo = server_main[server_main.index('def restart_zalo_bot():') :]
restart_zalo = restart_zalo[: restart_zalo.index('\n\n\n')]
expect(
    'the Zalo admin bot is hooked to _zalo_answer and _zalo_command',
    '_zalo_answer, _zalo_command' in restart_zalo,
)

# Part 3: histories on the Partners page.
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(main.app)
brain_key = main._brain_key(BRAIN)


def new_session(title, channel):
    return store.create_session(brain=brain_key, engine='cli', title=title, channel=channel)


core_web = new_session('core web', naota_core.CHANNEL)
writer_web = new_session('writer web', 'agent:writer')
say_on_zalo('@Writer second post')
say_on_zalo('plain again')
zalo_writer_chat = main._TG_SID_MAP.get(OWNER_WRITER_KEY)
zalo_plain_chat = main._TG_SID_MAP.get(OWNER_KEY)
telegram_chat = new_session('tg', 'telegram')


def session_ids(**params):
    query = {'brain': 'brain', **params}
    return [row['id'] for row in client.get('/sessions', params=query).json()['sessions']]


def history(channel, **extra):
    return set(session_ids(channel=channel, limit=50, **extra))


core_history = history(naota_core.CHANNEL, bots=1)
expect(
    "Naota Core's history has the plain admin chats (Zalo, Telegram) and its own web chat",
    {core_web, zalo_plain_chat, telegram_chat} <= core_history
    and zalo_writer_chat not in core_history,
    core_history,
)
writer_history = history('agent:writer', bots=1)
expect(
    "the agent's history has the Zalo chat routed to it, not Naota's chats",
    {writer_web, zalo_writer_chat} <= writer_history
    and zalo_plain_chat not in writer_history
    and telegram_chat not in writer_history,
    writer_history,
)
expect(
    'opening the agent (limit=1, no bots) still lands on its web chat, never the Zalo one',
    session_ids(channel='agent:writer', limit=1) == [writer_web],
)
chats_page = set(session_ids(limit=50))
expect(
    'the Chats page still lists the admin chats as it did',
    {zalo_plain_chat, telegram_chat, zalo_writer_chat} <= chats_page,
    chats_page,
)

# An agent chat saved before the fix (plain "telegram") takes the agent label on its next turn.
older_chat = new_session('old agent chat', 'telegram')
agent_session = main._tg_session('777@writer')
agent_session['sid'] = older_chat
reused = main._tg_conv_sid(store, agent_session, BRAIN, 'cli', 'opus', channel='telegram@writer')
expect(
    'an older agent chat is kept and relabelled telegram@writer',
    reused == older_chat and store.get_session(older_chat)['channel'] == 'telegram@writer',
    store.get_session(older_chat),
)
plain_chat = new_session('plain tg', 'telegram')
plain_session = main._tg_session('778')
plain_session['sid'] = plain_chat
main._tg_conv_sid(store, plain_session, BRAIN, 'cli', 'opus', channel='telegram')
expect('a plain admin chat keeps its label', store.get_session(plain_chat)['channel'] == 'telegram')
label_for = main._owner_store_channel
expect(
    'the stored label is <channel>@<slug> with an agent and the bare channel without',
    label_for('zalo', {'slug': 'writer'}) == 'zalo@writer'
    and label_for('zalo', None) == 'zalo'
    and label_for('cli', {'slug': 'writer'}) == 'cli@writer',
)
sessions_ui = (Path(ROOT) / 'dashboard' / 'sessions-ui.js').read_text(encoding='utf-8')
expect(
    'history rows name an admin chat by its app and hide the @<slug> part',
    "channelFilter && channelId === channelFilter ? '' : channelId.split('@')[0];" in sessions_ui,
)

# Part 4: a dedicated bot never shares the admin bot's token.
channels_routes._DEPS = channels_routes.ChannelsDeps(
    bot_status=lambda b: {}, main_bot_token=lambda: '', main_zalo_token=lambda: ADMIN_TOKEN
)
verdict = asyncio.run(channels_routes.verify_token('zalo', ADMIN_TOKEN))
expect(
    'verify refuses the Zalo admin token for a dedicated bot',
    isinstance(verdict, dict)
    and verdict.get('ok') is False
    and '/agent' in verdict.get('error', ''),
    verdict,
)
update_settings(lambda s: s['zalo_bot'].__setitem__('enabled', True))
expect(
    'only admin bots that are switched on count as admin tokens',
    main._admin_bot_tokens() == {'zalo': ADMIN_TOKEN},
    main._admin_bot_tokens(),
)
chatbot_runtime._deps.update(
    admin_tokens=main._admin_bot_tokens,
    brain_root=lambda brain: BRAIN,
    read_agent=lambda brain, slug: ({'name': 'Writer'}, 'WRITER ROLE BODY'),
)
import channels, chatbot_store  # noqa: E401,E402

connectors = []


class FakeConnector:
    """A channel connector that only remembers its token and whether it runs."""

    def __init__(self, token, allowed=None, *calls, **options):
        self.token, self.calls, self.running = token, calls, False
        connectors.append(self)

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


for channel_name in ('zalo', 'telegram'):
    channels.module(channel_name).Transport = FakeConnector


def dedicated_bot(name, channel, token):
    made, problem = chatbot_store.create_bot(
        {'name': name, 'agent_slug': 'writer', 'brain': 'b', 'channel': channel, 'token': token}
    )
    expect(f'(setup) {name} created', bool(made) and not problem, problem)
    return made


sharing_bot = dedicated_bot('Zalo sharing', 'zalo', ADMIN_TOKEN)
started, why = chatbot_runtime.start_bot(sharing_bot)
expect(
    'a dedicated bot with the admin token does not start, and no poller is built',
    not started and connectors == [] and '/agent' in why,
    (started, why, connectors),
)
own_bot = dedicated_bot('Zalo own', 'zalo', '222:own')
started, why = chatbot_runtime.start_bot(own_bot)
expect(
    'a dedicated bot with a token of its own starts',
    started and [c.token for c in connectors] == ['222:own'] and connectors[0].running,
    (started, why),
)

# The admin bot is switched on while a dedicated bot already polls its token.
update_settings(lambda s: s['zalo_bot'].__setitem__('enabled', False))
connectors.clear()
started, why = chatbot_runtime.start_bot(sharing_bot)
expect(
    'with the admin bot off, its token is free to use',
    started and len(connectors) == 1 and connectors[0].running,
    (started, why),
)
polling = connectors[0] if connectors else SimpleNamespace(running=None)
update_settings(lambda s: s['zalo_bot'].__setitem__('enabled', True))
admin_bots = []


class FakeAdminBot(FakeConnector):
    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        admin_bots.append(self)


main.zalo_bot.ZaloBot = FakeAdminBot
main.restart_zalo_bot()
expect(
    'restarting the admin bot makes the dedicated bot release its token',
    len(admin_bots) == 1
    and admin_bots[0].running
    and connectors[:1] == [polling]
    and polling.running is False
    and not chatbot_runtime.status(sharing_bot)['running'],
    (admin_bots, polling.running, chatbot_runtime.status(sharing_bot)),
)
expect(
    'a dedicated bot with a token of its own keeps running',
    chatbot_runtime.status(own_bot)['running'],
    chatbot_runtime.status(own_bot),
)
expect(
    'the app hands the admin tokens to the customer bots', 'admin_tokens=_admin_bot_tokens' in server_main
)
chatbot_runtime.stop_all()
main._ZALO_BOT = main._stopped(main._ZALO_BOT)

print()
if failed_labels:
    print(f'{len(failed_labels)} FAIL')
    sys.exit(1)
print('ALL PASS')
