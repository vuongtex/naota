"""The rewritten blocks of the chat channels keep their behaviour (fakes only, NO network).

    python tests/run.py kenh_viet_lai_hanh_vi

What is pinned:
  1. Telegram `_post` sits out HTTP 429 at most RETRIES_ON_429 times: never more posts than
     1 + RETRIES_ON_429, one wait per retry, and it stops at the first answer that is not 429.
  2. Telegram `_call_answer`: /stop (cancel) gives the stop marker, a crash gives the error line
     to the owner and silence in human mode, a normal reply (None included) passes through.
  3. Telegram albums: three parts in quick succession are answered ONCE, with all three parts.
  4. WhatsApp `_answer_once` mirrors Telegram, and `stop()` cancels the running turns, empties
     the queues and frees the registry slot.
  5. chat_bridge: `attach_unread` (JSON key or tagged line), the one-shot socket hands out its
     frame once then disconnects, `luot_xong` schedules one notice and none outside a loop.
  6. Inbox `_comment_of`: finds the customer comment, ignores a non-customer row, and an id that
     is not a number gives None instead of breaking the send.
  7. `manual_answer`: when building the turn meta fails, the chat is NOT left marked busy.
"""

from _paths import SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-kenh-viet-lai-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import telegram_bot as tb  # noqa: E402
import whatsapp_bot as wb  # noqa: E402
import chat_bridge as cb  # noqa: E402

failures = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        failures.append(name)


class _Resp:
    def __init__(self, code):
        self.status_code = code
        self.headers = {}

    def json(self):
        return {'ok': self.status_code == 200, 'parameters': {'retry_after': 0}}


class _Client:
    def __init__(self, codes):
        self.codes = list(codes)
        self.posts = 0

    async def post(self, url, **kw):
        self.posts += 1
        code = self.codes.pop(0) if self.codes else 200
        return _Resp(code)


_real_sleep = asyncio.sleep
waits = []


async def _fast_sleep(seconds, *a, **k):
    waits.append(seconds)
    await _real_sleep(0)


def _bot():
    return tb.TelegramBot('123:abc', chat_id='1', answer_fn=None)


# ---- 1. 429 retries ------------------------------------------------------------------------------
async def _t429():
    bot = _bot()
    asyncio.sleep = _fast_sleep
    try:
        n = tb.RETRIES_ON_429
        for codes, posts, last in (
            ([200], 1, 200),
            ([429, 200], 2, 200),
            ([429] * (n + 5), n + 1, 429),
        ):
            waits.clear()
            client = _Client(codes)
            response = await bot._post(client, 'sendMessage', json={'chat_id': 1})
            check(f'_post {codes[:3]}: {posts} posts', client.posts == posts)
            check(f'_post {codes[:3]}: one wait per retry', len(waits) == posts - 1)
            check(f'_post {codes[:3]}: last answer {last}', response.status_code == last)
    finally:
        asyncio.sleep = _real_sleep


asyncio.run(_t429())


# ---- 2. _call_answer -----------------------------------------------------------------------------
async def _tcall():
    bot = _bot()

    async def ok(text, meta, progress):
        return 'xin chào'

    async def none(text, meta, progress):
        return None

    async def boom(text, meta, progress):
        raise RuntimeError('hỏng')

    async def cancelled(text, meta, progress):
        raise asyncio.CancelledError()

    bot.answer_fn = ok
    check('_call_answer passes a reply through', await bot._call_answer('a', {}, None) == 'xin chào')
    bot.answer_fn = none
    check('_call_answer passes None through', await bot._call_answer('a', {}, None) is None)
    bot.answer_fn = cancelled
    check('_call_answer: cancel gives the stop marker',
          await bot._call_answer('a', {}, None) is tb._TURN_STOPPED)
    bot.answer_fn = boom
    owner = await bot._call_answer('a', {}, None)
    check('_call_answer: crash shows the error to the owner',
          isinstance(owner, str) and 'RuntimeError' in owner and 'hỏng' in owner)
    bot.giau_trang_thai = True
    human = await bot._call_answer('a', {}, None)
    check('_call_answer: crash stays silent in human mode', human == tb._im_khi_hong())


asyncio.run(_tcall())


# ---- 3. albums -----------------------------------------------------------------------------------
async def _talbum():
    bot = _bot()
    turns = []

    async def ingest(client, part):
        return f'[file {part["message_id"]}]'

    async def dispatch(client, chat, text, meta):
        turns.append(text)

    bot._ingest_attachment = ingest
    bot._dispatch = dispatch
    bot._build_meta = lambda message: {'message_id': message['message_id']}
    old_wait = tb.ALBUM_WAIT
    tb.ALBUM_WAIT = 0.05
    try:
        for i, caption in ((1, ''), (2, 'ảnh sản phẩm'), (3, '')):
            bot._album_add(None, 1, {'media_group_id': 'g', 'message_id': i, 'caption': caption})
            await _real_sleep(0.01)
        await _real_sleep(0.3)
    finally:
        tb.ALBUM_WAIT = old_wait
    check('album answered once', len(turns) == 1)
    check('album turn has every part and the caption once',
          bool(turns) and all(f'[file {i}]' in turns[0] for i in (1, 2, 3))
          and turns[0].count('ảnh sản phẩm') == 1)
    check('album forgotten afterwards', 'g' not in bot._albums)


asyncio.run(_talbum())


# ---- 4. WhatsApp ---------------------------------------------------------------------------------
async def _twa():
    bot = wb.WhatsAppBot({'phone_number_id': 'p1', 'access_token': 't'}, chat_id='', answer_fn=None)

    async def ok(text, meta, progress):
        return None

    async def boom(text, meta, progress):
        raise ValueError('x')

    async def cancelled(text, meta, progress):
        raise asyncio.CancelledError()

    bot.answer_fn = ok
    check('wa _answer_once wraps None', await bot._answer_once('a', {}, None) == (None,))
    bot.answer_fn = cancelled
    check('wa _answer_once: cancel gives None', await bot._answer_once('a', {}, None) is None)
    bot.answer_fn = boom
    out = await bot._answer_once('a', {}, None)
    check('wa _answer_once: crash shows the error', out and 'ValueError' in out[0])
    bot.giau_trang_thai = True
    check('wa _answer_once: human mode silent', await bot._answer_once('a', {}, None) == (tb._im_khi_hong(),))

    turn = asyncio.create_task(_real_sleep(60))
    bot._current = {'c1': turn}
    bot._cho = {'c1': {'texts': ['x']}}
    wb._REGISTRY['p1'] = bot
    bot.stop()
    await _real_sleep(0)
    check('wa stop cancels the running turn', turn.cancelled())
    check('wa stop empties the queues', bot._current == {} and bot._cho == {})
    check('wa stop frees its registry slot', 'p1' not in wb._REGISTRY)
    other = wb.WhatsAppBot({'phone_number_id': 'p1', 'access_token': 't'}, chat_id='', answer_fn=None)
    wb._REGISTRY['p1'] = other
    bot._unregister()
    check('wa _unregister leaves a newer bot alone', wb._REGISTRY.get('p1') is other)
    wb._REGISTRY.pop('p1', None)


asyncio.run(_twa())


# ---- 5. chat_bridge ------------------------------------------------------------------------------
old_unread = cb.unread_results
cb.unread_results = lambda source: {'job': 1}
check('attach_unread adds a key to a JSON object',
      cb.attach_unread('t', '{"a": 1}', 's') == '{"a": 1, "unread_results": {"job": 1}}')
check('attach_unread tags a plain line', cb.attach_unread('t', 'ERROR: x', 's').startswith('ERROR: x\n\n[unread_results] '))
check('attach_unread tags a JSON list', cb.attach_unread('t', '[1]', 's').startswith('[1]\n\n[unread_results]'))
check('attach_unread tags broken JSON', cb.attach_unread('t', '{oops', 's').startswith('{oops\n\n[unread_results]'))
skip = next(iter(cb.UNREAD_SKIP_TOOLS))
check('attach_unread skips its own tool', cb.attach_unread(skip, 'r', 's') == 'r')
cb.unread_results = lambda source: None
check('attach_unread leaves a result alone with nothing unread', cb.attach_unread('t', 'r', 's') == 'r')
cb.unread_results = old_unread


async def _tsock():
    from starlette.websockets import WebSocketDisconnect

    sock = cb._OneShotSocket({'action': 'send', 'text': 'chào'})
    first = await sock.receive_text()
    check('one-shot socket hands out its frame', '"chào"' in first)
    try:
        await sock.receive_text()
        check('one-shot socket disconnects after', False)
    except WebSocketDisconnect:
        check('one-shot socket disconnects after', True)
    await sock.send_text('{"type": "busy"}')
    await sock.send_text('not json')
    check('one-shot socket keeps only JSON frames', sock.received == [{'type': 'busy'}])
    await sock.accept()
    await sock.close()


asyncio.run(_tsock())

old = (cb.co_viec, dict(cb._HOST), cb._notify_when_unread)
started = []


async def _fake_notify(sid):
    started.append(sid)


cb.co_viec = lambda sid: True
cb._HOST['bao'] = lambda *a: None
cb._notify_when_unread = _fake_notify
cb._notice_pending.discard('s1')
cb.luot_xong('s1')
check('luot_xong outside a loop schedules nothing', 's1' not in cb._notice_pending)


async def _tluot():
    cb.luot_xong('s1')
    cb.luot_xong('s1')
    await _real_sleep(0)


asyncio.run(_tluot())
check('luot_xong schedules one notice', started == ['s1'])
cb._notice_pending.discard('s1')
cb.co_viec, cb._notify_when_unread = old[0], old[2]
cb._HOST.clear()
cb._HOST.update(old[1])


# ---- 6. _comment_of ------------------------------------------------------------------------------
import routes.conversations as conv_routes  # noqa: E402

store = conv_routes.conversations
saved = (store.is_comment_chat, store.tin_nhan)
store.is_comment_chat = lambda c: True
store.tin_nhan = lambda conv_id, limit=500: [
    {'id': 5, 'sender_type': 'customer', 'external_message_id': 'cmt_5', 'sender_name': 'Lan', 'text': 'giá?'},
    {'id': 6, 'sender_type': 'human', 'external_message_id': 'cmt_6', 'text': 'shop đây'},
]
c = {'id': 1}
found = conv_routes._comment_of(c, 5)
check('_comment_of finds the customer comment', bool(found) and found['id'] == 'cmt_5' and found['name'] == 'Lan')
check('_comment_of ignores a non-customer row', conv_routes._comment_of(c, 6) is None)
check('_comment_of: no id gives None', conv_routes._comment_of(c, 0) is None)
check('_comment_of: an id that is not a number gives None', conv_routes._comment_of(c, 'abc') is None)


def _broken(conv_id, limit=500):
    raise OSError('db')


store.tin_nhan = _broken
check('_comment_of: unreadable history gives None', conv_routes._comment_of(c, 5) is None)
store.is_comment_chat, store.tin_nhan = saved


# ---- 7. manual_answer busy mark -----------------------------------------------------------------
import chatbot_runtime as cr  # noqa: E402

saved_rt = (cr.chatbot_store.get_bot, cr.manual_meta)
cr.chatbot_store.get_bot = lambda bot_id: {'id': bot_id}


def _meta_fails(conv, last):
    raise KeyError('broken row')


cr.manual_meta = _meta_fails
conv = {'id': 987654, 'bot_id': 'b1'}
msgs = [{'id': 1, 'sender_type': 'customer', 'text': 'còn hàng không?'}]


async def _tmanual():
    for attempt in (1, 2):
        try:
            out = await cr.manual_answer(conv, msgs)
        except KeyError:
            out = None
        check(f'manual_answer attempt {attempt} is not refused as busy',
              not (isinstance(out, dict) and out.get('code') == 'busy'))
    check('manual_answer leaves no busy mark', 987654 not in cr._MANUAL_BUSY)


asyncio.run(_tmanual())
cr.chatbot_store.get_bot, cr.manual_meta = saved_rt

print()
if failures:
    print(f'{len(failures)} FAILED: {failures}')
    sys.exit(1)
print('all ok')
