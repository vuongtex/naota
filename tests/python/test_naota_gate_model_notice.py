"""Naota Gate: the outside AI picks the model and effort, and hears about work it never came back for.

    python tests/run.py naota_gate_model_notice -v      (offline)

What the owner asked for on 14/11/2026: ChatGPT should be able to set Naota's model and effort from
inside its own command, and should learn when a long job it handed over is done. Nothing can wake
ChatGPT from outside, so the second wish turns into three things: ChatGPT waits longer inside the
same reply, the owner's phone rings when a job finishes while nobody is waiting, and
`naota_chat_updates` hands over every unread result from any ChatGPT chat.

The real web chat loop (`main._chat_socket`) runs against a fake OpenRouter, as in
test_naota_gate_chat.py. Covered here:

A. `chon_model` / `chuan_effort`: exact "<provider>/<model>", a single matching model or card,
   "default"; never a guess between two cards; effort words from other vendors and in Vietnamese.
B. The Gate tool list and `naota_chat_models`.
C. `naota_chat_send` with model + effort pins both on the chat (the turn truly runs on them,
   'default' clears them) and leaves settings alone. On a fallback card the message still runs
   at the effort asked for, and the reply explains it. Bad model, bad effort, or a change in the
   middle of an answer: refused before anything is sent.
D. Unread work rings the bell once (answer included, plus what to tell ChatGPT); read work rings
   nothing, and the long-turn bell does not ring twice for the same job.
E. `naota_chat_updates` across chats, per AI, then empty; running work reports how long.
"""

import asyncio, json, os, tempfile
from pathlib import Path

from _paths import ROOT, SERVER  # noqa: E402,F401

os.environ['NAOTA_API_STREAM_TOOLS'] = '0'
os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-gate-model-')

import main, engine, chat_bridge as CB, mcp_hub  # noqa: E402
from chat_runtime import ChatRuntime  # noqa: E402

RED = []


def check(label, passed, detail=None):
    tail = '' if passed or detail is None else f'  ({detail})'
    print(('ok   ' if passed else 'FAIL ') + label + tail)
    if not passed:
        RED.append(label)


# ---------------------------------------------------------------------------
# A fake OpenRouter that remembers what each turn asked for
# ---------------------------------------------------------------------------
class Provider:
    """Answers 'ĐÃ LÀM: <last line the owner wrote>' after `delay` seconds; logs model and reasoning."""

    def __init__(self):
        self.delay = 0.02
        self.requests = []

    def clear(self):
        self.requests = []

    def turns_about(self, words):
        return [r for r in self.requests if words in r['last']]

    def client_class(self):
        outer = self

        class _Client:
            # Stands in for httpx.AsyncClient: used as `async with`, only post() is called.
            def __init__(self, *_args, **_kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_exc):
                return False

            async def post(self, url, headers=None, json=None):
                return await outer.answer(json or {})

        return _Client

    async def answer(self, body):
        user_text = ''
        for msg in reversed(body.get('messages') or []):
            if msg.get('role') == 'user':
                user_text = str(msg.get('content') or '').strip()
                break
        last = user_text.splitlines()[-1] if user_text else ''
        self.requests.append(
            {'model': body.get('model'), 'reasoning': body.get('reasoning'), 'last': last}
        )
        await asyncio.sleep(self.delay)
        reply = {
            'choices': [{'message': {'content': 'ĐÃ LÀM: ' + last[:120]}}],
            'usage': {'prompt_tokens': 1, 'completion_tokens': 1},
        }
        return _HttpReply(reply)


class _HttpReply:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200
        self.text = json.dumps(payload)
        self.headers = {}

    def json(self):
        return self._payload


AI = Provider()
engine.httpx.AsyncClient = AI.client_class()


async def _returns_none(*a, **k):
    return None


async def _returns_false(*a, **k):
    return False


BELL = []  # every notice that reached the inbox


async def _ring(owner_chat, text, **kw):
    BELL.append(dict(kw, chat=owner_chat, text=text))
    return {'id': 'n%d' % len(BELL)}


main._CHAT_RUNTIME = RUNTIME = ChatRuntime()
main.cfgmod.gate_active = lambda: False  # the Gate itself is not under test here
main._chat_provider = lambda _cfg: ('openrouter', 'api', 'test-key', 'test-model')
main._reasoning_level = lambda _cfg: 'off'
main.log_conversation = lambda brain, u, j: None
main.usage_store.record = lambda *a, **k: None
main._schedule_cancel_action = _returns_none
main.compaction.maybe_compact = _returns_false
main.learn_feature.enqueue = _returns_none
main._bo_vao_hom_thu = _ring

# OpenRouter is a connected card with two models, so the Gate has something to pin and the turn
# really runs on it. Its level is "off" on purpose (the default is "high"): with no reasoning field
# sent by default, an effort that leaked past its one message would show up below.
main.cfgmod.update_settings(
    {
        'model': {
            'openrouter_key': 'test-key',
            'reasoning': 'off',
            'catalog': {'openrouter': ['test-model', 'test-model-2']},
            'profiles': {'openrouter': {'model': '', 'reasoning': 'off'}},
        }
    }
)


def model_settings_json():
    return json.dumps(main.cfgmod.read_settings().get('model', {}), sort_keys=True)


SETTINGS_BEFORE = model_settings_json()

STORE = main.get_store()
BRAIN = main._brain_key(str(Path(tempfile.mkdtemp(prefix='brain-gate-model-')).resolve()))
SITE_CHAT = STORE.create_session(
    brain=BRAIN, engine='test', model='test', title='Viết Web bán nước mắm'
)
TET_CHAT = STORE.create_session(brain=BRAIN, engine='test', model='test', title='Kế hoạch Tết')

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)
run = LOOP.run_until_complete

CHATGPT = {'source': 'ChatGPT'}


def call_tool(tool, arguments, mode='full', gate=CHATGPT):
    """One tools/call through the hub, as the Gate sends it. Returns (text, is_error)."""
    request = {
        'jsonrpc': '2.0',
        'id': 2,
        'method': 'tools/call',
        'params': {'name': tool, 'arguments': arguments},
    }
    result = run(mcp_hub._handle_one(request, mode, gate=gate))['result']
    return result['content'][0]['text'], result['isError']


def listed_tools(mode, gate):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
    tools = run(mcp_hub._handle_one(request, mode, gate=gate))['result']['tools']
    return {tool['name']: tool for tool in tools}


def wait_idle(sid, limit=10.0):
    async def _poll():
        deadline = LOOP.time() + limit
        while LOOP.time() < deadline:
            if not RUNTIME.get_job(sid):
                return True
            await asyncio.sleep(0.05)
        return False

    return run(_poll())


def pause(seconds):
    run(asyncio.sleep(seconds))


def as_json(text, is_error):
    return {} if is_error else json.loads(text)


# ---------------------------------------------------------------------------
# A. Reading a model and an effort out of the AI's words
# ---------------------------------------------------------------------------
def card(provider, name, *models):
    return {'provider': provider, 'name': name, 'models': list(models)}


CARDS = [
    card('anthropic-cli', 'Claude Code', 'claude-opus-5-5', 'claude-sonnet-5-5'),
    card('anthropic-api', 'Anthropic (API)', 'claude-opus-5-5'),
    card('openai-oauth', 'ChatGPT (Codex)', 'gpt-5.5', 'gpt-5.5-codex'),
    card('openrouter', 'OpenRouter', 'openai/gpt-4o', 'anthropic/claude-opus-5-5'),
    card('openai', 'OpenAI (ChatGPT API)', 'gpt-4o'),
]


def pick(words):
    found = CB.chon_model(words, CARDS)
    if found.get('ok'):
        return found['provider'], found['model']
    return 'ERR', found.get('error', '')


def section_choose():
    check(
        "exact '<provider>/<model>' is taken as written",
        pick('anthropic-cli/claude-opus-5-5') == ('anthropic-cli', 'claude-opus-5-5'),
    )
    check(
        "an OpenRouter model id with its own '/' inside",
        pick('openrouter/openai/gpt-4o') == ('openrouter', 'openai/gpt-4o'),
    )
    check("'openai/gpt-4o' lands on the OpenAI card", pick('openai/gpt-4o') == ('openai', 'gpt-4o'))
    check(
        "a spoken name ('Sonnet 5.5') finds its one model",
        pick('Sonnet 5.5') == ('anthropic-cli', 'claude-sonnet-5-5'),
    )
    check("'gpt 5.5' means gpt-5.5, not the codex one", pick('gpt 5.5') == ('openai-oauth', 'gpt-5.5'))
    check('a bare card name means that card with its default model', pick('anthropic-cli') == ('anthropic-cli', ''))
    check(
        "'default' / 'Mặc định' remove the pin",
        pick('default') == ('', '') and pick('Mặc định') == ('', ''),
    )

    both = pick('claude-opus-5-5')
    check(
        'one id on both a plan card and an API card: no guessing, both are named',
        both[0] == 'ERR'
        and 'anthropic-cli/claude-opus-5-5' in both[1]
        and 'anthropic-api/claude-opus-5-5' in both[1],
        both,
    )
    none = pick('llama')
    check(
        'no match: says so and sends the AI to naota_chat_models',
        none[0] == 'ERR' and 'naota_chat_models' in none[1],
        none,
    )

    norm = CB.chuan_effort
    check("effort: Naota's own level names stay as they are", norm('xhigh') == 'xhigh' and norm('') == '')
    check(
        "effort: other vendors' words are translated ('max' -> 'ultra')",
        norm('max') == 'ultra' and norm('none') == 'off' and norm('High') == 'high',
    )
    check('effort: Vietnamese words are understood', norm('cao') == 'high' and norm('tối đa') == 'ultra')
    check('effort: an unknown word is rejected', norm('turbo') is None)
    check(
        "effort: 'default' and 'Mặc định' mean back to the settings",
        norm('default') == CB.FOLLOW_SETTINGS == 'default' and norm('Mặc định') == 'default',
    )


# ---------------------------------------------------------------------------
# B. What the Gate offers
# ---------------------------------------------------------------------------
def section_tools():
    full = listed_tools('full', CHATGPT)
    check(
        'Full access offers naota_chat_models and naota_chat_updates',
        'naota_chat_models' in full and 'naota_chat_updates' in full,
    )
    read_only = listed_tools('suggest', CHATGPT)
    check(
        'Read only offers both too, since they only read',
        'naota_chat_models' in read_only and 'naota_chat_updates' in read_only,
    )
    schema = full['naota_chat_send']['inputSchema']
    effort_field = schema['properties'].get('effort')
    check(
        "naota_chat_send accepts model and effort; effort is Naota's ladder plus 'default'",
        'model' in schema['properties']
        and schema['properties']['effort'].get('enum') == [*engine.REASONING_LEVELS, 'default'],
        effort_field,
    )
    # id may be left out as well (a new chat opens, see test_naota_gate_chat.py).
    check('naota_chat_send still requires only message', schema['required'] == ['message'])
    check(
        "Naota's own engines never see these tools",
        'naota_chat_models' not in listed_tools('full', None),
    )

    text, err = call_tool('naota_chat_models', {'id': SITE_CHAT})
    info = as_json(text, err)
    router = next((p for p in info.get('providers', []) if p['provider'] == 'openrouter'), {})
    check(
        'naota_chat_models lists connected cards and their models',
        not err and 'test-model-2' in router.get('models', []),
        text[:300],
    )
    check('naota_chat_models gives the effort ladder', info.get('efforts') == list(engine.REASONING_LEVELS))
    chat_info = info.get('chat') or {}
    check(
        "with an id it also tells that chat's model and effort",
        chat_info.get('id') == SITE_CHAT and 'effort' in chat_info,
        info.get('chat'),
    )

    text, err = call_tool('naota_chat_models', {'query': 'model-2'})
    info = as_json(text, err)
    router_models = [p['models'] for p in info.get('providers', []) if p['provider'] == 'openrouter']
    check('a query narrows the model list', router_models == [['test-model-2']], text[:300])
    return full


# ---------------------------------------------------------------------------
# C. Sending with a model and an effort
# ---------------------------------------------------------------------------
def send(sid, message, **extra):
    return call_tool('naota_chat_send', dict(extra, id=sid, message=message))


def section_send_pinned():
    AI.clear()
    text, err = send(
        SITE_CHAT, 'Viết lại trang chủ.', model='openrouter/test-model-2', effort='high', wait_seconds=10
    )
    reply = as_json(text, err)
    check(
        'model + effort: Naota answers the message',
        not err and (reply.get('result') or {}).get('status') == 'done',
        text[:300],
    )
    chat = STORE.get_session(SITE_CHAT)
    check(
        'the chat gets that model pinned, like the model bar does',
        chat.get('pinned_provider') == 'openrouter' and chat.get('pinned_model') == 'test-model-2',
        chat,
    )
    turn = AI.turns_about('trang chủ')
    check('the turn truly ran on that model', turn and turn[0]['model'] == 'test-model-2', AI.requests)
    check(
        'the engine received that effort for the message',
        turn and turn[0]['reasoning'] == {'effort': 'high'},
        turn,
    )
    # Once a user said the effort "did not change": it applied to one message while the chip and
    # naota_chat_models still showed the old level. It is pinned on the chat now, like the chip.
    check(
        'the effort is pinned on the chat, like its Effort chip',
        chat.get('pinned_reasoning') == 'high',
        chat,
    )
    shown = reply.get('model') or {}
    check(
        'the reply names the model and effort and says the effort is pinned',
        (shown.get('provider'), shown.get('model'), shown.get('effort')) == ('openrouter', 'test-model-2', 'high')
        and shown.get('effort_pinned') is True
        and 'effort_for' not in shown,
        shown,
    )
    after, _ = call_tool('naota_chat_models', {'id': SITE_CHAT})
    check(
        'naota_chat_models now reports the new effort for that chat',
        (json.loads(after).get('chat') or {}).get('effort') == 'high',
        after[-300:],
    )
    check('settings are untouched (cards and main model as before)', model_settings_json() == SETTINGS_BEFORE)
    check('the other chat keeps its own level', not STORE.get_session(TET_CHAT).get('pinned_reasoning'))

    AI.clear()
    text, err = send(SITE_CHAT, 'Thêm chân trang.', wait_seconds=10)
    turn = AI.turns_about('chân trang')
    check(
        'a later message with no effort keeps the pinned effort',
        turn and turn[0]['reasoning'] == {'effort': 'high'},
        turn,
    )
    check('a later message with no model keeps the pinned model', turn and turn[0]['model'] == 'test-model-2', turn)
    check(
        "a send without model or effort carries no 'model' block",
        '"model"' not in text.split('"result"')[0],
        text,
    )

    AI.clear()
    text, err = send(SITE_CHAT, 'Sửa lỗi chính tả.', effort='default', wait_seconds=10)
    turn = AI.turns_about('chính tả')
    check(
        "effort 'default' removes the pin and the chat follows its settings",
        not err
        and not STORE.get_session(SITE_CHAT).get('pinned_reasoning')
        and turn
        and turn[0]['reasoning'] is None,
        (text, turn),
    )


def section_fallback_card():
    # A fallback card answers at its own level, not the chat's pin (that is _session_reasoning). The
    # message the AI sent still uses the effort it asked for; the reply says later ones follow the card.
    saved_reasoning, saved_model_of = main._session_reasoning, CB._HOST['model_cua']

    def on_fallback(sid):
        info = dict(saved_model_of(sid))
        info['effort'] = 'off'
        info['runs_on'] = {'provider': 'openai-oauth', 'model': 'x', 'name': 'ChatGPT'}
        return info

    main._session_reasoning = lambda *a, **k: 'off'
    CB._HOST['model_cua'] = on_fallback
    AI.clear()
    try:
        text, err = send(SITE_CHAT, 'Dịch dự phòng.', effort='high', wait_seconds=10)
    finally:
        main._session_reasoning = saved_reasoning
        CB._HOST['model_cua'] = saved_model_of
    shown = as_json(text, err).get('model') or {}
    turn = AI.turns_about('dự phòng')
    check(
        'on a fallback card the message still runs at the effort asked for',
        turn and turn[0]['reasoning'] == {'effort': 'high'},
        turn,
    )
    check(
        'the reply gives that level and explains why later messages differ',
        shown.get('effort') == 'high' and 'fallback' in (shown.get('effort_note') or ''),
        shown,
    )
    STORE.set_pinned_reasoning(SITE_CHAT, '')


def section_refusals():
    count = len(STORE.get_messages(SITE_CHAT))
    text, err = send(SITE_CHAT, 'x', model='khong-co-model-nay')
    check(
        'an unknown model is refused and nothing is sent',
        err and 'naota_chat_models' in text and len(STORE.get_messages(SITE_CHAT)) == count,
        text,
    )
    text, err = send(SITE_CHAT, 'x', effort='turbo')
    check(
        'an unknown effort is refused and nothing is sent',
        err and 'effort must be one of' in text and len(STORE.get_messages(SITE_CHAT)) == count,
        text,
    )
    check('the refused model left the pin alone', STORE.get_session(SITE_CHAT).get('pinned_model') == 'test-model-2')

    AI.delay = 0.6

    async def mid_answer():
        first = await CB.gui(SITE_CHAT, 'Việc dài.', 'ChatGPT')
        await asyncio.sleep(0.1)
        switch = await CB.gui(
            SITE_CHAT, 'Đổi model giữa chừng.', 'ChatGPT', model='openrouter/test-model', effort='low'
        )
        plain = await CB.gui(SITE_CHAT, 'Gõ thêm thường.', 'ChatGPT')
        return first, switch, plain

    first, switch, plain = run(mid_answer())
    check(
        'changing model or effort mid-answer is refused, with the reason',
        not switch.get('ok') and 'between turns' in switch.get('error', ''),
        switch,
    )
    check('the pin stayed the same during the turn', STORE.get_session(SITE_CHAT).get('pinned_model') == 'test-model-2')
    check(
        'an ordinary message sent mid-answer is queued',
        plain.get('ok') and plain.get('mode') == 'queued',
        plain,
    )
    wait_idle(SITE_CHAT)
    pause(1.5)
    wait_idle(SITE_CHAT)
    AI.delay = 0.02
    run(CB.ket_qua(SITE_CHAT, first['after_id'], 10))

    text, err = send(SITE_CHAT, 'Quay về model chính.', model='default', wait_seconds=10)
    chat = STORE.get_session(SITE_CHAT)
    check(
        "model 'default' takes the pin off the chat",
        not err and not chat.get('pinned_provider'),
        (text[:200], chat.get('pinned_provider')),
    )


# ---------------------------------------------------------------------------
# D. Work the outside AI walked away from rings the owner, once
# ---------------------------------------------------------------------------
def section_bell():
    # More than naota_chat_result's one-second second look (the real value is 60 s), so a result
    # that was read never rings.
    CB.CHO_DOC_S = 2.0
    BELL.clear()
    text, err = send(TET_CHAT, 'Lập kế hoạch quảng cáo Tết.', wait_seconds=0)
    started = json.loads(text)
    check('sent without waiting: the job starts', not err and started.get('mode') == 'started', text[:200])
    check('while running, the chat holds unread Gate work', CB.co_viec(TET_CHAT))
    wait_idle(TET_CHAT)
    pause(2.6)
    check('ChatGPT never came back: one ring', len(BELL) == 1, BELL)

    notice = BELL[0] if BELL else {}
    body = notice.get('text', '')
    check(
        "the ring belongs to that chat, carries the answer and asks for a push",
        notice.get('chat') == f'web:{TET_CHAT}'
        and 'quảng cáo Tết' in body
        and notice.get('push_if_away') is True,
        notice,
    )
    title = body.splitlines()[0] if body else ''
    check("its first line (the phone's title) names the AI and the chat", 'ChatGPT' in title and 'Kế hoạch Tết' in title, title)
    check('it tells the owner what to say to ChatGPT', 'xem kết quả Naota' in body, body)
    check(
        'one notice per job (dedup key built from the job)',
        notice.get('dedup') == f"gate:{TET_CHAT}:{started['after_id']}",
        notice.get('dedup'),
    )
    pause(0.6)
    check('it does not ring again later', len(BELL) == 1, len(BELL))

    text, err = call_tool('naota_chat_updates', {}, gate={'source': 'Claude'})
    check("Claude is not shown ChatGPT's jobs", not err and json.loads(text)['items'] == [], text[:200])
    text, err = call_tool('naota_chat_updates', {})
    first_item = (as_json(text, err).get('items') or [{}])[0]
    check(
        "naota_chat_updates hands over the unread result with Naota's answer",
        first_item.get('id') == TET_CHAT
        and first_item.get('status') == 'done'
        and 'quảng cáo Tết' in first_item.get('answer', ''),
        text[:300],
    )
    text, err = call_tool('naota_chat_updates', {})
    check('after one read the next call is empty', not err and json.loads(text)['items'] == [], text[:200])
    check('and the chat has no unread Gate work left', not CB.co_viec(TET_CHAT))

    BELL.clear()
    text, err = send(TET_CHAT, 'Thêm kênh Zalo.', wait_seconds=10)
    check(
        'ChatGPT waited and read the answer itself',
        not err and (json.loads(text).get('result') or {}).get('status') == 'done',
    )
    pause(2.6)
    check('so the bell stays quiet', BELL == [], BELL)

    BELL.clear()
    CB._them_viec(STORE.get_session(TET_CHAT), 10**9, 'ChatGPT')
    rang = run(main._bao_luot_dai_xong(TET_CHAT, BRAIN, 't1', 'x', 'Một câu trả lời dài.', 99999))
    check(
        'an unread long Gate turn: the long-turn bell yields to the Gate notice',
        rang is False and BELL == [],
    )
    CB._da_doc(TET_CHAT, 0)
    rang = run(main._bao_luot_dai_xong(TET_CHAT, BRAIN, 't2', 'x', 'Một câu trả lời dài.', 99999))
    check('once read, a long turn rings as it always did', rang is True and len(BELL) == 1, BELL)


# ---------------------------------------------------------------------------
# E. Work still running: how long, and the advice to keep waiting
# ---------------------------------------------------------------------------
def section_running(full_tools):
    AI.delay = 1.2
    BELL.clear()

    async def ask_early():
        sent = await CB.gui(TET_CHAT, 'Việc lâu.', 'ChatGPT')
        await asyncio.sleep(0.3)
        status = await CB.ket_qua(TET_CHAT, sent['after_id'], 0)
        return sent, status, CB.cap_nhat('ChatGPT')

    sent, status, updates = run(ask_early())
    check(
        'still working: status running plus working_for_s',
        status.get('status') == 'running' and isinstance(status.get('working_for_s'), int),
        status,
    )
    hint = status.get('hint', '')
    check(
        'the hint says to keep waiting in this reply, then use naota_chat_updates',
        'keep waiting' in hint and 'naota_chat_updates' in hint,
        status.get('hint'),
    )
    check(
        'naota_chat_updates lists running work without marking it read',
        updates['items'] and updates['items'][0]['status'] == 'running' and CB.co_viec(TET_CHAT),
        updates,
    )
    wait_idle(TET_CHAT)
    AI.delay = 0.02
    status = run(CB.ket_qua(TET_CHAT, sent['after_id'], 5))
    check(
        'reading the result marks it read, so no bell',
        status.get('status') == 'done' and not CB.co_viec(TET_CHAT),
    )
    pause(2.0)
    check('and indeed nothing rang', BELL == [], BELL)

    description = full_tools['naota_chat_result']['description']
    check(
        'naota_chat_result tells the AI to keep waiting, then naota_chat_updates',
        'keep waiting' in description and 'naota_chat_updates' in description,
        description,
    )
    source = (SERVER / 'chat_bridge.py').read_text(encoding='utf-8')
    check(
        'chat_bridge.py: no em dash or en dash',
        chr(0x2014) not in source and chr(0x2013) not in source,
    )


section_choose()
FULL_TOOLS = section_tools()
section_send_pinned()
section_fallback_card()
section_refusals()
section_bell()
section_running(FULL_TOOLS)

print()
print(f'{len(RED)} FAIL: {RED}' if RED else 'ALL PASS')
raise SystemExit(1 if RED else 0)
