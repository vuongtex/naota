"""Naota Gate chat tools: an outside AI reads and writes Naota chats the way the owner would by hand.

    python tests/run.py naota_gate_chat -v      (offline)

Background (owner report, 02/11): ChatGPT handed work to Naota through Kanban, so nobody could follow a job and
Naota learned nothing, because the exchange never passed through a chat. This file drives the real web chat loop
(`main._chat_socket`) with a fake API engine (the provider's HTTP is faked) and pins:

1. A message sent through the Gate is an ordinary chat turn: the owner message is stored with a source header, the
   reply is stored, the conversation log (read by self-learning) gets the turn, the open tab gets `external_message`.
2. While a chat is still answering, a new message becomes a follow-up: accepted, and answered too.
3. Customer (bot) chats and group sessions can be neither read nor written.
4. The chat tools exist only behind the Gate door; sending needs "Can do everything", notes need "Drafts only" or "Can do everything".
5. The source header never shows in chat titles, share pages or bubbles.
6. Notes: the outside AI files what is worth keeping from its own chat; no Naota turn runs, yet the note lands in
   History, the conversation log and self-learning, one chat "Từ <AI>: <title>" per outside conversation.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, json, os

os.environ['NAOTA_API_STREAM_TOOLS'] = '0'
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-gate-tools-')

from _chat_frame import run_case  # noqa: E402
import main, engine, chat_bridge as bridge, mcp_hub, sessions, share_render  # noqa: E402
from chat_runtime import ChatRuntime  # noqa: E402

red = []


def check(label, passed, why=None):
    note = '' if passed or why is None else f'  ({why})'
    print(('ok   ' if passed else 'FAIL ') + label + note)
    if not passed:
        red.append(label)


# ---------------------------------------------------------------------------
# A fake provider: it answers "ĐÃ LÀM: <last line the owner wrote>", after a delay the test can stretch.
# ---------------------------------------------------------------------------
delay = {'seconds': 0.02}
engine_calls = []


class FakeHttpReply:
    def __init__(self, payload):
        self.status_code = 200
        self.headers = {}
        self._payload = payload
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


def last_owner_line(messages):
    owner_texts = [m.get('content') for m in messages if m.get('role') == 'user']
    text = str(owner_texts[-1] if owner_texts else '').strip()
    return text.splitlines()[-1] if text else ''


class FakeProvider:
    count_calls = False

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        if FakeProvider.count_calls:
            engine_calls.append(url)
        await asyncio.sleep(delay['seconds'])
        said = last_owner_line((json or {}).get('messages') or [])
        return FakeHttpReply(
            {
                'choices': [{'message': {'content': 'ĐÃ LÀM: ' + said[:120]}}],
                'usage': {'prompt_tokens': 1, 'completion_tokens': 1},
            }
        )


async def returns_none(*args, **kwargs):
    return None


async def returns_false(*args, **kwargs):
    return False


conversation_log = []
learning_queue = []


async def queue_learning(brain, sid, owner_text, reply_text):
    learning_queue.append((sid, owner_text, reply_text))


runtime = ChatRuntime()
main._CHAT_RUNTIME = runtime
main.cfgmod.gate_active = lambda: False
main._chat_provider = lambda _cfg: ('openrouter', 'api', 'test-key', 'test-model')
main._reasoning_level = lambda _cfg: 'off'
main.log_conversation = lambda brain, owner, reply: conversation_log.append((owner, reply))
main.usage_store.record = lambda *a, **k: None
main._schedule_cancel_action = returns_none
main.compaction.maybe_compact = returns_false
main.learn_feature.enqueue = queue_learning
engine.httpx.AsyncClient = FakeProvider

# ---------------------------------------------------------------------------
# The brain and its chats
# ---------------------------------------------------------------------------
BRAIN = main._brain_key(str(Path(tempfile.mkdtemp(prefix='gate-brain-')).resolve()))
# Brains made before startup get their system skills at startup. This one comes later, so sync it here, or the
# first turn that builds the skill router would sync it and add a "skills created" notice after the reply.
main.system_sync.ensure_synced(main._brain_root(BRAIN))
store = main.get_store()


def new_chat(title, channel=None):
    extra = {'channel': channel} if channel else {}
    return store.create_session(brain=BRAIN, engine='test', model='test', title=title, **extra)


OWNER_CHAT = new_chat('Viết Web bán cà phê rang xay')
store.append_message(OWNER_CHAT, 'user', 'Dựng giúp anh trang web bán cà phê rang xay')
store.append_message(OWNER_CHAT, 'assistant', 'Em làm xong bản nháp trang chủ rồi.')
CUSTOMER_CHAT = new_chat('Viết web khách hỏi', channel='bot:shop')
store.append_message(CUSTOMER_CHAT, 'user', 'khách hỏi giá web')
COWORKER_CHAT = new_chat('Cộng sự viết bài', channel='agent:viet-bai')

tab_events = []


async def open_tab(event):
    tab_events.append(event)


runtime.add_client('test-tab', open_tab)

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)


def run(coro):
    return loop.run_until_complete(coro)


def session_count():
    return len(store.list_sessions(limit=400, channel='*'))


def owner_texts(sid):
    return [m['content'] for m in store.get_messages(sid) if m['role'] == 'user']


# ============================================================
# 1. Finding and reading chats
# ============================================================
found = bridge.tim('viet web')
found_ids = [row['id'] for row in found['results']]
check("search ignores diacritics: 'viet web' finds 'Viết Web bán cà phê rang xay'", OWNER_CHAT in found_ids, found)
check('a customer (bot) chat never shows up in search', CUSTOMER_CHAT not in found_ids, found_ids)
check(
    'search also matches the text of old messages',
    OWNER_CHAT in [row['id'] for row in bridge.tim('rang xay')['results']],
)
check(
    'an empty query lists the newest chats',
    OWNER_CHAT in [row['id'] for row in bridge.tim('')['results']],
)
history = bridge.doc(OWNER_CHAT, 10)
check(
    'reading a chat gives the messages oldest first with their roles',
    history['ok'] and [m['role'] for m in history['messages']] == ['user', 'assistant'],
    history,
)
check('reading a customer chat is refused', not bridge.doc(CUSTOMER_CHAT)['ok'])

# ============================================================
# 2. Sending runs a real chat turn
# ============================================================
tab_events.clear()
sent = run(bridge.gui(OWNER_CHAT, 'Anh chốt tông nâu đất. Làm tiếp trang thanh toán.', 'ChatGPT'))
check('sending into an owner chat starts a turn', sent.get('ok') and sent.get('mode') == 'started', sent)
outcome = run(bridge.ket_qua(OWNER_CHAT, sent['after_id'], 10))
check(
    'the result is the reply to that very message',
    outcome.get('status') == 'done' and 'trang thanh toán' in outcome.get('answer', ''),
    outcome,
)
stored_owner = owner_texts(OWNER_CHAT)[-1]
check(
    'the stored owner message starts with the Gate source header',
    stored_owner.startswith(bridge.KHOI_GATE) and 'ChatGPT' in stored_owner,
    stored_owner[:120],
)
check('nguon_cua reads the source name back', bridge.nguon_cua(stored_owner) == 'ChatGPT')
last_stored = store.get_messages(OWNER_CHAT)[-1]
check(
    'the reply is stored in the session',
    last_stored['role'] == 'assistant' and 'ĐÃ LÀM' in last_stored['content'],
)
check(
    'the turn reaches the conversation log that self-learning reads',
    any('trang thanh toán' in owner for owner, _ in conversation_log),
    conversation_log[-1:] or None,
)
kinds = [event.get('type') for event in tab_events]
pushed = [event for event in tab_events if event.get('type') == 'external_message']
first_text_at = next(
    (i for i, kind in enumerate(kinds) if kind in ('stream', 'response')), len(tab_events)
)
check(
    'the open tab gets external_message with the source before any reply text',
    bool(pushed)
    and pushed[0]['session_id'] == OWNER_CHAT
    and pushed[0]['source'] == 'ChatGPT'
    and tab_events.index(pushed[0]) < first_text_at,
    kinds[:8],
)
check(
    'the tab watching the chat gets the usual turn events, turn_done included',
    any(e.get('type') == 'turn_done' and e.get('session_id') == OWNER_CHAT for e in tab_events),
    sorted(set(kinds)),
)
recent = bridge.doc(OWNER_CHAT, 4)['messages']
check(
    "read back, a Gate message carries 'via' and its text has no header",
    any(m.get('via') == 'ChatGPT' and not m['text'].startswith('[') for m in recent),
    recent,
)

# ============================================================
# 3. A busy chat turns the next message into a follow-up
# ============================================================
delay['seconds'] = 0.6


async def two_jobs_in_a_row():
    first = await bridge.gui(OWNER_CHAT, 'Việc A: viết mô tả gói cà phê.', 'Claude')
    await asyncio.sleep(0.1)
    second = await bridge.gui(OWNER_CHAT, 'Việc B: thêm nút đặt mua.', 'Claude')
    waited = await bridge.ket_qua(OWNER_CHAT, first['after_id'], 20)
    return first, second, waited


first, second, waited = run(two_jobs_in_a_row())
check(
    'a second message while answering is accepted as a follow-up',
    first.get('mode') == 'started' and second.get('ok') and second.get('mode') == 'queued',
    (first, second),
)
check(
    'waiting on the first covers the follow-up turn as well',
    waited.get('status') == 'done' and 'Việc B' in waited.get('answer', ''),
    waited,
)
delay['seconds'] = 0.02

# ============================================================
# 4. Which chats and which messages are allowed
# ============================================================
refusals = {
    'a customer chat': (CUSTOMER_CHAT, 'xin chào'),
    'a chat that does not exist': ('khong-co', 'x'),
    'a blank message': (OWNER_CHAT, '   '),
    'a message over the size limit': (OWNER_CHAT, 'a' * (bridge.MAX_TIN + 1)),
}
for what, (sid, text) in refusals.items():
    check(f'sending is refused for {what}', not run(bridge.gui(sid, text, 'ChatGPT'))['ok'])

# No chat id: a NEW chat opens instead of the job landing in whatever chat the owner has open.
owner_chat_size = len(store.get_messages(OWNER_CHAT))
fresh = run(bridge.gui('', 'Kiểm tra swap của VPS.', 'Claude', title='Thêm swap cho VPS'))
check(
    'no id: a NEW chat opens with the title the AI gave',
    fresh.get('ok')
    and fresh.get('new')
    and fresh['id'] != OWNER_CHAT
    and fresh.get('title') == 'Thêm swap cho VPS',
    fresh,
)
fresh_result = run(bridge.ket_qua(fresh['id'], fresh['after_id'], 10)) if fresh.get('ok') else {}
check(
    'the new chat runs a real turn and answers',
    fresh_result.get('status') == 'done' and 'swap' in fresh_result.get('answer', ''),
    fresh_result,
)
check('the chat the owner had open gets nothing extra', len(store.get_messages(OWNER_CHAT)) == owner_chat_size)
fresh_row = store.get_session(fresh['id']) or {}
check(
    "the new chat is the owner's web chat in the same brain",
    fresh_row.get('channel') == 'web' and main._brain_key(fresh_row.get('brain')) == BRAIN,
    fresh_row,
)
untitled = run(bridge.gui('', 'Việc thứ hai không tên.', 'Claude'))
if untitled.get('ok'):
    run(bridge.ket_qua(untitled['id'], untitled['after_id'], 10))
untitled_row = store.get_session(untitled.get('id', '')) or {}
check(
    'no title: the first turn names the chat from the message, without the Gate header',
    untitled.get('ok') and (untitled_row.get('title') or '').startswith('Việc thứ hai'),
    untitled_row,
)
before = session_count()
bad = run(bridge.gui('', 'x', 'Claude', effort='khong-co-muc-nay'))
check(
    'a new chat whose send fails leaves no empty chat behind',
    not bad.get('ok') and session_count() == before,
    bad,
)
check(
    'no id and a blank message: refused, nothing opened',
    not run(bridge.gui('', '  ', 'Claude'))['ok'] and session_count() == before,
)
check(
    'a coworker chat and a web chat accept Gate messages',
    bridge.gui_duoc('agent:viet-bai') and bridge.gui_duoc('web'),
)
check(
    'team, workflow and telegram sessions do not',
    not any(bridge.gui_duoc(channel) for channel in ('team:x', 'workflow:x', 'telegram')),
)
check(
    'a source name cannot break out of the header',
    bridge.ten_nguon('Evil] [x.\nhack') == 'Evil x hack',
)
check("a blank source name becomes 'AI'", bridge.ten_nguon('') == 'AI')

# ============================================================
# 5. The Gate door of the hub
# ============================================================
CHATGPT_DOOR = {'source': 'ChatGPT'}


def listed_tools(mode, gate):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
    answer = run(mcp_hub._handle_one(request, mode, gate=gate))
    return [tool['name'] for tool in answer['result']['tools']]


def call_tool(name, arguments, mode='full', gate=CHATGPT_DOOR):
    request = {
        'jsonrpc': '2.0',
        'id': 2,
        'method': 'tools/call',
        'params': {'name': name, 'arguments': arguments},
    }
    answer = run(mcp_hub._handle_one(request, mode, gate=gate))['result']
    return answer['content'][0]['text'], answer['isError']


at_full = listed_tools('full', CHATGPT_DOOR)
check(
    'Full access lists every chat tool',
    all(name in at_full for name in bridge.TOOLS),
    [name for name in at_full if 'chat' in name],
)
at_suggest = listed_tools('suggest', CHATGPT_DOOR)
check(
    'Read only: find and read are there, send is not',
    'naota_chat_send' not in at_suggest
    and 'naota_chat_find' in at_suggest
    and 'naota_chat_read' in at_suggest,
)
without_door = listed_tools('full', None)
check(
    "outside the Gate (Naota's own engine) no chat tool is listed",
    not any(name in without_door for name in bridge.TOOLS),
)

text, failed = call_tool('naota_chat_send', {'id': OWNER_CHAT, 'message': 'thử'}, mode='suggest')
check('send at Read only: a clear error and nothing sent', failed and 'ERROR: naota_chat_send needs the "Can do everything" level.' in text, text)
text, failed = call_tool('naota_chat_find', {'query': 'viet web'})
check('find through the hub returns JSON naming the chat', not failed and OWNER_CHAT in text, text[:200])
text, failed = call_tool(
    'naota_chat_send', {'id': OWNER_CHAT, 'message': 'Gửi qua hub nhé.', 'wait_seconds': 10}
)
hub_sent = {} if failed else json.loads(text)
hub_result = hub_sent.get('result') or {}
check(
    'send through the hub can wait for the reply inside the same call',
    hub_sent.get('ok')
    and hub_result.get('status') == 'done'
    and 'Gửi qua hub' in hub_result.get('answer', ''),
    text[:300],
)
check(
    'the source comes from the Gate door',
    bridge.nguon_cua(owner_texts(OWNER_CHAT)[-1]) == 'ChatGPT',
)
text, failed = call_tool(
    'naota_chat_result',
    {'id': OWNER_CHAT, 'after_id': hub_sent.get('after_id', 0), 'wait_seconds': 0},
)
check('the result tool can be called again later', not failed and '"done"' in text, text[:200])

# ============================================================
# 5b. Notes
# ============================================================
FakeProvider.count_calls = True
conversation_log.clear()
learning_queue.clear()
tab_events.clear()

at_draft = listed_tools('auto', CHATGPT_DOOR)
check(
    'Draft level: the note tool is listed, send is not',
    'naota_chat_note' in at_draft and 'naota_chat_send' not in at_draft,
)
check('Read only: no note tool', 'naota_chat_note' not in listed_tools('suggest', CHATGPT_DOOR))
text, failed = call_tool('naota_chat_note', {'title': 'Viết Web', 'asked': 'x'}, mode='suggest')
check('a note at Read only: an error, nothing stored', failed and 'ERROR: naota_chat_note needs the "Drafts only" or "Can do everything" level.' in text, text)

text, failed = call_tool(
    'naota_chat_note',
    {
        'title': 'Khuyến mãi hè',
        'asked': 'Anh muốn chạy quảng cáo cà phê đá mùa hè',
        'answered': 'Đưa ra ba mức ngân sách để anh chọn.',
        'decided': 'Chốt mức 2: 3 triệu mỗi tuần, vừa sức quỹ.',
    },
    mode='auto',
)
NOTE_CHAT = '' if failed else json.loads(text).get('id', '')
check('a note at Draft level is stored and returns the chat id', not failed and NOTE_CHAT, text)
note_row = store.get_session(NOTE_CHAT) or {}
check(
    "the note chat is titled 'Từ ChatGPT: <title>' and shows in History",
    note_row.get('title') == 'Từ ChatGPT: Khuyến mãi hè'
    and NOTE_CHAT in [row['id'] for row in store.list_sessions(limit=50)],
    note_row.get('title'),
)
first_note = store.get_messages(NOTE_CHAT)[0]
check(
    'the note is an owner message with the source label and all three parts',
    first_note['role'] == 'user'
    and bridge.nguon_cua(first_note['content']) == 'ChatGPT'
    and 'mức 2' in first_note['content']
    and 'Chủ đã chốt' in first_note['content'],
    first_note['content'][:200],
)
check('no Naota turn ran (the engine was never called)', not engine_calls)
check(
    'the note is in the conversation log',
    any('mức 2' in owner for owner, _ in conversation_log),
    conversation_log,
)
check(
    'the note is queued for self-learning',
    any(sid == NOTE_CHAT and 'mức 2' in owner for sid, owner, _ in learning_queue),
)
check(
    'the open tab sees the message and the confirmation line right away',
    any(e.get('type') == 'external_message' and e.get('session_id') == NOTE_CHAT for e in tab_events)
    and any(e.get('type') == 'push' and e.get('session_id') == NOTE_CHAT for e in tab_events),
)
text, failed = call_tool(
    'naota_chat_note',
    {'title': '  khuyến mãi   HÈ ', 'asked': 'Thêm kênh Zalo nữa nhé', 'decided': 'Thêm Zalo'},
    mode='full',
)
check(
    'the same title (other case, extra spaces) keeps writing into the same chat',
    not failed and json.loads(text)['id'] == NOTE_CHAT and len(store.get_messages(NOTE_CHAT)) == 4,
    text,
)
text, failed = call_tool(
    'naota_chat_note',
    {'title': 'Khuyến mãi hè', 'asked': 'Claude nói'},
    gate={'source': 'Claude'},
)
claude_note = {} if failed else json.loads(text)
check(
    "a note from Claude gets its own chat 'Từ Claude: ...'",
    not failed
    and claude_note['id'] != NOTE_CHAT
    and claude_note['title'] == 'Từ Claude: Khuyến mãi hè',
    text,
)
text, failed = call_tool(
    'naota_chat_note',
    {'id': OWNER_CHAT, 'asked': 'Anh chốt tông nâu đất cho trang chủ', 'decided': 'Tông nâu đất'},
)
check(
    'with an id the note goes straight into that existing chat',
    not failed
    and json.loads(text)['id'] == OWNER_CHAT
    and 'Tông nâu đất' in owner_texts(OWNER_CHAT)[-1],
    text,
)
text, failed = call_tool('naota_chat_note', {'id': CUSTOMER_CHAT, 'asked': 'x'})
check('a note never goes into a customer chat', failed, text)
text, failed = call_tool('naota_chat_note', {'asked': 'thiếu tên'})
check('neither title nor id: a clear error', failed and 'title is required' in text, text)
text, failed = call_tool('naota_chat_note', {'title': 'x', 'answered': 'chỉ có câu trả lời'})
check('nothing the owner asked or decided: not stored', failed, text)
check('after all those notes Naota still ran no turn', not engine_calls)

store.delete(NOTE_CHAT)
text, failed = call_tool('naota_chat_note', {'title': 'Khuyến mãi hè', 'asked': 'Ghi lại sau khi xoá'})
check(
    'once the owner deletes the note chat, the next note opens a new one',
    not failed and json.loads(text)['id'] != NOTE_CHAT,
    text,
)

import localefmt  # noqa: E402

real_ui_language = localefmt.ngon_ngu_giao_dien
localefmt.ngon_ngu_giao_dien = lambda *a, **k: 'en'
try:
    text, failed = call_tool('naota_chat_note', {'title': 'Launch plan', 'asked': 'English UI'})
finally:
    localefmt.ngon_ngu_giao_dien = real_ui_language
check(
    "with an English UI the note chat is titled 'From ChatGPT: ...'",
    not failed and json.loads(text)['title'] == 'From ChatGPT: Launch plan',
    text,
)
FakeProvider.count_calls = False

note_header = bridge.khoi_ghi_chep('ChatGPT') + 'x'
check(
    'the note header shares the Gate prefix, so titles and share pages strip it',
    share_render.chu_nguoi_go(note_header) == 'x' and sessions.title_from_message(note_header) == 'x',
)

# ============================================================
# 6. The source header stays out of what people read
# ============================================================
raw = bridge.khoi('ChatGPT') + 'làm tiếp trang thanh toán'
check(
    'chat titles drop the Gate header',
    sessions.title_from_message(raw) == 'làm tiếp trang thanh toán',
    sessions.title_from_message(raw),
)
check('share pages drop the Gate header', share_render.chu_nguoi_go(raw) == 'làm tiếp trang thanh toán')

# A message arriving while the chat is open is in tests/js/test_chat_turns.js (external_message).
wrong = run_case("""
const tab = await openTab();
tab.server.seed('g', 2);
tab.server.add('g', 'user', '[GỬI QUA NAOTA GATE: Claude Code. Không phải chủ gõ]\\n\\nbáo cáo đi');
await tab.win.NaotaSessions.open('g');
const look = (page) => [page.users().pop(), page.all('.msg-gate .tin-via').map((el) => el.textContent)];
eq(look(tab), ['báo cáo đi', ['chat.via_gate Claude Code']]);
eq(look(await tab.reload()), ['báo cáo đi', ['chat.via_gate Claude Code']]);
""")
check('an old chat shows the words without the Gate header, under the name of the sender' + wrong, not wrong)
for lang in ('vi', 'en'):
    strings = json.loads((ROOT / 'dashboard' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
    check(f'i18n {lang}: chat.via_gate has a {{src}} slot', '{src}' in strings.get('chat.via_gate', ''))

print()
print(f'{len(red)} FAIL: {red}' if red else 'ALL PASS')
raise SystemExit(1 if red else 0)
