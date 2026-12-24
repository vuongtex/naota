"""A customer in a private chat always gets an answer unless the owner ticked "keep quiet".

    python tests/run.py bot_always_answers      (offline, the engine is faked)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-always-answers-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import bot_always_answers as always, chatbot_runtime, chatbot_store, config  # noqa: E402

fails = []


def check(name, cond, more=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{str(more)[:300]}]'))
    if not cond:
        fails.append(name)


bell, said = [], {'text': ''}
BRAIN = Path(tempfile.mkdtemp(prefix='brain-always-'))


async def engine(text, meta, progress, *, channel='', bot=None, **kw):
    return {'text': said['text'], 'files': []}


chatbot_runtime.wire(
    answer=engine,
    brain_root=lambda b: str(BRAIN),
    read_agent=lambda brain, slug: ({'name': 'Lan', 'role': 'Bán hàng'}, 'Trả lời ngắn.'),
    session_probe=lambda key: ('s', 0),
    session_undo=lambda key, keep: None,
    notify=bell.append,
)


def new_bot(**fields):
    spec = {'name': 'Lan', 'agent_slug': 'lan', 'brain': 'b', 'muc_quyen': 'suggest', 'groups': []}
    bot_id, problem = chatbot_store.create_bot({**spec, **fields})
    assert bot_id, problem
    return bot_id


def ask(bot_id, reply, chat, channel='messenger', text='Tối nay quán có gì không?', kind='private'):
    said['text'] = reply
    meta = {
        'chat_id': chat,
        'chat_type': kind,
        'user_id': chat,
        'user_name': 'Chị Hoa',
        'message_id': '',
        'platform': channel,
        '_kenh': channel,
    }
    before = len(bell)
    out = asyncio.run(chatbot_runtime._make_answer_fn(bot_id)(text, meta)) or {}
    return out.get('text', ''), len(bell) - before


bot = new_bot()
ANSWER = 'Dạ tối nay quán có ca nhạc 19h30 ạ'

# The two shapes seen in the field.
text, rang = ask(bot, f'{ANSWER}\n[TACH_TIN]\nHỎI TÈO: có chương trình Noel không? [BAO_CHU]', 'a')
check('answer with the owner line before the marker: the answer goes out', text == ANSWER, text)
check('...and the owner is told', rang == 1, bell)
text, rang = ask(bot, f'{ANSWER} [BAO_CHU] HỎI TÈO: có chương trình Noel không?', 'b')
check('answer, then marker and note: only the answer goes out', text == ANSWER, text)
check('the note reaches the owner', rang == 1 and 'Noel' in bell[-1], bell[-1:])

ORDER = 'Dạ em ghi lại mẫu 5576 màu đỏ cho chị rồi ạ\nChị xem thêm mẫu 1038 giúp em nha'
text, rang = ask(bot, f'[BAO_CHU] {ORDER}', 'b2')
check('marker first, then words to the customer: they go out whole', text == ORDER, text)
check('...and the owner is told', rang == 1 and '5576' in bell[-1], bell[-1:])
MENU = 'Dạ bên mình có 2 cơ sở ạ.\n![Menu](attachments/menu.png)'
check('pictures after the marker go out too', always.for_customer(f'[BAO_CHU]\n{MENU}') == MENU)
check(
    'a note after those words stays with the owner',
    always.for_customer(f'[BAO_CHU] {ANSWER}\nĐẶT BÀN: 5 người, SĐT 09') == ANSWER,
)
check('a labelled note is never sent', always.for_customer('[BAO_CHU] KHIẾU NẠI: cơ sở 1, món nguội') == '')
check('free words after the marker are a note', always.for_customer('[BAO_CHU] cần chủ quyết giá') == '')

text, rang = ask(bot, '[BAO_CHU] HỎI TÈO: có nhận đặt bánh trước không?', 'c')
check('note only: the customer gets the holding line', text == always.default_text(), text)
check('...and the owner is told what is missing', rang == 1 and 'đặt bánh' in bell[-1], bell[-1:])
text, _ = ask(bot, '[BAO_CHU] HỎI TÈO: vẫn câu đó', 'c')
check('the holding line is not repeated within ten minutes', text == '', text)
text, _ = ask(bot, '<!-- NAOTA_NEED_HUMAN: khách xin gặp chủ -->', 'd')
check('need-human with no words: the holding line', text == always.default_text(), text)
text, _ = ask(bot, 'Dạ còn ạ <!-- NAOTA_NEED_HUMAN: xin giảm giá -->', 'e')
check('need-human with an answer: sent as always', text == 'Dạ còn ạ', text)
text, rang = ask(bot, 'Dạ còn hàng ạ', 'e2')
check('an ordinary answer is untouched and rings nothing', (text, rang) == ('Dạ còn hàng ạ', 0))
text, _ = ask(bot, '[IM_LANG]', 'f')
check('an Agent told to skip a message still may', text == '', text)

# The owner's own words, and the owner's choice of silence.
chatbot_store.update_bot(bot, {'holding_text': '  Chị đợi em\n xíu nha  '})
text, _ = ask(bot, '[BAO_CHU] giá sỉ', 'g')
check('the owner may reword the line', text == 'Chị đợi em xíu nha', text)
chatbot_store.update_bot(bot, {'escalate_private': '1'})
text, rang = ask(bot, '[BAO_CHU] hỏi chủ giá sỉ', 'h')
check('ticked "keep quiet", note only: nothing goes out, the owner is told', (text, rang) == ('', 1), text)
text, rang = ask(bot, f'{ANSWER} [BAO_CHU] hỏi chủ', 'h2')
check('ticked, with an answer written: the answer still goes out', (text, rang) == (ANSWER, 1), text)
chatbot_store.update_bot(bot, {'escalate_private': '0'})

text, rang = ask(bot, '[BAO_CHU] chuyện gia đình', 'i', channel='zalo_personal')
check('personal Zalo never gets the holding line', (text, rang) == ('', 1), text)
check('groups keep their own rules', not always.is_private({'chat_type': 'group'}))

# A server folder in an answer costs that line, not the whole answer.
secret = f'Ảnh ở {config.STATE_DIR}{os.sep}menu.png'
text, _ = ask(bot, f'{ANSWER}\n{secret}', 'k')
check('a line naming a server folder is dropped, the rest is sent', text == ANSWER, text)
text, _ = ask(bot, secret, 'l')
check('an answer that is only that line is still held', text == '', text)

# Defaults, old records and the trial.
check('a new bot answers by default', not chatbot_store.get_bot(bot).get('escalate_private'))
auto = new_bot(audience='all', reply_when='auto', name='Tu dong', xac_nhan_rui_ro='1')
check('"automate everything" does not turn silence on', not chatbot_store.get_bot(auto).get('escalate_private'))
with chatbot_store._lock:
    store = chatbot_store._load()
    for record in store['bots']:
        if record['id'] == auto:
            record.pop('holding_text', None)
            record['escalate_private'] = True
    chatbot_store._save(store)
check('a bot ticked by the old form reads as off', not chatbot_store.get_bot(auto)['escalate_private'])
chatbot_store.update_bot(auto, {'escalate_private': '1'})
check('...until the owner ticks it', chatbot_store.get_bot(auto)['escalate_private'] is True)
said['text'] = '[BAO_CHU] hỏi lịch Tết'
trial = asyncio.run(chatbot_runtime.try_message(bot, 'Tết shop mở cửa không?'))
check('Try bot shows the line the customer would get', trial.get('would_reply') and trial.get('text') == 'Chị đợi em xíu nha', trial)

mark = always.for_customer
check('for_customer: note alone gives nothing', mark('Khách hỏi giá sỉ [BAO_CHU]') == '')
check('for_customer: several messages stay apart', mark('A[TACH_TIN]B [BAO_CHU] x') == 'A[TACH_TIN]B')

if fails:
    print(f'FAILED: {len(fails)}')
    sys.exit(1)
print('OK - test_bot_always_answers: all pass')
