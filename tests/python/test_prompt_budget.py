"""Size limits for the fixed text that rides along with every chat turn.

Run it with `python tests/run.py prompt_budget`.

How this started: the adaptive runtime was written precisely to keep the prompt from growing,
and in that same stretch `CLAUDE.md` went from 21,479 to 26,505 characters (+23%) without anyone
noticing, since nothing measured it. Every extra character here is paid again on each turn, by
every model.

The limits are computed, not picked by taste. On Groq's free on_demand tier
`llama-3.3-70b-versatile` takes 12,000 tokens per minute, and one Naota turn once weighed 21,446
tokens, so Groq refused it before any answer came back. Making that fit was the point.

The three limits each protect a different thing:
  1. `CLAUDE.md` stops the legacy path, the one live today, from creeping upward.
  2. `CORE_CONTRACT` holds on to what the compiled path saves, which is why Groq works at all.
  3. The core tool schemas hold on to what the lazy tool layer saves.
"""

from _paths import ROOT  # importing _paths also puts server/ on sys.path
import json
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-budget-'))

# Rough characters per token for mixed Vietnamese and English text.
CHARS_PER_TOKEN = 3.5

failed_labels = []


def check(label, passed, note=''):
    line = ('ok   ' if passed else 'FAIL ') + label
    if note:
        line += '  ' + note
    print(line)
    if not passed:
        failed_labels.append(label)


def within_limit(label, size, limit, note):
    """A budget row: it passes as long as `size` stays at or under `limit`."""
    check(label, size <= limit, note)


def approx_tokens(chars):
    """A crude token estimate, close enough to hold a limit against."""
    return int(chars / CHARS_PER_TOKEN)


def json_size(items):
    return sum(len(json.dumps(item, ensure_ascii=False)) for item in items)


def percent(part, whole):
    return part * 100.0 / max(1, whole)


# --- 1. CLAUDE.md, the system prompt of the legacy path ------------------------------------
# This number stays put. It used to be raisable "for a good reason", with a comment asking the
# next person to trim text instead. That comment lost three times in a row (21,479 -> 26,505
# -> 30,016 -> 33,600). Nobody meant harm: editing one digit is simply easier than cutting
# prose, and a comment holds nobody back.

# What does hold people back is that the value must equal `main.PROMPT_KERNEL_MAX_CHARS`,
# checked just below. Raising it now means editing two files and justifying it twice, which is
# enough friction to make someone stop and think.

# When the limit is hit, move a section out of the prompt instead of bumping the number:
# - text only a Claude Code session on this repo needs goes to `docs/` (that is how "Dev
#   conventions" left, leaving a one-line pointer behind and freeing over 1,000 chars);
# - know-how needed now and then rather than every turn becomes a skill under `skills/`, which
#   the router loads only when it is called.
# Nothing gets lost either way; it just lives somewhere else.

# On the numbers: under `cl100k_base`, 33,369 characters came to 6,555 tokens (5.09 chars per
# token), so the English text has more characters yet fewer tokens than the older Vietnamese one
# (about 8,576 by this file's ratio, 30,016 / 3.5). `approx_tokens()` is tuned on Vietnamese and
# overcounts English by roughly 45%. One ratio is kept on purpose: the other sources below are
# measured with it too, and they would stop being comparable otherwise.
# `cl100k_base` is OpenAI's encoding, not Claude's, so read it only as a shared ruler between two
# versions. To measure again, install tiktoken with pip and then run:
#     python -c "import tiktoken; print(len(tiktoken.get_encoding('cl100k_base').encode(
#         open('CLAUDE.md', encoding='utf-8').read())))"
# The limit dropped to 29,200 after four rarely used sections shrank to pointers into the
# naota-builder skill (CLAUDE.md 33,591 -> 28,599 chars, about 12,361 -> 10,500 Claude tokens).
KERNEL_MAX_CHARS = 29_200

claude_md = (ROOT / 'CLAUDE.md').read_text(encoding='utf-8')
kernel_size = len(claude_md)
within_limit(
    f'CLAUDE.md không vượt {KERNEL_MAX_CHARS:,} ký tự',
    kernel_size,
    KERNEL_MAX_CHARS,
    f'[hiện {kernel_size:,} ký tự ~{approx_tokens(kernel_size):,} token, '
    f'còn {KERNEL_MAX_CHARS - kernel_size:,} ký tự]',
)

# "Dev conventions" sits outside the prompt now, since it is for people editing the repo and
# never for a Naota user; CLAUDE.md only points at it. These two guards trip as soon as the
# target is deleted or renamed and CLAUDE.md is not updated along with it.
dev_rules_file = ROOT / 'docs' / 'quy-uoc-dev.md'
dev_rules_ok = dev_rules_file.exists() and 'xí chỗ' in dev_rules_file.read_text(encoding='utf-8')
check('CLAUDE.md vẫn có dòng trỏ tới quy ước dev', 'docs/quy-uoc-dev.md' in claude_md)
check('quy ước dev tồn tại và vẫn giữ luật xí chỗ số phiên bản', dev_rules_ok)

# --- 1b. The frozen limit, and a measurement of the real total ------------------------------
import main  # noqa: E402

main_kernel_cap = main.PROMPT_KERNEL_MAX_CHARS
caps_agree = main_kernel_cap == KERNEL_MAX_CHARS
cap_note = f'[main.py {main_kernel_cap:,}, test {KERNEL_MAX_CHARS:,}]'
check('trần ở main.py bằng đúng trần ở test này', caps_agree, cap_note)

# The total counts for more than the kernel. The kernel is one of about seven blocks in the
# system prompt, and for a long while the only one anybody watched: CLAUDE.md lost a few hundred
# characters while the channel block quietly went past 7,000. `do_phan_bo_prompt` builds the
# real prompt and measures it, so these figures are measured, not summed-up guesses.
PROMPT_TOTAL_MAX_CHARS = 50_000


def print_breakdown(kernel_chars, total_chars, blocks):
    kernel_share = percent(kernel_chars, total_chars)
    print(f'      {kernel_chars:>7,}  {kernel_share:>5.1f}%  NHÂN PROMPT (CLAUDE.md)')
    for block in blocks:
        print(f'      {block["ky_tu"]:>7,}  {block["phan_tram"]:>5}%  {block["ten"][:58]}')


def check_whole_prompt(breakdown):
    total_chars = breakdown['tong_ky_tu']
    kernel_chars = breakdown['nhan_ky_tu']
    print_breakdown(kernel_chars, total_chars, breakdown['khoi'])
    within_limit(
        f'cả prompt cố định không vượt {PROMPT_TOTAL_MAX_CHARS:,} ký tự',
        total_chars,
        PROMPT_TOTAL_MAX_CHARS,
        f'[hiện {total_chars:,} ký tự ~{breakdown["tong_token_uoc"]:,} token, '
        f'còn {PROMPT_TOTAL_MAX_CHARS - total_chars:,} ký tự]',
    )
    # The measurement audits itself: a new block with an odd heading would be swallowed by its
    # neighbour without a trace, and only a sum that disagrees gives it away.
    rows_sum = kernel_chars + sum(block['ky_tu'] for block in breakdown['khoi'])
    sum_note = f'[cộng {rows_sum:,} vs tổng {total_chars:,}]'
    sums_agree = rows_sum == total_chars
    check('các dòng của bảng cộng lại khớp tổng (không sót khối nào)', sums_agree, sum_note)
    # The kernel row should be CLAUDE.md plus at most the newline that joins it on. Any bigger
    # gap means the heading split put the kernel's end in the wrong spot.
    kernel_note = f'[bảng {kernel_chars:,} vs file {kernel_size:,}]'
    kernel_row_fits = abs(kernel_chars - kernel_size) <= 4
    check('dòng nhân của bảng chính là CLAUDE.md', kernel_row_fits, kernel_note)


breakdown = main.do_phan_bo_prompt('brain')
check('lấy được bảng phân bổ prompt', 'loi' not in breakdown, str(breakdown.get('loi', '')))
if 'loi' not in breakdown:
    check_whole_prompt(breakdown)

# --- 2. CORE_CONTRACT, which stands in for CLAUDE.md on the compiled path ------------------
# The key limit in this file. With context_sources on, CORE_CONTRACT replaces CLAUDE.md, and it
# is what lets models with a tight TPM run at all. A swollen contract would make the compiled
# path useless.
CORE_CONTRACT_MAX_CHARS = 2_000

from context_compiler import CORE_CONTRACT  # noqa: E402

contract_size = len(CORE_CONTRACT)
within_limit(
    f'CORE_CONTRACT không vượt {CORE_CONTRACT_MAX_CHARS:,} ký tự',
    contract_size,
    CORE_CONTRACT_MAX_CHARS,
    f'[hiện {contract_size:,} ký tự ~{approx_tokens(contract_size):,} token]',
)

# A ratio too, so the rule keeps its teeth if CLAUDE.md slims down later: the compiled path has
# to stay far smaller than the legacy one, or turning the canary on would save nothing.
size_ratio = contract_size / max(1, kernel_size)
within_limit(
    'đường biên dịch nhẹ hơn đường cũ từ 10 lần trở lên',
    size_ratio,
    0.10,
    f'[CORE_CONTRACT bằng {size_ratio * 100:.1f}% CLAUDE.md, '
    f'tiết kiệm {(1 - size_ratio) * 100:.0f}%]',
)

# --- 3. Tool schemas sent up front once the lazy layer is on --------------------------------
# Before the lazy layer each request carried 26 tools, about 17,000 characters. This limit keeps
# the core group from growing back, whether through new CORE_TOOL_FNS entries or through a core
# tool description that grows with everything a user connects.
CORE_TOOLS_MAX_CHARS = 3_000

import config  # noqa: E402
from mcp_hub import _apply_lazy, _builtin_tools  # noqa: E402


def vault_with_skills(count=30):
    """A throwaway vault holding `count` skills with long descriptions, like a real brain."""
    vault = tempfile.mkdtemp(prefix='naota-budget-vault-')
    description = 'mô tả skill dài để giống thật ' * 4
    for number in range(count):
        skill_dir = os.path.join(vault, 'skills', f'skill-{number:02d}')
        os.makedirs(skill_dir, exist_ok=True)
        header = f'---\nname: skill {number:02d}\ndescription: {description}\ngroup: Test\n---\n'
        with open(os.path.join(skill_dir, 'SKILL.md'), 'w', encoding='utf-8') as handle:
            handle.write(header + 'nội dung\n')
    return vault


all_tools, tool_routes = _builtin_tools('full', vault_with_skills())
eager_chars = json_size(all_tools)

config.read_settings = lambda: {'mcp': {'lazy_tools': True}}  # type: ignore[assignment]
upfront_tools, _routes = _apply_lazy(all_tools, tool_routes)
lazy_chars = json_size(upfront_tools)

within_limit(
    f'schema tool gửi ngay không vượt {CORE_TOOLS_MAX_CHARS:,} ký tự',
    lazy_chars,
    CORE_TOOLS_MAX_CHARS,
    f'[hiện {lazy_chars:,} ký tự ~{approx_tokens(lazy_chars):,} token, {len(upfront_tools)} tool]',
)
saved_share = (1 - lazy_chars / max(1, eager_chars)) * 100
lazy_note = f'[{eager_chars:,} → {lazy_chars:,} ký tự, giảm {saved_share:.0f}%]'
check('tầng lazy cắt được phần lớn lên theo số skill', lazy_chars < eager_chars, lazy_note)

# --- 4. The compiled path's fixed cost fits the strictest model -----------------------------
# The reason for all of the above: together, the fixed blocks of the compiled path must sit far
# below Groq's free limit, leaving room for the question, the history and the answer.
GROQ_FREE_TPM = 12_000
COMPILED_FIXED_MAX_TOKENS = 3_000  # leaves more than 9,000 tokens for the conversation

fixed_tokens = approx_tokens(contract_size + lazy_chars)
within_limit(
    f'phần cố định của đường biên dịch không vượt {COMPILED_FIXED_MAX_TOKENS:,} token',
    fixed_tokens,
    COMPILED_FIXED_MAX_TOKENS,
    f'[hiện ~{fixed_tokens:,} token, còn ~{GROQ_FREE_TPM - fixed_tokens:,} '
    f'token so với hạn mức Groq miễn phí {GROQ_FREE_TPM:,} TPM]',
)

print()
if failed_labels:
    print(f'THẤT BẠI {len(failed_labels)}: {failed_labels}')
    sys.exit(1)
print('OK - test_prompt_budget: tất cả pass')
