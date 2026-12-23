"""Personal Zalo: a customer who keeps typing while the bot drafts gets ONE merged answer.

    python tests/run.py cau_tra_loi_cu      (offline, fake MCP)

Real case: a parent sent messages 8 to 15 seconds apart while each draft took the bot 8 to 18
seconds. The next message landed mid-draft, so the reply that went out was already stale ("please
send your phone number" right after they had sent it), and the later message then got a reply of
its own. Now a finished draft is dropped if the customer has typed more text in the meantime, and
their words are carried into the next turn alongside the new message.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, contextlib, os, sys, tempfile, time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-zpcu-')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import channels, chatbot_store, conversations, zalo_personal_channel as zc# noqa: E402,F401
import _bot_harness as chatbot_runtime  # noqa: E402
from channels import zalo_personal as zp  # noqa: E402

failures = []


def check(name, cond, detail=''):
    suffix = f'  [{detail}]' if detail and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + suffix)
    if not cond:
        failures.append(name)


ACCOUNT = {'id': 'zalo-1', 'label': 'Zalo của tôi', 'connector_id': 'zalo'}
KNOWN_THREADS = ('u1', 'u2', 'u3', 'u4')


class FakeZalo:
    """Everything the fake MCP and the fake answer engine record or are told to do."""

    def __init__(self):
        self.sent = []  # zalo_send_message payloads
        self.inbox = []  # messages the next zalo_get_messages call hands out
        self.turns = []  # (customer text, meta) for every answer turn started
        self.running = 0  # turns the bot is working on
        self.asked = []  # what the engine was asked, for every turn that reached it
        self.gates = []  # one Event per turn to hold, in order
        self.held, self.asked_before = None, 0  # the last such Event, and the turns asked before it
        self.crash_when = []  # a turn whose text contains this raises
        self.message_seq = 0

    def reset(self):
        self.sent.clear()
        self.turns.clear()
        self.asked.clear()
        self.gates.clear()
        zc._BO_DO.clear()

    def hold_next_turn(self):
        gate = asyncio.Event()
        self.gates.append(gate)
        self.held, self.asked_before = gate, len(self.asked)
        return gate

    def message(self, thread, text, seconds_ago, kind='text'):
        self.message_seq += 1
        return {
            'threadId': thread,
            'from': thread,
            'type': kind,
            'text': text,
            'id': f'm{self.message_seq}',
            'ts': int((time.time() - seconds_ago) * 1000),
            'threadType': 0,
        }


fake = FakeZalo()


async def fake_mcp(conn, tool, args):
    if tool == 'zalo_send_message':
        fake.sent.append(dict(args))
        return {'success': True}
    if tool == 'zalo_list_threads':
        threads = [{'threadId': t, 'name': 'Khách ' + t, 'type': 'user'} for t in KNOWN_THREADS]
        return {'threads': threads}
    if tool == 'zalo_get_messages':
        batch = list(fake.inbox)
        fake.inbox.clear()
        return {'messages': batch, 'nextCursor': 'c' + str(time.time())}
    return {}


zc._ket_noi = lambda: [dict(ACCOUNT)]
zc._goi = fake_mcp
zc.start = lambda: True


async def slow_engine(text, meta, progress, *, channel='', bot=None, **_):
    """The AI: takes as long as the test holds it."""
    fake.asked.append(bot['_request']['question'])
    if fake.gates:
        await fake.gates.pop(0).wait()
    return {'text': 'Dạ em trả lời: ' + text[-30:], 'files': []}


BRAIN_DIR = tempfile.mkdtemp(prefix='naota-zpcu-brain-')
chatbot_runtime.wire(
    answer=slow_engine,
    brain_root=lambda _brain: BRAIN_DIR,
    read_agent=lambda _brain, _slug: ({'name': 'Hoa'}, 'Trả lời ngắn.'),
)
BOT_ID, _error = chatbot_store.create_bot(
    {'name': 'Hoa', 'agent_slug': 'hoa', 'brain': 'b', 'muc_quyen': 'suggest', 'audience': 'all',
     'xac_nhan_rui_ro': True}
)  # fmt: skip
real_answer = chatbot_runtime._make_answer_fn(BOT_ID)


async def bot_answer(text, meta, progress=None):
    """What the connector calls for a turn: the real bot, plus the crash a test asks for."""
    fake.turns.append((text, dict(meta)))
    if fake.crash_when and fake.crash_when[0] in text:
        fake.crash_when.pop()
        raise RuntimeError('engine gãy')
    fake.running += 1
    try:
        return await real_answer(text, {**meta, '_kenh': 'zalo_personal'}, progress)
    finally:
        fake.running -= 1


async def settled():
    """Until no turn runs, but for one the test holds; the queue then gets a moment to hand on."""
    quiet, deadline = 0, time.time() + 20
    while quiet < 5 and time.time() < deadline:
        held = fake.held is not None and not fake.held.is_set() and len(fake.asked) > fake.asked_before
        quiet = quiet + 1 if held or not fake.running else 0
        await asyncio.sleep(0.05)


async def receive(*messages):
    fake.inbox.extend(messages)
    await zc.doc_mot_lan(dict(ACCOUNT))
    await settled()


async def flush_queue(seconds_ahead=30):
    released = zc.xa_hang_cho('zalo-1', time.time() + seconds_ahead)
    await settled()
    return released


async def release(gate):
    gate.set()
    await settled()


async def turn_after_more_text(**fields):
    """One turn in a chat where the customer has written since it was handed out."""
    zc._SEQ[('zalo-1', 'u5')] = 3
    meta = {'account_id': 'zalo-1', 'chat_id': 'u5', 'chat_type': 'private', 'user_name': 'Lan', **fields}
    return await bot_answer('Còn lớp không ạ', meta)


async def second_message_mid_draft():
    """The reported case: message two arrives while turn one is still drafting."""
    fake.reset()
    gate = fake.hold_next_turn()
    await receive(fake.message('u1', 'Con sinh ngày 15/05/2012', 20))
    await flush_queue()
    check(
        'turn one is drafting, nothing sent yet',
        len(fake.turns) == 1 and not fake.sent,
        (fake.turns, fake.sent),
    )
    check('turn one carries seq_cuoi = 1', fake.turns[0][1].get('seq_cuoi') == 1, fake.turns[0][1])
    await receive(fake.message('u1', 'Hiền 0900000000', 2))
    released = await flush_queue()
    check(
        'message two waited its 5 s: turn two is handed out and queues for the chat lock',
        released == 1 and len(fake.turns) == 1,
        (released, fake.turns),
    )
    await release(gate)
    check(
        'turn one finished after more text arrived: the stale reply is NOT sent',
        len(fake.sent) == 1,
        fake.sent,
    )
    check(
        'turn two runs afterwards and exactly ONE reply goes out',
        len(fake.turns) == 2 and len(fake.sent) == 1,
        (fake.turns, fake.sent),
    )
    second_text, second_meta = fake.turns[1]
    lead_note = second_meta.get('ghi_chu_dau') or ''
    check(
        "turn two gets a note: the earlier reply was unsent, plus turn one's customer text",
        'CHƯA được gửi' in lead_note and 'Con sinh ngày 15/05/2012' in lead_note,
        lead_note,
    )
    check(
        "turn two's customer text is untouched by the note (clean Inbox)",
        second_text == 'Hiền 0900000000',
        second_text,
    )
    check(
        'the AI reads the note and both messages in turn two',
        'CHƯA được gửi' in fake.asked[-1]
        and 'Con sinh ngày 15/05/2012' in fake.asked[-1]
        and 'Hiền 0900000000' in fake.asked[-1],
        fake.asked[-1:],
    )
    in_inbox = conversations.tin_gan_day('zalo_personal', 'zalo-1', 'u1')
    check(
        'the inbox shows what was really sent: two customer messages, one reply, no note',
        [row['sender_type'] for row in in_inbox] == ['customer', 'customer', 'ai']
        and not any('CHƯA được gửi' in row['text'] for row in in_inbox),
        [(row['sender_type'], row['text']) for row in in_inbox],
    )
    check(
        'the drop count is tracked so there can be a ceiling',
        second_meta.get('bo_do_n') == 1,
        second_meta,
    )
    check('the carried text is cleared once used', ('zalo-1', 'u1') not in zc._BO_DO)


async def quiet_customer_sends_normally():
    fake.reset()
    await receive(fake.message('u2', 'Cho em hỏi lịch học', 20))
    await flush_queue()
    check(
        'nobody typed more: a normal reply, no note',
        len(fake.sent) == 1 and not fake.turns[0][1].get('ghi_chu_dau'),
        (fake.sent, fake.turns),
    )


async def sticker_does_not_make_reply_stale():
    fake.reset()
    gate = fake.hold_next_turn()
    await receive(fake.message('u3', 'Thầy ơi cho em hỏi học phí', 20))
    await flush_queue()
    seq_before = zc._SEQ.get(('zalo-1', 'u3'), 0)
    await receive(fake.message('u3', '[Zalo cá nhân: khách gửi sticker]', 2, kind='sticker'))
    check('a sticker does not bump the counter', zc._SEQ.get(('zalo-1', 'u3'), 0) == seq_before)
    await release(gate)
    check('a sticker mid-draft still lets the reply go out', len(fake.sent) == 1, fake.sent)


async def drop_ceiling():
    """After MAX_BO_DO drops in a row the next draft is sent even if the customer keeps typing."""
    below = await turn_after_more_text(seq_cuoi=0, bo_do_n=zc.MAX_BO_DO - 1)
    check(
        'below the ceiling a draft may be dropped',
        below.get('khach_nhan_them') is True and not below['text'],
        below,
    )
    at_ceiling = await turn_after_more_text(seq_cuoi=0, bo_do_n=zc.MAX_BO_DO)
    check('at the ceiling it is sent', at_ceiling['text'].startswith('Dạ em trả lời'), at_ceiling)
    unmarked = await turn_after_more_text()
    check(
        'a turn without seq_cuoi (groups, Telegram, wait off) is never dropped',
        unmarked['text'].startswith('Dạ em trả lời'),
        unmarked,
    )


async def carried_text_lifetime():
    """Carried text expires when it goes cold, and comes back if the next turn crashes."""
    zc._BO_DO.clear()
    zc.bo_do_gui('zalo-1', 'u4', ['a', 'b'], 2)
    carried = zc.lay_bo_do('zalo-1', 'u4')
    check(
        'carried text comes back in order with its count, then is cleared',
        carried.get('texts') == ['a', 'b']
        and carried.get('n') == 2
        and zc.lay_bo_do('zalo-1', 'u4') == {},
        carried,
    )
    zc.bo_do_gui('zalo-1', 'u4', ['cũ'], 1)
    check(
        'text held too long is discarded, not mixed into a chat that went cold',
        zc.lay_bo_do('zalo-1', 'u4', now=time.time() + zc.BO_DO_TUOI + 5) == {},
    )

    fake.reset()
    gate = fake.hold_next_turn()
    await receive(fake.message('u4', 'Cho em hỏi một chút', 20))
    await flush_queue()
    await receive(fake.message('u4', 'về lớp 9 ạ', 2))
    await flush_queue()
    fake.crash_when.append('về lớp 9')  # turn two, waiting on the lock, will crash
    await release(gate)
    check(
        "if the next turn crashes the dropped turn's customer text is put back, not lost",
        ('zalo-1', 'u4') in zc._BO_DO
        and 'Cho em hỏi một chút' in zc._BO_DO[('zalo-1', 'u4')]['texts'],
        zc._BO_DO,
    )


async def main():
    transport = zp.Transport(
        'zalo-1', [], bot_answer, cfg_fn=lambda: chatbot_store.get_bot(BOT_ID)
    )
    transport.start()
    await second_message_mid_draft()
    await quiet_customer_sends_normally()
    await sticker_does_not_make_reply_stale()
    await drop_ceiling()
    await carried_text_lifetime()
    transport.stop()


asyncio.run(main())
print()
print('TẤT CẢ XANH' if not failures else 'ĐỎ: ' + ', '.join(failures))
sys.exit(1 if failures else 0)
