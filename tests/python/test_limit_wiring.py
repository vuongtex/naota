"""Every place that asks "did the provider refuse, and until when?" gets one shared answer.

    python tests/run.py limit_wiring        (offline: engines, HTTP and sockets are fakes)

`limit_reader.py` has its own tests. This file covers the joins: `limit_glue.py` and each caller.
What must hold for the person using Naota:

- a passing 429 is sent again quietly, a real limit is explained and never sent again blindly;
- the ceiling a provider states is used on the next turn and shown on the Diagnostics page;
- a spent plan becomes a waiting card, a parked job or a rested account, with the reopening time;
- a customer never reads the provider's notice, and never loses a real answer because of one;
- when the engine itself flags its ending as an error, the notice is acted on whatever stands
  around it, while words the assistant wrote before it stay.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import contextlib
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-limit-wiring-')
os.environ['NAOTA_API_STREAM_TOOLS'] = '0'
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import httpx  # noqa: E402
from fastapi import WebSocketDisconnect  # noqa: E402

import aux_engine, engine, limit_glue, limit_reader, localefmt, main  # noqa: E401,E402
import _bot_harness as chatbot_runtime  # noqa: E402
import model_limits, resonance, resume_book, routing_book, tasks, team_host, team_plan  # noqa: E401,E402
import telegram_core, voice_brain, voice_live  # noqa: E401,E402
import routes.runtime_page as runtime_page  # noqa: E402
from chat_runtime import ChatRuntime  # noqa: E402
from sessions import SessionStore  # noqa: E402

failures = []


def check(name, cond, seen=None):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond or seen is None else f'  [{seen!r}]'))
    if not cond:
        failures.append(name)


def utc(*parts):
    return datetime(*parts, tzinfo=timezone.utc).timestamp()


HOUR = 3600
SOON = int(time.time()) + 2 * HOUR
NOTICE = f'Claude AI usage limit reached|{SOON}'
SPOKEN = "You've hit your session limit · resets 12pm (UTC)"
SPEND_CAP = (
    "You've hit your monthly spend limit · raise it at "
    'https://claude.ai/settings/usage?from=cc_cli_limit_message · your 5-hour limit resets 7am (UTC)'
)
TOO_LARGE = (
    'Request too large for model `m` in organization `o` service tier `on_demand` on tokens per '
    'minute (TPM): Limit 12000, Requested 21446, please reduce your message size and try again.'
)
WINDOW_FULL = (
    'Rate limit reached for model `m` in organization `o` on tokens per minute (TPM): Limit 12000, '
    'Used 8812, Requested 4701. Please try again in 7.5s.'
)
DAY_SPENT = (
    'Rate limit reached for model `m` in organization `o` on tokens per day (TPD): Limit 100000, '
    'Used 100000, Requested 3200. Please try again in 6h12m.'
)
BARE_429 = '{"type":"error","error":{"type":"rate_limit_error","message":"Error"}}'


# ---- 1. API engines: resend a passing error, explain a limit ---------------------------------
class FakeHttp:
    """Answers every call with one status and body, and counts the calls."""

    status, body, calls = 429, '', 0

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def _reply(self):
        FakeHttp.calls += 1
        request = httpx.Request('POST', 'https://provider.test')
        return httpx.Response(self.status, content=self.body.encode('utf-8'), request=request)

    async def post(self, *a, **k):
        return self._reply()

    @contextlib.asynccontextmanager
    async def stream(self, *a, **k):
        yield self._reply()


ASK = [{'role': 'user', 'content': 'hi'}]
ENGINE_PATHS = {
    'plain stream': lambda: engine.groq_stream('k', 'm', ASK),
    'Anthropic stream': lambda: engine.anthropic_stream('k', 'm', ASK),
    'OpenRouter stream': lambda: engine.openrouter_stream('k', 'm', ASK),
    'tool loop': lambda: engine._cc_tool_loop('https://x', {}, 'm', ASK, [], None, {}, 'Groq'),
    'Anthropic tool loop': lambda: engine.anthropic_chat_with_mcp('k', 'm', ASK, 'off', [], None),
    'ChatGPT tool loop': lambda: engine._responses_with_mcp_account(
        't', 'a', 'm', ASK, 'off', [], None
    ),
}


def play(make_stream, status, body):
    """(HTTP calls made, events, waits asked for) of one engine path meeting one refusal."""
    FakeHttp.status, FakeHttp.body, FakeHttp.calls = status, body, 0
    waits, real_sleep = [], asyncio.sleep

    async def no_wait(seconds, *a, **k):
        waits.append(seconds)
        await real_sleep(0)

    async def collect():
        # The same outer layer every caller of an API engine puts around the stream.
        turn = engine.thu_lai_khi_tam_thoi(make_stream)
        return [event async for event in turn]

    asyncio.sleep = no_wait
    try:
        events = asyncio.run(collect())
    finally:
        asyncio.sleep = real_sleep
    return FakeHttp.calls, events, waits


def limit_event_of(events):
    return next((event for event in events if event.get('type') == 'limit_exceeded'), {})


def api_engines(patch):
    patch(engine.httpx, 'AsyncClient', FakeHttp)
    patch(engine, '_jittered_backoff', lambda *a, **k: 0.01)
    for label, path in ENGINE_PATHS.items():
        calls, events, _ = play(path, 429, BARE_429)
        check(f'{label}: a 429 that names no limit is sent again by itself', calls > 1, calls)
        check(f'{label}: and is not announced as a limit', not limit_event_of(events), events)
        calls, events, _ = play(path, 413, TOO_LARGE)
        hit = limit_event_of(events)
        check(f'{label}: a call that is too large goes out once', calls == 1, calls)
        check(
            f'{label}: its event says how large, how small to go, and in whose words',
            [hit.get(k) for k in ('kind', 'limit', 'requested', 'remedy')]
            == ['tpm', 12000, 21446, 'shrink']
            and 0 < hit.get('shrink_to', 0) < 12000
            and 'Limit 12000' in hit.get('raw', ''),
            hit,
        )
    calls, events, waits = play(ENGINE_PATHS['tool loop'], 429, WINDOW_FULL)
    hit = limit_event_of(events)
    check(
        'tool loop: a full minute window is waited out once, for as long as the provider asked',
        calls == 2 and any(7.5 <= seconds < 9 for seconds in waits),
        (calls, waits),
    )
    check(
        'tool loop: the detailed event also carries what was used and the wait',
        (hit.get('used'), hit.get('window_full'), hit.get('retry_after')) == (8812, True, 7.5),
        hit,
    )
    calls, events, _ = play(ENGINE_PATHS['tool loop'], 429, DAY_SPENT)
    hit = limit_event_of(events)
    check(
        'tool loop: a spent day is neither waited for nor shrunk',
        calls == 1 and hit.get('remedy') == 'wait_long' and hit.get('shrink_to') == 0,
        (calls, hit),
    )
    calls, events, _ = play(ENGINE_PATHS['plain stream'], 429, NOTICE)
    check('a plan notice behind a 429 is not announced as an API limit', not limit_event_of(events))


def remembered_ceilings(patch):
    patch(limit_glue, 'MEMORY', limit_reader.CeilingMemory())
    check('nothing learned, nothing assumed', limit_glue.remembered_target('groq', 'm') == 0)
    limit_glue.read_and_learn('Groq', 'm', TOO_LARGE)
    check(
        'the chat route finds it whatever the case of the provider name',
        limit_glue.remembered_ceiling(' groq ', 'm') == 12000
        and 0 < limit_glue.remembered_target('GROQ', 'm') < 12000,
    )
    limit_glue.read_and_learn('groq', 'd', DAY_SPENT)
    check('a daily total caps no single call', limit_glue.remembered_target('groq', 'd') == 0)
    rows = limit_glue.diagnostics_rows()
    row = rows.get('groq|m') or {}
    names = {'kind', 'limit', 'requested_khi_hoc', 'hoc_cach_day_giay', 'dem_token', 'viec_can_lam'}
    check(
        'Diagnostics: the row and field names the page reads',
        set(row) == names
        and (row['limit'], row['requested_khi_hoc'], row['dem_token']) == (12000, 21446, True),
        rows,
    )


def shrinking_the_conversation(patch):
    question = 'CÂU HỎI HIỆN TẠI'
    chat = [{'role': 'system', 'content': 'PROMPT LÕI ' * 500}]
    for turn in '12':
        chat.append({'role': 'user', 'content': 'hỏi cũ ' + turn})
        chat.append({'role': 'assistant', 'content': 'đáp cũ ' + turn})
    chat.append({'role': 'user', 'content': question})
    for target in (4000, 400, 0):
        smaller = main._shrink_messages(chat, target)
        texts = [message['content'] for message in smaller]
        check(
            f'shrinking to {target}: old turns gone, core prompt and question kept',
            smaller[0]['role'] == 'system'
            and texts[-1] == question
            and not any('cũ' in text for text in texts),
            texts,
        )
    tight = main._shrink_messages(chat, 400)
    check('a very small target also cuts the core prompt and says so', 'rút gọn' in tight[0]['content'])
    check('an empty chat stays empty', main._shrink_messages([], 100) == [])
    hit = {'limit': 12000, 'requested': 15447, 'kind': 'tpm'}
    told = main._limit_autoshrink_message('groq', 'm', hit)
    check("the closing notice gives the provider's numbers", '12,000' in told and '15,447' in told)


# ---- 2. Plans: the reopening time reaches whoever waits for it --------------------------------
def reopening_time(patch):
    now, opens = utc(2026, 10, 22, 18, 0), utc(2026, 10, 22, 18, 50)  # 01:00 in Bangkok
    bangkok = "You've hit your limit · resets 1:50am (Asia/Bangkok)"
    hit = limit_glue.plan_limit(bangkok, 'claude-code', now)
    check('a clock time in a named zone', hit is not None and hit.reset_epoch == opens, hit)
    book = resume_book.ResumeBook(run=None, now=lambda: now)
    card = book.hold('s1', None, reset_epoch=hit.reset_epoch, engine=hit.engine, auto=False)
    check('the waiting card knows when', card['resume_at'] == opens, card)
    book.cancel('s1')
    hint = model_limits.subscription_blocked_hint(hit, now=now)
    check(
        "the owner's sentence gives the wait and the provider's own words",
        '50 phút' in hint and 'Asia/Bangkok' in hint and 'không nói lúc nào' not in hint,
        hint,
    )
    now = utc(2026, 11, 1, 15, 0)
    five_hours = "You've hit your 5-hour limit · resets 5:20pm (UTC)"
    hit = limit_glue.plan_limit(five_hours, 'claude-code', now)
    check('the 5-hour window is named', hit.scope == '5 giờ', hit)
    patch(localefmt, '_cau_hinh', lambda: {'tz': 'Asia/Ho_Chi_Minh'})
    hint = model_limits.subscription_blocked_hint(hit, now=now)
    check("told on the owner's clock, next day named", '00:20 ngày 02/11' in hint, hint)
    patch(localefmt, '_cau_hinh', lambda: {'tz': 'UTC'})
    hint = model_limits.subscription_blocked_hint(hit, now=now)
    check(
        'a reset later today shows the clock alone',
        'tầm 17:20,' in hint or 'tầm 17:20)' in hint,
        hint,
    )
    hit = limit_glue.plan_limit(NOTICE, 'claude-code')
    check(
        'a machine notice gives the time but never a bare number to print',
        hit.reset_epoch == SOON and hit.reset_text == '',
        hit,
    )


# Job metadata as versions up to 1.176.0 wrote it to disk.
STORED_JOBS = (
    {
        'engine': 'claude-code',
        'reset_epoch': float(SOON),
        'reset_text': 'resets 12pm (UTC)',
        'scope': '',
    },
    {'engine': 'codex', 'reset_epoch': 0.0, 'reset_text': '', 'scope': 'tuần'},
)


def callers_that_wait(patch):
    patch(aux_engine, 'read_spec', lambda *a, **k: {'provider': 'anthropic-cli'})
    hit = tasks._spent_plan('', NOTICE)
    check('Kanban: a result that is only the notice waits', hit and hit.reset_epoch == SOON, hit)
    check('Kanban: a job that failed with it waits', tasks._spent_plan('boom: ' + SPOKEN, ''))
    report = 'Đã gửi 12 tin cho khách.\n' + SPOKEN
    check('Kanban: work done before the notice is a result', tasks._spent_plan('', report) is None)
    stored = [tasks._plan_from_meta({'limit': dict(row)}) for row in STORED_JOBS]
    check(
        'Kanban: metadata of earlier versions still reads',
        [{key: getattr(hit, key) for key in STORED_JOBS[0]} for hit in stored] == list(STORED_JOBS),
        stored,
    )
    step = runtime_page._step_subscription_limit(NOTICE, '', 'anthropic-cli')
    check(
        'workflow step: hands the reset on in the fields jobs store',
        step
        == {'engine': 'claude-code', 'reset_epoch': float(SOON), 'reset_text': '', 'scope': ''},
        step,
    )
    check(
        'workflow step: a report followed by the notice is not a spent plan',
        runtime_page._step_subscription_limit(report, '', 'anthropic-cli') == {},
    )
    hit = team_host.plan_limit_hit('anthropic-cli', NOTICE)
    check('team step: spent, with its time', hit == (True, float(SOON)), hit)
    hit = team_host.plan_limit_hit('anthropic-cli', 'boom')
    check('team step: any other error is not', hit == (False, 0.0), hit)
    spent = main._TEAM_API.room.kit.ports.accounts.limit_of('anthropic-cli', NOTICE)
    failure = {'kind': '', 'text': NOTICE, 'touched': True, 'tools': 0, 'limit': spent}
    again = team_plan.retry_at(failure, 0, 3, time.time())
    check(
        'team retry: runs again after the plan reopens',
        again and again[1] == 'limit' and SOON <= again[0] < SOON + 120,
        again,
    )
    check('goals: the same time', resonance._subscription_reset(NOTICE, time.time()) == SOON)
    no_notice = 'Model capacity is used up right now. Resets in 1h30m0s.'
    rest = aux_engine._stated_reset(no_notice) - time.time()
    check('background engine: a stated wait is honoured', abs(rest - 1.5 * HOUR) < 60, rest)
    hit = voice_live.quota_error("You've hit your usage limit.")
    check('voice: the same reader', hit is not None and hit.engine == 'codex', hit)
    rested = []
    patch(routing_book, 'rest', lambda *a, **k: rested.append((a, k)))
    voice_brain._rest_chatgpt_main({'raw': WINDOW_FULL})
    check('voice: a rate limit rests no account', not rested, rested)
    voice_brain._rest_chatgpt_main({'raw': "You've hit your usage limit. Try again in 2 hours."})
    check('voice: a spent plan rests it', len(rested) == 1, rested)


# ---- 3. Is the text the notice, or an answer? ------------------------------------------------
HELD_BACK = (
    SPOKEN,
    NOTICE,
    SPEND_CAP,
    SPOKEN + '\n/upgrade to increase your usage limit.',
    'Error: ' + SPOKEN,
    "You've hit your usage limit. Try again in 3 hours 40 minutes.",
)
REAL_ANSWERS = (
    'Dạ còn hàng ạ.\n' + SPOKEN,
    SPOKEN + '\nOrder 1042 ships tomorrow.',
    'Khi máy báo "' + SPOKEN + '" thì anh chờ tới trưa ạ.',
    'Weekly limit reached: we sold all 500 units, restock resets Monday 9am.',
)


def last_gate(patch):
    gate = chatbot_runtime.engine_notice
    for text in HELD_BACK:
        check(f'no customer reads: {text[:60]!r}', gate(text) == text)
        check('  and the owner gets the card for it', runtime_page.quota_dominates(text))
    longer = SPEND_CAP.replace('?from=', '?workspace=' + 'w' * 400 + '&from=')
    check('a notice past 400 characters is held back too', gate(longer) == longer)
    for text in REAL_ANSWERS:
        check(f'the customer keeps: {text[:60]!r}', gate(text) == '')
        check('  and so does the owner', not runtime_page.quota_dominates(text))
    line = 'API Error: 500 internal error'
    check('an API error line is still held back', gate(line) == line)
    check('  but past 400 characters it counts as an answer', gate(line + ' x' * 250) == '')
    signin = 'Not logged in · Please run /login'
    check('a lost sign-in is still held back', gate(signin) == signin)
    patch(limit_glue, 'READER', None)
    check('a crash in the reader never costs the customer a reply', gate('Dạ còn hàng ạ.') == '')
    check('  and an API error line is still held back', gate(line) == line)
    check('  and so is a lost sign-in', gate(signin) == signin)


# ---- 4. The engine flags its own ending as an error ------------------------------------------
# Not a bare notice: the closing sentence is nothing a provider prints.
MIXED = SPOKEN + '\nThe weekly newsletter draft was not touched.'
WORK = 'Doanh thu tuần này đạt 12 triệu, tăng 8%.'


def ending(text, flagged=True, before=''):
    events = [{'type': 'text', 'content': before}] if before else []
    events.append({'type': 'text', 'content': text})
    final = {'type': 'final', 'content': text, 'is_error': flagged}
    return events + [{**final, 'tokens_in': 5, 'tokens_out': 1}]


def text_before_the_refusal(patch):
    before = limit_glue.said_before
    check('nothing but the refusal', before(SPOKEN, SPOKEN) == '' and before('', SPOKEN) == '')
    check('the refusal comes off the end only', before(WORK + '\n\n' + MIXED, MIXED) == WORK)
    check('an engine that did not stream the refusal', before(WORK, SPOKEN) == WORK)
    check('the notice streamed in other words', before(NOTICE, SPOKEN) == '')
    check('a stream cut inside the refusal', before(MIXED[:70], MIXED) == '')


class ScriptedClaude:
    script = []

    def __init__(self, **kw):
        self.session_id, self.cwd, self.model = None, kw.get('cwd'), None
        self.system_prompt, self.tag, self.effort = '', kw.get('tag', ''), None

    def reset_session(self):
        self.session_id = None

    def _options(self):
        return None

    async def query(self, prompt):
        for event in self.script:
            yield dict(event)


def channel_turn(events, bot=None):
    ScriptedClaude.script = events
    if bot:
        bot = chatbot_runtime.ready(bot, 'hỏi', {'chat_id': 'c1', 'user_id': 'u1'})
    return asyncio.run(
        main._tg_answer_engine(
            'hỏi',
            {'chat_id': 'c1', 'chat_type': 'private', 'user_id': 'u1'},
            None,
            chat_id='c1',
            sess={'last': None, 'sent': set(), 'or': None, 'cli': None},
            brain='b',
            mcfg={},
            prov='anthropic-cli',
            kind='cli',
            api_key='',
            api_model='',
            bot=bot,
        )
    )


SHOP_BOT = {
    'id': 'b1',
    'name': 'Shop',
    'brain': 'b',
    'channel': 'zalo',
    'muc_quyen': 'full',
    'agent': {'brain': 'b', 'slug': 'sales'},
}


def flagged_in_a_channel(patch):
    async def no_tools(mode, **kw):
        return [], {}

    brain_folder = tempfile.mkdtemp(prefix='brain-')
    chatbot_runtime.wire(
        answer=None,
        brain_root=lambda brain: brain_folder,
        read_agent=lambda brain, slug: ({'name': 'Lan', 'role': 'Sales'}, 'Be brief.'),
    )
    patch(main, 'claude_engine', ScriptedClaude)
    patch(main, '_apply_mcp', lambda *a, **k: None)
    patch(main, '_plan_account_apply', lambda *a, **k: None)
    patch(main.mcp_hub, 'discover_all', no_tools)
    patch(main.claude_warm, 'cold_query', lambda cli, prompt: cli.query(prompt))
    rested = []
    patch(main, '_note_pin_limit', lambda *a, **k: rested.append(a))
    for who, bot in (('owner channel', None), ('shop bot', SHOP_BOT)):
        rested.clear()
        out = channel_turn(ending(MIXED), bot)
        check(f'{who}: a flagged refusal is an error', isinstance(out, str) and SPOKEN in out, out)
        out = channel_turn(ending(MIXED, before=WORK + '\n\n'), bot)
        reply = out if isinstance(out, dict) else {}
        said = reply.get('text') or ''
        spent = len(rested) == 1 and rested[0][0] == 'claude-code' and rested[0][1] > time.time()
        check(f'{who}: the plan rests although an answer went out', spent, rested)
        check(f'{who}: words written before it are delivered', said.startswith(WORK), out)
        check(f'{who}: somebody is told why it stopped', SPOKEN in said + reply.get('canh_bao', ''), out)
        if bot:
            check('shop bot: the customer reads the answer only', said == WORK, out)
        out = channel_turn(ending(MIXED, flagged=False), bot)
        kept = isinstance(out, dict) and out['text'] == MIXED
        check(f'{who}: without the flag the text is weighed as an answer', kept, out)
        out = channel_turn(ending(WORK), bot)
        kept = isinstance(out, dict) and out['text'] == WORK
        check(f'{who}: a flag with no notice in the text changes nothing', kept, out)
    for level in ('suggest', 'read_docs', 'auto'):
        bot, who = {**SHOP_BOT, 'muc_quyen': level}, f'shop bot at {level}'
        rested.clear()
        out = channel_turn(ending(MIXED), bot)
        check(f'{who}: a flagged refusal is an error', isinstance(out, str) and SPOKEN in out, out)
        out = channel_turn(ending(MIXED, before=WORK + '\n\n'), bot)
        kept = isinstance(out, dict) and out['text'] == WORK
        check(f'{who}: the customer still gets the words before it, alone', kept, out)
        told = isinstance(out, dict) and SPOKEN in (out.get('canh_bao') or '')
        check(f'{who}: the owner is told why it stopped', told, out)
        spent = len(rested) == 1 and rested[0][0] == 'claude-code' and rested[0][1] > time.time()
        check(f'{who}: and the plan rests until it reopens', spent, rested)
        out = channel_turn(ending(MIXED, flagged=False), bot)
        kept = isinstance(out, dict) and out['text'] == MIXED
        check(f'{who}: without the flag the text is weighed as an answer', kept, out)
        out = channel_turn(ending(WORK), bot)
        kept = isinstance(out, dict) and out['text'] == WORK
        check(f'{who}: a flag with no notice in the text changes nothing', kept, out)
        check(f'{who}: and neither of those rests the plan', len(rested) == 1, rested)
    rested.clear()
    out = channel_turn(ending(MIXED))
    spent = telegram_core.quota_failure(out, 'anthropic-cli', 'cli', '', {})
    check('that error sends the channel turn to its next route', spent is True)
    check(
        'and rests the plan until it reopens',
        rested and rested[0][0] == 'claude-code' and rested[0][1] > time.time(),
        rested,
    )


# Only a turn that never finishes waits this long; a busy machine must not turn the file red.
PAGE_PATIENCE_S = 60


class OneMessageSocket:
    """A chat page that sends one question and leaves once it has seen every frame in `stay_for`.

    The rerun card goes out in a task of its own, right after `turn_done`, so a page that wants to
    see it has to stay for it."""

    cookies = {}

    def __init__(self, sid, stay_for):
        self.stay_for = stay_for
        ask = {'message': 'Doanh thu?', 'brain': 'brain', 'session_id': sid}
        self.unsent, self.sent = json.dumps(ask), []

    async def accept(self):
        pass

    async def close(self, code=None):
        pass

    async def send_text(self, value):
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if self.unsent:
            ask, self.unsent = self.unsent, None
            return ask
        deadline = time.monotonic() + PAGE_PATIENCE_S
        while time.monotonic() < deadline and not all(map(self.frames, self.stay_for)):
            await asyncio.sleep(0.02)
        raise WebSocketDisconnect()

    def frames(self, kind):
        return [frame for frame in self.sent if frame.get('type') == kind]


def flagged_in_the_web_chat(patch):
    async def nothing(*a, **k):
        return None

    folder = tempfile.mkdtemp(prefix='naota-limit-web-')
    chosen = {'provider': 'anthropic-cli', 'model': 'opus'}
    patch(main.cfgmod, 'gate_active', lambda: False)
    patch(
        main.cfgmod,
        'read_settings',
        lambda: {'model': {'order': ['anthropic-cli'], 'main': chosen}},
    )
    patch(main, '_chat_provider', lambda _cfg: ('anthropic-cli', 'cli', '', 'opus'))
    patch(main, '_routing_connected_ids', lambda _s: ['anthropic-cli'])
    patch(main, '_reasoning_level', lambda _cfg: 'off')
    patch(main, 'build_system_prompt', lambda *a, **k: 'system')
    patch(main, 'claude_engine', ScriptedClaude)
    patch(main, '_apply_mcp', lambda *a, **k: None)
    patch(main, '_schedule_registry_discovery_shadow', lambda *a, **k: None)
    patch(main, 'log_conversation', lambda *a, **k: None)
    patch(main, '_schedule_cancel_action', nothing)
    patch(main.channel_context, 'build_channel_block', lambda *a, **k: '')
    patch(main.claude_warm, 'query', lambda cli, prompt, sid: cli.query(prompt))
    patch(main.usage_store, 'record', lambda *a, **k: None)
    patch(main.learn_feature, 'enqueue', nothing)

    def turn(sid, events, stay_for=('turn_done',)):
        """(socket, answers shown, answers saved) of one owner turn."""
        runtime, socket = ChatRuntime(), OneMessageSocket(sid, stay_for)
        store = SessionStore(os.path.join(folder, sid + '.db'))
        patch(main, '_CHAT_RUNTIME', runtime)
        patch(main, 'get_store', lambda: store)
        ScriptedClaude.script = events
        main._PIN_LIMITED.clear()
        routing_book.wake('anthropic-cli', 'main')

        async def drive():
            await main.websocket_endpoint(socket)
            deadline = time.monotonic() + PAGE_PATIENCE_S
            while time.monotonic() < deadline and runtime.get_job(sid) is not None:
                await asyncio.sleep(0.02)

        asyncio.run(drive())
        main.resume_glue.BOOK.cancel(sid)
        shown = [frame.get('content') or '' for frame in socket.frames('response')]
        saved = [m['content'] for m in store.get_messages(sid) if m['role'] == 'assistant']
        return socket, [text for text in shown if text.strip()], saved

    def cards(socket):
        return [frame['limit'] for frame in socket.frames('error') if 'limit' in frame]

    socket, shown, saved = turn('w1', ending(MIXED), ('turn_done', 'resume'))
    check('web chat: a flagged refusal becomes the waiting card', cards(socket) and not shown, shown)
    check(
        'web chat: with the time the plan reopens',
        cards(socket) and cards(socket)[0]['reset_epoch'] > time.time(),
        cards(socket),
    )
    raw_saved = any('newsletter' in text for text in saved)
    check("web chat: the provider's English is not saved as an answer", not raw_saved, saved)
    check('web chat: the question is kept to run again', bool(socket.frames('resume')))

    socket, shown, saved = turn('w2', ending(MIXED, before=WORK + '\n\n'))
    check('web chat: words written before the refusal stay the answer', shown == [WORK], shown)
    check('web chat: and are saved', any(text.startswith(WORK) for text in saved), saved)
    check('web chat: with the notice beside them', bool(cards(socket)), socket.frames('error'))

    socket, shown, saved = turn('w3', ending(MIXED, flagged=False))
    check('web chat: without the flag it is an answer', shown == [MIXED] and not cards(socket), shown)
    socket, shown, saved = turn('w4', ending(SPOKEN, flagged=False))
    check('web chat: a bare notice needs no flag', cards(socket) and not shown, shown)
    socket, shown, saved = turn('w5', ending(WORK))
    check('web chat: a flag with no notice in the text changes nothing', shown == [WORK], shown)


def one_reader_only(patch):
    builders = [
        path.name
        for path in SERVER.rglob('*.py')
        if 'PlanReader()' in path.read_text(encoding='utf-8')
    ]
    check('one plan reader for the whole server', builders == ['limit_glue.py'], builders)
    check(
        'the engine names main lends out are the ones the reader knows',
        main._NHA_SANG_ENGINE is limit_reader.ENGINE_OF_PROVIDER,
    )


def run(scenario):
    """Run one scenario; whatever it replaced through `patch` is put back afterwards."""
    undo = []

    def patch(target, name, value):
        undo.append((target, name, getattr(target, name)))
        setattr(target, name, value)

    try:
        scenario(patch)
    finally:
        for target, name, value in reversed(undo):
            setattr(target, name, value)


for each in (
    api_engines,
    remembered_ceilings,
    shrinking_the_conversation,
    reopening_time,
    callers_that_wait,
    last_gate,
    text_before_the_refusal,
    flagged_in_a_channel,
    flagged_in_the_web_chat,
    one_reader_only,
):
    run(each)

print()
if failures:
    print(f'FAIL {len(failures)}: {failures}')
    sys.exit(1)
print('OK - test_limit_wiring')
