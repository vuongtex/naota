"""Two narrow rules of the customer bot: a total added up from the prices a reply lists is not "a price the
bot made up", and a customer who only types "bot?" is told it is an AI.

    python tests/run.py price_total_and_bot_question
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import sys

sys.stdout.reconfigure(encoding='utf-8')

import ai_disclosure  # noqa: E402
import bot_money  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


SHEET = ['Áo lụa 320k. Quần sao 185k. Mũ 90k. Tất 25k. Phí ship 30k.']


def held(reply):
    return bot_money.unseen_prices({'price_check': True}, reply, SHEET, env={})


check('two items added up', held('Áo 320k, quần 185k, tổng 505k ạ') == [], held('Áo 320k, quần 185k, tổng 505k ạ'))
three = 'Áo 320k, quần 185k, mũ 90k, tổng 595k ạ'
check('three different items added up', held(three) == [], held(three))
five = 'Áo 320k, 2 quần 370k, mũ 90k, tất 25k, ship 30k, tổng 835k ạ'
check('five lines, one of them two pieces', held(five) == [], held(five))
wrong = 'Áo 320k, quần 185k, mũ 90k, tổng 611k ạ'
check('a wrong total is still held', held(wrong) == ['611k'], held(wrong))
check('a price from nowhere is still held', held('Áo này 777k ạ') == ['777k'], held('Áo này 777k ạ'))
check('... also when it stands in the sum', held('Áo 320k, giày 777k, mũ 90k, tổng 1187k ạ') != [])

for text in ('bot?', 'Bot à', 'bot hả', 'robot?', 'chatbot à?', 'Bot hả shop?', 'có phải bot không', 'người hay máy?'):
    check(f'asks whether this is a machine: {text}', ai_disclosure.asks_if_human(text))
for text in ('bột?', 'bot ơi', 'bot này bán gì', 'ai vậy?', 'bốt nữ còn không', 'bot giá bao nhiêu?', 'máy hả'):
    check(f'an ordinary message: {text}', not ai_disclosure.asks_if_human(text))

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_price_total_and_bot_question: all pass')
