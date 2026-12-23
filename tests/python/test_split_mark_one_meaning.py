"""One meaning of the split mark: what the splitter cuts on, the send record and the prompt filter drop.

    python tests/run.py split_mark_one_meaning     (offline, no model)

The splitter (server/message_split.py) accepts the mark in the spellings models really produce:
wrapped in emphasis, with an accent, a space or a hyphen for the underscore, escaped. The record
of what was already sent (delivery_ledger.norm_text) and the filter that cleans chat text for a
prompt (chatbot_reply_policy) each kept a narrower pattern of their own, so a draft holding an odd
spelling could be counted as a different text than the bubbles that went out. Both now ask the
splitter.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-split-mark-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import chatbot_reply_policy as policy  # noqa: E402
import delivery_ledger  # noqa: E402
import message_split  # noqa: E402

failed = []


def check(label, passed, got=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{got!r}]'))
    if not passed:
        failed.append(label)


FIRST, SECOND = 'Dạ áo còn size M ạ.', 'Anh lấy mấy cái ạ?'
SPELLINGS = (
    '[TACH_TIN]',
    '[ tach_tin ]',
    '**[TACH_TIN]**',
    '_[TACH_TIN]_',
    '`[TACH_TIN]`',
    '[TACH TIN]',
    '[TACH-TIN]',
    '[T\u00c1CH_TIN]',
    '\\[TACH\\_TIN\\]',
)
route = message_split.Route('zalo_personal', 'thread-1', True)
plain = delivery_ledger.norm_text(f'{FIRST}\n{SECOND}')

for mark in SPELLINGS:
    draft = f'{FIRST} {mark} {SECOND}'
    bubbles = [bubble.text for bubble in route.bubbles(draft)]
    check(f'the splitter cuts on {mark}', bubbles == [FIRST, SECOND], bubbles)
    check(f'the send record reads a draft with {mark} as the text of its bubbles',
          delivery_ledger.norm_text(draft) == plain, delivery_ledger.norm_text(draft))
    cleaned = policy.clean_chat_text(draft)
    check(f'chat text for a prompt carries no {mark}',
          cleaned.replace(' ', '') == (FIRST + SECOND).replace(' ', ''), cleaned)
    block = policy.clean_block(f'Dòng một\n{mark}\nDòng hai')
    check(f'a kept block carries no {mark} and keeps its lines', block == 'Dòng một\nDòng hai', block)

untouched = 'Giá 120k [xem bảng] nhé, **đậm** và _nghiêng_ giữ nguyên.'
check('text without a mark is compared as before',
      delivery_ledger.norm_text(untouched) == delivery_ledger.norm_text(untouched + '  '), delivery_ledger.norm_text(untouched))
check('text without a mark reaches the prompt unchanged', policy.clean_chat_text(untouched) == untouched,
      policy.clean_chat_text(untouched))
check('the other internal markers are still blanked',
      policy.clean_chat_text('a [IM_LANG] b [BAO_CHU] c NAOTA_ASK d') == 'a b c d',
      policy.clean_chat_text('a [IM_LANG] b [BAO_CHU] c NAOTA_ASK d'))

if failed:
    print(f'\nFAIL {len(failed)}: ' + '; '.join(failed))
    sys.exit(1)
print('\nall split mark checks passed')
