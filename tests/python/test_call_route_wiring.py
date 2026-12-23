"""Which path the mic button takes, asked through the app: /voice/call, the Voice card, POST
/settings, a Live call and "hear this voice". call_route.py on the app's real answers.

    python tests/run.py call_route_wiring

Offline: the Codex command line is a stand-in, the ChatGPT accounts and their rest are the real
stores in a temp folder. Pinned:
  - auto takes ChatGPT Live only for an owner who connected ChatGPT; a Codex login that merely
    exists on the machine is used when ChatGPT Live is picked by hand;
  - a spent account hands over to the next one, all spent means the next path, with `quota` told
    under every choice of the owner, and the first account comes back after its rest;
  - settings saved years ago keep the voice the owner is used to;
  - a Live call opens with the provider of the chosen path and never changes the shared settings.
"""

from _paths import ROOT  # noqa: F401
import copy, json, os, tempfile, time  # noqa: E401

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-call-'))

import codex_realtime, main, plan_accounts, routing_book, voice_brain  # noqa: E402, E401
import call_route, call_route_wiring as wiring, voice_sample_wiring  # noqa: E402, E401
import routes.voice as voice_routes  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

CARD = 'openai-oauth'
SIGNED_IN = {'openai_oauth': {'refresh_token': 'r'}}
GEMINI, OPENAI = {'gemini_api_key': 'g'}, {'openai_api_key': 'o'}
KEYS = {'engine', 'live_provider', 'voice_mode', 'basic_mode', 'setting', 'reason', 'detail'}
failures = []
state = {'problem': '', 'settings': {}, 'brain': ''}
codex_realtime.realtime_available = lambda cfg: (not state['problem'], state['problem'])
voice_brain.auto_brain = lambda cfg: state['brain']
main.cfgmod.read_settings = lambda: state['settings']
main.cfgmod.write_settings = lambda cfg: state.update(settings=cfg)
client = TestClient(main.app, base_url='http://127.0.0.1')


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


def ask(model=None, problem='', **voice):
    """GET /voice/call for these settings."""
    state.update(problem=problem, settings={'model': dict(model or {}), 'voice': voice})
    return client.get('/voice/call').json()


def says(label, answer, **want):
    check(label, {key: answer.get(key) for key in want} == want, answer)


# ---- the owner's choice and what the machine can do -------------------------------------------------

answer = ask(SIGNED_IN)
says('auto, ChatGPT connected: ChatGPT Live', answer, ok=True, engine='chatgpt', live_provider='chatgpt',
     voice_mode='live', setting='auto', reason='auto', detail='')
check('the page gets its seven words and ok, all text', set(answer) == KEYS | {'ok'}
      and all(isinstance(answer[key], str) for key in KEYS), answer)
says('auto, ChatGPT not connected, a Gemini key', ask(GEMINI, 'no_login', live_provider='chatgpt'),
     engine='api', live_provider='gemini', voice_mode='live', reason='auto_api', detail='no_login')
says('auto, no Live path: basic, and why', ask(problem='no_login'), engine='basic', live_provider='',
     voice_mode='standard', reason='auto_basic', detail='no_login')
says('basic with a voice brain is fast', ask(problem='no_cli', brain_provider='antigravity'), engine='basic', voice_mode='fast')
state['brain'] = 'codex'
says('... also with one the machine found', ask(problem='no_cli', mode='fast'), voice_mode='fast', basic_mode='fast')
says('... but not for an owner who picked "like typing"',
     ask(problem='no_cli', mode='standard', brain_provider='codex'), voice_mode='standard')
state['brain'] = ''
says('ChatGPT by hand on an old Codex: the OpenAI key', ask(OPENAI, 'old_cli', call_engine='chatgpt'),
     engine='api', live_provider='openai', reason='chosen_unavailable', detail='old_cli')
says('basic by hand stays basic', ask({**SIGNED_IN, **GEMINI}, call_engine='basic', mode='fast', brain_provider='codex'),
     engine='basic', voice_mode='fast', reason='chosen')
says('a locked ChatGPT card says so', ask(SIGNED_IN, 'locked'), engine='basic', detail='locked')
says('api by hand without a key never climbs to ChatGPT', ask(SIGNED_IN, call_engine='api'), engine='basic',
     reason='chosen_unavailable', detail='')
says('GPT-Live picked, only a Gemini key', ask(GEMINI, call_engine='api', live_provider='gpt-live'),
     engine='api', live_provider='gemini', reason='chosen')

# ---- connected to NAOTA, or merely on this machine ------------------------------------------------------

CLAUDE = {'order': ['anthropic-cli']}
says('Codex signed in on the machine only: not on auto', ask(CLAUDE), engine='basic', reason='auto_basic', detail='no_login')
says('... with a Gemini key: that key', ask({**CLAUDE, **GEMINI}), engine='api', live_provider='gemini')
says('... by hand: yes', ask(CLAUDE, call_engine='chatgpt'), engine='chatgpt', reason='chosen', detail='')
says('... by hand on a machine saved long ago: yes', ask(CLAUDE, mode='live', live_provider='chatgpt'), engine='chatgpt')
says('... and api by hand has nothing to report', ask({**CLAUDE, **GEMINI}, call_engine='api'), engine='api', detail='')
says('ChatGPT leads the order', ask({'order': [CARD, 'anthropic-cli']}), engine='chatgpt', reason='auto')
says('ChatGPT is MAIN, no order saved', ask({'main': {'provider': CARD}}), engine='chatgpt')
says('signed in, not yet in the saved order', ask({**SIGNED_IN, **CLAUDE}), engine='chatgpt')
says('nothing saved at all, machine-only Codex', ask(), engine='basic', detail='no_login')

# ---- settings saved long ago keep their voice ---------------------------------------------------------------

BOTH = {**SIGNED_IN, **GEMINI, **OPENAI}
for voice, setting, provider in (
    ({'mode': 'live', 'live_provider': 'gemini'}, 'api', 'gemini'),
    ({'mode': 'live', 'live_provider': 'openai'}, 'api', 'openai'),
    ({'mode': 'live', 'live_provider': 'gpt-live'}, 'api', 'gpt-live'),
    ({'mode': 'live', 'live_provider': 'chatgpt'}, 'chatgpt', 'chatgpt'),
    ({'mode': 'live'}, 'auto', 'chatgpt'),
    ({'mode': 'fast', 'live_provider': 'gemini'}, 'auto', 'chatgpt'),
    ({'call_engine': 'basic', 'mode': 'live', 'live_provider': 'gemini'}, 'basic', ''),
    ({'call_engine': 'xyz', 'mode': 'live', 'live_provider': 'openai'}, 'api', 'openai'),
):
    says(f'saved as {voice}', ask(BOTH, **voice), setting=setting, live_provider=provider)

# ---- quota: the real accounts and their rest ------------------------------------------------------------------


def rest(account):
    routing_book.rest(CARD, account, until=time.time() + 3600)


rest(plan_accounts.MAIN)
says('the only account is spent: the next path, and the page is told', ask(SIGNED_IN), engine='basic', detail='quota')
says('... with a Gemini key the call goes on there', ask({**SIGNED_IN, **GEMINI}), engine='api', live_provider='gemini', detail='quota')
for choice, want in (('auto', 'auto_basic'), ('chatgpt', 'chosen_unavailable'), ('api', 'chosen_unavailable'), ('basic', 'chosen')):
    says(f'spent, no key, {choice} picked: quota is still the reason told', ask(SIGNED_IN, call_engine=choice),
         engine='basic', reason=want, detail='quota')
says('a machine that is not ready comes before the quota', ask(SIGNED_IN, 'old_cli'), detail='old_cli')
two = {**SIGNED_IN, 'accounts': {CARD: [{'id': 'main', 'enabled': True}, {'id': 'acc2', 'label': 'Work', 'enabled': True}]}}
login = json.dumps({'tokens': {'refresh_token': 'r2'}})
(plan_accounts.home(CARD, 'acc2') / 'auth.json').write_text(login, encoding='utf-8')
says('a second account takes over', ask(two), engine='chatgpt', detail='')
rest('acc2')
says('both spent', ask(two), engine='basic', detail='quota')
routing_book.wake(CARD, plan_accounts.MAIN)
says('the first one is back after its rest, asked again at once', ask(two), engine='chatgpt', detail='')
routing_book.wake(CARD, 'acc2')
says('an extra account alone counts as connected',
     ask({'accounts': {CARD: [{'id': 'acc2', 'enabled': True}]}}), engine='chatgpt', reason='auto')

# ---- nothing here may stop a call ------------------------------------------------------------------------------


def broken(*_args):
    raise RuntimeError('store is locked')


real = plan_accounts.pick, plan_accounts.has_extra, codex_realtime.realtime_available
plan_accounts.pick = plan_accounts.has_extra = broken
says('the account store fails: the call still goes to ChatGPT', ask(SIGNED_IN), engine='chatgpt')
says('... and nobody is taken for connected', ask(), engine='basic', detail='no_login')
codex_realtime.realtime_available = broken
says('looking for Codex fails: the key still answers', ask({**SIGNED_IN, **GEMINI}), ok=True, engine='api')
plan_accounts.pick, plan_accounts.has_extra, codex_realtime.realtime_available = real
for settings in ({}, None, {'voice': None, 'model': None}, {'voice': [1], 'model': 'x'}):
    state.update(problem='no_cli')
    says(f'settings {settings}', wiring.current(settings), engine='basic', detail='no_cli')

# ---- the Voice card and the Settings page -------------------------------------------------------------------------

ask({**SIGNED_IN, **GEMINI}, call_engine='api')
card = client.get('/voice/options?brains=0').json()['call']
says('the Voice card shows the same answer', card, engine='api', live_provider='gemini', setting='api', reason='chosen')
check('... the whole of it', set(card) == KEYS, card)


def save(value):
    client.post('/settings', data={'section': 'voice', 'data': json.dumps({'call_engine': value})})
    return state['settings']['voice'].get('call_engine')


state['settings'] = {'model': {}, 'voice': {}}
check('POST /settings keeps each of the four', [save(name) for name in ('auto', 'chatgpt', 'api', 'basic')]
      == ['auto', 'chatgpt', 'api', 'basic'] and set(call_route.CALL_ENGINES) == {'auto', 'chatgpt', 'api', 'basic'})
check('... and ignores any other word', save('lạ') == 'basic')

# ---- a Live call opens on the chosen path ------------------------------------------------------------------------------

opened = []


def make_provider(cfg, **_more):
    opened.append(cfg)
    raise RuntimeError('stop here')


real_make, voice_routes.voice_live.make_provider = voice_routes.voice_live.make_provider, make_provider
real_auth, voice_routes.openai_oauth.write_codex_auth = voice_routes.openai_oauth.write_codex_auth, lambda: None
try:
    ask({**GEMINI, 'x': [1]}, 'no_cli', live_provider='chatgpt', live_voice='Puck')
    before = copy.deepcopy(state['settings'])
    with client.websocket_connect('ws://127.0.0.1/ws/voice-live') as socket:
        frame = socket.receive_json()
    check('the provider of the chosen path, everything else as saved',
          opened == [{'model': before['model'], 'voice': {'live_provider': 'gemini', 'live_voice': 'Puck'}}], opened)
    check('the shared settings are untouched', state['settings'] == before)
    ask(SIGNED_IN, 'no_cli')
    with client.websocket_connect('ws://127.0.0.1/ws/voice-live') as socket:
        frame = socket.receive_json()
    check('no Live path: the page is sent to basic, nothing opens',
          frame['type'] == 'error' and frame['code'] == 'use_basic' and len(opened) == 1, frame)
finally:
    voice_routes.voice_live.make_provider, voice_routes.openai_oauth.write_codex_auth = real_make, real_auth

# ---- hear this voice --------------------------------------------------------------------------------------------------------

ask(CLAUDE, call_engine='basic')
forced = {**state['settings'], **voice_sample_wiring.live_settings(state['settings'], 'maple')}
says('"hear this voice" asks as if ChatGPT Live were picked by hand', voice_sample_wiring.route_for(forced),
     engine='chatgpt', detail='')
rest(plan_accounts.MAIN)
says('... and is told when the plan is spent', voice_sample_wiring.route_for(forced), engine='basic', detail='quota')
routing_book.wake(CARD, plan_accounts.MAIN)

if failures:
    print('\nFAIL:', len(failures), failures)
    raise SystemExit(1)
print('\nOK - call_route_wiring')
