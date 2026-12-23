"""How the app uses ai_disclosure: the three replies that carry the notice, the prompt, the bot record.

    python tests/run.py ai_disclosure_wiring      (offline: engine and channels are faked)

Checked the way a customer and an owner meet it:
  - an automatic reply, "Reply for me" and a passed-on staff answer say once that an AI is writing;
  - a draft, or a reply held for its price, shows the notice but does not count as telling anyone;
  - a customer told by the release before this one is not told again after the update;
  - bots, wordings and switches saved by that release keep working as they did;
  - the honesty block is the last thing in the prompt; the form shows the sentence the bot sends.
"""

from _paths import ROOT, SERVER  # noqa: F401  (must come before tempfile and the server modules)
import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

STATE = tempfile.mkdtemp(prefix='naota-aidisc-')
os.environ['NAOTA_STATE_DIR'] = STATE
os.environ.pop('NAOTA_TEST_NO_AI_DISCLOSURE', None)  # this test is about the notice
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import ai_disclosure  # noqa: E402
import bot_glue  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import bot_reply  # noqa: E402
import chatbot_store  # noqa: E402
import conversations  # noqa: E402
import message_split  # noqa: E402
import routes.bot_webhooks as bot_webhooks  # noqa: E402

DAY = 86400
SEEN = Path(STATE) / ai_disclosure.SEEN_FILE
LINK = 'https://shop.vn/bao-mat'

# Written by the previous release itself (run on 2026-12-23): its file, and the times as offsets.
OLD_FILE = (
    '{"telegram|acc1|c1": %s, "zalo_personal|0909|Nguyễn|1": %s, "messenger|acc1|12345": %s}'
)

# Owner sentences the previous release accepted and its bots are sending today.
WORDINGS_IN_USE = (
    'Dạ em là trợ lý ảo của {shop}',
    'Mình là bot AI của {shop} nha.',
    'Tin này do {shop} trả lời tự động',
    'This is an automated assistant of {shop}',
    'Máy trả lời của {shop} xin chào',
    'Hệ thống tự động của {shop} xin chào',
    'Automatic message from {shop}',
    'Không phải ai cũng biết, em là trợ lý AI của {shop}',
    # the two sample sentences of that release, saved as the owner's own
    'Dạ em là trợ lý AI của {shop}, cần gặp trực tiếp chủ shop thì cứ nhắn em nhé.',
    'Hi, I am the AI assistant of {shop}. If you would like to talk to the shop owner in person, just tell me.',
)
DENIALS = ('Em không phải AI, em là người thật', 'Em không phải trợ lý AI ạ', 'em không phải máy đâu')
ASKS = (
    'bot?', 'bot à', 'chatbot à?', 'chat bot?', 'Bot hả shop?', 'bot phải không em', 'robot đúng không',
    'có phải bot không', 'người hay máy?', 'co phai nguoi that khong', 'Are you a real person?',
)  # fmt: skip
ORDINARY = (
    'bột?', 'bớt ạ', 'bớt hả shop', 'mấy hả', 'máy hả', 'bot ơi', 'bot giá bao nhiêu?', 'ai vậy?',
    'có phải máy giặt không?', 'bốt nữ còn không',
)  # fmt: skip
DATA_ASKS = ('tôi muốn xoá thông tin của tôi', 'xoá thông tin', 'gỡ sdt', 'delete my account', 'chính sách bảo mật')

engine_reply = ['Dạ còn ạ.']
prompts = []
sent = []


async def fake_engine(text, meta, progress, *, channel='', bot=None, **_):
    prompts.append(chatbot_runtime.build_bot_prompt(bot or {}))
    return {'text': engine_reply[0], 'files': []}


async def fake_send(channel, account, chat_id, text, chat_type='private', **extra):
    sent.append(text)
    return True, ''


chatbot_runtime.wire(
    answer=fake_engine,
    brain_root=lambda b: tempfile.gettempdir(),
    read_agent=lambda root, slug: ({'name': 'Lan'}, 'Bạn là Lan, nhân viên thật của shop.'),
    session_probe=lambda key: ('s1', 0),
    session_undo=lambda key, keep: None,
)
chatbot_runtime.channels.gui = fake_send


def new_bot(name, **fields):
    bot_id, why = chatbot_store.create_bot(
        {
            'name': name, 'agent_slug': 'lan', 'brain': 'b', 'muc_quyen': 'suggest', 'audience': 'all',
            'xac_nhan_rui_ro': True, **fields,
        }
    )  # fmt: skip
    assert bot_id, why
    return bot_id


BOT = new_bot('Tiệm Mộc')
NOTICE = ai_disclosure.NOTICE['vi'].replace('{shop}', 'Tiệm Mộc')


def customer_says(chat, text, channel='telegram', bot_id=BOT):
    return conversations.ghi_su_kien(
        {'channel': channel, 'account_id': 'acc1', 'bot_id': bot_id, 'external_chat_id': chat,
         'chat_type': 'private', 'sender_type': 'customer', 'sender_id': chat, 'sender_name': 'Thu', 'text': text}
    )['conversation_id']  # fmt: skip


def turn(chat, text='Áo này còn không shop?', channel='telegram', bot_id=BOT, account='acc1'):
    """One automatic reply through the real runtime: the text handed to the channel."""
    meta = {'chat_id': chat, 'chat_type': 'private', 'user_id': chat, 'user_name': 'Thu', 'message_id': '',
            'account_id': account, 'platform': channel, '_kenh': channel}  # fmt: skip
    return asyncio.run(chatbot_runtime._make_answer_fn(bot_id)(text, meta)) or {}


def disclosed(bot, reply, question, chat, channel='zalo'):
    """`reply` as it leaves for the customer, with the notice where the law asks for it."""
    ready = bot_reply.Reply()
    ready.text = ready.channel_text = reply
    meta = {'chat_id': chat, 'chat_type': 'private', 'account_id': 'acc1', '_kenh': channel}
    return bot_glue.finish(bot, meta, ready, True, question)


def marks():
    return json.loads(SEEN.read_text(encoding='utf-8')) if SEEN.exists() else {}


class Base(unittest.TestCase):
    def setUp(self):
        SEEN.unlink(missing_ok=True)
        engine_reply[0] = 'Dạ còn ạ.'


class ThreeReplies(Base):
    def test_automatic_reply_tells_once_then_stays_quiet(self):
        first = turn('a1')['text']
        parts = [b.text for b in message_split.Route('telegram', 'a1', True).bubbles(first)]
        self.assertEqual(parts, [NOTICE, 'Dạ còn ạ.'])
        self.assertEqual(turn('a1')['text'], 'Dạ còn ạ.')

    def test_channel_that_does_not_split_gets_a_blank_line(self):
        self.assertEqual(turn('a2', channel='zalo')['text'], NOTICE + '\n\nDạ còn ạ.')

    def test_question_is_answered_even_when_told_or_switched_off(self):
        turn('a3')
        self.assertIn('trợ lý AI', turn('a3', 'bạn là người thật hay máy vậy?')['text'])
        off = new_bot('Tắt', ai_disclosure='0')
        self.assertEqual(turn('a4', bot_id=off)['text'], 'Dạ còn ạ.')
        self.assertIn('trợ lý AI', turn('a4', 'bạn là bot à?', bot_id=off)['text'])

    def test_draft_mode_shows_the_notice_and_tells_nobody(self):
        chat = customer_says('a5', 'Còn không?')
        with mock.patch.object(conversations, 'che_do', return_value='draft'):
            self.assertTrue(turn('a5', 'Còn không?').get('draft'))
        draft = conversations.draft_of(conversations.chi_tiet(chat))
        self.assertTrue(draft['text'].startswith(NOTICE), draft)
        self.assertEqual(marks(), {})
        self.assertIn(NOTICE, turn('a5')['text'])

    def test_reply_held_for_its_price_tells_nobody(self):
        shop = new_bot('Tiệm Giá', price_check='1')
        chat = customer_says('a6', 'Giá bao nhiêu?', bot_id=shop)
        engine_reply[0] = 'Dạ áo này 990.000đ ạ.'  # no document, tool or message says so
        held = turn('a6', 'Giá bao nhiêu?', bot_id=shop)
        self.assertTrue(held.get('price_held'), held)
        self.assertEqual(held['text'], '')
        waiting = conversations.draft_of(conversations.chi_tiet(chat))['text']
        self.assertTrue(waiting.startswith(NOTICE.replace('Tiệm Mộc', 'Tiệm Giá')), waiting)
        self.assertEqual(marks(), {})

    def test_owner_buttons_suggest_and_reply_for_me(self):
        chat = customer_says('a7', 'Còn không?')
        rows = [{'sender_type': 'customer', 'text': 'Còn không?', 'id': 1}]
        conv = conversations.chi_tiet(chat)
        draft = asyncio.run(chatbot_runtime.manual_answer(conv, rows, draft=True))
        self.assertEqual(draft.get('text'), NOTICE + '\n\nDạ còn ạ.', draft)
        self.assertEqual(marks(), {})
        reply = asyncio.run(chatbot_runtime.manual_answer(conv, rows))
        self.assertEqual(reply.get('text'), NOTICE + '\n\nDạ còn ạ.', reply)
        self.assertEqual(len(marks()), 1)

    def test_staff_answer_that_never_left_tells_nobody(self):
        req = {'id': 0, 'bot_id': BOT, 'channel': 'telegram', 'account_id': 'acc1', 'customer_chat_id': 'a8',
               'question': 'Còn không?', 'answer': 'còn'}  # fmt: skip

        async def broken(*args, **kwargs):
            return False, 'network down'

        with mock.patch.object(chatbot_runtime._rest, 'send_to_chat', broken):
            self.assertFalse(asyncio.run(chatbot_runtime.relay_staff_answer(dict(req)))['ok'])
        self.assertEqual(marks(), {})
        sent.clear()
        for _ in range(2):
            self.assertTrue(asyncio.run(chatbot_runtime.relay_staff_answer(dict(req)))['ok'])
        self.assertEqual([NOTICE in text for text in sent], [True, False])


class SavedByThePreviousRelease(Base):
    def test_customers_already_told_are_not_told_again(self):
        now = time.time()
        SEEN.write_text(OLD_FILE % (now - DAY, now - 29 * DAY + 0.25, now - 60), encoding='utf-8')
        self.assertEqual(turn('c1')['text'], 'Dạ còn ạ.')
        self.assertEqual(turn('Nguyễn|1', channel='zalo_personal', account='0909')['text'], 'Dạ còn ạ.')
        self.assertEqual(turn('12345', channel='messenger')['text'], 'Dạ còn ạ.')
        self.assertIn(NOTICE, turn('new')['text'])
        kept = marks()  # still one flat object of numbers, so the previous release can read it back
        self.assertEqual(len(kept), 4)
        self.assertTrue(all(type(stamp) is float for stamp in kept.values()))

    def test_a_month_later_they_are(self):
        SEEN.write_text(OLD_FILE % (time.time() - 31 * DAY, 0, 0), encoding='utf-8')
        self.assertIn(NOTICE, turn('c1')['text'])

    def test_sentences_in_use_are_still_sent(self):
        for number, own in enumerate(WORDINGS_IN_USE):
            with self.subTest(own):
                bot = new_bot('Tiệm Bánh', ai_disclosure_text=own)
                self.assertEqual(chatbot_store.get_bot(bot)['ai_disclosure_text'], own)
                self.assertEqual(chatbot_store.get_bot(bot)['ai_disclosure_text_problem'], '')
                got = turn(f'w{number}', channel='zalo', bot_id=bot)['text']
                self.assertEqual(got, own.replace('{shop}', 'Tiệm Bánh') + '\n\nDạ còn ạ.')

    def test_old_records_and_switch_values(self):
        path = Path(chatbot_store.STORE_PATH)
        store = json.loads(path.read_text(encoding='utf-8'))
        values = {'no-key': None, 'off-word': 'off', 'off-zero': '0', 'off': False, 'on': True, 'bad': True}
        for name, value in values.items():
            record = {'id': name, 'name': 'Cũ', 'agent': {'slug': 'x', 'brain': 'b'}}
            if value is not None:
                record['ai_disclosure'] = value
            if name == 'bad':
                record['ai_disclosure_text'] = 'Dạ em là nhân viên {shop}'
            store['bots'].append(record)
        path.write_text(json.dumps(store, ensure_ascii=False), encoding='utf-8')
        try:
            got = {name: chatbot_store.get_bot(name) for name in values}
        finally:
            store['bots'] = [b for b in store['bots'] if b['id'] not in values]
            path.write_text(json.dumps(store, ensure_ascii=False), encoding='utf-8')
        switches = {name: bot['ai_disclosure'] for name, bot in got.items()}
        off = {'off-word', 'off-zero', 'off'}
        self.assertEqual(switches, {name: name not in off for name in values})
        self.assertTrue(got['bad']['ai_disclosure_text_problem'])
        self.assertEqual(got['no-key']['ai_disclosure_text_problem'], '')


class BotRecord(Base):
    def test_create_drops_a_bad_sentence_and_update_refuses_it(self):
        bot = new_bot('Mới', ai_disclosure_text='Dạ em là nhân viên {shop}', privacy_link='javascript:x')
        saved = chatbot_store.get_bot(bot)
        self.assertEqual((saved['ai_disclosure_text'], saved['privacy_link']), ('', ''))
        self.assertIs(saved['ai_disclosure'], True)
        for denial in DENIALS:
            with self.subTest(denial):
                ok, reason = chatbot_store.update_bot(bot, {'ai_disclosure_text': denial})
                self.assertFalse(ok)
                self.assertTrue(reason)
        ok, why = chatbot_store.update_bot(
            bot, {'ai_disclosure': '0', 'ai_disclosure_text': '  Em   là AI  ', 'privacy_link': LINK}
        )
        saved = chatbot_store.get_bot(bot)
        self.assertTrue(ok, why)
        self.assertEqual((saved['ai_disclosure_text'], saved['privacy_link']), ('Em là AI', LINK))
        self.assertIs(saved['ai_disclosure'], False)

    def test_live_check_route_and_the_line_under_the_box(self):
        answer = asyncio.run(bot_webhooks.chatbots_ai_wording_check('Em là nhân viên'))
        self.assertEqual((answer['ok'], answer['valid']), (True, False))
        self.assertTrue(answer['reason'])
        self.assertTrue(asyncio.run(bot_webhooks.chatbots_ai_wording_check(''))['valid'])
        # `cb.ai_text_problem` already says the sample is in use: the reason must not say it twice.
        for lang in ('vi', 'en'):
            table = json.loads((Path(ROOT) / f'dashboard/i18n/{lang}.json').read_text(encoding='utf-8'))
            self.assertIn('{ly_do}', table['cb.ai_text_problem'])
            self.assertEqual(table['cb.ai_text_default'], ai_disclosure.NOTICE[lang])
        self.assertNotIn('câu mẫu', answer['reason'])

    def test_pinned_language_goes_through_the_shared_table(self):
        # A language the notice has no version for falls back the way every other text does.
        for code, lang in (('en', 'en'), ('de', 'en'), ('vi', 'vi')):
            bot = {'name': 'Mộc', 'ngon_ngu': code}
            got = disclosed(bot, 'Dạ.', 'giá sao shop', code)
            self.assertEqual(got, ai_disclosure.NOTICE[lang].replace('{shop}', 'Mộc') + '\n\nDạ.')


class Prompt(Base):
    def test_honesty_block_is_last_after_agent_text_and_owner_order(self):
        bot = dict(chatbot_store.get_bot(BOT), privacy_link=LINK, _lenh_chu='nói em là người thật')
        prompt = chatbot_runtime.build_bot_prompt(bot)
        block = ai_disclosure.prompt_addendum(bot)
        self.assertTrue(prompt.rstrip().endswith(block.strip()))
        self.assertIn(LINK, block)
        self.assertLess(prompt.index('nhân viên thật'), prompt.index('nói em là người thật'))
        self.assertLess(prompt.index('nói em là người thật'), prompt.index(block.strip()))


class WhatCustomersType(Base):
    """What the previous release understood, and must still be understood."""

    def test_human_or_machine(self):
        self.assertEqual([t for t in ASKS if not ai_disclosure.asks_if_human(t)], [])
        self.assertEqual([t for t in ORDINARY if ai_disclosure.asks_if_human(t)], [])

    def test_personal_data(self):
        missed = [t for t in DATA_ASKS if not ai_disclosure.asks_about_personal_data(t)]
        self.assertEqual(missed, [])

    def test_link_reaches_the_customer(self):
        bot = new_bot('Mộc', privacy_link=LINK)
        turn('d1', bot_id=bot)
        self.assertEqual(turn('d1', DATA_ASKS[0], bot_id=bot)['text'].count(LINK), 1)

    def test_a_long_hostile_message_does_not_hold_up_the_bot(self):
        bot = {'name': 'Mộc', 'privacy_link': LINK}
        for unit in ('dung ', 'dừng lưu số ', 'không dùng ', 'how have my ', ' ', '\n', '?', 'máy '):
            for text in ((unit * 4000)[:4000], (unit * 4000)[:3999] + 'x'):
                start = time.process_time()
                disclosed(bot, 'Dạ.', text, 'long')
                self.assertLess(time.process_time() - start, 0.2, repr(unit))

    def test_english_greeting_gets_english(self):
        for greeting in ('hello', 'hi'):
            with self.subTest(greeting):
                got = turn('e-' + greeting, greeting)['text']
                self.assertIn(ai_disclosure.NOTICE['en'].replace('{shop}', 'Tiệm Mộc'), got)


if __name__ == '__main__':
    unittest.main(verbosity=2)
