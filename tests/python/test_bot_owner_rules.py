"""What the owner teaches an assistant in chat reaches its bot, the clock reaches bots at every level, and Zalo contact cards
become text the bot can read.

    python tests/run.py bot_owner_rules      (no network)
"""

from _paths import SERVER, main_family_source  # noqa: E402,F401
import asyncio
import json
import os
import re
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-bot-rules-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import zalo_personal_channel as zp  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(
        ('ok   ' if cond else 'FAIL ')
        + name
        + (('  [' + str(extra)[:300] + ']') if extra and not cond else '')
    )
    if not cond:
        fails.append(name)


# ---- Owner rules in the bot prompt
MEMORY = """# Agent notes

## Bài học (tự học)
- SECRET-LESSON khách A nợ tiền

## Luật chủ dặn
- Nhóm Zoom thì gửi link đăng ký
- Tin nhắn Zalo không dùng markdown

## Lịch sử (tự học)
- SECRET-HISTORY phiên riêng với chủ
"""
seen = []


def memory_reader(brain, slug):
    seen.append((brain, slug))
    return MEMORY


def wire(reader):
    chatbot_runtime.wire(
        answer=None,
        brain_root=lambda b: tempfile.gettempdir(),
        read_agent=lambda b, s: ({'name': 'CSKH'}, 'Nội dung file Agent.'),
        read_agent_memory=reader,
    )


BOT = {'name': 'Bot', 'agent': {'brain': 'CSKH Zalo', 'slug': 'cskh'}, 'muc_quyen': 'read_docs'}
RULES_TITLE = '=== RULES TAUGHT BY THE OWNER ==='
wire(memory_reader)
p = chatbot_runtime.build_bot_prompt(BOT)
check("reads the memory of the bot's own agent and brain", seen == [('CSKH Zalo', 'cskh')], seen)
check(
    "the owner's rules are in the prompt",
    RULES_TITLE in p
    and '- Nhóm Zoom thì gửi link đăng ký' in p
    and '- Tin nhắn Zalo không dùng markdown' in p,
    p,
)
check(
    'rules come after the Agent file, so they win',
    p.find('Nội dung file Agent.') < p.find('Nhóm Zoom'),
    p,
)
check('lessons and history stay private', 'SECRET' not in p, p)

for label, reader in (
    ('empty memory', lambda b, s: ''),
    ('no rules section', lambda b, s: '## Bài học (tự học)\n- x\n'),
    ('memory read fails', lambda b, s: 1 / 0),
    ('reader not wired', None),
):
    wire(reader)
    p = chatbot_runtime.build_bot_prompt(BOT)
    check(
        f'{label}: prompt still builds, without a rules block',
        'Nội dung file Agent.' in p and RULES_TITLE not in p,
        p,
    )

# ---- Every bot turn knows what time it is
# The clock rides in front of this turn's question, not in the prompt and not in what is remembered.
asked = []


async def engine(text, meta, progress, *, channel='', bot=None, **kwargs):
    asked.append((text, bot['_request']))
    return {'text': 'Dạ', 'files': []}


def clock_line(text):
    return re.search(r'\[[^\]\n]*\b\d{2}:\d{2}\b[^\]\n]*\b\d{2}/\d{2}/\d{4}\b[^\]\n]*\]', text)


chatbot_runtime.wire(
    answer=engine,
    brain_root=lambda b: tempfile.gettempdir(),
    read_agent=lambda b, s: ({'name': 'CSKH'}, 'Nội dung file Agent.'),
)
for level in ('suggest', 'read_docs', 'auto', 'full'):
    bot_id, why = chatbot_store.create_bot(
        {'name': level, 'agent_slug': 'cskh', 'brain': 'b', 'muc_quyen': level, 'xac_nhan_rui_ro': True}
    )
    meta = {'chat_id': 'clock', 'chat_type': 'private', '_kenh': 'telegram'}
    asked.clear()
    asyncio.run(chatbot_runtime._make_answer_fn(bot_id)('Mấy giờ mở cửa?', meta))
    kept, request = asked[0] if asked else ('', {'question': '', 'system': '', 'level': why})
    check(f'a bot at {level} gets the clock', request['level'] == level and clock_line(request['question']), request)
    check(
        f'...at {level} only in the question, so the stored history stays clean',
        kept and not clock_line(kept) and not clock_line(request['system']),
        (kept, request['system']),
    )

src = main_family_source()
check('rules are wired from the agent memory', 'read_agent_memory=_agent_memory,' in src)

# ---- Zalo contact cards
CONN = {'id': 'c1', 'label': 'Zalo'}
TEN = {'t1': {'name': 'Khách', 'type': 0}}


def ev(**kw):
    return zp.chuan_hoa_tin(
        CONN, dict({'threadId': 't1', 'from': 'u1', 'id': 'm1', 'ts': 1793800000000}, **kw), TEN
    )


card = json.dumps(
    {
        'title': 'Nguyễn Văn A',
        'description': json.dumps({'phone': '0901 234 567', 'gUid': 'x'}),
        'action': 'recommened.user',
        'href': 'https://zalo.me/x',
    }
)
e = ev(type='chat.recommended', text=card)
check('a card in `text` becomes a text message', e['message_type'] == 'text', e['message_type'])
check(
    'the name and the phone are readable',
    'Nguyễn Văn A' in e['text'] and '0901234567' in e['text'],
    e['text'],
)
check('the raw JSON is gone', '{' not in e['text'], e['text'])

e = ev(type='chat.recommended', content={'title': 'B', 'phone': '+84901234567'})
check(
    'a card as an object in `content`',
    '+84901234567' in e['text'] and e['message_type'] == 'text',
    e,
)
e = ev(
    type='chat.recommended',
    text=json.dumps({'title': 'C', 'params': json.dumps({'phone': '0912345678'})}),
)
check('phone nested in `params`', '0912345678' in e['text'], e['text'])
e = ev(
    type='chat.recommended',
    text=json.dumps({'title': 'D', 'action': 'recommened.user', 'description': ''}),
)
check(
    'a card with a hidden number still shows the name',
    e['message_type'] == 'text' and 'D' in e['text'],
    e,
)

e = ev(
    type='chat.recommended',
    text=json.dumps({'title': 'Bài viết', 'action': 'recommened.link', 'href': 'https://a.vn'}),
)
# A shared link is read as a link card (title + link), never as a contact card.
check(
    'a shared link is not a contact card',
    e['message_type'] == 'text' and '[Danh thiếp]' not in e['text'] and 'https://a.vn' in e['text'],
    e,
)
e = ev(type='chat.recommended', text='https://hoc.example/courses/1')
check(
    'a plain link reaches the bot as its link',
    e['message_type'] == 'text' and e['text'] == 'https://hoc.example/courses/1',
    e,
)
e = ev(type='text', text=json.dumps({'phone': '0901234567'}))
check('a text message that only looks like a card is untouched', '"phone"' in e['text'], e['text'])

e1 = ev(type='chat.recommended', text=card)
e2 = ev(type='text', text='Anh gọi số này giúp em', id='m2')
g = zp.gop_tin([e1, e2])
check(
    'the merged turn keeps the card',
    '0901234567' in g['text'] and 'Anh gọi' in g['text'],
    g.get('text'),
)

print()
if fails:
    print(f'{len(fails)} FAIL')
    sys.exit(1)
print('ALL OK')
