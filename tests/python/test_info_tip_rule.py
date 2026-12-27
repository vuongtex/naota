"""Guard for the (i) rule: long explanations fold behind the info button rather than fill the page.

docs/quy-uoc-dev.md states the rule under "Chữ giải thích gập vào nút (i)"; this script is what keeps
it true.

A Vietnamese dashboard string longer than MAX_CHARS that some page draws is fine only when:
- it is handed to `NaotaInfo.body(...)` / `NaotaInfo.pair(...)` (or a module's own wrapper for them),
  or placed in an element of class `chuthich-than` in index.html; or
- its key appears in the allowlist together with why it is not an explanation (an error or a confirm
  shown after the user acts, a placeholder, content the user deliberately opened).

Server-supplied text (plugin and channel descriptions) is checked where it is rendered, not here.

Usage:
    python tests/python/test_info_tip_rule.py             run the checks
    python tests/python/test_info_tip_rule.py --report    print each offending key grouped by file
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / 'dashboard'
MAX_CHARS = 100

# Allowlist: key -> reason it may stay visible. The reason must start with one of REASONS:
# "status" means a result displayed after the user acts, "content" means text opened on purpose
# (a prompt, the body of a dialog).
ALLOWED = json.loads(Path(__file__).with_name('info_tip_allow.json').read_text(encoding='utf-8'))
REASONS = {'error', 'confirm', 'toast', 'placeholder', 'status', 'content'}

# An i18n lookup: t()/tw()/tt()/T()/tr()/L() or star-nudge.js's rich() (t() with **bold**), or a
# data-i18n / data-i18n-html attribute. The key may be in single or double quotes.
KEY_REF = re.compile(
    r"""(?:\b(?:t|tw|tt|T|tr|L|rich)\(\s*|data-i18n(?:-html)?=)["']([A-Za-z0-9_.]+)["']"""
)

# Every spelling of "this goes into the (i) block" found in the modules: NaotaInfo itself, short
# aliases, the infoBody/infoPair wrappers (they draw the text open when info-tip.js is missing, as
# under Node), the wrapper names of rewritten modules, and the chuthich-than element in markup.
MARKUP_OPENERS = ('class="chuthich-than"', "class='chuthich-than'")
INFO_OPENERS = (
    'NaotaInfo.body(',
    'NaotaInfo.pair(',
    'JI.body(',
    'JI.pair(',
    'J.body(',
    'J.pair(',
    'infoBody(',
    'infoPair(',
    'infoPanel(',
    'infoBlock(',
    'info.body(',
    'info.pair(',
    'infoTip.body(',
    # The inbox hands its text to the wiring, which builds the (i) button and its block.
    'I.ports.info(',
    'k.info(',
    # The GitHub scripts get theirs from github-page.js.
    'app.info(',
) + MARKUP_OPENERS
LOOKBACK = 400

# Keys whose text is first stored in a variable or returned by a helper, then passed to the (i)
# helper further away than the look-back can see. key -> (file, call that receives it). The call has
# to remain in that file, so pulling the text out of the (i) block turns this test red again.
RESONANCE_NOTES = ('resonance-agent.js', 'infoBlock(infoNotes(item, session, sup, supWarn))')
SHOP_STATS_HELP = ('shop-stats.js', 'info.body(text)')
CHATBOT_DETAILS = ('chatbots.js', 'infoPanel(details)')
USAGE_EXPLAIN = ('usage_page.js', 'info.pair(parts.join(')
INDIRECT = {
    # `info` of a GitHub dialog: github-page.js puts it behind the (i) of the title.
    'gh.local_how': ('github-repos.js', "info: t('gh.local_how')"),
    'gh.metrics_how': ('github-work.js', "info: t('gh.metrics_how')"),
    'cs.api_map_info': ('api-map-menu.js', 'info.body(text)'),
    'cb.intro_3': CHATBOT_DETAILS,
    'cb.intro_6': CHATBOT_DETAILS,
    'cb.intro_7': CHATBOT_DETAILS,
    'cb.rt_fix_4': ('chatbots.js', 'infoPanel(fix)'),
    'resonance.a1_engine_no_chat_output': RESONANCE_NOTES,
    'resonance.auto_full': RESONANCE_NOTES,
    'resonance.verify_note': RESONANCE_NOTES,
    'sst.keep.help2': SHOP_STATS_HELP,
    'sst.mr.help1': SHOP_STATS_HELP,
    'sst.mr.help2': SHOP_STATS_HELP,
    'sst.mr.help3': SHOP_STATS_HELP,
    'usage.tien.note': USAGE_EXPLAIN,
    'usage.tien.thue_bao': USAGE_EXPLAIN,
}

failed_names = []


def check(name, cond, detail=''):
    suffix = f'  ({detail})' if detail and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + suffix)
    if not cond:
        failed_names.append(name)


vi_strings = json.loads((DASHBOARD / 'i18n' / 'vi.json').read_text(encoding='utf-8'))
too_long = {key for key, text in vi_strings.items() if len(text) > MAX_CHARS}


def inside_info_block(source: str, at: int) -> bool:
    """Whether the lookup at offset `at` is an argument of an (i) helper or sits in an chuthich-than."""
    window = source[max(0, at - LOOKBACK) : at]
    start = max(window.rfind(opener) for opener in INFO_OPENERS)
    if start < 0:
        return False
    # The block is over once a closing tag (markup) or a statement end / closed call (JS) appears
    # between the opener and the lookup.
    since_opener = window[start:]
    if any(marker in since_opener[:20] for marker in MARKUP_OPENERS):
        return '</div>' not in since_opener
    return ';\n' not in since_opener and '})' not in since_opener


def folded_elsewhere(key: str, page: Path, source: str) -> bool:
    entry = INDIRECT.get(key)
    return bool(entry) and entry[0] == page.name and entry[1] in source


def find_offenders():
    by_file = {}
    for page in sorted(DASHBOARD.glob('*.js')) + [DASHBOARD / 'index.html']:
        source = page.read_text(encoding='utf-8', errors='ignore')
        for hit in KEY_REF.finditer(source):
            key = hit.group(1)
            if key not in too_long or key in ALLOWED:
                continue
            if inside_info_block(source, hit.start()) or folded_elsewhere(key, page, source):
                continue
            by_file.setdefault(page.name, []).append(key)
    return by_file


def print_report(by_file):
    grand_total = 0
    for page_name, keys in sorted(by_file.items(), key=lambda item: -len(item[1])):
        print(f'{page_name}: {len(keys)}')
        for key in keys:
            print(f'    {key}  ({len(vi_strings[key])})')
        grand_total += len(keys)
    print(f'\n{grand_total} references in {len(by_file)} files')


def unknown(keys):
    return [key for key in keys if key not in too_long]


offenders = find_offenders()
if '--report' in sys.argv:
    print_report(offenders)
    sys.exit(0)

offender_summary = '; '.join(
    f'{page_name}: {", ".join(sorted(set(keys)))}' for page_name, keys in offenders.items()
)
check(
    f'no dashboard string above {MAX_CHARS} characters is left open outside (i) without a reason',
    not offenders,
    offender_summary[:1500],
)
check(
    'each indirectly folded key is a real long key',
    not unknown(INDIRECT),
    ', '.join(unknown(INDIRECT)),
)
check(
    'each allowlisted key is a real long key',
    not unknown(ALLOWED),
    ', '.join(unknown(ALLOWED)),
)
check(
    'each allowlist reason comes from the fixed set',
    all(reason.split(':')[0] in REASONS for reason in ALLOWED.values()),
)

# The (i) helper must expose its three entry points, and its opened text must stay readable.
helper_js = (DASHBOARD / 'info-tip.js').read_text(encoding='utf-8')
check(
    'NaotaInfo exports btn, body and pair',
    all(f'{part}: {part}' in helper_js for part in ('btn', 'body', 'pair')),
)
stylesheet = (DASHBOARD / 'style.css').read_text(encoding='utf-8')
size_match = re.search(r'\.chuthich-than \{[^}]*font-size: (\d+)px', stylesheet)
check(
    'opened explanation text is 16px or larger',
    size_match is not None and int(size_match.group(1)) >= 16,
    size_match and size_match.group(1),
)
check(
    'phones do not shrink the explanation text',
    '@media (max-width: 600px) { .chuthich-than { font-size: 14px; } }' not in stylesheet,
)

# The rule itself has to be documented where developers read it.
dev_rules = (ROOT / 'docs' / 'quy-uoc-dev.md').read_text(encoding='utf-8')
check(
    'the dev conventions document the rule',
    'Chữ giải thích gập vào nút (i)' in dev_rules and 'test_info_tip_rule.py' in dev_rules,
)

if failed_names:
    print(f'\nFAIL {len(failed_names)}: ' + ', '.join(failed_names))
    sys.exit(1)
print('\nOK - test_info_tip_rule: all pass')
