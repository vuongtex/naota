"""A customer bot says it is an AI assistant (Vietnam AI Law 134/2025 art. 11.1, Decree 356/2025 art. 10.3).

    python tests/run.py bot_disclosure

Offline. Covers the sentence, when it is added (first reply of a chat, on a direct question even with the
switch off), the privacy link, the bot settings that hold all three, and that the prompt carries the rule.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-disclose-')
# _paths turns the sentence off for every other test; this is the test of the sentence itself.
os.environ.pop('NAOTA_TEST_NO_AI_DISCLOSURE', None)

import bot_disclosure  # noqa: E402
import message_split  # noqa: E402
import chatbot_store  # noqa: E402

failed = []


def check(label, passed):
    print(('ok  ' if passed else 'FAIL ') + label)
    if not passed:
        failed.append(label)


SHOP = {'name': 'Shop Hoa Mai', 'ngon_ngu': 'auto'}
T0 = 1_800_000_000.0

# 1. The first reply of a chat starts with the sentence; the second one does not.
first = bot_disclosure.apply(SHOP, 'Dạ áo này 200k ạ.', 'áo này bao nhiêu', 'telegram', 'acc1', 'c1', now=T0)
check('first reply starts with the AI sentence', first.startswith('Dạ em là trợ lý AI của Shop Hoa Mai'))
check('first reply keeps the answer', first.endswith('Dạ áo này 200k ạ.'))
second = bot_disclosure.apply(SHOP, 'Còn size M ạ.', 'còn size M không', 'telegram', 'acc1', 'c1', now=T0 + 60)
check('second reply of the same chat is untouched', second == 'Còn size M ạ.')
other = bot_disclosure.apply(SHOP, 'Dạ có ạ.', 'có ship không', 'telegram', 'acc1', 'c2', now=T0 + 60)
check('another chat is told on its own', other.startswith('Dạ em là trợ lý AI'))
later = bot_disclosure.apply(
    SHOP, 'Dạ chào anh.', 'chào shop', 'telegram', 'acc1', 'c1', now=T0 + bot_disclosure.NEW_CHAT_GAP_S + 1
)
check('a chat quiet for a month counts as a new chat', later.startswith('Dạ em là trợ lý AI'))
check('an empty reply stays empty', bot_disclosure.apply(SHOP, '', 'x', 'telegram', 'a', 'c9', now=T0) == '')

# 2. Split channels get the sentence as its own message.
split = bot_disclosure.apply(
    SHOP, 'Giá 200k.', 'giá?', 'zalo_personal', 'z', 'c3', split_mark=message_split.MARK, now=T0
)
split_route = message_split.Route('zalo_personal', 'c3', True)
check('on a split channel the sentence is its own message', len(split_route.bubbles(split)) == 2)

# 3. A direct question is always answered truthfully, even with the switch off.
off = {'name': 'Shop Hoa Mai', 'ai_disclosure': False}
quiet = bot_disclosure.apply(off, 'Dạ có ạ.', 'shop còn hàng không', 'telegram', 'a', 'c4', now=T0)
check('switched off: an ordinary first reply has no sentence', quiet == 'Dạ có ạ.')
asked = bot_disclosure.apply(off, 'Dạ em đây.', 'bạn là người thật hay máy vậy?', 'telegram', 'a', 'c4', now=T0)
check('switched off: "are you a person?" still gets the sentence', 'trợ lý AI' in asked)
again = bot_disclosure.apply(SHOP, 'Dạ vâng.', 'em là bot à?', 'telegram', 'acc1', 'c1', now=T0 + 120)
check('asked again later in a told chat: told again', 'trợ lý AI' in again)
check('a washing machine is not a question about the bot', not bot_disclosure.asks_if_human('có phải máy giặt không?'))
check('English question is recognised', bot_disclosure.asks_if_human('Are you a real person?'))
check('accents or none match alike', bot_disclosure.asks_if_human('co phai nguoi that khong'))

# 4. Wording: the owner's own text, {shop}, English for an English customer, the privacy link.
own = {'name': 'Tiệm Bánh', 'ai_disclosure_text': 'Mình là bot AI của {shop} nha.'}
check('own wording with {shop}', bot_disclosure.sentence(own) == 'Mình là bot AI của Tiệm Bánh nha.')
check('English customer gets the English sample', bot_disclosure.sentence(SHOP, 'hello, how much is it').startswith('Hi, I am the AI assistant'))
linked = dict(SHOP, privacy_link='https://shop.vn/bao-mat')
check('the sentence carries the privacy link', 'https://shop.vn/bao-mat' in bot_disclosure.sentence(linked))
data_q = bot_disclosure.apply(linked, 'Dạ được ạ.', 'tôi muốn xoá thông tin của tôi', 'telegram', 'a', 'c1x', now=T0)
check('a data question gets the link', data_q.count('https://shop.vn/bao-mat') == 1)
check('a bad link is dropped', bot_disclosure.clean_link('javascript:alert(1)') == '')
check('the prompt rule is there', 'không bao giờ nhận mình là người' in bot_disclosure.prompt_block(SHOP))
check('the prompt carries the link', 'https://shop.vn/bao-mat' in bot_disclosure.prompt_block(linked))

# 5. A draft does not count as told; forgetting a chat starts it fresh.
draft = bot_disclosure.apply(SHOP, 'Dạ.', 'chào shop', 'telegram', 'acc1', 'c5', now=T0, remember=False)
check('a draft carries the sentence', 'trợ lý AI' in draft)
check('a draft is not recorded as told', not bot_disclosure.told_recently('telegram', 'acc1', 'c5', now=T0))
bot_disclosure.forget('telegram', 'acc1', 'c2')
check('forget clears one chat', not bot_disclosure.told_recently('telegram', 'acc1', 'c2', now=T0 + 61))

# 6. The bot record: ON by default, the owner's settings saved and cleaned.
bot_id, problem = chatbot_store.create_bot({'name': 'Bot luật', 'agent_slug': 'ban-hang', 'brain': 'brain'})
check('a bot is created', bool(bot_id) and not problem)
fresh = chatbot_store.get_bot(bot_id)
check('a new bot discloses by default', fresh.get('ai_disclosure') is True)
ok, problem = chatbot_store.update_bot(
    bot_id,
    {'ai_disclosure': '0', 'ai_disclosure_text': '  Em   là AI  ', 'privacy_link': 'https://x.vn/p'},
)
saved = chatbot_store.get_bot(bot_id)
check('the update is accepted', ok and not problem)
check('switch off is saved', saved.get('ai_disclosure') is False)
check('wording is cleaned to one line', saved.get('ai_disclosure_text') == 'Em là AI')
check('the link is saved', saved.get('privacy_link') == 'https://x.vn/p')
chatbot_store.update_bot(bot_id, {'privacy_link': 'not a link'})
check('a broken link clears the field', chatbot_store.get_bot(bot_id).get('privacy_link') == '')
check('an old record with no key reads as ON', bot_disclosure.is_on({}) is True)

# 7. The bot prompt ends with the honesty rule, after any Agent text.
import chatbot_runtime  # noqa: E402

chatbot_runtime._deps['read_agent'] = lambda brain, slug: ({'name': 'Lan'}, 'Bạn là Lan, nhân viên thật của shop.')
prompt = chatbot_runtime.build_bot_prompt(dict(SHOP, agent={'slug': 'lan'}))
check('the bot prompt carries the honesty rule', 'SỰ THẬT VỀ AI' in prompt)
check('the honesty rule comes after the Agent text', prompt.index('SỰ THẬT VỀ AI') > prompt.index('nhân viên thật'))

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_bot_disclosure: all pass')
