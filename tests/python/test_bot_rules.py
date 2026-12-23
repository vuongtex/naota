"""Per-bot switches for NAOTA's built-in bot rules, and the locked AI sentence (bot_rules.py).

    python tests/run.py bot_rules

Offline. Covers: each switchable rule off removes its block from the bot prompt; the AI truth rule can
never be removed; the owner's AI wording is validated, refused on save and replaced by the default at
run time; the switches survive a restart and an update (old records read as all on).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-botrules-')
os.environ.pop('NAOTA_TEST_NO_AI_DISCLOSURE', None)  # this test is about the AI sentence too

import ai_disclosure  # noqa: E402
import bot_images  # noqa: E402
from _bot_harness import bot_need_human  # noqa: E402
import bot_reaction  # noqa: E402
import bot_rules  # noqa: E402
import message_split  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import send_receipt  # noqa: E402

failed = []


def check(label, passed):
    print(('ok  ' if passed else 'FAIL ') + label)
    if not passed:
        failed.append(label)


# 1. The catalogue: one locked rule, the rest switchable, all on by default.
ids = [rule['id'] for rule in bot_rules.catalog()]
check('catalogue starts with the locked AI rule', ids[0] == 'ai_truth' and bot_rules.catalog()[0]['locked'])
check('only one rule is locked', sum(1 for r in bot_rules.catalog() if r['locked']) == 1)
check('every rule defaults to on', all(r['default_on'] for r in bot_rules.catalog()))
check('an empty record has every rule on', all(bot_rules.is_on({}, i) for i in ids))
check('ai_truth cannot be switched off', bot_rules.clean_off(['ai_truth', 'nope', 'reactions']) == ['reactions'])
check('ai_truth reads on even if a file says off', bot_rules.is_on({'rules_off': ['ai_truth']}, 'ai_truth'))
check('a JSON string is read', bot_rules.clean_off('["split_messages","reactions"]') == ['split_messages', 'reactions'])

# 2. Each rule off removes exactly its block from the prompt.
chatbot_runtime._deps['read_agent'] = lambda brain, slug: ({'name': 'Lan'}, 'Bạn là Lan.')
FULL = {
    'name': 'Shop', 'agent': {'slug': 'lan'}, 'muc_quyen': next(iter(chatbot_store.MUC_NANG)),
    '_tu_dong': True,
}
BLOCKS = {
    'reply_language': ('telegram', '=== LANGUAGE ==='),
    'zalo_personal_quiet': ('zalo_personal', "=== SPEAKING FROM THE OWNER'S ZALO ==="),
    'group_quiet': ('telegram', '=== NOBODY CALLED YOU ==='),
    'call_owner': ('telegram', bot_need_human.PROMPT_HINT.strip()[:40]),
    'honest_delivery': ('telegram', send_receipt.PROMPT_RULE.strip()[:40]),
    'send_images': ('zalo_personal', bot_images.PROMPT_HINT.strip()[:40]),
    'split_messages': ('zalo_personal', message_split.Route('zalo_personal', '', True).ai_note()[:30]),
    'reactions': (sorted(bot_reaction.CHANNELS)[0], bot_reaction.PROMPT_HINT.strip()[:30]),
}
for rule_id, (channel, marker) in BLOCKS.items():
    on = chatbot_runtime.build_bot_prompt(dict(FULL, _kenh_luot=channel, _split=True))
    off = chatbot_runtime.build_bot_prompt(dict(FULL, _kenh_luot=channel, _split=True, rules_off=[rule_id]))
    check(f'{rule_id}: on puts its block in the prompt', marker in on)
    check(f'{rule_id}: off takes it out', marker not in off)
    check(f'{rule_id}: off keeps the AI truth rule', 'Nói thật là AI' in off)
check('every switchable prompt rule is tested', set(BLOCKS) == set(bot_rules.SWITCHABLE) - {'ai_first_message'})
everything_off = dict(FULL, _kenh_luot='zalo_personal', rules_off=list(bot_rules.SWITCHABLE), ai_disclosure=False)
check('all rules off: the AI truth rule is still last', chatbot_runtime.build_bot_prompt(everything_off).rstrip().endswith(
    ai_disclosure.prompt_addendum(everything_off).strip()[-60:]))

# 3. The first-message sentence is a rule kept in the older field; asking always gets the sentence.
def say(bot, reply, customer_text, chat):
    return ai_disclosure.apply(
        reply, bot, customer_text, 'telegram', 'a', chat, state_dir=os.environ['NAOTA_STATE_DIR']
    )


off_first = {'name': 'Shop', 'rules_off': [], 'ai_disclosure': False}
check('ai_first_message off reads from ai_disclosure', not bot_rules.is_on(off_first, 'ai_first_message'))
plain = say(off_first, 'Dạ có.', 'còn hàng không', 'r1')
check('first message off: no sentence on an ordinary reply', plain == 'Dạ có.')
asked = say(off_first, 'Dạ em đây.', 'bạn là bot à?', 'r1')
check('first message off: "bot à?" still gets the sentence', 'trợ lý AI' in asked)
everything = dict(off_first, rules_off=list(bot_rules.SWITCHABLE))
asked = say(everything, 'Dạ.', 'người thật hay máy vậy', 'r2')
check('every rule off: "người thật hay máy" still gets the sentence', 'trợ lý AI' in asked)

# 4. The owner's wording: validated, refused on save, default at run time.
check('wording with AI passes', ai_disclosure.check_wording('Dạ em là trợ lý AI của {shop} nha') == ai_disclosure.OK)
check('wording with "trả lời tự động" passes', ai_disclosure.check_wording('Tin này do {shop} trả lời tự động') == ai_disclosure.OK)
check('English "automated" passes', ai_disclosure.check_wording('This is an automated assistant of {shop}') == ai_disclosure.OK)
check('wording without AI is refused', ai_disclosure.check_wording('Dạ em là nhân viên {shop}') == ai_disclosure.MISSING)
check('Vietnamese "ai" (who) is not AI', ai_disclosure.check_wording('Ai cần gì cứ nhắn {shop}') == ai_disclosure.MISSING)
check('a shop name cannot carry the meaning', ai_disclosure.check_wording('Em là nhân viên {shop}') != ai_disclosure.OK
      and ai_disclosure.notice_text({'name': 'Naota AI', 'ai_disclosure_text': 'Em là nhân viên {shop}'}).startswith('Dạ em là trợ lý AI'))
check('a denial is refused', ai_disclosure.check_wording('Em không phải AI, em là người thật') == ai_disclosure.DENIAL)
check('"không phải ai cũng" is not a denial',
      ai_disclosure.check_wording('Không phải ai cũng biết, em là trợ lý AI của {shop}') == ai_disclosure.OK)
check('empty wording means the default', ai_disclosure.check_wording('') == ai_disclosure.OK)
bad = {'name': 'Tiệm', 'ai_disclosure_text': 'Dạ em là nhân viên của {shop}'}
check('a bad stored wording falls back to the default', ai_disclosure.notice_text(bad) == ai_disclosure.NOTICE['vi'].replace('{shop}', 'Tiệm'))
check('the refusal has a reason', bool(ai_disclosure.wording_reason(ai_disclosure.MISSING, lambda vi, en: vi)))

bot_id, problem = chatbot_store.create_bot({'name': 'Bot luật', 'agent_slug': 'ban-hang', 'brain': 'brain'})
check('a bot is created', bool(bot_id) and not problem)
check('a new bot has no rule off', chatbot_store.get_bot(bot_id).get('rules_off') == [])
ok, problem = chatbot_store.update_bot(bot_id, {'ai_disclosure_text': 'Dạ em là nhân viên {shop}'})
check('saving a wording without AI is refused', not ok and bool(problem))
ok, problem = chatbot_store.update_bot(bot_id, {'ai_disclosure_text': 'Dạ em là trợ lý ảo của {shop}'})
check('saving a good wording works', ok and chatbot_store.get_bot(bot_id)['ai_disclosure_text'] == 'Dạ em là trợ lý ảo của {shop}')
ok, problem = chatbot_store.update_bot(
    bot_id, {'ai_disclosure': '1', 'rules_off': json.dumps(['ai_truth', 'ai_first_message', 'reactions'])}
)
saved = chatbot_store.get_bot(bot_id)
check('rules_off is saved', ok and saved['rules_off'] == ['ai_first_message', 'reactions'])
check('rules_off wins over ai_disclosure in the same form', saved['ai_disclosure'] is False)
check('ai_truth never lands in the record', 'ai_truth' not in saved['rules_off'])

# 5. The switches survive a restart and an update: they live in STATE_DIR/chatbots.json, which no update
# touches (system_sync only copies system/ files into brains), and old records read as all on.
store_path = Path(chatbot_store.STORE_PATH)
check('the store lives in the state folder', Path(os.environ['NAOTA_STATE_DIR']).resolve() in store_path.resolve().parents)
check('the store is not a system file', 'system' not in store_path.resolve().relative_to(Path(os.environ['NAOTA_STATE_DIR']).resolve()).parts)
raw = json.loads(store_path.read_text(encoding='utf-8'))
on_disk = next(b for b in raw['bots'] if b['id'] == bot_id)
check('the switches are on disk', on_disk.get('rules_off') == ['reactions'] and on_disk.get('ai_disclosure') is False)
# A record written by 1.173.0: no rules_off, wording that says nothing about AI.
raw['bots'].append({'id': 'old-bot', 'name': 'Cũ', 'agent': {'slug': 'x', 'brain': 'brain'},
                    'ai_disclosure_text': 'Dạ em là nhân viên {shop}'})
store_path.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
import importlib  # noqa: E402

chatbot_store = importlib.reload(chatbot_store)
reread = chatbot_store.get_bot(bot_id)
check('after a restart the switches are kept', reread['rules_off'] == ['ai_first_message', 'reactions'])
old = chatbot_store.get_bot('old-bot')
check('a 1.173.0 record reads with every rule on', old is not None and old['rules_off'] == [])
check('a 1.173.0 wording without AI is flagged', bool(old['ai_disclosure_text_problem']))

# 6. The two routes.
import routes.bot_webhooks as bw  # noqa: E402

check('GET /chatbots/rules lists the catalogue', [r['id'] for r in bw.chatbots_rules()['rules']] == ids)
import asyncio  # noqa: E402

answer = asyncio.run(bw.chatbots_ai_wording_check('Em là nhân viên'))
check('the wording check refuses a sentence without AI', answer['valid'] is False and answer['reason'])
answer = asyncio.run(bw.chatbots_ai_wording_check('Em là trợ lý AI'))
check('the wording check passes a good one', answer['valid'] is True and answer['reason'] == '')

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_bot_rules: all pass')
