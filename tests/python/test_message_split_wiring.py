"""How the app uses message_split: one bot turn, the four senders, the stored copy.

    python tests/run.py message_split_wiring      (offline: engine and every channel API are faked)

Checked from the outside, the way a customer and an owner meet it:
  - the bot is told about the mark only where its replies will really be split;
  - a split channel receives one message per idea, never more than the cap, with a pause before
    each later message, and never the mark as text;
  - the inbox, the bot log and Try bot keep one block;
  - a public comment thread and a bot whose owner switched the rule off get one message;
  - each sender takes its safe message length from the same table;
  - replies written the way bots were told to before this module still come out the same.
"""

from _paths import SERVER  # noqa: F401  (must come before tempfile and the server modules)
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-msgsplit-')
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import chat_files  # noqa: E402
from _bot_harness import chatbot_log  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import message_split  # noqa: E402
import messenger_bot  # noqa: E402
import telegram_bot  # noqa: E402
import zalo_oa_bot  # noqa: E402
import zalo_personal_channel  # noqa: E402
from channels import zalo_personal  # noqa: E402

MARK = message_split.MARK
IDEAS = ['Dạ bên em còn hàng ạ.', 'Áo size M giá 210k ạ.', 'Chị lấy màu be hay màu đen ạ?']
MARKED = f'\n{MARK}\n'.join(IDEAS)
ONE_BLOCK = '\n\n'.join(IDEAS)
FIVE = [f'Ý số {n} của câu trả lời, viết đủ dài để đọc.' for n in range(1, 6)]
SPLIT_CHANNELS = ('zalo_personal', 'zalo_oa', 'messenger', 'telegram')

# Replies and what the previous release stored and sent for them (recorded by running it).
RECORDED = [
    {
        'reply': 'Dạ còn ạ.\n[TACH_TIN]\nSize M giá 210k ạ.\n[TACH_TIN]\nChị lấy màu nào ạ?',
        'stored': 'Dạ còn ạ.\n\nSize M giá 210k ạ.\n\nChị lấy màu nào ạ?',
        'sent': ['Dạ còn ạ.', 'Size M giá 210k ạ.', 'Chị lấy màu nào ạ?'],
    },
    {
        'reply': 'Dạ mẫu 500ml giá 120k ạ.\n[TACH_TIN]\nChị lấy thêm chai 1 lít không ạ?',
        'stored': 'Dạ mẫu 500ml giá 120k ạ.\n\nChị lấy thêm chai 1 lít không ạ?',
        'sent': ['Dạ mẫu 500ml giá 120k ạ.', 'Chị lấy thêm chai 1 lít không ạ?'],
    },
    {
        'reply': 'Một ý thôi ạ.\n\nCó dòng trống nhưng không tách.',
        'stored': 'Một ý thôi ạ.\n\nCó dòng trống nhưng không tách.',
        'sent': ['Một ý thôi ạ.\n\nCó dòng trống nhưng không tách.'],
    },
    {'reply': 'a [ tach_tin ] b', 'stored': 'a\n\nb', 'sent': ['a', 'b']},
    {
        'reply': 'Dạ còn ạ\n[TACH_TIN]\nSize M 210k\n[TACH_TIN]\nShip 20k\n[TACH_TIN]\nChị lấy màu nào?',
        'stored': 'Dạ còn ạ\n\nSize M 210k\n\nShip 20k\n\nChị lấy màu nào?',
        'sent': ['Dạ còn ạ', 'Size M 210k', 'Ship 20k', 'Chị lấy màu nào?'],
    },
]

pauses = []
_real_sleep = asyncio.sleep


async def _recorded_sleep(seconds, *args, **kwargs):
    """Senders rest between messages; the test notes how long instead of waiting."""
    pauses.append(seconds)
    await _real_sleep(0)


for _module in (messenger_bot, telegram_bot, zalo_oa_bot, zalo_personal):
    _module.asyncio.sleep = _recorded_sleep  # the one shared asyncio module


class Turn:
    """A customer bot answering through the real runtime with a scripted engine."""

    engine_reply = MARKED
    prompts = []

    @classmethod
    def start(cls):
        async def engine(text, meta, progress, *, channel='', bot=None, **_):
            cls.prompts.append(chatbot_runtime.build_bot_prompt(bot or {}))
            return {'text': cls.engine_reply, 'files': []}

        brain = Path(tempfile.mkdtemp(prefix='brain-msgsplit-'))
        chatbot_runtime.wire(
            answer=engine,
            brain_root=lambda b: str(brain),
            read_agent=lambda root, slug: ({'name': 'Mai', 'role': 'Bán áo'}, 'Trả lời gọn.'),
            session_probe=lambda key: ('s1', 0),
            session_undo=lambda key, keep: None,
        )
        cls.bot_id, why = chatbot_store.create_bot(
            {
                'name': 'Mai',
                'agent_slug': 'mai',
                'brain': 'b',
                'muc_quyen': 'suggest',
                'audience': 'all',
                'xac_nhan_rui_ro': True,
            }
        )
        assert cls.bot_id, why
        cls.answer = staticmethod(chatbot_runtime._make_answer_fn(cls.bot_id))

    @classmethod
    def ask(cls, channel, chat):
        meta = {
            'chat_id': chat,
            'chat_type': 'private',
            'user_id': chat,
            'user_name': 'Chị Thu',
            'message_id': '',
            'account_id': 'acc-zp' if channel == 'zalo_personal' else '',
            'platform': channel,
            '_kenh': channel,
        }
        got = asyncio.run(cls.answer('Áo này còn không shop?', meta)) or {}
        return str(got.get('text') or ''), cls.prompts[-1]


Turn.start()


class BotTurn(unittest.TestCase):
    def test_split_channel_keeps_the_mark_for_the_sender_and_briefs_the_ai(self):
        for channel in SPLIT_CHANNELS:
            with self.subTest(channel):
                text, prompt = Turn.ask(channel, 'kh-' + channel)
                self.assertIn(MARK, prompt)
                route = message_split.Route(channel, 'kh-' + channel, True)
                self.assertIn(route.ai_note(), prompt)
                self.assertEqual([b.text for b in route.bubbles(text)], IDEAS)

    def test_stored_copy_is_one_block(self):
        Turn.ask('zalo_oa', 'kh-log')
        logged = str(chatbot_log.doc(Turn.bot_id)[-1].get('dap'))
        self.assertNotIn('TACH', logged)
        self.assertIn(ONE_BLOCK, logged)

    def test_channel_that_does_not_split_gets_one_block_and_no_briefing(self):
        text, prompt = Turn.ask('zalo', 'kh-zalo-bot')
        self.assertEqual(text, ONE_BLOCK)
        self.assertNotIn(MARK, prompt)

    def test_public_comment_gets_one_reply_and_no_briefing(self):
        for thread in ('cmt:55_66', 'igc:77'):
            with self.subTest(thread):
                text, prompt = Turn.ask('messenger', thread)
                self.assertEqual(text, ONE_BLOCK)
                self.assertNotIn(MARK, prompt)

    def test_owner_switch_off_means_one_block_and_no_briefing(self):
        ok, why = chatbot_store.update_bot(Turn.bot_id, {'rules_off': ['split_messages']})
        self.assertTrue(ok, why)
        try:
            text, prompt = Turn.ask('telegram', 'kh-off')
            self.assertEqual(text, ONE_BLOCK)
            self.assertNotIn(MARK, prompt)
        finally:
            chatbot_store.update_bot(Turn.bot_id, {'rules_off': []})

    def test_sloppy_mark_never_reaches_a_channel_that_does_not_split(self):
        Turn.engine_reply = 'Dạ có ạ. **[TÁCH TIN]** Mai em giao nhé.'
        try:
            text, _ = Turn.ask('zalo', 'kh-sloppy')
        finally:
            Turn.engine_reply = MARKED
        self.assertEqual(text, 'Dạ có ạ.\n\nMai em giao nhé.')

    def test_prompt_built_without_a_turn_follows_the_channel(self):
        base = {'name': 'Mai', 'muc_quyen': 'suggest'}
        on = chatbot_runtime.build_bot_prompt(dict(base, _kenh_luot='telegram'))
        other = chatbot_runtime.build_bot_prompt(dict(base, _kenh_luot='whatsapp'))
        off = chatbot_runtime.build_bot_prompt(
            dict(base, _kenh_luot='telegram', rules_off=['split_messages'])
        )
        self.assertIn(MARK, on)
        self.assertNotIn(MARK, other)
        self.assertNotIn(MARK, off)

    def test_try_bot_shows_one_block(self):
        shown = asyncio.run(chatbot_runtime.try_message(Turn.bot_id, 'Áo còn không?'))
        self.assertTrue(shown.get('would_reply'), shown)
        self.assertEqual(shown.get('text'), ONE_BLOCK)


class Senders(unittest.TestCase):
    def setUp(self):
        pauses.clear()

    def assert_paced(self, sent):
        """One rest before each later message, as long as the module asked for."""
        asked = [b.pause for b in message_split.Route('telegram', 'x', True).bubbles(MARKED)]
        self.assertEqual(sent, IDEAS)
        self.assertEqual(pauses, asked[1:])
        self.assertTrue(all(pause >= message_split.MIN_PAUSE for pause in pauses))

    def messenger(self, human=True):
        bot = messenger_bot.MessengerBot(
            {'page_id': '2002', 'access_token': 'EAA' + 'k' * 60, 'app_secret': 'b' * 32},
            '',
            None,
            giau_trang_thai=human,
        )
        posts = []

        async def graph(client, path, payload):
            posts.append((path, payload))
            return {'ok': True, 'message_id': f'g{len(posts)}'}

        bot._post_json = graph
        return bot, posts

    def test_messenger_one_message_per_idea_with_pauses(self):
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'psid-31', MARKED))
        self.assert_paced([p['message']['text'] for path, p in posts if path.endswith('/messages')])
        for idea in IDEAS:
            self.assertTrue(chat_files.is_own_echo('messenger', 'psid-31', text=idea), idea)

    def test_messenger_comment_thread_gets_a_single_reply(self):
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'cmt:55_66', MARKED))
        self.assertEqual(len(posts), 1, posts)
        self.assertEqual(posts[0][0], '55_66/comments')
        self.assertEqual(posts[0][1]['message'], ONE_BLOCK)
        self.assertEqual(pauses, [])

    def test_zalo_oa_one_message_per_idea_with_pauses(self):
        bot = zalo_oa_bot.ZaloOABot('', '', None, giau_trang_thai=True)
        bodies = []

        async def api(client, method, path, *, json_body=None, **_):
            bodies.append(json_body)
            return {'ok': True, 'data': {'message_id': f'z{len(bodies)}'}}

        bot._call = api
        asyncio.run(bot._send(None, 'oa-kh-8', MARKED))
        self.assert_paced([body['message']['text'] for body in bodies])
        for idea in IDEAS:
            self.assertTrue(chat_files.is_own_echo('zalo_oa', 'oa-kh-8', text=idea), idea)

    def telegram(self, human):
        bot = telegram_bot.TelegramBot('7:t', '', None, giau_trang_thai=human)
        bodies = []

        class Accepted:
            status_code = 200
            text = '{}'

            @staticmethod
            def json():
                return {'ok': True}

        async def api(client, method, **request):
            bodies.append(request.get('json') or {})
            return Accepted()

        bot._post = api
        return bot, bodies

    def test_telegram_one_message_per_idea_first_one_quotes(self):
        bot, bodies = self.telegram(human=True)
        asyncio.run(bot._send(None, '-1009', MARKED, reply_to=12))
        self.assertEqual(len(bodies), 3, bodies)
        self.assertNotIn('TACH', str(bodies))
        self.assertEqual(['reply_parameters' in body for body in bodies], [True, False, False])
        self.assertEqual(len(pauses), 2)

    def test_telegram_owner_bot_sends_the_text_as_written(self):
        bot, bodies = self.telegram(human=False)
        asyncio.run(bot._send(None, '51', f'Dấu {MARK} dùng để bot tách tin'))
        self.assertEqual(len(bodies), 1, bodies)
        self.assertIn('TACH', str(bodies[0]))
        self.assertEqual(pauses, [])

    def test_too_many_ideas_arrive_as_a_few_messages_with_every_word(self):
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'psid-32', MARK.join(FIVE)))
        sent = [p['message']['text'] for _, p in posts]
        self.assertEqual(len(sent), message_split.MAX_BUBBLES)
        self.assertEqual('\n\n'.join(sent), '\n\n'.join(FIVE))

    def test_four_ideas_arrive_as_four_messages_and_the_ai_is_told_four(self):
        four = ['Dạ còn ạ', 'Size M 210k', 'Ship 20k', 'Chị lấy màu nào?']
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'psid-34', f'\n{MARK}\n'.join(four)))
        self.assertEqual([p['message']['text'] for _, p in posts], four)
        prompt = chatbot_runtime.build_bot_prompt({'name': 'Mai', 'muc_quyen': 'suggest', '_kenh_luot': 'messenger'})
        self.assertIn('tối đa 4 tin', prompt)

    def test_messenger_answer_of_1900_characters_is_one_message(self):
        self.assertEqual(messenger_bot.MAX_MSG, 1900)
        text = ('Dạ áo này còn đủ màu ạ. ' * 80)[:1900]
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'psid-35', text))
        self.assertEqual([p['message']['text'] for _, p in posts], [text])
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'psid-36', text + 'ạ'))
        self.assertEqual(len(posts), 2)

    def test_only_marks_sends_nothing(self):
        bot, posts = self.messenger()
        asyncio.run(bot._send(None, 'psid-33', f'{MARK}\n{MARK}'))
        self.assertEqual(posts, [])


class PersonalZalo(unittest.TestCase):
    account = {'id': 'acc-zp'}

    def setUp(self):
        pauses.clear()
        self.calls, self.echoes, self.tagged = [], [], []

        async def tool(conn, name, args):
            self.calls.append((name, dict(args)))
            return {'success': True, 'messageId': str(len(self.calls))}

        async def tagged(conn, chat_id, text, mention, styles=()):
            self.tagged.append((text, mention))
            return True, ''

        zalo_personal_channel._goi = tool
        zalo_personal_channel.ket_noi_theo_id = lambda cid: {'id': cid, 'label': 'Zalo'}
        zalo_personal_channel.ghi_da_gui = lambda cid, chat, text: self.echoes.append(text)
        zalo_personal._send_tagged = tagged

    def texts(self):
        return [args['text'] for name, args in self.calls if name == 'zalo_send_message']

    def test_one_message_per_idea_each_known_as_our_own(self):
        ok, why = asyncio.run(zalo_personal.gui(self.account, 'kh-1', MARKED, 'private'))
        self.assertTrue(ok, why)
        self.assertEqual(self.texts(), IDEAS)
        self.assertTrue(set(IDEAS) <= set(self.echoes), self.echoes)
        asked = [b.pause for b in message_split.Route('zalo_personal', 'kh-1', True).bubbles(MARKED)]
        self.assertEqual(pauses, asked[1:])

    def test_blank_line_without_mark_stays_one_message(self):
        asyncio.run(zalo_personal.gui(self.account, 'kh-1', 'Dòng một.\n\nDòng hai.', 'private'))
        self.assertEqual(self.texts(), ['Dòng một.\n\nDòng hai.'])
        self.assertEqual(pauses, [])

    def test_an_idea_longer_than_one_message_is_still_cut(self):
        long_idea = 'chữ ' * zalo_personal.TIN_TOI_DA
        asyncio.run(zalo_personal.gui(self.account, 'kh-1', f'Dạ.{MARK}{long_idea}', 'private'))
        sent = self.texts()
        self.assertEqual(sent[0], 'Dạ.')
        self.assertGreater(len(sent), 2)
        self.assertTrue(all(len(piece) <= zalo_personal.TIN_TOI_DA for piece in sent))
        self.assertEqual(' '.join(sent[1:]).split(), long_idea.split())

    def test_group_names_the_person_once(self):
        thu = {'uid': '4', 'name': 'Thu'}
        asyncio.run(zalo_personal.gui(self.account, 'nhom-1', f'Một{MARK}Hai', 'group', thu))
        self.assertEqual([who for _, who in self.tagged][:1], [thu])
        self.assertEqual(len([who for _, who in self.tagged if who]), 1)
        self.assertEqual(self.texts(), ['Hai'])


class Table(unittest.TestCase):
    def test_senders_take_their_safe_length_from_the_module(self):
        safe = {name: message_split.traits(name).safe_len for name in SPLIT_CHANNELS}
        self.assertEqual(messenger_bot.MAX_MSG, safe['messenger'])
        self.assertEqual(zalo_oa_bot.MAX_MSG, safe['zalo_oa'])
        self.assertEqual(telegram_bot.MAX_CHUNK, safe['telegram'])
        self.assertEqual(zalo_personal.TIN_TOI_DA, safe['zalo_personal'])

    def test_comment_prefixes_are_the_ones_messenger_uses(self):
        for prefix in (messenger_bot.COMMENT_PREFIX, messenger_bot.IG_COMMENT_PREFIX):
            self.assertFalse(message_split.Route('messenger', prefix + '1', True).splits, prefix)
        self.assertTrue(message_split.Route('messenger', 'ig:42', True).splits)

    def test_replies_written_the_earlier_way_come_out_the_same(self):
        for sample in RECORDED:
            with self.subTest(sample['reply'][:20]):
                route = message_split.Route('zalo_personal', 'kh-cu', True)
                self.assertEqual(message_split.as_block(sample['reply']), sample['stored'])
                self.assertEqual([b.text for b in route.bubbles(sample['reply'])], sample['sent'])

    def test_no_long_dash_in_the_module_or_here(self):
        for path in (SERVER / 'message_split.py', Path(__file__)):
            self.assertNotIn(chr(0x2014), path.read_text(encoding='utf-8'), path.name)


if __name__ == '__main__':
    unittest.main()
