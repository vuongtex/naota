"""Invariant: the language REGISTRY is the only code that knows which languages exist.

Run with: python tests/run.py lang_bat_bien

This test reads source files on purpose. The multilingual layer promises that supporting one more
language is a matter of adding DATA, never code, and that promise does not hold by itself. After a
few months of quick fixes someone writes `if lang == "vi"` wherever it happens to be handy, and the
next language quietly breaks right there.

Avoiding that is the reason the layer exists. Before the registry, Vietnamese was named in dozens
of ways (`vi-VN` for the voice, `"vi"` for Whisper, `_THU_VN` for the clock,
`toLocaleString("vi-VN")` in the dashboard). Nobody designed that; it accumulated line by line.

Mentioning "vi" is fine. What is forbidden is **picking behaviour by comparing with a language code
written into the code**. Anything a caller needs to know about a language comes from
`lang_registry`.
"""

from _paths import ROOT  # noqa: E402

import re
import sys

import lang_registry
import lexicon

# Files that may compare language codes: the registry declares them, the detector has to compare
# them, and the lexicons are per-language data.
ALLOWED_FILES = {
    'server/lang_registry.py',
    'server/lang.py',
    'server/lexicon/__init__.py',
    'server/lexicon/vi.py',
    'server/lexicon/en.py',
}

# What counts as branching on a hard-coded language: `name == 'vi..'`, `'en..' != name` or
# `.startswith('vi')`. It is deliberately narrow; matching any string containing "vi" would flag
# "service", "view" and "vi phạm".
CODE_LITERAL = r"""["'](?:vi|en)[-_a-zA-Z]*["']"""
COMPARE = r'\s*(?:==|!=)\s*'
HARD_CODED_BRANCH = re.compile(
    '|'.join(
        (
            r'(?:lang|ngon_ngu|language|locale|ma_ngon_ngu)' + COMPARE + CODE_LITERAL,
            CODE_LITERAL + COMPARE + r'(?:lang|ngon_ngu|language|locale)',
            r"""\.startswith\(\s*["'](?:vi|en)["']\s*\)""",
        )
    )
)
COMMENT_PREFIXES = ('#', '//', '*')
VENDORED = ('__pycache__', 'node_modules')
BACKTICK_QUOTE = re.compile(r'`[^`]*`')
SOURCES = (('server', ('.py',)), ('dashboard', ('.js', '.mjs')))
CLOCK_SLOTS = ('{hm}', '{weekday}', '{date}', '{tz}')

failures = []


def check(label, passed, detail=''):
    status = 'ok  ' if passed else 'FAIL'
    print(f'       {status} {label}' + ('' if passed else f'  {detail}'))
    if not passed:
        failures.append(label)


def files_to_scan(folder, suffixes):
    """Yield (repo-relative path, path) for source files that are neither allowed nor vendored."""
    for path in sorted((ROOT / folder).rglob('*')):
        relative = path.relative_to(ROOT).as_posix()
        wanted = path.suffix in suffixes and not any(part in path.parts for part in VENDORED)
        if wanted and relative not in ALLOWED_FILES:
            yield relative, path


def numbered_lines(folder, suffixes):
    """Yield (relative path, line number, text) for every line of every scanned file."""
    for relative, path in files_to_scan(folder, suffixes):
        try:
            source = path.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        for line_no, text in enumerate(source.split('\n'), 1):
            yield relative, line_no, text


def is_live_branch(text):
    # A comment may well recall the old trap (that a filter "used to call `startswith("vi")`"
    # tells the next reader why it changed), so comments are skipped. Prose quotes code in
    # backticks here (see README); those quotes are removed before matching, otherwise every
    # helpful docstring about the trap would be reported.
    if text.strip().startswith(COMMENT_PREFIXES):
        return False
    return bool(HARD_CODED_BRANCH.search(BACKTICK_QUOTE.sub('', text)))


def hard_coded_branches(folder, suffixes):
    return [
        f'{relative}:{line_no}  {text.strip()[:76]}'
        for relative, line_no, text in numbered_lines(folder, suffixes)
        if is_live_branch(text)
    ]


for folder, suffixes in SOURCES:
    found = hard_coded_branches(folder, suffixes)
    check(
        f'{folder}/ không rẽ nhánh theo mã ngôn ngữ viết cứng',
        not found,
        '\n              '.join(found[:6]),
    )


# --- The registry and the lexicons must describe the same languages ---
languages = [lang_registry.get(code) for code in lang_registry.ma_list()]


def can_build_prompt(language):
    return (
        language.nudge and language.weekdays and language.clock_template and language.lang_directive
    )


def lexicon_complete(code):
    entry = lexicon.get(code)
    return all(hasattr(entry, field) for field in lexicon.BAT_BUOC)


check(
    'mọi ngôn ngữ trong sổ đăng ký đều có đủ trường để dựng prompt',
    all(can_build_prompt(language) for language in languages),
)
check(
    'mọi ngôn ngữ đều khai đủ 7 tên thứ trong tuần',
    all(len(language.weekdays) == 7 for language in languages),
)
check(
    'clock_template khai đủ 4 chỗ điền',
    all(all(slot in language.clock_template for slot in CLOCK_SLOTS) for language in languages),
)
# A lexicon is OPTIONAL (every gate has a safe fallback when it is missing), but once a lexicon
# exists it must be whole: a single absent set silently disables every gate that reads it.
check(
    'lexicon nào đã có thì phải khai đủ tập bắt buộc',
    all(lexicon_complete(code) for code in lexicon.ma_list()),
)
check(
    'mỗi lexicon phải khai được cho một ngôn ngữ CÓ trong sổ đăng ký',
    all(lang_registry.duoc_ho_tro(code) for code in lexicon.ma_list()),
)

print()
if failures:
    print(f'ĐỎ {len(failures)} mục: ' + '; '.join(failures))
    sys.exit(1)
print('Tất cả xanh.')
