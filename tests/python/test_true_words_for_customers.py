"""Texts that once told customers something untrue, or advised hiding that a bot is a bot.

    python tests/run.py true_words_for_customers
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, re, sys  # noqa: E401

import webhook_store, webhook_worker  # noqa: E401,E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


def read(rel):
    return (ROOT / rel).read_text(encoding='utf-8')


for lang in ('vi', 'en'):
    words = json.loads(read(f'dashboard/i18n/{lang}.json'))
    dropped = words['drop.msg'] + words['bar.attach']
    check(f'{lang}: a dropped file is attached to the message, not filed in Sources', 'Sources' not in dropped)
    hint = words['cb.hint_reply_delay']
    check(f'{lang}: the reply delay is not sold as a way to pass for a human', not re.search(r'nhận ra|người thật|spot a bot|more human', hint))
    check(f'{lang}: Anthropic plans are named as they are sold', 'Pro/Ultra' not in words['usage.kw.label'])
check('the assistant names them right too', 'Anthropic counts Pro and Max' in read('CLAUDE.md') and 'Pro/Ultra' not in read('server/claude_auth.py'))

body_kb, ai_runs = webhook_store.BODY_DEFAULT // 1024, webhook_worker.AI_PER_HOUR_DEFAULT
for guide in ('docs/08-viec-dinh-ky.md', 'docs/en/08-recurring-jobs.md'):
    text = read(guide)
    check(f'{guide}: webhook limits match the server', f'{body_kb} KB' in text and re.search(rf'\b{ai_runs} (lượt AI|AI runs)', text) and '32 KB' not in text)
for guide in ('docs/11-telegram.md', 'docs/en/11-telegram.md'):
    check(f'{guide}: no report is said to go to everybody', not re.search(r'TẤT CẢ ID trong danh sách|gửi TẤT CẢ ID|ALL IDs on the guest list|goes to ALL IDs', read(guide)))

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
