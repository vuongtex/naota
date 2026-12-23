"""The callers of the provider book: card order, each card's model, keys, rests, background work.

    python tests/run.py provider_book_wiring     (no network, no real CLI)

The book itself is covered by test_provider_ledger.py. This file drives the real callers through
server/routing_book.py: the Models page writers, the chat router, pins, the start-up move of old
settings and the background chain. It also reads model settings and a rest file exactly as
releases 1.174.0 and 1.175.0 wrote them (fixtures/provider_book_old_data.json) and expects
the same card order, model, thinking level, key and background choice those releases gave.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio, copy, json, os, sys, tempfile, traceback
from pathlib import Path

_SCRATCH = Path(tempfile.mkdtemp(prefix='naota-provider-book-'))
os.environ['NAOTA_STATE_DIR'] = str(_SCRATCH / 'state')
os.environ['HOME'] = os.environ['USERPROFILE'] = str(_SCRATCH / 'home')
for name in ('CODEX_HOME', 'GROK_HOME', 'CLAUDE_CONFIG_DIR'):
    os.environ.pop(name, None)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import config as cfgmod, routing_book, main  # noqa: E402
import aux_engine, chat_routing, provider_cards  # noqa: E402
from routes import model_signin, settings_page  # noqa: E402

OLD = json.loads((Path(__file__).parent / 'fixtures' / 'provider_book_old_data.json')
                 .read_text(encoding='utf-8'))
SAMPLES = {sample['name']: sample for sample in OLD['samples']}
PLANS = OLD['plans']
FIELDS = provider_cards._routing_key_fields()
CLAUDE, GPT, GROQ = 'anthropic-cli', 'openai-oauth', 'groq'

failed = []
CASES = []


def case(func):
    CASES.append(func)
    return func


def same(got, want, what=''):
    assert got == want, f'{what}\n   got  {got!r}\n   want {want!r}'


def answers(m, sample):
    """What the book says about `m`, in the shape the fixture recorded."""
    signed_in = sample['signed_in']
    agents = [tuple(pair) for pair in sample['agents']]
    return {
        'order': routing_book.cards(m), 'order_signed_in': routing_book.cards(m, signed_in),
        'head': routing_book.head(m), 'saved': routing_book.saved_cards(m),
        'cards': {card: routing_book.card(m, card) for card in sample['want']['cards']},
        'keys': {card: routing_book.keys(m, card, field) for card, field in FIELDS.items()
                 if routing_book.keys(m, card, field)},
        'in_turn': {card: (routing_book.key_in_turn(m, card, field) or {}).get('key', '')
                    for card, field in FIELDS.items()},
        'ready': {card: [row['id'] for row in routing_book.ready_keys(m, card, field)]
                  for card, field in FIELDS.items() if routing_book.keys(m, card, field)},
        'background_mid': routing_book.background(m, 'mid'),
        'background_light': routing_book.background(m, 'light'),
        'automatic': routing_book.automatic(m),
        'chain': routing_book.chain(m, signed_in, once=PLANS),
        'chain_saved': routing_book.chain(m, None, once=PLANS),
        'chat_pins': {chat: routing_book.chat_pin(m, chat) for chat in sample['chats']},
        'agent_pins': {'|'.join(who): routing_book.agent_pin(m, *who) for who in agents},
        'agent_levels': {'|'.join(who): routing_book.agent_level(m, *who) for who in agents},
        'main': m.get('main'), 'reasoning': m.get('reasoning'),
        'core_reasoning': m.get('core_reasoning'),
    }


def wanted(sample):
    want = copy.deepcopy(sample['want'])
    for name in ('chain', 'chain_saved'):
        for step in want[name]:
            step.pop('auto', None)  # the first step used to carry the whole background answer
    return want


def write_model(m):
    settings = cfgmod.read_settings()
    settings['model'] = copy.deepcopy(m)
    cfgmod.write_settings(settings)


def model_now():
    return cfgmod.read_settings().get('model') or {}


def post(patch):
    return asyncio.run(main.settings_set(section='model', data=json.dumps(patch)))


# ---- settings written by 1.174.0 and 1.175.0 ----

# Two answers are meant to differ from those releases, both for background work only:
# a card left on the vendor's model keeps the thinking level its owner picked, and an Automatic
# background model on a card with no model chosen starts on the card's starting model instead of
# an empty name first.
def _level_follows_the_card(want):
    for name in ('chain', 'chain_saved'):
        for step in want[name]:
            if step['provider'] == CLAUDE:
                step['reasoning'] = 'low'


def _starts_on_the_starting_model(want):
    want['background_mid']['model'] = want['background_light']['model'] = 'openai/gpt-oss-120b'
    for name in ('chain', 'chain_saved'):
        del want[name][0]
        want[name][0]['step'] = 'background'


MEANT = {
    '1.175: hand-picked background, empty models': _level_follows_the_card,
    '1.175: no Automatic flag, background equals the start': _starts_on_the_starting_model,
}


@case
def old_settings_read_the_same():
    for name, sample in SAMPLES.items():
        stored = copy.deepcopy(sample['stored'])
        want = wanted(sample)
        if name in MEANT:
            MEANT[name](want)
        got = answers(stored, sample)
        for part in want:
            same(got[part], want[part], f'{name}: {part}')
        same(stored, sample['stored'], f'{name}: reading changed the settings')


@case
def start_up_leaves_migrated_settings_alone():
    for name, sample in SAMPLES.items():
        stored = copy.deepcopy(sample['stored'])
        changed = routing_book.move_old(stored, signed_in=sample['signed_in'],
                                        defaults=provider_cards._routing_defaults(),
                                        key_fields=FIELDS, known_chats=sample['chats'])
        changed = routing_book.raise_old_levels(stored) or changed
        same((changed, stored), (False, sample['stored']), name)


@case
def settings_from_before_the_order_move_to_the_same_choice():
    real = main._routing_connected_ids
    try:
        for name, sample in SAMPLES.items():
            if sample['raw'] is None:
                continue
            main._routing_connected_ids = lambda cfg, ids=sample['signed_in']: list(ids)
            cfg = {'model': copy.deepcopy(sample['raw']),
                   'telegram': {'chat_id': ','.join(sample['chats'])}}
            assert provider_cards._routing_migrate(cfg) is True, name
            routing_book.raise_old_levels(cfg['model'])
            want, got = wanted(sample), answers(cfg['model'], sample)
            if name in MEANT:
                MEANT[name](want)
            for part in want:
                if part in ('keys', 'ready'):
                    continue  # an old single key gets its account id from the new book
                same(got[part], want[part], f'{name}: {part}')
            # ... and keeps key, name ("Key 1") and switch as those releases stored them.
            seen = lambda table: {card: [(row['label'], row['key'], row['enabled']) for row in rows]
                                  for card, rows in table.items()}
            same(seen(got['keys']), seen(want['keys']), f'{name}: keys')
            same([row.get('label') for rows in (cfg['model'].get('accounts') or {}).values() for row in rows],
                 ['Key 1'] * len(got['keys']), f'{name}: the name is stored')
            frozen = copy.deepcopy(cfg)
            assert provider_cards._routing_migrate(cfg) is False and cfg == frozen, name
    finally:
        main._routing_connected_ids = real


@case
def start_up_moves_the_settings_file_once():
    sample = SAMPLES['first-era claude with groq key']
    real, real_fix = main._routing_connected_ids, main._routing_main_fix
    main._routing_connected_ids = lambda cfg: list(sample['signed_in'])
    main._routing_main_fix = lambda *a, **k: None
    try:
        write_model(sample['raw'])
        model_signin._migrate_routing_settings()
        first = model_now()
        same((first['order'], first['routing_version'], first['reasoning_default_version']),
             ([CLAUDE, GROQ], 1, 1))
        same((first['main'], first['reasoning']), ({'provider': CLAUDE, 'model': 'opus'}, 'high'))
        same([row['key'] for row in routing_book.keys(first, GROQ, 'groq_api_key')],
             ['gsk_old_AAAA1111'])
        model_signin._migrate_routing_settings()
        same(model_now(), first, 'a second start changed the file')
    finally:
        main._routing_connected_ids, main._routing_main_fix = real, real_fix


# ---- the Models page ----

BUSY = SAMPLES['busy 1.175: four cards, three groq keys, pins']


@case
def dragging_a_card_up_keeps_every_card_as_it_ran():
    write_model(BUSY['stored'])
    before = {card: routing_book.card(model_now(), card) for card in BUSY['want']['order']}
    post({'order': [GROQ, GPT, CLAUDE, 'deepseek']})
    m = model_now()
    same(m['order'], [GROQ, GPT, CLAUDE, 'deepseek'])
    same({card: routing_book.card(m, card) for card in before}, before)
    same((m['main'], m['reasoning'], m['engine']),
         ({'provider': GROQ, 'model': before[GROQ]['model']}, 'off', 'groq'))
    same(routing_book.automatic(m), True, 'the background model left Automatic')


@case
def a_card_profile_is_saved_alone():
    write_model(BUSY['stored'])
    post({'profile': {'provider': CLAUDE, 'reasoning': 'ultra'}})
    post({'profile': {'provider': GPT, 'model': 'gpt-5.5-mini'}})
    m = model_now()
    same(routing_book.card(m, CLAUDE), {'model': 'opus', 'reasoning': 'ultra'})
    same(routing_book.card(m, GPT), {'model': 'gpt-5.5-mini', 'reasoning': 'xhigh'})
    same((m['main'], m['reasoning']), ({'provider': GPT, 'model': 'gpt-5.5-mini'}, 'xhigh'))
    same(routing_book.card(m, GROQ), BUSY['want']['cards'][GROQ])


@case
def key_list_saved_from_the_page():
    write_model(BUSY['stored'])
    rows = routing_book.keys(model_now(), GROQ, 'groq_api_key')
    same([row['label'] for row in rows], ['Shop chinh', 'vuong@example.com', ''])
    # The page sends masked tails back; the third key is dropped, a fourth is typed in.
    post({'accounts': {'provider': GROQ, 'items': [
        {'id': rows[1]['id'], 'label': 'Vuong', 'enabled': True, 'key': '••••5555'},
        {'id': rows[0]['id'], 'label': rows[0]['label'], 'enabled': True, 'key': '••••4444'},
        {'id': '', 'label': 'Moi', 'enabled': True, 'key': 'gsk_live_NEW00000'}]}})
    m = model_now()
    saved = routing_book.keys(m, GROQ, 'groq_api_key')
    same([(row['label'], row['key']) for row in saved],
         [('Vuong', 'gsk_live_EEEE5555'), ('Shop chinh', 'gsk_live_DDDD4444'),
          ('Moi', 'gsk_live_NEW00000')])
    same(m['groq_api_key'], 'gsk_live_EEEE5555', 'the old key field follows the first key')
    assert rows[2]['id'] not in m['account_keys'], 'a removed key stayed in the settings'
    view = settings_page._pooled_keys(m)[GROQ]
    assert len(view) == 3 and all('gsk_live' not in row['key'] for row in view), view


@case
def removing_a_card_takes_its_keys_and_its_place():
    write_model(BUSY['stored'])
    post({'clear_key': 'deepseek'})
    m = model_now()
    same(m['order'], [GPT, CLAUDE, GROQ])
    same((routing_book.keys(m, 'deepseek', 'deepseek_api_key'), m['deepseek_api_key']), ([], ''))
    same(model_now().get('main'), BUSY['stored']['main'])


@case
def first_key_typed_into_a_card_joins_last():
    write_model(BUSY['stored'])
    post({'gemini_api_key': 'AIzaFIRST0001', 'key_label': 'Gemini shop'})
    m = model_now()
    same(m['order'][-1], 'gemini')
    same([(row['label'], row['key'], row['enabled'])
          for row in routing_book.keys(m, 'gemini', 'gemini_api_key')],
         [('Gemini shop', 'AIzaFIRST0001', True)])
    same(m['main'], BUSY['stored']['main'])


@case
def picking_main_in_chat_lifts_the_card():
    write_model(BUSY['stored'])
    cfg = cfgmod.read_settings()
    main._set_main_model(cfg, CLAUDE, 'sonnet')
    m = cfg['model']
    same(m['order'], [CLAUDE, GPT, GROQ, 'deepseek'])
    same((m['main'], m['engine'], m['claude_model'], m['reasoning']),
         ({'provider': CLAUDE, 'model': 'sonnet'}, 'cli', 'sonnet', 'high'))
    same(routing_book.card(m, GPT), {'model': 'gpt-5.5', 'reasoning': 'xhigh'})


@case
def key_list_edge_saves():
    write_model(BUSY['stored'])
    on_disk = json.loads(cfgmod.SETTINGS_PATH.read_text(encoding='utf-8'))['model']['account_keys']
    assert on_disk and all(str(value).startswith('enc:') for value in on_disk.values()), on_disk
    before = routing_book.keys(model_now(), GROQ, 'groq_api_key')
    post({'accounts': {'provider': GROQ, 'items': [{'label': 'Chua co khoa', 'enabled': True}]}})
    same(routing_book.keys(model_now(), GROQ, 'groq_api_key'), before,
         'a list holding only a keyless new row wiped the card')
    post({'accounts': {'provider': GROQ, 'items': []}})
    m = model_now()
    same((routing_book.keys(m, GROQ, 'groq_api_key'), m['groq_api_key'], GROQ in m['order']),
         ([], '', False))
    post({'groq_api_key': 'gsk_back_0001'})
    m = model_now()
    same([row['key'] for row in routing_book.keys(m, GROQ, 'groq_api_key')], ['gsk_back_0001'])
    same(m['order'][-1], GROQ, 'a card connected again goes last')


@case
def an_emptied_list_beside_a_live_old_key_is_a_hand_edit():
    """Seen only in a settings file changed by hand: the card must not drop out of the chat order."""
    field = FIELDS[GROQ]
    m = {'accounts': {GROQ: []}, field: 'gsk-typed-by-hand'}
    same(routing_book.keys(m, GROQ, field), routing_book.keys({field: 'gsk-typed-by-hand'}, GROQ, field),
         'read like a card that never had a list')
    same(routing_book.keys(m, GROQ, field)[0]['label'], 'Key 1', 'the name this key always showed')
    same([row['key'] for row in routing_book.ready_keys(m, GROQ, field)], ['gsk-typed-by-hand'], 'ready keys')
    same((routing_book.key_in_turn(m, GROQ, field) or {}).get('key'), 'gsk-typed-by-hand', 'key in turn')
    same(routing_book.keys(m, GROQ, field)[0]['id'], f'{GROQ}-1', 'the id every old key gets')
    # The owner really emptying the list on the Models page is another matter: the old field
    # is blanked with it, so nothing comes back.
    routing_book.save_keys(m, GROQ, [], field)
    same((m.get(field), routing_book.ready_keys(m, GROQ, field)), ('', []), 'emptied on the page')
    # Reading writes nothing into the settings.
    other = {'accounts': {GROQ: [], 'openrouter': []}, field: 'gsk-x'}
    routing_book.keys(other, GROQ, field), routing_book.ready_keys(other, GROQ, field)
    routing_book.key_in_turn(other, GROQ, field)
    same(other, {'accounts': {GROQ: [], 'openrouter': []}, field: 'gsk-x'}, 'reading left the file alone')


@case
def default_account_names_follow_the_readers_language():
    """The book gets the app's own word picker, so it never looks at a language code."""
    import localefmt
    field = FIELDS[GROQ]
    m = {'accounts': {GROQ: [{'id': 'a1', 'label': '', 'enabled': True},
                              {'id': 'a2', 'label': 'Shop', 'enabled': True}]},
         'account_keys': {'a1': 'gsk-1', 'a2': 'gsk-2'}}
    titles = lambda: [row.title for row in routing_book.book(m, GROQ, field).accounts(GROQ)]
    for code, want in (('vi', 'Khoá 1'), ('en', 'Key 1'), ('ja', 'Key 1')):
        mark = localefmt._UI_YEU_CAU.set(code)
        try:
            same(titles(), [want, 'Shop'], code)
        finally:
            localefmt._UI_YEU_CAU.reset(mark)
    same([row['label'] for row in routing_book.keys(m, GROQ, field)], ['', 'Shop'],
         'a name the owner cleared stays empty for the page')


@case
def effort_chip_and_model_chip_edit_the_top_card():
    write_model(BUSY['stored'])
    post({'reasoning': 'low'})
    m = model_now()
    same((routing_book.card(m, GPT)['reasoning'], m['reasoning']), ('low', 'low'))
    post({'main': {'provider': GROQ, 'model': 'qwen3-32b'}})
    m = model_now()
    same((m['order'][:2], m['main'], m['engine']),
         ([GROQ, GPT], {'provider': GROQ, 'model': 'qwen3-32b'}, 'groq'))
    same(routing_book.card(m, GPT), {'model': 'gpt-5.5', 'reasoning': 'low'})
    post({'auxiliary': {'reasoning': 'medium'}})
    same(routing_book.background(model_now())['reasoning'], 'medium')


@case
def the_page_never_gets_a_key_in_clear():
    write_model(BUSY['stored'])
    view = main.settings_get()
    text = json.dumps(view)
    assert 'gsk_live' not in text and 'account_keys' not in text
    same([row['key'][-4:] for row in view['model']['accounts'][GROQ]], ['4444', '5555', '6666'])


@case
def what_the_models_page_draws():
    m = copy.deepcopy(BUSY['stored'])
    m['auxiliary'] = {'provider': CLAUDE, 'model': 'haiku', 'reasoning': 'low', 'auto': False}
    shown = [{'id': CLAUDE, 'configured': True, 'cli_found': True}, {'id': GROQ, 'configured': True},
             {'id': 'gemini', 'configured': False},
             {'id': GPT, 'configured': True, 'cli_found': False}]
    view = main._routing_view(m, shown)
    same(view['order'], [CLAUDE, GROQ])
    same(view['profiles'], {CLAUDE: {'model': 'opus', 'reasoning': 'high'},
                            GROQ: {'model': 'openai/gpt-oss-120b', 'reasoning': 'off'}})
    same(view['background'], {'provider': CLAUDE, 'model': 'haiku', 'reasoning': 'low',
                              'auto': False})
    same((view['bg_in_use'] or {}).get('step'), 'background')
    assert GROQ in view['multi_key'] and 'openai-compat' not in view['multi_key']
    m['auxiliary'] = {'auto': True, 'reasoning': 'low'}
    m['order'] = [GPT, CLAUDE, GROQ]
    shown[3]['cli_found'] = True
    view = main._routing_view(m, shown)
    same((view['background']['model'], view['background']['light']), ('gpt-5.4', 'gpt-5.4-mini'))


# ---- chat ----


@case
def chat_takes_the_next_key_while_one_rests():
    m = copy.deepcopy(BUSY['stored'])
    spec = main._provider_def(GROQ)
    same(main._provider_key(m, spec), 'gsk_live_EEEE5555', 'the first key switched on')
    main._note_api_limit(m, GROQ, 'gsk_live_EEEE5555', seconds=600)
    try:
        same(main._provider_key(m, spec), 'gsk_live_FFFF6666')
        assert main._route_ready(m, GROQ)
        assert chat_routing._route_rest_until(m, GROQ) > 0
        main._note_api_limit(m, GROQ, 'gsk_live_FFFF6666', seconds=600)
        assert not main._route_ready(m, GROQ), 'a card with every key resting took a turn'
        same(main._provider_key(m, spec), 'gsk_live_EEEE5555',
             'all resting: the first key, so the provider answers for itself')
    finally:
        for row in routing_book.keys(m, GROQ, 'groq_api_key'):
            routing_book.wake(GROQ, row['id'])
    same(main._provider_key(m, spec), 'gsk_live_EEEE5555')


@case
def chat_moves_to_the_next_card_and_back():
    m = copy.deepcopy(BUSY['stored'])
    m['order'] = [GROQ, CLAUDE]
    m['main'] = {'provider': GROQ, 'model': 'openai/gpt-oss-120b'}
    m['reasoning'] = 'off'
    real, real_ready = main._routing_connected_ids, main._route_ready
    main._route_ready = lambda mcfg, card: card == CLAUDE or real_ready(mcfg, card)
    rows = routing_book.keys(m, GROQ, 'groq_api_key')
    try:
        main._routing_connected_ids = lambda cfg: [GROQ, CLAUDE]
        same(main._chat_provider(m)[0], GROQ)
        for row in rows:
            routing_book.rest(GROQ, row['id'], seconds=600)
        same((main._chat_provider(m)[0], main._chat_provider(m)[3]), (CLAUDE, 'opus'))
        same(main._chat_reasoning(m, CLAUDE), 'high', "the next card runs at its own level")
        main._routing_connected_ids = lambda cfg: [GROQ]
        same(main._chat_provider(m)[0], GROQ, 'a card without a login took the turn')
    finally:
        main._routing_connected_ids, main._route_ready = real, real_ready
        for row in rows:
            routing_book.wake(GROQ, row['id'])
    same(main._chat_provider(m)[0], GROQ)


@case
def old_off_levels_are_lifted_once_at_start():
    assert cfgmod._DEFAULT['model']['reasoning'] == 'high'
    m = {'engine': 'cli', 'claude_model': 'opus', 'reasoning': 'off', 'core_reasoning': 'off',
         'profiles': {CLAUDE: {'model': 'opus', 'reasoning': 'off'},
                      GROQ: {'model': 'llama', 'reasoning': 'low'}, 'gemini': {'model': 'flash'}},
         'defaults': {'deepseek': {'model': 'deepseek-chat', 'reasoning': 'off'}},
         'auxiliary': {'provider': CLAUDE, 'model': 'haiku', 'reasoning': 'off'},
         'agent_chats': {'brain|lan': {'provider': '', 'model': '', 'reasoning': 'off'}}}
    assert routing_book.raise_old_levels(m) is True
    same((m['reasoning'], m['core_reasoning'], m['auxiliary']['reasoning'],
          m['defaults']['deepseek']['reasoning']), ('high',) * 4)
    same({card: routing_book.card(m, card)['reasoning'] for card in (CLAUDE, GROQ, 'gemini')},
         {CLAUDE: 'high', GROQ: 'low', 'gemini': 'high'})
    same(routing_book.agent_level(m, 'brain', 'lan'), 'off', 'a level picked in one chat moved')
    routing_book.set_card(m, CLAUDE, reasoning='off')
    assert routing_book.raise_old_levels(m) is False
    same((m['reasoning'], routing_book.card(m, CLAUDE)['reasoning']), ('off', 'off'))
    same([routing_book.level(value) for value in (None, '', 'max', 'off', 'low')],
         ['high', 'high', 'high', 'off', 'low'])


@case
def telegram_and_assistant_pins():
    write_model(BUSY['stored'])
    m = model_now()
    same(main._tg_ghim(m, '5551001'), {'provider': GROQ, 'model': 'llama-3.3-70b-versatile'})
    same(main._tg_ghim(m, '777'), {})
    cfg = cfgmod.read_settings()
    main._tg_dat_model(cfg, GPT, 'gpt-5.5', '777')
    main._tg_dat_model(cfg, '', '', '5551001')
    same((main._tg_ghim(cfg['model'], '777'), main._tg_ghim(cfg['model'], '5551001')),
         ({'provider': GPT, 'model': 'gpt-5.5'}, {}))
    # Records of 1.175 are read where they are; the chat router names a brain by its own key.
    same(routing_book.agent_pin(m, 'brain', 'ke-toan'), {'provider': CLAUDE, 'model': 'sonnet'})
    home = main._brain_key('brain')
    main._set_agent_chat_pin('brain', 'viet-bai', GPT, 'gpt-5.5')
    main._set_agent_chat_reasoning('brain', 'viet-bai', 'low')
    same(main._agent_chat_pin(model_now(), 'brain', 'viet-bai'), {'provider': GPT, 'model': 'gpt-5.5'})
    main._set_agent_chat_pin('brain', 'viet-bai', '', '')
    m = model_now()
    same((main._agent_chat_pin(m, 'brain', 'viet-bai'), routing_book.agent_level(m, home, 'viet-bai')),
         ({}, 'low'))
    main._set_agent_chat_pin('brain', 'viet-bai', CLAUDE, 'sonnet')
    main._clear_agent_chat_pins('brain', 'viet-bai')
    m = model_now()
    assert main._agent_chat_key('brain', 'viet-bai') not in m['agent_chats'], m['agent_chats']
    same(routing_book.agent_level(m, 'shop-hoa', 'cskh'), 'ultra', 'another pin moved')


# ---- background work ----


@case
def background_chain_follows_the_page_order():
    m = copy.deepcopy(BUSY['stored'])
    order = aux_engine._card_order(m, {'model': m})
    steps = routing_book.chain(m, order, first={'provider': CLAUDE, 'model': 'haiku',
                                                'reasoning': 'low'}, once=PLANS)
    same([(step['provider'], step['model'], step['reasoning'], step['step']) for step in steps][:3],
         [(CLAUDE, 'haiku', 'low', 'background'), (GPT, 'gpt-5.5', 'xhigh', 'main'),
          (GROQ, 'openai/gpt-oss-120b', 'off', 'fallback')])
    assert [step['provider'] for step in steps].count(CLAUDE) == 1, 'a plan card was tried twice'
    same(aux_engine.read_spec({'model': m}).get('provider'), GPT)


# ---- the rest file ----


@case
def rest_file_of_the_old_release_is_honoured():
    real_home = cfgmod.STATE_DIR
    home = _SCRATCH / 'old-rests'
    home.mkdir()
    (home / 'account_rest.json').write_text(OLD['rest_file'], encoding='utf-8')
    cfgmod.STATE_DIR = home
    try:
        far = OLD['far']
        same(routing_book.resting(GPT, 'main'), far)
        same(routing_book.resting(GROQ, 'acc_0a1b2c3d4e'), far + 60)
        same(routing_book.resting('antigravity-cli', ''), far + 120)
        same(routing_book.resting(GROQ, 'acc_5f6a7b8c9d'), 0.0)
        m = copy.deepcopy(BUSY['stored'])
        same(main._provider_key(m, main._provider_def(GROQ)), 'gsk_live_FFFF6666')
        # A time the provider stated is kept for the next start; Naota's own guess is not.
        routing_book.rest(CLAUDE, 'main', until=far + 5, stated=True)
        routing_book.rest(GROQ, 'acc_5f6a7b8c9d', seconds=900)
        routing_book.wake(GPT, 'main')
        assert routing_book.rests().flush(10)
        on_disk = json.loads((home / 'account_rest.json').read_text(encoding='utf-8'))
        same(on_disk, {'groq:acc_0a1b2c3d4e': far + 60, 'antigravity-cli:-': far + 120,
                       'anthropic-cli:main': far + 5})
        assert routing_book.resting(GROQ, 'acc_5f6a7b8c9d') > 0
        same(routing_book.resting(GROQ, 'acc_0a1b2c3d4e', now=far + 61), 0.0)
    finally:
        cfgmod.STATE_DIR = real_home


for run in CASES:
    try:
        run()
        print('ok   ' + run.__name__)
    except Exception:  # noqa: BLE001
        failed.append(run.__name__)
        print('FAIL ' + run.__name__)
        traceback.print_exc()

print(f'\n{len(CASES) - len(failed)}/{len(CASES)} green')
sys.exit(1 if failed else 0)
