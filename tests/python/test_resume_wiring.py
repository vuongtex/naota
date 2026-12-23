"""How the resume book is joined to the web chat (server/resume_glue.py and its callers).

    python tests/run.py resume_wiring     (no network, no real CLI)

The book itself is covered by test_resume_book.py. This file pushes REAL turns through
`main.websocket_endpoint` on a fake ChatGPT plan that is out of usage and names the time it opens
again, then uses the card's two controls, a new message and Stop the way the page does. It also
checks the two numbers Kanban and team jobs borrow, the frames a page left open by release 1.175.0
still reads, the stored switch, and the session store call that removes the "ran out" line.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import asyncio, json, os, tempfile, time, traceback  # noqa: E401
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-resume-wiring-'))

from fastapi import WebSocketDisconnect  # noqa: E402

import main, resume_book, resume_glue, routing_book, tasks, team_plan, web_chat_commands  # noqa: E401,E402
from chat_runtime import ChatRuntime  # noqa: E402
from sessions import SessionStore  # noqa: E402

BOOK = resume_glue.BOOK
TMP = Path(tempfile.mkdtemp(prefix='naota-resume-wiring-db-'))
CHATGPT = 'openai-oauth'
RAN_OUT = "You've hit your usage limit. Upgrade to Pro or try again in 2 hours 15 minutes."
QUESTION = 'Tuần này shop bán được bao nhiêu đơn?'
ANSWER = 'Tuần này shop có 42 đơn.'

# Frames exactly as release 1.175.0 sent them for six chats (made by running that release's module):
# booked, switched off by the owner, cut half-way, too far away, tried three times, no time given.
OLD_FRAMES = json.loads(
    '[{"type": "resume", "state": "scheduled", "session_id": "chat-a", "resume_at": 1766441800.0, '
    '"wait_seconds": 1800, "engine": "claude-code", "scope": "5h", "auto": true, "reason": "", '
    '"attempt": 0, "max_attempts": 3, "notice": "Het luot Claude Code, 13:01 dung lai duoc."}, '
    '{"type": "resume", "state": "off", "session_id": "chat-b", "resume_at": 1766441800.0, '
    '"wait_seconds": 1800, "engine": "codex", "scope": "week", "auto": false, "reason": "off", '
    '"attempt": 1, "max_attempts": 3, "notice": "n"}, '
    '{"type": "resume", "state": "off", "session_id": "chat-c", "resume_at": 0.0, "wait_seconds": 0, '
    '"engine": "grok-cli", "scope": "", "auto": false, "reason": "partial", "attempt": 0, '
    '"max_attempts": 3, "notice": ""}, '
    '{"type": "resume", "state": "off", "session_id": "chat-d", "resume_at": 1766785600.0, '
    '"wait_seconds": 345600, "engine": "antigravity-cli", "scope": "", "auto": false, '
    '"reason": "too_far", "attempt": 0, "max_attempts": 3, "notice": "n"}, '
    '{"type": "resume", "state": "off", "session_id": "chat-e", "resume_at": 1766440600.0, '
    '"wait_seconds": 600, "engine": "claude-code", "scope": "", "auto": false, '
    '"reason": "max_attempts", "attempt": 3, "max_attempts": 3, "notice": "n"}, '
    '{"type": "resume", "state": "off", "session_id": "chat-f", "resume_at": 0.0, "wait_seconds": 0, '
    '"engine": "claude-code", "scope": "", "auto": false, "reason": "no_reset", "attempt": 0, '
    '"max_attempts": 3, "notice": "n"}]'
)
OLD_NOW = 1766440000.0       # the moment those frames were made
OLD_MARGIN, OLD_HORIZON = 45.0, 86400

failed = []


def check(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{detail}]' if not cond and detail else ''))
    if not cond:
        failed.append(name)


class Patcher:
    def __init__(self):
        self.undo_list = []

    def set(self, obj, name, value):
        self.undo_list.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, value in reversed(self.undo_list):
            setattr(obj, name, value)
        self.undo_list.clear()


def waiting_ids():
    return [item['session_id'] for item in BOOK.waiting()]


async def until(cond, tries=400):
    for _ in range(tries):
        if cond():
            return True
        await asyncio.sleep(0.01)
    return False


class Page:
    """A chat page: it sends each scripted message once its condition holds, then goes away."""

    cookies = {}

    def __init__(self, steps):
        self.steps, self.sent, self.stuck = list(steps), [], ''

    async def accept(self):
        pass

    async def close(self, code=None):
        pass

    async def send_text(self, value):
        self.sent.append(json.loads(value))

    async def receive_text(self):
        while self.steps:
            name, ready, payload = self.steps.pop(0)
            if not await until(lambda: ready(self)):
                self.stuck = name
                break
            if payload is not None:
                return json.dumps(payload)
        raise WebSocketDisconnect()

    def of(self, kind, **fields):
        return [f for f in self.sent
                if f.get('type') == kind and all(f.get(k) == v for k, v in fields.items())]

    def resumes(self):
        return [(f.get('state'), f.get('reason', '')) for f in self.of('resume')]


class Shop:
    """One server with a ChatGPT plan whose first `refusals` turns come back out of usage."""

    def __init__(self, name, refusals=1, half=False, auto=None):
        self.patch = Patcher()
        self.runtime = ChatRuntime()
        self.store = SessionStore(TMP / f'{name}.db')
        self.asked, self.saved = [], []
        dashboard = {} if auto is None else {'auto_resume': auto}
        self.settings = {'dashboard': dashboard, 'model': {
            'order': [CHATGPT], 'main': {'provider': CHATGPT, 'model': 'gpt-5.6-luna'}}}
        shop = self

        class Plan:
            session_id = profile = codex_home = None

            def __init__(self, cwd=None, model=None, tag=None, instructions=None):
                self.extra_config = []

            @staticmethod
            def is_available():
                return True

            async def query(self, prompt):
                shop.asked.append(prompt)
                if len(shop.asked) <= refusals:
                    if half:
                        yield {'type': 'text', 'content': 'Tuần này shop '}
                    yield {'type': 'error', 'content': RAN_OUT}
                    return
                yield {'type': 'text', 'content': ANSWER}
                yield {'type': 'final', 'content': ANSWER, 'tokens_in': 10, 'tokens_out': 5}

        async def nothing(*_a, **_k):
            return None

        quiet = lambda *a, **k: None  # noqa: E731
        for target, attr, value in (
            (main, '_CHAT_RUNTIME', self.runtime),
            (main, 'get_store', lambda: self.store),
            (main.cfgmod, 'gate_active', lambda: False),
            (main.cfgmod, 'read_settings', lambda: json.loads(json.dumps(self.settings))),
            (main.cfgmod, 'write_settings', self._save),
            (main, '_chat_provider', lambda _cfg: (CHATGPT, 'oauth', '', 'gpt-5.6-luna')),
            (main, '_routing_connected_ids', lambda _s: [CHATGPT]),
            (main, '_reasoning_level', lambda _cfg: 'off'),
            (main, '_codex_safe_model', lambda m: m or 'gpt-5.6-luna'),
            (main, 'build_system_prompt', lambda *a, **k: 'system'),
            (main.channel_context, 'build_channel_block', lambda *a, **k: ''),
            (main, 'claude_engine', lambda **_kw: SimpleNamespace(session_id=None)),
            (main, 'CodexCLI', Plan),
            (main, '_apply_codex_hub', quiet),
            (main.openai_oauth, 'write_codex_auth', quiet),
            (main, '_schedule_registry_discovery_shadow', quiet),
            (main, 'log_conversation', quiet),
            (main.usage_store, 'record', quiet),
            (main, '_schedule_cancel_action', nothing),
            (main.learn_feature, 'enqueue', nothing),
        ):
            self.patch.set(target, attr, value)

    def _save(self, settings):
        self.saved.append(json.loads(json.dumps(settings)))
        self.settings = self.saved[-1]

    def wake(self):
        routing_book.wake(CHATGPT, 'main')
        main._PIN_LIMITED.pop(CHATGPT, None)

    async def visit(self, steps):
        self.wake()
        page = Page(steps)
        await main.websocket_endpoint(page)
        return page

    def history(self, sid):
        return [(m['role'], m['content']) for m in self.store.get_messages(sid)]

    def close(self, *sids):
        for sid in sids:
            BOOK.cancel(sid)
        self.wake()
        self.patch.undo()


def ask(sid, text=QUESTION):
    return {'message': text, 'brain': 'brain', 'session_id': sid}


def turns_done(count):
    return lambda page: len(page.of('turn_done')) >= count


def state_seen(state, count=1):
    return lambda page: len(page.of('resume', state=state)) >= count


START = ('start', lambda page: True)


# 1. Out of usage before a word: the question is kept, booked, and the page is told ------------------
async def booked_then_asked_again():
    sid = 'hen-1'
    shop = Shop('hen-1')
    try:
        page = await shop.visit([
            (*START, ask(sid)),
            ('booked', lambda p: state_seen('scheduled')(p) and turns_done(1)(p), None),
        ])
        check('a page gets hello with an empty resumes list first',
              page.sent[0].get('type') == 'hello' and page.sent[0].get('resumes') == [], str(page.sent[:1]))
        errors = page.of('error')
        limit = (errors[0].get('limit') or {}) if errors else {}
        check('the ran-out bubble carries the reopening time', len(errors) == 1 and limit.get('reset_epoch', 0) > time.time(),
              str(errors))
        booked = page.of('resume', state='scheduled')
        check('exactly one booking frame, and it is automatic', len(page.of('resume')) == 1 and booked[0]['auto'] is True
              and booked[0]['reason'] == '' and booked[0]['attempt'] == 0, str(page.of('resume')))
        due = limit.get('reset_epoch', 0) + resume_book.MARGIN_SECONDS
        check('it is booked for the reopening time plus the margin, engine and notice included',
              abs(booked[0]['resume_at'] - due) <= 1 and booked[0]['engine'] == 'codex'
              and booked[0]['notice'] == errors[0]['content'] and booked[0]['session_id'] == sid, str(booked))
        check('the book holds the question while the page is gone', waiting_ids() == [sid], str(waiting_ids()))
        check('the chat keeps the question and the ran-out line',
              shop.history(sid) == [('user', QUESTION), ('assistant', errors[0]['content'])], str(shop.history(sid)))

        # A page opened later is told about it, unticks the box, then presses "ask again now".
        page = await shop.visit([
            ('untick', lambda p: True, {'action': 'resume_auto', 'session_id': sid, 'enabled': False}),
            ('ask now', state_seen('off'), {'action': 'resume_now', 'session_id': sid}),
            ('answered', lambda p: turns_done(1)(p) and state_seen('running')(p), None),
        ])
        hello = page.sent[0]
        check('a page opened later gets the booking in hello, without a state',
              [item.get('session_id') for item in hello.get('resumes', [])] == [sid]
              and 'state' not in hello['resumes'][0] and hello['resumes'][0]['auto'] is True, str(hello.get('resumes')))
        off = page.of('resume', state='off')
        check('unticking the box keeps the question and says the owner switched it off',
              len(off) == 1 and off[0]['reason'] == 'off' and off[0]['auto'] is False, str(page.resumes()))
        check('unticking is remembered for later questions',
              bool(shop.saved) and shop.saved[-1]['dashboard']['auto_resume'] is False, str(shop.saved))
        check('"ask again now" tells the page it is running', page.resumes()[:2] == [('off', 'off'), ('running', '')],
              str(page.resumes()))
        check('the plan was asked a second time, once', len(shop.asked) == 2, str(len(shop.asked)))
        answers = [f for f in page.of('response') if (f.get('content') or '').strip()]
        check('the answer reaches the page', len(answers) == 1 and answers[0]['content'] == ANSWER, str(answers))
        await until(lambda: not BOOK.running())
        check('the ran-out line is replaced by the answer in the chat',
              shop.history(sid) == [('user', QUESTION), ('assistant', ANSWER)], str(shop.history(sid)))
        check('nothing waits and nothing runs afterwards', waiting_ids() == [] and BOOK.running() == [])
    finally:
        shop.close(sid)


# 2. Still out of usage when asked again: booked again, and the tries are counted on -----------------
async def refused_twice_counts_on():
    sid = 'hen-2'
    shop = Shop('hen-2', refusals=2)
    try:
        page = await shop.visit([
            (*START, ask(sid)),
            ('booked', lambda p: state_seen('scheduled')(p) and turns_done(1)(p),
             {'action': 'resume_now', 'session_id': sid}),
            ('booked again', lambda p: state_seen('scheduled', 2)(p) and turns_done(2)(p), None),
        ])
        frames = page.of('resume', state='scheduled')
        check('a second refusal books the same question again as try 1',
              [f['attempt'] for f in frames] == [0, 1] and waiting_ids() == [sid], str(page.resumes()))
        await until(lambda: not BOOK.running())
        check('the chat still ends on one ran-out line', [r for r, _ in shop.history(sid)] == ['user', 'assistant'],
              str(shop.history(sid)))
        # The owner writes something new: the booking goes, with the frame the card understands.
        page = await shop.visit([
            (*START, ask(sid, 'Thôi, cho anh xem đơn hôm nay')),
            ('answered', lambda p: turns_done(1)(p) and state_seen('cancelled')(p), None),
        ])
        gone = page.of('resume', state='cancelled')
        check('a new message cancels the booking, once, with no "stopped" reason',
              len(gone) == 1 and 'reason' not in gone[0] and waiting_ids() == [], str(page.resumes()))
        check('the new message is answered', any(f.get('content') == ANSWER for f in page.of('response')))
        await until(lambda: shop.runtime.get_job(sid) is None)   # the turn has left the chat
        page = await shop.visit([
            ('ask now', lambda p: True, {'action': 'resume_now', 'session_id': sid}),
            ('told', state_seen('gone'), None),
        ])
        check('"ask again now" with nothing waiting answers gone', page.resumes() == [('gone', '')], str(page.resumes()))
    finally:
        shop.close(sid)


# 3. Cut half-way, switch stored off, Stop, the clear command, a busy chat ---------------------------
async def half_answer_is_never_automatic():
    sid = 'hen-3'
    shop = Shop('hen-3', half=True)
    try:
        page = await shop.visit([
            (*START, ask(sid)),
            ('kept', lambda p: state_seen('off')(p) and turns_done(1)(p), None),
        ])
        card = page.of('resume')
        check('a half answer is kept for "ask again" only: partial, not automatic, no time',
              len(card) == 1 and card[0]['reason'] == 'partial' and card[0]['auto'] is False
              and card[0]['resume_at'] == 0 and card[0]['engine'] == 'codex', str(card))
        page = await shop.visit([
            ('tick', lambda p: True, {'action': 'resume_auto', 'session_id': sid, 'enabled': True}),
            ('told', state_seen('off'), None),
        ])
        check('ticking the box cannot make a half answer automatic', page.resumes() == [('off', 'partial')],
              str(page.resumes()))
    finally:
        shop.close(sid)


async def stored_switch_and_stop():
    sid, other = 'hen-4', 'hen-4-other'
    shop = Shop('hen-4', auto=False)   # settings.json as the release before wrote it: auto_resume false
    try:
        page = await shop.visit([
            (*START, ask(sid)),
            ('kept', lambda p: state_seen('off')(p) and turns_done(1)(p), None),
        ])
        check('with the stored switch off the question is kept but not booked',
              page.resumes() == [('off', 'off')] and waiting_ids() == [sid], str(page.resumes()))

        seen = []

        async def watcher(event):
            seen.append(event)

        shop.runtime.add_client('watcher', watcher)
        BOOK.hold(other, None, reset_epoch=time.time() + 600)
        for _ in range(2):   # the page stops over the socket and over HTTP
            await main.stop({'session_id': sid})
        await until(lambda: any(e.get('state') == 'cancelled' for e in seen))
        stopped = [e for e in seen if e.get('type') == 'resume' and e.get('state') == 'cancelled']
        check('Stop cancels the kept question once and says it was Stop',
              stopped == [{'type': 'resume', 'session_id': sid, 'state': 'cancelled', 'reason': 'stopped'}], str(stopped))
        check("Stop leaves another chat's booking alone", waiting_ids() == [other], str(waiting_ids()))

        # Taking a question back out of a chat drops the booking that would have answered it.
        chat = shop.store.create_session(brain='brain')
        shop.store.append_message(chat, 'user', QUESTION)
        BOOK.hold(chat, None, reset_epoch=time.time() + 600)
        reply = await web_chat_commands.sessions_rewind(chat, text=QUESTION, nth=0)
        check('rewinding a chat cancels its booking',
              isinstance(reply, dict) and reply.get('ok') is True and waiting_ids() == [other], str(reply))

        # A turn already runs in the chat when the question would be asked again: it is not asked
        # on top of it. The question keeps waiting, the booking stays, the try is not counted.
        blocker = asyncio.ensure_future(asyncio.Event().wait())
        shop.runtime.register_job(other, blocker, 'chat:busy')
        tries = [item['attempt'] for item in BOOK.waiting() if item['session_id'] == other]
        BOOK.resume_now(other)
        mine = lambda: [e for e in seen if e.get('session_id') == other]
        await until(lambda: [e['state'] for e in mine()][-2:] == ['running', 'scheduled'])
        check('a busy chat is not asked a second question; the card goes back to waiting, not to "gone"',
              [e['state'] for e in mine()][-2:] == ['running', 'scheduled'] and mine()[-1].get('auto') is True
              and not any(e['state'] == 'gone' for e in mine()), str([e.get('state') for e in mine()]))
        check('the question is still kept and that try was not counted',
              waiting_ids() == [other]
              and [item['attempt'] for item in BOOK.waiting() if item['session_id'] == other] == tries,
              str(BOOK.waiting()))
        dropped = BOOK.cancel(other, stopped=True)
        await until(lambda: mine()[-1].get('state') == 'cancelled')
        check('Stop still drops a question that waits behind a busy chat',
              dropped is True and waiting_ids() == [] and mine()[-1].get('state') == 'cancelled',
              str(mine()[-1:]))
        blocker.cancel()
        shop.runtime.remove_client('watcher')
    finally:
        shop.close(sid, other)


# 4. The glue alone: the clock path, and staying until the turn is over ------------------------------
async def glue_waits_for_the_turn():
    runtime, seen, clock = ChatRuntime(), [], [1_800_000_000.0]

    async def page(event):
        seen.append(event)

    runtime.add_client('page', page)
    previous = resume_glue._runtime[0]
    resume_glue.wire(lambda: runtime)
    try:
        book = resume_book.ResumeBook(resume_glue._ask_again, resume_glue._publish, lambda: clock[0], poll=0.002)
        gate, calls = asyncio.Event(), []

        async def start(attempt):
            calls.append(attempt)
            runtime.register_job('s', asyncio.ensure_future(gate.wait()), 'chat:s')

        book.hold('s', start, reset_epoch=clock[0] + 100, attempt=1)
        await asyncio.sleep(0.05)
        check('nothing is asked before the time', calls == [])
        clock[0] += 100 + resume_book.MARGIN_SECONDS
        await until(lambda: calls)
        check('at the time the chat is asked again with the next try number', calls == [2], str(calls))
        await asyncio.sleep(0.05)
        check('the book says the retry is running until the turn ends',
              book.running() == [{'type': 'resume', 'session_id': 's', 'state': 'running'}], str(book.running()))
        gate.set()
        await until(lambda: not book.running())
        check('and no longer once it has ended', book.running() == [])
        await until(lambda: len(seen) >= 2)
        check('pages got the frames in order', [e.get('state') for e in seen] == ['scheduled', 'running'], str(seen))

        # The time comes while another turn holds the chat (often background work reporting back).
        other_turn, asked = asyncio.ensure_future(asyncio.Event().wait()), []
        runtime.register_job('b', other_turn, 'chat:b')
        waits = resume_book.ResumeBook(resume_glue._ask_again, resume_glue._publish, lambda: clock[0],
                                       poll=0.002, busy=resume_glue._chat_busy)

        async def ask_b(attempt):
            asked.append(attempt)

        waits.hold('b', ask_b, reset_epoch=clock[0], attempt=1)
        clock[0] += resume_book.MARGIN_SECONDS + 1
        await asyncio.sleep(0.05)
        for_b = [e.get('state') for e in seen if e.get('session_id') == 'b']
        check('due while the chat is busy: nothing is asked, the booking stays, the card hears no "gone"',
              asked == [] and [item['session_id'] for item in waits.waiting()] == ['b']
              and for_b == ['scheduled'], str(for_b))
        other_turn.cancel()
        await until(lambda: asked)
        check('once the chat is free the question is asked, and the busy wait was not counted',
              asked == [2], str(asked))
        check('the server book is built with the same busy check',
              resume_glue.BOOK._busy is resume_glue._chat_busy)
    finally:
        resume_glue.wire(previous)


def glue_takes_messages_from_a_worker_thread():
    import threading
    runtime, seen = ChatRuntime(), []

    async def page(event):
        seen.append(event)

    async def scene():
        runtime.add_client('page', page)
        resume_glue._publish({'type': 'resume', 'session_id': 'x', 'state': 'gone'})   # the loop is now known
        worker = threading.Thread(target=resume_glue._publish,
                                  args=({'type': 'resume', 'session_id': 'y', 'state': 'gone'},))
        worker.start()
        worker.join()
        await until(lambda: len(seen) >= 2)

    previous = resume_glue._runtime[0]
    resume_glue.wire(lambda: runtime)
    try:
        asyncio.run(scene())
    finally:
        resume_glue.wire(previous)
    check('a message made on a worker thread still reaches the pages',
          [e.get('session_id') for e in seen] == ['x', 'y'], str(seen))
    resume_glue._publish({'type': 'resume', 'session_id': 'z', 'state': 'gone'})
    check('a message with no loop left is dropped without an error', True)


# 5. What other parts and older pages lean on -------------------------------------------------------
def shared_numbers_and_old_frames():
    check('Kanban jobs wait with the same margin and horizon as the chat',
          tasks.LIMIT_GRACE_SECONDS == resume_book.MARGIN_SECONDS
          and tasks.LIMIT_MAX_WAIT_SECONDS == resume_book.HORIZON_SECONDS)
    check('team jobs read the same two numbers',
          team_plan.QUOTA_PAD_S == resume_book.MARGIN_SECONDS
          and team_plan.QUOTA_WAIT_MAX_S == resume_book.HORIZON_SECONDS,
          (team_plan.QUOTA_PAD_S, resume_book.MARGIN_SECONDS))
    check('the numbers are the ones release 1.175.0 used',
          (resume_book.MARGIN_SECONDS, resume_book.HORIZON_SECONDS, resume_book.MAX_ATTEMPTS)
          == (OLD_MARGIN, OLD_HORIZON, OLD_FRAMES[0]['max_attempts']))
    check('main still offers the module to tests', main.resume_glue is resume_glue)

    # A page left open by release 1.175.0 keeps its old script until it reloads: every field it
    # reads must still come, with the same kind of value, for each of the six situations.
    sent = []
    book = resume_book.ResumeBook(run=None, publish=sent.append, now=lambda: OLD_NOW)
    for old in OLD_FRAMES:
        reset = old['resume_at']
        book.hold(old['session_id'], None, reset_epoch=reset, engine=old['engine'], scope=old['scope'],
                  notice=old['notice'], attempt=old['attempt'], partial=old['reason'] == 'partial',
                  auto=old['reason'] != 'off')
    kinds = lambda frame: {key: type(value).__name__.replace('float', 'int') for key, value in frame.items()}  # noqa: E731
    check('each old situation gives a frame with the same fields and kinds of values',
          [kinds(f) for f in sent] == [kinds(f) for f in OLD_FRAMES],
          str([set(kinds(a).items()) ^ set(kinds(b).items()) for a, b in zip(sent, OLD_FRAMES)]))
    # Without a running loop nothing can be booked, so the first one reads "off" here; the rest match.
    check('and the same state and reason for the five that are never automatic',
          [(f['state'], f['reason']) for f in sent[1:]] == [(f['state'], f['reason']) for f in OLD_FRAMES[1:]],
          str([(f['state'], f['reason']) for f in sent]))
    check('the reopening time is passed on unchanged when nothing is booked',
          [f['resume_at'] for f in sent[1:]] == [f['resume_at'] for f in OLD_FRAMES[1:]])
    hello = book.waiting()
    check('the hello list has the old fields too', [set(item) for item in hello]
          == [set(old) - {'type', 'state'} for old in OLD_FRAMES], str(hello[:1]))


def ran_out_line_is_removed_alone():
    line = 'Hết lượt ChatGPT.'
    store = SessionStore(TMP / 'pop.db')
    sid = store.create_session(brain='brain')
    store.append_message(sid, 'user', QUESTION)
    store.append_message(sid, 'assistant', line)
    check('other words are not removed', store.pop_last_message(sid, 'assistant', 'khác') is False)
    check('another role is not removed', store.pop_last_message(sid, 'user') is False)
    check('the ran-out line is removed', store.pop_last_message(sid, 'assistant', line) is True)
    check('only the question is left, and the count follows',
          [m['role'] for m in store.get_messages(sid)] == ['user']
          and (store.get_session(sid) or {}).get('msg_count') == 1)
    check('an unknown chat does not break it', store.pop_last_message('khong-co', 'assistant') is False)


SCENES = (booked_then_asked_again, refused_twice_counts_on, half_answer_is_never_automatic,
          stored_switch_and_stop, glue_waits_for_the_turn, glue_takes_messages_from_a_worker_thread,
          shared_numbers_and_old_frames, ran_out_line_is_removed_alone)

if __name__ == '__main__':
    for scene in SCENES:
        try:
            result = scene()
            if result is not None:
                asyncio.run(result)
        except Exception:  # noqa: BLE001 - one broken scene must not hide the others
            traceback.print_exc()
            check(f'{scene.__name__} ran to the end', False)
    if failed:
        print(f'\n{len(failed)} FAIL: {failed}')
        raise SystemExit(1)
    print('\nOK')
