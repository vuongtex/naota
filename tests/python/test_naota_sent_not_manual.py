"""Messages NAOTA sends on its own must never be counted as the owner replying by hand.

    python tests/run.py naota_sent_not_manual      (offline: the channel and MCP are stubs)

Why this file exists: a personal Zalo account that no person touches showed, on the Stats tab of the
Chatbot page, 82 "manual replies" next to 52 A.I. ones over a week. Every one of the 82 came from
NAOTA (scheduled Zalo scans, admin chat turns, reports to staff and suppliers).

What is pinned here, part by part:
  A. `conversations.insights`: a `human` row carrying `tu_naota` AND a machine `via` ("tool" is what
     inbox_reply writes) is A.I., also per account, but it is not credited to the chat's bot. The
     inbox Send button (`tu_naota` with no `via`), a row typed on the phone, and unknown marks stay
     manual. Broken metadata in the store does not crash the query.
  B. Real paths: inbox_reply is A.I., a reply the owner types in the inbox is manual.
  C. Zalo tools behind `mcp_hub._guard`: the send is written to the ledger BEFORE the call (the echo
     can arrive first), so the echo is NAOTA's, counted A.I., and the bot keeps answering. A refused
     send is dropped from the ledger; Zalo's message id is also a match.
  D. Pack tools behind `plugins_host._make_call` (zalo_send_image): matched on any account, one image
     entry per image. The history catch-up reads the same ledger.
  E. `zalo_sent_ledger` limits: time window, per-chat cap, chat cap, non-message tools ignored.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import importlib.util
import itertools
import json
import os
import sys
import tempfile
import time

STATE_DIR = tempfile.mkdtemp(prefix='naota-own-sends-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

# These read NAOTA_STATE_DIR when imported, so they come after it is set.
import channels, conversations, mcp_client, mcp_hub, plugins_host  # noqa: E401,E402
import zalo_personal_channel as zc  # noqa: E402
import zalo_sent_ledger as ledger  # noqa: E402
from routes.conversations import owner_reply  # noqa: E402

failed = []


def expect(label, ok, detail=''):
    if ok:
        print('ok   ' + label)
        return
    note = f'  [{str(detail)[:400]}]' if detail else ''
    print('FAIL ' + label + note)
    failed.append(label)


if STATE_DIR not in str(conversations.DB_PATH):
    print(f'FAIL conversations store escaped the temp dir ({conversations.DB_PATH}), stopping.')
    sys.exit(1)

START = time.time()
_seq = itertools.count(1)
ZALO_ACCOUNT = 'zalo_personal:zalo-1'


def log_row(chat, who, meta=None, *, account='acc1', bot='', channel='telegram', when=None):
    """Store one message straight into the inbox and return the store's answer."""
    n = next(_seq)
    event = dict(
        channel=channel,
        account_id=account,
        external_chat_id=chat,
        chat_type='private',
        bot_id=bot,
        sender_type=who,
        sender_id=f'k{chat}',
        sender_name='Lan',
        text=f'row {n}',
        external_message_id=f'm{n}',
        created_at=START - 3600 + n if when is None else when,
        metadata=meta or {},
    )
    res = conversations.ghi_su_kien(event)
    assert res.get('ok'), res
    return res


def window_stats(account=''):
    return conversations.insights(START - 7200, time.time() + 60, account)


def corrupt_metadata(message_id, raw):
    with conversations._lock:
        con = conversations._conn()
        con.execute('UPDATE messages SET metadata_json=? WHERE id=?', (raw, message_id))
        con.commit()


# ---------------------------------------------------------------- A. how Stats counts a row
def part_a_stats_rule():
    tool_mark = {'tu_naota': True, 'via': 'tool'}
    sequence = [
        ('customer', None),
        ('human', tool_mark),  # inbox_reply called by an engine
        ('customer', None),
        ('human', {'tu_naota': True}),  # Send button in the inbox
        ('customer', None),
        ('human', None),  # typed on the phone
        ('customer', None),
        ('ai', None),  # the bot answering
        ('human', {'tu_naota': False, 'via': 'tool'}),  # not flagged as NAOTA: a person
        ('human', {'via': 'phone', 'tu_naota': True}),  # unknown via: not a machine path
    ]
    for who, meta in sequence:
        log_row('a', who, meta, bot='bot-1')

    s = window_stats()
    trio = (s['ai'], s['human'], s['customer'])
    expect(
        'only tu_naota with a machine via is A.I.; Send button, hand typing, odd marks are manual',
        trio == (2, 4, 4),
        trio,
    )
    expect(
        'the per-account split agrees',
        s['by_account'].get('telegram:acc1') == {'customer': 4, 'ai': 2, 'human': 4},
        s['by_account'],
    )
    expect('the bot is credited with its own answer only', s['by_bot'] == {'bot-1': 1}, s['by_bot'])
    waits = (s['waits_ai'], s['waits_human'])
    expect('a first answer sent by a NAOTA tool is an A.I. first answer', waits == (2, 2), waits)

    # Broken JSON and a JSON list in metadata_json: still counted (as manual), never an exception.
    corrupt_metadata(log_row('b', 'human', tool_mark)['message_id'], '{"via": "tool", broken')
    corrupt_metadata(log_row('b', 'human', tool_mark)['message_id'], '["via"]')
    label = 'unreadable stored metadata counts as manual and the query survives'
    try:
        s = window_stats()
    except Exception as exc:  # noqa: BLE001
        expect(label, False, repr(exc))
    else:
        expect(label, (s['ai'], s['human']) == (2, 6), (s['ai'], s['human']))

    expect(
        'machine via values known to Stats',
        conversations.NAOTA_SENT_VIA == ('tool', 'agent_card'),
        conversations.NAOTA_SENT_VIA,
    )
    expect(
        'the Zalo ledger stamps echoes with the same mark inbox_reply uses',
        ledger.MARK == tool_mark,
        ledger.MARK,
    )


# ---------------------------------------------------------------- B. inbox_reply vs the owner
class ToolShelf(dict):
    """Stand-in for the plugin context: keeps whatever the plugin registers, by name."""

    def register_tool(self, name, handler, *_args, **_kw):
        self[name] = handler


def load_plugin(rel_path, as_name):
    spec = importlib.util.spec_from_file_location(as_name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def part_b_inbox_paths():
    outbox = []

    async def channel_send(kenh, tk, chat_id, text, chat_type='private', **extra):
        outbox.append((kenh, chat_id, text))
        return True, ''

    channels.gui = channel_send
    shelf = ToolShelf()
    load_plugin('system/plugins/inbox-reply/plugin.py', 'inbox_reply_plugin').register(shelf)

    conv_id = conversations.ghi_su_kien(
        dict(
            channel='messenger',
            account_id='page-9',
            account_name='Shop',
            external_chat_id='u77',
            chat_type='private',
            sender_type='customer',
            sender_id='u77',
            sender_name='Hoa',
            text='Áo size M còn không shop',
        )
    )['conversation_id']

    raw = asyncio.run(
        shelf['inbox_reply']({'conversation_id': conv_id, 'text': 'Dạ size M còn 2 cái ạ'}, None)
    )
    got = json.loads(raw)
    expect('inbox_reply went out through the channel', got.get('ok') is True and len(outbox) == 1, got)
    typed = asyncio.run(owner_reply(conv_id, 'Chị cứ đặt, em giữ hàng cho'))
    expect(
        "the owner's inbox reply went out too", typed.get('ok') is True and len(outbox) == 2, typed
    )
    s = window_stats('messenger:page-9')
    expect(
        'inbox_reply is A.I., the owner typing in the inbox is manual',
        (s['ai'], s['human']) == (1, 1),
        (s['ai'], s['human'], s['by_account']),
    )


# ---------------------------------------------------------------- C. Zalo sends through the hub
ZALO = {'id': 'zalo-1', 'label': 'Tiệm Hoa', 'connector_id': 'zalo', 'perm': 'full'}
CONTACTS = {
    'u1': {'name': 'Anh Nam', 'type': 'dm'},
    'u2': {'name': 'Chị Mai', 'type': 'dm'},
    'u3': {'name': 'Chú Ba', 'type': 'dm'},
}
_zid = itertools.count(1)


def self_msg(thread, text='', kind='text', mid=None, **extra):
    """A message the account itself sent, shaped like a naota-zalo event."""
    msg = dict(
        threadId=thread,
        threadType='dm',
        senderId='me',
        senderName='Tiệm Hoa',
        isSelf=True,
        type=kind,
        text=text,
        id=mid or f'z{next(_zid)}',
        timestamp=int(time.time() * 1000),
    )
    msg.update(extra)
    return msg


def feed(*msgs):
    """Hand events to the live read loop, as if Zalo pushed them."""
    return zc._ghi_lo(dict(ZALO), list(msgs), CONTACTS)


def thread_rows(thread):
    sql = (
        'SELECT m.sender_type, m.text, m.metadata_json FROM messages m'
        ' JOIN conversations c ON c.id = m.conversation_id'
        ' WHERE c.channel_account_id = ? AND c.external_chat_id = ? ORDER BY m.id'
    )
    with conversations._lock:
        found = conversations._conn().execute(sql, (ZALO_ACCOUNT, thread)).fetchall()
    return [(who, text, json.loads(meta or '{}')) for who, text, meta in found]


def last_via(thread):
    return thread_rows(thread)[-1][2].get('via')


def bot_stepped_aside(thread):
    return zc.chu_vua_nhan_tay('zalo-1', thread)


class FakeZaloMcp:
    """Replaces mcp_client.call_route. Can push an echo into the feed before it returns."""

    def __init__(self):
        self.calls = []
        self.reply = '{"success": true, "messageId": "z-sent-1"}'
        self.early_echo = None

    async def __call__(self, route, fn, args):
        self.calls.append((fn, dict(args or {})))
        if self.early_echo is not None:
            pending, self.early_echo = self.early_echo, None
            feed(pending)
        return self.reply


MCP = FakeZaloMcp()
SEND = None


def hub_tool(name):
    return mcp_hub._guard(
        {'conn': dict(ZALO), 'tool': name, 'spec': {'key': 'zalo-1'}}, name, 'full'
    )


def zalo_say(thread, text):
    return asyncio.run(SEND({'threadId': thread, 'threadType': 0, 'text': text}))


def part_c_hub_sends():
    global SEND
    mcp_client.call_route = MCP
    SEND = hub_tool('zalo_send_message')

    scan = 'Tổng kết quét Zalo sáng nay: 4 khách hỏi giá, 2 đơn cần gọi lại'
    MCP.early_echo = self_msg('u1', scan)
    answer = zalo_say('u1', scan)
    expect(
        'the guarded send reached the Zalo tool',
        len(MCP.calls) == 1 and 'success' in str(answer),
        (MCP.calls, answer),
    )
    rows = thread_rows('u1')
    first_ok = (
        len(rows) == 1
        and rows[0][0] == 'human'
        and rows[0][2].get('tu_naota') is True
        and rows[0][2].get('via') == 'tool'
    )
    expect("an echo arriving before the call returns is stored as NAOTA's", first_ok, rows)
    expect(
        'and the bot stays on for that chat',
        not bot_stepped_aside('u1') and ('zalo-1', 'u1') not in zc._TAY,
        zc._TAY,
    )

    # Late echo whose text Zalo rewrote: the message id handed back by the send still links them.
    MCP.reply = '{"success": true, "messageId": "z-sent-2"}'
    zalo_say('u1', 'Nhắc anh Nam: chiều nay shipper ghé')
    feed(self_msg('u1', '(tin đã được chỉnh sửa)', mid='z-sent-2'))
    expect(
        'a late echo is matched through the message id',
        last_via('u1') == 'tool' and ('zalo-1', 'u1') not in zc._TAY,
        thread_rows('u1'),
    )

    # Refused sends leave nothing behind, so the owner typing the same words is a person again.
    MCP.reply = 'ERROR: Zalo refused the message'
    zalo_say('u2', 'Em gửi chị mẫu mới về hôm qua')
    feed(self_msg('u2', 'Em gửi chị mẫu mới về hôm qua'))
    rows = thread_rows('u2')
    expect(
        'after an ERROR reply the same words typed by hand are manual, bot steps aside',
        rows and 'via' not in rows[-1][2] and bot_stepped_aside('u2'),
        (rows, zc._TAY),
    )
    MCP.reply = '{"success": false, "error": "blocked"}'
    zalo_say('u2', 'Chị kiểm lại địa chỉ giúp em')
    feed(self_msg('u2', 'Chị kiểm lại địa chỉ giúp em'))
    expect(
        'a reply with success false is treated as refused',
        'via' not in thread_rows('u2')[-1][2],
        thread_rows('u2'),
    )

    feed(self_msg('u3', 'Chú ơi chiều con ghé lấy hàng'))
    expect(
        'a self message the ledger never saw is the owner: manual, bot steps aside',
        'via' not in thread_rows('u3')[-1][2] and bot_stepped_aside('u3'),
        thread_rows('u3'),
    )

    MCP.reply = '{"success": true}'
    asyncio.run(hub_tool('zalo_send_typing')({'threadId': 'u3'}))
    expect(
        'the typing indicator is never written to the ledger',
        not ledger._sent.get('u3'),
        ledger._sent.get('u3'),
    )

    s = window_stats(ZALO_ACCOUNT)
    expect(
        'Zalo account Stats: two A.I. sends, three manual messages',
        (s['ai'], s['human']) == (2, 3),
        (s['ai'], s['human']),
    )


# ---------------------------------------------------------------- D. pack tool and history catch-up
def part_d_pack_and_catch_up():
    seen = []

    async def image_handler(args, ctx):
        seen.append(dict(args))
        return {'ok': True, 'sent': len(args.get('paths') or [])}

    tool = plugins_host._make_call(
        {'name': 'zalo_send_image', 'handler': image_handler, 'min_mode': 'full'}, None, 'full'
    )
    reply = asyncio.run(
        tool({'threadId': 'u4', 'threadType': 0, 'paths': ['p1.jpg', 'p2.jpg'], 'caption': ''})
    )
    expect('the pack tool handler ran once', len(seen) == 1 and '"ok": true' in reply, reply)

    CONTACTS['u4'] = {'name': 'Kho hàng', 'type': 'dm'}
    feed(
        *(
            self_msg('u4', kind='photo', attachment={'type': 'photo', 'url': f'https://zalo.test/{n}.jpg'})
            for n in ('p1', 'p2', 'p3')
        )
    )
    vias = [meta.get('via') for _, _, meta in thread_rows('u4')]
    expect(
        'two photos belong to NAOTA, the extra third one to the owner',
        vias == ['tool', 'tool', None] and bot_stepped_aside('u4'),
        thread_rows('u4'),
    )

    CONTACTS['u5'] = {'name': 'NCC Phúc', 'type': 'dm'}
    log_row('u5', 'customer', channel='zalo_personal', account='zalo-1', when=time.time() - 600)
    zc._TT.setdefault('zalo-1', {})['first_read'] = time.time() - 3600
    zc._TT['zalo-1']['ten'] = CONTACTS
    MCP.reply = '{"success": true, "messageId": "z-sent-9"}'
    order = 'Anh Phúc ơi em lấy thêm 40 thùng tuần sau'
    zalo_say('u5', order)

    def ago(sec):
        return int((time.time() - sec) * 1000)

    stored = zc.catch_up(
        dict(ZALO),
        [
            self_msg('u5', order, mid='h-1', timestamp=ago(120)),
            self_msg('u5', 'Anh xuất hoá đơn đỏ giúp em', mid='h-2', timestamp=ago(100)),
        ],
    )
    later = [meta.get('via') for _, _, meta in thread_rows('u5')[1:]]
    expect(
        "history catch-up: NAOTA's send is A.I., the owner's line is manual",
        stored == 2 and later == ['tool', None] and bot_stepped_aside('u5'),
        (stored, thread_rows('u5')),
    )


# ---------------------------------------------------------------- E. the ledger's own rules
def echo(chat, text=None, **more):
    ev = {'external_chat_id': chat}
    if text is not None:
        ev['text'] = text
    ev.update(more)
    return ev


def note(thread, text, tool='zalo_send_message', account='zalo-1', **more):
    return ledger.note(account, tool, {'threadId': thread, 'text': text, **more})


def part_e_ledger():
    ledger.clear()
    expect(
        'a read tool is not noted',
        ledger.note('zalo-1', 'zalo_get_messages', {'threadId': 'x'}) is None,
    )
    expect(
        'a send without a chat is not noted',
        ledger.note('zalo-1', 'zalo_send_message', {'text': 'hi'}) is None,
    )

    entry = note('t1', 'Chốt đơn trước **17h** nha cả nhà')
    expect(
        'Markdown stars are stripped before comparing',
        ledger.take('zalo-1', echo('t1', 'Chốt đơn trước 17h nha cả nhà')),
        entry,
    )

    note('t1', 'Chúc cả nhà ngủ ngon')
    expect(
        'an echo on another account does not consume the entry',
        not ledger.take('zalo-2', echo('t1', 'Chúc cả nhà ngủ ngon')),
    )
    past_ttl = time.time() + ledger.ECHO_TTL + 1
    expect(
        'past ECHO_TTL the entry no longer matches',
        not ledger.take('zalo-1', echo('t1', 'Chúc cả nhà ngủ ngon'), now=past_ttl),
    )

    note('t2', 'tối nay kiểm kho lúc 8 giờ', tool='zalo_send_mention', account='')
    expect(
        'a leading @tag still matches, and an empty account matches any',
        ledger.take('zalo-7', echo('t2', '@Chủ tiệm tối nay kiểm kho lúc 8 giờ')),
    )

    note('t3', 'Mời xem', tool='zalo_send_link', url='https://tiem.test/tet/')
    card = echo(
        't3',
        'Bộ sưu tập Tết\nhttps://tiem.test/tet',
        metadata={'link_card': {'url': 'https://tiem.test/tet'}},
    )
    expect('a link card is matched on its URL', ledger.take('zalo-1', card))

    note('t6', 'Link đây', tool='zalo_send_link', url='https://tiem.test/b')
    photo = echo('t6', '[ảnh]', message_type='image')
    past_blind = time.time() + ledger.LINK_BLIND + 1
    expect(
        'a photo well after LINK_BLIND is not mistaken for the card',
        not ledger.take('zalo-1', photo, now=past_blind),
    )
    expect('a non-text echo straight after the card is the card', ledger.take('zalo-1', photo))

    note('t7', 'Em gửi số tài khoản ạ')
    expect(
        'a text entry never absorbs a photo',
        not ledger.take('zalo-1', echo('t7', message_type='image')),
    )

    over = ledger.PER_CHAT + 5
    for k in range(over):
        note('t4', f'dòng {k}')
    kept = ledger._sent['t4']
    expect(
        'one chat holds PER_CHAT entries, the latest ones',
        len(kept) == ledger.PER_CHAT and kept[-1]['text'] == f'dòng {over - 1}',
        len(kept),
    )

    for k in range(ledger.MAX_CHATS + 50):
        note(f'c{k}', 'x')
    expect(
        'the ledger never tracks more than MAX_CHATS chats',
        len(ledger._sent) <= ledger.MAX_CHATS,
        len(ledger._sent),
    )
    expect(
        'None or an empty event returns False instead of raising',
        ledger.take('zalo-1', None) is False and ledger.take('zalo-1', {}) is False,
    )

    async def dies(_args):
        raise RuntimeError('socket closed')

    try:
        asyncio.run(
            ledger.sending(
                'zalo-1', 'zalo_send_message', {'threadId': 't5', 'text': 'đứt giữa chừng'}, dies
            )
        )
    except RuntimeError:
        expect(
            'a send that raises re-raises and leaves no ledger entry',
            not ledger._sent.get('t5'),
            ledger._sent.get('t5'),
        )
    else:
        expect('a send that raises re-raises', False)


part_a_stats_rule()
part_b_inbox_paths()
part_c_hub_sends()
part_d_pack_and_catch_up()
part_e_ledger()

print()
if failed:
    raise SystemExit(f'FAIL {len(failed)}: ' + '; '.join(failed[:5]))
print('ALL PASS')
