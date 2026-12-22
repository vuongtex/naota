"""The callers of the plan breaker: a provider ban pauses the whole card, everywhere it is used.

    python tests/run.py plan_pause_wiring     (no network, no real CLI)

The breaker itself is covered by test_plan_breaker.py. This file drives the real callers through
server/plan_pause.py: the account list, background chains, chat routing, chatbots on ChatGPT, and
the paths that call the ChatGPT plan directly (dictation, image vision, image generation, calls).
It also holds a state file exactly as releases up to 1.175.0 wrote it.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio, contextlib, json, os, stat, tempfile, traceback
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-plan-pause-')

import config, inbox, plan_accounts, plan_breaker, plan_pause  # noqa: E402
import aux_engine, bot_oauth_rotation, main, model_routing, openai_oauth, turn_context  # noqa: E402
import codex_realtime, image_gen, image_vision, signin_loss, stt, voice_brain, voice_live  # noqa: E402

AGY, GPT, CLAUDE = 'antigravity-cli', 'openai-oauth', 'anthropic-cli'
PLANS = (AGY, GPT, CLAUDE, 'grok-cli')
GOOGLE_BAN = (
    'This service has been disabled in this account for violation of Terms of Service. '
    'Please submit an appeal to continue using this product.'
)
GPT_BAN_BODY = 'Your OpenAI account has been deactivated, please check your email for more information.'
GPT_BAN = 'ChatGPT 401: ' + GPT_BAN_BODY
QUOTA = "You've hit your usage limit. Upgrade to Pro or try again later."
SIGNED_OUT = 'Not logged in · Please run /login'

# plan_bans.json as the release before this one saved it (two cards, three accounts).
OLD_STATE_FILE = (
    '{\r\n "antigravity-cli": {\r\n  "a2": {\r\n   "at": 1766400000.5,\r\n   "text": "agy exited with '
    'code 1 Error 403: This service has been disabled in this account for violation of Terms of '
    'Service. Please submit an appeal to continue using this product."\r\n  },\r\n  "main": {\r\n   '
    '"at": 1766400100.0,\r\n   "text": "This service has been disabled in this account for violation '
    'of Terms of Service."\r\n  }\r\n },\r\n "openai-oauth": {\r\n  "main": {\r\n   "at": 1766486400.0,'
    '\r\n   "text": "ChatGPT 401: Your OpenAI account has been deactivated, please check your email '
    'for more information. Tài khoản shop Hoà"\r\n  }\r\n }\r\n}'
)

sent = []  # (text, fields) of every inbox notice while the recorder is in place
real_inbox_add = inbox.add
inbox.add = lambda text, **fields: sent.append((text, fields)) or {}
results = []


def expect(label, passed, detail=None):
    results.append(bool(passed))
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed or detail is None else f'  [{detail}]'))


@contextlib.contextmanager
def swapped(owner, **values):
    before = {name: getattr(owner, name) for name in values}
    try:
        for name, value in values.items():
            setattr(owner, name, value)
        yield
    finally:
        for name, value in before.items():
            setattr(owner, name, value)


def fresh():
    """Every card open, no notice, no rest."""
    for plan in PLANS:
        plan_pause.chosen(plan)
    sent.clear()
    aux_engine._COOLDOWN.clear()


def ban(plan, account, text=GOOGLE_BAN):
    return plan_pause.report(plan, account, text)


def give_login(plan, account):
    folder = plan_accounts.home(plan, account)
    (folder / 'auth.json').write_text(json.dumps({'tokens': {'access_token': 'x'}}), 'utf-8')


def two_accounts(plan=GPT):
    """Settings of a card with account 1 and a signed-in second account 'a2'."""
    models = {}
    plan_accounts.add(models, plan, 'a2', 'Plus 2')
    give_login(plan, 'a2')
    return models


def ready_ids(models, plan):
    return [entry['id'] for entry in plan_accounts.usable(models, plan)]


def error(text):
    return {'type': 'error', 'content': text}


DONE = {'type': 'final', 'content': 'done'}


class Link:
    """A background engine that replays its events and counts its runs."""

    def __init__(self, card, account='', events=(), api_key=False):
        if api_key:
            self.provider = card
        else:
            self.account_provider, self.account_id = card, account
        self.model, self.events, self.runs = 'm', list(events), 0

    def is_available(self):
        return True

    def reset_session(self):
        return None

    async def query(self, prompt):
        self.runs += 1
        for event in self.events:
            yield event


def run(engine):
    async def gather():
        return [event async for event in engine.query('job')]

    return asyncio.run(gather())


def chain(*links):
    return run(aux_engine._FallbackChain(list(links)))


def refused_unrun(engine, link, events):
    wrapped = isinstance(engine, aux_engine._FallbackChain)
    return wrapped and link.runs == 0 and bool(events) and events[-1].get('type') == 'error'


# ------------------------------------------------------------------ data saved by earlier releases
def old_state_file_is_still_honoured():
    fresh()
    target = Path(config.STATE_DIR) / plan_breaker.STATE_FILE
    target.write_bytes(OLD_STATE_FILE.encode('utf-8'))
    expect('a card paused before the update is still paused', plan_pause.paused(AGY) and plan_pause.paused(GPT))
    expect('with the same banned accounts', plan_pause.banned(AGY) == {'a2', 'main'} and plan_pause.banned(GPT) == {'main'})
    first = plan_pause.breaker().bans(AGY)[0]
    expect(
        'and the time and words that were saved',
        (first.account, first.since) == ('a2', 1766400000.5) and first.words.startswith('agy exited'),
        first,
    )
    expect('the other cards stay open', not plan_pause.paused(CLAUDE))
    models = {}
    plan_accounts.add(models, AGY, 'a2', 'Shop 2')
    rows = {row['id']: row['locked'] for row in plan_accounts.view(models, AGY)}
    expect('the Models page marks them', rows == {'main': True, 'a2': True}, rows)
    plan_accounts.save(models, AGY, [{'id': 'main'}, {'id': 'a2', 'enabled': False}])
    expect('switching one off keeps the pause while another is banned', plan_pause.banned(AGY) == {'main'})
    kept = json.loads(target.read_text('utf-8'))
    expect(
        'a rewrite keeps the entries it did not touch, accents included',
        kept[GPT]['main']['text'].endswith('Tài khoản shop Hoà') and kept[AGY]['main']['at'] == 1766400100.0,
        kept,
    )
    expect('no notice is sent for a pause the owner already knows', sent == [])
    expect('choosing the card again opens it', main._clear_pin_limit(AGY) and not plan_pause.paused(AGY))
    fresh()
    expect('nothing is left afterwards', json.loads(target.read_text('utf-8')) == {})


# ------------------------------------------------------------------ fixes carried from the old file
def a_disk_that_refuses_the_save_still_pauses():
    fresh()
    usual = config.STATE_DIR
    wall = Path(tempfile.mkdtemp(prefix='naota-plan-pause-disk-')) / 'state'
    wall.write_text('a file where the state folder should be', 'utf-8')
    try:
        config.STATE_DIR = wall
        banned_one = Link(AGY, 'main', [error(GOOGLE_BAN)])
        healthy = Link(AGY, 'a2', [DONE])
        other_card = Link('openrouter', events=[DONE], api_key=True)
        events = chain(banned_one, healthy, other_card)
        expect('nothing could be saved', not (wall / plan_breaker.STATE_FILE).exists() and wall.is_file())
        expect('yet the card is paused in this process', plan_pause.paused(AGY) and plan_pause.banned(AGY) == {'main'})
        expect(
            'its other account is not tried right after the ban',
            (banned_one.runs, healthy.runs, other_card.runs) == (1, 0, 1) and events[-1].get('content') == 'done',
        )
        expect('the owner is told once', len(sent) == 1)
        again = (Link(AGY, 'main', [DONE]), Link(AGY, 'a2', [DONE]), Link('openrouter', events=[DONE], api_key=True))
        chain(*again)
        expect('later jobs keep away from the card', tuple(link.runs for link in again) == (0, 0, 1))
        expect('a direct call is refused too', plan_pause.refusal(AGY) != '')
        wall.unlink()  # the disk works again
        ban(AGY, 'a2')
        onlooker = plan_breaker.PlanBreaker(wall, lambda plan: [], lambda text, key: None, lambda: 'en')
        expect(
            'the next save that works writes everything, so a restart keeps the pause',
            onlooker.is_paused(AGY) and {found.account for found in onlooker.bans(AGY)} == {'main', 'a2'},
        )
        expect('still one notice', len(sent) == 1)
        plan_pause.chosen(AGY)
    finally:
        config.STATE_DIR = usual
    fresh()


def a_later_ban_of_the_same_account_is_announced_again():
    fresh()
    seen = {note.get('id') for note in inbox.danh_sach(200)}
    with swapped(inbox, add=real_inbox_add):
        ban(GPT, 'main', GPT_BAN)
        ban(GPT, 'main', GPT_BAN)  # the same pause reported twice
        first = [note for note in inbox.danh_sach(200) if note.get('id') not in seen]
        expect('one pause files one notice in the real inbox', len(first) == 1 and first[0].get('kind') == 'system', first)
        main._clear_pin_limit(GPT)  # the owner reopens the card
        ban(GPT, 'main', GPT_BAN)  # months later the same account is banned again
        both = [note for note in inbox.danh_sach(200) if note.get('id') not in seen]
    expect(
        'the second ban of that account reaches the inbox as a new notice',
        len(both) == 2 and len({note.get('dedup') for note in both}) == 2 and plan_pause.paused(GPT),
        both,
    )
    fresh()


# ------------------------------------------------------------------ the account list
def account_list_respects_the_pause():
    fresh()
    models = two_accounts()
    expect('before a ban both accounts can run', ready_ids(models, GPT) == ['main', 'a2'])
    with swapped(config, read_settings=lambda: {'model': models}):
        ban(GPT, 'a2', GPT_BAN)
    expect('a paused card has no account to offer', ready_ids(models, GPT) == [] and plan_accounts.pick(models, GPT) is None)
    forced = plan_accounts.fallback(models, GPT) or {}
    expect(
        'a caller that insists gets the banned account, never a healthy one',
        forced.get('id') == 'a2' and plan_accounts.current(models, GPT) == 'a2' and plan_accounts.run_env(models, GPT)[0] == 'a2',
    )
    rows = {row['id']: row['locked'] for row in plan_accounts.view(models, GPT)}
    expect('the Models page marks only the banned account', rows == {'main': False, 'a2': True}, rows)
    notice = sent[0][0] if sent else ''
    expect(
        'the notice names the account by the label the owner gave it',
        len(sent) == 1 and 'Plus 2' in notice and sent[0][1].get('kind') == 'system' and sent[0][1].get('dedup'),
        sent,
    )
    plan_accounts.save(models, GPT, [{'id': 'a2', 'enabled': True}, {'id': 'main', 'label': 'renamed'}])
    expect('renaming or reordering does not open the card', plan_pause.paused(GPT) and plan_accounts.current(models, GPT) == 'a2')
    plan_accounts.save(models, GPT, [{'id': 'main'}, {'id': 'a2', 'enabled': False}])
    expect('switching the banned account off opens it', not plan_pause.paused(GPT) and ready_ids(models, GPT) == ['main'])
    plan_accounts.save(models, GPT, [{'id': 'main'}, {'id': 'a2', 'enabled': True}])
    ban(GPT, 'a2', GPT_BAN)
    plan_accounts.save(models, GPT, [{'id': 'main'}], removed=['a2'])
    expect('removing it opens the card as well', not plan_pause.paused(GPT))
    fresh()
    if os.name != 'nt':
        folder = plan_accounts.home(GPT, 'a3')
        modes = [stat.S_IMODE(path.stat().st_mode) for path in (folder, folder.parent, plan_accounts.root())]
        expect('login folders are open to the owner alone', modes == [0o700] * 3, modes)
        os.chmod(folder, 0o755)
        plan_accounts.home(GPT, 'a3')
        expect('a looser folder is tightened when next used', stat.S_IMODE(folder.stat().st_mode) == 0o700)


def an_account_the_owner_switched_off_cannot_pause_again():
    fresh()
    models = two_accounts()
    used = []

    async def account_one_banned(token, account_id):
        used.append(token)
        yield error(GPT_BAN)

    with swapped(config, read_settings=lambda: {'model': models}):
        ban(GPT, 'main', GPT_BAN)
        plan_accounts.save(models, GPT, [{'id': 'main', 'enabled': False}, {'id': 'a2', 'enabled': True}])
        expect('with account 1 off the card runs on account 2', not plan_pause.paused(GPT) and ready_ids(models, GPT) == ['a2'])
        asyncio.run(owner_turn(account_one_banned))
        expect("a text-only turn that still meets account 1's ban leaves the card open", not plan_pause.paused(GPT) and used == ['tok'])
        expect('so does any other path on account 1', not ban(GPT, 'main', GPT_BAN) and not plan_pause.paused(GPT))
        expect('a ban on the account still on pauses the card', ban(GPT, 'a2', GPT_BAN) and plan_pause.paused(GPT))
        fresh()
        plan_accounts.save(models, GPT, [{'id': 'main', 'enabled': False}], removed=['a2'])
        expect(
            'a card left with only a switched-off account 1 still pauses and tells the owner',
            ban(GPT, 'main', GPT_BAN) and plan_pause.paused(GPT) and len(sent) == 1,
            sent,
        )
    fresh()


# ------------------------------------------------------------------ background work
def background_chain_never_moves_to_the_next_account():
    fresh()
    banned_one, healthy, other_card = Link(AGY, 'main', [error(GOOGLE_BAN)]), Link(AGY, 'a2', [DONE]), Link('openrouter', events=[DONE], api_key=True)
    events = chain(banned_one, healthy, other_card)
    expect('a ban does not send the job to the next account of the card', (banned_one.runs, healthy.runs) == (1, 0))
    expect('the next card finishes it', other_card.runs == 1 and events[-1].get('content') == 'done')
    expect('the card is paused, one notice', plan_pause.paused(AGY) and len(sent) == 1)
    later = (Link(AGY, 'main', [DONE]), Link(AGY, 'a2', [DONE]), Link('openrouter', events=[DONE], api_key=True))
    chain(*later)
    expect('later jobs skip the whole card', tuple(link.runs for link in later) == (0, 0, 1))

    fresh()
    quoting = Link(AGY, 'main', [{'type': 'final', 'content': GOOGLE_BAN}])
    chain(quoting, Link(AGY, 'a2', [DONE]))
    expect('an answer that quotes the sentence pauses nothing', quoting.runs == 1 and not plan_pause.paused(AGY))
    looks_signed_out = Link(AGY, 'main', [{'type': 'final', 'content': SIGNED_OUT + '. ' + GOOGLE_BAN}])
    behind = Link(AGY, 'a2', [DONE])
    chain(looks_signed_out, behind)
    expect('nor one that reads like a lost sign-in', behind.runs == 1 and not plan_pause.paused(AGY))

    fresh()
    behind = Link(AGY, 'a2', [DONE])
    chain(Link(AGY, 'main', [{'type': 'final', 'is_error': True, 'content': GOOGLE_BAN}]), behind)
    expect('a failed final carrying the sentence pauses the card', plan_pause.paused(AGY) and behind.runs == 0)

    fresh()
    behind = Link(AGY, 'a2', [DONE])
    chain(Link(AGY, 'main', [error('429 RESOURCE_EXHAUSTED quota')]), behind)
    expect('running out of quota still moves to the next account', behind.runs == 1 and not plan_pause.paused(AGY))

    fresh()
    chain(Link('openrouter', events=[error('Error: account_deactivated')], api_key=True), Link('openrouter', events=[DONE], api_key=True))
    expect('an API key card is never paused', not plan_pause.paused('openrouter'))


def a_lone_background_link_is_refused_locally():
    fresh()
    alone = Link(AGY, 'a2', [DONE])
    expect('on an open card a lone link runs as itself', aux_engine._chain_of([alone]) is alone)
    ban(AGY, 'a2')
    engine = aux_engine._chain_of([alone])
    expect('on a paused card it is refused without a call to the provider', refused_unrun(engine, alone, run(engine)))
    fresh()
    claude = Link(CLAUDE, 'main', [DONE])
    expect('a text-only turn on an open card keeps its lone link', aux_engine.strip_tools(claude, claude) is claude)
    ban(CLAUDE, 'main', 'API Error: 400 This organization has been disabled.')
    engine = aux_engine.strip_tools(aux_engine._chain_of([claude]), claude)
    expect('a text-only turn on a paused card is refused the same way', refused_unrun(engine, claude, run(engine)))
    fresh()


# ------------------------------------------------------------------ chat, bots, assistants
def chat_routes_treat_a_paused_card_as_unable_to_run():
    fresh()
    settings = config.read_settings().get('model') or {}
    expect('an open card carries no mark', not main._signed_out_until(AGY))
    ban(AGY, 'main')
    expect('a paused card cannot run on any route', main._signed_out_until(AGY) > 0 and main._route_ready(settings, AGY) is False)
    shown = main._route_view(settings, {'pinned_provider': AGY, 'pinned_model': 'm'}, run=('openrouter', 'api', 'k', 'x'))
    words = shown.get('content', '')
    expect(
        'the composer says paused, not signed out',
        shown.get('reason') == 'locked' and shown.get('locked') == [AGY] and AGY not in shown.get('signed_out', [])
        and ('tạm ngắt' in words or 'paused' in words),
        shown,
    )
    can_run, why = main._agent_spec_available({'provider': AGY, 'model': 'm'})
    expect('an assistant on that card falls back and says why', not can_run and 'tạm ngắt' in why, why)
    line = main._signin_lost_message(AGY, GOOGLE_BAN)
    expect('the owner reads "paused", not "signed out"', ('tạm ngắt' in line or 'paused' in line) and 'mất đăng nhập' not in line, line)
    expect(
        'an outside AI picking the card through Naota Gate leaves it paused',
        not main._clear_pin_limit(AGY, lift_lock=False) and plan_pause.paused(AGY),
    )
    expect('the owner picking the card opens it', main._clear_pin_limit(AGY) and not plan_pause.paused(AGY))
    line = main._signin_lost_message(AGY, SIGNED_OUT)
    expect('after that a sign-in refusal reads as one again', 'tạm ngắt' not in line and 'paused' not in line, line)
    expect('picking an open card reports nothing lifted', not main._clear_pin_limit(AGY))


def a_refused_chat_turn_pauses_only_on_an_engine_error():
    fresh()
    expect("the provider's sentence moves a turn on, like a lost sign-in", main._signin_lost_text(AGY, GOOGLE_BAN))
    main._note_signin_lost(AGY, account='a2', text=GOOGLE_BAN)
    expect('the card pauses on the account that ran', plan_pause.banned(AGY) == {'a2'} and not model_routing.resting_until(AGY, 'a2'))
    fresh()
    main._note_signin_lost(GPT, account='main', text=SIGNED_OUT)
    expect('a plain lost sign-in pauses nothing', not plan_pause.paused(GPT))
    main._clear_pin_limit(GPT)
    expect('the error string of a channel turn pauses the card', main._tg_signin_out('⚠ ' + GOOGLE_BAN, AGY, account='main') and plan_pause.paused(AGY))
    fresh()
    expect('a bot answer repeating the sentence stays an answer', isinstance(main._tg_signin_answer({'text': GOOGLE_BAN}, AGY, bot={'id': 'b'}), dict))
    forged = main._tg_signin_answer({'text': 'Failed to authenticate: account_deactivated. Run claude auth login.'}, GPT, bot={'id': 'b'})
    expect('an answer shaped like a sign-in failure is kept apart as model text', isinstance(forged, main._ModelText))
    main._tg_signin_out(forged, GPT, account='main')
    expect("so a customer cannot pause the owner's card through a bot", not plan_pause.paused(GPT) and not plan_pause.paused(AGY))
    main._clear_pin_limit(GPT)
    expect("the owner's own chat never reads an answer as a ban", not main._signin_lost_text(AGY, GOOGLE_BAN, answer=True))
    fresh()


# ------------------------------------------------------------------ ChatGPT over HTTP
async def owner_turn(factory):
    return [event async for event in bot_oauth_rotation.stream(factory, 'tok', 'acc')]


async def bot_turn(factory):
    turn = dict(turn_context.make('zalo_personal', 'u', 'group', 'g', la_chu=False), bot_id='b1')
    bound = turn_context.bind(turn)
    try:
        return [event async for event in bot_oauth_rotation.stream(factory, 'tok', 'acc')]
    finally:
        turn_context.reset(bound)


def chatgpt_door_stops_at_a_ban():
    fresh()
    models = two_accounts()
    asked = []

    async def first_account_banned(token, account_id):
        asked.append(token)
        if len(asked) == 1:
            yield {'type': 'error', 'content': 'ChatGPT 403: Your OpenAI account has been deactivated.', 'ma': 403}
        else:
            yield {'type': 'final', 'content': 'hi'}

    async def always_banned(token, account_id):
        asked.append(token)
        yield error(GPT_BAN)

    async def answers(token, account_id):
        asked.append(token)
        yield {'type': 'text', 'content': 'hi'}
        yield {'type': 'final', 'content': 'hi'}

    async def out_of_quota(token, account_id):
        yield error('ChatGPT 429: ' + QUOTA)

    creds = lambda account: {'access_token': 't-' + account, 'account_id': 'chat-' + account}  # noqa: E731
    with swapped(config, read_settings=lambda: {'model': models}), swapped(openai_oauth, valid_creds_for=creds):
        events = asyncio.run(bot_turn(first_account_banned))
    expect(
        'a chatbot stops at the ban and never asks account 2',
        len(asked) == 1 and events[-1].get('type') == 'error' and plan_pause.paused(GPT),
        asked,
    )
    fresh()
    events = asyncio.run(owner_turn(always_banned))
    expect(
        'an owner text-only turn on account 1 pauses the card',
        plan_pause.banned(GPT) == {'main'} and events[-1].get('content') == GPT_BAN and len(sent) == 1,
        sent,
    )
    asked.clear()
    sorry = plan_pause.refusal(GPT)
    events = asyncio.run(owner_turn(answers))
    expect('while paused the owner turn is refused before any request', asked == [] and events == [error(sorry)], events)
    events = asyncio.run(bot_turn(answers))
    expect('and so is a bot turn on a one-account install', asked == [] and events[-1].get('content') == sorry)
    expect(
        'the refusal names the card and is neither a ban nor a lost sign-in',
        'ChatGPT' in sorry and not plan_pause.is_ban(sorry) and not signin_loss.is_signin_error(sorry),
        sorry,
    )
    fresh()
    expect('an open card refuses nothing', plan_pause.refusal(GPT) == '')
    asyncio.run(owner_turn(out_of_quota))
    expect('a quota refusal on account 1 pauses nothing', not plan_pause.paused(GPT))


class Posts:
    """Stands in for httpx.AsyncClient: answers every post with `reply` and remembers the urls."""

    urls = []
    reply = (200, {'text': 'xin chào'})

    def __init__(self, *args, **options):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *problem):
        return False

    async def post(self, url, **options):
        Posts.urls.append(url)
        status, body = Posts.reply
        return type('Reply', (), {'status_code': status, 'json': lambda self: body})()


def dictation_shares_the_breaker():
    fresh()

    async def untouched(data, name):
        return data, name

    hear = lambda: asyncio.run(stt.chatgpt_nghe(b'abc', 'v.webm', 'tok-1'))  # noqa: E731
    with swapped(stt.httpx, AsyncClient=Posts), swapped(stt, _api_ready=untouched):
        Posts.reply = (401, {'error': {'message': GPT_BAN_BODY, 'code': 'account_deactivated'}})
        heard = hear()
        expect('a ban met while dictating pauses the card', not heard['ok'] and plan_pause.banned(GPT) == {'main'}, heard)
        Posts.urls.clear()
        Posts.reply = (200, {'text': 'xin chào'})
        heard = hear()
        expect('while paused the sentence goes to the next ear, ChatGPT is not called', not heard['ok'] and heard['ly_do'] == 'loi' and Posts.urls == [], heard)
        fresh()
        Posts.reply = (429, {'error': {'message': QUOTA}})
        hear()
        expect('a dictation quota refusal pauses nothing', not plan_pause.paused(GPT))
    fresh()


def image_paths_share_the_breaker():
    fresh()
    calls = []

    def looks(deltas, body, status):
        async def look(payload, headers, timeout_s):
            calls.append(headers.get('Authorization'))
            return deltas, '', body, status

        return look

    def draws(status):
        async def draw(payload, headers, timeout_s):
            calls.append(headers.get('Authorization'))
            return None, GPT_BAN, status

        return draw

    describe = lambda: asyncio.run(image_vision.describe_images(['a.png']))  # noqa: E731
    paint = lambda: asyncio.run(image_gen.generate_chatgpt('a red bottle'))  # noqa: E731
    picture = lambda path, root=None, **options: {'ok': True, 'data_url': 'data:image/png;base64,AA=='}  # noqa: E731
    with (
        swapped(openai_oauth, valid_creds=lambda: {'access_token': 'tok-1', 'account_id': 'acc-1'},
                valid_creds_for=lambda account: {'access_token': 'tok-' + account, 'account_id': 'acc-' + account}),
        swapped(image_gen, read_reference_image=picture, _image_account_order=lambda: ['main', 'a2'], _mot_luot=draws(401)),
        swapped(image_vision, _look_once=looks(['Your OpenAI account has been deactivated'], '', 0)),
    ):
        seen = describe()
        expect('a description that quotes the sentence pauses nothing', seen['ok'] and not plan_pause.paused(GPT), seen)
        image_vision._look_once = looks([], 'ChatGPT 401: ' + GPT_BAN_BODY, 401)
        seen = describe()
        expect('a ban met while looking at an image pauses the card', not seen['ok'] and plan_pause.banned(GPT) == {'main'}, seen)
        calls.clear()
        seen = describe()
        expect('while paused, image vision refuses without a call', seen.get('error') == plan_pause.refusal(GPT) and calls == [], seen)
        fresh()
        image_vision._look_once = looks([], GPT_BAN_BODY, 0)
        seen = describe()
        expect('a ban that arrives inside the stream pauses the card too', not seen['ok'] and plan_pause.paused(GPT), seen)

        fresh()
        calls.clear()
        drawn = paint()
        expect(
            'image generation stops at the ban, account 2 is never asked',
            not drawn['ok'] and len(calls) == 1 and plan_pause.banned(GPT) == {'main'},
            (drawn, calls),
        )
        calls.clear()
        drawn = paint()
        expect('while paused, image generation refuses without a call', drawn.get('error') == plan_pause.refusal(GPT) and calls == [], drawn)
        fresh()
        calls.clear()
        image_gen._mot_luot = draws(429)
        drawn = paint()
        expect('a ban dressed as a quota status still stops at the first account', not drawn['ok'] and len(calls) == 1 and plan_pause.paused(GPT), calls)
    fresh()


def voice_calls_share_the_breaker():
    fresh()
    cfg = {'model': {'openai_oauth': {'access_token': 't'}}}
    with swapped(codex_realtime, _find_cli=lambda: '/usr/bin/codex'):
        expect('ChatGPT Live opens on an open card', codex_realtime.realtime_available(cfg) == (True, ''))
        expect('and the quick-reply brain may use ChatGPT', voice_brain.plan_brain_available('codex', cfg))
        call = voice_live.ChatGPTLive(account='a2', app_server_getter=lambda *args: None)
        call.translate({'method': 'thread/realtime/error', 'params': {'message': QUOTA}})
        expect('a quota error in a call pauses nothing', not plan_pause.paused(GPT))
        call.translate({'method': 'thread/realtime/error', 'params': {'message': GPT_BAN}})
        expect('a ban during a call pauses the card on the account of the call', plan_pause.banned(GPT) == {'a2'}, plan_pause.banned(GPT))
        expect(
            'while paused no call opens ChatGPT Live, and the reason is one the page knows',
            codex_realtime.realtime_available(cfg) == (False, 'locked') and 'locked' in voice_live.CHATGPT_UNAVAILABLE,
        )
        expect('nor does the quick-reply brain use ChatGPT', not voice_brain.plan_brain_available('codex', cfg))
    dashboard = Path(ROOT) / 'dashboard' / 'i18n'
    words = [json.loads((dashboard / name).read_text('utf-8')).get('settings.vc_detail_locked') for name in ('vi.json', 'en.json')]
    expect('the voice settings card has words for "locked" in both languages', all(words), words)
    fresh()


CASES = (
    old_state_file_is_still_honoured,
    a_disk_that_refuses_the_save_still_pauses,
    a_later_ban_of_the_same_account_is_announced_again,
    account_list_respects_the_pause,
    an_account_the_owner_switched_off_cannot_pause_again,
    background_chain_never_moves_to_the_next_account,
    a_lone_background_link_is_refused_locally,
    chat_routes_treat_a_paused_card_as_unable_to_run,
    a_refused_chat_turn_pauses_only_on_an_engine_error,
    chatgpt_door_stops_at_a_ban,
    dictation_shares_the_breaker,
    image_paths_share_the_breaker,
    voice_calls_share_the_breaker,
)

for case in CASES:
    print(f'-- {case.__name__}')
    try:
        case()
    except Exception:  # noqa: BLE001 - a crash is a red case, the others still run
        expect(case.__name__ + ' ran to the end', False, traceback.format_exc())

print(f'\n{sum(results)}/{len(results)} passed')
raise SystemExit(0 if all(results) else 1)
